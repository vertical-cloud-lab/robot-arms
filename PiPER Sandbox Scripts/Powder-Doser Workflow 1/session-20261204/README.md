# 2026-12-04: the first pick attempts

Chris Policky was at the E-stop with the workspace clear. The plan was 30 runs:
- reach for the auger in its clamp and put it in the printed box;
- go back to READY;
- wait 15 s while Chris resets the auger.

Four graded runs ran between 01:40 and 02:01 UTC, after three practice moves. Chris stopped
for the day at 02:19. The arm had parked on its rest with the power off at 02:16:38 UTC
([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)).

## Results

| Run | Grade | What happened |
|---|---|---|
| 1 | C | The sleeves closed around the tube at 49.9 mm, but loose. The script read "closed on nothing" and let go. |
| 2 | C | The gripper clamped the tube at 41.7 mm, and Chris saw it was ready to pull out. The script compared that reading with a gentler "shut on nothing" close (43.0 mm), read it as empty and let go. |
| 3 | C | The gripper clamped the tube at 36.1 mm (34.7 mm shut on nothing). The pull stopped before it moved: J5 drew 4.8 A, over the script's 4.5 A limit. The arm let go and went back to READY. |
| 4 | C | Same as run 3, at 4.6 A. |

The script logged runs 1 and 2 as D. They are C here, from what Chris saw: the auger was
found and the fingers were on it, but it wasn't picked up. [`results.csv`](results.csv)
keeps the script's grade under `suggested` and says why in `note`.

**Practice moves (not graded):**
- **Practice 1** stopped above the auger. Its still showed the fingertips reach 162 mm from
  the flange, not 140.
- **Practice 2** closed over the clip near the camera (63.2 mm), so the grip point moved 5 mm
  toward the far clip.
- **Practice 3** (01:43) took stills of the gripper open and closed at the grasp:
  [`diag_open.jpg`](diag_open.jpg) and [`diag_closed.jpg`](diag_closed.jpg).

## What Chris told us

- **Setup (00:56).**
  - Tags 37, 49 and 39 are 25 mm black squares. The clamp is about 350–400 mm out on the
    camera's side.
  - Tag 40 (25 mm) is under the auger between the blue clips, and tag 41 (25 mm) is on the
    camera side of the clips. Both are hidden with the auger in place.
  - Tag 12 (50 mm) is on the clamp's far side from the arm. Tag 39 is farther out and can be
    ignored.
  - The A1 mini's bed is not in the way. Chris had gone through the README from step 3 and
    was at the E-stop with the workspace clear.
  - Do 30 runs with 15 s resets and A–F grades. His arms in the camera's view should not
    stop a run.
- **The auger's height (01:19, 01:24):** the tube's top is about 59 mm above the table and
  its bottom about 37 mm, so its axis is at 48 mm.
- **Practice 2 (01:35):** "slightly over the clamp near the camera". Move about 5 mm toward
  the far clamp.
- **Run 1 and practice 3 (01:48, 01:50):** "the fingers were around the tube but not
  tight". Close tighter: "you had the grippers perfectly around the auger".
- **Run 2 (01:53):** "you had the auger clamped and it was ready to be pulled out". Keep it
  closed and lift.
- **02:02:**
  - The gaps between tests are too long.
  - "JUST PICK THE AUGER UP": run the whole thing whatever the readings say, drop it in the
    box, and Chris will say what happened.
- **02:05:**
  - Where does the J5 limit come from?
  - If it's only for testing, override it.
  - If the robot can't physically lift the auger, change the experiment.
- **02:19:** stop for today and park the arm. Don't move it again; summarise.

## The J5 limit

**It is this script's own snag check, not a limit of the arm.**
- **What it checks:**
  - While a move streams, the script reads every joint's motor current each cycle.
  - It stops the arm where it is if a joint draws more than its limit, or falls more than
    5° behind its target.
- **The limits** come from teleop's `follower.py`, where they catch the arm running into
  something: J1–J6 = 3, 7, 6, 2, 4.5 and 1.5 A (`MAX_CURRENT_A`, and `PULL_MAX_CURRENT_A`
  for the pull, in [`../settings.py`](../settings.py)).
- **The arm's own protection** is separate, in its firmware. It never tripped today: error
  code 0 throughout.

**J5 is the wrist's pitch joint.**
- **Where runs 3 and 4 stopped:** the tool point was still at the grasp height (z 48.3 mm),
  so the pull hadn't moved yet.
- **Why that points at the squeeze:**
  - J5 stayed under 4.5 A all the way down to the auger, or the descent would have stopped.
    It was over 4.5 A as soon as the pull began, right after the hard close. (Hanging free at
    the rest, J5 carries 1.8 A.) So the extra current came from closing hard on the clamped
    tube, not from lifting it.
  - The fingers close along the arm's reach. If they are a millimetre or two off the tube's
    centre, the squeeze pushes the whole gripper sideways, and J5 takes that push because
    the clips hold the tube still.

**Whether the arm can pull the auger out is not known yet: the pull never got going.**
- **The clips** hold the auger with about 18 N each (PR #77).
- **Changes for the next run:**
  - The gripper eases off 3 mm before the pull. The sleeves still cage the tube, but no
    longer push sideways.
  - J5's limit for the pull is now 8 A.
  - The 5° lag check still stops a joint that can't keep up.
- **If it still stalls,** the arm can't pull the auger straight out of both clips. Then
  change the experiment: loosen the clips, or tip one end up first.

## What changed

| Commit | Change |
|---|---|
| `1cae974`, `07c0905` | One close for both: on nothing at READY and on the tube, to 30 mm (past where the sleeves meet). A close counts as empty only within 0.3 mm of the shut reading. |
| `f8d6670` | Close hard, ease off 3 mm for the pull, squeeze again once the tube is free. Prints J5's current after the close and the ease. |
| `dc3abf9` + the next commit | Runs carry on to the box whatever the gripper reads; the readings only suggest the grade (closed on nothing D, stayed in the clips C, slipped B). `--look-once`: only the first run takes a still to find the holder and box. The still after each run counts toward the 15 s reset. J5's pull limit raised from 4.5 to 8 A. |

None of `dc3abf9`'s or `f8d6670`'s changes have run on the arm yet: only in the simulator
and the tests (all 11 pass). Earlier today:
- the camera refit ([`../refit_lens.py`](../refit_lens.py));
- the holder found by tag 12 ([`../find_auger.py`](../find_auger.py), with the inputs in
  [`fits/`](fits/));
- the 48 mm axis, the 162 mm fingertips, and the release above the box's rim.

## Next time

On mpzy, from this folder (it carries on from run 5, numbered from `results/results.csv`
there):

```bash
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python auger_test.py \
  --spot 1 --runs 26 --go --yes --reset-s 15 --look-once
```

Watch `gripper closed at … J5 … A` and `eased to … J5 … A`: J5 should drop once it eases.

## Files

- [`results.csv`](results.csv): the four runs.
- [`images/`](images/): the stills before and after each run.
- [`practice1/`](practice1/), [`practice2/`](practice2/), [`practice3/`](practice3/): the practice moves.
- [`logs/`](logs/): the session logs from mpzy (`run1_log.txt`, `run2_log.txt`, `run3-4_log.txt`).
- [`plan.jpg`](plan.jpg): the planned grasp and release.
- [`auger_fit.jpg`](auger_fit.jpg): the auger's fitted outline.
- [`fits/`](fits/): the inputs to `refit_lens.py` and `find_auger.py`.
