# The powder doser, #94/#95: looking back over 1–22 Dec 2026

**The project.** [#94](https://github.com/vertical-cloud-lab/robot-arms/issues/94) asked whether the PiPER could build
the lab's 25 powder dosers ([powder-doser#181](https://github.com/vertical-cloud-lab/powder-doser/issues/181)) from
parts kept within its reach. [PR #95](https://github.com/vertical-cloud-lab/robot-arms/pull/95) is the design and
simulation half. PRs [#114](https://github.com/vertical-cloud-lab/robot-arms/pull/114) and
[#115](https://github.com/vertical-cloud-lab/robot-arms/pull/115) are the real-arm code for its first two steps, and
[#112](https://github.com/vertical-cloud-lab/robot-arms/pull/112) and [#113](https://github.com/vertical-cloud-lab/robot-arms/pull/113)
added the trials database along the way.

**Where it got to by 22 Dec.** The doser was changed so the arm can build all of it but the soldering and wiring:
no screws, no tools and no supports. The whole build was planned and checked in MuJoCo, with a fixture for every
part. Two real-arm steps had been written and dry-run on a simulated arm. **Nothing had been printed, and the arm
hadn't tried any of it.** The trials database's last arm session is 12 Dec. mpzy's own logs have nothing newer, and
its checkout is still on PR #83's branch (read-only check, 22 Dec). So the first try planned for Monday 21 Dec
didn't happen, and every lesson below comes from planning and simulation.

**What it took.** 25 `@claude` runs on #95 before this one, about 35 hours between them, plus the run on #94 that opened it; 108 commits; about 25,700 lines of Python in
55 scripts, 5,400 lines of README, and 594,000 lines added in all (most of them STEP files and slices).

![25 @claude runs on #95, 34.6 hours, and nothing printed or tried on the arm yet](2026-12-22-powder-doser-runs.png)

Each run's length is its progress comment's last edit minus its creation
([`2026-12-22-powder-doser-runs.csv`](2026-12-22-powder-doser-runs.csv), drawn by [`../run_hours.py`](../run_hours.py)).
The line climbs faster where runs overlapped. #95 had no runs from 4 to 15 Dec, while PR #83 ran on the real arm
(pick-and-place tries to 10 Dec, 369 cycle legs on 10 to 12 Dec); #95 later used those logs.

## Timeline

| Date | Run | What came out | What turned up late |
|---|---|---|---|
| 1 Dec | the run on #94 | an animation of the arm screwing a motor to the plate, without physics | |
| 2 Dec | [53 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7333319312) | MuJoCo physics, a printed saddle, a ratchet, the wrist camera mount | Sterling: the motor would tip, the camera mount was missing, and J6 can't spin round |
| 2 Dec | [42 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7356698992) | the printed fixtures as CAD | |
| 3 Dec | [5.4 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7367922876) | **the design change**: slot, cradle, snap clip. 195 s became 29.7 s; three independent reviews | each review found real bugs |
| 3 Dec | [1.6 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7372828616) | Bambu Studio slicing, FEA of the clip as printed, a table grid, no heat in the cell | Sterling: slice in Bambu Studio, model the part as printed |
| 15 Dec | [1.2 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7750670855) | the cell from a bare table, a short doser for the A1 mini | |
| 16 Dec | [8 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7762317202) | an overview and next steps | **the plan swings J1 and J6 far outside the real cell's limits** |
| 16 Dec | [29 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7763927442) | step 2 in RoboSimStudio, with a friction grip | **the motor lands on the wall's top and tips** unless aimed 0.5 mm back |
| 16 Dec | [14 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7763991359) | is there a print queue; has the clip been printed | **the clip had never been printed** |
| 17 Dec | [45](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7819476322) and 15 min | the trials database, PRs #112 and #113 | |
| 17 Dec | [23 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7822957872) | a second clip, with a gap behind its tongue | |
| 17 Dec | [38 min, then an error](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7823017938) | the layout redone inside the real limits | **the simulator's J6 is 64.3° off the arm's**; the run ran out of credits with nothing committed |
| 17 Dec | [1 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7823084592) | the clip step on the real arm, with teach mode: PR #114 | the grid's height doesn't fit under the sleeves' reach |
| 18 Dec | [37 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7829989394) | a plan for the rest of the build | |
| 18 Dec | [3.4 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7830978991) | the whole doser changed for the arm: arm-doser | an independent review found printing and geometry mistakes |
| 18 Dec | [14 min](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7831007056) | the layout continued | **the camera mount hits the plate** at the only J6 the nest allows |
| 20 Dec | [5.3 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7882112701) | Monday's plan: four versions, layouts inside the limits, Shigley and CalculiX, dry runs of PR #114 | **PR #114's run climbs 3 mm before letting go**; five reads of the runbook all found problems |
| 21 Dec | [4.5 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7900426782) | Monday's plan iterated, PR #115, a one-page checklist | **all 48 slices then committed had the wrong start G-code**; the motor's 500 mm lead and which way round it goes |
| 21 Dec | [3.3 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7918631742) | the whole build planned and filmed, a 175 mm auger | the plan leaves J6's window on half its 32 steps and uses J1 ±150° |
| 21–22 Dec | [2.9 h](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7927542405) | physics of every resting state, 31 nests, a stand jig | Sterling: parts held only by friction. **2 fell and 13 of 31 moved** |

Five more runs answered questions (whether the lab had used OpenSimStudio, what to do in person and what remotely, the
trial data, the models and skills, a plain explanation of the doser) and changed no files.

## What worked, and should be kept

- **Changing the machine for the arm.** The slot and snap clip, and later the whole arm-doser, did more than any
  amount of motion planning could have.
- **The lab's own tools, the way the lab uses them:** Bambu Studio with each printer's own profile, CalculiX on the part
  as sliced, MuJoCo with Menagerie's PiPER, and Shigley's formulas for every snap.
- **Teach and repeat** on the real arm's own code (PR #114, PR #115), dry-run first.
- **Independent reviews** at the end of each round.
- **A one-page checklist** for the person in the lab, with the long reasoning kept in the runbook.
- **The trials database**, so the first real try is logged from its first attempt.
- **Tools worth reusing**: `deck_physics.py` (every resting state), `deck_fixtures.py` (nests from the plan),
  `insertion.py` and `held_press.py` (how far off a part can be let go and still go in), `print_plan.py --check` and
  `settings_check.py` (gates before a print and before a run).

## Lessons

Each lesson says what happened, what it cost, and the rule it gives the workflow.

### 1. Three weeks and nothing printed

- **What happened:** The wall test print and the clip were designed and sliced on 3 Dec: 44 min and 14 min on the A1 mini. Runs on 3, 16, 20 and 21 Dec
  each said to print and hand-test them first. As far as GitHub shows, nobody has, and until 21 Dec the committed
  slices carried Studio's generic start G-code ([lesson 8](#8-the-labs-own-tools-the-way-the-lab-uses-them)), so they
  couldn't have been printed as committed. Meanwhile the simulations
  varied friction from 0.2 to 0.5 and the arm's stiffness from 7.5 to 50 N/mm, because nobody had measured either.
  The let-go maps changed a lot across that range (15 of 15 places at friction 0.35, 7 of 15 at 0.5).
- **Cost:** much of the 20 and 21 Dec runs (9.8 h between them) went on hedging against those two unknowns: four
  versions of the deck, chosen between on the arm's stiffness; insertion windows at several stiffnesses and
  frictions; a stiffness estimated from logs. A kitchen scale, a tilt test and a luggage scale would have narrowed
  them in half an hour.
- **Rule:** stage 3 comes before detailed simulation. Print the riskiest joint on its own, test it by hand, and
  measure what the simulation will depend on.

### 2. Two weeks of plans outside the real cell's limits

- **What happened:** From 1 to 15 Dec every layout used Menagerie's J1 range (±150°) and the arm's hand-measured J6 range (−55…+180°,
  from the Teleoperation README), applied in Menagerie's degrees, which are 64.3° off the arm's. On 16 Dec a 7-minute check against PR #83's
  `settings.py` found the plan swinging J1 from −103° to +140° and J6 through 196°, against the real cell's
  −20…+70° and −52…+38°. Fitting the layout inside them took a run that died with nothing committed, a run that
  stopped on a camera-mount collision, and much of the 20 Dec run. Even after that, the 21 Dec full-assembly plan
  used J1 ±150° and left J6's window on 16 of its 32 steps: it reported the window but didn't enforce it.
  The J6 window and offset are written into at least six scripts.
- **Cost:** every layout from before 16 Dec, and the full-assembly plan still, don't fit the real cell.
- **Rule:** one cell file ([`cell/piper-cell.yaml`](../cell/piper-cell.yaml)) that every script loads, checked
  against the bench at stage 0. A simulator's own limits are never the plan's.

### 3. The simulator's arm isn't the lab's arm

- **What happened:** On 17–18 Dec, a run found that the fingers' direction at a given J6 differs by 64.3° between Menagerie's model and the real arm.
  Because the fingers look alike, the model can't tell that from 64.3° ± 180°, which decides which side of the hand
  the camera mount is on. The lab's 162 mm finger sleeves, the camera mount and the real J5 limit also
  differ from the model's defaults.
- **Cost:** a nest layout that looked fine collided with the camera mount once the offset was applied; the
  half-turn question is still open.
- **Rule:** the model-to-arm mapping lives in the cell file, with what would settle it (one photo with the gripper
  pointing down at a known J6).

### 4. People caught the physics in the videos

- **What happened:** On 2 Dec Sterling saw that the motor would tip over on its own; MuJoCo agreed (it sagged 9.8 mm and tilted 24.5°). On 21 Dec he
  saw parts held only by friction; MuJoCo with real contacts found the back bracket and the Base falling off the
  stand and 13 of 31 parts on flat trays moving with nothing pushing them.
- **Cost:** two rounds of fixtures, and two videos re-rendered.
- **Rule:** check every resting state with physics from the first plan, level and tilted, at low friction
  (`deck_physics.py`), and make nests from the parts' own shapes (`deck_fixtures.py`).

### 5. Welded grasps hide failures

- **What happened:** In #95's simulations a grasp was a weld once both fingers touched, and snaps were welds. Rebuilt in RoboSimStudio with
  a friction grip and servo-driven joints (16 Dec), the motor landed on the wall's top and tipped. Aiming 0.5 mm
  back, or a chamfer on the wall, fixed it. The chamfer went into the CAD on 21 Dec.
- **Rule:** run every insertion once with a friction grip and a compliant arm, and map how far off it can be let
  go (`insertion.py`, `held_press.py`). Put a 1 mm lead-in on every insertion edge.

### 6. The design change was the big win

- **What happened:** Replacing four M2.5 screws, which need 160 ratchet strokes because J6 can't spin, with a slot and a snap clip
  took the step from 7 moves and 195 s to 4 moves and 29.7 s. It came on day 3, after two days of planning
  the screwed version. Later, every other joint in the doser went the same way (arm-doser, 18 Dec).
- **Rule:** screen every joint against the design rules before anything else (stage 2, `screen.py`).

### 7. Grasps at one station have to close the same way

- **What happened:** At the nest, the clip as drawn was gripped across the wall and the motor across its sides, 90° apart. J6's whole
  window is 90°, so 1.2° was left. Turning the clip's tab into a fin, so both grasps close the same way, left
  26.6°.
- **Rule:** decide grasp directions at design time and turn grasp features to match.

### 8. The lab's own tools, the way the lab uses them

- **What happened:** The first try at slicing used PrusaSlicer, and the first snap check took the clip's legs as solid plastic. Sterling
  asked for Bambu Studio and the part as printed (3 Dec): modelled bead by bead, the printed leg came out 0.72 as stiff. Then, for 18 days, every slice carried Bambu Studio's
  generic start G-code. On the A1 mini that meant no filament loaded from the AMS lite and a purge line past the
  bed's edge. A check written on 21 Dec caught it: all 48 slices then committed were redone, and all 62 now pass.
- **Rule:** slice with each printer's own profile, and check every slice before it's committed or sent.

### 9. Every independent review found real problems

- **What happened:** Three reviews on 3 Dec found bugs in the checks and in the clip's placing. The 18 Dec review found C-clip hooks that would
  print fused, misread solenoid ear holes and too much push on the stand pins. Five reads of Monday's runbook on 20 Dec
  all found problems. PR #115's review found 11 issues, and the 21 Dec read of the checklist against the code found 8.
- **Rule:** an independent review at the end of every stage, given the code and files rather than the conclusions.

### 10. The real arm's code has its own behaviour

- **What happened:** PR #114's run starts its slow last stretch at the let-go height plus 10 mm. Over the clip's wall that is above the
  travel height, so the arm climbs 3 mm first, and with that J5 runs out of room. Only running PR #114's own dry run on
  the deck's exact spots showed it (20 Dec).
- **Rule:** dry-run the real arm's own code on the plan's poses before calling a plan done.

### 11. Things nobody listed

- **What happened:** On 21 Dec a run worked out which way round the motor sits in its cradle and where its 500 mm lead goes. Taped down where it lay, the
  lead dragged the motor off its seat in simulation. The 20 Dec run found PR #83's auger holder in the arm's best reach,
  with no keep-out box.
- **Rule:** the intake lists cables, which way round parts go, and everything on the table.

### 12. Runs die, and long ones are hard to check

- **What happened:** The GitHub token lasts an hour, and usage credits run out. The 17 Dec layout run ran out after 38 min with nothing
  committed. The longest runs (5.4, 5.3 and 4.5 h) each covered several stages and ended with long summaries, so
  each conclusion was hard to check before the next run built on it.
- **Rule:** commit and push every 20 minutes or so; one stage per run, ending at its gate.

### 13. The source CAD lived in /tmp

- **What happened:** #193's parts were fetched from Onshape into `/tmp` by each run that needed them, against the lab's 2,500-call
  yearly API allowance. On 20 Dec a run took Onshape to be out of reach and skipped a check. `short_doser.py` reads
  its exports from `/tmp/pd` and `arm-doser/` from `/tmp/pd193`, so neither runs on a fresh checkout.
- **Rule:** at intake, copy the source CAD the project needs into the repo or a dataset, with the version it came from.

### 14. Printing sets the pace

- **What happened:** One short doser takes about 14.5 h of printing on an A1 mini (14 h 28 min); the motor step takes the arm about 30 s in simulation.
  Three of #193's parts don't fit the A1 mini.
- **Rule:** the screen flags parts too big for the A1 mini; split prints across the lab's printers; print fixtures once and reuse them.

### 15. One pull request for everything

- **What happened:** #95 holds the concept, the redesign, the fixtures, the slices, the decks and the videos' scripts: 108 commits, over 100
  files, 594,000 lines. Nobody can review that, so none of it is on `main`, and every later run reads it off a branch.
- **Rule:** a pull request per stage, merged as it passes its gate; big files in a dataset.

### 16. Long reasoning, short checklists

- **What happened:** Monday's runbook grew to 719 lines. The one-page `CHECKLIST.md`, added on 21 Dec, is what someone in the lab can follow.
- **Rule:** every stage that ends in the lab ends with a one-page checklist, read against the code.

### 17. Existing logs answer questions

- **What happened:** The arm's stiffness (about 12 N/mm across the wall) was estimated from PR #83's logged currents and joint readings,
  and the 1 cm error of calculated poses came from Clayton's runs 6 and 7 on PR #83 (`settings.py`'s `REACH_SHIFT_MM`).
- **Rule:** look in the trials database before assuming a number, and log every new attempt there.

## Measured

Nothing new was measured on the real cell. The cell file's `estimated` and `assumed` entries are what's left to measure.

## Changes this run made to the workflow

- Created this workflow, the cell file, the machine template, the screen and its tests, and the two doser examples.
