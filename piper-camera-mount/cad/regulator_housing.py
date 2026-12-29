#!/usr/bin/env python3
"""Printed housing for a Pololu D36V28F5 step-down regulator: 12 V in, 5 V out to the Pi 5.

The pod on power/README.md's 12 V route. The lead from the base of the arm comes in at one end,
a USB-C plug pigtail leaves at the other, and the board sits between them on two standoffs.
The parts are:

    base     floor, walls, two standoffs over M2 nut traps, and an end block with a cable clamp
             at each end
    lid      2 mm plate with vent slots, held by two M2 screws into nut slots in the end blocks
    clamps   2 x clamp bar, each held by two M2 screws into nut slots. The bar is reversible:
             ridge down it grips 0.8 to 3.2 mm (two loose 20 AWG wires, a 3 mm cable), flat
             face down 3.2 to 5.6 mm (a 4 to 6 mm two-core lead, or the 4.5 mm jacket of the
             USB-C pigtail cut from an Adafruit 4473), so its screws only travel 2.4 mm

Pod frame: X along the pod (12 V in at -X, 5 V out at +X), Y across (the board's pin edge
toward -Y), Z up from the underside, which is the mounting face. The board sits as Pololu's
STEP has it, which is the top view of Pololu's drawing: inductor and capacitors up, the six
pins along its y = 0 edge (EN, VIN, GND, GND, VOUT, and PG beside EN). All six are on one
edge, so the pod runs along that edge: VIN and its GND toward the inlet, VOUT and its GND
toward the outlet, and a 5 mm gutter between the pins and the wall for the joints and bends.

There is no room for it on the carrier (placement_check() has the numbers), so it rides on the
arm side of the J6 service loop: two zip ties round the link through the grooves under the
bays, or two M2.5 screws into a flat face.

Pololu's STEP is downloaded into cad/.cache/ at run time, as reference.py does with AgileX's,
and is only used for the checks and renders. Nothing from it goes into the exports.

    python regulator_housing.py               # build, check, export, render
    python regulator_housing.py --check-only  # checks only, write nothing
"""
from __future__ import annotations

import argparse
import json
import math
import urllib.request
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path

import cadquery as cq
import numpy as np

import piper_mount as pm
import reference

HERE = Path(__file__).resolve().parent
EXPORTS = HERE.parent / "exports"
RENDERS = HERE.parent / "renders"
BOARDS = {
    "d36v28f5": {
        "part": "Pololu D36V28F5, 5 V 3.2 A step-down (#3782)", "short": "D36V28F5",
        "step_url": "https://www.pololu.com/file/0J1660/d36v28fx-step-down-voltage-regulators.step",
        "step_sha256": "78e0d5084186903f29fc2c422b7a39790b7cdc6ef16312d105acf9b9ac1f8eff",   # as fetched 2026-11-28
        "drawing_url": "https://www.pololu.com/file/0J1659/d36v28fx-step-down-voltage-regulators-dimensions.pdf",
        "suffix": ""},
    # Borrowed from the powder doser (29 December 2026). Pololu's file is byte-identical to the copy in
    # powder-doser's hardware/vendor-files/pololu-2858-d24v22f5/cad/.
    "d24v22f5": {
        "part": "Pololu D24V22F5, 5 V 2.5 A step-down (#2858)", "short": "D24V22F5",
        "step_url": "https://www.pololu.com/file/0J1413/d24v22fx-step-down-voltage-regulator.step",
        "step_sha256": "f887d4ee47b068fcd9935b71d46f82366295e2eb7c5a464b5db8aac8bf2ac266",   # as fetched 2026-12-29
        "drawing_url": "https://www.pololu.com/file/0J1031/d24v22fx-step-down-voltage-regulator-dimension-diagram.pdf",
        "suffix": "_d24v22f5"},
}
BOARD_URL = BOARDS["d36v28f5"]["step_url"]
BOARD_SHA256 = BOARDS["d36v28f5"]["step_sha256"]
DRAWING_URL = BOARDS["d36v28f5"]["drawing_url"]


def fetch_board(key: str = "d36v28f5") -> Path:
    b = BOARDS[key]
    reference.CACHE.mkdir(exist_ok=True)
    path = reference.CACHE / b["step_url"].rsplit("/", 1)[1]
    if not path.exists():
        req = urllib.request.Request(b["step_url"], headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    digest = reference.sha256(path)
    if digest != b["step_sha256"]:
        raise SystemExit(f"{path.name}: sha256 {digest}, expected {b['step_sha256']}; Pololu may have changed it")
    return path


@lru_cache(maxsize=None)
def board_solid(key: str = "d36v28f5") -> cq.Solid:
    """Pololu's model, one solid. D36V28F5: PCB at z = 0..1.575, parts to 7.675 above and 1.1 below.
    D24V22F5: PCB at z = 0..1.02, parts to 7.119 above and 1.1 below."""
    return cq.importers.importStep(str(fetch_board(key))).solids().vals()[0]


@dataclass
class Params:
    board: str = "d36v28f5"         # a key of BOARDS; params_for() sets the fields below for it
    # --- D36V28F5, from Pololu's STEP (which matches the dimension drawing) ---------------------
    board_x: float = 17.78          # along the pin edge (0.7 in)
    board_y: float = 20.32          # 0.8 in
    pcb_t: float = 1.575
    top_h: float = 6.1              # tallest part above the PCB: an output capacitor
    bot_h: float = 1.1              # deepest below it: the controller
    holes: tuple = ((2.159, 2.159), (15.621, 18.161))      # Ø2.18, for M2
    pin_y: float = 1.27
    pins: tuple = (("EN", 6.35), ("VIN", 8.89), ("GND in", 11.43), ("GND out", 13.97), ("VOUT", 16.51))
    pg: tuple = (6.35, 3.81)
    m25_a: tuple | None = None      # M2.5 hole (A), board frame; None: under the far corner by x = 1.6

    # --- shell ---------------------------------------------------------------------------------
    wall: float = 2.0               # side walls
    floor: float = 2.0
    lid_t: float = 2.0
    standoff_h: float = 3.0         # 1.9 mm under the controller, 2 mm under trimmed joints
    standoff_d: float = 5.0         # where the board sits: clear of its parts round the holes
    standoff_base_d: float = 6.2    # round the nut pocket, below the board's parts
    gutter: float = 5.0             # pin edge to the wall: joints and wire bends
    side_c: float = 1.0             # the other long edge to the wall (edge tolerance is 0.3)
    end_c: float = 1.0              # board ends to the bays
    lid_c: float = 1.0              # tallest part to the lid
    bay: float = 4.6                # between each end wall and the board: wire turns, zip-tie groove
    bay_floor: float = 3.4          # floor top in the bays, 1.6 mm over the zip-tie grooves
    corner_r: float = 2.5           # vertical outside edges
    edge_ch: float = 0.6            # chamfer on the bed-side and top edges

    # --- clamps (both ends alike, mirrored about X = 0) ------------------------------------------
    ch_y: float = -4.5              # channel axis: toward the pin side, clear of the lid screw
    ch_w: float = 6.4               # a 6 mm lead with 0.2 mm each side
    ch_floor: float = 2.2           # rib roots
    rib_h: float = 0.6
    rib_pitch: float = 2.0
    gap_min: float = 0.8            # clamped gap, channel rib tips to bar
    gap_max: float = 5.6
    bar_w: float = 6.0              # along the cable
    bar_t: float = 2.2
    bar_len: float = 17.6
    ridge_w: float = 5.6
    clamp_s: float = 6.4            # screw axes from the channel axis: 1 mm of wall past the nut slot
    pocket_c: float = 0.3           # bar to pocket, each side
    outer_wall: float = 1.6         # outside the clamp pocket
    inner_wall: float = 1.6         # between the pocket and the inside: the box's end wall

    # --- fasteners -----------------------------------------------------------------------------
    m2_clear_d: float = 2.4
    m2_nut_af: float = 4.3          # 4.0 + 0.3
    m2_nut_h: float = 1.6
    m2_slot_h: float = 1.9
    m25_clear_d: float = 2.8
    board_screw_len: float = 6.0
    clamp_screw_len: float = 8.0
    lid_screw_len: float = 6.0
    lid_screw_y: float = 10.5

    # --- zip ties and vents --------------------------------------------------------------------
    tie_w: float = 4.0              # 2.5 to 3.6 mm ties
    tie_d: float = 1.8              # up to 1.5 mm thick
    tie_in: float = 0.6             # groove starts this far into the bay: clear of the channel's floor
    vent_w: float = 1.6             # finger-safe
    lid_vents: int = 6
    wall_vents: int = 5

    # ------------------------------------------------------------------------------------------
    @property
    def w_in(self) -> float:
        return self.gutter + self.board_y + self.side_c

    @property
    def W(self) -> float:
        return self.w_in + 2 * self.wall

    @property
    def pocket_x(self) -> float:
        return self.bar_w + 2 * self.pocket_c

    @property
    def end_len(self) -> float:
        return self.outer_wall + self.pocket_x + self.inner_wall

    @property
    def L(self) -> float:
        return 2 * (self.end_len + self.bay + self.end_c) + self.board_x

    @property
    def z_pcb(self) -> float:
        """Underside of the board."""
        return self.floor + self.standoff_h

    @property
    def z_lid(self) -> float:
        """Underside of the lid."""
        return self.z_pcb + self.pcb_t + self.top_h + self.lid_c

    @property
    def H(self) -> float:
        return self.z_lid + self.lid_t

    @property
    def board_origin(self) -> cq.Vector:
        return cq.Vector(-self.L / 2 + self.end_len + self.bay + self.end_c, -self.w_in / 2 + self.gutter, self.z_pcb)

    @property
    def x_in(self) -> float:
        """Inside face of the inlet end wall; the outlet's is at -x_in."""
        return -self.L / 2 + self.end_len

    # clamp heights
    @property
    def z_rib(self) -> float:
        return self.ch_floor + self.rib_h

    @property
    def ridge_h(self) -> float:
        """Ridge (with its ribs) under the bar: the same screw travel serves both faces."""
        return (self.gap_max - self.gap_min) / 2

    @property
    def gap_split(self) -> float:
        return self.gap_min + self.ridge_h

    @property
    def z_shoulder(self) -> float:
        """The bar bottoms out here at gap_min (ridge down) or gap_split (flat face down)."""
        return self.z_rib + self.gap_split

    @property
    def x_pocket(self) -> tuple[float, float]:
        """Inlet clamp pocket, X range; the outlet's is its mirror."""
        x0 = -self.L / 2 + self.outer_wall
        return x0, x0 + self.pocket_x

    @property
    def x_clamp(self) -> float:
        return sum(self.x_pocket) / 2

    @property
    def y_pocket(self) -> tuple[float, float]:
        h = self.bar_len / 2 + self.pocket_c
        return self.ch_y - h, self.ch_y + h

    @property
    def z_clamp_nut(self) -> float:
        """Top of the clamp nut slots: 1 mm under the shoulders. The screws pull the nuts up to it."""
        return self.z_shoulder - 1.0

    @property
    def z_board_nut(self) -> float:
        """Top of the board's nut pockets: the M2 x 6's tip just past the nut."""
        return self.z_pcb + self.pcb_t - self.board_screw_len + self.m2_nut_h + 0.05

    @property
    def z_lid_nut(self) -> float:
        """Top of the lid nut slots: the screw's tip 0.5 mm past the nut."""
        return self.H - self.lid_screw_len + self.m2_nut_h + 0.5

    @property
    def tie_x(self) -> tuple[float, float]:
        """Inlet zip-tie groove, X range."""
        x0 = self.x_in + self.tie_in
        return x0, x0 + self.tie_w


def params_for(board: str) -> Params:
    """Params for a board in BOARDS. The shell, clamps and fasteners are the same for both; only the
    board's outline, holes, pins and heights change, and with them the pod's width and length."""
    if board == "d36v28f5":
        return Params()
    if board == "d24v22f5":
        # From Pololu's STEP, which matches the dimension diagram (0.7 x 0.7 in; Ø2.18 holes 0.52 in apart
        # both ways). Pin order from the labels in Pololu's photo (picture 0J6802) and on the PCB:
        # PG, EN, VIN, GND, VOUT along the y = 0 edge at 0.1 in, and a second GND off that row.
        # The 12 V lead's ground goes to that second GND, which faces the inlet; the pigtail's to the
        # GND in the row, beside VOUT.
        return Params(board="d24v22f5", board_x=17.78, board_y=17.78, pcb_t=1.02, top_h=6.1, bot_h=1.1,
                      holes=((15.494, 2.286), (2.286, 15.494)), pin_y=1.27,
                      pins=(("PG", 1.27), ("EN", 3.81), ("VIN", 6.35), ("GND out", 8.89), ("VOUT", 11.43),
                            ("GND in", 1.27, 11.938)),
                      pg=(1.27, 1.27), m25_a=(15.9, 15.2))
    raise SystemExit(f"unknown board {board!r}; one of {', '.join(BOARDS)}")


def pin_xy(p: Params, name: str) -> tuple[float, float]:
    o = p.board_origin
    row = {r[0]: r[1:] for r in p.pins}[name]
    return o.x + row[0], o.y + (row[1] if len(row) > 1 else p.pin_y)


def hole_xy(p: Params) -> list[tuple[float, float]]:
    o = p.board_origin
    return [(o.x + x, o.y + y) for x, y in p.holes]


def m25_xy(p: Params) -> list[tuple[float, float]]:
    """The two M2.5 holes for a flat face, diagonally apart: (A) under the board's corner away from
    the pins (screw the base down before the board goes in), (B) in the gutter by the outlet."""
    o = p.board_origin
    ax, ay = p.m25_a if p.m25_a else (1.6, p.board_y - 1.3)
    return [(o.x + ax, o.y + ay), (o.x + p.board_x - 2.2, -p.w_in / 2 + p.gutter / 2)]


# --- helpers ---------------------------------------------------------------------------------

box = pm.box
cyl_z = pm.cyl_z


def hex_z(af, z0, z1, x, y, flats_x: bool = False) -> cq.Workplane:
    """Hex prism along Z; flats face +/-Y (a nut that slides in along X), or +/-X."""
    h = cq.Workplane("XY").polygon(6, af / math.cos(math.pi / 6)).extrude(z1 - z0)
    if flats_x:
        h = h.rotate((0, 0, 0), (0, 0, 1), 30)
    return h.translate((x, y, z0))


def mirror_x(wp: cq.Workplane) -> cq.Workplane:
    return wp.mirror("YZ")


def both_ends(wp: cq.Workplane) -> cq.Workplane:
    return wp.union(mirror_x(wp))


def compound(shapes) -> cq.Workplane:
    vals = [s.val() if isinstance(s, cq.Workplane) else s for s in shapes]
    return cq.Workplane("XY").add(cq.Compound.makeCompound(vals))


def ribs_y(x0, x1, y0, y1, z, h, pitch, phase=0.0) -> cq.Workplane:
    """Triangular ribs running along Y on the plane z, between x0 and x1, pointing up. The flanks
    are at 45 degrees, so they print either way up."""
    out = None
    n = int((x1 - x0 - 2 * h) // pitch) + 1
    start = (x0 + x1) / 2 - (n - 1) * pitch / 2 + phase
    for i in range(n):
        xc = start + i * pitch
        if xc - h < x0 - 1e-6 or xc + h > x1 + 1e-6:
            continue
        r = (cq.Workplane("XZ").polyline([(xc - h, z), (xc + h, z), (xc, z + h)]).close()
             .extrude(-(y1 - y0)).translate((0, y0, 0)))
        out = r if out is None else out.union(r)
    return out


def vent_slot_y(x, z0, z1, w, y0, y1) -> cq.Workplane:
    """A vertical slot through a wall that runs along X, pointed on top at 45 degrees, so it
    prints without bridging."""
    pts = [(x - w / 2, z0), (x + w / 2, z0), (x + w / 2, z1), (x, z1 + w / 2), (x - w / 2, z1)]
    return cq.Workplane("XZ").polyline(pts).close().extrude(-(y1 - y0)).translate((0, y0, 0))


# --- printed parts -----------------------------------------------------------------------------

def make_base(p: Params) -> cq.Workplane:
    L, W, H = p.L, p.W, p.H
    xi0, xi1 = p.x_in, -p.x_in
    part = box(-L / 2, L / 2, -W / 2, W / 2, 0, H).edges("|Z").fillet(p.corner_r)
    part = part.faces("<Z").chamfer(p.edge_ch).faces(">Z").chamfer(p.edge_ch)
    # The lid's place: everything between the two clamp pockets, from the lid's underside up.
    lid_x0 = p.x_pocket[1]
    part = part.cut(box(lid_x0, -lid_x0, -W, W, p.z_lid, H + 1))
    part = part.cut(box(xi0, xi1, -p.w_in / 2, p.w_in / 2, p.floor, p.z_lid + 1))
    bay = box(xi0, xi0 + p.bay, -p.w_in / 2, p.w_in / 2, p.floor - 0.1, p.bay_floor)
    part = part.union(both_ends(bay))                           # bay floors, over the zip-tie grooves
    # Standoffs: a wider foot round each nut pocket, under the board's parts.
    for x, y in hole_xy(p):
        part = part.union(cyl_z(p.standoff_base_d, p.floor - 0.1, p.floor + 1.0, x, y))
        part = part.union(cyl_z(p.standoff_d, p.floor - 0.1, p.z_pcb, x, y))
    # End blocks: clamp pocket, channel, screw holes and nut slots; the lid's ear recess and screw.
    (px0, px1), (py0, py1) = p.x_pocket, p.y_pocket
    ends = box(px0, px1, py0, py1, p.z_shoulder, H + 1)
    ends = ends.union(box(-L / 2 - 1, xi0 + 1, p.ch_y - p.ch_w / 2, p.ch_y + p.ch_w / 2, p.ch_floor, H + 1))
    z1 = p.z_clamp_nut
    for sy in (-1, 1):
        y = p.ch_y + sy * p.clamp_s
        ends = ends.union(cyl_z(p.m2_clear_d, -1, p.z_shoulder + 1, p.x_clamp, y))
        ends = ends.union(box(-L / 2 - 1, p.x_clamp, y - p.m2_nut_af / 2, y + p.m2_nut_af / 2, z1 - p.m2_slot_h, z1))
        ends = ends.union(hex_z(p.m2_nut_af, z1 - p.m2_slot_h, z1, p.x_clamp, y))
    ends = ends.union(box(px0, px1 + p.inner_wall, py1 + 1.2, W / 2 + 1, p.z_lid, H + 1))      # ear recess
    xl, yl, zl = p.x_clamp, p.lid_screw_y, p.z_lid_nut
    ends = ends.union(cyl_z(p.m2_clear_d, zl - p.m2_slot_h - 2.0, H + 1, xl, yl))
    ends = ends.union(box(xl - p.m2_nut_af / 2, xl + p.m2_nut_af / 2, yl, W / 2 + 1, zl - p.m2_slot_h, zl))
    ends = ends.union(hex_z(p.m2_nut_af, zl - p.m2_slot_h, zl, xl, yl, flats_x=True))
    tx0, tx1 = p.tie_x
    ends = ends.union(box(tx0, tx1, -W, W, -1, p.tie_d))        # zip-tie groove under the bay
    part = part.cut(both_ends(ends))
    rib = ribs_y(px0, px1, p.ch_y - p.ch_w / 2 - 0.01, p.ch_y + p.ch_w / 2 + 0.01, p.ch_floor, p.rib_h, p.rib_pitch)
    part = part.union(both_ends(rib))
    # Board screws: clearance up through the standoffs, M2 nuts in hex pockets from below.
    for x, y in hole_xy(p):
        part = part.cut(cyl_z(p.m2_clear_d, -1, p.z_pcb + 1, x, y))
        part = part.cut(hex_z(p.m2_nut_af, -1, p.z_board_nut, x, y, flats_x=True))
    for x, y in m25_xy(p):                                      # M2.5 holes for a flat face
        part = part.cut(cyl_z(p.m25_clear_d, -1, p.bay_floor + 1, x, y))
    # Wall vents along both sides: from under the board up past it.
    o = p.board_origin
    pitch = (p.board_x - 4.0) / (p.wall_vents - 1)
    for i in range(p.wall_vents):
        part = part.cut(vent_slot_y(o.x + 2.0 + i * pitch, p.floor + 0.6, p.z_pcb + p.pcb_t + 2.0, p.vent_w, -W, W))
    return part


def make_lid(p: Params) -> cq.Workplane:
    L, W, H = p.L, p.W, p.H
    c = 0.15                                                    # to the base, each side
    x0 = p.x_pocket[1]                                          # the pockets' inner faces
    (px0, px1), (py0, py1) = p.x_pocket, p.y_pocket
    lid = box(x0 + c, -x0 - c, -W / 2, W / 2, p.z_lid, H)
    lid = lid.union(both_ends(box(px0 + c, x0 + c + 0.01, py1 + 1.2 + c, W / 2, p.z_lid, H)))    # ears
    lid = lid.faces(">Z").chamfer(p.edge_ch)
    # A lip inside the walls, and a tongue in each end wall's cable slot, down to just over a 6 mm lead.
    xi0, xi1 = p.x_in, -p.x_in
    lc, lip_h, lip_t = 0.2, 1.5, 1.2
    lip = box(xi0 + lc, xi1 - lc, -p.w_in / 2 + lc, p.w_in / 2 - lc, p.z_lid - lip_h, p.z_lid + 0.01)
    lip = lip.cut(box(xi0 + lc + lip_t, xi1 - lc - lip_t, -p.w_in / 2 + lc + lip_t, p.w_in / 2 - lc - lip_t,
                      p.z_lid - lip_h - 1, p.z_lid + 1))
    lip = lip.cut(box(-L, L, p.ch_y - p.ch_w / 2 - 0.3, p.ch_y + p.ch_w / 2 + 0.3, 0, H))
    lid = lid.union(lip)
    tongue = box(px1 + c, xi0 - c, p.ch_y - p.ch_w / 2 + c, p.ch_y + p.ch_w / 2 - c, p.z_rib + 6.4, p.z_lid + 0.01)
    lid = lid.union(both_ends(tongue))
    lid = lid.cut(both_ends(cyl_z(p.m2_clear_d, p.z_lid - 1, H + 1, p.x_clamp, p.lid_screw_y)))
    o = p.board_origin
    pitch = (p.board_x - 2.0) / (p.lid_vents - 1)
    for i in range(p.lid_vents):                                # vent slots over the board
        x = o.x + 1.0 + i * pitch
        lid = lid.cut(box(x - p.vent_w / 2, x + p.vent_w / 2, o.y + 1.5, o.y + p.board_y - 1.5, p.z_lid - 2, H + 1))
    return lid


def make_bar_local(p: Params) -> cq.Workplane:
    """One clamp bar in its print pose: flat face down on z = 0, ridge up. X along the cable."""
    hw, hl = p.bar_w / 2, p.bar_len / 2
    bar = box(-hw, hw, -hl, hl, 0, p.bar_t).edges("|Z").fillet(1.0)
    body_h = p.ridge_h - p.rib_h
    bar = bar.union(box(-hw, hw, -p.ridge_w / 2, p.ridge_w / 2, p.bar_t - 0.01, p.bar_t + body_h))
    bar = bar.union(ribs_y(-hw, hw, -p.ridge_w / 2, p.ridge_w / 2, p.bar_t + body_h - 0.01, p.rib_h + 0.01,
                           p.rib_pitch, phase=p.rib_pitch / 2))
    for sy in (-1, 1):
        bar = bar.cut(cyl_z(p.m2_clear_d, -1, p.bar_t + 1, 0, sy * p.clamp_s))
    return bar


def ridge_down(p: Params, gap: float) -> bool:
    return gap < p.gap_split - 1e-9


def bar_z(p: Params, gap: float) -> tuple[float, float]:
    """(underside, top) of the bar's plate at a clamped gap."""
    zb = p.z_rib + gap + (p.ridge_h if ridge_down(p, gap) else 0.0)
    return zb, zb + p.bar_t


def place_bar(p: Params, end: int, gap: float) -> cq.Workplane:
    """The bar in its pocket at a clamped gap (channel rib tips to the bar's face)."""
    bar = make_bar_local(p)
    if ridge_down(p, gap):
        bar = bar.rotate((0, 0, 0), (1, 0, 0), 180).translate((0, 0, p.bar_t))
    bar = bar.translate((p.x_clamp, p.ch_y, bar_z(p, gap)[0]))
    return bar if end < 0 else mirror_x(bar)


# --- what goes in it (renders and checks only) --------------------------------------------------

CABLES = {"inlet": ("12 V lead, two-core, 5 mm", 5.0, 4.3),             # name, OD, clamped gap
          "outlet": ("USB-C pigtail: Adafruit 4473 (USB-A to C, 0.3 m) cut to 15-20 cm, 4.5 mm jacket, "
                     "24 AWG red VBUS to VOUT, black to GND, data wires trimmed", 4.5, 3.9)}


def place_board(p: Params) -> cq.Workplane:
    return cq.Workplane("XY").add(board_solid(p.board).translate(p.board_origin))


def tube(pts, d) -> cq.Solid:
    vs = [cq.Vector(*q) for q in pts]
    edge = cq.Edge.makeSpline(vs)
    circ = cq.Wire.makeCircle(d / 2, vs[0], edge.tangentAt(0))
    return cq.Solid.sweep(circ, [], cq.Wire.assembleEdges([edge]), True, False)


def make_cables(p: Params, cut_by: cq.Workplane) -> dict[str, cq.Workplane]:
    """Short stubs: each cable from 14 mm outside the pod to 1 mm inside its end wall, cut by the
    base, bar and lid (so it shows squeezed in the clamp), and its conductors on to the pins:
    insulation to 1 mm above the board, then the trimmed lead and a solder fillet under it."""
    out = {}
    o = p.board_origin
    z_top = o.z + p.pcb_t
    for key, end in (("inlet", -1), ("outlet", 1)):
        _, d, _ = CABLES[key]
        x_out, x_end = -p.L / 2 - 14.0, p.x_in + 1.0
        c = cq.Workplane("YZ").circle(d / 2).extrude(x_end - x_out).translate((x_out, p.ch_y, p.z_rib + d / 2))
        c = c if end < 0 else mirror_x(c)
        out[f"{key}_cable"] = c.cut(cut_by)
    red, black, leads, joints = [], [], [], []
    for name, sx, dy in (("VIN", -1, 0.9), ("GND in", -1, -0.9), ("VOUT", 1, -0.9), ("GND out", 1, 0.9)):
        x_pin, y_pin = pin_xy(p, name)
        d = 1.6 if sx < 0 else 1.1
        zc = p.z_rib + CABLES["inlet" if sx < 0 else "outlet"][1] / 2
        x0 = sx * (-p.x_in - 1.0)
        if sx < 0 and y_pin > o.y + p.pin_y + 1.0:
            # Off the pin row, at the inlet end (the D24V22F5's second GND): straight in over the edge.
            pts = [(x0, p.ch_y + dy, zc), (x0 + 2.5, p.ch_y + dy + 1.5, zc + 1.0), (o.x - 2.0, y_pin, z_top + 3.2),
                   (x_pin - 0.6, y_pin, z_top + 2.4), (x_pin, y_pin, z_top + 1.0)]
        elif sx < 0:
            y_g = -p.w_in / 2 + p.gutter / 2 + (0.9 if name == "VIN" else -0.5)
            pts = [(x0, p.ch_y + dy, zc), (x0 + 3.0, p.ch_y + dy - 1.0, zc + 1.2), (x0 + 6.5, y_g, z_top + 2.6),
                   (x_pin - 4.0, y_g, z_top + 3.0), (x_pin - 1.6, y_g + 1.4, z_top + 3.0),
                   (x_pin, y_pin - 0.3, z_top + 2.0), (x_pin, y_pin, z_top + 1.0)]
        else:
            pts = [(x0, p.ch_y + dy, zc), (x0 - 2.5, p.ch_y + dy * 0.6, zc + 1.5),
                   (x_pin + 2.0, y_pin + (-0.3 if name == "VOUT" else 0.3), z_top + 3.0),
                   (x_pin, y_pin, z_top + 2.0), (x_pin, y_pin, z_top + 1.0)]
        (red if name in ("VIN", "VOUT") else black).append(tube(pts, d))
        leads.append(cq.Solid.makeCylinder(0.4, p.pcb_t + 2.0, cq.Vector(x_pin, y_pin, o.z - 1.0), cq.Vector(0, 0, 1)))
        joints.append(cq.Solid.makeCone(0.95, 0.4, 1.0, cq.Vector(x_pin, y_pin, o.z), cq.Vector(0, 0, -1)))
    out["wires_pos"] = compound(red)
    out["wires_neg"] = compound(black)
    out["joints"] = compound(leads + joints)
    return out


# --- fasteners (nominal ISO sizes) ---------------------------------------------------------------

PAN = {"M2": (4.0, 1.6), "M2.5": (5.0, 2.0)}       # ISO 7045 M2; DIN 7985 M2.5, the nylon kit's taller head
NUT = {"M2": (4.0, 1.6)}                           # ISO 4032


def pan_screw(size: str, length: float, seat: cq.Vector) -> cq.Solid:
    """Head on top of `seat`, shank down."""
    dk, k = PAN[size]
    head = cq.Solid.makeCylinder(dk / 2, k, seat, cq.Vector(0, 0, 1))
    shank = cq.Solid.makeCylinder(float(size[1:]) / 2, length, seat, cq.Vector(0, 0, -1))
    return head.fuse(shank)


def nut(x, y, z_top, flats_x=False) -> cq.Solid:
    af, m = NUT["M2"]
    return hex_z(af, z_top - m, z_top, x, y, flats_x).cut(cyl_z(2.0, z_top - m - 1, z_top + 1, x, y)).val()


def fasteners(p: Params, gaps: dict[str, float]) -> dict[str, cq.Workplane]:
    """Every M2 screw and nut in its assembled place, by joint, and the two M2.5 heads on the floor."""
    o = p.board_origin
    g = {k: [] for k in ("board_screws", "clamp_screws", "lid_screws", "board_nuts", "clamp_nuts", "lid_nuts")}
    for x, y in hole_xy(p):
        g["board_screws"].append(pan_screw("M2", p.board_screw_len, cq.Vector(x, y, o.z + p.pcb_t)))
        g["board_nuts"].append(nut(x, y, p.z_board_nut, flats_x=True))
    for key, end in (("inlet", -1), ("outlet", 1)):
        top = bar_z(p, gaps[key])[1]
        x = p.x_clamp if end < 0 else -p.x_clamp
        for sy in (-1, 1):
            y = p.ch_y + sy * p.clamp_s
            g["clamp_screws"].append(pan_screw("M2", p.clamp_screw_len, cq.Vector(x, y, top)))
            g["clamp_nuts"].append(nut(x, y, p.z_clamp_nut))
        g["lid_screws"].append(pan_screw("M2", p.lid_screw_len, cq.Vector(x, p.lid_screw_y, p.H)))
        g["lid_nuts"].append(nut(x, p.lid_screw_y, p.z_lid_nut, flats_x=True))
    out = {k: compound(v) for k, v in g.items()}
    out["m25"] = compound([pan_screw("M2.5", p.floor + 4.0, cq.Vector(x, y, p.floor)) for x, y in m25_xy(p)])
    return out


def build(p: Params) -> dict[str, cq.Workplane]:
    gaps = {k: v[2] for k, v in CABLES.items()}
    base, lid = make_base(p), make_lid(p)
    bar_in, bar_out = place_bar(p, -1, gaps["inlet"]), place_bar(p, 1, gaps["outlet"])
    parts = {"base": base, "lid": lid, "bar_in": bar_in, "bar_out": bar_out, "board": place_board(p)}
    parts.update(make_cables(p, compound([base, lid, bar_in, bar_out])))
    parts.update(fasteners(p, gaps))
    return parts


PRINTED = ("base", "lid", "bar_in", "bar_out")
ORANGE = pm.ORANGE
STEEL = (0.72, 0.72, 0.74)
COLORS = {"base": ORANGE, "lid": (0.96, 0.58, 0.20), "bar_in": (0.80, 0.33, 0.08), "bar_out": (0.80, 0.33, 0.08),
          "board": (0.12, 0.48, 0.25), "inlet_cable": (0.10, 0.10, 0.11), "outlet_cable": (0.30, 0.30, 0.32),
          "wires_pos": (0.80, 0.10, 0.10), "wires_neg": (0.12, 0.12, 0.12), "joints": (0.78, 0.78, 0.80),
          "board_screws": STEEL, "clamp_screws": STEEL, "lid_screws": STEEL, "board_nuts": (0.55, 0.55, 0.58),
          "clamp_nuts": (0.55, 0.55, 0.58), "lid_nuts": (0.55, 0.55, 0.58), "m25": (0.15, 0.15, 0.16)}


# --- checks ----------------------------------------------------------------------------------------

def run_checks(p: Params, parts: dict) -> dict:
    ov, gap = pm.overlap, pm.gap
    res: dict = {"overlap_mm3": {}, "gap_mm": {}}
    pairs = [("base", "lid"), ("base", "bar_in"), ("base", "bar_out"), ("lid", "bar_in"), ("lid", "bar_out"),
             ("board", "base"), ("board", "lid"), ("board", "board_screws"), ("board", "m25"), ("joints", "base"),
             ("wires_pos", "lid"), ("wires_neg", "lid"), ("wires_pos", "base"), ("wires_neg", "base"),
             ("board_screws", "base"), ("clamp_screws", "base"), ("clamp_screws", "bar_in"),
             ("clamp_screws", "bar_out"), ("lid_screws", "lid"), ("lid_screws", "base"), ("board_nuts", "base"), ("clamp_nuts", "base"),
             ("lid_nuts", "base")]
    for a, b in pairs:
        res["overlap_mm3"][f"{a} vs {b}"] = round(ov(parts[a], parts[b]), 3)
    # The board touches only the standoff tops; the rest of the base is measured without them.
    o = p.board_origin
    shell = parts["base"]
    for x, y in hole_xy(p):
        shell = shell.cut(cyl_z(p.standoff_base_d + 0.4, p.floor - 0.5, p.z_pcb + 0.5, x, y))
    b = parts["board"]
    res["gap_mm"]["board to the lid (tallest capacitor)"] = round(gap(b, parts["lid"]), 3)
    res["gap_mm"]["board to the base, standoffs aside"] = round(gap(b, shell), 3)
    res["gap_mm"]["board edge to the side wall, away from the pins"] = round(p.w_in / 2 - (o.y + p.board_y), 3)
    res["gap_mm"]["board's pin edge to the side wall (gutter)"] = p.gutter
    res["gap_mm"]["pin centres to the side wall"] = round(p.gutter + p.pin_y, 3)
    res["gap_mm"]["board ends to the end walls (bay + end clearance)"] = round(p.bay + p.end_c, 3)
    res["gap_mm"]["controller (lowest part) to the floor"] = round(p.z_pcb - p.bot_h - p.floor, 3)
    res["gap_mm"]["solder joints under the pins to the floor"] = round(gap(parts["joints"], shell), 3)
    res["gap_mm"]["M2.5 heads (DIN 7985, 2.0 mm) to the board"] = round(gap(parts["m25"], b), 3)
    res["gap_mm"]["board screw heads to the lid"] = round(gap(parts["board_screws"], parts["lid"]), 3)
    res["gap_mm"]["clamp screw heads to the lid"] = round(gap(parts["clamp_screws"], parts["lid"]), 3)
    tol = 1e-3
    res["pass"] = all(v <= tol for v in res["overlap_mm3"].values()) and \
        res["gap_mm"]["board to the lid (tallest capacitor)"] >= p.lid_c - 0.01
    return res


def clamp_report(p: Params) -> dict:
    """The clamp's range and where the M2 x 8 sits at each end of it."""
    def screw(gap):
        tip = bar_z(p, gap)[1] - p.clamp_screw_len
        nut_bottom = p.z_clamp_nut - p.m2_nut_h
        return {"tip above the underside": round(tip, 2), "tip past the nut's far face": round(nut_bottom - tip, 2)}
    rows = {}
    for label, g in (("ridge down, smallest gap", p.gap_min), ("ridge down, largest", p.gap_split - 0.01),
                     ("flat face down, smallest", p.gap_split), ("flat face down, largest", p.gap_max)):
        zb, zt = bar_z(p, g)
        ridge_top = zt + (p.ridge_h if not ridge_down(p, g) else 0.0)
        rows[label] = {"gap": round(g, 2), "bar plate z": [round(zb, 2), round(zt, 2)],
                       "highest point of bar or screw head": round(max(zt + PAN["M2"][1], ridge_top), 2), **screw(g)}
    return {
        "channel": {"width": p.ch_w, "depth from rib tips to the shoulders": round(p.z_shoulder - p.z_rib, 2),
                    "ribs": f"0.6 mm, every {p.rib_pitch:.0f} mm, in the clamp pocket", "floor under it": p.ch_floor},
        "bar": {"size": [p.bar_w, p.bar_len, p.bar_t], "ridge": f"{p.ridge_w} wide x {p.ridge_h} tall with its ribs",
                "screw spacing": 2 * p.clamp_s},
        "gap ranges (channel rib tips to the bar)": {"ridge down": [p.gap_min, round(p.gap_split, 2)],
                                                     "flat face down": [round(p.gap_split, 2), p.gap_max]},
        "which face for what": {
            "two loose 20 AWG silicone wires (1.8 mm), side by side": "ridge down, gap about 1.4",
            "3 mm cable": "ridge down, gap about 2.5",
            "4 mm cable": "flat face down, gap about 3.4",
            "4.5 mm jacket of the Adafruit 4473 pigtail (outlet)": "flat face down, gap about 3.9",
            "5 mm (the modelled 12 V lead)": "flat face down, gap about 4.3",
            "6 mm lead": "flat face down, gap about 5.2 (the channel is 6.4 wide)"},
        "pocket depth over the bar": "the bar, its screw heads and an upturned ridge all stay below the top",
        "positions": rows,
        "pull path": "cable -> channel ribs and bar -> two M2 screws and the end block; the joints only see "
                     "what gets past the clamp",
    }


def screw_list(p: Params) -> list[dict]:
    return [
        {"size": "M2", "length": p.board_screw_len, "count": 2, "head": "pan (ISO 7045 or the drawer's)",
         "nut": "M2 x 2", "where": "board onto the standoffs; nuts in hex pockets in the underside",
         "stock": "Prototyping Lab drawer"},
        {"size": "M2", "length": p.clamp_screw_len, "count": 4, "head": "pan", "nut": "M2 x 4",
         "where": "clamp bars; nuts slide into slots from the end faces",
         "stock": "not in the drawer (it has 6, 12, 18, 25): a 6 is too short for the travel, a 12 too long"},
        {"size": "M2", "length": p.lid_screw_len, "count": 2, "head": "pan", "nut": "M2 x 2",
         "where": "lid ears; nuts slide into slots from the side face", "stock": "Prototyping Lab drawer"},
        {"size": "M2.5", "length": "floor 2 mm + the face + nut", "count": 2, "head": "pan",
         "where": "only for a flat face: holes (A) under the board's far corner and (B) in the gutter, "
                  "heads inside on the floor", "stock": "nylon kit has 6, 8, 12"},
        {"size": "zip tie", "length": "300 mm (12 in) round a 66 mm link", "count": 2, "width": "2.5 to 3.6 mm",
         "where": "grooves under the bays, 4.0 x 1.8 mm"},
    ]


# --- placement on the carrier -------------------------------------------------------------------

def _rect_disk_dist(x0, x1, z0, z1, cx, cz):
    dx = np.maximum(np.maximum(x0 - cx, 0.0), cx - x1)
    dz = np.maximum(np.maximum(z0 - cz, 0.0), cz - z1)
    return np.hypot(dx, dz)


def placement_check(p: Params, parts: dict) -> dict:
    """Is there room for the pod (with both clamps) on the carrier, beside the Pi 5? The gripper
    body is a plain Ø57 cylinder from the finger plate to the flange face here (reference.py's
    flange_proxy, carried forward over the motor housing and back cover): AgileX's STEP is not
    used, so the fingers, the finger plate and the back cover's jumper sockets are not in it."""
    mp = pm.Params()
    mount = pm.build(mp)
    ax, az, R = mp.ax_x, mp.ax_z, mp.body_r
    zlo, zhi = mp.ax_z - 44.0, mp.ax_z + 44.0                  # the carrier plate's ends
    x_plate = mp.carrier_x0
    head = PAN["M2"][1]
    dims = {"L": round(p.L, 2), "W": round(p.W, 2), "H": round(p.H, 3), "H with lid screw heads": round(p.H + head, 3)}
    out: dict = {"pod (mm)": dims, "gripper model": "Ø57 cylinder proxy, y 14.48 to 64.98 (AgileX STEP not used)"}
    room_y = mp.flange_face_y - mp.collar_y1
    # A: base on the carrier plate's inner face, behind the collar, as first suggested.
    out["behind the collar, base on the plate's inner face (x = 27)"] = {
        "room along y, collar's back face (46.0) to the J6 flange face (64.98)": round(room_y, 2),
        "pod's narrower base side": dims["W"], "fits": p.W <= room_y,
        "short by": round(p.W - room_y, 2),
        "note": f"even the bare board, its 17.78 mm side along y, leaves {room_y - p.board_x:.1f} mm for walls"}
    # A': the same pocket with the pod's height along y, against the plate's inner face (its only
    # face there): slide it along z to where its footprint clears the body by 1 mm.
    clear = 1.0
    best = None
    for name, a, b in (("length along x", p.L, p.W), ("length along z", p.W, p.L)):
        z0s = np.arange(-130.0, 130.0, 0.05)
        x0 = x_plate - a
        ok = _rect_disk_dist(x0, x_plate, z0s, z0s + b, ax, az) >= R + clear
        over = np.where(ok, np.maximum(zlo - z0s, 0) + np.maximum(z0s + b - zhi, 0), np.inf)
        j = int(np.argmin(over))
        cand = (float(over[j]), name, x0, float(z0s[j]), a, b)
        if best is None or cand[0] < best[0]:
            best = cand
    over, name, x0, z0, a, b = best
    # Put the real pod there: its Z along +y from 0.5 mm behind the collar, the rest as found.
    pod = compound([parts[n] for n in ("base", "lid", "bar_in", "bar_out", "board_screws", "clamp_screws",
                                       "lid_screws")])
    pod = pod.rotate((0, 0, 0), (1, 0, 0), -90)                 # pod Z -> +y, pod Y -> -z
    if name == "length along z":
        pod = pod.rotate((0, 0, 0), (0, 1, 0), -90)
    bb = pod.val().BoundingBox()
    pod = pod.translate((x0 - bb.xmin, mp.collar_y1 + 0.5 - bb.ymin, z0 - bb.zmin))
    body = cq.Workplane("XY").add(cq.Solid.makeCylinder(R, mp.flange_face_y - mp.plate_back_y,
                                                        cq.Vector(ax, mp.plate_back_y, az), cq.Vector(0, 1, 0)))
    keepouts = {"behind the J6 flange face": box(-300, 300, mp.flange_face_y, 400, -300, 300),
                "Active Cooler intake (10 mm over the fan)": pm.place_pi(mp, pm.lbox(4.0, 56.0, 12.0, 50.0, 11.6, 21.6)),
                "clamp-screw access channels": compound([pm.cyl_x(mp.m3_head_cb_d, mp.ax_x + mp.clamp_head_seat,
                                                                   mp.carrier_x0 + mp.carrier_t, y, mp.ax_z + s * mp.clamp_r)
                                                         for s in (-1, 1) for y in mp.clamp_y])}
    others = {"gripper body": body, **{n: mount[n] for n in ("carrier", "bracket", "pod", "pi5", "pi_spacers",
                                                              "hq_mount", "hq_lens", "cm_module")}, **keepouts}
    pbb = pod.val().BoundingBox()
    out["behind the collar, pod's height along y (best case)"] = {
        "orientation": name, "fits within the carrier's outline": over <= 1e-6,
        "overhang beyond the carrier's ends (z -42.08 / 45.92)": round(over, 2),
        "pod extent x, y, z": [[round(pbb.xmin, 1), round(pbb.xmax, 1)], [round(pbb.ymin, 1), round(pbb.ymax, 1)],
                               [round(pbb.zmin, 1), round(pbb.zmax, 1)]],
        "overlap_mm3": {k: round(pm.overlap(pod, v), 2) for k, v in others.items()},
        "gap_mm": {k: round(pm.gap(pod, v), 2) for k, v in others.items() if k != "behind the J6 flange face"},
        "note": "its only face on the carrier would be its +X end (the outlet clamp) against the plate, "
                "so it would also need a new bracket off the carrier's end"}
    # B: the pockets between the ear gussets and the plate, above and below the carrier's web.
    zc, web, top = mp.ax_z, mp.web2_z, 44.0
    hyp = (mp.ax_x + mp.ear_w) + mp.ear_z1                      # x + |z - zc| along the gusset's hypotenuse
    room = x_plate + top - hyp                                  # a box in the corner by the plate: w + h <= room
    out["between the ear gussets and the plate, above or below the web"] = {
        "cross-section": f"x + |z - {zc}| >= {hyp:.2f} (gusset), x <= {x_plate} (plate), "
                         f"|z - {zc}| from {web} (web) to {top} (plate's end); y from 15 to 46",
        "largest box there, width along x + height along z": f"<= {room:.2f}",
        "pod's two smallest sides added": round(p.H + p.W, 2), "fits": p.H + p.W <= room,
        "also": "the four clamp-screw access channels (Ø6.5 at |z - 1.92| = 38.65, y = 22 and 38.5) cross it"}
    out["result"] = (f"No room on the carrier without changing it. The pocket behind the collar is {room_y:.2f} mm "
                     f"deep along y and the pod's base is {p.W:.2f} mm wide; turned on its side the pod clears "
                     f"everything only if it sticks {over:.1f} mm past the carrier's end (above or below) on a new "
                     "bracket. The gusset pockets are far too small. So it rides on the arm side of the J6 service "
                     "loop, zip-tied to the link.")
    return out


# --- export and renders -------------------------------------------------------------------------

def print_pose(p: Params, name: str, part: cq.Workplane) -> cq.Workplane:
    """base: floor down; lid: top face down; clamps: flat face down, ridge up."""
    if name == "lid":
        part = part.rotate((0, 0, 0), (1, 0, 0), 180)
    bb = part.val().BoundingBox()
    return part.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))


def overhangs(p: Params) -> dict:
    """Every face in each print pose that faces down (more than 44 degrees past vertical) and is off
    the bed, with its size: these must all be short bridges for the part to print without supports."""
    out = {}
    for name, part in (("base", make_base(p)), ("lid", make_lid(p)), ("clamp bar", make_bar_local(p))):
        rows = []
        for f in print_pose(p, name, part).val().Faces():
            bb = f.BoundingBox()
            if bb.zmin > 0.01 and f.normalAt().z < -0.72:
                rows.append({"z": round(bb.zmin, 2), "size": [round(bb.xlen, 2), round(bb.ylen, 2)]})
        out[name] = {"faces": len(rows), "widest bridge": round(max((min(r["size"]) for r in rows), default=0.0), 2),
                     "list": sorted(rows, key=lambda r: r["z"])}
    return out


def export(p: Params, parts: dict, report: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    stem = f"regulator_housing{BOARDS[p.board]['suffix']}"
    assy = cq.Assembly(name=stem)
    for name in PRINTED:
        assy.add(parts[name], name=name, color=cq.Color(*COLORS[name]))
    assy.export(str(out / f"{stem}.step"))
    tol = dict(tolerance=0.02, angularTolerance=0.1)
    cq.exporters.export(print_pose(p, "base", parts["base"]), str(out / f"{stem}_base.stl"), **tol)
    cq.exporters.export(print_pose(p, "lid", parts["lid"]), str(out / f"{stem}_lid.stl"), **tol)
    bar = make_bar_local(p)
    bars = bar.translate((-(p.bar_w / 2 + 2.0), 0, 0)).union(bar.translate((p.bar_w / 2 + 2.0, 0, 0)))
    cq.exporters.export(bars, str(out / f"{stem}_clamps.stl"), **tol)
    (out / f"{stem}.json").write_text(json.dumps(report, indent=2) + "\n")


def section(wp: cq.Workplane, keep: cq.Workplane) -> cq.Workplane | None:
    """The part of wp inside keep. Shape-level, since Workplane.intersect's clean() marks Pololu's
    board invalid."""
    r = wp.val().intersect(keep.val())
    return cq.Workplane("XY").add(r) if r.Solids() and r.Volume() > 1e-6 else None


def render_all(p: Params, parts: dict, out: Path) -> None:
    import pyvista as pv
    from render import mesh

    outlined = {"base", "lid", "bar_in", "bar_out", "board_screws", "clamp_screws", "lid_screws", "board_nuts",
                "clamp_nuts", "lid_nuts"}

    def edges(wp) -> pv.PolyData:
        pts, lines = [], []
        for e in wp.val().Edges():
            n = 2 if e.geomType() == "LINE" else 24
            q = [(v.x, v.y, v.z) for v in e.positions(np.linspace(0, 1, n))]
            lines.append([len(q), *range(len(pts), len(pts) + len(q))])
            pts += q
        return pv.PolyData(np.array(pts), lines=np.hstack(lines)) if pts else None

    def add(pl, wp, name):
        pl.add_mesh(mesh(wp, 0.03), color=COLORS[name], smooth_shading=False, specular=0.15)
        if name in outlined:
            e = edges(wp)
            if e is not None:
                pl.add_mesh(e, color=(0.22, 0.12, 0.06), line_width=1.2)

    def callouts(pl, rows, size=14):
        """(text position, target, text): a leader from the label to what it names."""
        for at, target, _ in rows:
            pl.add_lines(np.array([at, target], dtype=float), color=(0.25, 0.25, 0.25), width=2)
        pl.add_point_labels(np.array([r[0] for r in rows], dtype=float), [r[2] for r in rows], font_size=size,
                            point_size=1, shape_opacity=0.85, text_color="black", shape_color="white",
                            always_visible=True, show_points=False)

    def plotter(size, **kw):
        pl = pv.Plotter(off_screen=True, window_size=size, border=False, **kw)
        pl.set_background("white")
        pl.enable_anti_aliasing("ssaa")
        return pl

    out.mkdir(parents=True, exist_ok=True)
    shown = [n for n in COLORS if n != "m25"]                   # the M2.5 screws are only for a flat face
    o = p.board_origin
    jacket = f"{CABLES['outlet'][1]:.1f} mm Adafruit 4473 jacket"
    top_in, top_out = bar_z(p, CABLES["inlet"][2])[1], bar_z(p, CABLES["outlet"][2])[1]

    # 1: closed, and exploded. Screws ride with what they hold; nuts come out of their slots.
    pl = plotter((2000, 1000), shape=(1, 2))
    pl.subplot(0, 0)
    for n in shown:
        add(pl, parts[n], n)
    pl.camera_position = [(88, -112, 72), (0, 0, 6), (0, 0, 1)]
    pl.add_text(f"Closed: {p.L:.1f} x {p.W:.1f} x {p.H:.1f} mm, PAHT-CF. 12 V lead (5 mm) in at the left,\n"
                f"USB-C pigtail ({jacket}) out at the right", font_size=11, color="black")
    pl.subplot(0, 1)
    lift = {"board": 18, "wires_pos": 18, "wires_neg": 18, "joints": 18, "inlet_cable": 18, "outlet_cable": 18,
            "board_screws": 27, "bar_in": 24, "bar_out": 24, "clamp_screws": 33, "lid": 38, "lid_screws": 46,
            "board_nuts": -12}
    for n in shown:
        if n not in ("clamp_nuts", "lid_nuts"):
            add(pl, parts[n].translate((0, 0, lift.get(n, 0))), n)
    for s in parts["clamp_nuts"].val().Solids():
        add(pl, cq.Workplane("XY").add(s.translate(cq.Vector(-12 if s.Center().x < 0 else 12, 0, 0))), "clamp_nuts")
    for s in parts["lid_nuts"].val().Solids():
        add(pl, cq.Workplane("XY").add(s.translate(cq.Vector(0, 10, 0))), "lid_nuts")
    hx, hy = hole_xy(p)[0]
    callouts(pl, [
        ((6, p.W / 2 + 12, p.H + 50), (6, p.W / 2 - 4, p.H + 38), "lid, 2 x M2 x 6"),
        ((-p.L / 2 - 8, -p.W / 2 - 14, 46), (p.x_clamp, p.ch_y - 8.8, top_in + 24), "clamp bars, 2 x M2 x 8 each"),
        ((-p.L / 2 - 26, -p.W / 2 - 14, 12), (o.x + 2, o.y + 2, o.z + p.pcb_t + 18), f"{BOARDS[p.board]['short']} (Pololu's STEP), 2 x M2 x 6"),
        ((16, -p.W / 2 - 18, -6), (o.x + 9.3, -p.W / 2, 7), "base: vents, nut slots, zip-tie grooves"),
        ((hx - 14, -p.W / 2 - 12, -16), (hx, hy, p.z_board_nut - 12.8), "8 x M2 nut"),
        ((-p.L / 2 - 16, p.ch_y - 8, 30), (-p.L / 2 - 12, p.ch_y, p.z_rib + 2.5 + 18), "12 V in"),
        ((p.L / 2 + 16, p.ch_y - 8, 30), (p.L / 2 + 12, p.ch_y, p.z_rib + 2.25 + 18), "5 V out")], size=15)
    pl.camera_position = [(120, -190, 105), (0, 0, 20), (0, 0, 1)]
    pl.add_text("Exploded. The bars are reversible: flat face down for both cables here,\n"
                "ridge down for 0.8 to 3.2 mm (two loose 20 AWG wires)", font_size=11, color="black")
    pl.screenshot(out / f"regulator_housing{BOARDS[p.board]['suffix']}.png")
    pl.close()

    # 2: sections. Top: along the cable channels; below: across the 12 V clamp, and across the board.
    pl = plotter((2000, 1600), shape=(2, 2), groups=[(0, np.s_[:])], row_weights=[1.0, 1.15])
    xs = o.x + p.holes[1][0]                                    # through the second standoff
    yl = p.ch_y - 2.0                                           # leaders just in front of each cut
    panels = [
        ((0, 0), box(-200, 200, p.ch_y, 200, -200, 200), [(0, -400, 7.85), (0, 0, 7.85), (0, 0, 1)], 15.5,
         f"Along the cable channels (y = {p.ch_y}), from the pin side", [
             ((-27, yl, 20.5), (p.x_clamp, yl, top_in), "12 V lead, 5 mm: bar flat face down, gap 4.3"),
             ((0, yl, 20.5), (o.x + 13.5, yl, p.z_lid), f"lid {p.lid_c:.1f} mm over the tallest capacitor"),
             ((21, yl, 20.5), (-p.x_clamp, yl, top_out),
              f"{jacket}: flat face down, gap {CABLES['outlet'][2]:.1f}"),
             ((-27, yl, -6.0), (sum(p.tie_x) / 2, yl, 0.9), "zip-tie groove 4.0 x 1.8 under each bay"),
             ((0, yl, -6.0), (xs, yl, 3.5),
              f"{p.standoff_h:.0f} mm standoffs: {p.z_pcb - p.bot_h - p.floor:.1f} mm under the board's lowest part"),
             ((24, yl, -6.0), (-p.x_in + 0.65, yl, 11.0), "lid tongues close the slots over the jackets")]),
        ((1, 0), box(p.x_clamp, 200, -200, 200, -200, 200), [(-400, 0, 7.85), (p.x_clamp, 0, 7.85), (0, 0, 1)],
         14.0, "Across the 12 V clamp, through its screws, from outside", [
             ((p.x_clamp - 2, 7.5, 19.8), (p.x_clamp - 2, p.lid_screw_y, p.z_lid_nut - 0.8),
              "lid screw M2 x 6, nut slot from the side"),
             ((p.x_clamp - 2, -9.0, 19.8), (p.x_clamp - 2, p.ch_y - p.clamp_s, top_in + 1.6), "2 x M2 x 8 through the bar"),
             ((p.x_clamp - 2, 8.0, -4.5), (p.x_clamp - 2, p.ch_y + p.clamp_s, p.z_clamp_nut - 0.8),
              "M2 nuts slide in from the end face"),
             ((p.x_clamp - 2, -9.0, -4.5), (p.x_clamp - 2, p.ch_y + 2.4, p.ch_floor + 0.3), "channel 6.4 wide, ribs 0.6 tall")]),
        ((1, 1), box(-200, xs, -200, 200, -200, 200), [(400, 0, 7.85), (xs, 0, 7.85), (0, 0, 1)], 14.0,
         "Across the board, through a standoff, from the outlet end", [
             ((xs + 2, -9.0, 19.8), (xs + 2, -p.w_in / 2 + p.gutter / 2, 9.0), f"{p.gutter:.0f} mm gutter: joints and bends"),
             ((xs + 2, 7.0, 19.8), (xs + 2, 2.3, p.z_lid), f"lid {p.lid_c:.1f} mm over the capacitor"),
             ((xs + 2, -10.0, -4.5), (xs + 2, -p.W / 2 + 1.0, 5.0), "wall vent, 1.6 mm, pointed top"),
             ((xs + 2, 7.0, -4.5), (xs + 2, hole_xy(p)[1][1], 1.0), "M2 x 6 into a nut pocket from below")]),
    ]
    for pos, keep, cam, scale, title, rows in panels:
        pl.subplot(*pos)
        for n in shown:
            r = section(parts[n], keep)
            if r is not None:
                add(pl, r, n)
        callouts(pl, rows)
        pl.camera_position = cam
        pl.enable_parallel_projection()
        pl.camera.parallel_scale = scale
        pl.add_text(title, font_size=11, color="black")
    pl.screenshot(out / f"regulator_housing{BOARDS[p.board]['suffix']}_section.png")
    pl.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--no-render", action="store_true")
    ap.add_argument("--board", choices=sorted(BOARDS), default="d36v28f5",
                    help="d36v28f5 (the 12 V route's regulator) or d24v22f5 (the one borrowed from the doser)")
    args = ap.parse_args()
    p = params_for(args.board)
    b = BOARDS[p.board]
    parts = build(p)
    checks = run_checks(p, parts)
    report = {
        "board": {"part": b["part"], "step_url": b["step_url"],
                  "step_sha256": b["step_sha256"], "drawing_url": b["drawing_url"],
                  "pcb": [p.board_x, p.board_y, p.pcb_t], "parts above the PCB": p.top_h,
                  "parts below it": p.bot_h, "overall": round(p.pcb_t + p.top_h + p.bot_h, 3),
                  "note": ("Pololu's 8.8 mm is the board with its parts on both sides; no header pins"
                           if p.board == "d36v28f5" else
                           "Pololu gives 0.31 in (8 mm) overall; its STEP has 8.22 with the parts on both sides; "
                           "no header pins"),
                  "holes (board frame, Ø2.18)": p.holes,
                  "pins (board frame, y = 1.27 unless given, Ø1.02)": {r[0]: list(r[1:]) if len(r) > 2 else r[1]
                                                                       for r in p.pins}, "PG": p.pg},
        "outer_mm": {"length": round(p.L, 2), "width": round(p.W, 2), "height": round(p.H, 3),
                     "height over the lid screw heads": round(p.H + PAN["M2"][1], 3)},
        "walls_mm": {"side walls": p.wall, "end walls": p.inner_wall, "outside the clamp pockets": p.outer_wall,
                     "floor": p.floor, "lid": p.lid_t, "floor over the zip-tie grooves": round(p.bay_floor - p.tie_d, 2),
                     "floor under the cable channels": p.ch_floor,
                     "beside the clamp pockets": round(p.W / 2 + p.y_pocket[0], 2),
                     "between a channel and its nut slots": round(p.clamp_s - p.m2_nut_af / 2 - p.ch_w / 2, 2)},
        "checks": checks,
        "clamps": clamp_report(p),
        "screws": screw_list(p),
        "print": {"material": "PAHT-CF on the H2D, like the other arm parts", "supports": "none",
                  "base": "floor down, as modelled: nut slots and groove roofs bridge 4.3 mm or less, wall vents "
                          "are pointed",
                  "lid": "top face down: the lip and tongues grow upward",
                  "clamps": "flat face down, ridge up (both bars in one STL)",
                  "downward faces off the bed, by part": overhangs(p)},
        "placement": placement_check(p, parts),
        "params": asdict(p),
    }
    print(json.dumps({k: report[k] for k in ("outer_mm", "checks")}, indent=2))
    print(json.dumps(report["placement"], indent=2))
    if not args.check_only:
        export(p, parts, report, EXPORTS)
        print(f"exported to {EXPORTS}")
        if not args.no_render:
            render_all(p, parts, RENDERS)
            print(f"renders written to {RENDERS}")
    if not checks["pass"]:
        raise SystemExit("interference found; see overlap_mm3 above")


if __name__ == "__main__":
    main()
