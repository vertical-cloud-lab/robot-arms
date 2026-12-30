# Where the gripper really was at gate 3 (2026-12-29, leg 2)

The arm held at gate 3 ("down in front of housing", tips about 40 mm above the plate in front of
the housing's near end) from 21:42 to 22:15 UTC with joints within 0.1 deg of the plan
([-30.58, 103.33, -93.00, 0.00, 69.03, -50.03]) and the gripper reading 99.2 mm (a 53.6 mm gap,
not the 58 mm commanded). A new start reaches exactly this pose again.

**Method.** A full-resolution front still at gate 3 (21:44:33, manual focus 1.2) minus one of
the empty scene with the arm parked (22:18:16, the same settings), and the planned sleeves drawn
over it through the camera model the plate pose was fitted with. Because the plate pose came from
the same camera model, the drawn sleeves are where the sleeves should be relative to the real
housing, whichever of the camera or the arm is off.
- `frames/gate3_still_minus_empty.png`: the gate-3 crop with the planned sleeves (green, magenta),
  the empty crop with the housing's model points, and |difference|.
- `frames/gate3_fingers_vs_plan_zoom.jpg`: zoom, contrast raised. Yellow: the planned tool axis.
  Orange: the same axis 16 mm toward plate -X.

**Result.** The midline between the two fingers' outer edges (symmetric, against the light
background) is 36-42 px left of the planned one on the rows where both are visible, which is
**15.6 +- 2 mm toward plate -X** (2.5 px per mm of plate X; image-left is plate -X). Along the
wall (plate Y) the heights match the plan, and the printer's own camera, side-on, shows the
sleeves' far edges about 12-17 mm short of the housing's near end (12 planned), so plate Y is
within about 5 mm. In arm terms the arm landed about 15.6 mm further out along arm +x than it aimed.
The sleeves' flat contact faces can't be seen directly here: they're black in front of the black
housing (left) and the black clips (right).

**What it means for the slide** (`along_check.py`, real gap 53.6 mm): closest sleeve to the housing
along the wall, by real offset in plate X (mm):

| offset | -8 | -6 | -4 | -2 | 0 | +2 | +4 | +6 | +8 | +10 | +15 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| clearance | -1.5 | 0.4 | 2.4 | 4.4 | 6.4 | 8.4 | 10.4 | 8.5 | 6.6 | 4.6 | -0.4 |

(plate Y +-5 mm changes these by 0.2 mm or less.) At -15.6 mm the sleeve on the +X side runs into
the housing at about 22 mm above the plate. The largest correction allowed without a new
simulation (10 mm) would leave it about -6 mm off: 0-3 mm of clearance, under the plan's own 6 mm
rule. So the same plan wasn't started again.
