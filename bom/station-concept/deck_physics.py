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

# printed parts at 75 % of solid (walls and infill), as sliced; bought parts at their listed mass
PLA, PETG, WOOD = 1.24 * 0.75, 1.27 * 0.75, 0.55       # g/cm3
MATERIAL = {"back-bracket": PLA, "base": PLA, "side-bracket-a": PLA, "side-bracket-b": PLA, "plate": PLA,
            "c-clip-1": PLA, "c-clip-2": PLA, "collar": PLA, "auger": PLA, "cap": PLA,
            "hinge-cap-left": PETG, "hinge-cap-right": PETG, "motor-clip": PETG, "strap": PETG, "collar-clip": PETG,
            "leg-1": WOOD, "leg-2": WOOD, "leg-3": WOOD}
BOUGHT_G = {"stepper": 180.0 + 4.0, "servo-r": 55.0, "servo-l": 55.0, "solenoid": 35.0}   # NEMA 11 + 20T; MG996R


# ----------------------------------------------------------------------------- convex pieces
def pieces(mesh_name: str) -> list[tuple[np.ndarray, np.ndarray]]:
    """CoACD's convex pieces of one part mesh (level frame, mm), cached."""
    f = COACD / f"{mesh_name}.npz"
    if not f.exists():
        import coacd
        coacd.set_log_level("error")
        m = trimesh.load(fa.PARTS / f"{mesh_name}.stl", force="mesh")
        ps = coacd.run_coacd(coacd.Mesh(m.vertices, m.faces), threshold=0.03, max_convex_hull=48,
                             preprocess_resolution=60, resolution=2000, mcts_iterations=80, mcts_max_depth=2)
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

    def __init__(self, friction: float = MU_PRINT):
        self.mu = friction
        self.assets: list[str] = []
        self.bodies: list[str] = []
        self.free: list[str] = []
        self._mesh_done: set[str] = set()
        self.hfields: list[tuple[str, np.ndarray]] = []

    def _meshes(self, unit: str) -> list[str]:
        names = []
        for mn in fa.UNITS[unit][0]:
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
               rgba: str = "0.35 0.55 0.75 1") -> None:
        """A height map (m) over x0.., y0.. at res (m) per cell, H[row = y, col = x], standing on z = base."""
        ny, nx = H.shape
        top = float(H.max() - base) + 1e-4
        rx, ry = (nx - 1) * res / 2, (ny - 1) * res / 2
        self.assets.append(f'<hfield name="{name}" nrow="{ny}" ncol="{nx}" size="{rx:.6g} {ry:.6g} {top:.6g} 0.002"/>')
        self.hfields.append((name, (np.clip(H - base, 0, None) / top)))
        self.bodies.append(f'<geom type="hfield" hfield="{name}" pos="{x0 + rx:.6g} {y0 + ry:.6g} {base:.6g}" rgba="{rgba}"/>')

    def xml(self) -> str:
        return f"""<mujoco model="deck_physics">
  <compiler inertiafromgeom="false" boundmass="1e-5" boundinertia="1e-10"/>
  <option timestep="0.0005" cone="elliptic" impratio="10" noslip_iterations="4" integrator="implicitfast">
    <flag multiccd="enable"/>
  </option>
  <default><geom friction="{self.mu} 0.005 0.0001" condim="4" solref="0.002 1" solimp="0.95 0.99 0.0005"
    margin="0.0002" density="0"/></default>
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
    R0 = {u: d.xmat[b].reshape(3, 3).copy() for u, b in bids.items()}
    worst = {u: [0.0, 0.0] for u in sc.free}
    n = int(round(T / m.opt.timestep))
    rec = []
    for k in range(n):
        mujoco.mj_step(m, d)
        if k % 20 == 0 or k == n - 1:
            for u, b in bids.items():
                dp = float(np.linalg.norm(d.xipos[b] - p0[u])) * 1000
                Rr = R0[u].T @ d.xmat[b].reshape(3, 3)
                ang = math.degrees(math.acos(min(1.0, max(-1.0, (np.trace(Rr) - 1) / 2))))
                worst[u][0], worst[u][1] = max(worst[u][0], dp), max(worst[u][1], ang)
            if record and k % max(1, n // record) == 0:
                rec.append(d.qpos.copy())
            if any(w[0] > 80 for w in worst.values()):        # fallen well clear: stop early
                break
    return {u: (round(w[0], 2), round(w[1], 2)) for u, w in worst.items()}, round(start_pen, 2), (m, rec)


def verdict(res: dict) -> dict:
    """Per free unit: 'falls' (moves level at 0.35), 'friction' (slides tilted at 0.05 only), 'shape' (holds)."""
    out = {}
    for u in res["level 0.35"][0]:
        def moved(key):
            return any(res[k][0][u][0] > MOVED_MM or res[k][0][u][1] > TURNED_DEG for k in res if k.startswith(key))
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
        worst = max((res[k][0][u] for k in res), key=lambda t: t[0])
        out[u] = {"verdict": v, "worst_move_mm": worst[0],
                  "moves": {k: {"mm": r[0][u][0], "deg": r[0][u][1]} for k, r in res.items()}}
    return out


def test(build, label: str, T: float = T_SETTLE) -> dict:
    """build(friction) -> Scene. Level and tilted four ways, at both frictions."""
    res = {}
    t0 = time.time()
    for mu, tag in ((MU_PRINT, "0.35"), (MU_LOW, "0.05")):
        r, pen, _ = run(build(mu), T=T)
        res[f"level {tag}"] = (r, pen)
        for k, phi in enumerate((0, 90, 180, 270)):
            g = (math.sin(TILT) * math.cos(math.radians(phi)), math.sin(TILT) * math.sin(math.radians(phi)), -math.cos(TILT))
            r, pen, _ = run(build(mu), g, T=T)
            res[f"tilted {tag} {phi}"] = (r, pen)
    v = verdict(res)
    print(f"{label} ({time.time() - t0:.0f} s, starts overlapping {max(p for _, p in res.values()):.2f} mm):", flush=True)
    for u, x in v.items():
        print(f"   {u:18s} {x['verdict']}  (worst {x['worst_move_mm']:.1f} mm)", flush=True)
    return {"free": v, "start_overlap_mm": max(p for _, p in res.values())}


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


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--as-planned", action="store_true")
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


if __name__ == "__main__":
    main()
