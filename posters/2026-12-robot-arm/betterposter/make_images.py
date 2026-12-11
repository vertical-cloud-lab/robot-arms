#!/usr/bin/env python3
"""Crop the photos the better-poster layout uses out of files already in this repo's history.

    python make_images.py        # writes images/*.jpg next to this file

Every source is a file at a fixed commit of vertical-cloud-lab/robot-arms, read with `git show`,
so the crops can be made again exactly. SOURCES.md says what each picture shows. Most of those
commits are on PR #83's branch, so fetch it first: `git fetch origin claude/issue-82-20261123-2331`.

Two pictures come from the project page's videos instead (docs/static/videos/ on main, needs
`pip install imageio-ffmpeg`), each showing a move the way sports photos do, several moments on
one picture:
- the tape pick as a motion trail: the arm at eight moments, the earlier ones faint and the last
  one solid, over the camera's empty background (the median of the whole clip, which the moving arm
  doesn't reach most of the time);
- the print taken off the printer as a ghost picture: the carry solid, with the grip on the plate
  before it and the drop into the box after it as ghosts. The arm spends half that clip at the
  printer, so there is no clean background to subtract; a ghost goes only where its frame differs
  from the solid one and is the darker of the two (the arm is black, the cell behind it light).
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
    # the arm holding the calibration card in front of mpzy, 3 Dec 2026 (PR #83): first of four poses
    "chain-calibration.jpg": ("909e075", f"{WF}/calibration-20261203/validate_poses.jpg", (0, 0, 800, 600), 800),
    # the gripper closed on the auger, 3 Dec 2026 (4 Dec UTC, PR #83)
    "chain-auger.jpg": ("909e075", f"{WF}/session-20261204/diag_closed.jpg", (0, 0, 922, 729), 922),
    # Clay's box-to-clips test, 10 Dec 2026 23:27 UTC (PR #83): the auger back in the clips, pushed in
    # by the arm on its first try, the box empty behind it. mpzy's after still, around the clamp and
    # the box; the green outlines and numbers are the camera's tag detections
    "chain-clips.jpg": ("273902b", f"{WF}/session-20261210/back-to-clips/images/spot1_run01_after.jpg",
                        (590, 528, 1030, 796), 440),
    # the cycles-until-failure loop, second try, session 2, 10 Dec 2026 6:03-6:23 pm MT (11 Dec UTC,
    # PR #83): the clamp right after the pushes of round trips 1, 8 and 15 (legs 1, 15 and 29), from
    # the record's six-frame sheet (560 x 350 a frame), around the clamp, the auger and the box, below
    # each frame's own label. The magenta and orange ticks are measure_gear.py's: the auger's white
    # tip, and where that puts the gear
    "loop-trip01.jpg": ("df471f9", f"{WF}/session-20261211/cycles/images/session2_pushes.jpg",
                        (130, 32, 460, 350), 330),
    "loop-trip08.jpg": ("df471f9", f"{WF}/session-20261211/cycles/images/session2_pushes.jpg",
                        (1250, 32, 1580, 350), 330),
    "loop-trip15.jpg": ("df471f9", f"{WF}/session-20261211/cycles/images/session2_pushes.jpg",
                        (1250, 382, 1580, 700), 330),
}


# ghost pictures: output name -> (commit, path, the solid moment and the ghosts' in s, boxes burned
# into the clip to fill from their surroundings, crop box, output width)
GHOSTS = {
    # Josh taking a print off the A1 mini with the PiPER, steered from the SO-101 leader arm (posted
    # 14 Nov 2026, PR #73), from the project page's clip of it (youtu.be/iP7FLfve1CI) for the top-left
    # panel (Sterling, 11 Dec): carrying it (14.7 s) solid; gripping it on the plate (10.5 s) and
    # dropping it into the box (16.5 s, the print falling) as ghosts. The clip's caption sits on bare
    # canvas and the crop clips the top of its leader-arm inset, so both are filled in
    "ghost-print-removal.jpg": ("b8fde2d", "docs/static/videos/print_removal.mp4", 14.7, (10.5, 16.5),
                                ((14, 14, 548, 58), (880, 382, 1280, 720)), (190, 0, 1150, 420), 960),
}
# motion trails: output name -> (commit, path, times in the video in s, crop box, output width)
TRAILS = {
    # Josh's tape pick, test 2 run 4, 16 Oct 2026 (#19, #20), from the project page's clip (3x speed): the
    # arm lifts the roll it found by camera and carries it round its base (run time 43-66 s; it sets it down at 70 s).
    # The green boxes are where the camera saw the roll
    "chain-tape.jpg": ("b8fde2d", "docs/static/videos/tape_pick.mp4",
                       (14.0, 15.5, 16.5, 17.5, 18.5, 19.5, 20.5, 21.5), (164, 150, 916, 600), 916),
}


def video_frames(path, fps=None, at=None):
    """Frames of a video as RGB arrays: every 1/fps s, or one at time `at`."""
    import imageio_ffmpeg
    import numpy as np

    out = ["-vf", f"fps={fps}"] if fps else ["-frames:v", "1"]
    gen = imageio_ffmpeg.read_frames(str(path), input_params=["-ss", f"{at}"] if at is not None else [],
                                     output_params=out)
    w, h = next(gen)["size"]
    return [np.frombuffer(f, np.uint8).reshape(h, w, 3) for f in gen]


def motion_trail(frames, bg, thr=38, faint=0.45, feather=5):
    """Paste each frame's moving parts (where it differs from the background) over the background,
    oldest first and faintest, the last one solid."""
    import cv2
    import numpy as np

    out = bg.astype(np.float32)
    for k, fr in enumerate(frames):
        f = fr.astype(np.float32)
        m = (np.abs(f - bg.astype(np.float32)).max(axis=2) > thr).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        cnt, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
        keep = np.isin(lab, [j for j in range(1, cnt) if stats[j, cv2.CC_STAT_AREA] > 600]).astype(np.float32)
        a = cv2.GaussianBlur(keep, (0, 0), feather)
        a *= 1.0 if k == len(frames) - 1 else faint + (0.8 - faint) * k / max(1, len(frames) - 2)
        out = out * (1 - a[..., None]) + f * a[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def ghost_picture(solid, ghosts, burned=(), opacity=0.75):
    """Lay each ghost frame over the solid one where the ghost has the arm and the solid one has the
    cell behind it: where the two differ and the ghost's is the darker. Then fill `burned` boxes
    (text or insets burned into the clip) from their surroundings."""
    import cv2
    import numpy as np

    def lum(im):
        return im @ np.array([0.299, 0.587, 0.114], np.float32)    # RGB

    base = solid.astype(np.float32)
    b = cv2.GaussianBlur(base, (0, 0), 2)
    out = base.copy()
    for fr in ghosts:
        f = fr.astype(np.float32)
        g = cv2.GaussianBlur(f, (0, 0), 2)
        m = ((np.linalg.norm(g - b, axis=2) > 38) & (lum(b) - lum(g) > 18)).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        cnt, lab, stats, _ = cv2.connectedComponentsWithStats(m, 8)
        keep = np.isin(lab, [j for j in range(1, cnt) if stats[j, cv2.CC_STAT_AREA] > 1500]).astype(np.uint8)
        a = cv2.GaussianBlur(cv2.dilate(keep, np.ones((5, 5), np.uint8)).astype(np.float32), (0, 0), 3) * opacity
        out = out * (1 - a[..., None]) + f * a[..., None]
    out = np.clip(out, 0, 255).astype(np.uint8)
    hole = np.zeros(out.shape[:2], np.uint8)
    for x0, y0, x1, y1 in burned:
        hole[y0:y1, x0:x1] = 255
    return cv2.inpaint(out, hole, 9, cv2.INPAINT_TELEA) if burned else out


def from_videos(root):
    import tempfile

    import numpy as np

    with tempfile.TemporaryDirectory() as tmp:
        def video(commit, path):
            v = Path(tmp) / f"{commit}-{Path(path).name}"
            if not v.exists():
                v.write_bytes(subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, check=True,
                                             capture_output=True).stdout)
            return v

        for name, (commit, path, solid, ghosts, burned, box, width) in GHOSTS.items():
            v = video(commit, path)
            frames = [video_frames(v, at=t)[0] for t in (solid, *ghosts)]
            im = Image.fromarray(ghost_picture(frames[0], frames[1:], burned)).crop(box)
            save(im, name, width, f"{commit}:{path}, solid at {solid} s, ghosts at {', '.join(map(str, ghosts))} s, {box}")
        for name, (commit, path, times, box, width) in TRAILS.items():
            v = video(commit, path)
            bg = np.median(np.stack(video_frames(v, fps=3)), axis=0).astype(np.uint8)
            frames = [video_frames(v, at=t)[0] for t in times]
            im = Image.fromarray(motion_trail(frames, bg)).crop(box)
            save(im, name, width, f"{commit}:{path}, {len(times)} frames from {times[0]} to {times[-1]} s, {box}")


def save(im, name, width, what):
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    im.save(OUT / name, quality=90, optimize=True)
    print(f"{name}: {im.width} x {im.height} from {what}")


def main():
    OUT.mkdir(exist_ok=True)
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE, check=True,
                          capture_output=True, text=True).stdout.strip()
    for name, (commit, path, box, width) in CROPS.items():
        data = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=root, check=True, capture_output=True).stdout
        im = Image.open(io.BytesIO(data)).convert("RGB").crop(box)
        save(im, name, width, f"{commit}:{path} {box}")
    from_videos(root)


if __name__ == "__main__":
    main()
