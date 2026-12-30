"""Fit where the housing went: the change between a still from before (housing at its sliced
pose, arm parked) and one from now (arm parked) should be the original projection XOR the new
one. Model: yaw theta about its centroid, then a plate XY shift. Front camera calibration with
the plate where the camera measured it (PLATE_POSE_FITTED).
    fit_moved.py PR_DIR BEFORE NOW OUT_PREFIX"""
import json, sys
import numpy as np
from PIL import Image, ImageFilter
pr_dir, before, now, out = sys.argv[1:5]
sys.path.insert(0, pr_dir); sys.path.insert(0, pr_dir + "/../Arm Control")
import pr_settings as S
cal = json.load(open(f"{pr_dir}/front_camera_calibration.json"))
E = np.asarray(Image.open(before).convert("RGB"), dtype=float)
G = np.asarray(Image.open(now).convert("RGB"), dtype=float)
H, W = G.shape[:2]
bg = (slice(2000, 2500), slice(3000, 4200))
gain = np.median(E[bg].reshape(-1, 3), axis=0) / np.maximum(np.median(G[bg].reshape(-1, 3), axis=0), 1)
D = np.abs(np.clip(G * gain, 0, 255) - E).max(axis=2)
Km = np.array(cal["K"]) * (W / cal["image_size"][0]); Km[2, 2] = 1
k1, k2 = cal["dist"][:2]
T = np.linalg.inv(np.array(cal["cam_in_arm"]))
ref = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
A = np.array([S.plate_to_arm(*p, pose=S.PLATE_POSE_FITTED) for p in ref])
o, ex, ey, ez = A[0], A[1] - A[0], A[2] - A[0], A[3] - A[0]
def p2a(P): return o + P[:, :1] * ex + P[:, 1:2] * ey + P[:, 2:3] * ez
def proj(Parm):
    Ph = np.c_[Parm, np.ones(len(Parm))] @ T.T
    x, y = Ph[:, 0] / Ph[:, 2], Ph[:, 1] / Ph[:, 2]
    r2 = x * x + y * y; f = 1 + k1 * r2 + k2 * r2 * r2
    return np.c_[Km[0, 0] * x * f + Km[0, 2], Km[1, 1] * y * f + Km[1, 2]]
d = json.load(open(f"{pr_dir}/parts_plate.json"))["parts"]
def sample(part, per_mm2=1.0, seed=1):
    V = np.array(d[part]["v"], float); F = np.array(d[part]["t"], int)
    a, b, cc = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    area = 0.5 * np.linalg.norm(np.cross(b - a, cc - a), axis=1)
    n = np.maximum(1, np.round(area * per_mm2).astype(int))
    rng = np.random.default_rng(seed)
    idx = np.repeat(np.arange(len(F)), n)
    u, v = rng.random(len(idx)), rng.random(len(idx))
    fl = u + v > 1; u[fl], v[fl] = 1 - u[fl], 1 - v[fl]
    return a[idx] + u[:, None] * (b[idx] - a[idx]) + v[:, None] * (cc[idx] - a[idx])
body = sample("body")
cx, cy = body[:, 0].mean(), body[:, 1].mean()
DS = 4; h4, w4 = H // DS, W // DS
def mask_of(P):
    uv = proj(p2a(P)) / DS
    u = np.round(uv[:, 0]).astype(int); v = np.round(uv[:, 1]).astype(int)
    ok = (u >= 0) & (u < w4) & (v >= 0) & (v < h4)
    M = np.zeros((h4, w4), bool); M[v[ok], u[ok]] = True
    return np.asarray(Image.fromarray((M * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
def posed(theta, tx, ty):
    t = np.radians(theta); R = np.array([[np.cos(t), -np.sin(t)], [np.sin(t), np.cos(t)]])
    P = body.copy(); P[:, :2] = (P[:, :2] - [cx, cy]) @ R.T + [cx + tx, cy + ty]
    return P
Ds = np.asarray(Image.fromarray(np.clip(D, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(2)), dtype=float)
D4 = np.asarray(Image.fromarray(Ds.astype(np.uint8)).resize((w4, h4), Image.BOX), dtype=float)
M0 = mask_of(body)
vv, uu = np.nonzero(M0); pad = 70
roi = np.zeros_like(M0); roi[max(vv.min() - pad, 0):vv.max() + pad, max(uu.min() - pad, 0):uu.max() + pad] = True
CH = (D4 > 30) & roi
CH = np.asarray(Image.fromarray((CH * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))) > 0
print(f"changed px (1/4 res, in ROI): {CH.sum()}, original projection px {M0.sum()}")
def score(th, tx, ty):
    Mp = (M0 ^ mask_of(posed(th, tx, ty))) & roi
    return (Mp & CH).sum() / max((Mp | CH).sum(), 1)
best = (0.0, 0.0, 0.0, 0.0)
for th in np.arange(-60, 61, 5.0):
    for tx in np.arange(-30, 31, 5.0):
        for ty in np.arange(-30, 31, 5.0):
            sc = score(th, tx, ty)
            if sc > best[0]: best = (sc, th, tx, ty)
print("coarse best IoU %.3f at theta %.0f, shift (%.0f, %.0f)" % best)
_, th0, tx0, ty0 = best
for th in np.arange(th0 - 5, th0 + 5.1, 1.0):
    for tx in np.arange(tx0 - 5, tx0 + 5.1, 1.0):
        for ty in np.arange(ty0 - 5, ty0 + 5.1, 1.0):
            sc = score(th, tx, ty)
            if sc > best[0]: best = (sc, th, tx, ty)
print("fine best IoU %.3f at theta %.0f, shift (%.0f, %.0f)" % best)
_, th, tx, ty = best
# second-best distinct solutions, to see if the fit is ambiguous
alts = []
for th2 in np.arange(-60, 61, 5.0):
    for tx2 in np.arange(-30, 31, 5.0):
        for ty2 in np.arange(-30, 31, 5.0):
            if abs(th2 - th) < 10 and abs(tx2 - tx) < 8 and abs(ty2 - ty) < 8: continue
            alts.append((score(th2, tx2, ty2), th2, tx2, ty2))
alts.sort(reverse=True)
print("next best (elsewhere):", [tuple(round(float(x), 3) for x in a) for a in alts[:3]])
json.dump({"theta_deg": float(th), "tx": float(tx), "ty": float(ty), "pivot": [float(cx), float(cy)],
           "iou": float(best[0])}, open(out + "_fit.json", "w"), indent=1)
Mf = mask_of(posed(th, tx, ty))
g4 = np.asarray(Image.fromarray(G.mean(axis=2).astype(np.uint8)).resize((w4, h4), Image.BOX), dtype=float)
rgb = np.repeat((g4 * 0.6).astype(np.uint8)[..., None], 3, axis=2)
rgb[CH] = [255, 255, 255]
rgb[M0 & ~Mf, 0] = 255
rgb[Mf, 1] = 255
vv, uu = np.nonzero(roi)
Image.fromarray(rgb[vv.min():vv.max(), uu.min():uu.max()]).resize(((uu.max() - uu.min()) * 3, (vv.max() - vv.min()) * 3), Image.NEAREST).save(out + "_fit.png")
print("saved", out + "_fit.png")
