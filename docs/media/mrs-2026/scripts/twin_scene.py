"""Build the PR #77 Digital Twin's cell (no prints) with this PR's camera mount on the gripper,
and cameras at the HQ's and Camera Module 3 Wide's CAD poses. Used by replay_run3.py."""
from __future__ import annotations
import json, os, sys
import numpy as np

TWIN = os.environ.get("TWIN_DIR", "/tmp/twin/PiPER Sandbox Scripts/Digital Twin")
sys.path.insert(0, TWIN)
os.environ.setdefault("MUJOCO_GL", "egl")

from digital_twin.config import load_config            # noqa: E402
from digital_twin.world.cell import Cell, look_at_pose  # noqa: E402
from digital_twin.world.scene import Geom, Camera       # noqa: E402
from digital_twin.engines import make_engine            # noqa: E402
from digital_twin.transforms import make_pose            # noqa: E402

AX_X, AX_Z, FLANGE_Y = -7.91, 1.92, 64.98
BLACK = (0.07, 0.07, 0.08, 1.0)
COLORS = {"bracket": BLACK, "pod": BLACK, "carrier": BLACK, "spacer": BLACK,
          "hq_pcb": (0.08, 0.35, 0.18, 1), "hq_mount": (0.12, 0.12, 0.13, 1), "hq_screw": (0.75, 0.75, 0.78, 1),
          "hq_lens": (0.05, 0.05, 0.05, 1), "small": (0.75, 0.75, 0.78, 1), "cm3w_a": (0.08, 0.35, 0.18, 1),
          "cm3w_b": (0.1, 0.1, 0.1, 1), "pi5": (0.1, 0.42, 0.22, 1)}


def step_to_flange(v, sign=1):
    """Gripper-STEP frame (mm) -> flange frame (m). See mount_meshes.py."""
    v = np.asarray(v, float)
    x, y, z = v[0] - AX_X, v[1], v[2] - AX_Z
    return np.array([sign * z, -sign * x, FLANGE_Y - y]) / 1000.0


def step_dir_to_flange(d, sign=1):
    d = np.asarray(d, float)
    return np.array([sign * d[2], -sign * d[0], -d[1]])


def cam_pose(o, d, up):
    d = d / np.linalg.norm(d)
    up = up - d * up.dot(d); up /= np.linalg.norm(up)
    z = -d; x = np.cross(up, z)
    R = np.c_[x, up, z]
    return make_pose(R, o)


WORK = os.environ.get("MRS_WORK", "/tmp/mrs")


def build(sign=1, meshes=os.path.join(WORK, "meshes"), axes=os.path.join(WORK, "optical_axes.json"), front=None,
          extra_cams=(), finger_travel=0.025):
    cfg = load_config()
    cfg.prints["prints"] = []
    cell = Cell(cfg)
    link6 = cell.scene.root.find("link6")
    tag = "p" if sign > 0 else "n"
    for f in sorted(os.listdir(meshes)):
        if not f.endswith(f"_{tag}.stl"):
            continue
        name = f[:-6]
        key = next(k for k in COLORS if name.startswith(k))
        link6.geoms.append(Geom(f"mount_{name}", "mesh", (), np.eye(4), "pla", COLORS[key], "none",
                                mesh_file=os.path.join(meshes, f)))
    # The twin slides its fingers along flange y, but its link6 housing (and the real gripper,
    # in run 3's video) has them travelling along flange x. Hide the twin's fingers and put
    # static copies, turned 90 deg about the tool axis, `finger_travel` m out along x.
    for b, _ in cell.scene.root.walk():
        if b.name in ("finger1", "finger2"):
            for g in b.geoms:
                g.rgba = (0, 0, 0, 0)
    Rz = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1.0]])
    for k, sgn in (("finger1", 1), ("finger2", -1)):
        f = os.path.join(TWIN, "assets/piper", f"{k}.stl")
        link6.geoms.append(Geom(f"static_{k}", "mesh", (), make_pose(Rz, (sgn * finger_travel, 0, 0)), "pla",
                                (0.16, 0.16, 0.18, 1), "none", mesh_file=f))
    ax = json.load(open(axes))
    hq_o, hq_d, hq_up = (np.array(v) for v in ax["hq"])
    cm_o, cm_d, cm_up = (np.array(v) for v in ax["cm3w"])
    # Each camera's centre of projection sits 2 mm in front of its lens front, so the lens
    # body itself isn't in the picture.
    link6.cameras.append(Camera("hq", cam_pose(step_to_flange(hq_o, sign) + 0.002 * step_dir_to_flange(hq_d, sign),
                                               step_dir_to_flange(hq_d, sign), step_dir_to_flange(hq_up, sign)),
                                ax["hq_fov"][1], (2028, 1520)))
    link6.cameras.append(Camera("cm3w", cam_pose(step_to_flange(cm_o, sign) + 0.002 * step_dir_to_flange(cm_d, sign),
                                                 step_dir_to_flange(cm_d, sign), step_dir_to_flange(cm_up, sign)),
                                ax["cm3w_fov"][1], (2304, 1296)))
    world = cell.scene.root
    for name, (pos, look, fovy) in ({"front": front} if front else {}).items():
        world.cameras.append(Camera(name, look_at_pose(np.array(pos) / 1000, np.array(look) / 1000), fovy, (1280, 720)))
    for name, pos, look, fovy in extra_cams:
        world.cameras.append(Camera(name, look_at_pose(np.array(pos) / 1000, np.array(look) / 1000), fovy, (1280, 720)))
    eng = make_engine("mujoco", cell.scene, cfg)
    m = eng.m
    m.vis.global_.offwidth = max(m.vis.global_.offwidth, 1920)
    m.vis.global_.offheight = max(m.vis.global_.offheight, 1440)
    m.vis.quality.shadowsize = 4096
    return cfg, cell, eng


def set_pose(eng, q_deg, finger_m=None):
    q = np.radians(np.asarray(q_deg, float))
    eng.d.qpos[eng._qadr] = q
    if finger_m is not None:
        m = eng.m
        for j in ("finger1_slide", "finger2_slide"):
            try:
                eng.d.qpos[m.jnt_qposadr[m.joint(j).id]] = finger_m
            except KeyError:
                pass
    eng.d.qvel[:] = 0
    eng.mujoco.mj_forward(eng.m, eng.d)
