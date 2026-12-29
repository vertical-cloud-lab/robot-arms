#!/usr/bin/env python3
"""The clip step on the real PiPER: teach its poses by nudging the arm, then replay them. Step 3
of PR #95's build plan, on PR #83's arm code (Powder-Doser Workflow 1).

    python clip_step.py                              # read-only: the poses and the plan, checked
    python clip_step.py teach --dry-run --go         # the same session against a simulated arm
    ~/piper-venv/bin/python ~/arm_power.py run -- \\
        ~/piper-venv/bin/python clip_step.py teach --go                 # nudge, save poses
    ... clip_step.py repeat --name clip_release --times 5 --go          # back onto a saved pose
    ... clip_step.py run --until above --go                             # first runs, a step
    ... clip_step.py run --until grip --go                              #   at a time
    ... clip_step.py run --until release --go
    ... clip_step.py run --until ease --go
    ... clip_step.py run --runs 10 --go                                 # the clip step, 10 times

Without --go nothing moves: it prints the saved poses, checks them and plans the run.

What PR #83 gives this script, unchanged (arm.py, kinematics.py, settings.py, Up_and_Down.py):
- the start and the park: from the rest with the motors off up to READY, and back down onto
  the rest, after which arm_power.py may switch the power off;
- every pose checked before the arm moves: the joint limits, J1's range (-20..70) and J6's
  window (-52..38, the wrist camera's cable), the table, the keep-out boxes (the A1 mini);
- every move streamed at 50 Hz and stopped on a spike (a joint's current jumping more than
  settings.SPIKE_A where nothing should touch the arm), a stall, or a fault (E-stop, power,
  the arm's own collision protection). After a stop the arm holds where it is and asks.
What this script adds: the gripper pointing straight down for every move near the clip (so the
clip goes on square), J5 kept under clip_settings.J5_MAX_DEG, teach mode (teach.py), the saved
poses (poses.py), and the press, which stops on a rise in current instead of a spike.

One run (the clip step):
  1. PICK     READY, over the clip rack, open, straight down onto clip_pick (the saved angles),
              close on the tab and check the reading against the one saved, lift it off its rib.
  2. CARRY    across at clip_settings.TRAVEL_Z_MM, straight down onto clip_release, where its
              legs' ends are 0.1 mm over the wall's top.
  3. LET GO   ease the fingers 0.5 mm a side: the clip drops onto the wall's lead-ins between
              them, which keep it upright.
  4. PRESS    straight down clip_settings.PRESS_MM: the fingers' ends push it on until its
              barbs snap into their grooves, 0.6 mm past seated.
  5. LEAVE    open, straight up, back to READY.
  6. GRADE    a suggested grade; the person confirms it or types another, and a note.
Grades: A on and snapped; B let go onto the wall but not pressed home; C picked up but not let
go onto the wall (tipped, fell); D not picked up; F stopped (a snag, a fault, no safe plan).

With nobody at the keyboard (--yes), every suggested grade is taken and REMOTE files steer it,
as in PR #83: /tmp/clip_step.stop finishes and parks; after a stop the arm holds until
/tmp/clip_step.recover (back up and park) or /tmp/clip_step.stop (leave it holding) appears.
"""
import argparse
import csv
import datetime as dt
import math
import os
import sys
import time

import poses as P  # noqa: E402  (first: it puts PR #83's folder on the path)
from poses import C, K, S

import arm as A  # noqa: E402  (PR #83's arm.py)
import teach as T  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
UD = K.UD
STOP, RECOVER = "/tmp/clip_step.stop", "/tmp/clip_step.recover"
FIELDS = ["time_utc", "session", "run", "until", "grade", "suggested", "why", "note",
          "grip_mm", "taught_grip_mm", "eased_mm", "press_end", "press_depth_mm",
          "press_rise_j1_a", "press_rise_j2_a", "press_rise_j3_a", "press_rise_j4_a",
          "press_rise_j5_a", "press_rise_j6_a", "seconds", "clip_pick_saved",
          "clip_release_saved", "sim_clip", "deck"]
GRADES = {"A": "on and snapped", "B": "let go onto the wall, not pressed home",
          "C": "picked up, not let go onto the wall", "D": "not picked up", "F": "stopped"}


class PlanError(Exception):
    """No safe way to do the run; the message says why. Nothing has moved."""


# ---------------------------------------------------------------- the plan
class Plan:
    """Every path of one run, from the saved poses, worked out and checked before anything moves."""

    def __init__(self, poses, ready):
        pick, rel = poses.get("clip_pick"), poses.get("clip_release")
        missing = [n for n, r in (("clip_pick", pick), ("clip_release", rel)) if not r]
        if missing:
            raise PlanError(f"no saved {' or '.join(missing)}: teach {'them' if len(missing) > 1 else 'it'} "
                            "first (clip_step.py teach)")
        if not pick.get("holding"):
            raise PlanError(f"clip_pick was saved with the gripper at {pick['gripper_mm']:.1f} mm, "
                            "not closed on the tab: teach it again, pressing g before p")
        for name, r in zip(("clip_pick", "clip_release"), (pick, rel)):
            if P.deck_problem(name, r):
                raise PlanError(P.deck_problem(name, r))
        self.pick, self.rel, self.ready = pick, rel, ready
        self.tab_mm = pick["gripper_mm"]
        qp, qr, pp, pr = pick["q_cmd"], rel["q_cmd"], pick["tcp"], rel["tcp"]
        top = C.TRAVEL_Z_MM
        for name, p in (("clip_pick", pp), ("clip_release", pr)):
            if p[2] > top - 5.0:
                raise PlanError(f"{name} is {p[2]:.1f} mm up, less than 5 mm under the travel "
                                f"height (TRAVEL_Z_MM {top:g})")
        try:
            hp = P.solve(qp, [pp[0], pp[1], top], pick["yaw"])
            self.to_pick = K.joint_line(ready, hp)
            # Down onto each saved pose: the last SLOW_LAST_MM slowly, starting no higher than
            # the travel height (P.down_onto), so the arm never climbs on its way down.
            self.down_pick, self.onto_pick = P.down_onto(hp, pp, pick["yaw"], qp, C.SLOW_LAST_MM)
            self.lift = P.line(qp, [pp[0], pp[1], top], pick["yaw"])
            self.carry = P.line(self.lift[-1], [pr[0], pr[1], top], rel["yaw"])
            self.down_rel, self.onto_rel = P.down_onto(self.carry[-1], pr, rel["yaw"], qr,
                                                       C.SLOW_LAST_MM)
            self.press = P.line(qr, [pr[0], pr[1], pr[2] - C.PRESS_MM], rel["yaw"], step_mm=0.5)
            self.rise = P.line(self.press[-1], [pr[0], pr[1], top], rel["yaw"])
            self.up_rel = P.line(qr, [pr[0], pr[1], top], rel["yaw"])
            self.carry_back = P.line(self.up_rel[-1], [pp[0], pp[1], top], pick["yaw"])
            self.from_pick = K.joint_line(self.lift[-1], ready)
            self.from_rel = K.joint_line(self.rise[-1], ready)
        except K.IKError as e:
            raise PlanError(str(e))
        paths = [("READY to above the rack", self.to_pick, False, False),
                 ("down to the clip", self.down_pick + self.onto_pick, False, True),
                 ("lifting the clip", self.lift, True, True),
                 ("carrying it to the wall", self.carry, True, True),
                 ("down to the let-go pose", self.down_rel + self.onto_rel, True, True),
                 ("the press", self.press, False, True), ("up from the wall", self.rise, False, True),
                 ("up with it (--until release)", self.up_rel, True, True),
                 ("carrying it back", self.carry_back, True, True),
                 ("back to READY from the rack", self.from_pick, False, False),
                 ("back to READY from the wall", self.from_rel, False, False)]
        try:
            for name, path, clip, straight in paths:
                P.check_path(path, name, clip, straight)
        except K.IKError as e:
            raise PlanError(str(e))
        # Carried at the travel height, the clip's legs clear the wall and the other clips.
        legs = top - P.clip_below_tcp()
        wall_top = pr[2] - P.clip_below_tcp() - C.LET_GO_GAP_MM
        tabs_top = pp[2] - (S.FINGERTIP_MM - C.TCP_MM) - C.FINGERTIP_OVER_CAP_MM + C.CLIP_TAB_MM[2]
        for what, z in (("the wall's top", wall_top), ("the other clips' tabs", tabs_top)):
            if legs - z < 5.0:
                raise PlanError(f"carried at TRAVEL_Z_MM ({top:g}), the clip's legs would be "
                                f"only {legs - z:.1f} mm over {what}")

    def summary(self):
        out = []
        for name, rec, path in (("clip_pick", self.pick, self.onto_pick),
                                ("clip_release", self.rel, self.onto_rel)):
            q = path[-1]
            out.append(f"  {name:12s} TCP ({', '.join(f'{v:.2f}' for v in rec['tcp'])}) mm, "
                       f"fingers {rec['yaw']:+.1f} deg, J1 {q[0]:.1f}, J5 {q[4]:.1f}, "
                       f"J6 {q[5]:.1f}; saved {rec['saved_utc']}"
                       + (" (DRY RUN)" if rec.get("dry_run") else ""))
        q = self.carry[len(self.carry) // 2]
        out.append(f"  carried at TCP {C.TRAVEL_Z_MM:g} mm (J5 up to "
                   f"{max(v[4] for v in self.carry + self.lift + self.up_rel):.1f}); the press "
                   f"goes {C.PRESS_MM:.1f} mm down at {C.PRESS_MM_S:g} mm/s, stopping on a rise of "
                   f"{A.slashed(C.PRESS_STOP_A, '{:g}')} A; taught grip on the tab "
                   f"{self.tab_mm:.2f} mm; "
                   + ("the fingers hold the clip through the press (PRESS_HELD)" if C.PRESS_HELD
                      else f"the fingers ease {C.EASE_MM:g} mm first"))
        return "\n".join(out)


# ---------------------------------------------------------------- moving, with the record
def ask(prompt, args, default=""):
    if args.yes:
        print(prompt + (f"{default}  (--yes)" if default else "(--yes)"), flush=True)
        return default
    try:
        return input(prompt).strip()
    except EOFError:
        return "q"


def follow(arm, path, label, rec, mm_s=C.MOVE_MM_S):
    """arm.follow(); True once there, else the reason goes in rec (the arm holds). A path of one
    pose (already there: P.down_onto's fast part when the slow part starts at the travel
    height) isn't sent."""
    if len(path) < 2:
        return True
    result = arm.follow(path, label, mm_s)
    if result is None:
        return True
    kind, why = result
    rec["why"] = why
    rec["fault" if kind == "fault" else "stuck"] = True
    return False


def press(arm, plan, rec):
    """Step 4: straight down from the let-go pose by clip_settings.PRESS_MM. Contact is the
    point, so there's no spike check (as PR #83's pull out of the clips); the stall check and the
    fault check stay, and it stops once any joint's current has risen PRESS_STOP_A over its value
    just before the press. Returns True unless a fault or stall stopped it."""
    path = plan.press
    z0 = P.tcp(path[0])[2]
    base = [0.0] * 6
    for _ in range(5):
        base = [b + a / 5 for b, a in zip(base, arm.amps())]
        time.sleep(A.PERIOD_S)
    duration = math.pi / 2 * max(C.PRESS_MM / C.PRESS_MM_S, 0.3)
    print(f"press: {C.PRESS_MM:.1f} mm, {duration:.1f} s (contact: no spike check; stops on a "
          f"rise of {A.slashed(C.PRESS_STOP_A, '{:g}')} A)", flush=True)
    rise_peak, amp_peak = [0.0] * 6, [0.0] * 6
    t0, end, depth = time.time(), None, 0.0
    try:
        while end is None:
            t = time.time() - t0
            s = 0.5 - 0.5 * math.cos(math.pi * min(t / duration, 1.0))
            UD.send(arm.piper, A.along(path, s), S.SPEED_PERCENT)
            time.sleep(A.PERIOD_S)
            fault = UD.arm_fault(arm.piper)
            if fault:
                end = ("fault", fault)
                break
            q, amps, sent = arm.joints(), arm.amps(), UD.last_target[0]
            arm.trace.append(["press", round(t, 3), *q, *sent, *amps])
            rise = [abs(a - b) for a, b in zip(amps, base)]
            rise_peak = [max(p, r) for p, r in zip(rise_peak, rise)]
            amp_peak = [max(p, abs(a)) for p, a in zip(amp_peak, amps)]
            depth = z0 - P.tcp(q)[2]
            lag = max(abs(a - b) for a, b in zip(q, sent))
            over = [j for j in range(6) if rise[j] > C.PRESS_STOP_A[j]]
            if over:
                arm.hold()
                end = ("force", f"J{over[0] + 1}'s current rose {rise[over[0]]:.2f} A at "
                                f"{depth:.2f} mm down")
            elif lag > S.LAG_DEG:
                arm.hold()
                end = ("stall", f"a joint is {lag:.1f} deg behind its target, {depth:.2f} mm down")
            elif t >= duration and max(abs(a - b) for a, b in zip(q, path[-1])) <= 0.2:
                end = ("depth", f"pressed the full {depth:.2f} mm")
            elif t > duration + 3.0:
                arm.hold()
                end = ("stall", f"not at the bottom 3 s after: {depth:.2f} mm down")
    finally:
        print(f"  press: {end[1] if end else 'stopped'}; the current rose at most (A, J1-J6) "
              f"{A.slashed(rise_peak, '{:.2f}')}", flush=True)
        arm.moves.append({"step": "press", "peak": amp_peak, "jump": rise_peak, "spike": None})
    rec["press_end"], rec["press_depth_mm"], rec["press_rise_a"] = end[0], depth, rise_peak
    if end[0] in ("fault", "stall"):
        rec["why"] = f"the press: {end[1]}"
        rec["fault" if end[0] == "fault" else "stuck"] = True
        return False
    return True


def straight_up(arm, rec, label="up from the wall", top=None, mm_s=None):
    """From the pose the arm was last sent to, straight up to the travel height (top: another
    height, the motor step's; mm_s: another speed)."""
    top = C.TRAVEL_Z_MM if top is None else top
    q = list(UD.last_target[0] or arm.joints())
    p = P.tcp(q)
    try:
        path = P.line(q, [p[0], p[1], top], K.finger_yaw(q))
        P.check_path(path[1:], label)
    except K.IKError as e:
        rec["why"], rec["stuck"] = f"{label}: {e}", True
        return None
    return follow(arm, path, label, rec, mm_s or C.MOVE_MM_S) and path[-1]


def to_ready(arm, rec, q=None):
    q = q or list(UD.last_target[0] or arm.joints())
    path = K.joint_line(q, arm.ready)
    try:
        P.check_path(path, "back to READY", straight=False)
    except K.IKError as e:
        rec["why"], rec["stuck"] = f"back to READY: {e}", True
        return False
    return follow(arm, path, "back to READY", rec)


def put_back(arm, plan, rec, open_mm, carry_back=True):
    """--until grip / release: take the clip back down onto clip_pick, let go, up, READY."""
    steps = [(plan.carry_back, "carry it back to the rack", C.MOVE_MM_S)] if carry_back else []
    steps += [(plan.down_pick, "down to the rack", C.MOVE_MM_S),
              (plan.onto_pick, "back into the rack", C.APPROACH_MM_S)]
    for path, label, speed in steps:
        if not follow(arm, path, label, rec, speed):
            return False
    arm.gripper_to(open_mm, C.GRIP_EFFORT_NM)
    return follow(arm, plan.lift, "up from the rack", rec) and to_ready(arm, rec)


def one_run(arm, plan, args, sim=None):
    """Steps 1-5. rec["at_ready"] says whether it ended back at READY."""
    rec = {"until": args.until or "", "at_ready": False, "deck": C.DECK,
           "taught_grip_mm": plan.tab_mm, "clip_pick_saved": plan.pick["saved_utc"],
           "clip_release_saved": plan.rel["saved_utc"]}
    open_mm = plan.tab_mm + C.OPEN_MARGIN_MM
    arm.gripper_to(open_mm, C.GRIP_EFFORT_NM)
    if not follow(arm, plan.to_pick, "READY to above the rack", rec):
        return rec
    if args.until == "above":
        ask("Above the clip in the rack, gripper open. Are the fingers lined up either side of "
            "its tab? Enter = back to READY: ", args)
        rec.update(practice=True, why="stopped above the rack (--until above)")
        rec["at_ready"] = to_ready(arm, rec)
        return rec
    # 1. PICK
    if not (follow(arm, plan.down_pick, "down to the clip", rec)
            and follow(arm, plan.onto_pick, "onto the clip", rec, C.APPROACH_MM_S)):
        return rec
    rec["grip_mm"] = w = arm.gripper_to(C.GRIP_CLOSE_TO_MM, C.GRIP_EFFORT_NM)
    print(f"gripper closed at {w:.2f} mm (on the tab when taught: {plan.tab_mm:.2f}; shut on "
          f"nothing: {arm.shut_mm:.2f})", flush=True)
    if abs(w - plan.tab_mm) > C.TAB_TOLERANCE_MM:
        rec.update(missed=True, why=f"the fingers stopped at {w:.2f} mm, not on the tab "
                                    f"({plan.tab_mm:.2f} when taught)")
        arm.gripper_to(open_mm, C.GRIP_EFFORT_NM)
        rec["at_ready"] = follow(arm, plan.lift, "up from the rack", rec) and to_ready(arm, rec)
        return rec
    if not follow(arm, plan.lift, "lift the clip off its rib", rec, C.LIFT_MM_S):
        return rec
    if arm.gripper_mm() < w - 0.4:
        rec["slipped"] = f"the reading shut to {arm.gripper_mm():.2f} mm in the lift"
        print(f"  ({rec['slipped']}: carrying on)", flush=True)
    if args.until == "grip":
        ask("Holding the clip over the rack. Enter = put it back: ", args)
        rec.update(practice=True, why=f"gripped at {w:.2f} mm, then put back (--until grip)")
        rec["at_ready"] = put_back(arm, plan, rec, open_mm, carry_back=False)
        return rec
    # 2. CARRY
    for path, label, speed in ((plan.carry, "carry it to the wall", C.MOVE_MM_S),
                               (plan.down_rel, "down to the wall", C.MOVE_MM_S),
                               (plan.onto_rel, "to the let-go pose", C.APPROACH_MM_S)):
        if not follow(arm, path, label, rec, speed):
            return rec
    if args.until == "release":
        ask("At the let-go pose, holding the clip: its legs' ends should be 0.1 mm over the "
            "wall's top, lined up with its channels. Enter = carry it back to the rack: ", args)
        rec.update(practice=True, why="held at the let-go pose, then carried back (--until "
                                      "release)")
        if follow(arm, plan.up_rel, "up from the wall", rec):
            rec["at_ready"] = put_back(arm, plan, rec, open_mm)
        return rec
    # 3. LET GO (or, with PRESS_HELD, keep holding it: the press puts it on from the fingers)
    if C.PRESS_HELD:
        rec["eased_mm"] = w
        print(f"holding the clip at {w:.2f} mm through the press (PRESS_HELD): no ease",
              flush=True)
    else:
        rec["eased_mm"] = arm.gripper_to(w + C.EASE_MM, C.GRIP_EFFORT_NM)
        rec["released"] = True
        print(f"eased from {w:.2f} to {rec['eased_mm']:.2f} mm: the clip drops onto the wall",
              flush=True)
        time.sleep(C.SETTLE_S)
    if args.until == "ease":
        rec.update(practice=True, why="let go onto the wall, not pressed (--until ease)")
    # 4. PRESS
    elif not press(arm, plan, rec):
        return rec
    # 5. LEAVE
    arm.gripper_to(open_mm, C.GRIP_EFFORT_NM)
    top = straight_up(arm, rec)
    rec["at_ready"] = bool(top) and to_ready(arm, rec, top)
    if sim:
        rec["sim_clip"] = sim.clip
    return rec


# ---------------------------------------------------------------- grading and the record
def suggest(rec):
    if rec.get("fault") or rec.get("stuck"):
        return "F", rec.get("why", "stopped")
    if rec.get("missed"):
        return "D", rec["why"]
    if "sim_clip" in rec:  # a dry run: the simulated cell says where the clip went
        c = rec["sim_clip"]
        return ({"on": "A", "lead-ins": "B"}.get(c, "C"),
                f"the simulated clip is {c}" + (f"; pressed {rec['press_depth_mm']:.2f} mm"
                                                 if rec.get("press_depth_mm") else ""))
    # Seated this far into the press. Let go first, the fingertips have FINGERTIP_OVER_CAP_MM to
    # come down before they touch the cap; held (PRESS_HELD), the clip moves from the start.
    seated = C.PRESS_MM - C.PRESS_PAST_SEATED_MM - (C.FINGERTIP_OVER_CAP_MM if C.PRESS_HELD else 0.0)
    if rec.get("press_depth_mm", 0.0) >= seated - 0.5:
        return "A", (f"pressed {rec['press_depth_mm']:.2f} mm ({rec['press_end']}): check it "
                     "clicked on and holds when pulled")
    return "B", (f"the press stopped {rec.get('press_depth_mm', 0.0):.2f} mm down "
                 f"({rec.get('press_end')}), short of seated ({seated:.1f})")


def grade(rec, args):
    g, why = suggest(rec)
    rec["suggested"], rec["why"] = g, why
    answer = ask(f"run {rec['run']}: suggested {g}, {GRADES[g]} ({why}).\n  Enter = {g}, or "
                 "type A/B/C/D/F and an optional note: ", args, "")
    letter = answer[:1].upper()
    rec["grade"] = letter if letter in GRADES else g
    rec["note"] = answer[1:].strip() if letter in GRADES else answer
    return rec["grade"]


def log(rec, args):
    """results/runs.csv (a row per run), results/currents.csv (a row per move: the highest
    current and the biggest jump, as PR #83's), results/traces/run_NN.csv (every reading)."""
    os.makedirs(args.results, exist_ok=True)
    row = {k: rec.get(k, "") for k in FIELDS}
    for j, v in enumerate(rec.get("press_rise_a") or []):
        row[f"press_rise_j{j + 1}_a"] = f"{v:.3f}"
    for k in ("grip_mm", "taught_grip_mm", "eased_mm", "press_depth_mm", "seconds"):
        if isinstance(row[k], float):
            row[k] = f"{row[k]:.2f}"
    append_row(os.path.join(args.results, "runs.csv"), FIELDS, row)
    path = os.path.join(args.results, "currents.csv")
    new = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_utc", "session", "run", "step"] + [f"j{i}_a" for i in range(1, 7)]
                       + [f"jump_j{i}_a" for i in range(1, 7)])
        for m in rec.get("moves", []):
            w.writerow([rec["time_utc"], rec["session"], rec["run"], m["step"]]
                       + [f"{a:.2f}" for a in m["peak"]]
                       + ([f"{a:.2f}" for a in m["jump"]] if m["jump"] else [""] * 6))
    if rec.get("trace"):
        os.makedirs(os.path.join(args.results, "traces"), exist_ok=True)
        name = f"run{rec['run']:02d}" + (f"_{rec['until']}" if rec.get("until") else "") + ".csv"
        with open(os.path.join(args.results, "traces", name), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["step", "t_s"] + [f"q{i}_deg" for i in range(1, 7)]
                       + [f"target{i}_deg" for i in range(1, 7)] + [f"j{i}_a" for i in range(1, 7)])
            for r in rec["trace"]:
                w.writerow(r[:2] + [f"{v:.3f}" for v in r[2:]])


def append_row(path, fields, row):
    """One row onto a CSV, under the header it already has (a file started before a column was
    added keeps its own columns), or under fields in a new file."""
    if os.path.exists(path):
        with open(path, newline="") as f:
            fields = next(csv.reader(f), None) or fields
        new = False
    else:
        new = True
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


def next_run(args):
    path = os.path.join(args.results, "runs.csv")
    if not os.path.exists(path):
        return 1
    with open(path, newline="") as f:
        return max((int(r["run"]) for r in csv.DictReader(f)), default=0) + 1


def trials_session(args, task, script="clip_step.py"):
    """The lab's trials database (trials_db, on main since PR #112): a session record, and one
    attempt per run, for real runs only. None where trials_db isn't on this checkout's path, or
    with --dry-run. Records go to MongoDB, or to the Pi's JSONL queue where MONGODB_URI isn't set."""
    if args.dry_run:
        return None
    sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))  # the repo's root
    try:
        from trials_db.log import Session
        return Session(task=task, script=script, args=sys.argv[1:], issue=94, pr=95)
    except Exception as e:  # noqa: BLE001 (the database is a record, never a reason to stop)
        print(f"(trials database: not logging this session: {e})", flush=True)
        return None


def trials_attempt(session, rec, task, t_start):
    if session is None:
        return
    outcome = {"A": "success", "B": "partial", "C": "failure", "D": "failure",
               "F": "stopped"}.get(rec.get("grade"), "partial" if rec.get("practice") else "error")
    try:
        session.attempt(task=task, outcome=outcome, index=rec.get("run"), kind="run",
                        started_at=dt.datetime.fromtimestamp(t_start, dt.timezone.utc),
                        ended_at=dt.datetime.now(dt.timezone.utc), stop_reason=rec.get("why"),
                        params={"until": rec.get("until") or None, "press_mm": C.PRESS_MM,
                                "ease_mm": C.EASE_MM, "tcp_mm": C.TCP_MM, "deck": C.DECK,
                                "press_held": C.PRESS_HELD, "travel_z_mm": C.TRAVEL_Z_MM,
                                "slow_last_mm": C.SLOW_LAST_MM,
                                "clip_pick_saved": rec.get("clip_pick_saved"),
                                "clip_release_saved": rec.get("clip_release_saved")},
                        metrics={k: rec.get(k) for k in ("grade", "grip_mm", "taught_grip_mm",
                                                         "eased_mm", "press_depth_mm",
                                                         "press_end", "seconds")})
    except Exception as e:  # noqa: BLE001
        print(f"(trials database: couldn't log run {rec.get('run')}: {e})", flush=True)


# ---------------------------------------------------------------- after a stop
def back_up(arm, top=None):
    """Open the gripper, go straight up to the travel height (if pointing down), back to READY.
    Both moves are checked first. True once at READY. top: another travel height (the motor
    step's)."""
    rec = {}
    top_z = C.TRAVEL_Z_MM if top is None else top
    q = arm.joints()
    UD.last_target[0] = q
    if P.tilt(q) < 2.0 and P.tcp(q)[2] < top_z:
        arm.gripper_to(arm.gripper_mm() + C.OPEN_MARGIN_MM, C.GRIP_EFFORT_NM)
        top = straight_up(arm, rec, "straight up", top_z)
        if not top:
            print(f"couldn't go straight up: {rec.get('why')}", flush=True)
            return False
    else:
        arm.gripper_to(arm.gripper_mm() + C.OPEN_MARGIN_MM, C.GRIP_EFFORT_NM)
    if not to_ready(arm, rec):
        print(f"couldn't go back to READY: {rec.get('why')}", flush=True)
        return False
    return True


def wait_for_word(timeout_s):
    print(f"waiting up to {timeout_s / 60:.0f} min for {RECOVER} (back up and park: the gripper "
          f"opens first, so whatever it holds drops where it is) or {STOP} (leave it holding)",
          flush=True)
    t_end = time.time() + timeout_s
    while time.time() < t_end:
        if os.path.exists(STOP):
            return "q"
        if os.path.exists(RECOVER):
            os.remove(RECOVER)
            return ""
        time.sleep(0.5)
    return "q"


def recover(arm, args, top=None, script="clip_step.py"):
    """After a stop the arm holds where it is. If the person agrees: open, straight up, READY,
    park (exit 0, so arm_power.py switches it off). Else leave it holding, motors on (exit 1):
    the PiPER has no brakes. top: the travel height to go up to (the motor step's is lower)."""
    if not arm.enabled:
        return 0
    arm.hold()
    print(f"holding at {UD.fmt(arm.joints())}, motors on", flush=True)
    try:
        if args.yes and args.dry_run:  # nothing real to clear: back up and park
            print("dry run: backing up and parking without waiting for a word", flush=True)
            answer = ""
        else:
            answer = wait_for_word(10 * 60) if args.yes else ask(
                "Clear what stopped it. Enter = open the gripper, go straight up, back to READY "
                "and park; q = leave it holding: ", args)
    except KeyboardInterrupt:
        answer = "q"
    if answer.lower().startswith("q"):
        print(f"left holding, motors on: the relay stays on. Run `{script} --recover` later, "
              "or hold the arm and use the E-stop", flush=True)
        return 1
    if back_up(arm, top):
        try:
            arm.park()
            return 0
        except A.ArmError as e:
            print(f"couldn't park: {e}", flush=True)
    arm.hold()
    print("holding, motors on", flush=True)
    return 1


def left_holding(arm, why, script="clip_step.py"):
    """Nobody can answer (the terminal closed): leave the arm holding where it is, motors on,
    and exit 1, so arm_power.py leaves the relay on. Nothing is sent to the arm."""
    print(f"STOPPED: {why}. Nothing more moves: holding at {UD.fmt(arm.joints())}, motors on",
          flush=True)
    print(f"left holding, motors on: the relay stays on. From a new terminal, run `{script} "
          "--recover`, or hold the arm and use the E-stop", flush=True)
    return 1


def recover_only(args, sim):
    """--recover: an arm a stopped run left holding: straight up, READY, park (as PR #83's)."""
    arm = A.connect(args.dry_run, sim, args.can)
    if not all(arm.piper.GetArmEnableStatus()):
        print("the motors aren't all on: nothing to recover", flush=True)
        return 0
    arm.enabled, arm.widened = True, True
    arm.rest = [0.0, -1.9, 2.1, S.J4_DEG, 24.0, S.PARK_J6_DEG]
    arm.ready = UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0, S.PARK_J6_DEG])
    return recover(arm, args)


# ---------------------------------------------------------------- the modes
def show_plan(poses, ready):
    """Read-only: the places, the saved poses and the run's plan, each checked."""
    print(f"deck: {P.DECK_ABOUT}")
    print(f"TCP {C.TCP_MM:g} mm from the flange (the sleeves' tips hold the tab); travel height "
          f"{C.TRAVEL_Z_MM:g} mm; J5 at most {C.J5_MAX_DEG:g}")
    print("places (clip_settings' guesses, where teaching starts):")
    for name, (x, y, z, yaw) in P.places().items():
        try:
            q = P.solve(None, [x, y, z], yaw)
            top = P.solve(q, [x, y, C.TRAVEL_Z_MM], yaw)
            bad = P.checks(q) + P.checks(top)
            print(f"  {name:5s} TCP ({x:.1f}, {y:.1f}, {z:.2f}) mm, fingers {yaw:+.1f} deg: J5 "
                  f"{q[4]:.1f} there, {top[4]:.1f} at the travel height"
                  + (f"; {bad[0]}" if bad else ""))
        except K.IKError as e:
            print(f"  {name:5s} TCP ({x:.1f}, {y:.1f}, {z:.2f}): {e}")
    print(f"saved poses ({poses.path}):" if poses.names() else
          f"saved poses: none yet in {poses.path} (teach them: clip_step.py teach --go)")
    for name in poses.names():
        r = poses.get(name)
        bad = P.checks(r["q_cmd"])
        print(f"  {name:12s} TCP ({', '.join(f'{v:.2f}' for v in r['tcp'])}) mm, fingers "
              f"{r['yaw']:+.2f} deg, J5 {r['q_cmd'][4]:.1f}, gripper {r['gripper_mm']:.2f} mm, "
              f"saved {r['saved_utc']}" + (" (DRY RUN)" if r.get("dry_run") else "")
              + (f": {bad[0]}" if bad else ""))
    try:
        plan = Plan(poses, ready)
        print("the run: plan OK, every path checked\n" + plan.summary())
        if any(poses.get(n).get("dry_run") for n in ("clip_pick", "clip_release")):
            print("NOTE: these poses came from a dry run: teach the real ones on the arm")
        return plan
    except PlanError as e:
        print(f"the run: NO PLAN: {e}")
        return None


def teach_mode(arm, poses, args, sim):
    hint = sim.hint if sim else None
    os.makedirs(args.results, exist_ok=True)
    name = dt.datetime.now(dt.timezone.utc).strftime("teach-%Y%m%dT%H%M%SZ.log")
    with open(os.path.join(args.results, name), "w") as logf:
        t = T.Teacher(arm, poses, P.places(), logf, args.dry_run, hint)
        try:
            if args.commands:
                t.run_file(args.commands)
            elif T.stdin_is_terminal():
                t.keys()
            else:
                for line in sys.stdin:
                    if not t.command(line):
                        break
            t.say(f"teach: {t.moves} moves; saved: {', '.join(poses.names()) or 'none'}")
        except T.Stop as e:
            raise A.ArmError(str(e))
        except T.Closed:  # nobody at the keyboard: no way back to READY, no question asked
            t.say(f"teach: {t.moves} moves; saved: {', '.join(poses.names()) or 'none'}; log: "
                  f"{os.path.join(args.results, name)}")
            raise
        if not t.ready():
            raise A.ArmError("couldn't get back to READY")
    print(f"teach log: {os.path.join(args.results, name)}", flush=True)


def repeat_mode(arm, poses, args, sim):
    hint = sim.hint if sim else None
    t = T.Teacher(arm, poses, P.places(), None, args.dry_run, hint)
    rec = poses.get(args.name)
    t.gripper(rec["gripper_mm"] + C.OPEN_MARGIN_MM)  # open: a part may sit under it (clip_pick)
    try:
        if not t.goto(args.name):
            raise A.ArmError(f"couldn't get to {args.name}")
        offs = t.check(args.name, args.times, C.SLOW_LAST_MM)
    except T.Stop as e:
        raise A.ArmError(str(e))
    if offs is None:
        raise A.ArmError(f"the check of {args.name} stopped")
    os.makedirs(args.results, exist_ok=True)
    path = os.path.join(args.results, "repeat.csv")
    new = not os.path.exists(path)
    saved = P.tcp(poses.get(args.name)["q_read"])
    with open(path, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time_utc", "pose", "saved_utc", "check", "x_mm", "y_mm", "z_mm",
                        "from_saved_reading_mm", "dry_run"])
        for i, p in enumerate(offs, 1):
            w.writerow([P.now_utc(), args.name, poses.get(args.name)["saved_utc"], i]
                       + [f"{v:.3f}" for v in p] + [f"{math.dist(p, saved):.3f}", args.dry_run])
    if not t.ready():
        raise A.ArmError("couldn't get back to READY")


def run_mode(arm, plan, args, sim):
    session = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    first = next_run(args)
    db = trials_session(args, "clip_step")
    ended = "aborted"
    try:
        for n in range(first, first + args.runs):
            if n > first:
                if args.yes:
                    print(f"reset: a clip in the rack's first place, the wall bare ({args.reset_s:g} "
                          "s)", flush=True)
                    time.sleep(args.reset_s)
                    if os.path.exists(STOP):
                        print("STOP file: finishing", flush=True)
                        break
                elif ask("Reset: a clip in the rack's first place, the wall bare (take the last "
                         "clip off). Enter = next run, q = finish: ", args).lower().startswith("q"):
                    break
                if sim:
                    sim.reset()
            print(f"---- run {n}" + (f" (--until {args.until})" if args.until else ""), flush=True)
            arm.moves.clear()
            arm.trace.clear()
            t0 = time.time()
            rec = one_run(arm, plan, args, sim)
            rec.update(run=n, session=session, seconds=time.time() - t0,
                       time_utc=dt.datetime.fromtimestamp(t0, dt.timezone.utc).strftime(
                           "%Y-%m-%dT%H:%M:%SZ"), moves=list(arm.moves), trace=list(arm.trace))
            if rec.get("practice") and not (rec.get("fault") or rec.get("stuck")):
                rec["grade"] = ""
                print(f"practice run: {rec['why']}", flush=True)
            else:
                g = grade(rec, args)
                print(f"run {n}: {g}, {GRADES[g]} ({rec['why']}), {rec['seconds']:.0f} s",
                      flush=True)
            log(rec, args)
            trials_attempt(db, rec, "clip_step_run", t0)
            if not rec["at_ready"]:
                ended = "stopped"
                raise A.ArmError(f"run {n} didn't end back at READY: {rec.get('why')}")
        ended = "success"
    finally:
        if db is not None:
            try:
                db.end(outcome=ended, exit_code=0 if ended == "success" else 1)
            except Exception:  # noqa: BLE001
                pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n", 1)[1])
    ap.add_argument("mode", nargs="?", default="plan", choices=("plan", "teach", "repeat", "run"))
    ap.add_argument("--go", action="store_true", help="move the arm (without it: read-only)")
    ap.add_argument("--dry-run", action="store_true",
                    help="a simulated arm and clip cell (sim_clip.py): no CAN, nothing moves")
    ap.add_argument("--poses", default=os.path.join(HERE, C.POSES_FILE),
                    help="the saved poses (default: poses.json here)")
    ap.add_argument("--commands", help="teach: read commands from this file, not the keyboard")
    ap.add_argument("--until", choices=("above", "grip", "release", "ease"),
                    help="run: first runs, a step at a time (not graded)")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--name", default="clip_release", help="repeat: which saved pose")
    ap.add_argument("--times", type=int, default=5, help="repeat: how many times")
    ap.add_argument("--yes", action="store_true",
                    help="don't ask: take every suggested grade (dry runs, tests, @claude runs)")
    ap.add_argument("--reset-s", type=float, default=0.0,
                    help="run --yes: seconds to wait at READY between runs")
    ap.add_argument("--recover", action="store_true",
                    help="after a stop left the arm holding: straight up, READY, park")
    ap.add_argument("--results", default=os.path.join(HERE, C.RESULTS_DIR))
    ap.add_argument("--can", default="can0")
    ap.add_argument("--sim", default="", help=argparse.SUPPRESS)  # dry runs: "wall=out,left,up"
    args = ap.parse_args(argv)
    if args.until and args.mode != "run":
        raise SystemExit("--until is for run")
    if (os.environ.get("CLIP_DECK") is not None and args.go and not args.dry_run
            and not args.recover):  # a recovery is never refused
        raise SystemExit("CLIP_DECK is set in the environment. On the real arm the deck comes only "
                         "from clip_settings.DECK, so the poses, the plan and the log all name the "
                         "same deck: run `unset CLIP_DECK` and set DECK there")
    if args.until == "ease" and C.PRESS_HELD:
        raise SystemExit("--until ease lets go of the clip over the wall, but with PRESS_HELD "
                         f"(deck {C.DECK or 'wall test'}) the clip is pressed on while held, and a "
                         "turned clip let go there tips over: go from --until release to a run")
    if args.dry_run and args.poses == os.path.join(HERE, C.POSES_FILE):
        raise SystemExit("--dry-run would save over the real poses.json: give --poses "
                         "(e.g. --poses /tmp/dry_poses.json)")
    poses = P.Poses(args.poses)
    sim = None
    if args.dry_run:
        import sim_clip
        kw = {}
        for part in filter(None, args.sim.split(";")):
            key, val = part.split("=")
            kw[f"{key}_off"] = tuple(float(v) for v in val.split(","))
        sim = sim_clip.ClipCell(**kw)
        print("DRY RUN: simulated arm and clip cell (sim_clip.py)", flush=True)
    if args.recover:
        return recover_only(args, sim)
    nominal_ready = UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.3,
                              S.PARK_J6_DEG])
    plan = show_plan(poses, nominal_ready) if args.mode in ("plan", "run") else None
    if args.mode not in ("plan", "run"):
        print(f"deck: {P.DECK_ABOUT}", flush=True)
    if args.mode == "plan" or not args.go:
        print("read-only (no --go): nothing was sent to the arm", flush=True)
        return 0
    if args.mode == "run" and plan is None:
        return 1
    if args.mode == "repeat" and args.name not in poses:
        raise SystemExit(f"no saved pose {args.name!r} in {args.poses}")
    if args.mode == "teach" and not (args.commands or T.stdin_is_terminal()) and args.yes:
        raise SystemExit("teach needs a terminal, or --commands FILE")

    arm = A.connect(args.dry_run, sim, args.can)
    if ask("The arm will rise from its rest to READY. Workspace clear, someone at the E-stop? "
           "Enter = go, q = quit: ", args).lower().startswith("q"):
        return 0
    if args.yes and not args.dry_run:
        for f in (STOP, RECOVER):
            if os.path.exists(f):
                os.remove(f)
    rc = 1
    try:
        arm.start()
        arm.shut_mm = arm.gripper_to(C.GRIP_CLOSE_TO_MM, C.GRIP_EFFORT_NM)
        print(f"gripper shut on nothing at {arm.shut_mm:.2f} mm", flush=True)
        if args.mode == "run":
            plan = Plan(poses, arm.ready)  # again, from where READY really is
            run_mode(arm, plan, args, sim)
        elif args.mode == "teach":
            teach_mode(arm, poses, args, sim)
        else:
            repeat_mode(arm, poses, args, sim)
        arm.park()
        rc = 0
    except (A.ArmError, PlanError) as e:
        print(f"STOPPED: {e}", flush=True)
        rc = recover(arm, args)
    except KeyboardInterrupt:
        print("Ctrl-C", flush=True)
        rc = recover(arm, args)
    except T.Closed as e:
        rc = left_holding(arm, e)
    finally:
        if sim:
            arm.piper.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
