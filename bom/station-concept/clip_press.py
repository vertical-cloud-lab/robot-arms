#!/usr/bin/env python3
"""The motor clip's snap-fit in MuJoCo, with its legs free to flex (#94).

In the station's animation the clip's snap is a weld. Here each leg is a rigid bar on a sprung hinge
at its root, as stiff as the real 14 x 1.2 mm cantilever where its barb touches the wall. The barbs
(sloped underneath, flat on top, a 0.15 mm radius at the tip), the tongue, and the wall's top with its
slot lead-in, channels, grooves and 45-degree lead-ins are the CAD's numbers from animate_station.py.
Five tests, each on the clip alone:

1. Press: a stiff position servo drives the clip down onto the wall at 10 mm/s, and logs the force
   against height. It's run for PETG and PLA and for friction 0.2 to 0.5, and checked against the
   wedge formula.
2. Pull: the servo pulls the seated clip straight up until it lets go or pulls 60 N, with friction
   and without; and a steady pull, held, where friction is low enough for the barbs to creep out.
3. Gear load: the clip is a free body on the wall, the motor pitches about its back end on its rails,
   and the pinion carries the gear's worst load (10 N up, 3.6 N away from the gear) with the doser
   tilted 30 degrees, motor end down, as in the stability check.
4. Let go off-centre: the arm lets go of the clip 1 mm over the wall's top, off toward the motor, the
   pinion or a leg, or toward a leg and one end at once, and it is free to slide (but not to turn).
   Then the closed fingertips come down on its tab and press it home. With and without the lead-ins,
   and for different friction between the fingertips and the tab.
5. Tilt, motor idle: the free clip on the tilted wall with nothing pushing on it, with the legs'
   channels open at the back (the first design) and closed 1 mm short of it (now).

    MUJOCO_GL=egl python clip_press.py              # writes dfa/clip_press.{gif,json} and dfa/clip_checks.png
    MUJOCO_GL=egl python clip_press.py --quick      # numbers only
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import animate_station as st  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "dfa"

W = st.WALL
X0, X1, Y0, Y1, Z1 = W["x0"], W["x1"], W["y0"], W["y1"], W["z1"]
BX, R = st.BORE[0], st.SLOT_W / 2
CH, (G0, G1, GD), LB = st.CHANNEL, st.GROOVE, st.LEG_BOT
T, BARB, BAR = st.CLIP_T, st.CLIP_BARB, st.CLIP_BAR
BARB_H = st.CLIP_PARTS["barb_o"][5] - st.CLIP_PARTS["barb_o"][4]     # 1.5 mm, the flat catch on top
BARB_RISE = st.BARB_RISE                                              # 0.8 mm, its sloped underside
YC, HY = (Y0 + Y1) / 2, (Y1 - Y0) / 2
LY0, LY1 = Y0 - YC, st.LEG_Y1 - YC       # the legs' ends from the clip's origin: they stop 1.1 mm short
LEG_W = LY1 - LY0                        # of the wall's back face, where the channels now end
LEG_X = X0 + 0.0001 + T / 2              # the outer leg's centre line; the inner leg mirrors it about BX
LEG_L = Z1 - LB                          # 14 mm
A_CONTACT = LEG_L - (BARB_RISE + BARB_H) / 2   # root to the middle of the barb's working faces, 12.85 mm
SPREAD = BARB - (CH - T - 0.0001)        # how far each barb has to move out to clear the wall, 0.6 mm
THETA = math.atan2(BARB_RISE, BARB)      # the barb's underside, 48.8 degrees from horizontal
TIP_R = 0.00015                          # the barb tip's radius
DENSITY = 1270.0                         # PETG, kg/m3
MATERIALS = {"PETG": 2.0e9, "PLA": 3.5e9}    # Young's modulus, Pa
MU = 0.35                                # printed plastic on printed plastic; swept 0.2 to 0.5 below
MUS = (0.2, 0.35, 0.5)
LIFT0 = 0.016                            # where the press starts: barbs 2 mm over the wall's top
V_PRESS, V_PULL = 0.010, 0.005           # m/s
PRESS_TO = -0.0001                       # the servo's last target: 0.1 mm into the seated cap
PULL_MAX = 60.0                          # N
PRESS_MAX = 20.0                         # N: the most the servo pushes, more than the arm's 1.5 kg payload
LET_GO = st.CLIP_REST + 0.001            # where the arm lets go of the clip: its barbs 1 mm over the chamfers
MU_TIP = 0.35                            # the fingertips' ends on the tab: hard and smooth, printed or metal
OFF = {"toward the motor": (0.0, 0.0006), "toward the pinion": (0.0, -0.0005), "sideways": (0.0006, 0.0)}
SEATED = 0.0001                          # went on: under this height the barbs have snapped in (at 0.19 mm)
KP, KV = 2.0e4, 25.0                     # the press servo: 0.25 mm of lag at 5 N
DT = 1.0e-5
TILT = math.radians(30)

WALL_RGBA, CLIP_RGBA, MOTOR_RGBA = "0.93 0.45 0.12 1", st.CLIP_RGBA, "0.16 0.16 0.17 1"
FINGER_RGBA = "0.42 0.44 0.48 1"
BEHIND_RGBA = "0.98 0.78 0.62 1"         # the channels' closed ends (drawn in the side views only)
BG = (246, 247, 249)
INK, MUTED, GRID = (25, 25, 25), (102, 102, 102), (226, 228, 232)
BLUE, ORANGE = (37, 125, 224), (244, 114, 48)


# ----------------------------------------------------------------------------- geometry


def mirror(b, about=BX):
    """A box (x0, x1, y0, y1, z0, z1) mirrored in x about the wall's middle."""
    return (2 * about - b[1], 2 * about - b[0]) + tuple(b[2:])


def wall_boxes() -> list[tuple]:
    """The slotted wall's top 22 mm below the grooves' tops, with its channels and grooves, as contact
    boxes (plate frame). Above the grooves, the wall beside the slot is a mesh (wall_top_outline)."""
    zb = Z1 - 0.022
    left = [(X0 + CH + GD, BX - R, Y0, Y1, G0, G1),             # behind the groove
            (X0 + CH, BX - R, Y0, Y1, LB - 0.0003, G0),         # below the groove
            (X0, BX - R, Y0, Y1, zb, LB - 0.0003)]              # below the channel
    return left + [mirror(b) for b in left]


def groove_end(s: int = 1) -> tuple:
    """Where each groove stops, 1 mm short of the wall's back face, as a box (plate frame)."""
    b = (X0 + CH, X0 + CH + GD, st.CHANNEL_END, Y1, G0, G1)
    return b if s > 0 else mirror(b)


def closed_end_outline(lead: bool) -> list[tuple[float, float]]:
    """A channel's closed end (y, z), with or without its 45-degree lead-in across the top."""
    ce, zb, L = st.CHANNEL_END, LB - 0.0003, st.CHANNEL_LEAD if lead else 0.0
    if not lead:
        return [(ce, zb), (Y1, zb), (Y1, Z1), (ce, Z1)]
    z_back = min(Z1, Z1 - L + (Y1 - ce))
    pts = [(ce, zb), (Y1, zb), (Y1, z_back)] + ([(ce + L, Z1)] if ce + L < Y1 - 1e-9 else []) + [(ce, Z1 - L)]
    return pts


def tongue_outline(lead: bool) -> list[tuple[float, float]]:
    """The tongue (y, z) in the clip's frame, with or without the lead-in on its lower front edge."""
    _, _, y0, y1, z0, z1 = st.CLIP_BOXES["tongue"]
    L = st.TONGUE_LEAD if lead else 0.0
    return [(y0 + L, z0), (y1, z0), (y1, z1), (y0, z1)] + ([(y0, z0 + L)] if lead else [(y0, z0)])


def wall_top_outline(s: int = 1, lead: bool = True) -> list[tuple[float, float]]:
    """The wall beside the slot above the groove (x, z), at the channel floor: the slot's lead-in, 2 mm
    a side and 4 mm deep, and with the lead-ins, the 45-degree chamfer along its top edge over the
    channel. It runs through the wall, and is a contact shape as well as drawn."""
    dx, dz = st.SLOT_LEAD
    c = st.WALL_TOP_LEAD if lead else 0.0
    pts = [(X0 + CH, G1), (BX - R, G1), (BX - R, Z1 - dz), (BX - R - dx, Z1)]
    pts += [(X0 + CH + c, Z1), (X0 + CH, Z1 - c)] if c else [(X0 + CH, Z1)]
    return [(x if s > 0 else 2 * BX - x, z) for x, z in pts]


def plug_outline() -> list[tuple[float, float]]:
    """The clip's plug in the lead-in, 0.2 mm in from it, in the clip's frame (x, z)."""
    w, (dx, dz) = R - 0.0002, st.SLOT_LEAD
    return [(-w, -dz), (w, -dz), (w + dx, 0.0001), (-w - dx, 0.0001)]


def tab_outline() -> list[tuple[float, float]]:
    """The grip tab with its 1 mm chamfers, in the clip's frame (x, z)."""
    z0, z1 = BAR, BAR + st.TAB_H
    return [(-0.004, z0), (0.004, z0), (0.004, z1 - 0.001), (0.003, z1), (-0.003, z1), (-0.004, z1 - 0.001)]


def barb_outline(s: int = 1, n_arc: int = 6) -> list[tuple[float, float]]:
    """The barb's outline (x, z) in its leg's frame (origin at the leg's root, on its centre line):
    the slope underneath, the rounded tip and the flat catch on top. It reaches 0.05 mm into the leg
    so the two overlap. As one convex shape, the wall's corner rolls over its tip without catching
    on a seam. s = -1 mirrors it."""
    sn, cs = math.sin(THETA), math.cos(THETA)
    tan_len = TIP_R * (1 - sn) / cs                      # tip corner to each tangent point
    xt, zt = T / 2 + BARB, -LEG_L + BARB_RISE            # the sharp tip's lower corner
    c = (xt - TIP_R, zt + tan_len)                       # the fillet's centre
    a0 = -(math.pi / 2 - THETA)
    arc = [(c[0] + TIP_R * math.cos(a), c[1] + TIP_R * math.sin(a)) for a in np.linspace(a0, 0.0, n_arc + 1)]
    pts = ([(T / 2 - 0.00005, -LEG_L), (T / 2, -LEG_L)] + arc
           + [(xt, -LEG_L + BARB_H), (T / 2 - 0.00005, -LEG_L + BARB_H)])
    return [(s * x, z) for x, z in pts]


def prism(outline, y0: float, y1: float) -> str:
    return " ".join(f"{x:.7f} {y:.7f} {z:.7f}" for y in (y0, y1) for x, z in outline)


def prism_x(outline, x0: float, x1: float) -> str:
    """An outline in (y, z), from x0 to x1."""
    return " ".join(f"{x:.7f} {y:.7f} {z:.7f}" for x in (x0, x1) for y, z in outline)


def leg_hinge(E: float) -> float:
    """Hinge stiffness (N m/rad) that gives a rigid leg the cantilever's stiffness at the barb:
    a push F at A_CONTACT below the root moves it F a^3 / 3EI, so k = 3EI / a."""
    return 3 * E * (LEG_W * T ** 3 / 12) / A_CONTACT


def box_geom(b, name: str, cls: str, rgba: str, origin=np.zeros(3), extra: str = "") -> str:
    x0, x1, y0, y1, z0, z1 = b
    c = np.array([(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2]) - origin
    return (f'<geom name="{name}" class="{cls}" type="box" pos="{c[0]:.6f} {c[1]:.6f} {c[2]:.6f}" '
            f'size="{(x1 - x0) / 2:.6f} {(y1 - y0) / 2:.6f} {(z1 - z0) / 2:.6f}" rgba="{rgba}" {extra}/>')


def leg_xml(side: str, E: float, damping_ratio: float = 0.3) -> str:
    """A leg as a body hinged at its root, in the clip's frame: a box, and its barb as a convex prism."""
    s = 1 if side == "o" else -1                        # +1: the outer leg, its barb pointing +x
    k = leg_hinge(E)
    m_leg = DENSITY * T * LEG_W * LEG_L
    damp = damping_ratio * 2 * math.sqrt(k * m_leg * LEG_L ** 2 / 3)
    leg = box_geom((-T / 2, T / 2, LY0, LY1, -LEG_L, 0.0), f"leg_{side}", "clip", CLIP_RGBA)
    barb = f'<geom name="barb_{side}" class="clip" type="mesh" mesh="barb_{side}" rgba="{CLIP_RGBA}"/>'
    return (f'<body name="leg_{side}" pos="{s * (LEG_X - BX):.6f} 0 0">'
            f'<joint name="hinge_{side}" type="hinge" axis="0 1 0" stiffness="{k:.6f}" damping="{damp:.3e}"/>'
            + leg + barb + "</body>")


def model_xml(E: float, mu: float, free: bool = False, lift: float = LIFT0, motor: str = "",
              tilt: float = 0.0, closed: bool = True, lead: bool = True, finger: bool = False,
              mu_tip: float = MU_TIP) -> str:
    """The wall's top (fixed) and the clip: on a slide joint driven by a position servo for the press
    and the pull, or free. motor: "" none, "fixed" its top front under the tongue, "hinged" the whole
    motor, free to pitch about its back end on its rails. The tilt turns gravity, motor end down.
    Collision-only boxes are in geom group 3 and drawn-only shapes in group 0 with no contacts.
    closed: the channels' closed ends (drawn in group 4, for the side views); lead: the 45-degree
    lead-ins on the closed ends, along the wall's top edges and on the tongue. finger: the clip is free
    to slide in x, y and z but not to turn, and the servo drives a fingertip (the closed fingers' ends)
    down onto its tab, with friction mu_tip between them."""
    walls = [box_geom(b, f"wall{i}", "wall", WALL_RGBA) for i, b in enumerate(wall_boxes())]
    walls += [f'<geom name="top_{k}" class="wall" type="mesh" mesh="walltop_{k}" rgba="{WALL_RGBA}"/>' for k in "lr"]
    if closed:
        walls += [f'<geom name="end_{k}" class="wall" type="mesh" mesh="end_{k}" rgba="{BEHIND_RGBA}" group="4"/>'
                  for k in "lr"]
        walls += [box_geom(groove_end(s), f"gend_{k}", "wall", BEHIND_RGBA, extra='group="4"')
                  for s, k in ((1, "l"), (-1, "r"))]
    if free:
        joint = '<freejoint name="clip"/>'
    else:
        joint = '<joint name="z" type="slide" axis="0 0 1"/>' + (
            '<joint name="x" type="slide" axis="1 0 0" damping="2"/><joint name="y" type="slide" axis="0 1 0" '
            'damping="2"/>' if finger else "")
    o = st.CLIP_ORIGIN
    body = (box_geom(st.CLIP_PARTS["cap"], "cap", "clip", CLIP_RGBA, origin=o)
            + f'<geom name="tongue" class="clip" type="mesh" mesh="tongue" rgba="{CLIP_RGBA}"/>'
            + box_geom(st.CLIP_PARTS["tab"], "tab", "clip", CLIP_RGBA, origin=o, extra='group="3"')
            + f'<geom class="vis" type="mesh" mesh="tab" rgba="{CLIP_RGBA}"/>'
            + f'<geom class="vis" type="mesh" mesh="plug" rgba="{CLIP_RGBA}"/>')
    tip = pair = ""
    if finger:   # the closed fingers' ends, 8 x 10 mm, their underside 0.5 mm over the tab's top
        zf = Z1 + lift + BAR + st.TAB_H + 0.0005 + 0.002
        tip = (f'<body name="finger" pos="{BX:.6f} {YC:.6f} {zf:.6f}" gravcomp="1">'
               f'<joint name="pz" type="slide" axis="0 0 1"/><geom name="finger" type="box" size="0.004 0.005 0.002" '
               f'mass="0.02" contype="0" conaffinity="0" rgba="{FINGER_RGBA}"/></body>')
        pair = (f'<contact><pair geom1="finger" geom2="tab" condim="3" friction="{mu_tip} {mu_tip} 0.005 0.0001 '
                f'0.0001" solref="0.00002 1" solimp="0.95 0.99 0.0001"/></contact>')
    act = "" if free else (f'<actuator><position name="press" joint="{"pz" if finger else "z"}" kp="{KP}" kv="{KV}" '
                           f'ctrlrange="-0.03 0.03" forcelimited="true" forcerange="{-PRESS_MAX} {PULL_MAX + 1}"/>'
                           f'</actuator>')
    x0t, x1t = st.CLIP_BOXES["tongue"][:2]
    ends = (X0, X0 + CH)
    grav = f"0 {9.81 * math.sin(tilt):.5f} {-9.81 * math.cos(tilt):.5f}"
    y0m = Y1 + 0.00005                     # the motor's front face, just behind the wall's back face
    mw, ml = st.MOTOR_W, st.MOTOR_L
    if motor == "hinged":
        mot = (f'<body name="motor" pos="{BX:.6f} {y0m + ml:.6f} {st.RAIL_TOP:.6f}">'
               f'<joint name="pitch" type="hinge" axis="1 0 0" damping="0.0005"/>'
               f'<geom name="motor" type="box" contype="1" conaffinity="1" mass="{st.MOTOR_MASS}" '
               f'pos="0 {-ml / 2:.6f} {mw / 2:.6f}" size="{mw / 2:.6f} {ml / 2:.6f} {mw / 2:.6f}" '
               f'rgba="{MOTOR_RGBA}"/></body>'
               + box_geom((BX - 0.010, BX + 0.010, y0m + 0.001, y0m + ml - 0.002, st.RAIL_TOP - 0.002,
                           st.RAIL_TOP), "rails", "wall", WALL_RGBA))
    elif motor == "fixed":
        mot = box_geom((st.M_X0, st.M_X1, y0m, y0m + ml, st.RAIL_TOP, st.M_TOP), "motor", "wall", MOTOR_RGBA)
    else:
        mot = ""
    if motor != "hinged":   # drawn only: the boss in the slot and the shaft, cut at the wall's front face
        b = st.BORE
        mot += (f'<geom class="vis" type="cylinder" size="{st.BOSS_R:.4f} 0.00075" pos="{b[0]:.5f} {Y1 - 0.00075:.5f} '
                f'{b[1]:.5f}" quat="0.7071068 0.7071068 0 0" rgba="0.70 0.71 0.74 1"/>'
                f'<geom class="vis" type="cylinder" size="0.0025 {(Y1 - Y0) / 2:.5f}" pos="{b[0]:.5f} {YC:.5f} '
                f'{b[1]:.5f}" quat="0.7071068 0.7071068 0 0" rgba="0.80 0.81 0.83 1"/>')
        if motor == "":
            mot += box_geom((st.M_X0, st.M_X1, y0m, y0m + ml, st.RAIL_TOP, st.M_TOP), "motor_vis", "vis", MOTOR_RGBA)
    return f"""<mujoco model="clip press">
  <compiler angle="radian"/>
  <option timestep="{DT}" integrator="implicitfast" cone="elliptic" impratio="10" noslip_iterations="10"
          gravity="{grav}">
    <flag multiccd="enable"/>
  </option>
  <visual>
    <global offwidth="900" offheight="900"/>
    <headlight ambient="0.45 0.45 0.45" diffuse="0.55 0.55 0.55" specular="0.1 0.1 0.1"/>
  </visual>
  <asset>
    <texture name="sky" type="skybox" builtin="flat" rgb1="{BG[0] / 255:.3f} {BG[1] / 255:.3f} {BG[2] / 255:.3f}"
             rgb2="{BG[0] / 255:.3f} {BG[1] / 255:.3f} {BG[2] / 255:.3f}" width="16" height="16"/>
    <mesh name="barb_o" vertex="{prism(barb_outline(1), LY0, LY1)}"/>
    <mesh name="barb_i" vertex="{prism(barb_outline(-1), LY0, LY1)}"/>
    <mesh name="walltop_l" vertex="{prism(wall_top_outline(1, lead), Y0, Y1)}"/>
    <mesh name="walltop_r" vertex="{prism(wall_top_outline(-1, lead), Y0, Y1)}"/>
    <mesh name="plug" vertex="{prism(plug_outline(), -HY, HY)}"/>
    <mesh name="tab" vertex="{prism(tab_outline(), -HY, HY)}"/>
    <mesh name="tongue" vertex="{prism_x(tongue_outline(lead), x0t, x1t)}"/>
    <mesh name="end_l" vertex="{prism_x(closed_end_outline(lead), *ends)}"/>
    <mesh name="end_r" vertex="{prism_x(closed_end_outline(lead), *mirror(ends + (0, 0, 0, 0))[:2])}"/>
  </asset>
  <default>
    <geom solref="0.00002 1" solimp="0.95 0.99 0.0001" friction="{mu} 0.005 0.0001" density="{DENSITY}"/>
    <default class="wall"><geom contype="1" conaffinity="0"/></default>
    <default class="clip"><geom contype="0" conaffinity="1"/></default>
    <default class="vis"><geom contype="0" conaffinity="0" density="0"/></default>
  </default>
  <worldbody>
    {"".join(walls)}
    <body name="clip" pos="{BX:.6f} {YC:.6f} {Z1 + (lift if free else 0.0):.6f}">
      {joint}
      {body}
      {leg_xml("o", E)}
      {leg_xml("i", E)}
    </body>
    {mot}
    {tip}
  </worldbody>
  {pair}
  {act}
</mujoco>"""


def hand_estimate(E: float, mu: float) -> dict:
    """The wedge formula, two legs: the barb's slope turns the push into the spread and friction on
    the slope adds to it; then the barb's tip drags down the channel floor."""
    F_s = leg_hinge(E) * SPREAD / A_CONTACT ** 2           # force at the barb at full spread
    s, c = math.sin(THETA), math.cos(THETA)
    return {"spread force per leg (N)": round(F_s, 2),
            "peak press (N)": round(2 * F_s * (c + mu * s) / (s - mu * c), 2),
            "drag (N)": round(2 * mu * F_s, 2)}


# ----------------------------------------------------------------------------- tests


def spread_of(m, d) -> tuple[float, float]:
    """How far each barb has moved out, at the middle of its working faces (m)."""
    return (d.qpos[m.joint("hinge_o").qposadr[0]] * A_CONTACT, -d.qpos[m.joint("hinge_i").qposadr[0]] * A_CONTACT)


def press_and_pull(E: float, mu: float, pull: bool = True, on_step=None, every: int = 20) -> dict:
    """Press the clip on, hold it 0.1 s, then (if pull) pull it straight up until it lets go or the
    servo pulls PULL_MAX. on_step(m, d, phase) is called every `every` steps (for the frames)."""
    m = mujoco.MjModel.from_xml_string(model_xml(E, mu))
    d = mujoco.MjData(m)
    d.qpos[0] = d.ctrl[0] = LIFT0
    mujoco.mj_forward(m, d)
    log = {k: [] for k in ("t", "z", "force", "spread", "phase")}
    t_press = (LIFT0 - PRESS_TO) / V_PRESS
    t_hold = t_press + 0.1
    t_pull0, released = None, None
    for i in range(int((t_hold + (0.9 if pull else 0)) / DT)):
        t = d.time
        if t < t_press:
            phase, d.ctrl[0] = "press", LIFT0 - V_PRESS * t
        elif t < t_hold or not pull:
            phase, d.ctrl[0] = "seated", PRESS_TO
        else:
            phase = "pull"
            t_pull0 = t_pull0 or t
            d.ctrl[0] = PRESS_TO + V_PULL * (t - t_pull0)
        mujoco.mj_step(m, d)
        if phase == "pull" and released is None and d.qpos[0] > 0.0015:
            released = max(-f for f, p in zip(log["force"], log["phase"]) if p == "pull")
        if i % every == 0:
            log["t"].append(d.time)
            log["z"].append(d.qpos[0])
            log["force"].append(-d.actuator_force[0])            # pushing down is positive
            log["spread"].append(max(spread_of(m, d)))
            log["phase"].append(phase)
            if on_step:
                on_step(m, d, phase)
        if phase == "pull" and (d.actuator_force[0] > PULL_MAX or d.qpos[0] > 0.004):
            break
    out = {k: np.array(v) if k != "phase" else v for k, v in log.items()}
    out["released at (N)"] = released
    return out


def press_numbers(log: dict) -> dict:
    z, f, ph = log["z"], log["force"], np.array(log["phase"])
    pr = ph == "press"
    zp, fp, sp = z[pr], f[pr], log["spread"][pr]
    if not (zp < 0.0003).any() or not (fp > 0.1).any():
        raise RuntimeError("the clip never touched the wall or never seated")
    i_pk = int(np.argmax(np.where(zp > 0.001, fp, -1)))
    touch = zp[np.argmax(fp > 0.1)]
    drag = (zp < 0.012) & (zp > 0.002)
    snap = zp[np.argmax((zp < 0.003) & (sp < 0.1 * SPREAD))]
    out = {"first touch, height over seated (mm)": round(1000 * touch, 2),
           "peak press (N)": round(float(fp[i_pk]), 2),
           "peak at height (mm)": round(1000 * float(zp[i_pk]), 2),
           "drag down the channels (N)": round(float(fp[drag].mean()), 2),
           "barbs' spread while dragging (mm)": round(1000 * float(sp[drag].mean()), 3),
           "snaps in at height (mm)": round(1000 * float(snap), 3)}
    pl = ph == "pull"
    if pl.any():
        fpl = -f[pl]
        out["pull: most force (N)"] = round(float(fpl.max()), 1)
        out["pull: let go"] = log["released at (N)"] is not None
        if not out["pull: let go"]:
            out["pull: lift while holding (mm)"] = round(1000 * float(z[pl].max()), 3)
        out["pull: barbs' spread at the most force (mm)"] = round(1000 * float(log["spread"][pl][np.argmax(fpl)]), 3)
    return out


def gear_load(E: float, mu: float, tilt: float = TILT, T_end: float = 0.6) -> dict:
    """The free clip on the wall and the motor on its rails, the gear's worst load on the pinion."""
    m = mujoco.MjModel.from_xml_string(model_xml(E, mu, free=True, lift=0.0, motor="hinged", tilt=tilt))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    mb, cb = m.body("motor").id, m.body("clip").id
    pivot = np.array([BX, Y1 + 0.00005 + st.MOTOR_L, st.RAIL_TOP])
    pinion = np.array([BX + 0.010, Y1 - st.SHAFT_L + st.PINION_W / 2, st.BORE[1]]) - pivot
    corner = np.array([0, -st.MOTOR_L, st.MOTOR_W])          # the motor's top front edge, from the pivot
    front0 = d.xpos[mb] + d.xmat[mb].reshape(3, 3) @ corner
    c0, R0 = d.xpos[cb].copy(), d.xmat[cb].reshape(3, 3).copy()
    worst = 0.0
    while d.time < T_end:
        F = np.array([-st.GEAR_FR, 0, st.GEAR_FT]) * min(1.0, d.time / 0.2)
        Rm = d.xmat[mb].reshape(3, 3)
        d.xfrc_applied[mb, :3] = F
        d.xfrc_applied[mb, 3:] = np.cross(d.xpos[mb] + Rm @ pinion - d.xipos[mb], F)
        mujoco.mj_step(m, d)
        worst = max(worst, *spread_of(m, d))
    front = d.xpos[mb] + d.xmat[mb].reshape(3, 3) @ corner
    Rr = R0.T @ d.xmat[cb].reshape(3, 3)
    f_t = f_b = 0.0
    for i in range(d.ncon):
        c = d.contact[i]
        f6 = np.zeros(6)
        mujoco.mj_contactForce(m, d, i, f6)
        names = {m.geom(c.geom1).name, m.geom(c.geom2).name}
        f_t += f6[0] if names == {"tongue", "motor"} else 0.0
        f_b += f6[0] if any(n.startswith("barb") for n in names) else 0.0
    return {"motor's front edge rose (mm)": round(1000 * float((front - front0)[2]), 3),
            "clip rose (mm)": round(1000 * float((d.xpos[cb] - c0)[2]), 3),
            "clip pitched (deg)": round(math.degrees(math.atan2(Rr[2, 1], Rr[1, 1])), 2),
            "barbs' most spread (mm)": round(1000 * worst, 3),
            "load on the tongue (N)": round(f_t, 2),
            "load on the barbs (N)": round(f_b, 2)}


def let_go(dx: float, dy: float, lead: bool = True, mu_tip: float = MU_TIP, mu: float = MU, t_fall: float = 0.15,
           on_step=None, every: int = 200) -> dict:
    """The arm lets go of the clip LET_GO over seated, dx off sideways (+: toward the inner leg) and dy
    along the motor's axis (+: toward the motor). It is free to slide but not to turn. After t_fall the
    closed fingertips come down onto its tab at 10 mm/s and press, at most PRESS_MAX: does it go on?"""
    m = mujoco.MjModel.from_xml_string(model_xml(MATERIALS["PETG"], mu, lift=LET_GO, lead=lead, finger=True,
                                                 mu_tip=mu_tip))
    d = mujoco.MjData(m)
    jz, jx, jy = (m.joint(n).qposadr[0] for n in "zxy")
    d.qpos[jz], d.qpos[jx], d.qpos[jy] = LET_GO, dx, dy
    mujoco.mj_forward(m, d)
    travel = LET_GO + 0.0005 - PRESS_TO           # the fingertip's gap to the tab, then into the seated clip
    t_end, peak, i, trace, landed = t_fall + travel / V_PRESS + 0.1, 0.0, 0, [], None
    while d.time < t_end:
        d.ctrl[0] = -min(V_PRESS * max(d.time - t_fall, 0.0), travel)
        mujoco.mj_step(m, d)
        if landed is None and d.time >= t_fall:
            landed = (d.qpos[jz], d.qpos[jx], d.qpos[jy])
        peak = max(peak, -d.actuator_force[0])
        if i % every == 0:
            trace.append((d.time, d.qpos[jz], d.qpos[jx], d.qpos[jy], -d.actuator_force[0]))
            if on_step:
                on_step(m, d)
        i += 1
    z, x, y = d.qpos[jz], d.qpos[jx], d.qpos[jy]
    mm = lambda v: round(1000 * float(v), 2)      # noqa: E731
    return {"went on": bool(z < SEATED), "height left (mm)": mm(z),
            "settled before the press: height, sideways, toward the motor (mm)": [mm(v) for v in landed],
            "at the end: sideways, toward the motor (mm)": [mm(x), mm(y)],
            "most press force (N)": round(float(peak), 1), "trace": np.array(trace)}


def steady_pull(mu: float, F: float, T: float = 1.5) -> dict:
    """The seated clip pulled straight up by a steady F (ramped up over 0.1 s, then held for T s): does
    friction hold the barbs' flat tops where they are, or do they creep out?"""
    m = mujoco.MjModel.from_xml_string(model_xml(MATERIALS["PETG"], mu))
    m.actuator_gainprm[0, 0] = 0.0                # no servo: a steady force instead
    m.actuator_biasprm[0, :3] = 0.0
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    cb, t0, spread = m.body("clip").id, 0.05, {}
    while d.time < t0 + 0.1 + T:
        d.xfrc_applied[cb, 2] = F * min(max(d.time - t0, 0.0) / 0.1, 1.0)
        mujoco.mj_step(m, d)
        for t_mark in (0.5, 1.0, 1.5):
            if t_mark <= T and f"{t_mark:.1f} s" not in spread and d.time >= t0 + 0.1 + t_mark:
                spread[f"{t_mark:.1f} s"] = round(1000 * max(spread_of(m, d)), 3)
        if d.qpos[0] > 0.0015:
            break
    return {"barbs' spread after (mm)": spread, "let go": bool(d.qpos[0] > 0.0015),
            "lifted (mm)": round(1000 * float(d.qpos[0]), 3)}


def tilt_idle(mu: float, closed: bool, T_end: float = 0.5, on_step=None, every: int = 1000) -> dict:
    """The free clip on the wall tilted 30 degrees, motor end down, with the motor idle under the tongue."""
    m = mujoco.MjModel.from_xml_string(model_xml(MATERIALS["PETG"], mu, free=True, lift=0.0, motor="fixed",
                                                 tilt=TILT, closed=closed))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    cb = m.body("clip").id
    p0 = d.xpos[cb].copy()
    slid, i = [], 0
    while d.time < T_end:
        mujoco.mj_step(m, d)
        if i % every == 0:
            slid.append((d.time, d.xpos[cb][1] - p0[1]))
            if on_step:
                on_step(m, d)
        i += 1
    s = np.array(slid)
    off = s[s[:, 1] > HY * 2, 0]
    return {"slid toward the motor (mm)": None if len(off) else round(1000 * float(s[-1, 1]), 3),
            "off the wall after (s)": round(float(off[0]), 3) if len(off) else None,
            "trace": s}


# ----------------------------------------------------------------------------- pictures


FONT = ImageFont.truetype(st.FONT, 13)
FONT_S = ImageFont.truetype(st.FONT, 12)
FONT_B = ImageFont.truetype(st.FONT_B, 15)
FONT_T = ImageFont.truetype(st.FONT_B, 17)


class Views:
    """Orthographic cameras: the wall from the front (a section through it, since the channels and
    grooves run through), a close-up that follows the outer barb, and the side for the tilt test."""

    def __init__(self, m: mujoco.MjModel, size: tuple[int, int], ends: bool = False):
        self.m = m
        self.r = mujoco.Renderer(m, size[1], size[0])
        self.opt = mujoco.MjvOption()
        self.opt.geomgroup[:] = [1, 1, 1, 0, int(ends), 0]

    @staticmethod
    def cam(lookat, fwd, height: float) -> tuple[mujoco.MjvCamera, float]:
        """An orthographic free camera looking along fwd, `height` metres of the scene top to bottom."""
        c = mujoco.MjvCamera()
        c.type = mujoco.mjtCamera.mjCAMERA_FREE
        c.orthographic = 1
        c.lookat[:] = lookat
        c.distance = 0.2
        c.azimuth = math.degrees(math.atan2(fwd[1], fwd[0]))
        c.elevation = math.degrees(math.asin(np.clip(fwd[2], -1, 1)))
        return c, height

    def render(self, m, d, cam_h) -> Image.Image:
        cam, h = cam_h       # an orthographic free camera shows distance * tan(fovy / 2) above and below
        self.m.vis.global_.fovy = math.degrees(2 * math.atan(h / 2 / cam.distance))
        self.r.update_scene(d, camera=cam, scene_option=self.opt)
        return Image.fromarray(self.r.render())


def front_cam(height: float, lookat) -> tuple:
    return Views.cam(lookat, np.array([0, 1.0, 0]), height)


def chart_axes(dr: ImageDraw.ImageDraw, box, xlim, ylim, xticks, yticks, xlabel, ylabel, xfmt="{:g}"):
    """Recessive axes: light grid, muted tick labels; returns a data -> pixel mapper."""
    x0, y0, x1, y1 = box

    def px(x, y):
        return (x0 + (x - xlim[0]) / (xlim[1] - xlim[0]) * (x1 - x0),
                y1 - (y - ylim[0]) / (ylim[1] - ylim[0]) * (y1 - y0))

    for yt in yticks:
        p = px(xlim[0], yt)
        dr.line([(x0, p[1]), (x1, p[1])], fill=GRID, width=1)
        dr.text((x0 - 6, p[1]), f"{yt:g}", font=FONT_S, fill=MUTED, anchor="rm")
    for xt in xticks:
        p = px(xt, ylim[0])
        dr.line([(p[0], y1), (p[0], y1 + 4)], fill=MUTED, width=1)
        dr.text((p[0], y1 + 7), xfmt.format(xt), font=FONT_S, fill=MUTED, anchor="mt")
    dr.line([(x0, y1), (x1, y1)], fill=MUTED, width=1)
    dr.text(((x0 + x1) / 2, y1 + 24), xlabel, font=FONT_S, fill=MUTED, anchor="mt")
    dr.text((x0 - 6, y0 - 12), ylabel, font=FONT_S, fill=MUTED, anchor="lb")
    return px


def make_gif(path: pathlib.Path, results: dict, fps: int = 14) -> None:
    """The press and the pull from the front with a close-up of the outer barb and the force so far,
    the tilt test from the side, before and after the channels were closed, and the clip let go
    off-centre, without and with the lead-ins."""
    Wd, Hd = 760, 560
    E = MATERIALS["PETG"]
    full_px, zoom_px = (300, 330), (440, 330)
    frames: list[Image.Image] = []
    hist: list[tuple[float, float, str]] = []
    m0 = mujoco.MjModel.from_xml_string(model_xml(E, MU))
    views = {k: Views(m0, sz) for k, sz in (("full", full_px), ("zoom", zoom_px))}
    full = front_cam(0.050, (BX, Y0 - 0.05, Z1 + 0.0065))
    zoom_h = 0.0042
    num = results["press, PETG, friction 0.35"]
    # sample the run unevenly: the barbs riding over the wall's top edge and the snap are short
    keep_z = np.concatenate([np.linspace(0.0160, 0.0131, 4), np.linspace(0.0130, 0.0117, 26),
                             np.linspace(0.0114, 0.0012, 10), np.linspace(0.0010, -0.0003, 22)])
    state = {"next": 0, "last": 0.0}

    def caption(phase, z, sp, f=0.0):
        if phase == "press":
            if z > num["first touch, height over seated (mm)"] / 1000:
                return "Pressed down at 10 mm/s by a stiff servo, as the arm presses it"
            if sp < 0.96 * SPREAD and z > 0.011:
                return "1  The barbs' slopes ride over the wall's chamfered top edges and spread the legs"
            if z > 0.0003 and sp > 0.5 * SPREAD:
                return "2  The barbs' tips drag down the channels' floors"
            return "3  Snap: the barbs clear the grooves' tops and the legs spring back"
        if phase == "seated":
            return "3  Snap: the barbs clear the grooves' tops and the legs spring back"
        if -f >= PULL_MAX - 0.3:
            return f"4  Pulled up to {PULL_MAX:.0f} N, where the test stops: the barbs still hold"
        return "4  Pulled straight up: the barbs' flat tops catch under the grooves' tops"

    def draw(m, d, phase):
        z = d.qpos[0]
        f = -d.actuator_force[0]
        sp = max(spread_of(m, d))
        hist.append((z, f, phase))
        if phase == "press":
            if state["next"] >= len(keep_z) or z > keep_z[state["next"]]:
                return
            while state["next"] < len(keep_z) and z <= keep_z[state["next"]]:
                state["next"] += 1
        elif phase == "seated":
            if d.time - state["last"] < 0.025:
                return
        else:                                   # every 0.016 s, and once more at PULL_MAX, where the pull stops
            if state.get("pulled") or (d.time - state["last"] < 0.016 and -f < PULL_MAX - 0.3):
                return
            state["pulled"] = -f >= PULL_MAX - 0.3
        state["last"] = d.time
        img = Image.new("RGB", (Wd, Hd), BG)
        dr = ImageDraw.Draw(img)
        dr.text((16, 12), "The motor clip's snap, in MuJoCo: PETG legs that flex", font=FONT_T, fill=INK)
        dr.text((16, 36), caption(phase, z, sp, f), font=FONT, fill=INK)
        img.paste(views["full"].render(m, d, full), (16, 60))
        bz = LB + z + (BARB_RISE + BARB_H) / 2
        zc = front_cam(zoom_h, (X0 + CH - 0.0002, Y0 - 0.05, bz))
        img.paste(views["zoom"].render(m, d, zc), (Wd - 16 - zoom_px[0], 60))
        dr.text((22, 66), "Front: a section through the wall", font=FONT_S, fill=INK)
        dr.text((Wd - 10 - zoom_px[0], 66), f"Outer barb, close up ({zoom_px[1] / zoom_h / 1000:.0f} px/mm)",
                font=FONT_S, fill=INK)
        dr.text((Wd - 10 - zoom_px[0], 60 + zoom_px[1] - 22), f"Leg spread {1000 * sp:.2f} mm of {1000 * SPREAD:.1f}",
                font=FONT_S, fill=INK)
        # chart
        cb = (66, 422, Wd - 30, Hd - 52)
        if phase != "pull":
            px = chart_axes(dr, cb, (16.4, -0.4), (0, 6), [16, 14, 12, 10, 8, 6, 4, 2, 0], [0, 2, 4, 6],
                            "Clip height over seated (mm)", "Press force (N)")
            pts = [px(1000 * zz, min(max(ff, 0.0), 6.2)) for zz, ff, p in hist if p != "pull"]
        else:
            px = chart_axes(dr, cb, (-0.05, 0.4), (0, 66), [0, 0.1, 0.2, 0.3, 0.4], [0, 20, 40, 60],
                            "Clip height over seated (mm)", "Pull on the cap (N)")
            pts = [px(1000 * zz, -ff) for zz, ff, p in hist if p == "pull"]
        if len(pts) > 1:
            dr.line(pts, fill=BLUE, width=2, joint="curve")
        if pts:
            p = pts[-1]
            dr.ellipse([p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4], fill=BLUE, outline=BG, width=2)
            val = f if phase != "pull" else -f
            right = p[0] > cb[2] - 60
            dr.text((p[0] + (-8 if right else 8), p[1] - (18 if right else 6)), f"{max(val, 0.0) + 0.0:.1f} N", font=FONT_B, fill=INK,
                    anchor="rb" if right else "lb")
        if phase == "press" and z < num["peak at height (mm)"] / 1000 - 0.0003:
            q = px(num["peak at height (mm)"], num["peak press (N)"])
            dr.text((q[0] + 8, q[1] + 2), f"peak {num['peak press (N)']:.1f} N", font=FONT_S, fill=INK, anchor="lt")
        frames.append(img)

    press_and_pull(E, MU, on_step=draw, every=10)
    for _ in range(int(1.2 * fps)):
        frames.append(frames[-1])

    # the tilt test, from the side
    side_px = (355, 370)
    cams = {}
    for closed, label in ((False, "Channels open at the back (first design)"),
                          (True, "Channels closed 1 mm short of the back (now)")):
        mm = mujoco.MjModel.from_xml_string(model_xml(E, MU, free=True, lift=0.0, motor="fixed", tilt=TILT,
                                                      closed=closed))
        v = Views(mm, (560, 560), ends=True)
        cam = Views.cam((X1 + 0.05, YC + 0.005, Z1 + 0.001), np.array([-1.0, 0, 0]), 0.042)
        shots = []

        def side(m_, d_, v=v, cam=cam, shots=shots):
            im = v.render(m_, d_, cam).rotate(-math.degrees(TILT), resample=Image.BICUBIC, fillcolor=BG)
            c = (im.width // 2, im.height // 2)
            im = im.crop((c[0] - side_px[0] // 2, c[1] - side_px[1] // 2, c[0] + side_px[0] // 2,
                          c[1] + side_px[1] // 2))
            shots.append((im, d_.time, d_.xpos[m_.body("clip").id][1] - YC))

        tilt_idle(MU, closed, T_end=0.4, every=1200, on_step=side)
        cams[closed] = (label, shots, cam)
    n = min(len(cams[False][1]), len(cams[True][1]))
    for k in range(n):
        img = Image.new("RGB", (Wd, Hd), BG)
        dr = ImageDraw.Draw(img)
        dr.text((16, 12), "Doser tilted 30°, motor end down, motor idle: does the clip stay on?", font=FONT_T, fill=INK)
        dr.text((16, 36), f"Free clip, friction 0.35, gravity straight down in the picture. t = {cams[True][1][k][1]:.2f} s",
                font=FONT, fill=INK)
        for j, closed in enumerate((False, True)):
            label, shots, cam = cams[closed]
            x = 16 + j * (side_px[0] + 18)
            img.paste(shots[k][0], (x, 60))
            for (yy, zz), name in (((Y0 + 0.0015, Z1 - 0.009), "wall"), ((Y1 + 0.006, st.M_TOP - 0.004), "motor")):
                q = side_px_of(cam, yy, zz, side_px)
                dr.text((x + q[0], 60 + q[1]), name, font=FONT_B, fill=(255, 255, 255) if name == "motor" else INK,
                        anchor="mm")
            dr.rounded_rectangle((x + 2, 62, x + 10 + dr.textlength(label, font=FONT_S), 82), radius=4, fill=BG)
            dr.text((x + 6, 66), label, font=FONT_S, fill=INK)
            slid = 1000 * shots[k][2]
            verdict = (f"slid {slid:.1f} mm" if slid < 2 * HY * 1000 else "slid off the wall") if not closed else \
                f"slid {max(slid, 0):.2f} mm and stopped"
            dr.text((x + 6, 60 + side_px[1] + 10), verdict, font=FONT_B, fill=INK)
        dr.text((16, Hd - 92), "The legs' channels used to run right through the wall, and nothing else stops the clip",
                font=FONT, fill=INK)
        dr.text((16, Hd - 72), "sliding back off it: the barbs sit loose in their grooves (0.2 mm of play), so only the",
                font=FONT, fill=INK)
        dr.text((16, Hd - 52), "clip's own 5 g holds it on. Closing each channel 1 mm short of the wall's back face",
                font=FONT, fill=INK)
        dr.text((16, Hd - 32), "(pale) gives the legs' ends something to stop against.", font=FONT, fill=INK)
        frames.append(img)
    for _ in range(int(1.5 * fps)):
        frames.append(frames[-1])

    # let go off-centre, then pressed on its tab by the closed fingertips: toward the motor, from the side
    # (a leg's back end and its channel's closed end), and sideways, from the front (the outer leg)
    def let_go_scene(name, cam, ends, title, sub, notes):
        dx, dy = OFF[name]
        axis, scenes = (2 if dx else 3), {}
        for lead, label in ((False, "No lead-ins"), (True, "With the 45° lead-ins (now)")):
            mm = mujoco.MjModel.from_xml_string(model_xml(E, MU, lift=LET_GO, lead=lead, finger=True))
            v = Views(mm, side_px, ends=ends)
            shots, last = [], [-1.0]

            def grab(m_, d_, v=v, shots=shots, last=last):
                t = d_.time
                if t - last[0] < (0.01 if t < 0.3 else 0.12):
                    return
                last[0] = t
                q = [d_.qpos[m_.joint(n).qposadr[0]] for n in "zxy"]
                shots.append((v.render(m_, d_, cam), t, q[0], q[axis - 1], -d_.actuator_force[0]))

            r = let_go(dx, dy, lead, on_step=grab, every=100)
            scenes[lead] = (label, shots, r)
        n = min(len(scenes[False][1]), len(scenes[True][1]))
        for k in range(n):
            img = Image.new("RGB", (Wd, Hd), BG)
            dr = ImageDraw.Draw(img)
            dr.text((16, 12), title, font=FONT_T, fill=INK)
            dr.text((16, 36), f"{sub} t = {scenes[True][1][k][1]:.2f} s", font=FONT, fill=INK)
            for j, lead in enumerate((False, True)):
                label, shots, r = scenes[lead]
                _, t, z, off, f = shots[k]
                x = 16 + j * (side_px[0] + 18)
                img.paste(shots[k][0], (x, 60))
                dr.rounded_rectangle((x + 2, 62, x + 10 + dr.textlength(label, font=FONT_S), 82), radius=4, fill=BG)
                dr.text((x + 6, 66), label, font=FONT_S, fill=INK)
                if k == n - 1:
                    off0 = 1000 * (dx or dy)
                    verdict = (f"settled {abs(off0) - abs(1000 * off):.1f} mm by itself, on at {r['most press force (N)']:.1f} N"
                               if r["went on"] else f"stuck {1000 * z:.1f} mm up, at {PRESS_MAX:.0f} N")
                elif t < 0.15:
                    verdict = f"let go: {1000 * z:.1f} mm up, {abs(1000 * off):.2f} mm off"
                elif f < 0.05:
                    verdict = f"settled: {1000 * z:.1f} mm up, {abs(1000 * off):.2f} mm off"
                else:
                    verdict = f"pressed, {max(f, 0.0):.1f} N: {1000 * z:.1f} mm up, {abs(1000 * off):.2f} mm off"
                dr.text((x + 6, 60 + side_px[1] + 10), verdict, font=FONT_B, fill=INK)
            for i, line in enumerate(notes):
                dr.text((16, Hd - 92 + 20 * i), line, font=FONT, fill=INK)
            frames.append(img)
        for _ in range(int(1.5 * fps)):
            frames.append(frames[-1])

    let_go_scene("toward the motor", Views.cam((X1 + 0.05, st.CHANNEL_END, Z1 - 0.0005), np.array([-1.0, 0, 0]), 0.010),
                 True, f"Let go {1000 * OFF['toward the motor'][1]:.1f} mm toward the motor: does it still go on?",
                 "From the side: a leg's back end and its channel's closed end (pale), motor to the right.",
                 ["The arm lets go of the clip 1 mm over the wall, then presses its tab down with its closed fingertips.",
                  "Off toward the motor, the legs land on the channels' closed ends. With a 45° lead-in across each",
                  "one, the clip slides back off them by its own weight before the fingertips arrive. The press is",
                  "capped at 20 N, more than the arm's 1.5 kg payload."])
    let_go_scene("sideways", front_cam(0.008, (X0 + CH + 0.0005, Y0 - 0.05, Z1 - 0.001)), False,
                 f"Let go {1000 * OFF['sideways'][0]:.1f} mm sideways: does it still go on?",
                 "From the front: the outer leg and the wall's top beside its channel.",
                 ["Off sideways, a leg's end lands on the wall's top: the legs have only 0.1 mm of room either side.",
                  "A 1 mm, 45° chamfer along the wall's top edge over each channel lets the leg slide down into its",
                  "channel, and the clip into place, by its own weight. Off toward the pinion, the tongue's lead-in",
                  "leads it on as the fingertips press, if they can slide on the tab: friction up to about 0.4."])
    st.save_gif(frames, str(path), fps, 40)


def side_px_of(cam_h, y: float, z: float, size: tuple[int, int], render: int = 560,
               tilt: float = TILT) -> tuple[float, float]:
    """Where a point (y, z) of the side view lands in the turned and cropped picture."""
    cam, h = cam_h
    s = render / h
    u, v = (y - cam.lookat[1]) * s, -(z - cam.lookat[2]) * s      # from the centre, before turning
    a = tilt                                                         # turned clockwise on screen
    return (size[0] / 2 + u * math.cos(a) - v * math.sin(a), size[1] / 2 + u * math.sin(a) + v * math.cos(a))


def make_figure(path: pathlib.Path, runs: dict, tilt: dict, off: dict, tips: dict, results: dict) -> None:
    """Static summary: press force against height (PETG with friction 0.2-0.5, and PLA), the pull, the
    clip let go off-centre with and without the lead-ins, the tilt test's slide, and the fingertips'
    friction on the tab."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": "#666666",
                         "axes.labelcolor": "#666666", "xtick.color": "#666666", "ytick.color": "#666666",
                         "axes.spines.top": False, "axes.spines.right": False})
    blue, orange, aqua, ink, muted = "#257de0", "#f47230", "#00b894", "#191919", "#666666"
    thin = dict(arrowstyle="-", color="#999999", lw=0.8)
    fig, axs = plt.subplots(3, 2, figsize=(12.5, 11.6))
    a = axs[0, 0]
    lo, mid, hi = (runs[f"PETG, friction {mu}"] for mu in MUS)

    def pressed(lg):
        k = np.array(lg["phase"]) == "press"
        return 1000 * lg["z"][k], lg["force"][k]

    zl, fl = pressed(lo)
    zh, fh = pressed(hi)
    zm, fm = pressed(mid)
    grid = np.linspace(15.8, 0.05, 2000)
    flo = np.interp(grid, zl[::-1], fl[::-1])
    fhi = np.interp(grid, zh[::-1], fh[::-1])
    a.fill_between(grid, np.minimum(flo, fhi), np.maximum(flo, fhi), color=blue, alpha=0.18, lw=0)
    a.plot(zm, fm, color=blue, lw=2, label="PETG, friction 0.35")
    zp, fp = pressed(runs["PLA, friction 0.35"])
    a.plot(zp, fp, color=orange, lw=2, label="PLA, friction 0.35")
    a.legend(loc="upper right", bbox_to_anchor=(1.0, 0.76), frameon=False, fontsize=9, labelcolor=ink)
    a.set_xlim(16.2, -0.2)
    a.set_ylim(0, 9)
    a.grid(axis="y", color="#e2e4e8", lw=0.8)
    a.set_xlabel("Clip height over seated (mm)")
    a.set_ylabel("Press force (N)")
    pk = np.argmax(np.where(zm > 1, fm, 0))
    a.annotate(f"PETG, friction 0.35: peak {fm[pk]:.1f} N", (zm[pk], fm[pk]), (10.6, 5.2), color=ink, arrowprops=thin)
    pp = np.argmax(np.where(zp > 1, fp, 0))
    a.annotate(f"PLA, friction 0.35: peak {fp[pp]:.1f} N", (zp[pp], fp[pp]), (11.6, 8.3), color=ink, arrowprops=thin)
    a.text(6.2, 1.45, "barbs drag down the channels", color=ink, ha="center")
    a.text(6.2, 0.35, "band: PETG, friction 0.2 to 0.5", color=muted, ha="center")
    sn = np.argmax((zm < 3) & (mid["spread"][np.array(mid["phase"]) == "press"] < 0.1 * SPREAD))
    a.annotate(f"snap at\n{zm[sn]:.1f} mm", (zm[sn], 1.0), (1.6, 3.0), color=ink, ha="center", arrowprops=thin)
    a.set_title("Pressing it on", loc="left", color=ink, fontweight="bold")

    b = axs[0, 1]
    spots = {"friction 0.35": (-0.04, 54), "no friction": (0.27, 17)}
    for key, col, lab in (("PETG, friction 0.35", blue, "friction 0.35"), ("PETG, friction 0.0", orange, "no friction")):
        lg = runs[key]
        k = np.array(lg["phase"]) == "pull"
        b.plot(1000 * lg["z"][k], -lg["force"][k], color=col, lw=2, label=lab)
        top = np.argmax(-lg["force"][k])
        txt = (f"{lab}:\nlet go at {-lg['force'][k][top]:.0f} N" if lg["released at (N)"] is not None
               else f"{lab}:\nheld at {-lg['force'][k][top]:.0f} N")
        b.annotate(txt, (1000 * lg["z"][k][top], -lg["force"][k][top]), spots[lab], color=ink, fontsize=9)
    h1 = results["steady pull held 1.5 s, PETG, friction 0.1, 60 N"]["barbs' spread after (mm)"]
    h2 = results["steady pull held 1.5 s, PETG, friction 0.08, 35 N"]["barbs' spread after (mm)"]
    b.text(0.4, 54, f"A steady pull, held 1.5 s.\nFriction 0.1, 60 N: the barbs\nmove {h1['1.5 s']:.2f} mm. "
           f"Friction 0.08,\n35 N: they creep out {h2['0.5 s']:.2f},\n{h2['1.0 s']:.2f} and {h2['1.5 s']:.2f} mm "
           f"after 0.5,\n1 and 1.5 s.", color=ink, fontsize=9, ha="right", va="top")
    b.legend(loc="upper right", frameon=False, fontsize=9, labelcolor=ink)
    b.set_xlim(-0.05, 0.4)
    b.set_ylim(0, 74)
    b.set_yticks(range(0, 61, 10))
    b.grid(axis="y", color="#e2e4e8", lw=0.8)
    b.set_xlabel("Clip height over seated (mm)")
    b.set_ylabel("Pull on the cap (N)")
    b.set_title("Pulling it straight off (PETG)", loc="left", color=ink, fontweight="bold")

    def let_go_panel(e, names, col_idx, ylabel, title, why, why_at, ok_text):
        for (lead, name), r in sorted(off.items(), key=lambda kv: not kv[0][0]):   # with the lead-ins first, under
            if name not in names:
                continue
            tr = r["trace"]
            col = blue if lead else orange
            first = name == names[0]
            e.plot(1000 * tr[:, 1], 1000 * tr[:, col_idx], color=col, lw=2,
                   label=("with the lead-ins (now)" if lead else "no lead-ins") if first else None)
            if not r["went on"]:
                z_e, v_e = 1000 * tr[-1, 1], 1000 * tr[-1, col_idx]
                e.plot(z_e, v_e, marker="x", ms=9, mew=2, color=col)
                e.annotate(f"stuck {z_e:.1f} mm up: {why[name]}", (z_e, v_e), why_at[name], color=ink, fontsize=9,
                           va="center", arrowprops=thin)
            else:
                e.text(*ok_text[name][1], ok_text[name][0], color=ink, fontsize=9, ha="left", va="center")
        for name in names:
            dx, dy = OFF[name]
            v = 1000 * (dx if col_idx == 2 else dy)
            e.text(14.6, v + 0.07, f"let go {abs(v):.1f} mm {name}", color=muted, fontsize=9)
        e.axhline(0, color="#999999", lw=0.8)
        e.legend(loc="lower right", frameon=False, fontsize=9, labelcolor=ink)
        e.set_xlim(14.8, -0.4)
        e.set_ylim(-1.0, 1.0)
        e.grid(axis="y", color="#e2e4e8", lw=0.8)
        e.set_xlabel("Clip height over seated (mm)")
        e.set_ylabel(ylabel)
        e.set_title(title, loc="left", color=ink, fontweight="bold")

    let_go_panel(axs[1, 0], ("toward the motor", "toward the pinion"), 3, "Off centre (mm, + toward the motor)",
                 "Let go toward the motor or the pinion, then pressed on its tab",
                 {"toward the motor": "legs on the closed ends", "toward the pinion": "tongue on the wall's top"},
                 {"toward the motor": (9.0, 0.88), "toward the pinion": (11.8, -0.28)},
                 {"toward the motor": ("slid back by itself", (12.4, 0.3)),
                  "toward the pinion": ("led on by the tongue", (2.7, -0.25))})
    let_go_panel(axs[1, 1], ("sideways",), 2, "Off centre, sideways (mm)",
                 "Let go off sideways, then pressed on its tab",
                 {"sideways": "a leg's end on the wall's top"}, {"sideways": (9.0, 0.88)},
                 {"sideways": ("slid into place by itself", (12.4, 0.3))})

    c = axs[2, 0]
    for closed, col, lab in ((False, orange, "channels open at the back"), (True, blue, "closed 1 mm short (now)")):
        tr = tilt[closed]["trace"]
        c.plot(tr[:, 0], np.minimum(1000 * tr[:, 1], 8), color=col, lw=2, label=lab)
        c.text(tr[-1, 0] - 0.01, min(1000 * tr[-1, 1], 8) + (0.3 if closed else -0.7), lab, color=ink, ha="right",
               fontsize=9)
    c.legend(loc="center right", frameon=False, fontsize=9, labelcolor=ink)
    c.axhline(2 * HY * 1000, color="#999999", lw=0.8, ls="--")
    c.text(0.005, 2 * HY * 1000 + 0.15, "off the wall", color=muted, fontsize=9)
    c.set_xlim(0, 0.4)
    c.set_ylim(-0.3, 8.3)
    c.grid(axis="y", color="#e2e4e8", lw=0.8)
    c.set_xlabel("Time (s)")
    c.set_ylabel("Clip's slide toward the motor (mm)")
    c.set_title("Tilted 30°, motor idle", loc="left", color=ink, fontweight="bold")

    f = axs[2, 1]
    for mu_tip, col in ((MU_TIP, blue), (0.45, orange), (0.2, aqua)):
        r = tips[mu_tip]
        tr = r["trace"]
        k = tr[:, 0] > 0.15
        f.plot(1000 * tr[k, 1], tr[k, 4], color=col, lw=2, label=f"friction {mu_tip}")
        z_e = 1000 * tr[-1, 1]
        if not r["went on"]:
            f.plot(z_e, tr[-1, 4], marker="x", ms=9, mew=2, color=col)
            f.annotate(f"friction {mu_tip}: stuck {z_e:.1f} mm up, at {PRESS_MAX:.0f} N", (z_e, tr[-1, 4]), (12.5, 17.0),
                       color=ink, fontsize=9, va="center", arrowprops=thin)
    pk = {mu: max(tips[mu]["trace"][(tips[mu]["trace"][:, 1] < 0.0039) & (tips[mu]["trace"][:, 0] > 0.15), 4])
          for mu in (0.2, MU_TIP)}
    f.text(13.6, 11.0, f"The tongue's lead-in meets the wall's top 3.6 mm up.\nPushing the clip on from there "
           f"takes up to\n{pk[MU_TIP]:.1f} N with friction {MU_TIP}, and {pk[0.2]:.1f} N with 0.2.", color=ink,
           fontsize=9, va="top")
    hs, ls = f.get_legend_handles_labels()                       # listed by friction, low to high
    order = sorted(range(len(ls)), key=lambda i: float(ls[i].split()[-1]))
    f.legend([hs[i] for i in order], [ls[i] for i in order], loc="upper left", bbox_to_anchor=(0.0, 0.72),
             frameon=False, fontsize=9, labelcolor=ink)
    f.set_xlim(14.8, -0.4)
    f.set_ylim(0, 22)
    f.grid(axis="y", color="#e2e4e8", lw=0.8)
    f.set_xlabel("Clip height over seated (mm)")
    f.set_ylabel("Fingertips' push on the tab (N)")
    f.set_title("Let go 0.5 mm toward the pinion: the fingertips' friction", loc="left", color=ink,
                fontweight="bold")
    fig.tight_layout()
    fig.savefig(path, dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", path)


# ----------------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="numbers only: no GIF or figure")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    runs, results = {}, {}
    for mat, E in MATERIALS.items():
        for mu in MUS:
            key = f"{mat}, friction {mu}"
            runs[key] = press_and_pull(E, mu, pull=(mat == "PETG" and mu == MU), every=10)
            results[f"press, {key}"] = press_numbers(runs[key])
            results[f"press, {key}"]["hand estimate"] = hand_estimate(E, mu)
            print(key, results[f"press, {key}"])
    for mu in (0.0,):          # with no friction at all, the barbs' flat tops tilt and slide out
        runs[f"PETG, friction {mu}"] = press_and_pull(MATERIALS["PETG"], mu, every=10)
        results[f"pull, PETG, friction {mu}"] = {k: v for k, v in press_numbers(runs[f"PETG, friction {mu}"]).items()
                                                 if k.startswith("pull")}
        print("pull, friction", mu, results[f"pull, PETG, friction {mu}"])
    for mu, F in ((0.1, 60.0), (0.08, 35.0)):     # a steady pull, held: where friction stops holding the catch
        results[f"steady pull held 1.5 s, PETG, friction {mu}, {F:.0f} N"] = r = steady_pull(mu, F)
        print("steady pull", mu, F, r)
    for mu in (MU, 0.0):
        results[f"gear load, tilted 30 deg, PETG, friction {mu}"] = gear_load(MATERIALS["PETG"], mu, T_end=2.0)
        print("gear load", mu, results[f"gear load, tilted 30 deg, PETG, friction {mu}"])
    off = {}
    for lead in (False, True):
        for name, (dx, dy) in OFF.items():
            off[(lead, name)] = r = let_go(dx, dy, lead)
            results[f"let go {1000 * max(abs(dx), abs(dy)):.1f} mm {name}, {'with' if lead else 'no'} lead-ins"] = {
                k: v for k, v in r.items() if k != "trace"}
    results["let go, with lead-ins: goes on from"] = {
        f"{1000 * max(abs(dx), abs(dy)):.1f} mm {name}": let_go(dx, dy)["went on"]
        for name, dx, dy in (("toward the motor", 0, 0.0010), ("toward the motor", 0, 0.0013),
                             ("toward the pinion", 0, -0.0007), ("toward the pinion", 0, -0.0010),
                             ("sideways", 0.0010, 0), ("sideways", 0.0013, 0))}
    results["let go, with lead-ins, off two ways at once: goes on from"] = {   # the window's corners
        f"{1000 * dx:.1f} mm sideways and {1000 * abs(dy):.1f} mm {name}": let_go(dx, dy)["went on"]
        for name, dx, dy in (("toward the motor", 0.0010, 0.0010), ("toward the pinion", 0.0010, -0.0007))}
    tips = {}
    for mu_tip in (0.2, MU_TIP, 0.45):    # toward the pinion, the fingertips have to slide on the tab
        tips[mu_tip] = r = off[(True, "toward the pinion")] if mu_tip == MU_TIP else let_go(*OFF["toward the pinion"],
                                                                                          mu_tip=mu_tip)
        results[f"let go 0.5 mm toward the pinion, fingertips' friction on the tab {mu_tip}"] = {
            k: v for k, v in r.items() if k != "trace"}
    for name in ("toward the motor", "sideways"):   # these settle before the fingertips arrive
        r = let_go(*OFF[name], mu_tip=0.8)
        results[f"let go 0.6 mm {name}, fingertips' friction on the tab 0.8"] = {
            k: v for k, v in r.items() if k != "trace"}
    for name, dx, dy in (("1.0 mm sideways and 1.0 mm toward the motor", 0.0010, 0.0010),   # aimed 0.5 mm toward
                         ("0.1 mm toward the pinion", 0.0, -0.0001)):                       # the motor, if they grip
        r = let_go(dx, dy, mu_tip=0.8)
        results[f"let go {name}, fingertips' friction on the tab 0.8"] = {k: v for k, v in r.items() if k != "trace"}
    tilt = {}
    for closed in (False, True):
        tilt[closed] = tilt_idle(MU, closed, T_end=0.4, every=200)
        for mu in MUS:
            r = tilt_idle(mu, closed, T_end=0.4, every=2000)
            results[f"tilted 30 deg, motor idle, channels {'closed' if closed else 'open'}, friction {mu}"] = {
                k: v for k, v in r.items() if k != "trace"}
    for k, v in results.items():
        if k.startswith(("tilted", "let go")):
            print(k, v)
    results["model"] = {
        "leg": f"rigid bar on a sprung hinge at its root, k = 3EI/a with a = {1000 * A_CONTACT:.2f} mm to the barb",
        "leg size (mm)": [round(1000 * LEG_L, 2), round(1000 * T, 2), round(1000 * LEG_W, 2)],
        "hinge stiffness, PETG (N m/rad)": round(leg_hinge(MATERIALS["PETG"]), 4),
        "barb spread to clear the wall (mm)": round(1000 * SPREAD, 2),
        "barb slope (deg from horizontal)": round(math.degrees(THETA), 1),
        "barb tip radius (mm)": 1000 * TIP_R,
        "Young's modulus (GPa)": {k: v / 1e9 for k, v in MATERIALS.items()},
        "timestep (s)": DT, "press speed (mm/s)": 1000 * V_PRESS, "servo stiffness (N/mm)": KP / 1000}
    (OUT / "clip_press.json").write_text(json.dumps(results, indent=1) + "\n")
    print("wrote", OUT / "clip_press.json")
    if not args.quick:
        make_figure(OUT / "clip_checks.png", runs, tilt, off, tips, results)
        make_gif(OUT / "clip_press.gif", results)


if __name__ == "__main__":
    main()
