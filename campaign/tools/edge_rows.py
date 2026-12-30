"""Row by row: where the real fingers are in the difference image vs the planned sleeves."""
import json, sys
import numpy as np
from PIL import Image, ImageDraw
pr_dir = sys.argv[1]; npy = sys.argv[2]
q = [float(v) for v in sys.argv[3:9]]; gap = float(sys.argv[9])
x0, y0 = 950, 850
sys.path.insert(0, pr_dir); sys.path.insert(0, pr_dir + "/../Arm Control")
import pr_settings as S, pr_kin as K, remove_parts as RP
D = np.load(npy)
from PIL import ImageFilter
Ds = np.asarray(Image.fromarray(np.clip(D, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), dtype=float)
Mi = Image.fromarray(((Ds > 35) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))
M = np.asarray(Mi) > 0
cal = json.load(open(f"{pr_dir}/front_camera_calibration.json"))
sx = 4608 / cal["image_size"][0]
Km = np.array(cal["K"]) * sx; Km[2, 2] = 1
k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0] / p[2], p[1] / p[2]; r2 = x*x + y*y; f = 1 + k1*r2 + k2*r2*r2
    return (Km[0, 0]*x*f + Km[0, 2], Km[1, 1]*y*f + Km[1, 2])
R, flange = RP.UD.fk(q); along, across, down = K.finger_axes(q)
def hull(pts):
    pts = sorted(set((round(x, 1), round(y, 1)) for x, y in pts))
    def cr(o, a_, b): return (a_[0]-o[0])*(b[1]-o[1]) - (a_[1]-o[1])*(b[0]-o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cr(lo[-2], lo[-1], p) <= 0: lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cr(up[-2], up[-1], p) <= 0: up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]
masks = []
for side in (-1, 1):
    c_al = side * (gap / 2 + S.SLEEVE_THICKNESS_MM / 2)
    cs = []
    for i in (-1, 1):
        for j in (-1, 1):
            for dd in (S.HOUSING_DOWN_MM, S.FINGERTIP_MM):
                P = K.add(K.add(K.add(flange, along, c_al + i * S.SLEEVE_THICKNESS_MM / 2), across, j * S.SLEEVE_WIDTH_MM / 2), down, dd)
                u, v = proj(P); cs.append((u - x0, v - y0))
    im = Image.new("L", (D.shape[1], D.shape[0]), 0)
    ImageDraw.Draw(im).polygon(hull(cs), fill=255)
    masks.append(np.asarray(im) > 0)
print("side -1 (magenta) and +1 (green) model sleeve x-extents vs the real white runs, by row (full-res px)")
for yy in range(150, 560, 20):
    row = M[yy]
    runs = []
    k = 0
    while k < row.size:
        if row[k]:
            s = k
            while k < row.size and row[k]: k += 1
            if k - s >= 4: runs.append((s + x0, k - 1 + x0))
        k += 1
    mm = []
    for m, nm in zip(masks, ("mag", "grn")):
        xs = np.nonzero(m[yy])[0]
        mm.append(f"{nm} {xs.min() + x0}-{xs.max() + x0}" if xs.size else f"{nm} -")
    print(f"y {yy + y0}: model {', '.join(mm)} | real runs {runs}")
