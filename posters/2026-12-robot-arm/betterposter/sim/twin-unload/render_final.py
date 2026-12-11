#!/usr/bin/env python3
"""Final stills: the action figure lifted off the A1 mini's plate (clear-bed run), no overlays.
    MUJOCO_GL=egl python /tmp/twinrender/render_unload.py --sim     # once (about 70 s)
    MUJOCO_GL=egl python /tmp/twinrender/render_final.py [--notags] [heights_mm ...]
"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import render_unload as ru

SIZE = (2400, 1600)
VIEWS = {
    # Front-left, tight: printer, gripper holding the figure over the plate, shelf in front.
    "close": dict(lookat=[-0.235, 0.11, 0.21], distance=0.95, azimuth=58, elevation=-18, size=SIZE, fovy=35),
    # From the front: the whole arm, the printer, the shelf and the pink box.
    "wide": dict(lookat=[-0.075, 0.07, 0.175], distance=1.22, azimuth=85, elevation=-20, size=SIZE, fovy=35),
}
args = sys.argv[1:]
tags = "--notags" not in args
heights = [float(x) for x in args if not x.startswith("--")] or [30, 45, 60]
ru.OUT = os.path.join(ru.HERE, "out", "final")
S = np.load(ru.STATES)
idx = np.flatnonzero(S["labels"] == "action_figure: lift")
z = (S["fig_z"][idx] - S["fig_z"][idx[0]]) * 1000
picks = [(f"lift{int(h)}mm", int(idx[np.argmin(abs(z - h))])) for h in heights]
t0 = time.time()
ru.render_set(VIEWS, picks, ss=2, tags=tags)
print(f"render wall time {time.time() - t0:.0f} s")
