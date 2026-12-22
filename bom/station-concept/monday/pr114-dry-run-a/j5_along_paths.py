"""J5 along every path PR #114's run would take, from a dry run's saved poses (#94).

PR #114's plan stops at the first pose over J5_MAX_DEG and prints that pose's J5. This builds the same plan with the
checks switched off, prints each path's start and end heights and its highest J5, then plans again with the checks on.
That is how the 3 mm climb at the start of "down to the let-go pose" turned up: with SLOW_LAST_MM = 10, the slow part
starts at the let-go + 10 mm = 91.1 mm, above the 88 mm travel height. Nothing here talks to an arm.

    python j5_along_paths.py "<copy of PR #114's Doser Assembly folder>" <dry run's poses.json> [NAME=VALUE ...]

NAME=VALUE overrides a clip_settings value for this run only, e.g. SLOW_LAST_MM=10 TRAVEL_Z_MM=88.
"""
import math
import os
import sys

folder, poses_json, *sets = sys.argv[1:]
os.chdir(folder)
sys.path.insert(0, folder)
import clip_step as CS  # noqa: E402  (PR #114)
from clip_step import C, P, S, UD  # noqa: E402

for s in sets:
    k, v = s.split("=")
    setattr(C, k, float(v))
poses = P.Poses(poses_json)
ready = UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0, S.PARK_J6_DEG])  # as clip_step's plan
check_path = P.check_path
P.check_path = lambda *a, **k: None
plan = CS.Plan(poses, ready)
P.check_path = check_path
print(f"TRAVEL_Z_MM {C.TRAVEL_Z_MM:g}, SLOW_LAST_MM {C.SLOW_LAST_MM:g}, J5_MAX_DEG {C.J5_MAX_DEG:g}")
for name in ("carry", "down_rel", "onto_rel", "up_rel", "rise"):
    path = getattr(plan, name)
    j5 = [q[4] for q in path]
    i = max(range(len(j5)), key=j5.__getitem__)
    top = P.tcp(path[i])
    print(f"  {name:9s} TCP z {P.tcp(path[0])[2]:.1f} -> {P.tcp(path[-1])[2]:.1f} mm: J5 up to {j5[i]:.2f} deg, "
          f"at z {top[2]:.1f} mm, {math.hypot(top[0], top[1]):.1f} mm out")
try:
    CS.Plan(poses, ready)
    print("  with the checks on: plan OK")
except CS.PlanError as e:
    print(f"  with the checks on: NO PLAN: {e}")
