"""Where the gear sat after each of session 3's 146 pushes, from mpzy's video (gear.csv).

The gear's distance from midway between the clips, + toward the far clip, after every push of
the long cycle test (10 Dec 2026, 7:33-10:42 PM MST). Same numbers as
../session-20261211/cycles/long.png's top panel.
Run: python gear_offsets.py [OUT.png]
"""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent
S3 = HERE.parent / "session-20261211" / "cycles" / "session3"
CLIP_ROOM_MM = 35.0          # the gear has about this much room to each clip
BAND_MM = 4.0

TEXT, TEXT2, GRID, BLUE, SURFACE = "#191919", "#666666", "#e6e6e6", "#257de0", "#ffffff"


def pushes():
    rows = [r for r in csv.DictReader(open(S3 / "gear.csv", newline="")) if r["direction"] == "in"]
    return [((int(r["leg"]) + 1) // 2, float(r["gear_off_mm"])) for r in rows if r["gear_off_mm"]]


def main(out):
    data = pushes()
    n = len(data)
    inside = sum(abs(mm) <= BAND_MM for _, mm in data)
    xs, ys = zip(*data)
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
    fig, ax = plt.subplots(figsize=(9.6, 4.6), dpi=150)
    fig.patch.set_facecolor(SURFACE)
    ax.set_facecolor(SURFACE)
    ax.axhspan(-BAND_MM, BAND_MM, color="#eef3fb", zorder=0, lw=0)
    ax.axhline(0, color="#9c9c9c", lw=1.2, zorder=1)
    ax.plot(xs, ys, color=BLUE, lw=1.0, alpha=0.35, zorder=2)
    ax.scatter(xs, ys, s=26, color=BLUE, edgecolor=SURFACE, linewidth=1.0, zorder=3)
    ax.set_xlim(0, 148)
    ax.set_ylim(-10, 10)
    ax.set_yticks(range(-10, 11, 2))
    ax.set_xticks([1, 25, 50, 75, 100, 125, 146])
    ax.grid(axis="y", color=GRID, lw=0.8, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#bdbdbd")
    ax.tick_params(colors=TEXT2, length=3)
    ax.set_xlabel("push (one per full cycle)", color=TEXT2)
    ax.set_ylabel("gear from midway (mm)", color=TEXT2)
    # the clips, off the chart
    ax.annotate(f"far clip: {CLIP_ROOM_MM:.0f} mm up  ↑", xy=(147, 9.4), ha="right", va="top", color=TEXT2, fontsize=10)
    ax.annotate(f"camera's clip: {CLIP_ROOM_MM:.0f} mm down  ↓", xy=(147, -9.4), ha="right", va="bottom", color=TEXT2, fontsize=10)
    ax.text(147, -BAND_MM + 0.3, f"±{BAND_MM:.0f} mm of midway", color=TEXT2, fontsize=10, ha="right", va="bottom")
    # the one push outside the band
    worst = min(data, key=lambda d: d[1])
    ax.annotate(f"push {worst[0]}: {worst[1]:+.1f} mm".replace("-", "\u2212") + "\n(the camera missed the edge\nin the box once, before it)",
                xy=worst, xytext=(worst[0] + 6, -6.2), color=TEXT, fontsize=9.5, va="center",
                arrowprops=dict(arrowstyle="-", color="#9c9c9c", lw=1))
    fig.text(0.012, 0.965, "Where the gear sat after each push, session 3 (10 Dec 2026, 7:33–10:42 PM MST)",
             color=TEXT, fontsize=13, weight="bold", ha="left", va="top")
    fig.text(0.012, 0.905, f"{inside} of {n} pushes within ±{BAND_MM:.0f} mm of midway; all {n} within "
             f"{max(abs(y) for y in ys):.0f} mm. Median {sorted(ys)[n // 2]:+.1f} mm. + is toward the far clip.",
             color=TEXT2, fontsize=10.5, ha="left", va="top")
    fig.subplots_adjust(left=0.075, right=0.985, top=0.83, bottom=0.12)
    fig.savefig(out, facecolor=SURFACE)
    print(f"{out}: {n} pushes, {inside} within ±{BAND_MM} mm, range {min(ys):+.1f}..{max(ys):+.1f}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(HERE / "gear_offsets.png"))
