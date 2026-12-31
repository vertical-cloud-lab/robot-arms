import json, sys
import numpy as np
from PIL import Image, ImageDraw
pr_dir, frame, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, pr_dir)
import pr_settings as S
cal = json.load(open(f"{pr_dir}/front_camera_calibration.json"))
parts = json.load(open(f"{pr_dir}/parts_plate.json"))["parts"]
im = Image.open(frame).convert("RGB")
W, H = im.size
sx = W / cal["image_size"][0]
K = np.array(cal["K"]) * sx; K[2, 2] = 1
k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0] / p[2], p[1] / p[2]; r2 = x*x + y*y; f = 1 + k1*r2 + k2*r2*r2
    return (K[0, 0]*x*f + K[0, 2], K[1, 1]*y*f + K[1, 2])
def hull(pts):
    pts = sorted(set(pts))
    def cross(o, a, b): return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]
SC = 6
x0, y0, x1, y1 = 300, 300, 440, 390
big = im.crop((x0, y0, x1, y1)).resize(((x1-x0)*SC, (y1-y0)*SC), Image.LANCZOS)
d = ImageDraw.Draw(big)
for name, col in (("body", (0, 255, 255)), ("clip1", (255, 0, 255)), ("clip2", (255, 255, 0))):
    v = parts[name]["v"]
    pp = [proj(S.plate_to_arm(*p)) for p in v]
    h = hull([(round(u, 2), round(w, 2)) for u, w in pp])
    h = [((u - x0) * SC, (w - y0) * SC) for u, w in h]
    d.line(h + [h[0]], fill=col, width=2)
big.save(out)
print("ok")
