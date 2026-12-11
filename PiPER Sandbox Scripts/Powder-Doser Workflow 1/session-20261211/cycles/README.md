# 2026-12-11, cycles until failure, second try: the camera keeps the gear between the clips

Clayton Blodgett on [PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83) (00:35 UTC):
in the last test the auger walked every cycle. Use what the pings found, and use the camera to put
the auger's gear directly between the clips (over the AprilTag) between cycles. Then run the test
again and count cycles until failure; they comment to stop it. He was at the E-stop.

`cycle_test.py` ran on mpzy by itself; `cycle_watch.py`, on the @claude run, kept its heartbeat
fresh and watched the PR. Session 1 is the first try, which I stopped after 9 legs; session 2 is
the test. Session 3 is the long run that followed: its checks warn at their old limits and stop
only far past them, and it ran 146 full cycles in 3 h 8 min until it was asked to stop
([below](#session-3-the-long-run-146-full-cycles-until-asked-to-stop)).

![Where the gear sat after each push](gear.png)

*The gear's middle after each push, mm from midway between the clips (+ toward the far clip). The
grey bands are where it meets a clip. The first cycle test is
[`../../session-20261210/cycles/`](../../session-20261210/cycles/), from its black/white edge;
sessions 1 and 2 are from the auger's white tip ([below](#how-the-gear-was-measured)). Push 0 is
the still before the first leg. Session 2 started with the auger in the box, so it has none.
[`plot_gear.py`](plot_gear.py) draws it.*

## What changed since the first loop

- **The fingers pick the auger up in the box where they let it go**
  ([`111db6e`](https://github.com/vertical-cloud-lab/robot-arms/commit/111db6e), from the ping
  before this one). In the first loop they went back down 7 mm toward tag 37 of where they had let
  go, so the grip moved 7 mm along the auger every cycle and the auger walked toward the camera's
  clip ([`drift/`](../../session-20261210/cycles/drift/)).
- **The camera aims each push at midway between the clips**
  ([`c1d1c80`](https://github.com/vertical-cloud-lab/robot-arms/commit/c1d1c80)). After each drop,
  `cycle_test.py` reads the newest frame of its own video (0.5–2.4 s) and finds where the auger's
  black/white edge lies in the box, E. The fingers then go down for it at P = 41 − A + E (box x,
  mm), which puts the gear at holder x 41 after the push: midway between the clips, over tag 40.
  A is 6.7 mm, from the first loop's three good pushes. P stays within 15 mm of where they let go.
- **A stays fixed** ([`e148bda`](https://github.com/vertical-cloud-lab/robot-arms/commit/e148bda)).
  `c1d1c80` also read where the gear went after each push and learned A from it. With the gear
  midway, the gripper hides the black/white edge in the clips, so that reading was wrong (session
  1). It's still logged, but not used.

## Session 1: 00:54–01:01 UTC, 9 legs, stopped by me

| Time (UTC) | What |
|---|---|
| 00:54:06 | Relay on. `arm_power.py run -- cycle_test.py --go --yes --video --wait-go 900 --heartbeat-s 300 --max-hours 4.5` |
| 00:54:12 | The still: the auger in the clips, gear 2.2 mm toward the camera from midway (from the edge; the arm was parked, so nothing hid it). Plan OK ([`session1/plan.jpg`](session1/plan.jpg)). |
| 00:55:00 | Go; video started. |
| 00:55:11 | Leg 1 (clips → box). |
| 00:56:42 | Push 1 (leg 2). The clips reading said the gear was 3.8 mm toward the camera; A became 3.0. |
| 00:58:01 | Push 2 (leg 4). It said 19.5 mm toward the camera, which is far off. |
| 00:59:20 | Push 3 (leg 6). A became −2.4. |
| 01:00:40 | Push 4 (leg 8). A became −6.0, and the next pick hit the 15 mm limit. |
| 01:00:49 | I touched the stop file. Leg 9 (clips → box) carried on to its end. |
| 01:01:21 | Finishing: to READY, then parked. |
| 01:01:47 | Video stopped. |
| 01:01:51 | Relay off, `can0` down. |

**Why I stopped it.** The picks moved the wrong way: +12, +3, +11, +15 and +15 mm from where the
fingers let go. The clips readings jumped about (3.8, 19.5, 11.0 and 3.5 mm toward the camera)
while the auger's white tip, in the same frames, put the gear 2.2, 3.2, 5.5 and then 11.0 mm toward
the far clip. With the gear midway, the gripper hovers right above it after a push and hides the
black/white edge; the reading found the edge of a black finger in front of the white tube instead.
Learning A from it walked the gear the other way, 11 mm in four pushes.

![Session 1: what the clips reading found](images/session1_hidden_edge.jpg)

*Session 1, after the drop in leg 1 (left) and after push 1 (right). Red: the edge in the box.
After the push, magenta is the white tip and orange is where that puts the gear's middle; the
black/white edge is behind the finger.*

## Session 2: 01:02–01:23 UTC, 15 full cycles, then it stopped itself

| Time (UTC) | What |
|---|---|
| 01:02:05 | Relay on. The same command as session 1. |
| 01:02:11 | The still: the auger in the box, the clips empty. The box came from tag 49 alone (more [below](#what-to-change)). The edge in the box at +21.8 mm, so the first pick 1.0 mm from where the fingers let go. Plan OK ([`session2/plan.jpg`](session2/plan.jpg)). |
| 01:02:53 | Go; video from 01:02:54.6. |
| 01:03:05 | Leg 1 (box → clips). |
| 01:22:44 | Leg 31 (box → clips), after 30 legs without a fault. The fingers closed on the auger at 35.8 mm. |
| 01:22:56 | 1.2 s into the lift out of the box, J4's and J5's currents each jumped 1.0 A, and the spike check (1 A) stopped it. It opened, went straight up, back to READY, and parked. The auger stayed in the box. |
| 01:23:25 | Video stopped. |
| 01:23:29 | Relay off, `can0` down. Nobody had commented. |

- **30 legs, 15 full cycles,** against 4 pushes before the gear came down on a clip in the first
  loop. Every push and pull went through. Legs took 38.7–38.8 s out and 35.9–36.1 s in (leg 1,
  from READY, 47.7 s), so a cycle took 74.7 s. The camera's look took 0.5–2.4 s.
- **The gear stayed between the clips.** From the white tip, the 15 pushes put it −4.5, +3.2,
  +2.2, −0.8, +3.0, +3.0, +0.2, +3.0, +0.5, +2.5, +3.2, +3.0, +2.5, −1.2 and +3.2 mm from
  midway ([`session2/gear.csv`](session2/gear.csv)). The clips leave about 35 mm on each side.
- **Where the fingers went down in the box,** mm from where they let go (+ toward tag 49):
  +1.0, +11.5, +4.5, 0.0, +4.0, +4.0, −0.5, +3.5, 0.0, +3.0, +4.5, +4.5, +4.0, 0.0, +11.0, and
  +1.0 for leg 31. Legs 7 and 27 went down where the fingers let go because `cycle_test.py` saw
  no clear edge after the drop before (legs 6 and 26); leg 17's 0.0 is a reading.

![Session 2: the clamp after six of the pushes](images/session2_pushes.jpg)

*Session 2, after pushes 1, 4, 8, 11, 14 and 15. Magenta: the white tip `measure_gear.py` found.
Orange: where that puts the gear's middle, behind the fingers.*

### Why leg 31 stopped

![The wrist's currents on every lift out of the box](lift.png)

*J4's and J5's currents through each lift out of the box in session 2
([`plot_lift.py`](plot_lift.py), from [`session2/traces/`](session2/traces/)).*

- **Three lifts started with the wrist loaded:** legs 13, 17 and 31, at J4 +1.3 A and J5
  −1.5 to −1.6 A, against about 0.1 and 0.0 A on the other 13. The load came while the fingers
  closed: both were near zero as the arm came down. In all three the fingers stopped
  0.5–0.7 mm wider than usual (36.0, 35.9 and 35.8 mm, against 35.2–35.5 on the other 13).
- **In all three the load went away in the first 1.3 s of the lift,** about the first 16 mm. In
  legs 13 and 17 it eased off smoothly. In leg 31 the last 0.5 A went in one 20 ms reading,
  and J4 turned 0.33°. The spike check counts that as a jump of 1.0 A, so it stopped there.
- **Session 1 had one too:** leg 4 (J4 +1.6 A, J5 −1.7 A, fingers at 36.3 mm). The first loop
  on 2026-12-10, which picked 7 mm further toward tag 37, had nothing like it (at most J4 0.2 A
  and J5 −0.7 A at the start of a lift).
- **What loads the wrist isn't visible** in the video at this size: the fingers and the auger
  look the same as in other picks ([`images/leg31_stop.jpg`](images/leg31_stop.jpg)). Something
  holds the fingers or the auger sideways while they close, and lets go after about 16 mm of
  rise: perhaps a finger against the box's wall or its ledge. In session 2 it happened only when the
  fingers went down within 1 mm of where they let go (3 of those 6 picks, against none of the 10
  picks 3–11.5 mm toward tag 49). That's suggestive, not settled.

![Leg 31 in the box](images/leg31_stop.jpg)

*Leg 31, from the video, about 01:22:50, :55, :57.5 and :59 UTC: the fingers down at the auger,
closed and lifting, open after the stop, and going straight up without it.*

### What to change

- **Find what holds the fingers.** Put the auger in the box where leg 31 found it (edge at
  +21.5 mm) and close the gripper on it at the release point (`pick_in_box_mm` 56), with the
  arm off and someone watching the fingers and the box's wall. If one finger is on the wall,
  the camera can aim the fingers across the box as well as along it.
- **Locate the box from both its tags.** Session 2's still didn't see tag 37, so the box came
  from tag 49 alone: x 168.4, y 218.1 mm, yaw 105.8°. The video's frames after the drops see
  both tags and give x 171.7, y 219.0 mm, yaw 107.0°, which matches session 1's two-tag fit
  (171.6, 219.1, 107.1). So session 2's fingers went down about 3.4 mm off across the box,
  and its edge reading missed twice (legs 6 and 26), when `measure_gear.py`, with the
  two-tag box, found it (24.5 and 25.2 mm). `cycle_test.py` could take the box from the first
  frame that shows both tags, or stop when the still sees only one.
- **A is closer to 9 than 6.7.** With the tip readings, the 10 pushes whose pick was 3–11.5 mm
  out give A of 9.0–10.0 mm (legs 1, 13 and 17 give 2.3, 6.7 and 7.3), so the gear sat
  2–3 mm toward the far clip. That's well inside the
  clips' 35 mm. Reading the tip after each push would let `cycle_test.py` learn A properly.

## Session 3, the long run: 146 full cycles until asked to stop

jss265 on PR #83 ([01:54 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7607023042)): keep the stops for a real
emergency, post warnings to the PR instead, and let it run unsupervised for well over an hour.
[`aa227df`](https://github.com/vertical-cloud-lab/robot-arms/commit/aa227df) made the old limits warnings and put the stops far past them
(the table and the reasons are in [`LIMITS.md`](../../LIMITS.md#the-cycle-test)). It also dropped
the heartbeat, time and leg limits, finishes cleanly under 2 GB free, and starts a new video file
every hour. `cycle_watch.py` posted each warning to the PR and touched the stop file for a comment
saying "stop".

![Session 3, cycle by cycle](long.png)

*Session 3 ([`plot_long.py`](plot_long.py)). Top: the gear after each push, from the white tip
in the video. Middle: the hottest motor and driver in each cycle. Bottom: J5's biggest current
jump on each lift out of the box, against the 1 A warning and the 3 A stop.*

| Time (UTC) | What |
|---|---|
| 02:32:02 | jss265's go: "Looks great. Go for it." |
| 02:32:22 | Relay on. `arm_power.py run -- cycle_test.py --go --yes --video --wait-go 900`, started with `setsid nohup` so that it would outlive the @claude job. |
| 02:32 | The still: the auger in the box, the clips empty. The clamp from tag 12, the box from both its tags, 37 and 49 (fit 1.85 px). The edge in the box at +28.0 mm, so the first pick 7.5 mm from where the fingers let go. Plan OK ([`session3/plan.jpg`](session3/plan.jpg)). |
| 02:33:09 | Go, after I checked the still; video from 02:33:10.3. |
| 02:33:20 | Leg 1 (box → clips). |
| 02:46:53 | Warning, leg 21: J5 jumped 1.1 A on the lift out of the box. The same warning came at legs 43 (03:01, 1.0 A), 161 (04:17, 1.0 A) and 253 (05:16, 1.1 A). |
| 03:33:14 | The video moved to a new file between legs 92 and 93. It did so again at 04:33:33 and 05:33:53. |
| 05:41:30 | jss265: ["Stop the run! Great job!"](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7611246134). `cycle_watch.py` touched the stop file a second later. |
| 05:41:38 | Leg 292 (clips → box) finished with the auger in the box. Then to READY, and parked. |
| 05:42:04 | Video stopped. |
| 05:42:08 | Relay off, `can0` down. |

- **292 legs, 146 full cycles, 3 h 8 min, and nothing stopped it.** Every pick, push, pull and
  drop went through. Legs took 38.6–39.0 s out and 35.7–36.3 s in (leg 1, from READY, 47.7 s),
  with 1.1–1.2 s between them (up to 4.9 s at a file switch). A cycle took 76.9 s, start to
  start. The camera's look took 0.5–2.4 s.
- **The gear stayed between the clips.** After 145 of the 146 pushes it sat −0.2 to +4.0 mm
  from midway (median +2.8; the clips leave about 35 mm on each side). The other, push 89
  (leg 177), put it 7.0 mm toward the camera's clip. After the drop before it (leg 176) the
  camera saw no clear edge in the box, its only miss in 146 looks, so the fingers went down where
  they had let go. The next push put the gear back at +3.0 mm.
- **Nothing drifted.** The fingers closed on the tube in the clips at 44.3–44.9 mm all run
  (44.8 in leg 1). The picks in the box stayed between 1.5 mm short of and 13 mm past where the
  fingers let go. The leg times didn't change.
- **The temperatures levelled off.** The hottest motor went from 24 to 39 °C and the hottest
  driver from 28 to 40 °C. Both were within 1 °C of that by about 03:55 (cycle 60), and they
  stayed there.
- **The only warnings were the wrist on the lift out of the box**, 4 of 146 lifts at 1.0–1.14 A,
  against a 3 A stop. Every other move the spike check watches (all but the push and the pull)
  jumped 0.51 A at most. No push needed more than 0.57 A over the first (warns at 1.5 A), and no
  grip was more than 1.0 mm wider than in leg 1 (warns at 6 mm).

![Pushes 88, 89 and 90: the white tip in the clips](session3/images/push88-90_tip.jpg)

*Legs 175, 177 and 179, 0.6 s after each push, with the white tip `measure_gear.py` found in
magenta. In push 89 (middle) the auger sits about 10 mm further toward the camera.*

### What loads the wrist: an auger that stayed where it was dropped

Session 2 tied the loaded lifts to picks within 1 mm of where the fingers let go
([above](#why-leg-31-stopped)). Session 3 narrows that down:

- **30 of the 146 lifts started with the wrist loaded.** On those, J5 jumped 0.64–1.14 A on the
  lift out of the box, against at most 0.28 A on the other 116. The 4 warnings were 4 of the 30,
  and 15 came in each half of the run.
- **All 30 followed a drop where the auger stayed put.** After each drop the edge in the box
  shows how far the auger moved from where the fingers let it go. Before those 30 lifts it had
  moved −1.4 to +2.1 mm (edge at 19.2–22.8 mm), so the fingers went back down within 2 mm of
  where they let go. After the other 114 drops it had moved 2.3–13.1 mm toward tag 49, and none
  of those lifts was loaded.
- **It's the auger, not where the fingers go.** In leg 177 the fingers went down exactly where
  they let go, because the camera missed the edge. That auger had moved, and the lift was calm.
- **In all 30 the fingers closed 0.4–1.0 mm wider:** 45.3–45.8 mm, against 44.3–44.9 mm on the
  other 116. So an auger that stays put sits differently, perhaps against the box's ledge or a
  wall, and something gives way during the lift.
- **What to change:** nothing urgent, since the biggest was 1.14 A against the 3 A stop. To find
  what holds it, drop the auger, then close the fingers where they let go with the arm off and
  someone watching the fingers and the box's walls ([session 2's first
  suggestion](#what-to-change)).

### Temperatures, and the current in the first and last 25 cycles

jss265 on PR #83 ([06:25 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7612121629)): the motor temperature through the run, and each motor's average
current through the box → clips leg, the first 25 cycles against the last 25.
[`plot_temp_current.py`](plot_temp_current.py) draws both from `session3/`.

![Session 3: the hottest motor and driver after each leg](motor_temp.png)

*The hottest motor (dots) and the hottest driver (grey line), read just after each leg. The arm
reports every motor's temperature, but `cycle_test.py` kept only the hottest of each, in whole
°C, so which motor it was isn't known. The shaded spans are the cycles compared below.*

- **They rose fast, then levelled off.** The hottest motor went from 24 °C to 34 °C in the first
  25 cycles (33 min), and the hottest driver from 28 to 36 °C. From about 1.5 h on, both stayed
  within about 1 °C of where they ended: the driver at 39–40 °C, and the motor as below.
- **The motor reading swings every cycle:** 38–39 °C after each clips → box leg (with the 14 s
  pull) and 36–38 °C after each box → clips leg, in the last 25 cycles. A motor that heats in the
  pull and cools a little in the next leg would do that.

![Session 3: each joint's current through the box → clips leg, cycles 1–25 against 122–146](current_first_last.png)

*Each joint's current through the box → clips leg (pick in the box, carry, push into the clips),
the mean of 25 legs each: cycles 1–25 (blue) and 122–146 (orange). Each move is stretched to its
median duration so the legs line up; the grey gaps are the gripper closing and opening, which
aren't traced. Leg 1's first move, from READY, is left out. Every move's numbers, with the spread
across the 25 legs, are in [`current_first_last.csv`](current_first_last.csv).*

- **Three hours later, with the hottest motor about 7 °C warmer on average (24–34 °C, then
  36–39 °C), the leg draws the same current.** Summed over the six joints, the mean |current|
  went from 3.07 to 3.09 A. Apart from J5 in the push, every joint's mean in every move changed by
  0.032 A or less.
- **The one clear change is J5 in the push into the clips.** Its mean went from −0.27 A to −0.38 A
  (the spread from leg to leg is 0.02–0.03 A), and its lowest point in each push from −0.91 A to
  −1.11 A on average: the wrist works harder against the clips before the tube snaps in. It grew
  steadily through the run (−0.27, −0.29, −0.31, −0.33, −0.34 and −0.38 A in blocks of about 25
  cycles), including after the temperatures had nearly levelled off. The snap itself, J2's
  sudden drop, came only 0.08 s later (5.76 s into the push, then 5.84 s), about half a
  millimetre further down. J4 and J6 shift a little in the same part of the push. Why isn't clear
  from the currents. It's far from the push warning, 1.5 A over the first push.
- **The bump at the start of the lift out of the box** (J4 up to +0.45 A, J5 down to −0.5 A) is
  the loaded lifts above: 7 of the first 25 legs and 8 of the last 25.

## How the gear was measured

[`measure_gear.py`](measure_gear.py) takes the frame 0.6 s after each leg ended, as
`cycle_test.py` does. After a push it finds the auger's white tip in the clips: the steepest fall
in brightness along the top of the tube, from its white end onto the table. The gear's middle is
167 mm from the tip (CAD: the auger is 250 mm long, its gear 78–88 mm from the black end). The
gripper above the clips doesn't hide the tip. On the first cycle test's frames, where nothing hid
the edge, the tip and the edge agree to 1 mm (gear 30.5 and 25.2 mm against 30.5 and 24.2).
After a drop it reads the edge in the box, as `cycle_test.py` does.

```bash
# on mpzy, after the run (the video stays there)
PD_W1=~/robot-arms/"PiPER Sandbox Scripts/Powder-Doser Workflow 1" nice -n 19 \
  ~/piper-venv/bin/python measure_gear.py <session folder> <session folder>/video/<file>.ts \
  --start <the video's first frame, HH:MM:SS.s> --crops <folder>
```

## The videos

On mpzy, not in the repo, 1920 × 1080 at 15 fps, H.264 in MPEG-TS, not blurred (check for people
before publishing):

- Session 1: `~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/cycles/20261211-005412Z/video/20261211T005500Z.ts`,
  160 MB, from 00:55:00.8 UTC.
- Session 2: `~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/cycles/20261211-010211Z/video/20261211T010254Z.ts`,
  491 MB, from 01:02:54.6 UTC.
- Session 3: four files in `~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/cycles/20261211-023228Z/video/`:
  `20261211T023310Z.ts` (1,422 MB, from 02:33:10.3 UTC), `20261211T033315Z.ts` (1,433 MB, from
  03:33:15.8), `20261211T043334Z.ts` (1,434 MB, from 04:33:34.5) and `20261211T053354Z.ts`
  (194 MB, from 05:33:54.0 to 05:42:04). Each switch came between legs and lost about 1 s. The
  last second or so of each file has no frames.

## Files

For each session, in `session1/` and `session2/`:

- `cycles.csv`: one row per leg: its start, release and end times, the gripper's readings, and
  the camera's: the edge (`edge_mm`, in the box after a drop and in the clips after a push), the
  gear from the clips reading (`gear_mm`, `gear_off_mm`, not used), where the fingers went down
  in the box (`pick_in_box_mm`), A (`a_mm`) and how long the look took (`look_s`).
- `gear.csv`: `measure_gear.py`'s readings: the gear after each push, from the white tip, and the
  edge in the box after each drop.
- `moves.csv`: each move's highest current and biggest jump, per joint.
- `traces/`: every reading of every move, about 50 a second.
- `run_log.txt`: `arm_power.py run`'s output, without the video decoder's warnings.
- `plan.jpg`: the still before the first leg, with the plan drawn on it.

`session3/` has the same, except:

- `traces.tar.xz` in place of `traces/` (59 MB unpacked: `tar -xJf traces.tar.xz`).
- `events.csv`: every warning and stop, and the start and end, with the time and the leg.
- `gear.csv` comes from [`measure_gear_session3.py`](measure_gear_session3.py), which runs
  `measure_gear.py` once per video file. Legs 92, 186 and 280, the drops just before a file
  switch, have no row.
- `images/push88-90_tip.jpg`: the white tip after pushes 88–90.
