"""A small closed-loop task in the clips twin for comparing robot policies (PR 77, 2026-12-30):
"push the black clip off the front edge" with the PiPER's closed auger sleeves.

What it is:
  * The physics is clips_off_plate's: clip 2's sliced mesh (loose, PLA on textured PEI), the plate
    at its measured height (8.2 mm under the arm's model), the table below, MuJoCo at 0.5 ms.
  * The pusher is the closed pair of sleeves at the arm's real pose. Every commanded position
    goes through Print Removal's IK and keep-out checks (vendor/pr_kin.py): J4 = 0, J5 <= 69,
    J6 in -52..38, 20-25 mm from the gantry, toolhead, screen and tubes. A command that fails a
    check is refused and the sleeves stay put, as jog.py would refuse it on the real arm.
  * The closing line is fixed at 90 deg (across the plate's Y axis: a flat 48 mm face pushes -Y),
    the only one the third try used for its successful -Y sweeps.
  * One step: move the tips' centre by (dx, dy), each clipped to +-STEP_MM, at either the push
    height (lowest sleeve corner 2.5 mm above the plate) or the travel height (30 mm up).
  * Observation: the tips (x, y, up?), the clip (x, y, cos yaw, sin yaw), and, for image
    policies, renders from a front camera like mpzy's and a camera on the wrist.
  * Success: the clip leaves the plate over the front edge (Y < 0) and lands on the table.
    Off any other edge or a timeout is a failure.

Domain randomisation per episode (seeded): friction (plate 0.25-0.45, PLA 0.30-0.50), the clip's
start (X 40-165, Y 40-150, any yaw), and the arm's aim error (up to 3 mm, a fixed offset per
episode, as measured on the real arm after correction).
"""
import math
import os
import sys

import numpy as np
import mujoco

HERE = os.path.dirname(os.path.abspath(__file__))
COP = os.path.join(HERE, "..", "clips_off_plate")
sys.path.insert(0, COP)
import clip_sim as C  # noqa: E402
from clip_sim import K, MM  # noqa: E402
import housing_tool as H  # noqa: E402

STEP_MM = 8.0
PUSH_LOW_MM = 2.5            # lowest sleeve corner above the (real) plate while pushing (pr_kin allows 0.5)
TRAVEL_MM = 30.0
CLOSE_DEG = 90.0
SPEED_MM_S = 10.0
MAX_STEPS = int(os.environ.get("PUSH_MAX_STEPS", "60"))   # 150 for the hard set (see README)
READY = (120.0, 60.0)
LAND_N = 2.0                 # a descent stops when the sleeves press the clip harder than this        # where an episode starts: tips over the plate's front, up


def scene_xml(mu_plate, mu_pla, clip_xyyaw):
    """The clips_off_plate scene with bare sleeves, no foot, and two cameras."""
    xml = H.build(clip_xyyaw, [], None, mu_plate=mu_plate, mu_pla=mu_pla)
    cams = ('<camera name="front" pos="0.27 -0.14 0.19" xyaxes="0.788 0.616 0 -0.348 0.445 0.825" fovy="55"/>')
    xml = xml.replace('<body name="tool" mocap="true" pos="0.2 0.1 0.15">',
                      cams + '\n    <body name="tool" mocap="true" pos="0.2 0.1 0.15">\n'
                      '      <camera name="wrist" pos="0 -0.08 0.09" xyaxes="1 0 0 0 0.81 0.59" fovy="80"/>')
    return xml


class PushEnv:
    def __init__(self, seed=0, render=False, size=256, clip_start=None):
        self.rng = np.random.default_rng(seed)
        r = self.rng
        self.mu_plate, self.mu_pla = float(r.uniform(0.25, 0.45)), float(r.uniform(0.30, 0.50))
        if clip_start is None:
            clip_start = (float(r.uniform(40, 165)), float(r.uniform(40, 150)), float(r.uniform(-180, 180)))
        self.clip0 = clip_start
        a = r.uniform(0, 2 * math.pi)
        e = r.uniform(0, 3.0)
        self.aim = np.array([e * math.cos(a), e * math.sin(a), 0.0])
        self.model = mujoco.MjModel.from_xml_string(scene_xml(self.mu_plate, self.mu_pla, clip_start))
        self.data = mujoco.MjData(self.model)
        self.cid = self.model.body("clip2").id
        self.sleeve_ids = {self.model.body("sleeve_p").id, self.model.body("sleeve_n").id}
        self.landed_on_clip = 0
        self.renderer = mujoco.Renderer(self.model, size, size) if render else None
        self.tips = np.array([READY[0], READY[1]])
        self.up = True
        self.close = CLOSE_DEG
        self.q = None
        self.steps = 0
        self.refused = 0
        self.trace = []
        self.frames = []
        self._place(self.tips, self.up, settle=True)

    # -- the arm
    def _pose(self, xy, up, close=None):
        """IK and checks for the tips at plate xy, at push or travel height, closing line `close`
        (default: the current one). Returns (q, pos_m, quat) or None if refused."""
        close = self.close if close is None else close
        try:
            q, pos, quat, R, _ = H.tool_pose_real(xy[0], xy[1], 10.0, close, seed=self.q)
            lows = [10.0 + (R @ np.array([a * C.SLEEVE_T, b * C.SLEEVE_W / 2, 0]))[2] for a in (-1, 1) for b in (-1, 1)]
            z = 10.0 + (TRAVEL_MM if up else PUSH_LOW_MM) - min(lows)
            q, pos, quat, R, _ = H.tool_pose_real(xy[0], xy[1], z, close, seed=q)
        except K.IKError:
            return None
        if H.arm_problems(q, R, pos / MM, None, None):
            return None
        return q, pos, quat

    def _place(self, xy, up, settle=False):
        p = self._pose(xy, up)
        if p is None:      # the start pose must be legal
            raise RuntimeError(f"start pose {xy} refused")
        self.q, pos, quat = p
        self.data.mocap_pos[0] = pos + self.aim * MM
        self.data.mocap_quat[0] = quat
        mujoco.mj_forward(self.model, self.data)
        if settle:
            for _ in range(400):
                mujoco.mj_step(self.model, self.data)

    def joints(self):
        return list(self.q)

    # -- observation
    def clip_state(self):
        p = self.data.xpos[self.cid] / MM
        R = self.data.xmat[self.cid].reshape(3, 3)
        yaw = math.atan2(R[1, 0], R[0, 0])
        return p, yaw

    def obs(self):
        p, yaw = self.clip_state()
        return np.array([self.tips[0], self.tips[1], float(self.up), p[0], p[1], math.cos(yaw), math.sin(yaw)])

    def images(self):
        out = {}
        for cam in ("front", "wrist"):
            self.renderer.update_scene(self.data, camera=cam)
            out[cam] = self.renderer.render().copy()
        return out

    # -- step
    def step(self, dx, dy, up, close=None):
        """Move the tips by (dx, dy) mm (clipped) at push (up = False) or travel height. Changing
        height happens first, in place. close: a new closing line (deg), turned to in place at
        travel height before anything else (planner_close only; the rest keep 90)."""
        self.steps += 1
        dx, dy = float(np.clip(dx, -STEP_MM, STEP_MM)), float(np.clip(dy, -STEP_MM, STEP_MM))
        legs = []
        new_close = self.close
        if close is not None and abs(close - self.close) > 0.5:
            new_close = float(close)
            legs.append((self.tips.copy(), True, new_close))
            if not up:
                legs.append((self.tips.copy(), False, new_close))
        elif bool(up) != self.up:
            legs.append((self.tips.copy(), bool(up), new_close))
        target = self.tips + np.array([dx, dy])
        legs.append((target, bool(up), new_close))
        for xy, u, cl in legs:
            p = self._pose(xy, u, cl)
            if p is None:
                self.refused += 1
                break
            q, pos, quat = p
            a, b = self.data.mocap_pos[0].copy(), pos + self.aim * MM
            qa, qb = self.data.mocap_quat[0].copy(), quat
            T = max(np.linalg.norm(b - a) / MM / SPEED_MM_S, 0.1)
            n = int(T / self.model.opt.timestep)
            descending = self.up and not u
            blocked = False
            for i in range(n):
                f = (i + 1) / n
                self.data.mocap_pos[0] = a * (1 - f) + b * f
                qq = qa * (1 - f) + (qb if np.dot(qa, qb) >= 0 else -qb) * f
                self.data.mocap_quat[0] = qq / np.linalg.norm(qq)
                mujoco.mj_step(self.model, self.data)
                if descending and i % 10 == 0 and self._sleeve_on_clip_N() > LAND_N:
                    blocked = True
                    break
            if blocked:
                # the sleeves came down on the clip: the arm stops and goes back up, as a person
                # jogging it would (the kinematic tool would otherwise crush the clip out sideways)
                self.landed_on_clip += 1
                self.refused += 1
                back = self.data.mocap_pos[0].copy()
                for i in range(200):
                    self.data.mocap_pos[0] = back * (1 - (i + 1) / 200) + a * (i + 1) / 200
                    mujoco.mj_step(self.model, self.data)
                break
            self.q, self.tips, self.up, self.close = q, np.array(xy, float), u, cl
        cp, _ = self.clip_state()
        self.trace.append([round(float(self.tips[0]), 1), round(float(self.tips[1]), 1), int(self.up),
                           round(float(cp[0]), 1), round(float(cp[1]), 1), round(float(cp[2]), 1)])
        done, info = self.status()
        return self.obs(), done, info

    def _sleeve_on_clip_N(self):
        """Total normal force between the sleeves and the clip (N)."""
        m, d = self.model, self.data
        tot = 0.0
        f6 = np.zeros(6)
        for k in range(d.ncon):
            c = d.contact[k]
            b1, b2 = m.geom_bodyid[c.geom1], m.geom_bodyid[c.geom2]
            if (b1 == self.cid and b2 in self.sleeve_ids) or (b2 == self.cid and b1 in self.sleeve_ids):
                mujoco.mj_contactForce(m, d, k, f6)
                tot += abs(f6[0])
        return tot

    def status(self):
        p, _ = self.clip_state()
        off = p[2] < -20.0
        if off:
            for _ in range(600):         # let it land
                mujoco.mj_step(self.model, self.data)
            p, _ = self.clip_state()
        front = off and p[1] < 0.0
        done = off or self.steps >= MAX_STEPS
        return done, {"success": bool(front), "off_elsewhere": bool(off and not front),
                      "steps": self.steps, "refused": self.refused, "landed_on_clip": self.landed_on_clip, "clip_end": [round(float(v), 1) for v in p]}


def starts(n=20, seed=7, hard=False):
    """The same clip starts for every method, from one seed, any yaw.
    Main set: centre X 50-165, Y 25-75, where the closed sleeves can get behind the clip: with
    the closing line at 90 deg the keep-outs stop the tips at Y 96-120 (depending on X), so a
    clip whose back is further than ~70-94 mm can't be swept -Y from behind.
    Hard set (hard=True): centre Y 75-125, which needs something other than a -Y sweep."""
    r = np.random.default_rng(seed + (100 if hard else 0))
    ylo, yhi = (75, 125) if hard else (25, 75)
    return [(float(r.uniform(50, 165)), float(r.uniform(ylo, yhi)), float(r.uniform(-180, 180))) for _ in range(n)]


def clip_extent(env):
    """The clip's footprint (plate mm): min x, max x, min y, max y."""
    pts = []
    m, d = env.model, env.data
    for g in range(m.ngeom):
        if m.geom_bodyid[g] != env.cid or m.geom_type[g] != mujoco.mjtGeom.mjGEOM_BOX:
            continue
        c = d.geom_xpos[g]
        R = d.geom_xmat[g].reshape(3, 3)
        hx, hy, _ = m.geom_size[g]
        for a in (-1, 1):
            for b in (-1, 1):
                pts.append((c + R @ np.array([a * hx, b * hy, 0]))[:2] / MM)
    pts = np.array(pts)
    return pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()
