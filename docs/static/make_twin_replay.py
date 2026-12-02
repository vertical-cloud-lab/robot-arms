#!/usr/bin/env python3
"""The tape pick beside its digital twin: one real run, the twin replaying its joint log from the
real camera's fitted pose, and the joint angles underneath.

    python make_twin_replay.py SRC_DIR OUT.mp4 [--speed 4] [--fps 30] [--jobs 4]

SRC_DIR holds the sources, fetched by make_media.py:
  tape_pick.mp4          YouTube M5MEyZLKfgI: test 2, run 4 (16 Oct 2026), 916x720 at 14 fps. Its label
                         reads seconds since the run's first camera frame, which is t0 below.
  run4_trace.csv         robot-arms e258e11 docs/issue-19/test2-2026-10-16-seek/: joint angles at 100 Hz
  run4_vision.csv        same folder: one row per camera frame (t0 = its first row)
  camera_refit.json      robot-arms e258e11 docs/issue-19/test1-2026-10-16-shelf-to-start/: the side camera
                         fitted against the arm on the same day (pinhole + k1, 2304x1296, arm base frame, mm)
  twin/                  robot-arms 2600668 "PiPER Sandbox Scripts/Digital Twin" (PR #77)

The real clip is the 1152x648 camera stream cropped to x 130-690, y 160-600 (make_gif_test2.py),
scaled to 916x720. The twin is rendered at the camera's fitted focal length, distorted with the
fitted k1, and cropped the same way, so the two panels show the same view. Needs mujoco (EGL or
OSMesa), numpy, opencv, matplotlib, Pillow and ffmpeg.
"""
import argparse
import csv
import json
import math
import os
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

CROP = (130, 160, 690, 600)        # of the 1152x648 stream
TOPCUT, BOTCUT = 95, 675           # rows of the 916x720 clip kept: its own captions sit outside them
SHELF = dict(centre=(-180, 300), yaw=18.0, size=(550, 300), top=60.0, foot=(30, 30))  # arm frame, mm (estimated)
ROLL = dict(r_out=24.5, r_core=16.0, half_w=9.5)  # green electrical tape, mm (radius from #20's camera fit)
TCP_MM = 146.5                     # roll centre from the flange along the tool axis (tip 150 mm, held 3.5 mm up)
OUT_W, OUT_H = 1280, 720
PANEL_W, PANEL_H = 632, 400        # each video panel (916x580 after the caption cut, scaled)
HEAD = 30


def load(src):
    src = Path(src)
    cam = json.load(open(src / "camera_refit.json"))
    tr = list(csv.DictReader(open(src / "run4_trace.csv")))
    vis = list(csv.DictReader(open(src / "run4_vision.csv")))
    T = np.array([float(r["t"]) for r in tr])
    Q = np.array([[float(r[f"j{i}"]) for i in range(1, 7)] for r in tr])
    G = np.array([float(r["grip_mm"]) for r in tr])
    ph = [r["phase"] for r in tr]
    return cam, T, Q, G, ph, float(vis[0]["t"])


def build_twin(src, cam, W, H):
    """The PR #77 cell with only what stood there on 16 Oct: table, arm, the black shelf, the roll."""
    twin = str(Path(src) / "twin")
    sys.path.insert(0, twin)
    os.environ.setdefault("MUJOCO_GL", "egl")
    import cv2
    from digital_twin.config import load_config
    from digital_twin.world.cell import Cell
    from digital_twin.world.scene import Body, Camera, Geom, Joint
    from digital_twin.engines import make_engine
    from digital_twin.transforms import make_pose

    cfg = load_config(os.path.join(twin, "config"))
    cfg.prints["prints"] = []
    cfg.cell["table"]["size"] = [2600, 2200, 19]   # past the camera's view, so no table edge shows
    cell = Cell(cfg)
    keep = {"table", "world"}
    robot = {b.name for b, _ in cell.scene.root.walk() if getattr(b, "kind", "") == "robot"}
    for b, _ in cell.scene.root.walk():
        if b.name in robot or b.name in keep:
            continue
        for g in b.geoms:
            g.rgba = (0, 0, 0, 0)
    for b, _ in cell.scene.root.walk():      # AprilTag tiles and anything else that came later
        for g in b.geoms:
            if b.name == "table" and not (g.name.startswith("table_top") or g.name.startswith("table_leg")):
                g.rgba = (0, 0, 0, 0)
            if g.name.startswith("tag_"):
                g.rgba = (0, 0, 0, 0)
    # The real fingers travel along the flange's x (the twin's slide along y): hide the twin's and
    # add copies turned 90 deg, moved every frame from the logged gripper opening (as in robot-arms
    # docs/media/mrs-2026/scripts/twin_scene.py).
    for b, _ in cell.scene.root.walk():
        if b.name in ("finger1", "finger2"):
            for g in b.geoms:
                g.rgba = (0, 0, 0, 0)
    link6 = cell.scene.root.find("link6")
    Rz = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
    for k in ("finger1", "finger2"):
        link6.geoms.append(Geom(f"vis_{k}", "mesh", (), make_pose(Rz, (0, 0, 0)), "pla", (0.16, 0.16, 0.18, 1),
                                "none", mesh_file=os.path.join(twin, "assets/piper", f"{k}.stl")))
    # Arm frame -> world (cell_layout.yaml: arm pose [x, y, z, yaw])
    ax, ay, az, ayaw = cfg.cell["arm"]["pose"]
    c, s = math.cos(math.radians(ayaw)), math.sin(math.radians(ayaw))
    Rarm = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
    parm = np.array([ax, ay, az], float)

    def arm_to_world(R=None, p=(0, 0, 0)):
        T = np.eye(4)
        T[:3, :3] = Rarm @ (np.eye(3) if R is None else R)
        T[:3, 3] = (Rarm @ np.asarray(p, float) + parm) / 1000.0
        return T

    # The shelf on 16 Oct: a black plate on four feet, its top 60 mm up (#20's camera fit). Its
    # footprint is estimated from the view; the twin's own shelf is where it stood in November.
    sc, sy = SHELF["centre"], math.radians(SHELF["yaw"])
    Rs = np.array([[math.cos(sy), -math.sin(sy), 0], [math.sin(sy), math.cos(sy), 0], [0, 0, 1.0]])
    w, d = SHELF["size"]
    top = SHELF["top"]
    world = Body("extras16")
    cell.scene.root.children.append(world)
    world.geoms.append(Geom("shelf16_top", "box", (w / 2000, d / 2000, 0.002), arm_to_world(Rs, (sc[0], sc[1], top - 2)),
                            "pla", (0.09, 0.09, 0.10, 1), "none"))
    for i, (fx, fy) in enumerate([(-1, -1), (-1, 1), (1, -1), (1, 1)]):
        p = np.array(sc + (0,), float) + Rs @ np.array([fx * (w / 2 - 40), fy * (d / 2 - 40), 0])
        world.geoms.append(Geom(f"shelf16_foot{i}", "box", (0.015, 0.015, (top - 4) / 2000),
                                arm_to_world(Rs, (p[0], p[1], (top - 4) / 2)), "pla", (0.09, 0.09, 0.10, 1), "none"))
    # The roll: a green cylinder with a dark core on a free joint, posed every frame (geoms on a static
    # body are fixed once the model is compiled)
    roll = Body("roll16", joints=[Joint("roll16_free", "free")])
    cell.scene.root.children.append(roll)
    roll.geoms.append(Geom("roll", "cylinder", (ROLL["r_out"] / 1000, ROLL["half_w"] / 1000), np.eye(4), "pla",
                           (0.16, 0.62, 0.22, 1), "none"))
    roll.geoms.append(Geom("roll_core", "cylinder", (ROLL["r_core"] / 1000, ROLL["half_w"] / 1000 + 0.0006), np.eye(4),
                           "pla", (0.05, 0.05, 0.05, 1), "none"))
    # The side camera, from #20's fit: OpenCV (x right, y down, +z forward) -> MuJoCo (x right, y up, -z forward)
    import cv2 as _cv2
    R, _ = _cv2.Rodrigues(np.array(cam["rvec"]))
    C = -R.T @ np.array(cam["tvec"])
    Rmj = np.column_stack([R[0], -R[1], -R[2]])
    f = cam["f"] / 2
    fovy = math.degrees(2 * math.atan((H / 2) / f))
    cell.scene.info.setdefault("world_cameras", []).append(Camera("side", arm_to_world(Rmj, C), fovy, (W, H)))
    eng = make_engine("mujoco", cell.scene, cfg)
    m = eng.m
    # Textured AprilTag tiles take their colour from their material, so hide them in the compiled
    # model too: the cell had no tags on 16 Oct.
    for i in range(m.ngeom):
        if (m.geom(i).name or "").startswith("tag_"):
            m.geom_matid[i] = -1
            m.geom_rgba[i] = (0, 0, 0, 0)
    m.vis.global_.offwidth = max(m.vis.global_.offwidth, W)
    m.vis.global_.offheight = max(m.vis.global_.offheight, H)
    ids = {n: m.geom(n).id for n in ("roll", "roll_core", "vis_finger1", "vis_finger2")}
    ids["roll_qadr"] = int(m.jnt_qposadr[m.joint("roll16_free").id])
    base_pos = {k: m.geom_pos[ids[k]].copy() for k in ("vis_finger1", "vis_finger2")}
    return eng, ids, base_pos, Rarm, parm


def distort_maps(cam, W, H, Wr, Hr):
    """For each pixel of the real camera's 1152x648 frame, where it lies in a WrxHr pinhole render with
    the same focal length. Beyond r = 0.9 (normalized), where the one-term fit stops being invertible,
    the map continues at the scale it has there; only background lies out there."""
    f = cam["f"] / 2
    k1 = cam["k1"]
    uu, vv = np.meshgrid(np.arange(W, dtype=np.float64), np.arange(H, dtype=np.float64))
    xd, yd = (uu - W / 2) / f, (vv - H / 2) / f
    rd = np.hypot(xd, yd)
    ru = rd.copy()
    for _ in range(40):                       # Newton on ru (1 + k1 ru^2) = rd
        g = ru * (1 + k1 * ru ** 2) - np.minimum(rd, 0.9)
        ru -= g / (1 + 3 * k1 * ru ** 2)
    edge = ru.max() if (rd <= 0.9).all() else None
    r09 = 0.9
    ru09 = r09
    for _ in range(40):
        ru09 -= (ru09 * (1 + k1 * ru09 ** 2) - r09) / (1 + 3 * k1 * ru09 ** 2)
    scale = np.where(rd > 0.9, ru09 / r09, np.where(rd > 0, ru / np.maximum(rd, 1e-9), 1.0))
    xu, yu = xd * scale, yd * scale
    return (xu * f + Wr / 2).astype(np.float32), (yu * f + Hr / 2).astype(np.float32)


def quat_from_z(axis):
    """Quaternion (w, x, y, z) turning +z onto `axis`."""
    a = np.asarray(axis, float)
    a /= np.linalg.norm(a)
    z = np.array([0, 0, 1.0])
    v = np.cross(z, a)
    c = float(z @ a)
    if np.linalg.norm(v) < 1e-9:
        return np.array([1.0, 0, 0, 0]) if c > 0 else np.array([0, 1.0, 0, 0])
    q = np.r_[1 + c, v]
    return q / np.linalg.norm(q)


def render_range(args):
    src, k0, k1_, times, outdir = args
    import cv2
    cam, T, Q, G, ph, t0 = load(src)
    W, H = 1152, 648
    Wr, Hr = 1184, 728
    eng, ids, base_pos, Rarm, parm = build_twin(src, cam, Wr, Hr)
    mapx, mapy = distort_maps(cam, W, H, Wr, Hr)
    m, d, mj = eng.m, eng.d, eng.mujoco
    l6 = m.body("link6").id
    # When the fingers hold the roll: from the first close below 30 mm to the reopening
    gi = np.where(G < 30)[0]
    t_grab, t_drop = T[gi[0]], T[gi[-1]]

    def flange(tt):
        q = [np.interp(tt, T, Q[:, j]) for j in range(6)]
        d.qpos[eng._qadr] = np.radians(q)
        mj.mj_forward(m, d)
        return d.xpos[l6].copy(), d.xmat[l6].reshape(3, 3).copy()

    p, Rm = flange(t_grab)
    hold_grab = (p + Rm[:, 2] * TCP_MM / 1000, Rm[:, 0].copy())
    p, Rm = flange(t_drop)
    hold_drop = (p + Rm[:, 2] * TCP_MM / 1000, Rm[:, 0].copy())
    x0, y0, x1, y1 = CROP
    for k in range(k0, k1_):
        tt = t0 + times[k]
        p, Rm = flange(tt)
        if tt < t_grab:
            c, ax = hold_grab
        elif tt > t_drop:
            c, ax = hold_drop
        else:
            c, ax = p + Rm[:, 2] * TCP_MM / 1000, Rm[:, 0]
        a = ids["roll_qadr"]
        d.qpos[a:a + 3] = c
        d.qpos[a + 3:a + 7] = quat_from_z(ax)
        half = max(min(float(np.interp(tt, T, G)), 70.0), 0.0) / 2000.0
        for n, sgn in (("vis_finger1", 1), ("vis_finger2", -1)):
            m.geom_pos[ids[n]] = base_pos[n] + np.array([sgn * half, 0, 0])
        mj.mj_forward(m, d)
        img = eng.render("side", Wr, Hr)[:, :, ::-1]
        img = cv2.remap(img, mapx, mapy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        crop = cv2.resize(img[y0:y1, x0:x1], (916, 720), interpolation=cv2.INTER_AREA)
        cv2.imwrite(f"{outdir}/twin_{k:05d}.png", crop)
    return k0, k1_


PHASES = {"to_look": "rise out of the camera's view", "approach": "steer to the roll, re-aimed every camera frame",
          "down": "straight down, then close", "lift": "lift", "carry": "carry round the base to the start",
          "place": "set down and let go", "rise": "rise", "home": "home", "park": "park"}


def joint_plot(src, out_png, t_end, width, height):
    """Static joint-angle plot (seconds since the run's first camera frame); returns the axes' pixel box."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cam, T, Q, G, ph, t0 = load(src)
    t = T - t0
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})
    dpi = 100
    fig = plt.figure(figsize=(width / dpi, height / dpi), dpi=dpi, facecolor="#111111")
    ax = fig.add_axes([0.055, 0.17, 0.80, 0.70])
    ax.set_facecolor("#111111")
    cols = ["#5aa9ff", "#ff8c42", "#3ccf8e", "#c792ea", "#f7d154", "#ff6b9a"]
    for j in (0, 1, 2, 4, 5):
        ax.plot(t, Q[:, j], color=cols[j], lw=1.8, label=f"J{j + 1}")
    ax2 = ax.twinx()
    ax2.fill_between(t, 0, G, color="#bbbbbb", alpha=0.18, lw=0)
    ax2.plot(t, G, color="#bbbbbb", lw=1.2, alpha=0.8)
    ax2.set_ylim(0, 260)
    ax2.set_yticks([0, 70])
    ax2.tick_params(colors="#999999", length=0, labelsize=9)
    ax2.set_ylabel("gripper (mm)", color="#999999", fontsize=9)
    ax2.yaxis.set_label_coords(1.045, 0.13)
    for sp in ax2.spines.values():
        sp.set_visible(False)
    ax.set_xlim(0, t_end)
    ax.set_ylim(-120, 150)
    ax.set_yticks([-90, 0, 90])
    ax.set_xlabel("seconds since the camera's first frame", color="#bbbbbb", fontsize=10)
    ax.set_ylabel("joint angle (deg)", color="#bbbbbb", fontsize=10)
    ax.tick_params(colors="#bbbbbb", length=0)
    ax.grid(axis="y", color="#333333", lw=0.8)
    for sp in ax.spines.values():
        sp.set_visible(False)
    # phase bands, labelled
    starts = [(t[0], ph[0])]
    for i in range(1, len(ph)):
        if ph[i] != ph[i - 1]:
            starts.append((t[i], ph[i]))
    for i, (ts, p) in enumerate(starts):
        te = starts[i + 1][0] if i + 1 < len(starts) else t[-1]
        if i % 2:
            ax.axvspan(ts, te, color="#ffffff", alpha=0.035, lw=0)
    ax.legend(loc="upper left", bbox_to_anchor=(1.075, 1.02), frameon=False, labelcolor="#dddddd", fontsize=10,
              handlelength=1.2)
    fig.savefig(out_png, facecolor=fig.get_facecolor())
    plt.close(fig)
    bb = ax.get_position()
    return (bb.x0 * width, (1 - bb.y1) * height, bb.x1 * width, (1 - bb.y0) * height), starts


def compose(src, frames_dir, out, speed, fps):
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    cam, T, Q, G, ph, t0 = load(src)
    cap = cv2.VideoCapture(str(Path(src) / "tape_pick.mp4"))
    vfps = cap.get(cv2.CAP_PROP_FPS)
    nv = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    real = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        real.append(fr)
    t_end = len(real) / vfps
    times = np.arange(0, t_end, speed / fps)
    plot_h = OUT_H - HEAD - PANEL_H - 6
    pbox, starts = joint_plot(src, "/tmp/twin_plot.png", t_end, OUT_W, plot_h)
    plot = Image.open("/tmp/twin_plot.png").convert("RGB")
    fb = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 17)
    fr_ = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 15)
    tmp = Path(frames_dir) / "out"
    tmp.mkdir(exist_ok=True)
    gap = OUT_W - 2 * PANEL_W
    for k, tv in enumerate(times):
        canvas = Image.new("RGB", (OUT_W, OUT_H), (17, 17, 17))
        rf = real[min(int(round(tv * vfps)), len(real) - 1)][TOPCUT:BOTCUT]
        tw = cv2.imread(f"{frames_dir}/twin_{k:05d}.png")[TOPCUT:BOTCUT]
        for x, im in ((0, rf), (PANEL_W + gap, tw)):
            im = cv2.resize(im, (PANEL_W, PANEL_H), interpolation=cv2.INTER_AREA)
            canvas.paste(Image.fromarray(im[:, :, ::-1]), (x, HEAD))
        dr = ImageDraw.Draw(canvas)
        dr.text((10, 6), "Real: the cell's side camera", font=fb, fill=(240, 240, 240))
        dr.text((PANEL_W + gap + 10, 6), "Digital twin: the same joint log, seen from the fitted camera", font=fb,
                fill=(240, 240, 240))
        y0 = HEAD + PANEL_H + 6
        canvas.paste(plot, (0, y0))
        x = pbox[0] + (pbox[2] - pbox[0]) * tv / t_end
        dr.line([(x, y0 + pbox[1] - 4), (x, y0 + pbox[3])], fill=(255, 255, 255), width=2)
        i = min(int(np.searchsorted(T - t0, tv)), len(T) - 1)
        p = ph[i] if tv >= T[0] - t0 else "start"
        label = PHASES.get(p, p)
        g = float(np.interp(tv + t0, T, G))
        if p == "down" and g < 60:
            label = "close on the roll"
        txt = f"{tv:4.1f} s   {label}"
        dr.rectangle([8, y0 + 2, 8 + dr.textlength(txt, font=fr_) + 12, y0 + 24], fill=(17, 17, 17))
        dr.text((14, y0 + 4), txt, font=fr_, fill=(230, 230, 230))
        sp = f"{speed:g}x"
        dr.text((OUT_W - 10 - dr.textlength(sp, font=fr_), y0 + 4), sp, font=fr_, fill=(170, 170, 170))
        canvas.save(tmp / f"f_{k:05d}.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(fps), "-i", str(tmp / "f_%05d.png"), "-an",
                    "-c:v", "libx264", "-preset", "slow", "-crf", "27", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    out], check=True)
    return len(times)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--speed", type=float, default=4)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--frames", default="/tmp/twin_replay_frames")
    a = ap.parse_args()
    import cv2
    cap = cv2.VideoCapture(str(Path(a.src) / "tape_pick.mp4"))
    t_end = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
    times = np.arange(0, t_end, a.speed / a.fps)
    Path(a.frames).mkdir(parents=True, exist_ok=True)
    n = len(times)
    have = all((Path(a.frames) / f"twin_{k:05d}.png").exists() for k in range(n))
    if not have:
        chunks = [(a.src, i * n // a.jobs, (i + 1) * n // a.jobs, times, a.frames) for i in range(a.jobs)]
        with Pool(a.jobs) as pool:
            for r in pool.imap_unordered(render_range, chunks):
                print("rendered", r, flush=True)
    print("frames", compose(a.src, a.frames, a.out, a.speed, a.fps))


if __name__ == "__main__":
    main()
