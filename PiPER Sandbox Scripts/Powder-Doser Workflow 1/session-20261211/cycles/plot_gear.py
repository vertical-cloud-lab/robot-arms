#!/usr/bin/env python3
"""gear.png: where the auger's gear sat along the clips after each push, mm from midway, in the
first cycle test (2026-12-10, no camera) and in this one (the camera picking the auger up in the
box so the push lands the gear midway).

    python plot_gear.py        # reads ../../session-20261210/cycles/drift.csv, session*/gear.csv

The first test's places come from its black/white edge in the clips (drift/measure_drift.py) plus
settings.EDGE_TO_GEAR_MM; this test's from the auger's white tip (measure_gear.py), which the
gripper above the clips doesn't hide. On the first test's frames the two agree to 1 mm.
"""
import csv
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import MaxNLocator  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..")))
import settings as S  # noqa: E402

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"  # categorical slots 1-3, validated
ROOM = 35.0  # the gear (10 mm thick) has ~35 mm to each clip when midway (21:51 UTC still)


def first_test():
    """[(push, mm from midway)] from the first cycle test, start = push 0."""
    path = os.path.join(HERE, "..", "..", "session-20261210", "cycles", "drift.csv")
    out = [(0, -31.8 + S.EDGE_TO_GEAR_MM - S.GEAR_TARGET_MM)]  # its start frame (drift README)
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            if r["auger_in"] == "clips" and r["edge_mm"]:
                out.append((len(out), float(r["edge_mm"]) + S.EDGE_TO_GEAR_MM - S.GEAR_TARGET_MM))
    return out


def this_test(folder):
    """[(push, mm from midway)]; push 0 is the start still's reading if the session started with
    the auger in the clips (the arm parked then, so nothing hid the edge)."""
    path = os.path.join(HERE, folder, "gear.csv")
    if not os.path.exists(path):
        return []
    out = []
    log = os.path.join(HERE, folder, "run_log.txt")
    if os.path.exists(log):
        m = re.search(r"the auger as it was put in: gear ([-+0-9.]+) mm from midway", open(log).read())
        if m:
            out.append((0, float(m.group(1))))
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["direction"] == "in" and r["gear_off_mm"]]
    return out + [(i + 1, float(r["gear_off_mm"])) for i, r in enumerate(rows)]


def main():
    series = [("First cycle test, 10 Dec (no camera)", "First cycle test: push 4 came down on the clip",
               first_test(), BLUE, "o"),
              ("Session 1, camera learning from the false clips reading", "Session 1 (stopped)",
               this_test("session1"), AQUA, "^"),
              ("Session 2, camera with A fixed", "Session 2", this_test("session2"), ORANGE, "s")]
    fig, ax = plt.subplots(figsize=(9.0, 5.0), dpi=150)
    for side in (-1, 1):
        ax.axhspan(side * ROOM, side * 60, color="#f2f2f2", zorder=0, lw=0)
    ax.axhline(0, color=INK2, lw=1, zorder=1)
    ax.annotate("midway between the clips (over tag 40)", (1, 0), xycoords=("axes fraction", "data"),
                xytext=(-2, -4), textcoords="offset points", ha="right", va="top", color=INK2,
                fontsize=8)
    ax.annotate("gear on the camera's clip", (1, -ROOM), xycoords=("axes fraction", "data"),
                xytext=(-2, -4), textcoords="offset points", ha="right", va="top", color=INK2,
                fontsize=8)
    ax.text(0.2, ROOM + 2, "gear on the far clip", color=INK2, fontsize=8)
    last_x = 0
    for name, label, pts, colour, marker in series:
        if not pts:
            continue
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=colour, lw=2, marker=marker, ms=6, label=name, zorder=3,
                markeredgecolor="white", markeredgewidth=1)
        ax.annotate(label, (xs[-1], ys[-1]), xytext=(7, 0), textcoords="offset points",
                    color=INK, fontsize=8, va="center")
        last_x = max(last_x, xs[-1])
    ax.set_xlim(-0.5, last_x + 6)
    ax.set_ylim(-55, 50)
    ax.set_xlabel("push into the clips (0 = as the auger was put in)", color=INK)
    ax.set_ylabel("gear, mm from midway\n(+ toward the far clip)", color=INK)
    ax.grid(axis="y", color=GRID, lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2)
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.17), ncol=1, fontsize=8, frameon=False,
              labelcolor=INK)
    ax.set_title("Where the auger's gear sat in the clips after each push", color=INK,
                 fontsize=11, loc="left")
    fig.tight_layout()
    out = os.path.join(HERE, "gear.png")
    fig.savefig(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
