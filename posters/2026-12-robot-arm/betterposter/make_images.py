#!/usr/bin/env python3
"""Crop the photos the better-poster layout uses out of files already in this repo's history.

    python make_images.py        # writes images/*.jpg next to this file

Every source is a file at a fixed commit of vertical-cloud-lab/robot-arms, read with `git show`,
so the crops can be made again exactly. SOURCES.md says what each picture shows.
"""
from __future__ import annotations

import io
import subprocess
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE / "images"
WF = "PiPER Sandbox Scripts/Powder-Doser Workflow 1"

# output name: (commit, path in the repo, crop box x0, y0, x1, y1 in source pixels, output width)
CROPS = {
    # mpzy (the front camera), full 4608 x 2592 frame, 4 Dec 2026 01:05 UTC (PR #83): the whole cell
    "cell-real.jpg": ("909e075", f"{WF}/session-20261204/fits/cell_0105utc.jpg", (576, 0, 4608, 2592), 2400),
    # Josh's tape pick, test 2 run 4, 16 Oct 2026 (#19, #20), cropped clear of the clip's own labels
    "chain-tape.jpg": ("a84f477", "docs/static/images/tape_pick.jpg", (0, 66, 916, 676), 916),
    # the arm holding the calibration card in front of mpzy, 3 Dec 2026 (PR #83): first of four poses
    "chain-calibration.jpg": ("909e075", f"{WF}/calibration-20261203/validate_poses.jpg", (0, 0, 800, 600), 800),
    # our arm for the mosaic's last tile: the same frame, around the PiPER and the auger clamp
    "mosaic-piper.jpg": ("909e075", f"{WF}/session-20261204/fits/cell_0105utc.jpg", (1660, 640, 3160, 1490), 1400),
    # the gripper closed on the auger, 3 Dec 2026 (4 Dec UTC, PR #83)
    "chain-auger.jpg": ("909e075", f"{WF}/session-20261204/diag_closed.jpg", (0, 0, 922, 729), 922),
    # after run 7, 10 Dec 2026 22:48 UTC (PR #83): the auger in the box, the clips empty. The lower
    # half of mpzy's before/after close-up, below its label. A stand-in for Clay's box-to-clips test.
    "chain-box.jpg": ("46cd098", f"{WF}/session-20261210/run7/images/run07_before_after.jpg", (0, 580, 908, 1036), 908),
}


def main():
    OUT.mkdir(exist_ok=True)
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE, check=True,
                          capture_output=True, text=True).stdout.strip()
    for name, (commit, path, box, width) in CROPS.items():
        data = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, check=True, capture_output=True).stdout
        im = Image.open(io.BytesIO(data)).convert("RGB").crop(box)
        if im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        im.save(OUT / name, quality=90, optimize=True)
        print(f"{name}: {im.width} x {im.height} from {commit}:{path} {box}")


if __name__ == "__main__":
    main()
