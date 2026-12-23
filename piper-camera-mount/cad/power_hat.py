#!/usr/bin/env python3
"""A power HAT on the wrist Pi, in place of a separate 24 V to 5 V converter (#10, 2026-12-23).

The two HATs worth trying are modelled as boxes taken from their makers' STEP files (each part's
bounding box, measured 2026-12-23) and put on the mount as it is at 485abc6:

- **Electrokit's Power Supply HAT for Raspberry Pi 5** (EKM002 "PowerPi V", rev 03), on the
  15 mm spacers and the riser it comes with. The 24 V lead goes into its WAGO terminal, which sits
  over the Pi's USB-C socket and takes the wires from the same side.
- **UUGear's Witty Pi 5 HAT+**, on 16 mm standoffs and a 5 mm riser (its own 11 mm standoffs
  would put it on top of the Active Cooler). The lead goes into its screw terminal at the Pi's
  PCIe end.

Each HAT is checked against the gripper through its travel, every part of the mount, the HQ lens's
thumbscrews, both cameras' pictures, the collar screws' driver runs and the J6 flange face. The
camera ribbons are taken out of the Pi's two connectors past it, the air gap over the Active Cooler
is measured, the screws that hold the stack are sized, and the arm is swept through J4, J5 and J6
(arm_sweep.py) to see what the extra height costs. The sweep takes each HAT twice: with its lead,
drawn as a stiff 20 mm stub leaving the terminal, and as the board alone, since a real lead bends.

    xvfb-run -a -s "-screen 0 1920x1080x24" python power_hat.py [--no-sweep]
        # -> ../exports/power_hat.json, ../renders/power_hat.png, ../renders/power_hat_ribbons.png,
        #    ../renders/power_hat_arm.png

The Pi's camera connectors are placed as in Raspberry Pi's own STEP (RaspberryPi5-step.zip),
which puts them 1.6 to 2.8 mm further along the board than piper_mount.py's box model of the Pi.
Nothing here changes the printed parts.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cadquery as cq
import numpy as np
import pyvista as pv
import trimesh
from PIL import Image, ImageDraw, ImageFont

import arm_sweep
import fastener_fit as ff
import reference
from animate import ribbon_routes, route_length
from converter_regions import driver_runs
from lenses import screw_sweep_local
from piper_mount import (ASSEMBLY, CM3W_FOV, EXPORTS, PI_U0, Params, build, cyl_z, hq_fov, hq_place, lbox,
                         optical_axes, overlap, place_pi, view_pyramid)
from render import add_gripper, add_parts, mesh, plotter

RENDERS = Path(__file__).resolve().parent.parent / "renders"

# --- the Pi, in its own frame -------------------------------------------------------------------
# u along the board from the PCIe/microSD end, v across it from the USB-C/HDMI edge, w up from the
# board's underside (piper_mount.make_pi5_local). On the carrier u -> +Z, v -> -Y, w -> +X.
PI_TOP = 1.6
HOLES = [(u, v) for u in (3.5, 61.5) for v in (3.5, 52.5)]
HEADER_TOP = PI_TOP + 8.5               # the Pi's 40-pin header, pins included (piper_mount)
COOLER = dict(u=(4.0, 56.0), v=(12.0, 50.0), top=PI_TOP + 10.0)    # piper_mount's Active Cooler box
ETHERNET = dict(u=(62.45, 88.05), v=(2.28, 18.22), top=PI_TOP + 13.3)
# The two 22-way camera/display connectors, from Raspberry Pi's STEP. A cut through them shows the
# ribbon goes in from above (top entry), into the slot at `slot_u`.
CONNECTORS = {"CAM/DISP 0": dict(u=(47.1, 50.11), slot_u=49.15),
              "CAM/DISP 1": dict(u=(53.3, 56.31), slot_u=55.35)}
CONN_V, CONN_TOP = (0.14, 16.85), PI_TOP + 4.0
RIBBON_W, RIBBON_T = 11.5, 0.3          # 22-way, 0.5 mm pitch flat cable
RIBBON_V = (8.5 - RIBBON_W / 2, 8.5 + RIBBON_W / 2)

# --- the HATs ---------------------------------------------------------------------------------
# Boxes in the Pi's frame (u0, u1, v0, v1) and heights above the HAT's top face, from each maker's
# STEP (Electrokit EKM002_03-STEP.zip; UUGear WittyPi5.step, turned 180 degrees so its header lies
# over the Pi's), with the holes lined up on the Pi's. Parts under 2 mm tall are left out.
HATS = {
    "electrokit": dict(
        label="Electrokit EKM002",
        name="Electrokit Power Supply HAT for Raspberry Pi 5 (EKM002 PowerPi V, rev 03)",
        spacer=15.0, pcb_t=1.59, outline=(0.21, 65.21, 0.0, 56.0),
        cutouts={"camera slot": (47.71, 57.71, -1.0, 16.5), "fan window": (40.97, 62.56, 18.84, 35.36),
                 "recess for the PCIe connector": (-1.0, 5.21, 18.5, 37.5)},
        top=[("inductor", (7.37, 19.95, 23.35, 35.93), 5.52),
             ("capacitor", (29.47, 35.95, 16.24, 22.72), 4.61),
             ("capacitor", (29.47, 35.95, 23.86, 30.34), 4.61),
             ("WAGO 2060-452 input terminal", (8.47, 16.33, 2.65, 15.68), 4.33),
             ("2x20 socket", (7.06, 58.36, 50.0, 55.0), 4.5),
             ("riser pins through the socket (estimate, from photos)", (7.3, 58.1, 50.6, 54.4), 8.5),
             ("QWIIC socket (drawing; not in the STEP)", (22.11, 28.11, 1.06, 5.3), 2.9),
             ("QWIIC socket (drawing; not in the STEP)", (34.81, 40.81, 1.06, 5.3), 2.9)],
        riser=(7.06, 58.36, 50.0, 55.0),
        # The lead leaves the WAGO toward the Pi's USB-C edge (-v, i.e. +Y, toward the arm), where the
        # USB-C cable leaves now, and runs back along the arm: drawn 20 mm past the board's edge.
        lead=(9.4, 15.4, -20.0, 2.65, 1.1, 3.3),
        lead_note="leaves the WAGO terminal toward the arm (+Y), over the Pi's USB-C socket",
        mass_g=dict(board="18 (estimate from the STEP's volumes; not published)", riser=4, spacers_screws=6,
                    total=28),
        # Which connector each camera's ribbon should use with this HAT, and why.
        cameras={"hq": "CAM/DISP 0", "cm3w": "CAM/DISP 1"},
    ),
    "wittypi5": dict(
        label="UUGear Witty Pi 5 HAT+",
        name="UUGear Witty Pi 5 HAT+ (RTC and power management)",
        spacer=16.0, pcb_t=1.0, outline=(0.0, 65.0, 0.0, 56.5),
        cutouts={"2 mm slot by CAM/DISP 0": (49.0, 51.0, 3.0, 20.0)},
        top=[("KF350 screw terminal (input)", (0.15, 6.95, 10.75, 18.75), 8.4),
             ("on/off switch", (-5.51, 6.84, 39.66, 47.06), 7.82),
             ("CR2032 holder", (45.96, 61.66, 23.93, 47.93), 5.3),
             ("battery clip", (48.3, 59.31, 23.18, 28.59), 4.87),
             ("inductor", (15.59, 25.59, 22.05, 33.55), 4.6),
             ("part beside the holder", (50.21, 57.41, 31.88, 46.55), 3.4),
             ("USB-C (5 V in)", (6.41, 15.99, -1.5, 6.03), 3.25),
             ("2x20 stacking header", (6.95, 58.05, 49.96, 55.04), 2.5),
             ("stacking header pins", (7.3, 57.7, 50.3, 54.7), 8.3),
             ("buttons and LEDs", (16.77, 28.28, 5.46, 8.66), 2.52),
             ("buttons and LEDs", (6.3, 14.34, 21.86, 27.33), 2.52),
             ("part over CAM/DISP 1", (53.61, 58.91, 7.24, 16.15), 2.0)],
        riser=(6.95, 58.05, 50.0, 55.0),
        # The screw terminal takes the wires from the board's PCIe end (-u, i.e. -Z).
        lead=(-15.0, 0.15, 11.5, 18.0, 2.0, 4.5),
        lead_note="leaves the screw terminal past the Pi's PCIe end (-Z), then has to turn toward the arm",
        mass_g=dict(board=28, riser=3, spacers_screws=6, total=37),
        cameras={"hq": "CAM/DISP 0", "cm3w": "CAM/DISP 1"},
    ),
}


def levels(spec) -> tuple[float, float]:
    """The HAT's underside and top face (w)."""
    wb = PI_TOP + spec["spacer"]
    return wb, wb + spec["pcb_t"]


def hat_local(spec) -> dict[str, cq.Workplane]:
    """The HAT and what comes with it, in the Pi's frame."""
    wb, wt = levels(spec)
    u0, u1, v0, v1 = spec["outline"]
    pcb = lbox(u0, u1, v0, v1, wb, wt).edges("|Z").fillet(3.0)
    for a0, a1, b0, b1 in spec["cutouts"].values():
        pcb = pcb.cut(lbox(a0, a1, b0, b1, wb - 1, wt + 1))
    for u, v in HOLES:
        pcb = pcb.cut(cyl_z(2.75, wb - 1, wt + 1, u, v))
    parts = None
    for _, (a0, a1, b0, b1), h in spec["top"]:
        b = lbox(a0, a1, b0, b1, wt, wt + h)
        parts = b if parts is None else parts.union(b)
    a0, a1, b0, b1 = spec["riser"]
    riser = lbox(a0, a1, b0, b1, HEADER_TOP, wb)
    spacers = heads = None
    for u, v in HOLES:
        s = cyl_z(5.0, PI_TOP, wb, u, v).cut(cyl_z(2.8, PI_TOP - 1, wb + 1, u, v))    # M2.5 hex, 5 mm AF
        h = cyl_z(5.0, wt, wt + 2.0, u, v)
        spacers = s if spacers is None else spacers.union(s)
        heads = h if heads is None else heads.union(h)
    a0, a1, b0, b1, c0, c1 = spec["lead"]
    lead = lbox(a0, a1, b0, b1, wt + c0, wt + c1)
    return {"pcb": pcb, "parts": parts, "riser": riser, "spacers": spacers, "screw heads": heads, "lead": lead}


def ribbons_local(key: str) -> dict[str, cq.Workplane]:
    """Each camera's ribbon where it leaves the Pi, as a flat strip in the Pi's frame. Through a slot
    the ribbon stands straight up from its connector and turns along the HAT's top; with no slot over
    its connector it turns under the HAT and leaves past the board's USB/Ethernet end."""
    spec = HATS[key]
    wb, wt = levels(spec)
    v0, v1 = RIBBON_V
    t = RIBBON_T

    def up(su, w1):
        return lbox(su - t / 2, su + t / 2, v0, v1, CONN_TOP, w1)

    def along(ua, ub, w):
        return lbox(min(ua, ub), max(ua, ub), v0, v1, w, w + t)

    hq, cm = (CONNECTORS[spec["cameras"][c]]["slot_u"] for c in ("hq", "cm3w"))
    if key == "electrokit":       # both straight up through the slot; HQ over the WAGO terminal
        return {"HQ ribbon": up(hq, wt + 5.0 + t).union(along(-3.0, hq + t / 2, wt + 5.0)),
                "Wide ribbon": up(cm, wt + 3.0 + t).union(along(cm - t / 2, 70.0, wt + 3.0))}
    wr = wb - 1.6                 # Witty Pi: HQ up its 2 mm slot; the Wide under it, over the Ethernet jack
    return {"HQ ribbon": up(hq, wt + 9.0 + t).union(along(-8.0, hq + t / 2, wt + 9.0)),
            "Wide ribbon": up(cm, wr + t).union(along(cm - t / 2, 72.0, wr))}


def placed(p: Params, d: dict[str, cq.Workplane]) -> dict[str, cq.Workplane]:
    return {k: place_pi(p, v) for k, v in d.items()}


def pi_point(p: Params, u, v, w) -> np.ndarray:
    return np.array([p.pi_x + w, p.y_max - v, p.ax_z + PI_U0 + u])


# --- ribbon routes (indicative, as animate.py's) ------------------------------------------------

def routes(p: Params, key: str | None) -> dict[str, np.ndarray]:
    """animate.py's routes, with the last stretch on the Pi side redrawn for each HAT. The camera
    ends are unchanged. y = 55 is the ribbon's centre line over the connectors (v = 8.5)."""
    base = ribbon_routes(p)
    if key is None:
        return base
    spec = HATS[key]
    wb, wt = levels(spec)
    zc, x = p.ax_z, p.pi_x
    z = {c: p.ax_z + PI_U0 + CONNECTORS[spec["cameras"][c]]["slot_u"] for c in ("hq", "cm3w")}
    xc = x + CONN_TOP                                   # connector tops
    hq, cm = base["hq"][:7], base["cm3w"][:6]           # up to beside the gripper, as now
    over = x + wt + (5.0 if key == "electrokit" else 9.0)   # over the WAGO terminal / the screw terminal
    flat = x + wt + (5.0 if key == "electrokit" else 3.8)   # along the top, toward the slot
    hq_tail = [(40, 40, zc - 48), (52, 50, zc - 48), (over, 55, zc - 41), (over, 55, zc - 30),
               (flat, 55, zc - 12), (flat, 55, z["hq"] - 6), (flat - 3, 55, z["hq"] - 1),
               (x + wt - 1, 55, z["hq"]), (xc + 2, 55, z["hq"]), (xc, 55, z["hq"])]
    if key == "electrokit":                             # down through the slot from the top
        cm_tail = [(p.pi_x, 40, 52), (52, 50, 47), (x + wt + 3, 55, 32), (x + wt + 3, 55, z["cm3w"] + 7),
                   (x + wt, 55, z["cm3w"] + 1.5), (x + wt - 2, 55, z["cm3w"]), (xc + 2, 55, z["cm3w"]),
                   (xc, 55, z["cm3w"])]
    else:                                               # under the HAT, over the Ethernet jack
        xr = x + wb - 1.45
        cm_tail = [(p.pi_x, 40, 52), (45, 50, 47), (xr, 55, 36), (xr, 55, 26), (xr, 55, z["cm3w"] + 7),
                   (xr - 2, 55, z["cm3w"] + 1.5), (xr - 5, 55, z["cm3w"]), (xc + 2, 55, z["cm3w"]),
                   (xc, 55, z["cm3w"])]
    return {"hq": np.vstack([hq, np.array(hq_tail, float)]), "cm3w": np.vstack([cm, np.array(cm_tail, float)])}


# --- checks ----------------------------------------------------------------------------------

def wrist_reach(p: Params, shapes) -> float:
    """Furthest distance (mm) of any vertex from the J6 axis (x, z) = (ax_x, ax_z)."""
    r = 0.0
    for s in shapes:
        for wp in (s.vals() if isinstance(s, cq.Workplane) else [s]):
            verts, _ = wp.tessellate(0.2, 0.3)
            a = np.array([(v.x, v.z) for v in verts])
            r = max(r, float(np.hypot(a[:, 0] - p.ax_x, a[:, 1] - p.ax_z).max()))
    return r


def cooler_open_fraction(spec) -> dict:
    """How much of the Active Cooler's footprint the HAT leaves open, and the air gap over it."""
    from shapely.geometry import box as sbox
    cool = sbox(COOLER["u"][0], COOLER["v"][0], COOLER["u"][1], COOLER["v"][1])
    u0, u1, v0, v1 = spec["outline"]
    cover = sbox(u0, v0, u1, v1)
    for a0, a1, b0, b1 in spec["cutouts"].values():
        cover = cover.difference(sbox(a0, b0, a1, b1))
    covered = cool.intersection(cover).area
    wb, _ = levels(spec)
    return {"air_gap_over_cooler_mm": round(wb - COOLER["top"], 2),
            "cooler_footprint_open_pct": round(100 * (1 - covered / cool.area), 1),
            "hat_plus_spec": "at least 15 mm board-to-board with the Active Cooler, 16 mm ideal"}


def fasteners(p: Params, parts: dict, spec, hat_world: dict) -> dict:
    """Long M2.5 screws from the HAT's top, through the HAT's spacers, the Pi and the printed spacers,
    into the nuts in the carrier (fastener_fit.py's method and obstacles, plus the HAT)."""
    _, wt = levels(spec)
    obs = ff.obstacles(p, parts)
    for k in ("pcb", "parts", "riser"):
        obs[f"HAT {k}"] = hat_world[k].val()
    cams = ff.views(p)
    seat_x = p.pi_x + wt
    floor = p.carrier_x0 + p.m25_nut_h
    axes = [(cq.Vector(seat_x, p.y_max - v, p.ax_z + PI_U0 + u), cq.Vector(-1, 0, 0)) for u, v in HOLES]
    e0, e1 = seat_x - floor, seat_x - floor + ff.NUT_M["M2.5"]
    rows = []
    for L in (20, 25, 28, 30, 35):
        hits, seen = {}, {}
        for s, d in axes:
            hits.update(ff.touching(ff.shank("M2.5", s, d, L, start=0.5), obs))
            seen.update(ff.touching(ff.shank("M2.5", s, d, L, start=0.5), cams))
        rows.append({"length": L, "reaches_nut": L >= e0, "past_nut_far_face": round(L - e1, 2),
                     "engaged": round(max(0.0, min(L, e1) - e0), 2), "runs_into": hits,
                     "in_a_camera_view_mm3": seen})
    return {"seat": "the HAT's top face, x = %.2f" % seat_x, "thread_from_seat_mm": [round(e0, 2), round(e1, 2)],
            "longest_clear_mm": ff.longest("M2.5", axes, obs), "lengths": rows}


def check(p: Params, parts: dict, key: str, runs: dict, views: dict, sweep_screws) -> dict:
    spec = HATS[key]
    wb, wt = levels(spec)
    hat = placed(p, hat_local(spec))
    rib = placed(p, ribbons_local(key))
    body = reference.gripper()["body"]
    fingers = {o: reference.gripper(o)["fingers"] for o in (0.0, 25.0, 50.0, 75.0, 100.0)}
    res = {"name": spec["name"], "spacer_mm": spec["spacer"]}
    hits = {}
    for k, s in hat.items():
        h = {}
        for opening, fg in fingers.items():
            v = overlap(s, fg)
            if v > 1e-3:
                h[f"gripper fingers at {opening:g} mm"] = round(v, 2)
        v = overlap(s, body)
        if v > 1e-3:
            h["gripper body"] = round(v, 2)
        for n in ASSEMBLY:
            v = overlap(s, parts[n])
            if v > 1e-3:
                h[n] = round(v, 2)
        v = overlap(s, sweep_screws)
        if v > 1e-3:
            h["HQ lens thumbscrews"] = round(v, 2)
        if h:
            hits[k] = h
    res["runs_into_mm3"] = hits
    allhat = cq.Compound.makeCompound([s.val() for s in hat.values()])
    res["clear_of_gripper_mm"] = round(min([allhat.distance(body.val())] + [
        allhat.distance(fg.val()) for fg in fingers.values()]), 1)
    res["in_a_camera_picture_mm3"] = {k: round(sum(overlap(s, v) for s in hat.values()), 2)
                                      for k, v in views.items()}
    res["blocks_driver_runs"] = [k for k, w in runs.items() if any(overlap(s, w) > 1e-3 for s in hat.values())]
    ymax = max(s.val().BoundingBox().ymax for k, s in hat.items() if k != "lead")
    res["rearmost_y_without_lead"] = round(ymax, 2)
    res["in_front_of_flange_face_mm"] = round(p.flange_face_y - ymax, 2)
    res["lead"] = spec["lead_note"]
    # Ribbons: through the HAT, or under it?
    rr = {}
    for k, s in rib.items():
        r = {"runs_into_mm3": {}}
        for n, h in hat.items():
            if n == "lead":
                continue
            v = overlap(s, h)
            if v > 1e-3:
                r["runs_into_mm3"][f"HAT {n}"] = round(v, 3)
        r["closest_to_hat_mm"] = round(min(s.val().distance(h.val()) for n, h in hat.items() if n != "lead"), 2)
        rr[k] = r
    if key == "wittypi5":
        wr = wb - 1.6
        rr["Wide ribbon"]["under_the_hat"] = {
            "over_ethernet_jack_mm": round(wr - ETHERNET["top"], 2),
            "under_hat_mm": round(wb - (wr + RIBBON_T), 2),
            "note": "runs into the standoff at the Pi's USB-C/Ethernet corner (u 61.5, v 3.5) unless it is left out"}
    res["ribbons"] = rr
    res["cameras_on"] = {"HQ": spec["cameras"]["hq"], "Wide": spec["cameras"]["cm3w"]}
    res["cooling"] = cooler_open_fraction(spec)
    tallest = max(h for _, _, h in spec["top"])
    res["stack_above_pi_board_mm"] = round(wt + tallest - PI_TOP, 2)
    res["outermost_x"] = round(p.pi_x + wt + tallest, 2)
    res["mass_g"] = spec["mass_g"]
    res["fasteners"] = fasteners(p, parts, spec, hat)
    ln = {k: round(route_length(v), 1) for k, v in routes(p, key).items()}
    res["ribbon_route_mm"] = {"HQ": ln["hq"], "Wide": ln["cm3w"]}
    return res


# --- renders ---------------------------------------------------------------------------------

HAT_COLORS = {"pcb": (0.10, 0.10, 0.12), "parts": (0.55, 0.55, 0.60), "riser": (0.15, 0.15, 0.15),
              "spacers": (0.80, 0.70, 0.35), "screw heads": (0.75, 0.75, 0.78), "lead": (0.85, 0.12, 0.10)}
RIBBON = (0.90, 0.78, 0.35)


def add_hat(pl, p, key, opacity=1.0):
    for k, s in placed(p, hat_local(HATS[key])).items():
        pl.add_mesh(mesh(s), color=HAT_COLORS[k], opacity=opacity, smooth_shading=False, specular=0.2)


def add_routes(pl, p, key):
    for name, pts in routes(p, key).items():
        pl.add_mesh(pv.Spline(pts, 400).tube(radius=1.0), color=RIBBON, smooth_shading=True)


def label(img: np.ndarray, text: str) -> Image.Image:
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 30)
    except OSError:
        font = ImageFont.load_default()
    d.text((24, 18), text, fill=(0, 0, 0), font=font)
    return im


def sheet(tiles: list[Image.Image], cols: int, out: Path) -> None:
    w, h = tiles[0].size
    rows = (len(tiles) + cols - 1) // cols
    im = Image.new("RGB", (w * cols, h * rows), "white")
    for i, t in enumerate(tiles):
        im.paste(t, ((i % cols) * w, (i // cols) * h))
    im.save(out)
    print(f"wrote {out}")


def draw(p: Params, parts: dict, out: Path) -> None:
    zc = p.ax_z
    tiles = []
    for key in (None, "electrokit", "wittypi5"):
        title = "Now (no HAT)" if key is None else HATS[key]["label"]
        for view in ("pi", "end"):
            pl = plotter((1000, 900))
            add_gripper(pl, opening=40.0, opacity=1.0 if view == "pi" else 0.35)
            add_parts(pl, parts)
            if key:
                add_hat(pl, p, key)
            add_routes(pl, p, key)
            if view == "pi":
                pl.camera_position = [(330, 200, 210), (30, 25, 0), (0, 0, 1)]
                pl.camera.zoom(1.25)
                txt = f"{title}: Pi side"
            else:
                pl.camera_position = [(p.ax_x + 10, -420, zc), (p.ax_x + 10, 30, zc), (0, 0, 1)]
                pl.enable_parallel_projection()
                pl.camera.parallel_scale = 100
                txt = f"{title}: from the fingertips"
            tiles.append(label(pl.screenshot(return_img=True), txt))
            pl.close()
    sheet(tiles, 2, out)


def draw_ribbons(p: Params, parts: dict, out: Path) -> None:
    """Close-ups of the camera connectors with each HAT see-through: the ribbons as flat strips
    where they leave the Pi (ribbons_local), and the rest of their indicative routes."""
    titles = {"electrokit": "Electrokit: both ribbons straight up its slot",
              "wittypi5": "Witty Pi 5: HQ up its 2 mm slot, Wide under it"}
    tiles = []
    focus = pi_point(p, 50.0, 10.0, 14.0)
    for key in ("electrokit", "wittypi5"):
        for cam in ([tuple(focus + np.array([150.0, 150.0, 30.0])), tuple(focus), (0, 0, 1)],
                    [tuple(focus + np.array([200.0, 0.0, 0.0])), tuple(focus), (0, 1, 0)]):
            pl = plotter((1000, 900))
            add_parts(pl, parts, names=("carrier", "pi_spacers", "pi5"))
            add_hat(pl, p, key, opacity=0.35)
            for _, strip in placed(p, ribbons_local(key)).items():
                pl.add_mesh(mesh(strip), color=(0.95, 0.70, 0.10), smooth_shading=False)
            add_routes(pl, p, key)
            pl.camera_position = cam
            pl.camera.zoom(1.9)
            tiles.append(label(pl.screenshot(return_img=True), titles[key]))
            pl.close()
    sheet(tiles, 2, out)


# --- the arm -----------------------------------------------------------------------------------

def tm(wp, tol=0.3, ang=0.5) -> trimesh.Trimesh:
    shapes = wp.vals() if isinstance(wp, cq.Workplane) else [wp]
    V, F, off = [], [], 0
    for s in shapes:
        v, t = s.tessellate(tol, ang)
        V += [(q.x, q.y, q.z) for q in v]
        F += [(a + off, b + off, c + off) for a, b, c in t]
        off += len(v)
    return trimesh.Trimesh(np.array(V), np.array(F), process=False)


def arm_objects(p: Params, parts: dict) -> dict[str, trimesh.Trimesh]:
    mount = trimesh.util.concatenate([tm(parts[n]) for n in ASSEMBLY])
    g = reference.gripper(0.0, for_checks=False)
    grip = trimesh.util.concatenate([tm(g["body"]), tm(g["fingers"])])
    objs = {"gripper": grip, "mount now": mount}
    for key, spec in HATS.items():
        hat = placed(p, hat_local(spec))
        objs[f"{spec['label']} (with its lead)"] = trimesh.util.concatenate([tm(s) for s in hat.values()])
        # The lead is drawn as a stiff 20 mm stub; the board alone shows what the HAT itself does.
        objs[f"{spec['label']} (board only)"] = trimesh.util.concatenate(
            [tm(s) for k, s in hat.items() if k != "lead"])
    return objs


def arm(p: Params, parts: dict) -> tuple[dict, dict]:
    objs = arm_objects(p, parts)
    t = time.time()
    res = arm_sweep.sweep(objs, skip={("gripper", "link5")})
    print(f"arm sweep: {res['poses_checked']} poses in {time.time() - t:.0f} s")
    j5 = np.arange(-75, 75.01, 5)
    j6 = np.arange(-180, 180, 10)
    ranges = {}
    for k in objs:
        ranges[k] = {}
        for base in ("rest", "ready"):
            for j4 in (-100, -50, 0, 50, 100):
                r = arm_sweep.j5_free_range(res["touching"][k], base, float(j4), j6, j5)
                vals = [v for v in r.values() if v is not None]
                ranges[k][f"{base}, J4 {j4:+d}"] = {
                    "J5_free_at_every_J6": [max(v[0] for v in vals), min(v[1] for v in vals)] if vals else None,
                    "J6_touching_at_J5_0": [float(a) for a, v in r.items() if v is None]}
    summary = {"poses_checked": res["poses_checked"],
               "grid": "J1-J3 at rest (0, 0, 0) and ready (0, 60, -60); J4 -100 to 100 by 50; J5 -75 to 75 "
                       "by 5; J6 all the way round by 10",
               "min_distance_mm": res["min_distance_mm"], "J5_free_range": ranges}
    return summary, objs


def nearest_j6(obj: trimesh.Trimesh, link: str, base, a5: float) -> tuple[float, float]:
    """The J6 angle (10 degree steps) that brings `obj` nearest `link`, and the distance."""
    import fcl
    links = arm_sweep.link_meshes()
    i = arm_sweep.LINKS.index(link)
    lo = fcl.CollisionObject(arm_sweep._bvh(links[link]), arm_sweep._tf(np.eye(4)))
    ho = fcl.CollisionObject(arm_sweep._bvh(obj.copy().apply_transform(arm_sweep.GRIPPER_TO_FLANGE)),
                             arm_sweep._tf(np.eye(4)))
    best = (np.inf, 0.0)
    for a6 in np.arange(-180, 180, 10):
        F = arm_sweep.frames((*base, a5, float(a6)))
        lo.setTransform(arm_sweep._tf(F[i - 1]))
        ho.setTransform(arm_sweep._tf(F[5]))
        d = fcl.distance(lo, ho, fcl.DistanceRequest(), fcl.DistanceResult())
        if d < best[0]:
            best = (float(d), float(a6))
    return best


def draw_arm(p: Params, objs: dict, out: Path) -> dict:
    """The arm in its ready pose with J5 at each limit, and J6 turned to bring the Electrokit HAT
    nearest link 4."""
    links = arm_sweep.link_meshes()
    key = f"{HATS['electrokit']['label']} (with its lead)"
    tiles, shown = [], {}
    for a5 in (-75.0, 75.0):
        d, a6 = nearest_j6(objs[key], "link4", arm_sweep.READY, a5)
        shown[f"J5 {a5:+.0f}"] = {"J6": a6, "HAT with its lead to link 4 (mm)": round(d, 1)}
        F = arm_sweep.frames((*arm_sweep.READY, a5, a6))
        pl = plotter((1000, 900))
        for i, n in enumerate(arm_sweep.LINKS):
            T = np.eye(4) if n == "base" else F[i - 1]
            pl.add_mesh(pv.wrap(links[n].copy().apply_transform(T)), color=(0.80, 0.80, 0.82), smooth_shading=True)
        T6 = F[5] @ arm_sweep.GRIPPER_TO_FLANGE
        pl.add_mesh(pv.wrap(objs["gripper"].copy().apply_transform(T6)), color=(0.65, 0.66, 0.70))
        pl.add_mesh(pv.wrap(objs["mount now"].copy().apply_transform(T6)), color=(0.93, 0.45, 0.13))
        pl.add_mesh(pv.wrap(objs[key].copy().apply_transform(T6)), color=(0.10, 0.10, 0.12))
        # Look at the middle of J5 and the HAT, from the side the HAT faces and a little from the
        # arm's side, far enough back to show link 4, the mount and the HAT together.
        hat = objs[key].copy().apply_transform(T6)
        focus = (F[4][:3, 3] + hat.centroid) / 2
        side = T6[:3, 0] + np.array([0.0, -1.2, 0.4])
        pl.camera_position = [tuple(focus + 650.0 * side / np.linalg.norm(side)), tuple(focus), (0, 0, 1)]
        tiles.append(label(pl.screenshot(return_img=True),
                           f"Ready pose, J5 {a5:+.0f}, J6 {a6:+.0f}: HAT and lead {d:.1f} mm from link 4"))
        pl.close()
    sheet(tiles, 2, out)
    return shown


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-sweep", action="store_true", help="skip the arm sweep (about 5 minutes)")
    args = ap.parse_args()
    p = Params()
    parts = build(p)
    axes = optical_axes(p)
    views = {"HQ": view_pyramid(*axes["hq"], *hq_fov(p), 250.0, aperture=6.0),
             "Wide": view_pyramid(*axes["cm3w"], *CM3W_FOV, 250.0, aperture=1.5)}
    screws = hq_place(p)(screw_sweep_local(p.lens_spec, -p.hq_cs_seat, anywhere=True))
    runs = driver_runs(p)
    out = {"mount": "485abc6, as piper_mount.Params() builds it",
           "connectors": {k: {"u_mm": list(v["u"]), "v_mm": list(CONN_V)} for k, v in CONNECTORS.items()},
           "now": {"ribbon_route_mm": {k: round(route_length(v), 1) for k, v in ribbon_routes(p).items()},
                   "outermost_x": round(max(parts[n].val().BoundingBox().xmax for n in ASSEMBLY), 2),
                   "reach_from_j6_axis_mm": round(wrist_reach(p, [parts[n] for n in ASSEMBLY]), 1)},
           "hats": {}}
    for key in HATS:
        t = time.time()
        res = check(p, parts, key, runs, views, screws)
        hat = placed(p, hat_local(HATS[key]))
        res["reach_from_j6_axis_mm"] = {
            "without_lead": round(wrist_reach(p, [s for k, s in hat.items() if k != "lead"]), 1),
            "with_lead": round(wrist_reach(p, list(hat.values())), 1)}
        out["hats"][key] = res
        print(key, f"({time.time() - t:.0f} s)", json.dumps(res)[:1500])
    if not args.no_sweep:
        out["arm"], objs = arm(p, parts)
        out["arm"]["drawn"] = draw_arm(p, objs, RENDERS / "power_hat_arm.png")
    (EXPORTS / "power_hat.json").write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {EXPORTS / 'power_hat.json'}")
    draw(p, parts, RENDERS / "power_hat.png")
    draw_ribbons(p, parts, RENDERS / "power_hat_ribbons.png")


if __name__ == "__main__":
    main()
