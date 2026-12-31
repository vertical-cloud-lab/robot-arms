"""Kinematics for remove_parts.py: where the gripper goes, and the checks that keep every part
of the arm off the table, clear of the A1 mini (except above its plate) and inside the lab's
joint rules.

Adapted from the Powder-Doser Workflow's kinematics.py (PR #83, 459196e), which has run on
the real arm. The forward kinematics is Up_and_Down.fk (piper_sdk's own DH table). What
changed: this file's settings (pr_settings.py), J5 may go to 69 (the lab rule, PR #114) and
the checks know the sleeves' size and the printer's parts, not one box around the printer.

The gripper is posed as in PR #83: J4 held at 0, the tool pointing as straight down as J5
allows (over the bed it can't: it leans outward 6-13 deg), J6 turning the fingers' closing
line. Each body point carries a radius, and a point is in a box if it comes within the box's
margin plus that radius.
"""
import math
import os
import sys

import pr_settings as S

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Arm Control"))
import Up_and_Down as UD  # noqa: E402

LIMITS = [list(lim) for lim in UD.LIMITS]


class IKError(Exception):
    """No joint angles reach this pose inside the rules."""


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def add(a, b, s=1.0):
    return [x + s * y for x, y in zip(a, b)]


def column(R, i):
    return [R[0][i], R[1][i], R[2][i]]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def wrap180(a):
    return -((-a + 180.0) % 360.0 - 180.0)


def wrap90(a):
    return -((-a + 90.0) % 180.0 - 90.0)


# ---------------------------------------------------------------- forward kinematics
def frames(q):
    """Origins of every link frame (base, J1, shoulder, elbow, forearm, wrist, flange)."""
    T = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    out = [[0.0, 0.0, 0.0]]
    for (a, alpha, theta0, d), qi in zip(UD.DH, q):
        ca, sa = math.cos(math.radians(alpha)), math.sin(math.radians(alpha))
        ct, st = math.cos(math.radians(theta0 + qi)), math.sin(math.radians(theta0 + qi))
        link = [[ct, -st, 0, a], [st * ca, ct * ca, -sa, -sa * d],
                [st * sa, ct * sa, ca, ca * d], [0, 0, 0, 1]]
        T = [[sum(T[i][k] * link[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
        out.append([T[0][3], T[1][3], T[2][3]])
    return out


def tool(q, tcp_mm=None):
    R, flange = UD.fk(q)
    return R, add(flange, column(R, 2), S.TCP_MM if tcp_mm is None else tcp_mm)


def tcp(q):
    return tool(q)[1]


def tips_centre(q):
    return tool(q, S.FINGERTIP_MM)[1]


def reach_and_pitch(q):
    R, p = tool(q)
    c, s = math.cos(math.radians(q[0])), math.sin(math.radians(q[0]))
    axis = column(R, 2)
    return (p[0] * c + p[1] * s, p[2],
            math.degrees(math.atan2(axis[2], axis[0] * c + axis[1] * s)))


def _finger_axis_in_flange():
    q = [0.0, 90.0, -50.0, S.J4_DEG, 50.0, S.FINGERS_ALONG_REACH_J6_DEG]
    q = _solve_plane(q, 280.0, 60.0, pitch=-90.0)
    R, _ = tool(q)
    return [R[0][i] for i in range(3)]


def finger_axes(q):
    """(along, across, down): unit vectors in the arm frame: the fingers' closing line, the
    sleeves' width direction, and the tool's axis (out of the gripper)."""
    R, _ = tool(q)
    along = [dot(R[i], FINGER_AXIS) for i in range(3)]
    down = column(R, 2)
    return along, cross(down, along), down


def finger_yaw(q):
    a = finger_axes(q)[0]
    return wrap90(math.degrees(math.atan2(a[1], a[0])))


def _solve_plane(q, r, z, pitch=None, iters=60):
    q = list(q)
    joints = (1, 2) if pitch is None else (1, 2, 4)
    w = 3.0

    def err(qq):
        rr, zz, pp = reach_and_pitch(qq)
        e = [r - rr, z - zz]
        return e if pitch is None else e + [w * (pitch - pp)]

    for _ in range(iters):
        e = err(q)
        if max(abs(v) for v in e) < 0.005:
            break
        J = []
        for j in joints:
            qh = list(q)
            qh[j] += 1e-3
            eh = err(qh)
            J.append([(a - b) / -1e-3 for a, b in zip(eh, e)])
        dq = _lstsq(J, e)
        big = max(abs(v) for v in dq)
        if big > 10.0:
            dq = [v * 10.0 / big for v in dq]
        for j, d in zip(joints, dq):
            q[j] += d
    return q


def _lstsq(cols, e):
    n = len(cols)
    A = [[dot(cols[i], cols[j]) + (1e-9 if i == j else 0.0) for j in range(n)] for i in range(n)]
    b = [dot(cols[i], e) for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(A[k][i]))
        A[i], A[p], b[i], b[p] = A[p], A[i], b[p], b[i]
        for k in range(i + 1, n):
            f = A[k][i] / A[i][i]
            A[k] = [x - f * y for x, y in zip(A[k], A[i])]
            b[k] -= f * b[i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (b[i] - sum(A[i][k] * x[k] for k in range(i + 1, n))) / A[i][i]
    return x


def j6_for(q, yaw):
    q = list(q)
    for _ in range(8):  # turning J6 up turns the fingers clockwise seen from above
        q[5] += wrap90(finger_yaw(q) - yaw)
    lo, hi = S.J6_RANGE_DEG
    for cand in (q[5], q[5] - 180.0, q[5] + 180.0, q[5] - 360.0, q[5] + 360.0):
        if lo - 1e-6 <= cand <= hi + 1e-6:
            return cand
    raise IKError(f"the fingers need J6 = {wrap180(q[5]):.0f} (or {wrap180(q[5] + 180):.0f}), "
                  f"outside J6's window {lo:g}..{hi:g}")


PITCH_SLACK_DEG = 1.5  # with J5 at its cap, a held pitch may give this much (the part tilts as much)


def ik(target, yaw=None, seed=None, j6=None, pitch=None):
    """Joints that put the TCP at target with the fingers' closing line at yaw (deg, arm
    frame), or with J6 at j6 if given, pointing as straight down as J5 (<= 69) allows, or at
    exactly pitch (deg from horizontal, in the arm's plane) if given. A held part keeps its
    tilt while pitch and J6 stay fixed: J1 only turns it about the vertical."""
    x, y, z = target
    r = math.hypot(x, y)
    q = list(seed) if seed else [0.0, 90.0, -50.0, S.J4_DEG, 50.0, S.FINGERS_ALONG_REACH_J6_DEG]
    q[0], q[3] = math.degrees(math.atan2(y, x)), S.J4_DEG
    if pitch is not None:
        want = pitch
        q = _solve_plane(q, r, z, pitch=want)
        if q[4] > S.J5_MAX_DEG + 1e-6:  # J5 at its cap: as close to that pitch as it allows
            q[4] = S.J5_MAX_DEG
            q = _solve_plane(q, r, z)
            got = reach_and_pitch(q)[2]
            if abs(got - want) > PITCH_SLACK_DEG:
                raise IKError(f"at r = {r:.0f}, z = {z:.0f}, pitch {want:.1f} needs J5 over "
                              f"{S.J5_MAX_DEG:g} (J5 at {S.J5_MAX_DEG:g} gives {got:.1f})")
        elif abs(reach_and_pitch(q)[2] - want) > 0.2:
            raise IKError(f"can't point at {want:.1f} deg at r = {r:.0f}, z = {z:.0f}")
    else:
        q = _solve_plane(q, r, z, pitch=-90.0)
        if q[4] > S.J5_MAX_DEG:
            q[4] = S.J5_MAX_DEG
            q = _solve_plane(q, r, z)
    rr, zz, pitch = reach_and_pitch(q)
    if math.hypot(rr - r, zz - z) > 0.5:
        raise IKError(f"can't reach r = {r:.0f} mm, z = {z:.0f} mm")
    if not -95.0 <= pitch <= -35.0:
        raise IKError(f"at r = {r:.0f}, z = {z:.0f} the gripper would point only "
                      f"{-pitch:.0f} deg below horizontal")
    if j6 is not None:
        q[5] = j6
    else:
        q[5] = j6_for(q, yaw)
    bad = [f"J{i + 1} = {v:.1f}" for i, (v, (lo, hi)) in enumerate(zip(q, LIMITS))
           if not lo <= v <= hi]
    if bad:
        raise IKError(f"r = {r:.0f}, z = {z:.0f} needs {', '.join(bad)}: outside the limits")
    return q


def line(seed, start, end, step_mm=2.0, yaw=None, j6=None, pitch=None):
    """Joints every step_mm along the straight TCP line start -> end, fingers' line fixed
    (and the tool's pitch, if given)."""
    n = max(1, math.ceil(math.dist(start, end) / step_mm))
    path, q = [], seed
    for k in range(n + 1):
        s = k / n
        q = ik([a + s * (b - a) for a, b in zip(start, end)], yaw, q, j6, pitch)
        path.append(q)
    return _continuous(path)


def swing(seed, start, end, yaw_start, yaw_end, step_mm=4.0, j6=None, pitch=None):
    """Around the base: angle about J1, reach and height change evenly. j6=(a, b) turns J6
    evenly from a to b instead of holding a yaw; pitch, if given, is held."""
    a0, a1 = (math.atan2(p[1], p[0]) for p in (start, end))
    r0, r1 = (math.hypot(p[0], p[1]) for p in (start, end))
    length = math.hypot(abs(a1 - a0) * max(r0, r1), r1 - r0, end[2] - start[2])
    n = max(1, math.ceil(length / step_mm))
    path, q = [], seed
    for k in range(n + 1):
        s = k / n
        a, r = a0 + s * (a1 - a0), r0 + s * (r1 - r0)
        p = [r * math.cos(a), r * math.sin(a), start[2] + s * (end[2] - start[2])]
        if j6 is not None:
            q = ik(p, None, q, j6[0] + s * (j6[1] - j6[0]), pitch)
        else:
            q = ik(p, yaw_start + s * wrap90(yaw_end - yaw_start), q, None, pitch)
        path.append(q)
    return _continuous(path)


def joint_line(q0, q1, n=60):
    return [[a + k / n * (b - a) for a, b in zip(q0, q1)] for k in range(n + 1)]


def _continuous(path, max_jump_deg=6.0):
    for a, b in zip(path, path[1:]):
        jump = max(abs(x - y) for x, y in zip(a, b))
        if jump > max_jump_deg:
            raise IKError(f"the path jumps {jump:.0f} deg between two points")
    return path


# ---------------------------------------------------------------- the arm's outline
def body_points(q, gap_mm):
    """(name, point, radius) along the arm, the gripper housing and the two sleeves, for the
    clearance checks. gap_mm: the gap between the sleeves (gripper reading - 35)."""
    f = frames(q)
    R, flange = UD.fk(q)
    along, across, down = finger_axes(q)
    pts = []
    for name, a, b, n, rad in (("upper arm", f[2], f[3], 8, 45.0), ("forearm", f[3], f[5], 8, 40.0),
                               ("wrist", f[5], flange, 3, 40.0)):
        pts += [(name, [x + k / n * (y - x) for x, y in zip(a, b)], rad) for k in range(n + 1)]
    # the gripper: the neck, the body and the fingers' bases, boxes sampled on their faces
    def box(c_along, half_along, half_across, d0, d1):
        for i in (-1, -0.5, 0, 0.5, 1):
            for j in (-1, -0.5, 0, 0.5, 1):
                for d in (d0, (d0 + d1) / 2, d1):
                    p = add(add(add(flange, along, c_along + i * half_along), across, j * half_across),
                            down, d)
                    pts.append(("gripper", p, 5.0))
    n_across, n_along, n_down = S.NECK_MM
    box(0.0, n_along / 2, n_across / 2, 0.0, n_down)
    b_across, b_along, b_from, b_to = S.BODY_MM
    box(0.0, b_along / 2, b_across / 2, b_from, b_to)
    f_across, f_along, f_from = S.FINGER_BASE_MM
    for side in (-1, 1):
        box(side * (gap_mm / 2 + f_along / 2), f_along / 2, f_across / 2, f_from, S.HOUSING_DOWN_MM)
    # the sleeves (PR 44's auger-swap attachments) as boxes, SLEEVE_WIDTH_MM across the closing
    # line and SLEEVE_THICKNESS_MM along it, from the fingers' bases down to their tips; points
    # on a grid about 12 mm apart, each carrying 6 mm (the tips' own points 0.5)
    tip_c = add(flange, down, S.FINGERTIP_MM)
    for side in (-1, 1):
        for k in (0.0, 0.5, 1.0):
            off = side * (gap_mm / 2 + k * S.SLEEVE_THICKNESS_MM)
            for up in (0.0, 12.0, 24.0, 36.0, 48.0, S.FINGERTIP_MM - S.HOUSING_DOWN_MM):
                for j in (-1, -0.5, 0, 0.5, 1):
                    p = add(add(add(tip_c, along, off), across, j * S.SLEEVE_WIDTH_MM / 2), down, -up)
                    pts.append(("sleeve tip", p, 0.5) if up == 0.0 else ("sleeve", p, 6.0))
    return pts


def sleeve_tips(q, gap_mm):
    """The two sleeves' tip centres (inner side, -along first), arm frame."""
    along, _, down = finger_axes(q)
    c = tips_centre(q)
    return [add(c, along, -gap_mm / 2), add(c, along, gap_mm / 2)]


def _box_distance(p, box):
    x0, y0, z0, x1, y1, z1 = box
    dx = max(x0 - p[0], 0.0, p[0] - x1)
    dy = max(y0 - p[1], 0.0, p[1] - y1)
    dz = max(z0 - p[2], 0.0, p[2] - z1)
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def clearances(q, gap_mm, carried=None, on_plate=()):
    """{what: closest distance (mm, surface to surface)}: each keep-out box, the bed (to the
    plate's top), the table and the parts still on the plate, for pose q. carried: points of
    a carried part (arm frame); on_plate: (name, box) of the parts still on the plate."""
    out = {}
    pts = body_points(q, gap_mm) + [("part", p, 0.0) for p in (carried or [])]
    for box_name, box in list(S.KEEP_OUT_BOXES.items()) + [("bed", S.BED_BOX)] + list(on_plate):
        d = min((_box_distance(p, box) - rad, name) for name, p, rad in pts)
        out[box_name] = d
    out["table"] = min((p[2] - rad, name) for name, p, rad in pts)
    return out


def problems(q, gap_mm, grasping=False, carried=None, on_plate=(), set_down=False, tip_floor=None,
             carried_table_floor=None):
    """What is wrong with pose q (empty = fine). grasping: the sleeves' tips may go down to
    FINGER_PLATE_CLEARANCE_MM above the plate (else everything stays PLATE_CLEARANCE_MM up).
    on_plate: (name, box) of the other parts still on the plate, which everything (the
    carried part too) stays PART_CLEARANCE_MM from. tip_floor (mm above the modelled plate, may
    be negative): while grasping, the sleeves may go down to this instead of
    FINGER_PLATE_CLEARANCE_MM (jog.py's touch, and sweeps once the plate has been found by touch).
    A carried part also may go down to tip_floor over the plate. carried_table_floor: a carried
    part may be this low over the table (jog.py: a part picked up off the table starts on it)."""
    out = []
    for i, (v, (lo, hi)) in enumerate(zip(q, LIMITS)):
        if not lo - 1e-6 <= v <= hi + 1e-6:
            out.append(f"J{i + 1} = {v:.1f} is outside its limits {lo:g}..{hi:g}")
    for j, (lo, hi), what in ((0, S.J1_RANGE_DEG, "J1_RANGE_DEG"), (5, S.J6_RANGE_DEG, "J6_RANGE_DEG")):
        if not lo - 0.05 <= q[j] <= hi + 0.05:  # (the arm reads back J6 -52.01 at READY)
            out.append(f"J{j + 1} = {q[j]:.2f} is outside {what} {lo:g}..{hi:g}")
    if abs(q[3] - S.J4_DEG) > 0.5:
        out.append(f"J4 = {q[3]:.1f}, not held at {S.J4_DEG:g}")
    if q[4] > S.J5_MAX_DEG + 1e-6:
        out.append(f"J5 = {q[4]:.1f} is over {S.J5_MAX_DEG:g}")
    pts = body_points(q, gap_mm) + [("carried part", p, 0.0) for p in (carried or [])]
    for name, p, rad in pts:
        # (setting a part down, it goes to SET_DOWN_GAP_MM above the table before it's let go)
        floor = S.SET_DOWN_GAP_MM - 0.5 if (set_down and name == "carried part") else S.TABLE_CLEARANCE_MM
        if name == "carried part" and carried_table_floor is not None:  # (picked up off the table)
            floor = min(floor, carried_table_floor)
        if p[2] - rad < floor:
            out.append(f"the {name} would be {p[2] - rad:.1f} mm above the table (needs {floor:g})")
            break
    for box_name, box in S.KEEP_OUT_BOXES.items():
        m = S.KEEPOUT_MARGINS.get(box_name, S.KEEPOUT_MARGIN_MM)
        for name, p, rad in pts:
            if _box_distance(p, box) < m + rad:
                out.append(f"the {name} would come within {m:g} mm of the {box_name} "
                           f"({_box_distance(p, box) - rad:.0f} mm) at ({p[0]:.0f}, {p[1]:.0f}, {p[2]:.0f})")
                break
    for part_name, box in on_plate:
        for name, p, rad in pts:
            if _box_distance(p, box) < S.PART_CLEARANCE_MM + rad:
                out.append(f"the {name} would come within {S.PART_CLEARANCE_MM:g} mm of {part_name}, "
                           f"still on the plate ({_box_distance(p, box) - rad:.0f} mm)")
                break
    x0, y0, z0, x1, y1, z1 = S.BED_BOX
    for name, p, rad in pts:
        if x0 - rad <= p[0] <= x1 + rad and y0 - rad <= p[1] <= y1 + rad:
            if name == "carried part":   # gripped on the plate: it starts on it
                # (a held tool, the housing pushing clip 2, may touch the plate found by touch
                # lightly: Sterling, issue 119, 2026-12-30 18:13 UTC)
                floor = (-0.5 if tip_floor is None else min(-0.5, tip_floor)) if grasping \
                    else S.PLATE_CLEARANCE_MM
            elif name in ("sleeve tip", "sleeve") and grasping:
                floor = S.FINGER_PLATE_CLEARANCE_MM if tip_floor is None else tip_floor
            else:
                floor = S.PLATE_CLEARANCE_MM
            if p[2] - rad < z1 + floor - 1e-6:
                out.append(f"the {name} would be {p[2] - rad - z1:.1f} mm above the plate "
                           f"(needs {floor:g})")
                break
    return out


def check_path(path, what, gap_mm, grasping=False, carried_fn=None, every=1):
    for q in path[::every] + [path[-1]]:
        bad = problems(q, gap_mm, grasping, carried_fn(q) if carried_fn else None)
        if bad:
            raise IKError(f"{what}: {bad[0]}")


FINGER_AXIS = _finger_axis_in_flange()
