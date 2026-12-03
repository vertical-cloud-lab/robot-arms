#!/usr/bin/env python3
"""The printed tooling of the PiPER prototyping cell (#94): CAD, print files and a tooling sheet.

Every printed part is built from the boxes animate_station.py simulates (NEST_BOXES, SADDLE_BOXES,
RACK_BOXES, HOLSTER_BOXES, SLEEVE_BOX, COMB_BOXES), so the parts to print and the parts the arm
handles in the simulation have the same shapes. The CAD adds only details the simulation leaves
out, none of which moves a face that the arm or a part touches: rounded corners, lead-in chamfers,
the sleeve's bore for the ratchet handle, a floor under each screw in the comb, and the holster's
front wall joined to its side walls.

    pip install cadquery mujoco pillow numpy
    sudo apt-get install -y prusa-slicer        # optional: filament and time estimates
    MUJOCO_GL=egl python printed_tooling.py     # writes printed/

printed/ gets an STL and a STEP of each part, in the orientation to print it, plus
tooling_sheet.png (each part on its own and in use in the simulation) and build_plate.png.

The cell for the changed plate (animate_station.py --design dfa, doser_dfa.py) needs only two
printed fixtures, the same nest and a rack for the motor clips:

    MUJOCO_GL=egl python printed_tooling.py --design dfa     # writes dfa/tooling/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import pathlib
import pickle
import re
import shutil
import subprocess
import tempfile

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import cadquery as cq  # noqa: E402
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import animate_station as st  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
MM = 1000.0
SLEEVE_CLEAR = 0.2      # mm a side between the sleeve's bore and the ratchet handle
PLATE = 256.0           # mm, a Bambu X1/P1-size build plate; the H2D's is bigger
INK, MUTED = (25, 28, 33), (95, 100, 108)

# ----------------------------------------------------------------------------- CAD (mm)


def solid(b) -> cq.Workplane:
    """A box (x0, x1, y0, y1, z0, z1) in metres, as a solid in mm."""
    x0, x1, y0, y1, z0, z1 = (v * MM for v in b)
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def union(first: cq.Workplane, *rest: cq.Workplane) -> cq.Workplane:
    for w in rest:
        first = first.union(w)
    return first


def nest_tray() -> cq.Workplane:
    return solid(st.NEST_BOXES[0]).edges("|Z").fillet(5)


def nest_posts() -> cq.Workplane:
    return union(*[solid(b).faces(">Z").edges().chamfer(1.0) for b in st.NEST_BOXES[1:]])


def nest() -> cq.Workplane:
    return nest_tray().union(nest_posts())


def saddle() -> cq.Workplane:
    return union(*[solid(b) for b in st.SADDLE_BOXES]).faces(">Z").edges().chamfer(0.8)


def saddle_rack() -> cq.Workplane:
    base = solid(st.RACK_BOXES[0]).edges("|Z").fillet(4)
    return union(base, *[solid(b).faces(">Z").edges().chamfer(0.8) for b in st.RACK_BOXES[1:]])


def ratchet_holster() -> cq.Workplane:
    base = solid(st.HOLSTER_BOXES[0]).edges("|Z").fillet(3)
    # The simulation's low front wall only meets the side walls along an edge; run it out to
    # their outer faces so the print is one solid.
    x0, x1 = st.HOLSTER_BOXES[1][0], st.HOLSTER_BOXES[2][1]
    front = (x0, x1, *st.HOLSTER_BOXES[4][2:])
    return union(base, *[solid(b) for b in st.HOLSTER_BOXES[1:4]], solid(front))


def ratchet_sleeve() -> cq.Workplane:
    x0, x1, y0, y1, _, _ = (v * MM for v in st.HANDLE_BOX)
    bore = (cq.Workplane("XY").box(x1 - x0 + 2 * SLEEVE_CLEAR, y1 - y0 + 2 * SLEEVE_CLEAR, 200)
            .translate(((x0 + x1) / 2, (y0 + y1) / 2, st.GRIP_Z * MM)))
    return solid(st.SLEEVE_BOX).edges("|Z").chamfer(0.8).cut(bore)


def screw_comb() -> cq.Workplane:
    base = solid(st.COMB_BOXES[0]).edges("|Z").fillet(2)
    teeth = [solid(b).faces(">Z").edges().chamfer(0.5) for b in st.COMB_BOXES[1:]]
    # a floor between each pair of teeth, so the M2.5 shank (axis at PRES_Z) rests on it
    floors = [solid((x - 0.0013, x + 0.0013, -0.008, 0.008, st.PRES_Z - 0.0025, st.PRES_Z - 0.00125))
              for x in st.COMB_X]
    return union(base, *teeth, *floors)


def clip_rack() -> cq.Workplane:
    base = solid(st.CLIP_RACK_BOXES[0]).edges("|Z").fillet(4)
    return union(base, *[solid(b) for b in st.CLIP_RACK_BOXES[1:]])


YELLOW = (0.95, 0.80, 0.15)
# name: (builder, copies, colour, title, print note, what it does). flip = print it upside down.
PARTS = {
    "nest": dict(build=nest, n=1, rgba=(0.30, 0.32, 0.36), title="Nest",
                 print="Flat, as shown.",
                 does="Puts the mounting plate where the arm expects it: a 4 mm tray with five "
                      "posts along the plate's edges, chamfered so the plate drops in. The posts "
                      "are drawn yellow, as in the animation; it prints in one colour."),
    "saddle": dict(build=saddle, n=3, rgba=(0.95, 0.80, 0.15), title="Saddle", flip=True,
                   print="Upside down, so the face the motor slides on is the smooth one.",
                   does="Holds the NEMA-11 at the bore's height until its four screws are in. "
                        "Its shorter end stands on the plate's 6 mm slab and its taller end on "
                        "the nest, with the step at the slab's edge."),
    "saddle_rack": dict(build=saddle_rack, n=1, rgba=(0.38, 0.40, 0.44), title="Saddle rack",
                        print="Flat, as shown.",
                        does="Keeps three saddles, each on a 6 mm step like the slab, so the "
                             "arm picks and returns a saddle the same way it puts one on the plate."),
    "ratchet_holster": dict(build=ratchet_holster, n=1, rgba=(0.18, 0.55, 0.45),
                            title="Ratchet holster", print="Flat, as shown.",
                            does="The ratchet stands in it head down, handle up. The low front "
                                 "wall under the bit stops it tipping out, which it did in the "
                                 "simulation before the wall was added."),
    "ratchet_sleeve": dict(build=ratchet_sleeve, n=1, rgba=(0.20, 0.70, 0.55),
                           title="Ratchet sleeve", print="Standing, bore vertical.",
                           does="Slides onto the ratchet's handle and gives the fingers two flat "
                                "15 × 22 mm faces. Its rectangular bore stops it turning on the "
                                "handle. Size the bore to the real ratchet before printing."),
    "screw_comb": dict(build=screw_comb, n=1, rgba=(0.33, 0.35, 0.39), title="Screw comb",
                       print="Flat, as shown.",
                       does="Holds four M2.5 × 8s level at a 10 mm pitch, heads out toward the "
                            "bit, each shank on a floor between two teeth. A person refills it."),
}


PARTS_DFA = {
    "nest": PARTS["nest"],
    "clip_rack": dict(build=clip_rack, n=1, rgba=(0.38, 0.40, 0.44), title="Clip rack", print="Flat, as shown.",
                      does=f"Keeps four motor clips upright, the way up they go on, {st.CLIP_PITCH * 1000:.0f} mm apart: each "
                           "sits on a rib narrower than its barbs, with a post under each end of its "
                           "cap and a ledge under its tongue, which keeps it from tipping back. The "
                           "fingers take a clip by its tab. The ribs are drawn yellow, as in the animation."),
}
NOTE = ("The STLs are the simulated shapes plus rounded corners, lead-in chamfers, the sleeve's bore, "
        "the comb's screw floors and the holster's joined walls.")
NOTE_DFA = ("The STLs are the simulated shapes plus rounded corners and the nest posts' chamfers. The "
            "clip itself is part of the doser, not tooling: dfa/motor-clip-print.stl.")
TITLE = "Printed tooling for the PiPER cell"


def for_print(s: cq.Shape, flip: bool) -> cq.Shape:
    """Turn a part into its print orientation, centred on the plate's origin, on z = 0."""
    if flip:
        s = s.rotate(cq.Vector(0, 0, 0), cq.Vector(1, 0, 0), 180)
    bb = s.BoundingBox()
    return s.translate(cq.Vector(-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, -bb.zmin))


def build_parts(out: pathlib.Path, scratch: pathlib.Path) -> dict:
    """Write each part's STL and STEP (print orientation) to out, and a use-frame STL to scratch."""
    out.mkdir(parents=True, exist_ok=True)
    info = {}
    for name, p in PARTS.items():
        s = p["build"]().val()
        cq.exporters.export(s, str(scratch / f"{name}_use.stl"), tolerance=0.02, angularTolerance=0.1)
        if name == "nest":   # drawn in two colours, like the animation
            for sub in (nest_tray, nest_posts):
                cq.exporters.export(sub().val(), str(scratch / f"{sub.__name__}_use.stl"),
                                    tolerance=0.02, angularTolerance=0.1)
        sp = for_print(s, p.get("flip", False))
        cq.exporters.export(sp, str(out / f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        step = out / f"{name}.step"
        cq.exporters.export(sp, str(step))
        # a fixed header (OCC writes the export time), so an unchanged part makes no diff
        step.write_text(re.sub(r"FILE_NAME\('Open CASCADE Shape Model','[^']*'",
                               f"FILE_NAME('{name}.step','2026-12-02T00:00:00'", step.read_text(), count=1))
        bb = sp.BoundingBox()
        info[name] = {"size_mm": [round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)],
                      "volume_cm3": round(s.Volume() / 1000, 2), "copies": p["n"]}
        print(name, info[name])
    return info


# ----------------------------------------------------------------------------- slicer estimate


def slice_estimate(stl: pathlib.Path) -> dict | None:
    """Filament and time from PrusaSlicer's CLI: 0.4 mm nozzle, 0.2 mm layers, 15 % gyroid, PLA.
    The time is for PrusaSlicer's default printer settings; a Bambu printer is quicker."""
    exe = shutil.which("prusa-slicer")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as td:
        g = pathlib.Path(td) / "part.gcode"
        cmd = [exe, "--export-gcode", "--nozzle-diameter", "0.4", "--layer-height", "0.2",
               "--first-layer-height", "0.2", "--perimeters", "3", "--top-solid-layers", "5",
               "--bottom-solid-layers", "4", "--fill-density", "15%", "--fill-pattern", "gyroid",
               "--filament-diameter", "1.75", "--filament-density", "1.24",
               "--bed-shape", f"0x0,{PLATE:.0f}x0,{PLATE:.0f}x{PLATE:.0f},0x{PLATE:.0f}",
               "--center", f"{PLATE / 2:.0f},{PLATE / 2:.0f}", "--output", str(g), str(stl)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if r.returncode != 0 or not g.exists():
            print("prusa-slicer failed:", r.stderr[-400:])
            return None
        text = g.read_text(errors="ignore")
    grams = re.search(r"; (?:total )?filament used \[g\] = ([\d.]+)", text)
    t = re.search(r"; estimated printing time \(normal mode\) = ([\dhms ]+)", text)
    if not (grams and t):
        return None
    secs = sum(int(v) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[u] for v, u in re.findall(r"(\d+)([dhms])", t.group(1)))
    return {"filament_g": round(float(grams.group(1)), 1), "minutes": round(secs / 60)}


# ----------------------------------------------------------------------------- rendering

LIGHTS = """
  <visual>
    <global offwidth="1800" offheight="1200"/>
    <quality shadowsize="4096" offsamples="8"/>
    <headlight ambient="0.45 0.45 0.45" diffuse="0.42 0.42 0.42" specular="0.04 0.04 0.04"/>
    <map znear="0.002" zfar="5" shadowclip="0.6"/>
  </visual>"""


def rgba(c, a=1.0) -> str:
    return " ".join(f"{v:.3f}" for v in (*c, a))


def render_xml(xml: str, cam: str, W: int, H: int, scratch: pathlib.Path) -> Image.Image:
    path = scratch / "_scene.xml"
    path.write_text(xml)
    m = mujoco.MjModel.from_xml_path(str(path))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    r = mujoco.Renderer(m, H, W)
    r.update_scene(d, camera=cam)
    img = Image.fromarray(r.render())
    r.close()
    return img


def fit_camera(lo: np.ndarray, hi: np.ndarray, az: float, el: float, fovy: float, aspect: float,
               pad: float = 1.06) -> tuple[np.ndarray, np.ndarray]:
    """A camera position and look-at point that frame the box lo..hi (metres) from (az, el) deg."""
    c = (lo + hi) / 2
    f = np.array([math.cos(math.radians(el)) * math.cos(math.radians(az)),
                  math.cos(math.radians(el)) * math.sin(math.radians(az)), math.sin(math.radians(el))])
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - c
    xa = np.cross(-f, [0, 0, 1.0])
    xa /= np.linalg.norm(xa)
    ya = np.cross(xa, -f)
    w = np.abs(corners @ xa).max()
    h = np.abs(corners @ ya).max()
    t = math.tan(math.radians(fovy) / 2)
    dist = pad * max(h / t, w / (t * aspect)) + np.abs(corners @ f).max()
    return c + f * dist, c


def bare_render(name: str, scratch: pathlib.Path, W: int, H: int, az: float, el: float) -> Image.Image:
    """The part on its own, the way up it is used, on a light floor."""
    mesh = scratch / f"{name}_use.stl"
    V = mesh_bounds(mesh)
    lo, hi = V[0] / MM, V[1] / MM
    pos, look = fit_camera(lo, hi, az, el, 30, W / H)
    parts = ([("nest_tray", PARTS["nest"]["rgba"]), ("nest_posts", YELLOW)]
             if name == "nest" else [(name, PARTS[name]["rgba"])])
    meshes = "".join(f'<mesh name="{n}" file="{scratch / (n + "_use.stl")}" scale="0.001 0.001 0.001"/>'
                     for n, _ in parts)
    geoms = "".join(f'<geom type="mesh" mesh="{n}" rgba="{rgba(c)}"/>' for n, c in parts)
    xml = f"""<mujoco>{LIGHTS}
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="1 1 1" rgb2="0.93 0.94 0.96" width="64" height="384"/>
    {meshes}
  </asset>
  <worldbody>
    <light pos="{fmt3(look + np.array([0.3, -0.4, 1.0]))}" dir="-0.3 0.4 -1" directional="true" castshadow="true" diffuse="0.5 0.5 0.5"/>
    <geom type="plane" pos="0 0 {lo[2]:.5f}" size="2 2 0.01" rgba="0.94 0.94 0.95 1"/>
    {geoms}
    <camera name="c" pos="{fmt3(pos)}" xyaxes="{st.look_xyaxes(pos, look)}" fovy="30"/>
  </worldbody>
</mujoco>"""
    return render_xml(xml, "c", W, H, scratch)


def mesh_bounds(stl: pathlib.Path) -> np.ndarray:
    data = stl.read_bytes()
    n = int(np.frombuffer(data[80:84], np.uint32)[0])
    rec = np.frombuffer(data[84:84 + 50 * n], dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    v = rec["v"].reshape(-1, 3)
    return np.array([v.min(0), v.max(0)])


def fmt3(v) -> str:
    return " ".join(f"{x:.5f}" for x in v)


def plate_render(scratch: pathlib.Path, out: pathlib.Path, W: int, H: int, layout: dict) -> tuple[Image.Image, tuple]:
    """Every part in its print orientation on a 256 mm build plate, labelled."""
    meshes, geoms = [], []
    for name, places in layout.items():
        meshes.append(f'<mesh name="{name}" file="{out / (name + ".stl")}" scale="0.001 0.001 0.001"/>')
        for x, y, yaw in places:
            geoms.append(f'<geom type="mesh" mesh="{name}" pos="{x / MM:.4f} {y / MM:.4f} 0.0006" '
                         f'euler="0 0 {math.radians(yaw):.4f}" rgba="{rgba(PARTS[name]["rgba"])}"/>')
    half = PLATE / 2 / MM
    grid = []
    for k in range(-5, 6):
        g = k * 0.025
        grid.append(f'<geom type="box" pos="{g:.4f} 0 0.0003" size="0.0003 {half:.4f} 0.0001" rgba="0.38 0.40 0.43 1"/>')
        grid.append(f'<geom type="box" pos="0 {g:.4f} 0.0003" size="{half:.4f} 0.0003 0.0001" rgba="0.38 0.40 0.43 1"/>')
    pos, look = np.array([0.0, -0.215, 0.375]), np.array([0.0, -0.004, 0.0])
    xml = f"""<mujoco>{LIGHTS}
  <asset>
    <texture type="skybox" builtin="gradient" rgb1="1 1 1" rgb2="0.93 0.94 0.96" width="64" height="384"/>
    {"".join(meshes)}
  </asset>
  <worldbody>
    <light pos="0.2 -0.3 1.0" dir="-0.2 0.3 -1" directional="true" castshadow="true" diffuse="0.5 0.5 0.5"/>
    <geom type="box" pos="0 0 -0.002" size="{half + 0.006:.4f} {half + 0.006:.4f} 0.002" rgba="0.46 0.48 0.51 1"/>
    {"".join(grid)}
    {"".join(geoms)}
    <camera name="c" pos="{fmt3(pos)}" xyaxes="{st.look_xyaxes(pos, look)}" fovy="38"/>
  </worldbody>
</mujoco>"""
    img = render_xml(xml, "c", W, H, scratch)
    return img, (pos, look, 38)


def project(p, cam, W: int, H: int) -> tuple[float, float]:
    pos, look, fovy = cam
    f = np.subtract(look, pos)
    f = f / np.linalg.norm(f)
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(x, f)
    v = np.subtract(p, pos)
    k = (H / 2) / math.tan(math.radians(fovy) / 2)
    return W / 2 + k * (v @ x) / (v @ f), H / 2 - k * (v @ y) / (v @ f)


# ----------------------------------------------------------------------------- the station, in use

# name: (frame chooser, camera position, look-at, fovy, caption), world metres
SHOTS = {
    "nest": ("after_release:plate:5", (0.40, -0.175, 0.27), (0.335, -0.005, 0.0), 37,
             "Step 1: the plate in the nest, between its posts"),
    "saddle": ("after_release:motor:7", (0.385, 0.185, 0.085), (0.300, 0.045, 0.028), 34,
               "Step 3: the NEMA-11 on the saddle, its boss in the bore"),
    "saddle_rack": ("grasp:saddle:0", (0.40, -0.30, 0.06), (0.318, -0.16, 0.025), 40,
                    "Step 2: the fingers close on a saddle in the rack"),
    "ratchet_holster": ("grasp:ratchet:0", (0.34, 0.24, 0.11), (0.215, 0.135, 0.045), 40,
                        "Step 4: the fingers take the ratchet out of its holster"),
    "ratchet_sleeve": ("stroke", (0.44, -0.035, 0.125), (0.30, -0.005, 0.07), 40,
                       "Step 5: the fingers on the sleeve as the bit drives a screw"),
    "screw_comb": ("comb_pick", (0.34, -0.22, 0.06), (0.228, -0.128, 0.03), 32,
                   "Step 5: the magnetic bit takes a screw off the comb"),
}


SHOTS_DFA = {
    "nest": ("after_release:plate:5", (0.40, -0.175, 0.27), (0.335, -0.005, 0.0), 37,
             "Step 1: the changed plate in the nest, between its posts"),
    "clip_rack": ("grasp:clip:0", (0.40, -0.29, 0.085), (0.31, -0.135, 0.03), 36,
                  "Step 3: the fingers close on a clip's tab in the rack"),
}


def run_station(scratch: pathlib.Path, fps: int = 10, design: str = "current"):
    """Run animate_station's plan once, noting the frame of every grasp and release."""
    model_dir = st.fetch_assets()
    m = st.build(model_dir, design)
    key = hashlib.sha1(pathlib.Path(st.__file__).read_bytes()).hexdigest()[:12]
    cache = scratch / f"station_frames_{design}_{key}.pkl"     # redone whenever animate_station.py changes
    if cache.exists():
        frames, events = pickle.loads(cache.read_bytes())
        return m, frames, events
    sim = st.Sim(m, fps)
    events: list[tuple[str, str, int]] = []
    grasp0, release0 = sim.grasp, sim.release

    def grasp(name, width, dur=0.35):
        grasp0(name, width, dur)
        events.append(("grasp", name, len(sim.frames) - 1))

    def release(width, dur=0.3):
        name = sim.held
        release0(width, dur)
        events.append(("release", name, len(sim.frames) - 1))

    sim.grasp, sim.release = grasp, release
    (st.plan_dfa if design == "dfa" else st.plan)(sim)
    frames = [{k: f[k] for k in ("qpos", "mpos", "mquat", "ui")} for f in sim.frames]
    cache.write_bytes(pickle.dumps((frames, events)))
    return m, frames, events


def pick_frame(how: str, m: mujoco.MjModel, frames: list[dict], events: list) -> int:
    if how == "comb_pick":   # the last frame before the first screw leaves the comb
        k0 = m.body_mocapid[m.body("screw0").id]
        p0 = frames[0]["mpos"][k0]
        return next(i for i, f in enumerate(frames) if np.linalg.norm(f["mpos"][k0] - p0) > 5e-4) - 1
    if how == "stroke":      # the end of the first back-swing on the first screw
        return max(i for i, f in enumerate(frames) if f["ui"].get("screw") == [1, 0])
    kind, name, extra = how.split(":")
    if kind == "after_release":
        i = next(i for k, n, i in events if k == "release" and n == name)
        return min(i + int(extra), len(frames) - 1)
    hits = [i for k, n, i in events if k == kind and n == name]
    return hits[int(extra)]


def in_use_renders(scratch: pathlib.Path, W: int, H: int, design: str = "current") -> dict[str, Image.Image]:
    m, frames, events = run_station(scratch, design=design)
    d = mujoco.MjData(m)
    r = mujoco.Renderer(m, H, W)
    out = {}
    for name, (how, pos, look, fovy, _) in SHOTS.items():
        i = pick_frame(how, m, frames, events)
        f = frames[i]
        d.qpos[:] = f["qpos"]
        d.mocap_pos[:] = f["mpos"]
        d.mocap_quat[:] = f["mquat"]
        mujoco.mj_forward(m, d)
        cam = mujoco.MjvCamera()
        cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        v = np.subtract(look, pos)
        cam.distance = float(np.linalg.norm(v))
        v = v / cam.distance
        cam.lookat[:] = look
        cam.azimuth = math.degrees(math.atan2(v[1], v[0]))
        cam.elevation = math.degrees(math.asin(v[2]))
        m.vis.global_.fovy = fovy
        r.update_scene(d, camera=cam)
        out[name] = Image.fromarray(r.render())
        print("in use:", name, "frame", i)
    r.close()
    return out


# ----------------------------------------------------------------------------- sheet


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(st.FONT_B if bold else st.FONT, size)


def chip(dr: ImageDraw.ImageDraw, xy, text: str, f, fill=(255, 255, 255, 225), ink=INK, pad=6):
    x, y = xy
    w = dr.textlength(text, font=f)
    dr.rounded_rectangle((x, y, x + w + 2 * pad, y + f.size + 2 * pad - 2), radius=6, fill=fill)
    dr.text((x + pad, y + pad - 2), text, font=f, fill=ink)


def wrap(dr, text: str, f, width: int) -> list[str]:
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if dr.textlength(t, font=f) > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + [cur]


# bare-render view (azimuth, elevation) for each part, chosen to show its working faces
VIEWS = {"nest": (-60, 46), "saddle": (-120, 22), "saddle_rack": (-35, 40),
         "ratchet_holster": (62, 34), "ratchet_sleeve": (-55, 38), "screw_comb": (-110, 30),
         "clip_rack": (-50, 32)}


BARE_WH, USE_WH = (390, 300), (600, 300)   # the sheet's two images a row, in pixels


def sheet(info: dict, est: dict, bare: dict, use: dict, path: pathlib.Path) -> None:
    W = 1000
    UW, IH = USE_WH
    rowh = IH + 118
    head = 104
    img = Image.new("RGB", (W, head + rowh * len(PARTS) + 62), (255, 255, 255))
    dr = ImageDraw.Draw(img, "RGBA")
    n_parts = sum(p["n"] for p in PARTS.values())
    dr.text((16, 14), TITLE, font=font(30, True), fill=INK)
    tot = [e for e in est.values() if e]
    sub = f"{len(PARTS)} designs, {n_parts} parts. Left: the part, the way up it is used. Right: in use in the MuJoCo simulation."
    dr.text((16, 56), sub, font=font(17), fill=MUTED)
    if len(tot) == len(PARTS):
        g = sum(est[k]["filament_g"] * PARTS[k]["n"] for k in PARTS)
        dr.text((16, 78), f"About {g:.0f} g of PLA in all (PrusaSlicer, 0.4 mm nozzle, 0.2 mm layers, 15 % infill).",
                font=font(17), fill=MUTED)
    y = head
    for name, p in PARTS.items():
        a = info[name]
        img.paste(bare[name], (0, y))
        img.paste(use[name], (W - UW, y))
        sx, sy, sz = a["size_mm"]
        chip(dr, (8, y + 8), f"{sx:g} × {sy:g} × {sz:g} mm", font(16, True))
        if p["n"] > 1:
            chip(dr, (8, y + 40), f"print {p['n']}", font(16, True), fill=(250, 214, 64, 235))
        chip(dr, (W - UW + 8, y + IH - 36), SHOTS[name][4], font(15), fill=(20, 24, 30, 215), ink=(255, 255, 255))
        ty = y + IH + 8
        dr.text((16, ty), p["title"], font=font(21, True), fill=INK)
        tx = 16 + dr.textlength(p["title"], font=font(21, True)) + 14
        e = est.get(name)
        meta = f"{name}.stl · print {p['print'][0].lower() + p['print'][1:]}"
        if e:
            meta += f" · {e['filament_g']:g} g, ~{e['minutes']} min each"
        dr.text((tx, ty + 5), meta, font=font(15), fill=MUTED)
        for k, line in enumerate(wrap(dr, p["does"], font(16), W - 32)):
            dr.text((16, ty + 34 + 21 * k), line, font=font(16), fill=INK)
        dr.line((0, y + rowh - 1, W, y + rowh - 1), fill=(225, 227, 231), width=2)
        y += rowh
    for k, line in enumerate(wrap(dr, NOTE, font(14), W - 32)):
        dr.text((16, y + 12 + 19 * k), line, font=font(14), fill=MUTED)
    img.save(path, optimize=True)
    print("wrote", path, f"{path.stat().st_size / 1e6:.2f} MB")


LAYOUT = {  # mm on the plate, centre (0, 0): the parts (x, y, yaw deg), and where each label goes
    "nest": ([(-62, 8, 0)], (-62, -84)),
    "saddle_rack": ([(38, 64, 0)], (38, 3)),
    "saddle": ([(104, 100, 0), (104, 68, 0), (104, 36, 0)], (104, 15)),
    "ratchet_holster": ([(30, -36, 0)], (30, -70)),
    "ratchet_sleeve": ([(104, -30, 0)], (104, -48)),
    "screw_comb": ([(50, -98, 0)], (50, -117)),
}
LAYOUT_DFA = {"nest": ([(-55, 0, 0)], (-55, -92)), "clip_rack": ([(65, 10, 0)], (65, -45))}


def plate_image(scratch: pathlib.Path, out: pathlib.Path, info: dict, est: dict) -> None:
    W, H = 1000, 660
    img, cam = plate_render(scratch, out, W, H, {k: v[0] for k, v in LAYOUT.items()})
    dr = ImageDraw.Draw(img, "RGBA")
    dr.text((16, 12), f"All {sum(p['n'] for p in PARTS.values())} parts on one {PLATE:.0f} mm plate, "
            "the way up they print", font=font(24, True), fill=INK)
    for name, (_, (x, y)) in LAYOUT.items():
        u, v = project((x / MM, y / MM, 0.0), cam, W, H)
        t = PARTS[name]["title"] + (f" ×{PARTS[name]['n']}" if PARTS[name]["n"] > 1 else "")
        f = font(16, True)
        w = dr.textlength(t, font=f)
        chip(dr, (u - w / 2 - 6, v - 13), t, f, fill=(20, 24, 30, 225), ink=(255, 255, 255))
    if all(est.get(k) for k in PARTS):
        g = sum(est[k]["filament_g"] * PARTS[k]["n"] for k in PARTS)
        mins = sum(est[k]["minutes"] * PARTS[k]["n"] for k in PARTS)
        chip(dr, (16, H - 44), f"About {g:.0f} g of PLA; ~{mins / 60:.1f} h at PrusaSlicer's default speeds "
             "(faster on a Bambu)", font(15))
    path = out / "build_plate.png"
    img.save(path, optimize=True)
    print("wrote", path, f"{path.stat().st_size / 1e6:.2f} MB")


def main() -> None:
    global PARTS, SHOTS, LAYOUT, NOTE, TITLE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--design", choices=("current", "dfa"), default="current",
                    help="current: the cell that screws the motor on; dfa: the cell for the changed plate")
    ap.add_argument("--out", default="", help="default: printed/, or dfa/tooling/ for --design dfa")
    ap.add_argument("--no-sim", action="store_true", help="skip the in-use renders (no station run)")
    a = ap.parse_args()
    if a.design == "dfa":
        PARTS, SHOTS, LAYOUT, NOTE = PARTS_DFA, SHOTS_DFA, LAYOUT_DFA, NOTE_DFA
        TITLE = "Printed tooling for the PiPER cell, changed plate"
    out = pathlib.Path(a.out or (HERE / ("dfa/tooling" if a.design == "dfa" else "printed")))
    scratch = st.CACHE / "tooling"
    scratch.mkdir(parents=True, exist_ok=True)
    info = build_parts(out, scratch)
    est = {name: slice_estimate(out / f"{name}.stl") for name in PARTS}
    for name in PARTS:
        info[name]["prusaslicer"] = est[name]
    (out / "parts.json").write_text(json.dumps(info, indent=1) + "\n")
    bare = {n: bare_render(n, scratch, *BARE_WH, *VIEWS[n]) for n in PARTS}
    if a.no_sim:
        use = {n: Image.new("RGB", USE_WH, (240, 240, 240)) for n in PARTS}
    else:
        use = in_use_renders(scratch, *USE_WH, design=a.design)
    sheet(info, est, bare, use, out / "tooling_sheet.png")
    plate_image(scratch, out, info, est)


if __name__ == "__main__":
    main()
