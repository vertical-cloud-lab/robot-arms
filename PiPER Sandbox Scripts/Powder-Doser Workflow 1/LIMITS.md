# The limits on the arm, and how to find the right ones

This file lists every check in Workflow 1 that can stop the arm or keep it from going somewhere. For
each one it says what the check does, whether it stopped a run, and how to change it. It ends with
a quick way to find limits that are still safe but let the arm pull the auger out of its clips.

Sources (2026-12-07):

- the code on this branch;
- runs 1–4 (2026-12-04 01:40–02:01 UTC, [`session-20261204/`](session-20261204/README.md));
- the teleop tries that evening. mpzy logged them in `~/arm_power_runs/20261204-03*.log`, every
  joint's current about 18 times a second. The try that got the auger out is
  `20261204-032927.037Z.log`, 03:29–03:34 UTC; call it **teleop try 2**.

## In short

- **Runs 1 and 2** never pulled. The script's check on the gripper's reading decided the gripper
  was empty and let go. That check no longer stops a run (`dc3abf9`).
- **Runs 3 and 4** stopped the moment the pull began, because J5 drew 4.8 and 4.6 A against its
  4.5 A limit. The gripper hadn't risen at all: at the stop it was 0.03 mm from the grasp height.
  J5 was 0.44° past its target, so the hard squeeze (effort 4 of 5) had pushed the wrist about
  2 mm along the reach. Since then the gripper eases off 3 mm for the pull, and J5's limit for the
  pull is 8 A. **Neither change has run on the arm yet.**
- **Teleop try 2 freed the auger with the wrist, not the shoulder.** J4 reached 4.1 A and J5
  7.3 A, while J2 and J3 peaked at 3.4 and 3.0 A, about half their limits. J4's 2 A limit
  stopped it 12 times and J5's 4.5 A twice. The arm itself reported no error.
- **So the next pull will most likely stop on J4,** whose limit for the pull is still 2 A. J4 is
  the forearm roll, held at 0°. With it there, J4 is the only joint that can stop the auger
  tipping up at one end, which is what happens when one clip lets go before the other (see
  [Which joint takes which push](#which-joint-takes-which-push)).
- **The lag check (5°) won't catch a jam.** The joints are stiff: in teleop, J5 at 7.3 A was
  0.7° behind its target, and J4 at 4 A at most 1.2° behind. Only the current limits stop a jam, so
  each one is, in effect, the most force you allow that joint.

## What the arm drew, against the limits

The current check compares the size of each current with the limit, whatever its sign. Here are
the limits now, and the highest currents the arm has drawn.

| | J1 | J2 | J3 | J4 | J5 | J6 |
|---|---|---|---|---|---|---|
| **Limit, every move except the pull** (`MAX_CURRENT_A`) | 3 | 7 | 6 | 2 | 4.5 | 1.5 |
| **Limit, the pull** (`PULL_MAX_CURRENT_A`) | 3 | 7 | 6 | **2** | 8 | 2 |
| Teleop try 2, highest | 1.6 | 3.4 | 3.0 | **4.1** | **7.3** | 0.6 |
| Teleop try 2, following, 99th percentile | 0.5 | 2.7 | 1.9 | 1.6 | 2.7 | 0.3 |
| Runs 3 and 4, at the stop | | | | | 4.8, 4.6 | |
| Hanging level at READY | 0.0 | 0.2 | 1.2 | 0.1 | 1.8 | 0.0 |

All values are in A. Runs 1–4 recorded only the joint that stopped them. The workflow now logs
every joint for every move: see [Finding the thresholds](#finding-the-thresholds-quickly).

## 1. Limits that can stop the arm in the middle of a move

These checks belong to this script, not to the arm. When one trips, the arm holds where it is. The
run is graded from what had happened by then, and the arm opens, goes straight up and returns to
READY.

| Limit | Now | Where | What it does, and where it bit |
|---|---|---|---|
| Current, every move except the pull | 3, 7, 6, 2, 4.5, 1.5 A | `settings.MAX_CURRENT_A` | Stops the arm if any joint draws more. It came from teleop's `follower.py`, where it catches the arm running into something. It covers the approach, the descent, the **lift right after the pull**, the carry and the return. If the auger is still caught in a clip when the 40 mm pull ends, the lift can stop at J4 2 A or J5 4.5 A. |
| Current, the pull | 3, 7, 6, 2, 8, 2 A | `settings.PULL_MAX_CURRENT_A`, or `--pull-current-a` | The same check, for the 40 mm pull only. J5's 4.5 A stopped runs 3 and 4; it is 8 A now. **J4 is still 2 A.** |
| Lag | 5° | `settings.LAG_DEG` | Stops the arm if a joint falls more than 5° behind its target. It has never tripped. It catches a joint that can't keep up with the speed, not a jam (see above). |
| Arrival | within 1° of the end, 3 s after the move's time | `arm.py`, `follow()` | Stops the arm if it didn't get there. It has never tripped. |

## 2. The arm's own protections (firmware)

These belong to the arm, and the script can't override them. None tripped in runs 1–4 or in teleop:
the error code stayed 0 even with J5 at 7.3 A.

- **Joint angle limits.** The script plans inside piper_sdk's documented ranges: J1 ±150°,
  J2 0–180°, J3 −170–0°, J4 ±100°, J5 ±70° and J6 ±180°. `Up_and_Down.send()` also clamps every
  target to them. The firmware's own limits are a little wider, except that it stops J2 and J3
  at 0°. The rest sits just past 0, so `arm.start()` widens those two limits to just past the
  rest (never more than 4°), and `park()` sets them back.
- **Collision protection.** Each joint has a level from 0 to 8, where 0 means off
  (`CrashProtectionConfig`). The workflow never sets it, so we don't know what the arm is set to.
  If it trips, the arm reports status 7 (collision). The workflow treats that as a fault: the run
  is graded F and stops, and a person decides what happens next. To read the levels while the
  arm is powered: `piper.ArmParamEnquiryAndConfig(param_enquiry=0x02)`, then
  `piper.GetCrashProtectionLevelFeedback()`.
- **Motor drivers.** Each one reports over-current, over-temperature, low voltage, collision and
  stall ("locked rotor") flags (`GetArmLowSpdInfoMsgs()`). The workflow doesn't read them yet. If
  a joint ever stops with no message from the script, check these first.
- **Speed.** `SPEED_PERCENT` is 25: the arm's own speed cap, in percent (`MotionCtrl_2`). The
  firmware's per-joint speed and acceleration limits are left at their defaults.
- **Gripper effort.** 0–5 in piper_sdk's units. The workflow uses 4 (below).

## 3. The gripper

| Setting | Now | What it does |
|---|---|---|
| `GRIP_EFFORT_NM` (or `--grip-effort-nm`) | 4 of 5 | How hard the gripper squeezes, and holds while carrying. Squeezing a tube the clips hold still pushes the wrist if the fingers are slightly off-centre: that is where runs 3 and 4's J5 current came from. **Teleop used 1.0 and carried the auger to the box with it.** |
| `GRIP_CLOSE_TO_MM` | 30 | The gripper is told to close to here, past where the sleeves meet, so it stops on the tube. |
| `EASE_FOR_PULL_MM` | 3 | After the close, it opens this much for the pull, then squeezes again once the tube is out. Not yet run on the arm. If the tube slips out of the eased sleeves (`gripper closed again` reads near shut), use less, such as 1.5. |
| `GRIP_TOLERANCE_MM` | 6 | If the gripper stops more than 6 mm wider than the tube (above 76.6 mm), it's on something else, so it doesn't pull. This is the only gripper-reading check that still stops a run. Closes on the tube have read 36–50 mm. |
| `NOTHING_MM`, `SLIP_MM` | 0.3, 0.4 mm | These only suggest a grade now (D for an empty close, C if it stayed in the clips, B if it slipped). The run carries on regardless. |
| `gripper_to()` timeout | 4 s | How long it waits for the fingers to stop. |

## 4. Where the arm may go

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

## 5. Speeds and distances

These set how long a run takes (about 46 s), not whether it stalls.

| Setting | Now | |
|---|---|---|
| `MOVE_MM_S` | 50 mm/s | straight-line moves |
| `APPROACH_MM_S` | 20 mm/s | the last 70 mm down to the grasp and the release |
| `PULL_MM_S` | 8 mm/s | the pull: 40 mm in 7.9 s |
| `JOINT_DEG_S` | 15°/s | the fastest any joint moves |
| `SPEED_PERCENT` | 25 | the arm's own cap |
| `PULL_MM` | 40 mm | J2 −5.4°, J3 −1.7°, J5 +3.5° over the pull |
| `APPROACH_MM`, `CARRY_CLEARANCE_MM`, `RELEASE_HEIGHT_MM` | 70, 50, 30 mm | |
| `--reset-s` | 15 s | the wait at READY between runs |

## 6. Starting and parking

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
  more than J2's and J3's limits. It is also 12.8 N·m on J2, against about 9 N·m for the arm's
  rated 1.5 kg payload at full reach. Teleop never pulled that hard: J2 and J3 rose only 1–2 A
  above hovering. The operator worked the auger out with the wrist.
- **The grasp is about 20 mm from one clip and 70 mm from the other.** That comes from
  `GRASP_OFFSET_MM` (−10) and the clip positions noted in `settings.py` (90–100 and 180–190 mm
  from the plain end). So the nearer clip takes about 78% of a straight pull and lets go first.
  The tube then tips, with one end still clipped, and J4 alone holds it. That fits teleop's 12 J4
  snags.

## Finding the thresholds quickly

Each step below is one short session: 1–3 runs. A session costs about 1 minute on top of its runs,
to rise from the rest and park again. Nothing in `settings.py` changes until the end.

1. **On mpzy, update first.**
   ```bash
   cd ~/robot-arms && git pull && cd "PiPER Sandbox Scripts/Powder-Doser Workflow 1"
   ```
2. **Run once with the limits as they are.** This is the eased pull, J4 at 2 A and J5 at 8 A.
   ```bash
   ~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python auger_test.py --spot 1 --runs 1 --go
   ```
   From an `@claude` run, add `--yes --reset-s 15`.
3. **Read what each joint drew.** The log shows `peak current (A, J1-J6) …, limits …` after every
   move, and the currents after `gripper closed` and `gripper eased`. The same numbers go to
   `results/currents.csv`, one row per move.
4. **Raise only the joint that stopped the pull, one step at a time, up to its ceiling.**

   | It stopped on | Next step | Ceiling | If it still stops at the ceiling |
   |---|---|---|---|
   | J4 (most likely) | `--pull-current-a 3,7,6,3,8,2`, then `3,7,6,4,8,2` | 4 A, about teleop's highest | Don't go higher. Change the motion: let J4 follow the tilt during the pull ("unlock J4"), or grip midway between the clips (`GRASP_OFFSET_MM`) so they let go together. |
   | J5 | Squeeze less first: `--grip-effort-nm 2`, then `1.5`. After `gripper eased`, J5 should be back near its hanging current. | 8 A, already above teleop's 7.3 | Same as for J4. |
   | J2 or J3 | Don't raise them. | 7 A, 6 A | The straight pull needs more force than the arm should give at this reach. Loosen the clips, or peel one end out first. |
   | J1 or J6 | Look at the after-still. So far neither has drawn more than about half its limit. | 3 A, 2 A | |

   For example: `… auger_test.py --spot 1 --runs 1 --go --pull-current-a 3,7,6,3,8,2`.
5. **Once the pull works, run 3–5 more with the same flags.**
6. **Write the limits down.** For each joint, take the highest `pull out of the clips` value in
   `currents.csv` from the runs that worked. Set its limit about 25% above that, rounded up to
   0.5 A, and no higher than the ceiling. Put the six values in `PULL_MAX_CURRENT_A` in
   `settings.py` and commit, so the next sessions use them without the flag. If the moves
   other than the pull come within about 25% of `MAX_CURRENT_A`, do the same there.

Every move is still checked against a limit, so raising one only lets that joint push harder,
during the pull alone. The arm's own collision and driver protections stay on top of all of this.

## Changing a limit

- **For one session:** `--pull-current-a J1,J2,J3,J4,J5,J6` (six values, each above 0 and at most
  10 A) and `--grip-effort-nm` (above 0, at most 5). The session prints the limits it is using
  under its `session` line, and `currents.csv` records them for every move.
- **For good:** edit [`settings.py`](settings.py) and commit. On mpzy, `git pull` before each
  session. If `settings.py` was edited on mpzy itself, `git pull` refuses to update it: undo the
  edit first with `git checkout settings.py`.
- **The other limits** (lag, arrival, start and park) are in [`arm.py`](arm.py) and
  `Arm Control/Up_and_Down.py`. Nothing so far suggests changing them.
