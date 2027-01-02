# Servo pinions in batches (PR 138)

Round 2's gear and settings (`../round2/`: A1 mini 0.4, 0.20 mm Standard, Bambu PLA Basic, textured PEI, 3 walls,
25 % infill, no brim), several copies per plate, printed layer by layer. Sliced with Bambu Studio 02.09.02.65's CLI
from `slice/` (`machine.json`, `process.json`, `filament.json`: scraper2's split config with round 2's infill and
auto brim, which gives no brim on this part), then the edge prime line moved to the purge spot
(`../scraper2/slice/patch_start_gcode.py ... A`; `slice/plate_x4_gcode.diff`), the purge's wipe sent off the plate
(`slice/patch_wipe.py`, from plate 2: plate 1's wipe ended at (0, 0) and left a blob on the front-left corner), and packed G-code-only with
`slice/pack.py` (round 2's file as the template, printer model N1). Send with **flow dynamics calibration off**.

```bash
python3 make_layout.py 70 45 75 105 135     # gear1..4.stl, centres at slicer (x, 70)
squashfs-root/AppRun --load-settings "machine.json;process.json" --load-filaments "filament.json" \
  --arrange 0 --orient 0 --slice 0 --export-3mf out.3mf --outputdir . gear1.stl gear2.stl gear3.stl gear4.stl
python3 ../../scraper2/slice/patch_start_gcode.py plate_1.gcode plate_1_A.gcode A
python3 patch_wipe.py plate_1_A.gcode plate_1_AW.gcode
python3 pack.py plate_1_AW.gcode <unzipped out.3mf> servo_pinion_x4_noprime.gcode.3mf
```

| File | Gears | Centres (slicer X at Y) | Estimate | Filament |
| --- | --- | --- | --- | --- |
| `servo_pinion_x4_noprime.gcode.3mf` | 4 | 45, 75, 105, 135 at Y 70 | 47 min (printed in 48 min 44 s) | 11.3 g |
| `servo_pinion_x8_rows_noprime.gcode.3mf` | 8 | 28, 68, 108, 148 at Y 72 and Y 32 | 1 h 27 min | 22.4 g |

Where they go: one row across X, well in front of where the sleeves can get behind. On the simulated arm
(`jog.py --dry-run`, the real checks) the TCP reaches behind plate Y 108 in every lane from X 22 to 132, and lanes
X 22–112 sweep through to past the front edge; at X 132 and over, the screen keep-out stops the sweep near Y 98.
Rounds 1 and 2 (one gear at slicer (90, 90)) were swept from TCP (62, 127–130).

**What plate 1's sweeps showed (2 January).** The sleeves push at about TCP + (56, 26) in `jog`'s plate frame, which
is close to slicer coordinates. So a gear at slicer X *g* wants a lane at TCP X ≈ *g* − 59, aimed a few mm −X of its
centre, with the descent about 11–26 mm behind its back edge and the low about 3 mm above the touched plate. A stroke
has to reach TCP Y ≈ −35, or the gear stops on the front edge. The push zone is only about ±15 mm wide: an off-centre
hit slides the gear sideways, and two gears 30 mm apart jammed together and held the arm on J4's current ceiling.
Hence plate 2's 40 mm spacing and its two rows, with the front row swept off first.
