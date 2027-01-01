# Slicing the bar scraper (PR 136, 2027-01-01)

Bambu Studio 02.09.02.65's CLI (the Ubuntu 24.04 AppImage, extracted) with every setting from the servo pinion's
`project_settings.config` (A1 mini 0.4, 0.20 mm Standard, Bambu PLA Basic, textured PEI), except 3 walls, 15 %
infill and no brim. `machine.json`, `process.json` and `filament.json` are that config split three ways. The CLI
only accepted them once they inherited the system presets by name, listed `"Bambu Lab A1 mini 0.4 nozzle"` in
`compatible_printers`, and had no empty lists. Then the config matched the pinion's apart from keys new in 02.09.

```bash
squashfs-root/AppRun --load-settings "machine.json;process.json" --load-filaments "filament.json" \
  --arrange 0 --orient 0 --slice 0 --export-3mf out.3mf --outputdir . bar_scraper_placed.stl
python3 patch_start_gcode.py plate_1.gcode plate_1_A.gcode A     # or B
python3 pack_gcode_3mf.py plate_1_A.gcode ../bar_scraper_noprime.gcode.3mf
```

- `bar_scraper_placed.stl` is `../bar_scraper.stl` moved by (90, 62): the sleeves' tips' centre over slicer
  plate (90, 62), 34 mm up. The part spans X 53–122, Y 45–88.
- `patch_start_gcode.py A` moves the start G-code's "extrude cali test" line from the front edge to the purge
  spot, as in round 2's file (`../bar_scraper_gcode.diff`). `B` also sends the nozzle behind the old line at
  Z 15 on its two trips along the front edge (`../bar_scraper_approachB.diff`).
- `pack_gcode_3mf.py` packs it G-code-only like `../../scraper/scraper_noprime.gcode.3mf`, with the MD5
  updated, so Studio sends it as it is.
