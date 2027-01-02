#!/usr/bin/env python3
"""The changed doser with a 175 mm auger that prints on an A1 mini, and the turned motor clip against #193 (#94).

The A1 mini builds up to 180 mm tall, and #193's auger stands 250 mm on its outlet end. short_doser.py found where
75 mm can come out: the plain storage tube between the stepper's far end and the cap thread, where the tube has a
constant section, so cutting it out and closing the gap leaves the flight, the 44T gear, the outlet and the thread as
they are. This script does that cut on #193's own STEP (B-rep, so the result exports as STEP), puts the short auger
and the cap, 75 mm closer, into the changed doser of arm_doser.py, and checks it the way check_doser.py checks the
doser: what overlaps at rest, the tilt range, each step as a straight-line move, the cap screwing on, and what the
shorter tube changes (powder held, weight about the hinge).

It also checks the clip with its tab turned 90 degrees into a fin (monday/fixtures.py, deck C of Monday's runbook)
against #193's CAD, which the runbook had left for a check by hand.

    python short_auger.py          # writes cad/auger-short.{step,stl}, short_auger.json, and the assembled parts
                                   # (level frame, mm) to $FULL_ASSEMBLY_DIR (default /tmp/full-assembly/parts)

Needs fetch_193.py's cache. Overlaps are solid volumes from manifold3d, mm3; anything under 0.05 mm3 is touching.
"""
from __future__ import annotations

import json
import os
import pathlib
import time

import cadquery as cq
import manifold3d as mf
import numpy as np
import trimesh
from shapely.geometry import Polygon

import arm_doser as a
import check_doser as c
import doser193 as d

HERE = pathlib.Path(__file__).resolve().parent
OUT_PARTS = pathlib.Path(os.environ.get("FULL_ASSEMBLY_DIR", "/tmp/full-assembly")) / "parts"
TURNED_CLIP = HERE.parent / "monday" / "fixtures" / "motor-clip-turned.step"

CUT = 75.0             # mm out of the plain tube
Z_CUT = 146.17         # the slab z = 146.17..221.17 of the auger's own frame (short_doser.py: centred between the
#                        stepper's far end, 144.83 along the axis, and the start of the cap thread, 222.52)
A1_MINI_Z = 180.0      # the A1 mini's build height, mm
PLA, PETG = 1.24, 1.27  # g/cm3


def short_auger_own() -> cq.Shape:
    """#193's auger with z = Z_CUT..Z_CUT + CUT taken out and the gap closed, in the auger's own frame (z along its
    axis, the outlet at 0)."""
    s = d.solid("auger").val()
    bb = s.BoundingBox()
    big = 200.0
    near = s.intersect(cq.Solid.makeBox(big, big, Z_CUT - bb.zmin + 1.0, cq.Vector(-big / 2, -big / 2, bb.zmin - 1.0)))
    far = s.intersect(cq.Solid.makeBox(big, big, bb.zmax - (Z_CUT + CUT) + 1.0,
                                       cq.Vector(-big / 2, -big / 2, Z_CUT + CUT)))
    out = near.fuse(far.translate(cq.Vector(0, 0, -CUT))).clean()
    sols = out.Solids()
    assert len(sols) == 1, f"the short auger came out as {len(sols)} solids"
    return sols[0]


def cap_shift() -> np.ndarray:
    """4x4: the cap moves CUT mm toward the outlet along the auger's axis, in the level frame."""
    t = np.eye(4)
    t[:3, 3] = -CUT * d.level_transforms()["auger"][:3, 2]
    return t


def section_areas(m: trimesh.Trimesh, z: float) -> dict:
    """The tube's section at own z: the plastic, and the bore it encloses."""
    p = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1]).to_2D()[0]
    polys = list(p.polygons_full)
    outer = max(polys, key=lambda q: q.area)
    bore = sum(Polygon(i).area for i in outer.interiors)
    return {"plastic_mm2": round(outer.area, 2), "bore_mm2": round(bore, 2),
            "outer_d_mm": round(2 * np.sqrt((outer.area + bore) / np.pi), 2), "bore_d_mm": round(2 * np.sqrt(bore / np.pi), 2)}


def to_mf(m: trimesh.Trimesh) -> mf.Manifold:
    return c.to_manifold(m)


def from_mf(M: mf.Manifold) -> trimesh.Trimesh:
    g = M.to_mesh()
    return trimesh.Trimesh(np.asarray(g.vert_properties)[:, :3], np.asarray(g.tri_verts), process=False)


def assembled(short: bool = True, clip: str = "turned") -> dict[str, mf.Manifold]:
    """The changed doser, level, as check_doser.new_parts builds it, with the short auger and the cap 75 mm closer
    (short=True), and this PR's clip as drawn or turned."""
    P = dict(c.new_parts())
    if short:
        m = a.mesh(short_auger_own())
        m.apply_transform(d.level_transforms()["auger"])
        P["auger"] = to_mf(m)
        P["cap"] = c.moved(P["cap"], cap_shift())
    if clip == "turned":
        P["motor-clip"] = to_mf(a.mesh(a.level("plate", TURNED_CLIP)))
    return P


def cap_turning(P: dict[str, mf.Manifold], step_deg: float = 10.0) -> dict:
    """The cap's lugs go round as it screws on: turn the seated cap about the auger's axis and list what it meets
    (other than the auger, whose thread it is drawn into). Seated is its closest approach to the stepper's stop."""
    T = d.level_transforms()["auger"]
    o, ax = T[:3, 3], T[:3, 2]
    hits = {}
    for g in np.arange(0.0, 360.0, step_deg):
        t = trimesh.transformations.rotation_matrix(np.radians(g), ax, o)
        m = c.moved(P["cap"], t)
        for n, M in P.items():
            if n in ("cap", "auger") or not c.bbox_hit(m, M):
                continue
            v = c.overlap(m, M)
            if v > c.EPS:
                hits.setdefault(n, []).append((float(g), round(v, 2)))
    near = {}
    capm = from_mf(P["cap"])
    for n in ("mounting-plate-arm", "stepper", "c-clip-1", "motor-clip"):
        other = from_mf(P[n])
        # the nearest the cap's surface comes to the part, over the turn (the lugs sweep a circle about the axis)
        r_cap = np.linalg.norm(np.cross(capm.vertices - o, ax), axis=1).max()
        s_cap = (capm.vertices - o) @ ax
        v = other.vertices
        s = (v - o) @ ax
        r = np.linalg.norm(np.cross(v - o, ax), axis=1)
        inside = (s >= s_cap.min() - 0.5) & (s <= s_cap.max() + 0.5)
        near[n] = {"swept_radius_of_cap_mm": round(float(r_cap), 2),
                   "nearest_radius_of_part_within_caps_length_mm": round(float(r[inside].min()), 2) if inside.any() else None}
    return {"hits_while_turning": hits, "radial_room": near}


def along_axis(P: dict[str, mf.Manifold]) -> dict:
    """Each part's extent along the auger's axis, mm from the outlet end."""
    T = d.level_transforms()["auger"]
    o, ax = T[:3, 3], T[:3, 2]
    out = {}
    for n in ("auger", "cap", "c-clip-1", "c-clip-2", "stepper", "motor-clip", "tap-collar", "mounting-plate-arm"):
        s = (from_mf(P[n]).vertices - o) @ ax
        out[n] = [round(float(s.min()), 2), round(float(s.max()), 2)]
    return out


def moment_about_hinge(P: dict[str, mf.Manifold], tilting) -> dict:
    """The tilting group's weight times its lever arm about the hinge (solid parts, PLA; the stepper 180 g and the
    solenoid's three parts 7.0 g/cm3 as check_doser's transport()); N mm, plus = outlet end down."""
    y0 = d.HINGE_YZ[0]
    tot_m, tot_my = 0.0, 0.0
    for n in tilting:
        m = from_mf(P[n])
        if n == "stepper":
            mass = 0.180
        elif n.startswith("solenoid-") and n != "solenoid-strap":
            mass = m.volume / 1000 * 7.0 / 1000
        else:
            mass = m.volume / 1000 * PLA / 1000
        com = m.center_mass if m.is_volume else m.centroid
        tot_m += mass
        tot_my += mass * (com[1] - y0)
    return {"mass_g": round(tot_m * 1000, 1), "moment_Nmm": round(tot_my * 9.81, 1),
            "com_from_hinge_mm": round(tot_my / tot_m, 2)}


def main() -> None:
    t0 = time.time()
    res: dict = {"cut": {"length_mm": CUT, "auger_own_z_mm": [Z_CUT, Z_CUT + CUT]}}
    long_ = d.solid("auger").val()
    short = short_auger_own()
    sm, lm = a.mesh(short), a.mesh(long_)
    a.HERE.joinpath("cad").mkdir(exist_ok=True)
    cq.exporters.export(cq.Workplane().add(short), str(HERE / "cad" / "auger-short.step"))
    sm.export(HERE / "cad" / "auger-short.stl")
    h_long, h_short = float(lm.extents[2]), float(sm.extents[2])      # the meshes' extents: OCC's boxes are loose
    res["auger"] = {
        "height_mm": {"#193": round(h_long, 2), "short": round(h_short, 2)},
        "fits_a1_mini_height": bool(h_short <= A1_MINI_Z), "a1_mini_headroom_mm": round(A1_MINI_Z - h_short, 2),
        "volume_cm3": {"#193": round(long_.Volume() / 1000, 2), "short": round(short.Volume() / 1000, 2),
                       "removed": round((long_.Volume() - short.Volume()) / 1000, 3)},
        "watertight": bool(sm.is_watertight), "bodies": int(sm.body_count),
        "section_in_the_cut": section_areas(lm, Z_CUT + CUT / 2),
        "section_either_side_of_the_join": [section_areas(sm, Z_CUT - 0.5), section_areas(sm, Z_CUT + 0.5)],
        "plain_tube_own_z_mm": {"#193": [88.33, 222.52], "short": [88.33, round(222.52 - CUT, 2)]},
    }
    sec = res["auger"]["section_in_the_cut"]
    tube = {k: round((v[1] - v[0]) * sec["bore_mm2"] / 1000, 1) for k, v in res["auger"]["plain_tube_own_z_mm"].items()}
    res["auger"]["plain_tube_holds_cm3"] = tube
    res["auger"]["note"] = ("The plain tube is the powder's store: the flight below it only carries powder to the outlet. "
                            "Volumes are the bore's, not counting the cap's own space.")
    print(json.dumps(res["auger"], indent=1), flush=True)

    print("assembling ...", flush=True)
    P_long_drawn = dict(c.new_parts())
    variants = {"short auger, clip as drawn": assembled(True, "as drawn"),
                "short auger, turned clip": assembled(True, "turned"),
                "#193's auger, turned clip": assembled(False, "turned")}
    res["at_rest"] = {"#193's auger, clip as drawn (checks.json)": c.clashes(P_long_drawn)}
    for k, P in variants.items():
        res["at_rest"][k] = c.clashes(P)
    print(json.dumps(res["at_rest"], indent=1), flush=True)

    P = variants["short auger, turned clip"]
    res["along_the_axis_mm"] = {"#193's auger": along_axis(P_long_drawn), "short": along_axis(P)}
    rear = res["along_the_axis_mm"]["short"]["c-clip-1"]
    res["rear_c_clip_on_the_plain_tube"] = {"clip_mm": rear, "plain_tube_ends_mm": round(222.52 - CUT, 2),
                                           "room_mm": round(222.52 - CUT - rear[1], 2)}
    print(json.dumps(res["along_the_axis_mm"], indent=1), flush=True)

    print("cap turning ...", flush=True)
    res["cap_turning_seated"] = cap_turning(P)
    print(json.dumps(res["cap_turning_seated"], indent=1), flush=True)

    print("tilt ...", flush=True)
    angles = list(np.arange(0, 60, 0.5)) + list(np.arange(60, 90.1, 1.0)) + list(-np.arange(0.5, 6.1, 0.5))
    res["tilt"] = {k: c.tilt_sweep(Pv, c.TILTING_NEW, angles) for k, Pv in variants.items()}
    print(json.dumps(res["tilt"], indent=1), flush=True)

    res["moment_about_hinge"] = {"#193's auger": moment_about_hinge(P_long_drawn, c.TILTING_NEW),
                                 "short": moment_about_hinge(P, c.TILTING_NEW)}
    print(json.dumps(res["moment_about_hinge"], indent=1), flush=True)

    print("insertion ...", flush=True)
    res["insertion_short_auger_turned_clip"] = c.insertion_checks(P)
    print(json.dumps(res["insertion_short_auger_turned_clip"], indent=1), flush=True)

    # every part, assembled and level, for full_assembly.py
    OUT_PARTS.mkdir(parents=True, exist_ok=True)
    for n, M in P.items():
        from_mf(M).export(OUT_PARTS / f"{n}.stl")
    # the 20T actually built (PR #170), on the stepper's shaft; #193's CAD carries a module 1.3 placeholder
    c.pinion_20t_on_shaft().export(OUT_PARTS / "stepper-pinion-20t.stl")
    (OUT_PARTS / "index.json").write_text(json.dumps(sorted(P) + ["stepper-pinion-20t"], indent=1))
    res["seconds"] = round(time.time() - t0, 1)
    (HERE / "short_auger.json").write_text(json.dumps(res, indent=1) + "\n")
    print("done in", res["seconds"], "s")


if __name__ == "__main__":
    main()
