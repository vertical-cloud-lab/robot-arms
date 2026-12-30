"""GIF of one push_env episode for a policy, from mpzy-like front camera and from above.

  MUJOCO_GL=egl python render.py planner_wide 0 docs/planner_wide_ep0.gif [hard]
  (PUSH_MAX_STEPS=150 for hard starts, as in the table)
"""
import os
import sys

import mujoco
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import push_env as E  # noqa: E402
import baselines as B  # noqa: E402


def main():
    name, i, path = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    hard = len(sys.argv) > 4 and sys.argv[4] == "hard"
    start = E.starts(i + 1, hard=hard)[i]
    env = E.PushEnv(seed=1000 + i, clip_start=start)
    ren = mujoco.Renderer(env.model, 300, 400)
    top = mujoco.MjvCamera()
    top.lookat[:] = (0.09, 0.07, 0.0)
    top.distance, top.azimuth, top.elevation = 0.42, 90.0, -75.0
    frames = []
    orig_step = env.step

    def snap():
        ims = []
        for cam in ("front", top):
            ren.update_scene(env.data, camera=cam)
            ims.append(Image.fromarray(ren.render()))
        im = Image.new("RGB", (800, 322), (255, 255, 255))
        im.paste(ims[0], (0, 22))
        im.paste(ims[1], (400, 22))
        p, _ = env.clip_state()
        ImageDraw.Draw(im).text((6, 5), f"{name}  start {i}{' (hard)' if hard else ''}  step {env.steps}  "
                                         f"clip at ({p[0]:.0f}, {p[1]:.0f}) mm  refused {env.refused}", fill=(0, 0, 0))
        frames.append(im)

    def step(*a, **k):
        out = orig_step(*a, **k)
        snap()
        return out

    env.step = step
    snap()
    if name == "scripted":
        info = B.run_scripted(env)
    elif name == "planner":
        info = B.run_planner(env, rng=np.random.default_rng(i))
    elif name == "planner_wide":
        info = B.run_planner(env, n_cand=24, rng=np.random.default_rng(i), wide=True)
    elif name == "planner_close":
        info = B.run_planner(env, n_cand=32, max_pushes=10, rng=np.random.default_rng(i), with_close=True)
    elif name == "bc":
        import torch
        from bc_train import Net
        net = Net()
        net.load_state_dict(torch.load(os.path.join(HERE, "docs", "bc_policy.pt")))
        info = B.run_bc(env, net)
    frames = frames[::2] if len(frames) > 60 else frames
    imgs = [f.convert("P", palette=Image.ADAPTIVE, colors=96) for f in frames]
    imgs += [imgs[-1]] * 6
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=250, loop=0, optimize=True)
    print(info)


if __name__ == "__main__":
    main()
