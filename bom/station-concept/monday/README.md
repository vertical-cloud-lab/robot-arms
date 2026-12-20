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
gripping it, instead of easing open first. In PR #114 that means `EASE_MM = 0` and `CLIP_TAB_MM = (16, 6, 12)`.
Its code takes the second number as the thickness the fingers close on, which for the fin is its 6 mm along the
wall. The first is the length along the fingers' faces, 16 mm. Held, the clip can't centre itself, so C has to
be taught more closely across the wall than A: 0.1–0.2 mm toward the pinion, and never toward the motor
([below](#how-accurately-to-teach-the-turned-clip)). D gives the most reach, but changes the TCP that PR #83's auger
runs use.

Why C works: with the tab turned into a fin along the wall, the fingers close on the clip the same way they close on
the motor. The two grasps at the nest are then parallel, and the nest can be turned to put both in the middle of the
window. The fingers' ends also land on the cap close to the legs, instead of one on the tongue and one past the
wall's front face, so the press goes straight into the legs.

**Not checked: the turned fin against the rest of the doser.**
- **Where the fin is.** It stands 12 mm over the cap and the tongue, so it reaches 10 mm further back than the drawn
  tab, over the motor's front end.
- **Why it wasn't checked.** [`../arm-doser/check_doser.py`](../arm-doser/check_doser.py) checks each changed part
  against the whole doser, at rest and through the tilt. It needs #193's CAD, which comes only from Onshape, so the
  turned clip hasn't been through it.
- **Why a clash is unlikely.** Nothing sits over the motor in the assembled doser (arm-doser's figure), and the
  same check found nothing near the drawn tab.
- **Check it by hand.** Put a turned clip on the first doser and tilt the plate through its range.

The fin shouldn't change what the clip does.
- The legs, barbs and tongue are the same.
- The fin sits in the middle of the cap, where the drawn tab was, 15 mm from each leg. Along the wall it is
  narrower than the tab (6 mm against 8 mm).
- The hand test compares the two clips directly: both are on the same print plate.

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

**Checked with PR #114's own code.** [`pr114_check.py`](pr114_check.py) imports PR #114's `poses` and runs each
deck's spots through it, with the deck's `clip_settings`.
- **What it runs.** PR #114's straight-down solver, then every check PR #83's code makes before a move: the joint
  limits, J1's −20..70°, J6's −52..38°, the table, the keep-out boxes, J5 under 69° and the tilt.
- **Where.** The rack pick, the let-go over the wall, both at the travel height, and the bottom of the press.
  Nothing talks to an arm.
- **All three decks pass.** B passes only with J6 opened to +60°; under PR #83's window its fingers would need
  J6 = 48°.
- **It agrees with MuJoCo.** J6 has 1.2° of room at the wall for A and 32.6° for C
  ([`layout/pr114_check.json`](layout/pr114_check.json)).
- **One thing it adds: J5 at the travel height.** At PR #114's travel height (`TRAVEL_Z_MM = 88`), J5 is within
  0.1–0.9° of PR #83's 69° at every spot on every deck. The sleeves put the TCP 156 mm below the flange, so at that
  height the wrist is nearly as bent as PR #83 allows wherever the spot is. J5 is lowest about 240 mm from the arm's
  axis (68.1°) and passes 69° nearer than 200 mm or further than 285 mm. C's wall is 241 mm out and its rack 206 mm.
- **If a taught spot trips the J5 check,** lower `TRAVEL_Z_MM` by 2 mm, which gives J5 about 0.5° more room. At
  86 mm, PR #114's solver gives C's rack 0.8° and its wall 1.4° (0.3° and 0.9° at 88 mm). The clip's legs still
  clear the wall's top by 4.6 mm.

## Checks before the arm moves

None of these moves the arm.

- **The hand test.** Press each clip onto the plate's wall by hand, with a motor in the slot. Do it on a kitchen
  scale, and write down the peak force for each clip.
- **J6 and the camera's cable.** With the arm off (or in drag-teach mode), turn J6 slowly toward +60° and watch the
  cable. If it reaches +60° without pulling, version B's layout is open, and every version gets more room.
- **The camera's side.** Three sources disagree about where PR #10's camera pod points (`CAMERA` in
  [`cell.py`](cell.py)). It doesn't matter for these steps: with the sleeves on, the pod rides 135–160 mm above the
  fingertips, and in MuJoCo it touches nothing in any of the three.
- **The arm's stiffness sideways.** With the arm holding a pose over the plate (in teach mode, motors on), push the
  sleeves sideways with a luggage scale to 5 N and then 10 N, and read how far they move with calipers against the
  table or a dial gauge. Do it across the motor's line (along the wall). How accurately the motor has to be taught
  depends on this number (next section): 10 N/mm is assumed.

## How accurately to teach the motor

The motor is the tight step. Its 22 mm boss runs 29 mm down a slot only 0.15 mm wider than it on each side. Its
front face lands flush against the wall's back face, and the outer rail's lip stands 0.2 mm off its side.
[`insertion.py`](insertion.py) lowers it about 300 times into a MuJoCo model of exactly that: the wall, slot,
rails, lip and stop, with doser_dfa.py's lead-ins (2 mm a side over 4 mm on the slot, 1.5 mm chamfers on the lip
and the stop). The motor hangs from a hand on springs as stiff as an arm.

- **Across the motor**, the hand gives only as much as the arm bends, because the two fingers close together.
- **Along it and up**, the motor slides in the fingers once a force passes what PR #114's grip holds: 9.6 N, at
  16 N a side and friction 0.3.

![Where the motor can be let go, and the push it takes](insertion/insertion.png)

| The arm's stiffness sideways | Across the motor | Back from flush with the wall | Turned | Push down, at most |
|---|---|---|---|---|
| 2 N/mm (soft) | ±2 mm | 0 to 2 mm | ±2° | 5.5 N |
| **10 N/mm (assumed)** | **±1 mm** | **0 to 1 mm** | **±1°** | 7–10 N |
| 50 N/mm (stiff) | ±0.25 mm | 0 to 0.75 mm | −1° to 0° | 9.6 N |

- **Never let it go toward the wall.** Even 0.25 mm forward of flush, the bottom edge of its front face lands on the
  wall's top, and it stays up there.
- **Teach the let-go pose 0.5 mm back from flush, square to the wall within 1°.** It then comes down between the
  wall and the stop, which sits 0.7 mm behind it by design. If it lands further back, the stop's chamfer pushes it
  forward.
- **Past these windows the motor slides up in the fingers.** The sleeves' tips pass only 2.0 mm over the outer
  rail's lip at the let-go height. So more than 2 mm of slide puts the tips on the lip, and the run counts as a
  failure even when the motor then falls into place.
- **A change to consider after Monday, not before:** a 1 mm chamfer on the wall's top back edge.
  - In the same model it lets the motor be let go 0.25 mm toward the wall too (at 10 N/mm). A stiffer arm, not the
    chamfer's size, limits how far back the chamfer can push the motor.
  - It sits above the motor's top, so the motor doesn't notice it. It cuts the clip tongue's bearing on the wall
    from 3.1 to 2.1 mm high.
  - It's in `insertion.json` as `wall_back_chamfer_1mm`.

**The cradle** ([`cradle_pick.py`](cradle_pick.py), MuJoCo again).
- **Across the motor, the cradle is forgiving.** The sleeves close together, so they centre the motor wherever the
  hand is across it. The motor slides between the lips by itself. Past the lips, the closing sleeves push the arm
  over instead.
- **The lips are now 1.0 mm off the motor's sides, not 0.4 mm** (`SIDE_CLEAR` in [`fixtures.py`](fixtures.py); the
  cradle is re-sliced, 26 min, 13 g).
  - For a hand 2 mm off at 10 N/mm, the arm's side load drops from 14 N to 8 N.
  - A stiff arm (50 N/mm) can be 1.5 mm off instead of 1.0 mm.
- **How far off the hand can be:** the motor came up level for a hand up to 3 mm off at 2 and 10 N/mm. The flat
  sleeves keep it from tipping over a lip.
- **Along its axis, nothing centres it.** So the end stops stay at 0.4 mm, and where the motor sits there is where
  it lands in the plate. **Push each motor back against the tall stop behind it when you set it in the cradle**,
  for teaching as for every run.

## How accurately to teach the turned clip

With version C the fingers hold the fin all the way down (`EASE_MM = 0`). Let go, the clip as drawn can centre
itself on the wall's lead-ins, but a held clip goes only where the hand lets it.
[`held_press.py`](held_press.py) runs PR #114's press (15.7 mm at 3 mm/s) on clip_press.py's snap-fit model, with
the turned fin held by a hand on springs.
- **The clip.** The legs sit on sprung hinges as stiff as the printed cantilevers. The model has the barbs, the
  channels with their closed ends and lead-ins, the tongue and the motor under it.
- **Along the wall,** the fingers' closing line, the hand gives as much as the arm bends.
- **Across the wall and up,** the clip slides in the fingers past the grip's 9.6 N. After 1 mm up, the sleeves'
  tips are on the cap and push it directly.
- **Turning in the fingers.** The fin turns in its own plane between the sleeves once about 0.05 N·m is passed,
  which is all the grip's friction holds against.

![Where the held clip goes on, and the push it takes](insertion/held_press.png)

| The arm's stiffness sideways | Along the wall | Across (+ toward the motor) | Push before the snap |
|---|---|---|---|
| 2 N/mm (soft) | ±1.0 mm (±1.5 mm centred across) | −0.5 to +0.5 mm | 4–5 N |
| **10 N/mm (assumed)** | **±1.0 mm** | **−0.5 to +0.25 mm** | 4–9 N |
| 50 N/mm (stiff) | ±0.5 mm | −0.25 to 0 mm | 5–10 N |

- **Centred, the grip alone puts it on.** The barbs snap in at 4.8 N, half what the grip holds, before the sleeves
  slide down the fin. That matches clip_press.py's 4.6 N for the drawn clip.
- **Toward the motor is the side that fails.** The legs' back ends land on the channels' closed ends. Their 45°
  lead-in pushes the legs forward from 23 mm below the grip, which turns the fin 3–8° in the fingers, tongue down.
  The clip then wedges 0.5–1.8 mm short of the snap. The stiffer the arm, the sooner it happens.
- **Toward the pinion, the tongue's lead-in pushes the clip back.** That works at 10 N/mm. At 50 N/mm it can't
  move the arm 0.5 mm, and the clip stops 3.2 mm up, on the wall's back edge.
- **Teach it 0.1–0.2 mm toward the pinion from centred.** Keep it within 0.5 mm along the wall and square to it.
  With PR #114's 0.1 mm nudges and 0.1 mm repeatability, that sits inside the window at 10 N/mm with room both
  ways. At 50 N/mm it leaves only about ±0.1 mm across.
  - **Finding centred by eye.** Look from the side, along the wall. Line up the tongue's front face with the wall's
    back face, then nudge one or two 0.1 mm steps toward the pinion, so the tongue's front edge just overhangs the
    wall's back edge.
  - **Why that works.** On the way down, the tongue's lead-in meets the wall's back edge and pushes the clip back
    onto the wall.
- **A firmer grip helps a little.** Doubling the grip's hold, either with friction 0.6 on the sleeves' faces
  (rubber tape) or with PR #114's `GRIP_EFFORT_NM` at 4 instead of 2 (about 32 N; 5 is about 40 N), put 3 of the 8
  failures on. In this model the two are the same, because the slip force and the turning torque both scale with
  friction times grip. That widens the window toward the motor by about 0.25 mm (`grippy_sleeves_mu_0.6` in
  [`insertion/held_press.json`](insertion/held_press.json)). Spread over the fin's side, 32 N is about 0.2 MPa, far below what printed PETG takes.
- **The clip as drawn (A) doesn't depend on the arm's stiffness.** It is let go first, so the lead-ins centre it:
  clip_press.py's window is ±1 mm along the wall and ±0.5 mm across. If the arm measures 50 N/mm or stiffer, or
  C's clip wedges on Monday, go back to A.
- **A softer arm up and down.** At 6 N/mm instead of 30 N/mm, PR #114's 0.6 mm past seated never gets the sleeves'
  tips onto the cap. The grip alone still put the clip on in 3 of 4 runs; the fourth was 0.5 mm toward the motor
  and wedged as above. If the clip stops just short on Monday, raise `PRESS_PAST_SEATED_MM`.

## Tries, in order

Each try that moves the arm needs the workspace clear except for the fixtures, someone at the E-stop, and PR #83's
spike and stall checks on, as PR #114's README says. Log every run in the trials database (`bash
trials_db/refresh.sh` once the arm is off).

1. **PR #114's clip step on the wall test print, at its own spot**, exactly as its "First runs, in order" says:
   teach, check repeatability, run one step at a time, then 10 runs. This is the first thing the arm does on its own.
2. **The clip step on the plate in the nest**, with a motor put in the slot by hand. Use the spots from step 5 above.
   For version C, also set `EASE_MM = 0` and `CLIP_TAB_MM = (16, 6, 12)`, and teach the press 0.1–0.2 mm toward
   the pinion from centred (the section above). The fingers then hold the fin all the
   way down, and the grip's friction on it (9.6 N) carries the snap, which needs 3.5 N
   ([`fea/`](fea/RESULTS.md)). So the clip is on before anything slips. The last 1.6 mm of `PRESS_MM` then slides
   the sleeves 1 mm down the fin onto the cap and presses 0.6 mm past seated. If the 2 A press stop trips while the
   sleeves slide, the clip is already on.
3. **The motor, by hand-guided teaching or teleop first.** Grip it across its sides with the sleeves' tips 5.6 mm
   above its underside (the TCP 11.5 mm above its axis). Carry it with the TCP at 92.5 mm (the tips at 72.5 mm, the
   motor 9.5 mm over the wall), and let it go 0.3 mm above its seat, 0.5 mm back from flush with the wall and
   square to it within 1° (the section above). The SO-101 leader (PR #47) is the quickest way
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
- The arm's stiffness sideways (N/mm), and for each motor try: how far back from flush it was let go, whether it
  went down, and whether it slid up in the fingers.
- For each turned-clip try: how far toward the pinion or the motor the press was taught, whether it went on, and
  whether the fin turned in the fingers (a photo from the side shows it). That checks
  [`held_press.py`](held_press.py)'s window.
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
- **Snap fits, press fits, screws and gears** ([`shigley.py`](shigley.py) and CalculiX in [`fea/`](fea/RESULTS.md)).
  The parts are modelled as they print, with the walls and infill of their own Bambu Studio slices.
  - **Every snap goes on with under 15 N**, so the arm can push each one. The motor clip's legs reach 0.99 % strain
    at their printed inside corner. That is inside PETG's limit even for clips that come off and go on again.
  - **The hinge cap's prong** reaches 1.76 % as fitted, just under PETG's one-time limit of 1.88 %. Snap each cap on
    once and leave it.
    - The next print fixes it: 0.5 mm root fillets and a 12.2 mm prong bring it to 1.02 %. That version is
      re-meshed, re-run and re-sliced in [`fea/iterations/`](fea/iterations), still with no supports.
  - **The printed Ø6 hinge pins** have a safety factor of 1.3 at the servos' stall and are fine in normal running.
    - Set the servos' end points so the plate never drives onto the Base. Driven onto it, the stop's reaction puts
      63 N on the hinge cap's barb, and its prong breaks in bending at 52–57 N.
    - A steel dowel would give a safety factor of 10 or more. A Ø8 printed pin would give about 1.8, estimated from
      the pin-only results, not run in the plate model.
  - **Two press fits are beyond the arm.** The servo pinions need 280–490 N, so press them on by hand. The 20T
    stepper pinion needs a 10:1 lever press with crush ribs.
  - **The auger cap's thread** takes 7 turns, about 32 wrist strokes and 6 minutes in J6's 90° window. A
    quarter-turn bayonet would take one stroke.
  - **#193's screws** would take about 1,500 wrist strokes, and its nylon locknuts need more torque than J6's
    1.4 N·m.
  - **The 162 mm sleeves** bend 0.07–0.08 mm at a full 40 N grip, because they wrap the aluminium finger (safety
    factor 10).
- **The doser still doses** ([`doser_sim.py`](doser_sim.py), [`doser-sim/RESULTS.md`](doser-sim/RESULTS.md)). A
  MuJoCo model of the moving parts, with every play and compliance as a parameter, ran as #193 and as changed with
  the same inputs.
  - **Tilt: no change.** The plate settles within 0.015° of the command (#193: 0.035°), with no hysteresis: the
    plate's weight holds every play to one side. A snap move overshoots 1.14° instead of 0.92°, and at the
    firmware's 30°/s ramp that doesn't show.
  - **Stepper: a small change.** At 60 and 240 rpm the outlet moves 0.008 mm, against 0.003 mm for #193, and the
    auger lags 0.26° instead of 0.12° (about 0.2 mg at 0.5 g a turn). Against a jammed auger it lifts 0.25 mm and
    drops back, and the teeth stay in mesh.
  - **Taps: the same tap, but the tube bounces.** The same peak reaches the outlet (408 g against 400 g). But the
    collar's 0.20 mm gap and the C-clips' 0.25 mm lift let each tap bounce the tube up to 0.18 mm. Fix it either way:
    - hold the collar snug on the tube;
    - or cut the C-clips' lift to 0.05 mm.

    The U-clip's 0.3 and 0.6 mm versions don't fix it reliably.
  - **Worst loads: nothing unseats.** With the servos stalled on the Base, the hinge caps carry 38 N each from the
    pins, so their barbs carry 61–76 N. That is past the 52–57 N at which CalculiX breaks the prong (above). Keep
    the servos off stall.
  - **The stand: worse.** On pins with 0.1 mm of play, a 2 N knock can move the outlet 3.0 mm over the balance
    (bolted: 0.02 mm). Making one side leg's two joints tight cuts that to 0.02 mm across and 0.5 mm along.
  - **The turned clip** changes nothing here: its tongue, legs and barbs are the clip's own, and it weighs 0.7 g
    more on a 409 g plate group.

## Files

| File | What it does |
|---|---|
| [`reach.py`](reach.py) | How high the fingertips can go pointing down, by distance out, for each sleeve length and tilt |
| [`cell.py`](cell.py) | The cell in MuJoCo as the lab has it: sleeves, J5 ≤ 69°, PR #83's windows, the auger holder, the cradle, the turned tab, and an exact straight-down IK |
| [`layout_search.py`](layout_search.py) | The layout search, with the best six run in MuJoCo |
| [`deck.py`](deck.py) | The deck drawings, the 1:1 templates, and PR #114's starting spots |
| [`pr114_check.py`](pr114_check.py) | Each deck's spots through PR #114's solver and PR #83's checks (imports only; no arm) |
| [`fixtures.py`](fixtures.py) | The cradle, the turned clip and its rack in CadQuery, sliced in Bambu Studio |
| [`torques.py`](torques.py) | Joint torques along the plan and for the press, and the grip against slip |
| [`ways.py`](ways.py) | The versions side by side |
| [`insertion.py`](insertion.py) | The motor let down into the plate's slot, from a hand as stiff as an arm: where it can be let go |
| [`cradle_pick.py`](cradle_pick.py) | The motor picked out of its cradle with the hand off to one side |
| [`held_press.py`](held_press.py) | The turned clip pressed on while the fingers still hold it: where it goes on, by the arm's stiffness |
| [`shigley.py`](shigley.py), [`fea/`](fea/RESULTS.md) | Shigley's formulas and CalculiX on every snap, pin, press fit and the sleeves, with the weak parts redesigned and re-sliced |
| [`doser_sim.py`](doser_sim.py) | The doser's function with the changes |
