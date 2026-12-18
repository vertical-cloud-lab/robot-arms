"""#193's parts, placed as in the assembly and turned upright, as CadQuery solids and trimesh meshes.

The assembly is modelled with +Z pointing down; like powder-doser's assembly_193.py, this turns it
180 degrees about X, so +Z is up and +Y points to the auger's outlet end (the front). Units are mm.
Needs the cache fetch_193.py writes ($PD193_DIR, default /tmp/pd193).
"""
from __future__ import annotations

import functools
import json
import os
import pathlib

import numpy as np
import trimesh

CACHE = pathlib.Path(os.environ.get("PD193_DIR", "/tmp/pd193"))
FLIP = np.diag([1.0, -1.0, -1.0, 1.0])

# instance name in #193 -> our name
NAMES = {
    "Part 1 <4>": "base", "Part 1 <8>": "plate", "Part 1 <9>": "c-clip-1", "Part 1 <10>": "c-clip-2",
    "Part 1 <11>": "auger", "auger_cap <1>": "cap", "Body1 <1>": "tap-collar", "tap_collar_base <1>": "tap-collar-base",
    "Spur gear (14 teeth) <1>": "servo-pinion-1", "Spur gear (14 teeth) <2>": "servo-pinion-2",
    "Part 1 <3>": "side-bracket-a", "Part 1 <2>": "side-bracket-b", "Part 1 <1>": "back-bracket",
    "Part 1 <5>": "leg-1", "Part 1 <6>": "leg-2", "Part 1 <7>": "leg-3",
    "Stepper Pinion <1>": "stepper-pinion-193", "stepper_motor <1>": "stepper",
    "solenoid_coil <1>": "solenoid-coil", "solenoid_plunger <1>": "solenoid-plunger", "solenoid_yoke <1>": "solenoid-yoke",
    "MG-996R <1>": "servo-spline-1", "MG-996R <2>": "servo-body-1", "MG-996R <3>": "servo-spline-2", "MG-996R <4>": "servo-body-2",
}
FILES = {  # our name -> file stem in the cache
    "base": "base", "plate": "mounting-plate", "c-clip-1": "c-clip", "c-clip-2": "c-clip", "auger": "auger",
    "cap": "auger-cap", "tap-collar": "tap-collar", "tap-collar-base": "tap-collar-base",
    "servo-pinion-1": "servo-pinion", "servo-pinion-2": "servo-pinion",
    "side-bracket-a": "side-bracket-a", "side-bracket-b": "side-bracket-b", "back-bracket": "back-bracket",
    "leg-1": "wood-leg", "leg-2": "wood-leg", "leg-3": "wood-leg", "stepper-pinion-193": "stepper-pinion-193",
    "stepper": "stepper-motor", "solenoid-coil": "solenoid-coil", "solenoid-plunger": "solenoid-plunger",
    "solenoid-yoke": "solenoid-yoke", "servo-spline-1": "servo-spline", "servo-body-1": "servo-body",
    "servo-spline-2": "servo-spline", "servo-body-2": "servo-body",
}


@functools.cache
def transforms() -> dict[str, np.ndarray]:
    """Our name -> 4x4 transform (mm) from the part's own frame to the upright assembly frame."""
    asm = json.loads((CACHE / "assembly.json").read_text())
    ra = asm["rootAssembly"]
    inst = {i["id"]: i for i in ra["instances"]}
    out = {}
    for occ in ra["occurrences"]:
        i = inst[occ["path"][-1]]
        t = np.array(occ["transform"], float).reshape(4, 4)
        t[:3, 3] *= 1000.0
        out[NAMES[i["name"]]] = FLIP @ t
    return out


@functools.cache
def solid(stem: str):
    """The part's CadQuery solid, in its own frame (mm). STEP parts only."""
    import cadquery as cq
    return cq.importers.importStep(str(CACHE / f"{stem}.step"))


def to_mesh(wp, tol: float = 0.02, ang: float = 0.1) -> trimesh.Trimesh:
    """Tessellate a CadQuery Workplane or Shape into one trimesh mesh (mm)."""
    shape = wp.val() if hasattr(wp, "val") else wp
    if hasattr(wp, "vals") and len(wp.vals()) > 1:
        import cadquery as cq
        shape = cq.Compound.makeCompound([v for v in wp.vals() if isinstance(v, cq.Shape)])
    v, f = shape.tessellate(tol, ang)
    return trimesh.Trimesh(np.array([(p.x, p.y, p.z) for p in v]), np.array(f), process=True)


@functools.cache
def part_mesh(stem: str) -> trimesh.Trimesh:
    p = CACHE / f"{stem}.stl"
    if p.exists():
        return trimesh.load(p, force="mesh")
    return to_mesh(solid(stem))


def placed(name: str) -> trimesh.Trimesh:
    m = part_mesh(FILES[name]).copy()
    m.apply_transform(transforms()[name])
    return m


def all_placed() -> dict[str, trimesh.Trimesh]:
    return {n: placed(n) for n in transforms()}


# ----------------------------------------------------------------------------- the hinge and the tilt
# Cylindrical 12 (plate to Base): the hinge axis runs along x through (y, z) = HINGE_YZ, mm.
HINGE_YZ = (59.2, 37.4)
# The parts that tilt with the plate.
TILTING = ("plate", "c-clip-1", "c-clip-2", "auger", "cap", "tap-collar", "tap-collar-base", "stepper-pinion-193",
           "stepper", "solenoid-coil", "solenoid-plunger", "solenoid-yoke")


def snapshot_tilt_deg() -> float:
    """The plate's tilt in the assembly snapshot, outlet end down positive (19.9 degrees)."""
    t = transforms()["auger"]
    # the auger's axis in the world: Cylindrical 24/25 give it as the cap->outlet direction (0, .94, -.34)
    return 19.9


def tilt_about_hinge(deg: float) -> np.ndarray:
    """4x4 rotation by deg about the hinge axis; positive lowers the outlet end (+y)."""
    a = np.radians(-deg)
    c, s = np.cos(a), np.sin(a)
    y0, z0 = HINGE_YZ
    r = np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1.0]])
    t0 = np.eye(4); t0[1, 3], t0[2, 3] = -y0, -z0
    t1 = np.eye(4); t1[1, 3], t1[2, 3] = y0, z0
    return t1 @ r @ t0


def level_transforms(tilt_deg: float = 0.0) -> dict[str, np.ndarray]:
    """Transforms with the plate group turned to tilt_deg (0 = auger level)."""
    out = dict(transforms())
    fix = tilt_about_hinge(tilt_deg - snapshot_tilt_deg())
    for n in TILTING:
        out[n] = fix @ out[n]
    return out


def placed_at(name: str, tilt_deg: float = 0.0) -> trimesh.Trimesh:
    m = part_mesh(FILES[name]).copy()
    m.apply_transform(level_transforms(tilt_deg)[name])
    return m
