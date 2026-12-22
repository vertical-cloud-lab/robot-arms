#!/usr/bin/env python3
"""Clean stills (no text, no overlays) of the Digital Twin's clear-bed run (robot-arms PR #77,
branch claude/issue-76-20261114-0436, "PiPER Sandbox Scripts/Digital Twin").

Phase 1 (--sim) runs scenarios/clear_bed.py's task exactly (make_sim -> ready -> PickPlace.run)
and stores every body's qpos at 60 fps with the move that was running, in states.npz.
Phase 2 (--render) puts the model back into any stored state (qpos + mj_forward) and renders
it with mujoco.Renderer from a free camera or a named camera; no overlay is ever drawn.

Setup (from a robot-arms checkout; the poster's still came from commit 2600668):
    mkdir -p /tmp/twinrender
    git archive 2600668 "PiPER Sandbox Scripts/Digital Twin" | tar -x -C /tmp/twinrender
    cp posters/2026-12-robot-arm/betterposter/sim/twin-unload/*.py /tmp/twinrender/

    MUJOCO_GL=egl python /tmp/twinrender/render_unload.py --sim
    MUJOCO_GL=egl python /tmp/twinrender/render_unload.py --render
"""
from __future__ import annotations

import argparse
import json
import os
import sys

os.environ.setdefault("MUJOCO_GL", "egl")
HERE = os.path.dirname(os.path.abspath(__file__))
TWIN = os.path.join(HERE, "PiPER Sandbox Scripts", "Digital Twin")
sys.path.insert(0, TWIN)

import numpy as np  # noqa: E402

from digital_twin.config import load_config  # noqa: E402
from digital_twin.sim import make_sim, ready  # noqa: E402
from digital_twin.tasks.pick_place import PickPlace  # noqa: E402

OUT = os.path.join(HERE, "out")
STATES = os.path.join(HERE, "out", "states.npz")


def simulate():
    cfg = load_config()
    sim = make_sim(cfg, "mujoco", quiet=True)
    r, e = sim.robot, sim.engine
    cur = {"label": "start"}

    def wrap(name):
        orig = getattr(r, name)

        def f(*a, **k):
            cur["label"] = k.get("label", name)
            return orig(*a, **k)
        setattr(r, name, f)

    for name in ("move_linear", "move_joints"):
        wrap(name)
    t, labels, qpos, fig_z = [], [], [], []

    def grab(robot):
        t.append(e.time)
        labels.append(cur["label"])
        qpos.append(e.d.qpos.copy())
        fig_z.append(e.body_pose("action_figure")[2, 3])

    r.on_frame.append(grab)
    r.frame_every = 1 / 60
    ready(sim)
    planner = PickPlace(sim.cell, r, cfg)
    report = planner.run(None)
    ok = sum(x["result"] == "done" for x in report)
    print(f"{ok}/{len(report)} delivered, {e.time:.1f} s simulated, {len(t)} states")
    os.makedirs(OUT, exist_ok=True)
    np.savez_compressed(STATES, t=np.array(t), qpos=np.array(qpos), fig_z=np.array(fig_z),
                        labels=np.array(labels))
    with open(os.path.join(OUT, "report.json"), "w") as fh:
        json.dump(report, fh, indent=1, default=lambda o: getattr(o, "tolist", lambda: str(o))())
    sim.engine.close()


def render_set(views, picks, ss=2, tags=True, fovy=None, shadowsize=8192):
    """views: {name: dict(lookat, distance, azimuth, elevation, size=(w, h), fovy) or camera name}
    picks: list of (tag, frame index). ss: supersampling factor (render ss x size, then shrink)."""
    import mujoco
    from PIL import Image
    cfg = load_config()
    sim = make_sim(cfg, "mujoco", quiet=True)
    m, d = sim.engine.m, sim.engine.d
    m.vis.quality.shadowsize = shadowsize  # sharper shadow edges than the build's 4096
    S = np.load(STATES)
    renderers = {}
    out = []
    for tag, i in picks:
        d.qpos[:] = S["qpos"][i]
        d.qvel[:] = 0
        mujoco.mj_forward(m, d)
        for vname, v in views.items():
            w, h = v["size"]
            W, H = w * ss, h * ss
            # Raise the offscreen buffer (runtime copy of the model only; the build sizes it
            # to mpzy's 4608 x 2592) before the first Renderer of that size is made.
            m.vis.global_.offwidth = max(m.vis.global_.offwidth, W)
            m.vis.global_.offheight = max(m.vis.global_.offheight, H)
            if v.get("fovy"):
                m.vis.global_.fovy = v["fovy"]
            key = (W, H)
            if key not in renderers:
                renderers[key] = mujoco.Renderer(m, H, W)
            rr = renderers[key]
            opt = mujoco.MjvOption()
            if not tags:
                opt.geomgroup[1] = 0  # the AprilTag tiles are geom group 1
            if "camera" in v:
                rr.update_scene(d, camera=v["camera"], scene_option=opt)
            else:
                cam = mujoco.MjvCamera()
                cam.lookat[:] = v["lookat"]
                cam.distance, cam.azimuth, cam.elevation = v["distance"], v["azimuth"], v["elevation"]
                rr.update_scene(d, camera=cam, scene_option=opt)
            img = Image.fromarray(rr.render())
            os.makedirs(OUT, exist_ok=True)
            if ss > 1:
                img = img.resize((w, h), Image.LANCZOS)
            suffix = "" if tags else "_notags"
            path = os.path.join(OUT, f"{tag}_{vname}{suffix}.png")
            img.save(path, optimize=True)
            out.append(path)
            print(f"{path}  {w}x{h}  t={S['t'][i]:.2f}s  move='{S['labels'][i]}'  "
                  f"figure z={S['fig_z'][i] * 1000:.0f} mm")
    for rr in renderers.values():
        rr.close()
    return out


def frames_for(label, fracs):
    S = np.load(STATES)
    idx = np.flatnonzero(S["labels"] == label)
    if not len(idx):
        raise SystemExit(f"no frames for {label!r}")
    return [int(idx[min(len(idx) - 1, int(round(f * (len(idx) - 1))))]) for f in fracs]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--render", action="store_true")
    ap.add_argument("--labels", action="store_true", help="list the moves and their time spans")
    args = ap.parse_args()
    if args.sim:
        simulate()
    if args.labels:
        S = np.load(STATES)
        lab, t = S["labels"], S["t"]
        start = 0
        for k in range(1, len(lab) + 1):
            if k == len(lab) or lab[k] != lab[start]:
                print(f"{t[start]:7.2f} - {t[k - 1]:7.2f}  {lab[start]}")
                start = k
    if args.render:
        pass  # see render_final.py


if __name__ == "__main__":
    main()
