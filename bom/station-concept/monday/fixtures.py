"""Monday's printed parts (#94): the motor cradle, the clip with its tab turned, and a rack for it. Each is modelled
in CadQuery from the same numbers the MuJoCo cell runs (cell.py, animate_station.py), then sliced in Bambu Studio
(bambu_slice.py) on the lab's presets.

- motor-cradle: one NEMA-11 lying on its side, pinion on, as the plate takes it (its axis along the cradle's x, the
  shaft to -x). Two blocks hold the body's ends 12 mm up (animate_station's BIN_H) with 4 mm lips each side, a stop
  at each end face, and nothing within 2 mm of where the 28 mm sleeves come down on its sides. Two #4 wood screws
  (or double-sided tape) hold it to the table. 90 x 40 mm.
- motor-clip-turned: doser_dfa.clip_solid with the tab turned 90 deg: a fin 6 mm thick along the wall that runs over
  the cap and the tongue, so the fingers close along the wall, as they do on the motor, and their ends sit over the
  cap to press it on (cell.set_tab). "T" on the tongue's back face. Printed on its side like the first clip.
- clip-rack-turned: printed_tooling.clip_rack at the turned clip's 28 mm pitch, so the 28 mm wide sleeves clear the
  next clip by about 6 mm.

    python monday/fixtures.py             # writes monday/fixtures/ (STEP, STL, sliced .gcode.3mf, slicing.json)
    python monday/fixtures.py --no-slice  # CAD only
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cell                                   # noqa: E402  (puts animate_station on the path)
import animate_station as st                  # noqa: E402
import cadquery as cq                         # noqa: E402

OUT = HERE / "fixtures"
CACHE = pathlib.Path("/tmp/station-concept-cache")
MM = 1000.0


def blk(x0, x1, y0, y1, z0, z1) -> cq.Workplane:
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


# The lips either side of the motor stand this far off its sides (mm). They only keep it from sliding off: the
# sleeves close together and centre it, so its place across doesn't matter, but past the lips the closing sleeves
# push the arm sideways instead. 1.0 mm (it was 0.4) roughly halves that side load for a hand 1-2 mm off, and lets
# a stiff arm be 1.5 mm off instead of 1.0 (cradle_pick.py). The end stops stay at 0.4 mm: along its axis nothing
# centres the motor, and where it sits there is where it lands in the plate (insertion.py).
SIDE_CLEAR = 1.0


def motor_cradle() -> cq.Workplane:
    """Holder frame, mm: x along the motor's axis, its middle at HOLDER_PICK, z up from the table."""
    hx, hy = (v * MM for v in cell.HOLDER_HALF)
    mx = cell.HOLDER_PICK[0] * MM
    W, L = st.MOTOR_W * MM, st.MOTOR_L * MM
    z_bot = st.BIN_H * MM                       # the motor's underside: 12 mm, as in the simulation
    sleeve = 14.0                               # the sleeves are 28 mm wide, centred on the grasp (along x)
    clear = 2.0
    base = blk(-hx, hx, -hy, hy, 0, 3).edges("|Z").fillet(4)
    front, back = mx - L / 2, mx + L / 2        # the body's end faces (the shaft comes out of the front)
    sup_f = (front, mx - sleeve - clear)        # under the body, outside the sleeves' span
    sup_b = (mx + sleeve + clear, back)
    c = base
    for x0, x1 in (sup_f, sup_b):
        c = c.union(blk(x0, x1, -W / 2 + 1, W / 2 - 1, 3, z_bot))
        for s in (-1, 1):                       # lips either side, SIDE_CLEAR off the body
            y0 = s * (W / 2 + SIDE_CLEAR)
            y1 = s * (W / 2 + SIDE_CLEAR + 2.5)
            c = c.union(blk(x0, x1, min(y0, y1), max(y0, y1), 3, z_bot + 4))
    # the stops: behind the back face, and in front under the boss (which starts 3 mm above the body's underside)
    c = c.union(blk(back + 0.4, back + 2.9, -W / 2 + 2, W / 2 - 2, 3, z_bot + 6))
    c = c.union(blk(front - 2.9, front - 0.4, -W / 2 + 2, W / 2 - 2, 3, z_bot + 2.5))
    # two countersunk holes for #4 wood screws, past each end
    for x in (-hx + 5.0, hx - 5.0):
        c = c.cut(cq.Workplane("XY").center(x, 0).circle(1.7).extrude(3.0))
        c = c.cut(cq.Workplane("XY").workplane(offset=1.4).center(x, 0).circle(1.7).workplane(offset=1.6)
                  .circle(3.3).loft())
    return c


def turned_clip() -> cq.Workplane:
    import doser_dfa as dd
    cell.set_tab("turned")
    try:
        c = dd.clip_solid(mark="T")
    finally:
        cell.set_tab("as drawn")
    return c


def turned_rack() -> cq.Workplane:
    import printed_tooling as pt
    cell.set_tab("turned")
    try:
        r = pt.clip_rack()
    finally:
        cell.set_tab("as drawn")
    return r


def to_bed(w: cq.Workplane) -> cq.Workplane:
    bb = w.val().BoundingBox()
    return w.translate((-bb.xmin, -bb.ymin, -bb.zmin))


def export(w: cq.Workplane, name: str, print_pose: cq.Workplane | None = None) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    import doser_dfa as dd
    dd.step_of(w, OUT / f"{name}.step")               # a fixed header, so an unchanged part makes no diff
    cq.exporters.export(w, str(OUT / f"{name}.stl"), tolerance=0.02, angularTolerance=0.2)
    p = to_bed(print_pose if print_pose is not None else w)
    cq.exporters.export(p, str(OUT / f"{name}-print.stl"), tolerance=0.02, angularTolerance=0.2)
    bb = p.val().BoundingBox()
    return {"size_mm": [round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
            "volume_cm3": round(w.val().Volume() / 1000, 2), "solids": len(w.solids().vals())}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-slice", action="store_true")
    a = ap.parse_args()
    parts = {}
    cradle = motor_cradle()
    parts["motor-cradle"] = export(cradle, "motor-cradle")
    clip = turned_clip()
    # on its side like the first clip: the wall's front face (y0) on the bed
    parts["motor-clip-turned"] = export(clip, "motor-clip-turned", clip.rotate((0, 0, 0), (1, 0, 0), 90))
    rack = turned_rack()
    parts["clip-rack-turned"] = export(rack, "clip-rack-turned")
    for k, v in parts.items():
        assert v["solids"] == 1, (k, v)
    res = {"parts": parts}
    old = OUT / "fixtures.json"
    if a.no_slice and old.exists():                      # keep the slices already made
        res.update({k: v for k, v in json.loads(old.read_text()).items() if k != "parts"})
    if not a.no_slice:
        import bambu_slice as bs
        jobs = [("motor-cradle", "A1 mini", "PLA", {}, "fixture, stock 0.20 mm Standard"),
                ("motor-clip-turned", "A1 mini", "PETG", bs.CLIP, "the clip's own settings (bambu_slice.CLIP): "
                                                               "PETG HF, 3 walls, solid"),
                ("clip-rack-turned", "A1 mini", "PLA", {}, "fixture, stock 0.20 mm Standard")]
        # two print jobs for Monday: the PLA fixtures on one A1 mini plate (the cradle turned 90 deg to fit), and
        # the two clips, as drawn and turned, together in PETG for the hand test
        import trimesh
        m = trimesh.load(OUT / "motor-cradle-print.stl")
        m.apply_transform(trimesh.transformations.rotation_matrix(1.5707963, (0, 0, 1)))
        m.export(CACHE / "motor-cradle-turned90.stl")
        bs.side_by_side([CACHE / "motor-cradle-turned90.stl", HERE.parent / "dfa" / "tooling" / "clip_rack.stl",
                         OUT / "clip-rack-turned-print.stl"], OUT / "plate-fixtures-print.stl")
        bs.side_by_side([HERE.parent / "dfa" / "motor-clip-print.stl", OUT / "motor-clip-turned-print.stl"],
                        OUT / "plate-clips-print.stl")
        jobs += [("plate-fixtures", "A1 mini", "PLA", {}, "one plate: the motor cradle, the clip rack as drawn "
                                                          "(dfa/tooling) and the rack for the turned clip"),
                 ("plate-clips", "A1 mini", "PETG", bs.CLIP, "one plate: the clip as drawn (dfa/motor-clip) and "
                                                            "the turned one, for the hand test")]
        res["bambu_studio"] = bs.studio_version()
        res["slices"] = {}
        for name, printer, mat, over, why in jobs:
            out = OUT / f"{name}.gcode.3mf"
            bs.slice_part(OUT / f"{name}-print.stl", printer, mat, over, out, log=OUT / f"{name}.log")
            sm = bs.summarize(out)
            res["slices"][name] = {"printer": printer, "material": mat, "why": why,
                                   **{k: sm[k] for k in ("prediction_s", "filament_g", "support_g", "layers",
                                                         "studio_warnings")}}
            (OUT / f"{name}.log").unlink(missing_ok=True)
            print(name, json.dumps(res["slices"][name]), flush=True)
    (OUT / "fixtures.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(parts))


if __name__ == "__main__":
    main()
