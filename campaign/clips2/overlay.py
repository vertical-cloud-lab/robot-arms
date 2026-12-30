#!/usr/bin/env python3
"""Overlay on a front-camera crop: the plate (front edge thick), the clips' slicer outlines (camera's plate
fit), and the sleeve tips where the arm's model puts them for joints q.
overlay.py CROP.jpg x0,y0 OUT.jpg [q1..q6 gap] [--clipoff dX1,dY1,dX2,dY2]"""
import json, sys, math
import numpy as np
from PIL import Image, ImageDraw
PR = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, PR); sys.path.insert(0, PR + "/../Arm Control")
import pr_settings as S, pr_kin as K
cal = json.load(open(f"{PR}/front_camera_calibration.json"))
parts = json.load(open(f"{PR}/parts_plate.json"))["parts"]
Kc = np.array(cal["K"]); k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0]/p[2], p[1]/p[2]; r2 = x*x+y*y; f = 1+k1*r2+k2*r2*r2
    return (Kc[0,0]*x*f+Kc[0,2], Kc[1,1]*y*f+Kc[1,2])
CAMPOSE = S.PLATE_POSE_FITTED
def pp(X, Y, Z=0.0): return proj(S.plate_to_arm(X, Y, Z, CAMPOSE))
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
def draw(crop, x0, y0, out, q=None, gap=3.3, offs=((0,0),(0,0)), scale=1.0, label=None):
    im = Image.open(crop).convert("RGB"); d = ImageDraw.Draw(im)
    sh = lambda p: ((p[0]-x0)*scale, (p[1]-y0)*scale)
    L = 184.0
    corners = [pp(0,0), pp(L,0), pp(L,L), pp(0,L)]
    d.line([sh(p) for p in corners+[corners[0]]], fill=(0,200,255), width=2)
    d.line([sh(pp(0,0)), sh(pp(L,0))], fill=(255,40,40), width=6)   # front edge, Y = 0
    for (name, col), (dx, dy) in zip((("clip1",(255,0,255)),("clip2",(255,255,0))), offs):
        v = parts[name]["v"]
        h = hull([tuple(round(c,1) for c in pp(p[0]+dx, p[1]+dy, p[2])) for p in v])
        d.line([sh(p) for p in h+[h[0]]], fill=col, width=3)
    if q is not None:
        tips = [proj(p) for n, p, r in K.body_points(q, gap) if n == "sleeve tip"]
        h = hull([tuple(round(c,1) for c in t) for t in tips])
        d.line([sh(p) for p in h+[h[0]]], fill=(0,255,0), width=2)
    if label: d.text((10,10), label, fill=(255,255,0))
    im.save(out)
if __name__ == "__main__":
    crop, xy, out = sys.argv[1], sys.argv[2], sys.argv[3]
    x0, y0 = (float(v) for v in xy.split(","))
    q = [float(v) for v in sys.argv[4].split(",")] if len(sys.argv) > 4 and sys.argv[4] != "-" else None
    offs = ((0,0),(0,0))
    if len(sys.argv) > 5:
        o = [float(v) for v in sys.argv[5].split(",")]; offs = ((o[0],o[1]),(o[2],o[3]))
    draw(crop, x0, y0, out, q, offs=offs)
    print("ok")
