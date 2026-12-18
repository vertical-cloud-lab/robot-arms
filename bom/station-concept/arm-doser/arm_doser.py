"""The #193 powder doser, changed so the PiPER can build all of it except the soldering and the wiring.

Every change is made in CadQuery on #193's own parts (fetch_193.py writes them to $PD193_DIR), in the
level assembly frame of doser193.py: +x across the doser, +y toward the auger's outlet, +z up, mm, with the
plate level and the auger horizontal. The hinge axis runs along x through (y, z) = (59.2, 37.4).

Nothing that sets how the doser doses moves: every part keeps #193's position, the gears keep their centre
distances, and the solenoid sits where its two screws put it. check_doser.py checks that.

    python arm_doser.py            # build every changed part, export STEP and STL to cad/
"""
from __future__ import annotations

import functools
import json
import pathlib

import cadquery as cq
import numpy as np
import trimesh
from OCP.gp import gp_Trsf

import doser193 as d

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "cad"
PR_PLATE = HERE.parent / "dfa" / "mounting-plate-dfa.step"   # this PR's plate: the motor slot, rails and clip channels
PINION_20T = HERE.parent / "from-scratch" / "stepper-pinion-20t.stl"   # powder-doser PR #170's 20T, module 1.0

T = d.level_transforms(0.0)

# ----------------------------------------------------------------------------- the measured frame
HINGE = (59.2, 37.4)                       # (y, z) of the hinge axis
AUGER_X, AUGER_Z = -16.2, 37.4             # the auger's axis runs along y through (x, z)
TOWERS = {"left": (-57.6, -45.3), "right": (12.5, 24.8)}        # the Base's hinge towers, x
KNUCKLES = {"left": (-44.84, -32.34), "right": (-0.14, 12.36)}   # the plate's hinge knuckles, x
GEARS = {"left": (-70.34, -58.04), "right": (25.56, 37.86)}      # the plate's 28T tilt gears, x
CLIP_Y = {"c-clip-1": -64.82, "c-clip-2": 16.85}                 # centre of each C-clip's foot, y
SLAB_Z = (2.17, 8.17)                       # the plate's slab, z
COLLAR_HOLES = [(-65.6, 44.2), (-44.7, 56.4)]                    # (x, z) of the collar flange's two M3 holes
FLANGE_Y = (-7.15, -6.0)                    # the collar flange, y
SERVO_TABS = {  # each servo's mounting tabs: x range, the two tabs' y ranges, z range; the post is on the side `post`
    "servo-body-1": dict(x=(47.21, 50.71), y=((42.74, 49.1), (89.1, 95.54)), z=(0.68, 19.68), post=+1),
    "servo-body-2": None,  # measured from the mesh below
}

# ----------------------------------------------------------------------------- design values
PIN_R = 3.0          # the plate's printed hinge pins, radius
SEAT_W = 6.2         # the towers' open-top seats, width (0.1 mm a side around the pin)
CAP_W = 6.0          # the hinge cap's tongue, width along x
TOWER_EDGE = 1.2     # 45 degree lead-in along the towers' top edges
HOOK_T, HOOK_W, BARB = 1.5, 6.0, 0.7   # C-clip hooks: thickness (x), width (y), barb depth
HOOK_XC = (-22.0, -10.4)               # C-clip hooks, x (5.8 mm either side of the auger's axis)
POCKET_TOP = SLAB_Z[0] + 1.6           # the hooks' barbs catch here, inside a pocket under the slab
SERVO_HOOK_T, SERVO_BARB = 1.2, 0.9    # servo channel hooks
PEG_R = 1.25                           # solenoid pegs: 2.5 mm, pressed into the yoke's M3 holes (minor diameter 2.46)
SOCKET_R, SOCKET_D = 2.8, 4.7          # servo pinion's socket for the 25T spline (self-broaching), radius and depth


# ----------------------------------------------------------------------------- helpers
def loc(m: np.ndarray) -> cq.Location:
    t = gp_Trsf()
    r, p = m[:3, :3], m[:3, 3]
    t.SetValues(*[float(v) for v in (r[0, 0], r[0, 1], r[0, 2], p[0], r[1, 0], r[1, 1], r[1, 2], p[1],
                                     r[2, 0], r[2, 1], r[2, 2], p[2])])
    return cq.Location(t)


def one(shape) -> cq.Shape:
    """The largest solid of a shape, or the shape itself. Says so if that drops anything bigger than 1 mm3."""
    if isinstance(shape, cq.Workplane):
        shape = shape.val()
    sols = shape.Solids()
    if len(sols) <= 1:
        return shape
    sols = sorted(sols, key=lambda s: -s.Volume())
    lost = sum(s.Volume() for s in sols[1:])
    if lost > 1.0:
        print(f"  warning: dropped {len(sols) - 1} loose solid(s), {lost:.1f} mm3")
    return sols[0]


def level(name: str, path: pathlib.Path | None = None) -> cq.Shape:
    """#193's part `name` (or the STEP at `path`, in that part's frame) placed level in the assembly."""
    s = cq.importers.importStep(str(path)).val() if path else d.solid(d.FILES[name]).val()
    return s.moved(loc(T[name]))


def to_own(shape: cq.Shape, name: str) -> cq.Shape:
    return shape.moved(loc(np.linalg.inv(T[name])))


def box(x0, x1, y0, y1, z0, z1) -> cq.Solid:
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, cq.Vector(x0, y0, z0))


def cyl(axis: str, a0: float, a1: float, c: tuple[float, float], r: float) -> cq.Solid:
    """A cylinder along `axis` from a0 to a1, through the point c in the other two coordinates."""
    if axis == "x":
        p, v = cq.Vector(a0, *c), cq.Vector(1, 0, 0)
    elif axis == "y":
        p, v = cq.Vector(c[0], a0, c[1]), cq.Vector(0, 1, 0)
    else:
        p, v = cq.Vector(*c, a0), cq.Vector(0, 0, 1)
    return cq.Solid.makeCylinder(r, a1 - a0, p, v)


def prism(pts: list[tuple[float, float, float]], vec: tuple[float, float, float]) -> cq.Solid:
    w = cq.Wire.makePolygon([cq.Vector(*p) for p in pts], close=True)
    return cq.Solid.extrudeLinear(cq.Face.makeFromWires(w), cq.Vector(*vec))


def yz(pts, x0, x1):
    return prism([(x0, y, z) for y, z in pts], (x1 - x0, 0, 0))


def xz(pts, y0, y1):
    return prism([(x, y0, z) for x, z in pts], (0, y1 - y0, 0))


def fuse(a, *bs):
    for b in bs:
        a = a.fuse(b)
    return one(a.clean())


def cut(a, *bs):
    for b in bs:
        a = a.cut(b)
    return one(a.clean())


def mesh(shape, tol=0.02, ang=0.15) -> trimesh.Trimesh:
    return d.to_mesh(shape, tol, ang)


# ----------------------------------------------------------------------------- the C-clips' hooks
def _hook_geometry(yc: float):
    """Per hook: (arm, barb, clip relief, slab slot, slab pocket), all in the level frame."""
    out = []
    for xc in HOOK_XC:
        s = -1.0 if xc < AUGER_X else 1.0          # the barb points away from the auger's axis
        face = xc + s * HOOK_T / 2                 # the arm's outer face
        inner = xc - s * HOOK_T / 2
        lo, hi = sorted((face, inner))
        arm = box(lo, hi, yc - HOOK_W / 2, yc + HOOK_W / 2, SLAB_Z[0] + 0.1, 20.5)
        barb = xz([(face, SLAB_Z[0] + 0.1), (face + s * BARB, SLAB_Z[0] + 0.1 + BARB),
                   (face + s * BARB, POCKET_TOP), (face, POCKET_TOP)], yc - HOOK_W / 2, yc + HOOK_W / 2)
        flex = BARB + 0.2                           # room for the arm to bend inward as the barb passes
        r0, r1 = sorted((face + s * 0.1, inner - s * flex))
        relief = box(r0, r1, yc - HOOK_W / 2 - 0.15, yc + HOOK_W / 2 + 0.15, SLAB_Z[1] - 0.2, 20.0)
        slot = box(r0, r1, yc - HOOK_W / 2 - 0.15, yc + HOOK_W / 2 + 0.15, SLAB_Z[0] - 0.1, SLAB_Z[1] + 0.1)
        p0, p1 = sorted((face + s * (BARB + 0.3), inner - s * flex))
        pocket = box(p0, p1, yc - HOOK_W / 2 - 0.4, yc + HOOK_W / 2 + 0.4, SLAB_Z[0] - 0.1, POCKET_TOP)
        out.append((arm, barb, relief, slot, pocket))
    return out


def c_clip(name: str) -> cq.Shape:
    """#193's C-clip with two hooks that snap down through the plate. Its screw holes stay, as a fallback."""
    c = level(name)
    for arm, barb, relief, _, _ in _hook_geometry(CLIP_Y[name]):
        c = cut(c, relief)
        c = fuse(c, arm, barb)
    return c


# ----------------------------------------------------------------------------- the plate
def plate() -> cq.Shape:
    """This PR's changed plate (motor slot and clip) plus: printed hinge pins, 45 degree webs under the
    knuckles, the tap-collar base printed as part of it, and slots for the C-clips' hooks."""
    p = level("plate", PR_PLATE)
    y0, z0 = HINGE
    # hinge pins, gear to knuckle on each side, filling the M5 holes
    p = fuse(p, cyl("x", GEARS["left"][0], KNUCKLES["left"][1], HINGE, PIN_R),
             cyl("x", KNUCKLES["right"][0], GEARS["right"][1], HINGE, PIN_R))
    # 45 degree web under each knuckle's head, from its front (66.7, 37.8) down to its strut
    web = [(50.0, 21.1), (52.0, 30.0), (60.0, 36.0), (66.7, 37.8)]
    for x0, x1 in KNUCKLES.values():
        p = fuse(p, yz(web, x0, x1))
    # the tap-collar base, printed with the plate, its two screw holes filled
    p = fuse(p, level("tap-collar-base"), cyl("z", SLAB_Z[0], 22.2, (-40.2, 0.9), 1.85),
             cyl("z", SLAB_Z[0], 29.18, (7.8, 0.9), 1.85))
    # slots through the slab for the C-clips' hooks, with a pocket underneath for each barb
    for yc in CLIP_Y.values():
        for _, _, _, slot, pocket in _hook_geometry(yc):
            p = cut(p, slot, pocket)
    return p


def gear_cradles() -> cq.Shape:
    """Two blocks printed under the plate's tilt gears (the plate printed flat), 0.2 mm clear of the teeth.
    The lowest teeth are the ones that mesh, so nothing can be added to the plate under them; these hold
    them up while they print, and stay on the bed when the plate comes off. Level frame."""
    y0, z0 = HINGE
    r_tip = 19.5 + 0.2
    blocks = []
    for x0, x1 in GEARS.values():
        b = box(x0 + 0.3, x1 - 0.3, y0 - 13.0, y0 + 13.0, SLAB_Z[0], z0 - 6.0)
        b = b.cut(cyl("x", x0 - 1, x1 + 1, HINGE, r_tip))
        # 0.35 mm clear of the link arm that joins the gear to the slab
        b = b.cut(yz([(43.15, 1.0), (43.15, 8.2), (53.0, 25.83), (53.0, 40.0), (30.0, 40.0), (30.0, 1.0)], x0 - 1, x1 + 1))
        blocks.append(one(b))
    return cq.Compound.makeCompound(blocks)


# ----------------------------------------------------------------------------- the Base
def _servo2_tabs():
    v = d.placed_at("servo-body-2").vertices
    sel = v[v[:, 1] < 49.0]
    xs = sel[:, 0]
    return dict(x=(float(xs.min()), float(xs.max())), y=((float(v[:, 1].min()), 49.1), (89.1, float(v[:, 1].max()))),
                z=(float(sel[:, 2].min()), float(sel[:, 2].max())), post=-1)


def servo_tabs():
    t = dict(SERVO_TABS)
    t["servo-body-2"] = _servo2_tabs()
    return t


def _servo_hook(tab, ytab):
    """A hook wall beside one servo tab, on the side away from the post, rooted 4 mm down in the Base's
    slab so it is 24 mm long, with a barb that snaps over the tab's top edge. Plus its relief cut and an
    end stop for the tab."""
    s = tab["post"]                         # +1: post on the +x side of the tab, hook on the -x side
    tab_face = tab["x"][0] if s > 0 else tab["x"][1]
    w0 = tab_face - s * 0.1
    w1 = w0 - s * SERVO_HOOK_T
    wx = sorted((w0, w1))
    y0, y1 = ytab[0] + 0.15, ytab[1] - 0.15
    z_root, z_top = -3.8, tab["z"][1] + 2.6
    wall = box(*wx, y0, y1, z_root, z_top)
    catch = tab["z"][1] + 0.1
    barb = xz([(w0, catch), (w0 + s * SERVO_BARB, catch), (w0 + s * SERVO_BARB, catch + 0.5),
               (w0, catch + 0.5 + SERVO_BARB)], y0, y1)
    # room behind the wall to bend away from the tab, down into the slab
    rx = sorted((w1 - s * (SERVO_BARB + 0.2), w0 + s * 0.3))
    relief = box(rx[0], rx[1], y0 - 0.3, y1 + 0.3, z_root, 0.3)
    side = []
    # end stop at the tab's outer end
    outer_front = ytab[0] < 60
    ey = (ytab[0] - 1.6, ytab[0] - 0.1) if outer_front else (ytab[1] + 0.1, ytab[1] + 1.6)
    ex = sorted((tab["x"][0] + 0.1, tab["x"][1]))
    stop = box(ex[0], ex[1], ey[0], ey[1], 0.15, 12.0)
    return wall, barb, [relief] + side, stop


def base() -> cq.Shape:
    """#193's Base with open-top seats for the plate's hinge pins, a pocket in each seat for the hinge cap's
    barb, lead-ins along the towers' tops, and two channels with hooks for each servo's tabs."""
    b = level("base")
    y0, z0 = HINGE
    for side, (x0, x1) in TOWERS.items():
        xc = (x0 + x1) / 2
        b = cut(b, box(x0 - 1, x1 + 1, y0 - SEAT_W / 2, y0 + SEAT_W / 2, z0, 52),
                cyl("x", x0 - 1, x1 + 1, HINGE, SEAT_W / 2))
        # a 45 degree funnel at the top of the seat
        b = cut(b, yz([(y0 - SEAT_W / 2 - 1.5, 46.5), (y0 - SEAT_W / 2, 45.0), (y0 + SEAT_W / 2, 45.0),
                       (y0 + SEAT_W / 2 + 1.5, 46.5), (y0 + SEAT_W / 2 + 1.5, 47.5), (y0 - SEAT_W / 2 - 1.5, 47.5)],
                      x0 - 1, x1 + 1))
        # the cap's barb catches in this pocket in the seat's back wall; a 2 mm hole from the tower's
        # back face lets a person push the barb out to take the cap off
        b = cut(b, box(xc - CAP_W / 2 - 0.2, xc + CAP_W / 2 + 0.2, y0 - SEAT_W / 2 - 0.9, y0 - SEAT_W / 2 + 0.05,
                       41.9, 43.65),
                cyl("y", 30.0, y0 - SEAT_W / 2, (xc, 42.8), 1.0))
        # lead-ins along both top edges, for the plate's gear and knuckle coming down either side
        for xe, s in ((x0, 1), (x1, -1)):
            b = cut(b, prism([(xe - s * 0.01, 30.0, 46.5), (xe + s * TOWER_EDGE, 30.0, 46.5),
                              (xe - s * 0.01, 30.0, 46.4 - TOWER_EDGE - 0.01)], (0, 40.0, 0)))
    # the right tower's inner face comes in 0.3 mm, so the plate's knuckle clears it by 0.44 mm (0.14 now)
    b = cut(b, box(TOWERS["right"][0] - 0.5, TOWERS["right"][0] + 0.3, 15.0, 75.0, 0.25, 50.0))
    # the servos' channels and hooks
    for name, tab in servo_tabs().items():
        for ytab in tab["y"]:
            wall, barb, reliefs, stop = _servo_hook(tab, ytab)
            b = cut(b, *reliefs)
            b = fuse(b, wall, barb, stop)
    return b


def hinge_cap(side: str) -> cq.Shape:
    """A cap pushed down into the top of each tower's seat, over the plate's pin. A rigid front tongue and
    a flexing back prong go down the seat; the prong's barb snaps into the pocket in the seat's back wall.
    It holds the pin down against the gears' separating force. Print in PETG, lying on its side."""
    x0, x1 = TOWERS[side]
    xc = (x0 + x1) / 2
    y0, z0 = HINGE
    yb, yf = y0 - SEAT_W / 2, y0 + SEAT_W / 2           # the seat's back and front walls
    zt = 46.45                                           # the towers' top
    bottom = z0 + PIN_R + 0.1                            # 0.1 mm over the pin
    w0, w1 = xc - CAP_W / 2, xc + CAP_W / 2
    block = box(xc - 5.7, xc + 5.7, yb - 6.0, yf + 0.7, zt, zt + 9.5)
    front = box(w0, w1, yf - 3.1, yf - 0.1, bottom, zt + 0.5)
    prong_back, prong_front = yb + 0.1, yb + 2.1
    # a cavity in the block around the prong, so it bends from the block's top
    cavity = box(w0 - 0.4, w1 + 0.4, yb - 0.6, prong_front + 0.9, zt - 0.1, zt + 7.5)
    prong = box(w0, w1, prong_back, prong_front, bottom, zt + 9.0)
    barb = yz([(prong_back, 43.55), (prong_back - 0.8, 43.55), (prong_back - 0.8, 42.95), (prong_back, 42.15)], w0, w1)
    c = cut(block, cavity)
    return fuse(c, front, prong, barb)


# ----------------------------------------------------------------------------- the tapper
def tap_collar() -> cq.Shape:
    """#193's tap collar with two pegs where its two M3 x 5 screws were. The solenoid's yoke presses onto
    them by its own M3 holes, so it sits exactly where the screws held it. Lead-ins on the bore's ends."""
    c = level("tap-collar")
    pegs = []
    for x, z in COLLAR_HOLES:
        pegs.append(cyl("y", FLANGE_Y[0], FLANGE_Y[1], (x, z), 1.75))          # fill the screw hole
        pegs.append(cyl("y", FLANGE_Y[0] + 0.3, FLANGE_Y[1] + 1.4, (x, z), PEG_R))
        pegs.append(cq.Solid.makeCone(PEG_R, 0.6, 0.8, cq.Vector(x, FLANGE_Y[1] + 1.4, z), cq.Vector(0, 1, 0)))
    c = fuse(c, *pegs)
    # 0.5 mm 45 degree lead-in at each end of the bore (r 12.7), so it finds the tube
    for ye, s in ((-7.15, 1), (9.85, -1)):
        c = cut(c, cq.Solid.makeCone(12.7 + 0.5 + 0.01, 12.7 - 0.01, 0.51, cq.Vector(AUGER_X, ye - s * 0.01, AUGER_Z),
                                     cq.Vector(0, s, 0)))
    return c


# ----------------------------------------------------------------------------- the auger's cap and support sleeve
def cap() -> cq.Shape:
    """#193's auger cap, thread unchanged, with two lugs to grip it by."""
    c = level("cap")
    bb = c.BoundingBox()
    xc, zc = (bb.xmin + bb.xmax) / 2, (bb.zmin + bb.zmax) / 2     # the cap's own axis (0.7 mm off the auger's in #193's CAD)
    y0, y1 = bb.ymin, bb.ymin + 14.0
    lugs = [box(xc + 14.0, xc + 17.0, y0, y1, zc - 4, zc + 4), box(xc - 17.0, xc - 14.0, y0, y1, zc - 4, zc + 4)]
    return fuse(c, *lugs)


def auger_gear_span():
    """The 44T gear's y range on the auger, from sections."""
    m = d.placed_at("auger")
    ys = np.arange(-30, 5, 0.1)
    on = []
    for y in ys:
        s = m.section(plane_origin=[0, y, 0], plane_normal=[0, 1, 0])
        if s is not None and s.bounds[1][0] - s.bounds[0][0] > 40:
            on.append(y)
    return float(min(on)), float(max(on))


def auger_sleeve() -> cq.Shape:
    """A sleeve printed round each auger (standing on its outlet end), holding up the 44T gear's outlet-side
    face 0.2 mm below it. It slides off over the outlet end. Level frame."""
    g0, g1 = auger_gear_span()
    top = g1 + 0.2                                  # the gear's outlet-side face, plus the gap
    y_out = 70.18
    ri, rw = 13.0, 1.2
    tube = cyl("y", top, y_out, (AUGER_X, AUGER_Z), ri + rw).cut(cyl("y", top - 1, y_out + 1, (AUGER_X, AUGER_Z), ri))
    flare = cq.Solid.makeCone(23.2, ri + rw, 23.2 - ri - rw, cq.Vector(AUGER_X, top, AUGER_Z), cq.Vector(0, 1, 0))
    flare = flare.cut(cyl("y", top - 1, top + 30, (AUGER_X, AUGER_Z), ri))
    foot = cyl("y", y_out - 1.2, y_out, (AUGER_X, AUGER_Z), 24.0).cut(cyl("y", y_out - 2, y_out + 1, (AUGER_X, AUGER_Z), ri))
    return fuse(one(tube), one(flare), one(foot))


# ----------------------------------------------------------------------------- pinions
def servo_pinion() -> cq.Shape:
    """#193's 14T servo pinion with a socket for the servo's 25T spline, 4.7 mm deep, pressed on (the
    plastic broaches the spline). The M3 hole through stays. In servo-pinion-2's level placement."""
    p = level("servo-pinion-2")
    x1 = GEARS["right"][1]
    sock = cyl("x", x1 - SOCKET_D, x1 + 0.1, (59.643, 10.185), SOCKET_R)
    lead = cq.Solid.makeCone(SOCKET_R, SOCKET_R + 0.5, 0.5, cq.Vector(x1 - 0.5, 59.643, 10.185), cq.Vector(1, 0, 0))
    return cut(p, sock, lead)


def stepper_pinion_20t() -> trimesh.Trimesh:
    """PR #170's 20T pinion with a 45 degree lead-in at its D-bore, own frame (bore along z, entry at z = 0)."""
    m = trimesh.load(PINION_20T, force="mesh")
    top = m.bounds[1][2]
    for flip in (False, True):
        cone = trimesh.creation.cone(radius=4.2, height=4.2, sections=96)   # 45 degrees, 0.7 mm at the bore
        cone.apply_transform(trimesh.transformations.translation_matrix([0, 0, -1.0]))
        if flip:
            cone.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1, 0, 0]))
            cone.apply_transform(trimesh.transformations.translation_matrix([0, 0, top]))
        m = m.difference(cone, engine="manifold")
    return m


# ----------------------------------------------------------------------------- build
PARTS = {  # name -> (builder, #193 part whose frame it is exported in, what it replaces)
    "mounting-plate-arm": (plate, "plate", "mounting plate and tap-collar base"),
    "base-arm": (base, "base", "Base"),
    "c-clip-arm-rear": (lambda: c_clip("c-clip-1"), "c-clip-1", "rear C-clip"),
    "c-clip-arm-front": (lambda: c_clip("c-clip-2"), "c-clip-2", "front C-clip"),
    "tap-collar-arm": (tap_collar, "tap-collar", "tap collar"),
    "hinge-cap-left": (lambda: hinge_cap("left"), "base", "new: left hinge cap"),
    "hinge-cap-right": (lambda: hinge_cap("right"), "base", "new: right hinge cap"),
    "auger-cap-arm": (cap, "cap", "auger cap"),
    "servo-pinion-arm": (servo_pinion, "servo-pinion-2", "servo pinions"),
    "auger-sleeve": (auger_sleeve, "auger", "new: print aid round each auger"),
    "gear-cradles": (gear_cradles, "plate", "new: print aid under the plate's gears"),
}


@functools.cache
def build(name: str) -> cq.Shape:
    return PARTS[name][0]()


def export_all() -> dict:
    OUT.mkdir(exist_ok=True)
    info = {}
    for name, (_, frame, what) in PARTS.items():
        s = build(name)
        own = to_own(s, frame)
        cq.exporters.export(cq.Workplane().add(own), str(OUT / f"{name}.step"))
        m = mesh(own)
        m.export(OUT / f"{name}.stl")
        info[name] = dict(replaces=what, frame=f"#193's {frame}", volume_cm3=round(s.Volume() / 1000, 2),
                          watertight=bool(m.is_watertight))
        print(name, info[name], flush=True)
    m = stepper_pinion_20t()
    m.export(OUT / "stepper-pinion-20t-arm.stl")
    info["stepper-pinion-20t-arm"] = dict(replaces="stepper pinion (PR #170's 20T)", frame="its STL's",
                                          volume_cm3=round(m.volume / 1000, 2), watertight=bool(m.is_watertight))
    (OUT / "parts.json").write_text(json.dumps(info, indent=1) + "\n")
    return info


if __name__ == "__main__":
    export_all()
