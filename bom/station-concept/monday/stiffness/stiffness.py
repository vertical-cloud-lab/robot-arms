"""How stiff the PiPER is at Monday's poses (#94), estimated from what already exists, before anyone pushes on it.

Monday chooses between version C (the clip pressed on while the fingers still hold it, whose teaching window shrinks
as the arm gets stiffer across the wall) and version A (let go first, so the arm's stiffness doesn't matter). The
runbook switches to A at 50 N/mm across the wall. Nobody had measured or estimated the arm's stiffness. This puts a
prior on it:

1. The servo, from PR #83's real-arm traces (54 CSVs on its branch: the joint targets sent, the joint readings and
   the motor currents at about 48 a second). Currents become torques with AgileX's own coefficients (pyAgxArm:
   4.725 N m/A on J1-J3, 0.779 on J4-J6), checked against MuJoCo Menagerie's gravity torques. How far a joint's
   reading falls behind its target per newton-metre of load is its servo stiffness, as far as its encoder sees.
2. What the encoders can't see (the gearboxes, bearings, links, gripper and sleeves) has no measurement on this arm.
   It is a range from published parts of the same torque class, cross-checked against the 15-19 Hz structural
   resonance IIT's group reports on a PiPER-L.
3. Both through the arm's Jacobian (piper_sdk's DH table, PR #114's 156 mm TCP) at C's let-go and press, A's
   let-go, C's rack pick, the motor's let-go and try 2's spot (where Monday pushes on it), as a Monte Carlo over the
   ranges: along C's wall, across it, and down.

Nothing here talks to an arm. PR #83's traces come from its branch with `git archive` (or --pr83 DIR).

    MUJOCO_GL=egl python monday/stiffness/stiffness.py      # a few seconds: stiffness.json, servo.png, estimate.png
"""
from __future__ import annotations

import argparse
import csv
import glob
import io
import json
import math
import os
import pathlib
import subprocess
import sys
import tarfile
import tempfile

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
MONDAY = HERE.parent
sys.path.insert(0, str(MONDAY.parent))

PR83_BRANCH = "origin/claude/issue-82-20261123-2331"
PR83_DIR = "PiPER Sandbox Scripts/Powder-Doser Workflow 1"
ARM_CONTROL = "PiPER Sandbox Scripts/Arm Control"
# AgileX's current-to-torque, output side: pyAgxArm/api/constants.py, torque = current x k x b x c, "piper" rows.
# piper_sdk 0.6.2's cal_effort uses k alone (1.18125 on J1-J3, 0.95844 on J4-J6); pyAgxArm adds the master's b = 4
# on J1-J3 and c = 0.813 on J4-J6. The gravity check below sides with pyAgxArm on J1-J3.
KT = np.array([1.18125 * 4.0] * 3 + [0.9576 * 0.813252] * 3)
KT_SDK = np.array([1.18125] * 3 + [0.95844] * 3)
TCP_MM = 156.0              # PR #114's TCP, flange to where the fingers hold the clip
RAMP_STEPS = ("pull out of the clips", "push into the clips")
SEED = 94
N_MC = 40000

# Ranges for what the logs can't see, N m/rad (log-uniform between the ends).
GEAR = {
    "J1-J3": (1500.0, 13000.0),   # Harmonic Drive CSF-17-50 K3 1.3e4 (34 N m peak, the class of J1-J3's +-32 N m)
                                  # at the stiff end; at the soft end a planetary module of the same torque, assumed
                                  # half CSF-14-50's K1 (3.4e3). No small planetary module publishes N m/rad.
    "J4-J6": (500.0, 5700.0),     # CSF-14-50 K3 5.7e3 (18 N m peak, over J4-J6's +-6.5 N m) at the stiff end
}
LINKS_N_MM = {"horizontal": (100.0, 600.0), "down": (200.0, 1000.0)}   # links, bearings, base, gripper, sleeves
# The servo as the encoders see it, N m/rad: from the outside loads in PR #83's traces (main(), "per step at the
# clips"), J1 and J4 by class. It is not a linear spring: a joint gives about 0.02-0.07 deg to any outside load,
# small or large, so small loads read soft (J5's ordinary pushes, 0.8 N m: about 700) and large ones stiff (J2's
# blocked push, 28 N m: 25,000). Monday's 5-10 N put 1-2.5 N m on J1 and J4, in between.
SERVO = {"J1-J3": (3000.0, 40000.0), "J4-J6": (700.0, 20000.0)}
TRY2 = "try 2: try 1's wall spot"
RESONANCE_HZ = (15.0, 19.0)   # iit-DLSLab/piper-ros2-dls, models/README.md: "the arm's ~15-19 Hz structural resonance"


# ----------------------------------------------------------------------------------------------- PR #83's data
def pr83_tree(path: str | None) -> pathlib.Path:
    """PR #83's workflow folder and Arm Control, from --pr83 or from its branch with git archive into /tmp."""
    if path:
        return pathlib.Path(path)
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=HERE, capture_output=True, text=True,
                          check=True).stdout.strip()
    out = pathlib.Path(tempfile.mkdtemp(prefix="pr83-", dir="/tmp"))
    tar = subprocess.run(["git", "archive", PR83_BRANCH, PR83_DIR, ARM_CONTROL], cwd=root, capture_output=True,
                         check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(out, filter="data")
    return out


def load_traces(tree: pathlib.Path) -> list[dict]:
    """Every arm.trace CSV: one dict per step (move), with t, q (read), tg (sent) in degrees and I in amps."""
    steps = []
    for f in sorted(glob.glob(str(tree / PR83_DIR / "session-*" / "**" / "traces" / "*.csv"), recursive=True)):
        with open(f) as fh:
            r = csv.reader(fh)
            next(r)
            rows = [row for row in r if row]
        name = [row[0] for row in rows]
        d = np.array([[float(x) for x in row[1:]] for row in rows])
        rel = os.path.relpath(f, tree / PR83_DIR)
        cut = [0] + [i for i in range(1, len(d)) if d[i, 0] < d[i - 1, 0] or name[i] != name[i - 1]] + [len(d)]
        for a, b in zip(cut[:-1], cut[1:]):
            steps.append(dict(file=rel, step=name[a], t=d[a:b, 0], q=d[a:b, 1:7], tg=d[a:b, 7:13], I=d[a:b, 13:19]))
    return steps


def reading_steps(steps: list[dict]) -> dict:
    """How the readings move when a joint moves slowly: in steps of about 0.1 deg, not the SDK's 0.001 deg units."""
    out = {}
    for j in range(6):
        jumps = []
        for s in steps:
            v = np.abs(np.gradient(s["tg"][:, j], s["t"])) if len(s["t"]) > 2 else np.zeros(len(s["t"]))
            dq = np.abs(np.diff(s["q"][:, j]))
            slow = (v[1:] > 0.05) & (v[1:] < 2.0) & (dq > 0)
            jumps += list(dq[slow])
        if len(jumps) > 20:
            jumps = np.array(jumps)
            out[f"J{j + 1}"] = dict(n=len(jumps), median_deg=round(float(np.median(jumps)), 3),
                                    share_under_0p05=round(float(np.mean(jumps < 0.05)), 3))
    return out


def windows(steps: list[dict], W: int, contact: bool | None) -> dict:
    """Means over W readings, sliding by W: target speed and acceleration, error (target - read), current, pose.
    contact True: only the pulls out of and pushes into the clips (8 mm/s, against the clips); False: every other
    move; None: all."""
    rows = []
    for s in steps:
        if contact is not None and (s["step"] in RAMP_STEPS) != contact:
            continue
        t, q, tg, I = s["t"], s["q"], s["tg"], s["I"]
        if len(t) < 3 * W:
            continue
        for k in range(W, len(t) - 2 * W, W):
            sl = slice(k, k + W)
            v = (tg[k + W] - tg[k]) / (t[k + W] - t[k])
            v0 = (tg[k] - tg[k - W]) / (t[k] - t[k - W])
            v1 = (tg[k + 2 * W] - tg[k + W]) / (t[k + 2 * W] - t[k + W])
            rows.append((v, (v1 - v0) / (2 * (t[k + W] - t[k])), (tg[sl] - q[sl]).mean(0), I[sl].mean(0),
                         q[sl].mean(0), s["step"] in RAMP_STEPS))
    return dict(v=np.array([r[0] for r in rows]), a=np.array([r[1] for r in rows]), e=np.array([r[2] for r in rows]),
                I=np.array([r[3] for r in rows]), q=np.array([r[4] for r in rows]),
                contact=np.array([r[5] for r in rows]))


def lsq(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    c, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ c
    s2 = float(r @ r / max(len(y) - X.shape[1], 1))
    se = np.sqrt(np.abs(np.diag(s2 * np.linalg.pinv(X.T @ X))))
    return c, se, 1.0 - float(r.var() / y.var()) if y.var() > 0 else 0.0


def k_from_slope(j: int, slope: float) -> float | None:
    """N m/rad from a slope of error (deg) on current (A), rounded; None if the slope isn't positive (no limit)."""
    return round(float(KT[j] / math.radians(slope))) if slope > 0 else None


# ----------------------------------------------------------------------------------------------- MuJoCo model
class Model:
    """Menagerie's PiPER (animate_station's pinned copy), arm only, with an extra mass on the gripper for the lab's
    sleeves and PR #10's camera mount (Menagerie's link6 is 1.2 kg; the mount's geoms there have no mass)."""

    def __init__(self, payload_kg: float = 0.15, payload_m: float = 0.06):
        import animate_station as st
        import mujoco
        self.mj = mujoco
        md = st.fetch_assets()
        self.m = mujoco.MjModel.from_xml_path(str(md / "piper.xml"))
        self.d = mujoco.MjData(self.m)
        self.l6 = self.m.body("link6").id
        self.payload = (payload_kg, payload_m)

    def gravity(self, q_deg, payload_kg=None) -> np.ndarray:
        mp, cp = self.payload if payload_kg is None else (payload_kg, self.payload[1])
        m, d, mj = self.m, self.d, self.mj
        d.qpos[:6] = np.radians(q_deg)
        d.qpos[6:] = 0
        d.qvel[:] = 0
        mj.mj_forward(m, d)
        tau = d.qfrc_bias[:6].copy()
        if mp:
            R = d.xmat[self.l6].reshape(3, 3)
            jac = np.zeros((3, m.nv))
            mj.mj_jac(m, d, jac, None, d.xpos[self.l6] + R[:, 2] * cp, self.l6)
            tau += jac[:, :6].T @ np.array([0.0, 0.0, 9.81 * mp])
        return tau

    def inertia_j1(self, q_deg) -> float:
        """The arm's inertia about J1 (kg m^2) at q, with the payload as a point mass."""
        m, d, mj = self.m, self.d, self.mj
        d.qpos[:6] = np.radians(q_deg)
        d.qpos[6:] = 0
        mj.mj_forward(m, d)
        M = np.zeros((m.nv, m.nv))
        mj.mj_fullM(m, d, M)
        R = d.xmat[self.l6].reshape(3, 3)
        p = d.xpos[self.l6] + R[:, 2] * self.payload[1]
        return float(M[0, 0] + self.payload[0] * (p[0] ** 2 + p[1] ** 2))


# ----------------------------------------------------------------------------------------------- kinematics
def dh_frames(UD, q_deg):
    T = np.eye(4)
    out = [T.copy()]
    for (a, alpha, th0, d), qi in zip(UD.DH, q_deg):
        ca, sa = math.cos(math.radians(alpha)), math.sin(math.radians(alpha))
        ct, st = math.cos(math.radians(th0 + qi)), math.sin(math.radians(th0 + qi))
        T = T @ np.array([[ct, -st, 0, a], [st * ca, ct * ca, -sa, -sa * d], [st * sa, ct * sa, ca, ca * d],
                          [0, 0, 0, 1]])
        out.append(T.copy())
    return out


def tcp_jacobian(UD, q_deg, tcp_mm=TCP_MM):
    """TCP (mm) and its Jacobian (mm/rad, 3x6) with piper_sdk's DH table: column i = z_i x (p - o_i)."""
    Ts = dh_frames(UD, q_deg)
    p = Ts[-1][:3, 3] + Ts[-1][:3, 2] * tcp_mm
    J = np.column_stack([np.cross(Ts[i + 1][:3, 2], p - Ts[i + 1][:3, 3]) for i in range(6)])
    return p, J


def ik_down(UD, xyz, j6=0.0, tcp_mm=TCP_MM):
    """Joints with the tool straight down (J4 = 0, J5 = 95 - J2 - J3) putting the TCP at xyz (mm)."""
    q = np.array([math.degrees(math.atan2(xyz[1], xyz[0])), 80.0, -50.0, 0.0, 65.0, j6])
    for _ in range(60):
        q[4] = 95.0 - q[1] - q[2]
        p, _ = tcp_jacobian(UD, q, tcp_mm)
        r_err = math.hypot(*xyz[:2]) - math.hypot(*p[:2])
        z_err = xyz[2] - p[2]
        if abs(r_err) + abs(z_err) < 1e-4:
            break
        Jn = np.zeros((2, 2))
        for k, i in enumerate((1, 2)):
            dq = q.copy()
            dq[i] += 1e-4
            dq[4] = 95.0 - dq[1] - dq[2]
            p2, _ = tcp_jacobian(UD, dq, tcp_mm)
            Jn[:, k] = [(math.hypot(*p2[:2]) - math.hypot(*p[:2])) / 1e-4, (p2[2] - p[2]) / 1e-4]
        q[1:3] += np.linalg.solve(Jn, [r_err, z_err])
    q[4] = 95.0 - q[1] - q[2]
    return [round(float(x), 3) for x in q]


def monday_poses(UD) -> dict:
    """Monday's poses from layout/pr114_check.json, plus the motor's let-go (C's deck: tips 0.3 mm over the seat,
    the runbook's 72.5 mm carry less 9.2 mm, at deck-turned-tab.json's motor seat)."""
    chk = json.loads((MONDAY / "layout" / "pr114_check.json").read_text())
    poses = {}
    want = {"turned-tab": ("wall: let go", "wall: bottom of the press", "rack: pick"), "as-drawn": ("wall: let go",)}
    for deck, places in want.items():
        for name in places:
            p = chk["decks"][deck]["places"][name]
            # C closes the fingers along the wall; A closes them across it (runbook, "Which version to build")
            wall = p["fingers_deg"] if deck == "turned-tab" else p["fingers_deg"] + 90.0
            poses[f"{'C' if deck == 'turned-tab' else 'A'}: {name}"] = dict(joints_deg=p["joints_deg"],
                                                                         wall_deg=wall)
    deck = json.loads((MONDAY / "layout" / "deck-turned-tab.json").read_text())
    seat = deck["pick_place_mm"]["motor seat"]
    tips_z = 72.5 - 9.2
    q = ik_down(UD, (seat[0], seat[1], tips_z + (162.0 - TCP_MM)))
    poses["C: motor let-go"] = dict(joints_deg=q, wall_deg=chk["decks"]["turned-tab"]["places"]["wall: let go"]
                                    ["fingers_deg"], note="IK here: straight down, tips 63.3 mm up at the seat")
    # try 2 pushes at try 1's wall spot: PR #114's wall test print at its WALL_EXPECTED (248, 25), the let-go its dry
    # run taught (claude/clip-step-real-arm, dry-run/poses.json, clip_release). There "along" is out and in (w/s)
    # and "across" is sideways (a/d), as the runbook pushes; C's wall runs 6 deg off out-and-in.
    poses[TRY2] = dict(joints_deg=[5.503, 84.446, -55.011, 0.0, 65.565, -25.997], wall_deg=None,
                       note="along = out and in (w/s), across = sideways (a/d)")
    return poses


def directions(p_mm, wall_deg) -> dict:
    w = math.radians(wall_deg)
    along = np.array([math.cos(w), math.sin(w), 0.0])
    across = np.array([-math.sin(w), math.cos(w), 0.0])
    az = math.atan2(p_mm[1], p_mm[0])
    return dict(along=along, across=across, down=np.array([0.0, 0.0, -1.0]),
                radial=np.array([math.cos(az), math.sin(az), 0.0]), tangential=np.array([-math.sin(az), math.cos(az), 0.0]))


# ----------------------------------------------------------------------------------------------- the estimate
def loguniform(rng, lo, hi, n):
    return np.exp(rng.uniform(math.log(lo), math.log(hi), n))


def monte_carlo(J_mm, dirs, servo_ranges, gear=True, n=N_MC, seed=SEED) -> dict:
    """Cartesian stiffness (N/mm) along each direction: joint compliances (servo, and with gear=True the gearbox)
    through J, plus the links' and gripper's own compliance. J in mm/rad, stiffness in N m/rad."""
    rng = np.random.default_rng(seed)
    Jm = J_mm / 1000.0
    cq = np.zeros((n, 6))
    for j in range(6):
        cq[:, j] = 1.0 / loguniform(rng, *servo_ranges[j], n)
        if gear:
            cq[:, j] += 1.0 / loguniform(rng, *GEAR["J1-J3" if j < 3 else "J4-J6"], n)
    k_h = loguniform(rng, *LINKS_N_MM["horizontal"], n) * 1000.0
    k_v = loguniform(rng, *LINKS_N_MM["down"], n) * 1000.0
    out = {}
    for name, u in dirs.items():
        g = (u @ Jm) ** 2                                       # m^2/rad^2 per joint
        c = cq @ g + (u[0] ** 2 + u[1] ** 2) / k_h + u[2] ** 2 / k_v    # m/N
        k = 1.0 / c / 1000.0                                    # N/mm
        out[name] = dict(median=float(np.median(k)), p10=float(np.percentile(k, 10)),
                         p90=float(np.percentile(k, 90)), p_ge_50=float(np.mean(k >= 50.0)),
                         p_le_10=float(np.mean(k <= 10.0)), samples=k)
    return out


def shares(J_mm, u, servo_mid, gear_mid, links_mid) -> dict:
    """Where the compliance along u comes from, at the middle of each range (geometric means)."""
    Jm = J_mm / 1000.0
    g = (u @ Jm) ** 2
    parts = {}
    for j in range(6):
        if g[j] > 1e-9:
            parts[f"J{j + 1} servo"] = g[j] / servo_mid[j]
            parts[f"J{j + 1} gearbox"] = g[j] / gear_mid[j]
    parts["links, gripper, base"] = (u[0] ** 2 + u[1] ** 2) / (links_mid[0] * 1000) + u[2] ** 2 / (links_mid[1] * 1000)
    tot = sum(parts.values())
    return {k: dict(share=round(v / tot, 3), n_mm=round(1.0 / v / 1000.0, 1)) for k, v in parts.items()} | {
        "total N/mm": round(1.0 / tot / 1000.0, 1)}


# ----------------------------------------------------------------------------------------------- figures
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
SERIES = ["#257de0", "#f47230", "#00b894", "#8e6bd8"]


def style(plt):
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.titlesize": 10, "axes.titleweight": "bold"})


def tidy(a):
    a.grid(color=GRID, lw=0.8)
    a.set_axisbelow(True)
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)


def figure_servo(steps, calib_pts, res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    style(plt)
    fig, ax = plt.subplots(1, 3, figsize=(15.5, 4.6), gridspec_kw={"width_ratios": [1.1, 1.0, 1.0]})
    # (a) a slow move: the target glides, the reading steps
    s = next(s for s in steps if s["file"].endswith("session-20261210/traces/run05.csv")
             and s["step"] == "pull out of the clips")
    k = s["t"] < 2.0
    a = ax[0]
    a.plot(s["t"][k], s["tg"][k, 1], color=SERIES[0], lw=2, label="J2 target sent")
    a.step(s["t"][k], s["q"][k, 1], where="post", color=INK, lw=1.4, label="J2 reading")
    a2 = a.twinx()
    a2.plot(s["t"][k], s["I"][k, 1] * KT[1], color=SERIES[1], lw=1.2, alpha=0.9, label="J2 torque (right)")
    a2.set_ylabel("J2 torque (N m)", color=SERIES[1])
    a2.tick_params(axis="y", colors=SERIES[1])
    for sp in ("top",):
        a2.spines[sp].set_visible(False)
    a.set_xlabel("time into the pull out of the clips (s)")
    a.set_ylabel("J2 (deg)")
    a.set_title("A slow move: the reading moves in 0.1 deg steps", loc="left")
    h1, l1 = a.get_legend_handles_labels()
    h2, l2 = a2.get_legend_handles_labels()
    a.legend(h1 + h2, l1 + l2, loc="lower left", frameon=False, fontsize=8)
    tidy(a)
    # (b) the one big outside load: leg 8's push came down on the clip
    s = next(s for s in steps if s["file"].endswith("session-20261210/cycles/traces/leg0008.csv")
             and s["step"] == "push into the clips")
    a = ax[1]
    T2 = s["I"][:, 1] * KT[1]
    e2 = s["tg"][:, 1] - s["q"][:, 1]
    k10 = np.convolve(e2, np.ones(10) / 10, mode="same")
    a.plot(s["t"], e2, color=INK2, lw=0.8, alpha=0.6, label="J2 target - reading")
    a.plot(s["t"][5:-5], k10[5:-5], color=INK, lw=1.8, label="the same, mean of 10")
    dT = T2 - T2[:25].mean()
    for K, ls in ((3000.0, (0, (4, 3))), (25000.0, (0, (1, 2)))):
        a.plot(s["t"], k10[5:30].mean() + np.degrees(dT / K), color=SERIES[3], lw=1.2, ls=ls,
               label=f"what a {K:,.0f} N m/rad servo would show")
    a2 = a.twinx()
    a2.plot(s["t"], T2, color=SERIES[1], lw=1.2, alpha=0.9)
    a2.set_ylabel("J2 torque (N m)", color=SERIES[1])
    a2.tick_params(axis="y", colors=SERIES[1])
    a2.spines["top"].set_visible(False)
    a.set_ylim(-0.1, 0.7)
    a.set_xlabel("time into the push (s): 2026-12-10, cycle leg 8")
    a.set_ylabel("J2 (deg)")
    a.set_title("28 N m of outside load moves J2 under 0.1 deg", loc="left")
    a.legend(loc="upper left", frameon=False, fontsize=7.5)
    tidy(a)
    # (c) current against Menagerie's gravity torque
    a = ax[2]
    for i, (j, col) in enumerate(((1, SERIES[0]), (2, SERIES[2]), (4, SERIES[3]))):
        g, I = calib_pts[j]
        a.scatter(g, I, s=5, alpha=0.25, color=col, edgecolor="none")
        xs = np.linspace(min(g.min(), 0), max(g.max(), 0), 2)
        a.plot(xs, xs / KT[j], color=col, lw=1.8, label=f"J{j + 1}: AgileX {KT[j]:.3g}, gravity fit "
               f"{res['gravity_fit'][f'J{j + 1}']['N_m_per_A']:.2f} N m/A")
        a.plot(xs, xs / KT_SDK[j], color=col, lw=1, ls=(0, (4, 3)))
    a.set_xlabel("gravity torque from Menagerie's PiPER + 0.15 kg (N m)")
    a.set_ylabel("motor current while moving (A)")
    a.set_title("Currents follow gravity: amps to newton-metres", loc="left")
    a.legend(loc="lower right", frameon=False, fontsize=7.5)
    a.text(0.02, 0.97, "dashed: piper_sdk 0.6.2's coefficient", transform=a.transAxes, fontsize=7.5, color=INK2,
           va="top")
    tidy(a)
    fig.text(0.01, 0.01, "PR #83's 54 real-arm traces (10-11 Dec 2026), means over 10 readings. Gravity torques: "
             "MuJoCo Menagerie's PiPER. monday/stiffness/stiffness.py", fontsize=7.5, color=INK2)
    fig.subplots_adjust(left=0.05, right=0.985, bottom=0.17, top=0.92, wspace=0.32)
    fig.savefig(path, dpi=90)
    plt.close(fig)


def figure_estimate(est, share_c, res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    style(plt)
    fig, ax = plt.subplots(1, 2, figsize=(15.5, 5.2), gridspec_kw={"width_ratios": [1.35, 1.0]})
    a = ax[0]
    rows = [("C: wall: let go", "across"), ("C: wall: let go", "along"), ("C: wall: let go", "down"),
            ("C: motor let-go", "across"), ("A: wall: let go", "across"),
            (TRY2, "across"), (TRY2, "along"), (TRY2, "down")]
    nice = {(TRY2, "across"): "try 2's spot, sideways (a/d)", (TRY2, "along"): "try 2's spot, out and in (w/s)",
            (TRY2, "down"): "try 2's spot, down"}
    labels = []
    for i, (pose, dname) in enumerate(rows):
        y = len(rows) - 1 - i
        for dy, scen, col in ((0.15, "encoders on the motors", SERIES[0]),
                              (-0.15, "encoders on the joints", SERIES[3])):
            r = est[scen][pose][dname]
            a.plot([r["p10"], r["p90"]], [y + dy, y + dy], color=col, lw=5, alpha=0.45, solid_capstyle="butt")
            a.scatter([r["median"]], [y + dy], color=col, s=36, zorder=3, edgecolor="white",
                      label=scen if i == 0 else None)
        labels.append(nice.get((pose, dname), f"{pose.replace('wall: ', '')}, {dname}"))
    for k, txt in ((2, "2 N/mm"), (10, "10 N/mm"), (50, "50 N/mm: go to A")):
        a.axvline(k, color=INK2, lw=1, ls=(0, (4, 3)))
        a.text(k * 1.04, len(rows) - 0.45, txt, fontsize=7.5, color=INK2)
    lo, hi = res["resonance_check"]["k_tangential_n_mm"]
    a.axvspan(lo, hi, color=SERIES[1], alpha=0.12, lw=0)
    a.text(math.sqrt(lo * hi), -0.75, "15-19 Hz mode, J1", fontsize=7.5, color=SERIES[1], ha="center")
    a.set_xscale("log")
    a.set_xlim(2, 400)
    a.set_xticks([2, 5, 10, 20, 50, 100, 200, 400])
    a.set_xticklabels(["2", "5", "10", "20", "50", "100", "200", "400"])
    a.minorticks_off()
    a.set_ylim(-0.9, len(rows) - 0.2)
    a.set_yticks(range(len(rows)))
    a.set_yticklabels(labels[::-1])
    a.set_xlabel("stiffness at the fingers (N/mm, log scale): dot the median, bar 10th to 90th percentile")
    a.set_title("The prior at Monday's poses", loc="left")
    a.legend(loc="lower left", frameon=False, fontsize=8)
    tidy(a)
    a = ax[1]
    items = [(k, v) for k, v in share_c.items() if k != "total N/mm" and v["share"] >= 0.01]
    items.sort(key=lambda kv: -kv[1]["share"])
    names = [k for k, _ in items]
    vals = [v["share"] * 100 for _, v in items]
    cols = [SERIES[0] if "gearbox" in k else SERIES[3] if "servo" in k else SERIES[2] for k in names]
    a.barh(range(len(names))[::-1], vals, color=cols, height=0.6)
    for i, (k, v) in enumerate(items):
        a.text(v["share"] * 100 + 1, len(names) - 1 - i, f"{v['share'] * 100:.0f} %  ({v['n_mm']:.0f} N/mm alone)",
               va="center", fontsize=8, color=INK)
    a.set_yticks(range(len(names))[::-1])
    a.set_yticklabels(names)
    a.set_xlim(0, 80)
    a.set_xlabel("share of the compliance (%)")
    a.set_title(f"Where it bends across C's wall ({share_c['total N/mm']:.0f} N/mm in all)", loc="left")
    a.text(0.98, 0.04, "encoders on the motors,\nevery range at its middle", transform=a.transAxes, ha="right",
           va="bottom", fontsize=8, color=INK2)
    tidy(a)
    fig.text(0.01, 0.01, "Servo: measured on PR #83's traces (J1, J4 by analogy). Gearboxes, links, gripper: assumed "
             "ranges (README). Jacobian: piper_sdk's DH, 156 mm TCP. monday/stiffness/stiffness.py",
             fontsize=7.5, color=INK2)
    fig.subplots_adjust(left=0.14, right=0.985, bottom=0.15, top=0.93, wspace=0.55)
    fig.savefig(path, dpi=90)
    plt.close(fig)


# ----------------------------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pr83", help="a checkout or export of PR #83's branch (default: git archive into /tmp)")
    args = ap.parse_args()
    tree = pr83_tree(args.pr83)
    sys.path.insert(0, str(tree / ARM_CONTROL))
    import Up_and_Down as UD   # piper_sdk's DH table, as PR #83 and PR #114 use it

    steps = load_traces(tree)
    files = sorted({s["file"] for s in steps})
    res: dict = {"_what": __doc__.split("\n\n")[0], "traces": dict(files=len(files), steps=len(steps),
                                                                  readings=int(sum(len(s["t"]) for s in steps)))}
    res["reading_steps"] = reading_steps(steps)

    # --- amps to newton-metres, against Menagerie's gravity
    model = Model()
    free = windows(steps, 10, contact=False)
    G = np.array([model.gravity(q) for q in free["q"]])
    res["gravity_fit"] = {}
    calib_pts = {}
    for j in (1, 2, 4):
        m = (np.abs(free["v"][:, j]) > 0.3) & (np.abs(free["a"][:, j]) < 20)
        out = {}
        for mp in (0.0, 0.15, 0.3):
            Gp = np.array([model.gravity(q, mp)[j] for q in free["q"][m]]) if mp != model.payload[0] else G[m, j]
            c, se, r2 = lsq(np.column_stack([Gp, np.sign(free["v"][m, j]), np.ones(m.sum())]), free["I"][m, j])
            out[f"payload {mp:g} kg"] = round(1.0 / c[0], 2)
            if mp == model.payload[0]:
                calib_pts[j] = (G[m, j], free["I"][m, j])
                fit = dict(N_m_per_A=round(1.0 / c[0], 2), friction_A=round(float(c[1]), 2), offset_A=round(
                    float(c[2]), 2), r2=round(r2, 3), n=int(m.sum()))
        res["gravity_fit"][f"J{j + 1}"] = fit | {"by payload": out, "AgileX pyAgxArm": round(float(KT[j]), 3),
                                                  "piper_sdk 0.6.2": KT_SDK[j]}

    # --- servo: error per load, gravity (compensated) and everything else (fed back)
    res["servo"] = {"_note": "free moves: the reading against gravity's share of the current (gravity_load) and the "
                             "rest (other_load), means over 10 readings with speed, direction and acceleration as the "
                             "other terms. gravity_load shows the firmware cancels gravity: no error for many N m. "
                             "other_load changes with the window (J2 and J5 turn negative at 25 and 50 readings), so it "
                             "is not used. The outside loads are 'per step at the clips': each pull out of the clips "
                             "and push into them on its own."}
    for j in (0, 1, 2, 4):
        m = np.abs(free["v"][:, j]) > 0.3
        g = G[m, j]
        cg, _, _ = lsq(np.column_stack([g, np.sign(free["v"][m, j]), np.ones(m.sum())]), free["I"][m, j])
        if np.abs(g).max() < 1e-6:
            cg[0] = 0.0
        I_g = cg[0] * g
        I_ng = free["I"][m, j] - I_g
        cols = [np.ones(m.sum()), free["v"][m, j], np.sign(free["v"][m, j]), free["a"][m, j], I_ng]
        if np.abs(I_g).max() > 1e-6:
            cols.append(I_g)
        c, se, _ = lsq(np.column_stack(cols), free["e"][m, j])
        row = dict(n=int(m.sum()), lag_s=round(float(c[1]), 4),
                   other_load=dict(slope_deg_per_A=round(float(c[4]), 4), se=round(float(se[4]), 4),
                                   K_N_m_per_rad=(k_from_slope(j, c[4])),
                                   K_95pct_low=(k_from_slope(j, c[4] + 2 * se[4])),
                                   load_sd_N_m=round(float(I_ng.std() * KT[j]), 2)))
        if len(cols) == 6:
            row["gravity_load"] = dict(slope_deg_per_A=round(float(c[5]), 4), se=round(float(se[5]), 4),
                                       K_N_m_per_rad=(k_from_slope(j, c[5])),
                                       K_95pct_low=(k_from_slope(j, c[5] + 2 * se[5])),
                                       load_range_N_m=[round(float(I_g.min() * KT[j]), 2),
                                                       round(float(I_g.max() * KT[j]), 2)])
        res["servo"][f"J{j + 1} free moves"] = row
    # outside loads: each pull out of the clips and push into them on its own (one direction, one speed), error on
    # current with the target's speed as the other term, means over 10 readings (0.2 s)
    per_step = {}
    for s in steps:
        if s["step"] not in RAMP_STEPS:
            continue
        t, q, tg, I = s["t"], s["q"], s["tg"], s["I"]
        k = np.where((t > 0.6) & (t < t[-1] - 0.6))[0]
        n = len(k) // 10
        if n < 8:
            continue
        idx = k[: n * 10].reshape(n, 10)
        e, Iw = (tg - q)[idx].mean(1), I[idx].mean(1)
        v = (tg[idx[:, -1]] - tg[idx[:, 0]]) / (t[idx[:, -1]] - t[idx[:, 0]])[:, None]
        blocked = s["file"].endswith("session-20261210/cycles/traces/leg0008.csv") and s["step"] == "push into the clips"
        kind = "leg 8's push, blocked on the clip" if blocked else s["step"]
        for j in (1, 2, 4):
            if np.ptp(Iw[:, j]) < 0.5:
                continue
            # a joint whose target stands still (J5 in some pushes) has no speed term
            X = [np.ones(n), Iw[:, j]] if np.ptp(v[:, j]) < 1e-3 else [np.ones(n), v[:, j], Iw[:, j]]
            c, se, _ = lsq(np.column_stack(X), e[:, j])
            per_step.setdefault(f"J{j + 1}: {kind}", []).append(
                dict(file=s["file"], slope=float(c[-1]), se=float(se[-1]),
                     torque_change_N_m=float(np.ptp(Iw[:, j]) * KT[j])))
    res["servo"]["per step at the clips"] = {
        key: dict(steps=len(v_), torque_change_N_m=round(float(np.median([x["torque_change_N_m"] for x in v_])), 1),
                  K_median_N_m_per_rad=k_from_slope(int(key[1]) - 1, float(np.median([x["slope"] for x in v_]))),
                  K_each=[k_from_slope(int(key[1]) - 1, x["slope"]) for x in v_])
        for key, v_ in sorted(per_step.items())}
    # the squeeze: the gripper closing on the clipped auger loads the wrist between two logged moves (no readings
    # in between); the biggest change of load on each joint, and how far its reading moved across it
    sq = []
    for a, b in zip(steps, steps[1:]):
        if a["file"] == b["file"] and a["step"] == "down to the auger" and b["step"] == "pull out of the clips":
            sq.append(((b["I"][:3].mean(0) - a["I"][-3:].mean(0)) * KT, b["q"][0] - a["q"][-1], a["file"]))
    if sq:
        res["squeeze"] = {}
        for j in range(6):
            big = max(sq, key=lambda x: abs(x[0][j]))
            res["squeeze"][f"J{j + 1}"] = dict(
                file=big[2], torque_change_N_m=round(float(big[0][j]), 2), reading_change_deg=round(float(big[1][j]), 2),
                K_at_least_N_m_per_rad=round(float(abs(big[0][j]) / math.radians(max(abs(big[1][j]), 0.11)))))

    # servo ranges for the estimate (N m/rad). The outside loads above give 3,000-45,000 on J2 and J3 (median of
    # the ordinary pushes about 4,700 on J2, the 28 N m blocked push 25,000) and 700-8,400 on J5 (its ordinary
    # pushes, 0.8 N m, and the blocked push, 3.3 N m). J1's and J4's only outside load is the squeeze (3.7 and
    # 1.5 N m, no change in their readings: at least 1,900 and 800), so J1 is taken as J1-J3's class (AgileX gives
    # J1-J3 the same coefficient), J4 as J4-J6's.
    servo = [SERVO["J1-J3"]] * 3 + [SERVO["J4-J6"]] * 3
    res["servo_ranges_used_N_m_per_rad"] = SERVO
    res["gear_ranges_assumed_N_m_per_rad"] = GEAR
    res["links_ranges_assumed_N_mm"] = LINKS_N_MM

    # --- poses, Jacobians, Monte Carlo
    poses = monday_poses(UD)
    est = {"encoders on the motors": {}, "encoders on the joints": {}}
    res["poses"] = {}
    gmid = [math.sqrt(GEAR["J1-J3" if j < 3 else "J4-J6"][0] * GEAR["J1-J3" if j < 3 else "J4-J6"][1]) for j in range(6)]
    smid = [math.sqrt(lo * hi) for lo, hi in servo]
    lmid = [math.sqrt(LINKS_N_MM["horizontal"][0] * LINKS_N_MM["horizontal"][1]),
            math.sqrt(LINKS_N_MM["down"][0] * LINKS_N_MM["down"][1])]
    share_c = None
    for name, p in poses.items():
        tcp, J = tcp_jacobian(UD, p["joints_deg"])
        if p["wall_deg"] is None:     # try 2: out and in from the arm's axis
            p["wall_deg"] = round(math.degrees(math.atan2(tcp[1], tcp[0])), 1)
        dirs = directions(tcp, p["wall_deg"])
        use = {k: dirs[k] for k in ("along", "across", "down")}
        entry = dict(joints_deg=p["joints_deg"], tcp_mm=[round(float(x), 1) for x in tcp],
                     reach_mm=round(float(math.hypot(tcp[0], tcp[1])), 1), wall_deg=p["wall_deg"],
                     lever_mm={d: {f"J{j + 1}": round(float(abs(u @ J[:, j])), 1) for j in range(6)
                                   if abs(u @ J[:, j]) > 0.5} for d, u in use.items()})
        if "note" in p:
            entry["note"] = p["note"]
        for scen, gear in (("encoders on the motors", True), ("encoders on the joints", False)):
            mc = monte_carlo(J, use, servo, gear=gear)
            est[scen][name] = mc
            entry[scen] = {d: {k: round(v, 3 if k.startswith("p_") else 1) for k, v in r.items() if k != "samples"}
                           for d, r in mc.items()}
        entry["middle_of_ranges"] = {d: shares(J, u, smid, gmid, lmid) for d, u in use.items()}
        if name == "C: wall: let go":
            share_c = entry["middle_of_ranges"]["across"]
        res["poses"][name] = entry

    # --- cross-check: a 15-19 Hz mode with J1 as the spring, at C's let-go
    qC = poses["C: wall: let go"]["joints_deg"]
    I1 = model.inertia_j1(qC)
    r = res["poses"]["C: wall: let go"]["reach_mm"] / 1000.0
    K1 = [I1 * (2 * math.pi * f) ** 2 for f in RESONANCE_HZ]
    res["resonance_check"] = dict(
        source="iit-DLSLab/piper-ros2-dls, ros2_ws/src/agx_arm_pd_g_controller/models/README.md: 'The rigid-body "
               "model does not represent the arm's ~15-19 Hz structural resonance.' (a PiPER-L; pose, joint and method "
               "not given)",
        inertia_about_J1_kg_m2=round(I1, 4), J1_total_N_m_per_rad=[round(k) for k in K1],
        k_tangential_n_mm=[round(k / r ** 2 / 1000.0, 1) for k in K1],
        reading="if that mode is the arm swinging about J1 at C's let-go pose, J1 as a whole (servo, gearbox, base) "
                "is that stiff; a mode at another pose or joint changes the number")

    # --- the decision
    c_across = res["poses"]["C: wall: let go"]
    dd = ("across", "along", "down")
    mc = {s: est[s]["C: wall: let go"] for s in est}
    t2 = {s: est[s][TRY2] for s in est}
    w_motor = 0.8   # a judgement (README): the evidence puts the encoders on the motors
    mix = {d: float(w_motor * mc["encoders on the motors"][d]["p_ge_50"]
                    + (1 - w_motor) * mc["encoders on the joints"][d]["p_ge_50"]) for d in dd}

    def pct(x, ps=(10, 50, 90), nd=2):
        return [round(float(np.percentile(x, p_)), nd) for p_ in ps]

    # the same Monte Carlo arm (the same draws) at both poses, so the ratio is per arm
    ratio = {s: {d: mc[s][d]["samples"] / t2[s][d]["samples"] for d in dd} for s in est}
    # PR #114's press stop: 2 A over the value before the press, on any joint. Which joint trips first, and at how
    # many newtons at the fingers, by direction (AgileX's coefficients; the gravity fit's in brackets)
    lev = c_across["lever_mm"]
    fit_kt = [KT[0], res["gravity_fit"]["J2"]["N_m_per_A"], res["gravity_fit"]["J3"]["N_m_per_A"],
              res["gravity_fit"]["J5"]["N_m_per_A"], res["gravity_fit"]["J5"]["N_m_per_A"],
              res["gravity_fit"]["J5"]["N_m_per_A"]]
    stop = {}
    for d in dd:
        f = {jn: (2.0 * KT[int(jn[1]) - 1] / (L / 1000.0), 2.0 * fit_kt[int(jn[1]) - 1] / (L / 1000.0))
             for jn, L in lev[d].items() if L > 20.0}
        first = min(f, key=lambda jn: f[jn][0])
        stop[d] = dict(trips_first=first, N_agilex=round(f[first][0], 1), N_gravity_fit=round(f[first][1], 1),
                       every_joint_N={jn: round(v[0], 1) for jn, v in f.items()})
    res["summary"] = dict(
        across_C_wall_let_go_n_mm={s: c_across[s]["across"] for s in est},
        along_C_wall_let_go_n_mm={s: c_across[s]["along"] for s in est},
        down_C_wall_let_go_n_mm={s: c_across[s]["down"] for s in est},
        p_ge_50_if_80pct_on_motors={d: round(v, 3) for d, v in mix.items()},
        C_let_go_push_mm={s: {d: {f"{F:g} N": pct(F / mc[s][d]["samples"]) for F in (5.0, 10.0)} for d in dd}
                          for s in est},
        try2_push_mm={s: {d: {f"{F:g} N": pct(F / t2[s][d]["samples"]) for F in (5.0, 10.0)} for d in dd}
                      for s in est},
        try2_n_mm={s: {d: pct(t2[s][d]["samples"], nd=1) for d in dd} for s in est},
        C_over_try2={s: {d: pct(ratio[s][d]) for d in dd} for s in est},
        push_note="mm at the fingers for 5 N and 10 N, and N/mm: 10th, 50th and 90th percentile. At try 2's spot "
                  "(try 1's wall, 249 mm out) 'across' is sideways (a/d) and 'along' out and in (w/s). C_over_try2: "
                  "multiply what try 2 measures by this to get C's let-go (241 mm out, the wall 6 deg off out and in)",
        press_stop_2A=stop,
        press_stop_note="PR #114's PRESS_STOP_A is a 2 A rise on any joint. Newtons at the fingers at C's let-go "
                        "for a push in each direction, from the levers above: J4 and J5 have about a sixth of "
                        "J1-J3's newton-metres per amp on similar levers",
        try2_wrist_load={f"{F:g} N": {d: dict(joint=jn, N_m=round(F * L / 1000.0, 2),
                                              A_agilex=round(F * L / 1000.0 / KT[int(jn[1]) - 1], 1),
                                              A_gravity_fit=round(F * L / 1000.0 / res["gravity_fit"]["J5"]["N_m_per_A"], 1))
                                      for d, jn in (("across", "J4"), ("along", "J5"))
                                      for L in [res["poses"][TRY2]["lever_mm"][d][jn]]}
                          for F in (5.0, 10.0)},
        try2_wrist_note="the wrist's load from try 2's pushes. piper_sdk issue #120 (firmware S-V1.8-6) has J5 slipping "
                        "at 3.7 A or less under outside torque, with the reading still on its target",
        encoders_weight_on_motors=w_motor,
        encoders_evidence=[
            "piper_sdk issue #120: under outside torque the joint slips while its reported angle keeps tracking the "
            "target; the reporter infers the runtime position comes from the rotor, with an output-side absolute "
            "reference read only at boot or a 0x150 reset",
            "DexWrist (arXiv 2507.01008, sec. V-A): the PiPER 'has six DOFs and highly backdrivable QDD joints', the "
            "kind that usually has one encoder, on the motor",
            "resonance_check above: a 15-19 Hz mode fits the encoders-on-the-motors case"],
        play_note="not in the numbers. Across C's wall J1 and J4 carry no gravity, so their gearboxes' play is free. "
                  "Joint modules of this size quote 9-15 arcmin of backlash (CubeMars AK80-9: 11-15), about +-0.35-0.5 "
                  "mm at the fingers per joint; nobody has measured the PiPER's")
    out = HERE / "stiffness.json"
    out.write_text(json.dumps(res, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))
    figure_servo(steps, calib_pts, res, HERE / "servo.png")
    figure_estimate(est, share_c, res, HERE / "estimate.png")
    for s in est:
        for d in ("across", "along", "down"):
            r_ = c_across[s][d]
            print(f"C let-go, {s}, {d}: median {r_['median']:.1f} N/mm (10-90 % {r_['p10']:.1f}-{r_['p90']:.1f}), "
                  f"P(>= 50) {r_['p_ge_50']:.2f}")
    print("wrote", out, HERE / "servo.png", HERE / "estimate.png")


if __name__ == "__main__":
    main()
