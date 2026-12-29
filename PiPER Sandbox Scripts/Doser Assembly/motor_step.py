#!/usr/bin/env python3
"""The motor step on the real PiPER: teach its two poses by nudging the arm, then replay them.
Step 2 of PR #95's build plan, before the clip step (clip_step.py), on PR #83's arm code.

    python motor_step.py                             # read-only: the poses and the plan, checked
    python motor_step.py teach --dry-run --go --poses /tmp/m.json   # a simulated arm and cell
    ~/piper-venv/bin/python ~/arm_power.py run -- \\
        ~/piper-venv/bin/python motor_step.py teach --go                # nudge, save poses
    ... motor_step.py repeat --name motor_release --times 5 --go        # back onto a saved pose
    ... motor_step.py run --until above --go                            # first runs, a step
    ... motor_step.py run --until grip --go                             #   at a time
    ... motor_step.py run --until release --go
    ... motor_step.py run --runs 10 --go                                # the motor step, 10 times

Without --go nothing moves. clip_settings.DECK must name a deck (C, A or B): it sets where the
cradle and the motor's seat are (decks.py). The motor's own numbers are in motor_settings.py.

It shares everything with the clip step: PR #83's start, park, pre-move checks (joint limits,
J1's range, J6's window, the table, the keep-out boxes: the A1 mini, the black shelf and, with a
deck, the auger holder), the 50 Hz stream with its spike and stall checks, teach mode (teach.py)
with its 0.1 mm nudges, the poses file (poses.json: motor_pick and motor_release sit beside
clip_pick and clip_release), and the recovery after a stop, with the same /tmp/clip_step.stop
and /tmp/clip_step.recover files.

One run (the motor step):
  1. PICK     READY, over the cradle, open, straight down onto motor_pick (the saved angles),
              close on the motor's sides and check the reading against the one saved, lift it.
  2. CARRY    across at motor_settings.TRAVEL_Z_MM (its underside 7 mm over the wall), straight
              down onto motor_release: its underside 0.3 mm over its seat, 0.5 mm back from flush
              with the wall's back face, square to the wall (PR #95's insertion.py).
  3. LET GO   open: it drops the last 0.3 mm onto its rails, its boss in the slot.
  4. LEAVE    straight up, back to READY.
  5. GRADE    a suggested grade; the person confirms it or types another, and a note.
Grades: A seated (on both rails, flush against the wall, the boss down the slot); B in the slot
but not down or not flush; C picked up but not into the slot (on the wall's top or a lip,
dropped); D not picked up; F stopped (a snag, a fault, no safe plan).

The arm can't feel whether the motor seated: a snag on the way down (its front edge on the
wall's top) stops the move on PR #83's spike check (F), but a motor that went down crooked can
look fine to the arm, so the person grades by eye.
"""
import argparse
import csv
import datetime as dt
import math
import os
import sys
import time

import poses as P  # noqa: E402  (first: it puts PR #83's folder on the path)
from poses import C, K, M, S

import arm as A  # noqa: E402  (PR #83's arm.py)
import clip_step as CS  # noqa: E402  (the shared moves, the record and the recovery)
import teach as T  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
UD = K.UD
NAMES = ("motor_pick", "motor_release")
FIELDS = ["time_utc", "session", "run", "until", "grade", "suggested", "why", "note", "deck",
          "grip_mm", "taught_grip_mm", "released_mm", "seconds", "motor_pick_saved",
          "motor_release_saved", "sim_motor"]
GRADES = {"A": "seated", "B": "in the slot, not down or not flush",
          "C": "picked up, not into the slot", "D": "not picked up", "F": "stopped"}


class PlanError(Exception):
    """No safe way to do the run; the message says why. Nothing has moved."""


def grip_problem(grip_mm, shut_mm):
    """Why a grip on the motor looks wrong ('' if it doesn't): the fingers stopped more than
    GRIP_TOLERANCE_MM wider than the motor. The motor's leads leave one side face near its back end
    through a grommet 3 mm proud, 1.4 mm past the sleeves' back edges when they are centred on the
    motor (PR #95's monday/iterations/motor-lead), so a pick taught 1.5 mm toward the back closes a
    sleeve on the grommet and pushes the motor sideways."""
    over = grip_mm - shut_mm - M.MOTOR_W_MM
    if over <= M.GRIP_TOLERANCE_MM:
        return ""
    return (f"the fingers stopped at {grip_mm:.2f} mm, {over:.1f} mm wider than the motor "
            f"({M.MOTOR_W_MM:g} mm over shut, {shut_mm:.2f}): a sleeve may be on the leads' grommet, "
            "near the motor's back end")


# ---------------------------------------------------------------- the plan
class Plan:
    """Every path of one run, from the saved poses, worked out and checked before anything moves."""

    def __init__(self, poses, ready):
        pick, rel = poses.get("motor_pick"), poses.get("motor_release")
        missing = [n for n, r in zip(NAMES, (pick, rel)) if not r]
        if missing:
            raise PlanError(f"no saved {' or '.join(missing)}: teach {'them' if len(missing) > 1 else 'it'} "
                            "first (motor_step.py teach)")
        for name, r in zip(NAMES, (pick, rel)):
            why = P.deck_problem(name, r)
            if why:
                raise PlanError(why)
            if not r.get("holding"):
                raise PlanError(f"{name} was saved with the gripper at {r['gripper_mm']:.1f} mm, "
                                "not closed on the motor: teach it again, pressing g before p")
        self.pick, self.rel, self.ready = pick, rel, ready
        self.grip_mm = pick["gripper_mm"]
        qp, qr, pp, pr = pick["q_cmd"], rel["q_cmd"], pick["tcp"], rel["tcp"]
        top = M.TRAVEL_Z_MM
        for name, p in zip(NAMES, (pp, pr)):
            if p[2] > top - 5.0:
                raise PlanError(f"{name} is {p[2]:.1f} mm up, less than 5 mm under the travel "
                                f"height (motor_settings.TRAVEL_Z_MM {top:g})")
        held = P.motor_below_tcp()
        try:
            hp = P.solve(qp, [pp[0], pp[1], top], pick["yaw"])
            self.to_pick = K.joint_line(ready, hp)
            self.down_pick, self.onto_pick = P.down_onto(hp, pp, pick["yaw"], qp, M.SLOW_PICK_MM)
            self.lift = P.line(qp, [pp[0], pp[1], top], pick["yaw"])
            self.carry = P.line(self.lift[-1], [pr[0], pr[1], top], rel["yaw"])
            self.down_rel, self.onto_rel = P.down_onto(self.carry[-1], pr, rel["yaw"], qr,
                                                       M.SLOW_RELEASE_MM)
            self.rise = P.line(qr, [pr[0], pr[1], top], rel["yaw"])
            self.carry_back = P.line(self.rise[-1], [pp[0], pp[1], top], pick["yaw"])
            self.from_pick = K.joint_line(self.lift[-1], ready)
            self.from_rel = K.joint_line(self.rise[-1], ready)
        except K.IKError as e:
            raise PlanError(str(e))
        paths = [("READY to above the cradle", self.to_pick, False, False),
                 ("down to the motor", self.down_pick + self.onto_pick, False, True),
                 ("lifting the motor", self.lift, held, True),
                 ("carrying it to the plate", self.carry, held, True),
                 ("down to the let-go pose", self.down_rel + self.onto_rel, held, True),
                 ("up from the plate", self.rise, False, True),
                 ("up with it (--until release)", self.rise, held, True),
                 ("carrying it back", self.carry_back, held, True),
                 ("back to READY from the cradle", self.from_pick, False, False),
                 ("back to READY from the plate", self.from_rel, False, False)]
        try:
            for name, path, carried, straight in paths:
                P.check_path(path, name, carried, straight)
        except K.IKError as e:
            raise PlanError(str(e))
        # Carried at the travel height, the motor clears the plate's wall and the cradle's stops.
        low = top - held
        for what, z in (("the plate's wall", C.WALL_BASE_MM + C.WALL_TOP_MM),
                        ("the cradle's stops", M.CRADLE_FLOOR_MM + 6.0)):
            if low - z < 5.0:
                raise PlanError(f"carried at TRAVEL_Z_MM ({top:g}), the motor's underside would "
                                f"be only {low - z:.1f} mm over {what}")

    def summary(self):
        out = []
        for name, rec, path in (("motor_pick", self.pick, self.onto_pick),
                                ("motor_release", self.rel, self.onto_rel)):
            q = path[-1]
            out.append(f"  {name:13s} TCP ({', '.join(f'{v:.2f}' for v in rec['tcp'])}) mm, "
                       f"fingers {rec['yaw']:+.1f} deg, J1 {q[0]:.1f}, J5 {q[4]:.1f}, "
                       f"J6 {q[5]:.1f}; saved {rec['saved_utc']}"
                       + (" (DRY RUN)" if rec.get("dry_run") else ""))
        out.append(f"  carried at TCP {M.TRAVEL_Z_MM:g} mm (J5 up to "
                   f"{max(v[4] for v in self.carry + self.lift + self.rise):.1f}), the motor's "
                   f"underside {M.TRAVEL_Z_MM - P.motor_below_tcp() - C.WALL_BASE_MM - C.WALL_TOP_MM:.1f}"
                   f" mm over the wall; taught grip on the motor {self.grip_mm:.2f} mm")
        return "\n".join(out)


# ---------------------------------------------------------------- one run
def put_back(arm, plan, rec, open_mm, carry_back=True):
    """--until grip / release: take the motor back down into its cradle, let go, up, READY."""
    steps = [(plan.carry_back, "carry it back to the cradle", M.MOVE_MM_S)] if carry_back else []
    steps += [(plan.down_pick, "down to the cradle", M.MOVE_MM_S),
              (plan.onto_pick, "back into the cradle", M.APPROACH_MM_S)]
    for path, label, speed in steps:
        if not CS.follow(arm, path, label, rec, speed):
            return False
    arm.gripper_to(open_mm, M.GRIP_EFFORT_NM)
    return CS.follow(arm, plan.lift, "up from the cradle", rec, M.MOVE_MM_S) and CS.to_ready(arm, rec)


def one_run(arm, plan, args, sim=None):
    """Steps 1-4. rec["at_ready"] says whether it ended back at READY."""
    rec = {"until": args.until or "", "at_ready": False, "deck": C.DECK,
           "taught_grip_mm": plan.grip_mm, "motor_pick_saved": plan.pick["saved_utc"],
           "motor_release_saved": plan.rel["saved_utc"]}
    open_mm = plan.grip_mm + M.OPEN_MARGIN_MM
    arm.gripper_to(open_mm, M.GRIP_EFFORT_NM)
    if not CS.follow(arm, plan.to_pick, "READY to above the cradle", rec, M.MOVE_MM_S):
        return rec
    if args.until == "above":
        CS.ask("Above the motor in its cradle, gripper open. Are the sleeves lined up either side "
               "of it? Enter = back to READY: ", args)
        rec.update(practice=True, why="stopped above the cradle (--until above)")
        rec["at_ready"] = CS.to_ready(arm, rec)
        return rec
    # 1. PICK
    if not (CS.follow(arm, plan.down_pick, "down to the motor", rec, M.MOVE_MM_S)
            and CS.follow(arm, plan.onto_pick, "onto the motor", rec, M.APPROACH_MM_S)):
        return rec
    rec["grip_mm"] = w = arm.gripper_to(C.GRIP_CLOSE_TO_MM, M.GRIP_EFFORT_NM)
    print(f"gripper closed at {w:.2f} mm (on the motor when taught: {plan.grip_mm:.2f}; shut on "
          f"nothing: {arm.shut_mm:.2f})", flush=True)
    if abs(w - plan.grip_mm) > M.GRIP_TOLERANCE_MM:
        rec.update(missed=True, why=f"the fingers stopped at {w:.2f} mm, not on the motor "
                                    f"({plan.grip_mm:.2f} when taught)")
        arm.gripper_to(open_mm, M.GRIP_EFFORT_NM)
        rec["at_ready"] = (CS.follow(arm, plan.lift, "up from the cradle", rec, M.MOVE_MM_S)
                           and CS.to_ready(arm, rec))
        return rec
    if not CS.follow(arm, plan.lift, "lift the motor out of its cradle", rec, M.LIFT_MM_S):
        return rec
    if arm.gripper_mm() < w - 0.4:
        rec["slipped"] = f"the reading shut to {arm.gripper_mm():.2f} mm in the lift"
        print(f"  ({rec['slipped']}: carrying on)", flush=True)
    if args.until == "grip":
        CS.ask("Holding the motor over its cradle. Enter = put it back: ", args)
        rec.update(practice=True, why=f"gripped at {w:.2f} mm, then put back (--until grip)")
        rec["at_ready"] = put_back(arm, plan, rec, open_mm, carry_back=False)
        return rec
    # 2. CARRY
    for path, label, speed in ((plan.carry, "carry it to the plate", M.MOVE_MM_S),
                               (plan.down_rel, "down to the plate", M.MOVE_MM_S),
                               (plan.onto_rel, "to the let-go pose", M.APPROACH_MM_S)):
        if not CS.follow(arm, path, label, rec, speed):
            return rec
    if args.until == "release":
        CS.ask("At the let-go pose, holding the motor: its underside should be 0.3 mm over its "
               "seat, its front face 0.5 mm back from the wall, its boss over the slot. Enter = "
               "carry it back to the cradle: ", args)
        rec.update(practice=True, why="held at the let-go pose, then carried back (--until "
                                      "release)")
        if CS.follow(arm, plan.rise, "up from the plate", rec, M.APPROACH_MM_S):
            rec["at_ready"] = put_back(arm, plan, rec, open_mm)
        return rec
    # 3. LET GO
    rec["released_mm"] = arm.gripper_to(open_mm, M.GRIP_EFFORT_NM)
    rec["released"] = True
    print(f"opened to {rec['released_mm']:.2f} mm: the motor drops onto its rails", flush=True)
    time.sleep(M.SETTLE_S)
    # 4. LEAVE
    top = CS.straight_up(arm, rec, "up from the plate", M.TRAVEL_Z_MM, M.APPROACH_MM_S)
    rec["at_ready"] = bool(top) and CS.to_ready(arm, rec, top)
    if sim:
        rec["sim_motor"] = sim.motor
    return rec


# ---------------------------------------------------------------- grading and the record
def suggest(rec):
    if rec.get("fault") or rec.get("stuck"):
        return "F", rec.get("why", "stopped")
    if rec.get("missed"):
        return "D", rec["why"]
    if "sim_motor" in rec:  # a dry run: the simulated cell says where the motor went
        m = rec["sim_motor"]
        return {"seated": "A", "on the lip": "B"}.get(m, "C"), f"the simulated motor is {m}"
    return "A", ("let go over its seat with no snag: check by eye that it's down on both rails, "
                 "flush against the wall, its boss down the slot")


def grade(rec, args):
    g, why = suggest(rec)
    rec["suggested"], rec["why"] = g, why
    if args.yes and "sim_motor" not in rec and g == "A":
        # --yes on the real arm: the script saw nothing go wrong, but only eyes can say whether the
        # motor is down on both rails and flush. Left ungraded rather than called an A.
        rec["grade"], rec["unseen"] = "", True
        rec["note"] = "not seen (--yes): grade it by eye, or from the video"
        return ""
    answer = CS.ask(f"run {rec['run']}: suggested {g}, {GRADES[g]} ({why}).\n  Enter = {g}, or "
                    "type A/B/C/D/F and an optional note: ", args, "")
    letter = answer[:1].upper()
    rec["grade"] = letter if letter in GRADES else g
    rec["note"] = answer[1:].strip() if letter in GRADES else answer
    return rec["grade"]


def log(rec, args):
    """results/motor/runs.csv (a row per run), currents.csv (a row per move) and traces/."""
    os.makedirs(args.results, exist_ok=True)
    row = {k: rec.get(k, "") for k in FIELDS}
    for k in ("grip_mm", "taught_grip_mm", "released_mm", "seconds"):
        if isinstance(row[k], float):
            row[k] = f"{row[k]:.2f}"
    CS.append_row(os.path.join(args.results, "runs.csv"), FIELDS, row)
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


def trials_attempt(session, rec, t_start):
    if session is None:
        return
    # An unseen run (--yes on the real arm) is success unless the script stopped it, as trials_db
    # counts a cycle leg, with notes saying nobody graded it, so it can be marked afterwards.
    outcome = {"A": "success", "B": "partial", "C": "failure", "D": "failure",
               "F": "stopped"}.get(rec.get("grade"), "success" if rec.get("unseen") else
                                   "partial" if rec.get("practice") else "error")
    try:
        session.attempt(task="motor_step_run", outcome=outcome, index=rec.get("run"), kind="run",
                        started_at=dt.datetime.fromtimestamp(t_start, dt.timezone.utc),
                        ended_at=dt.datetime.now(dt.timezone.utc), stop_reason=rec.get("why"),
                        notes=rec.get("note") or None,
                        params={"until": rec.get("until") or None, "deck": C.DECK,
                                "tcp_mm": C.TCP_MM, "travel_z_mm": M.TRAVEL_Z_MM,
                                "grip_effort_nm": M.GRIP_EFFORT_NM,
                                "motor_pick_saved": rec.get("motor_pick_saved"),
                                "motor_release_saved": rec.get("motor_release_saved")},
                        metrics={k: rec.get(k) for k in ("grade", "grip_mm", "taught_grip_mm",
                                                         "released_mm", "seconds")})
    except Exception as e:  # noqa: BLE001 (the database is a record, never a reason to stop)
        print(f"(trials database: couldn't log run {rec.get('run')}: {e})", flush=True)


# ---------------------------------------------------------------- the modes
def show_plan(poses, ready):
    """Read-only: the places, the saved poses and the run's plan, each checked."""
    print(f"deck: {P.DECK_ABOUT}")
    print(f"TCP {C.TCP_MM:g} mm from the flange; the motor's underside {P.motor_below_tcp():.1f} mm "
          f"below it while held; travel height {M.TRAVEL_Z_MM:g} mm; J5 at most {C.J5_MAX_DEG:g}")
    places = P.motor_places()
    if not places:
        print("places: none: set clip_settings.DECK to C, A or B (decks.py has the motor's spots)")
    else:
        print("places (motor_settings' guesses from the deck, where teaching starts):")
    for name, (x, y, z, yaw) in places.items():
        try:
            q = P.solve(None, [x, y, z], yaw)
            top = P.solve(q, [x, y, M.TRAVEL_Z_MM], yaw)
            bad = P.checks(q) + P.checks(top)
            print(f"  {name:6s} TCP ({x:.1f}, {y:.1f}, {z:.2f}) mm, fingers {yaw:+.1f} deg: J1 "
                  f"{q[0]:.1f}, J5 {q[4]:.1f}, J6 {q[5]:.1f} there; J5 {top[4]:.1f} at the travel "
                  "height" + (f"; {bad[0]}" if bad else ""))
        except K.IKError as e:
            print(f"  {name:6s} TCP ({x:.1f}, {y:.1f}, {z:.2f}): {e}")
    saved = [n for n in NAMES if n in poses]
    print(f"saved poses ({poses.path}): " + (", ".join(saved) if saved else
                                             "none yet (teach them: motor_step.py teach --go)"))
    for name in saved:
        r = poses.get(name)
        bad = P.checks(r["q_cmd"])
        print(f"  {name:13s} TCP ({', '.join(f'{v:.2f}' for v in r['tcp'])}) mm, fingers "
              f"{r['yaw']:+.2f} deg, J5 {r['q_cmd'][4]:.1f}, gripper {r['gripper_mm']:.2f} mm, "
              f"saved {r['saved_utc']}" + (" (DRY RUN)" if r.get("dry_run") else "")
              + (f": {bad[0]}" if bad else ""))
    try:
        plan = Plan(poses, ready)
        print("the run: plan OK, every path checked\n" + plan.summary())
        if any(poses.get(n).get("dry_run") for n in NAMES):
            print("NOTE: these poses came from a dry run: teach the real ones on the arm")
        return plan
    except PlanError as e:
        print(f"the run: NO PLAN: {e}")
        return None


def teacher(arm, poses, log_file, args, sim):
    t = T.Teacher(arm, poses, P.motor_places(), log_file, args.dry_run, sim.hint if sim else None)
    t.travel, t.held = M.TRAVEL_Z_MM, P.motor_below_tcp()
    t.grip_effort, t.pose_names, t.thing = M.GRIP_EFFORT_NM, NAMES, "the motor"
    t.grip_check = grip_problem
    return t


def teach_mode(arm, poses, args, sim):
    os.makedirs(args.results, exist_ok=True)
    name = dt.datetime.now(dt.timezone.utc).strftime("teach-%Y%m%dT%H%M%SZ.log")
    with open(os.path.join(args.results, name), "w") as logf:
        t = teacher(arm, poses, logf, args, sim)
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
    t = teacher(arm, poses, None, args, sim)
    # Open first: the motor may be in its cradle under motor_pick, and the gripper is shut after
    # the start.
    t.gripper(poses.get(args.name)["gripper_mm"] + M.OPEN_MARGIN_MM)
    try:
        if not t.goto(args.name):
            raise A.ArmError(f"couldn't get to {args.name}")
        offs = t.check(args.name, args.times, M.CHECK_LIFT_MM)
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


def next_run(args):
    path = os.path.join(args.results, "runs.csv")
    if not os.path.exists(path):
        return 1
    with open(path, newline="") as f:
        return max((int(r["run"]) for r in csv.DictReader(f)), default=0) + 1


def run_mode(arm, plan, args, sim):
    session = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    first = next_run(args)
    db = CS.trials_session(args, "motor_step", "motor_step.py")
    ended = "aborted"
    try:
        for n in range(first, first + args.runs):
            if n > first:
                if args.yes:
                    print(f"reset: a motor in the cradle, the plate's slot empty ({args.reset_s:g} "
                          "s)", flush=True)
                    time.sleep(args.reset_s)
                    if os.path.exists(CS.STOP):
                        print("STOP file: finishing", flush=True)
                        break
                elif CS.ask("Reset: a motor in the cradle, pushed back against its tall stop, the "
                            "plate's slot empty. Enter = next run, q = finish: ",
                            args).lower().startswith("q"):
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
                print(f"run {n}: " + (f"{g}, {GRADES[g]}" if g else "not graded, nobody looking "
                                      "(--yes)") + f" ({rec['why']}), {rec['seconds']:.0f} s",
                      flush=True)
            log(rec, args)
            trials_attempt(db, rec, t0)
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


def recover_only(args, sim):
    """--recover: an arm a stopped run left holding: open, straight up, READY, park."""
    arm = A.connect(args.dry_run, sim, args.can)
    if not all(arm.piper.GetArmEnableStatus()):
        print("the motors aren't all on: nothing to recover", flush=True)
        return 0
    arm.enabled, arm.widened = True, True
    arm.rest = [0.0, -1.9, 2.1, S.J4_DEG, 24.0, S.PARK_J6_DEG]
    arm.ready = UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0, S.PARK_J6_DEG])
    return recover(arm, args)


def recover(arm, args):
    print("IF IT IS HOLDING THE MOTOR, hold the motor before going on: the gripper opens first",
          flush=True)
    return CS.recover(arm, args, top=M.TRAVEL_Z_MM, script="motor_step.py")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=__doc__.split("\n", 1)[1])
    ap.add_argument("mode", nargs="?", default="plan", choices=("plan", "teach", "repeat", "run"))
    ap.add_argument("--go", action="store_true", help="move the arm (without it: read-only)")
    ap.add_argument("--dry-run", action="store_true",
                    help="a simulated arm and motor cell (sim_motor.py): no CAN, nothing moves")
    ap.add_argument("--poses", default=os.path.join(HERE, M.POSES_FILE),
                    help="the saved poses (default: poses.json here, shared with the clip step)")
    ap.add_argument("--commands", help="teach: read commands from this file, not the keyboard")
    ap.add_argument("--until", choices=("above", "grip", "release"),
                    help="run: first runs, a step at a time (not graded)")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--name", default="motor_release", help="repeat: which saved pose")
    ap.add_argument("--times", type=int, default=5, help="repeat: how many times")
    ap.add_argument("--yes", action="store_true",
                    help="don't ask: take every suggested grade (dry runs, tests, @claude runs)")
    ap.add_argument("--reset-s", type=float, default=0.0,
                    help="run --yes: seconds to wait at READY between runs")
    ap.add_argument("--recover", action="store_true",
                    help="after a stop left the arm holding: open, straight up, READY, park")
    ap.add_argument("--results", default=os.path.join(HERE, M.RESULTS_DIR))
    ap.add_argument("--can", default="can0")
    ap.add_argument("--sim", default="", help=argparse.SUPPRESS)  # "cradle=out,left,up;slot=...;
    #   turn=deg;chamfer=0": a dry run's cell moved after teaching, or the plate as drawn
    args = ap.parse_args(argv)
    if args.until and args.mode != "run":
        raise SystemExit("--until is for run")
    # (Neither check stands in the way of --recover: a recovery is never refused.)
    if (os.environ.get("CLIP_DECK") is not None and args.go and not args.dry_run
            and not args.recover):
        raise SystemExit("CLIP_DECK is set in the environment. On the real arm the deck comes only "
                         "from clip_settings.DECK, so the poses, the plan and the log all name the "
                         "same deck: run `unset CLIP_DECK` and set DECK there")
    if (args.mode in ("teach", "repeat", "run") and args.go and not args.recover
            and not P.motor_places()):
        raise SystemExit("clip_settings.DECK is \"\": set it to the deck on the table (C, A or B) "
                         "so the motor step knows where the cradle and the plate are")
    if args.dry_run and args.poses == os.path.join(HERE, M.POSES_FILE):
        raise SystemExit("--dry-run would save over the real poses.json: give --poses "
                         "(e.g. --poses /tmp/dry_poses.json)")
    poses = P.Poses(args.poses)
    sim = None
    if args.dry_run:
        import sim_motor
        kw = {}
        for part in filter(None, args.sim.split(";")):
            key, val = part.split("=")
            if key == "turn":
                kw["slot_turn"] = float(val)
            elif key == "chamfer":
                kw["chamfer_mm"] = float(val)
            else:
                kw[f"{key}_off"] = tuple(float(v) for v in val.split(","))
        sim = sim_motor.MotorCell(**kw)
        print("DRY RUN: simulated arm and motor cell (sim_motor.py)", flush=True)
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
    if CS.ask("The arm will rise from its rest to READY. Workspace clear, someone at the E-stop? "
              "Enter = go, q = quit: ", args).lower().startswith("q"):
        return 0
    if args.yes and not args.dry_run:
        for f in (CS.STOP, CS.RECOVER):
            if os.path.exists(f):
                os.remove(f)
    rc = 1
    try:
        arm.start()
        arm.shut_mm = arm.gripper_to(C.GRIP_CLOSE_TO_MM, M.GRIP_EFFORT_NM)
        print(f"gripper shut on nothing at {arm.shut_mm:.2f} mm", flush=True)
        if args.mode == "run":
            plan = Plan(poses, arm.ready)  # again, from where READY really is
            why = grip_problem(plan.grip_mm, arm.shut_mm)
            if why:
                raise PlanError(f"motor_pick's grip looks wrong: when it was taught, {why}. Teach "
                                "it again, centred along the motor or up to 1 mm toward the shaft")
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
        print("IF IT IS HOLDING THE MOTOR, hold the motor before running --recover: the gripper "
              "opens first", flush=True)
        rc = CS.left_holding(arm, e, script="motor_step.py")
    finally:
        if sim:
            arm.piper.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
