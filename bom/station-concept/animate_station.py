#!/usr/bin/env python3
"""Animated concept of a prototyping cell around the PiPER, building powder dosers (#94).

A kinematic MuJoCo scene, not a physics simulation and not a plan of the real bench. The arm
is MuJoCo Menagerie's AgileX PiPER (MIT). The printed mounting plate is the real one-piece
plate from powder-doser's 25-doser build branch, and the augers are powder-doser's
Archimedes auger. Everything else (bins, holsters, fixture, presenter, outbox) is a
placeholder box. Joint targets come from damped-least-squares IK on a fingertip site, so
every pose shown is inside the PiPER's joint limits.

    pip install mujoco pillow numpy
    sudo apt-get install -y libegl1 libegl-mesa0 gifsicle fonts-dejavu-core   # headless Linux
    MUJOCO_GL=egl python animate_station.py --out station_concept.gif
    MUJOCO_GL=egl python animate_station.py --preview 40,160,300             # a few PNG stills
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import shutil
import subprocess
import urllib.request

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

MENAGERIE_SHA = "79a68d43c43bf2a2b281495be4c0fe7759506db2"
DOSER_SHA = "4093ceda392b2cdfbc1027f39af57b07fbee4aa6"  # powder-doser, claude/new-doser-getting-started
DOSER_FILES = {
    "mounting-plate-one-piece.stl": "docs/new-dosers/print-files/mounting-plate-one-piece.stl",
    "archimedes-auger.stl": "cad/auger/archimedes-auger.stl",
}
CACHE = pathlib.Path(os.environ.get("STATION_CACHE", "/tmp/station-concept-cache"))
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ----------------------------------------------------------------------------- assets


def _get(url: str, dest: pathlib.Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "station-concept"})
    with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)


def fetch_assets() -> pathlib.Path:
    """Download the pinned PiPER model and doser meshes; return the model directory."""
    model_dir = CACHE / "agilex_piper"
    api = (f"https://api.github.com/repos/google-deepmind/mujoco_menagerie/git/trees/"
           f"{MENAGERIE_SHA}?recursive=1")
    listing = CACHE / "menagerie_tree.json"
    _get(api, listing)
    tree = json.loads(listing.read_text())["tree"]
    for item in tree:
        p = item["path"]
        if item["type"] != "blob" or not p.startswith("agilex_piper/") or p.endswith(".png"):
            continue
        _get(f"https://raw.githubusercontent.com/google-deepmind/mujoco_menagerie/"
             f"{MENAGERIE_SHA}/{p}", CACHE / p)
    for name, path in DOSER_FILES.items():
        _get(f"https://raw.githubusercontent.com/vertical-cloud-lab/powder-doser/"
             f"{DOSER_SHA}/{path}", model_dir / "assets" / name)
    return model_dir


# ----------------------------------------------------------------------------- math


def rotz(a: float) -> np.ndarray:
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def topdown(yaw: float) -> np.ndarray:
    """Fingertip frame pointing straight down; fingers open along (cos yaw, sin yaw, 0)."""
    y = np.array([math.cos(yaw), math.sin(yaw), 0.0])
    z = np.array([0.0, 0.0, -1.0])
    return np.column_stack([np.cross(y, z), y, z])


def mat2quat(R: np.ndarray) -> np.ndarray:
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.ascontiguousarray(R).reshape(9))
    return q


def smooth(s: float) -> float:
    return s * s * s * (10 - 15 * s + 6 * s * s)


def slerp_R(R0: np.ndarray, R1: np.ndarray, s: float) -> np.ndarray:
    q0, q1 = mat2quat(R0), mat2quat(R1)
    if np.dot(q0, q1) < 0:
        q1 = -q1
    d = float(np.clip(np.dot(q0, q1), -1, 1))
    th = math.acos(d)
    if th < 1e-6:
        q = q0
    else:
        q = (math.sin((1 - s) * th) * q0 + math.sin(s * th) * q1) / math.sin(th)
    q /= np.linalg.norm(q)
    R = np.zeros(9)
    mujoco.mju_quat2Mat(R, q)
    return R.reshape(3, 3)


# ----------------------------------------------------------------------------- scene

BENCH_TOP = 0.0
FIXTURE = np.array([0.31, 0.0])
FIXTURE_H = 0.012
TRAY = np.array([0.18, -0.30])          # printed-plate tray (print output)
TRAY_H = 0.008
MOTOR_BIN = np.array([-0.07, -0.33])
HOLSTER = np.array([-0.27, -0.20])
PRESENTER = 0.31 * np.array([math.cos(math.radians(33)), math.sin(math.radians(33))])
PRESENTER_H = 0.02
HOLSTER_H = 0.035
DRIVER_GRIP, DRIVER_SHAFT = 0.022, 0.035   # handle centre above, and tip below, the driver's origin
Z_SAFE = 0.105   # top-down fingertip height for moves; the model can't point down above ~0.11 m
SCAN_R = 0.33
OUTBOX = np.array([-0.36, 0.04])
OUT_H = 0.008
AUGERS = np.array([-0.12, 0.57])
IRON = np.array([0.40, 0.42])
BOX_R, BOX_TH = 0.37, np.radians([52, 64, 76, 88, 100, 112])
BOX_NAMES = ["M3 nylon\nlocknuts", "M3 x 20\nSHCS", "M5 x 40\nSHCS", "M2.5 x 6\nSHCS",
             "M3 heat-set\ninserts", "JST-XH 3\npin pairs"]

# The plate's motor tab, in the STL's own frame (mm): x -50..-14, y 26.2..32.2, z up to 53.3.
TAB_GRASP = np.array([-0.032, 0.0292, 0.042])
MOTOR_IN_PLATE = np.array([-0.032, 0.0322 + 0.017, 0.030])   # body centre, axis along plate +y
SCREW_HOLES = [np.array([0.030, 0.050, 0.005]), np.array([0.030, -0.030, 0.005])]  # illustrative
# Outbox: 2 x 4 slots fanning out behind the boxes. J1 turns only +-150 deg, so the arm fills the
# slot nearest it (index 0) and a person empties the tray.
OUT_A = math.radians(145)                      # tray's long axis, pointing away from the arm
_a = np.array([math.cos(OUT_A), math.sin(OUT_A)])
_b = np.array([math.cos(OUT_A + math.pi / 2), math.sin(OUT_A + math.pi / 2)])
OUT_P0 = 0.31 * np.array([math.cos(math.radians(133)), math.sin(math.radians(133))])
OUT_SLOTS = [OUT_P0 + i * 0.17 * _a + j * 0.125 * _b for j in range(4) for i in range(2)]
OUT_TARGET = 0
OUT_YAW = OUT_A - math.pi / 2                  # plate's 150 mm side along the tray's long axis
OUTBOX = OUT_P0 + 0.5 * 0.17 * _a + 1.5 * 0.125 * _b


CAM_POS = (1.02, -0.86, 0.80)
CAM_LOOK = (0.0, 0.06, 0.07)
CAM_FOVY = 38
SPEED = 1.25     # playback speed relative to the planned durations


def cam_xyaxes() -> str:
    f = np.subtract(CAM_LOOK, CAM_POS)
    f = f / np.linalg.norm(f)
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(-f, x)
    return " ".join(f"{v:.4f}" for v in np.r_[x, y])


def tag_bits(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    bits = rng.integers(0, 2, (4, 4))
    bits[0, 0], bits[0, 3], bits[3, 0], bits[3, 3] = 1, 0, 0, 0
    return bits


def scene_xml(model_dir: pathlib.Path) -> str:
    piper = (model_dir / "piper.xml").read_text()
    if 'name="tcp"' not in piper:
        piper = piper.replace(
            '<joint name="joint6" axis="0 0 1" range="-3.14 3.14"/>',
            '<joint name="joint6" axis="0 0 1" range="-3.14 3.14"/>\n'
            '                  <site name="tcp" pos="0 0 0.115" size="0.003" rgba="0 0 0 0"/>')
        (model_dir / "piper_tcp.xml").write_text(piper)
    g = []   # static geoms
    add = g.append
    nc = 'contype="0" conaffinity="0"'
    # bench and reach ring (flange reach 626 mm)
    add(f'<geom type="box" pos="0 0 -0.02" size="0.78 0.74 0.02" rgba="0.87 0.81 0.71 1" {nc}/>')
    for i in range(120):
        if i % 2:
            continue
        a = 2 * math.pi * i / 120
        add(f'<geom type="box" pos="{0.626*math.cos(a):.4f} {0.626*math.sin(a):.4f} 0.0006" '
            f'euler="0 0 {a:.4f}" size="0.002 0.0155 0.0006" rgba="0.25 0.5 0.9 1" {nc}/>')
    for i in range(90):
        if i % 3:
            continue
        a = 2 * math.pi * i / 90
        add(f'<geom type="box" pos="{0.40*math.cos(a):.4f} {0.40*math.sin(a):.4f} 0.0006" '
            f'euler="0 0 {a:.4f}" size="0.0015 0.007 0.0006" rgba="0.2 0.65 0.35 1" {nc}/>')
    # fixture with locating blocks
    fx, fy = FIXTURE
    add(f'<geom type="box" pos="{fx} {fy} {FIXTURE_H/2}" size="0.085 0.11 {FIXTURE_H/2}" '
        f'rgba="0.22 0.24 0.27 1" {nc}/>')
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        add(f'<geom type="box" pos="{fx+sx*0.062} {fy+sy*0.085} {FIXTURE_H+0.006}" '
            f'size="0.006 0.006 0.006" rgba="0.75 0.2 0.15 1" {nc}/>')
    # print tray (one spare plate already in it)
    tx, ty = TRAY
    add(f'<geom type="box" pos="{tx} {ty} {TRAY_H/2}" size="0.165 0.09 {TRAY_H/2}" '
        f'rgba="0.35 0.37 0.40 1" {nc}/>')
    add(f'<geom type="mesh" mesh="doser_plate" pos="{tx+0.08} {ty} {TRAY_H}" euler="0 0 1.5708" '
        f'rgba="0.93 0.45 0.12 1" {nc}/>')
    # motor bin with spare NEMA-11s
    mx, my = MOTOR_BIN
    add(f'<geom type="box" pos="{mx} {my} 0.006" size="0.075 0.045 0.006" rgba="0.30 0.32 0.36 1" {nc}/>')
    for k in range(1, 4):
        add(motor_geoms(np.array([mx - 0.045 + 0.045 * k, my, 0.012 + 0.014]), 0.0, nc))
    # tool holsters: a printed block with three tools besides the driver
    hx, hy = HOLSTER
    add(f'<geom type="box" pos="{hx} {hy} {HOLSTER_H/2}" size="0.035 0.09 {HOLSTER_H/2}" euler="0 0 0.6" '
        f'rgba="0.18 0.55 0.45 1" {nc}/>')
    R = rotz(0.6)
    for k, (col, h) in enumerate([("0.85 0.15 0.15 1", 0.03), ("0.95 0.75 0.10 1", 0.035),
                                  ("0.15 0.15 0.15 1", 0.05)]):
        off = R @ np.array([0, -0.06 + 0.04 * (k + 1), 0])
        if k == 2:   # calipers
            add(f'<geom type="box" pos="{hx+off[0]} {hy+off[1]} {HOLSTER_H+h}" size="0.004 0.012 {h}" '
                f'euler="0 0 0.6" rgba="0.75 0.77 0.8 1" {nc}/>')
        else:        # cutters / second driver
            add(f'<geom type="cylinder" pos="{hx+off[0]} {hy+off[1]} {HOLSTER_H+h}" size="0.010 {h}" '
                f'rgba="{col}" {nc}/>')
    # screw presenter
    px, py = PRESENTER
    add(f'<geom type="box" pos="{px} {py} {PRESENTER_H/2}" size="0.05 0.022 {PRESENTER_H/2}" '
        f'rgba="0.25 0.27 0.3 1" {nc}/>')
    add(f'<geom type="box" pos="{px} {py} {PRESENTER_H+0.0005}" size="0.045 0.004 0.0006" '
        f'rgba="0.1 0.1 0.1 1" {nc}/>')
    for k in range(4):
        add(f'<geom type="cylinder" pos="{px-0.03+0.012*k} {py} {PRESENTER_H+0.002}" size="0.0028 0.0015" '
            f'rgba="0.12 0.12 0.13 1" {nc}/>')
    # lidded, tagged part boxes in an arc
    for k, th in enumerate(BOX_TH):
        add(box_geoms(k, th, nc))
    # outbox with seven finished sub-assemblies
    ox, oy = OUTBOX
    add(f'<geom type="box" pos="{ox} {oy} {OUT_H/2}" size="0.18 0.26 {OUT_H/2}" euler="0 0 {OUT_A:.4f}" '
        f'rgba="0.30 0.42 0.62 1" {nc}/>')
    for k, s in enumerate(OUT_SLOTS):
        if k == OUT_TARGET:
            continue
        add(f'<geom type="mesh" mesh="doser_plate" pos="{s[0]:.4f} {s[1]:.4f} {OUT_H}" '
            f'euler="0 0 {OUT_YAW:.4f}" rgba="0.93 0.45 0.12 1" {nc}/>')
        mp = np.array([s[0], s[1], OUT_H]) + rotz(OUT_YAW) @ MOTOR_IN_PLATE
        add(motor_geoms(mp, OUT_YAW, nc))
    # rack of printed augers (25 printed on the H2D)
    ax, ay = AUGERS
    add(f'<geom type="box" pos="{ax} {ay} 0.01" size="0.09 0.09 0.01" rgba="0.3 0.3 0.33 1" {nc}/>')
    for i in range(5):
        for j in range(5):
            add(f'<geom type="mesh" mesh="auger" pos="{ax-0.064+0.032*i} {ay-0.064+0.032*j} 0.02" '
                f'rgba="0.16 0.16 0.18 1" {nc}/>')
    # soldering station and iron, fixed (the arm brings parts to it)
    ix, iy = IRON
    add(f'<geom type="box" pos="{ix} {iy} 0.045" size="0.055 0.065 0.045" rgba="0.15 0.35 0.65 1" {nc}/>')
    add(f'<geom type="box" pos="{ix-0.03} {iy-0.066} 0.06" size="0.02 0.002 0.012" rgba="0.1 0.1 0.1 1" {nc}/>')
    add(f'<geom type="cylinder" pos="{ix+0.11} {iy-0.02} 0.06" size="0.022 0.06" rgba="0.55 0.57 0.6 1" {nc}/>')
    add(f'<geom type="cylinder" pos="{ix+0.11} {iy-0.02} 0.15" size="0.009 0.05" rgba="0.2 0.2 0.2 1" {nc}/>')

    statics = "\n    ".join(g)
    driver = (f'<geom type="cylinder" pos="0 0 {DRIVER_GRIP}" size="0.0105 {DRIVER_GRIP}" '
              f'rgba="0.15 0.35 0.85 1" {nc}/>'
              f'<geom type="cylinder" pos="0 0 {-DRIVER_SHAFT/2}" size="0.0016 {DRIVER_SHAFT/2}" '
              f'rgba="0.7 0.72 0.75 1" {nc}/>')
    screw = (f'<geom type="cylinder" pos="0 0 0.0015" size="0.0028 0.0015" rgba="0.12 0.12 0.13 1" {nc}/>'
             f'<geom type="cylinder" pos="0 0 -0.010" size="0.0015 0.010" rgba="0.12 0.12 0.13 1" {nc}/>')
    return f"""<mujoco model="piper_prototyping_cell">
  <include file="piper_tcp.xml"/>
  <statistic center="0 0 0.15" extent="1.2"/>
  <visual>
    <global offwidth="1920" offheight="1080"/>
    <quality shadowsize="4096" offsamples="8"/>
    <headlight ambient="0.42 0.42 0.42" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/>
    <map znear="0.01" zfar="20" shadowclip="1.6"/>
  </visual>
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="0.97 0.97 0.98" rgb2="0.86 0.88 0.91" width="64" height="384"/>
    <mesh name="doser_plate" file="mounting-plate-one-piece.stl" scale="0.001 0.001 0.001"/>
    <mesh name="auger" file="archimedes-auger.stl" scale="0.001 0.001 0.001"/>
  </asset>
  <worldbody>
    <light pos="0.6 -0.5 2.2" dir="-0.25 0.2 -1" directional="true" castshadow="true" diffuse="0.55 0.55 0.55"/>
    <camera name="main" mode="fixed" pos="{CAM_POS[0]} {CAM_POS[1]} {CAM_POS[2]}" xyaxes="{cam_xyaxes()}" fovy="{CAM_FOVY}"/>
    {statics}
    <body name="plate" mocap="true"><geom type="mesh" mesh="doser_plate" rgba="0.93 0.45 0.12 1" {nc}/></body>
    <body name="motor" mocap="true">{motor_geoms(np.zeros(3), 0.0, nc)}</body>
    <body name="driver" mocap="true">{driver}</body>
    <body name="screw0" mocap="true">{screw}</body>
    <body name="screw1" mocap="true">{screw}</body>
  </worldbody>
</mujoco>"""


def motor_geoms(c: np.ndarray, yaw: float, nc: str) -> str:
    """NEMA-11 placeholder: 28 x 28 mm, 32 mm long, axis along local +y, shaft out of -y."""
    R = rotz(yaw)
    out = []
    for off, size, rgba in [((0, 0, 0), (0.014, 0.0105, 0.014), "0.12 0.12 0.13 1"),
                            ((0, 0.0135, 0), (0.0142, 0.003, 0.0142), "0.62 0.64 0.67 1"),
                            ((0, -0.0135, 0), (0.0142, 0.003, 0.0142), "0.62 0.64 0.67 1")]:
        p = c + R @ np.array(off)
        out.append(f'<geom type="box" pos="{p[0]:.4f} {p[1]:.4f} {p[2]:.4f}" euler="0 0 {yaw:.4f}" '
                   f'size="{size[0]} {size[1]} {size[2]}" rgba="{rgba}" {nc}/>')
    p = c + R @ np.array([0, -0.024, 0])
    q = mat2quat(R @ np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0.0]]))
    out.append(f'<geom type="cylinder" pos="{p[0]:.4f} {p[1]:.4f} {p[2]:.4f}" '
               f'quat="{q[0]:.4f} {q[1]:.4f} {q[2]:.4f} {q[3]:.4f}" size="0.0025 0.008" '
               f'rgba="0.8 0.8 0.82 1" {nc}/>')
    return "".join(out)


def box_pose(k: int) -> tuple[np.ndarray, float]:
    th = BOX_TH[k]
    return np.array([BOX_R * math.cos(th), BOX_R * math.sin(th)]), th


def box_geoms(k: int, th: float, nc: str) -> str:
    """Lidded compartment box, long axis radial, 60 mm wide, with a tag on its lid."""
    c, _ = box_pose(k)
    lid = ["0.20 0.45 0.80 0.95", "0.85 0.30 0.25 0.95", "0.25 0.65 0.35 0.95",
           "0.55 0.35 0.75 0.95", "0.90 0.65 0.15 0.95", "0.30 0.60 0.70 0.95"][k]
    out = [f'<geom type="box" pos="{c[0]:.4f} {c[1]:.4f} 0.02" euler="0 0 {th:.4f}" '
           f'size="0.055 0.03 0.02" rgba="0.92 0.92 0.93 1" {nc}/>',
           f'<geom type="box" pos="{c[0]:.4f} {c[1]:.4f} 0.0415" euler="0 0 {th:.4f}" '
           f'size="0.056 0.031 0.0015" rgba="{lid}" {nc}/>']
    R = rotz(th)
    tc = np.array([c[0], c[1], 0.0432]) + R @ np.array([0.022, 0, 0])
    out.append(f'<geom type="box" pos="{tc[0]:.4f} {tc[1]:.4f} {tc[2]:.4f}" euler="0 0 {th:.4f}" '
               f'size="0.021 0.021 0.0003" rgba="1 1 1 1" {nc}/>')
    cell = 0.0055
    bits = tag_bits(17 + k)
    for i in range(6):
        for j in range(6):
            border = i in (0, 5) or j in (0, 5)
            if border or bits[i - 1, j - 1]:
                p = tc + R @ np.array([(i - 2.5) * cell, (j - 2.5) * cell, 0.0004])
                out.append(f'<geom type="box" pos="{p[0]:.4f} {p[1]:.4f} {p[2]:.4f}" '
                           f'euler="0 0 {th:.4f}" size="{cell/2:.5f} {cell/2:.5f} 0.0002" '
                           f'rgba="0.05 0.05 0.05 1" {nc}/>')
    return "".join(out)


# ----------------------------------------------------------------------------- arm


class Arm:
    def __init__(self, m: mujoco.MjModel, d: mujoco.MjData):
        self.m, self.d = m, d
        ids = [m.joint(f"joint{i}").id for i in range(1, 7)]
        self.qadr = np.array([m.jnt_qposadr[i] for i in ids])
        self.dadr = np.array([m.jnt_dofadr[i] for i in ids])
        self.lo, self.hi = m.jnt_range[ids, 0].copy(), m.jnt_range[ids, 1].copy()
        self.lo[1] += 0.02
        self.hi[2] -= 0.02
        self.f7 = m.jnt_qposadr[m.joint("joint7").id]
        self.f8 = m.jnt_qposadr[m.joint("joint8").id]
        self.site = m.site("tcp").id
        self.jp = np.zeros((3, m.nv))
        self.jr = np.zeros((3, m.nv))

    def set(self, q: np.ndarray, width: float | None = None) -> None:
        self.d.qpos[self.qadr] = q
        if width is not None:
            self.d.qpos[self.f7] = width / 2
            self.d.qpos[self.f8] = -width / 2

    def fk(self, q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        self.set(q)
        mujoco.mj_kinematics(self.m, self.d)
        return self.d.site_xpos[self.site].copy(), self.d.site_xmat[self.site].reshape(3, 3).copy()

    def ik(self, p: np.ndarray, R: np.ndarray, q0: np.ndarray, iters: int = 400) -> tuple[np.ndarray, float]:
        q = q0.copy()
        err = 1e9
        for _ in range(iters):
            self.set(q)
            mujoco.mj_kinematics(self.m, self.d)
            mujoco.mj_comPos(self.m, self.d)
            pc = self.d.site_xpos[self.site]
            Rc = self.d.site_xmat[self.site].reshape(3, 3)
            ep = p - pc
            er = 0.5 * sum(np.cross(Rc[:, i], R[:, i]) for i in range(3))
            err = float(np.linalg.norm(ep) + 0.1 * np.linalg.norm(er))
            if np.linalg.norm(ep) < 2e-4 and np.linalg.norm(er) < 2e-3:
                break
            mujoco.mj_jacSite(self.m, self.d, self.jp, self.jr, self.site)
            J = np.vstack([self.jp[:, self.dadr], 0.3 * self.jr[:, self.dadr]])
            e = np.r_[ep, 0.3 * er]
            dq = J.T @ np.linalg.solve(J @ J.T + 1e-4 * np.eye(6), e)
            n = np.linalg.norm(dq)
            if n > 0.15:
                dq *= 0.15 / n
            q = np.clip(q + dq, self.lo, self.hi)
        return q, err


SEEDS = [np.array([0, 1.2, -1.4, 0, 0.9, 0]), np.array([0, 0.8, -1.0, 0, 0.4, 0]),
         np.array([0, 1.6, -1.8, 0, 1.1, 0]), np.array([0, 0.5, -0.6, 0, 0.2, 0])]


def solve(arm: Arm, p: np.ndarray, R: np.ndarray, q_prev: np.ndarray) -> np.ndarray:
    """IK with the gripper's 180-degree symmetry: pick the solution nearest q_prev."""
    best, best_cost = None, 1e9
    seeds = [q_prev.copy()]
    for sd in SEEDS:
        sd = sd.copy()
        sd[0] = math.atan2(p[1], p[0])
        seeds.append(sd)
    for Rk in (R, R @ np.diag([-1, -1, 1.0])):
        for s in seeds:
            q, err = arm.ik(p, Rk, s)
            if err > 1e-3:
                continue
            cost = float(np.sum(np.abs(q - q_prev) * np.array([1, 1, 1, 0.6, 0.6, 0.3])))
            if cost < best_cost:
                best, best_cost = q, cost
    if best is None:
        raise RuntimeError(f"IK failed for {p}")
    return best


# ----------------------------------------------------------------------------- timeline


class Timeline:
    def __init__(self, arm: Arm, fps: int, objects: dict[str, tuple[np.ndarray, np.ndarray]]):
        self.arm, self.fps = arm, fps
        self.q = np.array([0, 1.3, -1.2, 0, 0.6, 0.0])   # upright "ready" pose
        self.w = 0.05
        self.obj = {k: (np.array(p, float), np.array(R, float)) for k, (p, R) in objects.items()}
        self.att: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.frames: list[dict] = []
        self.ui = {"caption": "", "step": "", "count": 7, "stock": {}, "reorder": False,
                   "scan": None, "iron": False}

    def n(self, dur: float) -> int:
        return max(1, int(round(dur * self.fps / SPEED)))

    def _emit(self) -> None:
        p, R = self.arm.fk(self.q)
        for k, (rp, rR) in self.att.items():
            self.obj[k] = (p + R @ rp, R @ rR)
        self.frames.append({"q": self.q.copy(), "w": self.w,
                            "obj": {k: (v[0].copy(), v[1].copy()) for k, v in self.obj.items()},
                            "ui": json.loads(json.dumps(self.ui))})

    def joint_to(self, q1: np.ndarray, dur: float) -> None:
        q0, n = self.q.copy(), self.n(dur)
        for i in range(1, n + 1):
            self.q = q0 + smooth(i / n) * (q1 - q0)
            self._emit()

    def go(self, p: np.ndarray, R: np.ndarray, dur: float) -> None:
        self.joint_to(solve(self.arm, p, R, self.q), dur)

    def line(self, p1: np.ndarray, R1: np.ndarray | None, dur: float) -> None:
        p0, R0 = self.arm.fk(self.q)
        R1 = R0 if R1 is None else R1
        n = self.n(dur)
        for i in range(1, n + 1):
            s = smooth(i / n)
            self.q, _ = self.arm.ik(p0 + s * (p1 - p0), slerp_R(R0, R1, s), self.q)
            self._emit()

    def grip(self, w: float, dur: float = 0.4) -> None:
        w0, n = self.w, self.n(dur)
        for i in range(1, n + 1):
            self.w = w0 + smooth(i / n) * (w - w0)
            self._emit()

    def hold(self, dur: float) -> None:
        for _ in range(self.n(dur)):
            self._emit()

    def attach(self, name: str) -> None:
        p, R = self.arm.fk(self.q)
        op, oR = self.obj[name]
        self.att[name] = (R.T @ (op - p), R.T @ oR)

    def detach(self, name: str, pose: tuple[np.ndarray, np.ndarray] | None = None) -> None:
        self.att.pop(name)
        if pose is not None:
            self.obj[name] = (np.array(pose[0], float), np.array(pose[1], float))

    def wrist_turn(self, angle: float, dz: float, dur: float, carry: str | None = None) -> None:
        """Turn joint 6 while sinking dz (driving a screw)."""
        q0, n = self.q.copy(), self.n(dur)
        p0, _ = self.arm.fk(q0)
        for i in range(1, n + 1):
            s = i / n
            q = q0.copy()
            q[5] = q0[5] + angle * s
            p, R = self.arm.fk(q)
            q, _ = self.arm.ik(p0 + np.array([0, 0, -dz * s]), R, q)
            self.q = q
            self._emit()


def at(p: np.ndarray, z: float) -> np.ndarray:
    return np.array([p[0], p[1], z])


def plan(arm: Arm, fps: int) -> Timeline:
    Rp_tray = rotz(math.pi / 2)
    plate0 = np.array([TRAY[0] - 0.08, TRAY[1], TRAY_H])
    motor0 = np.array([MOTOR_BIN[0] - 0.045, MOTOR_BIN[1], 0.012 + 0.014])
    driver0 = np.array([HOLSTER[0], HOLSTER[1], HOLSTER_H]) + rotz(0.6) @ np.array([0, -0.06, 0])
    sc = [np.array([PRESENTER[0] - 0.03 + 0.012 * k, PRESENTER[1], PRESENTER_H + 0.0005]) for k in (4, 5)]
    tl = Timeline(arm, fps, {
        "plate": (plate0, Rp_tray), "motor": (motor0, np.eye(3)), "driver": (driver0, np.eye(3)),
        "screw0": (sc[0], np.eye(3)), "screw1": (sc[1], np.eye(3))})
    tl.ui["stock"] = {"Printed plates (tray)": [2, 0], "NEMA-11 steppers": [4, 2],
                      "M3 x 20 SHCS": [23, 20], "M3 nylon locknuts": [61, 30]}
    up = np.array([0, 0, 1.0])
    R_fix = np.eye(3)                                   # plate yaw on the fixture
    plate_fix = np.array([FIXTURE[0], FIXTURE[1], FIXTURE_H])
    q_home = tl.q.copy()

    def step(i, text):
        tl.ui["step"] = f"{i}/7"
        tl.ui["caption"] = text

    tl.hold(0.8)
    # 1. plate: tray -> fixture, gripped by its motor tab
    step(1, "Print tray \u2192 fixture: a printed mounting plate, gripped by its 6 mm motor tab")
    g = plate0 + Rp_tray @ TAB_GRASP
    yaw = math.atan2((Rp_tray @ [0, 1, 0])[1], (Rp_tray @ [0, 1, 0])[0])
    tl.grip(0.03, 0.3)
    tl.go(at(g, Z_SAFE), topdown(yaw), 1.8)
    tl.line(g, None, 0.6)
    tl.grip(0.0055, 0.4)
    tl.attach("plate")
    tl.ui["stock"]["Printed plates (tray)"][0] = 1
    tl.line(at(g, Z_SAFE), None, 0.6)
    g2 = plate_fix + R_fix @ TAB_GRASP
    yaw2 = math.atan2((R_fix @ [0, 1, 0])[1], (R_fix @ [0, 1, 0])[0])
    tl.go(at(g2, Z_SAFE), topdown(yaw2), 1.8)
    tl.line(g2 + 0.002 * up, None, 0.6)
    tl.grip(0.03, 0.35)
    tl.detach("plate", (plate_fix, R_fix))
    tl.line(at(g2, Z_SAFE), None, 0.5)
    # 2. NEMA-11 from its bin onto the tab
    step(2, "Motor bin \u2192 plate: a NEMA-11 stepper, slid onto its tab")
    mg = motor0 + np.array([0, 0, 0.008])
    tl.grip(0.045, 0.2)
    tl.go(at(mg, Z_SAFE), topdown(0.0), 1.8)
    tl.line(mg, None, 0.6)
    tl.grip(0.028, 0.3)
    tl.attach("motor")
    tl.ui["stock"]["NEMA-11 steppers"][0] = 3
    tl.line(at(mg, Z_SAFE), None, 0.5)
    m_fix = plate_fix + R_fix @ MOTOR_IN_PLATE
    tl.go(at(m_fix + np.array([0, 0.03, 0]), Z_SAFE), topdown(0.0), 1.8)
    tl.line(m_fix + np.array([0, 0.03, 0.008]), None, 0.6)
    tl.line(m_fix + np.array([0, 0.0, 0.008]), None, 0.6)
    tl.grip(0.045, 0.3)
    tl.detach("motor", (m_fix, R_fix))
    tl.line(at(m_fix, Z_SAFE), None, 0.5)
    # 3. tool change
    step(3, "Holster \u2192 gripper: a stubby 2.5 mm hex driver (M3 socket heads)")
    dg = driver0 + np.array([0, 0, DRIVER_GRIP])
    tl.grip(0.04, 0.2)
    tl.go(at(dg, Z_SAFE), topdown(0.6), 1.9)
    tl.line(dg, None, 0.7)
    tl.grip(0.021, 0.3)
    tl.attach("driver")
    tl.line(at(dg, Z_SAFE), None, 0.7)
    # 4. screws from the presenter
    step(4, "Screw presenter \u2192 plate: drive M3 x 20 screws (2 of 4 shown)")
    tip = DRIVER_GRIP + DRIVER_SHAFT     # driver tip below the grip point
    for k in range(2):
        s0 = sc[k]
        tl.go(at(s0, Z_SAFE), topdown(0.0), 1.5 if k == 0 else 1.2)
        tl.line(s0 + (tip + 0.003) * up, None, 0.5)
        tl.attach(f"screw{k}")
        tl.line(at(s0, Z_SAFE), None, 0.4)
        h = plate_fix + R_fix @ SCREW_HOLES[k] + np.array([0, 0, 0.020])
        tl.go(at(h, Z_SAFE), topdown(0.0), 1.2)
        tl.line(h + (tip + 0.003) * up, None, 0.5)
        tl.wrist_turn(math.pi if tl.q[5] < 0 else -math.pi, 0.018, 1.2)
        tl.detach(f"screw{k}")
        tl.ui["stock"]["M3 x 20 SHCS"][0] -= 2
        tl.line(at(h, Z_SAFE), None, 0.4)
    # 5. driver back
    step(5, "Driver back in its holster; the screws come off the stock count")
    tl.go(at(dg, Z_SAFE), topdown(0.6), 1.7)
    tl.line(dg, None, 0.7)
    tl.grip(0.04, 0.3)
    tl.detach("driver", (driver0, np.eye(3)))
    tl.line(at(dg, Z_SAFE), None, 0.5)
    # 6. sub-assembly to the outbox, carried by the motor (the tab is now beside it)
    step(6, "Fixture \u2192 outbox: sub-assembly done, carried by its motor")
    mg2 = m_fix + np.array([0, 0, 0.008])
    tl.grip(0.045, 0.2)
    tl.go(at(mg2, Z_SAFE), topdown(0.0), 1.6)
    tl.line(mg2, None, 0.6)
    tl.grip(0.028, 0.3)
    for k in ("plate", "motor", "screw0", "screw1"):
        tl.attach(k)
    tl.line(at(mg2, Z_SAFE), None, 0.6)
    slot = OUT_SLOTS[OUT_TARGET]
    R_out = rotz(OUT_YAW)
    m_out = np.array([slot[0], slot[1], OUT_H]) + R_out @ MOTOR_IN_PLATE + np.array([0, 0, 0.008])
    tl.go(at(m_out, Z_SAFE), topdown(OUT_YAW), 2.6)
    tl.line(m_out + 0.002 * up, None, 0.6)
    tl.grip(0.045, 0.3)
    for k in ("plate", "motor", "screw0", "screw1"):
        tl.detach(k)
    tl.ui["count"] = 8
    tl.line(at(m_out, Z_SAFE), None, 0.5)
    # 7. inventory scan of the tagged boxes
    step(7, "Wrist camera reads each box's tag; a count below its reorder point becomes a draft order")
    for k in range(len(BOX_TH) - 1, -1, -1):
        th = BOX_TH[k]
        top = np.array([SCAN_R * math.cos(th), SCAN_R * math.sin(th), Z_SAFE - 0.005])
        tl.go(top, topdown(th + math.pi / 2), 0.9 if k < len(BOX_TH) - 1 else 1.6)
        tl.ui["scan"] = k
        if k == 1:
            tl.ui["reorder"] = True
        tl.hold(0.45)
        tl.ui["scan"] = None
    tl.joint_to(q_home, 1.8)
    tl.hold(2.8)
    return tl


# ----------------------------------------------------------------------------- render

# station label -> (3D anchor, pixel offset at 540 p, text anchor)
LABELS = {
    "Print tray (plates in)": ((TRAY[0] - 0.08, TRAY[1] - 0.07, 0.01), (-40, 44), "rm"),
    "NEMA-11 bin": ((MOTOR_BIN[0] - 0.06, MOTOR_BIN[1], 0.03), (-30, 36), "rm"),
    "Tool holsters": ((HOLSTER[0], HOLSTER[1] - 0.04, 0.08), (-50, 24), "rm"),
    "Fixture": ((FIXTURE[0] + 0.07, FIXTURE[1] - 0.09, 0.012), (40, 26), "lm"),
    "Screw presenter": ((PRESENTER[0] + 0.04, PRESENTER[1] - 0.01, 0.02), (48, 8), "lm"),
    "Tagged part boxes": ((BOX_R * math.cos(BOX_TH[1]), BOX_R * math.sin(BOX_TH[1]), 0.045), (-20, -70), "md"),
    "Soldering station (fixed)": ((IRON[0], IRON[1], 0.09), (10, -62), "md"),
    "25 printed augers": ((AUGERS[0] + 0.0, AUGERS[1] - 0.09, 0.27), (-40, -30), "rm"),
}


class Painter:
    def __init__(self, W: int, H: int, m: mujoco.MjModel, d: mujoco.MjData):
        self.W, self.H = W, H
        cam = m.camera("main").id
        mujoco.mj_forward(m, d)
        self.cp = d.cam_xpos[cam].copy()
        self.cR = d.cam_xmat[cam].reshape(3, 3).copy()
        self.f = (H / 2) / math.tan(math.radians(m.cam_fovy[cam]) / 2)
        s = H / 540
        self.ft = ImageFont.truetype(FONT, int(13 * s))
        self.fc = ImageFont.truetype(FONT, int(17 * s))
        self.fb = ImageFont.truetype(FONT_B, int(17 * s))
        self.fs = ImageFont.truetype(FONT, int(12 * s))
        self.s = s

    def px(self, p) -> tuple[float, float]:
        pc = self.cR.T @ (np.asarray(p, float) - self.cp)
        return self.W / 2 + self.f * pc[0] / -pc[2], self.H / 2 - self.f * pc[1] / -pc[2]

    def chip(self, dr, xy, text, font, fill=(255, 255, 255, 215), ink=(25, 28, 33), pad=4, anchor="la"):
        bb = dr.multiline_textbbox(xy, text, font=font, anchor=anchor, spacing=2)
        dr.rounded_rectangle((bb[0] - pad, bb[1] - pad, bb[2] + pad, bb[3] + pad), radius=4, fill=fill)
        dr.multiline_text(xy, text, font=font, fill=ink, anchor=anchor, spacing=2)
        return bb

    def paint(self, img: Image.Image, ui: dict) -> Image.Image:
        s = self.s
        im = img.convert("RGBA")
        lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
        dr = ImageDraw.Draw(lay)
        for name, (p, (ox, oy), anc) in LABELS.items():
            x, y = self.px(p)
            tx, ty = x + ox * s, y + oy * s
            dr.line((x, y, tx, ty), fill=(40, 45, 55, 200), width=max(1, int(s)))
            dr.ellipse((x - 2.5 * s, y - 2.5 * s, x + 2.5 * s, y + 2.5 * s), fill=(40, 45, 55, 230))
            self.chip(dr, (tx, ty), name, self.ft, anchor=anc)
        # ring legend
        lx, ly = 14 * s, 72 * s
        dr.rounded_rectangle((lx - 4 * s, ly - 4 * s, lx + 236 * s, ly + 40 * s), radius=4,
                             fill=(255, 255, 255, 215))
        for i, (col, txt) in enumerate([((64, 128, 230), "flange reach, 626 mm"),
                                        ((51, 166, 89), "top-down picks, r \u2264 ~0.4 m, z \u2264 11 cm")]):
            yy = ly + 8 * s + i * 18 * s
            for k in range(3):
                dr.line((lx + k * 9 * s, yy, lx + k * 9 * s + 5 * s, yy), fill=col, width=max(2, int(2 * s)))
            dr.text((lx + 30 * s, yy), txt, font=self.fs, fill=(25, 28, 33), anchor="lm")
        # outbox count
        ox_, oy_ = self.px((OUTBOX[0], OUTBOX[1], 0.07))
        self.chip(dr, (ox_ - 10 * s, oy_ - 18 * s), f"Outbox: {ui['count']} / 25 done", self.fb,
                  fill=(30, 90, 160, 225), ink=(255, 255, 255), anchor="rm")
        # scan highlight
        if ui["scan"] is not None:
            c, th = box_pose(ui["scan"])
            t = np.r_[c, 0.043] + rotz(th) @ np.array([0.022, 0, 0])
            x, y = self.px(t)
            r = 13 * s
            dr.rectangle((x - r, y - r * 0.8, x + r, y + r * 0.8), outline=(0, 200, 90, 255), width=max(2, int(2 * s)))
            nm = BOX_NAMES[ui["scan"]].replace("\n", " ")
            self.chip(dr, (x, y - r - 6 * s), f"tag read: {nm}", self.ft, fill=(0, 140, 70, 230),
                      ink=(255, 255, 255), anchor="md")
        # title
        self.chip(dr, (14 * s, 12 * s), "PiPER prototyping cell: concept animation (MuJoCo, kinematic)",
                  self.fb, fill=(20, 24, 30, 215), ink=(255, 255, 255))
        self.chip(dr, (14 * s, 40 * s), f"Job: powder doser 8 of 25   ·   step {ui['step'] or '0/7'}",
                  self.fc, fill=(255, 255, 255, 220))
        # stock panel
        lines = ["Stock (bin counts)"]
        x0, y0 = self.W - 14 * s, 12 * s
        rows = []
        for k, (have, at) in ui["stock"].items():
            rows.append((f"{k}: {have}  (reorder at {at})", have <= at))
        bbw = max(dr.textlength(r[0], font=self.ft) for r in rows + [(lines[0], 0)])
        h = (len(rows) + 1) * 17 * s + 10 * s
        dr.rounded_rectangle((x0 - bbw - 12 * s, y0, x0, y0 + h), radius=5, fill=(255, 255, 255, 225))
        dr.text((x0 - bbw - 6 * s, y0 + 5 * s), lines[0], font=self.ft, fill=(90, 95, 105))
        for i, (t, low) in enumerate(rows):
            dr.text((x0 - bbw - 6 * s, y0 + 5 * s + 17 * s * (i + 1)), t, font=self.ft,
                    fill=(200, 40, 30) if low else (25, 28, 33))
        if ui["reorder"]:
            card = ("Reorder draft, for a person to submit\n"
                    "M3 x 20 SHCS: 19 left, reorder point 20\n"
                    "17 dosers to go x 4 each = 68 needed\n"
                    "Line drafted from the BOM's part, link, price")
            self.chip(dr, (x0, y0 + h + 12 * s), card, self.fs, fill=(255, 244, 214, 240),
                      ink=(90, 50, 0), pad=6, anchor="ra")
        # caption
        cap = ui["caption"]
        if cap:
            bb = dr.textbbox((0, 0), cap, font=self.fc)
            w = bb[2] - bb[0]
            y = self.H - 30 * s
            dr.rounded_rectangle((self.W / 2 - w / 2 - 12 * s, y - 14 * s, self.W / 2 + w / 2 + 12 * s,
                                  y + 14 * s), radius=6, fill=(20, 24, 30, 220))
            dr.text((self.W / 2, y), cap, font=self.fc, fill=(255, 255, 255), anchor="mm")
        return Image.alpha_composite(im, lay).convert("RGB")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="station_concept.gif")
    ap.add_argument("--fps", type=int, default=10)
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=540)
    ap.add_argument("--preview", default="", help="comma-separated frame numbers to save as PNGs")
    ap.add_argument("--lossy", type=int, default=40, help="gifsicle --lossy level (0 = off)")
    a = ap.parse_args()

    model_dir = fetch_assets()
    scene_xml(model_dir)
    (model_dir / "cell.xml").write_text(scene_xml(model_dir))
    m = mujoco.MjModel.from_xml_path(str(model_dir / "cell.xml"))
    d = mujoco.MjData(m)
    arm = Arm(m, d)
    tl = plan(arm, a.fps)
    print(f"{len(tl.frames)} frames, {len(tl.frames) / a.fps:.1f} s")

    r = mujoco.Renderer(m, a.height, a.width)
    painter = Painter(a.width, a.height, m, d)
    mocap = {k: m.body_mocapid[m.body(k).id] for k in ("plate", "motor", "driver", "screw0", "screw1")}
    want = [int(x) for x in a.preview.split(",") if x] or range(len(tl.frames))
    frames = []
    for i in want:
        fr = tl.frames[min(i, len(tl.frames) - 1)]
        arm.set(fr["q"], fr["w"])
        for k, (p, R) in fr["obj"].items():
            d.mocap_pos[mocap[k]] = p
            d.mocap_quat[mocap[k]] = mat2quat(R)
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera="main")
        img = painter.paint(Image.fromarray(r.render()), fr["ui"])
        if a.preview:
            out = pathlib.Path(a.out).with_name(f"preview_{i:04d}.png")
            img.save(out)
            print("wrote", out)
        else:
            frames.append(img)
            if i % 50 == 0:
                print("frame", i, flush=True)
    if a.preview:
        return
    # one palette for every frame keeps flat areas identical between frames, so gifsicle can
    # store only what moved
    sample = Image.new("RGB", (a.width, a.height * 6))
    for k, i in enumerate(np.linspace(0, len(frames) - 1, 6).astype(int)):
        sample.paste(frames[i], (0, a.height * k))
    pal = sample.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    raw = pathlib.Path(a.out).with_suffix(".raw.gif")
    q[0].save(raw, save_all=True, append_images=q[1:], duration=int(1000 / a.fps), loop=0)
    if shutil.which("gifsicle"):
        cmd = ["gifsicle", "-O3", "--no-comments", str(raw), "-o", a.out]
        if a.lossy:
            cmd.insert(2, f"--lossy={a.lossy}")
        subprocess.run(cmd, check=True)
        raw.unlink()
    else:
        raw.rename(a.out)
    print("wrote", a.out, f"{os.path.getsize(a.out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
