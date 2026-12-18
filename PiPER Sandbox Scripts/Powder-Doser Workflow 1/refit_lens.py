"""Refit the camera (lens and where it sits) from calibrate.py's card sightings plus tags lying
flat on the table, all at once. This made calibration.json's "refit" on 2026-12-04.

Why: calibrate.py only ever saw its card near the middle of the picture, so the first fit's
distortion terms read tags toward the edges 2-3 mm small. Tags of known size flat on the table
(z = 0) and the box's tags (box on the table) pin the edges down.

Inputs, in session-20261204/fits/:
- cal_poses.json: the arm's joint angles at each of calibrate.py's poses (2026-12-03, run 2);
- cal_corners.json: the tags seen at each pose, with their corners (tag 200 is the card);
- cell_0105utc.jpg: a still of the cell with the table tags and the box in view.

    python refit_lens.py [still.jpg] [--box-z-free]

It starts from calibration.json and writes calibration_refit.json next to it, for you to copy
over calibration.json once the numbers look right. --box-z-free also fits the box's height:
a check, as it should come out near BOX_FLOOR_MM (it was within 1.5 mm).
"""
import argparse
import json
import math
import os

import cv2
import numpy as np

import calibrate as C
import settings as S
import vision as V

HERE = os.path.dirname(os.path.abspath(__file__))
FITS = os.path.join(HERE, "session-20261204", "fits")
TABLE_TAGS = {44: 25.0, 45: 25.0, 39: 25.0, 12: 50.0}  # id: black square's edge (mm), z = 0
CARD = "200"


def flat_tag(x, y, yaw, z, size):
    """A flat tag's four corners (arm frame), in OpenCV's order."""
    h = size / 2
    return np.array([[x + u * math.cos(yaw) - v * math.sin(yaw),
                      y + u * math.sin(yaw) + v * math.cos(yaw), z]
                     for u, v in ((-h, h), (h, h), (h, -h), (-h, -h))])


def least_squares(residual, p, steps, iters=300):
    """Levenberg-Marquardt with a finite-difference Jacobian (steps: one per parameter)."""
    lam, r = 1e-3, residual(p)
    for _ in range(iters):
        J = np.column_stack([(residual(p + np.eye(len(p))[k] * steps[k]) - r) / steps[k]
                             for k in range(len(p))])
        A, g = J.T @ J, J.T @ r
        step = np.linalg.solve(A + lam * np.diag(np.diag(A) + 1e-12), -g)
        r_new = residual(p + step)
        if r_new @ r_new < r @ r:
            p, r, lam = p + step, r_new, lam / 3
            if np.max(np.abs(step / steps)) < 1:
                break
        else:
            lam *= 5
    return p


def rms(r):
    return float(np.sqrt(np.mean(r.reshape(-1, 2) ** 2) * 2)) if len(r) else 0.0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("still", nargs="?", default=os.path.join(FITS, "cell_0105utc.jpg"))
    ap.add_argument("--box-z-free", action="store_true", help="fit the box's height too")
    args = ap.parse_args()

    start = V.Camera.load()
    cal = json.load(open(os.path.join(HERE, S.CALIBRATION_FILE)))
    poses = json.load(open(os.path.join(FITS, "cal_poses.json")))
    corners = json.load(open(os.path.join(FITS, "cal_corners.json")))
    sightings = [(poses[int(n) - 1], np.array(seen[CARD])) for n, seen in corners.items()
                 if CARD in seen]
    flanges = [C.flange_T(q) for q, _ in sightings]
    card_seen = np.concatenate([c for _, c in sightings])
    h = S.CAL_TAG_SIZE_MM / 2
    card = np.array([[-h, h, 0, 1], [h, h, 0, 1], [h, -h, 0, 1], [-h, -h, 0, 1]], float).T
    det = V.detect(cv2.imread(args.still))
    table = [i for i in TABLE_TAGS if i in det]
    box_tags = [i for i in S.BOX_TAGS if i in det]
    cx, cy = start.size[0] / 2, start.size[1] / 2
    print(f"{len(sightings)} card sightings; table tags {table}; box tags {box_tags}")

    # Parameters: camera in the arm frame (6), card on the flange (6), f, k1, k2, then x, y,
    # yaw of each table tag, then the box's x, y, yaw, z.
    def unpack(p):
        return (C.rt_to_T(p[0:3], p[3:6]), C.rt_to_T(p[6:9], p[9:12]), *p[12:15], p[15:])

    def project(cam, f, k1, k2, pts):
        to_cam = np.linalg.inv(cam)
        return C.project((to_cam[:3, :3] @ np.asarray(pts).T).T + to_cam[:3, 3], f, k1, k2, cx, cy)

    def residual(p, parts=False):
        cam, card_T, f, k1, k2, rest = unpack(p)
        to_cam = np.linalg.inv(cam)
        pts = np.concatenate([(to_cam @ F @ card_T @ card)[:3].T for F in flanges])
        r_card = (C.project(pts, f, k1, k2, cx, cy) - card_seen).ravel()
        r_table = [(project(cam, f, k1, k2, flat_tag(*rest[3 * k:3 * k + 3], 0.0, TABLE_TAGS[i]))
                    - det[i]).ravel() for k, i in enumerate(table)]
        bx, by, byaw, bz = rest[3 * len(table):]
        if not args.box_z_free:
            bz = S.BOX_FLOOR_MM
        r_box = []
        for i in box_tags:
            ox, oy, oz = S.BOX_TAGS[i]
            x = bx + ox * math.cos(byaw) - oy * math.sin(byaw)
            y = by + ox * math.sin(byaw) + oy * math.cos(byaw)
            r_box.append((project(cam, f, k1, k2, flat_tag(x, y, byaw, bz + oz, S.BOX_TAG_SIZE_MM))
                          - det[i]).ravel())
        r_table = np.concatenate(r_table) if r_table else np.zeros(0)
        r_box = np.concatenate(r_box) if r_box else np.zeros(0)
        return (r_card, r_table, r_box) if parts else np.concatenate([r_card, r_table, r_box])

    p0 = [*np.concatenate(C.T_to_rt(np.array(cal["cam_in_arm"]))),
          *np.concatenate(C.T_to_rt(np.array(cal["tag_in_flange"][CARD]))),
          cal["K"][0][0], cal["dist"][0], cal["dist"][1]]
    for i in table:  # start each table tag where the starting camera puts it
        T = start.tag_in_arm(det[i], TABLE_TAGS[i])
        p0 += [T[0, 3], T[1, 3], math.atan2(T[1, 0], T[0, 0])]
    box = V.locate(det, S.BOX_TAGS, S.BOX_TAG_SIZE_MM, start)
    p0 += [box.x, box.y, math.radians(box.yaw), box.z]
    steps = np.array([1e-6] * 3 + [1e-3] * 3 + [1e-6] * 3 + [1e-3] * 3 + [1e-2, 1e-6, 1e-6]
                     + [1e-3, 1e-3, 1e-6] * len(table) + [1e-3, 1e-3, 1e-6, 1e-3])
    p0 = np.array(p0, float)

    before = residual(p0, parts=True)
    p = least_squares(residual, p0, steps)
    after = residual(p, parts=True)
    cam, card_T, f, k1, k2, rest = unpack(p)
    for label, (rc, rt, rb) in (("before", before), ("after", after)):
        print(f"{label}: card {rms(rc):.2f} px, table {rms(rt):.2f} px, box {rms(rb):.2f} px")
    print(f"f {f:.1f}, k1 {k1:.4f}, k2 {k2:.4f}; camera at {cam[:3, 3].round(1)} "
          f"(was {np.array(cal['cam_in_arm'])[:3, 3].round(1)})")
    if args.box_z_free:
        print(f"box floor at z {rest[-1]:.1f} mm (settings.BOX_FLOOR_MM = {S.BOX_FLOOR_MM:g})")

    out = dict(cal)
    out["K"] = [[f, 0, cx], [0, f, cy], [0, 0, 1]]
    out["dist"] = [k1, k2, 0, 0, 0]
    out["cam_in_arm"] = cam.round(6).tolist()
    out["tag_in_flange"] = {CARD: card_T.round(6).tolist()}
    path = os.path.join(HERE, "calibration_refit.json")
    json.dump(out, open(path, "w"), indent=1)
    print(f"wrote {path}: copy it over {S.CALIBRATION_FILE} if the numbers look right")


if __name__ == "__main__":
    main()
