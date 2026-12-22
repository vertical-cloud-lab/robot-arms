#!/usr/bin/env python3
"""Design iterations on the features the FE (fea_parts.py) or the closed forms (../shigley.py) found failing (#94).

Each change is a small parametric CadQuery model of just that feature, re-run through the same CalculiX case as the
original, written to iterations/ as STEP and STL, and sliced in Bambu Studio (A1 mini, the part's own material and
settings, supports allowed anywhere except under bridges, as arm-doser/slice_doser.py's probe) to see that it still
needs no supports, and how long it takes. Results go into fea.json under "iterations".

    OMP_NUM_THREADS=2 python iterate.py                 # every iteration
    OMP_NUM_THREADS=2 python iterate.py hinge-cap       # only those whose names start with this
"""
from __future__ import annotations

import argparse
import json
import pathlib
import time

import numpy as np

import fea_parts as F

HERE = pathlib.Path(__file__).resolve().parent
ITER = HERE / "iterations"
import bambu_slice as bs  # noqa: E402  (fea_parts put station-concept on sys.path)

A = F.A
PROBE_PETG = {**bs.CLIP, **bs.SUPPORT_PROBE, "bridge_no_support": "1"}
PROBE_PLA_PLATE = {**bs.DOSER_PLATE, **bs.SUPPORT_PROBE, "bridge_no_support": "1"}
X_UP = np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float)      # slice_doser's: print z = level x (on its side)


def export(shape, name: str, R=np.eye(3)):
    """STEP in the part's own (level) frame; STL turned to its print orientation and set on the bed."""
    import cadquery as cq
    import trimesh
    ITER.mkdir(parents=True, exist_ok=True)
    step = ITER / f"{name}.step"
    cq.exporters.export(cq.Workplane().add(shape), str(step))
    m = A.mesh(shape)
    m.export(ITER / f"{name}.stl")
    t = np.eye(4)
    t[:3, :3] = R
    mp = m.copy()
    mp.apply_transform(t)
    mp.apply_translation(-mp.bounds[0])
    pstl = ITER / f"{name}-print.stl"
    mp.export(pstl)
    return step, pstl, float(shape.Volume())


def slice_it(pstl: pathlib.Path, material: str, settings: dict, name: str) -> dict:
    out3mf = ITER / f"{name}.gcode.3mf"
    try:
        bs.slice_part(pstl, "A1 mini", material, settings, out3mf)
        s = bs.summarize(out3mf)
        return {k: s[k] for k in ("filament_g", "support_g", "support_z_mm", "prediction_s", "studio_warnings")}
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[-500:]}


def two_caps(shape_l):
    """Both caps as slice_doser.two_caps lays them out: each on its side (print z = level x), 10 mm apart. The right
    cap is the left one moved along x by the towers' spacing (arm_doser builds them the same way)."""
    import trimesh
    m = A.mesh(shape_l)
    dx = (A.TOWERS["right"][0] + A.TOWERS["right"][1] - A.TOWERS["left"][0] - A.TOWERS["left"][1]) / 2
    t = np.eye(4)
    t[:3, :3] = X_UP
    left = m.copy()
    left.apply_transform(t)
    left.apply_translation(-left.bounds[0])
    right = m.copy()
    right.apply_translation((dx, 0, 0))
    right.apply_transform(t)
    right.apply_translation(-right.bounds[0])
    right.apply_translation((left.bounds[1][0] + 10.0, 0, 0))
    return trimesh.util.concatenate([left, right])


# ----------------------------------------------------------------------------- the iterations
def hinge_cap_variants():
    """The prong's root is a sharp inside corner, it is 10.7 mm long, and its barb's catch is 1.1 mm off its centre line,
    so the holding load bends it. Variants: 0.5 mm fillets at the root (the cavity leaves 0.7 mm behind the prong);
    the cavity taller so the prong is longer; and a 2.0 mm prong, longer still, for the holding load."""
    return [
        ("hinge-cap-fillet0.5", dict(root_r=0.5), "0.5 mm fillets at the prong's root"),
        ("hinge-cap-long-fillet0.5", dict(root_r=0.5, cavity_top=9.0),
         "0.5 mm root fillets and the cavity 1.5 mm taller, so the prong is 12.2 mm long (the cap 1.5 mm taller)"),
        ("hinge-cap-long3-fillet0.5", dict(root_r=0.5, cavity_top=10.5),
         "0.5 mm root fillets and the cavity 3 mm taller, so the prong is 13.7 mm long (the cap 3 mm taller)"),
        ("hinge-cap-t2-long3-fillet0.5", dict(root_r=0.5, cavity_top=10.5, prong_t=2.0),
         "a 2.0 mm prong (was 1.6), 13.7 mm long, 0.5 mm root fillets (the cap 3 mm taller): for the holding load"),
    ]


def run_hinge_cap(only):
    """Yields (name, result) one variant at a time, so each is saved as soon as it's done. The original cap goes
    through the same export and slice first, so the times compare like for like."""
    for name, kw, what in [("hinge-cap-original", dict(root_r=0.0), "as arm_doser.py has it (sharp root)")] + \
            hinge_cap_variants():
        if only and not any(name.startswith(o) for o in only):
            continue
        t0 = time.time()
        r = {"what": what, "parameters": {"prong_t": kw.get("prong_t", A.CAP_PRONG_T), "barb": kw.get("barb", A.CAP_BARB),
                                          "cavity_top": kw.get("cavity_top", 7.5), "root_r": kw.get("root_r", 0.0)}}
        s, _ = F.hinge_cap(r["parameters"]["prong_t"], r["parameters"]["barb"], r["parameters"]["cavity_top"],
                           r["parameters"]["root_r"])
        step, pstl, vol = export(s, name, X_UP)
        both = two_caps(s)
        bstl = ITER / f"{name}-both-print.stl"
        both.export(bstl)
        r["files"] = [str(p.relative_to(HERE)) for p in (step, ITER / f"{name}.stl", bstl,
                                                          ITER / f"{name}-both.gcode.3mf")]
        r["volume_cm3"] = round(vol / 1000, 3)
        r["slice_both_caps_A1mini_PETG"] = slice_it(bstl, "PETG", PROBE_PETG, f"{name}-both")
        print(name, json.dumps(r["slice_both_caps_A1mini_PETG"]), flush=True)
        if name != "hinge-cap-original":                     # the original's FE is fea_parts' hinge-cap cases
            r.update(F.case_hinge_cap(key=name, h_corner=0.08, **kw))
            r["holding"] = F.case_hinge_cap_hold(key=f"{name}-hold", **kw)
            print(name, json.dumps({k: r.get(k) for k in ("push_N", "peak_principal_pct")}), flush=True)
        r["wall_seconds"] = round(time.time() - t0, 1)
        yield name, r


def run_collar_clip(only):
    Y_UP = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)   # slice_doser's: flat, print z = level y
    for name, kw, what in (("collar-clip-original", dict(root_r=0.0), "as arm_doser.py has it (sharp roots)"),
                           ("collar-clip-fillet0.5", dict(root_r=0.5), "0.5 mm fillets where the legs meet the bridge")):
        if only and not any(name.startswith(o) for o in only):
            continue
        t0 = time.time()
        s, _ = F.collar_clip(0.0, A.CLIP_T, A.CLIP_BARB, 1.8, kw["root_r"])
        lev = s.moved(A.loc(A.EAR))                          # back into the level frame, as arm_doser exports it
        step, pstl, vol = export(lev, name, Y_UP)
        r = {"what": what, "files": [str(p.relative_to(HERE)) for p in (step, ITER / f"{name}.stl", pstl,
                                                                       ITER / f"{name}.gcode.3mf")],
             "volume_cm3": round(vol / 1000, 3)}
        r["slice_A1mini_PETG"] = slice_it(pstl, "PETG", PROBE_PETG, name)
        print(name, json.dumps(r["slice_A1mini_PETG"]), flush=True)
        if name != "collar-clip-original":
            r.update(F.case_collar_clip(key=name, h_corner=0.08, **kw))
            print(name, json.dumps({k: r.get(k) for k in ("push_N", "peak_principal_pct")}), flush=True)
        r["wall_seconds"] = round(time.time() - t0, 1)
        yield name, r


def pin_feature(d: float, flat: float):
    """The hinge pin as it is on the plate, for slicing: the gear's hub (a 12.3 mm disc, r 12) and the knuckle's
    end (a 12.5 mm block) standing on the bed as on the plate, joined by the pin, its flat down over the gap."""
    import cadquery as cq
    gear, tower, knuckle = (0.0, 12.3), (12.74, 25.04), (25.5, 38.0)
    z_axis = 20.0                                          # the axis's height over the bed in this feature
    pin = F.hinge_pin(d, flat, gear, tower, knuckle).moved(cq.Location(cq.Vector(0, 0, z_axis)))
    hub = cq.Solid.makeCylinder(12.0, gear[1] - gear[0], cq.Vector(gear[0], 0, z_axis), cq.Vector(1, 0, 0))
    hub = hub.fuse(A.box(gear[0], gear[1], -12.0, 12.0, 0.0, z_axis)).clean()
    kn = A.box(knuckle[0], knuckle[1], -6.25, 6.25, 0.0, z_axis + 6.25)
    return A.fuse(hub, pin, kn)


def run_pin(only):
    for d, flat in ((8.0, 3.4),):
        name = f"hinge-pin-d{d:g}"
        if only and not any(name.startswith(o) for o in only):
            continue
        t0 = time.time()
        step, pstl, vol = export(F.hinge_pin(d, flat), name)
        fstep, fstl, _ = export(pin_feature(d, flat), f"{name}-feature")
        r = {"what": (f"a {d:g} mm printed pin, flat {flat} mm below the axis (chord "
                      f"{2 * np.sqrt((d / 2) ** 2 - flat ** 2):.1f} mm), in place of the 6 mm one; the towers' seats "
                      f"become {d + 0.2:.1f} mm and the caps' tongue and prong move out 1 mm"),
             "files": [str(p.relative_to(HERE)) for p in (step, ITER / f"{name}.stl", fstep, ITER / f"{name}-feature.stl",
                                                          ITER / f"{name}-feature.gcode.3mf")]}
        r["slice_feature_A1mini_PLA_plate_settings"] = slice_it(fstl, "PLA", PROBE_PLA_PLATE, f"{name}-feature")
        _, bstl, _ = export(pin_feature(6.0, A.PIN_FLAT), "hinge-pin-d6-feature")
        r["slice_same_feature_with_the_6mm_pin"] = slice_it(bstl, "PLA", PROBE_PLA_PLATE, "hinge-pin-d6-feature")
        print(name, json.dumps({k: r[k] for k in r if k.startswith("slice")}), flush=True)
        r.update(F.case_hinge_pin(d=d, flat=flat, key=name))
        r["wall_seconds"] = round(time.time() - t0, 1)
        yield name, r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*")
    a = ap.parse_args()
    for fn in (run_hinge_cap, run_collar_clip, run_pin):
        for name, r in fn(a.only):
            F.save_into("iterations", name, r)


if __name__ == "__main__":
    main()
