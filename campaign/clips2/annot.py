#!/usr/bin/env python3
"""Draw the plate's front edge and the clips' printed outlines on a capture frame (1280x720 crop
at x240, y150 of the 1920x1080 front-video, which is the 4608x2592 sensor scaled by 1/2.4)."""
import json, sys, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
PR = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, PR); sys.path.insert(0, PR + "/../Arm Control")
import pr_settings as S
cal = json.load(open(f"{PR}/front_camera_calibration.json"))
parts = json.load(open(f"{PR}/parts_plate.json"))["parts"]
Kc = np.array(cal["K"]); k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
SC, OX, OY = 2.4, 240, 150
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0]/p[2], p[1]/p[2]; r2 = x*x+y*y; f = 1+k1*r2+k2*r2*r2
    u, v = Kc[0,0]*x*f+Kc[0,2], Kc[1,1]*y*f+Kc[1,2]
    return (u/SC - OX, v/SC - OY)
def pp(X, Y, Z=0.0): return proj(S.plate_to_arm(X, Y, Z, S.PLATE_POSE_FITTED))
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
def annotate(im, plate=True, labels=True, w=2):
    d = ImageDraw.Draw(im)
    L = 184.0
    if plate:
        c = [pp(0,0), pp(L,0), pp(L,L), pp(0,L)]
        d.line(c + [c[0]], fill=(0,200,255), width=w)
    d.line([pp(0,0), pp(L,0)], fill=(255,40,40), width=w+3)
    for name, col in (("clip1",(255,0,255)), ("clip2",(255,230,0))):
        v = parts[name]["v"]
        h = hull([tuple(round(c,1) for c in pp(p[0], p[1], p[2])) for p in v])
        d.line(h + [h[0]], fill=col, width=w+1)
    return d
if __name__ == "__main__":
    im = Image.open(sys.argv[1]).convert("RGB")
    annotate(im)
    im.save(sys.argv[2], quality=90)
    print(pp(0,0), pp(184,0), pp(184,184), pp(0,184))
