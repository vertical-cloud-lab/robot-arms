"""Figures for the README: the doser before and after, each changed joint close up, and the arm's build order.

    python figures.py        # writes figures/*.png
"""
from __future__ import annotations

import pathlib

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFont

import arm_doser as a
import check_doser as c
import doser193 as d
from render import render

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "figures"
GREY, ORANGE, BLUE, BOUGHT, WOOD = "#c8c8c8", "#f28e2b", "#4e79a7", "#6b6b6b", "#9c755f"
BOUGHT_PARTS = ("servo-body-1", "servo-body-2", "servo-spline-1", "servo-spline-2", "stepper", "solenoid-coil",
                "solenoid-plunger", "solenoid-yoke")
LEGS = ("leg-1", "leg-2", "leg-3")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(size: int):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def colour_193(name: str) -> str:
    return BOUGHT if name in BOUGHT_PARTS else WOOD if name in LEGS else GREY


def before() -> dict[str, tuple[trimesh.Trimesh, str]]:
    out = {n: (d.placed_at(n), colour_193(n)) for n in d.transforms()}
    m = c._plunger_at_rest(d.placed_at("solenoid-plunger"))
    out["solenoid-plunger"] = (m, BOUGHT)
    return out


def after() -> dict[str, tuple[trimesh.Trimesh, str]]:
    out = {}
    for n in d.transforms():
        if n in ("plate", "tap-collar-base", "base", "c-clip-1", "c-clip-2", "tap-collar", "cap", "servo-pinion-1",
                 "servo-pinion-2"):
            continue
        out[n] = (d.placed_at(n), colour_193(n))
    for n, part in (("mounting-plate-arm", "mounting-plate-arm"), ("base", "base-arm"), ("c-clip-1", "c-clip-arm-rear"),
                    ("c-clip-2", "c-clip-arm-front"), ("tap-collar", "tap-collar-arm"), ("cap", "auger-cap-arm"),
                    ("servo-pinion-2", "servo-pinion-arm")):
        out[n] = (a.mesh(a.build(part)), ORANGE)
    own = a.mesh(a.build("servo-pinion-arm")).copy()
    own.apply_transform(np.linalg.inv(d.level_transforms()["servo-pinion-2"]))
    own.apply_transform(c.pinion1_flipped())
    out["servo-pinion-1"] = (own, ORANGE)
    for n in ("solenoid-yoke", "solenoid-coil", "solenoid-plunger"):
        m = d.placed_at(n).copy()
        m.apply_transform(a.solenoid_seat())
        out[n] = (c._plunger_at_rest(m, a.solenoid_seat()) if n == "solenoid-plunger" else m, BOUGHT)
    for n in ("solenoid-strap", "collar-clip", "hinge-cap-left", "hinge-cap-right"):
        out[n] = (a.mesh(a.build(n)), BLUE)
    out["motor-clip"] = (a.mesh(a.level("plate", a.HERE.parent / "dfa" / "motor-clip.step")), BLUE)
    for leg, sh in a.LEG_SHIFT.items():
        m = d.placed_at(leg).copy()
        m.apply_translation(sh)
        out[leg] = (m, WOOD)
    for j, (_, _, grip) in a.STAND_JOINTS.items():
        m = a.mesh(a.build(f"stand-pin-{grip:g}")).copy()
        m.apply_transform(a.stand_pin_place(j))
        out[f"pin {j}"] = (m, BLUE)
    return out


def caption(im: Image.Image, text: str, size: int = 26, sub: str | None = None) -> Image.Image:
    dr = ImageDraw.Draw(im)
    dr.text((18, 12), text, fill="#222222", font=font(size))
    if sub:
        dr.text((18, 14 + size + 6), sub, fill="#555555", font=font(int(size * 0.72)))
    return im


def legend(im: Image.Image, items, x0: int, y0: int, size: int = 22) -> None:
    dr = ImageDraw.Draw(im)
    for k, (col, text) in enumerate(items):
        y = y0 + k * (size + 12)
        dr.rectangle([x0, y, x0 + size, y + size], fill=col, outline="#444444")
        dr.text((x0 + size + 10, y - 2), text, fill="#222222", font=font(size))


def pick(parts: dict, names) -> list:
    return [parts[n] for n in names if n in parts]


def hero(B: dict, A: dict) -> None:
    keep = lambda P: [v for k, v in P.items() if k not in LEGS and not k.startswith("pin leg")]   # noqa: E731
    view = dict(az=-58, el=-24, size=(1100, 800), center=(-16, 20, 15), dist=520)
    left = caption(render(keep(B), **view), "#193 as it is: 42 screws and nuts, 12 stand bolts and nuts")
    right = caption(render(keep(A), **view), "Changed so the arm can build it: no screws, no tools")
    W = Image.new("RGB", (2200, 950), "white")
    W.paste(left, (0, 0))
    W.paste(right, (1100, 0))
    legend(W, [(GREY, "#193's printed part, unchanged"), (ORANGE, "changed printed part"), (BLUE, "new printed part"),
               (BOUGHT, "bought part (servos, stepper, solenoid)")], 40, 790, 22)
    W.save(OUT / "arm_doser.png")


def joints(A: dict) -> None:
    T = {k: v for k, v in A.items()}
    panels = [
        ("Hinge: printed pins drop into open seats; a cap snaps in over each",
         ["base", "mounting-plate-arm", "hinge-cap-right", "servo-body-1", "servo-pinion-2"],
         dict(az=-35, el=-18, center=(18.6, 60, 33), dist=150)),
        ("Servos: pushed down into channels with hooks",
         ["base", "servo-body-1", "servo-spline-1", "servo-pinion-2"], dict(az=-130, el=-28, center=(49, 69, 10), dist=170)),
        ("C-clips: two hooks snap down through the plate (cut through a clip)",
         ["cut:mounting-plate-arm", "cut:c-clip-2"], dict(az=90, el=-6, center=(-16.2, 16.85, 9), dist=70)),
        ("Tapper: solenoid on two pegs, a strap, and a clip for the collar's split",
         ["tap-collar", "solenoid-yoke", "solenoid-coil", "solenoid-plunger", "solenoid-strap", "collar-clip"],
         dict(az=-150, el=-30, center=(-40, 1, 48), dist=150)),
        ("Stepper: drops into a cradle, this PR's clip snaps on",
         ["mounting-plate-arm", "stepper", "stepper-pinion-193", "motor-clip"],
         dict(az=-60, el=-30, center=(17, -40, 40), dist=170)),
        ("Stand: a push pin in each of the 12 bolt holes",
         ["base", "side-bracket-a", "leg-1", "pin side-a front", "pin side-a back", "pin leg 1 front", "pin leg 1 back"],
         dict(az=150, el=-22, center=(90, 70, -5), dist=240)),
    ]
    for n in ("mounting-plate-arm", "c-clip-2"):       # cut across the front clip's middle, keep its outlet half
        m, col = T[n]
        T[f"cut:{n}"] = (trimesh.intersections.slice_mesh_plane(m, [0, 1, 0], [0, a.CLIP_Y["c-clip-2"], 0], cap=True),
                         GREY if n == "mounting-plate-arm" else col)
    tiles = []
    for title, names, view in panels:
        im = render(pick(T, names), size=(800, 600), **view)
        tiles.append(caption(im, title, 22))
    W = Image.new("RGB", (2400, 1200), "white")
    for k, im in enumerate(tiles):
        W.paste(im, ((k % 3) * 800, (k // 3) * 600))
    W.save(OUT / "joints.png")


def moved(m: trimesh.Trimesh, v) -> trimesh.Trimesh:
    m = m.copy()
    m.apply_translation(v)
    return m


def storyboard(A: dict) -> None:
    """The build in order: what's already there in grey, what goes on in this step in orange, lifted along the way
    it goes in."""
    P = {k: m for k, (m, _) in A.items()}
    legs = list(LEGS)
    side_pins = ["pin side-a front", "pin side-a back", "pin side-b front", "pin side-b back"]
    back_pins = ["pin back left", "pin back right"]
    leg_pins = [k for k in P if k.startswith("pin leg")]
    servos = ["servo-body-1", "servo-spline-1", "servo-pinion-2", "servo-body-2", "servo-spline-2", "servo-pinion-1"]
    solenoid = ["solenoid-yoke", "solenoid-coil", "solenoid-plunger"]
    tapper = ["tap-collar", *solenoid, "solenoid-strap"]
    plate_sub = ["mounting-plate-arm", "c-clip-1", "c-clip-2", "stepper", "stepper-pinion-193", "motor-clip", "auger", "cap",
                 *tapper, "collar-clip"]
    up = np.array([0, 0, 1.0])
    stand_view = dict(az=-55, el=-22, center=(-16, -40, -110), dist=900)
    doser_view = dict(az=-58, el=-26, center=(-16, 20, 15), dist=520)
    plate_view = dict(az=-58, el=-30, center=(-16, 0, 30), dist=400)
    steps = [
        ("1. Legs stand in a jig, at the height chosen in setup", [], legs, 0 * up, stand_view),
        ("2. Back bracket down over the back leg; 2 pins in", legs, ["back-bracket", "pin leg 3 left", "pin leg 3 right"],
         60 * up, stand_view),
        ("3. Base down onto its rails; 2 pins down", [*legs, "back-bracket", "pin leg 3 left", "pin leg 3 right"],
         ["base", *back_pins], 60 * up, stand_view),
        ("4. Side brackets down over the legs; 8 pins",
         [*legs, "back-bracket", "base", *back_pins, "pin leg 3 left", "pin leg 3 right"],
         ["side-bracket-a", "side-bracket-b", *side_pins, *[p for p in leg_pins if "leg 3" not in p]], 60 * up, stand_view),
        ("5. Servos down into their channels", ["base", "side-bracket-a", "side-bracket-b", "back-bracket", *side_pins,
                                                 *back_pins], servos, 40 * up, doser_view),
        ("6. Plate station: C-clips snap on, stepper drops in, its clip", ["mounting-plate-arm"],
         ["c-clip-1", "c-clip-2", "stepper", "stepper-pinion-193", "motor-clip"], 25 * up, plate_view),
        ("7. Tapper station: solenoid slides in, drops onto its pegs; strap", ["tap-collar"],
         {**{n: -20 * a.E_U for n in solenoid}, "solenoid-strap": np.array([0, 14.0, 0])}, None,
         dict(az=-150, el=-30, center=(-45, 3, 48), dist=190)),
        ("8. Tapper slid on from the outlet end; cap on the back end", ["auger"],
         {**{n: np.array([0, 45.0, 0]) for n in tapper}, "cap": np.array([0, -25.0, 0])}, None,
         dict(az=-58, el=-26, center=(-16, -30, 37), dist=360)),
        ("9. Auger and tapper down into the C-clips; collar clip",
         ["mounting-plate-arm", "c-clip-1", "c-clip-2", "stepper", "stepper-pinion-193", "motor-clip"],
         ["auger", "cap", *tapper, "collar-clip"], 30 * up, plate_view),
        ("10. Plate, with all of that, down onto the towers",
         ["base", "side-bracket-a", "side-bracket-b", "back-bracket", *side_pins, *back_pins, *servos], plate_sub, 45 * up,
         doser_view),
        ("11. Hinge caps snap in over the pins", ["base", "side-bracket-a", "side-bracket-b", "back-bracket", *side_pins,
                                                   *back_pins, *servos, *plate_sub],
         ["hinge-cap-left", "hinge-cap-right"], 20 * up, doser_view),
        ("12. Done: a person solders, wires and sets it up", [], list(P), 0 * up, stand_view),
    ]
    tiles = []
    for title, done, new, lift, view in steps:
        parts = [(P[n], GREY if n not in LEGS else WOOD) for n in done]
        col = ORANGE if title[:3] != "12." else None
        offsets = new if isinstance(new, dict) else {n: lift for n in new}
        for n, v in offsets.items():
            m = moved(P[n], v) if np.any(v) else P[n]
            parts.append((m, col or (WOOD if n in LEGS else GREY)))
        im = render(parts, size=(640, 480), **view)
        tiles.append(caption(im, title, 19))
    W = Image.new("RGB", (640 * 4, 480 * 3 + 50), "white")
    for k, im in enumerate(tiles):
        W.paste(im, ((k % 4) * 640, (k // 4) * 480))
    ImageDraw.Draw(W).text((18, 480 * 3 + 10), "Grey: already in place.  Orange: goes on in this step, drawn back along "
                           "the way it goes in.  Steps 6 to 8 happen at their own stations, beside the doser.",
                           fill="#333333", font=font(22))
    W.save(OUT / "build_order.png")


def main() -> None:
    OUT.mkdir(exist_ok=True)
    B, A = before(), after()
    hero(B, A)
    joints(A)
    storyboard(A)


if __name__ == "__main__":
    main()
