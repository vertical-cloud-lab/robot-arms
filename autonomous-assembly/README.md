# Autonomous assembly: the workflow

How to get the lab's PiPER arm building a machine from printed and bought parts. It's written for any machine, not
only the powder doser it came from.

**Where it comes from.** The first try was the powder doser, on [#94](https://github.com/vertical-cloud-lab/robot-arms/issues/94)
and [PR #95](https://github.com/vertical-cloud-lab/robot-arms/pull/95): three weeks, 25 `@claude` runs (about 35 h)
and 108 commits. By 22 Dec 2026 the doser had been redesigned so the arm could build all of it except the soldering and
wiring, and the whole build had been simulated. Nothing had yet been printed or tried on the arm. A lot of that time
went on work that had to be redone once something turned up late. [`lessons/2026-12-22-powder-doser.md`](lessons/2026-12-22-powder-doser.md)
looks back at it, and every rule below points to the lesson it came from.

**It changes as we go.** Every `@claude` run that works on an arm assembly ends by writing down what it learned, and
changes this file when a lesson changes how the next project should work ([Keeping it up to date](#keeping-it-up-to-date)).

## On one page

| Stage | What happens | Where | Time, next time (a guess) | Done when |
|---|---|---|---|---|
| [0. Check the cell](#0-check-the-cell) | Compare [`cell/piper-cell.yaml`](cell/piper-cell.yaml) with the bench: a photo from above, anything new on the table, the numbers still marked "assumed" | lab 15 min, then remote | 30 min | every number the plan needs is measured, or marked as a guess |
| [1. Intake](#1-intake) | Pin the machine's CAD and assembly notes, and fill in a machine file | remote | 1–2 h | every part and joint listed, with what each joint sets |
| [2. Screen](#2-screen) | [`screen.py`](screen.py) sorts each joint: the arm as it is, with checks, with a printed station, after a design change, or a person | remote | 15 min | the machine's owner agrees what changes and what stays a person's job |
| [3. Riskiest joint, by hand](#3-the-riskiest-joint-by-hand) | Print the riskiest changed joint on its own, try it by hand, measure friction and the push | remote, then lab | a day, mostly printing | it fits, snaps and holds by hand, with the numbers written down |
| [4. Design changes](#4-design-changes) | Change the CAD; check fits, paths, what each joint sets, supports and forces | remote | 1–2 days | every check passes and the owner agrees |
| [5. Deck and plan](#5-deck-and-plan) | Lay out the deck inside the cell's limits, plan every move, make nests from the plan, simulate it with physics | remote | 1–2 days | every pose inside the limits with room to spare, every part held by shape, each insertion's window known |
| [6. Print](#6-print) | Slice each part for the printer it's going on, check each slice, split the prints across printers | remote, then lab | printer hours | every slice passes the check |
| [7. Arm code and dry run](#7-arm-code-and-a-dry-run) | Teach-and-repeat steps on PR #114/#115's code, a dry run on the simulated arm, an independent read of the runbook against the code | remote | half a day | the dry run passes and the one-page checklist is read against the code |
| [8. Tries on the arm](#8-tries-on-the-arm) | One step at a time, then repeats; every attempt logged; video | lab | half a day to a day | a success rate for each step |
| [9. Close-out](#9-close-out-every-run) | A lessons file; measured numbers into the cell file; this workflow updated | remote | 15–30 min | done at the end of every run, not just the last |

The times assume a machine about the size of the doser and the tools here. On #94/#95, stages 0, 3 and 8
hadn't happened after three weeks, and 6 and 7 stopped short of printing and the arm (slices and dry runs only),
while stages 4 and 5 were done several times over.

## The five rules that would have saved the most time

1. **Get a physical answer first** ([lesson 1](lessons/2026-12-22-powder-doser.md#1-three-weeks-and-nothing-printed)).
   The doser's riskiest joint, a printed clip snapping onto the plate's wall over the motor, was sliced on 3 Dec as a 44 min test piece and a 14 min clip.
   It still hadn't been printed three weeks later (until 21 Dec its slices carried the wrong start G-code, so they
   couldn't have been printed as committed). Meanwhile simulation after simulation varied friction from 0.2 to 0.5,
   which a hand test of the printed clip would have measured, and the arm's stiffness from 7.5 to 50 N/mm, a few
   minutes' test on the powered arm. A day of printing and half an hour at the bench come before any detailed
   simulation.
2. **Plan inside the real cell from the start** ([lessons 2 and 3](lessons/2026-12-22-powder-doser.md#2-two-weeks-of-plans-outside-the-real-cells-limits)).
   For two weeks the plans used the simulator's joint limits. The real cell allows J1 only −20° to +70° and J6 only
   −52° to +38°, and the simulator's J6 is 64.3° off the arm's. Every layout had to be redone. Load
   [`cell/piper-cell.yaml`](cell/piper-cell.yaml) in every script, and never use a simulator's defaults.
3. **Let shape, not friction or a weld, hold every part** ([lessons 4 and 5](lessons/2026-12-22-powder-doser.md#4-people-caught-the-physics-in-the-videos)).
   Both times a person watched a video, they spotted a part the plan only held up by friction: a motor that would
   tip, then parts resting on flat trays. Simulated with real contacts, 2 parts fell and 13 of 31 moved with nothing
   pushing them. Grasps welded to the hand hid a motor that lands on the wall's top. Check every moment a part is let
   go with physics, and every insertion once with a friction grip.
4. **Design the machine for one hand that can't spin or feel** ([lessons 6 and 7](lessons/2026-12-22-powder-doser.md#6-the-design-change-was-the-big-win)).
   Replacing the motor's four screws with a slot and a snap clip cut that step from 195 s to 29.7 s, the biggest
   single gain of the project. Run [`screen.py`](screen.py) before any CAD, and follow the
   [design rules](#design-rules-for-this-arm).
5. **Small steps, each with a gate** ([lessons 9, 12 and 15](lessons/2026-12-22-powder-doser.md#9-every-independent-review-found-real-problems)).
   One stage per `@claude` run, a pull request per stage, an independent review at the end of each, and a one-page
   checklist for anything a person does in the lab.

## The stages

### 0. Check the cell

The cell file holds every limit a plan has to respect: joint windows, the simulator-to-arm offsets, reach, grip,
keep-out boxes, printers and materials, each with where it came from and how far to trust it (`rule`, `measured`,
`estimated`, `assumed`, `vendor`).

- **In the lab (15 min):** a photo of the table from above; anything new on it (on #95 an auger holder turned up in
  the best reach and had no keep-out box); whether the camera mount or the finger sleeves have changed.
- **Measure what the plan will lean on** if it's still `assumed`: see [IDEAS.md](IDEAS.md), "a cell calibration hour".
- **If the real arm's settings changed** (PR #83's `settings.py`, PR #114/#115's `clip_settings.py`), they win:
  update the cell file and say so in the lessons file.

### 1. Intake

- **Pin the sources.** Link the CAD at a fixed version and copy what the project needs into the repo or a Hugging
  Face dataset. On #95 the CAD lived in `/tmp` and every run re-fetched it from Onshape against the lab's yearly API
  allowance ([lesson 13](lessons/2026-12-22-powder-doser.md#13-the-source-cad-lived-in-tmp)).
- **Fill in a machine file** from [`templates/machine.yaml`](templates/machine.yaml): every part (size, mass,
  printed or bought, supports, whether it rests stably) and every joint (fastener, which way it goes in, clearance,
  lead-in, push, height, and what it sets, such as a gear's centre distance).
- **List what nobody draws:** cables and which way they leave, which way round a part has to go, what's already on
  the table ([lesson 11](lessons/2026-12-22-powder-doser.md#11-things-nobody-listed)).
- **Say how you'll know it still works:** the machine's own test and the numbers it has to hit.

### 2. Screen

```bash
python autonomous-assembly/screen.py autonomous-assembly/machines/<machine>.yaml --out <machine>-screen.md
```

It sorts each joint into one of five verdicts and says why: the arm as it is, the arm with checks, the arm with a
printed station, a design change, or a person. Then it explains each finding and what worked on the doser. It
reproduces what #95 worked out by hand: of powder-doser#193's 15 joints as designed, 11 need a design change
([report](examples/doser-193-screen.md)); of the changed doser's 20, none do, and 3 stay with a person
([report](examples/doser-arm-screen.md)). It's a checklist in code, not a simulation, and it lists what the machine
file is missing instead of guessing.

**Gate:** agree the list with the machine's owner (for the doser, the powder-doser team). It's their design.

### 3. The riskiest joint, by hand

Pick the joint the screen and your judgement say is riskiest: usually the tightest fit, the first snap, or the
step the rest depends on. Model it on its own as a small test print (#95's `wall-test-print` is the motor's corner of
the plate: 44 min instead of 2.5 h). Then, in the lab:

- does it fit, and does it go together by hand the way the arm would do it (dropped from just above, pushed straight down)?
- the push to seat it, on a kitchen scale, and the pull to get it off;
- friction: tilt the piece until the part slides (friction = tan of that angle);
- photos and a short video in the thread.

Measured numbers go into the machine file, or the cell file if they're about the arm or the materials. **Only then
start the detailed simulation.**

### 4. Design changes

- **Change the source CAD, not a redrawing of it**, so the checks compare like with like (#95's
  [`arm_doser.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/arm-doser/arm_doser.py)
  builds each changed part from powder-doser#193's own part).
- **Checks:** nothing overlaps at rest (0 mm³ against the bought parts' own STEP files), every part's path in is
  clear, and nothing a joint *sets* moves
  ([`check_doser.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/arm-doser/check_doser.py)).
- **Snaps under 15 N**, worked out with Shigley's cantilever formulas
  ([`snap_forces.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/arm-doser/snap_forces.py),
  [`shigley.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/shigley.py)),
  then CalculiX on the part as it's sliced, not a solid, for anything near its strain limit
  ([`as_printed.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/as_printed.py),
  [`fea/`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/fea/RESULTS.md)).
- **No supports**, checked by slicing in Bambu Studio with supports off.
- **Does it still work?** Simulate the machine's own function before and after
  ([`doser_sim.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/doser_sim.py)).
- **Gate:** checks pass, an independent review of the CAD and checks, and the owner agrees.

### 5. Deck and plan

- **Load the cell file.** Joint windows, the J6 offset, keep-out boxes and the sleeves' reach all come from it.
- **Grasps first.** Every grasp at one station has to fit J6's 90° window at once. Turn grasp features (tabs, fins)
  in the CAD so they close the same way; on #95 that took J6's room at the nest from 1.2° to 26.6°
  ([lesson 7](lessons/2026-12-22-powder-doser.md#7-grasps-at-one-station-have-to-close-the-same-way)).
- **Compare a few ways of doing it** with the same checks, and pick on the smallest margin, as Monday's versions
  A to D were ([`ways.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/ways.py),
  [`layout_search.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/layout_search.py)).
- **Build low.** Pointing straight down, the sleeves' tips reach only 79–86 mm above the table, 175–295 mm out.
  Machines get built lying down or in a well, legs last.
- **Every resting state in physics:** each part where it waits, and the machine after every step, level and tilted,
  at low friction ([`deck_physics.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/deck_physics.py)).
  Nests come from the parts' own undersides
  ([`deck_fixtures.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/deck_fixtures.py)).
- **Every insertion once with a friction grip and a compliant arm**, mapping how far off it can be let go and
  still go in ([`insertion.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/insertion.py),
  [`held_press.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/held_press.py)).
  The window has to be wider than the arm's repeat.
- **Contact check** of every frame: no arm link, camera mount or part in hand touches anything it shouldn't.
- **Gate:** every pose inside the limits with room to spare, every part held by shape, every insertion window
  known, and an independent review.

### 6. Print

- **Read the printer first:** nozzle diameters and what's loaded (over the LAN from a Pi, read-only).
- **Slice with each printer's own profile**, then check every slice before it's committed: on #95, all 48
  slices committed before 21 Dec carried Bambu Studio's generic start G-code, for up to 18 days
  ([lesson 8](lessons/2026-12-22-powder-doser.md#8-the-labs-own-tools-the-way-the-lab-uses-them);
  [`print_plan.py --check`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/print-plan/print_plan.py)).
- **Split across the lab's printers** ([`print-plan/`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/print-plan/README.md)):
  Monday's parts took about 3.5 h on all three printers against 8 h on one A1 mini.
- **Send** with `@claude-print` (CLAUDE.md has the rules). A person then posts the print's GitHub link in the lab's
  printing Slack channel (`@claude` runs have no Slack).

### 7. Arm code and a dry run

- **Build on the code that already runs the arm,** PR #83 (power, limits, keep-out boxes, stopping on a current
  jump), and on what's been built on it and dry-run so far: PR #114 (teach and repeat, the clip step) and PR #115
  (the motor step, one `DECK` line).
- **Teach, don't calculate, the poses that need precision.** On PR #83 the gripper ended up about 1 cm further out than calculated.
- **Dry-run the real arm's own code on the plan's poses.** It behaves differently from the simulation: PR #114's
  run climbed 3 mm before letting go, which only its own dry run showed
  ([lesson 10](lessons/2026-12-22-powder-doser.md#10-the-real-arms-code-has-its-own-behaviour)).
- **A one-page checklist** for the person in the lab (#95's
  [`CHECKLIST.md`](https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/monday/CHECKLIST.md)),
  read against the code by someone who didn't write it. All five of the Monday runbook's reads found problems.

### 8. Tries on the arm

- **Safety:** someone at the E-stop, the workspace clear, and the person says so in the same request that asks for
  motion.
- **In order:** the read-only check, teaching, `repeat` (how precisely the arm goes back to a taught pose), each
  `--until` step on its own, then full runs, then repeats.
- **Log every attempt** in the trials database (`trials_db/`, which `@claude` runs refresh), and put the video on
  YouTube.

### 9. Close-out (every run)

See [Keeping it up to date](#keeping-it-up-to-date).

## Design rules for this arm

What the PiPER, as the lab has it, can and can't do, and what to design for. [`screen.py`](screen.py) checks
most of them; the numbers come from the cell file.

| Rule | Why | On the doser |
|---|---|---|
| Parts go in **from above**, in a straight line | Straight down is what the arm does best. Near the bench its tool tilts at most 45–75° from straight down, away from itself | The 22 mm bore opened upward into a slot |
| **No turning** more than a quarter turn | J6 turns through a 90° window (the wrist camera's cable), and no joint spins round | 4 screws (154 s of ratcheting) became a snap clip |
| **One hand**: nothing held behind or in line at the same time | It has two fingers on one wrist | Hinge bolt and locknut became pins in open-top seats under snap caps |
| **Pushes of 15 N or less** | The arm's own weight covers the first 15 N or so; beyond that, a lever press | Every snap tuned to 3.5–12.5 N; the servo pinion's 280–490 N stays a person's job |
| **Lead-ins of 1 mm at 45°** on every insertion edge, and **aim against a stop** | Calculated poses miss by about 10 mm, taught ones by far less, but tight fits need forgiveness | A 1 mm chamfer let the motor miss by 0.5 mm toward the wall |
| **Every part held by its shape** wherever it's let go | Let go on a flat surface, parts tip, roll and slide | A cradle for the motor, a stand jig, 31 nests made from the parts' undersides |
| **Grasp features turned so every grasp at a station closes the same way** | J6's 90° window has to fit them all | The clip's tab turned into a fin: 1.2° of room became 26.6° |
| **Build low**: work under about 80 mm, 200–300 mm out | Pointing straight down, the 162 mm sleeves can't reach higher | The legs stand in a well; the highest push is 6 cm up |
| **No supports** | Snapping them off takes two hands | Gear cradles, webs, a sleeve round the auger |
| **Fits the A1 mini** (180 mm) or is worth the shared H2D | Most prints go on the A1 minis | A 175 mm auger, a shorter bracket, the Base in halves |
| **No heat in the cell** | Fire safety | A person solders boards in batches, elsewhere |
| **Cables and plugs stay a person's job**, routed away from the arm and loose | The arm can't feel; a taped lead dragged the motor off its seat in simulation | Leads out of the side away from the arm |
| **Keep what the joint sets** (centre distances, axes) | The machine has to work as before | Every changed joint checked against powder-doser#193's |

## Asking `@claude` for each stage

One stage per run works better than "use your full 6 hours": each run ends at a gate, with a short summary to
check. Some examples:

- **Intake and screen:** `@claude Stage 1–2 of autonomous-assembly for <machine>: fill in a machine file from
  <pinned CAD link> and <assembly notes link>, run screen.py, and post the joint table. Don't design anything yet.`
- **The riskiest joint:** `@claude Stage 3: design the <joint> as a small test print, slice it for the A1 mini
  with its own profile, and tell me what to try by hand.`
- **After a lab session:** `@claude Here are today's measurements: <numbers, photos>. Put them in the cell file or the
  machine file, rerun what depends on them, and write the lessons file.`
- **A review:** `@claude Read <runbook> against <code> as someone who didn't write either. List what's wrong; don't fix it yet.`

Put the stage number and the gate in the request, say what not to do yet, and say if the workspace is clear when you
want the arm to move.

## Keeping it up to date

**Every `@claude` run that works on an arm assembly ends like this** (CLAUDE.md and the
[`autonomous-assembly` skill](../.claude/skills/autonomous-assembly/SKILL.md) tell it to):

1. **A lessons file**, `lessons/<YYYY-MM-DD>-<slug>-<comment id>.md`, one per run (the comment that started it), written from
   [`lessons/TEMPLATE.md`](lessons/TEMPLATE.md): what was done, what turned up late or had to be redone and what it
   cost, what was measured, and which rule it changes. One file per run means two branches never edit the same lines.
   A branch that doesn't have this folder yet (such as #95's) can still add its lessons file there.
2. **Measured numbers into [`cell/piper-cell.yaml`](cell/piper-cell.yaml)**, with their source and status. On a branch
   without this folder, list them in the lessons file instead, so there's no second copy of the cell file to merge.
3. **This README and [`IDEAS.md`](IDEAS.md)**, only when a lesson changes how the next project should work: a new
   rule, a stage in a different order, an idea done or dropped.
4. **The screen**, when a lesson is a rule it can check: a rule in [`screen.py`](screen.py), a test in
   [`test_screen.py`](test_screen.py), and the example reports regenerated.
5. **The clock**, at the end of a project or a long stretch of one:
   `python autonomous-assembly/run_hours.py fetch <PR> > autonomous-assembly/lessons/<date>-runs.csv`, then its
   `plot`, into the lessons file. The powder doser is the baseline to beat: 25 runs and 34.6 hours on #95 before
   anything was printed.

## What's here

| File | What |
|---|---|
| [`README.md`](README.md) | This workflow |
| [`IDEAS.md`](IDEAS.md) | Ways to make it quicker and simpler, ranked, with their status |
| [`lessons/`](lessons/) | One file per run: what it learned. [`2026-12-22-powder-doser.md`](lessons/2026-12-22-powder-doser.md) looks back at #94/#95 |
| [`cell/piper-cell.yaml`](cell/piper-cell.yaml) | The real cell's limits, each with its source and how far to trust it |
| [`templates/machine.yaml`](templates/machine.yaml) | The intake for a new machine |
| [`screen.py`](screen.py), [`test_screen.py`](test_screen.py) | The joint-by-joint screen and its tests (`python -m unittest discover -s autonomous-assembly`) |
| [`examples/`](examples/) | The powder doser as designed and as changed for the arm, with their screens |
| [`run_hours.py`](run_hours.py) | How long a PR's `@claude` runs took, from their progress comments, as a CSV and a chart |

The tools the stages point to are on #95's branch, `claude/issue-94-20261201-2147`, until it merges. Links here are
pinned to its commit `27a447f`.
