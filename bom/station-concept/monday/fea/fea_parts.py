#!/usr/bin/env python3
"""CalculiX finite elements on the arm-built doser's snaps, hinge pin and the arm's finger sleeves, as they print (#94).

Every case is meshed in gmsh (10-node tetrahedra, C3D10), written as a CalculiX deck, solved by ccx (linear
statics, plus one linear buckling step) and read back into fea.json. Run from anywhere:

    OMP_NUM_THREADS=2 python fea_parts.py                 # every case
    OMP_NUM_THREADS=2 python fea_parts.py hinge-cap pin   # only cases whose names start with these

"As printed", the region route (not as_printed.py's voxels): each element gets the effective modulus of the region
of the print it falls in, from the part's own Bambu Studio settings (bambu_slice.py's presets, the ones
arm-doser/slice_doser.py sliced it with):

- walls: within n_walls x line width of a side face (0.42 mm outer wall + 0.407 mm spacing per inner wall,
  so 2 walls = 0.83 mm, 3 walls = 1.23 mm), measured in the print frame;
- top and bottom shells: within 5 x 0.2 = 1.0 mm of an up-facing face, 3 x 0.2 = 0.6 mm of a down-facing one;
- solid infill (100 % parts): everything;
- sparse infill: the rest, at E_s * rho^2 (grid infill; Gibson & Ashby's scaling for a bending-dominated lattice,
  which a +-45 degree grid is along the part's axes), rho = the slice's infill density.

Walls, shells and solid infill get Bambu's TDS in-layer modulus (printed bars) times 0.90: as_printed.py's
bead-by-bead CalculiX model of the motor clip's sliced leg came out 0.90 as stiff as the same CAD solid at the
same modulus (1.433 N/mm against 1.593), from the beads' round edges and the gaps between them. Every flexing
member here bends in its layers (the parts print on their sides), so the in-layer modulus is the one that bends.

Snaps are loaded by a force spread over the barb's contact face (so the barb can turn as it would against the
ramp), the rest of the part held where the arm or the part it sits in holds it, and the linear result is scaled
until the barb has moved its full depth. That force is the force at the barb; the push to seat is that times
(mu + tan a) / (1 - mu tan a) per member (45 degree lead-in, mu = 0.35), as snap_forces.py. Strain is reported
two ways: the peak max-principal strain at any integration point (at a sharp re-entrant root this grows as the
mesh is refined, so it is given with the mesh size, and the two highest are re-run with the printed 0.21 mm
corner), and the bending strain along the member at its surface 0.5 mm or more from the root, which is what the
cantilever formula predicts. The hinge cap, collar clip and C-clip also give them at their net deflection (the barb
less the clearance it stands off its seat).

Also: the hinge cap holding the pin down (case_hinge_cap_hold); the hinge pin alone under the 28T gear's force
at the servos' stall (case_hinge_pin) and in the half of the plate that carries it (case_plate_hinge, from the
plate's STEP, the tower's seat holding it radially); the finger sleeves as plain 8 x 28 mm bars (case_sleeve,
with linear buckling), and a closed form for the 162 mm sleeve on AgileX's aluminium finger (sleeve_on_finger).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
SC = HERE.parent.parent                              # bom/station-concept
WORK = pathlib.Path(os.environ.get("FEA_WORK", tempfile.gettempdir())) / "monday-fea"
OUT_JSON = HERE / "fea.json"

sys.path.insert(0, str(SC / "arm-doser"))
sys.path.insert(0, str(SC))
import doser193 as _d193  # noqa: E402  imports without #193's Onshape cache; only level_transforms() reads it, and
_d193.level_transforms = lambda angle: {}            # arm_doser calls that at import. The builders used here need
                                                     # only arm_doser's own constants, so an empty dict does.
import cadquery as cq  # noqa: E402

import arm_doser as A  # noqa: E402

# ----------------------------------------------------------------------------- materials and allowables
# Bambu Lab TDS, printed bars (as_printed.py): PETG HF TDS V1.0, PLA Basic TDS V3.0. MPa.
MAT = {
    "PLA": dict(E_xy=2580.0, E_z=2060.0, nu=0.35, ten_xy=35.0, ten_z=31.0),
    "PETG": dict(E_xy=1810.0, E_z=1540.0, nu=0.35, ten_xy=34.0, ten_z=23.0),
}
BEAD = 0.90                    # as-sliced / solid stiffness of a printed wall (as_printed.py, motor clip leg)
# Allowable strain in bending along the beads: one-time assembly = tensile strength / modulus (TDS), the strain
# at which a printed bar reaches its strength if linear; repeated assembly = 60 % of that, Bayer MaterialScience,
# "Snap-Fit Joints for Plastics - A Design Guide" (permissible strain for frequent separation ~0.6 x single).
ALLOW = {m: {"once_pct": round(100 * v["ten_xy"] / v["E_xy"], 2),
             "repeated_pct": round(0.6 * 100 * v["ten_xy"] / v["E_xy"], 2),
             "across_layers_pct": round(100 * v["ten_z"] / v["E_z"], 2)} for m, v in MAT.items()}
MU = 0.35
WEDGE = (MU + 1.0) / (1.0 - MU)                      # 45 degree lead-in: push / force at the barb, per member
PUSH_LIMIT = 15.0                                    # N, the arm's practical push at the fingertips

# Slice settings (bambu_slice.py: 0.20mm Standard @BBL A1M; CLIP = 3 walls 100 %; DOSER_PLATE = 3 walls 25 %)
LAYER = 0.2


def wall_t(n: int) -> float:
    """Thickness of n walls: 0.42 mm outer wall, then 0.45 mm inner walls at their spacing w - h (1 - pi/4)."""
    return 0.42 + (n - 1) * (0.45 - LAYER * (1 - math.pi / 4))


SLICE = {
    "PETG 3 walls 100 %": dict(walls=3, infill=1.0, top=5, bottom=3),          # bs.CLIP: snaps, caps, pins, clip
    "PLA 2 walls 15 % grid": dict(walls=2, infill=0.15, top=5, bottom=3),      # Studio's stock: C-clip, Base
    "PLA 3 walls 25 % grid": dict(walls=3, infill=0.25, top=5, bottom=3),      # powder-doser's plate settings
    "PLA 4 walls 40 % grid": dict(walls=4, infill=0.40, top=5, bottom=3),      # the lab's finger sleeves (issue 55's
}                                                                              # main shell, sent 2026-11-03)


# ----------------------------------------------------------------------------- mesh
def mesh_shape(shape: cq.Shape, name: str, h_max: float, refine: list = (), h_min: float | None = None,
               straight_midside: bool = False):
    """gmsh tetrahedra (second order) of a CadQuery solid. refine: [(x0, x1, y0, y1, z0, z1, h)] boxes with a finer
    size. Returns nodes (N, 3), tets (M, 10) in CalculiX's C3D10 order, boundary triangles (K, 3) (corner nodes)."""
    import gmsh
    WORK.mkdir(parents=True, exist_ok=True)
    brep = WORK / f"{name}.brep"
    shape.exportBrep(str(brep))
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.option.setNumber("General.NumThreads", 2)
    gmsh.model.add(name)
    gmsh.model.occ.importShapes(str(brep))
    gmsh.model.occ.synchronize()
    gmsh.option.setNumber("Mesh.MeshSizeMax", h_max)
    gmsh.option.setNumber("Mesh.MeshSizeMin", h_min or min([h_max] + [r[6] for r in refine]))
    gmsh.option.setNumber("Mesh.MeshSizeFromCurvature", 0)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.option.setNumber("Mesh.MeshSizeFromPoints", 0)
    gmsh.option.setNumber("Mesh.Algorithm3D", 10)          # HXT
    fields = []
    for r in refine:
        f = gmsh.model.mesh.field.add("Box")
        gmsh.model.mesh.field.setNumber(f, "VIn", r[6])
        gmsh.model.mesh.field.setNumber(f, "VOut", h_max)
        for k, key in enumerate(("XMin", "XMax", "YMin", "YMax", "ZMin", "ZMax")):
            gmsh.model.mesh.field.setNumber(f, key, r[k])
        gmsh.model.mesh.field.setNumber(f, "Thickness", 4 * r[6])
        fields.append(f)
    if fields:
        fmin = gmsh.model.mesh.field.add("Min")
        gmsh.model.mesh.field.setNumbers(fmin, "FieldsList", fields)
        gmsh.model.mesh.field.setAsBackgroundMesh(fmin)
    if straight_midside:                                    # midside nodes on the straight edges, not snapped to
        gmsh.option.setNumber("Mesh.SecondOrderLinear", 1)  # curved faces: no inverted elements at thin features
    gmsh.model.mesh.generate(3)
    gmsh.model.mesh.setOrder(2)
    tags, coords, _ = gmsh.model.mesh.getNodes()
    X = coords.reshape(-1, 3)
    idx = np.zeros(int(tags.max()) + 1, dtype=np.int64)
    idx[tags.astype(np.int64)] = np.arange(len(tags))
    et, _, en = gmsh.model.mesh.getElements(3)
    k = list(et).index(11)
    tets = idx[np.asarray(en[k], dtype=np.int64)].reshape(-1, 10)[:, [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]]
    et2, _, en2 = gmsh.model.mesh.getElements(2)
    k2 = list(et2).index(9)                                 # 6-node triangles
    tris = idx[np.asarray(en2[k2], dtype=np.int64)].reshape(-1, 6)[:, :3]
    gmsh.finalize()
    used = np.unique(tets)                                   # drop nodes not in a tet (none expected)
    remap = -np.ones(len(X), dtype=np.int64)
    remap[used] = np.arange(len(used))
    return X[used], remap[tets], remap[tris]


def regions(X, tets, tris, R_print, slice_key: str):
    """Per element: 'solid' (walls, shells, solid infill) or 'infill' (sparse), from the slice settings. R_print turns
    the part's frame into the print frame (print z up)."""
    from scipy.spatial import cKDTree
    s = SLICE[slice_key]
    if s["infill"] >= 0.999:
        return np.array(["solid"] * len(tets))
    P = X @ np.asarray(R_print).T
    cen = P[tets[:, :4]].mean(axis=1)
    a, b, c = P[tris[:, 0]], P[tris[:, 1]], P[tris[:, 2]]
    n = np.cross(b - a, c - a)
    area = 0.5 * np.linalg.norm(n, axis=1)
    n = n / np.maximum(2 * area, 1e-12)[:, None]
    # orient normals outward: the mesh's boundary triangles from gmsh are consistently oriented per surface but not
    # necessarily outward, so test each against the centroid of the nearest elements
    tet_tree = cKDTree(cen)
    tc = (a + b + c) / 3
    _, j = tet_tree.query(tc)
    flip = np.einsum("ij,ij->i", n, tc - cen[j]) < 0
    n[flip] *= -1
    dist = {}
    for key, sel, t in (("top", n[:, 2] > 0.7, s["top"] * LAYER), ("bottom", n[:, 2] < -0.7, s["bottom"] * LAYER),
                        ("side", np.abs(n[:, 2]) <= 0.7, wall_t(s["walls"]))):
        pts = sample_tris(a[sel], b[sel], c[sel], 0.1)
        if len(pts) == 0:
            dist[key] = (np.full(len(cen), np.inf), t)
            continue
        d, _ = cKDTree(pts).query(cen)
        dist[key] = (d, t)
    solid = np.zeros(len(cen), dtype=bool)
    for d, t in dist.values():
        solid |= d < t
    return np.where(solid, "solid", "infill")


def sample_tris(a, b, c, step):
    """Points over triangles, about `step` apart."""
    out = []
    for p, q, r in zip(a, b, c):
        L = max(np.linalg.norm(q - p), np.linalg.norm(r - p), np.linalg.norm(r - q))
        k = max(1, int(math.ceil(L / step)))
        u, v = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
        m = (u + v) <= k
        u, v = u[m] / k, v[m] / k
        out.append(p + u[:, None] * (q - p) + v[:, None] * (r - p))
    return np.vstack(out) if out else np.zeros((0, 3))


# ----------------------------------------------------------------------------- CalculiX
def moduli(material: str, slice_key: str) -> dict:
    m, s = MAT[material], SLICE[slice_key]
    return {"solid": BEAD * m["E_xy"], "infill": m["E_xy"] * s["infill"] ** 2}


def write_run(name: str, X, tets, region, E: dict, nu: float, fixed: dict, prescribed: dict, cloads: list = (),
              rigid: list = (), extra_nodes: dict | None = None, buckle: int = 0, out_sets: dict | None = None,
              transforms: dict | None = None):
    """Write and run a deck. fixed: {nset: (node ids, dofs)}; prescribed: {nset: (node ids, dof, value)};
    cloads: [(node id, dof, value)]; rigid: [(nset name, node ids, ref node id, rot node id)];
    extra_nodes: {id: xyz} (reference nodes, not in elements). Node ids are 0-based mesh indices; extra ids are
    given as is (>= len(X)). transforms: {nset in fixed: (a, b)}, a cylindrical system with its axis through points a
    and b, so that set's dofs are radial (1), tangential (2) and axial (3). Returns the parsed results."""
    WORK.mkdir(parents=True, exist_ok=True)
    L = ["*HEADING", name, "*NODE, NSET=NALL"]
    L += [f"{i + 1},{x:.6f},{y:.6f},{z:.6f}" for i, (x, y, z) in enumerate(X)]
    for nid, p in (extra_nodes or {}).items():
        L.append(f"{nid + 1},{p[0]:.6f},{p[1]:.6f},{p[2]:.6f}")
    eid = np.arange(1, len(tets) + 1)
    for r in sorted(set(region)):
        sel = np.nonzero(region == r)[0]
        L.append(f"*ELEMENT, TYPE=C3D10, ELSET=E_{r.upper()}")
        L += [f"{eid[e]}," + ",".join(str(v + 1) for v in tets[e]) for e in sel]
    for r in sorted(set(region)):
        L += [f"*MATERIAL, NAME=M_{r.upper()}", "*ELASTIC", f"{E[r]:.4f},{nu}",
              f"*SOLID SECTION, ELSET=E_{r.upper()}, MATERIAL=M_{r.upper()}"]

    def nset(nm, ids):
        L.append(f"*NSET, NSET={nm}")
        ids = np.asarray(ids) + 1
        for k in range(0, len(ids), 12):
            L.append(",".join(str(v) for v in ids[k:k + 12]))

    for nm, (ids, _) in fixed.items():
        nset(nm, ids)
    for nm, (ids, _, _) in prescribed.items():
        nset(nm, ids)
    for nm, ids in (out_sets or {}).items():
        nset(nm, ids)
    for nm, ids, ref, rot in rigid:
        nset(nm, ids)
        L.append(f"*RIGID BODY, NSET={nm}, REF NODE={ref + 1}, ROT NODE={rot + 1}")
    for nm, (a, b) in (transforms or {}).items():
        L += [f"*TRANSFORM, NSET={nm}, TYPE=C", ",".join(f"{v:.6f}" for v in (*a, *b))]
    if fixed:
        L.append("*BOUNDARY")
        for nm, (_, dofs) in fixed.items():
            for d in dofs:
                L.append(f"{nm},{d},{d},0.")
    if buckle:
        L += ["*STEP", f"*BUCKLE\n{buckle}"]
    else:
        L += ["*STEP", "*STATIC"]
    if prescribed:
        L.append("*BOUNDARY")
        for nm, (_, d, v) in prescribed.items():
            L.append(f"{nm},{d},{d},{v:.6f}")
    if cloads:
        L.append("*CLOAD")
        for n, d, v in cloads:
            L.append(f"{n + 1},{d},{v:.6e}")
    for nm in prescribed:
        L += [f"*NODE PRINT, NSET={nm}, TOTALS=ONLY", "RF"]
    for nm in fixed:
        L += [f"*NODE PRINT, NSET={nm}, TOTALS=ONLY", "RF"]
    for nm in (out_sets or {}):
        L += [f"*NODE PRINT, NSET={nm}", "U"]
    if not buckle:
        for r in sorted(set(region)):
            L += [f"*EL PRINT, ELSET=E_{r.upper()}", "E"]
        L += ["*NODE FILE", "U", "*EL FILE", "S, E"]
    L.append("*END STEP")
    inp = WORK / f"{name}.inp"
    inp.write_text("\n".join(L) + "\n")
    t0 = time.time()
    env = {**os.environ, "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS", "2")}
    r = subprocess.run(["ccx", "-i", name], cwd=WORK, capture_output=True, text=True, env=env)
    if r.returncode != 0 or "*ERROR" in r.stdout:
        raise RuntimeError(f"ccx failed on {name}: {r.stdout[-2000:]}")
    res = read_dat(WORK / f"{name}.dat", len(tets))
    res["seconds"] = round(time.time() - t0, 1)
    if buckle:
        res["buckling_factors"] = read_buckle(WORK / f"{name}.dat")
    return res


def read_dat(path: pathlib.Path, n_elem: int) -> dict:
    txt = path.read_text().splitlines()
    out = {"totals": {}, "U": {}}
    eps = []
    mode, cur = None, None
    for line in txt:
        s = line.strip()
        if not s:
            continue
        m = re.match(r"total force \(fx,fy,fz\) for set (\S+)", s)
        if m:
            mode, cur = "tot", m.group(1)
            continue
        m = re.match(r"displacements \(vx,vy,vz\) for set (\S+)", s)
        if m:
            mode, cur = "u", m.group(1)
            out["U"][cur] = {}
            continue
        if s.startswith("strains"):
            mode = "e"
            continue
        if s[0].isalpha():
            mode = None
            continue
        p = s.split()
        try:
            v = [float(t) for t in p]
        except ValueError:
            continue
        if mode == "tot" and len(v) == 3:
            out["totals"][cur] = v
        elif mode == "u" and len(v) == 4:
            out["U"][cur][int(v[0]) - 1] = v[1:]
        elif mode == "e" and len(v) == 8:
            eps.append(v)
    if eps:
        e = np.array(eps)
        out["eps_elem"] = e[:, 0].astype(int) - 1
        out["eps"] = e[:, 2:]                     # exx eyy ezz exy exz eyz (tensor shear)
    return out


def read_buckle(path: pathlib.Path) -> list:
    txt = path.read_text()
    m = re.search(r"B U C K L I N G   F A C T O R   O U T P U T(.*?)(\n\s*\n\s*\n|\Z)", txt, re.S)
    vals = []
    if m:
        for line in m.group(1).splitlines():
            p = line.split()
            if len(p) == 2 and p[0].isdigit():
                vals.append(float(p[1]))
    return vals


def principal(eps6: np.ndarray) -> np.ndarray:
    """Max principal strain of each (exx, eyy, ezz, exy, exz, eyz) row (tensor shear)."""
    T = np.zeros((len(eps6), 3, 3))
    T[:, 0, 0], T[:, 1, 1], T[:, 2, 2] = eps6[:, 0], eps6[:, 1], eps6[:, 2]
    T[:, 0, 1] = T[:, 1, 0] = eps6[:, 3]
    T[:, 0, 2] = T[:, 2, 0] = eps6[:, 4]
    T[:, 1, 2] = T[:, 2, 1] = eps6[:, 5]
    return np.linalg.eigvalsh(T)[:, -1]


def tet_volumes(X, tets):
    a, b, c, d = (X[tets[:, k]] for k in range(4))
    return np.abs(np.einsum("ij,ij->i", b - a, np.cross(c - a, d - a))) / 6.0


def ip_coords(X, tets):
    """Coordinates of the four Gauss points of each C3D10 (CalculiX's order), shape (M, 4, 3)."""
    a, b = 0.5854101966249685, 0.1381966011250105
    L = np.array([[b, b, b], [a, b, b], [b, a, b], [b, b, a]])    # (xi, eta, zeta) per point
    V = X[tets[:, :4]]                                              # corner coordinates
    out = np.empty((len(tets), 4, 3))
    for k, (xi, et, ze) in enumerate(L):
        w0 = 1 - xi - et - ze
        out[:, k] = w0 * V[:, 0] + xi * V[:, 1] + et * V[:, 2] + ze * V[:, 3]
    return out


# ----------------------------------------------------------------------------- results helpers
def strain_summary(res, X, tets, axis: int, member: callable, root: callable, away: float = 0.5) -> dict:
    """Peak strains. member(p) -> bool: integration points in the flexing member; root(p) -> distance (mm) of a point
    from the member's root plane, along the member. axis: the member's long axis (0, 1, 2), for the bending strain."""
    P = ip_coords(X, tets).reshape(-1, 3)
    e = res["eps"]
    order = np.argsort(res["eps_elem"], kind="stable")
    e = e[order]
    ep1 = principal(e)
    e_ax = e[:, axis]
    inm = member(P)
    far = inm & (root(P) >= away)
    k = int(np.argmax(np.where(inm, ep1, -np.inf)))
    return {"peak_principal_pct": round(100 * float(ep1[inm].max()), 3),
            "peak_principal_at": [round(float(v), 2) for v in P[k]],
            f"bending_strain_{away}mm_or_more_from_root_pct": round(100 * float(np.abs(e_ax[far]).max()), 3)}


def box_nodes(X, x0=-1e9, x1=1e9, y0=-1e9, y1=1e9, z0=-1e9, z1=1e9, tol=1e-6):
    m = ((X[:, 0] >= x0 - tol) & (X[:, 0] <= x1 + tol) & (X[:, 1] >= y0 - tol) & (X[:, 1] <= y1 + tol)
         & (X[:, 2] >= z0 - tol) & (X[:, 2] <= z1 + tol))
    return np.nonzero(m)[0]


def rect_formula(E, t, w, L, delta, n=1):
    """Shigley Table A-9 case 1 (cantilever, end load): F = 3 E I y / L^3; strain at the root 3 y c / L^2."""
    I = w * t ** 3 / 12
    F = 3 * E * I * delta / L ** 3
    return {"force_at_barb_N": round(F, 3), "push_N": round(n * F * WEDGE, 2),
            "root_strain_pct": round(100 * 1.5 * t * delta / L ** 2, 3)}


# ----------------------------------------------------------------------------- the snaps
def snap_case(key: str, shape, material: str, slice_key: str, R_print, h_max, refine, fixed_fn, push_fn, push_dof,
              delta, n_members, axis, member_fn, root_fn, formula: dict, extra: dict, net_delta=None, mesh_note=""):
    """Force-controlled: 1 N spread over the barb's contact face (so the barb is free to turn, as on a line contact),
    then everything scaled (linear) to the load that moves that face delta on average."""
    X, tets, tris = mesh_shape(shape, key, h_max, refine)
    print(f"  {key}: {len(X)} nodes, {len(tets)} elements", flush=True)
    if len(X) > 260000:
        raise RuntimeError(f"{key}: mesh too big ({len(X)} nodes)")
    reg = regions(X, tets, tris, R_print, slice_key)
    E = moduli(material, slice_key)
    fix = fixed_fn(X)
    push = push_fn(X)
    if len(fix[0]) == 0 or len(push) == 0:
        raise RuntimeError(f"{key}: empty node set (fixed {len(fix[0])}, push {len(push)})")
    sg = 1.0 if delta > 0 else -1.0
    res = write_run(key, X, tets, reg, E, MAT[material]["nu"], {"FIX": fix}, {},
                    cloads=[(n, push_dof, sg / len(push)) for n in push], out_sets={"PUSH": push})
    u = float(np.mean([res["U"]["PUSH"][n][push_dof - 1] for n in push]))
    sc = abs(delta) / abs(u)
    res["eps"] = res["eps"] * sc
    F = sc
    st = strain_summary(res, X, tets, axis, member_fn, root_fn)
    out = {"material": material, "slice": slice_key, "elements": int(len(tets)), "nodes": int(len(X)),
           "mesh_mm": {"max": h_max, "refined": [r[6] for r in refine]}, "ccx_seconds": res["seconds"],
           "solid_elements_share": round(float(np.mean(reg == "solid")), 3),
           "E_MPa": {k: round(v, 1) for k, v in E.items()},
           "delta_mm": abs(delta), "stiffness_at_barb_N_per_mm": round(1.0 / abs(u), 3),
           "force_at_barb_N": round(F, 3), "members": n_members,
           "push_N": round(n_members * F * WEDGE, 2), **st,
           "allowable_pct": ALLOW[material], "closed_form": formula, **extra}
    if net_delta:
        s = net_delta / abs(delta)
        out["at_net_deflection"] = {"delta_mm": net_delta, "force_at_barb_N": round(F * s, 3),
                                    "push_N": round(n_members * F * WEDGE * s, 2),
                                    "peak_principal_pct": round(st["peak_principal_pct"] * s, 3),
                                    "bending_strain_pct": round(st["bending_strain_0.5mm_or_more_from_root_pct"] * s, 3)}
    out["verdict"] = verdict(st["peak_principal_pct"], material, out["push_N"])
    if mesh_note:
        out["note"] = mesh_note
    return out


def verdict(peak_pct, material, push):
    a = ALLOW[material]
    v = []
    v.append("strain ok for one-time assembly" if peak_pct <= a["once_pct"] else "strain OVER the one-time allowable")
    v.append("ok to take apart and refit" if peak_pct <= a["repeated_pct"] else "over the repeated-assembly allowable")
    v.append("push within 15 N" if push <= PUSH_LIMIT else "push OVER 15 N")
    return "; ".join(v)


def hinge_cap(prong_t=A.CAP_PRONG_T, barb=A.CAP_BARB, cavity_top=7.5, root_r=0.0):
    """arm_doser.hinge_cap('left'), in the level frame, with the prong's thickness, barb and free length (the cavity's
    height over the tower top) as parameters, and an optional fillet radius at the prong's root."""
    side = "left"
    x0, x1 = A.TOWERS[side]
    xc = (x0 + x1) / 2
    y0, z0 = A.HINGE
    yb, yf = y0 - A.SEAT_W / 2, y0 + A.SEAT_W / 2
    zt = 46.45
    bottom = z0 + A.PIN_R + 0.1
    w0, w1 = xc - A.CAP_W / 2, xc + A.CAP_W / 2
    top = max(zt + 9.5, zt + cavity_top + 2.0)
    block = A.box(w0, xc + 5.7, yb - 6.0, yf + 0.7, zt, top)
    front = A.box(w0, w1, yf - 3.1, yf - 0.1, bottom, zt + 0.5)
    prong_back, prong_front = yb + 0.1, yb + 0.1 + prong_t
    cavity = A.box(w0 - 0.01, w1 + 0.4, yb - 0.6, prong_front + 0.9, zt - 0.1, zt + cavity_top)
    prong = A.box(w0, w1, prong_back, prong_front, bottom, zt + cavity_top + 1.5)
    bz = A.yz([(prong_back, 43.55), (prong_back - barb, 43.55), (prong_back - barb, 42.95),
               (prong_back, 42.95 - barb)], w0, w1)
    c = A.cut(block, cavity)
    s = A.fuse(c, front, prong, bz)
    if root_r > 0:
        s = fillet_root(s, root_r, zt + cavity_top, (prong_back, prong_front))
    geo = dict(xc=xc, w0=w0, w1=w1, yb=yb, prong_back=prong_back, prong_front=prong_front, zt=zt,
               root_z=zt + cavity_top, top=top, barb_tip_y=prong_back - barb, L=(zt + cavity_top) - 43.25)
    return s, geo


def fillet_root(s, r, z_root, yrange):
    """Fillet the concave edges along x at the prong's root (z = z_root, y at the prong's faces)."""
    edges = []
    for e in s.Edges():
        bb = e.BoundingBox()
        if abs(bb.zmin - z_root) < 1e-3 and abs(bb.zmax - z_root) < 1e-3 and bb.xlen > 1.0 and bb.ylen < 1e-3:
            if min(abs(bb.ymin - yrange[0]), abs(bb.ymin - yrange[1])) < 1e-3:
                edges.append(e)
    if not edges:
        return s
    return s.fillet(r, edges)


def case_hinge_cap(prong_t=A.CAP_PRONG_T, barb=A.CAP_BARB, cavity_top=7.5, root_r=0.0, key="hinge-cap", h=0.15,
                   h_corner=None):
    s, g = hinge_cap(prong_t, barb, cavity_top, root_r)
    R = np.array([[0, 0, -1.0], [0, 1.0, 0], [1.0, 0, 0]])     # slice_doser's X_UP: print z = level x (on its side)
    refine = [(g["w0"] - 0.1, g["w1"] + 0.1, g["prong_back"] - 0.3, g["prong_front"] + 0.3,
               g["root_z"] - 1.2, g["root_z"] + 0.5, h),
              (g["w0"] - 0.1, g["w1"] + 0.1, g["prong_back"] - barb - 0.2, g["prong_front"] + 0.3, 40.4, g["root_z"], 0.3)]
    if h_corner:                                     # a fine box along each root corner
        c = max(root_r, 0.1) + 0.25
        for yf, sg in ((g["prong_back"], -1), (g["prong_front"], 1)):
            y0, y1 = sorted((yf - sg * 0.05, yf + sg * c))
            refine.append((g["w0"] - 0.1, g["w1"] + 0.1, y0, y1, g["root_z"] - c, g["root_z"] + 0.05, h_corner))
    fixed = lambda X: (box_nodes(X, z0=g["top"] - 1e-3), (1, 2, 3))              # the block's top: the fingertip
    push = lambda X: box_nodes(X, y0=g["barb_tip_y"] - 1e-3, y1=g["barb_tip_y"] + 1e-3, z0=42.95, z1=43.55)
    member = lambda P: ((P[:, 1] > g["prong_back"] - 0.01) & (P[:, 1] < g["prong_front"] + 0.01)
                        & (P[:, 2] > 40.4) & (P[:, 2] < g["root_z"] + 0.6) & (P[:, 0] > g["w0"] - 0.01)
                        & (P[:, 0] < g["w1"] + 0.01))
    root = lambda P: g["root_z"] - P[:, 2]
    E = MAT["PETG"]["E_xy"] * BEAD
    f = rect_formula(E, prong_t, A.CAP_W, g["L"], barb)
    f["as"] = f"snaps.json's cantilever with L = {g['L']:.2f} mm (cavity top to the barb's middle), E = {E:.0f} MPa"
    return snap_case(key, s, "PETG", "PETG 3 walls 100 %", R, 0.8, refine, fixed, push, 2, barb, 1, 2,
                     member, root, f, {"prong_t_mm": prong_t, "barb_mm": barb, "free_length_mm": round(g["L"], 2),
                                       "root_fillet_mm": root_r, "mesh_at_corner_mm": h_corner or h},
                     net_delta=barb - 0.1, mesh_note="block's top face held (the fingertip); barb tip pushed +y")


def case_hinge_cap_hold(prong_t=A.CAP_PRONG_T, barb=A.CAP_BARB, cavity_top=7.5, root_r=0.0, key="hinge-cap-hold",
                        h=0.15, F_hold=80.0, F_lift=40.0):
    """The cap holding the pin down: the pocket's ceiling pushes down on the barb's top where they overlap (y from the
    barb's tip to the seat's back wall, 0.5 mm), the block held. Two unit loads: down (the catch force) and along -y
    (friction at the catch, against the barb sliding out). From them: how far the barb slides out per newton held,
    the friction needed to stop it (self-locking), the load at which a frictionless catch lets go (0.5 mm of
    overlap), and the strain in the prong at F_hold (the README's 64-80 N)."""
    s, g = hinge_cap(prong_t, barb, cavity_top, root_r)
    refine = [(g["w0"] - 0.1, g["w1"] + 0.1, g["prong_back"] - 0.3, g["prong_front"] + 0.3,
               g["root_z"] - 1.2, g["root_z"] + 0.5, h),
              (g["w0"] - 0.1, g["w1"] + 0.1, g["prong_back"] - barb - 0.2, g["prong_front"] + 0.3, 40.4, g["root_z"], 0.3)]
    X, tets, tris = mesh_shape(s, key, 0.8, refine)
    print(f"  {key}: {len(X)} nodes, {len(tets)} elements", flush=True)
    reg = np.array(["solid"] * len(tets))
    E = moduli("PETG", "PETG 3 walls 100 %")
    fix = box_nodes(X, z0=g["top"] - 1e-3)
    yb = g["yb"]
    catch = box_nodes(X, y0=g["barb_tip_y"], y1=yb, z0=43.55 - 1e-3, z1=43.55 + 1e-3)
    tip = box_nodes(X, y0=g["barb_tip_y"] - 1e-3, y1=g["barb_tip_y"] + 1e-3, z0=42.95, z1=43.55)
    out = {"catch_nodes": int(len(catch)), "overlap_mm": round(yb - g["barb_tip_y"], 3)}
    member = lambda P: ((P[:, 1] > g["prong_back"] - 0.01) & (P[:, 1] < g["prong_front"] + 0.01)
                        & (P[:, 2] > 43.9) & (P[:, 2] < g["root_z"] - 0.5))
    U = {}
    for lname, dof, val in (("down", 3, -1.0), ("friction", 2, -1.0)):
        res = write_run(f"{key}-{lname}", X, tets, reg, E, 0.35, {"FIX": (fix, (1, 2, 3))}, {},
                        cloads=[(n, dof, val / len(catch)) for n in catch], out_sets={"TIP": tip})
        U[lname] = float(np.mean([res["U"]["TIP"][n][1] for n in tip]))
        if lname == "down":
            P = ip_coords(X, tets).reshape(-1, 3)
            e = res["eps"][np.argsort(res["eps_elem"], kind="stable")]
            ep1 = principal(e) * F_hold
            m = member(P)
            out[f"frictionless, at {F_hold:g} N: peak principal strain in the prong, 0.5 mm or more from the root and "
                "above the barb (%)"] = round(100 * float(ep1[m].max()), 3)
            out[f"frictionless, at {F_hold:g} N: that as stress, E x strain (MPa)"] = round(E["solid"] * float(ep1[m].max()), 1)
            out[f"frictionless, at {F_hold:g} N: peak principal strain anywhere in the prong incl. the root corner (%)"] = round(
                100 * float(ep1[(P[:, 1] > g["prong_back"] - 0.01) & (P[:, 1] < g["prong_front"] + 0.01) & (P[:, 2] > 43.9)].max()), 3)
            out[f"frictionless, at {F_lift:g} N (the lift alone): peak principal strain in the prong, as above (%)"] = round(
                100 * float(ep1[m].max()) * F_lift / F_hold, 3)
            out[f"load at which the prong's strain reaches PETG's 34 MPa / E (frictionless) (N)"] = round(
                F_hold * (34.0 / E["solid"]) / float(ep1[m].max()), 1)
    a, b = U["down"], U["friction"]
    out["barb slides out per newton held, frictionless (mm/N)"] = round(a, 5)
    out["barb moves per newton of friction (mm/N)"] = round(b, 5)
    ov = yb - g["barb_tip_y"]
    out["frictionless: lets go at (N)"] = round(ov / a, 1) if a > 0 else None
    out["friction at the catch that stops it sliding out (self-locking above)"] = round(-a / b, 3) if b < 0 < a else None
    for mu in (0.1, 0.2, 0.35):
        d = a + mu * b
        out[f"mu {mu}: lets go at (N)"] = round(ov / d, 1) if d > 0 else "never (self-locking)"
    out["E_MPa"] = round(E["solid"], 1)
    out["allowable_pct"] = ALLOW["PETG"]
    return out


def collar_clip(close=0.0, clip_t=A.CLIP_T, barb=A.CLIP_BARB, bridge_t=1.8, root_r=0.0):
    """arm_doser.collar_clip(), in the ears' own frame (x across the split, y out along the ears, z along the auger),
    with the leg thickness, barb and bridge thickness as parameters."""
    (ar, al) = A.EAR_A
    gap = 0.05
    ir, il = ar - gap + close / 2, al + gap - close / 2
    b0, b1 = A.EAR_TOP + 0.3, A.EAR_TOP + 0.3 + bridge_t
    catch = A.GROOVE_B[1] - 0.05
    bot = catch - 0.15 - barb - 0.45
    y0, y1 = A.COLLAR_CLIP_Y
    P = [A._xy([(ir - clip_t, b0), (il + clip_t, b0), (il + clip_t, b1), (ir - clip_t, b1)], y0, y1),
         A._xy([(ir - clip_t, bot), (ir, bot), (ir, b1), (ir - clip_t, b1)], y0, y1),
         A._xy([(il, bot), (il + clip_t, bot), (il + clip_t, b1), (il, b1)], y0, y1),
         A._xy([(ir, catch), (ir + barb, catch), (ir + barb, catch - 0.15), (ir, catch - 0.15 - barb)], y0, y1),
         A._xy([(il, catch), (il - barb, catch), (il - barb, catch - 0.15), (il, catch - 0.15 - barb)], y0, y1)]
    s = A.fuse(*P)
    if root_r > 0:                                   # the inside corners where the legs meet the bridge
        edges = [e for e in s.Edges() if e.BoundingBox().zlen > 1.0 and e.BoundingBox().xlen < 1e-3
                 and e.BoundingBox().ylen < 1e-3 and abs(e.BoundingBox().ymin - b0) < 1e-3
                 and min(abs(e.BoundingBox().xmin - ir), abs(e.BoundingBox().xmin - il)) < 1e-3]
        s = s.fillet(root_r, edges)
    geo = dict(ir=ir, il=il, b0=b0, b1=b1, catch=catch, bot=bot, z0=y0, z1=y1, t=clip_t, barb=barb,
               L=b0 - (catch - 0.15 - barb / 2))
    return s, geo


def case_collar_clip(clip_t=A.CLIP_T, barb=A.CLIP_BARB, bridge_t=1.8, key="collar-clip", h=0.15, root_r=0.0, h_corner=None):
    s, g = collar_clip(0.0, clip_t, barb, bridge_t, root_r)
    # printed flat (slice_doser's Y_UP: print z = level y = this frame's z): the legs flex in the layers
    R = np.eye(3)
    xm = 0.5 * (g["ir"] + g["il"])
    refine = [(g["ir"] - g["t"] - 0.2, g["ir"] + 0.6, g["b0"] - 1.2, g["b0"] + 0.5, g["z0"] - 0.1, g["z1"] + 0.1, h),
              (g["il"] - 0.6, g["il"] + g["t"] + 0.2, g["b0"] - 1.2, g["b0"] + 0.5, g["z0"] - 0.1, g["z1"] + 0.1, h),
              (g["ir"] - g["t"] - 0.2, g["ir"] + barb + 0.2, g["bot"] - 0.2, g["b0"], g["z0"] - 0.1, g["z1"] + 0.1, 0.3),
              (g["il"] - barb - 0.2, g["il"] + g["t"] + 0.2, g["bot"] - 0.2, g["b0"], g["z0"] - 0.1, g["z1"] + 0.1, 0.3)]
    if h_corner:                                     # a fine box along each inside corner
        c = max(root_r, 0.1) + 0.25
        refine += [(g["ir"] - 0.05, g["ir"] + c, g["b0"] - c, g["b0"] + 0.05, g["z0"] - 0.1, g["z1"] + 0.1, h_corner),
                   (g["il"] - c, g["il"] + 0.05, g["b0"] - c, g["b0"] + 0.05, g["z0"] - 0.1, g["z1"] + 0.1, h_corner)]
    top = box_nodes  # alias

    def fixed(X):
        # the fingertip on the bridge's top: no y motion there; x and z held only along its middle line
        t = top(X, y0=g["b1"] - 1e-3)
        return t, (2,)

    def push(X):
        return box_nodes(X, x0=g["ir"] + barb - 1e-3, x1=g["ir"] + barb + 1e-3, y0=g["catch"] - 0.15, y1=g["catch"])

    def push_l(X):
        return box_nodes(X, x0=g["il"] - barb - 1e-3, x1=g["il"] - barb + 1e-3, y0=g["catch"] - 0.15, y1=g["catch"])

    X, tets, tris = mesh_shape(s, key, 0.6, refine)
    print(f"  {key}: {len(X)} nodes, {len(tets)} elements", flush=True)
    reg = regions(X, tets, tris, R, "PETG 3 walls 100 %")
    E = moduli("PETG", "PETG 3 walls 100 %")
    mid = box_nodes(X, x0=xm - 0.3, x1=xm + 0.3, y0=g["b1"] - 1e-3)
    midz = mid[np.abs(X[mid, 2] - 0.5 * (g["z0"] + g["z1"])) < 0.35]
    fx = {"FIXY": (fixed(X)[0], (2,)), "FIXX": (mid, (1,)), "FIXZ": (midz if len(midz) else mid[:1], (3,))}
    pr, pl = push(X), push_l(X)
    cl = [(n, 1, -1.0 / len(pr)) for n in pr] + [(n, 1, 1.0 / len(pl)) for n in pl]
    res = write_run(key, X, tets, reg, E, MAT["PETG"]["nu"], fx, {}, cloads=cl, out_sets={"PUSHR": pr, "PUSHL": pl})
    ur = -float(np.mean([res["U"]["PUSHR"][n][0] for n in pr]))
    ul = float(np.mean([res["U"]["PUSHL"][n][0] for n in pl]))
    sc = barb / (0.5 * (ur + ul))
    res["eps"] = res["eps"] * sc
    Fr = Fl = sc
    member = lambda P: (((P[:, 0] > g["ir"] - g["t"] - 0.01) & (P[:, 0] < g["ir"] + 0.01)) |
                        ((P[:, 0] > g["il"] - 0.01) & (P[:, 0] < g["il"] + g["t"] + 0.01))) & (P[:, 1] < g["b1"] + 0.01)
    root = lambda P: g["b0"] - P[:, 1]
    st = strain_summary(res, X, tets, 1, member, root)
    Eb = MAT["PETG"]["E_xy"] * BEAD
    f = rect_formula(Eb, g["t"], g["z1"] - g["z0"], g["L"], barb, 2)
    f["as"] = f"snaps.json's cantilever, L = {g['L']:.2f} mm (bridge's underside to the barb's middle), rigid bridge, E = {Eb:.0f}"
    F = 0.5 * (Fr + Fl)
    out = {"material": "PETG", "slice": "PETG 3 walls 100 %", "elements": int(len(tets)), "nodes": int(len(X)),
           "mesh_mm": {"max": 0.5, "refined": [h]}, "ccx_seconds": res["seconds"], "E_MPa": {k: round(v, 1) for k, v in E.items()},
           "delta_mm": barb, "force_at_barb_N": round(F, 3), "members": 2, "push_N": round(2 * F * WEDGE, 2), **st,
           "allowable_pct": ALLOW["PETG"], "closed_form": f, "leg_t_mm": g["t"], "barb_mm": barb, "bridge_t_mm": bridge_t,
           "free_length_mm": round(g["L"], 2), "root_fillet_mm": root_r, "mesh_at_corner_mm": h_corner or h,
           "at_net_deflection": {"delta_mm": barb - 0.05, "force_at_barb_N": round(F * (barb - 0.05) / barb, 3),
                                 "push_N": round(2 * F * WEDGE * (barb - 0.05) / barb, 2),
                                 "peak_principal_pct": round(st["peak_principal_pct"] * (barb - 0.05) / barb, 3)},
           "note": "both barbs pushed out by the barb's depth; the bridge's top held in y (the fingertip), its middle in x; "
                   "the bridge bends too, which the formula leaves out"}
    out["verdict"] = verdict(st["peak_principal_pct"], "PETG", out["push_N"])
    return out


def case_motor_clip(key="motor-clip", h=0.15, root_r=0.0, h_corner=None):
    """dfa/motor-clip.step (the plate's frame). The outer leg's barb pushed out (-x) 0.6 mm, the cap and tongue held
    from 6 mm in from the leg's outer face, as as_printed.py's voxel model did. root_r > 0 rounds the legs' inner
    root corners (the edges along y where each leg's inner face meets the cap: in the print's layer plane, so the
    bead rounds them), meshed at h_corner."""
    import animate_station as st
    s = cq.importers.importStep(str(SC / "dfa" / "motor-clip.step")).val()
    W = st.WALL
    x0, z1, lb = W["x0"] * 1000, W["z1"] * 1000, st.LEG_BOT * 1000
    t, barb, y0, y1 = st.CLIP_T * 1000, st.CLIP_BARB * 1000, W["y0"] * 1000, st.LEG_Y1 * 1000
    xl0, xb = x0 + 0.1, x0 + 0.1 + t + barb
    a = (z1 - lb) - (st.BARB_RISE * 1000 + 1.5) / 2
    if root_r > 0:
        bbs = s.BoundingBox()
        x_in = (xl0 + t, bbs.xmax - 0.1 - t)                  # each leg's inner face (the clip is symmetric)
        edges = [e for e in s.Edges()
                 if abs(e.BoundingBox().zmin - z1) < 1e-3 and abs(e.BoundingBox().zmax - z1) < 1e-3
                 and e.BoundingBox().ylen > 1.0 and e.BoundingBox().xlen < 1e-3
                 and min(abs(e.BoundingBox().xmin - xi) for xi in x_in) < 1e-3]
        v0 = s.Volume()
        s = s.fillet(root_r, edges)
        print(f"  {key}: filleted {len(edges)} root edges, r {root_r}, volume +{s.Volume() - v0:.4f} mm3", flush=True)
    R = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])     # turned +90 about x: its y0 face on the bed
    refine = [(xl0 - 0.2, xl0 + t + 0.5, y0 - 0.2, y1 + 0.2, z1 - 1.2, z1 + 0.5, h),
              (xl0 - 0.2, xb + 0.2, y0 - 0.2, y1 + 0.2, lb - 0.2, z1, 0.3)]
    if h_corner:                                              # a fine box along the bent leg's inner root corner
        c = max(root_r, 0.1) + 0.25
        refine.append((xl0 + t - 0.05, xl0 + t + c, y0 - 0.1, y1 + 0.1, z1 - 0.05, z1 + c, h_corner))
    fixed = lambda X: (box_nodes(X, x0=xl0 + 6.0), (1, 2, 3))
    push = lambda X: box_nodes(X, x0=xb - 1e-3, x1=xb + 1e-3, z0=lb + 0.8, z1=lb + 1.5)
    member = lambda P: (P[:, 0] > xl0 - 0.01) & (P[:, 0] < xl0 + t + 0.01) & (P[:, 2] < z1 + 0.6)
    root = lambda P: z1 - P[:, 2]
    E = MAT["PETG"]["E_xy"] * BEAD
    w = y1 - y0
    f = rect_formula(E, t, w, a, 0.6, 2)
    f["as"] = f"14 x 1.2 x {w:.2f} mm leg, a = {a:.2f} mm to the barb's working faces, E = {E:.0f}"
    vox = json.loads((SC / "fea" / "as_printed.json").read_text())["cases"]
    vs = vox["as sliced: 3 walls, 100 % infill (sliced/motor-clip)"]
    vc = vox["solid CAD, E = 2.0 GPa (the clip check's assumption)"]
    extra = {"as_printed_voxel_FE": {
        "as sliced, force for 0.6 mm (N)": vs["force to spread the leg 0.60 mm (N)"],
        "as sliced, peak strain near the root (%)": vs["peak strain anywhere near the root, at that spread (%)"],
        "as sliced, bending strain 0.4-1.2 mm below the root (%)": vs["bending strain in the leg 0.4-1.2 mm below its root, at that spread (%)"],
        "solid CAD at 2.0 GPa, force (N)": vc["force to spread the leg 0.60 mm (N)"],
        "solid CAD, peak strain near the root (%)": vc["peak strain anywhere near the root, at that spread (%)"]},
        "clip_press_mujoco_peak_press_N": {"PETG mu 0.35": 4.6}}
    extra.update({"root_fillet_mm": root_r, "mesh_at_corner_mm": h_corner or h})
    return snap_case(key, s, "PETG", "PETG 3 walls 100 %", R, 0.6, refine, fixed, push, 1, -0.6, 2, 2,
                     member, root, f, extra, mesh_note="cap and tongue held from 6 mm in; outer barb pushed out 0.6 mm "
                                                       "(barb 0.7 less the 0.1 mm gap)")


def case_stand_pin(grip=13.8, key=None, h=0.15):
    key = key or f"stand-pin-{grip:g}"
    s = A.stand_pin(grip)
    R = np.diag([1.0, -1.0, -1.0])                            # standing on its head
    zc = -(grip + 0.1)
    refine = [(-3.5, 3.5, 0.9, 3.6, -A.SPIN_ROOT - 2.7, -A.SPIN_ROOT + 0.3, h),
              (-3.5, 3.5, 0.9, 3.6, zc - 1.0, -A.SPIN_ROOT, 0.3)]
    fixed = lambda X: (box_nodes(X, z0=A.SPIN_HEAD[1] - 1e-3), (1, 2, 3))      # the head's top: the fingertip
    r_out = A.SPIN_R + A.SPIN_BARB

    def push(X):
        rr = np.hypot(X[:, 0], X[:, 1] - (A.SPIN_R + A.SPIN_BARB - A.STAND_HOLE_R))
        m = (X[:, 1] > 1.3) & (np.abs(rr - A.STAND_HOLE_R) < 0.02) & (X[:, 2] <= zc + 1e-3) & (X[:, 2] >= zc - 0.3)
        return np.nonzero(m)[0]

    member = lambda P: (P[:, 1] > A.SPIN_SLOT / 2 - 0.01) & (P[:, 2] < -A.SPIN_ROOT + 1.3) & (P[:, 2] > zc - 1.0)
    root = lambda P: -A.SPIN_ROOT - P[:, 2]
    delta = A.SPIN_R + A.SPIN_BARB - A.STAND_HOLE_R
    snaps = json.loads((SC / "arm-doser" / "snaps.json").read_text())[f"stand pin, {grip:g} mm grip, 2 prongs"]
    E = MAT["PETG"]["E_xy"] * BEAD
    f = {"force_at_barb_N": round(snaps["force_each_N"] * E / 2000, 3), "push_N": round(snaps["push_N"] * E / 2000, 2),
         "root_strain_pct": snaps["strain_pct"], "as": f"snaps.json's D-section prong, L = {snaps['length_mm']} mm, scaled to E = {E:.0f}"}
    return snap_case(key, s, "PETG", "PETG 3 walls 100 %", R, 0.5, refine, fixed, push, 2, -delta, 2, 2,
                     member, root, f, {"grip_mm": grip}, mesh_note=f"head held; one prong's barb pushed in {delta:.2f} mm "
                                                                  "(the other prong is the same)")


def case_c_clip(key="c-clip-hook", h=0.15):
    """One C-clip hook with a block of the clip's body over its root (the clip's own STEP is in #193's frame; this is the
    hook as arm_doser._hook_geometry builds it, level frame, front clip, the hook on the -x side)."""
    yc = A.CLIP_Y["c-clip-2"]
    arm, barb, relief, _, _ = A._hook_geometry(yc)[0]
    bb = arm.BoundingBox()
    # the clip's body over the hook's root (z >= 20): a block 6 mm either side and 5 mm tall, PLA at the clip's settings
    body = A.box(bb.xmin - 4.0, bb.xmax + 4.0, yc - A.HOOK_W / 2 - 1.0, yc + A.HOOK_W / 2 + 1.0, 20.0, 25.0)
    s = A.fuse(body, arm, barb)
    R = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])     # slice_doser's Y_UP: on its side, print z = level y
    face = bb.xmin                                          # the barb points -x (away from the auger's axis)
    refine = [(bb.xmin - 0.3, bb.xmax + 0.3, yc - 6.2, yc + 6.2, 18.8, 20.5, h),
              (bb.xmin - A.BARB - 0.2, bb.xmax + 0.2, yc - 6.2, yc + 6.2, 2.0, 20.0, 0.35)]
    fixed = lambda X: (box_nodes(X, z0=25.0 - 1e-3), (1, 2, 3))
    push = lambda X: box_nodes(X, x0=face - A.BARB - 1e-3, x1=face - A.BARB + 1e-3)
    member = lambda P: (P[:, 0] > bb.xmin - 0.01) & (P[:, 0] < bb.xmax + 0.01) & (P[:, 2] < 20.6)
    root = lambda P: 20.0 - P[:, 2]
    L = 20.0 - (A.SLAB_Z[0] + 0.1 + A.HOOK_CATCH) / 2
    E = MAT["PLA"]["E_xy"] * BEAD
    f = rect_formula(E, A.HOOK_T, A.HOOK_W, L, A.BARB, 2)
    f["as"] = f"snaps.json's cantilever, L = {L:.2f} mm, E = {E:.0f}"
    return snap_case(key, s, "PLA", "PLA 2 walls 15 % grid", R, 0.6, refine, fixed, push, 1, A.BARB, 2, 2,
                     member, root, f, {}, net_delta=A.BARB - 0.1,
                     mesh_note="hook plus a 5 mm block of the clip's body over its root (held at its top)")


def case_servo_hook(key="servo-hook", h=0.15):
    """One servo hook in a block of the Base's slab (6 mm, top at z 0.18), with its relief slot, PLA at the Base's
    settings. From arm_doser._servo_hook on servo-body-1's first tab."""
    tab = A.SERVO_TABS["servo-body-1"]
    ytab = tab["y"][0]
    wall, barb, reliefs, stop = A._servo_hook(tab, ytab)
    bb = wall.BoundingBox()
    slab = A.box(bb.xmin - 5.0, bb.xmax + 5.0, bb.ymin - 3.0, bb.ymax + 3.0, -5.82, A.BASE_TOP)
    slab = A.cut(slab, *reliefs)
    s = A.fuse(slab, wall, barb)
    R = np.eye(3)                                          # the Base prints posts up
    s_dir = tab["post"]                                    # the barb points +x for post = +1
    tipx = (bb.xmax if s_dir > 0 else bb.xmin) + s_dir * A.SERVO_BARB
    catch = tab["z"][1] + A.SERVO_CATCH
    refine = [(bb.xmin - 0.3, bb.xmax + 0.3, bb.ymin - 0.3, bb.ymax + 0.3, -4.3, -2.6, h),
              (bb.xmin - 0.3 - A.SERVO_BARB, bb.xmax + 0.3 + A.SERVO_BARB, bb.ymin - 0.3, bb.ymax + 0.3, -1.5, bb.zmax + 0.2, 0.35)]
    fixed = lambda X: (box_nodes(X, z1=-5.82 + 1e-3), (1, 2, 3))
    push = lambda X: box_nodes(X, x0=tipx - 1e-3, x1=tipx + 1e-3, z0=catch, z1=catch + 0.5)
    member = lambda P: (P[:, 0] > bb.xmin - 0.01) & (P[:, 0] < bb.xmax + 0.01) & (P[:, 2] > -3.9)
    root = lambda P: P[:, 2] + 3.8
    L = (tab["z"][1] + A.SERVO_CATCH + 0.5) - (-3.8)
    E = MAT["PLA"]["E_xy"] * BEAD
    w = (ytab[1] - 0.15) - (ytab[0] + 0.15)
    f = rect_formula(E, A.SERVO_HOOK_T, w, L, A.SERVO_BARB, 2)
    f["as"] = f"snaps.json's cantilever, L = {L:.2f} mm rooted 3.8 mm down in the slab, E = {E:.0f}"
    return snap_case(key, s, "PLA", "PLA 2 walls 15 % grid", R, 0.7, refine, fixed, push, 1, -s_dir * A.SERVO_BARB, 2, 2,
                     member, root, f, {}, mesh_note="hook and a block of the Base's slab with its relief; slab's underside held")


# ----------------------------------------------------------------------------- the hinge pin
def hinge_pin(d=6.0, flat=A.PIN_FLAT, gear=(0.0, 12.3), tower=(12.74, 25.04), knuckle=(25.5, 38.0)):
    """The left hinge pin, its own frame: axis along x through (y, z) = (0, 0), from the gear's outer face (x = 0) to the
    knuckle's inner end. Flat underneath at z = -flat."""
    r = d / 2
    pin = cq.Solid.makeCylinder(r, knuckle[1] - gear[0], cq.Vector(gear[0], 0, 0), cq.Vector(1, 0, 0))
    cutb = A.box(gear[0] - 1, knuckle[1] + 1, -r - 1, r + 1, -r - 1, -flat)
    return A.cut(pin, cutb)


def case_hinge_pin(d=6.0, flat=A.PIN_FLAT, slice_key="PLA 3 walls 25 % grid", key="hinge-pin", h=0.7,
                   W_t=110.0, W_r=40.0):
    """The pin under the 28T gear's mesh force at the servo's stall: W_t horizontal (y), W_r up (z). The tower's seat
    holds the pin over its 12.3 mm on the arc that faces the load (+-60 degrees). Two ways the plate shares the load:
    'gear end only' (the gear's force enters the pin at the gear, the knuckle end free: an upper bound), and 'rigid
    plate' (gear and knuckle segments one rigid body, loaded together: a lower bound). Plus the lift alone (40 N)."""
    gear, tower, knuckle = (0.0, 12.3), (12.74, 25.04), (25.5, 38.0)
    s = hinge_pin(d, flat, gear, tower, knuckle)
    R = np.eye(3)                                          # the plate prints flat: pin axis horizontal, flat down
    X, tets, tris = mesh_shape(s, f"{key}-mesh", h, [(gear[1] - 1.5, tower[0] + 2.0, -d, d, -d, d, 0.4),
                                                       (tower[1] - 2.0, knuckle[0] + 1.5, -d, d, -d, d, 0.4)])
    print(f"  {key}: {len(X)} nodes, {len(tets)} elements", flush=True)
    reg = regions(X, tets, tris, R, slice_key)
    E = moduli("PLA", slice_key)
    r = d / 2
    out = {"d_mm": d, "flat_below_axis_mm": flat, "slice": slice_key, "elements": int(len(tets)), "nodes": int(len(X)),
           "solid_elements_share": round(float(np.mean(reg == "solid")), 3), "E_MPa": {k: round(v, 1) for k, v in E.items()},
           "cases": {}}
    surf = np.unique(tris)
    rr = np.hypot(X[:, 1], X[:, 2])
    on_cyl = surf[np.abs(rr[surf] - r) < 0.02]
    nref, nrot = len(X), len(X) + 1
    loads = {"stall: 110 N along y + 40 N up (117 N)": np.array([0.0, W_t, W_r]),
             "lift only, 40 N up (the README's case)": np.array([0.0, 0.0, W_r])}
    for lname, Fv in loads.items():
        u = Fv / np.linalg.norm(Fv)
        # the seat's reaction: on the arc of the pin facing the load direction (the pin pushes into the wall there)
        cosang = (X[on_cyl, 1] * u[1] + X[on_cyl, 2] * u[2]) / r
        sup = on_cyl[(cosang > 0.5) & (X[on_cyl, 0] > tower[0]) & (X[on_cyl, 0] < tower[1])]
        if u[2] > 0.99:              # straight up: the cap's underside holds it, a flat at the pin's top
            sup = on_cyl[(X[on_cyl, 2] > r * 0.8) & (X[on_cyl, 0] > tower[0]) & (X[on_cyl, 0] < tower[1])]
        for share, ids in (("gear end only", box_nodes(X, x0=gear[0], x1=gear[1])),
                           ("rigid plate", np.union1d(box_nodes(X, x0=gear[0], x1=gear[1]),
                                                       box_nodes(X, x0=knuckle[0], x1=knuckle[1])))):
            xm = 0.5 * (gear[0] + gear[1]) if share == "gear end only" else 0.5 * (gear[0] + knuckle[1])
            name = re.sub(r"\W+", "-", f"{key}-{lname[:10]}-{share}")
            res = write_run(name, X, tets, reg, E, 0.35, {"SEAT": (sup, (1, 2, 3))}, {},
                            cloads=[(nref, 2, Fv[1]), (nref, 3, Fv[2])],
                            rigid=[("HUB", ids, nref, nrot)], extra_nodes={nref: (xm, 0, 0), nrot: (xm, 0, 0)},
                            out_sets={})
            Pip = ip_coords(X, tets).reshape(-1, 3)
            order = np.argsort(res["eps_elem"], kind="stable")
            e = res["eps"][order]
            regs = np.repeat(reg, 4)
            Eip = np.where(regs == "solid", E["solid"], E["infill"])
            sig_ax = Eip * e[:, 0]                          # uniaxial estimate along the pin
            free = (Pip[:, 0] > gear[1] - 0.2) & (Pip[:, 0] < knuckle[0] + 0.2)
            ep1 = principal(e)
            # the bending moment carried by each section, from the stresses (sum of sigma_xx * lever * volume / slab)
            V = tet_volumes(X, tets)
            w = np.repeat(V / 4, 4)
            sec = {}
            for xs in (gear[1] - 1.0, 0.5 * (gear[1] + tower[0]), tower[0] + 1.0, tower[0] + 3.0, 0.5 * (tower[0] + tower[1]),
                       tower[1] - 1.0, 0.5 * (tower[1] + knuckle[0])):
                m = np.abs(Pip[:, 0] - xs) < 0.2
                if m.sum() < 20:
                    continue
                dx = 0.4
                My = float((sig_ax[m] * Pip[m, 2] * w[m]).sum() / dx)
                Mz = float((sig_ax[m] * Pip[m, 1] * w[m]).sum() / dx)
                sec[f"x = {xs:.2f}"] = {"M_Nmm": round(math.hypot(My, Mz), 1),
                                        "peak_sigma_MPa": round(float(np.abs(sig_ax[m]).max()), 2)}
            gface = sec.get(f"x = {0.5 * (gear[1] + tower[0]):.2f}", {})
            out["cases"][f"{lname}, {share}"] = {
                "section at the gap by the gear (x = 12.52): moment (N mm)": gface.get("M_Nmm"),
                "section at the gap by the gear: peak axial stress in it (MPa)": gface.get("peak_sigma_MPa"),
                "safety_factor_vs_35MPa at that section": round(35.0 / gface["peak_sigma_MPa"], 2) if gface else None,
                "sections": sec,
                "peak_axial_stress_anywhere_MPa (at the seat's edge, a singular corner of the model)":
                    round(float(np.abs(sig_ax[free]).max()), 2),
                "peak_principal_strain_pct": round(100 * float(ep1[free].max()), 3),
                "ccx_seconds": res["seconds"], "seat_nodes": int(len(sup))}
            print(" ", lname, share, out["cases"][f"{lname}, {share}"], flush=True)
    # closed forms with the flat (numerical section) for the stall resultant
    out["closed_form"] = pin_closed_form(d, flat, W_t, W_r)
    return out


def pin_section(d, flat, n=801):
    r = d / 2
    ys, zs = np.linspace(-r, r, n), np.linspace(-r, r, n)
    Y, Z = np.meshgrid(ys, zs)
    m = (Y ** 2 + Z ** 2 <= r * r) & (Z >= -flat)
    dA = (ys[1] - ys[0]) * (zs[1] - zs[0])
    Aa = m.sum() * dA
    yc, zc = (Y * m).sum() * dA / Aa, (Z * m).sum() * dA / Aa
    Iy = (((Z - zc) ** 2) * m).sum() * dA          # bending under vertical load (about the horizontal axis)
    Iz = (((Y - yc) ** 2) * m).sum() * dA          # bending under horizontal load
    cz = max(r - zc, zc + flat)
    cy = r
    return dict(A=Aa, Iy=Iy, Iz=Iz, cz=cz, cy=cy, zc=zc)


def pin_closed_form(d, flat, W_t, W_r):
    """Shigley Sec. 3-10 (sigma = M c / I) with the pin's moment from three load-sharing models, for the resultant."""
    S = pin_section(d, flat)
    a, g, b = 12.3, 0.44, 12.3
    out = {"section": {k: round(v, 3) for k, v in S.items()}}
    for nm, F in (("y (110 N)", W_t), ("z (40 N)", W_r)):
        I, c = (S["Iz"], S["cy"]) if nm.startswith("y") else (S["Iy"], S["cz"])
        for model, M in (("cantilever from the gear", F * (a / 2 + g)),
                         ("clevis", F / 2 * (a / 2 + g) + F * b / 8),
                         ("fixed-fixed (rigid plate)", F * (b + 2 * g) / 12)):
            out[f"{nm}, {model}: sigma (MPa)"] = round(M * c / I, 2)
    # combined (biaxial bending of a near-round section): vector sum is close enough
    F = math.hypot(W_t, W_r)
    Zr = S["Iz"] / S["cy"]
    for model, M in (("cantilever from the gear", F * (a / 2 + g)), ("clevis", F / 2 * (a / 2 + g) + F * b / 8),
                     ("fixed-fixed (rigid plate)", F * (b + 2 * g) / 12)):
        out[f"resultant {F:.0f} N, {model}: sigma (MPa)"] = round(M / Zr, 2)
    return out


# ----------------------------------------------------------------------------- the finger sleeves
CARRIAGE_MM = 69.5          # J6 flange to the gripper's finger plate (carriages), from end-effectors/auger-swap's README
                            # (tube axis 135 mm from the flange, cradle 65.5 mm in front of the finger plate)


def case_sleeve(tip_mm=162.0, t=8.0, w=28.0, slice_key="PLA 4 walls 40 % grid", key=None, h=1.6):
    """A plain 8 x 28 mm PLA bar from the finger plate to the fingertip, held at the finger plate (the gripper's
    carriages are taken as rigid, and the aluminium finger inside the real sleeve's first 71 mm is left out), as
    printed: on its side like issue 55's main shell (layers stacked across the 28 mm width), 4 walls, 40 % grid."""
    key = key or f"sleeve-{tip_mm:g}"
    L = tip_mm - CARRIAGE_MM
    s = A.box(0, L, -w / 2, w / 2, -t / 2, t / 2)
    R = np.array([[1.0, 0, 0], [0, 0, -1.0], [0, 1.0, 0]])     # print z = the bar's width
    X, tets, tris = mesh_shape(s, key, h, [(0, min(10, L), -w, w, -t, t, 1.0)])
    print(f"  {key}: {len(X)} nodes, {len(tets)} elements", flush=True)
    reg = regions(X, tets, tris, R, slice_key)
    E = moduli("PLA", slice_key)
    root = box_nodes(X, x1=1e-3)
    tipn = box_nodes(X, x0=L - 1e-3)
    nref, nrot = len(X), len(X) + 1
    out = {"tip_from_flange_mm": tip_mm, "free_length_mm": L, "section_mm": [t, w], "slice": slice_key,
           "elements": int(len(tets)), "solid_elements_share": round(float(np.mean(reg == "solid")), 3),
           "E_MPa": {k: round(v, 1) for k, v in E.items()}, "cases": {}}
    # effective EI from the regions (for the closed form)
    cases = {"grip 40 N across the 8 mm (at the tip)": [(nref, 3, -40.0)],
             "push 15 N along, at the tip face's edge (4 mm off), 5 deg off axis": [
                 (nref, 1, -15.0 * math.cos(math.radians(5))), (nref, 3, -15.0 * math.sin(math.radians(5))),
                 (nrot, 2, -15.0 * 4.0)]}
    for cname, cl in cases.items():
        name = re.sub(r"\W+", "-", f"{key}-{cname[:12]}")
        res = write_run(name, X, tets, reg, E, 0.35, {"ROOT": (root, (1, 2, 3))}, {}, cloads=cl,
                        rigid=[("TIP", tipn, nref, nrot)], extra_nodes={nref: (L, 0, 0), nrot: (L, 0, 0)},
                        out_sets={"REFN": [nref]})
        u = res["U"]["REFN"][nref]
        Pip = ip_coords(X, tets).reshape(-1, 3)
        order = np.argsort(res["eps_elem"], kind="stable")
        e = res["eps"][order]
        regs = np.repeat(reg, 4)
        Eip = np.where(regs == "solid", E["solid"], E["infill"])
        sig = Eip * e[:, 0]
        away = Pip[:, 0] > 1.0                               # off the clamped face's corner singularity
        out["cases"][cname] = {"tip_deflection_mm": [round(v, 3) for v in u],
                               "peak_bending_stress_MPa": round(float(np.abs(sig[away]).max()), 2),
                               "safety_factor_vs_35MPa": round(35.0 / float(np.abs(sig[away]).max()), 1),
                               "ccx_seconds": res["seconds"]}
        print(" ", key, cname, out["cases"][cname], flush=True)
    # linear buckling under a 15 N axial push at the tip
    name = f"{key}-buckle"
    res = write_run(name, X, tets, reg, E, 0.35, {"ROOT": (root, (1, 2, 3))}, {}, cloads=[(nref, 1, -15.0)],
                    rigid=[("TIP", tipn, nref, nrot)], extra_nodes={nref: (L, 0, 0), nrot: (L, 0, 0)}, buckle=2)
    bf = res.get("buckling_factors", [])
    out["buckling"] = {"first_factor_on_15N": round(bf[0], 1) if bf else None,
                       "critical_push_N": round(15.0 * bf[0], 0) if bf else None}
    # closed forms (Shigley Table A-9 case 1; Sec. 4-12 Euler column, C = 1/4 for a free end), with the section as
    # sliced: walls (4 x 0.41 = 1.64 mm) at the two 28 mm faces, top/bottom shells (1.0 / 0.6 mm) at the 8 mm faces,
    # 40 % grid between, as a transformed section in the solid's modulus
    tw, sl = wall_t(SLICE[slice_key]["walls"]), SLICE[slice_key]
    ratio = E["infill"] / E["solid"]
    core_t, core_w = t - 2 * tw, w - (sl["top"] + sl["bottom"]) * LAYER
    I_solid = w * t ** 3 / 12 - (1 - ratio) * core_w * core_t ** 3 / 12
    Ee = E["solid"]
    out["closed_form_solid_bar"] = {
        "grip 40 N: tip deflection (mm)": round(40 * L ** 3 / (3 * Ee * I_solid), 3),
        "grip 40 N: root stress (MPa)": round(40 * L * (t / 2) / I_solid, 2),
        "Euler buckling, free end (N)": round(math.pi ** 2 * Ee * I_solid / (4 * L ** 2), 0),
        "E used (MPa)": round(Ee, 0), "I as sliced (mm4)": round(I_solid, 1), "I solid (mm4)": round(w * t ** 3 / 12, 1),
        "push 15 N at 4 mm off the axis: tip deflection (mm)": round(15 * 4.0 * L ** 2 / (2 * Ee * I_solid), 3)}
    return out


# ----------------------------------------------------------------------------- driver
def sleeve_on_finger(tip_mm=162.0, F=40.0, finger_len=71.0, E_al=69000.0, channel_factor=1.0):
    """Closed form (Shigley Table A-9, by numerical integration of M^2/EI): the 162 mm sleeve as it really is, on
    AgileX's aluminium finger. The finger runs 71 mm from the finger plate (69.5 mm from the flange) and tapers from
    56 x 24.5 mm at the carriage to 20 x 7 mm at the tip (auger-swap README, branch claude/issue-42-20261026-0528;
    taken solid, which is assumed); past it, the 8 x 28 mm PLA bar as sliced (4 walls, 40 %). Grip F at the tip."""
    L = tip_mm - CARRIAGE_MM
    slice_key, t, w = "PLA 4 walls 40 % grid", 8.0, 28.0
    E = moduli("PLA", slice_key)
    tw, sl = wall_t(SLICE[slice_key]["walls"]), SLICE[slice_key]          # the bar's section as sliced, as in
    core_t, core_w = t - 2 * tw, w - (sl["top"] + sl["bottom"]) * LAYER   # case_sleeve's closed form
    sec = w * t ** 3 / 12 - (1 - E["infill"] / E["solid"]) * core_w * core_t ** 3 / 12
    EI_pla = E["solid"] * sec
    s = np.linspace(0.0, L, 20001)
    h = 24.5 - 17.5 * s / finger_len
    b = 56.0 - 36.0 * s / finger_len
    EI = np.where(s <= finger_len, E_al * channel_factor * b * h ** 3 / 12.0, EI_pla)
    M = F * (L - s)
    tip = float(np.trapezoid(M * (L - s) / EI, s))
    M_end = F * max(L - finger_len, 0.0)
    sig = M_end * 4.0 / sec
    return {"tip_from_flange_mm": tip_mm, "grip_N": F, "plastic_past_the_finger_mm": round(L - finger_len, 1),
            "tip_deflection_mm": round(tip, 3), "moment_where_the_finger_ends_Nmm": round(M_end, 1),
            "stress_in_the_plastic_there_MPa": round(sig, 2), "safety_factor_vs_35MPa": round(35.0 / sig, 1),
            "assumed": "finger solid aluminium (E 69 GPa), tapering linearly; I of the PLA bar as sliced",
            "I_PLA_bar_as_sliced_mm4": round(sec, 1)}


# ----------------------------------------------------------------------------- the hinge pin in the plate
PLATE_STEP = SC / "arm-doser" / "cad" / "mounting-plate-arm.step"
# The left hinge in the plate STEP's own frame (#193's plate frame), measured from the STEP: the pins' r 3 cylinders
# and the gears' r 19.47 tip cylinders share an axis along x at (y, z) = (-57.12, 35.22). arm_doser's level frame maps
# to it by x_p = -x - 16.24, y_p = -y + 2.08, z_p = z - 2.17 (the plate turned 180 degrees about z), which puts the
# left gear at x_p 41.8..54.1, the left tower (on the Base) at 29.06..41.36 and the left knuckle at 16.1..28.6.
PF = dict(axis=(-57.12, 35.22), gear=(41.8, 54.1), tower=(29.06, 41.36), knuckle=(16.1, 28.6), r_pitch=18.2)


def case_plate_hinge(key="plate-hinge", slice_key="PLA 3 walls 25 % grid", h=3.0, W_t=110.0, W_r=40.0,
                     h_pin=0.6, h_gap=0.3, h_gear=1.8, only=None, h_near_gear_gap=None):
    """Which way the 28T gear's mesh force gets to the Base: straight through the pin's 6.6 mm stub into the tower, or
    round through the gear's link, the slab and the knuckle to the pin's other end. The half of the plate with the
    left hinge (x_p >= 0; the right half mirrors it, so the cut face is a symmetry plane), as printed (3 walls, 25 %).
    The tower's seat holds the pin radially only, on the arc that faces the load (+-60 degrees), and lets it turn; the
    gear's torque goes to a stop under the far end of the slab. The force is spread over the lowest tooth, at the
    pitch circle under the axis, as the servo's pinion pushes it: W_t along y (each way), W_r up."""
    y0, z0 = PF["axis"]
    g, t, k = PF["gear"], PF["tower"], PF["knuckle"]
    plate = cq.importers.importStep(str(PLATE_STEP)).val()
    half = plate.intersect(A.box(0.0, 70.0, -120.0, 120.0, -10.0, 80.0))
    refine = [(k[0] - 1.0, g[1] + 0.5, y0 - 4.0, y0 + 4.0, z0 - 4.0, z0 + 4.0, h_pin),     # the pin
              (t[1] - 0.8, g[0] + 0.8, y0 - 4.0, y0 + 4.0, z0 - 4.0, z0 + 4.0, h_gap),    # the gap by the gear
              (k[1] - 0.8, t[0] + 0.8, y0 - 4.0, y0 + 4.0, z0 - 4.0, z0 + 4.0, h_gap),    # the gap by the knuckle
              (k[0] - 2.0, g[1] + 1.0, y0 - 22.0, y0 + 22.0, z0 - 22.0, z0 + 22.0, h_gear)]  # gear, link, knuckle
    if h_near_gear_gap:                                      # a mesh check: finer over the seat's last 1.5 mm
        refine.append((t[1] - 1.5, g[0] + 0.5, y0 - 3.2, y0 + 3.2, z0 - 3.2, z0 + 3.2, h_near_gear_gap))
    X, tets, tris = mesh_shape(half, f"{key}-mesh", h, refine, straight_midside=True)
    print(f"  {key}: {len(X)} nodes, {len(tets)} elements", flush=True)
    reg = regions(X, tets, tris, np.eye(3), slice_key)        # printed flat, as in its own frame
    E = moduli("PLA", slice_key)
    nu = 0.35
    surf = np.unique(tris)
    rr = np.hypot(X[:, 1] - y0, X[:, 2] - z0)
    on_pin = surf[(np.abs(rr[surf] - 3.0) < 0.03) & (X[surf, 0] > t[0]) & (X[surf, 0] < t[1])]
    sym = np.nonzero(X[:, 0] < 0.01)[0]
    ymax = X[:, 1].max()
    stop = np.nonzero((X[:, 2] < 0.05) & (X[:, 1] > ymax - 8.0))[0]
    tooth = surf[(X[surf, 0] > g[0] + 0.05) & (X[surf, 0] < g[1] - 0.05) & (X[surf, 2] < z0 - 16.6)
                 & (np.abs(X[surf, 1] - y0) < 2.5)]
    out = {"what": case_plate_hinge.__doc__.split(".")[0], "slice": slice_key, "elements": int(len(tets)),
           "mesh_mm": {"max": h, "pin": h_pin, "gaps": h_gap, "gear_link_knuckle": h_gear,
                       "the seat's last 1.5 mm and the gap by the gear": h_near_gear_gap},
           "nodes": int(len(X)), "solid_elements_share": round(float(np.mean(reg == "solid")), 3),
           "seat_nodes": int(len(on_pin)), "stop_nodes": int(len(stop)), "symmetry_nodes": int(len(sym)),
           "tooth_nodes": int(len(tooth)), "frame": "the plate STEP's own; see PF in fea_parts.py", "cases": {}}
    Pip = ip_coords(X, tets).reshape(-1, 3)
    V = tet_volumes(X, tets)
    w = np.repeat(V / 4, 4)
    regs = np.repeat(reg, 4)
    Eip = np.where(regs == "solid", E["solid"], E["infill"])
    in_pin = np.hypot(Pip[:, 1] - y0, Pip[:, 2] - z0) < 3.05
    secs = {"gap by the gear": 0.5 * (t[1] + g[0]), "1 mm into the seat, gear side": t[1] - 1.0,
            "middle of the seat": 0.5 * (t[0] + t[1]), "1 mm into the seat, knuckle side": t[0] + 1.0,
            "gap by the knuckle": 0.5 * (k[1] + t[0])}
    loads = {"stall, W_t toward +y": np.array([0.0, W_t, W_r]), "stall, W_t toward -y": np.array([0.0, -W_t, W_r]),
             "lift only, 40 N up": np.array([0.0, 0.0, W_r])}
    for lname, Fv in loads.items():
        if only and lname not in only:
            continue
        u = Fv / np.linalg.norm(Fv)
        cosang = ((X[on_pin, 1] - y0) * u[1] + (X[on_pin, 2] - z0) * u[2]) / 3.0
        seat = on_pin[cosang > 0.5]
        cl = [(n, d, Fv[d - 1] / len(tooth)) for n in tooth for d in (2, 3) if Fv[d - 1] != 0.0]
        name = re.sub(r"\W+", "-", f"{key}-{lname.replace('+y', 'plus y').replace('-y', 'minus y')}")
        res = write_run(name, X, tets, reg, E, nu, {"SEAT": (seat, (1,)), "SYM": (sym, (1,)), "STOP": (stop, (3,))},
                        {}, cloads=cl, transforms={"SEAT": ((0.0, y0, z0), (1.0, y0, z0))})
        order = np.argsort(res["eps_elem"], kind="stable")
        e = res["eps"][order]
        sig = Eip * e[:, 0]                                     # along the pin (uniaxial estimate)
        tau_xy, tau_xz = Eip / (1 + nu) * e[:, 3], Eip / (1 + nu) * e[:, 4]   # tensor shear strains in the .dat
        sec = {}
        for sname, xs in secs.items():
            m = in_pin & (np.abs(Pip[:, 0] - xs) < 0.2)
            if m.sum() < 20:
                continue
            dx = 0.4
            My = float((sig[m] * (Pip[m, 2] - z0) * w[m]).sum() / dx)
            Mz = float((sig[m] * (Pip[m, 1] - y0) * w[m]).sum() / dx)
            Vy = float((tau_xy[m] * w[m]).sum() / dx)
            Vz = float((tau_xz[m] * w[m]).sum() / dx)
            ip = np.nonzero(m)[0][np.argmax(np.abs(sig[m]))]
            sec[sname] = {"x_mm": round(xs, 2), "M_Nmm": round(math.hypot(My, Mz), 1),
                          "shear_N": round(math.hypot(Vy, Vz), 1), "peak_sigma_MPa": round(float(np.abs(sig[m]).max()), 2),
                          "peak_at_x_mm": round(float(Pip[ip, 0]), 2),
                          "peak_at_angle_deg": round(float(np.degrees(np.arctan2(Pip[ip, 2] - z0, Pip[ip, 1] - y0))), 0),
                          "peak_at_radius_mm": round(float(np.hypot(Pip[ip, 1] - y0, Pip[ip, 2] - z0)), 2)}
        prof = {}                                               # max |sigma_x| in the pin's cylinder, 0.2 mm bins
        for x0 in np.arange(t[1] - 2.0, g[0] + 1.0 - 1e-9, 0.2):
            m = in_pin & (Pip[:, 0] >= x0) & (Pip[:, 0] < x0 + 0.2)
            if m.any():
                prof[f"{x0 + 0.1:.1f}"] = round(float(np.abs(sig[m]).max()), 1)
        Wn = float(np.linalg.norm(Fv))
        gsec = sec.get("gap by the gear", {})
        ksec = sec.get("gap by the knuckle", {})
        out["cases"][lname] = {
            "load_N": [round(float(v), 1) for v in Fv], "sections": sec,
            "peak_sigma_x_along_the_pin_by_the_gear_MPa (x_mm: MPa; seat edge 41.36, gear face 41.8)": prof,
            "share_through_the_gear_stub": round(gsec.get("shear_N", float("nan")) / Wn, 3),
            "share_through_the_knuckle_end": round(ksec.get("shear_N", float("nan")) / Wn, 3),
            "reactions_N": {nm: [round(v, 1) for v in res["totals"].get(nm, [])] for nm in ("SEAT", "STOP", "SYM")},
            "ccx_seconds": res["seconds"], "seat_nodes": int(len(seat))}
        print(" ", lname, json.dumps(out["cases"][lname]), flush=True)
    out["cantilever_moment_at_the_tower_face_Nmm"] = round(float(np.hypot(W_t, W_r)) * (0.5 * (g[0] + g[1]) - t[1]), 1)
    return out


CASES = {
    "hinge-cap": lambda: case_hinge_cap(),
    "hinge-cap-printed-corner": lambda: case_hinge_cap(root_r=0.21, key="hinge-cap-r021", h_corner=0.06),
    "hinge-cap-hold": lambda: case_hinge_cap_hold(),
    "collar-clip-printed-corner": lambda: case_collar_clip(root_r=0.21, key="collar-clip-r021", h_corner=0.06),
    "collar-clip": lambda: case_collar_clip(),
    "motor-clip": lambda: case_motor_clip(),
    "motor-clip-printed-corner": lambda: case_motor_clip(key="motor-clip-r021", root_r=0.21, h_corner=0.06),
    "stand-pin-13.8": lambda: case_stand_pin(13.8),
    "c-clip-hook": lambda: case_c_clip(),
    "servo-hook": lambda: case_servo_hook(),
    "pin": lambda: case_hinge_pin(),
    "sleeve-162": lambda: case_sleeve(162.0),
    "sleeve-115": lambda: case_sleeve(115.0),
    "plate-hinge": lambda: case_plate_hinge(),
    "sleeve-162-on-finger": lambda: sleeve_on_finger(),
    "plate-hinge-finer-mesh": lambda: case_plate_hinge(key="plate-hinge-fine", h_near_gear_gap=0.3,
                                                       only=("stall, W_t toward +y",)),
}


def main(only):
    save("_method", __doc__.strip())
    save("_materials_MPa", MAT)
    save("_allowable_strain_pct", ALLOW)
    save("_slice_settings", {k: {**v, "wall_thickness_mm": round(wall_t(v["walls"]), 3)} for k, v in SLICE.items()})
    for name, fn in CASES.items():
        if only and not any(name.startswith(o) for o in only):
            continue
        print(name, "...", flush=True)
        t0 = time.time()
        try:
            r = fn()
        except Exception as e:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            r = {"error": str(e)[-600:]}
        r["wall_seconds"] = round(time.time() - t0, 1)
        save(name, r)
        print(json.dumps(r, indent=1)[:2500], flush=True)


def save(name, r):
    """Merge one case into fea.json (re-read first: other runs may have written theirs meanwhile)."""
    import fcntl
    lock = open(str(OUT_JSON) + ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        cur = json.loads(OUT_JSON.read_text()) if OUT_JSON.exists() else {}
        cur[name] = r
        OUT_JSON.write_text(json.dumps(cur, indent=1) + "\n")
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


def save_into(group, name, r):
    """Merge one result into fea.json[group][name], under the same lock."""
    import fcntl
    lock = open(str(OUT_JSON) + ".lock", "w")
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        cur = json.loads(OUT_JSON.read_text()) if OUT_JSON.exists() else {}
        cur.setdefault(group, {})[name] = r
        OUT_JSON.write_text(json.dumps(cur, indent=1) + "\n")
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*")
    main(ap.parse_args().only)
