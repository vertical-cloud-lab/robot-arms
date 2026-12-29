"""How hard each joint of the lab's PiPER must push to hold itself up, fitted to workflow 1's own
50 Hz traces. Workflow 1.1's impedance control feeds this forward (t_ref), so a soft spring
doesn't sag under the arm's weight.

    python gravity.py fit TRACES...   # fit, write gravity_fit.json (and report held-out RMS)
    python gravity.py check [TRACES]  # print per-joint RMS, draw docs/gravity_fit.png

    import gravity
    g = gravity.Gravity.load()        # gravity_fit.json next to this file
    g.torque(q_deg)                   # 6 holding torques, piper_sdk "effort" N.m
    g.torque(q_deg, holding=True)     # ... with the auger in the gripper
    g.friction(qd_deg_s)              # Coulomb + viscous, same units (for reference)

TRACES are workflow 1's traces/leg*.csv (step, t_s, q1..q6_deg, target1..6_deg, j1..j6_a), folders
of them, or the traces.tar.xz archives. They are on PR #83's branch, not on main:
    git fetch origin claude/issue-82-20261123-2331
    git archive FETCH_HEAD "PiPER Sandbox Scripts/Powder-Doser Workflow 1" | tar -x -C /tmp/pr83
    python gravity.py fit "/tmp/pr83/PiPER Sandbox Scripts/Powder-Doser Workflow 1/session-2026121"*

The model is physical, not a black box. Each link i (DH frame i, piper_sdk's modified-DH table from
Up_and_Down.DH) has a mass m_i and a centre of mass r_i, so its potential energy is
    V_i = g (m_i p_i,z + (R_i (m_i r_i))_z),
linear in (m_i, m_i r_i). The torque that holds joint j still is dV/dq_j, and for a revolute joint
j <= i, dp_i/dq_j = z_j x (p_i - o_j) and d(R_i r)/dq_j = z_j x (R_i r). So the holding torques are
    tau(q) = Y(q) theta,   Y: 6 x 28 (24 link parameters + 4 for the auger, which rides on link 6
                                      and counts only while it's held),
and theta is ONE set of masses and mass moments shared by all six joints. Many directions of theta
can't be seen from these poses (link 1 turns about a vertical axis, so its weight never loads a
joint; links' moments along their own joint axes don't either): the fit is a ridge (min-norm)
solve on the singular values, which leaves those at zero.

What the fit adds per joint: a constant offset (the current a joint draws whatever the pose), and
Coulomb (tanh(qd / 0.5 deg/s)) and viscous friction, used to fit but kept out of torque() (J4 never
moves in workflow 1, so it gets none). It uses only samples where nothing touches the arm (no pull,
push or close, and not the lift out of the box, where the wrist still carries the grasp's load),
from 0.3 s into each move, with the commanded acceleration under 30 deg/s^2 (inertia isn't
modelled). Every 5th leg is held out to measure the error.

Units: what the arm reports. piper_sdk's "effort" is motor current x 1.18125 N.m/A (J1-J3) or
x 0.95844 N.m/A (J4-J6) (GetArmHighSpdInfoMsgs). Whether MIT mode's t_ref (JointMitCtrl) means the
same N.m is NOT verified: check it with the arm powered before feeding this forward
(README, "First powered test").
"""
import csv
import datetime as dt
import glob
import io
import json
import math
import os
import sys
import tarfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FIT = os.path.join(HERE, "gravity_fit.json")
G = 9.81
EFFORT_NM_PER_A = (1.18125, 1.18125, 1.18125, 0.95844, 0.95844, 0.95844)  # piper_sdk cal_effort

try:  # the lab's shared arm code: the same DH table every script uses
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Arm Control"))
    import Up_and_Down as _UD  # noqa: E402
    DH = [tuple(float(v) for v in row) for row in _UD.DH]
except Exception:  # noqa: BLE001 (standalone copy: piper_sdk's table, dh_is_offset = 1)
    DH = [(0, 0, 0, 123), (0, -90, -172.22, 0), (285.03, 0, -102.78, 0),
          (-21.98, 90, 0, 250.75), (0, -90, 0, 0), (0, 90, 0, 91)]

P = 28                  # 6 links x (m, m rx, m ry, m rz) + the auger's 4
COULOMB_DEG_S = 0.5     # tanh's width for Coulomb friction, deg/s
VISCOUS_PER = 10.0      # viscous friction is fitted per 10 deg/s

# Workflow 1's moves where nothing touches the arm, and whether the auger is in the gripper then.
# (The pull, the push and every close are left out: contact.)
# "lift out of the box" is left out too: the wrist still carries part of the load it took on as
# the fingers closed in the box (up to 1.7 A on J5, workflow 1's settings.SPIKE_STOP_A note).
HOLDING_STEPS = ("lower into the box", "carry to the box", "carry to the clips", "lift",
                 "lower over the clips", "lower")
EMPTY_STEPS = ("down to the auger", "down to the auger in the box", "rise from the box",
               "rise from the clips", "down", "over the auger in the box", "above the auger")
SKIP_S = 0.3            # leave out each move's first 0.3 s
MAX_ACCEL_DEG_S2 = 30.0  # and samples where any joint is asked to accelerate harder than this


# ---------------------------------------------------------------- the regressor
def _frames(Q):
    """Rotations (N,6,3,3) and origins (N,6,3, metres) of DH frames 1..6 for joint angles Q (N,6)."""
    Q = np.atleast_2d(np.asarray(Q, float))
    n = len(Q)
    T = np.broadcast_to(np.eye(4), (n, 4, 4)).copy()
    Rs, Os = np.zeros((n, 6, 3, 3)), np.zeros((n, 6, 3))
    for j, (a, alpha, theta0, d) in enumerate(DH):
        ca, sa = math.cos(math.radians(alpha)), math.sin(math.radians(alpha))
        th = np.radians(theta0 + Q[:, j])
        ct, st = np.cos(th), np.sin(th)
        L = np.zeros((n, 4, 4))
        L[:, 0, 0], L[:, 0, 1], L[:, 0, 3] = ct, -st, a / 1000.0
        L[:, 1, 0], L[:, 1, 1], L[:, 1, 2], L[:, 1, 3] = st * ca, ct * ca, -sa, -sa * d / 1000.0
        L[:, 2, 0], L[:, 2, 1], L[:, 2, 2], L[:, 2, 3] = st * sa, ct * sa, ca, ca * d / 1000.0
        L[:, 3, 3] = 1.0
        T = T @ L
        Rs[:, j], Os[:, j] = T[:, :3, :3], T[:, :3, 3]
    return Rs, Os


def regressor_batch(Q, holding=None):
    """Y (N, 6, P) for joint angles Q (N, 6, deg): holding torques = Y @ theta (N.m)."""
    Q = np.atleast_2d(np.asarray(Q, float))
    n = len(Q)
    hold = np.zeros(n) if holding is None else np.broadcast_to(np.asarray(holding, float), (n,))
    Rs, Os = _frames(Q)
    Y = np.zeros((n, 6, P))
    for j in range(6):
        zj, oj = Rs[:, j, :, 2], Os[:, j]
        for i in range(j, 6):
            Y[:, j, 4 * i] = G * np.cross(zj, Os[:, i] - oj)[:, 2]
            for k in range(3):
                Y[:, j, 4 * i + 1 + k] = G * np.cross(zj, Rs[:, i, :, k])[:, 2]
        # the auger rides on link 6 (its own 4 parameters, counted only while held)
        Y[:, j, 24] = G * np.cross(zj, Os[:, 5] - oj)[:, 2] * hold
        for k in range(3):
            Y[:, j, 25 + k] = G * np.cross(zj, Rs[:, 5, :, k])[:, 2] * hold
    return Y


def regressor(q_deg, holding=False):
    """Y (6, P) at one pose (deg): tau_hold = Y @ theta, in N.m, theta = 6 x (m, m rx, m ry, m rz)
    in kg and kg.m (DH frames 1..6), then the auger's 4 (zero unless holding)."""
    return regressor_batch([q_deg], [1.0 if holding else 0.0])[0]


def potential(q_deg, theta, holding=False):
    """The arm's potential energy (J) for parameters theta: regressor()'s integral (for tests)."""
    Rs, Os = _frames([q_deg])
    v = 0.0
    for i in range(6):
        v += G * (theta[4 * i] * Os[0, i, 2] + (Rs[0, i] @ theta[4 * i + 1:4 * i + 4])[2])
    if holding:
        v += G * (theta[24] * Os[0, 5, 2] + (Rs[0, 5] @ theta[25:28])[2])
    return v


def friction_features(qd_deg_s):
    """(..., 6, 3): Coulomb, viscous and a constant, per joint."""
    qd = np.asarray(qd_deg_s, float)
    return np.stack([np.tanh(qd / COULOMB_DEG_S), qd / VISCOUS_PER, np.ones_like(qd)], -1)


# ---------------------------------------------------------------- the model
class Gravity:
    """Holding torques (piper_sdk effort, N.m) of the lab's PiPER. torque() is all zeros until a
    fit is loaded (fitted False)."""

    def __init__(self, theta=None, sign=None, coulomb=None, viscous=None, offset=None,
                 rms_a=None, note="", meta=None):
        self.theta = np.zeros(P) if theta is None else np.asarray(theta, float)
        self.sign = np.ones(6) if sign is None else np.asarray(sign, float)
        self.coulomb = np.zeros(6) if coulomb is None else np.asarray(coulomb, float)
        self.viscous = np.zeros(6) if viscous is None else np.asarray(viscous, float)
        self.offset = np.zeros(6) if offset is None else np.asarray(offset, float)
        self.rms_a = [None] * 6 if rms_a is None else list(rms_a)
        self.note = note
        self.meta = meta or {}
        self.fitted = theta is not None

    def torque(self, q_deg, holding=False):
        """The torque each joint draws to hold still at q (deg), effort N.m (J1..J6): gravity in
        the arm's own sign convention plus each joint's constant offset. Friction not included."""
        if not self.fitted:
            return [0.0] * 6
        tau = self.sign * (regressor(q_deg, holding) @ self.theta) + self.offset
        return [float(v) for v in tau]

    def torque_batch(self, Q, holding=None):
        """torque() for many poses: (N, 6) array."""
        if not self.fitted:
            return np.zeros((len(np.atleast_2d(Q)), 6))
        return (regressor_batch(Q, holding) @ self.theta) * self.sign + self.offset

    def friction(self, qd_deg_s):
        """Coulomb + viscous friction at joint speeds qd (deg/s), effort N.m (J1..J6)."""
        qd = np.asarray(qd_deg_s, float)
        f = self.coulomb * np.tanh(qd / COULOMB_DEG_S) + self.viscous * qd / VISCOUS_PER
        return [float(v) for v in f]

    def friction_batch(self, QD):
        """friction() for many speed vectors: (N, 6) array."""
        QD = np.atleast_2d(np.asarray(QD, float))
        return self.coulomb * np.tanh(QD / COULOMB_DEG_S) + self.viscous * QD / VISCOUS_PER

    def current(self, q_deg, holding=False):
        """torque() as motor current (A)."""
        return [t / k for t, k in zip(self.torque(q_deg, holding), EFFORT_NM_PER_A)]

    @classmethod
    def load(cls, path=None):
        path = path or DEFAULT_FIT
        if not os.path.exists(path):
            return cls(note=f"no fit: {os.path.basename(path)} is missing, so torque() is zero")
        with open(path) as f:
            d = json.load(f)
        return cls(d["theta"], d["sign"], d["coulomb"], d["viscous"], d["offset"], d.get("rms_a"),
                   d.get("note", ""), d)

    def save(self, path=None):
        path = path or DEFAULT_FIT
        d = dict(self.meta)
        d.update({"theta": [round(float(v), 7) for v in self.theta],
                  "sign": [int(v) for v in self.sign],
                  "coulomb": [round(float(v), 5) for v in self.coulomb],
                  "viscous": [round(float(v), 5) for v in self.viscous],
                  "offset": [round(float(v), 5) for v in self.offset],
                  "rms_a": [None if v is None else round(float(v), 4) for v in self.rms_a],
                  "note": self.note})
        with open(path, "w") as f:
            json.dump(d, f, indent=1)
            f.write("\n")


# ---------------------------------------------------------------- reading traces
def _read_csv(f):
    rows = list(csv.reader(f))
    if not rows or rows[0][:2] != ["step", "t_s"]:
        return [], np.zeros((0, 19))
    rows = [r for r in rows[1:] if len(r) >= 20]
    return [r[0] for r in rows], np.array([[float(x) for x in r[1:20]] for r in rows])


def iter_legs(paths):
    """(name, labels, array) for every leg in paths: csv files, folders of them, globs, or
    traces.tar.xz archives (read in place; nothing is extracted)."""
    for path in paths:
        hits = sorted(glob.glob(path)) or [path]
        for p in hits:
            if os.path.isdir(p):
                yield from iter_legs(sorted(glob.glob(os.path.join(p, "*.csv")))
                                     + sorted(glob.glob(os.path.join(p, "traces", "*.csv"))))
            elif p.endswith((".tar.xz", ".tar.gz", ".tar")):
                with tarfile.open(p) as tf:
                    for m in sorted(tf.getmembers(), key=lambda m: m.name):
                        if m.isfile() and m.name.endswith(".csv"):
                            text = io.TextIOWrapper(tf.extractfile(m), encoding="utf-8")
                            yield (f"{p}:{m.name}",) + _read_csv(text)
            elif p.endswith(".csv"):
                with open(p, newline="") as f:
                    yield (p,) + _read_csv(f)


def _deriv(x, t, h=3):
    """Central difference over +-h samples (+-60 ms at 50 Hz): smooth enough for 0.01 deg data."""
    n = len(t)
    a, b = np.clip(np.arange(n) - h, 0, n - 1), np.clip(np.arange(n) + h, 0, n - 1)
    dt_ = (t[b] - t[a])[:, None]
    with np.errstate(invalid="ignore", divide="ignore"):
        d = (x[b] - x[a]) / dt_
    return np.nan_to_num(d)


def samples(paths):
    """Every usable sample: dict of arrays q, qd, amps, holding, leg (index), label, t_leg (s
    since the leg's first traced move, moves laid end to end), plus the list of leg names."""
    out = {k: [] for k in ("q", "qd", "amps", "holding", "leg", "t_leg")}
    labels, names = [], []
    for li, (name, lab, a) in enumerate(iter_legs(paths)):
        names.append(name)
        t_offset, i = 0.0, 0
        while i < len(lab):
            j = i + 1
            while j < len(lab) and lab[j] == lab[i] and a[j, 0] >= a[j - 1, 0]:
                j += 1
            seg, step = a[i:j], lab[i]
            t = seg[:, 0]
            if step in HOLDING_STEPS + EMPTY_STEPS and j - i > 8:
                q, target, amps = seg[:, 1:7], seg[:, 7:13], seg[:, 13:19]
                qd = _deriv(q, t)
                accel = _deriv(_deriv(target, t), t)
                keep = (t - t[0] >= SKIP_S) & (np.abs(accel).max(1) < MAX_ACCEL_DEG_S2)
                out["q"].append(q[keep])
                out["qd"].append(qd[keep])
                out["amps"].append(amps[keep])
                out["holding"].append(np.full(keep.sum(), step in HOLDING_STEPS, float))
                out["leg"].append(np.full(keep.sum(), li))
                out["t_leg"].append(t[keep] + t_offset)
                labels += [step] * int(keep.sum())
            t_offset += (t[-1] if len(t) else 0.0) + 0.5
            i = j
    d = {k: np.concatenate(v) if v else np.zeros((0,)) for k, v in out.items()}
    d["label"] = np.array(labels)
    return d, names


# ---------------------------------------------------------------- fitting
def _ridge(X, y, ridge):
    """Min-norm ridge solve on scaled columns (directions the data can't see stay at zero)."""
    sc = np.linalg.norm(X, axis=0)
    sc[sc < 1e-12] = 1.0
    U, S, Vt = np.linalg.svd(X / sc, full_matrices=False)
    keep = S > S[0] * 1e-8
    f = S[keep] / (S[keep] ** 2 + ridge * S[0] ** 2)
    return (Vt[keep].T * f) @ (U[:, keep].T @ y) / sc, int(keep.sum())


def _solve(Y, FR, tau, sign, ridge):
    """theta (shared) and each joint's friction/offset, for one choice of per-joint signs."""
    n = len(tau)
    X = np.zeros((6 * n, P + 18))
    y = np.zeros(6 * n)
    for j in range(6):
        X[j * n:(j + 1) * n, :P] = Y[:, j, :] * sign[j]
        X[j * n:(j + 1) * n, P + 3 * j:P + 3 * j + 3] = FR[:, j, :]
        y[j * n:(j + 1) * n] = tau[:, j]
    th, rank = _ridge(X, y, ridge)
    return th[:P], th[P:].reshape(6, 3), rank


def _predict(Y, FR, theta, fr, sign):
    return (Y @ theta) * sign + np.einsum("njk,jk->nj", FR, fr)


def urdf_theta(path=None):
    """theta from the digital twin's URDF inertials (PR #77, MuJoCo Menagerie's agilex_piper, in
    the DH frames): to compare the fit with AgileX's own model. None if the file isn't there."""
    import yaml  # noqa: PLC0415 (only for this comparison)
    if path is None:
        rel = os.path.join("assets", "piper", "inertials.yaml")
        roots = [os.environ.get("DIGITAL_TWIN_DIR", ""),
                 os.path.join(os.path.dirname(HERE), "Digital Twin"),
                 "/tmp/dt/PiPER Sandbox Scripts/Digital Twin"]
        path = next((os.path.join(r, rel) for r in roots
                     if r and os.path.exists(os.path.join(r, rel))), None)
    if not path or not os.path.exists(path):
        return None
    d = yaml.safe_load(open(path))
    theta = np.zeros(P)
    for i in range(6):
        link = d[f"link{i + 1}"]
        m, c = link["mass_kg"], np.asarray(link["com_m"], float)
        if i == 5:  # the fingers ride on link 6
            mm = m + sum(d[f]["mass_kg"] for f in ("finger1", "finger2"))
            c = (m * c + sum(d[f]["mass_kg"] * np.asarray(d[f]["com_m"]) for f in
                             ("finger1", "finger2"))) / mm
            m = mm
        theta[4 * i] = m
        theta[4 * i + 1:4 * i + 4] = m * c
    return theta


def fit(trace_paths, holdout_every=5, ridge=1e-4, thin=2):
    """Fit the model to workflow 1's traces. Every holdout_every-th leg is held out for the error.
    Per-joint signs (the current's direction against the DH angle's) are chosen by the fit; the
    overall sign by agreeing with AgileX's URDF inertials when the digital twin's file is found,
    else by link 6's mass coming out positive. Returns a Gravity."""
    d, names = samples(trace_paths)
    if len(d["q"]) < 500:
        raise ValueError(f"only {len(d['q'])} usable samples in {trace_paths}")
    idx = np.arange(0, len(d["q"]), thin)
    test = d["leg"][idx] % holdout_every == holdout_every - 1
    q, qd, hold = d["q"][idx], d["qd"][idx], d["holding"][idx]
    tau = d["amps"][idx] * np.asarray(EFFORT_NM_PER_A)
    Y, FR = regressor_batch(q, hold), friction_features(qd)
    # A joint that never moves in these traces (J4 is held at 0 throughout workflow 1) has no
    # friction to fit: its "speed" is encoder noise, and fitting it only adds error.
    still = np.percentile(np.abs(qd), 99, axis=0) < 1.0
    FR[:, still, :2] = 0.0
    tr = ~test
    best = None
    # J1 never carries weight and J4/J6 barely do: their signs follow J2's. Try J3's and J5's
    # against J2's.
    for s3 in (1, -1):
        for s5 in (1, -1):
            sign = np.array([1, 1, s3, 1, s5, 1], float)
            theta, fr, rank = _solve(Y[tr], FR[tr], tau[tr], sign, ridge)
            pred = _predict(Y[test], FR[test], theta, fr, sign)
            rms = np.sqrt(((pred - tau[test]) ** 2).mean(0))
            score = rms[1] + rms[2] + rms[4]
            if best is None or score < best[0]:
                best = (score, sign, theta, fr, rank, rms)
    _, sign, theta, fr, rank, rms_nm = best
    # Overall sign: physical masses are positive. Flip theta and every sign together (the same
    # model) if the shared masses come out negative, judged against the URDF's when available.
    ref = urdf_theta()
    pose_set = q[tr][:: max(1, len(q[tr]) // 2000)]
    mine = regressor_batch(pose_set, hold[tr][:: max(1, len(q[tr]) // 2000)]) @ theta
    if ref is not None:
        theirs = regressor_batch(pose_set, hold[tr][:: max(1, len(q[tr]) // 2000)]) @ ref
        agree = float(np.sum(mine[:, [1, 2, 4]] * theirs[:, [1, 2, 4]]))
    else:
        agree = float(theta[4 * 5])  # link 6's mass (the gripper's), which the fit can see
    if agree < 0:
        theta, sign = -theta, -sign
    rms_a = rms_nm / np.asarray(EFFORT_NM_PER_A)
    spread_a = tau[test].std(0) / np.asarray(EFFORT_NM_PER_A)
    # where the traces came from, relative to "PiPER Sandbox Scripts/" (PR #83's folder) when
    # they're under it, so the file doesn't record this machine's paths
    trained = sorted(set((n.split(":")[0] if ":" in n else os.path.dirname(n)).split(
        "PiPER Sandbox Scripts/", 1)[-1] for n in names))
    n_test_legs = len(set(d["leg"][idx][test].tolist()))
    meta = {
        "fitted_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "traces": trained,
        "legs": len(names),
        "samples_used": int(len(idx)),
        "samples_train": int(tr.sum()),
        "samples_held_out": int(test.sum()),
        "held_out": f"every {holdout_every}th leg: {n_test_legs} of {len(names)}",
        "joints_without_friction_fit": [f"J{j + 1}" for j in range(6) if still[j]],
        "holdout_every": holdout_every,
        "overall_sign_from": "AgileX URDF (digital twin inertials)" if ref is not None
                             else "link 6 mass positive",
        "rank": rank,
        "current_std_held_out_a": [round(float(v), 4) for v in spread_a],
        "rms_nm": [round(float(v), 4) for v in rms_nm],
        "effort_nm_per_a": list(EFFORT_NM_PER_A),
        "selection": {"steps_holding": list(HOLDING_STEPS), "steps_empty": list(EMPTY_STEPS),
                      "skip_s": SKIP_S, "max_target_accel_deg_s2": MAX_ACCEL_DEG_S2,
                      "thin": thin, "ridge": ridge},
        "units": "theta: 6 links x (m kg, m*rx, m*ry, m*rz kg.m) in DH frames 1-6, then the "
                 "auger's 4 on link 6; torques in piper_sdk effort N.m (current x effort_nm_per_a)",
    }
    note = ("Fitted to workflow 1's 50 Hz traces (no contact steps). sign: the arm's current "
            "direction against the DH joint angle's, per joint. MIT mode's t_ref units against "
            "this effort scale are unverified.")
    return Gravity(theta, sign, fr[:, 0], fr[:, 1], fr[:, 2], list(rms_a), note, meta)


# ---------------------------------------------------------------- checking and the figure
def check(model, trace_paths, out_png=None, legs_to_plot=2):
    """Per-joint RMS (A) on the held-out legs, and docs/gravity_fit.png."""
    d, names = samples(trace_paths)
    every = int(model.meta.get("holdout_every", 5))
    test = d["leg"] % every == every - 1
    pred = model.torque_batch(d["q"][test], d["holding"][test])
    pred += model.friction_batch(d["qd"][test])
    meas = d["amps"][test] * np.asarray(EFFORT_NM_PER_A)
    rms_a = np.sqrt(((pred - meas) ** 2).mean(0)) / np.asarray(EFFORT_NM_PER_A)
    for j in range(6):
        print(f"J{j + 1}: held-out RMS {rms_a[j]:.3f} A ({rms_a[j] * EFFORT_NM_PER_A[j]:.3f} N.m), "
              f"spread of the current itself {meas[:, j].std() / EFFORT_NM_PER_A[j]:.3f} A")
    if out_png:
        _figure(model, d, names, test, out_png, legs_to_plot, every)
    return rms_a


def _leg_title(name):
    """'11 Dec cycle test 3, leg 83' from a trace's path."""
    import re  # noqa: PLC0415
    date = re.search(r"session-(\d{4})(\d{2})(\d{2})", name)
    day = f"{int(date.group(3))} {['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(date.group(2)) - 1]}" if date else ""
    sess = re.search(r"cycles/session(\d+)", name)
    kind = (f"cycle test {sess.group(1)}" if sess else "speed test" if "/speed/" in name
            else "cycle test")
    leg = re.search(r"leg(\d+)", name.split(":")[-1].split("/")[-1])
    return f"{day} {kind}, leg {int(leg.group(1))}" if leg else f"{day} {kind}"


def _figure(model, d, names, test, out_png, legs_to_plot, every):
    import matplotlib  # noqa: PLC0415
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415
    from matplotlib.lines import Line2D  # noqa: PLC0415

    blue, orange, ink, ink2, grid = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
    plt.rcParams.update({"font.size": 13, "axes.edgecolor": ink2, "axes.labelcolor": ink,
                         "xtick.color": ink2, "ytick.color": ink2, "font.family": "DejaVu Sans"})
    joints = [1, 2, 4]  # J2, J3, J5: the joints gravity loads
    eff = np.asarray(EFFORT_NM_PER_A)
    held = sorted(set(d["leg"][test].tolist()))
    labels_of = {leg: set(d["label"][d["leg"] == leg].tolist()) for leg in held}
    # 1: a held-out leg that starts at READY (the poses the cycle rarely visits);
    # 2: a typical held-out leg from the middle of the 3-hour run (clips -> box)
    from_ready = [leg for leg in held if "above the auger" in labels_of[leg]
                  or "over the auger in the box" in labels_of[leg]]
    long_run = [leg for leg in held if "session3" in names[leg]
                and "carry to the box" in labels_of[leg]]
    pick = []
    if from_ready:
        pick.append((from_ready[0], "starting at READY"))
    if long_run:
        pick.append((long_run[len(long_run) // 2], "clips \u2192 box, mid-run"))
    for leg in held:  # (fallback: whatever is there)
        if len(pick) >= legs_to_plot:
            break
        if leg not in [p for p, _ in pick]:
            pick.append((leg, ""))
    pick = pick[:legs_to_plot]
    fig = plt.figure(figsize=(16, 11.6), dpi=100)
    gs = fig.add_gridspec(3, 3, width_ratios=[2.2, 2.2, 1.35], hspace=0.45, wspace=0.3,
                          left=0.065, right=0.985, top=0.81, bottom=0.06)
    for c, (leg, why) in enumerate(pick):
        m = d["leg"] == leg
        t = d["t_leg"][m]
        pred = (model.torque_batch(d["q"][m], d["holding"][m])
                + model.friction_batch(d["qd"][m])) / eff
        meas = d["amps"][m]
        gap = np.r_[False, np.diff(t) > 0.1]  # break the lines between moves
        for r, j in enumerate(joints):
            ax = fig.add_subplot(gs[r, c])
            for y, col, lw in ((meas[:, j], blue, 1.1), (pred[:, j], orange, 2.2)):
                yy = y.astype(float).copy()
                yy[gap] = np.nan
                ax.plot(t, yy, color=col, lw=lw, solid_capstyle="round")
            ax.grid(True, color=grid, lw=0.8)
            ax.set_axisbelow(True)
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
            if c == 0:
                ax.set_ylabel(f"J{j + 1} current (A)")
            else:
                ax.set_ylabel(f"J{j + 1} (A)")
            if r == 0:
                ax.set_title(f"Held-out: {_leg_title(names[leg])}" + (f" ({why})" if why else ""),
                             loc="left", fontsize=13, color=ink, pad=10)
            if r == len(joints) - 1:
                ax.set_xlabel("time over the leg's moves, end to end (s)")
            # direct labels: just past the last point, apart from each other
            ok = np.where(~gap)[0]
            if r == 0 and c == 0 and len(ok):
                k = ok[-1]
                x_end = t[k]
                ax.set_xlim(right=x_end + 0.16 * (x_end - t[0]))
                ya, yb = meas[max(0, k - 25):k + 1, j].mean(), pred[k, j]
                span = np.diff(ax.get_ylim())[0]
                hi_, lo_ = (("measured", ya), ("model", yb)) if ya >= yb else (("model", yb), ("measured", ya))
                ax.text(x_end + 0.02 * (x_end - t[0]), max(hi_[1], lo_[1] + 0.14 * span), hi_[0],
                        color=ink, fontsize=12, va="center")
                ax.text(x_end + 0.02 * (x_end - t[0]), min(lo_[1], hi_[1] - 0.14 * span), lo_[0],
                        color=ink, fontsize=12, va="center")
    pred_all = (model.torque_batch(d["q"][test], d["holding"][test])
                + model.friction_batch(d["qd"][test])) / eff
    meas_all = d["amps"][test]
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list(
        "blues", ["#cce3fd", "#6aabf1", "#2370cd", "#0e3d7e"])
    for r, j in enumerate(joints):
        ax = fig.add_subplot(gs[r, 2])
        x, y = meas_all[:, j], pred_all[:, j]
        lo, hi = np.percentile(np.r_[x, y], [0.5, 99.5])
        pad = 0.1 * (hi - lo)
        ax.hexbin(x, y, gridsize=40, extent=(lo - pad, hi + pad, lo - pad, hi + pad), cmap=cmap,
                  mincnt=1, bins="log", linewidths=0)
        ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=ink2, lw=1.2, ls="--")
        rms = np.sqrt(((y - x) ** 2).mean())
        ax.text(0.04, 0.96, f"J{j + 1}: RMS {rms:.2f} A\n= {rms * eff[j]:.2f} N\u00b7m",
                transform=ax.transAxes, va="top", color=ink, fontsize=12)
        ax.set_xlim(lo - pad, hi + pad)
        ax.set_ylim(lo - pad, hi + pad)
        ax.set_aspect("equal")
        ax.set_xlabel("measured (A)")
        ax.set_ylabel("model (A)")
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        if r == 0:
            ax.set_title("Every held-out sample", loc="left", fontsize=13, color=ink, pad=10)
    n_test = int(test.sum())
    fig.suptitle("Holding current on the PiPER: the fitted gravity + friction model vs the arm",
                 x=0.065, ha="left", y=0.975, fontsize=19, color=ink, fontweight="bold")
    fig.text(0.065, 0.925,
             f"Fitted to {model.meta.get('legs', '?')} legs of workflow 1's 50 Hz traces (PR #83), "
             f"no-contact moves only. Every {every}th leg held out: {n_test:,} samples, all on "
             "the right (dashed: model = measured).", fontsize=12.5, color=ink2)
    fig.text(0.065, 0.902, "Gaps in the time series: contact moves, each move's first 0.3 s and "
             "samples with fast commanded acceleration, all left out of the fit.",
             fontsize=12.5, color=ink2)
    fig.text(0.065, 0.879, "piper_sdk's effort = current x 1.18125 N\u00b7m/A (J1-J3) or "
             "x 0.95844 N\u00b7m/A (J4-J6). Whether MIT mode's t_ref uses the same N\u00b7m is "
             "unverified.", fontsize=12.5, color=ink2)
    fig.legend(handles=[Line2D([], [], color=blue, lw=2, label="measured"),
                        Line2D([], [], color=orange, lw=2.2, label="model")],
               loc="upper right", bbox_to_anchor=(0.985, 0.985), ncol=2, frameon=False,
               fontsize=13)
    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    fig.savefig(out_png)
    plt.close(fig)
    print(f"wrote {out_png}")


# ---------------------------------------------------------------- command line
def _default_traces():
    """PR #83's traces, if they're next to this folder (they are on PR #83's branch)."""
    wf1 = os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1")
    pats = ["session-20261210/cycles/traces", "session-20261211/cycles/session1/traces",
            "session-20261211/cycles/session2/traces", "session-20261211/cycles/session3/traces.tar.xz",
            "session-20261211/speed/run/traces.tar.xz", "session-20261212/speed/run/traces.tar.xz"]
    return [p for p in (os.path.join(wf1, x) for x in pats) if os.path.exists(p)]


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("fit", "check"):
        print(__doc__.split("\n\n")[1])
        return 2
    cmd, paths = argv[0], argv[1:] or _default_traces()
    if not paths:
        print("no traces given, and none next to this folder (PR #83's session-*/ folders)")
        return 2
    if cmd == "fit":
        model = fit(paths)
        model.save()
        print(f"wrote {DEFAULT_FIT}: {model.meta['samples_used']} samples from "
              f"{model.meta['legs']} legs, held-out RMS (A) "
              + "/".join(f"{v:.3f}" for v in model.rms_a))
        return 0
    model = Gravity.load()
    if not model.fitted:
        print(model.note)
        return 1
    check(model, paths, os.path.join(HERE, "docs", "gravity_fit.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
