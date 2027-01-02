"""After ../../scraper2/slice/patch_start_gcode.py A: keep the moved purge's wipe off the plate (PR 138).
Its wipe went to X 0 and ended there, so the nozzle waited over the plate's front-left corner at Z 5 and
dropped a blob at about (0, 0) (plate 1, 2027-01-02). Wipe to X -3.5, as Bambu's own filament-change wipe
does, and end at the purge spot. python3 patch_wipe.py IN OUT"""
import hashlib, sys
src, out = sys.argv[1], sys.argv[2]
g = open(src).read()
old = """G1 X-13.5 Y0 Z10 F10000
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
"""
new = """G1 X-13.5 Y0 Z10 F10000
M400
G1 E11.5 F300
M400
M106 P1 S178
M400 S3
; (robot-arms PR 138) wipe to X -3.5 and end at X -13.5, so nothing drips on the plate's corner
G1 X-3.5 F18000
G1 X-13.5 F3000
G1 X-3.5 F18000 ;wipe and shake
G1 X-13.5 F3000
G1 X-3.5 F12000 ;wipe and shake
G1 X-13.5 F3000
M400
"""
assert g.count(old) == 1
g = g.replace(old, new)
open(out, "w").write(g)
print("ok", hashlib.md5(g.encode()).hexdigest())
