"""Pi 5 + Camera Module 3 Wide top camera that hangs from the middle of the wall-side top rail (#119).

    python build.py      # models/*.stl, results.json, top_camera_pose.json

Where it goes: layout 4's top camera from PR #9 (robot-arm/enclosure/cameras on
claude/issue-229-20261001-2322), "on the middle of the wall-side top rail, lens 1175 mm up,
65 deg down", looking into the cell. The rail is #38's 3/4 in Sch 40 PVC (OD 26.67 mm).

How it hangs: two snap clips go on the rail. An M4 bolt through each clip is the pivot, and the
body (Pi 5, camera and the printed hanger) swings freely on the two bolt shanks. Its centre of
mass is placed straight under the pivot when the camera points 65 deg below horizontal, so
gravity sets the angle. The pivot is the bolt (r = 2 mm), not the pipe (r = 13.3 mm), so
friction can only hold the body about a sixth as far from that angle as it could if it turned
on the pipe itself (see results.json, "stiction_band_deg").

Frames. The body's own frame (mm): u points into the cell (away from the wall), v up, s along
the rail, origin on the pivot axis at the body's end face. The STLs are in print orientation:
each part is a 2.5D profile in (u, v) extruded along s, so print z = s and nothing needs
support; features that stick out sideways have 45 deg chamfers under them.
The arm frame (results.json, top_camera_pose.json) is PR #9's: origin on J1 at the top of the
plywood, x toward the block wall, y to the front, z up.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import trimesh
from shapely.geometry import MultiPolygon, Point, Polygon, box as sbox
from shapely.ops import unary_union
from trimesh.creation import extrude_polygon

HERE = Path(__file__).resolve().parent
MODELS = HERE / "models"

# ------------------------------------------------------------------ the enclosure (#38, PR #9)
IN = 25.4
PIPE_OD = 1.050 * IN                          # 3/4 in Sch 40, 26.67 mm
H_RAIL = (48.0 + 2 * 0.625) / 2 * IN          # rail axes at +-625.5 mm from the plywood's centre
PLY_T = 0.75 * IN
Z_RAIL = PIPE_OD / 2 + (48.0 + 2 * 0.625) * IN - PLY_T   # top-rail axis above the plywood: 1245.2 mm
LENS_DEFINED = np.array([605.2, 0.0, 1175.4])            # PR #9 layout 4, top camera (arm frame, mm)
VIEW_DEFINED = np.array([-0.4226, 0.0, -0.9063])         # 65 deg below horizontal, into the cell
TILT = 65.0

# ------------------------------------------------------------------ bought parts
# Raspberry Pi 5: 85 x 56 mm, M2.5 holes 3.5 mm in from the edges, 58 x 49 mm apart.
PI_L, PI_W, PI_T = 85.0, 56.0, 1.6
PI_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]   # (x_b along 85, y_b along 56)
# Pi 5 + Active Cooler, 66 g (PR #10's payload figure), as lumps: (g, x_b, y_b, z_b above PCB underside)
PI_MASSES = [(20, 42.5, 28.0, 0.9),     # PCB and small parts
             (14, 77.0, 28.0, 8.0),     # USB and Ethernet stack
             (3, 32.5, 52.5, 5.0),      # GPIO header
             (3, 25.0, 3.0, 3.0),       # USB-C and micro HDMI
             (6, 30.0, 30.0, 2.5),      # SoC, RAM, PMIC
             (20, 32.0, 28.0, 7.0)]     # Active Cooler
PI_COM_Z_TOL = 1.5                     # mm, how far off the lumps' height might be
# Camera Module 3 Wide (Raspberry Pi's drawing, as in PR #9 and PR #10). Board frame: s along the
# 25 mm edge with the ribbon connector, t in from that edge, lens toward +n.
CAM_W, CAM_H, CAM_T = 25.0, 23.862, 1.12
CAM_HOLES = [(-10.5, 9.36), (10.5, 9.36), (-10.5, 21.86), (10.5, 21.86)]   # M2
CAM_LENS_T, CAM_LENS_H = 9.46, 8.3     # lens axis in from the connector edge; lens tip off the PCB front
CAM_FPC = (22.92, 6.91, 2.75)          # connector on the back: width, depth in from the edge, height
CAM_G = 4.0
HFOV, VFOV = 99.1, 66.8                # PR #9's figures for the nominal lens
USB_PLUG_G = 6.0                       # the USB-C plug and the first bit of cable
SCREWS_G = 3.0                         # 4 x M2.5 x 12 and 4 x M2 x 6

# ------------------------------------------------------------------ printed parts (mm)
W = 66.0                               # body width along the rail (Pi's 56 mm + 5 mm each side)
CLIP_W = 10.0                          # each clip's width along the rail
BORE = 27.0                            # clip bore: snug on bare pipe (26.67), so the clips don't slide apart
PIN6 = 3.6                             # #6 pan-head screw through the clip's crown into the rail (optional pin)
BOLT_L = 30.0                          # M4 x 30: 16 mm of each shank inside the barrel
RING_T = 3.2
RO = BORE / 2 + RING_T
OPEN_HALF = 62.0                       # clip opening: half-angle, centred on +u (236 deg of wrap)
PIV = RO + 7.0                         # pivot below the pipe axis
LUG_R = 6.5
M4_CLEAR, M4_NUT_AF, M4_NUT_H = 4.4, 7.0, 3.2
CLIP_GAP = M4_NUT_H + 0.5                # a nyloc nut sits in the gap, tight on the clip's inner face
BAR_R, BAR_HOLE = 6.0, 4.5             # the body's pivot barrel; turns on the M4 shanks
PLATE_T, PAD_H, PAD_D, PI_PILOT = 3.0, 5.0, 6.5, 2.2      # M2.5 thread-forming into a 2.2 mm pilot
PI_TOP = -11.0                         # Pi's top edge below the pivot
SHELF_T, STANDOFF, BOSS_D, CAM_PILOT = 3.0, 3.0, 4.6, 1.8  # M2 thread-forming into a 1.8 mm pilot
SHELF_STOP_T = 6.3                     # the shelf stops this far in from the camera's connector edge
RIBBON_GAP = 3.0                       # shelf top below the Pi's lowest part, for the ribbon
SECTIONS = 96
PLA_PETG_EFF_DENSITY = 1.27 * 0.85     # g/cm3: PETG, 3 walls and 25 % infill on parts this thin

D = np.array([np.cos(np.radians(TILT)), -np.sin(np.radians(TILT))])   # lens direction in (u, v)
E = np.array([np.sin(np.radians(TILT)), np.cos(np.radians(TILT))])    # along the shelf, up into the cell


def extrude(poly, z0, z1):
    if isinstance(poly, MultiPolygon):
        return trimesh.util.concatenate([extrude(p, z0, z1) for p in poly.geoms])
    m = extrude_polygon(poly, z1 - z0)
    m.apply_translation((0, 0, z0))
    return m


def union(ms):
    return trimesh.boolean.union(ms, engine="manifold")


def diff(a, bs):
    return trimesh.boolean.difference([a] + list(bs), engine="manifold")


def cyl(p0, p1, r, sections=SECTIONS):
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    return trimesh.creation.cylinder(radius=r, segment=np.array([p0, p1]), sections=sections)


def chamfered_boss(base, axis, r, h, down=np.array([0.0, 0.0, -1.0])):
    """A round boss of radius r standing h out of a vertical face along `axis` (horizontal), with a
    45 deg chamfer under it (toward -z, the print bed) so it prints without support."""
    base, axis = np.asarray(base, float), np.asarray(axis, float)
    c = cyl(base - axis * 0.3, base + axis * h, r)
    ring = lambda p: [p + r * (np.cos(a) * np.cross(axis, down) + np.sin(a) * down)
                      for a in np.linspace(0, 2 * np.pi, 48, endpoint=False)]
    pts = np.array(ring(base - axis * 0.3) + ring(base - axis * 0.3 + down * h)
                   + list(c.vertices))
    return trimesh.convex.convex_hull(pts)


def hexagon(c, af, vertex_up=True):
    r = af / np.sqrt(3)
    a0 = np.pi / 2 if vertex_up else 0
    return Polygon([(c[0] + r * np.cos(a0 + k * np.pi / 3), c[1] + r * np.sin(a0 + k * np.pi / 3)) for k in range(6)])


# ------------------------------------------------------------------ the clip
def clip_profile():
    """(u, v) profile, pivot at the origin, pipe axis at (0, PIV)."""
    pc = Point(0, PIV)
    ring = pc.buffer(RO, 128).difference(pc.buffer(BORE / 2, 128))
    a = np.radians(OPEN_HALF)
    far = 3 * RO
    wedge = Polygon([(0, PIV), (far * np.cos(a), PIV + far * np.sin(a)), (far, PIV),
                     (far * np.cos(a), PIV - far * np.sin(a))])
    ring = ring.difference(wedge)
    rm = (BORE / 2 + RO) / 2
    tips = [Point(rm * np.cos(a), PIV + s * rm * np.sin(a)).buffer(RING_T / 2, 32) for s in (1, -1)]
    lug = unary_union([Point(0, 0).buffer(LUG_R, 64), sbox(-9.0, 0, 9.0, PIV - BORE / 2 + 2)]).convex_hull
    prof = unary_union([ring] + tips + [lug]).difference(pc.buffer(BORE / 2, 128))
    return prof.difference(Point(0, 0).buffer(M4_CLEAR / 2, 48))


def make_clip():
    """Symmetric along the rail, so both clips are the same part, either way up. A #6 hole through
    the crown (horizontal as printed, 3.6 mm, so no support) lets each clip be pinned to the rail."""
    body = extrude(clip_profile(), 0, CLIP_W)
    pin = cyl((0, PIV + BORE / 2 - 1, CLIP_W / 2), (0, PIV + RO + 1, CLIP_W / 2), PIN6 / 2, 32)
    return diff(body, [pin])


# ------------------------------------------------------------------ the body (pendulum)
def pi_to_body(xb, yb, zb, u_plate):
    """Pi board coordinates -> body (u, v, s). Portrait: PCIe edge up, component side into the cell."""
    u = u_plate + PLATE_T + PAD_H + zb
    v = PI_TOP - xb
    s = (W - PI_W) / 2 + yb
    return np.array([u, v, s])


def cam_frame(u_plate):
    """Camera board frame in the body: connector-edge centre on the board's back face, and its axes.
    The board hangs under the shelf, lens along D, connector edge at the shelf's upper (inner) end.
    The shelf's top face clears the Pi's lowest point (the RJ45, 87.5 mm below its top edge, out to
    the USB stack's face) by RIBBON_GAP at the shelf's inner end."""
    pi_low_v = PI_TOP - 87.5
    stack_u = u_plate + PLATE_T + PAD_H + PI_T + 16.0
    # shelf top face line: through point T0 along E, normal -D (up). The shelf's inner end (along E)
    # is at the camera's t = SHELF_STOP_T. Put that end's top corner RIBBON_GAP under the Pi.
    # Solve: board back face = shelf bottom + STANDOFF along D = shelf top + (SHELF_T + STANDOFF) along D.
    end_top = np.array([stack_u - 9.0, pi_low_v - RIBBON_GAP])     # inner end of the shelf's top face
    conn = end_top + (SHELF_T + STANDOFF) * D + SHELF_STOP_T * E   # connector edge, back face of board
    t_axis = -E                                                    # t runs from the connector edge outward-down
    return conn, t_axis


def cam_point(conn, t_axis, s_c, t, n):
    """(s_c, t, n) in camera board coords -> body (u, v, s); n measured from the board's back face."""
    uv = conn + t * t_axis + n * D
    return np.array([uv[0], uv[1], W / 2 + s_c])


def body_profile(u_plate, plate_bot):
    barrel = Point(0, 0).buffer(BAR_R, 96)
    neck = unary_union([barrel, sbox(u_plate, 0.0, u_plate + PLATE_T, 5.0)]).convex_hull
    plate = sbox(u_plate, plate_bot, u_plate + PLATE_T, 5.0)
    conn, t_axis = cam_frame(u_plate)
    # shelf: between its top face and bottom face, from the shelf stop out past the plate
    top0 = conn - (SHELF_T + STANDOFF) * D + SHELF_STOP_T * t_axis     # inner end, top face
    bot0 = top0 + SHELF_T * D
    far = 60.0
    shelf = Polygon([top0, bot0, bot0 + far * t_axis, top0 + far * t_axis])
    # gusset under the plate's foot so the shelf and plate meet in a solid corner
    prof = unary_union([neck, plate, shelf])
    prof = prof.intersection(sbox(u_plate, -400, 400, 400))           # nothing behind the plate's back face
    prof = prof.difference(Point(0, 0).buffer(BAR_HOLE / 2, 48))
    return prof, conn, t_axis


def slot_cutter(u0, u1, v_c, s0, s1, w):
    """A vent through the plate (along u): w wide in v, from s0 to s1 along the rail, with pointed
    (45 deg) ends so its top prints without a bridge."""
    h = w / 2
    poly = Polygon([(v_c - h, s0 + h), (v_c, s0), (v_c + h, s0 + h), (v_c + h, s1 - h), (v_c, s1), (v_c - h, s1 - h)])
    m = extrude_polygon(poly, u1 - u0)          # in (v, s), extruded along +z -> map to u
    m.apply_transform(np.array([[0, 0, 1, u0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float))
    return m


def make_body(u_plate):
    conn, t_axis = cam_frame(u_plate)
    plate_bot = (conn - (SHELF_T + STANDOFF) * D + 30 * t_axis)[1]     # the plate runs down into the shelf
    prof, conn, t_axis = body_profile(u_plate, plate_bot)
    body = extrude(prof, 0, W)
    adds, cuts = [], []
    # Pi pads with M2.5 pilots
    for xb, yb in PI_HOLES:
        p = pi_to_body(xb, yb, 0.0, u_plate)
        base = np.array([u_plate + PLATE_T, p[1], p[2]])
        adds.append(chamfered_boss(base, np.array([1.0, 0, 0]), PAD_D / 2, PAD_H))
        cuts.append(cyl(base - np.array([PLATE_T + 1, 0, 0]), base + np.array([PAD_H + 1, 0, 0]), PI_PILOT / 2, 32))
    # camera bosses with M2 pilots, on the shelf's underside
    n3 = np.array([D[0], D[1], 0.0])
    for sc, t in CAM_HOLES:
        back = cam_point(conn, t_axis, sc, t, 0.0)
        face = back - STANDOFF * n3
        adds.append(chamfered_boss(face, n3, BOSS_D / 2, STANDOFF))
        cuts.append(cyl(face - n3 * (SHELF_T + 1), back + n3 * 0.5, CAM_PILOT / 2, 32))
    body = union([body] + adds)
    # vents behind the Pi, between the pad rows
    pv = [pi_to_body(x, 0, 0, u_plate)[1] for x in (14.0, 24.0, 34.0, 44.0, 54.0)]
    for v in pv:
        cuts.append(slot_cutter(u_plate - 1, u_plate + PLATE_T + 1, v, 14.0, W - 14.0, 5.0))
    # zip-tie slots near the top of the plate at each end, for the USB-C cable
    for s0, s1 in ((3.0, 7.0), (W - 7.0, W - 3.0)):
        cuts.append(slot_cutter(u_plate - 1, u_plate + PLATE_T + 1, -2.5, s0 - 2.0, s1 + 2.0, 2.4))
    return diff(body, cuts), conn, t_axis


# ------------------------------------------------------------------ bought parts as meshes
def boxm(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return trimesh.creation.box(extents=hi - lo).apply_translation((lo + hi) / 2)


def pi_meshes(u_plate):
    """Pi 5 with Active Cooler, as boxes, in the body frame. Approximate except the board and holes."""
    parts = {
        "pcb": [(0, 0, 0), (PI_L, PI_W, PI_T)],
        "cooler": [(10, 9, PI_T), (55, 47, PI_T + 9.0)],
        "usb_eth": [(66, 2, PI_T), (87.5, 18, PI_T + 13.5)],
        "usb_a": [(68, 21, PI_T), (87.0, 36, PI_T + 16.0)],
        "usb_b": [(68, 39, PI_T), (87.0, 54, PI_T + 16.0)],
        "gpio": [(7.1, 50.0, PI_T), (57.9, 55.1, PI_T + 8.5)],
        "usb_c": [(7.6, -1.2, PI_T), (14.8, 6.3, PI_T + 3.2)],
        "hdmi0": [(22.1, -1.0, PI_T), (29.5, 6.5, PI_T + 3.0)],
        "hdmi1": [(35.5, -1.0, PI_T), (42.9, 6.5, PI_T + 3.0)],
        "sd": [(-2.5, 21, -1.4), (13, 35, 0)],
        "usb_c_plug": [(7.2, -26.0, PI_T - 1.6), (15.2, -1.2, PI_T + 4.8)],
    }
    out = {}
    for k, (lo, hi) in parts.items():
        m = boxm(lo, hi)
        v = np.array([pi_to_body(*p, u_plate) for p in m.vertices])
        out[k] = trimesh.Trimesh(v, m.faces, process=False)
        out[k].fix_normals()
    return out


def cam_meshes(conn, t_axis):
    def tf(m):
        v = np.array([cam_point(conn, t_axis, p[0], p[1], p[2]) for p in m.vertices])
        o = trimesh.Trimesh(v, m.faces, process=False)
        o.fix_normals()
        return o
    out = {"cam_pcb": tf(boxm((-CAM_W / 2, 0, 0), (CAM_W / 2, CAM_H, CAM_T))),
           "cam_fpc": tf(boxm((-CAM_FPC[0] / 2, 0, -CAM_FPC[2]), (CAM_FPC[0] / 2, CAM_FPC[1], 0))),
           "cam_module": tf(boxm((-5.4, CAM_LENS_T - 5.4, CAM_T), (5.4, CAM_LENS_T + 5.4, CAM_T + 4.07)))}
    lens = trimesh.creation.cylinder(radius=6.95 / 2 + 0.6, height=CAM_LENS_H - 4.07, sections=48)
    lens.apply_translation((0, CAM_LENS_T, CAM_T + 4.07 + (CAM_LENS_H - 4.07) / 2))
    out["cam_lens"] = tf(lens)
    return out


def pi_com(u_plate, dz=0.0):
    m = np.array([g for g, *_ in PI_MASSES], float)
    p = np.array([pi_to_body(x, y, z + dz, u_plate) for _, x, y, z in PI_MASSES])
    return m.sum(), (m[:, None] * p).sum(0) / m.sum()


def system(u_plate, density=PLA_PETG_EFF_DENSITY, dz=0.0, extra=()):
    body, conn, t_axis = make_body(u_plate)
    items = []
    items.append((body.volume / 1000 * density, body.center_mass))
    items.append(pi_com(u_plate, dz))
    items.append((CAM_G, cam_point(conn, t_axis, 0, CAM_LENS_T, 3.0)))
    items.append((USB_PLUG_G, pi_to_body(11.2, -12.0, PI_T + 1.6, u_plate)))
    items.append((SCREWS_G, pi_to_body(32.5, 28.0, 0.0, u_plate)))
    items += list(extra)
    m = np.array([a for a, _ in items])
    c = (m[:, None] * np.array([b for _, b in items])).sum(0) / m.sum()
    return body, conn, t_axis, m.sum(), c, items


def tilt_of(com):
    """Equilibrium: the body turns about the pivot until its COM is straight under it. Returns how
    far the camera then points below horizontal, given the COM (u, v) designed for TILT."""
    off = np.degrees(np.arctan2(com[0], -com[1]))   # COM's angle from straight down, toward +u
    # a +u COM swings the inner side (and the camera) down, so the camera points further down
    return TILT + off


def main():
    MODELS.mkdir(exist_ok=True)
    # Balance: move the plate (and everything on it) in u until the COM is straight under the pivot.
    u_plate = -12.0
    for _ in range(6):
        body, conn, t_axis, mass, com, items = system(u_plate)
        u_plate -= com[0]
    body, conn, t_axis, mass, com, items = system(u_plate)
    clip = make_clip()
    body.export(MODELS / "body.stl")
    clip.export(MODELS / "rail-clip.stl")

    # sensitivity: Pi COM height +-tolerance, plastic density +-25 %, no Active Cooler
    sens = {}
    for name, kw in {"pi_com_high": dict(dz=PI_COM_Z_TOL), "pi_com_low": dict(dz=-PI_COM_Z_TOL),
                     "plastic_light": dict(density=PLA_PETG_EFF_DENSITY * 0.75),
                     "plastic_heavy": dict(density=PLA_PETG_EFF_DENSITY * 1.25)}.items():
        sens[name] = round(float(tilt_of(system(u_plate, **kw)[4])), 2)
    # 1 g at the shelf's inner edge
    tip = cam_point(conn, t_axis, 0, SHELF_STOP_T, -STANDOFF - SHELF_T / 2)
    one_g = float(tilt_of(system(u_plate, extra=[(1.0, tip)])[4]) - TILT)

    # collisions: body vs Pi and camera; clips vs body (the body swung +-15 deg)
    pi = pi_meshes(u_plate)
    cam = cam_meshes(conn, t_axis)
    hits = {}
    for k, m in {**pi, **cam}.items():
        try:
            v = trimesh.boolean.intersection([body, m], engine="manifold").volume
        except Exception:
            v = float("nan")
        hits[k] = round(float(v), 3)
    clip_a = clip.copy()
    clip_a.apply_translation((0, 0, -CLIP_GAP - CLIP_W))
    clip_b = clip.copy()
    clip_b.apply_translation((0, 0, W + CLIP_GAP))
    swing = {}
    for deg in (-15, 0, 15):
        R = trimesh.transformations.rotation_matrix(np.radians(deg), (0, 0, 1))
        b = body.copy().apply_transform(R)
        pim = [m.copy().apply_transform(R) for m in list(pi.values()) + list(cam.values())]
        pipe = cyl((0, PIV, -40), (0, PIV, W + 40), PIPE_OD / 2)
        swing[deg] = {"body_vs_clips_mm3": round(float(sum(trimesh.boolean.intersection([b, c], engine="manifold").volume
                                                        for c in (clip_a, clip_b))), 3),
                      "body_vs_pipe_mm3": round(float(trimesh.boolean.intersection([b, pipe], engine="manifold").volume), 3),
                      "pi_cam_vs_pipe_or_clips_mm3": round(float(sum(trimesh.boolean.intersection([m, o], engine="manifold").volume
                                                                      for m in pim for o in (pipe, clip_a, clip_b))), 3)}

    # what the camera sees of its own housing: any vertex inside the view pyramid?
    lens_tip = cam_point(conn, t_axis, 0, CAM_LENS_T, CAM_T + CAM_LENS_H)
    fwd = np.array([D[0], D[1], 0.0])
    up_img = np.array([E[0], E[1], 0.0])
    side = np.array([0, 0, 1.0])
    pts = np.vstack([body.vertices] + [m.vertices for k, m in pi.items()])
    rel = pts - lens_tip
    z = rel @ fwd
    ang_v = np.degrees(np.arctan2(rel @ up_img, z))
    ang_h = np.degrees(np.arctan2(rel @ side, z))
    in_view = (z > 0.5) & (np.abs(ang_v) < VFOV / 2) & (np.abs(ang_h) < HFOV / 2)

    # place in the cell: pivot straight under the rail's axis, body centred on the rail's middle
    def to_arm(p):
        p = np.asarray(p, float)
        return np.array([H_RAIL - p[0], p[2] - W / 2, Z_RAIL - PIV + p[1]])
    lens_arm = to_arm(lens_tip)
    view_arm = np.array([-fwd[0], 0.0, fwd[1]])
    lowest = to_arm(np.array([0, min(body.vertices[:, 1].min(), cam["cam_lens"].vertices[:, 1].min()), W / 2]))

    res = {
        "where": "middle of the wall-side top rail (PR #9, layout 4 top camera)",
        "tilt_deg_design": TILT,
        "u_plate_mm": round(float(u_plate), 2),
        "mass_g": {"total_swinging": round(float(mass), 1),
                   "printed_body_est": round(float(items[0][0]), 1),
                   "pi5_with_cooler": 66.0, "camera": CAM_G, "usb_plug": USB_PLUG_G, "screws": SCREWS_G},
        "com_body_frame_mm": [round(float(x), 2) for x in com],
        "com_below_pivot_mm": round(float(-com[1]), 1),
        "tilt_at_rest_deg": round(float(tilt_of(com)), 2),
        "tilt_sensitivity_deg": sens,
        "one_gram_at_shelf_tip_deg": round(one_g, 2),
        "stiction_band_deg": {"on_m4_bolt_mu0.3": round(float(np.degrees(0.3 * 2.0 / -com[1])), 2),
                              "if_it_turned_on_the_pipe_mu0.3": round(float(np.degrees(0.3 * PIPE_OD / 2 / -com[1])), 2)},
        "lens_arm_mm": [round(float(x), 1) for x in lens_arm],
        "lens_defined_arm_mm": LENS_DEFINED.tolist(),
        "lens_vs_defined_mm": [round(float(x), 1) for x in lens_arm - LENS_DEFINED],
        "view_arm": [round(float(x), 4) for x in view_arm],
        "lowest_point_above_plywood_mm": round(float(lowest[2]), 1),
        "pivot_below_rail_axis_mm": PIV,
        "lens_below_rail_axis_mm": round(float(Z_RAIL - lens_arm[2]), 1),
        "collisions_mm3": hits,
        "swing_check": swing,
        "housing_vertices_in_view": int(in_view.sum()),
        "parts": {"body": {"bbox_mm": [round(float(x), 1) for x in body.extents], "volume_cm3": round(body.volume / 1000, 2),
                           "watertight": bool(body.is_watertight)},
                  "rail-clip": {"bbox_mm": [round(float(x), 1) for x in clip.extents], "volume_cm3": round(clip.volume / 1000, 2),
                                "watertight": bool(clip.is_watertight), "qty": 2}},
        "dims": {"pipe_od": PIPE_OD, "clip_bore": BORE, "clip_opening": round(float(2 * BORE / 2 * np.sin(np.radians(OPEN_HALF))), 2),
                 "clip_wrap_deg": 360 - 2 * OPEN_HALF, "clip_width": CLIP_W, "pivot_below_pipe_axis": PIV,
                 "m4_clear": M4_CLEAR, "clip_to_body_gap": CLIP_GAP, "bolt": f"M4 x {BOLT_L:.0f}", "shank_in_barrel_mm": round(BOLT_L - CLIP_W - M4_NUT_H - 0.5, 1), "pin6_hole": PIN6, "barrel_bore": BAR_HOLE, "body_width": W,
                 "pi_holes": "58 x 49 mm, M2.5, pilots 2.2 mm", "pad_height": PAD_H, "pad_d": PAD_D,
                 "cam_holes": "21 x 12.5 mm, M2, pilots 1.8 mm", "cam_standoff": STANDOFF, "shelf_angle_deg": 90 - TILT},
    }
    (HERE / "results.json").write_text(json.dumps(res, indent=1))
    # nominal pose for the twin (#24), same format as PR #9's cameras-corners.json
    f = 1964.0
    zc = view_arm / np.linalg.norm(view_arm)
    xc = np.array([0.0, -1.0, 0.0])                # image x along the rail
    yc = np.cross(zc, xc)
    Rwc = np.vstack([xc, yc, zc])
    rvec = trimesh.transformations.rotation_from_matrix(np.vstack([np.hstack([Rwc, [[0], [0], [0]]]), [0, 0, 0, 1]]))
    ang, axis = rvec[0], rvec[1]
    pose = {"top": {"width": 4608, "height": 2592, "K": [[f, 0, 2304.0], [0, f, 1296.0], [0, 0, 1.0]],
                    "dist": [0.0] * 5, "rvec": [round(float(x), 6) for x in ang * np.asarray(axis)],
                    "tvec": [round(float(x), 1) for x in -Rwc @ lens_arm], "lens_mm": res["lens_arm_mm"],
                    "view": res["view_arm"],
                    "note": "top camera on the #119 pendulum housing: nominal pose from the CAD (calibrate after mounting)"}}
    (HERE / "top_camera_pose.json").write_text(json.dumps(pose, indent=1))
    print(json.dumps({k: res[k] for k in ("u_plate_mm", "mass_g", "com_body_frame_mm", "com_below_pivot_mm", "tilt_at_rest_deg",
                                          "tilt_sensitivity_deg", "one_gram_at_shelf_tip_deg", "stiction_band_deg", "lens_arm_mm",
                                          "lens_vs_defined_mm", "lowest_point_above_plywood_mm", "collisions_mm3", "swing_check",
                                          "housing_vertices_in_view", "parts", "dims")}, indent=1))


if __name__ == "__main__":
    main()
