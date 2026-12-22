# Monday, 21 December 2026: the first try at autonomous assembly (#94)

This folder plans the first try at building part of the changed powder doser with the real PiPER. Every layout,
grasp and carry below was checked in MuJoCo against the arm as the lab has it (PR #83's limits, PR #114's clip
step, the lab's 162 mm finger sleeves). The parts to print are modelled in CadQuery and sliced in Bambu Studio.
The forces come from Shigley's formulas and CalculiX. Nothing here has moved the real arm.

**Changed on 21 Dec, before the lab opens** (the one-page version is [`CHECKLIST.md`](CHECKLIST.md)):
- **Don't send a slice from before 21 Dec.** Each started with Studio's generic start G-code, not the printer's own.
  On the A1 mini that means no filament loaded from the AMS lite, and a purge line drawn past the bed's edge.
  - `bambu_slice.py` is fixed. All 62 slices committed on this branch are re-sliced and pass `print_plan.py
    --check`. A copy from an older commit or another branch doesn't.
  - Print from [Before Monday: print](#before-monday-print) or from [`print-plan/`](print-plan/README.md).
    `print-plan/` also splits the prints across the lab's printers: about 3.5 h to every part with all three,
    against 8 h on the A1 mini alone.
- **The plate gets a 1 mm chamfer on the wall's top back edge.** Monday's plate isn't printed yet, so this goes in
  now ([`iterations/wall-chamfer/`](iterations/wall-chamfer/README.md)). In MuJoCo it lets the motor be let go up to
  0.5 mm toward the wall instead of 0, and the clip still goes on (15 of 15 at normal friction).
- **The motor is taught and repeated by the arm** with a new `motor_step.py`, which works like PR #114's clip step
  ([PR #115](https://github.com/vertical-cloud-lab/robot-arms/pull/115), stacked on PR #114; dry runs only). Its
  grip is 3, not 2. The same PR replaces the seven hand edits with one line, `DECK = "C"`, which also adds the auger
  holder's keep-out box. It presses C's clip on while still holding it (in place of `EASE_MM = -22`) and fixes the
  3 mm climb, so `SLOW_LAST_MM = 5` is no longer needed.
- **The motor goes in its cradle with its leads out of the side away from the arm**
  ([`iterations/motor-lead/`](iterations/motor-lead/README.md)). Its leads leave a side face, not the back, through a
  grommet 3 mm proud. The plate leaves room for it on that side. Centred sleeves clear it by only 1.4 mm, so teach
  the pick centred or slightly toward the shaft. Nothing before today said which way round the motor goes.
- **The motor's 500 mm lead, through both steps in MuJoCo**
  ([`iterations/motor-lead/`](iterations/motor-lead/README.md#the-whole-lead-in-mujoco-cablepy)). Laid out flat
  away from the arm, as the template's arrows say, it touches nothing but the table on deck C, and the motor and the
  clip seat as they do without it. With the leads up, a stiff lead ends up under the clip, which stops 3.5 mm high.
  Laid toward the arm on deck B, it pushed the motor 4.7 mm off its seat. **Don't tape it down where it lies:** on
  its way to the plate the motor ends up 5–20 cm further from the tape, depending on the deck, and the lead,
  pulled taut, dragged the motor off its seat. 25 cm loose before the tape is enough on every deck. **Curve it past
  the auger holder:** straight out of the grommet it
  runs into the holder about 10 cm out on every deck. That doesn't change how the motor seats in MuJoCo, but the
  real holder has edges to catch on.
- **The chamfer in CalculiX** ([`iterations/wall-chamfer/`](iterations/wall-chamfer/README.md#calculix-the-wall-with-and-without-the-chamfer)).
  The clip strains the wall as before. But a motor let go about 0.75 mm over the wall now slides down the chamfer
  and pushes the wall's outer post sideways. In the worst case that takes one corner to PLA's once limit (1.4 %).
  Keep teaching the let-go 0.5 mm back from the wall, and after a motor that lands on the wall's top, look at that
  corner for a white line. A 1 mm fillet in that corner would bring it to 0.58 %
  ([`iterations/wall-fillet/`](iterations/wall-fillet/README.md)). That is for the next plate, not Monday's: it
  comes within 0.07 mm of the motor's side.
- **Drop a motor into the printed plate's slot by hand before the arm tries**
  ([Checks before the arm moves](#checks-before-the-arm-moves)). The boss has 0.15 mm a side. Bambu Studio keeps
  the slot at the drawn 22.30 mm in every layer, on both printers
  ([`iterations/slot-fit/`](iterations/slot-fit/README.md)), so a slot that sticks printed tight, and only a hand
  shows it.
- **The arm's stiffness, estimated from PR #83's logs** ([`stiffness/`](stiffness/README.md)): about 12 N/mm across
  C's wall (7.5–21), with a 6 % chance of 50 N/mm or more. So **C stays**, and try 2 now says what reading would
  change that.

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
| **A.** brings the motor and the clip as drawn | only the motor cradle | 1.2° | 3.6° | 1.5 mm | 9 mm | both seat, the clip within 0.3 mm |
| **C.** does the same with the clip's tab turned 90° | the turned clip and its rack (52 min of printing) | **26.6°** | 9.7° | 2.5 mm | 10.5 mm | both seat within 0.2 mm |
| **B.** does A with J6 allowed to +60° | a check that the camera's cable allows it | 4.8° | 5.5° | 3.4 mm | 14.6 mm | both seat, the clip within 0.3 mm |
| **D.** does A with the sleeves off (the stock fingers end 135 mm from the flange) | new TCP numbers in PR #83 and #114 | 1.2° | 3.6° | **28.5 mm** | 9 mm | both seat |
| ...does all four steps (plate from a tray, outbox) | a tray and an outbox where the sleeves reach | – | – | – | – | fails: the tray and outbox overlap the auger holder |

**Recommended: C, with A as the fallback.** A works as drawn and follows PR #114's procedure as written, but 1.2° of
J6 is within the error of PR #83's J6 calibration (`FINGERS_ALONG_REACH_J6_DEG` came from a photo). A also needs
`SLOW_LAST_MM = 5` in PR #114: at PR #114's defaults, its own dry run finds no plan for A
([`pr114-dry-run-a/`](pr114-dry-run-a/README.md)). `TRAVEL_Z_MM = 87` gives A's J5 some room: 0.29° instead of
0.04°. C costs one PETG clip
(15 min) and a PLA rack (37 min). It changes the clip step in one way: the fingers press the clip on while still
gripping it, instead of easing open first. In PR #114 that means `EASE_MM = -22` and `CLIP_TAB_MM = (16, 6, 12)`.
Its code takes the second number as the thickness the fingers close on, which for the fin is its 6 mm along the
wall. The first is the length along the fingers' faces, 16 mm. **On PR #115's branch all of this is one line,
`DECK = "C"`**, and C's clip is pressed on while held (`PRESS_HELD`) with no `EASE_MM` trick; the next section
applies only to PR #114's branch as it is. Held, the clip can't centre itself, so C has to
be taught more closely across the wall than A: 0.1–0.2 mm toward the pinion, and never toward the motor
([below](#how-accurately-to-teach-the-turned-clip)). D gives the most reach, but changes the TCP that PR #83's auger
runs use.

<a name="why-ease"></a>**Why `EASE_MM = -22`, and not 0** (only on PR #114's branch as it is; PR #115's `DECK = "C"`
replaces it).
- **What the let-go step does.** It moves the gripper's target to its reading on the fin plus `EASE_MM`
  (`arm.gripper_to(w + C.EASE_MM, …)` in `clip_step.py`).
- **Where the squeeze comes from.** Only a target past the fin squeezes it. The grasp closes toward
  `GRIP_CLOSE_TO_MM = 30`, below the 34.7 mm PR #83 read with the sleeves shut on nothing under power.
- **Why 0 fails.** With `EASE_MM = 0`, the target becomes the reading itself, so the 16 N squeeze stops and
  nothing holds the fin.
- **Why −22 works.** On the 6 mm fin the reading `g` prints should be about 41 mm (PR #114 expects 40.7 on its
  6 mm tab), so −22 sets the target near 19 mm, 22 mm past where the fingers stop. The gripper keeps squeezing at
  `GRIP_EFFORT_NM`, as when it closed on the fin. Nothing in PR #114 or PR #83 checks `EASE_MM`; the only clamp is
  to 0–108 mm. For about 0.1 s, while the target ramps down from the reading, the squeeze dips. With the legs
  0.1 mm over the wall, that doesn't matter.
- **Set `EASE_MM` and `CLIP_TAB_MM` before starting teach mode.**
- **Test it in teach mode before a run:** `g` on the fin, then `e`, then tug the clip. It should stay held. Then
  press `g` again before saving a pose (`p`) or nudging. `e` marks the gripper as not holding, so a pose saved
  after it is refused, and nudges skip the clip's legs-over-the-table check.
- **The run's printout** still says "eased … the clip drops onto the wall". Ignore that: nothing opens.
- **The fingers do open before the arm rises,** so it doesn't pull the clip back off.
  - **After a press:** the run first opens them to the taught grip + `OPEN_MARGIN_MM` (8 mm) (`clip_step.py`,
    line 339). That holds whether the press went the full depth or stopped on the 2 A rise.
  - **After any stop** (a fault, a stall, or a current spike on a move): the run is left holding, still gripping
    the fin. PR #114's recovery opens the gripper 8 mm first (`back_up`, line 467). That is Enter at its prompt after
    the stop, `/tmp/clip_step.recover` with `--yes`, or `clip_step.py --recover` later.
  - **Where it goes next.** Below the travel height, recovery goes straight up, then to READY. At the travel height
    (a stop during the carry), it goes straight to READY, so the clip drops where the arm stopped. Pick it up before the
    next run.
- <a name="back-to-a"></a>**To go back to A or B,** set `EASE_MM = 1.0` and `CLIP_TAB_MM = (8, 6, 12)` again. A's
  clip has to be let go, so that the lead-ins can centre it. For A, also set `TRAVEL_Z_MM = 87`; for B, open J6
  as in step 5 below. Keep `SLOW_LAST_MM = 5` in every version, and set `TRAVEL_Z_MM` back to 88 when leaving A.
  J6 at +60° can stay after B only if the cable check passed; otherwise set `J6_RANGE_DEG` back to `(-52.0, 38.0)`.
- **A and B each need their own deck.** At C's nest, PR #114's solver says the drawn clip's grasp needs J6 = −109°
  or +71°. Both are outside PR #83's −52..38° window, and +71° is outside B's +60° too. So going back means
  re-taping that version's template, moving the nest, the cradle and the drawn clip's rack onto its outlines,
  copying its spots from the table, and teaching both poses again.
- **A cleaner fix for PR #114** is a hold option that skips the ease.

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

Sliced in Bambu Studio 02.09.02.62 on each printer's own presets (0.20 mm Standard, textured PEI), **with the
printer's own start G-code**. Every file below was read back with
`python monday/print-plan/print_plan.py --check <file> "A1 mini"`, and both `own_start_gcode` and
`ams_load_in_start` came out true. Slices from before 21 Dec don't have it: don't send one. To use the H2D or a
second A1 mini as well, and for the exact `@claude-print` comments, see [`print-plan/`](print-plan/README.md).

**The A1 mini as read on 21 Dec 2026, 03:20 UTC** (its LAN status through mpzy, read-only):
- **Nozzle:** 0.4 mm stainless steel, the size these are sliced for.
- **AMS lite:** PLA Basic in slots 1 (blue) and 3 (black), PETG Basic in slot 4 (white), slot 2 empty. The clips are
  sliced for PETG Basic, so they map to slot 4. The older clip slices were for PETG HF.
- **State:** `FINISH`, with no HMS alerts. Its last job was a `mounting_plate_A1mini_PLA` print, which looks like
  powder-doser's plate, not this one, and may still be on the plate.

Read the nozzle again before sending. To print from here, comment `@claude-print` naming the printer and each file
on branch `claude/issue-94-20261201-2147` (the table's files, under `bom/station-concept/`). A member of
`bambu-print-approvers` approves the run.

| Part | File | Material | Time | Filament | Needed for |
|---|---|---|---|---|---|
| The changed plate, with the wall's back chamfer | [`../sliced/mounting-plate-dfa.gcode.3mf`](../sliced/mounting-plate-dfa.gcode.3mf) | PLA | 2 h 43 min | 74 g (5 g of it support) | all |
| PR #114's wall test print | [`../sliced/wall-test-print.gcode.3mf`](../sliced/wall-test-print.gcode.3mf) | PLA | 53 min | 18 g | try 1 |
| The clip rack as drawn, on its own | [`print-plan/a1m-pla-clip-rack.gcode.3mf`](print-plan/a1m-pla-clip-rack.gcode.3mf) | PLA | 42 min | 21 g | try 1 |
| A clip as drawn and a turned one | [`print-plan/a1m-petg-basic-clips.gcode.3mf`](print-plan/a1m-petg-basic-clips.gcode.3mf) | PETG Basic | 33 min | 10 g | try 1, the hand test, A and C |
| The nest | [`print-plan/a1m-pla-nest.gcode.3mf`](print-plan/a1m-pla-nest.gcode.3mf) | PLA | 1 h 11 min | 52 g | all |
| The motor cradle, both clip racks | [`fixtures/plate-fixtures.gcode.3mf`](fixtures/plate-fixtures.gcode.3mf) | PLA | 1 h 42 min | 57 g | all |
| Three clips as drawn and three turned | [`print-plan/a1m-petg-basic-clips-3x2.gcode.3mf`](print-plan/a1m-petg-basic-clips-3x2.gcode.3mf) | PETG Basic | 1 h 19 min | 31 g | repeats |

**Order on the A1 mini alone:** the wall test print, the clips and the rack first, so tries 1 and 2 can start
(about 2.5 h), then the plate, the nest and the fixtures (another 5.5 h). With the H2D or a second A1 mini as well,
every part is ready in 3.5–4.5 h ([schedules](print-plan/README.md#the-schedules)).

None of them needs supports except the plate, which is sliced with powder-doser's own settings for it. Each part's
STEP and STL are in [`fixtures/`](fixtures) and in `../dfa/` and `../dfa/tooling/`.

**The motors** are NEMA-11s with their 20T pinions pressed on, as the plan says. Pressing one on takes a 10:1 lever
press ([Forces](#forces-torques-and-the-doser)). If none are ready, a bare motor will do for the first tries:
[`insertion.py`](insertion.py) modelled the motor without its pinion.

## Monday morning: set out the deck

0. **Do tries 1 and 2 ([Tries](#tries-in-order)) before anything in this list,** and the J6 cable check from the
   [checks before the arm moves](#checks-before-the-arm-moves). The two checks by hand there need the plate, which
   prints after try 1's parts: do them once it's off the printer, before try 3.
   - **Why first.** They use PR #114's own wall test print, spots and settings. This deck's fixtures go where that
     test print and its rack sit, and step 5 overwrites those settings.
   - **Then save try 1's poses under another name** (for example `mv poses.json poses-wall-test.json` in PR #114's
     folder). Every `clip_step.py` mode reads `poses.json` unless given `--poses`. Try 1's rack spot falls inside C's
     rack, so a run on try 1's poses would come straight down onto C's clips.
   - **Then choose the version before taping anything down:** C, unless try 2 found the arm 50 N/mm or stiffer
     across the wall; then A (or B, if the cable check passed). Changing later means moving every fixture
     ([why](#back-to-a)).
1. **Print the template** for the version you're building at actual size (`layout/template-turned-tab.pdf` for C,
   `layout/template-as-drawn.pdf` for A, `layout/template-j6-to-60.pdf` for B). It is one 490 × 480 mm page, so tile
   it (a poster or tiling option, such as Acrobat's Poster), and check the 100 mm bar with a ruler.
2. **Tape it to the table** with its + on the arm's axis and its x line along J1 = 0, which is PR #83's arm frame:
   x straight out in front of the arm, y to its left. The + sits under the arm's base, so cut out the circle drawn
   around it (60 mm radius). The x line is the direction the arm points at its rest pose (J1 = 0).
3. **Measure the auger holder** (clamp, wood blocks, tag 12) against the template's hatched keep-out box.
   - **If it pokes out further,** update `REAL_KEEP_OUT["auger holder"]` in [`cell.py`](cell.py). It is in metres,
     ordered (x0, y0, z0, x1, y1, z1).
   - **Then redo the layout,** or ask an @claude run to. From `bom/station-concept/`:
     `python monday/layout_search.py --tab turned --out monday/layout/search-turned-tab.json` (about 2 min), then
     `deck.py` with that `--search` and `--name turned-tab`, then
     `pr114_check.py --pr114 "<PR #114's folder>/PiPER Sandbox Scripts/Doser Assembly"`. Print and tape the new
     template.
   - **On PR #115's branch, `DECK` adds the box for you** (in memory, only while a deck is chosen), so skip the
     rest of this bullet; if you measured a bigger box, change `AUGER_HOLDER_BOX` in its `decks.py`.
   - **On PR #114's branch only: the real arm doesn't know the holder is there.** PR #83's `KEEP_OUT_BOXES` has only the A1 mini and the black
     shelf, and teleop checks no boxes. For Monday's runs, add `"auger holder": (255.0, 80.0, -10.0, 410.0, 390.0,
     80.0)` (mm) to it, so that every taught pose is checked against it. Take it out again for PR #83's auger runs:
     their grasp, at (304, 233), is inside the box. With it added, PR #114's dry-run plans for C and A still pass
     ([C](pr114-dry-run-c/10_plan_with_auger_box.txt), [A](pr114-dry-run-a/8_plan_with_auger_box.txt)).
4. **Put each fixture on its outline.** The outlines are rectangles, so check which way round each goes: the short
   line runs from its + toward its own +x.
   - **The motor cradle:** its tall stop goes at that end, with the motor's shaft pointing the other way.
   - **The rack and the nest:** the four small circles on the template (unlabelled) mark the pick and place spots.
     The two at the nest, 25 mm apart, are the clip's seat on the wall and the motor's seat.
   - **Fixing them:** screw the cradle down through its two holes (#4 wood screws), and tape or clamp the nest and
     the rack.
5. **On PR #115's branch: set `DECK = "C"` (or `"A"`, `"B"`) in `clip_settings.py`, and nothing else.** It sets
   the spots, heights, the tab, the travel height, the held press and the auger holder's box, and `motor_step.py`
   takes the cradle's and the seat's spots from it. For B, still open J6 in PR #83's `settings.py` by hand (below).
   **On PR #114's branch as it is,** copy the spots into its `clip_settings.py` instead (the table below, and
   `pr114_clip_settings` in each `layout/deck-*.json`). They are only where teaching starts. Also set `SLOW_LAST_MM = 5.0` in every version
   ([why](#slow-last)). For C, set `EASE_MM = -22.0` and `CLIP_TAB_MM = (16.0, 6.0, 12.0)`
   ([why](#why-ease)). For A, set `TRAVEL_Z_MM = 87.0`. For B, set
   `J6_RANGE_DEG = (-52.0, 60.0)` in PR #83's `settings.py`, and only if the cable check passed.
6. **Check the settings on mpzy** before teaching. PR #114 runs from `~/robot-arms` there, so take the check from
   this branch without switching to it:

   ```bash
   git -C ~/robot-arms fetch origin claude/issue-94-20261201-2147
   git -C ~/robot-arms show origin/claude/issue-94-20261201-2147:bom/station-concept/monday/settings_check.py \
       > /tmp/settings_check.py
   python3 /tmp/settings_check.py --version C --pr114 ~/robot-arms/"PiPER Sandbox Scripts"   # or A, or B
   ```

   - **What it reads.** [`settings_check.py`](settings_check.py) reads mpzy's two settings files without running
     any of the arm's code. It compares them with the version's settings and checks the auger holder's box: in mm,
     each min under its max, and where the holder is.
   - **What it prints.** It ends "everything that changes a run is set", or names what is off and exits 1.
   - **WARN lines** are the runbook's allowed alternatives, such as a moved fixture's spot or a fallback travel
     height. Each says what it needs.
   - **On PR #114's branch, it also catches C's settings left in** after a switch back to A.
   - **On PR #115's branch it checks the `DECK` line instead:** that it names the version, that `decks.py` has that
     deck's numbers and the auger holder's box, and that `EASE_MM` and `SLOW_LAST_MM` are back at PR #114's values.
   - **From here instead,** an @claude run can copy those two files off mpzy (read-only) and run the check on
     them.

Fixture centres, in mm in the arm frame, and the direction of each fixture's own x:

| | Nest | Clip rack | Motor cradle | PR #114's `WALL_EXPECTED` | PR #114's `RACK_EXPECTED` |
|---|---|---|---|---|---|
| A, as drawn | (149, 155), 150° | (245, 32), 81° | (124, 306), −42° | (162.4, 113.3, −120.0) | (214.0, 37.1, 171.1) |
| C, tab turned | (120, 178), −139° | (211, 65), 169° | (150, 283), −48° | (163.6, 177.2, −139.0) | (204.1, 28.4, 169.2) |
| B, J6 to +60° | (132, 169), −117° | (193, 24), −117° | (132, 297), −55° | (172.9, 184.7, −27.0) | (220.3, 10.0, −27.1) |

The last number in PR #114's spots is the line the fingers close along, which is what its `poses.places()` reads: the
motor's axis for the clip as drawn, and along the wall for the turned tab. On PR #114's branch, set by hand: in every
version, `WALL_BASE_MM = 4` (the nest), `RACK_CAP_MM = 20` and `SLOW_LAST_MM = 5`. C also has `EASE_MM = -22` and
`CLIP_TAB_MM = (16, 6, 12)`, and A `TRAVEL_Z_MM = 87`. On PR #115's branch, `DECK` sets these from `decks.py`, except
that `SLOW_LAST_MM` stays at 10 and C's clip is held on instead of eased.

**Checked with PR #114's own code.** [`pr114_check.py`](pr114_check.py) imports PR #114's `poses` and runs each
deck's spots through it, with the deck's `clip_settings`.
- **What it runs.** PR #114's straight-down solver, then every check PR #83's code makes before a move: the joint
  limits, J1's −20..70°, J6's −52..38°, the table and the keep-out boxes. Then PR #114's own checks: J5 under 69°
  (`J5_MAX_DEG`) and the tilt.
- **Where.** The rack pick, the let-go over the wall, both at the travel height, and the bottom of the press.
  Nothing talks to an arm.
- **All three decks pass.** B passes only with J6 opened to +60°; under PR #83's window its fingers would need
  J6 = 48°.
- **It agrees with MuJoCo.** J6 has 1.2° of room at the wall for A and 32.6° for C
  ([`layout/pr114_check.json`](layout/pr114_check.json)). That is the clip alone. The 26.6° in the table above is
  the tighter of C's two grasps at the nest, which is the motor's.
- **One thing it adds: J5 at the travel height.** At the travel height (PR #114's `TRAVEL_Z_MM = 88`; 87 for A),
  J5 is within 0.3–0.9° of PR #114's 69° at every spot on every deck. The sleeves put the TCP 156 mm below the flange, so at that
  height the wrist is nearly as bent as PR #114 allows wherever the spot is. J5 is lowest about 240 mm from the arm's
  axis (68.1°), and stays under 69° from 196 to 288 mm out (190.5 to 293.5 mm at 87). C's wall is 241 mm out and its
  rack 206 mm.
  - **In millimetres of placement,** C's rack is about 8 mm inside that band's inner edge: the carry passes 2 mm
    nearer the arm than the rack does. A's nest is 7 mm inside, and every other spot about 19 mm or more.
  - **So tape C's rack and A's nest no nearer the arm than the template.** A few millimetres further out only gives
    J5 more room.
- **PR #114's own dry run passes with C's settings** ([`pr114-dry-run-c/`](pr114-dry-run-c/README.md)). Its
  simulated arm and clip cell went through C's plan, teaching (J6 −19.7° at the wall) and seven runs.
  - **The plan:** "plan OK, every path checked", including the carry, the press and PR #114's 5 mm clearances.
    With PR #114's `SLOW_LAST_MM = 10`, J5 came within 0.14° of 69° on the way down to the let-go
    ([below](#slow-last)). With 5, the closest is 0.33°, on the carry.
  - **`EASE_MM = -22`:** the ease left the fingers on the fin at 40.70 mm.
  - **The press:** each run pressed the full 15.7 mm.
  - **Its grade, C ("tipped"),** comes from the simulator having no held press (try 3).
- **At PR #114's defaults, its dry run finds no plan for A** ([`pr114-dry-run-a/`](pr114-dry-run-a/README.md)).
  - **The message:** "down to the let-go pose: J5 = 69.2 is over J5_MAX_DEG 69".
  - **With `SLOW_LAST_MM = 5` and `TRAVEL_Z_MM = 87`, every step passes:** plan OK, `repeat` 0.000 mm, the three
    `--until` steps, and two runs that `sim_clip.py` graded A, "on and snapped".
  - **J6 at A's taught let-go was −51.1°,** 0.9° from the end of PR #83's window.
- **B passes too** ([`pr114-dry-run-b/`](pr114-dry-run-b/README.md)). First untaught: its poses are the ones a
  perfect teach would save on the template's spots, from PR #114's own solver.
  - **With `SLOW_LAST_MM = 5` and J6 to +60:** plan OK, auger holder included. J5 is at most 68.41°, on the carry,
    and J6 is 48.2° at the let-go.
  - **With PR #114's `SLOW_LAST_MM = 10`:** still OK, but the climb to 91.4 mm leaves J5 0.01° of room.
  - **With PR #83's J6 window, −52..38:** NO PLAN, as expected.
  - **Then taught in the same simulator** (A's teach commands, unchanged): `repeat` 0.000 mm, the four `--until`
    steps, and two runs graded A, "on and snapped". J6 at the taught let-go was 47.9°, and teach mode's `k` check
    passed there, unlike on A.
- <a name="slow-last"></a>**On PR #114's branch, set `SLOW_LAST_MM = 5` in every version.** PR #115 fixes the climb,
  so there it stays at 10.
  - **What it fixes.** PR #114's run makes its last `SLOW_LAST_MM` (10 mm) onto the let-go pose slowly. It starts
    that part at the taught let-go + 10 mm, about 91 mm up. That is 3 mm *above* the 88 mm travel height, so the
    run climbs 3 mm before it comes down; its printout calls this "down to the wall: 3 mm".
  - **What the climb costs.** Up there J5 is about 0.25° per mm higher: 69.7° over A's let-go, 68.86° over C's
    (0.14° under 69°), and 68.99° over B's.
  - **What doesn't fix it.** Lowering the travel height leaves that point where it is. So does moving A's wall 5 mm
    further out: still 69.2°.
  - **Why 5 works.** PR #114 already refuses a let-go less than 5 mm under the travel height, so a 5 mm slow part
    never starts above it. The travel height is then the highest the wrist goes.
  - **Teach mode's `goto` doesn't climb** (`teach.py`, line 226); the run's plan does (`clip_step.py`, line 106).
  - <a name="k-check"></a>**Teach mode's `k` check climbs too, and 5 doesn't change it.** `k` and the `check`
    command lift a fixed 10 mm (`teach.py`, line 313), whatever `SLOW_LAST_MM` is. On A's let-go that is refused
    ("not moving: check clip_release: up: J5 = 69.1", line 110 of
    [A's teach log](pr114-dry-run-a/2_teach.txt)); on C's it has 0.14° to spare.
    - **What to do instead:** check `clip_release` with `clip_step.py repeat --name clip_release`, which lifts
      `SLOW_LAST_MM`. In the dry runs it came back to 0.000 mm each time, for A at 5 mm and for C at 10.
    - `k` is fine on `clip_pick`.
    - A refused `k` on `clip_release` is not a reason to teach the pose again.
  - **What 5 changes at the rack.** `SLOW_LAST_MM` also sets the slow part of the way down onto a clip in the rack.
    - **The speed past the tab tops.** With 5, the open fingertips pass the tab tops while still on the fast leg:
      at about 25 mm/s instead of 11 mm/s (PR #83's raised-cosine profile), and 6 mm before its end instead of 1.
    - **What it means.** A well-taught pick doesn't touch the tab. Still, watch the first fast descent into the
      rack closely: teach mode's `m clip_pick` comes before any `--until grip`.
    - **To keep the old speed,** set `MOVE_MM_S = 20` instead of 40: the fingers then pass the tab tops at about
      13 mm/s. Every move that uses `MOVE_MM_S` takes twice as long: in C's dry run, a run took 82 s instead of 51 s
      and pressed the full 15.7 mm as before ([its log](pr114-dry-run-c/11_run_move_mm_s_20.txt)).
    - **`repeat` changes too:** it now comes back from 5 mm up, not the 10 mm PR #114's README says.
  - **For PR #114:** start the run's slow part at the lower of the travel height and the let-go +
    `SLOW_LAST_MM`, as `goto` does. Also cap the check's lift (`k`'s 10 mm, `repeat`'s `SLOW_LAST_MM`) at the
    travel height. Then `SLOW_LAST_MM` can go back to 10.
- **If a taught spot still trips the J5 check,** lower `TRAVEL_Z_MM` by 1 mm, to 87, for B or C. A starts at 87.
  In C's dry run, 87 gave plan OK (J5 at most 68.4°) and a full press
  ([its log](pr114-dry-run-c/12_run_travel_87.txt)).
  - **The limit.** PR #114 refuses a plan ("NO PLAN") if the travel height is less than 5 mm over the taught
    `clip_release`, or if the carried clip clears the wall's top by less than 5 mm. The let-go is at 81.45 mm, so
    both are about 6.6 mm at 88 and 5.6 mm at 87.
  - **What 87 gains.** J5 gets about 0.25° more room: C's rack 0.6° and its wall 1.1°, against 0.3° and 0.9° at
    88 mm. A's let-go went from 0.04° to 0.29° in its dry run, which is why A starts at 87.
  - **Never go below the taught `clip_release` height + 5 mm.** The read-only plan prints that height. 86.5 would
    leave only 0.05 mm, less than a teaching nudge.
  - **If that isn't enough,** move the fixture a few mm toward 240 mm out and teach it again. For A that is the
    next step after 87.
  - **If A's plan says the let-go is less than 5 mm under the travel height,** the wall sits 0.55 mm or more
    higher than modelled (81.45 mm against 87 − 5 = 82). Raise `TRAVEL_Z_MM` to 87.5 or 88 (on PR #115's branch, in deck A's entry in
    `decks.py`, which sets it). With
    `SLOW_LAST_MM = 5`, A still plans at 88, with 0.04–0.07° of J5 to spare.

## Checks before the arm moves

None of these moves the arm.

- **The motor in the slot, by hand.** Lower a motor into the printed plate's slot, boss first, without pushing. It
  should slide down flush under its own weight; a little wiggle is fine. The slot is only 0.15 mm wider than the
  boss on each side, and the arm lets go 0.3 mm over the seat, so the motor has to drop that last bit by itself. If
  it sticks, the slot printed tight, since Bambu Studio keeps the drawn 22.3 mm in every layer
  ([`iterations/slot-fit/`](iterations/slot-fit/README.md)). Don't let the arm try: sand the slot's two flat faces
  lightly until the motor drops in, and say so in the thread.
- **The hand test.** Press each clip onto the plate's wall by hand, with a motor in the slot. Do it on a kitchen
  scale, and write down the peak force for each clip.
- **J6 and the camera's cable.** With the motors disabled, turn J6 slowly by hand toward +60° and watch the cable.
  `Arm Control/joint_watch.py` reads J6 while you do. If it reaches +60° without pulling, version B's layout is
  open, and every version gets more room.
- **The camera's side.** Three sources disagree about where PR #10's camera pod points (`CAMERA` in
  [`cell.py`](cell.py)). It doesn't matter for these steps: with the sleeves on, the pod rides 135–160 mm above the
  fingertips, and in MuJoCo it touches nothing in any of the three.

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

| The arm's stiffness sideways | Across the motor (− toward the outer rail's lip) | Back from flush with the wall | Turned (+ anticlockwise from above) | Push down, at most |
|---|---|---|---|---|
| 2 N/mm (soft) | ±2 mm | 0 to 2 mm | ±2° | 5.5–6.5 N |
| **10 N/mm (assumed)** | **±1 mm** | **0 to 1 mm** | **±1°** | 7–10 N |
| 50 N/mm (stiff) | ±0.25 mm | 0 to 0.75 mm | −1° to 0° | 9.6 N |

- **On the plate as drawn, never let it go toward the wall.** Even 0.25 mm forward of flush, the bottom edge of its
  front face lands on the wall's top, and it stays up there. **Monday's plate has the 1 mm chamfer** (below), and
  `motor_step.py` grips at 3: then 10 N/mm gives −0.5 to 1.25 mm, and the 0.5 mm back target has 1 mm of room toward
  the wall.
- **Teach the let-go pose 0.5 mm back from flush, square to the wall within 1°.** It then comes down between the
  wall and the stop, which sits 0.7 mm behind it by design. If it lands further back, the stop's chamfer pushes it
  forward.
- **Past these windows the motor slides up in the fingers.** The sleeves' tips pass only 2.0 mm over the outer
  rail's lip at the let-go height. So more than 2 mm of slide puts the tips on the lip, and the run counts as a
  failure even when the motor then falls into place.
- **Adopted on 21 Dec, before Monday: a 1 mm chamfer on the wall's top back edge**
  ([`iterations/wall-chamfer/`](iterations/wall-chamfer/README.md): 1,593 MuJoCo runs, then the CAD and a re-slice).
  - At 10 N/mm it lets the motor be let go 0.25 mm toward the wall at a grip of 2, and 0.5 mm at 3. A stiffer arm
    and the grip, not the chamfer's size, limit how far the chamfer can push the motor back.
  - It sits above the motor's top, so a seated motor doesn't notice it. It cuts the clip tongue's bearing on the wall
    from 3.1 to 2.1 mm high. The clip still goes on 15 of 15 at friction 0.35 (press 6.6 → 6.7 N), and the gear
    load moves the clip by at most 0.02 mm more.
  - CalculiX, as printed: the clip strains the wall no more than before. A motor let go 0.75 mm over the wall slides
    down the chamfer and bends the outer post 0.37 mm toward the pinion. With all of it on one post, the rail lip's
    inside corner on the wall's back face reaches 1.4 %, PLA's once limit. So the chamfer is a margin, not a
    target: the 0.5 mm back target stands.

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

With version C the fingers hold the fin all the way down (PR #115's held press; `EASE_MM = -22` on PR #114's
branch). Let go, the clip as drawn can centre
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
| 2 N/mm (soft) | ±1.0 mm (±1.5 mm centred across) | −0.5 to +0.5 mm | 4–10 N (15 N at 1.5 mm) |
| **10 N/mm (assumed)** | **±1.0 mm** | **−0.5 to +0.25 mm** | 4–17 N |
| 50 N/mm (stiff) | ±0.5 mm | −0.25 to 0 mm | 5–10 N |

- **Centred, the grip alone puts it on.** The barbs snap in at 4.8 N, half what the grip holds, before the sleeves
  slide down the fin. That matches clip_press.py's 4.6 N for the drawn clip; CalculiX gives 3.5 N.
- **Off-centre it takes more.** At 10 N/mm the push reaches 5–9.4 N, and 16.9 N at one corner (0.5 mm along,
  +0.25 mm toward the motor). Past the grip's 9.6 N the sleeves slide down the fin and their tips push the cap.
  That is under the simulation's 20 N cap. Whether PR #114's 2 A stop allows 17 N is what the kitchen-scale
  comparison will show.
- **Toward the motor is the side that fails.** The legs' back ends land on the channels' closed ends. Their 45°
  lead-in pushes the legs forward from 23 mm below the grip, which turns the fin 3–8° in the fingers, tongue down.
  The clip then wedges 0.5–1.8 mm short of the snap. The stiffer the arm, the sooner it happens.
- **Toward the pinion, the tongue's lead-in pushes the clip back.** That works at 10 N/mm. At 50 N/mm it can't
  move the arm 0.5 mm, and the clip stops 3.2 mm up, on the wall's back edge.
- **Teach it 0.1–0.2 mm toward the pinion from centred.** At C's nest that is PR #114's `a` key (left, seen from
  the arm's base), and `d` is toward the motor. Along the wall is about `w`/`s`. Keep it within 0.5 mm along the
  wall and square to it.
  - **Nudge along the wall first, and set the offset across with `a`/`d` last.** The wall runs 6° off the line
    out from the arm, so each 1 mm of `w`/`s` also moves the clip 0.1 mm across, and `s` moves it toward the
    motor.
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
  C's clip wedges on Monday, go back to A, on A's own deck ([why](#back-to-a)).
- **The clip's own friction on the wall.** At 0.2 and 0.5 instead of 0.35, the window's corners at 10 N/mm still
  went on, except 1.0 mm along and 0.5 mm toward the pinion at 0.5 (`wall_friction_k10` in the JSON).
- **A softer arm up and down.** At 6 N/mm instead of 30 N/mm, PR #114's 0.6 mm past seated never gets the sleeves'
  tips onto the cap. The grip alone still put the clip on in 3 of 4 runs; the fourth was 0.5 mm toward the motor
  and wedged as above. If the clip stops just short on Monday, raise `PRESS_PAST_SEATED_MM`.

## Tries, in order

Each try that moves the arm needs the workspace clear except for the fixtures, someone at the E-stop, and PR #83's
spike and stall checks on, as PR #114's README says.

**Logging.** Every @claude run ends by copying mpzy's new arm logs into the trials database, so each session gets a
record. PR #114's `clip_step.py` keeps its grades in its own `results/` folder on mpzy; ask an @claude run to
bring those in too.

1. **PR #114's clip step on its own wall test print, before the deck is set out**, with its settings as they are.
   Follow its "First runs, in order" exactly: teach, check repeatability, run one step at a time, then 10 runs. This
   is the first thing the arm does on its own, and it uses the clip as drawn.
   - **mpzy isn't on PR #114's branch yet.** On 21 Dec at 03:20 UTC its `~/robot-arms` was still on PR #83's branch
     (`fdd9e61`, from 12 Dec), with only an untracked `results/` folder, and it hadn't fetched PR #114's branch.
     Begin with PR #114's "On the arm Pi (mpzy)" step, but check out **PR #115's branch**, which is PR #114 plus the
     motor step and the `DECK` line: `cd ~/robot-arms && git fetch origin && git checkout claude/doser-assembly-monday
     && git pull`. With `DECK = ""` (as it comes) try 1 runs exactly PR #114's procedure.
2. **The arm's stiffness, while it is enabled.**
   - **Set up.** In teach mode (motors on, not drag-teach), hold the arm at try 1's `wall` spot. It is 249 mm out,
     against C's 241, and [`stiffness/`](stiffness/README.md) finds the two spots alike to within 5 %. Teach mode
     won't travel from there to C's wall: nudges stop 80 mm from the last goto.
   - **Push and read.** Push the sleeves with a luggage scale and read how far they move, with a dial gauge if there
     is one (calipers against the table otherwise). Push both ways in the order 0, +5, +10, 0, −5, −10, 0 N: the two
     0 N readings differ by the gearboxes' play. Read as soon as the scale reaches the force and again after 5 s; if
     it creeps back, use the first.
   - **Directions.** Sideways (`a`/`d`, across C's wall) to 10 N. Out and in (`w`/`s`, along C's wall) and down
     **only to 5 N**: 10 N out or in puts 2.3–3.2 A on J5, and piper_sdk issue
     [#120](https://github.com/agilexrobotics/piper_sdk/issues/120) reports J5 slipping at 3.7 A or less while its
     reading stays on target. If a 0 N reading doesn't come back, park and power-cycle the arm through
     `arm_power.py` before teaching anything.
   - **What to expect.** About 0.8 mm at 10 N sideways (0.5–1.3 mm), from PR #83's logged currents and joint readings
     ([`stiffness/`](stiffness/README.md); 12 N/mm, 7.5–21).
   - **What it decides.** **0.2 mm or less at 10 N sideways (50 N/mm or stiffer): switch to A.** Anything from 0.2
     to 1.3 mm: stay with C. The simulations' windows for the motor and the turned clip assumed 10 N/mm sideways and
     30 N/mm down ([motor](#how-accurately-to-teach-the-motor), [clip](#how-accurately-to-teach-the-turned-clip)).
   - **Switching decks means teaching again.** Every saved pose records the deck it was taught on, and the scripts
     refuse a pose from another deck: its angles would point at the old deck's spots.
3. **The motor step, taught and repeated by the arm** (`motor_step.py`, PR #115), with the plate in its nest and
   no clip.
   - **Set up.** Set out the deck (the section above), with try 1's `poses.json` renamed, and `DECK = "C"`. Put a
     motor in the cradle, **shaft toward the cradle's low stop, pushed back against the tall stop, and its leads
     coming out of the side away from the arm**, as the template's "shaft" and "leads" arrows at the cradle show. Lay
     the leads flat on the table, away from the arm, curving toward the template's top edge past the auger holder's
     hatched box: straight out of the grommet they run into the holder
     ([why](iterations/motor-lead/README.md#the-auger-holder)). Leave them loose: taped down where they lie, they
     go taut on the way to the plate ([why](iterations/motor-lead/README.md#taping-the-lead-down)). If they must be
     taped, leave at least 25 cm loose between the motor and the tape.
     The arm only turns the motor about the vertical. Its leads leave a side face near the back, through a grommet
     3 mm proud. The plate has room for it on the side away from the arm on every deck. With the leads down, the
     motor sits on its grommet in the cradle ([`iterations/motor-lead/`](iterations/motor-lead/README.md)). Check it
     read-only first: `$P motor_step.py` prints the deck, both places and their J5.
   - **Teach** `motor_pick` and `motor_release` (`$P $A run -- $P motor_step.py teach --go`; the keys are in PR #115's
     README, "The motor step"; that section says to lay the leads straight out, but curve them as above). At the
     cradle, look first with the sleeves' tips just over the motor's top (`:down 27` from the travel height), then
     10 mm over the pick (`:down 15.5` more). Centre the sleeves along the motor, or up to 1 mm toward the shaft:
     centred, their back edges clear the leads' grommet by only 1.4 mm. `g` should read about 63 mm. About 66 means a
     sleeve is on the grommet: teach mode says `CHECK`, and a run would refuse the pick.
   - **Over the slot, look twice** ([checked in PR #115's simulator](iterations/teach-looks/README.md)): first with
     the motor's underside about 2 mm over the wall's top (`:down 5` from the travel height), then 5 mm over the
     let-go height (`:down 28.5` more). PR #115's README goes straight to `:down 33.5`, which takes the motor past the
     wall's top before anyone looks, so a spot 1–2 mm off toward the wall would land it on the wall's top. Let-go: the
     motor's underside 0.3 mm over its seat, its front face 0.5 mm back from the wall (touch the wall at 0.1 mm a
     press, then come back 5 presses), square within 1°.
   - **Then** `repeat --name motor_release --times 5`, `run --until above`, `--until grip`, `--until release`, and
     `run --runs 10`. Between runs, lift the motor out of the plate and put it back in the cradle against its stop.
   - **What a run does.** It carries the motor at 76 mm, not 78.5: at 78.5, A's cradle had 0.1° of J5 to spare
     ([`iterations/motor-travel/`](iterations/motor-travel/README.md)). It goes down slowly from 3 mm before the
     sleeves reach the motor's top, and from where the motor is 3 mm over the wall's top, and comes up slowly. A
     run with `--yes` and nobody looking is left ungraded, not called an A.
   - **Grade by eye.** The arm can't feel a motor that went down crooked. A: on both rails, flush, boss down the
     slot.
4. **The clip step on the plate in the nest,** with the motor the arm put in the slot.
   - **Set up.** Teach `clip_pick` and `clip_release` afresh (`clip_step.py teach --go`), since a run goes only to
     taught poses. Redo `--until above`, `--until grip` and `--until release` on the new poses before a full run;
     for A also `--until ease`. With `DECK = "C"` the script refuses `--until ease` by itself: a turned clip let go
     over the wall tips toward the motor.
   - **Check `clip_release` with `clip_step.py repeat --name clip_release`** (or `k`, which on PR #115's branch lifts
     no higher than the travel height). `SLOW_LAST_MM` stays at 10 there; on PR #114's branch as it is, set it to 5
     ([why](#slow-last)).
   - **For version C,** teach the press 0.1–0.2 mm toward the pinion from centred (`a`, the section above), and
     within 0.5 mm along the wall: further off along it, the 2 A press stop can trip before the snap, since at C's
     let-go 2 A on J4 or J5 is only 6–9 N sideways ([`stiffness/`](stiffness/README.md)).
   - **What happens.** Centred, the grip's friction on the fin (9.6 N) carries the snap, so the clip is on before
     anything slips. The last 1.6 mm of `PRESS_MM` then slides the sleeves 1 mm down the fin onto the cap and
     presses 0.6 mm past seated.
   - **Grade by eye.** A held clip is seated 14.1 mm into the 15.7 mm press, so on C the script looks for 13.6 mm
     and suggests A for a press stop that trips while the sleeves slide down the fin (PR #114 looked for 14.6 mm and
     suggested B). Either way, if the clip clicked on and holds when pulled, it's an A. PR #115's dry run models the
     held press (it went on in every run), so its grades for C mean something now.
5. **The motor, then the clip, in one go:** `motor_step.py run --go`, then `clip_step.py run --go`, each through
   `arm_power.py run`, with both sets of poses in the same `poses.json`. Reset between pairs: the motor back in the
   cradle, a clip in the rack's first place, the plate empty.

## What to write down

- The J6 reading with the fingers along the reach, at the cradle (PR #83 says −25.7°).
- Whether J6 reaches +60° without pulling the cable.
- The press: the peak force on the kitchen scale by hand, and the arm's current rise (PR #114 logs it) when it
  presses the same clip. That turns the 2 A press stop into newtons. Here, a 20 N press needs 4–5 N·m on J2 and J3
  ([`torques.py`](torques.py)).
- How far each landing is from its taught pose (PR #114's `repeat` mode).
- The arm's stiffness along the wall, across it and down (N/mm), and for each motor try: how far back from flush it was let go, whether it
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
  - **Every snap goes on with under 15 N** pressed square on, so the arm can push each one. Held off-centre, the
    turned clip took up to 17 N in MuJoCo. The motor clip's legs reach 0.99 % strain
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
| [`settings_check.py`](settings_check.py) | Monday's check that PR #114's and PR #83's settings files are set for the chosen version (reads them; no arm) |
| [`pr114-dry-run-c/`](pr114-dry-run-c/README.md) | Version C through PR #114's own dry run: plan, teach, repeat and runs on its simulated arm |
| [`pr114-dry-run-a/`](pr114-dry-run-a/README.md) | Version A through the same dry run: no plan at PR #114's defaults, every step with `SLOW_LAST_MM = 5` and `TRAVEL_Z_MM = 87`; `j5_along_paths.py` finds the climb |
| [`pr114-dry-run-b/`](pr114-dry-run-b/README.md) | Version B through the same dry run: the plan on the template's spots (from PR #114's solver), then taught, repeat and runs, with J6 to +60 |
| [`fixtures.py`](fixtures.py) | The cradle, the turned clip and its rack in CadQuery, sliced in Bambu Studio |
| [`torques.py`](torques.py) | Joint torques along the plan and for the press, and the grip against slip |
| [`ways.py`](ways.py) | The versions side by side |
| [`insertion.py`](insertion.py) | The motor let down into the plate's slot, from a hand as stiff as an arm: where it can be let go |
| [`cradle_pick.py`](cradle_pick.py) | The motor picked out of its cradle with the hand off to one side |
| [`held_press.py`](held_press.py) | The turned clip pressed on while the fingers still hold it: where it goes on, by the arm's stiffness |
| [`shigley.py`](shigley.py), [`fea/`](fea/RESULTS.md) | Shigley's formulas and CalculiX on every snap, pin, press fit and the sleeves, with the weak parts redesigned and re-sliced |
| [`doser_sim.py`](doser_sim.py) | The doser's function with the changes |
| [`CHECKLIST.md`](CHECKLIST.md) | Monday on one page, in order |
| [`iterations/wall-chamfer/`](iterations/wall-chamfer/README.md) | The wall's back chamfer: the motor's let-go window by chamfer, grip and arm stiffness (MuJoCo), the clip with it, the re-sliced plate, and the wall with and without it in CalculiX |
| [`iterations/wall-fillet/`](iterations/wall-fillet/README.md) | After Monday: a fillet where the outer rail's lip meets the wall, against the motor and the clips (CadQuery), in CalculiX, and sliced |
| [`iterations/motor-lead/`](iterations/motor-lead/README.md) | The motor's leads: which way round it lies in the cradle, checked four ways against the plate, the cradle and the sleeves; and the whole 500 mm lead through both steps in MuJoCo, three ways round on each deck |
| [`iterations/slot-fit/`](iterations/slot-fit/README.md) | The motor's slot in Bambu Studio's G-code, layer by layer, in both of Monday's plate slices: 22.30 mm, as drawn |
| [`iterations/teach-looks/`](iterations/teach-looks/README.md) | Teaching the motor with a look before it reaches the wall's top: PR #115's teach mode in its simulator, with the slot's spot right and 1.5 mm over the wall |
| [`iterations/motor-travel/`](iterations/motor-travel/README.md) | The motor's carry height, 76 mm instead of 78.5: J5 at every deck's spots, and MuJoCo's whole plan on decks C, A and B |
| [`print-plan/`](print-plan/README.md) | Monday's prints across the A1 minis and the H2D: slices with each printer's own start G-code, schedules, and the `@claude-print` comments |
| [`stiffness/`](stiffness/README.md) | The arm's stiffness at Monday's poses from PR #83's logged currents and joint readings, and what try 2's push should read |
