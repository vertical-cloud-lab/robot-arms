"""Joint torques for Monday's two steps (#94): the arm's own weight, the part it carries, how fast it moves, and the
press that snaps the clip on, along the plan cell.py runs in MuJoCo.

animate_station's arm follows its joint targets kinematically, so the simulation itself says nothing about
torque. Here the recorded joint path is smoothed (Savitzky-Golay, 0.2 s) for velocity and acceleration, and
mujoco.mj_inverse gives the torque each joint needs for the arm alone (Menagerie's link masses, contacts and welds
off). The part in the hand adds J_com^T m g at its centre of mass. The press adds J_tip^T F at the fingertips'
middle, F straight down on the part. Menagerie's own actuator limits (100 N m on every joint) are placeholders,
not AgileX's ratings, so the useful comparisons are between steps and against the press, and the Monday
measurement that turns these into a current limit is in the runbook (press on a kitchen scale and log the amps).

    python monday/torques.py [--layout-json monday/layout/search.json] [--tab as drawn|turned]
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cell                                   # noqa: E402
import animate_station as st                  # noqa: E402
import mujoco                                 # noqa: E402

PRESS_N = (10.0, 20.0, 40.0)
GRIP_N = 16.0          # PR #114's GRIP_EFFORT_NM 2.0 of piper_sdk's 0-5, where 5 is about 40 N
G = 9.81


class _Frames(list):
    """sim.frames that also notes which part the hand holds in each frame."""

    def __init__(self, sim):
        super().__init__()
        self.sim = sim

    def append(self, f):
        f["held"] = self.sim.held
        super().append(f)


def smooth_derivs(Q: np.ndarray, dt: float, win_s: float = 0.2) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    from scipy.signal import savgol_filter
    w = max(5, int(round(win_s / dt)) | 1)
    Qs = savgol_filter(Q, w, 3, axis=0)
    V = savgol_filter(Q, w, 3, deriv=1, delta=dt, axis=0)
    A = savgol_filter(Q, w, 3, deriv=2, delta=dt, axis=0)
    return Qs, V, A


def tip_point(m, d) -> np.ndarray:
    """The fingertips' middle: the TCP site moved 20 mm on along the gripper's axis (cell.patch puts it there)."""
    s = m.site("tcp").id
    R = d.site_xmat[s].reshape(3, 3)
    return d.site_xpos[s] + R[:, 2] * 0.020


def analyse(layout: dict, label: str, fps: int = 50) -> dict:
    key = f"_tq_{label}"
    cell.LAYOUTS[key] = layout
    cell.configure(layout)
    m = cell.build(cell.SLEEVE_MM, 0.0)
    sim = st.Sim(m, fps)
    sim.frames = _Frames(sim)
    sim.keep = 1
    cell.plan(sim, layout["steps"])
    n = len(sim.frames)
    dt = 1.0 / fps * 1.0                       # the plan's own time (animate_station plays it back faster)
    qadr = np.array(sim.arm.qadr)
    dadr = np.array(sim.arm.dadr) if hasattr(sim.arm, "dadr") else np.array(
        [m.jnt_dofadr[m.joint(f"joint{i + 1}").id] for i in range(6)])
    Q = np.array([f["qpos"][qadr] for f in sim.frames])
    Qs, V, A = smooth_derivs(Q, dt)
    # the arm alone: no contacts, no constraints
    m2 = cell.build(cell.SLEEVE_MM, 0.0)
    m2.opt.disableflags |= int(mujoco.mjtDisableBit.mjDSBL_CONTACT) | int(mujoco.mjtDisableBit.mjDSBL_CONSTRAINT)
    m2.body_gravcomp[:] = 0.0                  # the scene floats the arm (gravcomp): here it carries its own weight
    d2 = mujoco.MjData(m2)
    parts = {nm: m2.body(nm).id for nm in ("motor", "clip", "plate")}
    mass = {nm: float(m2.body_subtreemass[b]) for nm, b in parts.items()}
    tau_static = np.zeros((n, 6))
    tau_dyn = np.zeros((n, 6))
    jacp = np.zeros((3, m2.nv))
    for k, f in enumerate(sim.frames):
        d2.qpos[:] = f["qpos"]
        d2.qpos[qadr] = Qs[k]
        for which, (v, a) in (("static", (0 * V[k], 0 * A[k])), ("dyn", (V[k], A[k]))):
            d2.qvel[:] = 0
            d2.qacc[:] = 0
            d2.qvel[dadr] = v
            d2.qacc[dadr] = a
            mujoco.mj_inverse(m2, d2)
            tau = d2.qfrc_inverse[dadr].copy()
            held = f.get("held")
            if held in parts:
                mujoco.mj_jac(m2, d2, jacp, None, d2.xipos[parts[held]], m2.body("link6").id)
                tau += jacp[:, dadr].T @ np.array([0, 0, mass[held] * G])
            (tau_static if which == "static" else tau_dyn)[k] = tau
    # the press: at the clip's seat, the fingertips straight down on the cap (and, for comparison, on the motor)
    press = {}
    steps = [f["ui"].get("step") for f in sim.frames]
    for part, step in (("clip", "3"), ("motor", "2")):
        idx = [k for k, s in enumerate(steps) if s == step]
        if not idx:
            continue
        # where the part goes on: the frames over its seat in the plate, and of those the lowest
        seat = np.r_[st.NEST, st.NEST_H] + st.rotz(st.NEST_YAW) @ (st.CLIP_ORIGIN if part == "clip"
                                                                   else st.MOTOR_IN_PLATE)
        near, zs = [], []
        for k in idx:
            d2.qpos[:] = sim.frames[k]["qpos"]
            mujoco.mj_kinematics(m2, d2)
            tcp = d2.site_xpos[m2.site("tcp").id]
            if np.hypot(*(tcp[:2] - seat[:2])) < 0.004:
                near.append(k)
                zs.append(tcp[2])
        k0 = near[int(np.argmin(zs))]
        d2.qpos[:] = sim.frames[k0]["qpos"]
        d2.qvel[:] = 0
        d2.qacc[:] = 0
        mujoco.mj_forward(m2, d2)
        p = tip_point(m2, d2)
        body = m2.body("link6").id
        mujoco.mj_jac(m2, d2, jacp, None, p, body)
        J = jacp[:, dadr]
        press[part] = {f"{F:g} N": [round(float(v), 2) for v in np.abs(J.T @ np.array([0, 0, F])) + 0]
                       for F in PRESS_N}
        press[part]["gravity at that pose"] = [round(float(v), 2) for v in tau_static[k0]]
        press[part]["tip_xyz_mm"] = [round(float(v) * 1000, 1) for v in p]
        press[part]["J5_deg"] = round(math.degrees(sim.frames[k0]["qpos"][qadr[4]]), 1)
    # grip against slip: the hand's peak acceleration while it holds each part, and the friction the sleeves must
    # give. PR #114 grips at piper_sdk effort 2 of 5 (5 is about 40 N, so about 16 N), friction 0.3 is a low guess
    # for printed PLA on the motor's steel and on PETG.
    P = np.zeros((n, 3))
    for k, f in enumerate(sim.frames):
        d2.qpos[:] = f["qpos"]
        d2.qpos[qadr] = Qs[k]
        mujoco.mj_kinematics(m2, d2)
        P[k] = d2.site_xpos[m2.site("tcp").id]
    from scipy.signal import savgol_filter
    w = max(5, int(round(0.2 / dt)) | 1)
    Acc = savgol_filter(P, w, 3, deriv=2, delta=dt, axis=0)
    slip = {}
    for part in ("motor", "clip"):
        idx = [k for k, f in enumerate(sim.frames) if f.get("held") == part]
        if not idx:
            continue
        a = Acc[idx]
        need = mass[part] * np.linalg.norm(a + np.array([0, 0, G]), axis=1).max()
        grip_n, mu = GRIP_N, 0.3
        slip[part] = {"peak_accel_m_s2": round(float(np.linalg.norm(a, axis=1).max()), 2),
                      "force_to_hold_N": round(float(need), 3), "grip_N": grip_n, "friction": mu,
                      "safety_factor": round(2 * mu * grip_n / float(need), 1)}
    by_step = {}
    for s in sorted(set(steps) - {"", None, "end"}):
        idx = [k for k, x in enumerate(steps) if x == s]
        by_step[s] = {"static_max_Nm": [round(float(v), 2) for v in np.abs(tau_static[idx]).max(0)],
                      "with_motion_max_Nm": [round(float(v), 2) for v in np.abs(tau_dyn[idx]).max(0)],
                      "peak_speed_deg_s": [round(float(v), 1) for v in np.degrees(np.abs(V[idx])).max(0)]}
    return {"layout": label, "fps": fps, "frames": n, "masses_kg": {k: round(v, 4) for k, v in mass.items()},
            "by_step": by_step, "press_Nm_per_joint": press, "grip_slip": slip,
            "series": {"t": [round(k * dt, 3) for k in range(n)], "static": tau_static.round(3).tolist(),
                       "dyn": tau_dyn.round(3).tolist(), "step": steps}}


def figure(results: list[dict], path: pathlib.Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(len(results), 1, figsize=(10, 3.4 * len(results)), squeeze=False)
    cols = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]
    for ax, r in zip(axes[:, 0], results):
        t = np.array(r["series"]["t"])
        S, D = np.array(r["series"]["static"]), np.array(r["series"]["dyn"])
        for j in range(6):
            ax.plot(t, D[:, j], color=cols[j], lw=1.2, label=f"J{j + 1}")
            ax.plot(t, S[:, j], color=cols[j], lw=0.8, ls="--")
        st_ = r["series"]["step"]
        for k in range(1, len(st_)):
            if st_[k] != st_[k - 1]:
                ax.axvline(t[k], color="0.75", lw=0.8)
                ax.text(t[k], ax.get_ylim()[1] if k else 0, f" step {st_[k]}", va="top", fontsize=8, color="0.4")
        ax.set_ylabel("joint torque (N m)")
        ax.set_title(f"{r['layout']}: solid with motion, dashed held still", fontsize=10)
        ax.grid(alpha=0.3)
    axes[0, 0].legend(ncol=6, fontsize=8, loc="lower left")
    axes[-1, 0].set_xlabel("time in the plan (s)")
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--layouts", nargs="*", default=["layout/search.json", "layout/search-turned-tab.json",
                                                      "layout/search-j6-60.json"])
    a = ap.parse_args()
    results = []
    import layout_search as ls
    for rel in a.layouts:
        _, layout = ls.chosen(HERE / rel)
        layout["name"] = rel
        r = analyse(layout, f"clip tab {layout['tab']}, J6 to {layout['j6'][1]:+.0f}")
        results.append(r)
        print(json.dumps({k: r[k] for k in ("layout", "masses_kg", "by_step", "press_Nm_per_joint", "grip_slip")}),
              flush=True)
    out = HERE / "torques"
    out.mkdir(exist_ok=True)
    (out / "torques.json").write_text(json.dumps({"_method": __doc__, "results": results}, indent=1))
    figure(results, out / "torques.png")


if __name__ == "__main__":
    main()
