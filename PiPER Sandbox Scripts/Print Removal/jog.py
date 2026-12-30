#!/usr/bin/env python3
"""Jog the PiPER one small, checked move at a time, by eye (issue 119, 2026-12-30).

Sterling's request: take the housing off the A1 mini's plate by eye in small steps (look, move a
little, look again), with no plan worked out up front. This program rises to READY, then holds
the arm wherever the last move left it and waits for one command at a time in CMD_FILE, written
by the agent on the runner after it has looked at fresh frames:

    <n> rel dx dy dz        a straight line of the TCP, arm frame mm; J6 and the tool's pitch held
    <n> prel dX dY dZ       the same in plate axes (X along the bed's width, Y front to back)
    <n> joint J d           turn one joint (1, 2, 3, 5 or 6) by d deg
    <n> pitch d             tilt the tool by d deg about the TCP (negative: steeper, toward
                            straight down), J6 held
    <n> to x y z [j6]       the TCP to (x, y, z), arm frame, pointing down as far as J5 allows,
                            J6 held (or j6); joint-interpolated; not near the plate
    <n> pto X Y Z [j6]      the same, with the TCP given in plate mm (Z above the plate's top)
    <n> ready               back to READY, joint-interpolated; not near the plate
    <n> grip READING EFFORT close the gripper toward READING (mm) at EFFORT N m (at most 1.5)
    <n> open READING        open the gripper to READING (mm) at 1.0 N m; lets go of a held part
    <n> status              read everything; no motion
    <n> park                from READY: down onto the rest and motors off; then it exits
    <n> release             after a stop: clear the guard's latch (needs a fresh "ok" heartbeat)

For the clips (2026-12-30, second by-eye session; Sterling: let jog.py touch a clip on purpose):

    <n> target clip1|clip2|both|none   the clip being worked on: it leaves the clearance
                            checks, so the sleeves may touch it. The other clip keeps its 8 mm,
                            except with "both" (jss265, issue 119, 2026-12-30 06:42 UTC: "Don't
                            worry if you accidentally hit the other clip"). A move that lowers a
                            sleeve tip over a target's footprint (3 mm around it) to under its
                            top + 3 mm is refused: never press down on it
    <n> push dX dY          a horizontal straight line in plate axes, at most PUSH_STEP_MM, at
                            PUSH_MM_S, with a target set. Instead of the spike check, each
                            joint may draw at most PUSH_EXTRA_A more than it did just before
                            the move, so a clip that doesn't give stops the push (gently)
    <n> moved clip1|clip2 dX dY   where the cameras now see a clip, as a shift from where the
                            slicer put it (plate mm, replaces the last one), for its checks
    <n> gone clip1|clip2    the clip is off the plate: no longer checked there

The housing, set down on the table on 2026-12-30 at about arm (242, -20), is a keep-out box
(HOUSING_ON_TABLE_BOX) that everything stays PART_CLEARANCE_MM from. While a clip is held, its
mesh (where "moved" last put it) is carried in the checks instead of the housing's.

n must be one more than the last command's; anything else is ignored. After each command the
status (joints, TCP, the sleeves' lowest tip over the plate as modelled, gripper reading, gap
and effort, the move's peak currents and biggest jump, and what was refused or why it stopped)
goes to STATUS_FILE as JSON.

Every move is checked pose by pose before it is sent (pr_kin.problems): the joint limits (J1
-55..70, J4 at 0, J5 <= 69, J6 -52..38 for the wrist camera's cable), the keep-out boxes
(toolhead, gantry, Z column, screen, base, AMS and tubes), the table, the two clips (8 mm) and
the plate (the sleeves' tips 1.5 mm above it, the rest of the arm 15 mm). The housing itself is
not modelled, because it has moved: the cameras watch it. While a part is held, its points
(its mesh, carried rigidly from where the grip was made) are checked too. Near the plate
(sleeve tips under NEAR_Z_MM above it, over the bed) a move may be at most NEAR_STEP_MM or
NEAR_STEP_DEG; elsewhere FAR_STEP_MM or FAR_STEP_DEG. Speeds: 4 mm/s near the plate, 10 over the
bed, 25 elsewhere, joints 8 deg/s, and the arm's own 10 % cap.

During a move, a spike (a joint's current jumping 1 A in 0.5 s), a stall (3 deg behind) or,
while holding a part, a joint drawing 1 A more than before the move, holds the arm where it is
and reports it. A stop from stop_guard (a thumbs-down, the label, a stop or wait comment, a
heartbeat over 5 s old) halts and holds with the motors on, and nothing moves until "release".

    ~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python jog.py --go
    python3 jog.py --dry-run          # the simulated arm (no heartbeat needed unless --heartbeat)
"""
import argparse
import json
import math
import os
import sys
import time
import traceback

import pr_kin as K
import pr_settings as S
import stop_guard

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Arm Control"))
import Up_and_Down as UD  # noqa: E402

CMD_FILE = "/dev/shm/print_removal_jog"
STATUS_FILE = "/dev/shm/print_removal_jog_status.json"
NEAR_Z_MM = 60.0                 # sleeve tips under this above the plate, over the bed: "near"
NEAR_STEP_MM, NEAR_STEP_DEG = 10.0, 5.0
FAR_STEP_MM, FAR_STEP_DEG = 350.0, 90.0   # free space: READY to over the plate in one move
MAX_EFFORT_NM = 1.5
OPEN_EFFORT_NM = 1.0
IDLE_POLL_S = 0.05
PUSH_STEP_MM = 10.0              # one push at most this far (5 until 2026-12-30 06:42 UTC; the
                                 # near-plate limit is 10 mm a step)
PUSH_MM_S = 2.0                  # pushing a clip
# A joint drawing this much more than at rest (the median of 10 samples) for 2 samples in a row
# stops a push. 0.5 A on a 5-sample mean stopped three pushes at their start on J2's noise
# (2026-12-30 04:37-04:42 UTC: J2 draws 1.8-2.5 A holding the arm out).
PUSH_EXTRA_A = (0.7, 0.8, 0.7, 0.7, 0.7, 0.7)
TARGET_TOP_MARGIN_MM = 3.0       # around and above the target clip: no sleeve tip lowered into it
# The housing standing on the table since 2026-12-30 03:42 UTC: about arm (242, -20), its
# 120 mm length along the arm's y, 18 mm across, 66 mm tall. The box is generous (the spot is a
# camera estimate); everything stays PART_CLEARANCE_MM (8 mm) from it.
HOUSING_ON_TABLE_BOX = (207.0, -100.0, 0.0, 277.0, 60.0, 80.0)
CLIPS = {"clip1": "clip 1", "clip2": "clip 2"}


def load_mesh():
    return json.load(open(os.path.join(HERE, "parts_plate.json")))["parts"]


def clip_box(mesh, key, offset=(0.0, 0.0)):
    """A clip's arm-frame box, where the slicer put it plus offset (plate mm)."""
    v = mesh[key]["v"]
    dX, dY = offset
    return S._plate_box(min(p[0] for p in v) + dX, min(p[1] for p in v) + dY, 0.0,
                        max(p[0] for p in v) + dX, max(p[1] for p in v) + dY, max(p[2] for p in v))


def clip_points(mesh, key, offset=(0.0, 0.0), step=2):
    """A clip's vertices, arm frame, where the slicer put it plus offset (plate mm)."""
    return [list(S.plate_to_arm(p[0] + offset[0], p[1] + offset[1], p[2])) for p in mesh[key]["v"][::step]]


def mat_t_vec(R, v):
    return [sum(R[k][i] * v[k] for k in range(3)) for i in range(3)]


def mat_vec(R, v):
    return [sum(R[i][k] * v[k] for k in range(3)) for i in range(3)]


class Jog:
    def __init__(self, arm, guard, mesh, dry_run=False, raw=None):
        self.arm, self.guard, self.dry_run, self.raw = arm, guard, dry_run, raw
        self.mesh = mesh
        self.offsets = {k: (0.0, 0.0) for k in CLIPS}
        self.gone = set()
        self.target = None
        self.held_local = None      # the held part's points in the tool frame
        self.halted = None
        self.last_n = 0
        self.last = {"result": "started"}

    @property
    def targets(self):
        if self.target is None:
            return []
        return [k for k in (CLIPS if self.target == "both" else [self.target]) if k not in self.gone]

    @property
    def on_plate(self):
        """The obstacles every move keeps PART_CLEARANCE_MM from: the clips still on the plate
        except the target(s), and the housing on the table."""
        out = [(CLIPS[k], clip_box(self.mesh, k, self.offsets[k]))
               for k in CLIPS if k not in self.gone and k not in self.targets]
        return out + [("the housing on the table", HOUSING_ON_TABLE_BOX)]

    def presses_target(self, q, gap):
        """A sleeve tip over a target clip's footprint, under its top + margin."""
        m = TARGET_TOP_MARGIN_MM
        for k in self.targets:
            x0, y0, z0, x1, y1, z1 = clip_box(self.mesh, k, self.offsets[k])
            for n, p, rad in K.body_points(q, gap):
                if n != "sleeve tip":
                    continue
                if x0 - m - rad <= p[0] <= x1 + m + rad and y0 - m - rad <= p[1] <= y1 + m + rad \
                        and p[2] - rad < z1 + m:
                    return (f"a sleeve tip would be {p[2] - rad - z1:.1f} mm above the top of "
                            f"{CLIPS[k]} (a target), over it: don't press down on it")
        return None

    # ------------------------------------------------------------ reading
    def gap(self):
        return max(self.arm.gripper_mm() - S.GRIPPER_CLOSED_READING_MM, 0.0)

    def low_tip(self, q, gap):
        return min(p[2] for n, p, _ in K.body_points(q, gap) if n == "sleeve tip") - S.PLATE_TOP_Z

    def over_bed(self, q):
        c = K.tips_centre(q)
        x0, y0, _, x1, y1, _ = S.BED_BOX
        return x0 - 40 <= c[0] <= x1 + 40 and y0 - 40 <= c[1] <= y1 + 40

    def near(self, q, gap):
        return self.over_bed(q) and self.low_tip(q, gap) < NEAR_Z_MM

    def carried(self, q):
        if self.held_local is None:
            return None
        R, p = K.tool(q)
        return [K.add(p, mat_vec(R, v)) for v in self.held_local]

    def status(self, n, result, extra=None):
        q = self.arm.joints()
        gap = self.gap()
        rec = {"n": n, "t": time.strftime("%H:%M:%SZ", time.gmtime()), "result": result,
               "joints": [round(v, 2) for v in q], "tcp": [round(v, 1) for v in K.tcp(q)],
               "tips_centre": [round(v, 1) for v in K.tips_centre(q)],
               "low_tip_over_plate_mm": round(self.low_tip(q, gap), 1),
               "near": self.near(q, gap),
               "pitch_deg": round(K.reach_and_pitch(q)[2], 1),
               "finger_yaw_plate_deg": round(K.wrap90(K.finger_yaw(q) - S.PLATE_POSE[3]), 1),
               "gripper_reading_mm": round(self.arm.gripper_mm(), 2), "gap_mm": round(gap, 1),
               "gripper_effort_nm": round(self.arm.gripper_effort(), 3),
               "amps": [round(a, 2) for a in self.arm.amps()],
               "holding": self.held_local is not None, "halted": self.halted,
               "target": self.target, "offsets": self.offsets, "gone": sorted(self.gone),
               "guard": self.guard.status() if self.guard else None}
        if extra:
            rec.update(extra)
        self.last = rec
        tmp = STATUS_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(rec, f, default=str)
        os.replace(tmp, STATUS_FILE)
        print(f"[{rec['t']}] #{n} {result} | q {UD.fmt(q)} | tips over plate "
              f"{rec['low_tip_over_plate_mm']} mm | grip {rec['gripper_reading_mm']} "
              f"(gap {rec['gap_mm']}, effort {rec['gripper_effort_nm']})", flush=True)

    # ------------------------------------------------------------ checks
    def check(self, path, gap):
        for q in (path[1:] if len(path) > 1 else path)[::2] + [path[-1]]:  # not where it is now
            bad = K.problems(q, gap, grasping=True, carried=self.carried(q),
                             on_plate=self.on_plate, set_down=True)
            if bad:
                return f"{bad[0]} (at {UD.fmt(q)})"
        return None

    def limit_ok(self, q0, q1, gap, mm=None, deg=None):
        near = self.near(q0, gap) or self.near(q1, gap)
        lim_mm, lim_deg = (NEAR_STEP_MM, NEAR_STEP_DEG) if near else (FAR_STEP_MM, FAR_STEP_DEG)
        if mm is None:
            mm = math.dist(K.tcp(q0), K.tcp(q1))
        if deg is None:
            deg = max(abs(a - b) for a, b in zip(q0, q1))
        if mm > lim_mm + 1e-6 or deg > lim_deg + 1e-6:
            return near, (f"too big: {mm:.1f} mm / {deg:.1f} deg, the limit "
                          f"{'near the plate' if near else 'here'} is {lim_mm:g} mm / {lim_deg:g} deg")
        return near, None

    # ------------------------------------------------------------ moving
    def move(self, path, gap, near, cartesian=True, push=False):
        over = self.over_bed(path[0]) or self.over_bed(path[-1])
        mm_s = S.APPROACH_MM_S if near else (S.NEAR_MM_S if over else S.MOVE_MM_S)
        if push:
            mm_s = PUSH_MM_S
        why = self.arm.follow(path, "push" if push else "jog", mm_s=mm_s,
                              gripping=self.held_local is not None, deg_s=S.JOINT_DEG_S,
                              extra_a=PUSH_EXTRA_A if push else None)
        mv = self.arm.moves[-1] if self.arm.moves else {}
        extra = {"peak_a": [round(a, 2) for a in mv.get("peak", [])],
                 "jump_a": [round(a, 2) for a in mv.get("jump", [])], "mm_s": mm_s}
        if why:
            return f"HELD: {why[1]}", extra
        return "done", extra

    def do(self, n, words):
        verb = words[0]
        q0 = self.arm.joints()
        gap = self.gap()
        push = verb == "push"
        if verb == "target":
            k = words[1].replace(" ", "").lower()
            if k == "none":
                self.target = None
                return "target: none (both clips checked)", None
            if k not in CLIPS and k != "both":
                return f"refused: no clip {k!r} (clip1, clip2, both or none)", None
            if self.held_local is not None:
                return "refused: let go first", None
            self.target = k
            return f"target: {k} (may be touched); checked: {[n for n, _ in self.on_plate]}", None
        if verb in ("moved", "gone"):
            k = words[1].lower()
            if k not in CLIPS:
                return f"refused: no clip {k!r}", None
            if verb == "gone":
                self.gone.add(k)
                return f"{CLIPS[k]} is off the plate", None
            self.offsets[k] = (float(words[2]), float(words[3]))
            bad = K.problems(q0, gap, grasping=True, carried=self.carried(q0), on_plate=self.on_plate)
            return (f"{CLIPS[k]} now at slicer + {self.offsets[k]} plate mm"
                    + (f"; NOTE where the arm is now: {bad[0]}" if bad else "")), None
        if push:
            if self.target is None:
                return "refused: push needs a target (target clip1 or clip2)", None
            d2 = [float(w) for w in words[1:3]]
            if math.hypot(*d2) > PUSH_STEP_MM + 1e-6:
                return f"refused: a push is at most {PUSH_STEP_MM:g} mm", None
            words = ["prel", words[1], words[2], "0"]
            verb = "prel"
        if verb in ("rel", "prel"):
            d = [float(w) for w in words[1:4]]
            if verb == "prel":
                c, s = math.cos(math.radians(S.PLATE_POSE[3])), math.sin(math.radians(S.PLATE_POSE[3]))
                d = [c * d[0] - s * d[1], s * d[0] + c * d[1], d[2]]
            start = K.tcp(q0)
            end = [a + b for a, b in zip(start, d)]
            pitch = K.reach_and_pitch(q0)[2]
            try:
                path = K.line(q0, start, end, 1.0, None, q0[5], pitch)
            except K.IKError as e:
                return f"refused: {e}", None
            path[0] = q0
            near, bad = self.limit_ok(q0, path[-1], gap, mm=math.dist(start, end))
            if not bad and d[2] < 0:
                bad = self.presses_target(path[-1], gap)
        elif verb == "pitch":
            dd = float(words[1])
            try:
                q1 = K.ik(K.tcp(q0), None, q0, q0[5], pitch=K.reach_and_pitch(q0)[2] + dd)
            except K.IKError as e:
                return f"refused: {e}", None
            steps = max(2, math.ceil(max(abs(a - b) for a, b in zip(q0, q1)) / 0.5))
            path = K.joint_line(q0, q1, steps)
            drift = max(math.dist(K.tcp(q), K.tcp(q0)) for q in path)
            near, bad = self.limit_ok(q0, q1, gap, mm=drift, deg=abs(dd))
        elif verb == "joint":
            j, dd = int(words[1]), float(words[2])
            if j not in (1, 2, 3, 5, 6):
                return "refused: J4 stays at 0", None
            q1 = list(q0)
            q1[j - 1] += dd
            path = K.joint_line(q0, q1, max(2, math.ceil(abs(dd) / 0.5)))
            near, bad = self.limit_ok(q0, q1, gap, deg=abs(dd))
        elif verb in ("to", "pto", "ready"):
            if verb in ("to", "pto"):
                target = [float(w) for w in words[1:4]]
                if verb == "pto":
                    target = list(S.plate_to_arm(*target))
                j6 = float(words[4]) if len(words) > 4 else q0[5]
                try:
                    q1 = K.ik(target, None, q0, j6)
                except K.IKError as e:
                    return f"refused: {e}", None
            else:
                q1 = list(self.arm.ready)
            path = K.joint_line(q0, q1, max(2, math.ceil(max(abs(a - b) for a, b in zip(q0, q1)) / 0.5)))
            if any(self.near(q, gap) for q in path[::4] + [path[-1]]):
                return "refused: joint-interpolated moves aren't allowed near the plate; use rel", None
            near, bad = self.limit_ok(q0, q1, gap,
                                      mm=sum(math.dist(K.tcp(a), K.tcp(b)) for a, b in zip(path, path[1:])))
            if verb == "ready" and bad and not self.over_bed(q0):
                bad = None  # back to READY from free space may be a long move; still checked
        elif verb == "grip":
            reading, effort = float(words[1]), min(float(words[2]), MAX_EFFORT_NM)
            if self.dry_run and self.raw is not None and len(words) > 3:
                self.raw.object_width = float(words[3])  # simulated: a part this wide
            got = self.arm.gripper_to(reading, effort)
            eff = self.arm.gripper_effort()
            squeezed = abs(eff) >= S.GRIP_SQUEEZE_FRACTION * effort
            if squeezed:
                R, p = K.tool(self.arm.joints())
                pts = (clip_points(self.mesh, self.target, self.offsets[self.target])
                       if self.target in CLIPS else [])  # (none or both: holding, nothing carried in the checks)
                self.held_local = [mat_t_vec(R, [a - b for a, b in zip(v, p)]) for v in pts]
            return (f"gripper at {got:.2f} (gap {got - S.GRIPPER_CLOSED_READING_MM:.1f} mm), effort "
                    f"{eff:+.3f} of {effort:g}: {'SQUEEZING (holding)' if squeezed else 'no squeeze'}"), None
        elif verb == "open":
            reading = float(words[1])
            got = self.arm.gripper_to(reading, OPEN_EFFORT_NM)
            if self.dry_run and self.raw is not None:
                self.raw.object_width = None
            self.held_local = None
            return f"gripper at {got:.2f} (gap {got - S.GRIPPER_CLOSED_READING_MM:.1f} mm)", None
        elif verb == "status":
            return "status", None
        elif verb == "park":
            if self.arm.off_by(self.arm.ready) > 1.0:
                return "refused: park only from READY (send 'ready' first)", None
            self.arm.park()
            return "parked", None
        else:
            return f"refused: unknown command {verb!r}", None
        if bad:
            return f"refused: {bad}", None
        problem = self.check(path, gap)
        if problem:
            return f"refused: {problem}", None
        return self.move(path, gap, near, push=push)

    def loop(self):
        self.status(0, "ready for commands")
        while True:
            try:
                words = open(CMD_FILE).read().split()
            except OSError:
                words = []
            if self.guard and not self.halted:
                try:
                    self.guard.check("idle")
                except stop_guard.Halt as e:
                    self.halted = str(e)
                    self.status(self.last_n, f"HALTED (holding, motors on): {e}")
            if len(words) < 2 or not words[0].isdigit() or int(words[0]) != self.last_n + 1:
                time.sleep(IDLE_POLL_S)
                continue
            n, cmd = int(words[0]), words[1:]
            self.last_n = n
            if self.halted:
                if cmd[0] == "release" and self.guard.release(f"jog command {n}"):
                    self.halted = None
                    self.status(n, "released")
                else:
                    self.status(n, f"refused: halted ({self.halted}); needs 'release' with a fresh heartbeat")
                continue
            try:
                result, extra = self.do(n, cmd)
            except stop_guard.Halt as e:
                self.halted = str(e)
                result, extra = f"HALTED (holding, motors on): {e}", None
            except (ValueError, IndexError) as e:
                result, extra = f"refused: couldn't read {' '.join(cmd)!r} ({e})", None
            self.status(n, result, extra)
            if result == "parked":
                return 0


def main():
    import pr_arm as A
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--go", action="store_true", help="the real arm (needs the heartbeat)")
    ap.add_argument("--dry-run", action="store_true", help="the simulated arm")
    ap.add_argument("--heartbeat", default=None)
    ap.add_argument("--trace", default=None)
    args = ap.parse_args()
    if args.go == args.dry_run:
        sys.exit("say --go or --dry-run")
    if args.go and not S.SLEEVE_MODEL_CHECKED:
        sys.exit("SLEEVE_MODEL_CHECKED is off")
    guard = None
    if args.dry_run:
        from remove_parts import SimPiper
        raw = SimPiper()
        if args.heartbeat:
            guard = stop_guard.Guard(args.heartbeat)
    else:
        if not os.path.exists("/sys/class/net/can0"):
            sys.exit("can0 is missing: run this on mpzy, through arm_power.py run")
        from piper_sdk import C_PiperInterface_V2
        raw = C_PiperInterface_V2("can0")
        raw.ConnectPort()
        guard = stop_guard.Guard(args.heartbeat or S.HEARTBEAT)
    piper = raw
    if guard:
        guard.attach(raw, S.SPEED_PERCENT)
        try:
            age = guard.require_fresh()
        except stop_guard.Halt as e:
            sys.exit(f"{e}: is campaign_watch.py running on the runner? Nothing sent.")
        print(f"heartbeat ok ({age:.1f} s old); the guard checks it every 20 ms", flush=True)
        guard.start_watchdog()
        piper = stop_guard.GuardedPiper(raw, guard)
    if not UD.wait_for_feedback(piper):
        sys.exit("no joint feedback: is the arm powered (arm_power.py run)?")
    for f in (CMD_FILE, STATUS_FILE):
        try:
            os.remove(f)
        except OSError:
            pass
    arm = A.Arm(piper, guard)
    arm.record()
    jog = Jog(arm, guard, load_mesh(), args.dry_run, raw)
    rc = 2
    try:
        arm.start()
        rc = jog.loop()
    except stop_guard.Halt as e:
        print(f"HALTED while rising: {e}. Holding; waiting for 'release' then commands.", flush=True)
        jog.halted = str(e)
        rc = jog.loop()
    except A.ArmError as e:
        print(f"STOPPED: {e}", flush=True)
        traceback.print_exc()
        if arm.enabled:
            print("holding where it is; send commands (the loop is still running)", flush=True)
            jog.halted = None
            rc = jog.loop()
    finally:
        arm.stop_record()
        if args.trace:
            json.dump({"columns": ["t", "step", "J1", "J2", "J3", "J4", "J5", "J6", "gripper_mm",
                                   "A1", "A2", "A3", "A4", "A5", "A6"], "trace": arm.trace,
                       "moves": arm.moves}, open(args.trace, "w"))
        if guard:
            guard.stop_watchdog()
    return rc


if __name__ == "__main__":
    sys.exit(main())
