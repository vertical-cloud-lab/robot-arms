"""Take the finished camera housing and its two clips (issue 119) off the A1 mini's plate and
set them on the table, one small step at a time.

This is the only arm script allowed over the A1 mini's bed (pr_settings.py says what that
loosens and what it doesn't). It needs the stop signal: campaign_watch.py on the runner
feeding hb_receiver.py on mpzy. Without a fresh "ok" heartbeat it won't start, and a stop, or
a heartbeat over 5 s old, halts and holds the arm (motors on) at any moment (stop_guard.py).

    python3 remove_parts.py --plan                  # the plan and its checks; no arm
    python3 remove_parts.py --dry-run --trace t.json # the whole job on the simulated arm
    cd ~/print_removal/"Print Removal" && ~/piper-venv/bin/python ~/arm_power.py run -- \\
        ~/piper-venv/bin/python remove_parts.py --go  # the real arm (leg 2 only)

The steps, each behind a wait at the gate (--gate, on by default with --go): the arm holds
still, the person or agent running it looks at fresh frames from both cameras and writes
"go N" to STEP_GATE to carry on, or "park" to give up and park. At the step after "above"
(the arm is then over the part) "go N shift dx dy" moves the grasp by dx, dy (plate mm, at
most SHIFT_MAX_MM in total, from the measured position; no turn): the part is re-planned and re-checked, the
arm moves over, and the same step waits again.

    first        turn the base 10 deg toward the printer and back, in free space
    for each part with a safe grasp (only the housing: pr_settings.py says why not the clips):
      above      over the empty plate in front of it, the sleeves open
      down       down in front of it (tips 12 mm above the plate), then along its wall with a
                 sleeve either side (not touching)
      grip       close on it, then check the gripper's reading matches the part
      rock       turn the wrist rock_deg each way and back, gripping
      lift       straight up lift_mm at LIFT_MM_S, gripping; checks it's still held
      out        back the way it came, gripping
      carry      up and round to above the part's spot on the table
      set down   down until it's SET_DOWN_GAP_MM above the table, let go, back up
    park         back to READY, down onto the rest, motors off

If a grasp misses (the gripper closes past the part) it opens, backs out and tries once
more; at most TRY_LIMIT tries per part. A snag (a spike, a stall, a current over the lift
ceiling) holds the arm and waits at the gate for "park". A stop holds it (motors on) and
waits until the stop is released (the heartbeat must be ok again, i.e. Sterling has replied
and the watcher has been released) and "park" is written; it never resumes by itself.
"""
import argparse
import json
import math
import os
import random
import sys
import time

import pr_kin as K
import pr_settings as S
import stop_guard

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Arm Control"))
import Up_and_Down as UD  # noqa: E402


# ---------------------------------------------------------------- the parts' shapes
def load_parts(path=os.path.join(HERE, "parts_plate.json")):
    return json.load(open(path))["parts"]


def surface_points(mesh, z_lo, z_hi, per_mm2=1.0, seed=1):
    """Points spread over a part's surface (plate mm) between two heights."""
    rnd = random.Random(seed)
    v, out = mesh["v"], []
    for a, b, c in mesh["t"]:
        A, B, C = v[a], v[b], v[c]
        if max(A[2], B[2], C[2]) < z_lo or min(A[2], B[2], C[2]) > z_hi:
            continue
        ab = [B[i] - A[i] for i in range(3)]
        ac = [C[i] - A[i] for i in range(3)]
        cr = K.cross(ab, ac)
        area = 0.5 * math.sqrt(K.dot(cr, cr))
        n = max(1, int(area * per_mm2 + rnd.random()))
        for _ in range(n):
            r1, r2 = rnd.random(), rnd.random()
            if r1 + r2 > 1:
                r1, r2 = 1 - r1, 1 - r2
            p = [A[i] + r1 * ab[i] + r2 * ac[i] for i in range(3)]
            if z_lo <= p[2] <= z_hi:
                out.append(p)
    return out


def grasp_on_part(points, centre, angle_deg, half_width=S.SLEEVE_WIDTH_MM / 2):
    """Where the sleeves meet the part, closing along angle_deg (plate frame) near centre:
    (centre, gap, contact A, contact B), plate mm. Only points within the sleeves' width of
    the closing line count; the line is re-centred on them twice."""
    u = (math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg)))
    w = (-u[1], u[0])
    cu = centre[0] * u[0] + centre[1] * u[1]
    cw = centre[0] * w[0] + centre[1] * w[1]
    for _ in range(3):
        near = [(p[0] * u[0] + p[1] * u[1], p[0] * w[0] + p[1] * w[1]) for p in points]
        near = [(a, b) for a, b in near if abs(b - cw) <= half_width - 2.0]
        lo = min(near)
        hi = max(near)
        cu = (lo[0] + hi[0]) / 2
        cw = (lo[1] + hi[1]) / 2
    c = (cu * u[0] + cw * w[0], cu * u[1] + cw * w[1])
    pa = (lo[0] * u[0] + lo[1] * w[0], lo[0] * u[1] + lo[1] * w[1])
    pb = (hi[0] * u[0] + hi[1] * w[0], hi[0] * u[1] + hi[1] * w[1])
    return c, hi[0] - lo[0], pa, pb


# ---------------------------------------------------------------- the plan
def seg(label, path, gate=None, mm_s=S.NEAR_MM_S, gripping=False, gap=None, grasping=False,
        carried=False, deg_s=S.JOINT_DEG_S, allow_shift=False, action=None, set_down=False):
    """One step of the job: a move along path (joint angles), or an action on the gripper."""
    return {"label": label, "path": path, "gate": gate, "mm_s": mm_s, "gripping": gripping,
            "gap": gap, "grasping": grasping, "carried": carried, "deg_s": deg_s,
            "allow_shift": allow_shift, "action": action, "set_down": set_down}


class Plan:
    """Every pose of the job, worked out and checked before anything moves."""

    def __init__(self, parts_mesh, shifts=None, only=None, ready=None):
        self.mesh = parts_mesh
        self.shifts = shifts or {}
        self.ready = ready or READY_GUESS
        self.skipped = [part for part in S.PARTS if "skip" in part]
        self.parts = []
        for part in S.PARTS:
            if "skip" in part or only not in (None, part["name"]):
                continue
            built = self._part(part)
            # the parts still on the plate while this one is handled: later ones and skipped ones
            later = S.PARTS[S.PARTS.index(part) + 1:]
            built["on_plate"] = [(o["name"], self.part_box(o)) for o in S.PARTS
                                 if o is not part and (o in later or "skip" in o)]
            self.parts.append(built)

    def part_box(self, part):
        """A part's bounding box as it sits on the plate, arm frame."""
        v = self.mesh[part["mesh"]]["v"]
        dX, dY = self.shifts.get(part["name"], (0.0, 0.0))
        return S._plate_box(min(p[0] for p in v) + dX, min(p[1] for p in v) + dY, 0.0,
                            max(p[0] for p in v) + dX, max(p[1] for p in v) + dY, max(p[2] for p in v))

    def _tcp_for_low_tip(self, xy, tip_z, yaw, j6, gap, seed=None):
        """The TCP target (and joints) that put the sleeves' lowest corner tip_z above the plate."""
        z = S.PLATE_TOP_Z + tip_z + (S.FINGERTIP_MM - S.TCP_MM)
        q = None
        for _ in range(8):
            q = K.ik((xy[0], xy[1], z), yaw, seed, j6)
            low = min(p[2] for n, p, _ in K.body_points(q, gap) if n == "sleeve tip") - S.PLATE_TOP_Z
            if abs(low - tip_z) < 0.05:
                break
            z += tip_z - low
        return [xy[0], xy[1], z], q

    def _part(self, part):
        mesh = self.mesh[part["mesh"]]
        name, h = part["name"], part["height_mm"]
        pts = surface_points(mesh, part["tip_z"], min(h, part["tip_z"] + S.SLEEVE_FLAT_MM))
        X, Y = part["grasp"]
        dX, dY = self.shifts.get(name, (0.0, 0.0))
        if "close_deg" in part:
            angle, j6 = part["close_deg"], None
        else:  # J6 fixed: the closing line comes from the arm's pose at the grasp
            j6 = part["j6_deg"]
            gx, gy, _ = S.plate_to_arm(X, Y)
            angle = K.finger_yaw(K.ik((gx, gy, S.PLATE_TOP_Z + part["tip_z"] + 10), None, None, j6)) \
                - S.PLATE_POSE[3]
        for _ in range(3):  # (with J6 fixed, the closing line's angle moves a little)
            centre, width, pa, pb = grasp_on_part(pts, (X, Y), angle)
            xy = S.plate_to_arm(centre[0] + dX, centre[1] + dY)[:2]
            yaw = None if j6 is not None else S.plate_dir_to_arm(angle)
            tcp, q = self._tcp_for_low_tip(xy, part["tip_z"], yaw, j6, width + 1.0)
            if j6 is None:
                break
            new = K.finger_yaw(q) - S.PLATE_POSE[3]
            if abs(K.wrap90(new - angle)) < 0.2:
                break
            angle = new
        J6 = q[5]
        grasp_q, gap_open = q, part["open_mm"]
        tips = K.sleeve_tips(q, width + 1.0)
        r, _, pitch = K.reach_and_pitch(q)
        segs = [seg(f"open for {name}", None, action=("open", gap_open))]
        if "slide_from_y" in part:  # down in front of the part, then along it
            fx, fy, _ = S.plate_to_arm(centre[0] + dX, part["slide_from_y"] + dY)
            front = [fx, fy, tcp[2]]
            above = [fx, fy, tcp[2] + part["hover_mm"]]
            above_q = K.ik(above, None, grasp_q, J6)
            front_q = K.ik(front, None, grasp_q, J6)
            segs.append(seg(f"above {name}", K.joint_line(self.ready, above_q, 80),
                            f"above {name}: over the empty plate in front of it, sleeves open "
                            f"{gap_open:.0f} mm", deg_s=S.JOINT_DEG_S, gap=gap_open))
            segs.append(seg(f"down in front of {name}", K.line(above_q, above, front, 2.0, None, J6),
                            f"down in front of {name}: tips to {part['tip_z']:.0f} mm above the plate "
                            f"(check the frames: the sleeves should straddle its wall's line)",
                            mm_s=S.APPROACH_MM_S, gap=gap_open, grasping=True, allow_shift=True))
            segs.append(seg(f"along {name}", K.line(front_q, front, tcp, 2.0, None, J6),
                            f"along {name}: {math.dist(front, tcp):.0f} mm, the sleeves either side of its wall",
                            mm_s=S.APPROACH_MM_S, gap=gap_open, grasping=True))
        else:
            hover = [tcp[0], tcp[1], tcp[2] + (h - part["tip_z"]) + part["hover_mm"]]
            hover_q = K.ik(hover, None, grasp_q, J6)
            segs.append(seg(f"above {name}", K.joint_line(self.ready, hover_q, 80),
                            f"above {name}: sleeves open {gap_open:.0f} mm, tips "
                            f"{part['hover_mm']:g} mm above it", deg_s=S.JOINT_DEG_S, gap=gap_open))
            segs.append(seg(f"down to {name}", K.line(hover_q, hover, tcp, 2.0, None, J6),
                            f"down to {name}: the lower sleeve's tip to {part['tip_z']:g} mm above the plate",
                            mm_s=S.APPROACH_MM_S, gap=gap_open, grasping=True, allow_shift=True))
        segs.append(seg(f"grip {name}", None, f"grip {name}: close until it stops the sleeves (planned contact {width:.1f} mm)",
                        action=("grip", width, part["effort_nm"])))
        if part["rock_deg"]:
            lo, hi = S.J6_RANGE_DEG
            a = min(J6 + part["rock_deg"], hi - 1.0)
            b = max(J6 - part["rock_deg"], lo + 1.0)
            segs.append(seg(f"rock {name}", [grasp_q, [*grasp_q[:5], a], [*grasp_q[:5], b], grasp_q],
                            f"rock {name}: wrist to {a:.0f} and {b:.0f} deg and back, gripping",
                            deg_s=S.PEEL_DEG_S, gripping=True, gap=width, grasping=True, carried=True))
        # from the grip on, the tool keeps the grasp's pitch (and J6), so the part stays as
        # upright as it stood: turning J1 only turns it about the vertical
        hold_pitch = K.reach_and_pitch(grasp_q)[2]
        lift_tcp = [tcp[0], tcp[1], tcp[2] + part["lift_mm"]]
        lift = K.line(grasp_q, tcp, lift_tcp, 1.0, None, J6, hold_pitch)
        segs.append(seg(f"lift {name}", lift, f"lift {name}: {part['lift_mm']:g} mm straight up at "
                        f"{S.LIFT_MM_S:g} mm/s", mm_s=S.LIFT_MM_S, gripping=True, gap=width,
                        grasping=True, carried=True))
        last_q, last_tcp = lift[-1], lift_tcp
        if "slide_from_y" in part:
            out_tcp = [front[0], front[1], lift_tcp[2]]
            out = K.line(last_q, last_tcp, out_tcp, 2.0, None, J6, hold_pitch)
            segs.append(seg(f"out with {name}", out, f"out with {name}: back along its line, "
                            f"{math.dist(lift_tcp, out_tcp):.0f} mm", mm_s=S.APPROACH_MM_S,
                            gripping=True, gap=width, carried=True, grasping=True))
            last_q, last_tcp = out[-1], out_tcp
        # carried: the part's points relative to the flange, fixed once gripped
        R, flange = UD.fk(grasp_q)
        rel = []
        for p in surface_points(mesh, 0.0, h, per_mm2=0.02, seed=2):
            P = S.plate_to_arm(p[0] + dX, p[1] + dY, p[2])
            d = [P[i] - flange[i] for i in range(3)]
            rel.append([sum(R[i][k] * d[i] for i in range(3)) for k in range(3)])

        def carried(qq, rel=rel):
            RR, ff = UD.fk(qq)
            return [[ff[i] + sum(RR[i][k] * v[k] for k in range(3)) for i in range(3)] for v in rel]

        low_off = tcp[2] - min(p[2] for p in carried(grasp_q))  # TCP above the part's bottom
        carry_z = max(last_tcp[2], S.PLATE_TOP_Z + S.CARRY_Z_MM + low_off)
        if carry_z > last_tcp[2] + 1.0:
            up_tcp = [last_tcp[0], last_tcp[1], carry_z]
            segs.append(seg(f"up with {name}", K.line(last_q, last_tcp, up_tcp, 2.0, None, J6, hold_pitch),
                            None, mm_s=S.NEAR_MM_S, gripping=True, gap=width, carried=True,
                            grasping=True))
            last_q, last_tcp = segs[-1]["path"][-1], up_tcp
        tx, ty = part["table"]
        above_table = [tx, ty, carry_z]
        carry = K.swing(last_q, last_tcp, above_table, 0, 0, 4.0, j6=(J6, J6), pitch=hold_pitch)
        segs.append(seg(f"carry {name}", carry, f"carry {name}: round to its spot on the table",
                        mm_s=S.MOVE_MM_S, gripping=True, gap=width, carried=True))
        # down until the part's lowest point is SET_DOWN_GAP_MM above the table, measured at
        # the pose it ends in: the tool leans differently here than at the grasp, so the part
        # arrives tilted and its lowest corner isn't where it was on the plate
        set_tcp = [tx, ty, S.SET_DOWN_GAP_MM + low_off]
        for _ in range(4):
            down = K.line(carry[-1], above_table, set_tcp, 2.0, None, J6, hold_pitch)
            lowest = min(pt[2] for pt in carried(down[-1]))
            if abs(lowest - S.SET_DOWN_GAP_MM) < 0.1:
                break
            set_tcp = [tx, ty, set_tcp[2] + S.SET_DOWN_GAP_MM - lowest]
        segs.append(seg(f"set down {name}", K.line(carry[-1], above_table, set_tcp, 2.0, None, J6, hold_pitch),
                        f"set down {name}: down to {S.SET_DOWN_GAP_MM:g} mm above the table, then let go",
                        mm_s=S.APPROACH_MM_S, gripping=True, gap=width, carried=True, set_down=True))
        segs.append(seg(f"let go of {name}", None, action=("release", width)))
        back = K.line(segs[-2]["path"][-1], set_tcp, [tx, ty, set_tcp[2] + 50.0], 2.0, None, J6, hold_pitch)
        segs.append(seg(f"up from {name}", back, None, mm_s=S.NEAR_MM_S, gap=width + 15.0))
        segs.append(seg(f"{name}: back to READY", K.joint_line(back[-1], self.ready, 80), None,
                        deg_s=S.JOINT_DEG_S, gap=width + 15.0))
        # the part itself, for the sleeves' clearance on the way in (above its brim)
        self_pts = [S.plate_to_arm(x + dX, y + dY, z)
                    for x, y, z in surface_points(mesh, 0.5, h, per_mm2=0.1, seed=4)]
        return {"part": part, "self_pts": self_pts, "angle_plate": angle, "width": width, "contacts": (pa, pb),
                "centre": centre, "tcp": tcp, "q": grasp_q, "tips_z": [t[2] - S.PLATE_TOP_Z for t in tips],
                "lean": 90 + pitch, "reach": r, "gap_open": gap_open, "carried": carried,
                "low_off": low_off, "segments": segs}

    # -------------------------------------------------------------- checks
    @staticmethod
    def self_clearance(p, sg):
        """On the way in (grasping, not yet gripping): how close the sleeves come to the part
        itself, mm, and where."""
        best = (1e9, None)
        pts = p["self_pts"]
        for q in sg["path"][::3] + [sg["path"][-1]]:
            for name, b, rad in K.body_points(q, sg["gap"]):
                if not name.startswith("sleeve"):
                    continue
                near = [pt for pt in pts if abs(pt[0] - b[0]) < 40 and abs(pt[1] - b[1]) < 40]
                for pt in near:
                    d = math.dist(pt, b) - rad
                    if d < best[0]:
                        best = (d, sg["label"])
        return best

    def check(self, segments_only=None):
        """Check every move. Returns (problems, clearances): the first problem of each move,
        and the closest each keep-out box, the bed and the table come to the arm."""
        probs, clear = [], {}
        for p in self.parts:
            for sg in p["segments"]:
                if sg["path"] is None or (segments_only and not segments_only(sg)):
                    continue
                if sg["grasping"] and not sg["gripping"] and "self_pts" in p:
                    d, where = self.self_clearance(p, sg)
                    if d < S.PART_SELF_CLEARANCE_MM:
                        probs.append(f"{sg['label']}: a sleeve would come within {d:.1f} mm of the "
                                     f"{p['part']['name']} itself (needs {S.PART_SELF_CLEARANCE_MM:g})")
                    key = f"{p['part']['name']} itself"
                    if key not in clear or d < clear[key][0]:
                        clear[key] = (d, "sleeve", where)
                cf = p["carried"] if sg["carried"] else None
                what = sg["label"]
                for q in sg["path"]:
                    c = cf(q) if cf else None
                    bad = K.problems(q, sg["gap"], sg["grasping"], c, p["on_plate"], sg["set_down"])
                    if bad:
                        probs.append(f"{what}: {bad[0]}")
                        break
                for q in sg["path"][::2] + [sg["path"][-1]]:
                    for k, (d, who) in K.clearances(q, sg["gap"], cf(q) if cf else None,
                                                    p["on_plate"]).items():
                        if k == "table" and sg["set_down"]:
                            continue
                        if k == "bed" and sg["grasping"]:
                            continue
                        if k not in clear or d < clear[k][0]:
                            clear[k] = (d, who, what)
        return probs, clear

    def check_shifts(self):
        """The approach and grasp again over the range of shifts the hover check allows (up to
        SHIFT_MAX_MM in total, any direction; plate mm): rings at half and all of it, every 30
        degrees. Returns the shifts that fail a check."""
        out = []
        m = S.SHIFT_MAX_MM
        ring = [(round(r * math.cos(math.radians(a)), 2), round(r * math.sin(math.radians(a)), 2))
                for r in (m / 2, m) for a in range(0, 360, 30)]
        for dx, dy in ring:
            for part in S.PARTS:
                n = part["name"]
                if "skip" in part:
                    continue
                try:  # (the parts sit fixed to each other, so the ones left move with it)
                    sub = Plan(self.mesh, {o["name"]: (dx, dy) for o in S.PARTS}, only=n,
                               ready=self.ready)
                    probs, _ = sub.check(lambda sg: sg["grasping"] or sg["label"].startswith("above"))
                    if probs:
                        out.append(f"{n} shifted ({dx:+g}, {dy:+g}) mm: {probs[0]}")
                except K.IKError as e:
                    out.append(f"{n} shifted ({dx:+g}, {dy:+g}) mm: {e}")
        return out

    def describe(self):
        lines = []
        for p in self.parts:
            pa, pb = p["contacts"]
            lines.append(
                f"{p['part']['name']}: grasp at plate ({p['centre'][0]:.1f}, {p['centre'][1]:.1f}), "
                f"arm ({p['tcp'][0]:.0f}, {p['tcp'][1]:.0f}); fingers close along {p['angle_plate'] % 180:.1f} deg "
                f"(plate), {p['width']:.1f} mm apart on it, between ({pa[0]:.1f}, {pa[1]:.1f}) and "
                f"({pb[0]:.1f}, {pb[1]:.1f}); sleeve tips (centres) {p['tips_z'][0]:.1f} and "
                f"{p['tips_z'][1]:.1f} mm above the plate; reach {p['reach']:.0f} mm, leaning "
                f"{p['lean']:.1f} deg; J1 {p['q'][0]:.1f}, J5 {p['q'][4]:.1f}, J6 {p['q'][5]:.1f}; "
                f"squeeze {p['part']['effort_nm']:g} (~{p['part']['effort_nm'] * 8:.0f} N)")
        for part in self.skipped:
            lines.append(f"{part['name']}: left on the plate, {part['skip']}")
        return lines


READY_GUESS = UD.level([-1.2, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.3, S.PARK_J6_DEG])


# ---------------------------------------------------------------- the simulated arm
class SimPiper:
    """Up_and_Down/fake_piper's simulated PiPER, with this gripper's readings (45.6 closed,
    108 open) and a part between the sleeves stopping them at its width."""

    def __new__(cls):
        from fake_piper import FakePiper

        class _Sim(FakePiper):
            def __init__(self):
                super().__init__()
                self.grip = self.grip_cmd = 60.0
                self.grip_effort_cmd = 0.0
                self.object_width = None

            def GripperCtrl(self, gripper_angle=0, gripper_effort=0, gripper_code=0, set_zero=0):
                FakePiper.GripperCtrl(self, gripper_angle, gripper_effort, gripper_code, set_zero)
                with self.lock:
                    self.grip_effort_cmd = gripper_effort / 1000

            def GetArmGripperMsgs(self):
                # its effort reads the limit while a part holds the sleeves apart against a close,
                # and 0 otherwise
                from types import SimpleNamespace as NS
                with self.lock:
                    lo = S.GRIPPER_CLOSED_READING_MM + (self.object_width or 0.0)
                    held = (self.object_width is not None and self.grip_cmd < lo - 0.2
                            and self.grip <= lo + 0.2)
                    return NS(gripper_state=NS(grippers_angle=round(self.grip * 1000),
                                               grippers_effort=round(self.grip_effort_cmd * 1000) if held else 0),
                              time_stamp=time.time(), Hz=200.0)

            def _currents(self):
                # FakePiper puts J5 on its rest whenever J5 passes 23.3 deg; here it rests only
                # near the parked pose, and otherwise carries the gripper's weight in
                # proportion to how far the tool points sideways, which changes smoothly
                amps = FakePiper._currents(self)
                if self.enabled:
                    q, rest = self.q, self.rest
                    on_rest = abs(q[1] - rest[1]) < 3 and abs(q[2] - rest[2]) < 3 and q[4] >= rest[4] - 1
                    if not on_rest:
                        R, _ = UD.fk(q)
                        amps[4] = -max(0.1, 1.8 * math.hypot(R[0][2], R[1][2]))
                return amps

            def _sim(self, period_s):  # as FakePiper's, the gripper clamped to the sleeves
                while not self.stop.is_set():
                    time.sleep(period_s)
                    with self.lock:
                        now = time.time()
                        dt, self.t = now - self.t, now
                        if self.enabled:
                            vmax = 1.5 * self.speed
                            for i in range(6):
                                err = self.cmd[i] - self.q[i]
                                self.q[i] += max(-vmax * dt, min(vmax * dt, err))
                        lo = S.GRIPPER_CLOSED_READING_MM
                        if self.object_width is not None:
                            lo = max(lo, S.GRIPPER_CLOSED_READING_MM + self.object_width)
                        target = min(max(self.grip_cmd, lo), S.GRIPPER_MAX_READING_MM)
                        g = 60 * dt
                        self.grip += max(-g, min(g, target - self.grip))

        return _Sim()


# ---------------------------------------------------------------- running it
class Gate:
    """Waits between steps for "go N" (or "go N shift dx dy", "park") in STEP_GATE."""

    def __init__(self, path, on, guard):
        self.path, self.on, self.guard = path, on, guard
        self.step = 0

    def wait(self, label, allow_shift=False):
        self.step += 1
        print(f"STEP {self.step} next: {label}" + ("" if self.on else " (no gate)"), flush=True)
        if not self.on:
            return None
        print(f"WAITING at the gate: write 'go {self.step}'"
              + (f" (or 'go {self.step} shift dx dy')" if allow_shift else "")
              + f" or 'park' to {self.path}", flush=True)
        while True:
            if self.guard:
                self.guard.check("gate")
            try:
                words = open(self.path).read().split()
            except OSError:
                words = []
            if words[:1] == ["park"]:
                return "park"
            if words[:2] == ["go", str(self.step)]:
                if allow_shift and len(words) >= 5 and words[2] == "shift":
                    dx, dy = float(words[3]), float(words[4])
                    if math.hypot(dx, dy) > S.SHIFT_MAX_MM:  # in total, any direction
                        print(f"shift ({dx}, {dy}) is over {S.SHIFT_MAX_MM:g} mm in total: refused; "
                              "waiting", flush=True)
                        time.sleep(1.0)
                        continue
                    return ("shift", dx, dy)
                return "go"
            time.sleep(0.1)


def run(args):
    import pr_arm as A

    parts_mesh = load_parts()
    guard = None
    if args.dry_run:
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
    arm = A.Arm(piper, guard)
    q0 = arm.joints()
    ready = UD.level([q0[0], S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, q0[4], S.PARK_J6_DEG])
    print("planning and checking every move (about a minute; the motors are still off)", flush=True)
    plan = Plan(parts_mesh, ready=ready)
    probs, _ = plan.check()
    if probs:
        sys.exit("the plan fails its checks, nothing sent:\n  " + "\n  ".join(probs))
    arm.record()
    gate = Gate(args.gate_file, args.gate, guard)
    events, shifts = [], {}

    def note(label):
        events.append([round(time.time() - arm._t0, 3), label])
        print(f"EVENT {label}", flush=True)

    def stuck_wait(why):
        print(f"SNAG: {why}. Holding here; waiting for 'park' at the gate.", flush=True)
        if not args.gate:
            raise A.ArmError(why)
        while gate.wait("after a snag: park") != "park":
            pass
        raise A.ArmError(why)

    def move(sg, path=None):
        why = arm.follow(path or sg["path"], sg["label"], mm_s=sg["mm_s"], gripping=sg["gripping"],
                         deg_s=sg["deg_s"])
        if why:
            stuck_wait(why[1])

    # where the job is, for backing out after a snag or a stop
    st = {"p": None, "segs": None, "i": 0, "released": False}

    def nearest(path):
        q = arm.joints()
        return min(range(len(path)), key=lambda k: max(abs(a - b) for a, b in zip(path[k], q)))

    def retreat():
        """Back to READY without leaving the checked paths: the way it came if the part is
        still held or on the plate (it goes back down where it was gripped, the sleeves open,
        and the arm backs out), or on up to READY if the part is already on the table."""
        segs, i = st["segs"], st["i"]
        if segs is None:
            return
        if st["released"]:
            later = [s2 for s2 in segs[i:] if s2["path"]]
            for s2 in later:
                path = s2["path"][nearest(s2["path"]):] if s2 is later[0] else s2["path"]
                if arm.off_by(path[0]) > 2.0:
                    raise A.ArmError(f"backing out: {arm.off_by(path[0]):.1f} deg off the path of "
                                     f"'{s2['label']}'")
                why = arm.follow([arm.joints()] + path, f"on: {s2['label']}", mm_s=s2["mm_s"],
                                 deg_s=s2["deg_s"])
                if why:
                    raise A.ArmError(f"backing out: {why[1]}")
            return
        for k in range(min(i, len(segs) - 1), -1, -1):
            s2 = segs[k]
            if s2["action"] and s2["action"][0] == "grip" and k < i:
                arm.label = f"back: {s2['label']}"
                arm.gripper_to(S.GRIPPER_CLOSED_READING_MM + st["p"]["gap_open"], 1.0)
            elif s2["path"]:
                path = s2["path"][:nearest(s2["path"]) + 1][::-1] if k == i else s2["path"][::-1]
                if arm.off_by(path[0]) > 2.0:  # not on the way it came: a person decides
                    raise A.ArmError(f"backing out: {arm.off_by(path[0]):.1f} deg off the path of "
                                     f"'{s2['label']}'")
                why = arm.follow([arm.joints()] + path, f"back: {s2['label']}", mm_s=s2["mm_s"],
                                 gripping=s2["gripping"], deg_s=s2["deg_s"])
                if why:
                    raise A.ArmError(f"backing out: {why[1]}")

    def back_out_and_park():
        while True:
            try:
                retreat()
                break
            except A.ArmError as e:
                print(f"SNAG while backing out: {e}. Holding; write 'park' to try again from here.",
                      flush=True)
                if not args.gate:
                    raise
                while gate.wait("after a snag backing out: park (tries again)") != "park":
                    pass
        arm.park()

    ok = False
    try:
        arm.start()
        if gate.wait("first: turn the base 10 deg toward the printer and back, in free space") == "park":
            raise A.ArmError("parked at the gate")
        note("first move")
        for target, what in (([arm.ready[0] - 10.0, *arm.ready[1:]], "first: base 10 deg toward the printer"),
                             (arm.ready, "first: back to READY")):
            why = arm.go(target, what)
            if why:
                stuck_wait(why[1])
        if arm.off_by(arm.ready) > 1.0:  # every move below starts from READY
            stuck_wait(f"not back at READY after the first move ({arm.off_by(arm.ready):.1f} deg off)")
        for p in plan.parts:
            name = p["part"]["name"]
            tries = 0
            segs = p["segments"]
            i = 0
            st.update(p=p, segs=segs, i=0, released=False, grip_gap=None)
            regrips, regrip = 0, False  # a regrip: after a miss, the grip gate again, shifts allowed
            while i < len(segs):
                sg = segs[i]
                st.update(p=p, segs=segs, i=i)
                if sg["gate"]:
                    again = regrip and sg["action"] and sg["action"][0] == "grip"
                    label = (f"grip {name} again, after a miss (regrip {regrips} of {S.REGRIP_LIMIT}): "
                             "the sleeves are open where they were; 'go N' grips here, 'go N shift dx dy' "
                             "moves the grasp first") if again else sg["gate"]
                    g = gate.wait(label, allow_shift=sg["allow_shift"] or again)
                    if g == "park":
                        raise A.ArmError("parked at the gate")
                    if isinstance(g, tuple):  # a shift (at the hover check, or at the grip after a
                        # miss, where the step before ends at the grasp): re-plan this part
                        # (the parts sit fixed to each other, so the ones left move with it)
                        shifts = {o["name"]: (g[1], g[2]) for o in S.PARTS}
                        # a shift that can't be planned or fails a check is refused, and the same
                        # step waits again (under the next number); the arm hasn't moved
                        try:
                            newplan = Plan(parts_mesh, shifts, only=name, ready=arm.ready)
                            newp = newplan.parts[0]
                            hover_new = newp["segments"][i - 1]["path"][-1]
                            over_path = K.joint_line(arm.joints(), hover_new, 10)
                            # check the move over and every move after it, with the parts where they are
                            newp["segments"][i - 1] = dict(newp["segments"][i - 1], path=over_path)
                            later = {id(s2) for s2 in newp["segments"][i - 1:]}
                            bad, _ = newplan.check(lambda s2: id(s2) in later)
                        except Exception as e:  # e.g. pr_kin.IKError: J5 would have to pass its limit
                            bad = [f"{type(e).__name__}: {e}"]
                        if bad:
                            print(f"{name} shifted ({g[1]:+g}, {g[2]:+g}) mm: refused, it fails a check: "
                                  f"{bad[0]}. Not moved; the same step waits again", flush=True)
                            continue
                        # then the way the arm has really come, for backing out from here on
                        newp["segments"][i - 1] = dict(newp["segments"][i - 1],
                                                       path=segs[i - 1]["path"] + over_path[1:])
                        st.update(p=newp, segs=newp["segments"], i=i - 1)
                        move(seg(f"shift over {name}", over_path, mm_s=S.APPROACH_MM_S, gap=p["gap_open"]))
                        p = newp
                        segs = p["segments"]
                        st.update(p=p, segs=segs, i=i)
                        print(f"{name}: grasp shifted ({g[1]:+.1f}, {g[2]:+.1f}) mm (plate); the same "
                              "step waits again, for another look", flush=True)
                        continue
                kind = sg["action"][0] if sg["action"] else None
                if kind == "open":
                    arm.label = sg["label"]
                    arm.gripper_to(S.GRIPPER_CLOSED_READING_MM + sg["action"][1], 1.0)
                elif kind == "grip":
                    width, effort = sg["action"][1], sg["action"][2]
                    if args.dry_run:
                        raw.object_width = width
                    arm.label = sg["label"]
                    # aim past where the part should stop the sleeves, so that the effort limit
                    # ends the close, not the target (see the housing's note in pr_settings)
                    close_gap = p["part"].get("close_gap_mm", width - 4.0)
                    min_gap = p["part"].get("grip_min_gap_mm", width - S.GRIP_TOLERANCE_MM)
                    reading = arm.gripper_to(S.GRIPPER_CLOSED_READING_MM + close_gap, effort)
                    gap = reading - S.GRIPPER_CLOSED_READING_MM
                    squeeze = abs(arm.gripper_effort())
                    print(f"{sg['label']}: stopped at {reading:.1f} mm, a {gap:.1f} mm gap (the part: "
                          f"{width:.1f}; aimed for {close_gap:.1f}); the gripper reads {squeeze:.2f} N m "
                          f"of the {effort:g} it was given", flush=True)
                    # a grip is a real squeeze on the part: without one, the sleeves stopped at their
                    # target (or pushed the part aside), and under the least gap the part allows
                    # they closed past it
                    if squeeze < S.GRIP_SQUEEZE_FRACTION * effort or gap < min_gap:
                        why = (f"no squeeze, {squeeze:.2f} N m" if squeeze < S.GRIP_SQUEEZE_FRACTION * effort
                               else f"closed to {gap:.1f} mm, under the {min_gap:g} the part allows")
                        if args.gate and regrips < S.REGRIP_LIMIT:
                            # don't reset: open where it is, and the grip gate waits again, so the
                            # grasp can be re-measured and shifted (re-planned and re-checked) or
                            # gripped again; still the same try
                            regrips += 1
                            regrip = True
                            print(f"{name}: missed ({why}); opening where it is (regrip {regrips} of "
                                  f"{S.REGRIP_LIMIT}, the same try)", flush=True)
                            arm.gripper_to(S.GRIPPER_CLOSED_READING_MM + p["gap_open"], 1.0)
                            continue
                        tries += 1
                        print(f"{name}: missed ({why}), try {tries} of {S.TRY_LIMIT}", flush=True)
                        arm.gripper_to(S.GRIPPER_CLOSED_READING_MM + p["gap_open"], 1.0)
                        back = [s2 for s2 in segs[:i] if s2["path"] and s2["grasping"]]
                        for s2 in reversed(back):
                            move(s2, list(reversed(s2["path"])))
                        # back above it, at the start of the first step down
                        i = next(k for k, s2 in enumerate(segs) if s2["grasping"])
                        st["i"] = i
                        if tries >= S.TRY_LIMIT:
                            raise A.ArmError(f"{name}: {S.TRY_LIMIT} tries and no grip")
                        continue
                    if gap > width + S.GRIP_TOLERANCE_MM:
                        stuck_wait(f"{sg['label']}: stopped {gap:.1f} mm apart, wider than the part")
                    st["grip_gap"] = gap
                    regrip = False
                    note(f"gripped {name}")
                elif kind == "release":
                    arm.label = sg["label"]
                    arm.gripper_to(S.GRIPPER_CLOSED_READING_MM + sg["action"][1] + 15.0, 1.0)
                    if args.dry_run:
                        raw.object_width = None
                    st["released"] = True
                    note(f"let go of {name}")
                else:
                    move(sg)
                    if sg["label"].startswith("lift"):
                        # the sleeves are still closing on it: if it slipped out, they closed further
                        gap = arm.gripper_mm() - S.GRIPPER_CLOSED_READING_MM
                        held = st["grip_gap"] if st.get("grip_gap") is not None else p["width"]
                        if gap < held - 1.5:
                            stuck_wait(f"{sg['label']}: the gripper reads a {gap:.1f} mm gap, "
                                       f"{held - gap:.1f} mm closer than when it gripped: dropped?")
                i += 1
        gate.wait("park: back onto the rest, motors off")
        arm.park()
        ok = True
    except stop_guard.Halt as e:
        print(f"HALTED: {e}. Holding with the motors on; not parking, retreating or resuming. "
              "Waiting for the stop to be released (Sterling's reply in the thread), then 'park'.",
              flush=True)
        if args.dry_run and not args.gate:
            arm.stop_record()
            save_trace(args, arm, events, shifts)
            os._exit(3)
        while True:
            time.sleep(0.5)
            try:
                words = open(args.gate_file).read().split()
            except OSError:
                words = []
            if words[:1] == ["park"] and guard.release("park after a stop"):
                print("released: backing out the way it came, then parking", flush=True)
                back_out_and_park()
                break
    except A.ArmError as e:
        print(f"STOPPED: {e}", flush=True)
        if arm.enabled:
            print("backing out the way it came, then parking", flush=True)
            back_out_and_park()
    finally:
        arm.stop_record()
        save_trace(args, arm, events, shifts)
        if guard:
            guard.stop_watchdog()
    return 0 if ok else 2


def save_trace(args, arm, events, shifts):
    if not args.trace:
        return
    json.dump({"columns": ["t", "step", "J1", "J2", "J3", "J4", "J5", "J6", "gripper_mm",
                           "A1", "A2", "A3", "A4", "A5", "A6"],
               "trace": arm.trace, "events": events, "shifts": shifts, "moves": arm.moves,
               "plate_pose": S.PLATE_POSE, "speed_percent": S.SPEED_PERCENT},
              open(args.trace, "w"))
    print(f"trace: {len(arm.trace)} samples -> {args.trace}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--plan", action="store_true", help="print the plan and its checks; no arm")
    ap.add_argument("--dry-run", action="store_true", help="the simulated arm")
    ap.add_argument("--go", action="store_true", help="the real arm (needs the heartbeat)")
    ap.add_argument("--gate", action="store_true", default=None,
                    help="wait at the gate between steps (default: on with --go)")
    ap.add_argument("--no-gate", dest="gate", action="store_false")
    ap.add_argument("--gate-file", default=S.STEP_GATE)
    ap.add_argument("--heartbeat", default=None,
                    help=f"heartbeat file (default {S.HEARTBEAT} with --go; none in a dry run)")
    ap.add_argument("--trace", default=None, help="write the 25 Hz joint trace here (JSON)")
    ap.add_argument("--plan-json", default=None, help="with --plan: write the plan here")
    ap.add_argument("--quick", action="store_true", help="with --plan: skip the shifted grasps")
    args = ap.parse_args()
    if args.plan:
        plan = Plan(load_parts())
        print("\n".join(plan.describe()))
        probs, clear = plan.check()
        print("problems:", probs or "none")
        for k, (d, who, what) in sorted(clear.items(), key=lambda kv: kv[1][0]):
            print(f"  closest to the {k}: {d:.0f} mm ({who}, {what})")
        sh = plan.check_shifts() if not args.quick else []
        print(f"grasps shifted by up to {S.SHIFT_MAX_MM:g} mm in any direction:", sh or "all pass")
        if args.plan_json:
            json.dump({"parts": [{"name": p["part"]["name"], "angle_plate": p["angle_plate"],
                                  "width": p["width"], "contacts": p["contacts"],
                                  "centre": p["centre"], "tcp": p["tcp"], "q": p["q"],
                                  "tips_z": p["tips_z"], "lean": p["lean"], "reach": p["reach"],
                                  "gap_open": p["gap_open"],
                                  "steps": [s["label"] for s in p["segments"]]}
                                 for p in plan.parts],
                       "problems": probs, "shift_problems": sh,
                       "clearances": {k: [round(d, 1), who, what] for k, (d, who, what) in clear.items()}},
                      open(args.plan_json, "w"), indent=1)
        return 0 if not probs and not sh else 1
    if args.go == args.dry_run:
        sys.exit("say --dry-run (simulated arm) or --go (the real arm), or --plan")
    if args.go and not S.SLEEVE_MODEL_CHECKED:
        sys.exit("not on the real arm: the planner's sleeves aren't the ones on it (see "
                 "SLEEVE_MODEL_CHECKED in pr_settings.py), so its clearances can't be trusted")
    if args.gate is None:
        args.gate = bool(args.go)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
