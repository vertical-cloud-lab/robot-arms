#!/usr/bin/env python3
"""Animated concept of a prototyping cell around the PiPER, building powder dosers (#94).

A MuJoCo physics simulation, not a plan of the real bench. Every part the arm handles (the
printed mounting plate, the NEMA-11, a printed saddle, the bit ratchet) is a free body with
mass, friction and contacts, so a part that nothing holds up falls or tips. The arm itself
follows its planned joint trajectory exactly (it is position-controlled and far stronger than
these parts), and a grasp is a weld that switches on only once both fingers touch the part.

The arm is MuJoCo Menagerie's AgileX PiPER (MIT) with J6 limited to the -55..+180 deg the real
arm turns (its camera cable stops it at -55), carrying the wrist camera mount from PR #10: the
bracket, the pod with the HQ Camera and Camera Module 3 Wide, and the carrier with the Pi 5.
The mounting plate and augers are powder-doser's meshes. Everything else is a placeholder.

    pip install mujoco pillow numpy cadquery     # cadquery only tessellates the camera mount, once
    sudo apt-get install -y libegl1 libegl-mesa0 gifsicle fonts-dejavu-core   # headless Linux
    MUJOCO_GL=egl python animate_station.py --out station_concept.gif --tip-check tipping_check.gif
    MUJOCO_GL=egl python animate_station.py --preview 0,200,400              # a few PNG stills
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import urllib.request

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

MENAGERIE_SHA = "79a68d43c43bf2a2b281495be4c0fe7759506db2"
DOSER_SHA = "4093ceda392b2cdfbc1027f39af57b07fbee4aa6"  # powder-doser, claude/new-doser-getting-started
DOSER_FILES = {
    "mounting-plate-one-piece.stl": "docs/new-dosers/print-files/mounting-plate-one-piece.stl",
    "archimedes-auger.stl": "cad/auger/archimedes-auger.stl",
    "11HS18-0674S.STEP": "hardware/vendor-files/stepperonline-11hs18-0674s/cad/11HS18-0674S.STEP",
}
HERE = pathlib.Path(__file__).resolve().parent
DFA_PLATE_STL = HERE / "dfa" / "mounting-plate-dfa.stl"    # built by doser_dfa.py
DFA_CLIP_STL = HERE / "dfa" / "motor-clip.stl"
# robot-arms PR #10 (claude/issue-239-20260926-2347): the wrist camera mount, in the frame of
# AgileX's gripper STEP (mm). Its solids, in file order, as named by that PR's mount_meshes.py.
MOUNT_SHA = "c0c0a16c101b32324f9949216fbd9ad1ee7fa289"
MOUNT_STEP = "piper-camera-mount/exports/assembly.step"
MOUNT_PARTS = ["bracket", "pod", "carrier", "spacer1", "spacer2", "spacer3", "spacer4", "hq_pcb",
               "hq_mount", "hq_screw1", "hq_screw2", "hq_lens", "small1", "small2", "cm3w_a",
               "cm3w_b", "pi5"]
MOUNT_RGBA = {"bracket": "0.10 0.10 0.11 1", "pod": "0.10 0.10 0.11 1", "carrier": "0.10 0.10 0.11 1",
              "spacer": "0.10 0.10 0.11 1", "hq_pcb": "0.08 0.35 0.18 1", "hq_mount": "0.12 0.12 0.13 1",
              "hq_screw": "0.75 0.75 0.78 1", "hq_lens": "0.05 0.05 0.05 1", "small": "0.75 0.75 0.78 1",
              "cm3w_a": "0.08 0.35 0.18 1", "cm3w_b": "0.1 0.1 0.1 1", "pi5": "0.1 0.42 0.22 1"}
MOUNT_COLLIDE = ("bracket", "pod", "carrier", "pi5", "hq_lens")
AX_X, AX_Z, FLANGE_Y = -7.91, 1.92, 64.98   # PR #10's piper_mount.Params: J6 axis and flange face
J6_RANGE = (math.radians(-55), math.radians(180))   # measured by hand, Teleoperation README
CACHE = pathlib.Path(os.environ.get("STATION_CACHE", "/tmp/station-concept-cache"))
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ----------------------------------------------------------------------------- assets


def _get(url: str, dest: pathlib.Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "station-concept"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def write_stl(path: pathlib.Path, V: np.ndarray, F: np.ndarray) -> None:
    tri = V[F].astype(np.float32)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12
    rec = np.zeros(len(F), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = n, tri
    with open(path, "wb") as f:
        f.write(b"\0" * 80)
        f.write(np.uint32(len(F)).tobytes())
        f.write(rec.tobytes())


def mount_meshes(assets: pathlib.Path) -> list[str]:
    """Tessellate PR #10's assembly.step into STLs in Menagerie's link6 frame (metres).

    PR #10's mount_meshes.py maps the gripper-STEP frame to the flange frame of the PR #77
    twin, whose gripper housing is AgileX's link6 mesh in its own frame. Menagerie places that
    same mesh in link6 turned +90 deg about z, so (x, y, z)_step -> (x - AX_X, z - AX_Z,
    FLANGE_Y - y) / 1000. The camera tab is on the housing's +y side (sign +1 in PR #10)."""
    done = assets / "mount_parts.json"
    if done.exists():
        return json.loads(done.read_text())
    step = CACHE / "assembly.step"
    _get(f"https://raw.githubusercontent.com/vertical-cloud-lab/robot-arms/{MOUNT_SHA}/{MOUNT_STEP}", step)
    import cadquery as cq   # noqa: PLC0415  (only needed once; the STLs are cached)
    solids = cq.importers.importStep(str(step)).solids().vals()
    names = []
    for name, s in zip(MOUNT_PARTS, solids):
        verts, tris = s.tessellate(0.15, 0.3)
        V = np.array([(p.x, p.y, p.z) for p in verts])
        P = np.c_[V[:, 0] - AX_X, V[:, 2] - AX_Z, FLANGE_Y - V[:, 1]] / 1000.0
        write_stl(assets / f"mount_{name}.stl", P, np.array(tris))
        names.append(name)
    done.write_text(json.dumps(names))
    return names


def fetch_assets() -> pathlib.Path:
    """Download the pinned PiPER model, doser meshes and camera mount; return the model dir."""
    model_dir = CACHE / "agilex_piper"
    api = (f"https://api.github.com/repos/google-deepmind/mujoco_menagerie/git/trees/"
           f"{MENAGERIE_SHA}?recursive=1")
    listing = CACHE / "menagerie_tree.json"
    _get(api, listing)
    tree = json.loads(listing.read_text())["tree"]
    for item in tree:
        p = item["path"]
        if item["type"] != "blob" or not p.startswith("agilex_piper/") or p.endswith(".png"):
            continue
        _get(f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/"
             f"{MENAGERIE_SHA}/{p}", CACHE / p)
    for name, path in DOSER_FILES.items():
        _get(f"https://raw.githubusercontent.com/vertical-cloud-lab/powder-doser/"
             f"{DOSER_SHA}/{path}", model_dir / "assets" / name)
    mount_meshes(model_dir / "assets")
    motor_meshes(model_dir / "assets")
    for f in (DFA_PLATE_STL, DFA_CLIP_STL):
        if f.exists():
            shutil.copyfile(f, model_dir / "assets" / f.name)
    return model_dir


MOTOR_MESHES = {"motor_front": ("0.70 0.71 0.74 1", (-25.0, 5.0)), "motor_mid": ("0.13 0.13 0.14 1", (5.0, 38.5)),
                "motor_back": ("0.70 0.71 0.74 1", (38.5, 50.0))}


def motor_meshes(assets: pathlib.Path) -> None:
    """Tessellate the 11HS18-0674S's STEP into the motor's body frame (metres): body centre at the
    origin, axis along +y, boss and shaft out of -y, lead out of -x. The STEP's (x, y, z) -> (y, z -
    L/2, x). Cut at the end caps for colour. Also PR #170's 20T pinion, module 1, 8 mm wide, flush
    with the shaft's end."""
    done = assets / "motor_parts.json"
    if done.exists():
        return
    import cadquery as cq   # noqa: PLC0415  (only needed once; the STLs are cached)
    sols = cq.importers.importStep(str(assets / "11HS18-0674S.STEP")).solids().vals()
    s = max(sols, key=lambda v: v.Volume())          # without the four 20 mm wire stubs
    L = MOTOR_L * 1000

    def save(shape, name):
        verts, tris = shape.tessellate(0.03, 0.25)
        V = np.array([(p.x, p.y, p.z) for p in verts])
        write_stl(assets / f"{name}.stl", V / 1000.0, np.array(tris))

    for name, (_, (z0, z1)) in MOTOR_MESHES.items():
        part = s.intersect(cq.Solid.makeBox(40, 40, z1 - z0, cq.Vector(-20, -20, z0)))
        save(part.transformGeometry(cq.Matrix([[0, 1, 0, 0], [0, 0, 1, -L / 2], [1, 0, 0, 0]])), name)
    rt, rr = 1.0 * (20 / 2 + 1), 1.0 * (20 / 2 - 1.25)
    pts = []
    for k in range(20):
        for da, r in ((-0.30, rr), (-0.16, rt), (0.16, rt), (0.30, rr)):
            th = 2 * math.pi * (k + da) / 20
            pts.append((r * math.cos(th), r * math.sin(th)))
    y0 = -L / 2 - SHAFT_L * 1000
    g = cq.Workplane("XZ").polyline(pts).close().extrude(-PINION_W * 1000).translate((0, y0, 0))
    g = g.cut(cq.Workplane("XZ").circle(2.5).extrude(-PINION_W * 1000).translate((0, y0, 0)))
    save(g.val(), "pinion")
    done.write_text(json.dumps(list(MOTOR_MESHES) + ["pinion"]))


# ----------------------------------------------------------------------------- math


def rotz(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def rot(axis: np.ndarray, a: float) -> np.ndarray:
    k = np.asarray(axis, float) / np.linalg.norm(axis)
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def topdown(yaw: float) -> np.ndarray:
    """Fingertip frame pointing straight down; fingers open along (cos yaw, sin yaw, 0)."""
    y = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    z = np.array([0.0, 0.0, -1.0])
    return np.column_stack([np.cross(y, z), y, z])


def mat2quat(R: np.ndarray) -> np.ndarray:
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.ascontiguousarray(R).reshape(9))
    return q


def quat2mat(q: np.ndarray) -> np.ndarray:
    R = np.zeros(9)
    mujoco.mju_quat2Mat(R, np.asarray(q, float))
    return R.reshape(3, 3)


def smooth(s: float) -> float:
    return s * s * s * (10 - 15 * s + 6 * s * s)


def slerp_R(R0: np.ndarray, R1: np.ndarray, s: float) -> np.ndarray:
    q0, q1 = mat2quat(R0), mat2quat(R1)
    if np.dot(q0, q1) < 0:
        q1 = -q1
    d = float(np.clip(np.dot(q0, q1), -1, 1))
    th = math.acos(d)
    q = q0 if th < 1e-6 else (math.sin((1 - s) * th) * q0 + math.sin(s * th) * q1) / math.sin(th)
    return quat2mat(q / np.linalg.norm(q))


def fmt(v) -> str:
    return " ".join(f"{x:.5f}" for x in np.ravel(v))


def plate_inertial(design: str) -> str:
    """The plate as it prints, supports off: its mass, centre of mass and inertia, summed over the beads of
    its Bambu Studio slice by bambu_slice.py (sliced/slicing.json), in the STL's frame, which is the
    plate body's. Not the solid part: the changed plate is 68 g, not 124 g, and its centre of mass is
    1.4 mm off the solid one's."""
    job = "mounting-plate-dfa" if design == "dfa" else "mounting-plate-original"
    p = json.loads((HERE / "sliced" / "slicing.json").read_text())["parts"][job]["as printed, supports off"]
    return (f'<inertial pos="{fmt(np.array(p["com_mm"]) / 1000)}" mass="{p["mass_g"] / 1000:.5f}" '
            f'fullinertia="{" ".join(f"{v:.4g}" for v in p["inertia_kg_m2"])}"/>')


# ----------------------------------------------------------------------------- layout
# World frame: the arm's base axis at the origin, bench top at z = 0, metres.

NEST = np.array([0.33, 0.0])     # printed nest; the plate lies in it with its own axes = world axes
NEST_H = 0.004
TRAY = np.array([0.18, -0.30])   # printed-plate tray (print output)
TRAY_H = 0.008
TRAY_YAW = -math.pi / 2          # plates lie in the tray turned so J6 hardly turns to place them
MOTOR_BIN = np.array([-0.07, -0.33])
BIN_H = 0.012
BIN_YAW = -math.pi / 2           # likewise the motors, shafts toward -x
JIGS = np.array([0.31, -0.145])  # rack of printed saddles
JIG_H = 0.004
RATCHET_HOLSTER = np.array([0.215, 0.135])
HOL_H = 0.020
PRESENTER = np.array([0.235, -0.12])
PRES_Z = 0.022                   # screw axis height in the comb
HOLSTER = np.array([-0.27, -0.20])   # the other hand tools (scenery)
HOLSTER_H = 0.035
Z_SAFE = 0.105   # top-down fingertip height for moves; the model can't point down above ~0.11 m
Z_LOW = 0.075    # for moves near the edge of the top-down ring
AUGERS = np.array([-0.12, 0.57])
BOX_R, BOX_TH = 0.37, np.radians([52, 64, 76, 88, 100, 112])
BOX_NAMES = ["M3 nylon\nlocknuts", "M2.5 x 8\nSHCS", "M3 x 20\nBHCS", "M3 x 14\nSHCS",
             "M5 x 40\nBHCS", "JST-XH 3\npin pairs"]

# The plate, in its STL frame (mm -> m). The 6 mm motor wall spans x -50..-14, y 26.23..32.23 and
# stands to z 53.3, with a 22 mm bore at (x -32, z 35.25) and four 3.4 mm holes on a 23 mm
# square round it. The slab is 6 mm thick. The NEMA-11 goes on the wall's +y face with 4 x
# M2.5 x 8 socket heads driven from the -y (pinion) side, as in powder-doser's assembly notes and
# its #193 assembly, which also puts the auger's axis 32 mm from the motor's, at the same height.
WALL = dict(x0=-0.050, x1=-0.014, y0=0.026233, y1=0.032233, z1=0.05335)
BORE = np.array([-0.0320, 0.03525])           # (x, z)
WALL_GRASP = np.array([-0.032, 0.0292, 0.042])
# The stepper in powder-doser's BOM, from its STEP: StepperOnline 11HS18-0674S, 28.2 mm square and
# 44.5 mm long, 180 g, with a 22 mm boss 1.5 mm proud, a 5 mm D-shaft 20 mm long and its lead
# leaving the side of the rear cap. In the #193 assembly the lead points away from the auger (-x).
MOTOR_W, MOTOR_L, MOTOR_MASS = 0.0282, 0.0445, 0.18
BOSS_R, BOSS_L, SHAFT_L = 0.011, 0.0015, 0.020
PINION_R, PINION_W = 0.011, 0.008             # 20T, module 1.0 (PR #170's), at the shaft's end
MOTOR_IN_PLATE = np.array([BORE[0], WALL["y1"] + MOTOR_L / 2, BORE[1]])   # body centre, axis +y
HOLES = [np.array([-0.02051, 0.04675]), np.array([-0.0435, 0.04675]),
         np.array([-0.02051, 0.02375]), np.array([-0.0435, 0.02375])]     # (x, z), CAD
SCREW_L, SCREW_HEAD = 0.008, 0.0025
STROKE = math.radians(40)        # ratchet swing per stroke, inside J6's and J5's range
PITCH = 0.00045                  # M2.5
ENGAGE = 0.002                   # an M2.5 x 8 through a 6 mm wall leaves 2 mm in the motor
STROKES = int(math.ceil(ENGAGE / PITCH * 2 * math.pi / STROKE))
# Collision boxes for the plate (mm: x0 x1 y0 y1 top), merged from a 3 mm height map of the STL.
# The wall is separate, so that its bore stays open.
PLATE_BOXES = [
    (-54.1, -42.1, -76.6, -61.6, 45), (41.9, 53.9, -76.6, -61.6, 45),
    (-54.1, -42.1, -61.6, -43.6, 51), (41.9, 53.9, -61.6, -43.6, 51),
    (-54.1, -42.1, -43.6, -37.6, 30), (41.9, 53.9, -43.6, -37.6, 30),
    (-54.1, -42.1, -37.6, -34.6, 12), (41.9, 53.9, -37.6, -34.6, 12),
    (-30.1, -15.1, -64.6, -46.6, 39), (14.9, 29.9, -64.6, -46.6, 39),
    (-30.1, -15.1, -46.6, -40.6, 27), (14.9, 29.9, -46.6, -40.6, 27),
    (-30.1, -15.1, -40.6, -34.6, 15), (14.9, 29.9, -40.6, -34.6, 15),
    (-54.1, -15.1, -34.6, -16.6, 6), (14.9, 53.9, -34.6, -16.6, 6),
    (-48.1, -21.1, -16.6, -7.6, 6), (20.9, 47.9, -16.6, -7.6, 6),
    (-39.1, -21.1, -7.6, -1.6, 6), (20.9, 38.9, -7.6, -1.6, 6),
    (-15.1, 20.9, -19.6, 73.4, 6), (-33.1, -15.1, -1.6, 73.4, 6), (20.9, 32.9, -1.6, 73.4, 6),
    (-54.1, -33.1, 19.4, 37.4, 6),
]
# Printed saddle: holds the NEMA-11 at the bore's height until its screws are in. It stands on
# the slab beside the wall and, past the slab's edge (x < -33), on the nest itself. Frame:
# plate coordinates shifted by SADDLE_IN_PLATE.
SADDLE_IN_PLATE = np.array([-0.0325, 0.0505, 0.0])
# --design current re-creates the earlier run (7ff5521) with its 28 x 28 x 32 mm placeholder motor and
# motor bin: with the real 44.5 mm motor, the arm's path changes enough that J6 meets its -55 degree stop
# on the fourth screw. The arm times don't depend on the motor.
PH_L = 0.032
MOTOR_IN_PLATE_PH = np.array([BORE[0], WALL["y1"] + PH_L / 2, BORE[1]])
SADDLE_TOP = BORE[1] - 0.014                   # the placeholder motor's underside
SADDLE_OUT = 0.036                             # how far it slides out, to clear the motor's back end
SADDLE_BOXES = [  # (x0, x1, y0, y1, z0, z1), saddle frame
    (-0.0165, -0.0012, -0.0115, 0.0115, 0.0002, SADDLE_TOP),
    (-0.0012, 0.0165, -0.0115, 0.0115, 0.0062, SADDLE_TOP),
]
# Bit ratchet: head centre at its origin, 2 mm hex bit along +y, handle up +z, and a printed
# keyed sleeve on the handle for the fingers.
BIT_TIP = 0.025
GRIP_Z = 0.050
# The other printed fixtures, as boxes (x0, x1, y0, y1, z0, z1) in metres, each in its own frame:
# its spot on the bench with z = 0 at the bench top, and for the sleeve the ratchet's frame. The
# simulation collides with these boxes, and printed_tooling.py builds the printable parts from them.
NEST_POSTS = ((0.025, 0.0764), (0.005, 0.0764), (0.0, -0.0225), (0.057, -0.026), (-0.057, -0.026))
NEST_BOXES = [(-0.060, 0.060, -0.080, 0.080, 0.0, NEST_H)] + [
    (px - hx, px + hx, py - hy, py + hy, NEST_H, NEST_H + 0.012)
    for px, py in NEST_POSTS for hx, hy in [(0.002, 0.006) if abs(px) > 0.05 else (0.006, 0.002)]]
RACK_SLOTS = [np.array([0.008, -0.033 + 0.033 * k, JIG_H]) for k in range(3)]   # saddle origins
RACK_BOXES = [(-0.032, 0.032, -0.055, 0.055, 0.0, JIG_H)] + [   # a 6 mm step under each, like the slab
    (c[0] - 0.0012, c[0] + 0.020, c[1] - 0.014, c[1] + 0.014, JIG_H, JIG_H + 0.006) for c in RACK_SLOTS]
HOLSTER_BOXES = [(-0.022, 0.022, -0.022, 0.022, 0.0, HOL_H),
                 (-0.014, -0.011, -0.009, 0.009, HOL_H, HOL_H + 0.016),     # side walls
                 (0.011, 0.014, -0.009, 0.009, HOL_H, HOL_H + 0.016),
                 (-0.011, 0.011, -0.009, -0.006, HOL_H, HOL_H + 0.016),     # back wall
                 (-0.011, 0.011, 0.009, 0.012, HOL_H, HOL_H + 0.008)]       # low front wall, under the bit
COMB_X = (-0.015, -0.005, 0.005, 0.015)                                     # screw axes, comb frame
COMB_BOXES = [(-0.030, 0.030, -0.008, 0.008, 0.0, PRES_Z - 0.0025)] + [     # base, then two teeth a screw
    (x + sx * 0.0028 - 0.0015, x + sx * 0.0028 + 0.0015, -0.008, 0.008, PRES_Z - 0.0025, PRES_Z + 0.0045)
    for x in COMB_X for sx in (-1, 1)]
HANDLE_BOX = (-0.006, 0.006, -0.004, 0.004, 0.010, 0.056)                   # ratchet handle (placeholder)
SLEEVE_BOX = (-0.0075, 0.0075, -0.0055, 0.0055, GRIP_Z - 0.013, GRIP_Z + 0.009)

# ---- The redesigned plate (--design dfa), built by doser_dfa.py from these numbers. The bore opens
# upward into a slot, so the motor goes in from above with its boss in the slot. Two rails hold it at
# the bore's height and a stop behind it keeps it against the wall. A printed clip, pressed on from
# above, caps the wall: it bridges the slot again, its tongue holds the motor's front end (where the
# pinion's tooth load lifts it) and a short leg on each outer face of the wall snaps into a groove.
# Plate frame, metres; boxes are (x0, x1, y0, y1, z0, z1).
SLOT_W = 0.0223                               # 22 mm boss, its 22.2 mm root, and clearance
SLOT_LEAD = (0.002, 0.004)                    # lead-in at the wall's top: 2 mm a side, 4 mm deep
M_X0, M_X1 = BORE[0] - MOTOR_W / 2, BORE[0] + MOTOR_W / 2      # the motor's sides, -46.1 / -17.9 mm
M_TOP = BORE[1] + MOTOR_W / 2                 # the motor's top, 49.35 mm
RAIL_TOP = BORE[1] - MOTOR_W / 2              # its underside, 21.15 mm
PLATE_BACK = 0.0729                           # the plate's back edge
STOP_Y = WALL["y1"] + MOTOR_L + 0.0007        # 0.7 mm behind the motor's back face
RAIL_BOXES = [
    (-0.0483, -0.0423, WALL["y1"], PLATE_BACK, 0.0, RAIL_TOP),             # outer rail, on the bench
    (-0.0483, -0.0423, PLATE_BACK, STOP_Y + 0.002, 0.010, RAIL_TOP),       # ... on past the plate's edge
    (-0.0483, -0.0463, WALL["y1"], PLATE_BACK, RAIL_TOP, RAIL_TOP + 0.0039),   # its lip
    (-0.0483, -0.0423, STOP_Y, STOP_Y + 0.002, RAIL_TOP, RAIL_TOP + 0.009),    # stop behind the motor
    (-0.0239, M_X1, WALL["y1"], 0.059, 0.006, RAIL_TOP),                   # inner rail, ends before the
]                                                                          # rear C-clip's foot (y 60.9)
CLIP_T, CLIP_BAR, CLIP_BARB = 0.0012, 0.003, 0.0007   # leg thickness, cap thickness, barb depth
BARB_RISE = 0.0008                            # the barb's sloped underside rises this much to its tip
CHANNEL = 0.0014                              # recess for each leg in the wall's outer faces
CHANNEL_END = WALL["y1"] - 0.001              # the channels and grooves stop 1 mm short of the wall's back
LEG_Y1 = CHANNEL_END - 0.0001                 # face, so the legs (0.1 mm short of that) can't slide back
CHANNEL_LEAD = 0.001                          # 45-degree lead-ins: across the top of each closed end,
TONGUE_LEAD = 0.0008                          # on the tongue's lower front edge, and along the wall's top
WALL_TOP_LEAD = 0.001                         # edge over each channel, through the wall
LEG_BOT = WALL["z1"] - 0.014                  # 14 mm legs
GROOVE = (LEG_BOT - 0.0001, LEG_BOT + 0.0017, 0.0009)   # catch for the barb: z0, z1, depth past the channel
BARB_PLAY = GROOVE[1] - (LEG_BOT + 0.0015)    # how far the clip can lift before its barbs catch: 0.2 mm
CLIP_TOP = M_TOP + 0.0001                     # the tongue's underside, 0.1 mm over the motor
TAB_H = 0.012
CLIP_ORIGIN = np.array([BORE[0], (WALL["y0"] + WALL["y1"]) / 2, WALL["z1"]])   # clip frame, in the plate
_CAP = WALL["z1"] + CLIP_BAR
CLIP_PARTS = {   # plate frame, where the clip sits once it has snapped on
    "cap": (WALL["x0"], WALL["x1"], WALL["y0"], WALL["y1"], WALL["z1"], _CAP),
    # the tongue reaches 1 mm past the motor's sides, past the slot's lead-in (13.15 mm a side at the top),
    # so its ends bear on the wall's back face and, landed off toward the pinion, on the wall's flat top
    "tongue": (M_X0 - 0.001, M_X1 + 0.001, WALL["y1"], WALL["y1"] + 0.010, CLIP_TOP, _CAP),
    "tab": (BORE[0] - 0.004, BORE[0] + 0.004, WALL["y0"], WALL["y1"], _CAP, _CAP + TAB_H),
    "leg_o": (WALL["x0"] + 0.0001, WALL["x0"] + 0.0001 + CLIP_T, WALL["y0"], LEG_Y1, LEG_BOT, WALL["z1"]),
    "leg_i": (WALL["x1"] - 0.0001 - CLIP_T, WALL["x1"] - 0.0001, WALL["y0"], LEG_Y1, LEG_BOT, WALL["z1"]),
    "barb_o": (WALL["x0"] + 0.0001 + CLIP_T, WALL["x0"] + 0.0001 + CLIP_T + CLIP_BARB, WALL["y0"], LEG_Y1,
               LEG_BOT, LEG_BOT + 0.0015),
    "barb_i": (WALL["x1"] - 0.0001 - CLIP_T - CLIP_BARB, WALL["x1"] - 0.0001 - CLIP_T, WALL["y0"], LEG_Y1,
               LEG_BOT, LEG_BOT + 0.0015),
}
TONGUE_GAP = 0.0005   # the second clip (dfa/motor-clip-gap): its tongue's front face this far behind the wall's
                      # back face, its cap's back edge with it. The plan and the station still use the first
CLIP_RGBA = "0.18 0.42 0.85 1"               # PETG
CLIP_COLLIDE = ("cap", "tongue", "tab")      # the legs and barbs flex in reality, so they don't collide here
CLIP_BOXES = {k: (b[0] - CLIP_ORIGIN[0], b[1] - CLIP_ORIGIN[0], b[2] - CLIP_ORIGIN[1], b[3] - CLIP_ORIGIN[1],
                  b[4] - CLIP_ORIGIN[2], b[5] - CLIP_ORIGIN[2]) for k, b in CLIP_PARTS.items()}
CLIP_RACK_H = 0.020                           # clip origins above the bench, in the rack: legs 2 mm clear
CLIP_PITCH = 0.024                            # the fingers, open 10 mm on the 6 mm tab, clear the next
                                              # clip's tongue by 1 mm in plan as well as 1 mm above it
# The cell for the changed plate. The slot takes the middle of the wall, so the arm holds the plate by
# the wall's +x arm; the motor (pinion on) by its sides, high enough to clear the outer rail's lip; the
# clip by its tab. Its rack stands where the saddles were, each clip on a rib narrower than its barbs
# with a post under each end of the cap, either side of the plug, and a ledge under its tongue: its
# centre of mass is 4.1 mm behind the wall's middle, past the posts, so on the posts alone it tips back.
WALL_GRASP_DFA = np.array([-0.0174, 0.0292, 0.046])
MG_DFA = 0.0115         # tcp above the motor's axis: fingertips 1.7 mm over the lip
CLIP_TCP = 0.024        # tcp above the clip's origin: fingertips 1 mm over its cap
# The clip's centre of mass is 2.9 mm behind its barbs, toward the motor (the tongue is half of it), so
# let go in the open it tips over onto the motor (clip_press.py). So the fingers only ease open, EASE a
# side of its tab, with its legs' ends just over the wall's top: it drops onto the chamfers between them,
# and the lead-ins centre it while the fingers keep it upright. Then the fingers' ends press it on.
LET_GO = (WALL["z1"] - LEG_BOT) + 0.0001      # its height over seated when let go: legs 0.1 mm over the top
EASE = 0.0005
CLIP_REST = (WALL["z1"] - LEG_BOT) - WALL_TOP_LEAD - (CHANNEL - CLIP_T - 0.0001) * BARB_RISE / CLIP_BARB   # 12.9 mm
CLIP_RACK = np.array([0.31, -0.145])
CLIP_SLOTS = [np.array([0.0, 0.024 - CLIP_PITCH * k, CLIP_RACK_H]) for k in range(4)]   # rack frame; 0 is picked
_RIB = 0.0156                                 # 0.4 mm inside the barbs' tips
CLIP_RACK_BOXES = [(-0.024, 0.024, -0.054, 0.040, 0.0, JIG_H)] + [b for c in CLIP_SLOTS for b in (
    (-_RIB, _RIB, c[1] - 0.003, c[1] + 0.003, JIG_H, CLIP_RACK_H - 0.0043),
    (-_RIB, -0.0133, c[1] - 0.003, c[1] + 0.0025, CLIP_RACK_H - 0.0043, CLIP_RACK_H),   # posts: 0.5 mm clear
    (0.0133, _RIB, c[1] - 0.003, c[1] + 0.0025, CLIP_RACK_H - 0.0043, CLIP_RACK_H),   # of the tongue
    (-_RIB, _RIB, c[1] + 0.003, c[1] + 0.012, JIG_H, CLIP_RACK_H - 0.0039))]   # a ledge under the tongue
BIN_SLOTS = [np.array([MOTOR_BIN[0] + 0.010, MOTOR_BIN[1] + 0.0675 - 0.045 * k, BIN_H + MOTOR_W / 2 + 0.0002])
             for k in range(4)]                # body centres; 0 is picked
OUT_A = math.radians(145)
_a = np.array([math.cos(OUT_A), math.sin(OUT_A)])
_b = np.array([math.cos(OUT_A + math.pi / 2), math.sin(OUT_A + math.pi / 2)])
OUT_P0 = 0.31 * np.array([math.cos(math.radians(133)), math.sin(math.radians(133))])
OUT_SLOTS = [OUT_P0 + i * 0.17 * _a + j * 0.125 * _b for j in range(4) for i in range(2)]
OUT_TARGET = 0
OUT_YAW = OUT_A - math.pi / 2
OUTBOX = OUT_P0 + 0.5 * 0.17 * _a + 1.5 * 0.125 * _b
OUT_H = 0.008
OUT_HALF = (0.18, 0.26)                       # the outbox's half-size along OUT_A and across it
NEST_YAW = 0.0                                # the plate's yaw in the nest
TRAY_FRAME_YAW = 0.0                          # the tray's, the motor bin's and the clip rack's own frames
BIN_FRAME_YAW = 0.0
CLIP_RACK_YAW = 0.0
SCAN_R = 0.33
SCAN_Z = Z_SAFE - 0.005
SCAN_TURN = math.pi / 2                       # the scan's fingers lie across the reach
Q_START = np.array([0, 1.3, -1.2, 0, 0.6, 1.0])
J1_RANGE = None                               # None: the model's own +-150 deg
J4_RANGE = None
KEEP_OUT = {}                                 # name: (x0, y0, z0, x1, y1, z1), arm frame, metres
REAL_CELL = False

# ---- The real cell (2026-12-18). PR #83 (Powder-Doser Workflow 1) runs the real arm inside these limits
# (its settings.py at 459196e): J1 -20..+70 deg, which keeps the arm off the A1 mini at its front right;
# J6 -52..+38 deg, a 90-degree window for the wrist camera's cable; J4 held at 0. Menagerie's J6 is not
# the arm's: pointing down with J4 = 0, the model's fingers open along the reach at J6 = -90 deg, the
# arm's at -25.7 (PR #83's FINGERS_ALONG_REACH_J6_DEG, from PR #20's rest-pose photo and its camera
# calibration), so real J6 = model J6 + 64.3 deg. In the model's frame the window is -116.3..-26.3.
# use_real_cell() lays every fixture inside the J1 window, clear of PR #83's measured keep-out boxes,
# and turns each one so that every grasp's J6 lands inside the window. The A1 mini's box is PR #83's
# (the calibrated camera's measurement plus 80 mm); its black shelf's box is kept until someone checks.
J6_OFFSET = math.radians(64.3)
REAL_J1 = (-20.0, 70.0)                       # deg, the arm's own
REAL_J6 = (-52.0, 38.0)
REAL_KEEP_OUT = {"A1 mini": (0.028, -0.714, -0.010, 0.483, -0.130, 0.450),
                 "black shelf": (0.140, -0.495, -0.010, 0.500, -0.035, 0.095)}
REAL_CAMERA = (0.574, 0.602, 0.439)           # mpzy's front camera on its post (PR #83's calibrate.py)
# Where each fixture's centre goes, as (distance from the arm's axis in m, J1 angle in deg). The nest sits
# close in: there the motor is gripped at 90 degrees to the plate and the clip, which spans the whole J6
# window, and only the grasps' slightly different J1 angles leave room inside it, more the nearer they are.
REAL_SPOTS = {"nest": (0.215, 30.0), "tray": (0.300, 2.0), "motor bin": (0.330, 60.0),
              "clip rack": (0.215, 64.0), "outbox": (0.355, 32.0)}
REAL_BOX_R, REAL_BOX_TH = 0.440, np.radians([2, 14, 26, 38, 50, 62])


def polar(r: float, deg: float) -> np.ndarray:
    return r * np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])


def finger_margin(gp: np.ndarray, finger_yaw: float) -> float:
    """How far (deg) inside the real J6 window a top-down grasp at gp is, its fingers opening along
    finger_yaw: J1 points the arm at gp, and J6 then turns the fingers (either way round) to finger_yaw."""
    j1 = math.atan2(gp[1], gp[0])
    lo, hi = (math.radians(a) - J6_OFFSET for a in REAL_J6)
    best = -1e9
    for k in range(-3, 4):                    # model: fingers along the reach at J6 = -90 deg
        j6 = j1 - finger_yaw - math.pi / 2 + k * math.pi
        best = max(best, min(j6 - lo, hi - j6))
    return math.degrees(best)


def j6_real(gp: np.ndarray, finger_yaw: float, way: int) -> float:
    """The arm's J6 (deg) for a top-down grasp at gp with the fingers along finger_yaw, held one way round
    (topdown(finger_yaw), way = 1) or the other (way = -1), with J4 = 0."""
    j6 = math.degrees(math.atan2(gp[1], gp[0]) - finger_yaw) + (90.0 if way > 0 else -90.0)
    return (j6 + math.degrees(J6_OFFSET) + 180.0) % 360.0 - 180.0


def window_margin(j6: float) -> float:
    return min(j6 - REAL_J6[0], REAL_J6[1] - j6)


def use_real_cell() -> None:
    """Re-lay the cell for the changed plate (--design dfa) inside the real arm's limits (see above)."""
    g = globals()
    g["REAL_CELL"] = True
    g["J1_RANGE"] = tuple(math.radians(a) for a in REAL_J1)
    g["J4_RANGE"] = (-0.01, 0.01)
    g["J6_RANGE"] = tuple(math.radians(a) - J6_OFFSET for a in REAL_J6)
    g["KEEP_OUT"] = dict(REAL_KEEP_OUT)
    # the nest: turn the plate so that its wall grasp, the motor grasp and the clip grasp are all as far
    # inside the J6 window as they can be (the plate and clip are gripped across the wall, the motor across
    # its sides: 90 degrees apart)
    nest = polar(*REAL_SPOTS["nest"])
    grasps = [(np.r_[WALL_GRASP_DFA[:2]], math.pi / 2), (MOTOR_IN_PLATE[:2], 0.0),
              (CLIP_ORIGIN[:2], math.pi / 2)]

    def nest_margin(yaw):
        R = rotz(yaw)[:2, :2]
        return min(finger_margin(nest + R @ p, yaw + a) for p, a in grasps)
    yaws = np.radians(np.arange(-180.0, 180.0, 0.25))
    g["NEST"] = nest
    g["NEST_YAW"] = float(yaws[int(np.argmax([nest_margin(y) for y in yaws]))])
    g["NEST_MARGIN"] = nest_margin(g["NEST_YAW"])
    # which way round the fingers hold each part at the nest; every other fixture is turned so that the same
    # grasp, the same way round, has J6 in the middle of the window where the arm picks it up or puts it down
    R = rotz(g["NEST_YAW"])
    way = {}
    for name, (p, a) in zip(("plate", "motor", "clip"), grasps):
        gp = nest + R[:2, :2] @ p
        way[name] = max((1, -1), key=lambda F: window_margin(j6_real(gp, g["NEST_YAW"] + a, F)))

    def centred(c, offset, a0, F):
        """The yaw that puts a part (its grasp offset from c, in its own frame) at mid-window."""
        yaw = 0.0
        for _ in range(4):
            gp = c + rotz(yaw)[:2, :2] @ offset
            yaw += math.radians(j6_real(gp, yaw + a0, F) - sum(REAL_J6) / 2)
        return math.atan2(math.sin(yaw), math.cos(yaw))
    tray = polar(*REAL_SPOTS["tray"])
    g["TRAY"] = tray
    g["TRAY_YAW"] = centred(tray, WALL_GRASP_DFA[:2], math.pi / 2, way["plate"])
    g["TRAY_FRAME_YAW"] = g["TRAY_YAW"] + math.pi / 2
    mb = polar(*REAL_SPOTS["motor bin"])
    g["MOTOR_BIN"] = mb
    off0 = np.array([0.010, 0.0675])                           # slot 0, the one picked, in the bin's frame
    yaw = 0.0
    for _ in range(4):                                         # the motor's own x is the bin's -y
        gp = mb + rotz(yaw + math.pi / 2)[:2, :2] @ off0
        yaw += math.radians(j6_real(gp, yaw, way["motor"]) - sum(REAL_J6) / 2)
    g["BIN_YAW"] = math.atan2(math.sin(yaw), math.cos(yaw))
    g["BIN_FRAME_YAW"] = g["BIN_YAW"] + math.pi / 2
    Rb = rotz(g["BIN_FRAME_YAW"])
    g["BIN_SLOTS"] = [np.r_[mb, 0.0] + Rb @ np.array([0.010, 0.0675 - 0.045 * k, 0.0])
                      + np.array([0, 0, BIN_H + MOTOR_W / 2 + 0.0002]) for k in range(4)]
    cr = polar(*REAL_SPOTS["clip rack"])
    g["CLIP_RACK"] = cr
    g["CLIP_RACK_YAW"] = centred(cr, CLIP_SLOTS[0][:2], math.pi / 2, way["clip"])
    # the outbox: two places, the sub-assembly carried by its motor
    ob = polar(*REAL_SPOTS["outbox"])
    out_yaw = centred(ob, MOTOR_IN_PLATE[:2], 0.0, way["motor"])
    g["OUT_YAW"], g["OUT_A"] = out_yaw, out_yaw + math.pi / 2
    a = np.array([math.cos(out_yaw + math.pi / 2), math.sin(out_yaw + math.pi / 2)])
    b = np.array([math.cos(out_yaw + math.pi), math.sin(out_yaw + math.pi)])
    # slot 0 (the arm's) and slot 1 (sub-assembly 7) side by side across OUT_A; the plate's middle is
    # its frame's origin, so the outbox is centred on the two plates
    g["OUT_SLOTS"] = [ob - 0.0625 * b, ob + 0.0625 * b]
    g["OUT_TARGET"] = 0
    g["OUTBOX"] = ob
    g["OUT_HALF"] = (0.09, 0.135)
    g["BOX_R"], g["BOX_TH"] = REAL_BOX_R, REAL_BOX_TH
    g["SCAN_R"], g["SCAN_Z"], g["SCAN_TURN"] = REAL_BOX_R - 0.04, Z_LOW, 0.0
    g["Q_START"] = np.array([math.radians(30), 1.3, -1.2, 0, 0.6, math.radians(-90)])
    g["AUGERS"] = np.array([-0.20, 0.42])
    g["CAM_POS"], g["CAM_LOOK"], g["CAM_FOVY"] = (0.98, 0.62, 0.80), (0.16, 0.10, 0.06), 38
    g["DETAIL_DFA_POS"] = None                                  # set from the nest below
    R = rotz(g["NEST_YAW"])
    w = np.r_[nest, NEST_H] + R @ np.array([-0.032, 0.03, 0.036])
    g["DETAIL_DFA_LOOK"] = tuple(w)
    g["DETAIL_DFA_POS"] = tuple(w + R @ np.array([0.13, -0.10, 0.09]))
    labels = {k: v for k, v in LABELS_DFA.items() if k in ("25 printed augers",)}
    labels["Print tray (a plate in)"] = ((tray[0], tray[1], 0.02), (40, 30), "lm")
    labels["NEMA-11 bin (pinions on)"] = ((mb[0], mb[1], 0.03), (-36, -34), "rm")
    labels["Printed nest"] = ((nest[0], nest[1] - 0.05, 0.004), (40, 34), "lm")
    labels["Printed clip rack"] = ((cr[0], cr[1], 0.02), (-30, 40), "rm")
    labels["Tagged part boxes"] = ((REAL_BOX_R * math.cos(REAL_BOX_TH[4]), REAL_BOX_R * math.sin(REAL_BOX_TH[4]),
                                    0.045), (-20, -60), "md")
    labels["A1 mini (keep out)"] = ((0.30, -0.30, 0.30), (30, -40), "lm")
    g["LABELS_DFA"] = labels

CAM_POS = (1.02, -0.86, 0.80)
CAM_LOOK = (0.0, 0.06, 0.07)
CAM_FOVY = 38
DETAIL_POS = (0.43, -0.20, 0.16)
DETAIL_LOOK = (0.295, 0.015, 0.035)
DETAIL_FOVY = 32
DETAIL_DFA_POS = (0.42, -0.075, 0.125)        # the changed plate: from the auger's side, a little in front
DETAIL_DFA_LOOK = (0.300, 0.032, 0.036)
CHECK_POS = (0.40, -0.085, 0.115)               # the stability check's close-up
CHECK_LOOK = (0.300, 0.030, 0.036)
CHECK_FOVY = 36
SPEED = 1.35     # playback speed relative to the planned durations


def look_xyaxes(pos, look) -> str:
    f = np.subtract(look, pos)
    f = f / np.linalg.norm(f)
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(-f, x)
    return " ".join(f"{v:.4f}" for v in np.r_[x, y])


def plate_world(p: np.ndarray, origin=None, yaw: float = 0.0) -> np.ndarray:
    o = np.r_[NEST, NEST_H] if origin is None else origin
    return o + rotz(yaw) @ p


def tag_bits(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    bits = rng.integers(0, 2, (4, 4))
    bits[0, 0], bits[0, 3], bits[3, 0], bits[3, 3] = 1, 0, 0, 0
    return bits


# ----------------------------------------------------------------------------- scene

VIS = 'contype="0" conaffinity="0"'
STIFF = 'solref="0.004 1" solimp="0.95 0.99 0.0005"'
FIX = f'contype="1" conaffinity="1" condim="3" friction="0.6 0.005 0.0001" {STIFF}'
OBJ = f'contype="1" conaffinity="5" condim="4" friction="0.6 0.005 0.0001" {STIFF}'


def box(c, half, rgba, extra=VIS, euler=None) -> str:
    e = f' euler="0 0 {euler:.4f}"' if euler is not None else ""
    return f'<geom type="box" pos="{fmt(c)}" size="{fmt(half)}"{e} rgba="{rgba}" {extra}/>'


def box_from(x0, x1, y0, y1, z0, z1, rgba, extra) -> str:
    return box(((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2),
               ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2), rgba, extra)


def boxes_at(boxes, origin, rgba: str, extra: str, yaw: float = 0.0) -> list[str]:
    """Geoms for fixture boxes (x0, x1, y0, y1, z0, z1) in a frame at origin (x, y[, z]), turned yaw."""
    o = np.r_[origin, 0.0] if len(origin) == 2 else np.asarray(origin)
    if not yaw:
        return [box_from(o[0] + x0, o[0] + x1, o[1] + y0, o[1] + y1, o[2] + z0, o[2] + z1, rgba, extra)
                for x0, x1, y0, y1, z0, z1 in boxes]
    R = rotz(yaw)
    return [box(o + R @ np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]),
                ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2), rgba, extra, euler=yaw)
            for x0, x1, y0, y1, z0, z1 in boxes]


def motor_geoms(extra: str, c=np.zeros(3), yaw: float = 0.0, visual_only: bool = False,
                pinion: bool = False) -> str:
    """The 11HS18-0674S, body centre at c, axis along local +y turned yaw about z: its STEP's meshes,
    and for contact a box for the body, a cylinder for the boss, a block for the lead's exit and,
    if the pinion is on, a cylinder for it."""
    R = rotz(yaw)
    q = fmt(mat2quat(R))
    col = VIS if visual_only else extra
    out = [f'<geom type="mesh" mesh="{n}" pos="{fmt(c)}" quat="{q}" rgba="{rgba}" {VIS}/>'
           for n, (rgba, _) in MOTOR_MESHES.items()]
    if pinion:
        out.append(f'<geom type="mesh" mesh="pinion" pos="{fmt(c)}" quat="{q}" rgba="0.80 0.62 0.16 1" {VIS}/>')
    out.append(box(c, (MOTOR_W / 2, MOTOR_L / 2, MOTOR_W / 2), "1 0 0 0", col, euler=yaw))
    out.append(box(c + R @ np.array([-MOTOR_W / 2 - 0.0015, 0.01785, 0]), (0.0015, 0.0025, 0.006), "1 0 0 0", col,
                   euler=yaw))
    qc = fmt(mat2quat(R @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]])))
    cyl = [(-MOTOR_L / 2 - BOSS_L / 2, BOSS_R, BOSS_L / 2)]
    if pinion:
        cyl.append((-MOTOR_L / 2 - SHAFT_L + PINION_W / 2, PINION_R, PINION_W / 2))
    for y, r, h in cyl:
        out.append(f'<geom type="cylinder" pos="{fmt(c + R @ np.array([0, y, 0]))}" quat="{qc}" '
                   f'size="{r} {h}" rgba="1 0 0 0" {col}/>')
    return "".join(out)


def motor_geoms_placeholder(extra: str, c=np.zeros(3), yaw: float = 0.0, visual_only: bool = False) -> str:
    """The earlier run's placeholder NEMA-11, 28 x 28 x 32 mm, axis along local +y; the 22 mm boss and
    shaft come out of -y. Only --design current uses it."""
    R = rotz(yaw)
    out = []
    col = VIS if visual_only else extra
    for off, size, rgba, ex in [((0, 0, 0), (0.014, 0.0105, 0.014), "0.12 0.12 0.13 1", col),
                                ((0, 0.0135, 0), (0.0142, 0.003, 0.0142), "0.62 0.64 0.67 1", col),
                                ((0, -0.0135, 0), (0.0142, 0.003, 0.0142), "0.62 0.64 0.67 1", col)]:
        out.append(box(c + R @ np.array(off), size, rgba, ex, euler=yaw))
    q = mat2quat(R @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]]))
    p = c + R @ np.array([0, -0.017, 0])
    out.append(f'<geom type="cylinder" pos="{fmt(p)}" quat="{fmt(q)}" size="0.0105 0.001" '
               f'rgba="0.7 0.72 0.75 1" {col}/>')
    p = c + R @ np.array([0, -0.028, 0])
    out.append(f'<geom type="cylinder" pos="{fmt(p)}" quat="{fmt(q)}" size="0.0025 0.010" '
               f'rgba="0.8 0.8 0.82 1" {VIS}/>')
    return "".join(out)


def plate_geoms(extra: str, design: str = "current") -> str:
    """Contact boxes for the plate: its slab and towers, then the motor wall, with the 22 mm bore
    (current) or the slot, the rails, the lip and the stop (dfa)."""
    out = []
    for x0, x1, y0, y1, top in PLATE_BOXES:
        out.append(box_from(x0 / 1e3, x1 / 1e3, y0 / 1e3, y1 / 1e3, 0.0, top / 1e3, "1 0 0 0", extra))
    w, (bx, bz) = WALL, BORE
    if design == "dfa":
        r = SLOT_W / 2
        walls = [(w["x0"], bx - r, 0.006, w["z1"]), (bx + r, w["x1"], 0.006, w["z1"]), (bx - r, bx + r, 0.006, bz - r)]
        out += boxes_at(RAIL_BOXES, (0, 0, 0), "1 0 0 0", extra)
    else:
        r = 0.011
        walls = [(w["x0"], w["x1"], 0.006, bz - r), (w["x0"], w["x1"], bz + r, w["z1"]),
                 (w["x0"], bx - r, bz - r, bz + r), (bx + r, w["x1"], bz - r, bz + r)]
    for x0, x1, z0, z1 in walls:
        out.append(box_from(x0, x1, w["y0"], w["y1"], z0, z1, "1 0 0 0", extra))
    return "".join(out)


def clip_geoms(extra: str, c=np.zeros(3), yaw: float = 0.0, visual_only: bool = False) -> str:
    """The motor clip, its origin at c (the middle of the wall's top once it's on): its mesh, and its
    cap, tongue and tab as contact boxes. The legs and barbs flex in reality, so they don't collide."""
    R = rotz(yaw)
    out = [f'<geom type="mesh" mesh="clip" pos="{fmt(c - R @ CLIP_ORIGIN)}" euler="0 0 {yaw:.4f}" '
           f'rgba="{CLIP_RGBA}" {VIS}/>']
    if not visual_only:
        for k in CLIP_COLLIDE:
            x0, x1, y0, y1, z0, z1 = CLIP_BOXES[k]
            out.append(box(c + R @ np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]),
                           ((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2), "1 0 0 0", extra, euler=yaw))
    return "".join(out)


def saddle_geoms(extra: str, c=np.zeros(3), visual_only: bool = False) -> str:
    out = []
    for x0, x1, y0, y1, z0, z1 in SADDLE_BOXES:
        out.append(box_from(c[0] + x0, c[0] + x1, c[1] + y0, c[1] + y1, c[2] + z0, c[2] + z1,
                            "0.95 0.80 0.15 1", VIS if visual_only else extra))
    return "".join(out)


def ratchet_geoms(extra: str) -> str:
    qy = fmt(mat2quat(np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]])))
    return (f'<geom type="cylinder" quat="{qy}" size="0.010 0.005" rgba="0.72 0.74 0.78 1" {extra}/>'
            f'<geom type="cylinder" pos="0 0.015 0" quat="{qy}" size="0.0012 0.010" rgba="0.55 0.57 0.6 1" {VIS}/>'
            + boxes_at([HANDLE_BOX], (0, 0, 0), "0.75 0.12 0.12 1", VIS)[0]
            + boxes_at([SLEEVE_BOX], (0, 0, 0), "0.20 0.70 0.55 1", extra)[0])


def screw_geoms() -> str:
    qy = fmt(mat2quat(np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]])))
    return (f'<geom type="cylinder" pos="0 {SCREW_HEAD/2} 0" quat="{qy}" size="0.00225 {SCREW_HEAD/2}" '
            f'rgba="0.12 0.12 0.13 1" {VIS}/>'
            f'<geom type="cylinder" pos="0 {SCREW_HEAD + SCREW_L/2} 0" quat="{qy}" size="0.00125 {SCREW_L/2}" '
            f'rgba="0.25 0.25 0.27 1" {VIS}/>')


def box_geoms(k: int) -> str:
    """Lidded compartment box, long axis radial, 60 mm wide, with a tag on its lid."""
    th = BOX_TH[k]
    c = np.array([BOX_R * math.cos(th), BOX_R * math.sin(th)])
    lid = ["0.20 0.45 0.80 0.95", "0.85 0.30 0.25 0.95", "0.25 0.65 0.35 0.95",
           "0.55 0.35 0.75 0.95", "0.90 0.65 0.15 0.95", "0.30 0.60 0.70 0.95"][k]
    out = [box((c[0], c[1], 0.02), (0.055, 0.03, 0.02), "0.92 0.92 0.93 1", euler=th),
           box((c[0], c[1], 0.0415), (0.056, 0.031, 0.0015), lid, euler=th)]
    R = rotz(th)
    tc = np.array([c[0], c[1], 0.0432]) + R @ np.array([0.022, 0, 0])
    out.append(box(tc, (0.021, 0.021, 0.0003), "1 1 1 1", euler=th))
    cell = 0.0055
    bits = tag_bits(17 + k)
    for i in range(6):
        for j in range(6):
            if i in (0, 5) or j in (0, 5) or bits[i - 1, j - 1]:
                p = tc + R @ np.array([(i - 2.5) * cell, (j - 2.5) * cell, 0.0004])
                out.append(box(p, (cell / 2, cell / 2, 0.0002), "0.05 0.05 0.05 1", euler=th))
    return "".join(out)


def presenter_screws() -> list[np.ndarray]:
    """Back faces of the four screws' heads in the comb, screws pointing +y."""
    return [np.array([PRESENTER[0] - 0.015 + 0.010 * k, PRESENTER[1] - 0.012, PRES_Z]) for k in range(4)]


def scene_xml(model_dir: pathlib.Path, mount: list[str], design: str = "dfa") -> str:
    dfa = design == "dfa"
    piper = (model_dir / "piper.xml").read_text()
    if J1_RANGE:
        piper = piper.replace('<joint name="joint1" axis="0 0 1" range="-2.618 2.618"/>',
                              f'<joint name="joint1" axis="0 0 1" range="{J1_RANGE[0]:.4f} {J1_RANGE[1]:.4f}"/>')
    if J4_RANGE:
        piper = piper.replace('<joint name="joint4" axis="0 0 1" range="-1.832 1.832"/>',
                              f'<joint name="joint4" axis="0 0 1" range="{J4_RANGE[0]:.4f} {J4_RANGE[1]:.4f}"/>')
    piper = piper.replace(
        '<joint name="joint6" axis="0 0 1" range="-3.14 3.14"/>',
        f'<joint name="joint6" axis="0 0 1" range="{J6_RANGE[0]:.4f} {J6_RANGE[1]:.4f}"/>\n'
        '                  <site name="tcp" pos="0 0 0.115" size="0.003" rgba="0 0 0 0"/>\n'
        + "".join(f'                  <geom name="mount_{n}" type="mesh" mesh="mount_{n}" '
                  f'rgba="{MOUNT_RGBA[next(k for k in MOUNT_RGBA if n.startswith(k))]}" '
                  + ('contype="2" conaffinity="1" group="1"' if n in MOUNT_COLLIDE else VIS)
                  + ' density="0"/>\n' for n in mount))
    # the arm and its gripper collide with parts and fixtures, but not with each other or the bench
    piper = piper.replace('<geom group="3" type="capsule"/>',
                          '<geom group="3" type="capsule" contype="2" conaffinity="1"/>')
    piper = piper.replace('class="collision"/>\n                  </body>',
                          'class="collision" contype="2" conaffinity="1"/>\n                  </body>')
    piper = piper.replace('rgba="1 0 0 .2" class="collision"/>',
                          'rgba="1 0 0 .2" class="collision" contype="2" conaffinity="1" friction="1.2 0.005 0.0001"/>')
    piper = piper.replace('rgba="0 0 1 .2" class="collision"/>',
                          'rgba="0 0 1 .2" class="collision" contype="2" conaffinity="1" friction="1.2 0.005 0.0001"/>')
    piper = re.sub(r"<actuator>.*?</actuator>", "", piper, flags=re.S)
    piper = re.sub(r"<keyframe>.*?</keyframe>", "", piper, flags=re.S)
    (model_dir / "piper_cell.xml").write_text(piper)

    g = []
    add = g.append
    # bench (collides with parts only) and reach rings
    add('<geom type="box" pos="0 0 -0.02" size="0.78 0.74 0.02" rgba="0.87 0.81 0.71 1" '
        'contype="4" conaffinity="4" condim="3" friction="0.6 0.005 0.0001"/>')
    for i in range(0, 120, 2):
        a = 2 * math.pi * i / 120
        add(box((0.626 * math.cos(a), 0.626 * math.sin(a), 0.0006), (0.002, 0.0155, 0.0006),
                "0.25 0.5 0.9 1", euler=a))
    for i in range(0, 90, 3):
        a = 2 * math.pi * i / 90
        add(box((0.40 * math.cos(a), 0.40 * math.sin(a), 0.0006), (0.0015, 0.007, 0.0006),
                "0.2 0.65 0.35 1", euler=a))
    # printed nest: a 4 mm tray under the plate's footprint, with locating posts on its edges
    add(boxes_at(NEST_BOXES[:1], NEST, "0.22 0.24 0.27 1", FIX, NEST_YAW)[0])
    for geom in boxes_at(NEST_BOXES[1:], NEST, "0.95 0.80 0.15 1", FIX, NEST_YAW):
        add(geom)
    # print tray with one spare plate
    tx, ty = TRAY
    if REAL_CELL:   # one plate at a time
        add(box((tx, ty, TRAY_H / 2), (0.085, 0.065, TRAY_H / 2), "0.35 0.37 0.40 1", FIX, euler=TRAY_FRAME_YAW))
    else:
        add(box((tx, ty, TRAY_H / 2), (0.165, 0.09, TRAY_H / 2), "0.35 0.37 0.40 1", FIX))
        add(f'<geom type="mesh" mesh="doser_plate" pos="{tx+0.08} {ty} {TRAY_H}" euler="0 0 {TRAY_YAW:.4f}" '
            f'rgba="0.93 0.45 0.12 1" {VIS}/>')
    # motor bin with spare NEMA-11s (with their pinions already on, for the changed plate)
    mx, my = MOTOR_BIN
    if dfa:
        add(box((mx, my, BIN_H / 2), (0.045, 0.09, BIN_H / 2), "0.30 0.32 0.36 1", FIX, euler=BIN_FRAME_YAW))
        for c in BIN_SLOTS[1:]:
            add(motor_geoms(VIS, c, BIN_YAW, True, pinion=True))
    else:
        add(box((mx, my, BIN_H / 2), (0.075, 0.045, BIN_H / 2), "0.30 0.32 0.36 1", FIX))
        for k in range(1, 4):
            add(motor_geoms_placeholder(VIS, np.array([mx - 0.045 + 0.045 * k, my, BIN_H + 0.014]), BIN_YAW, True))
    if dfa:
        # rack of printed motor clips, each on a rib between its legs
        for geom in boxes_at(CLIP_RACK_BOXES, CLIP_RACK, "0.30 0.32 0.36 1", FIX, CLIP_RACK_YAW)[:1]:
            add(geom)
        for geom in boxes_at(CLIP_RACK_BOXES[1:], CLIP_RACK, "0.95 0.80 0.15 1", FIX, CLIP_RACK_YAW):
            add(geom)
        for c in CLIP_SLOTS[1:]:
            add(clip_geoms(VIS, np.r_[CLIP_RACK, 0.0] + rotz(CLIP_RACK_YAW) @ c, CLIP_RACK_YAW, True))
    else:
        # rack of printed saddles (a 6 mm step under each, like the plate's slab)
        rack = boxes_at(RACK_BOXES, JIGS, "0.30 0.32 0.36 1", FIX)
        add(rack[0])
        for k, c in enumerate(RACK_SLOTS):
            add(rack[k + 1])
            if k:
                add(saddle_geoms(VIS, np.r_[JIGS, 0.0] + c, True))
        # bit-ratchet holster, printed
        for geom in boxes_at(HOLSTER_BOXES, RATCHET_HOLSTER, "0.18 0.55 0.45 1", FIX):
            add(geom)
        # screw presenter: a printed comb holding M2.5 x 8s level, heads toward -y
        add(boxes_at(COMB_BOXES[:1], PRESENTER, "0.25 0.27 0.3 1", FIX)[0])
    # other hand tools (scenery)
    hx, hy = HOLSTER
    add(box((hx, hy, HOLSTER_H / 2), (0.035, 0.09, HOLSTER_H / 2), "0.18 0.55 0.45 1", VIS, euler=0.6))
    R = rotz(0.6)
    for k, (col, h) in enumerate([("0.85 0.15 0.15 1", 0.03), ("0.95 0.75 0.10 1", 0.035),
                                  ("0.15 0.15 0.15 1", 0.05)]):
        off = R @ np.array([0, -0.06 + 0.04 * (k + 1), 0])
        if k == 2:
            add(box((hx + off[0], hy + off[1], HOLSTER_H + h), (0.004, 0.012, h), "0.75 0.77 0.8 1", euler=0.6))
        else:
            add(f'<geom type="cylinder" pos="{hx+off[0]} {hy+off[1]} {HOLSTER_H+h}" size="0.010 {h}" '
                f'rgba="{col}" {VIS}/>')
    # lidded, tagged part boxes in an arc
    for k in range(len(BOX_TH)):
        add(box_geoms(k))
    # outbox with seven finished sub-assemblies
    ox, oy = OUTBOX
    add(box((ox, oy, OUT_H / 2), (OUT_HALF[0], OUT_HALF[1], OUT_H / 2), "0.30 0.42 0.62 1", FIX, euler=OUT_A))
    # PR #83's keep-out boxes: drawn faintly, and the arm and its camera mount collide with them (only they do)
    for name, (x0, y0, z0, x1, y1, z1) in KEEP_OUT.items():
        rgba = "0.85 0.20 0.20 0.10" if name == "A1 mini" else "0.85 0.45 0.20 0.07"
        add(box_from(x0, x1, y0, y1, max(z0, 0.0005), z1, rgba, 'contype="0" conaffinity="2" group="2"'))
    if "A1 mini" in KEEP_OUT:   # a stand-in for the printer, inside its box (80 mm in from each side)
        x0, y0, _, x1, y1, _ = KEEP_OUT["A1 mini"]
        add(box_from(x0 + 0.08, x1 - 0.08, y0 + 0.08, y1 - 0.08, 0.0, 0.06, "0.82 0.83 0.85 1", VIS))
        add(box_from(x0 + 0.10, x0 + 0.13, y0 + 0.10, y1 - 0.10, 0.06, 0.37, "0.82 0.83 0.85 1", VIS))
        add(box_from(x0 + 0.13, x1 - 0.10, y0 + 0.15, y1 - 0.15, 0.075, 0.08, "0.15 0.15 0.16 1", VIS))
    for k, s in enumerate(OUT_SLOTS):
        if k == OUT_TARGET:
            continue
        o = np.array([s[0], s[1], OUT_H])
        add(f'<geom type="mesh" mesh="doser_plate" pos="{fmt(o)}" euler="0 0 {OUT_YAW:.4f}" '
            f'rgba="0.93 0.45 0.12 1" {VIS}/>')
        if dfa:
            add(motor_geoms(VIS, o + rotz(OUT_YAW) @ MOTOR_IN_PLATE, OUT_YAW, True, pinion=True))
            add(clip_geoms(VIS, o + rotz(OUT_YAW) @ CLIP_ORIGIN, OUT_YAW, True))
        else:
            add(motor_geoms_placeholder(VIS, o + rotz(OUT_YAW) @ MOTOR_IN_PLATE_PH, OUT_YAW, True))
    # rack of printed augers (25 printed on the H2D)
    ax, ay = AUGERS
    add(box((ax, ay, 0.01), (0.09, 0.09, 0.01), "0.3 0.3 0.33 1"))
    for i in range(5):
        for j in range(5):
            add(f'<geom type="mesh" mesh="auger" pos="{ax-0.064+0.032*i} {ay-0.064+0.032*j} 0.02" '
                f'rgba="0.16 0.16 0.18 1" {VIS}/>')
    statics = "\n    ".join(g)

    # free bodies, at their start poses
    plate0 = np.array([TRAY[0] - (0.0 if REAL_CELL else 0.08), TRAY[1], TRAY_H + 0.0002])
    q_plate = fmt(mat2quat(rotz(TRAY_YAW)))
    q_motor = fmt(mat2quat(rotz(BIN_YAW)))
    mass = plate_inertial(design)
    ixx = MOTOR_MASS / 12 * (MOTOR_L ** 2 + MOTOR_W ** 2)
    iyy = MOTOR_MASS / 12 * 2 * MOTOR_W ** 2
    if dfa:
        motor_body = f"""<body name="motor" pos="{fmt(BIN_SLOTS[0])}" quat="{q_motor}"><freejoint/>
      <inertial pos="0 -0.002 0" mass="{MOTOR_MASS}" diaginertia="{ixx:.3g} {iyy:.3g} {ixx:.3g}"/>
      {motor_geoms(OBJ + ' density="0"', pinion=True)}
    </body>"""
    else:
        motor0 = np.array([MOTOR_BIN[0] - 0.045, MOTOR_BIN[1], BIN_H + 0.0142])
        motor_body = f"""<body name="motor" pos="{fmt(motor0)}" quat="{q_motor}"><freejoint/>
      <inertial pos="0 0.001 0" mass="0.11" diaginertia="1.6e-5 1.4e-5 1.6e-5"/>
      {motor_geoms_placeholder(OBJ + ' density="0"')}
    </body>"""
    bodies = f"""
    <body name="plate" pos="{fmt(plate0)}" quat="{q_plate}"><freejoint/>{mass}
      <geom type="mesh" mesh="doser_plate" rgba="0.93 0.45 0.12 1" {VIS} density="0"/>
      {plate_geoms(OBJ + ' density="0"', design)}
    </body>
    {motor_body}
    """
    holds = ["plate", "motor"]
    if dfa:
        clip0 = np.r_[CLIP_RACK, 0.0] + rotz(CLIP_RACK_YAW) @ CLIP_SLOTS[0] + np.array([0, 0, 0.0002])
        bodies += f"""<body name="clip" pos="{fmt(clip0)}" quat="{fmt(mat2quat(rotz(CLIP_RACK_YAW)))}"><freejoint/>
      <inertial pos="0 0.0041 0.0007" mass="0.0051" diaginertia="6e-7 6e-7 6e-7"/>
      {clip_geoms(OBJ + ' density="0"')}
    </body>
    """
        holds.append("clip")
        welds = '<weld name="snap" body1="plate" body2="clip" active="false" solref="0.004 1"/>\n'
    else:
        saddle0 = np.array([JIGS[0] + 0.008, JIGS[1] - 0.033, JIG_H])
        ratchet0 = np.array([RATCHET_HOLSTER[0], RATCHET_HOLSTER[1] + 0.0015, HOL_H + 0.0102])
        statics += "\n    " + "".join(boxes_at(COMB_BOXES[1:], PRESENTER, "0.25 0.27 0.3 1", VIS))
        bodies += f"""<body name="saddle" pos="{fmt(saddle0)}"><freejoint/>
      <inertial pos="0 0 0.011" mass="0.012" diaginertia="1.5e-6 1.5e-6 1.5e-6"/>
      {saddle_geoms(OBJ + ' density="0"')}
    </body>
    <body name="ratchet" pos="{fmt(ratchet0)}"><freejoint/>
      <inertial pos="0 0.001 0.004" mass="0.06" diaginertia="1.4e-5 1.4e-5 4e-6"/>
      {ratchet_geoms(OBJ + ' density="0"')}
    </body>
    """ + "".join(f'<body name="screw{k}" mocap="true" pos="{fmt(s)}">{screw_geoms()}</body>\n'
                  for k, s in enumerate(presenter_screws()))
        holds += ["saddle", "ratchet"]
        welds = '<weld name="screwed" body1="plate" body2="motor" active="false" solref="0.004 1"/>\n'
    welds += "".join(f'<weld name="hold_{n}" body1="link6" body2="{n}" active="false" solref="0.004 1"/>\n'
                     for n in holds)
    plate_file = "mounting-plate-dfa.stl" if dfa else "mounting-plate-one-piece.stl"
    dpos, dlook = (DETAIL_DFA_POS, DETAIL_DFA_LOOK) if dfa else (DETAIL_POS, DETAIL_LOOK)
    extra_assets = "".join(f'<mesh name="{n}" file="{n}.stl"/>' for n in list(MOTOR_MESHES) + ["pinion"])
    if dfa:
        extra_assets += '<mesh name="clip" file="motor-clip.stl" scale="0.001 0.001 0.001"/>'
    return f"""<mujoco model="piper_prototyping_cell">
  <include file="piper_cell.xml"/>
  <option timestep="0.001" integrator="implicitfast" cone="elliptic" impratio="10" noslip_iterations="2"/>
  <statistic center="0 0 0.15" extent="1.2"/>
  <visual>
    <global offwidth="1920" offheight="1080"/>
    <quality shadowsize="4096" offsamples="8"/>
    <headlight ambient="0.42 0.42 0.42" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/>
    <map znear="0.01" zfar="20" shadowclip="1.6"/>
  </visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.97 0.97 0.98" rgb2="0.86 0.88 0.91" width="64" height="384"/>
    <mesh name="doser_plate" file="{plate_file}" scale="0.001 0.001 0.001"/>
    {extra_assets}
    <mesh name="auger" file="archimedes-auger.stl" scale="0.001 0.001 0.001"/>
    {"".join(f'<mesh name="mount_{n}" file="mount_{n}.stl"/>' for n in mount)}
  </asset>
  <contact>
    <exclude body1="link4" body2="link6"/>
    <exclude body1="link3" body2="link6"/>
  </contact>
  <equality>
    {welds}
  </equality>
  <worldbody>
    <light pos="0.6 -0.5 2.2" dir="-0.25 0.2 -1" directional="true" castshadow="true" diffuse="0.55 0.55 0.55"/>
    <camera name="main" mode="fixed" pos="{fmt(CAM_POS)}" xyaxes="{look_xyaxes(CAM_POS, CAM_LOOK)}" fovy="{CAM_FOVY}"/>
    <camera name="detail" mode="fixed" pos="{fmt(dpos)}" xyaxes="{look_xyaxes(dpos, dlook)}" fovy="{DETAIL_FOVY}"/>
    <camera name="check" mode="fixed" pos="{fmt(CHECK_POS)}" xyaxes="{look_xyaxes(CHECK_POS, CHECK_LOOK)}" fovy="{CHECK_FOVY}"/>
    {statics}
    {bodies}
  </worldbody>
</mujoco>"""


# ----------------------------------------------------------------------------- arm


class Arm:
    """IK on its own MjData, so planning never disturbs the simulation."""

    def __init__(self, m: mujoco.MjModel):
        self.m, self.d = m, mujoco.MjData(m)
        ids = [m.joint(f"joint{i}").id for i in range(1, 7)]
        self.qadr = np.array([m.jnt_qposadr[i] for i in ids])
        self.dadr = np.array([m.jnt_dofadr[i] for i in ids])
        self.lo, self.hi = m.jnt_range[ids, 0].copy(), m.jnt_range[ids, 1].copy()
        self.lo[1] += 0.02
        self.hi[2] -= 0.02
        self.lo[5] += 0.03
        self.hi[5] -= 0.03
        self.site = m.site("tcp").id
        self.jp = np.zeros((3, m.nv))
        self.jr = np.zeros((3, m.nv))

    def fk(self, q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        self.d.qpos[self.qadr] = q
        mujoco.mj_kinematics(self.m, self.d)
        return self.d.site_xpos[self.site].copy(), self.d.site_xmat[self.site].reshape(3, 3).copy()

    def ik(self, p: np.ndarray, R: np.ndarray, q0: np.ndarray, iters: int = 400) -> tuple[np.ndarray, float]:
        q = q0.copy()
        err = 1e9
        for _ in range(iters):
            self.d.qpos[self.qadr] = q
            mujoco.mj_kinematics(self.m, self.d)
            mujoco.mj_comPos(self.m, self.d)
            pc = self.d.site_xpos[self.site]
            Rc = self.d.site_xmat[self.site].reshape(3, 3)
            ep = p - pc
            er = 0.5 * sum(np.cross(Rc[:, i], R[:, i]) for i in range(3))
            # judge the orientation by the angle between the frames: er alone vanishes near a half turn too,
            # so a hand turned nearly upside down could pass for a solution
            ang = math.acos(min(1.0, max(-1.0, (float(np.trace(Rc.T @ R)) - 1) / 2)))
            err = float(np.linalg.norm(ep) + 0.1 * ang)
            if np.linalg.norm(ep) < 2e-4 and ang < 2e-3:
                break
            mujoco.mj_jacSite(self.m, self.d, self.jp, self.jr, self.site)
            J = np.vstack([self.jp[:, self.dadr], 0.3 * self.jr[:, self.dadr]])
            e = np.r_[ep, 0.3 * er]
            dq = J.T @ np.linalg.solve(J @ J.T + 1e-4 * np.eye(6), e)
            n = np.linalg.norm(dq)
            if n > 0.15:
                dq *= 0.15 / n
            q = np.clip(q + dq, self.lo, self.hi)
        return q, err


SEEDS = [np.array([0, 1.2, -1.4, 0, 0.9, 1.0]), np.array([0, 0.8, -1.0, 0, 0.4, 1.0]),
         np.array([0, 1.6, -1.8, 0, 1.1, 1.0]), np.array([0, 0.5, -0.6, 0, 0.2, 1.0]),
         np.array([0, 1.2, -1.4, 0, 0.9, 2.5]), np.array([0, 0.9, -1.9, 0, 1.0, 0.0]),
         np.array([0, 1.3, -1.2, 0, 0.6, 1.0]), np.array([0, 1.2, -1.6, 0, 0.0, 1.4]),
         np.array([0, 1.0, -1.3, 0, 0.3, 0.0])]


def solve(arm: Arm, p: np.ndarray, R: np.ndarray, q_prev: np.ndarray, flip: bool = True) -> np.ndarray:
    """IK with the gripper's 180-degree symmetry: pick the solution nearest q_prev."""
    best, best_cost = None, 1e9
    seeds = [q_prev.copy()]
    for sd in SEEDS:
        sd = sd.copy()
        sd[0] = math.atan2(p[1], p[0])
        seeds.append(sd)
    for Rk in ((R, R @ np.diag([-1, -1, 1.0])) if flip else (R,)):
        for s in seeds:
            q, err = arm.ik(p, Rk, s)
            if err > 1e-3:
                continue
            cost = float(np.sum(np.abs(q - q_prev) * np.array([1, 1, 1, 0.6, 0.6, 0.3])))
            if cost < best_cost:
                best, best_cost = q, cost
    if best is None:
        raise RuntimeError(f"IK failed for {p}")
    return best


# ----------------------------------------------------------------------------- simulation


class Sim:
    """Steps the physics as the plan is written: the arm's joints are driven exactly, and every
    free body moves under gravity, contact and (while held) its grasp weld."""

    def __init__(self, m: mujoco.MjModel, fps: int):
        self.m, self.d, self.fps = m, mujoco.MjData(m), fps
        self.arm = Arm(m)
        self.sub = int(round(1.0 / fps / m.opt.timestep))
        self.f7 = m.jnt_qposadr[m.joint("joint7").id]
        self.f8 = m.jnt_qposadr[m.joint("joint8").id]
        self.v7 = m.jnt_dofadr[m.joint("joint7").id]
        self.v8 = m.jnt_dofadr[m.joint("joint8").id]
        self.q = Q_START.copy()
        self.w = 0.05
        self.held: str | None = None
        self.frames: list[dict] = []
        self.keep = 1          # store every keep-th frame (time-lapse)
        self._n = 0
        self.ui = {"caption": "", "step": "", "count": 7, "stock": {}, "reorder": False,
                   "scan": None, "ff": 1, "screw": None}
        self.contacts: dict[str, float] = {}
        self.first: dict[str, str] = {}
        self.finger_geoms = {g for g in range(m.ngeom)
                             if m.geom_bodyid[g] in (m.body("link7").id, m.body("link8").id)}
        self.arm_bodies = {m.body(f"link{i}").id for i in range(1, 9)}
        bodies = {m.body(i).name for i in range(m.nbody)}
        self.screw_mocap = [m.body_mocapid[m.body(f"screw{k}").id] for k in range(4) if f"screw{k}" in bodies]
        self.step_frames: dict[str, int] = {}    # frames of arm time per step, time-lapsed ones included
        self.screw_pose = {k: (self.d.mocap_pos[i].copy(), np.eye(3)) for k, i in enumerate(self.screw_mocap)}
        self.screw_on_bit: int | None = None
        self.screw_in_plate: dict[int, tuple[np.ndarray, np.ndarray]] = {}
        self.flip = np.eye(3)
        self._set_arm(self.q, self.w, np.zeros(6), 0.0)
        mujoco.mj_forward(m, self.d)
        self.settle(0.3)

    # -- low level
    def _set_arm(self, q, w, dq, dw) -> None:
        d = self.d
        d.qpos[self.arm.qadr] = q
        d.qvel[self.arm.dadr] = dq
        d.qpos[self.f7], d.qpos[self.f8] = w / 2, -w / 2
        d.qvel[self.v7], d.qvel[self.v8] = dw / 2, -dw / 2

    def _contacts(self) -> None:
        m, d = self.m, self.d
        for i in range(d.ncon):
            c = d.contact[i]
            b1, b2 = m.geom_bodyid[c.geom1], m.geom_bodyid[c.geom2]
            arm1, arm2 = b1 in self.arm_bodies or b1 == m.body("link6").id, b2 in self.arm_bodies
            if not (arm1 or arm2):
                continue
            other = b2 if arm1 else b1
            g_arm = c.geom1 if arm1 else c.geom2
            oname = m.body(other).name or "world"
            if self.held and oname == self.held:
                continue
            if g_arm in self.finger_geoms and oname == getattr(self, "grasping", None):
                continue
            key = f"{m.geom(g_arm).name or m.body(m.geom_bodyid[g_arm]).name} / {oname}"
            if key not in self.contacts:
                self.first[key] = f"step {self.ui['step']}, t={self._n / self.fps:.1f} s"
            self.contacts[key] = max(self.contacts.get(key, 0.0), -c.dist)

    def _step_to(self, q1: np.ndarray, w1: float) -> None:
        """One frame of physics while the arm moves linearly from its current pose to q1."""
        q0, w0 = self.q.copy(), self.w
        dt = self.m.opt.timestep
        dq = (q1 - q0) / (self.sub * dt)
        dw = (w1 - w0) / (self.sub * dt)
        for k in range(self.sub):
            s = (k + 1) / self.sub
            self._set_arm(q0 + s * (q1 - q0), w0 + s * (w1 - w0), dq, dw)
            mujoco.mj_step(self.m, self.d)
            if k % 10 == 0:
                self._contacts()
        self.q, self.w = q1.copy(), w1
        self._set_arm(self.q, self.w, np.zeros(6), 0.0)
        self.step_frames[self.ui["step"]] = self.step_frames.get(self.ui["step"], 0) + 1
        self._move_screw()
        mujoco.mj_forward(self.m, self.d)
        self._n += 1
        if self._n % self.keep == 0:
            self.frames.append({"qpos": self.d.qpos.copy(), "mpos": self.d.mocap_pos.copy(),
                                "mquat": self.d.mocap_quat.copy(),
                                "ui": json.loads(json.dumps(self.ui))})

    def _move_screw(self) -> None:
        if not self.screw_mocap:
            return
        pp, pR = self.body_pose("plate")
        for k, (rp, rR) in self.screw_in_plate.items():
            i = self.screw_mocap[k]
            self.d.mocap_pos[i] = pp + pR @ rp
            self.d.mocap_quat[i] = mat2quat(pR @ rR)
        if self.screw_on_bit is None:
            return
        p, R = self.body_pose("ratchet")
        i = self.screw_mocap[self.screw_on_bit]
        self.d.mocap_pos[i] = p + R @ np.array([0, BIT_TIP - 0.0013, 0])
        self.d.mocap_quat[i] = mat2quat(R)

    def screw_home(self) -> None:
        """The screw on the bit is driven: it stays in the plate from now on."""
        k = self.screw_on_bit
        i = self.screw_mocap[k]
        pp, pR = self.body_pose("plate")
        self.screw_in_plate[k] = (pR.T @ (self.d.mocap_pos[i] - pp), pR.T @ quat2mat(self.d.mocap_quat[i]))
        self.screw_on_bit = None

    def n(self, dur: float) -> int:
        return max(1, int(round(dur * self.fps / SPEED)))

    def body_pose(self, name: str) -> tuple[np.ndarray, np.ndarray]:
        b = self.m.body(name).id
        return self.d.xpos[b].copy(), self.d.xmat[b].reshape(3, 3).copy()

    def tcp(self) -> tuple[np.ndarray, np.ndarray]:
        return self.arm.fk(self.q)

    def choose_grasp(self, name: str, gp: np.ndarray, gR: np.ndarray,
                     targets: list[tuple[np.ndarray, np.ndarray]], z_app: float = Z_SAFE,
                     approach_targets: bool = True) -> np.ndarray:
        """Of the two finger orientations that grasp a part at gp, return one from which the arm
        can also put the part at every target pose (p, R) with J6 inside its real range."""
        po, Ro = self.body_pose(name)
        why = []
        for F in (np.eye(3), np.diag([-1, -1, 1.0])):
            Rg = gR @ F
            rel_p, rel_R = Ro.T @ (gp - po), Ro.T @ Rg
            try:
                q = solve(self.arm, at(gp, z_app), Rg, self.q, flip=False)
                q = solve(self.arm, gp, Rg, q, flip=False)
                for p_t, R_t in targets:
                    tp, tR = p_t + R_t @ rel_p, R_t @ rel_R
                    if approach_targets:
                        q = solve(self.arm, at(tp, z_app), tR, q, flip=False)
                    q = solve(self.arm, tp, tR, q, flip=False)
                return Rg
            except RuntimeError as e:
                why.append(str(e))
        raise RuntimeError(f"no grasp of {name} reaches all its targets: {why}")

    def tcp_for(self, name: str, p_obj: np.ndarray, R_obj: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """The tcp pose that puts the held part at (p_obj, R_obj), so the gripper's 180-degree
        symmetry can't put it down the wrong way round."""
        pt, Rt = self.tcp()
        po, Ro = self.body_pose(name)
        return p_obj + R_obj @ (Ro.T @ (pt - po)), R_obj @ (Ro.T @ Rt)

    # -- motions
    def settle(self, dur: float) -> None:
        for _ in range(max(1, int(dur / self.m.opt.timestep))):
            self._set_arm(self.q, self.w, np.zeros(6), 0.0)
            mujoco.mj_step(self.m, self.d)

    def joint_to(self, q1: np.ndarray, dur: float) -> None:
        q0, n = self.q.copy(), self.n(dur)
        for i in range(1, n + 1):
            self._step_to(q0 + smooth(i / n) * (q1 - q0), self.w)

    def go(self, p: np.ndarray, R: np.ndarray, dur: float, flip: bool = True) -> None:
        self.joint_to(solve(self.arm, p, R, self.q, flip), dur)

    def line(self, p1: np.ndarray, R1: np.ndarray | None, dur: float) -> None:
        p0, R0 = self.tcp()
        R1 = R0 if R1 is None else R1
        n = self.n(dur)
        for i in range(1, n + 1):
            s = smooth(i / n)
            q, err = self.arm.ik(p0 + s * (p1 - p0), slerp_R(R0, R1, s), self.q)
            if err > 2e-3:
                raise RuntimeError(f"line IK error {err:.4f} at {p0 + s * (p1 - p0)}")
            self._step_to(q, self.w)

    def path(self, poses: list[tuple[np.ndarray, np.ndarray]]) -> None:
        """Follow tcp poses, one per frame (for the ratchet strokes)."""
        for p, R in poses:
            q, err = self.arm.ik(p, R, self.q)
            if err > 2e-3:
                raise RuntimeError(f"path IK error {err:.4f} at {p}")
            self._step_to(q, self.w)

    def grip(self, w: float, dur: float = 0.4) -> None:
        w0, n = self.w, self.n(dur)
        for i in range(1, n + 1):
            self._step_to(self.q, w0 + smooth(i / n) * (w - w0))

    def hold(self, dur: float) -> None:
        for _ in range(self.n(dur)):
            self._step_to(self.q, self.w)

    def _weld(self, name: str, body1: str, body2: str, on: bool) -> None:
        m, d = self.m, self.d
        e = m.equality(name).id
        if on:
            p1, R1 = self.body_pose(body1)
            p2, R2 = self.body_pose(body2)
            m.eq_data[e, 0:3] = 0.0
            m.eq_data[e, 3:6] = R1.T @ (p2 - p1)
            m.eq_data[e, 6:10] = mat2quat(R1.T @ R2)
            m.eq_data[e, 10] = 1.0
        d.eq_active[e] = 1 if on else 0

    def grasp(self, name: str, width: float, dur: float = 0.35) -> None:
        """Close on a part; the weld switches on only once both fingers touch it."""
        self.grasping = name
        self.grip(width - 0.0006, dur)
        touching = set()
        b = self.m.body(name).id
        for i in range(self.d.ncon):
            c = self.d.contact[i]
            for g, o in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                if g in self.finger_geoms and self.m.geom_bodyid[o] == b:
                    touching.add(self.m.geom_bodyid[g])
        if len(touching) < 2:
            raise RuntimeError(f"grasp of {name}: fingers touching {len(touching)}")
        self._weld(f"hold_{name}", "link6", name, True)
        self.held = name
        self.grasping = None

    def push(self, name: str) -> None:
        """The fingers' ends pressing down on a part: it moves with the hand until release()."""
        self._weld(f"hold_{name}", "link6", name, True)
        self.held = name

    def release(self, width: float, dur: float = 0.3) -> None:
        self._weld(f"hold_{self.held}", "link6", self.held, False)
        self.grasping = self.held
        self.held = None
        self.grip(width, dur)
        self.grasping = None


def at(p: np.ndarray, z: float) -> np.ndarray:
    return np.array([p[0], p[1], z])


# ----------------------------------------------------------------------------- plan


def ratchet_tcp(c: np.ndarray, th: float, flip: np.ndarray = np.eye(3)) -> tuple[np.ndarray, np.ndarray]:
    """tcp pose holding the ratchet whose head centre is at c, handle swung th about +y.
    flip is diag(-1, -1, 1) when the gripper holds the sleeve the other way round."""
    Rt = rot([0, 1, 0], th)
    return c + Rt @ np.array([0, 0, GRIP_Z]), Rt @ np.diag([-1, 1, -1.0]) @ flip


def plan(sim: Sim, detail_steps: tuple[int, ...] = (2, 3, 4, 5, 6)) -> Sim:
    def step(i, text):
        sim.ui["step"] = f"{i}/8"
        sim.ui["caption"] = text
        sim.ui["detail"] = i in detail_steps

    def rt(c, th):
        return ratchet_tcp(c, th, sim.flip)

    sim.ui["stock"] = {"Printed plates (tray)": [2, 0], "NEMA-11 steppers": [4, 2],
                       "M2.5 x 8 SHCS": [22, 20], "Printed saddles": [3, 1]}
    q_home = sim.q.copy()
    sim.hold(0.8)

    # 1. plate: tray -> nest, gripped by its motor wall
    step(1, "Print tray → printed nest: a mounting plate, gripped by its 6 mm motor wall")
    p, R = sim.body_pose("plate")
    g = p + R @ WALL_GRASP
    yaw = math.atan2(R[1, 1], R[0, 1])
    Rg = sim.choose_grasp("plate", g, topdown(yaw), [(plate_world(np.zeros(3)) + np.array([0, 0, 0.0015]), np.eye(3))])
    sim.grip(0.03, 0.3)
    sim.go(at(g, Z_SAFE), Rg, 1.8, flip=False)
    sim.line(g, None, 0.6)
    sim.grasp("plate", 0.006)
    sim.ui["stock"]["Printed plates (tray)"][0] = 1
    sim.line(at(g, Z_SAFE), None, 0.6)
    g2, R2 = sim.tcp_for("plate", plate_world(np.zeros(3)) + np.array([0, 0, 0.0015]), np.eye(3))
    sim.go(at(g2, Z_SAFE), R2, 1.8, flip=False)
    sim.line(g2, None, 0.6)
    sim.release(0.03, 0.35)
    sim.line(at(g2, Z_SAFE), None, 0.5)

    # 2. printed saddle onto the plate, beside the wall
    step(2, "Jig rack → plate: a printed saddle, to hold the stepper at the bore's height")
    SG = 0.029        # tcp above the saddle's base: fingertips 9 mm up, clear of the slab
    p, R = sim.body_pose("saddle")
    sg = p + np.array([0, 0, SG])
    pp, _ = sim.body_pose("plate")
    Rg = sim.choose_grasp("saddle", sg, topdown(0.0), [(pp + SADDLE_IN_PLATE + np.array([0, 0, 0.0008]), np.eye(3))], Z_LOW)
    sim.grip(0.045, 0.2)
    sim.go(at(sg, Z_LOW), Rg, 1.6, flip=False)
    sim.line(sg, None, 0.5)
    sim.grasp("saddle", 0.033)
    sim.ui["stock"]["Printed saddles"][0] = 2
    sim.line(at(sg, Z_LOW), None, 0.5)
    pp, _ = sim.body_pose("plate")
    s_fix, Rs = sim.tcp_for("saddle", pp + SADDLE_IN_PLATE + np.array([0, 0, 0.0008]), np.eye(3))
    sim.go(at(s_fix, Z_SAFE), Rs, 1.4, flip=False)
    sim.line(s_fix, None, 0.6)
    sim.release(0.045, 0.3)
    sim.line(at(s_fix, Z_SAFE), None, 0.4)

    # 3. NEMA-11 from its bin onto the saddle, slid forward into the bore
    step(3, "Motor bin → saddle: a NEMA-11 slid against the wall, its boss in the 22 mm bore")
    MG = 0.009        # tcp above the motor's centre: fingertips 3 mm above its underside
    p, R = sim.body_pose("motor")
    mg = p + np.array([0, 0, MG])
    pp, _ = sim.body_pose("plate")
    Rg = sim.choose_grasp("motor", mg, topdown(math.atan2(R[1, 0], R[0, 0])), [(pp + MOTOR_IN_PLATE_PH + np.array([0, 0.0045, 0.0003]), np.eye(3))])
    sim.grip(0.045, 0.2)
    sim.go(at(mg, Z_SAFE), Rg, 1.8, flip=False)
    sim.line(mg, None, 0.6)
    sim.grasp("motor", 0.028)
    sim.ui["stock"]["NEMA-11 steppers"][0] = 3
    sim.line(at(mg, Z_SAFE), None, 0.5)
    pp, _ = sim.body_pose("plate")
    m_fix, Rm = sim.tcp_for("motor", pp + MOTOR_IN_PLATE_PH + np.array([0, 0, 0.0003]), np.eye(3))
    sim.go(at(m_fix + np.array([0, 0.0045, 0]), Z_SAFE), Rm, 1.6, flip=False)
    sim.line(m_fix + np.array([0, 0.0045, 0.0]), None, 0.6)
    sim.line(m_fix + np.array([0, 0.0002, 0.0]), None, 0.6)
    sim.release(0.045, 0.3)
    sim.line(at(m_fix, Z_SAFE), None, 0.5)
    sim.hold(0.4)

    # 4. ratchet from its holster (either way round in the fingers; keep whichever J6 likes)
    step(4, "Holster → gripper: a bit ratchet with a 2 mm hex bit, in a printed keyed sleeve")
    p, R = sim.body_pose("ratchet")
    tp, tR = ratchet_tcp(p, 0.0)
    pp, _ = sim.body_pose("plate")
    need = []
    for k, (hx, hz) in enumerate(HOLES):
        c_in = pp + np.array([hx, WALL["y1"] - SCREW_L - SCREW_HEAD - BIT_TIP + 0.0013, hz])
        need += [(presenter_screws()[k] + np.array([0, -BIT_TIP + 0.0013, 0]), np.eye(3)),
                 (c_in, np.eye(3)), (c_in, rot([0, 1, 0], -STROKE))]
    Rg = sim.choose_grasp("ratchet", tp, tR, need, z_app=tp[2] + 0.015, approach_targets=False)
    sim.flip = tR.T @ Rg
    sim.grip(0.03, 0.2)
    sim.go(tp + np.array([0, 0, 0.015]), Rg, 1.8, flip=False)
    sim.line(rt(p, 0.0)[0], None, 0.5)
    sim.grasp("ratchet", 0.011)

    # 5. four M2.5 x 8 screws: pick each on the magnetic bit, push it through the wall, swing.
    # Every move with the ratchet is a straight line, along the plate's open -x side, so its
    # head never sweeps through the motor or the plate's gears.
    pp, _ = sim.body_pose("plate")
    combs = presenter_screws()
    x_out = pp[0] - 0.0545 - 0.012          # just outside the plate's -x edge
    h_move = 0.053                          # ratchet-head height between the comb and holster

    def head_to(c, dur):
        sim.line(rt(c, 0.0)[0], None, dur)

    hc, _ = sim.body_pose("ratchet")
    head_to(np.array([hc[0], hc[1], h_move]), 0.5)
    for k, (hx, hz) in enumerate(HOLES):
        step(5, "M2.5 × 8 through the wall into the motor. J6 never spins: the arm swings the "
                "ratchet 40° a stroke")
        sim.ui["screw"] = [k + 1, 0]
        c_pick = combs[k] + np.array([0, -BIT_TIP + 0.0013, 0])
        behind = c_pick - np.array([0, 0.008, 0])
        hc, _ = sim.body_pose("ratchet")
        head_to(np.array([behind[0], behind[1], max(hc[2], c_pick[2] + 0.012)]), 1.3 if k == 0 else 1.0)
        head_to(behind, 0.4)
        head_to(c_pick, 0.4)
        sim.screw_on_bit = k
        sim.ui["stock"]["M2.5 x 8 SHCS"][0] -= 1
        lift = c_pick + np.array([0, 0, 0.012])
        head_to(lift, 0.4)
        hole = pp + np.array([hx, WALL["y0"], hz])
        c_start = hole + np.array([0, -SCREW_L - SCREW_HEAD - 0.003 - BIT_TIP + 0.0013, 0])
        c_in = hole + np.array([0, WALL["y1"] - WALL["y0"] - SCREW_L - SCREW_HEAD - BIT_TIP + 0.0013, 0])
        head_to(np.array([x_out, c_start[1], lift[2]]), 1.0)
        head_to(np.array([x_out, c_start[1], c_start[2]]), 0.5)
        head_to(c_start, 0.6)
        head_to(c_in, 0.5)
        # strokes: back -40 deg (the pawl slips), then forward to 0 (drives the screw 40 deg)
        c = c_in.copy()
        for st in range(STROKES):
            sim.keep = 1 if (k == 0 and st < 3) else (6 if k == 0 else 10)
            sim.ui["ff"] = sim.keep
            n_back, n_fwd = sim.n(0.35), sim.n(0.45)
            sim.path([rt(c, -STROKE * smooth(i / n_back)) for i in range(1, n_back + 1)])
            adv = min(PITCH * STROKE / (2 * math.pi), ENGAGE - (c[1] - c_in[1]))
            fw = []
            for i in range(1, n_fwd + 1):
                s = smooth(i / n_fwd)
                fw.append(rt(c + np.array([0, adv * s, 0]), -STROKE * (1 - s)))
            sim.path(fw)
            c = c + np.array([0, adv, 0])
            sim.ui["screw"] = [k + 1, st + 1]
        sim.keep = 1
        sim.ui["ff"] = 1
        sim.screw_home()
        out = c - np.array([0, 0.006, 0])
        head_to(out, 0.4)
        head_to(np.array([x_out, out[1], out[2]]), 0.6)
        head_to(np.array([x_out, out[1], combs[min(k + 1, 3)][2] + 0.012]), 0.4)
    sim._weld("screwed", "plate", "motor", True)
    sim.ui["screw"] = None

    # 6. ratchet back, saddle out
    step(6, "Ratchet back in its holster; the saddle slides out from under the screwed motor")
    hp = np.array([RATCHET_HOLSTER[0], RATCHET_HOLSTER[1] + 0.0015, HOL_H + 0.0105])
    hc, _ = sim.body_pose("ratchet")
    head_to(np.array([hc[0], hc[1], h_move]), 0.4)
    head_to(np.array([hp[0], hp[1], h_move]), 1.4)
    head_to(hp, 0.5)
    tp, _ = rt(hp, 0.0)
    sim.release(0.03, 0.3)
    sim.line(tp + np.array([0, 0, 0.03]), None, 0.4)
    p, R = sim.body_pose("saddle")
    sg = p + np.array([0, 0, SG])
    Rg = sim.choose_grasp("saddle", sg, topdown(0.0), [(p + np.array([0, SADDLE_OUT, 0]), np.eye(3)),
                          (np.array([JIGS[0] + 0.008, JIGS[1] - 0.033, JIG_H + 0.0008]), np.eye(3))], Z_LOW)
    sim.grip(0.045, 0.2)
    sim.go(at(sg, Z_SAFE), Rg, 1.5, flip=False)
    sim.line(sg, None, 0.6)
    sim.grasp("saddle", 0.033)
    sim.line(sg + np.array([0, SADDLE_OUT, 0]), None, 0.8)
    sim.line(at(sg + np.array([0, SADDLE_OUT, 0]), Z_SAFE), None, 0.5)
    # back over the wall and down the plate's open -x side, so the saddle clears the motor
    sim.line(np.array([NEST[0] - 0.075, NEST[1] - 0.09, Z_SAFE]), None, 1.0)
    sim.line(np.array([NEST[0] - 0.075, NEST[1] - 0.09, Z_LOW]), None, 0.4)
    back, Rb = sim.tcp_for("saddle", np.array([JIGS[0] + 0.008, JIGS[1] - 0.033, JIG_H + 0.0008]), np.eye(3))
    sim.line(at(back, Z_LOW), Rb, 0.9)
    sim.line(back, None, 0.5)
    sim.release(0.045, 0.3)
    sim.ui["stock"]["Printed saddles"][0] = 3
    sim.line(at(back, Z_LOW), None, 0.4)

    # 7. sub-assembly to the outbox, carried by its motor (the plate hangs off its four screws)
    step(7, "Nest → outbox: sub-assembly done, carried by its motor")
    p, R = sim.body_pose("motor")
    mg2 = p + np.array([0, 0, MG])
    slot = OUT_SLOTS[OUT_TARGET]
    Rg = sim.choose_grasp("motor", mg2, topdown(math.atan2(R[1, 0], R[0, 0])), [(np.array([slot[0], slot[1], OUT_H + 0.0015])
                          + rotz(OUT_YAW) @ MOTOR_IN_PLATE_PH, rotz(OUT_YAW))])
    sim.go(at(mg2, Z_SAFE), Rg, 1.6, flip=False)
    sim.line(mg2, None, 0.6)
    sim.grasp("motor", 0.028)
    sim.line(at(mg2, Z_SAFE), None, 0.7)
    slot = OUT_SLOTS[OUT_TARGET]
    m_out, Ro = sim.tcp_for("motor", np.array([slot[0], slot[1], OUT_H + 0.0015])
                            + rotz(OUT_YAW) @ MOTOR_IN_PLATE_PH, rotz(OUT_YAW))
    sim.go(at(m_out, Z_SAFE), Ro, 2.6, flip=False)
    sim.line(m_out, None, 0.6)
    sim.release(0.045, 0.3)
    sim.ui["count"] = 8
    sim.line(at(m_out, Z_SAFE), None, 0.5)

    # 8. inventory scan of the tagged boxes
    step(8, "The wrist HQ camera reads each box's tag; a count under its reorder point becomes a draft order")
    for k in range(len(BOX_TH) - 1, -1, -1):
        th = BOX_TH[k]
        top = np.array([SCAN_R * math.cos(th), SCAN_R * math.sin(th), Z_SAFE - 0.005])
        sim.go(top, topdown(th + math.pi / 2), 0.9 if k < len(BOX_TH) - 1 else 1.6)
        sim.ui["scan"] = k
        if k == 1:
            sim.ui["reorder"] = True
        sim.hold(0.45)
        sim.ui["scan"] = None
    sim.joint_to(q_home, 1.8)
    sim.hold(2.5)
    return sim


def plan_dfa(sim: Sim, detail_steps: tuple[int, ...] = (2, 3), compare: float | None = None) -> Sim:
    """The same sub-assembly with the changed plate: plate into the nest, motor straight down into
    its cradle, clip pressed onto the wall, done. No saddle, no ratchet, no screws."""
    n_steps = 5

    def step(i, text):
        sim.ui["step"] = f"{i}/{n_steps}"
        sim.ui["caption"] = text
        sim.ui["detail"] = i in detail_steps

    sim.ui["stock"] = {"Printed plates (tray)": [2, 0], "NEMA-11s, pinions on": [4, 2],
                       "Printed motor clips": [4, 2]}
    q_home = sim.q.copy()
    sim.hold(0.8)

    # 1. plate: tray -> nest, gripped by the wall's +x arm (the slot has taken the middle)
    step(1, "Print tray → printed nest: a changed plate, gripped by its wall beside the new slot")
    p, R = sim.body_pose("plate")
    g = p + R @ WALL_GRASP_DFA
    yaw = math.atan2(R[1, 1], R[0, 1])
    Rn = rotz(NEST_YAW)
    seat = plate_world(np.zeros(3)) + np.array([0, 0, 0.0015])
    Rg = sim.choose_grasp("plate", g, topdown(yaw), [(seat, Rn)])
    sim.grip(0.03, 0.3)
    sim.go(at(g, Z_SAFE), Rg, 1.8, flip=False)
    sim.line(g, None, 0.6)
    sim.grasp("plate", 0.006)
    sim.ui["stock"]["Printed plates (tray)"][0] = 1
    sim.line(at(g, Z_SAFE), None, 0.6)
    g2, R2 = sim.tcp_for("plate", seat, Rn)
    sim.go(at(g2, Z_SAFE), R2, 1.8, flip=False)
    sim.line(g2, None, 0.6)
    sim.release(0.03, 0.35)
    sim.line(at(g2, Z_SAFE), None, 0.5)

    # 2. motor: bin -> straight down into the cradle, its boss down the slot
    step(2, "Motor bin → cradle: the NEMA-11, pinion on, goes straight down; its boss drops into the slot")
    p, R = sim.body_pose("motor")
    mg = p + np.array([0, 0, MG_DFA])
    pp, _ = sim.body_pose("plate")
    seat_m = pp + Rn @ MOTOR_IN_PLATE + np.array([0, 0, 0.0003])
    Rg = sim.choose_grasp("motor", mg, topdown(math.atan2(R[1, 0], R[0, 0])), [(seat_m, Rn)])
    sim.grip(0.040, 0.2)
    sim.go(at(mg, Z_SAFE), Rg, 1.8, flip=False)
    sim.line(mg, None, 0.6)
    sim.grasp("motor", MOTOR_W)
    sim.ui["stock"]["NEMA-11s, pinions on"][0] = 3
    sim.line(at(mg, Z_SAFE), None, 0.5)
    m_fix, Rm = sim.tcp_for("motor", seat_m, Rn)
    sim.go(at(m_fix, Z_SAFE), Rm, 1.6, flip=False)
    sim.line(m_fix + np.array([0, 0, 0.026]), None, 0.5)     # boss just above the lead-in
    sim.line(m_fix, None, 0.9)
    sim.release(0.040, 0.3)
    sim.line(at(m_fix, Z_SAFE), None, 0.5)
    sim.hold(0.3)

    # 3. clip: rack -> let go between the eased fingers just over the wall's top, where the lead-ins centre
    # it -> pressed on by the fingers' ends; its legs snap into the grooves
    step(3, "Clip rack → wall: a printed clip let go between the eased fingers, then pressed on")
    p, R = sim.body_pose("clip")
    cg = p + np.array([0, 0, CLIP_TCP])
    pp, _ = sim.body_pose("plate")
    seat_c = pp + Rn @ CLIP_ORIGIN + np.array([0, 0, 0.0002])
    Rg = sim.choose_grasp("clip", cg, topdown(CLIP_RACK_YAW + math.pi / 2), [(seat_c, Rn)])
    sim.grip(0.010, 0.2)
    sim.go(at(cg, Z_SAFE), Rg, 1.4, flip=False)
    sim.line(cg, None, 0.5)
    sim.grasp("clip", 0.006)
    sim.ui["stock"]["Printed motor clips"][0] = 3
    sim.line(at(cg, Z_SAFE), None, 0.5)
    c_fix, Rc = sim.tcp_for("clip", seat_c, Rn)
    up = lambda h: c_fix + np.array([0, 0, h])                     # noqa: E731
    sim.go(at(c_fix, Z_SAFE), Rc, 1.4, flip=False)
    # up(h) holds the clip h over seat_c, which is 0.2 mm over its seat (the top of its barbs' play)
    sim.line(up(LET_GO - 0.0002), None, 0.5)                       # its legs' ends 0.1 mm over the wall's top
    # the fingers ease open: it drops onto the chamfers, which centre it, and the fingers keep it upright
    # (clip_press.py); here a weld holds it where its barbs land
    sim.ui["caption"] = "Fingers eased open 0.5 mm a side: it drops onto the chamfers, which centre it, kept upright"
    sim._weld("snap", "plate", "clip", True)
    sim.release(0.006 + 2 * EASE, 0.25)
    e = sim.m.equality("snap").id
    rel0 = sim.m.eq_data[e, 3:6].copy()
    Rp = sim.body_pose("plate")[1]
    for k in range(1, 4):
        sim.m.eq_data[e, 3:6] = rel0 - Rp.T @ np.array([0, 0, (LET_GO - CLIP_REST) * (k / 3) ** 2])
        sim.hold(1 / sim.fps)
    sim.hold(0.2)
    # the fingers' ends down to 0.2 mm over its top, then press it home
    sim.line(up(CLIP_REST - 0.001), None, 0.3)
    sim._weld("snap", "plate", "clip", False)
    sim.push("clip")
    sim.ui["caption"] = "Pressed on by the fingers' ends, about 6 N: its legs spread 0.6 mm and snap into its grooves"
    sim.line(up(-0.0008), None, 1.1)
    sim._weld("snap", "plate", "clip", True)
    sim.ui["snap"] = True
    sim.hold(0.4)
    sim.release(0.010, 0.1)
    sim.line(at(c_fix, Z_SAFE), None, 0.5)
    sim.ui["snap"] = False

    # 4. sub-assembly to the outbox, carried by its motor: the clip and the rails hold the plate on
    step(4, "Nest → outbox: sub-assembly done, carried by its motor; the clip's tongue and the rails hold the plate")
    p, R = sim.body_pose("motor")
    mg2 = p + np.array([0, 0, MG_DFA])
    slot = OUT_SLOTS[OUT_TARGET]
    out_m = np.array([slot[0], slot[1], OUT_H + 0.0015]) + rotz(OUT_YAW) @ MOTOR_IN_PLATE
    Rg = sim.choose_grasp("motor", mg2, topdown(math.atan2(R[1, 0], R[0, 0])), [(out_m, rotz(OUT_YAW))])
    sim.grip(0.040, 0.2)
    sim.go(at(mg2, Z_SAFE), Rg, 1.6, flip=False)
    sim.line(mg2, None, 0.6)
    sim.grasp("motor", MOTOR_W)
    sim.line(at(mg2, Z_SAFE), None, 0.7)
    m_out, Ro = sim.tcp_for("motor", out_m, rotz(OUT_YAW))
    sim.go(at(m_out, Z_SAFE), Ro, 2.6, flip=False)
    sim.line(m_out, None, 0.6)
    sim.release(0.040, 0.3)
    sim.ui["count"] = 8
    sim.line(at(m_out, Z_SAFE), None, 0.5)

    # 5. inventory scan of the tagged boxes
    step(5, "The wrist HQ camera reads each box's tag; a count under its reorder point becomes a draft order")
    for k in range(len(BOX_TH) - 1, -1, -1):
        th = BOX_TH[k]
        top = np.array([SCAN_R * math.cos(th), SCAN_R * math.sin(th), SCAN_Z])
        sim.go(top, topdown(th + SCAN_TURN), 0.9 if k < len(BOX_TH) - 1 else 1.6)
        sim.ui["scan"] = k
        if k == 2:
            sim.ui["reorder"] = True
        sim.hold(0.45)
        sim.ui["scan"] = None
    sim.joint_to(q_home, 1.8)
    sim.hold(0.6)
    if compare is not None:
        sim.ui["caption"] = ""
        sim.ui["reorder"] = False
        sim.ui["card"] = [["The same sub-assembly, before and after the change"],
                          ["", "Now", "Changed"],
                          ["Parts", "plate, motor, 4 screws", "plate, motor, printed clip"],
                          ["Arm steps", "7", "4"],
                          ["Screws driven", f"4 x M2.5 x 8: {4 * STROKES} ratchet strokes", "none"],
                          ["Hand tools", "bit ratchet", "none"],
                          ["Printed fixtures", "nest, 3 saddles + rack, holster, sleeve, comb", "nest, clip rack"],
                          ["Arm time, at the plan's speeds", f"{compare:.0f} s", f"{cycle_time(sim, 4):.0f} s"]]
        sim.hold(5.5)
    return sim


def cycle_time(sim: Sim, last_step: int) -> float:
    """Arm time for the sub-assembly (steps 1..last_step) at the plan's speeds, time-lapse included."""
    n = sum(v for k, v in sim.step_frames.items() if k and int(k.split("/")[0]) <= last_step)
    return n * SPEED / sim.fps


def joint_ranges(sim: Sim) -> dict:
    """Each joint's range over every recorded frame of the plan, in the real arm's degrees (J6 + 64.3 when
    the real cell is in use), and the step where each extreme is."""
    m = sim.m
    adr = [m.jnt_qposadr[m.joint(f"joint{i}").id] for i in range(1, 7)]
    q = np.degrees(np.array([f["qpos"][adr] for f in sim.frames]))
    if REAL_CELL:
        q[:, 5] += math.degrees(J6_OFFSET)
    steps = [f["ui"]["step"] for f in sim.frames]
    return {f"J{i + 1}": [round(float(q[:, i].min()), 1), round(float(q[:, i].max()), 1),
                          steps[int(q[:, i].argmin())], steps[int(q[:, i].argmax())]] for i in range(6)}


def carry_check(sim: Sim, step: str = "4/5") -> dict:
    """How far the changed plate moves on its motor while the arm carries the sub-assembly by the motor
    (plan_dfa's step 4, to the outbox), over the recorded frames: how far the plate turns against the
    motor, and where the bore's centre (mid-wall) is against its seat on the motor."""
    m, d = sim.m, mujoco.MjData(sim.m)
    pb, mb = m.body("plate").id, m.body("motor").id
    b = np.array([BORE[0], (WALL["y0"] + WALL["y1"]) / 2, BORE[1]])
    seat = b - MOTOR_IN_PLATE                         # the bore's centre in the motor's frame, seated
    turn, off = [], []
    for f in sim.frames:
        if f["ui"]["step"] != step:
            continue
        d.qpos[:], d.mocap_pos[:], d.mocap_quat[:] = f["qpos"], f["mpos"], f["mquat"]
        mujoco.mj_kinematics(m, d)
        Rp, Rm = d.xmat[pb].reshape(3, 3), d.xmat[mb].reshape(3, 3)
        turn.append(math.degrees(math.acos(np.clip((np.trace(Rm.T @ Rp) - 1) / 2, -1.0, 1.0))))
        off.append(Rm.T @ (d.xpos[pb] + Rp @ b - d.xpos[mb]) - seat)
    off = np.array(off) * 1000
    return {"frames": len(turn), "most turned (deg)": round(max(turn), 2),
            "bore's centre, most off its seat (mm)": round(float(np.linalg.norm(off, axis=1).max()), 2),
            "bore's centre along the motor's axis, at the end (mm)": round(float(off[-1, 1]), 2)}


# ----------------------------------------------------------------------------- render

LABELS = {
    "Print tray (plates in)": ((TRAY[0] - 0.08, TRAY[1] - 0.07, 0.01), (-40, 44), "rm"),
    "NEMA-11 bin": ((MOTOR_BIN[0] - 0.045, MOTOR_BIN[1], 0.03), (-30, 36), "rm"),
    "Printed saddles": ((JIGS[0] + 0.03, JIGS[1] - 0.04, 0.01), (36, 30), "lm"),
    "Printed nest": ((NEST[0] + 0.06, NEST[1] - 0.06, 0.004), (40, 22), "lm"),
    "Screw comb": ((PRESENTER[0], PRESENTER[1] - 0.01, 0.02), (-40, 46), "rm"),
    "Bit ratchet": ((RATCHET_HOLSTER[0], RATCHET_HOLSTER[1], 0.05), (-46, -40), "rm"),
    "Tagged part boxes": ((BOX_R * math.cos(BOX_TH[2]), BOX_R * math.sin(BOX_TH[2]), 0.045), (-20, -70), "md"),
    "25 printed augers": ((AUGERS[0] + 0.0, AUGERS[1] - 0.09, 0.27), (-40, -30), "rm"),
}
LABELS_DFA = {k: v for k, v in LABELS.items() if k not in ("Printed saddles", "Screw comb", "Bit ratchet")}
LABELS_DFA["NEMA-11 bin (pinions on)"] = LABELS_DFA.pop("NEMA-11 bin")
LABELS_DFA["Printed clip rack"] = ((CLIP_RACK[0] + 0.02, CLIP_RACK[1] - 0.03, 0.02), (36, 30), "lm")
REORDER = {"current": ("M2.5 x 8 SHCS", 1), "dfa": ("M3 x 20 BHCS", 2)}   # the box that runs low, and its index


class Painter:
    def __init__(self, W: int, H: int, m: mujoco.MjModel, d: mujoco.MjData, design: str = "dfa"):
        self.W, self.H = W, H
        self.design = design
        self.labels = LABELS_DFA if design == "dfa" else LABELS
        cam = m.camera("main").id
        mujoco.mj_forward(m, d)
        self.cp = d.cam_xpos[cam].copy()
        self.cR = d.cam_xmat[cam].reshape(3, 3).copy()
        self.f = (H / 2) / math.tan(math.radians(m.cam_fovy[cam]) / 2)
        s = H / 540
        self.ft = ImageFont.truetype(FONT, int(13 * s))
        self.fc = ImageFont.truetype(FONT, int(16 * s))
        self.fb = ImageFont.truetype(FONT_B, int(17 * s))
        self.fs = ImageFont.truetype(FONT, int(12 * s))
        self.s = s

    def px(self, p) -> tuple[float, float]:
        pc = self.cR.T @ (np.asarray(p, float) - self.cp)
        return self.W / 2 + self.f * pc[0] / -pc[2], self.H / 2 - self.f * pc[1] / -pc[2]

    def chip(self, dr, xy, text, font, fill=(255, 255, 255, 215), ink=(25, 28, 33), pad=4, anchor="la"):
        bb = dr.multiline_textbbox(xy, text, font=font, anchor=anchor, spacing=2)
        dr.rounded_rectangle((bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad), radius=4, fill=fill)
        dr.multiline_text(xy, text, font=font, fill=ink, anchor=anchor, spacing=2)
        return bb

    def paint(self, img: Image.Image, ui: dict, inset: Image.Image | None) -> Image.Image:
        s = self.s
        im = img.convert("RGBA")
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(lay)
        for name, (p, (ox, oy), anc) in self.labels.items():
            x, y = self.px(p)
            tx, ty = x + ox * s, y + oy * s
            dr.line((x, y, tx, ty), fill=(40, 45, 55, 200), width=max(1, int(s)))
            dr.ellipse((x - 2.5 * s, y - 2.5 * s, x + 2.5 * s, y + 2.5 * s), fill=(40, 45, 55, 230))
            self.chip(dr, (tx, ty), name, self.ft, anchor=anc)
        lx, ly = 14 * s, 72 * s
        dr.rounded_rectangle((lx - 4 * s, ly - 4 * s, lx + 236 * s, ly + 40 * s), radius=4,
                             fill=(255, 255, 255, 215))
        for i, (col, txt) in enumerate([((64, 128, 230), "flange reach, 626 mm"),
                                        ((51, 166, 89), "top-down picks, r ≤ ~0.4 m, z ≤ 11 cm")]):
            yy = ly + 8 * s + i * 18 * s
            for k in range(3):
                dr.line((lx + k * 9 * s, yy, lx + k * 9 * s + 5 * s, yy), fill=col, width=max(2, int(2 * s)))
            dr.text((lx + 30 * s, yy), txt, font=self.fs, fill=(25, 28, 33), anchor="lm")
        ox_, oy_ = self.px((OUTBOX[0], OUTBOX[1], 0.07))
        self.chip(dr, (ox_ - 10 * s, oy_ - 18 * s), f"Outbox: {ui['count']} / 25 done", self.fb,
                  fill=(30, 90, 160, 225), ink=(255, 255, 255), anchor="rm")
        if ui["scan"] is not None:
            th = BOX_TH[ui["scan"]]
            t = np.r_[BOX_R * math.cos(th), BOX_R * math.sin(th), 0.043] + rotz(th) @ np.array([0.022, 0, 0])
            x, y = self.px(t)
            r = 13 * s
            dr.rectangle((x - r, y - r * 0.8, x + r, y + r * 0.8), outline=(0, 200, 90, 255), width=max(2, int(2 * s)))
            nm = BOX_NAMES[ui["scan"]].replace("\n", " ")
            self.chip(dr, (x, y - r - 6 * s), f"tag read: {nm}", self.ft, fill=(0, 140, 70, 230),
                      ink=(255, 255, 255), anchor="md")
        title = ("PiPER prototyping cell: changed plate, no screws (MuJoCo physics)" if self.design == "dfa"
                 else "PiPER prototyping cell: concept (MuJoCo physics)")
        self.chip(dr, (14 * s, 12 * s), title, self.fb, fill=(20, 24, 30, 215), ink=(255, 255, 255))
        n_steps = 5 if self.design == "dfa" else 8
        self.chip(dr, (14 * s, 40 * s), f"Job: powder doser 8 of 25   ·   step {ui['step'] or f'0/{n_steps}'}",
                  self.fc, fill=(255, 255, 255, 220))
        if ui.get("snap"):
            x, y = self.px(plate_world(CLIP_ORIGIN))
            self.chip(dr, (x + 48 * s, y + 10 * s), "snap", self.fb, fill=(0, 140, 70, 235), ink=(255, 255, 255), anchor="lm")
        x0, y0 = self.W - 14 * s, 12 * s
        rows = [(f"{k}: {have}  (reorder at {at_})", have <= at_) for k, (have, at_) in ui["stock"].items()]
        head = "Stock (bin counts)"
        bbw = max(dr.textlength(r[0], font=self.ft) for r in rows + [(head, 0)])
        h = (len(rows) + 1) * 17 * s + 10 * s
        dr.rounded_rectangle((x0 - bbw - 12 * s, y0, x0, y0 + h), radius=5, fill=(255, 255, 255, 225))
        dr.text((x0 - bbw - 6 * s, y0 + 5 * s), head, font=self.ft, fill=(90, 95, 105))
        for i, (t, low) in enumerate(rows):
            dr.text((x0 - bbw - 6 * s, y0 + 5 * s + 17 * s * (i + 1)), t, font=self.ft,
                    fill=(200, 40, 30) if low else (25, 28, 33))
        if ui["reorder"]:
            card = ("Reorder draft, for a person to submit\n"
                    f"{REORDER[self.design][0]}: 18 left, reorder point 20\n"
                    "17 dosers to go x 4 each = 68 needed\n"
                    "Line drafted from the BOM's part, link, price")
            self.chip(dr, (x0, y0 + h + 12 * s), card, self.fs, fill=(255, 244, 214, 240),
                      ink=(90, 50, 0), pad=6, anchor="ra")
        cap = ui["caption"]
        if cap:
            bb = dr.textbbox((0, 0), cap, font=self.fc)
            w = bb[2] - bb[0]
            y = self.H - 30 * s
            dr.rounded_rectangle((self.W / 2 - w / 2 - 12 * s, y - 14 * s, self.W / 2 + w / 2 + 12 * s,
                                  y + 14 * s), radius=6, fill=(20, 24, 30, 220))
            dr.text((self.W / 2, y), cap, font=self.fc, fill=(255, 255, 255), anchor="mm")
        if ui.get("card"):
            self.card(dr, ui["card"])
        out = Image.alpha_composite(im, lay)
        if inset is not None:
            iw, ih = inset.size
            x1, y1 = int(14 * s), int(124 * s)     # over the outbox, which these steps don't use
            frame = Image.new("RGBA", (iw + 6, ih + 6), (20, 24, 30, 255))
            out.alpha_composite(frame, (x1 - 3, y1 - 3))
            out.paste(inset.convert("RGBA"), (x1, y1))
            d2 = ImageDraw.Draw(out)
            txt = "Close-up of the nest"
            if ui.get("screw"):
                k, st = ui["screw"]
                txt = f"Screw {k}/4, stroke {st}/{STROKES}" + (f"   ▶▶ ×{ui['ff']}" if ui["ff"] > 1 else "")
            self.chip(d2, (x1 + 6 * s, y1 + 6 * s), txt, self.ft, fill=(20, 24, 30, 210), ink=(255, 255, 255))
        return out.convert("RGB")


    def card(self, dr, rows: list[list[str]]) -> None:
        """The closing comparison: a title, then rows of (what, now, changed)."""
        s = self.s
        head, rows = rows[0], rows[1:]
        cw = [max(dr.textlength(r[i], font=self.ft) for r in rows) + 18 * s for i in range(3)]
        w = sum(cw) + 24 * s
        rh = 21 * s
        h = 44 * s + rh * len(rows) + 10 * s
        x0, y0 = self.W / 2 - w / 2, self.H / 2 - h / 2 - 20 * s
        dr.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=8, fill=(255, 255, 255, 240),
                             outline=(20, 24, 30, 255), width=max(1, int(s)))
        dr.text((x0 + 12 * s, y0 + 10 * s), head[0], font=self.fb, fill=(25, 28, 33))
        for i, r in enumerate(rows):
            y = y0 + 44 * s + rh * i
            if i == 0:
                dr.line((x0 + 12 * s, y + rh - 3 * s, x0 + w - 12 * s, y + rh - 3 * s), fill=(150, 155, 165, 255),
                        width=max(1, int(s)))
            x = x0 + 12 * s
            for j, t in enumerate(r):
                ink = (25, 28, 33) if j == 0 or i == 0 else ((160, 60, 30) if j == 1 else (0, 120, 60))
                dr.text((x, y), t, font=self.fb if i == 0 else self.ft, fill=ink)
                x += cw[j]


def save_gif(frames: list[Image.Image], out: str, fps: int, lossy: int) -> None:
    W, H = frames[0].size
    sample = Image.new("RGB", (W, H * 6))
    for k, i in enumerate(np.linspace(0, len(frames) - 1, 6).astype(int)):
        sample.paste(frames[i], (0, H * k))
    pal = sample.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    raw = pathlib.Path(out).with_suffix(".raw.gif")
    q[0].save(raw, save_all=True, append_images=q[1:], duration=int(1000 / fps), loop=0)
    if shutil.which("gifsicle"):
        cmd = ["gifsicle", "-O3", "--no-comments", str(raw), "-o", out]
        if lossy:
            cmd.insert(2, f"--lossy={lossy}")
        subprocess.run(cmd, check=True)
        raw.unlink()
    else:
        raw.rename(out)
    print("wrote", out, f"{os.path.getsize(out) / 1e6:.1f} MB")


def build(model_dir: pathlib.Path, design: str = "dfa") -> mujoco.MjModel:
    mount = json.loads((model_dir / "assets" / "mount_parts.json").read_text())
    (model_dir / f"cell_{design}.xml").write_text(scene_xml(model_dir, mount, design))
    return mujoco.MjModel.from_xml_path(str(model_dir / f"cell_{design}.xml"))


# ----------------------------------------------------------------------------- tipping check


def tip_check(m: mujoco.MjModel, out: str, W: int = 480, H: int = 360, fps: int = 20) -> dict:
    """Put the plate in its nest and the NEMA-11 against the wall, boss in the bore, and let go:
    once with nothing under it and once on the printed saddle."""
    results, panels = {}, []
    cam_pos, look = np.array([0.43, 0.20, 0.13]), np.array([0.30, 0.045, 0.03])
    for with_saddle in (False, True):
        d = mujoco.MjData(m)
        arm = Arm(m)
        d.qpos[arm.qadr] = np.array([0, 1.3, -1.2, 0, 0.6, 1.0])
        o = np.r_[NEST, NEST_H + 0.0001]

        def place(name, p, R=np.eye(3)):
            j = m.body(name).jntadr[0]
            a = m.jnt_qposadr[j]
            d.qpos[a:a + 3] = p
            d.qpos[a + 3:a + 7] = mat2quat(R)

        place("plate", o)
        place("motor", o + MOTOR_IN_PLATE_PH + np.array([0, 0.0002, 0.0002]))
        place("saddle", o + SADDLE_IN_PLATE + np.array([0, 0, 0.0001]) if with_saddle else
              np.array([JIGS[0] + 0.008, JIGS[1] - 0.033, JIG_H + 0.0001]))
        mujoco.mj_forward(m, d)
        r = mujoco.Renderer(m, H, W)
        cam = mujoco.MjvCamera()
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        cam.lookat[:] = look
        v = cam_pos - look
        cam.distance = float(np.linalg.norm(v))
        cam.azimuth = math.degrees(math.atan2(v[1], v[0]))
        cam.elevation = -math.degrees(math.asin(v[2] / cam.distance))
        b = m.body("motor").id
        p0, R0 = d.xpos[b].copy(), d.xmat[b].reshape(3, 3).copy()
        imgs = []
        for i in range(int(2.0 * fps)):
            for _ in range(int(1 / fps / m.opt.timestep)):
                mujoco.mj_step(m, d)
            r.update_scene(d, camera=cam)
            imgs.append(Image.fromarray(r.render()))
        p1, R1 = d.xpos[b].copy(), d.xmat[b].reshape(3, 3)
        tilt = math.degrees(math.acos(np.clip(np.dot(R0[:, 1], R1[:, 1]), -1, 1)))
        key = "on the printed saddle" if with_saddle else "nothing under it"
        results[key] = {"drop_mm": round(1000 * (p0[2] - p1[2]), 1), "tilt_deg": round(tilt, 1),
                        "moved_mm": round(1000 * float(np.linalg.norm(p1 - p0)), 1)}
        panels.append((key, imgs))
        r.close()
    font = ImageFont.truetype(FONT_B, 17)
    font2 = ImageFont.truetype(FONT, 14)
    frames = []
    for i in range(len(panels[0][1])):
        canvas = Image.new("RGB", (2 * W + 6, H), (20, 24, 30))
        for k, (key, imgs) in enumerate(panels):
            im = imgs[i].copy()
            dr = ImageDraw.Draw(im)
            title = "No support: released at the wall" if k == 0 else "On the printed saddle"
            dr.rounded_rectangle((8, 8, 8 + dr.textlength(title, font=font) + 12, 36), radius=5, fill=(20, 24, 30))
            dr.text((14, 12), title, font=font, fill=(255, 255, 255))
            res = results[key]
            t = f"t = {i / fps:.2f} s"
            if i == len(panels[0][1]) - 1 or i > fps:
                t += f"   motor dropped {res['drop_mm']} mm, tilted {res['tilt_deg']}°"
            dr.rounded_rectangle((8, H - 34, 8 + dr.textlength(t, font=font2) + 12, H - 8), radius=5, fill=(255, 255, 255))
            dr.text((14, H - 30), t, font=font2, fill=(25, 28, 33))
            canvas.paste(im, (k * (W + 6), 0))
        frames.append(canvas)
    frames += [frames[-1]] * fps
    save_gif(frames, out, fps, 30)
    return results


GEAR_T = 0.10                      # N m: the 11HS18-0674S's holding torque, the most the pinion can pass
GEAR_FT = GEAR_T / 0.010           # tangential tooth load at the 20T pinion's 10 mm pitch radius
GEAR_FR = GEAR_FT * math.tan(math.radians(20))   # and the separating load, 20-degree teeth
TILT = math.radians(30)


def free_cam(lookat, pos) -> tuple[mujoco.MjvCamera, np.ndarray, np.ndarray]:
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = lookat
    v = np.asarray(pos, float) - np.asarray(lookat, float)
    cam.distance = float(np.linalg.norm(v))
    cam.azimuth = math.degrees(math.atan2(v[1], v[0])) + 180
    cam.elevation = -math.degrees(math.asin(v[2] / cam.distance))
    f = -v / np.linalg.norm(v)
    right = np.cross(f, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    return cam, np.asarray(pos, float), np.column_stack([right, np.cross(right, f), -f])


def check_model(model_dir: pathlib.Path, clip: bool, o: np.ndarray, Rp: np.ndarray) -> mujoco.MjModel:
    """A small model for the stability check: the changed plate fixed in space as the doser holds it
    (through its tilt gears), with the clip as part of it once it has snapped on, and a free motor.
    The clip sits at the top of its barbs' play in their grooves, the worst case for the motor."""
    q = fmt(mat2quat(Rp))
    seat = o + Rp @ (MOTOR_IN_PLATE + np.array([0, 0, 0.0003]))     # released 0.3 mm up, as the arm does
    ixx = MOTOR_MASS / 12 * (MOTOR_L ** 2 + MOTOR_W ** 2)
    iyy = MOTOR_MASS / 12 * 2 * MOTOR_W ** 2
    xml = f"""<mujoco model="stability_check">
  <compiler angle="radian" meshdir="assets"/>
  <option timestep="0.0005" integrator="implicitfast" cone="elliptic" impratio="10" noslip_iterations="2"/>
  <visual><global offwidth="1280" offheight="720"/><quality shadowsize="4096" offsamples="8"/>
    <headlight ambient="0.42 0.42 0.42" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/></visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.97 0.97 0.98" rgb2="0.86 0.88 0.91" width="64" height="384"/>
    <mesh name="doser_plate" file="mounting-plate-dfa.stl" scale="0.001 0.001 0.001"/>
    <mesh name="clip" file="motor-clip.stl" scale="0.001 0.001 0.001"/>
    {"".join(f'<mesh name="{n}" file="{n}.stl"/>' for n in list(MOTOR_MESHES) + ["pinion"])}
  </asset>
  <worldbody>
    <light pos="0.6 -0.5 2.2" dir="-0.25 0.2 -1" directional="true" castshadow="true" diffuse="0.55 0.55 0.55"/>
    <geom type="box" pos="0.3 0 -0.02" size="0.3 0.3 0.02" rgba="0.87 0.81 0.71 1" {VIS}/>
    <body name="plate" pos="{fmt(o)}" quat="{q}">
      <geom type="mesh" mesh="doser_plate" rgba="0.93 0.45 0.12 1" {VIS}/>
      {plate_geoms(FIX, "dfa")}
      {clip_geoms(FIX, CLIP_ORIGIN + np.array([0, 0, BARB_PLAY])) if clip else ""}
    </body>
    <body name="motor" pos="{fmt(seat)}" quat="{q}"><freejoint/>
      <inertial pos="0 -0.002 0" mass="{MOTOR_MASS}" diaginertia="{ixx:.3g} {iyy:.3g} {ixx:.3g}"/>
      {motor_geoms(OBJ, pinion=True)}
    </body>
  </worldbody>
</mujoco>"""
    path = model_dir / "stability_check.xml"
    path.write_text(xml)
    return mujoco.MjModel.from_xml_path(str(path))


def stability_check(model_dir: pathlib.Path, out: str, W: int = 420, H: int = 330, fps: int = 20) -> dict:
    """The motor in the changed plate's cradle after the arm lets go, the plate held as the doser holds
    it: with no clip, level; with no clip and the auger gear's worst load on the pinion (the motor's
    holding torque: 10 N up and 3.6 N away from the gear, at the teeth); and with the clip on, the same
    load, and the doser tilted 30 degrees, motor end down, so the motor leans on its stop.
    The load stays on while the teeth still mesh: it fades out as the gears' centre distance grows from
    1.25 mm to 2 mm, module 1's working depth. Rising alone doesn't unmesh them: with the line of
    centres level, a pinion that rises beside the gear barely changes the centre distance at first."""
    cases = [("No clip, level", False, False, 0.0),
             ("No clip, gear load on the pinion", False, True, 0.0),
             ("Clip on, gear load, tilted 30°", True, True, TILT)]
    results, panels = {}, []
    mesh_pt = np.array([BORE[0] + 0.010, WALL["y1"] - SHAFT_L + PINION_W / 2, BORE[1]])   # plate frame
    for title, clip, load, tilt in cases:
        Rp = rot([1, 0, 0], -tilt)                     # the motor's end (+y) goes down
        o = np.array([0.33, 0.0, 0.004 + (0.045 if tilt else 0.0)])
        m = check_model(model_dir, clip, o, Rp)
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        b = m.body("motor").id
        p_seat, R_seat = d.xpos[b].copy() - Rp @ np.array([0, 0, 0.0003]), d.xmat[b].reshape(3, 3).copy()
        lookat = o + Rp @ np.array([-0.028, 0.035, 0.034])
        cam, cp, cR = free_cam(lookat, lookat + Rp @ np.array([0.115, -0.085, 0.072]))   # tilts with the plate
        r = mujoco.Renderer(m, H, W)
        imgs, worst, worst_apart = [], [0.0, 0.0], 0.0
        sub = int(round(1 / fps / m.opt.timestep))
        pin_c = np.array([BORE[0], mesh_pt[1], BORE[1]]) - MOTOR_IN_PLATE       # the pinion's centre, motor frame
        c_seat = p_seat + R_seat @ pin_c                                         # ... with the motor seated
        for i in range(int(2.5 * fps)):
            for _ in range(sub):
                pt = d.xpos[b] + d.xmat[b].reshape(3, 3) @ (mesh_pt - MOTOR_IN_PLATE)
                dc = Rp.T @ (d.xpos[b] + d.xmat[b].reshape(3, 3) @ pin_c - c_seat)
                apart = math.hypot(abs(BORE[0]) - dc[0], dc[2]) - abs(BORE[0])   # centre distance grown by
                worst_apart = max(worst_apart, apart)
                mesh = min(1.0, max(0.0, (2.0e-3 - apart) / 0.75e-3))
                s_ = min(1.0, max(0.0, (d.time - 0.3) / 0.4)) if load else 0.0
                F = Rp @ np.array([-GEAR_FR, 0, GEAR_FT]) * s_ * mesh
                d.xfrc_applied[b, :3] = F
                d.xfrc_applied[b, 3:] = np.cross(pt - d.xipos[b], F)
                mujoco.mj_step(m, d)
            dp = Rp.T @ (d.xpos[b] - p_seat)
            ang = math.degrees(math.acos(np.clip((np.trace(R_seat.T @ d.xmat[b].reshape(3, 3)) - 1) / 2, -1, 1)))
            worst = [max(worst[0], 1000 * float(np.linalg.norm(dp))), max(worst[1], ang)]
            r.update_scene(d, camera=cam)
            imgs.append((Image.fromarray(r.render()), dp, ang, s_ * mesh, pt.copy()))
        r.close()
        Rm = d.xmat[b].reshape(3, 3)
        pin = Rp.T @ (d.xpos[b] + Rm @ (mesh_pt - MOTOR_IN_PLATE) - p_seat - R_seat @ (mesh_pt - MOTOR_IN_PLATE))
        cen = Rp.T @ (d.xpos[b] + Rm @ pin_c - c_seat)
        a32 = abs(BORE[0])                     # the gears' centre distance, 32 mm
        results[title] = {"pinion_teeth_moved_mm_xyz_plate_frame": [round(1000 * float(v), 2) for v in pin],
                          "pinion_centre_moved_mm_xyz_plate_frame": [round(1000 * float(v), 2) for v in cen],
                          "centre_distance_change_mm": round(1000 * (math.hypot(a32 - cen[0], cen[2]) - a32), 3),
                          "worst_centre_distance_change_mm": round(1000 * worst_apart, 3),
                          "moved_mm": round(1000 * float(np.linalg.norm(dp)), 2),
                          "moved_mm_xyz_plate_frame": [round(1000 * float(v), 2) for v in dp],
                          "turned_deg": round(ang, 2), "worst_moved_mm": round(worst[0], 2),
                          "worst_turned_deg": round(worst[1], 2)}
        moved = 1000 * float(np.linalg.norm(dp))
        apart = results[title]["centre_distance_change_mm"]
        if not load:
            verdict, ok = ("stays on its rails", True) if moved < 0.2 else (f"moved {moved:.1f} mm", False)
        elif worst_apart > 1.25e-3:          # the load began to fade: under 0.75 mm of the teeth's 2 mm left
            verdict, ok = f"teeth skip: gears {apart:.1f} mm further apart", False
        else:
            verdict, ok = f"in mesh: gears {apart:.2f} mm further apart", True
        results[title]["verdict"], results[title]["ok"] = verdict, ok
        panels.append((title, imgs, cp, cR, m.vis.global_.fovy, Rp))
    font = ImageFont.truetype(FONT_B, 16)
    font2 = ImageFont.truetype(FONT, 13)
    font3 = ImageFont.truetype(FONT_B, 14)
    frames = []
    for i in range(len(panels[0][1])):
        canvas = Image.new("RGB", (3 * W + 12, H), (20, 24, 30))
        for k, (title, imgs, cp, cR, fovy, Rp) in enumerate(panels):
            im, dp, ang, s_, pt = imgs[i]
            im = im.copy()
            dr = ImageDraw.Draw(im)
            f = (H / 2) / math.tan(math.radians(fovy) / 2)

            def px(p):
                c = cR.T @ (np.asarray(p) - cp)
                return W / 2 + f * c[0] / -c[2], H / 2 - f * c[1] / -c[2]

            if s_ > 0.02:
                for vec, lab in ((Rp @ np.array([0, 0, 1.0]), f"{GEAR_FT * s_:.0f} N"),
                                 (Rp @ np.array([-1.0, 0, 0]), f"{GEAR_FR * s_:.1f} N")):
                    a_, b_ = px(pt), px(pt + 0.024 * vec * (0.4 + 0.6 * s_))
                    dr.line((a_, b_), fill=(220, 40, 30), width=3)
                    ux, uy = b_[0] - a_[0], b_[1] - a_[1]
                    n = math.hypot(ux, uy) or 1
                    ux, uy = ux / n, uy / n
                    dr.polygon([b_, (b_[0] - 9 * ux + 5 * uy, b_[1] - 9 * uy - 5 * ux),
                                (b_[0] - 9 * ux - 5 * uy, b_[1] - 9 * uy + 5 * ux)], fill=(220, 40, 30))
                    dr.text((b_[0] + 4, b_[1] - 16), lab, font=font2, fill=(200, 30, 20))
            dr.rounded_rectangle((6, 6, 6 + dr.textlength(title, font=font) + 12, 32), radius=5, fill=(20, 24, 30))
            dr.text((12, 10), title, font=font, fill=(255, 255, 255))
            t = f"t = {i / fps:.2f} s   motor moved {1000 * np.linalg.norm(dp):.1f} mm, turned {ang:.1f}°"
            dr.rounded_rectangle((6, H - 30, 6 + dr.textlength(t, font=font2) + 12, H - 6), radius=5, fill=(255, 255, 255))
            dr.text((12, H - 26), t, font=font2, fill=(25, 28, 33))
            if i >= fps:
                v, ok = results[title]["verdict"], results[title]["ok"]
                dr.rounded_rectangle((6, H - 58, 6 + dr.textlength(v, font=font3) + 12, H - 35), radius=5,
                                     fill=(0, 130, 70) if ok else (190, 40, 30))
                dr.text((12, H - 55), v, font=font3, fill=(255, 255, 255))
            canvas.paste(im, (k * (W + 6), 0))
        frames.append(canvas)
    frames += [frames[-1]] * fps
    save_gif(frames, out, fps, 30)
    pathlib.Path(out).with_suffix(".json").write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n")
    return results


# ----------------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", choices=("dfa", "current"), default="dfa",
                    help="dfa: the changed plate (slot, rails, clip; default); current: powder-doser's plate, 4 screws")
    ap.add_argument("--out", default="station_concept.gif")
    ap.add_argument("--fps", type=int, default=10)
    ap.add_argument("--width", type=int, default=768)
    ap.add_argument("--height", type=int, default=432)
    ap.add_argument("--preview", default="", help="comma-separated frame numbers to save as PNGs")
    ap.add_argument("--lossy", type=int, default=60, help="gifsicle --lossy level (0 = off)")
    ap.add_argument("--tip-check", default="", help="current: also write the tipping check GIF here")
    ap.add_argument("--stability-check", default="", help="dfa: also write the motor stability check GIF here")
    ap.add_argument("--no-compare", action="store_true",
                    help="dfa: don't simulate the current design for the closing comparison")
    ap.add_argument("--real-cell", action="store_true",
                    help="dfa: lay the cell out inside the real arm's J1 and J6 windows (use_real_cell; work in "
                         "progress, its plan doesn't finish yet)")
    a = ap.parse_args()

    model_dir = fetch_assets()
    if a.design == "current":
        m = build(model_dir, "current")
        if a.tip_check:
            print(json.dumps(tip_check(m, a.tip_check), indent=1))
            m = build(model_dir, "current")
        sim = plan(Sim(m, a.fps))
        names, last = ("plate", "motor", "saddle", "ratchet"), 7
    else:
        compare = None
        if not a.no_compare:
            ref = plan(Sim(build(model_dir, "current"), a.fps))
            compare = cycle_time(ref, 7)
            print(f"current design: sub-assembly arm time {compare:.1f} s;",
                  {k: round(v * SPEED / a.fps, 1) for k, v in ref.step_frames.items()})
        if a.stability_check:
            print(json.dumps(stability_check(model_dir, a.stability_check), indent=1))
        if a.real_cell:
            use_real_cell()
            print(f"real cell: the nest turned {math.degrees(NEST_YAW):.2f} deg, its grasps at least "
                  f"{NEST_MARGIN:.1f} deg inside the J6 window")
        m = build(model_dir, "dfa")
        sim = plan_dfa(Sim(m, a.fps), compare=compare)
        names, last = ("plate", "motor", "clip"), 4
    print(f"{len(sim.frames)} frames, {len(sim.frames) / a.fps:.1f} s; sub-assembly arm time "
          f"{cycle_time(sim, last):.1f} s;", {k: round(v * SPEED / a.fps, 1) for k, v in sim.step_frames.items()})
    final = {k: [round(float(v), 4) for v in sim.body_pose(k)[0]] for k in names}
    print("final positions:", json.dumps(final))
    if a.design == "dfa":
        print("the plate on its motor, carried to the outbox:", json.dumps(carry_check(sim)))
        print("joint ranges over the plan (deg, the arm's own J6):", json.dumps(joint_ranges(sim)))
    print("arm and camera-mount contacts (max penetration, mm):",
          json.dumps({k: round(v * 1000, 2) for k, v in sorted(sim.contacts.items())}, indent=1))

    d = mujoco.MjData(m)
    r = mujoco.Renderer(m, a.height, a.width)
    iw, ih = int(a.width * 0.36), int(a.height * 0.36)
    ri = mujoco.Renderer(m, ih, iw)
    painter = Painter(a.width, a.height, m, d, a.design)
    want = [int(x) for x in a.preview.split(",") if x] or range(len(sim.frames))
    frames = []
    for i in want:
        fr = sim.frames[min(i, len(sim.frames) - 1)]
        d.qpos[:] = fr["qpos"]
        d.mocap_pos[:] = fr["mpos"]
        d.mocap_quat[:] = fr["mquat"]
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera="main")
        inset = None
        if fr["ui"].get("detail"):
            ri.update_scene(d, camera="detail")
            inset = Image.fromarray(ri.render())
        img = painter.paint(Image.fromarray(r.render()), fr["ui"], inset)
        if a.preview:
            out = pathlib.Path(a.out).with_name(f"preview_{i:04d}.png")
            img.save(out)
            print("wrote", out)
        else:
            frames.append(img)
            if i % 100 == 0:
                print("frame", i, flush=True)
    if not a.preview:
        save_gif(frames, a.out, a.fps, a.lossy)


if __name__ == "__main__":
    main()
