"""Draw the planned sleeves (as 3D slabs) and finger bases at one planned pose, at a given gap,
on a full-resolution front-camera still. overlay_sleeves.py PR_DIR STILL OUT --ready ... --seg N --gap G"""
import argparse, json, sys
import numpy as np
from PIL import Image, ImageDraw
ap = argparse.ArgumentParser()
ap.add_argument("pr_dir"); ap.add_argument("frame"); ap.add_argument("out")
ap.add_argument("--ready", type=float, nargs=6, required=True)
ap.add_argument("--seg", type=int, required=True)
ap.add_argument("--gap", type=float, required=True)
ap.add_argument("--q", type=float, nargs=6, default=None, help="draw at these joints instead of the planned end pose")
ap.add_argument("--box", type=int, nargs=4, default=(1030, 1000, 1530, 1350))
ap.add_argument("--scale", type=int, default=2)
a = ap.parse_args()
sys.path.insert(0, a.pr_dir); sys.path.insert(0, a.pr_dir + "/../Arm Control")
import pr_settings as S, pr_kin as K, remove_parts as RP
cal = json.load(open(f"{a.pr_dir}/front_camera_calibration.json"))
im = Image.open(a.frame).convert("RGB")
sx = im.size[0] / cal["image_size"][0]
Km = np.array(cal["K"]) * sx; Km[2, 2] = 1
k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0] / p[2], p[1] / p[2]; r2 = x*x + y*y; f = 1 + k1*r2 + k2*r2*r2
    return (Km[0, 0]*x*f + Km[0, 2], Km[1, 1]*y*f + Km[1, 2])
plan = RP.Plan(RP.load_parts(), only="housing", ready=a.ready)
q = a.q or plan.parts[0]["segments"][a.seg]["path"][-1]
R, flange = RP.UD.fk(q)
along, across, down = K.finger_axes(q)
x0, y0, x1, y1 = a.box; SC = a.scale
big = im.crop((x0, y0, x1, y1)).resize(((x1-x0)*SC, (y1-y0)*SC), Image.LANCZOS)
ov = Image.new("RGBA", big.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
def P2(pt):
    u, v = proj(pt); return ((u - x0) * SC, (v - y0) * SC)
def slab(c_along, half_along, half_across, d0, d1, col):
    corners = []
    for i in (-1, 1):
        for j in (-1, 1):
            for dd in (d0, d1):
                corners.append(K.add(K.add(K.add(flange, along, c_along + i * half_along), across, j * half_across), down, dd))
    pts = [P2(c) for c in corners]
    # convex hull
    pts = sorted(set((round(x, 1), round(y, 1)) for x, y in pts))
    def cr(o, a_, b): return (a_[0]-o[0])*(b[1]-o[1]) - (a_[1]-o[1])*(b[0]-o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    hull = lo[:-1] + up[:-1]
    d.polygon(hull, outline=col + (255,), fill=col + (60,))
g = a.gap
for side, col in ((-1, (255, 0, 255)), (1, (0, 255, 0))):
    slab(side * (g / 2 + S.SLEEVE_THICKNESS_MM / 2), S.SLEEVE_THICKNESS_MM / 2, S.SLEEVE_WIDTH_MM / 2, S.HOUSING_DOWN_MM, S.FINGERTIP_MM, col)
    fa, fl, ff = S.FINGER_BASE_MM
    slab(side * (g / 2 + fl / 2), fl / 2, fa / 2, ff, S.HOUSING_DOWN_MM, (255, 255, 0))
for t, lab in zip(K.sleeve_tips(q, g), ("-along tip (inner)", "+along tip (inner)")):
    u, v = P2(t); d.ellipse((u - 4, v - 4, u + 4, v + 4), outline=(255, 0, 0, 255), width=2)
    print(lab, "px", round(proj(t)[0], 1), round(proj(t)[1], 1), "arm", [round(x, 1) for x in t])
out = Image.alpha_composite(big.convert("RGBA"), ov).convert("RGB")
out.save(a.out); print("saved", a.out, "q", [round(v, 2) for v in q])
