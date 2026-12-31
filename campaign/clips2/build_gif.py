#!/usr/bin/env python3
"""GIF: the first frame with the front edge and the clips' outlines labelled, then the time-lapse sped
up. build.py OUT.gif [--every N] [--skip HHMMSS-HHMMSS ...] [--end HHMMSS]"""
import os, sys, subprocess, shutil, argparse, re
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "/tmp/gif")
import annot
ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--every", type=int, default=8)
ap.add_argument("--skip", nargs="*", default=[]); ap.add_argument("--end", default="999999")
ap.add_argument("--scale", type=float, default=0.8); ap.add_argument("--fps", type=int, default=12)
ap.add_argument("--final", default=None); ap.add_argument("--final-label", default="")
ap.add_argument("--notes", nargs="*", default=[], help="HHMMSS-HHMMSS=text shown on frames in that window")
a = ap.parse_args()
CROP = (120, 40, 760, 520)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def font(sz):
    try: return ImageFont.truetype(FONT, sz)
    except Exception: return ImageFont.load_default()
frames = sorted(f for f in os.listdir("/tmp/cap") if f.endswith(".jpg"))
def hms(f): return re.search(r"T(\d{6})Z", f).group(1)
skips = [tuple(s.split("-")) for s in a.skip]
notes = []
for n in a.notes:
    rng, txt = n.split("=", 1); lo, hi = rng.split("-"); notes.append((lo, hi, txt))
tmp = "/tmp/gif/frames"; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
W = int((CROP[2]-CROP[0]) * a.scale); H = int((CROP[3]-CROP[1]) * a.scale)
k = 0
def save(im):
    global k
    im.save(f"{tmp}/{k:05d}.png"); k += 1
def label(im, text, xy=(8, 6), sz=15):
    d = ImageDraw.Draw(im); f = font(sz)
    x0, y0, x1, y1 = d.textbbox(xy, text, font=f)
    d.rectangle((x0-4, y0-3, x1+4, y1+3), fill=(0, 0, 0))
    d.text(xy, text, font=f, fill=(255, 255, 255))
# intro: first frame, annotated and labelled
first = Image.open(f"/tmp/cap/{frames[0]}").convert("RGB")
d = annot.annotate(first, plate=True, w=3)
f = font(17)
fe = annot.pp(92, 0); c1 = annot.pp(122, 30); c2 = annot.pp(122, 160)
d.text((fe[0] - 60, fe[1] + 16), "front edge", font=f, fill=(255, 60, 60), stroke_width=3, stroke_fill=(0, 0, 0))
d.text((c1[0] + 30, c1[1] - 4), "clip 1", font=f, fill=(255, 90, 255), stroke_width=3, stroke_fill=(0, 0, 0))
d.text((c2[0] - 40, c2[1] - 52), "clip 2", font=f, fill=(255, 230, 0), stroke_width=3, stroke_fill=(0, 0, 0))
intro = first.crop(CROP).resize((W, H), Image.LANCZOS)
label(intro, f"Before: 30 Dec 2026, {hms(frames[0])[:2]}:{hms(frames[0])[2:4]} UTC", sz=13)
label(intro, "Goal: push both clips off the front edge", xy=(8, H - 26), sz=13)
for _ in range(int(a.fps * 3.5)): save(intro)
# time-lapse
sel = [f for f in frames if hms(f) <= a.end and not any(lo <= hms(f) <= hi for lo, hi in skips)][::a.every]
speed = 2 * a.every * a.fps
for fn in sel:
    im = Image.open(f"/tmp/cap/{fn}").convert("RGB").crop(CROP).resize((W, H), Image.LANCZOS)
    t = hms(fn)
    label(im, f"{t[:2]}:{t[2:4]}:{t[4:]} UTC   x{speed}", sz=13)
    for lo, hi, txt in notes:
        if lo <= t <= hi: label(im, txt, xy=(8, H - 26), sz=13)
    save(im)
last = im.copy()
for _ in range(int(a.fps * 1)): save(last)
if a.final:
    fv = Image.open(a.final).convert("RGB")  # a 1920x1080 front-video still
    fin = fv.crop((240 + CROP[0], 150 + CROP[1], 240 + CROP[2], 150 + CROP[3])).resize((W, H), Image.LANCZOS)
    label(fin, a.final_label, sz=13); label(fin, "parked: relay off, can0 down", xy=(8, H - 26), sz=13)
    for _ in range(int(a.fps * 3)): save(fin)
pal = "/tmp/gif/pal.png"
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(a.fps), "-i", f"{tmp}/%05d.png",
                "-vf", "palettegen=max_colors=128:stats_mode=diff", pal], check=True)
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-framerate", str(a.fps), "-i", f"{tmp}/%05d.png", "-i", pal,
                "-lavfi", "paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", a.out], check=True)
print(a.out, k, "frames", round(os.path.getsize(a.out) / 1e6, 2), "MB", "speed x", speed)
