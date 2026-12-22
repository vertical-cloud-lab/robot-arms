#!/usr/bin/env python3
"""CalculiX: a fillet where the outer rail's lip meets the motor wall's back face (#94).

wall-chamfer/fea_wall.py found the wall's weak spot: the inside corner where the outer rail's lip meets the wall's
back face (x -48.3, z 25.05 mm, the plate's frame). Case B (the motor let go 0.75 mm toward the wall at effort 3's
grip limit, all on the outer post) takes it, as printed (rounded 0.21 mm), to 1.42 %; case C (the hardest clip
press) to 0.78 %. This rounds that corner on purpose and asks whether it fits and what it buys.

The fillet goes on the three inside edges fea_wall.py rounds to 0.21 mm "as printed" (lip_corner_segments()): the
rail's outer face, the lip's top and the lip's 45-degree lead-in, each where it meets the wall's back face. The lip's
inner face, the rail's top and the inner rail stay as they are: the motor sits on them, flush with the back face.
It is CadQuery's fillet (OCC) on the section fea_wall.py cuts from doser_dfa.plate_dfa() with Monday's 1 mm back
chamfer; doser_dfa.py is not edited and nothing under dfa/ or sliced/ is rewritten.

1. Interference. The material the fillet adds (filleted section minus the section) against
   - the motor, doser_dfa.motor_solids() (the vendor STEP, 11HS18-0674S, seated as MOTOR_IN_PLATE): seated
     (0 to 0.7 mm back from the wall, the stop's play, and 0.15 mm either way across, the boss's play in the slot);
     and on its way straight down, let go from 0.5 mm toward the wall to 1.75 mm back, as far across toward the lip
     as the boss in the slot allows (0.15 mm while it is in the slot's full depth, 0.65 mm in the 0.5 mm counterbore
     alone, 2 mm once it is behind the wall), from 6 mm over the seat down to where the motor first touches the
     plate as drawn (the lip or the wall);
   - both clips, doser_dfa.clip_solid() and clip_solid(TONGUE_GAP), seated (the press only comes down to there).
2. CalculiX, cases A, B and C exactly as fea_wall.py (its loads, materials, slice, mesh boxes, held slab), with
   Monday's 1 mm chamfer, for: the corner as printed (0.21 mm, fea_wall.py's own model, meshed at 0.06 mm: the
   baseline) and fillets of 0.5, 1.0 and 1.5 mm meshed at radius/5 round the corner (and 1.0 mm at radius/10 for
   B and C, the mesh check). The fillet is the corner's radius, so it gets no extra 0.21 mm rounding. The corner the
   fillet ends at (the lip's inner face on the back face) is sharp in those; for 1.0 and 1.5 mm, B and C are rerun
   with it rounded to 0.21 mm as printed and meshed at 0.06 mm.
3. Bambu Studio (--slice R): the whole plate with the fillet, sliced as sliced/mounting-plate-dfa (A1 mini, PLA,
   bambu_slice.DOSER_PLATE), written here and read back beside the committed slice.

    OMP_NUM_THREADS=1 MUJOCO_GL=egl python monday/iterations/wall-fillet/fea_fillet.py    # about 10 min, 4 cores
    ... fea_fillet.py --slice 1               # Bambu Studio, the 1 mm fillet, 20 s (after the run above)
    ... fea_fillet.py --only-interference     # the geometry checks alone, about 2 min
    ... fea_fillet.py --jobs r1mm-fine        # rerun some CalculiX jobs (JOBS' labels), keep the rest
    ... fea_fillet.py --figure-only           # redraw fea_fillet.png from fea_fillet.json

Writes fea_fillet.json and fea_fillet.png here; the CalculiX decks go to $FEA_WORK/monday-fea (default /tmp).
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import pathlib
import sys
import time

os.environ["OMP_NUM_THREADS"] = os.environ.get("OMP_NUM_THREADS", "1")
os.environ.setdefault("MUJOCO_GL", "egl")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "wall-chamfer"))
import numpy as np  # noqa: E402

import fea_wall as fw  # noqa: E402  (puts monday/fea, bom/station-concept and arm-doser on sys.path)

fp, st, dd = fw.fp, fw.st, fw.dd
OUT_JSON = HERE / "fea_fillet.json"
OUT_PNG = HERE / "fea_fillet.png"
WALL_JSON = HERE.parent / "wall-chamfer" / "fea_wall.json"
W, BX, MM = fw.W, fw.BX, fw.MM
CHAMFER = 1.0                                       # Monday's WALL_BACK_CHAMFER_MM
RADII = (0.5, 1.0, 1.5)
LIP = [v * MM for v in st.RAIL_BOXES[2]]            # the outer rail's lip: x -48.3..-46.3, top z 25.05
CX, CZ, Y1 = LIP[0], LIP[5], W["y1"]
CHAIN = fw.rail_corners()[0][0:4]                   # the filleted edges: rail's outer face, lip's top, lip's lead-in
OTHER = [fw.rail_corners()[0][3:], fw.rail_corners()[1]]   # the inside corners left sharp (the motor sits there)
FILLET_KEY = "at the fillet: within r + 0.35 mm of the corner, 0.5 mm or more from the loads and the sharp corners"
AWAY_KEY = "0.5 mm or more from the fillet's surface (within r + 2 mm of the corner)"
SHARP_KEY = "the corners left sharp (lip's inner face, rail tops), within 0.5 mm: grows as the mesh is refined"
X_IN = LIP[1]                                       # the lip's inner face, x -46.3: the fillet ends flush with it
INNER_KEY = ("where the fillet ends: the lip's inner face on the wall's back face (x -46.3, z 21.15 up to the "
             "fillet's top), within 0.5 mm; sharp unless rounded as printed")
LIMIT = {"once": fw.ALLOW["once_pct"], "repeated": 0.81}   # PLA, fea/RESULTS.md (0.81 % as fea_wall.png)


# ----------------------------------------------------------------------------- geometry
def chain_edges(shape):
    """The three inside edges round the peak, as fea_wall.wall_section() picks them for printed_lip."""
    segs = fw.lip_corner_segments()
    return [e for e in shape.Edges() if abs(e.startPoint().y - Y1) < 1e-3 and abs(e.endPoint().y - Y1) < 1e-3
            and any(fw.dist_to_polylines(np.array([[e.startPoint().x, Y1, e.startPoint().z],
                                                   [e.endPoint().x, Y1, e.endPoint().z]]), [sg]).max() < 1e-3
                    for sg in segs)]


def section(r: float | None, inner_printed: bool = False):
    """fea_wall.py's section with Monday's 1 mm chamfer and the lip's corner filleted to r (mm). r None: the
    corner as printed (fea_wall's printed_lip, 0.21 mm). inner_printed: also round, to 0.21 mm as a print does,
    the inside corner the fillet ends at: the lip's inner face (x -46.3) on the wall's back face, which the fillet's
    flat end (flush with that face) carries on up to z 23.55 + r * sqrt(2). Returns (filleted, as drawn, whole
    plate's volume)."""
    sharp, plate_vol = fw.wall_section(CHAMFER)
    if r is None:
        return fw.wall_section(CHAMFER, printed_lip=True)[0], sharp, plate_vol
    edges = chain_edges(sharp)
    assert len(edges) == 3, len(edges)
    f = sharp.fillet(r, edges)
    assert f.isValid() and len(f.Solids()) == 1
    if inner_printed:
        es = [e for e in f.Edges() if all(abs(p.y - Y1) < 1e-3 and abs(p.x - X_IN) < 1e-3
                                          for p in (e.startPoint(), e.endPoint()))]
        assert len(es) == 2, len(es)
        f = f.fillet(fw.PRINTED_R, es)
        assert f.isValid() and len(f.Solids()) == 1
    return f, sharp, plate_vol


def fillet_faces(shape):
    """The fillet's own (curved) faces round the lip's corner: the rest of the section near it is planar."""
    return [f for f in shape.Faces() if f.geomType() != "PLANE" and f.BoundingBox().xmin > CX - 2.0
            and f.BoundingBox().xmax < -46.0 and f.BoundingBox().zmin > 5.9 and f.BoundingBox().zmax < CZ + 2.0]


def surface_points(faces, step=0.03, seed=0):
    """Points over the faces about `step` apart: along each tessellation triangle's edges, and scattered over its
    area (the tessellation of a long fillet is long slivers, which fp.sample_tris would fill with millions)."""
    rng = np.random.default_rng(seed)
    pts = []
    for f in faces:
        v, t = f.tessellate(0.002, 0.1)
        V = np.array([[p.x, p.y, p.z] for p in v])
        for a, b, c in V[np.array(t)]:
            for p, q in ((a, b), (b, c), (c, a)):
                k = max(1, int(np.ceil(np.linalg.norm(q - p) / step)))
                pts.append(p + np.linspace(0, 1, k + 1)[:, None] * (q - p))
            n = int(np.ceil(2 * 0.5 * np.linalg.norm(np.cross(b - a, c - a)) / step ** 2))
            u, w = rng.random(n), rng.random(n)
            flip = u + w > 1
            u[flip], w[flip] = 1 - u[flip], 1 - w[flip]
            pts.append(a + u[:, None] * (b - a) + w[:, None] * (c - a))
    return np.vstack(pts)


def cqbox(x0, x1, y0, y1, z0, z1):
    import cadquery as cq
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0)).val()


def interference() -> dict:
    """The fillet's added material against the motor (seated, and on its way down) and the clips (seated)."""
    import cadquery as cq
    t0 = time.time()
    body = max(dd.motor_solids(st.CACHE), key=lambda s: s.Volume())
    clips = {"first clip (dfa/motor-clip), seated": dd.clip_solid().val(),
             "second clip, tongue 0.5 mm back (dfa/motor-clip-gap), seated": dd.clip_solid(st.TONGUE_GAP).val()}
    _, sharp, _ = section(None)
    # the pieces that can meet: the motor's lower outer front corner, and the lip and wall round the corner
    m_loc = body.intersect(cqbox(-46.5, -42.0, Y1 - 0.2, Y1 + 3.0, 21.0, 28.0))
    p_loc = sharp.intersect(cqbox(-50.2, -41.0, Y1 - 1.0, Y1 + 4.0, 19.0, 30.0))
    mb = m_loc.BoundingBox()
    out = {"motor": "doser_dfa.motor_solids(): 11HS18-0674S's STEP, seated as animate_station.MOTOR_IN_PLATE (its "
                    "front face on the wall's back face, y 32.233; its long edges are rounded 3 mm)",
           "poses": "dx across (- toward the lip), dy back from the wall (- toward it), dz over the seat (mm)",
           "radii": {}}
    vol = lambda a, b: float(a.intersect(b).Volume())  # noqa: E731
    # today's clearance, for comparison: the seated motor to the lip as drawn (its inner face and lead-in; the motor
    # sits on the rail's top beside it, so that face is left out)
    lip = sharp.intersect(cqbox(CX - 0.1, -46.29, Y1 + 0.001, Y1 + 4.0, 21.16, CZ + 0.1))
    out["the seated motor's clearance to the lip as drawn (mm)"] = {
        f"dx {dx:+.2f}, dy {dy:.2f}": round(lip.distance(body.translate(cq.Vector(dx, dy, 0.0))), 3)
        for dy in (0.0, 0.35, 0.7) for dx in (-0.15, 0.0, 0.15)}
    for r in RADII:
        f, _, _ = section(r)
        add = f.cut(sharp)
        ab = add.BoundingBox()
        row = {"added_mm3": round(add.Volume(), 3),
               "added material's extent (x0, x1, y0, y1, z0, z1)": [round(v, 3) for v in (ab.xmin, ab.xmax, ab.ymin,
                                                                                          ab.ymax, ab.zmin, ab.zmax)]}
        seated = {}
        for dy in (0.0, 0.35, 0.7):
            for dx in (-0.15, 0.0, 0.15):
                m = body.translate(cq.Vector(dx, dy, 0.0))
                seated[f"dx {dx:+.2f}, dy {dy:.2f}"] = {"overlap_mm3": round(vol(m, add), 6),
                                                        "clearance_mm": round(add.distance(m), 3)}
        row["motor seated (0 to 0.7 mm back, the stop; 0.15 mm across, the boss in the slot)"] = seated
        row["the seated motor's least clearance to the fillet (mm)"] = min(v["clearance_mm"] for v in seated.values())
        # on the way down: from 6 mm over the seat, stopping where the motor first meets the plate as drawn
        path, worst = [], {"overlap_mm3": 0.0}
        for dy in (-0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 0.99, 1.0, 1.1, 1.2, 1.3, 1.4, 1.49, 1.5, 1.75):
            lim = 0.15 if dy < 1.0 else (0.65 if dy < 1.5 else 2.0)
            for dx in sorted({round(v, 3) for v in (-lim, -0.75 * lim, -0.5 * lim, -0.25, -0.2, -0.15, 0.0)
                              if v >= -lim - 1e-9}):
                can_meet = (mb.xmin + dx < ab.xmax - 1e-6) and (mb.ymin + dy < ab.ymax - 1e-6)
                most, low, blocked = 0.0, None, None
                for dz in np.round(np.arange(6.0, -0.001, -0.1), 3):
                    m = m_loc.translate(cq.Vector(dx, dy, float(dz)))
                    if dy < 0 or can_meet:
                        if vol(m, p_loc) > 1e-3:
                            blocked = float(dz)
                            break
                    low = float(dz)
                    if can_meet and mb.zmin + dz < ab.zmax:
                        v = vol(m, add)
                        if v > most:
                            most = v
                            if v > worst["overlap_mm3"]:
                                worst = {"overlap_mm3": round(v, 6), "dx": dx, "dy": dy, "dz": float(dz)}
                path.append({"dx": dx, "dy": dy, "lowest dz reached": low,
                             "stopped by the plate as drawn at dz": blocked, "most overlap_mm3": round(most, 6)})
        row["motor on its way down"] = {
            "poses": len(path), "with any overlap": sum(p["most overlap_mm3"] > 0 for p in path),
            "worst": worst, "cases with overlap": [p for p in path if p["most overlap_mm3"] > 0],
            "let go toward the wall (dy < 0)": "stopped by the wall itself at 6 mm over the seat: the back chamfer "
                                               "has to push it back first, so it reaches the lip only at dy >= 0"}
        row["clips"] = {k: {"overlap_mm3": round(vol(c, add), 6), "clearance_mm": round(add.distance(c), 3)}
                        for k, c in clips.items()}
        out["radii"][f"{r:g} mm"] = row
        print(f"  interference r {r:g} mm: seated clearance {row['the seated motor' + chr(39) + 's least clearance to the fillet (mm)']}"
              f" mm, worst on the way down {worst}, clips {row['clips']} ({time.time() - t0:.0f} s)", flush=True)
    out["seconds"] = round(time.time() - t0, 1)
    return out


# ----------------------------------------------------------------------------- CalculiX
def mesh_boxes(r: float | None, h: float) -> list:
    """Refinement boxes (x0, x1, y0, y1, z0, z1, h) round the lip's corner, on top of fea_wall.refine_boxes()."""
    if r is None:                                   # fea_wall.py's own boxes for the corner as printed
        fine = (CX - 0.45, CX + 0.8, Y1 - 0.25, Y1 + 0.45, CZ - 0.75, CZ + 0.45, h)
        return [fine, (CX - 1.0, CX + 2.3, Y1 - 0.8, Y1 + 1.0, CZ - 2.0, CZ + 1.5, 0.2)]
    fine = (CX - r - 0.3, -46.0, Y1 - 0.35, Y1 + r + 0.35, CZ - 2.2, CZ + r + 0.35, h)
    return [fine, (CX - r - 1.0, -45.3, Y1 - 1.0, Y1 + r + 1.2, 20.5, CZ + r + 1.5, max(0.25, h))]


def peak(m, P, ep1, reg_ip):
    if not m.any():
        return None
    k = int(np.argmax(np.where(m, ep1, -np.inf)))
    return {"strain_pct": round(100 * float(ep1[k]), 4), "at_mm": [round(float(v), 2) for v in P[k]],
            "region": str(reg_ip[k])}


def run_geometry(job: tuple) -> dict:
    """One geometry: mesh it, then solve each case with fea_wall.py's loads. job: (label, r, h, cases)."""
    from scipy.spatial import cKDTree
    label, r, h, cases, inner = job
    t0 = time.time()
    gear = json.loads(WALL_JSON.read_text())["loads"]["A: gear load, from clip_press.gear_load"]
    shape, sharp, plate_vol = section(r, inner)
    rr = fw.PRINTED_R if r is None else r
    key = f"fillet-{label}"
    boxes = mesh_boxes(r, h) + ([(X_IN - 0.3, X_IN + 0.35, Y1 - 0.25, Y1 + 0.45, 20.9, CZ - 1.5 + rr * 2 ** 0.5
                                  + 0.3, 0.06)] if inner else [])
    X, tets, tris = fp.mesh_shape(shape, f"wall-{key}", fw.MESH["h_max"], fw.refine_boxes() + boxes,
                                  straight_midside=True)
    reg = fp.regions(X, tets, tris, np.eye(3), fw.SLICE_KEY)
    E = fp.moduli("PLA", fw.SLICE_KEY)
    F6 = fw.boundary_faces(tets)
    Cf, Nf, Af = fw.face_geometry(X, F6)
    surf = np.unique(F6)
    base = np.nonzero(X[:, 2] < 1e-3)[0]
    bear = {s: fw.bearing_face_nodes(X, surf, CHAMFER, s) for s in "lr"}
    top_l = surf[(X[surf, 2] > W["z1"] - CHAMFER - 0.01) & (X[surf, 0] < BX) & (X[surf, 1] > W["y1"] - CHAMFER - 0.01)]
    P = fp.ip_coords(X, tets).reshape(-1, 3)
    reg_ip = np.repeat(reg, 4)
    d_chain = fw.dist_to_polylines(P, [CHAIN])
    d_other = fw.dist_to_polylines(P, OTHER)
    d_surf = cKDTree(surface_points(fillet_faces(shape))).query(P)[0]
    z_end = CZ - 1.5 + (rr * 2 ** 0.5 if r is not None else 0.0)      # the fillet's flat end reaches this high
    d_inner = fw.dist_to_polylines(P, [[(X_IN, Y1, 21.15), (X_IN, Y1, z_end)]])
    geo = {"fillet_mm": rr, "what": "the corner as printed (fea_wall.py's printed_lip)" if r is None else
           "filleted on purpose", "the corner it ends at (lip's inner face)": "rounded to 0.21 mm, as printed"
           if inner else "sharp, as drawn", "section_volume_mm3": round(shape.Volume(), 3),
           "added_to_the_section_mm3": round(shape.Volume() - sharp.Volume(), 3),
           "nodes": int(len(X)), "elements": int(len(tets)), "mesh_at_the_corner_mm": h,
           "mesh_boxes": [list(map(float, b)) for b in boxes], "cases": {}}
    loads_all = fw.load_cases(CHAMFER, gear)
    print(f"  {key}: {len(tets)} elements ({time.time() - t0:.0f} s)", flush=True)
    for case in cases:
        loads, patches, applied = {}, [], []
        for sel_fn, F in loads_all[case]:
            if not np.any(F):
                continue
            sel = sel_fn(Cf, Nf)
            if not sel.any():
                raise RuntimeError(f"{key} {case}: empty load patch")
            lo, A = fw.traction_loads(F6, Af, sel, F)
            for n, v in lo.items():
                loads[n] = loads.get(n, 0.0) + v
            patches.append(fp.sample_tris(X[F6[sel, 0]], X[F6[sel, 1]], X[F6[sel, 2]], 0.05))
            applied.append({"force_on_wall_N": [round(float(v), 3) for v in F], "patch_area_mm2": round(A, 4)})
        cl = [(n, d + 1, float(v[d])) for n, v in loads.items() for d in range(3) if abs(v[d]) > 0]
        res = fp.write_run(f"wall-{key}-{case}", X, tets, reg, E, fw.PLA["nu"], {"BASE": (base, (1, 2, 3))}, {},
                           cloads=cl, out_sets={"BEAR_L": bear["l"], "BEAR_R": bear["r"], "TOP_L": top_l})
        an, ep1, _ = fw.analyse(X, tets, reg, E, res, patches, CHAMFER, case)
        d_load = cKDTree(np.vstack(patches)).query(P)[0]
        root = (P[:, 2] > 20.0) & (P[:, 2] < 45.0) & (P[:, 1] > W["y0"] - 0.01) & (P[:, 1] < W["y1"] + 1.0)
        far = d_load >= 0.5
        mine = {FILLET_KEY: peak((d_chain < rr + 0.35) & far & (d_other >= 0.5), P, ep1, reg_ip),
                AWAY_KEY: peak((d_chain < rr + 2.0) & (d_surf >= 0.5) & far & (d_other >= 0.5), P, ep1, reg_ip),
                SHARP_KEY: peak(root & (d_other < 0.5) & far, P, ep1, reg_ip),
                INNER_KEY: peak((d_inner < 0.5) & far, P, ep1, reg_ip),
                fw.ROOT_KEY + " (fea_wall's own measure)": an["peak_principal_strain"][fw.ROOT_KEY],
                "the wall's base on the slab, z < 12 mm": an["peak_principal_strain"]["the wall's base on the slab, z < 12 mm"]}
        U = {s: np.array(list(res["U"][f"BEAR_{s.upper()}"].values())) for s in "lr"}
        Ut = np.array(list(res["U"]["TOP_L"].values()))
        geo["cases"][case] = {
            "peak_principal_strain": mine,
            "deflection_um": {
                "the tongue's bearing face, outer post: mean (ux, uy, uz); uy < 0 is toward the pinion":
                    [round(1000 * float(v), 3) for v in U["l"].mean(0)],
                "the tongue's bearing face, inner post: mean (ux, uy, uz)": [round(1000 * float(v), 3) for v in U["r"].mean(0)],
                "the outer post's top back edge (the chamfer), most |u|": round(1000 * float(np.linalg.norm(Ut, axis=1).max()), 3)},
            "loads": applied, "reaction_at_the_slab_N": [round(float(v), 3) for v in res["totals"].get("BASE", [])],
            "ccx_seconds": res["seconds"]}
        print(f"    {key} {case}: {json.dumps(mine)[:600]} ({res['seconds']} s)", flush=True)
    geo["wall_seconds"] = round(time.time() - t0, 1)
    return {label: geo}


JOBS = [("as-printed-0.21mm", None, 0.06, ("A", "B", "C"), False),
        ("r0.5mm", 0.5, 0.1, ("A", "B", "C"), False),
        ("r1mm", 1.0, 0.2, ("A", "B", "C"), False),
        ("r1.5mm", 1.5, 0.3, ("A", "B", "C"), False),
        ("r1mm-fine", 1.0, 0.1, ("B", "C"), False),
        # the corner the fillet ends at, rounded as printed (0.21 mm) and meshed at 0.06 mm
        ("r1mm-end-as-printed", 1.0, 0.2, ("B", "C"), True),
        ("r1.5mm-end-as-printed", 1.5, 0.3, ("B", "C"), True)]


def summary(res: dict) -> dict:
    ref = json.loads(WALL_JSON.read_text())
    printed = ref["the lip's corner as printed (0.21 mm, meshed at 0.06 mm)"]
    rows = {}
    for label, g in res["CalculiX"].items():
        row = {"fillet_mm": g["fillet_mm"], "mesh_at_the_corner_mm": g["mesh_at_the_corner_mm"]}
        for case, c in g["cases"].items():
            pk = c["peak_principal_strain"]
            uy = c["deflection_um"]["the tongue's bearing face, outer post: mean (ux, uy, uz); uy < 0 is toward the pinion"][1]
            row[case] = {"corner_pct": pk[FILLET_KEY]["strain_pct"], "0.5_mm_away_pct": pk[AWAY_KEY]["strain_pct"],
                         "sharp_corners_pct": pk[SHARP_KEY]["strain_pct"] if pk[SHARP_KEY] else None,
                         "fillet_end_corner_pct": pk[INNER_KEY]["strain_pct"] if pk.get(INNER_KEY) else None,
                         "post_top_toward_pinion_um": round(-uy, 1)}
        rows[label] = row
    rows["fea_wall.json, as printed, for comparison"] = {
        case: {"corner_pct": printed[f"{case}, chamfer 1 mm"][fw.PRINTED_KEY]["strain_pct"],
               "post_top_toward_pinion_um": round(-printed[f"{case}, chamfer 1 mm"]["outer post's bearing face, mean u (um)"][1], 1)}
        for case in ("B", "C")}
    rows["fea_wall.json, as printed, for comparison"]["A"] = {
        "post_top_toward_pinion_um": ref["summary"]["gear load, clip seated (MuJoCo, friction 0, worst)"]["chamfer 1 mm"][
            "bearing face's deflection toward the pinion (um)"]}
    return rows


# ----------------------------------------------------------------------------- figure
def figure(res: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, muted, grid = "#1f2328", "#59636e", "#e6e8eb"
    colour = {"B": "#257de0", "C": "#f47230"}
    name = {"B": "B, motor let go toward the wall", "C": "C, clip pressed on (17.3 N)"}
    S = res["summary"]
    labels = ["as-printed-0.21mm", "r0.5mm", "r1mm", "r1.5mm"]
    r = [S[k]["fillet_mm"] for k in labels]
    fig, ax = plt.subplots(figsize=(8.6, 5.4), constrained_layout=True)
    for v, lab in ((LIMIT["once"], f"{LIMIT['once']} %: PLA, once"), (LIMIT["repeated"], f"{LIMIT['repeated']} %: PLA, repeated")):
        ax.axhline(v, color=muted, lw=0.9, ls=(0, (1, 2)))
        ax.text(1.62, v, lab, fontsize=8.5, color=muted, ha="right", va="bottom")
    for case in ("B", "C"):
        y = [S[k][case]["corner_pct"] for k in labels]
        y5 = [S[k][case]["0.5_mm_away_pct"] for k in labels]
        ax.plot(r, y, color=colour[case], lw=2, marker="o", ms=6, label=f"{name[case]}: at the corner")
        ax.plot(r, y5, color=colour[case], lw=1.5, ls=(0, (4, 3)), marker="o", ms=4, mfc="white",
                label=f"{name[case]}: 0.5 mm in from the surface")
        for x_, v in zip(r, y):
            ax.annotate(f"{v:.2f}", (x_, v), xytext=(0, 7), textcoords="offset points", fontsize=8.5, color=ink,
                        ha="center")
    ax.set_xticks(r, ["0.21\n(as printed,\nno fillet)", "0.5", "1.0", "1.5"])
    ax.set_xlim(0.1, 1.65)
    ax.set_ylim(0, max(1.6, 1.1 * max(S[k]["B"]["corner_pct"] for k in labels)))
    ax.set_xlabel("radius where the outer rail's lip meets the wall's back face (mm)", fontsize=9.5, color=ink)
    ax.set_ylabel("peak max-principal strain (%)", fontsize=9.5, color=ink)
    ax.grid(color=grid, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color("#c9ced4")
    ax.tick_params(labelsize=8.5, colors=muted)
    ax.legend(fontsize=8.5, frameon=False, loc="center right", bbox_to_anchor=(1.0, 0.68))
    ax.set_title("The lip's corner on the wall's back face, filleted. CalculiX, PLA as printed, 1 mm back chamfer,\n"
                 "B and C each all on the outer post", loc="left", fontsize=10, color=ink)
    fig.savefig(OUT_PNG, dpi=110, facecolor="white")
    plt.close(fig)
    print("wrote", OUT_PNG)


# ----------------------------------------------------------------------------- Bambu Studio
def plate_filleted(r: float):
    """The whole dfa plate (Monday's, 1 mm chamfer) with the lip's corner filleted to r: doser_dfa.plate_dfa() as
    it stands, then the same three edges."""
    plate = dd.plate_dfa(dd.plate_original(st.CACHE)).val()
    edges = chain_edges(plate)
    assert len(edges) == 3, len(edges)
    f = plate.fillet(r, edges)
    assert f.isValid() and len(f.Solids()) == 1
    return f, plate


def slice_plate(r: float) -> dict:
    """Slice the filleted plate as bambu_slice.py slices sliced/mounting-plate-dfa (A1 mini, PLA Basic,
    DOSER_PLATE, the printer's own start G-code), into this folder, and read it back beside the committed slice."""
    import cadquery as cq
    import bambu_slice as bs
    f, plate = plate_filleted(r)
    stl = pathlib.Path(fp.WORK) / f"mounting-plate-dfa-fillet{r:g}mm.stl"
    stl.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(cq.Workplane().add(f), str(stl), tolerance=0.05, angularTolerance=0.2)   # dd.stl_of's
    out = HERE / f"mounting-plate-dfa-fillet{r:g}mm.gcode.3mf"
    t0 = time.time()
    bs.slice_part(stl, "A1 mini", "PLA", bs.DOSER_PLATE, out)
    keys = ("total_time", "model_time", "prediction_s", "filament_g", "support_g", "support_z_mm", "layers")
    new, ref = bs.summarize(out), bs.summarize(bs.OUT / "mounting-plate-dfa.gcode.3mf")
    return {"radius_mm": r, "plate_volume_mm3 (filleted, as drawn)": [round(f.Volume(), 2), round(plate.Volume(), 2)],
            "settings": "bambu_slice.DOSER_PLATE on the A1 mini, PLA Basic, as sliced/mounting-plate-dfa",
            "filleted": {k: new[k] for k in keys}, "committed sliced/mounting-plate-dfa.gcode.3mf": {k: ref[k] for k in keys},
            "studio_warnings": new["studio_warnings"], "slice_seconds": round(time.time() - t0, 1)}


# ----------------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only-interference", action="store_true")
    ap.add_argument("--figure-only", action="store_true")
    ap.add_argument("--slice", type=float, metavar="R", help="only slice the plate filleted to R mm (Bambu Studio)")
    ap.add_argument("--jobs", nargs="+", metavar="LABEL", help="only rerun these CalculiX jobs (JOBS' labels); keep "
                    "the rest of fea_fillet.json")
    a = ap.parse_args()
    old = json.loads(OUT_JSON.read_text()) if OUT_JSON.exists() else {}
    if a.figure_only:
        figure(old)
        return
    if a.jobs:
        todo = [j for j in JOBS if j[0] in a.jobs]
        with multiprocessing.get_context("spawn").Pool(min(4, len(todo))) as pool:
            out = pool.map(run_geometry, todo, chunksize=1)
        for d in out:
            old.setdefault("CalculiX", {}).update(d)
        old["CalculiX"] = {j[0]: old["CalculiX"][j[0]] for j in JOBS if j[0] in old["CalculiX"]}
        old["summary"] = summary(old)
        OUT_JSON.write_text(json.dumps(old, indent=1) + "\n")
        print(json.dumps(old["summary"], indent=1))
        figure(old)
        return
    if a.slice:
        old["Bambu Studio"] = slice_plate(a.slice)
        OUT_JSON.write_text(json.dumps(old, indent=1) + "\n")
        print(json.dumps(old["Bambu Studio"], indent=1))
        return
    t0 = time.time()
    res = {"_about": __doc__.strip(), "allowable_strain_pct": LIMIT,
           "loads, slice, materials": "fea_wall.py's, unchanged (wall-chamfer/fea_wall.json); case A's contact "
                                      "forces are read from fea_wall.json's loads (as fea_wall.py --reuse-loads)"}
    pool = None
    if not a.only_interference:
        # spawned workers, not forked: a fork taken after OCC's booleans have started its thread pool hangs
        print("CalculiX (in the background) ...", flush=True)
        pool = multiprocessing.get_context("spawn").Pool(min(4, len(JOBS)))
        pending = pool.map_async(run_geometry, JOBS, chunksize=1)
    print("interference ...", flush=True)
    res["interference"] = interference()
    if pool is None:
        res.update({k: v for k, v in old.items() if k in ("CalculiX", "summary", "Bambu Studio")})
    else:
        out = pending.get()
        pool.close()
        res["CalculiX"] = {k: v for d in out for k, v in d.items()}
        res["summary"] = summary(res)
        if "Bambu Studio" in old:
            res["Bambu Studio"] = old["Bambu Studio"]
    res["wall_seconds"] = round(time.time() - t0, 1)
    OUT_JSON.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res.get("summary", {}), indent=1))
    if "summary" in res:
        figure(res)


if __name__ == "__main__":
    main()
