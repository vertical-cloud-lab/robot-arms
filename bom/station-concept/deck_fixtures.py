#!/usr/bin/env python3
"""Printed fixtures that hold every part of full_assembly.py's build by its shape, not by friction (#94).

deck_physics.py found that, as full_assembly.py planned it, the back bracket and the Base hang in the air until their
pins go in, and every part waiting on the deck lies on a flat slab, held there by friction or not at all. This makes
the fixtures that fix that, from the plan itself:

- Nests. Each part waiting on the deck lies in a nest whose floor is the part's own underside, seen from below,
  0.4 mm under it and 0.5 mm clear sideways, with walls 6 mm higher than the floor next to them. So the part can only
  leave straight up, the way the arm takes it. Wherever the hand (fingers, palm and camera mount) comes low over a
  nest in any frame of the plan, the nest is cut 1.5 mm below it: those are the finger slots.
- The auger station: the same for the tap collar, the solenoid, its strap and the auger at once. Each part's path
  in is cut out of the floor, so each slides in over a floor shaped to it. The collar goes in first, so the auger
  slides in through it and lies on its 44T gear, the collar's bore and the tube in front of the collar.
- The stand jig, in the well under the doser: a sole plate; a socket 60 mm deep round each leg's foot, snug (0.3 mm
  a side); and posts whose tops are shaped to the parts' undersides: under both ends of the back bracket's rails and
  under the Base's two front corners. Each post top has a peg up into a hole that no pin uses, so the bracket and
  the Base rest as they will sit, held from sliding, until their pins go in.

Every other part that passes over a fixture (along its path in, from the plan) clears it by the same 0.4 / 0.5 mm.
Each fixture is a height map (deck_physics.py simulates it as a MuJoCo hfield) and a watertight mesh, built from
boxes of 0.5 mm cells; full_assembly.py draws the meshes and checks the arm and the parts against them.

    python deck_fixtures.py             # after full_assembly.py's plan: /tmp/full-assembly/fixtures.pkl and
                                        # fixtures/*.stl, full-assembly/fixtures/index.json
    python deck_fixtures.py --figure    # full-assembly/fixtures.png
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import pickle
import sys
import time

import numpy as np
from scipy import ndimage

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
import trimesh  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import animate_station as st  # noqa: E402
import full_assembly as fa  # noqa: E402

OUT = HERE / "full-assembly" / "fixtures"
CACHE = fa.FA / "fixtures.pkl"
STL = fa.FA / "fixtures"
RES = 0.5            # mm: a cell of the height map
FINE = 0.25          # mm: undersides are sampled twice as fine, so a cell's flat top clears the part over its area
CLEAR_SIDE = 0.5     # mm the fixture stands off a part sideways (printed on printed)
CLEAR_DOWN = 0.4     # mm the floor stands below a part
WALL = 5.0           # mm: wall round a nest
WALL_UP = 6.0        # mm the wall rises above the floor next to it
FINGER_CLEAR = 1.5   # mm below the hand, anywhere it passes
MIN_FLOOR = 1.2      # mm: thinnest floor; where a cut needs less, the fixture is cut through
PEG_UP = 4.0         # mm a stand post's peg (or edge wall) rises above its pad
SOCKET = (0.3, 6.0, 60.0)   # leg sockets: clearance a side, wall, depth above the foot (mm)
SOLE = 6.0           # mm: the jig's sole plate


# ----------------------------------------------------------------------------- geometry
def frame_T(F) -> np.ndarray:
    """World (m) to a fixture frame F = (O, R), in mm."""
    O, R = np.asarray(F[0], float), np.asarray(F[1], float)
    T = np.eye(4)
    T[:3, :3] = 1000.0 * R.T
    T[:3, 3] = -1000.0 * R.T @ O
    return T


def units_in(units: list[str], pose, F) -> trimesh.Trimesh:
    """The units' meshes (level mm) at a world pose, in fixture frame F (mm)."""
    O, R = pose
    P = np.eye(4)
    P[:3, :3], P[:3, 3] = R, np.asarray(O)
    T = frame_T(F) @ P @ np.diag([0.001, 0.001, 0.001, 1.0])
    ms = []
    for u in units:
        for n in fa.UNITS[u][0]:
            m = trimesh.load(fa.PARTS / f"{n}.stl", force="mesh")
            m.apply_transform(T)
            ms.append(m)
    return trimesh.util.concatenate(ms)


def lower_envelope(mesh: trimesh.Trimesh, X: np.ndarray, Y: np.ndarray) -> np.ndarray:
    """The lowest z (mm) of the mesh over each (X, Y), +inf where nothing is above."""
    Z = np.full(X.size, np.inf)
    b = mesh.bounds
    sel = (X.ravel() >= b[0, 0] - 1e-6) & (X.ravel() <= b[1, 0] + 1e-6) & (Y.ravel() >= b[0, 1] - 1e-6) & \
          (Y.ravel() <= b[1, 1] + 1e-6)
    if not sel.any():
        return Z.reshape(X.shape)
    o = np.c_[X.ravel()[sel], Y.ravel()[sel], np.full(int(sel.sum()), b[0, 2] - 10.0)]
    loc, ray, _ = mesh.ray.intersects_location(o, np.tile([0, 0, 1.0], (len(o), 1)), multiple_hits=False)
    z = np.full(len(o), np.inf)
    z[ray] = loc[:, 2]
    Z[np.flatnonzero(sel)] = z
    return Z.reshape(X.shape)


def disk(r_mm: float, res: float) -> np.ndarray:
    k = int(math.ceil(r_mm / res))
    yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
    return (xx * xx + yy * yy) * res ** 2 <= r_mm * r_mm + 1e-9


class Grid:
    """A height map's cells (RES) over x0..x1, y0..y1 of a fixture frame, and the samples twice as fine."""

    def __init__(self, x0: float, y0: float, x1: float, y1: float):
        self.x0, self.y0, self.res = float(x0), float(y0), RES
        self.nx, self.ny = int(math.ceil((x1 - x0) / RES)) + 1, int(math.ceil((y1 - y0) / RES)) + 1
        self.X, self.Y = np.meshgrid(x0 + np.arange(self.nx) * RES, y0 + np.arange(self.ny) * RES)
        self.fnx, self.fny = 2 * self.nx - 1, 2 * self.ny - 1      # fine sample 2i is cell i

    def swept(self, mesh: trimesh.Trimesh, path=((0, 0, 0),)) -> np.ndarray:
        """The lowest z (mm) the mesh comes to over each fine sample while it moves along `path` (offsets, mm, from
        where it is), sampled every FINE / 2."""
        Pth = np.array(path, float).reshape(-1, 3)
        lo, hi = np.minimum(Pth.min(0), 0.0), np.maximum(Pth.max(0), 0.0)
        mx0, mx1 = int(math.ceil(hi[0] / FINE)) + 1, int(math.ceil(-lo[0] / FINE)) + 1
        my0, my1 = int(math.ceil(hi[1] / FINE)) + 1, int(math.ceil(-lo[1] / FINE)) + 1
        xs = self.x0 + np.arange(-mx0, self.fnx + mx1) * FINE
        ys = self.y0 + np.arange(-my0, self.fny + my1) * FINE
        E = lower_envelope(mesh, *np.meshgrid(xs, ys))
        samples = [Pth[0]]
        for a, b in zip(Pth[:-1], Pth[1:]):
            n = max(2, int(math.ceil(np.linalg.norm((b - a)[:2]) / (FINE / 2))) + 1)
            samples += [a + (b - a) * s for s in np.linspace(0, 1, n)]
        out = np.full((self.fny, self.fnx), np.inf)
        for o in samples:
            i, j = int(round(o[0] / FINE)), int(round(o[1] / FINE))
            out = np.minimum(out, E[my0 - j:my0 - j + self.fny, mx0 - i:mx0 - i + self.fnx] + o[2])
        return out

    def floor(self, env_fine: np.ndarray, side: float = CLEAR_SIDE, down: float = CLEAR_DOWN) -> np.ndarray:
        """Per cell, the highest flat top that stays `side` clear sideways and `down` below the envelope over the
        whole cell; +inf where nothing is near."""
        big = np.where(np.isfinite(env_fine), env_fine, 1e9)
        f = ndimage.minimum_filter(big, footprint=disk(side, FINE), mode="constant", cval=1e9)
        f = ndimage.minimum_filter(f, size=3, mode="constant", cval=1e9)[::2, ::2]
        return np.where(f < 1e8, f - down, np.inf)


# ----------------------------------------------------------------------------- the hand
class HandSweep:
    """The lowest point of the hand (fingers, palm, camera mount) over each cell, across the plan's frames."""

    def __init__(self, frames: list[dict]):
        md = st.fetch_assets()
        mount = json.loads((md / "assets" / "mount_parts.json").read_text())
        self.m = fa.arm_model(md, mount)
        self.d = mujoco.MjData(self.m)
        self.geoms = []
        for gi in range(self.m.ngeom):
            b = self.m.body(self.m.geom_bodyid[gi]).name
            if self.m.geom_type[gi] != mujoco.mjtGeom.mjGEOM_MESH or self.m.geom_group[gi] == 3:
                continue
            if b in ("link5", "link6", "link7", "link8") or b.startswith("mount"):
                mid = self.m.geom_dataid[gi]
                v = self.m.mesh_vert[self.m.mesh_vertadr[mid]:self.m.mesh_vertadr[mid] + self.m.mesh_vertnum[mid]]
                f = self.m.mesh_face[self.m.mesh_faceadr[mid]:self.m.mesh_faceadr[mid] + self.m.mesh_facenum[mid]]
                v, f = v.astype(float), f.astype(np.int64)
                if len(f) > 3000:          # cut to 3,000 faces (well inside the 1.5 mm slots): one BVH a frame
                    import fast_simplification
                    v, f = fast_simplification.simplify(v, f, target_reduction=1 - 3000 / len(f))
                self.geoms.append((gi, v.copy(), f.copy()))
        self.j7, self.j8 = self.m.joint("joint7").id, self.m.joint("joint8").id
        self.frames = frames
        t0 = time.time()
        self.box = np.array([self._verts(fr)[1] for fr in frames])          # world AABB per frame (m)
        print(f"  hand bounds over {len(frames)} frames in {time.time() - t0:.0f} s", flush=True)

    def _verts(self, fr: dict):
        self.d.qpos[:6] = fr["q"]
        self.d.qpos[self.m.jnt_qposadr[self.j7]], self.d.qpos[self.m.jnt_qposadr[self.j8]] = fr["w"] / 2, -fr["w"] / 2
        mujoco.mj_kinematics(self.m, self.d)
        vs = [self.d.geom_xpos[gi] + v @ self.d.geom_xmat[gi].reshape(3, 3).T for gi, v, _ in self.geoms]
        V = np.vstack(vs)
        return vs, np.r_[V.min(0), V.max(0)]

    def lowest(self, g: Grid, F, top_mm: float) -> np.ndarray:
        """Over g's cells (fixture frame F), the hand's lowest z (mm) in any frame where it comes below top_mm."""
        T = frame_T(F)
        Ti = np.linalg.inv(T)
        # the fixture's box in world, to pick the frames that matter
        cx = [g.x0, g.x0 + (g.nx - 1) * RES]
        cy = [g.y0, g.y0 + (g.ny - 1) * RES]
        C = np.array([[x, y, z, 1.0] for x in cx for y in cy for z in (-400.0, top_mm)]) @ Ti.T
        lo, hi = C[:, :3].min(0) - 0.002, C[:, :3].max(0) + 0.002
        B = self.box
        near = np.flatnonzero((B[:, 3] > lo[0]) & (B[:, 0] < hi[0]) & (B[:, 4] > lo[1]) & (B[:, 1] < hi[1])
                              & (B[:, 2] < hi[2]))
        low = np.full(g.X.shape, np.inf)
        for i in near:
            vs, _ = self._verts(self.frames[i])
            ms = [trimesh.Trimesh(v, f, process=False) for v, (_, _, f) in zip(vs, self.geoms)]
            h = trimesh.util.concatenate(ms)
            h.apply_transform(T)
            if h.bounds[0, 2] > top_mm:
                continue
            low = np.minimum(low, lower_envelope(h, g.X, g.Y))
        return low


# ----------------------------------------------------------------------------- height maps
def finish(H: np.ndarray, fp: np.ndarray, g: Grid, base: float, cuts: list[np.ndarray], hand: np.ndarray | None,
           **info) -> dict:
    """Cut a height map by everything that passes (part sweeps clear by CLEAR_*, the hand by FINGER_CLEAR), keep
    floors MIN_FLOOR thick or cut them through, and pack it."""
    H = np.where(fp, H, base)
    cut_any = np.zeros(H.shape, bool)
    for c in cuts:
        fl = g.floor(c)
        hit = fp & (H > fl)
        cut_any |= hit
        H = np.where(hit, fl, H)
    slot = np.zeros(H.shape, bool)
    if hand is not None:
        hl = ndimage.minimum_filter(np.where(np.isfinite(hand), hand, 1e9), footprint=disk(1.0, RES))
        lim = np.where(hl < 1e8, hl - FINGER_CLEAR, np.inf)
        slot = fp & (H > lim)
        H = np.where(slot, lim, H)
    through = fp & (H < base + MIN_FLOOR)
    fp = fp & ~through
    H = np.where(fp, H, base)
    return {"x0": g.x0, "y0": g.y0, "res": RES, "H": H.astype(np.float32), "base": float(base), "footprint": fp,
            "slot_cells": int(slot.sum()), "cut_cells": int(cut_any.sum()), "through_cells": int(through.sum()),
            **info}


def nest_map(support: np.ndarray, g: Grid) -> tuple[np.ndarray, np.ndarray]:
    """A floor under the support envelope and walls round it: (H, footprint)."""
    floor = g.floor(support)
    inside = np.isfinite(floor)
    dist, idx = ndimage.distance_transform_edt(~inside, return_indices=True)
    ring = ~inside & (dist * RES <= WALL)
    ref = floor[idx[0], idx[1]]
    H = np.where(inside, floor, np.where(ring, ref + WALL_UP, -np.inf))
    return H, inside | ring


def pad_map(support: np.ndarray, g: Grid, rect, ref: float) -> tuple[np.ndarray, np.ndarray]:
    """A post's top over rect (x0, x1, y0, y1): just under the part where it's near ref, and PEG_UP above ref
    where it isn't (into a hole, or past the part's edge), never into the part."""
    fl = g.floor(support)
    H = np.minimum(np.where(np.isfinite(fl), fl, np.inf), ref + PEG_UP)
    x0, x1, y0, y1 = rect
    fp = (g.X >= x0) & (g.X <= x1) & (g.Y >= y0) & (g.Y <= y1)
    return H, fp


def heightmap_mesh(fx: dict, coarse: int = 1) -> trimesh.Trimesh:
    """A watertight mesh (fixture frame, mm) of the height map: one box per run of equal cells in a row."""
    import manifold3d as mf
    H, fp, res, base = fx["H"], fx["footprint"], fx["res"], fx["base"]
    if coarse > 1:                      # for drawing: blocks of cells, at their lowest
        ny, nx = H.shape
        py, px = (-ny) % coarse, (-nx) % coarse
        Hp = np.pad(np.where(fp, H, np.inf), ((0, py), (0, px)), constant_values=np.inf)
        Hc = Hp.reshape(Hp.shape[0] // coarse, coarse, Hp.shape[1] // coarse, coarse).min(axis=(1, 3))
        fp = np.isfinite(Hc)
        H = np.where(fp, Hc, base)
        res = res * coarse
        x0, y0 = fx["x0"] + (coarse - 1) * fx["res"] / 2, fx["y0"] + (coarse - 1) * fx["res"] / 2
    else:
        x0, y0 = fx["x0"], fx["y0"]
    ny, nx = H.shape
    cubes = []
    for j in range(ny):
        i = 0
        while i < nx:
            if not fp[j, i] or H[j, i] - base < 1e-3:
                i += 1
                continue
            k = i
            while k + 1 < nx and fp[j, k + 1] and abs(H[j, k + 1] - H[j, i]) < 0.05:
                k += 1
            a0, a1 = x0 + (i - 0.5) * res, x0 + (k + 0.5) * res
            b0 = y0 + (j - 0.5) * res
            cubes.append(mf.Manifold.cube([a1 - a0, res, float(H[j, i]) - base]).translate([a0, b0, base]))
            i = k + 1
    u = mf.Manifold.batch_boolean(cubes, mf.OpType.Add)
    msh = u.to_mesh()
    return trimesh.Trimesh(msh.vert_properties[:, :3], msh.tri_verts, process=False)


# ----------------------------------------------------------------------------- the deck
def held_near(frames, units: list[str], g: Grid, F, top_mm: float, step=None) -> list:
    """Each pose the plan carries the units through (in hand) while any of them is over g and lower than top_mm in
    frame F: the plan's straight lines are inverse kinematics to 1-3 mm, so the parts drift off their ideal lines."""
    T = frame_T(F)
    x1, y1 = g.x0 + (g.nx - 1) * RES, g.y0 + (g.ny - 1) * RES
    rng = range(*step["frames"]) if step else range(len(frames))
    out, last = [], None
    for i in rng:
        fr = frames[i]
        if units[0] not in fr["held"]:
            continue
        O, R = fr["pose"][units[0]]
        o = T @ np.r_[O, 1.0]
        if last is not None and np.linalg.norm(o[:3] - last) < 0.25:
            continue                                  # moved less than a quarter of a millimetre
        out.append((O, R))
        last = o[:3]
    keep = []
    for O, R in out:
        m = units_in(units, (O, R), F)
        b = m.bounds
        if b[0, 2] < top_mm and b[1, 0] > g.x0 and b[0, 0] < x1 and b[1, 1] > g.y0 and b[0, 1] < y1:
            keep.append(m)
    return keep


def path_cut(meshes: list, g: Grid) -> np.ndarray | None:
    if not meshes:
        return None
    return np.min([g.swept(m) for m in meshes], axis=0)


def load_plan():
    with open(fa.FA / "plan.pkl", "rb") as fh:
        frames = pickle.load(fh)
    with open(fa.FA / "plan_meta.pkl", "rb") as fh:
        meta = pickle.load(fh)
    return frames, meta


WORLD = (np.zeros(3), np.eye(3))


def nests(frames, meta, hs: HandSweep) -> list[dict]:
    """One nest per group of units waiting on the deck, from the first frame's poses."""
    f0 = frames[0]["pose"]
    D = fa.doser_frame()
    out, seen = [], set()
    for s in meta["report"]:
        us = [u for u in s["units"] if u not in seen and u in f0 and np.linalg.norm(f0[u][0] - D[0]) > 1e-6]
        if not us or any(np.linalg.norm(frames[s["frames"][0]]["pose"][u][0] - f0[u][0]) > 1e-6 for u in us):
            continue                     # not waiting on the deck when its step starts (built elsewhere)
        seen.update(us)
        mesh = units_in(us, f0[us[0]], WORLD)
        b = mesh.bounds
        pad = CLEAR_SIDE + WALL + 2.0
        g = Grid(b[0, 0] - pad, b[0, 1] - pad, b[1, 0] + pad, b[1, 1] + pad)
        H, fp = nest_map(g.swept(mesh), g)
        top = float(H[fp].max()) + FINGER_CLEAR + 1.0
        hand = hs.lowest(g, WORLD, top)
        lift = path_cut(held_near(frames, us, g, WORLD, top, s), g)
        fx = finish(H, fp, g, 0.0, [lift] if lift is not None else [], hand, name=f"nest-{len(out) + 1:02d}",
                    kind="nest", units=us, step=s["step"], title=s["title"], frame=(np.zeros(3), np.eye(3)))
        out.append(fx)
        print(f"  {fx['name']} for {' + '.join(us)}: {g.nx} x {g.ny} cells, finger slots {fx['slot_cells']}, "
              f"cut through {fx['through_cells']}", flush=True)
    return out


def station(frames, meta, hs: HandSweep) -> dict:
    """The auger station, in its own frame (the parts' level frame there): every part's floor, each part's path
    in cut out of it."""
    name, O, R = meta["stations"][0]
    F = (np.array(O), np.array(R))
    steps = [s for s in meta["report"] if s.get("where") == "auger"]
    supports, cuts = [], []
    for s in steps:
        mesh = units_in(s["units"], F, F)                # at the station the units sit at its frame
        supports.append(mesh)
        cuts.append((mesh, s["path"]))
    allm = trimesh.util.concatenate(supports)
    b = allm.bounds
    pad = CLEAR_SIDE + WALL + 2.0
    g = Grid(b[0, 0] - pad, b[0, 1] - pad, b[1, 0] + pad, b[1, 1] + pad)
    sup = np.min([g.swept(m) for m in supports], axis=0)
    H, fp = nest_map(sup, g)
    cut = [g.swept(m, p) for m, p in cuts]
    base = -float(F[0][2]) * 1000.0                      # the bench top, in the station's frame
    top = float(H[fp].max()) + FINGER_CLEAR + 1.0
    hand = hs.lowest(g, F, top)
    for s in meta["report"]:                             # everything carried over or into it, as planned
        c = path_cut(held_near(frames, s["units"], g, F, top, s), g)
        if c is not None:
            cut.append(c)
    fx = finish(H, fp, g, base, cut, hand, name="auger-station", kind="station",
                units=[u for s in steps for u in s["units"]], frame=F)
    print(f"  auger station: {g.nx} x {g.ny} cells, finger slots {fx['slot_cells']}, cut by paths "
          f"{fx['cut_cells']}, cut through {fx['through_cells']}", flush=True)
    return fx


# the stand jig: (name, supported units, rect (level mm), the units fixed under it when it matters)
POSTS = [
    ("post-rails-front", "back-bracket", (-53.0, 20.0, -21.0, -13.0)),
    ("post-rails-back", "back-bracket", (-53.0, 20.0, -201.0, -191.0)),
    ("post-base-a", "base", (43.0, 57.0, 106.0, 127.0)),
    ("post-base-b", "base", (-89.0, -76.0, 106.0, 127.0)),
]


def stand_jig(frames, meta, hs: HandSweep) -> dict:
    """The sole plate, the leg sockets and the posts, as one height map in the doser's frame (level mm)."""
    D = fa.doser_frame()
    base = (-fa.WELL_DEPTH - D[0][2]) * 1000.0                          # the well's floor, level frame
    legs = {lg: trimesh.load(fa.PARTS / f"{lg}.stl", force="mesh") for lg in ("leg-1", "leg-2", "leg-3")}
    lb = np.array([m.bounds for m in legs.values()])
    x0 = min(lb[:, 0, 0].min(), min(r[0] for _, _, r in POSTS)) - 12.0
    x1 = max(lb[:, 1, 0].max(), max(r[1] for _, _, r in POSTS)) + 12.0
    y0 = min(lb[:, 0, 1].min(), min(r[2] for _, _, r in POSTS)) - 12.0
    y1 = max(lb[:, 1, 1].max(), max(r[3] for _, _, r in POSTS)) + 12.0
    g = Grid(x0, y0, x1, y1)
    H = np.full(g.X.shape, base + SOLE)
    fp = np.ones(g.X.shape, bool)
    clear, wall, depth = SOCKET
    for lg, m in legs.items():
        env = g.swept(m)
        floor = g.floor(env, side=clear, down=0.0)                  # the foot stands on the floor
        inside = np.isfinite(floor)
        dist = ndimage.distance_transform_edt(~inside) * RES
        ring = ~inside & (dist <= wall)
        foot = float(m.bounds[0, 2])
        H = np.where(inside, np.maximum(H, foot), np.where(ring, np.maximum(H, foot + depth), H))
    for nm, unit, rect in POSTS:
        m = units_in([unit], D, D)
        env = g.swept(m)
        x_0, x_1, y_0, y_1 = rect
        sel = (g.X >= x_0) & (g.X <= x_1) & (g.Y >= y_0) & (g.Y <= y_1)
        fl = g.floor(env)
        ref = float(np.nanmin(np.where(sel & np.isfinite(fl), fl, np.nan)))
        top, pfp = pad_map(env, g, rect, ref)
        H = np.where(pfp, np.maximum(H, top), H)
    # everything placed in the doser, along its path in, and the hand
    cuts = []
    top = float(H.max()) + FINGER_CLEAR + 1.0
    for s in meta["report"]:
        if s.get("where") == "doser":
            cuts.append(g.swept(units_in(s["units"], D, D), s["path"]))
        c = path_cut(held_near(frames, s["units"], g, D, top, s), g)
        if c is not None:
            cuts.append(c)
    hand = hs.lowest(g, D, top)
    fx = finish(H, fp, g, base, cuts, hand, name="stand-jig", kind="jig", units=["leg-1", "leg-2", "leg-3"],
                frame=D, posts=[(n, u, list(r)) for n, u, r in POSTS])
    print(f"  stand jig: {g.nx} x {g.ny} cells, cut by paths {fx['cut_cells']}, finger slots {fx['slot_cells']}",
          flush=True)
    return fx


def outline(mesh: trimesh.Trimesh):
    """The mesh's outline seen from above (shapely), in its frame's x, y."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    polys = [Polygon(t[:, :2]) for t in mesh.triangles]
    return unary_union([q.buffer(0.01) for q in polys if q.area > 1e-6])


def _draw_outline(ax, geom, **kw):
    gs = getattr(geom, "geoms", [geom])
    for g in gs:
        if g.is_empty:
            continue
        x, y = g.exterior.xy
        ax.plot(x, y, **kw)


def figure(fixtures: list[dict], frames, meta) -> pathlib.Path:
    """fixtures.png: the deck from above, the auger station, and the stand jig, each fixture's height shaded."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(18, 7.6))
    gs = fig.add_gridspec(1, 3, width_ratios=[1.25, 0.75, 1.0])
    axd, axs, axj = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]), fig.add_subplot(gs[2])
    cm = plt.get_cmap("viridis")

    def world_xy(fx):
        H = fx["H"]
        ny, nx = H.shape
        X = fx["x0"] + np.arange(nx) * fx["res"]
        Y = fx["y0"] + np.arange(ny) * fx["res"]
        Xg, Yg = np.meshgrid(X, Y)
        O, R = fx["frame"]
        P = np.einsum("ij,jkl->ikl", np.asarray(R)[:2, :2], np.stack([Xg, Yg])) + np.asarray(O)[:2, None, None] * 1000
        return P[0], P[1]

    # the deck from above (world mm)
    bx0, bx1, by0, by1 = (np.array(fa.BENCH) * 1000)
    axd.add_patch(plt.Rectangle((bx0, by0), bx1 - bx0, by1 - by0, fc="#efe7da", ec="0.6"))
    wx0, wx1, wy0, wy1 = (np.array(fa.level_rect(*fa.WELL)) * 1000)
    axd.add_patch(plt.Rectangle((wx0, wy0), wx1 - wx0, wy1 - wy0, fc="0.35", ec="0.2"))
    axd.add_patch(plt.Circle((0, 0), 60, fc="0.75", ec="0.4"))
    axd.text(0, 0, "arm", ha="center", va="center", fontsize=9)
    for fx in fixtures:
        X, Y = world_xy(fx)
        Hm = np.where(fx["footprint"], fx["H"] - fx["base"], np.nan)
        if fx["kind"] == "jig":
            axd.pcolormesh(X, Y, np.where(fx["footprint"] & (Hm > 7), 1.0, np.nan), cmap="Blues", vmin=0, vmax=1.5,
                           shading="nearest", rasterized=True)
            continue
        im = axd.pcolormesh(X, Y, Hm, cmap=cm, vmin=0, vmax=40, shading="nearest", rasterized=True)
        c = np.array([np.nanmean(X[fx["footprint"]]), np.nanmean(Y[fx["footprint"]])])
        label = "auger station" if fx["kind"] == "station" else fx["name"].replace("nest-", "")
        axd.text(*c, label, fontsize=7 if fx["kind"] == "nest" else 9, ha="center", va="center", color="w",
                 fontweight="bold")
    axd.set_aspect("equal")
    axd.set_xlim(bx0, bx1)
    axd.set_ylim(by0, by1)
    axd.set_title("The deck from above (world mm): 31 nests, the auger station,\nthe stand jig in the well (blue)",
                  fontsize=11)
    fig.colorbar(im, ax=axd, fraction=0.035, label="height above the bench (mm)")

    # the auger station, in its own frame, with the parts' outlines
    stn = next(fx for fx in fixtures if fx["kind"] == "station")
    ny, nx = stn["H"].shape
    ext = [stn["x0"] - RES / 2, stn["x0"] + (nx - 0.5) * RES, stn["y0"] - RES / 2, stn["y0"] + (ny - 0.5) * RES]
    Hm = np.where(stn["footprint"], stn["H"] - stn["base"], np.nan)
    im2 = axs.imshow(Hm, origin="lower", extent=ext, cmap=cm, vmin=0, vmax=50)
    cols = {"collar": "#ff7f0e", "solenoid": "#d62728", "strap": "#9467bd", "auger": "w"}
    for u, c in cols.items():
        _draw_outline(axs, outline(units_in([u], stn["frame"], stn["frame"])), color=c, lw=1.2, label=u)
    a0 = units_in(["auger"], stn["frame"], stn["frame"])
    a0.apply_translation([0, -95.0, 0])
    _draw_outline(axs, outline(a0), color="w", lw=0.8, ls="--")
    axs.annotate("", xy=(-16, -40), xytext=(-16, -120), arrowprops=dict(arrowstyle="->", color="w", lw=1.5))
    axs.text(-87, -60, "the auger slides in\nthrough the collar", color="k", fontsize=8)
    axs.legend(loc="upper left", fontsize=7, facecolor="0.3", labelcolor="w")
    axs.set_title("Auger station (its own frame, mm):\nthe tapper first, then the auger slid in", fontsize=11)
    fig.colorbar(im2, ax=axs, fraction=0.06, label="height above the bench (mm)")
    axs.set_ylim(ext[2], ext[3])

    # the stand jig (the doser's level frame)
    jig = next(fx for fx in fixtures if fx["kind"] == "jig")
    ny, nx = jig["H"].shape
    ext = [jig["x0"] - RES / 2, jig["x0"] + (nx - 0.5) * RES, jig["y0"] - RES / 2, jig["y0"] + (ny - 0.5) * RES]
    im3 = axj.imshow(jig["H"], origin="lower", extent=ext, cmap="cividis")
    D = fa.doser_frame()
    for u, c in (("leg-1", "#8c564b"), ("leg-2", "#8c564b"), ("leg-3", "#8c564b"), ("back-bracket", "#ff7f0e"),
                 ("base", "#d62728")):
        _draw_outline(axj, outline(units_in([u], D, D)), color=c, lw=1.0)
    for name, _, (x0, x1, y0, y1) in POSTS:
        axj.text((x0 + x1) / 2, y1 + 3, name.replace("post-", ""), fontsize=7, ha="center", color="w")
    axj.set_title("Stand jig (doser's level frame, mm): leg sockets 60 mm deep, posts\nunder the rails (orange) "
                  "and the Base (red), pegs into unused holes", fontsize=11)
    fig.colorbar(im3, ax=axj, fraction=0.05, label="top (level mm; the bench top is -5.8)")
    fig.tight_layout()
    out = HERE / "full-assembly" / "fixtures.png"
    fig.savefig(out, dpi=110)
    return out


def main() -> None:
    if "--figure" in sys.argv:
        frames, meta = load_plan()
        with open(CACHE, "rb") as fh:
            print(figure(pickle.load(fh), frames, meta))
        return
    frames, meta = load_plan()
    t0 = time.time()
    hs = HandSweep(frames)
    fixtures = [stand_jig(frames, meta, hs), station(frames, meta, hs)] + nests(frames, meta, hs)
    STL.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for fx in fixtures:
        msh = heightmap_mesh(fx)
        msh.export(STL / f"{fx['name']}.stl")
        heightmap_mesh(fx, coarse=2).export(STL / f"{fx['name']}-draw.stl")
        vol = float(msh.volume) / 1000.0
        index.append({"name": fx["name"], "kind": fx["kind"], "units": fx["units"],
                      "size_mm": np.round(msh.extents, 1).tolist(), "volume_cm3": round(vol, 1),
                      "watertight": bool(msh.is_watertight), "finger_slot_cells": fx["slot_cells"],
                      "cut_by_paths_cells": fx["cut_cells"], "cut_through_cells": fx["through_cells"],
                      "frame": {"origin_m": np.round(fx["frame"][0], 5).tolist(),
                                "yaw_deg": round(math.degrees(math.atan2(fx["frame"][1][1][0], fx["frame"][1][0][0])), 2)}})
        print(f"  {fx['name']}: {msh.extents.round(1)} mm, {vol:.1f} cm3, watertight {msh.is_watertight}", flush=True)
    with open(CACHE, "wb") as fh:
        pickle.dump(fixtures, fh)
    (OUT / "index.json").write_text(json.dumps({"clearances_mm": {"side": CLEAR_SIDE, "down": CLEAR_DOWN,
                                                                  "finger": FINGER_CLEAR, "leg_socket": SOCKET[0]},
                                                "cell_mm": RES, "fixtures": index}, indent=1))
    print(f"{len(fixtures)} fixtures in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
