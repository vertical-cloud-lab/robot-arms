#!/usr/bin/env python3
"""Step 2 of plan_dfa() ("Motor bin -> cradle"), rebuilt in RoboSimStudio around MuJoCo Menagerie's PiPER.

RoboSimStudio (UC Berkeley AUTOLab and NVIDIA, https://github.com/robosimstudio/robosimstudio) builds a scene
on Newton and steps it here on MuJoCo's C library (no GPU). Its rule for a finished twin is that the robot
moves things only through its fingers' contact: no weld, and the arm driven through its servos. This PR's
own scene (animate_station.py) does neither: its arm follows the planned joint angles exactly, and a grasp
is a weld once both fingers touch. So this replays the PR's own joint path for the step (step2_plan.json,
from pr_step2.py) through the PiPER's servos in RoboSimStudio, closes the gripper on the motor and lets
friction carry it.

What is the same as the PR's scene: the arm (Menagerie's agilex_piper at the same commit; J6 limited to
-55..+180 degrees), the world frame (the arm's base axis at the origin, the bench top at z = 0), the plate's
and the motor's contact geometry (parsed from animate_station.py's own plate_geoms() and motor_geoms()), the
plate's mass, centre of mass and inertia as sliced, the motor's 180 g, the nest and the motor bin, and the
parts' friction (0.6). Different: the arm is servoed, the grasp is friction, the camera mount from PR #10 is
left off (nothing in the step touched it in the PR's run), and only the fixtures step 2 uses are built.

    uv sync --extra cpu --no-group rtx            # in a robosimstudio checkout (see README.md)
    .venv/bin/python <this file> --out-dir <dir>  # every variant; --variant NAME for one
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import replace

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
os.environ.setdefault("MUJOCO_GL", "egl")
import animate_station as st  # noqa: E402  (the PR's constants and contact geometry)

import newton  # noqa: E402
import warp as wp  # noqa: E402

import robosimstudio as rss  # noqa: E402
from robosimstudio.core import mjdata  # noqa: E402
from robosimstudio.domains.rigid.entity import EntityRigid  # noqa: E402
from robosimstudio.robots import register_gripper  # noqa: E402
from robosimstudio.specs import ActuationSpec, ArmSpec, AssetSpec, EmbodimentSpec, GripperSpec, ObjectSpec  # noqa: E402
from robosimstudio.specs.asset import ShapeSpec  # noqa: E402

CACHE = pathlib.Path(os.environ.get("RSS_PIPER_CACHE", "/tmp/rss-piper-cache"))
PLAN = HERE / "step2_plan.json"
PART_MU = 0.6          # animate_station.py's FIX and OBJ friction
G = 9.81

# ----------------------------------------------------------------------------- the PiPER


def piper_xml(gripper: str = "menagerie") -> pathlib.Path:
    """Menagerie's agilex_piper at the PR's pinned commit, with J6 limited as the PR limits it.

    gripper="menagerie" changes nothing else: its links, colliders, gravity compensation, its <position>
    servos and its gripper, one driven finger (joint7, forcerange 10 N) with joint8 following it by an
    equality at MuJoCo's default softness. gripper="rated" keeps that structure and makes it the real
    gripper's: 80 N on joint7, which the equality splits into the PiPER's rated 40 N a jaw, and the equality
    as stiff as the PR's contacts (solref 0.004), since the real jaws are geared together. At the default
    softness the jaws closed 6.8 mm out of step under 10 N and held the motor 3.4 mm off the hand's centre."""
    root = CACHE / "agilex_piper"
    src = root / "piper.xml"
    if not src.exists():
        tree = json.loads(urllib.request.urlopen(urllib.request.Request(
            f"https://api.github.com/repos/google-deepmind/mujoco_menagerie/git/trees/{st.MENAGERIE_SHA}?recursive=1",
            headers={"User-Agent": "station-concept"}), timeout=120).read())["tree"]
        for item in tree:
            p = item["path"]
            if item["type"] != "blob" or not p.startswith("agilex_piper/") or p.endswith(".png"):
                continue
            dest = CACHE / p
            dest.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/{st.MENAGERIE_SHA}/{p}"
            dest.write_bytes(urllib.request.urlopen(urllib.request.Request(
                url, headers={"User-Agent": "station-concept"}), timeout=120).read())
    xml = src.read_text()
    j6 = '<joint name="joint6" axis="0 0 1" range="-3.14 3.14"/>'
    assert j6 in xml
    xml = xml.replace(j6, f'<joint name="joint6" axis="0 0 1" range="{st.J6_RANGE[0]:.4f} {st.J6_RANGE[1]:.4f}"/>')
    if gripper == "rated":
        eq = '<joint joint1="joint8" joint2="joint7" polycoef="0 -1 0 0 0"/>'
        act = '<position name="gripper" joint="joint7" class="finger" kp="40" kv="5"/>'
        assert eq in xml and act in xml
        xml = xml.replace(eq, '<joint joint1="joint8" joint2="joint7" polycoef="0 -1 0 0 0" solref="0.004 1" '
                              'solimp="0.99 0.999 0.0001"/>')
        xml = xml.replace(act, '<position name="gripper" joint="joint7" class="finger" kp="40" kv="5" forcerange="-80 80"/>')
    out = root / f"piper_station_{gripper}.xml"
    out.write_text(xml)
    return out


# Menagerie's own servo gains, joint by joint (its <position> actuators).
MENAGERIE_KP = (80.0, 80.0, 80.0, 40.0, 10.0, 10.0)
MENAGERIE_KV = (5.0, 5.0, 5.0, 5.0, 1.5, 1.5)


def piper_gripper(name: str, actuation: ActuationSpec | None) -> str:
    """The PiPER's parallel gripper, indexed as Menagerie builds it: joint7 driven and joint8 its follower,
    0..35 mm of travel a finger (70 mm open), pads 5 mm thick on link7 and link8. The tool-centre point is
    the PR's (link6 + 115 mm along its z), 20 mm short of the fingertips."""
    register_gripper(GripperSpec(
        name=name,
        finger_names=("joint7",),
        follower_names=("joint8",),
        finger_open_q=(0.035,),
        finger_closed_q=(0.0,),
        open_width=0.035,
        span=0.070,
        tcp_body="link6",
        tcp_offset=(0.0, 0.0, 0.115),
        approach_axis=(0.0, 0.0, 1.0),
        close_axis=(0.0, 1.0, 0.0),
        finger_bodies=(("link7",), ("link8",)),
        tip_reach=0.020,
        actuation=actuation,
    ))
    return name


def piper_spec(variant: dict) -> EmbodimentSpec:
    hand = piper_gripper(f"piper_gripper_{variant['name']}", variant["gripper"])
    return EmbodimentSpec(
        name="agilex_piper",
        asset=AssetSpec(path=str(piper_xml(variant["xml"]))),
        base_offset=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0),
        arms=(ArmSpec(name="arm", joint_names=tuple(f"joint{i}" for i in range(1, 7)), ee_body_name="link6",
                      gripper=hand, home_q=tuple(PLAN_DATA["q_start"])),),
        arm_actuation=variant["arm"],
        collapse_fixed_joints=False,
    )


# ----------------------------------------------------------------------------- the parts, from the PR's geometry


def _geoms(xml: str) -> list[dict]:
    """The contact geoms in a string of animate_station.py <geom/>s: boxes and cylinders, in the part's frame."""
    out = []
    for g in ET.fromstring(f"<r>{xml}</r>"):
        if g.get("contype") == "0" or g.get("type") not in ("box", "cylinder"):
            continue
        pos = np.array([float(v) for v in g.get("pos", "0 0 0").split()])
        if g.get("quat"):
            w, x, y, z = (float(v) for v in g.get("quat").split())
        elif g.get("euler"):
            a = float(g.get("euler").split()[2])
            w, x, y, z = math.cos(a / 2), 0.0, 0.0, math.sin(a / 2)
        else:
            w, x, y, z = 1.0, 0.0, 0.0, 0.0
        out.append({"type": g.get("type"), "pos": pos, "quat_xyzw": (x, y, z, w),
                    "size": [float(v) for v in g.get("size").split()]})
    return out


def _inertial(xml: str) -> dict:
    e = ET.fromstring(xml)
    I = [float(v) for v in e.get("fullinertia").split()]   # ixx iyy izz ixy ixz iyz
    return {"mass": float(e.get("mass")), "com": [float(v) for v in e.get("pos").split()],
            "inertia": [[I[0], I[3], I[4]], [I[3], I[1], I[5]], [I[4], I[5], I[2]]]}


def lead_in(geoms: list[dict]) -> list[dict]:
    """The slot's lead-in from doser_dfa.py's CAD (SLOT_LEAD: 2 mm a side, 4 mm deep at the wall's top), which
    animate_station.py's contact boxes leave out because its welded motor comes down dead centre. Each wall
    beside the slot is split into an outer block to full height and an inner strip below the chamfer, and a
    1 mm slab, turned about y, carries the chamfer's face."""
    w, (bx, _) = st.WALL, st.BORE
    r, (a, b) = st.SLOT_W / 2, st.SLOT_LEAD
    yc, hy = (w["y0"] + w["y1"]) / 2, (w["y1"] - w["y0"]) / 2
    z0, z1 = 0.006, w["z1"]
    out = []
    for g in geoms:
        c, h = g["pos"], g["size"]
        side = 0
        if g["type"] == "box" and abs(c[1] - yc) < 2e-5 and abs(c[2] - (z0 + z1) / 2) < 2e-5:
            if abs(c[0] + h[0] - (bx - r)) < 2e-5:
                side = -1                               # the wall on the slot's -x side
            elif abs(c[0] - h[0] - (bx + r)) < 2e-5:
                side = 1
        if not side:
            out.append(g)
            continue
        edge = bx + side * r                            # the slot's edge
        far = c[0] + side * h[0]                        # the wall's outer end
        mid = edge + side * a
        for x0, x1, top in ((min(far, mid), max(far, mid), z1), (min(mid, edge), max(mid, edge), z1 - b)):
            out.append({"type": "box", "pos": np.array([(x0 + x1) / 2, yc, (z0 + top) / 2]),
                        "quat_xyzw": (0.0, 0.0, 0.0, 1.0), "size": [(x1 - x0) / 2, hy, (top - z0) / 2]})
        L, t = math.hypot(a, b), 0.001
        p1, p2 = np.array([edge, z1 - b]), np.array([edge + side * a, z1])
        n = np.array([-side * b, a]) / L                # the chamfer's face normal, into the slot and up
        cxz = (p1 + p2) / 2 - n * t / 2
        ang = math.atan2(side * a, b)                   # the chamfer's tilt from vertical, about y
        out.append({"type": "box", "pos": np.array([cxz[0], yc, cxz[1]]),
                    "quat_xyzw": (0.0, math.sin(ang / 2), 0.0, math.cos(ang / 2)), "size": [t / 2, hy, L / 2]})
    assert len(out) == len(geoms) + 4, "expected the two walls beside the slot"
    return out


def plate_part(with_lead_in: bool = False) -> dict:
    geoms = _geoms(st.plate_geoms(st.OBJ, "dfa"))
    return {"geoms": lead_in(geoms) if with_lead_in else geoms, **_inertial(st.plate_inertial("dfa"))}


def motor_part() -> dict:
    W, L, M = st.MOTOR_W, st.MOTOR_L, st.MOTOR_MASS
    ixx, iyy = M / 12 * (L ** 2 + W ** 2), M / 12 * 2 * W ** 2
    return {"geoms": _geoms(st.motor_geoms(st.OBJ, pinion=True)), "mass": M, "com": [0.0, -0.002, 0.0],
            "inertia": [[ixx, 0, 0], [0, iyy, 0], [0, 0, ixx]]}


PARTS: dict[str, dict] = {}
CONDIM4 = {"mujoco:condim": 4}   # the PR's parts (OBJ) have torsional friction, 0.005 m


@rss.register_entity("station_compound")
class EntityCompound(EntityRigid):
    """A free rigid body built of several boxes and cylinders, with its mass stated rather than computed:
    RoboSimStudio's rigid entity with one primitive swapped for the PR's list of them."""

    def _add_primitive(self, builder: newton.ModelBuilder, pose) -> None:
        part = PARTS[self.spec.name]
        xform = wp.transform(tuple(float(v) for v in pose[:3]), wp.quat(*[float(v) for v in pose[3:7]]))
        body = builder.add_body(xform=xform, label=self.spec.name, mass=part["mass"],
                                com=wp.vec3(*part["com"]), inertia=wp.mat33(*np.ravel(part["inertia"])),
                                lock_inertia=True)
        joint = builder.joint_count - 1
        self.coord_start = int(builder.joint_q_start[joint])
        self.dof_start = int(builder.joint_qd_start[joint])
        self.body = body
        cfg = self._contact_cfg(builder)
        cfg.density = 0.0
        for k, g in enumerate(part["geoms"]):
            gx = wp.transform(tuple(float(v) for v in g["pos"]), wp.quat(*g["quat_xyzw"]))
            if g["type"] == "box":
                hx, hy, hz = g["size"]
                builder.add_shape_box(body, xform=gx, hx=hx, hy=hy, hz=hz, cfg=cfg, label=f"{self.spec.name}_{k}",
                                      custom_attributes=CONDIM4)
            else:
                builder.add_shape_cylinder(body, xform=gx, radius=g["size"][0], half_height=g["size"][1], cfg=cfg,
                                           label=f"{self.spec.name}_{k}", custom_attributes=CONDIM4)


def compound(name: str, part: dict, pos, quat_wxyz, color) -> ObjectSpec:
    PARTS[name] = part
    w, x, y, z = quat_wxyz
    return ObjectSpec(name=name, entity="station_compound", shape=ShapeSpec(kind="box", half_extents=(0.01,) * 3),
                      pose=tuple(pos), quat=(x, y, z, w), friction=PART_MU, color=color, obb_grasp=False)


def fixtures() -> list:
    """The nest under the plate and the motor bin, as fixed slabs (the PR's FIX boxes)."""
    out = []
    for k, (x0, x1, y0, y1, z0, z1) in enumerate(st.NEST_BOXES):
        out.append(rss.slab(name=f"nest_{k}", half=((x1 - x0) / 2, (y1 - y0) / 2, (z1 - z0) / 2),
                            at=(st.NEST[0] + (x0 + x1) / 2, st.NEST[1] + (y0 + y1) / 2, (z0 + z1) / 2),
                            friction=PART_MU))
    mx, my = st.MOTOR_BIN
    out.append(rss.slab(name="motor_bin", half=(0.045, 0.09, st.BIN_H / 2), at=(mx, my, st.BIN_H / 2),
                        friction=PART_MU))
    return out


# ----------------------------------------------------------------------------- the variants

STIFF_ARM = ActuationSpec(target_ke=0.0, target_kd=0.0,                    # 25 x Menagerie's stiffness
                          target_ke_per_dof=tuple(25 * k for k in MENAGERIE_KP),
                          target_kd_per_dof=tuple(5 * k for k in MENAGERIE_KV))
# The gripper at the PiPER's rated clamping force: 80 N on joint7, 40 N a jaw once the equality splits it.
RATED_GRIP = ActuationSpec(target_ke=8000.0, target_kd=200.0, effort_limit=80.0)
VARIANTS = {
    # Menagerie's servos as shipped: arm kp 80/80/80/40/10/10; gripper kp 40 N/m on joint7, forcerange 10 N.
    "as_shipped": {"xml": "menagerie", "arm": None, "gripper": None},
    # The arm stiff enough to follow the plan; Menagerie's gripper as shipped.
    "stiff_arm": {"xml": "menagerie", "arm": STIFF_ARM, "gripper": None},
    # ... and the gripper at the PiPER's rated 40 N a jaw, its jaws held in step.
    "stiff_arm_rated_grip": {"xml": "rated", "arm": STIFF_ARM, "gripper": RATED_GRIP},
    # ... and the slot's lead-in from the CAD, which the PR's contact boxes leave out.
    "stiff_arm_rated_grip_lead_in": {"xml": "rated", "arm": STIFF_ARM, "gripper": RATED_GRIP, "lead_in": True},
    # The PR's plan re-run with the motor aimed 0.5 mm behind its seat, toward its stop (pr_step2.py --seat-dy).
    "stiff_arm_rated_grip_aim_back": {"xml": "rated", "arm": STIFF_ARM, "gripper": RATED_GRIP,
                                      "plan": "step2_plan_back0.5mm.json"},
    "stiff_arm_rated_grip_lead_in_aim_back": {"xml": "rated", "arm": STIFF_ARM, "gripper": RATED_GRIP,
                                              "lead_in": True, "plan": "step2_plan_back0.5mm.json"},
}


# ----------------------------------------------------------------------------- run

PLAN_DATA = json.loads(PLAN.read_text())


def build(variant: dict, physics):
    scene = rss.Scene(cell="void", name=f"station_step2_{variant['name']}", physics=physics)
    scene.add(rss.robot(piper_spec(variant), at=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)))
    s = PLAN_DATA["start"]
    plate = scene.add(compound("plate", plate_part(variant.get("lead_in", False)), s["plate"]["pos"],
                               s["plate"]["quat_wxyz"], (0.93, 0.45, 0.12)))
    motor = scene.add(compound("motor", motor_part(), s["motor"]["pos"], s["motor"]["quat_wxyz"], (0.13, 0.13, 0.14)))
    for f in fixtures():
        scene.add(f)
    sim = scene.build(control_mode="joint_position")
    return scene, sim, plate, motor


def gripper_command() -> np.ndarray:
    """The gripper's command each control step, 0 open .. 1 shut (RoboSimStudio's convention).

    Open, it follows the PR's opening: 1 - width / 70 mm. The PR closes to 0.6 mm under the motor's width
    and then welds; a real PiPER is told to close and squeezes at its effort limit. So from the start of the
    PR's closing ramp the command runs to shut over the same frames, stays shut while the PR's weld is on,
    and opens again over the PR's opening ramp."""
    w = np.array(PLAN_DATA["width"])
    on = next(x["frame"] for x in PLAN_DATA["welds"] if x["on"])
    off = next(x["frame"] for x in PLAN_DATA["welds"] if not x["on"])
    c0 = on - 1
    while c0 > 0 and w[c0 - 1] < w[c0] + 1e-9 and w[c0 - 1] > w[on]:
        c0 -= 1                                  # back to the top of the closing ramp
    o1 = off
    while o1 + 1 < len(w) and w[o1 + 1] > w[o1] + 1e-9:
        o1 += 1                                  # to the top of the opening ramp
    g = 1.0 - np.clip(w / 0.070, 0.0, 1.0)
    g_open = g[c0]
    g[c0:on] = np.linspace(g_open, 1.0, on - c0 + 1)[1:]
    g[on:off] = 1.0
    g[off:o1 + 1] = np.linspace(1.0, g[o1], o1 - off + 2)[1:]
    return g


class Probe:
    """Reads the MuJoCo state RoboSimStudio steps (MuJoCo's C library on a CPU): finger forces on the motor,
    every contact the arm makes, and FK of commanded and actual joints from Menagerie's own file."""

    def __init__(self, sim):
        import mujoco

        self.mj = mujoco
        self.solver = sim.pipeline.solver
        m = self.solver.mj_model
        self.m = m
        names = [m.body(b).name for b in range(m.nbody)]
        self.body_name = names

        def find(key):
            hits = [b for b, n in enumerate(names) if n.split("/")[-1] == key or n.endswith(key)]
            assert len(hits) == 1, (key, [names[b] for b in hits])
            return hits[0]

        self.motor = find("motor")
        self.plate = find("plate")
        self.fingers = {find("link7"), find("link8")}
        self.arm = {find(f"link{i}") for i in range(1, 9)} | {find("base_link")}
        self.fk = mujoco.MjModel.from_xml_path(str(piper_xml()))
        self.fkd = mujoco.MjData(self.fk)
        self.l6 = self.fk.body("link6").id
        self.f = np.zeros(6)
        j7 = [j for j in range(m.njnt) if m.joint(j).name.split("/")[-1].endswith("joint7")]
        assert len(j7) == 1, [m.joint(j).name for j in j7]
        self.q7 = int(m.jnt_qposadr[j7[0]])

    def tcp(self, q) -> np.ndarray:
        self.fkd.qpos[:6] = q
        self.mj.mj_kinematics(self.fk, self.fkd)
        return self.fkd.xpos[self.l6] + self.fkd.xmat[self.l6].reshape(3, 3) @ np.array([0, 0, 0.115])

    def read(self) -> dict:
        m, d = self.m, self.solver.mj_data
        squeeze = {}
        touches = {}
        for i in range(d.ncon):
            c = d.contact[i]
            b1, b2 = m.geom_bodyid[c.geom1], m.geom_bodyid[c.geom2]
            self.mj.mj_contactForce(m, d, i, self.f)
            fn = abs(float(self.f[0]))
            for a, o in ((b1, b2), (b2, b1)):
                if a in self.fingers and o == self.motor:
                    squeeze[a] = squeeze.get(a, 0.0) + fn
                if a in self.arm and o not in self.arm and o != self.motor and fn > 0:
                    key = f"{self.body_name[a].split('/')[-1]} / {self.body_name[o].split('/')[-1] or 'world'}"
                    touches[key] = max(touches.get(key, 0.0), fn)
        return {"squeeze": squeeze, "touches": touches}


def quat_angle(qa, qb) -> float:
    """Angle between two xyzw quaternions [deg]."""
    d = abs(float(np.dot(qa, qb)))
    return math.degrees(2 * math.acos(min(1.0, d)))


def rot_xyzw(q) -> np.ndarray:
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def seat_offset(plate_pose, motor_pose) -> tuple[np.ndarray, float]:
    """Where the motor is against its seat in the plate (mm, plate frame) and how far it is turned (deg)."""
    Rp = rot_xyzw(plate_pose[3:])
    off = Rp.T @ (np.array(motor_pose[:3]) - np.array(plate_pose[:3])) - st.MOTOR_IN_PLATE
    return off * 1000, quat_angle(plate_pose[3:], motor_pose[3:])


def replay(sim, plate, motor) -> dict:
    """Play the PR's step 2 through the arm's servos, one PR frame per 50 Hz control step."""
    q = np.array(PLAN_DATA["q"])
    g = gripper_command()
    on = next(x["frame"] for x in PLAN_DATA["welds"] if x["on"])
    off = next(x["frame"] for x in PLAN_DATA["welds"] if not x["on"])
    probe = Probe(sim)
    coords = np.array(sim.arm("arm").arm_coords)
    rec = {"t": [], "q": [], "q_cmd": [], "g": [], "plate": [], "motor": [], "tcp": [], "tcp_cmd": [],
           "squeeze": [], "finger_q7": []}
    touches: dict[str, float] = {}
    for i in range(len(q)):
        sim.step(np.r_[q[i], g[i]], mode="joint_position")
        sim.sync()
        qa = sim.state.joint_q.numpy()[coords]
        r = probe.read()
        for k, v in r["touches"].items():
            touches[k] = max(touches.get(k, 0.0), v)
        mp, pp = np.array(motor.pose, float), np.array(plate.pose, float)
        tcp = probe.tcp(qa)
        rec["t"].append(i / PLAN_DATA["fps"])
        rec["q"].append(qa.tolist())
        rec["q_cmd"].append(q[i].tolist())
        rec["g"].append(float(g[i]))
        rec["plate"].append(pp.tolist())
        rec["motor"].append(mp.tolist())
        rec["tcp"].append(tcp.tolist())
        rec["tcp_cmd"].append(probe.tcp(q[i]).tolist())
        rec["squeeze"].append([r["squeeze"].get(b, 0.0) for b in sorted(probe.fingers)])
        rec["finger_q7"].append(float(probe.solver.mj_data.qpos[probe.q7]))
    # let it settle 1 s with the arm holding its last pose, as the PR's next step starts from rest
    for _ in range(50):
        sim.step(np.r_[q[-1], g[-1]], mode="joint_position")
    sim.sync()
    mp, pp = np.array(motor.pose, float), np.array(plate.pose, float)
    off_mm, turn = seat_offset(pp, mp)
    m_start = np.array(PLAN_DATA["start"]["motor"]["pos"])
    rel = np.array(rec["motor"])[on + 5:off, :3] - np.array(rec["tcp"])[on + 5:off]   # motor in the hand
    slip = np.linalg.norm(rel - rel[0], axis=1) * 1000 if len(rel) else np.zeros(1)
    lifted = float(max(m[2] for m in rec["motor"]) - m_start[2]) * 1000
    tcp_err = np.linalg.norm(np.array(rec["tcp"]) - np.array(rec["tcp_cmd"]), axis=1) * 1000
    sq = np.array(rec["squeeze"])
    held = sq[on + 5:off].sum(axis=1) if off > on + 5 else np.zeros(1)
    plate0 = np.array(PLAN_DATA["start"]["plate"]["pos"])
    pr_end = PLAN_DATA["end"]
    pr_off, pr_turn = seat_offset(np.r_[pr_end["plate"]["pos"], pr_end["plate"]["quat_wxyz"][1:],
                                        pr_end["plate"]["quat_wxyz"][0]],
                                  np.r_[pr_end["motor"]["pos"], pr_end["motor"]["quat_wxyz"][1:],
                                        pr_end["motor"]["quat_wxyz"][0]])
    in_cradle = bool(np.all(np.abs(off_mm) < 1.0) and turn < 2.0)
    return {
        "motor in its cradle (within 1 mm and 2 deg of its seat)": in_cradle,
        "motor against its seat, plate frame x / y (along its axis) / z (mm)": [round(float(v), 2) for v in off_mm],
        "motor turned against the plate (deg)": round(turn, 2),
        "the PR's own run (weld), for comparison: x / y / z (mm), turn (deg)":
            [[round(float(v), 2) for v in pr_off], round(pr_turn, 2)],
        "motor's highest lift off the bin (mm)": round(lifted, 1),
        "motor's slip in the fingers while carried, most (mm)": round(float(slip.max()), 2),
        "squeeze while carried, both fingers, median (N)": round(float(np.median(held)), 2),
        "squeeze, each finger, most (N)": [round(float(v), 2) for v in sq.max(axis=0)],
        "tool centre off the planned path, most / at the release (mm)":
            [round(float(tcp_err.max()), 2), round(float(tcp_err[off]), 2)],
        "plate moved (mm)": round(float(np.linalg.norm(pp[:3] - plate0)) * 1000, 2),
        "arm contacts other than the fingers on the motor (largest normal force, N)":
            {k: round(v, 2) for k, v in sorted(touches.items())},
        "frames": len(q),
    }, rec


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--variant", default="", help=f"one of {list(VARIANTS)}; default all")
    ap.add_argument("--out-dir", default=str(HERE))
    ap.add_argument("--probe", action="store_true", help="build, settle 1 s and report the rest state only")
    a = ap.parse_args()
    out_dir = pathlib.Path(a.out_dir)
    names = [a.variant] if a.variant else list(VARIANTS)
    results = {}
    for name in names:
        variant = {"name": name, **VARIANTS[name]}
        global PLAN_DATA
        PLAN_DATA = json.loads((HERE / variant.get("plan", PLAN.name)).read_text())
        t0 = time.time()
        scene, sim, plate, motor = build(variant, rss.MUJOCO_500HZ)
        print(f"[{name}] built in {time.time() - t0:.1f} s", flush=True)
        if a.probe:
            p0, m0 = np.array(plate.position), np.array(motor.position)
            sim.run(50).sync()
            print("plate", p0, "->", np.array(plate.position), "motor", m0, "->", np.array(motor.position))
            return
        t1 = time.time()
        res, rec = replay(sim, plate, motor)
        res["wall time, replay (s)"] = round(time.time() - t1, 1)
        results[name] = res
        print(json.dumps({name: res}, indent=1), flush=True)
        (out_dir / f"trace_{name}.json").write_text(json.dumps(rec))
    if not a.probe:
        (out_dir / "results.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
