# Monday, 21 December 2026: the first try at autonomous assembly (#94)

This folder plans the first try at building part of the changed powder doser with the real PiPER. Every layout,
grasp and carry below was checked in MuJoCo against the arm as the lab has it (PR #83's limits, PR #114's clip
step, the lab's 162 mm finger sleeves). The parts to print are modelled in CadQuery and sliced in Bambu Studio.
The forces come from Shigley's formulas and CalculiX. Nothing here has moved the real arm.

## The plan

- **A person puts the changed plate in its printed nest.** The arm then does steps 2 and 3 of the build: it takes a
  NEMA-11 (pinion on) from a cradle and puts it in the plate's motor slot, then takes a printed clip from its rack
  and presses it onto the wall over the motor.
- **Every pose is taught and repeated, as in PR #114.** So the layout doesn't need to be accurate to the
  millimetre. It needs to keep every pose inside the arm's limits with room to spare, and that is what this folder
  checks.
- **Steps 1 and 4 (the plate from a tray, the finished part to an outbox) wait.** With PR #83's auger holder on the
  table, there is no room for a tray and an outbox where the sleeves can reach ([`ways.py`](ways.py)).

## What limits the layout

1. **Height.** Pointing straight down with J5 at most 69°, the lab's sleeves can't lift their tips higher than
   79–86 mm between 175 and 295 mm out ([`reach.py`](reach.py), piper_sdk's DH table). A clip carried over the
   wall needs its fingertips at 81.5 mm, so every clip pick and place has to sit between about 200 and 300 mm out,
   and there is at most 4 mm to spare. The Gridfinity grid's extra 10.75 mm doesn't fit at all.
2. **J6's window.** PR #83 keeps J6 between −52° and +38°, a 90° window, for the camera's cable. As drawn, the
   fingers close across the wall on the clip and across the motor's sides, which is 90° apart. At the nest both
   grasps have to fit in the window at once, and that leaves 1–3° to spare.
3. **The auger holder.** PR #83's test clamp with the auger in it sits about 300 mm out at J1 ≈ 37°, right where
   the sleeves reach best. None of the keep-out boxes covered it, so [`cell.py`](cell.py) adds it as a box of
   x 255–410 mm and y 80–390 mm (arm frame). The block's size is a guess. **Measure it on Monday**, and if it
   reaches further toward the arm, change `REAL_KEEP_OUT["auger holder"]` and rerun the search.
4. **J1** −20° to +70°, the black shelf's and the A1 mini's boxes, and room between the fixtures.

## Which version to build

[`layout_search.py`](layout_search.py) tries every nest spot (several angles each), every rack spot and every cradle
spot, 5 mm and 2° apart. Each layout is scored on its worst margin: J6 at the nest, J1, reach, the gaps between
fixtures, and how far each carry passes from the keep-out boxes. The best six run through the whole plan in
MuJoCo, and the best one that runs with no collision is drawn. [`ways.py`](ways.py) collects them:

| A person puts the plate in the nest, and the arm... | Needs | J6 room at the nest | J1 room | Reach room | Closest gap | MuJoCo |
|---|---|---|---|---|---|---|
| **A.** brings the motor and the clip as drawn | only the motor cradle | 1.2° | 3.6° | 1.5 mm | 9 mm | both seat within 0.2 mm |
| **C.** does the same with the clip's tab turned 90° | the turned clip and its rack (52 min of printing) | **26.6°** | 9.7° | 2.5 mm | 10.5 mm | both seat within 0.2 mm |
| **B.** does A with J6 allowed to +60° | a check that the camera's cable allows it | 4.8° | 5.5° | 3.4 mm | 14.6 mm | both seat within 0.2 mm |
| **D.** does A with the sleeves off (the stock fingers end 135 mm from the flange) | new TCP numbers in PR #83 and #114 | 1.2° | 3.6° | **28.5 mm** | 9 mm | both seat |
| ...does all four steps (plate from a tray, outbox) | a tray and an outbox where the sleeves reach | – | – | – | – | fails: the tray and outbox overlap the auger holder |

**Recommended: C, with A as the fallback.** A works as drawn and is exactly PR #114's procedure, but 1.2° of J6 is
within the error of PR #83's J6 calibration (`FINGERS_ALONG_REACH_J6_DEG` came from a photo). C costs one PETG clip
(15 min) and a PLA rack (37 min). It changes the clip step in one way: the fingers press the clip on while still
gripping it, instead of easing open first. In PR #114 that means `EASE_MM = 0`, and the tab is gripped across its
6 mm along the wall (`CLIP_TAB_MM = (6, 16, 12)`). D gives the most reach, but changes the TCP that PR #83's auger
runs use.

Why C works: with the tab turned into a fin along the wall, the fingers close on the clip the same way they close on
the motor. The two grasps at the nest are then parallel, and the nest can be turned to put both in the middle of the
window. The fingers' ends also land on the cap close to the legs, instead of one on the tongue and one past the
wall's front face, so the press goes straight into the legs.

| Clip as drawn (A) | Clip with its tab turned (C) |
|---|---|
| ![A](layout/deck-as-drawn.png) | ![C](layout/deck-turned-tab.png) |

![The parts](fixtures/fixtures.png)

## Before Monday: print

All on the A1 mini, sliced in Bambu Studio 02.09.02.62 on its own presets (0.20 mm Standard, textured PEI). The
`.gcode.3mf` files open in Studio as they are.

| Part | File | Material | Time | Filament | Needed for |
|---|---|---|---|---|---|
| The changed plate | [`../sliced/mounting-plate-dfa.gcode.3mf`](../sliced/mounting-plate-dfa.gcode.3mf) | PLA | 2 h 32 min | 74 g + 5 g support | all |
| The nest | [`../sliced/nest.gcode.3mf`](../sliced/nest.gcode.3mf) | PLA | 1 h 04 min | 52 g | all |
| The motor cradle, both clip racks | [`fixtures/plate-fixtures.gcode.3mf`](fixtures/plate-fixtures.gcode.3mf) | PLA | 1 h 34 min | 57 g | all |
| A clip as drawn and a turned one | [`fixtures/plate-clips.gcode.3mf`](fixtures/plate-clips.gcode.3mf) | PETG | 24 min | 10.5 g | the hand test, A and C |
| More clips as drawn | [`../sliced/motor-clip.gcode.3mf`](../sliced/motor-clip.gcode.3mf) | PETG | 14 min each | 5 g | A, repeats |
| More turned clips | [`fixtures/motor-clip-turned.gcode.3mf`](fixtures/motor-clip-turned.gcode.3mf) | PETG | 15 min each | 5.6 g | C, repeats |

None of them needs supports except the plate, which is sliced with powder-doser's own settings for it. Each part's
STEP and STL are in [`fixtures/`](fixtures) and in `../dfa/` and `../dfa/tooling/`.

## Monday morning: set out the deck

1. **Measure the auger holder** (clamp, wood blocks, tag 12) in the arm frame, and compare with the box in
   [`cell.py`](cell.py). If it pokes out further, update the box and run `python monday/layout_search.py --tab turned`
   (about 2 min). The decks and templates come from `python monday/deck.py`.
2. **Print the template** for the version you're building at actual size (`layout/template-turned-tab.pdf` for C,
   `layout/template-as-drawn.pdf` for A, `layout/template-j6-to-60.pdf` for B). Tile it if the printer needs to, and
   check the 100 mm bar with a ruler.
3. **Tape it to the table** with its + on the arm's axis and its x line along J1 = 0, which is PR #83's arm frame:
   x straight out in front of the arm, y to its left.
4. **Put each fixture on its outline**, its short line along the fixture's own x. Screw the cradle down through its
   two holes (#4 wood screws), and tape or clamp the nest and the rack.
5. **Copy the spots into PR #114's `clip_settings.py`** (the table below, and `pr114_clip_settings` in each
   `layout/deck-*.json`). They are only where teaching starts.

Fixture centres, in mm in the arm frame, and the direction of each fixture's own x:

| | Nest | Clip rack | Motor cradle | PR #114's `WALL_EXPECTED` | PR #114's `RACK_EXPECTED` |
|---|---|---|---|---|---|
| A, as drawn | (149, 155), 150° | (245, 32), 81° | (124, 306), −42° | (162.4, 113.3, −120.0) | (214.0, 37.1, 171.1) |
| C, tab turned | (120, 178), −139° | (211, 65), 169° | (150, 283), −48° | (163.6, 177.2, −139.0) | (204.1, 28.4, 169.2) |
| B, J6 to +60° | (132, 169), −117° | (193, 24), −117° | (132, 297), −55° | (172.9, 184.7, −27.0) | (220.3, 10.0, −27.1) |

The last number in PR #114's spots is the line the fingers close along, which is what its `poses.guesses` reads: the
motor's axis for the clip as drawn, and along the wall for the turned tab. In every version, `WALL_BASE_MM = 4` (the
nest) and `RACK_CAP_MM = 20`.

## Checks before the arm moves

None of these moves the arm.

- **The hand test.** Press each clip onto the plate's wall by hand, with a motor in the slot. Do it on a kitchen
  scale, and write down the peak force for each clip.
- **J6 and the camera's cable.** With the arm off (or in drag-teach mode), turn J6 slowly toward +60° and watch the
  cable. If it reaches +60° without pulling, version B's layout is open, and every version gets more room.
- **The camera's side.** Three sources disagree about where PR #10's camera pod points (`CAMERA` in
  [`cell.py`](cell.py)). It doesn't matter for these steps: with the sleeves on, the pod rides 135–160 mm above the
  fingertips, and in MuJoCo it touches nothing in any of the three.

## Tries, in order

Each try that moves the arm needs the workspace clear except for the fixtures, someone at the E-stop, and PR #83's
spike and stall checks on, as PR #114's README says. Log every run in the trials database (`bash
trials_db/refresh.sh` once the arm is off).

1. **PR #114's clip step on the wall test print, at its own spot**, exactly as its "First runs, in order" says:
   teach, check repeatability, run one step at a time, then 10 runs. This is the first thing the arm does on its own.
2. **The clip step on the plate in the nest**, with a motor put in the slot by hand. Use the spots from step 5 above.
   For version C, also set `EASE_MM = 0` and `CLIP_TAB_MM = (6, 16, 12)`.
3. **The motor, by hand-guided teaching or teleop first.** Grip it across its sides with the sleeves' tips 5.6 mm
   above its underside (the TCP 11.5 mm above its axis). Carry it with the TCP at 92.5 mm (the tips at 72.5 mm, the
   motor 9.5 mm over the wall), and let it go 0.3 mm above its seat. The SO-101 leader (PR #47) is the quickest way
   to try the cradle and the slot. A motor step that is taught and repeated like PR #114's clip step is the next
   piece of code to write, once the clip step's numbers are known.
4. **The motor, then the clip, in one go.**

## What to write down

- The J6 reading with the fingers along the reach, at the cradle (PR #83 says −25.7°).
- Whether J6 reaches +60° without pulling the cable.
- The press: the peak force on the kitchen scale by hand, and the arm's current rise (PR #114 logs it) when it
  presses the same clip. That turns the 2 A press stop into newtons. Here, a 20 N press needs 4–5 N·m on J2 and J3
  ([`torques.py`](torques.py)).
- How far each landing is from its taught pose (PR #114's `repeat` mode).
- The auger holder's real footprint.

## Forces, torques and the doser

- **Joint torques** ([`torques/`](torques)): MuJoCo inverse dynamics along each version's plan, with the arm's own
  weight. Carrying the 180 g motor needs up to 6.0 N·m on J2 and 5.3 N·m on J3, and the plan's speeds add about
  0.9 N·m. A press of F newtons adds about 0.2·F N·m on J2 and J3, against the arm's own weight, so the weight covers
  the first 15 N or so. Menagerie's actuator limits are placeholders (100 N·m), so these numbers are for comparing
  steps, not for checking against AgileX's ratings.
- **Gripping without slipping.** At PR #114's grip (effort 2 of 5, about 16 N) and a low friction of 0.3, the
  sleeves hold the motor with a safety factor of 4.6 through the plan's fastest moves (1.7 m/s² peak), and the 5 g
  clip with a factor of over 100.
- **Snap fits, press fits, screws and gears, with Shigley's formulas**, and **CalculiX on the printed parts**: see
  [`shigley.py`](shigley.py) and [`fea/`](fea).
- **The doser still doses**: [`doser_sim.py`](doser_sim.py) and [`doser-sim/`](doser-sim).

## Files

| File | What it does |
|---|---|
| [`reach.py`](reach.py) | How high the fingertips can go pointing down, by distance out, for each sleeve length and tilt |
| [`cell.py`](cell.py) | The cell in MuJoCo as the lab has it: sleeves, J5 ≤ 69°, PR #83's windows, the auger holder, the cradle, the turned tab, and an exact straight-down IK |
| [`layout_search.py`](layout_search.py) | The layout search, with the best six run in MuJoCo |
| [`deck.py`](deck.py) | The deck drawings, the 1:1 templates, and PR #114's starting spots |
| [`fixtures.py`](fixtures.py) | The cradle, the turned clip and its rack in CadQuery, sliced in Bambu Studio |
| [`torques.py`](torques.py) | Joint torques along the plan and for the press, and the grip against slip |
| [`ways.py`](ways.py) | The versions side by side |
| [`shigley.py`](shigley.py), [`fea/`](fea) | Hand calculations and CalculiX |
| [`doser_sim.py`](doser_sim.py) | The doser's function with the changes |
