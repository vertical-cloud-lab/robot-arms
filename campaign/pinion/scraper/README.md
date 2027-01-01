# Scraper for the A1 mini's prime line (issue 133, 2026-12-31)

Neither the PiPER's sleeves nor the housing held as a tool could reach the edge prime line: the plate's front edge
sits at about the base keep-out's floor (about 10 mm below the arm's model), which applies to the sleeves and to a
carried part alike. This tool's blade hangs 33 mm below the grip block, so the sleeves stay high and the blade, which
`jog.py` doesn't model, can reach the plate.

- `make_scraper.py` builds `scraper.stl`: a grip block (26 mm between the jaws, 30 mm wide, vertical faces 12 mm tall,
  chamfered underneath), a 4 mm stem, and a 2 mm blade at 45 degrees with its edge 22 mm in front (-y) of the stem.
  It prints standing on two strips (the stem and the blade's edge), grip end up, with no supports.
- `scraper_noprime.gcode.3mf` (G-code only, like the pinion's file, so Studio opens it in Preview and sends it as is): sliced with Bambu Studio 02.09.02.65's CLI using every setting from the pinion's
  `project_settings.config` (A1 mini 0.4, 0.20 mm Standard, Bambu PLA Basic, textured PEI), except 2 walls and
  10 % infill. It's placed at plate X 55-85, Y 38-73 with the blade toward the front (-Y). `scraper_gcode.diff`
  shows the two edits: the edge prime line moved to the purge position (as in round 2's file), and the header's
  `M201` set to the pinion's 20000. Send it with flow dynamics calibration off.
