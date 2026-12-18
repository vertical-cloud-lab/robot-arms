"""Draw full-build-plan.png: powder-doser's exploded view of the #193 doser, each part's label
tinted by who could build that part in full-build-plan.md's plan.

The base image is powder-doser's own figure, pinned to commit 4093ced. The label positions below
are its swatches' centres in pixels; the tint boxes are fitted to the text found around them.

    python full_build_plan_figure.py          # needs Pillow and numpy
"""
import io
import pathlib
import urllib.request

import numpy as np
from PIL import Image, ImageDraw, ImageFont

BASE_URL = ("https://raw.githubusercontent.com/vertical-cloud-lab/powder-doser/"
            "4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/assembly/doser_193_exploded.png")
OUT = pathlib.Path(__file__).with_name("full-build-plan.png")

# Categories, in the reference palette's fixed order (validated together: three slots pass all-pairs).
ARM, CHANGE, PERSON = "#257de0", "#f47230", "#00b894"
LEGEND = [(ARM, "The arm: simulated here, or done on the real arm (PR #83)"),
          (CHANGE, "The arm, once the part changes or a printed station exists"),
          (PERSON, "A person, for now (in batches where possible)")]

# (label, side, swatch centre y in px, category). The plan's reasons are in full-build-plan.md.
LABELS = [
    ("Auger cap", "L", 676, CHANGE),            # a quarter-turn cap (4c)
    ("Auger", "L", 768, ARM),                   # into its clips: PR #83's cycle tests (4a)
    ("NEMA-11 stepper", "L", 860, ARM),         # drops into the changed plate, simulated here
    ("Stepper pinion 20T", "L", 952, CHANGE),   # the lever press (2)
    ("Stand bracket, back", "L", 1044, PERSON),  # the stand goes on last, by a person (4g)
    ("Solenoid", "R", 451, PERSON),             # fitted to its tower in batches (4d)
    ("Tap collar", "R", 560, CHANGE),           # powder-doser #203's tapper on the plate (4d)
    ("C-clips", "R", 732, CHANGE),              # dovetail feet (4b)
    ("Tap-collar base", "R", 824, CHANGE),      # printed with the plate, or gone with #203 (4d)
    ("Mounting plate", "R", 916, CHANGE),       # drop-in hinge seats (4f)
    ("Base", "R", 1008, CHANGE),                # into a printed cradle, servos already on (4)
    ("Servo pinions", "R", 1100, PERSON),       # with the servos, in batches (4e)
    ("MG996R servos", "R", 1192, PERSON),       # must be held rigidly (4e)
    ("Stand brackets, sides", "R", 1284, PERSON),
    ("Wood legs", "R", 1376, PERSON),
]

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
INK, INK_2 = (25, 25, 25), (102, 102, 102)


def rgb(hex_colour):
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


def main():
    with urllib.request.urlopen(BASE_URL, timeout=60) as r:
        base = Image.open(io.BytesIO(r.read())).convert("RGB")
    w, h = base.size
    px = np.asarray(base).astype(int)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for _name, side, yc, colour in LABELS:
        y0, y1 = yc - 24, yc + 52
        x0, x1 = (0, 500) if side == "L" else (2080, w)
        ys, xs = np.nonzero(px[y0:y1, x0:x1].sum(axis=2) < 450)  # the label's dark text
        bx0, bx1 = x0 + xs.min() - 14, x0 + xs.max() + 14
        by0, by1 = y0 + ys.min() - 8, y0 + ys.max() + 8
        r, g, b = rgb(colour)
        od.rounded_rectangle([bx0, by0, bx1, by1], radius=10, fill=(r, g, b, 52))
        bar = [bx0 - 12, by0, bx0 - 4, by1] if side == "R" else [bx1 + 4, by0, bx1 + 12, by1]
        od.rounded_rectangle(bar, radius=4, fill=(r, g, b, 255))
    img = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")

    d = ImageDraw.Draw(img)
    lx, ly = 40, 1215
    d.text((lx, ly), "Who could build each part", font=ImageFont.truetype(FONT_BOLD, 34), fill=INK)
    row_font = ImageFont.truetype(FONT, 29)
    for i, (colour, text) in enumerate(LEGEND):
        y = ly + 62 + i * 50
        d.rounded_rectangle([lx, y + 4, lx + 30, y + 34], radius=6, fill=rgb(colour))
        d.text((lx + 46, y), text, font=row_font, fill=INK)
    note_font = ImageFont.truetype(FONT, 25)
    notes = ["Not pictured: the circuit board and the wiring, both a person for now.",
             "Plan: robot-arms PR #95, bom/station-concept/full-build-plan.md.",
             "Nothing in it has been built or tried."]
    for j, line in enumerate(notes):
        d.text((lx, ly + 226 + j * 34), line, font=note_font, fill=INK_2)
    img.save(OUT, optimize=True)
    print(f"wrote {OUT.name}, {img.size[0]} x {img.size[1]}")


if __name__ == "__main__":
    main()
