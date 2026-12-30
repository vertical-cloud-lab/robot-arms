"""The twin's push planner (baselines.planner_wide) distilled into a small network: imitation of
part 1-style sampling planning, with domain randomisation (friction, aim error, clip start).

  collect: planner_wide on training starts (X 50-165, Y 20-80, any yaw; seeds 7000+, none shared
           with the evaluation starts), logging every push it chooses (clip pose and footprint ->
           push start relative to the clip, direction, length). Only pushes that moved the clip
           nearer the front edge (cost < the clip's back edge before) are kept.
  train:   MLP 7 -> 64 -> 64 -> 5: (start dx, dy relative to the clip's middle)/50, cos, sin of the
           direction, length/100.
  run:     baselines.run_planner with the network choosing each push (no simulation).

  python distill_planner.py collect 200 ; python distill_planner.py train
  python distill_planner.py eval 40 [hard]          -> docs/policy_distilled[_hard].json
"""
import json
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import push_env as E  # noqa: E402
import baselines as B  # noqa: E402

DATA = os.path.join(HERE, "docs", "distill_data.json")
NET = os.path.join(HERE, "docs", "distilled_policy.pt")


def feats(pose, ext):
    x, y, yaw = pose
    xmin, xmax, ymin, ymax = ext
    return np.array([(x - 100) / 60, (y - 60) / 40, math.cos(math.radians(yaw)), math.sin(math.radians(yaw)),
                     (xmax - xmin) / 50, (ymax - ymin) / 50, (ymin - 0) / 100], dtype=np.float32)


def collect_one(i):
    rng = np.random.default_rng(7000 + i)
    start = (float(rng.uniform(50, 165)), float(rng.uniform(20, 80)), float(rng.uniform(-180, 180)))
    try:
        env = E.PushEnv(seed=7000 + i, clip_start=start)
    except RuntimeError:
        return []
    log = []
    B.run_planner(env, n_cand=24, rng=rng, wide=True, log=log)
    return [d for d in log if d["cost"] < d["ext"][2]]


def collect(n):
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(collect_one, range(n)))
    data = [d for r in res for d in r]
    json.dump(data, open(DATA, "w"))
    print(len(data), "pushes from", n, "episodes")


def targets(d):
    x, y, _ = d["pose"]
    xmin, xmax, ymin, ymax = d["ext"]
    c = ((xmin + xmax) / 2, (ymin + ymax) / 2)
    a = math.radians(d["ang"])
    return np.array([(d["start"][0] - c[0]) / 50, (d["start"][1] - c[1]) / 50, math.cos(a), math.sin(a), d["L"] / 100],
                    dtype=np.float32)


def make_net():
    import torch.nn as nn
    return nn.Sequential(nn.Linear(7, 64), nn.Tanh(), nn.Linear(64, 64), nn.Tanh(), nn.Linear(64, 5))


def train():
    import torch
    data = json.load(open(DATA))
    X = torch.tensor(np.array([feats(d["pose"], d["ext"]) for d in data]))
    Y = torch.tensor(np.array([targets(d) for d in data]))
    net = make_net()
    opt = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=1e-4)
    for ep in range(1500):
        loss = ((net(X) - Y) ** 2).mean()
        opt.zero_grad()
        loss.backward()
        opt.step()
    torch.save(net.state_dict(), NET)
    json.dump({"samples": len(data), "final_mse": float(loss)}, open(os.path.join(HERE, "docs", "distill_train.json"), "w"))
    print("samples", len(data), "mse", float(loss))


def chooser_from(net):
    import torch

    def choose(pose, ext):
        with torch.no_grad():
            o = net(torch.tensor(feats(pose, ext))[None])[0].numpy()
        xmin, xmax, ymin, ymax = ext
        c = np.array([(xmin + xmax) / 2, (ymin + ymax) / 2])
        st = c + 50 * o[:2]
        ang = math.degrees(math.atan2(o[3], o[2]))
        return st, ang, float(np.clip(100 * o[4], 30, 120))
    return choose


def eval_one(args):
    i, start = args
    import torch
    torch.set_num_threads(1)
    net = make_net()
    net.load_state_dict(torch.load(NET))
    net.eval()
    env = E.PushEnv(seed=1000 + i, clip_start=start)
    t = time.time()
    info = B.run_planner(env, rng=np.random.default_rng(i), chooser=chooser_from(net))
    info["wall_s"] = round(time.time() - t, 1)
    info["start"] = [round(v, 1) for v in start]
    info["decisions"] = env.steps
    info["trace"] = env.trace
    return info


def evaluate(n, hard):
    from concurrent.futures import ProcessPoolExecutor
    starts = E.starts(n, hard=hard)
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(eval_one, list(enumerate(starts))))
    rate = float(np.mean([r["success"] for r in res]))
    out = {"policy": "distilled planner", "n": n, "max_steps": E.MAX_STEPS, "success_rate": rate,
           "off_elsewhere": int(sum(r["off_elsewhere"] for r in res)),
           "median_wall_s": float(np.median([r["wall_s"] for r in res])),
           "median_s_per_decision": float(np.median([r["wall_s"] / max(r["decisions"], 1) for r in res])), "runs": res}
    json.dump(out, open(os.path.join(HERE, "docs", f"policy_distilled{'_hard' if hard else ''}.json"), "w"), indent=1)
    print("distilled", f"{rate:.0%}")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "collect":
        collect(int(sys.argv[2]) if len(sys.argv) > 2 else 200)
    elif cmd == "train":
        train()
    else:
        evaluate(int(sys.argv[2]) if len(sys.argv) > 2 else 40, len(sys.argv) > 3 and sys.argv[3] == "hard")
