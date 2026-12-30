"""A small push policy learned in the twin: imitation of the scripted sweep with DAgger and domain
randomisation (friction, start pose, the arm's aim error; push_env.PushEnv).

  features (baselines.bc_features): the tips relative to the clip's middle and its back and front
  edges, the tips' height flag, the clip's yaw. Actions: (dx, dy) / STEP_MM and up (+1) or down (-1).
  network: 8 -> 64 -> 64 -> 3, tanh output.
  DAgger: round 0 rolls out the teacher with noisy actions; each later round rolls out the
  student (with a decaying share of teacher actions), labels every state it visits with the
  teacher's action, and retrains on everything so far.

Training starts come from a different seed than the evaluation starts (push_env.starts).
Run (needs torch):  python bc_train.py   -> docs/bc_policy.pt, docs/bc_train.json
"""
import json
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import push_env as E  # noqa: E402
import baselines as B  # noqa: E402

torch.set_num_threads(1)


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.f = nn.Sequential(nn.Linear(8, 64), nn.Tanh(), nn.Linear(64, 64), nn.Tanh(), nn.Linear(64, 3), nn.Tanh())

    def forward(self, x):
        return self.f(x)


def teacher(o, ext):
    a = B.scripted_action(o, ext, {})
    return np.array([np.clip(a[0] / E.STEP_MM, -1, 1), np.clip(a[1] / E.STEP_MM, -1, 1), 1.0 if a[2] else -1.0],
                    dtype=np.float32)


def rollout(args):
    seed, beta, state_dict, noise = args
    rng = np.random.default_rng(seed)
    start = (float(rng.uniform(50, 165)), float(rng.uniform(20, 80)), float(rng.uniform(-180, 180)))
    try:
        env = E.PushEnv(seed=seed, clip_start=start)
    except RuntimeError:
        return [], [], False
    net = None
    if state_dict is not None:
        net = Net()
        net.load_state_dict(state_dict)
        net.eval()
    X, Y = [], []
    done, info = env.status()
    while not done:
        o, ext = env.obs(), E.clip_extent(env)
        f = B.bc_features(o, ext)
        t = teacher(o, ext)
        X.append(f)
        Y.append(t)
        if net is None or rng.random() < beta:
            a = t.copy()
        else:
            with torch.no_grad():
                a = net(torch.tensor(f)[None])[0].numpy()
        a[:2] += rng.normal(0, noise, 2)
        _, done, info = env.step(a[0] * E.STEP_MM, a[1] * E.STEP_MM, a[2] > 0)
    return X, Y, info["success"]


def train(net, X, Y, epochs=300):
    opt = torch.optim.Adam(net.parameters(), lr=3e-3)
    Xt, Yt = torch.tensor(np.array(X)), torch.tensor(np.array(Y))
    w = torch.tensor([1.0, 1.0, 2.0])
    for ep in range(epochs):
        idx = torch.randperm(len(Xt))
        for k in range(0, len(Xt), 256):
            b = idx[k:k + 256]
            loss = (((net(Xt[b]) - Yt[b]) ** 2) * w).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
    return float(loss)


def main():
    from concurrent.futures import ProcessPoolExecutor
    t0 = time.time()
    X, Y, log = [], [], []
    net = Net()
    with ProcessPoolExecutor(4) as ex:
        for rnd, (beta, noise, n) in enumerate([(1.0, 0.4, 60), (0.5, 0.2, 40), (0.25, 0.1, 40), (0.0, 0.05, 40), (0.0, 0.05, 40)]):
            sd = None if rnd == 0 else {k: v.clone() for k, v in net.state_dict().items()}
            res = list(ex.map(rollout, [(5000 + 100 * rnd + i, beta, sd, noise) for i in range(n)]))
            for x, y, _ in res:
                X += x
                Y += y
            succ = float(np.mean([r[2] for r in res]))
            loss = train(net, X, Y)
            log.append({"round": rnd, "teacher_share": beta, "episodes": n, "samples": len(X),
                        "rollout_success": succ, "loss": round(loss, 4), "t_s": round(time.time() - t0)})
            print(log[-1], flush=True)
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    net.eval()
    torch.save(net.state_dict(), os.path.join(HERE, "docs", "bc_policy.pt"))
    json.dump({"rounds": log, "params": sum(p.numel() for p in net.parameters())},
              open(os.path.join(HERE, "docs", "bc_train.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
