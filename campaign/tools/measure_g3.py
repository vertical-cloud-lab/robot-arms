"""Gate-3 alignment: real finger midline (outer edges, from |still - empty|) vs the model's, per row.
measure_g3.py PR_DIR STILL EMPTY q1..q6 gap [--fitted]  (prints the offset in px and plate mm)"""
import json, sys
import numpy as np
from PIL import Image, ImageFilter
pr_dir, still, empty = sys.argv[1:4]
q = [float(v) for v in sys.argv[4:10]]; gap = float(sys.argv[10])
sys.path.insert(0, pr_dir); sys.path.insert(0, pr_dir + "/../Arm Control")
import pr_settings as S, pr_kin as K, remove_parts as RP
cal = json.load(open(f"{pr_dir}/front_camera_calibration.json"))
G = np.asarray(Image.open(still).convert("RGB"), dtype=float)
E = np.asarray(Image.open(empty).convert("RGB"), dtype=float)
bg = (slice(2000, 2500), slice(3000, 4200))
gain = np.median(E[bg].reshape(-1, 3), axis=0) / np.maximum(np.median(G[bg].reshape(-1, 3), axis=0), 1)
D = np.abs(np.clip(G * gain, 0, 255) - E).max(axis=2)
Ds = np.asarray(Image.fromarray(np.clip(D, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)), dtype=float)
M = np.asarray(Image.fromarray(((Ds > 35) * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(5)).filter(ImageFilter.MaxFilter(5))) > 0
Km = np.array(cal["K"]) * (G.shape[1] / cal["image_size"][0]); Km[2, 2] = 1
k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P):
    p = T @ np.array([*P, 1.0]); x, y = p[0] / p[2], p[1] / p[2]; r2 = x*x + y*y; f = 1 + k1*r2 + k2*r2*r2
    return (Km[0, 0]*x*f + Km[0, 2], Km[1, 1]*y*f + Km[1, 2])
R, flange = RP.UD.fk(q); along, across, down = K.finger_axes(q)
def corners(side, shift=(0, 0, 0)):
    c_al = side * (gap / 2 + S.SLEEVE_THICKNESS_MM / 2); out = []
    for i in (-1, 1):
        for j in (-1, 1):
            for dd in (S.HOUSING_DOWN_MM, S.FINGERTIP_MM):
                P = K.add(K.add(K.add(flange, along, c_al + i * 4.0), across, j * 14.0), down, dd)
                out.append(proj([P[0] + shift[0], P[1] + shift[1], P[2] + shift[2]]))
    return np.array(out)
cl, cr = corners(1), corners(-1)   # +along (image-left), -along (image-right)
if cl[:, 0].mean() > cr[:, 0].mean():
    cl, cr = cr, cl
ytop = int(max(cl[:, 1].min(), cr[:, 1].min())); ybot = int(min(cl[:, 1].max(), cr[:, 1].max()))
y0, y1 = ytop + 5, ytop + int(0.65 * (ybot - ytop))
mid_model = (cl[:, 0].mean() + cr[:, 0].mean()) / 2
w = cr[:, 0].max() - cl[:, 0].min()
xs_lo, xs_hi = int(cl[:, 0].min() - 0.9 * w), int(cr[:, 0].max() + 0.9 * w)
o0 = S.plate_to_arm(0, 0, 0)
vx = [a - b for a, b in zip(S.plate_to_arm(1, 0, 0), o0)]; vy = [a - b for a, b in zip(S.plate_to_arm(0, 1, 0), o0)]
jx = (corners(1, vx)[:, 0].mean() + corners(-1, vx)[:, 0].mean()) / 2 - (cl[:, 0].mean() + cr[:, 0].mean()) / 2
jy = (corners(1, vy)[:, 0].mean() + corners(-1, vy)[:, 0].mean()) / 2 - (cl[:, 0].mean() + cr[:, 0].mean()) / 2
rows = []
for y in range(y0, y1, 4):
    row = M[y, xs_lo:xs_hi]
    idx = np.nonzero(row)[0]
    if idx.size < 10:
        continue
    left, right = idx.min() + xs_lo, idx.max() + xs_lo
    # both outer edges must be on their own side of the model midline, the fingers' width apart or so
    if left > mid_model - 0.25 * w or right < mid_model + 0.25 * w:
        continue
    rows.append((y, left, right, (left + right) / 2))
rows = np.array(rows)
print(f"rows {y0}-{y1}: {len(rows)} used; model sleeves x {cl[:, 0].min():.0f}-{cl[:, 0].max():.0f} and {cr[:, 0].min():.0f}-{cr[:, 0].max():.0f}, model midline {mid_model:.1f}")
print(f"px per plate mm: X {jx:+.2f}, Y {jy:+.2f}")
if len(rows):
    mids = rows[:, 3]
    off = np.median(mids) - mid_model
    print("real outer edges (median): left", int(np.median(rows[:, 1])), "right", int(np.median(rows[:, 2])),
          f"| real midline median {np.median(mids):.1f} (IQR {np.percentile(mids, 25):.1f}-{np.percentile(mids, 75):.1f})")
    print(f"OFFSET {off:+.1f} px = {off / jx:+.1f} mm plate X (if all X) relative to the drawn (commanded) pose")
    for y, l, r_, m in rows[::max(1, len(rows) // 8)]:
        print(f"  y {int(y)}: left {int(l)} right {int(r_)} mid {m:.1f}")
