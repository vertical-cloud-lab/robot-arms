"""Full-res front stills: the empty scene vs the arm at a pose. Shows the current crop with the
planned sleeves (at joints q, gap g), the empty crop, and |difference| (gain-matched).
still_diff.py PR_DIR EMPTY CUR OUT q1..q6 gap [x0 y0 x1 y1]"""
import json, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
pr_dir, ref, cur, out = sys.argv[1:5]
q = [float(v) for v in sys.argv[5:11]]; gap = float(sys.argv[11])
box = [int(v) for v in sys.argv[12:16]] if len(sys.argv) > 15 else [950, 850, 1650, 1450]
sys.path.insert(0, pr_dir); sys.path.insert(0, pr_dir + "/../Arm Control")
import pr_settings as S, pr_kin as K, remove_parts as RP
cal = json.load(open(f"{pr_dir}/front_camera_calibration.json"))
E = np.asarray(Image.open(ref).convert("RGB"), dtype=float)
G = np.asarray(Image.open(cur).convert("RGB"), dtype=float)
# gain match on the table, lower right, far from the arm
bg = (slice(2000, 2500), slice(3000, 4200))
gain = np.median(E[bg].reshape(-1, 3), axis=0) / np.maximum(np.median(G[bg].reshape(-1, 3), axis=0), 1)
print("gain", np.round(gain, 3))
G2 = np.clip(G * gain, 0, 255)
D = np.abs(G2 - E).max(axis=2)
Dimg = Image.fromarray(np.clip(D, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5))
sx = E.shape[1] / cal["image_size"][0]
Km = np.array(cal["K"]) * sx; Km[2, 2] = 1
k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0] / p[2], p[1] / p[2]; r2 = x*x + y*y; f = 1 + k1*r2 + k2*r2*r2
    return (Km[0, 0]*x*f + Km[0, 2], Km[1, 1]*y*f + Km[1, 2])
x0, y0, x1, y1 = box; SC = 1
R, flange = RP.UD.fk(q); along, across, down = K.finger_axes(q)
def sleeve_quads(shift=(0.0, 0.0)):
    v = [S.plate_to_arm(shift[0], shift[1], 0)[i] - S.plate_to_arm(0, 0, 0)[i] for i in range(3)]
    out = []
    for side in (-1, 1):
        c_al = side * (gap / 2 + S.SLEEVE_THICKNESS_MM / 2)
        corners = []
        for i in (-1, 1):
            for j in (-1, 1):
                for dd in (S.HOUSING_DOWN_MM, S.FINGERTIP_MM):
                    P = K.add(K.add(K.add(flange, along, c_al + i * S.SLEEVE_THICKNESS_MM / 2), across, j * S.SLEEVE_WIDTH_MM / 2), down, dd)
                    P = [P[0] + v[0], P[1] + v[1], P[2] + v[2]]
                    corners.append(proj(P))
        out.append(corners)
    return out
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
def draw(img, cols=((255, 0, 255), (0, 255, 0)), shift=(0.0, 0.0), width=2):
    d = ImageDraw.Draw(img)
    for quad, col in zip(sleeve_quads(shift), cols):
        h = [((u - x0) * SC, (v - y0) * SC) for u, v in hull(quad)]
        d.line(h + [h[0]], fill=col, width=width)
    return img
def housing(img):
    d = ImageDraw.Draw(img)
    v = json.load(open(f"{pr_dir}/parts_plate.json"))["parts"]["body"]["v"]
    for X, Y, Z in v[::3]:
        u, w = proj(S.plate_to_arm(X, Y, Z)); d.point(((u - x0) * SC, (w - y0) * SC), fill=(0, 255, 255))
cimg = Image.open(cur).convert("RGB").crop(box)
eimg = Image.open(ref).convert("RGB").crop(box)
dimg = Dimg.crop(box).point(lambda t: min(255, t * 3)).convert("RGB")
for im in (cimg, dimg):
    draw(im)
housing(eimg)
W = cimg.width
both = Image.new("RGB", (W * 3, cimg.height)); both.paste(cimg, (0, 0)); both.paste(eimg, (W, 0)); both.paste(dimg, (2 * W, 0))
both.save(out); print("saved", out, both.size)
# pixels per plate mm at the sleeves' middle
mid = np.mean([np.mean(qd, axis=0) for qd in sleeve_quads()], axis=0)
for name, sh in (("plate +X 1 mm", (1, 0)), ("plate +Y 1 mm", (0, 1))):
    m2 = np.mean([np.mean(qd, axis=0) for qd in sleeve_quads(sh)], axis=0)
    print(name, "->", np.round(m2 - mid, 2), "px")
print("model sleeves' middle px", np.round(mid, 1))
np.save(out + ".diff.npy", D[y0:y1, x0:x1].astype(np.float32))
