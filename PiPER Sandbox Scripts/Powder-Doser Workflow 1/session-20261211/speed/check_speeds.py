#!/usr/bin/env python3
"""Are 1.5x, 2x and 3x safe for the cycle test? (jss265, 2026-12-11.) Two checks, no arm:

1. Session 3's 292 real legs at 1x (../cycles/session3/traces.tar.xz), sped up. For every move:
   the fastest joint target and TCP, the joint accelerations, and how far the arm trailed its
   target. Then the same legs replayed k times faster: lag grows with speed (the arm trails by
   a fixed ~25 ms), and the spike check (arm.jumps) runs on the currents squeezed k times
   closer together, so slow changes (the arm's weight shifting as it moves) look k times quicker.
2. The planned paths (sim.py's cell, spot 1) run through arm.follow()'s own timing at each speed,
   with no noise: the joint speeds and accelerations the arm would be sent, and which moves the
   settings.MAX_JOINT_DEG_S2 cap stretches.

    python check_speeds.py > check_speeds.txt      # ~3 min
"""
import csv
import glob
import math
import os
import statistics
import sys
import tarfile
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, WF)
import arm as A  # noqa: E402
import auger_test as T  # noqa: E402
import kinematics as K  # noqa: E402
import settings as S  # noqa: E402
import sim  # noqa: E402

FACTORS = (1.0, 1.5, 2.0, 3.0)
CONTACT = {"pull out of the clips", "push into the clips"}  # no spike check on these
WIN = round(S.SPIKE_WINDOW_S / A.PERIOD_S) + S.SPIKE_SAMPLES


def smooth(x, n=5):
    return np.array([np.convolve(x[:, j], np.ones(n) / n, mode="same") for j in range(x.shape[1])]).T


def worst_jump(amps):
    """arm.jumps() at every reading of a move: the biggest per joint (A)."""
    out = np.zeros(6)
    for end in range(WIN, len(amps) + 1):
        w = amps[end - WIN:end]
        out = np.maximum(out, np.abs(np.median(w[-S.SPIKE_SAMPLES:], axis=0)
                                     - np.median(w[:-S.SPIKE_SAMPLES], axis=0)))
    return out


def real_legs():
    tmp = tempfile.mkdtemp()
    with tarfile.open(os.path.join(HERE, "..", "cycles", "session3", "traces.tar.xz")) as t:
        t.extractall(tmp, filter="data")
    moves = {}
    for path in sorted(glob.glob(os.path.join(tmp, "**", "leg*.csv"), recursive=True)):
        leg = int(os.path.basename(path)[3:7])
        with open(path) as f:
            r = csv.reader(f)
            next(r)
            for row in r:
                moves.setdefault((leg, row[0]), []).append([float(x) for x in row[1:]])
    stats = {}
    for (leg, step), rows in moves.items():
        a = np.array(rows)
        t, q, target, amps = a[:, 0], a[:, 1:7], a[:, 7:13], a[:, 13:19]
        if len(t) < 13:
            continue
        v = smooth(np.gradient(target, t, axis=0))
        acc = smooth(np.gradient(v, t, axis=0))
        tcp = np.array([K.tcp(list(x)) for x in target])
        speed = np.convolve(np.linalg.norm(np.gradient(tcp, t, axis=0), axis=1), np.ones(5) / 5, "same")
        s = stats.setdefault(step, {"n": 0, "s": [], "v": np.zeros(6), "a": np.zeros(6), "tcp": 0.0,
                                    "lag": np.zeros(6), "fit": [0, 0], "jump": {}})
        s["n"] += 1
        s["s"].append(t[-1] - t[0])
        s["v"] = np.maximum(s["v"], np.abs(v[2:-2]).max(axis=0))
        s["a"] = np.maximum(s["a"], np.abs(acc[4:-4]).max(axis=0))
        s["tcp"] = max(s["tcp"], speed[2:-2].max())
        s["lag"] = np.maximum(s["lag"], np.abs(q - target).max(axis=0))
        moving = np.abs(v) > 2.0  # (target - q) = latency x speed
        s["fit"][0] += ((target - q) * v * moving).sum()
        s["fit"][1] += (v * v * moving).sum()
        if step not in CONTACT and leg % 4 in (1, 2):  # a quarter of the legs: plenty, and quicker
            dt = np.median(np.diff(t))
            for k in FACTORS:
                tk = np.arange(0, (t[-1] - t[0]) / k, dt)
                squeezed = np.array([np.interp(tk * k + t[0], t, amps[:, j]) for j in range(6)]).T
                s["jump"][k] = np.maximum(s["jump"].get(k, np.zeros(6)), worst_jump(squeezed))
    return stats


def planned():
    """(label, path, mm/s at 1x) for every move of a box -> clips -> box cycle (spot 1)."""
    S.REACH_SHIFT_MM = 0.0
    cell = sim.SimCell("1", auger="box")
    ready = A.UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0, S.PARK_J6_DEG])
    p = T.Plan(cell.holder, cell.box, ready, back=True)
    m, a, u = S.MOVE_MM_S, S.APPROACH_MM_S, S.PULL_MM_S
    return [("down", p.down_box_fast, m), ("down to the auger in the box", p.down_box_slow, a),
            ("lift out of the box", p.lift_box, a), ("lift", p.lift_box_fast, m),
            ("carry to the clips", p.swing_back, m), ("lower over the clips", p.lower_clips, m),
            ("push into the clips", p.push_in, u), ("rise from the clips", p.rise_clips, m),
            ("down to the auger", p.down_slow, a), ("pull out of the clips", p.pull, u),
            ("lift", p.lift, m), ("carry to the box", p.swing, m), ("lower", p.lower_fast, m),
            ("lower into the box", p.lower_slow, a), ("rise from the box", p.rise, m)]


def main():
    stats = real_legs()
    print("1. SESSION 3 (real arm, 1x), per move: legs, median s, fastest TCP mm/s, fastest joint "
          "target deg/s (J1-J6), biggest joint acceleration deg/s2 (smoothed), most lag deg")
    for step, s in stats.items():
        print(f"  {step:30s} {s['n']:4d} {statistics.median(s['s']):5.1f} s {s['tcp']:5.0f}  "
              + " ".join(f"{x:4.1f}" for x in s["v"]) + "  " + " ".join(f"{x:4.0f}" for x in s["a"])
              + "  " + " ".join(f"{x:4.2f}" for x in s["lag"]))
    tau = sum(s["fit"][0] for s in stats.values()) / sum(s["fit"][1] for s in stats.values())
    v = np.max([s["v"] for s in stats.values()], axis=0)
    lag = np.max([s["lag"] for s in stats.values()])
    tcp = max(s["tcp"] for s in stats.values())
    print(f"  the arm trails its target by {1000 * tau:.0f} ms (lag = latency x speed)")
    print("\n   factor  fastest joint deg/s  TCP mm/s  most lag deg   spike check, worst free move (A, J1-J6)")
    for k in FACTORS:
        jump = np.max([s["jump"][k] for st, s in stats.items() if st not in CONTACT and s["jump"]], axis=0)
        print(f"   {k:4g}x   {v.max() * k:6.1f}               {tcp * k:5.0f}    {lag * k:4.2f}"
              f"           " + " ".join(f"{x:.2f}" for x in jump))
    print(f"   (warns past {S.LAG_DEG:g} deg / {S.SPIKE_A[0]:g} A; stops past {S.LAG_STOP_DEG:g} deg"
          f" / {S.SPIKE_STOP_A[0]:g} A)")

    print("\n2. PLANNED PATHS through arm.follow()'s timing (spot 1, simulated cell): moving time a "
          "cycle, fastest joint target, most acceleration asked")
    for k in FACTORS:
        total = stretched_total = worst = top = 0.0
        stretched = []
        for label, path, mm_s in planned():
            length = sum(math.dist(K.tcp(a), K.tcp(b)) for a, b in zip(path, path[1:]))
            travel = max(sum(abs(b[j] - a[j]) for a, b in zip(path, path[1:])) for j in range(6))
            d = math.pi / 2 * max(length / (mm_s * k), travel / (S.JOINT_DEG_S * k), 0.3)
            acc = A.peak_accel(path, d)
            d2 = d * acc / S.MAX_JOINT_DEG_S2 if acc > S.MAX_JOINT_DEG_S2 else d
            q = [A.along(path, 0.5 - 0.5 * math.cos(math.pi * min(i * A.PERIOD_S / d2, 1.0)))
                 for i in range(int(d2 / A.PERIOD_S) + 2)]
            top = max(top, max(abs(b - a) / A.PERIOD_S for p0, p1 in zip(q, q[1:]) for a, b in zip(p0, p1)))
            worst = max(worst, acc)
            total, stretched_total = total + d, stretched_total + d2
            if d2 > d:
                stretched.append(f"{label} {d:.2f} -> {d2:.2f} s ({acc:.0f} deg/s2)")
        print(f"  {k:g}x: {stretched_total:5.1f} s moving ({total:.1f} without the cap); fastest joint "
              f"{top:.1f} deg/s; most acceleration asked {worst:.0f} deg/s2"
              + (f"; capped at {S.MAX_JOINT_DEG_S2:g}: " + ", ".join(stretched) if stretched else ""))


if __name__ == "__main__":
    main()
