#!/usr/bin/env python3
"""The powder doser's mounting plate, changed so the arm can fit the stepper without tools (#94).

Starts from powder-doser's own one-piece mounting-plate STEP (pinned in animate_station.py) and
makes these changes, all from the numbers in animate_station.py, so the parts and the simulation
agree:

1. The 22 mm motor bore opens upward into a 22.3 mm slot with a lead-in at the top, so the motor
   (its pinion already on) goes in from above with its boss in the slot.
2. Two rails hold the motor at the bore's height. The outer one has a low lip, and runs on past
   the plate's back edge to a stop 0.7 mm behind the motor, so it can't slide out of the slot.
3. A channel and a groove on each outer face of the wall, for the clip's legs, closed 1 mm short of
   the wall's back face, with 45-degree lead-ins across the closed ends' tops and along the wall's
   top edge over each channel.
4. The upper two motor holes are filled, since the slot runs through them. The lower two stay, so
   two M2.5 screws can still go in from the pinion side if the clip proves not to be enough.
5. A 1 mm 45-degree chamfer along the wall's top back edge, between the channels
   (WALL_BACK_CHAMFER_MM): a motor let go a little toward the wall slides back off it instead of
   staying on the wall's top (monday/iterations/wall-chamfer).

It also builds the clip: a cap over the slotted wall's top, with a plug that fills the slot's
lead-in, a tongue that holds the motor's front end down, a grip tab, and a 14 mm leg on each side
whose barb snaps into the groove. Then it checks the parts against the real motor's STEP, the
auger's 25 mm tube and the rear C-clip's foot, and renders the before/after figure. Last, it cuts the
wall, slot, rails and stop out of the changed plate on a piece of its slab: a test print that checks
the slot, the motor's fit and the clip's snap before a whole plate is printed.

It builds a second clip as well, to print beside the first and compare by hand: its tongue
st.TONGUE_GAP (0.5 mm) behind the wall's back face, the cap reaching back over the gap, the plug
running on across it to hold the tongue up as it prints, and GAP sunk into the tongue's back face.

    pip install cadquery mujoco numpy pillow
    MUJOCO_GL=egl python doser_dfa.py           # writes dfa/
    MUJOCO_GL=egl python doser_dfa.py --gap-figure   # only dfa/clip_gap_compare.png (needs trimesh, shapely)
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import cadquery as cq  # noqa: E402
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import animate_station as st  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "dfa"
MM = 1000.0
PLATE_STEP = "docs/new-dosers/print-files/mounting-plate-one-piece.step"
PLA = 1.24          # g/cm3
WALL_BACK_CHAMFER_MM = 1.0   # 45 degrees, along the wall's top back edge between the channels; 0 for none
INK, MUTED = (25, 28, 33), (95, 100, 108)

# ----------------------------------------------------------------------------- CAD (mm)


def box(b) -> cq.Workplane:
    """A box (x0, x1, y0, y1, z0, z1) in metres, as a solid in mm."""
    x0, x1, y0, y1, z0, z1 = (v * MM for v in b)
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def xz_prism(pts_m, y0, y1) -> cq.Workplane:
    """A prism with an outline in the plate's XZ plane (metres), from y0 to y1."""
    pts = [(x * MM, z * MM) for x, z in pts_m]
    return cq.Workplane("XZ").polyline(pts).close().extrude(-(y1 - y0) * MM).translate((0, y0 * MM, 0))


def yz_prism(pts_m, x0: float, x1: float) -> cq.Workplane:
    """A prism with an outline in the plate's YZ plane (metres), from x0 to x1."""
    pts = [(y * MM, z * MM) for y, z in pts_m]
    return cq.Workplane("YZ").polyline(pts).close().extrude((x1 - x0) * MM).translate((x0 * MM, 0, 0))


def lead_in(clear: float = 0.0) -> list[tuple[float, float]]:
    """The slot's lead-in outline (x, z), shrunk by clear on each side for the clip's plug."""
    bx, w, (dx, dz), z1 = st.BORE[0], st.SLOT_W / 2 - clear, st.SLOT_LEAD, st.WALL["z1"]
    return [(bx - w, z1 - dz), (bx - w - dx, z1 + 0.0001), (bx + w + dx, z1 + 0.0001), (bx + w, z1 - dz)]


def plate_original(cache: pathlib.Path) -> cq.Workplane:
    path = cache / "mounting-plate-one-piece.step"
    st._get(f"https://raw.githubusercontent.com/vertical-cloud-lab/powder-doser/{st.DOSER_SHA}/{PLATE_STEP}", path)
    return cq.importers.importStep(str(path))


def plate_dfa(p: cq.Workplane) -> cq.Workplane:
    w, (bx, bz) = st.WALL, st.BORE
    y0, y1 = w["y0"] - 0.001, w["y1"] + 0.001
    # 4: fill the upper two motor holes
    for hx, hz in st.HOLES:
        if hz > bz:
            p = p.union(cq.Workplane("XZ").center(hx * MM, hz * MM).circle(1.8)
                        .extrude(-(w["y1"] - w["y0"]) * MM).translate((0, w["y0"] * MM, 0)))
    # 1: the bore opens upward into a slot, with a lead-in at the top
    r = st.SLOT_W / 2
    slot = (cq.Workplane("XZ").center(bx * MM, bz * MM).circle(r * MM).extrude(-(y1 - y0) * MM)
            .translate((0, y0 * MM, 0)).union(box((bx - r, bx + r, y0, y1, bz, w["z1"] + 0.001))))
    p = p.cut(slot).cut(xz_prism(lead_in(), y0, y1))
    # a 0.5 mm counterbore on the motor's side, for the fillet at the root of its boss
    rc = r + 0.0005
    cb = (cq.Workplane("XZ").center(bx * MM, bz * MM).circle(rc * MM).extrude(-1.5)
          .translate((0, (w["y1"] - 0.0005) * MM, 0)).union(box((bx - rc, bx + rc, w["y1"] - 0.0005, y1, bz, w["z1"] + 0.001))))
    p = p.cut(cb)
    # 2: rails, lip, the extension past the plate's edge (45-degree underside, prints without support)
    # and the stop
    rails = [box(b) for b in st.RAIL_BOXES]
    rails[2] = rails[2].edges("|Y and >Z and >X").chamfer(1.5)          # lead-in on the lip
    rails[3] = rails[3].edges("|X and >Z and <Y").chamfer(1.5)          # lead-in on the stop
    ext = st.RAIL_BOXES[1]
    wedge = [(st.PLATE_BACK, ext[4] - (ext[3] - st.PLATE_BACK)), (ext[3], ext[4]), (st.PLATE_BACK, ext[4])]
    rails.append(cq.Workplane("YZ").polyline([(y * MM, z * MM) for y, z in wedge]).close()
                 .extrude((ext[1] - ext[0]) * MM).translate((ext[0] * MM, 0, 0)))
    for r_ in rails:
        p = p.union(r_)
    # 3: a channel and a groove for each of the clip's legs, closed 1 mm short of the wall's back face
    # so the clip can't slide back off the wall towards the motor
    z0g, z1g, dg = st.GROOVE
    for x_face, s in ((w["x0"], 1), (w["x1"], -1)):
        xc = sorted((x_face - s * 0.001, x_face + s * st.CHANNEL))
        p = p.cut(box((xc[0], xc[1], y0, st.CHANNEL_END, st.LEG_BOT - 0.0003, w["z1"] + 0.001)))
        xg = sorted((x_face + s * st.CHANNEL - s * 0.0001, x_face + s * (st.CHANNEL + dg)))
        p = p.cut(box((xg[0], xg[1], y0, st.CHANNEL_END, z0g, z1g)))
        # a 45-degree lead-in across the top of the closed end: a leg that lands on it slides back off it
        L, ye, zt = st.CHANNEL_LEAD, st.CHANNEL_END, w["z1"]
        p = p.cut(yz_prism([(ye - 0.0001, zt - L - 0.0001), (ye + L + 0.001, zt + 0.001), (ye - 0.0001, zt + 0.001)],
                           xc[0], xc[1]))
        # a 45-degree chamfer along the wall's top edge over the channel, through the wall: a leg that
        # lands on it, the clip let go off to that side, slides down it into the channel
        xf, c = x_face + s * st.CHANNEL, st.WALL_TOP_LEAD
        p = p.cut(xz_prism([(xf, zt - c), (xf + s * (c + 0.001), zt + 0.001), (xf, zt + 0.001)], y0, y1))
    # 5: a 45-degree chamfer along the wall's top back edge, between the channels (the closed ends stay as they
    # are): a motor let go a little toward the wall lands its front face's bottom edge on it and slides back off
    # it, where it would otherwise stay on the wall's top (monday/iterations/wall-chamfer)
    c, zt, yb = WALL_BACK_CHAMFER_MM / MM, w["z1"], w["y1"]
    if c > 0:
        p = p.cut(yz_prism([(yb - c - 0.001, zt + 0.001), (yb + 0.001, zt - c - 0.001), (yb + 0.001, zt + 0.001)],
                           w["x0"] + st.CHANNEL, w["x1"] - st.CHANNEL))
    return p


def wall_test_print(dfa: cq.Workplane) -> cq.Workplane:
    """The changed plate's motor wall, slot, rails, lip and stop, on the slab under them (plate frame, mm)."""
    w, stop = st.WALL, st.RAIL_BOXES[3]
    return dfa.intersect(box((w["x0"] - 0.003, w["x1"] + 0.003, w["y0"] - 0.003, stop[3] + 0.001, 0.0,
                              w["z1"] + 0.002)))


def clip_parts(gap: float = 0.0) -> dict:
    """The clip's boxes (plate frame, metres). gap: the tongue's front face that far behind the wall's back
    face, and the cap's back edge with it so the two stay joined, as clip_press.py's set_tongue_gap()
    moves them for its checks. The legs, barbs, plug and tab don't change."""
    P = dict(st.CLIP_PARTS)
    if gap:
        t, c = list(P["tongue"]), list(P["cap"])
        t[2] = c[3] = st.WALL["y1"] + gap
        P["tongue"], P["cap"] = tuple(t), tuple(c)
    return P


def mark_tongue(c: cq.Workplane, P: dict, text: str, size: float = 4.0, depth: float = 0.4) -> cq.Workplane:
    """Text sunk into the tongue's back face, upright as the clip sits, so two clips that differ by half
    a millimetre can be told apart. That face is the top of the clip as it prints, and nothing touches it:
    not the motor, the wall, the fingers or the rack."""
    x0, x1, _, y1, z0, z1 = (v * MM for v in P["tongue"])
    plane = cq.Plane(origin=((x0 + x1) / 2, y1, (z0 + z1) / 2), xDir=(-1, 0, 0), normal=(0, 1, 0))
    txt = cq.Workplane(plane).text(text, size, -depth, combine=False, halign="center", valign="center",
                                   fontPath=st.FONT_B)
    return c.cut(txt)


def clip_solid(gap: float = 0.0, mark: str = "") -> cq.Workplane:
    """The clip where it sits on the plate (plate frame, mm). gap: see clip_parts(); mark: text on the
    tongue's back face."""
    P = clip_parts(gap)
    x0t, x1t, yt, _, zb, _ = P["tongue"]
    L = st.TONGUE_LEAD                     # 45-degree lead-in on the tongue's lower front edge
    tongue = box(P["tongue"]).cut(yz_prism([(yt, zb + L), (yt, zb - 0.001), (yt + L + 0.001, zb - 0.001)],
                                           x0t - 0.001, x1t + 0.001))
    c = box(P["cap"]).union(tongue).union(box(P["tab"]).edges("|Y and >Z").chamfer(1.0))
    c = c.union(xz_prism(lead_in(0.0002), st.WALL["y0"], st.WALL["y1"]).translate((0, 0, 0)))
    if gap:
        # the plug runs on across the gap to meet the tongue, so the tongue prints on it as the first clip's
        # does. Without it, the tongue's lower half would start as a 3 mm shelf in mid-air (Studio prints it
        # as a bridge) and sag into the gap. It stays over the slot's lead-in, 0.2 mm in from it, where there
        # is no wall for the tongue to land on, so the gap is whole where the tongue meets the wall; and its
        # underside is level with the top of the tongue's lead-in, 0.9 mm over the motor. The plug touches
        # nothing in the clip checks, which leave it out
        (xa, za), (xb, zt), (xc, _), (xd, _) = lead_in(0.0002)
        zc = st.CLIP_TOP + L
        f = (zc - za) / (zt - za)
        c = c.union(xz_prism([(xa + (xb - xa) * f, zc), (xb, zt), (xc, zt), (xd + (xc - xd) * f, zc)],
                             st.WALL["y1"] - 0.0001, st.WALL["y1"] + gap + 0.0001))
    for leg in ("leg_o", "leg_i"):
        c = c.union(box(P[leg]))
    # barbs: flat on top (the catch), sloped underneath (so pushing down spreads the legs)
    for barb, s in (("barb_o", 1), ("barb_i", -1)):
        x0, x1, y0, y1, z0, z1 = P[barb]
        xa, xb = (x0, x1) if s > 0 else (x1, x0)          # xa on the leg, xb at the tip
        c = c.union(xz_prism([(xa, z0), (xb, z0 + st.BARB_RISE), (xb, z1), (xa, z1)], y0, y1))
    return mark_tongue(c, P, mark) if mark else c


# ----------------------------------------------------------------------------- the other parts (mm)


def motor_solids(cache: pathlib.Path) -> list[cq.Shape]:
    """The 11HS18-0674S from its STEP, in the plate frame where it sits (motor x -> plate z,
    y -> x, z -> y, as in the #193 assembly), without the four 20 mm wire stubs."""
    path = cache / "agilex_piper" / "assets" / "11HS18-0674S.STEP"
    if not path.exists():
        st.fetch_assets()
    sols = cq.importers.importStep(str(path)).solids().vals()
    bx, bz, y1 = st.BORE[0] * MM, st.BORE[1] * MM, st.WALL["y1"] * MM
    m = cq.Matrix([[0, 1, 0, bx], [0, 0, 1, y1], [1, 0, 0, bz]])
    return [s.transformGeometry(m) for s in sols if s.Volume() > 100]


def gear(teeth: int, module: float, width: float, bore: float) -> cq.Workplane:
    """A spur gear with straight-sided teeth (close enough to draw), axis along z, in mm."""
    rt, rr = module * (teeth / 2 + 1), module * (teeth / 2 - 1.25)
    pts = []
    for k in range(teeth):
        a = 2 * math.pi * k / teeth
        for da, r in ((-0.30, rr), (-0.16, rt), (0.16, rt), (0.30, rr)):
            th = a + da * 2 * math.pi / teeth
            pts.append((r * math.cos(th), r * math.sin(th)))
    return cq.Workplane("XY").polyline(pts).close().extrude(width).faces(">Z").workplane().hole(bore)


def auger_tube() -> cq.Workplane:
    """The #193 auger's 25 mm tube along the plate's y, with its 44T gear next to the pinion."""
    tube = cq.Workplane("XZ").center(0, st.BORE[1] * MM).circle(12.5).extrude(-250).translate((0, -68.1, 0))
    g = gear(44, 1.0, 8, 0.1).rotate((0, 0, 0), (1, 0, 0), -90).translate((0, 11.3, st.BORE[1] * MM))
    return tube.union(g)


def pinion() -> cq.Workplane:
    y0 = (st.WALL["y1"] - st.SHAFT_L) * MM
    return gear(20, 1.0, st.PINION_W * MM, 5.0).rotate((0, 0, 0), (1, 0, 0), -90).translate(
        (st.BORE[0] * MM, y0, st.BORE[1] * MM))


# ----------------------------------------------------------------------------- checks


def overlap(a, b) -> float:
    a = a.val() if isinstance(a, cq.Workplane) else a
    b = b.val() if isinstance(b, cq.Workplane) else b
    return round(a.intersect(b).Volume(), 2)


def sweep_up(shape: cq.Shape, dz: float = 80.0) -> cq.Shape:
    """The volume a shape passes through moving straight up by dz mm (its bounding box, swept)."""
    bb = shape.BoundingBox()
    return box((bb.xmin / MM, bb.xmax / MM, bb.ymin / MM, bb.ymax / MM, bb.zmin / MM, (bb.zmax + dz) / MM)).val()


def checks(orig, dfa, clip, motor) -> dict:
    body = max(motor, key=lambda s: s.Volume())
    mc = cq.Compound.makeCompound(motor)
    tube = auger_tube()
    rails = cq.Compound.makeCompound([box(b).val() for b in st.RAIL_BOXES])
    cclip = box((-0.029, 0.029, 0.0609, 0.0729, 0.006, 0.014))       # rear C-clip's foot, from its holes
    collar_base = box((-0.030, 0.030, 0.00123 - 0.009, 0.00123 + 0.009, 0.006, 0.027))   # 60 x 18 x 21
    pin = pinion()
    # the motor's way in: its body and boss, swept straight up; the shaft and pinion separately
    def rising_disc(r, y0, y1):    # a disc on the motor's axis, and everywhere above it
        c = cq.Workplane("XZ").center(st.BORE[0] * MM, st.BORE[1] * MM).circle(r * MM).extrude(-(y1 - y0) * MM)
        return c.translate((0, y0 * MM, 0)).union(
            box((st.BORE[0] - r, st.BORE[0] + r, y0, y1, st.BORE[1], st.BORE[1] + 0.09))).val()
    # the body and the lead's exit block are boxes (their bounding box together would be too big)
    cable = (st.M_X0 - 0.003, st.M_X0, st.WALL["y1"] + 0.0376, st.WALL["y1"] + 0.0426,
             st.BORE[1] - 0.006, st.BORE[1] + 0.006)
    body_box = (st.M_X0, st.M_X1, st.WALL["y1"], st.WALL["y1"] + st.MOTOR_L, st.RAIL_TOP, st.M_TOP)
    y1 = st.WALL["y1"]
    ways = {"body": sweep_up(box(body_box).val()), "lead exit": sweep_up(box(cable).val()),
            "boss": rising_disc(st.BOSS_R, y1 - st.BOSS_L, y1), "shaft": rising_disc(0.0025, y1 - st.SHAFT_L, y1),
            "pinion": rising_disc(st.PINION_R, y1 - st.SHAFT_L, y1 - st.SHAFT_L + st.PINION_W)}
    # the clip's tongue holds the motor down; how far could the motor lift before it touches?
    out = {
        "motor vs changed plate (mm3)": overlap(mc, dfa),
        "motor vs clip (mm3)": overlap(mc, clip),
        "clip vs changed plate (mm3)": overlap(clip, dfa),
        "pinion vs changed plate (mm3)": overlap(pin, dfa),
        "clip vs auger tube and 44T gear (mm3)": overlap(clip, tube),
        "rails vs auger tube (mm3)": overlap(rails, tube),
        "rails vs rear C-clip foot, estimated from its holes (mm3)": overlap(rails, cclip),
        "motor's way in from above, changed plate (mm3)": {k: overlap(v, dfa) for k, v in ways.items()},
        "motor's way in from above, original plate (mm3)": {k: overlap(v, orig) for k, v in ways.items()},
        "pinion's way down vs tap-collar base, 60 x 18 x 21 estimate (mm3)": overlap(ways["pinion"], collar_base),
        "pinion to tap-collar base, along y (mm)": round(pin.val().BoundingBox().ymin - (1.23 + 9.0), 2),
        "tongue over the motor, clip pressed home (mm)": round((st.CLIP_TOP - st.M_TOP) * MM, 2),
        "motor lift before the tongue stops it, clip at the top of its barbs' play (mm)":
            round((st.CLIP_TOP - st.M_TOP + st.BARB_PLAY) * MM, 2),
        "clip's play toward the motor, legs to the channels' closed ends (mm)":
            round((st.CHANNEL_END - st.LEG_Y1) * MM, 2),
        "the lead-ins' reach, toward the pinion and the motor (mm; geometry only: clip_press.py maps where the let-go works)":
            [round(-st.TONGUE_LEAD * MM, 2), round((st.CHANNEL_END - st.LEG_Y1 + st.CHANNEL_LEAD) * MM, 2)],
        "the lead-ins' reach sideways, toward either leg (mm; geometry only)":
            round((st.CHANNEL - st.CLIP_T - 0.0001 + st.WALL_TOP_LEAD) * MM, 2),
        "the tongue's bearing on the wall's back face, high, under the wall's back chamfer (mm)":
            round((st.WALL["z1"] - WALL_BACK_CHAMFER_MM / MM - st.CLIP_TOP - st.TONGUE_LEAD) * MM, 2),
        "tongue past the slot's lead-in at the wall's top, each side (mm)":
            round((st.CLIP_PARTS["tongue"][1] - (st.BORE[0] + st.SLOT_W / 2 + st.SLOT_LEAD[0])) * MM, 2),
        "motor's play along its axis, wall to stop (mm)": round((st.STOP_Y - st.WALL["y1"] - st.MOTOR_L) * MM, 2),
        "boss engagement left at full play (mm)": round((st.BOSS_L - (st.STOP_Y - st.WALL["y1"] - st.MOTOR_L)) * MM, 2),
        "auger tube to clip's inner leg (mm)": round(-12.5 - (st.CLIP_PARTS["leg_i"][1]) * MM, 2),
        "volume, original plate (cm3)": round(orig.val().Volume() / 1000, 2),
        "volume, changed plate (cm3)": round(dfa.val().Volume() / 1000, 2),
        "volume, clip (cm3)": round(clip.val().Volume() / 1000, 2),
    }
    return out


def checks_gap(dfa, clip, clip_gap, motor) -> dict:
    """The second clip, its tongue st.TONGUE_GAP behind the wall's back face: the first clip's overlaps
    again, and what the gap changes. Everything else about the two clips is the same."""
    P, mc = clip_parts(st.TONGUE_GAP), cq.Compound.makeCompound(motor)
    y1, gap, play = st.WALL["y1"], st.TONGUE_GAP, st.CHANNEL_END - st.LEG_Y1
    both = lambda a, b: {"this clip": a, "first clip": b}      # noqa: E731
    return {
        "overlaps (mm3)": {"motor": overlap(mc, clip_gap), "changed plate": overlap(clip_gap, dfa),
                           "auger tube and 44T gear": overlap(clip_gap, auger_tube())},
        "overlaps, the clip at each end of its play along the motor's axis (mm3)": {
            f"{abs(d) * MM:.1f} mm toward the {'motor' if d > 0 else 'pinion'}": {
                "motor": overlap(mc, moved), "changed plate": overlap(moved, dfa)}
            for d in (-gap, play) for moved in [clip_gap.translate((0, d * MM, 0))]},
        "the plug's run across the gap: its underside over the motor's top, and in from the slot's lead-in (mm)":
            [round((st.CLIP_TOP + st.TONGUE_LEAD - st.M_TOP) * MM, 2), 0.2],
        "tongue's front face behind the wall's back face (mm)": round((P["tongue"][2] - y1) * MM, 2),
        "the tongue's flat underside over the motor's top, from the motor's front face (mm)": both(
            [round((P["tongue"][2] + st.TONGUE_LEAD - y1) * MM, 2), round((P["tongue"][3] - y1) * MM, 2)],
            [round(st.TONGUE_LEAD * MM, 2), round((P["tongue"][3] - y1) * MM, 2)]),
        "the seated clip's play along the motor's axis, toward the pinion and toward the motor (mm)": both(
            [round(gap * MM, 2), round(play * MM, 2)], [0.0, round(play * MM, 2)]),
        "the barbs' length in their grooves, the clip as far toward the pinion as it goes (mm)": both(
            round((st.LEG_Y1 - gap - st.WALL["y0"]) * MM, 2), round((st.LEG_Y1 - st.WALL["y0"]) * MM, 2)),
        "volume (cm3)": both(round(clip_gap.val().Volume() / 1000, 3), round(clip.val().Volume() / 1000, 3)),
        "the lettering GAP, 0.4 mm deep in the tongue's back face (mm3)":
            round(clip_solid(gap).val().Volume() - clip_gap.val().Volume(), 2),
    }


def leg_numbers() -> dict:
    """The clip's legs as PETG cantilevers: the force to spread each one over the wall, and the peak
    strain at its root. The wall pushes where the barb is, 12.85 mm down the 14 mm leg, not at its end."""
    E = 2000.0                                  # MPa, PETG
    L = (st.WALL["z1"] - st.LEG_BOT) * MM
    barb_h = st.CLIP_PARTS["barb_o"][5] - st.CLIP_PARTS["barb_o"][4]
    a = L - (st.BARB_RISE + barb_h) / 2 * MM    # root to the middle of the barb's working faces
    t, b = st.CLIP_T * MM, (st.LEG_Y1 - st.WALL["y0"]) * MM
    d = st.CLIP_BARB * MM - (st.CHANNEL - st.CLIP_T - 0.0001) * MM   # how far each leg spreads
    k = 3 * E * (b * t ** 3 / 12) / a ** 3
    return {"leg length, thickness, width (mm)": [round(L, 1), t, round(b, 2)],
            "spread per leg (mm)": round(d, 2),
            "force to spread each leg, PETG (N)": round(k * d, 2),
            "peak strain in the leg (%)": round(100 * 1.5 * t * d / a ** 2, 2)}


# ----------------------------------------------------------------------------- figure


def step_of(w, path: pathlib.Path) -> None:
    """A STEP with a fixed header (OCC writes the export time), so an unchanged part makes no diff."""
    cq.exporters.export(w, str(path))
    path.write_text(re.sub(r"FILE_NAME\('Open CASCADE Shape Model','[^']*'",
                           f"FILE_NAME('{path.name}','2026-12-03T00:00:00'", path.read_text(), count=1))


def stl_of(w, path: pathlib.Path, tol: float = 0.05) -> None:
    cq.exporters.export(w, str(path), tolerance=tol, angularTolerance=0.2)


def render_compare(meshes: dict[str, pathlib.Path], out: pathlib.Path, W: int = 640, H: int = 600) -> None:
    """Three panels from the same viewpoint: the plate as it is (4 screws through the wall), the changed
    plate with its motor and clip, and how the changed parts go in (two moves, both straight down)."""
    col = {"plate": "0.93 0.45 0.12 1", "clip": st.CLIP_RGBA, "pinion": "0.80 0.62 0.16 1",
           "screw": "0.10 0.10 0.11 1"}
    panels = [("now", 0.0, 0.0, 0.0), ("changed", 0.6, 0.0, 0.0), ("exploded", 1.2, 0.032, 0.064)]
    assets = [f'<mesh name="{n}" file="{p_}" scale="0.001 0.001 0.001"/>' for n, p_ in meshes.items() if n != "motor"]
    assets += [f'<mesh name="{n}" file="{meshes["motor"] / (n + ".stl")}"/>' for n in list(st.MOTOR_MESHES) + ["pinion"]]
    geoms, cams = [], []
    look_off = np.array([-0.024, 0.024, 0.034])
    view = np.array([0.085, -0.175, 0.115])
    for name, ox, dz_m, dz_c in panels:
        o = np.array([ox, 0.0, 0.0])
        plate = "plate_cur" if name == "now" else "plate_dfa"
        geoms.append(f'<geom type="mesh" mesh="{plate}" pos="{st.fmt(o)}" rgba="{col["plate"]}"/>')
        mp = o + st.MOTOR_IN_PLATE + np.array([0, 0, dz_m])
        for n, (rgba, _) in st.MOTOR_MESHES.items():
            geoms.append(f'<geom type="mesh" mesh="{n}" pos="{st.fmt(mp)}" rgba="{rgba}"/>')
        geoms.append(f'<geom type="mesh" mesh="pinion" pos="{st.fmt(mp)}" rgba="{col["pinion"]}"/>')
        if name == "now":
            for hx, hz in st.HOLES:
                c = o + np.array([hx, st.WALL["y0"] - 0.00125, hz])
                geoms.append(f'<geom type="cylinder" pos="{st.fmt(c)}" euler="1.5708 0 0" size="0.00225 0.00125" '
                             f'rgba="{col["screw"]}"/>')
        else:
            geoms.append(f'<geom type="mesh" mesh="clip" pos="{st.fmt(o + np.array([0, 0, dz_c]))}" rgba="{col["clip"]}"/>')
        look = o + look_off + np.array([0, 0, 0.030 if name == "exploded" else 0.010])
        pos = look + view * (1.22 if name == "exploded" else 0.86)
        cams.append((name, pos, look))
    cam_xml = "".join(f'<camera name="{n}" pos="{st.fmt(p_)}" xyaxes="{st.look_xyaxes(p_, l_)}" fovy="34"/>'
                      for n, p_, l_ in cams)
    xml = f"""<mujoco><compiler angle="radian"/>
      <visual><global offwidth="{W}" offheight="{H}"/><quality offsamples="8" shadowsize="4096"/>
      <headlight ambient="0.45 0.45 0.45" diffuse="0.5 0.5 0.5" specular="0.05 0.05 0.05"/></visual>
      <asset><texture type="skybox" builtin="flat" rgb1="1 1 1" rgb2="1 1 1" width="8" height="8"/>{''.join(assets)}</asset>
      <worldbody><light pos="0.3 -0.6 1.0" dir="-0.2 0.5 -1" directional="true" diffuse="0.5 0.5 0.5"/>
      {cam_xml}{''.join(geoms)}</worldbody></mujoco>"""
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    r = mujoco.Renderer(m, H, W)
    fb = ImageFont.truetype(st.FONT_B, 24)
    ft = ImageFont.truetype(st.FONT, 17)
    fl = ImageFont.truetype(st.FONT, 15)
    titles = {"now": ("Now: 4 screws through the wall", "a printed saddle holds the motor up until the arm\n"
                      "has driven all four with a bit ratchet"),
              "changed": ("Changed: drop in, clip on", "a slot, rails and a stop locate the motor; a\n"
                          "printed clip caps the wall and holds it down"),
              "exploded": ("How it goes in", "two moves, both straight down, the one\n"
                           "direction the arm is good at")}
    w = st.WALL
    labels = {   # (point in the plate frame, label centre in the panel's pixels, text)
        "now": [((st.HOLES[1][0], w["y0"] - 0.0025, st.HOLES[1][1]), (150, 140), "4 × M2.5 × 8, driven from\nthis side into the motor"),
                ((st.BORE[0] - 0.006, 0.0122, st.BORE[1] - 0.006), (150, 575), "pinion goes on last,\nafter the screws")],
        "changed": [((st.BORE[0] + 0.002, w["y0"], w["z1"] + st.CLIP_BAR + st.TAB_H - 0.002), (175, 130),
                     "printed clip (PETG), 3.8 cm³"),
                    ((st.HOLES[2][0], w["y0"], st.HOLES[2][1]), (470, 575), "lower 2 screw holes kept,\nas a fallback"),
                    ((st.M_X1, w["y1"] + st.MOTOR_L, st.RAIL_TOP + 0.004), (500, 165), "under and behind the motor:\n"
                     "two rails, a lip, a stop")],
        "exploded": [((st.M_X1, w["y1"] + 0.030, st.M_TOP + 0.032), (500, 215), "1. motor, pinion on:\nboss down the slot"),
                     ((st.BORE[0] - 0.012, w["y0"], w["z1"] + 0.064), (120, 125), "2. clip: legs snap\ninto grooves"),
                     ((st.BORE[0] + st.SLOT_W / 2, w["y0"], w["z1"] - 0.006), (500, 470), "slot: the 22 mm bore,\nopened to the top")],
    }
    tiles = []
    for name, pos, look in cams:
        r.update_scene(d, camera=name)
        img = Image.fromarray(r.render()).convert("RGBA")
        lay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(lay)
        f = (H / 2) / math.tan(math.radians(34) / 2)
        cR = np.zeros(9)
        cid = m.camera(name).id
        cR = d.cam_xmat[cid].reshape(3, 3)
        cp = d.cam_xpos[cid]
        o = np.array([dict((n, ox) for n, ox, _, _ in panels)[name], 0, 0])

        def px(p_):
            c = cR.T @ (np.asarray(p_) + o - cp)
            return W / 2 + f * c[0] / -c[2], H / 2 - f * c[1] / -c[2]

        for p_, (tx, ty), text in (labels[name] if os.environ.get("DFA_LABELS", "1") == "1" else []):
            x, y = px(p_)
            dr.line((x, y, tx, ty), fill=(40, 45, 55, 220), width=2)
            dr.ellipse((x - 3.5, y - 3.5, x + 3.5, y + 3.5), fill=(40, 45, 55, 255))
            bb = dr.multiline_textbbox((tx, ty), text, font=fl, anchor="mm", spacing=2)
            dr.rounded_rectangle((bb[0] - 6, bb[1] - 4, bb[2] + 6, bb[3] + 4), radius=5, fill=(255, 255, 255, 235),
                                 outline=(40, 45, 55, 255), width=1)
            dr.multiline_text((tx, ty), text, font=fl, fill=INK, anchor="mm", spacing=2)
        if name == "exploded":    # the two moves, beside the parts
            for x_, y0_, y1_ in ((205, 300, 425), (205, 150, 262)):
                dr.line((x_, y0_, x_, y1_ - 8), fill=(0, 130, 70, 255), width=5)
                dr.polygon([(x_, y1_ + 6), (x_ - 10, y1_ - 12), (x_ + 10, y1_ - 12)], fill=(0, 130, 70, 255))
        img = Image.alpha_composite(img, lay).convert("RGB")
        head = Image.new("RGB", (W, 96), (255, 255, 255))
        hd = ImageDraw.Draw(head)
        t, sub = titles[name]
        hd.text((18, 12), t, font=fb, fill=INK)
        hd.multiline_text((18, 46), sub, font=ft, fill=MUTED, spacing=3)
        tile = Image.new("RGB", (W, H + 96), (255, 255, 255))
        tile.paste(head, (0, 0))
        tile.paste(img, (0, 96))
        tiles.append(tile)
    r.close()
    sheet = Image.new("RGB", (3 * W + 2 * 12, H + 96), (225, 228, 233))
    for k, t in enumerate(tiles):
        sheet.paste(t, (k * (W + 12), 0))
    sheet.save(out)
    print("wrote", out)


def gap_figure(cache: pathlib.Path, out: pathlib.Path, x_cut: float = -18.5) -> None:
    """The two clips seated, cut across the wall at x_cut (mm), beside the slot's lead-in, where the
    tongue's end meets the wall; and both clips from behind and above, drawn from dfa/'s STLs."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import shapely
    import trimesh
    from matplotlib.patches import Polygon as Poly
    blue, orange, grey, ink, muted = "#257de0", "#f47230", "#5b5f66", "#191919", "#666666"
    motor_stl = cache / "dfa-figure" / "motor.stl"
    motor_stl.parent.mkdir(exist_ok=True)
    cq.exporters.export(cq.Compound.makeCompound(motor_solids(cache)), str(motor_stl), tolerance=0.02)
    meshes = {k: trimesh.load(p) for k, p in (("wall", OUT / "mounting-plate-dfa.stl"), ("motor", motor_stl),
                                              ("first", OUT / "motor-clip.stl"), ("second", OUT / "motor-clip-gap.stl"))}

    def section(mesh) -> list:
        """The mesh cut at x = x_cut, as shapely polygons in (y, z)."""
        s = mesh.section(plane_origin=[x_cut, 0, 0], plane_normal=[1, 0, 0])
        if s is None:
            return []
        polys = [shapely.Polygon(p[:, [1, 2]]).buffer(0) for p in s.discrete if len(p) > 3]
        # loops inside others are holes: an even number of loops around a point is outside
        polys.sort(key=lambda p: -p.area)
        shape = shapely.Polygon()
        for p in polys:
            shape = shape.difference(p) if shape.contains(p) else shape.union(p)
        return list(getattr(shape, "geoms", [shape]))

    def fill(ax, polys, colour, **kw):
        for p in polys:
            if p.is_empty:
                continue
            ax.add_patch(Poly(np.asarray(p.exterior.coords), closed=True, fc=colour, ec="white", lw=0.8, **kw))
            for h in p.interiors:
                ax.add_patch(Poly(np.asarray(h.coords), closed=True, fc="white", ec="white", lw=0.8))

    y0, y1, z1 = st.WALL["y0"] * MM, st.WALL["y1"] * MM, st.WALL["z1"] * MM
    fig = plt.figure(figsize=(13.2, 5.0))
    gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.25], wspace=0.08)
    titles = {"first": ("First clip (motor-clip)", "tongue against the wall's back face"),
              "second": ("Second clip (motor-clip-gap)", f"tongue {st.TONGUE_GAP * MM:.1f} mm behind it")}
    for k, which in enumerate(("first", "second")):
        ax = fig.add_subplot(gs[0, k])
        fill(ax, section(meshes["wall"]), orange)
        fill(ax, section(meshes["motor"]), grey)
        fill(ax, section(meshes[which]), blue)
        ax.set_xlim(y0 - 2.5, y1 + 12.5)
        ax.set_ylim(z1 - 7.5, z1 + 4.5)
        ax.set_aspect("equal")
        ax.axis("off")
        t, sub = titles[which]
        ax.set_title(f"{t}\n", loc="left", fontsize=12, fontweight="bold", color=ink)
        ax.text(0.0, 1.0, sub, transform=ax.transAxes, fontsize=10.5, color=muted, va="bottom")
        ax.text(y0 + 3.0, z1 - 4.5, "wall", ha="center", fontsize=10, color="white", fontweight="bold")
        ax.text(y1 + 8.5, z1 - 6.6, "motor", ha="center", fontsize=10, color="white", fontweight="bold")
        ax.text(y1 + 7.0, z1 + 0.9, "tongue", ha="center", fontsize=10, color="white", fontweight="bold")
        ax.text(y0 + 3.0, z1 + 1.2, "cap", ha="center", fontsize=10, color="white", fontweight="bold")
        if which == "second":    # dimension the gap
            g = st.TONGUE_GAP * MM
            ax.annotate("", (y1, z1 - 2.6), (y1 - 1.6, z1 - 2.6), arrowprops=dict(arrowstyle="->", color=ink, lw=1))
            ax.annotate("", (y1 + g, z1 - 2.6), (y1 + g + 1.6, z1 - 2.6), arrowprops=dict(arrowstyle="->", color=ink, lw=1))
            ax.text(y1 + g + 1.8, z1 - 2.6, f"{g:.1f} mm gap", va="center", fontsize=10, color=ink)
    # both clips from behind and above, side by side
    W, H = 1000, 560
    assets = "".join(f'<mesh name="{n}" file="{OUT / f}" scale="0.001 0.001 0.001"/>'
                     for n, f in (("first", "motor-clip.stl"), ("second", "motor-clip-gap.stl")))
    geoms = "".join(f'<geom type="mesh" mesh="{n}" pos="{x} 0 0" rgba="{st.CLIP_RGBA}"/>'
                    for n, x in (("first", 0.024), ("second", -0.024)))     # +x is on the left, seen from behind
    look = np.array([st.BORE[0], st.WALL["y1"] + 0.004, st.WALL["z1"] + 0.002])
    cam = look + np.array([0.0, 0.135, 0.075])
    xml = f"""<mujoco><visual><global offwidth="{W}" offheight="{H}"/><quality offsamples="8"/>
      <headlight ambient="0.5 0.5 0.5" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/></visual>
      <asset><texture type="skybox" builtin="flat" rgb1="1 1 1" rgb2="1 1 1" width="8" height="8"/>{assets}</asset>
      <worldbody><light pos="0 0.3 0.6" dir="0 -0.4 -1" directional="true" diffuse="0.45 0.45 0.45"/>
      <camera name="c" pos="{st.fmt(cam)}" xyaxes="{st.look_xyaxes(cam, look)}" fovy="20"/>{geoms}</worldbody></mujoco>"""
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    r = mujoco.Renderer(m, H, W)
    r.update_scene(d, camera="c")
    img = r.render()
    r.close()
    ax = fig.add_subplot(gs[0, 2])
    ax.imshow(img)
    ax.axis("off")
    ax.set_title("Both clips, from the motor's side\n", loc="left", fontsize=12, fontweight="bold", color=ink)
    ax.text(0.0, 1.0, "GAP is sunk 0.4 mm into the second clip's tongue", transform=ax.transAxes,
            fontsize=10.5, color=muted, va="bottom")
    ax.text(0.31, 0.10, "first", transform=ax.transAxes, ha="center", fontsize=10.5, color=ink)   # +x is on the left
    ax.text(0.69, 0.10, "second", transform=ax.transAxes, ha="center", fontsize=10.5, color=ink)
    fig.text(0.125, 0.12, f"Both cut across the wall at x = {x_cut:g} mm, beside the slot's lead-in, where the "
             "tongue's end meets the wall's back face", fontsize=9.5, color=muted)
    fig.savefig(out, dpi=110, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("wrote", out)


# ----------------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-figure", action="store_true")
    ap.add_argument("--gap-figure", action="store_true",
                    help="only draw dfa/clip_gap_compare.png, the two clips, from the STLs already in dfa/")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    cache = st.CACHE
    if a.gap_figure:
        gap_figure(cache, OUT / "clip_gap_compare.png")
        return
    orig = plate_original(cache)
    dfa = plate_dfa(orig)
    assert len(dfa.solids().vals()) == 1, "the changed plate should be one solid"
    clip = clip_solid()
    assert len(clip.solids().vals()) == 1, "the clip should be one solid"
    motor = motor_solids(cache)

    # the second clip, to try beside the first: its tongue 0.5 mm behind the wall's back face, "GAP" on
    # the tongue's back face to tell it apart
    clip_gap = clip_solid(st.TONGUE_GAP, mark="GAP")
    assert len(clip_gap.solids().vals()) == 1, "the second clip should be one solid"

    step_of(dfa, OUT / "mounting-plate-dfa.step")
    stl_of(dfa, OUT / "mounting-plate-dfa.stl")
    for c, name in ((clip, "motor-clip"), (clip_gap, "motor-clip-gap")):
        step_of(c, OUT / f"{name}.step")
        stl_of(c, OUT / f"{name}.stl", 0.02)
        # the clip to print: on its side, the face against the pinion side of the wall on the bed, so
        # the legs flex in the plane of the layers
        lay = c.rotate((0, 0, 0), (1, 0, 0), 90)       # +y up: the pinion-side face (y0) on the bed
        bb = lay.val().BoundingBox()
        stl_of(lay.translate((-bb.xmin, -bb.ymin, -bb.zmin)), OUT / f"{name}-print.stl", 0.02)
    # the test print: the plate's frame in the STEP; in the STL, on the bed the way the plate prints
    test = wall_test_print(dfa)
    assert len(test.solids().vals()) == 1, "the wall test print should be one solid"
    step_of(test, OUT / "wall-test-print.step")
    bb = test.val().BoundingBox()
    stl_of(test.translate((-bb.xmin, -bb.ymin, -bb.zmin)), OUT / "wall-test-print.stl")

    res = checks(orig, dfa, clip, motor)
    res["clip legs"] = leg_numbers()
    added = res["volume, changed plate (cm3)"] - res["volume, original plate (cm3)"]
    res["plastic added to the plate, solid (cm3)"] = round(added, 2)
    res["volume, wall test print (cm3)"] = round(test.val().Volume() / 1000, 2)
    res[f"the second clip, tongue {st.TONGUE_GAP * MM:.1f} mm behind the wall (motor-clip-gap)"] = checks_gap(
        dfa, clip, clip_gap, motor)
    (OUT / "checks.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))

    if not a.no_figure:
        tmp = cache / "dfa-figure"
        tmp.mkdir(exist_ok=True)
        stl_of(orig, tmp / "plate_cur.stl")
        meshes = {"plate_dfa": OUT / "mounting-plate-dfa.stl", "clip": OUT / "motor-clip.stl",
                  "plate_cur": tmp / "plate_cur.stl", "motor": st.fetch_assets() / "assets"}
        render_compare(meshes, OUT / "plate_before_after.png")


if __name__ == "__main__":
    main()
