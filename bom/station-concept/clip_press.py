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
4. Let go: the fingers hold the clip by its tab, its legs 0.1 mm over the wall's top, and ease open
   0.5 mm a side; the clip is free to fall, slide, tip and roll. Centred, between the eased fingers
   and in the open. Off toward the motor, the pinion or a leg, with and without the lead-ins, and a
   map of where it still goes on at friction 0.2, 0.35 and 0.5 on the wall. Then the fingers' ends
   come down and press it home.
5. Tilt, motor idle: the free clip on the tilted wall with nothing pushing on it, with the legs'
   channels open at the back (the first design) and closed 1 mm short of it (now).

    MUJOCO_GL=egl python clip_press.py              # writes dfa/clip_press.{gif,json}, clip_checks.png, clip_window.png
    MUJOCO_GL=egl python clip_press.py --quick      # numbers only
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import multiprocessing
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
LETGO_PRESS_TO = -0.0006                 # the let-go's: deeper, as the finger presses the tongue, behind the
                                         # barbs, and the clip pitches under it (0.05 mm a newton of lag)
PULL_MAX = 60.0                          # N
PRESS_MAX = 20.0                         # N: the most the servo pushes, more than the arm's 1.5 kg payload
LET_GO = st.LET_GO                       # where the arm lets go of the clip: its legs' ends 0.1 mm over the wall
EASE = st.EASE                           # how far each finger eases off the tab to let go of it
OPEN = 0.030                             # fingers wide open: only the wall and the motor touch the clip
CAP_TOP = st.CLIP_PARTS["cap"][5] - Z1   # the clip's top (cap and tongue) over its origin, 3 mm
END_GAP = 0.001                          # the fingers' ends over the clip's top as they hold it
FINGER_T = 0.003                         # the fingers' thickness across the tab
PRONG_GAP, PRONG_W = 0.0015, 0.0055      # printed fingertips' prongs (not in the plan): clear of the tab, wide
TONGUE_GAP = st.TONGUE_GAP               # --tongue-gap, dfa/motor-clip-gap: the tongue 0.5 mm behind the wall
WALL_BACK_CHAMFER = 0.0                  # a 45-degree chamfer this size (m) on the wall's top back edge between the
                                         # channels, the closed ends left square (monday/iterations/wall-chamfer)
MU_TIP = 0.35                            # the fingers on the clip: hard and smooth, printed or metal
OFF = {"toward the motor": (0.0, 0.0005), "toward the pinion": (0.0, -0.0005), "sideways": (0.0010, 0.0)}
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


def wall_top_vertices(s: int = 1, lead: bool = True) -> str:
    """wall_top_outline's prism from Y0 to Y1, its top back edge chamfered WALL_BACK_CHAMFER at 45 degrees: the
    front outline, the back one cut at Z1 - c, and each corner above that where the chamfer's plane meets it.
    MuJoCo takes the convex hull, which is exactly the chamfered piece. With no chamfer it is prism()'s."""
    pts, c = wall_top_outline(s, lead), WALL_BACK_CHAMFER
    if c <= 0:
        return prism(pts, Y0, Y1)
    zc, back = Z1 - c, []
    for (xa, za), (xb, zb) in zip(pts, pts[1:] + pts[:1]):
        if za <= zc + 1e-12:
            back.append((xa, za))
        if (za - zc) * (zb - zc) < 0:
            back.append((xa + (xb - xa) * (zc - za) / (zb - za), zc))
    v = ([(x, Y0, z) for x, z in pts] + [(x, Y1, z) for x, z in back]
         + [(x, Y1 - c + (Z1 - z), z) for x, z in pts if z > zc + 1e-12])
    return " ".join(f"{x:.7f} {y:.7f} {z:.7f}" for x, y, z in v)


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
              mu_tip: float = MU_TIP, ease: float = EASE, prongs: bool = False) -> str:
    """The wall's top (fixed) and the clip: on a slide joint driven by a position servo for the press
    and the pull, or free. motor: "" none, "fixed" its top front under the tongue, "hinged" the whole
    motor, free to pitch about its back end on its rails. The tilt turns gravity, motor end down.
    Collision-only boxes are in geom group 3 and drawn-only shapes in group 0 with no contacts.
    closed: the channels' closed ends (drawn in group 4, for the side views); lead: the 45-degree
    lead-ins on the closed ends, along the wall's top edges and on the tongue. finger: the clip is free
    (it can tip), between two fingers either side of its tab, each eased ease off it, their ends END_GAP
    over its top; the servo drives them down, and they touch the tab, cap and tongue with friction mu_tip.
    prongs: printed fingertips, each with a prong at its end that reaches over the cap beside the tab."""
    walls = [box_geom(b, f"wall{i}", "wall", WALL_RGBA) for i, b in enumerate(wall_boxes())]
    walls += [f'<geom name="top_{k}" class="wall" type="mesh" mesh="walltop_{k}" rgba="{WALL_RGBA}"/>' for k in "lr"]
    if closed:
        walls += [f'<geom name="end_{k}" class="wall" type="mesh" mesh="end_{k}" rgba="{BEHIND_RGBA}" group="4"/>'
                  for k in "lr"]
        walls += [box_geom(groove_end(s), f"gend_{k}", "wall", BEHIND_RGBA, extra='group="4"')
                  for s, k in ((1, "l"), (-1, "r"))]
    if free or finger:
        joint = '<freejoint name="clip"/>'
    else:
        joint = '<joint name="z" type="slide" axis="0 0 1"/>'
    o = st.CLIP_ORIGIN
    body = (box_geom(st.CLIP_PARTS["cap"], "cap", "clip", CLIP_RGBA, origin=o)
            + f'<geom name="tongue" class="clip" type="mesh" mesh="tongue" rgba="{CLIP_RGBA}"/>'
            + box_geom(st.CLIP_PARTS["tab"], "tab", "clip", CLIP_RGBA, origin=o, extra='group="3"')
            + f'<geom class="vis" type="mesh" mesh="tab" rgba="{CLIP_RGBA}"/>'
            + f'<geom class="vis" type="mesh" mesh="plug" rgba="{CLIP_RGBA}"/>')
    tip = pair = ""
    if finger:   # two fingers, 10 mm wide, 3 mm thick, either side of the tab (6 mm thick, across y)
        half_t = (st.CLIP_PARTS["tab"][3] - st.CLIP_PARTS["tab"][2]) / 2
        plates = "".join(
            f'<geom name="f{k}" type="box" size="0.005 {FINGER_T / 2:.6f} 0.005" mass="0.01" contype="0" '
            f'conaffinity="0" pos="0 {s * (half_t + ease + FINGER_T / 2):.6f} 0.005" rgba="{FINGER_RGBA}"/>'
            for k, s in (("a", 1), ("b", -1)))
        names = ["fa", "fb"]
        if prongs:   # 5.5 mm wide, 2 mm thick, 1.5 mm clear of the tab's sides, from each finger to the cap's far edge
            hx = (st.CLIP_PARTS["tab"][1] - st.CLIP_PARTS["tab"][0]) / 2
            x0, x1 = hx + PRONG_GAP, hx + PRONG_GAP + PRONG_W
            for k, s in (("a", 1), ("b", -1)):
                y_out, y_far = s * (half_t + ease + FINGER_T), -s * half_t
                plates += (f'<geom name="p{k}" type="box" mass="0.005" contype="0" conaffinity="0" '
                           f'size="{(x1 - x0) / 2:.6f} {abs(y_out - y_far) / 2:.6f} 0.001" '
                           f'pos="{s * (x0 + x1) / 2:.6f} {(y_out + y_far) / 2:.6f} 0.001" rgba="{FINGER_RGBA}"/>')
                names.append(f"p{k}")
        tip = (f'<body name="finger" pos="{BX:.6f} {YC:.6f} {Z1 + lift + CAP_TOP + END_GAP:.6f}" gravcomp="1">'
               f'<joint name="pz" type="slide" axis="0 0 1"/>{plates}</body>')
        pair = "<contact>" + "".join(
            f'<pair geom1="{f}" geom2="{g}" condim="3" friction="{mu_tip} {mu_tip} 0.005 0.0001 0.0001" '
            f'solref="0.00002 1" solimp="0.95 0.99 0.0001"/>' for f in names for g in ("tab", "cap", "tongue")) \
            + "</contact>"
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
    <mesh name="walltop_l" vertex="{wall_top_vertices(1, lead)}"/>
    <mesh name="walltop_r" vertex="{wall_top_vertices(-1, lead)}"/>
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
    <body name="clip" pos="{BX:.6f} {YC:.6f} {Z1 + (lift if free or finger else 0.0):.6f}">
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


def tilt_of(q) -> float:
    """How far a free body has turned from its start (degrees), from its quaternion."""
    return math.degrees(2 * math.acos(min(1.0, abs(float(q[0])))))


def let_go(dx: float, dy: float, lead: bool = True, mu_tip: float = MU_TIP, mu: float = MU, ease: float = EASE,
           t_fall: float = 0.15, press: bool = True, prongs: bool = False, on_step=None, every: int = 200) -> dict:
    """The arm holds the clip LET_GO over seated (its legs' ends 0.1 mm over the wall's top), the gripper
    dx off sideways (+: toward the inner leg) and dy along the motor's axis (+: toward the motor). The
    fingers ease open, each ease off the tab, and it drops onto the wall's top. After t_fall the fingers
    come down at 10 mm/s: the one on the motor side lands on the tongue and presses it, at most PRESS_MAX,
    to LETGO_PRESS_TO past seated. Its most press force is the most before the barbs snap in.
    The clip is free, the motor's top under its tongue: does it go on, square? press=False: the fingers
    stay put, and it's watched until t_fall + 0.35 s."""
    m = mujoco.MjModel.from_xml_string(model_xml(MATERIALS["PETG"], mu, lift=LET_GO, lead=lead, finger=True,
                                                 mu_tip=mu_tip, ease=ease, motor="fixed", prongs=prongs))
    d = mujoco.MjData(m)
    ja = m.joint("clip").qposadr[0]
    m.body_pos[m.body("finger").id, :2] += (dx, dy)
    d.qpos[ja:ja + 3] = (BX + dx, YC + dy, Z1 + LET_GO)
    mujoco.mj_forward(m, d)
    assert d.ncon == 0, f"let go from inside the wall or the fingers: {d.ncon} contacts"
    travel = LET_GO + END_GAP - LETGO_PRESS_TO    # the fingers' ends' gap to the clip, then into the seated clip
    t_end = t_fall + (travel / V_PRESS + 0.1 if press else 0.35)
    peak, most, i, trace, landed, snapped = 0.0, 0.0, 0, [], None, False
    while d.time < t_end:
        d.ctrl[0] = -min(V_PRESS * max(d.time - t_fall, 0.0), travel) if press else 0.0
        mujoco.mj_step(m, d)
        q = d.qpos[ja:ja + 7]
        tilt = tilt_of(q[3:])
        most = max(most, tilt)
        if landed is None and d.time >= t_fall:
            landed = (q[2] - Z1, q[0] - BX, q[1] - YC, tilt)
        snapped = snapped or q[2] - Z1 < SEATED
        if not snapped:                           # the press up to the snap; past it, the force is the target's
            peak = max(peak, -d.actuator_force[0])
        if i % every == 0:
            trace.append((d.time, q[2] - Z1, q[0] - BX, q[1] - YC, -d.actuator_force[0], tilt))
            if on_step:
                on_step(m, d)
        i += 1
        if not np.isfinite(q).all():
            raise RuntimeError(f"let go {dx}, {dy}: diverged at {d.time:.3f} s")
    q = d.qpos[ja:ja + 7]
    mm = lambda v: round(1000 * float(v), 2)      # noqa: E731
    on = -0.0005 < q[2] - Z1 < SEATED and max(abs(q[0] - BX), abs(q[1] - YC)) < 0.0005 and tilt_of(q[3:]) < 2.0
    return {"went on": bool(on), "height left (mm)": mm(q[2] - Z1),
            "settled before the press: height, sideways, toward the motor (mm)": [mm(v) for v in landed[:3]],
            "settled before the press: turned (deg)": round(landed[3], 2),
            "most turned (deg)": round(most, 2), "turned at the end (deg)": round(tilt_of(q[3:]), 2),
            "at the end: sideways, toward the motor (mm)": [mm(q[0] - BX), mm(q[1] - YC)],
            "most press force (N)": round(float(peak), 1), "trace": np.array(trace)}


WINDOW_DX = (0.0, 0.0005, 0.0010)                        # sideways, either way (the clip and wall are mirrored)
WINDOW_DY = (-0.0005, -0.00025, 0.0, 0.00025, 0.0005)    # + toward the motor
WINDOW_MU = (0.2, MU, 0.5)                               # the clip on the wall; the fingers stay at MU_TIP


def let_go_case(args: tuple) -> dict:
    """One let-go, for the window map (run in a worker process): went on, stuck, or fell off the wall."""
    dx, dy, mu = args
    r = let_go(dx, dy, mu=mu)
    fell = r["height left (mm)"] < -0.5 or max(map(abs, r["at the end: sideways, toward the motor (mm)"])) > 1.25
    return {"sideways (mm)": round(1000 * dx, 2), "toward the motor (mm)": round(1000 * dy, 2), "friction": mu,
            "result": "on" if r["went on"] else ("fell off" if fell else "stuck"),
            "height left (mm)": None if fell else r["height left (mm)"],
            "most press force (N)": r["most press force (N)"], "most turned (deg)": r["most turned (deg)"]}


def set_tongue_gap(gap: float) -> None:
    """Move the tongue's front face `gap` behind the wall's back face, and the cap's back edge with it, so
    the two stay joined (an option the window map tries; the CAD and the station don't have it)."""
    for parts, o in ((st.CLIP_PARTS, 0.0), (st.CLIP_BOXES, st.CLIP_ORIGIN[1])):
        t, c = list(parts["tongue"]), list(parts["cap"])
        t[2] = c[3] = Y1 - o + gap
        parts["tongue"], parts["cap"] = tuple(t), tuple(c)


def prong_case(args: tuple) -> dict:
    dx, dy, mu, mu_tip, prongs = args
    r = let_go(dx, dy, mu=mu, mu_tip=mu_tip, prongs=prongs)
    fell = r["height left (mm)"] < -0.5 or max(map(abs, r["at the end: sideways, toward the motor (mm)"])) > 1.25
    return {"sideways (mm)": round(1000 * dx, 2), "toward the motor (mm)": round(1000 * dy, 2), "friction": mu,
            "fingers' friction": mu_tip, "prongs": prongs,
            "result": "on" if r["went on"] else ("fell off" if fell else "stuck"),
            "height left (mm)": None if fell else r["height left (mm)"], "most press force (N)": r["most press force (N)"],
            "most turned (deg)": r["most turned (deg)"]}


def prong_comparison(workers: int = 4) -> list[dict]:
    """Places where the plain fingers fail, and two where they work, with and without prongs."""
    cases = [(0.0, 0.0, MU, MU_TIP), (0.0, -0.0005, MU, MU_TIP), (0.0010, 0.0, 0.2, MU_TIP),
             (0.0006, 0.00025, 0.2, MU_TIP), (0.0, -0.0002, 0.5, MU_TIP), (0.0, 0.00025, 0.5, MU_TIP),
             (0.0010, -0.0005, 0.5, MU_TIP), (0.0, -0.0005, MU, 0.45), (0.0, 0.0, 0.5, 0.8)]
    with concurrent.futures.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as ex:
        return list(ex.map(prong_case, [c + (p,) for c in cases for p in (False, True)]))


def window_map(workers: int = 4) -> list[dict]:
    cases = [(dx, dy, mu) for mu in WINDOW_MU for dy in WINDOW_DY for dx in WINDOW_DX]
    with concurrent.futures.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as ex:
        return list(ex.map(let_go_case, cases))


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


def tilt_idle(mu: float, closed: bool, T_end: float = 0.5, on_step=None, every: int = 1000,
              tilt: float = TILT) -> dict:
    """The free clip on the wall tilted 30 degrees, motor end down, with the motor idle under the tongue.
    A negative tilt puts the pinion end down: then it slides toward the pinion (negative)."""
    m = mujoco.MjModel.from_xml_string(model_xml(MATERIALS["PETG"], mu, free=True, lift=0.0, motor="fixed",
                                                 tilt=tilt, closed=closed))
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
    off = s[np.abs(s[:, 1]) > HY * 2, 0]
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

    # let go between the eased fingers, or in the open; then off-centre, without and with the lead-ins
    def let_go_scene(dx, dy, variants, cam, ends, title, sub, notes, axis):
        scenes = []
        for label, kw in variants:
            mm = mujoco.MjModel.from_xml_string(model_xml(E, MU, lift=LET_GO, finger=True, motor="fixed",
                                                          **{k: v for k, v in kw.items() if k in ("lead", "ease")}))
            v = Views(mm, side_px, ends=ends)
            shots, last = [], [-1.0]

            def grab(m_, d_, v=v, shots=shots, last=last):
                t = d_.time
                if t - last[0] < (0.01 if t < 0.32 else 0.12):
                    return
                last[0] = t
                ja = m_.joint("clip").qposadr[0]
                q = d_.qpos[ja:ja + 7]
                off = q[0] - BX if axis == "x" else q[1] - YC
                shots.append((v.render(m_, d_, cam), t, q[2] - Z1, off, -d_.actuator_force[0], tilt_of(q[3:])))

            r = let_go(dx, dy, on_step=grab, every=100, **kw)
            scenes.append((label, shots, r))
        n = min(len(sc[1]) for sc in scenes)
        for k in range(n):
            img = Image.new("RGB", (Wd, Hd), BG)
            dr = ImageDraw.Draw(img)
            dr.text((16, 12), title, font=FONT_T, fill=INK)
            dr.text((16, 36), f"{sub} t = {scenes[-1][1][k][1]:.2f} s", font=FONT, fill=INK)
            for j, (label, shots, r) in enumerate(scenes):
                _, t, z, off, f, tl = shots[k]
                x = 16 + j * (side_px[0] + 18)
                img.paste(shots[k][0], (x, 60))
                dr.rounded_rectangle((x + 2, 62, x + 10 + dr.textlength(label, font=FONT_S), 82), radius=4, fill=BG)
                dr.text((x + 6, 66), label, font=FONT_S, fill=INK)
                if z < -0.0005 or abs(off) > 0.00125 or tl > 20:
                    verdict = f"tipped over onto the motor: {tl:.0f}°" if axis == "y" else "rolled off the wall"
                elif t < 0.15:
                    verdict = f"let go: {1000 * z:.1f} mm up, {abs(1000 * off):.2f} mm off"
                elif k == n - 1 and r["went on"]:
                    verdict = f"on at {r['most press force (N)']:.1f} N; turned {r['most turned (deg)']:.0f}° at most"
                elif k == n - 1 and tl > 20:
                    verdict = f"tipped over {tl:.0f}°, onto the motor"
                elif k == n - 1 and r["most press force (N)"] > 0.5:
                    verdict = f"stuck {1000 * z:.1f} mm up, at {r['most press force (N)']:.0f} N"
                elif k == n - 1:
                    verdict = f"upright on the chamfers, turned {tl:.1f}°"
                elif f < 0.05:
                    verdict = f"settling: {1000 * z:.1f} mm up, turned {tl:.1f}°"
                else:
                    verdict = f"pressed, {max(f, 0.0):.1f} N: {1000 * z:.1f} mm up"
                dr.text((x + 6, 60 + side_px[1] + 10), verdict, font=FONT_B, fill=INK)
            for i, line in enumerate(notes):
                dr.text((16, Hd - 92 + 20 * i), line, font=FONT, fill=INK)
            frames.append(img)
        for _ in range(int(1.5 * fps)):
            frames.append(frames[-1])

    side = Views.cam((X1 + 0.05, YC + 0.006, Z1 + 0.010), np.array([-1.0, 0, 0]), 0.062)
    let_go_scene(0.0, 0.0, (("Fingers wide open", {"ease": OPEN, "press": False}),
                            (f"Fingers eased {1000 * EASE:.1f} mm a side (now)", {"press": False})),
                 side, False, "Let go over the wall: why the fingers only ease open",
                 "From the side, motor to the right; the arm lets go of the clip centred, its legs 0.1 mm over the wall.",
                 ["Half the clip is its tongue, so its centre of mass is 2.9 mm behind the barbs it lands on. Let go in",
                  "the open, it tips over onto the motor. So the fingers only ease off its 6 mm tab, 0.5 mm a side,",
                  "and it drops 1.2 mm onto the wall's top between them: they keep it upright while the lead-ins",
                  "centre it. Then they come down, and the one on the motor side presses the tongue."], "y")
    let_go_scene(*OFF["toward the motor"], (("No lead-ins", {"lead": False}), ("With the 45° lead-ins (now)", {})),
                 Views.cam((X1 + 0.05, st.CHANNEL_END, Z1 - 0.0005), np.array([-1.0, 0, 0]), 0.010), True,
                 f"Let go {1000 * OFF['toward the motor'][1]:.1f} mm toward the motor: does it still go on?",
                 "From the side: a leg's back end and its channel's closed end (pale), motor to the right.",
                 ["Off toward the motor, the legs land on the channels' closed ends. A 45° lead-in across each one",
                  "slides them back, as far as the eased fingers let the clip move (0.5 mm), and the fingers press",
                  "it on. The press is capped at 20 N, more than the arm's 1.5 kg payload."], "y")
    let_go_scene(*OFF["sideways"], (("No lead-ins", {"lead": False}), ("With the 45° lead-ins (now)", {})),
                 front_cam(0.008, (X0 + CH + 0.0005, Y0 - 0.05, Z1 - 0.001)), False,
                 f"Let go {1000 * OFF['sideways'][0]:.1f} mm sideways: does it still go on?",
                 "From the front: the outer leg and the wall's top beside its channel.",
                 ["Off sideways, a leg's end lands on the wall's top: the legs have only 0.1 mm of room either side.",
                  "A 1 mm, 45° chamfer along the wall's top edge over each channel lets the leg slide down into its",
                  "channel. The fingers hold the tab across its thickness, so the clip is free to slide sideways."], "x")
    st.save_gif(frames, str(path), fps, 40)


def side_px_of(cam_h, y: float, z: float, size: tuple[int, int], render: int = 560,
               tilt: float = TILT) -> tuple[float, float]:
    """Where a point (y, z) of the side view lands in the turned and cropped picture."""
    cam, h = cam_h
    s = render / h
    u, v = (y - cam.lookat[1]) * s, -(z - cam.lookat[2]) * s      # from the centre, before turning
    a = tilt                                                         # turned clockwise on screen
    return (size[0] / 2 + u * math.cos(a) - v * math.sin(a), size[1] / 2 + u * math.sin(a) + v * math.cos(a))


def make_figure(path: pathlib.Path, runs: dict, tilt: dict, off: dict, free: dict, results: dict) -> None:
    """Static summary: press force against height (PETG with friction 0.2-0.5, and PLA), the pull, the
    clip let go off-centre with and without the lead-ins, the tilt test's slide, and how far the clip
    turns when it's let go in the open or between the eased fingers."""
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
            out = np.nonzero((np.abs(tr[:, col_idx]) > 0.00125) | (tr[:, 1] < -0.0005))[0]   # fell off the wall
            tr = tr[:out[0] + 1] if len(out) else tr
            col = blue if lead else orange
            first = name == names[0]
            e.plot(1000 * tr[:, 1], 1000 * tr[:, col_idx], color=col, lw=2,
                   label=("with the lead-ins (now)" if lead else "no lead-ins") if first else None)
            if not r["went on"]:
                z_e, v_e = 1000 * tr[-1, 1], 1000 * tr[-1, col_idx]
                e.plot(z_e, v_e, marker="x", ms=9, mew=2, color=col)
                e.annotate(f"{'fell off' if len(out) else 'stuck'} {z_e:.1f} mm up: {why[name]}", (z_e, v_e),
                           why_at[name], color=ink, fontsize=9, va="center", arrowprops=thin)
            else:
                e.text(*ok_text[name][1], ok_text[name][0], color=ink, fontsize=9, ha="left", va="center")
        for name in names:
            dx, dy = OFF[name]
            v = 1000 * (dx if col_idx == 2 else dy)
            e.text(14.6, v + 0.07, f"let go {abs(v):.1f} mm {name}", color=muted, fontsize=9)
        e.axhline(0, color="#999999", lw=0.8)
        e.legend(loc="lower right", frameon=False, fontsize=9, labelcolor=ink)
        e.set_xlim(14.8, -0.4)
        e.set_ylim(-1.3, 1.3)
        e.grid(axis="y", color="#e2e4e8", lw=0.8)
        e.set_xlabel("Clip height over seated (mm)")
        e.set_ylabel(ylabel)
        e.set_title(title, loc="left", color=ink, fontweight="bold")

    let_go_panel(axs[1, 0], ("toward the motor", "toward the pinion"), 3, "Off centre (mm, + toward the motor)",
                 "Let go toward the motor or the pinion, then pressed on",
                 {"toward the motor": "legs on the closed ends", "toward the pinion": "tongue on the wall's top"},
                 {"toward the motor": (9.0, 0.98), "toward the pinion": (9.0, -0.85)},
                 {"toward the motor": ("slid back 0.2 mm as it landed", (11.2, 0.5)),
                  "toward the pinion": ("led on by the tongue", (2.6, -0.6))})
    let_go_panel(axs[1, 1], ("sideways",), 2, "Off centre, sideways (mm)",
                 "Let go off sideways, then pressed on",
                 {"sideways": "a leg's end on the wall's top"}, {"sideways": (9.0, 1.18)},
                 {"sideways": ("led into place as it's pressed", (8.6, 0.25))})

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
    for key, col, lab in (("open", orange, "fingers wide open"),
                          ("eased", blue, f"fingers eased {1000 * EASE:.1f} mm a side (now)")):
        tr = free[key]["trace"]
        f.plot(tr[:, 0], tr[:, 5], color=col, lw=2, label=lab)
    t_o, a_o = free["open"]["trace"][-1, 0], free["open"]["trace"][-1, 5]
    f.annotate(f"tips over onto the motor: {a_o:.0f}°", (t_o, a_o), (0.17, 112), color=ink, fontsize=9,
               va="center", arrowprops=thin)
    e_max = free["eased"]["most turned (deg)"]
    f.text(0.17, e_max + 9, f"stays upright: {e_max:.1f}° at most", color=ink, fontsize=9, va="center")
    f.legend(loc="center right", frameon=False, fontsize=9, labelcolor=ink)
    f.set_xlim(0, 0.5)
    f.set_ylim(0, 150)
    f.grid(axis="y", color="#e2e4e8", lw=0.8)
    f.set_xlabel("Time after letting go (s)")
    f.set_ylabel("Clip turned (degrees)")
    f.set_title("Let go centred, before the press: how far it turns", loc="left", color=ink, fontweight="bold")
    fig.tight_layout()
    fig.savefig(path, dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", path)


def make_window_figure(path: pathlib.Path, wmap: list[dict], note: str = "") -> None:
    """Where the arm can let go of the clip and it still goes on: one map per friction on the wall."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": "#666666",
                         "axes.labelcolor": "#666666", "xtick.color": "#666666", "ytick.color": "#666666",
                         "axes.spines.top": False, "axes.spines.right": False})
    blue, orange, ink = "#257de0", "#f47230", "#191919"
    fig, axs = plt.subplots(1, 3, figsize=(12.5, 4.6), sharey=True)
    for a, mu in zip(axs, WINDOW_MU):
        for w in (w for w in wmap if w["friction"] == mu):
            x, y = w["sideways (mm)"], w["toward the motor (mm)"]
            if w["result"] == "on":
                a.plot(x, y, "o", ms=11, color=blue, mec="white", mew=2)
                a.text(x + 0.07, y, f"{w['most press force (N)']:.1f} N", color=ink, fontsize=9, va="center")
            else:
                a.plot(x, y, "x" if w["result"] == "stuck" else "v", ms=10, mew=2.5, color=orange)
                f = w["most press force (N)"]
                txt = ((f"{w['height left (mm)']:.1f} mm, {f:.0f} N" if f < PRESS_MAX - 0.5 else
                        f"{w['height left (mm)']:.1f} mm up")
                       if w["result"] == "stuck" else "rolled off")
                a.text(x + 0.07, y, txt, color=ink, fontsize=9, va="center")
        a.set_xlim(-0.15, 1.6)
        a.set_ylim(-0.65, 0.65)
        a.set_xticks([0, 0.5, 1.0])
        a.set_yticks([-0.5, -0.25, 0, 0.25, 0.5])
        a.grid(color="#e2e4e8", lw=0.8)
        a.set_xlabel("Let go off sideways, either way (mm)")
        a.set_title(f"Friction {mu} on the wall", loc="left", color=ink, fontweight="bold")
    axs[0].set_ylabel("Let go off along the motor's axis (mm)\n← toward the pinion   toward the motor →")
    h = [plt.Line2D([], [], ls="", marker="o", ms=9, color=blue, mec="white", mew=2),
         plt.Line2D([], [], ls="", marker="x", ms=9, mew=2.5, color=orange),
         plt.Line2D([], [], ls="", marker="v", ms=9, color=orange)]
    top = 0.80 if note else 0.86
    fig.legend(h, ["went on (the most press force, up to the snap)", f"stuck (how far up; at the {PRESS_MAX:.0f} N limit unless a force "
                   f"is given)", "rolled off the wall"],
               loc="upper left", bbox_to_anchor=(0.01, top + 0.065), ncol=3, frameon=False, fontsize=9, labelcolor=ink)
    fig.suptitle(f"Let go between the fingers, eased {1000 * EASE:.1f} mm a side, then pressed on by their ends "
                 f"(friction {MU_TIP} on the fingers){note}", x=0.01, y=0.985, ha="left", color=ink,
                 fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, top))
    fig.savefig(path, dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", path)


# ----------------------------------------------------------------------------- the second clip


def gap_case(args: tuple) -> tuple[str, dict]:
    """One test of gap_checks() (run in a worker process), on the clip with its tongue `gap` behind the wall."""
    gap, test, mu, extra = args
    set_tongue_gap(gap)                  # every time: a worker process runs cases of both clips
    E = MATERIALS["PETG"] if extra.get("k") is None else extra["k"] * A_CONTACT ** 3 / (3 * LEG_W * T ** 3 / 12)
    leg = "" if extra.get("k") is None else f", leg as sliced ({extra['k'] / 1000:.2f} N/mm)"
    if test == "press":
        r = press_numbers(press_and_pull(E, mu, pull=(mu in (MU, 0.0)), every=10))
        if mu == 0.0:
            r = {k: v for k, v in r.items() if k.startswith("pull")}
        return f"{'press' if mu else 'pull'}, PETG, friction {mu}{leg}", r
    if test == "steady":
        return f"steady pull held 1.5 s, PETG, friction {mu}, {extra['F']:.0f} N", steady_pull(mu, extra["F"])
    if test == "gear":
        which = "motor end down" if extra["tilt"] > 0 else "pinion end down"
        return (f"gear load, tilted 30 deg {which}, PETG, friction {mu}{leg}",
                gear_load(E, mu, tilt=extra["tilt"], T_end=2.0))
    if test == "tilt":
        which = "motor end down" if extra["tilt"] > 0 else "pinion end down"
        r = tilt_idle(mu, True, T_end=0.4, every=2000, tilt=extra["tilt"])
        return f"tilted 30 deg {which}, motor idle, friction {mu}", {k: v for k, v in r.items() if k != "trace"}
    if test == "let go":
        r = let_go(0.0, 0.0, mu=mu)
        return f"let go centred, then pressed, friction {mu}", {k: v for k, v in r.items() if k != "trace"}
    raise ValueError(test)


def gap_checks(workers: int = 4) -> dict:
    """Tests 1, 2, 3 and 5 and the centred let-go, on both clips back to back with the same MuJoCo: the
    first (dfa/motor-clip) and the second, its tongue TONGUE_GAP behind the wall (dfa/motor-clip-gap).
    The gap gives the seated clip that much play toward the pinion, so the tilt and the gear load are
    also run with the doser tilted the other way, pinion end down. The press, pull and gear load are
    run again with the leg as sliced (fea/as_printed.json), which the two clips share."""
    fe = json.loads((HERE / "fea" / "as_printed.json").read_text())["cases"]
    k = fe["as sliced: 3 walls, 100 % infill (sliced/motor-clip)"]["stiffness at the barb (N/mm)"] * 1000
    tests = ([("press", mu, {}) for mu in MUS + (0.0,)] + [("press", mu, {"k": k}) for mu in MUS + (0.0,)]
             + [("steady", mu, {"F": F}) for mu, F in ((0.1, 60.0), (0.08, 35.0))]
             + [("gear", mu, {"tilt": t, **kk}) for mu in (MU, 0.0) for t in (TILT, -TILT) for kk in ({}, {"k": k})]
             + [("tilt", mu, {"tilt": t}) for mu in MUS for t in (TILT, -TILT)]
             + [("let go", mu, {}) for mu in MUS])
    clips = {"first clip (dfa/motor-clip)": 0.0,
             f"second clip, tongue {1000 * TONGUE_GAP:.1f} mm behind the wall (dfa/motor-clip-gap)": TONGUE_GAP}
    cases = [(gap, *t) for gap in clips.values() for t in tests]
    with concurrent.futures.ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("fork")) as ex:
        rows = list(ex.map(gap_case, cases))
    out = {"mujoco": mujoco.__version__, "leg as sliced (N/mm at the barb)": round(k / 1000, 3)}
    for (name, gap), chunk in zip(clips.items(), (rows[:len(tests)], rows[len(tests):])):
        out[name] = dict(chunk)
    return out


def gap_stability() -> dict:
    """The station's stability check (animate_station.stability_check: the motor in its cradle, the
    gear's worst load, the doser tilted 30 degrees, the clip fixed at the top of its barbs' play) with
    each clip's cap, tongue and tab. The second clip is also tried 0.1 mm toward the motor, where that
    tilt slides it. Its GIFs go to a temporary folder."""
    import tempfile
    model_dir, tmp = st.fetch_assets(), pathlib.Path(tempfile.mkdtemp(prefix="gap-stability-"))
    keep, out = dict(st.CLIP_BOXES), {}
    cases = (("first clip", 0.0, 0.0), ("second clip", TONGUE_GAP, 0.0),
             ("second clip, 0.1 mm toward the motor", TONGUE_GAP, 0.0001))
    try:
        for name, gap, dy in cases:
            st.CLIP_BOXES.update(keep)
            set_tongue_gap(gap)
            for k, b in list(st.CLIP_BOXES.items()):
                st.CLIP_BOXES[k] = (b[0], b[1], b[2] + dy, b[3] + dy, b[4], b[5])
            out[name] = st.stability_check(model_dir, str(tmp / f"{len(out)}.gif"))["Clip on, gear load, tilted 30°"]
    finally:
        st.CLIP_BOXES.update(keep)
        set_tongue_gap(0.0)               # and the first clip's CLIP_PARTS back, as they were
    return out


# ----------------------------------------------------------------------------- main


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="numbers only: no GIF or figure")
    ap.add_argument("--prongs", action="store_true",
                    help="only compare plain fingers with pronged printed fingertips: writes dfa/clip_prongs.json")
    ap.add_argument("--tongue-gap", action="store_true",
                    help="only the window map with the tongue 0.5 mm behind the wall: dfa/clip_gap.{json,png}")
    ap.add_argument("--gap-checks", action="store_true",
                    help="only the press, pull, gear load, tilt and centred let-go on both clips, the first and "
                         "the one with its tongue 0.5 mm behind the wall: dfa/clip_gap_checks.json")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if args.gap_checks:
        res = gap_checks()
        res["the station's stability check, clip on, gear load, tilted 30 deg (animate_station.py)"] = gap_stability()
        (OUT / "clip_gap_checks.json").write_text(json.dumps(res, indent=1) + "\n")
        print(json.dumps(res, indent=1))
        print("wrote", OUT / "clip_gap_checks.json")
        return
    if args.prongs:
        rows = prong_comparison()
        for r in rows:
            print(r)
        (OUT / "clip_prongs.json").write_text(json.dumps(rows, indent=1) + "\n")
        print("wrote", OUT / "clip_prongs.json")
        return
    if args.tongue_gap:
        set_tongue_gap(TONGUE_GAP)
        wmap = window_map()
        for w in wmap:
            print("window", w)
        (OUT / "clip_gap.json").write_text(json.dumps(wmap, indent=1) + "\n")
        make_window_figure(OUT / "clip_gap.png", wmap,
                           f";\nthe tongue {1000 * TONGUE_GAP:.1f} mm behind the wall's back face (not in the plan yet)")
        return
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
    strip = lambda r: {k: v for k, v in r.items() if k != "trace"}      # noqa: E731
    off = {}
    for lead in (False, True):
        for name, (dx, dy) in OFF.items():
            off[(lead, name)] = r = let_go(dx, dy, lead)
            results[f"let go {1000 * max(abs(dx), abs(dy)):.1f} mm {name}, {'with' if lead else 'no'} lead-ins"] = strip(r)
    results["let go, with lead-ins: the window's corners and just outside it"] = {
        f"{1000 * dx:.1f} mm sideways, {1000 * dy:.1f} mm toward the motor": strip(let_go(dx, dy))
        for dx, dy in ((0.0010, 0.0005), (0.0010, -0.0005), (0.0, 0.0006), (0.0, -0.0006), (0.0011, 0.0))}
    free = {"open": let_go(0.0, 0.0, ease=OPEN, press=False), "eased": let_go(0.0, 0.0, press=False)}
    results["let go centred, before the press: fingers wide open"] = strip(free["open"])
    results[f"let go centred, before the press: fingers eased {1000 * EASE:.1f} mm a side"] = strip(free["eased"])
    results["let go centred, then pressed"] = strip(let_go(0.0, 0.0))
    for mu_tip in (0.2, 0.45):    # toward the pinion, the finger on the tongue has to slide on it
        results[f"let go 0.5 mm toward the pinion, fingers' friction on the clip {mu_tip}"] = strip(
            let_go(0.0, -0.0005, mu_tip=mu_tip))
    for mu in (0.5,):
        results[f"let go 0.2 mm toward the pinion, friction {mu} on the wall"] = strip(let_go(0.0, -0.0002, mu=mu))
    for mu, mu_tip in ((0.2, 0.2), (0.5, 0.2), (0.5, 0.8)):   # the fingers' friction, from smooth to grippy
        results[f"let go centred, friction {mu} on the wall, {mu_tip} on the fingers"] = strip(
            let_go(0.0, 0.0, mu=mu, mu_tip=mu_tip))
    results["window map"] = wmap = window_map()
    for w in wmap:
        print("window", w)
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
        make_figure(OUT / "clip_checks.png", runs, tilt, off, free, results)
        make_window_figure(OUT / "clip_window.png", wmap)
        make_gif(OUT / "clip_press.gif", results)


if __name__ == "__main__":
    main()
