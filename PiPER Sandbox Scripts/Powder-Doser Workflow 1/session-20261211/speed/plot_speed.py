#!/usr/bin/env python3
"""speed.png: the speed test (run/) against session 3 at 1x and against what check_speeds.py
predicted. Three panels, one measure each: round-trip time, the most any joint trailed its
target, and the biggest current jump on a move without contact (the spike check's reading).

    python plot_speed.py
"""
import csv
import datetime as dt
import io
import os
import statistics
import sys
import tarfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
import settings as S  # noqa: E402

BLUE, ORANGE, INK, INK2 = "#257de0", "#f47230", "#191919", "#666666"
CONTACT = {"pull out of the clips", "push into the clips"}
WIN = 28  # arm.jumps(): 25 readings before, 3 now
# check_speeds.txt (session 3's legs sped up): most lag, and the spike check's worst free move
PREDICTED = {1.0: (0.53, 1.16), 1.5: (0.80, 1.38), 2.0: (1.06, 1.54), 3.0: (1.59, 1.43)}


def t(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def legs(path):
    with open(path) as f:
        return list(csv.DictReader(f))


def round_trips(rows, pause_s=1.0):
    """Start to start of each cycle (the last one: to the end of its second leg plus the pause)."""
    out = {}
    for i in range(0, len(rows) - 1, 2):
        end = t(rows[i + 2]["start_utc"]) if i + 2 < len(rows) else t(rows[i + 1]["end_utc"]) + pause_s
        out.setdefault(float(rows[i].get("speed") or 1), []).append((end - t(rows[i]["start_utc"]), i == 0))
    return out


def traces(tar_path):
    """{leg: {step: array}} from a traces tarball."""
    out = {}
    with tarfile.open(tar_path) as tar:
        for m in tar.getmembers():
            if not m.name.endswith(".csv"):
                continue
            leg = int(os.path.basename(m.name)[3:7])
            r = csv.reader(io.TextIOWrapper(tar.extractfile(m)))
            next(r)
            for row in r:
                out.setdefault(leg, {}).setdefault(row[0], []).append([float(x) for x in row[1:]])
    return out


def worst(moves):
    """(most lag deg, biggest jump A on a move without contact) over some legs' moves."""
    lag = jump = 0.0
    for step, data in moves:
        a = np.array(data)
        lag = max(lag, np.abs(a[:, 1:7] - a[:, 7:13]).max())
        if step in CONTACT:
            continue
        amps = a[:, 13:19]
        for end in range(WIN, len(amps) + 1):
            w = amps[end - WIN:end]
            jump = max(jump, np.abs(np.median(w[-3:], 0) - np.median(w[:-3], 0)).max())
    return lag, jump


def main():
    run = legs(os.path.join(HERE, "run", "cycles.csv"))
    s3 = legs(os.path.join(HERE, "..", "cycles", "session3", "cycles.csv"))
    trips = {k: [s for s, first in v if not first or k != 1.5] for k, v in round_trips(run).items()}
    trips[1.0] = [s for s, _ in round_trips(s3)[1.0]]
    speed = {int(r["leg"]): float(r["speed"]) for r in run}
    tr = traces(os.path.join(HERE, "run", "traces.tar.xz"))
    measured = {k: worst([(st, d) for leg, moves in tr.items() if speed[leg] == k
                          for st, d in moves.items()]) for k in (1.5, 2.0, 3.0)}
    measured[1.0] = worst([(st, d) for moves in traces(os.path.join(
        HERE, "..", "cycles", "session3", "traces.tar.xz")).values() for st, d in moves.items()])
    ks = [1.0, 1.5, 2.0, 3.0]
    x = np.arange(len(ks))
    labels = ["1×\nsession 3\n146 cycles", "1.5×\n2 cycles", "2×\n2 cycles", "3×\n2 cycles"]

    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#cccccc", "axes.labelcolor": INK2,
                         "xtick.color": INK2, "ytick.color": INK2, "text.color": INK})
    fig, ax = plt.subplots(1, 3, figsize=(13, 4.4))
    rt = [statistics.median(trips[k]) for k in ks]
    ax[0].bar(x, rt, width=0.55, color=BLUE, zorder=2)
    for i, v in enumerate(rt):
        ax[0].text(i, v + 1.5, f"{v:.0f} s" + ("" if i == 0 else f"\n{rt[0] / v:.1f}× quicker"),
                   ha="center", va="bottom", fontsize=9, color=INK)
    ax[0].set_ylim(0, 100)
    ax[0].set_title("Round trip (box → clips → box), s", loc="left", fontsize=11)

    for i, (key, title, warn) in enumerate(((0, "Most any joint trailed its target, °", S.LAG_DEG),
                                            (1, "Biggest current jump, moves without contact, A",
                                             S.SPIKE_A[0]))):
        a = ax[i + 1]
        a.plot(x, [PREDICTED[k][key] for k in ks], color=ORANGE, lw=2, marker="o", ms=8,
               mec="white", mew=2, zorder=3, label="predicted (session 3 sped up)")
        a.plot(x, [measured[k][key] for k in ks], color=BLUE, lw=0, marker="o", ms=9, mec="white",
               mew=2, zorder=4, label="measured")
        for j, k in enumerate(ks):
            a.annotate(f"{measured[k][key]:.2f}", (j, measured[k][key]), xytext=(10, -4),
                       textcoords="offset points", fontsize=9, color=INK)
        a.set_title(title, loc="left", fontsize=11)
        a.legend(frameon=False, fontsize=9, loc="upper left")
    ax[1].set_ylim(0, 2.0)
    ax[1].text(3.5, 0.06, f"(warns at {S.LAG_DEG:g}°, stops at {S.LAG_STOP_DEG:g}°)", ha="right",
               va="bottom", fontsize=9, color=INK2)
    ax[2].set_ylim(0, 2.0)
    ax[2].axhline(S.SPIKE_A[0], color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
    ax[2].text(3.5, S.SPIKE_A[0] - 0.05, f"warns at {S.SPIKE_A[0]:g} A (stops at "
               f"{S.SPIKE_STOP_A[0]:g})", ha="right", va="top", fontsize=9, color=INK2)
    for a in ax:
        a.set_xticks(x, labels, fontsize=9)
        a.set_xlim(-0.6, 3.6)
        a.grid(axis="y", color="#eeeeee", zorder=0)
        a.spines[["top", "right"]].set_visible(False)
    fig.suptitle("PiPER cycle test at 1.5×, 2× and 3× speed (2026-12-11 07:00 UTC): every leg "
                 "finished, one warning (2×, J5 1.0 A on the lift out of the box)",
                 x=0.01, ha="left", fontsize=11.5)
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(os.path.join(HERE, "speed.png"), dpi=130)
    for k in ks:
        print(f"{k:g}x: round trip {statistics.median(trips[k]):.1f} s {trips[k]}, most lag "
              f"{measured[k][0]:.2f} deg, biggest free-move jump {measured[k][1]:.2f} A")


if __name__ == "__main__":
    main()
