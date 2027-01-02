#!/usr/bin/env python3
"""What keeps each part where the arm left it? The full build's resting states in MuJoCo, with real contacts (#94).

full_assembly.py is kinematic: every part is drawn where the plan puts it, so nothing in it shows whether a part the
arm lets go of, or a part waiting on the deck, would stay there. This script makes each of those parts a free body
(its own mesh cut into convex pieces by CoACD, with the printed or bought part's mass) and lets gravity act on it,
with everything it rests on or against as fixed bodies. Each state runs four ways:

  level, friction 0.35        printed PLA or PETG on PLA (0.2 to 0.5)
  level, friction 0.05        next to no friction
  tilted 10 deg, 0.35 / 0.05  four ways round: a 0.17 g push sideways, as a bump or a shaking bench gives

and each free part's largest move is reported. A part that moves level at 0.35 isn't held at all. One that stays
level but slides when tilted at 0.05, and not at 0.35, is held by friction. One that stays when tilted at 0.05 is
held by shape.

    python deck_physics.py --as-planned          # the deck and the stand as full_assembly.py draws them
    python deck_physics.py --fixtures            # with deck_fixtures.py's jig, nests and auger station
    python deck_physics.py --fixtures --only stand   # or station, nests, nests:1-4 (merged into the same file)

Needs full_assembly.py's plan (/tmp/full-assembly/plan.pkl) and the parts from arm-doser/short_auger.py. The convex
pieces are cached in /tmp/full-assembly/coacd.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import pathlib
import pickle
import sys
import time

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
import trimesh  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import animate_station as st  # noqa: E402
import full_assembly as fa  # noqa: E402

COACD = fa.FA / "coacd"
OUT = HERE / "full-assembly"
MU_PRINT, MU_LOW = 0.35, 0.05
TILT = math.radians(10.0)
T_SETTLE = 1.0                # s each run
MOVED_MM, TURNED_DEG = 1.0, 2.0
# With deck_fixtures.py's fixtures: height fields in 1 mm cells (0.5 mm ones cost 0.2-2 s a step), each cut 1.5 mm
# wide of the convex pieces of what it holds (the printed one 0.5 mm wide of the part) so their triangles stay out of
# a pocket's corners, and 0.4 mm under them. A part can settle and lean into that much room: a pin standing 6 mm
# deep can lean 14 deg. So there a part counts as moved past 5 mm or 15 deg; one that slides goes on sliding (on the
# flat trays every part that moved went 80 mm in under a second). No noslip pass: a flat part resting on a height
# field makes 50 contacts a convex piece, and noslip's dense matrix of them outgrows memory (3100 contacts under the
# back bracket's columns, 12 400 rows). Without it friction creeps a little, which only makes a part likelier to move.
T_FIX = 0.5                   # s each run
FIX_COARSE = 2                # cells of deck_fixtures.py's 0.5 mm grid in one physics cell
SETTLE_MM, SETTLE_DEG = 5.0, 15.0

# printed parts at 75 % of solid (walls and infill), as sliced; bought parts at their listed mass
PLA, PETG, WOOD = 1.24 * 0.75, 1.27 * 0.75, 0.55       # g/cm3
MATERIAL = {"back-bracket": PLA, "base": PLA, "side-bracket-a": PLA, "side-bracket-b": PLA, "plate": PLA,
            "c-clip-1": PLA, "c-clip-2": PLA, "collar": PLA, "auger": PLA, "cap": PLA,
            "hinge-cap-left": PETG, "hinge-cap-right": PETG, "motor-clip": PETG, "strap": PETG, "collar-clip": PETG,
            "leg-1": WOOD, "leg-2": WOOD, "leg-3": WOOD}
BOUGHT_G = {"stepper": 180.0 + 4.0, "servo-r": 55.0, "servo-l": 55.0, "solenoid": 35.0}   # NEMA 11 + 20T; MG996R


# ----------------------------------------------------------------------------- convex pieces
# finer pieces where the coarse ones fill a hole something passes through: the back bracket's slot for the back leg
FINE_COACD = {"back-bracket": {"threshold": 0.01, "max_convex_hull": 128}}


def pieces(mesh_name: str) -> list[tuple[np.ndarray, np.ndarray]]:
    """CoACD's convex pieces of one part mesh (level frame, mm), cached."""
    fine = FINE_COACD.get(mesh_name)
    f = COACD / f"{mesh_name}{'-fine' if fine else ''}.npz"
    if not f.exists():
        import coacd
        coacd.set_log_level("error")
        m = trimesh.load(fa.PARTS / f"{mesh_name}.stl", force="mesh")
        kw = {"threshold": 0.03, "max_convex_hull": 48, **(fine or {})}
        ps = coacd.run_coacd(coacd.Mesh(m.vertices, m.faces), preprocess_resolution=60, resolution=2000,
                             mcts_iterations=80, mcts_max_depth=2, **kw)
        COACD.mkdir(parents=True, exist_ok=True)
        np.savez(f, **{f"v{i}": np.asarray(v) for i, (v, _) in enumerate(ps)},
                 **{f"f{i}": np.asarray(fc) for i, (_, fc) in enumerate(ps)})
    z = np.load(f)
    n = len([k for k in z.files if k.startswith("v")])
    out = []
    for i in range(n):
        v = z[f"v{i}"]
        if len(v) < 4 or trimesh.Trimesh(v, z[f"f{i}"]).convex_hull.volume < 0.5:   # mm3: slivers
            continue
        out.append((v, z[f"f{i}"]))
    return out


# flat parts that collide as boxes, one per run of 1.5 mm columns from their underside to their top: their holes stay
# open (the back bracket's slot round the back leg, the Base's holes the jig's pegs go into), which convex pieces fill
COLUMNS = {"back-bracket": 1.5, "base": 1.5}
# boards that collide as one box (their bounds) with the fixtures: a convex piece of a leg against the back bracket's
# columns once came back 6 mm deep from 0.7 mm and threw the bracket off the stand at 3.6 m/s
BOARDS = ("leg-1", "leg-2", "leg-3")


def column_boxes(mesh_name: str, res: float) -> list[tuple[np.ndarray, np.ndarray]]:
    """Boxes (lo, hi; level mm) covering the part column by column, merged along rows and then across them."""
    f = COACD / f"{mesh_name}-columns-{res:g}.npz"
    if f.exists():
        z = np.load(f)
        return list(zip(z["lo"], z["hi"]))
    m = trimesh.load(fa.PARTS / f"{mesh_name}.stl", force="mesh")
    b = m.bounds
    xs = np.arange(b[0, 0] + res / 2, b[1, 0], res)
    ys = np.arange(b[0, 1] + res / 2, b[1, 1], res)
    X, Y = np.meshgrid(xs, ys)
    pts = np.c_[X.ravel(), Y.ravel()]
    def env(z0, d):
        o = np.c_[pts, np.full(len(pts), z0)]
        loc, ray, _ = m.ray.intersects_location(o, np.tile([0, 0, d], (len(o), 1)), multiple_hits=False)
        Z = np.full(len(pts), np.nan)
        Z[ray] = loc[:, 2]
        return Z.reshape(X.shape)
    # each cell's own lowest and highest point over its whole area: the envelopes at its corners and centre
    lo_c, hi_c = env(b[0, 2] - 5, 1.0), env(b[1, 2] + 5, -1.0)
    L, U = lo_c.copy(), hi_c.copy()
    for dx in (-res / 2, res / 2):
        for dy in (-res / 2, res / 2):
            sh = pts + [dx * 0.98, dy * 0.98]
            o1 = np.c_[sh, np.full(len(sh), b[0, 2] - 5)]
            o2 = np.c_[sh, np.full(len(sh), b[1, 2] + 5)]
            for o, d, A, fn in ((o1, 1.0, L, np.fmin), (o2, -1.0, U, np.fmax)):
                loc, ray, _ = m.ray.intersects_location(o, np.tile([0, 0, d], (len(o), 1)), multiple_hits=False)
                Z = np.full(len(sh), np.nan)
                Z[ray] = loc[:, 2]
                A[:] = fn(A, Z.reshape(X.shape))
    occ = np.isfinite(lo_c) & np.isfinite(hi_c)          # the centre is in the part: holes stay holes
    runs = []
    for j in range(len(ys)):
        i = 0
        while i < len(xs):
            if not occ[j, i]:
                i += 1
                continue
            k, l0, u0 = i, L[j, i], U[j, i]
            while k + 1 < len(xs) and occ[j, k + 1] and abs(L[j, k + 1] - l0) < 0.6 and abs(U[j, k + 1] - u0) < 0.6:
                k += 1
            runs.append([i, k, j, j, float(np.nanmin(L[j, i:k + 1])), float(np.nanmax(U[j, i:k + 1]))])
            i = k + 1
    runs.sort(key=lambda r: (r[0], r[1], r[2]))
    merged = []
    for r in runs:
        if merged and merged[-1][0] == r[0] and merged[-1][1] == r[1] and merged[-1][3] == r[2] - 1 \
                and abs(merged[-1][4] - r[4]) < 0.6 and abs(merged[-1][5] - r[5]) < 0.6:
            q = merged[-1]
            q[3], q[4], q[5] = r[2], min(q[4], r[4]), max(q[5], r[5])
        else:
            merged.append(list(r))
    lo = np.array([[xs[r[0]] - res / 2, ys[r[2]] - res / 2, r[4]] for r in merged])
    hi = np.array([[xs[r[1]] + res / 2, ys[r[3]] + res / 2, r[5]] for r in merged])
    COACD.mkdir(parents=True, exist_ok=True)
    np.savez(f, lo=lo, hi=hi)
    return list(zip(lo, hi))


def collision_meshes(mesh_name: str, columns: bool = True) -> list[trimesh.Trimesh]:
    """What a part collides as (level mm): its column boxes, or its convex pieces."""
    if columns and mesh_name in COLUMNS:
        return [trimesh.creation.box(bounds=np.array([lo, hi])) for lo, hi in column_boxes(mesh_name, COLUMNS[mesh_name])]
    return [trimesh.Trimesh(v, f).convex_hull for v, f in pieces(mesh_name)]


def unit_mass(unit: str) -> tuple[float, np.ndarray, np.ndarray]:
    """Mass (kg), centre of mass (level, m) and inertia about it (kg m2) of a unit, uniform over its meshes."""
    ms = [trimesh.load(fa.PARTS / f"{n}.stl", force="mesh") for n in fa.UNITS[unit][0]]
    m = trimesh.util.concatenate(ms)
    vol = sum(x.volume for x in ms) / 1000.0                    # cm3
    mass_g = BOUGHT_G.get(unit) or vol * MATERIAL.get(unit, PETG if unit.startswith("pin") else PLA)
    m.density = 1.0
    com = m.center_mass / 1000.0
    I = m.moment_inertia / m.mass * (mass_g / 1000.0) * 1e-6     # mm2 -> m2
    return mass_g / 1000.0, com, I


def group_mass(units: list[str]) -> tuple[float, np.ndarray, np.ndarray]:
    """unit_mass() of units that move as one body (all in one frame)."""
    parts = [unit_mass(u) for u in units]
    M = sum(p[0] for p in parts)
    c = sum(p[0] * p[1] for p in parts) / M
    I = np.zeros((3, 3))
    for m, ci, Ii in parts:
        r = ci - c
        I += Ii + m * (float(r @ r) * np.eye(3) - np.outer(r, r))
    return M, c, I


# ----------------------------------------------------------------------------- the model
def _arr(a) -> str:
    return " ".join(f"{v:.6g}" for v in np.asarray(a).ravel())


class Scene:
    """Free units, fixed units and fixed geoms, in one MJCF."""

    def __init__(self, friction: float = MU_PRINT, noslip: int = 4, columns: bool = True, boards: bool = False):
        self.mu = friction
        self.boards = boards                  # BOARDS as one box each
        self.noslip = noslip                  # noslip iterations (0 with the fixtures' height fields)
        self.columns = columns                # COLUMNS parts as column boxes (False: as convex pieces)
        self.assets: list[str] = []
        self.bodies: list[str] = []
        self.free: list[str] = []
        self._mesh_done: set[str] = set()
        self.hfields: list[tuple[str, np.ndarray]] = []

    def _meshes(self, unit: str) -> list[str]:
        names = []
        for mn in fa.UNITS[unit][0]:
            if (mn in COLUMNS and self.columns) or (mn in BOARDS and self.boards):
                continue
            for i, (v, f) in enumerate(pieces(mn)):
                nm = f"{mn.replace(' ', '_')}__{i}"
                if nm not in self._mesh_done:
                    self.assets.append(f'<mesh name="{nm}" vertex="{_arr(v / 1000.0)}" face="{_arr(f)}"/>')
                    self._mesh_done.add(nm)
                names.append(nm)
        return names

    def unit(self, units, pose, free: bool, rgba: str | None = None) -> None:
        """One body: a unit, or units that move together (sharing one frame), fixed or free."""
        units = [units] if isinstance(units, str) else list(units)
        O, R = pose
        geoms = ""
        for u in units:
            col = rgba or fa.COL[fa.UNITS[u][1][0]]
            geoms += "".join(f'<geom type="mesh" mesh="{nm}" rgba="{col}"/>' for nm in self._meshes(u))
            for mn in fa.UNITS[u][0]:
                if mn in BOARDS and self.boards:
                    lo, hi = trimesh.load(fa.PARTS / f"{mn}.stl", force="mesh").bounds
                    geoms += f'<geom type="box" pos="{_arr((lo + hi) / 2000)}" size="{_arr((hi - lo) / 2000)}" rgba="{col}"/>'
                if mn in COLUMNS and self.columns:
                    geoms += "".join(f'<geom type="box" pos="{_arr((lo + hi) / 2000)}" size="{_arr((hi - lo) / 2000)}" '
                                     f'rgba="{col}"/>' for lo, hi in column_boxes(mn, COLUMNS[mn]))
        unit = units[0]
        name = f"u_{unit.replace(' ', '_')}"
        q = st.mat2quat(np.asarray(R))
        if free:
            mass, com, I = group_mass(units)
            inertial = (f'<inertial pos="{_arr(com)}" mass="{mass:.6g}" fullinertia="{I[0, 0]:.6g} {I[1, 1]:.6g} '
                        f'{I[2, 2]:.6g} {I[0, 1]:.6g} {I[0, 2]:.6g} {I[1, 2]:.6g}"/>')
            self.bodies.append(f'<body name="{name}" pos="{_arr(O)}" quat="{_arr(q)}"><freejoint/>{inertial}{geoms}</body>')
            self.free.append(unit)
        else:
            self.bodies.append(f'<body name="{name}" pos="{_arr(O)}" quat="{_arr(q)}">{geoms}</body>')

    def box(self, lo, hi, rgba="0.55 0.55 0.58 1", pos=None, quat=None) -> None:
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        c, s = (lo + hi) / 2, (hi - lo) / 2
        if pos is not None:                                     # lo/hi in a frame at pos, quat
            Rq = st.quat2mat(np.asarray(quat, float))
            c = np.asarray(pos) + Rq @ c
            self.bodies.append(f'<geom type="box" pos="{_arr(c)}" quat="{_arr(quat)}" size="{_arr(s)}" rgba="{rgba}"/>')
        else:
            self.bodies.append(f'<geom type="box" pos="{_arr(c)}" size="{_arr(s)}" rgba="{rgba}"/>')

    def hfield(self, name: str, x0: float, y0: float, res: float, H: np.ndarray, base: float = 0.0,
               rgba: str = "0.35 0.55 0.75 1", frame=None) -> None:
        """A height map (m) over x0.., y0.. at res (m) per cell, H[row = y, col = x], standing on z = base, in a
        frame (O, R) or the world's."""
        ny, nx = H.shape
        top = float(H.max() - base) + 1e-4
        rx, ry = (nx - 1) * res / 2, (ny - 1) * res / 2
        self.assets.append(f'<hfield name="{name}" nrow="{ny}" ncol="{nx}" size="{rx:.6g} {ry:.6g} {top:.6g} 0.02"/>')
        self.hfields.append((name, (np.clip(H - base, 0, None) / top)))
        c = np.array([x0 + rx, y0 + ry, base])
        q = np.array([1.0, 0, 0, 0])
        if frame is not None:
            c = np.asarray(frame[0], float) + np.asarray(frame[1], float) @ c
            q = st.mat2quat(np.asarray(frame[1], float))
        self.bodies.append(f'<geom type="hfield" hfield="{name}" pos="{_arr(c)}" quat="{_arr(q)}" rgba="{rgba}"/>')

    def fixture(self, fx: dict, rgba: str = "0.35 0.55 0.75 1", coarse: int = 1) -> None:
        """One of deck_fixtures.py's fixtures (height map in mm, in its frame), in cells `coarse` times as big, each
        at the lowest of the cells it covers (MuJoCo tests a convex piece against every cell under it)."""
        H = np.asarray(fx["H"], float)
        ny, nx = H.shape
        py, px = (-ny) % coarse, (-nx) % coarse
        Hp = np.pad(H, ((0, py), (0, px)), mode="edge")
        Hc = Hp.reshape(Hp.shape[0] // coarse, coarse, Hp.shape[1] // coarse, coarse).min(axis=(1, 3))
        off = (coarse - 1) * fx["res"] / 2
        self.hfield(fx["name"].replace("-", "_"), (fx["x0"] + off) / 1000, (fx["y0"] + off) / 1000,
                    fx["res"] * coarse / 1000, Hc / 1000, fx["base"] / 1000, rgba, frame=fx["frame"])

    def xml(self) -> str:
        return f"""<mujoco model="deck_physics">
  <compiler inertiafromgeom="false" boundmass="1e-5" boundinertia="1e-10"/>
  <size memory="1G"/>
  <option timestep="0.0005" cone="elliptic" impratio="10" noslip_iterations="{self.noslip}" integrator="implicitfast">
    <flag multiccd="enable"/>
  </option>
  <default><geom friction="{self.mu} 0.005 0.0001" condim="4" solref="0.002 1" solimp="0.95 0.99 0.0005"
    margin="0.00005" density="0"/></default>
  <visual><global offwidth="960" offheight="720"/><quality shadowsize="2048"/>
    <headlight ambient="0.45 0.45 0.45" diffuse="0.45 0.45 0.45"/></visual>
  <asset>{"".join(self.assets)}</asset>
  <worldbody>
    <light pos="0.4 -0.4 1.5" dir="-0.2 0.2 -1" directional="true" castshadow="true" diffuse="0.5 0.5 0.5"/>
    {"".join(self.bodies)}
  </worldbody>
</mujoco>"""

    def model(self) -> mujoco.MjModel:
        m = mujoco.MjModel.from_xml_string(self.xml())
        for name, H in self.hfields:
            h = m.hfield(name)
            m.hfield_data[h.adr[0]:h.adr[0] + h.nrow[0] * h.ncol[0]] = H.ravel().astype(np.float32)
        return m


# ----------------------------------------------------------------------------- one run
def run(sc: Scene, gravity_dir=(0, 0, -1.0), T: float = T_SETTLE, record: int = 0):
    """Settle for T s. Returns each free unit's largest move (mm) and turn (deg), the deepest overlap at the start
    (mm), and (if record) record frames of qpos."""
    m = sc.model()
    m.opt.gravity[:] = 9.81 * np.asarray(gravity_dir, float) / np.linalg.norm(gravity_dir)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    start_pen = float(max([0.0] + [-d.contact[i].dist for i in range(d.ncon)])) * 1000
    bids = {u: m.body(f"u_{u.replace(' ', '_')}").id for u in sc.free}
    p0 = {u: d.xipos[b].copy() for u, b in bids.items()}
    R0 = {u: d.ximat[b].reshape(3, 3).copy() for u, b in bids.items()}
    # a part that is round about an axis (a pin, the auger) may spin about it in place: count only the axis tilting
    axis = {}
    for u, b in bids.items():
        I = m.body_inertia[b]
        for k in range(3):
            o = [I[j] for j in range(3) if j != k]
            if abs(o[0] - o[1]) < 0.12 * max(o) and abs(I[k] - o[0]) > 0.2 * max(o):
                axis[u] = k                       # principal axis k is the axis of revolution
    worst = {u: [0.0, 0.0] for u in sc.free}
    n = int(round(T / m.opt.timestep))
    rec = []
    for k in range(n):
        mujoco.mj_step(m, d)
        if k % 20 == 0 or k == n - 1:
            for u, b in bids.items():
                dp = float(np.linalg.norm(d.xipos[b] - p0[u])) * 1000
                Ri = d.ximat[b].reshape(3, 3)
                if u in axis:
                    k = axis[u]
                    ang = math.degrees(math.acos(min(1.0, max(-1.0, float(R0[u][:, k] @ Ri[:, k])))))
                else:
                    Rr = R0[u].T @ Ri
                    ang = math.degrees(math.acos(min(1.0, max(-1.0, (np.trace(Rr) - 1) / 2))))
                worst[u][0], worst[u][1] = max(worst[u][0], dp), max(worst[u][1], ang)
            if record and k % max(1, n // record) == 0:
                rec.append(d.qpos.copy())
            if any(w[0] > 80 for w in worst.values()):        # fallen well clear: stop early
                break
    return {u: (round(w[0], 2), round(w[1], 2)) for u, w in worst.items()}, round(start_pen, 2), (m, rec)


def verdict(res: dict, moved_mm: float | None = None, turned_deg: float | None = None) -> dict:
    """Per free unit: 'falls' (moves level at 0.35), 'friction' (slides tilted at 0.05 only), 'shape' (holds). A run
    test() skipped counts as one the part stayed put in."""
    lim, dl = moved_mm or MOVED_MM, turned_deg or TURNED_DEG
    out = {}
    for u in res["level 0.35"][0]:
        def moved(key):
            return any(res[k][0][u][0] > lim or res[k][0][u][1] > dl for k in res if k.startswith(key))
        if moved("level 0.35"):
            v = "not held: moves with nothing pushing it"
        elif moved("level 0.05"):
            v = "held by friction: slides with next to no friction"
        elif moved("tilted 0.35"):
            v = "not held against a 0.17 g push"
        elif moved("tilted 0.05"):
            v = "held by friction: slides under a 0.17 g push without it"
        else:
            v = "held by shape"
        out[u] = {"verdict": v, "worst_move_mm": max(r[0][u][0] for r in res.values()),
                  "worst_turn_deg": max(r[0][u][1] for r in res.values()),
                  "moves": {k: {"mm": r[0][u][0], "deg": r[0][u][1]} for k, r in res.items()}}
    return out


def test(build, label: str, T: float = T_SETTLE, moved_mm: float | None = None, turned_deg: float | None = None,
         screen: bool = False) -> dict:
    """build(friction) -> Scene. Level and tilted four ways, at both frictions. With screen: level at 0.35 and
    tilted at 0.05 first, and the other four only if a part moves in one of those (a part that stays put level with
    friction, and tilted without it, stays put level without it and tilted with it)."""
    lim, dl = moved_mm or MOVED_MM, turned_deg or TURNED_DEG
    runs = []
    for mu, tag in ((MU_PRINT, "0.35"), (MU_LOW, "0.05")):
        runs.append((mu, f"level {tag}", (0, 0, -1.0)))
        for phi in (0, 90, 180, 270):
            g = (math.sin(TILT) * math.cos(math.radians(phi)), math.sin(TILT) * math.sin(math.radians(phi)),
                 -math.cos(TILT))
            runs.append((mu, f"tilted {tag} {phi}", g))
    first = [r for r in runs if not screen or r[1] == "level 0.35" or r[1].startswith("tilted 0.05")]
    res = {}
    t0 = time.time()
    for mu, key, g in first:
        r, pen, _ = run(build(mu), g, T=T)
        res[key] = (r, pen)
    if screen and any(x[0] > lim or x[1] > dl for r, _ in res.values() for x in r.values()):
        for mu, key, g in runs:
            if key not in res:
                r, pen, _ = run(build(mu), g, T=T)
                res[key] = (r, pen)
    v = verdict(res, lim, dl)
    print(f"{label} ({time.time() - t0:.0f} s, {len(res)} runs, starts overlapping "
          f"{max(p for _, p in res.values()):.2f} mm):", flush=True)
    for u, x in v.items():
        print(f"   {u:18s} {x['verdict']}  (worst {x['worst_move_mm']:.1f} mm, {x['worst_turn_deg']:.1f} deg)",
              flush=True)
    return {"free": v, "start_overlap_mm": max(p for _, p in res.values()), "runs": len(res)}


# ----------------------------------------------------------------------------- the cell as planned
def load_plan():
    with open(fa.FA / "plan.pkl", "rb") as fh:
        frames = pickle.load(fh)
    with open(fa.FA / "plan_meta.pkl", "rb") as fh:
        meta = pickle.load(fh)
    return frames, meta


def bench(sc: Scene) -> None:
    """The bench top round the well, the well's floor, and as planned: a socket 35 mm deep round each leg's foot,
    snug (0.3 mm a side), on a solid pedestal."""
    x0, x1, y0, y1 = fa.level_rect(*fa.WELL)
    bx0, bx1, by0, by1 = fa.BENCH
    t, d = 0.025, fa.WELL_DEPTH
    col = "0.86 0.80 0.70 1"
    sc.box((bx0, by0, -t), (x0, by1, 0), col)
    sc.box((x1, by0, -t), (bx1, by1, 0), col)
    sc.box((x0, by0, -t), (x1, y0, 0), col)
    sc.box((x0, y1, -t), (x1, by1, 0), col)
    sc.box((x0, y0, -d - 0.01), (x1, y1, -d), "0.30 0.30 0.32 1")


def leg_sockets(sc: Scene, depth: float = 35.0, clear: float = 0.3, wall: float = 6.0) -> None:
    """Level-frame sockets round the three legs' feet: walls `wall` mm thick, `clear` mm off the leg, `depth` mm up
    from the foot, on a pedestal from the well's floor."""
    O, R = fa.doser_frame()
    q = st.mat2quat(R)
    floor = -fa.WELL_DEPTH - O[2]                     # the well's floor, level frame (m)
    jig = "0.25 0.42 0.62 1"
    for leg in ("leg-1", "leg-2", "leg-3"):
        b = trimesh.load(fa.PARTS / f"{leg}.stl", force="mesh").bounds / 1000.0
        (lx0, ly0, lz0), (lx1, ly1, _) = b
        c, w, dz = clear / 1000, wall / 1000, depth / 1000
        sc.box((lx0 - c - w, ly0 - c - w, floor), (lx1 + c + w, ly1 + c + w, lz0), jig, O, q)     # pedestal
        sc.box((lx0 - c - w, ly0 - c - w, lz0), (lx0 - c, ly1 + c + w, lz0 + dz), jig, O, q)
        sc.box((lx1 + c, ly0 - c - w, lz0), (lx1 + c + w, ly1 + c + w, lz0 + dz), jig, O, q)
        sc.box((lx0 - c, ly0 - c - w, lz0), (lx1 + c, ly0 - c, lz0 + dz), jig, O, q)
        sc.box((lx0 - c, ly1 + c, lz0), (lx1 + c, ly1 + c + w, lz0 + dz), jig, O, q)


def as_planned(frames, meta) -> dict:
    """Every state full_assembly.py leaves a part resting in, with what the plan gives it to rest on."""
    f_end = {s["step"]: s["frames"][1] - 1 for s in meta["report"]}
    step_of = {tuple(s["units"]): s["step"] for s in meta["report"]}

    def pose(u, k):
        return frames[f_end[k]]["pose"][u]

    D = fa.doser_frame()
    out = {}

    # the stand, a part at a time: what's pinned is fixed, the part just let go is free
    def stand(free_units, fixed_units, k):
        def b(mu):
            sc = Scene(mu)
            bench(sc)
            leg_sockets(sc)
            for u in fixed_units:
                sc.unit(u, pose(u, k), free=False)
            for u in free_units:
                sc.unit(u, pose(u, k), free=True)
            return sc
        return b

    legs = ["leg-1", "leg-2", "leg-3"]
    k_bb = step_of[("back-bracket",)]
    out["legs in their sockets"] = test(stand(legs, [], k_bb), "legs in their sockets")
    out["back bracket over the back leg, before its pins"] = test(stand(["back-bracket"], legs, k_bb),
                                                                  "back bracket over the back leg, before its pins")
    k_base = step_of[("base",)]
    out["Base on the back bracket's rails, before its pins"] = test(
        stand(["base"], legs + ["back-bracket", "pin leg 3 left", "pin leg 3 right"], k_base),
        "Base on the back bracket's rails, before its pins")
    k_sa = step_of[("side-bracket-a",)]
    out["side bracket on the Base's ear, before its pins"] = test(
        stand(["side-bracket-a"], legs + ["back-bracket", "base", "pin leg 3 left", "pin leg 3 right", "pin back left",
                                          "pin back right"], k_sa),
        "side bracket on the Base's ear, before its pins")
    return out


def trays(frames, meta) -> dict:
    """Every part on its tray, as the first frame has them: flat slabs 4 mm thick."""
    f0 = frames[0]["pose"]
    out = {}
    groups, seen = [], set()
    for s in meta["report"]:
        us = [u for u in s["units"] if u not in seen and u in f0
              and np.linalg.norm(f0[u][0] - fa.doser_frame()[0]) > 1e-6]
        if us:
            groups.append(us)
            seen.update(us)
    for us in groups:
        def b(mu, us=us):
            sc = Scene(mu)
            sc.box((-0.6, -0.8, -0.02), (0.8, 0.8, 0.0), "0.86 0.80 0.70 1")
            for r in meta["trays"]:
                sc.box((r[0], r[2], 0.0), (r[1], r[3], fa.TRAY_H), "0.30 0.32 0.36 1")
            sc.unit(us, f0[us[0]], free=True)
            return sc
        out[" + ".join(us)] = test(b, f"{' + '.join(us)} on its tray", T=0.8)
    return out


# ----------------------------------------------------------------------------- with deck_fixtures.py's fixtures
def hull_mesh(units: list[str], pose, F, columns: bool = True) -> trimesh.Trimesh:
    """The units' convex pieces, what this script collides, at a world pose, in fixture frame F (mm)."""
    import deck_fixtures as df
    O, R = pose
    P = np.eye(4)
    P[:3, :3], P[:3, 3] = R, np.asarray(O)
    T = df.frame_T(F) @ P @ np.diag([0.001, 0.001, 0.001, 1.0])
    ms = []
    for u in units:
        for n in fa.UNITS[u][0]:
            for m in collision_meshes(n, columns):
                m.apply_transform(T)
                ms.append(m)
    return trimesh.util.concatenate(ms)


def physics_fixture(fx: dict, frames, meta, side: float | None = None) -> dict:
    """A fixture as this script collides it. The convex pieces stand up to 3.5 mm proud of a part in its hollows
    (CoACD), so in a nest shaped to the part itself they would start inside its walls. So each fixture is cut again,
    the way deck_fixtures.py cuts it, by the convex pieces of everything it holds or lets pass, with the same
    clearances, but 1.5 mm sideways: never higher than the printed fixture, and as tight on the pieces as that is on
    the parts, but for the 1 mm cell a height field's triangles fill in the corners of a pocket. In a nest a part
    collides as its convex pieces even if it has column boxes (COLUMNS): nothing goes through its holes there."""
    import deck_fixtures as df
    ny, nx = fx["H"].shape
    g = df.Grid(fx["x0"], fx["y0"], fx["x0"] + (nx - 1) * fx["res"] - 1e-6, fx["y0"] + (ny - 1) * fx["res"] - 1e-6)
    assert (g.nx, g.ny) == (nx, ny)
    F = fx["frame"]
    things = []
    cols = fx["kind"] != "nest"
    if fx["kind"] == "nest":
        f0 = frames[0]["pose"]
        things.append((fx["units"], f0[fx["units"][0]], [(0, 0, 0)]))
    elif fx["kind"] == "station":
        things += [(s["units"], F, s["path"]) for s in meta["report"] if s.get("where") == "auger"]
    else:
        D = fa.doser_frame()
        things += [(s["units"], D, s["path"]) for s in meta["report"] if s.get("where") == "doser"]
        things.append((["leg-1", "leg-2", "leg-3"], D, [(0, 0, 0)]))
    H, fp = np.asarray(fx["H"], float).copy(), fx["footprint"]
    if side is None:                               # one physics cell more: a height field's triangles stand up
        side = df.CLEAR_SIDE + FIX_COARSE * df.RES     # to a cell into a pocket's corner
    for us, pose, path in things:
        c = g.floor(g.swept(hull_mesh(us, pose, F, cols), path), side=side)
        H = np.where(fp & np.isfinite(c), np.minimum(H, c), H)
    H = np.where(fp, np.maximum(H, fx["base"]), fx["base"])
    return {**fx, "H": H.astype(np.float32)}


def load_fixtures(frames=None, meta=None) -> dict:
    """deck_fixtures.py's fixtures; with the plan, as physics_fixture() cuts them."""
    with open(fa.FA / "fixtures.pkl", "rb") as fh:
        fxs = pickle.load(fh)
    if frames is not None:
        fxs = [physics_fixture(fx, frames, meta) for fx in fxs]
    return {fx["name"]: fx for fx in fxs}


def jig_boxes(sc: Scene, jig: dict, pad: float = 6.0) -> int:
    """The stand jig as the boxes it prints as (deck_fixtures.heightmap_mesh: one per run of equal cells in a row,
    runs merged across rows), round its posts and on its sole plate; the legs' sockets are leg_sockets(). Box against
    box: against a height field, a long column box under the back bracket once came back 140 mm deep on the wrong side
    and threw the bracket. Being exact, they keep the printed clearances. Returns the number of boxes."""
    import deck_fixtures as df
    O, R = fa.doser_frame()
    q = st.mat2quat(np.asarray(R))
    H, res, base = np.asarray(jig["H"], float), jig["res"], jig["base"]
    ny, nx = H.shape
    xs, ys = jig["x0"] + np.arange(nx) * res, jig["y0"] + np.arange(ny) * res
    sole = base + df.SOLE
    col = "0.25 0.42 0.62 1"
    sc.box(np.array([xs[0] - res / 2, ys[0] - res / 2, base]) / 1000,
           np.array([xs[-1] + res / 2, ys[-1] + res / 2, sole]) / 1000, col, O, q)
    n = 1
    for _, _, (x0, x1, y0, y1) in df.POSTS:
        ci = np.where((xs >= x0 - pad) & (xs <= x1 + pad))[0]
        runs = []
        for r in np.where((ys >= y0 - pad) & (ys <= y1 + pad))[0]:
            c = ci[0]
            while c <= ci[-1]:
                h = H[r, c]
                if h <= sole + 1e-3:
                    c += 1
                    continue
                e = c
                while e + 1 <= ci[-1] and abs(H[r, e + 1] - h) < 0.05:
                    e += 1
                runs.append([c, e, r, r, h])
                c = e + 1
        runs.sort(key=lambda t: (t[0], t[1], t[2]))
        merged = []
        for t in runs:
            if merged and merged[-1][:2] == t[:2] and merged[-1][3] == t[2] - 1 and abs(merged[-1][4] - t[4]) < 0.05:
                merged[-1][3] = t[2]
            else:
                merged.append(list(t))
        for c0, c1, r0, r1, h in merged:
            sc.box(np.array([xs[c0] - res / 2, ys[r0] - res / 2, sole]) / 1000,
                   np.array([xs[c1] + res / 2, ys[r1] + res / 2, h]) / 1000, col, O, q)
        n += len(merged)
    return n


def with_fixtures(frames, meta, only: str = "", save=None) -> dict:
    """The stand on its jig, every part in its nest, and the auger station as the tapper and then the auger go in.
    At the station the collar, the solenoid on its pegs and the strap round it move as one body, and with the auger
    in the collar's bore (0.25 mm a side) so do all four: their convex pieces overlap inside the bore."""
    import deck_fixtures as df
    raw = load_fixtures()

    def test_fx(*args, **kw):                 # a part may settle and lean into its clearances (SETTLE_MM)
        return test(*args, T=T_FIX, moved_mm=SETTLE_MM, turned_deg=SETTLE_DEG, screen=True, **kw)

    def F(name):
        return physics_fixture(raw[name], frames, meta)
    f_end = {s["step"]: s["frames"][1] - 1 for s in meta["report"]}
    step_of = {tuple(s["units"]): s["step"] for s in meta["report"]}

    def pose(u, k):
        return frames[f_end[k]]["pose"][u]

    out = {}
    if only in ("", "stand"):
        jig = physics_fixture(raw["stand-jig"], frames, meta, side=df.CLEAR_SIDE)     # as boxes: no extra room

        def stand(free_units, fixed_units, k):
            def b(mu):
                sc = Scene(mu, noslip=0, boards=True)
                bench(sc)
                jig_boxes(sc, jig)
                leg_sockets(sc, depth=df.SOCKET[2], clear=df.SOCKET[0], wall=df.SOCKET[1])
                for u in fixed_units:
                    sc.unit(u, pose(u, k), free=False)
                for u in free_units:
                    sc.unit(u, pose(u, k), free=True)
                return sc
            return b

        legs = ["leg-1", "leg-2", "leg-3"]
        pins3 = ["pin leg 3 left", "pin leg 3 right"]
        st_ = {}
        k = step_of[("back-bracket",)]
        st_["legs in their sockets"] = test_fx(stand(legs, [], k), "legs in the jig's sockets")
        st_["back bracket over the back leg, before its pins"] = test_fx(
            stand(["back-bracket"], legs, k), "back bracket on its posts, before its pins")
        k = step_of[("base",)]
        st_["Base on the back bracket's rails, before its pins"] = test_fx(
            stand(["base"], legs + ["back-bracket"] + pins3, k), "Base on its posts and the rails, before its pins")
        for u in ("side-bracket-a", "side-bracket-b"):
            k = step_of[(u,)]
            st_[f"{u} on the Base's ear, before its pins"] = test_fx(
                stand([u], legs + ["back-bracket", "base", "pin back left", "pin back right"] + pins3
                      + (["side-bracket-a"] if u == "side-bracket-b" else []), k),
                f"{u} on the Base's ear, before its pins")
        out["stand"] = st_
    if only in ("", "nests") or only.startswith("nests:"):      # nests:a-b, nest-a to nest-b
        f0 = frames[0]["pose"]
        ns = {}
        a, b_ = (int(x) for x in only.split(":")[1].split("-")) if ":" in only else (1, 999)
        for name, fx in raw.items():
            if fx["kind"] != "nest" or not a <= int(name.split("-")[1]) <= b_:
                continue
            fx = F(name)
            us = fx["units"]

            def b(mu, us=us, fx=fx):
                sc = Scene(mu, noslip=0, columns=False)
                sc.box((-0.6, -0.8, -0.02), (0.8, 0.8, 0.0), "0.86 0.80 0.70 1")
                sc.fixture(fx, coarse=FIX_COARSE)
                sc.unit(us, f0[us[0]], free=True)
                return sc
            ns[" + ".join(us)] = {"nest": fx["name"], **test_fx(b, f"{' + '.join(us)} in {fx['name']}")}
            if save:
                save({"nests": {" + ".join(us): ns[" + ".join(us)]}})
        out["nests"] = ns
    if only in ("", "station"):
        stn = F("auger-station")
        Fs = stn["frame"]
        sts = {}
        order = [tuple(s["units"]) for s in meta["report"] if s.get("where") == "auger"]

        def at_station(free_units, fixed_units=()):
            def b(mu):
                sc = Scene(mu, noslip=0)
                sc.box((-0.6, -0.8, -0.02), (0.8, 0.8, 0.0), "0.86 0.80 0.70 1")
                sc.fixture(stn, coarse=FIX_COARSE)
                for u in fixed_units:
                    sc.unit(u, Fs, free=False)
                for us in free_units:
                    sc.unit(us, Fs, free=True)
                return sc
            return b

        placed = []
        for us in order:
            placed += list(us)
            if placed == ["collar", "solenoid"]:
                continue                         # the solenoid sits on its pegs once its strap is on
            sts[" + ".join(placed)] = test_fx(at_station([placed]), f"auger station: {' + '.join(placed)}")
        out["station"] = sts
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as-planned", action="store_true")
    ap.add_argument("--fixtures", action="store_true")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    frames, meta = load_plan()
    res = {}
    if a.as_planned:
        if a.only in ("", "stand"):
            res["stand"] = as_planned(frames, meta)
        if a.only in ("", "trays"):
            res["trays"] = trays(frames, meta)
        f = OUT / "physics_as_planned.json"
        old = json.loads(f.read_text()) if f.exists() else {}
        old.update(res)
        f.write_text(json.dumps(old, indent=1))
    if a.fixtures:
        import fcntl

        def save(res):
            f = OUT / "physics_fixtures.json"
            with open(fa.FA / "physics_fixtures.lock", "w") as lk:     # runs of --only may finish together
                fcntl.flock(lk, fcntl.LOCK_EX)
                old = json.loads(f.read_text()) if f.exists() else {}
                for k, v in res.items():
                    old.setdefault(k, {}).update(v)
                f.write_text(json.dumps(old, indent=1))
        save(with_fixtures(frames, meta, a.only, save))


if __name__ == "__main__":
    main()
