# The cycle test at 25%, 50%, 75% and 100% speed (2026-12-12)

jss265 asked on PR #83 ([00:18 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7639812518)) for:
- 2 cycles at each of 25%, 50%, 75% and 100% of the fastest speed from the last answer
  ([`../../session-20261211/speed/max_speed.md`](../../session-20261211/speed/max_speed.md));
- a real-time video like the last one;
- a figure comparing the slow, medium and fast tests.

At [00:30 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7640076385) they
added two more things:
- the acceleration limit should be AgileX's own, not teleop's;
- the 1 s pauses should shrink with the speed, to none at 100%.

**100% = 20.6× the 3-hour run's speeds.** That is where the joints would reach their hardware top
of 172°/s if joint speed grew with the setting: the 3× run's fastest joint went 25°/s. So the four
blocks ran at 5.15×, 10.3×, 15.45× and 20.6×, slowest first.

**Result:** all 16 legs finished, then the arm went to READY and parked. Nothing stopped it.
- **Warnings:** one. On leg 11 (75%), J4's current jumped 1.0 A on the lift out of the box. It
  warns at 1 A and stops at 3 A. The same lift gave all four of session 3's warnings at 1× (J5,
  1.0–1.1 A) and the one at 2× (J5, 1.0 A).
- **Round trips:** 30 s at 25%, 27 s at 50%, 24 s at 75% and 23 s at 100%. Session 3 at 1× took
  77 s and the 3× run 36 s. From 50% up, more speed barely helps:
  - **The arm moves for only ~12 s of a round trip.** No move is shorter than 0.47 s, and most moves
    are short, so the joints spend them speeding up and slowing down at the 286°/s² cap. They peaked at
    43°/s, a quarter of their top speed, however high the setting.
  - **The other ~12 s don't speed up:** the gripper, about 10 s, and the camera's look after each
    drop in the box, 0.6–2.6 s.
- **The gripper (TCP)** peaked at 340 mm/s from 50% up. The 3× run reached 158 mm/s.
- **Lag:** in the cycles, the most any joint trailed its target was 3.45° (J3, carrying to the box).
  On leg 1's move up from READY, J6 trailed by 4.66°. It warns at 5°.
- **The gear** landed +3.8 to +8.2 mm from midway between the clips after every push. Each clip is
  ~35 mm away. That's further out than at 1× (−0.2 to +4.0 mm) and creeping up with speed; the +8.2
  came after the one bad camera read (below).
- **Shoulder current (J2)** in the push and the pull stayed within 0.11 A of the ranges session 3
  saw at 1×. The pull at 100% read 2.93–3.03 A, the highest yet: session 3's top was 2.99 A.
- **Temperatures:** the hottest motor reached 26 °C and the hottest driver 29 °C.

**The video**, in real time and cropped to the cell: [youtube.com/watch?v=7RwugSSonzU](https://www.youtube.com/watch?v=7RwugSSonzU) (public).
[`make_video.py`](make_video.py) made it from mpzy's recording.

## Slow, medium and fast side by side

![](compare.png)

*[`compare.py`](compare.py) → [`compare.txt`](compare.txt). Slow is session 3, 146 cycles at 1×
([`../../session-20261211/cycles/session3/`](../../session-20261211/cycles/session3/)). Medium is the
1.5×, 2× and 3× test ([`../../session-20261211/speed/run/`](../../session-20261211/speed/run/)). Fast
is this test ([`run/`](run/)).*

- **Round trip:** start to start, as a median. The colour is the time the arm moved (from the
  traces); the grey is the rest: the gripper, the camera's look and the pauses.
- **Gear:** where the gear sat after each push, from the video. The −7.0 at 1× is session 3's
  one push out of 146 that landed outside −0.2 to +4.0.
- **Fastest gripper speed and lag:** both from the arm's own joint readings.
- **Biggest current jump:** the spike check replayed on every move without contact, with the window
  each run used: 0.5 s up to 3×, 0.15 s in this test.
- **Shoulder current:** J2's highest current in each push (○) and pull (●).
- **Leg 1's move up from READY is left out** of every panel, because no other leg makes it. At 25%,
  J6 trailed its target by 4.66° on it, the most of any move in the test.

| Speed | Round trip | Arm moving per round trip | Fastest TCP | Fastest joint | Most lag | Biggest jump, no contact | Push, J2 peak | Pull, J2 peak | Gear after the push |
|---|---|---|---|---|---|---|---|---|---|
| 1× (session 3, 146 cycles) | 76.9 s | 67.2 s | 68 mm/s | 12°/s | 0.53° | 1.14 A (J5) | 2.28–2.78 A | 2.79–2.99 A | −0.2 to +4.0 mm (one −7.0) |
| 1.5× | 58.6 s | 46.9 s | 88 mm/s | 15°/s | 0.51° | 0.44 A (J3) | 2.53–2.54 A | 2.81–2.83 A | +2.8, +3.0 mm |
| 2× | 47.9 s | 33.4 s | 115 mm/s | 20°/s | 0.74° | 1.01 A (J5) | 2.33–2.53 A | 2.81–2.85 A | +1.5, +3.8 mm |
| 3× | 36.5 s | 23.9 s | 158 mm/s | 25°/s | 1.28° | 0.51 A (J2) | 2.62–2.65 A | 2.80–2.84 A | +3.2, +4.0 mm |
| **25%, 5.15×** | 29.6 s | 16.5 s | 255 mm/s | 35°/s | 2.28° | 0.47 A (J2) | 2.54–2.66 A | 2.78–2.87 A | +3.8, +4.2 mm |
| **50%, 10.3×** | 26.6 s | 12.6 s | 342 mm/s | 43°/s | 3.39° | 0.55 A (J2) | 2.82–2.89 A | 2.82–2.85 A | +4.8, +5.0 mm |
| **75%, 15.45×** | 23.6 s | 11.7 s | 338 mm/s | 43°/s | 3.45° | 1.04 A (J4) | 2.17–2.21 A | 2.81–2.83 A | +4.2, +6.2 mm |
| **100%, 20.6×** | 23.4 s | 11.6 s | 338 mm/s | 43°/s | 3.41° | 0.57 A (J2) | 2.67–2.74 A | 2.93–3.03 A | +5.0, +8.2 mm |

**Where the time went, against the plan:**

| | 25% | 50% | 75% | 100% |
|---|---|---|---|---|
| Arm moving per round trip, planned | 15.2 s | 12.4 s | 11.7 s | 11.4 s |
| … measured | 16.5 s | 12.6 s | 11.7 s | 11.6 s |
| … with teleop's cap, as first planned | 19.7 s | 17.4 s | 16.7 s | 16.4 s |
| Pause after each leg | 0.75 s | 0.5 s | 0.25 s | none |

**The arm kept up with the cap.** Smoothed over 0.14 s (a quadratic over 7 readings), the targets
asked at most 274°/s² and the joints measured at most 303°/s². That peak was J5 on the lift out of
the box at 25%, against 258°/s² asked there.

**One bad camera read.** After leg 12's drop, the look read the auger's edge at +73.0 mm in the box.
The video, 0.6 s after the leg, shows it at +32.8, where legs 6 and 8 left it. The 15 mm clamp on the
pick (`CENTRE_MAX_SHIFT_MM`) held it to 3 mm more than a right read would have moved it. The next push
put the gear at +8.2 mm, the most of the run. Every other look agreed with the video to 0.3 mm.

**Gear.** [`../../session-20261211/cycles/measure_gear.py`](../../session-20261211/cycles/measure_gear.py)
measured it on mpzy from the video ([`run/gear.csv`](run/gear.csv)), with the white tip at sharpness 1.6–2.2,
as before.
- **At 75% and 100%, the gripper is already back at the auger 0.6 s after a push,** because the
  pause is that short. The tip still shows in every frame, so the reading holds.
- **After the pushes, the clips look is skipped** whenever the pause is cut (`cycle_test.py`), so
  `cycles.csv`'s `gear_mm` is empty and the video is the only record.

## AgileX's limits (jss265's 00:30 question)

**AgileX publishes per-joint limits in its SDK** (piper_sdk 0.6.2). They are settings the arm
stores:
- **Acceleration:** `JointMaxAccConfig` (CAN 0x475) takes 0–500 in 0.01 rad/s², so at most
  5 rad/s² = **286°/s²**.
- **Speed:** `MotorAngleLimitMaxSpdSet` (0x474) takes 0–3000 in 0.001 rad/s, so at most
  3 rad/s = **172°/s**.

**Teleop's 360°/s² was not conservative next to these.** It's above AgileX's ceiling of 286. What
held the earlier fast runs back was how the code measured acceleration:
- **It read the stream of targets over a single 20 ms step.** There, one bend in a path reads 2–7×
  higher than what the arm does, and the code slowed the whole move to suit it.
- **This run reads over 60 ms (`--arm-accel`),** about how quickly the arm responds, against the
  arm's own 286°/s². A bend's change of speed is then at most 17°/s, which the arm rounds off by at
  most 0.5° (~1 mm at the fingers).

**What the arm itself is set to is unclear.** `arm_limits.py` (00:34 UTC, motors off) read raw 500
for acceleration and 300 for top speed on every joint.
- **500 would be AgileX's top acceleration,** 5 rad/s², in the units its setting command uses.
- **But the SDK's readback docs and AgileX's own `detect_arm.py` demo read both values in 0.001
  units:** 0.5 rad/s² (29°/s²) and 0.3 rad/s (17°/s).
- **The arm already moves faster than that** in streamed joint moves: 43°/s and ~300°/s² in this run,
  45°/s in teleop. So either the readback units are off by 10×, or those limits don't bind here.
- **Either way, 286°/s² is AgileX's documented ceiling,** so that is what this run capped at.

**A correction to an earlier comment.** It said moves the code read as asking 920°/s² measured at most
~180°/s² on the arm. The 920 was the reading before the code stretched the move. After the stretch, the
code's reading was at most 360°/s², and on the 3× run the joints, smoothed over 0.14 s, measured at most
~180°/s², about what the stretched targets asked (150–175°/s²).

## The run (records in [`run/`](run/))

| UTC | What |
|---|---|
| 00:18:07 | jss265: "The workspace is clear, I'm near the E-Stop, we are ready to go." |
| 00:28:15 | A still and the plan, camera only, arm off. The clamp and the box sat where they did for the last test, and the auger was in the box. |
| 00:30:23 | jss265: AgileX's acceleration limit, and pauses to none at 100%. |
| 00:34:22–28 | `arm_limits.py`: relay on, the motors never enabled, relay off. |
| 00:37–00:41 | `--arm-accel --pause-to-zero-at 20.6` on the simulated arm: 16 legs, no warnings, parked. |
| 00:41:57 | Relay on. `arm_power.py run -- cycle_test.py --go --yes --video --wait-go 900 --speeds "5.15:2,10.3:2,15.45:2,20.6:2" --arm-accel --pause-to-zero-at 20.6`, started with `setsid nohup`. |
| 00:42 | The plan was OK and matched 00:28's ([`run/plan.jpg`](run/plan.jpg)). The clamp was at x 304.2, y 233.3 mm (tag 12) and the box at x 171.5, y 219.1 mm (tags 37 and 49). The auger's edge was at +30.2 mm in the box, with nobody in the frame. |
| 00:43:10 | Go, after I checked the still. The video starts at 00:43:11.6. |
| 00:43:21.8 | Leg 1, box → clips, at 25% (5.15×). |
| 00:44:23.7 | Leg 5, at 50% (10.3×). |
| 00:45:15.0 | Leg 9, at 75% (15.45×). |
| 00:45:45.2 | The one warning, leg 11: J4 jumped 1.0 A on the lift out of the box. |
| 00:46:04.0 | Leg 13, at 100% (20.6×). |
| 00:46:52 | 16 legs done. To READY at 1×, then parked. |
| 00:47:22 | Relay off, `can0` down. |

[`run/run_log.txt`](run/run_log.txt) is the whole log without the 456 `[h264 @ …]` lines that ffmpeg's
decoder printed while the camera's looks read the recording. [`run/traces.tar.xz`](run/traces.tar.xz)
has every reading of every move.

## How it ran

```bash
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python cycle_test.py --go --yes --video \
    --wait-go 900 --speeds "5.15:2,10.3:2,15.45:2,20.6:2" --arm-accel --pause-to-zero-at 20.6
```

- **`--speeds` now goes up to 21×** (`settings.SPEED_FACTOR_MAX`, 3 until today). Over 4× the arm's
  own speed cap (`MotionCtrl_2`) is 40%, ~70°/s, which teleop's follower also uses. The spike check's window
  shrinks with the factor, 0.5 s / factor, but not under 0.15 s.
- **`--arm-accel`:** the acceleration cap is `settings.ARM_ACCEL_DEG_S2` (286) read over
  `ARM_ACCEL_STEP` (3) 20 ms steps, in place of 360 over 1. 1× is unchanged: nothing stretches.
- **`--pause-to-zero-at K`:** the pause after each leg is 1 s × (1 − factor / K). After a drop in the
  box the camera's look still runs, ~0.6–2.6 s, to keep the gear centred; at 100% that's the only wait.
  The look after a push only logged, so it's skipped whenever the pause is cut.
- The tests in [`../../tests/test_workflow.py`](../../tests/test_workflow.py) check all three.

## Changes on mpzy

- `~/robot-arms` fast-forwarded to `fdd9e61` for the run (it was at `c3c4792`).
- `results/cycles/20261212-004202Z/` holds the run, the video (97 MB, 00:43:11–00:47:17 UTC) and
  `gear.csv`. The run's output is in `~/pd_w1_speed2_run.log` and `~/arm_power_runs/`.
- Nothing else: the plan check's script, `measure_gear.py`'s crops and the traces' tarball in `/tmp`
  are deleted.
