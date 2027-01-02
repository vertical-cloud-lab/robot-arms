"""Copies of the servo pinion (powder-doser 79c8f32, docs/prints/2026-11-19-a1mini-servo-pinion/stl/servo_pinion_14T.stl)
placed at slicer plate (x, Y) centres. python make_layout.py Y x1 x2 ... -> gear1.stl, gear2.stl, ..."""
import sys, trimesh
m = trimesh.load("servo_pinion_14T.stl")
Y = float(sys.argv[1])
for i, x in enumerate(map(float, sys.argv[2:])):
    g = m.copy(); g.apply_translation([x, Y, 0]); g.export(f"gear{i + 1}.stl")
