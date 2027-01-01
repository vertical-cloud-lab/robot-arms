import hashlib, re, sys, zipfile, io
src, out, variant = sys.argv[1], sys.argv[2], sys.argv[3]
g = open(src).read()
old = """G0 X68 Y-2.5 F30000
G0 Z0.3 F18000 ;Move to start position
"""
i = g.index(old)
j = g.index("G0 X115 Z0 F20000\n", i) + len("G0 X115 Z0 F20000\n")
new = """; (robot-arms PR 136) the prime line at Y -2.5 is moved off the plate: the same extrusion
; at the purge position (X -13.5), as in round 2's file (issue 133)
G1 X-13.5 Y0 Z10 F10000
M400
G1 E11.5 F300
M400
M106 P1 S178
M400 S3
G1 X0 F18000
G1 X-13.5 F3000
G1 X0 F18000 ;wipe and shake
G1 X-13.5 F3000
G1 X0 F12000 ;wipe and shake
M400
M106 P1 S0
"""
g = g[:i] + new + g[j:]
assert "\nG0 X68 Y-2.5" not in g
if variant == "B":
    # The start G-code moved the nozzle along the front edge at Z 5 twice: (90, 0) -> (-1, 10) before
    # the X re-home, and (-1, 10) -> (90, -4) to the cleaning touches. Both pass the old line's lifted
    # end (X 70-80, Y -2.5). Route both behind it at Z 15 and come down to Z 5 where the original was.
    a = "G1 F30000\nG1 X-1 Y10\nG28 X ; re-home XY\n"
    assert g.count(a) == 1
    g = g.replace(a, "G1 F30000\n; (robot-arms PR 136) behind the old line's lifted end, at Z 15\nG1 Z15 F1200\nG1 X90 Y30 F30000\nG1 X-1 Y30\nG1 X-1 Y10\nG1 Z5 F1200\nG28 X ; re-home XY\n")
    c = "M104 S140\nG0 X90 Y-4 F30000\nG380 S3 Z-5 F1200\n"
    assert g.count(c) == 1
    g = g.replace(c, "M104 S140\n; (robot-arms PR 136) come to the cleaning spot from behind at Z 15, then down to Z 5 as before\nG1 Z15 F1200\nG0 X-1 Y30 F30000\nG0 X90 Y30\nG0 X90 Y-4\nG1 Z5 F1200\nG380 S3 Z-5 F1200\n")
open(out, "w").write(g)
print("ok", variant, hashlib.md5(g.encode()).hexdigest())
