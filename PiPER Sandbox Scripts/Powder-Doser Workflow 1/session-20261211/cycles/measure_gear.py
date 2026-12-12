#!/usr/bin/env python3
"""Where the auger's gear sat in the clips after every push of a cycle_test.py session, and where
the auger lay in the box after every drop, measured from the session's video.

    python measure_gear.py <session folder with cycles.csv> <video.ts> [--start 01:02:54.617]
        [--crops DIR]

It takes the frame FRAME_DELAY_S after each leg ended (the arm has let go and risen):
- after a push (a leg in), the auger's WHITE TIP in the clips: the steepest fall in brightness
  along the tube's top, from its white end onto the table. The gear is TIP_TO_GEAR_MM from the
  tip (CAD: 250 mm long, gear 78-88 mm from the black end). The gripper hovering above the clips
  hides the black/white edge cycle_test.py looks for there, but not the tip. In the first cycle
  test's video it agrees with the edge to 1 mm (gear 30.5 and 25.2 mm against 30.5 and 24.2);
- after a drop (a leg out), the black/white edge in the box, as cycle_test.py reads it.
Places are in mm: the gear along the clips (holder x, + toward the far clip; midway is
settings.GEAR_TARGET_MM), the edge along the box (box x, + toward tag 49). The holder and the box
are found once, from the first frame after a drop that shows them, and must not move.

Writes gear.csv into the session folder and prints the table. With --crops, also saves the
part of each frame around the clamp and the box, with what was read marked across the auger:
the tip in magenta and the gear's middle in orange (in the clips), the edge in red (in the box).
"""
import argparse
import csv
import datetime as dt
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.environ.get("PD_W1") or os.path.abspath(os.path.join(HERE, "..", ".."))  # the workflow folder
sys.path.insert(0, WF)
import settings as S  # noqa: E402
import vision as V  # noqa: E402

VIDEO_WIDTH = 1920
FRAME_DELAY_S = 0.6
TIP_TO_GEAR_MM = S.AUGER_LENGTH_MM - 83.0  # the gear's middle is 83 mm from the black end


def mark(image, camera, obj, x, z, colour, half=12.0):
    """A line across the auger at x along obj (holder or box), z above its frame."""
    ends = camera.project([obj.to_arm((x, y, z)) for y in (-half, half)])
    cv2.line(image, *[tuple(int(round(c)) for c in p) for p in ends], colour, 2, cv2.LINE_AA)


def frame_at(cap, seconds):
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000.0)
    ok, image = cap.read()
    return image if ok else None


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("session")
    ap.add_argument("video")
    ap.add_argument("--start", help="UTC of the video's first frame, HH:MM:SS.s (default: from "
                                    "the file name)")
    ap.add_argument("--crops", help="save each frame's clamp and box here")
    args = ap.parse_args()
    with open(os.path.join(args.session, "cycles.csv"), newline="") as f:
        legs = list(csv.DictReader(f))
    day = legs[0]["start_utc"][:10]
    start = args.start or "{}:{}:{}".format(*[os.path.basename(args.video)[9 + 2 * i:11 + 2 * i]
                                              for i in range(3)])
    t0 = dt.datetime.fromisoformat(f"{day}T{start}+00:00")
    camera = V.Camera.load(os.path.join(WF, S.CALIBRATION_FILE)).scaled(VIDEO_WIDTH / S.CAMERA_SIZE[0])
    cap = cv2.VideoCapture(args.video)

    def at(leg):
        end = dt.datetime.fromisoformat(leg["end_utc"].replace("Z", "+00:00"))
        return frame_at(cap, (end - t0).total_seconds() + FRAME_DELAY_S)

    # The holder and the box from the first frame after a drop that shows all their tags, or
    # failing that, the most (the auger in the box can hide tag 37; their heights are known).
    holder = box = None
    n_holder = n_box = 0
    for leg in legs:
        if leg["direction"] != "out":
            continue
        image = at(leg)
        det = V.detect(image) if image is not None else {}
        seen_box = sum(t in det for t in S.BOX_TAGS)
        seen_holder = sum(t in det for t in S.HOLDER_TAGS)
        if seen_box > n_box:
            box, n_box = V.locate(det, S.BOX_TAGS, S.BOX_TAG_SIZE_MM, camera, S.BOX_FLOOR_MM), seen_box
        if seen_holder > n_holder:
            holder, n_holder = V.locate(det, S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM, camera,
                                        S.HOLDER_AXIS_HEIGHT_MM), seen_holder
        if n_holder == len(S.HOLDER_TAGS) and n_box == len(S.BOX_TAGS):
            break
    print(f"holder: {holder} ({n_holder} tags)\nbox:    {box} ({n_box} tags)")
    if args.crops:
        os.makedirs(args.crops, exist_ok=True)
    rows, top = [], S.AUGER_TUBE_DIAMETER_MM - 1.0
    for leg in legs:
        if leg.get("stopped"):  # it stopped during this leg, so there was no push or drop
            print(f"leg {leg['leg']:>3} ({leg['direction']:>3}): stopped ({leg['stopped'][:60]})")
            continue
        image = at(leg)
        if image is None:
            continue
        row = {"leg": leg["leg"], "direction": leg["direction"], "gear_mm": "", "gear_off_mm": "",
               "box_edge_mm": "", "sharpness": ""}
        if leg["direction"] == "in":  # in the clips: the white tip, falling onto the table
            x, sharp = V.edge_along(image, camera, holder, top - S.AUGER_TUBE_DIAMETER_MM / 2,
                                    -175.0, -95.0, falling=True)
            gear = x + TIP_TO_GEAR_MM
            row.update(gear_mm=f"{gear:.1f}", gear_off_mm=f"{gear - S.GEAR_TARGET_MM:+.1f}",
                       sharpness=f"{sharp:.1f}")
            text = f"gear {gear - S.GEAR_TARGET_MM:+5.1f} mm from midway"
            if args.crops:
                mark(image, camera, holder, x, top - S.AUGER_TUBE_DIAMETER_MM / 2, (255, 0, 255))
                mark(image, camera, holder, gear, top, (0, 165, 255), 16.0)
        elif box is None:
            text = "the box wasn't found"
        else:  # in the box: the black/white edge
            x, sharp = V.edge_along(image, camera, box, S.BOX_LEDGE_MM + top, -20.0, 80.0)
            row.update(box_edge_mm=f"{x:.1f}" if sharp > 3 else "", sharpness=f"{sharp:.1f}")
            text = f"edge in the box {x:+5.1f} mm" if sharp > 3 else "no clear edge in the box"
            if args.crops and sharp > 3:
                mark(image, camera, box, x, S.BOX_LEDGE_MM + top, (0, 0, 255))
        rows.append(row)
        print(f"leg {leg['leg']:>3} ({leg['direction']:>3}): {text}")
        if args.crops:
            cv2.imwrite(os.path.join(args.crops, f"leg{int(leg['leg']):03d}.jpg"),
                        image[500:1000, 550:1350], [cv2.IMWRITE_JPEG_QUALITY, 85])
    path = os.path.join(args.session, "gear.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
