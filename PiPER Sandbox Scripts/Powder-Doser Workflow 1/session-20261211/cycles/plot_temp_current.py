#!/usr/bin/env python3
"""Session 3 (the long run, 11 Dec): the motors' temperature through the run, and each joint's
current through the box -> clips leg, averaged over the first 25 cycles and over the last 25.

    python plot_temp_current.py      # reads session3/cycles.csv and session3/traces.tar.xz

Writes:
    motor_temp.png            the hottest motor and the hottest driver, read after every leg
    current_first_last.png    J1-J6: the mean current through the box -> clips leg, cycles 1-25
                              against cycles 122-146
    current_first_last.csv    the same comparison move by move: each joint's mean current in
                              each move for both groups, the change, and the spread across legs

The arm reports a temperature for each motor and each driver, but cycle_test.py kept only the
hottest of each (cycles.csv's motor_max_c and driver_max_c), read just after every leg.

Cycle n is leg 2n - 1 (box -> clips) and leg 2n (clips -> box). The current is what each joint's
driver reports, signed: the sign is the direction it pushes (for J2 and J3, negative holds the
arm up). The traces cover the moves only, so the gripper closing and opening show as gaps. Each
move is stretched to its median duration before averaging, so the legs line up move by move.
Leg 1's first move started from READY (11.4 s instead of 0.5 s), so that one move is left out
of the first group.
"""
import csv
import io
import os
import tarfile
from datetime import datetime, timedelta

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
S3 = os.path.join(HERE, "session3")

INK, INK2, GRID, GAP = "#191919", "#666666", "#e6e6e6", "#f2f2f2"
BLUE, ORANGE = "#257de0", "#f47230"  # categorical slots 1-2, validated on white
DRIVER = "#8c8c8c"
GROUPS = {"first": range(1, 26), "last": range(122, 147)}  # cycles
COLOURS = {"first": BLUE, "last": ORANGE}
MST = timedelta(hours=-7)

# The box -> clips leg's moves, grouped for the labels along the top. The gripper closes after
# "down to the auger in the box" and opens after "push into the clips": not traced, so gaps.
PHASES = [
    ("down to the auger", ["over the auger in the box", "down", "down to the auger in the box"]),
    ("lift out of the box", ["lift out of the box", "lift"]),
    ("carry to the clips", ["carry to the clips", "lower over the clips"]),
    ("push into the clips", ["push into the clips"]),
    ("rise", ["rise from the clips"]),
]
GAPS = {"down to the auger in the box": "grip", "push into the clips": "let go"}
GAP_S = 1.0
HZ = 48
JOINTS = ["J1 base", "J2 shoulder", "J3 elbow", "J4 forearm roll", "J5 wrist up/down",
          "J6 gripper twist"]
FROM_READY = (1, "over the auger in the box")  # leg 1's first move: left out


def utc(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def read_legs():
    with open(os.path.join(S3, "cycles.csv"), newline="") as f:
        return {int(r["leg"]): r for r in csv.DictReader(f)}


def read_traces(wanted):
    """{leg: {move: (t in s, current[n, 6] in A)}} for the legs in wanted."""
    out = {}
    with tarfile.open(os.path.join(S3, "traces.tar.xz")) as tar:
        for m in tar.getmembers():
            name = os.path.basename(m.name)
            if not (m.isfile() and name.startswith("leg") and name.endswith(".csv")):
                continue
            leg = int(name[3:-4])
            if leg not in wanted:
                continue
            by = {}
            for r in csv.DictReader(io.TextIOWrapper(tar.extractfile(m), encoding="utf-8")):
                by.setdefault(r["step"], []).append(r)
            out[leg] = {move: (np.array([float(r["t_s"]) for r in rs]),
                               np.array([[float(r[f"j{j}_a"]) for j in range(1, 7)] for r in rs]))
                        for move, rs in by.items()}
    return out


def runs(traces, legs, move):
    return [traces[leg][move] for leg in legs if (leg, move) != FROM_READY]


def mean_traces(traces, legs_of):
    """Each move on one time grid (its median duration), averaged over each group's legs:
    {move: (grid, {group: mean current[n, 6]})}."""
    out = {}
    for _, moves in PHASES:
        for move in moves:
            dur = float(np.median([t[-1] for legs in legs_of.values()
                                   for t, _ in runs(traces, legs, move)]))
            grid = np.linspace(0, dur, max(3, round(dur * HZ)))
            out[move] = (grid, {g: np.mean([np.stack([np.interp(grid, t * dur / t[-1], c[:, j])
                                                       for j in range(6)], 1)
                                             for t, c in runs(traces, legs, move)], 0)
                                for g, legs in legs_of.items()})
    return out


def move_table(traces, legs_of):
    """Each joint's mean current in each move: both groups, the change, the spread across legs."""
    rows = []
    for _, moves in PHASES:
        for move in moves:
            per = {g: np.array([c.mean(0) for _, c in runs(traces, legs, move)])
                   for g, legs in legs_of.items()}
            for j in range(6):
                a, b = per["first"][:, j], per["last"][:, j]
                rows.append({"move": move, "joint": f"J{j + 1}",
                             "cycles_1_25_a": f"{a.mean():+.3f}", "sd_1_25_a": f"{a.std(ddof=1):.3f}",
                             "cycles_122_146_a": f"{b.mean():+.3f}", "sd_122_146_a": f"{b.std(ddof=1):.3f}",
                             "change_a": f"{b.mean() - a.mean():+.3f}"})
    return rows


def leg_size(traces, legs):
    """Each joint's mean |current| over the whole leg (all its moves), averaged over the legs."""
    return np.mean([np.abs(np.vstack([c for move, (_, c) in traces[leg].items()
                                      if (leg, move) != FROM_READY])).mean(0) for leg in legs], 0)


def style(ax):
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)


def window(legs, cycles):
    """When a group of cycles ran: (first leg's start, last leg's end), as datetimes."""
    return utc(legs[2 * cycles[0] - 1]["start_utc"]), utc(legs[2 * cycles[-1]]["end_utc"])


def plot_temps(legs, path):
    t0 = utc(legs[1]["start_utc"])
    rows = [legs[k] for k in sorted(legs)]
    hours = np.array([(utc(r["end_utc"]) - t0).total_seconds() / 3600 for r in rows])
    motor = np.array([float(r["motor_max_c"]) for r in rows])
    driver = np.array([float(r["driver_max_c"]) for r in rows])

    out_leg = np.array([r["direction"] == "out" for r in rows])  # read after a clips -> box leg

    fig, ax = plt.subplots(figsize=(9.0, 4.6), dpi=150)
    for g, cycles in GROUPS.items():
        a, b = ((x - t0).total_seconds() / 3600 for x in window(legs, cycles))
        ax.axvspan(a, b, color=COLOURS[g], alpha=0.12, lw=0, zorder=0)
        ax.text((a + b) / 2, 44.6, f"cycles {cycles[0]}–{cycles[-1]}", ha="center", va="top",
                color=INK, fontsize=8)
    ax.step(hours, driver, where="post", color=DRIVER, lw=1.4, zorder=2, label="hottest driver")
    ax.plot(hours[out_leg], motor[out_leg], lw=0, marker="o", ms=3.0, color=INK, zorder=3,
            label="hottest motor, after a clips → box leg (with the pull)")
    ax.plot(hours[~out_leg], motor[~out_leg], lw=0, marker="o", ms=3.2, mfc="white", mew=0.9,
            color=INK, zorder=3, label="hottest motor, after a box → clips leg (with the push)")
    late = hours > hours[-1] - 0.5
    ax.annotate(f"driver {driver[-1]:.0f} °C", (hours[-1], driver[-1]), xytext=(8, 3),
                textcoords="offset points", color=INK, fontsize=8, va="bottom")
    for sel, dy, va in ((out_leg, 0, "center"), (~out_leg, -2, "top")):
        vals = motor[late & sel]
        ax.annotate(f"motor {vals.min():.0f}–{vals.max():.0f} °C", (hours[-1], vals.max() if va == "center" else vals.min()),
                    xytext=(8, dy), textcoords="offset points", color=INK, fontsize=8, va=va)
    ax.annotate(f"{motor[0]:.0f} °C", (hours[0], motor[0]), xytext=(6, -6),
                textcoords="offset points", color=INK, fontsize=8, va="top")
    ax.legend(loc="lower right", frameon=False, fontsize=8, labelcolor=INK, borderaxespad=0.3)

    ticks = np.arange(0, hours[-1] + 0.01, 0.5)
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{int(h)}:{int(round(h % 1 * 60)):02d}" for h in ticks])
    ax.set_xlim(-0.05, hours[-1] + 0.62)
    ax.set_ylim(20, 45)
    ax.set_ylabel("°C", color=INK, fontsize=9)
    start_mst = t0 + MST
    ax.set_xlabel(f"time since the first leg started (h:min), at {t0:%H:%M} UTC "
                  f"({start_mst:%-I:%M} pm MST, {start_mst:%-d} Dec)", color=INK, fontsize=9)
    style(ax)
    fig.suptitle(f"Session 3: the hottest motor and driver, read after each of the {len(rows)} legs",
                 color=INK, fontsize=11, x=0.01, ha="left")
    ax.set_title("The arm reports each motor's temperature, but the log kept only the hottest, in "
                 "whole °C. One dot per leg.", color=INK2, fontsize=8, loc="left")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_currents(means, legs, sizes, table, path):
    # where each move goes along the x axis: the moves end to end, with a gap where the gripper
    # closes or opens
    x, xs, spans, gaps = 0.0, {}, [], []
    for name, moves in PHASES:
        start = x
        for move in moves:
            grid, _ = means[move]
            xs[move] = x + grid
            x += grid[-1]
            end = x
            if move in GAPS:
                gaps.append((x, x + GAP_S, GAPS[move]))
                x += GAP_S
        spans.append((name, start, end))

    fig, axes = plt.subplots(6, 1, figsize=(9.5, 12.0), dpi=150, sharex=True)
    for j, ax in enumerate(axes):
        lo, hi = np.inf, -np.inf
        for move in xs:
            for g, width in (("first", 2.6), ("last", 1.3)):
                y = means[move][1][g][:, j]
                ax.plot(xs[move], y, color=COLOURS[g], lw=width, solid_capstyle="round",
                        zorder=3 if g == "last" else 2)
                lo, hi = min(lo, y.min()), max(hi, y.max())
        mid, half = (lo + hi) / 2, max((hi - lo) / 2 * 1.15, 0.5)  # at least 1 A tall
        ax.set_ylim(mid - half, mid + half)
        if mid - half < 0 < mid + half:
            ax.axhline(0, color=INK2, lw=0.8, zorder=1)
        for a, b, _ in gaps:
            ax.axvspan(a, b, color=GAP, lw=0, zorder=0)
        for _, a, _ in spans[1:]:
            ax.axvline(a, color=GRID, lw=0.8, zorder=0)
        style(ax)
        ax.set_ylabel("A", color=INK, fontsize=9)
        ax.set_title(JOINTS[j], color=INK, fontsize=9.5, loc="left", pad=3)
        first, last = sizes["first"][j], sizes["last"][j]
        ax.set_title(f"mean |current| over the leg: {first:.2f} A → {last:.2f} A", color=INK2,
                     fontsize=8, loc="right", pad=3)

    # the one clear change: J5 during the push
    push = {r["joint"]: r for r in table if r["move"] == "push into the clips"}["J5"]
    y = means["push into the clips"][1]["last"][:, 4]
    k = int(np.argmin(y))
    minus = str.maketrans("-", "−")
    axes[4].annotate(f"J5 in the push: mean {float(push['cycles_1_25_a']):+.2f} A (cycles 1–25)\n"
                     f"→ {float(push['cycles_122_146_a']):+.2f} A (cycles 122–146)".translate(minus),
                     (xs["push into the clips"][k], y[k]), xytext=(xs["carry to the clips"][0], -0.85),
                     textcoords="data", ha="left", va="center", color=INK, fontsize=8,
                     arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8, "shrinkB": 3})

    top = axes[0]
    for name, a, b in spans:
        top.text((a + b) / 2, 1.24, name, transform=top.get_xaxis_transform(), ha="center",
                 va="bottom", color=INK, fontsize=8.5)
    for a, b, name in gaps:
        top.text((a + b) / 2, 1.24, name, transform=top.get_xaxis_transform(), ha="center",
                 va="bottom", color=INK2, fontsize=7.5)
    axes[-1].set_xlabel("time moving through the leg (s); grey gaps: the gripper closing and "
                        "opening, not traced", color=INK, fontsize=9)
    axes[-1].set_xlim(-0.3, x + 0.3)

    labels = []
    for g, cycles in GROUPS.items():
        a, b = window(legs, cycles)
        temps = [int(legs[n]["motor_max_c"]) for n in range(2 * cycles[0] - 1, 2 * cycles[-1] + 1)]
        labels.append(f"cycles {cycles[0]}–{cycles[-1]} ({a:%H:%M}–{b:%H:%M} UTC, hottest motor "
                      f"{min(temps)}–{max(temps)} °C)")
    handles = [Line2D([], [], color=COLOURS[g], lw=w) for g, w in (("first", 2.6), ("last", 1.6))]
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(0.01, 0.975), ncol=1,
               frameon=False, fontsize=8.5, labelcolor=INK, handlelength=2.2)
    fig.suptitle("Session 3: each joint's current through the box → clips leg, "
                 "mean of 25 legs each", color=INK, fontsize=11, x=0.01, ha="left", y=0.995)
    fig.text(0.01, 0.927, "Signed: the sign is the direction the motor pushes (J2 and J3 negative "
             "= holding the arm up). Each panel has its own scale, at least 1 A tall.",
             color=INK2, fontsize=8, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.955))
    fig.savefig(path)
    plt.close(fig)


def main():
    legs = read_legs()
    legs_of = {g: [2 * c - 1 for c in cycles] for g, cycles in GROUPS.items()}  # box -> clips legs
    for g, ls in legs_of.items():
        assert all(legs[n]["direction"] == "in" for n in ls), f"{g}: not all box -> clips legs"
    traces = read_traces({n for ls in legs_of.values() for n in ls})

    plot_temps(legs, os.path.join(HERE, "motor_temp.png"))
    means = mean_traces(traces, legs_of)
    table = move_table(traces, legs_of)
    sizes = {g: leg_size(traces, ls) for g, ls in legs_of.items()}
    with open(os.path.join(HERE, "current_first_last.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    plot_currents(means, legs, sizes, table, os.path.join(HERE, "current_first_last.png"))

    for g in GROUPS:
        print(f"{g:5s} mean |current| over the leg, J1-J6:",
              " ".join(f"{v:.3f}" for v in sizes[g]), f" all six {sizes[g].sum():.3f} A")
    big = sorted(table, key=lambda r: -abs(float(r["change_a"])))[:5]
    for r in big:
        print(f"  biggest change: {r['joint']} {r['move']}: {r['cycles_1_25_a']} -> "
              f"{r['cycles_122_146_a']} A ({r['change_a']}; spread {r['sd_1_25_a']}, {r['sd_122_146_a']})")
    print("wrote motor_temp.png, current_first_last.png and current_first_last.csv")


if __name__ == "__main__":
    main()
