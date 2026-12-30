"""Clip 2's planar pose on the plate from one front-camera frame, by SAM 2.1 (box prompt) and a
silhouette fit of the clip's sliced mesh through the calibrated camera (the CPU stand-in for
FoundationPose, which is CUDA-only and non-commercial).

  PART=clip2 python pose_fit.py <frame.jpg> <x1,y1,x2,y2 box prompt in full-frame px> <tag>
  -> docs/pose_fit.json, docs/pose_<tag>.png (SAM mask red, fitted outline green)
"""
import json, sys, os, math, time
import numpy as np
from PIL import Image, ImageDraw
import torch
from scipy.optimize import minimize
from shapely.geometry import Polygon
from shapely.ops import unary_union
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gt

HF = os.environ.get("HF_CACHE")         # None = the default Hugging Face cache
torch.set_num_threads(int(os.environ.get("NT", "2")))


def sam_mask(im, box, pad=40, scale=4):
    from transformers import Sam2Processor, Sam2Model
    rid = "facebook/sam2.1-hiera-tiny"
    proc = Sam2Processor.from_pretrained(rid, cache_dir=HF)
    model = Sam2Model.from_pretrained(rid, cache_dir=HF).eval()
    x0, y0 = int(box[0] - pad), int(box[1] - pad)
    x1, y1 = int(box[2] + pad), int(box[3] + pad)
    crop = im.crop((x0, y0, x1, y1)).resize(((x1 - x0) * scale, (y1 - y0) * scale), Image.LANCZOS)
    b = [(box[0] - x0) * scale, (box[1] - y0) * scale, (box[2] - x0) * scale, (box[3] - y0) * scale]
    t = time.time()
    inp = proc(images=crop, input_boxes=[[b]], return_tensors="pt")
    with torch.no_grad():
        out = model(**inp, multimask_output=False)
    m = proc.post_process_masks(out.pred_masks.cpu(), inp["original_sizes"])[0][0, 0].numpy() > 0
    dt = time.time() - t
    full = np.zeros((im.size[1], im.size[0]), bool)
    small = np.array(Image.fromarray(m).resize((x1 - x0, y1 - y0), Image.NEAREST))
    full[y0:y1, x0:x1] = small
    return full, dt, (x0, y0, x1, y1)


def footprint():
    parts = gt.parts
    v = np.array(parts[os.environ.get("PART", "clip2")]["v"])
    tris = np.array(parts[os.environ.get("PART", "clip2")]["t"])
    polys = [Polygon(v[t][:, :2]) for t in tris if Polygon(v[t][:, :2]).area > 1e-6]
    fp = unary_union(polys).buffer(0.05).buffer(-0.05)
    c = np.array(fp.centroid.coords[0])
    return fp, c


def silhouette(fp, c, X, Y, yaw_deg, W, H, roi):
    """The 10 mm prism's image silhouette (z = 0 and 10 mm outlines, filled) inside roi."""
    a = math.radians(yaw_deg)
    R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    x0, y0, x1, y1 = roi
    img = Image.new("1", (x1 - x0, y1 - y0), 0)
    d = ImageDraw.Draw(img)
    geoms = fp.geoms if hasattr(fp, "geoms") else [fp]
    for z in (0.0, 5.0, 10.0):
        for g in geoms:
            for ring, fill in [(g.exterior, 1)] + [(r, 0) for r in g.interiors]:
                P = (np.array(ring.coords) - c) @ R.T + (X, Y)
                px = [gt.proj(gt.S.plate_to_arm(p[0], p[1], z, gt.S.PLATE_POSE_FITTED), W) for p in P]
                d.polygon([(u - x0, v - y0) for u, v in px], fill=fill)
    return np.array(img)


def fit(mask, roi, W, H, guess_xy, yaws=range(0, 360, 10), span=20, step=2.0):
    fp, c = footprint()
    m = mask[roi[1]:roi[3], roi[0]:roi[2]]
    def cost(p):
        s = silhouette(fp, c, p[0], p[1], p[2], W, H, roi)
        inter, uni = (s & m).sum(), (s | m).sum()
        return 1.0 - inter / max(uni, 1)
    best = (2.0, None)
    for X in np.arange(guess_xy[0] - span, guess_xy[0] + span + 1e-6, step * 2):
        for Y in np.arange(guess_xy[1] - span, guess_xy[1] + span + 1e-6, step * 2):
            for yaw in yaws:
                cc = cost((X, Y, yaw))
                if cc < best[0]:
                    best = (cc, (X, Y, yaw))
    r = minimize(cost, best[1], method="Nelder-Mead", options={"xatol": 0.2, "fatol": 1e-4, "initial_simplex":
                 np.array(best[1]) + np.array([[0, 0, 0], [3, 0, 0], [0, 3, 0], [0, 0, 8]])})
    return r.x, 1.0 - r.fun, fp, c


if __name__ == "__main__":
    f, box, tag = sys.argv[1], [float(v) for v in sys.argv[2].split(",")], sys.argv[3]
    im = Image.open(f).convert("RGB")
    W, H = im.size
    mask, dt, roi = sam_mask(im, box)
    import backproj
    cu, cv = np.argwhere(mask)[:, 1].mean(), np.argwhere(mask)[:, 0].mean()
    guess = backproj.to_plate(cu, cv, W)[:2]
    t = time.time()
    (X, Y, yaw), iou, fp, c = fit(mask, roi, W, H, guess)
    s = silhouette(fp, c, X, Y, yaw, W, H, roi)
    # overlay: SAM mask in red, fitted silhouette outline in green
    crop = np.array(im.crop(roi)).astype(float)
    m = mask[roi[1]:roi[3], roi[0]:roi[2]]
    crop[m] = 0.5 * crop[m] + 0.5 * np.array([255, 0, 0])
    edge = s ^ np.roll(s, 1, 0) | s ^ np.roll(s, 1, 1)
    crop[edge] = [0, 255, 0]
    Image.fromarray(crop.astype(np.uint8)).resize(((roi[2] - roi[0]) * 4, (roi[3] - roi[1]) * 4), Image.NEAREST).save(os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", f"pose_{tag}.png"))
    out = {"frame": os.path.basename(f), "prompt_box": box, "sam_s": round(dt, 1), "mask_px": int(mask.sum()),
           "mask_centroid_on_plate_z5": [round(v, 1) for v in guess], "fit_xy_mm": [round(float(X), 1), round(float(Y), 1)],
           "fit_yaw_deg": round(float(yaw) % 360, 1), "silhouette_iou": round(float(iou), 3), "fit_s": round(time.time() - t, 1),
           "note": "clip centroid in plate mm (fitted camera plate pose); yaw relative to the clip as printed"}
    print(json.dumps(out))
    P = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docs", "pose_fit.json")
    res = json.load(open(P)) if os.path.exists(P) else {}
    res[tag] = out
    json.dump(res, open(P, "w"), indent=1)
