# Print removal: what happened, run by run

Oldest first, moved here from the README. What to do now is in the
[arm-by-eye skill](../../.claude/skills/arm-by-eye/SKILL.md). Add new runs at the end of the runs, in 15 lines or fewer.

## What leg 2 learned (2026-12-29 and 30)

Two tries on the real arm, both gated, and both parked with the motors and the relay off
afterwards. Neither lifted the housing. The logs are `~/print_removal/run_20261229T213919Z.log`
and `run_20261229T232842Z.log` on mpzy; the frames and measurements are in `campaign/leg2/` on
the campaign branch, and the thread is issue 119.

**What worked.**
- The gated steps, the stop signal and backing out. The first try was stopped by a comment at
  gate 3 and held with the motors on for 26 minutes, until Sterling's reply. Then it backed out
  the way it came and parked. No move's peak current went over 2.5 A, and no jump over 0.5 A.
- Measuring the gripper against the plan from one full-resolution front still, compared with a
  still of the empty scene (`campaign/tools/measure_g3.py`). It found the arm's own error,
  below. After the correction the gripper came down 6.5 mm off the planned line; a −2.5 mm
  shift at the gate brought that to about 1.6 mm.
- Down in front of the housing, then 96 mm along its wall at 4 mm/s with a sleeve on each
  side, without touching it.

**The arm lands about 16 mm off.** At the hover the gripper was 15.6 ± 2 mm toward plate −X of
where the plan put it ([measurement](https://github.com/vertical-cloud-lab/robot-arms/blob/e1c325f/campaign/leg2/20261229T2235Z_gate3_alignment.md)).
The plate pose fitted through the front camera is right for the camera, but the arm puts the
gripper somewhere else. `ARM_CORRECTION_PLATE_MM = (19.6, 0)` in `pr_settings.py` moves the
arm's idea of the plate 19.6 mm toward +X; it aims to land 4 mm on the open side of the grasp.
The cause isn't known yet.

**The sleeves aren't what the planner models.** The fingers carry the auger-swap attachments
(PR 44's `alt_b_sleeves.step`; the printed shell is issue 55's `sleeve_main_shell_x2.stl`,
byte-identical to the CAD's). The planner models each sleeve as an 8 mm × 28 mm block with a
flat lower 20 mm. The real sleeves:
- are **48.4 mm wide** across the closing direction, centred on the J6 axis, with square side
  edges;
- are **22.1 mm deep** face to back at the lip (h 3 to 9.4 mm above the tip), and **33.5 mm**
  with the finger and the fixing shell (h about 13 to 44);
- have a **25.2 mm bore** in each face, centred 17.1 mm above the tip and up to 11.6 mm deep,
  for holding an auger. That bore is the "recess" the planner put 22 mm up;
- can hold a flat wall **only on two 2 mm strips:** the jaw strip, 1.0–3.05 mm above the tip,
  split into two 19.2 mm pads by a 10 mm notch, and the tooth strip, 31.15–33.15 mm up, across
  the full width;
- put their tips **152.1 mm** from the J6 face in the CAD, not the planner's 162, which came
  from a camera still. If the planner's flange is the J6 face, the strips sit about 10 mm
  higher than planned.

**The closed reading is about 35, not 45.6.** Under power, the sleeves shut on nothing at a
reading of 34.7–36.2 (Dec 4–10: the Powder-Doser README and the #94 runbook). The 45.6 came from
teleop on 2026-11-12, with the gripper moved by hand.

**What the failed grip looked like.** On the second try (23:43 UTC) the sleeves closed from a
reading of 99.5 to their target, 52.3, and stopped there. The gripper read −0.05 N m of the
1.5 it was given. The code counted that as a grip, because it only checked for closing past the
part.
- **Where the sleeves really were.** With the real closed reading, the target was a 17.6 mm gap,
  not 6.7, and the open sleeves had been 64.8 mm apart, not 53.9.
- **Why it turned the housing.** The real sleeves are 48.4 mm wide, closed 16° off square and
  lean with the tool. Their corners meet a 3 mm wall at a gap of about 17 to 24 mm. So the
  corners pushed the housing, which had come loose from the plate, and turned it about 9–10°
  instead of squeezing it
  ([open vs closed](https://github.com/vertical-cloud-lab/robot-arms/blob/6fde988/campaign/leg2/frames/2345Z_run2_grip_open_vs_closed.jpg),
  [stills with the arm parked](https://github.com/vertical-cloud-lab/robot-arms/blob/e533253/campaign/leg2/frames/0001Z_housing_turned_front_still.jpg)).
- **Why I missed it.** From the front camera, a sleeve hiding part of the wall looked like
  nothing had moved, and the printer camera's view looked much the same at a glance. Sterling
  saw it turn on the stream. Before saying a part hasn't moved, compare a still with the arm
  parked against the empty scene.

**Changed after leg 2, not yet run on the arm:**
- `GRIPPER_CLOSED_READING_MM` is now 35.0 (was 45.6), and `GRIPPER_MAX_READING_MM` is 99.5.
- A grip counts only with a real squeeze: the gripper's effort reading has to be at least 40 %
  of the effort it was given (`GRIP_SQUEEZE_FRACTION`). The housing's grip aims for a 0.5 mm gap,
  so the wall stops the sleeves, not the target. The lift's drop check now compares with the
  gap at the grip.
- A shift at the gate that can't be planned, or that fails a check, is refused and the step
  waits again. It used to end the program with a traceback: +3 mm X needs J5 past 69 for the
  carry.
- The watcher: only a comment that asks to stop or wait stops the arm. A 👎, the
  `campaign-stop` label, a lost connection and the heartbeat still do.
- **Don't reset after a miss** (in a gated run). The sleeves open where they are and the grip
  gate waits again. `go N` grips again there, `go N shift dx dy` moves the grasp first (the same
  re-planned, re-checked shift as at the hover, up to 10 mm in total from the planned grasp), and
  `park` backs out. It's the same try, up to `REGRIP_LIMIT` (3) times; after that a miss backs out
  over the part and counts a try, as before. It never turns the grasp.
- `--go` refuses to run until `SLEEVE_MODEL_CHECKED` is set in `pr_settings.py`, once the
  planner and `render_sim.py` use the real sleeves.

**Before the next try** (Sterling, issue 119, 23:55 and 23:57 UTC on 2026-12-29):
1. Put the real sleeves in `pr_kin.py` (the backs, and the contact strips in `grasp_on_part`),
   `pr_settings.py` and `render_sim.py`. Settle `FINGERTIP_MM`. Gate 5's front still fits the
   CAD's 152.1 better than 162: both sleeves' bottoms sit at or above the outline drawn for 152.1,
   well above the one for 162 (`campaign/leg2/frames/2335Z_fingertip_162_vs_152.jpg`; one view,
   and the arm's own error may have a vertical part). Drawn with the real 48.4 mm sleeves, the
   lowest tip corner comes out 6.1 mm above the plate with 162 and 15.8 mm with 152.1, where the
   plan aimed for 12.
2. At READY, close the gripper on nothing with the removal's effort. That confirms the closed
   reading and shows what the effort reads in a squeeze.
3. Plan for where the housing is now. It's loose and turned about 9–10°; the fit is within
   about ±1 mm across its wall but only ±10 mm along it, so measure again first. The slide and
   the grasp follow the turned wall, and the set-down spot may need to move. The 48.4 mm sleeves
   are as wide as the wall's flat stretch between its bosses (48 mm, Y 76–124), so the grasp
   needs to keep the corners off the bosses.
4. Don't reset after a near miss: the regrip gate above does that for shifts. A turn of up to
   5° isn't in it yet, and would only fit one way, since J6 is 2° from its stop at −52.
5. A GIF is enough for the simulation, and notes can be short while the arm waits.

## The housing came off by eye (2026-12-30, 03:17–03:44 UTC)

`jog.py` took the housing off the plate and stood it upright on the table. It took 72 commands
in 27 minutes with the arm on, with Sterling watching the streams and nobody at the E-stop. The
clips stayed on the plate. Before each move: a fresh frame from the front and back cameras, and
the printer's own camera, which shows the plate best from close up. Every move went through
`jog.py`'s checks; the 9 commands they refused never moved the arm. Across 57 moves the peak
current was 2.4 A and the biggest jump 0.46 A. While carrying the housing the grip read
0.74–0.77 N m the whole time. The log is `~/print_removal/jog_run_20261230b.log` on mpzy, and
the thread (one line per step) is issue 119.

**What worked, in order.**
1. **Line up in front of the housing's end, wide open.** Sleeves fully open (reading 97.9, a
   63 mm gap), J6 at −51.8 so they close across the wall, and the tool as steep as J5 allows
   (−80° low down). Then 10 mm steps down, to the lowest tip about 13 mm over the plate. With
   the 19.6 mm correction the cameras still put the arm about 5 mm off along plate X, so one
   `prel -5 0 0` lined the sleeves up on either side of the wall.
2. **Slide along the wall with a sleeve on each side.** `prel 1.55 9.87 0` is a 10 mm step along
   the wall's turned direction (0.156, 0.988). `prel 1.56 9.88 0` is 10.002 mm, which the
   10 mm limit refuses. 96 mm of this got the tips to mid-wall without touching it. The +X sleeve
   came within the checks' 8 mm of clip 1, so the tips went up 6 mm, then 3 more (17–19 mm over
   the plate).
3. **Close in stages.** In the air, close to a reading of 80 (45 mm gap), then 60 (25 mm). Then
   down to grip height (lowest tip 10.6 mm over the plate), close to 47 (12 mm), then to 35 at
   1.5 N m. It stopped at a reading of 37.2 (2.2 mm gap on the 3 mm wall) with 0.77 N m on it,
   which counts as holding.
4. **Lift, then back out the way it came in.** 3, 5 and 7 mm up, checking on the printer's
   camera that the housing came up with the sleeves. Then about 80 mm back along the wall at
   25 mm over the plate, and up until the tips were 60 mm over it (no longer "near").
5. **Carry high, and set down level.** `rel` keeps the tool's pitch only while J5 has room. Rising
   with J5 at its 69° stop let the tilt flatten by about 1.3° per 10 mm. A `to` that starts at
   J5 = 69.0 is refused (J5 = 69.0 "is over 69"), so `joint 5 -1` first. Then `to 280 -20 150`
   and `pitch` back to the grip's −75.8° so the housing hangs as it stood. Down in steps of
   49, 40, 20 and 10 mm. Then 40 mm toward the arm, because the front camera showed the
   housing's edge over a cardboard ArUco card. Then 5 and 3 mm down. At the grip's pitch the
   housing's bottom is 20.7 mm below the tips' centre, so tips at z 25 leave it about 4 mm over
   the table. `open 60`, up 40 mm (the sleeves still reach 9 mm down around the 66 mm wall, so
   don't swing away yet), up 85 more, `ready`, `park`.

**Where it ended up.** Upright on the table at arm (242, −20), in front of the printer and
behind the cardboard ArUco card. [Front camera, 03:42 UTC, sleeves lifted off it](frames/20261230T0342Z_housing_on_table.jpg). The campaign's table spot, plate (170, −55), doesn't fit the
housing as it was held. Its 120 mm length lies along plate Y, so at that spot the checks put it
over the printer's base and within 25 mm of the screen.

**Fixed on the way.** The arm reads back J6 −52.01 at READY, 0.01° past the cable limit, so the
first move was refused. `pr_kin.problems` now allows 0.05° at the J1 and J6 ranges, and
`jog.py` doesn't check the pose the arm is already in.

## The clips, by eye: not off yet (2026-12-30, 04:22–04:52 UTC)

`jog.py` now lets the sleeves touch one named clip (`target clip1|clip2`) while the other keeps
its 8 mm. It has a gentle `push dX dY` (at most 5 mm at 2 mm/s; it stops if a joint draws 0.5 A
over its draw at rest) and `moved`/`gone` for clips that have shifted or left the plate. The
housing on the table is a keep-out box, and lowering a sleeve tip onto the target clip is refused.
`jogcmd.py` sends one command and prints the result. The 👎 stop through mpzy halted a simulated
arm 1.4 s after GitHub took the reaction. The real arm ran 236 commands in 30 minutes. No stop or
current spike tripped; three pushes stopped at their start on J2 noise (below). Both clips are still on the plate; clip 2 moved a few mm and turned slightly
([front](../../campaign/clips/0448Z_clip2_moved_front.jpg),
[printer camera](../../campaign/clips/0448Z_clip2_moved_printer_camera.jpg), before above,
after below). The log is `~/print_removal/jog_run_20261230c.log` on mpzy.

**What we learned.**
- **The low edge faces the arm.** Over the clips J5 sits at or near 69, so the tool leans 9–17°.
  The closed sleeves cover about 48 × 47 mm, so their far edge rides 10–13 mm above their lowest
  corner, and the lowest corner is always the inner one, toward the arm (plate +X/−Y). A push only
  bites if its leading point is that corner. With J6 at 20 (closing along plate Y), pushing
  toward −X put the high edge first, and it passed over clip 2. With J6 at −52, pushing toward
  +X led with the high end of the face. With J6 about −20 (−20 to +10 by the model), the lowest
  corner leads a push toward +X.
- **The arm lands 20 mm or more short in plate X over the clips.** With the model putting the
  leading corner 20 mm inside clip 2's outline, the front camera still showed the sleeves on the
  camera side of the clip ([zoom](../../campaign/clips/0447Z_sleeves_short_of_clip2.jpg)). The
  housing's 19.6 mm correction (`ARM_CORRECTION_PLATE_MM`) doesn't hold here, so the model's 8 mm
  for the other clip isn't reliable either. That's why I stopped.
- **Nobody sees the contact.** The gripper hides the clip from the printer's camera and the back
  camera, and from the front camera the sleeves and the clips are black on black. Before trying
  again: switch on 76zj or add a low side camera, or measure the real offset over the clips
  first, by eye at a safe height.
- **The gantry keep-out blocks lifting** at plate Y above about 110 with the tool steep. Move
  toward −Y (above the clips' height) or tilt the tool less steep (`pitch 4`), then lift.
- **J2's 0.5 A push allowance trips on noise.** J2 draws 1.8–2.5 A holding the arm out, and three
  pushes stopped at their start. Retrying worked. A median baseline, or 0.7 A for J2, would stop
  that.
- **A push lowers the tips about 0.5–1 mm per 5 mm** toward the arm, as the reach shortens, so
  raise them 1 mm between pushes.
- **Closing on air reads as a squeeze**: the sleeves meet at a reading of 37.9, so `grip 35`
  counts as holding. To close without holding, use `open 38.5`.
- **One command at a time near the parts.** A batch kept going after two lifts were refused and
  crossed over clip 2 with 0.7 mm to spare by the model. Nothing moved, but stop a batch at the
  first refusal.

## The clips, second try by eye: still on the plate (2026-12-30, 06:59–10:43 UTC)

jss265 asked for one more try (issue 119, 06:42 UTC). The rules were: by eye, no simulation,
the closed fingers as upright as they go, and one clip at a time toward the front edge, using PR
77's pushes (+X or −Y only, the lowest corner 1.5–2 mm over the plate). `jog.py` now takes
`target both`, so either clip may be touched, and allows pushes of up to 10 mm. `pr_arm.py`
gives J2 0.7 A over a median of 10 samples, and a push stops only after two samples over that.
The 👎 stop halted a simulated arm 1.1 s after the reaction was posted. The real arm ran 228
commands. The log is `~/print_removal/jog_run_20261230d.log` on mpzy. The time-lapse is
[`campaign/clips2/clips2_timelapse.gif`](../../campaign/clips2/clips2_timelapse.gif), and where the
sleeves swept is [`sweeps_plate_top_view.png`](../../campaign/clips2/sweeps_plate_top_view.png).

**What happened.**
- **J6 at −50 (07:00–07:17).** The front camera put the real sleeves about 16 mm toward plate
  −X of the model ([zoom](../../campaign/clips2/0724Z_front_model_sleeves_green_vs_real.jpg)), the
  same miss as at 04:47, so `moved clip1 16 0` and `moved clip2 16 0` set the clips where the arm
  finds them. Three +X pushes moved nothing.
- **J6 at −20, the lowest corner leading +X (07:20–07:40).** Three sweeps ran at 2–5 mm by the
  model: one through clip 2's whole outline to model X 155, and one 6 mm into clip 1's. Neither clip
  moved, and no joint drew more current. With the arm lifted, the printer camera showed both clips
  exactly where they were printed ([before and after](../../campaign/clips2/0724Z_printer_camera_clips_before_vs_after_sweep.jpg)).
- **J6 at −42, PR 77's closing line of 150° (07:43).** The flat back of the +X sleeve leads. The
  first 10 mm push drew a little more on J2 (2.51 A) and J6 (0.15 A), which might have been the
  first contact.
- **07:43:58: the watcher's fail-safe stopped the arm.** GitHub took 6.9 s to answer one
  reactions read, against a 5 s limit. Nobody reacted 👎. The arm held with the motors on, sleeves
  2.5 mm over the plate by the model, waiting for a reply in the thread as the stop rules require.
- **10:39: jss265 replied `park it`.** The stop was released on both ends: `release <comment id>`
  to the watcher, then `release` to `jog.py`. The arm lifted toward the front, because the gantry
  keep-out blocks lifting above plate Y 105 with the tool this steep. It then went to READY and
  parked at 10:42:42 UTC: J1–J6 −3.55, −2.04, 2.15, −0.49, 23.43, −52.48, all inside
  `arm_home.json`'s ranges. The relay went off at 10:42:51 and `can0` came down. The session is
  `s-20261230T065919Z` in the trials database.

**What we learned.**
- **A 16 mm miss in X doesn't explain the sweeps.** With that offset, the low corner crossed
  clip 2's outline by 20–40 mm. So near the clips the real sleeves are also off in Y, or 7 mm or
  more higher than the model, and neither camera shows which. Next time, measure that first. Find
  where the sleeves really are with a gentle contact at a known edge, a low side camera, or a
  light-coloured tip.
- **The printer camera sees the clips only with the sleeves 25–30 mm up.** Any lower, the Pi and
  heat sink on the arm's wrist fill its view. The front camera sees black sleeves and black clips
  on a black plate.
- **The sleeves are bigger than the clips:** 48 × 46 mm closed, against 26 × 47 mm, and the
  tool's lean (J5 at its 69° cap) leaves only one corner low. The −X and +Y sides ride 10–15 mm
  higher, as the first try found.
- **A blind stop holds the arm until a person replies, even when the cause is GitHub's latency.**
  That's by design. This one held it for 2 h 56 min, overnight in Utah.

## The clips, third try: plate found by touch, clip 1 off (2026-12-30, 16:35–17:41 UTC)

Sterling asked for another try (issue 119, 15:51 UTC): first find the plate by touch, like homing,
then sweep across at that height. The work was by eye, with no new simulation and no video.
`jog.py` gained three commands, each tested on a simulated arm with a simulated plate
([`tests/test_touch_sweep.py`](tests/test_touch_sweep.py)):

- **`touch DOWN [STEP]`** goes down in steps of at most 1 mm (0.5 mm by default) at 0.5 mm/s. It
  may go under the 1.5 mm floor, down to 15 mm below the model. It stops at the first sign of
  contact and backs off 2 mm.
- **`plateat H`** tells the checks where the plate really is. The sleeves may then go down to
  H + 0.5 mm.
- **`sweep dX dY`** makes a stroke of up to 80 mm at 2 mm/s along the plate. It holds the lowest
  tip's height by re-solving the pose along the way, under the push current limit.

The watcher (`campaign_watch.py`) and `jog.py` now carry on by themselves after a stop caused
only by GitHub not answering, if GitHub answers again within 2 minutes with no 👎, label or stop
comment. A stop from a person still waits for a person. On mpzy, a 👎 halted the simulated arm
0.95 s after GitHub took it, and a dropped connection halted it, after which it resumed by itself
4.5 s later ([record](tests/mpzy_stop_test_2026-12-30_clips3.json)). The real arm's logs are
`~/print_removal/jog_run_20261230e.log` to `…i.log` on mpzy.

**Measured plate height: about 8.2 mm below the model.**

| Spot (model plate mm) | J6 | Contact at (lowest tip, over the modelled plate) |
| --- | --- | --- |
| (65, 60) | −20 | 7.2 and 7.4 mm: not the plate. It was J2 friction at J2 ≈ 105.35°, since spot 2 went straight past it |
| (65, 110) | −20 | commanded about −8.0 mm, twice (J2 and J3 currents falling together) |
| (65, 85) | −20 | J2 current falling from −8.0 to −9.0 mm. The printer-base keep-out stopped it at −9.0 |
| (101, 111) | +10 | measured −7.9 mm, commanded −8.3 mm (J3 settled current −0.46 A) |

So the sleeves were about 8 mm higher than the model thought on every earlier try. That explains
why the second try's sweeps passed over both clips. The sweeps here ran with `plateat -8.2`,
with the lowest corner 1.1–1.9 mm over the measured plate.

**The sweeps.**
1. **17:23, +X along model Y 115, 80 mm.** Clip 2 was pushed toward the arm-side (+X) edge, and
   clip 1 turned slightly. The peak was J2 2.39 A, and nothing tripped.
2. **17:26, the same lane again.** It missed, because clip 2 was already further than the lane
   reached.
3. **17:34, −Y along model X ~101, 80 mm, J6 +10.** This came after a fresh touch at that J6.
   Clip 1 was pushed to the front edge, where it hung half over.
4. **17:37, −Y again from model X ~112, 75 mm, past the edge.** **Clip 1 fell off the front
   edge** onto the table.

**Clip 2 stays on.** It sits on the far corner on the arm side, half over the edge, against the
foot of the printer's Z column. It is at about (175–195, 145–170) in the camera's plate frame.
Every pose that reaches that corner either brings the forearm within 20 mm of the gantry, the
gantry keep-out, or needs J1 past −55°. Those limits stayed unchanged, so the arm stopped there.
It parked at 17:40:54 UTC (J1–J6 −3.87, −2.05, 2.19, −0.43, 23.59, −52.46). The relay went off at
17:41:01, and `can0` came down.

![front camera before and after](../../campaign/clips3/front_camera_before_vs_after.jpg)
![printer camera before and after](../../campaign/clips3/printer_camera_before_vs_after.jpg)

The printer camera after each sweep, with the arm lifted 25–30 mm, is in
[`campaign/clips3/`](../../campaign/clips3/).

**What we learned.**
- **Touch works, but trust the currents, not the encoders.** Against the plate the gears wind up
  and the encoders keep turning, so "the tip lags its command" is weak evidence. The honest sign
  is J2 and J3 (and J5) settled currents falling together, step after step.
- **Free air is noisy too:**
  - The joints move in stick-slip jumps of about 0.5 mm.
  - The first step after moving up goes into backlash, so the baseline is taken after it.
  - J2's settled current wanders ±0.4 A.
  - J2 friction at about 105° looks like contact. If you get contact well above where you
    expect, touch again somewhere else.
- **The sleeves' lowest corner leads the TCP by about 25–30 mm** in −Y with J6 at +10 and the
  tool at its usual lean. Plan the start of a −Y stroke from the corner, not the TCP. `moved`
  has to say where the clip really is, or the checks refuse to lower the sleeves behind it.
- **The front camera locates the clips well enough to aim strokes.** Project the clicked pixel
  onto the camera's fitted plate (`PLATE_POSE_FITTED`), then subtract the 19.6 mm arm
  correction to get model coordinates.
- **The far corner near the Z column is out of reach** under the present keep-outs. Parts left
  there need a person, a smaller tool, or a deliberate review of the gantry margin.

## Clip 2 off, pushed with the housing as a tool (2026-12-30, 20:38–21:18 UTC)

Clip 2 sat in the corner that the sleeves can't reach without breaking the gantry keep-out (see
above). Sterling asked (issue 119, 18:13 UTC) for a printed part to be used as a tool, so that the
gripper could stay outside the keep-out, and later (19:39 UTC) for plan 1 from
[PR 77](https://github.com/vertical-cloud-lab/robot-arms/pull/77#issuecomment-8230961772):
- grip the housing across its 17.8 mm end block at the 30 mm end, so about 96 mm sticks out;
- lower the far end into the clip's open ring;
- draw it toward the front and middle;
- finish with −Y sweeps off the front edge.

The work was by eye, with no new simulation and no video. The limits stayed as they were: 10 %
speed, a 1.5 N m squeeze, and the same joint limits and keep-outs.

**What changed in `jog.py`.** It can now pick a part up off the table and carry it:
- **On the table, the housing is a keep-out.** Its mesh is placed where the front camera sees its
  bottom edge (`HOUSING_TABLE_LINE`, moved −12 mm in x, the arm's landing error), and
  everything stays 10 mm clear of it.
- **`target housing`** lets the sleeves touch it.
- **`grip`** with that target carries the housing's mesh in every check from where it was gripped:
  keep-outs with their margins, the table, the clips, and the plate. Only the target clip and
  the plate found by touch may touch it.
- **While it's held,** `touch`, `sweep` and `push` go by the lowest point of either the sleeves or
  the held part. `open` drops its mesh back onto the table as the new keep-out.
- **Tests** are in [`tests/test_housing_tool.py`](tests/test_housing_tool.py). On mpzy, a 👎
  halted the simulated arm about 1 s after it was posted. A killed watcher halted it in 0.1 s,
  and it resumed by itself when the watcher came back
  ([record](tests/mpzy_stop_test_2026-12-30_clips4.json)).

**The run** (logs on mpzy: `~/print_removal/jog_run_20261230j.log`,
`trace_jog_20261230j.json`, `~/arm_power_runs/20261230-203845.889Z.log`):

1. **20:40–20:43, pickup.** The arm went down beside the end block with the sleeves 61 mm apart,
   then closed in stages to a squeeze at a 23.8 mm gap (1.57 N m) and lifted. The housing came
   up level, and the grip read 1.55–1.57 N m for the rest of the run.
2. **20:44–20:46, the carry.** It carried the housing up and over the front of the plate, then went
   toward the back corner in 10 mm steps. The long joint move was held halfway by the gripping
   current ceiling: J2 drew 1.5 A against a 1.3 A ceiling, from the arm's own weight reaching
   out. The same `pto` sent again from where it stopped finished the move.
3. **20:47–20:57, touches at the corner.** With 0.5 mm steps, `touch` read contact at 6–7 mm over
   the model. The currents didn't change, so it was the J2 stick-slip seen in the third try. With
   1 mm steps it went to −9.75 mm with no contact. `gone clip2` took the clip's slicer box out of
   the checks so the end could go into its ring, and `plateat -10` let it work at that height.
4. **Each stroke** went `rel 0 0 -10` two or three times, `touch 10 1.0` (no contact; the floor or
   the printer-base keep-out stopped it at −6.9 to −9.8 mm), `rel 0 0 2`, `sweep`, then lifted
   30 mm to look on the printer and front cameras. J2 peaked at 1.9–2.2 A, and nothing tripped.

   | About (UTC) | Sweep (plate dX, dY) | What the clip did |
   | --- | --- | --- |
   | 20:56 | −8.5, −18.1 (20 mm along 245°) | out of the corner, about 15–20 mm toward −X |
   | 20:59 | −12.7, −27.2 | followed the end |
   | 21:02 | −13.1, −28.1 | now on the open plate, in the printer camera's view |
   | 21:04 | −46.4, −49.7 (68 mm along 227°) | came along under the end, about 60 mm from the front edge |
   | 21:08 | 0, −40 | about 25 mm from the front edge |
   | 21:10 | 0, −35 | at the front edge |
   | 21:12 | back 12 mm in +Y in the air, then 0, −40 | **off the front edge**, onto the table |

5. **21:14–21:17, set-down and park.** The housing went back to where it was picked up. `to` picks
   the steepest pitch J5 allows (−90°), so `pitch 3.9` restored the pickup's −86° before
   lowering. The table check stops a held part 3.5 mm over the table, so it was let go from
   about 4 mm. After `open`, the housing is a keep-out right under the open sleeves, so
   `target housing` was needed before they could lift. The arm parked at 21:17:57 (J1–J6 −3.81,
   −2.05, 2.14, −0.49, 23.69, −52.41). The relay is off (GPIO17 low) and `can0` is down.

![plate before and after](../../campaign/clips4/2117Z_plate_before_after.jpg)
![corner before and after](../../campaign/clips4/2117Z_corner_before_after.jpg)
![printer camera, before to after](../../campaign/clips4/2113Z_printer_camera_sequence.jpg)

**After the run.** Both clips and the housing are on the table. The plate is clear apart from a
thin dark sliver, about 20 mm long, lying near its front edge. It wasn't there before the run.
It could be a strand off one of the parts, but the cameras can't tell what it is, so it needs a
look by a person.

**What we learned.**
- **A held part extends the reach.** The housing's end got about 96 mm past the sleeves into the
  corner. In the model, at the start of the draw, the wrist was 38 mm from the gantry and 57 mm
  from the Z column. The model
  carries the part's mesh, so the same keep-outs protect the printer from it.
- **Hooking the ring and drawing beats pushing.** Once the end was down inside the open ring,
  the clip followed it on every stroke, even on the diagonal ones.
- **An end-block grip across 17.8 mm at 1.5 N m held through every stroke.** The effort stayed
  at 1.56 N m and there was no slip.
- **Long joint moves while holding** can trip the +1 A gripping ceiling on J2 as the arm reaches
  out. Send the move again from where it held.
- **Use 1 mm touch steps** near J2 ≈ 102–105°. With 0.5 mm steps, stick-slip reads as contact.
- **To set a part down, match the pickup's pitch,** and `target` the part before lifting the open
  sleeves away from it.

## The strip off the front edge (2026-12-30, 23:38–23:50 UTC)

After clip 2, a thin dark strip lay across the plate's front edge at about model X 95, half over
it. It was probably the prime line, peeled up by the clip sweeps: it lay where the start G-code
draws that line (X 68–113). `jog.py` was unchanged. Closed sleeves, J6 +10, `gone clip1`,
`gone clip2`, then a touch behind the strip and −Y sweeps of 70 mm past the edge
(`target both`, `plateat -9.0`).

- **Sweep 1 missed because the lowest corner wasn't where the strip was.** With J6 +10 and
  J5 about 50, the sleeves' lowest corner is about 28 mm toward plate +X and 15 mm toward −Y
  of the TCP, and their bottom rises about 2 mm for every 11 mm away from that corner
  (`pr_kin.body_points`). With the TCP at X 96, the corner ran at X 124, and the sleeves passed
  about 4 mm over the strip. Aim the corner, not the TCP, at anything thin.
- **Sweep 2, with the TCP at X 69, took it off.** The touch there read contact at −8.0 mm
  measured (−8.6 commanded), and the sweep ran just above it. J2 peaked at 1.8 A, and nothing
  tripped. Front and printer cameras then showed the plate empty.
- **After a touch, `sweep` checks the commanded height,** which runs about 0.5 mm below the
  measured one, so it may refuse at the floor. Lower `plateat` by 0.5 mm, or lift 0.5 mm first.

The run is `~/print_removal/jog_run_20261230k.log` on mpzy (relay on 23:38:16, off 23:50:30).

![printer camera before and after](../../campaign/strip/2351Z_printer_camera_before_after.jpg)
![front camera before and after](../../campaign/strip/2349Z_front_before_after.jpg)

## Campaign 133, leg 1: pinion 1 off, the prime line out of reach (2026-12-31, 17:03–21:45 UTC)

Issue 133 (sgbaird): print the powder doser's 14T pinion on the A1 mini twice, and take each one off with the arm.
- **Round 1.** Sent 17:15:21, done 17:33:34, bed at 30 °C 17:56:29. With J6 +10, `touch` found the plate at
  −8.55 mm. Two −Y sweeps at −9 mm (17:57, 17:59) slid the pinion off the front edge onto the table. Parked 18:07.
- **The prime line stayed on the front edge** (the start G-code's X 68–113 at Y −2.5). Sterling asked for it to come
  off with the arm before round 2. The sleeves (0.5 mm touch steps to −9.04) and the housing held as a tool (a touch
  at −9.18, then three strokes at −9.0 to −9.9) both stopped at the base keep-out's floor, and the line didn't move.
  A held part adds reach, not depth.
- **A printed scraper** (`campaign/pinion/scraper/`): its blade hangs 33 mm below a grip block, out of `jog.py`'s
  model. Printed 19:55–20:26. Its motion comment (blade numbers worked out by hand, at Sterling's request) had no
  👍 by 21:30, so the arm stayed parked. Leg 2 starts with the scraper on the plate.
- **Round 2's file** (`campaign/pinion/round2/`) has the prime line moved to the purge spot.
- The gripper read wider than on 30 Dec: 42.8 closing on nothing, and 60.2 on the housing (58.9 then).

## Campaign 139, leg 2: plate 3 cleared, plate 4 stuck and the sheet slid (2027-01-02, 13:41–17:30 UTC)

Plate 3's last gear came off after a +X `push` broke it loose, where three −Y strokes had held on J4/J5. Plate 4 printed
whole. Two of its gears came off: front X 148 went onto the printer's base, out of reach. Front X 68 and back X 148
each held through five tries (strokes and pushes, all stopped by J5 or J4 within a few mm). The printer camera then
showed the PEI sheet had slid about 5 mm toward the front during back X 148's tries: the gear was holding the sheet
better than its magnets. Parked with 6 gears on the plate, and stopped the campaign for a person to reseat the sheet.
Touches on bare plate found it 5–7 mm below the model all over; the "3 mm high" readings from leg 1 were gear tops.
Details and frames: `campaign/STATE.md` and `campaign/pinion/batch/frames/` on branch `claude/issue-139-20270102-1341`.

## Files on mpzy, session by session

**Print removal files on mpzy (issue 119, 2026-12-29).** Leg 1 of the print-removal lab campaign
copied `PiPER Sandbox Scripts/Print Removal/` (its scripts and `parts_plate.json`) and
`Arm Control/Up_and_Down.py` and `fake_piper.py` to `~/print_removal/` on mpzy, keeping the repo's
folder names, to test the stop signal against a simulated arm. Nothing else changed, and the
test's files in `/dev/shm` and `/tmp` were removed. Delete `~/print_removal/` to undo it.
Leg 2 (2026-12-29 and 30) ran the arm from there twice. The logs and traces are
`~/print_removal/run_20261229T213919Z.log`, `run_20261229T232842Z.log` and their `trace_*.json`,
plus `~/arm_power_runs/20261229-213926.170Z.log` and `20261229-232850.553Z.log`. It replaced
`Print Removal/pr_settings.py` with the 19.6 mm correction; the leg-1 copy is
`pr_settings.py.bak-leg2-first-try`. At the end it copied over the post-leg-2 `remove_parts.py`,
`pr_settings.py` and `pr_arm.py` (commit 4612eb5: the measured closed reading, the squeeze check,
the regrip gate), whose `--go` refuses to run until the planner's sleeve model is replaced
(`SLEEVE_MODEL_CHECKED` in `pr_settings.py`). Its temporary files in `/tmp` and `/dev/shm`, and a stale `/tmp/picam-pause-0`
from its camera stills, were removed. Nothing else on mpzy changed.
On 2026-12-30 the by-eye session (issue 119) copied `jog.py` and the new `pr_kin.py` and
`pr_settings.py` (the real sleeves as boxes, `SLEEVE_MODEL_CHECKED` set) into
`~/print_removal/Print Removal/`. The copies they replaced are `pr_kin.py.bak-20261230` and
`pr_settings.py.bak-20261230`. Its stop test left `/tmp/jog_sim_test.log`, since removed. It then ran
the arm from there twice: `jog_run_20261230.log` (stopped at the first move, J6 −52.01) and
`jog_run_20261230b.log` (the removal), with their `trace_jog_20261230*.json`, in
`~/print_removal/`, and `~/arm_power_runs/20261230-031530.141Z.log` and `20261230-031725.217Z.log`.
The copies of `jog.py` and `pr_kin.py` it ran carry the J6 tolerance fix (commit 47750e8).
Its files in `/dev/shm` were removed afterwards.
The clips session the same night (issue 119, 04:11–04:53 UTC) copied a new `jog.py` (target clip,
`push`, the housing on the table as a keep-out), `jogcmd.py` and `pr_arm.py` there; the copies
they replaced are `jog.py.bak-20261230-housing` and `pr_arm.py.bak-20261230-housing`. Its run is
`jog_run_20261230c.log` and `trace_jog_20261230c.json` in `~/print_removal/`, and
`~/arm_power_runs/20261230-042227.335Z.log`. Its `/tmp` and `/dev/shm` files were removed, apart from the
heartbeat file `/dev/shm/print_removal_heartbeat.json`.
The second clips session (issue 119, jss265, from 06:42 UTC on 2026-12-30) copied a new `jog.py`
(`target both`, 10 mm pushes, 0.7 A allowance) and `pr_arm.py` (a median baseline for pushes)
there; the copies they replaced are `jog.py.bak-20261230-clips2` and `pr_arm.py.bak-20261230-clips2`
(and `jogcmd.py.bak-20261230-clips2`, identical to the repo's). It added `/tmp/mpzy_still.py` (saves one
frameshare still) and `/tmp/capture.py`, a front-camera time-lapse (1280×720 every 2 s, 06:58–09:28 UTC).
The time-lapse is still in `~/print_removal/capture_20261230/` (4,500 frames, 462 MB). Delete it to undo.
Its run is `jog_run_20261230d.log` in `~/print_removal/`, and `~/arm_power_runs/20261230-065919.713Z.log`
(no trace file). After the park at 10:42 UTC it removed its `/tmp` and `/dev/shm` files, apart from the
heartbeat file. `/tmp/still_pr.jpg`, from 2026-12-29 18:08 UTC, isn't its file and was left alone.
The third clips session (issue 119, sgbaird, 16:35–17:41 UTC on 2026-12-30) copied a new `jog.py`
(`touch`, `plateat`, `sweep`, resuming by itself after a short GitHub outage) and `pr_kin.py` (`tip_floor`)
there. The copies they replaced are `jog.py.bak-20261230-clips3` and `pr_kin.py.bak-20261230-clips3`. `jog.py` was
re-copied three times that session as the contact rule was tuned; the last copy matches the branch's
(sha256 `20b098b46568…`). Its stop test ran a simulated arm from there (`/tmp/jog_sim_c3.log`, since removed).
Its runs are `jog_run_20261230e.log` to `jog_run_20261230i.log` (`f` is a start that was refused) and
`trace_jog_20261230{e,g,h,i}.json` in `~/print_removal/`, and `~/arm_power_runs/20261230-163506.899Z.log`,
`…164612.475Z`, `…165646.448Z`, `…170252.349Z` and `…171048.444Z`. It parked at 17:40:54 UTC with the relay off
and `can0` down, then removed its `/tmp` and `/dev/shm` files apart from the heartbeat file.
The fourth clips session (issue 119, sgbaird, 18:14–21:19 UTC on 2026-12-30) copied a new `jog.py` (the housing as a
carried tool, `target housing`, `housing x y yaw`), `pr_kin.py` (`carried_table_floor`) and `jogcmd.py` there. The
copies they replaced are `jog.py.bak-20261230-clips4` and `pr_kin.py.bak-20261230-clips4`; the old `jogcmd.py` was the
repo's copy at commit 052b901. The copies on mpzy match the branch's (`jog.py` sha256 `017d0b289145…`). Its stop test ran a
simulated arm from there (`/tmp/jog_stoptest.log`, since removed). It read the A1 mini's camera and status through an
SSH `-L` tunnel via mpzy, which installed nothing. Its run is `jog_run_20261230j.log` and `trace_jog_20261230j.json` in
`~/print_removal/`, and `~/arm_power_runs/20261230-203845.889Z.log`. It parked at 21:17:57 UTC with the relay off and
`can0` down. It removed its `/tmp` stills and its `/dev/shm` command and status files, apart from the heartbeat file.
As Sterling asked, it touched `/tmp/picam-hold-broadcast` on mpzy and eufi.
The strip session (issue 119, sgbaird, 23:32–23:55 UTC on 2026-12-30) changed no scripts on mpzy. It touched
`/tmp/picam-hold-broadcast` on mpzy and eufi, ran `jog.py` (log `jog_run_20261230k.log`, `trace_jog_20261230k.json`,
`~/arm_power_runs/20261230-233815.947Z.log`), read the A1 mini through the same SSH `-L` tunnel, and parked at
23:50:24 UTC with the relay off and `can0` down. It removed its `/tmp` stills and `/dev/shm` command and status files,
apart from the heartbeat file.
Campaign 133's leg 1 (issue 133, sgbaird, 17:03–21:45 UTC on 2026-12-31) changed no scripts on mpzy. It touched
`/tmp/picam-hold-broadcast` on mpzy and eufi, read the A1 mini through the same SSH `-L` tunnel, and ran `jog.py` twice:
`jog_run_20261231a.log` and `jog_run_20261231b.log`, with `trace_jog_20261231a.json` and `trace_jog_20261231b.json`,
in `~/print_removal/`, plus their `~/arm_power_runs/` logs. It parked at 18:06:53 and 19:45:21 UTC, both times with
the relay off and `can0` down.
Campaign 133's leg 2 (issue 133, sgbaird, 21:35 UTC on 2026-12-31 to 02:05 UTC on 2027-01-01) changed no scripts on
mpzy. It touched `/tmp/picam-hold-broadcast` on mpzy and eufi, read the A1 mini through the same SSH `-L` tunnel, and
ran `jog.py` four times in `~/print_removal/`: `jog_run_20261231c.log` (refused, heartbeat 2.1 s old), `…c2.log` (the
scraper tipped over while the sleeves closed on it), `…d.log` (the scraper swept off the plate) and `…e.log` (pinion 2
swept off), with `trace_jog_20261231{c2,d,e}.json` and their `~/arm_power_runs/` logs. It parked at 22:53:27,
23:24:44 and 01:58:44 UTC, each time with the relay off and `can0` down, then removed its `/dev/shm` command and status files, apart from the heartbeat file.
Campaign 136's leg 1 (PR 136, sgbaird, from 04:36 UTC on 2027-01-01) changed no scripts on mpzy. It touched
`/tmp/picam-hold-broadcast` on mpzy and eufi hourly, read the A1 mini through the same SSH `-L` tunnel, and ran `jog.py`
twice in `~/print_removal/`. `jog_run_20270101a.log` (motion 1, sleeves over the old line) parked at 06:13:58 with the
relay off and `can0` down. `jog_run_20270101b.log` (motion 2, from 07:12:06) held the new bar scraper, took the
line off, set the scraper down standing, then knocked it over with `ready` and was halted at READY by Sterling's 👎
at 08:20:49. Traces are `trace_jog_20270101{a,b}.json`. Motion 3 got no 👍. The park run (PR 136, from 19:30 UTC) changed no files on mpzy: it touched the hold
files, sent `status`, `release` and `park` to the same `jog.py`, and it parked at 19:34:00 with the relay off at 19:34:27 and
`can0` down. `campaign_watch.py` ran on the runner on motion 4 (8289167002) from 19:33:15 to 19:34:39.
Campaign 138's leg 1 (PR 138, sgbaird, 02:45–08:00 UTC on 2027-01-02, unattended) changed no scripts on mpzy. It
touched `/tmp/picam-hold-broadcast` on mpzy and eufi hourly, read the A1 mini through the same SSH `-L` tunnel, and ran
`jog.py` twice in `~/print_removal/`: `jog_run_20270102a.log` (plate 1's 4 pinions swept off, parked 05:12:34) and
`jog_run_20270102b.log` (plate 2's front row of 4 swept off, parked 07:38:46), with `trace_jog_20270102{a,b}.json` and
their `~/arm_power_runs/` logs. Both times the relay went off and `can0` went down. `campaign_watch.py` ran on the
runner on motion comment 8298393148 from 04:03.
Campaign 139's leg 1 (issue 139, sgbaird, 09:01–14:16 UTC on 2027-01-02, unattended) changed no scripts on mpzy. It
touched `/tmp/picam-hold-broadcast` on mpzy and eufi hourly, read the A1 mini through the same SSH `-L` tunnel, and ran
`jog.py` twice in `~/print_removal/`: `jog_run_20270102c.log` (plate 2's back row swept off, parked 10:10:46) and
`jog_run_20270102d.log` (7 of plate 3's 8 swept off, parked 13:35:55), with `trace_jog_20270102{c,d}.json` and their
`~/arm_power_runs/` logs. Both times the relay went off and `can0` went down. `campaign_watch.py` ran on the runner on
motion comment 8303390114 from 09:08 to 13:36.
Campaign 139's leg 2 (issue 139, 13:41–17:30 UTC on 2027-01-02, unattended) changed no scripts on mpzy (sha256 matched
main; `arm_power.py` differs only in CRLF line endings). It touched the hold files, used the same tunnel, and ran `jog.py`
three times: `jog_run_20270102e_refused.log` (J2's firmware-limit read empty, nothing moved), `jog_run_20270102e.log`
(plate 3's last gear, parked 14:09:44) and `jog_run_20270102f.log` with `trace_jog_20270102f.json` (plate 4, parked
17:17:16). Relay off and `can0` down each time. `campaign_watch.py` ran on motion comment 8308188327 from 13:46.
