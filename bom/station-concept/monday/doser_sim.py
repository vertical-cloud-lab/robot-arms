#!/usr/bin/env python3
"""Does the arm-buildable doser dose like #193? MuJoCo simulations of the doser's moving parts (#94).

One parametric model of the doser's moving parts is built twice: as powder-doser's #193 (screws, M5 hinge bolts,
nylon locknuts) and as changed in ../arm-doser/ (printed hinge pins under snap caps, servos in hooked channels,
the stepper in this PR's cradle and clip, C-clips on hooks, the tap collar's split held by a printed U-clip, the
solenoid on pegs under a strap). Every joint play and compliance is a parameter (DESIGNS below), and the same cases
run on both:

1. Tilt: both servos as torque-limited position servos with a deadband, through the 14T/28T meshes with backlash,
   sweeping the plate slowly and quickly through the dosing range and back, and step moves.
2. Stepper: the auger turned at dosing speeds and against a jam; the pinion's lift and the centre distance.
3. Taps: solenoid pulses (60 ms on, 150 ms off, as powder-doser's firmware) on the collar; what reaches the outlet.
4. Worst loads: the servos stalled against the Base and against a jammed outlet, a tap at full tilt, a stepper jam.
5. The stand: the Base on three legs, bolted against pinned with 0.1 mm play, under the tilt and tap loads.

The level frame of ../arm-doser/arm_doser.py is used throughout: +x across the doser, +y toward the auger's outlet,
+z up, origin at #193's assembly origin; the hinge axis runs along x through (y, z) = (59.2, 37.4) mm.

Real clearances are not modelled as mesh contact (sub-millimetre gaps between printed parts would need a contact
solver resolving 0.01 mm). Instead every play is a joint (or tendon) with limits at the play's ends, stiff stops
(0.2 ms time constant), and every compliance is a spring. Gear meshes are fixed tendons: the transmission error
along the line of action, limited to +-half the backlash, with the backlash growing with the centre distance
(2 tan 20 deg per mm), so the tooth force carries its separating component onto the hinge or the motor mount.

    python doser_sim.py            # every case, both designs, the timestep check; writes doser-sim/results.json
    python doser_sim.py --quick    # shorter runs, a fast check that everything works (results-quick.json)
    python doser_sim.py --figures  # only redraw the figures from results.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "doser-sim"
MM, DEG, G = 1e-3, math.pi / 180, 9.81

# ----------------------------------------------------------------------------- geometry, level frame (mm)
# From ../arm-doser/arm_doser.py, ../arm-doser/checks.json and ../animate_station.py (the plate's own frame there is
# turned 180 degrees about z: level = (-x - 16.2, -y + 2.08, z + 2.17), checked against checks.json's plate centroid)
HINGE_Y, HINGE_Z = 59.2, 37.4          # the hinge axis, along x
AUGER_X, AUGER_Z = -16.2, 37.4         # the auger's axis, along y
TUBE_R = 12.5                           # the auger tube (doser_dfa.py); the collar's bore is r 12.7 (arm_doser.py)
BORE_R = 12.7
OUTLET_Y = 70.18                        # the auger's outlet end (arm_doser.auger_sleeve)
SHAFT_Y, SHAFT_Z = 59.643, 10.185       # each servo's output shaft, along x, directly under the hinge
GEAR_X = {"L": -64.19, "R": 31.71}      # the plate's two 28T gears (middle of arm_doser.GEARS)
TAB_YC, TAB_SPAN = 69.12, 46.4          # the servo's two mounting tabs: their middle and spacing along y
R_G, R_S = 18.2, 9.1                    # 28T and 14T, module 1.3: pitch radii
R_A, R_P = 22.0, 10.0                   # the auger's 44T and the stepper's 20T, module 1.0
PINION = (15.8, -14.15, 37.42)          # the 20T pinion's centre: 32 mm from the auger's axis along +x
MOTOR_C = (15.8, -52.4, 37.42)          # the stepper's body centre (28.2 mm square, 44.5 mm long, behind its wall)
CLIP_Y = {"front": 16.85, "rear": -64.82}   # the C-clips' feet
CLIP_PIVOT_Y = 0.5 * (CLIP_Y["front"] + CLIP_Y["rear"])
COLLAR_Y = 1.35                         # the plunger's window: the line of the tap, along y
U2 = np.array([0.949, -0.314]) / math.hypot(0.949, -0.314)   # (x, z) along the plunger, toward the tube
W2 = np.array([-U2[1], U2[0]])
PRESSURE = 20 * DEG
TAN_A = math.tan(PRESSURE)
SLAB_REST_DEG = -1.0                    # outlet up, the plate's slab lands on the Base here (checks.json)

# ----------------------------------------------------------------------------- the parts' masses (g) and the actuators
# Printed parts: Bambu Studio slices (../arm-doser/slicing.json), supports taken off. Steel hardware: ISO sizes.
PLATE_193 = dict(g=77.27 - 5.48, com=(-12.83, 9.95, 17.81))    # plate and collar base; centroid from checks.json
PLATE_ARM = dict(g=81.47 - 4.37, com=(-10.70, 7.38, 17.60))    # the changed plate alone (collar base printed with it)
AUGER_G = 62.52 - 6.58                  # the auger, unchanged
POWDER_G = 15.0                         # assumed: powder in the tube, at its middle
STEPPER_G = 180.0                       # 11HS18-0674S (animate_station.py)
SERVO_G = 55.0                          # HD-1810MG (powder-doser's config.py), its case (assumed)
SOL_BODY_G, PLUNGER_G = 35.5, 6.0       # assumed split of checks.json's 50.4 g tapper less the 8.9 g collar
COLLAR_G = 8.9
TAPPER_OFF = 28.7                       # the tapper's centre of mass off the tube's axis (checks.json)

SERVO = dict(stall=1.0,                 # N m at the output: 110 N at the 14T's teeth, 40 N separating (README)
             w0=6.2,                    # rad/s no load (0.17 s/60 deg, a standard metal-gear servo; assumed)
             kp=19.0,                   # N m/rad: stall at 3 deg past the deadband (assumed)
             kd=0.20,                   # N m s/rad (about the motor's back-EMF slope, stall/w0)
             db=0.25 * DEG,             # deadband, half-width at the output (5 us of a 500-2400 us, 180 deg servo)
             J=1.0e-3,                  # kg m2: the motor's rotor reflected through ~170:1 (assumed)
             friction=0.03)             # N m: gear train (assumed)
STEPPER = dict(hold=0.10,               # N m: the 11HS18-0674S's holding torque, as the stability check used
               kp=5.0,                  # N m/rad: hold x 50 pole pairs
               kv=0.002, J=1.05e-6,     # rotor 9 g cm2 plus the 20T
               rpm=60.0, accel=4.0)     # powder-doser's trickle_tap config: 60 rpm (motor), 4 rev/s2
AUGER_LOAD = 0.02                       # N m on the auger turning: C-clips, collar, powder (assumed)
SOLENOID = dict(force=3.0,              # N while the coil is on: mean pull over the 3.5 mm stroke (assumed)
                stroke=3.5,             # mm, the plunger's tip to the tube at rest (README)
                on=0.060, off=0.150,    # s, TAP_ON_MS / TAP_OFF_MS in trickle_tap's config.py
                k_return=60.0)          # N/m return spring (assumed)
BACKLASH_SERVO = 0.10                   # mm at the pitch circle, the 14T/28T printed pair (assumed)
BACKLASH_STEP = 0.08                    # mm, the 20T/44T printed pair (assumed)
K_CLIP = 2.0e5                          # N/m: each C-clip's grip on the tube (assumed), the same in both
K_FIT = 1.0e6                           # N/m: the collar on the tube where they touch, clamped or clipped (assumed)
FIT_ZETA = 0.2                          # its damping ratio: printed plastic on printed plastic, restitution ~0.5 (assumed)
FIT_MEFF = 0.04                         # kg: the collar and tapper against the tube (reduced mass), to set both alike
TC_STOP = 2.0e-4                        # s: time constant of every hard stop (plays' ends)
TC_HIT = 1.0e-4                         # s: plunger on tube, damping ratio 0.25: about 1e7 N/m on the 6 g plunger
DOSING = (0.0, 30.0)                    # the dosing range of plate tilt, deg (assumed; 45 deg tips a loaded tube)
FULL_TILT = 45.0

# ----------------------------------------------------------------------------- the two designs
DESIGNS = {
    "193": dict(
        label="#193: screws, M5 hinge bolts, locknuts",
        plate=PLATE_193,
        # M5 shank 4.9 mm in the tower's 5.3 mm hole and the plate's 5.7 mm holes: the plate's hole can sit up to
        # 0.2 + 0.4 = 0.6 mm off the tower's (0.5-0.7 for a 5.0-4.8 mm shank). Round clearance.
        hinge=dict(kind="round", ecc=0.60, axial=0.60, friction=0.3 * 20 * 2.45e-3),
        servo_rock=0.0,                  # tabs screwed to the posts
        motor=None,                      # 4 x M2.5 x 8 into the motor: rigid
        clip_lift=None,                  # C-clips bolted down
        collar=dict(kind="clamped"),     # M3 x 20 clamp, tightened snug on the turning tube
        solenoid=None,                   # 2 x M3 x 5
        cclip_g=6.79, cap_g=5.25,
        # steel on the moving plate group, g: C-clips 4 x (M3x20 + nut), collar base M3x25 + M3x30 + 2 nuts,
        # stepper 4 x M2.5x8, collar clamp M3x20 + nut, solenoid 2 x M3x5
        hw_plate=7.4 + 4.5 + 1.8, hw_collar=1.85, hw_solenoid=1.0, extra_plate=0.0,
    ),
    "arm": dict(
        label="changed: snaps, pegs, printed pins",
        plate=PLATE_ARM,
        # 6.0 mm pin in a 6.2 mm open-top seat: +-0.1 mm along y. Resting on the seat it is 0.117 mm below the axis
        # (its flat lowers it 0.02); the cap's tongue is 0.1 mm over it centred, and the cap itself lifts 0.1 mm
        # before its barb's top meets the pocket's ceiling (43.55 vs 43.65 in arm_doser.py)
        hinge=dict(kind="seat", y=(-0.10, 0.10), z=(-0.117, 0.20), axial=0.90, friction=0.3 * 20 * 3.0e-3),
        servo_rock=0.15 / TAB_SPAN,      # rad: a tab lifts 0.15 mm to its hook's barb
        # this PR's slot and clip: the 22 mm boss in a 22.3 mm slot (+-0.15 along the line of centres); lift at the
        # pinion and the slide back to the stop as clip_press.py / the stability check found (0.45 and 0.7 mm)
        motor=dict(x=(-0.15, 0.15), z=(0.0, 0.45), y=(-0.70, 0.0)),
        clip_lift=0.25,                  # mm under each C-clip's barb
        collar=dict(kind="clip", close=0.0),   # U-clip holding the split at its printed width
        solenoid=dict(u=0.03, w=0.03, y=0.10),  # 2.4 mm pegs in the ears' M3 threads (2.46 core); strap 0.1 mm each way
        cclip_g=7.66, cap_g=5.95,
        hw_plate=0.0, hw_collar=0.46, hw_solenoid=0.87, extra_plate=4.5,   # collar clip, strap, motor clip (PETG)
    ),
}


def collar_clearance(close: float) -> float:
    """Radial clearance (mm) of the collar's 25.4 mm bore on the 25.0 mm tube when the split is held `close` mm
    closed: the bore's circumference shrinks by `close`."""
    return max(0.0, (2 * BORE_R - close / math.pi) / 2 - TUBE_R)


# ----------------------------------------------------------------------------- the model
def f(*v) -> str:
    return " ".join(f"{x:.6g}" for x in v)


def m(*v_mm) -> str:
    return f(*(x * MM for x in v_mm))


def box_inertia(mass, a, b, c):
    return f(mass / 12 * (b * b + c * c), mass / 12 * (a * a + c * c), mass / 12 * (a * a + b * b))


def design_params(design: str, over: dict | None = None) -> dict:
    P = dict(DESIGNS[design])
    P.update(over or {})
    return P


def build(design: str, dt: float, over: dict | None = None, stand: str | None = None,
          jam: str | None = None) -> str:
    """MJCF of the doser's moving parts as `design` ("193" or "arm"), with `over` replacing any of its parameters
    (e.g. {"collar": {"kind": "clip", "close": 0.3}} or {"solenoid": None}); stand is None (Base fixed), "bolted"
    or "pinned"; jam is None or "auger" (the auger can't turn)."""
    P = design_params(design, over)
    hp = P["hinge"]
    plate_kg = (P["plate"]["g"] + P["hw_plate"] + P["extra_plate"]) * 1e-3
    pc = np.array(P["plate"]["com"])
    pc_rel = pc - np.array([AUGER_X, HINGE_Y, HINGE_Z])
    st = f'solreflimit="{TC_STOP} 1" solimplimit="0.95 0.99 0.0001"'
    stop = lambda lo, hi: f'limited="true" range="{lo * MM:.6g} {hi * MM:.6g}" {st}'  # noqa: E731

    # the hinge's play
    if hp["kind"] == "round":
        hy = hz = 'limited="false"'
    else:
        hy, hz = stop(*hp["y"]), stop(*hp["z"])
    hx = stop(-hp["axial"] / 2, hp["axial"] / 2)
    hfric = 3.0                                   # N, pin sliding in its hole or seat (mu 0.3 x ~10 N)

    def servo(side: str) -> str:
        x = GEAR_X[side]
        rock = ""
        if P["servo_rock"] > 0:
            rock = (f'<joint name="rock{side}" type="hinge" axis="1 0 0" limited="true" '
                    f'range="{-P["servo_rock"]:.6g} {P["servo_rock"]:.6g}" {st} damping="0.002"/>')
        cx = x + (25.0 if side == "R" else -25.0)
        return f"""
    <body name="case{side}" pos="{m(x, TAB_YC, SHAFT_Z)}">
      {rock}
      <inertial pos="{m(cx - x, 0, 0)}" mass="{SERVO_G * 1e-3}" diaginertia="{box_inertia(SERVO_G * 1e-3, .043, .041, .020)}"/>
      <geom type="box" pos="{m(cx - x, 0, 0)}" size="{m(19, 20, 10)}" rgba=".25 .25 .27 1"/>
      <body name="out{side}" pos="{m(0, SHAFT_Y - TAB_YC, 0)}">
        <joint name="s{side}" type="hinge" axis="1 0 0" armature="{SERVO['J']}" frictionloss="{SERVO['friction']}"/>
        <inertial pos="0 0 0" mass="0.003" diaginertia="2e-7 2e-7 2e-7"/>
        <geom type="cylinder" fromto="{m(-5, 0, 0, 5, 0, 0)}" size="{R_S * MM}" rgba=".9 .9 .9 1"/>
      </body>
    </body>"""

    # the stepper
    mo = P["motor"]
    mrel = np.array(MOTOR_C) - np.array([AUGER_X, HINGE_Y, HINGE_Z])
    mjoints = ""
    if mo:
        mjoints = (f'<joint name="mx" type="slide" axis="1 0 0" {stop(*mo["x"])} frictionloss="0.5"/>'
                   f'<joint name="mz" type="slide" axis="0 0 1" {stop(*mo["z"])} frictionloss="0.5"/>'
                   f'<joint name="my" type="slide" axis="0 1 0" {stop(*mo["y"])} frictionloss="0.5"/>')
    rot_rel = np.array(PINION) - np.array(MOTOR_C)
    spin_fric = AUGER_LOAD if jam != "auger" else 0.0
    jam_auger = f'limited="true" range="-1e-4 1e-4" {st}' if jam == "auger" else ""

    # the C-clips and the auger
    clips_kg = 2 * P["cclip_g"] * 1e-3
    crel = np.array([AUGER_X, CLIP_PIVOT_Y, AUGER_Z]) - np.array([AUGER_X, HINGE_Y, HINGE_Z])
    cjoints = ""
    if P["clip_lift"]:
        cjoints = ('<joint name="lz" type="slide" axis="0 0 1"/>'
                   '<joint name="lp" type="hinge" axis="1 0 0"/>')
    arel = np.array([0.0, PINION[1] - CLIP_PIVOT_Y, 0.0])          # the auger's frame: at its gear, on its axis
    auger_kg = (AUGER_G + POWDER_G + P["cap_g"]) * 1e-3
    a_com_y = -33.0 - PINION[1]
    kt = 2 * K_CLIP
    kr = K_CLIP * ((CLIP_Y["front"] - PINION[1]) ** 2 + (CLIP_Y["rear"] - PINION[1]) ** 2) * MM * MM
    ct = 0.1 * math.sqrt(kt * auger_kg)
    cr = 0.1 * math.sqrt(kr * 2e-4)

    # the collar, solenoid and plunger
    col_rel = np.array([0.0, COLLAR_Y - HINGE_Y, 0.0])
    col_kg = (COLLAR_G + P["hw_collar"]) * 1e-3
    sol_kg = (SOL_BODY_G + P["hw_solenoid"]) * 1e-3
    sol_off = TAPPER_OFF * (SOL_BODY_G + PLUNGER_G + COLLAR_G) / (SOL_BODY_G + PLUNGER_G)
    sc = -sol_off * U2
    sj = ""
    if P["solenoid"]:
        s = P["solenoid"]
        sj = (f'<joint name="su" type="slide" axis="{f(U2[0], 0, U2[1])}" {stop(-s["u"], s["u"])}/>'
              f'<joint name="sw" type="slide" axis="{f(W2[0], 0, W2[1])}" {stop(-s["w"], s["w"])}/>'
              f'<joint name="sy" type="slide" axis="0 1 0" {stop(-s["y"], s["y"])} frictionloss="0.2"/>')
    tip = -(TUBE_R + SOLENOID["stroke"] + 1.5) * U2               # the plunger's tip sphere (r 1.5) at rest
    pl_com = tip - 8.0 * U2

    # the stand
    world_open, world_close = "", ""
    if stand:
        world_open, world_close = stand_open(stand), "</body>"

    xml = f"""<mujoco model="doser_{design}">
  <compiler angle="radian" autolimits="true"/>
  <option timestep="{dt}" integrator="implicitfast" gravity="0 0 -9.81" cone="elliptic" iterations="500" ls_iterations="100"/>
  <visual><global offwidth="960" offheight="720"/><quality offsamples="4"/></visual>
  <default><geom contype="0" conaffinity="0" density="0"/></default>
  <worldbody>
    <light pos="0 -0.3 0.6" dir="0 0.4 -1" directional="true"/>
    <geom type="plane" size="0.4 0.4 0.01" pos="0 0 -0.24" rgba=".92 .92 .9 1"/>
    {world_open}
    <geom name="base" type="box" pos="{m(-16.2, 30, -2.8)}" size="{m(95, 95, 3)}" rgba=".75 .75 .78 1"/>
    <site name="tower_c" pos="{m(AUGER_X, HINGE_Y, HINGE_Z)}"/>
    {servo("L")}
    {servo("R")}
    <body name="hinge_r" pos="{m(AUGER_X, HINGE_Y, HINGE_Z)}">
      <joint name="hy" type="slide" axis="0 1 0" {hy} frictionloss="{hfric}"/>
      <joint name="hz" type="slide" axis="0 0 1" {hz} frictionloss="{hfric}"/>
      <inertial pos="0 0 0" mass="0.002" diaginertia="1e-8 1e-8 1e-8"/>
      <site name="pin_c" pos="0 0 0"/>
      <body name="hinge_a">
        <joint name="hx" type="slide" axis="1 0 0" {hx} frictionloss="0.5"/>
        <inertial pos="0 0 0" mass="0.001" diaginertia="1e-8 1e-8 1e-8"/>
        <body name="plate">
          <joint name="tilt" type="hinge" axis="-1 0 0" limited="true" range="{SLAB_REST_DEG * DEG:.6g} {95 * DEG:.6g}"
                 {st} frictionloss="{hp['friction']:.4g}"/>
          <inertial pos="{m(*pc_rel)}" mass="{plate_kg:.5g}" diaginertia="{box_inertia(plate_kg, .108, .150, .035)}"/>
          <geom type="box" pos="{m(0, -59.2, -32.2)}" size="{m(54, 75, 3)}" rgba=".93 .45 .12 1"/>
          <geom type="cylinder" fromto="{m(GEAR_X['L'] - AUGER_X - 6, 0, 0, GEAR_X['L'] - AUGER_X + 6, 0, 0)}" size="{R_G * MM}" rgba=".93 .45 .12 1"/>
          <geom type="cylinder" fromto="{m(GEAR_X['R'] - AUGER_X - 6, 0, 0, GEAR_X['R'] - AUGER_X + 6, 0, 0)}" size="{R_G * MM}" rgba=".93 .45 .12 1"/>
          <site name="hinge_axis" pos="0 0 0"/>
          <body name="motor" pos="{m(*mrel)}">
            {mjoints}
            <inertial pos="0 0 0" mass="{STEPPER_G * 1e-3}" diaginertia="{box_inertia(STEPPER_G * 1e-3, .0282, .0445, .0282)}"/>
            <geom type="box" size="{m(14.1, 22.25, 14.1)}" rgba=".2 .2 .22 1"/>
            <body name="rotor" pos="{m(*rot_rel)}">
              <joint name="rot" type="hinge" axis="0 1 0" armature="{STEPPER['J']}"/>
              <inertial pos="0 0 0" mass="0.003" diaginertia="1e-8 1e-8 1e-8"/>
              <geom type="cylinder" fromto="{m(0, -4, 0, 0, 4, 0)}" size="{R_P * MM}" rgba=".85 .85 .85 1"/>
              <site name="pinion" pos="0 0 0"/>
            </body>
          </body>
          <body name="clips" pos="{m(*crel)}">
            {cjoints}
            <inertial pos="{m(0, 0, -14)}" mass="{clips_kg:.5g}" diaginertia="{box_inertia(clips_kg, .03, .08, .02)}"/>
            <site name="clip_front" pos="{m(0, CLIP_Y['front'] - CLIP_PIVOT_Y, -TUBE_R)}"/>
            <site name="clip_rear" pos="{m(0, CLIP_Y['rear'] - CLIP_PIVOT_Y, -TUBE_R)}"/>
            <body name="auger" pos="{m(*arel)}">
              <joint name="ax" type="slide" axis="1 0 0" stiffness="{kt:.4g}" damping="{ct:.4g}"/>
              <joint name="az" type="slide" axis="0 0 1" stiffness="{kt:.4g}" damping="{ct:.4g}"/>
              <joint name="ap" type="hinge" axis="1 0 0" stiffness="{kr:.4g}" damping="{cr:.4g}"/>
              <joint name="aw" type="hinge" axis="0 0 1" stiffness="{kr:.4g}" damping="{cr:.4g}"/>
              <joint name="spin" type="hinge" axis="0 1 0" frictionloss="{spin_fric}" damping="1e-4" {jam_auger}/>
              <inertial pos="{m(0, a_com_y, 0)}" mass="{auger_kg:.5g}" diaginertia="{f(auger_kg * 0.17 ** 2 / 12, auger_kg * 0.0125 ** 2 * 0.8, auger_kg * 0.17 ** 2 / 12)}"/>
              <geom type="cylinder" fromto="{m(0, -80, 0, 0, OUTLET_Y - PINION[1], 0)}" size="{TUBE_R * MM}" rgba=".8 .8 .82 1"/>
              <geom type="cylinder" fromto="{m(0, -4, 0, 0, 4, 0)}" size="{R_A * MM}" rgba=".8 .8 .82 1"/>
              <geom name="tube" type="capsule" fromto="{m(0, COLLAR_Y - PINION[1] - 8, 0, 0, COLLAR_Y - PINION[1] + 8, 0)}" size="{TUBE_R * MM}" rgba=".8 .8 .82 1"/>
              <site name="outlet" pos="{m(0, OUTLET_Y - PINION[1], 0)}"/>
              <site name="tube_c" pos="{m(0, COLLAR_Y - PINION[1], 0)}"/>
              <site name="gear_c" pos="0 0 0"/>
            </body>
          </body>
          <body name="collar" pos="{m(*col_rel)}">
            <joint name="cu" type="slide" axis="{f(U2[0], 0, U2[1])}" damping="2"/>
            <joint name="cw" type="slide" axis="{f(W2[0], 0, W2[1])}" damping="2"/>
            <joint name="cr" type="hinge" axis="0 1 0" limited="true" range="{-1.5 * DEG:.6g} {1.5 * DEG:.6g}" {st}/>
            <inertial pos="0 0 0" mass="{col_kg:.5g}" diaginertia="{f(col_kg * 0.016 ** 2, col_kg * 0.016 ** 2, col_kg * 0.016 ** 2)}"/>
            <geom type="cylinder" fromto="{m(0, -8.5, 0, 0, 8.5, 0)}" size="{16 * MM}" rgba=".95 .6 .2 .5"/>
            <site name="collar_c" pos="0 0 0"/>
            <body name="solenoid">
              {sj}
              <inertial pos="{m(sc[0], 0, sc[1])}" mass="{sol_kg:.5g}" diaginertia="{box_inertia(sol_kg, .02, .02, .03)}"/>
              <geom type="box" pos="{m(sc[0], 0, sc[1])}" size="{m(11, 8, 8)}" rgba=".3 .3 .32 1"/>
              <body name="plunger" pos="{m(tip[0], 0, tip[1])}">
                <joint name="pu" type="slide" axis="{f(U2[0], 0, U2[1])}" limited="true" range="{-0.2 * MM:.6g} {8 * MM:.6g}"
                       {st} stiffness="{SOLENOID['k_return']}" springref="{-1.0 * MM:.6g}"/>
                <inertial pos="{m(*(pl_com - tip)[[0]], 0, *(pl_com - tip)[[1]])}" mass="{PLUNGER_G * 1e-3}" diaginertia="2e-7 2e-7 2e-7"/>
                <geom name="tip" type="sphere" size="{1.5 * MM}" rgba=".1 .1 .1 1"/>
              </body>
            </body>
          </body>
        </body>
      </body>
    </body>
    {world_close}
  </worldbody>
  <contact>
    <pair geom1="tip" geom2="tube" condim="1" solref="{TC_HIT} 0.25" solimp="0.95 0.99 0.0001"/>
  </contact>
  <tendon>
{tendons(P)}
{stand_tendons(stand) if stand else ""}
  </tendon>
{stand_feet(stand) if stand else ""}
  <actuator>
    <motor name="servoL" joint="sL" ctrllimited="true" ctrlrange="{-SERVO['stall']} {SERVO['stall']}"/>
    <motor name="servoR" joint="sR" ctrllimited="true" ctrlrange="{-SERVO['stall']} {SERVO['stall']}"/>
    <position name="stepper" joint="rot" kp="{STEPPER['kp']}" kv="{STEPPER['kv']}" forcelimited="true" forcerange="{-STEPPER['hold']} {STEPPER['hold']}"/>
    <motor name="coil" joint="pu" ctrllimited="true" ctrlrange="0 20"/>
  </actuator>
</mujoco>"""
    return xml


def tendons(P: dict) -> str:
    st = f'solreflimit="{TC_STOP} 1" solimplimit="0.95 0.99 0.0001"'
    out = []
    # the 14T/28T meshes: transmission error e along the line of action (the mesh is at the bottom of the 28T, the
    # line of centres vertical, so the tangent is y): e = R_s (q_s + rock) - R_g tilt + hy. Backlash grows by
    # 2 tan(a) x the centre distance's change, dA = hz + 9.477 mm x rock (the shaft is 9.477 mm from the rock axis)
    b = BACKLASH_SERVO * MM / 2
    d_s = (TAB_YC - SHAFT_Y) * MM
    for side in "LR":
        for name, sgn, rng in ((f"meshA{side}", -1, f"-1 {b:.6g}"), (f"meshB{side}", +1, f"{-b:.6g} 1")):
            js = [(f"s{side}", R_S * MM), ("tilt", -R_G * MM), ("hy", 1.0), ("hz", sgn * TAN_A)]
            if P["servo_rock"] > 0:
                js.append((f"rock{side}", R_S * MM + sgn * TAN_A * d_s))
            out.append(fixed(name, js, f'limited="true" range="{rng}" {st}'))
    # the 20T/44T mesh: the line of centres is along x (pinion at +x), the tangent z. e = R_P rot + R_A spin + dz_P -
    # dz_A; centre distance dA = dx_P - dx_A
    b = BACKLASH_STEP * MM / 2
    for name, sgn, rng in (("meshC", -1, f"-1 {b:.6g}"), ("meshD", +1, f"{-b:.6g} 1")):
        js = [("rot", R_P * MM), ("spin", R_A * MM), ("az", -1.0), ("ax", -sgn * TAN_A)]
        if P["motor"]:
            js += [("mz", 1.0), ("mx", sgn * TAN_A)]
        if P["clip_lift"]:
            js += [("lz", -1.0), ("lp", -(PINION[1] - CLIP_PIVOT_Y) * MM)]
        out.append(fixed(name, js, f'limited="true" range="{rng}" {st}'))
    # the C-clips' lift under their barbs (changed design only): each clip's foot rises 0..0.25 mm
    if P["clip_lift"]:
        for c, y in CLIP_Y.items():
            out.append(fixed(f"lift_{c}", [("lz", 1.0), ("lp", (y - CLIP_PIVOT_Y) * MM)],
                             f'limited="true" range="0 {P["clip_lift"] * MM:.6g}" {st}'))
    # #193's hinge: the plate's hole within a round clearance of the tower's
    if P["hinge"]["kind"] == "round":
        out.append(f'    <spatial name="hinge_round" limited="true" range="0 {P["hinge"]["ecc"] * MM:.6g}" {st}>'
                   f'<site site="tower_c"/><site site="pin_c"/></spatial>')
    # the collar on the tube
    kind = P["collar"]["kind"]
    close = P["collar"].get("close", 0.0)
    # Clamped or clipped, the collar meets the tube through the same spring (the split ring's own give, K_FIT); a
    # clip leaves a radial gap before it bears (a dead band). The contact's damping is added in Sim.step() and only
    # while the two touch, so the collar crosses its gap freely.
    gap = 0.0 if kind == "clamped" else collar_clearance(close)
    out.append(f'    <spatial name="fit" stiffness="{K_FIT:.4g}" springlength="0 {gap * MM:.6g}">'
               f'<site site="collar_c"/><site site="tube_c"/></spatial>')
    return "\n".join(out)


def fixed(name: str, js: list, attrs: str) -> str:
    inner = "".join(f'<joint joint="{j}" coef="{c:.6g}"/>' for j, c in js)
    return f'    <fixed name="{name}" {attrs}>{inner}</fixed>'


# ----------------------------------------------------------------------------- the stand
# #193's stand (arm_doser.STAND_JOINTS): three wooden legs, each held to its bracket by two pins (bolts in #193) side
# by side, 40 mm apart. Side legs: pins along x at x = 115.1 and -147.9 (z -7.3); the back leg: along y at y = -223.3
# (z -23.3, bolted one row of holes higher so the feet are level). Each leg is taken as a 9.5 x 60 mm board reaching
# the floor 230 mm below the side legs' pins. Bolted, each joint is clamped. Pinned, each 7 mm hole holds a 6.8 mm pin
# with 0.1 mm radial play over a 15.5 mm grip: a leg cocks up to 2 x 0.1 / 15.5 rad (0.74 deg) about the axis across
# its pins and 2 x 0.1 / 40 rad (0.29 deg) about the axis along them before the pins bear. Leg bending: E = 10 GPa
# (assumed), as a sprung hinge at the bracket with the cantilever's tip stiffness (3EI/L^3).
FLOOR_Z = -7.3 - 230.0
LEGS = {"leg1": ((115.11 - 6 - 4.75, 64.6, -7.3), "x"), "leg2": ((-147.91 + 6 + 4.75, 64.6, -7.3), "x"),
        "leg3": ((-16.38, -223.31 + 6 + 4.75, -23.3), "y")}
COCK_ACROSS = 2 * 0.1 / 15.5             # rad, total
COCK_ALONG = 2 * 0.1 / 40.0


PIN_FRICTION = 0.01                      # N m at each leg joint, "pinned+friction": mu 0.3 on ~1.5 N a pin (estimate)


def stand_open(kind: str) -> str:
    """The Base as a free body (the returned <body> is closed by the caller), the legs as its children. kind: "bolted",
    "pinned" (frictionless pins, the worst case) or "pinned+friction" (PIN_FRICTION at each leg joint)."""
    fr = f' frictionloss="{PIN_FRICTION}"' if "friction" in kind else ""
    s = ['<body name="stand_base" pos="0 0 0"><freejoint name="stand"/>',
         f'<inertial pos="{m(-16.2, 0, -10)}" mass="0.20" diaginertia="{box_inertia(0.20, .2, .25, .05)}"/>']
    for name, (p, ax) in LEGS.items():
        L = (p[2] - FLOOR_Z) * MM
        s.append(f'<body name="{name}" pos="{m(*p)}">'
                 f'<joint name="{name}_bx" type="hinge" axis="1 0 0" damping="0.02"{fr}/>'
                 f'<joint name="{name}_by" type="hinge" axis="0 1 0" damping="0.02"{fr}/>'
                 f'<inertial pos="{m(0, 0, -L / MM / 2)}" mass="0.06" diaginertia="{f(0.06 * L * L / 12, 0.06 * L * L / 12, 2e-5)}"/>'
                 f'<geom type="box" pos="{m(0, 0, -L / MM / 2)}" size="{m(4.75, 30, L / MM / 2)}" rgba=".55 .4 .25 1"/>'
                 f'<geom name="{name}_foot" type="sphere" pos="{m(0, 0, -L / MM + 3)}" size="0.003"/>'
                 f'</body>')
    return "\n".join(s)


def stand_feet(kind: str) -> str:
    """Each foot held where it stands, free to turn: a ball joint on the floor. A 2 N knock is well under what the
    feet's friction holds (about 0.5 x 9 N), and MuJoCo's soft friction would otherwise let them creep, which a
    first version of this model did (the bolted stand drifted 0.2-0.6 mm through a sweep and slid 9 mm in a knock)."""
    out = ["  <equality>"]
    for name, (p, ax) in LEGS.items():
        L = (p[2] - FLOOR_Z) * MM
        out.append(f'    <connect name="{name}_foot" body1="{name}" anchor="0 0 {-L:.6g}" '
                   f'solref="{TC_STOP} 1" solimp="0.95 0.99 0.0001"/>')
    out.append("  </equality>")
    return "\n".join(out)


def stand_envelope(tight: tuple = ()) -> dict:
    """How far the pinned stand's play lets the outlet move, from the stand's centred position, with the feet where
    they stand: the Base's three free motions (x, y and a turn about z; it can't tilt while the three legs keep their
    length), each leg's two joints within their dead bands. Linear program solved at the polytope's vertices.
    `tight`: legs whose joints have no play (bolted, or pins with none)."""
    rows, lim = [], []
    for name, (p, ax) in LEGS.items():
        L = p[2] - FLOOR_Z
        ca, cb = (COCK_ALONG, COCK_ACROSS) if ax == "x" else (COCK_ACROSS, COCK_ALONG)
        f = 1e-6 if name in tight else 1.0
        rows += [np.array([1.0, 0.0, -p[1]]) / L, np.array([0.0, -1.0, -p[0]]) / L]   # the leg's turn about y, x
        lim += [f * cb / 2, f * ca / 2]
    A = np.vstack([np.array(rows), -np.array(rows)])
    b = np.concatenate([lim, lim])
    verts = []
    from itertools import combinations
    for idx in combinations(range(len(A)), 3):
        M = A[list(idx)]
        if abs(np.linalg.det(M)) < 1e-12:
            continue
        v = np.linalg.solve(M, b[list(idx)])
        if np.all(A @ v <= b + 1e-9):
            verts.append(v)
    V = np.array(verts)
    ox, oy = AUGER_X, OUTLET_Y
    D = np.column_stack([V[:, 0] - V[:, 2] * oy, V[:, 1] + V[:, 2] * ox])     # the outlet's move at each vertex, mm
    out = dict(outlet_across_x_mm=r4(D[:, 0].max()), outlet_along_y_mm=r4(D[:, 1].max()),
               outlet_max_mm=r4(np.linalg.norm(D, axis=1).max()),
               base_turn_deg=r4(np.degrees(np.abs(V[:, 2]).max())))
    if not tight:
        out["note"] = ("each way from centred; the range is twice this. leg1 and leg2 are the side legs "
                       "(x = +115 and -148 mm), leg3 the back leg")
        out["with_tight_legs"] = {"+".join(t): stand_envelope(t) for t in
                                  (("leg1",), ("leg2",), ("leg3",), ("leg1", "leg2"), ("leg1", "leg3"))}
    return out


def stand_tendons(kind: str) -> str:
    """Each leg's bending as a spring on its joint at the bracket, with the pins' play as a dead band if pinned."""
    E, wid, t = 10e9, 0.060, 0.0095
    out = []
    for name, (p, ax) in LEGS.items():
        L = (p[2] - FLOOR_Z) * MM
        k_thin = 3 * E * wid * t ** 3 / 12 / L       # N m/rad at the bracket: the tip stiffness 3EI/L^3 times L^2
        k_wide = 3 * E * t * wid ** 3 / 12 / L
        kx, ky = (k_wide, k_thin) if ax == "x" else (k_thin, k_wide)
        ca, cb = (COCK_ALONG, COCK_ACROSS) if ax == "x" else (COCK_ACROSS, COCK_ALONG)
        for j, k, c in ((f"{name}_bx", kx, ca), (f"{name}_by", ky, cb)):
            band = c / 2 if kind.startswith("pinned") else 0.0
            out.append(f'    <fixed name="{j}_spring" stiffness="{k:.4g}" springlength="{-band:.6g} {band:.6g}">'
                       f'<joint joint="{j}" coef="1"/></fixed>')
    return "\n".join(out)


# ----------------------------------------------------------------------------- simulation
SIMS: list = []        # every model built in this process's current job, checked for instability afterwards


def unstable(sim) -> bool:
    """True if MuJoCo found a bad state and reset the simulation at any time (it says so only as a warning)."""
    W = mujoco.mjtWarning
    return any(sim.d.warning[w].number > 0 for w in (W.mjWARN_BADQACC, W.mjWARN_BADQVEL, W.mjWARN_BADQPOS))


class Sim:
    """A model of one design, with the servos', stepper's and solenoid's drives, and the measurements."""

    def __init__(self, design: str, dt: float, over: dict | None = None, stand: str | None = None,
                 jam: str | None = None, calib: float | None = None):
        self.design, self.over = design, over
        SIMS.append(self)
        self.xml = build(design, dt, over, stand, jam)
        if stand:   # the floor under the feet (drawn only: the feet are held to it by stand_feet())
            self.xml = self.xml.replace('<geom type="plane" size="0.4 0.4 0.01" pos="0 0 -0.24"',
                                        f'<geom type="plane" size="0.4 0.4 0.01" pos="0 0 {FLOOR_Z * MM:.5g}"')
        self.m = mujoco.MjModel.from_xml_string(self.xml)
        self.d = mujoco.MjData(self.m)
        mm_, d = self.m, self.d
        self.j = {mm_.joint(i).name: i for i in range(mm_.njnt)}
        self.qa = {n: mm_.jnt_qposadr[i] for n, i in self.j.items()}
        self.va = {n: mm_.jnt_dofadr[i] for n, i in self.j.items()}
        self.site = {mm_.site(i).name: i for i in range(mm_.nsite)}
        self.ten = {mm_.tendon(i).name: i for i in range(mm_.ntendon)}
        self.act = {mm_.actuator(i).name: i for i in range(mm_.nactuator)}
        self.servo_target = 0.0          # rad, at the servo (2 x plate)
        self.servo_cmd = 0.0             # what the servo is told, updated at 50 Hz
        self.calib = 0.0 if calib is None else calib
        self.stepper_q = 0.0
        self.stepper_w = 0.0
        self.coil = 0.0
        if stand:
            d.qpos[self.qa["stand"]:self.qa["stand"] + 7] = [0, 0, 0.0, 1, 0, 0, 0]
        if calib is not None:
            self.preload()
        mujoco.mj_forward(mm_, d)
        P = design_params(design, over)
        self.fit_id = self.ten["fit"]
        self.fit_gap = (0.0 if P["collar"]["kind"] == "clamped" else collar_clearance(P["collar"].get("close", 0.0))) * MM
        self.fit_c = 2 * FIT_ZETA * math.sqrt(K_FIT * FIT_MEFF)      # N s/m, while the collar touches the tube
        a, n = mm_.ten_J_rowadr[self.fit_id], mm_.ten_J_rownnz[self.fit_id]   # its sparse Jacobian row
        self.fit_cols, self.fit_span = mm_.ten_J_colind[a:a + n].copy(), (a, a + n)
        self.outlet0 = self.site_pos("outlet").copy()       # the outlet with nothing loaded, tilt 0
        self.hinge0 = np.array([AUGER_X, HINGE_Y, HINGE_Z]) * MM

    def preload(self):
        """Start near the loaded state, so runs don't begin with a jolt: the hinge pin pushed back (and up) in its
        play by the servos' tooth force, the servo cases rocked onto their hooks, the servos where they hold it."""
        P = design_params(self.design, self.over)
        d = self.d
        hp = P["hinge"]
        if hp["kind"] == "round":
            hy, hz = -0.985 * hp["ecc"] * MM, 0.17 * hp["ecc"] * MM
        else:
            hy, hz = hp["y"][0] * MM, hp["z"][1] * MM
        d.qpos[self.qa["hy"]], d.qpos[self.qa["hz"]] = hy, hz
        rock = -P["servo_rock"] if P["servo_rock"] > 0 else 0.0
        b = BACKLASH_SERVO * MM / 2
        qs = (b - hy + TAN_A * hz) / (R_S * MM) - rock
        for side in "LR":
            d.qpos[self.qa[f"s{side}"]] = qs
            if f"rock{side}" in self.qa:
                d.qpos[self.qa[f"rock{side}"]] = rock
        self.servo_cmd = self.servo_target = 2 * self.calib * DEG

    # ------------------------------------------------------------------ helpers
    def q(self, n):
        return self.d.qpos[self.qa[n]] if n in self.qa else 0.0

    def v(self, n):
        return self.d.qvel[self.va[n]] if n in self.va else 0.0

    def site_pos(self, n):
        return self.d.site_xpos[self.site[n]]

    def tilt(self) -> float:
        """The auger's actual tilt, deg, outlet down positive (from the tube's axis in the world)."""
        R = self.d.xmat[self.m.body("auger").id].reshape(3, 3)
        a = R[:, 1]
        return math.degrees(math.atan2(-a[2], a[1]))

    def ideal_outlet(self, tilt_deg: float) -> np.ndarray:
        """Where the outlet would be at tilt_deg with no play and no compliance: turned about the nominal hinge."""
        p = np.array([AUGER_X, OUTLET_Y, AUGER_Z]) * MM - self.hinge0
        a = -tilt_deg * DEG
        c, s = math.cos(a), math.sin(a)
        return self.hinge0 + np.array([p[0], c * p[1] - s * p[2], s * p[1] + c * p[2]])

    def tendon_force(self, name: str) -> float:
        """Force in a limited tendon's limit constraint (N), 0 if it's not active."""
        tid = self.ten[name]
        d = self.d
        n = d.nefc
        sel = (d.efc_type[:n] == mujoco.mjtConstraint.mjCNSTR_LIMIT_TENDON) & (d.efc_id[:n] == tid)
        return float(np.sum(d.efc_force[:n][sel])) if sel.any() else 0.0

    def joint_limit_force(self, name: str) -> float:
        jid = self.j[name]
        d = self.d
        n = d.nefc
        sel = (d.efc_type[:n] == mujoco.mjtConstraint.mjCNSTR_LIMIT_JOINT) & (d.efc_id[:n] == jid)
        return float(np.sum(d.efc_force[:n][sel])) if sel.any() else 0.0

    # ------------------------------------------------------------------ drives
    def servo_torques(self):
        """Both servos: P-D on the output's angle, with a deadband, the torque-speed line and stall."""
        S = SERVO
        out = []
        for side in "LR":
            e = self.servo_cmd - self.q(f"s{side}")
            w = self.v(f"s{side}")
            e_db = math.copysign(max(abs(e) - S["db"], 0.0), e)
            tau = S["kp"] * e_db - S["kd"] * w
            lim = S["stall"] * (max(0.0, 1 - abs(w) / S["w0"]) if tau * w > 0 else 1.0)
            out.append(max(-lim, min(lim, tau)))
        return out

    def step(self, n: int = 1):
        d, A = self.d, self.act
        for _ in range(n):
            tl, tr = self.servo_torques()
            d.ctrl[A["servoL"]], d.ctrl[A["servoR"]] = tl, tr
            d.ctrl[A["stepper"]] = self.stepper_q
            d.ctrl[A["coil"]] = self.coil
            i = self.fit_id                       # the collar's contact damping, from the last step's state
            d.qfrc_applied[self.fit_cols] = ((-self.fit_c * d.ten_velocity[i]) * d.ten_J[self.fit_span[0]:self.fit_span[1]]
                                             if d.ten_length[i] > self.fit_gap else 0.0)
            mujoco.mj_step(self.m, d)

    def set_plate_cmd(self, deg: float):
        """The firmware's angle command for the plate (deg); the servo is told twice that, plus the calibration."""
        self.servo_target = 2 * (deg + self.calib) * DEG

    def settle(self, t: float, plate_deg: float | None = None, rec=None):
        if plate_deg is not None:
            self.set_plate_cmd(plate_deg)
            self.servo_cmd = self.servo_target
        self.run(t, rec=rec)

    def run(self, t: float, cmd_fn=None, rec=None, rec_every: float = 1e-3, step_fn=None, coil_fn=None):
        """Run for t seconds. cmd_fn(t) -> plate command (deg), sampled at 50 Hz like the firmware; step_fn(t) ->
        stepper angle (rad); coil_fn(t) -> coil force (N). rec(sim) is called every rec_every s."""
        dt = self.m.opt.timestep
        n = int(round(t / dt))
        every = max(1, int(round(rec_every / dt)))
        frame = int(round(0.02 / dt))
        t0 = self.d.time
        for i in range(n):
            tt = self.d.time - t0
            if cmd_fn is not None and i % frame == 0:
                self.set_plate_cmd(cmd_fn(tt))
                self.servo_cmd = self.servo_target
            if step_fn is not None:
                self.stepper_q = step_fn(tt)
            if coil_fn is not None:
                self.coil = coil_fn(tt)
            self.step()
            if rec is not None and i % every == 0:
                rec(self)

    def snapshot(self) -> dict:
        o = self.site_pos("outlet")
        return dict(t=self.d.time, tilt=self.tilt(), outlet=o.copy(), hy=self.q("hy"), hz=self.q("hz"),
                    hx=self.q("hx"), rockL=self.q("rockL"), rockR=self.q("rockR"))


# ----------------------------------------------------------------------------- calibration
def calibrate(design: str, dt: float, over: dict | None = None) -> float:
    """Like the plate's zero set in software at the test (full-build-plan job 5): with the plate commanded to 10 deg
    from below, the offset that makes it read 10 deg. Returns the offset (deg)."""
    s = Sim(design, dt, over=over)
    s.settle(0.6, 0.0)
    s.run(0.8, cmd_fn=lambda t: min(10.0, 20 * t))
    s.run(0.6, cmd_fn=lambda t: 10.0)
    return 10.0 - s.tilt()


# ----------------------------------------------------------------------------- 1. tilt
def sweep(design: str, dt: float, calib: float, rate: float, dwell: float = 0.6, lo=DOSING[0], hi=DOSING[1],
          snap: bool = False, ramp_back=True) -> dict:
    """Plate swept lo -> hi -> lo at `rate` deg/s (commands at 50 Hz). snap: the firmware's snap move."""
    s = Sim(design, dt, calib=calib)
    s.settle(0.6, lo)
    T = (hi - lo) / rate if not snap else 0.0
    log = []

    def cmd(t):
        if snap:
            return hi if t < dwell + 1.0 else lo
        if t < T:
            return lo + rate * t
        if t < T + dwell:
            return hi
        if t < 2 * T + dwell:
            return hi - rate * (t - T - dwell)
        return lo

    total = (2 * T + 2 * dwell) if not snap else 2 * (dwell + 1.0)
    t0 = s.d.time
    rec = lambda sim: log.append((sim.d.time, cmd(sim.d.time - t0), sim.tilt(),  # noqa: E731
                                  *sim.site_pos("outlet"), sim.q("hy"), sim.q("hz"), sim.q("rockL"),
                                  sim.tendon_force("meshAL") - sim.tendon_force("meshBL")))
    s.run(total, cmd_fn=cmd, rec=rec, rec_every=2e-3)
    a = np.array(log)
    a[:, 0] -= t0
    return dict(a=a, T=T, dwell=dwell, total=total, sim=s)


def analyse_sweep(res: dict, rate: float, lo=DOSING[0], hi=DOSING[1]) -> dict:
    """Tracking during a continuous sweep: how far the plate lags the command while it moves, at matching commands
    on the way up and down (that's lag, not where it stops: see staircase() for that)."""
    a, T, dwell = res["a"], res["T"], res["dwell"]
    s = res["sim"]
    t, cmd, tilt = a[:, 0], a[:, 1], a[:, 2]
    err = tilt - cmd
    out_err = np.array([np.linalg.norm(a[i, 3:6] - s.ideal_outlet(cmd[i])) for i in range(len(a))]) / MM
    edge = 3.0
    up = (t < T) & (cmd > lo + edge) & (cmd < hi - edge)
    dn = (t > T + dwell) & (t < 2 * T + dwell) & (cmd > lo + edge) & (cmd < hi - edge)
    lag = None
    if up.sum() > 5 and dn.sum() > 5:
        grid = np.linspace(lo + edge + 1, hi - edge - 1, 21)
        iu, idn = np.argsort(cmd[up]), np.argsort(cmd[dn])
        lag = float(np.max(np.abs(np.interp(grid, cmd[up][iu], tilt[up][iu]) - np.interp(grid, cmd[dn][idn], tilt[dn][idn]))))
    moving = up | dn
    return dict(rate_deg_s=rate, up_down_gap_while_moving_deg=r4(lag),
                tracking_error_while_moving_deg=dict(min=r4(err[moving].min()), max=r4(err[moving].max())),
                outlet_error_while_moving_mm_max=r4(out_err[moving].max()),
                hinge_y_mm=[r4(a[:, 6].min() / MM), r4(a[:, 6].max() / MM)],
                hinge_z_mm=[r4(a[:, 7].min() / MM), r4(a[:, 7].max() / MM)],
                mesh_force_N_5ms_mean=[r4(smooth(a[:, 9], 3).min()), r4(smooth(a[:, 9], 3).max())],
                mesh_force_N_peak=r4(a[:, 9].max()),
                mesh_load_reversed=bool(smooth(a[:, 9], 3).min() < -0.05 and a[:, 9].max() > 0.05))


def smooth(x, n):
    return np.convolve(x, np.ones(n) / n, mode="same") if len(x) > n else x


def staircase(design: str, dt: float, calib: float, rate: float | None, step: float = 5.0, dwell: float = 0.5,
              lo=DOSING[0], hi=DOSING[1]) -> dict:
    """Where the plate stops: lo -> hi in `step` deg moves and back, each move a firmware ramp at `rate` deg/s (None:
    a snap move, the firmware with SERVO_SPEED_DEG_PER_S = 0), then `dwell` s. The settled tilt and outlet at the end
    of each dwell, going up and coming down: their difference at the same command is the hysteresis."""
    s = Sim(design, dt, calib=calib)
    s.settle(0.6, lo)
    ups = list(np.arange(lo, hi + 1e-9, step))
    seq = ups + ups[-2::-1]
    rows = []
    cur = lo
    for k, a1 in enumerate(seq):
        if k > 0:
            a0 = cur
            dur = abs(a1 - a0) / rate if rate else 0.0
            s.run(dur + dwell, cmd_fn=(lambda t, a0=a0, a1=a1, dur=dur: a1 if dur == 0 or t >= dur else a0 + (a1 - a0) * t / dur))
        else:
            s.run(dwell, cmd_fn=lambda t: lo)
        cur = a1
        rows.append((a1, 1 if k < len(ups) else -1, s.tilt(), *s.site_pos("outlet"), s.q("hy"), s.q("hz"), s.q("rockL")))
    a = np.array(rows)
    res = {"commands_deg": [r4(x) for x in a[:, 0]], "direction": a[:, 1].astype(int).tolist(),
           "settled_tilt_error_deg": [r4(x) for x in a[:, 2] - a[:, 0]],
           "settled_outlet_error_mm": [r4(np.linalg.norm(a[i, 3:6] - s.ideal_outlet(a[i, 0])) / MM) for i in range(len(a))]}
    hy, oh = [], []
    for c in ups[1:-1]:
        iu = [i for i in range(len(a)) if a[i, 0] == c and a[i, 1] > 0][0]
        idn = [i for i in range(len(a)) if a[i, 0] == c and a[i, 1] < 0][0]
        hy.append(a[iu, 2] - a[idn, 2])
        oh.append(np.linalg.norm(a[iu, 3:6] - a[idn, 3:6]) / MM)
    err = a[:, 2] - a[:, 0]
    # the servo meshes' backlash there: BACKLASH_SERVO + 2 tan(a) x the centre distance's change (see tendons())
    bl = BACKLASH_SERVO + 2 * TAN_A * (a[:, 7] + (TAB_YC - SHAFT_Y) * MM * a[:, 8]) / MM
    res.update(rate_deg_s=rate, hysteresis_deg=r4(max(np.abs(hy))), outlet_hysteresis_mm=r4(max(oh)),
               settled_servo_backlash_mm=[r4(bl.min()), r4(bl.max())],
               settled_error_span_deg=r4(err.max() - err.min()),
               settled_hinge_y_mm=[r4(a[:, 6].min() / MM), r4(a[:, 6].max() / MM)],
               settled_hinge_z_mm=[r4(a[:, 7].min() / MM), r4(a[:, 7].max() / MM)],
               settled_servo_rock_deg=[r4(np.degrees(a[:, 8].min())), r4(np.degrees(a[:, 8].max()))])
    return res


def step_move(design: str, dt: float, calib: float, a0: float, a1: float, hold: float = 1.0,
              over: dict | None = None) -> dict:
    """A snap move a0 -> a1 (deg): overshoot, settling to 0.05 deg, and the outlet's travel past where it ends."""
    s = Sim(design, dt, over=over, calib=calib)
    s.settle(0.8, a0)
    log = []
    rec = lambda sim: log.append((sim.d.time, sim.tilt(), *sim.site_pos("outlet"), sim.q("hy"), sim.q("hz"),  # noqa: E731
                                  sim.tendon_force("meshAL") - sim.tendon_force("meshBL")))
    t0 = s.d.time
    s.run(hold, cmd_fn=lambda t: a1, rec=rec, rec_every=5e-4)
    a = np.array(log)
    a[:, 0] -= t0
    final = a[-200:, 1].mean()
    fo = a[-200:, 2:5].mean(0)
    dev = np.abs(a[:, 1] - final)
    inside = dev < 0.05
    ts = None
    for i in range(len(a)):
        if inside[i:].all():
            ts = a[i, 0]
            break
    sgn = 1 if a1 > a0 else -1
    over = max(0.0, float(np.max(sgn * (a[:, 1] - final))))
    odev = np.linalg.norm(a[:, 2:5] - fo, axis=1) / MM
    reach = np.nonzero(sgn * (a[:, 1] - final) >= 0)[0]
    t_reach = a[reach[0], 0] if len(reach) else a[-1, 0]
    late = a[:, 0] >= t_reach
    return dict(move_deg=[a0, a1], final_tilt_error_deg=r4(final - a1), overshoot_deg=r4(over),
                reach_s=r4(t_reach), settle_s_0p05deg=r4(ts),
                outlet_final_error_mm=r4(np.linalg.norm(fo - s.ideal_outlet(a1)) / MM),
                outlet_ringout_mm=r4(odev[late].max()),
                mesh_load_reversed=bool(a[:, 7].min() < -0.05 and a[:, 7].max() > 0.05),
                hinge_z_mm=[r4(a[:, 6].min() / MM), r4(a[:, 6].max() / MM)], trace=a)


# ----------------------------------------------------------------------------- 2. stepper
def stepper_run(design: str, dt: float, calib: float, rpm: float, direction: int, tilt: float = 15.0,
                revs_auger: float = 0.5, jam: bool = False) -> dict:
    """The stepper turning the auger at `rpm` (motor) with the 4 rev/s2 ramp, or against a jammed auger."""
    s = Sim(design, dt, calib=calib, jam="auger" if jam else None)
    cd_nominal = float((s.site_pos("pinion") - s.site_pos("gear_c"))[0])     # level, motor centred, nothing loaded
    s.settle(0.6, tilt)
    pin0 = s.site_pos("pinion").copy()
    gear0 = s.site_pos("gear_c").copy()
    out0 = s.site_pos("outlet").copy()
    R0 = s.d.xmat[s.m.body("plate").id].reshape(3, 3).copy()
    log = []
    w = rpm / 60 * 2 * math.pi
    acc = STEPPER["accel"] * 2 * math.pi
    if jam:
        T = 0.6
        step_fn = lambda t: direction * min(1.0, t / 0.2) * 0.12   # noqa: E731  (far past what the jam allows)
    else:
        ta = w / acc                          # 1 s to reach 240 rpm at 4 rev/s2
        travel = max(revs_auger * 2 * math.pi * R_A / R_P, w * (ta + 0.5))   # and at least 0.5 s at full speed
        T = travel / w + ta

        def step_fn(t):
            if t < ta:
                return direction * 0.5 * acc * t * t
            if t < T - ta:
                return direction * (0.5 * acc * ta * ta + w * (t - ta))
            tt = max(0.0, T - t)
            return direction * (travel - 0.5 * acc * tt * tt)

    def rec(sim):
        P = R0.T @ (sim.site_pos("pinion") - pin0) / MM
        Gc = R0.T @ (sim.site_pos("gear_c") - gear0) / MM
        lf = sim.d.ten_length[sim.ten["lift_front"]] / MM if "lift_front" in sim.ten else 0.0
        lr = sim.d.ten_length[sim.ten["lift_rear"]] / MM if "lift_rear" in sim.ten else 0.0
        log.append((sim.d.time, *P, *Gc, max(lf, lr), *(R0.T @ (sim.site_pos("outlet") - out0) / MM),
                    sim.tendon_force("meshC") - sim.tendon_force("meshD"),
                    sim.q("rot") * R_P / R_A + sim.q("spin"),
                    ((R0.T @ (sim.site_pos("pinion") - sim.site_pos("gear_c")))[0] - cd_nominal) / MM))
    s.run(T + 0.3, step_fn=step_fn, rec=rec, rec_every=1e-3)
    a = np.array(log)
    cd = (a[:, 1] - a[:, 4])                  # centre distance change: the pinion's x minus the gear's x
    lift_p = a[:, 3]
    out_d = np.linalg.norm(a[:, 8:11], axis=1)
    lifts = dict(clip_lift_mm_max=r4(a[:, 7].max())) if "lift_front" in s.ten else {}
    return dict(rpm=rpm, direction=direction, jam=jam, tilt_deg=tilt,
                pinion_lift_mm=dict(min=r4(lift_p.min()), max=r4(lift_p.max())),
                centre_distance_change_mm=dict(min=r4(cd.min()), max=r4(cd.max())),
                centre_distance_vs_design_mm=dict(min=r4(a[:, 13].min()), max=r4(a[:, 13].max())),
                gear_centre_move_mm_max=r4(np.max(np.linalg.norm(a[:, 4:7], axis=1))),
                tooth_force_N=dict(min=r4(a[:, 11].min()), max=r4(a[:, 11].max())),
                outlet_move_mm_max=r4(out_d.max()), **lifts,
                auger_lag_deg=r4(np.degrees(np.max(np.abs(a[:, 12]))) if not jam else None))


# ----------------------------------------------------------------------------- 3. taps
def tap_run(design: str, dt: float, calib: float, tilt: float = 15.0, over: dict | None = None,
            taps: int = 2, record: bool = False, force: float | None = None, stand: str | None = None) -> dict:
    """A burst of `taps` solenoid pulses (60 ms on, 150 ms off) with the auger stopped and the stepper unpowered
    holding nothing (trickle_tap de-energises it between moves): what reaches the outlet."""
    s = Sim(design, dt, over=over, calib=calib, stand=stand)
    s.settle(0.8, tilt)
    s.m.actuator_gainprm[s.act["stepper"], 0] = 0.0       # stepper de-energised
    s.m.actuator_biasprm[s.act["stepper"], 1] = 0.0
    s.m.actuator_biasprm[s.act["stepper"], 2] = 0.0
    s.run(0.2, cmd_fn=lambda t: tilt)
    F = SOLENOID["force"] if force is None else force
    on, off = SOLENOID["on"], SOLENOID["off"]
    out0 = s.site_pos("outlet").copy()
    tilt0 = s.tilt()
    R0 = s.d.xmat[s.m.body("plate").id].reshape(3, 3).copy()
    log = []
    sid = s.site["outlet"]
    vel = np.zeros(6)

    def rec(sim):
        mujoco.mj_objectVelocity(sim.m, sim.d, mujoco.mjtObj.mjOBJ_SITE, sid, vel, 0)
        log.append((sim.d.time, *(sim.site_pos("outlet") - out0), *vel[3:], sim.tilt() - tilt0,
                    sim.q("pu"), sim.q("hy"), sim.q("hz"), sim.q("hx"),
                    sim.tendon_force("meshAL") - sim.tendon_force("meshBL"),
                    max(sim.d.ten_length[sim.ten["lift_front"]], sim.d.ten_length[sim.ten["lift_rear"]])
                    if "lift_front" in sim.ten else 0.0, sim.q("su"), sim.q("sy"), sim.q("cr"),
                    (sim.tendon_force("lift_front") + sim.tendon_force("lift_rear")) if "lift_front" in sim.ten else 0.0))
    period = on + off
    s.run(taps * period + 0.1, cmd_fn=lambda t: tilt, coil_fn=lambda t: F if (t % period) < on and t < taps * period else 0.0,
          rec=rec, rec_every=dt)
    a = np.array(log)
    a[:, 0] -= a[0, 0]
    tt = a[:, 0]
    v = a[:, 4:7]
    acc = np.gradient(v, tt, axis=0)
    # band-limit to 2 kHz (a 4-sample moving average at 0.25 ms per sample would do 4 kHz); first order low-pass
    fc = 2000.0
    al = lowpass(acc, tt, fc)
    disp = np.linalg.norm(a[:, 1:4], axis=1) / MM
    an = np.linalg.norm(al, axis=1)
    an_raw = np.linalg.norm(acc, axis=1)
    rel = a[:, 1:4] @ R0                     # in the plate's frame: across, along the tube, normal
    res = dict(tilt_deg=tilt, coil_N=F,
               outlet_peak_accel_g=r4(an.max() / G), outlet_peak_accel_unfiltered_g=r4(an_raw.max() / G),
               outlet_peak_disp_um=r4(disp.max() * 1000),
               outlet_disp_um_plate_frame=[r4(1000 * np.abs(rel[:, k]).max() / MM) for k in range(3)],
               outlet_rms_accel_g_first_20ms=r4(np.sqrt(np.mean(an[(tt > 0) & (tt < 0.02 + on)] ** 2)) / G),
               tilt_change_deg_max=r4(np.abs(a[:, 7]).max()),
               hinge_move_mm=dict(y=r4((a[:, 9].max() - a[:, 9].min()) / MM), z=r4((a[:, 10].max() - a[:, 10].min()) / MM),
                                  x=r4((a[:, 11].max() - a[:, 11].min()) / MM)),
               mesh_force_N=[r4(a[:, 12].min()), r4(a[:, 12].max())],
               mesh_load_reversed=bool(a[:, 12].min() < -0.05 and a[:, 12].max() > 0.05),
               clip_lift_mm_max=r4(a[:, 13].max() / MM),
               clip_barb_force_N_max=r4(np.abs(a[:, 17]).max()),
               solenoid_slip_mm=dict(u=r4((a[:, 14].max() - a[:, 14].min()) / MM), y=r4((a[:, 15].max() - a[:, 15].min()) / MM)),
               collar_turn_deg=r4(np.degrees(a[:, 16].max() - a[:, 16].min())),
               plunger_travel_mm=r4(a[:, 8].max() / MM),
               settled_outlet_shift_um=r4(1000 * np.linalg.norm(a[-50:, 1:4].mean(0)) / MM))
    if record:
        res["trace"] = np.column_stack([tt, disp, an / G])
    return res


def lowpass(x, t, fc):
    y = np.zeros_like(x)
    if len(t) < 2:
        return x
    dt = t[1] - t[0]
    al = dt / (dt + 1 / (2 * math.pi * fc))
    y[0] = x[0]
    for i in range(1, len(x)):
        y[i] = y[i - 1] + al * (x[i] - y[i - 1])
    return y


# ----------------------------------------------------------------------------- 4. worst loads
def stall(design: str, dt: float, calib: float, where: str) -> dict:
    """The servos driven into a jam at stall. where = "base": commanded 10 deg below level, so the plate's slab lands
    on the Base (its -1 deg rest) and both servos push it down at stall; "outlet": the outlet held at 15 deg (a
    jammed cup) with the servos commanded 15 deg further down."""
    s = Sim(design, dt, calib=calib)
    if where == "outlet":
        s.settle(0.8, 15.0)
        jid = s.j["tilt"]
        q = s.d.qpos[s.qa["tilt"]]
        s.m.jnt_range[jid] = [s.m.jnt_range[jid][0], q]          # a jam: the plate can't go further down
        target = 30.0
    else:
        s.settle(0.8, 2.0)
        target = -10.0
    h0 = np.array([s.q("hy"), s.q("hz"), s.q("hx")])
    out0 = s.site_pos("outlet").copy()
    log = []

    def rec(sim):
        f = {k: sim.tendon_force(k) for k in ("meshAL", "meshBL", "meshAR", "meshBR")}
        hz_up = sim.joint_limit_force("hz") if "hz" in sim.j and sim.m.jnt_limited[sim.j["hz"]] else 0.0
        hr = sim.tendon_force("hinge_round") if "hinge_round" in sim.ten else 0.0
        rk = sim.joint_limit_force("rockL") if "rockL" in sim.j else 0.0
        tq = sim.servo_torques()
        log.append((sim.d.time, sim.q("hy"), sim.q("hz"), sim.q("hx"), f["meshAL"] + f["meshAR"], f["meshBL"] + f["meshBR"],
                    hz_up, hr, rk, sim.q("rockL"), tq[0], *(sim.site_pos("outlet") - out0), sim.tilt()))
    s.run(1.2, cmd_fn=lambda t: target, rec=rec, rec_every=1e-3)
    a = np.array(log)
    late = a[-300:]
    tooth = max(late[:, 4].mean(), late[:, 5].mean())     # N, both meshes together (tangential, at the pitch line)
    return dict(where=where, servo_torque_Nm=r4(np.abs(late[:, 10]).mean()),
                tooth_force_each_N=r4(tooth / 2), separating_each_N=r4(tooth / 2 * TAN_A),
                hinge_pin_moved_mm=dict(y=r4((late[:, 1].mean() - h0[0]) / MM), z=r4((late[:, 2].mean() - h0[1]) / MM),
                                        x=r4((late[:, 3].mean() - h0[2]) / MM)),
                hinge_z_mm_at_stall=r4(late[:, 2].mean() / MM),
                cap_or_hole_force_N=r4(max(late[:, 6].mean(), late[:, 7].mean())),
                servo_tab_hook_force_N=r4(abs(late[:, 8].mean()) / (TAB_SPAN * MM)) if "rockL" in s.j else None,
                servo_case_rock_deg=r4(np.degrees(late[:, 9].mean())),
                outlet_moved_mm=r4(np.linalg.norm(late[:, 11:14].mean(0)) / MM),
                tilt_at_stall_deg=r4(late[:, 14].mean()))


# ----------------------------------------------------------------------------- helpers
def r4(x):
    if x is None:
        return None
    if isinstance(x, (float, np.floating)) and not np.isfinite(x):
        return None
    return float(round(float(x), 4))


def strip(d):
    """Drop numpy traces before JSON."""
    if isinstance(d, dict):
        return {k: strip(v) for k, v in d.items() if k not in ("trace", "a", "sim")}
    if isinstance(d, list):
        return [strip(v) for v in d]
    return d


# ----------------------------------------------------------------------------- 5. the stand
def stand_run(design: str, dt: float, calib: float, kind: str, quick: bool = False) -> dict:
    """The doser on its three legs, bolted or pinned: settle, a firmware sweep 0 -> 30 -> 0 deg, a tap burst at 15 deg,
    then a 2 N sideways knock at the Base (an arm's or a person's brush) held 0.3 s and let go. The outlet's place over
    the balance is tracked with a point fixed to the Base at the outlet (the stand's own share; the doser's moving
    parts add what the fixed-Base runs show)."""
    s = Sim(design, dt, calib=calib, stand=kind)
    b = s.m.body("stand_base").id
    p_loc = np.array([AUGER_X, OUTLET_Y, AUGER_Z]) * MM

    def base_pt():
        return s.d.xpos[b] + s.d.xmat[b].reshape(3, 3) @ p_loc

    s.settle(1.0, 0.0)
    ref = base_pt().copy()
    log = []
    phase = [""]
    rec = lambda sim: log.append((sim.d.time, *((base_pt() - ref) / MM), {"sweep": 0, "tap": 1, "knock": 2, "rest": 3}[phase[0]]))  # noqa: E731
    phase[0] = "sweep"
    rate = 30.0
    T = 30.0 / rate
    s.run(2 * T + 0.6, cmd_fn=lambda t: min(30.0, rate * t) if t < T + 0.3 else max(0.0, 30.0 - rate * (t - T - 0.3)),
          rec=rec, rec_every=2e-3)
    after_sweep = (base_pt() - ref) / MM
    phase[0] = "tap"
    s.run(0.5, cmd_fn=lambda t: min(15.0, 30 * t), rec=rec, rec_every=2e-3)
    period = SOLENOID["on"] + SOLENOID["off"]
    s.run(2 * period + 0.2, cmd_fn=lambda t: 15.0,
          coil_fn=lambda t: SOLENOID["force"] if (t % period) < SOLENOID["on"] and t < 2 * period else 0.0,
          rec=rec, rec_every=1e-3)
    after_tap = (base_pt() - ref) / MM
    phase[0] = "knock"
    for direction in ((1, 0, 0), (0, 1, 0)):
        s.d.xfrc_applied[b, :3] = 2.0 * np.array(direction)
        s.run(0.3, cmd_fn=lambda t: 15.0, rec=rec, rec_every=2e-3)
        s.d.xfrc_applied[b, :3] = 0.0
        phase[0] = "rest"
        s.run(0.4, cmd_fn=lambda t: 15.0, rec=rec, rec_every=2e-3)
        phase[0] = "knock"
    a = np.array(log)
    after_knock = (base_pt() - ref) / MM

    def pp(sel):
        x = a[sel, 1:4]
        return r4(float(np.max(np.linalg.norm(x - x.mean(0), axis=1)))) if len(x) else None

    return dict(stand=kind,
                sweep_outlet_move_mm=dict(max=r4(np.max(np.linalg.norm(a[a[:, 4] == 0, 1:4], axis=1))),
                                          left_after_mm=r4(np.linalg.norm(after_sweep))),
                tap_outlet_move_mm=dict(max=r4(np.max(np.linalg.norm(a[a[:, 4] == 1, 1:4] - a[a[:, 4] == 1, 1:4][0], axis=1))),
                                        left_after_mm=r4(np.linalg.norm(after_tap - after_sweep))),
                knock_2N_outlet_move_mm=dict(max=r4(np.max(np.linalg.norm(a[a[:, 4] >= 2, 1:4] - after_tap, axis=1))),
                                             left_after_mm=r4(np.linalg.norm(after_knock - after_tap)),
                                             left_after_xyz_mm=[r4(v) for v in (after_knock - after_tap)]),
                trace=a[::5])


# ----------------------------------------------------------------------------- jobs (each returns JSON-able data)
def rl(x, nd: int = 5) -> list:
    """A trace for the JSON: rounded, as nested lists."""
    return np.round(np.asarray(x, dtype=float), nd).tolist()


def job(kind: str, design: str, dt: float, calib: float, **kw) -> dict:
    t0 = time.time()
    SIMS.clear()
    if kind == "sweep":
        r = sweep(design, dt, calib, kw["rate"])
        out = analyse_sweep(r, kw["rate"])
        a = r["a"]
        k = max(1, len(a) // 300)
        s = r["sim"]
        oe = np.array([(a[i, 3:6] - s.ideal_outlet(a[i, 1])) / MM for i in range(0, len(a), k)])
        out["trace"] = dict(t=rl(a[::k, 0]), cmd=rl(a[::k, 1]), tilt=rl(a[::k, 2]), outlet_err=rl(oe), mesh=rl(a[::k, 9]))
    elif kind == "stairs":
        out = staircase(design, dt, calib, kw["rate"], kw.get("step", 5.0))
    elif kind == "breakdown":                 # a snap move with plays taken out; the plate is zeroed again first
        cal_b = calibrate(design, dt, kw["over"])
        out = step_move(design, dt, cal_b, kw["a0"], kw["a1"], over=kw["over"])
        out.pop("trace")
        out["calibration_offset_deg"] = r4(cal_b)
    elif kind == "step":
        out = step_move(design, dt, calib, kw["a0"], kw["a1"])
        tr = out.pop("trace")
        k = max(1, len(tr) // 300)
        out["trace"] = dict(t=rl(tr[::k, 0]), tilt=rl(tr[::k, 1]))
    elif kind == "stepper":
        out = stepper_run(design, dt, calib, kw["rpm"], kw["direction"], kw.get("tilt", 15.0), jam=kw.get("jam", False))
    elif kind == "tap":
        out = tap_run(design, dt, calib, kw.get("tilt", 15.0), kw.get("over"), taps=kw.get("taps", 2),
                      record=kw.get("record", False), force=kw.get("force"))
        if "trace" in out:
            tr = out.pop("trace")
            sel = tr[:, 0] < 0.25
            k = max(1, sel.sum() // 1500)
            n = sel.sum() // k * k
            w = tr[sel][:n].reshape(-1, k, tr.shape[1])        # windows of k samples: each one's peak
            out["trace"] = dict(t=rl(w[:, 0, 0]), disp_um=rl(1000 * w[:, :, 1].max(1)), acc_g=rl(w[:, :, 2].max(1)))
    elif kind == "stall":
        out = stall(design, dt, calib, kw["where"])
    elif kind == "stand":
        out = stand_run(design, dt, calib, kw["stand"])
        tr = out.pop("trace")
        out["trace"] = dict(t=rl(tr[:, 0]), d=rl(tr[:, 1:4]), phase=[int(v) for v in tr[:, 4]])
    elif kind == "calib":
        out = dict(offset_deg=calibrate(design, dt))
    else:
        raise ValueError(kind)
    out["_case"] = dict(kind=kind, design=design, dt=dt, **{k: v for k, v in kw.items()})
    out["_wall_s"] = round(time.time() - t0, 1)
    if any(unstable(sm) for sm in SIMS):
        out["UNSTABLE"] = True                # MuJoCo reset a run: don't trust this case
    SIMS.clear()
    return out


def run_jobs(jobs: list, workers: int = 2) -> list:
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(job, *j[:4], **j[4]) for j in jobs]
        out = []
        for j, fu in zip(jobs, futs):
            r = fu.result()
            print(f"  {j[0]:8s} {j[1]:4s} {json.dumps({k: v for k, v in j[4].items() if k != 'over'})} "
                  f"{json.dumps(j[4].get('over')) if j[4].get('over') is not None else ''} {r['_wall_s']} s"
                  f"{'  UNSTABLE: MuJoCo reset this run' if r.get('UNSTABLE') else ''}", flush=True)
            out.append(r)
    return out


COLLARS = {"screw clamp": {"kind": "clamped"},
           "U-clip 0": {"kind": "clip", "close": 0.0},
           "U-clip 0.3": {"kind": "clip", "close": 0.3},
           "U-clip 0.6": {"kind": "clip", "close": 0.6}}
SOL_MOUNTS = {"screwed": None, "pegs + strap": dict(u=0.03, w=0.03, y=0.10)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="short runs: checks that every case runs")
    ap.add_argument("--figures", action="store_true", help="only redraw the figures from results.json")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--only", default="", help="comma-separated: tilt,stepper,taps,worst,stand,dt")
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    res_path = OUT / ("results-quick.json" if args.quick else "results.json")
    if args.figures:
        figures(json.loads(res_path.read_text()))
        return
    only = set(args.only.split(",")) if args.only else {"tilt", "stepper", "taps", "worst", "stand", "dt"}
    q = args.quick
    DT, DT_TAP = 5e-5, 1e-5
    t_start = time.time()
    results = json.loads(res_path.read_text()) if (args.only and res_path.exists()) else {}
    results["model"] = model_summary()
    print("calibrating", flush=True)
    cal = {d: job("calib", d, DT, 0.0)["offset_deg"] for d in DESIGNS}
    results["calibration_offset_deg"] = {d: r4(v) for d, v in cal.items()}
    designs = list(DESIGNS)

    if "tilt" in only:
        print("1. tilt", flush=True)
        jobs = []
        for d in designs:
            for rate in ((30.0,) if q else (5.0, 30.0, None)):
                jobs.append(("stairs", d, DT, cal[d], dict(rate=rate, step=10.0 if q else 5.0)))
            for rate in ((30.0,) if q else (5.0, 30.0, 60.0)):
                jobs.append(("sweep", d, DT, cal[d], dict(rate=rate)))
            for a0, a1 in (((0.0, 15.0),) if q else ((0.0, 15.0), (15.0, 0.0), (0.0, 30.0), (30.0, 0.0), (10.0, 11.0), (11.0, 10.0))):
                jobs.append(("step", d, DT, cal[d], dict(a0=a0, a1=a1)))
        # where the changed doser's extra snap overshoot comes from: the 0 -> 15 deg snap with plays taken out
        held = {**DESIGNS["arm"]["hinge"], "z": (0.199, 0.20)}          # the hinge pins held up at their caps
        for name, over in ((("hinge pins held at the caps", {"hinge": held}),) if q else
                           (("hinge pins held at the caps", {"hinge": held}), ("servo cases screwed", {"servo_rock": 0.0}),
                            ("motor screwed", {"motor": None}),
                            ("all three", {"hinge": held, "servo_rock": 0.0, "motor": None}))):
            jobs.append(("breakdown", "arm", DT, cal["arm"], dict(a0=0.0, a1=15.0, over=over, play=name)))
        out = run_jobs(jobs, args.workers)
        results["tilt"] = {d: dict(stairs=[r for r in out if r["_case"]["design"] == d and r["_case"]["kind"] == "stairs"],
                                   sweeps=[r for r in out if r["_case"]["design"] == d and r["_case"]["kind"] == "sweep"],
                                   steps=[r for r in out if r["_case"]["design"] == d and r["_case"]["kind"] == "step"])
                           for d in designs}
        results["tilt"]["arm"]["snap_with_plays_removed"] = [r for r in out if r["_case"]["kind"] == "breakdown"]
        save(results, res_path)

    if "stepper" in only:
        print("2. stepper", flush=True)
        jobs = []
        for d in designs:
            for rpm, dr in (((60.0, 1),) if q else ((60.0, 1), (60.0, -1), (240.0, 1), (240.0, -1))):
                jobs.append(("stepper", d, DT, cal[d], dict(rpm=rpm, direction=dr)))
            for dr in ((1,) if q else (1, -1)):
                jobs.append(("stepper", d, DT, cal[d], dict(rpm=0.0, direction=dr, jam=True)))
        out = run_jobs(jobs, args.workers)
        results["stepper"] = {d: [r for r in out if r["_case"]["design"] == d] for d in designs}
        save(results, res_path)

    if "taps" in only:
        print("3. taps", flush=True)
        jobs = []
        for d in designs:
            for cn, c in COLLARS.items():
                for sn, sm in SOL_MOUNTS.items():
                    if q and not ((d == "193" and cn == "screw clamp" and sn == "screwed") or
                                  (d == "arm" and cn == "U-clip 0" and sn == "pegs + strap")):
                        continue
                    native = (d == "193" and cn == "screw clamp" and sn == "screwed") or \
                             (d == "arm" and cn == "U-clip 0" and sn == "pegs + strap")
                    jobs.append(("tap", d, DT_TAP, cal[d], dict(tilt=15.0, over={"collar": c, "solenoid": sm},
                                                                taps=1 if q else 2, record=native,
                                                                collar=cn, mount=sn)))
        if not q:
            for name, over in (("U-clip 0, C-clip lift 0.05", {"clip_lift": 0.05}),
                               ("U-clip 0.6, C-clip lift 0.05", {"collar": {"kind": "clip", "close": 0.6}, "clip_lift": 0.05})):
                jobs.append(("tap", "arm", DT_TAP, cal["arm"], dict(tilt=15.0, over=over, taps=2, collar=name,
                                                                    mount="pegs + strap", note="a fix tried")))
        out = run_jobs(jobs, args.workers)
        results["taps"] = out
        save(results, res_path)

    if "worst" in only:
        print("4. worst loads", flush=True)
        jobs = []
        for d in designs:
            for w in (("base",) if q else ("base", "outlet")):
                jobs.append(("stall", d, DT, cal[d], dict(where=w)))
            for cn in (("screw clamp",) if d == "193" else ("U-clip 0", "U-clip 0.6")):
                jobs.append(("tap", d, DT_TAP, cal[d], dict(tilt=FULL_TILT, over={"collar": COLLARS[cn]}, taps=1 if q else 2,
                                                            collar=cn)))
            jobs.append(("tap", d, DT_TAP, cal[d], dict(tilt=FULL_TILT, taps=1, force=2 * SOLENOID["force"],
                                                        collar="design", note="coil force doubled")))
        out = run_jobs(jobs, args.workers)
        results["worst"] = out
        save(results, res_path)

    if "stand" in only:
        print("5. stand", flush=True)
        jobs = [("stand", "193", DT_TAP, cal["193"], dict(stand="bolted")),
                ("stand", "arm", DT_TAP, cal["arm"], dict(stand="pinned"))]
        if not q:
            jobs += [("stand", "arm", DT_TAP, cal["arm"], dict(stand="pinned+friction")),
                     ("stand", "arm", DT_TAP, cal["arm"], dict(stand="bolted"))]
        out = run_jobs(jobs, args.workers)
        results["stand"] = out
        results["stand_envelope"] = stand_envelope()
        save(results, res_path)

    if "dt" in only and not q:
        print("6. timestep check (dt / 2)", flush=True)
        jobs = []
        for d in designs:
            jobs.append(("calib", d, DT / 2, 0.0, {}))
            jobs.append(("stairs", d, DT / 2, cal[d], dict(rate=None, step=5.0)))
            jobs.append(("stairs", d, DT / 2, cal[d], dict(rate=30.0, step=5.0)))
            jobs.append(("sweep", d, DT / 2, cal[d], dict(rate=30.0)))
            jobs.append(("step", d, DT / 2, cal[d], dict(a0=0.0, a1=15.0)))
            jobs.append(("stall", d, DT / 2, cal[d], dict(where="base")))
            jobs.append(("stepper", d, DT / 2, cal[d], dict(rpm=0.0, direction=1, jam=True)))
            jobs.append(("stepper", d, DT / 2, cal[d], dict(rpm=60.0, direction=1)))
        native = {"193": {"collar": COLLARS["screw clamp"], "solenoid": None},
                  "arm": {"collar": COLLARS["U-clip 0"], "solenoid": SOL_MOUNTS["pegs + strap"]}}
        for d in designs:
            jobs.append(("tap", d, DT_TAP / 2, cal[d], dict(tilt=15.0, over=native[d], taps=2)))
        jobs.append(("stand", "arm", DT_TAP / 2, cal["arm"], dict(stand="pinned")))
        jobs.append(("stand", "arm", DT_TAP / 2, cal["arm"], dict(stand="pinned+friction")))
        jobs.append(("stand", "arm", DT_TAP / 2, cal["arm"], dict(stand="bolted")))
        out = run_jobs(jobs, args.workers)
        for r in out:                         # the numbers are what's compared; the traces are in the main runs
            r.pop("trace", None)
        results["timestep_check"] = out
        save(results, res_path)
    results["wall_time_s"] = round(time.time() - t_start, 1)
    bad = [r["_case"] for sec in results.values() for r in (sec if isinstance(sec, list) else
           [x for v in sec.values() for x in (v if isinstance(v, list) else sum(v.values(), []) if isinstance(v, dict) else [])]
           if isinstance(sec, dict) and sec and all(isinstance(v, (list, dict)) for v in sec.values()) else [])
           if isinstance(r, dict) and r.get("UNSTABLE")]
    results["unstable_runs"] = bad
    if bad:
        print(f"WARNING: {len(bad)} runs went unstable; see unstable_runs in {res_path.name}", flush=True)
    save(results, res_path)
    figures(results, "doser_sim-quick.png" if q else "doser_sim.png")


def save(results: dict, path: pathlib.Path) -> None:
    """Indented, with each list of numbers on one line (traces stay compact)."""
    import re
    s = json.dumps(results, indent=1)
    s = re.sub(r"\[\s*([-0-9.eE+,\s]+?)\s*\]", lambda mo: "[" + ", ".join(v.strip() for v in mo.group(1).split(",")) + "]", s)
    path.write_text(s + "\n")


def plate_group(design: str) -> dict:
    """The tilting group (the plate body and everything on it) in the model: mass, centre of mass, moment at level."""
    s = Sim(design, 5e-5)
    b = s.m.body("plate").id
    mass = float(s.m.body_subtreemass[b])
    c = s.d.subtree_com[b] / MM
    return dict(mass_g=r4(mass * 1e3), com_behind_hinge_mm=r4(HINGE_Y - c[1]), com_above_hinge_mm=r4(c[2] - HINGE_Z),
                moment_at_level_Nm=r4(mass * G * (HINGE_Y - c[1]) * MM))


def model_summary() -> dict:
    return dict(
        plate_group={d: plate_group(d) for d in DESIGNS},
        frame="level frame of ../arm-doser/arm_doser.py: x across, y to the outlet, z up; mm",
        hinge_axis_yz_mm=[HINGE_Y, HINGE_Z], auger_axis_xz_mm=[AUGER_X, AUGER_Z], outlet_y_mm=OUTLET_Y,
        dosing_range_deg=list(DOSING), full_tilt_deg=FULL_TILT,
        servo=SERVO, stepper=STEPPER, solenoid=SOLENOID, auger_load_Nm=AUGER_LOAD,
        backlash_mm=dict(servo_mesh=BACKLASH_SERVO, stepper_mesh=BACKLASH_STEP),
        stiffness=dict(c_clip_N_per_m=K_CLIP, collar_on_tube_N_per_m=K_FIT, stop_time_constant_s=TC_STOP,
                       plunger_hit_time_constant_s=TC_HIT),
        designs={k: {kk: vv for kk, vv in v.items()} for k, v in DESIGNS.items()},
        collar_clearance_mm={k: r4(collar_clearance(c.get("close", 0.0))) if c["kind"] == "clip" else 0.0
                             for k, c in COLLARS.items()},
        masses_g=dict(plate_193=PLATE_193["g"], plate_arm=PLATE_ARM["g"], auger=AUGER_G, powder=POWDER_G,
                      stepper=STEPPER_G, servo=SERVO_G, solenoid_body=SOL_BODY_G, plunger=PLUNGER_G, collar=COLLAR_G))


# ----------------------------------------------------------------------------- figures
BLUE, ORANGE, INK, INK2, GRID, GRAY = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6", "#b3b3b3"
COL = {"193": BLUE, "arm": ORANGE}
LBL = {"193": "#193 (screws)", "arm": "changed (snaps)"}


def native_tap(R: dict, d: str) -> dict | None:
    want = ("screw clamp", "screwed") if d == "193" else ("U-clip 0", "pegs + strap")
    return next((r for r in R.get("taps", []) if r["_case"]["design"] == d and
                 (r["_case"].get("collar"), r["_case"].get("mount")) == want), None)


def figures(R: dict, out_name: str = "doser_sim.png") -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 8.5, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "text.color": INK, "axes.titlesize": 9.5, "axes.titleweight": "bold",
                         "legend.frameon": False, "legend.fontsize": 7.5})
    fig, axs = plt.subplots(2, 3, figsize=(15, 8.6))

    def clean(ax, grid="y"):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis=grid, color=GRID, lw=0.8)
        ax.set_axisbelow(True)

    # (a) where the plate stops: settled error after snap moves up and down the dosing range
    ax = axs[0, 0]
    how = "snap moves of 5 deg"
    for d in ("193", "arm"):
        sts = R.get("tilt", {}).get(d, {}).get("stairs", [])
        st = next((x for x in sts if x["rate_deg_s"] is None), sts[0] if sts else None)   # --quick has no snap run
        if not st:
            continue
        if st["rate_deg_s"] is not None:
            how = f"{st['rate_deg_s']:g} deg/s moves of {st['_case'].get('step', 0):g} deg"
        c = np.array(st["commands_deg"])
        e = np.array(st["settled_tilt_error_deg"])
        dr = np.array(st["direction"])
        ax.plot(c[dr > 0], e[dr > 0], "-o", color=COL[d], lw=2, ms=5, mec="white", mew=1.5,
                label=f"{LBL[d]}, going up")
        ax.plot(c[dr < 0], e[dr < 0], "--o", color=COL[d], lw=1.2, ms=5, mfc="white", mew=1.5,
                label=f"{LBL[d]}, coming down")
    ax.axhline(0, color=INK2, lw=0.6)
    ax.set_xlabel(f"commanded tilt (deg), {how}")
    ax.set_ylabel("settled tilt - command (deg)")
    ax.set_title("1. Tilt: where the plate stops")
    ax.legend(loc="best")
    clean(ax)

    # (b) a snap move
    ax = axs[0, 1]
    for d in ("193", "arm"):
        st = next((x for x in R.get("tilt", {}).get(d, {}).get("steps", []) if x["move_deg"] == [0.0, 15.0]), None)
        if st:
            ax.plot(1000 * np.array(st["trace"]["t"]), st["trace"]["tilt"], color=COL[d], lw=2, label=LBL[d])
    ax.axhline(15, color=INK2, lw=0.6, ls=":")
    ax.set_xlim(0, 350)
    ax.set_xlabel("time after the command (ms)")
    ax.set_ylabel("tilt (deg)")
    ax.set_title("1. Tilt: a snap move, 0 to 15 deg")
    ax.legend(loc="lower right")
    clean(ax)

    # (c) outlet movement per function, dot plot on a log axis
    ax = axs[0, 2]
    rows = []

    def get_stairs(d, rate=None):
        return next((x for x in R.get("tilt", {}).get(d, {}).get("stairs", []) if x["rate_deg_s"] == rate), {})

    def get_step(d):
        return next((x for x in R.get("tilt", {}).get(d, {}).get("steps", []) if x["move_deg"] == [0.0, 15.0]), {})

    def stepper(d, jam):
        xs = [x.get("outlet_move_mm_max") or 0 for x in R.get("stepper", {}).get(d, []) if bool(x["_case"].get("jam")) == jam]
        return max(xs) if xs else None

    def stall_(d):
        return next((x.get("outlet_moved_mm") for x in R.get("worst", []) if x["_case"]["design"] == d and
                     x["_case"]["kind"] == "stall" and x["where"] == "base"), None)

    def stand_(d):
        k = "bolted" if d == "193" else "pinned"
        return next((x["knock_2N_outlet_move_mm"]["max"] for x in R.get("stand", []) if
                     x["_case"]["design"] == d and x["stand"] == k), None)

    def tap_(d):
        t = native_tap(R, d)
        return t["outlet_peak_disp_um"] / 1000 if t else None

    rows = [("tilt: up vs down, 30 deg/s (firmware)", lambda d: get_stairs(d, 30.0).get("outlet_hysteresis_mm")),
            ("tilt: ring-out after a 15 deg snap", lambda d: get_step(d).get("outlet_ringout_mm")),
            ("stepper turning (60, 240 rpm)", lambda d: stepper(d, False)),
            ("stepper against a jammed auger", lambda d: stepper(d, True)),
            ("tap at 15 deg (peak)", tap_),
            ("servos stalled on the Base", stall_),
            ("stand: 2 N knock (#193 bolted, changed pinned)", stand_)]
    y = np.arange(len(rows))[::-1]
    for k, (name, fn) in enumerate(rows):
        for d, dy in (("193", 0.14), ("arm", -0.14)):
            v = fn(d)
            if v is None:
                continue
            lab = f"{v:.3g}" if v >= 1e-3 else "< 0.001"
            v = max(v, 1e-3)
            ax.plot([1e-3, v], [y[k] + dy] * 2, color=COL[d], lw=1, alpha=0.5)
            ax.plot(v, y[k] + dy, "o", color=COL[d], ms=7, mec="white", mew=1.5,
                    label=LBL[d] if k == 0 else None)
            ax.text(v * 1.25, y[k] + dy, lab, va="center", fontsize=7, color=INK)
    ax.set_xscale("log")
    ax.set_xlim(1e-3, 30)
    ax.set_yticks(y, [r[0] for r in rows])
    ax.set_xlabel("outlet movement (mm, log scale)")
    ax.set_title("Outlet movement, by function")
    ax.legend(loc="upper right", bbox_to_anchor=(1.0, -0.13), ncol=2)
    clean(ax, "x")

    # (d) a tap, outlet acceleration
    ax = axs[1, 0]
    for d in ("arm", "193"):                  # #193 on top: both peak at the same instant
        t = native_tap(R, d)
        if t and "trace" in t:
            ax.plot(1000 * np.array(t["trace"]["t"]), t["trace"]["acc_g"], color=COL[d], lw=1.2 if d == "arm" else 0.9,
                    label="#193: clamp, screws" if d == "193" else "changed: U-clip, pegs")
    h, lab = ax.get_legend_handles_labels()
    ax.legend(h[::-1], lab[::-1], loc="upper right")
    ax.set_xlim(0, 25)
    ax.set_xlabel("time from the coil switching on (ms)")
    ax.set_ylabel("outlet acceleration (g, 2 kHz low-pass)")
    ax.set_title("3. Taps: the first tap at 15 deg, at the outlet")
    clean(ax)

    # (e) taps: what reaches the outlet, #193, the changed doser and the fixes tried (two measures, two axes)
    ss = axs[1, 1].get_subplotspec()
    axs[1, 1].remove()
    sub = ss.subgridspec(1, 2, wspace=0.08)
    ea = fig.add_subplot(sub[0])
    eb = fig.add_subplot(sub[1], sharey=ea)
    gap = R.get("model", {}).get("collar_clearance_mm", {})

    def tap_case(d, collar, mount="pegs + strap"):
        return next((r for r in R.get("taps", []) if r["_case"]["design"] == d and r["_case"].get("collar") == collar
                     and r["_case"].get("mount") == mount), None)

    cases = [("#193: screw clamp", tap_case("193", "screw clamp", "screwed"), BLUE),
             (f"changed: U-clip ({gap.get('U-clip 0', 0.2):.2f} gap)", tap_case("arm", "U-clip 0"), ORANGE),
             ("  with a screw clamp", tap_case("arm", "screw clamp"), GRAY),
             (f"  U-clip 0.3 ({gap.get('U-clip 0.3', 0.15):.2f} gap)", tap_case("arm", "U-clip 0.3"), GRAY),
             (f"  U-clip 0.6 ({gap.get('U-clip 0.6', 0.1):.2f} gap)", tap_case("arm", "U-clip 0.6"), GRAY),
             ("  U-clip 1.3 (no gap)", tap_case("arm", "U-clip 1.3 (no gap)"), GRAY),
             ("  C-clip lift 0.05", tap_case("arm", "U-clip 0, C-clip lift 0.05"), GRAY),
             ("  U-clip 0.6, lift 0.05", tap_case("arm", "U-clip 0.6, C-clip lift 0.05"), GRAY)]
    cases = [c for c in cases if c[1]]
    yy = np.arange(len(cases))[::-1]
    for axx, key, xl in ((ea, "outlet_peak_accel_g", "peak acceleration (g)"),
                         (eb, "outlet_peak_disp_um", "peak movement (um)")):
        vals = [c[1][key] for c in cases]
        axx.barh(yy, vals, 0.62, color=[c[2] for c in cases])
        for yv, v in zip(yy, vals):
            axx.text(v, yv, f" {v:.0f}", va="center", fontsize=7, color=INK)
        axx.set_xlabel(xl)
        axx.set_xlim(0, max(vals) * 1.3)
        clean(axx, "x")
    ea.set_yticks(yy, [c[0] for c in cases])
    plt.setp(eb.get_yticklabels(), visible=False)
    ea.set_title("3. Taps at 15 deg: what reaches the outlet", loc="left")
    ea.text(0.0, -0.2, "grey: the changed doser with one fix tried", transform=ea.transAxes, fontsize=7, color=INK2)

    # (f) the stand
    ax = axs[1, 2]
    style = {"bolted": (BLUE, "-", "legs bolted"), "pinned": (ORANGE, "-", "legs pinned, frictionless pins"),
             "pinned+friction": (ORANGE, "--", "legs pinned, pins with friction")}
    shown = set()
    for r in R.get("stand", []):
        d, kind = r["_case"]["design"], r["stand"]
        if d != "arm" or kind in shown:
            continue
        shown.add(kind)
        tr = r["trace"]
        t = np.array(tr["t"])
        dd = np.linalg.norm(np.array(tr["d"]), axis=1)
        colr, ls, lab = style[kind]
        ax.plot(t, dd, lw=1.6, color=colr, ls=ls, label=lab)
        if kind == "pinned":
            ph = np.array(tr["phase"])
            for k, name in ((0, "sweep 0-30-0"), (1, "2 taps"), (2, "2 N knocks")):
                sel = t[ph == k] if k < 2 else t[ph >= 2]
                if len(sel):
                    ax.axvspan(sel.min(), sel.max(), color=GRID, alpha=0.5 if k % 2 == 0 else 0.0, lw=0)
                    ax.text(0.5 * (sel.min() + sel.max()), 0.98, name, transform=ax.get_xaxis_transform(),
                            ha="center", va="top", fontsize=7, color=INK2)
    env = R.get("stand_envelope", {}).get("outlet_max_mm")
    if env:
        ax.set_ylim(-0.05, 2.5 * env)
        ax.axhline(2 * env, color=INK2, lw=0.8, ls=":")
        ax.text(ax.get_xlim()[0], 2 * env, f" the pins' play, edge to edge: {2 * env:.2f} mm", va="bottom", fontsize=7,
                color=INK2)
    ax.set_xlabel("time (s)")
    ax.set_ylabel("outlet over the balance, moved (mm)")
    ax.set_title("5. The stand (changed doser)")
    ax.legend(loc="center left", fontsize=7)
    clean(ax)
    fig.suptitle("Does the arm-buildable doser dose like #193? MuJoCo model of the moving parts, both designs, "
                 "the same inputs", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / out_name, dpi=85)
    plt.close(fig)


if __name__ == "__main__":
    main()
