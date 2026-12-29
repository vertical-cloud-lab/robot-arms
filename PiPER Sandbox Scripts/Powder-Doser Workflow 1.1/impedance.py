"""Impedance control for the contact steps of Powder-Doser Workflow 1.1, through piper_sdk's MIT
mode, with its own safety layer. Workflow 1 does every step, contact included, in position mode
(MOVE J); 1.1 does the steps where the gripper meets the clips or the box this way.

THE LAW. In MIT mode (MotionCtrl_2(0x01, 0x04, 0, 0xAD), firmware V1.5-2 or later) each joint's
driver runs, at its own rate,

    tau = kp (pos_ref - q) + kd (vel_ref - qdot) + t_ref

on the numbers JointMitCtrl(motor, pos_ref, vel_ref, kp, kd, t_ref) last sent it. That is a spring
and damper per joint around a moving target, plus a torque we choose. Here:
  - pos_ref, vel_ref: a point moving along the planned path (the "equilibrium point"), from
    motion.py, streamed at 200 Hz;
  - t_ref: gravity (gravity.py, fitted to workflow 1's own traces), plus a bias measured at the
    start of each step (what the model misses at this pose), plus, in "cartesian" mode, J^T K e;
  - kp, kd: from the stiffness we want at the gripper (CartesianSpec), not hand-tuned per joint.
The arm is then a spring at the gripper: push it sideways by 1 mm and it pushes back with
K x 1 mm. Contact force is bounded by how far the equilibrium point is allowed to lead the gripper
(F_CAP / K), not by how hard the motors can push.

TWO WAYS TO GET THE STIFFNESS (mode):
  "joint"     the springs run on the drivers. kp per joint is chosen so the arm's compliance at the
              gripper, J diag(1/kp) J^T, best matches the target (non-negative least squares). Robust:
              if the Pi stalls, the drivers keep holding the spring around the last target. Only an
              approximation of the target (six numbers can't shape every direction).
  "cartesian" the spring is computed on the Pi, tau = J^T (K e - D v), and sent as t_ref every 5 ms,
              with a small driver-side spring (KP_FLOOR) as a floor in case the Pi stalls. Exact
              stiffness in every direction; needs the 200 Hz loop to keep time.

WHAT IT MEASURES. Nothing here reads a force: the PiPER has no force or torque sensor. Every
"force" is inferred, two ways, and both are logged:
  - from the spring: F = K (x_ref - x), the stretch of the spring times its stiffness. That is
    the force the arm is applying, if the gravity model is right and the gripper is still;
  - from the motor currents: tau = current x the SDK's effort coefficient, minus gravity and the
    bias, mapped to the gripper by J^-T. Noisy: friction, and dynamics when moving.

THE SAFETY LAYER (workflow 1's speed percent, snag checks and fake_piper's guard were all built
for MOVE J; MIT mode bypasses the firmware's speed cap):
  - every number sent is clamped: kp <= KP_MAX (joint), and as sent |kd| <= KD_MAX and
    |t_ref| <= T_MAX, inside piper_sdk's 8-bit encoding of t_ref over +-8, which doesn't clamp
    (a number past it wraps round and changes sign);
  - the spring force is capped (the equilibrium point stops advancing at F_CAP) and the step
    stops past F_STOP, or if the gripper is DEFLECT_STOP_MM from where the spring wants it;
  - a feedback gap over FEEDBACK_STOP_S, an overrun of the 5 ms loop past LOOP_STOP_S, or an arm
    fault ends the step at once;
  - entering is bumpless: the spring starts at the pose the arm is at, stiff, measures what the
    gravity model misses, then softens; leaving ramps the springs back up and hands the pose to
    MOVE J (position mode) where the arm is;
  - it is only ever used for short, slow steps (<= 70 mm at <= 30 mm/s), in an attended run.
UNITS. Everything here is in joint units (N m, N m/rad, N m s/rad); _send converts to what
JointMitCtrl's numbers mean on this arm (Units). AgileX's own note (piper_sdk assets/Q&A.MD,
section 3) says a torque sent in MIT mode is executed 4x, and that on firmware 1.8-2 and earlier
J1-J3's effort reads 4x low; the lab's arm read S-V1.8-1 (PR #16). What kp and kd mean at the
joint isn't documented anywhere: mit_units.py measures them on the arm, with what the drivers do
when MIT frames stop and how a MOVE J <-> MOVE M switch behaves, and writes mit_units.json.
Impedance refuses to run without it (README, "Before the first powered test").
"""
import json
import math
import os
import re
import time

import numpy as np

# ---------------------------------------------------------------- piper_sdk's MIT command
KP_RANGE = (0.0, 500.0)    # JointMitCtrl kp, 12 bits
KD_RANGE = (-5.0, 5.0)     # kd, 12 bits
T_SDK = 8.0                # t_ref, 8 bits over +-8 N m in piper_sdk 0.6.2's __JointMitCtrl
                           # (0.063 N m steps; the public docstring says +-18)
POS_RANGE = 12.5           # pos_ref, rad, 16 bits
VEL_RANGE = 45.0           # vel_ref, rad/s, 12 bits
MIT_MODE = (0x01, 0x04, 0, 0xAD)   # MotionCtrl_2: CAN control, MOVE M, speed 0, MIT

# ---------------------------------------------------------------- our limits on top
KP_MAX = [300.0, 300.0, 300.0, 60.0, 60.0, 40.0]   # never stiffer than this (N m/rad)
KP_MIN = [4.0, 4.0, 4.0, 1.0, 1.0, 0.5]            # never softer (the arm must hold itself up)
KP_FLOOR = [6.0, 6.0, 6.0, 1.5, 1.5, 1.0]          # "cartesian" mode's driver-side spring
KP_ENTRY = [120.0, 120.0, 120.0, 30.0, 30.0, 20.0]  # entering/leaving: stiff, so nothing sags
KD_MAX = 4.0                                       # |kd| below the SDK's 5
T_MAX = [7.5, 7.5, 7.5, 4.0, 4.0, 3.0]             # |t_ref| as sent, inside the SDK's +-8
                                                   # (x Units.t at the joint)
# Rough joint-space inertia (kg m^2) for choosing damping: links plus reflected rotor. Guesses of
# the right order (the digital twin's URDF inertias + its armature); only the damping uses them.
INERTIA = [0.12, 0.12, 0.05, 0.006, 0.006, 0.003]
ZETA = 0.8                 # damping ratio of each joint's spring
M_EFF_KG = 1.0             # effective mass at the gripper, for "cartesian" mode's damping
RATE_HZ = 200.0            # the MIT stream
FEEDBACK_STOP_S = 0.1      # joint feedback older than this ends the step (a fault)
LOOP_STOP_S = 0.10         # a loop iteration this late ends the step ("stuck": back up and park;
                           # the driver keeps applying the last spring command meanwhile)
ENTRY_S = 0.25             # stiff hold at entry while the bias is measured
SOFTEN_S = 0.3             # then the springs soften to the step's stiffness over this long
EXIT_S = 0.15              # leaving: the springs stiffen over this long before MOVE J takes over
HOOK_TIMEOUT_S = 4.0       # the gripper must finish within this while the spring holds
DEG = math.pi / 180.0


# ---------------------------------------------------------------- what the numbers mean at the joint
UNITS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mit_units.json")
FW_MIN = (1, 7, 3)        # before S-V1.7-3, J1, J2, J4 and J6 are reversed in MIT mode (piper_control)
FW_V3 = (1, 8, 8)         # from S-V1.8-8, MOVE M is 0x06 and the MIT frame is new (piper_sdk 0.7's V3)
FW_X4_UNTIL = (1, 8, 2)   # up to S-V1.8-2, J1-J3's effort reads 4x low (piper_sdk Q&A.MD 3.2)


def parse_firmware(text):
    """(1, 8, 1) from "S-V1.8-1", or None."""
    m = re.match(r"S-V(\d+)\.(\d+)-(\d+)", str(text or ""))
    return tuple(int(v) for v in m.groups()) if m else None


def firmware_problem(text):
    """Why 1.1's MIT commands mustn't go to an arm with this firmware, or None."""
    v = parse_firmware(text)
    if v is None:
        return f"the arm's firmware version is unreadable ({text!r})"
    if v < FW_MIN:
        return f"firmware {text} reverses J1, J2, J4 and J6 in MIT mode (fixed in S-V1.7-3)"
    if v >= FW_V3:
        return (f"firmware {text} has the V3 MIT frame and MOVE M = 0x06; 1.1 sends piper_sdk "
                "0.6.2's V2 frame and MOVE M = 0x04, which it would misread")
    return None


def read_firmware(piper, timeout_s=1.5):
    """The arm's firmware string ("S-V1.8-1"), or None. Only sends the version query (0x4AF)."""
    v = piper.GetPiperFirmwareVersion()
    t0 = time.time()
    while not isinstance(v, str) and time.time() - t0 < timeout_s:
        piper.SearchPiperFirmwareVersion()
        time.sleep(0.25)
        v = piper.GetPiperFirmwareVersion()
    return v if isinstance(v, str) else None


class Units:
    """What one unit of each number sent does at the joint, J1..J6, on this arm:
      t       joint N m per unit of JointMitCtrl's t_ref
      kp      joint N m/rad per unit of kp
      kd      joint N m s/rad per unit of kd
      effort  joint N m per unit of piper_sdk's effort (motor current x 1.18125 or 0.95844 N m/A),
              which is what gravity.py's model and every logged current are in.
    mit_units.py measures kp and checks t and effort on the arm, then writes mit_units.json."""

    def __init__(self, t, kp, kd, effort, firmware=None, source=""):
        self.t, self.kp, self.kd, self.effort = ([float(v) for v in x] for x in (t, kp, kd, effort))
        self.firmware, self.source = firmware, source

    @classmethod
    def agilex(cls, firmware):
        """AgileX's note: t and effort 4x on J1-J3 up to S-V1.8-2, 1x after. kp and kd aren't
        documented; here they are guessed to be the same as t, which is what mit_units.py checks."""
        v = parse_firmware(firmware)
        s = [4.0] * 3 + [1.0] * 3 if v is not None and v <= FW_X4_UNTIL else [1.0] * 6
        return cls(s, s, s, s, firmware, "AgileX's note (kp, kd guessed)")

    @classmethod
    def load(cls, path=UNITS_FILE, need=("firmware", "rest", "float")):
        """mit_units.py's measured units, once the stages in need have passed (RuntimeError, saying
        what to run, if not)."""
        if not os.path.exists(path):
            raise RuntimeError(f"no {os.path.basename(path)}: run mit_units.py's firmware, rest and "
                               "float stages on the arm first (README, 'Before the first powered "
                               "test'), or use --impedance off")
        with open(path) as f:
            d = json.load(f)
        missing = [s for s in need if not d.get("stages", {}).get(s, {}).get("passed")]
        if missing:
            raise RuntimeError(f"mit_units.py's {', '.join(missing)} stage(s) haven't passed "
                               f"({path}); use --impedance off until they do")
        u = d["units"]
        return cls(u["t"], u["kp"], u["kd"], u["effort"], d.get("firmware"), path)

    def as_dict(self):
        return {"t": self.t, "kp": self.kp, "kd": self.kd, "effort": self.effort}

    def __repr__(self):
        f = lambda xs: "/".join(f"{v:g}" for v in xs)  # noqa: E731
        return (f"Units(t {f(self.t)}, kp {f(self.kp)}, kd {f(self.kd)}, effort {f(self.effort)}; "
                f"{self.firmware}, {self.source})")


class CartesianSpec:
    """The stiffness wanted at the gripper, in a frame lined up with the auger: x along the auger,
    y across it (level), z up. Translational N/mm, rotational N m/rad. f_cap (N): the most the
    spring may push or pull along the step; f_stop (N): any direction, ends the step."""

    def __init__(self, k_xyz_n_mm, k_rot_nm_rad, f_cap_n, f_stop_n, deflect_stop_mm=12.0):
        self.k = [float(v) for v in k_xyz_n_mm]
        self.kr = [float(v) for v in k_rot_nm_rad]
        self.f_cap, self.f_stop = float(f_cap_n), float(f_stop_n)
        self.deflect_stop_mm = float(deflect_stop_mm)

    def __repr__(self):
        return (f"K {self.k[0]:g}/{self.k[1]:g}/{self.k[2]:g} N/mm (along/across/up), "
                f"{self.kr[0]:g}/{self.kr[1]:g}/{self.kr[2]:g} N m/rad, cap {self.f_cap:g} N, "
                f"stop {self.f_stop:g} N or {self.deflect_stop_mm:g} mm")


# ---------------------------------------------------------------- kinematics (numpy)
def frames(q_deg, dh, tcp_mm):
    """Rotation and origin of every DH frame (mm), and the TCP, for joint angles q (deg):
    piper_sdk's modified DH table, as Up_and_Down.fk."""
    T = np.eye(4)
    Rs, ps = [], []
    for (a, alpha, theta0, d), qi in zip(dh, q_deg):
        ca, sa = math.cos(math.radians(alpha)), math.sin(math.radians(alpha))
        ct, st = math.cos(math.radians(theta0 + qi)), math.sin(math.radians(theta0 + qi))
        link = np.array([[ct, -st, 0, a], [st * ca, ct * ca, -sa, -sa * d],
                         [st * sa, ct * sa, ca, ca * d], [0, 0, 0, 1.0]])
        T = T @ link
        Rs.append(T[:3, :3].copy())
        ps.append(T[:3, 3].copy())
    tcp = ps[-1] + Rs[-1][:, 2] * tcp_mm
    return Rs, ps, tcp


def jacobian(q_deg, dh, tcp_mm):
    """Geometric Jacobian at the TCP: rows 0-2 mm/rad, rows 3-5 rad/rad (arm frame). Also returns
    the TCP (mm) and the flange's rotation."""
    Rs, ps, tcp = frames(q_deg, dh, tcp_mm)
    J = np.zeros((6, 6))
    for i in range(6):
        z = Rs[i][:, 2]
        J[:3, i] = np.cross(z, tcp - ps[i])
        J[3:, i] = z
    return J, tcp, Rs[-1]


def task_frame(auger_axis):
    """Columns: along the auger (level), across it (level), up."""
    a = np.array([auger_axis[0], auger_axis[1], 0.0])
    a = a / (np.linalg.norm(a) or 1.0)
    up = np.array([0.0, 0.0, 1.0])
    return np.column_stack([a, np.cross(up, a), up])


def target_compliance(spec, R_task):
    """6x6 compliance wanted at the TCP, arm frame: translational block mm/N, rotational rad/(N m)."""
    C = np.zeros((6, 6))
    C[:3, :3] = R_task @ np.diag([1.0 / k for k in spec.k]) @ R_task.T
    C[3:, 3:] = R_task @ np.diag([1.0 / k for k in spec.kr]) @ R_task.T
    return C


def _nnls(A, b, iters=200):
    """Non-negative least squares (Lawson-Hanson active set), small problems."""
    m, n = A.shape
    x = np.zeros(n)
    P = np.zeros(n, dtype=bool)
    w = A.T @ (b - A @ x)
    for _ in range(iters):
        if P.all() or w[~P].max(initial=-1) <= 1e-12:
            break
        j = np.argmax(np.where(P, -np.inf, w))
        P[j] = True
        while True:
            z = np.zeros(n)
            z[P] = np.linalg.lstsq(A[:, P], b, rcond=None)[0]
            if (z[P] > 0).all():
                x = z
                break
            neg = P & (z <= 0)
            alpha = np.min(x[neg] / (x[neg] - z[neg]))
            x = x + alpha * (z - x)
            P &= x > 1e-12
        w = A.T @ (b - A @ x)
    return x


def joint_gains(J, spec, R_task, kp_min=KP_MIN, kp_max=KP_MAX, kd_max=None):
    """kp per joint (N m/rad) whose compliance at the TCP, J diag(1/kp) J^T, best matches the spec's
    (translation weighted over rotation), and kd for a damping ratio of ZETA. Returns (kp, kd)."""
    C = target_compliance(spec, R_task)
    Jm = J.copy()
    Jm[:3] /= 1000.0  # mm -> m, so 1/kp (rad per N m) maps to m per N
    Ct = C.copy()
    Ct[:3, :3] /= 1000.0  # mm/N -> m/N
    rows, rhs, wts = [], [], []
    for r in range(6):
        for c in range(r, 6):
            if r < 3 and c >= 3:
                continue  # leave the force-rotation coupling free
            rows.append(Jm[r] * Jm[c])
            rhs.append(Ct[r, c])
            # translation: scale so 1 mm/N errors weigh like 1 rad/(N m) ones, then x4
            wts.append(4000.0 if r < 3 else 1.0)
    A = np.array(rows) * np.array(wts)[:, None]
    b = np.array(rhs) * np.array(wts)
    c = _nnls(A, b)
    kp = [float(min(max(1.0 / ci if ci > 1e-9 else kp_max[j], kp_min[j]), kp_max[j]))
          for j, ci in enumerate(c)]
    kd_max = kd_max or [KD_MAX] * 6
    kd = [min(m, 2 * ZETA * math.sqrt(k * i)) for k, i, m in zip(kp, INERTIA, kd_max)]
    return kp, kd


def effective_stiffness(J, kp):
    """The translational stiffness (N/mm, 3x3, arm frame) the joint springs give at the TCP for a
    pure force there: (J_v diag(1/kp) J_v^T)^-1."""
    Jv = J[:3] / 1000.0
    C = Jv @ np.diag([1.0 / k for k in kp]) @ Jv.T  # m/N
    return np.linalg.inv(C) / 1000.0


def split_torque(tau, kp, q_ref_rad, t_max=T_MAX):
    """What to send for a wanted joint torque: t_ref clamped to t_max, and whatever is left over
    put into the spring as a shift of its target (pos_ref = q_ref + rest / kp), so a torque bigger
    than t_ref can carry (piper_sdk encodes it in 8 bits over +-8 N m) is still delivered."""
    t_ref, pos = [], []
    for j in range(6):
        t = min(max(tau[j], -t_max[j]), t_max[j])
        rest = tau[j] - t
        pos.append(q_ref_rad[j] + (rest / kp[j] if kp[j] > 1e-6 else 0.0))
        t_ref.append(t)
    return pos, t_ref


def rot_error(R_ref, R):
    """Rotation vector (rad) taking R to R_ref."""
    E = R_ref @ R.T
    c = max(-1.0, min(1.0, (np.trace(E) - 1) / 2))
    ang = math.acos(c)
    if ang < 1e-9:
        return np.zeros(3)
    v = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])
    return v * (ang / (2 * math.sin(ang))) if ang < math.pi - 1e-6 else v * 0.5


# ---------------------------------------------------------------- the controller
class Result:
    def __init__(self, kind, why, **info):
        self.kind, self.why, self.info = kind, why, info  # kind: "done", "free", "seated",
        # "blocked", "stuck", "fault"

    @property
    def ok(self):
        return self.kind in ("done", "free", "seated")

    def __repr__(self):
        return f"Result({self.kind}: {self.why})"


class Impedance:
    """Runs one contact step in MIT mode. piper: a C_PiperInterface_V2 (or the dry run's
    simulated one); dh, tcp_mm: the kinematics; gravity: gravity.Gravity (torque(q_deg) in
    N m), effort: the SDK's current -> N m coefficients; mode: "joint" or "cartesian"."""

    def __init__(self, piper, dh, tcp_mm, gravity, effort=(1.18125,) * 3 + (0.95844,) * 3,
                 mode="joint", clock=time.monotonic, sleep=time.sleep, units=None):
        if mode not in ("joint", "cartesian"):
            raise ValueError("mode is 'joint' or 'cartesian'")
        if units is None:
            raise RuntimeError("Impedance needs the arm's measured MIT units (Units.load())")
        self.units = units
        self.t_max = [m * u for m, u in zip(T_MAX, units.t)]       # joint N m
        self.kd_max = [KD_MAX * u for u in units.kd]               # joint N m s/rad
        self.piper, self.dh, self.tcp_mm = piper, dh, tcp_mm
        self.gravity, self.effort, self.mode = gravity, list(effort), mode
        self.clock, self.sleep = clock, sleep
        self.trace = []    # every tick: see TRACE_FIELDS
        self.active = False
        self.bias = [0.0] * 6

    TRACE_FIELDS = (["step", "t_s"] + [f"q{i}_deg" for i in range(1, 7)]
                    + [f"ref{i}_deg" for i in range(1, 7)] + [f"kp{i}" for i in range(1, 7)]
                    + [f"tref{i}_nm" for i in range(1, 7)] + [f"j{i}_a" for i in range(1, 7)]
                    + ["f_spring_x_n", "f_spring_y_n", "f_spring_z_n",
                       "f_current_x_n", "f_current_y_n", "f_current_z_n", "progress_mm"])

    # ------------------------------------------------------------ reading the arm
    def _q(self):
        js = self.piper.GetArmJointMsgs()
        s = js.joint_state
        return [s.joint_1 / 1000, s.joint_2 / 1000, s.joint_3 / 1000,
                s.joint_4 / 1000, s.joint_5 / 1000, s.joint_6 / 1000], js.time_stamp

    def _amps(self):
        hs = self.piper.GetArmHighSpdInfoMsgs()
        return [getattr(hs, f"motor_{i}").current / 1000 for i in range(1, 7)]

    def _fault(self, stamp):
        age = time.time() - stamp
        if age > FEEDBACK_STOP_S:
            return f"no joint feedback for {age:.2f} s"
        try:
            st = self.piper.GetArmStatus().arm_status
            if st.arm_status != 0:
                return f"arm status {st.arm_status} (err code {st.err_code})"
        except AttributeError:
            pass
        return None

    # ------------------------------------------------------------ sending
    def _send(self, pos_rad, vel_rad_s, kp, kd, t_ref):
        """kp, kd, t_ref in joint units; sent as this arm's drivers read them (self.units).
        piper_sdk doesn't clamp: a number past its range wraps round (t_ref 9 becomes -7)."""
        u = self.units
        self.piper.MotionCtrl_2(*MIT_MODE)
        for j in range(6):
            p = min(max(pos_rad[j], -POS_RANGE), POS_RANGE)
            v = min(max(vel_rad_s[j], -VEL_RANGE), VEL_RANGE)
            k = min(max(kp[j], 0.0), KP_MAX[j] if self.active else 500.0) / u.kp[j]
            k = min(max(k, KP_RANGE[0]), KP_RANGE[1])
            d = min(max(kd[j] / u.kd[j], -KD_MAX), KD_MAX)
            t = min(max(t_ref[j] / u.t[j], -T_MAX[j]), T_MAX[j])
            self.piper.JointMitCtrl(j + 1, p, v, k, d, min(max(t, -T_SDK), T_SDK))

    def _g(self, q_deg):
        """Gravity at q, joint N m (gravity.py's model is in piper_sdk effort N m)."""
        return [a * e for a, e in zip(self.gravity.torque(q_deg), self.units.effort)]

    def _hand_back(self, q_deg, speed_percent):
        """MOVE J (position mode), holding q_deg: the arm's own controller takes over."""
        self.piper.MotionCtrl_2(0x01, 0x01, speed_percent, 0x00)
        self.piper.JointCtrl(*[round(v * 1000) for v in q_deg])

    # ------------------------------------------------------------ one contact step
    def run(self, path, label, mm_s, spec, auger_axis, until="end", min_mm=0.0, f_free_n=3.0,
            seat_tol_mm=2.0, block_s=0.5, speed_percent=30, before=None, after=None, log=print):
        """Move the spring's target along path (joint angles, deg; a straight line from workflow
        1's plan, e.g. plan.pull or plan.push_in) at mm_s, compliant as spec says, then hand the
        arm back to position mode where it ends up.
          until="end":  done when the target has reached the end and the gripper is within
                        seat_tol_mm of it ("seated"); "blocked" if the gripper stays short of it
                        for block_s with the spring at its cap;
          until="free": (the pull) done as soon as the gripper has risen min_mm and the spring's
                        pull has dropped under f_free_n for 0.15 s: the auger is out ("free").
        before / after: called every tick while the spring holds still at the start (before the
        target moves) / at the end (once it got there), until they return True: closing the
        gripper on the tube while the arm can give way sideways, letting go of it once it is in.
        Returns a Result; the arm is in position mode, holding still, whatever happened, unless
        the result is a fault (then it was told to hold where it is and may not be listening)."""
        try:
            return self._run(path, label, mm_s, spec, auger_axis, until, min_mm, f_free_n,
                             seat_tol_mm, block_s, speed_percent, before, after, log)
        except Exception:
            # a bug or the unexpected: don't leave the arm in MIT mode on a stale command
            q, _ = self._q()
            self._abort("fault", "exception", q, speed_percent)
            raise

    def _run(self, path, label, mm_s, spec, auger_axis, until, min_mm, f_free_n, seat_tol_mm,
             block_s, speed_percent, before, after, log):
        dt = 1.0 / RATE_HZ
        q0, stamp = self._q()
        fault = self._fault(stamp)
        if fault:
            return Result("fault", f"{label}: {fault} (before entering MIT mode)")
        J, x0, R0 = jacobian(q0, self.dh, self.tcp_mm)
        Rt = task_frame(auger_axis)
        K_task = np.diag(spec.k)
        K_arm = Rt @ K_task @ Rt.T                       # N/mm
        Kr_arm = Rt @ np.diag(spec.kr) @ Rt.T            # N m/rad
        # "cartesian" damping: critical for an effective mass of M_EFF_KG at the gripper (N s/mm)
        D_arm = Rt @ np.diag([2 * ZETA * math.sqrt(k * 1000.0 * M_EFF_KG) / 1000.0
                              for k in spec.k]) @ Rt.T
        # The equilibrium path, by TCP distance (mm), from workflow 1's joint path.
        xs = [jacobian(q, self.dh, self.tcp_mm)[1] for q in path]
        cum = [0.0]
        for a, b in zip(xs, xs[1:]):
            cum.append(cum[-1] + float(np.linalg.norm(b - a)))
        length = cum[-1]
        direction = (xs[-1] - xs[0]) / (np.linalg.norm(xs[-1] - xs[0]) or 1.0)

        def ref_at(sigma):
            sigma = min(max(sigma, 0.0), length)
            i = 0
            while i < len(cum) - 2 and cum[i + 1] < sigma:
                i += 1
            seg = cum[i + 1] - cum[i]
            f = 0.0 if seg <= 0 else (sigma - cum[i]) / seg
            return [a + f * (b - a) for a, b in zip(path[i], path[i + 1])]

        # ---- enter: stiff around where the arm is, measure the bias, then soften
        self.active = True
        kp_entry, kd_entry = list(KP_ENTRY), [min(m, 2 * ZETA * math.sqrt(k * i))
                                              for k, i, m in zip(KP_ENTRY, INERTIA, self.kd_max)]
        g0 = self._g(q0)
        q_hold = [v * DEG for v in q0]
        t0 = self.clock()
        devs = []
        while self.clock() - t0 < ENTRY_S:
            pos, tr = split_torque([g + b for g, b in zip(g0, self.bias)], kp_entry, q_hold,
                                   self.t_max)
            self._send(pos, [0.0] * 6, kp_entry, kd_entry, tr)
            self.sleep(dt)
            q, stamp = self._q()
            fault = self._fault(stamp)
            if fault:
                return self._abort("fault", f"{label}: {fault} (entering MIT mode)", q, speed_percent)
            devs.append([a - b for a, b in zip(q0, q)])  # how far it sagged from where it was
        tail = devs[len(devs) // 2:] or devs
        sag = [sum(d[j] for d in tail) / len(tail) for j in range(6)]  # deg, + = sagged below q0
        self.bias = [k * s * DEG for k, s in zip(kp_entry, sag)]       # what the model missed
        log(f"  {label}: MIT mode on; sag at entry (deg) " + "/".join(f"{s:+.2f}" for s in sag)
            + "; bias (N m) " + "/".join(f"{b:+.2f}" for b in self.bias))

        # ---- the step
        sigma, t_start, last = 0.0, self.clock(), self.clock()
        capped_since, free_since, end_since = None, None, None
        before_done, after_since = before is None, None
        kp, kd = joint_gains(J, spec, Rt, kd_max=self.kd_max)
        if self.mode == "cartesian":
            kp_run, kd_run = list(KP_FLOOR), [min(m, 2 * ZETA * math.sqrt(k * i))
                                               for k, i, m in zip(KP_FLOOR, INERTIA, self.kd_max)]
        else:
            kp_run, kd_run = kp, kd
        Keff = effective_stiffness(J, kp)
        ev = np.linalg.eigvalsh(Keff)
        log(f"  {label}: {self.mode} impedance, {spec}; joint kp "
            + "/".join(f"{k:.0f}" for k in kp) + f"; stiffness at the gripper {ev.min():.2f}-"
            f"{ev.max():.2f} N/mm")
        result = None
        tick = 0
        while result is None:
            now = self.clock()
            if now - last > LOOP_STOP_S and tick > 0:
                result = Result("stuck", f"{label}: the loop ran {1000 * (now - last):.0f} ms late")
                break
            last = now
            t = now - t_start
            soften = min(1.0, t / SOFTEN_S)
            q, stamp = self._q()
            fault = self._fault(stamp)
            if fault:
                return self._abort("fault", f"{label}: {fault}", q, speed_percent)
            amps = self._amps()
            J, x, R = jacobian(q, self.dh, self.tcp_mm)
            q_ref = ref_at(sigma)
            Jr, x_ref, R_ref = jacobian(q_ref, self.dh, self.tcp_mm)
            e = x_ref - x                                   # mm
            k_now = [a + soften * (b - a) for a, b in zip(kp_entry, kp)]
            K_eff = effective_stiffness(J, k_now) if self.mode == "joint" else K_arm
            f_spring = K_eff @ e                            # N (on the world, by the gripper)
            g = self._g(q)
            tau_meas = [a * c * e for a, c, e in zip(amps, self.effort, self.units.effort)]
            tau_ext = np.array([m - gg - b for m, gg, b in zip(tau_meas, g, self.bias)])
            f_current = np.linalg.pinv(J[:3].T / 1000.0) @ tau_ext  # N on the world, rough
            along = float(f_spring @ direction)
            # ---- stops
            if float(np.linalg.norm(f_spring)) > spec.f_stop:
                result = Result("stuck", f"{label}: the spring pushed {np.linalg.norm(f_spring):.1f} N "
                                f"(stops at {spec.f_stop:g})")
                break
            if float(np.linalg.norm(e)) > spec.deflect_stop_mm:
                result = Result("stuck", f"{label}: the gripper is {np.linalg.norm(e):.1f} mm from "
                                f"the spring's target (stops at {spec.deflect_stop_mm:g})")
                break
            # ---- hold still at the start until before() is done (e.g. the gripper has closed)
            waiting = before is not None and soften >= 1.0 and not before_done
            if waiting:
                got = before()
                if isinstance(got, str):  # the hook says don't go on (e.g. a wide grip)
                    result = Result("stuck", f"{label}: {got}")
                    break
                before_done = bool(got)
                if not before_done and now - t_start > SOFTEN_S + HOOK_TIMEOUT_S:
                    result = Result("stuck", f"{label}: the gripper didn't finish in "
                                    f"{HOOK_TIMEOUT_S:g} s")
                    break
            # ---- advance the equilibrium point, unless the spring is at its cap
            if waiting or (before is not None and not before_done):
                pass
            elif along < spec.f_cap and soften >= 1.0:
                sigma = min(length, sigma + mm_s * (1.0 / RATE_HZ))
                capped_since = None
            elif soften >= 1.0:
                capped_since = capped_since or now
            progress = float((x - x0) @ direction)
            # ---- ends
            good = None
            if until == "free" and progress >= min_mm and abs(along) < f_free_n:
                free_since = free_since or now
                if now - free_since >= 0.15:
                    good = Result("free", f"{label}: out after {progress:.0f} mm",
                                  progress_mm=progress)
            else:
                free_since = None
            if good is None and sigma >= length:
                if float(np.linalg.norm(x_ref - x)) <= seat_tol_mm:
                    good = Result("seated" if until == "end" else "done",
                                  f"{label}: there, {np.linalg.norm(x_ref - x):.1f} mm from the end",
                                  progress_mm=progress)
                else:
                    end_since = end_since or now
            if good is not None:
                if until == "free":
                    sigma = float((x - x0) @ direction)  # stop the target where the arm is
                    sigma = min(max(sigma, 0.0), length)
                if after is None or after():
                    result = good
                    break
                after_since = after_since or now
                if now - after_since > HOOK_TIMEOUT_S:
                    result = Result("stuck", f"{label}: the gripper didn't finish in "
                                    f"{HOOK_TIMEOUT_S:g} s at the end")
                    break
            if good is None and (capped_since and now - capped_since > block_s
                                 or (end_since and now - end_since > block_s)):
                result = Result("blocked", f"{label}: stopped {np.linalg.norm(x_ref - x):.1f} mm short "
                                f"with the spring at {along:.1f} N", progress_mm=progress,
                                short_mm=float(np.linalg.norm(x_ref - x)))
                break
            # ---- the command
            q_ref_rad = [v * DEG for v in q_ref]
            # feedforward velocity of the target (deg -> rad/s), when it moves
            q_next = ref_at(min(length, sigma + mm_s / RATE_HZ))
            moving = capped_since is None and sigma < length
            vel = [((b - a) * DEG * RATE_HZ) if moving else 0.0 for a, b in zip(q_ref, q_next)]
            vel_tcp = direction * mm_s if moving else np.zeros(3)
            tau = [gg + b for gg, b in zip(g, self.bias)]
            if self.mode == "cartesian":
                # the spring on the Pi: tau = J^T (K e - D v), stiff at first, softening to the
                # spec over SOFTEN_S; the drivers keep only the small floor spring, whose pull is
                # taken back out here so the arm feels K alone
                stiff = 1.0 + 4.0 * (1.0 - soften)
                er = rot_error(R_ref, R)
                v = J @ np.array([w * DEG for w in self._qd_estimate(q)])  # mm/s, rad/s
                wrench_f = stiff * (K_arm @ e) - D_arm @ (v[:3] - vel_tcp)
                wrench_m = stiff * (Kr_arm @ er)
                tau_c = J[:3].T @ wrench_f / 1000.0 + J[3:].T @ wrench_m
                kp_send, kd_send = list(kp_run), list(kd_run)
                tau = [a + c - kf * (r - qq) * DEG for a, c, kf, r, qq
                       in zip(tau, tau_c, kp_send, q_ref, q)]
            else:
                kp_send = k_now
                kd_send = [a + soften * (b - a) for a, b in zip(kd_entry, kd_run)]
            pos, tr = split_torque(tau, kp_send, q_ref_rad, self.t_max)
            self._send(pos, vel, kp_send, kd_send, tr)
            self.trace.append([label, round(t, 3), *[round(v, 3) for v in q],
                               *[round(v, 3) for v in q_ref], *[round(v, 1) for v in kp_send],
                               *[round(v, 3) for v in tr], *[round(a, 2) for a in amps],
                               *[round(float(v), 2) for v in f_spring],
                               *[round(float(v), 2) for v in f_current], round(progress, 2)])
            tick += 1
            self.sleep(max(0.0, dt - (self.clock() - now)))
        q, _ = self._q()
        return self._leave(result, q, speed_percent, log)

    _last_q = None

    def _qd_estimate(self, q):
        """Joint speed (deg/s) from the last two readings (the "cartesian" mode's damping)."""
        prev, self._last_q = self._last_q, (self.clock(), list(q))
        if prev is None or self._last_q[0] - prev[0] <= 0:
            return [0.0] * 6
        h = self._last_q[0] - prev[0]
        return [(a - b) / h for a, b in zip(q, prev[1])]

    def _leave(self, result, q, speed_percent, log):
        """Stiffen around where the arm is, then hand it to position mode there."""
        dt = 1.0 / RATE_HZ
        q_rad = [v * DEG for v in q]
        kd_e = [min(m, 2 * ZETA * math.sqrt(k * i)) for k, i, m in zip(KP_ENTRY, INERTIA,
                                                                       self.kd_max)]
        g = self._g(q)
        t0 = self.clock()
        while self.clock() - t0 < EXIT_S:
            pos, tr = split_torque([a + b for a, b in zip(g, self.bias)], KP_ENTRY, q_rad,
                                   self.t_max)
            self._send(pos, [0.0] * 6, KP_ENTRY, kd_e, tr)
            self.sleep(dt)
        self.active = False
        q, _ = self._q()
        self._hand_back(q, speed_percent)
        log(f"  {result.why}; back in position mode")
        return result

    def _abort(self, kind, why, q, speed_percent):
        """A fault: hold where it is in position mode at once (no ramp: the arm may not be
        listening)."""
        self.active = False
        try:
            self._hand_back(q, speed_percent)
        except Exception:  # noqa: BLE001 (the arm may be gone: the E-stop, power)
            pass
        return Result(kind, why)
