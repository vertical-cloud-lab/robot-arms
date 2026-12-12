#!/usr/bin/env python3
"""compare.png and compare.txt: every speed the cycle test has run at, side by side.

    python compare.py

- slow:   session 3, the 3-hour run at 1x (../../session-20261211/cycles/session3/, 146 cycles);
- medium: the speed test at 1.5x, 2x and 3x (../../session-20261211/speed/run/, 2 cycles each);
- fast:   this test at 5.15x, 10.3x, 15.45x and 20.6x, 25-100% of the joints' hardware speed
          (run/, 2 cycles each).
Each reads cycles.csv, traces.tar.xz (every reading of every move, ~48 a second), moves.csv (each
move's highest current) and gear.csv (where the gear sat after each push, measure_gear.py on the
video). For each speed:
- the round trip, start to start, and where its time goes: the arm moving (the traces), the
  gripper and the camera's look (the rest of each leg), and the gap between legs (the 1 s pause);
- the fastest the gripper (TCP) went and the most any joint trailed its target, both from the
  arm's own joint readings;
- the biggest jump in any joint's current on a move without contact, replayed with the spike
  check's window as that run had it: 0.5 s up to 3x, settings.SPIKE_WINDOW_S / factor but not
  under SPIKE_WINDOW_MIN_S in this test;
- J2's highest current in the push into the clips and the pull out of them;
- where the gear sat after each push (mm from midway between the clips).
Leg 1's first move, up from READY, is left out of all of them: no other leg makes it (at 5.15x,
J6 trailed its target by 4.66 deg on it, the most of any move).
"""
import csv
import math
import os
import statistics
import sys
import tarfile
import tempfile
from collections import deque

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, WF)
import kinematics as K  # noqa: E402
import settings as S  # noqa: E402

PERIOD_S = 0.02
CONTACT = {"push into the clips", "pull out of the clips"}
TESTS = [  # name, folder, colour (the validated default palette's first three slots), spike window
    ("slow: the 3-hour run, 1x", os.path.join(WF, "session-20261211", "cycles", "session3"), "#257de0",
     lambda k: 0.5),
    ("medium: the speed test, 1.5-3x", os.path.join(WF, "session-20261211", "speed", "run"), "#f47230",
     lambda k: 0.5),                       # before the window shrank with the speed (c3c4792)
    ("fast: this test, 5.15-20.6x", os.path.join(HERE, "run"), "#00b894",
     lambda k: max(S.SPIKE_WINDOW_S / k, S.SPIKE_WINDOW_MIN_S)),
]
PERCENT = {5.15: "25%", 10.3: "50%", 15.45: "75%", 20.6: "100%"}
GREY, INK, INK2, GRID = "#c9c9c9", "#191919", "#5c5c5c", "#e6e6e6"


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


def biggest_jump(steps, window_s):
    """The spike check (arm.jumps) replayed on every move without contact: the biggest jump in
    any joint's current, (A, joint, step)."""
    maxlen = round(window_s / PERIOD_S) + S.SPIKE_SAMPLES
    best = (0.0, 0, "")
    for step, rows in steps:
        if step in CONTACT:
            continue
        recent = deque(maxlen=maxlen)
        for r in rows:
            recent.append(r[13:19])
            if len(recent) < maxlen:
                continue
            before, now = list(recent)[:-S.SPIKE_SAMPLES], list(recent)[-S.SPIKE_SAMPLES:]
            for j in range(6):
                v = abs(statistics.median(x[j] for x in now) - statistics.median(x[j] for x in before))
                if v > best[0]:
                    best = (v, j + 1, step)
    return best


def fastest(steps):
    """Fastest TCP (mm/s) and joint (deg/s), from the arm's readings over 5 readings (~0.1 s), and
    the most any joint trailed its target (deg)."""
    tcp = joint = lag = 0.0
    for _, rows in steps:
        tips = [K.tcp(r[1:7]) for r in rows]
        for i in range(5, len(rows)):
            dt = rows[i][0] - rows[i - 5][0]
            if dt > 0:
                tcp = max(tcp, math.dist(tips[i], tips[i - 5]) / dt)
                joint = max(joint, max(abs(rows[i][1 + j] - rows[i - 5][1 + j]) / dt for j in range(6)))
        lag = max(lag, max(abs(r[1 + j] - r[7 + j]) for r in rows for j in range(6)))
    return tcp, joint, lag


def load():
    """{factor: {...}} over all three tests."""
    tmp = tempfile.mkdtemp()
    out = {}
    for t, (name, folder, colour, window) in enumerate(TESTS):
        with tarfile.open(os.path.join(folder, "traces.tar.xz")) as tar:
            tar.extractall(os.path.join(tmp, str(t)), filter="data")
        legs = list(csv.DictReader(open(os.path.join(folder, "cycles.csv"))))
        peaks = {}
        for r in csv.DictReader(open(os.path.join(folder, "moves.csv"))):
            if r["step"] in CONTACT:
                peaks.setdefault((int(r["leg"]), r["step"]), float(r["j2_a"]))
        gear = {int(r["leg"]): float(r["gear_off_mm"]) for r in csv.DictReader(
            open(os.path.join(folder, "gear.csv"))) if r["gear_off_mm"]}
        for i, r in enumerate(legs):
            if r.get("stopped"):
                continue
            k = float(r.get("speed") or 1.0)
            g = out.setdefault(k, {"test": name, "colour": colour, "window": window(k), "steps": [], "moving": [],
                                   "still": [], "gap": [], "trips": [], "push": [], "pull": [],
                                   "gear": [], "legs": 0})
            g["legs"] += 1
            leg = int(r["leg"])
            steps = moves(os.path.join(tmp, str(t), "traces", f"leg{leg:04d}.csv"))
            from_ready = steps and steps[0][0] in ("above the auger", "over the auger in the box") \
                and leg == 1
            g["steps"] += steps[1:] if from_ready else steps
            if not from_ready:  # (leg 1 starts with the move from READY)
                mv = sum(rows[-1][0] - rows[0][0] for _, rows in steps)
                g["moving"].append(mv)
                g["still"].append(float(r["seconds"]) - mv)
            if i + 1 < len(legs):
                g["gap"].append(utc_s(legs[i + 1]["start_utc"]) - utc_s(r["end_utc"]))
            # a round trip: from this leg's start to the start of the next leg going the same way
            same = [x for x in legs[i + 1:] if x["direction"] == r["direction"]]
            if same and float(same[0].get("speed") or 1.0) == k and not from_ready:
                g["trips"].append(utc_s(same[0]["start_utc"]) - utc_s(r["start_utc"]))
            for step, key in (("push into the clips", "push"), ("pull out of the clips", "pull")):
                if (leg, step) in peaks:
                    g[key].append(peaks[leg, step])
            if r["direction"] == "in" and leg in gear:
                g["gear"].append(gear[leg])
    for k, g in out.items():
        g["tcp"], g["joint"], g["lag"] = fastest(g["steps"])
        g["jump"] = biggest_jump(g["steps"], g["window"])
        # where a round trip's time goes (medians, two legs)
        g["t_moving"] = 2 * statistics.median(g["moving"])
        g["t_still"] = 2 * statistics.median(g["still"])
        g["t_gap"] = 2 * statistics.median(g["gap"]) if g["gap"] else 0.0
    return out


def name_k(k):
    return f"{k:g}×\n{PERCENT[k]}" if k in PERCENT else f"{k:g}×"


def figure(data, path):
    ks = sorted(data)
    xs = list(range(len(ks)))
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2})
    fig, axes = plt.subplots(2, 3, figsize=(15, 8.6))
    fig.subplots_adjust(left=0.06, right=0.985, top=0.83, bottom=0.145, wspace=0.28, hspace=0.62)

    def frame(ax, title, unit):
        ax.set_title(title, loc="left", fontsize=11.5, color=INK, fontweight="bold", pad=18)
        ax.text(0, 1.02, unit, transform=ax.transAxes, fontsize=9, color=INK2, va="bottom")
        ax.set_xticks(xs)
        ax.set_xticklabels([name_k(k) for k in ks], fontsize=8.5, linespacing=1.1)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.set_xlim(-0.6, len(ks) - 0.4)

    # 1. the round trip and where its time goes
    ax = axes[0][0]
    frame(ax, "Round trip, start to start", "seconds (median); colour = arm moving, grey = the rest")
    for x, k in zip(xs, ks):
        g = data[k]
        trip = statistics.median(g["trips"]) if g["trips"] else g["t_moving"] + g["t_still"] + g["t_gap"]
        ax.bar(x, g["t_moving"], 0.62, color=g["colour"], edgecolor="white", lw=1)
        ax.bar(x, trip - g["t_moving"], 0.62, bottom=g["t_moving"], color=GREY, edgecolor="white", lw=1)
        ax.text(x, trip + 1.2, f"{trip:.0f}", ha="center", fontsize=9, color=INK)
    ax.set_ylim(0, max(statistics.median(data[k]["trips"]) for k in ks if data[k]["trips"]) * 1.15)

    # 2. the gear after each push
    ax = axes[0][1]
    frame(ax, "Where the gear landed after each push", "mm from midway between the clips (each clip is ~35 mm away)")
    for x, k in zip(xs, ks):
        g = data[k]
        n = len(g["gear"])
        jitter = [((i % 9) - 4) * 0.045 if n > 9 else 0.0 for i in range(n)]
        ax.scatter([x + j for j in jitter], g["gear"], s=26 if n > 9 else 46, color=g["colour"],
                   edgecolor="white", lw=0.8, alpha=0.75 if n > 9 else 1.0, zorder=3)
    ax.axhline(0, color=INK2, lw=0.9)

    # 3. the fastest gripper speed
    ax = axes[0][2]
    frame(ax, "Fastest the gripper went", "mm/s, from the arm's joint readings")
    for x, k in zip(xs, ks):
        g = data[k]
        ax.bar(x, g["tcp"], 0.62, color=g["colour"], edgecolor="white", lw=1)
        ax.text(x, g["tcp"] + 8, f"{g['tcp']:.0f}", ha="center", fontsize=9, color=INK)
    ax.set_ylim(0, max(data[k]["tcp"] for k in ks) * 1.18)

    # 4. lag
    ax = axes[1][0]
    frame(ax, "Most any joint trailed its target", "degrees (warns at 5, stops at 15)")
    for x, k in zip(xs, ks):
        g = data[k]
        ax.bar(x, g["lag"], 0.62, color=g["colour"], edgecolor="white", lw=1)
        ax.text(x, g["lag"] + 0.05, f"{g['lag']:.2f}", ha="center", fontsize=9, color=INK)
    ax.set_ylim(0, max(data[k]["lag"] for k in ks) * 1.2)

    # 5. the spike check's biggest jump
    ax = axes[1][1]
    frame(ax, "Biggest current jump, moves without contact", "A, the spike check's reading (warns at 1, stops at 3)")
    for x, k in zip(xs, ks):
        g = data[k]
        v, j, _ = g["jump"]
        ax.bar(x, v, 0.62, color=g["colour"], edgecolor="white", lw=1)
        ax.text(x, v + 0.03, f"{v:.2f}\nJ{j}", ha="center", fontsize=8.5, color=INK, linespacing=1.0)
    ax.set_ylim(0, max(data[k]["jump"][0] for k in ks) * 1.3)

    # 6. the shoulder in the push and the pull
    ax = axes[1][2]
    frame(ax, "Shoulder (J2) current, push and pull", "A, the highest in each push (○) and pull (●)")
    for x, k in zip(xs, ks):
        g = data[k]
        ax.scatter([x - 0.12] * len(g["push"]), g["push"], s=30, facecolor="white",
                   edgecolor=g["colour"], lw=1.6, alpha=0.8, zorder=3)
        ax.scatter([x + 0.12] * len(g["pull"]), g["pull"], s=30, color=g["colour"],
                   edgecolor="white", lw=0.6, alpha=0.8, zorder=3)
    ax.set_ylim(0, max(max(data[k]["push"] + data[k]["pull"]) for k in ks) * 1.15)

    for ax in axes[1]:
        ax.set_xlabel("× the 3-hour run's speeds (% of top speed)", fontsize=9.5, color=INK2)
    fig.suptitle("PiPER cycle test at every speed it has run: slow, medium and fast", x=0.06,
                 ha="left", fontsize=15, fontweight="bold", color=INK, y=0.975)
    handles = [plt.Rectangle((0, 0), 1, 1, color=t[2]) for t in TESTS] + \
        [plt.Rectangle((0, 0), 1, 1, color=GREY)]
    fig.legend(handles, [t[0] for t in TESTS] + ["round trip: gripper, camera's look and pauses"],
               loc="upper left", bbox_to_anchor=(0.055, 0.945), ncol=4, frameon=False, fontsize=9.5)
    for i, line in enumerate((
            "Slow: 146 cycles. Medium and fast: 2 cycles at each speed. 100% = 20.6×, the joints' "
            "hardware top speed. Leg 1's move up from READY is left out (no other leg makes it).",
            "Up to 3×: acceleration capped at 360°/s² (read over 20 ms), 1 s pauses, spike window 0.5 s. "
            "Fast: the arm's own 286°/s² (over 60 ms), pauses 0.75, 0.5, 0.25 s and none, window 0.15 s.",
            "From 10× up, the gripper and the camera's look (~12 s a round trip), the 0.47 s shortest "
            "move and the acceleration cap set the pace.")):
        fig.text(0.06, 0.052 - 0.021 * i, line, fontsize=9, color=INK2)
    fig.savefig(path, dpi=150)


def main():
    data = load()
    rows = ["speed | test | round trips | round trip s (median) | moving / still / gap per round trip s | "
            "fastest TCP mm/s | fastest joint deg/s | most lag deg | biggest jump A (no contact) | "
            "J2 push A | J2 pull A | gear mm from midway"]
    for k in sorted(data):
        g = data[k]
        trip = statistics.median(g["trips"]) if g["trips"] else float("nan")
        v, j, step = g["jump"]
        rng = lambda xs: f"{min(xs):.2f}-{max(xs):.2f}" if xs else "-"  # noqa: E731
        gear = f"{min(g['gear']):+.1f} to {max(g['gear']):+.1f}" if g["gear"] else "-"
        rows.append(f"{k:g}x | {g['test'].split(':')[0]} | {len(g['trips'])} | {trip:.1f} | "
                    f"{g['t_moving']:.1f} / {g['t_still']:.1f} / {g['t_gap']:.1f} | {g['tcp']:.0f} | "
                    f"{g['joint']:.0f} | {g['lag']:.2f} | {v:.2f} (J{j}, {step}) | {rng(g['push'])} | "
                    f"{rng(g['pull'])} | {gear}")
    text = "\n".join(rows)
    print(text)
    open(os.path.join(HERE, "compare.txt"), "w").write(text + "\n")
    figure(data, os.path.join(HERE, "compare.png"))


if __name__ == "__main__":
    main()
