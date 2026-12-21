#!/usr/bin/env python3
"""Plot one run's joint currents from results/traces/<run>.csv, with the spike check's band:
where each joint's current may go before the check stops the arm (LIMITS.md).

    python plot_trace.py results/traces/spot1_run05.csv            # writes ..._run05.png
    python plot_trace.py TRACE.csv --spike-a 0.5,0.5,0.5,0.5,0.5,0.5 --out tighter.png

One panel per joint, on a shared time axis that leaves out the pauses between moves (the
gripper closing, the stills). The band is the middle of the half second before each reading,
plus or minus that joint's SPIKE_A: the same test arm.jumps() makes. The pull has no band,
because contact is expected there. Red dots mark readings outside the band, where the check
would stop the arm.
"""
import argparse
import csv
import os
import statistics

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

import settings as S  # noqa: E402

PERIOD_S = 0.02
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
CURRENT, BAND, PULL, SPIKE = "#257de0", "#257de0", "#f47230", "#ec4647"


def load(path):
    """Rows grouped into moves: [(step, [(t, amps), ...]), ...] in the order they ran."""
    moves = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            t = float(r["t_s"])
            amps = [float(r[f"j{i}_a"]) for i in range(1, 7)]
            if not moves or moves[-1][0] != r["step"] or t < moves[-1][1][-1][0]:
                moves.append((r["step"], []))
            moves[-1][1].append((t, amps))
    return moves


def band(rows, j, spike):
    """(low, high) per reading: the median of the window before it, +- spike (None at first)."""
    n_before = round(S.SPIKE_WINDOW_S / PERIOD_S)
    n = n_before + S.SPIKE_SAMPLES
    out = []
    for k in range(len(rows)):
        if k + 1 < n:
            out.append(None)
            continue
        before = [a[j] for _, a in rows[k + 1 - n:k + 1 - S.SPIKE_SAMPLES]]
        mid = statistics.median(before)
        out.append((mid - spike, mid + spike))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trace")
    ap.add_argument("--spike-a", help="J1,...,J6 (A); settings.SPIKE_A unless given")
    ap.add_argument("--contact", default="pull out of the clips",
                    help="the move(s) with no spike check, comma separated")
    ap.add_argument("--out")
    ap.add_argument("--title")
    args = ap.parse_args()
    spike = [float(v) for v in args.spike_a.split(",")] if args.spike_a else list(S.SPIKE_A)
    contact = set(args.contact.split(","))
    moves = load(args.trace)
    fig, axes = plt.subplots(6, 1, figsize=(11, 12), sharex=True, dpi=150)
    offset, outside = 0.0, [0] * 6
    for m, (step, rows) in enumerate(moves):
        ts = [offset + t for t, _ in rows]
        start, end = ts[0], ts[-1]
        for j, ax in enumerate(axes):
            if step in contact:
                ax.axvspan(start, end, color=PULL, alpha=0.12, lw=0)
            elif m % 2:
                ax.axvspan(start, end, color="#f7f7f7", lw=0)
            ax.plot(ts, [a[j] for _, a in rows], color=CURRENT, lw=1.4, zorder=3)
            if step in contact:
                continue
            b = band(rows, j, spike[j])
            idx = [k for k, x in enumerate(b) if x]
            if idx:
                ax.fill_between([ts[k] for k in idx], [b[k][0] for k in idx],
                                [b[k][1] for k in idx], color=BAND, alpha=0.14, lw=0, zorder=2)
            # as arm.jumps(): the middle of the last few readings, so one odd reading doesn't count
            bad = [k for k in idx if not b[k][0] <= statistics.median(
                a[j] for _, a in rows[k + 1 - S.SPIKE_SAMPLES:k + 1]) <= b[k][1]]
            outside[j] += len(bad)
            if bad:
                ax.plot([ts[k] for k in bad], [rows[k][1][j] for k in bad], "o", ms=4,
                        color=SPIKE, zorder=4)
        axes[0].text((start + end) / 2, 1.02, step, transform=axes[0].get_xaxis_transform(),
                     rotation=35, ha="left", va="bottom", fontsize=7, color=MUTED)
        offset = end + 0.3
    for j, ax in enumerate(axes):
        ax.set_ylabel(f"J{j + 1} (A)", color=INK, fontsize=9)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.tick_params(colors=MUTED, labelsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        note = f"spike check ±{spike[j]:g} A"
        if outside[j]:
            note += f"; {outside[j]} readings outside the band"
        ax.text(1.0, 0.95, note, transform=ax.transAxes, ha="right", va="top", fontsize=7.5,
                color=MUTED)
    axes[-1].set_xlabel("time in moves (s), pauses between moves left out", color=INK,
                        fontsize=9)
    handles = [plt.Line2D([], [], color=CURRENT, lw=1.4, label="current"),
               plt.Rectangle((0, 0), 1, 1, color=BAND, alpha=0.14,
                             label="spike check: median of the last 0.5 s ± SPIKE_A"),
               plt.Rectangle((0, 0), 1, 1, color=PULL, alpha=0.12,
                             label="pull out of / push into the clips: no spike check")]
    if any(outside):
        handles.append(plt.Line2D([], [], color=SPIKE, marker="o", lw=0, ms=4,
                                  label="outside the band: the check stops the arm"))
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False, fontsize=8,
               bbox_to_anchor=(0.5, 0.0))
    fig.suptitle(args.title or os.path.basename(args.trace), color=INK, fontsize=11, y=0.995)
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    out = args.out or os.path.splitext(args.trace)[0] + ".png"
    fig.savefig(out)
    print(f"wrote {out}; readings outside the band per joint: {outside}")


if __name__ == "__main__":
    main()
