#!/usr/bin/env python3
"""From a bare table to a short powder doser on one A1 mini: the PiPER cell built from scratch (#94).

A MuJoCo animation of the whole sequence, in the order a lab would do it:

1. The cell's one-time fixtures print on the A1 mini, one plate at a time: the table grid's tiles
   (table_grid.py), two datum bins, the nest, a second nest that serves as the print tray, the clip
   rack and a motor bin (new here). A person screws the tiles to the table and drops each fixture into
   the grid. The arm then finds the grid by closing its fingers on the two datum posts.
2. One short doser's parts print on the same A1 mini: the changed plate and the motor clip
   (doser_dfa.py), and the #193 doser's other printed parts, with the auger and the back stand bracket
   75 mm shorter and the Base in two halves so that every part fits the A1 mini (short_doser.py).
   A person takes each print off, snaps off its supports, presses the 20T pinion onto a NEMA-11, and
   loads the tray, the clip rack and the motor bin. The rest goes in a kit tote.
3. The arm builds the stepper sub-assembly with physics: animate_station.py's plan_dfa, with the
   fixtures 10.75 mm higher on the grid.
4. A person builds the rest of the doser from the kit (not simulated), shown finished.

Every print time and weight is Bambu Studio's, from slicing each plate for the A1 mini with
bambu_slice.py's presets (from-scratch/sliced/). Run doser_dfa.py, table_grid.py and short_doser.py first.

    MUJOCO_GL=egl python from_scratch.py --cad         # the motor bin, and the tile layout (from-scratch/)
    python from_scratch.py --slice                     # slice every print job for the A1 mini (needs Studio)
    MUJOCO_GL=egl python from_scratch.py --still 0,900 # PNG stills of those frames
    MUJOCO_GL=egl python from_scratch.py --video from_scratch.mp4 --workers 3
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import pickle
import shutil
import subprocess
import sys
import tempfile

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import animate_station as st  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "from-scratch"
SLICED = OUT / "sliced"
SD = HERE / "short-doser"                     # short_doser.py's output
GRIDDIR = HERE / "dfa" / "tooling" / "grid"   # table_grid.py's output

# ----------------------------------------------------------------------------- the grid (table_grid.py)
PITCH = 0.042
TILE_FLOOR, SOCKET, FOOT_H, FIX_PLATE = 0.003, 0.00465, 0.00475, 0.003
TILE_T = TILE_FLOOR + SOCKET                  # 7.65 mm
GZ = TILE_FLOOR + FOOT_H + FIX_PLATE          # a fixture's own bottom on the grid: 10.75 mm up
OX = st.NEST[0] - PITCH / 2 - math.floor((st.NEST[0] - PITCH / 2) / PITCH) * PITCH   # lattice: the nest stays
OY = st.NEST[1] - math.floor(st.NEST[1] / PITCH) * PITCH                              # where it was


def cells_centre(i0: int, j0: int, nx: int, ny: int) -> np.ndarray:
    return np.array([OX + (i0 + nx / 2) * PITCH, OY + (j0 + ny / 2) * PITCH])


# The fixtures on the grid: name -> (lower-left cell, cells, yaw of the fixture's own frame).
# Everything fits the A1 mini's 180 mm bed (4 x 4 cells at most). The print tray is a second nest,
# turned 90 degrees, so plates lie in it exactly where the arm expects them.
FIXTURES = {
    "nest": ((6, -2), (3, 4), 0.0),
    "clip rack": ((6, -5), (2, 3), 0.0),
    "tray": ((0, -9), (4, 3), -math.pi / 2),
    "motor bin": ((-3, -10), (2, 4), 0.0),
    "datum A": ((5, -4), (1, 1), 0.0),
    "datum B": ((5, 1), (1, 1), 0.0),        # both datums clear of every neighbour by a finger's width
}
FIX_C = {k: cells_centre(*v[0], *v[1]) for k, v in FIXTURES.items()}
NEST2 = FIX_C["nest"]                              # == st.NEST
TRAY_C = FIX_C["tray"]
# the clip rack's on-feet STL is centred on the rack's footprint, which is 7 mm toward -y of its frame
CLIP_RACK2 = FIX_C["clip rack"] + np.array([0.0, 0.007])
MB_C = FIX_C["motor bin"]
DATUMS = [FIX_C["datum A"], FIX_C["datum B"]]
DATUM_TOP = GZ + 0.012                              # the 30 mm post's top

# ---- the motor bin (new): three NEMA-11s, pinions on, lying as animate_station.py's bin has them (axis
# along +x, shaft toward -x), in pockets 3.5 mm deep with a stop behind each. 48 mm apart, so the open
# fingers have 20 mm between motors; the ribs stay 2.3 mm under the fingertips.
MB_PITCH = 0.048
MB_SLOTS = [np.array([0.010, MB_PITCH * (1 - k), 0.0]) for k in range(3)]   # bin frame; 0 is picked first
MB_FLOOR, MB_RIB = 0.002, 0.0035
MB_HALF = (0.041, 0.083)
_pk = st.MOTOR_W / 2 + 0.001
_ribs_y = [(-MB_HALF[1], -MB_PITCH - _pk), (-MB_PITCH + _pk, -_pk), (_pk, MB_PITCH - _pk), (MB_PITCH + _pk, MB_HALF[1])]
MB_BOXES = ([(-MB_HALF[0], MB_HALF[0], -MB_HALF[1], MB_HALF[1], 0.0, MB_FLOOR)]
            + [(-MB_HALF[0], 0.0335, y0, y1, MB_FLOOR, MB_FLOOR + MB_RIB) for y0, y1 in _ribs_y]
            + [(0.0335, MB_HALF[0], -MB_HALF[1], MB_HALF[1], MB_FLOOR, MB_FLOOR + 0.010)])
MB_MOTOR_Z = MB_FLOOR + st.MOTOR_W / 2 + 0.0002


def rot_boxes(boxes, yaw):
    """Boxes (x0, x1, y0, y1, z0, z1) turned by a multiple of 90 degrees about z."""
    k = int(round(yaw / (math.pi / 2))) % 4
    out = []
    for x0, x1, y0, y1, z0, z1 in boxes:
        for _ in range(k):          # (x, y) -> (-y, x)
            x0, x1, y0, y1 = -y1, -y0, x0, x1
        out.append((x0, x1, y0, y1, z0, z1))
    return out


FIX_BOXES = {     # each in the fixture's own frame (footprint centre, z = 0 at its own bottom), before its yaw
    "nest": st.NEST_BOXES, "tray": st.NEST_BOXES,
    "clip rack": [(b[0], b[1], b[2] + 0.007, b[3] + 0.007, b[4], b[5]) for b in st.CLIP_RACK_BOXES],  # footprint frame
    "motor bin": MB_BOXES,
    "datum A": [(-0.015, 0.015, -0.015, 0.015, 0.0, 0.012)], "datum B": [(-0.015, 0.015, -0.015, 0.015, 0.0, 0.012)],
}
FIX_MESH = {"nest": "nest-on-grid-3x4", "tray": "nest-on-grid-3x4", "clip rack": "clip_rack-on-grid-2x3",
            "motor bin": "motor-bin-on-grid-2x4", "datum A": "datum-bin-1x1", "datum B": "datum-bin-1x1"}
KEEP_CLEAR = 0.10


def tiles() -> list[tuple[int, int]]:
    """Cover every fixture's cells with 4 x 4 tiles, as table_grid.layout() does: the tiles' own lattice
    may start on any cell; take the start that needs the fewest, none within KEEP_CLEAR of the arm."""
    used = set()
    for (i0, j0), (nx, ny), _ in FIXTURES.values():
        used |= {(i0 + a, j0 + b) for a in range(nx) for b in range(ny)}

    def tiles_for(sh):
        return sorted({(((i - sh[0]) // 4) * 4 + sh[0], ((j - sh[1]) // 4) * 4 + sh[1]) for i, j in used})

    def clear(t):
        x0, y0 = OX + t[0] * PITCH, OY + t[1] * PITCH
        dx = max(x0, -(x0 + 4 * PITCH), 0.0)
        dy = max(y0, -(y0 + 4 * PITCH), 0.0)
        return math.hypot(dx, dy) > KEEP_CLEAR
    options = [tiles_for((a, b)) for a in range(4) for b in range(4)]
    return min((o for o in options if all(clear(t) for t in o)), key=len)


TILES = tiles()
TILE_C = [np.array([OX + (i + 2) * PITCH, OY + (j + 2) * PITCH]) for i, j in TILES]

# ----------------------------------------------------------------------------- the A1 mini
# A stand-in shape, not Bambu's CAD: a 180 x 180 mm bed on a Y carriage (it slides front to back), the
# Z column on the left, and an X beam carrying the toolhead. Bed surface 80 mm above the table.
PRN = np.array([0.50, 0.43])
PRN_YAW = math.radians(28)              # its front (-y) turned toward the camera
BED_Z = 0.080
BED_HALF = 0.090
PRN_R = st.rotz(PRN_YAW)


def prn_world(p) -> np.ndarray:
    return np.r_[PRN, 0.0] + PRN_R @ np.asarray(p, float)


# ----------------------------------------------------------------------------- other places
KIT = np.array([-0.42, -0.55])          # a tray that collects the doser's other printed parts
KIT_HALF = (0.30, 0.17, 0.002)
DOSER_AT = KIT                          # the finished doser is shown on the kit tray, once its parts are used
DOSER_YAW = math.pi / 2
MOTOR_BOX = np.array([-0.30, -0.27])    # the NEMA-11s as bought, in their box

CAM_POS = (1.30, -1.12, 1.02)
CAM_LOOK = (0.02, 0.02, 0.06)
CAM_FOVY = 40
PRN_CAM_POS = prn_world((0.16, -0.36, 0.30))
PRN_CAM_LOOK = prn_world((0.0, 0.0, 0.10))
DET_POS = np.array(st.DETAIL_DFA_POS) + np.array([0, 0, GZ])
DET_LOOK = np.array(st.DETAIL_DFA_LOOK) + np.array([0, 0, GZ])

FONT, FONT_B = st.FONT, st.FONT_B
HIDE_GROUP = 5


# ----------------------------------------------------------------------------- CAD: the motor bin


def motor_bin_cad() -> None:
    """The motor bin's printable part on grid feet (table_grid.on_feet), from MB_BOXES, into from-scratch/."""
    import cadquery as cq
    import table_grid as tg
    part = None
    for x0, x1, y0, y1, z0, z1 in MB_BOXES:
        b = cq.Workplane("XY").box((x1 - x0) * 1e3, (y1 - y0) * 1e3, (z1 - z0) * 1e3, centered=False) \
            .translate(((x0) * 1e3, (y0) * 1e3, z0 * 1e3))
        part = b if part is None else part.union(b)
    part = part.edges("|Z").fillet(0.6)
    w = tg.on_feet(part, 2, 4)
    assert len(w.solids().vals()) == 1
    OUT.mkdir(exist_ok=True)
    tg.step_of(w, OUT / "motor-bin-on-grid-2x4.step")
    cq.exporters.export(w, str(OUT / "motor-bin-on-grid-2x4.stl"), tolerance=0.05, angularTolerance=0.3)
    print("wrote", OUT / "motor-bin-on-grid-2x4.stl")


# ----------------------------------------------------------------------------- the print queue

# One A1 mini, one plate at a time. "parts" are print-oriented STLs (z = 0 on the bed, footprint centred);
# "at" places each on the bed (mm from the bed's centre, turned about z, degrees).
SD_PRINT = SD / "print"
PLA = "PLA"


def queue_jobs() -> list[dict]:
    g = GRIDDIR
    d = HERE / "dfa"
    return [
        # ---- the cell, once
        dict(job="grid-tile", title="Grid tile", runs=len(TILES), parts=[(g / "grid-tile-4x4.stl", (0, 0, 0))],
             over={}, colour="0.62 0.65 0.70 1", phase=1, dest="tile"),
        dict(job="datum-bins", title="Two datum bins", runs=1,
             parts=[(g / "datum-bin-1x1.stl", (-26, 0, 0)), (g / "datum-bin-1x1.stl", (26, 0, 0))],
             over={}, colour="0.20 0.55 0.85 1", phase=1, dest="datums"),
        dict(job="nest", title="Nest", runs=1, parts=[(g / "nest-on-grid-3x4.stl", (0, 0, 0))], over={},
             colour="0.25 0.27 0.31 1", phase=1, dest="nest"),
        dict(job="tray", title="Print tray (a second nest)", runs=1, parts=[(g / "nest-on-grid-3x4.stl", (0, 0, 0))],
             over={}, colour="0.25 0.27 0.31 1", phase=1, dest="tray", same_as="nest"),
        dict(job="clip-rack", title="Clip rack", runs=1, parts=[(g / "clip_rack-on-grid-2x3.stl", (0, 0, 0))],
             over={}, colour="0.25 0.27 0.31 1", phase=1, dest="clip rack"),
        dict(job="motor-bin", title="Motor bin", runs=1, parts=[(OUT / "motor-bin-on-grid-2x4.stl", (0, 0, 0))],
             over={}, colour="0.25 0.27 0.31 1", phase=1, dest="motor bin"),
        # ---- one short doser
        dict(job="plate", title="Mounting plate, changed", runs=1, parts=[(d / "mounting-plate-dfa.stl", (0, 0, 0))],
             over=dict(_dfa_plate=True), colour="0.93 0.45 0.12 1", phase=2, dest="tray piece", supports=True),
        dict(job="clip", title="Motor clip (PETG)", runs=1, parts=[(d / "motor-clip-print.stl", (0, 0, 0))],
             over=dict(_clip=True), colour=st.CLIP_RGBA, phase=2, dest="clip piece", material="PETG"),
        dict(job="small-parts", title="Small parts: gears, tap collar, cap, clips", runs=1,
             parts="small", over=dict(_small=True), colour="0.93 0.45 0.12 1", phase=2, dest="kit", supports=True),
        dict(job="side-brackets", title="Stand brackets, sides", runs=1, parts="sides", over={},
             colour="0.93 0.45 0.12 1", phase=2, dest="kit"),
        dict(job="back-bracket", title="Stand bracket, back (75 mm shorter)", runs=1, parts="back", over={},
             colour="0.93 0.45 0.12 1", phase=2, dest="kit"),
        dict(job="base-a", title="Base, half A", runs=1, parts="base-a", over={}, colour="0.93 0.45 0.12 1", phase=2,
             dest="kit"),
        dict(job="base-b", title="Base, half B", runs=1, parts="base-b", over={}, colour="0.93 0.45 0.12 1", phase=2,
             dest="kit"),
        dict(job="auger", title="Auger, 175 mm (75 mm shorter)", runs=1, parts="auger",
             over=dict(_auger=True), colour="0.90 0.90 0.87 1", phase=2, dest="kit", supports=True),
    ]


# ----------------------------------------------------------------------------- meshes and pieces

CACHE = st.CACHE / "from-scratch"


def load_mm(path):
    import trimesh
    m = trimesh.load(str(path), force="mesh")
    return m


def save_mesh(mesh, name: str, max_faces: int = 40000) -> str:
    """Write a mesh asset (mm) under CACHE, decimated if large; return its path."""
    CACHE.mkdir(parents=True, exist_ok=True)
    if len(mesh.faces) > max_faces:
        mesh = mesh.simplify_quadric_decimation(face_count=max_faces)
    p = CACHE / f"{name}.stl"
    mesh.export(str(p))
    return str(p)


def rx(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def place_flat(mesh, R: np.ndarray):
    """R, and the translation (mm) that centres R @ mesh's footprint on the origin with its bottom at z = 0."""
    V = mesh.vertices @ R.T
    lo, hi = V.min(0), V.max(0)
    return R, np.array([-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]]), hi - lo


class Piece:
    """One printed part: its mesh in its own frame (mm), how it lies on the bed, where it goes after."""

    def __init__(self, name, stl, rgba, R_print=np.eye(3), own_shift=np.zeros(3)):
        self.name, self.stl, self.rgba = name, pathlib.Path(stl), rgba
        self.mesh = load_mm(stl)
        if np.any(own_shift):
            self.mesh.apply_translation(own_shift)
        self.R_print = np.asarray(R_print, float)
        self.at = np.zeros(3)          # x, y on the bed (mm), yaw (deg)
        self.dest = None               # world (pos m, R)

    def bed_pose(self):
        """The piece's own frame in the bed frame: (R, t mm)."""
        R0 = st.rotz(math.radians(self.at[2])) @ self.R_print
        R, t, _ = place_flat(self.mesh, R0)
        return R, t + np.array([self.at[0], self.at[1], 0.0])

    def footprint(self, R=None):
        _, _, ext = place_flat(self.mesh, self.R_print if R is None else R)
        return ext


def shelf_pack(items, W, H, gap=6.0):
    """Place (key, w, h) rectangles on a W x H area (centred at 0), rows of decreasing height. Tries each
    item turned 90 degrees if it doesn't fit as is. Returns key -> (x, y, turned)."""
    items = sorted(items, key=lambda t: -max(t[1], t[2]))
    out, x, y, row_h = {}, -W / 2, -H / 2, 0.0
    for key, w, h in items:
        for (ww, hh, turned) in ((w, h, False), (h, w, True)):
            if x + ww <= W / 2:
                break
        else:
            x, y, row_h = -W / 2, y + row_h + gap, 0.0
            ww, hh, turned = (w, h, False) if w <= W else (h, w, True)
        if y + hh > H / 2 + 1e-6:
            raise RuntimeError(f"{key} doesn't fit")
        out[key] = (x + ww / 2, y + hh / 2, turned)
        x += ww + gap
        row_h = max(row_h, hh)
    return out


def sd_parts() -> dict:
    """short_doser.py's printed parts: name -> dict (print STL, count, ...)."""
    j = json.loads((SD / "parts.json").read_text())
    parts = j["parts"] if isinstance(j, dict) and "parts" in j else j
    return {p["name"]: p for p in parts}


def build_jobs() -> list[dict]:
    """The print queue with each job's pieces laid out on the bed."""
    jobs = queue_jobs()
    sdp = sd_parts() if (SD / "parts.json").exists() else {}

    def sd(name, k=0, rgba="0.93 0.45 0.12 1"):
        return Piece(f"{name}-{k}", SD_PRINT / f"{name}.stl", rgba)
    for j in jobs:
        pieces = []
        if j["job"] == "plate":
            p = Piece("plate-piece", HERE / "dfa" / "mounting-plate-dfa.stl", j["colour"])
            pieces = [p]
        elif j["job"] == "clip":
            p = Piece("clip-piece", HERE / "dfa" / "motor-clip.stl", j["colour"], R_print=rx(math.pi / 2),
                      own_shift=-st.CLIP_ORIGIN * 1000)
            pieces = [p]
        elif j["parts"] == "small":
            names = [("servo-pinion", 2), ("tap-collar", 1), ("tap-collar-base", 1), ("auger-cap", 1),
                     ("c-clip", 2), ("base-splice", 1)]
            for n, c in names:
                if n in sdp:
                    for k in range(c):
                        pieces.append(sd(n, k))
            pieces.append(Piece("stepper-pinion-0", OUT / "stepper-pinion-20t.stl", "0.80 0.62 0.16 1"))
        elif j["parts"] == "sides":
            pieces = [sd(n) for n in ("side-bracket-a", "side-bracket-b") if n in sdp]
        elif j["parts"] == "back":
            pieces = [sd("back-bracket-short")] if "back-bracket-short" in sdp else []
        elif j["parts"] in ("base-a", "base-b"):
            n = {"base-a": "base-half-left", "base-b": "base-half-right"}[j["parts"]]
            pieces = [sd(n)] if n in sdp else []
        elif j["parts"] == "auger":
            pieces = [sd("auger-short", rgba=j["colour"])] if "auger-short" in sdp else []
        else:
            for k, (stl, at) in enumerate(j["parts"]):
                p = Piece(f"{j['job']}-{k}", stl, j["colour"])
                p.at = np.array(at, float)
                pieces.append(p)
        # lay out several pieces on the 180 mm bed
        if len(pieces) > 1 and not isinstance(j["parts"], list):
            items = [(p.name, *p.footprint()[:2]) for p in pieces]
            lay = shelf_pack(items, 172, 172)
            for p in pieces:
                x, y, turned = lay[p.name]
                p.at = np.array([x, y, 90.0 if turned else 0.0])
        j["pieces"] = pieces
    return jobs


# ----------------------------------------------------------------------------- scene

LEVELS = 14
FIX_YAW = {k: v[2] for k, v in FIXTURES.items()}
TRAY_PLATE = (np.r_[TRAY_C, GZ + st.NEST_H + 0.0002], st.rotz(-math.pi / 2))      # the plate's start pose
CLIP0 = (np.r_[CLIP_RACK2, 0.0] + st.CLIP_SLOTS[0] + np.array([0, 0, GZ + 0.0002]), np.eye(3))
MOTOR0 = (np.r_[MB_C, GZ] + MB_SLOTS[0] + np.array([0, 0, MB_MOTOR_Z]), st.rotz(st.BIN_YAW))


def q(R) -> str:
    return st.fmt(st.mat2quat(R))


def geom_mesh(mesh, rgba, pos=np.zeros(3), R=np.eye(3), extra=None, name=None) -> str:
    nm = f' name="{name}"' if name else ""
    return (f'<geom{nm} type="mesh" mesh="{mesh}" pos="{st.fmt(pos)}" quat="{q(R)}" rgba="{rgba}" '
            f'{extra or st.VIS}/>')


def printer_static() -> list[str]:
    """The A1 mini's frame: base, Y rail, screen, Z column, spool holder (world geoms)."""
    out = []
    grey, dark, white = "0.80 0.81 0.83 1", "0.17 0.18 0.20 1", "0.92 0.92 0.93 1"
    col = st.FIX

    def b(c, h, rgba, extra=col):
        out.append(f'<geom type="box" pos="{st.fmt(prn_world(c))}" size="{st.fmt(h)}" quat="{q(PRN_R)}" '
                   f'rgba="{rgba}" {extra}/>')
    b((0, 0, 0.032), (0.12, 0.165, 0.032), dark)
    b((0, 0, 0.0655), (0.018, 0.150, 0.0015), "0.10 0.10 0.11 1", st.VIS)
    b((0.07, -0.1665, 0.036), (0.032, 0.0015, 0.020), "0.10 0.22 0.35 1", st.VIS)
    b((-0.168, 0.025, 0.182), (0.024, 0.032, 0.182), white)
    b((-0.168, 0.025, 0.368), (0.030, 0.040, 0.006), grey)
    return out


def scene_xml(model_dir: pathlib.Path, mount: list[str], jobs: list[dict], pbodies: list[dict],
              doser: list[dict] | None) -> str:
    st.scene_xml(model_dir, mount, "dfa")                 # (re)writes piper_cell.xml, the arm with its mount
    assets, statics, bodies = [], [], []
    A = assets.append

    # ---- table, reach ring, the bought things: part boxes, outbox, motor box, kit mat
    statics.append('<geom type="box" pos="0 0 -0.02" size="0.78 0.74 0.02" rgba="0.87 0.81 0.71 1" '
                   'contype="4" conaffinity="4" condim="3" friction="0.6 0.005 0.0001"/>')
    for i in range(0, 90, 3):
        a = 2 * math.pi * i / 90
        statics.append(st.box((0.40 * math.cos(a), 0.40 * math.sin(a), 0.0006), (0.0015, 0.007, 0.0006),
                              "0.2 0.65 0.35 1", euler=a))
    for k in range(len(st.BOX_TH)):
        statics.append(st.box_geoms(k))
    ox, oy = st.OUTBOX
    statics.append(st.box((ox, oy, st.OUT_H / 2), (0.18, 0.26, st.OUT_H / 2), "0.30 0.42 0.62 1", st.FIX, euler=st.OUT_A))
    kx, ky = KIT
    statics.append(st.box((kx, ky, KIT_HALF[2]), KIT_HALF, "0.36 0.38 0.42 1"))
    mx, my = MOTOR_BOX
    statics.append(st.box((mx, my, 0.025), (0.055, 0.075, 0.025), "0.72 0.58 0.40 1", euler=0.0))
    statics.append(st.box((mx, my, 0.0505), (0.051, 0.071, 0.0008), "0.55 0.42 0.28 1"))
    for k in range(2):
        statics.append(st.motor_geoms(st.VIS, np.array([mx, my + 0.02 - 0.045 * k, 0.051 + st.MOTOR_W / 2]),
                                      0.0, True))
    statics += printer_static()

    # ---- meshes: the arm's parts, plate, clip, fixtures, tiles, the print levels and pieces, the doser
    A('<mesh name="doser_plate" file="mounting-plate-dfa.stl" scale="0.001 0.001 0.001"/>')
    A('<mesh name="clip" file="motor-clip.stl" scale="0.001 0.001 0.001"/>')
    for n in list(st.MOTOR_MESHES) + ["pinion"]:
        A(f'<mesh name="{n}" file="{n}.stl"/>')
    for n in mount:
        A(f'<mesh name="mount_{n}" file="mount_{n}.stl"/>')

    def mesh_asset(name, path):
        A(f'<mesh name="{name}" file="{path}" scale="0.001 0.001 0.001"/>')

    # the printer's moving parts, with each job's print levels on the bed
    lv = []
    for j in jobs:
        if j.get("same_as"):
            continue
        for k, path in enumerate(j["levels"]):
            mesh_asset(f"lv_{j['job']}_{k}", path)
            lv.append(geom_mesh(f"lv_{j['job']}_{k}", j["colour"], name=f"lv_{j['job']}_{k}",
                                extra=st.VIS + f' group="{HIDE_GROUP}"'))
    bed0 = prn_world((0, 0, BED_Z))
    bodies.append(f'''<body name="a1_bed" mocap="true" pos="{st.fmt(bed0)}" quat="{q(PRN_R)}">
      <geom type="box" pos="0 0 -0.003" size="0.0925 0.0925 0.003" rgba="0.36 0.31 0.22 1" {st.VIS}/>
      <geom type="box" pos="0 0 -0.0085" size="0.090 0.090 0.0025" rgba="0.55 0.56 0.58 1" {st.VIS}/>
      <geom type="box" pos="0 0 -0.006" size="0.0928 0.0928 0.0002" rgba="0.12 0.12 0.13 1" {st.VIS}/>
      {"".join(lv)}
    </body>''')
    bodies.append(f'''<body name="a1_beam" mocap="true" pos="{st.fmt(prn_world((-0.03, 0.022, BED_Z + 0.06)))}" quat="{q(PRN_R)}">
      <geom type="box" size="0.135 0.014 0.013" rgba="0.86 0.87 0.89 1" {st.VIS}/>
    </body>
    <body name="a1_head" mocap="true" pos="{st.fmt(prn_world((0, 0, BED_Z + 0.05)))}" quat="{q(PRN_R)}">
      <geom type="box" pos="0 -0.004 0.040" size="0.027 0.024 0.034" rgba="0.15 0.15 0.17 1" {st.VIS}/>
      <geom type="box" pos="0 -0.0285 0.044" size="0.024 0.0008 0.026" rgba="0.92 0.92 0.93 1" {st.VIS}/>
      <geom type="cylinder" pos="0 0 0.003" size="0.0035 0.003" rgba="0.80 0.62 0.30 1" {st.VIS}/>
    </body>
    <body name="a1_spool" mocap="true" pos="{st.fmt(prn_world((-0.168, 0.025, 0.475)))}" quat="{q(PRN_R @ st.rot([0, 1, 0], math.pi / 2))}">
      <geom name="spool_fil" type="cylinder" size="0.088 0.030" rgba="0.93 0.45 0.12 1" {st.VIS}/>
      <geom type="cylinder" size="0.100 0.0335" rgba="0.15 0.15 0.16 0.35" {st.VIS}/>
      <geom type="cylinder" size="0.028 0.036" rgba="0.12 0.12 0.13 1" {st.VIS}/>
    </body>''')

    # every printed piece: a mocap body, at its final place (the timeline hides it until it's printed)
    seen = set()
    for b in pbodies:
        mname = f"pc_{b['mesh']}"
        if mname not in seen:
            mesh_asset(mname, b["asset"])
            seen.add(mname)
        extra = ""
        if b.get("fixture"):
            # contact boxes for the fixture, in its own frame (z = 0 at its feet's bottom)
            extra = "".join(st.boxes_at(FIX_BOXES[b["fixture"]], (0, 0, GZ - TILE_FLOOR), "1 0 0 0", st.FIX))
        pos, R = b["dest"]
        bodies.append(f'<body name="{b["name"]}" mocap="true" pos="{st.fmt(pos)}" quat="{q(R)}">'
                      f'{geom_mesh(mname, b["rgba"])}{extra}</body>')

    # the NEMA-11 a person fits the pinion to, on its way to the bin (shown until the arm's run starts)
    bodies.append(f'<body name="motor_disp" mocap="true" pos="0 0 -3">'
                  f'{st.motor_geoms(st.VIS, np.zeros(3), 0.0, True, pinion=True)}</body>')
    # the finished short doser, shown at the end
    if doser:
        dg = []
        for k, part in enumerate(doser):
            mesh_asset(f"ds_{k}", part["path"])
            dg.append(geom_mesh(f"ds_{k}", part["rgba"], part["pos"], part["R"]))
        bodies.append(f'<body name="doser" mocap="true" pos="0 0 -3">{"".join(dg)}</body>')

    # ---- the free bodies the arm handles, at their places in the tray, the motor bin and the clip rack
    (pp, pR), (mp, mR), (cp, _) = TRAY_PLATE, MOTOR0, CLIP0
    ixx = st.MOTOR_MASS / 12 * (st.MOTOR_L ** 2 + st.MOTOR_W ** 2)
    iyy = st.MOTOR_MASS / 12 * 2 * st.MOTOR_W ** 2
    bodies.append(f"""<body name="plate" pos="{st.fmt(pp)}" quat="{q(pR)}"><freejoint/>{st.plate_inertial("dfa")}
      <geom type="mesh" mesh="doser_plate" rgba="0.93 0.45 0.12 1" {st.VIS} density="0"/>
      {st.plate_geoms(st.OBJ + ' density="0"', "dfa")}
    </body>
    <body name="motor" pos="{st.fmt(mp)}" quat="{q(mR)}"><freejoint/>
      <inertial pos="0 -0.002 0" mass="{st.MOTOR_MASS}" diaginertia="{ixx:.3g} {iyy:.3g} {ixx:.3g}"/>
      {st.motor_geoms(st.OBJ + ' density="0"', pinion=True)}
    </body>
    <body name="clip" pos="{st.fmt(cp)}"><freejoint/>
      <inertial pos="0 0.0041 0.0007" mass="0.0051" diaginertia="6e-7 6e-7 6e-7"/>
      {st.clip_geoms(st.OBJ + ' density="0"')}
    </body>""")
    welds = '<weld name="snap" body1="plate" body2="clip" active="false" solref="0.004 1"/>\n'
    welds += "".join(f'<weld name="hold_{n}" body1="link6" body2="{n}" active="false" solref="0.004 1"/>\n'
                     for n in ("plate", "motor", "clip"))
    cams = (f'<camera name="main" mode="fixed" pos="{st.fmt(CAM_POS)}" xyaxes="{st.look_xyaxes(CAM_POS, CAM_LOOK)}" fovy="{CAM_FOVY}"/>'
            f'<camera name="printer" mode="fixed" pos="{st.fmt(PRN_CAM_POS)}" xyaxes="{st.look_xyaxes(PRN_CAM_POS, PRN_CAM_LOOK)}" fovy="40"/>'
            f'<camera name="detail" mode="fixed" pos="{st.fmt(DET_POS)}" xyaxes="{st.look_xyaxes(DET_POS, DET_LOOK)}" fovy="{st.DETAIL_FOVY}"/>')
    return f"""<mujoco model="from_scratch">
  <include file="piper_cell.xml"/>
  <option timestep="0.001" integrator="implicitfast" cone="elliptic" impratio="10" noslip_iterations="2"/>
  <statistic center="0 0 0.15" extent="1.2"/>
  <visual>
    <global offwidth="1920" offheight="1080"/>
    <quality shadowsize="4096" offsamples="8"/>
    <headlight ambient="0.42 0.42 0.42" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/>
    <map znear="0.01" zfar="20" shadowclip="2.2"/>
  </visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.97 0.97 0.98" rgb2="0.86 0.88 0.91" width="64" height="384"/>
    {"".join(assets)}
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
    {cams}
    {"".join(statics)}
    {"".join(bodies)}
  </worldbody>
</mujoco>"""


# ----------------------------------------------------------------------------- slicing, print levels, bodies

# jobs bambu_slice.py has sliced already, with the same part and settings
REUSE = {"grid-tile": "grid-tile-4x4", "nest": "nest-on-grid-3x4", "tray": "nest-on-grid-3x4",
         "clip-rack": "clip_rack-on-grid-2x3", "datum-bin": "datum-bin-1x1", "plate": "mounting-plate-dfa",
         "clip": "motor-clip"}
KIT_TOP = 2 * KIT_HALF[2]


def piece_key(p: Piece) -> str:
    return p.stl.stem + ("-own" if p.name.startswith("clip") else "")


def job_over(j: dict) -> dict:
    """Fixtures: the stock 0.20 mm Standard, as bambu_slice.py sliced them. The doser's parts: powder-doser's
    settings for its plate (3 walls, 25 % infill, tree supports from the plate only); the auger, standing
    175 mm tall on a 25 mm foot, gets a 5 mm brim."""
    import bambu_slice as bs
    if j["phase"] == 1:
        return {}
    o = dict(bs.DOSER_PLATE)
    if j["job"] == "auger":
        o.update({"brim_type": "outer_only", "brim_width": "5"})
    return o


def bed_mesh(j: dict):
    import trimesh
    ms = []
    for p in j["pieces"]:
        R, t = p.bed_pose()
        mm = p.mesh.copy()
        T = np.eye(4)
        T[:3, :3], T[:3, 3] = R, t
        mm.apply_transform(T)
        ms.append(mm)
    return trimesh.util.concatenate(ms)


def slice_all(jobs: list[dict], only: set | None = None) -> dict:
    """Slice each job's bed for the A1 mini (or take bambu_slice.py's numbers for the same part); write
    from-scratch/queue.json."""
    import bambu_slice as bs
    SLICED.mkdir(parents=True, exist_ok=True)
    qpath = OUT / "queue.json"
    qd = json.loads(qpath.read_text()) if qpath.exists() else {}
    old = json.loads((HERE / "sliced" / "slicing.json").read_text())["parts"]
    for j in jobs:
        k = j["job"]
        if only and k not in only:
            continue
        if k in REUSE:
            r = old[REUSE[k]]
            qd[k] = {"file": f"sliced/{r['file']}", "prediction_s": r["prediction_s"], "filament_g": r["filament_g"],
                     "support_g": r["support_g"], "total_time": r["total_time"], "material": r["material"],
                     "overrides": r.get("overrides", {})}
            continue
        CACHE.mkdir(parents=True, exist_ok=True)
        stl = CACHE / f"{k}.stl"
        bed_mesh(j).export(str(stl))
        over, mat = job_over(j), j.get("material", "PLA")
        out = bs.slice_part(stl, "A1 mini", mat, over, SLICED / f"{k}.gcode.3mf", CACHE / f"{k}.log")
        r = bs.summarize(out)
        qd[k] = {"file": f"from-scratch/sliced/{out.name}", "prediction_s": r["prediction_s"],
                 "filament_g": r["filament_g"], "support_g": r["support_g"], "total_time": r["total_time"],
                 "material": mat, "overrides": over, "studio_warnings": r["studio_warnings"]}
        qpath.write_text(json.dumps(qd, indent=1))
        print(k, r["total_time"], r["filament_g"], "g", r["studio_warnings"], flush=True)
    qpath.write_text(json.dumps(qd, indent=1))
    return qd


def make_levels(jobs: list[dict]) -> None:
    """Each bed cut off at LEVELS heights, for the print as it grows (capped, so it looks solid)."""
    for j in jobs:
        if j.get("same_as"):
            continue
        bm = bed_mesh(j)
        H = float(bm.bounds[1][2])
        paths = []
        for k in range(LEVELS):
            z = H * (k + 1) / LEVELS
            cut = bm if k == LEVELS - 1 else bm.slice_plane(plane_origin=[0, 0, z], plane_normal=[0, 0, -1], cap=True)
            if len(cut.faces) == 0:
                cut = bm.slice_plane(plane_origin=[0, 0, H / LEVELS * 1.5], plane_normal=[0, 0, -1], cap=True)
            paths.append(save_mesh(cut, f"lv_{j['job']}_{k}", 9000))
        j["levels"], j["height"] = paths, H / 1000
    for j in jobs:
        if j.get("same_as"):
            src = next(x for x in jobs if x["job"] == j["same_as"])
            j["levels"], j["height"] = src["levels"], src["height"]


def kit_layout(pieces: list[Piece]) -> dict:
    """Where each of the doser's other parts lies in the kit tray: as printed (the auger lying down)."""
    items = []
    for p in pieces:
        p.R_kit = rx(math.pi / 2) @ p.R_print if p.name.startswith("auger") else p.R_print
        ext = p.footprint(p.R_kit)
        items.append((p.name, ext[0], ext[1]))
    lay = shelf_pack(items, KIT_HALF[0] * 2000 - 12, KIT_HALF[1] * 2000 - 12, gap=8)
    out = {}
    for p in pieces:
        x, y, turned = lay[p.name]
        Rw = (st.rotz(math.pi / 2) if turned else np.eye(3)) @ p.R_kit
        R, t, _ = place_flat(p.mesh, Rw)
        out[p.name] = (np.array([KIT[0] + x / 1000, KIT[1] + y / 1000, KIT_TOP]) + t / 1000, R)
    return out


def piece_bodies(jobs: list[dict]) -> list[dict]:
    """A mocap body for every piece the A1 mini prints, with where it ends up."""
    out = []
    kit = [p for j in jobs if j["dest"] == "kit" for p in j["pieces"] if not p.name.startswith("stepper-pinion")]
    kl = kit_layout(kit)
    for j in jobs:
        for k, p in enumerate(j["pieces"]):
            key = piece_key(p)
            b = dict(piece=p, job=j["job"], mesh=key, rgba=p.rgba, name=p.name, run=0)
            if j["job"] == "grid-tile":
                for r in range(len(TILES)):
                    out.append({**b, "name": f"tile-{r}", "run": r, "dest": (np.r_[TILE_C[r], 0.0], np.eye(3))})
                continue
            if j["job"] == "datum-bins":
                fx = ["datum A", "datum B"][k]
            elif j["phase"] == 1:
                fx = j["dest"]
            else:
                fx = None
            if fx:
                b.update(name=f"fx-{fx.replace(' ', '-')}", fixture=fx,
                         dest=(np.r_[FIX_C[fx], TILE_FLOOR], st.rotz(FIX_YAW[fx])))
            elif j["job"] == "plate":
                b["dest"] = TRAY_PLATE
            elif j["job"] == "clip":
                b["dest"] = CLIP0
            elif p.name.startswith("stepper-pinion"):
                b["dest"] = (np.array([MOTOR_BOX[0], MOTOR_BOX[1] + 0.02, 0.064]), rx(-math.pi / 2))
            else:
                b["dest"] = kl[p.name]
            out.append(b)
    for b in out:
        b["asset"] = save_mesh(b["piece"].mesh, "pc_" + b["mesh"], 10000)
    return out


DOSER_RGBA = {"wood-leg": "0.74 0.56 0.36 1", "auger-short": "0.90 0.90 0.87 1", "auger-cap": "0.90 0.90 0.87 1",
              "servo-body": "0.12 0.12 0.14 1", "servo-spline": "0.85 0.85 0.87 1", "stepper-motor": "0.20 0.20 0.22 1",
              "solenoid-coil": "0.72 0.45 0.20 1", "solenoid-plunger": "0.75 0.76 0.78 1",
              "solenoid-yoke": "0.55 0.56 0.58 1", "motor-clip": st.CLIP_RGBA}


def load_doser() -> list[dict] | None:
    """short_doser.py's assembly (powder-doser #193 with the shorter parts), stood up (its up is -z) at
    DOSER_AT, with the changed plate and its clip in place of #193's plate (the same frame)."""
    import trimesh
    f = SD / "assembly.json"
    if not f.exists():
        return None
    a = json.loads(f.read_text())
    F = rx(math.pi)
    items = []
    for ins in a["instances"]:
        T = np.array(ins["transform_m"], float).reshape(4, 4)
        stem = ins["stem"].removesuffix(".stl")
        paths = [(SD / ins["stem"], stem)]
        if stem == "mounting-plate":
            paths = [(HERE / "dfa" / "mounting-plate-dfa.stl", stem), (HERE / "dfa" / "motor-clip.stl", "motor-clip")]
        for path, key in paths:
            items.append(dict(path=path, key=key, T=T, rgba=DOSER_RGBA.get(key, "0.93 0.45 0.12 1")))
    V = []
    for it in items:
        mm = trimesh.load(str(it["path"]), force="mesh")
        it["mesh"] = mm
        V.append((F @ (mm.vertices / 1000 @ it["T"][:3, :3].T + it["T"][:3, 3]).T).T)
    V = np.vstack(V)
    lo, hi = V.min(0), V.max(0)
    c = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    Rw = st.rotz(DOSER_YAW)
    out = []
    for it in items:
        R = Rw @ F @ it["T"][:3, :3]
        pos = np.r_[DOSER_AT, KIT_TOP] + Rw @ (F @ it["T"][:3, 3] - c)
        path = save_mesh(it["mesh"], "ds_" + it["key"], 15000) if len(it["mesh"].faces) > 15000 else str(it["path"])
        out.append(dict(path=path, rgba=it["rgba"], pos=pos, R=R))
    print("doser: height", round(float(hi[2] - lo[2]), 3), "m, footprint", np.round(hi[:2] - lo[:2], 3))
    return out


# ----------------------------------------------------------------------------- the timeline

HOME_Q = np.array([0, 1.3, -1.2, 0, 0.6, 1.0])
HIDDEN = np.array([0.0, 0.0, -3.0])
HIDE_FREE = {"plate": np.array([0.0, 0.0, -3.0]), "motor": np.array([0.5, 0.0, -3.0]), "clip": np.array([1.0, 0.0, -3.0])}


def hms(s: float) -> str:
    h, m = int(s // 3600), int(round((s % 3600) / 60))
    if m == 60:
        h, m = h + 1, 0
    return f"{h} h {m:02d} min" if h else f"{m} min"


def around_arm(p0: np.ndarray, p1: np.ndarray, clear: float = 0.40) -> np.ndarray:
    """A Bezier control point for a person's move from p0 to p1 that keeps it clear of the arm (which stands at
    the origin): the straight line if it already is, else a curve round the front of the arm."""
    a, b = p0[:2], p1[:2]
    u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
    foot = a + np.clip(np.dot(-a, u), 0, np.linalg.norm(b - a)) * u
    if np.linalg.norm(foot) >= clear * 0.8:
        return (p0 + p1) / 2
    nrm = np.array([-u[1], u[0]])
    side = np.array([0.7071, -0.7071])                      # the front of the arm, toward the camera
    if np.dot(nrm, foot) < 0 or (np.linalg.norm(foot) < 1e-3 and np.dot(nrm, side) < 0):
        nrm = -nrm
    mid = (a + b) / 2
    along = np.dot(mid, u) * u
    target = along + nrm * clear                            # the curve's midpoint
    c2 = 2 * target - mid
    return np.r_[c2, (p0[2] + p1[2]) / 2]


class Show:
    """Frames for the parts of the story that aren't the arm: the printer, a person moving prints, the
    reveal. Each frame is the simulation's state (qpos, mocap poses), the visible print level and the
    overlay's state; the arm's parts come from st.Sim, in the same format."""

    def __init__(self, m: mujoco.MjModel, fps: int, jobs: list[dict], pb: list[dict], queue: dict):
        self.m, self.fps, self.jobs, self.queue = m, fps, jobs, queue
        sim = st.Sim(m, fps)                      # the arm at home, the free bodies at their start places
        self.qpos0 = sim.d.qpos.copy()
        self.mpos0, self.mquat0 = sim.d.mocap_pos.copy(), sim.d.mocap_quat.copy()
        self.mid = {m.body(i).name: int(m.body_mocapid[i]) for i in range(m.nbody) if m.body_mocapid[i] >= 0}
        self.fadr = {n: int(m.jnt_qposadr[m.body(n).jntadr[0]]) for n in ("plate", "motor", "clip")}
        self.pb = {b["name"]: b for b in pb}
        self.pose = {n: None for n in self.pb}            # None: hidden; else (pos, R)
        self.pose.update({n: None for n in ("motor_disp", "doser") if n in self.mid})
        self.free = {"plate": False, "motor": False, "clip": False}
        self.bed_y, self.head_x, self.nozzle_z, self.spool = 0.0, -0.11, BED_Z + 0.06, 0.0
        self.lv: str | None = None
        self.spool_rgba = "0.93 0.45 0.12 1"
        self.clock, self.grams = 0.0, 0.0
        self.status = {j["job"]: "queued" for j in jobs}
        self.ui = {"phase": "", "caption": "", "actor": "", "job": None, "progress": 0.0, "run": None,
                   "inset": None, "card": None}
        self.frames: list[dict] = []
        self.t = 0

    def n(self, sec: float) -> int:
        return max(1, int(round(sec * self.fps)))

    # -- the printer
    def bed_pose(self):
        return prn_world((0.0, self.bed_y, BED_Z)), PRN_R

    def on_bed(self, b: dict):
        """A piece's world pose as it lies on the bed now."""
        R, t = b["piece"].bed_pose()
        bp, bR = self.bed_pose()
        return bp + bR @ (t / 1000), bR @ R

    def _printer_motion(self, i: int, h: float) -> None:
        w = 2 * math.pi * i / self.fps
        self.bed_y = 0.045 * math.sin(1.7 * w)
        self.head_x = 0.055 * math.sin(2.9 * w + 0.6)
        self.nozzle_z = BED_Z + h + 0.0004
        self.spool += 0.05

    def _park(self, s: float) -> None:
        """Bed out, head and beam up, after a print."""
        self.bed_y += (-0.075 - self.bed_y) * s
        self.head_x += (-0.11 - self.head_x) * s
        self.nozzle_z += (BED_Z + 0.09 - self.nozzle_z) * s * 0.5

    # -- frames
    def frame(self) -> None:
        mpos, mquat = self.mpos0.copy(), self.mquat0.copy()
        for n, p in self.pose.items():
            i = self.mid[n]
            if p is None:
                mpos[i] = HIDDEN
            else:
                mpos[i], mquat[i] = p[0], st.mat2quat(p[1])
        bp, bR = self.bed_pose()
        mpos[self.mid["a1_bed"]] = bp
        mpos[self.mid["a1_head"]] = prn_world((self.head_x, 0.0, self.nozzle_z))
        mpos[self.mid["a1_beam"]] = prn_world((-0.03, 0.022, self.nozzle_z + 0.047))
        mquat[self.mid["a1_spool"]] = st.mat2quat(PRN_R @ st.rot(np.array([1.0, 0, 0]), self.spool)
                                                  @ st.rot(np.array([0, 1.0, 0]), math.pi / 2))
        qpos = self.qpos0.copy()
        for n, a in self.fadr.items():
            if not self.free[n]:
                qpos[a:a + 3] = HIDE_FREE[n]
        ui = dict(self.ui, clock=self.clock, grams=self.grams, status=dict(self.status))
        self.frames.append({"qpos": qpos, "mpos": mpos, "mquat": mquat, "lv": self.lv, "spool": self.spool_rgba,
                            "ui": json.loads(json.dumps(ui, default=float))})
        self.t += 1

    def hold(self, sec: float) -> None:
        for _ in range(self.n(sec)):
            self.frame()

    # -- a print
    def print_job(self, j: dict, sec: float, run: int | None = None) -> None:
        key = j.get("same_as") or j["job"]
        qd = self.queue[j["job"]]
        T, g = qd["prediction_s"], qd["filament_g"]
        self.status[j["job"]] = "printing"
        self.spool_rgba = j["colour"]
        self.ui.update(job=j["job"], run=run, actor="A1 mini", inset="printer")
        n = self.n(sec)
        c0, g0 = self.clock, self.grams
        for i in range(n):
            s = (i + 1) / n
            k = min(LEVELS - 1, int(s * LEVELS))
            self.lv = f"lv_{key}_{k}"
            self._printer_motion(self.t, j["height"] * (k + 1) / LEVELS)
            self.clock, self.grams = c0 + s * T, g0 + s * g
            self.ui["progress"] = s
            self.frame()
        for i in range(self.n(0.5)):
            self._park(0.25)
            self.frame()
        last = run is None or run == j["runs"] - 1
        self.status[j["job"]] = "done" if last else "printing"
        self.ui.update(progress=1.0)

    def take_off(self, names: list[str], sec: float, caption: str, lift: float = 0.14,
                 then: dict | None = None) -> None:
        """A person takes pieces off the bed and puts each where it goes (not simulated: a scripted move)."""
        self.ui.update(actor="Person", caption=caption, inset=None)
        starts = {n: self.on_bed(self.pb[n]) for n in names}
        self.lv = None
        for nm in names:
            self.pose[nm] = starts[nm]
        n = self.n(sec)
        ctrl = {nm: around_arm(starts[nm][0], self.pb[nm]["dest"][0]) for nm in names}
        for i in range(n):
            s = st.smooth((i + 1) / n)
            for nm in names:
                (p0, R0), (p1, R1) = starts[nm], self.pb[nm]["dest"]
                c = ctrl[nm]
                p = (1 - s) ** 2 * p0 + 2 * s * (1 - s) * c + s ** 2 * p1
                p[2] += lift * math.sin(math.pi * s)
                self.pose[nm] = (p, st.slerp_R(R0, R1, s))
            self._park(0.15)
            self.frame()
        for nm in names:
            self.pose[nm] = self.pb[nm]["dest"]
        for k, v in (then or {}).items():
            if k in self.free:
                self.free[k] = v
            else:
                self.pose[k] = v

    def move(self, name: str, p1, R1, sec: float, lift: float = 0.10) -> None:
        p0, R0 = self.pose[name]
        n = self.n(sec)
        for i in range(n):
            s = st.smooth((i + 1) / n)
            p = p0 + s * (p1 - p0)
            p[2] += lift * math.sin(math.pi * s)
            self.pose[name] = (p, st.slerp_R(R0, R1, s))
            self.frame()

    # -- the arm's parts, from st.Sim
    def add_sim(self, sim: st.Sim, hide_free: bool = False, phase: str = "", actor: str = "Arm (MuJoCo physics)") -> None:
        for fr in sim.frames:
            qpos = fr["qpos"].copy()
            if hide_free:
                for n, a in self.fadr.items():
                    qpos[a:a + 3] = HIDE_FREE[n]
            mpos, mquat = fr["mpos"].copy(), fr["mquat"].copy()
            for n, p in self.pose.items():
                i = self.mid[n]
                if p is None:
                    mpos[i] = HIDDEN
                else:
                    mpos[i], mquat[i] = p[0], st.mat2quat(p[1])
            bp, _ = self.bed_pose()
            mpos[self.mid["a1_bed"]] = bp
            mpos[self.mid["a1_head"]] = prn_world((self.head_x, 0.0, self.nozzle_z))
            mpos[self.mid["a1_beam"]] = prn_world((-0.03, 0.022, self.nozzle_z + 0.047))
            u = fr["ui"]
            ui = dict(self.ui, caption=u.get("caption", ""), actor=actor, inset="detail" if u.get("detail") else None,
                      step=u.get("step", ""), scan=u.get("scan"), snap=u.get("snap", False), clock=self.clock,
                      grams=self.grams, status=dict(self.status))
            if phase:
                ui["phase"] = phase
            self.frames.append({"qpos": qpos, "mpos": mpos, "mquat": mquat, "lv": None, "spool": self.spool_rgba,
                                "ui": json.loads(json.dumps(ui, default=float))})
            self.t += 1
        self.qpos0 = sim.d.qpos.copy() if not hide_free else self.qpos0


def register_grid(m: mujoco.MjModel, fps: int) -> st.Sim:
    """The arm closes its fingers on each datum post, across x and then across y: two posts give the grid's
    place and turn on the table. The free bodies are parked out of the way (they aren't printed yet)."""
    sim = st.Sim(m, fps)
    for n, p in (("plate", (-0.70, 0.62, 0.001)), ("motor", (-0.55, 0.62, st.MOTOR_W / 2 + 0.001)),
                 ("clip", (-0.62, 0.50, 0.021))):
        a = m.jnt_qposadr[m.body(n).jntadr[0]]
        sim.d.qpos[a:a + 3] = p
        sim.d.qpos[a + 3:a + 7] = (1, 0, 0, 0)
    mujoco.mj_forward(m, sim.d)
    sim.settle(0.3)
    q_home = sim.q.copy()
    sim.ui["step"] = ""
    sim.ui["caption"] = "The arm finds the grid: it closes its fingers on each datum post, across x and then across y"
    sim.hold(0.6)
    z_touch = GZ + 0.028                      # fingertips 5 mm over the datum bin's floor, over its neighbours' floors
    for k, c in enumerate(DATUMS):
        for yaw in (0.0, math.pi / 2):
            R = st.topdown(yaw)
            sim.grip(0.044, 0.25)
            sim.go(np.array([c[0], c[1], st.Z_SAFE]), R, 1.4 if yaw == 0 else 0.8)
            sim.line(np.array([c[0], c[1], z_touch]), None, 0.6)
            sim.grip(0.0302, 0.35)
            sim.ui["caption"] = (f"Datum {'AB'[k]}: fingers closed on the 30 mm post across "
                                 f"{'x' if yaw == 0 else 'y'}; its centre is where the fingers centre")
            sim.hold(0.35)
            sim.grip(0.044, 0.25)
            sim.line(np.array([c[0], c[1], st.Z_SAFE]), None, 0.5)
    sim.ui["caption"] = "Two posts give the grid's offset and turn: every place in the plan moves with them"
    sim.joint_to(q_home, 1.6)
    sim.hold(0.6)
    return sim


def build_sim(m: mujoco.MjModel, fps: int) -> st.Sim:
    """animate_station.py's plan_dfa, the fixtures on the grid: the nest's floor is GZ higher."""
    st.NEST_H = 0.004 + GZ
    sim = st.Sim(m, fps)
    return st.plan_dfa(sim, detail_steps=(2, 3))


def story(m: mujoco.MjModel, fps: int, jobs: list[dict], pb: list[dict], queue: dict, doser: bool) -> tuple[Show, dict]:
    S = Show(m, fps, jobs, pb, queue)
    J = {j["job"]: j for j in jobs}
    names = lambda job: [b["name"] for b in pb if b["job"] == job]          # noqa: E731
    q = lambda job: queue[job]                                              # noqa: E731

    def about(job):
        r = q(job)
        sup = f", {r['support_g']:.1f} g of it supports" if r.get("support_g") else ""
        return f"{hms(r['prediction_s'])}, {r['filament_g']:.1f} g of {r['material']}{sup}"

    S.ui.update(phase="Start", actor="", caption="A bare wooden table: the PiPER with its camera mount, one A1 mini, "
                "and a box of NEMA-11s")
    S.hold(3.0)

    # ---- 1. the cell's fixtures
    S.ui["phase"] = "1 of 4 · The cell's fixtures, printed once"
    j = J["grid-tile"]
    for r in range(j["runs"]):
        S.ui["caption"] = f"Grid tile {r + 1} of {j['runs']}: 4 × 4 Gridfinity cells, 168 mm square ({about('grid-tile')})"
        S.print_job(j, 4.0 if r == 0 else 1.7, run=r)
        S.take_off([f"tile-{r}"], 1.1 if r == 0 else 0.8,
                   "A person screws the tile to the table" + (", square to the arm's base" if r == 0 else ""))
    for job, cap, place in [
            ("datum-bins", "Two datum bins: a 30 mm post on a 1 × 1 bin, for the arm to find the grid by",
             "A person drops each into its cell: the bins' feet locate them in the tiles' sockets"),
            ("nest", "The nest: the plate sits in it while the arm builds", "Into the grid, beside the arm"),
            ("tray", "A second nest, turned 90°, is the print tray the arm picks plates from",
             "Into the grid, in front of the arm"),
            ("clip-rack", "The clip rack: each clip rides on a rib between its legs", "Into the grid"),
            ("motor-bin", "The motor bin (new): three NEMA-11s, shafts toward −x, 48 mm apart", "Into the grid")]:
        S.ui["caption"] = f"{cap} ({about(job)})"
        S.print_job(J[job], 2.4 if job != "nest" else 3.2)
        S.take_off(names(job), 1.0, place)
    S.ui.update(caption="Fixtures in place: 4 tiles and 6 bins on the grid", actor="", inset=None, job=None)
    S.hold(1.2)

    # ---- 2. the arm finds the grid
    reg = register_grid(m, fps)
    S.add_sim(reg, hide_free=True, phase="2 of 4 · The arm finds the grid")

    # ---- 3. the doser's parts
    S.ui["phase"] = "3 of 4 · One short doser's parts, on the same A1 mini"
    S.ui["caption"] = f"The changed mounting plate ({about('plate')})"
    S.print_job(J["plate"], 4.0)
    S.take_off(names("plate"), 1.2, "A person snaps off its tree supports and lays it in the print tray",
               then={"plate": True, "plate-piece": None})
    S.ui["caption"] = f"The motor clip ({about('clip')})"
    S.print_job(J["clip"], 2.0)
    S.take_off(names("clip"), 0.9, "Into the clip rack", then={"clip": True, "clip-piece": None})
    if "small-parts" in J:
        small = names("small-parts")
        S.ui["caption"] = f"Gears, tap collar and its base, auger cap, C-clips, the Base's splice ({about('small-parts')})"
        S.print_job(J["small-parts"], 3.0)
        S.take_off(small, 1.1, "The pinion to the motor box, the rest to the kit tray")
        pin = [n for n in small if n.startswith("stepper-pinion")]
        S.ui["caption"] = "A person presses the 20T pinion onto a NEMA-11's shaft and lays the motor in the bin"
        disp0 = (np.array([MOTOR_BOX[0], MOTOR_BOX[1] + 0.02, 0.051 + st.MOTOR_W / 2 + 0.03]), np.eye(3))
        for n in pin:
            S.pose[n] = None
        S.pose["motor_disp"] = disp0
        S.hold(0.4)
        S.move("motor_disp", MOTOR0[0], MOTOR0[1], 1.1)
        S.pose["motor_disp"] = None
        S.free["motor"] = True
        S.hold(0.3)
    for job, cap in [("side-brackets", "The stand's side brackets"),
                     ("back-bracket", "The stand's back bracket, 75 mm shorter: the stock one, 213 mm, doesn't fit the bed"),
                     ("base-a", "The Base's left half: at 190 mm square the Base doesn't fit, so it prints in two"),
                     ("base-b", "The Base's right half; the splice plate and screws join them"),
                     ("auger", "The auger, 75 mm shorter: cut from its plain storage tube, so 175 mm stands on the bed")]:
        if job not in J:
            continue
        S.ui["caption"] = f"{cap} ({about(job)})"
        S.print_job(J[job], 2.6)
        S.take_off(names(job), 0.9, "To the kit tray" + (", supports off" if q(job).get("support_g") else ""))
    S.ui.update(caption="Loaded: a plate in the tray, a clip in the rack, a motor in the bin. The rest is in the kit tray",
                actor="", inset=None, job=None)
    S.hold(1.5)

    # ---- 4. the arm builds the stepper sub-assembly
    sim = build_sim(m, fps)
    S.add_sim(sim, phase="4 of 4 · The arm builds the stepper sub-assembly")
    stats = {"arm_s": st.cycle_time(sim, 4), "carry": st.carry_check(sim),
             "contacts": {k: round(v * 1000, 2) for k, v in sim.contacts.items()},
             "reg_contacts": {k: round(v * 1000, 2) for k, v in reg.contacts.items()}}

    # ---- the rest, by a person
    S.ui.update(phase="Done · A person builds the rest of the doser from the kit (not simulated)", actor="Person",
                caption="The short doser: stand, Base, auger and the tap, on the sub-assembly the arm built", inset=None)
    S.free.update(plate=False, motor=False, clip=False)
    for b in pb:
        if J[b["job"]]["dest"] == "kit":
            S.pose[b["name"]] = None
    if doser and "doser" in S.mid:
        for i in range(S.n(1.2)):
            s = st.smooth((i + 1) / S.n(1.2))
            S.pose["doser"] = (np.array([0, 0, 0.12 * (1 - s)]), np.eye(3))
            S.frame()
    S.hold(1.5)
    ph = {1: [0.0, 0.0, 0], 2: [0.0, 0.0, 0]}
    for j in jobs:
        r = queue[j["job"]]
        ph[j["phase"]][0] += r["prediction_s"] * j["runs"]
        ph[j["phase"]][1] += r["filament_g"] * j["runs"]
        ph[j["phase"]][2] += j["runs"]
    stats["phase"] = ph
    S.ui["card"] = [["From a bare table, on one A1 mini"],
                    ["", "Prints", "Printer time", "Filament"],
                    ["The cell's fixtures (once)", f"{ph[1][2]}", hms(ph[1][0]), f"{ph[1][1]:.0f} g"],
                    ["One short doser", f"{ph[2][2]}", hms(ph[2][0]), f"{ph[2][1]:.0f} g"],
                    ["Arm: stepper sub-assembly", "", f"{stats['arm_s']:.0f} s", ""]]
    S.hold(6.0)
    return S, stats


# ----------------------------------------------------------------------------- overlay and rendering

ACTOR_RGB = {"A1 mini": (235, 110, 20), "Person": (120, 70, 170), "Arm (MuJoCo physics)": (20, 140, 80)}
FX_LABEL = {"nest": "nest", "tray": "print tray (a second nest)", "clip rack": "clip rack", "motor bin": "motor bin",
            "datum A": "datum A", "datum B": "datum B"}
FX_JOB = {"nest": "nest", "tray": "tray", "clip rack": "clip-rack", "motor bin": "motor-bin", "datum A": "datum-bins",
          "datum B": "datum-bins"}


class Painter:
    def __init__(self, W: int, H: int, m: mujoco.MjModel, d: mujoco.MjData, meta: list[dict], queue: dict):
        self.W, self.H, self.meta, self.queue = W, H, meta, queue
        cam = m.camera("main").id
        mujoco.mj_forward(m, d)
        self.cp = d.cam_xpos[cam].copy()
        self.cR = d.cam_xmat[cam].reshape(3, 3).copy()
        self.f = (H / 2) / math.tan(math.radians(m.cam_fovy[cam]) / 2)
        s = self.s = H / 540
        self.ft = ImageFont.truetype(FONT, int(10 * s))
        self.fc = ImageFont.truetype(FONT, int(15 * s))
        self.fb = ImageFont.truetype(FONT_B, int(16 * s))
        self.fs = ImageFont.truetype(FONT, int(10 * s))
        self.fsb = ImageFont.truetype(FONT_B, int(10.5 * s))
        self.fcard = ImageFont.truetype(FONT, int(13 * s))
        self.fcardb = ImageFont.truetype(FONT_B, int(13 * s))

    px = st.Painter.px
    chip = st.Painter.chip

    def label(self, dr, p, text, off=(0, -40), anchor="md"):
        s = self.s
        x, y = self.px(p)
        tx, ty = x + off[0] * s, y + off[1] * s
        dr.line((x, y, tx, ty), fill=(40, 45, 55, 200), width=max(1, int(s)))
        dr.ellipse((x - 2.5 * s, y - 2.5 * s, x + 2.5 * s, y + 2.5 * s), fill=(40, 45, 55, 230))
        self.chip(dr, (tx, ty), text, self.fs, anchor=anchor)

    def paint(self, img: Image.Image, ui: dict, inset: Image.Image | None) -> Image.Image:
        s = self.s
        im = img.convert("RGBA")
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(lay)
        status = ui["status"]
        # labels: the printer, the fixtures once they're in, the kit tray
        self.label(dr, prn_world((0.04, -0.165, 0.03)), "A1 mini (a stand-in shape)", (10, 46), "mt")
        for fx, job in FX_JOB.items():
            if status.get(job) == "done":
                c = FIX_C[fx]
                off = {"nest": (40, -50), "tray": (-20, 60), "clip rack": (55, 20), "motor bin": (-40, 55),
                       "datum A": (-30, -45), "datum B": (-45, 30)}[fx]
                self.label(dr, (c[0], c[1], 0.03), FX_LABEL[fx], off, "mm")
        if ui.get("card"):
            self.label(dr, (KIT[0], KIT[1], 0.30), "the short doser", (-30, -30), "md")
        elif status.get("small-parts") == "done":
            self.label(dr, (KIT[0] - 0.1, KIT[1] + KIT_HALF[1] - 0.02, 0.005), "kit tray", (-40, -36), "md")
        # title, phase
        self.chip(dr, (14 * s, 12 * s), "From a bare table to a short powder doser: one A1 mini and the PiPER",
                  self.fb, fill=(20, 24, 30, 215), ink=(255, 255, 255))
        if ui.get("phase"):
            self.chip(dr, (14 * s, 40 * s), ui["phase"], self.fc, fill=(255, 255, 255, 225))
        actor = ui.get("actor")
        if actor:
            col = ACTOR_RGB.get(actor, (60, 60, 60))
            self.chip(dr, (14 * s, 66 * s), "Now: " + actor, self.fsb, fill=(*col, 235), ink=(255, 255, 255))
        # the queue
        self.queue_panel(dr, ui)
        # caption
        cap = ui.get("caption")
        if cap:
            bb = dr.textbbox((0, 0), cap, font=self.fc)
            w = bb[2] - bb[0]
            y = self.H - 30 * s
            dr.rounded_rectangle((self.W / 2 - w / 2 - 12 * s, y - 14 * s, self.W / 2 + w / 2 + 12 * s, y + 14 * s),
                                 radius=6, fill=(20, 24, 30, 220))
            dr.text((self.W / 2, y), cap, font=self.fc, fill=(255, 255, 255), anchor="mm")
        if ui.get("snap"):
            x, y = self.px(st.plate_world(st.CLIP_ORIGIN, np.r_[st.NEST, 0.004 + GZ]))
            self.chip(dr, (x + 48 * s, y + 10 * s), "snap", self.fb, fill=(0, 140, 70, 235), ink=(255, 255, 255),
                      anchor="lm")
        if ui.get("scan") is not None:
            th = st.BOX_TH[ui["scan"]]
            t = np.r_[st.BOX_R * math.cos(th), st.BOX_R * math.sin(th), 0.043] + st.rotz(th) @ np.array([0.022, 0, 0])
            x, y = self.px(t)
            r = 11 * s
            dr.rectangle((x - r, y - r * 0.8, x + r, y + r * 0.8), outline=(0, 200, 90, 255), width=max(2, int(2 * s)))
        if ui.get("card"):
            self.card(dr, ui["card"])
        out = Image.alpha_composite(im, lay)
        if inset is not None:
            iw, ih = inset.size
            x1, y1 = int(14 * s), int(92 * s)
            frame = Image.new("RGBA", (iw + 6, ih + 6), (20, 24, 30, 255))
            out.alpha_composite(frame, (x1 - 3, y1 - 3))
            out.paste(inset.convert("RGBA"), (x1, y1))
            d2 = ImageDraw.Draw(out)
            txt = "A1 mini, close up" if ui.get("inset") == "printer" else "Close-up of the nest"
            self.chip(d2, (x1 + 6 * s, y1 + 6 * s), txt, self.fs, fill=(20, 24, 30, 210), ink=(255, 255, 255))
        return out.convert("RGB")

    def queue_panel(self, dr, ui: dict) -> None:
        s = self.s
        rows = []
        for j in self.meta:
            st_ = ui["status"].get(j["job"], "queued")
            r = self.queue[j["job"]]
            n = j["runs"]
            title = j["title"] + (f" × {n}" if n > 1 else "")
            rows.append((j["phase"], st_, title, hms(r["prediction_s"] * n), f"{r['filament_g'] * n:.0f} g", j["job"]))
        x1 = self.W - 14 * s
        wt = max(dr.textlength(r[2], font=self.ft) for r in rows)
        w = wt + 150 * s
        x0 = x1 - w
        y = 12 * s
        rh = 13.2 * s
        h = (len(rows) + 4) * rh + 14 * s
        dr.rounded_rectangle((x0, y, x1, y + h), radius=6, fill=(255, 255, 255, 228))
        dr.text((x0 + 8 * s, y + 6 * s), "A1 mini print queue (Bambu Studio's times)", font=self.fsb, fill=(25, 28, 33))
        yy = y + 6 * s + rh * 1.2
        last_phase = None
        for ph, st_, title, tm, gm, job in rows:
            if ph != last_phase:
                dr.text((x0 + 8 * s, yy), "The cell, once" if ph == 1 else "One short doser", font=self.fs,
                        fill=(110, 115, 125))
                yy += rh * 0.95
                last_phase = ph
            mark, ink = {"done": ("✓", (0, 130, 60)), "printing": ("▶", (225, 100, 10)),
                         "queued": ("·", (150, 150, 155))}[st_]
            dr.text((x0 + 10 * s, yy), mark, font=self.fsb, fill=ink)
            col = (25, 28, 33) if st_ != "queued" else (130, 133, 140)
            dr.text((x0 + 24 * s, yy), title, font=self.ft, fill=col)
            dr.text((x1 - 54 * s, yy), tm, font=self.ft, fill=col, anchor="ra")
            dr.text((x1 - 8 * s, yy), gm, font=self.ft, fill=col, anchor="ra")
            if st_ == "printing" and ui.get("job") == job:
                p = ui.get("progress", 0.0)
                by = yy + rh * 0.82
                dr.rectangle((x0 + 24 * s, by, x1 - 8 * s, by + 2 * s), fill=(225, 225, 228))
                dr.rectangle((x0 + 24 * s, by, x0 + 24 * s + (x1 - x0 - 32 * s) * p, by + 2 * s), fill=(235, 110, 20))
            yy += rh
        yy += rh * 0.3
        dr.line((x0 + 8 * s, yy, x1 - 8 * s, yy), fill=(180, 183, 190), width=max(1, int(s)))
        dr.text((x0 + 8 * s, yy + 4 * s), f"Printed so far: {hms(ui['clock'])}, {ui['grams']:.0f} g", font=self.fsb,
                fill=(25, 28, 33))

    def card(self, dr, rows: list[list[str]]) -> None:
        s = self.s
        head, rows = rows[0], rows[1:]
        nc = len(rows[0])
        cw = [max(dr.textlength(r[i], font=self.fcardb) for r in rows) + 18 * s for i in range(nc)]
        w = sum(cw) + 24 * s
        rh = 21 * s
        h = 44 * s + rh * len(rows) + 8 * s
        x0, y0 = self.W - w - 14 * s, self.H - h - 56 * s
        dr.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=8, fill=(255, 255, 255, 242), outline=(20, 24, 30, 255),
                             width=max(1, int(s)))
        dr.text((x0 + 12 * s, y0 + 12 * s), head[0], font=self.fb, fill=(25, 28, 33))
        for i, r in enumerate(rows):
            yv = y0 + 50 * s + rh * i
            if i == 0:
                dr.line((x0 + 12 * s, yv + rh - 4 * s, x0 + w - 12 * s, yv + rh - 4 * s), fill=(150, 155, 165, 255),
                        width=max(1, int(s)))
            x = x0 + 12 * s
            for k, t in enumerate(r):
                dr.text((x, yv), t, font=self.fcardb if i == 0 or k == 0 else self.fcard, fill=(25, 28, 33))
                x += cw[k]


def render_range(pkl: str, xml: str, outdir: str, a: int, b: int, W: int, H: int) -> None:
    data = pickle.loads(pathlib.Path(pkl).read_bytes())
    frames, meta, queue = data["frames"], data["meta"], data["queue"]
    m = mujoco.MjModel.from_xml_path(xml)
    d = mujoco.MjData(m)
    r = mujoco.Renderer(m, H, W)
    iw, ih = int(W * 0.30), int(H * 0.30)
    ri = mujoco.Renderer(m, ih, iw)
    opt = mujoco.MjvOption()
    opt.geomgroup[HIDE_GROUP] = 0
    lv = {m.geom(i).name: i for i in range(m.ngeom) if m.geom(i).name.startswith("lv_")}
    lv_ids = np.array(list(lv.values()), int)
    g0 = m.geom_group.copy()
    mocap_geoms = {}                                  # a hidden mocap body's geoms aren't drawn at all
    for bi in range(m.nbody):
        if m.body_mocapid[bi] >= 0:
            ids = [g for g in range(m.ngeom) if m.geom_bodyid[g] == bi and not m.geom(g).name.startswith("lv_")]
            mocap_geoms[int(m.body_mocapid[bi])] = np.array(ids, int)
    free_geoms = {}
    for n in ("plate", "motor", "clip"):
        bi = m.body(n).id
        free_geoms[int(m.jnt_qposadr[m.body(n).jntadr[0]])] = np.array(
            [g for g in range(m.ngeom) if m.geom_bodyid[g] == bi], int)
    spool = m.geom("spool_fil").id
    painter = Painter(W, H, m, d, meta, queue)
    for i in range(a, min(b, len(frames))):
        fr = frames[i]
        d.qpos[:] = fr["qpos"]
        d.mocap_pos[:] = fr["mpos"]
        d.mocap_quat[:] = fr["mquat"]
        mujoco.mj_kinematics(m, d)
        mujoco.mj_camlight(m, d)
        for i_m, ids in mocap_geoms.items():
            if len(ids):
                m.geom_group[ids] = HIDE_GROUP if fr["mpos"][i_m][2] < -1 else g0[ids]
        for a_q, ids in free_geoms.items():
            m.geom_group[ids] = HIDE_GROUP if fr["qpos"][a_q + 2] < -1 else g0[ids]
        if len(lv_ids):
            m.geom_group[lv_ids] = HIDE_GROUP
        if fr["lv"]:
            m.geom_group[lv[fr["lv"]]] = 0
        m.geom_rgba[spool] = [float(v) for v in fr["spool"].split()]
        r.update_scene(d, camera="main", scene_option=opt)
        img = Image.fromarray(r.render())
        inset = None
        if fr["ui"].get("inset"):
            ri.update_scene(d, camera=fr["ui"]["inset"], scene_option=opt)
            inset = Image.fromarray(ri.render())
        painter.paint(img, fr["ui"], inset).save(pathlib.Path(outdir) / f"{i:05d}.jpg", quality=93)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cad", action="store_true", help="build the motor bin (from-scratch/)")
    ap.add_argument("--slice", default="", help="'all', or comma-separated job names: slice them for the A1 mini")
    ap.add_argument("--still", default="", help="comma-separated frame numbers to save as PNGs")
    ap.add_argument("--video", default="", help="write the whole animation to this MP4")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--render-range", default="", help=argparse.SUPPRESS)
    a = ap.parse_args()
    work = CACHE / "render"
    if a.render_range:
        lo, hi = (int(x) for x in a.render_range.split(":"))
        render_range(str(work / "frames.pkl"), (work / "model.txt").read_text(), str(work / "jpg"), lo, hi, a.width,
                     a.height)
        return
    if a.cad:
        motor_bin_cad()
        return
    jobs = build_jobs()
    if a.slice:
        slice_all(jobs, None if a.slice == "all" else set(a.slice.split(",")))
        return
    queue = json.loads((OUT / "queue.json").read_text())
    jobs = [j for j in jobs if j["pieces"] and j["job"] in queue]
    make_levels(jobs)
    pb = piece_bodies(jobs)
    model_dir = st.fetch_assets()
    mount = json.loads((model_dir / "assets" / "mount_parts.json").read_text())
    doser = load_doser()
    xml = model_dir / "from_scratch.xml"
    xml.write_text(scene_xml(model_dir, mount, jobs, pb, doser))
    m = mujoco.MjModel.from_xml_path(str(xml))
    S, stats = story(m, a.fps, jobs, pb, queue, doser is not None)
    print(f"{len(S.frames)} frames, {len(S.frames) / a.fps:.1f} s at {a.fps} fps")
    print("stats:", json.dumps(stats, indent=1, default=float))
    (OUT / "run.json").write_text(json.dumps({**stats, "frames": len(S.frames), "fps": a.fps}, indent=1, default=float))
    meta = [{k: j[k] for k in ("job", "title", "runs", "phase", "colour")} for j in jobs]
    work.mkdir(parents=True, exist_ok=True)
    (work / "frames.pkl").write_bytes(pickle.dumps({"frames": S.frames, "meta": meta, "queue": queue}))
    (work / "model.txt").write_text(str(xml))
    if a.still:
        tmp = pathlib.Path(tempfile.mkdtemp())
        for i in [int(x) for x in a.still.split(",") if x]:
            i = min(i, len(S.frames) - 1)
            render_range(str(work / "frames.pkl"), str(xml), str(tmp), i, i + 1, a.width, a.height)
            Image.open(tmp / f"{i:05d}.jpg").save(OUT / f"still_{i:05d}.png")
            print("wrote", OUT / f"still_{i:05d}.png")
        return
    if a.video:
        jd = work / "jpg"
        shutil.rmtree(jd, ignore_errors=True)
        jd.mkdir(parents=True)
        n = len(S.frames)
        cuts = np.linspace(0, n, a.workers + 1).astype(int)
        procs = [subprocess.Popen([sys.executable, __file__, "--render-range", f"{cuts[k]}:{cuts[k + 1]}",
                                   "--width", str(a.width), "--height", str(a.height)])
                 for k in range(a.workers)]
        for p in procs:
            if p.wait() != 0:
                raise RuntimeError("a render worker failed")
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ff, "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", str(jd / "%05d.jpg"),
                        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
                        "-movflags", "+faststart", a.video], check=True)
        print("wrote", a.video, f"{os.path.getsize(a.video) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
