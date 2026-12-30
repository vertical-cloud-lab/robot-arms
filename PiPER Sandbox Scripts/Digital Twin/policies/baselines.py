"""Policies for push_env's task ("push the black clip off the front edge"), all on the same starts
and seeds, and the runner that scores them.

  scripted  the sweep that took clip 1 off on the third try (issue 119, 17:34-17:37 UTC): lift,
            go behind the clip's back (+Y) side, down to 2.5 mm, sweep -Y past the edge, repeat.
  random    uniform random steps (dx, dy within +-8 mm, up 30 % of the time): the floor.
  planner_wide  the same, but any push direction from 190 to 350 deg, from the clip's far side
            along it, 24 candidates per push; it can push from the side where the keep-outs stop the
            tips getting behind the clip.
  planner   sampling MPC in the twin, like part 1's CEM: before each push it simulates 16 push
            candidates (start behind the clip, direction 270 +- 25 deg, 30-120 mm) in a copy of the
            scene with nominal friction and keeps the one that brings the clip's far side nearest
            the front edge (or off it). It doesn't know the episode's friction or aim error.
  bc        a 2x64 MLP trained by imitation of the scripted policy with DAgger and domain
            randomisation (bc_train.py); it sees only the state (tips, clip pose).
  smolvla   lerobot/smolvla_base, zero-shot (smolvla_run.py, in its own venv).

Run:  python baselines.py scripted|planner|bc [n_starts]   -> docs/policy_<name>.json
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

HY = 22.0      # the closed sleeves' half-depth along Y with the closing line at 90 deg


def go(env, x, y, up, max_steps=30):
    """Steps toward (x, y) at the given height; stops early if a step is refused or done."""
    done, info = env.status()
    for _ in range(max_steps):
        d = np.array([x, y]) - env.tips
        if np.linalg.norm(d) < 0.5 and env.up == up:
            break
        r0 = env.refused
        _, done, info = env.step(d[0], d[1], up)
        if done or env.refused > r0:
            break
    return done, info


# ---------------------------------------------------------------- scripted sweep
def scripted_action(obs, ext, state):
    """Reactive form of the sweep (also the teacher for bc): returns (dx, dy, up)."""
    tx, ty, up = obs[0], obs[1], obs[2] > 0.5
    xmin, xmax, ymin, ymax = ext
    cx = float(np.clip((xmin + xmax) / 2, 20, 175))
    start = np.array([cx, ymax + HY + 4.0])
    behind = ty > ymax + HY - 2.0 and abs(tx - cx) < 12.0
    if not up:
        if ty > ymax + HY + 8.0 or abs(tx - cx) > 15.0:     # lost it: lift and re-aim
            return 0.0, 0.0, True
        return 0.0, -E.STEP_MM, False                     # sweep toward the front
    if np.linalg.norm(start - [tx, ty]) < 2.0:
        return 0.0, 0.0, False                            # down behind it
    d = start - [tx, ty]
    return d[0], d[1], True


def run_scripted(env):
    state = {}
    done, info = env.status()
    while not done:
        a = scripted_action(env.obs(), E.clip_extent(env), state)
        r0 = env.refused
        _, done, info = env.step(*a)
        if env.refused > r0 and a[2]:
            # the start behind the clip fails a keep-out: try 10 mm either side, then give up
            moved = False
            for off in (10.0, -10.0, 20.0, -20.0):
                r1 = env.refused
                _, done, info = env.step(a[0] + off, a[1], True)
                if env.refused == r1:
                    moved = True
                    break
            if not moved:
                break
    return info


# ---------------------------------------------------------------- planner (sampling MPC)
def simulate_push(clip_pose, start, ang, length, seed):
    """One candidate in a fresh copy of the scene (nominal friction, no aim error)."""
    env = E.PushEnv(seed=seed, clip_start=clip_pose)
    env.aim[:] = 0.0
    done, info = go(env, start[0], start[1], True)
    if env.refused:
        return None
    done, info = go(env, start[0], start[1], False)
    end = start + length * np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
    done, info = go(env, end[0], end[1], False, max_steps=20)
    if info["success"]:
        return -1000.0
    if info["off_elsewhere"]:
        return 1000.0
    xmin, xmax, ymin, ymax = E.clip_extent(env)
    return ymin + 0.2 * env.refused


def nominal_env_like(env):
    p, yaw = env.clip_state()
    return (float(p[0]), float(p[1]), math.degrees(yaw))


def run_planner(env, n_cand=16, max_pushes=4, rng=None, wide=False, log=None, chooser=None):
    rng = rng or np.random.default_rng(0)
    info = env.status()[1]
    for _ in range(max_pushes):
        pose = nominal_env_like(env)
        xmin, xmax, ymin, ymax = E.clip_extent(env)
        cands = []
        c = np.array([(xmin + xmax) / 2, (ymin + ymax) / 2])
        for k in range(n_cand):
            if not wide:
                cx = c[0] + rng.uniform(-10, 10)
                st = np.array([cx, ymax + HY + rng.uniform(2, 8)])
                ang = 270.0 + rng.uniform(-25, 25)
            else:
                # any push direction from 190 to 350 deg (anything with a -Y part), starting on
                # the clip's far side along that direction, the sleeves just clear of it
                ang = rng.uniform(190, 350)
                u = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
                reach = abs(u[0]) * (xmax - xmin) / 2 + abs(u[1]) * (ymax - ymin) / 2
                reach += abs(u[0]) * 24.2 + abs(u[1]) * HY + rng.uniform(2, 8)
                st = c - reach * u + rng.uniform(-8, 8) * np.array([-u[1], u[0]])
            L = rng.uniform(30, 120)
            cands.append((st, ang, L))
        if chooser is not None:
            # a learned policy picks the push directly (no simulation)
            st, ang, L = chooser(pose, (xmin, xmax, ymin, ymax))
        else:
            costs = []
            for st, ang, L in cands:
                try:
                    c = simulate_push(pose, st, ang, L, seed=1)
                except RuntimeError:
                    c = None
                costs.append(1e9 if c is None else c)
            best = int(np.argmin(costs))
            if costs[best] >= 1e9:
                break
            st, ang, L = cands[best]
            if log is not None:
                log.append({"pose": pose, "ext": [xmin, xmax, ymin, ymax], "start": [float(st[0]), float(st[1])],
                            "ang": float(ang), "L": float(L), "cost": float(costs[best])})
        done, info = go(env, st[0], st[1], True)
        if env.refused and np.linalg.norm(env.tips - st) > 1:
            break
        done, info = go(env, st[0], st[1], False)
        end = st + L * np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang))])
        done, info = go(env, end[0], end[1], False, max_steps=20)
        if done:
            break
        go(env, env.tips[0], env.tips[1], True, max_steps=2)
        done, info = env.status()
        if done:
            break
    return env.status()[1]


# ---------------------------------------------------------------- bc
def run_bc(env, net):
    import torch
    done, info = env.status()
    while not done:
        o = env.obs()
        ext = E.clip_extent(env)
        x = torch.tensor(bc_features(o, ext), dtype=torch.float32)[None]
        with torch.no_grad():
            a = net(x)[0].numpy()
        _, done, info = env.step(a[0] * E.STEP_MM, a[1] * E.STEP_MM, a[2] > 0)
    return info


def bc_features(o, ext):
    xmin, xmax, ymin, ymax = ext
    tx, ty, up = o[0], o[1], o[2]
    cx = (xmin + xmax) / 2
    return np.array([(tx - 100) / 100, (ty - 90) / 100, up, (cx - tx) / 50, (ymax - ty) / 50, (ymin - ty) / 50,
                     o[5], o[6]], dtype=np.float32)


def episode(args):
    name, i, start, extra = args
    env = E.PushEnv(seed=1000 + i, clip_start=start)
    t = time.time()
    if name == "scripted":
        info = run_scripted(env)
    elif name == "planner":
        info = run_planner(env, rng=np.random.default_rng(i))
    elif name == "random":
        rng = np.random.default_rng(i)
        done, info = env.status()
        while not done:
            _, done, info = env.step(rng.uniform(-E.STEP_MM, E.STEP_MM), rng.uniform(-E.STEP_MM, E.STEP_MM),
                                     bool(rng.random() < 0.3))
    elif name == "planner_wide":
        info = run_planner(env, n_cand=24, rng=np.random.default_rng(i), wide=True)
    elif name == "bc":
        import torch
        from bc_train import Net
        net = Net()
        net.load_state_dict(torch.load(extra))
        net.eval()
        info = run_bc(env, net)
    info["wall_s"] = round(time.time() - t, 1)
    info["start"] = [round(v, 1) for v in start]
    info["decisions"] = env.steps
    info["trace"] = env.trace
    return info


def main():
    from concurrent.futures import ProcessPoolExecutor
    name = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    hard = len(sys.argv) > 3 and sys.argv[3] == "hard"
    extra = os.path.join(HERE, "docs", "bc_policy.pt") if name == "bc" else None
    starts = E.starts(n, hard=hard)
    with ProcessPoolExecutor(4) as ex:
        res = list(ex.map(episode, [(name, i, s, extra) for i, s in enumerate(starts)]))
    rate = float(np.mean([r["success"] for r in res]))
    out = {"policy": name, "n": n, "success_rate": rate,
           "off_elsewhere": int(sum(r["off_elsewhere"] for r in res)),
           "median_wall_s": float(np.median([r["wall_s"] for r in res])),
           "median_s_per_decision": float(np.median([r["wall_s"] / max(r["decisions"], 1) for r in res])),
           "runs": res}
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    json.dump(out, open(os.path.join(HERE, "docs", f"policy_{name}{'_hard' if hard else ''}.json"), "w"), indent=1)
    print(name, f"{rate:.0%}", out["median_wall_s"], "s/episode")


if __name__ == "__main__":
    main()
