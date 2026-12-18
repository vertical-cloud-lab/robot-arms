"""What arm.follow()'s acceleration cap (settings.MAX_JOINT_DEG_S2) does to the moves out to the
box, with the plan rebuilt from the holder and box a run logged. For this run at each speed
(it matches the stretched moves in run/run_log.txt) and for session 3's cell at 1x.
The way back in starts from the camera's look in the box, which this doesn't rebuild; none of
those moves was stretched in this run, even at 3x.

    python cap_check.py > cap_check.txt
"""
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import arm as A  # noqa: E402
import auger_test as T  # noqa: E402
import kinematics as K  # noqa: E402
import settings as S  # noqa: E402
import vision as V  # noqa: E402

READY = [-0.47, 20.00, -20.00, 0.00, 5.00, -52.00]  # this run's READY (run/run_log.txt)
MOVES = [("lift", "lift", S.MOVE_MM_S), ("swing", "carry to the box", S.MOVE_MM_S),
         ("lower_fast", "lower", S.MOVE_MM_S),
         ("lower_slow", "lower into the box", S.APPROACH_MM_S),
         ("rise", "rise from the box", S.MOVE_MM_S)]


def logged(log):
    """The holder and box (x, y, z, yaw) a run's log says the camera found."""
    text = Path(log).read_text()
    pose = {}
    for name in ("holder", "box"):
        m = re.search(rf"^\s+{name}:\s+x ([-\d.]+), y ([-\d.]+), z ([-\d.]+) mm, yaw ([-\d.]+)",
                      text, re.M)
        pose[name] = V.Found(*(float(v) for v in m.groups()), [], 0.0)
    return pose["holder"], pose["box"]


def table(log, speeds):
    holder, box = logged(log)
    plan = T.Plan(holder, box, READY, back=True)
    print(f"{log}: holder {holder.x:.1f}, {holder.y:.1f}, yaw {holder.yaw:.1f}; "
          f"box {box.x:.1f}, {box.y:.1f}, yaw {box.yaw:.1f}")
    for k in speeds:
        for attr, label, mm_s in MOVES:
            path = getattr(plan, attr)
            length = sum(math.dist(K.tcp(a), K.tcp(b)) for a, b in zip(path, path[1:]))
            travel = max(sum(abs(b[j] - a[j]) for a, b in zip(path, path[1:])) for j in range(6))
            d = math.pi / 2 * max(length / (mm_s * k), travel / (S.JOINT_DEG_S * k), 0.3)
            acc = A.peak_accel(path, d)
            over = (f"  over {S.MAX_JOINT_DEG_S2:g}: {d * acc / S.MAX_JOINT_DEG_S2:.2f} s"
                    if acc > S.MAX_JOINT_DEG_S2 else "")
            print(f"  {f'{k:g}x':5s} {label:20s} {length:4.0f} mm {d:5.2f} s {acc:5.0f} deg/s2{over}")
    print()


table("run/run_log.txt", (1.0, 1.5, 2.0, 3.0))
table("../cycles/session3/run_log.txt", (1.0,))
