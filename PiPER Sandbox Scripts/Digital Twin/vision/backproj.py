"""Pixel in the front camera (any width) -> plate (X, Y) mm on the plane z_mm above the plate,
by solving the calibrated projection (gt.py) for X, Y."""
import os, sys, numpy as np
from scipy.optimize import least_squares
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gt
def to_plate(u, v, W, z_mm=5.0, guess=(150.0, 120.0)):
    f = lambda xy: np.array(gt.proj(gt.S.plate_to_arm(xy[0], xy[1], z_mm, gt.S.PLATE_POSE_FITTED), W)) - (u, v)
    r = least_squares(f, guess)
    return float(r.x[0]), float(r.x[1]), float(np.abs(r.fun).max())
if __name__ == "__main__":
    W = 2304
    b = [711.7, 593.0, 758.3, 613.0]
    print("hand box centre ->", to_plate((b[0]+b[2])/2, (b[1]+b[3])/2, W))
    bc, pts = gt.part_box("clip2", W)
    print("clip2 as printed projects to", [round(x) for x in bc])
