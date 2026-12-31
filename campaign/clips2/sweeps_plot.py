#!/usr/bin/env python3
"""Top view of the plate: where the closed sleeves swept, low over the plate, this morning (model
positions), the clips' printed outlines and the front edge."""
import json, math, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
PR = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, PR); sys.path.insert(0, PR + "/../Arm Control")
import pr_settings as S, pr_kin as K
parts = json.load(open(f"{PR}/parts_plate.json"))["parts"]
x0, y0, z0, yaw = S.PLATE_POSE; c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
def tp(p): dx, dy = p[0]-x0, p[1]-y0; return (c*dx+s*dy, -s*dx+c*dy, p[2]-z0)
def hull(pts):
    pts = sorted(set(pts))
    def cr(o, a, b): return (a[0]-o[0])*(b[1]-o[1])-(a[1]-o[1])*(b[0]-o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1]+up[:-1]
rows = [json.loads(l) for l in open("/tmp/work/cmdlog_full.jsonl")]
groups = {"J6 −50 (07:13–07:17)": ("#257de0", -50), "J6 −20 (07:22–07:40)": ("#f47230", -20),
          "J6 −42 (07:43)": ("#00b894", -42)}
TEXT, TEXT2 = "#191919", "#666666"
fig, ax = plt.subplots(figsize=(7.2, 6.4), dpi=150)
ax.set_facecolor("#ffffff")
ax.add_patch(Polygon([(0,0),(184,0),(184,184),(0,184)], closed=True, fill=False, ec="#b0b0b0", lw=1))
ax.plot([0,184],[0,0], color=TEXT, lw=4, solid_capstyle="butt")
ax.text(92, -9, "front edge (Y = 0): the goal is to push both clips off here", ha="center", va="top", fontsize=8.5, color=TEXT)
for name in ("clip1", "clip2"):
    v = parts[name]["v"]
    h = hull([(round(p[0],1), round(p[1],1)) for p in v])
    ax.add_patch(Polygon(h, closed=True, fc="#d9d9d9", ec=TEXT, lw=1.4, zorder=5))
    cx = np.mean([p[0] for p in h]); cy = np.mean([p[1] for p in h])
    ax.text(cx, cy, name.replace("clip", "clip "), ha="center", va="center", fontsize=8.5, color=TEXT, zorder=6)
seen = set(); low_corner = {k: [] for k in groups}
for r in rows:
    q = r.get("joints"); low = r.get("low_tip_over_plate_mm")
    if not q or low is None or low > 6.5 or "done" not in str(r.get("result", "")) and not str(r.get("result","")).startswith("pushed"):
        continue
    j6 = q[5]
    key = min(groups, key=lambda k: abs(groups[k][1] - j6))
    if abs(groups[key][1] - j6) > 4: continue
    gap = r.get("gap_mm") or 3.3
    pts = [tp(p) for n, p, rad in K.body_points(q, gap) if n == "sleeve tip"]
    h = hull([(round(p[0],1), round(p[1],1)) for p in pts])
    col = groups[key][0]
    ax.add_patch(Polygon(h, closed=True, fc=col, alpha=0.10, ec="none", zorder=2))
    ax.add_patch(Polygon(h, closed=True, fill=False, ec=col, lw=0.8, alpha=0.75, zorder=3))
    lo = min(pts, key=lambda p: p[2]); low_corner[key].append((lo[0], lo[1]))
for k, (col, _) in groups.items():
    if low_corner[k]:
        xs, ys = zip(*low_corner[k])
        ax.plot(xs, ys, "o", ms=4, color=col, mec="#ffffff", mew=0.8, zorder=7, label=f"{k}: sleeves within 6.5 mm of the plate")
ax.text(199, -30, "the arm stands off this corner,\nat plate X 402, Y −213 →", ha="right", va="center", fontsize=8, color=TEXT2)
ax.set_xlim(-5, 200); ax.set_ylim(-40, 192); ax.set_aspect("equal")
ax.set_xlabel("plate X (mm), toward the arm →", color=TEXT, fontsize=9)
ax.set_ylabel("plate Y (mm), front to back", color=TEXT, fontsize=9)
for sp in ("top", "right"): ax.spines[sp].set_visible(False)
for sp in ("left", "bottom"): ax.spines[sp].set_color("#b0b0b0")
ax.tick_params(colors=TEXT2, labelsize=8)
ax.legend(loc="upper left", fontsize=7.5, frameon=False, labelcolor=TEXT)
ax.set_title("Where the closed sleeves swept, 30 Dec 2026 (the arm model's positions)\n"
             "Dots: the sleeves' lowest corner. The front camera puts the real\nsleeves about 16 mm further −X. Neither clip moved.",
             fontsize=9.5, color=TEXT, loc="left")
fig.tight_layout()
fig.savefig(sys.argv[1] if len(sys.argv) > 1 else "/tmp/plot/sweeps.png")
print("ok")
