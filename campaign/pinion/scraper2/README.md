# Bar scraper (printed and used 2027-01-01, PR 136)

Sterling's option (b) on [issue 133](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8267747586):
a second scraper for the old prime line on *Thumbelina*'s front edge, held the way the auger-pickup
sleeves were made to hold things. The first scraper (`../scraper/`) stood on two 2 mm strips with a
block on top, and it tipped over on 2026-12-31 when a sleeve caught the block.

`python make_bar_scraper.py` writes `bar_scraper.stl` (trimesh + manifold3d; watertight, 41.3 cm³,
69.7 × 43.1 × 72.2 mm). `bar_scraper_views.png` shows it as it stands on the plate.

| Requirement | How it's met |
| --- | --- |
| Fit | Ø25.0 bar (the sleeves' bore is 25.2), 52 mm long across the sleeves' 48.4 mm width, centred 17.1 mm up the tool axis from the tips, as in PR 44's sleeve CAD (`sleeve_main_shell_x2.stl` on `claude/issue-42-20261026-0528`). |
| Angle | Built in the plate frame at the scraping pose from `pr_kin` (pitch −71.3°, J6 +22.96°, about 19° off vertical), so the foot lies flat on the plate when held there. Printed turned −6.4° about Z, the J1 difference between the pickup spot (plate 90, 62) and the scraping spot (90, 5). |
| Rolling | A 2.2 mm × 48 mm rib from the bar down to the foot: both of the sleeves' flat strips stop on it, so the bar can't turn in the cradles. From 4 mm below the tips it thickens to 5 mm, so it bends less when it pushes. |
| Foot | 3 mm slab, 66 mm along X × 36 mm along Y, so it stands on its own. With the tips at plate X 90 it spans X 54–120, so one stroke covers the whole line (X 68–113). Its front 8 mm bevels to a 0.4 mm edge: that edge is the blade. The tips sit 34 mm above the foot, so the open sleeves come down over the bar without reaching it. |

## How it did (PR 136, 2027-01-01)

Printed from `slice/` (`bar_scraper_noprime_approachB.gcode.3mf`: 59 min, no brim). It came out clean and
standing. It was picked up off the plate at 43.4 (a 2.2 mm rib gripped at 1.5 N m) and held firmly through the
strokes.
- **Its sleeve fit works.**
- **Hold it at the design pitch (−71.3°).** At −67.5° the foot was 3.7 mm off flat and three strokes missed; at −71.5° one
  32 mm stroke took the old line off.
- **Lift it clear before the arm swings.** Set down on the table, it stood, but the open sleeves (24 mm) can't
  clear the Ø25 bar until the tips are more than 30 mm above where they gripped (17.1 + 12.5 mm). `ready` knocked it over. See `../../STATE.md`.
- **It's on the lab table now**, next to the auger and housing.

## Notes from before printing

1. Slice it like the pinion (A1 mini, 0.4 mm nozzle, PLA, textured PEI) with the start G-code edit in
   `../round2/plate_1_gcode.diff` (prime line at the purge spot), pack it G-code-only, and send with flow
   calibration off. It stands 72 mm tall on a 66 × 36 mm foot; consider a brim.
2. Put in the motion comment: the blade's reach below the sleeves (about 34 mm below the tips' centre),
   the lowest TCP you'll command (plate height from `touch` + 34 mm − 1 mm), and its clearance from the
   printer's base (top 20 mm below the plate, front face at plate Y −60). Get a new 👍 before the arm moves.
3. Find the bar by camera before closing: slicer (90, 62) was gripped at jog plate (44, 38).

The steepest overhang is one side of the V under the bar, about 55° from vertical: check it in the slicer's preview.
Not checked yet: the real sleeve fit.
