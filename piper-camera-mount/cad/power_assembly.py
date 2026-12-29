"""Animated assembly: the wrist Pi powered from the powder doser's 12 V brick through its Pololu
D24V22F5, with no soldering (PR 41).

    xvfb-run -a -s "-screen 0 1920x1080x24" python power_assembly.py --stills   # stills and the
                                                                                # visibility table only
    xvfb-run -a -s "-screen 0 1920x1080x24" python power_assembly.py --frames /tmp/frames --report /tmp/rep.json
    python power_assembly.py --assemble /tmp/frames --reports /tmp/rep.json       # MP4 and JSON (ffmpeg)
    xvfb-run -a -s "-screen 0 1920x1080x24" python power_assembly.py --gif --lossy 60   # GIF (gifsicle)

What is real CAD and what is drawn (see power_assets.py for the sources):
    PiPER arm            CAD/PIPER.STEP in this repo, in its folded pose
    AgileX gripper       AgileX's STEP (reference.py)
    camera mount         piper_mount.build(), this branch
    Raspberry Pi 5       Raspberry Pi's official STEP
    D24V22F5             Pololu's STEP
    GST60A12 brick       Mean Well's STEP
    everything else      drawn from published dimensions in power_assets.py

Each step's still is the first frame of its hold. For each step the script measures how much of
the active part can be seen: the pixels of the active part that are not hidden behind a solid part
(ghosted parts, below 50 % opacity, don't count as hiding it), over the pixels it covers when drawn
alone from the same camera. The table goes to exports/power_assembly.json with the USB-C lead's
slack through the J6 sweep.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

import power_assets as pa

HERE = Path(__file__).resolve().parent
RENDERS = HERE.parent / "renders"
EXPORTS = HERE.parent / "exports"
STILLS = RENDERS / "power_assembly_steps"
PHOTO = HERE.parent / "power" / "pololu_d24v22f5_pinout_2026-12-29.jpg"
W, H = 1280, 720
FPS = 20
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"

# wire colours: the 12 V pair, the regulator's three leads, the USB-C lead's two conductors
RED = "#d81e1e"
BLACK = "#202020"
VOUT_C = "#ff9a00"          # the regulator's 5 V lead: any colour that isn't red or black
JACKET = "#2a2a2a"
ARM_C = "#d9dadc"
ARM_DARK = "#8d9096"
FLANGE_C = "#c9cbcf"
TABLE_C = "#e4ddd0"


# --- frames ---------------------------------------------------------------------------------------

def mat(R=None, t=(0.0, 0.0, 0.0)) -> np.ndarray:
    M = np.eye(4)
    if R is not None:
        M[:3, :3] = R
    M[:3, 3] = t
    return M


def rot(axis, deg) -> np.ndarray:
    a = np.asarray(axis, float)
    a = a / np.linalg.norm(a)
    t = math.radians(deg)
    K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    return np.eye(3) + math.sin(t) * K + (1 - math.cos(t)) * K @ K


def about(point, axis, deg) -> np.ndarray:
    p = np.asarray(point, float)
    return mat(t=p) @ mat(rot(axis, deg)) @ mat(t=-p)


def xf(M, pts) -> np.ndarray:
    pts = np.atleast_2d(np.asarray(pts, float))
    return pts @ M[:3, :3].T + M[:3, 3]


def unit(v) -> np.ndarray:
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


# J6, from CAD/PIPER.STEP: the flange's outer face centre and the axis (into the arm)
F = np.array([0.0, 353.4136, -66.6595])
D6 = unit([0.0, -0.072, 0.997])
EX = np.array([1.0, 0.0, 0.0])
EUP = np.cross(D6, EX)                      # (x, up, axis) is right-handed
# the gripper's frame: its J6 face centre (-7.91, 64.98, 1.92) on F, gX -> x, gY -> D6
G0 = np.array([-7.91, 64.98, 1.92])
G2W = mat(np.column_stack([EX, D6, np.cross(EX, D6)])) @ mat(t=-G0)
G2W[:3, 3] += F
# Raspberry Pi's STEP frame -> the gripper's (piper_mount.place_pi: (u, v, w) -> (w + 36, 63.5 - v, u - 40.58))
PI2G = mat(np.array([[0, 0, 1], [0, -1, 0], [1, 0, 0]], float), (36.0, 63.5, 1.92 - 42.5))
# the USB-C plug (power_assets.usb_c_plug: mating axis z, tip at -z) seated in the Pi's socket
PLUG_IN_PI = mat(rot(EX, 90), (11.20, -1.20, 3.016))


def r6(theta: float) -> np.ndarray:
    return about(F, D6, theta)


def cyl(s, phi, r) -> np.ndarray:
    """A point on link 5, from J6's face along the axis (s), round it (phi from +x toward up), out (r)."""
    p = math.radians(phi)
    return F + s * D6 + r * (math.cos(p) * EX + math.sin(p) * EUP)


def cyl_frame(s, phi, r, x_tan=True) -> np.ndarray:
    """Local frame on the cylinder: x tangential (toward larger phi), y radial out, z = -D6."""
    p = math.radians(phi)
    rad = math.cos(p) * EX + math.sin(p) * EUP
    tan = -math.sin(p) * EX + math.cos(p) * EUP
    return mat(np.column_stack([tan, rad, -D6]), cyl(s, phi, r))


# --- where things sit at the wrist ------------------------------------------------------------------

PKG_PHI = 142.0             # the heat-shrunk regulator, on link 5's J6 cylinder (r 28.5, free from s 12 to 50)
PKG_S0 = 27.0               # board face (its z = 0) this far behind J6's face; the package spans s 19..46
WAGO_PHI = {"VIN": 110.0, "GND": 82.0, "VOUT": 54.0}
WAGO_S = 29.3               # centre; 18.6 deep, so s 20..38.6, entries toward J5
TIE_S = (24.0, 41.0)
LEAD_TIE = (24.0, 28.0, 30.6)   # where the USB-C lead is tied to link 5 (s, phi, r)
LEAD_FREE = 160.0           # USB-C lead between that tie and the plug, mm (worked out in slack())
PAIR_J45 = 200.0            # 12 V pair between its last tie on link 3 and its tie on link 5, mm: that
                            # stretch crosses J4 and J5, and power_clearance.py finds it needs up to 15.7 cm


def pkg_frame() -> np.ndarray:
    """Board frame (Pololu's STEP) -> world: board x tangential, y radial (pin edge on the cylinder),
    z toward the flange, so the pins and the socket point back toward J5."""
    return cyl_frame(PKG_S0, PKG_PHI, 28.5 + 1.0) @ mat(t=(-8.89, 0.0, 0.0))


def wago_frame(name: str) -> np.ndarray:
    """WAGO frame -> world: entries (-Y) toward J5, levers (+Z) radially out."""
    p = math.radians(WAGO_PHI[name])
    rad = math.cos(p) * EX + math.sin(p) * EUP
    tan = -math.sin(p) * EX + math.cos(p) * EUP
    return mat(np.column_stack([-tan, -D6, rad]), cyl(WAGO_S, WAGO_PHI[name], 28.5 + 0.6))


WAGO_WAYS = {"VIN": 2, "GND": 3, "VOUT": 2}


def wago_entry(name: str, way: int, frame=None) -> np.ndarray:
    """Centre of a WAGO's conductor entry (the -Y face), as world point; ways count from -X."""
    n = WAGO_WAYS[name]
    x = (way - (n - 1) / 2) * 5.7
    M = wago_frame(name) if frame is None else frame
    return xf(M, [(x, -9.3, 3.6)])[0]


# --- the bench, where it's wired and tested before it goes on the arm ----------------------------

BENCH = np.array([700.0, 150.0, -100.0])        # table height is y = 150


def bench(x, z, h=0.0) -> np.ndarray:
    return BENCH + np.array([x, h, z])


# --- scene ----------------------------------------------------------------------------------------

def rgb(c) -> np.ndarray:
    c = c.lstrip("#")
    return np.array([int(c[i:i + 2], 16) for i in (0, 2, 4)], np.uint8)


def coloured(meshes: list[tuple[pv.PolyData, str]]) -> pv.PolyData:
    out = []
    for m, c in meshes:
        m = pv.PolyData(m.points, m.faces) if isinstance(m, pv.PolyData) else m
        m = m.triangulate() if hasattr(m, "triangulate") else m
        m.cell_data["rgb"] = np.tile(rgb(c), (m.n_cells, 1))
        out.append(m)
    return pv.merge(out) if len(out) > 1 else out[0]


@dataclass
class Item:
    name: str
    actor: object
    multicolour: bool
    colour: str = "#888888"
    alpha: float = 1.0                 # this frame
    M: np.ndarray = field(default_factory=lambda: np.eye(4))


class Scene:
    def __init__(self):
        self.pl = pv.Plotter(off_screen=True, window_size=(W, H), lighting="none")
        self.pl.set_background("white")
        self.pl.add_light(pv.Light(position=(1, 1.4, -0.6), light_type="camera light", intensity=0.85))
        self.pl.add_light(pv.Light(position=(-1, 0.3, 1), light_type="camera light", intensity=0.45))
        self.pl.add_light(pv.Light(light_type="headlight", intensity=0.45))
        self.pl.enable_depth_peeling(number_of_peels=6, occlusion_ratio=0.0)
        self.pl.enable_anti_aliasing("ssaa")
        self.items: dict[str, Item] = {}
        self.shown = False

    def add(self, name, poly, colour=None, smooth=False, specular=0.25, ambient=0.18):
        multi = colour is None
        if multi:
            actor = self.pl.add_mesh(poly, scalars="rgb", rgb=True, smooth_shading=smooth, specular=specular,
                                     show_scalar_bar=False, ambient=ambient)
        else:
            actor = self.pl.add_mesh(poly, color=colour, smooth_shading=smooth, specular=specular, ambient=ambient)
        self.items[name] = Item(name, actor, multi, colour or "#888888")
        return self.items[name]

    def tube(self, name, colour, smooth=True):
        """An actor whose geometry is set every frame (a cable)."""
        poly = pv.Sphere(radius=0.01)
        it = self.add(name, poly, colour, smooth=smooth, specular=0.35)
        it.actor.mapper.ScalarVisibilityOff()
        return it

    def set_tube(self, name, poly):
        self.items[name].actor.mapper.SetInputData(poly)

    def apply(self, state: dict):
        for name, it in self.items.items():
            M, a = state.get(name, (None, 0.0))
            it.alpha = a
            vis = a > 0.01
            it.actor.SetVisibility(vis)
            if not vis:
                continue
            if isinstance(M, pv.PolyData):
                it.actor.mapper.SetInputData(M)
                it.actor.user_matrix = np.eye(4)
            elif M is not None:
                it.actor.user_matrix = M
            it.actor.GetProperty().SetOpacity(min(1.0, a))

    def camera(self, cam: "Cam"):
        c = self.pl.camera
        pos, foc, up = cam.vectors()
        c.position, c.focal_point, c.up = tuple(pos), tuple(foc), tuple(up)
        c.view_angle = cam.fov
        c.clipping_range = (max(1.0, cam.dist * 0.05), cam.dist * 20)

    def render(self) -> np.ndarray:
        if not self.shown:
            self.pl.show(auto_close=False)
            self.shown = True
        self.pl.render()
        return np.asarray(self.pl.screenshot(return_img=True))[:, :, :3].copy()

    def project(self, p) -> tuple[float, float]:
        ren = self.pl.renderer
        ren.SetWorldPoint(float(p[0]), float(p[1]), float(p[2]), 1.0)
        ren.WorldToDisplay()
        x, y, _ = ren.GetDisplayPoint()
        return x, H - y

    def visibility(self, active: list[str]) -> tuple[float, float]:
        """(visible fraction of the active parts, their share of the frame)."""
        saved = {}
        for name, it in self.items.items():
            prop = it.actor.GetProperty()
            saved[name] = (it.actor.GetVisibility(), prop.GetOpacity(), prop.GetColor(), prop.GetLighting(),
                           it.actor.mapper.GetScalarVisibility())
        self.pl.set_background("black")
        try:
            def pass_(occluders: bool) -> int:
                for name, it in self.items.items():
                    prop = it.actor.GetProperty()
                    it.actor.mapper.ScalarVisibilityOff()
                    prop.SetLighting(False)
                    prop.SetOpacity(1.0)
                    if name in active:
                        it.actor.SetVisibility(it.alpha > 0.01)
                        prop.SetColor(1, 1, 1)
                    elif occluders and it.alpha >= 0.5:
                        it.actor.SetVisibility(True)
                        prop.SetColor(0, 0, 0)
                    else:
                        it.actor.SetVisibility(False)
                img = self.render()
                return int((img[:, :, 0] > 127).sum())
            alone = pass_(False)
            seen = pass_(True)
        finally:
            self.pl.set_background("white")
            for name, it in self.items.items():
                vis, op, col, lit, sv = saved[name]
                prop = it.actor.GetProperty()
                it.actor.SetVisibility(vis)
                prop.SetOpacity(op)
                prop.SetColor(col)
                prop.SetLighting(lit)
                it.actor.mapper.SetScalarVisibility(sv)
        return (seen / alone if alone else 0.0), alone / (W * H)


@dataclass
class Cam:
    foc: tuple
    az: float                      # degrees: 0 looks from +z (behind the arm), 90 from +x
    el: float                      # degrees above the horizontal
    dist: float
    up: tuple | None = None        # overrides world up (for views straight down)
    fov: float = 30.0

    def vectors(self):
        a, e = math.radians(self.az), math.radians(self.el)
        d = np.array([math.cos(e) * math.sin(a), math.sin(e), math.cos(e) * math.cos(a)])
        foc = np.asarray(self.foc, float)
        pos = foc + self.dist * d
        up = np.array(self.up, float) if self.up is not None else np.array([0.0, 1.0, 0.0])
        if abs(np.dot(unit(up), d)) > 0.995:
            up = np.array([0.0, 0.0, -1.0])
        return pos, foc, up


def lerp_cam(a: Cam, b: Cam, u: float) -> Cam:
    daz = ((b.az - a.az + 180) % 360) - 180
    up = None
    if a.up is not None or b.up is not None:
        ua = np.array(a.up if a.up is not None else (0, 1, 0), float)
        ub = np.array(b.up if b.up is not None else (0, 1, 0), float)
        up = tuple(unit(ua + (ub - ua) * u + 1e-9))
    dist = math.exp(math.log(a.dist) + (math.log(b.dist) - math.log(a.dist)) * u)
    jump = float(np.linalg.norm(np.asarray(b.foc, float) - np.asarray(a.foc, float)))
    if jump > 0.5 * min(a.dist, b.dist):          # a long move: pull back on the way so both ends stay in view
        dist += 1.1 * jump * math.sin(math.pi * u)
    return Cam(tuple(np.asarray(a.foc) + (np.asarray(b.foc) - np.asarray(a.foc)) * u), a.az + daz * u,
               a.el + (b.el - a.el) * u, dist, up, a.fov + (b.fov - a.fov) * u)


def ease(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def seg(u: float, a: float, b: float) -> float:
    """Progress of a sub-motion that runs from a to b of the step's motion time."""
    return ease((u - a) / (b - a)) if b > a else float(u >= a)


# --- meshes ---------------------------------------------------------------------------------------

def _hex(c) -> str:
    return c if isinstance(c, str) else "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in c)


def _cache(name: str, build) -> pv.PolyData:
    path = pa.CACHE / f"{name}.vtp"
    if path.exists():
        return pv.read(path)
    poly = build()
    path.parent.mkdir(parents=True, exist_ok=True)
    poly.save(path)
    return poly


def _decimate(m: pv.PolyData, target: int) -> pv.PolyData:
    m = m.clean(polys_to_lines=False, lines_to_points=False)
    m = m.extract_cells_by_type(pv.CellType.TRIANGLE).extract_surface(algorithm=None).triangulate()
    if m.n_cells <= target:
        return m
    return m.decimate(1.0 - target / m.n_cells)


def pi_mesh() -> pv.PolyData:
    """Raspberry Pi's STEP, decimated to about 150k triangles (its 1.15M are mostly fine detail on the
    connectors), plus the Active Cooler (power_assets.active_cooler), in the Pi's frame."""
    def build():
        groups = pa.pi5()
        parts = [(_decimate(m, 60000 if m.n_cells > 400000 else 15000), "#" + k) for k, m in groups.items()]
        for k, wp in pa.active_cooler().items():
            parts.append((pa.mesh(wp, 0.1), {"heatsink": "#c8ccd0", "fan_frame": "#1a1a1a", "fan": "#2a2a2a"}[k]))
        return coloured(parts)
    return _cache("pi5_animation", build)


def mount_mesh() -> pv.PolyData:
    def build():
        from piper_mount import ASSEMBLY, COLORS, Params, build as build_mount
        parts = build_mount(Params())
        return coloured([(pa.mesh(parts[n], 0.1), _hex(COLORS[n])) for n in ASSEMBLY if n != "pi5"])
    return _cache("mount_animation", build)


def gripper_mesh() -> pv.PolyData:
    def build():
        import reference
        alu, dark, pad = "#c7c9cf", "#333338", "#59595e"
        out = []
        for i, s in enumerate(reference.gripper_solids()):
            out.append((pa.mesh(s, 0.15), pad if i in (6, 10) else (dark if i in (1, 5, 8, 9, 12) else alu)))
        return coloured(out)
    return _cache("gripper_animation", build)


def d24_mesh() -> pv.PolyData:
    return coloured([(m, "#" + k) for k, m in pa.d24v22f5().items()])


def brick_mesh() -> pv.PolyData:
    return coloured([(m, "#" + k) for k, m in pa.meanwell().items()])


def wp_mesh(parts: dict, colours: dict, tol=0.05) -> pv.PolyData:
    return coloured([(pa.mesh(wp, tol), colours[k]) for k, wp in parts.items() if wp is not None])


# the brick: Mean Well's STEP frame has its DC cord leaving at (142.8, 65.3, 18.4) along +x and the
# C14 inlet in the x = -42.5 end; it lies on the table, cord toward the arm
BRICK_CORD = np.array([142.8, 65.31, 18.44])
BRICK_C14 = np.array([-42.5, 71.4, 18.6])


def brick_frame(at, heading_deg: float) -> np.ndarray:
    """Brick STEP frame -> world, its bottom (z = 2.5) on the table at `at`, the cord toward heading
    (degrees about +y from +x)."""
    h = math.radians(heading_deg)
    wx = np.array([math.cos(h), 0.0, -math.sin(h)])
    wz = np.array([0.0, 1.0, 0.0])
    wy = np.cross(wz, wx)
    return mat(np.column_stack([wx, wy, wz]), np.asarray(at, float)) @ mat(t=(-20.4, -72.6, -2.5))


# --- cables ---------------------------------------------------------------------------------------

def spline(points, n: int | None = None) -> np.ndarray:
    pts = np.asarray(points, float)
    keep = [0] + [i for i in range(1, len(pts)) if np.linalg.norm(pts[i] - pts[i - 1]) > 1e-6]
    pts = pts[keep]
    if len(pts) == 2:
        return np.linspace(pts[0], pts[1], n or 12)
    if n is None:
        L = float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum())
        n = int(min(500, max(24, L / 1.5)))
    return np.asarray(pv.Spline(pts, n).points)


def length(points) -> float:
    return float(np.linalg.norm(np.diff(np.asarray(points, float), axis=0), axis=1).sum())


def tube(pts, radius: float, sides: int = 12) -> pv.PolyData:
    return pv.lines_from_points(np.asarray(pts, float)).tube(radius=radius, n_sides=sides, capping=True)


def wire(points, radius: float) -> pv.PolyData:
    return tube(spline(points), radius)


def frames_along(p: np.ndarray):
    t = np.gradient(p, axis=0)
    t /= np.linalg.norm(t, axis=1)[:, None] + 1e-12
    ref = np.array([0.0, 1.0, 0.0]) if abs(t[0][1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    n = [unit(np.cross(t[0], ref))]
    for i in range(1, len(p)):
        v = n[-1] - np.dot(n[-1], t[i]) * t[i]
        n.append(unit(v) if np.linalg.norm(v) > 1e-9 else n[-1])
    n = np.array(n)
    return t, n, np.cross(t, n)


def twisted(points, r_wire: float = 0.85, pitch: float = 28.0, n: int | None = None):
    """The 3 m red/black lead, twisted: two tubes round a common path."""
    p = spline(points, n)
    t, nn, b = frames_along(p)
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])
    a = 2 * math.pi * s / pitch
    off = (r_wire * 1.02) * (np.cos(a)[:, None] * nn + np.sin(a)[:, None] * b)
    return tube(p + off, r_wire, 10), tube(p - off, r_wire, 10)


def ring(centre, axis, radius: float, thick: float = 0.7) -> pv.PolyData:
    """A zip tie round a cable or a bundle."""
    axis = unit(axis)
    ref = np.array([0.0, 1.0, 0.0]) if abs(axis[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = unit(np.cross(axis, ref))
    v = np.cross(axis, u)
    a = np.linspace(0, 2 * math.pi, 40)
    pts = np.asarray(centre)[None] + radius * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v)
    return tube(pts, thick, 8)


def cyl_pts(rows) -> np.ndarray:
    return np.array([cyl(*r) for r in rows])


def cyl_coords(p) -> tuple[float, float, float]:
    q = np.asarray(p, float) - F
    s = float(q @ D6)
    x, y = float(q @ EX), float(q @ EUP)
    return s, math.degrees(math.atan2(y, x)), math.hypot(x, y)


# --- the USB-C lead's free loop at J6 ---------------------------------------------------------------

def plug_pose(theta: float, out: float = 0.0) -> np.ndarray:
    """The C plug in the Pi's socket at J6 = theta, pulled `out` mm back along its cable."""
    return r6(theta) @ G2W @ PI2G @ PLUG_IN_PI @ mat(t=(0, 0, out))


def loop_points(theta: float, a: float, plug_M=None) -> np.ndarray:
    """From the tie on link 5 to the plug: round the axis from the tie's angle to the plug's, bulged out by
    `a` mm radially (and 0.5 a toward the flange)."""
    M = plug_pose(theta) if plug_M is None else plug_M
    P = xf(M, [(0, 0, 20.0)])[0]
    Pd = unit(M[:3, 2])
    sT, phT, rT = LEAD_TIE
    sP, phP, rP = cyl_coords(P + 9 * Pd)
    dph = ((phP - phT + 180) % 360) - 180
    rows = []
    for f in np.linspace(0, 1, 9):
        g = f * f * (3 - 2 * f)
        bul = math.sin(math.pi * f)
        rows.append((max(4.0, sT + (sP - sT) * f - 0.5 * a * bul - 4 * bul), phT + dph * g, rT + (rP - rT) * g + a * bul))
    pts = [cyl(*LEAD_TIE) + 6 * D6] + [cyl(*r) for r in rows] + [P + 3 * Pd, P]
    return np.array(pts)


def loop_for(theta: float, plug_M=None) -> tuple[np.ndarray, float, bool]:
    """The loop with LEAD_FREE mm of cable, its bulge, and whether it's slack."""
    def L(a):
        return length(spline(loop_points(theta, a, plug_M), 220))
    if L(0.0) >= LEAD_FREE:
        return spline(loop_points(theta, 0.0, plug_M), 220), 0.0, False
    lo, hi = 0.0, 60.0
    if L(hi) < LEAD_FREE:
        return spline(loop_points(theta, hi, plug_M), 220), hi, True
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if L(mid) < LEAD_FREE else (lo, mid)
    return spline(loop_points(theta, lo, plug_M), 220), lo, True


def slack() -> dict:
    """The shortest the free loop can be at each J6 angle (bulge 0), and what that leaves at the ends of
    travel with LEAD_FREE of cable."""
    rows = []
    for th in range(-120, 121, 10):
        need = length(spline(loop_points(float(th), 0.0), 220))
        rows.append({"j6_deg": th, "shortest_mm": round(need, 1)})
    worst = max(r["shortest_mm"] for r in rows)
    return {"tie_on_link5": {"s_mm": LEAD_TIE[0], "phi_deg": LEAD_TIE[1], "r_mm": LEAD_TIE[2]},
            "free_length_mm": LEAD_FREE, "shortest_needed_mm": worst,
            "spare_at_worst_mm": round(LEAD_FREE - worst, 1), "by_angle": rows}


# --- the parts in the scene ------------------------------------------------------------------------

def B(x, h, z) -> np.ndarray:
    """Bench coordinates: x to the right, h up from the table, z toward the viewer."""
    return BENCH + np.array([x, h, z], float)


def frame(xd, yd, zd, origin) -> np.ndarray:
    return mat(np.column_stack([unit(xd), unit(yd), unit(zd)]), origin)


# poses on the bench (see the module notes in the README section for the layout)
BOARD_BENCH = frame((1, 0, 0), (0, 0, -1), (0, 1, 0), B(-8.89, 45.0, -20.0))
BOARD_TOP = frame((1, 0, 0), (0, 0, -1), (0, 1, 0), B(-8.89, 60.0, 8.89))        # held up, for the pin step
WAGO_BENCH = {n: frame((-1, 0, 0), (0, 0, 1), (0, 1, 0), B(x, 0.0, 30.0))
              for n, x in (("VIN", -24.0), ("GND", 0.0), ("VOUT", 24.0))}
BREAKOUT_BENCH = frame((0, 0, 1), (1, 0, 0), (0, 1, 0), B(120.0, 0.0, -40.0))
PLUG_IN_BREAKOUT = BREAKOUT_BENCH @ frame((1, 0, 0), (0, 0, 1), (0, -1, 0), (0, -9.0, 3.2))
METER_BENCH = frame((0, 0, 1), (1, 0, 0), (0, 1, 0), B(245.0, 0.0, -45.0))
JACK_BENCH = frame((0, 0, 1), (0, 1, 0), (-1, 0, 0), B(-150.0, 6.0, -60.0))
JACK_BASE = frame((0, 0, -1), (0, 1, 0), (1, 0, 0), (118.0, 156.0, 95.0))
BRICK_BENCH = brick_frame(B(-330.0, 0.0, -150.0), -28.0)
BRICK_BASE = brick_frame((300.0, 150.0, 170.0), 180.0 + 10.0)
STRIP_AT = frame((1, 0, 0), (0, 0, -1), (0, 1, 0), (420.0, 150.0, 330.0))


def plug_in_jack(J) -> np.ndarray:
    """The brick's barrel plug seated in a jack frame (both mating axes z; the plug's barrel at -z)."""
    return J


def wp_colours(d: dict, cols: dict, tol=0.05) -> pv.PolyData:
    return coloured([(pa.mesh(wp, tol), cols[k]) for k, wp in d.items() if wp is not None])


def shrink_tube() -> pv.PolyData:
    """1 in clear heat shrink, shrunk: round the board's 17.8 mm square, then necked onto the socket."""
    import cadquery as cq
    outer = (cq.Workplane("XY").workplane(offset=-19.0).center(8.89, 2.6).rect(11.0, 7.5)
             .workplane(offset=12.0).center(0, 6.29).rect(19.8, 19.8).loft()
             .faces(">Z").workplane().rect(19.8, 19.8).extrude(15.0))
    outer = outer.edges("|Z").fillet(2.0)
    inner = (cq.Workplane("XY").workplane(offset=-20.0).center(8.89, 2.6).rect(9.6, 6.1)
             .workplane(offset=12.0).center(0, 6.29).rect(18.4, 18.4).loft()
             .faces(">Z").workplane().rect(18.4, 18.4).extrude(17.0))
    return pa.mesh(outer.cut(inner), 0.1)


def build_scene() -> tuple[Scene, dict]:
    sc = Scene()
    arm = pa.arm_components()
    cols = {"c1": "#e3e4e6", "c2": "#cfd1d5", "c3": "#e3e4e6", "c4": "#e3e4e6", "c5": "#cfd1d5"}
    sc.add("table", pv.Plane(center=(300, 149.6, 0), direction=(0, 1, 0), i_size=1700, j_size=1500), TABLE_C,
           specular=0.0, ambient=0.55)
    sc.add("arm", coloured([(arm[k], c) for k, c in cols.items()]))
    sc.add("link5", coloured([(arm["c6"], "#d6d7da"), (arm["c7"], "#3a3a3a")]))
    sc.add("flange", arm["c8"], "#bfc2c7")
    sc.add("gripper", gripper_mesh())
    sc.add("mount", mount_mesh())
    sc.add("pi", pi_mesh())
    plug_cols = {"shell": "#c9c9c9", "insulator": "#1d1d1d", "overmould": "#2d2d33"}
    sc.add("plug_old", wp_colours(pa.usb_c_plug(), {**plug_cols, "overmould": "#4b4b57"}))
    sc.add("plug_new", wp_colours(pa.usb_c_plug(), plug_cols))
    sc.add("board", d24_mesh())
    sc.add("header", wp_colours(pa.header_5(), {"spacer": "#151515", "pins": "#d7b44a"}))
    sc.add("socket", pa.mesh(pa.crimp_housing_3()), "#141414")
    wago_cols = {"housing": "#dfe7ec", "levers": "#f28a1c", "clamp": "#9a9a9a"}
    for n, ways in WAGO_WAYS.items():
        sc.add(f"wago_{n}", wp_colours(pa.wago(ways, 0.0), wago_cols))
        sc.add(f"wago_{n}_open", wp_colours(pa.wago(ways, 1.0), wago_cols))
    sc.add("shrink", shrink_tube(), "#9fc6dc", specular=0.6)
    sc.add("jack", wp_colours(pa.jack_terminal(), {"body": "#1b1b1b", "pin": "#c9c9c9", "terminal": "#2f9e55",
                                                     "screws": "#d0d0d0"}))
    sc.add("dc_plug", wp_colours(pa.barrel_plug(), {"barrel": "#c9c9c9", "overmould": "#1d1d1d"}))
    sc.add("brick", brick_mesh())
    sc.add("strip", wp_colours(pa.power_strip(), {"case": "#f4f4f4", "sockets": "#cdcdcd"}))
    sc.add("mains_plug", pa.mesh(pa.rbox(36, 22, 30, 4, (0, 0, 15))), "#1d1d1d")
    sc.add("breakout", wp_colours(pa.usb_c_test_socket(), {"pcb": "#1d5fa8", "receptacle": "#c9c9c9",
                                                            "pins": "#d7b44a"}))
    sc.add("meter", wp_colours(pa.multimeter(), {"case": "#f0c419", "lcd": "#b9c9b0", "dial": "#1d1d1d",
                                                  "jacks": "#3a3a3a"}))
    sc.add("probe_r", wp_colours(pa.probe(), {"tip": "#c9c9c9", "body": "#c81e1e"}))
    sc.add("probe_b", wp_colours(pa.probe(), {"tip": "#c9c9c9", "body": "#1d1d1d"}))
    for name, c in (("cable_old", "#4b4b57"), ("lead_usb", JACKET), ("usb_red", RED), ("usb_black", BLACK),
                    ("lead_vin", RED), ("lead_gnd", BLACK), ("lead_vout", VOUT_C), ("pair_red", RED),
                    ("pair_black", BLACK), ("dc_cord", "#1d1d1d"), ("mains", "#1d1d1d"), ("ties", "#151515"),
                    ("probe_lead_r", "#c81e1e"), ("probe_lead_b", "#1d1d1d"), ("cut_mark", "#00a0ff")):
        sc.tube(name, c)
    return sc, arm


# --- paths -----------------------------------------------------------------------------------------

ROUTE_ROUGH = [(44, 175, 30), (44, 215, 25), (44, 245, 15), (50, 268, 30), (62, 282, 90), (62, 292, 170),
               (56, 300, 240), (50, 312, 290), (44, 330, 305), (44, 350, 270), (44, 356, 200), (42, 360, 130),
               (36, 368, 80), (26, 378, 40), (12, 384, 8)]
ROUTE_TIES = (1, 4, 7, 10, 12, 14)          # zip ties on the arm, at these route points


def snap_route(arm) -> np.ndarray:
    allm = pv.merge([arm[k] for k in ("c1", "c2", "c3", "c4", "c5", "c6")]).compute_normals(
        cell_normals=True, point_normals=False, auto_orient_normals=False)
    out = []
    for p in ROUTE_ROUGH:
        cid, cp = allm.find_closest_cell(np.asarray(p, float), return_closest_point=True)
        out.append(cp + 2.3 * unit(allm.cell_data["Normals"][cid]))
    return np.array(out)


class Paths:
    """Every cable's path in each place it goes."""

    def __init__(self, arm):
        self.route = snap_route(arm)
        # on the bench: socket exits, WAGO entries
        self.sock_bench = {k: xf(BOARD_BENCH, [(x, 1.27, -17.0)])[0] for k, x in
                           (("VIN", 6.35), ("GND", 8.89), ("VOUT", 11.43))}
        self.sock_wrist = {k: xf(pkg_frame(), [(x, 1.27, -17.0)])[0] for k, x in
                           (("VIN", 6.35), ("GND", 8.89), ("VOUT", 11.43))}

    # entries -------------------------------------------------------------------------------------
    @staticmethod
    def bench_entry(name: str, way: int):
        """(entry point, inward direction) of a WAGO on the bench."""
        n = WAGO_WAYS[name]
        M = WAGO_BENCH[name]
        x = (way - (n - 1) / 2) * 5.7
        return xf(M, [(x, -9.3, 3.6)])[0], unit(M[:3, 1])

    @staticmethod
    def wrist_entry(name: str, way: int):
        M = wago_frame(name)
        return wago_entry(name, way, M), unit(M[:3, 1])

    def into(self, pts, entry, depth=6.0, approach=10.0):
        e, d = entry
        return list(pts) + [e - approach * d, e, e + depth * d]

    # the regulator's three leads ----------------------------------------------------------------------
    def leads_bench(self, drop: float = 0.0) -> dict:
        out = {}
        # bench ways: VIN lead -> VIN way 0 (right), GND lead -> GND way 1, VOUT lead -> VOUT way 1 (left)
        for k, (w, way) in {"VIN": ("VIN", 0), "GND": ("GND", 1), "VOUT": ("VOUT", 1)}.items():
            s = self.sock_bench[k] + np.array([0, -drop, 0])
            e = self.bench_entry(w, way)
            out[k] = self.into([s + np.array([0, 3, 0]), s, s + np.array([0, -10, 2]),
                                (s + e[0]) / 2 + np.array([0, -12, 0])], e)
        return out

    def leads_dangling(self, drop: float = 0.0) -> dict:
        out = {}
        for i, k in enumerate(("VIN", "GND", "VOUT")):
            s = self.sock_bench[k] + np.array([0, -drop, 0])
            out[k] = [s + np.array([0, 3, 0]), s, s + np.array([0, -12, 4]), s + np.array([(i - 1) * 9, -24, 26]),
                      s + np.array([(i - 1) * 16, -26, 60])]
        return out

    def leads_wrist(self) -> dict:
        out = {}
        for k, (w, way) in {"VIN": ("VIN", 0), "GND": ("GND", 0), "VOUT": ("VOUT", 0)}.items():
            s = self.sock_wrist[k]
            e = self.wrist_entry(w, way)
            s_s, s_ph, s_r = cyl_coords(s)
            e_s, e_ph, e_r = cyl_coords(e[0])
            mid = [cyl(52, s_ph - 4, 31.5), cyl(57, (s_ph + e_ph) / 2, 32.5), cyl(52, e_ph + 3, 33.5)]
            out[k] = self.into([s + 3 * (-D6), s] + mid, e, approach=8.0)
        return out

    # the USB-C lead -----------------------------------------------------------------------------------
    def usb_bench(self, plug_M):
        """(jacket, red, black) paths on the bench, from the plug in plug_M."""
        P = xf(plug_M, [(0, 0, 20.0)])[0]
        Pd = unit(plug_M[:3, 2])
        cut = B(52.0, 3.0, 2.0)
        jacket = [P, P + 12 * Pd, B(80, 3, -10), B(64, 3, -2), cut]
        red = self.into([cut, B(40, 3.2, 6)], self.bench_entry("VOUT", 0))
        black = self.into([cut, B(30, 3.2, 4), B(12, 3.4, 8)], self.bench_entry("GND", 0))
        return jacket, red, black

    def usb_cut(self, plug_M, split: float):
        """The lead before it's wired: straight off the plug, the cut end with its two conductors out."""
        P = xf(plug_M, [(0, 0, 20.0)])[0]
        Pd = unit(plug_M[:3, 2])
        cut = P + 150 * Pd
        side = unit(np.cross(Pd, (0, 1, 0)))
        jacket = [P, P + 70 * Pd + 8 * side, cut]
        red = [cut, cut + 6 * Pd + split * 4 * side, cut + 14 * Pd + split * 7 * side]
        black = [cut, cut + 6 * Pd - split * 4 * side, cut + 14 * Pd - split * 7 * side]
        return jacket, red, black

    def usb_wrist(self, theta: float, plug_M=None):
        loop, bulge, ok = loop_for(theta, plug_M)
        cut = cyl(50, 66, 33.0)
        attached = [cut, cyl(46, 40, 31.5), cyl(36, 30, 30.8)]
        jacket = np.vstack([spline(attached, 30), loop])
        red = self.into([cut, cyl(53, 60, 33.0), cyl(48, 49, 33.0)], self.wrist_entry("VOUT", 1), approach=8)
        black = self.into([cut, cyl(54, 70, 33.5), cyl(48, 72, 33.5)], self.wrist_entry("GND", 2), approach=8)
        return jacket, red, black, bulge, ok

    # the 12 V pair: a twisted run plus the ends that go into the jack's terminals and the WAGOs ------
    @staticmethod
    def jack_ends(J):
        tp, tn = xf(J, [(2.5, -1.0, -30.0), (-2.5, -1.0, -30.0)])
        jd = unit(-J[:3, 2])
        return [tp - 6 * jd, tp, tp + 12 * jd], [tn - 6 * jd, tn, tn + 12 * jd], (tp + tn) / 2 + 26 * jd

    def pair_bench(self):
        c = B(-115, 3.2, -20)
        coil = [c + np.array([(44 - 4.0 * t / (2 * math.pi)) * math.cos(t), 0.0,
                              (44 - 4.0 * t / (2 * math.pi)) * math.sin(t)])
                for t in np.linspace(0, 2 * math.pi * 3.5, 140)]
        rj, bj, start = self.jack_ends(JACK_BENCH)
        common = [start] + coil + [B(-62, 2.6, 2), B(-46, 2.6, 6)]
        red = self.into([common[-1], B(-36, 3.0, 8)], self.bench_entry("VIN", 1), approach=9)
        black = self.into([common[-1], B(-20, 3.0, 12), B(-9, 3.2, 10)], self.bench_entry("GND", 2), approach=9)
        return common, rj + [start], red, bj + [start], black

    def pair_arm(self):
        rj, bj, start = self.jack_ends(JACK_BASE)
        r = list(self.route)
        common = [start, np.array([80.0, 153.0, 70.0]), np.array([58.0, 156.0, 52.0])] + r[:13] \
            + self.j45_loop() + r[14:] + [cyl(72, 90, 31.5), cyl(60, 95, 31.0)]
        red = self.into([common[-1], cyl(52, 103, 33.5)], self.wrist_entry("VIN", 1), approach=8)
        black = self.into([common[-1], cyl(52, 86, 33.5)], self.wrist_entry("GND", 1), approach=8)
        return common, rj + [start], red, bj + [start], black

    def j45_loop(self, target: float = PAIR_J45) -> list:
        """In place of route point 13: a loop between the last tie on link 3 (route point 12) and the tie on
        link 5 (14), bulging away from the arm, so the pair between those ties is `target` long."""
        r = self.route
        a, b = r[11:13], r[14:16]
        A, Bp = r[12], r[14]
        mid = 0.5 * (A + Bp)
        ch = unit(Bp - A)
        out = mid - (F + ((mid - F) @ D6) * D6)
        out = unit(out - (out @ ch) * ch)
        side = unit(np.cross(ch, out))

        def pts(h):
            return [A + 0.22 * (Bp - A) + 0.55 * h * out + 0.12 * h * side,
                    mid + h * out + 0.18 * h * side,
                    A + 0.78 * (Bp - A) + 0.55 * h * out + 0.12 * h * side]

        def between(h):
            c = spline(list(a) + pts(h) + list(b), 800)
            ia = int(np.argmin(np.linalg.norm(c - A, axis=1)))
            ib = int(np.argmin(np.linalg.norm(c - Bp, axis=1)))
            return length(c[ia:ib + 1])

        lo, hi = 0.0, 150.0
        for _ in range(30):
            h = 0.5 * (lo + hi)
            lo, hi = (h, hi) if between(h) < target else (lo, h)
        return pts(0.5 * (lo + hi))

    @staticmethod
    def pair_tubes(common, r_start, r_end, b_start, b_end, r_wire=0.85):
        tr, tb = twisted(common, r_wire)
        return (pv.merge([tr, wire(r_start, r_wire), wire(r_end, r_wire)]),
                pv.merge([tb, wire(b_start, r_wire), wire(b_end, r_wire)]))

    # the brick's cords ------------------------------------------------------------------------------
    @staticmethod
    def dc_cord(brick_M, jack_M):
        a = xf(brick_M, [BRICK_CORD])[0]
        ad = unit(brick_M[:3, 0])
        plug = plug_in_jack(jack_M)
        b = xf(plug, [(0, 0, 26.0)])[0]
        bd = unit(plug[:3, 2])
        mid = (a + b) / 2
        mid[1] = 150 + 4.0
        return [a, a + 25 * ad, mid + np.array([0, 0, 40]), b + 30 * bd, b]

    @staticmethod
    def mains(brick_M, plug_at):
        a = xf(brick_M, [BRICK_C14])[0]
        ad = -unit(brick_M[:3, 0])
        b = np.asarray(plug_at, float)
        mid = (a + b) / 2
        mid[1] = 150 + 4.0
        return [a + 16 * ad, a + 40 * ad, mid, b + np.array([0, 20, 0]), b + np.array([0, 8, 0])]


# --- steps -----------------------------------------------------------------------------------------

I4 = np.eye(4)
STRIP_BENCH = frame((1, 0, 0), (0, 0, -1), (0, 1, 0), B(-520.0, 0.0, -330.0))
SOCKET_IN_STRIP = (30.0, 0.0, 41.2)


@dataclass
class Label:
    text: str
    at: object                 # 3D anchor, or None for a free caption
    xy: tuple                  # top-left of the box, as fractions of the frame
    bg: str = "#ffffff"
    fg: str = "#111111"
    size: int = 36


@dataclass
class Step:
    title: str
    sub: str
    move: float
    hold: float
    cam: Cam
    active: tuple
    fn: object
    extra: object = None
    reset: bool = False        # start from the initial state rather than the previous step's end
    measure: float = 1.0       # where in the motion the still and the visibility are taken (1 = hold)
    cam_by: float = 1.0        # the camera move ends this far into the motion


class Director:
    def __init__(self, sc: Scene, arm):
        self.sc = sc
        self.p = Paths(arm)
        self.old_cable = [None]
        self.steps = make_steps()
        self.starts = []
        st = self.initial()
        for s in self.steps:
            if s.reset:
                st = self.initial()
            self.starts.append(dict(st))
            st = dict(st)
            s.fn(self, st, 1.0)
            self.ends_last = st

    # building blocks ------------------------------------------------------------------------------
    def initial(self) -> dict:
        st = {k: (None, 0.0) for k in self.sc.items}
        st["table"] = (I4, 1.0)
        st["arm"] = (I4, 1.0)
        st["link5"] = (I4, 1.0)
        self.j6(st, 0.0)
        st["plug_old"] = (plug_pose(0.0), 1.0)
        st["cable_old"] = (wire(self.old_cable_pts(plug_pose(0.0)), 2.2), 1.0)
        return st

    def old_cable_pts(self, M):
        P = xf(M, [(0, 0, 20.0)])[0]
        d = unit(M[:3, 2])
        r = self.p.route
        return [P, P + 14 * d, cyl(48, 50, 44), cyl(70, 80, 33)] + [r[-1], r[-2], r[-3], r[-4], r[-5]]

    @staticmethod
    def j6(st, theta):
        J = r6(theta)
        st["flange"] = (J, 1.0)
        st["gripper"] = (J @ G2W, 1.0)
        st["mount"] = (J @ G2W, 1.0)
        st["pi"] = (J @ G2W @ PI2G, 1.0)

    @staticmethod
    def ghost(st, names, a):
        for n in names:
            M, _ = st[n]
            st[n] = (M, a)

    def bench_package(self, st, a=1.0, board=None, drop=0.0, shrink=False):
        Mb = BOARD_BENCH if board is None else board
        st["board"] = (Mb, a)
        st["header"] = (Mb, a)
        st["socket"] = (Mb @ mat(t=(0, 0, -drop)), a)
        if shrink:
            st["shrink"] = (Mb, 0.55 * a)

    def wrist_package(self, st, a=1.0):
        M = pkg_frame()
        for n in ("board", "header", "socket"):
            st[n] = (M, a)
        st["shrink"] = (M, 0.55 * a)

    def wagos(self, st, where: str, a=1.0, open_=False):
        for n in WAGO_WAYS:
            M = WAGO_BENCH[n] if where == "bench" else wago_frame(n)
            st[f"wago_{n}"] = (M, 0.0 if open_ else a)
            st[f"wago_{n}_open"] = (M, a if open_ else 0.0)

    def leads(self, st, paths: dict, a=1.0):
        for k, name in (("VIN", "lead_vin"), ("GND", "lead_gnd"), ("VOUT", "lead_vout")):
            st[name] = (wire(paths[k], 0.75), a)

    def usb(self, st, jacket, red, black, a=1.0):
        st["lead_usb"] = (tube(spline(jacket) if len(jacket) < 60 else jacket, 2.0), a)
        st["usb_red"] = (wire(red, 0.6), a)
        st["usb_black"] = (wire(black, 0.6), a)

    def pair(self, st, parts, a=1.0, upto: float = 1.0):
        common, rs, re, bs, be = parts
        if upto < 1.0:
            pts = spline(common, 400)
            k = max(2, int(len(pts) * upto))
            red, black = twisted(pts[-k:], 0.85, n=k)        # grows from the wrist end back to the base
            st["pair_red"] = (pv.merge([red, wire(re, 0.85)]), a)
            st["pair_black"] = (pv.merge([black, wire(be, 0.85)]), a)
            return
        r, b = Paths.pair_tubes(common, rs, re, bs, be)
        st["pair_red"] = (r, a)
        st["pair_black"] = (b, a)

    def supply(self, st, where: str, a=1.0, plugged_dc=True, mains_in=1.0):
        brick, jack, strip = ((BRICK_BENCH, JACK_BENCH, STRIP_BENCH) if where == "bench"
                              else (BRICK_BASE, JACK_BASE, STRIP_AT))
        st["brick"] = (brick, a)
        st["jack"] = (jack, a)
        st["strip"] = (strip, a)
        if plugged_dc:
            st["dc_plug"] = (plug_in_jack(jack), a)
        else:
            st["dc_plug"] = (plug_in_jack(jack) @ mat(t=(0, 0, 40.0)), a)
        st["dc_cord"] = (wire(Paths.dc_cord(brick, jack @ mat(t=(0, 0, 0 if plugged_dc else 40.0))), 1.9), a)
        sock = xf(strip, [SOCKET_IN_STRIP])[0]
        at = sock + np.array([0, 60.0 * (1 - mains_in), -0.0]) + np.array([0, 0, 0])
        st["mains_plug"] = (mat(t=at), a)
        st["mains"] = (wire(Paths.mains(brick, at + np.array([0, 30.0, 0])), 2.4), a)

    def ties_wrist(self):
        rings = []
        for s in TIE_S:
            rows = []
            for ph in np.linspace(-180, 180, 145):
                r = 28.5 + 0.9
                if abs(((ph - PKG_PHI + 180) % 360) - 180) < 19 and s < 46:
                    r = 49.2
                for n, wph in WAGO_PHI.items():
                    half = 13.0 if WAGO_WAYS[n] == 2 else 18.5
                    if abs(((ph - wph + 180) % 360) - 180) < half and s < 38.6:
                        r = max(r, 38.4)
                if abs(((ph - LEAD_TIE[1] + 180) % 360) - 180) < 6 and abs(s - LEAD_TIE[0]) < 3:
                    r = max(r, 33.2)
                rows.append((s, ph, r))
            pts = cyl_pts(rows)
            rings.append(tube(spline(pts, 300), 0.8, 8))
        return pv.merge(rings)

    def ties_arm(self):
        r = self.p.route
        out = []
        for i in ROUTE_TIES:
            d = unit(r[min(i + 1, len(r) - 1)] - r[max(i - 1, 0)])
            out.append(ring(r[i], d, 2.6, 0.7))
        return pv.merge(out)

    def installed(self, st, theta=0.0, plug_in=True):
        """Everything as it ends up."""
        self.j6(st, theta)
        st["plug_old"] = (None, 0.0)
        st["cable_old"] = (None, 0.0)
        plug_M = plug_pose(theta, 0.0 if plug_in else 45.0)
        st["plug_new"] = (plug_M, 1.0)
        jacket, red, black, _, _ = self.p.usb_wrist(theta, plug_M)
        self.usb(st, jacket, red, black)
        self.wrist_package(st)
        self.wagos(st, "wrist")
        self.leads(st, self.p.leads_wrist())
        self.pair(st, self.p.pair_arm())
        self.supply(st, "base")
        st["ties"] = (pv.merge([self.ties_wrist(), self.ties_arm()]), 1.0)
        for n in ("breakout", "meter", "probe_r", "probe_b", "probe_lead_r", "probe_lead_b", "cut_mark"):
            st[n] = (None, 0.0)


# anchors used by labels
def wrist_pkg_point():
    return xf(pkg_frame(), [(8.89, 17.0, 3.0)])[0]


def insert(path, k: float, depth: float = 14.0):
    """Slide a wire's last three points (approach, entry, inside) back out of its entry by (1 - k) * depth."""
    p = [np.asarray(q, float) for q in path]
    d = unit(p[-1] - p[-2])
    for j in (-3, -2, -1):
        p[j] = p[j] - (1.0 - k) * depth * d
    return p


PROBE_TIP = {"r": (7.62, 6.5, 9.7), "b": (-7.62, 6.5, 9.7)}       # breakout pins: VBUS and GND


def probe_frame(tip_world, lean) -> np.ndarray:
    z = unit(lean)
    x = unit(np.cross((0, 0, 1.0), z)) if abs(z[2]) < 0.9 else unit(np.cross((1.0, 0, 0), z))
    return mat(np.column_stack([x, np.cross(z, x), z]), tip_world)


def meter_on_bench(st, a=1.0, on_breakout=True, red_tip=None, black_tip=None):
    st["meter"] = (METER_BENCH, a)
    tips = {"r": xf(BREAKOUT_BENCH, [PROBE_TIP["r"]])[0], "b": xf(BREAKOUT_BENCH, [PROBE_TIP["b"]])[0]}
    if red_tip is not None:
        tips["r"] = red_tip
    if black_tip is not None:
        tips["b"] = black_tip
    for k, lean, jack in (("r", (0.55, 1.0, 0.25), (8.0, -60.0, 39.0)), ("b", (0.55, 1.0, -0.25), (-8.0, -60.0, 39.0))):
        M = probe_frame(tips[k], lean)
        st[f"probe_{k}"] = (M, a)
        top = xf(M, [(0, 0, 110.0)])[0]
        j = xf(METER_BENCH, [jack])[0]
        st[f"probe_lead_{k}"] = (wire([top, top + 30 * unit(lean), (top + j) / 2 + np.array([0, 40, 0]), j + np.array([0, 25, 0]), j], 1.6), a)


def make_steps() -> list[Step]:
    S = []

    # 1 ---------------------------------------------------------------------------------------------
    def s1(d, st, u):
        d.installed(st)
        r = d.p.route
        return [Label("Doser's 12 V brick", xf(BRICK_BASE, [(20, 72, 34)])[0], (0.03, 0.62)),
                Label("3 m red/black lead up the arm", r[6], (0.03, 0.14), RED, "#ffffff"),
                Label("Regulator + lever connectors", wrist_pkg_point(), (0.50, 0.66)),
                Label("5 V into the Pi", xf(plug_pose(0), [(0, 0, 8)])[0], (0.74, 0.50))]
    S.append(Step("What we're building", "No soldering: crimps, lever connectors, one cut USB-C lead.",
                  2.0, 3.0, Cam((120, 285, 100), 126, 22, 1060),
                  ("brick", "pair_red", "pair_black", "board", "plug_new"), s1))

    # 2 ---------------------------------------------------------------------------------------------
    def s2(d, st, u):
        k = seg(u, 0.25, 0.85)
        M = plug_pose(0.0, 34.0 * k)
        st["plug_old"] = (M, 1.0)
        st["cable_old"] = (wire(d.old_cable_pts(M), 2.2), 1.0)
        d.ghost(st, ["gripper"], 0.25)
        return [Label("1  sudo shutdown -h now", None, (0.03, 0.14), "#111111", "#ffffff"),
                Label("2  wait until the green LED stops", None, (0.03, 0.24), "#111111", "#ffffff"),
                Label("3  unplug the old USB-C lead", xf(M, [(0, 0, 9)])[0], (0.03, 0.34), "#111111", "#ffffff")]
    S.append(Step("Shut the Pi down, then unplug it", "Unplug the 27 W supply at the wall too.",
                  2.4, 2.4, Cam((40, 372, -40), 112, 22, 300), ("plug_old",), s2, reset=True))

    # 3 ---------------------------------------------------------------------------------------------
    def s3(d, st, u):
        st["plug_old"] = (None, 0.0)
        st["cable_old"] = (None, 0.0)
        a = seg(u, 0.0, 0.6)
        st["brick"] = (BRICK_BENCH, a)
        st["mains"] = (wire(Paths.mains(BRICK_BENCH, B(-430, 6, -60)), 2.4), a)
        st["mains_plug"] = (mat(t=B(-430, 0, -60)), a)
        d.bench_package(st, seg(u, 0.3, 0.9))
        return [Label("Doser's 12 V 5 A brick", xf(BRICK_BENCH, [(20, 72, 34)])[0], (0.03, 0.15)),
                Label("+ the mains cord it uses", B(-430, 25, -60), (0.03, 0.78)),
                Label("Doser's D24V22F5", B(0, 50, -29), (0.62, 0.30)),
                Label("First unplug the doser's Pico USB", None, (0.44, 0.78), "#fff3c4")]
    S.append(Step("Borrow from the doser", "Photograph the regulator in place before it comes out.",
                  2.4, 2.6, Cam(B(-200, 10, -90), 8, 44, 640), ("brick", "board"), s3))

    # 4 ---------------------------------------------------------------------------------------------
    def s4(d, st, u):
        k = seg(u, 0.0, 0.7)
        M = BOARD_BENCH.copy()
        M[:3, 3] = BOARD_BENCH[:3, 3] + (BOARD_TOP[:3, 3] - BOARD_BENCH[:3, 3]) * k
        d.bench_package(st, 1.0, board=M)
        for n in ("brick", "mains", "mains_plug"):
            st[n] = (st[n][0], 1.0 - k)
        P = lambda x, y: xf(M, [(x, y, 1.1)])[0]
        L = []
        for name, (x, y), bg, fg, yy in (("PG  not used", (1.27, 1.27), "#e6e6e6", "#333333", 0.15),
                                         ("EN  not used", (3.81, 1.27), "#e6e6e6", "#333333", 0.28),
                                         ("VIN  12 V in", (6.35, 1.27), RED, "#ffffff", 0.41),
                                         ("GND", (8.89, 1.27), BLACK, "#ffffff", 0.54),
                                         ("VOUT  5 V out", (11.43, 1.27), VOUT_C, "#111111", 0.67)):
            L.append(Label(name, P(x, y), (0.012, yy), bg, fg, 34))
        L.append(Label("2nd GND, not used", P(1.27, 11.94), (0.36, 0.12), "#e6e6e6", "#333333", 28))
        return L
    S.append(Step("Pin order, from Pololu's photo", "Same way round as Pololu's photo on the right.",
                  2.0, 4.0, Cam(B(0, 61, -6.0), 0, 89.9, 62, up=(-1, 0, 0)), ("board",), s4, extra="photo"))

    # 5 ---------------------------------------------------------------------------------------------
    def s5(d, st, u):
        k = seg(u, 0.0, 0.35)
        M = BOARD_TOP.copy()
        M[:3, 3] = BOARD_TOP[:3, 3] + (BOARD_BENCH[:3, 3] - BOARD_TOP[:3, 3]) * k
        drop = 32.0 * (1 - seg(u, 0.4, 0.95))
        d.bench_package(st, 1.0, board=M, drop=drop)
        if k < 1.0:
            st["socket"] = (st["socket"][0], 0.0)
        lp = d.p.leads_dangling(drop)
        d.leads(st, lp, 1.0 if k >= 1.0 else 0.0)
        mid = {kk: spline(v, 40)[14] for kk, v in lp.items()}
        pin = lambda x: xf(BOARD_BENCH, [(x, 1.27, -6.0)])[0]
        return [Label("VIN: red", mid["VIN"], (0.03, 0.50), RED, "#ffffff"),
                Label("GND: black", mid["GND"], (0.36, 0.76), BLACK, "#ffffff"),
                Label("VOUT: orange", mid["VOUT"], (0.66, 0.50), VOUT_C),
                Label("PG, EN: leave empty", pin(2.54), (0.03, 0.16), "#e6e6e6", "#333333")]
    S.append(Step("Crimp a 3-pin socket onto VIN, GND, VOUT", "22 AWG leads, about 10 cm, crimped into a 0.1 in housing.",
                  3.0, 3.0, Cam(B(0, 24, -14), 14, 16, 150), ("socket", "lead_vin", "lead_gnd", "lead_vout"), s5))

    # 6 ---------------------------------------------------------------------------------------------
    def s6(d, st, u):
        for n in ("board", "header", "socket", "lead_vin", "lead_gnd", "lead_vout"):
            st[n] = (st[n][0], st[n][1] * (1.0 - seg(u, 0.0, 0.3)))
        a = seg(u, 0.0, 0.4)
        st["plug_new"] = (PLUG_IN_BREAKOUT, a)
        st["breakout"] = (BREAKOUT_BENCH, a)
        jacket, red, black = d.p.usb_bench(PLUG_IN_BREAKOUT)
        split = seg(u, 0.3, 0.7)
        cut = np.asarray(jacket[-1])
        out = unit(cut - np.asarray(jacket[-2]))
        side = unit(np.cross(out, (0, 1, 0)))
        r_end = [cut, cut + 6 * out + 3 * split * side, cut + 15 * out + 7 * split * side]
        b_end = [cut, cut + 6 * out - 3 * split * side, cut + 15 * out - 7 * split * side]
        d.usb(st, jacket, r_end, b_end, a)
        meter_on_bench(st, seg(u, 0.5, 0.9), red_tip=r_end[-1] + np.array([0, 0.6, 0]),
                       black_tip=xf(BREAKOUT_BENCH, [PROBE_TIP["r"]])[0])
        return [Label("Cut 25 to 30 cm from the C plug", cut, (0.03, 0.15)),
                Label("Beep: VBUS pin to each wire", xf(BREAKOUT_BENCH, [PROBE_TIP["r"]])[0], (0.45, 0.80)),
                Label("Don't trust the colours", None, (0.03, 0.80), "#fff3c4"),
                Label("Tape over the other wires", r_end[-1], (0.03, 0.27))]
    S.append(Step("Cut the USB-C lead, find VBUS and GND", "Keep the C plug end. Use the breakout so the meter can reach it.",
                  2.8, 3.2, Cam(B(140, 8, -30), 4, 56, 420), ("plug_new", "lead_usb", "usb_red", "usb_black", "breakout"), s6))

    # 7 ---------------------------------------------------------------------------------------------
    def s7(d, st, u):
        for n in ("meter", "probe_r", "probe_b", "probe_lead_r", "probe_lead_b"):
            st[n] = (st[n][0], 1.0 - seg(u, 0.0, 0.15))
        d.bench_package(st, seg(u, 0.0, 0.15))
        d.wagos(st, "bench", seg(u, 0.0, 0.15), open_=u < 0.9)
        kv = seg(u, 0.15, 0.38)
        kg = seg(u, 0.38, 0.62)
        ko = seg(u, 0.62, 0.86)
        leads = d.p.leads_bench()
        leads = {"VIN": insert(leads["VIN"], kv), "GND": insert(leads["GND"], kg), "VOUT": insert(leads["VOUT"], ko)}
        d.leads(st, leads)
        jacket, red, black = d.p.usb_bench(PLUG_IN_BREAKOUT)
        d.usb(st, jacket, insert(red, ko), insert(black, kg))
        common, rs, re, bs, be = d.p.pair_bench()
        d.pair(st, (common, rs, insert(re, kv), bs, insert(be, kg)), seg(u, 0.05, 0.2))
        st["jack"] = (JACK_BENCH, seg(u, 0.05, 0.2))
        e = lambda n, w: Paths.bench_entry(n, w)[0] + np.array([0, 9.0, 4.0])
        return [Label("12 V: VIN + red", e("VIN", 0) + np.array([-3, 0, 0]), (0.02, 0.16), RED, "#ffffff"),
                Label("GND: all three blacks", e("GND", 1), (0.33, 0.83), BLACK, "#ffffff"),
                Label("5 V: VOUT + USB-C red", e("VOUT", 0) + np.array([-3, 0, 0]), (0.58, 0.16), VOUT_C)]
    S.append(Step("Lever connectors at the regulator end", "Strip 11 mm, lift the lever, push the wire home, close it. Tug-test each.",
                  4.5, 3.0, Cam(B(-4, 6, 18), 0, 56, 215),
                  ("wago_VIN", "wago_GND", "wago_VOUT", "wago_VIN_open", "wago_GND_open", "wago_VOUT_open"), s7))

    # 8 ---------------------------------------------------------------------------------------------
    def s8(d, st, u):
        kw = seg(u, 0.0, 0.45)
        common, rs, re, bs, be = d.p.pair_bench()
        rs2 = [rs[0] - (1 - kw) * 14 * unit(rs[0] - rs[1])] + rs[1:]
        bs2 = [bs[0] - (1 - kw) * 14 * unit(bs[0] - bs[1])] + bs[1:]
        d.pair(st, (common, rs2, re, bs2, be))
        kp = seg(u, 0.5, 0.95)
        st["brick"] = (BRICK_BENCH, seg(u, 0.4, 0.6))
        st["dc_plug"] = (plug_in_jack(JACK_BENCH) @ mat(t=(0, 0, 45.0 * (1 - kp))), seg(u, 0.4, 0.6))
        st["dc_cord"] = (wire(Paths.dc_cord(BRICK_BENCH, JACK_BENCH @ mat(t=(0, 0, 45.0 * (1 - kp)))), 1.9), seg(u, 0.4, 0.6))
        st["mains"] = (wire(Paths.mains(BRICK_BENCH, B(-430, 6, -60)), 2.4), seg(u, 0.4, 0.6))
        st["mains_plug"] = (mat(t=B(-430, 0, -60)), seg(u, 0.4, 0.6))
        tp, tn = xf(JACK_BENCH, [(2.5, 5.0, -26.0), (-2.5, 5.0, -26.0)])
        return [Label("+  red", tp, (0.62, 0.62), RED, "#ffffff"),
                Label("-  black", tn, (0.62, 0.20), BLACK, "#ffffff"),
                Label("Brick's plug: centre +", xf(JACK_BENCH, [(0, 6, 10)])[0], (0.03, 0.16)),
                Label("Brick stays out of the wall", None, (0.03, 0.78), "#fff3c4")]
    S.append(Step("Jack at the other end of the 3 m lead", "A screw-terminal jack (Pololu 2449 kind): no solder.",
                  3.2, 2.8, Cam(B(-135, 6, -60), 0, 68, 170), ("jack", "dc_plug"), s8))

    # 9 ---------------------------------------------------------------------------------------------
    def s9(d, st, u):
        meter_on_bench(st, seg(u, 0.0, 0.3))
        st["strip"] = (STRIP_BENCH, 1.0)
        k = seg(u, 0.35, 0.8)
        sock = xf(STRIP_BENCH, [SOCKET_IN_STRIP])[0]
        start = B(-430, 0, -60)
        at = start + (sock - start) * k + np.array([0, 40 * math.sin(math.pi * k), 0])
        st["mains_plug"] = (mat(t=at), 1.0)
        st["mains"] = (wire(Paths.mains(BRICK_BENCH, at + np.array([0, 30.0, 0])), 2.4), 1.0)
        L = [Label("Red probe: VBUS", xf(BREAKOUT_BENCH, [PROBE_TIP["r"]])[0], (0.03, 0.36), RED, "#ffffff"),
             Label("Black probe: GND", xf(BREAKOUT_BENCH, [PROBE_TIP["b"]])[0], (0.03, 0.25), BLACK, "#ffffff"),
             Label("Brick into the wall last", None, (0.03, 0.13), "#fff3c4")]
        if u > 0.85:
            L.append(Label("+5.0 V", xf(METER_BENCH, [(0, 42, 40)])[0], (0.74, 0.15), "#b9c9b0", "#111111", 54))
        return L

    def s9_extra(d, st, u):
        if u < 0.999:
            return None
        return table_panel([("4.80-5.20", "good: unplug the brick, go on", "#1b7a32"),
                            ("about -5 V", "swap the USB-C red and black", "#b3261e"),
                            ("about 12 V", "VIN and VOUT mixed up: re-check", "#b3261e"),
                            ("0 V", "check 12 V at the lever connectors", "#b3261e")],
                           0.02, 0.50, 0.62, "Reading at the plug, Pi not connected:")
    S.append(Step("Meter check before the Pi sees it", "DC volts on the C plug's end. Nothing is connected to the Pi.",
                  3.2, 4.2, Cam(B(165, 8, 15), 8, 58, 440), ("meter", "plug_new", "breakout"), s9, extra=s9_extra))

    # 10 --------------------------------------------------------------------------------------------
    def s10(d, st, u):
        ko = seg(u, 0.0, 0.25)
        sock = xf(STRIP_BENCH, [SOCKET_IN_STRIP])[0]
        start = B(-430, 0, -60)
        at = sock + (start - sock) * ko + np.array([0, 40 * math.sin(math.pi * ko), 0])
        st["mains_plug"] = (mat(t=at), 1.0)
        st["mains"] = (wire(Paths.mains(BRICK_BENCH, at + np.array([0, 30.0, 0])), 2.4), 1.0)
        for n in ("meter", "probe_r", "probe_b", "probe_lead_r", "probe_lead_b"):
            st[n] = (st[n][0], 1.0 - ko)
        k = seg(u, 0.2, 0.75)
        sh = seg(u, 0.75, 1.0)
        scale = 1.32 - 0.32 * sh
        M = BOARD_BENCH @ mat(t=(0, 0, 45.0 * (1 - k))) @ mat(t=(8.89, 8.89, 0)) @ mat(np.diag([scale, scale, 1.0])) \
            @ mat(t=(-8.89, -8.89, 0))
        st["shrink"] = (M, 0.55 * seg(u, 0.2, 0.35))
        return [Label("1 in clear heat shrink, 30 mm", xf(BOARD_BENCH, [(17.0, 9.0, 4.0)])[0], (0.55, 0.16)),
                Label("3/4 in won't go over the board", None, (0.55, 0.27), "#fff3c4"),
                Label("Brick out of the wall first", None, (0.03, 0.16), "#fff3c4"),
                Label("Lever connectors stay outside", Paths.bench_entry("GND", 1)[0] + np.array([0, 9, 10]),
                      (0.03, 0.80))]
    S.append(Step("Heat shrink over the board and socket", "Shrink it with a heat gun on low. The levers stay outside.",
                  3.0, 2.6, Cam(B(0, 24, -12), 16, 30, 190), ("shrink",), s10))

    # 11 --------------------------------------------------------------------------------------------
    def s11(d, st, u):
        movers = ("board", "header", "socket", "shrink", "lead_vin", "lead_gnd", "lead_vout", "lead_usb", "usb_red",
                  "usb_black", "plug_new", "wago_VIN", "wago_GND", "wago_VOUT", "pair_red", "pair_black")
        for n in ("brick", "mains", "mains_plug", "strip", "jack", "dc_plug", "dc_cord", "breakout"):
            st[n] = (st[n][0], st[n][1] * (1.0 - seg(u, 0.3, 0.55)))   # back at the base in the next step
        if u < 0.42:                      # the package leaves the bench
            out = 1.0 - 0.8 * seg(u, 0.12, 0.42)
            for n in movers:
                st[n] = (st[n][0], st[n][1] * out)
        else:                             # and arrives at the wrist
            a = 0.2 + 0.8 * seg(u, 0.42, 0.8)
            for n in movers:
                st[n] = (None, 0.0)
            d.wrist_package(st, a)
            d.wagos(st, "wrist", a)
            d.leads(st, d.p.leads_wrist(), a)
            plug_M = plug_pose(0.0, 30.0)
            st["plug_new"] = (plug_M, a)
            jacket, red, black, _, _ = d.p.usb_wrist(0.0, plug_M)
            d.usb(st, jacket, red, black, a)
            d.pair(st, d.p.pair_arm(), a, upto=0.08)
            st["ties"] = (d.ties_wrist(), seg(u, 0.75, 1.0))
        return [Label("Regulator, on link 5 behind J6", wrist_pkg_point(), (0.03, 0.16)),
                Label("Link 5 doesn't turn with J6", None, (0.03, 0.27), "#fff3c4"),
                Label("Lever connectors, entries toward J5", Paths.wrist_entry("GND", 1)[0], (0.45, 0.80)),
                Label("2 zip ties round the cylinder", cyl(TIE_S[0], 20, 29.6), (0.55, 0.16))]
    S.append(Step("Mount it behind J6", "The USB-C plug stays out of the Pi for now.",
                  3.4, 3.0, Cam(tuple(cyl(32, 110, 20)), 205, 52, 250), ("board", "shrink", "wago_VIN", "wago_GND",
                                                                          "wago_VOUT"), s11))

    # 12 --------------------------------------------------------------------------------------------
    def s12(d, st, u):
        k = seg(u, 0.0, 0.8)
        d.pair(st, d.p.pair_arm(), 1.0, upto=0.08 + 0.92 * k)
        if k >= 1.0:
            d.pair(st, d.p.pair_arm(), 1.0)
        a = seg(u, 0.7, 1.0)
        d.supply(st, "base", a, plugged_dc=True, mains_in=0.0)
        st["breakout"] = (None, 0.0)
        st["ties"] = (pv.merge([d.ties_wrist(), d.ties_arm()]) if u > 0.75 else d.ties_wrist(), 1.0)
        r = d.p.route
        return [Label("Zip-tie it to each link", r[ROUTE_TIES[3]], (0.03, 0.16)),
                Label("20 cm loop at J4 + J5", d.p.j45_loop()[1], (0.60, 0.10), "#fff3c4"),
                Label("Jack and brick at the base", xf(JACK_BASE, [(0, 6, -10)])[0], (0.55, 0.80))]
    S.append(Step("Run the 12 V lead down the arm", "Follow the old lead's path, a loose loop at every joint. Brick unplugged.",
                  3.6, 2.6, Cam((90, 265, 120), 76, 16, 1050), ("pair_red", "pair_black"), s12))

    # 13 --------------------------------------------------------------------------------------------
    def s13(d, st, u):
        k = seg(u, 0.15, 0.85)
        plug_M = plug_pose(0.0, 30.0 * (1 - k))
        st["plug_new"] = (plug_M, 1.0)
        jacket, red, black, _, _ = d.p.usb_wrist(0.0, plug_M)
        d.usb(st, jacket, red, black)
        d.ghost(st, ["gripper"], 0.25)
        return [Label("USB-C into the Pi", xf(plug_M, [(0, 0, 9)])[0], (0.03, 0.16)),
                Label("Brick still unplugged", None, (0.03, 0.80), "#fff3c4"),
                Label("Tie on link 5", cyl(*LEAD_TIE), (0.58, 0.80))]
    S.append(Step("Plug the lead into the Pi", "Seat the plug fully.",
                  2.4, 2.2, Cam(tuple(cyl(8, 33.7, 50)), 96, 40, 185), ("plug_new",), s13))

    # 14 --------------------------------------------------------------------------------------------
    def s14(d, st, u):
        th = 120.0 * math.sin(2 * math.pi * min(1.0, max(0.0, (u - 0.3) / 0.7)))   # once the camera is there
        d.j6(st, th)
        plug_M = plug_pose(th)
        st["plug_new"] = (plug_M, 1.0)
        jacket, red, black, bulge, ok = d.p.usb_wrist(th, plug_M)
        d.usb(st, jacket, red, black)
        return [Label(f"J6 at {th:+.0f} deg", None, (0.03, 0.16), "#111111", "#ffffff"),
                Label("16 cm free between the tie and the plug", None, (0.03, 0.80)),
                Label("USB-C lead", spline(jacket, 60)[45], (0.62, 0.16), JACKET, "#ffffff")]
    S.append(Step("Check the slack through J6's travel", "Jog J6 slowly to each end, workspace clear, and watch the loop.",
                  7.0, 1.6, Cam(tuple(cyl(12, 60, 36)), 135, 36, 330), ("lead_usb",), s14,
                  measure=0.475, cam_by=0.3))

    # 15 --------------------------------------------------------------------------------------------
    def s15(d, st, u):
        k = seg(u, 0.25, 0.8)
        d.supply(st, "base", 1.0, plugged_dc=True, mains_in=k)
        return [Label("Brick into the wall last", xf(STRIP_AT, [SOCKET_IN_STRIP])[0], (0.03, 0.16), "#fff3c4"),
                Label("The Pi boots: green LED flickers", xf(plug_pose(0), [(0, 0, 8)])[0], (0.45, 0.80))]
    S.append(Step("Power on", "Brick to jack, lead up the arm, regulator, Pi.",
                  2.6, 2.4, Cam((200, 250, 160), 118, 24, 980), ("mains_plug", "strip"), s15))

    # 16 --------------------------------------------------------------------------------------------
    def s16(d, st, u):
        d.ghost(st, ["gripper"], 0.3)
        return [Label("Both cameras streaming", None, (0.03, 0.80), "#111111", "#ffffff")]

    def s16_extra(d, st, u):
        return terminal_panel([("$ vcgencmd pmic_read_adc EXT5V_V", "#9ad1ff"),
                               ("EXT5V_V volt(24)=4.9...V", "#e8e8e8"),
                               ("  keep it at 4.75 V or more", "#8fe388"),
                               ("$ vcgencmd get_throttled", "#9ad1ff"),
                               ("throttled=0x0", "#e8e8e8"),
                               ("  0x0 = never short of power", "#8fe388"),
                               ("  0x50005 = it sagged: stop", "#ff9c8f")], 0.40, 0.16, 0.58)
    S.append(Step("Check it under load", "Stream both cameras for 10 minutes, then read both.",
                  2.0, 4.0, Cam((40, 372, -40), 120, 18, 360), ("pi", "plug_new"), s16, extra=s16_extra))
    return S


# --- overlay ---------------------------------------------------------------------------------------

_FONTS: dict = {}


def font(size: int, kind: str = "bold"):
    key = (size, kind)
    if key not in _FONTS:
        _FONTS[key] = ImageFont.truetype({"bold": FONT, "reg": FONT_REG, "mono": MONO}[kind], size)
    return _FONTS[key]


def _rgba(c, a=255):
    v = rgb(c)
    return (int(v[0]), int(v[1]), int(v[2]), a)


def draw_labels(dr, sc: Scene, labels, fade: float = 1.0):
    a = int(255 * fade)
    boxes = []
    for L in labels:
        f = font(L.size)
        x0, y0 = L.xy[0] * W, L.xy[1] * H
        tb = dr.textbbox((0, 0), L.text, font=f)
        bw, bh = tb[2] + 26, tb[3] + 16
        x0 = min(max(x0, 8), W - 8 - bw)
        y0 = min(max(y0, 82), H - 60 - bh)
        box = [x0, y0, x0 + bw, y0 + bh]
        boxes.append((L, box, f))
    for L, box, f in boxes:                       # leaders under the boxes
        if L.at is None:
            continue
        ax, ay = sc.project(L.at)
        bx, by = min(max(ax, box[0]), box[2]), min(max(ay, box[1]), box[3])
        dr.line([(bx, by), (ax, ay)], fill=(255, 255, 255, a), width=9)
        dr.line([(bx, by), (ax, ay)], fill=(25, 25, 25, a), width=4)
        dr.ellipse([ax - 8, ay - 8, ax + 8, ay + 8], fill=(255, 255, 255, a), outline=(25, 25, 25, a), width=3)
    for L, box, f in boxes:
        dr.rounded_rectangle(box, radius=10, fill=_rgba(L.bg, int(242 * fade)), outline=(30, 30, 30, a), width=2)
        dr.text((box[0] + 13, box[1] + 6), L.text, font=f, fill=_rgba(L.fg, a))


def overlay(img: np.ndarray, sc: Scene, i: int, n: int, step: Step, labels, fade: float, extra_img=None) -> Image.Image:
    im = Image.fromarray(img).convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)
    if extra_img is not None:
        ov.alpha_composite(extra_img)
    dr.rectangle([0, 0, W, 76], fill=(255, 255, 255, 232))
    badge = f"{i + 1}/{n}"
    fb = font(38)
    bw = dr.textbbox((0, 0), badge, font=fb)[2]
    dr.rounded_rectangle([12, 10, 12 + bw + 24, 66], radius=10, fill=(32, 32, 32, 255))
    dr.text((24, 14), badge, font=fb, fill=(255, 255, 255, 255))
    dr.text((12 + bw + 40, 12), step.title, font=font(44), fill=(17, 17, 17, 255))
    if step.sub:
        dr.rectangle([0, H - 54, W, H], fill=(255, 255, 255, 232))
        dr.text((18, H - 48), step.sub, font=font(30, "reg"), fill=(17, 17, 17, 255))
    draw_labels(dr, sc, labels, fade)
    im.alpha_composite(ov)
    return im.convert("RGB")


def photo_panel() -> Image.Image:
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ph = Image.open(PHOTO).convert("RGB")
    h = 520
    ph = ph.resize((int(ph.width * h / ph.height), h), Image.LANCZOS)
    x0 = W - ph.width - 24
    dr = ImageDraw.Draw(panel)
    dr.rectangle([x0 - 6, 96 - 6, x0 + ph.width + 6, 96 + h + 6], fill=(40, 40, 40, 255))
    panel.paste(ph, (x0, 96))
    dr.text((x0, 96 + h + 10), "Pololu's photo, product 2858", font=font(24, "reg"), fill=(17, 17, 17, 255))
    return panel


def terminal_panel(lines, x0=0.47, y0=0.17, w=0.51) -> Image.Image:
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(panel)
    f = font(27, "mono")
    lh = 38
    box = [x0 * W, y0 * H, (x0 + w) * W, y0 * H + 24 + lh * len(lines)]
    dr.rounded_rectangle(box, radius=12, fill=(18, 22, 28, 238))
    for k, (txt, col) in enumerate(lines):
        dr.text((box[0] + 18, box[1] + 12 + k * lh), txt, font=f, fill=_rgba(col))
    return panel


def table_panel(rows, x0=0.02, y0=0.42, w=0.60, title=None) -> Image.Image:
    panel = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(panel)
    f, fb = font(28, "reg"), font(28)
    lh = 40
    n = len(rows) + (1 if title else 0)
    box = [x0 * W, y0 * H, (x0 + w) * W, y0 * H + 20 + lh * n]
    dr.rounded_rectangle(box, radius=12, fill=(255, 255, 255, 240), outline=(30, 30, 30, 255), width=2)
    y = box[1] + 10
    if title:
        dr.text((box[0] + 16, y), title, font=fb, fill=(17, 17, 17, 255))
        y += lh
    for left, right, col in rows:
        dr.text((box[0] + 16, y), left, font=fb, fill=_rgba(col))
        dr.text((box[0] + 16 + 215, y), right, font=f, fill=(17, 17, 17, 255))
        y += lh
    return panel


# --- rendering -------------------------------------------------------------------------------------

def frames_for(step: Step, fps: int) -> tuple[int, int]:
    return max(1, round(step.move * fps)), max(1, round(step.hold * fps))


def render_steps(d: Director, which, fps: int, frame_dir: Path | None, stills: bool, report: dict):
    sc = d.sc
    n = len(d.steps)
    for i in which:
        step = d.steps[i]
        cam_from = d.steps[i - 1].cam if i > 0 else step.cam
        n_move, n_hold = frames_for(step, fps)
        extra = None
        if step.extra == "photo":
            extra = photo_panel()
        t0 = time.time()
        total = n_move + n_hold if frame_dir is not None else n_move + 1
        f_still = n_move if step.measure >= 1.0 else max(0, round(step.measure * n_move) - 1)
        frames = range(total) if frame_dir is not None else [f_still]
        for f in frames:
            u = min(1.0, (f + 1) / n_move)
            st = dict(d.starts[i])
            labels = step.fn(d, st, u)
            dyn = callable(step.extra)
            ex = step.extra(d, st, u) if dyn else extra
            sc.apply(st)
            sc.camera(lerp_cam(cam_from, step.cam, ease(min(1.0, u / step.cam_by))))
            img = sc.render()
            fade = seg(u, 0.7, 1.0) if i > 0 else 1.0
            if f == f_still:
                vis, cover = sc.visibility(list(step.active))
                report[i] = {"step": i + 1, "title": step.title, "active": list(step.active),
                             "visible_fraction": round(vis, 3), "frame_share": round(cover, 4)}
                if stills:
                    STILLS.mkdir(parents=True, exist_ok=True)
                    overlay(img, sc, i, n, step, labels, 1.0, ex).save(STILLS / f"step_{i + 1:02d}.png")
            if frame_dir is not None:
                im = overlay(img, sc, i, n, step, labels, fade, ex)
                im.save(frame_dir / f"s{i + 1:02d}_{f:04d}.png", compress_level=1)
        print(f"step {i + 1:2d} {step.title}: {len(list(frames))} frames in {time.time() - t0:.1f} s, "
              f"visible {report[i]['visible_fraction']:.2f}, share {report[i]['frame_share']:.3f}", flush=True)


def render_gif(d: Director, width: int = 720, fps: int = 6, lossy: int = 60, min_hold: float = 3.0) -> Path:
    """The GIF for the PR thread: each step's motion seen from its own camera (cuts between steps rather
    than the MP4's camera moves, which a GIF can't afford), then its labelled still held for reading."""
    sc = d.sc
    n = len(d.steps)
    frames, durs = [], []
    for i, step in enumerate(d.steps):
        nm = max(2, round(step.move * fps))
        photo = photo_panel() if step.extra == "photo" else None
        for f in range(nm + 1):
            u = f / nm
            st = dict(d.starts[i])
            labels = step.fn(d, st, u)
            ex = step.extra(d, st, u) if callable(step.extra) else photo
            sc.apply(st)
            sc.camera(step.cam)
            img = sc.render()
            last = f == nm
            im = overlay(img, sc, i, n, step, labels if last else [], 1.0, ex if (last or photo is not None) else None)
            frames.append(im.resize((width, round(H * width / W)), Image.LANCZOS))
            durs.append(int(1000 * max(step.hold, min_hold)) if last else int(1000 / fps))
    holds = [frames[k] for k in range(len(frames)) if durs[k] > 1000 / fps + 1]
    tw, th = width // 4, round(H * width / W) // 4
    mosaic = Image.new("RGB", (tw * 4, th * 4), "white")
    for k, f in enumerate(holds[:16]):
        mosaic.paste(f.resize((tw, th)), ((k % 4) * tw, (k // 4) * th))
    pal = mosaic.quantize(colors=128, method=Image.MEDIANCUT)
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    out = RENDERS / "power_assembly.gif"
    q[0].save(out, save_all=True, append_images=q[1:], duration=durs, loop=0, optimize=True, disposal=1)
    if shutil.which("gifsicle"):
        subprocess.run(["gifsicle", "-O3", f"--lossy={lossy}", "-b", str(out)], check=True)
    print(f"{out.name}: {len(frames)} frames, {sum(durs) / 1000:.0f} s, {out.stat().st_size / 1e6:.1f} MB")
    return out


def assemble(frame_dir: Path, reports: list[Path], gif_width: int = 720, gif_fps: int = 10, lossy: int = 80) -> dict:
    """MP4 at FPS and a GIF from the frames, and exports/power_assembly.json from the step reports."""
    RENDERS.mkdir(parents=True, exist_ok=True)
    mp4 = RENDERS / "power_assembly.mp4"
    gif = RENDERS / "power_assembly.gif"
    pattern = str(frame_dir / "s*_*.png")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-pattern_type", "glob", "-i",
                    pattern, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "25", "-preset", "slow",
                    "-movflags", "+faststart", str(mp4)], check=True)
    steps = {}
    for r in reports:
        steps.update(json.loads(Path(r).read_text()))
    out = {"note": "Visibility of each step's active part at its still (see the module docstring), and the "
                   "USB-C lead's free loop through J6's travel.",
           "frames": len(list(frame_dir.glob("s*_*.png"))), "fps": FPS, "size": [W, H],
           "mp4_bytes": mp4.stat().st_size, "gif_bytes": gif.stat().st_size if gif.exists() else None,
           "steps": [steps[k] for k in sorted(steps, key=lambda k: int(k))],
           "usb_c_loop": slack()}
    EXPORTS.mkdir(parents=True, exist_ok=True)
    (EXPORTS / "power_assembly.json").write_text(json.dumps(out, indent=1))
    print(f"{mp4.name}: {mp4.stat().st_size / 1e6:.1f} MB")
    return out


def wiring_sheet() -> tuple[Path, Path]:
    """One printable page (US Letter at 200 dpi): the wiring, the pin order, the joints, the meter check."""
    PW, PH = 1700, 2200
    page = Image.new("RGB", (PW, PH), "white")
    dr = ImageDraw.Draw(page)
    f = lambda s, k="bold": font(s, k)
    dr.text((80, 60), "Wrist Pi on the doser's parts: wiring sheet", font=f(52), fill="#111111")
    dr.text((80, 130), "PR 41, 29 December 2026. No soldering. Unplug the brick from the wall before touching any joint.",
            font=f(30, "reg"), fill="#333333")

    # schematic --------------------------------------------------------------------------------
    def box(x0, y0, x1, y1, title, lines=(), fill="#f4f4f4"):
        dr.rounded_rectangle([x0, y0, x1, y1], radius=16, fill=fill, outline="#222222", width=3)
        dr.text((x0 + 16, y0 + 12), title, font=f(30), fill="#111111")
        for k, t in enumerate(lines):
            dr.text((x0 + 16, y0 + 52 + 34 * k), t, font=f(26, "reg"), fill="#222222")

    def wire_(pts, col, w=9):
        dr.line(pts, fill="#ffffff", width=w + 6, joint="curve")
        dr.line(pts, fill=col, width=w, joint="curve")

    y = 220
    box(80, y, 450, y + 170, "Doser's brick", ["12 V 5 A, GST60A12", "plug 5.5 x 2.1, centre +", "into the wall LAST"])
    box(80, y + 330, 450, y + 520, "Screw-terminal jack", ["at the arm's base", "+  red", "-  black"])
    wire_([(240, y + 170), (240, y + 330)], "#1d1d1d", 12)
    dr.text((256, y + 230), "brick's own cord", font=f(24, "reg"), fill="#333333")
    # 3 m lead
    wire_([(450, y + 430), (580, y + 430), (580, y + 300), (760, y + 300)], RED)
    wire_([(450, y + 470), (610, y + 470), (610, y + 420), (760, y + 420)], BLACK)
    dr.text((470, y + 505), "3 m twisted red/black", font=f(26), fill="#111111")
    dr.text((470, y + 540), "20 AWG or heavier", font=f(24, "reg"), fill="#333333")
    # lever connectors
    wy = {"12V": y + 260, "GND": y + 380, "5V": y + 540}
    for name, yy, label, ways in (("12V", wy["12V"], "12 V+", "2-way"), ("GND", wy["GND"], "GND", "3-way"),
                                  ("5V", wy["5V"], "5 V+", "2-way")):
        dr.rounded_rectangle([760, yy, 960, yy + 90], radius=12, fill="#e8eef2", outline="#222222", width=3)
        dr.rectangle([760, yy, 790, yy + 90], fill="#f28a1c")
        dr.text((805, yy + 10), label, font=f(30), fill="#111111")
        dr.text((805, yy + 50), ways, font=f(22, "reg"), fill="#333333")
    # regulator
    box(1130, y, 1600, y + 420, "D24V22F5 (doser's)", ["pins, top to bottom:", "PG    leave empty", "EN    leave empty",
                                                        "VIN   red lead", "GND   black lead", "VOUT  orange lead",
                                                        "3-pin crimp socket", "on pins 3 to 5"])
    wire_([(1130, y + 220), (1040, y + 220), (1040, wy["12V"] + 30), (960, wy["12V"] + 30)], RED, 7)
    wire_([(1130, y + 254), (1060, y + 254), (1060, wy["GND"] + 45), (960, wy["GND"] + 45)], BLACK, 7)
    wire_([(1130, y + 288), (1080, y + 288), (1080, wy["5V"] + 30), (960, wy["5V"] + 30)], VOUT_C, 7)
    dr.text((972, y + 176), "22 AWG, 10 cm", font=f(20, "reg"), fill="#333333")
    # USB-C lead to the Pi
    box(1130, y + 560, 1600, y + 760, "Raspberry Pi 5", ["USB-C socket", "plug in BEFORE the brick", "goes into the wall"])
    wire_([(960, wy["GND"] + 72), (1000, wy["GND"] + 72), (1000, y + 650), (1130, y + 650)], BLACK, 6)
    wire_([(960, wy["5V"] + 62), (980, wy["5V"] + 62), (980, y + 690), (1130, y + 690)], RED, 6)
    dr.text((760, y + 700), "cut USB-C lead, 25-30 cm:", font=f(24), fill="#111111")
    dr.text((760, y + 732), "VBUS red, GND black (beep it)", font=f(24, "reg"), fill="#333333")

    # photo --------------------------------------------------------------------------------------
    ph = Image.open(PHOTO).convert("RGB")
    ph = ph.resize((520, int(ph.height * 520 / ph.width)), Image.LANCZOS)
    page.paste(ph, (80, 1030))
    dr.text((80, 1030 + ph.height + 8), "Pololu's photo (product 2858): pin order", font=f(22, "reg"), fill="#333333")

    # joints -------------------------------------------------------------------------------------
    x0, y0 = 700, 1030
    dr.text((x0, y0), "Joints", font=f(34), fill="#111111")
    rows = [("1", "brick plug into the jack", "plug-in"), ("2, 3", "red to +, black to -", "screw terminals"),
            ("4-6", "VIN red, GND black, VOUT orange", "crimp socket"), ("7", "VIN lead + 12 V red", "2-way lever"),
            ("8", "GND lead + 12 V black + USB black", "3-way lever"), ("9", "VOUT lead + USB-C red (VBUS)", "2-way lever"),
            ("10", "USB-C plug into the Pi", "plug-in")]
    for k, (a, b, c) in enumerate(rows):
        yy = y0 + 56 + 44 * k
        dr.text((x0, yy), a, font=f(26), fill="#111111")
        dr.text((x0 + 90, yy), b, font=f(26, "reg"), fill="#111111")
        dr.text((x0 + 640, yy), c, font=f(26, "reg"), fill="#444444")
    dr.text((x0, y0 + 56 + 44 * 7 + 10), "Strip 11 mm. Lever up, wire home, lever down, tug.", font=f(24, "reg"),
            fill="#333333")

    # meter check --------------------------------------------------------------------------------
    y1 = 1540
    dr.text((80, y1), "Meter check at the USB-C plug, before the Pi (breakout, DC volts, red VBUS, black GND)",
            font=f(30), fill="#111111")
    rows = [("+4.80 to +5.20 V", "good: unplug the brick, carry on", "#1b7a32"),
            ("about -5 V", "USB-C red and black swapped in the lever connectors: swap them", "#b3261e"),
            ("about +12 V", "12 V reaches the plug: VIN/VOUT or 12 V red/VOUT mixed up. Never plug in the Pi", "#b3261e"),
            ("0 V", "check 12 V across the VIN and GND lever connectors (none: jack or brick)", "#b3261e")]
    for k, (a, b, col) in enumerate(rows):
        yy = y1 + 56 + 48 * k
        dr.text((80, yy), a, font=f(28), fill=col)
        dr.text((400, yy), b, font=f(24, "reg"), fill="#111111")

    # under load ---------------------------------------------------------------------------------
    y2 = 1820
    dr.rounded_rectangle([80, y2, PW - 80, y2 + 250], radius=16, fill="#12161c")
    lines = [("After 10 min streaming both cameras:", "#e8e8e8"),
             ("$ vcgencmd pmic_read_adc EXT5V_V      4.75 V or more", "#9ad1ff"),
             ("$ vcgencmd get_throttled              throttled=0x0", "#9ad1ff"),
             ("Anything else: check the joints for warmth, then a shorter or thicker USB-C lead.", "#ffb4a8")]
    for k, (t, col) in enumerate(lines):
        dr.text((110, y2 + 26 + 54 * k), t, font=f(30, "mono"), fill=col)
    order = ("Order: shut the Pi down and unplug it, wire, meter check, heat shrink, mount it 19-50 mm behind J6's "
             "face, route the lead with about 20 cm loose (16 cm at least) between the forearm tie and the link 5 "
             "tie (it crosses J4 and J5), USB-C into the Pi, jog J4, J5 and J6 to their ends and watch the slack, brick into the wall last.")
    rows, cur = [], ""
    for wd in order.split():
        t = (cur + " " + wd).strip()
        if dr.textlength(t, font=f(24, "reg")) > PW - 160 and cur:
            rows.append(cur)
            cur = wd
        else:
            cur = t
    rows.append(cur)
    assert len(rows) <= 3, rows
    for k, t in enumerate(rows):
        dr.text((80, PH - 112 + 34 * k), t, font=f(24, "reg"), fill="#333333")
    png = RENDERS / "power_wiring_sheet.png"
    pdf = RENDERS / "power_wiring_sheet.pdf"
    page.save(png, optimize=True)
    page.save(pdf, resolution=200.0)
    return png, pdf


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sheet", action="store_true", help="draw the printable wiring sheet and stop")
    ap.add_argument("--assemble", default="", help="frames directory: build the MP4, GIF and JSON from it")
    ap.add_argument("--reports", default="", help="comma list of step report files for --assemble")
    ap.add_argument("--gif-width", type=int, default=720)
    ap.add_argument("--gif-fps", type=int, default=10)
    ap.add_argument("--lossy", type=int, default=80)
    ap.add_argument("--steps", default="", help="comma list of step numbers (default all)")
    ap.add_argument("--stills", action="store_true", help="stills and the visibility table only")
    ap.add_argument("--frames", default="", help="write every frame here as PNG")
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--report", default="")
    ap.add_argument("--gif", action="store_true", help="render the GIF (cuts between steps) and stop")
    args = ap.parse_args()
    if args.sheet:
        print(*wiring_sheet())
        return
    if args.assemble:
        assemble(Path(args.assemble), [Path(r) for r in args.reports.split(",") if r], args.gif_width, args.gif_fps,
                 args.lossy)
        return
    sc, arm = build_scene()
    d = Director(sc, arm)
    if args.gif:
        render_gif(d, args.gif_width, 6, args.lossy)
        return
    which = [int(s) - 1 for s in args.steps.split(",") if s] or list(range(len(d.steps)))
    frame_dir = Path(args.frames) if args.frames else None
    if frame_dir is not None:
        frame_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {}
    render_steps(d, which, args.fps, frame_dir, True, report)
    if args.report:
        Path(args.report).write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
