#!/usr/bin/env python3
"""Finite elements on the part as Bambu Studio would print it, not on the solid CAD (#94).

The clip's snap-fit legs were checked as solid 1.2 mm PETG cantilevers. A printed leg is beads: here
the model is built from the sliced G-code itself (sliced/*.gcode.3mf, from bambu_slice.py):

1. Every extruding move in the G-code becomes a bead: a strip as wide as the move's extruded area
   divided by the layer height (the spacing Studio uses), with round ends, one layer high.
2. The beads are rasterized layer by layer at 25 um and averaged into voxels (0.1 x 0.2 mm in the
   layer, one layer high), so each voxel knows how full of plastic it is. Walls, gap fill, sparse
   infill and the gaps between them are all where the G-code puts them; nothing is assumed solid.
3. CalculiX (ccx, C3D8I bricks) solves the voxels, each with the printed filament's own stiffness
   scaled by how full it is: Bambu's TDS values for printed bars, in the layer (X-Y) and across
   the layers (Z), as a transversely isotropic material.

The same mesh built from the CAD (every voxel inside the STL full, isotropic, E = 2.0 GPa as the clip
check assumed) checks the method against the cantilever formula. Writes fea/.

    sudo apt-get install calculix-ccx
    python bambu_slice.py && python as_printed.py
    MUJOCO_GL=egl python as_printed.py --clip-check   # clip_press.py's tests and let-go maps at the FE's stiffness
"""

from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import time

import numpy as np
from PIL import Image, ImageDraw

import bambu_slice as bs

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "fea"
SUB = 0.025                    # mm, raster resolution inside a layer
DX, DY = 0.1, 0.2              # mm, voxel size in the layer (X across the leg, Y along it); Z = one layer
F_MIN = 0.05                   # voxels less full than this are left out
N_BINS = 12                    # stiffness bins for the voxels' fill fraction

# Bambu's technical data sheets (MPa, %): printed test bars, 100 % infill, annealed, so an upper bound
# for a real part. X-Y is along the layers, Z across them. PETG HF: TDS V1.0; PLA Basic: TDS V3.0.
# Young's modulus is the tensile one; the sheets' bending moduli are higher (PETG HF 2050 / 1810).
MATERIALS = {
    "PETG HF": dict(E_xy=1810.0, E_z=1540.0, nu=0.35, ten_xy=34.0, ten_z=23.0, elong_xy=8.6, elong_z=5.1),
    "PLA Basic": dict(E_xy=2580.0, E_z=2060.0, nu=0.35, ten_xy=35.0, ten_z=31.0, elong_xy=12.2, elong_z=7.5),
}
SOLID = dict(E_xy=2000.0, E_z=2000.0, nu=0.35)    # what clip_press.py and doser_dfa.py assumed for PETG
FIELDS = pathlib.Path(os.environ.get("STATION_CACHE", "/tmp/station-concept-cache")) / "leg_fields.npz"
FEATURE_ORDER = ["Outer wall", "Inner wall", "Gap infill", "Sparse infill", "Internal solid infill",
                 "Top surface", "Bottom surface", "Bridge"]
SLOTS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]


# ----------------------------------------------------------------------------- voxels


def raster(polys_px: list, circles_px: list, shape: tuple[int, int]) -> np.ndarray:
    img = Image.new("1", shape, 0)          # (width = x, height = y)
    dr = ImageDraw.Draw(img)
    for p in polys_px:
        dr.polygon(p, fill=1)
    for (cx, cy, r) in circles_px:
        dr.ellipse((cx - r, cy - r, cx + r, cy + r), fill=1)
    return np.array(img, dtype=bool).T      # [ix, iy]


def gcode_voxels(g: dict, box: tuple, dx: float = DX, dy: float = DY, features: set | None = None) -> dict:
    """Fill fraction of each voxel in box = (x0, x1, y0, y1, z0, z1) (bed frame, mm), from the beads. A bead
    is as wide as its extruded area over its own height; a thick bridge (a bead taller than its layer)
    fills the layers below it too."""
    x0, x1, y0, y1, z0, z1 = box
    nx_s, ny_s = int(round((x1 - x0) / SUB)), int(round((y1 - y0) / SUB))
    bx, by = int(round(dx / SUB)), int(round(dy / SUB))
    layers = [la for la in g["layers"] if z0 < la["z"] - la["h"] / 2 < z1]
    allseg = np.vstack([np.c_[la["segs"], np.full(len(la["segs"]), la["z"])] for la in g["layers"]])
    if features is not None:
        allseg = allseg[np.isin(allseg[:, 5], [g["features"].index(f) for f in features if f in g["features"]])]
    F, Z, H = [], [], []
    for la in layers:
        zb, zt = la["z"] - la["h"], la["z"]
        s = allseg[(allseg[:, 7] >= zt - 1e-4) & (allseg[:, 7] - allseg[:, 6] <= zb + 1e-4)]
        w = s[:, 4] / s[:, 6]
        keep = ((np.maximum(s[:, 0], s[:, 2]) + w > x0) & (np.minimum(s[:, 0], s[:, 2]) - w < x1) &
                (np.maximum(s[:, 1], s[:, 3]) + w > y0) & (np.minimum(s[:, 1], s[:, 3]) - w < y1))
        polys, circ = [], []
        for row, ww in zip(s[keep], w[keep]):
            ax, ay, bx_, by_ = row[:4]
            L = math.hypot(bx_ - ax, by_ - ay)
            nxv, nyv = -(by_ - ay) / L * ww / 2, (bx_ - ax) / L * ww / 2
            pts = [(ax + nxv, ay + nyv), (bx_ + nxv, by_ + nyv), (bx_ - nxv, by_ - nyv), (ax - nxv, ay - nyv)]
            polys.append([((px - x0) / SUB, (py - y0) / SUB) for px, py in pts])
            circ += [((ax - x0) / SUB, (ay - y0) / SUB, ww / 2 / SUB), ((bx_ - x0) / SUB, (by_ - y0) / SUB, ww / 2 / SUB)]
        m = raster(polys, circ, (nx_s, ny_s))
        f = m[: nx_s // bx * bx, : ny_s // by * by].reshape(nx_s // bx, bx, ny_s // by, by).mean(axis=(1, 3))
        F.append(f)
        Z.append(zb)
        H.append(la["h"])
    F = np.stack(F, axis=2)
    return {"F": F, "x0": x0, "y0": y0, "dx": dx, "dy": dy, "z_bottom": np.array(Z), "h": np.array(H)}


def stl_voxels(stl: pathlib.Path, offset, box: tuple, layer_z: np.ndarray, layer_h: np.ndarray,
               dx: float = DX, dy: float = DY) -> dict:
    """The same grid, every voxel inside the CAD full: the part as a solid."""
    import trimesh
    m = trimesh.load(stl)
    m.apply_translation(offset)
    x0, x1, y0, y1, _, _ = box
    nx_s, ny_s = int(round((x1 - x0) / SUB)), int(round((y1 - y0) / SUB))
    bx, by = int(round(dx / SUB)), int(round(dy / SUB))
    F = []
    for zb, h in zip(layer_z, layer_h):
        sec = m.section(plane_origin=[0, 0, zb + h / 2], plane_normal=[0, 0, 1])
        polys = []
        if sec is not None:
            p2, T = sec.to_2D(to_2D=np.eye(4))
            for poly in p2.polygons_full:
                polys.append(poly)
        img = Image.new("1", (nx_s, ny_s), 0)
        dr = ImageDraw.Draw(img)
        for poly in polys:
            dr.polygon([((px - x0) / SUB, (py - y0) / SUB) for px, py in poly.exterior.coords], fill=1)
            for hole in poly.interiors:
                dr.polygon([((px - x0) / SUB, (py - y0) / SUB) for px, py in hole.coords], fill=0)
        a = np.array(img, dtype=bool).T
        F.append(a[: nx_s // bx * bx, : ny_s // by * by].reshape(nx_s // bx, bx, ny_s // by, by).mean(axis=(1, 3)))
    return {"F": np.stack(F, axis=2), "x0": x0, "y0": y0, "dx": dx, "dy": dy, "z_bottom": np.array(layer_z),
            "h": np.array(layer_h)}


# ----------------------------------------------------------------------------- CalculiX


def node_coords(V: dict):
    nx, ny, nz = V["F"].shape
    xs = V["x0"] + V["dx"] * np.arange(nx + 1)
    ys = V["y0"] + V["dy"] * np.arange(ny + 1)
    zs = np.append(V["z_bottom"], V["z_bottom"][-1] + V["h"][-1])
    return xs, ys, zs


def solve(V: dict, mat: dict, fixed, loads, name: str, workdir: pathlib.Path) -> dict:
    """Linear statics on the voxels. fixed(x, y, z) -> bool per node; loads: list of (mask_fn, (Fx, Fy, Fz))
    spread evenly over the nodes the mask picks. Returns displacements and the element strains."""
    F = V["F"]
    nx, ny, nz = F.shape
    act = F >= F_MIN
    xs, ys, zs = node_coords(V)
    nid = np.zeros((nx + 1, ny + 1, nz + 1), dtype=np.int64)
    used = np.zeros_like(nid, dtype=bool)
    ii, jj, kk = np.nonzero(act)
    for di in (0, 1):
        for dj in (0, 1):
            for dk in (0, 1):
                used[ii + di, jj + dj, kk + dk] = True
    nid[used] = np.arange(1, used.sum() + 1)
    NI, NJ, NK = np.nonzero(used)
    X, Y, Z = xs[NI], ys[NJ], zs[NK]
    conn = np.stack([nid[ii, jj, kk], nid[ii + 1, jj, kk], nid[ii + 1, jj + 1, kk], nid[ii, jj + 1, kk],
                     nid[ii, jj, kk + 1], nid[ii + 1, jj, kk + 1], nid[ii + 1, jj + 1, kk + 1], nid[ii, jj + 1, kk + 1]], 1)
    f = np.clip(F[ii, jj, kk], 0, 1)
    bins = np.minimum((f * N_BINS).astype(int), N_BINS - 1)
    fmid = (bins + 0.5) / N_BINS
    fmid[f >= 0.999] = 1.0
    bins[f >= 0.999] = N_BINS
    inp = [f"*HEADING\n{name}\n*NODE, NSET=NALL"]
    inp += [f"{n},{x:.5f},{y:.5f},{z:.5f}" for n, x, y, z in zip(nid[used], X, Y, Z)]
    for b in np.unique(bins):
        sel = np.nonzero(bins == b)[0]
        inp.append(f"*ELEMENT, TYPE=C3D8I, ELSET=E{b}")
        inp += [f"{e + 1}," + ",".join(str(v) for v in conn[e]) for e in sel]
    for b in np.unique(bins):
        s = 1.0 if b == N_BINS else (b + 0.5) / N_BINS
        E1, E3, nu = mat["E_xy"] * s, mat["E_z"] * s, mat["nu"]
        G12, G13 = E1 / (2 * (1 + nu)), E3 / (2 * (1 + nu))
        inp.append(f"*MATERIAL, NAME=M{b}\n*ELASTIC, TYPE=ENGINEERING CONSTANTS\n"
                   f"{E1:.3f},{E1:.3f},{E3:.3f},{nu},{nu},{nu},{G12:.3f},{G13:.3f},\n{G13:.3f},0.")
        inp.append(f"*SOLID SECTION, ELSET=E{b}, MATERIAL=M{b}")
    fx = fixed(X, Y, Z)
    inp.append("*NSET, NSET=NFIX")
    inp += [",".join(str(v) for v in chunk) for chunk in np.array_split(nid[used][fx], max(1, fx.sum() // 12))]
    inp.append("*BOUNDARY\nNFIX,1,3,0.")
    inp.append("*STEP\n*STATIC, SOLVER=SPOOLES\n*CLOAD")
    for mask_fn, Fv in loads:
        m = mask_fn(X, Y, Z)
        if not m.any():
            raise RuntimeError(f"{name}: a load picks no nodes")
        for n in nid[used][m]:
            for d, val in enumerate(Fv, 1):
                if val:
                    inp.append(f"{n},{d},{val / m.sum():.6e}")
    inp.append("*NODE PRINT, NSET=NALL\nU\n*END STEP")
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / f"{name}.inp").write_text("\n".join(inp) + "\n")
    t0 = time.time()
    r = subprocess.run(["ccx", "-i", name], cwd=workdir, capture_output=True, text=True,
                       env={**os.environ, "OMP_NUM_THREADS": str(os.cpu_count() or 4)})
    if r.returncode != 0 or "ERROR" in r.stdout:
        raise RuntimeError(f"ccx failed on {name}: {r.stdout[-1500:]}")
    U = np.zeros((nid.max() + 1, 3))
    txt = (workdir / f"{name}.dat").read_text()
    for line in txt.splitlines():
        p = line.split()
        if len(p) == 4 and p[0].isdigit():
            U[int(p[0])] = [float(v) for v in p[1:]]
    # element strains at the centroid, from the eight corner displacements
    u = U[conn]                                                   # (ne, 8, 3)
    sx = np.array([-1, 1, 1, -1, -1, 1, 1, -1]) / 4
    sy = np.array([-1, -1, 1, 1, -1, -1, 1, 1]) / 4
    sz = np.array([-1, -1, -1, -1, 1, 1, 1, 1]) / 4
    dzs = (zs[kk + 1] - zs[kk])
    grad = np.stack([np.einsum("n,enc->ec", sx, u) / V["dx"], np.einsum("n,enc->ec", sy, u) / V["dy"],
                     np.einsum("enc,n->ec", u, sz) / dzs[:, None]], axis=1)   # (ne, d/dxyz, u_xyz)
    eps = 0.5 * (grad + np.transpose(grad, (0, 2, 1)))
    return {"U": U, "nid": nid, "used": used, "X": X, "Y": Y, "Z": Z, "elem_ijk": (ii, jj, kk), "f": f,
            "fmid": fmid, "eps": eps, "n_elem": len(conn), "n_nodes": int(used.sum()),
            "seconds": round(time.time() - t0, 1)}


def stresses(res: dict, mat: dict) -> np.ndarray:
    """Element stresses (MPa) from the strains, with each element's binned stiffness."""
    E1, E3, nu = mat["E_xy"], mat["E_z"], mat["nu"]
    # the compliance CalculiX uses for these engineering constants (nu12 = nu13 = nu23 = nu)
    S = np.array([[1 / E1, -nu / E1, -nu / E1], [-nu / E1, 1 / E1, -nu / E1], [-nu / E1, -nu / E1, 1 / E3]])
    C = np.linalg.inv(S)
    G12, G13 = E1 / (2 * (1 + nu)), E3 / (2 * (1 + nu))
    e = res["eps"]
    nrm = np.einsum("ij,ej->ei", C, np.stack([e[:, 0, 0], e[:, 1, 1], e[:, 2, 2]], 1))
    sig = np.zeros_like(e)
    sig[:, 0, 0], sig[:, 1, 1], sig[:, 2, 2] = nrm[:, 0], nrm[:, 1], nrm[:, 2]
    sig[:, 0, 1] = sig[:, 1, 0] = 2 * G12 * e[:, 0, 1]
    sig[:, 0, 2] = sig[:, 2, 0] = 2 * G13 * e[:, 0, 2]
    sig[:, 1, 2] = sig[:, 2, 1] = 2 * G13 * e[:, 1, 2]
    return sig * res["fmid"][:, None, None]


# ----------------------------------------------------------------------------- the clip's leg

PRINTER = "A1 mini"


def plate_to_bed(stl: pathlib.Path):
    """The clip's plate frame (mm) -> the G-code's bed frame. motor-clip-print.stl is the clip turned
    +90 degrees about x (its pinion-side face, y0, on the bed) and moved to the origin; bambu_slice then
    centres it on the bed."""
    import animate_station as st
    P = st.CLIP_PARTS
    xmin = min(b[0] for b in P.values()) * 1000
    zmax = max(b[5] for b in P.values()) * 1000
    ymin = min(b[2] for b in P.values()) * 1000
    off = bs.bed_offset(stl, bs.PRINTERS[PRINTER]["machine"])
    return lambda x, y, z: (x - xmin + off[0], zmax - z + off[1], y - ymin + off[2])


def leg_case(V: dict, mat: dict, geo: dict, name: str, work: pathlib.Path, F_load: float = 1.0) -> dict:
    """The outer leg pushed outward (-X) at its barb, the cap clamped xcut mm in from the leg."""
    x_leg0, x_barb1, y_root, y_a, xcut = geo["x_leg0"], geo["x_barb1"], geo["y_root"], geo["y_a"], geo["xcut"]
    fixed = lambda X, Y, Z: X >= xcut - 1e-6
    load = (lambda X, Y, Z: (X >= x_barb1 - 0.25) & (np.abs(Y - y_a) <= 0.3), (-F_load, 0.0, 0.0))
    r = solve(V, mat, fixed, [load], name, work)
    m = load[0](r["X"], r["Y"], r["Z"])
    nodes = r["nid"][r["used"]][m]
    d = -r["U"][nodes, 0].mean()
    r["k"] = F_load / d                                   # N/mm at the barb
    r["delta_mm"] = d
    return r


def leg_section(V: dict, y_band: tuple, x0: float, z_top: float) -> dict:
    """Area and second moment (per mm of leg width) of the beads in a band along the leg, about their
    own centroid: the cantilever's section as printed."""
    F = V["F"]
    j0, j1 = int((y_band[0] - V["y0"]) / V["dy"]), int((y_band[1] - V["y0"]) / V["dy"])
    xs = V["x0"] + V["dx"] * (np.arange(F.shape[0]) + 0.5)
    sel = xs < x0
    kz = (V["z_bottom"] + V["h"]) <= z_top + 1e-6         # the leg's layers only
    f = F[sel, j0:j1, :][:, :, kz].mean(axis=(1, 2))      # mean fill across the leg's thickness
    A = f.sum() * V["dx"]
    xc = (f * xs[sel]).sum() * V["dx"] / A
    I = (f * (xs[sel] - xc) ** 2).sum() * V["dx"] + (f.sum() * V["dx"] ** 3 / 12)
    return {"area_per_mm": round(A, 4), "I_per_mm": round(I, 5), "fill_profile": f.round(3).tolist()}


def clip_check_E(cp, k_barb: float) -> float:
    """The Young's modulus that gives clip_press.py's rigid-bar leg a stiffness k_barb (N/m) at the barb,
    k = 3EI/a^3. The FE gives k_barb for the sliced clip: its beads, its walls and the give at the
    leg's root, which the formula leaves out."""
    return k_barb * cp.A_CONTACT ** 3 / (3 * cp.LEG_W * cp.T ** 3 / 12)


def clip_check() -> dict:
    """clip_press.py's tests 1-3 (press, pull, gear load) with each leg stiffness the FE found, beside
    the formula's (that check's own)."""
    os.environ.setdefault("MUJOCO_GL", "egl")
    import clip_press as cp
    fe = json.loads((OUT / "as_printed.json").read_text())["cases"]
    legs = {"formula, solid, E = 2.0 GPa (this check)": (cp.MATERIALS["PETG"], None)}
    for name, c in fe.items():
        k = c["stiffness at the barb (N/mm)"] * 1000
        legs[f"FE, {name}"] = (clip_check_E(cp, k), k)
    out = {"what": "the press, the pull and the gear load (tests 1-3) with the leg's hinge set to the stiffness "
                   "at the barb that this FE found for the solid CAD and for the sliced clip",
           "fe": "fea/as_printed.json", "legs": {}}
    for name, (E, k) in legs.items():
        row = {"stiffness at the barb (N/mm)": round((k or cp.leg_hinge(E) / cp.A_CONTACT ** 2) / 1000, 3),
               "relative to this check's leg": round(E / cp.MATERIALS["PETG"], 3),
               "hinge stiffness (N m/rad)": round(cp.leg_hinge(E), 5)}
        for mu in cp.MUS:
            r = cp.press_numbers(cp.press_and_pull(E, mu, pull=(mu == cp.MU), every=10))
            r["hand estimate"] = cp.hand_estimate(E, mu)
            row[f"press, friction {mu}"] = r
        row["pull, friction 0.0"] = {k_: v for k_, v in cp.press_numbers(cp.press_and_pull(E, 0.0, every=10)).items()
                                     if k_.startswith("pull")}
        for mu in (cp.MU, 0.0):
            row[f"gear load, tilted 30 deg, friction {mu}"] = cp.gear_load(E, mu, T_end=2.0)
        print(name, json.dumps(row, default=float)[:600], flush=True)
        out["legs"][name] = row
    out["let-go maps, the leg as sliced"] = let_go_maps(cp, fe)
    return out


def let_go_maps(cp, fe: dict) -> dict:
    """clip_press.py's let-go map (15 places, three frictions on the wall) with the leg as sliced, as the
    clip is planned and with the tongue 0.5 mm behind the wall, beside that check's own maps (solid leg)."""
    import animate_station as st
    k = fe["as sliced: 3 walls, 100 % infill (sliced/motor-clip)"]["stiffness at the barb (N/mm)"] * 1000
    E0 = cp.MATERIALS["PETG"]
    keep = {id(parts): (parts["tongue"], parts["cap"]) for parts in (st.CLIP_PARTS, st.CLIP_BOXES)}
    solid = {"as planned": json.loads((HERE / "dfa" / "clip_press.json").read_text())["window map"],
             "tongue 0.5 mm behind the wall": json.loads((HERE / "dfa" / "clip_gap.json").read_text())}
    maps = {}
    cp.MATERIALS["PETG"] = clip_check_E(cp, k)            # the forked workers inherit it
    try:
        maps["as planned"] = cp.window_map()
        cp.set_tongue_gap(cp.TONGUE_GAP)
        maps["tongue 0.5 mm behind the wall"] = cp.window_map()
    finally:
        cp.MATERIALS["PETG"] = E0
        for parts in (st.CLIP_PARTS, st.CLIP_BOXES):
            parts["tongue"], parts["cap"] = keep[id(parts)]

    def count(wmap):
        return {f"friction {mu}": {r: sum(1 for c in wmap if c["friction"] == mu and c["result"] == r)
                                   for r in ("on", "stuck", "fell off")} for mu in cp.WINDOW_MU}

    res = {"leg stiffness at the barb (N/mm)": round(k / 1000, 3)}
    for name, wmap in maps.items():
        res[name] = {"as sliced": count(wmap), "clip check's solid leg": count(solid[name]),
                     "most press force where it went on, as sliced (N)": {
                         f"friction {mu}": max([c["most press force (N)"] for c in wmap
                                                if c["friction"] == mu and c["result"] == "on"], default=None)
                         for mu in cp.WINDOW_MU},
                     "map": wmap}
        print("let-go map,", name, res[name]["as sliced"], "solid:", res[name]["clip check's solid leg"], flush=True)
    cp.make_window_figure(OUT / "clip_window_as_printed.png", maps["as planned"],
                          f";\nthe leg as sliced ({k / 1000:.2f} N/mm at the barb, from fea/as_printed.json)")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="keep the CalculiX files in /tmp")
    ap.add_argument("--clip-check", action="store_true",
                    help="only rerun clip_press.py's press, pull and gear load at the FE's leg stiffnesses, and "
                         "its let-go maps at the as-sliced one: fea/clip_press_as_printed.json, "
                         "fea/clip_window_as_printed.png")
    a = ap.parse_args()
    if a.clip_check:
        res = clip_check()
        (OUT / "clip_press_as_printed.json").write_text(json.dumps(res, indent=1, default=float) + "\n")
        print("wrote", OUT / "clip_press_as_printed.json")
        return
    import animate_station as st
    OUT.mkdir(exist_ok=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="ccx-"))
    stl = HERE / "dfa" / "motor-clip-print.stl"
    tb = plate_to_bed(stl)
    P = st.CLIP_PARTS
    lo = tb(P["leg_o"][0] * 1000, P["leg_o"][2] * 1000, st.WALL["z1"] * 1000)            # the leg's root, outer face
    barb = tb(P["barb_o"][1] * 1000, 0, st.LEG_BOT * 1000)
    a_contact = (st.WALL["z1"] - st.LEG_BOT) * 1000 - (st.BARB_RISE + (P["barb_o"][5] - P["barb_o"][4])) / 2 * 1000
    geo = {"x_leg0": lo[0], "x_barb1": barb[0], "y_root": lo[1], "y_a": lo[1] + a_contact, "xcut": lo[0] + 6.0}
    box = (lo[0] - 0.3, geo["xcut"] + 0.1, lo[1] - 3.5, barb[1] + 0.3, 0.0, 16.01)
    t_leg, w_leg = st.CLIP_T * 1000, (st.LEG_Y1 - st.WALL["y0"]) * 1000
    results = {"what": "the clip's outer leg, pushed outward at its barb (a = %.2f mm from its root), the cap and "
                       "tongue clamped 6 mm in from the leg's outer face" % a_contact,
               "voxel_mm": [DX, DY, "one layer"], "raster_um": SUB * 1000, "materials_MPa": MATERIALS,
               "solid_assumption": SOLID, "cases": {}}
    beam = 3 * SOLID["E_xy"] * (w_leg * t_leg ** 3 / 12) / a_contact ** 3
    results["cantilever formula, solid 1.2 mm, E = 2.0 GPa (N/mm)"] = round(beam, 3)
    cases = [("solid CAD, E = 2.0 GPa (the clip check's assumption)", "motor-clip", "cad", SOLID),
             ("as sliced: 3 walls, 100 % infill (sliced/motor-clip)", "motor-clip", "gcode", MATERIALS["PETG HF"]),
             ("as sliced: Studio's stock 2 walls, 15 % grid", "motor-clip-stock", "gcode", MATERIALS["PETG HF"])]
    vox, fields = {}, {}
    for label, job, kind, mat in cases:
        g = bs.parse_gcode(bs.gcode_of(bs.OUT / f"{job}.gcode.3mf"))
        Vg = gcode_voxels(g, box)
        if kind == "cad":
            V = stl_voxels(stl, bs.bed_offset(stl, bs.PRINTERS[PRINTER]["machine"]), box, Vg["z_bottom"], Vg["h"])
        else:
            V = Vg
        vox[label] = V
        r = leg_case(V, mat, geo, re.sub(r"\W+", "_", label)[:40], work)
        sig = stresses(r, mat)
        # the 0.6 mm spread the wall forces on each leg, from the linear result
        spread = (st.CLIP_BARB - (st.CHANNEL - st.CLIP_T - 0.0001)) * 1000
        s = spread / r["delta_mm"]
        ii, jj, kk = r["elem_ijk"]
        yc = V["y0"] + V["dy"] * (jj + 0.5)
        leg = (yc > geo["y_root"] - 0.01) & (yc < geo["y_root"] + 3.0)
        e_yy = r["eps"][:, 1, 1] * s
        xc = V["x0"] + V["dx"] * (ii + 0.5)
        zc = V["z_bottom"][kk] + V["h"][kk] / 2
        in_leg = (xc > geo["x_leg0"] - 0.05) & (xc < geo["x_leg0"] + t_leg + 0.05) & (zc < w_leg)
        nominal = in_leg & (yc > geo["y_root"] + 0.4) & (yc < geo["y_root"] + 1.2)
        sec = leg_section(V, (geo["y_root"] + 3, geo["y_root"] + 9), geo["x_leg0"] + t_leg + 0.15, w_leg)
        k_sec = 3 * mat["E_xy"] * sec["I_per_mm"] * w_leg / a_contact ** 3
        results["cases"][label] = {
            "elements": r["n_elem"], "nodes": r["n_nodes"], "ccx_seconds": r["seconds"],
            "stiffness at the barb (N/mm)": round(r["k"], 3),
            "cantilever formula with this section and E, root clamped (N/mm)": round(k_sec, 3),
            "force to spread the leg %.2f mm (N)" % spread: round(r["k"] * spread, 3),
            "bending strain in the leg 0.4-1.2 mm below its root, at that spread (%)":
                round(100 * float(np.abs(e_yy[nominal]).max()), 3),
            "peak strain anywhere near the root, at that spread (%)": round(100 * float(np.abs(e_yy[leg]).max()), 3),
            "peak stress along the leg (layer direction) at that spread (MPa)": round(float(np.abs(sig[leg, 1, 1]).max() * s), 2),
            "peak stress across the layers at that spread (MPa)": round(float(np.abs(sig[:, 2, 2]).max() * s), 2),
            "leg section 3-9 mm below the root, per mm of width": {k: v for k, v in sec.items() if k != "fill_profile"},
            "fill across the leg (0.1 mm steps from its outer face)": sec["fill_profile"],
            "plastic in the box (mm3)": round(float(V["F"].sum() * DX * DY * np.mean(V["h"])), 1),
        }
        keep_e = (yc > geo["y_root"] - 3.5)
        fields[re.sub(r"\W+", "_", label)[:40]] = np.c_[xc[keep_e], yc[keep_e], zc[keep_e], r["f"][keep_e],
                                                          e_yy[keep_e], sig[keep_e, 1, 1] * s]
        print(label, json.dumps(results["cases"][label], indent=1), flush=True)
    ref = results["cases"][cases[0][0]]["stiffness at the barb (N/mm)"]
    for k, v in results["cases"].items():
        v["stiffness relative to the solid CAD"] = round(v["stiffness at the barb (N/mm)"] / ref, 3)
    (OUT / "as_printed.json").write_text(json.dumps(results, indent=1) + "\n")
    np.savez_compressed(FIELDS, geo=np.array([geo[k] for k in ("x_leg0", "x_barb1", "y_root", "y_a", "xcut")]),
                        **fields, **{"F_" + re.sub(r"\W+", "_", k)[:40]: v["F"] for k, v in vox.items()})
    print("wrote", OUT / "as_printed.json")
    if a.keep:
        print("CalculiX files in", work)
    else:
        shutil.rmtree(work, ignore_errors=True)


def figure(out: pathlib.Path, z_layer: float = 2.6) -> None:
    """The leg as Studio prints it (one layer's beads, two slices), what the FE sees, its strain, and
    the stiffness each way of modelling it gives."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Polygon
    ink, muted, grid_c = "#191919", "#666666", "#e3e5e8"
    res = json.loads((OUT / "as_printed.json").read_text())
    D = np.load(FIELDS)
    x_leg0, x_barb1, y_root, y_a, xcut = D["geo"]
    xlim, ylim = (x_leg0 - 0.4, x_leg0 + 6.2), (y_root - 3.4, y_a + 1.6)
    fig = plt.figure(figsize=(15, 8.6))
    gs = fig.add_gridspec(2, 4, height_ratios=[1.0, 0.62], hspace=0.42, wspace=0.28)

    def beads(ax, job, title):
        g = bs.parse_gcode(bs.gcode_of(bs.OUT / f"{job}.gcode.3mf"))
        la = min(g["layers"], key=lambda l: abs(l["z"] - z_layer))
        used = set()
        for row in la["segs"]:
            ax_, ay, bx_, by_, A, fi, hseg = row
            if max(ax_, bx_) < xlim[0] - 1 or min(ax_, bx_) > xlim[1] + 1 or max(ay, by_) < ylim[0] - 1 or min(ay, by_) > ylim[1] + 1:
                continue
            f = g["features"][int(fi)]
            c = SLOTS[FEATURE_ORDER.index(f)] if f in FEATURE_ORDER else "#9aa0a8"
            used.add(f)
            w = A / hseg
            L = math.hypot(bx_ - ax_, by_ - ay)
            nx_, ny_ = -(by_ - ay) / L * w / 2, (bx_ - ax_) / L * w / 2
            ax.add_patch(Polygon([(ax_ + nx_, ay + ny_), (bx_ + nx_, by_ + ny_), (bx_ - nx_, by_ - ny_), (ax_ - nx_, ay - ny_)],
                                 closed=True, facecolor=c, edgecolor="white", linewidth=0.3))
        ax.set_xlim(*xlim); ax.set_ylim(*ylim); ax.set_aspect("equal"); ax.invert_yaxis()
        ax.set_title(title, loc="left", color=ink, fontsize=10.5, fontweight="bold")
        ax.tick_params(colors=muted, labelsize=7.5)
        for sp in ax.spines.values():
            sp.set_color(grid_c)
        ax.set_xlabel("across the leg (mm, bed x)", color=muted, fontsize=8)
        return used

    a1 = fig.add_subplot(gs[0, 0])
    u1 = beads(a1, "motor-clip", "Sliced: 3 walls, 100 %")
    a2 = fig.add_subplot(gs[0, 1])
    u2 = beads(a2, "motor-clip-stock", "Studio's stock: 2 walls, 15 %")
    a1.set_ylabel("along the leg (mm, bed y)", color=muted, fontsize=8)
    a1.annotate("cap", (x_leg0 + 4.5, y_root - 1.5), color=ink, fontsize=9, ha="center")
    a1.annotate("leg: 2 outer walls\n+ 1 gap-fill line", (x_leg0 + 0.6, y_root + 6), (x_leg0 + 2.6, y_root + 5.0),
                color=ink, fontsize=8.5, arrowprops=dict(arrowstyle="-", color=muted, lw=0.8))
    a1.annotate("barb", (x_barb1 - 0.3, y_a + 0.5), (x_barb1 + 1.6, y_a - 1.2), color=ink, fontsize=8.5,
                arrowprops=dict(arrowstyle="-", color=muted, lw=0.8))
    handles = [plt.Rectangle((0, 0), 1, 1, color=SLOTS[FEATURE_ORDER.index(f)]) for f in FEATURE_ORDER if f in (u1 | u2)]
    a2.legend(handles, [f for f in FEATURE_ORDER if f in (u1 | u2)], loc="lower right", fontsize=7.5, frameon=True,
              framealpha=0.95, edgecolor=grid_c)

    key = re.sub(r"\W+", "_", "as sliced: 3 walls, 100 % infill (sliced/motor-clip)")[:40]
    E = D[key]
    kz = np.abs(E[:, 2] - (z_layer - 0.1)) < 0.06
    E = E[kz]
    a3 = fig.add_subplot(gs[0, 2])
    xs, ys = np.unique(E[:, 0]), np.unique(E[:, 1])
    grid_f = np.full((len(ys), len(xs)), np.nan)
    grid_e = np.full((len(ys), len(xs)), np.nan)
    ix, iy = np.searchsorted(xs, E[:, 0]), np.searchsorted(ys, E[:, 1])
    grid_f[iy, ix] = E[:, 3]
    grid_e[iy, ix] = 100 * E[:, 4]
    ex = (xs[0] - DX / 2, xs[-1] + DX / 2, ys[-1] + DY / 2, ys[0] - DY / 2)
    blues = LinearSegmentedColormap.from_list("fill", ["#cce3fd", "#0e3d7e"])
    im = a3.imshow(grid_f, extent=ex, cmap=blues, vmin=0, vmax=1, interpolation="nearest")
    a3.set_xlim(*xlim); a3.set_ylim(ylim[1], ylim[0]); a3.set_aspect("equal")
    a3.set_title("What the FE sees: how full\neach 0.1 x 0.2 mm voxel is", loc="left", color=ink, fontsize=10.5, fontweight="bold")
    cb = fig.colorbar(im, ax=a3, fraction=0.05, pad=0.02); cb.ax.tick_params(labelsize=7, colors=muted)
    cb.set_label("fill", color=muted, fontsize=8)
    a4 = fig.add_subplot(gs[0, 3])
    lim = np.nanmax(np.abs(grid_e))
    div = LinearSegmentedColormap.from_list("div", ["#1757ac", "#84b9f3", "#efefef", "#f3a1a1", "#b3292a"])
    im = a4.imshow(grid_e, extent=ex, cmap=div, vmin=-lim, vmax=lim, interpolation="nearest")
    a4.set_xlim(*xlim); a4.set_ylim(ylim[1], ylim[0]); a4.set_aspect("equal")
    a4.set_title("Strain along the leg, spread\n0.6 mm over the wall (%)", loc="left", color=ink, fontsize=10.5, fontweight="bold")
    cb = fig.colorbar(im, ax=a4, fraction=0.05, pad=0.02); cb.ax.tick_params(labelsize=7, colors=muted)
    cb.set_label("tension +, compression -", color=muted, fontsize=8)
    for ax in (a3, a4):
        ax.tick_params(colors=muted, labelsize=7.5)
        for sp in ax.spines.values():
            sp.set_color(grid_c)
        ax.set_xlabel("across the leg (mm, bed x)", color=muted, fontsize=8)

    b = fig.add_subplot(gs[1, :])
    rows = [("Cantilever formula, solid 1.2 mm, E = 2.0 GPa\n(what the clip check used)", res["cantilever formula, solid 1.2 mm, E = 2.0 GPa (N/mm)"])]
    names = {"solid CAD, E = 2.0 GPa (the clip check's assumption)": "FE, solid CAD, E = 2.0 GPa",
             "as sliced: 3 walls, 100 % infill (sliced/motor-clip)": "FE, as sliced: 3 walls, 100 % (the print file)",
             "as sliced: Studio's stock 2 walls, 15 % grid": "FE, as sliced: stock 2 walls, 15 % grid"}
    for k, v in res["cases"].items():
        rows.append((names.get(k, k), v["stiffness at the barb (N/mm)"]))
    yy = np.arange(len(rows))[::-1]
    vals = [r[1] for r in rows]
    b.barh(yy, vals, height=0.56, color=["#9dc8f7", "#84b9f3", "#257de0", "#519ced"], edgecolor="white", linewidth=2)
    for y_, v in zip(yy, vals):
        b.text(v + 0.03, y_, f"{v:.2f} N/mm  ({v / vals[0]:.2f}x)", va="center", color=ink, fontsize=9.5)
    b.set_yticks(yy, [r[0] for r in rows], fontsize=9, color=ink)
    b.set_xlim(0, max(vals) * 1.35)
    b.set_xlabel("the leg's stiffness at its barb (N/mm): the force to spread it, per mm", color=muted, fontsize=9)
    b.xaxis.grid(True, color=grid_c); b.set_axisbelow(True)
    for sp in ("top", "right"):
        b.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        b.spines[sp].set_color(grid_c)
    b.tick_params(colors=muted, labelsize=8.5)
    b.set_title("The clip's leg, modelled four ways (PETG HF; printed X-Y modulus 1.81 GPa from Bambu's data sheet)",
                loc="left", color=ink, fontsize=11, fontweight="bold")
    fig.savefig(out, dpi=110, bbox_inches="tight")
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    import sys
    if "--figure" in sys.argv:
        figure(OUT / "as_printed_leg.png")
    else:
        main()
        if "--clip-check" not in sys.argv:
            figure(OUT / "as_printed_leg.png")
