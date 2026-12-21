#!/usr/bin/env python3
"""Motor current through one round trip of the long cycle test (session 3, 2026-12-11), for the
poster's bottom-right panel (PR #102) and this folder's README.

    python current_chart.py --fonts <PR #102's posters/2026-12-robot-arm/fonts>

Reads ../session-20261211/cycles/session3/cycles.csv and traces.tar.xz (every reading of every
move, about 48 a second) and writes:

    phase_currents.csv        each step's average current per joint and in all six added up,
                              with the lowest and highest round trip
    round_trip_current.svg    the chart, sized for the poster's layout (text as outlines, so it
                              looks the same wherever it's shown)
    round_trip_current.png    the same chart, for this README

The current is what each joint's driver reports (signed: the sign is the direction). "All six
added up" is the sum of their sizes, |J1| + ... + |J6|: how hard the six motors are working
together. It isn't what the power supply delivers.

A round trip is one box -> clips leg and the clips -> box leg after it (legs 1-2, 3-4, ...).
The chart draws every round trip on top of the others, each move stretched to its median
duration. The pauses between moves, while the gripper closes or opens and the arm waits, aren't
traced; they show as small gaps. Round trip 1's first move started from READY (11.4 s instead
of 0.5 s), so that one move is left out.
"""
from __future__ import annotations

import argparse
import csv
import io
import tarfile
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
SESSION = HERE.parent / "session-20261211" / "cycles" / "session3"

# The steps of a round trip, in order, grouped as the poster names them. Each move is
# (leg direction, the move's name in the traces). Where the gripper closes or opens, or the arm
# waits, the chart leaves a gap.
PHASES = [
    ("pick", [("in", "over the auger in the box"), ("in", "down"), ("in", "down to the auger in the box")]),
    ("carry", [("in", "lift out of the box"), ("in", "lift"), ("in", "carry to the clips"), ("in", "lower over the clips")]),
    ("push in", [("in", "push into the clips"), ("in", "rise from the clips")]),
    ("pull out", [("out", "down to the auger"), ("out", "pull out of the clips"), ("out", "lift")]),
    ("carry, drop", [("out", "carry to the box"), ("out", "lower"), ("out", "lower into the box"), ("out", "rise from the box")]),
]
# gaps after these moves: the gripper closes or opens, or the arm waits between legs
GAP_AFTER = {("in", "down to the auger in the box"), ("in", "push into the clips"), ("in", "rise from the clips"),
             ("out", "down to the auger"), ("out", "lower into the box")}
GAP_S = 1.2
HZ = 48

BLUE = "#257ddf"        # the poster's --ok, used for the auger's moves
DARK = "#0d3f7a"        # the same hue, darker: the average of each step
INK = "#111111"
GRID = "#e3e3e3"


def load():
    """{(direction, move): [(round trip, t, I[n, 6])]} and the legs' directions."""
    legs = {int(r["leg"]): r for r in csv.DictReader(open(SESSION / "cycles.csv"))}
    moves = {}
    with tarfile.open(SESSION / "traces.tar.xz") as tar:
        for m in tar.getmembers():
            if not m.isfile() or not m.name.endswith(".csv"):
                continue
            leg = int(Path(m.name).stem.replace("leg", ""))
            d = legs[leg]["direction"]
            rows = list(csv.DictReader(io.TextIOWrapper(tar.extractfile(m), encoding="utf-8")))
            by = {}
            for r in rows:
                by.setdefault(r["step"], []).append(r)
            for step, rs in by.items():
                t = np.array([float(r["t_s"]) for r in rs])
                current = np.array([[float(r[f"j{j}_a"]) for j in range(1, 7)] for r in rs])
                moves.setdefault((d, step), []).append(((leg + 1) // 2, t, current))
    return legs, moves


def resample(moves):
    """Each move on a common grid: {(d, step): (grid, R[trips, n, 6])}, at the move's median duration."""
    out = {}
    for key, runs in moves.items():
        runs = [r for r in runs if not (r[0] == 1 and key == ("in", "over the auger in the box"))]
        dur = float(np.median([t[-1] for _, t, _ in runs]))
        grid = np.linspace(0, dur, max(3, round(dur * HZ)))
        R = np.array([np.stack([np.interp(grid, t * dur / t[-1], c[:, j]) for j in range(6)], 1) for _, t, c in runs])
        out[key] = (grid, R)
    return out


def phase_table(moves):
    """Each phase's time-weighted average current per round trip, then the mean, lowest and highest."""
    rows = []
    for name, steps in PHASES:
        per_trip = {}
        for key in steps:
            for trip, t, c in moves[key]:
                if trip == 1 and key == ("in", "over the auger in the box"):
                    continue
                dt = np.gradient(t) if len(t) > 1 else np.ones(1)
                acc = per_trip.setdefault(trip, [np.zeros(6), np.zeros(6), 0.0])
                acc[0] += (c * dt[:, None]).sum(0)
                acc[1] += (np.abs(c) * dt[:, None]).sum(0)
                acc[2] += dt.sum()
        signed = np.array([a[0] / a[2] for a in per_trip.values()])
        size = np.array([a[1] / a[2] for a in per_trip.values()])
        total = size.sum(1)
        seconds = np.array([a[2] for a in per_trip.values()])
        row = {"step": name, "moves": "; ".join(s for _, s in steps), "round_trips": len(per_trip),
               "seconds": f"{np.median(seconds):.1f}",
               "total_a": f"{total.mean():.2f}", "total_min_a": f"{total.min():.2f}", "total_max_a": f"{total.max():.2f}"}
        for j in range(6):
            row[f"j{j + 1}_a"] = f"{signed[:, j].mean():+.2f}"
        rows.append(row)
    return rows


def poster_font(fonts: Path, tmp: Path):
    """PosterSans (Lato, renamed) from the poster's woff2 files, as TrueType for matplotlib."""
    from fontTools.ttLib import TTFont
    from matplotlib import font_manager

    for style in ("Regular", "Bold"):
        f = TTFont(fonts / f"PosterSans-{style}.woff2")
        f.flavor = None
        path = tmp / f"PosterSans-{style}.ttf"
        f.save(path)
        font_manager.fontManager.addfont(str(path))
    return "PosterSans"


def chart(grids, table, family, svg: Path, png: Path, width_in: float, height_in: float):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"font.family": family, "font.size": 38, "svg.fonttype": "path",
                         "axes.edgecolor": INK, "xtick.color": INK, "ytick.color": INK})
    fig = plt.figure(figsize=(width_in, height_in))
    # the plot's frame, in figure fractions: room on the left for the A ticks, below for the step names
    left, right, bottom, top = 1.05 / width_in, 1 - 0.1 / width_in, 1.45 / height_in, 1 - 0.38 / height_in
    ax = fig.add_axes([left, bottom, right - left, top - bottom])

    x0, spans, ymax = 0.0, [], 6.0
    for (name, steps), row in zip(PHASES, table):
        start = x0
        for key in steps:
            grid, R = grids[key]
            total = np.abs(R).sum(2)                  # trips x n
            xs = x0 + grid
            ax.plot(xs, total.T, color=BLUE, lw=0.9, alpha=0.06, solid_capstyle="round", rasterized=True)
            x0 += grid[-1]
            if key in GAP_AFTER:
                x0 += GAP_S
        end = x0 - (GAP_S if steps[-1] in GAP_AFTER else 0)
        avg = float(row["total_a"])
        ax.plot([start, end], [avg, avg], color=DARK, lw=4.5, solid_capstyle="round", zorder=5)
        spans.append((name, start, end, avg))

    ax.set_xlim(-0.6, x0 + 0.2)
    ax.set_ylim(0, ymax)
    ax.set_yticks([0, 2, 4, 6])
    ax.set_yticklabels(["0", "2 A", "4 A", "6 A"])
    ax.grid(axis="y", color=GRID, lw=1.5)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color("#bdbdbd")
    ax.spines["bottom"].set_linewidth(1.5)
    ax.tick_params(axis="y", length=0, pad=14)
    ax.set_xticks([])
    # under the plot, each step's name and its average (the dark line), centred on the step, with a
    # grey rule marking the step's extent
    for name, a, b, avg in spans:
        ax.annotate(name, xy=((a + b) / 2, 0), xycoords="data", xytext=(0, -16), textcoords="offset points",
                    ha="center", va="top", fontsize=38, color=INK, annotation_clip=False)
        ax.annotate(f"{avg:.1f} A", xy=((a + b) / 2, 0), xycoords="data", xytext=(0, -16 - 50), textcoords="offset points",
                    ha="center", va="top", fontsize=38, fontweight="bold", color=INK, annotation_clip=False)
        ax.plot([a, b], [-0.12, -0.12], color="#9a9a9a", lw=3, solid_capstyle="butt", clip_on=False)
    fig.savefig(svg, transparent=True, dpi=150)
    fig.savefig(png, dpi=60, facecolor="white")
    plt.close(fig)
    return spans


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--fonts", type=Path, required=True, help="PR #102's posters/2026-12-robot-arm/fonts")
    ap.add_argument("--width", type=float, default=12.57, help="the chart's width in the poster's layout, in")
    ap.add_argument("--height", type=float, default=4.6, help="the chart's height in the poster's layout, in")
    args = ap.parse_args()

    legs, moves = load()
    trips = sorted({t for runs in moves.values() for t, _, _ in runs})
    print(f"{len(legs)} legs, {len(trips)} round trips")
    table = phase_table(moves)
    with open(HERE / "phase_currents.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    for r in table:
        print(f"  {r['step']:9s} {r['seconds']:>5s} s  all six {r['total_a']} A "
              f"(round trips {r['total_min_a']}-{r['total_max_a']})  J1-J6 "
              + " ".join(r[f"j{j}_a"] for j in range(1, 7)))
    with tempfile.TemporaryDirectory() as tmp:
        family = poster_font(args.fonts, Path(tmp))
        chart(resample(moves), table, family, HERE / "round_trip_current.svg", HERE / "round_trip_current.png",
              args.width, args.height)
    print("phase_currents.csv, round_trip_current.svg and .png written")


if __name__ == "__main__":
    main()
