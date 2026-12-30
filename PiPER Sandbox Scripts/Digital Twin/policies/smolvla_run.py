"""SmolVLA (lerobot/smolvla_base, 450M, Apache-2.0) zero-shot and closed loop in push_env, on the
same starts and seeds as the other policies. Runs in a lerobot venv (Python 3.12, lerobot 0.7.1):

  uv venv --python 3.12 && pip install "lerobot[smolvla]==0.7.1" mujoco shapely trimesh networkx
  python smolvla_run.py [n_starts] [replan_every] [hard]      -> docs/policy_smolvla.json, docs/smolvla_*.gif

How our robot is put in front of a model trained on SO-100 arms (there is no right way; this is
the plainest one):
  * images: camera1 = a front camera like mpzy's, camera2 = a wrist camera on the tool, camera3
    blank; 256 x 256 renders of the twin.
  * state: the PiPER's J1, J2, J3, J5, J6 and the gripper, as offsets from the episode's start
    pose divided by the SO-100 pretraining data's joint spread, so the start looks like that
    data's mean pose. (smolvla_base's own normaliser keys its statistics by dataset and leaves
    our unprefixed keys unscaled, so this is done here.)
  * actions: the model's 6 outputs (normalised joint targets) are scaled back by the same spread
    and added to the start pose: J1 += pan, J2 += lift, J3 += elbow, J5 += wrist flex,
    J6 += wrist roll; the gripper stays closed. The PiPER's forward kinematics turns that into
    where the sleeves' tips go; the env moves them there (8 mm a step at most), at push height
    when the target is less than 15 mm above the plate and at travel height otherwise, and
    refuses anything that fails Print Removal's keep-out checks, as on the real arm.
  * task: "push the black clip off the front edge".
It replans every `replan_every` actions of its 50-action chunk.
"""
import json
import math
import os
import sys
import time

import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import push_env as E  # noqa: E402
from push_env import K, MM  # noqa: E402
import clip_sim as C  # noqa: E402
import housing_tool as H  # noqa: E402

torch.set_num_threads(4)
TASK = "push the black clip off the front edge"
SO100_STD = np.array([26.39, 52.41, 49.85, 37.00, 59.36, 19.04])   # smolvla_base's so100 action std
SIGN = np.array([1.0, 1.0, 1.0, 1.0, 1.0])                      # pan, lift, elbow, wrist flex, roll


def piper_from(a_norm, q0):
    """Normalised SO-100 action -> PiPER joint targets (deg)."""
    d = np.asarray(a_norm[:5]) * SO100_STD[:5] * SIGN
    q = list(q0)
    for i, j in enumerate((0, 1, 2, 4, 5)):
        q[j] = q0[j] + d[i]
    q[3] = 0.0
    return q


def tips_plate(q):
    p = K.tips_centre(q)
    t = C.arm_to_plate(p)
    return t[0], t[1], t[2] - H.PLATE_DZ_MM


def state_from(q, q0):
    d = np.array([q[0] - q0[0], q[1] - q0[1], q[2] - q0[2], q[4] - q0[4], q[5] - q0[5], 0.0])
    return torch.tensor(d / SO100_STD, dtype=torch.float32)


def run_episode(policy, pre, post, i, start, replan_every, gif_path=None):
    env = E.PushEnv(seed=1000 + i, clip_start=start, render=True)
    q0 = env.joints()
    policy.reset()
    t0 = time.time()
    n_inf, inf_s, frames, targets = 0, 0.0, [], []
    done, info = env.status()
    k = 0
    while not done:
        if k % replan_every == 0:
            policy.reset()
        ims = env.images()
        frame = {"observation.state": state_from(env.joints(), q0), "task": TASK,
                 "observation.images.camera1": torch.tensor(ims["front"]).permute(2, 0, 1).float() / 255,
                 "observation.images.camera2": torch.tensor(ims["wrist"]).permute(2, 0, 1).float() / 255,
                 "observation.images.camera3": torch.zeros(3, 256, 256)}
        t = time.time()
        with torch.no_grad():
            a = policy.select_action(pre(frame))[0].numpy()
        dt = time.time() - t
        if dt > 0.5:
            n_inf += 1
            inf_s += dt
        qt = piper_from(a, q0)
        try:
            x, y, z = tips_plate(qt)
        except Exception:
            x, y, z = env.tips[0], env.tips[1], 30.0
        targets.append([round(float(x), 1), round(float(y), 1), round(float(z), 1)])
        _, done, info = env.step(x - env.tips[0], y - env.tips[1], z > 15.0)
        if gif_path:
            frames.append(np.concatenate([ims["front"], ims["wrist"]], axis=1))
        k += 1
    info.update({"start": [round(v, 1) for v in start], "decisions": env.steps, "chunks": n_inf,
                 "s_per_chunk": round(inf_s / max(n_inf, 1), 1), "wall_s": round(time.time() - t0, 1),
                 "targets_first": targets[:12], "trace": env.trace,
                 "target_spread_mm": [round(float(np.std([t[j] for t in targets])), 1) for j in range(3)]})
    if gif_path and frames:
        from PIL import Image
        imgs = [Image.fromarray(f).convert("P", palette=Image.ADAPTIVE, colors=96) for f in frames[::2]]
        imgs[0].save(gif_path, save_all=True, append_images=imgs[1:], duration=150, loop=0, optimize=True)
    return info


def main():
    from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
    from lerobot.policies.factory import make_pre_post_processors
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    replan = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    policy = SmolVLAPolicy.from_pretrained("lerobot/smolvla_base").to("cpu").eval()
    pre, post = make_pre_post_processors(policy.config, "lerobot/smolvla_base",
                                         preprocessor_overrides={"device_processor": {"device": "cpu"}})
    hard = len(sys.argv) > 3 and sys.argv[3] == "hard"
    starts = E.starts(n, hard=hard)
    res = []
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    for i, s in enumerate(starts):
        gif = os.path.join(HERE, "docs", "smolvla_episode0.gif") if (i == 0 and not hard) else None
        r = run_episode(policy, pre, post, i, s, replan, gif)
        res.append(r)
        print(i, r["success"], r["clip_end"], r["s_per_chunk"], r["target_spread_mm"], r["refused"], flush=True)
        out = {"policy": "smolvla_base zero-shot", "n": len(res), "max_steps": E.MAX_STEPS, "replan_every": replan,
               "success_rate": float(np.mean([x["success"] for x in res])),
               "median_s_per_chunk": float(np.median([x["s_per_chunk"] for x in res])), "runs": res}
        json.dump(out, open(os.path.join(HERE, "docs", f"policy_smolvla{'_hard' if hard else ''}.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
