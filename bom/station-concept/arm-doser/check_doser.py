"""Checks the changed doser (arm_doser.py) against #193 as it is: the fit at rest, the tilt range, what the
plate's tilting group carries, and that every part goes in along a straight line past what's already there.

    python check_doser.py      # writes checks.json

Overlaps are solid volumes from manifold3d, mm3; anything under 0.05 mm3 counts as touching.
"""
from __future__ import annotations

import functools
import itertools
import json
import pathlib

import manifold3d as mf
import numpy as np
import trimesh

import arm_doser as a
import doser193 as d

HERE = pathlib.Path(__file__).resolve().parent
EPS = 0.05

# parts that mesh, and so overlap in a CAD model whose gears aren't phased: never counted
MESHING = {frozenset(p) for p in [("plate", "servo-pinion-1"), ("plate", "servo-pinion-2"), ("auger", "stepper-pinion-193"),
                                   ("mounting-plate-arm", "servo-pinion-1"), ("mounting-plate-arm", "servo-pinion-2")]}
TILTING_OLD = ("plate", "c-clip-1", "c-clip-2", "auger", "cap", "tap-collar", "tap-collar-base", "stepper-pinion-193",
               "stepper", "solenoid-coil", "solenoid-plunger", "solenoid-yoke")
TILTING_NEW = ("mounting-plate-arm", "c-clip-1", "c-clip-2", "auger", "cap", "tap-collar", "stepper-pinion-193", "stepper",
               "motor-clip", "solenoid-coil", "solenoid-plunger", "solenoid-yoke", "solenoid-strap", "collar-clip")
PLUNGER_REST = 16.0   # #193 draws the plunger's tip on the auger's axis; at rest it sits 3.5 mm off the tube, 16 mm back

# overlaps that are in #193's own CAD, not in the parts: the same before and after unless noted
CAD_ARTIFACTS = {
    "auger / cap": "#193 draws the cap 0.7 mm off the auger's axis, so its thread cuts into the auger's. Unchanged here.",
    "solenoid-coil / solenoid-plunger": "the solenoid's vendor model: coil and plunger overlap. Unchanged here.",
    "tap-collar / tap-collar-base": "before only: #193 draws the collar's lower ear 2-3 mm into its base, which is the "
                                    "collar's stop. After, the base is part of the plate, with a pocket 0.3 mm clear of the "
                                    "collar, open upward; it still stops the collar turning, within about 1.5 degrees.",
    "solenoid-yoke / tap-collar": "after only: the solenoid's vendor model draws the frame's side across each ear's hole, "
                                  "0.6 mm from its centre, and the 2.4 mm pegs reach into it (1.06 mm3 at the round peg, 0.24 "
                                  "at the diamond). #193's own M3 x 5s would reach 2.14 mm3 into it each, so the real ears "
                                  "must be clear there. Check a peg in a real one.",
}


def to_manifold(m: trimesh.Trimesh) -> mf.Manifold:
    return mf.Manifold(mf.Mesh(vert_properties=np.asarray(m.vertices, np.float32), tri_verts=np.asarray(m.faces, np.uint32)))


def moved(man: mf.Manifold, t: np.ndarray) -> mf.Manifold:
    return man.transform(np.asarray(t[:3, :4], np.float32))


def overlap(m1: mf.Manifold, m2: mf.Manifold) -> float:
    return float((m1 ^ m2).volume())


def bbox_hit(m1: mf.Manifold, m2: mf.Manifold, pad=0.0) -> bool:
    b1, b2 = m1.bounding_box(), m2.bounding_box()
    return all(b1[i] - pad <= b2[i + 3] and b2[i] - pad <= b1[i + 3] for i in range(3))


# ----------------------------------------------------------------------------- the two assemblies, level
def pinion1_flipped() -> np.ndarray:
    """The changed pinion's own frame -> its place on the left servo, turned over so its socket faces that servo."""
    flip = np.eye(4)
    flip[:3, :3] = np.diag([1.0, -1.0, -1.0])
    flip[1, 3] = -(a.GEARS["left"][1] - a.GEARS["left"][0])
    return d.level_transforms()["servo-pinion-1"] @ flip


def _plunger_at_rest(m: trimesh.Trimesh, seat: np.ndarray | None = None) -> trimesh.Trimesh:
    """The plunger moved back along its own axis (turned with the solenoid when it is seated) to rest."""
    m = m.copy()
    axis = a.E_U if seat is None else seat[:3, :3] @ a.E_U
    m.apply_translation(-PLUNGER_REST * axis)
    return m


@functools.cache
def old_parts() -> dict[str, mf.Manifold]:
    P = {n: to_manifold(d.placed_at(n)) for n in d.transforms()}
    P["solenoid-plunger"] = to_manifold(_plunger_at_rest(d.placed_at("solenoid-plunger")))
    return P


@functools.cache
def new_parts() -> dict[str, mf.Manifold]:
    P = dict(old_parts())
    for n in ("plate", "tap-collar-base", "base", "c-clip-1", "c-clip-2", "tap-collar", "cap", "servo-pinion-1", "servo-pinion-2"):
        P.pop(n)
    P["mounting-plate-arm"] = to_manifold(a.mesh(a.build("mounting-plate-arm")))
    P["base"] = to_manifold(a.mesh(a.build("base-arm")))
    P["c-clip-1"] = to_manifold(a.mesh(a.build("c-clip-arm-rear")))
    P["c-clip-2"] = to_manifold(a.mesh(a.build("c-clip-arm-front")))
    P["tap-collar"] = to_manifold(a.mesh(a.build("tap-collar-arm")))
    P["cap"] = to_manifold(a.mesh(a.build("auger-cap-arm")))
    for n in ("solenoid-yoke", "solenoid-coil", "solenoid-plunger"):       # on the pegs
        m = d.placed_at(n).copy()
        m.apply_transform(a.solenoid_seat())
        P[n] = to_manifold(_plunger_at_rest(m, a.solenoid_seat()) if n == "solenoid-plunger" else m)
    P["solenoid-strap"] = to_manifold(a.mesh(a.build("solenoid-strap")))
    P["collar-clip"] = to_manifold(a.mesh(a.build("collar-clip")))
    P["motor-clip"] = to_manifold(a.mesh(a.level("plate", a.HERE.parent / "dfa" / "motor-clip.step")))   # this PR's
    P["hinge-cap-left"] = to_manifold(a.mesh(a.build("hinge-cap-left")))
    P["hinge-cap-right"] = to_manifold(a.mesh(a.build("hinge-cap-right")))
    pin = a.mesh(a.build("servo-pinion-arm"))
    P["servo-pinion-2"] = to_manifold(pin)
    own = pin.copy()
    own.apply_transform(np.linalg.inv(d.level_transforms()["servo-pinion-2"]))
    own.apply_transform(pinion1_flipped())
    P["servo-pinion-1"] = to_manifold(own)
    # the stand: brackets and legs as #193 has them, the legs against their brackets' walls as the bolts would pull
    # them, and a push pin in each joint
    for leg, sh in a.LEG_SHIFT.items():
        m = d.placed_at(leg).copy()
        m.apply_translation(sh)
        P[leg] = to_manifold(m)
    for j, (_, _, grip) in a.STAND_JOINTS.items():
        m = a.mesh(a.build(f"stand-pin-{grip:g}")).copy()
        m.apply_transform(a.stand_pin_place(j))
        P[f"pin {j}"] = to_manifold(m)
    return P


def clashes(P: dict[str, mf.Manifold], names=None) -> list[tuple[str, str, float]]:
    out = []
    names = names or list(P)
    for n1, n2 in itertools.combinations(names, 2):
        if frozenset((n1, n2)) in MESHING or not bbox_hit(P[n1], P[n2]):
            continue
        v = overlap(P[n1], P[n2])
        if v > EPS:
            out.append((n1, n2, round(v, 2)))
    return out


# ----------------------------------------------------------------------------- the tilt range
def tilt_sweep(P: dict[str, mf.Manifold], tilting, angles) -> dict:
    """Turn the tilting group about the hinge through `angles` (positive lowers the outlet); report the first
    angle each way at which it overlaps anything that doesn't tilt, other than a gear it meshes with."""
    static = [n for n in P if n not in tilting]
    first = {}
    for ang in angles:
        t = d.tilt_about_hinge(ang)
        hits = []
        for n1 in tilting:
            m1 = moved(P[n1], t)
            for n2 in static:
                if frozenset((n1, n2)) in MESHING or not bbox_hit(m1, P[n2]):
                    continue
                v = overlap(m1, P[n2])
                if v > EPS:
                    hits.append((n1, n2, round(v, 2)))
        if hits:
            key = "outlet up" if ang < 0 else "outlet down"
            if key not in first:
                first[key] = dict(angle_deg=float(ang), hits=hits)
        if len(first) == 2:
            break
    return first


# ----------------------------------------------------------------------------- straight-line insertion
def sweep_in(P, moving, fixed, direction=(0, 0, 1), start=40.0, step=0.25, ignore=(), offset=(0, 0, 0)) -> dict:
    """Bring the parts `moving` in along -direction from `start` mm away to their places (plus `offset`); list
    every pair that overlaps on the way and over what distance."""
    direction = np.asarray(direction, float) / np.linalg.norm(direction)
    seen: dict[tuple[str, str], list] = {}
    for s in np.arange(start, -1e-9, -step):
        t = np.eye(4)
        t[:3, 3] = direction * s + np.asarray(offset, float)
        for n1 in moving:
            m1 = moved(P[n1], t)
            for n2 in fixed:
                if frozenset((n1, n2)) in MESHING or frozenset((n1, n2)) in {frozenset(p) for p in ignore}:
                    continue
                if not bbox_hit(m1, P[n2]):
                    continue
                v = overlap(m1, P[n2])
                if v > EPS:
                    seen.setdefault((n1, n2), []).append((round(float(s), 2), round(v, 2)))
    return {f"{k[0]} / {k[1]}": dict(from_mm=v[0][0], to_mm=v[-1][0], max_mm3=max(x[1] for x in v)) for k, v in seen.items()}


def insertion_checks(P) -> dict:
    """Each step of the arm's build, in order, as straight-line moves. A snap's barb overlapping the part it
    snaps over, for the length of the barb, is the snap working; anything else is a clash."""
    plate_group = list(TILTING_NEW)
    servo_r = ["servo-body-1", "servo-spline-2", "servo-pinion-2"]
    servo_l = ["servo-body-2", "servo-spline-1", "servo-pinion-1"]
    solenoid = ["solenoid-coil", "solenoid-plunger", "solenoid-yoke"]
    tapper = ["tap-collar", *solenoid, "solenoid-strap"]
    t3 = np.array([a.EAR_T[0], 0.0, a.EAR_T[1]])
    out = {}
    # the tapper, at its station: collar flange-down, so its y is up
    out["tapper station: solenoid slides in along its plunger, 2.5 mm over its seat"] = sweep_in(
        P, solenoid, ["tap-collar"], direction=-a.E_U, start=40, offset=(0, a.HOVER, 0))
    out["tapper station: solenoid drops onto the pegs"] = sweep_in(P, solenoid, ["tap-collar"], direction=(0, 1, 0),
                                                                   start=a.HOVER, step=0.1)
    out["tapper station: strap pushed down over the solenoid"] = sweep_in(P, ["solenoid-strap"], ["tap-collar", *solenoid],
                                                                         direction=(0, 1, 0), start=12, step=0.1)
    # the auger station: the auger lies as it will in the doser
    out["auger station: tapper slid along the auger from its outlet end"] = sweep_in(
        P, tapper, ["auger"], direction=(0, 1, 0), start=95)
    # the doser
    out["servo, right, down into its channels"] = sweep_in(P, servo_r, ["base"], start=30)
    out["servo, left, down into its channels"] = sweep_in(P, servo_l, ["base"], start=30)
    out["C-clips down onto the plate"] = sweep_in(P, ["c-clip-1", "c-clip-2"], ["mounting-plate-arm"], start=20)
    out["stepper down into its cradle"] = sweep_in(P, ["stepper", "stepper-pinion-193"],
                                                   ["mounting-plate-arm", "c-clip-1", "c-clip-2"], start=35)
    out["motor clip pushed down over the stepper (this PR's clip; clip_press.py simulates its snap)"] = sweep_in(
        P, ["motor-clip"], ["mounting-plate-arm", "stepper", "stepper-pinion-193", "c-clip-1", "c-clip-2"], start=15,
        step=0.1)
    out["auger and tapper down into the C-clips"] = sweep_in(
        P, ["auger", *tapper], ["mounting-plate-arm", "c-clip-1", "c-clip-2", "stepper", "stepper-pinion-193", "motor-clip"],
        start=35)
    out["collar clip pushed down over the collar's ears"] = sweep_in(
        P, ["collar-clip"], ["tap-collar", "auger", *solenoid, "solenoid-strap"], direction=t3, start=12, step=0.1)
    out["plate, with everything on it, down onto the towers"] = sweep_in(
        P, plate_group, ["base", "servo-body-1", "servo-body-2", "servo-spline-1", "servo-spline-2", "servo-pinion-1",
                         "servo-pinion-2"], start=50)
    out["hinge caps down into the seats"] = sweep_in(P, ["hinge-cap-left", "hinge-cap-right"],
                                                     ["base", "mounting-plate-arm"], start=15)
    return out


def stand_checks(P) -> dict:
    """The stand, built first in a jig that holds the three legs upright at the chosen height: each step as a
    straight-line move, in order. The legs are wood, so this is the only part of the doser they touch."""
    legs = ["leg-1", "leg-2", "leg-3"]
    pins = {k: f"pin {k}" for k in a.STAND_JOINTS}
    out = {}
    out["back bracket down over the back leg"] = sweep_in(P, ["back-bracket"], legs, start=40)
    out["back leg's pins in through the bracket's wall"] = sweep_in(
        P, [pins["leg 3 left"], pins["leg 3 right"]], ["back-bracket", *legs], direction=(0, -1, 0), start=25)
    out["Base down onto the back bracket's rails, between the side legs"] = sweep_in(
        P, ["base"], ["back-bracket", *legs, pins["leg 3 left"], pins["leg 3 right"]], start=40)
    out["back pins down through the Base's counterbores into the rails"] = sweep_in(
        P, [pins["back left"], pins["back right"]], ["base", "back-bracket", *legs], start=25)
    out["side brackets down over the side legs onto the Base's ears"] = sweep_in(
        P, ["side-bracket-a", "side-bracket-b"], ["base", "back-bracket", *legs], start=40)
    out["side pins down through the brackets' arms into the Base"] = sweep_in(
        P, [pins[k] for k in ("side-a front", "side-a back", "side-b front", "side-b back")],
        ["base", "side-bracket-a", "side-bracket-b", *legs], start=25)
    for leg, keys, v in (("leg 1", ("leg 1 front", "leg 1 back"), (1, 0, 0)), ("leg 2", ("leg 2 front", "leg 2 back"), (-1, 0, 0))):
        out[f"{leg}'s pins in through the bracket's wall"] = sweep_in(
            P, [pins[k] for k in keys], ["side-bracket-a", "side-bracket-b", "base", *legs], direction=v, start=25)
    return out


def transport() -> dict:
    """Why the arm carries the auger and tapper by the collar's ears: the tapper turns freely on the tube, and its
    weight is off the tube's axis. Solid parts; PLA 1.24, the solenoid 7.0 g/cm3 overall."""
    au = d.placed_at("auger")
    parts = {"collar": (a.mesh(a.build("tap-collar-arm")), 1.24), "strap": (a.mesh(a.build("solenoid-strap")), 1.24)}
    for n in ("solenoid-yoke", "solenoid-coil", "solenoid-plunger"):
        m = d.placed_at(n).copy()
        m.apply_transform(a.solenoid_seat())
        parts[n] = (m, 7.0)
    mass = sum(m.volume * rho for m, rho in parts.values()) / 1000
    com = sum(m.center_mass * m.volume * rho for m, rho in parts.values()) / 1000 / mass
    arm = np.hypot(com[0] - a.AUGER_X, com[2] - a.AUGER_Z)
    au_mass = au.volume * 1.24 / 1000
    collar_mid = 0.5 * (a.FLANGE_Y[0] + 9.85)
    lever = collar_mid - au.center_mass[1]
    bore_len, clearance = 9.85 - a.FLANGE_Y[0], 2 * (12.7 - 12.5)
    return dict(tapper_mass_g=round(mass, 1), tapper_com_off_axis_mm=round(float(arm), 1),
                tapper_torque_on_tube_Nmm=round(mass / 1000 * 9.81 * arm, 1),
                auger_mass_solid_g=round(au_mass, 1), auger_com_behind_collar_mm=round(float(lever), 1),
                auger_hanging_in_collar=dict(tilt_deg=round(float(np.degrees(clearance / bore_len)), 2),
                                             edge_loads_N=round(au_mass / 1000 * 9.81 * lever / bore_len, 2)))


# ----------------------------------------------------------------------------- the meshes that mesh
def pinion_phase(P) -> dict:
    """Turn each servo pinion about its own axis and find the angles at which it meshes the level plate's gear
    without overlapping: the angle the pinion press has to set."""
    out = {}
    for name, (y, z) in (("servo-pinion-2", (59.643, 10.185)), ("servo-pinion-1", (59.643, 10.185))):
        free = []
        for ang in np.arange(0, 360 / 14, 0.5):
            r = trimesh.transformations.rotation_matrix(np.radians(ang), [1, 0, 0], [0, y, z])
            v = overlap(moved(P[name], r), P["mounting-plate-arm"])
            free.append((float(ang), round(v, 3)))
        ok = [f for f in free if f[1] <= EPS]
        best = min(free, key=lambda f: f[1])
        out[name] = dict(clear_at_deg=[f[0] for f in ok], best_deg=best[0], best_overlap_mm3=best[1],
                         tooth_pitch_deg=round(360 / 14, 2), worst_overlap_mm3=max(f[1] for f in free))
    return out


SHAFT = (15.758, 37.425)   # the stepper's shaft axis (x, z): its round side and D-flat in #193's CAD


def pinion_20t_on_shaft() -> trimesh.Trimesh:
    """PR #170's 20T, the pinion actually built (#193's CAD carries a module 1.3 placeholder), with this folder's
    bore lead-ins, on the stepper's shaft where the placeholder is (y -24.25 to -8.15): hub toward the motor, its
    10 mm of teeth over the 44T's 9.9 mm face."""
    m = a.stepper_pinion_20t().copy()
    t = np.eye(4)
    t[:3, :3] = [[1, 0, 0], [0, 0, -1], [0, 1, 0]]      # own z (teeth end at 0, hub end at 16.1) -> level -y
    t[:3, 3] = (SHAFT[0], -8.15, SHAFT[1])
    m.apply_transform(t)
    return m


def stepper_pinion(P) -> dict:
    """The 20T against the auger's 44T: turned about its shaft at rest, and with the auger coming straight down into
    its clips. The stepper is unpowered then, so at each height the pinion is taken at its best angle."""
    pin = to_manifold(pinion_20t_on_shaft())
    au = P["auger"]
    rots = {float(g): moved(pin, trimesh.transformations.rotation_matrix(np.radians(g), [0, 1, 0], [SHAFT[0], 0, SHAFT[1]]))
            for g in np.arange(0, 18, 0.5)}
    rest = {g: round(overlap(m, au), 3) for g, m in rots.items()}
    best = min(rest, key=rest.get)
    down = []
    for h in np.arange(0.0, 20.01, 0.5):
        aum = moved(au, trimesh.transformations.translation_matrix([0, 0, h]))
        v = {g: overlap(m, aum) for g, m in rots.items()}
        g = min(v, key=v.get)
        down.append(dict(height_mm=round(float(h), 2), best_deg=g, overlap_mm3=round(v[g], 3)))
    cd = float(np.hypot(SHAFT[0] - a.AUGER_X, SHAFT[1] - a.AUGER_Z))
    return dict(centre_distance_mm=round(cd, 3), nominal_mm=32.0, best_deg=best, best_overlap_mm3=rest[best],
                worst_overlap_mm3=max(rest.values()), tooth_pitch_deg=18.0,
                clear_at_deg=[g for g, v in rest.items() if v <= EPS],
                auger_coming_down=dict(worst=max(down, key=lambda r: r["overlap_mm3"]), steps=down))


# ----------------------------------------------------------------------------- what the plate carries
def plate_change() -> dict:
    """Solid volume and centroid of the plate and its collar base, before and after, and what that does to
    the gravity torque about the hinge (solid PLA, 1.24 g/cm3: printed at 25 % infill it is less)."""
    old = trimesh.util.concatenate([d.placed_at("plate"), d.placed_at("tap-collar-base")])
    new = a.mesh(a.build("mounting-plate-arm"))
    res = {}
    for k, m in (("before", old), ("after", new)):
        vol = m.volume if k == "after" else d.placed_at("plate").volume + d.placed_at("tap-collar-base").volume
        c = m.center_mass if k == "after" else (d.placed_at("plate").center_mass * d.placed_at("plate").volume +
                                                d.placed_at("tap-collar-base").center_mass * d.placed_at("tap-collar-base").volume) / vol
        torque = vol / 1000 * 1.24 / 1000 * 9.81 * (c[1] - a.HINGE[0])      # N*mm, + pulls the outlet down
        res[k] = dict(volume_cm3=round(vol / 1000, 2), centroid_mm=np.round(c, 2).tolist(), torque_about_hinge_Nmm=round(torque, 1))
    return res


def play() -> dict:
    """How far the plate can shift along x between the towers, and the hinge's radial play."""
    gaps = {}
    for side in ("left", "right"):
        (t0, t1), (k0, k1), (g0, g1) = a.TOWERS[side], a.KNUCKLES[side], a.GEARS[side]
        if side == "left":
            before = dict(gear_side=round(t0 - g1, 2), knuckle_side=round(k0 - t1, 2))
            after = dict(before)
        else:
            before = dict(knuckle_side=round(t0 - k1, 2), gear_side=round(g0 - t1, 2))
            after = dict(knuckle_side=round(t0 + 0.3 - k1, 2), gear_side=round(g0 - t1, 2))
        gaps[side] = dict(before=before, after=after)
    return dict(tower_gaps_mm=gaps,
                hinge_radial_play_mm=dict(before="M5 (4.8-5.0) in a 5.3 mm hole in the tower and a 5.7 mm hole in the plate: "
                                                 "up to 0.25 + 0.45 = 0.7 mm across",
                                          after=f"{2 * a.PIN_R:.1f} mm pin in a {a.SEAT_W:.1f} mm seat: 0.2 mm across"))


def main():
    res = {}
    P0, P1 = old_parts(), new_parts()
    print("at rest ...", flush=True)
    res["at_rest"] = dict(before=clashes(P0), after=clashes(P1))
    print(json.dumps(res["at_rest"], indent=1), flush=True)
    print("tilt ...", flush=True)
    angles = list(np.arange(0, 60, 0.5)) + list(np.arange(60, 90.1, 1.0)) + list(-np.arange(0.5, 6.1, 0.5))
    res["tilt"] = dict(before=tilt_sweep(P0, TILTING_OLD, angles), after=tilt_sweep(P1, TILTING_NEW, angles))
    print(json.dumps(res["tilt"], indent=1), flush=True)
    print("insertion ...", flush=True)
    res["insertion"] = insertion_checks(P1)
    print(json.dumps(res["insertion"], indent=1), flush=True)
    res["stand"] = stand_checks(P1)
    print(json.dumps(res["stand"], indent=1), flush=True)
    res["transport"] = transport()
    res["servo_pinion_phase"] = pinion_phase(P1)
    print("stepper pinion ...", flush=True)
    res["stepper_pinion_20t"] = stepper_pinion(P1)
    print(json.dumps({k: v for k, v in res["stepper_pinion_20t"].items() if k != "auger_coming_down"}), flush=True)
    print(json.dumps(res["stepper_pinion_20t"]["auger_coming_down"]["worst"]), flush=True)
    res["plate"] = plate_change()
    res["play"] = play()
    res["cad_artifacts"] = CAD_ARTIFACTS
    print(json.dumps({k: res[k] for k in ("transport", "servo_pinion_phase", "plate", "play")}, indent=1), flush=True)
    (HERE / "checks.json").write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
