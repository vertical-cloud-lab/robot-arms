"""Workflow 1.1's simulated arm for --dry-run and the tests: workflow 1's simulated cell (sim.py:
the auger the gripper can hold, the holder, the box and the camera), whose arm also answers
MIT-mode commands (MotionCtrl_2(0x01, 0x04, 0, 0xAD) and JointMitCtrl).

In MIT mode each joint is a damped mass (impedance.INERTIA) driven by the MIT law the arm's
drivers run, tau = kp (pos_ref - q) + kd (vel_ref - qdot) + t_ref, against
  - gravity: gravity.py's fitted model times GRAVITY_ERROR, plus a constant offset, so the
    entry's bias measurement has something to find (no model is exact);
  - friction (Coulomb + viscous);
  - the clips: while the gripper holds the auger over them, the tube meets their lips CLIP_TOP_MM
    above its seat and has to be pushed past them (up to CLIP_FORCE_N), then sits on the seat,
    a stiff floor. Pulling it out is the same backwards. With gear_on_clip, the auger's gear
    lands on a clip GEAR_STOP_MM above the seat instead: the 10 Dec leg 8 failure.
Position mode is fake_piper's (each joint moves toward its target at 1.5 deg/s per speed percent).
The motor currents it reports follow the gravity model in both modes (current = torque / the SDK's
effort coefficient), so the current-based force estimate has something to read. Nothing here runs
on the real arm.
"""
import math
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WF1 = os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1")
for p in (HERE, WF1):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np  # noqa: E402

import kinematics as K  # noqa: E402  (workflow 1)
import settings as S  # noqa: E402
import sim as simulation  # noqa: E402

import gravity as G  # noqa: E402
import impedance as I  # noqa: E402

GRAVITY_ERROR = 1.15          # the "real" gravity is 15% more than the model's ...
GRAVITY_OFFSET_NM = [0.0, 0.15, -0.1, 0.0, 0.05, 0.0]  # ... plus these (N m)
FRICTION_NM = [0.15, 0.15, 0.12, 0.12, 0.05, 0.03]     # Coulomb (effort N m; J4's is a guess:
                                                     # it never moved in workflow 1)
VISCOUS = [0.3, 0.3, 0.2, 0.05, 0.05, 0.03]            # N m s/rad
CLIP_TOP_MM = 9.0             # the tube's axis this far above its seat meets the clips' lips
CLIP_SNAP_MM = 3.0            # ... and is past them (snapped in) this far above it
CLIP_FORCE_N = 16.0           # the most the two clips push back, in or out
SEAT_N_MM = 60.0              # the seat, a stiff floor under the tube
GEAR_STOP_MM = 14.0           # gear_on_clip: the gear lands on a clip this far above the seat
EFFORT = [1.18125] * 3 + [0.95844] * 3
DEG = math.pi / 180.0
FIRMWARE = "S-V1.8-1"         # what the lab's arm read (PR #16)
# What the simulated drivers make of JointMitCtrl's numbers at the joint (impedance.Units): t and
# effort are AgileX's 4x on J1-J3 for this firmware; kp and kd are a guess (4x too), which
# mit_units.py --dry-run has to find without being told. The real arm's are measured there.
TRUE_UNITS = I.Units(t=[4.0] * 3 + [1.0] * 3, kp=[4.0] * 3 + [1.0] * 3,
                     kd=[4.0] * 3 + [1.0] * 3, effort=[4.0] * 3 + [1.0] * 3,
                     firmware=FIRMWARE, source="sim11")


def fallback_gravity(q_deg):
    """If gravity_fit.json is missing: a two-link guess of J2/J3/J5's holding torque (N m)."""
    q2, q3, q5 = (math.radians(v) for v in (q_deg[1], q_deg[2], q_deg[4]))
    upper = math.sin(q2)                 # J2 = 0 folded up, 90 = upper arm level
    fore = math.sin(q2 + q3 + math.radians(80))
    return [0.0, -(0.9 * upper + 0.7 * fore), -0.7 * fore, 0.0, -0.25 * math.cos(q2 + q3 + q5), 0.0]


class MitSimPiper(simulation.SimPiper):
    def __init__(self, cell, gear_on_clip=False):
        # (set before fake_piper's thread starts: it calls _sim straight away)
        self.mit_on = False
        self.mit_cmd = [None] * 6
        self.qd = [0.0] * 6
        self.tau_motor = [0.0] * 6
        self.contact_n = 0.0          # the clips' push on the tube (N, + = up), for the tests
        self.peak_contact_n = 0.0
        self.gear_on_clip = gear_on_clip
        self.mit_frames = 0
        self.true_units = TRUE_UNITS
        self.ext_tau = [0.0] * 6      # a person pushing on a joint (N m), mit_units.py's pull
        self.last_mit_t = 0.0
        self.mit_timeout_s = None     # None: the drivers keep the last MIT command when frames stop
        self.fw_asked = False
        model = G.Gravity.load()
        self.g_model = model.torque if getattr(model, "fitted", False) else fallback_gravity
        super().__init__(cell)

    # ---------------------------------------------------------------- piper_sdk surface
    def MotionCtrl_2(self, ctrl_mode=0x01, move_mode=0x01, move_spd_rate_ctrl=50, is_mit_mode=0,
                     *a, **k):
        if is_mit_mode == 0xAD:
            if move_mode != 0x04:
                raise AssertionError("MIT commands only in MOVE M (0x04): 0xAD with MOVE J is "
                                     "the uncapped 'high follow' mode, not used here")
            with self.lock:
                if not self.mit_on:
                    self.qd = [0.0] * 6
                self.mit_on = True
                self.mode = (ctrl_mode, move_mode)
            return
        with self.lock:
            if self.mit_on:  # back to MOVE J: hold where it is
                self.cmd = list(self.q)
            self.mit_on = False
        super().MotionCtrl_2(ctrl_mode, move_mode, move_spd_rate_ctrl, 0x00)

    def SearchPiperFirmwareVersion(self):
        self.fw_asked = True

    def GetPiperFirmwareVersion(self):
        return FIRMWARE if self.fw_asked else -0x4AF

    def GetArmStatus(self):
        st = super().GetArmStatus()
        with self.lock:
            st.arm_status.mode_feed = 0x04 if self.mit_on else (self.mode or (0, 0x01))[1]
        return st

    def JointMitCtrl(self, motor_num, pos_ref, vel_ref, kp, kd, t_ref):
        if not 1 <= motor_num <= 6:
            raise AssertionError("JointMitCtrl motor 1-6 only")
        if not (0 <= kp <= 500 and -5 <= kd <= 5 and -8.0 <= t_ref <= 8.0):
            raise AssertionError(f"JointMitCtrl out of range: kp {kp}, kd {kd}, t_ref {t_ref}")
        with self.lock:
            self.mit_cmd[motor_num - 1] = (pos_ref, vel_ref, kp, kd, t_ref)
            self.mit_frames += 1
            self.last_mit_t = time.time()

    def _currents(self):
        if not self.enabled:
            return [0.0] * 6
        u = self.true_units.effort
        if self.mit_on:
            return [t / e / s for t, e, s in zip(self.tau_motor, EFFORT, u)]
        return [t / e / s for t, e, s in zip(self.g_true(self.q), EFFORT, u)]

    # ---------------------------------------------------------------- physics (joint N m)
    def g_true(self, q):
        return [(GRAVITY_ERROR * g + o) * s for g, o, s
                in zip(self.g_model(q), GRAVITY_OFFSET_NM, self.true_units.effort)]

    def _seat(self):
        """(seat TCP, holder axis) when the gripper holds the auger over the clips, else None."""
        cell = getattr(self, "cell", None)
        if cell is None or cell.auger != "held":
            return None
        holder = cell.holder
        seat = holder.to_arm((S.GRASP_OFFSET_MM, 0.0, 0.0))
        return seat, holder

    def _clip_force(self, x):
        """The clips' push on the tube (N, + = up) with the TCP at x (mm)."""
        found = self._seat()
        if found is None:
            self._clear = False
            return 0.0
        seat, holder = found
        h = x[2] - seat[2]
        over = math.hypot(x[0] - seat[0], x[1] - seat[1]) <= 40.0
        if not over or h > GEAR_STOP_MM + 5.0:
            self._clear = True  # this hold has had the auger clear of the clips (not the pull)
        if not over:
            return 0.0
        if self.gear_on_clip and self._clear and h < GEAR_STOP_MM:
            return SEAT_N_MM * (GEAR_STOP_MM - h)
        f = 0.0
        if h < 0:
            f += SEAT_N_MM * -h
        if CLIP_SNAP_MM <= h <= CLIP_TOP_MM:
            u = (CLIP_TOP_MM - h) / (CLIP_TOP_MM - CLIP_SNAP_MM)
            going_up = self._vz > 0
            f += (-1 if going_up else 1) * CLIP_FORCE_N * math.sin(math.pi * u)
        return f

    _vz = 0.0
    _clear = False

    def _sim(self, period_s):
        while not self.stop.is_set():
            time.sleep(period_s)
            with self.lock:
                now = time.time()
                dt, self.t = now - self.t, now
                if self.fault_at and now >= self.fault_at:
                    continue
                if not self.enabled:
                    continue
                if not self.mit_on or None in self.mit_cmd:
                    vmax = 1.5 * self.speed
                    for i in range(6):
                        err = self.cmd[i] - self.q[i]
                        self.q[i] += max(-vmax * dt, min(vmax * dt, err))
                else:
                    self._mit_step(min(dt, 0.02))
                gstep = 100 * dt
                self.grip += max(-gstep, min(gstep, self.grip_cmd - self.grip))

    def _mit_step(self, dt):
        n = max(1, int(math.ceil(dt / 0.001)))
        h = dt / n
        J = None
        for k in range(n):
            q = self.q
            if k % 5 == 0 or J is None:
                J, x, _ = I.jacobian(q, K.UD.DH, S.TCP_MM)
                self._vz = float((J[2] @ np.array([v * DEG for v in self.qd])))
                fz = self._clip_force(x)
                self.contact_n = fz
                self.peak_contact_n = max(self.peak_contact_n, abs(fz))
                tau_contact = J[:3].T @ np.array([0.0, 0.0, fz]) / 1000.0  # N m
            g = self.g_true(q)
            u = self.true_units
            limp = (self.mit_timeout_s is not None
                    and time.time() - self.last_mit_t > self.mit_timeout_s)
            for j in range(6):
                p_ref, v_ref, kp, kd, t_ref = self.mit_cmd[j]
                qr, vr = q[j] * DEG, self.qd[j] * DEG
                tau = (u.kp[j] * kp * (p_ref - qr) + u.kd[j] * kd * (v_ref - vr) + u.t[j] * t_ref)
                if limp:
                    tau = 0.0
                self.tau_motor[j] = tau
                fric, visc = FRICTION_NM[j] * u.effort[j], VISCOUS[j] * u.effort[j]
                net = tau - g[j] + float(tau_contact[j]) + self.ext_tau[j] - visc * vr
                if abs(vr) > 1e-3:
                    net -= math.copysign(fric, vr)
                elif abs(net) <= fric:
                    self.qd[j] = 0.0
                    continue
                else:
                    net -= math.copysign(fric, net)
                acc = net / I.INERTIA[j]
                self.qd[j] += acc * h / DEG
                q[j] += self.qd[j] * h
            self._rest_support(q)

    def _rest_support(self, q):
        """The rest the folded arm lies on: J2 can't go below it, J3 above it, J5 past its droop."""
        if q[1] > 3.0 or q[2] < -3.0:
            return
        for j, sign in ((1, -1), (2, 1), (4, 1)):
            if (q[j] - self.rest[j]) * sign > 0:
                q[j] = self.rest[j]
                self.qd[j] = 0.0


class SimCell11(simulation.SimCell):
    """sim.py's cell, whose arm is MitSimPiper."""

    def __init__(self, *a, gear_on_clip=False, **k):
        super().__init__(*a, **k)
        self.gear_on_clip = gear_on_clip

    def make_arm(self):
        self.piper = MitSimPiper(self, gear_on_clip=self.gear_on_clip)
        return self.piper
