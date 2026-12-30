"""Taking issue 119's two clips off the A1 mini's plate with the auger sleeves (MuJoCo).

The question (PR 77, 2026-12-30): with the housing gone, how can a closed gripper push each
clip loose and away, can the sleeves then grip one, and if not, which edge should it go off?

What is modelled, and where:
  * PLATE FRAME, metres: X along the plate's width (+X toward the arm), Y front to back (the
    bed rolls along Y), Z up from the plate's top. The plate is 184 mm square; the table is
    PLATE_TOP_Z below it. The printer's pedestal under the plate is a guess (PEDESTAL_X).
  * THE CLIPS (clip_geoms): the sliced meshes (clips_plate.json, from Print Removal's
    parts_plate.json) are 10 mm prisms, so each is cut into 1 mm rows and every row's runs
    become boxes. Free bodies, PLA density, friction CLIP_PLATE_MU on the textured plate.
  * "STUCK" (Stick): a weld to the plate that breaks when the load on it, as a share of what
    the clip's 410 mm^2 footprint holds at STICK_KPA, passes 1 (shear, pull and twist,
    squared and added). STICK_KPA = 0 is a loose clip.
  * THE SLEEVES (sleeve_geoms): PR 44's auger-swap sleeves, 48.4 mm wide and 22 mm thick,
    tips 152.1 mm from the flange. Their inner faces touch a flat wall only on two 2 mm lips,
    1-3 mm above the tip, in two 19.2 mm pads either side of a 10 mm notch; the 25.2 mm bore
    above is recessed. The tooth 31-33 mm up is too high for a 10 mm clip and is left out.
    Each sleeve slides on the closing line with a position servo capped at SQUEEZE_N (the
    1.5 N m effort limit is about 12 N).
  * THE ARM: kinematic (the PiPER is position controlled and far stiffer than a 5 g clip).
    Every pose comes from Print Removal's own IK (vendor/pr_kin.py, piper_sdk's DH table,
    J4 = 0, J5 <= 69, J6 in -52..38), so the tool's lean and the closing line's direction are
    the ones the real arm would have. The gripper is a mocap body at the sleeves' tips.

Run:  python clip_sim.py            (all scenarios, report -> output/clip_report.json)
      python clip_sim.py --gif      (also renders docs/clips_push.gif)
"""
import argparse
import json
import math
import os
import sys

import numpy as np
import mujoco

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "vendor"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "Arm Control"))
import pr_settings as S  # noqa: E402
import pr_kin as K  # noqa: E402

MM = 1e-3
PLATE = 184.0
PLATE_TOP_Z = S.PLATE_TOP_Z          # plate top above the table (88.4 mm)
PEDESTAL_X = (40.0, 144.0)           # GUESS: the bed's pedestal, under the plate's middle
CLIP_H = 10.0
CLIP_DENSITY = 1100.0                # kg/m^3: PLA at about 90 % fill -> 4.5 g per clip
CLIP_PLATE_MU = 0.35                 # PLA on textured PEI
CLIP_SLEEVE_MU = 0.40                # PLA on PLA (the sleeves' printed shell)
TABLE_MU = 0.45
SQUEEZE_N = 12.0
FOOTPRINT_MM2 = 410.0
SLEEVE_W, SLEEVE_T, SLEEVE_H = 48.4, 22.0, 70.0
LIP = (1.0, 3.05)                    # mm above the tip
PAD_W, NOTCH_W = 19.2, 10.0
BORE_R = 12.6


# ---------------------------------------------------------------- the clips
def clip_boxes(name, row=1.0):
    """The clip's footprint (a 10 mm prism) as boxes: (cx, cy, hx, hy) in plate mm."""
    from shapely.geometry import LineString, Polygon
    d = json.load(open(os.path.join(HERE, "clips_plate.json")))["parts"][name]
    v, t = np.array(d["v"]), np.array(d["t"])
    import trimesh
    m = trimesh.Trimesh(v, t, process=False)
    sec = m.section(plane_origin=[0, 0, 2.0], plane_normal=[0, 0, 1])
    loops = sorted((Polygon(np.array(x)[:, :2]) for x in sec.discrete), key=lambda p: -p.area)
    poly = loops[0]
    for hole in loops[1:]:
        if poly.contains(hole.representative_point()):
            poly = poly.difference(hole)
    y0, y1 = poly.bounds[1], poly.bounds[3]
    boxes = []
    for y in np.arange(y0 + row / 2, y1, row):
        cut = poly.intersection(LineString([(poly.bounds[0] - 1, y), (poly.bounds[2] + 1, y)]))
        segs = getattr(cut, "geoms", [cut])
        for s in segs:
            if s.is_empty or s.length < 0.3:
                continue
            xa, xb = s.bounds[0], s.bounds[2]
            boxes.append(((xa + xb) / 2, y, (xb - xa) / 2, row / 2))
    return boxes, poly


# ---------------------------------------------------------------- the sleeves
def sleeve_geoms(side):
    """Geoms of one sleeve in its own frame: x along the closing line, away from the other
    sleeve; inner face at x = 0; y across (its 48.4 mm width); z up the tool, tip at z = 0."""
    g = []

    def box(x0, x1, y0, y1, z0, z1, rgba="0.95 0.55 0.15 0.8"):
        g.append(f'<geom type="box" pos="{(x0 + x1) / 2 * MM:.5f} {(y0 + y1) / 2 * MM:.5f} '
                 f'{(z0 + z1) / 2 * MM:.5f}" size="{(x1 - x0) / 2 * MM:.5f} {(y1 - y0) / 2 * MM:.5f} '
                 f'{(z1 - z0) / 2 * MM:.5f}" rgba="{rgba}" class="sleeve"/>')
    hw = SLEEVE_W / 2
    # below the lip: chamfered back 1 mm
    box(1.0, SLEEVE_T, -hw, hw, 0.0, LIP[0])
    # the two lip pads (the only flat contact low down) and the notch between them
    for s in (-1, 1):
        a, b = NOTCH_W / 2, NOTCH_W / 2 + PAD_W
        box(0.0, SLEEVE_T, min(s * a, s * b), max(s * a, s * b), LIP[0], LIP[1], "0.9 0.2 0.1 1")
    box(3.0, SLEEVE_T, -NOTCH_W / 2, NOTCH_W / 2, LIP[0], LIP[1])
    # the bore: recessed by the circle's depth (at least 0.5 mm), in 1 mm slices up to 31 mm
    zc = (LIP[1] + 31.15) / 2
    for z in np.arange(LIP[1], 31.15, 1.0):
        dz = abs(z + 0.5 - zc)
        rec = max(0.5, math.sqrt(max(BORE_R ** 2 - dz ** 2, 0.0)))
        box(rec, SLEEVE_T, -hw, hw, z, min(z + 1.0, 31.15))
    box(0.0, SLEEVE_T, -hw, hw, 31.15, SLEEVE_H)
    return "\n".join(g)


# ---------------------------------------------------------------- the scene
def build(clips, gripper_open_mm=0.0):
    """clips: {name: (dX, dY, dyaw_deg, stuck)} offsets from where it was printed."""
    parts = []
    for name, (dx, dy, dyaw) in clips.items():
        boxes, poly = clip_boxes(name)
        cx, cy = poly.centroid.x, poly.centroid.y
        geoms = "\n".join(
            f'<geom type="box" pos="{(bx - cx) * MM:.5f} {(by - cy) * MM:.5f} 0" '
            f'size="{hx * MM:.5f} {hy * MM:.5f} {CLIP_H / 2 * MM:.5f}" class="clip"/>'
            for bx, by, hx, hy in boxes)
        # feet: points along the outline, bottom and top, carry the contact with the plate
        # and the table (friction CLIP_PLATE_MU); the boxes only meet the sleeves
        ring = poly.exterior if hasattr(poly, "exterior") else poly.geoms[0].exterior
        n_feet = 28
        r = 0.6
        for k in range(n_feet):
            pt = ring.interpolate(k / n_feet, normalized=True)
            for zz in (-CLIP_H / 2 + r, CLIP_H / 2 - r):
                geoms += (f'\n<geom class="foot" pos="{(pt.x - cx) * MM:.5f} {(pt.y - cy) * MM:.5f} '
                          f'{zz * MM:.5f}"/>')
        q = np.zeros(4)
        mujoco.mju_euler2Quat(q, [0, 0, math.radians(dyaw)], "xyz")
        parts.append(f'''<body name="{name}" pos="{(cx + dx) * MM:.5f} {(cy + dy) * MM:.5f} {CLIP_H / 2 * MM + 1e-5:.5f}" quat="{q[0]} {q[1]} {q[2]} {q[3]}">
          <freejoint name="{name}"/>{geoms}</body>''')
    half = gripper_open_mm / 2
    xml = f'''<mujoco model="clips_off_plate">
  <compiler angle="radian" autolimits="true"/>
  <size memory="256M"/>
  <option timestep="0.0005" cone="pyramidal" gravity="0 0 -9.81"/>
  <visual><global offwidth="960" offheight="720"/><quality shadowsize="4096"/></visual>
  <default>
    <geom solref="0.004 1" solimp="0.95 0.99 0.0005"/>
    <default class="clip"><geom density="{CLIP_DENSITY}" friction="{CLIP_SLEEVE_MU} 0.002 0.0001" rgba="0.08 0.08 0.08 1" condim="3" contype="2" conaffinity="2"/></default>
    <default class="foot"><geom type="sphere" size="0.0006" density="0" friction="{CLIP_PLATE_MU} 0.002 0.0001" condim="3" contype="1" conaffinity="1" rgba="0.08 0.08 0.08 1" group="3"/></default>
    <default class="sleeve"><geom friction="{CLIP_SLEEVE_MU} 0.002 0.0001" condim="3" density="1200" contype="2" conaffinity="3"/></default>
  </default>
  <asset>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.86 0.8 0.68" rgb2="0.82 0.76 0.64" width="512" height="512"/>
    <material name="wood" texture="grid" texrepeat="12 12"/>
  </asset>
  <worldbody>
    <light pos="0.1 -0.3 0.6" dir="0 0.4 -1" diffuse="0.8 0.8 0.8"/>
    <light pos="0.3 0.3 0.5" dir="-0.4 -0.4 -1" diffuse="0.4 0.4 0.4"/>
    <geom name="table" type="plane" size="1 1 0.01" pos="0 0 {-PLATE_TOP_Z * MM}" material="wood" friction="{TABLE_MU} 0.002 0.0001"/>
    <geom name="plate" type="box" pos="{PLATE / 2 * MM} {PLATE / 2 * MM} -0.002" size="{PLATE / 2 * MM} {PLATE / 2 * MM} 0.002" rgba="0.55 0.56 0.6 1" friction="{CLIP_PLATE_MU} 0.002 0.0001"/>
    <geom name="pedestal" type="box" pos="{sum(PEDESTAL_X) / 2 * MM} {PLATE / 2 * MM} {(-PLATE_TOP_Z - 4) / 2 * MM}" size="{(PEDESTAL_X[1] - PEDESTAL_X[0]) / 2 * MM} {PLATE / 2 * MM} {(PLATE_TOP_Z - 4) / 2 * MM}" rgba="0.75 0.76 0.78 1"/>
    {"".join(parts)}
    <body name="tool" mocap="true" pos="0.2 0.1 0.1">
      <geom type="box" pos="0 0 {(SLEEVE_H + 25) * MM}" size="0.028 0.024 0.025" rgba="0.3 0.3 0.32 0.35" contype="0" conaffinity="0"/>
      <body name="sleeve_p" pos="0 0 0">
        <joint name="fp" type="slide" axis="1 0 0" range="-0.0001 0.035" damping="20"/>
        {sleeve_geoms(1)}
      </body>
      <body name="sleeve_n" pos="0 0 0" euler="0 0 3.14159265">
        <joint name="fn" type="slide" axis="1 0 0" range="-0.0001 0.035" damping="20"/>
        {sleeve_geoms(-1)}
      </body>
    </body>
  </worldbody>
  <contact><exclude body1="sleeve_p" body2="sleeve_n"/></contact>
  <actuator>
    <position name="fp" joint="fp" kp="3000" forcerange="-{SQUEEZE_N} {SQUEEZE_N}" ctrlrange="-0.0001 0.035"/>
    <position name="fn" joint="fn" kp="3000" forcerange="-{SQUEEZE_N} {SQUEEZE_N}" ctrlrange="-0.0001 0.035"/>
  </actuator>
</mujoco>'''
    return xml


# ---------------------------------------------------------------- arm poses (Print Removal's IK)
def arm_to_plate(p):
    x0, y0, z0, yaw = S.PLATE_POSE
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    dx, dy = p[0] - x0, p[1] - y0
    return np.array([c * dx + s * dy, -s * dx + c * dy, p[2] - z0])


def tool_pose(X, Y, Z, close_deg, seed=None):
    """IK for the sleeves' tips' centre at plate (X, Y, Z) mm with the closing line at
    close_deg (plate frame). Returns (q, pos_m, quat, lowest_corner_mm, lean_deg)."""
    p = S.plate_to_arm(X, Y, Z)
    q = K.ik(p, yaw=close_deg + S.PLATE_POSE[3], seed=seed)
    # where IK put the tips (its TCP is 152.0, the tips 152.1)
    along, across, down = (np.array(v) for v in K.finger_axes(q))
    yaw = math.radians(-S.PLATE_POSE[3])
    Rz = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1]])
    xa, za = Rz @ along, Rz @ (-down)
    ya = np.cross(za, xa)
    R = np.column_stack([xa, ya, za])
    quat = np.zeros(4)
    mujoco.mju_mat2Quat(quat, R.flatten())
    tips = arm_to_plate(K.tips_centre(q))
    # lowest corner of the closed pair: corners at +-(T) along, +-(W/2) across
    lows = [tips[2] + (R @ np.array([a * SLEEVE_T, b * SLEEVE_W / 2, 0]))[2]
            for a in (-1, 1) for b in (-1, 1)]
    lean = 90 + K.reach_and_pitch(q)[2]
    return q, tips * MM, quat, min(lows), lean


def lowest_corner_offset(X, Y, close_deg, gap_mm=0.0):
    _, pos, quat, low, _ = tool_pose(X, Y, 10.0, close_deg)
    return low - 10.0


# ---------------------------------------------------------------- stick
class Stick:
    """A weld from the clip to the plate that breaks under a combined load."""

    def __init__(self, model, data, name, kpa):
        self.kpa, self.name, self.broken = kpa, name, kpa <= 0
        self.bid = model.body(name).id
        self.f_shear = kpa * 1e3 * FOOTPRINT_MM2 * 1e-6            # N
        self.f_pull = self.f_shear
        self.t_twist = self.f_shear * 0.010                         # N m (10 mm effective radius)
        self.peak = 0.0
        self.peak_load = (0, 0, 0)
        self.break_t = None
        if not self.broken:
            self.anchor = data.xipos[self.bid].copy()
            m = model.body_mass[self.bid]
            I = model.body_inertia[self.bid]
            w, z = 1000.0, 0.7                   # rad/s, damping ratio: stable at 0.5 ms
            self.k, self.c = m * w * w, 2 * z * m * w          # 4.5 kN/m: 0.45 mm at 2 N
            self.kr, self.cr = I * w * w, 2 * z * I * w
            self.anchor_q = data.xquat[self.bid].copy()

    def apply(self, model, data):
        """Holds the clip with a stiff spring (via xfrc_applied) and breaks it on overload."""
        if self.broken:
            data.xfrc_applied[self.bid] = 0
            return
        if data.time < 0.3:          # let it settle on the plate first, then bond it there
            self.anchor = data.xipos[self.bid].copy()
            self.anchor_q = data.xquat[self.bid].copy()
            return
        k, c = self.k, self.c
        x = data.xipos[self.bid]
        disp = x - self.anchor
        vel = np.zeros(6)
        mujoco.mj_objectVelocity(model, data, mujoco.mjtObj.mjOBJ_BODY, self.bid, vel, 0)
        f = -k * disp - c * vel[3:]
        # rotational spring about z and the tilts
        q = data.xquat[self.bid]
        dq = np.zeros(3)
        mujoco.mju_subQuat(dq, q, self.anchor_q)
        R = data.ximat[self.bid].reshape(3, 3)   # principal axes (z stays up for a flat clip)
        tq = R @ (-self.kr * (R.T @ dq) - self.cr * (R.T @ vel[:3]))
        shear = math.hypot(f[0], f[1])
        pull = max(-f[2], 0.0)                  # the plate pulling it down = load lifting it
        twist = abs(tq[2])
        load = (shear / self.f_shear) ** 2 + (pull / self.f_pull) ** 2 + (twist / self.t_twist) ** 2
        if load > self.peak:
            self.peak, self.peak_load = load, (shear, pull, twist)
        if load > 1.0:
            self.broken, self.break_t = True, data.time
            data.xfrc_applied[self.bid] = 0
            return
        data.xfrc_applied[self.bid, :3] = f
        data.xfrc_applied[self.bid, 3:] = tq


# ---------------------------------------------------------------- running a motion
class Sim:
    def __init__(self, clips, sticks, gap_mm=0.0, record=None, cam=None):
        self.model = mujoco.MjModel.from_xml_string(build(clips, gap_mm))
        self.data = mujoco.MjData(self.model)
        for j in ("fp", "fn"):     # each sleeve's inner face starts gap/2 from the centre
            self.data.qpos[self.model.jnt_qposadr[self.model.joint(j).id]] = gap_mm / 2 * MM
        mujoco.mj_forward(self.model, self.data)
        self.sticks = {n: Stick(self.model, self.data, n, kpa) for n, kpa in sticks.items()}
        self.gap = gap_mm
        self.data.ctrl[:] = gap_mm / 2 * MM
        self.record, self.cam, self.frames = record, cam, []
        self.renderer = None
        self.log = []
        self.clip_ids = {n: self.model.body(n).id for n in clips}
        self.sleeve_ids = {self.model.body("sleeve_p").id, self.model.body("sleeve_n").id}
        self.q = None
        self.caption = ""
        self.check = True
        self.problems = {}
        self.closest = {}

    def contact_force_on(self, name):
        """Total force (N, world) the sleeves put on clip `name`."""
        bid = self.clip_ids[name]
        tot = np.zeros(3)
        f6 = np.zeros(6)
        for i in range(self.data.ncon):
            con = self.data.contact[i]
            b1 = self.model.geom_bodyid[con.geom1]
            b2 = self.model.geom_bodyid[con.geom2]
            if {b1, b2} & self.sleeve_ids and bid in (b1, b2):
                mujoco.mj_contactForce(self.model, self.data, i, f6)
                fw = con.frame.reshape(3, 3).T @ f6[:3]
                tot += fw if b2 == bid else -fw
        return tot

    def sleeve_plate_force(self):
        """Normal force (N) between the sleeves and the plate (should stay 0)."""
        pid = self.model.geom("plate").id
        f6, tot = np.zeros(6), 0.0
        for i in range(self.data.ncon):
            con = self.data.contact[i]
            if pid in (con.geom1, con.geom2) and (
                    {self.model.geom_bodyid[con.geom1], self.model.geom_bodyid[con.geom2]} & self.sleeve_ids):
                mujoco.mj_contactForce(self.model, self.data, i, f6)
                tot += abs(f6[0])
        return tot

    def set_tool(self, pos, quat):
        self.data.mocap_pos[0] = pos
        self.data.mocap_quat[0] = quat

    def set_gap(self, gap_mm):
        self.data.ctrl[:] = gap_mm / 2 * MM

    def step(self, n=1):
        for _ in range(n):
            for st in self.sticks.values():
                st.apply(self.model, self.data)
            mujoco.mj_step(self.model, self.data)

    def clip_state(self, name):
        bid = self.clip_ids[name]
        p = self.data.xpos[bid] / MM
        R = self.data.xmat[bid].reshape(3, 3)
        yaw = math.degrees(math.atan2(R[1, 0], R[0, 0]))
        tilt = math.degrees(math.acos(max(-1, min(1, R[2, 2]))))
        return p, yaw, tilt

    def snap(self, every_s=0.25):
        if not self.record:
            return
        if self.frames and self.data.time - self.frames[-1][0] < every_s - 1e-9:
            return
        if self.renderer is None:
            self.renderer = mujoco.Renderer(self.model, 360, 480)
            if self.cam is None:
                self.cam = mujoco.MjvCamera()
                self.cam.lookat[:] = (0.10, 0.07, -0.01)
                self.cam.distance, self.cam.azimuth, self.cam.elevation = 0.36, 115.0, -52.0
        self.renderer.update_scene(self.data, camera=self.cam)
        self.frames.append((self.data.time, self.renderer.render().copy(), self.caption))

    def move(self, X0, X1, Y0, Y1, Z0, Z1, close_deg, speed_mm_s, watch=(), log_every=0.05):
        """Straight line of the tips' centre in plate mm, IK every 1 mm, kinematic between."""
        L = math.dist((X0, Y0, Z0), (X1, Y1, Z1))
        n = max(1, int(math.ceil(L / 1.0)))
        poses = []
        q = self.q
        for k in range(n + 1):
            s = k / n
            q, pos, quat, low, lean = tool_pose(X0 + s * (X1 - X0), Y0 + s * (Y1 - Y0),
                                                Z0 + s * (Z1 - Z0), close_deg, seed=q)
            poses.append((pos, quat, low, lean, list(q)))
            if self.check:
                for msg in K.problems(q, max(self.gap, 0.0), grasping=True):
                    if "above the plate" in msg:      # the sleeves' lowest corner: judged here
                        continue
                    key = msg.split(" (")[0]
                    self.problems.setdefault(key, msg)
                cl = K.clearances(q, max(self.gap, 0.0))
                for kname, (dist, what) in cl.items():
                    if kname not in ("bed", "table") and dist < self.closest.get(kname, (1e9,))[0]:
                        self.closest[kname] = (round(dist, 1), what)
        self.q = q
        T = L / speed_mm_s if L > 0 else 0.3
        steps = max(1, int(T / self.model.opt.timestep))
        next_log = self.data.time
        for i in range(steps):
            u = i / steps * n
            k = min(int(u), n - 1)
            f = u - k
            p = poses[k][0] * (1 - f) + poses[k + 1][0] * f if n else poses[0][0]
            qa, qb = poses[k][1], poses[k + 1][1]
            qq = qa * (1 - f) + (qb if np.dot(qa, qb) >= 0 else -qb) * f   # poses 1 mm apart
            qq /= np.linalg.norm(qq)
            self.set_tool(p, qq)
            self.step()
            if self.data.time >= next_log:
                next_log += log_every
                rec = {"t": round(self.data.time, 3), "tips_mm": (p / MM).round(2).tolist(),
                       "lowest_corner_mm": round(poses[k][2], 2), "lean_deg": round(poses[k][3], 2),
                       "q": [round(v, 2) for v in poses[k][4]],
                       "gap_mm": round((self.data.qpos[self.model.jnt_qposadr[self.model.joint('fp').id]]
                                        + self.data.qpos[self.model.jnt_qposadr[self.model.joint('fn').id]]) / MM, 2)}
                for w in watch:
                    cp, yaw, tilt = self.clip_state(w)
                    F = self.contact_force_on(w)
                    rec[w] = {"pos_mm": cp.round(2).tolist(), "yaw_deg": round(yaw, 2), "tilt_deg": round(tilt, 2),
                              "push_N": F.round(3).tolist(), "stuck": not self.sticks[w].broken if w in self.sticks else False}
                self.log.append(rec)
            self.snap()
        return poses

    def hold(self, seconds, watch=()):
        steps = int(seconds / self.model.opt.timestep)
        for i in range(steps):
            self.step()
            if i % 100 == 0:
                self.snap()


# ---------------------------------------------------------------- scenarios
CLIP_CENTRE = {"clip1": (122.0, 62.0), "clip2": (122.0, 118.0)}
CLIP_NAMES = ("clip1", "clip2")


def push_off(clip, kpa, close_deg, Yc, X_start=162.0, X_end=25.0, low_mm=2.5, other=True,
             record=None, cam=None, speed=10.0):
    """Closed gripper, lowest sleeve corner low_mm above the plate, pushing toward plate -X
    from X_start to X_end (tips' centre), the other clip still on the plate if other."""
    clips = {clip: (0, 0, 0)}
    if other:
        clips[[c for c in CLIP_NAMES if c != clip][0]] = (0, 0, 0)
    sticks = {c: kpa for c in clips}
    sim = Sim(clips, sticks, 0.0, record, cam)
    sim.set_gap(0.0)
    off_s = lowest_corner_offset(X_start, Yc, close_deg)
    off_e = lowest_corner_offset(X_end, Yc, close_deg)
    z_s, z_e = low_mm - off_s, low_mm - off_e
    sim.caption = f"{clip}: down to {low_mm:g} mm"
    sim.move(X_start, X_start, Yc, Yc, z_s + 25, z_s, close_deg, 10.0)
    sim.hold(0.2)
    sim.caption = f"{clip}: push -X ({'loose' if kpa <= 0 else f'stuck {kpa:g} kPa'})"
    sim.move(X_start, X_end, Yc, Yc, z_s, z_e, close_deg, speed, watch=list(clips))
    sim.caption = f"{clip}: up"
    sim.move(X_end, X_end, Yc, Yc, z_e, z_e + 30, close_deg, 20.0)
    sim.hold(1.0)
    return sim, clips, (z_s, z_e)


def summarise_push(sim, clip, other):
    st = sim.sticks.get(clip)
    peak = 0.0
    first_move = None
    p0 = None
    max_yaw = 0.0
    max_tilt = 0.0
    other_move = 0.0
    o0 = next((r[other]["pos_mm"][:2] for r in sim.log if other and other in r), None)
    for r in sim.log:
        if clip not in r:
            continue
        F = r[clip]["push_N"]
        peak = max(peak, math.hypot(F[0], F[1]))
        if p0 is None:
            p0 = np.array(r[clip]["pos_mm"])
            y0 = r[clip]["yaw_deg"]
        moved = np.linalg.norm(np.array(r[clip]["pos_mm"][:2]) - p0[:2])
        if first_move is None and moved > 0.5:
            first_move = r["tips_mm"][0]
        if r[clip]["pos_mm"][2] > -5:      # still on the plate
            max_yaw = max(max_yaw, abs(((r[clip]["yaw_deg"] - y0) + 180) % 360 - 180))
            max_tilt = max(max_tilt, r[clip]["tilt_deg"])
        if other and other in r:
            other_move = max(other_move, float(np.linalg.norm(np.array(r[other]["pos_mm"][:2]) -
                                                                  np.array(o0))))
    p, yaw, tilt = sim.clip_state(clip)
    return {
        "peak_push_N": round(peak, 2),
        "stick_broke_at_s": None if st is None or st.break_t is None else round(st.break_t, 2),
        "stick_peak_load": None if st is None else [round(v, 3) for v in st.peak_load],
        "tips_X_when_clip_first_moved": first_move,
        "max_turn_on_plate_deg": round(max_yaw, 1),
        "max_tilt_on_plate_deg": round(max_tilt, 1),
        "final_pos_mm": p.round(1).tolist(),
        "final_on_table": bool(p[2] < -PLATE_TOP_Z + 15),
        "final_tilt_deg": round(tilt, 1),
        "other_clip_moved_mm": round(other_move, 2),
    }


def grip(clip, kpa, close_deg, Xc, Yc, open_mm=46.0, low_mm=1.5, dXY=(0, 0, 0), other=False,
         record=None, cam=None, lift_mm=20.0, z_tips=None):
    """Open to open_mm, come down so the lowest sleeve corner is low_mm above the plate,
    close at SQUEEZE_N, then lift lift_mm. Returns the sim and a summary."""
    clips = {clip: dXY}
    if other:
        clips[[c for c in CLIP_NAMES if c != clip][0]] = (0, 0, 0)
    sim = Sim(clips, {c: kpa for c in clips}, open_mm, record, cam)
    sim.set_gap(open_mm)
    _, _, _, low, lean = tool_pose(Xc, Yc, 10.0, close_deg)
    # the open pair's lowest corner: sleeves further apart, so recompute with the gap
    q, pos, quat, _, _ = tool_pose(Xc, Yc, 10.0, close_deg)
    R = np.zeros(9)
    mujoco.mju_quat2Mat(R, quat)
    R = R.reshape(3, 3)
    lows = [10.0 + (R @ np.array([a * (open_mm / 2 + SLEEVE_T), b * SLEEVE_W / 2, 0]))[2]
            for a in (-1, 1) for b in (-1, 1)]
    z = low_mm - (min(lows) - 10.0) if z_tips is None else z_tips
    sim.caption = f"{clip}: open {open_mm:g}, down"
    sim.move(Xc, Xc, Yc, Yc, z + 25, z, close_deg, 10.0)
    sim.hold(0.2)
    sim.caption = f"{clip}: close at {SQUEEZE_N:g} N"
    sim.set_gap(-0.1)
    plate_F = 0.0
    for _ in range(30):
        sim.hold(0.05)
        plate_F = max(plate_F, sim.sleeve_plate_force())
    jp, jn = (sim.model.jnt_qposadr[sim.model.joint(j).id] for j in ("fp", "fn"))
    gap_closed = (sim.data.qpos[jp] + sim.data.qpos[jn]) / MM
    p_before, yaw_before, _ = sim.clip_state(clip)
    F_squeeze = abs(sim.data.actuator_force[0])
    sim.caption = f"{clip}: lift {lift_mm:g} mm"
    sim.move(Xc, Xc, Yc, Yc, z, z + lift_mm, close_deg, 3.0, watch=[clip])
    sim.hold(0.5)
    p_after, yaw_after, tilt_after = sim.clip_state(clip)
    tips = sim.data.mocap_pos[0] / MM
    lifted = p_after[2] - p_before[2]
    gap_after = (sim.data.qpos[jp] + sim.data.qpos[jn]) / MM
    # how the clip moved relative to the gripper while lifting
    out = {
        "close_deg_plate": close_deg, "lean_deg": round(lean, 1), "tips_z_mm": round(z, 2),
        "lowest_corner_mm": low_mm, "open_mm": open_mm,
        "gap_closed_mm": round(gap_closed, 2), "squeeze_N": round(F_squeeze, 2),
        "gap_after_lift_mm": round(gap_after, 2),
        "clip_lifted_mm": round(lifted, 2), "of_mm": lift_mm,
        "clip_turned_deg": round(((yaw_after - yaw_before) + 180) % 360 - 180, 1),
        "clip_tilt_after_deg": round(tilt_after, 1),
        "slid_in_grip_mm": round(lift_mm - lifted, 2),
        "stick_broke": bool(sim.sticks[clip].broken),
        "held": bool(lifted > 0.8 * lift_mm),
        "sleeve_on_plate_N": round(plate_F, 2),
        "clip_start_mm": [round(v, 1) for v in p_before],
    }
    return sim, out


def clip_outline(sim, name):
    """World XY (mm) of the clip's box corners: what the cameras would show of it."""
    bid = sim.clip_ids[name]
    pts = []
    for g in range(sim.model.ngeom):
        if sim.model.geom_bodyid[g] != bid or sim.model.geom_type[g] != mujoco.mjtGeom.mjGEOM_BOX:
            continue
        c = sim.data.geom_xpos[g]
        R = sim.data.geom_xmat[g].reshape(3, 3)
        hx, hy, _ = sim.model.geom_size[g]
        for a in (-1, 1):
            for b in (-1, 1):
                pts.append((c + R @ np.array([a * hx, b * hy, 0]))[:2] / MM)
    return np.array(pts)


def block_half(close_deg, gap_mm=0.0):
    """Half extents (X, Y) in mm of the closed sleeves' footprint for a closing line."""
    c = math.radians(close_deg)
    along, across = gap_mm / 2 + SLEEVE_T, SLEEVE_W / 2
    return (abs(along * math.cos(c)) + abs(across * math.sin(c)),
            abs(along * math.sin(c)) + abs(across * math.cos(c)))


def push_steps(sim, clip, close_deg, X_min, y_min=-1e9, y_max=1e9, step_mm=15.0, low_mm=2.0,
               max_steps=20, speed=10.0, back_mm=6.0):
    """Pushing by eye: look where the clip is, put the closed sleeves' face 3 mm from the
    middle of its +X side, push step_mm toward -X, back off, look again. Stops when the clip
    is off the plate or the tips would pass X_min. Returns one record per step."""
    hx, hy = block_half(close_deg)
    steps = []
    here = None
    for k in range(max_steps):
        pts = clip_outline(sim, clip)
        p, yaw, tilt = sim.clip_state(clip)
        if p[2] < -15:
            break
        x_side = pts[:, 0].max()
        near = pts[pts[:, 0] > x_side - 6.0]
        aim_y = float(np.clip(np.mean(near[:, 1]) * 0.5 + p[1] * 0.5, y_min, y_max))
        x0 = x_side + hx + 3.0
        x1 = max(x0 - 3.0 - step_mm, X_min)
        if x1 >= x0 - 3.0:
            break
        z0 = low_mm - lowest_corner_offset(x0, aim_y, close_deg)
        z1 = low_mm - lowest_corner_offset(x1, aim_y, close_deg)
        if here is None:
            sim.caption = f"{clip}: down beside its +X side"
            sim.move(x0, x0, aim_y, aim_y, z0 + 25, z0, close_deg, 15.0)
        else:
            # back off, then across to the new line, at push height (the face stays clear)
            bx, by, bz = here
            sim.caption = f"{clip}: back off and re-aim"
            sim.move(bx, bx + back_mm, by, by, bz, bz, close_deg, 10.0)
            xa = max(bx + back_mm, x0)
            za = low_mm - lowest_corner_offset(xa, aim_y, close_deg)
            sim.move(bx + back_mm, xa, by, aim_y, bz, za, close_deg, 10.0)
            sim.move(xa, x0, aim_y, aim_y, za, z0, close_deg, 10.0)
        n0 = len(sim.log)
        sim.caption = f"{clip}: push {x0 - x1:.0f} mm toward -X (step {k + 1})"
        sim.move(x0, x1, aim_y, aim_y, z0, z1, close_deg, speed, watch=[clip])
        here = (x1, aim_y, z1)
        recs = [r for r in sim.log[n0:] if clip in r]
        peak = max((math.hypot(*r[clip]["push_N"][:2]) for r in recs), default=0.0)
        down = min((r[clip]["push_N"][2] for r in recs), default=0.0)
        p2, yaw2, tilt2 = sim.clip_state(clip)
        steps.append({"step": k + 1, "tips_from_mm": [round(x0, 1), round(aim_y, 1), round(z0, 1)],
                      "tips_to_X_mm": round(x1, 1), "lean_deg": round(recs[-1]["lean_deg"], 1) if recs else None,
                      "peak_push_N": round(peak, 2), "peak_down_N": round(-down, 2),
                      "clip_after_mm": p2.round(1).tolist(), "clip_yaw_deg": round(yaw2, 1),
                      "clip_tilt_max_deg": round(max((r[clip]["tilt_deg"] for r in recs), default=0), 1),
                      "stuck": (not sim.sticks[clip].broken) if clip in sim.sticks else False})
    if here is not None:
        bx, by, bz = here
        sim.caption = f"{clip}: up"
        sim.move(bx, bx, by, by, bz, bz + 30, close_deg, 20.0)
    sim.hold(1.0)
    p, yaw, tilt = sim.clip_state(clip)
    return steps, {"off_plate": bool(p[2] < -15), "final_mm": p.round(1).tolist(),
                   "final_tilt_deg": round(tilt, 1)}


def push_line(sim, clip, close_deg, direction, dist_mm, along, low_mm=1.5, speed=10.0, gap_mm=0.0):
    """Closed sleeves down 3 mm off one side of the clip, then a straight push of dist_mm.
    direction: '+X' (toward the arm), '-X' or '-Y' (toward the printer's front). along: the
    plate Y (for X pushes) or X (for -Y pushes) of the tips' centre. Returns a summary."""
    hx, hy = block_half(close_deg, gap_mm)
    pts = clip_outline(sim, clip)
    if direction == "+X":
        x0, y0 = pts[:, 0].min() - hx - 3.0, along
        x1, y1 = x0 + 3.0 + dist_mm, along
    elif direction == "-X":
        x0, y0 = pts[:, 0].max() + hx + 3.0, along
        x1, y1 = x0 - 3.0 - dist_mm, along
    else:
        x0, y0 = along, pts[:, 1].max() + hy + 3.0
        x1, y1 = along, y0 - 3.0 - dist_mm
    z0 = low_mm - lowest_corner_offset(x0, y0, close_deg)
    z1 = low_mm - lowest_corner_offset(x1, y1, close_deg)
    sim.set_gap(gap_mm)
    sim.caption = f"{clip}: closed, down beside it"
    sim.move(x0, x0, y0, y0, z0 + 30, z0, close_deg, 20.0)
    n0 = len(sim.log)
    sim.caption = f"{clip}: push {dist_mm:.0f} mm toward plate {direction}"
    sim.move(x0, x1, y0, y1, z0, z1, close_deg, speed, watch=[clip])
    recs = [r for r in sim.log[n0:] if clip in r]
    sim.caption = f"{clip}: up"
    sim.move(x1, x1, y1, y1, z1, z1 + 30, close_deg, 20.0)
    p, yaw, tilt = sim.clip_state(clip)
    st = sim.sticks.get(clip)
    return {"direction": direction, "close_deg": close_deg,
            "tips_start_mm": [round(x0, 1), round(y0, 1), round(z0, 1)],
            "tips_end_mm": [round(x1, 1), round(y1, 1), round(z1, 1)],
            "lean_deg": [recs[0]["lean_deg"], recs[-1]["lean_deg"]] if recs else None,
            "j6_deg": [recs[0]["q"][5], recs[-1]["q"][5]] if recs else None,
            "peak_push_N": round(max((math.hypot(*r[clip]["push_N"][:2]) for r in recs), default=0), 2),
            "peak_tilt_deg": round(max((r[clip]["tilt_deg"] for r in recs), default=0), 1),
            "stick_broke_N": None if st is None or st.break_t is None else round(st.peak_load[0], 2),
            "clip_end_mm": p.round(1).tolist(), "clip_yaw_deg": round(yaw, 1), "tilt_deg": round(tilt, 1)}


def grip_and_carry(sim, clip, close_deg, open_mm=56.0, low_mm=1.5, lift_mm=20.0,
                   table_XY=(150.0, -70.0)):
    """Open to open_mm over the clip's middle, down to low_mm (lowest corner), close at
    SQUEEZE_N, lift lift_mm, then carry it off the plate and set it on the table."""
    p, _, _ = sim.clip_state(clip)
    Xc, Yc = float(p[0]), float(p[1])
    sim.set_gap(open_mm)
    q, pos, quat, _, _ = tool_pose(Xc, Yc, 10.0, close_deg)
    R = np.zeros(9)
    mujoco.mju_quat2Mat(R, quat)
    R = R.reshape(3, 3)
    lows = [10.0 + (R @ np.array([a * (open_mm / 2 + SLEEVE_T), b * SLEEVE_W / 2, 0]))[2]
            for a in (-1, 1) for b in (-1, 1)]
    z = low_mm - (min(lows) - 10.0)
    sim.q = None
    sim.caption = f"{clip}: open {open_mm:g} mm, down over it"
    sim.move(Xc, Xc, Yc, Yc, z + 30, z, close_deg, 15.0)
    sim.caption = f"{clip}: close at {SQUEEZE_N:g} N"
    sim.set_gap(-0.1)
    sim.hold(1.5)
    jp, jn = (sim.model.jnt_qposadr[sim.model.joint(j).id] for j in ("fp", "fn"))
    gap = (sim.data.qpos[jp] + sim.data.qpos[jn]) / MM
    p0, _, _ = sim.clip_state(clip)
    sim.caption = f"{clip}: lift {lift_mm:g} mm"
    sim.move(Xc, Xc, Yc, Yc, z, z + lift_mm, close_deg, 3.0, watch=[clip])
    sim.hold(0.3)
    p1, yaw1, tilt1 = sim.clip_state(clip)
    held = (p1[2] - p0[2]) > 0.8 * lift_mm
    out = {"close_deg": close_deg, "open_mm": open_mm, "tips_mm": [round(Xc, 1), round(Yc, 1), round(z, 1)],
           "lean_deg": round(tool_pose(Xc, Yc, z, close_deg)[4], 1),
           "gap_on_clip_mm": round(gap, 1), "lifted_mm": round(p1[2] - p0[2], 1),
           "tilt_in_grip_deg": round(tilt1, 1), "held": bool(held)}
    if held:
        sim.caption = f"{clip}: carry to the table (slowly)"
        zc = z + lift_mm + 15
        sim.move(Xc, Xc, Yc, Yc, z + lift_mm, zc, close_deg, 5.0)
        sim.move(Xc, table_XY[0], Yc, table_XY[1], zc, zc, close_deg, 10.0)
        zt = -PLATE_TOP_Z + 14.0
        sim.move(table_XY[0], table_XY[0], table_XY[1], table_XY[1], zc, zt, close_deg, 10.0)
        sim.caption = f"{clip}: let go"
        sim.set_gap(open_mm)
        sim.hold(0.8)
        sim.move(table_XY[0], table_XY[0], table_XY[1], table_XY[1], zt, zt + 60, close_deg, 25.0)
        p2, _, _ = sim.clip_state(clip)
        out["on_table_at_mm"] = p2.round(1).tolist()
    else:
        sim.caption = f"{clip}: no hold, open and up"
        sim.set_gap(open_mm)
        sim.hold(0.5)
        sim.move(Xc, Xc, Yc, Yc, z + lift_mm, z + lift_mm + 30, close_deg, 20.0)
    return out


def recommended(kpa=0.0, record=False, cam=None):
    """The plan the simulation recommends, both clips in one scene (see README).
    Clip 1: push 30 mm toward the arm (closed sleeves, closing line 100 deg), grip it along its
    length where the tool leans only ~4.5 deg, lift, carry to the table in front of the printer.
    Clip 2: no grip holds where it can be pushed to (the tool leans 6.5-7.5 deg there), so it is
    slid off the plate's X = 0 edge (the printer's open left side) with the closed sleeves."""
    sim = Sim({"clip1": (0, 0, 0), "clip2": (0, 0, 0)}, {"clip1": kpa, "clip2": kpa}, 0.0,
              record=record, cam=cam)
    rep = {}
    sim.hold(0.5)
    rep["clip1 push +X"] = push_line(sim, "clip1", 100.0, "+X", 30.0, along=60.0)
    sim.q = None
    rep["clip1 grip"] = grip_and_carry(sim, "clip1", 100.0, table_XY=(150.0, -120.0))
    # clip 2: no grip holds where it is (the tool leans 6.5-9 deg there) and it can't be pushed
    # toward the front from behind it (the wrist would reach the gantry). So walk it: closed
    # sleeves at its -X side, closing line 150 deg, push +X; the sleeve's angled flat back
    # drives it +X and toward the front. Twice. Then toward the front (-Y) off the edge.
    walk = []
    for _ in range(2):
        p, _, _ = sim.clip_state("clip2")
        sim.q = None
        walk.append(push_line(sim, "clip2", 150.0, "+X", 40.0, along=float(p[1]) + 4.0))
    rep["clip2 walk"] = walk
    p, _, _ = sim.clip_state("clip2")
    pts = clip_outline(sim, "clip2")
    sim.q = None
    rep["clip2 push -Y off the front edge"] = push_line(sim, "clip2", 90.0, "-Y",
                                                       float(pts[:, 1].max()) + 12.0, along=float(p[0]) - 6.0)
    sim.hold(1.0)
    p, _, _ = sim.clip_state("clip2")
    rep["clip2 result"] = {"off_plate": bool(p[2] < -15), "final_mm": p.round(1).tolist()}
    rep["arm checks"] = {"closest_mm": {k: v for k, v in sim.closest.items() if v[0] < 40},
                         "warnings": list(sim.problems.values())}
    return sim, rep


def fallback_front_edge(clip="clip1", kpa=0.0, record=False, cam=None):
    """If a grip fails: slide it off the plate's front edge (Y = 0) with the closed sleeves."""
    sim = Sim({clip: (0, 0, 0)}, {clip: kpa}, 0.0, record=record, cam=cam)
    sim.hold(0.5)
    p, _, _ = sim.clip_state(clip)
    pts = clip_outline(sim, clip)
    dist = pts[:, 1].max() + 12.0      # until its far end is past the edge
    rep = push_line(sim, clip, 90.0, "-Y", dist, along=float(p[0]))
    sim.hold(1.0)
    p, _, tilt = sim.clip_state(clip)
    rep["on_table"] = bool(p[2] < -PLATE_TOP_Z + 20)
    rep["landed_mm"] = p.round(1).tolist()
    return sim, rep


def render_gif(frames, path, fps=10):
    from PIL import Image, ImageDraw
    imgs = []
    for t, img, cap in frames:
        im = Image.fromarray(img)
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, im.width, 22], fill=(255, 255, 255))
        d.text((6, 5), f"t {t:5.1f} s   {cap}", fill=(0, 0, 0))
        imgs.append(im.convert("P", palette=Image.ADAPTIVE, colors=128))
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=int(1000 / fps), loop=0,
                 optimize=True)


def _grip_case(args):
    clip, close_deg, open_mm, dX, dY, z_tips = args
    c = CLIP_CENTRE[clip]
    Yc = {"clip1": 57.98, "clip2": 113.98}[clip]
    try:
        _, out = grip(clip, 0.0, close_deg, 122.88 + dX, Yc + dY, open_mm=open_mm, dXY=(dX, dY, 0),
                      z_tips=z_tips)
    except K.IKError as e:
        out = {"error": str(e)}
    return f"{clip} moved ({dX:+g}, {dY:+g}) mm, closing {close_deg:g}, open {open_mm:g}" + (
        f", tips {z_tips:g} mm up" if z_tips is not None else ""), out


def _rec(kpa):
    try:
        return f"{kpa:g} kPa", recommended(kpa)[1]
    except K.IKError as e:      # a clip ended up somewhere the next step can't reach
        return f"{kpa:g} kPa", {"error": f"IK: {e}"}


def _front(args):
    clip, kpa = args
    return f"{clip} {kpa:g} kPa", fallback_front_edge(clip, kpa)[1]


def main():
    from concurrent.futures import ProcessPoolExecutor
    ap = argparse.ArgumentParser()
    ap.add_argument("--gif", action="store_true", help="also render docs/clips_plan.gif")
    args = ap.parse_args()
    report = {"note": "plate frame, mm; see README.md", "recommended": {}, "front_edge": {}, "grips": {}}
    grips = [("clip1", 100.0, 54.0, 0, 0, None), ("clip1", 150.0, 50.0, 0, 0, None),
             ("clip1", 100.0, 56.0, 30, 0, None), ("clip1", 105.0, 56.0, 30, 0, None),
             ("clip1", 90.0, 56.0, 0, -35, None), ("clip1", 90.0, 56.0, 0, -45, 3.0),
             ("clip1", 90.0, 56.0, 0, -45, 4.5), ("clip1", 100.0, 56.0, 0, -45, 4.5),
             ("clip2", 90.0, 54.0, 0, 0, None), ("clip2", 150.0, 50.0, 0, 0, None),
             ("clip2", 100.0, 56.0, 35, 0, None), ("clip2", 100.0, 56.0, 48, 0, None),
             ("clip2", 100.0, 56.0, 0, -50, None), ("clip2", 100.0, 56.0, 30, -50, None)]
    with ProcessPoolExecutor(4) as ex:
        for k, r in ex.map(_rec, (0.0, 5.0, 10.0)):
            report["recommended"][k] = r
            print("recommended", k, json.dumps(r, default=float)[:400], flush=True)
        for k, r in ex.map(_front, [(c, kpa) for c in CLIP_NAMES for kpa in (0.0, 10.0)]):
            report["front_edge"][k] = r
            print("front edge", k, json.dumps(r, default=float)[:300], flush=True)
        for k, r in ex.map(_grip_case, grips):
            report["grips"][k] = r
            print("grip", k, json.dumps(r, default=float)[:300], flush=True)
    os.makedirs(os.path.join(HERE, "docs"), exist_ok=True)
    json.dump(report, open(os.path.join(HERE, "docs", "clip_report.json"), "w"), indent=1, default=float)
    if args.gif:
        sim, _ = recommended(0.0, record=True)
        render_gif(sim.frames[::2], os.path.join(HERE, "docs", "clips_plan.gif"), fps=12)


if __name__ == "__main__":
    main()
