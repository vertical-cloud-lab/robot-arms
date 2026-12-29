"""If the real gripper is off the plan by (ox, oy) mm in the plate frame, how close do the
sleeves come to the housing and the clips while going down in front of it (and on the first
part of the slide)? Parts shifted by -offset; the arm path as planned. Gap = real 53.6 mm."""
import sys, math, time
sys.path.insert(0, "."); sys.path.insert(0, "../Arm Control")
import pr_settings as S
S.PARTS[0]["open_mm"] = float(sys.argv[1]) if len(sys.argv) > 1 else 53.6
import remove_parts as RP
import pr_kin as K
ready = [-3.34, 20.0, -20.0, 0.0, 5.0, -52.0]
t0 = time.time()
plan = RP.Plan(RP.load_parts(), ready=ready, only=S.PARTS[0]["name"])
p = plan.parts[0]
segs = {sg["label"].split(" ")[0]: sg for sg in p["segments"] if sg["path"]}
down = next(sg for sg in p["segments"] if sg["label"].startswith("down in front"))
along = next(sg for sg in p["segments"] if sg["label"].startswith("along"))
print("part", p["part"]["name"], "down samples", len(down["path"]), "along samples", len(along["path"]),
      f"({time.time()-t0:.0f} s)")
o0 = S.plate_to_arm(0.0, 0.0, 0.0)
def vec(dx, dy):
    a = S.plate_to_arm(dx, dy, 0.0)
    return [a[0] - o0[0], a[1] - o0[1]]
gap = down["gap"]
def clear(path, ox, oy, upto=None):
    v = vec(-ox, -oy)
    pts = [(x + v[0], y + v[1], z) for x, y, z in p["self_pts"]]
    boxes = [(n, (b[0] + v[0], b[1] + v[1], b[2], b[3] + v[0], b[4] + v[1], b[5])) for n, b in p["on_plate"]]
    best_h, best_c, low = 1e9, 1e9, 1e9
    qs = path if upto is None else path[:upto]
    for q in qs:
        for name, b, rad in K.body_points(q, gap):
            if name.startswith("sleeve") or name == "gripper":
                near = [pt for pt in pts if abs(pt[0] - b[0]) < 30 and abs(pt[1] - b[1]) < 30]
                for pt in near:
                    d = math.dist(pt, b) - rad
                    best_h = min(best_h, d)
            for n, bx in boxes:
                best_c = min(best_c, K._box_distance(b, bx) - rad)
            if name == "sleeve tip":
                low = min(low, b[2] - rad - S.PLATE_TOP_Z)
    return best_h, best_c, low
print("tips' lowest point above the plate at the end of 'down':",
      round(min(b[2] - S.PLATE_TOP_Z for n, b, r in K.body_points(down["path"][-1], gap) if n == "sleeve tip"), 1))
print("\nDOWN IN FRONT: closest sleeve/gripper to the housing (mm) | to a clip box (mm), by offset (plate mm)")
vals = [-20, -15, -10, -5, 0, 5, 10, 15, 20]
print("oy\\ox " + " ".join(f"{ox:>11}" for ox in vals))
for oy in vals:
    row = []
    for ox in vals:
        h, c, _ = clear(down["path"], ox, oy)
        row.append(f"{h:5.1f}|{c:5.1f}")
    print(f"{oy:>5} " + " ".join(f"{r:>11}" for r in row))
print(f"({time.time()-t0:.0f} s)")
