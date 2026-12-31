#!/usr/bin/env python3
"""A small scraper for the A1 mini's prime line (issue 133, 2026-12-31).

Side profile in (y, z), extruded WIDTH mm along x. Printed standing on its two bottom strips,
grip end up, so the arm can pick it up straight off the plate:
  - grip block (top): 26 mm between the jaws (y), 30 mm wide (x), vertical faces z 33..45,
    45-degree chamfers underneath so it prints without supports;
  - stem: 4 mm thick, z 0..22, under the block's middle;
  - blade: 2 mm thick, at 45 degrees, its edge on the plate 22 mm in front of the stem (-y),
    33 mm below the block's vertical faces. Push it toward -y: the edge leads.
"""
import sys
import trimesh
from shapely.geometry import Polygon
from shapely.ops import unary_union

WIDTH = 30.0
T_BLADE = 2.0 * 2 ** 0.5          # horizontal width of a 2 mm slab at 45 degrees
TIP_Y = -22.0
stem = Polygon([(-2, 0), (2, 0), (2, 23), (-2, 23)])
blade = Polygon([(TIP_Y, 0), (TIP_Y + T_BLADE, 0), (-2, -2 - (TIP_Y + T_BLADE)), (-2, -2 - TIP_Y)])
block = Polygon([(-2, 22), (-13, 33), (-13, 45), (13, 45), (13, 33), (2, 22)])
prof = unary_union([stem, blade, block])
m = trimesh.creation.extrude_polygon(prof, WIDTH)        # prism along +z of the polygon's plane
# polygon (u, v) = (y, z), extruded along w: map (u, v, w) -> (x=w, y=u, z=v)
m.vertices = m.vertices[:, [2, 0, 1]]
m.vertices[:, 0] -= WIDTH / 2
if m.volume < 0:
    m.invert()
print("watertight", m.is_watertight, "volume cm3", round(m.volume / 1000, 2), "bounds", m.bounds.round(2).tolist())
m.export(sys.argv[1] if len(sys.argv) > 1 else "scraper.stl")
