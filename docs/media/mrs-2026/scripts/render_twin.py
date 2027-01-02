"""Render the Digital Twin's views of run 3 (#54) for video frames [k0, k1).
Video frame k is at t_video = T0 + k / FPS; the arm pose is the 50 Hz joint log at
wall time v0 + LAG + t_video (v0 = the recording's start file, LAG = 0.505 s, from
cross-correlating the video's motion with the logged joint speed)."""
import sys, os, csv, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import twin_scene as ts
from PIL import Image

T0, FPS, N, LAG = 6.4, 30, 1170, 0.505
V0 = 1793336077.595767217
k0, k1 = int(sys.argv[1]), int(sys.argv[2])
out, trace = sys.argv[3], sys.argv[4]   # frame folder; run 3's trace.csv
rows = list(csv.DictReader(open(trace)))
t = np.array([float(r["t_unix"]) for r in rows]) - V0
Q = np.array([[float(r[f"j{i}"]) for i in range(1, 7)] for r in rows])
cfg, cell, eng = ts.build(sign=1)
base = eng.d.xpos[eng.m.body("piper_base").id].copy()
for k in range(k0, min(k1, N)):
    tv = T0 + k / FPS
    q = [np.interp(tv + LAG, t, Q[:, j]) for j in range(6)]
    ts.set_pose(eng, q)
    cam = eng.free_camera(lookat=base + np.array([0.0, 0.03, 0.215]), distance=0.70, azimuth=152, elevation=-15)
    Image.fromarray(eng.render(cam, 924, 520)).save(f"{out}/twin_{k:05d}.jpg", quality=93)
    Image.fromarray(eng.render("hq", 651, 488)).save(f"{out}/hq_{k:05d}.jpg", quality=93)
    Image.fromarray(eng.render("cm3w", 868, 488)).save(f"{out}/wide_{k:05d}.jpg", quality=93)
print("done", k0, k1)
