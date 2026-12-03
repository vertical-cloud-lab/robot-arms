#!/usr/bin/env python3
"""Animate the fire-safety upgrades for the PiPER cell: where each part comes from, and where it goes.

The stores are on the left and the cell is on the right. Each part travels from its store
into the cell and is put in place: the cement-board pad under the printer, the canvas
treated (option A) or replaced (option B), the intumescent paint on the plywood, and FRT
plywood for new wood. Parts, prices and figures are the ones in the answer on issue #99:
https://github.com/vertical-cloud-lab/robot-arms/issues/99#issuecomment-7356766877

    python animate.py                      # writes fire-safety-upgrades.gif
    python animate.py --mp4                # also writes fire-safety-upgrades.mp4 (not committed)
    python animate.py --stills 3,12,40     # PNG stills at those times (s), for checking

Needs pillow, plus ffmpeg (on PATH, or from `pip install imageio-ffmpeg`) for the GIF's
shared palette and the MP4. The cell is a schematic drawn to the as-built sizes in #38
(48 in plywood top and PVC cube); the objects on it are placed after the 30 Oct camera still.
"""
import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
from multiprocessing import Pool

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, SS, FPS = 1280, 720, 2, 12.5  # SS: supersampling factor for anti-aliasing

# Colours. The three store colours are the first three slots of the categorical palette in
# the dataviz skill (they pass its colour-blind checks as a set); red and green are its
# status colours and always come with an icon and a label. Text is always ink, never a store colour.
INK, INK2, RULE = (25, 25, 25), (102, 102, 102), (214, 214, 210)
WHITE, PANEL = (255, 255, 255), (247, 247, 245)
STORE_COL = {"hd": (37, 125, 224), "fc": (244, 114, 48), "ga": (0, 184, 148)}
GOOD, CRIT = (10, 172, 35), (220, 60, 61)
WOOD, WOOD_EDGE, GRAIN = (234, 213, 172), (205, 178, 132), (219, 192, 148)
PAINT1, PAINT2 = (240, 233, 218), (246, 246, 242)
CANVAS, TREATED, MUSLIN = (226, 217, 194), (222, 216, 199), (250, 250, 248)
PVC = (252, 252, 252)
TAPE = (126, 186, 222)
BOARD = (178, 178, 172)
LAB_WALL, BLOCK_LINE, FLOOR = (236, 236, 232), (220, 220, 214), (224, 224, 220)

# ---------------------------------------------------------------- fonts


def _font_path(bold):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    for d in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/TTF", "/Library/Fonts"):
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name)
    import matplotlib  # ships DejaVu Sans

    return os.path.join(matplotlib.get_data_path(), "fonts", "ttf", name)


_FONTS = {}


def font(size, bold=False):
    if (size, bold) not in _FONTS:
        _FONTS[size, bold] = ImageFont.truetype(_font_path(bold), int(round(size * SS)))
    return _FONTS[size, bold]


def text_w(s, size, bold=False):
    return font(size, bold).getlength(s) / SS


def wrap(s, size, width, bold=False):
    lines, cur = [], ""
    for word in s.split():
        trial = (cur + " " + word).strip()
        if text_w(trial, size, bold) <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + ([cur] if cur else [])


# ---------------------------------------------------------------- easing and colour helpers


def clamp(u, a=0.0, b=1.0):
    return max(a, min(b, u))


def ease(u):
    u = clamp(u)
    return u * u * (3 - 2 * u)


def seg(u, a, b):
    """0 before a, 1 after b, eased in between."""
    return ease((u - a) / (b - a))


def lerp(a, b, s):
    return a + (b - a) * s


def mix(c1, c2, s):
    return tuple(int(round(lerp(a, b, s))) for a, b in zip(c1, c2))


def shade(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


def rgba(c, a=1.0):
    return tuple(c[:3]) + (int(round(255 * clamp(a))),)


# ---------------------------------------------------------------- camera (inches; z up, y away from the front)

EYE, TGT = (15.0, -78.0, 70.0), (24.0, 24.0, 14.0)
FOC, CX, CY = 1.0, 0.0, 0.0  # set by _fit() below


def _norm(v):
    n = math.sqrt(sum(c * c for c in v))
    return tuple(c / n for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


FW = _norm(tuple(t - e for t, e in zip(TGT, EYE)))
RT = _norm(_cross(FW, (0.0, 0.0, 1.0)))
UP = _cross(RT, FW)


def _cam(x, y, z):
    v = (x - EYE[0], y - EYE[1], z - EYE[2])
    return (sum(a * b for a, b in zip(v, RT)), sum(a * b for a, b in zip(v, UP)), sum(a * b for a, b in zip(v, FW)))


def P(x, y, z):
    xc, yc, zc = _cam(x, y, z)
    return (CX + FOC * xc / zc, CY - FOC * yc / zc)


def _fit(box=(356, 70, 1004, 586)):
    """Focal length and centre that fit the cube and the table top into the lab view."""
    pts = []
    for x in (-1.0, 49.5):
        for y in (-1.0, 49.5):
            for z in (-2.4, 49.6):
                xc, yc, zc = _cam(x, y, z)
                pts.append((xc / zc, -yc / zc))
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    f = min((box[2] - box[0]) / (max(xs) - min(xs)), (box[3] - box[1]) / (max(ys) - min(ys)))
    return f, (box[0] + box[2]) / 2 - f * (max(xs) + min(xs)) / 2, (box[1] + box[3]) / 2 - f * (max(ys) + min(ys)) / 2


FOC, CX, CY = _fit()


def px_per_in(x, y, z):
    return FOC / _cam(x, y, z)[2]


def hull(pts):
    pts = sorted(set((round(x, 2), round(y, 2)) for x, y in pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, hi = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(hi) >= 2 and cross(hi[-2], hi[-1], p) <= 0:
            hi.pop()
        hi.append(p)
    return lo[:-1] + hi[:-1]


# ---------------------------------------------------------------- drawing (all coordinates in output pixels)


class Canvas:
    def __init__(self):
        self.im = Image.new("RGB", (W * SS, H * SS), WHITE)
        self.d = ImageDraw.Draw(self.im, "RGBA")

    @staticmethod
    def _s(pts):
        return [(x * SS, y * SS) for x, y in pts]

    def poly(self, pts, fill=None, a=1.0, outline=None, width=1.0):
        if a <= 0.004 or len(pts) < 3:
            return
        self.d.polygon(self._s(pts), fill=rgba(fill, a) if fill else None)
        if outline:
            self.line(list(pts) + [pts[0]], outline, width, a)

    def line(self, pts, col, width=1.0, a=1.0, round_caps=False):
        if a <= 0.004:
            return
        self.d.line(self._s(pts), fill=rgba(col, a), width=max(1, int(round(width * SS))), joint="curve")
        if round_caps:
            for x, y in (pts[0], pts[-1]):
                self.circle(x, y, width / 2, col, a)

    def circle(self, x, y, r, fill=None, a=1.0, outline=None, width=1.0):
        if a <= 0.004:
            return
        box = [(x - r) * SS, (y - r) * SS, (x + r) * SS, (y + r) * SS]
        self.d.ellipse(box, fill=rgba(fill, a) if fill else None,
                       outline=rgba(outline, a) if outline else None, width=int(round(width * SS)) if outline else 0)

    def rrect(self, x0, y0, x1, y1, r, fill=None, a=1.0, outline=None, width=1.0):
        if a <= 0.004:
            return
        self.d.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS, y1 * SS], radius=r * SS,
                                 fill=rgba(fill, a) if fill else None,
                                 outline=rgba(outline, a) if outline else None,
                                 width=int(round(width * SS)) if outline else 0)

    def text(self, x, y, s, size, col=INK, bold=False, a=1.0, anchor="la"):
        if a <= 0.004:
            return
        self.d.text((x * SS, y * SS), s, font=font(size, bold), fill=rgba(col, a), anchor=anchor)

    def dashed(self, p0, p1, col, width=1.5, a=1.0, dash=7, gap=6):
        L = math.dist(p0, p1)
        n = max(1, int(L // (dash + gap)))
        for i in range(n + 1):
            s0, s1 = i * (dash + gap) / L, min(1.0, (i * (dash + gap) + dash) / L)
            if s0 >= 1:
                break
            self.line([(lerp(p0[0], p1[0], s0), lerp(p0[1], p1[1], s0)),
                       (lerp(p0[0], p1[0], s1), lerp(p0[1], p1[1], s1))], col, width, a)


# ---- 3D primitives


def quad3(c, pts, fill, a=1.0, outline=None, width=1.0):
    c.poly([P(*p) for p in pts], fill, a, outline, width)


def box3(c, x0, y0, z0, x1, y1, z1, col, a=1.0, edge=True):
    ol = shade(col, 0.72) if edge else None
    if EYE[0] > x1:
        quad3(c, [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)], shade(col, 0.82), a, ol)
    elif EYE[0] < x0:
        quad3(c, [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)], shade(col, 0.82), a, ol)
    quad3(c, [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)], shade(col, 0.91), a, ol)
    quad3(c, [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], col, a, ol)


def cyl3(c, cx, cy, r, z0, z1, col, a=1.0, n=28):
    ang = [2 * math.pi * i / n for i in range(n)]
    bot = [P(cx + r * math.cos(t), cy + r * math.sin(t), z0) for t in ang]
    top = [P(cx + r * math.cos(t), cy + r * math.sin(t), z1) for t in ang]
    c.poly(hull(bot + top), shade(col, 0.82), a)
    c.poly(top, col, a, shade(col, 0.6), 1)


def disk_xz(c, cx, y, cz, r, col, a=1.0, n=40, outline=None):
    c.poly([P(cx + r * math.cos(2 * math.pi * i / n), y, cz + r * math.sin(2 * math.pi * i / n)) for i in range(n)],
           col, a, outline, 1)


def tube3(c, p0, p1, col=PVC, a=1.0, od=1.05):
    mid = tuple((u + v) / 2 for u, v in zip(p0, p1))
    w = px_per_in(*mid) * od
    a2, b2 = P(*p0), P(*p1)
    c.line([a2, b2], shade(col, 0.74), w + 1.6, a, round_caps=True)
    c.line([a2, b2], col, max(1.0, w - 1.0), a, round_caps=True)


# ---------------------------------------------------------------- the scene's layout

LAB = (330, 56, 1280, 606)       # lab view, behind the panels
STAGE = (1016, 70, 1268, 596)    # "off the table" area, right of the cell
CUBE = 48.7                      # canvas planes sit just outside the 48 in plywood
GROUP_SHIFT = (2.5, -3.0)        # printer, AMS lite and power strip move this far off the canvas
PAD = (2.5, 12.0, 31.0, 43.0)    # x0, y0, x1, y1 of the cement-board pad, cut to size
PAD_T = 0.5                      # 1/2 in board

STORES = [("hd", "Home Depot", "homedepot.com"), ("fc", "Full Compass", "fullcompass.com"),
          ("ga", "Gastage", "gastage.com")]
ROWS = [  # key, store, name, detail, icon
    ("durock", "hd", "½″ cement board, 3 × 5 ft", "USG Durock · $15.85", "board"),
    ("wt102", "hd", "Firetect WT-102, 1 gal", "intumescent paint · $73.90", "can"),
    ("frt", "hd", "FRT plywood, ¾″ 4 × 8", "item 97874 · no US price found", "sheet"),
    ("flamex", "fc", "Rosco Flamex NF, 1 gal", "option A · NFPA 701 · $69.50", "jug"),
    ("muslin", "ga", "Poly Muslin IFR, 122″ white", "option B · $24.79/yd · 3–4 yd", "roll"),
]


def _row_layout():
    """y of each store header and each product row in the left panel."""
    y, heads, rows = 98, {}, {}
    for key, _, _ in STORES:
        heads[key] = y
        y += 30
        for r in ROWS:
            if r[1] == key:
                rows[r[0]] = y
                y += 54
        y += 12
    return heads, rows, y


HEADS, ROW_Y, CART_Y = _row_layout()


def row_icon_xy(key):
    return 44, ROW_Y[key] + 26


# ---------------------------------------------------------------- the timeline

SCENES = [("intro", 5.5), ("pad", 9.0), ("spray", 10.5), ("muslin", 8.0), ("paint", 13.0),
          ("frt", 8.5), ("done", 8.0)]
START = {}
_t = 0.0
for _name, _dur in SCENES:
    START[_name] = _t
    _t += _dur
TOTAL = _t
ORDER = [s for s, _ in SCENES]

CAPTIONS = {
    "intro": ("Today", "The cell today",
              "The A1 mini (300 °C hotend, 80 °C bed) and its spools sit on bare plywood, "
              "with untreated cotton canvas right behind them."),
    "pad": ("1", "A non-combustible pad under the printer",
            "½″ cement board (passes ASTM E136 for noncombustibility) goes under the A1 mini, "
            "the AMS lite and the power strip, and they move a few inches off the canvas."),
    "spray": ("2A", "Treat the canvas (option A)",
              "Rosco Flamex NF is made for cotton and certified to NFPA 701: ~500 ft² per gallon, "
              "and the cloth is ~103 ft². Take it down, spray or dip it, and weigh it before and after."),
    "muslin": ("2B", "Or replace it (option B)",
               "Polyester muslin that's flame-retardant by itself stays NFPA 701 through washing. "
               "3–4 yd of the 122″ width covers the walls."),
    "paint": ("3", "Intumescent paint on the plywood",
              "Firetect WT-102 rates Class A on fir and birch plywood. Clear the table, mask the arm's foot, "
              "the camera-post foot and the PVC rails, then roll two coats of about 8 wet mils each."),
    "frt": ("4", "New wood: buy it fire-retardant-treated",
            "For the hutch from #2 or any new shelf, FRT plywood is treated all the way through, so sanding "
            "and wear can't remove it. It's weaker, so take design values and fasteners from the treater."),
    "done": ("After", "The cell after 1–3",
             "A coating buys time; it doesn't make wood non-combustible. "
             "Put a smoke alarm on the back top rail as well."),
}
CHIPS = ["Today", "1 Pad", "2 Canvas", "3 Paint", "4 New wood", "After"]
CHIP_OF = {"intro": 0, "pad": 1, "spray": 2, "muslin": 2, "paint": 3, "frt": 4, "done": 5}
TRAVEL = {  # scene: (row, start, end, target kind, target)
    "pad": ("durock", 0.5, 2.0, "3d", (16.0, 6.0, 2.0)),
    "spray": ("flamex", 0.5, 2.0, "2d", (1080, 214)),
    "muslin": ("muslin", 0.7, 2.2, "3d", (24.0, CUBE, 54.0)),
    "paint": ("wt102", 0.5, 2.0, "3d", (24.0, 18.0, 2.0)),
    "frt": ("frt", 0.5, 2.0, "2d", (1142, 228)),
}


def state(t):
    i = max(k for k, s in enumerate(ORDER) if START[s] <= t + 1e-9)
    name = ORDER[i]
    u = t - START[name]

    def after(s):
        return i > ORDER.index(s)

    S = {"name": name, "u": u, "t": t, "callouts": [], "marks": []}
    S["chip"] = CHIP_OF[name]
    S["caption"] = CAPTIONS[name]
    S["caption_a"] = seg(u, 0.0, 0.5) if name != "intro" else 1.0

    # rows in the sources panel
    rows = {}
    done_at = {"durock": ("pad", 5.0), "flamex": ("spray", 8.2), "muslin": ("muslin", 5.2),
               "wt102": ("paint", 11.8), "frt": ("frt", 5.6)}
    for key, (sc, at) in done_at.items():
        if after(sc) or (name == sc and u >= at):
            rows[key] = "done"
        elif name == sc:
            rows[key] = "active"
        else:
            rows[key] = "idle"
    S["rows"] = rows

    S["travel"] = None
    if name in TRAVEL:
        key, a, b, kind, tgt = TRAVEL[name]
        if a <= u <= b + 0.35:
            S["travel"] = (key, clamp((u - a) / (b - a)), kind, tgt, 1.0 - seg(u, b, b + 0.35))

    # printer group (A1 mini, AMS lite, power strip) and the pad
    g = {"dx": 0.0, "dy": 0.0, "z": 0.0, "a": 1.0}
    pad = None
    if name == "pad":
        lift = seg(u, 2.0, 2.7)
        down = seg(u, 3.7, 4.9)
        g["z"] = lerp(0.0, 7.0, lift) if u < 3.7 else lerp(7.0, PAD_T, down)
        g["a"] = lerp(1.0, 0.3, lift) if u < 3.7 else lerp(0.3, 1.0, down)
        g["dx"], g["dy"] = GROUP_SHIFT[0] * down, GROUP_SHIFT[1] * down
        if u >= 2.7:
            s = seg(u, 2.7, 3.7)
            pad = {"z": lerp(14.0, 0.0, s), "a": s}
    elif after("pad"):
        g = {"dx": GROUP_SHIFT[0], "dy": GROUP_SHIFT[1], "z": PAD_T, "a": 1.0}
        pad = {"z": 0.0, "a": 1.0}
    loose_a = 1.0  # tool rack and pink bin
    if name == "paint":
        k = 1.0 - 0.78 * seg(u, 2.1, 2.9) + 0.78 * seg(u, 10.9, 11.7)
        g["a"], loose_a = k, k
        if pad:
            pad["a"] = k
    S["group"], S["pad"], S["loose_a"] = g, pad, loose_a

    # walls: kind, opacity, how far the old cloth has slid down, how far the new one has unrolled
    walls = {"kind": "canvas", "a": 1.0, "treat": 0.0, "drop": 0.0, "unroll": 0.0}
    if name == "spray":
        walls["a"] = 1.0 - seg(u, 2.2, 3.1) + seg(u, 7.0, 8.2)
        walls["treat"] = 1.0 if u >= 7.0 else 0.0
    elif name == "muslin":
        walls["treat"] = 1.0 - seg(u, 0.0, 0.6)
        walls["drop"] = seg(u, 2.3, 3.3)
        walls["unroll"] = seg(u, 3.3, 5.0)
    elif after("muslin"):
        walls.update(kind="muslin", unroll=1.0)
    elif after("spray"):
        walls["treat"] = 1.0
    S["walls"] = walls

    # paint
    S["coat1"] = 1.0 if after("paint") else (clamp((u - 3.7) / 3.0) if name == "paint" else 0.0)
    S["coat2"] = 1.0 if after("paint") else (clamp((u - 7.7) / 2.6) if name == "paint" else 0.0)
    S["tape"] = (seg(u, 2.9, 3.6) - seg(u, 10.4, 10.9)) if name == "paint" else 0.0
    S["dry"] = (seg(u, 6.75, 7.0) - seg(u, 7.5, 7.7)) if name == "paint" else 0.0

    # staging area
    S["stage"] = None
    if name == "spray":
        S["stage"] = ("spray", seg(u, 0.2, 0.7) * (1 - seg(u, 9.6, 10.3)))
    elif name == "frt":
        S["stage"] = ("frt", seg(u, 0.2, 0.7))
    elif name == "done":
        S["stage"] = ("summary", seg(u, 0.3, 1.0))

    # hazard markers in the intro, fading out as the pad scene starts
    if name == "intro":
        S["hazard"] = [seg(u, 0.6 + 0.8 * k, 1.0 + 0.8 * k) for k in range(3)]
    elif name == "pad":
        S["hazard"] = [1.0 - seg(u, 0.0, 0.5)] * 3
    else:
        S["hazard"] = [0.0] * 3

    # the cart, in the left panel
    if name == "intro" or (name == "pad" and u < 2.0):
        S["cart"] = ("$0", "nothing bought yet")
    elif name == "pad" or (name == "spray" and u < 2.0):
        S["cart"] = ("$15.85", "the cement board")
    elif name == "spray" or (name == "muslin" and u < 2.2):
        S["cart"] = ("$85.35", "+ Flamex NF for the canvas")
    elif name == "muslin" or (name == "paint" and u < 2.0):
        S["cart"] = ("$90–115", "with 3–4 yd of muslin instead")
    else:
        S["cart"] = ("$159–189", "+ WT-102: $159 with the spray, up to $189 with muslin")
    return S


# ---------------------------------------------------------------- icons (2D, centred on x, y)


def icon(c, kind, x, y, s=1.0, a=1.0):
    if kind == "board":
        pts = [(x - 22 * s, y + 6 * s), (x + 10 * s, y + 14 * s), (x + 24 * s, y - 4 * s), (x - 8 * s, y - 12 * s)]
        c.poly([(px, py + 5 * s) for px, py in pts], shade(BOARD, 0.75), a)
        c.poly(pts, BOARD, a, shade(BOARD, 0.6), 1)
        rnd = random.Random(3)
        for _ in range(14):
            u, v = rnd.random(), rnd.random()
            px = lerp(lerp(pts[0][0], pts[3][0], v), lerp(pts[1][0], pts[2][0], v), u)
            py = lerp(lerp(pts[0][1], pts[3][1], v), lerp(pts[1][1], pts[2][1], v), u)
            c.circle(px, py, 0.9 * s, shade(BOARD, 0.7), a)
    elif kind == "can":
        c.rrect(x - 14 * s, y - 14 * s, x + 14 * s, y + 17 * s, 3 * s, (196, 198, 200), a, (120, 122, 126), 1)
        c.rrect(x - 14 * s, y - 6 * s, x + 14 * s, y + 10 * s, 1, WHITE, a, (150, 150, 150), 1)
        c.line([(x - 9 * s, y - 1 * s), (x + 9 * s, y - 1 * s)], INK2, 1.6 * s, a)
        c.line([(x - 9 * s, y + 4 * s), (x + 4 * s, y + 4 * s)], (170, 170, 170), 1.4 * s, a)
        c.circle(x, y - 14 * s, 14 * s * 0.5, (210, 212, 214), a)
        c.line([(x - 12 * s, y - 16 * s), (x, y - 24 * s), (x + 12 * s, y - 16 * s)], (110, 110, 110), 1.3 * s, a)
    elif kind == "jug":
        c.rrect(x - 13 * s, y - 12 * s, x + 13 * s, y + 18 * s, 5 * s, (248, 248, 246), a, (130, 130, 130), 1.2)
        c.rrect(x - 5 * s, y - 19 * s, x + 4 * s, y - 11 * s, 2 * s, (90, 90, 90), a)
        c.line([(x + 6 * s, y - 9 * s), (x + 12 * s, y - 9 * s), (x + 12 * s, y + 2 * s)], (130, 130, 130), 2 * s, a)
        c.rrect(x - 9 * s, y - 1 * s, x + 9 * s, y + 11 * s, 1, (232, 236, 240), a, (160, 160, 160), 1)
        c.text(x, y + 5 * s, "NF", max(7, int(9 * s)), INK2, True, a, "mm")
    elif kind == "roll":
        c.rrect(x - 22 * s, y - 9 * s, x + 18 * s, y + 9 * s, 2, MUSLIN, a, (150, 150, 150), 1)
        for k in range(4):
            xx = x - 16 * s + 9 * k * s
            c.line([(xx, y - 8 * s), (xx + 3 * s, y + 8 * s)], (225, 225, 222), 1.2 * s, a)
        c.circle(x + 18 * s, y, 9 * s, (238, 238, 235), a, (150, 150, 150), 1)
        c.circle(x + 18 * s, y, 3 * s, (170, 170, 168), a)
    elif kind == "sheet":
        pts = [(x - 24 * s, y + 8 * s), (x + 8 * s, y + 15 * s), (x + 24 * s, y - 6 * s), (x - 8 * s, y - 13 * s)]
        c.poly([(px, py + 3 * s) for px, py in pts], WOOD_EDGE, a)
        c.poly(pts, WOOD, a, shade(WOOD, 0.65), 1)
        c.text(x, y + 1 * s, "FRT", max(7, int(10 * s)), INK, True, a, "mm")


def status_mark(c, x, y, ok, a=1.0, r=11):
    c.circle(x, y, r + 2, WHITE, a)
    c.circle(x, y, r, GOOD if ok else CRIT, a)
    if ok:
        c.line([(x - 5, y + 0.5), (x - 1.5, y + 4.5), (x + 5.5, y - 4.5)], WHITE, 2.6, a)
    else:
        c.line([(x, y - 6), (x, y + 2)], WHITE, 2.8, a)
        c.circle(x, y + 5.5, 1.6, WHITE, a)


def label_box(c, x, y, lines, size=14, a=1.0, align="l", bar=None):
    """White label with ink text; (x, y) is its top-left (align l) or top-right (align r)."""
    w = max(text_w(s, size) for s in lines) + 16 + (5 if bar else 0)
    h = len(lines) * (size + 5) + 10
    x0 = x if align == "l" else x - w
    c.rrect(x0, y, x0 + w, y + h, 5, WHITE, 0.96 * a, (196, 196, 192), 1)
    if bar:
        c.rrect(x0 + 1, y + 1, x0 + 5, y + h - 1, 2, bar, a)
    for k, s in enumerate(lines):
        c.text(x0 + 8 + (5 if bar else 0), y + 6 + k * (size + 5), s, size, INK, False, a)
    return x0, y, x0 + w, y + h


def callout(c, anchor, pos, lines, a=1.0, size=14, align="l"):
    if a <= 0.004:
        return
    x0, y0, x1, y1 = label_box(c, pos[0], pos[1], lines, size, 0, align)  # measure only
    tx = clamp(anchor[0], x0 + 6, x1 - 6)
    ty = y0 if anchor[1] < y0 else (y1 if anchor[1] > y1 else (y0 + y1) / 2)
    if y0 <= anchor[1] <= y1:
        tx = x0 if anchor[0] < x0 else x1
    c.line([anchor, (tx, ty)], INK2, 1.4, a)
    c.circle(anchor[0], anchor[1], 3.2, INK2, a)
    label_box(c, pos[0], pos[1], lines, size, a, align)


# ---------------------------------------------------------------- the lab and the cell


def draw_lab_background(c):
    c.poly([(LAB[0], LAB[1]), (LAB[2], LAB[1]), (LAB[2], LAB[3]), (LAB[0], LAB[3])], LAB_WALL)
    # block wall to the cell's left, as in the camera still
    xw = -7.0
    quad3(c, [(xw, -60, -30), (xw, 64, -30), (xw, 64, 120), (xw, -60, 120)], (232, 232, 227))
    for k in range(0, 19):
        z = -30 + 8 * k
        c.line([P(xw, -60, z), P(xw, 64, z)], BLOCK_LINE, 1.0)
        for j in range(-4, 4):
            y = 16 * j + (8 if k % 2 else 0)
            c.line([P(xw, y, z), P(xw, y, z + 8)], BLOCK_LINE, 1.0)
    # the lab table under the plywood
    box3(c, -3, -2.5, -2.4, 51, 51, -0.75, (70, 70, 72), edge=False)
    for lx, ly in ((-1.5, -1.0), (49.5, -1.0)):
        box3(c, lx - 1, ly - 0.5, -30, lx + 1, ly + 1.5, -2.4, (88, 88, 90), edge=False)


def draw_walls(c, S):
    w = S["walls"]
    planes = {
        "back": lambda y0f, z0, z1: [(-0.7, CUBE, z0), (CUBE, CUBE, z0), (CUBE, CUBE, z1), (-0.7, CUBE, z1)],
        "left": lambda y0f, z0, z1: [(-0.7, 0.0, z0), (-0.7, CUBE, z0), (-0.7, CUBE, z1), (-0.7, 0.0, z1)],
        "right": lambda y0f, z0, z1: [(CUBE, 0.0, z0), (CUBE, CUBE, z0), (CUBE, CUBE, z1), (CUBE, 0.0, z1)],
    }

    def folds(side, z0, z1, col, a):
        for k in range(1, 9):
            f = k / 9.0
            if side == "back":
                p0, p1 = P(lerp(-0.7, CUBE, f), CUBE, z0), P(lerp(-0.7, CUBE, f) + 0.8, CUBE, z1)
            elif side == "left":
                p0, p1 = P(-0.7, lerp(0, CUBE, f), z0), P(-0.7, lerp(0, CUBE, f) + 0.8, z1)
            else:
                p0, p1 = P(CUBE, lerp(0, CUBE, f), z0), P(CUBE, lerp(0, CUBE, f) + 0.8, z1)
            c.line([p0, p1], shade(col, 0.955), 1.6, a)

    old = mix(CANVAS, TREATED, w["treat"])
    if w["kind"] == "canvas" and w["a"] > 0:
        a = w["a"] * (1.0 - 0.9 * w["drop"])
        z1 = CUBE * (1.0 - 0.75 * w["drop"])
        for side, f in planes.items():
            quad3(c, f(0, 0.0, z1), old if side != "back" else shade(old, 1.02), a)
            folds(side, 0.0, z1, old, a)
        if w["treat"] > 0.5 and w["drop"] == 0:
            # a small tag so the treated cloth reads differently from the untreated one
            tx, ty = P(9.0, CUBE, 40.0)
            c.rrect(tx - 34, ty - 11, tx + 34, ty + 11, 4, WHITE, 0.9 * a, (190, 190, 186), 1)
            c.text(tx, ty, "FR-treated", 12, INK, True, a, "mm")
    if w["unroll"] > 0:
        z0 = CUBE * (1.0 - w["unroll"])
        for side, f in planes.items():
            quad3(c, f(0, z0, CUBE), MUSLIN, 0.82)
            folds(side, z0, CUBE, MUSLIN, 0.5)
        # the roll itself, while unrolling
        if w["unroll"] < 1.0:
            c.line([P(-0.7, CUBE, z0), P(CUBE, CUBE, z0)], (210, 210, 206), px_per_in(24, CUBE, z0) * 2.2, 1.0)
            c.line([P(-0.7, 0, z0), P(-0.7, CUBE, z0)], (210, 210, 206), px_per_in(0, 24, z0) * 2.2, 1.0)
            c.line([P(CUBE, 0, z0), P(CUBE, CUBE, z0)], (210, 210, 206), px_per_in(48, 24, z0) * 2.2, 1.0)


def draw_plywood(c, S):
    quad3(c, [(0, 0, -0.75), (48, 0, -0.75), (48, 0, 0), (0, 0, 0)], WOOD_EDGE)
    quad3(c, [(0, 0, 0), (48, 0, 0), (48, 48, 0), (0, 48, 0)], WOOD)
    for k in range(10):  # grain
        x0 = 2.5 + 4.8 * k
        pts = [P(x0 + 1.4 * math.sin(y / 6.5 + k * 1.7) + 0.6 * math.sin(y / 2.3 + k), y, 0) for y in range(0, 49, 3)]
        c.line(pts, GRAIN, 1.6)
    # paint: 5 strips, each rolled from the back to the front
    strip = 48.0 / 5
    for coat, col in ((S["coat1"], PAINT1), (S["coat2"], PAINT2)):
        if coat <= 0:
            continue
        done = coat * 5
        for k in range(5):
            f = clamp(done - k)
            if f <= 0:
                break
            yf = 48.0 * (1 - f)
            quad3(c, [(k * strip, yf, 0), ((k + 1) * strip, yf, 0), ((k + 1) * strip, 48, 0), (k * strip, 48, 0)], col)
    # masking tape around the arm's foot and the camera-post foot
    if S["tape"] > 0:
        a = S["tape"]
        for x0, y0, x1, y1 in ((32.8, 34.3, 40.2, 41.7), (42.3, 41.8, 47.7, 47.2)):
            t = 0.9
            for q in ((x0, y0, x1, y0 + t), (x0, y1 - t, x1, y1), (x0, y0, x0 + t, y1), (x1 - t, y0, x1, y1)):
                quad3(c, [(q[0], q[1], 0.02), (q[2], q[1], 0.02), (q[2], q[3], 0.02), (q[0], q[3], 0.02)], TAPE, a)


def draw_roller(c, S):
    strip = 48.0 / 5
    for coat, col in ((S["coat1"], PAINT1), (S["coat2"], PAINT2)):
        if not 0 < coat < 1:
            continue
        done = coat * 5
        k = min(4, int(done))
        yf = 48.0 * (1 - clamp(done - k))
        x0, x1 = k * strip + 0.4, (k + 1) * strip - 0.4
        xm = (x0 + x1) / 2
        pr = px_per_in(xm, yf, 1.2)
        c.line([P(xm, yf, 1.3), P(xm, yf - 4, 9), P(xm, yf - 12, 20)], (60, 60, 64), 3.2, 1.0)
        c.line([P(x0, yf, 1.3), P(x1, yf, 1.3)], (95, 95, 98), pr * 2.8, 1.0, True)
        c.line([P(x0, yf, 1.3), P(x1, yf, 1.3)], col, pr * 2.1, 1.0, True)


def draw_bottom_rails(c, S, which):
    tape = S["tape"]
    col = mix(PVC, TAPE, tape)
    z = -0.22
    segs = {"back": ((-0.5, 48.5, z), (48.5, 48.5, z)), "left": ((-0.5, -0.5, z), (-0.5, 48.5, z)),
            "right": ((48.5, -0.5, z), (48.5, 48.5, z)), "front": ((-0.5, -0.5, z), (48.5, -0.5, z))}
    for k in which:
        tube3(c, *segs[k], col=col)


def draw_group(c, S, part):
    g = S["group"]
    dx, dy, dz, a = g["dx"], g["dy"], g["z"], g["a"]
    if part == "ams":
        box3(c, 15 + dx, 35 + dy, dz, 28 + dx, 42 + dy, 1.2 + dz, (236, 236, 234), a)
        box3(c, 21 + dx, 38.2 + dy, 1.2 + dz, 22.2 + dx, 39.6 + dy, 17.5 + dz, (200, 200, 200), a)
        cols = [((246, 246, 246), (52, 72, 122)), ((246, 246, 246), (232, 232, 230)),
                ((246, 246, 246), (214, 64, 140)), ((246, 246, 246), (232, 232, 230))]
        for (cx, cz), (rim, fil) in zip(((17.6, 5.4), (25.4, 5.4), (17.6, 13.4), (25.4, 13.4)), cols):
            y = 37.4 + dy
            disk_xz(c, cx + dx, y + 2.4, cz + dz, 3.9, shade(rim, 0.82), a)
            disk_xz(c, cx + dx, y, cz + dz, 3.9, rim, a, outline=(170, 170, 170))
            disk_xz(c, cx + dx, y - 0.01, cz + dz, 3.2, fil, a)
            disk_xz(c, cx + dx, y - 0.02, cz + dz, 1.3, (205, 205, 205), a)
            disk_xz(c, cx + dx, y - 0.03, cz + dz, 0.6, (90, 90, 90), a)
    elif part == "printer":
        box3(c, 4 + dx, 19 + dy, dz, 18 + dx, 31 + dy, 3 + dz, (243, 243, 241), a)
        box3(c, 7 + dx, 17.5 + dy, 3 + dz, 15 + dx, 26.5 + dy, 3.5 + dz, (45, 45, 48), a)
        box3(c, 4.5 + dx, 27 + dy, 3 + dz, 6.5 + dx, 30 + dy, 16 + dz, (220, 220, 222), a)
        box3(c, 6.5 + dx, 27.6 + dy, 12 + dz, 16.2 + dx, 29.4 + dy, 13.4 + dz, (204, 206, 210), a)
        box3(c, 10 + dx, 24.6 + dy, 8.6 + dz, 13.6 + dx, 29 + dy, 13 + dz, (247, 247, 247), a)
        box3(c, 15 + dx, 17.6 + dy, 1 + dz, 18 + dx, 18.6 + dy, 3.6 + dz, (60, 60, 64), a)  # screen
    elif part == "strip":
        box3(c, 1.0 + dx, 16.0 + dy, dz, 2.8 + dx, 27.0 + dy, 1.2 + dz, (70, 70, 74), a)
        for k in range(4):
            x, y = P(1.9 + dx, 17.8 + 2.6 * k + dy, 1.21 + dz)
            c.circle(x, y, 1.6, (30, 30, 30), a)


def draw_arm(c):
    box3(c, 33.5, 35, 0, 39.5, 41, 0.4, (40, 40, 42))
    cyl3(c, 36.5, 38, 2.6, 0.4, 5.5, (55, 55, 58))
    pts3 = [(36.5, 38, 6.0), (37.5, 41, 17.5), (40.5, 30.0, 14.0), (41.5, 26.5, 10.0)]
    pts = [P(*p) for p in pts3]
    for (p0, p1), wdt in zip(zip(pts, pts[1:]), (3.4, 2.7, 2.2)):
        k = px_per_in(36, 36, 12)
        c.line([p0, p1], (48, 48, 52), wdt * k, 1.0, True)
        c.line([p0, p1], (88, 88, 94), wdt * k * 0.35, 1.0)
    for p in pts[:3]:
        c.circle(p[0], p[1], 2.2 * px_per_in(36, 36, 12), (34, 34, 36))
    gx, gy = pts[-1]
    c.line([(gx - 5, gy), (gx - 6, gy + 10)], (30, 30, 30), 3)
    c.line([(gx + 5, gy), (gx + 6, gy + 10)], (30, 30, 30), 3)


def draw_camera_post(c):
    box3(c, 43, 42.5, 0, 47, 46.5, 1.3, (214, 186, 140))
    box3(c, 43.7, 43.2, 1.3, 46.3, 45.8, 1.6, (40, 120, 60))
    c.line([P(46.0, 45.5, 1.6), P(47.0, 47.2, 12), P(47.4, 47.9, 40)], (222, 128, 50), 2.0)
    box3(c, 46.6, 47.2, 39.0, 48.2, 48.2, 41.2, (35, 35, 38))


def draw_loose(c, S):
    a = S["loose_a"]
    box3(c, 31, 8, 2.4, 45, 20, 2.9, (40, 40, 42), a)
    for lx, ly in ((32, 9), (44, 9), (32, 19), (44, 19)):
        cyl3(c, lx, ly, 0.8, 0, 2.4, (40, 40, 42), a, 12)
    for i in range(6):
        for j in range(4):
            x, y = P(32.6 + 2.2 * i, 9.6 + 2.6 * j, 2.91)
            c.circle(x, y, 2.2, (90, 90, 92), a)
    box3(c, 4, 2.5, 0, 10, 7.5, 2.6, (238, 74, 154), a)


def draw_frame_back(c):
    for x in (-0.5, 48.5):
        tube3(c, (x, 48.5, -0.75), (x, 48.5, 49.0))
    tube3(c, (-0.5, 48.5, 49.0), (48.5, 48.5, 49.0))


def draw_frame_front(c):
    for x in (-0.5, 48.5):
        tube3(c, (x, -0.5, 49.0), (x, 48.5, 49.0))
        tube3(c, (x, -0.5, -0.75), (x, -0.5, 49.0))
    tube3(c, (-0.5, -0.5, 49.0), (48.5, -0.5, 49.0))
    for x in (-0.5, 48.5):  # side-outlet elbows
        for y in (-0.5, 48.5):
            for z in (-0.22, 49.0):
                px_, py_ = P(x, y, z)
                r = px_per_in(x, y, z) * 0.95
                c.circle(px_, py_, r, PVC, 1.0, shade(PVC, 0.74), 1.2)


def draw_cell(c, S):
    draw_lab_background(c)
    draw_walls(c, S)
    draw_frame_back(c)
    draw_plywood(c, S)
    draw_bottom_rails(c, S, ("back", "left", "right"))
    draw_camera_post(c)
    pad = S["pad"]
    if pad:
        x0, y0, x1, y1 = PAD
        box3(c, x0, y0, pad["z"], x1, y1, pad["z"] + PAD_T, BOARD, pad["a"])
    draw_group(c, S, "ams")
    draw_arm(c)
    draw_group(c, S, "printer")
    draw_group(c, S, "strip")
    draw_loose(c, S)
    draw_roller(c, S)
    draw_bottom_rails(c, S, ("front",))
    draw_frame_front(c)


# ---------------------------------------------------------------- overlays in the lab view


def draw_scene_overlays(c, S):
    name, u = S["name"], S["u"]
    hz = S["hazard"]
    if any(h > 0 for h in hz):
        items = [
            (P(8.0, CUBE, 30.0), (360, 92), ["Cotton canvas, no flame rating (H9)"]),
            (P(26.0, 4.0, 0.0), (440, 520), ["Bare ¾″ plywood: Class B–C"]),
            (P(11.8, 26.8, 8.6), (360, 168), ["A1 mini: 300 °C hotend, 80 °C bed"]),
        ]
        for (anchor, pos, lines), a in zip(items, hz):
            if a <= 0:
                continue
            callout(c, anchor, (pos[0] + 30, pos[1]), lines, a)
            status_mark(c, pos[0] + 14, pos[1] + 12, False, a)
    if name == "pad":
        a1 = seg(u, 5.0, 5.4)
        if a1 > 0:
            # gap between the left canvas and the printer, now a few inches
            p0, p1 = P(-0.7, 22.0, 5.0), P(4 + GROUP_SHIFT[0], 22.0, 5.0)
            c.line([p0, p1], INK, 1.6, a1)
            for p in (p0, p1):
                c.line([(p[0], p[1] - 6), (p[0], p[1] + 6)], INK, 1.6, a1)
            callout(c, ((p0[0] + p1[0]) / 2, p0[1]), (352, 352), ["a few inches off the canvas"], a1)
        a2 = seg(u, 6.0, 6.4)
        callout(c, P(11 + GROUP_SHIFT[0], 18 + GROUP_SHIFT[1], 3.5 + PAD_T), (470, 470),
                ["the bed sits 13 mm higher:", "re-check PR #9's unload poses"], a2)
    elif name == "spray":
        a = seg(u, 8.4, 8.8)
        callout(c, P(CUBE, 20.0, 30.0), (720, 470),
                ["washes out: re-treat after it gets wet,", "and watch the steel clamps for rust"], a, align="l")
    elif name == "muslin":
        a1 = seg(u, 5.2, 5.6)
        callout(c, P(CUBE, 16.0, 34.0), (790, 438), ["stays NFPA 701 through washing"], a1)
        a2 = seg(u, 5.9, 6.3)
        callout(c, P(-0.7, 10.0, 30.0), (352, 470), ["thinner than canvas:", "a lit lab may show through"], a2)
    elif name == "paint":
        a0 = seg(u, 2.2, 2.6) * (1 - seg(u, 3.4, 3.8))
        callout(c, P(16.0, 28.0, 8.0), (352, 420), ["printer, AMS lite, pad and", "loose things off the table"], a0)
        a1 = seg(u, 3.0, 3.4) * (1 - seg(u, 6.5, 6.9))
        callout(c, P(36.5, 34.6, 0.0), (760, 456), ["tape around the arm's foot;", "the arm stays bolted down"], a1)
        a2 = seg(u, 4.2, 4.6) * (1 - seg(u, 10.2, 10.6))
        callout(c, P(14.0, 8.0, 0.0), (352, 520), ["≈ 8 wet mils per coat:", "check with a wet-film gauge"], a2)
        if S["dry"] > 0:
            x, y = P(24, 24, 0)
            label_box(c, x - 76, y - 16, ["coat 1 on: let it dry"], 15, S["dry"])
        a3 = seg(u, 11.8, 12.2)
        callout(c, P(30.0, 12.0, 0.0), (760, 470), ["white top: re-check camera exposure;", "no polyurethane over it"], a3)
    elif name == "done":
        a = seg(u, 0.4, 0.9)
        marks = [
            (P(20.0, 10.5, 0.5), (360, 430), "cement-board pad"),
            (P(10.0, CUBE, 36.0), (360, 92), "flame-retardant canvas or muslin"),
            (P(30.0, 6.0, 0.0), (560, 520), "2 coats of WT-102"),
        ]
        for anchor, pos, s in marks:
            callout(c, anchor, (pos[0] + 30, pos[1]), [s], a)
            status_mark(c, pos[0] + 14, pos[1] + 12, True, a)


def draw_stage(c, S):
    if not S["stage"]:
        return
    kind, a = S["stage"]
    if a <= 0:
        return
    x0, y0, x1, y1 = STAGE
    c.rrect(x0, y0, x1, y1, 10, PANEL, a, RULE, 1.2)
    u = S["u"]
    if kind == "spray":
        c.text(x0 + 14, y0 + 14, "Off the table", 15, INK, True, a)
        c.text(x0 + 14, y0 + 36, "treat the cloth away from", 13, INK2, False, a)
        c.text(x0 + 14, y0 + 54, "the arm and electronics", 13, INK2, False, a)
        # the cloth on a scale
        cloth_a = a * seg(u, 2.4, 3.1) * (1 - seg(u, 7.0, 7.8))
        wet = seg(u, 3.2, 6.4) * (1 - seg(u, 6.6, 7.0) * 0.6)
        sx, sy = (x0 + x1) / 2, 380
        c.rrect(sx - 92, sy + 22, sx + 92, sy + 34, 4, (120, 124, 130), a)
        c.rrect(sx - 40, sy + 34, sx + 40, sy + 68, 5, (70, 72, 78), a)
        cloth = mix(CANVAS, (200, 190, 164), wet)
        for k in range(4):  # the cloth, folded into a stack
            yy = sy + 22 - 11 * (k + 1)
            c.rrect(sx - 78 + 3 * (k % 2), yy, sx + 78 - 3 * (k % 2), yy + 12, 5, shade(cloth, 1.0 - 0.03 * (3 - k)),
                    cloth_a, shade(CANVAS, 0.72), 1.1)
        gain = 15.0 * seg(u, 4.0, 6.6)
        c.text(sx, sy + 51, f"+{gain:.0f}%", 16, WHITE, True, a, "mm")
        # target band: 0-25 % gain, with 10-20 % marked
        gx0, gx1, gy = sx - 92, sx + 92, sy + 100
        c.rrect(gx0, gy, gx1, gy + 8, 4, (226, 226, 222), a)
        tx0, tx1 = lerp(gx0, gx1, 10 / 25), lerp(gx0, gx1, 20 / 25)
        c.rrect(tx0, gy, tx1, gy + 8, 3, GOOD, 0.55 * a)
        mx = lerp(gx0, gx1, gain / 25)
        c.poly([(mx, gy - 2), (mx - 6, gy - 11), (mx + 6, gy - 11)], INK, a)
        c.text(gx0, gy + 14, "0%", 12, INK2, False, a)
        c.text(gx1, gy + 14, "25%", 12, INK2, False, a, "ra")
        c.text(sx, gy + 34, "aim for +10–20%", 13, INK, True, a, "ma")
        c.text(sx, gy + 54, "of the dry weight", 13, INK2, False, a, "ma")
        # sprayer and mist
        jx, jy = 1080, 214
        if u >= 2.0:
            icon(c, "jug", jx, jy, 1.25, a)
            c.line([(jx + 14, jy - 18), (jx + 38, jy - 6), (jx + 52, jy + 8)], (80, 80, 84), 3, a)
        if 3.2 <= u <= 6.4:
            rnd = random.Random(int(u * FPS))
            for _ in range(46):
                s = rnd.random()
                ang = math.radians(rnd.uniform(62, 112))
                dist = 26 + 118 * s
                px_, py_ = jx + 52 + dist * math.cos(ang), jy + 8 + dist * math.sin(ang)
                c.circle(px_, py_, 1.6 + 1.4 * rnd.random(), (124, 160, 196), 0.55 * a)
    elif kind == "frt":
        c.text(x0 + 14, y0 + 14, "New wood", 15, INK, True, a)
        c.text(x0 + 14, y0 + 36, "the hutch option in #2:", 13, INK2, False, a)
        c.text(x0 + 14, y0 + 54, "a 4 × 4 deck, ~0.5 m up", 13, INK2, False, a)
        # front view of the hutch, in inches: side panels, back panel, spine, deck, and the cell on top
        s, ox, base = 3.5, (x0 + x1) / 2 - 24 * 3.5, 470
        hz, frt = 20.0, mix(WOOD, (206, 196, 176), 0.35)

        def R(xa, za, xb, zb, col, al, dz=0.0):
            c.poly([(ox + xa * s, base - (za + dz) * s), (ox + xb * s, base - (za + dz) * s),
                    (ox + xb * s, base - (zb + dz) * s), (ox + xa * s, base - (zb + dz) * s)],
                   col, al, shade(col, 0.6), 1.1)

        c.line([(ox - 22, base), (ox + 48 * s + 22, base)], (70, 70, 72), 4, a)
        c.text(ox - 22, base + 8, "desk", 12, INK2, False, a)
        pa = [a * seg(u, 2.2 + 0.6 * k, 2.8 + 0.6 * k) for k in range(4)]
        dz = [16 * (1 - seg(u, 2.2 + 0.6 * k, 2.8 + 0.6 * k)) for k in range(4)]
        R(1.5, 0, 46.5, hz - 4, shade(frt, 0.86), 0.55 * pa[0], dz[0])   # back panel, seen through the open front
        R(0, 0, 1.6, hz, shade(frt, 0.95), pa[1], dz[1])                 # side panels
        R(46.4, 0, 48, hz, shade(frt, 0.95), pa[1], dz[1])
        R(1.6, hz - 4, 46.4, hz, shade(frt, 0.92), pa[2], dz[2])         # spine under the arm
        R(-0.8, hz, 48.8, hz + 1.6, frt, pa[3], dz[3])                   # deck
        for idx, (xc, zc) in ((0, (24, 8)), (2, (12, hz - 2)), (3, (36, hz + 0.8))):
            if pa[idx] > 0:
                x, y = ox + xc * s, base - (zc + dz[idx]) * s
                c.rrect(x - 17, y - 8, x + 17, y + 8, 3, WHITE, 0.9 * pa[idx], INK, 1)
                c.text(x, y, "FRT", 11, INK, True, pa[idx], "mm")
        ca = a * seg(u, 5.2, 5.8)
        if ca > 0:  # the cell stands on the deck
            pts = [(ox, base - (hz + 1.6) * s), (ox + 48 * s, base - (hz + 1.6) * s),
                   (ox + 48 * s, base - (hz + 49.6) * s), (ox, base - (hz + 49.6) * s)]
            for k in range(4):
                c.dashed(pts[k], pts[(k + 1) % 4], INK2, 1.2, ca, 5, 5)
            c.text(ox + 24 * s, base - (hz + 26) * s, "the cell", 13, INK2, False, ca, "mm")
            c.text((x0 + x1) / 2, y1 - 80, "treated all the way through;", 13, INK2, False, ca, "ma")
            c.text((x0 + x1) / 2, y1 - 62, "weaker than plain plywood, so", 13, INK2, False, ca, "ma")
            c.text((x0 + x1) / 2, y1 - 44, "use the treater's design values", 13, INK2, False, ca, "ma")
            c.text((x0 + x1) / 2, y1 - 26, "and the fasteners it specifies", 13, INK2, False, ca, "ma")
    elif kind == "summary":
        c.text(x0 + 14, y0 + 14, "What it costs", 15, INK, True, a)
        rows = [("1", "Cement board", "$15.85"), ("2A", "Flamex NF, 1 gal", "$69.50"),
                ("2B", "or the muslin", "$74–99"), ("3", "WT-102, 1 gal", "$73.90")]
        y = y0 + 50
        for badge, s, price in rows:
            c.rrect(x0 + 14, y - 1, x0 + 46, y + 19, 4, (232, 232, 228), a)
            c.text(x0 + 30, y + 9, badge, 12, INK, True, a, "mm")
            c.text(x0 + 54, y + 1, s, 14, INK, False, a)
            c.text(x1 - 14, y + 1, price, 14, INK, True, a, "ra")
            y += 32
        c.line([(x0 + 14, y), (x1 - 14, y)], RULE, 1.2, a)
        y += 10
        c.text(x0 + 14, y, "1–3 together", 14, INK, True, a)
        c.text(x1 - 14, y, "$159–189", 14, INK, True, a, "ra")
        y += 22
        for s in ("before tax and shipping;", "check prices before ordering", "",
                  "4  FRT plywood: when new", "    wood is built (no US", "    price found)", "",
                  "Not shown: a smoke alarm", "on the back top rail."):
            c.text(x0 + 14, y, s, 13, INK2, False, a)
            y += 19


def draw_travel(c, S):
    tr = S["travel"]
    if not tr:
        return
    key, p, kind, tgt, a = tr
    row = next(r for r in ROWS if r[0] == key)
    col = STORE_COL[row[1]]
    x0, y0 = row_icon_xy(key)
    x1, y1 = P(*tgt) if kind == "3d" else tgt
    cx, cy = (x0 + x1) / 2, min(y0, y1) - 110

    def bez(s):
        return ((1 - s) ** 2 * x0 + 2 * (1 - s) * s * cx + s * s * x1, (1 - s) ** 2 * y0 + 2 * (1 - s) * s * cy + s * s * y1)

    e = ease(p)
    n = 40
    for k in range(n):
        s = k / n
        if s > e:
            break
        if k % 2 == 0:
            c.line([bez(s), bez(min(e, s + 1 / n))], col, 2.4, 0.8 * a)
    x, y = bez(e)
    c.circle(x, y, 30, col, 0.18 * a)
    c.circle(x, y, 30, None, a, col, 2)
    icon(c, row[4], x, y, 1.0 + 0.3 * math.sin(math.pi * e), a)


# ---------------------------------------------------------------- the panels


def draw_sources(c, S):
    c.poly([(0, 56), (330, 56), (330, 606), (0, 606)], WHITE)
    c.line([(330, 56), (330, 606)], RULE, 1.2)
    c.text(16, 70, "WHERE EACH PART COMES FROM", 13, INK2, True)
    for key, name, url in STORES:
        y = HEADS[key]
        c.rrect(16, y + 3, 30, y + 17, 3, STORE_COL[key])
        c.text(38, y + 1, name, 16, INK, True)
        c.text(38 + text_w(name, 16, True) + 8, y + 4, url, 12, INK2)
    for key, store, name, detail, ic in ROWS:
        y = ROW_Y[key]
        st = S["rows"][key]
        if st == "active":
            c.rrect(10, y, 322, y + 50, 7, STORE_COL[store], 0.14)
            c.rrect(10, y, 15, y + 50, 2, STORE_COL[store])
        travelling = S["travel"] and S["travel"][0] == key and S["travel"][1] < 1.0
        icon(c, ic, 44, y + 26, 0.8, 0.35 if travelling else 1.0)
        c.text(78, y + 7, name, 14, INK, True)
        c.text(78, y + 28, detail, 13, INK2)
        if st == "done":
            status_mark(c, 306, y + 25, True, 1.0, 9)
    y = CART_Y
    c.rrect(10, y, 322, 598, 8, PANEL, 1.0, RULE, 1)
    c.text(22, y + 12, "IN THE CART", 12, INK2, True)
    big, small = S["cart"]
    c.text(22, y + 32, big, 24, INK, True)
    for k, line in enumerate(wrap(small, 13, 288)):
        c.text(22, y + 64 + 18 * k, line, 13, INK2)


def draw_top(c, S):
    c.poly([(0, 0), (W, 0), (W, 56), (0, 56)], WHITE)
    c.line([(0, 56), (W, 56)], RULE, 1.2)
    c.text(16, 17, "Fire-safety upgrades for the PiPER cell", 20, INK, True)
    x = W - 14
    for k in reversed(range(len(CHIPS))):
        s = CHIPS[k]
        w = text_w(s, 13, True) + 20
        cur = k == S["chip"]
        c.rrect(x - w, 15, x, 41, 13, INK if cur else WHITE, 1.0, None if cur else RULE, 1.2)
        c.text(x - w / 2, 28, s, 13, WHITE if cur else (INK if k < S["chip"] else INK2), True, 1.0, "mm")
        x -= w + 6


def draw_caption(c, S):
    c.poly([(0, 606), (W, 606), (W, H), (0, H)], WHITE)
    c.line([(0, 606), (W, 606)], RULE, 1.2)
    badge, title, body = S["caption"]
    a = S["caption_a"]
    bw = max(44, text_w(badge, 16, True) + 20)
    c.rrect(16, 620, 16 + bw, 648, 6, INK, a)
    c.text(16 + bw / 2, 634, badge, 16, WHITE, True, a, "mm")
    c.text(30 + bw, 621, title, 20, INK, True, a)
    for k, line in enumerate(wrap(body, 16, W - 46 - bw)[:3]):
        c.text(30 + bw, 653 + 21 * k, line, 16, INK2, False, a)


def render(t):
    S = state(t)
    c = Canvas()
    draw_cell(c, S)
    draw_scene_overlays(c, S)
    draw_stage(c, S)
    draw_sources(c, S)
    draw_top(c, S)
    draw_caption(c, S)
    draw_travel(c, S)
    return c.im.reduce(SS)


def _write_frame(args):
    i, t, d = args
    render(t).save(os.path.join(d, f"f{i:04d}.png"), compress_level=1)
    return i


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("needs ffmpeg on PATH, or `pip install imageio-ffmpeg`")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stills", help="comma-separated times (s): write PNG stills instead of the GIF")
    ap.add_argument("--mp4", action="store_true", help="also write an MP4 next to the GIF")
    ap.add_argument("--out", default=os.path.join(HERE, "fire-safety-upgrades.gif"))
    args = ap.parse_args()
    if args.stills:
        for s in args.stills.split(","):
            path = f"still-{float(s):05.1f}s.png"
            render(float(s)).save(path)
            print("wrote", path)
        return
    n = int(round(TOTAL * FPS))
    tmp = tempfile.mkdtemp(prefix="fire-anim-")
    try:
        with Pool() as pool:
            for _ in pool.imap_unordered(_write_frame, [(i, i / FPS, tmp) for i in range(n)], chunksize=8):
                pass
        ff = ffmpeg_exe()
        pattern = os.path.join(tmp, "f%04d.png")
        pal = os.path.join(tmp, "palette.png")
        subprocess.run([ff, "-v", "error", "-y", "-framerate", str(FPS), "-i", pattern,
                        "-vf", "palettegen=max_colors=256:stats_mode=full", pal], check=True)
        subprocess.run([ff, "-v", "error", "-y", "-framerate", str(FPS), "-i", pattern, "-i", pal,
                        "-lavfi", "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
                        "-loop", "0", args.out], check=True)
        print("wrote", args.out, f"({os.path.getsize(args.out) / 1e6:.1f} MB, {n} frames, {TOTAL:.1f} s)")
        if args.mp4:
            mp4 = os.path.splitext(args.out)[0] + ".mp4"
            subprocess.run([ff, "-v", "error", "-y", "-framerate", str(FPS), "-i", pattern, "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", mp4], check=True)
            print("wrote", mp4)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
