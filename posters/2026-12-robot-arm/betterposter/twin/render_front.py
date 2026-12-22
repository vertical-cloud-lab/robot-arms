#!/usr/bin/env python3
"""Render the PiPER cell's MuJoCo twin (robot-arms 2600668, "PiPER Sandbox Scripts/Digital Twin")
from mpzy's *fitted* camera (calibration.json at 909e075: K, k1/k2 and cam_in_arm, the camera's
pose in the PiPER base frame), so the render lines up with mpzy's real 4608x2592 stills.

    MUJOCO_GL=egl python3 -P /tmp/work/twin/render_front.py            # v2 (photo layout), full res -> sim_front_v2.png, compare_v2.jpg
    MUJOCO_GL=egl python3 -P /tmp/work/twin/render_front.py --layout doser --out /tmp/work/twin/sim_front.png --compare /tmp/work/twin/compare.jpg --points /tmp/work/twin/points.json   # v1
    MUJOCO_GL=egl python3 -P /tmp/work/twin/render_front.py --width 1152 --out /tmp/work/twin/lo.png

How the camera is placed: T_world_cam = T_world_arm (cell_layout.yaml arm.pose, the twin's own
arm base) @ cam_in_arm (fitted, mm -> m; OpenCV axes -> MuJoCo axes by flipping y and z). The
pinhole render uses the fitted focal length on a canvas a little larger than the photo, then
cv2.remap applies the fitted radial distortion (k1, k2) and crops to the photo's frame.

Writes the clean render (--out), a side-by-side/blend comparison (--compare) and a JSON of
key-point pixels (--points), all in the 4608x2592 frame.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys

import numpy as np

TWIN = "/tmp/twin-src/PiPER Sandbox Scripts/Digital Twin"
CAL = "/tmp/work/twin/calibration_909e075.json"  # git show "909e075:PiPER Sandbox Scripts/Powder-Doser Workflow 1/calibration.json"
PHOTO = "/tmp/work/real/session-20261204_fits_cell_0105utc.jpg"


def project(Pc, f, cx, cy, k1, k2):
    """OpenCV-frame camera points (N,3) -> pixels, pinhole + two radial terms (calibrate.py's model)."""
    x, y = Pc[:, 0] / Pc[:, 2], Pc[:, 1] / Pc[:, 2]
    r2 = x * x + y * y
    dd = 1 + k1 * r2 + k2 * r2 * r2
    return np.column_stack([f * x * dd + cx, f * y * dd + cy])


def undistort_norm(xd, yd, k1, k2, iters=20):
    """Invert x_d = x_u (1 + k1 r_u^2 + k2 r_u^4) by fixed-point iteration (small distortion)."""
    xu, yu = xd.copy(), yd.copy()
    for _ in range(iters):
        r2 = xu * xu + yu * yu
        dd = 1 + k1 * r2 + k2 * r2 * r2
        xu, yu = xd / dd, yd / dd
    return xu, yu


# ---- V2: the cell's contents as mpzy's 2026-12-04 01:05 UTC still shows them -------------------
# All numbers are in the ARM frame (mm, deg; x forward, y left, z up), measured by back-projecting
# hand-read pixels of the photo through the fitted camera onto planes at the stated heights:
#   A1 mini: PEI plate corners at z = 88 (px (1067,1300), (1194,1450), (1572,1367)) -> plate centre
#     ~(357, -276); X gantry toolhead -> column (px (841,783) -> (1417,726) at z = 300) -> printer +x
#     points along arm azimuth ~157 deg (the printer faces roughly toward the camera). Bed fully
#     forward as in cell_layout.yaml (bed_y = -90), so its origin is the plate centre + 90 mm along +y.
#   pink box: rim corners at z = 50-60 (px (561,1406), (822,1333), (894,1483)) -> ~110 x 220 mm,
#     centre ~(567, -465), sides along the arm axes (cell_layout's bin is 220 x 160 x 90).
#   white auger box (box/auger_box.stl): top corners at z = 30 (px (2150,1544), (2278,1542),
#     (3064,1978), (2900,2122)) -> ~70 x 360 mm, centre ~(160, 266), long side at azimuth ~86 deg.
#   test clamp + auger: auger end-face centres at z = 48 (session-20261204: axis 48 mm up) px
#     (1828,1628) plain end and (2294,1989) thread end -> (295, 50) and (303, 301): 251 mm long.
#     Board, clips and gear sizes are rough (settings.py: clips 90-100 and 180-190 mm from the
#     plain end; gear 46 mm).
V2 = dict(drop=("shelf",),
          plate_centre=(357.0, -276.0), printer_x_az=157.0,
          pink_box=dict(centre=(567.0, -460.0), size_xy_arm=(110.0, 220.0), height=55.0),
          tray=dict(centre=(160.0, 266.0), az=86.0, size=(360.0, 70.0, 30.0)),
          auger=dict(plain_end=(295.0, 50.0), thread_end=(303.0, 301.0), axis_z=48.0))


def _arm_to_world_mm(T_world_arm, x, y):
    return (T_world_arm @ np.array([x / 1000, y / 1000, 0, 1.0]))[:2] * 1000


def v2_cell(cfg, extra_drop=()):
    """The standard Cell, no prints, without the shelf; printer and pink bin moved to the photo's
    places; plus the white auger box and the test clamp with its auger as simple shapes."""
    import copy
    from digital_twin.transforms import make_pose, pose_xyz_yaw
    from digital_twin.world.cell import Cell
    from digital_twin.world.objects import _box, pose_from_cfg
    from digital_twin.world.scene import Body, Geom
    c = copy.deepcopy(cfg)
    c.prints = {"prints": []}
    T_wa = pose_from_cfg(c.cell["arm"]["pose"])
    arm_yaw = float(c.cell["arm"]["pose"][3])
    # A1 mini: origin = plate centre - bed_y along the printer's +y.
    pyaw = math.radians(V2["printer_x_az"])
    uy = np.array([-math.sin(pyaw), math.cos(pyaw)])
    o = np.array(V2["plate_centre"]) - c.cell["printer"]["bed_y"] * uy
    c.cell["printer"]["pose"] = [*_arm_to_world_mm(T_wa, *o).round(1).tolist(), 0, V2["printer_x_az"] + arm_yaw]
    # Pink bin: arm x/y sizes -> its own frame at yaw = arm yaw (its x = arm x).
    pb = V2["pink_box"]
    c.cell["box"]["pose"] = [*_arm_to_world_mm(T_wa, *pb["centre"]).round(1).tolist(), 0, arm_yaw]
    c.cell["box"]["outer_size"] = [pb["size_xy_arm"][0], pb["size_xy_arm"][1], pb["height"]]
    cell = Cell(c)
    drop = set(V2["drop"]) | set(extra_drop)
    root = cell.scene.root
    root.children = [b for b in root.children if b.name not in drop]
    cell.scene.tags = [t for t in cell.scene.tags if t.body not in drop]
    # White auger box: a plain block (the real one has wells and tag pockets).
    tr = V2["tray"]
    b = Body("auger_box", pose=T_wa @ pose_xyz_yaw(tr["centre"][0] / 1000, tr["centre"][1] / 1000, 0,
                                                    math.radians(tr["az"])), kind="static")
    L, W, H = tr["size"]
    b.geoms.append(_box("auger_box", (0, 0, H / 2), (L, W, H), "pla", (0.96, 0.96, 0.95, 1), "none"))
    root.add(b)
    # Test clamp: board on the table, two blue clips, the auger (black tube + gear, white thread end).
    a = V2["auger"]
    p0, p1 = np.array(a["plain_end"]), np.array(a["thread_end"])
    Lg = float(np.linalg.norm(p1 - p0))
    az = math.atan2(*(p1 - p0)[::-1])
    mid = (p0 + p1) / 2
    cb = Body("test_clamp", pose=T_wa @ pose_xyz_yaw(mid[0] / 1000, mid[1] / 1000, 0, az), kind="static")
    wood, blue, black, white = (0.80, 0.66, 0.45, 1), (0.10, 0.35, 0.90, 1), (0.08, 0.08, 0.09, 1), (0.95, 0.95, 0.95, 1)
    cb.geoms.append(_box("clamp_board", (0, 0, 10), (290, 110, 20), "plywood", wood, "none"))
    for i, s_ in enumerate((95, 185)):
        cb.geoms.append(_box(f"clamp_clip{i}", (s_ - Lg / 2, 0, 34), (12, 34, 28), "pla", blue, "none"))
    Ry = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float)  # cylinder z -> body x (along the auger)
    z = a["axis_z"] / 1000

    def cyl(name, s0, s1, r, rgba):
        cb.geoms.append(Geom(name, "cylinder", (r / 1000, (s1 - s0) / 2000),
                             make_pose(Ry, ((s0 + s1) / 2000 - Lg / 2000, 0, z)), "pla", rgba, "none"))
    cyl("auger_tube", 0, 150, 12.5, black)
    cyl("auger_gear", 62, 76, 23, black)
    cyl("auger_thread", 150, Lg, 13.5, white)
    root.add(cb)
    return cell


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--width", type=int, default=4608, help="output width (height keeps 16:9)")
    ap.add_argument("--out", default="/tmp/work/twin/sim_front_v2.png")
    ap.add_argument("--compare", default="/tmp/work/twin/compare_v2.jpg")
    ap.add_argument("--points", default="/tmp/work/twin/points_v2.json")
    ap.add_argument("--photo", default=PHOTO)
    ap.add_argument("--cal", default=CAL)
    ap.add_argument("--q", default="0,0,0,0,20,-52",
                    help="arm joints J1..J6, deg. Default: Up_and_Down.py's park (J2=J3=0, J5 tipped "
                         "down ~20, J6=-52); the twin's home is all zeros")
    ap.add_argument("--layout", default="v2", choices=["v2", "doser"],
                    help="v2 (default): the 4 Dec 2026 cell as mpzy's photo shows it (see V2 below); "
                         "doser: the twin's own auger-swap cell, unchanged (the first render, sim_front.png)")
    ap.add_argument("--drop", default="", help="comma-separated cell bodies to leave out (default none)")
    ap.add_argument("--no-distort", action="store_true", help="plain pinhole at the fitted focal length")
    ap.add_argument("--table-arm-mm", default="-615,621,-673,620",
                    help="real table top in the ARM frame, xmin,xmax,ymin,ymax (mm): the photo's table edges "
                         "back-projected onto z=0 through the fitted camera. '' keeps cell_layout's table")
    args = ap.parse_args()

    os.environ.setdefault("MUJOCO_GL", "egl")
    sys.path.insert(0, TWIN)
    import cv2
    import mujoco
    from digital_twin.config import load_config
    from digital_twin.sim import make_sim
    from digital_twin.world.doser_cell import DoserCell

    cal = json.load(open(args.cal))
    W0, H0 = cal["image_size"]
    K = np.array(cal["K"], float)
    f0, cx0, cy0 = K[0, 0], K[0, 2], K[1, 2]
    k1, k2 = (0.0, 0.0) if args.no_distort else tuple(cal["dist"][:2])
    T_arm_cam = np.array(cal["cam_in_arm"], float)
    T_arm_cam[:3, 3] /= 1000.0  # mm -> m

    cfg = load_config()
    drop = tuple(x for x in args.drop.split(",") if x)
    if args.layout == "doser":
        # The twin's auger-swap cell (swap_augers.make_cell), keeping the drop box too.
        factory = lambda c: DoserCell(c, drop=drop)  # noqa: E731
    else:
        factory = lambda c: v2_cell(c, drop)  # noqa: E731
    sim = make_sim(cfg, "mujoco", quiet=True, cell_factory=factory)
    e, cell = sim.engine, sim.cell
    m, d = e.m, e.d
    q = np.radians([float(v) for v in args.q.split(",")])
    e.set_arm_q(q)

    # Camera pose in the world, from the arm base.
    T_world_arm = np.asarray(cell.arm_pose, float)

    # Table top re-sized/re-centred to the photo's edges (arm frame -> world); legs follow.
    if args.table_arm_mm:
        x0, x1, y0, y1 = (float(v) / 1000 for v in args.table_arm_mm.split(","))
        C = np.array([[x, y, 0, 1] for x in (x0, x1) for y in (y0, y1)]) @ T_world_arm.T
        lo, hi = C[:, :2].min(0), C[:, :2].max(0)
        gt = m.geom("table_top").id
        assert m.body_parentid[m.geom_bodyid[gt]] == 0 and np.allclose(d.xpos[m.geom_bodyid[gt]], 0)
        m.geom_pos[gt][:2] = (lo + hi) / 2
        m.geom_size[gt][:2] = (hi - lo) / 2
        for i in range(4):
            g = m.geom(f"table_leg{i}").id
            sx, sy = np.sign(m.geom_pos[g][:2])
            m.geom_pos[g][:2] = [(hi[0] - 0.05) if sx > 0 else (lo[0] + 0.05), (hi[1] - 0.05) if sy > 0 else (lo[1] + 0.05)]
        m.geom_rbound[gt] = float(np.linalg.norm(m.geom_size[gt]))
    T_wc = T_world_arm @ T_arm_cam                     # OpenCV camera frame -> world
    R_mj = T_wc[:3, :3] @ np.diag([1.0, -1.0, -1.0])   # MuJoCo camera: x right, y up, looks along -z
    cid = m.camera("mpzy").id
    assert m.cam_bodyid[cid] == 0, "mpzy is expected to be a world camera"
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, R_mj.ravel())
    m.cam_pos[cid] = T_wc[:3, 3]
    m.cam_quat[cid] = quat

    # Output frame (scaled photo frame) and the pinhole canvas that covers it once distorted.
    s = args.width / W0
    W, H = args.width, int(round(H0 * s))
    f, cx, cy = f0 * s, cx0 * s, cy0 * s
    uu, vv = np.meshgrid(np.arange(W, dtype=np.float64), np.arange(H, dtype=np.float64))
    xu, yu = undistort_norm((uu - cx) / f, (vv - cy) / f, k1, k2)
    half_w = int(math.ceil(max(np.abs(xu).max() * f, cx, W - cx))) + 2
    half_h = int(math.ceil(max(np.abs(yu).max() * f, cy, H - cy))) + 2
    Wr, Hr = 2 * half_w, 2 * half_h
    m.cam_fovy[cid] = math.degrees(2 * math.atan(half_h / f))
    m.vis.global_.offwidth = max(int(m.vis.global_.offwidth), Wr)
    m.vis.global_.offheight = max(int(m.vis.global_.offheight), Hr)
    mujoco.mj_forward(m, d)

    renderer = mujoco.Renderer(m, Hr, Wr)
    renderer.update_scene(d, camera="mpzy")
    pin = renderer.render()  # (Hr, Wr, 3) RGB, principal point at the canvas centre
    renderer.close()
    map_x = (xu * f + half_w - 0.5).astype(np.float32)
    map_y = (yu * f + half_h - 0.5).astype(np.float32)
    img = cv2.remap(pin, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    cv2.imwrite(args.out, cv2.cvtColor(img, cv2.COLOR_RGB2BGR))

    # Key points (world) -> pixels in the full 4608x2592 frame, through the fitted model.
    T_cw = np.linalg.inv(T_wc)

    def px(p_world):
        pc = (T_cw @ np.append(p_world, 1.0))[:3]
        return project(pc[None], f0, cx0, cy0, *cal["dist"][:2])[0].round(1).tolist()

    def body_point(body, local=(0, 0, 0)):
        return (e.body_pose(body) @ np.append(np.asarray(local, float), 1.0))[:3]

    names = [m.body(i).name for i in range(m.nbody)]
    pts = {"arm_base_origin": px(T_world_arm[:3, 3])}
    # Wrist camera(s): every non-world camera mounted on the arm.
    for c in range(m.ncam):
        if m.cam_bodyid[c] != 0:
            pts[f"camera_{m.camera(c).name}"] = px(d.cam_xpos[c])
    for b in ("link6", "flange", "link5"):
        if b in names:
            pts[f"{b}_origin"] = px(body_point(b))
    # Printer: highest point of any geom on the printer's bodies (the top of its Z column).
    pbodies = [i for i, n in enumerate(names) if n.startswith("printer") or n in ("column", "x_arm", "toolhead")]
    best = None
    for g in range(m.ngeom):
        if m.geom_bodyid[g] in pbodies and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX:
            R = d.geom_xmat[g].reshape(3, 3)
            hs = m.geom_size[g]
            corners = [d.geom_xpos[g] + R @ (hs * np.array(sg)) for sg in np.array(np.meshgrid([-1, 1], [-1, 1], [-1, 1])).T.reshape(-1, 3)]
            top = max(corners, key=lambda p: p[2])
            if best is None or top[2] > best[1][2]:
                best = (m.geom(g).name, top, np.mean([c for c in corners if abs(c[2] - top[2]) < 1e-6], 0))
    if best:
        pts["printer_top"] = {"geom": best[0], "world_m": best[2].round(4).tolist(), "px": px(best[2])}
    camera = {
        "cam_world_m": T_wc[:3, 3].round(4).tolist(),
        "cam_in_arm_mm": (T_arm_cam[:3, 3] * 1000).round(1).tolist(),
        "arm_pose_world": cfg.cell["arm"]["pose"],
        "f_px_full": f0, "fovy_deg_photo": math.degrees(2 * math.atan(cy0 / f0)),
        "fovy_deg_canvas": float(m.cam_fovy[cid]), "canvas": [Wr, Hr], "k1k2": [k1, k2],
        "optical_axis_world": T_wc[:3, 2].round(4).tolist(), "q_deg": [float(v) for v in args.q.split(",")],
    }
    json.dump({"camera": camera, "points_px_4608x2592": pts, "bodies": names}, open(args.points, "w"), indent=1)
    print(json.dumps({"camera": camera, "points": pts}, indent=1))

    # Comparison: photo | render, 50% blend | render edges on the photo.
    photo = cv2.imread(args.photo)
    cw, ch = 1600, 900
    P = cv2.resize(photo, (cw, ch), interpolation=cv2.INTER_AREA)
    R_ = cv2.resize(cv2.cvtColor(img, cv2.COLOR_RGB2BGR), (cw, ch), interpolation=cv2.INTER_AREA)
    blend = cv2.addWeighted(P, 0.5, R_, 0.5, 0)
    edges = cv2.Canny(cv2.cvtColor(R_, cv2.COLOR_BGR2GRAY), 40, 120)
    ov = P.copy()
    ov[edges > 0] = (0, 255, 255)
    sc = cw / W0
    for name, col in (("arm_base_origin", (0, 0, 255)), ("printer_top", (255, 0, 255))):
        p = pts.get(name)
        p = p["px"] if isinstance(p, dict) else p
        if p:
            for im in (blend, ov):
                cv2.drawMarker(im, (int(p[0] * sc), int(p[1] * sc)), col, cv2.MARKER_CROSS, 24, 2)
    for k, v in pts.items():
        if k.startswith("camera_"):
            for im in (blend, ov):
                cv2.drawMarker(im, (int(v[0] * sc), int(v[1] * sc)), (255, 128, 0), cv2.MARKER_TILTED_CROSS, 20, 2)
    lab = [(P, "mpzy photo 2026-12-04 01:05 UTC"), (R_, "MuJoCo twin, fitted camera"),
           (blend, "50% blend (+ = twin's projected points)"), (ov, "twin edges (yellow) on the photo")]
    for im, t in lab:
        cv2.putText(im, t, (16, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 0, 0), 5, cv2.LINE_AA)
        cv2.putText(im, t, (16, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 255, 255), 2, cv2.LINE_AA)
    grid = np.vstack([np.hstack([P, R_]), np.hstack([blend, ov])])
    cv2.imwrite(args.compare, grid, [cv2.IMWRITE_JPEG_QUALITY, 88])
    print("wrote", args.out, img.shape, "and", args.compare)


if __name__ == "__main__":
    main()
