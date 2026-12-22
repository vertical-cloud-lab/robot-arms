"""The real cell for Monday's first try (#94): the arm as the lab has it, and several deck layouts, run in MuJoCo.

animate_station.py's --real-cell put the fixtures inside PR #83's J1 and J6 windows, but kept MuJoCo Menagerie's
own fingers, which end 135 mm from the flange. The lab's printed sleeves end 162 mm from it (PR #83's
FINGERTIP_MM), so every pose of the real arm has its wrist 27 mm higher for the same fingertip height, and J5
runs out sooner. This file runs the same build steps with:

- the sleeves: 28 mm wide, 8 mm thick, to 162 mm from the flange (or a shorter assembly sleeve, --sleeve-mm);
  the TCP 20 mm above their ends, as the model's own TCP is above its fingertips, so every grasp offset in
  animate_station.py still means the same fingertip position;
- J5 at most 69 deg (PR #114's clip step; the joint stops at 70), J1 -20..+70, J4 held at 0, J6 -52..+38 (PR #83);
- PR #10's camera mount turned about the gripper's axis to each of the three ways the evidence allows
  (--camera; see CAMERA below);
- each layout's fixtures at (distance, J1 angle), turned so every grasp lands as far inside the J6 window as it
  can (animate_station.use_real_cell).

    python monday/cell.py                    # every layout, every camera; writes monday/layout/results.json
    python monday/cell.py --layout L1 --gif  # one layout, with a GIF
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import re
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import animate_station as st  # noqa: E402
import mujoco  # noqa: E402

# The clip's grip tab. As drawn (doser_dfa.py) it is 8 mm along the wall and 6 mm across it, and the fingers close
# across the wall; the motor is gripped across its sides, along the wall: 90 deg apart, which is the whole of J6's
# window. "turned": a fin 6 mm thick along the wall, over the cap and the tongue (16 mm), so the fingers close
# along the wall as they do on the motor. Their ends then sit over the cap, near the legs, and press it straight
# on while still gripping it; the rack's pitch grows to 28 mm so the 28 mm wide sleeves clear the next clip.
_CLIP0 = dict(parts=dict(st.CLIP_PARTS), boxes=dict(st.CLIP_BOXES), pitch=st.CLIP_PITCH,
              slots=[s.copy() for s in st.CLIP_SLOTS], rack=list(st.CLIP_RACK_BOXES))
CLIP_A = math.pi / 2          # the fingers' closing line, from the clip's x (along the wall)

# Monday's motor holder: one motor, lying on its side as in the plate, in a cradle that holds its ends and leaves
# its sides free for the sleeves (monday/fixtures.py). animate_station's bin is a 90 x 180 mm pad for three.
HOLDER_HALF = (0.045, 0.020)          # m: along the motor's axis (the holder's x), across it
HOLDER_PICK = np.array([0.010, 0.0])  # the motor's middle, in the holder's frame: its shaft and pinion point to -x

# PR #83's auger holder, the test clamp on its wood blocks with the auger in it, and tag 12 beyond it: settings.py's
# HOLDER_EXPECTED (304.2, 233.4, -92.5) is the auger's middle, the auger is 250 mm long and 46 mm across its gear,
# its clips reach 69 mm up, and tag 12 (50 mm) is at about (378, 187). Moving any of it means measuring it again
# (find_auger.py), so Monday's fixtures stay clear of it. The block's size is a guess: MEASURE.
st.REAL_KEEP_OUT["auger holder"] = (0.255, 0.080, -0.010, 0.410, 0.390, 0.080)


def set_tab(kind: str = "as drawn") -> None:
    global CLIP_A
    st.CLIP_PARTS.clear()
    st.CLIP_PARTS.update(_CLIP0["parts"])
    st.CLIP_BOXES.clear()
    st.CLIP_BOXES.update(_CLIP0["boxes"])
    st.CLIP_PITCH, st.CLIP_SLOTS, st.CLIP_RACK_BOXES = _CLIP0["pitch"], list(_CLIP0["slots"]), list(_CLIP0["rack"])
    CLIP_A = math.pi / 2
    if kind == "as drawn":
        return
    assert kind == "turned", kind
    w, o = st.WALL, st.CLIP_ORIGIN
    cap_top = w["z1"] + st.CLIP_BAR
    b = (st.BORE[0] - 0.003, st.BORE[0] + 0.003, w["y0"], w["y1"] + 0.010, cap_top, cap_top + st.TAB_H)
    st.CLIP_PARTS["tab"] = b
    st.CLIP_BOXES["tab"] = (b[0] - o[0], b[1] - o[0], b[2] - o[1], b[3] - o[1], b[4] - o[2], b[5] - o[2])
    st.CLIP_PITCH = 0.028
    st.CLIP_SLOTS = [np.array([0.0, 0.024 - st.CLIP_PITCH * k, st.CLIP_RACK_H]) for k in range(4)]
    rib, jig, h = 0.0156, st.JIG_H, st.CLIP_RACK_H          # animate_station's rack, at the new pitch
    st.CLIP_RACK_BOXES = [(-0.024, 0.024, 0.024 - 3 * st.CLIP_PITCH - 0.006, 0.040, 0.0, jig)] + [
        b for c in st.CLIP_SLOTS for b in (
            (-rib, rib, c[1] - 0.003, c[1] + 0.003, jig, h - 0.0043),
            (-rib, -0.0133, c[1] - 0.003, c[1] + 0.0025, h - 0.0043, h),
            (0.0133, rib, c[1] - 0.003, c[1] + 0.0025, h - 0.0043, h),
            (-rib, rib, c[1] + 0.003, c[1] + 0.012, jig, h - 0.0039))]
    CLIP_A = 0.0

OUT = HERE / "layout"
SLEEVE_MM = 162.0
MODEL_TIP_MM = 135.0            # Menagerie's fingertips, from the flange (link6's origin)
J5_MAX_DEG = 69.0
# Where PR #10's camera pod points, turned about the gripper's axis from where animate_station.py puts it
# (deg, about link6's z). Three readings of the evidence:
#   "as modelled": PR #10's assembly.step on Menagerie's link6, the pod square to the fingers' closing line;
#   "PR #83's notes": Up_and_Down.py says the camera is on top at J6 = 0 with the gripper level, so pointing down
#       it faces outward at J6 = 0 and 25.7 deg off the closing line;
#   "mpzy's photo": session-20261204/practice3's grasp still (J6 about +14) shows the pod's shelf pointing back
#       toward the arm's base, about half a turn from the notes.
CAMERA = {"as modelled": 0.0, "PR #83's notes": -64.3, "mpzy's photo": 115.7}

# Layouts: each fixture's centre as (distance from the arm's axis in m, J1 angle in deg), the nest's height, the
# steps the arm does, and the TCP height for moves (m). L0 is animate_station.py's --real-cell (2026-12-18).
LAYOUTS = {
    "L0": dict(name="2026-12-18's real-cell layout, all four steps",
               spots={"nest": (0.215, 30.0), "tray": (0.300, 2.0), "motor bin": (0.330, 60.0),
                      "clip rack": (0.215, 64.0), "outbox": (0.355, 32.0)},
               steps=(1, 2, 3, 4), z_safe=0.098),
    "L1": dict(name="Monday: a person puts the plate in the nest; the arm brings the motor and the clip",
               spots={"nest": (0.245, 28.0), "tray": (0.300, 2.0), "motor bin": (0.300, 62.0),
                      "clip rack": (0.215, -5.0), "outbox": (0.355, 32.0)},
               steps=(2, 3), z_safe=0.102),
    "L2": dict(name="The whole sub-assembly, plate tray to outbox, inside the ring the sleeves can reach",
               spots={"nest": (0.245, 30.0), "tray": (0.230, -8.0), "motor bin": (0.300, 64.0),
                      "clip rack": (0.200, 52.0), "outbox": (0.330, 4.0)},
               steps=(1, 2, 3, 4), z_safe=0.098),
}


# ---- an exact solver for poses pointing straight down. animate_station.Arm.ik is damped least squares, clipped
# at the joint limits, and near J5's 69 deg it stops short of poses that exist; the plan then fails for want of a
# solver, not of a pose. Pointing down with J4 = 0, J2, J3 and J5 turn about parallel axes and J5 = C - J2 - J3,
# so J1 and a 2-D Newton step on (J2, J3) find the position, and J6 the fingers' direction.
_DOWN_C = math.radians(95.0)          # J5 + J2 + J3 that points the tool straight down (the model and the DH agree)
_orig_ik = st.Arm.ik


def _ik(self, p, R, q0, iters=400):
    if R[2, 2] > -0.999:                                        # more than 2.6 deg off straight down: the general
        return _orig_ik(self, p, R, q0, iters)                  # solver
    # line() keeps the hand's current orientation, which drifts a hair off straight down: square it up, keeping
    # the fingers' heading, so the exact solver takes it
    x = np.array([R[0, 0], R[1, 0], 0.0])
    x /= np.linalg.norm(x)
    z = np.array([0.0, 0.0, -1.0])
    R = np.column_stack([x, np.cross(z, x), z])
    q = np.array(q0, float)
    for _ in range(3):                                          # J1: the arm's plane through p (its TCP is 1.4 mm
        self.d.qpos[self.qadr] = q                              # off that plane), refined by FK
        mujoco.mj_kinematics(self.m, self.d)
        pc = self.d.site_xpos[self.site]
        q[0] += math.atan2(p[1], p[0]) - math.atan2(pc[1], pc[0])
        q[3] = 0.0
        for _ in range(30):
            q[4] = _DOWN_C - q[1] - q[2]
            self.d.qpos[self.qadr] = q
            mujoco.mj_kinematics(self.m, self.d)
            pc = self.d.site_xpos[self.site].copy()
            e = np.array([math.hypot(p[0], p[1]) - math.hypot(pc[0], pc[1]), p[2] - pc[2]])
            if np.linalg.norm(e) < 1e-6:
                break
            J = np.zeros((2, 2))
            for k, j in enumerate((1, 2)):
                qq = q.copy()
                qq[j] += 1e-5
                qq[4] = _DOWN_C - qq[1] - qq[2]
                self.d.qpos[self.qadr] = qq
                mujoco.mj_kinematics(self.m, self.d)
                pk = self.d.site_xpos[self.site]
                J[:, k] = (np.array([math.hypot(pk[0], pk[1]), pk[2]]) - np.array([math.hypot(pc[0], pc[1]), pc[2]])) / 1e-5
            dq = np.linalg.lstsq(J, e, rcond=None)[0]
            q[1] += np.clip(dq[0], -0.2, 0.2)
            q[2] += np.clip(dq[1], -0.2, 0.2)
    # J6: turn the fingers to R's x axis. Which way J6 turns them, seen from above, comes from a small step (a trace
    # test can't tell for turns under a degree or so, and those are most of a line's)
    def heading(qq):
        self.d.qpos[self.qadr] = qq
        mujoco.mj_kinematics(self.m, self.d)
        Rc = self.d.site_xmat[self.site].reshape(3, 3)
        return math.atan2(Rc[1, 0], Rc[0, 0])
    want = math.atan2(R[1, 0], R[0, 0])
    for _ in range(3):
        h = heading(q)
        dh = math.atan2(math.sin(want - h), math.cos(want - h))
        if abs(dh) < 1e-10:
            break
        qq = q.copy()
        qq[5] += 1e-4
        h2 = heading(qq)
        q[5] += dh * (1.0 if math.atan2(math.sin(h2 - h), math.cos(h2 - h)) > 0 else -1.0)
    # the window: J6 may need a whole turn either way
    for k in (-1, 1):
        if not (self.lo[5] - 1e-9 <= q[5] <= self.hi[5] + 1e-9) and self.lo[5] <= q[5] + k * 2 * math.pi <= self.hi[5]:
            q[5] += k * 2 * math.pi
    inside = bool(np.all(q >= self.lo - 1e-9) and np.all(q <= self.hi + 1e-9))
    self.d.qpos[self.qadr] = q
    mujoco.mj_kinematics(self.m, self.d)
    pc = self.d.site_xpos[self.site]
    Rc = self.d.site_xmat[self.site].reshape(3, 3)
    ang = math.acos(min(1.0, max(-1.0, (float(np.trace(Rc.T @ R)) - 1) / 2)))
    err = float(np.linalg.norm(p - pc) + 0.1 * ang)
    return q, (err if inside else 1e9)


st.Arm.ik = _ik


def nest_grasps(steps) -> list:
    """The grasps the arm makes at the nest, in the plate's frame: (point, the fingers' yaw from the plate's x)."""
    used = [(np.r_[st.WALL_GRASP_DFA[:2]], math.pi / 2)] if 1 in steps else []
    return used + [(st.MOTOR_IN_PLATE[:2], 0.0), (st.CLIP_ORIGIN[:2], CLIP_A)]


def best_nest_yaw(nest: np.ndarray, steps, yaw_deg: float | None = None) -> tuple[float, float, dict]:
    """The plate's yaw in the nest that leaves the most room in J6's window for every grasp there (or the yaw
    given, deg), that room (deg), and which way round the fingers then hold the motor and the clip."""
    used = nest_grasps(steps)

    def margin(yaw):
        R = st.rotz(yaw)[:2, :2]
        return min(st.finger_margin(nest + R @ q, yaw + a) for q, a in used)
    if yaw_deg is None:
        yaws = np.radians(np.arange(-180.0, 180.0, 0.25))
        yaw = float(yaws[int(np.argmax([margin(y) for y in yaws]))])
    else:
        yaw = math.radians(yaw_deg)
    Rn = st.rotz(yaw)[:2, :2]
    way = {name: max((1, -1), key=lambda F, gp=nest + Rn @ q, a=a: st.window_margin(st.j6_real(gp, yaw + a, F)))
           for name, (q, a) in zip(("motor", "clip"), used[-2:])}
    return yaw, margin(yaw), way


def centred_yaw(c: np.ndarray, offset: np.ndarray, a0: float, F: int, turn: float = 0.0) -> float:
    """A fixture's yaw that puts the J6 of the grasp it holds (offset from its centre c in its own frame, turned
    by `turn`, the fingers at a0 from its x) in the middle of the window."""
    mid = sum(st.REAL_J6) / 2
    yaw = 0.0
    for _ in range(6):
        gp = c + st.rotz(yaw + turn)[:2, :2] @ offset
        yaw += math.radians(st.j6_real(gp, yaw + a0, F) - mid)
    return math.atan2(math.sin(yaw), math.cos(yaw))


def rack_yaw(cr: np.ndarray, way_clip: int) -> float:
    return centred_yaw(cr, st.CLIP_SLOTS[0][:2], CLIP_A, way_clip)


def bin_yaw(mb: np.ndarray, way_motor: int) -> float:
    """The motor's yaw in the holder (the holder's own frame is turned 90 deg more: the motor's x is its -y)."""
    return centred_yaw(mb, HOLDER_PICK, 0.0, way_motor, turn=math.pi / 2)


def configure(layout: dict) -> None:
    """Set animate_station's globals for this layout (as use_real_cell does, with this layout's spots)."""
    set_tab(layout.get("tab", "as drawn"))
    st.REAL_SPOTS = dict(layout["spots"])
    # fixtures this layout doesn't use go off the table, behind the arm, where they can't touch anything
    if 1 not in layout["steps"]:
        st.REAL_SPOTS["tray"] = (0.80, 160.0)
    if 4 not in layout["steps"]:
        st.REAL_SPOTS["outbox"] = (0.80, -160.0)
    st.REAL_J6 = tuple(layout.get("j6", (-52.0, 38.0)))
    st.use_real_cell()
    if 1 not in layout["steps"]:
        # use_real_cell turns the plate for the plate's grasp too, and the clip rack and the motor holder for the
        # way round the fingers then hold each part at the nest: redo both for the grasps this layout makes
        st.NEST_YAW, st.NEST_MARGIN, st.WAY = best_nest_yaw(st.NEST, layout["steps"], layout.get("nest_yaw"))
        st.CLIP_RACK_YAW = rack_yaw(st.CLIP_RACK, st.WAY["clip"])
        st.BIN_YAW = bin_yaw(st.MOTOR_BIN, st.WAY["motor"])
        st.BIN_FRAME_YAW = st.BIN_YAW + math.pi / 2
    # the motor holder: the arm takes the middle motor (animate_station's bin starts at its far end, which can put
    # the first pick past J1's +70)
    Rb = st.rotz(st.BIN_FRAME_YAW)
    st.BIN_SLOTS = [np.r_[st.MOTOR_BIN, 0.0] + Rb @ np.r_[HOLDER_PICK, 0.0]
                    + np.array([0, 0, st.BIN_H + st.MOTOR_W / 2 + 0.0002])]
    # animate_station.Arm keeps 0.03 rad inside J6's model range: widen it by that, so the arm's own window
    # is exactly PR #83's
    st.J6_RANGE = (st.J6_RANGE[0] - 0.03, st.J6_RANGE[1] + 0.03)
    st.Z_SAFE = layout["z_safe"]
    st.Z_LOW = layout["z_safe"] - 0.02
    # each step's TCP height for its moves (the TCP is 20 mm above the fingertips): high enough that what it
    # carries clears the plate's wall (57.35 mm on the nest) by about 6 mm, and no higher, because pointing
    # straight down the sleeves' ends can't go above about 80-86 mm (reach.py)
    st.Z_STEP = {"plate": 0.090, "motor": 0.0925, "clip": 0.1015, "out": 0.0925}
    st.J5_RANGE = math.radians(J5_MAX_DEG)


def patch(xml: str, sleeve_mm: float, camera_deg: float) -> str:
    """The lab's sleeves on Menagerie's fingers, the TCP 20 mm above their ends, J5's limit, the mount turned."""
    ext = (sleeve_mm - MODEL_TIP_MM) / 1000.0
    L = 0.062 + ext                                     # from 73 mm out from the flange to the sleeve's end
    for body, sgn in (("link7", -1), ("link8", 1)):
        # in each finger's frame its end is at y = 0 and it runs back toward the flange along -y (link7) or +y
        # (link8): the sleeve spans y = -0.062..+ext (link7), -ext..+0.062 (link8)
        cy = sgn * (0.062 - ext) / 2
        geom = (f'<geom name="sleeve_{body}" type="box" size="0.014 {L / 2:.4f} 0.004" pos="0 {cy:.4f} -0.004" '
                f'rgba="0.15 0.35 0.85 0.9" class="collision" contype="2" conaffinity="1" '
                f'friction="1.2 0.005 0.0001"/>')
        xml = re.sub(rf'(<body name="{body}"[^>]*>)', rf'\1\n{geom}', xml, count=1)
    tcp = 0.115 + ext
    xml = xml.replace('<site name="tcp" pos="0 0 0.115"', f'<site name="tcp" pos="0 0 {tcp:.4f}"')
    j5 = math.radians(J5_MAX_DEG)
    xml = xml.replace('<joint name="joint5" axis="0 0 1" range="-1.22 1.22"/>',
                      f'<joint name="joint5" axis="0 0 1" range="{-j5:.4f} {j5:.4f}"/>')
    if camera_deg:
        a = math.radians(camera_deg) / 2
        q = f'quat="{math.cos(a):.6f} 0 0 {math.sin(a):.6f}"'
        xml = re.sub(r'(<geom name="mount_[^"]+" type="mesh")', rf'\1 {q}', xml)
    return xml


def build(sleeve_mm: float, camera_deg: float) -> mujoco.MjModel:
    """animate_station.scene_xml writes the arm to piper_cell.xml and includes it: patch that file."""
    md = st.fetch_assets()
    mount = json.loads((md / "assets" / "mount_parts.json").read_text())
    xml = st.scene_xml(md, mount, "dfa")
    pad = 'size="0.04500 0.09000 0.00600"'                 # animate_station's motor bin -> Monday's cradle
    assert xml.count(pad) == 1
    xml = xml.replace(pad, f'size="{HOLDER_HALF[0]:.5f} {HOLDER_HALF[1]:.5f} 0.00600"')
    pc = md / "piper_cell.xml"
    arm = patch(pc.read_text(), sleeve_mm, camera_deg)
    assert arm.count("sleeve_link") == 2 and "joint5" in arm
    pc.write_text(arm)
    path = md / "cell_monday.xml"
    path.write_text(xml)
    return mujoco.MjModel.from_xml_path(str(path))


def footprints() -> dict:
    """Each fixture's outline on the table (shapely polygons, m), as animate_station.scene_xml draws it."""
    from shapely import affinity
    from shapely.geometry import Polygon, box as sbox

    def rect(c, x0, x1, y0, y1, yaw):
        return affinity.translate(affinity.rotate(sbox(x0, y0, x1, y1), yaw, origin=(0, 0), use_radians=True),
                                  c[0], c[1])
    n = st.NEST_BOXES[0]
    r = st.CLIP_RACK_BOXES[0]
    fp = {"nest": rect(st.NEST, n[0], n[1], n[2], n[3], st.NEST_YAW),
          "motor holder": rect(st.MOTOR_BIN, -HOLDER_HALF[0], HOLDER_HALF[0], -HOLDER_HALF[1], HOLDER_HALF[1],
                               st.BIN_FRAME_YAW),
          "clip rack": rect(st.CLIP_RACK, r[0], r[1], r[2], r[3], st.CLIP_RACK_YAW),
          "tray": rect(st.TRAY, -0.085, 0.085, -0.065, 0.065, st.TRAY_FRAME_YAW),
          "outbox": rect(st.OUTBOX, -st.OUT_HALF[0], st.OUT_HALF[0], -st.OUT_HALF[1], st.OUT_HALF[1], st.OUT_A)}
    for k, (x0, y0, _, x1, y1, _) in st.KEEP_OUT.items():
        fp[f"keep-out: {k}"] = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    return fp


def overlaps(steps, gap: float = 0.008) -> list[str]:
    """Fixtures this layout uses that come within gap of each other or of a keep-out box."""
    fp = footprints()
    used = ["nest", "motor holder", "clip rack"] + (["tray"] if 1 in steps else []) + (["outbox"] if 4 in steps else [])
    names = used + [k for k in fp if k.startswith("keep-out")]
    bad = []
    for i, a in enumerate(used):
        for b in names[i + 1:]:
            d = fp[a].distance(fp[b])
            if d < gap:
                bad.append(f"{a} / {b}: {d * 1000:.0f} mm apart")
    return bad


def plan(sim: st.Sim, steps: tuple[int, ...]) -> st.Sim:
    """animate_station.plan_dfa's build, step by step, with each approach height passed explicitly (its
    choose_grasp's default height is fixed when animate_station is imported). Steps: 1 plate tray -> nest,
    2 motor -> cradle, 3 clip -> wall, 4 sub-assembly -> outbox. Without step 1 the plate starts in the nest."""
    ZS = st.__dict__.get("Z_STEP", {})
    at = st.at
    Rn = st.rotz(st.NEST_YAW)
    sim.hold(0.4)
    if 1 not in steps:
        # a person put the plate in the nest: move it there before anything happens
        b = sim.m.body("plate").id
        jnt = sim.m.body_jntadr[b]
        adr = sim.m.jnt_qposadr[jnt]
        seat = st.plate_world(np.zeros(3)) + np.array([0, 0, 0.0005])
        sim.d.qpos[adr:adr + 3] = seat
        sim.d.qpos[adr + 3:adr + 7] = st.mat2quat(Rn)
        sim.d.qvel[sim.m.jnt_dofadr[jnt]:sim.m.jnt_dofadr[jnt] + 6] = 0
        mujoco.mj_forward(sim.m, sim.d)
        sim.settle(0.3)
    if 1 in steps:
        sim.ui["step"] = "1"
        Z = ZS.get("plate", st.Z_SAFE)
        p, R = sim.body_pose("plate")
        g = p + R @ st.WALL_GRASP_DFA
        yaw = math.atan2(R[1, 1], R[0, 1])
        seat = st.plate_world(np.zeros(3)) + np.array([0, 0, 0.0015])
        Rg = sim.choose_grasp("plate", g, st.topdown(yaw), [(seat, Rn)], z_app=Z)
        sim.grip(0.03, 0.3)
        sim.go(at(g, Z), Rg, 1.8, flip=False)
        sim.line(g, None, 0.6)
        sim.grasp("plate", 0.006)
        sim.line(at(g, Z), None, 0.6)
        g2, R2 = sim.tcp_for("plate", seat, Rn)
        sim.go(at(g2, Z), R2, 1.8, flip=False)
        sim.line(g2, None, 0.6)
        sim.release(0.03, 0.35)
        sim.line(at(g2, Z), None, 0.5)
    if 2 in steps:
        sim.ui["step"] = "2"
        Z = ZS.get("motor", st.Z_SAFE)
        p, R = sim.body_pose("motor")
        mg = p + np.array([0, 0, st.MG_DFA])
        pp, _ = sim.body_pose("plate")
        seat_m = pp + Rn @ st.MOTOR_IN_PLATE + np.array([0, 0, 0.0003])
        Rg = sim.choose_grasp("motor", mg, st.topdown(math.atan2(R[1, 0], R[0, 0])), [(seat_m, Rn)], z_app=Z)
        sim.grip(0.040, 0.2)
        sim.go(at(mg, Z), Rg, 1.8, flip=False)
        sim.line(mg, None, 0.6)
        sim.grasp("motor", st.MOTOR_W)
        sim.line(at(mg, Z), None, 0.5)
        m_fix, Rm = sim.tcp_for("motor", seat_m, Rn)
        sim.go(at(m_fix, Z), Rm, 1.6, flip=False)
        sim.line(m_fix + np.array([0, 0, 0.026]), None, 0.5)
        sim.line(m_fix, None, 0.9)
        sim.release(0.040, 0.3)
        sim.line(at(m_fix, Z), None, 0.5)
        sim.hold(0.3)
    if 3 in steps:
        sim.ui["step"] = "3"
        Z = ZS.get("clip", st.Z_SAFE)
        p, R = sim.body_pose("clip")
        cg = p + np.array([0, 0, st.CLIP_TCP])
        pp, _ = sim.body_pose("plate")
        seat_c = pp + Rn @ st.CLIP_ORIGIN + np.array([0, 0, 0.0002])
        Rg = sim.choose_grasp("clip", cg, st.topdown(st.CLIP_RACK_YAW + CLIP_A), [(seat_c, Rn)], z_app=Z)
        sim.grip(0.010, 0.2)
        sim.go(at(cg, Z), Rg, 1.4, flip=False)
        sim.line(cg, None, 0.5)
        sim.grasp("clip", 0.006)
        sim.line(at(cg, Z), None, 0.5)
        c_fix, Rc = sim.tcp_for("clip", seat_c, Rn)
        up = lambda h: c_fix + np.array([0, 0, h])                   # noqa: E731
        sim.go(at(c_fix, Z), Rc, 1.4, flip=False)
        sim.line(up(st.LET_GO - 0.0002), None, 0.5)
        if CLIP_A == 0.0:
            # the turned tab: the fingers' ends are over the cap, so they press the clip straight on, gripping it
            sim.line(up(-0.0002), None, 1.1)
            sim._weld("snap", "plate", "clip", True)
            sim.release(0.010, 0.2)
            sim.hold(0.2)
            sim.line(at(c_fix, Z), None, 0.5)
    if 3 in steps and CLIP_A != 0.0:
        sim._weld("snap", "plate", "clip", True)
        sim.release(0.006 + 2 * st.EASE, 0.25)
        e = sim.m.equality("snap").id
        rel0 = sim.m.eq_data[e, 3:6].copy()
        Rp = sim.body_pose("plate")[1]
        for k in range(1, 4):
            sim.m.eq_data[e, 3:6] = rel0 - Rp.T @ np.array([0, 0, (st.LET_GO - st.CLIP_REST) * (k / 3) ** 2])
            sim.hold(1 / sim.fps)
        sim.hold(0.2)
        sim.line(up(st.CLIP_REST - 0.001), None, 0.3)
        sim._weld("snap", "plate", "clip", False)
        sim.push("clip")
        sim.line(up(-0.0008), None, 1.1)
        sim._weld("snap", "plate", "clip", True)
        sim.hold(0.4)
        sim.release(0.010, 0.1)
        sim.line(at(c_fix, Z), None, 0.5)
    if 4 in steps:
        sim.ui["step"] = "4"
        Z = ZS.get("out", st.Z_SAFE)
        p, R = sim.body_pose("motor")
        mg2 = p + np.array([0, 0, st.MG_DFA])
        slot = st.OUT_SLOTS[st.OUT_TARGET]
        out_m = np.array([slot[0], slot[1], st.OUT_H + 0.0015]) + st.rotz(st.OUT_YAW) @ st.MOTOR_IN_PLATE
        Rg = sim.choose_grasp("motor", mg2, st.topdown(math.atan2(R[1, 0], R[0, 0])),
                              [(out_m, st.rotz(st.OUT_YAW))], z_app=Z)
        sim.grip(0.040, 0.2)
        sim.go(at(mg2, Z), Rg, 1.6, flip=False)
        sim.line(mg2, None, 0.6)
        sim.grasp("motor", st.MOTOR_W)
        sim.line(at(mg2, Z), None, 0.7)
        m_out, Ro = sim.tcp_for("motor", out_m, st.rotz(st.OUT_YAW))
        sim.go(at(m_out, Z), Ro, 2.6, flip=False)
        sim.line(m_out, None, 0.6)
        sim.release(0.040, 0.3)
        sim.line(at(m_out, Z), None, 0.5)
    sim.ui["step"] = "end"
    sim.hold(0.3)
    return sim


def real_deg(sim: st.Sim) -> dict:
    """Each joint's range over the run, in the arm's own degrees (J6 shifted by PR #83's 64.3)."""
    Q = np.array([f["qpos"][sim.arm.qadr] for f in sim.frames])
    out = {}
    for i in range(6):
        a = np.degrees(Q[:, i]) + (math.degrees(st.J6_OFFSET) if i == 5 else 0.0)
        out[f"J{i + 1}"] = [round(float(a.min()), 1), round(float(a.max()), 1)]
    return out


def seated(sim: st.Sim, steps) -> dict:
    """Where the motor and the clip ended, against their seats in the plate (mm, deg)."""
    pp, Rp = sim.body_pose("plate")
    res = {}
    for name, ref in (("motor", st.MOTOR_IN_PLATE), ("clip", st.CLIP_ORIGIN)):
        if (name == "motor" and 2 not in steps) or (name == "clip" and 3 not in steps):
            continue
        if 4 in steps:
            continue                  # it has left the nest
        p, R = sim.body_pose(name)
        off = Rp.T @ (p - pp) - ref
        turn = math.degrees(math.acos(np.clip((np.trace(Rp.T @ R) - 1) / 2, -1, 1)))
        res[name] = {"off_mm": [round(float(v) * 1000, 2) for v in off], "turned_deg": round(turn, 2)}
    return res


def run(key: str, camera: str, sleeve_mm: float = SLEEVE_MM, fps: int = 25) -> tuple[dict, st.Sim | None]:
    lay = LAYOUTS[key]
    configure(lay)
    m = build(sleeve_mm, CAMERA[camera])
    t0 = time.time()
    res = {"layout": key, "camera": camera, "sleeve_mm": sleeve_mm, "steps": list(lay["steps"]),
           "nest_yaw_deg": round(math.degrees(st.NEST_YAW), 2), "nest_j6_margin_deg": round(st.NEST_MARGIN, 2)}
    sim = None
    res["overlaps"] = overlaps(lay["steps"])
    try:
        sim = plan(st.Sim(m, fps), lay["steps"])
        res["ok"] = True
    except RuntimeError as e:
        res["ok"] = False
        res["error"] = str(e)[:300]
    if sim is not None:
        n = sum(v for k, v in sim.step_frames.items() if k not in ("", "end"))
        res["arm_time_s"] = round(n * st.SPEED / fps, 1)
        res["joints_real_deg"] = real_deg(sim)
        res["contacts_mm"] = {k: round(v * 1000, 2) for k, v in sorted(sim.contacts.items())}
        res["seated"] = seated(sim, lay["steps"])
    res["wall_s"] = round(time.time() - t0, 1)
    return res, sim


def gif(sim: st.Sim, out: pathlib.Path, title: str, W: int = 640, H: int = 400, every: int = 2) -> None:
    """The run from animate_station's main camera, a caption on each frame (no labels: the fixtures moved)."""
    from PIL import Image, ImageDraw, ImageFont
    m = sim.m
    d = mujoco.MjData(m)
    r = mujoco.Renderer(m, H, W)
    font = ImageFont.truetype(st.FONT, 15)
    steps = {"2": "step 2: the motor, from its cradle into the plate", "3": "step 3: the clip, from its rack onto the wall",
             "": "a person has put the plate in the nest", "end": "done"}
    frames = []
    for fr in sim.frames[::every]:
        d.qpos[:] = fr["qpos"]
        d.mocap_pos[:] = fr["mpos"]
        d.mocap_quat[:] = fr["mquat"]
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera="main")
        img = Image.fromarray(r.render()).convert("RGB")
        dr = ImageDraw.Draw(img)
        txt = f"{title}\n{steps.get(fr['ui'].get('step', ''), '')}"
        bb = dr.multiline_textbbox((10, 8), txt, font=font, spacing=3)
        dr.rounded_rectangle((bb[0] - 5, bb[1] - 4, bb[2] + 5, bb[3] + 4), radius=4, fill=(255, 255, 255))
        dr.multiline_text((10, 8), txt, font=font, fill=(25, 28, 33), spacing=3)
        frames.append(img)
    st.save_gif(frames, str(out), max(1, round(sim.fps / every * st.SPEED)), 80)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--layout", nargs="*", default=list(LAYOUTS))
    ap.add_argument("--camera", nargs="*", default=list(CAMERA))
    ap.add_argument("--sleeve-mm", type=float, nargs="*", default=[SLEEVE_MM])
    ap.add_argument("--out", default=str(OUT / "results.json"))
    ap.add_argument("--search", default=None, help="run a layout_search result's chosen layout instead")
    ap.add_argument("--gif", default=None, help="write a GIF of the (first) run here")
    a = ap.parse_args()
    if a.search:
        import layout_search as ls
        _, lay = ls.chosen(a.search)
        LAYOUTS["search"] = dict(lay, name=f"the chosen layout of {a.search}")
        a.layout = ["search"]
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for key in a.layout:
        for cam in a.camera:
            for sl in a.sleeve_mm:
                r, sim = run(key, cam, sl)
                results.append(r)
                print(json.dumps(r), flush=True)
                if a.gif and sim is not None:
                    lay = LAYOUTS[key]
                    gif(sim, pathlib.Path(a.gif), f"#94 Monday, MuJoCo: clip tab {lay.get('tab', 'as drawn')}, J6 window "
                                                  f"{lay.get('j6', (-52, 38))[0]:+.0f}..{lay.get('j6', (-52, 38))[1]:+.0f} deg, "
                                                  f"{sl:.0f} mm sleeves")
                    a.gif = None
    pathlib.Path(a.out).write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
