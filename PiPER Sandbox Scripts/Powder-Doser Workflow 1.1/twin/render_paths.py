"""Render arm paths side by side in the Digital Twin (PR #77), as one GIF.

    from render_paths import render_side_by_side
    render_side_by_side([
        {"title": "workflow 1", "t": t1, "q_deg": q1},
        {"title": "workflow 1.1", "t": t2, "q_deg": q2, "gripper_mm": g2},
    ], "media/compare.gif", title="READY to the clamp")

- t: seconds (each panel starts at its own t[0]); q_deg: N x 6 joint angles in piper_sdk's
  convention (GetArmJointMsgs / 1000: the angles Up_and_Down.fk takes, dh_is_offset 1);
  gripper_mm: optional SDK gripper reading (2 x one finger's travel + 38.6 mm).
- Every panel shows the same wall-clock instant, in real time at `fps`. A panel that has ended
  holds its last pose and says "done in X.X s".
- The scene: the twin's cell, workflow 1's clamp with an auger seated in it, and its box at
  spot 1 (settings.py's numbers). Kinematic only: set the joints, mj_forward, render.
- camera: None (the arm, clamp and box), a camera name in the twin ("mpzy", "wrist"), or
  dict(lookat=(x, y, z) world m, distance=m, azimuth=deg, elevation=deg).

    MUJOCO_GL=egl python render_paths.py     # demo: media/render_demo.gif
"""
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import twin_setup  # noqa: E402,F401
import clamp_cell as CC  # noqa: E402

MEDIA = os.path.join(HERE, "media")
READY_DEG = (0.0, 20.0, -20.0, 0.0, 24.0, -52.0)
DEFAULT_CAMERA = dict(lookat=(0.19, 0.04, 0.12), distance=0.95, azimuth=-150.0, elevation=-28.0)

_SIM = None


def _sim():
    global _SIM
    if _SIM is None:
        from digital_twin.config import load_config
        from digital_twin.sim import make_sim
        cfg = load_config()
        _SIM = make_sim(cfg, quiet=True, cell_factory=lambda c: CC.ClampCell(c, with_box=True))
        _SIM.cell.snap.enabled = False
    return _SIM


def _font(size, bold=False):
    from matplotlib import font_manager
    from PIL import ImageFont
    return ImageFont.truetype(font_manager.findfont(font_manager.FontProperties(
        family="DejaVu Sans", weight="bold" if bold else "normal")), size)


def _camera(e, camera):
    if camera is None:
        camera = DEFAULT_CAMERA
    if isinstance(camera, dict):
        return e.free_camera(np.asarray(camera["lookat"], float), camera["distance"], camera["azimuth"],
                             camera["elevation"])
    return camera  # a camera name


def render_side_by_side(panels, out_gif, fps=15, panel_size=(480, 360), camera=None, title=None,
                        end_hold_s=1.0):
    """Write one GIF with every panel's arm moving at the same wall-clock time (see the module
    doc). Returns dict(frames, seconds, bytes)."""
    from PIL import Image, ImageDraw
    sim = _sim()
    e, cfg = sim.engine, sim.cfg
    off = cfg.robot["gripper"].get("reading_offset_mm", 38.6)
    lo, hi = e.scene.info["finger_travel_range"]
    fq = [e.m.jnt_qposadr[e.m.joint(j).id] for j in e.scene.info["finger_joints"]]
    cam = _camera(e, camera)
    W, H = panel_size
    cols = min(len(panels), 3)
    rows = math.ceil(len(panels) / cols)
    head = 36 if title else 0
    f_t, f_s, f_h = _font(16, True), _font(14), _font(18, True)
    prep = []
    for p in panels:
        t = np.asarray(p["t"], float)
        t = t - t[0]
        q = np.radians(np.asarray(p["q_deg"], float))
        g = None if p.get("gripper_mm") is None else np.asarray(p["gripper_mm"], float)
        prep.append((p.get("title", ""), t, q, g))
    T = max(t[-1] for _, t, _, _ in prep)
    frames = []
    for k in range(int(math.ceil((T + end_hold_s) * fps)) + 1):
        now = k / fps
        img = Image.new("RGB", (cols * W, rows * H + head), (255, 255, 255))
        d = ImageDraw.Draw(img)
        if title:
            d.text((cols * W // 2, head // 2), title, fill=(25, 25, 25), font=f_h, anchor="mm")
        for i, (name, t, q, g) in enumerate(prep):
            tt = min(now, t[-1])
            e.d.qpos[e._qadr] = [np.interp(tt, t, q[:, j]) for j in range(6)]
            if g is not None:
                travel = np.clip((np.interp(tt, t, g) - off) / 2000.0, lo, hi)
                e.d.qpos[fq] = travel
            e.mujoco.mj_forward(e.m, e.d)
            x0, y0 = (i % cols) * W, head + (i // cols) * H
            img.paste(Image.fromarray(e.render(camera=cam, width=W, height=H)), (x0, y0))
            d.rectangle([x0, y0, x0 + W - 1, y0 + 24], fill=(255, 255, 255))
            d.text((x0 + 8, y0 + 4), name, fill=(25, 25, 25), font=f_t)
            done = now >= t[-1]
            stamp = f"done in {t[-1]:.1f} s" if done else f"t {now:4.1f} s"
            d.rectangle([x0, y0 + H - 24, x0 + W - 1, y0 + H - 1], fill=(255, 255, 255))
            d.text((x0 + 8, y0 + H - 21), stamp, fill=(10, 120, 30) if done else (25, 25, 25), font=f_s)
        frames.append(img)
    both = Image.new("RGB", (frames[0].width, 2 * frames[0].height))
    both.paste(frames[len(frames) // 2], (0, 0))
    both.paste(frames[-1], (0, frames[0].height))
    pal = both.quantize(colors=160, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    os.makedirs(os.path.dirname(os.path.abspath(out_gif)), exist_ok=True)
    q[0].save(out_gif, save_all=True, append_images=q[1:], duration=int(round(1000 / fps)), loop=0, disposal=1)
    return dict(frames=len(q), seconds=round(len(q) / fps, 2), bytes=os.path.getsize(out_gif))


def over_holder_deg(above_mm=70.0):
    """Joint angles (SDK degrees) with the fingers above workflow 1's grasp on the seated auger."""
    sim = _sim()
    cell, robot = sim.cell, sim.robot
    T_a = cell.T_holder @ CC.auger_in_holder()
    a = T_a[:3, 2]
    p = T_a[:3, 3] + a * CC.GRASP_S_MM / 1000
    u = np.append(p[:2] - cell.arm_pose[:2, 3], 0.0)
    u /= np.linalg.norm(u)
    for lean in np.radians([0, 10, 20, 30]):
        z = np.array([0, 0, -np.cos(lean)]) + u * np.sin(lean)
        dvec = np.cross(a, z)
        dvec /= np.linalg.norm(dvec)
        from digital_twin.transforms import make_pose
        T = make_pose(np.column_stack([np.cross(dvec, z), dvec, z]),
                      p + z * 0.006 + np.array([0, 0, above_mm / 1000]))
        q = robot.ik_world(T, q_seed=np.radians(READY_DEG), extra_seeds=12)
        if q is not None:
            return np.degrees(q)
    raise RuntimeError("no IK over the holder")


def _joint_move(q0, q1, duration, rate=50.0):
    t = np.arange(0.0, duration + 1e-9, 1 / rate)
    s = t / duration
    s = 10 * s ** 3 - 15 * s ** 4 + 6 * s ** 5  # quintic: zero speed and acceleration at both ends
    return t, np.asarray(q0) + np.outer(s, np.asarray(q1) - np.asarray(q0))


if __name__ == "__main__":
    q_hold = over_holder_deg()
    print("over the holder (deg):", np.round(q_hold, 1).tolist())
    ts, qs = _joint_move(READY_DEG, q_hold, 4.0)
    tf, qf = _joint_move(READY_DEG, q_hold, 1.6)
    g_slow = np.full(len(ts), 90.0)
    out = os.path.join(MEDIA, "render_demo.gif")
    info = render_side_by_side([
        {"title": "slow: READY to over the clamp", "t": ts, "q_deg": qs, "gripper_mm": g_slow},
        {"title": "fast: the same move", "t": tf, "q_deg": qf},
    ], out, title="render_paths.py demo (dummy moves, real time)")
    print(out, info)
