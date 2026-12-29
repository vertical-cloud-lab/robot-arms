# Calibrating mpzy's camera to the arm

`auger_test.py` finds the auger's holder and the box by their AprilTags in mpzy's camera. To
turn a tag in the picture into a place the arm can reach, it needs to know where the camera
is in the arm's frame and how its lens bends the picture. Calibration measures both, and
writes them to `calibration.json`.

Nothing is measured by hand. The arm holds a card with a tag on each face and shows it to the
camera in about 20 poses. Each pose gives two things: where the card's corners are in the
picture, and where the gripper is (from the arm's joint angles). One fit then solves for the
camera's position and direction, where the tag sits in the gripper, and the lens.

This is how it was done on the evening of 2026-12-03, Mountain time (23:46–00:11 UTC,
[PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83); the record is in
[`calibration-20261203/`](https://github.com/vertical-cloud-lab/robot-arms/tree/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/calibration-20261203/)). Do it again whenever the camera is moved,
bumped or refocused. It takes about 10 minutes of arm time.

## 1. Make the card (once)

- A stiff card, about 60 × 130 mm and 2–3 mm thick.
- Tags 199 and 200 from [`tags_to_print.pdf`](tags_to_print.pdf) (`python make_tags.py`).
  Print at 100% and check the 50 mm scale bar: their black squares must be 40 mm
  (`CAL_TAG_SIZE_MM`).
- Stick tag 199 on one face and tag 200 on the other, flat, with their white borders. Centre
  each about 40 mm from the bottom edge.
- The gripper holds the top 30 mm, and the tags hang below the fingers. Either face can end up
  toward the camera: run 1 saw tag 199, run 2 saw tag 200.

## 2. Get the cell ready

- **Take the holder and the box off the table.** At the lowest pose the card hangs only about
  40 mm above the table. Tags lying flat on the table can stay.
- **Someone at the E-stop.** Nobody else in the cell. Whoever loads the card steps back once
  the gripper has closed on it.
- **The arm parked on its rest, motors off.** `arm.py` checks this and sends nothing if it is
  not:
  - J1 within 10° of 0;
  - J2 and J3 resting on the rest;
  - J5 between 10° and 35° (the gripper drooping on its rest);
  - J2's and J3's firmware limits at their stock 0°.

  If someone turned the arm by hand, put it back on its rest first. If it says the firmware
  limits aren't stock, an earlier session left them widened. Don't start; on 2026-12-03 they
  were set back with every motor off.

## 3. Check where the camera roughly is

`calibrate.py` turns the card toward `CAMERA_GUESS_POSITION` in [`settings.py`](settings.py).
It is now the calibrated position, (574, 602, 439) mm, so leave it unless the camera has moved
somewhere else. If it has, put in a tape-measure guess, in mm from the arm's base on the
table: x straight out in front of the arm, y to its left, z up. It only has to point the card
roughly at the camera.

**This is why run 1 failed.** It used the Digital Twin's guess, which was on the other side
of the arm. The card faced away and was seen in only 7 of 18 poses, so nothing was saved. A
fit to those 7 found the real camera. Run 2 aimed there and saw the card in 16 of 20.

The poses use the upper part of J1's range (`J1_RANGE_DEG`), the camera's side, since mpzy's
camera is at the arm's front left. If a camera ever goes on the arm's right, change `J1S_DEG`
in `calibrate.py`.

## 4. Update mpzy

mpzy has had numpy and OpenCV in `~/piper-venv`, and this repo at `~/robot-arms`, since
2026-12-03.

```bash
cd ~/robot-arms && git pull
cd "PiPER Sandbox Scripts/Powder-Doser Workflow 1"
P=~/piper-venv/bin/python
A=~/arm_power.py
```

mpzy's YouTube livestream can keep running. Each still borrows the camera for a few seconds,
and meanwhile the stream shows "camera in use".

**Optional rehearsal, on any computer, without the arm:**
`python calibrate.py --dry-run --go --yes`. It runs the whole calibration against a simulated
arm and camera in about 2 minutes. It writes `results/calibration_dry_run.json`, never
`calibration.json`.

## 5. Run it

At mpzy's keyboard:

```bash
$P $A run -- $P calibrate.py --go
```

From an `@claude` run, with nobody at the keyboard and someone in the lab to load the card (as
on 2026-12-03):

```bash
$P $A run -- $P calibrate.py --go --yes --remote 10
```

`arm_power.py run` brings `can0` up, switches on the arm's relay and runs the script.
Afterwards it switches the power off, but only if the script exited cleanly with the arm
parked. The script asks for a go ("Holder and box off the table, workspace
clear, someone at the E-stop?"; `--yes` answers it), then rises to READY.

## 6. Load the card

- **At the keyboard.** The gripper opens at READY. Put the card in, tags below the fingers,
  hold it, and press Enter. It closes on the card.
- **With `--remote`.** The arm takes the open gripper to a spot in front of itself, about
  280 mm out and 230 mm up, and prints `CARD: put the card in the open gripper…`. Hold the
  card still between the fingers by its bottom edge.
  - Once the camera has seen the card in two stills in a row, in nearly the same place, the
    gripper closes.
  - If it closes on nothing, it opens again and keeps waiting. After the 10 minutes it gives
    up and parks.
- **It holds the card** when the log says `holding the card (gripper reads 47.9 mm)`. It
  closes to 45.6 mm, where the sleeves meet (`GRIPPER_CLOSED_READING_MM`), and counts the card
  as held if it stopped at least 0.8 mm wider. On 2026-12-03 it stopped at 47.7–47.9 mm. Let
  go and step back. With `--remote` it waits 5 s before it moves.

## 7. The poses

- **The arm visits 20-odd poses:**
  - 3 base angles;
  - 2 reaches, 240 and 330 mm;
  - 2 heights, with the tool point 160 and 230 mm up;
  - the card turned 15° either side of facing the camera, as far as J6's 90° window allows.

  A pose where the card would face more than 40° away from the camera is left out. Run 2
  had 20 poses. J1's range now reaches +70°, so the same plan now makes 24.
- **At each pose** it settles for half a second and takes a full-resolution still. The log
  says which card tag it saw. Run 2 missed 4 of its 20.
- **At the end, with `--remote`,** it takes the card back to where it was loaded, lowers it
  to just above the table and lets go.
- **Then it parks.** It goes back to READY and lands on the rest, and `arm_power.py` switches
  the power off.

## 8. The fit: is it good?

Once parked, it fits and prints. Run 2's output:

```
the card was seen in 16 of 20 poses
fit: RMS 1.37 px (worst pose 2.52 px), about 0.39 mm median, 0.81 mm worst at the card
camera at (574, 602, 439) mm in the arm frame, f = 1932 px, k1 = 0.0384, k2 = 0.0539
saved .../calibration.json
```

- **Fewer than 8 poses seen:** it prints `CALIBRATION FAILED, nothing saved`. Look at the
  stills in `results/calibration/`. Is the card facing the camera? Are its tags 199 and 200,
  with 40 mm squares? Is anything in the way? It is usually step 3.
- **RMS of 1–2 px is good.** Run 2's 1.37 px is about 0.4 mm at the card. Several pixels
  means a bad sighting or a card that slipped, so look at the stills.
- **The camera's position should make sense.** mpzy's camera is at the arm's front left,
  about 0.6 m in front, 0.6 m to the left and 0.44 m up.
- **Commit `calibration.json`** to this branch (or ask `@claude` to copy it off mpzy and commit
  it), so that `git pull` brings it to every checkout.

## 9. Check it against things you can measure

These are the checks that backed up the 2026-12-03 calibration:

- **The arm drawn on the stills.** In
  [`calibration-20261203/validate_poses.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/calibration-20261203/validate_poses.jpg), the
  arm's joints (from its joint readings) and the card's tag are drawn on four of run 2's
  stills, through the calibration. They land on the arm and on the card.
- **A tag of known size.** Through the new calibration, tags 44 and 45 by the arm's base came
  out about 25 mm across, though `settings.py` said 30 mm. Measured with a ruler, the table's
  other tags (37, 49 and 39) were 25 mm.
- **The plan picture.** With the holder and box back on the table, `$P auger_test.py --spot 1`
  moves nothing and saves `results/plan.jpg`. The red grasp dot should sit on the auger
  between the clips, and the blue release dot in the middle of the box
  ([2026-12-04's](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261204/plan.jpg)).
- **Step up on the arm.** First `--until above`: it stops over the auger with the gripper
  open. Then a close on the tube. On 2026-12-04 these steps found two things to fix:
  - the finger sleeves reach 162 mm from the flange, not 140;
  - the grip point was 5 mm too close to the clip on the camera's side.

## 10. Optional: refit with tags lying flat on the table

This is what was done after run 2, at 01:15 UTC on 2026-12-04.

- **Why.** The card only ever appears near the middle of the picture, so the first fit's lens
  terms were only pinned down there. It read tag 39, far out near the picture's edge, as about
  22 mm across instead of 25.
- **How.** [`refit_lens.py`](refit_lens.py) fits the camera and the lens again, all at once,
  from:
  - the card's sightings;
  - tags of known size lying flat on the table (44, 45 and 39 at 25 mm, 12 at 50 mm);
  - the box's tags in their pockets.
- **Result on 2026-12-04.** Card 1.29 px, table tags 1.44 px, box tags 1.85 px. The camera
  moved 7 mm up, to (572, 603, 446) mm. `calibration.json` is this refit, and its `refit`
  block keeps the first fit's numbers.
- **Running it.** `python refit_lens.py [still.jpg]` writes `calibration_refit.json`. Copy it
  over `calibration.json` if the numbers look right. With no arguments it reproduces
  2026-12-04's refit from [`session-20261204/fits/`](session-20261204/fits/).
- **What it can't do yet: refit a new calibration on its own.** It reads the card's sightings
  from two files, which `calibrate.py` doesn't write yet:
  - `fits/cal_poses.json`, the arm's joint angles at each pose;
  - `fits/cal_corners.json`, the tag corners in each pose's still.

  On 2026-12-04 they were extracted from run 2's stills after the run. After a new
  calibration they have to be made again first. Also, `TABLE_TAGS` in `refit_lens.py` lists
  the table tags and their sizes; edit it if those change.

## What went wrong on 2026-12-03, and the fixes

| What happened | The fix |
|---|---|
| `arm.py` refused to start: J3 read −0.17° (the rest as set by hand), and J5 30.8° (J6 had been turned to −18° by hand, which lets J5 sit higher) | Its rest check now accepts J3 down to −0.5° and J5 up to 35° (`f6be867`) |
| `arm.py` refused to start: J2's and J3's firmware limits were still widened to ±2.4° from an earlier session | Set back to stock with every motor off, and read back |
| Run 1 saw the card in only 7 of 18 poses | The poses were aimed at a guess on the wrong side of the arm; run 2 aimed them at the real camera (`13b56a0`) |
| Nobody was at mpzy's keyboard to load the card | `--remote`: the arm holds the open gripper out, and closes once the camera sees the card (`c7c2d7a`, `34a2988`) |
