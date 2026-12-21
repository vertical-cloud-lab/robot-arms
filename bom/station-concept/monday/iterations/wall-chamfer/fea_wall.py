#!/usr/bin/env python3
"""CalculiX: the motor wall with and without its 1 mm back chamfer (#94).

Does the 45-degree chamfer on the wall's top back edge (doser_dfa.WALL_BACK_CHAMFER_MM) weaken the wall, or change
how it works? The same section of the plate is cut from doser_dfa.plate_dfa()'s solid twice, with the chamfer set
to 0 and to 1.0 mm on the imported module (doser_dfa.py itself isn't touched): the whole motor wall, both posts
beside the slot, the rails' first 10 mm and the slab under them, x -58..-6, y 18..42 mm (the plate's own frame),
with the slab's
underside held. Both are meshed and solved the same way as monday/fea/fea_parts.py (gmsh C3D10, CalculiX, the
printed regions from the plate's slice settings: PLA, 3 walls, 25 % grid, 5 top and 3 bottom layers, printed flat
as in its own frame), and both carry the same three loads:

A. gear load, clip seated: the clip holding the motor down against the pinion's 10 N (clip_press.gear_load, the
   doser tilted 30 degrees motor end down, friction 0, its worst case). Each post takes what MuJoCo's contacts put
   on it: the tongue's front face on the top line of its bearing on the wall's back face, the barb's catch on the
   groove's top and the leg's end on the channel's closed end. Extracted here from the committed model.
B. the motor let go toward the wall: the bottom edge of its front face lands 0.75 mm in front of the wall's back
   face and the arm pushes it down as hard as effort 3's grip holds (sweep.json, k 10 N/mm: 14.4 N, plus the
   motor's 1.77 N). On the flat top it is straight down. On the chamfer the slope turns the push into 8.2 N toward
   the pinion as well (sweep.json's peak_along_N). All of it on the outer post.
C. the clip pressed on, its tongue riding down the wall's top back edge: the most press that still went on in
   clip_checks.json, 17.3 N (the GAP clip, friction 0.5), all of it through the tongue's 45-degree lead-in onto the
   outer post's edge, where MuJoCo puts the contact (the corner, or the chamfer's lower edge).

Each load is a uniform traction on its patch (consistent nodal loads on the patch's 6-node faces). Reported for
each: the peak max-principal strain at the posts' root (z 20-45 mm, 0.5 mm or more from the loads and from the
rails' sharp inside corners on the wall's back face), at those corners, and near the chamfer (the post's top 3 mm
and back 2 mm); the deflection of the tongue's bearing face; and the bearing stress there (FE, and the closed forms
F / A and Hertz, Shigley Sec. 3-19). The corners are sharp in the CAD, so their FE peak grows as the mesh is
refined: B with the chamfer is rerun finer there (0.3 and 0.15 mm), and B and C are rerun with the outer rail's
lip corner rounded to 0.21 mm as a print rounds it (fea/RESULTS.md) and meshed at 0.06 mm (and 0.04 mm for B).

    OMP_NUM_THREADS=1 MUJOCO_GL=egl python monday/iterations/wall-chamfer/fea_wall.py      # about 12 min, 1 core
    ... fea_wall.py --reuse-loads      # skip the MuJoCo gear-load runs, take case A's loads from fea_wall.json
    ... fea_wall.py --figure-only      # redraw fea_wall.png from the saved section data

Writes fea_wall.json and fea_wall.png here. The CalculiX decks go to $FEA_WORK/monday-fea (default /tmp).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import sys
import time

os.environ["OMP_NUM_THREADS"] = os.environ.get("OMP_NUM_THREADS", "1")
os.environ.setdefault("MUJOCO_GL", "egl")
HERE = pathlib.Path(__file__).resolve().parent
SC = HERE.parents[2]                                   # bom/station-concept
sys.path.insert(0, str(SC / "monday" / "fea"))
import numpy as np  # noqa: E402

import fea_parts as fp  # noqa: E402  (puts bom/station-concept and arm-doser on sys.path)
import animate_station as st  # noqa: E402
import doser_dfa as dd  # noqa: E402

import gmsh  # noqa: E402

_set_number = gmsh.option.setNumber


def _threads_as_asked(name, value):
    """fea_parts.mesh_shape asks gmsh for 2 threads; this run keeps to OMP_NUM_THREADS."""
    if name == "General.NumThreads":
        value = int(os.environ["OMP_NUM_THREADS"])
    return _set_number(name, value)


gmsh.option.setNumber = _threads_as_asked

OUT_JSON = HERE / "fea_wall.json"
OUT_PNG = HERE / "fea_wall.png"
MM = 1000.0
W = {k: v * MM for k, v in st.WALL.items()}                     # x0 -50, x1 -14, y0 26.233, y1 32.233, z1 53.35
BX, BZ = st.BORE[0] * MM, st.BORE[1] * MM
R_SLOT = st.SLOT_W / 2 * MM                                     # 11.15
LEAD_DX, LEAD_DZ = (v * MM for v in st.SLOT_LEAD)               # the slot's lead-in, 2 mm a side over 4 mm
CH, GD = st.CHANNEL * MM, st.GROOVE[2] * MM                     # channel 1.4, groove 0.9 deeper
G1 = st.GROOVE[1] * MM                                          # groove top, 41.05
CH_END = st.CHANNEL_END * MM                                    # channels' closed ends, 31.233
LEG_BOT = st.LEG_BOT * MM                                       # 39.35
X_T0 = st.CLIP_PARTS["tongue"][0] * MM                          # the tongue's outer end, -47.1
Z_BEAR0 = (st.CLIP_TOP + st.TONGUE_LEAD) * MM                   # the tongue's bearing starts over its lead-in, 50.25
M_X0 = st.M_X0 * MM                                             # the motor's outer side, -46.1
SECTION = (-58.0, -6.0, 18.0, 42.0, -5.0, 65.0)                 # the cut (x0, x1, y0, y1, z0, z1), mm
MOTOR_EDGE_IN = 0.75        # mm in front of the back face: where effort 3's grip gives out (sweep.json dy -0.75)
STRIP = {"edge": 0.30, "motor": 0.20}                           # half-widths of the line-load strips, mm
EDGE_R = 0.21               # a printed outside edge's radius, about half the 0.42 mm line (RESULTS.md's corners)
SLICE_KEY = "PLA 3 walls 25 % grid"                             # bambu_slice.DOSER_PLATE: what the dfa plate sliced with
PLA = fp.MAT["PLA"]
ALLOW = fp.ALLOW["PLA"]
PRINTED_R = 0.21            # fea/RESULTS.md: a printed inside corner is rounded by the bead to about 0.21 mm
CREEP_MPA = 20.0            # shigley.json screws_193: sustained bearing on printed PLA kept under ~20 MPa (assumed)
MESH = dict(h_max=2.0, top=0.25, top_r=0.45, groove=0.45, posts=0.9)


def x_lead(z):
    """The outer post's inner face (the slot's lead-in) at height z: x of the lead-in's surface."""
    z = np.asarray(z, float)
    return np.where(z > W["z1"] - LEAD_DZ, BX - R_SLOT - LEAD_DX * (z - (W["z1"] - LEAD_DZ)) / LEAD_DZ, BX - R_SLOT)


def mirror_x(x):
    return 2 * BX - np.asarray(x, float)


# ----------------------------------------------------------------------------- geometry and mesh
def wall_section(chamfer_mm: float, printed_lip: bool = False):
    """doser_dfa.plate_dfa() with WALL_BACK_CHAMFER_MM set on the module (the file is not edited), cut to SECTION.
    printed_lip: the inside corners where the outer rail's lip meets the wall's back face (the lip's top, its 45-degree
    lead-in and the rail's outer face) rounded to PRINTED_R, as a print rounds them; the model's are sharp."""
    import cadquery as cq
    keep = dd.WALL_BACK_CHAMFER_MM
    try:
        dd.WALL_BACK_CHAMFER_MM = chamfer_mm
        plate = dd.plate_dfa(dd.plate_original(st.CACHE))
    finally:
        dd.WALL_BACK_CHAMFER_MM = keep
    x0, x1, y0, y1, z0, z1 = SECTION
    cut = plate.intersect(cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0)))
    assert len(cut.solids().vals()) == 1
    shape = cut.val()
    if printed_lip:
        segs = lip_corner_segments()
        edges = [e for e in shape.Edges() if abs(e.startPoint().y - W["y1"]) < 1e-3 and abs(e.endPoint().y - W["y1"]) < 1e-3
                 and any(dist_to_polylines(np.array([[e.startPoint().x, W["y1"], e.startPoint().z],
                                                     [e.endPoint().x, W["y1"], e.endPoint().z]]), [sg]).max() < 1e-3
                         for sg in segs)]
        assert len(edges) == len(segs), len(edges)
        shape = shape.fillet(PRINTED_R, edges)
        assert shape.isValid() and len(shape.Solids()) == 1
    return shape, plate.val().Volume()


def refine_boxes():
    h = MESH
    top_l = (W["x0"] - 0.2, BX - R_SLOT + 0.3, W["y1"] - 2.2, W["y1"] + 0.2, W["z1"] - 4.5, W["z1"] + 0.2)
    groove_l = (W["x0"] - 0.2, W["x0"] + CH + GD + 1.2, W["y0"] - 0.2, W["y1"] + 0.2, LEG_BOT - 0.6, G1 + 0.6)
    boxes = [top_l + (h["top"],), (*sorted(mirror_x(top_l[:2])), *top_l[2:], h["top_r"]),
             groove_l + (h["groove"],), (*sorted(mirror_x(groove_l[:2])), *groove_l[2:], h["groove"]),
             (W["x0"] - 0.2, W["x1"] + 0.2, W["y0"] - 0.2, W["y1"] + 0.2, BZ - R_SLOT - 2.0, W["z1"] + 0.2, h["posts"])]
    return [tuple(float(v) for v in b) for b in boxes]


FACES = (((0, 1, 2), (4, 5, 6)), ((0, 1, 3), (4, 8, 7)), ((1, 2, 3), (5, 9, 8)), ((0, 2, 3), (6, 9, 7)))


def boundary_faces(tets):
    """The mesh's boundary faces with their midside nodes: (K, 6), corners then midsides (CalculiX C3D10 order)."""
    F = np.concatenate([tets[:, list(c) + list(m)] for c, m in FACES])
    _, idx, cnt = np.unique(np.sort(F[:, :3], axis=1), axis=0, return_index=True, return_counts=True)
    return F[idx[cnt == 1]]


def face_geometry(X, F6):
    a, b, c = X[F6[:, 0]], X[F6[:, 1]], X[F6[:, 2]]
    n = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(n, axis=1)
    return (a + b + c) / 3, n / np.maximum(2 * area, 1e-12)[:, None], area


def traction_loads(F6, area, sel, force):
    """Consistent nodal loads for a uniform traction carrying `force` (N, xyz) over the faces `sel`: on a 6-node
    triangle a uniform traction puts nothing on the corners and a third of t A on each midside node."""
    A = float(area[sel].sum())
    t = np.asarray(force, float) / A
    loads = {}
    for f, a in zip(F6[sel], area[sel]):
        for n in f[3:]:
            loads[int(n)] = loads.get(int(n), 0.0) + t * a / 3
    return loads, A


# ----------------------------------------------------------------------------- the loads
def gear_loads() -> dict:
    """clip_press.gear_load (the committed model and numbers: PETG clip, the doser tilted 30 degrees motor end down,
    friction 0, the worst row of the README's gear-load table), once per chamfer, and every contact force the clip
    puts on the wall at the end, by wall piece. MuJoCo's contact force (mj_contactForce, turned to the world frame)
    acts on geom2 and its opposite on geom1; checked: the forces on the clip and its weight sum to zero."""
    import mujoco
    import clip_press as cp
    out = {}
    for c in (0.0, 1.0):
        cp.WALL_BACK_CHAMFER = c / MM
        hold, spread_of = {}, cp.spread_of

        def spy(m, d):
            hold["m"], hold["d"] = m, d
            return spread_of(m, d)

        cp.spread_of = spy
        try:
            r = cp.gear_load(cp.MATERIALS["PETG"], 0.0, tilt=cp.TILT, T_end=2.0)
        finally:
            cp.spread_of = spread_of
            cp.WALL_BACK_CHAMFER = 0.0
        m, d = hold["m"], hold["d"]
        clip = {"clip", "leg_o", "leg_i"}
        on_wall, total = {}, np.zeros(3)
        for i in range(d.ncon):
            con = d.contact[i]
            f6 = np.zeros(6)
            mujoco.mj_contactForce(m, d, i, f6)
            F = con.frame.reshape(3, 3).T @ f6[:3]                     # on geom2
            for g_c, g_w, F_c in ((con.geom2, con.geom1, F), (con.geom1, con.geom2, -F)):
                bc, bw = (m.body(m.geom_bodyid[g]).name for g in (g_c, g_w))
                if bc in clip:
                    total += F_c
                    if bw not in clip and m.geom(g_w).name != "motor":
                        key = f"{m.geom(g_c).name} on {m.geom(g_w).name}"
                        e = on_wall.setdefault(key, {"F_on_wall_N": np.zeros(3), "at_mm": np.zeros(3), "w": 0.0})
                        e["F_on_wall_N"] -= F_c
                        e["at_mm"] += np.linalg.norm(F_c) * con.pos * MM
                        e["w"] += np.linalg.norm(F_c)
        mass = sum(m.body_mass[m.body(b).id] for b in clip)
        resid = total + mass * np.asarray(m.opt.gravity)
        out[f"{c:g}"] = {"clip_press.gear_load": r,
                         "contacts on the wall": {k: {"F_on_wall_N": [round(float(v), 3) for v in e["F_on_wall_N"]],
                                                      "at_mm": [round(float(v), 2) for v in e["at_mm"] / max(e["w"], 1e-12)]}
                                                  for k, e in sorted(on_wall.items())},
                         "check: forces on the clip + its weight (N)": [round(float(v), 4) for v in resid]}
        print(f"  gear load, chamfer {c:g} mm: {json.dumps(out[f'{c:g}'])}", flush=True)
    return out


def load_cases(chamfer_mm: float, gear: dict) -> dict:
    """{case: [(patch selector, force on the wall N), ...]} for one geometry. A selector takes (centroids, normals)
    of the boundary faces and returns a mask."""
    c = chamfer_mm
    y1, z1 = W["y1"], W["z1"]
    z_top = z1 - c                                               # the top line of the tongue's bearing
    g = gear[f"{c:g}"]["contacts on the wall"]

    def edge_strip(side):                                        # within STRIP['edge'] of the top line of the bearing
        def sel(C, N):
            x = C[:, 0] if side == "l" else mirror_x(C[:, 0])
            r = np.hypot(C[:, 1] - y1, C[:, 2] - z_top)
            return (r < STRIP["edge"]) & (x > X_T0) & (x < x_lead(C[:, 2])) & (C[:, 1] < y1 + 1e-3)
        return sel

    def groove_top(side):                                        # the groove's top face, its back 1.5 mm (the catch)
        def sel(C, N):
            x = C[:, 0] if side == "l" else mirror_x(C[:, 0])
            return ((np.abs(C[:, 2] - G1) < 0.02) & (np.abs(N[:, 2]) > 0.95) & (x > W["x0"] + CH - 0.01)
                    & (x < W["x0"] + CH + GD + 0.01) & (C[:, 1] > CH_END - 1.5) & (C[:, 1] < CH_END + 0.01))
        return sel

    def closed_end(side):                                        # the closed end's front face, its bottom 1.3 mm
        def sel(C, N):
            x = C[:, 0] if side == "l" else mirror_x(C[:, 0])
            return ((np.abs(C[:, 1] - CH_END) < 0.02) & (np.abs(N[:, 1]) > 0.95) & (x > W["x0"] - 0.01)
                    & (x < W["x0"] + CH + GD + 0.01) & (C[:, 2] > LEG_BOT - 0.31) & (C[:, 2] < LEG_BOT + 1.0))
        return sel

    def gsum(*keys):
        return np.sum([g[k]["F_on_wall_N"] for k in keys if k in g], axis=0) if any(k in g for k in keys) else np.zeros(3)

    A = []
    for s, top, end in (("l", "top_l", "end_l"), ("r", "top_r", "end_r")):
        b = "o" if s == "l" else "i"
        A += [(edge_strip(s), gsum(f"tongue on {top}")), (groove_top(s), gsum(f"barb_{b} on {top}")),
              (closed_end(s), gsum(f"barb_{b} on {end}", f"leg_{b} on {end}"))]

    # B: the motor's front edge, MOTOR_EDGE_IN in front of the back face, on the flat top or on the chamfer
    y_m = y1 - MOTOR_EDGE_IN
    z_m = z1 if c <= MOTOR_EDGE_IN else z1 - (c - MOTOR_EDGE_IN)

    def motor_strip(C, N):
        on = (np.abs(N[:, 2]) > 0.95) if c <= MOTOR_EDGE_IN else (np.abs(np.abs(N[:, 1]) - np.abs(N[:, 2])) < 0.1) & (np.abs(N[:, 1]) > 0.6)
        return (on & (np.hypot(C[:, 1] - y_m, C[:, 2] - z_m) < STRIP["motor"]) & (C[:, 0] > M_X0)
                & (C[:, 0] < x_lead(C[:, 2])))

    down = SWEEP["push_N"] + SWEEP["motor_weight_N"]
    along = SWEEP["along_N_chamfer"] if c > 0 else SWEEP["along_N_flat"]
    B = [(motor_strip, np.array([0.0, -along, -down]))]
    # C: the press through the tongue's 45-degree lead-in, sliding at friction MU_PRESS
    V = PRESS["press_N"]
    H = V * (1 - PRESS["mu"]) / (1 + PRESS["mu"])
    C_ = [(edge_strip("l"), np.array([0.0, -H, -V]))]
    return {"A": A, "B": B, "C": C_}


# The loads' numbers, each from a committed file (see README and fea_wall.json "loads")
SWEEP = {"push_N": 14.4, "motor_weight_N": round(st.MOTOR_MASS * 9.81, 2), "along_N_chamfer": 8.2, "along_N_flat": 0.3}
PRESS = {"press_N": 17.3, "mu": 0.5, "held_press_N": 9.5}
NEAR_KEY = "near the chamfer: the outer post's top 3 mm, back 2 mm, 0.5 mm or more from a load"
ROOT_KEY = ("the posts' root: z 20-45 mm (the bore's sides, the channels and grooves), 0.5 mm or more from a load "
            "and from the rails' corners")
CORNER_KEY = "the rails' sharp corners on the wall's back face, within 0.5 mm (grows as the mesh is refined)"
PRINTED_KEY = "the lip's corner as printed (0.21 mm), at the top of the rail's outer face"
CASE_NAMES = {"A": "gear load, clip seated (MuJoCo, friction 0, worst)",
              "B": "motor let go 0.75 mm toward the wall, effort 3's grip limit, all on the outer post",
              "C": "clip pressed on, tongue on the wall's top back edge, 17.3 N, all on the outer post"}


# ----------------------------------------------------------------------------- results
def stresses(e6, E, nu):
    """Stress tensors (MPa) from tensor strains (exx eyy ezz exy exz eyz), isotropic E per row."""
    lam = E * nu / ((1 + nu) * (1 - 2 * nu))
    mu2 = E / (1 + nu)
    T = np.zeros((len(e6), 3, 3))
    tr = e6[:, 0] + e6[:, 1] + e6[:, 2]
    for i in range(3):
        T[:, i, i] = mu2 * e6[:, i] + lam * tr
    for (i, j), k in (((0, 1), 3), ((0, 2), 4), ((1, 2), 5)):
        T[:, i, j] = T[:, j, i] = mu2 * e6[:, k]
    return T


def bearing_face_nodes(X, surf, c, side):
    x = X[surf, 0] if side == "l" else mirror_x(X[surf, 0])
    z = X[surf, 2]
    m = ((np.abs(X[surf, 1] - W["y1"]) < 1e-3) & (z > Z_BEAR0 - 1e-3) & (z < W["z1"] - c + 1e-3)
         & (x > X_T0 - 1e-3) & (x < x_lead(z) + 1e-3))
    return surf[m]


def closed_forms(F_line, c):
    """The tongue's bearing on one post: the average over its whole face, F / (h w) (projected area, as
    shigley.json's projected_MPa), and the line contact MuJoCo finds at the top of it (the clip pitches 0.4
    degrees), Hertz between a cylinder of the printed edge's radius and the tongue's flat face (Shigley Sec. 3-19,
    shigley.py's hertz(), PLA on PETG)."""
    z_top = W["z1"] - c
    h = z_top - Z_BEAR0
    w_bottom, w_top = float(x_lead(Z_BEAR0) - X_T0), float(x_lead(z_top) - X_T0)
    area = h * (w_bottom + w_top) / 2
    k = (1 - 0.35 ** 2) / (fp.BEAD * PLA["E_xy"]) + (1 - 0.35 ** 2) / (fp.BEAD * fp.MAT["PETG"]["E_xy"])
    bh = math.sqrt(2 * F_line / (math.pi * w_top) * k / (1 / (2 * EDGE_R)))
    return {"bearing_height_mm": round(h, 2), "tongue_width_on_the_post_mm (bottom, top, mean)":
            [round(w_bottom, 2), round(w_top, 2), round(area / h, 3)], "bearing_area_mm2": round(area, 3),
            "average_F_over_hw_MPa": round(F_line / area, 3),
            "line_contact_length_mm": round(w_top, 2), "line_load_N_per_mm": round(F_line / w_top, 3),
            "hertz_half_width_mm": round(bh, 4), "hertz_p_max_MPa": round(2 * F_line / (math.pi * bh * w_top), 1)}


def rail_corners():
    """The sharp inside corners where the rails and the outer rail's lip meet the wall's back face (plate frame, mm):
    each rail's outline on the face at y = y1, from the slab's top (z 6) up its sides and across its top. The lip's
    top inner edge has doser_dfa's 1.5 mm chamfer."""
    y1, zs = W["y1"], 6.0
    outer, _, lip, _, inner = [tuple(v * MM for v in b) for b in st.RAIL_BOXES]
    return [[(lip[0], y1, zs), (lip[0], y1, lip[5]), (lip[1] - 1.5, y1, lip[5]), (lip[1], y1, lip[5] - 1.5),
             (lip[1], y1, outer[5]), (outer[1], y1, outer[5]), (outer[1], y1, zs)],
            [(inner[0], y1, zs), (inner[0], y1, inner[5]), (inner[1], y1, inner[5]), (inner[1], y1, zs)]]


def lip_corner_segments():
    """The three inside edges round the peak, rounded when printed_lip: the rail's outer face, the lip's top and its
    lead-in (each a 2-point polyline, plate frame, mm)."""
    line = rail_corners()[0]
    return [line[0:2], line[1:3], line[2:4]]


def dist_to_polylines(P, lines):
    d = np.full(len(P), np.inf)
    for line in lines:
        for a, b in zip(line[:-1], line[1:]):
            a, b = np.array(a), np.array(b)
            t = np.clip((P - a) @ (b - a) / ((b - a) @ (b - a)), 0.0, 1.0)
            d = np.minimum(d, np.linalg.norm(P - (a + t[:, None] * (b - a)), axis=1))
    return d


def analyse(X, tets, reg, E, res, patches, c, case, probe=None):
    """Strains, deflections and bearing stresses for one run. probe: (label, box) whose peak is reported, with the
    direction of its principal strain."""
    from scipy.spatial import cKDTree
    P = fp.ip_coords(X, tets).reshape(-1, 3)
    order = np.argsort(res["eps_elem"], kind="stable")
    e = res["eps"][order]
    ep1 = fp.principal(e)
    Eip = np.where(np.repeat(reg, 4) == "solid", E["solid"], E["infill"])
    S = stresses(e, Eip, PLA["nu"])
    s_min = np.linalg.eigvalsh(S)[:, 0]                              # most compressive principal stress
    loaded = cKDTree(np.vstack(patches)) if patches else None
    d_load = loaded.query(P)[0] if loaded is not None else np.full(len(P), np.inf)
    d_corner = dist_to_polylines(P, rail_corners())
    left = P[:, 0] < BX
    near_top = left & (P[:, 1] > W["y1"] - 2.0) & (P[:, 2] > W["z1"] - 3.0)
    root = (P[:, 2] > 20.0) & (P[:, 2] < 45.0) & (P[:, 1] > W["y0"] - 0.01) & (P[:, 1] < W["y1"] + 1.0)
    base = (P[:, 2] < 12.0) & (P[:, 1] > W["y0"] - 3.0) & (P[:, 1] < W["y1"] + 3.0)

    def peak(m, label):
        if not m.any():
            return None
        k = int(np.argmax(np.where(m, ep1, -np.inf)))
        return {f"{label}_pct": round(100 * float(ep1[k]), 4), "at_mm": [round(float(v), 2) for v in P[k]],
                "region": str(np.repeat(reg, 4)[k])}

    out = {"peak_principal_strain": {
        "anywhere (under a load patch: depends on the mesh)": peak(np.ones(len(P), bool), "strain"),
        NEAR_KEY: peak(near_top & (d_load >= 0.5), "strain"),
        "near the chamfer, including under the load": peak(near_top, "strain"),
        ROOT_KEY: peak(root & (d_load >= 0.5) & (d_corner >= 0.5), "strain"),
        CORNER_KEY: peak(root & (d_corner < 0.5) & (d_load >= 0.5), "strain"),
        "the wall's base on the slab, z < 12 mm": peak(base, "strain")}}
    within = d_load < 0.35
    out["most compressive stress within 0.35 mm of the load patches (MPa; mesh-dependent at a line load)"] = (
        round(float(s_min[within].min()), 2) if within.any() else None)
    out["most compressive stress 0.35-1.0 mm from the load patches (MPa)"] = (
        round(float(s_min[(d_load >= 0.35) & (d_load < 1.0)].min()), 2))
    if probe:
        label, b = probe
        m = ((P[:, 0] > b[0]) & (P[:, 0] < b[1]) & (P[:, 1] > b[2]) & (P[:, 1] < b[3]) & (P[:, 2] > b[4])
             & (P[:, 2] < b[5]))
        pk = peak(m, "strain")
        k = int(np.argmax(np.where(m, ep1, -np.inf)))
        T = np.array([[e[k, 0], e[k, 3], e[k, 4]], [e[k, 3], e[k, 1], e[k, 5]], [e[k, 4], e[k, 5], e[k, 2]]])
        w, v = np.linalg.eigh(T)
        pk["direction (x, y, z)"] = [round(float(abs(u)), 3) for u in v[:, -1]]
        pk["stress_MPa"] = round(float(np.linalg.eigvalsh(S[k])[-1]), 2)
        out["peak_principal_strain"][label] = pk
    return out, ep1, (d_load >= 0.5) & (d_corner >= 0.5)


def run_geometry(c: float, gear: dict, keep_sections: dict, extra_refine=(), only=None, tag="", printed_lip=False,
                 probe=None) -> dict:
    t0 = time.time()
    shape, plate_vol = wall_section(c, printed_lip)
    key = f"chamfer-{c:g}mm{tag}"
    X, tets, tris = fp.mesh_shape(shape, f"wall-{key}", MESH["h_max"], refine_boxes() + list(extra_refine),
                                  straight_midside=True)
    print(f"  {key}: section {shape.Volume():.2f} mm3, mesh {len(X)} nodes, {len(tets)} elements "
          f"({time.time() - t0:.0f} s)", flush=True)
    reg = fp.regions(X, tets, tris, np.eye(3), SLICE_KEY)          # the plate prints flat, as in its own frame
    E = fp.moduli("PLA", SLICE_KEY)
    F6 = boundary_faces(tets)
    Cf, Nf, Af = face_geometry(X, F6)
    surf = np.unique(F6)
    base = np.nonzero(X[:, 2] < 1e-3)[0]
    bear = {s: bearing_face_nodes(X, surf, c, s) for s in "lr"}
    top_l = surf[(X[surf, 2] > W["z1"] - c - 0.01) & (X[surf, 0] < BX) & (X[surf, 1] > W["y1"] - c - 0.01)]
    back_l = surf[(np.abs(X[surf, 1] - W["y1"]) < 1e-3) & (np.abs(X[surf, 0] + 46.0) < 0.35)]   # the figure's line
    geo = {"section_volume_mm3": round(shape.Volume(), 3), "plate_volume_mm3": round(plate_vol, 2),
           "nodes": int(len(X)), "elements": int(len(tets)),
           "mesh_mm": {**MESH, "extra": [list(b) for b in extra_refine]},
           "lip's inside corners": f"rounded to {PRINTED_R} mm, as printed" if printed_lip else "sharp, as drawn",
           "solid_elements_share": round(float(np.mean(reg == "solid")), 3),
           "E_MPa": {k: round(v, 1) for k, v in E.items()}, "held_nodes (slab's underside)": int(len(base)),
           "bearing_face_nodes": {s: int(len(v)) for s, v in bear.items()}, "cases": {}}
    cases = load_cases(c, gear)
    for case, items in cases.items():
        if only and case not in only:
            continue
        loads, patches, applied = {}, [], []
        for sel_fn, F in items:
            if not np.any(F):
                continue
            sel = sel_fn(Cf, Nf)
            if not sel.any():
                raise RuntimeError(f"{key} {case}: empty load patch")
            lo, A = traction_loads(F6, Af, sel, F)
            for n, v in lo.items():
                loads[n] = loads.get(n, 0.0) + v
            patches.append(fp.sample_tris(X[F6[sel, 0]], X[F6[sel, 1]], X[F6[sel, 2]], 0.05))
            applied.append({"force_on_wall_N": [round(float(v), 3) for v in F], "patch_area_mm2": round(A, 4),
                            "patch_centroid_mm": [round(float(v), 2) for v in (Cf[sel] * Af[sel, None]).sum(0) / A],
                            "faces": int(sel.sum()), "mean_traction_MPa": round(float(np.linalg.norm(F)) / A, 2)})
        cl = [(n, d + 1, float(v[d])) for n, v in loads.items() for d in range(3) if abs(v[d]) > 0]
        res = fp.write_run(f"wall-{key}-{case}", X, tets, reg, E, PLA["nu"], {"BASE": (base, (1, 2, 3))}, {},
                           cloads=cl, out_sets={"BEAR_L": bear["l"], "BEAR_R": bear["r"], "TOP_L": top_l,
                                                "BACK_L": back_l})
        an, ep1, clear = analyse(X, tets, reg, E, res, patches, c, case, probe)
        U = {s: np.array(list(res["U"][f"BEAR_{s.upper()}"].values())) for s in "lr"}
        Ut = np.array(list(res["U"]["TOP_L"].values()))
        reac = res["totals"].get("BASE", [])
        an["deflection_um"] = {
            "the tongue's bearing face, outer post: mean (ux, uy, uz); uy < 0 is toward the pinion":
                [round(1000 * float(v), 3) for v in U["l"].mean(0)],
            "the tongue's bearing face, inner post: mean (ux, uy, uz)": [round(1000 * float(v), 3) for v in U["r"].mean(0)],
            "the outer post's top back edge (or chamfer), most |u|": round(1000 * float(np.linalg.norm(Ut, axis=1).max()), 3)}
        an["loads"] = applied
        an["reaction_at_the_slab_N"] = [round(float(v), 3) for v in reac]
        an["ccx_seconds"] = res["seconds"]
        geo["cases"][case] = an
        print(f"    {case}: {json.dumps({k: an[k] for k in ('peak_principal_strain', 'deflection_um')})[:900]} "
              f"({res['seconds']} s)", flush=True)
        # for the figure: the outer post's back face along x = -46 (uy against z), and the outer post's peak
        # strain in each 0.5 mm of height (x -50..-43.15, the wall and 1 mm behind it), 0.5 mm or more from the
        # loads and from the rails' sharp corners
        ub = res["U"]["BACK_L"]
        zb = np.array([X[n, 2] for n in ub])
        o = np.argsort(zb)
        keep_sections[f"{key}-{case}-back"] = np.column_stack([zb[o], 1000 * np.array([ub[n][1] for n in ub])[o]])
        P = fp.ip_coords(X, tets).reshape(-1, 3)
        post = (P[:, 0] < BX - R_SLOT + 0.01) & (P[:, 1] > W["y0"] - 0.01) & (P[:, 1] < W["y1"] + 1.0) & clear
        edges = np.arange(6.0, W["z1"] + 0.5, 0.5)
        k = np.digitize(P[post, 2], edges)
        prof = np.full(len(edges) - 1, np.nan)
        for b in range(len(prof)):
            mb = k == b + 1
            if mb.any():
                prof[b] = 100 * float(ep1[post][mb].max())
        keep_sections[f"{key}-{case}-strain"] = np.column_stack([(edges[:-1] + edges[1:]) / 2, prof])
    geo["wall_seconds"] = round(time.time() - t0, 1)
    return geo


# ----------------------------------------------------------------------------- figure
def figure(sections: dict, res: dict) -> None:
    """Two loads that act on the wall's top back edge itself (B and C), as drawn and with the chamfer: how far the
    outer post's back face moves along its height (x = -46 mm, through the motor's edge and the tongue), and the
    outer post's peak strain at each height."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, muted, grid = "#1f2328", "#59636e", "#e6e8eb"
    colour = {"B": "#257de0", "C": "#f47230"}                      # categorical slots 1 and 2
    name = {"B": "B, motor let go toward the wall", "C": "C, clip pressed on the edge"}
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 5.6), constrained_layout=True, sharey=True)
    z1 = W["z1"]
    for case in ("B", "C"):
        for c, ls in ((0.0, (0, (4, 3))), (1.0, "-")):
            d = sections[f"chamfer-{c:g}mm-{case}-back"]
            axes[0].plot(-d[:, 1], d[:, 0], color=colour[case], ls=ls, lw=2)
            s_ = sections[f"chamfer-{c:g}mm-{case}-strain"]
            axes[1].plot(s_[:, 1], s_[:, 0], color=colour[case], ls=ls, lw=2,
                         label=f"{name[case]}, {'no chamfer' if c == 0 else '1 mm chamfer'}")
    for case, c, dy, dz in (("B", 1.0, 8, -1.5), ("B", 0.0, 8, 2.0), ("C", 1.0, -8, 0.0), ("C", 0.0, 6, 4.0)):
        d = sections[f"chamfer-{c:g}mm-{case}-back"]
        k = int(np.argmax(d[:, 0]))
        axes[0].annotate(f"{case}, {'chamfer' if c else 'no chamfer'}", (-d[k, 1], d[k, 0]), xytext=(dy, dz),
                         textcoords="offset points", fontsize=9, color=ink,
                         ha="left" if dy > 0 else "right", va="center")
    axes[0].axvline(0, color=muted, lw=0.8)
    axes[0].set_xlabel("back face moves toward the pinion (µm)", fontsize=9.5, color=ink)
    axes[0].set_ylabel("height z (mm); the wall's top is 53.35, the bore's centre 35.25", fontsize=9.5, color=ink)
    axes[0].set_title("The outer post bends", loc="left", fontsize=11, color=ink)
    printed = res.get("the lip's corner as printed (0.21 mm, meshed at 0.06 mm)", {})
    lip_top = st.RAIL_BOXES[2][5] * MM
    xmax = 1.45
    for (case, c), dz in ((("B", 1.0), 0.0), (("C", 1.0), 0.0), (("C", 0.0), -1.2)):
        r_ = printed.get(f"{case}, chamfer {c:g} mm")
        if not r_:
            continue
        v = r_[PRINTED_KEY]["strain_pct"]
        xmax = max(xmax, 1.12 * v)
        axes[1].plot([v], [lip_top + dz], marker="o", ms=8, color=colour[case], mfc=colour[case] if c else "white",
                     mew=2, ls="none")
        axes[1].annotate(f"{v:.2f} %", (v, lip_top + dz), xytext=(7, 0), textcoords="offset points", fontsize=8.5,
                         color=ink, va="center")
    if printed:
        axes[1].annotate("dots: the rail lip's inside corner on the\nwall's back face, as printed (0.21 mm round)",
                         (0.86, lip_top - 2.6), fontsize=8.5, color=muted, va="top")
    for v, lab in ((0.81, "0.81 %: repeated use"), (1.36, "1.36 %: once")):
        axes[1].axvline(v, color=muted, lw=0.9, ls=(0, (1, 2)))
        axes[1].text(v, 7.0, lab, rotation=90, fontsize=8.5, color=muted, ha="right", va="bottom")
    axes[1].set_xlim(0, xmax)
    axes[1].set_xlabel("peak principal strain per 0.5 mm of height (%); lines: 0.5 mm\n"
                       "or more from the loads and the sharp corners", fontsize=9.5, color=ink)
    axes[1].set_title("Strain: the top, and the lip's corner at z 25", loc="left", fontsize=11, color=ink)
    axes[1].legend(fontsize=8.5, frameon=False, loc="center right")
    for ax in axes:
        ax.grid(color=grid, lw=0.8)
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color("#c9ced4")
        ax.tick_params(labelsize=8.5, colors=muted)
    axes[0].set_ylim(6, z1 + 1.5)
    fig.suptitle("The motor wall's outer post, no chamfer (dashed) and 1 mm chamfer (solid). CalculiX, PLA as "
                 "printed; B and C each all on this post", x=0.01, ha="left", fontsize=10.5, color=ink)
    fig.savefig(OUT_PNG, dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", OUT_PNG)


# ----------------------------------------------------------------------------- main
def summary(res: dict) -> dict:
    rows = {}
    for case in ("A", "B", "C"):
        row = {}
        for c in (0.0, 1.0):
            r = res[f"chamfer {c:g} mm"]["cases"][case]
            pk = r["peak_principal_strain"]
            near = pk[NEAR_KEY]
            rt = pk[ROOT_KEY]
            uy = r["deflection_um"]["the tongue's bearing face, outer post: mean (ux, uy, uz); uy < 0 is toward the pinion"]
            row[f"chamfer {c:g} mm"] = {
                "peak strain near the chamfer, 0.5 mm or more from the load (%)": near["strain_pct"],
                "peak strain under the load (%, mesh-dependent)":
                    pk["near the chamfer, including under the load"]["strain_pct"],
                "peak strain at the posts' root (%)": rt["strain_pct"],
                "peak strain at the rails' sharp corners (%, this mesh; grows as it is refined)":
                    pk[CORNER_KEY]["strain_pct"],
                "peak strain at the lip's corner as printed (%)": res.get(
                    "the lip's corner as printed (0.21 mm, meshed at 0.06 mm)", {}).get(
                    f"{case}, chamfer {c:g} mm", {}).get(PRINTED_KEY, {}).get("strain_pct"),
                "bearing face's deflection toward the pinion (um)": round(-uy[1], 2),
                "bearing (MPa)": res["bearing"][case][f"chamfer {c:g} mm"]}
        rows[CASE_NAMES[case]] = row
    return rows


def bearing_numbers(res: dict, gear: dict) -> dict:
    out = {}
    for case in ("A", "B", "C"):
        out[case] = {}
        for c in (0.0, 1.0):
            r = res[f"chamfer {c:g} mm"]["cases"][case]
            if case == "B":
                L = r["loads"][0]
                F = float(np.linalg.norm(L["force_on_wall_N"]))
                xl = float(x_lead(W["z1"] - max(0.0, c - MOTOR_EDGE_IN)))
                out[case][f"chamfer {c:g} mm"] = {
                    "what": "the motor's edge on the outer post: the FE traction on the strip it is spread over, and "
                            "F per mm of edge (the motor's edge is sharp in the model, so there is no Hertz width)",
                    "edge_on_the_post_mm": round(xl - M_X0, 3), "F_N": round(F, 2),
                    "F_per_mm_of_edge_N": round(F / (xl - M_X0), 2),
                    "FE_mean_traction_on_its_0.4_mm_strip_MPa": L["mean_traction_MPa"],
                    "FE_most_compressive_within_0.35_mm_MPa":
                        r["most compressive stress within 0.35 mm of the load patches (MPa; mesh-dependent at a line load)"]}
                continue
            F_line = (abs(r["loads"][0]["force_on_wall_N"][1]) if case == "A"
                      else float(np.linalg.norm(r["loads"][0]["force_on_wall_N"])))
            cf = closed_forms(F_line, c)
            cf["F_N"] = round(F_line, 3)
            cf["FE_mean_traction_on_the_0.6_mm_band_round_the_edge_MPa"] = r["loads"][0]["mean_traction_MPa"]
            cf["FE_most_compressive_within_0.35_mm_MPa"] = r[
                "most compressive stress within 0.35 mm of the load patches (MPa; mesh-dependent at a line load)"]
            out[case][f"chamfer {c:g} mm"] = cf
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reuse-loads", action="store_true", help="case A's loads from fea_wall.json, not MuJoCo")
    ap.add_argument("--figure-only", action="store_true")
    a = ap.parse_args()
    old = json.loads(OUT_JSON.read_text()) if OUT_JSON.exists() else {}
    npz = pathlib.Path(fp.WORK) / "fea_wall_sections.npz"
    if a.figure_only:
        figure(dict(np.load(npz)), old)
        return
    t0 = time.time()
    if a.reuse_loads and "loads" in old:
        gear = old["loads"]["A: gear load, from clip_press.gear_load"]
    else:
        print("MuJoCo gear load ...", flush=True)
        gear = gear_loads()
    res = {"_about": __doc__.strip(),
           "slice": {"key": SLICE_KEY, "settings": fp.SLICE[SLICE_KEY],
                     "why": "bambu_slice.DOSER_PLATE (powder-doser's plate settings) is what sliced/mounting-plate-dfa, "
                            "-h2d and -h2d-breakaway were sliced with (sliced/slicing.json: wall_loops 3, sparse infill "
                            "25 % grid, 5 top / 3 bottom layers, PLA Basic); fea_parts.SLICE's 'PLA 3 walls 25 % grid' "
                            "is the same", "print_frame": "the plate's own frame, z up (it prints flat)"},
           "materials_MPa": PLA, "allowable_strain_pct": ALLOW,
           "loads": {"A: gear load, from clip_press.gear_load": gear,
                     "B: the motor's push, from sweep.json (chamfer 1 mm, effort 3, k 10 N/mm, dy -0.75 mm; no chamfer: "
                     "every dy < 0)": SWEEP,
                     "C: the press, from clip_checks.json (GAP clip, friction 0.5, 1.0 mm sideways, 0.5 mm toward the "
                     "pinion, chamfer 1 mm: 17.3 N, went on) and C's held press (held, k 10 N/mm: 9.5 N)": PRESS,
                     "where": "A on both posts as MuJoCo has it; B and C all on the outer post (a turned motor or clip "
                              "lands one side first; square, each post takes about half)",
                     "strips": {"the top line of the tongue's bearing (A, C): faces within this of it, both sides "
                                "of the edge (mm)": STRIP["edge"],
                                "the motor's edge (B): faces within this of it (mm)": STRIP["motor"]}},
           "creep_limit_MPa (shigley.json, screws_193, assumed)": CREEP_MPA}
    sections = {}
    for c in (0.0, 1.0):
        print(f"chamfer {c:g} mm ...", flush=True)
        res[f"chamfer {c:g} mm"] = run_geometry(c, gear, sections)
    np.savez_compressed(npz, **sections)
    # the rails' corners are sharp: the strain there grows as the mesh is refined. B with the chamfer, again with
    # finer boxes round the outer rail's lip, where it meets the wall's back face (the peak)
    lip = [v * MM for v in st.RAIL_BOXES[2]]
    check = {}
    for h in (0.3, 0.15):
        box = (lip[0] - 0.5, lip[1] + 0.3, W["y1"] - 0.8, W["y1"] + 0.8, lip[5] - 2.0, lip[5] + 1.0, h)
        print(f"mesh check at the lip's corner, {h} mm ...", flush=True)
        g = run_geometry(1.0, gear, {}, extra_refine=[box], only=("B",), tag=f"-lip{h:g}")
        pk = g["cases"]["B"]["peak_principal_strain"]
        check[f"{h:g} mm at the lip's corner"] = {"elements": g["elements"], "corner_pct": pk[CORNER_KEY],
                                                  "root_0.5mm_away_pct": pk[ROOT_KEY]}
    pk = res["chamfer 1 mm"]["cases"]["B"]["peak_principal_strain"]
    check["0.9 mm (the runs above)"] = {"elements": res["chamfer 1 mm"]["elements"], "corner_pct": pk[CORNER_KEY],
                                        "root_0.5mm_away_pct": pk[ROOT_KEY]}
    res["mesh check: B with the chamfer, finer at the outer rail's lip"] = check
    # the number that cracks a part (fea/RESULTS.md): the corner as printed, rounded to 0.21 mm and meshed at 0.06 mm
    y1, (cx, cz) = W["y1"], (lip[0], lip[5])
    fine = (cx - 0.45, cx + 0.8, y1 - 0.25, y1 + 0.45, cz - 0.75, cz + 0.45)
    probe = (cx - 0.4, cx + 0.75, y1 - 0.2, y1 + 0.4, cz - 0.7, cz + 0.4)
    printed = {}
    for c, cases, h in ((1.0, ("B", "C"), 0.06), (0.0, ("C",), 0.06), (1.0, ("B",), 0.04)):
        print(f"the lip's corner as printed, chamfer {c:g} mm, {h} mm ...", flush=True)
        boxes = [fine + (h,), (cx - 1.0, cx + 2.3, y1 - 0.8, y1 + 1.0, cz - 2.0, cz + 1.5, 0.2)]
        g = run_geometry(c, gear, {}, extra_refine=boxes, only=cases, tag=f"-printed{h:g}", printed_lip=True,
                         probe=(PRINTED_KEY, probe))
        for case in cases:
            pk = g["cases"][case]["peak_principal_strain"]
            printed[f"{case}, chamfer {c:g} mm" + ("" if h == 0.06 else f", meshed at {h:g} mm")] = {
                "elements": g["elements"], PRINTED_KEY: pk[PRINTED_KEY], ROOT_KEY: pk[ROOT_KEY],
                "outer post's bearing face, mean u (um)": g["cases"][case]["deflection_um"][
                    "the tongue's bearing face, outer post: mean (ux, uy, uz); uy < 0 is toward the pinion"]}
    res["the lip's corner as printed (0.21 mm, meshed at 0.06 mm)"] = printed
    res["bearing"] = bearing_numbers(res, gear)
    res["summary"] = summary(res)
    res["wall_seconds"] = round(time.time() - t0, 1)
    OUT_JSON.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["summary"], indent=1))
    figure(sections, res)


if __name__ == "__main__":
    main()
