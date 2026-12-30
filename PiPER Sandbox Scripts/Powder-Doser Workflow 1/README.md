# Powder-Doser Workflow 1: auger pick-and-place

The PiPER finds the powder doser's auger in its test holder by AprilTags, pulls it out of the
holder's clips and puts it in a box, then grades the run A–F. Thirty runs at each of three
box spots measure how repeatable and accurate that is
([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)).

**Where this folder came from.** It is the workflow from PR #83's branch at
[`459196e`](https://github.com/vertical-cloud-lab/robot-arms/tree/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201):
the code, its tests, these docs, `calibration.json` and the box's CAD. The session records
stayed on that branch: runs 1–7, the cycle tests (among them the 3 h, 146-cycle run), the speed
tests, the video and poster builds, and the box's print record. A path below such as
`session-20261211/` means that commit, which is where [`trials_db`](../../trials_db/README.md)
reads them from. Only `session-20261204/fits/` is here, because `refit_lens.py` and
`find_auger.py` read it.

**Status (2026-12-10): the first auger in the box.** Run 5 picked the auger out of the clips
and put it in the box: grade A, 71 s ([`session-20261210/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/README.md)).
- **What changed for it:** the script sets no current limit of its own any more. How hard a
  joint pushes is up to the arm (its drivers, and its collision protection, at level 1 on every
  joint). The script stops a move only on:
  - a **spike** where nothing should touch the arm: a joint's current jumping by more than
    `SPIKE_A` (1 A) within half a second. The pull out of the clips expects contact, so it has
    none;
  - a **stall:** a joint 5° behind its target.
- **Measured on the real arm:** outside the pull, no joint's current jumped more than 0.37 A.
  The pull drew up to 5.0 A on J5 and 2.0 A on J4, which the old fixed limits (J5 4.5 A, J4 2 A)
  would have stopped. Every limit, and how to tune the spike check: [`LIMITS.md`](LIMITS.md).
- **Runs 1–4 (2026-12-04) were all C:** found and gripped, not picked up. Runs 1 and 2 misread
  the gripper; runs 3 and 4 stopped on the old J5 limit
  ([`session-20261204/`](https://github.com/vertical-cloud-lab/robot-arms/tree/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261204/)).
- **Every run** now writes each joint's currents to `results/traces/`, and
  [`plot_trace.py`](plot_trace.py) plots them.
- **Calibration.** `calibrate.py`'s card plus the tags flat on the table, refit together
  ([`refit_lens.py`](refit_lens.py)): 1.29 px RMS at the card, 1.44 px at the table tags.
  See [`calibration-20261203/`](https://github.com/vertical-cloud-lab/robot-arms/tree/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/calibration-20261203/) and `calibration.json`'s `refit`.
- **The camera** is at the arm's front left, (572, 603, 446) mm.

## One run

1. **Look.** Take a still with mpzy's camera, and find the holder and the box by their tags.
2. **Plan.** Work out every pose and path, and check them all before the arm moves:
   - every point is within the joint limits;
   - J1 stays inside `J1_RANGE_DEG`;
   - J6, the gripper's twist, stays inside its 90° window;
   - J4 is held at 0°;
   - nothing goes into a keep-out box (the A1 mini, the black shelf) or below the table.

   If anything fails, the run is graded F and nothing moves.
3. **Pick.**
   - Go above the auger and open the gripper.
   - Go straight down and close on the tube. The fingers must stop at the tube's width;
     closing on nothing means no auger there.
   - Pull straight up 70 mm (`PULL_MM`), slowly, out of the clips, and check it is still held.
4. **Place.** Carry it over the box, clear of the clips and the box's rim. Lower it straight
   down until its gear is 30 mm above the floor (`RELEASE_HEIGHT_MM`), with its middle 10 mm
   from the box's middle toward tag 49 (`RELEASE_SHIFT_MM`), let go, go straight up, then back
   to READY. The shift is there because, let go over the box's middle, the auger landed with
   its black end on tag 37's end block (run 6).
5. **Grade.** The script suggests a grade from what happened. The operator presses Enter to
   accept it, or types another letter and an optional note.
6. **Log.** It writes one row to `results/results.csv` and saves the before and after stills.

| Grade | Meaning (PR #83) | Suggested when |
|---|---|---|
| **A** | Found, picked up out of the holder, placed in the box | It was let go over the box with the gripper still holding the tube. If there is an auger tag, the auger must also lie inside the box. |
| **B** | Found and picked up, not placed in the box | It was dropped on the way, a move near the box stopped, or the auger's tag shows it outside the box. |
| **C** | Found, not picked up | The fingers stopped on something that wasn't the tube, the pull stopped, or the tube slipped out of the fingers during the pull. |
| **D** | Not found | The holder's tags weren't seen, or the gripper closed on nothing. |
| **F** | Test failed completely | There was no safe plan, the box wasn't seen, or the arm faulted (E-stop, power, CAN). |

## Back to the clips (`--back-to-clips`, `--from-box`)

`--from-box` picks the auger up out of the box by its white part and pushes it back down into
the clips. `--back-to-clips` makes each run a round trip: clips → box, `BOX_PAUSE_S` (1 s), then
back. The push is the pull backwards: fast with the spike check to 38 mm above the clips, then
8 mm/s with no spike check to where the pick closes on the tube. Before anything moves, the
clamp's own tags (`HOLDER_CLIP_TAGS`, 40 and 41) say which way round it is: they show only when
the clips are empty. `AUGER_IN_BOX_MM` is where the fingers go down for the auger in the box:
where they let go of it (`RELEASE_SHIFT_MM`), since it lands where it's let go. For `--from-box`,
lay it where a drop leaves it, both ends clear of the end blocks. First run on the arm,
2026-12-10: **A** ([`session-20261210/back-to-clips/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/back-to-clips/README.md)).

```bash
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python auger_test.py --spot 1 --runs 1 --go --from-box
```

## Cycles until failure (`cycle_test.py`)

The auger back and forth, clips → box → clips → …, until someone stops it (Clayton,
2026-12-10). After every release the arm rises, waits 1 s (`BOX_PAUSE_S`, `CLIPS_PAUSE_S`) and
goes straight back down for the next pick, at the usual speeds. There's no READY in between, no
stills and no grades. It looks once at the start to find the clamp, the box and the auger, and
with `--video` records mpzy's camera for the whole test, in a new file each hour. It finishes at
the end of a leg when `/tmp/cycle_test.stop` appears (or the SD card has under 2 GB free), then
goes to READY and parks. There is no time limit unless `--max-hours` sets one.

**It stops at once only in an emergency** (jss265, 2026-12-11: run for hours, largely
unsupervised). Past the limits `auger_test.py` stops at, it only warns, in the log and in
`events.csv`, which `cycle_watch.py` posts on the PR. `--strict` stops at those limits instead.

| Check | Warns past | Stops past |
|---|---|---|
| Spike (any move but the pull and the push) | `SPIKE_A`, 1 A | `SPIKE_STOP_A`, 3 A |
| Stall (a joint behind its target) | `LAG_DEG`, 5° | `LAG_STOP_DEG`, 15° |
| A move that doesn't get there | not within 1° 3 s late | not within 3° (`ARRIVE_STOP_DEG`) 10 s late |
| Fingers wider than on the tube in leg 1 | `GRIP_TOLERANCE_MM`, 6 mm | `GRIP_STOP_MM`, 15 mm (without lifting) |
| A push harder than the first push | `PUSH_EXTRA_A`, 1.5 A | `PUSH_STOP_A`, 4 A |
| A gap in the arm's feedback | 0.5 s | `FEEDBACK_STOP_S`, 2 s (a fault) |

A spike, stall, late move, wide grip or hard push past its stop limit backs the arm up and parks
it. An arm fault (the E-stop, its collision protection, its drivers' own cut-outs, no feedback)
leaves it holding for a person, as in `auger_test.py`. Fingers that shut on nothing only warn;
in the box, the leg then opens above the clips instead of pushing the empty fingers into them.
[`LIMITS.md`](LIMITS.md#the-cycle-test) has why each limit is where it is. Each leg is a row in
`cycles.csv` (with its warnings and the motors' temperatures), with every reading in `traces/`. First run: 9 legs, stopped by a comment
([`session-20261210/cycles/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/cycles/README.md)). In it the auger crept about
8 mm a cycle toward the camera's clip, because the arm picked it up in the box 7 mm from where
it let it go, until its gear came down on the clip on the 4th push
([`drift/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/cycles/drift/README.md)). Since then `AUGER_IN_BOX_MM` is
`RELEASE_SHIFT_MM`: the fingers go back down where they let go.

**The camera keeps the gear between the clips** (Clayton, 2026-12-11; `--no-centre` turns it off).
Between legs it reads the newest frame of the test's own video (about a second) and finds the
auger's black/white edge, the way `drift/measure_drift.py` did:

- **After each drop**, the edge in the box, E. The fingers then go down for the auger wherever
  along the box puts its gear at `GEAR_TARGET_MM` along the clips once it's pushed in: midway
  between them, over tag 40. They move at most `CENTRE_MAX_SHIFT_MM` (15) from where they let go.
- **After each push**, it tries to read where the gear went, G: the edge in the clips plus
  `EDGE_TO_GEAR_MM`. That reading is logged but not used. With the gear midway, the gripper
  hovering above the clips hides the edge, and what it finds instead is the edge of a black
  finger in front of the white tube.

What ties them together, push by push, is `G = A − E + P`, with P where the fingers closed in the
box. The first cycle test's three good pushes give A = 8.4, 5.7 and 6.0 mm. `settings.py`'s
geometry alone gives 17: the arm puts the auger about 10 mm nearer the camera than it aims, as runs
6 and 7 also found. A is fixed at their mean, 6.7 (`A_PRIOR_MM` in `cycle_test.py`). Learning it
from the clips reading (`LEARN = True`) walked the gear 11 mm off in four pushes on 2026-12-11,
so it stays off. The auger's white tip can be read with the gripper above, and
`session-20261211/cycles/measure_gear.py` reads it from the video afterwards. A leg with no
clear edge in the box goes back down where the fingers let go. `cycles.csv` has E or the edge in
the clips (`edge_mm`), G and how far it was from midway (`gear_mm`, `gear_off_mm`), P
(`pick_in_box_mm`), A (`a_mm`) and how long the look took (`look_s`).

```bash
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python cycle_test.py --go --video
```

From an @claude run, add `--yes --wait-go 900`, and start it with `setsid nohup` so it outlives the
SSH session. `cycle_watch.py` on the runner then posts the warnings on the PR and touches the stop
file when someone comments "stop". The loop doesn't need it: when the run ends, the loop carries
on until someone stops it at mpzy (`touch /tmp/cycle_test.stop`, or the E-stop) or asks a new
@claude run to. `--heartbeat-s 300` (with `cycle_watch.py --heartbeat`) makes it finish when the
run goes away instead.

## Try it without the arm

On any computer, with Python 3.9 or newer:

```bash
cd "PiPER Sandbox Scripts/Powder-Doser Workflow 1"
pip install -r requirements.txt
python layout.py                                               # plan every spot, draw layout.png
python auger_test.py --dry-run --spot 1 --runs 3 --go --yes    # a simulated session (~1 min a run)
python report.py                                               # results/report.md, results/grades.png
python tests/test_workflow.py                                  # the tests, ~5 min
```

## Files

| File | What |
|---|---|
| [`settings.py`](settings.py) | **Every number**: the auger, the tag IDs and where they sit, the gripper, J1's range, J6's window, the keep-out boxes, speeds, the spike check, the camera. Edit this, not the scripts. |
| [`auger_test.py`](auger_test.py) | **The test.** Look, plan, pick, place, grade and log, for `--runs` runs at one `--spot`. Read-only without `--go`. |
| [`cycle_test.py`](cycle_test.py) | **Cycles until failure**: the auger clips → box → clips until stopped, with video. [`cycle_watch.py`](cycle_watch.py) is the @claude run's side (the heartbeat, and stopping on a PR comment). |
| [`LIMITS.md`](LIMITS.md) | **Every limit on the arm**: the spike and stall checks, joint ranges, the gripper, the arm's own protections. What stopped runs 1–4, what teleop drew, and how to tune the spike check. |
| [`arm_limits.py`](arm_limits.py) | Reads the arm's own limits and protections (collision levels, firmware angle, speed and acceleration limits, driver flags). Read-only. |
| [`plot_trace.py`](plot_trace.py) | Plots one run's joint currents from `results/traces/` with the spike check's band. |
| [`calibrate.py`](calibrate.py) | Measures where the camera is relative to the arm, and its lens. Writes `calibration.json`. Step by step: [`CALIBRATION.md`](CALIBRATION.md). |
| [`refit_lens.py`](refit_lens.py) | Refits the camera from `calibrate.py`'s card sightings plus tags lying flat on the table (how `calibration.json`'s 2026-12-04 `refit` was made). |
| [`find_auger.py`](find_auger.py) | Fits the auger's outline in a still and says where the holder's tag sits relative to it (`HOLDER_TAGS`). |
| [`report.py`](report.py) | Grades and rates per spot with 95% intervals, and repeatability. Writes `results/report.md` and `grades.png`. |
| [`layout.py`](layout.py) | Plans each spot from `settings.py` with no arm or camera. Draws `layout.png`, and `frames.png` (what to measure). |
| [`make_tags.py`](make_tags.py) | Writes `tags_to_print.pdf`, this workflow's tags at their real size. |
| [`box/`](box/) | **The box to place the auger in:** [`auger_box.stl`](box/auger_box.stl) and [`auger_box.step`](box/auger_box.step) to print, [`auger_box_dimensions.png`](box/auger_box_dimensions.png), and [`make_box.py`](box/make_box.py), which makes all three from `settings.py` and checks the auger's STL fits. **The open-sided box (v2)**, for picking the auger back up: [`auger_box_open.stl`](box/auger_box_open.stl), [`.step`](box/auger_box_open.step), [`auger_box_open_dimensions.png`](box/auger_box_open_dimensions.png) and [`auger_box_open_changes.png`](box/auger_box_open_changes.png), made by [`make_open_box.py`](box/make_open_box.py). |
| [`kinematics.py`](kinematics.py) | Inverse kinematics for picking from above, straight and swinging paths, and the reach, J1, J6, table and keep-out checks. Uses `Up_and_Down.fk`. |
| [`vision.py`](vision.py) | Takes stills (borrowing the camera from mpzy's livestream), detects tags, and finds the holder and the box from them. |
| [`arm.py`](arm.py) | Rises from the rest and parks the arm the way teleop does, using `Up_and_Down.py`. Streams the planned paths with snag checks, and opens and closes the gripper. |
| [`sim.py`](sim.py) | The simulated cell for `--dry-run` and the tests: an auger the gripper can hold, and a camera that renders the tags. |
| [`tests/test_workflow.py`](tests/test_workflow.py) | IK, the J6 window, the keep-out boxes, tag location (including tags stuck on turned), calibration, and recovering from a stop, and whole sessions: A twice in a row, D with no auger, C stuck in the clips, F with no box, and the current log with limits set from the command line. |

The scripts import `Up_and_Down.py` and `fake_piper.py` from [`../Arm Control/`](../Arm%20Control/),
unchanged. Nothing in `Arm Control/` or `CAD/` was changed.

## Setting up the cell

### Where things go

![Layout seen from above](layout.png)

`python layout.py` draws this from `settings.py`: the arm, J1's range, the keep-out boxes, the
holder and the box at each spot, and the gripper's path to each. It also prints whether each
spot has a safe plan. Edit `HOLDER_EXPECTED` and `SPOTS` until all three say OK, then put the
real holder and box there. The run finds them with the tags wherever they are. These expected
positions are only used to warn when something is more than 40 mm off, for example the box
on the wrong spot.

**Lay the auger and the boxes roughly across the arm's reach** (yaw ≈ J1 + 90°), for two
reasons:

- **J5.** Pointing the gripper straight down needs more J5 the higher it is. Above about
  100 mm it would pass J5's 70° limit, so the gripper tips outward there (`J5_COMFORT_DEG`). An
  auger lying across the reach is parallel to the J2, J3 and J5 axes. Tipping the gripper
  then only turns the auger about its own axis, so it stays level all the way.
- **J6's window.** J6 may only turn through 90°, from −52° to +38°, because of the wrist
  camera's cables. The window includes the park angle. Across that window, the fingers can turn
  from 62° one way to 28° the other from lined up along the reach. Fingers along the reach
  close across an auger lying across it.

The plan checks both, and if an object is turned too far it says how far to turn it back.

**J1's range and the keep-out boxes** (`J1_RANGE_DEG`, `KEEP_OUT_BOXES`) keep the arm, and the
auger it carries, away from the A1 mini.
- **The A1 mini is at the arm's front right.** Its bed is between J1 = −29° and −49°, 300–600 mm
  out. Its keep-out box was measured through the calibrated camera on 2026-12-04, and the
  picture below shows it. The bed slides as it prints and the frame shows it in one place, so
  check how far toward the arm it comes.
- **The "black shelf" box** is still the Digital Twin's guess; nothing was there on 2026-12-03.
- **Use the table in front of the arm and to its left,** on the camera's side, as the example
  layout does.

![The cell through the calibrated camera](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/calibration-20261203/cell_map.jpg?raw=true)

*Seen through the calibrated camera: J1's range and the reach (blue), the A1 mini's keep-out
box (red), and the example holder (green) and box spots (orange) from `settings.py`.*

### The box

![The box's dimensions](box/auger_box_dimensions.png)

[`box/auger_box.stl`](box/auger_box.stl) (and [`.step`](box/auger_box.step)) is the box the
auger is placed in. Its inside is 260 × 56 mm, 10 mm longer and 10 mm wider than the auger: the
auger is 250 mm long and 46 mm across its gear (powder-doser PR 200's STL). Outside, it is
344 × 62 × 30 mm.

- **Ledges at the ends.** On a flat floor the auger would rest tilted on its gear, one end
  in the air. Here the tube lies level on a ledge at each end, and the gear hangs in the well
  between them, 4 mm clear of the floor, whichever way round the auger is.
- **Shallow.** The walls rise 14 mm above the ledges, 1.5 mm past the tube's centre line, so it
  can't roll out. The auger stands 11 mm proud of the rim, and the gear 21 mm.
- **The tags are part of the box.** Each end block has a pocket for one of the box's printed tags,
  so their positions in `BOX_TAGS` come from the box, and there is nothing to measure.
- **Printing.** At 344 mm it is too long for the A1 mini, and for one H2D nozzle's 325 mm when
  laid straight, so turn it about 40° on the H2D's plate. It prints flat side down with no
  supports.

`python box/make_box.py` (needs `pip install build123d trimesh manifold3d matplotlib`) remakes
the STL, the STEP and the drawing from `settings.py`. It also downloads the auger's STL and
checks that it fits: lying on the ledges both ways round, and 4.9 mm off toward each wall and
each end.

### The open-sided box (v2), for picking the auger back up

![The box before and after](box/auger_box_open_changes.png)

For runs that pick the auger back out of the box and put it back in the clips, the gripper has
to get its finger sleeves down on both sides of the tube's white part. The sleeves reach 22 mm
below the tube's axis, so in the box above they would hit the walls and the ledge.
[`box/auger_box_open.stl`](box/auger_box_open.stl) (and [`.step`](box/auger_box_open.step)) is
that box with tag 49's end opened up, as Joshua marked on a photo of it (PR #83, 2026-12-10):

- **Open at tag 49's end.** The auger's white end lands there at every spot in `settings.py`.
  The fingers let go 65 mm from the box's middle toward tag 49: 55 mm from the auger's middle,
  plus `RELEASE_SHIFT_MM`. From 20 mm past the middle to the end block there are no walls, and
  the ledge is down to the floor.
- **Tag 37's half is as before.** Its ledge holds the black end. Its walls hold the gear, which
  can't move more than 5 mm sideways, and with it the rest of the auger, so the auger can't roll
  out.
- **A V-cradle holds the threaded tip.** It sits against tag 49's end block. Without it the tip
  would drop to the floor and the auger would tilt about 4.3°. The white part's axis would then
  be only about 20 mm above the table, and the sleeves, which reach 22 mm below it, couldn't
  get under it. The 90° V centres the tip and holds it at the old ledge height (axis 29 mm
  above the table), so the tube lies level, as before.
- **Room for the gripper.** With the fingers open 30 mm wider than the tube, there is 4.9 mm
  under the fingertips. Along the box there are 30 mm to the cradle and 56 mm to the walls,
  wherever the auger lies in its ±5 mm along the box.
- **Put tag 49 on the open end.** The box frame's +x points at tag 49, so with the tags swapped
  the arm would put the white end at the walled end. Each end block has its tag's id sunk into
  its top.
- **The workflow's numbers don't change:** the inside, the floor, the ledge height, the tag
  pockets and `BOX_TAGS` are the same as the box above, so `auger_test.py` places into either.
  It prints the same way, turned about 40° on the H2D.

`python box/make_open_box.py` remakes it and checks it:
- **The auger.** Its STL lies clear in 10 placements: both ways round, ±5 mm along the box, and
  turned as far as the gear allows.
- **The sleeves.** Open and closed, they clear the box at the grasp.
- **The checks themselves.** Each is also run where it must fail: the auger lower, moved too
  far, or turned too far; the sleeves in the old box, or closed over the cradle.

### Tags

`python make_tags.py` writes [`tags_to_print.pdf`](tags_to_print.pdf). Print it at 100% and
check the 50 mm scale bar. Cut each tag out with its white border; the border is part of the
tag. Stick the tags flat.

![What to measure](frames.png)

Since 2026-12-03, the settings use the tags already in the cell. `tags_to_print.pdf` prints them
again; only the calibration card's 199 and 200 come from it.

- **Measure every tag's black square with a ruler** and set `HOLDER_TAG_SIZE_MM` and
  `BOX_TAG_SIZE_MM`.
  - The settings say 30 mm. The calibrated camera reads tags 44 and 45 (flat by the arm's base)
    as about 25 mm, and tag 39 as about 22 mm.
  - A size 20% off puts an object about 20% too far from the camera, so this matters more than
    anything else here.
- **Holder: tag 39,** flat on the table right beside the clamp, on the arm's side.
  - **Its height.** One tag can't give the holder's height, so `HOLDER_AXIS_HEIGHT_MM` (the
    auger's axis above the table) does.
  - **Where it lies.** Tape the tag down square to the clamp, with its x axis (its right edge as
    printed) along the auger toward the gear. Then measure its centre from the auger's middle
    into `HOLDER_TAGS`.
  - **Two tags on the clamp itself are better.** It has two, hidden under the auger from the
    camera, so turn the clamp until the camera sees them. Then list both in `HOLDER_TAGS`,
    each at its centre in the holder frame: origin on the auger's axis at its middle, x toward
    the gear end, z up.
- **Box: tags 37 and 49,** one in each of the box's end pockets, either tag in either pocket.
  The pockets fix where they are, so `BOX_TAGS` is already right. If you'd rather use another
  box, measure its tags into `BOX_TAGS` in the box frame: origin at the middle of the inside
  floor, x along the long side. Then set `BOX_INSIDE_MM`, `BOX_LEDGE_MM` (0 for a flat floor)
  and `BOX_WALL_HEIGHT_MM` to match.
- **Two tags per object, both seen.** All the corners are fitted together, so two tags act as
  one big tag. In the simulation the holder and box came out within 0.2–1.6 mm with two tags.
  A single tag on its own was 5–19 mm off in distance, so a lone tag is only used once that
  object's height is known from an earlier look that saw both. A tag stuck on turned by 90° or
  180° still works when both tags are seen.
- **Optional: a tag on the auger** (`AUGER_TAG`). Use a small flat flag on top of the tube, away
  from the grip. The script then measures where the auger landed in the box on every run,
  which gives placement accuracy and repeatability in mm (`report.py`), and checks the A.

### The grip

`GRASP_OFFSET_MM` sets where the fingers close, measured along the auger from its middle
(default 0, the middle). It must be between the two clips and clear of the gear; the finger
sleeves are about 28 mm wide. `TCP_MM` and `FINGERTIP_MM` set where the finger pads and
fingertips are, measured from the flange; measure them with the sleeves on.

The sleeves hold the tube in a recess, so the gripper reading doesn't tell the tube's width:
on 2026-12-04 the sleeves shut on nothing at 34.7 mm and stopped on the tube at 36.1 mm, both
told to close to `GRIP_CLOSE_TO_MM` (30). The script closes that hard, eases off
`EASE_FOR_PULL_MM` for the pull out of the clips, and squeezes again once the tube is free.
Its readings are only notes: a run carries on to the box whatever they say.

## On the arm Pi (mpzy)

Everything runs on mpzy, which has the arm's CAN adapter, its relay and the front camera.

**Already installed (2026-12-03):**
- numpy 2.5.5 and opencv-python-headless 5.1.0.95 in `~/piper-venv` (Python 3.13). These are
  the versions the tests ran with. matplotlib, which only `report.py` uses, is not installed.
- `~/robot-arms`, a clone of this repo. It was on PR #83's branch: switch it to main once with
  `git remote set-branches --add origin main && git fetch origin && git checkout main`, run in
  `~/robot-arms`. Update it before each session:

```bash
cd ~/robot-arms && git pull
cd "PiPER Sandbox Scripts/Powder-Doser Workflow 1"
```

`calibration.json` is committed, so a pull brings it.

- **The camera.** mpzy's camera is the Camera Module 3 Wide (`imx708_wide`, 4608 × 2592), and
  its livestream uses it too. If the Pi shares the camera (`livestream/README.md`, "Sharing the
  camera"), stills and `--video` read the shared frames and the stream carries on. If not, each
  still borrows the camera: write our PID to `/tmp/picam-pause-0`, wait for the stream to let go, then run
  `rpicam-still`. The stream shows "camera in use" for a few seconds and then takes the camera
  back. The focus is fixed (`CAMERA_LENS_POSITION`), because autofocus would change the
  calibration.
- **Power.** Anything that moves the arm runs through `arm_power.py run`, as in `Arm Control/`.
  The relay switches the arm off afterwards only if the script exits 0 with the arm parked.

## First runs, in order

Every step that moves the arm needs the workspace clear except for the holder and the box,
someone at the E-stop, and the arm resting on its rest with its motors off. `A=~/arm_power.py`
and `P=~/piper-venv/bin/python` below.

1. **Are the tags seen?** Run `$P auger_test.py --spot 1` (read-only). It lists the tags it saw
   and saves `results/plan.jpg` with them outlined.
2. **Calibrate the camera** (done on 2026-12-04; run it again whenever the camera moves).
   [`CALIBRATION.md`](CALIBRATION.md) has every step, the checks, and what went wrong the
   first time.
   - **The card.** A stiff card, about 60 × 130 mm and 2–3 mm thick, with tag 199 on one face
     and tag 200 on the other. Centre both tags about 40 mm from the bottom edge. The gripper
     grips the top 30 mm, and the tags hang below the fingers.
   - **Run it.** Take the holder and the box off the table, then run
     `$P $A run -- $P calibrate.py --go`. From an `@claude` run, where nobody is at the
     keyboard, add `--yes --remote 10`.
   - **The card goes in.** The arm rises to READY, opens, and waits while you put the card in,
     then closes. With `--remote`, it first moves the open gripper to a spot in front of
     itself. It closes once the camera has seen the card there in two stills in a row,
     waiting up to 10 minutes. If it closes on nothing, it opens again.
   - **The poses.** It visits about 20 poses, turning the card toward the camera as far as
     J6's window allows, and takes a still at each. The poses use the camera's side of J1's
     range.
   - **The fit.** It parks, then fits everything at once: where the camera is, where the tags
     sit on the card, and the lens. Nothing has to be measured by hand. With `--remote`, it
     drops the card on the table before parking.
   - **The result.** It prints the fit's error. In the simulation that was 0.4 px. On the real
     arm on 2026-12-04 it was 1.37 px, about 0.4 mm at the card. If yours is several pixels,
     look at the stills in `results/calibration/`.
3. **Check the plan.** Put the holder and the box back and run `$P auger_test.py --spot 1`
   again. Open `results/plan.jpg`: the red dot (grasp) should be on the auger where the
   fingers are to close, clear of the clips, and the blue dot (release) over the box, where
   the fingers let go.
4. **Check which way the fingers close.** Run
   `$P $A run -- $P auger_test.py --spot 1 --go --until above`. The arm stops above the auger
   with the gripper open. The fingers should be lined up to close across the tube, one on each
   side. If they are turned, change `FINGERS_ALONG_REACH_J6_DEG` by that angle; turning J6 up
   turns the fingers clockwise seen from above. Its value comes from PR #20's rest-pose photo.
   The calibration agrees with it: the card, which lies across the fingers' closing line, came
   out within about 2° of where this setting puts it. A card gripped slightly askew would
   account for that.
5. **Check the grip.** Run the same with `--until grasp`. It closes on the tube, prints the
   reading (expected about 70.6 mm), opens, backs up and parks. Neither step 4 nor step 5 is
   graded or logged.
6. **One full run**, watching it: `--runs 1`. If the pull stops (the clips hold too hard),
   that's a C. The pull has no current limit from the script, only the arm's own, so a stop
   there is a stall (the auger won't come) or the arm's protection. Try a firmer
   `GRIP_EFFORT_NM`, or change the motion (LIMITS.md).
   The Digital Twin found the doser's clips need about 18 N each, and that pulling straight up
   can fail where peeling one end out first works (PR #77).

## Running the test: 3 spots × 30 runs

```bash
$P $A run -- $P auger_test.py --spot 1 --runs 30 --go
# move the box to spot 2, then:
$P $A run -- $P auger_test.py --spot 2 --runs 30 --go
$P $A run -- $P auger_test.py --spot 3 --runs 30 --go
```

- **Before the first run** it asks for a go, then rises to READY.
- **Between runs** it waits at READY with the motors on and asks you to put the auger back in
  the holder, empty the box and stand clear. Press Enter for the next run, or q to finish and
  park. `BETWEEN_RUNS = "park"` lands it on its rest with the motors off between runs instead,
  about 40 s slower per run.
- **After each run** it suggests a grade and you confirm it (Enter) or type a letter and a note.
- **Stopping and resuming.** Run numbers carry on from `results.csv`, so a spot's 30 runs can
  be split over several sessions.
- **When something stops it** (a snag, or Ctrl-C), the arm holds where it is with the motors on.
  It then asks whether to open the gripper, go straight up, go back to READY and park. Answer q
  to leave it holding instead. It exits 0 only once it has parked, so `arm_power.py` keeps the
  relay on otherwise: the PiPER has no brakes.
- **Left holding?** Once whatever stopped it is cleared, `$P $A run -- $P auger_test.py --recover`
  takes the arm over, goes straight up, back to READY and parks. `Up_and_Down.py --park` can't:
  it refuses poses this far out.

## Results

`results/results.csv` has one row per run with:

- the spot and run number;
- the grade, the suggested grade, why, and your note;
- where the holder and the box were found (x, y, z, yaw, and how well the tags fitted);
- the gripper's readings when it closed, after the pull and before release;
- where the auger landed in the box (with an auger tag);
- the run's duration;
- the before and after stills: 1600 px copies with the tags outlined, in `results/images/`,
  which git ignores.

`results/currents.csv` has one row per move of each run, with the highest current each joint
drew, the biggest jump in it and the spike check it was held to (none for the pull). It also
has the currents just after the gripper closed, eased and closed again.
`results/traces/<run>.csv` has every reading of every move, about 50 a second, and
`python plot_trace.py results/traces/<run>.csv` plots it. These are the numbers for tuning the
spike check ([`LIMITS.md`](LIMITS.md)).

Copy `results/` off the Pi, then run `python report.py`.

- **Per spot:** the count of each grade; the success rates with 95% intervals (A, A+B and
  A+B+C, from 0/30 to 30/30); and the median time per run.
- **Repeatability:** the run-to-run spread of the holder's and the box's measured positions,
  and of the grip on the tube.
- **Placement** (with an auger tag): the mean offset from the box's middle (accuracy), its
  spread (repeatability) and the worst run.
- Every run that wasn't an A, with why.

## How it works

- **One frame for everything.** All positions are in the arm's base frame, as `Up_and_Down.fk`
  uses it: x out in front of the arm, y to its left, z up, in mm.
- **Seeing.** `vision.py` detects tags with OpenCV's AprilTag 36h11 dictionary. For each
  object, it fits x, y, height and yaw to every corner of every one of its tags at once,
  through the calibrated camera. The tags lying flat is built into the fit.
- **Calibration.** OpenCV's hand-eye calibration gives a first estimate from the card's
  poses. A least-squares fit over every corner then refines the camera's pose, the tags' pose
  on the gripper, and the focal length and two distortion terms. A weak prior keeps the
  distortion terms from trading off against the rest.
- **Inverse kinematics.** J1 points at the target, and J4 is held. J2, J3 and J5 come from
  Newton's method on `Up_and_Down.fk`, with the gripper straight down unless J5 would pass
  `J5_COMFORT_DEG`; above that it tips outward. J6 is then turned so the fingers close across
  the auger, taking the solution that lies inside the window.
- **Moving.**
  - The arm rises from its rest and parks again exactly as teleop's `follower.py` does, with
    `Up_and_Down.py`'s moves. That includes widening J2 and J3's firmware limits to land on
    the rest and setting them back afterwards.
  - The rest is streamed at 50 Hz along the planned path, with a smooth start and stop, under
    the arm's own speed cap.
  - Near the objects the moves are straight lines. Carrying swings around the base at a fixed
    height.
  - A spike (a joint's current jumping by more than `SPIKE_A` within half a second, on any
    move but the pull) or a stall (a joint more than 5° behind) is a snag, and the arm stops.
    How hard a joint pushes is otherwise up to the arm's own protections.

**What is not checked:**

- **The arm against itself, the holder or the box.** Only heights keep it clear of those: the
  carry height sits above the clips and the box's rim, and the release is checked against the
  box's width.
- **People.** Someone stays at the E-stop.
- **Anything on the table that isn't a keep-out box.**

## Still to do

- [ ] Measure everything marked `MEASURE` in `settings.py`: the holder's tag offset and axis
      height, the grip point, TCP and fingertip lengths, how far the A1 mini's bed comes toward
      the arm, and the shelf keep-out box.
- [x] Print the box, [`box/auger_box.stl`](box/auger_box.stl), on the H2D (2026-11-30).
- [ ] Print the open-sided box, [`box/auger_box_open.stl`](box/auger_box_open.stl), for the
      pick-it-back-up loop, and move tags 37 and 49 into it (49 on the open end).
- [x] Install numpy and OpenCV in mpzy's `~/piper-venv`, and clone the repo there (2026-12-03).
- [x] Calibrate the camera (2026-12-04, [`calibration-20261203/`](https://github.com/vertical-cloud-lab/robot-arms/tree/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/calibration-20261203/)).
- [x] Measure the tags' black squares (37, 49, 39 are 25 mm; tag 12 is 50 mm), and set
      `HOLDER_TAG_SIZE_MM` and `BOX_TAG_SIZE_MM` (2026-12-04).
- [ ] Check `FINGERS_ALONG_REACH_J6_DEG` with `--until above`.
- [x] First supervised runs. Runs 1–4 (2026-12-04, [`session-20261204/`](https://github.com/vertical-cloud-lab/robot-arms/tree/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261204/))
      gripped the tube but didn't pull it out. Run 5 (2026-12-10,
      [`session-20261210/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/README.md)), with no current limit from the
      script, only the spike and stall checks, put the auger in the box: A.
- [ ] 3 spots × 30 runs, then `report.py`.
