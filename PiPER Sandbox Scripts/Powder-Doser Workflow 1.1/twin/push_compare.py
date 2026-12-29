"""Pushing an auger into workflow 1's clamp in the Digital Twin (PR #77): position control
against workflow 1.1's impedance control, in the two ways the push goes wrong on the real cell.

    A1  position control, the auger 3 mm off across the clips
    A2  position control, its gear coming down on a clip (2026-12-10, leg 8)
    B1  impedance control, the same 3 mm
    B2  impedance control, the same gear on the clip

    MUJOCO_GL=egl python push_compare.py            # media/push_compare.gif, .png and .json
    MUJOCO_GL=egl python push_compare.py --no-gif   # the numbers and the plot only

Every run starts with the auger held at workflow 1's grasp (170 mm from its black end, the tool
pointing down), its axis START_LIFT_MM above the seats, and pushes it straight down at 24 mm/s.

Position control: the twin's stiff joint impedance (robot_piper.yaml kp, kd; "behaves like
position mode") tracks a straight line down to the seated pose, with no force limit, like
workflow 1's streamed MOVE J. It ends HOLD_S after the line does.

Impedance control: tau = J^T (K e - D v) + g(q), the law workflow 1.1 sends through piper_sdk's
JointMitCtrl, with K in a frame along the auger (K_LIN, K_ROT) and D = 2 sqrt(K) (critically
damped for a unit mass, as the twin's CartesianImpedance). The equilibrium descends at 24 mm/s
toward PRESS_MM below the seat, but never leads the measured TCP by more than F_CAP / K_z, so
the spring never pushes harder than F_CAP. "Seated": both clips hold the tube within 2 mm of
their seats. "Blocked": the equilibrium sat on its cap for BLOCK_S; it then backs off 10 mm.

The contact force is what the clamp puts on the auger: the clips' snap-fit force (the twin's
physics/snap_fit.py, applied as a body wrench) plus MuJoCo's rigid contacts with the clamp
(the clips' cradles and arm tips, the block).

Three settings differ from the twin's defaults (README.md, "Calibration"):
- the clips are softened to CLIP_N each (E ~840 MPa, not 3000): the twin's ~18 N per clip
  (36 N for both) is 3-10x what the real arm's currents show for a push, the twin's position
  mode can't seat it, and the 20 N cap can't either (--clip-n 0 restores it);
- the impedance's pitch stiffness (tilting the tube about the across axis) is 40 N*m/rad, not
  3: gripped outside the clips, at 3 the far clip's push tilts the auger up and it never seats;
- the auger is welded to the wrist (--no-weld: finger friction only): the twin's flat sleeves
  hold ~0.4 N*m of tilt, and the auger pivots in them, where the real sleeves' recess holds it.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import twin_setup  # noqa: E402,F401  (puts the Digital Twin on sys.path, MUJOCO_GL=egl)
import clamp_cell as CC  # noqa: E402
from digital_twin.config import load_config  # noqa: E402
from digital_twin.physics.snap_fit import retention_curve  # noqa: E402
from digital_twin.sim import make_sim  # noqa: E402
from digital_twin.transforms import make_pose, rotvec  # noqa: E402

MEDIA = os.path.join(HERE, "media")
READY_DEG = (0.0, 20.0, -20.0, 0.0, 24.0, -52.0)

SPEED = 0.024            # m/s: the position reference and the impedance equilibrium
START_LIFT_MM = 50.0     # the tube's axis starts this far above the seats (the gear clears the clips)
ACROSS_MM = 3.0          # A1/B1: the arm aims this far off, across the clips
GEAR_SHIFT_MM = -40.0    # A2/B2: the auger held this far toward its white end, so its gear
                         # (holder x 41.7 mm when centred) comes down on the far clip (-4)
GRASP_S_MM = CC.GRASP_S_MM
TIP_BELOW_AXIS = 0.006   # the TCP (fingertips) this far below the tube's axis (tasks/auger_swap.py)
GRIP_N = 20.0            # squeeze at each jaw (robot_piper.yaml default_force_n)

# Impedance, in a frame along the auger: x along it, y across it (horizontal), z up.
K_LIN = (500.0, 300.0, 2000.0)   # N/m
K_ROT = (3.0, 40.0, 3.0)         # N*m/rad about x (roll), y (pitch: tilts the tube; 3 lets it tilt), z (yaw)
F_CAP = 20.0             # N: the equilibrium never leads the TCP by more than F_CAP / K_z
PRESS_MM = 15.0          # the equilibrium aims this far below the seat; the cap limits the push
SEAT_TOL_MM = 2.0
BLOCK_S = 0.5
BACKOFF_MM = 10.0

SETTLE_S = 0.4           # hold still with the gripper closing before the push
HOLD_S = 0.5             # after the position line ends / after "seated"

CLIP_NAMES = ["clamp_clip0", "clamp_clip1"]
REC_DT = 0.002           # s between recorded samples
FRAME_DT = 1 / 30        # s of sim time between GIF frames (played at 15 fps: 2x slow motion)

CASES = [
    dict(key="A1", mode="position", fault="across", row=0, col=0),
    dict(key="B1", mode="impedance", fault="across", row=0, col=1),
    dict(key="A2", mode="position", fault="gear", row=1, col=0),
    dict(key="B2", mode="impedance", fault="gear", row=1, col=1),
]
CONTROLS = [dict(key="A0", mode="position", fault="none", row=0, col=0),
            dict(key="B0", mode="impedance", fault="none", row=0, col=1)]
MODE_LABEL = {"position": "Position control", "impedance": "Impedance control"}
FAULT_LABEL = {"across": "3 mm off across the clips", "gear": "gear comes down on a clip",
               "none": "lined up"}


def smooth_s(t, dist, speed, ramp=0.1):
    """Distance along a straight line at time t: constant speed with linear ramps (trapezoid)."""
    T = dist / speed + ramp
    a = speed / ramp
    t = np.clip(t, 0.0, T)
    if t < ramp:
        return 0.5 * a * t * t
    if t > T - ramp:
        return dist - 0.5 * a * (T - t) ** 2
    return 0.5 * a * ramp * ramp + speed * (t - ramp)


def clip_e_for(newtons, cfg):
    """Young's modulus (MPa) that makes pushing the tube into one clip take `newtons` at its
    peak (retention_curve, which scales with E)."""
    cell = CC.ClampCell(cfg)
    g = cell.clip_geom
    _, push, _ = retention_curve(g, cell.geo["auger"]["tube_radius"])
    return g.E_mpa * newtons / float(push.max()), float(push.max())


class Run:
    def __init__(self, cfg, case, clip_e, k_rot, lift_mm=START_LIFT_MM, render=None, weld=True):
        self.case, self.mode = case, case["mode"]
        shift = GEAR_SHIFT_MM if case["fault"] == "gear" else 0.0
        across = ACROSS_MM if case["fault"] == "across" else 0.0
        T_h0 = CC.auger_in_holder(shift, lift_mm, across)
        self.sim = sim = make_sim(cfg, quiet=True, cell_factory=lambda c: CC.ClampCell(
            c, auger_pose_holder=T_h0, with_box=False, clip_e_mpa=clip_e, weld_to="link6" if weld else None))
        self.e, self.cell, self.robot, self.kin = sim.engine, sim.cell, sim.robot, sim.kin
        self.k_rot = np.asarray(k_rot, float)
        e, cell, robot = self.e, self.cell, self.robot
        self.base_inv, self.base_R = robot.base_inv, robot.base_pose[:3, :3]
        self.base_xy = cell.arm_pose[:2, 3]
        T_a0 = cell.T_holder @ T_h0
        T_aseat = cell.T_holder @ CC.auger_in_holder(shift, 0.0, across)
        # The TCP: workflow 1's grasp, tool down (leaning toward the base if it must).
        for lean in (0.0, 10.0, 20.0, 30.0):
            T0 = self.grasp(T_a0, np.radians(lean))
            q0 = robot.ik_world(T0, q_seed=np.radians(READY_DEG), extra_seeds=12)
            if q0 is not None:
                self.lean = lean
                break
        else:
            raise RuntimeError("no IK for the grasp")
        self.T_tcp0, self.T_seat = T0, self.grasp(T_aseat, np.radians(self.lean))
        self.T_seat_centre = self.grasp(cell.T_holder @ CC.auger_in_holder(shift, 0.0, 0.0), np.radians(self.lean))
        # Frame along the auger (world): x along, y across, z up.
        a = T_a0[:3, 2]
        z = np.array([0.0, 0.0, 1.0])
        y = np.cross(z, a)
        y /= np.linalg.norm(y)
        self.Rf = np.column_stack([np.cross(y, z), y, z])
        # Start: the arm at q0, the fingers on the tube, then squeeze and settle.
        e.set_arm_q(q0)
        travel = cell.geo["auger"]["tube_radius"] / 1000 + robot.sleeve_t + 0.0002
        for j in e.scene.info["finger_joints"]:
            e.d.qpos[e.m.jnt_qposadr[e.m.joint(j).id]] = travel
        e.mujoco.mj_forward(e.m, e.d)
        if weld:  # the real sleeves' recess holds the tube level; the twin's flat sleeves can't
            CC.weld_now(e)
        robot.grip_target, robot.squeeze = robot.travel_range[0], GRIP_N
        robot.grip_ref = travel
        self.q_hold = q0.copy()
        self.render = render
        self.frames = []
        self.mujoco = e.mujoco
        self.auger_id = e.m.body("auger").id
        self.clamp_id = e.m.body("clamp").id
        self._run_for(SETTLE_S, hold=True)
        for attr in ("events", ):
            getattr(cell.snap, attr).clear()
        cell.snap._peak.clear()
        cell.snap._was_in.clear()
        cell.snap.state.clear()
        self.t0 = e.time
        self.T_eq = self.tcp_world()
        self.T_start_meas = self.T_eq.copy()

    # --- helpers --------------------------------------------------------------------------
    def grasp(self, T_auger, lean):
        a = T_auger[:3, 2]
        p = T_auger[:3, 3] + a * GRASP_S_MM / 1000
        u = np.append(p[:2] - self.base_xy, 0.0)
        u /= max(np.linalg.norm(u), 1e-9)
        zt = np.array([0, 0, -np.cos(lean)]) + u * np.sin(lean)
        d = np.cross(a, zt)
        d /= np.linalg.norm(d)
        x = np.cross(d, zt)
        return make_pose(np.column_stack([x, d, zt]), p + zt * TIP_BELOW_AXIS)

    def tcp_world(self):
        return self.robot.base_pose @ self.kin.fk(self.e.arm_q())

    def clamp_force(self):
        """Force the clamp puts on the auger (world, N): snap-fit + rigid contacts."""
        m, d, mj = self.e.m, self.e.d, self.mujoco
        F = np.zeros(3)
        f6 = np.zeros(6)
        for i in range(d.ncon):
            c = d.contact[i]
            b1, b2 = m.geom_bodyid[c.geom1], m.geom_bodyid[c.geom2]
            if {b1, b2} != {self.auger_id, self.clamp_id}:
                continue
            mj.mj_contactForce(m, d, i, f6)
            fw = c.frame.reshape(3, 3).T @ f6[:3]   # on geom2, from geom1
            F += fw if b2 == self.auger_id else -fw
        snap = getattr(self.cell.snap, "last", {}).get("auger", (np.zeros(3), np.zeros(3)))[0]
        return F + snap, F, snap

    def clip_uv(self, Ta):
        """Where the auger's axis crosses each clip's mid-plane, from that clip's seat:
        (across, up) in mm. (0, 0) is seated."""
        out = []
        a = Ta[:3, 2]
        for n in CLIP_NAMES:
            Tc = self.e.site_pose(f"{n}_seat")
            y = Tc[:3, 1]
            s = ((Tc[:3, 3] - Ta[:3, 3]) @ y) / (a @ y)
            d = Tc[:3, :3].T @ (Ta[:3, 3] + a * s - Tc[:3, 3])
            out.append((round(float(d[0]) * 1000, 3), round(float(d[2]) * 1000, 3)))
        return out

    def grip_step(self):
        r, e = self.robot, self.e
        step = r.grip_speed * e.dt
        r.grip_ref += np.clip(r.grip_target - r.grip_ref, -step, step)
        e.set_gripper_force(r.grip_ctrl(e.gripper_travel(), e.gripper_speed(), r.grip_ref, r.squeeze))

    def _run_for(self, dur, hold=False):
        n = int(round(dur / self.e.dt))
        for _ in range(n):
            q, qd, g = self.e.arm_q(), self.e.arm_qd(), self.e.gravity_torque()
            self.e.set_arm_torque(self.robot.joint_ctrl(q, qd, self.q_hold, np.zeros(6), g))
            self.grip_step()
            self.e.step(1)

    def impedance_tau(self, q, qd, g):
        kin = self.kin
        T = kin.fk(q)
        Tr = self.base_inv @ self.T_eq
        err = np.concatenate([Tr[:3, 3] - T[:3, 3], rotvec(Tr[:3, :3] @ T[:3, :3].T)])
        J = kin.jacobian(q)
        v = J @ qd
        Rb = self.base_R.T @ self.Rf  # the auger frame in base coordinates
        K = np.zeros((6, 6))
        D = np.zeros((6, 6))
        for blk, k in ((slice(0, 3), np.asarray(K_LIN)), (slice(3, 6), self.k_rot)):
            K[blk, blk] = Rb @ np.diag(k) @ Rb.T
            D[blk, blk] = Rb @ np.diag(2 * np.sqrt(k)) @ Rb.T
        tau = J.T @ (K @ err - D @ v) + g
        Jp = np.linalg.pinv(J)
        N = np.eye(6) - J.T @ Jp.T
        tau += N @ (2.0 * (self.q_hold - q) - 0.5 * qd)
        return np.clip(tau, -self.robot.joint_ctrl.limit, self.robot.joint_ctrl.limit)

    # --- the push ------------------------------------------------------------------------
    def plan_line(self):
        """q(t) along the straight line down to the seated pose, IK at 100 Hz."""
        p0, p1 = self.T_tcp0[:3, 3], self.T_seat[:3, 3]
        dist = float(np.linalg.norm(p1 - p0))
        T_end = dist / SPEED + 0.1
        ts = np.arange(0.0, T_end + 0.01, 0.01)
        qs, q = [], self.q_hold.copy()
        for t in ts:
            T = self.T_tcp0.copy()
            T[:3, 3] = p0 + (p1 - p0) * smooth_s(t, dist, SPEED) / dist
            q = self.kin.ik(self.base_inv @ T, q, extra_seeds=0)
            qs.append(q)
        qs = np.array(qs)
        self.line_t, self.line_q = ts, qs
        self.line_qd = np.gradient(qs, ts, axis=0)
        self.line_T = T_end

    def run(self):
        e, r = self.e, self.robot
        if self.mode == "position":
            self.plan_line()
        z_seat = self.T_seat[2, 3]
        z_start = self.T_tcp0[2, 3]
        cap = F_CAP / K_LIN[2]
        rec, next_rec, next_frame = [], 0.0, 0.0
        outcome, t_end, clamped_since, backoff = None, None, None, None
        z_goal = z_seat - PRESS_MM / 1000
        dist_eq = z_start - z_goal
        peak = dict(total=0.0, t=0.0)
        lim = r.joint_ctrl.limit
        while True:
            t = e.time - self.t0
            q, qd, g = e.arm_q(), e.arm_qd(), e.gravity_torque()
            T_m = self.robot.base_pose @ self.kin.fk(q)
            clamped = False
            if self.mode == "position":
                q_ref = np.array([np.interp(t, self.line_t, self.line_q[:, j]) for j in range(6)])
                qd_ref = np.array([np.interp(t, self.line_t, self.line_qd[:, j]) for j in range(6)]) \
                    if t < self.line_T else np.zeros(6)
                tau = r.joint_ctrl(q, qd, q_ref, qd_ref, g)
                if t >= self.line_T + HOLD_S:
                    seated = self.cell.snap.seated(e, "auger", CLIP_NAMES, SEAT_TOL_MM)
                    outcome = "seated" if seated else "not seated"
                    t_end = t
            else:
                if outcome is None and backoff is None:
                    z_nom = z_start - smooth_s(t, dist_eq, SPEED)
                    z_eq = z_nom
                    if T_m[2, 3] - z_nom > cap:   # the spring would push harder than F_CAP
                        z_eq, clamped = T_m[2, 3] - cap, True
                    self.T_eq[2, 3] = z_eq
                    clamped_since = (clamped_since if clamped_since is not None else t) if clamped else None
                    if self.cell.snap.seated(e, "auger", CLIP_NAMES, SEAT_TOL_MM):
                        outcome, t_out = "seated", t
                        self.T_eq[2, 3] = z_seat - 0.001
                    elif clamped_since is not None and t - clamped_since >= BLOCK_S:
                        backoff = dict(t=t, z0=self.T_eq[2, 3], z1=T_m[2, 3] + BACKOFF_MM / 1000)
                        t_blocked = t
                elif backoff is not None:
                    dz = backoff["z1"] - backoff["z0"]
                    self.T_eq[2, 3] = backoff["z0"] + smooth_s(t - backoff["t"], dz, SPEED)
                    if t - backoff["t"] >= dz / SPEED + 0.1 + HOLD_S:
                        outcome, t_end = "blocked, backed off", t
                if outcome == "seated" and t - t_out >= HOLD_S:
                    t_end = t
                tau = self.impedance_tau(q, qd, g)
            e.set_arm_torque(tau)
            self.grip_step()
            e.step(1)
            if t >= next_rec:
                next_rec += REC_DT
                Ftot, Frig, Fsnap = self.clamp_force()
                Ta = e.body_pose("auger")
                rec.append(dict(
                    t=t, tcp_z_mm=(T_m[2, 3] - z_seat) * 1000,
                    tcp_across_mm=float((T_m[:3, 3] - self.T_seat_centre[:3, 3]) @ self.Rf[:, 1]) * 1000,
                    clip_uv=self.clip_uv(Ta),
                    eq_z_mm=(self.T_eq[2, 3] - z_seat) * 1000 if self.mode == "impedance" else None,
                    F=Ftot.tolist(), F_rigid=Frig.tolist(), F_snap=Fsnap.tolist(),
                    F_mag=float(np.linalg.norm(Ftot)), F_up=float(Ftot[2]),
                    tau=e.d.ctrl[e._act].tolist(), tau_ext=(e.d.ctrl[e._act] - g).tolist(),
                    sat=bool(np.any(np.abs(e.d.ctrl[e._act]) >= lim - 1e-6)),
                    clamped=clamped, grip_mm=e.gripper_travel() * 1000))
                if rec[-1]["F_mag"] > peak["total"]:
                    peak = dict(total=rec[-1]["F_mag"], t=t)
            if self.render is not None and t >= next_frame:
                next_frame += FRAME_DT
                self.frames.append((t, self.render(self), rec[-1]["F_mag"] if rec else 0.0))
            if t_end is not None:
                break
            if t > 8.0:
                outcome, t_end = outcome or "timed out", t
                break
        self.rec = rec
        ev = self.cell.snap.events
        self.result = dict(
            case=self.case["key"], mode=self.mode, fault=self.case["fault"], outcome=outcome,
            duration_s=round(t_end, 3), peak_force_n=round(peak["total"], 2), peak_force_t_s=round(peak["t"], 3),
            peak_snap_n=round(max(np.linalg.norm(x["F_snap"]) for x in rec), 2),
            peak_rigid_n=round(max(np.linalg.norm(x["F_rigid"]) for x in rec), 2),
            final_tcp_z_mm=round(rec[-1]["tcp_z_mm"], 2),
            min_tcp_z_mm=round(min(x["tcp_z_mm"] for x in rec), 2),
            final_clip_uv_mm=rec[-1]["clip_uv"],
            peak_tau_ext_nm=[round(max(abs(x["tau_ext"][j]) for x in rec), 2) for j in range(6)],
            torque_saturated=any(x["sat"] for x in rec),
            snap_events=[{k: (round(v, 3) if isinstance(v, float) else v) for k, v in ev_.items()} for ev_ in ev],
            grasp_lean_deg=self.lean,
        )
        if self.mode == "impedance":
            self.result["blocked_at_s"] = round(t_blocked, 3) if backoff is not None else None
            self.result["seated_at_s"] = round(t_out, 3) if outcome == "seated" else None
        return self.result


# --- pictures ----------------------------------------------------------------------------
PANEL = (480, 300)           # px, each of the GIF's four panels
HEADER = 34
CLIP_N = 5.0                 # default --clip-n: see README ("Calibration")
PITCH_K = 40.0               # default --pitch-k


def camera_for(run):
    """A1/B1: from the auger's black end, three-quarter, close on its clip; A2/B2: side-on, on
    the clip the gear comes down on."""
    e, cell = run.e, run.cell
    hx, hy = cell.T_holder[:3, 0], cell.T_holder[:3, 1]
    if run.case["fault"] == "gear":
        look = cell.seat_world(1)[:3, 3] + np.array([0, 0, 0.028]) + hx * 0.01
        return e.free_camera(look, 0.27, np.degrees(np.arctan2(-hy[1], -hy[0])), -8)
    look = cell.seat_world(0)[:3, 3] + np.array([0, 0, 0.012]) - hx * 0.02
    return e.free_camera(look, 0.2, np.degrees(np.arctan2(-hx[1], -hx[0])) + 35, -24)


def renderer(run):
    if not hasattr(run, "_cam"):
        run._cam = camera_for(run)
    return run.e.render(camera=run._cam, width=PANEL[0], height=PANEL[1])


def _font(size, bold=False):
    from matplotlib import font_manager
    from PIL import ImageFont
    path = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans",
                                                              weight="bold" if bold else "normal"))
    return ImageFont.truetype(path, size)


def compose_gif(runs, path, fps=15, end_hold_s=1.5):
    """2x2: columns position | impedance, rows 3 mm across | gear on clip. Frames are taken
    every FRAME_DT of sim time and played at `fps` (FRAME_DT 1/30, fps 15: half speed)."""
    from PIL import Image, ImageDraw
    f_lab, f_st, f_hd, f_big = _font(15, True), _font(14), _font(17, True), _font(20, True)
    W, H = 2 * PANEL[0], 2 * PANEL[1] + HEADER
    n = max(len(r.frames) for r in runs)
    out = []
    for k in range(n + int(end_hold_s * fps)):
        img = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(img)
        for c, title in enumerate(("Position control (twin's stiff joint gains)",
                                   "Impedance control (workflow 1.1, 20 N cap)")):
            d.text((c * PANEL[0] + PANEL[0] // 2, HEADER // 2), title, fill=(25, 25, 25), font=f_hd, anchor="mm")
        for r in runs:
            row, col = r.case["row"], r.case["col"]
            x0, y0 = col * PANEL[0], HEADER + row * PANEL[1]
            j = min(k, len(r.frames) - 1)
            t, frame, F = r.frames[j]
            img.paste(Image.fromarray(frame), (x0, y0))
            rec = r.rec[min(range(len(r.rec)), key=lambda i: abs(r.rec[i]["t"] - t))]
            u = np.mean([uv[0] for uv in rec["clip_uv"]])
            v = max(uv[1] for uv in rec["clip_uv"])
            lab = f"{r.case['key']}  {FAULT_LABEL[r.case['fault']]}"
            d.rectangle([x0, y0, x0 + PANEL[0] - 1, y0 + 24], fill=(255, 255, 255))
            d.text((x0 + 8, y0 + 4), lab, fill=(25, 25, 25), font=f_lab)
            d.rectangle([x0, y0 + PANEL[1] - 26, x0 + PANEL[0] - 1, y0 + PANEL[1] - 1], fill=(255, 255, 255))
            d.text((x0 + 8, y0 + PANEL[1] - 22),
                   f"t {t:4.2f} s   force {F:5.1f} N   tube {abs(u):3.1f} mm across, {max(v, 0):4.1f} mm up",
                   fill=(25, 25, 25), font=f_st)
            if k >= len(r.frames) - 1:
                res = r.result
                msg = f"{res['outcome']} | peak {res['peak_force_n']:.0f} N"
                good = res["outcome"] == "seated"
                col_ = (10, 120, 30) if good else (200, 50, 50)
                tw = d.textlength(msg, font=f_big)
                d.rectangle([x0 + PANEL[0] / 2 - tw / 2 - 10, y0 + 34, x0 + PANEL[0] / 2 + tw / 2 + 10, y0 + 64],
                            fill=(255, 255, 255), outline=col_, width=2)
                d.text((x0 + PANEL[0] / 2, y0 + 49), msg, fill=col_, font=f_big, anchor="mm")
        d.line([(PANEL[0], HEADER), (PANEL[0], H)], fill=(255, 255, 255), width=3)
        d.line([(0, HEADER + PANEL[1]), (W, HEADER + PANEL[1])], fill=(255, 255, 255), width=3)
        out.append(img)
    both = Image.new("RGB", (W, 2 * H))  # a palette that has the mid-push frame's and the banners' colours
    both.paste(out[min(len(out) - 1, n // 2)], (0, 0))
    both.paste(out[-1], (0, H))
    pal = both.quantize(colors=160, method=Image.Quantize.MEDIANCUT)
    frames = [im.quantize(palette=pal, dither=Image.Dither.NONE) for im in out]
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=int(1000 / fps), loop=0,
                   optimize=False, disposal=1)
    return dict(frames=len(frames), fps=fps, seconds=round(len(frames) / fps, 2),
                slow_motion=round(1 / (FRAME_DT * fps), 2), bytes=os.path.getsize(path), size_px=[W, H])


def plot(runs, path):
    """Two small multiples per fault: the clamp's force on the auger, and the TCP's height."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, ink2, grid = "#191919", "#666666", "#e6e6e6"
    colour = {"position": "#257de0", "impedance": "#f47230"}
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": ink2,
                         "axes.labelcolor": ink, "xtick.color": ink2, "ytick.color": ink2})
    fig, axs = plt.subplots(2, 2, figsize=(11, 7), sharex="col", constrained_layout=True)
    ends = {}
    for c, fault in enumerate(("across", "gear")):
        for r in [r for r in runs if r.case["fault"] == fault]:
            t = np.array([x["t"] for x in r.rec])
            F = np.array([x["F_mag"] for x in r.rec])
            z = np.array([x["tcp_z_mm"] for x in r.rec])
            col = colour[r.mode]
            lab = f"{r.case['key']} {MODE_LABEL[r.mode].split()[0].lower()}: {r.result['outcome']}"
            for ax, y in ((axs[0, c], F), (axs[1, c], z)):
                ax.plot(t, y, color=col, lw=2, label=lab, solid_capstyle="round")
                ends.setdefault(id(ax), (ax, []))[1].append((t[-1], y[-1], r.case["key"]))
            i = int(np.argmax(F))
            axs[0, c].plot(t[i], F[i], "o", ms=7, color=col, mec="white", mew=2, zorder=5)
            axs[0, c].annotate(f"{F[i]:.1f} N", (t[i], F[i]), textcoords="offset points", xytext=(6, 6),
                               color=ink, fontsize=9)
        axs[0, c].axhline(F_CAP, color=ink2, lw=1, ls=(0, (4, 3)))
        axs[0, c].text(0.02, F_CAP, f"{F_CAP:.0f} N cap", color=ink2, fontsize=9, va="bottom",
                       transform=axs[0, c].get_yaxis_transform())
        axs[1, c].axhline(0, color=ink2, lw=1, ls=(0, (4, 3)))
        axs[1, c].text(0.02, 0, "seated", color=ink2, fontsize=9, va="bottom", transform=axs[1, c].get_yaxis_transform())
        axs[0, c].set_title(f"{'A1 / B1' if fault == 'across' else 'A2 / B2'}: {FAULT_LABEL[fault]}",
                            color=ink, loc="left", fontsize=11, fontweight="bold")
        axs[0, c].set_ylabel("force on the auger from the clamp (N)")
        axs[1, c].set_ylabel("TCP height above its seated height (mm)")
        axs[1, c].set_xlabel("time from the start of the push (s)")
        axs[0, c].legend(frameon=False, loc="upper left", bbox_to_anchor=(0.0, 0.93), fontsize=9, labelcolor=ink)
        for ax in axs[:, c]:
            ax.grid(True, color=grid, lw=0.8)
            ax.set_axisbelow(True)
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
            ax.set_xlim(left=0)
    for ax, labels in ends.values():  # end labels, spread apart where the lines end together
        lo, hi = ax.get_ylim()
        gap = 0.06 * (hi - lo)
        labels.sort(key=lambda x: x[1])
        ys = [y for _, y, _ in labels]
        for i in range(1, len(ys)):
            ys[i] = max(ys[i], ys[i - 1] + gap)
        for (x, _, key), y in zip(labels, ys):
            ax.text(x + 0.04, y, key, color=ink, fontsize=10, va="center", fontweight="bold")
    fig.suptitle("Pushing an auger into workflow 1's clamp in the Digital Twin (24 mm/s, clips softened to "
                 f"{CLIP_N:.0f} N each)", color=ink, fontsize=12, x=0.01, ha="left")
    fig.savefig(path, dpi=110, facecolor="white")
    plt.close(fig)


def series(rec, every=0.02):
    out, nxt = [], 0.0
    for x in rec:
        if x["t"] + 1e-9 >= nxt:
            nxt += every
            out.append(dict(t=round(x["t"], 3), force_n=round(x["F_mag"], 2), force_up_n=round(x["F_up"], 2),
                            tcp_z_mm=round(x["tcp_z_mm"], 2), tcp_across_mm=round(x["tcp_across_mm"], 2),
                            clip_uv_mm=x["clip_uv"], eq_z_mm=None if x["eq_z_mm"] is None else round(x["eq_z_mm"], 2),
                            tau_ext_nm=[round(v, 2) for v in x["tau_ext"]]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--no-gif", action="store_true")
    ap.add_argument("--clip-n", type=float, default=CLIP_N,
                    help="soften the clips so pushing into one takes this many N (0: the twin's PLA, ~18 N)")
    ap.add_argument("--pitch-k", type=float, default=PITCH_K,
                    help="impedance stiffness about the across axis (tilting the tube), N*m/rad")
    ap.add_argument("--cases", default="A1,B1,A2,B2", help="any of A1,B1,A2,B2 and the lined-up A0,B0")
    ap.add_argument("--lift-mm", type=float, default=START_LIFT_MM)
    ap.add_argument("--no-weld", action="store_true", help="hold the auger by finger friction only")
    ap.add_argument("--out", default="push_compare", help="file name stem in media/")
    args = ap.parse_args()
    cfg = load_config()
    clip_e, push0 = None, None
    if args.clip_n:
        clip_e, push0 = clip_e_for(args.clip_n, cfg)
    k_rot = (K_ROT[0], args.pitch_k, K_ROT[2])
    runs = []
    for case in CASES + CONTROLS:
        if case["key"] not in args.cases.split(","):
            continue
        t0 = time.time()
        run = Run(cfg, case, clip_e, k_rot, args.lift_mm, render=None if args.no_gif else renderer,
                  weld=not args.no_weld)
        res = run.run()
        runs.append(run)
        print(f"{case['key']} {res['outcome']:20s} {res['duration_s']:5.2f} s  peak {res['peak_force_n']:6.2f} N "
              f"(snap {res['peak_snap_n']:.2f}, rigid {res['peak_rigid_n']:.2f})  final TCP {res['final_tcp_z_mm']:+.2f} mm"
              f"  wall {time.time() - t0:.1f} s", flush=True)
    os.makedirs(MEDIA, exist_ok=True)
    stem = os.path.join(MEDIA, args.out)
    summary = dict(
        twin_commit=twin_setup.PINNED, speed_mm_s=SPEED * 1000, start_lift_mm=args.lift_mm, across_mm=ACROSS_MM,
        gear_shift_mm=GEAR_SHIFT_MM, grasp_s_mm=GRASP_S_MM, grip_n_per_jaw=GRIP_N, welded_grip=not args.no_weld,
        clip=dict(push_in_n_each=args.clip_n or round(push0 or 17.9, 2), E_mpa=round(clip_e, 1) if clip_e else 3000.0,
                  twin_default_push_in_n=17.9, twin_default_E_mpa=3000.0),
        impedance=dict(k_lin_n_m=dict(along=K_LIN[0], across=K_LIN[1], up=K_LIN[2]),
                       k_rot_nm_rad=dict(roll=k_rot[0], pitch=k_rot[1], yaw=k_rot[2]), damping="2*sqrt(K)",
                       force_cap_n=F_CAP, press_mm=PRESS_MM, seat_tol_mm=SEAT_TOL_MM, block_s=BLOCK_S,
                       backoff_mm=BACKOFF_MM),
        position=dict(kp=cfg.robot["control"]["kp"], kd=cfg.robot["control"]["kd"],
                      torque_limit_nm=cfg.robot["joints"]["max_torque_nm"], hold_s=HOLD_S),
        runs={r.case["key"]: dict(r.result, series_20ms=series(r.rec)) for r in runs})
    if runs and all(r.case["fault"] != "none" for r in runs) and len(runs) == 4:
        plot(runs, stem + ".png")
        if not args.no_gif:
            summary["gif"] = compose_gif(runs, stem + ".gif")
            print("gif", summary["gif"])
    with open(stem + ".json", "w") as fh:
        json.dump(summary, fh, indent=1, default=float)
    print("wrote", stem + ".json")
    return summary


if __name__ == "__main__":
    main()
