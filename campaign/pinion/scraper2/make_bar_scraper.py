#!/usr/bin/env python3
"""A second scraper for the A1 mini's prime line, with a round bar for the auger-pickup sleeves
(issue 133, leg 2, 2026-12-31; Sterling's option (b)).

The first scraper stood on two 2 mm strips with a 26 mm block on top. It tipped over when a
sleeve caught the block. This one is built around what the sleeves were made to hold, and
stands on a wide foot.

What the sleeves hold (PR 44's alt_b_sleeves.step, the auger-swap render "cradles: 180 deg each,
2 mm apart"; HISTORY.md): a 25.2 mm bore in each face, centred 17.1 mm above the tips, running
across the sleeves' 48.4 mm width. Flat strips that can clamp a wall: 1.0-3.05 mm above the tip
(the jaw strip, two 19.2 mm pads either side of a 10 mm notch) and 31.15-33.15 mm (the tooth
strip).

The tool, in the gripper's own frame (a = closing line, w = sleeves' width, d = tool axis, down;
origin at the tips' centre):
  - bar: 25.0 mm across, along w, centred 17.1 mm up the axis (-d), 52 mm long; below its
    45-degree tangents it fills in to a V, so it prints without supports;
  - rib: 2.2 mm thick (across a), 48 mm wide (along w), from 34 mm up the axis down to the
    foot. The sleeves stop on it at both strips (2.2 mm apart, a little more than the 2 mm they
    would close to on a 25.2 mm tube), so the rib, not the bar, takes the twist when the blade
    drags and the bar can't roll. Below the tips, where nothing closes on it, it thickens to
    5 mm so it bends less;
  - foot: a slab 3 mm thick, flat on the plate when the arm holds the tool at the scraping
    pose; its front 8 mm tapers to a 0.4 mm edge (flat underneath, bevel on top). That front
    edge is the blade, and it rides on the plate.

Pose: jog.py's IK (pr_kin) at pitch -71.3 deg (the leg-2 pickup; J5's limit out there) and J6
+22.96 deg, tips' centre at plate (90, 5) and H mm above the real plate. There the tool's axes
in plate coordinates are A, W, D below. The foot is horizontal and its edge runs along plate X
at that pose. The arm turns the held tool only about the vertical (J1) while pitch and J6 are
held. So it's printed turned by the pickup spot's J1 minus the scraping spot's (PICK_TURN_DEG),
standing where the arm will pick it up, and comes up off the plate already at the scraping
tilt.
"""
import math
import sys

import numpy as np
import trimesh

# tool axes in plate coordinates at the scraping pose (pr_kin.finger_axes at pitch -71.3, J6
# +22.96, tips at plate (90, 5, model 25.8)); see the README for the run that printed them
A = np.array([-0.083, 0.974, 0.212])   # closing line
W = np.array([0.961, 0.135, -0.241])   # sleeves' width
D = np.array([-0.263, 0.184, -0.947])  # tool axis, out of the gripper
H = 34.0              # tips' centre above the foot's underside, measured vertically (mm)
PICK_TURN_DEG = -6.4  # J1 at the pickup spot (plate 90, 62) minus J1 at the scraping spot

BAR_D, BAR_UP, BAR_LEN = 25.0, 17.1, 52.0
RIB_T, RIB_W, RIB_TOP = 2.2, 48.0, 34.0
FOOT_T, BEVEL_LEN, EDGE_T = 3.0, 8.0, 0.4
LEG_T, LEG_FROM, LEG_FULL = 5.0, 4.0, 7.0  # the rib's thickness below the tips (mm down the tool axis)
FOOT_X = (-36.0, 30.0)   # plate X of the foot, relative to the tips' centre: covers X 68-113 from X 90
FOOT_Y = (-14.0, 22.0)   # plate Y; the front (-Y) is the blade


def orthonormal():
    a = A / np.linalg.norm(A)
    w = W - a * (W @ a)
    w /= np.linalg.norm(w)
    d = np.cross(a, w)       # a x w = d for pr_kin's (along, across, down)
    if d @ D < 0:
        d = -d
    return a, w, d


def tool_to_plate(a, w, d):
    """4x4 that maps tool coordinates (x along a, y along w, z along d) to plate coordinates
    with the tips' centre at the origin."""
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2] = a, w, d
    return T


def bar_profile():
    """The bar's cross-section in the tool's (a, -d) plane: a circle with a V under it."""
    r = BAR_D / 2
    pts = []
    for k in range(0, 73):
        th = math.radians(-45 + 270 * k / 72)        # from -45 deg round over the top to 225
        pts.append((r * math.cos(th), r * math.sin(th)))
    pts.append((0.0, -r * math.sqrt(2)))              # the V's point, under the centre
    return pts


def main(out):
    a, w, d = orthonormal()
    Tp = tool_to_plate(a, w, d)
    # bar: extrude its profile along w. Profile plane coords (p, q) = (along a, up the axis -d)
    prof = trimesh.path.polygons.Polygon(bar_profile())
    bar = trimesh.creation.extrude_polygon(prof, BAR_LEN)   # profile in xy, extruded along z
    # map (x, y, z) -> tool (a = x, -d = y + BAR_UP, w = z - BAR_LEN/2)
    M = np.array([[1, 0, 0, 0],
                  [0, 0, 1, -BAR_LEN / 2],
                  [0, -1, 0, -BAR_UP],
                  [0, 0, 0, 1]], dtype=float)
    bar.apply_transform(M)
    bar.apply_transform(Tp)
    # rib: a slab in the tool's w-d plane, from RIB_TOP up the axis to well below the foot
    # (clipped by the foot's plane below)
    depth = H / max(1e-6, -(d @ np.array([0, 0, 1.0]))) + 10
    rib = trimesh.creation.box(extents=[RIB_T, RIB_W, RIB_TOP + depth])
    rib.apply_translation([0, 0, (depth - RIB_TOP) / 2])
    rib.apply_transform(Tp)
    # the thick lower part, tapered in from the rib's thickness, all of it below the sleeves' tips
    leg_pts = [[sx * t / 2, sy * RIB_W / 2, z] for sx in (-1, 1) for sy in (-1, 1)
               for t, z in ((RIB_T, LEG_FROM), (LEG_T, LEG_FULL), (LEG_T, depth))]
    leg = trimesh.convex.convex_hull(np.array(leg_pts))
    leg.apply_transform(Tp)
    body = trimesh.boolean.union([bar, rib, leg], engine="manifold")
    # cut everything below the foot's top so the foot alone meets the plate
    cut = trimesh.creation.box(extents=[400, 400, 200])
    cut.apply_translation([0, 0, -H - 100 + 0.01])
    body = trimesh.boolean.difference([body, cut], engine="manifold")
    # foot with the bevelled front edge, in plate coordinates (z = -H is the plate)
    x0, x1 = FOOT_X
    y0, y1 = FOOT_Y
    yb = y0 + BEVEL_LEN
    zb, zt, ze = -H, -H + FOOT_T, -H + EDGE_T
    verts = np.array([[x0, y0, zb], [x1, y0, zb], [x1, y1, zb], [x0, y1, zb],
                      [x0, y0, ze], [x1, y0, ze], [x1, yb, zt], [x0, yb, zt],
                      [x1, y1, zt], [x0, y1, zt]])
    foot = trimesh.convex.convex_hull(verts)
    tool = trimesh.boolean.union([body, foot], engine="manifold")
    # print pose: turned by PICK_TURN_DEG about the vertical, foot on z = 0
    R = trimesh.transformations.rotation_matrix(math.radians(PICK_TURN_DEG), [0, 0, 1])
    tool.apply_transform(R)
    tool.apply_translation([0, 0, H])
    print("watertight", tool.is_watertight, "volume cm3", round(tool.volume / 1000, 2),
          "bounds", tool.bounds.round(1).tolist())
    lo = tool.bounds[0]
    print("tips' centre sits at", (-lo[0]).round(1), (-lo[1]).round(1), H,
          "from the part's min corner (x, y) and the plate (z)")
    tool.export(out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "bar_scraper.stl")
