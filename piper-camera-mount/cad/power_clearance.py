"""Clearances and cable lengths for the borrowed-parts wrist wiring in power_assembly.py.

J6 (+-120 deg): the parts that turn with J6 (flange, gripper, mount, Pi, USB-C plug) against the new
parts fixed on link 5 (heat-shrunk regulator, lever connectors, leads, zip ties).
J5 (+-69.9 deg): link 5 and the new parts on it against links 4 and 3 (STEP components c5, c4).
The 12 V pair from its last zip tie on link 3 to its tie on link 5 crosses both J4 (+-100 deg) and J5:
its taut length over that range, from an elastic band kept outside the arm's meshes by signed distance.
Joint limits are AgileX's piper_description URDF. Writes ../exports/power_clearance.json.

    xvfb-run -a python power_clearance.py        # about 30 min, most of it the J4/J5 grid
"""
import json
import time
from pathlib import Path

import numpy as np
import pyvista as pv
import vtk
from scipy.spatial import cKDTree
from vtk.util.numpy_support import numpy_to_vtk, vtk_to_numpy

import power_assembly as pa
import power_assets as A

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache" / "power" / "clearance_pts.npz"
OUT = HERE.parent / "exports" / "power_clearance.json"
F, D6, EX, EUP = pa.F, pa.D6, pa.EX, pa.EUP
J5P = F + 101.5 * D6        # J5's axis: along x through here (links 4 and 5 share cylinders on it)
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.1f}s]", *a, flush=True)


def scr(P):
    w = P - F
    s, x, u = w @ D6, w @ EX, w @ EUP
    return s, np.hypot(x, u), np.degrees(np.arctan2(u, x))


def tri_only(m):
    m = m.extract_surface().triangulate().clean(polys_to_lines=False, lines_to_points=False)
    return m.extract_cells_by_type(pv.CellType.TRIANGLE).extract_surface().triangulate()


def dense(mesh, keep_pts, max_edge):
    """Surface points no more than max_edge apart, where keep_pts says."""
    mesh = tri_only(mesh)
    mask = keep_pts(np.asarray(mesh.points))
    if not mask.any():
        return np.zeros((0, 3))
    sub = tri_only(mesh.extract_points(mask, adjacent_cells=True))
    sub = sub.subdivide_adaptive(max_edge_len=max_edge, max_n_passes=10)
    P = np.asarray(sub.points)
    return P[keep_pts(P)]


def build_cache():
    sc, arm = pa.build_scene()
    d = pa.Director(sc, arm)
    st = {}
    d.installed(st, 0.0)
    builders = {"gripper": pa.gripper_mesh, "mount": pa.mount_mesh, "pi": pa.pi_mesh,
                "plug_new": lambda: pa.wp_colours(A.usb_c_plug(), {"shell": "#c9c9c9", "insulator": "#1d1d1d",
                                                                    "overmould": "#2d2d33"})}

    def world(name):
        M, _ = st.get(name, (None, 0.0))
        if isinstance(M, pv.PolyData):
            m = M
        else:
            if name in builders:
                src = builders[name]()
            else:
                mp = sc.items[name].actor.mapper
                src = mp.dataset
                if src is None or src.n_points == 0:
                    mp.Update()
                    src = pv.wrap(mp.GetInputDataObject(0, 0))
            m = pv.PolyData(src.points.copy(), src.faces.copy())
            m = m.transform(M, inplace=False) if M is not None else m
        assert m.n_points > 0, name
        return m

    fixed = ["board", "header", "socket", "shrink", "wago_VIN", "wago_GND", "wago_VOUT",
             "lead_vin", "lead_gnd", "lead_vout", "usb_red", "usb_black", "pair_red", "pair_black", "ties"]
    keep_fix = lambda P: (lambda s, r, _: (s > -2) & (s < 80) & (r < 70))(*scr(P))
    fp, fl = [], []
    for n in fixed:
        P = dense(world(n), keep_fix, 0.8)
        fp.append(P)
        fl += [n] * len(P)
    keep_rot = lambda P: (lambda s, r, _: (s > 0) & (s < 80) & (r < 80))(*scr(P))
    rp, rl = [], []
    for n in ["flange", "gripper", "mount", "pi", "plug_new"]:
        P = dense(world(n), keep_rot, 1.0)
        rp.append(P)
        rl += [n] * len(P)
    comps = A.arm_components()
    near5 = lambda P: np.linalg.norm(P - J5P, axis=1) < 120
    sp, sl = [], []
    for c in ("c5", "c4"):
        P = dense(comps[c], near5, 1.5)
        sp.append(P)
        sl += [c] * len(P)
    L5 = np.vstack([dense(comps[c], near5, 1.5) for c in ("c6", "c7")])
    keep_all = lambda P: np.linalg.norm(P - J5P, axis=1) < 260
    pp = np.vstack([dense(world(n), keep_all, 2.5) for n in ["gripper", "mount", "pi", "plug_new"]])
    route = d.p.route
    curve = pa.spline(d.p.pair_arm()[0], 3000)
    ctree = {c: dense(comps[c], lambda P: np.ones(len(P), bool), 4.0) for c in ("c3", "c4", "c5", "c6")}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    np.savez(CACHE, FIXP=np.vstack(fp), fix_lab=np.array(fl), ROTP=np.vstack(rp), rot_lab=np.array(rl),
             STP=np.vstack(sp), stat_lab=np.array(sl), L5=L5, PP=pp, route=route, curve=curve,
             ties=np.array(pa.ROUTE_TIES), **{f"comp_{c}": v for c, v in ctree.items()})


def sweeps(Z, out):
    FIXP, fix_lab, ROTP, rot_lab = Z["FIXP"], Z["fix_lab"], Z["ROTP"], Z["rot_lab"]
    s, r, _ = scr(FIXP)
    s2, r2, _ = scr(ROTP)
    bands = []
    for lo in range(0, 80, 5):
        m, mf = (s2 >= lo) & (s2 < lo + 5), (s >= lo) & (s < lo + 5)
        bands.append({"s_mm": [lo, lo + 5],
                      "turning_min_r": round(float(r2[m].min()), 1) if m.any() else None,
                      "turning_part": str(rot_lab[m][np.argmin(r2[m])]) if m.any() else None,
                      "new_parts_max_r": round(float(r[mf].max()), 1) if mf.any() else None,
                      "new_part": str(fix_lab[mf][np.argmax(r[mf])]) if mf.any() else None})
    tree = cKDTree(FIXP)
    cand_m = r2 < float(r.max()) + 15
    cand, cand_l = ROTP[cand_m], rot_lab[cand_m]
    res = []
    for th in range(-120, 121, 2):
        M = pa.about(F, D6, th)
        dd, ii = tree.query(cand @ M[:3, :3].T + M[:3, 3], distance_upper_bound=40)
        k = int(np.argmin(dd))
        res.append({"j6_deg": th, "mm": round(float(dd[k]), 1), "turning": str(cand_l[k]),
                    "fixed": str(fix_lab[ii[k]]) if np.isfinite(dd[k]) else None})
    out["j6"] = {"bands_by_distance_behind_flange": bands, "closest": min(res, key=lambda z: z["mm"]),
                 "every_20_deg": [z for z in res if z["j6_deg"] % 20 == 0]}
    log("J6 closest", out["j6"]["closest"])

    STP, stat_lab, L5, PP = Z["STP"], Z["stat_lab"], Z["L5"], Z["PP"]
    stree = cKDTree(STP)
    newm = ~np.isin(fix_lab, ["pair_red", "pair_black", "ties"])
    newp, newl = FIXP[newm][::2], fix_lab[newm][::2]
    j5 = []
    for th in np.arange(-69.9, 70.0, 2.0):
        M = pa.about(J5P, EX, th)
        R, t = M[:3, :3], M[:3, 3]
        dn, inn = stree.query(newp @ R.T + t, distance_upper_bound=60)
        dp, _ = stree.query(PP @ R.T + t, distance_upper_bound=60)
        kn = int(np.argmin(dn))
        j5.append({"j5_deg": round(float(th), 1), "new_parts_mm": round(float(dn[kn]), 1), "part": str(newl[kn]),
                   "link": str(stat_lab[inn[kn]]) if np.isfinite(dn[kn]) else None,
                   "pi_mount_gripper_mm": round(float(dp.min()), 1) if np.isfinite(dp.min()) else "over 60"})
    out["j5"] = {"closest_new_part": min(j5, key=lambda z: z["new_parts_mm"]), "sweep": j5}
    log("J5 closest", out["j5"]["closest_new_part"])

    route, curve, ties = Z["route"], Z["curve"], Z["ties"]
    trees = {c: cKDTree(Z[f"comp_{c}"]) for c in ("c3", "c4", "c5", "c6")}
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(curve, axis=0), axis=1))])
    tl = []
    for i in ties:
        p = route[i]
        near = {c: float(trees[c].query(p)[0]) for c in trees}
        k = int(np.argmin(np.linalg.norm(curve - p, axis=1)))
        sv, rv, pv_ = (float(v[0]) for v in scr(p[None]))
        tl.append({"route_point": int(i), "nearest_component": min(near, key=near.get),
                   "gap_mm": round(min(near.values()), 1), "s": round(sv, 1), "r": round(rv, 1),
                   "phi": round(pv_, 1), "along_pair_mm": round(float(cum[k]), 1)})
    out["pair_ties"] = tl


class SD:
    """Signed distance to a mesh, batch-evaluated, for a body that moves by M."""
    def __init__(self, mesh):
        m = tri_only(mesh).compute_normals(auto_orient_normals=True)
        self.f = vtk.vtkImplicitPolyDataDistance()
        self.f.SetInput(m)
        self.M = np.eye(4)

    def _val(self, Q):
        o = vtk.vtkDoubleArray()
        self.f.FunctionValue(numpy_to_vtk(np.ascontiguousarray(Q), deep=1), o)
        return vtk_to_numpy(o).copy()

    def eval(self, P, h=0.15):
        Mi = np.linalg.inv(self.M)
        Q = P @ Mi[:3, :3].T + Mi[:3, 3]
        v = self._val(Q)
        g = np.zeros_like(Q)
        for k in range(3):
            e = np.zeros(3)
            e[k] = h
            g[:, k] = (self._val(Q + e) - self._val(Q - e)) / (2 * h)
        g = g @ self.M[:3, :3].T
        g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
        return v, g


class Cyls:
    """A link as a union of capped cylinders (exact signed distance), moving by M. Used for the pair across J4
    and J5 because the STEP's link 4 mesh has open edges, and signed distance to it flips sign ~12 mm out."""
    def __init__(self, cyls):
        self.cyls = cyls              # (point on axis, unit axis, radius, t_lo, t_hi), t along the axis from the point
        self.M = np.eye(4)

    def _val(self, Q):
        best = np.full(len(Q), np.inf)
        for C, a, R, t0, t1 in self.cyls:
            w = Q - C
            t = w @ a
            rr = np.linalg.norm(w - t[:, None] * a, axis=1)
            qx, qy = rr - R, np.abs(t - 0.5 * (t0 + t1)) - 0.5 * (t1 - t0)
            d = np.minimum(np.maximum(qx, qy), 0) + np.hypot(np.maximum(qx, 0), np.maximum(qy, 0))
            best = np.minimum(best, d)
        return best

    def eval(self, P, h=0.05):
        Mi = np.linalg.inv(self.M)
        Q = P @ Mi[:3, :3].T + Mi[:3, 3]
        v = self._val(Q)
        g = np.zeros_like(Q)
        for k in range(3):
            e = np.zeros(3)
            e[k] = h
            g[:, k] = (self._val(Q + e) - self._val(Q - e)) / (2 * h)
        g = g @ self.M[:3, :3].T
        g /= np.maximum(np.linalg.norm(g, axis=1, keepdims=True), 1e-9)
        return v, g


def resample(P, n):
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    c = np.concatenate([[0], np.cumsum(seg)])
    t = np.linspace(0, c[-1], n)
    return np.stack([np.interp(t, c, P[:, k]) for k in range(3)], 1)


def length(P):
    return float(np.linalg.norm(np.diff(P, axis=0), axis=1).sum())


def relax(P, bodies, clr, iters, step=0.5):
    """Shorten the band (each point toward its neighbours' midpoint), pushing it out of every body."""
    P = P.copy()
    for _ in range(iters):
        mid = 0.5 * (P[:-2] + P[2:])
        dl = mid - P[1:-1]
        n = np.linalg.norm(dl, axis=1, keepdims=True)
        P[1:-1] += np.where(n > step, dl * step / np.maximum(n, 1e-9), dl)
        for _ in range(3):
            inner = P[1:-1]
            pushed = False
            for b in bodies:
                v, g = b.eval(inner)
                bad = v < clr
                if bad.any():
                    inner[bad] += (clr - v[bad])[:, None] * g[bad]
                    pushed = True
            P[1:-1] = inner
            if not pushed:
                break
        P = resample(P, len(P))
    return P


def pair_j4_j5(Z, out):
    comps = A.arm_components()
    route, curve = Z["route"], Z["curve"]
    A_, B0 = route[12], route[14]          # last tie on link 3, first on link 5
    ka = int(np.argmin(np.linalg.norm(curve - A_, axis=1)))
    kb = int(np.argmin(np.linalg.norm(curve - B0, axis=1)))
    # the joint housings, fitted to the STEP (radius 28.5 tubes about J4/J6's axis, cross-cylinders on J5's)
    bodies = [Cyls([(F, D6, 28.5, 138.5, 380.0)]),                                  # link 3 (c4)
              Cyls([(F, D6, 28.5, 81.0, 137.5), (J5P, EX, 28.5, -29.0, 28.0)]),     # link 4 (c5)
              Cyls([(F, D6, 28.5, 11.5, 115.6), (J5P, EX, 30.0, -26.2, 29.4)])]     # link 5 (c6)
    link_of = [0, 1, 2]

    def min_clear(P):
        return min(float(b.eval(P[1:-1])[0].min()) for b in bodies)

    def link_Ms(t4, t5):
        M4 = pa.about(F, D6, t4)
        return [np.eye(4), M4, M4 @ pa.about(J5P, EX, t5)]

    def set_pose(t4, t5):
        for b, l in zip(bodies, link_of):
            b.M = link_Ms(t4, t5)[l]

    def owner(P):
        vals = np.stack([b.eval(P)[0] for b in bodies], 1)
        return np.array([link_of[k] for k in np.argmin(vals, 1)])

    def follow(P, own, Mo, Mn):
        Q = P.copy()
        for l in range(3):
            m = own == l
            if m.any():
                Dm = Mn[l] @ np.linalg.inv(Mo[l])
                Q[m] = P[m] @ Dm[:3, :3].T + Dm[:3, 3]
        return Q

    def walk(P, own, Ms, target, steps):
        (t4a, t5a), (t4b, t5b) = Ms[1], target
        for u in np.linspace(0, 1, steps + 1)[1:]:
            t4, t5 = t4a + u * (t4b - t4a), t5a + u * (t5b - t5a)
            nM = link_Ms(t4, t5)
            P = follow(P, own, Ms[0], nM)
            set_pose(t4, t5)
            P[0], P[-1] = A_, (nM[2] @ np.append(B0, 1))[:3]
            P = relax(P, bodies, 2.0, 40)
            own = owner(P)
            Ms = (nM, (t4, t5))
        return P, own, Ms

    # start the band on the arm-surface route through route point 13, not the model's drawn loop, so the
    # taut length doesn't depend on how much slack the animation shows
    surf = pa.spline(list(route[10:16]), 800)
    sa = int(np.argmin(np.linalg.norm(surf - A_, axis=1)))
    sb = int(np.argmin(np.linalg.norm(surf - B0, axis=1)))
    P0 = relax(resample(surf[sa:sb + 1], 36), bodies, 2.0, 1500)
    P0b = relax(resample(curve[ka:kb + 1], 36), bodies, 2.0, 3000)
    res = {"model_length_between_ties_mm": round(length(curve[ka:kb + 1]), 1),
           "taut_at_zero_mm": round(length(P0), 1),
           "taut_at_zero_from_the_drawn_loop_mm": round(length(P0b), 1)}
    log("pair: model", res["model_length_between_ties_mm"], "taut at zero", res["taut_at_zero_mm"])
    own0 = owner(P0)
    start = (link_Ms(0, 0), (0.0, 0.0))
    grid = []
    for t4 in (-100, -50, 0, 50, 100):
        set_pose(0, 0)
        P, own, Ms = walk(P0.copy(), own0.copy(), start, (t4, 0.0), max(1, abs(t4) // 2))
        base = (P.copy(), own.copy(), Ms)
        for t5 in (-69.9, -35.0, 0.0, 35.0, 69.9):
            P, own, Ms = walk(base[0].copy(), base[1].copy(), base[2], (t4, t5), max(1, int(abs(t5) // 2)))
            set_pose(t4, t5)
            Pf = relax(P, bodies, 2.0, 1500)
            grid.append({"j4_deg": t4, "j5_deg": t5, "taut_mm": round(length(Pf), 1),
                         "band_clearance_mm": round(min_clear(Pf), 2)})
            log("pair J4", t4, "J5", t5, grid[-1]["taut_mm"])
    res["grid"] = grid
    res["longest"] = max(grid, key=lambda g: g["taut_mm"])
    res["note"] = ("Obstacles: the J4/J5 housings as capped cylinders fitted to the STEP (see Cyls). The band "
                   "keeps 2 mm off them, about a 3.4 mm pair's half-width. Joint signs are this script's "
                   "(right-handed about +D6 for J4, +x for J5), not the controller's.")
    out["pair_j4_j5"] = res


def main():
    if not CACHE.exists():
        build_cache()
        log("cached")
    Z = np.load(CACHE)
    out = {"made_by": "cad/power_clearance.py",
           "limits_deg": {"J4": 100, "J5": 69.9, "J6": 120, "source": "agilexrobotics/piper_ros piper_description.urdf"}}
    sweeps(Z, out)
    OUT.write_text(json.dumps(out, indent=1))
    pair_j4_j5(Z, out)
    OUT.write_text(json.dumps(out, indent=1))
    log("wrote", OUT)


if __name__ == "__main__":
    main()
