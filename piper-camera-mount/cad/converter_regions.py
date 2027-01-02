#!/usr/bin/env python3
"""Where a 24 V to 5 V converter for the Pi could go on the mount (#10, 2026-12-23).

Each region is a box the size of the LM2596S module photographed on #10 (43 x 21 x 14 mm with its
parts on, the size these modules are sold as), placed where one could be fixed to a printed part.
Each is checked against the gripper (fingers closed and fully open), every part of the mount, the
cameras and lens, both cameras' pictures, the straight runs a screwdriver needs to the collar
screws' heads and the tab screws, and the J6 flange face. The model's indicative ribbon routes
(animate.py) are checked too, as is how far each region is from the Pi's power inputs. Then the
regions are drawn on the assembly, two views, with a letter on each.

    xvfb-run -a -s "-screen 0 1920x1080x24" python converter_regions.py
        # -> ../renders/converter_regions.png, ../exports/converter_regions.json

Nothing here changes the printed parts: once a region is picked, the part it sits on gets a mount.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import cadquery as cq
import numpy as np
import pyvista as pv
from PIL import Image

import reference
from animate import ribbon_routes
from lenses import screw_sweep_local
from piper_mount import (ASSEMBLY, CM3W_FOV, EXPORTS, Params, box, build, cyl_x, cyl_y, hq_fov, hq_place,
                         optical_axes, overlap, pi_holes, view_pyramid)
from render import add_gripper, add_parts, mesh, plotter

RENDERS = Path(__file__).resolve().parent.parent / "renders"
MODULE = (43.0, 21.0, 14.0)      # LM2596S module: board 43 x 21, 14 mm tall with its parts (as sold; measure yours)


def regions(p: Params) -> dict[str, dict]:
    """Letter -> box (x0, x1, y0, y1, z0, z1) in the gripper frame, the part it would hang on, and how."""
    zc = p.ax_z
    xp = p.carrier_x0 + p.carrier_t               # the carrier plate's outer face
    pi_top = zc - 42.5 + 85.0 + 2.0              # the Pi's USB/Ethernet end, ports included
    pi_bot = zc - 42.5                           # the Pi's other end (the microSD card stands 2.5 mm past it)
    ear_top, ear_bot = zc + p.ear_z1, zc - p.ear_z1
    L, W, H = MODULE
    y0 = 18.0                                    # behind the finger plate (back face 14.48)
    # A and B leave 4 mm (A) and 6.5 mm (B: the microSD card stands 2.5 mm proud) past the Pi's ends, so
    # a ribbon can still pass between the Pi and the module. C and D keep clear of the collar nuts' slots.
    xs = p.ax_x + p.clamp_nut_seat + p.m3_nut_depth + 0.9      # 0.9 mm past the slots; 0.5 mm short of the plate
    return {
        "A": dict(box=(xp, xp + H, y0, y0 + L, pi_top + 4.0, pi_top + 4.0 + W), on="carrier",
                  how="Pi side, past the Pi's USB/Ethernet end: the carrier's plate made taller, module flat on it"),
        "B": dict(box=(xp, xp + H, y0, y0 + L, pi_bot - 6.5 - W, pi_bot - 6.5), on="carrier",
                  how="Pi side, past the Pi's other end: the carrier's plate made longer, module flat on it"),
        "C": dict(box=(xs, xs + W, y0 - 2.0, y0 - 2.0 + L, ear_top + 0.5, ear_top + 0.5 + H), on="carrier",
                  how="Above the collar, between the clamp ear and the Pi's plate: a shelf on the carrier, module flat"),
        "D": dict(box=(xs, xs + W, y0 - 2.0, y0 - 2.0 + L, ear_bot - 0.5 - H, ear_bot - 0.5), on="carrier",
                  how="Below the collar, between the clamp ear and the Pi's plate: a shelf on the carrier, module flat"),
        "E": dict(box=(-45.0, -45.0 + W, y0 - 2.0, y0 - 2.0 + L, ear_bot - 0.6 - H, ear_bot - 0.6),
                  on="bracket", how="Camera side, under the bracket's web and the HQ Camera, module flat"),
    }


def solid(b) -> cq.Workplane:
    return box(*b)


def driver_runs(p: Params) -> dict[str, cq.Workplane]:
    """The straight runs a #1 Phillips (shaft 5 mm, 60 mm out) needs to each collar screw's head,
    the hex-key channels down to the tab screws, and the room over the carrier's nut slots."""
    out = {}
    seat = p.ax_x - p.clamp_head_seat
    for sz in (-1, 1):
        for y in p.clamp_y:
            z = p.ax_z + sz * p.clamp_r
            out[f"collar screw head at y {y:g}, z {z:+.1f}"] = cyl_x(6.0, seat - 2.5 - 60.0, seat - 2.5, y, z)
            n0 = p.ax_x + p.clamp_nut_seat
            zz = p.ax_z + sz * p.ear_z1
            out[f"collar nut slot at y {y:g}, z {z:+.1f}"] = box(n0, n0 + p.m3_nut_depth, y - 3, y + 3,
                                                                min(zz, zz + sz * 10), max(zz, zz + sz * 10))
    for x, z in p.tab_holes:
        out[f"tab screw channel at z {z:+.1f}"] = cyl_y(p.access_d, p.collar_y0 + p.pad_t, 90.0, x, z)
    return out


def pi_power_points(p: Params) -> dict[str, np.ndarray]:
    """The Pi 5's USB-C socket and its 5 V GPIO pins (2 and 4), in the gripper frame."""
    def board(u, v, w):                    # Pi board frame -> gripper frame (place_pi)
        return np.array([p.pi_x + w, p.y_max - v, p.ax_z - 42.5 + u])
    return {"USB-C": board(11.2, -1.0, 1.6 + 1.6), "GPIO 5 V (pins 2, 4)": board(8.37 + 1.27, 52.5 + 1.27, 1.6 + 4.0)}


def check(p: Params, parts: dict, name: str, r: dict, ribbons: dict, runs: dict, views: dict, sweep) -> dict:
    b = r["box"]
    s = solid(b)
    res = {"box_mm": {"x": [round(b[0], 1), round(b[1], 1)], "y": [round(b[2], 1), round(b[3], 1)],
                      "z": [round(b[4], 1), round(b[5], 1)]}, "on": r["on"], "how": r["how"]}
    hits = {}
    for opening, tag in ((0.0, "closed"), (100.0, "fully open")):
        g = reference.gripper(opening)
        v = overlap(s, g["fingers"])
        if v > 1e-3:
            hits[f"gripper fingers ({tag})"] = round(v, 1)
    g = reference.gripper()
    v = overlap(s, g["body"])
    if v > 1e-3:
        hits["gripper body"] = round(v, 1)
    for n in ASSEMBLY:
        v = overlap(s, parts[n])
        if v > 1e-3:
            hits[n] = round(v, 1)
    v = overlap(s, sweep)
    if v > 1e-3:
        hits["HQ lens thumbscrews"] = round(v, 1)
    res["runs_into_mm3"] = hits
    res["clear_of_gripper_and_mount_mm"] = round(min(
        [s.val().distance(g["body"].val())] + [s.val().distance(parts[n].val()) for n in ASSEMBLY]
        + [s.val().distance(reference.gripper(o)["fingers"].val()) for o in (0.0, 100.0)]), 2)
    res["in_a_camera_picture_mm3"] = {k: round(overlap(s, v), 1) for k, v in views.items()}
    res["blocks"] = [k for k, w in runs.items() if overlap(s, w) > 1e-3]
    lo, hi = np.array(b[0::2]) - 1.2, np.array(b[1::2]) + 1.2
    res["indicative_ribbon_routes_through_it"] = [
        k for k, pts in ribbons.items()
        if np.any(np.all((pv.Spline(pts, 400).points >= lo) & (pv.Spline(pts, 400).points <= hi), axis=1))]
    res["in_front_of_flange_face_mm"] = round(p.flange_face_y - b[3], 2)
    c = np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2])
    res["centre_to_pi_power_mm"] = {k: round(float(np.linalg.norm(c - q)), 0) for k, q in pi_power_points(p).items()}
    return res


def envelope(parts) -> tuple:
    names = [n for n in ASSEMBLY]
    bb = cq.Compound.makeCompound([parts[n].val() for n in names]).BoundingBox()
    return bb


def draw(p: Params, parts: dict, regs: dict, out: Path) -> None:
    colors = {"A": (0.85, 0.15, 0.55), "B": (0.15, 0.45, 0.95), "C": (0.10, 0.70, 0.35), "D": (0.95, 0.60, 0.05),
              "E": (0.55, 0.25, 0.85)}
    routes = ribbon_routes(p)
    zc = p.ax_z
    views = [("Looking back from the fingertips (gripper see-through)", [(p.ax_x + 5, -420, zc), (p.ax_x + 5, 30, zc),
                                                                           (0, 0, 1)], True, 0.30),
             ("Pi side, from above", [(380, -230, 260), (0, 30, 0), (0, 0, 1)], False, 1.0),
             ("From below", [(170, -260, -330), (-8, 30, -12), (0, 0, 1)], False, 1.0)]
    tiles = []
    for title, cam, parallel, g_op in views:
        pl = plotter((1000, 1000))
        add_gripper(pl, opening=40.0, opacity=g_op)
        add_parts(pl, parts)
        for k, pts in routes.items():
            pl.add_mesh(pv.Spline(pts, 300).tube(radius=1.2), color=(0.90, 0.78, 0.35), smooth_shading=True)
        for name, r in regs.items():
            b = r["box"]
            cube = pv.Box(bounds=(b[0], b[1], b[2], b[3], b[4], b[5]))
            pl.add_mesh(cube, color=colors[name], opacity=0.5, show_edges=True, edge_color=colors[name], line_width=3)
            c = [(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2]
            pl.add_point_labels([c], [name], font_size=44, bold=True, text_color=colors[name], shape_opacity=0.9,
                                shape_color="white", point_size=0, always_visible=True, margin=5)
        pl.add_text(title, position="upper_left", font_size=12, color="black")
        pl.camera_position = cam
        if parallel:
            pl.enable_parallel_projection()
            pl.camera.parallel_scale = 105
        else:
            pl.camera.zoom(1.15)
        img = pl.screenshot(return_img=True)
        pl.close()
        tiles.append(Image.fromarray(img))
    w = sum(t.width for t in tiles)
    sheet = Image.new("RGB", (w, tiles[0].height), "white")
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width
    sheet.save(out)
    print(f"wrote {out}")


def main() -> None:
    p = Params()
    parts = build(p)
    regs = regions(p)
    axes = optical_axes(p)
    views = {"HQ": view_pyramid(*axes["hq"], *hq_fov(p), 250.0, aperture=6.0),
             "Wide": view_pyramid(*axes["cm3w"], *CM3W_FOV, 250.0, aperture=1.5)}
    sweep = hq_place(p)(screw_sweep_local(p.lens_spec, -p.hq_cs_seat, anywhere=True))
    runs = driver_runs(p)
    ribbons = ribbon_routes(p)
    bb = envelope(parts)
    out = {"module_mm": dict(zip(("long", "wide", "tall"), MODULE)),
           "mount_now_mm": {"x": [round(bb.xmin, 1), round(bb.xmax, 1)], "z": [round(bb.zmin, 1), round(bb.zmax, 1)]},
           "pi_power_inputs": {k: [round(float(c), 1) for c in v] for k, v in pi_power_points(p).items()},
           "regions": {}}
    for name, r in regs.items():
        out["regions"][name] = check(p, parts, name, r, ribbons, runs, views, sweep)
        print(name, json.dumps(out["regions"][name]))
    (EXPORTS / "converter_regions.json").write_text(json.dumps(out, indent=2) + "\n")
    draw(p, parts, regs, RENDERS / "converter_regions.png")


if __name__ == "__main__":
    main()
