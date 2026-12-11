#!/usr/bin/env python3
"""long.png: session 3, the long run, cycle by cycle: where the gear sat in the clips after each
push, the hottest motor and driver in each cycle, and J5's biggest current jump on each lift out of
the box (the only move that warned).

    python plot_long.py        # reads session3/gear.csv, cycles.csv and moves.csv

Cycle n is leg 2n - 1 (box -> clips, with the push) and leg 2n (clips -> box).
"""
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
S3 = os.path.join(HERE, "session3")

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"  # categorical slots 1-3, validated
ROOM = 35.0  # the gear (10 mm thick) has ~35 mm to each clip when midway
WARN_A, STOP_A = 1.0, 3.0  # settings.SPIKE_A and SPIKE_STOP_A


def read(name):
    with open(os.path.join(S3, name), newline="") as f:
        return list(csv.DictReader(f))


def cycle(leg):
    """Where a leg goes on the x axis: cycle n's push leg at n, its drop leg at n + 0.5."""
    return (int(leg) + 1) / 2


def style(ax):
    ax.grid(axis="y", color=GRID, lw=0.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=8)


def main():
    pushes = [(cycle(r["leg"]), float(r["gear_off_mm"])) for r in read("gear.csv")
              if r["direction"] == "in" and r["gear_off_mm"]]
    legs = read("cycles.csv")
    motor, driver = {}, {}  # cycle -> the hotter of its two legs
    for r in legs:
        n = int(cycle(r["leg"]))
        for key, out in (("motor_max_c", motor), ("driver_max_c", driver)):
            if r[key]:
                out[n] = max(out.get(n, -1.0), float(r[key]))
    motor, driver = sorted(motor.items()), sorted(driver.items())
    lifts = [(cycle(r["leg"]), float(r["jump_j5_a"])) for r in read("moves.csv")
             if r["step"] == "lift out of the box"]
    last = max(x for x, _ in motor)

    fig, (a1, a2, a3) = plt.subplots(3, 1, figsize=(9.0, 8.4), dpi=150, sharex=True,
                                     gridspec_kw={"height_ratios": [1.25, 1, 1]})

    # 1. The gear in the clips after each push.
    for side in (-1, 1):
        a1.axhspan(side * ROOM, side * 45, color="#f2f2f2", zorder=0, lw=0)
    a1.axhline(0, color=INK2, lw=1, zorder=1)
    xs, ys = zip(*pushes)
    a1.plot(xs, ys, color=BLUE, lw=1.2, marker="o", ms=3.5, markeredgecolor="white",
            markeredgewidth=0.6, zorder=3)
    worst = min(pushes, key=lambda p: p[1])
    a1.annotate(f"push {worst[0]:.0f}: {worst[1]:+.1f} mm. The camera saw no edge in the box\n"
                "after the drop before it, so the fingers picked up where they let go",
                worst, xytext=(12, -18), textcoords="offset points", fontsize=7.5, color=INK,
                va="top", arrowprops={"arrowstyle": "-", "color": INK2, "lw": 0.8})
    a1.text(1, ROOM + 1.5, "gear on the far clip", color=INK2, fontsize=7.5)
    a1.text(1, -ROOM - 1.5, "gear on the camera's clip", color=INK2, fontsize=7.5, va="top")
    a1.text(1, -2.0, "midway (over tag 40)", color=INK2, fontsize=7.5, va="top")
    a1.set_ylim(-45, 45)
    a1.set_ylabel("mm from midway\n(+ toward the far clip)", color=INK, fontsize=8.5)
    a1.set_title("The gear in the clips after each push (from the video)", color=INK,
                 fontsize=9.5, loc="left")

    # 2. Temperatures in each cycle.
    for pts, colour, label, dy in ((motor, ORANGE, "hottest motor", -5),
                                   (driver, AQUA, "hottest driver", 5)):
        xs, ys = zip(*pts)
        a2.plot(xs, ys, color=colour, lw=1.4, zorder=3)
        a2.annotate(f"{label} {ys[-1]:.0f} °C", (xs[-1], ys[-1]), xytext=(5, dy),
                    textcoords="offset points", fontsize=7.5, color=INK, va="center")
    a2.set_ylim(20, 45)
    a2.set_ylabel("°C", color=INK, fontsize=8.5)
    a2.set_title("Hottest motor and driver in each cycle (the arm's own sensors)", color=INK,
                 fontsize=9.5, loc="left")

    # 3. J5's biggest jump on each lift out of the box.
    xs, ys = zip(*lifts)
    a3.plot(xs, ys, color=BLUE, lw=0, marker="o", ms=3.5, markeredgecolor="white",
            markeredgewidth=0.6, zorder=3)
    for level, text in ((WARN_A, "warns (old stop)"), (STOP_A, "stops")):
        a3.hlines(level, 0, last + 1, color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
        a3.text(last + 2, level, text, color=INK2, fontsize=7.5, va="center")
    over = sum(y > WARN_A for y in ys)
    a3.set_ylim(0, 3.4)
    a3.set_ylabel("A", color=INK, fontsize=8.5)
    a3.set_title(f"J5's biggest current jump lifting the auger out of the box ({over} of {len(ys)} "
                 f"over {WARN_A:.0f} A)", color=INK, fontsize=9.5, loc="left")
    a3.set_xlabel("cycle (box → clips → box)", color=INK, fontsize=8.5)
    a3.set_xlim(0, last + 18)

    for ax in (a1, a2, a3):
        style(ax)
    start, end = legs[0]["start_utc"][11:16], legs[-1]["end_utc"][11:16]
    fig.suptitle(f"Session 3: {len(pushes)} cycles from {start} to {end} UTC, 11 Dec, "
                 "until stopped by request", color=INK, fontsize=11, x=0.01, ha="left")
    fig.tight_layout()
    out = os.path.join(HERE, "long.png")
    fig.savefig(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
