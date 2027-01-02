# Servo pinions in batches (PR 138)

Round 2's gear and settings (`../round2/`: A1 mini 0.4, 0.20 mm Standard, Bambu PLA Basic, textured PEI, 3 walls,
25 % infill, no brim), several copies per plate, printed layer by layer. Sliced with Bambu Studio 02.09.02.65's CLI
from `slice/` (`machine.json`, `process.json`, `filament.json`: scraper2's split config with round 2's infill and
auto brim, which gives no brim on this part), then the edge prime line moved to the purge spot
(`../scraper2/slice/patch_start_gcode.py ... A`; `slice/plate_x4_gcode.diff`) and packed G-code-only with
`slice/pack.py` (round 2's file as the template, printer model N1). Send with **flow dynamics calibration off**.

```bash
python3 make_layout.py 70 45 75 105 135     # gear1..4.stl, centres at slicer (x, 70)
squashfs-root/AppRun --load-settings "machine.json;process.json" --load-filaments "filament.json" \
  --arrange 0 --orient 0 --slice 0 --export-3mf out.3mf --outputdir . gear1.stl gear2.stl gear3.stl gear4.stl
python3 ../../scraper2/slice/patch_start_gcode.py plate_1.gcode plate_1_A.gcode A
python3 pack.py plate_1_A.gcode <unzipped out.3mf> servo_pinion_x4_noprime.gcode.3mf
```

| File | Gears | Centres (slicer X at Y) | Estimate | Filament |
| --- | --- | --- | --- | --- |
| `servo_pinion_x4_noprime.gcode.3mf` | 4 | 45, 75, 105, 135 at Y 70 | 47 min | 11.3 g |

Where they go: one row across X, well in front of where the sleeves can get behind. On the simulated arm
(`jog.py --dry-run`, the real checks) the TCP reaches behind plate Y 108 in every lane from X 22 to 132, and lanes
X 22–112 sweep through to past the front edge; at X 132 and over, the screen keep-out stops the sweep near Y 98.
Rounds 1 and 2 (one gear at slicer (90, 90)) were swept from TCP (62, 127–130).
