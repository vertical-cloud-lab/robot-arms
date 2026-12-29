"""Clearance to the housing along the slide ('along housing'), by gripper offset in plate X (and Y)."""
import sys, math, time
sys.path.insert(0, "."); sys.path.insert(0, "../Arm Control")
import pr_settings as S
S.PARTS[0]["open_mm"] = float(sys.argv[1]) if len(sys.argv) > 1 else 53.6
import remove_parts as RP
import pr_kin as K
ready = [-3.34, 20.0, -20.0, 0.0, 5.0, -52.0]
plan = RP.Plan(RP.load_parts(), ready=ready, only=S.PARTS[0]["name"])
p = plan.parts[0]
along = next(sg for sg in p["segments"] if sg["label"].startswith("along"))
gap = along["gap"]
o0 = S.plate_to_arm(0.0, 0.0, 0.0)
def vec(dx, dy):
    a = S.plate_to_arm(dx, dy, 0.0); return [a[0] - o0[0], a[1] - o0[1]]
pts0 = p["self_pts"]
def clear(ox, oy):
    v = vec(-ox, -oy)
    pts = [(x + v[0], y + v[1], z) for x, y, z in pts0]
    best = (1e9, None, None)
    for k, q in enumerate(along["path"]):
        for name, b, rad in K.body_points(q, gap):
            if not (name.startswith("sleeve") or name == "gripper"):
                continue
            for pt in pts:
                if abs(pt[0] - b[0]) < 25 and abs(pt[1] - b[1]) < 25:
                    d = math.dist(pt, b) - rad
                    if d < best[0]:
                        # which sleeve: +along or -along, from the body point's position
                        best = (d, k, round(pt[2], 1))
    return best
t0 = time.time()
print(f"gap {gap} mm; 'along housing', {len(along['path'])} samples; closest sleeve/gripper to the housing (mm), at sample k, at housing height z")
for oy in (0.0, 5.0, -5.0):
    for ox in (-20, -15, -12, -10, -8, -6, -4, -2, 0, 2, 4, 6, 8, 10, 15, 20):
        d, k, z = clear(ox, oy)
        print(f"  ox {ox:+3d} oy {oy:+3.0f}: {d:6.1f} mm (sample {k}, z {z})", flush=True)
print(f"({time.time() - t0:.0f} s)")
