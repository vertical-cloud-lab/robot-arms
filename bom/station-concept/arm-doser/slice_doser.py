"""Slice each changed part and its #193 original in Bambu Studio, in the same print orientation, and compare the
supports Studio puts under them (#94).

Uses ../bambu_slice.py (Bambu Studio 2.09 on its own command line, same engine and presets as the GUI). Every part
is sliced with supports switched on everywhere (tree, threshold 30 degrees), so the support grams say whether a part
needs supports at all. The plate is also sliced with powder-doser's own settings for it (supports from the build plate
only), with and without the gear cradles.

    python slice_doser.py              # writes cad/print/*.stl, sliced/*.gcode.3mf and slicing.json
    python slice_doser.py plate base   # only the jobs whose names start with these
"""
from __future__ import annotations

import json
import pathlib
import sys

import numpy as np
import trimesh

import arm_doser as a
import doser193 as d

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import bambu_slice as bs  # noqa: E402

PRINT = HERE / "cad" / "print"
SLICED = HERE / "sliced"

# level frame -> print frame (rows), each part the way up it prints
ID = np.eye(3)
Z_FLIP = np.diag([1.0, -1.0, -1.0])     # turned over about x: a part's top down
Y_UP = np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float)       # print z = level y: flange, closed end or face down
Y_DOWN = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)     # print z = -level y: the auger on its outlet end
X_UP = np.array([[0, 0, -1], [0, 1, 0], [1, 0, 0]], float)       # print z = level x: on its side
U_UP = np.vstack([a.E_Y, a.E_W, a.E_U])                           # print z along the plunger: the strap on its side

# supports allowed anywhere, threshold 30 degrees, but bridges left to bridge (Studio supports them by default)
PROBE = {**bs.SUPPORT_PROBE, "bridge_no_support": "1"}
PETG = {**bs.CLIP, **PROBE}
# powder-doser's settings with Studio's "Don't support bridges" ticked (its tree supports ignore it, as it turns out)
BRIDGES = {**bs.DOSER_PLATE, "bridge_no_support": "1"}
# powder-doser's settings with supports off: the cradles hold the gears up, and the pins bridge the tower gaps
NO_SUPPORT = {**bs.DOSER_PLATE, "enable_support": "0"}


def lev(name: str) -> trimesh.Trimesh:
    return d.placed_at(name, 0.0)


def new(name: str) -> trimesh.Trimesh:
    return a.mesh(a.build(name))


def pinion_20t(changed: bool) -> trimesh.Trimesh:
    return a.stepper_pinion_20t() if changed else trimesh.load(a.PINION_20T)


def short_auger() -> trimesh.Trimesh:
    """short_auger.py's 175 mm auger (cad/auger-short.stl, in the auger's own frame), placed level like #193's."""
    m = trimesh.load(HERE / "cad" / "auger-short.stl", force="mesh")
    m.apply_transform(d.level_transforms()["auger"])
    return m


def two_caps() -> trimesh.Trimesh:
    """Both hinge caps on their sides, 10 mm apart: each turned on its own, then set side by side."""
    left = orient(new("hinge-cap-left"), X_UP)
    right = orient(new("hinge-cap-right"), X_UP)
    right.apply_translation((left.bounds[1][0] + 10.0, 0, 0))
    return trimesh.util.concatenate([left, right])


def stand_pins() -> trimesh.Trimesh:
    """All twelve stand pins in a 4 x 3 grid, 16 mm apart, heads down."""
    ms = []
    for k, grip in enumerate([16.0] * 4 + [15.5] * 6 + [13.8] * 2):
        m = new(f"stand-pin-{grip:g}").copy()
        m.apply_translation((16.0 * (k % 4), 16.0 * (k // 4), 0))
        ms.append(m)
    return trimesh.util.concatenate(ms)


def orient(m: trimesh.Trimesh, R: np.ndarray) -> trimesh.Trimesh:
    m = m.copy()
    t = np.eye(4)
    t[:3, :3] = R
    m.apply_transform(t)
    m.apply_translation(-m.bounds[0])
    return m


JOBS = [  # name, mesh maker, rotation, printer, material, settings, why
    ("plate-193", lambda: trimesh.util.concatenate([lev("plate"), lev("tap-collar-base")]), ID, "A1 mini", "PLA",
     bs.DOSER_PLATE, "#193's plate and tap-collar base, with powder-doser's settings (supports from the bed)"),
    ("plate-arm", lambda: new("mounting-plate-arm"), ID, "A1 mini", "PLA", bs.DOSER_PLATE,
     "the changed plate alone, the same settings"),
    ("plate-arm-cradles", lambda: trimesh.util.concatenate([new("mounting-plate-arm"), new("gear-cradles")]), ID,
     "A1 mini", "PLA", bs.DOSER_PLATE, "the changed plate with its two gear cradles, the same settings"),
    ("plate-arm-cradles-probe", lambda: trimesh.util.concatenate([new("mounting-plate-arm"), new("gear-cradles")]), ID,
     "A1 mini", "PLA", PROBE, "the same, supports allowed anywhere except under bridges"),
    ("plate-193-probe", lambda: trimesh.util.concatenate([lev("plate"), lev("tap-collar-base")]), ID, "A1 mini", "PLA",
     PROBE, "#193's plate and collar base, supports allowed anywhere except under bridges"),
    ("plate-193-bridges", lambda: trimesh.util.concatenate([lev("plate"), lev("tap-collar-base")]), ID, "A1 mini",
     "PLA", BRIDGES, "#193's plate and collar base, powder-doser's settings with Don't support bridges ticked"),
    ("plate-arm-cradles-bridges", lambda: trimesh.util.concatenate([new("mounting-plate-arm"), new("gear-cradles")]),
     ID, "A1 mini", "PLA", BRIDGES, "the changed plate and cradles, powder-doser's settings with Don't support "
                                    "bridges ticked"),
    ("plate-193-nosupport", lambda: trimesh.util.concatenate([lev("plate"), lev("tap-collar-base")]), ID, "A1 mini",
     "PLA", NO_SUPPORT, "#193's plate and collar base, powder-doser's settings with supports off, for comparison"),
    ("plate-arm-cradles-nosupport", lambda: trimesh.util.concatenate([new("mounting-plate-arm"), new("gear-cradles")]),
     ID, "A1 mini", "PLA", NO_SUPPORT, "the changed plate and cradles, powder-doser's settings with supports off: "
                                       "how it should be printed"),
    ("base-193", lambda: lev("base"), ID, "H2D", "PLA", PROBE, "#193's Base, posts up"),
    ("base-arm", lambda: new("base-arm"), ID, "H2D", "PLA", PROBE, "the changed Base, posts up"),
    ("c-clip-193", lambda: lev("c-clip-2"), Y_UP, "A1 mini", "PLA", PROBE, "#193's C-clip on its side"),
    ("c-clip-arm", lambda: new("c-clip-arm-front"), Y_UP, "A1 mini", "PLA", PROBE, "the changed C-clip on its side"),
    ("tap-collar-193", lambda: lev("tap-collar"), Y_UP, "A1 mini", "PLA", PROBE, "#193's tap collar, flange down"),
    ("tap-collar-arm", lambda: new("tap-collar-arm"), Y_UP, "A1 mini", "PLA", PROBE, "the changed collar, flange down"),
    ("cap-193", lambda: lev("cap"), Y_UP, "A1 mini", "PLA", PROBE, "#193's auger cap, closed end down"),
    ("cap-arm", lambda: new("auger-cap-arm"), Y_UP, "A1 mini", "PLA", PROBE, "the changed cap, closed end down"),
    ("servo-pinion-193", lambda: lev("servo-pinion-2"), X_UP, "A1 mini", "PLA", PROBE, "#193's servo pinion, flat"),
    ("servo-pinion-arm", lambda: new("servo-pinion-arm"), X_UP, "A1 mini", "PLA", PROBE,
     "the changed servo pinion, flat, socket up"),
    ("stepper-pinion-170", lambda: pinion_20t(False), ID, "A1 mini", "PLA", PROBE, "PR #170's 20T pinion, flat"),
    ("stepper-pinion-arm", lambda: pinion_20t(True), ID, "A1 mini", "PLA", PROBE, "the 20T pinion with bore lead-ins"),
    ("hinge-cap", two_caps, ID, "A1 mini", "PETG", PETG, "both hinge caps, on their sides, PETG, solid"),
    ("solenoid-strap", lambda: new("solenoid-strap"), U_UP, "A1 mini", "PETG", PETG,
     "the solenoid strap, on its side, PETG, solid"),
    ("collar-clip", lambda: new("collar-clip"), Y_UP, "A1 mini", "PETG", PETG, "the collar clip, flat, PETG, solid"),
    ("stand-pins", lambda: stand_pins(), Z_FLIP, "A1 mini", "PETG", PETG,
     "the twelve stand pins (4 x 16, 6 x 15.5, 2 x 13.8 mm grip), standing on their heads, PETG, solid"),
    ("auger-193", lambda: lev("auger"), Y_DOWN, "H2D", "PLA", PROBE, "#193's auger, standing on its outlet end"),
    ("auger-arm-sleeve", lambda: trimesh.util.concatenate([lev("auger"), new("auger-sleeve")]), Y_DOWN, "H2D", "PLA",
     PROBE, "the auger with its slip-off sleeve, standing on its outlet end"),
    ("auger-193-lab", lambda: lev("auger"), Y_DOWN, "H2D", "PLA", bs.DOSER_PLATE,
     "#193's auger on its outlet end, powder-doser's settings (tree supports from the bed only)"),
    ("auger-arm-sleeve-lab", lambda: trimesh.util.concatenate([lev("auger"), new("auger-sleeve")]), Y_DOWN, "H2D", "PLA",
     bs.DOSER_PLATE, "the auger with its sleeve, powder-doser's settings: how it should be printed"),
    ("auger-short-sleeve-lab", lambda: trimesh.util.concatenate([short_auger(), new("auger-sleeve")]), Y_DOWN,
     "A1 mini", "PLA", bs.DOSER_PLATE, "the 175 mm auger (short_auger.py) with its sleeve, powder-doser's settings, on "
     "the A1 mini"),
]


def main(only: list[str]) -> None:
    PRINT.mkdir(parents=True, exist_ok=True)
    SLICED.mkdir(exist_ok=True)
    out_path = HERE / "slicing.json"
    res = json.loads(out_path.read_text()) if out_path.exists() else {}
    res["studio"] = bs.studio_version()
    for name, make, R, printer, mat, over, why in JOBS:
        if only and not any(name.startswith(o) for o in only):
            continue
        stl = PRINT / f"{name}.stl"
        orient(make(), R).export(stl)
        print(name, "...", flush=True)
        try:
            path = bs.slice_part(stl, printer, mat, over, SLICED / f"{name}.gcode.3mf")
            s = bs.summarize(path)
            res[name] = dict(why=why, printer=printer, material=mat, **{k: s[k] for k in (
                "filament_g", "support_g", "support_share", "support_z_mm", "prediction_s", "studio_warnings")})
        except Exception as e:  # noqa: BLE001 - record and carry on
            res[name] = dict(why=why, error=str(e)[-400:])
        print(" ", json.dumps(res[name]), flush=True)
        out_path.write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
