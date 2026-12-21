"""Find the auger in a still by fitting the outline of its black tube and gear, then say where
the holder's tag sits relative to it (the numbers for settings.HOLDER_TAGS).

Why: tags 40 and 41 lie under the auger, so the camera can't see them while the auger is in
the clips. Tag 12 (50 mm, on the table beyond the clamp) finds the holder instead, and this
measures where tag 12 is relative to the auger. Used on 2026-12-04 with mpzy's still of
01:05 UTC (session-20261204/fits/cell_0105utc.jpg) and the auger's axis at the measured
settings.HOLDER_AXIS_HEIGHT_MM. Measure again if tag 12 or the clamp moves. (Run again on
that still, it lands within 1 mm and 0.5 deg of the numbers in settings.py, which came from
the same fit started a little differently.)

How: in a region of the still around the auger, the largest dark blob is the auger (the blue
clips are ignored). The fit moves a model auger (black end, direction, black part's length,
axis level at height z) until the outline the camera would see matches the blob. The
outline's depth depends on the darkness threshold, so the axis height comes from the tape
measure (z), not from the fit. The auger's middle is AUGER_LENGTH_MM / 2 from its black end,
and the holder's x axis points along the auger toward its gear, as settings.GRASP_OFFSET_MM.

    python find_auger.py [still.jpg] [--z MM] [--tag 12]

Prints the fit and the tag's (x, y, z, turn) in the holder's frame, and writes find_auger.jpg:
green is the fitted outline, red the dark blob's edge.
"""
import argparse
import math
import os

import cv2
import numpy as np
from scipy.optimize import minimize

import settings as S
import vision as V

HERE = os.path.dirname(os.path.abspath(__file__))
STILL = os.path.join(HERE, "session-20261204", "fits", "cell_0105utc.jpg")
ROI = (1700, 1520, 2400, 2100)       # x0, y0, x1, y1 (px) around the auger in that still
START_PX = ((128, 115), (365, 330))  # in the ROI: the black end, and where black meets white
DARK_V = 70                          # HSV value below this is "black"
TUBE_R = S.AUGER_TUBE_DIAMETER_MM / 2
GEAR_R = 23.0                        # the gear's outline (46 mm across)
GEAR_FROM_END_MM = (78.0, 88.0)      # where the gear sits, measured from the black end


def masks(image, roi):
    """(auger, care): the largest dark blob in the ROI, and where to compare (not the clips)."""
    x0, y0, x1, y1 = roi
    hsv = cv2.cvtColor(image[y0:y1, x0:x1], cv2.COLOR_BGR2HSV)
    dark = (hsv[..., 2] < DARK_V).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(dark)
    biggest = max(range(1, n), key=lambda k: stats[k, cv2.CC_STAT_AREA])
    auger = cv2.morphologyEx((labels == biggest).astype(np.uint8), cv2.MORPH_CLOSE,
                             np.ones((5, 5), np.uint8))
    blue = (hsv[..., 0] > 95) & (hsv[..., 0] < 130) & (hsv[..., 1] > 120)
    clips = cv2.dilate(blue.astype(np.uint8), np.ones((7, 7), np.uint8))
    return auger, clips == 0


def ring(centre, axis, r, n=48):
    """n points on a circle of radius r around the axis (a unit vector) through centre."""
    a = np.array([0, 0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0, 0])
    e1 = np.cross(axis, a)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(axis, e1)
    t = np.linspace(0, 2 * math.pi, n, endpoint=False)
    return centre + r * (np.outer(np.cos(t), e1) + np.outer(np.sin(t), e2))


def outline(camera, p, z, shape, roi):
    """The model auger's silhouette in the ROI: p = (x, y, yaw, black length) of its black
    end, level at height z."""
    x, y, yaw, black_mm = p
    axis = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    end = np.array([x, y, z])
    mask = np.zeros(shape, np.uint8)
    for s0, s1, r in ((0.0, GEAR_FROM_END_MM[0], TUBE_R), (*GEAR_FROM_END_MM, GEAR_R),
                      (GEAR_FROM_END_MM[1], black_mm, TUBE_R)):
        pts = np.vstack([ring(end + s0 * axis, axis, r), ring(end + s1 * axis, axis, r)])
        px = camera.project(pts) - roi[:2]
        cv2.fillConvexPoly(mask, cv2.convexHull(px.astype(np.float32)).astype(np.int32), 1)
    return mask


def on_plane(camera, u, v, z):
    """The arm-frame point at height z that the camera sees at pixel (u, v)."""
    x, y = cv2.undistortPoints(np.array([[[u, v]]], float), camera.K, camera.dist).reshape(2)
    d = camera.cam_in_arm[:3, :3] @ np.array([x, y, 1.0])
    o = camera.cam_in_arm[:3, 3]
    return o + (z - o[2]) / d[2] * d


def fit(camera, image, z, roi=ROI):
    auger, care = masks(image, roi)
    inside = cv2.distanceTransform(auger, cv2.DIST_L2, 3)
    outside = cv2.distanceTransform(1 - auger, cv2.DIST_L2, 3)

    def cost(p):  # outline pixels where it's light, and blob pixels the outline misses
        m = outline(camera, p, z, auger.shape, roi)
        extra = (m == 1) & (auger == 0) & care
        missed = (m == 0) & (auger == 1) & care
        return float(outside[extra].sum() + inside[missed].sum()
                     + 0.3 * (extra.sum() + missed.sum()))

    (u0, v0), (u1, v1) = START_PX
    a = on_plane(camera, roi[0] + u0, roi[1] + v0, z)
    b = on_plane(camera, roi[0] + u1, roi[1] + v1, z)
    p0 = np.array([a[0], a[1], math.atan2(b[1] - a[1], b[0] - a[0]), math.dist(a[:2], b[:2])])
    simplex = [p0] + [p0 + np.eye(4)[i] * s for i, s in enumerate((4, 4, 0.03, 6))]
    best = minimize(cost, p0, method="Nelder-Mead",
                    options=dict(initial_simplex=simplex, maxiter=3000, xatol=0.01, fatol=0.5))
    return best.x, best.fun, auger


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("still", nargs="?", default=STILL)
    ap.add_argument("--z", type=float, default=S.HOLDER_AXIS_HEIGHT_MM,
                    help="the auger's axis height above the table (mm), from a tape measure")
    ap.add_argument("--tag", type=int, default=12, help="the holder's tag on the table")
    args = ap.parse_args()
    camera = V.Camera.load()
    image = cv2.imread(args.still)
    (x, y, yaw, black_mm), cost, auger = fit(camera, image, args.z)
    print(f"black end at x {x:.1f}, y {y:.1f} (z {args.z:g}), axis yaw {math.degrees(yaw):.2f}, "
          f"black part {black_mm:.1f} mm long, cost {cost:.0f}")

    # The holder's frame: origin at the auger's middle, x along it toward the gear.
    to_gear = yaw + math.pi if GEAR_FROM_END_MM[1] < S.AUGER_LENGTH_MM / 2 else yaw
    middle = np.array([x, y]) + S.AUGER_LENGTH_MM / 2 * np.array([math.cos(yaw), math.sin(yaw)])
    print(f"holder (the auger's middle) at x {middle[0]:.1f}, y {middle[1]:.1f}, "
          f"yaw {math.degrees(to_gear):.1f}")
    det = V.detect(image)
    if args.tag in det:  # the tag lies flat on the table: z = 0
        tag = V.locate(det, {args.tag: (0.0, 0.0, 0.0)}, S.HOLDER_TAG_SIZE_MM, camera, 0.0)
        c, s = math.cos(to_gear), math.sin(to_gear)
        dx, dy = tag.x - middle[0], tag.y - middle[1]
        turn = (tag.yaw - math.degrees(to_gear) + 180) % 360 - 180
        print(f"settings.HOLDER_TAGS: {args.tag}: ({c * dx + s * dy:.1f}, {-s * dx + c * dy:.1f}, "
              f"-HOLDER_AXIS_HEIGHT_MM, {turn:.1f})   (now {S.HOLDER_TAGS.get(args.tag)})")
    else:
        print(f"tag {args.tag} isn't in the still (saw {sorted(det)})")

    x0, y0, x1, y1 = ROI
    view = image[y0:y1, x0:x1].copy()
    kernel = np.ones((3, 3), np.uint8)
    fitted = cv2.morphologyEx(outline(camera, (x, y, yaw, black_mm), args.z, auger.shape, ROI),
                              cv2.MORPH_GRADIENT, kernel)
    seen = cv2.morphologyEx(auger, cv2.MORPH_GRADIENT, kernel)
    view[(seen > 0) & (fitted == 0)] = (0, 0, 255)
    view[fitted > 0] = (0, 255, 0)
    cv2.imwrite(os.path.join(HERE, "find_auger.jpg"), view)


if __name__ == "__main__":
    main()
