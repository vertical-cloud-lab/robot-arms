#!/usr/bin/env python3
"""Where the auger lay after every leg of a cycle_test.py session, measured from its video.

    python measure_drift.py <session folder with cycles.csv> <video.ts> [--start 23:55:49.3]

For each leg it takes the video frame half a second after the leg ended (the arm has let go and
risen, and waits 1 s), finds the black/white edge on the auger's tube, and gives its place along
the box (after a leg out, mm from the box's middle toward tag 49) or along the clips (after a leg
in, mm from the auger's middle in settings.py, toward its gear end). The edge is where the black
tube meets the white part: the steepest rise in brightness along the tube's top. One camera
pixel is about 0.9 mm there, so a place is good to about 1 mm, and the change from leg to leg
is what counts. The box and the clamp are found once, from the first frame that shows both of
the box's tags, and must not move during the session.

Writes drift.csv next to the video's session record, and prints the table.
"""
import argparse
import csv
import datetime as dt
import os
import sys

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, WF)
import settings as S  # noqa: E402
import vision as V  # noqa: E402

VIDEO_WIDTH = 1920  # cycle_test.Video records 1920 x 1080 from the full sensor


def frame_at(cap, seconds):
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000.0)
    ok, image = cap.read()
    return image if ok else None


def edge_along(image, camera, obj, z, lo, hi, falling=False):
    """Where the black/white edge is along obj's x axis, between lo and hi (mm), sampling the
    image along five lines 1 mm apart on the tube's top (height z in obj's frame)."""
    gray = cv2.GaussianBlur(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), (3, 3), 0).astype(np.float32)
    xs = np.arange(lo, hi, 0.25)
    rows = []
    for y in (-2.0, -1.0, 0.0, 1.0, 2.0):
        uv = camera.project([obj.to_arm((x, y, z)) for x in xs])
        rows.append(cv2.remap(gray, np.array([[u for u, _ in uv]], np.float32),
                              np.array([[v for _, v in uv]], np.float32), cv2.INTER_LINEAR)[0])
    brightness = np.convolve(np.median(rows, axis=0), np.ones(9) / 9, mode="same")
    slope = np.gradient(brightness) * (-1 if falling else 1)
    i = int(np.argmax(slope[8:-8])) + 8
    return float(xs[i]), float(slope[i])  # (place, how sharp: under ~3 = no clear edge)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("session", help="folder with cycle_test.py's cycles.csv")
    ap.add_argument("video", help="the session's video (.ts)")
    ap.add_argument("--start", help="UTC time of the video's first frame, HH:MM:SS.s "
                                    "(default: from the video's file name)")
    args = ap.parse_args()
    with open(os.path.join(args.session, "cycles.csv"), newline="") as f:
        legs = list(csv.DictReader(f))
    day = legs[0]["start_utc"][:10]
    start = args.start or "{}:{}:{}".format(*[os.path.basename(args.video)[9 + 2 * i:11 + 2 * i]
                                              for i in range(3)])
    t0 = dt.datetime.fromisoformat(f"{day}T{start}+00:00")
    if t0 > dt.datetime.fromisoformat(legs[0]["start_utc"].replace("Z", "+00:00")):
        t0 -= dt.timedelta(days=1)

    camera = V.Camera.load(os.path.join(WF, S.CALIBRATION_FILE)).scaled(VIDEO_WIDTH / S.CAMERA_SIZE[0])
    cap = cv2.VideoCapture(args.video)
    holder = box = None
    for leg in legs:  # the box and the clamp, once
        end = dt.datetime.fromisoformat(leg["end_utc"].replace("Z", "+00:00"))
        image = frame_at(cap, (end - t0).total_seconds() + 0.5)
        det = V.detect(image) if image is not None else {}
        if box is None and all(t in det for t in S.BOX_TAGS):
            box = V.locate(det, S.BOX_TAGS, S.BOX_TAG_SIZE_MM, camera, S.BOX_FLOOR_MM)
        if holder is None and all(t in det for t in S.HOLDER_TAGS):
            holder = V.locate(det, S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM, camera,
                              S.HOLDER_AXIS_HEIGHT_MM)
    print(f"box: {box}\nholder: {holder}")

    rows = []
    top = S.AUGER_TUBE_DIAMETER_MM - 1.0
    for leg in legs:
        end = dt.datetime.fromisoformat(leg["end_utc"].replace("Z", "+00:00"))
        image = frame_at(cap, (end - t0).total_seconds() + 0.5)
        if leg["direction"] == "out":  # in the box: black end toward tag 37, so black -> white
            where, (x, sharp) = "box", edge_along(image, camera, box, S.BOX_LEDGE_MM + top, -20, 80)
        else:  # in the clips: holder x runs toward the gear (black) end
            where, (x, sharp) = "clips", edge_along(image, camera, holder, top - S.AUGER_TUBE_DIAMETER_MM / 2,
                                                    -70, 20, falling=True)
        rows.append({"leg": leg["leg"], "after": leg["direction"], "auger_in": where,
                     "edge_mm": f"{x:.1f}" if sharp > 3 else "", "sharpness": f"{sharp:.1f}"})
        print(f"leg {leg['leg']:>2} ({leg['direction']:>3}): auger in the {where:<5} "
              + (f"edge at {x:+6.1f} mm" if sharp > 3 else "no clear edge (not lying in place?)"))
    path = os.path.join(args.session, "drift.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
