"""Draw the three build-up images for the variable-space slide (WRTG-Presentation-6, issue #110).

1. A flower in a pot (top right) over a table of nine samples. Every variable is held at the
   same control value except soil type, and the last row is the measured height.
2. The same, with soil type highlighted in yellow as the independent variable, height in red
   as the dependent variable, and the conclusion along the bottom.
3. The same table as the iterations of a self-driving lab: every value varies, a "..." column
   and an "Iterations +1,000" column fill the space left for them, the highlights are gone, and
   the bottom line reads "Discoveries made rapidly."

All three share one layout, so nothing moves when the slides advance; each only adds to the one
before. Run `python3 make_variable_space.py` to write variable_space_{1,2,3}.png (300 dpi) and
.pdf (vector, for LaTeX) next to this script. Needs matplotlib; uses the Lato font if installed.
"""

import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Ellipse, FancyBboxPatch, PathPatch, Polygon
from matplotlib.path import Path as MPath
from PIL import Image  # installed with matplotlib

HERE = Path(__file__).resolve().parent

# The slide: PowerPoint's 16:9 widescreen size, in inches. Beamer's 16:9 frames have the
# same shape, so the images fill either without stretching.
W, H = 40 / 3, 7.5   # 13.333 x 7.5 in
plt.rcParams.update({
    "font.family": ["Lato", "DejaVu Sans"],
    "pdf.fonttype": 42,  # embed real fonts, so the text in the PDFs stays text
})

INK = "#1a1a1a"
GRID = "#333333"
YELLOW = "#FFEE58"
RED = "#FF7070"

# --- the table -------------------------------------------------------------------------------
FS = 19              # table text, pt
LABEL_W = 3.30       # row-label column, inches
COL_W = 1.90         # each "Samples" / "Iteration" column
DOTS_W = 0.75        # the "..." column (image 3)
LAST_W = 2.30        # the "Iterations +1,000" column (image 3)
X0 = (W - (LABEL_W + 3 * COL_W + DOTS_W + LAST_W)) / 2   # centres the full table of image 3
TOP = 5.30           # top of the header row, inches from the bottom of the slide
HEAD_H = 0.72
ROW_H = 0.64
PAD = 0.16           # gap between a row label and the left edge of the table

ROW_LABELS = ["Qty Light", "Wavelength Light", "Soil Type", "Qty Water",
              "Quality of Interest: Height"]
SOIL, HEIGHT = 2, 4  # the rows highlighted in image 2

CONTROL = "Same Control"
SAMPLE_VALUES = [
    [CONTROL] * 3,
    [CONTROL] * 3,
    ["Type 1", "Type 2", "Type 3"],
    [CONTROL] * 3,
    ["5 in", "5 in", "6 in"],
]

BOTTOM_LINE = {
    2: "Conclusion: Type 3 soil makes the flower grow taller.",
    3: "Discoveries made rapidly.",
}

N_ROWS = len(ROW_LABELS)
TABLE_BOTTOM = TOP - HEAD_H - N_ROWS * ROW_H
MAIN_RIGHT = X0 + LABEL_W + 3 * COL_W   # right edge of the third sample column
DOTS_X = MAIN_RIGHT + DOTS_W / 2        # centre of the "..." column
LAST_LEFT = MAIN_RIGHT + DOTS_W         # the "Iterations +1,000" column
LAST_RIGHT = LAST_LEFT + LAST_W
LAST_X = (LAST_LEFT + LAST_RIGHT) / 2


def col_x(i):
    """Centre of sample column i (0-2)."""
    return X0 + LABEL_W + (i + 0.5) * COL_W


def row_y(r):
    """Centre of data row r; r = -1 is the header row."""
    if r < 0:
        return TOP - HEAD_H / 2
    return TOP - HEAD_H - (r + 0.5) * ROW_H


def rule_ys():
    """Heights of the horizontal lines: under the header and between the data rows."""
    return [TOP - HEAD_H - r * ROW_H for r in range(N_ROWS)]


def line(ax, xs, ys):
    ax.plot(xs, ys, color=GRID, lw=1.6, solid_capstyle="round", zorder=3)


def text(ax, x, y, s, ha="center", bold=False, size=FS):
    ax.text(x, y, s, fontsize=size, fontweight="bold" if bold else "normal", color=INK,
            ha=ha, va="center_baseline", zorder=4)


# --- the flower ------------------------------------------------------------------------------
def leaf(ax, base, tip, width, color):
    (bx, by), (tx, ty) = base, tip
    mx, my = (bx + tx) / 2, (by + ty) / 2
    length = math.hypot(tx - bx, ty - by)
    nx, ny = -(ty - by) / length * width, (tx - bx) / length * width
    verts = [(bx, by), (mx + nx, my + ny), (tx, ty), (mx - nx, my - ny), (bx, by), (bx, by)]
    codes = [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3, MPath.CURVE3, MPath.CURVE3,
             MPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MPath(verts, codes), fc=color, ec="#2E7D32", lw=1.0, zorder=5))


def flower_in_pot(ax, cx, base, s=1.0):
    """A flat flower in a terracotta pot; (cx, base) is the bottom centre of the pot."""
    def p(x, y):
        return (cx + x * s, base + y * s)

    # soil mound, mostly hidden behind the rim
    ax.add_patch(Ellipse(p(0, 0.82), 0.78 * s, 0.22 * s, fc="#5D4037", zorder=4))
    # pot and rim
    ax.add_patch(Polygon([p(-0.30, 0), p(0.30, 0), p(0.42, 0.66), p(-0.42, 0.66)],
                         closed=True, fc="#D9733B", ec="none", zorder=6))
    ax.add_patch(FancyBboxPatch(p(-0.49, 0.62), 0.98 * s, 0.20 * s,
                                boxstyle=f"round,pad=0,rounding_size={0.04 * s}",
                                fc="#C0602B", ec="none", zorder=7))
    # stem and two leaves
    stem = MPath([p(0, 0.84), p(-0.13, 1.38), p(0.02, 1.98)],
                 [MPath.MOVETO, MPath.CURVE3, MPath.CURVE3])
    ax.add_patch(PathPatch(stem, fc="none", ec="#3E9B4F", lw=6 * s, capstyle="round",
                           zorder=5))
    leaf(ax, p(-0.05, 1.12), p(-0.46, 1.36), 0.11 * s, "#5DBB63")
    leaf(ax, p(-0.05, 1.30), p(0.38, 1.47), 0.10 * s, "#5DBB63")
    # head: two rings of petals around a brown centre
    hx, hy = p(0.02, 1.98)
    for ring, (offset, colour) in enumerate(((0, "#F7B500"), (22.5, "#FFD43B"))):
        for k in range(8):
            a = math.radians(k * 45 + offset)
            r = (0.25 if ring == 0 else 0.23) * s
            ax.add_patch(Ellipse((hx + r * math.cos(a), hy + r * math.sin(a)),
                                 (0.46 if ring == 0 else 0.44) * s, 0.21 * s,
                                 angle=math.degrees(a), fc=colour, ec="#D99A00", lw=1.0,
                                 zorder=8 + ring))
    ax.add_patch(Circle((hx, hy), 0.155 * s, fc="#8B5A2B", ec="#6D4520", lw=1.2, zorder=10))


# --- image 2's labels ------------------------------------------------------------------------
def tag(ax, y, label, colour):
    """A tag pointing left at row height y, filling the space right of the table."""
    left, point, h = MAIN_RIGHT + 0.18, 0.20, 0.50
    ax.add_patch(Polygon([(left, y), (left + point + 0.02, y + h / 2),
                          (left + point + 0.02, y - h / 2)],
                         closed=True, fc=colour, ec="none", zorder=1))
    ax.add_patch(FancyBboxPatch((left + point, y - h / 2), LAST_RIGHT - left - point, h,
                                boxstyle="round,pad=0,rounding_size=0.08",
                                fc=colour, ec="none", zorder=1))
    text(ax, (left + point + LAST_RIGHT) / 2, y, label, bold=True, size=18)


# --- the slide -------------------------------------------------------------------------------
def draw(stage):
    fig = plt.figure(figsize=(W, H), dpi=100, facecolor="white")
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.set_aspect("equal")
    ax.axis("off")

    flower_in_pot(ax, cx=LAST_X, base=5.50, s=0.74)

    # image 2: the independent (yellow) and dependent (red) variables
    if stage == 2:
        for r, colour, label in ((SOIL, YELLOW, "Independent Variable"),
                                 (HEIGHT, RED, "Dependent Variable")):
            ax.add_patch(FancyBboxPatch((X0 + 0.04, row_y(r) - ROW_H / 2 + 0.05),
                                        MAIN_RIGHT - X0 - 0.08, ROW_H - 0.10,
                                        boxstyle="round,pad=0,rounding_size=0.08",
                                        fc=colour, ec="none", zorder=1))
            tag(ax, row_y(r), label, colour)

    # the grid: lines between cells only, like the sketch
    for y in rule_ys():
        line(ax, [X0, MAIN_RIGHT], [y, y])
    for i in range(3):
        x = X0 + LABEL_W + i * COL_W
        line(ax, [x, x], [TOP, TABLE_BOTTOM])

    text(ax, X0 + PAD, row_y(-1), "Variable Space", ha="left", bold=True)
    word = "Samples" if stage < 3 else "Iteration"
    for i, first in enumerate((1, 4, 7)):
        text(ax, col_x(i), row_y(-1), f"{word} {first}–{first + 2}", bold=True)
    for r, label in enumerate(ROW_LABELS):
        text(ax, X0 + PAD, row_y(r), label, ha="left")
        for i, value in enumerate(SAMPLE_VALUES[r] if stage < 3 else ["Varies"] * 3):
            text(ax, col_x(i), row_y(r), value)

    # image 3: the "..." column and the "Iterations +1,000" column
    if stage == 3:
        for r in range(-1, N_ROWS):
            for dx in (-0.16, 0, 0.16):
                ax.add_patch(Circle((DOTS_X + dx, row_y(r)), 0.04, fc=INK, ec="none",
                                    zorder=4))
        line(ax, [LAST_LEFT, LAST_LEFT], [TOP, TABLE_BOTTOM])
        for y in rule_ys():
            line(ax, [LAST_LEFT, LAST_RIGHT], [y, y])
        text(ax, LAST_X, row_y(-1), "Iterations +1,000", bold=True)
        for r in range(N_ROWS):
            text(ax, LAST_X, row_y(r), "Varies")

    if stage in BOTTOM_LINE:
        text(ax, W / 2, 0.70, BOTTOM_LINE[stage], bold=True, size=28)

    png, pdf = (HERE / f"variable_space_{stage}.{ext}" for ext in ("png", "pdf"))
    fig.savefig(png, dpi=300, facecolor="white")
    fig.savefig(pdf, facecolor="white")
    plt.close(fig)
    Image.open(png).convert("RGB").save(png, optimize=True)  # opaque white, no alpha channel


if __name__ == "__main__":
    for stage in (1, 2, 3):
        draw(stage)
        print(f"wrote variable_space_{stage}.png and .pdf")
