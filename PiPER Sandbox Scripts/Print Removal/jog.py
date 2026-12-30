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

Finding the plate by touch, then sweeping at that height (Sterling, issue 119, 2026-12-30
15:51 UTC: the sweeps through the clips moved nothing, so the sleeves were probably higher, or
further off sideways, than the model says):

    <n> touch DOWN [STEP]   straight down (pitch and J6 held) in steps of STEP mm (at most
                            TOUCH_STEP_MAX_MM, default 0.5) at TOUCH_MM_S, at most DOWN mm in all
                            (at most TOUCH_DOWN_MAX_MM), and stops at the first sign of contact.
                            After each step the arm settles and jog.py compares, with what it
                            measured just before the first step: how far the measured lowest tip
                            is above the commanded one (TOUCH_LAG_MM), and each joint's settled
                            current (TOUCH_SETTLED_A). During each step, a joint over its
                            current just before the step by TOUCH_EXTRA_A stops it at once. On
                            contact it backs up TOUCH_BACKOFF_MM. The lowest tip may go down to
                            TOUCH_MAX_BELOW_MODEL_MM below the modelled plate, never further, and
                            never over a target clip's footprint
    <n> plateat H           the plate, as found by touch, is H mm above the modelled plate
                            (negative: below). From then on the sleeves may go down to
                            H + SWEEP_ABOVE_PLATE_MIN_MM (they otherwise stay 1.5 mm over the
                            model), for sweeps. "plateat none" forgets it
    <n> sweep dX dY         a long horizontal stroke in plate axes, at most SWEEP_MAX_MM, at
                            SWEEP_MM_S, with a target set, holding the lowest tip's height along
                            the whole stroke (rel and push let it sink 0.5-1 mm per 5 mm with
                            J5 at its cap). Stopped by the push's current allowance

The housing, set down on the table on 2026-12-30 at about arm (242, -20), is a keep-out box
(its mesh where the front camera sees it, HOUSING_TABLE_LINE, plus HOUSING_BOX_MARGIN_MM) that
everything stays PART_CLEARANCE_MM from. While a clip is held, its mesh (where "moved" last put
it) is carried in the checks instead of the housing's.

The housing as a tool (Sterling, issue 119, 2026-12-30 18:13 UTC: pick it up and use it to push
clip 2, which the sleeves alone can't reach past the gantry's keep-out):

    <n> target housing      the housing on the table leaves the checks, so the sleeves may touch
                            it (clip 1 lies beside it, off the plate, and isn't checked)
    <n> housing x y yaw     where the housing stands on the table (model arm frame): the middle
                            of its flat face's bottom edge, and the direction from its shelf end
                            to its barrel end. Its mesh is placed there, for the grip and the box
    <n> grip ...            with target housing: once it squeezes, the housing's mesh, from where
                            it stood, moves with the tool in every check (keep-outs with their
                            margins, the table, the other parts, the plate). The target can then
                            change (target clip2) while it's held. touch, sweep and push work
                            with it held: they go by the lowest point of the sleeves' tips and
                            the held part, and the held part may go down to the plate found by
                            touch (plateat), like the tips. A held part never presses down on a
                            target clip
    <n> open ...            lets go: the housing's mesh, where it was let go (dropped onto the
                            table), becomes its new keep-out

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
import statistics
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
# Touch (2026-12-30 15:51 UTC). The contact limits are deliberately small: a 0.5 mm step into
# the plate is the most it can press before the next check.
TOUCH_STEP_MAX_MM = 1.0
TOUCH_DOWN_MAX_MM = 10.0
TOUCH_MM_S = 0.5
TOUCH_SETTLE_S = 0.4
TOUCH_SAMPLES = 10               # median of this many readings (joints and currents), 20 ms apart
# The baseline is taken after the first step, not before it: the joints' backlash swallows the
# first 0.5 mm after a move up (2026-12-30 16:40 UTC: 0.5 mm steps after the 2 mm back-off read
# +0.46 to +1.38 mm of "lag" in free air), and J2's settled current wanders by up to 0.43 A.
# The joints also move in stick-slip jumps of about 0.5 mm (16:58 and 17:05 UTC: free-air lag
# -0.14 to +0.76 mm), but in free air the measured tip always dropped at least 0.5 mm over any
# two 0.5 mm steps. On the plate it stops. So contact is the measured tip dropping less than
# TOUCH_STALL_MM over the last two steps, or the lag over TOUCH_LAG_HARD_MM.
TOUCH_STALL_MM = 0.25
TOUCH_LAG_HARD_MM = 1.2          # the measured lowest tip this much higher than commanded,
                                 # beyond what it was after the first step
TOUCH_SETTLED_A = (0.4, 0.8, 0.4, 0.4, 0.4, 0.4)   # a settled current this far from then: contact
TOUCH_EXTRA_A = (0.5, 0.6, 0.5, 0.5, 0.5, 0.5)     # during a step: stop at once (2 samples)
TOUCH_BACKOFF_MM = 2.0
TOUCH_MAX_BELOW_MODEL_MM = 15.0  # the lowest tip never below this under the modelled plate
SWEEP_MAX_MM = 80.0
SWEEP_MM_S = 2.0
SWEEP_ABOVE_PLATE_MIN_MM = 0.5   # after plateat: the lowest tip at least this over the found plate
# Auto-resume after a stop that no person asked for (2026-12-30 15:51 UTC): a GitHub read that
# timed out, a heartbeat over 5 s old, a dropped connection. If the watcher says "ok" again
# (it does only when GitHub answered, with no thumbs-down, label or stop comment) steadily for
# AUTO_RESUME_STABLE_S, within AUTO_RESUME_S of the stop, the latch clears by itself. A stop a
# person asked for never clears by itself.
AUTO_RESUME_S = 150.0
AUTO_RESUME_STABLE_S = 4.0
AUTO_REASONS = ("[auto]", "heartbeat ", "no heartbeat file", "heartbeat file unreadable",
                "heartbeat has no receive time", "heartbeat connection closed",
                "heartbeat receiver got signal", "unreadable heartbeat line")
TARGET_TOP_MARGIN_MM = 3.0       # around and above the target clip: no sleeve tip lowered into it
# The housing standing on the table since 2026-12-30 03:42 UTC (set down at about arm (242, -20)).
# Front camera, full-resolution still at 18:16 UTC, projected onto the table (z = 0): the bottom
# edge of its flat face runs from its barrel end at (285.3, -68.3) to its shelf end at
# (230.4, 40.2), 121.6 mm (the mesh: 120.4). The barrel, the pads and the camera shelf stand off
# the far side, away from the camera. The arm lands about 12 mm further out along its x than it
# aims here (it was set down aimed at x 242), so the model puts it 12 mm nearer the base.
HOUSING_TABLE_LINE = ((285.3, -68.3), (230.4, 40.2))
HOUSING_TABLE_ERR_MM = (-12.0, 0.0)
HOUSING_BOX_MARGIN_MM = 10.0     # the camera's estimate: the box is the mesh's, this much bigger
HOUSING_FACE_X, HOUSING_MID_Y = 60.8, 90.0   # the mesh's flat face, and the middle of its length
CLIPS = {"clip1": "clip 1", "clip2": "clip 2"}


def load_mesh():
    return json.load(open(os.path.join(HERE, "parts_plate.json")))["parts"]


def clip_box(mesh, key, offset=(0.0, 0.0)):
    """A clip's arm-frame box, where the slicer put it plus offset (plate mm)."""
    v = mesh[key]["v"]
    dX, dY = offset
    return S._plate_box(min(p[0] for p in v) + dX, min(p[1] for p in v) + dY, 0.0,
                        max(p[0] for p in v) + dX, max(p[1] for p in v) + dY, max(p[2] for p in v))


def housing_pose_from_camera():
    (ax, ay), (bx, by) = HOUSING_TABLE_LINE
    ex, ey = HOUSING_TABLE_ERR_MM
    return ((ax + bx) / 2 + ex, (ay + by) / 2 + ey, math.degrees(math.atan2(ay - by, ax - bx)))


def housing_points(mesh, pose, step=3):
    """The housing's mesh standing on the table, arm frame: pose = (x, y, yaw), the middle of its
    flat face's bottom edge and the direction from its shelf end (mesh Y 29.8) to its barrel end
    (mesh Y 150.2). Mesh +X (off the flat face, toward the pads) is that direction turned -90."""
    x, y, yaw = pose
    u = (math.cos(math.radians(yaw)), math.sin(math.radians(yaw)))
    w = (u[1], -u[0])
    out = []
    for p in mesh["body"]["v"][::step]:
        X, Y = p[0] - HOUSING_FACE_X, p[1] - HOUSING_MID_Y
        out.append([x + X * w[0] + Y * u[0], y + X * w[1] + Y * u[1], p[2]])
    return out


def points_box(pts, margin=0.0, floor=None):
    return (min(p[0] for p in pts) - margin, min(p[1] for p in pts) - margin,
            (min(p[2] for p in pts) if floor is None else floor),
            max(p[0] for p in pts) + margin, max(p[1] for p in pts) + margin,
            max(p[2] for p in pts) + margin)


def clip_points(mesh, key, offset=(0.0, 0.0), step=2):
    """A clip's vertices, arm frame, where the slicer put it plus offset (plate mm)."""
    return [list(S.plate_to_arm(p[0] + offset[0], p[1] + offset[1], p[2])) for p in mesh[key]["v"][::step]]


def A_slashed(values, fmt="{:.1f}"):
    return "/".join(fmt.format(v) for v in values)


def auto_resumable(reason):
    """True if a stop's reason is one no person asked for (see AUTO_REASONS)."""
    r = (reason or "").strip()
    if r.startswith("stop signal: "):
        r = r[len("stop signal: "):]
    if r.startswith("not starting"):
        return False
    return r.startswith(AUTO_REASONS)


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
        self.held_what = None       # "housing", a clip key, or None
        self.housing_pose = housing_pose_from_camera()
        # on the table (None: held, or no mesh given, as in the stop-signal tests)
        self.housing_pts = housing_points(mesh, self.housing_pose) if "body" in mesh else None
        self.halted = None
        self.halted_t = None        # monotonic time of the stop
        self.ok_since = None        # monotonic time the heartbeat turned ok again after it
        self.plate_at = None        # the plate found by touch, mm above the modelled plate
        self.last_n = 0
        self.last = {"result": "started"}

    @property
    def targets(self):
        if self.target is None:
            return []
        if self.target == "housing":
            return []
        return [k for k in (CLIPS if self.target == "both" else [self.target]) if k not in self.gone]

    @property
    def housing_box(self):
        if self.housing_pts is None:
            return None
        return points_box(self.housing_pts, HOUSING_BOX_MARGIN_MM, floor=0.0)

    @property
    def on_plate(self):
        """The obstacles every move keeps PART_CLEARANCE_MM from: the clips still on the plate
        except the target(s), and the housing on the table."""
        out = [(CLIPS[k], clip_box(self.mesh, k, self.offsets[k]))
               for k in CLIPS if k not in self.gone and k not in self.targets]
        if self.housing_pts is not None and self.target != "housing":
            out.append(("the housing on the table", self.housing_box))
        return out

    def presses_target(self, q, gap):
        """A sleeve tip over a target clip's footprint, under its top + margin."""
        m = TARGET_TOP_MARGIN_MM
        held = [("held part", p, 0.0) for p in (self.carried(q) or [])]
        for k in self.targets:
            x0, y0, z0, x1, y1, z1 = clip_box(self.mesh, k, self.offsets[k])
            for n, p, rad in K.body_points(q, gap) + held:
                if n not in ("sleeve tip", "held part"):
                    continue
                if x0 - m - rad <= p[0] <= x1 + m + rad and y0 - m - rad <= p[1] <= y1 + m + rad \
                        and p[2] - rad < z1 + m:
                    return (f"a {n} point would be {p[2] - rad - z1:.1f} mm above the top of "
                            f"{CLIPS[k]} (a target), over it: don't press down on it")
        return None

    # ------------------------------------------------------------ reading
    def gap(self):
        return max(self.arm.gripper_mm() - S.GRIPPER_CLOSED_READING_MM, 0.0)

    def low_tip(self, q, gap):
        """The lowest point of the sleeves' tips and of a held part, mm over the modelled plate."""
        low = min(p[2] for n, p, _ in K.body_points(q, gap) if n == "sleeve tip")
        held = self.carried(q)
        if held:
            low = min(low, min(p[2] for p in held))
        return low - S.PLATE_TOP_Z

    def low_sleeve(self, q, gap):
        return min(p[2] for n, p, _ in K.body_points(q, gap) if n == "sleeve tip") - S.PLATE_TOP_Z

    def over_bed(self, q):
        x0, y0, _, x1, y1, _ = S.BED_BOX
        for c in [K.tips_centre(q)] + (self.carried(q) or [])[::10]:
            if x0 - 40 <= c[0] <= x1 + 40 and y0 - 40 <= c[1] <= y1 + 40:
                return True
        return False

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
               "low_sleeve_over_plate_mm": round(self.low_sleeve(q, gap), 1),
               "held": self.held_what, "housing_pose": [round(v, 1) for v in self.housing_pose],
               "housing_on_table": self.housing_pts is not None,
               "near": self.near(q, gap),
               "pitch_deg": round(K.reach_and_pitch(q)[2], 1),
               "finger_yaw_plate_deg": round(K.wrap90(K.finger_yaw(q) - S.PLATE_POSE[3]), 1),
               "gripper_reading_mm": round(self.arm.gripper_mm(), 2), "gap_mm": round(gap, 1),
               "gripper_effort_nm": round(self.arm.gripper_effort(), 3),
               "amps": [round(a, 2) for a in self.arm.amps()],
               "holding": self.held_local is not None, "halted": self.halted,
               "target": self.target, "plate_at": self.plate_at, "offsets": self.offsets, "gone": sorted(self.gone),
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
    @property
    def tip_floor(self):
        """How low (mm over the modelled plate) the sleeves may go: 1.5 by default, or just over
        the plate found by touch."""
        if self.plate_at is None:
            return None
        return max(self.plate_at + SWEEP_ABOVE_PLATE_MIN_MM, -TOUCH_MAX_BELOW_MODEL_MM)

    def check(self, path, gap, tip_floor="default"):
        if tip_floor == "default":
            tip_floor = self.tip_floor
        held_now = self.carried(path[0])
        # a part picked up off the table starts on it: it may stay as low as it is now, never lower
        table_floor = (max(-0.5, min(p[2] for p in held_now) - 0.5) if held_now else None)
        for q in (path[1:] if len(path) > 1 else path)[::2] + [path[-1]]:  # not where it is now
            bad = K.problems(q, gap, grasping=True, carried=self.carried(q),
                             on_plate=self.on_plate, set_down=True, tip_floor=tip_floor,
                             carried_table_floor=table_floor)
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

    # ------------------------------------------------------------ touch and sweep
    def settled(self):
        """Joints and |currents|, each the median of TOUCH_SAMPLES readings after settling."""
        time.sleep(TOUCH_SETTLE_S)
        qs, amps = [], []
        for _ in range(TOUCH_SAMPLES):
            qs.append(self.arm.joints())
            amps.append([abs(a) for a in self.arm.amps()])
            time.sleep(0.02)
        return ([statistics.median(c) for c in zip(*qs)], [statistics.median(c) for c in zip(*amps)])

    def commanded(self, fallback):
        last = getattr(UD, "last_target", None)
        q = last[0] if last and last[0] is not None else None
        return list(q) if q is not None and max(abs(a - b) for a, b in zip(q, fallback)) < 2.0 \
            else list(fallback)

    def touch(self, down, step):
        if not 0 < step <= TOUCH_STEP_MAX_MM:
            return f"refused: a touch step is more than 0 and at most {TOUCH_STEP_MAX_MM:g} mm", None
        if not 0 < down <= TOUCH_DOWN_MAX_MM:
            return f"refused: a touch goes down more than 0 and at most {TOUCH_DOWN_MAX_MM:g} mm", None
        q0 = self.arm.joints()
        gap = self.gap()
        if not self.over_bed(q0):
            return "refused: touch only over the bed", None
        pitch = K.reach_and_pitch(q0)[2]
        qm, a0 = self.settled()
        cmd = self.commanded(qm)
        lag0 = self.low_tip(qm, gap) - self.low_tip(cmd, gap)
        start_tcp = K.tcp(cmd)
        first_cmd = cmd
        steps, q_cmd, contact, why = [], cmd, None, None
        n = math.ceil(down / step - 1e-9)
        for k in range(1, n + 1):
            dz = min(k * step, down)
            end = [start_tcp[0], start_tcp[1], start_tcp[2] - dz]
            try:
                path = K.line(q_cmd, K.tcp(q_cmd), end, 0.25, None, q0[5], pitch)
            except K.IKError as e:
                why = f"refused at step {k}: {e}"
                break
            low = self.low_tip(path[-1], gap)
            if low < -TOUCH_MAX_BELOW_MODEL_MM - 1e-6:
                why = (f"stopped before step {k}: the lowest tip would be {low:.1f} mm, under the "
                       f"limit of {-TOUCH_MAX_BELOW_MODEL_MM:g} mm below the modelled plate")
                break
            bad = self.presses_target(path[-1], gap)
            if bad:
                why = f"refused at step {k}: {bad}"
                break
            path[0] = self.arm.joints()
            bad = self.check(path, gap, tip_floor=-TOUCH_MAX_BELOW_MODEL_MM)
            if bad:
                why = f"refused at step {k}: {bad}"
                break
            res = self.arm.follow(path, "touch", mm_s=TOUCH_MM_S, deg_s=S.JOINT_DEG_S,
                                  extra_a=TOUCH_EXTRA_A)  # (extra_a: the same ceiling, held or not)
            q_cmd = path[-1]
            qm, a = self.settled()
            lag = self.low_tip(qm, gap) - self.low_tip(q_cmd, gap) - lag0
            da = [x - y for x, y in zip(a, a0)]
            rec = {"k": k, "cmd_low_tip": round(low, 2), "meas_low_tip": round(self.low_tip(qm, gap), 2),
                   "lag_mm": round(lag, 2), "d_amps": [round(v, 2) for v in da]}
            steps.append(rec)
            if k == 1 and n > 1 and not res:  # the first step takes up the backlash: baseline here
                lag0 = self.low_tip(qm, gap) - self.low_tip(q_cmd, gap)
                a0 = a
                rec["baseline"] = True
                print(f"  touch 1: lowest tip commanded {low:.2f} mm, measured {rec['meas_low_tip']:.2f}"
                      " (baseline taken here)", flush=True)
                continue
            print(f"  touch {k}: lowest tip commanded {low:.2f} mm, measured "
                  f"{rec['meas_low_tip']:.2f}, lag {lag:+.2f} mm, d_amps {A_slashed(da, '{:+.2f}')}",
                  flush=True)
            signs = []
            if res:
                signs.append(f"during the step: {res[1]}")
            if lag > TOUCH_LAG_HARD_MM:
                signs.append(f"the tip is {lag:.2f} mm above where it was sent")
            if len(steps) >= 3:  # (steps[0], the baseline, counts as the reference)
                ref = steps[-3]
                dropped = ref["meas_low_tip"] - rec["meas_low_tip"]
                sent = ref["cmd_low_tip"] - rec["cmd_low_tip"]
                if sent >= 0.9 and dropped < TOUCH_STALL_MM:
                    signs.append(f"the tip went down only {dropped:.2f} mm while sent {sent:.2f} mm down")
            over = [j for j in range(6) if abs(da[j]) > TOUCH_SETTLED_A[j]]
            if over:
                signs.append("settled current changed: " + ", ".join(f"J{j + 1} {da[j]:+.2f} A" for j in over))
            if signs:
                contact = {"step": k, "cmd_low_tip": round(low, 2), "meas_low_tip": rec["meas_low_tip"],
                           "prev_cmd_low_tip": steps[-2]["cmd_low_tip"] if len(steps) > 1
                           else round(self.low_tip(first_cmd, gap), 2), "signs": signs}
                break
        extra = {"touch_steps": steps, "touch_contact": contact, "touch_lag0_mm": round(lag0, 2),
                 "touch_amps0": [round(v, 2) for v in a0]}
        backed = ""
        if contact or steps:
            if contact:  # back off up, straight, at the touch speed
                here = self.arm.joints()
                up_end = K.tcp(q_cmd)
                up_end = [up_end[0], up_end[1], up_end[2] + TOUCH_BACKOFF_MM]
                try:
                    path = K.line(q_cmd, K.tcp(q_cmd), up_end, 0.25, None, q0[5], pitch)
                    path[0] = here
                    r = self.arm.follow(path, "touch: back off", mm_s=1.0, deg_s=S.JOINT_DEG_S)
                    backed = f"; backed off {TOUCH_BACKOFF_MM:g} mm" + (f" (HELD: {r[1]})" if r else "")
                except K.IKError as e:
                    backed = f"; couldn't plan the back-off ({e}): holding"
        if contact:
            return (f"CONTACT at step {contact['step']}: lowest tip measured {contact['meas_low_tip']} mm, "
                    f"commanded {contact['cmd_low_tip']} mm over the modelled plate (the step before: "
                    f"{contact['prev_cmd_low_tip']}); "
                    + "; ".join(contact["signs"]) + backed), extra
        return (f"no contact{(': ' + why) if why else ''}; lowest tip commanded "
                f"{steps[-1]['cmd_low_tip'] if steps else round(self.low_tip(cmd, gap), 2)} mm"), extra

    def sweep(self, dX, dY):
        if self.target is None:
            return "refused: sweep needs a target (target clip1, clip2 or both)", None
        L = math.hypot(dX, dY)
        if not 0 < L <= SWEEP_MAX_MM + 1e-6:
            return f"refused: a sweep is more than 0 and at most {SWEEP_MAX_MM:g} mm", None
        q0 = self.arm.joints()
        gap = self.gap()
        c, s_ = math.cos(math.radians(S.PLATE_POSE[3])), math.sin(math.radians(S.PLATE_POSE[3]))
        d = [c * dX - s_ * dY, s_ * dX + c * dY]
        pitch = K.reach_and_pitch(q0)[2]
        z_low0 = self.low_tip(q0, gap)
        start = K.tcp(q0)
        n = max(2, math.ceil(L / 1.0))
        path, q, worst = [q0], q0, 0.0
        try:
            for k in range(1, n + 1):
                p = [start[0] + d[0] * k / n, start[1] + d[1] * k / n, start[2]]
                for _ in range(5):  # hold the lowest tip's height, not the TCP's
                    qk = K.ik(p, None, q, q0[5], pitch)
                    err = self.low_tip(qk, gap) - z_low0
                    if abs(err) < 0.05:
                        break
                    p[2] -= err
                worst = max(worst, abs(err))
                path.append(qk)
                q = qk
        except K.IKError as e:
            return f"refused: {e}", None
        if worst > 0.3:
            return f"refused: couldn't hold the lowest tip's height (off by {worst:.2f} mm)", None
        bad = self.check(path, gap)
        if bad:
            return f"refused: {bad}", None
        why = self.arm.follow(path, "sweep", mm_s=SWEEP_MM_S, gripping=False, deg_s=S.JOINT_DEG_S,
                              extra_a=PUSH_EXTRA_A)
        mv = self.arm.moves[-1] if self.arm.moves else {}
        extra = {"peak_a": [round(a, 2) for a in mv.get("peak", [])],
                 "jump_a": [round(a, 2) for a in mv.get("jump", [])], "mm_s": SWEEP_MM_S,
                 "sweep_low_tip_mm": round(z_low0, 2)}
        if why:
            return f"HELD: {why[1]}", extra
        return "done", extra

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
            if k not in CLIPS and k not in ("both", "housing"):
                return f"refused: no clip {k!r} (clip1, clip2, both, housing or none)", None
            if self.held_local is not None and self.held_what != "housing":
                return "refused: let go first", None
            if k == "housing" and self.housing_pts is None:
                return "refused: the housing isn't on the table (it's held)", None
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
        if verb == "housing":
            if self.held_what == "housing":
                return "refused: the housing is held", None
            self.housing_pose = (float(words[1]), float(words[2]), float(words[3]))
            self.housing_pts = housing_points(self.mesh, self.housing_pose)
            bad = K.problems(q0, gap, grasping=True, carried=self.carried(q0), on_plate=self.on_plate)
            return (f"housing on the table at {self.housing_pose}, box "
                    f"{[round(v) for v in self.housing_box]}"
                    + (f"; NOTE where the arm is now: {bad[0]}" if bad else "")), None
        if verb == "touch":
            down = float(words[1])
            step = float(words[2]) if len(words) > 2 else 0.5
            return self.touch(down, step)
        if verb == "plateat":
            if words[1].lower() == "none":
                self.plate_at = None
                return "plateat: none (the sleeves stay 1.5 mm over the modelled plate)", None
            h = float(words[1])
            if not -TOUCH_MAX_BELOW_MODEL_MM <= h <= 20.0:
                return f"refused: plateat between {-TOUCH_MAX_BELOW_MODEL_MM:g} and 20 mm", None
            self.plate_at = h
            return (f"plateat {h:+.2f} mm: the sleeves may go down to {self.tip_floor:+.2f} mm over "
                    f"the modelled plate"), None
        if verb == "sweep":
            return self.sweep(float(words[1]), float(words[2]))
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
            if squeezed and self.held_local is None:
                R, p = K.tool(self.arm.joints())
                if self.target == "housing":
                    pts, self.held_what = self.housing_pts, "housing"
                    self.housing_pts = None
                else:
                    pts = (clip_points(self.mesh, self.target, self.offsets[self.target])
                           if self.target in CLIPS else [])  # (none or both: holding, nothing carried in the checks)
                    self.held_what = self.target
                self.held_local = [mat_t_vec(R, [a - b for a, b in zip(v, p)]) for v in pts]
            return (f"gripper at {got:.2f} (gap {got - S.GRIPPER_CLOSED_READING_MM:.1f} mm), effort "
                    f"{eff:+.3f} of {effort:g}: {'SQUEEZING (holding)' if squeezed else 'no squeeze'}"), None
        elif verb == "open":
            reading = float(words[1])
            got = self.arm.gripper_to(reading, OPEN_EFFORT_NM)
            if self.dry_run and self.raw is not None:
                self.raw.object_width = None
            if self.held_what == "housing":  # where it was let go, dropped onto the table
                pts = self.carried(self.arm.joints())
                zmin = min(p[2] for p in pts)
                self.housing_pts = [[p[0], p[1], p[2] - zmin] for p in pts]
                if self.target == "housing":
                    self.target = None
            self.held_local = None
            self.held_what = None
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

    def set_halted(self, e):
        if not self.halted:
            self.halted_t = time.monotonic()
            self.ok_since = None
            self.resume_given_up = False
        self.halted = str(e)

    def maybe_resume(self):
        """After a stop no person asked for: clear it once the heartbeat has been ok again for
        AUTO_RESUME_STABLE_S, if that happens within AUTO_RESUME_S of the stop."""
        if not self.guard or self.halted_t is None:
            return
        reason = (self.guard.tripped or {}).get("reason") or self.halted
        if not auto_resumable(reason):
            return
        now = time.monotonic()
        if now - self.halted_t > AUTO_RESUME_S:
            if not getattr(self, "resume_given_up", False):
                self.resume_given_up = True
                self.status(self.last_n, f"HALTED and not resuming by itself: {AUTO_RESUME_S:g} s "
                            f"passed without a steady ok ({reason}); needs a person")
            return
        ok, _, _ = self.guard.status()
        if not ok:
            self.ok_since = None
            return
        self.ok_since = self.ok_since or now
        if now - self.ok_since >= AUTO_RESUME_STABLE_S and self.guard.release(f"auto: {reason}"):
            held = now - self.halted_t
            self.halted = self.halted_t = self.ok_since = None
            self.status(self.last_n, f"resumed by itself after {held:.1f} s (the stop was: {reason}); "
                        "holding, waiting for the next command")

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
                    self.set_halted(e)
                    self.status(self.last_n, f"HALTED (holding, motors on): {e}")
            if self.halted:
                self.maybe_resume()
            if len(words) < 2 or not words[0].isdigit() or int(words[0]) != self.last_n + 1:
                time.sleep(IDLE_POLL_S)
                continue
            n, cmd = int(words[0]), words[1:]
            self.last_n = n
            if self.halted:
                if cmd[0] == "release" and self.guard.release(f"jog command {n}"):
                    self.halted = self.halted_t = self.ok_since = None
                    self.status(n, "released")
                else:
                    self.status(n, f"refused: halted ({self.halted}); needs 'release' with a fresh heartbeat")
                continue
            try:
                result, extra = self.do(n, cmd)
            except stop_guard.Halt as e:
                self.set_halted(e)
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
        jog.set_halted(e)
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
