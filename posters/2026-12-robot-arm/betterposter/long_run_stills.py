#!/usr/bin/env python3
"""Poster D's three photos of the long cycle test: the arm picking the auger out of the box, holding
it in the air and pushing it into the clips (Chris's request on PR #102, 11 Dec 2026).

    python long_run_stills.py --fetch     # copies 30 MB of the video from mpzy, then crops
    python long_run_stills.py SEGMENT.ts  # crops from a copy you already have

They are three frames of round trip 61 (leg 121, box -> clips) of PR #83's session 3, about
03:51 UTC on 11 Dec 2026 (8:51 pm MT, 10 Dec), from the front camera's recording. That recording
stays on mpzy (1920 x 1080, 15 fps, H.264 in MPEG-TS, not blurred; no one is in these frames):
session 3's second file, 20261211T033315Z.ts, which starts at 03:33:15.8 UTC (PR #83's
session-20261211/cycles/README.md, "The videos"). --fetch reads 30 MB of it, from byte 418,000,000,
over SSH at 1 MB/s and writes nothing on the Pi. Times below are the stream's own timestamps
(seconds into that file); leg 121 ran from about 1077.8 s to 1113.5 s.

All three use the same crop, so the arm moves across a still cell. pip install imageio-ffmpeg pillow.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "images"
VIDEO = ("robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/cycles/20261211-023228Z/video/"
         "20261211T033315Z.ts")                     # under the login user's home on mpzy
START, LENGTH, RATE = 418_000_000, 30_000_000, 1_000_000
CROP = (610, 140, 1370, 951)                        # x0, y0, x1, y1 in the 1920 x 1080 frame
# output name: the frame's timestamp in the file (s), what it shows
STILLS = {
    "long-run-pick.jpg": (1086.0, "the fingers closed on the auger in the box"),
    "long-run-carry.jpg": (1093.0, "the auger lifted out of the box, in the air"),
    "long-run-push.jpg": (1108.0, "the auger pushed into the clips, still in the fingers"),
}


def fetch(out):
    """Copy the byte range read-only, throttled on this side so the Pi's Wi-Fi isn't swamped."""
    host = f'{os.environ["CAM2_PI_USERNAME"]}@{os.environ["CAM2_PI_HOSTNAME"]}'
    cmd = f"tail -c +{START + 1} ~/'{VIDEO}' | head -c {LENGTH}"
    p = subprocess.Popen(["ssh", "-o", "BatchMode=yes", "-o", "LogLevel=ERROR", host, cmd], stdout=subprocess.PIPE)
    got, t0 = 0, time.time()
    with open(out, "wb") as f:
        while chunk := p.stdout.read(65536):
            f.write(chunk)
            got += len(chunk)
            if (ahead := got / RATE - (time.time() - t0)) > 0:
                time.sleep(ahead)
    if p.wait() or got != LENGTH:
        sys.exit(f"copy failed: {got} bytes, exit {p.returncode}")


def main():
    import imageio_ffmpeg

    ff = imageio_ffmpeg.get_ffmpeg_exe()
    tmp = Path(tempfile.mkdtemp())
    if sys.argv[1:] == ["--fetch"]:
        seg = tmp / "segment.ts"
        fetch(seg)
    elif len(sys.argv) == 2:
        seg = Path(sys.argv[1])
    else:
        sys.exit(__doc__)
    # the copy starts mid-stream, so its first timestamp says where in the file it begins
    probe = subprocess.run([ff, "-hide_banner", "-i", str(seg)], capture_output=True, text=True).stderr
    first = float(probe.split("start: ")[1].split(",")[0])
    for name, (t, what) in STILLS.items():
        png = tmp / f"{name}.png"
        subprocess.run([ff, "-v", "fatal", "-y", "-ss", f"{t - first:.3f}", "-i", str(seg), "-frames:v", "1", str(png)],
                       check=True)
        Image.open(png).convert("RGB").crop(CROP).save(OUT / name, quality=90, optimize=True)
        print(f"images/{name}: {t:.1f} s into the file, {what}")


if __name__ == "__main__":
    main()
