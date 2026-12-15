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
bambu_slice.py's presets (from-scratch/sliced/).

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
    "datum B": ((-1, -7), (1, 1), 0.0),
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
KIT_HALF = (0.28, 0.15, 0.002)
DOSER_AT = np.array([-0.52, 0.02])      # where the finished doser is shown, behind the arm (J1 can't turn there)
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
        dict(job="small-parts", title="Pinions, tap collar and base, cap, C-clips, splice", runs=1,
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
            lv.append(geom_mesh(f"lv_{j['job']}_{k}", j["colour"], name=f"lv_{j['job']}_{k}"))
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
    (pp, pR), (mp, mR), (cp, cR) = TRAY_PLATE, MOTOR0, CLIP0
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
            paths.append(save_mesh(cut, f"lv_{j['job']}_{k}", 30000))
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
        b["asset"] = save_mesh(b["piece"].mesh, "pc_" + b["mesh"], 30000)
    return out


def load_doser() -> list[dict] | None:
    """short_doser.py's assembly, as {path (mm STL), rgba, pos (m), R}, turned and moved to DOSER_AT."""
    f = SD / "assembly.json"
    if not f.exists():
        return None
    a = json.loads(f.read_text())
    parts = a["parts"] if isinstance(a, dict) else a
    out = []
    Rw = st.rotz(DOSER_YAW)
    lo = None
    for prt in parts:
        path = SD / prt["stl"] if not os.path.isabs(prt["stl"]) else pathlib.Path(prt["stl"])
        T = np.array(prt["T"], float) if "T" in prt else np.eye(4)
        out.append(dict(path=str(path), rgba=prt.get("rgba", "0.93 0.45 0.12 1"), T=T))
    import trimesh
    allv = []
    for o in out:
        mm = trimesh.load(o["path"], force="mesh")
        allv.append(mm.vertices @ o["T"][:3, :3].T + o["T"][:3, 3])
    V = np.vstack(allv) / 1000
    lo, hi = V.min(0), V.max(0)
    c = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    for o in out:
        R = Rw @ o["T"][:3, :3]
        o["R"], o["pos"] = R, np.r_[DOSER_AT, 0.0] + Rw @ (o["T"][:3, 3] / 1000 - c)
        mm = trimesh.load(o["path"], force="mesh")
        if len(mm.faces) > 40000:
            o["path"] = save_mesh(mm, "ds_" + pathlib.Path(o["path"]).stem, 40000)
    return out
