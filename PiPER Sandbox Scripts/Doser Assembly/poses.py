"""Poses for the clip step: where the TCP is, moving it straight (a nudge, or a straight line down
onto a saved pose), the checks every pose must pass before the arm moves, and the saved poses.

It builds on PR #83's kinematics.py, unchanged: the forward kinematics is Up_and_Down.fk
(piper_sdk's own DH table), J4 is held at 0, and kinematics.problems() checks the joint limits,
J1's range, J6's window, the table and the keep-out boxes. On top of that, every pose here
keeps the gripper pointing straight down, so a held clip goes onto the wall square, and checks
J5 against clip_settings.J5_MAX_DEG.

Why saved poses: an arm goes back to joint angles it has been at far more precisely than it
reaches a point worked out from a model. In PR #83 the worked-out grasp was about 10 mm off
until a measured correction (settings.REACH_SHIFT_MM). A pose taught by nudging the arm until
the fingers are where they should be, then saved as joint angles, has no model in it: a run
sends exactly those angles again.
"""
import datetime as dt
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1"))
import kinematics as K  # noqa: E402  (PR #83; it puts ../Arm Control on the path too)
import settings as S  # noqa: E402  (PR #83's limits, speeds and checks)

import clip_settings as C  # noqa: E402
import motor_settings as M  # noqa: E402
import decks  # noqa: E402

# clip_settings.DECK: set the chosen deck's numbers (decks.py) before anything reads them.
DECK_ABOUT = decks.apply(C, S, M)


def use_deck(name):
    """Change to another deck in this process (the tests): its numbers in place of the last's."""
    global DECK_ABOUT
    DECK_ABOUT = decks.apply(C, S, M, name)
    return DECK_ABOUT

# Every pose in this folder is about the clip's TCP, at the finger sleeves' tips (TCP_MM), not
# PR #83's tube recess. kinematics.tool() reads settings.TCP_MM when it is called.
S.TCP_MM = C.TCP_MM
STRAIGHT_DOWN = -90.0  # kinematics.reach_and_pitch's pitch, pointing straight down
SEED = [0.0, 90.0, -50.0, S.J4_DEG, 50.0, S.FINGERS_ALONG_REACH_J6_DEG]  # as kinematics.ik's


# ---------------------------------------------------------------- where the TCP is
def tcp(q):
    return K.tcp(q)


def tilt(q):
    """How far (deg) the gripper points off straight down."""
    R, _ = K.tool(q)
    return math.degrees(math.acos(max(-1.0, min(1.0, -R[2][2]))))


def describe(q):
    """(x, y, z, yaw, tilt) of the TCP: mm, the fingers' closing line (deg, arm frame) and how
    far off straight down the gripper points (deg)."""
    x, y, z = tcp(q)
    return x, y, z, K.finger_yaw(q), tilt(q)


def radial(p):
    """Unit vectors (out, left) at p: out = away from the arm's base, level; left = 90 deg
    anticlockwise from out, seen from above (to the left, looking out from the base)."""
    a = math.atan2(p[1], p[0])
    return [math.cos(a), math.sin(a), 0.0], [-math.sin(a), math.cos(a), 0.0]


# ---------------------------------------------------------------- straight-down IK
def solve(seed, p, yaw):
    """Joint angles that put the TCP at p (mm) pointing straight down, with the fingers' closing
    line at yaw (deg). J4 is held at settings.J4_DEG. seed: a nearby pose (None: kinematics.ik's
    usual start). Raises kinematics.IKError if it can't, or if the answer isn't within 0.01 mm
    and 0.01 deg of what was asked."""
    x, y, z = p
    r = math.hypot(x, y)
    if r < 80.0:
        raise K.IKError(f"({x:.1f}, {y:.1f}) is too close to the arm's own axis")
    q = list(seed or SEED)
    q[0] = math.degrees(math.atan2(y, x))
    q[3] = S.J4_DEG
    q = K._solve_plane(q, r, z, pitch=STRAIGHT_DOWN)
    q[5] = K.j6_for(q, yaw)
    off = math.dist(tcp(q), p)
    turned = abs(K.wrap90(K.finger_yaw(q) - yaw))
    if off > 0.01 or tilt(q) > 0.01 or turned > 0.01:
        need = ""
        if q[4] > 70.0 or tilt(q) > 0.01:
            need = " (straight down there needs more J5 than it has: lower, or nearer 250 mm out)"
        raise K.IKError(f"can't point straight down at ({x:.1f}, {y:.1f}, {z:.1f}) mm{need}")
    return [round(v, 4) for v in q]


def checks(q, clip=False, straight=True):
    """What is wrong with pose q (empty = fine): PR #83's kinematics.problems() (joint limits,
    J1's range, J6's window, the table, the keep-out boxes), then J5 against J5_MAX_DEG and, if
    straight, the gripper's tilt off straight down (not on the joint moves to and from READY).
    clip: something is in the fingers, so its lowest point must clear the table too. True: a
    clip, whose legs' ends are 24 mm below the TCP; a number: that many mm below the TCP (the
    motor's underside: motor_below_tcp())."""
    out = K.problems(q)
    if q[4] > C.J5_MAX_DEG + 1e-6:
        out.append(f"J5 = {q[4]:.1f} is over J5_MAX_DEG {C.J5_MAX_DEG:g} (its limit is 70)")
    if straight and tilt(q) > C.TILT_MAX_DEG:
        out.append(f"the gripper points {tilt(q):.1f} deg off straight down")
    if clip is not False and clip is not None:
        below = clip_below_tcp() if clip is True else float(clip)
        low = tcp(q)[2] - below
        if low < S.TABLE_CLEARANCE_MM:
            what = "the clip's legs" if clip is True else "the held motor's underside"
            out.append(f"{what} would be {low:.1f} mm above the table")
    return out


def check_path(path, what, clip=False, straight=True):
    """Raise kinematics.IKError naming the first problem anywhere along a path."""
    for q in path:
        bad = checks(q, clip, straight)
        if bad:
            raise K.IKError(f"{what}: {bad[0]}")


def clip_below_tcp():
    """How far the held clip's legs' ends reach below the TCP (24 mm)."""
    tips_above_tcp = C.TCP_MM - S.FINGERTIP_MM  # negative: the fingertips are below the TCP
    return -tips_above_tcp + C.FINGERTIP_OVER_CAP_MM + C.CLIP_CAP_MM + C.CLIP_LEG_MM


def grip_z(cap_underside_z):
    """The TCP's height when the fingers hold a clip whose cap's underside is at this height
    (the fingertips FINGERTIP_OVER_CAP_MM over its cap)."""
    return cap_underside_z + C.CLIP_CAP_MM + C.FINGERTIP_OVER_CAP_MM + (S.FINGERTIP_MM - C.TCP_MM)


def places():
    """clip_settings' guesses, where teaching starts: {name: (x, y, z, yaw)} of the TCP holding
    the clip, in the rack (its first clip), and over the wall at the let-go height (the legs'
    ends LET_GO_GAP_MM over the wall's top)."""
    rx, ry, ryaw = C.RACK_EXPECTED
    wx, wy, wyaw = C.WALL_EXPECTED
    seated = grip_z(C.WALL_BASE_MM + C.WALL_TOP_MM)
    return {"rack": (rx, ry, grip_z(C.RACK_CAP_MM), ryaw),
            "wall": (wx, wy, seated + C.CLIP_LEG_MM + C.LET_GO_GAP_MM, wyaw)}


def motor_below_tcp():
    """How far the held motor's underside is below the TCP (11.6 mm)."""
    return (S.FINGERTIP_MM - C.TCP_MM) + M.TIPS_OVER_UNDERSIDE_MM


def motor_places():
    """motor_settings' guesses (set by clip_settings.DECK), where teaching starts: {name: (x, y,
    z, yaw)} of the TCP holding the motor, in its cradle and over its seat in the plate at the
    let-go pose (its underside LET_GO_GAP_MM over its seat, its front face LET_GO_BACK_MM back
    from the wall). {} if the deck has none."""
    out = {}
    if M.CRADLE_EXPECTED:
        x, y, yaw = M.CRADLE_EXPECTED
        out["cradle"] = (x, y, M.CRADLE_FLOOR_MM + motor_below_tcp(), yaw)
    if M.SLOT_EXPECTED:
        x, y, yaw = M.SLOT_EXPECTED
        wx, wy = C.WALL_EXPECTED[:2]  # back from flush: away from the clip's seat on the wall
        d = math.hypot(wx - x, wy - y) or 1.0
        x, y = x - M.LET_GO_BACK_MM * (wx - x) / d, y - M.LET_GO_BACK_MM * (wy - y) / d
        seat = C.WALL_BASE_MM + M.RAIL_TOP_MM
        out["slot"] = (x, y, seat + M.LET_GO_GAP_MM + motor_below_tcp(), yaw)
    return out


# ---------------------------------------------------------------- straight paths
def line(q0, p1, yaw1, end=None, step_mm=1.0):
    """Joint angles every step_mm along the straight line from q0's TCP to p1, pointing straight
    down, the fingers turning evenly to yaw1. end: a saved pose's joint angles; the path then
    finishes on exactly those angles (they must be the line's end to within 0.05 deg)."""
    p0 = tcp(q0)
    yaw0 = K.finger_yaw(q0)
    n = max(1, math.ceil(math.dist(p0, p1) / step_mm))
    path, q = [list(q0)], q0
    for k in range(1, n + 1):
        s = k / n
        q = solve(q, [a + s * (b - a) for a, b in zip(p0, p1)], yaw0 + s * K.wrap90(yaw1 - yaw0))
        path.append(q)
    if end is not None:
        gap = max(abs(a - b) for a, b in zip(path[-1], end))
        if gap > 0.05:
            raise K.IKError(f"the saved pose isn't where its own numbers put it ({gap:.2f} deg "
                            "apart): teach it again")
        path[-1] = list(end)
    for a, b in zip(path, path[1:]):  # J6 turning the long way round, or a jump in the solution
        if max(abs(x - y) for x, y in zip(a, b)) > 6.0:
            raise K.IKError("the path jumps between two points (J6 reached the end of its window?)")
    return path


def down_onto(q_top, p, yaw, end, slow_mm):
    """The way straight down from q_top onto pose p (end: its saved angles): (fast, slow), the
    slow part being the last slow_mm. The slow part starts at the lower of q_top's height and
    p + slow_mm, so the arm never climbs on its way down (when p is less than slow_mm under
    q_top, fast is just [q_top] and the whole way down is slow)."""
    top = tcp(q_top)
    z_slow = min(top[2], p[2] + slow_mm)
    if top[2] - z_slow > 0.01:
        fast = line(q_top, [p[0], p[1], z_slow], yaw)
    else:
        fast = [list(q_top)]
    return fast, line(fast[-1], p, yaw, end=end)


def above(q, h):
    """The straight-down pose h mm above pose q (same x, y and yaw)."""
    p = tcp(q)
    return solve(q, [p[0], p[1], p[2] + h], K.finger_yaw(q))


# ---------------------------------------------------------------- the saved poses
def now_utc():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class Poses:
    """The saved poses, in a JSON file: {"poses": {name: record}, "history": [older records]}.
    A record holds the joint angles that were sent (q_cmd, what a run sends again), what the arm
    read back (q_read), and the TCP, yaw, gripper reading and time, for people to read. Saving a
    name again keeps the old record in "history"."""

    ABOUT = ("Poses saved by clip_step.py teach (PiPER Sandbox Scripts/Doser Assembly). q_cmd: "
             "the joint angles sent (deg), which a run sends again exactly; q_read: the arm's "
             "own reading there (the mean of clip_settings.READ_SAMPLES readings) and its "
             "spread. tcp, tcp_read: where those put the TCP (mm, arm frame), TCP_MM from the "
             "flange. yaw: the fingers' closing line (deg). gripper_mm: the gripper's reading.")

    def __init__(self, path):
        self.path = path
        self.data = {"about": self.ABOUT, "poses": {}, "history": []}
        if os.path.exists(path):
            with open(path) as f:
                self.data = json.load(f)
            self.data.setdefault("poses", {})
            self.data.setdefault("history", [])

    def __contains__(self, name):
        return name in self.data["poses"]

    def get(self, name):
        return self.data["poses"].get(name)

    def names(self):
        return sorted(self.data["poses"])

    def save(self, name, record):
        old = self.data["poses"].get(name)
        if old:
            self.data["history"].append(old)
        self.data["poses"][name] = record
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1)
            f.write("\n")
        os.replace(tmp, self.path)  # never a half-written file


def record(name, q_cmd, q_read, spread, gripper_mm, dry_run, note=""):
    x, y, z, yaw, tl = describe(q_cmd)
    return {"name": name, "q_cmd": [round(v, 3) for v in q_cmd],
            "q_read": [round(v, 3) for v in q_read], "q_read_spread": [round(v, 3) for v in spread],
            "tcp": [round(x, 3), round(y, 3), round(z, 3)],
            "tcp_read": [round(v, 3) for v in tcp(q_read)],
            "yaw": round(yaw, 3), "tilt": round(tl, 3), "gripper_mm": round(gripper_mm, 2),
            "tcp_mm": C.TCP_MM, "saved_utc": now_utc(), "dry_run": dry_run, "note": note,
            "deck": C.DECK}


def deck_problem(name, rec):
    """Why a saved pose can't be used on the deck chosen now ('' if it can). A pose belongs to the
    deck it was taught on: on another deck its angles point at that deck's spots, and every check
    still passes, because each pose is fine on its own. Poses saved before decks existed count as
    deck "" (PR #114's wall test print)."""
    taught = rec.get("deck", "")
    if taught == C.DECK:
        return ""
    def label(d):
        return f"deck {d}" if d else "no deck (PR #114's wall test print)"
    return (f"{name} was taught on {label(taught)}, but clip_settings.DECK is now {C.DECK!r}: "
            "teach it again on this deck, or give --poses the file it was taught into")
