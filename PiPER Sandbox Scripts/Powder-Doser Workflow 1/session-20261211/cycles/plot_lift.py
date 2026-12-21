#!/usr/bin/env python3
"""lift.png: the wrist's currents (J4, J5) while the arm lifted the auger out of the box, for
every pick in session 2. Legs 13, 17 and 31 started the lift with the wrist loaded; leg 31's
load let go suddenly and the spike check stopped it.

    python plot_lift.py        # reads session2/traces/leg*.csv
"""
import csv
import glob
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
INK, INK2, GRID, QUIET = "#191919", "#666666", "#e6e6e6", "#b3b3b3"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"  # categorical slots 1-3, validated
LOADED = {13: ("leg 13", BLUE, "o"), 17: ("leg 17", AQUA, "^"), 31: ("leg 31, stopped", ORANGE, "s")}


def lifts():
    out = {}
    for path in sorted(glob.glob(os.path.join(HERE, "session2", "traces", "leg*.csv"))):
        with open(path, newline="") as f:
            rows = [r for r in csv.DictReader(f) if r["step"] == "lift out of the box"]
        if rows:
            out[int(os.path.basename(path)[3:7])] = (
                [float(r["t_s"]) for r in rows], [float(r["j4_a"]) for r in rows],
                [float(r["j5_a"]) for r in rows])
    return out


def main():
    data = lifts()
    fig, axes = plt.subplots(1, 2, figsize=(10.0, 4.2), dpi=150, sharex=True)
    for ax, k, joint in ((axes[0], 1, "J4"), (axes[1], 2, "J5")):
        first = True
        for leg, series in data.items():
            if leg in LOADED:
                continue
            ax.plot(series[0], series[k], color=QUIET, lw=1, zorder=1,
                    label=f"the other {len(data) - len(LOADED)} lifts" if first else None)
            first = False
        for leg, (name, colour, marker) in LOADED.items():
            t, y = data[leg][0], data[leg][k]
            ax.plot(t, y, color=colour, lw=2, zorder=3, label=name)
            ax.plot(t[0], y[0], marker=marker, color=colour, ms=7, zorder=4,
                    markeredgecolor="white", markeredgewidth=1)
            if leg == 31:
                ax.plot(t[-1], y[-1], marker="X", color=colour, ms=10, zorder=5,
                        markeredgecolor="white", markeredgewidth=1)
                ax.annotate("stopped", (t[-1], y[-1]), xytext=(8, 10 if k == 2 else -12),
                            textcoords="offset points", color=INK, fontsize=8)
        ax.axhline(0, color=INK2, lw=0.8, zorder=0)
        ax.set_title(f"{joint}'s current", color=INK, fontsize=10, loc="left")
        ax.set_xlabel("seconds into the lift out of the box (5.5 s)", color=INK)
        ax.grid(axis="y", color=GRID, lw=0.8)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(INK2)
        ax.tick_params(colors=INK2)
    axes[0].set_ylabel("A", color=INK)
    axes[1].legend(loc="lower right", fontsize=8, frameon=False, labelcolor=INK)
    fig.suptitle("Session 2: the wrist's currents as the arm lifted the auger out of the box",
                 color=INK, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    out = os.path.join(HERE, "lift.png")
    fig.savefig(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
