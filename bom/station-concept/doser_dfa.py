#!/usr/bin/env python3
"""The powder doser's mounting plate, changed so the arm can fit the stepper without tools (#94).

Starts from powder-doser's own one-piece mounting-plate STEP (pinned in animate_station.py) and
makes these changes, all from the numbers in animate_station.py, so the parts and the simulation
agree:

1. The 22 mm motor bore opens upward into a 22.3 mm slot with a lead-in at the top, so the motor
   (its pinion already on) goes in from above with its boss in the slot.
2. Two rails hold the motor at the bore's height. The outer one has a low lip, and runs on past
   the plate's back edge to a stop 0.7 mm behind the motor, so it can't slide out of the slot.
3. A channel and a groove on each outer face of the wall, for the clip's legs.
4. The upper two motor holes are filled, since the slot runs through them. The lower two stay, so
   two M2.5 screws can still go in from the pinion side if the clip proves not to be enough.

It also builds the clip: a cap over the slotted wall's top, with a plug that fills the slot's
lead-in, a tongue that holds the motor's front end down, a grip tab, and a 14 mm leg on each side
whose barb snaps into the groove. Then it checks the parts against the real motor's STEP, the
auger's 25 mm tube and the rear C-clip's foot, and renders the before/after figure.

    pip install cadquery mujoco numpy pillow
    MUJOCO_GL=egl python doser_dfa.py           # writes dfa/
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib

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
    # 3: a channel and a groove for each of the clip's legs
    z0g, z1g, dg = st.GROOVE
    for x_face, s in ((w["x0"], 1), (w["x1"], -1)):
        xc = sorted((x_face - s * 0.001, x_face + s * st.CHANNEL))
        p = p.cut(box((xc[0], xc[1], y0, y1, st.LEG_BOT - 0.0003, w["z1"] + 0.001)))
        xg = sorted((x_face + s * st.CHANNEL - s * 0.0001, x_face + s * (st.CHANNEL + dg)))
        p = p.cut(box((xg[0], xg[1], y0, y1, z0g, z1g)))
    return p


def clip_solid() -> cq.Workplane:
    """The clip where it sits on the plate (plate frame, mm)."""
    P = st.CLIP_PARTS
    c = box(P["cap"]).union(box(P["tongue"])).union(box(P["tab"]).edges("|Y and >Z").chamfer(1.0))
    c = c.union(xz_prism(lead_in(0.0002), st.WALL["y0"], st.WALL["y1"]).translate((0, 0, 0)))
    for leg in ("leg_o", "leg_i"):
        c = c.union(box(P[leg]))
    # barbs: flat on top (the catch), sloped underneath (so pushing down spreads the legs)
    for barb, s in (("barb_o", 1), ("barb_i", -1)):
        x0, x1, y0, y1, z0, z1 = P[barb]
        xa, xb = (x0, x1) if s > 0 else (x1, x0)          # xa on the leg, xb at the tip
        c = c.union(xz_prism([(xa, z0), (xb, z0 + 0.0008), (xb, z1), (xa, z1)], y0, y1))
    return c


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
        "motor lift before the tongue stops it (mm)": round((st.CLIP_TOP - st.M_TOP) * MM, 2),
        "motor's play along its axis, wall to stop (mm)": round((st.STOP_Y - st.WALL["y1"] - st.MOTOR_L) * MM, 2),
        "boss engagement left at full play (mm)": round((st.BOSS_L - (st.STOP_Y - st.WALL["y1"] - st.MOTOR_L)) * MM, 2),
        "auger tube to clip's inner leg (mm)": round(-12.5 - (st.CLIP_PARTS["leg_i"][1]) * MM, 2),
        "volume, original plate (cm3)": round(orig.val().Volume() / 1000, 2),
        "volume, changed plate (cm3)": round(dfa.val().Volume() / 1000, 2),
        "volume, clip (cm3)": round(clip.val().Volume() / 1000, 2),
    }
    return out


def leg_numbers() -> dict:
    """The clip's legs as cantilevers: force to spread them over the barbs, and peak strain."""
    E = 3500.0                                  # MPa, PLA
    L = (st.WALL["z1"] - st.LEG_BOT) * MM
    t, b = st.CLIP_T * MM, (st.WALL["y1"] - st.WALL["y0"]) * MM
    d = st.CLIP_BARB * MM - (st.CHANNEL - st.CLIP_T - 0.0001) * MM   # how far each leg spreads
    k = 3 * E * (b * t ** 3 / 12) / L ** 3
    return {"leg length (mm)": round(L, 1), "leg thickness (mm)": t, "spread per leg (mm)": round(d, 2),
            "force to spread each leg (N)": round(k * d, 1),
            "peak strain in the leg (%)": round(100 * 1.5 * t * d / L ** 2, 2)}


# ----------------------------------------------------------------------------- figure


def stl_of(w, path: pathlib.Path, tol: float = 0.05) -> None:
    cq.exporters.export(w, str(path), tolerance=tol, angularTolerance=0.2)


def render_compare(paths: dict[str, pathlib.Path], out: pathlib.Path, W: int = 1500, H: int = 720) -> None:
    """Current plate (screws through the wall) beside the changed one (slot, rails, clip)."""
    col = {"plate": "0.93 0.45 0.12 1", "motor": "0.16 0.16 0.18 1", "clip": "0.95 0.80 0.15 1",
           "pinion": "0.80 0.62 0.16 1", "auger": "0.86 0.86 0.84 0.55", "screw": "0.10 0.10 0.11 1"}
    off = {"cur": np.array([-0.075, 0, 0]), "dfa": np.array([0.075, 0, 0])}
    assets, geoms = [], []
    for name, p in paths.items():
        assets.append(f'<mesh name="{name}" file="{p}" scale="0.001 0.001 0.001"/>')
    for side, parts in (("cur", ["plate_cur", "motor", "auger"]),
                        ("dfa", ["plate_dfa", "motor", "pinion", "clip", "auger"])):
        o = off[side]
        for n in parts:
            c = col["plate" if n.startswith("plate") else n]
            geoms.append(f'<geom type="mesh" mesh="{n}" pos="{st.fmt(o)}" rgba="{c}"/>')
        if side == "cur":    # the four screw heads on the pinion side
            for hx, hz in st.HOLES:
                p = o + np.array([hx, st.WALL["y0"] - 0.00125, hz])
                geoms.append(f'<geom type="cylinder" pos="{st.fmt(p)}" euler="1.5708 0 0" size="0.00225 0.00125" '
                             f'rgba="{col["screw"]}"/>')
    xml = f"""<mujoco><visual><global offwidth="{W}" offheight="{H}"/><quality offsamples="8"/>
      <headlight ambient="0.45 0.45 0.45" diffuse="0.5 0.5 0.5" specular="0.05 0.05 0.05"/></visual>
      <asset><texture type="skybox" builtin="flat" rgb1="1 1 1" rgb2="1 1 1" width="8" height="8"/>{''.join(assets)}</asset>
      <worldbody><light pos="0.3 -0.6 1.0" dir="-0.2 0.5 -1" directional="true" diffuse="0.5 0.5 0.5"/>
      {''.join(geoms)}</worldbody></mujoco>"""
    m = mujoco.MjModel.from_xml_string(xml)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    r = mujoco.Renderer(m, H, W)
    cam = mujoco.MjvCamera()
    cam.lookat[:] = (0.0, 0.03, 0.03)
    cam.distance, cam.azimuth, cam.elevation = 0.42, -128, -28
    r.update_scene(d, camera=cam)
    img = Image.fromarray(r.render())
    r.close()
    dr = ImageDraw.Draw(img)
    fb = ImageFont.truetype(st.FONT_B, 26)
    ft = ImageFont.truetype(st.FONT, 19)
    dr.text((40, 28), "Now: 4 × M2.5 screws through the wall", font=fb, fill=INK)
    dr.text((40, 64), "a saddle holds the motor up until they're in;\nthe arm drives them with a bit ratchet, 160 strokes",
            font=ft, fill=MUTED)
    dr.text((W // 2 + 40, 28), "Changed: drop in from above, clip on", font=fb, fill=INK)
    dr.text((W // 2 + 40, 64), "slot, rails and a stop locate the motor; a printed\nclip caps the wall and holds the motor's front end down",
            font=ft, fill=MUTED)
    img.save(out)
    print("wrote", out)


# ----------------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-figure", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    cache = st.CACHE
    orig = plate_original(cache)
    dfa = plate_dfa(orig)
    assert len(dfa.solids().vals()) == 1, "the changed plate should be one solid"
    clip = clip_solid()
    assert len(clip.solids().vals()) == 1, "the clip should be one solid"
    motor = motor_solids(cache)

    cq.exporters.export(dfa, str(OUT / "mounting-plate-dfa.step"))
    stl_of(dfa, OUT / "mounting-plate-dfa.stl")
    cq.exporters.export(clip, str(OUT / "motor-clip.step"))
    stl_of(clip, OUT / "motor-clip.stl", 0.02)
    # the clip to print: on its side, the face against the pinion side of the wall on the bed, so
    # the legs flex in the plane of the layers
    lay = clip.rotate((0, 0, 0), (1, 0, 0), -90)
    bb = lay.val().BoundingBox()
    stl_of(lay.translate((-bb.xmin, -bb.ymin, -bb.zmin)), OUT / "motor-clip-print.stl", 0.02)

    res = checks(orig, dfa, clip, motor)
    res["clip legs"] = leg_numbers()
    added = res["volume, changed plate (cm3)"] - res["volume, original plate (cm3)"]
    res["plastic added to the plate, solid (cm3)"] = round(added, 2)
    (OUT / "checks.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))

    if not a.no_figure:
        tmp = cache / "dfa-figure"
        tmp.mkdir(exist_ok=True)
        paths = {"plate_dfa": OUT / "mounting-plate-dfa.stl", "clip": OUT / "motor-clip.stl"}
        stl_of(orig, tmp / "plate_cur.stl")
        stl_of(cq.Workplane().add(cq.Compound.makeCompound(motor)), tmp / "motor.stl")
        stl_of(pinion(), tmp / "pinion.stl")
        stl_of(auger_tube(), tmp / "auger.stl", 0.1)
        paths.update({k: tmp / f"{k}.stl" for k in ("plate_cur", "motor", "pinion", "auger")})
        render_compare(paths, OUT / "plate_before_after.png")


if __name__ == "__main__":
    main()
