#!/usr/bin/env python3
"""Assemble the summary video from a segment list: stills with a slow push-in, GIF/frame sequences,
lower-third captions, narration clips and the generated music. render.py SEGMENTS.json OUT.mp4"""
import json, os, sys, subprocess, shutil, wave, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageSequence
W, H, FPS = 1280, 720, 25
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"; FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def font(p, s): return ImageFont.truetype(p, s)
segs = json.load(open(sys.argv[1])); out = sys.argv[2]
tmp = "/tmp/vid/frames"; shutil.rmtree(tmp, ignore_errors=True); os.makedirs(tmp)
def fit(im, zoom=1.0, cx=0.5, cy=0.5, bg=(12, 12, 14)):
    """Fit im into W x H (letterbox), then zoom about (cx, cy)."""
    im = im.convert("RGB"); r = min(W / im.width, H / im.height)
    base = Image.new("RGB", (W, H), bg)
    sm = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    base.paste(sm, ((W - sm.width) // 2, (H - sm.height) // 2))
    if zoom != 1.0:
        zw, zh = W / zoom, H / zoom; x0 = cx * W - zw / 2; y0 = cy * H - zh / 2
        x0 = min(max(0, x0), W - zw); y0 = min(max(0, y0), H - zh)
        base = base.crop((int(x0), int(y0), int(x0 + zw), int(y0 + zh))).resize((W, H), Image.LANCZOS)
    return base
def caption(im, text, sub=None):
    if not text: return im
    im = im.copy(); d = ImageDraw.Draw(im, "RGBA")
    f = font(FB, 30); fs = font(FR, 22)
    lines = [(text, f)] + ([(sub, fs)] if sub else [])
    hh = sum(d.textbbox((0, 0), t, font=ff)[3] + 10 for t, ff in lines) + 18
    d.rectangle((0, H - hh - 26, W, H - 26), fill=(0, 0, 0, 165))
    y = H - hh - 26 + 12
    for t, ff in lines:
        d.text((40, y), t, font=ff, fill=(255, 255, 255) if ff is f else (215, 215, 215)); y += d.textbbox((0, 0), t, font=ff)[3] + 10
    return im
def title_card(im, title, sub):
    im = im.copy(); d = ImageDraw.Draw(im, "RGBA")
    d.rectangle((0, 0, W, H), fill=(0, 0, 0, 120))
    f = font(FB, 52); fs = font(FR, 28)
    tw = d.textbbox((0, 0), title, font=f)[2]; d.text(((W - tw) / 2, H / 2 - 70), title, font=f, fill=(255, 255, 255))
    for i, s in enumerate(sub.split("\n")):
        sw = d.textbbox((0, 0), s, font=fs)[2]; d.text(((W - sw) / 2, H / 2 + 10 + 40 * i), s, font=fs, fill=(225, 225, 225))
    return im
def gif_frames(path, step=1):
    g = Image.open(path); fr = []
    for i, f in enumerate(ImageSequence.Iterator(g)):
        if i % step == 0: fr.append(f.convert("RGB"))
    return fr
k = 0; t = 0.0; cues = []
prev_last = None
def emit(im):
    global k
    im.save(f"{tmp}/{k:05d}.jpg", quality=90); k += 1
for s in segs:
    dur = s["dur"]; n = int(round(dur * FPS)); kind = s["kind"]
    t = k / FPS
    if s.get("say"): cues.append((t + s.get("say_at", 0.4), s["say"]))
    if kind == "title":
        img = Image.open(s["src"]); 
        for i in range(n):
            z = 1.0 + 0.04 * i / n
            emit(title_card(fit(img, z), s["title"], s["sub"]))
    elif kind == "stills":
        srcs = s["src"]; per = n // len(srcs)
        for j, src in enumerate(srcs):
            img = Image.open(src) if isinstance(src, str) else Image.open(src[0])
            z0, z1 = (1.0, 1.06) if isinstance(src, str) else (src[1], src[2])
            cx, cy = (0.5, 0.5) if isinstance(src, str) or len(src) < 5 else (src[3], src[4])
            m = per if j < len(srcs) - 1 else n - per * (len(srcs) - 1)
            cap = s.get("caps", [None] * len(srcs))[j]
            sub = s.get("subs", [None] * len(srcs))[j] if s.get("subs") else None
            base_frames = [fit(img, z0 + (z1 - z0) * i / max(1, m - 1), cx, cy) for i in range(m)]
            for i, fr in enumerate(base_frames):
                if i < 8 and prev_last is not None:  # crossfade from the previous shot
                    fr = Image.blend(prev_last, fr, (i + 1) / 9)
                emit(caption(fr, cap, sub))
            prev_last = base_frames[-1]
        continue
    elif kind == "seq":  # a GIF or a list of frames, played to fill dur
        fr = gif_frames(s["src"], s.get("step", 1)) if isinstance(s["src"], str) else [Image.open(p) for p in s["src"]]
        for i in range(n):
            j = min(len(fr) - 1, int(i * len(fr) / n))
            base = fit(fr[j], s.get("zoom", 1.0), s.get("cx", 0.5), s.get("cy", 0.5))
            if i < 8 and prev_last is not None: base = Image.blend(prev_last, base, (i + 1) / 9)
            emit(caption(base, s.get("cap"), s.get("sub")))
        prev_last = fit(fr[-1], s.get("zoom", 1.0), s.get("cx", 0.5), s.get("cy", 0.5))
        t += dur; continue
    prev_last = None
    t += dur
    continue
# fix t for 'stills' (the continue above skipped the increment)
total = k / FPS
print("frames", k, "seconds", round(total, 1))
json.dump({"cues": cues, "total": total}, open("/tmp/vid/cues.json", "w"))
