#!/usr/bin/env python3
"""A short powder doser whose every printed part fits a Bambu Lab A1 mini, 180 x 180 x 180 mm (#94).

Three printed parts of powder-doser's current doser (the #193 Onshape assembly) are too big for the
A1 mini: the auger (250 mm tall), the back stand bracket (212.9 mm long) and the Base (190 x 190 mm).
This script makes a "short doser" from that assembly:

1. The auger loses 75 mm of its plain storage tube, the bare stretch between the 44T gear and the cap
   thread, so it stands 175 mm tall on its outlet end. The flight, gear, outlet and thread are untouched.
2. The back stand bracket loses the same 75 mm from its two rails, whose section is constant, so it is
   137.9 mm long.
3. The Base is cut in two on its mirror plane (x = 0). A 4 mm printed splice plate under the seam joins
   the halves with 4 countersunk M3 screws, and the back bracket, which already bolts under the Base's
   tail, joins them there.

The auger cap, and the back leg on the end of the back bracket, move 75 mm toward the mounting plate.
Every other part stays put. The script checks the cuts (watertight, one body, no step at the join), that
nothing new collides, and how each printed part lies on the A1 mini's bed.

Both long parts are cut where the exported mesh has no vertices at all, so every face crossing the cut
is one long, straight facet of a wall that runs along the part (Onshape exports a pure extrusion that
way). Moving every vertex beyond the cut back by 75 mm is then the same as cutting at two planes,
translating the far piece and welding the two, but it adds no vertices and leaves no seam to weld.
manifold3d's cut, translate and union gives the same volume to within about 1 mm3 and is run as a check.

Writes, in short-doser/ (the script owns that directory and rewrites it):

    assembly.json      every instance with its STL and 4x4 transform, in a193.json's convention
    parts.json         each printed part: size as printed, rotation, fit, volume and supports
    *.stl              the assembly's meshes, mm, each in its part's own frame
    print/*.stl        each printed part as it lies on the A1 mini's bed, z = 0 on the bed
    short_doser.png    the short doser beside the #193 doser, from two angles

    MUJOCO_GL=egl python short_doser.py
"""

from __future__ import annotations

import collections
import json
import math
import os
import pathlib
import tempfile
import time

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import fast_simplification  # noqa: E402
import manifold3d as mf  # noqa: E402
import mujoco  # noqa: E402
import trimesh  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from scipy.spatial import ConvexHull  # noqa: E402
from shapely.geometry import Polygon  # noqa: E402

# ----------------------------------------------------------------------------- inputs

# powder-doser's #193 Onshape assembly (assembly f866631c78fbefd61e6856e4, microversion
# a29e4b9e2e77eeb6ca022df6), with every part exported as STL through Onshape's REST API.
PD = pathlib.Path("/tmp/pd")
A193_JSON = PD / "a193.json"        # instances, each with a 4x4 transform (metres), and the mates
STL_DIR = PD / "onshape"            # one binary STL per part, mm, in the part's own frame
STL_INDEX = STL_DIR / "index.json"  # "{documentId}/{documentVersion}/{elementId}/{partId}" -> file stem
# Meshes over 60k faces were decimated for viewing; the full-resolution export is "<stem>.stl.orig".

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "short-doser"
PRINT_DIR = OUT / "print"

CUT = 75.0            # mm taken out of the auger and the back bracket
BED = 180.0           # A1 mini build volume, mm, in x, y and z
MARGIN = 3.0          # mm clear of the bed's edges all round
OVERHANG = 45.0       # degrees from vertical: a downward face steeper than this needs support
SUPPORT_AREA = 20.0   # mm2 of such faces with nothing under them but the bed: "likely needs supports"
MAX_RENDER_FACES = 200_000

# The splice under the Base's seam, in the Base's part frame (mm): x across the seam, y along the
# auger, z up, the underside at z = 0.
SPLICE_X = 22.0       # the plate spans x = -22..+22
SPLICE_T = 4.0        # thick, under the Base (z = -4..0)
SPLICE_R = 3.0        # corner radius
SPLICE_GAP = 1.0      # clear of the back bracket's end, which bolts under the Base's tail
HOLE_D = 3.4          # M3 clearance
CSK_D = 7.0           # 90-degree countersink in the Base's top face for an ISO 10642 M3 head (dk 6.72):
#                       the mounting plate's underside is only ~3 mm above that face
HOLE_X = 11.0         # holes at x = +-11, two each side of the seam
HOLE_INSET = 9.5      # holes this far in from the splice's ends

# Each part in #193, by Onshape documentId prefix and partId: (STL name, what it is, printed?)
PARTS = {
    ("51aa3e", "JHD"): ("auger-short", "Auger: storage tube with the internal flight, 44T gear and cap thread, "
                                       "75 mm shorter", True),
    ("ed1414", "KFfT"): ("auger-cap", "Auger cap, screws onto the auger's thread", True),
    ("53e9cc", "JHD"): ("mounting-plate", "Mounting plate, one piece with both 28T tilt gears and links", True),
    ("5e6db8", "JHD"): ("c-clip", "Flexible bracket (C-clip) holding the auger on the mounting plate", True),
    ("b0b9ae", "JFD"): ("tap-collar", "Tap collar, the solenoid taps the auger through it", True),
    ("ed1414", "KFXT"): ("tap-collar-base", "Tap-collar base (hard stop)", True),
    ("35ecac", "JHD"): ("servo-pinion", "Servo pinion, 14T", True),
    ("0401d5", "JHD"): ("stepper-pinion-193", "Stepper pinion, 20T, as in #193 (module 1.3; the auger's 44T gear "
                                              "is module 1.0)", True),
    ("3493a0", "JHD"): ("side-bracket-a", "Stand bracket, side (one of a mirror pair)", True),
    ("3493a0", "JVD"): ("side-bracket-b", "Stand bracket, side (the mirror image)", True),
    ("6cb518", "JHD"): ("back-bracket-short", "Stand bracket, back, 75 mm shorter", True),
    ("68b18e", "JHD"): ("base", "Base (stand)", True),  # becomes base-half-left, base-half-right and base-splice
    ("659ee3", "JHD"): ("wood-leg", "Wood leg, 250 mm", False),
    ("ed1414", "KFnT"): ("stepper-motor", "NEMA-11 stepper motor", False),
    ("ed1414", "KFXU"): ("solenoid-coil", "Push-pull solenoid: coil", False),
    ("ed1414", "KF7T"): ("solenoid-plunger", "Push-pull solenoid: plunger", False),
    ("ed1414", "KFbU"): ("solenoid-yoke", "Push-pull solenoid: frame", False),
    ("862c1d", "JFH"): ("servo-body", "MG-996R servo: body", False),
    ("862c1d", "JFD"): ("servo-spline", "MG-996R servo: 25T output spline", False),
}
AUGER, BACK_BRACKET, BASE = ("51aa3e", "JHD"), ("6cb518", "JHD"), ("68b18e", "JHD")
HALF_LEFT = ("base-half-left", "Base, the half on the part's -x side (on your left standing at the outlet end, "
                               "facing along the auger)")
HALF_RIGHT = ("base-half-right", "Base, the half on the part's +x side (on your right, likewise)")
SPLICE = ("base-splice", "Splice plate under the Base's seam, 4 M3 countersunk screws")

# How each printed part lies on the bed. ("down", d): part-frame direction d points down. ("axis", a):
# axis a vertical, whichever way up overhangs less. ("flat",): on its largest flat face. ("least",): on the
# face that overhangs least.
PRINT_RULE = {
    "auger-short": (("down", (0, 0, -1)), "standing on its outlet end"),
    "auger-cap": (("down", (0, 0, 1)), "closed end down"),
    "servo-pinion": (("axis", (0, 1, 0)), "gear axis vertical"),
    "stepper-pinion-193": (("axis", (0, 1, 0)), "gear axis vertical"),
    "mounting-plate": (("flat",), "on its underside, its largest flat face, as powder-doser prints it"),
    "back-bracket-short": (("flat",), "on its largest flat face"),
    "side-bracket-a": (("flat",), "on its largest flat face"),
    "side-bracket-b": (("flat",), "on its largest flat face"),
    "base-half-left": (("flat",), "on its largest flat face, the underside, knuckle up"),
    "base-half-right": (("flat",), "on its largest flat face, the underside, knuckle up"),
    "base-splice": (("flat",), "flat"),
    "c-clip": (("least",), "on the face with the least overhang"),
    "tap-collar": (("least",), "on the face with the least overhang"),
    "tap-collar-base": (("least",), "on the face with the least overhang"),
}

COLOURS = {   # printed parts in distinct colours; purchased parts grey, legs wood
    "auger": (0.93, 0.45, 0.12), "auger-cap": (0.98, 0.76, 0.18), "mounting-plate": (0.56, 0.38, 0.78),
    "c-clip": (0.92, 0.36, 0.62), "tap-collar": (0.95, 0.90, 0.30), "tap-collar-base": (0.62, 0.74, 0.20),
    "servo-pinion": (0.18, 0.72, 0.76), "stepper-pinion-193": (0.10, 0.52, 0.56),
    "side-bracket": (0.36, 0.58, 0.92), "back-bracket": (0.12, 0.30, 0.64),
    "base": (0.20, 0.58, 0.32), "base-half-left": (0.20, 0.58, 0.32), "base-half-right": (0.50, 0.80, 0.52),
    "base-splice": (0.86, 0.14, 0.16), "purchased": (0.30, 0.31, 0.34), "wood-leg": (0.80, 0.64, 0.42),
}
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

# ----------------------------------------------------------------------------- meshes


def tm(v, f) -> trimesh.Trimesh:
    return trimesh.Trimesh(np.asarray(v, float), np.asarray(f, np.int64), process=False)


def load_stl(path: pathlib.Path) -> trimesh.Trimesh:
    m = trimesh.load(path, file_type="stl", process=True)
    if not (m.is_watertight and m.is_winding_consistent):
        raise SystemExit(f"{path.name} is not a closed mesh")
    return m


def to_mf(m: trimesh.Trimesh) -> mf.Manifold:
    out = mf.Manifold(mf.Mesh64(np.ascontiguousarray(m.vertices, np.float64),
                                np.ascontiguousarray(m.faces, np.uint64)))
    if out.status() != mf.Error.NoError:
        raise SystemExit(f"manifold3d rejects a mesh: {out.status()}")
    return out


def from_mf(M: mf.Manifold) -> trimesh.Trimesh:
    m = M.to_mesh64()
    return trimesh.Trimesh(np.asarray(m.vert_properties)[:, :3], np.asarray(m.tri_verts, np.int64), process=True)


def section(m: trimesh.Trimesh, axis: int, at: float):
    """The cross-section at x[axis] = at, as a shapely (Multi)Polygon in the other two coordinates."""
    o, n = np.zeros(3), np.zeros(3)
    o[axis], n[axis] = at, 1.0
    s = m.section(plane_origin=o, plane_normal=n)
    keep = [i for i in range(3) if i != axis]
    rings = [Polygon(s.vertices[e.points][:, keep]) for e in s.entities if len(e.points) >= 4]
    rings = [r for r in rings if r.is_valid and r.area > 1e-6]
    poly = Polygon()
    for r in rings:                       # even-odd: holes are the rings inside other rings
        poly = poly.symmetric_difference(r)
    return poly


def section_summary(p) -> dict:
    polys = list(getattr(p, "geoms", [p]))
    return {"area_mm2": round(p.area, 3), "pieces": len(polys), "holes": sum(len(q.interiors) for q in polys)}


def vertex_free_gap(m: trimesh.Trimesh, axis: int, inside: float) -> tuple[float, float]:
    """The open interval along `axis` around `inside` that holds no vertex of the mesh."""
    x = m.vertices[:, axis]
    return float(x[x < inside].max()), float(x[x > inside].min())


def shorten(m: trimesh.Trimesh, axis: int, start: float, length: float) -> tuple[trimesh.Trimesh, dict]:
    """Take the slab start <= x[axis] <= start + length out of the part and close the gap, by moving every
    vertex beyond it back by `length`. Valid only if no vertex lies inside the slab and every face crossing it
    runs straight along `axis` (its normal is perpendicular to it): checked here."""
    x = m.vertices[:, axis]
    end = start + length
    if ((x > start) & (x < end)).any():
        raise SystemExit("a vertex lies inside the slab to be cut")
    fx = x[m.faces]
    crossing = (fx.min(1) < start) & (fx.max(1) > end)
    tilt = float(np.abs(m.face_normals[crossing][:, axis]).max())
    if tilt > 1e-3:
        raise SystemExit(f"a face crossing the cut is not along the part (|n.axis| = {tilt:.2g})")
    v = m.vertices.copy()
    v[x >= end, axis] -= length
    out = tm(v, m.faces)
    M = to_mf(out)
    checks = {
        "faces_crossing_the_cut": int(crossing.sum()),
        "max_abs_normal_along_axis_of_crossing_faces": float(f"{tilt:.2g}"),
        "watertight": bool(out.is_watertight), "winding_consistent": bool(out.is_winding_consistent),
        "bodies": int(out.body_count), "manifold3d_ok": M.status() == mf.Error.NoError,
        "volume_removed_mm3": round(m.volume - out.volume, 2),
    }
    # The same cut done the boolean way, as a check on the volume.
    O = to_mf(m)
    nrm = np.zeros(3)
    nrm[axis] = 1.0
    shift = np.zeros(3)
    shift[axis] = -length
    U = O.trim_by_plane(tuple(-nrm), -start) + O.trim_by_plane(tuple(nrm), end).translate(tuple(shift))
    checks["boolean_cut_translate_union_volume_difference_mm3"] = round(U.volume() - out.volume, 3)
    checks["boolean_union_pieces"] = len(U.decompose())
    if not (checks["watertight"] and checks["winding_consistent"] and checks["bodies"] == 1):
        raise SystemExit(f"the shortened part is broken: {checks}")
    return out, checks


def seam_check(short: trimesh.Trimesh, axis: int, at: float) -> dict:
    """Compare the sections 0.5 mm either side of the join: equal sections mean there's no step."""
    lo, hi = section(short, axis, at - 0.5), section(short, axis, at + 0.5)
    return {"below_join": section_summary(lo), "above_join": section_summary(hi),
            "area_of_symmetric_difference_mm2": round(lo.symmetric_difference(hi).area, 4),
            "largest_offset_between_outlines_mm": round(lo.boundary.hausdorff_distance(hi.boundary), 4)}


def constant_section(m: trimesh.Trimesh, axis: int, lo: float, hi: float, n: int = 7) -> dict:
    """Sections at n stations inside (lo, hi): the same shape all along means the stretch is an extrusion."""
    polys = [section(m, axis, x) for x in np.linspace(lo + 0.5, hi - 0.5, n)]
    areas = [p.area for p in polys]
    worst = max(polys[0].symmetric_difference(p).area for p in polys[1:])
    shapes = {(s["pieces"], s["holes"]) for s in map(section_summary, polys)}
    if len(shapes) != 1 or worst > 0.002 * areas[0]:
        raise SystemExit(f"the section is not constant along the stretch to be cut ({worst:.3f} mm2)")
    return {"stretch_mm": [round(lo, 2), round(hi, 2)], "section": section_summary(polys[0]),
            "largest_change_in_section_mm2": round(worst, 4)}


def decimate(m: trimesh.Trimesh, faces: int) -> trimesh.Trimesh:
    if len(m.faces) <= faces:
        return m
    v, f = fast_simplification.simplify(m.vertices.astype(np.float32), m.faces.astype(np.int32),
                                        target_reduction=1.0 - 0.95 * faces / len(m.faces))
    return tm(v, f)


# ----------------------------------------------------------------------------- printing


def rot_down(d) -> np.ndarray:
    """The smallest rotation taking direction d to straight down (-z)."""
    d = np.asarray(d, float) / np.linalg.norm(d)
    t = np.array([0.0, 0.0, -1.0])
    c = float(d @ t)
    if c > 1 - 1e-12:
        return np.eye(3)
    if c < -1 + 1e-12:                         # d is up: half a turn about x
        return np.diag([1.0, -1.0, -1.0])
    k = np.cross(d, t)
    s = np.linalg.norm(k)
    k /= s
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + s * K + (1 - c) * K @ K


def rot_z(deg: float) -> np.ndarray:
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def overhangs(m: trimesh.Trimesh) -> dict:
    """Downward faces steeper than OVERHANG from vertical, off the bed. A ray straight down from each says
    whether only the bed is under it (support from the bed) or the part itself (a hole's roof, the flight
    inside the auger's tube: bridged, or supported on the part)."""
    n, A, c = m.face_normals, m.area_faces, m.triangles_center
    fz = m.vertices[m.faces][:, :, 2]
    sel = np.where((n[:, 2] < -math.sin(math.radians(OVERHANG)) - 1e-6) & (fz.max(1) > 0.05))[0]
    if len(sel):
        org = c[sel] - [0.0, 0.0, 1e-3]
        on_part = m.ray.intersects_any(org, np.tile([0.0, 0.0, -1.0], (len(sel), 1)))
    else:
        on_part = np.zeros(0, bool)
    bed = sel[~on_part]
    regions = []
    if len(bed):
        adj = m.face_adjacency
        keep = np.isin(adj, bed).all(1)
        groups = trimesh.graph.connected_components(adj[keep], nodes=bed, min_len=1)
        for g in groups:
            a = float(A[g].sum())
            if a >= 1.0:
                regions.append({"area_mm2": round(a, 1), "z_mm": [round(float(c[g][:, 2].min()), 1),
                                                                   round(float(c[g][:, 2].max()), 1)]})
        regions.sort(key=lambda r: -r["area_mm2"])
    area_bed = float(A[bed].sum())
    return {"likely_needs_supports": area_bed > SUPPORT_AREA,
            "overhang_area_over_the_bed_mm2": round(area_bed, 1),
            "overhang_area_over_the_part_mm2": round(float(A[sel[on_part]].sum()), 1),
            "highest_overhang_over_the_bed_mm": round(float(c[bed][:, 2].max()), 1) if len(bed) else None,
            "largest_regions_over_the_bed": regions[:4]}


def contact_area(m: trimesh.Trimesh, d) -> float:
    """Area of the part's faces lying in its supporting plane, when direction d points down."""
    d = np.asarray(d, float) / np.linalg.norm(d)
    h = m.vertices @ d
    on = (m.face_normals @ d > 0.9999) & (h[m.faces].min(1) > h.max() - 0.02)
    return float(m.area_faces[on].sum())


def candidate_downs(m: trimesh.Trimesh) -> list[np.ndarray]:
    """Directions the part can rest on: its convex hull's facets that carry a real flat face of the part."""
    hull = m.convex_hull
    dirs = [np.array(v, float) for v in np.eye(3)] + [-np.array(v, float) for v in np.eye(3)]
    for normal, area in zip(hull.facets_normal, hull.facets_area):
        if area > 4.0:
            dirs.append(np.asarray(normal, float))
    out = []
    for d in dirs:
        if contact_area(m, d) > 2.0 and not any(np.dot(d, e) > 0.9999 for e in out):
            out.append(d / np.linalg.norm(d))
    return out


def bed_fit(m: trimesh.Trimesh) -> tuple[float, np.ndarray]:
    """The turn about z that leaves the widest margin on the bed: none if the part fits with margin as it is."""
    xy = m.vertices[:, :2]
    xy = xy[ConvexHull(xy).vertices]

    def size(deg):
        p = xy @ rot_z(deg)[:2, :2].T
        return p.max(0) - p.min(0)

    if size(0.0).max() <= BED - 2 * MARGIN:
        return 0.0, size(0.0)
    best = min(np.arange(0.0, 90.0, 0.05), key=lambda a: (size(a).max(), a))
    return float(round(best, 2)), size(best)


def orient_for_print(name: str, m: trimesh.Trimesh) -> tuple[trimesh.Trimesh, dict]:
    rule, how = PRINT_RULE[name]
    if rule[0] == "down":
        down = np.asarray(rule[1], float)
    elif rule[0] == "axis":
        a = np.asarray(rule[1], float)
        down = min((a, -a), key=lambda d: (overhangs(tm(m.vertices @ rot_down(d).T, m.faces))
                                           ["overhang_area_over_the_bed_mm2"], -contact_area(m, d)))
    elif rule[0] == "flat":
        down = max(candidate_downs(m), key=lambda d: contact_area(m, d))
    else:
        def score(d):
            o = overhangs(tm(m.vertices @ rot_down(d).T, m.faces))
            return (round(o["overhang_area_over_the_bed_mm2"]), round(o["overhang_area_over_the_part_mm2"]),
                    -contact_area(m, d))
        down = min(candidate_downs(m), key=score)
    R = rot_down(down)
    v = m.vertices @ R.T
    turn, _ = bed_fit(tm(v, m.faces))
    R = rot_z(turn) @ R
    v = m.vertices @ R.T
    lo, hi = v.min(0), v.max(0)
    t = -np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    out = tm(v + t, m.faces)
    T = np.eye(4)
    T[:3, :3], T[:3, 3] = R, t
    size = out.extents
    margins = (BED - size) / [2, 2, 1]
    info = {
        "orientation": how,
        "down_in_part_frame": [round(float(x), 4) + 0.0 for x in down],
        "turn_about_z_deg": turn,
        "part_to_print_transform_mm": [[round(float(x), 6) + 0.0 for x in row] for row in T],
        "print_size_mm": [round(float(x), 1) for x in size],
        "fits_a1_mini_with_margin": bool(margins[0] >= MARGIN and margins[1] >= MARGIN and size[2] <= BED),
        "margin_mm": {"x": round(float(margins[0]), 1), "y": round(float(margins[1]), 1),
                      "z_headroom": round(float(margins[2]), 1)},
        "volume_cm3": round(out.volume / 1000.0, 2),
        "bed_contact_area_mm2": round(contact_area(out, (0, 0, -1)), 1),
        "supports": overhangs(out),
    }
    return out, info


# ----------------------------------------------------------------------------- assembly


def key_of(inst) -> tuple[str, str]:
    return inst["documentId"][:6], inst["partId"]


def T_of(inst) -> np.ndarray:
    return np.array(inst["transform_m"], float).reshape(4, 4)


def mm4(T_m) -> np.ndarray:
    """A transform in metres (a193.json's) as one for meshes in mm, giving mm."""
    T = np.array(T_m, float).reshape(4, 4).copy()
    T[:3, 3] *= 1000.0
    return T


def T_mm(inst) -> np.ndarray:
    return mm4(inst["transform_m"])


def placed(m: trimesh.Trimesh, T: np.ndarray) -> trimesh.Trimesh:
    return tm(m.vertices @ T[:3, :3].T + T[:3, 3], m.faces)


def overlaps(meshes: dict[str, trimesh.Trimesh], pairs) -> dict:
    """Volume (mm3) shared by each pair of placed meshes."""
    mfs, out = {}, {}
    for a, b in pairs:
        ba, bb = meshes[a].bounds, meshes[b].bounds
        if (ba[1] < bb[0] - 0.01).any() or (bb[1] < ba[0] - 0.01).any():
            out[(a, b)] = 0.0
            continue
        for k in (a, b):
            if k not in mfs:
                mfs[k] = to_mf(meshes[k])
        out[(a, b)] = (mfs[a] ^ mfs[b]).volume()
    return out


# ----------------------------------------------------------------------------- render


def look_xyaxes(pos, look) -> str:
    f = np.subtract(look, pos)
    f = f / np.linalg.norm(f)
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(-f, x)
    return " ".join(f"{v:.5f}" for v in np.r_[x, y])


def frame_camera(corners: np.ndarray, target: np.ndarray, view_dir, fovy: float, aspect: float) -> np.ndarray:
    """A camera position along view_dir from target, far enough that every corner is in the picture."""
    b = np.asarray(view_dir, float) / np.linalg.norm(view_dir)
    f = -b
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(x, f)
    ty = math.tan(math.radians(fovy) / 2)
    tx = ty * aspect
    p = corners - target
    w = p @ b
    dist = max(np.max(w + np.abs(p @ x) / tx), np.max(w + np.abs(p @ y) / ty)) * 1.06
    return target + b * dist


VIEWS = [("from the side, above", (-1.0, -0.12, 0.42)),             # camera direction from the doser, up = +z
         ("from below, at the outlet end: the Base's seam and splice", (0.25, -0.35, -0.9))]


def render(scenes: list[tuple[str, str, list]], out: pathlib.Path, W: int = 860, H: int = 640,
           views=None) -> None:
    """scenes: (title, subtitle, geoms) per row, geoms [(mesh, 4x4 transform in mm, rgb)]. Every row is drawn
    from the same two cameras, framed on all the scenes together, so the rows share one scale."""
    flip = np.diag([-1.0, 1.0, -1.0, 1.0])       # half a turn about y: the assembly's up is -z
    views = views or VIEWS
    fovy = 28.0
    placed_geoms, corners = [], []
    for _, _, geoms in scenes:
        rows_g = []
        for mesh, T, rgb in geoms:
            Tw = flip @ T
            bb = mesh.bounds
            c8 = np.array([[bb[i][0], bb[j][1], bb[k][2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)])
            corners.append((c8 @ Tw[:3, :3].T + Tw[:3, 3]) / 1000.0)
            rows_g.append((mesh, Tw, rgb))
        placed_geoms.append(rows_g)
    corners = np.vstack(corners)
    target = (corners.min(0) + corners.max(0)) / 2
    cams = [(nm, frame_camera(corners, target, d, fovy, W / H)) for nm, d in views]
    cam_xml = "".join(f'<camera name="c{k}" pos="{p[0]:.5f} {p[1]:.5f} {p[2]:.5f}" '
                      f'xyaxes="{look_xyaxes(p, target)}" fovy="{fovy}"/>' for k, (_, p) in enumerate(cams))
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        cache: dict[int, str] = {}
        for si, ((title, sub, _), geoms) in enumerate(zip(scenes, placed_geoms)):
            assets, xml_geoms = [], []
            for gi, (mesh, Tw, rgb) in enumerate(geoms):
                if id(mesh) not in cache:
                    p = pathlib.Path(tmp) / f"m{len(cache)}.stl"
                    decimate(mesh, MAX_RENDER_FACES).export(p)
                    cache[id(mesh)] = str(p)
                name = f"s{si}g{gi}"
                assets.append(f'<mesh name="{name}" file="{cache[id(mesh)]}" scale="0.001 0.001 0.001"/>')
                q = np.zeros(4)
                mujoco.mju_mat2Quat(q, Tw[:3, :3].flatten())
                pos = Tw[:3, 3] / 1000.0
                xml_geoms.append(f'<geom type="mesh" mesh="{name}" pos="{pos[0]:.6f} {pos[1]:.6f} {pos[2]:.6f}" '
                                 f'quat="{q[0]:.7f} {q[1]:.7f} {q[2]:.7f} {q[3]:.7f}" '
                                 f'rgba="{rgb[0]:.3f} {rgb[1]:.3f} {rgb[2]:.3f} 1" contype="0" conaffinity="0"/>')
            xml = f"""<mujoco><compiler angle="radian"/>
              <visual><global offwidth="{W}" offheight="{H}"/><quality offsamples="8" shadowsize="4096"/>
              <headlight ambient="0.42 0.42 0.42" diffuse="0.5 0.5 0.5" specular="0.06 0.06 0.06"/></visual>
              <asset><texture type="skybox" builtin="flat" rgb1="1 1 1" rgb2="1 1 1" width="8" height="8"/>
              {''.join(assets)}</asset>
              <worldbody><light pos="0.4 -0.6 1.2" dir="-0.3 0.5 -1" directional="true" diffuse="0.45 0.45 0.45"/>
              {cam_xml}{''.join(xml_geoms)}</worldbody></mujoco>"""
            m = mujoco.MjModel.from_xml_string(xml)
            d = mujoco.MjData(m)
            mujoco.mj_forward(m, d)
            r = mujoco.Renderer(m, H, W)
            imgs = []
            for k in range(len(cams)):
                r.update_scene(d, camera=f"c{k}")
                imgs.append(Image.fromarray(r.render()))
            r.close()
            rows.append((title, sub, imgs))
    fb, ft, fs = (ImageFont.truetype(FONT_B, 30), ImageFont.truetype(FONT_B, 22), ImageFont.truetype(FONT, 17))
    head_h, row_head, gap, legend_h = 96, 64, 10, 160
    sheet = Image.new("RGB", (2 * W + gap, head_h + len(rows) * (row_head + H) + legend_h), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    ink, muted = (25, 28, 33), (95, 100, 108)
    dr.text((20, 14), "The short doser: every printed part fits the A1 mini (180 x 180 x 180 mm)", font=fb, fill=ink)
    dr.text((20, 58), "Same cameras and scale in both rows. Up is up (the #193 assembly's -z). The splice plate is "
                      "under the Base, so it shows only from below.", font=fs, fill=muted)
    y = head_h
    for title, sub, imgs in rows:
        dr.rectangle((0, y, 2 * W + gap, y + row_head), fill=(238, 240, 244))
        dr.text((20, y + 8), title, font=ft, fill=ink)
        dr.text((20, y + 38), sub, font=fs, fill=muted)
        y += row_head
        for k, im in enumerate(imgs):
            sheet.paste(im, (k * (W + gap), y))
            dr.text((k * (W + gap) + 16, y + 10), views[k][0], font=fs, fill=muted)
        y += H
    items = [("auger", "auger"), ("auger-cap", "auger cap"), ("mounting-plate", "mounting plate"),
             ("c-clip", "C-clips"), ("tap-collar", "tap collar"), ("tap-collar-base", "tap-collar base"),
             ("servo-pinion", "servo pinions"), ("stepper-pinion-193", "stepper pinion"),
             ("side-bracket", "side brackets"), ("back-bracket", "back bracket"),
             ("base-half-left", "Base (#193) / left half"), ("base-half-right", "Base, right half"),
             ("base-splice", "splice plate (new)"), ("purchased", "purchased: servos, stepper, solenoid"),
             ("wood-leg", "wood legs (not printed)")]
    per_row = 4
    cw = (2 * W + gap - 40) // per_row
    for i, (k, label) in enumerate(items):
        x0, y0 = 20 + (i % per_row) * cw, y + 14 + (i // per_row) * 34
        col = tuple(int(255 * c) for c in COLOURS[k])
        dr.rounded_rectangle((x0, y0, x0 + 26, y0 + 22), radius=4, fill=col, outline=(60, 60, 60))
        dr.text((x0 + 34, y0 + 1), label, font=fs, fill=ink)
    sheet.save(out)


def colour_of(stem: str) -> tuple:
    for k in ("side-bracket", "back-bracket", "auger-cap", "base-half-left", "base-half-right", "base-splice"):
        if stem.startswith(k):
            return COLOURS[k]
    if stem.startswith("auger"):
        return COLOURS["auger"]
    if stem in COLOURS:
        return COLOURS[stem]
    return COLOURS["purchased"]


# ----------------------------------------------------------------------------- main


def main() -> None:
    t0 = time.time()
    a193 = json.loads(A193_JSON.read_text())
    index = json.loads(STL_INDEX.read_text())
    insts = a193["instances"]
    by_name = {i["name"]: i for i in insts}

    # Every part's mesh: full resolution for printed parts, the decimated export for the rest.
    src, mesh_in = {}, {}
    for inst in insts:
        k = key_of(inst)
        if k not in PARTS:
            raise SystemExit(f"no entry in PARTS for {inst['name']} ({k})")
        if k in mesh_in:
            continue
        stl = STL_DIR / (index["/".join((inst["documentId"], inst["documentVersion"], inst["elementId"],
                                         inst["partId"]))] + ".stl")
        full = stl.with_name(stl.name + ".orig")
        src[k] = full if (PARTS[k][2] and full.exists()) else stl
        mesh_in[k] = load_stl(src[k])
    label = {i["name"]: PARTS[key_of(i)][1] for i in insts}

    # ---- the auger's axis, and where every part sits along it
    aug_inst = next(i for i in insts if key_of(i) == AUGER)
    bb_inst = next(i for i in insts if key_of(i) == BACK_BRACKET)
    base_inst = next(i for i in insts if key_of(i) == BASE)
    Ta = T_mm(aug_inst)
    origin, axis = Ta[:3, 3], Ta[:3, 2] / np.linalg.norm(Ta[:3, 2])
    tilt = math.degrees(math.acos(abs(axis[1])))
    placed_in = {i["name"]: placed(mesh_in[key_of(i)], T_mm(i)) for i in insts}
    span = {n: (float(t.min()), float(t.max())) for n, t in
            ((n, (m.vertices - origin) @ axis) for n, m in placed_in.items())}

    # ---- 1. the auger: its plain storage tube is the vertex-free stretch around mid-height
    auger = mesh_in[AUGER]
    lo, hi = vertex_free_gap(auger, 2, auger.bounds[1][2] / 2)
    tube = constant_section(auger, 2, lo, hi)
    cut_parts = (aug_inst["name"], bb_inst["name"])
    moving = sorted(n for n, (a, b) in span.items() if a > hi and n not in cut_parts)
    staying = [n for n, (a, b) in span.items() if b < hi and n not in cut_parts]
    straddling = set(span) - set(moving) - set(staying) - set(cut_parts)
    if straddling:
        raise SystemExit(f"parts straddle the auger's cut: {sorted(straddling)}")
    last = max(staying, key=lambda n: span[n][1])
    free_lo = max(lo, span[last][1])
    if hi - free_lo >= CUT:   # between the last part that stays put and the thread
        za = (free_lo + hi) / 2 - CUT / 2
        why_auger = (f"centred between the far end of the last part that stays put along the axis ({last}, "
                     f"{label[last]}: z = {span[last][1]:.2f}) and the start of the cap thread (z = {hi:.2f})")
    else:
        za = (lo + hi) / 2 - CUT / 2
        why_auger = "centred in the plain tube"
    auger_short, auger_checks = shorten(auger, 2, za, CUT)
    auger_checks["no_step_at_the_join"] = seam_check(auger_short, 2, za)
    auger_checks["height_mm"] = round(float(auger_short.extents[2]), 3)
    near, far = auger.vertices[:, 2] <= za, auger.vertices[:, 2] >= za + CUT
    auger_checks["outlet_flight_and_gear_untouched"] = bool(np.array_equal(auger_short.vertices[near],
                                                                           auger.vertices[near]))
    auger_checks["thread_moved_whole_by_75mm"] = bool(np.allclose(auger_short.vertices[far],
                                                                  auger.vertices[far] - [0, 0, CUT]))

    # ---- 2. the back bracket: the same slab of the assembly, along its own (level) length
    bb = mesh_in[BACK_BRACKET]
    Tb = T_mm(bb_inst)
    if Tb[:3, 1] @ axis < 0.99:
        raise SystemExit("the back bracket's y axis no longer runs along the auger")
    blo, bhi = vertex_free_gap(bb, 1, (bb.bounds[0][1] + bb.bounds[1][1]) / 2)
    rails = constant_section(bb, 1, blo, bhi)
    ya = float((Tb[:3, :3].T @ (origin + za * axis - Tb[:3, 3]))[1])
    if ya - 1.0 >= blo and ya + CUT + 1.0 <= bhi:
        why_bracket = "the same slab of the assembly as the auger's cut, inside the rails' constant section"
    else:
        ya = (blo + bhi) / 2 - CUT / 2
        why_bracket = "centred in the rails' constant section"
    bb_short, bb_checks = shorten(bb, 1, ya, CUT)
    bb_checks["no_step_at_the_join"] = seam_check(bb_short, 1, ya)
    bb_checks["length_mm"] = round(float(bb_short.extents[1]), 3)

    # ---- what moves: each part beyond the cut follows the shortened part it's mated to (through other
    # moving parts if need be). The cap follows the auger, along its tilted axis; the back leg follows the
    # back bracket, along the bracket's level length, which keeps its bolt holes on the bracket's.
    shift_of = {aug_inst["name"]: -CUT * axis, bb_inst["name"]: -CUT * Tb[:3, 1]}
    follows = {n: n for n in cut_parts}
    mates = collections.defaultdict(set)
    for mt in a193["mates"]:
        a, b = mt["between"]
        mates[a].add(b)
        mates[b].add(a)
    todo = list(moving)
    while todo:
        ready = [n for n in todo if any(p in follows for p in mates[n])]
        if not ready:
            raise SystemExit(f"beyond the cut but not mated to anything that moves: {todo}")
        for n in ready:
            leaders = {follows[p] for p in mates[n] if p in follows}
            if len(leaders) > 1:
                raise SystemExit(f"{n} is mated to parts that move differently")
            follows[n] = leaders.pop()
            shift_of[n] = shift_of[follows[n]]
            todo.remove(n)
    clip = max((n for n in staying if key_of(by_name[n]) == ("5e6db8", "JHD")), key=lambda n: span[n][1])
    if span[clip][1] > hi - CUT:
        raise SystemExit("the rear C-clip would no longer sit on the plain tube")

    # ---- 3. the Base: two halves and a splice plate
    base = mesh_in[BASE]
    seam = section(base, 0, 0.0)
    y_front, _, _, top = seam.bounds  # the plate crossing x = 0 starts at y_front; it is 0..top thick
    Tbase = T_mm(base_inst)
    to_base = np.linalg.inv(Tbase)
    bb_in_base = placed(mesh_in[BACK_BRACKET], to_base @ Tb).vertices
    under = bb_in_base[(np.abs(bb_in_base[:, 0]) <= SPLICE_X + 1) & (bb_in_base[:, 2] < 0.01)]
    y_back = float(under[:, 1].min()) - SPLICE_GAP
    sp = mf.CrossSection.square((2 * (SPLICE_X - SPLICE_R), y_back - y_front - 2 * SPLICE_R)) \
        .translate((-(SPLICE_X - SPLICE_R), y_front + SPLICE_R)).offset(SPLICE_R, mf.JoinType.Round, 2.0, 48)
    splice = mf.Manifold.extrude(sp, SPLICE_T).translate((0, 0, -SPLICE_T))
    holes_xy = [(sx * HOLE_X, y) for y in (y_front + HOLE_INSET, y_back - HOLE_INSET) for sx in (-1, 1)]
    drill, sink = mf.Manifold(), mf.Manifold()
    B = to_mf(base)
    hole_checks = []
    r_keep = CSK_D / 2 + 1.5
    h_cs = (CSK_D - HOLE_D) / 2
    for x, y in holes_xy:
        drill += mf.Manifold.cylinder(top + SPLICE_T + 20, HOLE_D / 2, -1.0, 48).translate((x, y, -SPLICE_T - 10))
        sink += mf.Manifold.cylinder(h_cs + 0.001, HOLE_D / 2, CSK_D / 2 + 0.001, 64).translate((x, y, top - h_cs))
        ring = mf.Manifold.cylinder(top, r_keep, -1.0, 64).translate((x, y, 0))
        over = mf.Manifold.cylinder(80, r_keep, -1.0, 64).translate((x, y, top + 0.01))
        hole_checks.append({"at_mm": [round(x, 2), round(y, 2)],
                            "solid_plate_around_it": round((B ^ ring).volume() / ring.volume(), 5),
                            "base_material_above_it_mm3": round((B ^ over).volume(), 3)})
        if hole_checks[-1]["solid_plate_around_it"] < 0.999 or hole_checks[-1]["base_material_above_it_mm3"] > 0.01:
            raise SystemExit(f"a splice hole meets an existing hole or feature: {hole_checks[-1]}")
    pad = mf.Manifold.extrude(sp, top)
    splice_seat = (B ^ pad).volume() / pad.volume()
    right, left = B.split_by_plane((1.0, 0.0, 0.0), 0.0)
    halves = {HALF_LEFT[0]: from_mf(left - drill - sink), HALF_RIGHT[0]: from_mf(right - drill - sink)}
    splice_m = from_mf(splice - drill)
    for nm, m in list(halves.items()) + [(SPLICE[0], splice_m)]:
        if not (m.is_watertight and m.body_count == 1):
            raise SystemExit(f"{nm} is not one closed body")

    # Room for the screw heads (flush, countersunk) and the nuts: the nearest part above and below each hole.
    others = {n: placed(m, to_base) for n, m in placed_in.items() if n != base_inst["name"]}
    for hc in hole_checks:
        x, y = hc["at_mm"]
        for zs, dz, key in ((top, 1.0, "clear_above_base_top_mm"), (-SPLICE_T, -1.0, "clear_below_splice_mm")):
            best = None
            for n, m in others.items():
                (x0, y0, _), (x1, y1, _) = m.bounds
                if not (x0 <= x <= x1 and y0 <= y <= y1):
                    continue
                loc = m.ray.intersects_location([[x, y, zs]], [[0, 0, dz]])[0]
                if len(loc):
                    g = float(np.abs(loc[:, 2] - zs).min())
                    if best is None or g < best[0]:
                        best = (round(g, 2), f"{n} ({label[n]})")
            hc[key] = list(best) if best else "nothing in the way"

    # ---- 4. the short doser's instances
    stems = {k: v[0] for k, v in PARTS.items()}
    short_mesh = {stems[k]: m for k, m in mesh_in.items() if k not in (AUGER, BACK_BRACKET, BASE)}
    short_mesh.update({"auger-short": auger_short, "back-bracket-short": bb_short, SPLICE[0]: splice_m, **halves})
    printed = {stems[k] for k, v in PARTS.items() if v[2]} - {"base"} | {HALF_LEFT[0], HALF_RIGHT[0], SPLICE[0]}
    with_what = {aug_inst["name"]: "the auger, along its axis", bb_inst["name"]: "the back bracket, along its length"}

    def entry(inst, stem, T_m, name=None, ids=True):
        e = {"name": name or inst["name"]}
        for k in ("documentId", "documentVersion", "elementId", "partId"):
            e[k] = inst[k] if ids else None
        e["transform_m"] = [round(float(x), 9) + 0.0 for x in T_m.flatten()]
        e["stem"] = stem + ".stl"
        e["printed"] = stem in printed
        return e

    instances, changes = [], {}
    for inst in insts:
        k, n = key_of(inst), inst["name"]
        T = T_of(inst)
        if k == BASE:
            instances += [entry(inst, HALF_LEFT[0], T, n + " left half"),
                          entry(inst, HALF_RIGHT[0], T, n + " right half"),
                          entry(inst, SPLICE[0], T, "Base splice", ids=False)]
            changes[n] = ("cut in two at x = 0 of its part frame, into base-half-left and base-half-right, with 4 "
                          "M3 holes countersunk from the top; a new splice plate (base-splice, made by this script, "
                          "so no Onshape ids) goes under the seam. All three use the Base's transform")
            continue
        if n in moving:
            T = T.copy()
            T[:3, 3] += shift_of[n] / 1000.0
            changes[n] = (f"moved {CUT:.0f} mm toward the mounting plate with {with_what[follows[n]]}: "
                          f"({', '.join(f'{round(v, 3) + 0.0:.3f}' for v in shift_of[n])}) mm in the assembly frame")
        if k == AUGER:
            changes[n] = (f"{CUT:.0f} mm of its plain storage tube taken out (z {za:.2f}..{za + CUT:.2f} of its part "
                          "frame); same transform, so its outlet end stays put")
        if k == BACK_BRACKET:
            changes[n] = (f"{CUT:.0f} mm of its two rails taken out (y {ya:.2f}..{ya + CUT:.2f} of its part frame); "
                          "same transform, so its end on the Base stays put")
        stem = "auger-short" if k == AUGER else "back-bracket-short" if k == BACK_BRACKET else stems[k]
        instances.append(entry(inst, stem, T))

    # Nothing new collides: every changed or moved part against every other part, in the short doser,
    # against the same pair in #193 (the halves and the splice stand in for the Base there).
    meshes_short = {e["name"]: placed(short_mesh[e["stem"][:-4]], mm4(e["transform_m"])) for e in instances}
    as_193 = {e["name"]: e["name"] if e["name"] in placed_in else base_inst["name"] for e in instances}
    changed = [e["name"] for e in instances if e["name"] in changes or as_193[e["name"]] != e["name"]]
    pairs = sorted({tuple(sorted((a, b))) for a in changed for b in meshes_short if a != b})
    ov_short = overlaps(meshes_short, pairs)
    pairs_193 = sorted({tuple(sorted((as_193[a], as_193[b]))) for a, b in pairs if as_193[a] != as_193[b]})
    ov_193 = overlaps(placed_in, pairs_193)
    new_clashes = []
    for (a, b), v in ov_short.items():
        new_part = SPLICE[0] in (a + b).lower().replace(" ", "-") or as_193[a] == as_193[b]
        before = 0.0 if new_part else ov_193[tuple(sorted((as_193[a], as_193[b])))]
        if v > before + 0.5:
            new_clashes.append({"between": [a, b], "overlap_mm3": round(v, 2), "in_193_mm3": round(before, 2)})

    # ---- write the assembly
    src_of = {stems[k]: k for k in PARTS}
    src_of.update({"auger-short": AUGER, "back-bracket-short": BACK_BRACKET, HALF_LEFT[0]: BASE, HALF_RIGHT[0]: BASE})
    what = {stems[k]: v[1] for k, v in PARTS.items()}
    what.update({HALF_LEFT[0]: HALF_LEFT[1], HALF_RIGHT[0]: HALF_RIGHT[1], SPLICE[0]: SPLICE[1]})
    change = {
        "auger-short": f"{CUT:.0f} mm of the plain storage tube taken out, z {za:.2f}..{za + CUT:.2f} of its part frame",
        "back-bracket-short": f"{CUT:.0f} mm of the two rails taken out, y {ya:.2f}..{ya + CUT:.2f} of its part frame",
        HALF_LEFT[0]: "the Base cut at x = 0 of its part frame; 2 M3 holes, countersunk at the top, for the splice",
        HALF_RIGHT[0]: "the Base cut at x = 0 of its part frame; 2 M3 holes, countersunk at the top, for the splice",
        SPLICE[0]: (f"new: {2 * SPLICE_X:.0f} x {y_back - y_front:.1f} x {SPLICE_T:.0f} mm under the Base's seam, "
                    f"4 M3 clearance holes; use M3 x 16 countersunk screws with nylon locknuts underneath"),
    }
    def provenance(stem):
        if stem not in src_of:
            return "new, made by this script"
        f = src[src_of[stem]]
        decimated = f.suffix == ".stl" and f.with_name(f.name + ".orig").exists()
        return f.name + (" (the decimated export: a purchased part)" if decimated else "")

    OUT.mkdir(exist_ok=True)
    PRINT_DIR.mkdir(exist_ok=True)
    for d in (OUT, PRINT_DIR):
        for f in list(d.glob("*.stl")) + list(d.glob("*.json")) + list(d.glob("*.png")):
            f.unlink()
    for stem in sorted({e["stem"] for e in instances}):
        short_mesh[stem[:-4]].export(OUT / stem)
    a1 = dict(a193["assembly"])
    a1["note"] = "the #193 assembly this short doser starts from"
    assembly = {
        "source": a1,
        "made_by": "bom/station-concept/short_doser.py",
        "units": "STLs in mm, each in its part's own frame; transform_m is a 4x4 row-major matrix in metres, "
                 "applied after scaling the STL by 0.001, as in a193.json",
        "up": "-z (the wood legs run toward +z, to the floor)",
        "auger_axis": {"outlet_in_assembly_mm": [round(float(v), 3) for v in origin],
                       "direction_outlet_to_cap": [round(float(v), 5) + 0.0 for v in axis],
                       "tilt_from_level_deg": round(tilt, 3),
                       "note": "the auger tilts with the mounting plate, cap end up; the stand (Base, brackets, "
                               "legs) is level"},
        "cut": {
            "length_mm": CUT,
            "auger_part_frame_z_mm": [round(za, 2), round(za + CUT, 2)],
            "auger_plain_tube_z_mm": [round(lo, 2), round(hi, 2)],
            "auger_why_here": why_auger + ". The tube has no vertices anywhere in its plain stretch, so any 75 mm "
                              "slab of it gives the same mesh",
            "back_bracket_part_frame_y_mm": [round(ya, 2), round(ya + CUT, 2)],
            "back_bracket_rails_y_mm": [round(blo, 2), round(bhi, 2)],
            "back_bracket_why_here": why_bracket,
            "rear_c_clip_on_the_tube": {"clip": clip, "along_auger_mm": [round(v, 2) for v in span[clip]],
                                        "plain_tube_after_the_cut_mm": [round(lo, 2), round(hi - CUT, 2)]},
        },
        "moved": {n: {"with": with_what[follows[n]], "shift_mm": [round(float(v), 3) + 0.0 for v in shift_of[n]]}
                  for n in moving},
        "files": {stem: {"faces": len(short_mesh[stem[:-4]].faces), "from": provenance(stem[:-4])}
                  for stem in sorted({e["stem"] for e in instances})},
        "changes": changes,
        "checks": {"auger": {"plain_tube": tube, **auger_checks}, "back_bracket": {"rails": rails, **bb_checks},
                   "splice": {"base_frame_mm": {"x": [-SPLICE_X, SPLICE_X], "y": [round(y_front, 2), round(y_back, 2)],
                                                "z": [-SPLICE_T, 0.0]},
                              "fraction_of_its_top_bearing_on_the_base": round(splice_seat, 4),
                              "holes": hole_checks},
                   "new_overlaps_with_other_parts": new_clashes},
        "instances": instances,
    }
    (OUT / "assembly.json").write_text(json.dumps(assembly, indent=1) + "\n")

    # ---- 5. print orientation, per printed part
    count = collections.Counter(e["stem"][:-4] for e in instances)
    rows = []
    for stem in sorted(printed):
        m_print, info = orient_for_print(stem, short_mesh[stem])
        m_print.export(PRINT_DIR / f"{stem}.stl")
        k = src_of.get(stem)
        inst = next((i for i in insts if key_of(i) == k), None)
        source = None
        if inst is not None:
            source = {kk: inst[kk] for kk in ("documentId", "documentVersion", "elementId", "partId")}
            source["url"] = (f"https://cad.onshape.com/documents/{inst['documentId']}/v/{inst['documentVersion']}"
                             f"/e/{inst['elementId']}")
            source["exported_from"] = src[k].name
        else:
            source = {"made_by": "bom/station-concept/short_doser.py: a new part, not in Onshape"}
        rows.append({"name": stem, "what": what[stem], "count_per_doser": count[stem],
                     "file": f"print/{stem}.stl", "source": source, "change": change.get(stem, "none"), **info})
    whole_base = orient_for_print("base-half-left", mesh_in[BASE])[1]["supports"]
    parts = {
        "bed": {"printer": "Bambu Lab A1 mini", "build_volume_mm": [BED, BED, BED], "margin_mm": MARGIN},
        "supports_rule": (f"faces pointing down and steeper than {OVERHANG:.0f} degrees from vertical, off the bed. "
                          f"Those with only the bed under them need supports from the bed (likely needed above "
                          f"{SUPPORT_AREA:.0f} mm2); those over the part itself are hole roofs and the flight inside "
                          f"the auger, which powder-doser prints without supports"),
        "base_halves_add_no_overhang": {
            "whole_base_over_the_bed_mm2": whole_base["overhang_area_over_the_bed_mm2"],
            "two_halves_over_the_bed_mm2": round(sum(r["supports"]["overhang_area_over_the_bed_mm2"] for r in rows
                                                     if r["name"].startswith("base-half")), 1)},
        "parts": rows,
    }
    (OUT / "parts.json").write_text(json.dumps(parts, indent=1) + "\n")

    # ---- 6. the render: the short doser above #193, from the same cameras
    def geoms(entries, mesh_of):
        return [(mesh_of(e["stem"]), mm4(e["transform_m"]), colour_of(e["stem"][:-4])) for e in entries]

    def stem_193(k):
        return "auger" if k == AUGER else "back-bracket" if k == BACK_BRACKET else stems[k]

    entries_193 = [{"stem": stem_193(key_of(i)) + ".stl", "transform_m": i["transform_m"]} for i in insts]
    mesh_193 = {stem_193(k) + ".stl": m for k, m in mesh_in.items()}
    length = {tag: float(np.ptp(np.vstack([m.vertices for m in ms.values()])[:, 1]))
              for tag, ms in (("short", meshes_short), ("193", placed_in))}
    render([(f"Short doser: {auger_checks['height_mm']:.0f} mm auger, {bb_checks['length_mm']:.1f} mm back bracket, "
             "Base in two halves", f"{length['short']:.0f} mm long overall; the cap and the back leg moved "
                                   f"{CUT:.0f} mm toward the mounting plate", geoms(instances, lambda s: short_mesh[s[:-4]])),
            (f"#193 doser, powder-doser's current one: {auger.extents[2]:.0f} mm auger",
             f"{length['193']:.0f} mm long overall; the auger, the back bracket and the Base don't fit the A1 mini",
             geoms(entries_193, lambda s: mesh_193[s]))], OUT / "short_doser.png")

    # ---- summary
    print(f"auger: cut z {za:.2f}..{za + CUT:.2f} (plain tube {lo:.2f}..{hi:.2f}), now "
          f"{auger_checks['height_mm']} mm tall, {auger_checks['volume_removed_mm3']} mm3 out, sections either side "
          f"of the join differ by {auger_checks['no_step_at_the_join']['area_of_symmetric_difference_mm2']} mm2")
    print(f"back bracket: cut y {ya:.2f}..{ya + CUT:.2f} (rails {blo:.2f}..{bhi:.2f}), now {bb_checks['length_mm']} mm, "
          f"sections either side of the join differ by "
          f"{bb_checks['no_step_at_the_join']['area_of_symmetric_difference_mm2']} mm2")
    print(f"splice: x +-{SPLICE_X}, y {y_front:.2f}..{y_back:.2f}; holes (x, y, clear above the Base's top):",
          [(*h["at_mm"], h["clear_above_base_top_mm"][0]) for h in hole_checks])
    print("moved:", {n: [round(float(v), 3) for v in shift_of[n]] for n in moving})
    print("new overlaps:", new_clashes or "none")
    for r in rows:
        print(f"  {r['name']:20s} x{r['count_per_doser']}  {r['print_size_mm']}  turn {r['turn_about_z_deg']:6.2f}  "
              f"fits {r['fits_a1_mini_with_margin']}  margin {r['margin_mm']}  {r['volume_cm3']} cm3  "
              f"supports {r['supports']['likely_needs_supports']} ({r['supports']['overhang_area_over_the_bed_mm2']} mm2)")
    print(f"wrote {OUT} in {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
