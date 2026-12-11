#!/usr/bin/env python3
"""Clean stills from bom/station-concept/animate_station.py (robot-arms PR #95): no labels,
no captions, no inset, no card; the raw MuJoCo render only. The reach rings drawn on the bench
are hidden too unless --rings is given.

    export STATION_CACHE=/tmp/protorender/cache MUJOCO_GL=egl
    python -P -E clean_stills.py simulate --design dfa            # runs the plan, saves frames_dfa.pkl
    python -P -E clean_stills.py render --frames 150,160 --camera main
    python -P -E clean_stills.py render --frames 150 --camera free --lookat 0.29,0.03,0.06 --pos 0.75,-0.40,0.42 --fovy 30
"""
from __future__ import annotations

import argparse
import os
import pathlib
import pickle
import sys

os.environ.setdefault("MUJOCO_GL", "egl")
SRC = pathlib.Path(os.environ.get("STATION_SRC", "/tmp/protorender/bom/station-concept"))
sys.path.insert(0, str(SRC))

import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import animate_station as st  # noqa: E402

OUT = pathlib.Path(os.environ.get("PROTORENDER_OUT", "/tmp/protorender"))


def simulate(design: str, fps: int) -> None:
    model_dir = st.fetch_assets()
    m = st.build(model_dir, design)
    if design == "dfa":
        sim = st.plan_dfa(st.Sim(m, fps), compare=None)
    else:
        sim = st.plan(st.Sim(m, fps))
    frames = [{k: f[k] for k in ("qpos", "mpos", "mquat", "ui")} for f in sim.frames]
    with open(OUT / f"frames_{design}.pkl", "wb") as fh:
        pickle.dump({"design": design, "fps": fps, "frames": frames}, fh)
    print(f"{len(frames)} frames at {fps} fps")
    prev = None
    for i, f in enumerate(frames):
        key = (f["ui"].get("step"), f["ui"].get("caption"))
        if key != prev:
            print(f"frame {i:4d}: step {key[0]!r}: {key[1]}")
            prev = key


def hide_rings(m: mujoco.MjModel) -> int:
    """The reach rings are thin boxes on the bench (half-height 0.6 mm at z = 0.6 mm): move them
    to geom group 5, which the renderer doesn't draw. Rendering only; the physics is done."""
    n = 0
    for g in range(m.ngeom):
        if (m.geom_bodyid[g] == 0 and m.geom_type[g] == mujoco.mjtGeom.mjGEOM_BOX
                and abs(m.geom_size[g][2] - 0.0006) < 1e-7 and abs(m.geom_pos[g][2] - 0.0006) < 1e-7):
            m.geom_group[g] = 5
            n += 1
    return n


def render(design: str, frames: list[int], camera: str, lookat, pos, fovy: float, W: int, H: int,
           rings: bool, prefix: str, ss: int = 1, shadowsize: int = 0, shadowclip: float = 0.0,
           name: str = "") -> None:
    with open(OUT / f"frames_{design}.pkl", "rb") as fh:
        data = pickle.load(fh)
    model_dir = st.CACHE / "agilex_piper"
    m = st.build(model_dir, design)
    m.vis.global_.offwidth = max(W * ss, m.vis.global_.offwidth)
    m.vis.global_.offheight = max(H * ss, m.vis.global_.offheight)
    if shadowsize:
        m.vis.quality.shadowsize = shadowsize      # finer shadow map (the model's is 4096)
    if shadowclip:
        m.vis.map.shadowclip = shadowclip          # tighter shadow frustum (the model's is 1.6)
    if not rings:
        print("reach-ring dashes hidden:", hide_rings(m))
    d = mujoco.MjData(m)
    r = mujoco.Renderer(m, H * ss, W * ss)
    cam = camera
    if camera == "free":
        cam, _, _ = st.free_cam(lookat, pos)
        m.vis.global_.fovy = fovy
    for i in frames:
        fr = data["frames"][min(i, len(data["frames"]) - 1)]
        d.qpos[:] = fr["qpos"]
        d.mocap_pos[:] = fr["mpos"]
        d.mocap_quat[:] = fr["mquat"]
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera=cam)
        out = OUT / (name if name and len(frames) == 1 else f"{prefix}_{design}_{camera}_{i:04d}.png")
        img = Image.fromarray(r.render())
        if ss > 1:
            img = img.resize((W, H), Image.LANCZOS)
        img.save(out)
        print("wrote", out, f"step {fr['ui'].get('step')!r}")


def track(design: str) -> None:
    """Per frame: where the motor and the clip are relative to the plate, and the gripper width."""
    with open(OUT / f"frames_{design}.pkl", "rb") as fh:
        data = pickle.load(fh)
    m = st.build(st.CACHE / "agilex_piper", design)
    d = mujoco.MjData(m)
    names = [n for n in ("plate", "motor", "clip", "saddle", "ratchet") if mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_BODY, n) >= 0]
    f7 = m.jnt_qposadr[m.joint("joint7").id]
    for i, fr in enumerate(data["frames"]):
        d.qpos[:] = fr["qpos"]
        mujoco.mj_forward(m, d)
        pp = d.xpos[m.body("plate").id]
        row = " ".join(f"{n}=({','.join(f'{v:+.3f}' for v in (d.xpos[m.body(n).id] - (pp if n != 'plate' else 0)))})" for n in names)
        print(f"{i:4d} {fr['ui'].get('step'):>4} w={2 * d.qpos[f7] * 1000:5.1f}mm {row}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("simulate", "render", "track"))
    ap.add_argument("--design", choices=("dfa", "current"), default="dfa")
    ap.add_argument("--fps", type=int, default=10)
    ap.add_argument("--frames", default="0")
    ap.add_argument("--camera", default="main", help="main, detail, check, or free")
    ap.add_argument("--lookat", default="0.30,0.03,0.05")
    ap.add_argument("--pos", default="0.75,-0.40,0.42")
    ap.add_argument("--fovy", type=float, default=30.0)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--rings", action="store_true", help="keep the reach rings on the bench")
    ap.add_argument("--prefix", default="cand")
    ap.add_argument("--name", default="", help="file name for a single frame (default: prefix_design_camera_frame.png)")
    ap.add_argument("--ss", type=int, default=1, help="supersample: render ss times larger, then downsample")
    ap.add_argument("--shadowsize", type=int, default=0, help="shadow map size (0: the model's 4096)")
    ap.add_argument("--shadowclip", type=float, default=0.0, help="shadow frustum (0: the model's 1.6)")
    a = ap.parse_args()
    if a.cmd == "simulate":
        simulate(a.design, a.fps)
    elif a.cmd == "track":
        track(a.design)
    else:
        vec = lambda s: np.array([float(x) for x in s.split(",")])  # noqa: E731
        render(a.design, [int(x) for x in a.frames.split(",")], a.camera, vec(a.lookat), vec(a.pos), a.fovy,
               a.width, a.height, a.rings, a.prefix, a.ss, a.shadowsize, a.shadowclip, a.name)


if __name__ == "__main__":
    main()
