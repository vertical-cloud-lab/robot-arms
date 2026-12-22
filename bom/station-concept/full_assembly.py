#!/usr/bin/env python3
"""The PiPER building the whole changed doser, all but its soldering and wiring: a planned animation (#94).

arm-doser/ redesigned powder-doser's #193 doser so that every screw, bolt and nut is a snap, a peg or a push pin,
and listed the order the arm would build it in, but never planned the arm's moves. This plans them. The arm, with
PR #10's camera mount and Menagerie's stock fingers, takes each part from its nest on the deck and puts it in along the
straight line arm-doser/check_doser.py swept. It uses the 175 mm auger that prints on an A1 mini
(arm-doser/short_auger.py) and Monday's motor clip with its tab turned into a fin.

What is solved and checked, and what is only drawn:

- Every arm pose is inverse kinematics on MuJoCo Menagerie's PiPER, within its joint limits. J5 is kept to the real
  arm's 69 degrees and J6 to the -55..+180 degrees the other scripts here use (by hand it turns -55..+188, and
  can't turn round and round). The camera
  cable's -52..+38 degree J6 window is preferred, and every step's J1 and J6 range is reported in plan.json.
- Each grasp is found on the part's own mesh and checked against the fingers', palm's and camera mount's meshes,
  at the pick and along the insertion line. Then every second frame is checked for contact between the arm and
  everything but the part it holds, and between that part and everything else until its insertion line starts
  (python-fcl; the arm's meshes as Menagerie draws them, the doser's parts cut to 8,000 faces each). The moves
  between a tray and the doser are joint moves, and only this last check covers them.
- The parts are the CAD (#193's, fetched from Onshape and changed in arm-doser/), each moved along its own
  insertion line. A grasp holds its part rigidly and a snap is drawn going home: neither is simulated here. The
  snaps' forces are arm-doser/snap_forces.py's; clip_press.py simulates the motor clip's press.
- Each part waits on the deck in a nest made from this plan by deck_fixtures.py: its own underside, 0.4 mm under
  it, walled on every side, slotted wherever the hand comes low. The tapper is built in an auger station made the
  same way, and the stand on a jig in the well (leg sockets, posts under the back bracket's rails and the Base).
  With those (/tmp/full-assembly/fixtures.pkl), the video starts from a bare bench while a person sets the deck up,
  and the contact checks include them. deck_physics.py checks that each part stays put in them.

    python arm-doser/short_auger.py                 # the parts, assembled, into /tmp/full-assembly/parts
    MUJOCO_GL=egl python full_assembly.py --replan --no-check   # plan (about 13 min)
    MUJOCO_GL=egl python deck_fixtures.py           # the nests, station and jig, from the plan (about 6 min)
    MUJOCO_GL=egl python full_assembly.py           # check, with the fixtures -> full-assembly/plan.json
    MUJOCO_GL=egl python full_assembly.py --no-check --stills 2000,4400        # PNG stills of those frames
    MUJOCO_GL=egl python full_assembly.py --no-check --video /tmp/full-assembly/full-assembly.mp4 --workers 4
    MUJOCO_GL=egl python full_assembly.py --no-check --storyboard 20,430,644,2994,5044,5690   # storyboard.png

The plan is kept in /tmp/full-assembly/plan.pkl, and a run without --replan reuses it. With --no-check, plan.json
is written without its two contact sections. Stills and video frames count from the start of the deck's setup.
"""
from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import pathlib
import pickle
import shutil
import subprocess
import sys
import time

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
import trimesh  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import animate_station as st  # noqa: E402

FA = pathlib.Path(os.environ.get("FULL_ASSEMBLY_DIR", "/tmp/full-assembly"))
PARTS = FA / "parts"            # short_auger.py writes every part here: assembled, level frame, mm
OUT = HERE / "full-assembly"
FPS = 30
W, H = 1280, 720

# ----------------------------------------------------------------------------- the arm
J5_MAX = math.radians(69.0)                                   # PR #114: the real joint stops at 70
J6_OFF = math.radians(64.3)                                   # real J6 = model J6 + 64.3 deg (2026-12-18)
J6_HARD = (math.radians(-55.0) - J6_OFF, math.radians(180.0) - J6_OFF)    # real degrees; README, the earlier cell
J6_CABLE = (math.radians(-52.0) - J6_OFF, math.radians(38.0) - J6_OFF)    # PR #83's camera cable window
J6_MID = 0.5 * (J6_CABLE[0] + J6_CABLE[1])
Q_HOME = np.array([0.0, 0.55, -0.75, 0.0, 0.75, J6_MID])
TIP = 25.0       # mm: Menagerie's fingertips end 25 mm past the TCP (tcp site 115 mm from the flange)
W_MAX = 70.0     # mm: the gripper opens to 70


def real_deg(q: np.ndarray) -> list[float]:
    """Joint angles in degrees as the real arm reads them (J6 offset)."""
    out = np.degrees(np.asarray(q, float)).tolist()
    out[5] = math.degrees(q[5] + J6_OFF)
    return [round(v, 1) for v in out]


def rx(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1.0, 0, 0], [0, c, -s], [0, s, c]])


def rz(a: float) -> np.ndarray:
    return st.rotz(a)


def rot_axis(axis, a: float) -> np.ndarray:
    return st.rot(np.asarray(axis, float) / np.linalg.norm(axis), a)


# ----------------------------------------------------------------------------- the deck (world, metres)
# The doser's level frame (arm-doser: mm, x across, y along the auger to its outlet, z up) sits with the Base's
# underside on the bench top: the legs stand in a jig at the bottom of a well cut through the bench, so the arm
# reaches every joint from above (arm-doser README, "Build order"). It is turned half round (level x and y are
# world -x and -y): the collar's ears lean toward level -x, and the arm tilts its tool outward, not back toward itself.
DOSER_XY = np.array([0.255, -0.020])
DOSER_YAW = math.pi
WELL = (-205.0, 175.0, -290.0, 145.0)       # level mm: x0, x1, y0, y1 of the hole in the bench
WELL_DEPTH = 0.285
TRAY_H = 0.004
BENCH = (-0.40, 0.66, -0.62, 0.62)          # world x0, x1, y0, y1
AUGER_AXIS_Z = 0.040                        # the auger station holds the tube's axis this high


def doser_frame() -> tuple[np.ndarray, np.ndarray]:
    return np.array([DOSER_XY[0], DOSER_XY[1], 0.0058]), rz(DOSER_YAW)


def level_rect(x0, x1, y0, y1) -> tuple[float, float, float, float]:
    """A level-frame rectangle (mm) on the bench, in world (m)."""
    O, R = doser_frame()
    c = np.array([O + R @ (np.array([x, y, 0.0]) / 1000) for x in (x0, x1) for y in (y0, y1)])
    return c[:, 0].min(), c[:, 0].max(), c[:, 1].min(), c[:, 1].max()


# ----------------------------------------------------------------------------- the parts
COL = {"pla": "0.93 0.47 0.13 1", "petg": "0.18 0.45 0.85 1", "pin": "0.98 0.80 0.18 1", "bought": "0.42 0.44 0.48 1",
       "black": "0.13 0.13 0.15 1", "wood": "0.66 0.50 0.33 1", "steel": "0.78 0.79 0.81 1", "white": "0.95 0.95 0.92 1",
       "stepper": "0.22 0.23 0.25 1", "green": "0.20 0.62 0.36 1"}
UNITS = {   # unit: (meshes, colours, label)
    "back-bracket": (["back-bracket"], ["pla"], "back bracket"),
    "base": (["base"], ["pla"], "Base"),
    "side-bracket-a": (["side-bracket-a"], ["pla"], "side bracket"),
    "side-bracket-b": (["side-bracket-b"], ["pla"], "side bracket"),
    "servo-r": (["servo-body-1", "servo-spline-2", "servo-pinion-2"], ["black", "steel", "white"], "servo"),
    "servo-l": (["servo-body-2", "servo-spline-1", "servo-pinion-1"], ["black", "steel", "white"], "servo"),
    "plate": (["mounting-plate-arm"], ["pla"], "mounting plate"),
    "hinge-cap-left": (["hinge-cap-left"], ["petg"], "hinge cap"),
    "hinge-cap-right": (["hinge-cap-right"], ["petg"], "hinge cap"),
    "c-clip-1": (["c-clip-1"], ["pla"], "C-clip"),
    "c-clip-2": (["c-clip-2"], ["pla"], "C-clip"),
    "stepper": (["stepper"], ["stepper"], "stepper"),
    "pinion": (["stepper-pinion-20t"], ["white"], "20T pinion"),
    "motor-clip": (["motor-clip"], ["petg"], "motor clip"),
    "collar": (["tap-collar"], ["pla"], "tap collar"),
    "solenoid": (["solenoid-yoke", "solenoid-coil", "solenoid-plunger"], ["steel", "bought", "steel"], "solenoid"),
    "strap": (["solenoid-strap"], ["petg"], "solenoid strap"),
    "auger": (["auger"], ["white"], "auger"),
    "cap": (["cap"], ["green"], "auger cap"),
    "collar-clip": (["collar-clip"], ["petg"], "collar clip"),
    "leg-1": (["leg-1"], ["wood"], "leg"), "leg-2": (["leg-2"], ["wood"], "leg"), "leg-3": (["leg-3"], ["wood"], "leg"),
}
PIN_NAMES = ["leg 3 left", "leg 3 right", "back left", "back right", "side-a front", "side-a back", "side-b front",
             "side-b back", "leg 1 front", "leg 1 back", "leg 2 front", "leg 2 back"]
for _p in PIN_NAMES:
    UNITS[f"pin {_p}"] = ([f"pin {_p}"], ["pin"], "push pin")
# arm-doser/arm_doser.py's STAND_JOINTS: each pin's head underside (level mm) and the way the pin goes in
PIN_PLACE = {
    "side-a front": ((60.809, 21.093, 10.185), (0, 0, -1)), "side-a back": ((60.809, 117.093, 10.185), (0, 0, -1)),
    "side-b front": ((-93.591, 21.093, 10.185), (0, 0, -1)), "side-b back": ((-93.591, 117.093, 10.185), (0, 0, -1)),
    "back left": ((-36.38, -30.407, -2.02), (0, 0, -1)), "back right": ((3.609, -30.407, -2.02), (0, 0, -1)),
    "leg 1 front": ((115.11, 44.593, -7.315), (-1, 0, 0)), "leg 1 back": ((115.11, 84.593, -7.315), (-1, 0, 0)),
    "leg 2 front": ((-147.91, 44.593, -7.315), (1, 0, 0)), "leg 2 back": ((-147.91, 84.593, -7.315), (1, 0, 0)),
    "leg 3 left": ((-36.38, -223.31, -23.315), (0, 1, 0)), "leg 3 right": ((3.62, -223.31, -23.315), (0, 1, 0)),
}
# arm_doser.py: the collar's ears point along EAR_T; the solenoid slides in along E_U and drops HOVER mm along -y
_U2 = np.array([0.949, -0.314]) / np.hypot(0.949, -0.314)
E_U = np.array([_U2[0], 0.0, _U2[1]])
EAR_T = np.array([-_U2[1], 0.0, _U2[0]])
HOVER = 2.5
AUGER_AXIS = np.array([-16.5, 0.0, 37.5])     # a point on the auger's axis, level mm (the axis runs along y)
CAP_THREAD = 25.0                             # mm the cap travels from its thread's first touch to home
CAP_TURNS = 7.0                               # arm-doser README: about 7 turns
STROKE = math.radians(80.0)                   # J6 turns the cap 80 degrees a stroke (README)


def load_meshes() -> dict[str, trimesh.Trimesh]:
    out = {}
    for names, _, _ in UNITS.values():
        for n in names:
            if n not in out:
                out[n] = trimesh.load(PARTS / f"{n}.stl", force="mesh")
    return out


def light(m: trimesh.Trimesh, faces: int = 16000) -> trimesh.Trimesh:
    """A copy with at most `faces` faces, for contact checks and rendering."""
    if len(m.faces) <= faces:
        return m.copy()
    import fast_simplification
    v, f = fast_simplification.simplify(np.asarray(m.vertices, np.float32), np.asarray(m.faces, np.int64),
                                        target_reduction=1 - faces / len(m.faces))
    return trimesh.Trimesh(v, f, process=False)


# ----------------------------------------------------------------------------- the gripper
def gripper_meshes(m: mujoco.MjModel) -> dict[str, trimesh.Trimesh]:
    """The two fingers (closed), and the palm with the camera mount, in the TCP frame, mm."""
    d = mujoco.MjData(m)
    d.qpos[:6] = [0, 1.0, -1.2, 0, 0.5, 0.3]
    mujoco.mj_kinematics(m, d)
    s = m.site("tcp").id
    p, R = d.site_xpos[s], d.site_xmat[s].reshape(3, 3)
    parts = {"finger7": [], "finger8": [], "palm": []}
    for g in range(m.ngeom):
        bn = m.body(m.geom_bodyid[g]).name
        if bn not in ("link6", "link7", "link8") or m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH:
            continue
        if m.geom_group[g] == 3:
            continue
        mid = m.geom_dataid[g]
        v = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
        f = m.mesh_face[m.mesh_faceadr[mid]:m.mesh_faceadr[mid] + m.mesh_facenum[mid]]
        vw = d.geom_xpos[g] + v @ d.geom_xmat[g].reshape(3, 3).T
        key = {"link7": "finger7", "link8": "finger8"}.get(bn, "palm")
        parts[key].append(trimesh.Trimesh((vw - p) @ R * 1000.0, f.copy(), process=False))
    return {k: trimesh.util.concatenate(v) for k, v in parts.items()}


def gripper_at(G: dict, w_mm: float) -> list[tuple[str, trimesh.Trimesh]]:
    f7 = G["finger7"].copy()
    f7.apply_translation([0, -w_mm / 2, 0])
    f8 = G["finger8"].copy()
    f8.apply_translation([0, w_mm / 2, 0])
    return [("finger7", f7), ("finger8", f8), ("palm", G["palm"])]


# ----------------------------------------------------------------------------- grasps
class Grasp:
    """A grip in a unit's own (level) frame: TCP point p (mm) and tool frame R (columns x, y = closing,
    z = approach), with the fingers' opening w (mm)."""

    def __init__(self, p, R, w: float, note: str = ""):
        self.p, self.R, self.w, self.note = np.asarray(p, float), np.asarray(R, float), float(w), note

    def tool(self, O, Ru) -> tuple[np.ndarray, np.ndarray]:
        return np.asarray(O) + Ru @ (self.p / 1000.0), Ru @ self.R

    def flipped(self) -> "Grasp":
        return Grasp(self.p, self.R @ np.diag([-1.0, -1.0, 1.0]), self.w, self.note)

    def T(self) -> np.ndarray:
        t = np.eye(4)
        t[:3, :3], t[:3, 3] = self.R, self.p
        return t


def frame_from(closing, approach) -> np.ndarray:
    z = np.asarray(approach, float)
    z = z / np.linalg.norm(z)
    y = np.asarray(closing, float)
    y = y - z * (y @ z)
    y = y / np.linalg.norm(y)
    return np.column_stack([np.cross(y, z), y, z])


def close_on(mesh: trimesh.Trimesh, tips, R: np.ndarray, half_w: float = 8.0, band: float = 10.0):
    """Close the fingers on `mesh` from outside, the fingertips' ends at `tips` (mm), tool frame R. The pads are
    2*half_w wide and `band` deep. Returns the TCP (centred between the pads' first touches) and the opening."""
    c = np.asarray(tips, float) - R[:, 2] * TIP
    xs = np.linspace(-half_w, half_w, 5)
    zs = np.linspace(TIP - band, TIP - 0.5, 5)
    stops = {}
    for sgn in (1, -1):
        o = np.array([c + R[:, 0] * x + R[:, 2] * z + R[:, 1] * sgn * 45.0 for x in xs for z in zs])
        dv = np.repeat([-sgn * R[:, 1]], len(o), axis=0)
        loc, ray, _ = mesh.ray.intersects_location(o, dv, multiple_hits=False)
        if len(ray) < 4:
            return None
        ys = (loc - c) @ R[:, 1]
        stops[sgn] = float(ys.max() if sgn > 0 else ys.min())
    w = stops[1] - stops[-1]
    if not (2.0 < w < W_MAX - 4.0):
        return None
    return c + R[:, 1] * 0.5 * (stops[1] + stops[-1]), w


class Checker:
    """FCL contact checks of the gripper, held in a grasp, against parts in one (level, mm) frame."""

    def __init__(self, G: dict, meshes: dict[str, trimesh.Trimesh]):
        self.G = G
        self.M = {k: light(v, 6000) for k, v in meshes.items()}
        self.grip = {}

    def hits(self, g: Grasp, w: float, others: list[str], shift=np.zeros(3)) -> set[str]:
        if not others:
            return set()
        mgr = trimesh.collision.CollisionManager()
        for n in others:
            mgr.add_object(n, self.M[n])
        gm = trimesh.collision.CollisionManager()
        T = g.T()
        T[:3, 3] = T[:3, 3] + shift
        for k, mesh in gripper_at(self.G, w):
            gm.add_object(k, mesh, transform=T)
        hit, names = gm.in_collision_other(mgr, return_names=True)
        return {b for _, b in names} if hit else set()


def auto_grasp(C: Checker, unit_meshes: list[str], approach, closings, present: list[str], move=None, dist=0.0,
               depths=(6.0, 9.0, 13.0), step=5.0, prefer=None, note="", release: float = 0.0,
               allow_touch: bool = False) -> Grasp:
    """Search the unit's surface, seen along `approach`, for a grip the fingers close on without touching the unit
    anywhere else, or any part in `present` with the unit seated or anywhere on its insertion line."""
    mesh = trimesh.util.concatenate([C.M[n] for n in unit_meshes])
    full = trimesh.util.concatenate([trimesh.load(PARTS / f"{n}.stl", force="mesh") for n in unit_meshes])
    a = np.asarray(approach, float) / np.linalg.norm(approach)
    ref = np.asarray(prefer, float) if prefer is not None else full.center_mass if full.is_volume else full.centroid
    # a grid across the approach
    u = np.cross(a, [0, 0, 1.0]) if abs(a[2]) < 0.9 else np.cross(a, [1.0, 0, 0])
    u /= np.linalg.norm(u)
    v = np.cross(a, u)
    pu, pv = (full.vertices - ref) @ u, (full.vertices - ref) @ v
    cands = []
    for su in np.arange(pu.min() + 2, pu.max() - 1, step):
        for sv in np.arange(pv.min() + 2, pv.max() - 1, step):
            o = ref + u * su + v * sv - a * 400.0
            loc, _, _ = full.ray.intersects_location([o], [a], multiple_hits=False)
            if not len(loc):
                continue
            top = loc[0]
            for dep in depths:
                for cl in closings:
                    R = frame_from(cl, a)
                    r = close_on(full, top + a * dep, R)
                    if r is None:
                        continue
                    c, w = r
                    score = float(np.linalg.norm(np.cross(c - ref, a))) + 0.15 * w + 0.4 * dep
                    cands.append((score, c, R, w, dep))
    cands.sort(key=lambda t: t[0])
    for score, c, R, w, dep in cands:
        g = Grasp(c, R, w, note)
        if C.hits(g, w + 1.0, unit_meshes):
            continue
        if C.hits(g, w, present, shift=-np.asarray(move, float) * release if release else np.zeros(3)):
            continue
        if move is not None and dist and C.hits(g, w, present, shift=-np.asarray(move, float) * dist):
            continue
        if move is not None and dist and C.hits(g, w, present, shift=-np.asarray(move, float) * dist * 0.5):
            continue
        return g
    if allow_touch:                 # the nearest grasp clear of the part itself; put() reports what it touches
        for score, c, R, w, dep in cands:
            g = Grasp(c, R, w, note + " (touches)")
            if not C.hits(g, w + 1.0, unit_meshes):
                return g
    raise RuntimeError(f"no clear grasp for {note} ({len(cands)} candidates)")


def pin_grasp(j: str) -> Grasp:
    """A push pin held by its 12 mm head from above, the fingers across it. For a pin that goes in straight down,
    the fingertips end 0.6 mm above the head's underside; for one that goes in sideways, the pads stand 0.5 mm
    back from the underside (the fingers taper, 25 mm wide where they meet the head) and their tips 3 mm below its
    centre, so they stop short of the wall as the head seats."""
    p, d = PIN_PLACE[j]
    p, d = np.asarray(p, float), np.asarray(d, float)
    if d[2] < 0:
        R = frame_from((1, 0, 0), (0, 0, -1))
        tips = p + np.array([0, 0, 0.6])
    else:
        across = np.cross(d, (0, 0, 1.0))
        R = frame_from(across, (0, 0, -1))
        tips = p - d * 13.0 + np.array([0, 0, -3.0])
    return Grasp(tips - R[:, 2] * TIP, R, 12.0, f"pin {j}")


# ----------------------------------------------------------------------------- the plan
class Plan:
    """The arm's joints, the gripper and every unit's pose, frame by frame (FPS), kinematic."""

    def __init__(self, m: mujoco.MjModel, poses: dict):
        self.m = m
        self.arm = st.Arm(m)
        self.arm.lo[4], self.arm.hi[4] = -J5_MAX, J5_MAX
        self.arm.lo[5], self.arm.hi[5] = J6_HARD
        self.q = Q_HOME.copy()
        self.w = 0.050
        self.pose = {k: (np.array(v[0], float), np.array(v[1], float)) for k, v in poses.items()}
        self.held: list[str] = []
        self.rel: dict[str, tuple] = {}
        self.frames: list[dict] = []
        self.ui = {"title": "", "sub": "", "k": 0, "n": 0, "focus": [0.3, 0.0, 0.05], "ff": 1}
        self.steps: list[dict] = []
        self.speed = 1.0
        self.skip = 1             # time-lapse: keep every skip-th frame
        self._tick = 0
        self.no_check: set[int] = set()     # frames where the part in hand is on its insertion line

    def tcp(self, q=None) -> tuple[np.ndarray, np.ndarray]:
        return self.arm.fk(self.q if q is None else q)

    def _update_held(self) -> None:
        if not self.held:
            return
        p, R = self.tcp()
        for u in self.held:
            rp, rR = self.rel[u]
            self.pose[u] = (p + R @ rp, R @ rR)

    def frame(self, insert: bool = False) -> None:
        self._update_held()
        self._tick += 1
        if self._tick % self.skip:
            return
        if insert:
            self.no_check.add(len(self.frames))
        self.frames.append({"q": self.q.copy(), "w": self.w,
                            "pose": {k: (v[0].copy(), v[1].copy()) for k, v in self.pose.items()},
                            "ui": json.loads(json.dumps(self.ui)), "held": list(self.held)})

    def n(self, dur: float) -> int:
        return max(2, int(round(dur * FPS / self.speed)))

    # -- inverse kinematics
    def solve(self, p, R, q_prev=None, tol: float = 1e-3) -> np.ndarray | None:
        q_prev = self.q if q_prev is None else q_prev
        best, best_cost = None, 1e18
        seeds = [q_prev.copy()]
        for sd in st.SEEDS[:6]:
            s2 = sd.copy()
            s2[0] = math.atan2(p[1], p[0])
            for j6 in (J6_MID, J6_MID + 1.6, J6_MID - 0.6):
                s3 = s2.copy()
                s3[5] = j6
                seeds.append(s3)
        for s in seeds:
            q, err = self.arm.ik(np.asarray(p, float), np.asarray(R, float), s, 250)
            if err > tol:
                continue
            cost = float(np.sum(np.abs(q - q_prev) * np.array([1.0, 1.0, 1.0, 0.6, 0.6, 0.25])))
            if not (J6_CABLE[0] <= q[5] <= J6_CABLE[1]):
                cost += 2.0 + 2.0 * min(abs(q[5] - J6_CABLE[0]), abs(q[5] - J6_CABLE[1]))
            if cost < best_cost:
                best, best_cost = q, cost
            if cost < 0.05:
                break
        return best

    def must(self, p, R, q_prev=None) -> np.ndarray:
        q = self.solve(p, R, q_prev)
        if q is None:
            raise RuntimeError(f"IK failed at {np.round(p, 4)}")
        return q

    # -- motions
    def joint_to(self, q1: np.ndarray, dur: float | None = None) -> None:
        q0 = self.q.copy()
        if dur is None:
            dq = np.abs(q1 - q0)
            dur = 0.45 + 0.75 * float(dq[:5].max()) + 0.25 * float(dq[5])
        n = self.n(dur)
        for i in range(1, n + 1):
            self.q = q0 + st.smooth(i / n) * (q1 - q0)
            self.frame()

    def line(self, p1, R1=None, dur: float = 0.6, insert: bool = False) -> None:
        p0, R0 = self.tcp()
        R1 = R0 if R1 is None else R1
        n = self.n(dur)
        for i in range(1, n + 1):
            s = st.smooth(i / n)
            q, err = self.arm.ik(p0 + s * (np.asarray(p1) - p0), st.slerp_R(R0, R1, s), self.q, 200)
            if err > 3e-3:
                raise RuntimeError(f"straight line lost at {np.round(p0 + s * (np.asarray(p1) - p0), 4)} ({err:.4f})")
            self.q = q
            self.frame(insert)

    def grip(self, w_m: float, dur: float = 0.3) -> None:
        w0, n = self.w, self.n(dur)
        w_m = min(w_m, W_MAX / 1000)
        for i in range(1, n + 1):
            self.w = w0 + st.smooth(i / n) * (w_m - w0)
            self.frame()

    def hold(self, dur: float) -> None:
        for _ in range(self.n(dur)):
            self.frame()

    def attach(self, names: list[str]) -> None:
        p, R = self.tcp()
        for u in names:
            up, uR = self.pose[u]
            self.rel[u] = (R.T @ (up - p), R.T @ uR)
        self.held = list(names)

    def detach(self) -> None:
        self._update_held()
        self.held = []

    def up_to(self, p, R, want: float, q_prev=None) -> tuple[np.ndarray, np.ndarray]:
        """The highest of p + want, p + 0.75 want ... p straight up that the arm reaches with this tool frame."""
        for f in (1.0, 0.75, 0.5, 0.3, 0.15, 0.0):
            pp = np.asarray(p) + np.array([0, 0, want * f])
            q = self.solve(pp, R, q_prev)
            if q is not None:
                return pp, q
        raise RuntimeError(f"unreachable at {np.round(p, 4)}")


# ----------------------------------------------------------------------------- the scene
def bench_geoms(jig: bool = True) -> list[str]:
    O, _ = doser_frame()
    x0, x1, y0, y1 = level_rect(*WELL)
    bx0, bx1, by0, by1 = BENCH
    t = 0.025
    col = "0.86 0.80 0.70 1"
    g = []

    def bx(a0, a1, b0, b1, c0, c1, rgba):
        g.append(f'<geom type="box" pos="{(a0 + a1) / 2:.4f} {(b0 + b1) / 2:.4f} {(c0 + c1) / 2:.4f}" '
                 f'size="{(a1 - a0) / 2:.4f} {(b1 - b0) / 2:.4f} {(c1 - c0) / 2:.4f}" rgba="{rgba}" '
                 f'contype="0" conaffinity="0"/>')

    bx(bx0, x0, by0, by1, -t, 0, col)
    bx(x1, bx1, by0, by1, -t, 0, col)
    bx(x0, x1, by0, y0, -t, 0, col)
    bx(x0, x1, y1, by1, -t, 0, col)
    wall = "0.36 0.36 0.38 1"
    d = WELL_DEPTH
    bx(x0 - 0.004, x0, y0, y1, -d, -t, wall)
    bx(x1, x1 + 0.004, y0, y1, -d, -t, wall)
    bx(x0, x1, y0 - 0.004, y0, -d, -t, wall)
    bx(x0, x1, y1, y1 + 0.004, -d, -t, wall)
    bx(x0, x1, y0, y1, -d - 0.004, -d, "0.30 0.30 0.32 1")
    if not jig:                  # deck_fixtures.py's stand jig is drawn as a mesh
        return g
    # the jig: a sole plate and a socket round each leg's foot
    jig = "0.25 0.42 0.62 1"
    for leg, (lx0, lx1, ly0, ly1, lz0) in {"leg-1": (99.6, 109.1, 35.1, 94.1, -239.8),
                                          "leg-2": (-141.9, -132.4, 35.1, 94.1, -239.8),
                                          "leg-3": (-45.9, 13.1, -217.3, -207.8, -255.8)}.items():
        foot = O[2] + lz0 / 1000
        bx(*level_rect(lx0 - 6, lx1 + 6, ly0 - 6, ly1 + 6), -d, foot + 0.035, jig)
    bx(*level_rect(-150, 120, 40, 90), -d, -d + 0.012, jig)
    bx(*level_rect(-40, 10, -220, 60), -d, -d + 0.012, jig)
    return g


def scene_xml(md: pathlib.Path, mount: list[str], statics: list[str], units: dict, fixtures=None) -> str:
    st.scene_xml(md, mount, "dfa")        # writes piper_cell.xml: the arm, its tcp site and the camera mount
    assets, bodies = [], []
    fa = md / "assets" / "fa"
    fa.mkdir(parents=True, exist_ok=True)
    for fx in fixtures or []:
        f = fa / f"fx_{fx['name']}.stl"
        m = trimesh.load(FIX_STL / f"{fx['name']}-draw.stl", force="mesh")
        m.apply_scale(0.001)
        m.export(f)
        assets.append(f'<mesh name="fx_{fx["name"]}" file="fa/fx_{fx["name"]}.stl"/>')
        bodies.append(f'<body name="fx_{fx["name"]}" mocap="true"><geom type="mesh" mesh="fx_{fx["name"]}" '
                      f'rgba="{FIX_COL[fx["kind"]]}" contype="0" conaffinity="0"/></body>')
    meshes = load_meshes()
    for n, msh in meshes.items():
        safe = n.replace(" ", "_")
        f = fa / f"{safe}.stl"
        if not f.exists():
            lm = light(msh, 20000)
            lm.apply_scale(0.001)
            lm.export(f)
        assets.append(f'<mesh name="fa_{safe}" file="fa/{safe}.stl"/>')
    for u, (names, cols, _) in UNITS.items():
        if u not in units:
            continue
        geoms = "".join(f'<geom type="mesh" mesh="fa_{n.replace(" ", "_")}" rgba="{COL[c]}" contype="0" conaffinity="0"/>'
                        for n, c in zip(names, cols))
        bodies.append(f'<body name="u_{u.replace(" ", "_")}" mocap="true">{geoms}</body>')
    mount_assets = "".join(f'<mesh name="mount_{n}" file="mount_{n}.stl"/>' for n in mount)
    return f"""<mujoco model="full_assembly">
  <include file="piper_cell.xml"/>
  <statistic center="0.2 0 0.1" extent="1.2"/>
  <visual>
    <global offwidth="{W}" offheight="{H}"/>
    <quality shadowsize="2048" offsamples="4"/>
    <headlight ambient="0.40 0.40 0.40" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/>
    <map znear="0.01" zfar="20" shadowclip="1.8"/>
  </visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.97 0.97 0.98" rgb2="0.86 0.88 0.91" width="64" height="384"/>
    {mount_assets}
    {"".join(assets)}
  </asset>
  <worldbody>
    <light pos="0.5 -0.4 2.0" dir="-0.2 0.15 -1" directional="true" castshadow="true" diffuse="0.55 0.55 0.55"/>
    {"".join(statics)}
    {"".join(bodies)}
  </worldbody>
</mujoco>"""


# ----------------------------------------------------------------------------- the build
def rect_of(V: np.ndarray, margin: float = 0.010) -> tuple[float, float, float, float]:
    return (V[:, 0].min() - margin, V[:, 0].max() + margin, V[:, 1].min() - margin, V[:, 1].max() + margin)


def overlap(a, b) -> bool:
    return a[0] < b[1] and b[0] < a[1] and a[2] < b[3] and b[2] < a[3]


class Builder:
    def __init__(self, m: mujoco.MjModel, G: dict):
        self.m = m
        self.M = load_meshes()
        self.hull = {n: (msh.convex_hull.vertices if len(msh.vertices) > 64 else msh.vertices) for n, msh in self.M.items()}
        self.C = Checker(G, self.M)
        self.doser = doser_frame()
        self.P = Plan(m, {leg: self.doser for leg in ("leg-1", "leg-2", "leg-3")})
        wr = level_rect(*WELL)
        well = (wr[0] - 0.01, wr[1] + 0.01, wr[2] - 0.01, wr[3] + 0.01)
        self.occupied = [well, (-0.10, 0.10, -0.10, 0.10)]      # the well; the arm's base
        self.trays: list[tuple] = []
        self.stations: list[tuple] = []
        self.present = {"doser": ["leg-1", "leg-2", "leg-3"], "auger": []}
        self.report: list[dict] = []
        self.k = 0
        self.N = 0

    # -- where things lie
    def unit_V(self, names: list[str]) -> np.ndarray:
        return np.vstack([self.hull[n] for u in names for n in UNITS[u][0]]) / 1000.0

    def tray_pose(self, names: list[str], flips: list, dest) -> tuple[np.ndarray, np.ndarray]:
        """A spot on the bench for the unit, lying so the arm takes it straight down with the fingers turned as
        they will be when it goes in (for a grasp, or its half-turned twin, that reaches the place): the nearest
        free spot the arm reaches."""
        V = self.unit_V(names)
        spots = []
        for r in np.arange(0.18, 0.451, 0.02):
            for a_deg in np.arange(-178, 180, 4.0):
                a = math.radians(a_deg)
                spots.append(np.array([r * math.cos(a), r * math.sin(a)]))
        p_place = flips[0][0].tool(*dest)[0]
        th_place = math.atan2(p_place[1], p_place[0])
        spots.sort(key=lambda s: np.linalg.norm(s - p_place[:2]) + 0.25 * np.linalg.norm(s))
        for extra, s in [(e, s) for e in (0.0, math.pi / 2, -math.pi / 2) for s in spots]:
            dth = math.atan2(s[1], s[0]) - th_place + extra
            for gg, q_place in flips:
                R_place = gg.tool(*dest)[1]
                yv = R_place[:, 1].copy()
                yv[2] = 0.0
                if np.linalg.norm(yv) < 0.3:
                    yv = R_place[:, 0].copy()
                    yv[2] = 0.0
                Rt = rz(dth) @ frame_from(yv, (0, 0, -1))
                Ru = Rt @ gg.R.T
                Vw = V @ Ru.T
                cxy = 0.5 * (Vw[:, :2].min(0) + Vw[:, :2].max(0))
                Ou = np.array([s[0] - cxy[0], s[1] - cxy[1], TRAY_H - Vw[:, 2].min()])
                rect = rect_of(Vw + Ou, 0.008)
                if rect[0] < BENCH[0] + 0.02 or rect[1] > BENCH[1] - 0.02 or rect[2] < BENCH[2] + 0.02 or rect[3] > BENCH[3] - 0.02:
                    continue
                if any(overlap(rect, o) for o in self.occupied):
                    continue
                pk, Rk = gg.tool(Ou, Ru)
                q = self.P.solve(pk, Rk)
                if q is None or self.P.solve(pk + np.array([0, 0, 0.03]), Rk, q) is None:
                    continue
                self.occupied.append(rect)
                self.trays.append(rect_of(Vw + Ou, 0.006))
                return Ou, Ru
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7, 7))
        for o in self.occupied:
            ax.add_patch(plt.Rectangle((o[0], o[2]), o[1] - o[0], o[3] - o[2], fill=False))
        ax.add_patch(plt.Circle((0, 0), 0.435, fill=False, ls="--"))
        ax.set_xlim(-0.5, 0.7)
        ax.set_ylim(-0.6, 0.6)
        ax.set_aspect("equal")
        fig.savefig(FA / "layout_fail.png")
        raise RuntimeError(f"no tray spot for {names}")

    def place_station(self, name: str, make, tests, footprint) -> tuple[np.ndarray, np.ndarray]:
        """The first spot and turn for a station where every pose in `tests` is reachable."""
        for r in (0.25, 0.30, 0.21, 0.34):
            for a_deg in (100, -100, 125, -125, 150, -150, 180, 75, -75):
                a = math.radians(a_deg)
                for dpsi in (180, 150, -150, 120, -120, 90, -90):
                    O, R = make(np.array([r * math.cos(a), r * math.sin(a)]), a + math.radians(dpsi))
                    rect = rect_of(footprint(O, R), 0.015)
                    if any(overlap(rect, o) for o in self.occupied):
                        continue
                    q = Q_HOME
                    ok = True
                    for g, shift in tests:
                        p, Rt = g.tool(O + R @ (np.asarray(shift) / 1000.0), R)
                        q2 = self.P.solve(p, Rt, q)
                        if q2 is None:
                            q2 = self.P.solve(p, Rt @ np.diag([-1.0, -1, 1]), q)
                        if q2 is None:
                            ok = False
                            break
                        q = q2
                    if ok:
                        self.occupied.append(rect)
                        self.stations.append((name, rect, O, R))
                        print(f"  {name}: r {r:.2f} at {a_deg} deg, turned {dpsi} deg", flush=True)
                        return O, R
        raise RuntimeError(f"no spot for the {name}")

    # -- one part
    def put(self, names: list[str], g: Grasp, where: str, path: list, title: str, sub: str = "", speed: float = 1.0,
            skip: int = 1, src=None, lift: float = 0.08, check_grasp: bool = True, press: str | None = None,
            release: float = 4.0, keep: bool = False, above: float = 0.06) -> None:
        """Take the units `names` (from a tray unless `src` is given) with grasp g and put them in `where` (the
        doser or the auger station), the units' frame following `path`: offsets from its seat (level mm), the first
        where the insertion starts, the last the seat. With `press` (a push pin), the gripper lets go `release` mm
        short of the seat, closes, and pushes the head home with its fingertips ("down") or its fingers' side."""
        P = self.P
        dest = self.frames[where]
        Od, Rd = dest
        if src is None:
            flips = []
            for gg in (g, g.flipped()):
                q = P.q
                for o in path:
                    q = P.solve(*gg.tool(Od + Rd @ (np.asarray(o, float) / 1000.0), Rd), q)
                    if q is None:
                        break
                if q is not None:
                    flips.append((gg, q))
            if not flips:
                raise RuntimeError(f"step {self.k + 1} ({title}): the arm can't reach the place")
            tp = self.tray_pose(names, flips, dest)
            P.pose.update({u: tp for u in names})
        self.k += 1
        P.speed, P.skip = speed, skip
        P.ui.update(title=title, sub=sub, k=self.k, n=self.N, ff=skip * speed)
        O0, R0 = P.pose[names[0]]
        Od, Rd = dest
        waypts = [Od + Rd @ (np.asarray(o, float) / 1000.0) for o in path]
        present = [u for u in self.present[where] if u not in names]
        hits = {}
        d_last = np.asarray(path[-1], float) - np.asarray(path[-2], float)
        d_last /= np.linalg.norm(d_last)
        lpath = [np.asarray(o, float) for o in path]
        top = 1.4
        if press:
            lpath[-1] = lpath[-1] - d_last * release
            waypts[-1] = Od + Rd @ (lpath[-1] / 1000.0)
            if press == "down":                       # how far the part stands above the fingertips, under them
                Vl = np.vstack([self.M[n].vertices for u in names for n in UNITS[u][0]])
                rel = (Vl - (g.p + g.R[:, 2] * TIP)) @ g.R
                near = (np.abs(rel[:, 0]) < 10.0) & (np.abs(rel[:, 1]) < 6.0)
                top = float(max(0.5, -rel[near, 2].min())) if near.any() else 1.4
        if check_grasp:
            meshes_present = [n for u in present for n in UNITS[u][0]]
            for i, o in enumerate(lpath):
                h = self.C.hits(g, g.w, meshes_present, shift=o)
                if h:
                    hits[f"waypoint {i}"] = sorted(h)
            if press:
                fin = -g.R[:, 2] * top if press == "down" else -d_last * 1.5
                h = self.C.hits(g, 0.0, meshes_present, shift=fin)
                if h:
                    hits["pressed home"] = sorted(h)
        best = None
        for gg in (g, g.flipped()):
            pk, Rk = gg.tool(O0, R0)
            qk = P.solve(pk, Rk)
            if qk is None:
                continue
            qs = [P.solve(*gg.tool(waypts[0], Rd), qk)]
            for wp in waypts[1:]:
                if qs[-1] is None:
                    break
                qs.append(P.solve(*gg.tool(wp, Rd), qs[-1]))
            if any(q is None for q in qs):
                continue
            pen = sum(0 if J6_CABLE[0] <= q[5] <= J6_CABLE[1] else 1 for q in [qk, *qs])
            cost = float(np.abs(qk - P.q).sum() + np.abs(qs[0] - qk).sum()) + 3.0 * pen
            if best is None or cost < best[0]:
                best = (cost, gg)
        if best is None:
            raise RuntimeError(f"step {self.k} ({title}): no reachable grasp")
        g = best[1]
        f0 = len(P.frames)
        pk, Rk = g.tool(O0, R0)
        P.grip(min(W_MAX, g.w + 14) / 1000, 0.2)
        pre, q_pre = P.up_to(pk, Rk, 0.04) if Rk[2, 2] < -0.7 else (pk - Rk[:, 2] * 0.035, P.must(pk - Rk[:, 2] * 0.035, Rk))
        P.joint_to(q_pre)
        P.line(pk, Rk, 0.45)
        P.grip(g.w / 1000, 0.25)
        P.attach(names)
        hi, q_hi = P.up_to(pk, Rk, lift)
        P.line(hi, Rk, 0.45)
        ps, Rs = g.tool(waypts[0], Rd)
        above, q_above = P.up_to(ps, Rs, above)
        P.joint_to(q_above)
        P.line(ps, Rs, 0.4)
        for wp in waypts[1:]:
            p_, _ = g.tool(wp, Rd)
            P.line(p_, Rs, 0.25 + 0.012 * np.linalg.norm(p_ - P.tcp()[0]) * 1000 / 10, insert=True)
        if not keep:
            P.detach()
        if press:
            dw = Rd @ d_last
            P.grip(min(W_MAX, g.w + 6) / 1000, 0.15)
            pe, Re = P.tcp()
            back = top + 1.0 if press == "down" else 3.0
            gap = 1.0 if press == "down" else 1.5
            P.line(pe - dw * back / 1000, Re, 0.25, insert=True)
            P.grip(0.0, 0.2)
            P.line(pe - dw * (back - gap) / 1000, Re, 0.15, insert=True)
            P.attach(names)
            P.line(pe - dw * (back - gap - release) / 1000, Re, 0.35, insert=True)
            P.detach()
        if not keep:
            for u in names:
                P.pose[u] = (Od.copy(), Rd.copy())
            if not press:                             # ease off 1.5 mm; open wide only once clear of the parts
                P.grip(min(W_MAX, g.w + 1.5) / 1000, 0.12)
            pe, Re = P.tcp()
            back = pe - Re[:, 2] * 0.05            # clear of the parts round it before the next swing
            q_back = P.solve(back, Re)
            if q_back is None:
                back, q_back = P.up_to(pe, Re, 0.05)
            P.line(back, Re, 0.35)
            P.grip(min(W_MAX, g.w + 10) / 1000, 0.15)
        self.present[where] = [u for u in self.present[where] if u not in names] + list(names)
        qs = [f["q"] for f in P.frames[f0:]]
        j1 = [math.degrees(q[0]) for q in qs]
        j6 = [real_deg(q)[5] for q in qs]
        self.report.append({"step": self.k, "title": title, "units": names, "grasp_mm": round(g.w, 1),
                            "J1_deg": [round(min(j1), 1), round(max(j1), 1)],
                            "J6_real_deg": [round(min(j6), 1), round(max(j6), 1)],
                            "J6_outside_cable_window": any(not (-52.0 <= v <= 38.0) for v in j6),
                            "J5_max_deg": round(max(abs(math.degrees(q[4])) for q in qs), 1),
                            "grasp_touches_at_insertion": hits, "frames": [f0, len(P.frames)],
                            "where": where, "path": [[float(x) for x in o] for o in path]})
        print(f"  {self.k:2d} {title}: J1 {min(j1):.0f}..{max(j1):.0f}, J6 {min(j6):.0f}..{max(j6):.0f} (real)"
              + (f"  grasp touches {hits}" if hits else ""), flush=True)

    def cap_by_stepper(self, g: Grasp) -> None:
        """arm-doser README's other way to fit the cap: the arm holds it still by its lugs, on the thread's start,
        while the doser's own stepper turns the auger into it (7 turns), and follows it the 25 mm it moves."""
        P = self.P
        Od, Rd = self.doser
        a_w = Rd @ np.array([0, 1.0, 0])
        ax_auger = Od + Rd @ (AUGER_AXIS / 1000)
        st_axis = Od + Rd @ (np.array([17.3, 0, 37.4]) / 1000)
        total = CAP_TURNS * 2 * math.pi
        aug0 = P.pose["auger"]
        pin0 = P.pose["pinion"]
        p0, R0 = P.tcp()
        n = P.n(9.0)
        for i in range(1, n + 1):
            s = i / n
            Ra = rot_axis(a_w, -total * s)                     # the auger turns; the cap, held, does not
            P.pose["auger"] = (ax_auger + Ra @ (aug0[0] - ax_auger), Ra @ aug0[1])
            Rp = rot_axis(a_w, total * s * 44 / 20)
            P.pose["pinion"] = (st_axis + Rp @ (pin0[0] - st_axis), Rp @ pin0[1])
            q, err = P.arm.ik(p0 + a_w * CAP_THREAD / 1000 * s, R0, P.q, 200)
            if err > 3e-3:
                raise RuntimeError(f"following the cap: lost ({err:.4f})")
            P.q = q
            P.frame(insert=True)
        P.pose["auger"], P.pose["pinion"] = aug0, pin0          # 7 whole turns (44T, 20T: 15.4 turns of the pinion)
        P.detach()
        P.pose["cap"] = (Od.copy(), Rd.copy())

    def build(self) -> None:
        P, C = self.P, self.C
        Od, Rd = self.doser
        self.frames = {"doser": self.doser}
        t3 = EAR_T
        self.N = 34
        P.ui.update(title="The legs stand in their jig", sub="Loaded by a person at the chosen height; the well puts "
                    "the Base's underside at the bench top", k=0, n=self.N, focus=list(Od + np.array([0, 0.03, 0.0])))
        P.hold(2.0)
        # --- the auger station, where the arm reaches every pose it needs there
        # the collar's ears carry the collar down into the station, then the auger and tapper into the doser: clear
        # of the auger, and of the plate and everything on it
        ear = auto_grasp(C, ["tap-collar"], -t3, [E_U],
                         ["auger", "mounting-plate-arm", "c-clip-1", "c-clip-2", "stepper", "stepper-pinion-20t",
                          "motor-clip", "base", "hinge-cap-left", "hinge-cap-right"], move=(0, 0, -1), dist=45.0,
                         prefer=np.array([-9.0, 1.0, 58.0]), depths=(3.0, 5.0, 8.0), step=2.5, note="collar's ears")
        aug_g = auto_grasp(C, ["auger"], (0, 0, -1), [(1, 0, 0)], [], prefer=np.array([-16.5, -45, 50]), note="auger")

        def auger_make(xy, psi):
            R = rz(psi)
            O = np.array([xy[0], xy[1], 0.0]) - R @ (AUGER_AXIS / 1000)
            O[2] = AUGER_AXIS_Z - AUGER_AXIS[2] / 1000
            return O, R

        aug_V = np.vstack([self.unit_V(["auger", "collar", "solenoid"]), self.unit_V(["auger"]) + [0, -0.095, 0],
                           np.array([[-0.03, 0.10, 0.03]])])
        print("stations:", flush=True)
        self.frames["auger"] = self.place_station(
            "auger station", auger_make, [(ear, (0, 0, 25)), (ear, (0, 0, 0)), (aug_g, (0, -95, 0)), (aug_g, (0, 0, 0)),
                                          (ear, (0, 0, 45))], lambda O, R: aug_V @ R.T + O)

        def auto(unit, where, path, closings=((1, 0, 0), (0, 1, 0)), approach=(0, 0, -1), **kw):
            meshes = UNITS[unit][0]
            present = [n for u in self.present[where] for n in UNITS[u][0]]
            mv = np.asarray(path[-1], float) - np.asarray(path[-2], float)
            dist = float(np.linalg.norm(np.asarray(path[0], float) - np.asarray(path[-1], float)))
            return auto_grasp(C, meshes, approach, closings, present, move=mv / np.linalg.norm(mv), dist=dist,
                              note=unit, **kw)

        def place(units, path, title, sub="", where="doser", **kw):
            """Find a grasp clear of everything all the way in; failing that, one clear until the gripper lets go
            4, 8 or 12 mm short, after which the closed fingertips press the part home."""
            err = None
            for rel in (0.0, 4.0, 8.0, 12.0):
                try:
                    g = auto(units[0], where, path, release=rel, **kw)
                except RuntimeError as e:
                    err = e
                    continue
                if rel:
                    sub = sub or f"Let go {rel:g} mm short, then pressed home with the fingertips"
                self.put(units, g, where, path, title, sub, press="down" if rel else None, release=rel)
                return g
            if kw.get("allow_touch") is None:
                g = auto(units[0], where, path, allow_touch=True, **kw)
                self.put(units, g, where, path, title, sub)
                return g
            raise err

        # --- the stand
        print("the stand:", flush=True)
        g = auto("back-bracket", "doser", [(0, 0, 40), (0, 0, 0)], closings=((1, 0, 0),))
        self.put(["back-bracket"], g, "doser", [(0, 0, 40), (0, 0, 0)], "Back bracket, down over the back leg")
        for j in ("leg 3 left", "leg 3 right"):
            d = np.asarray(PIN_PLACE[j][1], float)
            self.put([f"pin {j}"], pin_grasp(j), "doser", [tuple(-d * 25), (0, 0, 0)],
                     "Push pin, sideways through the bracket into the back leg", speed=1.5,
                     press="side", sub="Let go 4 mm short, then pushed home with the closed fingers")
        g = auto("base", "doser", [(0, 0, 40), (0, 0, 0)])
        self.put(["base"], g, "doser", [(0, 0, 40), (0, 0, 0)], "Base, down onto the back bracket's rails")
        for j in ("back left", "back right"):
            self.put([f"pin {j}"], pin_grasp(j), "doser", [(0, 0, 25), (0, 0, 0)],
                     "Push pin, down through the Base into the rails", speed=1.5,
                     press="down", sub="Let go 4 mm short, then pressed home with the fingertips")
        for u in ("side-bracket-a", "side-bracket-b"):
            g = auto(u, "doser", [(0, 0, 40), (0, 0, 0)])
            self.put([u], g, "doser", [(0, 0, 40), (0, 0, 0)], "Side bracket, down over a side leg onto the Base's ear")
        for j in ("side-a front", "side-a back", "side-b front", "side-b back"):
            self.put([f"pin {j}"], pin_grasp(j), "doser", [(0, 0, 25), (0, 0, 0)],
                     "Push pin, down through the bracket into the Base", speed=2.0, press="down")
        for j in ("leg 1 front", "leg 1 back", "leg 2 front", "leg 2 back"):
            d = np.asarray(PIN_PLACE[j][1], float)
            self.put([f"pin {j}"], pin_grasp(j), "doser", [tuple(-d * 25), (0, 0, 0)],
                     "Push pin, sideways through the bracket into the leg", speed=2.0, press="side")
        # --- the doser
        print("the doser:", flush=True)
        for u in ("servo-r", "servo-l"):
            g = auto(u, "doser", [(0, 0, 30), (0, 0, 0)])
            self.put([u], g, "doser", [(0, 0, 30), (0, 0, 0)], "Servo, pinion on, down into its channels",
                     sub="A person centres each servo and presses its pinion on beforehand")
        g = auto("plate", "doser", [(0, 0, 50), (0, 0, 0)], prefer=np.array([16.0, -27.0, 50.0]))
        self.put(["plate"], g, "doser", [(0, 0, 50), (0, 0, 0)], "Mounting plate, down onto the towers",
                 sub="Its two 28T gears come down onto the servo pinions")
        for u in ("hinge-cap-left", "hinge-cap-right"):
            place([u], [(0, 0, 15), (0, 0, 0)], "Hinge cap, snapped down over the hinge")
        for u in ("c-clip-1", "c-clip-2"):
            place([u], [(0, 0, 20), (0, 0, 0)], "C-clip, snapped down onto the plate")
        self.present["doser"].append("pinion")
        g = auto("stepper", "doser", [(0, 0, 35), (0, 0, 0)])
        self.present["doser"].remove("pinion")
        self.put(["stepper", "pinion"], g, "doser", [(0, 0, 35), (0, 0, 0)],
                 "Stepper, 20T pinion on, down into its cradle")
        place(["motor-clip"], [(0, 0, 15), (0, 0, 0)], "Motor clip, pressed down over the stepper",
              sub="Its tab turned into a fin; clip_press.py simulates the snap")
        # --- the auger station: the tapper first, in a nest shaped to it, then the auger slid in through the collar
        # (put on the auger first, the collar slides along the whole tube, so nothing could hold the tube up but the
        # collar: deck_fixtures.py)
        print("the auger:", flush=True)
        self.put(["collar"], ear, "auger", [(0, 0, 25), (0, 0, 0)], "Tap collar, by its ears, down into the auger station")
        sol_path = [tuple(-E_U * 40 + np.array([0, HOVER, 0])), (0, HOVER, 0), (0, 0, 0)]
        place(["solenoid"], sol_path, "Solenoid, slid in along its plunger, then onto its pegs", where="auger",
              closings=((0, 1, 0), (1, 0, 0)))
        place(["strap"], [(0, 12, 0), (0, 0, 0)], "Strap, pushed on over the solenoid", where="auger")
        self.put(["auger"], aug_g, "auger", [(0, -95, 0), (0, 0, 0)], "Auger, 175 mm long, slid in through the collar",
                 sub="Printed on the A1 mini, 75 mm shorter than #193's; its 44T gear stops at the collar",
                 lift=0.12, above=0.10)          # high over the doser and the tapper, then straight down behind it
        # --- the auger and tapper together, by the collar's ears, into the C-clips
        print("into the doser:", flush=True)
        self.put(["auger", "collar", "solenoid", "strap"], ear, "doser", [(0, 0, 35), (0, 0, 0)],
                 "Auger and tapper together, down into the C-clips",
                 sub="Carried by the collar's ears; the auger's 44T meets the stepper's 20T", src="auger", lift=0.045)
        place(["collar-clip"], [tuple(t3 * 12), (0, 0, 0)], "Collar clip, pushed over the collar's ears",
              approach=-t3, closings=(E_U, (0, 1, 0)))
        # --- the cap, once a person has wired it: the stepper turns the auger into it while the arm holds it
        cap_R = frame_from((1, 0, 0), (0, 0, -1))          # across its two lugs, from above
        cap_c, cap_w = close_on(self.M["cap"], np.array([-15.5, -100.0, 35.5]), cap_R)
        cap_g = Grasp(cap_c, cap_R, cap_w, "cap's lugs")
        self.put(["cap"], cap_g, "doser", [(0, -CAP_THREAD - 30, 0), (0, -CAP_THREAD, 0)],
                 "Auger cap, held by its lugs on the start of the thread",
                 sub="The arm can't hold its tool level to turn it (J6 strokes), so it holds the cap still", keep=True)
        P.ui.update(title="Once a person has wired it, the stepper turns the auger into the cap",
                    sub="7 turns; the arm holds the cap by its lugs and follows it the 25 mm it moves")
        P.hold(0.8)
        self.cap_by_stepper(cap_g)
        P.grip(min(W_MAX, cap_g.w + 10) / 1000, 0.2)
        pe, Re = P.tcp()
        up, _ = P.up_to(pe, Re, 0.03)
        P.line(up, Re, 0.4)
        P.ui.update(title="Built", sub="All but the soldering and wiring, which stay with a person",
                    k=self.N, n=self.N, focus=list(Od + np.array([0.0, 0.02, 0.04])))
        P.joint_to(Q_HOME, 1.5)
        P.hold(3.0)
        self.N = self.k
        for f in P.frames:
            f["ui"]["n"] = self.N


def backfill(frames: list[dict]) -> None:
    """Units lie in their trays from the first frame."""
    first = {}
    for f in frames:
        for u, v in f["pose"].items():
            first.setdefault(u, v)
    for f in frames:
        for u, v in first.items():
            f["pose"].setdefault(u, v)


# ----------------------------------------------------------------------------- the deck's fixtures
FIX = FA / "fixtures.pkl"                    # deck_fixtures.py's height maps
FIX_STL = FA / "fixtures"                   # and their meshes (mm, each in its own frame)
FIX_COL = {"nest": "0.34 0.37 0.42 1", "station": "0.25 0.42 0.62 1", "jig": "0.25 0.42 0.62 1"}


def load_fixtures() -> list[dict] | None:
    if not FIX.exists():
        return None
    with open(FIX, "rb") as fh:
        return pickle.load(fh)


def fixture_poses(fixtures: list[dict]) -> dict:
    return {f"fx:{fx['name']}": (np.asarray(fx["frame"][0], float), np.asarray(fx["frame"][1], float))
            for fx in fixtures}


def deck_setup(first: dict, fixtures: list[dict]) -> list[dict]:
    """Frames before the build: from a bare bench, a person sets the deck up. The stand jig goes into the well, the
    legs into its sockets, the nests and the auger station onto the bench, and each part into its nest."""
    fxp = fixture_poses(fixtures)
    final = {**{k: (v[0].copy(), v[1].copy()) for k, v in first["pose"].items()}, **fxp}
    legs = ["leg-1", "leg-2", "leg-3"]
    jig = [k for k in fxp if k == "fx:stand-jig"]
    beds = [k for k in fxp if k != "fx:stand-jig"]
    beds.sort(key=lambda k: math.atan2(final[k][0][1], final[k][0][0]))
    nest_of = {}
    for fx in fixtures:
        for u in fx["units"]:
            nest_of.setdefault(u, f"fx:{fx['name']}")
    parts = [u for u in final if not u.startswith("fx:") and u not in legs and nest_of.get(u, "") != "fx:auger-station"]
    parts.sort(key=lambda u: beds.index(nest_of[u]) if nest_of.get(u) in beds else 0)
    sched = {}                                    # item: (start s, duration s, drop m)
    t = 1.6
    for k in jig:
        sched[k] = (t, 1.0, 0.45)
    t += 1.2
    for i, u in enumerate(legs):
        sched[u] = (t + 0.25 * i, 0.8, 0.45)
    t += 1.6
    t_beds = t
    for i, k in enumerate(beds):
        sched[k] = (t + 2.2 * i / max(1, len(beds) - 1), 0.5, 0.20)
    t += 2.9
    t_parts = t
    for i, u in enumerate(parts):
        sched[u] = (t + 4.2 * i / max(1, len(parts) - 1), 0.45, 0.16)
    t += 4.9
    t_set = t
    t_end = t + 2.6
    O_doser = final["leg-1"][0]
    trays = np.array([final[k][0] for k in beds])
    tray_c = list(trays.mean(0)) if len(trays) else list(O_doser)
    phases = [
        (0.0, "The deck, bare: a bench with a well for the stand",
         "Everything on it comes from the plan and is set out by a person (deck_fixtures.py)", list(O_doser)),
        (1.6, "The stand jig, into the well",
         "A socket 60 mm deep round each leg's foot; posts shaped to the back bracket's rails and the Base",
         list(O_doser + np.array([0, 0, -0.03]))),
        (2.8, "The legs, into their sockets", "At the chosen height: the well puts the Base's underside at the "
         "bench top", list(O_doser + np.array([0, 0, -0.03]))),
        (t_beds, "Nests for every part, and the auger station",
         "Each pocket is the part's own underside, 0.4 mm under it, with slots wherever the fingers go", tray_c),
        (t_parts, "A person loads the parts", "Each lies the way the arm will take it, held by its nest's walls",
         tray_c),
        (t_set, "The deck is set", "Every part lies in a pocket walled on every side: it can only leave straight up",
         list(O_doser)),
    ]

    def ease(x):
        x = min(1.0, max(0.0, x))
        return x * x * (3 - 2 * x)

    out = []
    for i in range(int(round(t_end * FPS))):
        tt = i / FPS
        pose = {}
        for k, (O, R) in final.items():
            if k in sched:
                t0, dur, drop = sched[k]
                if tt < t0:
                    pose[k] = (O + np.array([0, 0, -3.0]), R)         # not there yet: hidden under the bench
                    continue
                pose[k] = (O + np.array([0, 0, drop * (1 - ease((tt - t0) / dur))]), R)
            else:
                pose[k] = (O + np.array([0, 0, -3.0]), R) if k.startswith("fx:") or k in nest_of else (O, R)
        ph = [p_ for p_ in phases if p_[0] <= tt][-1]
        out.append({"q": first["q"].copy(), "w": first["w"], "pose": pose, "held": [],
                    "ui": {"title": ph[1], "sub": ph[2], "k": 0, "n": first["ui"]["n"], "focus": ph[3], "ff": 1}})
    return out


# ----------------------------------------------------------------------------- models
def arm_model(md: pathlib.Path, mount: list[str]) -> mujoco.MjModel:
    st.scene_xml(md, mount, "dfa")
    xml = (f'<mujoco><include file="piper_cell.xml"/><asset>'
           + "".join(f'<mesh name="mount_{n}" file="mount_{n}.stl"/>' for n in mount) + '</asset><worldbody/></mujoco>')
    (md / "fa_arm.xml").write_text(xml)
    return mujoco.MjModel.from_xml_path(str(md / "fa_arm.xml"))


def quat_str(R: np.ndarray) -> str:
    return " ".join(f"{v:.6f}" for v in st.mat2quat(R))


def statics_for(B: Builder) -> list[str]:
    g = bench_geoms()
    for r in B.trays:
        g.append(f'<geom type="box" pos="{(r[0] + r[1]) / 2:.4f} {(r[2] + r[3]) / 2:.4f} {TRAY_H / 2:.4f}" '
                 f'size="{(r[1] - r[0]) / 2:.4f} {(r[3] - r[2]) / 2:.4f} {TRAY_H / 2:.4f}" rgba="0.30 0.32 0.36 1" '
                 f'contype="0" conaffinity="0"/>')
    Oa, Ra = B.frames["auger"]
    for y0, y1 in ((-72.0, -28.0),):
        cl = Oa + Ra @ (np.array([AUGER_AXIS[0], (y0 + y1) / 2, 0]) / 1000)
        top = AUGER_AXIS_Z - 0.0128
        g.append(f'<geom type="box" pos="{cl[0]:.4f} {cl[1]:.4f} {top / 2:.4f}" size="0.016 {(y1 - y0) / 2000:.4f} {top / 2:.4f}" '
                 f'quat="{quat_str(Ra)}" rgba="0.25 0.42 0.62 1" contype="0" conaffinity="0"/>')
    return g


def static_boxes(xml_geoms: list[str]) -> list[trimesh.Trimesh]:
    """The static geoms (all boxes), as meshes in metres, for the contact check."""
    import re
    out = []
    for s in xml_geoms:
        pos = np.array(re.search(r'pos="([^"]+)"', s).group(1).split(), float)
        size = np.array(re.search(r'size="([^"]+)"', s).group(1).split(), float)
        q = re.search(r'quat="([^"]+)"', s)
        T = np.eye(4)
        if q:
            T[:3, :3] = st.quat2mat(np.array(q.group(1).split(), float))
        T[:3, 3] = pos
        out.append(trimesh.creation.box(extents=2 * size, transform=T))
    return out


# ----------------------------------------------------------------------------- the contact check
def fixture_meshes(fixtures) -> dict[str, trimesh.Trimesh]:
    """Each fixture's mesh (m, its own frame), as printed: 0.5 mm cells."""
    out = {}
    for fx in fixtures or []:
        m = trimesh.load(FIX_STL / f"{fx['name']}.stl", force="mesh")
        m.apply_scale(0.001)
        out[f"fx:{fx['name']}"] = m
    return out


def check(md: pathlib.Path, mount: list[str], frames: list[dict], steps: list[dict], statics: list[str],
          kinds: list[str], every: int = 2, fixtures=None) -> dict:
    """Every `every`-th frame: the arm (links, fingers, camera mount) against everything but the part in hand
    (python-fcl, meshes as drawn). Not counted: the arm's base on the bench it stands on, and the fingertips in a
    tray, which has slots for them."""
    m = arm_model(md, mount)
    d = mujoco.MjData(m)
    arm = trimesh.collision.CollisionManager()
    arm_geoms = []
    for g in range(m.ngeom):
        b = m.body(m.geom_bodyid[g]).name
        if m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH or m.geom_group[g] == 3 or b == "world":
            continue
        mid = m.geom_dataid[g]
        v = m.mesh_vert[m.mesh_vertadr[mid]:m.mesh_vertadr[mid] + m.mesh_vertnum[mid]]
        f = m.mesh_face[m.mesh_faceadr[mid]:m.mesh_faceadr[mid] + m.mesh_facenum[mid]]
        name = m.geom(g).name or f"{b}#{g}"
        arm.add_object(name, trimesh.Trimesh(v.copy(), f.copy(), process=False))
        arm_geoms.append((name, g, b))
    world = trimesh.collision.CollisionManager()
    for i, bx in enumerate(static_boxes(statics)):
        world.add_object(f"{kinds[i]}{i}", bx)
    for k, fm in fixture_meshes(fixtures).items():
        world.add_object(k, fm)
    meshes = load_meshes()
    for u, (names, _, _) in UNITS.items():
        mm = light(trimesh.util.concatenate([meshes[n] for n in names]), 8000)
        mm.apply_scale(0.001)
        world.add_object(u, mm)
    j7, j8 = m.joint("joint7").id, m.joint("joint8").id
    step_of = {}
    for s in steps:
        for i in range(*s["frames"]):
            step_of[i] = s
    found: dict[str, dict] = {}
    t0 = time.time()
    for i in range(0, len(frames), every):
        fr = frames[i]
        d.qpos[:6] = fr["q"]
        d.qpos[m.jnt_qposadr[j7]], d.qpos[m.jnt_qposadr[j8]] = fr["w"] / 2, -fr["w"] / 2
        mujoco.mj_kinematics(m, d)
        for name, g, _ in arm_geoms:
            T = np.eye(4)
            T[:3, :3], T[:3, 3] = d.geom_xmat[g].reshape(3, 3), d.geom_xpos[g]
            arm.set_transform(name, T)
        for u, (O, R) in fr["pose"].items():
            T = np.eye(4)
            T[:3, :3], T[:3, 3] = R, O
            world.set_transform(u, T)
        s = step_of.get(i)
        mine = set(s["units"]) if s else set()
        hit, pairs = arm.in_collision_other(world, return_names=True)
        for a, b in pairs if hit else ():
            finger = a.split("#")[0] in ("link7", "link8")
            if finger and (b in mine or b in fr["held"] or b.startswith("tray")):
                continue
            if a.startswith("base_link") and b.startswith("bench"):
                continue
            key = f"{a} / {b}"
            e = found.setdefault(key, {"frames": 0, "first_frame": i, "steps": set()})
            e["frames"] += every
            e["steps"].add(s["step"] if s else 0)
    out = {k: {"frames": v["frames"], "first_frame": v["first_frame"], "steps": sorted(v["steps"])} for k, v in found.items()}
    print(f"  arm contact check: {len(frames) // every} frames in {time.time() - t0:.0f} s, {len(out)} pairs", flush=True)
    return out


def check_held(frames: list[dict], steps: list[dict], statics: list[str], no_check: set[int], kinds: list[str],
               every: int = 2, fixtures=None) -> dict:
    """The part in hand against every part not in hand, and the bench, well, jig and station, away from its
    insertion line (and not against the tray it lies in). Against deck_fixtures.py's fixtures, which clear the parts
    by 0.4 mm, a touch found with the part cut to 8,000 faces is checked again with its full mesh."""
    world = trimesh.collision.CollisionManager()
    boxes = static_boxes(statics)
    for i, bx in enumerate(boxes):
        if kinds[i] != "tray":
            world.add_object(f"{kinds[i]}{i}", bx)
    fx_world = trimesh.collision.CollisionManager()
    for k, fm in fixture_meshes(fixtures).items():
        world.add_object(k, fm)
        fx_world.add_object(k, fm)
    meshes = load_meshes()
    full_m = {}
    unit_m = {}
    for u, (names, _, _) in UNITS.items():
        mm = light(trimesh.util.concatenate([meshes[n] for n in names]), 8000)
        mm.apply_scale(0.001)
        unit_m[u] = mm
        world.add_object(u, mm)
    found = {}
    for i in range(0, len(frames), every):
        fr = frames[i]
        if not fr["held"] or i in no_check:
            continue
        for u, (O, R) in fr["pose"].items():
            T = np.eye(4)
            T[:3, :3], T[:3, 3] = R, O
            world.set_transform(u, T)
        hm = trimesh.collision.CollisionManager()
        for u in fr["held"]:
            O, R = fr["pose"][u]
            T = np.eye(4)
            T[:3, :3], T[:3, 3] = R, O
            hm.add_object(u, unit_m[u], transform=T)
        hit, pairs = hm.in_collision_other(world, return_names=True)
        for a, b in pairs if hit else ():
            if b in fr["held"]:
                continue
            if b.startswith("fx:"):
                if a not in full_m:
                    fm = trimesh.util.concatenate([meshes[n] for n in UNITS[a][0]]).copy()
                    fm.apply_scale(0.001)
                    full_m[a] = fm
                O, R = fr["pose"][a]
                T = np.eye(4)
                T[:3, :3], T[:3, 3] = R, O
                h2, names = fx_world.in_collision_single(full_m[a], transform=T, return_names=True)
                if not h2 or b not in names:
                    continue
            key = f"{a} / {b}"
            e = found.setdefault(key, {"frames": 0, "first_frame": i})
            e["frames"] += every
    return found


# ----------------------------------------------------------------------------- rendering
def _focus_track(frames: list[dict]) -> np.ndarray:
    f = np.array([fr["ui"]["focus"] for fr in frames], float)
    out = f.copy()
    a = 0.06
    for i in range(1, len(f)):
        out[i] = out[i - 1] + a * (f[i] - out[i - 1])
    return out


def _render_range(args) -> str:
    xml_path, plan_path, a, b, seg = args
    m = mujoco.MjModel.from_xml_path(xml_path)
    d = mujoco.MjData(m)
    with open(plan_path, "rb") as fh:
        frames = pickle.load(fh)
    focus = _focus_track(frames)
    r = mujoco.Renderer(m, H, W)
    ins = mujoco.Renderer(m, 288, 512)
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = (0.10, 0.02, 0.03)
    cam.distance, cam.azimuth, cam.elevation = 1.12, 150.0, -34.0
    det = mujoco.MjvCamera()
    det.type = mujoco.mjtCamera.mjCAMERA_FREE
    det.distance, det.azimuth, det.elevation = 0.36, 128.0, -28.0
    j7, j8 = m.joint("joint7").id, m.joint("joint8").id
    mocap = {}
    for u in UNITS:
        bid = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, f"u_{u.replace(' ', '_')}")
        if bid >= 0:
            mocap[u] = m.body_mocapid[bid]
    for bi in range(m.nbody):
        if m.body(bi).name.startswith("fx_"):
            mocap["fx:" + m.body(bi).name[3:]] = m.body_mocapid[bi]
    fb = ImageFont.truetype(st.FONT_B, 26)
    fs = ImageFont.truetype(st.FONT, 19)
    fx = ImageFont.truetype(st.FONT, 15)
    ff = subprocess.Popen([_ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "21",
                          "-pix_fmt", "yuv420p", seg], stdin=subprocess.PIPE)
    for i in range(a, b):
        fr = frames[i]
        d.qpos[:6] = fr["q"]
        d.qpos[m.jnt_qposadr[j7]], d.qpos[m.jnt_qposadr[j8]] = fr["w"] / 2, -fr["w"] / 2
        for u, (O, R) in fr["pose"].items():
            if u in mocap:
                d.mocap_pos[mocap[u]] = O
                d.mocap_quat[mocap[u]] = st.mat2quat(R)
        mujoco.mj_kinematics(m, d)
        r.update_scene(d, camera=cam)
        img = Image.fromarray(r.render())
        det.lookat[:] = focus[i]
        ins.update_scene(d, camera=det)
        inset = Image.fromarray(ins.render())
        img.paste(Image.new("RGB", (516, 292), (40, 40, 44)), (W - 526, 8))
        img.paste(inset, (W - 524, 10))
        dr = ImageDraw.Draw(img)
        ui = fr["ui"]
        head = (f"{ui['k']}/{ui['n']}  " if 0 < ui["k"] <= ui["n"] else "") + ui["title"]
        box_w = max(dr.textlength(head, font=fb), dr.textlength(ui["sub"], font=fs) if ui["sub"] else 0) + 28
        dr.rectangle([8, 8, 8 + box_w, 74 if ui["sub"] else 48], fill=(255, 255, 255))
        dr.text((20, 14), head, fill=(20, 20, 24), font=fb)
        if ui["sub"]:
            dr.text((20, 46), ui["sub"], fill=(70, 70, 78), font=fs)
        if ui.get("ff", 1) > 1.01:
            t = f"x{ui['ff']:g}"
            dr.rectangle([W - 96, H - 96, W - 12, H - 50], fill=(30, 30, 34))
            dr.text((W - 84, H - 92), t, fill=(255, 210, 60), font=fb)
        foot = ("Planned in MuJoCo, kinematic: Menagerie PiPER with PR #10's camera mount, J5 within 69 deg, "
                "J6 within -55..180 deg. Parts: #193's, changed for the arm (arm-doser/). Fixtures: deck_fixtures.py.")
        dr.rectangle([8, H - 32, 16 + dr.textlength(foot, font=fx), H - 8], fill=(255, 255, 255))
        dr.text((12, H - 29), foot, fill=(60, 60, 66), font=fx)
        ff.stdin.write(np.asarray(img, np.uint8).tobytes())
    ff.stdin.close()
    ff.wait()
    return seg


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def render_video(xml_path: pathlib.Path, plan_path: pathlib.Path, n: int, out: pathlib.Path, workers: int) -> None:
    segs = []
    chunk = int(math.ceil(n / (workers * 3)))
    jobs = []
    for k, a in enumerate(range(0, n, chunk)):
        seg = out.parent / f"seg{k:03d}.mp4"
        jobs.append((str(xml_path), str(plan_path), a, min(n, a + chunk), str(seg)))
        segs.append(seg)
    t0 = time.time()
    with mp.get_context("spawn").Pool(workers) as pool:
        for i, s in enumerate(pool.imap(_render_range, jobs)):
            print(f"  segment {i + 1}/{len(jobs)} ({time.time() - t0:.0f} s)", flush=True)
    lst = out.parent / "segs.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy",
                    "-movflags", "+faststart", str(out)], check=True)
    for s in segs:
        s.unlink()


def stills(xml_path: pathlib.Path, plan_path: pathlib.Path, idx: list[int], out_dir: pathlib.Path) -> list[pathlib.Path]:
    paths = []
    for i in idx:
        seg = out_dir / f"_still{i}.mp4"
        _render_range((str(xml_path), str(plan_path), i, i + 1, str(seg)))
        png = out_dir / f"still_{i:05d}.png"
        subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", str(seg), "-frames:v", "1", str(png)], check=True)
        seg.unlink()
        paths.append(png)
    return paths


def storyboard(xml_path: pathlib.Path, video_path: pathlib.Path, idx: list[int], out: pathlib.Path) -> None:
    """Stills of those video frames, three to a row at a third of their size."""
    ims = [Image.open(p).resize((W // 2, H // 2), Image.LANCZOS) for p in stills(xml_path, video_path, idx, FA)]
    sheet = Image.new("RGB", (3 * W // 2, H // 2 * ((len(ims) + 2) // 3)), (255, 255, 255))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % 3) * W // 2, (i // 3) * H // 2))
    sheet.save(out)


# ----------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video", type=pathlib.Path)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--stills", default="")
    ap.add_argument("--storyboard", default="", help="video frames for full-assembly/storyboard.png, comma-separated")
    ap.add_argument("--no-check", action="store_true")
    ap.add_argument("--replan", action="store_true")
    ap.add_argument("--no-fixtures", action="store_true", help="draw and check the deck without deck_fixtures.py's")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    md = st.fetch_assets()
    mount = json.loads((md / "assets" / "mount_parts.json").read_text())
    plan_path = FA / "plan.pkl"
    meta_path = FA / "plan_meta.pkl"
    if a.replan or not plan_path.exists():
        m = arm_model(md, mount)
        G = gripper_meshes(m)
        B = Builder(m, G)
        t0 = time.time()
        B.build()
        frames = B.P.frames
        backfill(frames)
        print(f"planned {len(frames)} frames ({len(frames) / FPS:.0f} s of video) in {time.time() - t0:.0f} s", flush=True)
        statics = statics_for(B)
        kinds = ["bench"] * 4 + ["well"] * 5 + ["jig"] * 5 + ["tray"] * len(B.trays)
        kinds += ["station"] * (len(statics) - len(kinds))
        with open(plan_path, "wb") as fh:
            pickle.dump(frames, fh)
        with open(meta_path, "wb") as fh:
            pickle.dump({"report": B.report, "statics": statics, "kinds": kinds, "trays": B.trays,
                         "no_check": B.P.no_check,
                         "stations": [(s[0], s[2].tolist(), s[3].tolist()) for s in B.stations]}, fh)
    with open(plan_path, "rb") as fh:
        frames = pickle.load(fh)
    with open(meta_path, "rb") as fh:
        meta = pickle.load(fh)
    fixtures = None if a.no_fixtures else load_fixtures()
    if fixtures:                     # deck_fixtures.py's nests, station and jig replace the slabs and drawn jig
        statics = bench_geoms(jig=False)
        kinds = ["bench"] * 4 + ["well"] * 5
        fxp = fixture_poses(fixtures)
        for f in frames:
            f["pose"].update(fxp)
    else:
        statics, kinds = meta["statics"], meta["kinds"]
    xml = scene_xml(md, mount, statics, UNITS, fixtures)
    xml_path = md / "full_assembly.xml"
    xml_path.write_text(xml)
    summary = {"frames": len(frames), "seconds": round(len(frames) / FPS, 1), "steps": meta["report"],
               "stations": meta["stations"], "fixtures": [fx["name"] for fx in fixtures or []]}
    if not a.no_check:
        summary["arm_contacts"] = check(md, mount, frames, meta["report"], statics, kinds, fixtures=fixtures)
        summary["part_in_hand_contacts"] = check_held(frames, meta["report"], statics, meta["no_check"], kinds,
                                                      fixtures=fixtures)
    intro = deck_setup(frames[0], fixtures) if fixtures else []
    summary["deck_setup_frames"] = len(intro)
    video_path = FA / "video.pkl"
    with open(video_path, "wb") as fh:
        pickle.dump(intro + frames, fh)
    q = np.array([f["q"] for f in frames])
    summary["joint_ranges_real_deg"] = {f"J{i + 1}": [round(float(np.degrees(q[:, i]).min() + (64.3 if i == 5 else 0)), 1),
                                                      round(float(np.degrees(q[:, i]).max() + (64.3 if i == 5 else 0)), 1)]
                                        for i in range(6)}
    (OUT / "plan.json").write_text(json.dumps(summary, indent=1, default=lambda o: sorted(o) if isinstance(o, set) else str(o)))
    print(json.dumps(summary["joint_ranges_real_deg"]))
    if a.stills:                     # frame numbers of the video: the deck's setup, then the build
        idx = [int(s) for s in a.stills.split(",")]
        for p in stills(xml_path, video_path, idx, FA):
            print("still:", p)
    if a.storyboard:
        storyboard(xml_path, video_path, [int(s) for s in a.storyboard.split(",")], OUT / "storyboard.png")
        print("storyboard:", OUT / "storyboard.png")
    if a.video:
        render_video(xml_path, video_path, len(intro) + len(frames), a.video, a.workers)
        print("video:", a.video)


if __name__ == "__main__":
    main()
