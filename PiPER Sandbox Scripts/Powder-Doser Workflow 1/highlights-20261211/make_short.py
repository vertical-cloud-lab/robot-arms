#!/usr/bin/env python3
"""Build the vertical Short of the long cycle test (session 3, 10 Dec 2026): 1080x1920, 30 fps, 58 s.

  0-32 s  one cycle, legs 2 and 3 (7:34-7:35 PM MST), at 1.25-2.8x, under the summary and the
          explanation: the arm pulls the auger out of the clips and drops it in the box, the camera
          reads where it landed (the box outlined, the edge it found marked), and the arm picks it
          up there and pushes it back into the clips.
 32-50 s  the rest of the run (7:35-10:42 PM) under a turning clock, at up to ~800x, slowing to
          real time as the arm parks (10:42:00 PM). Each output frame blends the frames it spans,
          at most BLEND_MAX_S of them, so the arm leaves a short trail.
 50-58 s  the end card on the parked arm: the runtime, the cycles and the accuracy.
Under the picture, a gauge shows where the gear sat between the clips after each push
(../session-20261211/cycles/session3/gear.csv, measured from the video).

Inputs (--src), cut on mpzy from session 3's four recordings, which stay there (README):
  segA.ts          file 1 from -ss 50 for 95 s, stream copy with -copyts (legs 2-3)
  end.ts           file 4 from -ss 400 to its end, the same way (the stop and the park)
  kf_<file>.mkv    every keyframe (every 2 s) of each file, cropped to CROP, CRF 24
--vo: narration.py's folder (line1-8.wav, words.json); --music: compose_music.py's theme.wav.
Needs ffmpeg with libass, the Inter and DejaVu fonts, numpy, opencv, soundfile.
Run: python make_short.py --src SRC --vo vo --music music/theme.wav --out short.mp4
"""
import argparse
import csv
import datetime as dt
import json
import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
W1 = HERE.parent                                     # Powder-Doser Workflow 1/
S3 = W1 / "session-20261211" / "cycles" / "session3"
sys.path.insert(0, str(W1))
import settings as S  # noqa: E402
import vision as V  # noqa: E402

FPS, END = 30, 58.0
W, H = 1080, 1920
CROP = (520, 100, 920, 900)                          # x, y, w, h of mpzy's 1920x1080 frame: the cell
PANEL_Y, PANEL_W, PANEL_H = 330, 1080, 1056
MST = dt.timezone(dt.timedelta(hours=-7), "MST")
DAY = dt.datetime(2026, 12, 11, tzinfo=dt.timezone.utc)
FIRST_PTS = 0.066644                                 # each recording's first frame
FILES = {  # recording: UTC of its first frame (measure_gear_session3.py)
    "20261211T023310Z": "02:33:10.250", "20261211T033315Z": "03:33:15.754",
    "20261211T043334Z": "04:33:34.512", "20261211T053354Z": "05:33:54.009",
}
CUTS = {"segA.ts": "20261211T023310Z", "end.ts": "20261211T053354Z"}
A_SHOTS = [  # (out start, out end, UTC start, UTC end): one cycle at constant speeds
    (0.0, 13.0, "02:34:08.40", "02:34:44.20"),       # leg 2: down to the tube, the pull, the carry
    (13.0, 19.8, "02:34:44.20", "02:34:52.70"),      # the drop, the camera's look, leg 3 starts
    (19.8, 32.0, "02:34:52.70", "02:35:27.20"),      # leg 3: the pick in the box, the carry, the push
]
B_SHOT = (32.0, 50.0, "02:35:27.20", "05:42:00.30")  # the rest of the run, to the arm at rest
RAMP_UP, RAMP_DOWN, BLEND_MAX_S = 1.0, 5.0, 6.0
STOP_ASKED, PARKED = "05:41:30", "05:42:00"          # jss265's "Stop the run!"; the arm at rest
LOOK = (15.9, 20.6)                                  # out: the camera's look after leg 2's drop
NARRATION_AT = [0.40, 5.45, 10.45, 16.75, None, 32.30, None, 50.55]   # None: placed in main()
GAUGE_UNTIL = 50.0
INSET_MID, INSET_PPM = 150, 12.0                     # the end card's chart: midway (px), px per mm
YELLOW, CYAN, ORANGE, BLUE = (63, 210, 255), (255, 208, 0), (48, 114, 244), (224, 125, 37)
GX, GW, GY = 140, 800, 1452                          # gauge: left edge, width, track top (canvas px)
MM = GW / 100.0                                      # px per mm over -50..+50 mm


def utc(hms):
    h, m, s = hms.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)    # seconds after 00:00 UTC on 11 Dec


def wall(sec):
    return DAY + dt.timedelta(seconds=sec)


def mst(sec, fmt="%-I:%M:%S %p"):
    return wall(sec).astimezone(MST).strftime(fmt)


def iso(s):
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return (t - DAY).total_seconds()


def probe_start(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=start_time", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


# ------------------------------------------------------------------ frames
class Stream:
    """A video's frames in order, as (UTC seconds, the cell's crop), read forward only."""

    def __init__(self, parts, cropped):
        self.parts, self.cropped, self.buf, self.cap, self.t0 = list(parts), cropped, [], None, None
        self.first = parts[0][1]
        self.last = None

    def _next(self):
        while True:
            if self.cap is None:
                if not self.parts:
                    return None
                path, self.t0 = self.parts.pop(0)
                self.cap = cv2.VideoCapture(str(path))
            ok, img = self.cap.read()
            if ok:
                t = self.t0 + self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                if not self.cropped:
                    x, y, w, h = CROP
                    img = img[y:y + h, x:x + w]
                return t, img
            self.cap.release(); self.cap = None

    def window(self, a, b):
        """The frames with a <= t <= b, or the nearest one; drops what's before a."""
        while not self.buf or self.buf[-1][0] < b:
            f = self._next()
            if f is None:
                break
            self.buf.append(f)
        self.buf = [f for f in self.buf if f[0] >= a - 3.0]
        got = [f for f in self.buf if a <= f[0] <= b]
        if not got and self.buf:
            mid = (a + b) / 2
            got = [min(self.buf, key=lambda f: abs(f[0] - mid))]
        return got


class Warp:
    """B's source time: the speed rises from v0 to vmax over `up` s, holds, and falls
    exponentially to real time over the last `down` s; vmax so the whole span fits."""

    def __init__(self, dur, span, v0, up=RAMP_UP, down=RAMP_DOWN):
        self.d, self.span, self.v0, self.up, self.down = dur, span, v0, up, down
        lo, hi = v0 * 1.01, 1e5
        for _ in range(200):
            vm = math.sqrt(lo * hi)
            lo, hi = (lo, vm) if self.total(vm) > span else (vm, hi)
        self.vmax = math.sqrt(lo * hi)

    def total(self, vm):
        return (self.up * (vm - self.v0) / math.log(vm / self.v0) + (self.d - self.up - self.down) * vm
                + self.down * (vm - 1) / math.log(vm))

    def speed(self, u):
        if u < self.up:
            return self.v0 * (self.vmax / self.v0) ** (u / self.up)
        if u > self.d - self.down:
            return self.vmax ** ((self.d - u) / self.down)
        return self.vmax

    def src(self, u):
        vm, v0, r = self.vmax, self.v0, math.log(self.vmax / self.v0)
        if u <= self.up:
            return v0 * self.up / r * (math.exp(r * u / self.up) - 1)
        if u <= self.d - self.down:
            return self.up * (vm - v0) / r + vm * (u - self.up)
        return self.span - self.down / math.log(vm) * (vm ** ((self.d - u) / self.down) - 1)


def timeline():
    """[(out t, UTC s, speed, part)] for every output frame up to the end card."""
    a_speed = [(utc(b) - utc(a)) / (ob - oa) for oa, ob, a, b in A_SHOTS]
    b0, b1 = utc(B_SHOT[2]), utc(B_SHOT[3])
    warp = Warp(B_SHOT[1] - B_SHOT[0], b1 - b0, a_speed[-1])
    rows = []
    for k in range(int(round(END * FPS))):
        t = k / FPS
        for (oa, ob, a, _), v in zip(A_SHOTS, a_speed):
            if oa <= t < ob:
                rows.append((t, utc(a) + (t - oa) * v, v, "A"))
                break
        else:
            if t < B_SHOT[1]:
                u = t - B_SHOT[0]
                rows.append((t, b0 + warp.src(u), warp.speed(u), "B"))
            else:
                rows.append((t, b1, 0.0, "end"))
    return rows, warp


# ------------------------------------------------------------------ pictures
def to_canvas(px, py):
    return (px - CROP[0]) * PANEL_W / CROP[2], PANEL_Y + (py - CROP[1]) * PANEL_H / CROP[3]


def compose(cell, darken=0.0, zoom=1.0):
    """The cell (CROP size, BGR) as the 1080x1056 panel over a blurred, darkened copy of itself."""
    p = cv2.resize(cell, (PANEL_W, PANEL_H), interpolation=cv2.INTER_LANCZOS4)
    if zoom != 1.0:
        zw, zh = int(PANEL_W / zoom), int(PANEL_H / zoom)
        x0, y0 = (PANEL_W - zw) // 2, (PANEL_H - zh) // 2
        p = cv2.resize(p[y0:y0 + zh, x0:x0 + zw], (PANEL_W, PANEL_H), interpolation=cv2.INTER_CUBIC)
    p = cv2.addWeighted(p, 1.4, cv2.GaussianBlur(p, (0, 0), 1.3), -0.4, 0)
    bw = int(round(PANEL_W * H / PANEL_H))
    bg = cv2.resize(p, (bw // 10, H // 10), interpolation=cv2.INTER_AREA)
    bg = cv2.GaussianBlur(bg, (0, 0), 3.0)
    bg = cv2.resize(bg, (bw, H), interpolation=cv2.INTER_LINEAR)[:, (bw - W) // 2:(bw - W) // 2 + W]
    gray = cv2.cvtColor(bg, cv2.COLOR_BGR2GRAY)[:, :, None]
    bg = np.clip((0.7 * bg + 0.3 * gray) * 0.55 - 12, 0, 255).astype(np.uint8)
    out = bg
    if darken:
        p = np.clip(p.astype(np.float32) * (1 - darken), 0, 255).astype(np.uint8)
    out[PANEL_Y:PANEL_Y + PANEL_H] = p
    return out


def blend(frames):
    if len(frames) == 1:
        return frames[0][1]
    return np.mean([f[1].astype(np.float32) for f in frames], axis=0).astype(np.uint8)


def draw_clock(img, sec, speed, cx=172, cy=166, r=126):
    """An analog clock showing MST at sec (UTC seconds), with a second hand once it's slow."""
    over = img.copy()
    cv2.circle(over, (cx, cy), r, (28, 24, 22), -1, cv2.LINE_AA)
    cv2.addWeighted(over, 0.78, img, 0.22, 0, img)
    cv2.circle(img, (cx, cy), r, (235, 235, 235), 5, cv2.LINE_AA)
    for i in range(60):
        a = math.radians(i * 6)
        r0 = r - (24 if i % 5 == 0 else 12)
        p0 = (int(cx + r0 * math.sin(a)), int(cy - r0 * math.cos(a)))
        p1 = (int(cx + (r - 9) * math.sin(a)), int(cy - (r - 9) * math.cos(a)))
        cv2.line(img, p0, p1, (235, 235, 235) if i % 5 == 0 else (150, 150, 150), 5 if i % 5 == 0 else 2, cv2.LINE_AA)
    t = wall(sec).astimezone(MST)
    s = t.second + t.microsecond / 1e6
    m = t.minute + s / 60
    h = (t.hour % 12) + m / 60

    def hand(frac, length, width, colour, tail=14):
        a = 2 * math.pi * frac
        p0 = (int(cx - tail * math.sin(a)), int(cy + tail * math.cos(a)))
        p1 = (int(cx + length * math.sin(a)), int(cy - length * math.cos(a)))
        cv2.line(img, p0, p1, colour, width, cv2.LINE_AA)

    hand(h / 12, r * 0.52, 12, (245, 245, 245))
    hand(m / 60, r * 0.80, 8, YELLOW)
    if speed < 40:
        hand(s / 60, r * 0.86, 3, (59, 56, 229), tail=22)
    cv2.circle(img, (cx, cy), 9, (245, 245, 245), -1, cv2.LINE_AA)


def draw_gauge(img, mm, prev_mm, since, inside):
    """The gear's place between the clips: + (the far clip) is left, as on screen."""
    def gx(v):
        return GX + GW / 2 - max(-50.0, min(50.0, v)) * MM
    over = img.copy()
    cv2.rectangle(over, (GX, GY), (GX + GW, GY + 14), (230, 230, 230), -1)
    cv2.addWeighted(over, 0.35, img, 0.65, 0, img)
    for x0 in (GX, GX + GW - int(15 * MM)):
        cv2.rectangle(img, (x0, GY - 10), (x0 + int(15 * MM), GY + 24), BLUE, -1, cv2.LINE_AA)
    cx = int(GX + GW / 2)
    cv2.rectangle(img, (cx - 2, GY - 12), (cx + 2, GY + 26), (240, 240, 240), -1)
    if mm is None:
        return
    f = min(1.0, since / 0.25) if prev_mm is not None else 1.0       # slide 0.25 s to the new place
    f = 1 - (1 - f) ** 3
    x = gx(prev_mm + (mm - prev_mm) * f) if prev_mm is not None else gx(mm)
    col = YELLOW if inside else ORANGE
    cv2.rectangle(img, (int(x) - 8, GY - 16), (int(x) + 8, GY + 30), col, -1, cv2.LINE_AA)


def box_geometry(src, leg2_end):
    """The box's rim and the edge the camera read after leg 2's drop, in canvas pixels."""
    cap = cv2.VideoCapture(str(src / "segA.ts"))
    first = utc(FILES[CUTS["segA.ts"]]) + probe_start(src / "segA.ts") - FIRST_PTS
    cap.set(cv2.CAP_PROP_POS_MSEC, (leg2_end + 0.6 - first) * 1000.0)
    ok, image = cap.read()
    if not ok:
        return None
    camera = V.Camera.load(str(W1 / S.CALIBRATION_FILE)).scaled(1920 / S.CAMERA_SIZE[0])
    det = V.detect(image)
    box = V.locate(det, S.BOX_TAGS, S.BOX_TAG_SIZE_MM, camera, S.BOX_FLOOR_MM)
    if box is None:
        return None
    lx, ly, top = 172.0, 31.0, S.BOX_WALL_HEIGHT_MM
    rim = camera.project([box.to_arm(p) for p in ((-lx, -ly, top), (lx, -ly, top), (lx, ly, top), (-lx, ly, top))])
    z = S.BOX_LEDGE_MM + S.AUGER_TUBE_DIAMETER_MM - 1.0
    edge_x = float(next(r for r in csv.DictReader(open(S3 / "cycles.csv")) if r["leg"] == "2")["edge_mm"])
    tick = camera.project([box.to_arm((edge_x, y, z)) for y in (-20.0, 20.0)])
    return {"rim": [to_canvas(*p) for p in rim], "tick": [to_canvas(*p) for p in tick], "edge_mm": edge_x,
            "box": repr(box)}


def draw_look(img, geo, t):
    a, b = LOOK
    if geo is None or not (a <= t < b):
        return
    alpha = min(1.0, (t - a) / 0.3, (b - t) / 0.3)
    over = img.copy()
    rim = np.array(geo["rim"], np.float32)
    pts = np.round(rim * 4).astype(np.int32).reshape(-1, 1, 2)
    cv2.fillPoly(over, [pts], CYAN, cv2.LINE_AA, shift=2)
    cv2.addWeighted(over, 0.16 * alpha, img, 1 - 0.16 * alpha, 0, img)
    over = img.copy()
    cv2.polylines(over, [pts], True, CYAN, 4, cv2.LINE_AA, shift=2)
    (x0, y0), (x1, y1) = geo["tick"]
    cv2.line(over, (int(x0), int(y0)), (int(x1), int(y1)), (255, 0, 255), 7, cv2.LINE_AA)
    cv2.addWeighted(over, alpha, img, 1 - alpha, 0, img)


def end_inset(gears):
    """A small dark chart for the end card: the gear after each of the 146 pushes."""
    w, h = 940, 330
    img = np.zeros((h, w, 3), np.uint8)
    img[:] = (30, 26, 24)
    x0, x1, y_mid, ppm = 60, w - 24, INSET_MID, INSET_PPM
    cv2.rectangle(img, (x0, int(y_mid - 4 * ppm)), (x1, int(y_mid + 4 * ppm)), (88, 70, 50), -1)
    cv2.line(img, (x0, y_mid), (x1, y_mid), (170, 170, 170), 1, cv2.LINE_AA)
    n = len(gears)
    pts = [(int(x0 + (i + 0.5) * (x1 - x0) / n), int(y_mid - mm * ppm)) for i, (_, mm) in enumerate(gears)]
    for p, (_, mm) in zip(pts, gears):
        cv2.circle(img, p, 5, YELLOW if abs(mm) <= 4 else ORANGE, -1, cv2.LINE_AA)
    return img


# ------------------------------------------------------------------ overlay (ASS)
HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Brand,Inter,30,&H00D8D0C8,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,3,0,1,2,0,8,60,60,0,1
Style: Title,Inter,66,&H003FD2FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,3,0,8,40,40,0,1
Style: Sub,Inter,38,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,8,40,40,0,1
Style: Dim,Inter,32,&H00C8C8C8,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,8,40,40,0,1
Style: Box,Inter,38,&H00FFFFFF,&H00FFFFFF,&H00181818,&H00000000,-1,0,0,0,100,100,0,0,3,12,0,7,0,0,0,1
Style: Mono,DejaVu Sans Mono,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,7,0,0,0,1
Style: Info,Inter,36,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,2,0,7,0,0,0,1
Style: Banner,Inter,60,&H00FFFFFF,&H00FFFFFF,&H003B38E5,&H00000000,-1,0,0,0,100,100,1,0,3,22,0,5,0,0,0,1
Style: Gauge,Inter,28,&H00E0E0E0,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,2,0,5,0,0,0,1
Style: Caption,Inter,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,8,60,60,1580,1
Style: Foot,Inter,28,&H00C0B8B0,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,2,60,60,40,1
Style: EndBig,Inter,120,&H003FD2FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,4,0,5,40,40,0,1
Style: EndLine,Inter,50,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,5,40,40,0,1
Style: EndDim,Inter,38,&H00C8C8C8,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,3,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
A_YELLOW, A_GREEN, A_CYAN, A_ORANGE = "&H003FD2FF&", "&H0054B91D&", "&H00FFD000&", "&H003072F4&"


def ass_time(s):
    s = max(s, 0.0)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


class Ass:
    def __init__(self):
        self.ev = []

    def add(self, style, a, b, text, layer=0):
        if b - a > 0.005:
            self.ev.append(f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{text}")

    def track(self, style, pos, values, layer=1):
        """values: [(out t, text)] per frame; one event per run of the same text."""
        run_t, run_v = None, None
        for t, v in values + [(values[-1][0] + 1 / FPS, None)]:
            if v != run_v:
                if run_v:
                    self.add(style, run_t, t, pos + run_v, layer)
                run_t, run_v = t, v
        return self

    def write(self, path):
        Path(path).write_text(HEAD + "\n".join(self.ev) + "\n", encoding="utf-8")


def speed_text(v):
    if v < 1.08:
        return r"{\c&H3B38E5&}●{\c&HFFFFFF&} REAL TIME"
    s = f"{v:.1f}" if v < 9.95 else f"{v:.0f}" if v < 100 else f"{round(v, -1):.0f}"
    return rf"{{\fnDejaVu Sans}}▶▶{{\fnInter}} {s}× SPEED"


def overlay(ass, rows, legs, gears, vo_starts, words, lens, captions, stop_t, run):
    a_end, b_end = B_SHOT[0], B_SHOT[1]
    first_leg = iso(legs[0]["start_utc"])
    # header in the cycle: the summary
    ass.add("Brand", 0, a_end, r"{\pos(540,44)}BYU VERTICAL CLOUD LAB")
    ass.add("Title", 0, a_end, r"{\pos(540,92)\fad(200,0)}3 H 8 MIN · 146 CYCLES")
    ass.add("Sub", 0, a_end, r"{\pos(540,182)\fad(200,0)}PiPER moves the auger on its own")
    ass.add("Dim", 0, a_end, r"{\pos(540,236)\fad(200,0)}clips → box → clips · 292 moves · 10 Dec 2026")
    # header under the hyperspeed: the clock (drawn in the frames) and the counters
    ass.add("Info", a_end, b_end, rf"{{\an7\pos(340,40)\c{A_YELLOW}\fs44\fad(150,0)}}THE WHOLE RUN")
    vals_time, vals_el, vals_cyc, vals_speed, vals_leg = [], [], [], [], []
    for t, sec, v, part in rows:
        if part == "end":
            break
        n_leg = sum(1 for r in legs if iso(r["start_utc"]) <= sec)
        leg = legs[max(n_leg - 1, 0)]
        vals_speed.append((t, speed_text(v)))
        if part == "A":
            vals_time.append((t, mst(sec)))
            way = "clips → box" if leg["direction"] == "out" else "box → clips"
            vals_leg.append((t, rf"LEG {leg['leg']}{{\b0}} · {way}"))
        else:
            vals_el.append((t, mst(sec)))
            el = int(sec - first_leg)
            vals_cyc.append((t, f"elapsed {el // 3600}:{el % 3600 // 60:02d}:{el % 60:02d}\\N"
                                f"cycle {leg['cycle']} of 146 · leg {leg['leg']}"))
    ass.track("Box", rf"{{\an7\pos(28,{PANEL_Y + 18})\fnDejaVu Sans Mono}}", vals_time)
    ass.track("Box", rf"{{\an1\pos(28,{PANEL_Y + PANEL_H - 24})}}", vals_leg)
    ass.track("Box", rf"{{\an9\pos(1052,{PANEL_Y + 18})}}", vals_speed)
    ass.track("Mono", r"{\an7\pos(340,98)}", vals_el)
    ass.track("Info", r"{\an7\pos(342,180)\b0}", vals_cyc)
    # the camera's look
    a, b = LOOK
    ass.add("Box", a, b, rf"{{\an5\pos(540,{PANEL_Y + 905})\fad(250,250)}}{{\c{A_CYAN}}}CAMERA CHECK{{\c&HFFFFFF&}}"
            r"\N{\b0\fs34}the auger landed 4 mm from where it was let go"
            r"\N{\b0\fs34}→ the next grip moves 4 mm to match", layer=2)
    # the gauge's labels, and what it reads
    ass.add("Gauge", 0, GAUGE_UNTIL, rf"{{\an4\pos({GX},{GY - 36})}}GEAR AFTER EACH PUSH")
    ass.add("Gauge", 0, GAUGE_UNTIL, rf"{{\an5\pos({GX + 7.5 * MM:.0f},{GY + 50})\fs24\b0}}far clip")
    ass.add("Gauge", 0, GAUGE_UNTIL, rf"{{\an5\pos({GX + GW / 2:.0f},{GY + 50})\fs24\b0}}midway")
    ass.add("Gauge", 0, GAUGE_UNTIL, rf"{{\an5\pos({GX + GW - 7.5 * MM:.0f},{GY + 50})\fs24\b0}}camera's clip")
    vals_g = []
    for t, sec, v, part in rows:
        if t >= GAUGE_UNTIL:
            break
        done = [(w, mm) for w, mm in gears if w <= sec]
        if not done:
            continue
        if part == "A":
            txt = f"{abs(done[-1][1]):.1f} mm from midway"
        else:
            k = sum(abs(mm) <= 4.0 for _, mm in done)
            txt = f"within 4 mm: {k} of {len(done)}"
        col = A_YELLOW if abs(done[-1][1]) <= 4.0 else A_ORANGE
        vals_g.append((t, rf"{{\c{col}}}{txt}"))
    ass.track("Gauge", rf"{{\an6\pos({GX + GW},{GY - 36})}}", vals_g)
    # the stop
    ass.add("Banner", stop_t, stop_t + 1.9, rf"{{\pos(540,{PANEL_Y + 120})\fad(100,300)}}"
            r"{\fnDejaVu Sans}■{\fnInter} STOP REQUESTED\N{\fs42\b0}10:41:30 PM · it finishes the move", layer=3)
    # captions from Kokoro's word times
    for line, chunks in enumerate(captions, 1):
        ws, start = words[str(line)], vo_starts[line - 1]
        for j, (wi, text) in enumerate(chunks):
            ca = start + max(ws[wi][1], 0.0)
            cb = start + (max(ws[chunks[j + 1][0]][1], 0.0) if j + 1 < len(chunks) else lens[line - 1] + 0.15)
            ass.add("Caption", ca - 0.05, cb, text, layer=2)
    # the end card
    e = b_end
    ass.add("Brand", e, END, r"{\pos(540,44)}BYU VERTICAL CLOUD LAB")
    ass.add("EndDim", e + 0.05, END, rf"{{\pos(540,{PANEL_Y + 60})\c{A_GREEN}\b1\fad(200,0)}}PARKED · 10:42 PM", layer=2)
    ass.add("EndBig", e + 0.15, END, rf"{{\pos(540,{PANEL_Y + 190})\fad(250,0)}}3 h 8 min", layer=2)
    ass.add("EndLine", e + 0.45, END, rf"{{\pos(540,{PANEL_Y + 320})\fad(250,0)}}146 full cycles · 292 moves", layer=2)
    ass.add("EndDim", e + 0.75, END, rf"{{\pos(540,{PANEL_Y + 390})\fad(250,0)}}every move went through · unattended", layer=2)
    ass.add("EndLine", e + 1.2, END, rf"{{\pos(540,{PANEL_Y + 500})\fad(250,0)\c{A_YELLOW}}}145 of 146 pushes:", layer=2)
    ass.add("EndLine", e + 1.2, END, rf"{{\pos(540,{PANEL_Y + 562})\fad(250,0)\c{A_YELLOW}}}gear within 4 mm of center", layer=2)
    ass.add("EndDim", e + 1.6, END, rf"{{\pos(540,{PANEL_Y + 630})\fad(250,0)}}the clips are 35 mm away on each side", layer=2)
    ass.add("Gauge", e + 1.6, END, rf"{{\an4\pos(72,{PANEL_Y + 716})\fad(250,0)}}WHERE THE GEAR SAT AFTER EACH PUSH", layer=2)
    y_mid = PANEL_Y + 740 + INSET_MID
    for mm, txt in ((4, "+4 mm"), (0, "midway"), (-4, "−4 mm")):
        ass.add("Gauge", e + 1.6, END, rf"{{\an6\pos(126,{y_mid - mm * INSET_PPM:.0f})\fs22\b0\fad(250,0)}}{txt}", layer=2)
    ass.add("Gauge", e + 1.6, END, rf"{{\an4\pos({70 + 60 + 0.606 * 856 + 14:.0f},{y_mid + 7 * INSET_PPM:.0f})\fs22\b0\fad(250,0)"
            rf"\c{A_ORANGE}}}push 89: −7 mm", layer=2)
    ass.add("Gauge", e + 1.6, END, rf"{{\an5\pos(540,{PANEL_Y + 740 + 312})\fs22\b0\fad(250,0)}}push 1 → push 146", layer=2)
    ass.add("Foot", 0, END, "github.com/vertical-cloud-lab/robot-arms · PR #83")


# ------------------------------------------------------------------ sound
def blip(path, sr=48000):
    import soundfile as sf
    t = np.arange(int(0.42 * sr)) / sr
    out = np.zeros_like(t)
    for f0, at in ((1568.0, 0.0), (2349.3, 0.11)):
        tt = t - at
        env = np.where(tt >= 0, np.exp(-np.clip(tt, 0, None) * 26.0), 0.0)
        out += 0.22 * env * np.sin(2 * np.pi * f0 * np.clip(tt, 0, None))
    sf.write(path, np.stack([out, out], 1).astype(np.float32), sr)


def mix_audio(vo, music, starts, lens, sfx, out, sr=48000):
    """Voice on top; the music VOICE_GAP_DB under the voice's loudness between lines, ducked DUCK_DB
    more while a line plays, and BOOST_DB up where the hyperspeed has no voice. -14 LUFS."""
    import pyloudnorm as pyln
    import soundfile as sf
    from scipy.signal import resample_poly
    n = int(END * sr)
    voice = np.zeros(n)
    for i, s in enumerate(starts):
        a, r = sf.read(Path(vo) / f"line{i + 1}.wav")
        a = resample_poly(a, sr, r) if r != sr else a
        k = int(s * sr)
        voice[k:k + len(a)] += a[:n - k]
    mus, r = sf.read(music, always_2d=True)
    mus = mus[:n]
    meter = pyln.Meter(sr)
    lv, lm = meter.integrated_loudness(voice), meter.integrated_loudness(mus)
    t = np.arange(n) / sr
    talking = np.zeros(n)
    for s, ln in zip(starts, lens):
        talking[(t >= s - 0.15) & (t <= s + ln + 0.1)] = 1.0
    k = int(0.35 * sr)                                      # smooth the ducking in and out
    talking = np.convolve(talking, np.ones(k) / k, mode="same")
    quiet_b = ((t > B_SHOT[0] + 1.5) & (t < starts[6] - 0.3)).astype(float)
    quiet_b = np.convolve(quiet_b, np.ones(int(0.8 * sr)) / int(0.8 * sr), mode="same")
    db = (lv - VOICE_GAP_DB - lm) - DUCK_DB * talking + BOOST_DB * quiet_b
    mix = mus * (10 ** (db / 20))[:, None] + voice[:, None]
    fx, r = sf.read(sfx[0], always_2d=True)
    k = int(sfx[1] * sr)
    mix[k:k + len(fx)] += fx[:n - k] * 0.7
    mix *= 10 ** ((-14.0 - meter.integrated_loudness(mix)) / 20)
    sf.write(out, mix.astype(np.float32), sr, subtype="FLOAT")
    return lv, lm


VOICE_GAP_DB, DUCK_DB, BOOST_DB = 10.0, 9.0, 6.0


def duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--vo", required=True)
    ap.add_argument("--music", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default="build")
    ap.add_argument("--frames", help="only render these out times (s, comma-separated) as JPEGs, to check")
    args = ap.parse_args()
    src, work = Path(args.src), Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(HERE))
    from narration import LINES

    legs = list(csv.DictReader(open(S3 / "cycles.csv", newline="")))
    by_leg = {int(r["leg"]): r for r in legs}
    gears = [(iso(by_leg[int(r["leg"])]["released_utc"]), float(r["gear_off_mm"]))
             for r in csv.DictReader(open(S3 / "gear.csv", newline="")) if r["direction"] == "in" and r["gear_off_mm"]]
    rows, warp = timeline()
    out_of = lambda sec: next(t for t, s, _, p in rows if s >= sec and p != "end")   # noqa: E731
    stop_t = out_of(utc(STOP_ASKED))
    words = json.load(open(Path(args.vo) / "words.json"))
    lens = [duration(Path(args.vo) / f"line{i}.wav") for i in range(1, len(LINES) + 1)]
    starts = list(NARRATION_AT)
    push3 = out_of(iso(by_leg[3]["released_utc"]))
    starts[4] = round(push3 - lens[4] + 0.2, 2)          # "...between the clips. Every time." ends on leg 3's push
    stop_word = words["7"][8][1]                         # "stop"
    starts[6] = round(min(stop_t - stop_word + 0.1, B_SHOT[1] + 0.25 - lens[6]), 2)
    geo = box_geometry(src, iso(by_leg[2]["end_utc"]))
    print(f"B: {B_SHOT[1] - B_SHOT[0]:.0f} s, up to {warp.vmax:.0f}x; stop banner at {stop_t:.2f} s; "
          f"push 3 at {push3:.2f} s; narration at {starts}; box {geo and geo['box']}")

    def first(name):
        return utc(FILES[CUTS[name]]) + probe_start(src / name) - FIRST_PTS
    seg_a = Stream([(src / "segA.ts", first("segA.ts"))], cropped=False)
    keys = Stream([(src / f"kf_{f}.mkv", utc(s)) for f, s in FILES.items()], cropped=True)
    tail = Stream([(src / "end.ts", first("end.ts"))], cropped=False)
    full = [(seg_a, first("segA.ts"), first("segA.ts") + duration(src / "segA.ts") - 0.2),
            (tail, first("end.ts"), first("end.ts") + duration(src / "end.ts") - 0.3)]
    inset = end_inset(gears)
    only = [round(float(x) * FPS) for x in args.frames.split(",")] if args.frames else None

    ass = Ass()
    overlay(ass, rows, legs, gears, starts, words, lens, [c for _, c in LINES], stop_t, None)
    ass.write(work / "overlay.ass")
    enc = None
    if only is None:
        enc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS),
             "-i", "-", "-vf", f"subtitles={work / 'overlay.ass'},fade=t=in:st=0:d=0.3,fade=t=out:st={END - 0.6:.2f}:d=0.6",
             "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS),
             str(work / "video.mp4")], stdin=subprocess.PIPE)
    last_cell, prev_g, g_since, g_now, n_done = None, None, 0.0, None, 0
    for k, (t, sec, v, part) in enumerate(rows):
        if only is not None and k > max(only):
            break
        if part != "end":
            span = min(v / FPS, BLEND_MAX_S) if part == "B" else min(v / FPS, 0.15)
            a, b = sec - span / 2, sec + span / 2
            frames = None
            if span < 2.0:
                for stream, f0, f1 in full:
                    if f0 <= a and b <= f1:
                        frames = stream.window(a, b)
                        break
            if frames is None:
                frames = keys.window(a, b)
            cell = blend(frames)
            last_cell = cell
            img = compose(cell)
            if part == "B":
                draw_clock(img, sec, v)
            draw_look(img, geo, t)
            done = [mm for w, mm in gears if w <= sec]
            if len(done) != n_done:
                prev_g, g_now, g_since, n_done = g_now, done[-1], 0.0, len(done)
            else:
                g_since += 1 / FPS
            if t < GAUGE_UNTIL:
                draw_gauge(img, g_now, prev_g, g_since, g_now is not None and abs(g_now) <= 4.0)
        else:
            e = (t - B_SHOT[1]) / (END - B_SHOT[1])
            img = compose(last_cell, darken=min(0.62, 0.62 * (t - B_SHOT[1]) / 0.5), zoom=1.0 + 0.04 * e)
            if t >= B_SHOT[1] + 1.6:
                y0, x0 = PANEL_Y + 740, (W - inset.shape[1]) // 2
                al = min(1.0, (t - B_SHOT[1] - 1.6) / 0.3)
                roi = img[y0:y0 + inset.shape[0], x0:x0 + inset.shape[1]]
                img[y0:y0 + inset.shape[0], x0:x0 + inset.shape[1]] = cv2.addWeighted(inset, 0.92 * al, roi, 1 - 0.92 * al, 0)
        if only is not None:
            if k in only:
                cv2.imwrite(str(work / f"frame_{t:05.2f}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 88])
            continue
        enc.stdin.write(img.tobytes())
        if k % 150 == 0:
            print(f"  {t:5.1f} s  {part}  {mst(sec)}  {v:7.1f}x  frames {len(frames) if part != 'end' else 0}", flush=True)
    if enc is None:
        return
    enc.stdin.close(); enc.wait()
    blip(work / "blip.wav")
    lv, lm = mix_audio(args.vo, args.music, starts, lens, (work / "blip.wav", LOOK[0] + 0.05), work / "mix.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "video.mp4"), "-i", str(work / "mix.wav"),
                    "-af", "alimiter=limit=0.79:level=false", "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", args.out], check=True)
    json.dump({"a_shots": A_SHOTS, "b_shot": B_SHOT, "vmax": round(warp.vmax, 1), "stop_banner_at": round(stop_t, 2),
               "narration_at": starts, "voice_lufs": round(lv, 1), "music_lufs": round(lm, 1), "box": geo}, open(work / "timeline.json", "w"), indent=1)
    print(f"wrote {args.out}: {END} s, up to {warp.vmax:.0f}x; voice {lv:.1f}, music {lm:.1f} LUFS before the mix")


if __name__ == "__main__":
    main()
