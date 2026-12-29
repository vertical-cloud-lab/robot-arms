# The limits on the arm, and how to tune them

This file lists every check in Workflow 1 that can stop the arm or keep it from going somewhere:
what each one does, whether it has stopped a run, and how to change it.

**Since 2026-12-10 the script sets no current limit of its own** (Chris, on
[PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)). How hard a joint may push is
up to the arm: its motor drivers, and its own collision protection. The script watches only for
a **spike** where nothing should touch the arm, and for a **stall**.

Sources:
- the code on this branch;
- runs 1–4 (2026-12-04, [`session-20261204/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261204/README.md));
- the teleop tries that evening, logged on mpzy in `~/arm_power_runs/20261204-03*.log`. The try
  that got the auger out is `20261204-032927.037Z.log` (03:29–03:34 UTC); call it **teleop try 2**;
- the free-moves test and run 5 (2026-12-10, [`session-20261210/`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261210/README.md)).
  Run 5 put the auger in the box with the spike check, and no current limit on the pull.

## In short

- **No current limits from the script.** `MAX_CURRENT_A` and `PULL_MAX_CURRENT_A` are gone.
  They stopped runs 3 and 4 (J5 at 4.6–4.8 A against 4.5 A), and the try that freed the auger
  in teleop needed J4 4.1 A and J5 7.3 A.
- **The arm's own protections stay on.** `arm_limits.py` read its collision protection on
  2026-12-10: **level 1 on every joint**, the most sensitive of 1–8 (0 is off). It has never
  tripped, even with J5 at 7.3 A in teleop.
- **A spike check on every move but the pull.** A move stops if a joint's current jumps by more
  than `SPIKE_A` (1 A on every joint) within about half a second. On the real arm, no joint
  jumped more than 0.37 A in any of these moves, so 1 A leaves a margin of almost 3.
- **No spike check on the pull out of the clips,** because contact is expected there. In run 5
  the pull drew up to 5.0 A on J5 and 2.0 A on J4, and the auger came out.
- **A stall check on every move, the pull included:** a joint more than 5° behind its target.

## How the spike check works

The moves are smooth: each starts and stops gently and follows a planned path at a steady pace.
So a joint's current only changes slowly, as the arm's weight shifts from joint to joint.
Something pushing on the arm changes it faster.

About 48 times a second, while a move runs, `arm.jumps()` compares two numbers for each joint:

- the middle (median) of the current's last 3 readings, about 60 ms;
- the middle of its readings over the half second before those.

If they differ by more than `SPIKE_A` for that joint, the arm stops where it is and holds. The
run is graded from what had happened, and the arm backs up (opens, straight up, READY). Using
medians means a single odd reading doesn't count.

- **It needs no model of the arm.** It doesn't care what the current is, only how fast it
  changes, so the same check works at every pose, carrying the auger or not.
- **It ignores the slow changes** of a move: in run 5, J2 went from +0.5 to −1.2 A over the 8.6 s
  to above the auger, a jump of at most 0.24 A.
- **What contact looks like on the real arm:** the pull out of the clips, at 8 mm/s, jumped J5
  by 1.02 A, J3 by 0.74 A and J4 by 0.73 A (run 5; the pull isn't checked). The other moves go
  at 20–50 mm/s, so running into something on them should build up current 2.5–6 times as fast
  as that. The free moves themselves never jumped more than 0.37 A.
- **In the simulated arm,** something in J1's way was caught within 0.5° of it
  (`tests/test_workflow.py`, `test_spike_stops_a_free_move_but_not_the_pull`). No collision has
  been staged on the real arm.
- **Each move's first half second isn't checked,** while the window fills. The arm has barely
  started moving then.
- **It can't see a very slow push,** one that builds up over several seconds. The arm's own
  collision protection and the stall check are there for that.

## The checks that can stop a move

These belong to this script. When one trips, the arm holds where it is, the run is graded from
what had happened, and the arm opens, goes straight up and returns to READY.

| Check | Now | Where | What it does |
|---|---|---|---|
| **Spike** | 1, 1, 1, 1, 1, 1 A (J1–J6) within 0.5 s | `settings.SPIKE_A`, `SPIKE_WINDOW_S`, `SPIKE_SAMPLES`; `--spike-a` for one session | Every move except the pull out of the clips. Stops the arm when a joint's current jumps. Hasn't tripped on the real arm. |
| **Stall** | 5° | `settings.LAG_DEG` | Every move, the pull included. Stops the arm when a joint falls 5° behind its target: something stops it, or it can't keep up. Has never tripped. |
| Arrival | within 1° of the end, 3 s after the move | `arm.py`, `follow()` | Stops the arm if it didn't get there. Has never tripped. |

The rise from the rest and the park still use `Up_and_Down.py`'s own checks, shared with
teleop: current limits of 1.5, 3, 4, 1.5, 4.5 and 1.5 A and a 4° lag (see "Starting and
parking"). Nothing should touch the arm there, and they have never tripped.

## The cycle test

`cycle_test.py` runs for hours, largely unsupervised, and stops only in an emergency (jss265,
2026-12-11). The checks above only **warn** there: a `WARNING` line in the log and a row in
`events.csv`, which `cycle_watch.py` posts on the PR. Each has a much wider **stop** limit in
`settings.py`. `--strict` puts back the stops above. The numbers come from the 49 legs of the
cycle tests on 2026-12-10 and 2026-12-11 (`session-20261210/cycles/`, `session-20261211/cycles/`).

| Check | Warns past | Stops past | Why there |
|---|---|---|---|
| Spike | 1 A | 3 A (`SPIKE_STOP_A`) | Outside the pull, the push and the lift out of the box, no move jumped more than 0.5 A. The lift's 1.0 A stopped leg 31: the wrist letting go of a load (up to 1.7 A) it took on as the fingers closed in the box. 3 A is 3 times the old limit and almost twice that load. |
| Stall | 5° | 15° (`LAG_STOP_DEG`) | No joint has lagged more than 0.43° in any leg. |
| Arrival | not within 1°, 3 s late | not within 3°, 10 s late (`ARRIVE_STOP_DEG`, `ARRIVE_STOP_S`) | Has never happened. Between 1° and 3° it carries on. |
| Wide grip | 6 mm wider than leg 1 | 15 mm (`GRIP_STOP_MM`) | On the tube the fingers vary by under 1 mm. Closed on the auger jammed on its clip (2026-12-10, leg 9), they read 19.5 mm wider, which still stops. |
| Hard push | 1.5 A over the first push | 4 A (`PUSH_STOP_A`) | The push that came down on a clip (2026-12-10, leg 8) was J5 +3.4 A and J2 +2.2 A: now a warning. The pulls of runs 5–7 drew J5 3.3–5.0 A and broke nothing. |
| Feedback gap | 0.5 s | 2 s (`FEEDBACK_STOP_S`) | Never seen. A short gap is more likely over hours; a long one is the E-stop or the power. |

Unchanged, and still stops: the arm's own protections (below: the E-stop, its collision
protection at level 1, its drivers' over-current, over-temperature and stall cut-outs). They
have never tripped, and they are the last line when the script's limits are this wide. The arm
then holds for a person. Each leg's row in `cycles.csv` now has the hottest motor and driver,
and a driver flag coming on is a warning.

Also in the cycle test:

- **No time limit** (`--max-hours 0`) and no heartbeat unless asked (`--heartbeat-s`), so the loop
  carries on after the @claude run that started it ends.
- **The SD card:** it finishes cleanly with under 2 GB free (`DISK_FLOOR_GB`), rather than crash
  with the motors holding. The video takes about 1.4 GB an hour.
- **Anything unexpected** (a bug) backs the arm up and parks it, as a stop does, rather than
  leaving it holding.
- **Fingers that shut on nothing** warn. In the box, the leg then opens above the clips instead of
  pushing the empty fingers down onto whatever is in them.

## The arm's own protections (firmware)

These belong to the arm, and the script can't override them. Read them with
[`arm_limits.py`](arm_limits.py) (read-only: queries only, motors off):

```bash
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python arm_limits.py
```

- **Collision protection: level 1 on every joint** (read 2026-12-10). Levels go from 0 (off) to
  8, and 1 has the lowest threshold, so it's the most sensitive. If it trips, the arm stops and
  reports a collision. The workflow treats that as a fault: the run is graded F, the arm holds,
  and a person decides what happens next. Teleop try 2 (J5 7.3 A) and run 5 (J5 5.0 A) didn't
  trip it. Changing it is `piper.CrashProtectionConfig(j1, ..., j6)`, a setting that stays on
  the arm; nothing in this workflow changes it.
- **Motor drivers.** Each reports over-current, over-temperature, low voltage, collision and
  stall ("locked rotor") flags. `arm_limits.py` prints them; none were set on 2026-12-10. If a
  joint ever stops with no message from the script, check these first.
- **Joint angle limits.** The script plans inside piper_sdk's documented ranges: J1 ±150°, J2
  0–180°, J3 −170–0°, J4 ±100°, J5 ±70° and J6 ±180°. `Up_and_Down.send()` also clamps every
  target to them. The firmware stops J2 and J3 at 0°, and the rest sits just past 0, so
  `arm.start()` widens those two limits to just past the rest (never more than 4°) and `park()`
  sets them back. `arm_limits.py` prints the firmware's own limits, top speeds and accelerations.
- **Speed.** `SPEED_PERCENT` is 25: the arm's own speed cap, in percent (`MotionCtrl_2`).
- **Gripper effort.** 0–5 in piper_sdk's units. The workflow uses 4 (below).

## What the arm drew

All values are in A, as the size of the current whatever its sign.

| | J1 | J2 | J3 | J4 | J5 | J6 |
|---|---|---|---|---|---|---|
| Run 5, the pull, highest (2026-12-10) | 0.5 | 3.2 | 3.1 | 2.0 | 5.0 | 0.4 |
| Run 5, just after the gripper closed on the tube | 0.5 | 2.3 | 2.4 | 2.2 | 4.7 | 0.6 |
| Run 5, every other move, highest | 0.4 | 2.0 | 1.8 | 0.3 | 2.1 | 0.5 |
| Run 5, every other move, biggest jump | 0.20 | 0.30 | 0.37 | 0.07 | 0.34 | 0.24 |
| Teleop try 2, highest | 1.6 | 3.4 | 3.0 | 4.1 | 7.3 | 0.6 |
| Teleop try 2, following, 99th percentile | 0.5 | 2.7 | 1.9 | 1.6 | 2.7 | 0.3 |
| Runs 3 and 4, at the stop (2026-12-04) | | | | | 4.8, 4.6 | |
| Hanging level at READY | 0.0 | 0.2 | 1.2 | 0.1 | 1.8 | 0.0 |
| *The old fixed limits, removed 2026-12-10* | *3* | *7* | *6* | *2* | *4.5* | *1.5* |

- **The squeeze loads the wrist.** The clips hold the tube still, so the closing fingers push
  on the wrist: J5 −4.7 A and J4 −2.2 A in run 5. Easing 3 mm for the pull only took J5 to
  −4.5 A. The load eased off as the auger slid out of the clips, and was gone by 25 mm up.
- **The wrist does the work in the pull,** not the shoulder: J2 and J3 stayed near their
  levels when carrying.

## The gripper

| Setting | Now | What it does |
|---|---|---|
| `GRIP_EFFORT_NM` (or `--grip-effort-nm`) | 4 of 5 | How hard the gripper squeezes, and holds while carrying. Squeezing a tube the clips hold still pushes the wrist: that is where runs 3 and 4's J5 current came from, and run 5's. **Teleop used 1.0 and carried the auger to the box with it.** |
| `GRIP_CLOSE_TO_MM` | 30 | The gripper is told to close to here, past where the sleeves meet, so it stops on the tube. |
| `EASE_FOR_PULL_MM` | 3 | After the close, it opens this much for the pull, then squeezes again once the tube is out. In run 5 it took J5 only from −4.7 to −4.5 A, and the tube stayed caged. If the tube slips out of the eased sleeves (`gripper closed again` reads near shut), use less, such as 1.5. |
| `GRIP_TOLERANCE_MM` | 6 | If the gripper stops more than 6 mm wider than the tube (above 76.6 mm), it's on something else, so it doesn't pull. This is the only gripper-reading check that still stops a run. Closes on the tube have read 36–50 mm. |
| `NOTHING_MM`, `SLIP_MM` | 0.3, 0.4 mm | These only suggest a grade now (D for an empty close, C if it stayed in the clips, B if it slipped). The run carries on regardless. |
| `gripper_to()` timeout | 4 s | How long it waits for the fingers to stop. |

## Where the arm may go

These are checked when the run is planned, before anything moves. If one fails, the run is graded F
and nothing moves, so they never stall the arm mid-move.

| Limit | Now | Why |
|---|---|---|
| `J1_RANGE_DEG` | −20 to +70° | Keeps the arm off the A1 mini, at its front right. |
| `J6_RANGE_DEG` | −52 to +38° | The wrist camera's cable; 90° in all. |
| `J4_DEG` | 0, held all the time | Keeps the inverse kinematics simple. This is the "unlock J4" in teleop's conclusions. |
| `J5_COMFORT_DEG` | 65° (J5's limit is 70°) | Pointing straight down above about 100 mm would need more than this, so up there the gripper tips outward. At the grasp, J5 is 61.5°. |
| Pitch (`kinematics.ik`) | at least 35° below horizontal | |
| `KEEP_OUT_BOXES` | the A1 mini and the black shelf | Checked for the arm and for the auger it carries. |
| `TABLE_CLEARANCE_MM` | 5 mm | |
| Path continuity | at most 6° between path points | Catches J6 jumping round its window. |
| Reach | about 650 mm | J3 reaches −170°. The holder is 355 mm out. |
| The open fingers fit in the box | 45 mm across, in 56 mm | If not, lower `OPEN_FOR_RELEASE_MM`. |

## Speeds and distances

These set how long a run takes (run 5: 71 s, including two stills), not whether it stalls.

| Setting | Now | |
|---|---|---|
| `MOVE_MM_S` | 50 mm/s | straight-line moves |
| `APPROACH_MM_S` | 20 mm/s | the last 70 mm down to the grasp and the release |
| `PULL_MM_S` | 8 mm/s | the pull: 40 mm in 7.9 s (run 5), 70 mm in 13.7 s (run 6) |
| `JOINT_DEG_S` | 15°/s | the fastest any joint moves |
| `SPEED_PERCENT` | 25 | the arm's own cap |
| `PULL_MM` | 70 mm | 40 until run 6. Held by the white end, run 6's auger came free 28 mm up |
| `APPROACH_MM`, `CARRY_CLEARANCE_MM`, `RELEASE_HEIGHT_MM` | 70, 50, 30 mm | |
| `RELEASE_SHIFT_MM` | 10 mm | the auger's middle is let go this far from the box's middle, toward tag 49. 0 until run 7: run 6's black end landed on tag 37's end block |
| `--reset-s` | 15 s | the wait at READY between runs |

## Starting and parking

`arm.py` starts and parks the arm with `Up_and_Down.py`'s code, which has its own limits.

- **It only starts from the rest, with the motors off.** J1 must be within 10° of 0. J2 must be at
  or below +0.5° and J3 at or above −0.5°. J5 must be between 10° and 35°. J2's and J3's firmware
  limits must read the stock 0°.
- **Rising and parking have their own checks.** The current limits are 1.5, 3, 4, 1.5, 4.5 and
  1.5 A, the lag limit is 4°, and each move must end within 1° within 3 s. Joints move at up to
  12°/s, at speed 15%.
- **It lands on the rest gently.** J5 lowers the gripper until its current drops under 0.7 A.

## Which joint takes which push

This is worked out from the arm's kinematics at the grasp pose. Currents come from piper_sdk's
torque constants: 1.18 N·m per A for J1–J3 and 0.96 for J4–J6 (`cal_effort` in piper_sdk 0.6.2).

| A push at the gripper | Joints that resist it | Extra current |
|---|---|---|
| Straight up, 36 N (both clips, about 18 N each by PR #77's estimate) | J2 and J3 only | about 11 A on J2, 7 A on J3 |
| Along the reach (the way the fingers close), 10 N | J3 and J5 (J2 a little) | J3 2.8 A, J5 2.4 A |
| Along the tube, 10 N | J1 and J4 | J1 3.0 A, J4 2.1 A |
| Tipping the tube up at one end, 1 N·m | **J4 only** | 0.9 A per N·m |
| Rolling the tube about its own axis, 1 N·m | J2, J3 and J5 | about 1 A each |

What this means for the pull:

- **A straight pull is the hardest way out.** If the clips need the full 36 N at once, that is
  12.8 N·m on J2, against about 9 N·m for the arm's rated 1.5 kg payload at full reach. Neither
  teleop nor run 5 pulled that hard: J2 and J3 rose only 1–2 A above hovering, so the clips
  let go with far less than 36 N.
- **The grasp is about 20 mm from one clip and 70 mm from the other.** That comes from
  `GRASP_OFFSET_MM` (−10) and the clip positions noted in `settings.py` (90–100 and 180–190 mm
  from the plain end). So the nearer clip takes about 78% of a straight pull and lets go first.
  The tube then tips, with one end still clipped, and J4 alone holds it. That fits teleop's 12 J4
  snags at its old 2 A limit, and run 5's J4 peak of 2.0 A.
- **Since run 6 the grasp is on the white end, outside the clips** (`GRASP_OFFSET_MM` −55; the
  gear sits between the clips). It is about 51 mm past the near clip and 141 mm from the far one,
  so lifting there levers the near clip off with the far clip as the fulcrum, then pries the far
  one out. That takes less than a straight pull: run 6's pull peaked at J2 −2.8 A, J4 −1.9 A and
  J5 −3.3 A (run 5: −3.2, −2.0 and −5.0), and the auger came free 28 mm up.

## Tuning the spike check

1. **Run with the spike check as it is.** Every move prints
   `peak current (A, J1-J6) …; biggest jump …, spike check …`.
2. **Read the jumps.** `results/currents.csv` has each move's biggest jump per joint
   (`jump_j1_a` … `jump_j6_a`), and `results/traces/<run>.csv` every reading.
   `python plot_trace.py results/traces/spot1_run05.csv` draws the currents with the spike
   check's band, and marks any reading outside it.
3. **Set `SPIKE_A` to about 3 times the biggest jump** the watched moves show in normal runs,
   rounded up to 0.5 A, and never above about 2 A. Higher only makes the check slower to see
   a collision.
   - **Tighter** (a smaller number) catches lighter touches but risks stopping on nothing.
   - **Looser** lets the arm push harder before it stops.
4. **To try a value for one session:** `--spike-a 1,1,1,1,1,1`. To keep it, edit
   `settings.SPIKE_A` and commit.

If the spike check stops a run where nothing touched the arm, its log line says which joint
jumped and by how much. Raise only that joint's value.

## If the pull doesn't free the auger

The pull has no spike check and no current limit from the script, so it stops only on a stall
(a joint 5° behind) or the arm's own protection.

- **It stalls:** the arm can't pull the auger straight out. Squeeze less first
  (`--grip-effort-nm 2`), or change the motion: let J4 follow the tilt during the pull ("unlock
  J4"), grip midway between the clips (`GRASP_OFFSET_MM`) so they let go together, or tip one
  end out first.
- **The clamp lifts with the auger:** the clips hold harder than the clamp weighs. Weigh the
  clamp down or fix it to the table. No check in the script sees this.
- **The arm's collision protection trips:** the run is graded F and the arm holds. See "The
  arm's own protections".

## Changing a limit

- **For one session:** `--spike-a J1,J2,J3,J4,J5,J6` (six values, each above 0 and at most
  10 A) and `--grip-effort-nm` (above 0, at most 5). The session prints what it is using under
  its `session` line, and `currents.csv` records the spike check for every move.
- **For good:** edit [`settings.py`](settings.py) and commit. On mpzy, `git pull` before each
  session. If `settings.py` was edited on mpzy itself, `git pull` refuses to update it: undo the
  edit first with `git checkout settings.py`.
- **The other checks** (stall, arrival, start and park) are in `settings.py`, [`arm.py`](arm.py)
  and `Arm Control/Up_and_Down.py`. Nothing so far suggests changing them.
