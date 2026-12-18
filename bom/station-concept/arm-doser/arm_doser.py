"""The #193 powder doser, changed so the PiPER can build all of it except the soldering and the wiring.

Every change is made in CadQuery on #193's own parts (fetch_193.py writes them to $PD193_DIR), in the
level assembly frame of doser193.py: +x across the doser, +y toward the auger's outlet, +z up, mm, with the
plate level and the auger horizontal. The hinge axis runs along x through (y, z) = (59.2, 37.4).

Nothing that sets how the doser doses moves: every part keeps #193's position, the gears keep their centre
distances, and the solenoid sits where its two screws put it. The stand keeps its brackets, legs and every
adjustment hole; printed push pins go where its bolts went. check_doser.py checks all of that.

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
COLLAR_HOLES = [(-65.618, 44.186), (-44.708, 56.435)]            # (x, z) of the collar flange's two 3.2 mm holes, fitted
FLANGE_Y = (-7.15, -6.0)                    # the collar flange, y
SERVO_TABS = {  # each servo's mounting tabs: x range, the two tabs' y ranges, z range; the post is on the side `post`
    "servo-body-1": dict(x=(47.21, 50.71), y=((42.74, 49.1), (89.1, 95.54)), z=(0.68, 19.68), post=+1),
    "servo-body-2": None,  # measured from the mesh below
}

# ----------------------------------------------------------------------------- design values
PIN_R = 3.0          # the plate's printed hinge pins, radius
PIN_FLAT = 2.55      # ... flat underneath, this far below the axis, so the plate prints flat without supports
SEAT_W = 6.2         # the towers' open-top seats, width (0.1 mm a side around the pin)
CAP_W = 6.0          # the hinge cap's tongue, width along x
CAP_PRONG_T, CAP_BARB = 1.6, 0.6   # the hinge cap's flexing prong: thickness (y) and barb
TOWER_EDGE = 1.2     # 45 degree lead-in along the towers' top edges
HOOK_T, HOOK_W, BARB = 1.2, 12.0, 0.7  # C-clip hooks: thickness (x), width (y, the clip's whole length), barb depth
HOOK_XC = (-22.0, -10.4)               # C-clip hooks, x (5.8 mm either side of the auger's axis)
POCKET_TOP = SLAB_Z[0] + 1.6           # the pocket under the slab that each hook's barb snaps into: its ceiling
HOOK_CATCH = POCKET_TOP - 0.25         # the barb's top, 0.25 mm under the ceiling, which prints as an overhang
HOOK_GAP = 0.4                         # the clip's relief, this far outside each hook
SERVO_HOOK_T, SERVO_BARB = 1.2, 1.3    # servo channel hooks. The wall clears the case's mid-height rib by 0.1 mm; the
                                       # rib stands 0.5 mm proud of the tab, so the barb overlaps the tab's top by 0.7
SERVO_CATCH = 0.15                     # the barb's underside, this far over the tab's top
PEG_R = 1.2                            # solenoid pegs: 2.4 mm, a slip fit in the ears' M3 threads (minor diameter 2.46)
PEG_KEEP = 0.35                        # the second peg is a diamond, 0.7 mm across along the line between the pegs
HOVER = 2.5                            # the solenoid slides in this far above its seat, then drops onto the pegs
STRAP_T, STRAP_W, STRAP_BARB = 1.5, 6.0, 0.7   # solenoid strap: leg thickness, width, barb (catch under the flange)
CLIP_T, CLIP_BARB = 1.2, 0.45             # collar clip: leg thickness, barb (0.6 would take 16 N to push on)
CLIP_CLOSE = (0.0, 0.3, 0.6)           # collar clip sizes: how much each closes the collar's split, mm
SOCKET_R, SOCKET_D = 2.8, 4.7          # servo pinion's socket for the 25T spline (self-broaching), radius and depth
SPIN_R, SPIN_SLOT, SPIN_BARB = 3.4, 2.4, 0.4   # stand pins: shank radius (the holes are 7.0), split, barb
STAND_HOLE_R = 3.5                     # #193's stand holes, 7.0 mm
SPIN_HEAD = (6.0, 2.0)                 # stand pins' head: radius, thickness
SPIN_ROOT = 1.5                        # the split ends this far below the head, so the shortest pin goes in at 12 N
BACK_SINK = 2.2                        # counterbores in the Base's top at the back bracket's holes, under the plate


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
                   (face + s * BARB, HOOK_CATCH), (face, HOOK_CATCH)], yc - HOOK_W / 2, yc + HOOK_W / 2)
        flex = BARB + 0.2                           # room for the arm to bend inward as the barb passes
        r0, r1 = sorted((face + s * 0.1, inner - s * flex))
        # in the clip, 0.4 mm clear outside the arm: the clip prints on its side, so this gap is in the layers,
        # and at 0.1 mm the arm's and the clip's beads would fuse
        q0, q1 = sorted((face + s * HOOK_GAP, inner - s * flex))
        relief = box(q0, q1, yc - HOOK_W / 2 - 0.15, yc + HOOK_W / 2 + 0.15, SLAB_Z[1] - 0.2, 20.0)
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
    flat = box(-200, 200, y0 - 5, y0 + 5, z0 - PIN_FLAT, z0 + 5)
    p = fuse(p, cyl("x", GEARS["left"][0], KNUCKLES["left"][1], HINGE, PIN_R).intersect(flat),
             cyl("x", KNUCKLES["right"][0], GEARS["right"][1], HINGE, PIN_R).intersect(flat))
    # 45 degree web under each knuckle's head, from its front down to its strut (0.2 mm below the head's lowest point)
    web = [(49.3, 19.8), (52.0, 30.0), (60.0, 36.0), (67.3, 37.8)]
    for x0, x1 in KNUCKLES.values():
        p = fuse(p, yz(web, x0, x1))
    # the tap-collar base, printed with the plate, its two screw holes filled
    p = fuse(p, level("tap-collar-base"), cyl("z", SLAB_Z[0], 22.2, (-40.2, 0.9), 1.85),
             cyl("z", SLAB_Z[0], 29.18, (7.8, 0.9), 1.85))
    # #193's CAD draws the collar's lower ear 2-3 mm into the base, so as drawn the auger and tapper couldn't go down
    # into their clips: the base gets a pocket 0.3 mm clear of the collar, open upward. It is still the collar's stop
    p = cut(p, *collar_pocket())
    # slots through the slab for the C-clips' hooks, with a pocket underneath for each barb
    for yc in CLIP_Y.values():
        for _, _, _, slot, pocket in _hook_geometry(yc):
            p = cut(p, slot, pocket)
    return p


def collar_pocket() -> list[cq.Shape]:
    """The tap collar's lower part (below z 26), 0.3 mm clear all round and swept straight up, as a solid to cut
    from the plate's copy of the collar's base. Level frame."""
    import shapely
    from shapely import affinity
    col = d.placed_at("tap-collar", 0.0)
    out = []
    for y0, y1 in (FLANGE_Y, (FLANGE_Y[1], 9.85)):          # the flange, then the rest of the collar
        polys = []
        for y in np.linspace(y0 + 0.05, y1 - 0.05, 6):
            for e in col.section(plane_origin=[0, y, 0], plane_normal=[0, 1, 0]).discrete:
                polys.append(shapely.Polygon(e[:, [0, 2]]).buffer(0))
        u = shapely.unary_union(polys).intersection(shapely.box(-200, -50, 200, 26.0)).buffer(0.3)
        for g in getattr(u, "geoms", [u]):
            h = shapely.unary_union([g, affinity.translate(g, 0, 40.0)]).convex_hull
            out.append(xz(list(h.exterior.coords)[:-1], y0 - 0.3, y1 + 0.3))
    return out


def gear_cradles() -> cq.Shape:
    """Two blocks printed under the plate's tilt gears (the plate printed flat), 0.2 mm clear of the teeth, and in
    front of them up to the gears' axis, so the gears lift straight out.
    The lowest teeth are the ones that mesh, so nothing can be added to the plate under them; these hold
    them up while they print, and stay on the bed when the plate comes off. Level frame."""
    y0, z0 = HINGE
    r_tip = 19.5 + 0.2
    blocks = []
    for x0, x1 in GEARS.values():
        b = box(x0 + 0.3, x1 - 0.3, y0 - 13.0, y0, SLAB_Z[0], z0 - 6.0).fuse(
            box(x0 + 0.3, x1 - 0.3, y0 - 0.01, y0 + 22.0, SLAB_Z[0], z0))      # in front, up to the axis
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
    catch = tab["z"][1] + SERVO_CATCH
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
        # a 45 degree gusset under the head's front, tangent to it, so the Base prints posts-up without supports
        arc = [(y0 + 8.9 * np.cos(t), z0 + 8.9 * np.sin(t)) for t in np.radians(np.linspace(-45, -90, 7))]
        b = fuse(b, yz([(57.0, 22.4), (65.75, 31.15), *arc, (58.6, 26.5)], x0, x1))
        # lead-ins along both top edges, for the plate's gear and knuckle coming down either side
        for xe, s in ((x0, 1), (x1, -1)):
            b = cut(b, prism([(xe - s * 0.01, 30.0, 46.5), (xe + s * TOWER_EDGE, 30.0, 46.5),
                              (xe - s * 0.01, 30.0, 46.4 - TOWER_EDGE - 0.01)], (0, 40.0, 0)))
    # the right tower's inner face comes in 0.3 mm, so the plate's knuckle clears it by 0.44 mm (0.14 now)
    b = cut(b, box(TOWERS["right"][0] - 0.5, TOWERS["right"][0] + 0.3, 15.0, 75.0, 0.25, 50.0))
    # counterbores at the back bracket's eight holes, so the stand pins' heads sit below the Base's top: the plate's
    # slab is 2.0 mm over it there when level, and rests on it 1 degree further (#193's bolt heads would be in its way)
    for x, y in BACK_HOLES:
        b = cut(b, cyl("z", BASE_TOP - BACK_SINK, BASE_TOP + 1.0, (x, y), SPIN_HEAD[0] + 0.3))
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
    It holds the pin down against the gears' separating force. Print in PETG, lying on its -x side (flush with the
    tongue), so the prong flexes in the layers and nothing overhangs."""
    x0, x1 = TOWERS[side]
    xc = (x0 + x1) / 2
    y0, z0 = HINGE
    yb, yf = y0 - SEAT_W / 2, y0 + SEAT_W / 2           # the seat's back and front walls
    zt = 46.45                                           # the towers' top
    bottom = z0 + PIN_R + 0.1                            # 0.1 mm over the pin
    w0, w1 = xc - CAP_W / 2, xc + CAP_W / 2
    block = box(w0, xc + 5.7, yb - 6.0, yf + 0.7, zt, zt + 9.5)        # flush with the tongue on its -x side
    front = box(w0, w1, yf - 3.1, yf - 0.1, bottom, zt + 0.5)
    prong_back, prong_front = yb + 0.1, yb + 0.1 + CAP_PRONG_T
    # a cavity in the block around the prong, so it bends from the block's top
    # (open on the -x face, so the prong stands on the bed when the cap prints on that face)
    cavity = box(w0 - 0.01, w1 + 0.4, yb - 0.6, prong_front + 0.9, zt - 0.1, zt + 7.5)
    prong = box(w0, w1, prong_back, prong_front, bottom, zt + 9.0)
    barb = yz([(prong_back, 43.55), (prong_back - CAP_BARB, 43.55), (prong_back - CAP_BARB, 42.95),
               (prong_back, 42.95 - CAP_BARB)], w0, w1)
    c = cut(block, cavity)
    return fuse(c, front, prong, barb)


# ----------------------------------------------------------------------------- the tapper
def tap_collar() -> cq.Shape:
    """#193's tap collar with two pegs where its two M3 x 5 screws were. The solenoid's ears drop onto them by
    their own M3 holes, so it sits where the screws held it, and a strap (solenoid_strap) holds it there. The
    plunger's window runs on HOVER mm toward the outlet so the solenoid can slide in with its plunger in place.
    Grooves in the clamp ears take the collar clip's barbs. Lead-ins on the bore's ends."""
    c = level("tap-collar")
    pegs = []
    (xa, za), (xb, zb) = COLLAR_HOLES
    u = np.array([xb - xa, zb - za]) / np.hypot(xb - xa, zb - za)      # along the line from peg A to peg B
    for k, (x, z) in enumerate(COLLAR_HOLES):
        pegs.append(cyl("y", FLANGE_Y[0], FLANGE_Y[1], (x, z), 1.75))          # fill the screw hole
        peg = cyl("y", FLANGE_Y[0] + 0.3, FLANGE_Y[1] + 1.4, (x, z), PEG_R)
        tip = cq.Solid.makeCone(PEG_R, 0.6, 0.8, cq.Vector(x, FLANGE_Y[1] + 1.4, z), cq.Vector(0, 1, 0))
        if k == 1:
            # peg B is a diamond, cut to 0.7 mm along the line between the pegs: it locates only across
            # that line, so in a tapped M3 ear (2.46 mm) the ears' spacing may differ from the pegs' by up to
            # 0.09 mm either way. In #193's CAD they differ by 0.04
            keep = PEG_KEEP
            ang = np.degrees(np.arctan2(u[1], u[0]))
            for sgn in (1, -1):
                f = box(-5, 5, FLANGE_Y[1] + 0.05, FLANGE_Y[1] + 3.0, -5, 5)
                f = f.rotate(cq.Vector(0, 0, 0), cq.Vector(0, -1, 0), ang)
                c0 = np.array([x, z]) + sgn * u * (keep + 5.0)
                f = f.translate(cq.Vector(c0[0], 0, c0[1]))
                peg, tip = peg.cut(f), tip.cut(f)
        pegs += [peg, tip]
    c = fuse(c, *pegs)
    # 0.5 mm 45 degree lead-in at each end of the bore (r 12.7), so it finds the tube
    for ye, s in ((-7.15, 1), (9.85, -1)):
        c = cut(c, cq.Solid.makeCone(12.7 + 0.5 + 0.01, 12.7 - 0.01, 0.51, cq.Vector(AUGER_X, ye - s * 0.01, AUGER_Z),
                                     cq.Vector(0, s, 0)))
    return cut(c, window_slot(), *ear_cuts())


# ----------------------------------------------------------------------------- the solenoid's seat, slot and strap
U2 = np.array([0.949, -0.314]) / np.hypot(0.949, -0.314)   # (x, z) along the plunger, toward the tube
W2 = np.array([-U2[1], U2[0]])                              # (x, z) across it, upward
E_U, E_W, E_Y = np.array([U2[0], 0, U2[1]]), np.array([W2[0], 0, W2[1]]), np.array([0.0, 1.0, 0.0])
YOKE_HOLES = [(-65.624, 44.156), (-44.702, 56.464)]          # the ears' M3 holes in #193's CAD, (x, z): circles fitted at
                                                            # y -5.6, 3.06 mm. Within 0.03 mm of COLLAR_HOLES
WINDOW = dict(y=1.35, r=3.45)                               # the collar's window for the plunger: a 6.9 mm bore along it


def frame(origin, ex, ey, ez) -> np.ndarray:
    m = np.eye(4)
    m[:3, 0], m[:3, 1], m[:3, 2], m[:3, 3] = ex, ey, ez, origin
    return m


SOL = frame((0, 0, 0), E_U, E_Y, E_W)     # local (u, y, w) -> level; right-handed since E_U x E_Y = E_W


def solenoid_seat() -> np.ndarray:
    """Where the solenoid sits once it is on the pegs: where #193 has it. Its ears' holes are within 0.03 mm of the
    collar's (YOKE_HOLES, COLLAR_HOLES), so on pegs in the collar's holes it doesn't move."""
    (ax_, az), (bx, bz) = COLLAR_HOLES
    (cx, cz), (dx, dz) = YOKE_HOLES
    assert max(np.hypot(ax_ - cx, az - cz), np.hypot(bx - dx, bz - dz)) < 0.05, "the solenoid's holes moved"
    return np.eye(4)


@functools.cache
def _seated_yoke():
    yk = d.placed_at("solenoid-yoke", 0.0).copy()
    yk.apply_transform(solenoid_seat())
    P = yk.vertices[:, [0, 2]]
    return dict(u=((P @ U2).min(), (P @ U2).max()), w=((P @ W2).min(), (P @ W2).max()),
                y=(float(yk.bounds[0][1]), float(yk.bounds[1][1])))


def _flange_edges(u0: float, u1: float) -> tuple[float, float]:
    """The collar flange's two long edges, as w, over the strip u0..u1."""
    import shapely
    sec = d.placed_at("tap-collar", 0.0).section(plane_origin=[0, -6.5, 0], plane_normal=[0, 1, 0])
    poly = shapely.unary_union([shapely.Polygon(e[:, [0, 2]]) for e in sec.discrete]).buffer(0)
    q = poly.intersection(shapely.Polygon([u * U2 + w * W2 for u, w in ((u0, -200), (u1, -200), (u1, 200), (u0, 200))]))
    pts = np.vstack([np.array(g.exterior.coords) for g in getattr(q, "geoms", [q])])
    return float((pts @ W2).min()), float((pts @ W2).max())


def window_slot() -> cq.Shape:
    """The collar's window, run on HOVER mm toward the outlet, so the solenoid can slide in along its plunger
    with the plunger already in it, HOVER mm above its seat, and then drop onto the pegs."""
    w_ax = np.array([AUGER_X, AUGER_Z]) @ W2       # the plunger's line passes through the auger's axis
    u_ax = np.array([AUGER_X, AUGER_Z]) @ U2
    u0, u1 = u_ax - 27.0, u_ax - 11.0             # from outside the collar's body to inside its bore
    r = WINDOW["r"] + 0.1
    sl = fuse(cyl("x", u0, u1, (WINDOW["y"], w_ax), r), cyl("x", u0, u1, (WINDOW["y"] + HOVER, w_ax), r),
              box(u0, u1, WINDOW["y"], WINDOW["y"] + HOVER, w_ax - r, w_ax + r))
    return sl.moved(loc(SOL))


def solenoid_strap() -> cq.Shape:
    """A printed strap over the solenoid's yoke. Its legs pass the collar flange's two long edges and catch behind
    the flange, so the solenoid can't peel off the pegs when it taps. The arm pushes it straight down onto the
    flange, like the clips. Print it lying on its side (PETG), so its legs flex in the layers."""
    yk = _seated_yoke()
    uc = 0.5 * sum(yk["u"])
    u0, u1 = uc - STRAP_W / 2, uc + STRAP_W / 2
    w_lo, w_hi = _flange_edges(u0 - 0.5, u1 + 0.5)
    yb0 = yk["y"][1] + 0.1                       # 0.1 mm over the yoke's far plate
    yb1 = yb0 + 2.0
    catch = FLANGE_Y[0] - 0.1                    # 0.1 mm behind the flange
    bot = catch - 0.2 - STRAP_BARB
    gap = 0.1
    parts = [yz([(yb0, w_lo - gap - STRAP_T), (yb1, w_lo - gap - STRAP_T), (yb1, w_hi + gap + STRAP_T),
                 (yb0, w_hi + gap + STRAP_T)], u0, u1)]
    for wf, sg in ((w_hi + gap, 1), (w_lo - gap, -1)):          # each leg's inner face, and which way is outward
        parts.append(yz([(bot, wf), (yb1, wf), (yb1, wf + sg * STRAP_T), (bot, wf + sg * STRAP_T)], u0, u1))
        parts.append(yz([(catch, wf), (catch, wf - sg * STRAP_BARB), (catch - 0.2, wf - sg * STRAP_BARB),
                         (bot, wf)], u0, u1))
    return fuse(*parts).moved(loc(SOL))


# ----------------------------------------------------------------------------- the collar clip (the clamp screw)
EAR_O = np.array([-11.2, 49.14])                  # (x, z): the right ear's inner face, at the bore
EAR_N, EAR_T = -U2, W2                            # across the split (toward the left ear), and out along the ears
EAR_A = (-5.8, 8.0)                               # the ears' outer faces, along EAR_N
EAR_TOP = 13.3                                    # the ears' tops, along EAR_T
EAR = frame((EAR_O[0], 0, EAR_O[1]), np.array([EAR_N[0], 0, EAR_N[1]]), np.array([EAR_T[0], 0, EAR_T[1]]), E_Y)
COLLAR_CLIP_Y = (-1.65, 4.35)                     # the clip's length along the auger (the collar's middle)
GROOVE_B = (4.0, 5.0)                             # the grooves in the ears' outer faces that the clip's barbs catch


def _xy(pts, z0, z1) -> cq.Solid:
    return cq.Workplane("XY").workplane(offset=z0).polyline(pts).close().extrude(z1 - z0).val()


def ear_cuts() -> list[cq.Shape]:
    """Cut from the collar: a groove in each ear's outer face for the clip's barbs, and a 45 degree lead-in along
    each ear's outer top edge."""
    (ar, al), g = EAR_A, CLIP_BARB + 0.1
    y0, y1 = COLLAR_CLIP_Y[0] - 0.1, COLLAR_CLIP_Y[1] + 0.1
    cuts = [_xy([(ar - 1, GROOVE_B[0]), (ar + g, GROOVE_B[0]), (ar + g, GROOVE_B[1]), (ar - 1, GROOVE_B[1])], y0, y1),
            _xy([(al + 1, GROOVE_B[0]), (al - g, GROOVE_B[0]), (al - g, GROOVE_B[1]), (al + 1, GROOVE_B[1])], y0, y1),
            _xy([(ar - 0.01, EAR_TOP - 0.6), (ar - 0.01, EAR_TOP + 0.01), (ar + 0.6, EAR_TOP + 0.01)], -8, 11),
            _xy([(al + 0.01, EAR_TOP - 0.6), (al + 0.01, EAR_TOP + 0.01), (al - 0.6, EAR_TOP + 0.01)], -8, 11)]
    return [c.moved(loc(EAR)) for c in cuts]       # four separate solids: fuse() would keep only the largest


def collar_clip(close: float = 0.0) -> cq.Shape:
    """A printed U over the collar's two ears, in place of the M3 x 20 clamp screw and locknut: it holds the split at
    its printed width (or closes it by `close` mm), as the screw did once tightened. The arm pushes it straight down
    over the ears; a barb on each leg snaps into a groove in the ear. Print it flat (PETG), legs flexing in the layers."""
    (ar, al) = EAR_A
    gap = 0.05
    ir, il = ar - gap + close / 2, al + gap - close / 2      # the legs' inner faces
    b0, b1 = EAR_TOP + 0.3, EAR_TOP + 0.3 + 1.8
    catch = GROOVE_B[1] - 0.05
    bot = catch - 0.15 - CLIP_BARB - 0.45
    y0, y1 = COLLAR_CLIP_Y
    parts = [_xy([(ir - CLIP_T, b0), (il + CLIP_T, b0), (il + CLIP_T, b1), (ir - CLIP_T, b1)], y0, y1),
             _xy([(ir - CLIP_T, bot), (ir, bot), (ir, b1), (ir - CLIP_T, b1)], y0, y1),
             _xy([(il, bot), (il + CLIP_T, bot), (il + CLIP_T, b1), (il, b1)], y0, y1),
             _xy([(ir, catch), (ir + CLIP_BARB, catch), (ir + CLIP_BARB, catch - 0.15), (ir, catch - 0.15 - CLIP_BARB)],
                 y0, y1),
             _xy([(il, catch), (il - CLIP_BARB, catch), (il - CLIP_BARB, catch - 0.15), (il, catch - 0.15 - CLIP_BARB)],
                 y0, y1)]
    return fuse(*parts).moved(loc(EAR))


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


# ----------------------------------------------------------------------------- the stand's push pins
BASE_TOP = 0.18                                      # the Base's top face, z
BACK_HOLES = [(x, y) for x in (-36.391, 3.609) for y in (-50.407, -40.407, -30.407, -20.407)]
# every stand joint as #193 bolts it: where the pin's head sits, which way the pin goes in, and how far through.
# The legs are drawn 0.5 mm off their brackets' walls; a bolt pulls them against the wall, and so do these pins.
STAND_JOINTS = {
    "side-a front": ((60.809, 21.093, 10.185), (0, 0, -1), 16.0),    # bracket arm 10 + the Base's ear 6
    "side-a back": ((60.809, 117.093, 10.185), (0, 0, -1), 16.0),
    "side-b front": ((-93.591, 21.093, 10.185), (0, 0, -1), 16.0),
    "side-b back": ((-93.591, 117.093, 10.185), (0, 0, -1), 16.0),
    "back left": ((-36.38, -30.407, BASE_TOP - BACK_SINK), (0, 0, -1), 13.8),   # the Base 6 - 2.2 + the rail 10
    "back right": ((3.609, -30.407, BASE_TOP - BACK_SINK), (0, 0, -1), 13.8),
    "leg 1 front": ((115.11, 44.593, -7.315), (-1, 0, 0), 15.5),     # bracket wall 6 + leg 9.5
    "leg 1 back": ((115.11, 84.593, -7.315), (-1, 0, 0), 15.5),
    "leg 2 front": ((-147.91, 44.593, -7.315), (1, 0, 0), 15.5),
    "leg 2 back": ((-147.91, 84.593, -7.315), (1, 0, 0), 15.5),
    "leg 3 left": ((-36.38, -223.31, -23.315), (0, 1, 0), 15.5),
    "leg 3 right": ((3.62, -223.31, -23.315), (0, 1, 0), 15.5),
}
LEG_SHIFT = {"leg-1": (0.5, 0, 0), "leg-2": (-0.5, 0, 0), "leg-3": (0, -0.5, 0)}   # against the wall, as bolted


def stand_pin(grip: float) -> cq.Shape:
    """A printed push pin in place of a stand bolt and its nut, for #193's 7 mm holes. Own frame: the head's underside
    at z = 0, the pin going in along -z, split in the y = 0 plane so its two prongs flex along y. The barbs catch 0.1 mm
    past the far face. Print it standing on its head (PETG); the barbs' 0.4 mm catch faces overhang no more than a bead."""
    tip = -(grip + 1.5)
    zc = -(grip + 0.1)
    head = cyl("z", 0.0, SPIN_HEAD[1], (0, 0), SPIN_HEAD[0])
    shank = cyl("z", tip + 0.6, 0.01, (0, 0), SPIN_R)
    nose = cq.Solid.makeCone(SPIN_R - 0.6, SPIN_R, 0.6, cq.Vector(0, 0, tip), cq.Vector(0, 0, 1))
    r, b = SPIN_R, SPIN_BARB
    ring = [(r - 1.0, zc), (r + b, zc), (r + b, zc - 0.3), (r, zc - 0.3 - b), (r - 1.0, zc - 0.3 - b)]
    barbs = []
    # each barb's outside is the hole's own circle, moved out along y by the barb's reach past the hole (0.3 mm), so
    # the prong bends the same 0.3 mm to pass whichever part of the barb meets the hole's edge
    ecc = r + b - STAND_HOLE_R
    for sg in (1, -1):        # a barb on each prong
        pr = prism([(-5.0, sg * y, z) for y, z in ring], (10.0, 0, 0))
        barbs.append(pr.intersect(cyl("z", tip - 1, 0, (0, sg * ecc), STAND_HOLE_R)))
    pin = fuse(head, shank, nose, *barbs)
    slot = fuse(box(-5, 5, -SPIN_SLOT / 2, SPIN_SLOT / 2, tip - 1, -SPIN_ROOT),
                cyl("x", -5, 5, (0, -SPIN_ROOT), SPIN_SLOT / 2))
    return cut(pin, slot)


def stand_pin_place(joint: str) -> np.ndarray:
    """The pin's own frame -> its place in the level frame at `joint`. Horizontal pins are turned so their split is
    vertical: the leg's weight then loads both prongs across, and can't close the split."""
    p, v, _ = STAND_JOINTS[joint]
    ez = -np.asarray(v, float)
    ey = np.array([0.0, 1.0, 0.0]) if abs(ez[2]) > 0.9 else np.cross(ez, [0.0, 0.0, 1.0])
    ey /= np.linalg.norm(ey)
    return frame(p, np.cross(ey, ez), ey, ez)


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
    "solenoid-strap": (solenoid_strap, "tap-collar", "new: holds the solenoid on (with the pegs, its 2 M3 x 5 screws)"),
    "collar-clip": (collar_clip, "tap-collar", "new: the collar's M3 x 20 clamp screw and locknut"),
    "auger-sleeve": (auger_sleeve, "auger", "new: print aid round each auger"),
    "gear-cradles": (gear_cradles, "plate", "new: print aid under the plate's gears"),
    "stand-pin-16": (lambda: stand_pin(16.0), None, "new: 4 of them, the side brackets' bolts and nuts into the Base"),
    "stand-pin-15.5": (lambda: stand_pin(15.5), None, "new: 6 of them, the legs' bolts and nuts"),
    "stand-pin-13.8": (lambda: stand_pin(13.8), None, "new: 2 of them, the back bracket's bolts and nuts into the Base"),
}


@functools.cache
def build(name: str) -> cq.Shape:
    return PARTS[name][0]()


def export_all() -> dict:
    OUT.mkdir(exist_ok=True)
    info = {}
    for name, (_, frame, what) in PARTS.items():
        s = build(name)
        own = to_own(s, frame) if frame else s
        cq.exporters.export(cq.Workplane().add(own), str(OUT / f"{name}.step"))
        m = mesh(own)
        m.export(OUT / f"{name}.stl")
        info[name] = dict(replaces=what, frame=f"#193's {frame}" if frame else "its own: the head's underside at z = 0, going in along -z",
                          volume_cm3=round(s.Volume() / 1000, 2),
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
