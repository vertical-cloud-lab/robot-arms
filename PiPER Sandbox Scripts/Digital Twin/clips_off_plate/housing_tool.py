"""Clip 2 off the A1 mini's plate with the camera housing held in the auger sleeves as a tool
(issue 119, PR 77, 2026-12-30). MuJoCo, simulation only.

The situation (issue 119, 17:41 UTC): clip 1 and the housing are off. Clip 2 sits on the plate's
back corner on the arm side, at about model (175, 140), partly over the +X edge and against the
foot of the Z column. Every bare-sleeve pose that reaches it brings the forearm within 20 mm of
the gantry, or needs J1 past -55 deg. The idea: hold the housing (120 mm long) by its 3 mm wall,
so its end reaches behind the clip while the wrist stays clear, and draw the clip back toward
the middle of the plate or the front edge.

What is modelled, and where:
  * FRAMES. Plate frame, mm, as in Print Removal: +X toward the arm, Y from the front edge,
    Z up from the REAL plate top. The plate was found by touch 8.2 mm below the arm's model
    (PLATE_DZ_MM), so every IK call asks for Z + PLATE_DZ_MM above the modelled plate.
  * THE HOUSING (housing_geoms): issue 119's sliced mesh (Print Removal's parts_plate.json,
    "body"). It is drawn as the real mesh, and its collisions use the mesh voxelised at 1.5 mm
    and merged into boxes (the mesh is not convex). It hangs from the sleeves on a hinge about
    the closing line, with a friction torque of 2 pads x mu x squeeze x 14.6 mm, so a push that
    is hard enough turns it in the grip, as on the real arm.
  * THE GRIP: across the wall's bare stretch (wall Y 77-121), the tips GRIP_H_MM above the
    housing's bottom (the leg 2 plan's tip_z 12), and the housing tilted THETA in the grip (the
    tool's lean when it was picked up decides this).
  * THE CLIP (clip_sim.clip_boxes): clip 2's mesh, loose, from Print Removal's parts_plate.json.
  * THE Z COLUMN'S FOOT (FOOT_*): a box beside the plate's +X edge that the clip leans on. Its
    shape is not in any CAD we have; its face, top and front are randomised.
  * THE ARM: kinematic, poses from Print Removal's IK (vendor/pr_kin.py) with every keep-out
    check, the housing's mesh carried as part of the arm (pr_kin's `carried`).
  * THE PLANNER (cem): the cross-entropy method over the grip tilt, closing line, start point,
    height and a two-leg draw path. Each candidate is checked against the keep-outs first, then
    run under the same randomised seeds (friction, grip turn, aim error, clip angle, the foot).

Run:  python housing_tool.py --plan            (CEM, then 40-seed evaluation of the best plans)
      python housing_tool.py --gif PLAN.json   (render one plan)
"""
import argparse
import json
import math
import os
import sys
import time

import numpy as np
import mujoco

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import clip_sim as C  # noqa: E402
from clip_sim import S, K, MM  # noqa: E402

PLATE_DZ_MM = -8.2                 # real plate relative to the arm's model (issue 119, touch)
PLATE_TOP_REAL = S.PLATE_TOP_Z + PLATE_DZ_MM   # real plate top above the table, 80.2 mm
PLATE = 184.0
# Where clip 2 is (model plate mm). Sterling (PR 77, 18:3x UTC): "about (175, 140), half over the
# edge and against the foot of the Z column". The issue 119 session's reach check (18:2x) used the
# box X 175-195, Y 145-170. mpzy's 18:16 still shows its long axis across the +X edge: the ring
# on the plate, the tab out over the printer's base, and the column's foot just behind it.
# SCENE "photo" (default) is that; "plus_x" is the first reading (the long axis along Y, the
# foot beside its +X side).
SCENE = os.environ.get("CLIP2_SCENE", "photo")
CLIP2_NOMINAL = (178.0, 150.0) if SCENE == "photo" else (175.0, 140.0)
HOUSING_MASS_KG = 0.030            # 32 cm^3 of PLA at ~85 % fill
WALL_X = 62.3                      # the wall's middle (X 60.8-63.8 in the sliced file)
GRIP_Y = 99.0                      # the middle of the wall's bare stretch (Y 77-121)
GRIP_H_MM = 12.0                   # the tips this far above the housing's bottom (leg 2's tip_z)
# Where the sleeves can hold it: (centre X between the faces, centre Y, gap between the faces).
#   wall:   across the 3 mm wall's bare stretch (the leg 2 grip); 51 / 69 mm stick out past
#           the grip centre at the Y 150 / Y 30 ends
#   end150: across the Y 150 end block (outer wall face X 60.8 to the inner plate's X 75.1)
#   end30:  across the Y 30 end block (X 60.8 to 78.6); the other end sticks out 95-106 mm
GRIPS = {"wall": (62.3, 99.0, 3.0), "end150": (67.95, 136.0, 14.3), "end30": (69.7, 54.0, 17.8)}
PAD_R_MM = 14.6                    # mean radius of the two 19.2 mm lip pads about the grip centre
MU_PLA = 0.40
FOOT_TOP = 15.0                    # GUESS: the foot's top above the plate (randomised 6-25)
FOOT_Y0 = 110.0                    # GUESS: its front face (randomised 90-130)
ARM_K_N_M = 3000.0                 # GUESS: the arm plus the grip, 3 N per mm at the housing
GEOM_CACHE = os.path.join(HERE, "housing_boxes.json")


# ---------------------------------------------------------------- the housing
def housing_mesh():
    import trimesh
    d = json.load(open(os.path.join(HERE, "housing_plate.json")))
    return trimesh.Trimesh(np.array(d["v"]), np.array(d["t"]), process=False)


def housing_boxes(pitch=1.5):
    """The housing as boxes (x0, y0, z0, x1, y1, z1), mm, in the sliced file's frame: the mesh
    voxelised at `pitch` and merged greedily along X, then Y, then Z. Cached."""
    if os.path.exists(GEOM_CACHE):
        return json.load(open(GEOM_CACHE))["boxes"]
    m = housing_mesh()
    vg = m.voxelized(pitch).fill()
    occ = vg.matrix.copy()
    origin = vg.transform[:3, 3] - pitch / 2
    nx, ny, nz = occ.shape
    used = np.zeros_like(occ)
    boxes = []
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                if not occ[i, j, k] or used[i, j, k]:
                    continue
                i1 = i
                while i1 + 1 < nx and occ[i1 + 1, j, k] and not used[i1 + 1, j, k]:
                    i1 += 1
                j1 = j
                while j1 + 1 < ny and np.all(occ[i:i1 + 1, j1 + 1, k]) and not np.any(used[i:i1 + 1, j1 + 1, k]):
                    j1 += 1
                k1 = k
                while k1 + 1 < nz and np.all(occ[i:i1 + 1, j:j1 + 1, k1 + 1]) and not np.any(used[i:i1 + 1, j:j1 + 1, k1 + 1]):
                    k1 += 1
                used[i:i1 + 1, j:j1 + 1, k:k1 + 1] = True
                lo = origin + pitch * np.array([i, j, k])
                hi = origin + pitch * np.array([i1 + 1, j1 + 1, k1 + 1])
                boxes.append([round(float(v), 3) for v in (*lo, *hi)])
    json.dump({"pitch_mm": pitch, "source": "housing_plate.json voxelised", "boxes": boxes},
              open(GEOM_CACHE, "w"))
    return boxes


def housing_in_tool(theta_deg, lead, yaw_deg=0.0, grip="wall", grip_h=GRIP_H_MM):
    """(R, t): housing (sliced-file mm) -> tool frame (x along the closing line, y across, z up
    the tool, origin at the tips' centre, mm). lead's sign is which way round the housing sits
    in the grip: > 0 puts its Y 150 end toward tool +y (and the Y 30 end toward -y), < 0 the
    reverse. |lead| is the end that does the work: 1 = the Y 150 end (51 mm past the grip
    centre), 2 = the Y 30 end (69 mm). theta tilts the tool's +y end DOWN about the closing
    line; yaw turns the housing about the tool axis (a grip off square)."""
    # base: housing X -> tool x, housing Y -> tool y, housing Z -> tool z (lead > 0)
    B = np.eye(3) if lead > 0 else np.diag([-1.0, -1.0, 1.0])
    th = math.radians(theta_deg)
    # tilting the +y end down = rotating about +x by -theta
    Rx = np.array([[1, 0, 0], [0, math.cos(-th), -math.sin(-th)], [0, math.sin(-th), math.cos(-th)]])
    ps = math.radians(yaw_deg)
    Rz = np.array([[math.cos(ps), -math.sin(ps), 0], [math.sin(ps), math.cos(ps), 0], [0, 0, 1]])
    R = Rz @ Rx @ B
    gx, gy, _ = GRIPS[grip]
    return R, -R @ np.array([gx, gy, grip_h])


def housing_points(n=400, seed=0):
    """Points on the housing (sliced-file mm) for the keep-out checks and its lowest point: the
    mesh's vertices, thinned, plus every corner of its collision boxes (so the lowest point is
    the one the physics sees)."""
    m = housing_mesh()
    v = np.asarray(m.vertices)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(v), size=min(n, len(v)), replace=False)
    corners = np.array([[x, y, z] for b in housing_boxes() for x in (b[0], b[3]) for y in (b[1], b[4]) for z in (b[2], b[5])])
    return np.vstack([v[idx], corners])


HPTS = None
HPTS_CHECK = None


def _hpts():
    """Every point (vertices plus box corners): for the housing's lowest point."""
    global HPTS
    if HPTS is None:
        HPTS = housing_points()
    return HPTS


def _hpts_check():
    """160 of them, spread over the housing (farthest-point sampling): for the keep-out checks,
    which are pure Python and run on every pose."""
    global HPTS_CHECK
    if HPTS_CHECK is None:
        P = _hpts()
        idx = [int(np.argmin(P[:, 2]))]
        d = np.linalg.norm(P - P[idx[0]], axis=1)
        for _ in range(159):
            i = int(np.argmax(d))
            idx.append(i)
            d = np.minimum(d, np.linalg.norm(P - P[i], axis=1))
        HPTS_CHECK = P[idx]
    return HPTS_CHECK


# ---------------------------------------------------------------- the scene
def build(clip_xyyaw, foot, housing=None, sleeves_only=False, mu_plate=0.35, mu_pla=MU_PLA):
    """clip_xyyaw: (X, Y, yaw) of clip 2's centroid (yaw relative to as printed).
    foot: (x_face, y0, top). housing: dict(theta, lead, yaw, torque_nm) or None (bare sleeves).
    The tool is a mocap body at the tips' centre (pose set each step)."""
    boxes, poly = C.clip_boxes("clip2")
    cx, cy = poly.centroid.x, poly.centroid.y
    geoms = "\n".join(
        f'<geom type="box" pos="{(bx - cx) * MM:.5f} {(by - cy) * MM:.5f} 0" '
        f'size="{hx * MM:.5f} {hy * MM:.5f} {C.CLIP_H / 2 * MM:.5f}" class="clip"/>'
        for bx, by, hx, hy in boxes)
    ring = poly.exterior if hasattr(poly, "exterior") else poly.geoms[0].exterior
    for k in range(28):
        pt = ring.interpolate(k / 28, normalized=True)
        for zz in (-C.CLIP_H / 2 + 0.6, C.CLIP_H / 2 - 0.6):
            geoms += f'\n<geom class="foot" pos="{(pt.x - cx) * MM:.5f} {(pt.y - cy) * MM:.5f} {zz * MM:.5f}"/>'
    X, Y, yaw = clip_xyyaw
    q = np.zeros(4)
    mujoco.mju_euler2Quat(q, [0, 0, math.radians(yaw)], "xyz")
    clip = (f'<body name="clip2" pos="{X * MM:.5f} {Y * MM:.5f} {C.CLIP_H / 2 * MM + 1e-5:.5f}" '
            f'quat="{q[0]} {q[1]} {q[2]} {q[3]}"><freejoint name="clip2"/>{geoms}</body>')
    # foot: boxes (name, x0, y0, z0, x1, y1, z1) in plate mm, z above the real plate; z0 = None
    # runs down to the table
    foot_xml = ""
    for name, x0, y0, z0, x1, y1, z1 in foot:
        z0 = -PLATE_TOP_REAL if z0 is None else z0
        foot_xml += (f'<geom name="{name}" type="box" pos="{(x0 + x1) / 2 * MM:.5f} {(y0 + y1) / 2 * MM:.5f} '
                     f'{(z0 + z1) / 2 * MM:.5f}" size="{(x1 - x0) / 2 * MM:.5f} {(y1 - y0) / 2 * MM:.5f} '
                     f'{(z1 - z0) / 2 * MM:.5f}" rgba="0.82 0.82 0.85 0.55" contype="3" conaffinity="3" '
                     f'friction="{mu_pla} 0.002 0.0001"/>\n')
    hous = ""
    asset = ""
    if housing is not None:
        R, t = housing_in_tool(housing["theta"], housing["lead"], housing.get("yaw", 0.0), housing.get("grip", "wall"))
        quat = np.zeros(4)
        mujoco.mju_mat2Quat(quat, R.flatten())
        hb = housing_boxes()
        hg = []
        for b in hb:
            c = (np.array(b[:3]) + np.array(b[3:])) / 2
            h = (np.array(b[3:]) - np.array(b[:3])) / 2
            hg.append(f'<geom type="box" pos="{c[0] * MM:.5f} {c[1] * MM:.5f} {c[2] * MM:.5f}" '
                      f'size="{h[0] * MM:.5f} {h[1] * MM:.5f} {h[2] * MM:.5f}" class="hbox"/>')
        asset = f'<mesh name="housing" file="{os.path.join(HERE, "housing.stl")}" scale="0.001 0.001 0.001"/>'
        # the hinge is about the closing line (tool x) through the grip point (tool origin + 2 mm up)
        # the arm and the grip give a little: three springs (ARM_K_N_M) between the tool and the
        # housing, then the hinge about the closing line that slips at the grip's friction torque
        hous = f'''<body name="comply" pos="0 0 0">
          <inertial pos="0 0 0" mass="0.02" diaginertia="1e-6 1e-6 1e-6"/>
          <joint name="cx" type="slide" axis="1 0 0" stiffness="{ARM_K_N_M}" damping="8" range="-0.01 0.01"/>
          <joint name="cy" type="slide" axis="0 1 0" stiffness="{ARM_K_N_M}" damping="8" range="-0.01 0.01"/>
          <joint name="cz" type="slide" axis="0 0 1" stiffness="{ARM_K_N_M}" damping="8" range="-0.01 0.01"/>
        <body name="housing" pos="0 0 {2 * MM}">
          <joint name="hgrip" type="hinge" axis="1 0 0" armature="0.00002" range="-0.8 0.8"/>
          <body name="housing_mesh" pos="{t[0] * MM:.5f} {t[1] * MM:.5f} {(t[2] - 2) * MM:.5f}" quat="{quat[0]} {quat[1]} {quat[2]} {quat[3]}">
            <inertial pos="{WALL_X * MM + 0.005:.5f} {90 * MM:.5f} {33 * MM:.5f}" mass="{HOUSING_MASS_KG}" diaginertia="4e-5 1e-5 4e-5"/>
            <geom type="mesh" mesh="housing" rgba="0.12 0.12 0.13 1" contype="0" conaffinity="0" group="1"/>
            {"".join(hg)}
          </body>
        </body>
        </body>'''
    gap = GRIPS[housing.get("grip", "wall")][2] if housing is not None else 0.0
    xml = f'''<mujoco model="housing_tool">
  <compiler angle="radian" autolimits="true"/>
  <size memory="512M"/>
  <option timestep="0.0005" cone="pyramidal" gravity="0 0 -9.81"/>
  <visual><global offwidth="960" offheight="720"/><quality shadowsize="4096"/></visual>
  <default>
    <geom solref="0.004 1" solimp="0.95 0.99 0.0005"/>
    <default class="clip"><geom density="{C.CLIP_DENSITY}" friction="{mu_pla} 0.002 0.0001" rgba="0.05 0.05 0.05 1" condim="3" contype="2" conaffinity="2"/></default>
    <default class="foot"><geom type="sphere" size="0.0006" density="0" friction="{mu_plate} 0.002 0.0001" condim="3" contype="1" conaffinity="1" rgba="0.05 0.05 0.05 1" group="3"/></default>
    <default class="sleeve"><geom friction="{mu_pla} 0.002 0.0001" condim="3" density="1200" contype="2" conaffinity="3"/></default>
    <default class="hbox"><geom density="0" friction="{mu_pla} 0.002 0.0001" condim="3" contype="3" conaffinity="3" rgba="0.2 0.2 0.25 0.3" group="3"/></default>
  </default>
  <asset>
    <texture name="grid" type="2d" builtin="checker" rgb1="0.86 0.8 0.68" rgb2="0.82 0.76 0.64" width="512" height="512"/>
    <material name="wood" texture="grid" texrepeat="12 12"/>
    {asset}
  </asset>
  <worldbody>
    <light pos="0.1 -0.3 0.6" dir="0 0.4 -1" diffuse="0.8 0.8 0.8"/>
    <light pos="0.3 0.3 0.5" dir="-0.4 -0.4 -1" diffuse="0.4 0.4 0.4"/>
    <geom name="table" type="plane" size="1 1 0.01" pos="0 0 {-PLATE_TOP_REAL * MM}" material="wood" friction="0.45 0.002 0.0001"/>
    <geom name="plate" type="box" pos="{PLATE / 2 * MM} {PLATE / 2 * MM} -0.002" size="{PLATE / 2 * MM} {PLATE / 2 * MM} 0.002" rgba="0.42 0.42 0.45 1" friction="{mu_plate} 0.002 0.0001"/>
    <geom name="pedestal" type="box" pos="{sum(C.PEDESTAL_X) / 2 * MM} {PLATE / 2 * MM} {(-PLATE_TOP_REAL - 4) / 2 * MM}" size="{(C.PEDESTAL_X[1] - C.PEDESTAL_X[0]) / 2 * MM} {PLATE / 2 * MM} {(PLATE_TOP_REAL - 4) / 2 * MM}" rgba="0.75 0.76 0.78 1"/>
    {foot_xml}
    {clip}
    <body name="tool" mocap="true" pos="0.2 0.1 0.15">
      <geom type="box" pos="0 0 {(C.SLEEVE_H + 25) * MM}" size="0.028 0.024 0.025" rgba="0.3 0.3 0.32 0.35" contype="0" conaffinity="0"/>
      <body name="sleeve_p" pos="{gap / 2 * MM} 0 0">
        {C.sleeve_geoms(1)}
      </body>
      <body name="sleeve_n" pos="{-gap / 2 * MM} 0 0" euler="0 0 3.14159265">
        {C.sleeve_geoms(-1)}
      </body>
      {hous}
    </body>
  </worldbody>
  <contact>
    <exclude body1="sleeve_p" body2="sleeve_n"/>
    {'<exclude body1="sleeve_p" body2="housing_mesh"/><exclude body1="sleeve_n" body2="housing_mesh"/>' if housing is not None else ''}
  </contact>
</mujoco>'''
    return xml


# ---------------------------------------------------------------- arm poses
def tool_pose_real(X, Y, Zr, close_deg, seed=None):
    """Print Removal's IK for the tips' centre at plate (X, Y) and Zr mm above the REAL plate.
    Returns (q, pos_m in the sim frame, quat, R)."""
    q, pos, quat, _, lean = C.tool_pose(X, Y, Zr + PLATE_DZ_MM, close_deg, seed)
    pos = pos.copy()
    pos[2] -= PLATE_DZ_MM * MM
    R = np.zeros(9)
    mujoco.mju_quat2Mat(R, quat)
    return q, pos, quat, R.reshape(3, 3), lean


def housing_world_pts(R_tool, tips_mm, hR, ht, pts=None):
    """Housing points (sliced-file mm) -> sim plate frame (mm)."""
    P = _hpts() if pts is None else pts
    return (R_tool @ (hR @ P.T + ht[:, None])).T + tips_mm


def lead_ref(lead):
    """The leading end's bottom centre (sliced-file mm): the point the plan places."""
    return np.array([[69.0, 150.2 if abs(lead) == 1 else 29.8, 0.0]])


def place_tool(ref_xy, low_z, close_deg, hR, ht, lead, seed=None, iters=4):
    """Tool pose that puts the leading end's bottom centre over plate ref_xy (mm) with the
    housing's lowest point low_z above the real plate. Returns (q, tips_mm, quat, R)."""
    tips = np.array([ref_xy[0], ref_xy[1] - 40.0, 20.0])
    q = seed
    for _ in range(iters):
        q, pos, quat, R, _ = tool_pose_real(tips[0], tips[1], tips[2], close_deg, seed=q)
        ref = housing_world_pts(R, tips, hR, ht, lead_ref(lead))[0]
        low = housing_world_pts(R, tips, hR, ht)[:, 2].min()
        tips = tips + np.array([ref_xy[0] - ref[0], ref_xy[1] - ref[1], low_z - low])
    q, pos, quat, R, _ = tool_pose_real(tips[0], tips[1], tips[2], close_deg, seed=q)
    return q, tips, quat, R


def arm_problems(q, R, tips, hR, ht, gap=3.0):
    """pr_kin's checks with the housing carried (keep-out boxes with their margins, the
    table, the joint windows). The sleeves may go to 0.5 mm over the real plate; the housing's
    contact with the plate and the column foot is judged by the physics instead."""
    carried = None
    if hR is not None:
        P = housing_world_pts(R, tips, hR, ht, _hpts_check())
        carried = [S.plate_to_arm(p[0], p[1], p[2] + PLATE_DZ_MM) for p in P]
    out = []
    for m in K.problems(q, gap if hR is not None else 0.0, grasping=True, carried=carried,
                        tip_floor=PLATE_DZ_MM + 0.5):
        if "carried part would be" in m and "above the plate" in m:
            continue
        out.append(m)
    return out


def clearance_summary(q, R, tips, hR, ht, gap=3.0):
    carried = None
    if hR is not None:
        P = housing_world_pts(R, tips, hR, ht, _hpts_check())
        carried = [S.plate_to_arm(p[0], p[1], p[2] + PLATE_DZ_MM) for p in P]
    cl = K.clearances(q, gap if hR is not None else 0.0, carried=carried)
    return {k: (round(v[0], 1), v[1]) for k, v in cl.items() if k not in ("bed", "table", "AMS lite", "PTFE tubes", "base")}


# ---------------------------------------------------------------- plans
# A plan (dict): theta (tilt in the grip, deg), lead (+1/-1), close (closing line, plate deg),
# x0, y0 (the leading end's bottom centre at the start, plate mm), low (the housing's lowest
# point above the real plate, mm), a1, d1, a2, d2 (two legs of the draw: direction in plate deg,
# 0 = +X, 90 = +Y; distance mm). The housing comes down vertically to the start, draws along the
# two legs at constant height, then lifts. For the bare sleeves (lead 0) x0, y0 place the closed
# sleeves' tips' centre and low is their lowest corner.
DRAW_MM_S = 8.0    # in the simulation; the clip is quasi-static at this speed (the real arm: 2-5)
PARAMS = ["theta", "close", "x0", "y0", "low", "a1", "d1", "a2", "d2"]
BOUNDS = {"theta": (-5, 40), "close": (65, 158), "x0": (130, 200), "y0": (130, 195), "low": (0.5, 9.5),
          "a1": (180, 300), "d1": (20, 90), "a2": (180, 300), "d2": (0, 110)}
LEADS = (1, -1, 2, -2)
GRIP_NAMES = ("wall", "end150", "end30")
BARE_BOUNDS = dict(BOUNDS, x0=(120, 195), y0=(100, 186), a1=(150, 300), a2=(150, 300))


def plan_waypoints(p):
    x0, y0 = p["x0"], p["y0"]
    a1, a2 = math.radians(p["a1"]), math.radians(p["a2"])
    x1, y1 = x0 + p["d1"] * math.cos(a1), y0 + p["d1"] * math.sin(a1)
    x2, y2 = x1 + p["d2"] * math.cos(a2), y1 + p["d2"] * math.sin(a2)
    return [(x0, y0), (x1, y1), (x2, y2)]


def lead_on_plus_y(lead):
    return (lead > 0) == (abs(lead) == 1)


def grip_tilt(p):
    """The housing's tilt in the grip (deg about the closing line, + = the tool's +y end down)
    for plan p. p["theta"] is relative to level: 0 = the housing's bottom edge level at the start
    pose (the tool leans, so a square grip isn't level), + = the working end that many degrees
    lower. Cached in p["grip_tilt"]."""
    if "grip_tilt" in p:
        return p["grip_tilt"]
    lead = p["lead"]
    hR, ht = housing_in_tool(0.0, lead, grip=p.get("grip", "wall"))
    q, tips, quat, R = place_tool((p["x0"], p["y0"]), p["low"], p["close"], hR, ht, lead, iters=2)
    level = math.degrees(math.asin(max(-1.0, min(1.0, R[2, 1]))))
    p["grip_tilt"] = level + (p["theta"] if lead_on_plus_y(lead) else -p["theta"])
    return p["grip_tilt"]


def poses_for(p, aim=(0.0, 0.0, 0.0), grip_err=(0.0, 0.0), step_mm=3.0, check=True, check_every=2):
    """Every tool pose of the plan (approach from 30 mm up, the draw, the lift), each checked.
    aim: the arm's error (dX, dY, dZ) mm, applied to where the tool really goes (the checks use
    the planned pose). grip_err: (dtheta, dyaw) deg of how the housing really sits.
    Returns (segments, problems, closest): segments = [(caption, [(tips_mm, quat, q)], speed)]."""
    lead = p.get("lead", 1)
    bare = lead == 0
    hR = ht = None
    gap = 0.0
    if not bare:
        hR, ht = housing_in_tool(grip_tilt(p), lead, grip=p.get("grip", "wall"))
        gap = GRIPS[p.get("grip", "wall")][2]
    wps = plan_waypoints(p)
    low = p["low"]
    segs, probs, closest = [], [], {}
    q = None

    def pose(xy, z_low):
        nonlocal q
        if bare:
            # bare sleeves: tips' centre at xy, lowest corner at z_low
            q0, pos, quat, R, _ = tool_pose_real(xy[0], xy[1], 10.0, p["close"], seed=q)
            lows = [10.0 + (R @ np.array([a * C.SLEEVE_T, b * C.SLEEVE_W / 2, 0]))[2] for a in (-1, 1) for b in (-1, 1)]
            zt = 10.0 + z_low - min(lows)
            q, pos, quat, R, _ = tool_pose_real(xy[0], xy[1], zt, p["close"], seed=q0)
            return q, np.array([xy[0], xy[1], zt]), quat, R
        q, tips, quat, R = place_tool(xy, z_low, p["close"], hR, ht, lead, seed=q)
        return q, tips, quat, R

    def leg(a, b, za, zb, caption, speed):
        n = max(1, int(math.ceil(math.dist((*a, za), (*b, zb)) / step_mm)))
        out = []
        for k in range(n + 1):
            s = k / n
            qq, tips, quat, R = pose((a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1])), za + s * (zb - za))
            if check and (k % check_every == 0 or k == n):
                for m in arm_problems(qq, R, tips, hR, ht, gap):
                    probs.append(f"{caption}: {m}")
                for kname, (dist, what) in clearance_summary(qq, R, tips, hR, ht, gap).items():
                    if dist < closest.get(kname, (1e9,))[0]:
                        closest[kname] = (dist, what)
            out.append((tips, quat, list(qq)))
        segs.append((caption, out, speed))

    leg(wps[0], wps[0], low + 30.0, low, "down to the start", 10.0)
    leg(wps[0], wps[1], low, low, "draw, leg 1", DRAW_MM_S)
    if p["d2"] > 1.0:
        leg(wps[1], wps[2], low, low, "draw, leg 2", DRAW_MM_S)
    # back off 4 mm against the last leg (lets go of the clip), then lift
    last = math.radians(p["a2"] if p["d2"] > 1.0 else p["a1"])
    back = (wps[-1][0] - 4.0 * math.cos(last), wps[-1][1] - 4.0 * math.sin(last))
    leg(wps[-1], back, low, low + 1.0, "back off", 5.0)
    leg(back, back, low + 1.0, low + 30.0, "lift", 10.0)
    return segs, probs, closest, (hR, ht)


# ---------------------------------------------------------------- randomisation
def draw_seed(rng):
    """One draw of what we don't know."""
    ang = rng.uniform(0, 2 * math.pi)
    r = rng.uniform(0, 3.0)
    return {
        "mu_plate": float(rng.uniform(0.25, 0.45)), "mu_pla": float(rng.uniform(0.30, 0.50)),
        "grip_theta": float(rng.uniform(-5, 5)), "grip_yaw": float(rng.uniform(-4, 4)),
        "torque_nm": float(rng.uniform(0.05, 0.14)),     # 0.75-1.5 N m of squeeze
        "aim": (float(r * math.cos(ang)), float(r * math.sin(ang)), float(rng.uniform(-1.0, 1.0))),
        "clip_dx": float(rng.uniform(-6, 6)), "clip_dy": float(rng.uniform(-10, 10)),
        "clip_yaw": float(rng.uniform(-25, 25)),
        "foot_gap": float(rng.uniform(0.0, 2.0)), "foot_top": float(rng.uniform(6, 25)),
        "foot_x0": float(rng.uniform(160, 180)), "base_drop": float(rng.uniform(2, 12)),
        "foot_y0": float(rng.uniform(90, 130)),
    }


def nominal_seed():
    return {"mu_plate": 0.35, "mu_pla": 0.40, "grip_theta": 0.0, "grip_yaw": 0.0, "torque_nm": 0.1,
            "aim": (0.0, 0.0, 0.0), "clip_dx": 0.0, "clip_dy": 0.0, "clip_yaw": 0.0,
            "foot_gap": 0.5, "foot_top": FOOT_TOP, "foot_x0": 170.0, "base_drop": 6.0, "foot_y0": FOOT_Y0}


def clip_start(sd):
    """Clip 2's centroid and yaw for a seed, and the obstacles around it (see SCENE).
    photo: long axis across the +X edge (printed with the tab at -Y, so yaw 90 puts the tab at
    +X), the ring on the plate, the tab over the printer's base (its top base_drop below the
    plate), the column's foot a box just behind the clip. plus_x: long axis along Y, the foot
    beside its +X side."""
    boxes, poly = C.clip_boxes("clip2")
    cx, cy = poly.centroid.x, poly.centroid.y
    yaw = sd["clip_yaw"] + (90.0 if SCENE == "photo" else 0.0)
    X, Y = CLIP2_NOMINAL[0] + sd["clip_dx"], CLIP2_NOMINAL[1] + sd["clip_dy"]
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    pts = [(X + c * (bx + a * hx - cx) - s * (by + b * hy - cy), Y + s * (bx + a * hx - cx) + c * (by + b * hy - cy))
           for bx, by, hx, hy in boxes for a in (-1, 1) for b in (-1, 1)]
    x_max = max(p[0] for p in pts)
    y_max = max(p[1] for p in pts)
    if x_max < PLATE + 2.0:          # it is partly over the +X edge: at least 2 mm
        X += PLATE + 2.0 - x_max
        x_max = PLATE + 2.0
    if SCENE == "photo":
        foot = [("zfoot", sd["foot_x0"], y_max + sd["foot_gap"], None, 260.0, 300.0, sd["foot_top"]),
                ("zbase", PLATE + 1.0, -60.0, None, 260.0, 300.0, -sd["base_drop"])]
    else:
        foot = [("zfoot", x_max + sd["foot_gap"], sd["foot_y0"], None, x_max + sd["foot_gap"] + 60, 200.0, sd["foot_top"])]
    return (X, Y, yaw), foot


def bare_push_ok(x_mid, y_max):
    """Can the closed bare sleeves start the proven -Y push off the front edge (closing line
    80-100 deg, face 3 mm behind the clip, lowest corner 1.5 mm up) from here? That is what
    "in the open" means: the rest is the clip 1 move from the third try."""
    for c in (90.0, 80.0, 100.0):
        hx, hy = C.block_half(c)
        try:
            q, pos, quat, R, _ = tool_pose_real(x_mid, y_max + hy + 3.0, 6.0, c)
        except K.IKError:
            continue
        if not arm_problems(q, R, pos / MM, None, None):
            return True
    return False


# ---------------------------------------------------------------- one run
class GripSlip:
    """The housing turning in the grip: a stiff torsion spring about the closing line that slips
    (its rest angle follows) once the torque passes what the two lip pads' friction holds.
    MuJoCo's own joint friction creeps under a steady load, which a clamped part doesn't."""

    def __init__(self, model, torque_nm, k=5.0):
        self.j = model.joint("hgrip").id
        self.qa = model.jnt_qposadr[self.j]
        self.va = model.jnt_dofadr[self.j]
        self.k, self.tmax = k, torque_nm
        inertia = 4e-5
        self.c = 2 * math.sqrt(k * inertia)
        self.ref = 0.0

    def apply(self, data):
        th, w = data.qpos[self.qa], data.qvel[self.va]
        tau = -self.k * (th - self.ref)
        if abs(tau) > self.tmax:          # slip: the rest angle follows the housing
            self.ref = th + math.copysign(self.tmax / self.k, tau)
            tau = math.copysign(self.tmax, tau)
        data.qfrc_applied[self.va] = tau - self.c * w


class Run:
    def __init__(self, p, sd, record=False, cam=None, size=(360, 480)):
        self.p, self.sd = p, sd
        lead = p.get("lead", 1)
        clip, foot = clip_start(sd)
        housing = None if lead == 0 else {"theta": grip_tilt(p) + sd["grip_theta"], "lead": lead, "grip": p.get("grip", "wall"),
                                          "yaw": sd["grip_yaw"], "torque_nm": sd["torque_nm"]}
        self.model = mujoco.MjModel.from_xml_string(build(clip, foot, housing, mu_plate=sd["mu_plate"], mu_pla=sd["mu_pla"]))
        self.data = mujoco.MjData(self.model)
        self.cid = self.model.body("clip2").id
        self.hid = self.model.body("housing_mesh").id if housing else None
        self.foot = self.model.geom("zfoot").id
        self.feet = {i for i in range(self.model.ngeom) if (self.model.geom(i).name or "").startswith("z")}
        self.plate = self.model.geom("plate").id
        self.record, self.cam, self.frames, self.size = record, cam, [], size
        self.renderer = None
        self.caption = ""
        self.peak = {"housing_on_foot_N": 0.0, "housing_on_plate_N": 0.0, "push_on_clip_N": 0.0,
                     "sleeves_on_plate_N": 0.0, "sleeves_on_foot_N": 0.0}
        self.turn_peak = 0.0
        self.track = []

    def body_of(self, g):
        return self.model.geom_bodyid[g]

    def contacts(self):
        f6 = np.zeros(6)
        acc = {"housing_on_foot_N": 0.0, "housing_on_plate_N": 0.0, "push_on_clip_N": 0.0,
               "sleeves_on_plate_N": 0.0, "sleeves_on_foot_N": 0.0}
        sleeves = {self.model.body("sleeve_p").id, self.model.body("sleeve_n").id}
        for i in range(self.data.ncon):
            con = self.data.contact[i]
            b1, b2 = self.body_of(con.geom1), self.body_of(con.geom2)
            mujoco.mj_contactForce(self.model, self.data, i, f6)
            fn = abs(f6[0])
            tool1 = b1 == self.hid or b1 in sleeves
            tool2 = b2 == self.hid or b2 in sleeves
            if (tool1 and b2 == self.cid) or (tool2 and b1 == self.cid):
                acc["push_on_clip_N"] += fn
            for g, b in ((con.geom2, b1), (con.geom1, b2)):
                if g in self.feet and b == self.hid:
                    acc["housing_on_foot_N"] += fn
                if g == self.plate and b == self.hid:
                    acc["housing_on_plate_N"] += fn
                if g == self.plate and b in sleeves:
                    acc["sleeves_on_plate_N"] += fn
                if g in self.feet and b in sleeves:
                    acc["sleeves_on_foot_N"] += fn
        for k, v in acc.items():
            self.peak[k] = max(self.peak[k], v)

    def clip_state(self):
        p = self.data.xpos[self.cid] / MM
        R = self.data.xmat[self.cid].reshape(3, 3)
        return p, math.degrees(math.atan2(R[1, 0], R[0, 0])), math.degrees(math.acos(max(-1, min(1, R[2, 2]))))

    def clip_footprint(self):
        pts = []
        for g in range(self.model.ngeom):
            if self.model.geom_bodyid[g] != self.cid or self.model.geom_type[g] != mujoco.mjtGeom.mjGEOM_BOX:
                continue
            c = self.data.geom_xpos[g]
            R = self.data.geom_xmat[g].reshape(3, 3)
            hx, hy, _ = self.model.geom_size[g]
            for a in (-1, 1):
                for b in (-1, 1):
                    pts.append((c + R @ np.array([a * hx, b * hy, 0]))[:2] / MM)
        return np.array(pts)

    def snap(self, every_s=0.3):
        if not self.record:
            return
        if self.frames and self.data.time - self.frames[-1][0] < every_s - 1e-9:
            return
        if self.renderer is None:
            self.renderer = mujoco.Renderer(self.model, *self.size)
            if self.cam is None:
                self.cam = mujoco.MjvCamera()
                self.cam.lookat[:] = (0.15, 0.13, 0.0)
                self.cam.distance, self.cam.azimuth, self.cam.elevation = 0.42, 235.0, -48.0
        self.renderer.update_scene(self.data, camera=self.cam)
        self.frames.append((self.data.time, self.renderer.render().copy(), self.caption))

    def go(self, segs):
        aim = np.array(self.sd["aim"]) * MM
        dt = self.model.opt.timestep
        # settle the clip
        first = segs[0][1][0]
        self.data.mocap_pos[0] = first[0] * MM + aim
        self.data.mocap_quat[0] = first[1]
        mujoco.mj_forward(self.model, self.data)
        for _ in range(int(0.2 / dt)):
            mujoco.mj_step(self.model, self.data)
        hj = self.model.joint("hgrip").id if self.hid is not None else None
        self.grip = GripSlip(self.model, self.sd["torque_nm"]) if hj is not None else None
        for caption, poses, speed in segs:
            self.caption = caption
            L = sum(np.linalg.norm(poses[i + 1][0] - poses[i][0]) for i in range(len(poses) - 1))
            T = max(L / speed, 0.2)
            n = len(poses) - 1
            steps = max(1, int(T / dt))
            for i in range(steps):
                u = i / steps * n
                k = min(int(u), max(n - 1, 0))
                f = u - k if n else 0.0
                pa, pb = poses[k], poses[min(k + 1, n)]
                pos = pa[0] * (1 - f) + pb[0] * f
                qa, qb = pa[1], pb[1]
                qq = qa * (1 - f) + (qb if np.dot(qa, qb) >= 0 else -qb) * f
                qq /= np.linalg.norm(qq)
                self.data.mocap_pos[0] = pos * MM + aim
                self.data.mocap_quat[0] = qq
                if self.grip:
                    self.grip.apply(self.data)
                mujoco.mj_step(self.model, self.data)
                if i % 20 == 0:
                    self.contacts()
                    if hj is not None:
                        self.turn_peak = max(self.turn_peak, abs(math.degrees(self.data.qpos[self.model.jnt_qposadr[hj]])))
                if i % 200 == 0:
                    cp, _, tilt = self.clip_state()
                    self.track.append([round(self.data.time, 2), round(cp[0], 1), round(cp[1], 1), round(tilt, 1)])
                self.snap()
        for _ in range(int(0.8 / dt)):
            if self.grip:
                self.grip.apply(self.data)
            mujoco.mj_step(self.model, self.data)
            self.snap()
        return self.result()

    def result(self):
        p, yaw, tilt = self.clip_state()
        fp = self.clip_footprint()
        on_table = p[2] < -PLATE_TOP_REAL + 15
        x_max, y_max = fp[:, 0].max(), fp[:, 1].max()
        in_open = ((not on_table) and x_max <= PLATE - 2.0 and fp[:, 0].min() >= 0 and fp[:, 1].min() >= 0
                   and tilt < 15 and bare_push_ok(float(np.mean(fp[:, 0])), float(y_max)))
        off_front = on_table and p[1] < 5.0
        off_left = on_table and p[0] < 5.0 and p[1] > 0
        wedged = (not on_table) and x_max > PLATE + 1.0
        touched_foot = self.peak["housing_on_foot_N"] > 1.0 or self.peak["sleeves_on_foot_N"] > 1.0
        dropped = self.turn_peak > 40.0
        ok = (in_open or off_front or off_left) and not touched_foot and not dropped
        return {"ok": bool(ok), "in_open": bool(in_open), "off_front": bool(off_front), "off_left": bool(off_left),
                "on_table_elsewhere": bool(on_table and not (off_front or off_left)),
                "wedged_over_edge": bool(wedged), "clip_end_mm": [round(v, 1) for v in p], "clip_tilt_deg": round(tilt, 1),
                "clip_max_xy_mm": [round(float(x_max), 1), round(float(y_max), 1)],
                "touched_foot": bool(touched_foot), "housing_turned_in_grip_deg": round(self.turn_peak, 1),
                "peaks_N": {k: round(v, 2) for k, v in self.peak.items()}}


def render_plan(p, sd, path, title="", fps=10, every_s=0.4):
    """A GIF of plan p under seed sd: an oblique view from the front left and a view from above,
    side by side, with the step and the clip's state written on top."""
    from PIL import Image, ImageDraw
    r = Run(p, sd, record=False)
    ren = mujoco.Renderer(r.model, 360, 480)
    cams = []
    for az, el, dist in ((250.0, -38.0, 0.34), (90.0, -70.0, 0.36)):
        c = mujoco.MjvCamera()
        c.lookat[:] = (0.165, 0.125, 0.0)
        c.distance, c.azimuth, c.elevation = dist, az, el
        cams.append(c)
    frames = []
    orig = r.snap

    def snap(every=every_s):
        if frames and r.data.time - frames[-1][0] < every - 1e-9:
            return
        ims = []
        for c in cams:
            ren.update_scene(r.data, camera=c)
            ims.append(Image.fromarray(ren.render()))
        im = Image.new("RGB", (960, 384), (255, 255, 255))
        im.paste(ims[0], (0, 24))
        im.paste(ims[1], (480, 24))
        cp, _, tilt = r.clip_state()
        d = ImageDraw.Draw(im)
        d.text((6, 6), f"{title}   t {r.data.time:5.1f} s   {r.caption}   clip at ({cp[0]:.0f}, {cp[1]:.0f}) mm", fill=(0, 0, 0))
        frames.append((r.data.time, im))
    r.record = True
    r.snap = snap
    segs, _, _, _ = poses_for(p, check=False)
    out = r.go(segs)
    snap(0.0)
    imgs = [f[1].convert("P", palette=Image.ADAPTIVE, colors=96) for f in frames]
    imgs += [imgs[-1]] * 8
    imgs[0].save(path, save_all=True, append_images=imgs[1:], duration=int(1000 / fps), loop=0, optimize=True)
    return out


def run_plan(p, sd, record=False, cam=None, size=(360, 480)):
    lead = p.get("lead", 1)
    gt, gy = sd["grip_theta"], sd["grip_yaw"]
    segs, probs, closest, _ = poses_for(p, check=False)
    r = Run(p, sd, record, cam, size)
    out = r.go(segs)
    return r, out


# ---------------------------------------------------------------- CEM
TIPMAP = None


def quick_ok(p):
    """Very cheap filter: is the sleeves' tips' rough position (from where the plan puts the
    housing's working end) inside the map of tip poses that pass every keep-out (tip_map.npz,
    made by tools in this folder: X 60-195, Y 40-175, closing line 60-165 deg, 5 mm / 5 deg)?
    Lenient by one grid step; precheck() and check_plan() do the real checks."""
    global TIPMAP
    if TIPMAP is None:
        d = np.load(os.path.join(HERE, "tip_map.npz"))
        TIPMAP = (d["M"].any(axis=3), d["XS"], d["YS"], d["CS"])
    M, XS, YS, CS = TIPMAP
    lead = p.get("lead", 1)
    if lead == 0:
        tx, ty = p["x0"], p["y0"]
    else:
        gx, gy, _ = GRIPS[p.get("grip", "wall")]
        L = abs((150.2 if abs(lead) == 1 else 29.8) - gy) * math.cos(math.radians(p["theta"]))
        ang = math.radians(p["close"] + (90.0 if lead_on_plus_y(lead) else -90.0))
        tx, ty = p["x0"] - L * math.cos(ang), p["y0"] - L * math.sin(ang)
    i, j, k = (int(round((v - a[0]) / 5.0)) for v, a in ((tx, XS), (ty, YS), (p["close"], CS)))
    if not (0 <= i < len(XS) and 0 <= j < len(YS) and 0 <= k < len(CS)):
        return False
    return bool(M[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2, max(k - 1, 0):k + 2].any())


def precheck(p):
    """The start pose alone (cheap): most candidates fail here."""
    lead = p.get("lead", 1)
    try:
        if lead == 0:
            q, pos, quat, R, _ = tool_pose_real(p["x0"], p["y0"], 10.0, p["close"])
            return not arm_problems(q, R, pos / MM, None, None)
        hR, ht = housing_in_tool(grip_tilt(p), lead, grip=p.get("grip", "wall"))
        q, tips, quat, R = place_tool((p["x0"], p["y0"]), p["low"], p["close"], hR, ht, lead)
        return not arm_problems(q, R, tips, hR, ht, GRIPS[p.get("grip", "wall")][2])
    except K.IKError:
        return False


def check_plan(p):
    if not precheck(p):
        return False, ["the start pose fails a check"], {}
    try:
        segs, probs, closest, _ = poses_for(p, check=True)
    except K.IKError as e:
        return False, [f"IK: {e}"], {}
    return (len(probs) == 0), probs[:3], closest


def score(results):
    if not results:
        return -1.0
    ok = np.mean([r["ok"] for r in results])
    # small tie-breakers: prefer clean runs (no foot contact, little turn in the grip, gentle)
    # progress: how far the clip's back came toward the front (163 mm at the start), so the
    # search has a slope to climb before anything succeeds
    prog = np.mean([np.clip((163.5 - r.get("clip_max_xy_mm", [0, 163.5])[1]) / 60.0, 0, 1)
                    if not r.get("on_table_elsewhere") else 0.0 for r in results])
    soft = 0.2 * prog + np.mean([0.02 * r["in_open"] + 0.02 * r["off_front"] - 0.002 * r["housing_turned_in_grip_deg"]
                    - 0.01 * min(r["peaks_N"]["push_on_clip_N"], 20) / 20 for r in results])
    return float(ok + soft)


def _eval(args):
    p, sd = args
    try:
        _, out = run_plan(p, sd)
    except Exception as e:      # an IK failure under an aim error, etc.
        out = {"ok": False, "error": repr(e)[:200], "in_open": False, "off_front": False,
               "housing_turned_in_grip_deg": 0.0, "peaks_N": {"push_on_clip_N": 0.0}}
    return out


def _check(p):
    return check_plan(p)


def sample(rng, mu, sd_, lead_p, bare=False):
    p = {}
    for k in PARAMS:
        lo, hi = (BARE_BOUNDS if bare else BOUNDS)[k]
        p[k] = float(np.clip(rng.normal(mu[k], sd_[k]), lo, hi))
    p["lead"] = 0 if bare else int(rng.choice(LEADS, p=lead_p[0]))
    p["grip"] = "none" if bare else str(rng.choice(GRIP_NAMES, p=lead_p[1]))
    if not bare and p["grip"] != "wall":
        # gripping one end block, only the other end can do the work
        p["lead"] = int(math.copysign(2 if p["grip"] == "end150" else 1, p["lead"]))
    if bare:
        p["theta"] = 0.0
    return p


def cem(ex, rng, seeds, iters=6, pop=24, elite=6, bare=False, log=None, init=None):
    B = BARE_BOUNDS if bare else BOUNDS
    mu = {k: (B[k][0] + B[k][1]) / 2 for k in PARAMS}
    sd_ = {k: (B[k][1] - B[k][0]) / 3 for k in PARAMS}
    if init:
        mu.update(init)
    lead_p = [np.full(len(LEADS), 1 / len(LEADS)), np.full(len(GRIP_NAMES), 1 / len(GRIP_NAMES))]
    history, best = [], []
    checked = 0
    for it in range(iters):
        # draw until `pop` candidates pass the keep-out checks (or give up)
        cands, tried = [], 0
        while len(cands) < pop and tried < pop * 4000:
            batch = []
            while len(batch) < pop * 4 and tried < pop * 4000:
                cand = sample(rng, mu, sd_, lead_p, bare)
                tried += 1
                if quick_ok(cand):
                    batch.append(cand)
            batch = [p for p, ok in zip(batch, ex.map(precheck, batch, chunksize=8)) if ok][:pop * 2]
            for p, (ok, probs, closest) in zip(batch, ex.map(_check, batch)):
                checked += 1
                if ok and len(cands) < pop:
                    p["closest"] = {k: v[0] for k, v in closest.items()}
                    cands.append(p)
        if not cands:
            history.append({"iter": it, "feasible": 0, "tried": tried})
            if log:
                log(f"iter {it}: no feasible candidate in {tried}")
            sd_ = {k: v * 1.3 for k, v in sd_.items()}
            continue
        jobs = [(p, sd) for p in cands for sd in seeds]
        res = list(ex.map(_eval, jobs))
        scored = []
        for i, p in enumerate(cands):
            rs = res[i * len(seeds):(i + 1) * len(seeds)]
            scored.append((score(rs), p, rs))
        scored.sort(key=lambda t: -t[0])
        el = [s[1] for s in scored[:elite]]
        for k in PARAMS:
            vals = np.array([e[k] for e in el])
            mu[k] = float(0.7 * vals.mean() + 0.3 * mu[k])
            sd_[k] = float(max(0.7 * vals.std() + 0.3 * sd_[k], (B[k][1] - B[k][0]) * 0.03))
        if not bare:
            cnt = np.array([sum(e["lead"] == L for e in el) for L in LEADS], float) + 0.5
            cg = np.array([sum(e["grip"] == g for e in el) for g in GRIP_NAMES], float) + 0.5
            lead_p = [0.6 * cnt / cnt.sum() + 0.4 * lead_p[0], 0.6 * cg / cg.sum() + 0.4 * lead_p[1]]
        history.append({"iter": it, "feasible": len(cands), "tried": tried,
                        "best_score": round(scored[0][0], 3), "mean_elite": round(float(np.mean([s[0] for s in scored[:elite]])), 3),
                        "best": {k: round(v, 1) if isinstance(v, float) else v for k, v in scored[0][1].items() if k != "closest"}})
        best += scored[:elite]
        if log:
            log(f"iter {it}: feasible {len(cands)}/{tried}, best {scored[0][0]:.2f}, elite mean {history[-1]['mean_elite']}, "
                f"best plan {history[-1]['best']}")
    best.sort(key=lambda t: -t[0])
    return best, history, checked


def distinct(best, n=3, min_dist=0.25):
    """The top n plans that differ from each other (normalised parameter distance)."""
    out = []
    for s, p, rs in best:
        v = np.array([(p[k] - BOUNDS[k][0]) / (BOUNDS[k][1] - BOUNDS[k][0]) for k in PARAMS])
        if all(np.linalg.norm(v - o[3]) > min_dist or p["lead"] != o[1]["lead"] or p["grip"] != o[1]["grip"] for o in out):
            out.append((s, p, rs, v))
        if len(out) == n:
            break
    return out


def main():
    from concurrent.futures import ProcessPoolExecutor
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--iters", type=int, default=6)
    ap.add_argument("--pop", type=int, default=24)
    ap.add_argument("--train-seeds", type=int, default=6)
    ap.add_argument("--eval-seeds", type=int, default=40)
    ap.add_argument("--bare", action="store_true", help="also plan for the bare sleeves")
    ap.add_argument("--out", default=os.path.join(HERE, "docs", "housing_report.json"))
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    t0 = time.time()

    def log(m):
        print(f"[{time.time() - t0:6.0f} s] {m}", flush=True)

    rng = np.random.default_rng(119)
    train = [draw_seed(rng) for _ in range(args.train_seeds)]
    evals = [draw_seed(np.random.default_rng(1000 + i)) for i in range(args.eval_seeds)]
    report = {"note": "plate mm; Z above the REAL plate (8.2 mm below the model); see README", "bounds": BOUNDS}
    with ProcessPoolExecutor(4) as ex:
        for mode in (["housing"] + (["bare"] if args.bare else [])):
            log(f"CEM: {mode}")
            init = None
            best, hist, checked = cem(ex, rng, train, args.iters, args.pop, bare=(mode == "bare"), log=log, init=init)
            report[f"{mode}_cem"] = {"history": hist, "candidates_checked": checked}
            top = distinct(best, 3)
            final = []
            for s, p, rs, _ in top:
                res = list(ex.map(_eval, [(p, sd) for sd in evals]))
                rate = float(np.mean([r["ok"] for r in res]))
                ok, probs, closest = check_plan(p)
                final.append({"plan": {k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()},
                              "success_rate": rate, "n": len(res), "train_score": round(s, 3),
                              "closest_mm": {k: v for k, v in closest.items()},
                              "outcomes": {k: int(sum(r.get(k, False) for r in res)) for k in
                                           ("in_open", "off_front", "off_left", "on_table_elsewhere", "wedged_over_edge", "touched_foot")},
                              "median_turn_in_grip_deg": float(np.median([r["housing_turned_in_grip_deg"] for r in res])),
                              "median_peak_push_N": float(np.median([r["peaks_N"]["push_on_clip_N"] for r in res])),
                              "runs": res})
                log(f"{mode} plan {len(final)}: {rate:.0%} of {len(res)}  {final[-1]['plan']}")
            final.sort(key=lambda f: -f["success_rate"])
            report[f"{mode}_best"] = final
            json.dump(report, open(args.out, "w"), indent=1, default=float)
    log("done")


if __name__ == "__main__":
    main()
