#!/usr/bin/env python3
"""The speed test's video for YouTube: mpzy's recording of the 12 legs, in real time, cropped to
the arm's cell, with a side panel that says which speed, leg and direction is running.

    python make_video.py <the recording .ts> <out.mp4> [--start 06:58:52.844]

The recording (results/cycles/20261211-065756Z/video/20261211T065852Z.ts on mpzy, 330 s, 1080p at
15 fps) stays on mpzy; copy it off rate-capped (scp -l 12000). --start is the UTC of its first
frame: run_log.txt's "VIDEO recording ... since about". Legs and speeds come from run/cycles.csv,
the gear from run/gear.csv. Needs ffmpeg with drawtext and the DejaVu fonts.
"""
import argparse
import csv
import datetime as dt
import os
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
CROP = (520, 100, 920, 900)            # x, y, w, h of the 1920x1080 frame: the arm's cell (as the Shorts)
CELL_W, CELL_H = 1104, 1080            # the crop, scaled to the frame's height
PANEL_X = CELL_W + 48                  # the panel's text starts here
COLOURS = {"1.50": "0x4C9AFF", "2.00": "0xFFB000", "3.00": "0xFF5A5F"}
NAMES = {"1.50": "1.5×", "2.00": "2×", "3.00": "3×"}
ROUND_TRIP_S = {"1.50": 58, "2.00": 48, "3.00": 36}   # start to start (README's table)
WARNING = ("2026-12-11T07:02:06.706Z", ["Warning, leg 7: J5's current jumped 1.0 A",
                                        "on the lift out of the box (warns at 1 A,",
                                        "stops at 3 A). The test carried on."])


def utc(text):
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video")
    ap.add_argument("out")
    ap.add_argument("--start", default="06:58:52.844", help="UTC of the recording's first frame")
    args = ap.parse_args()
    t0 = utc(f"2026-12-11T{args.start}Z")
    legs = list(csv.DictReader(open(os.path.join(HERE, "run", "cycles.csv"))))
    gear = [float(r["gear_off_mm"]) for r in csv.DictReader(open(os.path.join(HERE, "run", "gear.csv")))
            if r["gear_off_mm"]]
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", args.video], capture_output=True, text=True).stdout)
    at = lambda iso: (utc(iso) - t0).total_seconds()  # noqa: E731
    tmp = tempfile.mkdtemp()
    filters = []

    def text(words, x, y, size, colour="white", font=FONT, start=0.0, end=None, box=None):
        path = os.path.join(tmp, f"t{len(filters)}.txt")
        with open(path, "w") as f:
            f.write(words)
        end = dur + 1 if end is None else end
        extra = f":box=1:boxcolor={box}:boxborderw=14" if box else ""
        filters.append(f"drawtext=fontfile={font}:textfile={path}:x={x}:y={y}:fontsize={size}:"
                       f"fontcolor={colour}{extra}:enable='between(t,{start:.3f},{end:.3f})'")

    first, last_end = at(legs[0]["start_utc"]), at(legs[-1]["end_utc"])
    # always there
    text("PiPER speed test", PANEL_X, 60, 60, font=BOLD)
    text("The auger, box → clips → box, in real time", PANEL_X, 138, 30, "0xBBBBBB")
    text("11 Dec 2026, BYU Vertical Cloud Lab", PANEL_X, 178, 30, "0xBBBBBB")
    # a UTC clock: drawtext expands %{pts:gmtime:...} in a text file as well
    text("%{pts:gmtime:" + f"{t0.timestamp():.3f}" + r":%H\:%M\:%S} UTC", PANEL_X, 980, 44,
         "0xDDDDDD", MONO)
    # before leg 1, and after leg 12: start and park run at 1x
    text("Rising from the rest", PANEL_X, 300, 56, font=BOLD, end=first)
    text("(the start and the park always run at 1×)", PANEL_X, 380, 30, "0xBBBBBB", end=first)
    text("12 of 12 legs done", PANEL_X, 300, 56, font=BOLD, start=last_end)
    text("Back to READY and parked, at 1×", PANEL_X, 380, 30, "0xBBBBBB", start=last_end)
    text(f"Gear after every push: {min(gear):+.1f} to {max(gear):+.1f} mm", PANEL_X, 470, 34, start=last_end)
    text("from midway between the clips", PANEL_X, 515, 34, start=last_end)
    text("(the 3-hour run at 1×: −0.2 to +4.0 mm)", PANEL_X, 560, 30, "0xBBBBBB", start=last_end)
    text("Round trip: 1× 77 s · 1.5× 58 s", PANEL_X, 650, 34, start=last_end)
    text("2× 48 s · 3× 36 s", PANEL_X, 695, 34, start=last_end)
    # each speed, while its legs run
    for k in ("1.50", "2.00", "3.00"):
        mine = [r for r in legs if r["speed"] == k]
        s = at(mine[0]["start_utc"])
        nxt = [r for r in legs if float(r["speed"]) > float(k)]
        e = at(nxt[0]["start_utc"]) if nxt else last_end
        text(NAMES[k], PANEL_X, 250, 190, COLOURS[k], BOLD, s, e)
        text("the speed of the 3-hour run", PANEL_X, 470, 30, "0xBBBBBB", start=s, end=e)
        text(f"Round trip at this speed: {ROUND_TRIP_S[k]} s", PANEL_X, 720, 36, start=s, end=e)
        text("At 1× (the 3-hour run): 77 s", PANEL_X, 768, 30, "0xBBBBBB", start=s, end=e)
    # each leg: number and direction, from its start to the next leg's start
    for i, r in enumerate(legs):
        s = at(r["start_utc"])
        e = at(legs[i + 1]["start_utc"]) if i + 1 < len(legs) else last_end
        way = "box → clips" if r["direction"] == "in" else "clips → box"
        text(f"Leg {r['leg']} of {len(legs)}", PANEL_X, 560, 54, font=BOLD, start=s, end=e)
        text(way, PANEL_X, 630, 44, start=s, end=e)
    # the one warning, for 6 s, over the cell
    w = at(WARNING[0])
    for j, line in enumerate(WARNING[1]):
        text(line, 40, 40 + 52 * j, 36, "0xFFD27F", BOLD, w, w + 6, box="black@0.65")
    text("mpzy's front camera, cropped to the arm's cell", PANEL_X, 1036, 24, "0x888888")
    graph = (f"[0:v]setpts=PTS-STARTPTS,crop={CROP[2]}:{CROP[3]}:{CROP[0]}:{CROP[1]},"
             f"scale={CELL_W}:{CELL_H}:flags=lanczos,pad=1920:1080:0:0:color=0x121212,"
             + ",".join(filters) + "[v]")
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", args.video,
           "-filter_complex", graph, "-map", "[v]", "-an", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-pix_fmt", "yuv420p", "-r", "15", "-movflags", "+faststart", args.out]
    subprocess.run(cmd, check=True)
    print(f"wrote {args.out}: {dur:.0f} s; legs from {first:.1f} s to {last_end:.1f} s")


if __name__ == "__main__":
    main()
