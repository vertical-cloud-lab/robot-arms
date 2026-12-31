#!/usr/bin/env python3
"""Fresh frames from both cameras, straight from the Pis: wait until each Pi's
/tmp/picam-stream-latest.jpg is newer than --after (Unix time), fetch both, save them, and build
one composite (both views, plus the bed enlarged from each). Prints the paths and frame times.
    frames.py LABEL --after T [--max-wait 90]
"""
import argparse, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw

ap = argparse.ArgumentParser()
ap.add_argument("label")
ap.add_argument("--after", type=float, default=0.0)
ap.add_argument("--max-wait", type=int, default=90)
ap.add_argument("--out", default="/tmp/leg2/frames")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
PIS = {"front": ("CAM2_PI_USERNAME", "CAM2_PI_HOSTNAME"), "back": ("ARM_PI_USERNAME", "ARM_PI_HOSTNAME")}

def fetch(which):
    u, h = (os.environ[k] for k in PIS[which])
    after = int(a.after)
    remote = (f"f=/tmp/picam-stream-latest.jpg; n=0; while [ \"$(stat -c %Y $f 2>/dev/null || echo 0)\" -le {after} ] "
              f"&& [ $n -lt {a.max_wait} ]; do sleep 1; n=$((n+1)); done; stat -c %Y $f; cat $f")
    try:
        p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10", f"{u}@{h}", remote],
                           capture_output=True, timeout=a.max_wait + 40)
    except subprocess.TimeoutExpired:
        return which, None, None, "ssh timed out"
    if p.returncode != 0 or b"\n" not in p.stdout:
        return which, None, None, f"ssh exit {p.returncode}"
    first, rest = p.stdout.split(b"\n", 1)
    mtime = int(first.strip() or 0)
    if not rest.startswith(b"\xff\xd8"):
        return which, mtime, None, "not a JPEG"
    ts = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(mtime))
    path = f"{a.out}/{a.label}_{which}_{ts}.jpg"
    open(path, "wb").write(rest)
    return which, mtime, path, None

with ThreadPoolExecutor(2) as ex:
    res = {w: (m, p, e) for w, m, p, e in ex.map(fetch, PIS)}
ok = True
for w, (m, p, e) in res.items():
    fresh = m is not None and m > a.after
    ok &= bool(p) and fresh
    age = (time.time() - m) if m else None
    print(f"{w}: {'FRESH' if fresh else 'STALE'} frame saved {time.strftime('%H:%M:%SZ', time.gmtime(m)) if m else '?'}"
          f" ({age:.0f} s ago)" if age is not None else f"{w}: no frame", "|", p or e)
if res["front"][1] and res["back"][1]:
    F = Image.open(res["front"][1]).convert("RGB")
    B = Image.open(res["back"][1]).convert("RGB")
    W = 1920
    comp = Image.new("RGB", (W, 540 + 640), (0, 0, 0))
    comp.paste(F.resize((960, 540)), (0, 0))
    comp.paste(B.resize((960, 540)), (960, 0))
    comp.paste(F.crop((180, 120, 660, 440)).resize((960, 640), Image.LANCZOS), (0, 540))
    comp.paste(B.crop((430, 100, 910, 420)).resize((960, 640), Image.LANCZOS), (960, 540))
    d = ImageDraw.Draw(comp)
    for x, y, t in ((8, 8, "front (mpzy)"), (968, 8, "back (eufi)"), (8, 548, "front, bed x2"), (968, 548, "back, printer x2")):
        d.rectangle((x - 4, y - 4, x + 150, y + 16), fill=(0, 0, 0))
        d.text((x, y), t, fill=(255, 255, 0))
    cp = f"{a.out}/{a.label}_composite.jpg"
    comp.save(cp, quality=88)
    print("composite:", cp)
sys.exit(0 if ok else 1)
