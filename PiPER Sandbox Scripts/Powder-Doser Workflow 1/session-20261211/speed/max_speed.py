#!/usr/bin/env python3
"""How fast the arm could and should go: the numbers behind max_speed.md.

    python max_speed.py > max_speed.txt

Reads the speed test's records (run/: cycles.csv, traces.tar.xz) and session 3's at 1x
(../cycles/session3/). For each speed factor it gives:
- the round trip, start to start, and how much of each leg the arm is moving;
- the fastest joint (measured) and gripper tip (TCP, from the targets), and the most lag;
- how much of the moving time the spike check watches. arm.jumps() needs SPIKE_WINDOW_S
  (0.5 s) plus 3 readings of a move before it can see a jump, so a move's first 0.56 s, and the
  whole of any shorter move, go unwatched. It replays the check with that window, and with the
  window scaled to the speed (0.5 s / factor), on the moves without contact (all but the push
  and the pull), and gives the biggest jumps each would have seen (it warns at 1 A).
"""
import csv
import math
import os
import statistics
import sys
import tarfile
import tempfile
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, WF)
import kinematics as K  # noqa: E402
import settings as S  # noqa: E402

PERIOD_S = 0.02
CONTACT = {"push into the clips", "pull out of the clips"}


def utc_s(text):
    h, m, s = text[11:-1].split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def moves(path):
    """[(step, rows)] of one leg's trace; rows are [t, q x6, target x6, amps x6]."""
    out = []
    for r in list(csv.reader(open(path)))[1:]:
        row = [float(x) for x in r[1:]]
        if not out or out[-1][0] != r[0] or row[0] < out[-1][1][-1][0]:
            out.append((r[0], []))
        out[-1][1].append(row)
    return out


def spike_replay(steps, window_s):
    """(share of the no-contact moving time watched, biggest jumps [(A, joint, step)])."""
    maxlen = max(round(window_s / PERIOD_S), 1) + S.SPIKE_SAMPLES
    watched = total = 0.0
    best = {}
    for step, rows in steps:
        if step in CONTACT:
            continue
        dur = rows[-1][0] - rows[0][0]
        total += dur
        watched += max(0.0, dur - maxlen * PERIOD_S)
        recent = deque(maxlen=maxlen)
        for r in rows:
            recent.append(r[13:19])
            if len(recent) < maxlen:
                continue
            before, now = list(recent)[:-S.SPIKE_SAMPLES], list(recent)[-S.SPIKE_SAMPLES:]
            for j in range(6):
                v = abs(statistics.median(x[j] for x in now) - statistics.median(x[j] for x in before))
                if v > best.get((step, j), 0.0):
                    best[(step, j)] = v
    top = sorted(((v, j + 1, s) for (s, j), v in best.items()), reverse=True)[:2]
    return watched / total, top


def fastest(steps):
    """Fastest joint (measured, deg/s), fastest TCP (targets, mm/s), most lag (deg)."""
    joint = tcp = lag = 0.0
    for _, rows in steps:
        tips = [K.tcp(r[7:13]) for r in rows]
        for i in range(5, len(rows)):
            dt = rows[i][0] - rows[i - 5][0]
            if dt <= 0:
                continue
            joint = max(joint, max(abs(rows[i][1 + j] - rows[i - 5][1 + j]) / dt for j in range(6)))
            tcp = max(tcp, math.dist(tips[i], tips[i - 5]) / dt)
        lag = max(lag, max(abs(r[1 + j] - r[7 + j]) for r in rows for j in range(6)))
    return joint, tcp, lag


def main():
    tmp = tempfile.mkdtemp()
    sessions = [("1", os.path.join(HERE, "..", "cycles", "session3")), ("speed", os.path.join(HERE, "run"))]
    groups = {}  # factor -> {"legs", "steps", "moving", "still", "trips"}
    for name, folder in sessions:
        with tarfile.open(os.path.join(folder, "traces.tar.xz")) as tar:
            tar.extractall(os.path.join(tmp, name), filter="data")
        legs = list(csv.DictReader(open(os.path.join(folder, "cycles.csv"))))
        gaps = [utc_s(b["start_utc"]) - utc_s(a["end_utc"]) for a, b in zip(legs, legs[1:])]
        for i, r in enumerate(legs):
            k = float(r.get("speed") or 1.0)
            g = groups.setdefault(k, {"steps": [], "moving": [], "still": [], "trips": []})
            steps = moves(os.path.join(tmp, name, "traces", f"leg{int(r['leg']):04d}.csv"))
            g["steps"] += steps
            first = name == "speed" and r["leg"] == "1"  # it starts with the move from READY
            if not first:
                mv = sum(rows[-1][0] - rows[0][0] for _, rows in steps)
                g["moving"].append(mv)
                g["still"].append(float(r["seconds"]) - mv)
            # a round trip: this leg in's start to the next leg in's (the last one: to the end of
            # its leg out, plus the usual gap between legs)
            if r["direction"] == "in" and i + 1 < len(legs) and not first:
                nxt = [x for x in legs[i + 1:] if x["direction"] == "in"]
                end = (utc_s(nxt[0]["start_utc"]) if nxt else
                       utc_s(legs[i + 1]["end_utc"]) + statistics.median(gaps))
                g["trips"].append(end - utc_s(r["start_utc"]))
    print("factor | round trip s | leg: moving / not moving s | fastest joint deg/s | TCP mm/s | "
          "most lag deg | spike check, 0.5 s window: watched, biggest jumps | window 0.5 s / factor: "
          "watched, biggest jumps")
    for k in sorted(groups):
        g = groups[k]
        trips = g["trips"]
        trip = statistics.median(trips)
        joint, tcp, lag = fastest(g["steps"])
        w1, top1 = spike_replay(g["steps"], S.SPIKE_WINDOW_S)
        w2, top2 = spike_replay(g["steps"], S.SPIKE_WINDOW_S / k)
        fmt = lambda top: ", ".join(f"J{j} {v:.2f} A ({s})" for v, j, s in top)  # noqa: E731
        print(f"{k:g}x | {trip:.1f} (n={len(trips)}) | {statistics.median(g['moving']):.1f} / "
              f"{statistics.median(g['still']):.1f} | {joint:.0f} | {tcp:.0f} | {lag:.2f} | "
              f"{100 * w1:.0f}%: {fmt(top1)} | {100 * w2:.0f}%: {fmt(top2)}")


if __name__ == "__main__":
    main()
