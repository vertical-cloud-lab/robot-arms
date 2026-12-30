"""Ground truth for the front-camera stills: project the sliced meshes with the camera calibration."""
import json, sys, math
import numpy as np
from PIL import Image, ImageDraw
import os
HERE = os.path.dirname(os.path.abspath(__file__))
COP = os.path.join(HERE, "..", "clips_off_plate")
sys.path.insert(0, os.path.join(COP, "vendor"))
import pr_settings as S   # Print Removal's plate geometry (PLATE_POSE_FITTED: the plate as the camera sees it)
# mpzy's front camera calibration, from Print Removal on claude/issue-119-20261230-1814 (f189eae)
cal = json.load(open(os.path.join(HERE, "front_camera_calibration.json")))
parts = json.load(open(os.path.join(COP, "clips_plate.json")))["parts"]
K0 = np.array(cal["K"]); k1, k2 = cal["dist"][:2]
A2C = np.linalg.inv(np.array(cal["cam_in_arm"]))
def proj(P, W):
    s = W / cal["image_size"][0]
    p = A2C @ np.array([*P, 1.0]); x, y = p[0] / p[2], p[1] / p[2]; r2 = x*x + y*y; f = 1 + k1*r2 + k2*r2*r2
    return (s * (K0[0, 0]*x*f + K0[0, 2]), s * (K0[1, 1]*y*f + K0[1, 2]))
def part_box(name, W, pose=S.PLATE_POSE_FITTED, dxy=(0, 0)):
    v = np.array(parts[name]["v"])[::2]
    pts = np.array([proj(S.plate_to_arm(p[0] + dxy[0], p[1] + dxy[1], p[2], pose), W) for p in v])
    return [float(pts[:, 0].min()), float(pts[:, 1].min()), float(pts[:, 0].max()), float(pts[:, 1].max())], pts
if __name__ == "__main__":
    f = sys.argv[1]
    im = Image.open(f).convert("RGB"); W = im.size[0]
    d = ImageDraw.Draw(im)
    out = {}
    for name, col in (("clip1", (255, 0, 255)), ("clip2", (255, 255, 0))):
        b, pts = part_box(name, W)
        out[name] = b
        d.rectangle(b, outline=col, width=2)
    print(json.dumps(out))
    im.crop((int(out["clip1"][0]) - 250, int(out["clip1"][1]) - 200, int(out["clip1"][2]) + 250, int(out["clip1"][3]) + 150)).save(sys.argv[2])
