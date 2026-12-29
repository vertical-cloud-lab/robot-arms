# Lab campaign: print removal (issue 119)

Branch `claude/lab-campaign-print-removal`, from main. Motion `attended`, with Sterling's one-time exception:
nobody at the E-stop, Sterling watches on YouTube, and a thumbs-down on the motion comment stops
everything (the goal text is in the campaign run's settings).

## Leg 1 of 3 (2026-12-29, 17:37–21:05 UTC, no arm motion): done

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/52576366031). Progress comment:
[119#issuecomment-8194275913](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8194275913).
Simulation post (tags Sterling; video, GIF, plan, correction limits, forces, clearances, stop conditions):
[119#issuecomment-8199601310](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8199601310).

- **Checks.** No other run was using or changing mpzy or eufi. PR #95's and PR #115's runs finished at
  18:07, and I left both Pis alone until then. PR #41's run was going from 18:10 (wrist Pi power,
  planning only, no Pi sessions seen). The parts were still on the plate at 18:08 (front camera, full
  resolution): the housing standing, both clips flat. mpzy and both cameras up, 76zj off.
- **Grasp.** Worked out from the parts' measured positions (front camera; plate top at z = 88 mm)
  and the bed parked fully forward. **Only the housing has a safe grasp. The clips stay on the
  plate.** `pr_settings.py` gives the reasons:
  - The clips lie end to end 9 mm apart. The only closing lines that get both sleeves low enough
    on a 10 mm clip put an 8 mm sleeve into that gap, opening onto the other clip.
  - With the other clip gone, the far sleeve would still meet only the top 0–2 mm, because the tool
    leans outward (J5 ≤ 69) and J6 must stay inside −52..38.
  - The housing is gripped across its 3 mm wall between its bosses, low down, 16° off square
    (J6 −50). The gripper comes in low and sideways along the wall.
- **Script.** `PiPER Sandbox Scripts/Print Removal/remove_parts.py`, with the README there as the
  runbook. It may go over the bed only, and the one limit it changes is J1 (to −55..70).
  Closest planned approaches: the housing itself 8 mm (the sleeves on the way in), the clips 13,
  the table 14, the plate 20 (the carried housing), the base 20, the toolhead 30, the gantry 35,
  the screen 44, the Z column 79, the AMS 112.
  The one correction it can make on its own is a shift of the grasp, at the gate before going
  down: up to 10 mm in total, any direction, never a turn (Sterling's 18:28 rule, below). The
  approach and grasp were re-planned and checked over that whole range, every 15° on rings of 5
  and 10 mm, every move from the approach to the return, and all pass
  (`tests/shift_range_2026-12-29.json`). The closest over the range: the toolhead 21.9 mm (margin 20),
  the gantry 34.4, the screen 40.9, the table 13.8, the housing itself 8.2, the clips 12.6.
- **Stop signal.** Built and tested. 15 tests pass on the runner against a stand-in GitHub. On mpzy,
  real GitHub against a simulated arm (`tests/mpzy_stop_test_2026-12-29.json`):
  - 👎: halted 0.6, 1.7 and 1.2 s after it was added.
  - Watcher killed: 0.25 s. Connection cut: 0.27 s.
  - Connection hung open: halted when the heartbeat reached 5.0 s old.
- **Simulation.** The whole job ran on the simulated arm with the exact script, poses and speeds:
  about 5 minutes of motion, every move passing its checks. Video
  https://www.youtube.com/watch?v=Q1Hue16FM5c (public, 2×, rendered at `ccb97a4`; later commits
  change only the recovery paths), GIF `media/print_removal_sim.gif`. The render's front view
  lines up with the real camera still (`media/align_front.jpg`).

## Leg 2 of 3 (2026-12-29, from 20:57 UTC): in progress

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/52576366031). Motion comment (the 👍/👎 one):
[119#issuecomment-8200061867](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8200061867),
posted 21:13:25 UTC. The 👍 window ends 23:13:25 UTC.

- Checked 21:03–21:12 UTC: no other run on mpzy or eufi (issue 127's run renders only); mpzy relay off,
  `can0` down, no arm lock, last powered on 12 Dec; both streams public and sending (front `xn5qd-0jQzI`,
  back `AuSQYSf7otc`); printer over LAN `FINISH`/idle, bed 21.8 °C, no HMS; the parts' planned outlines
  land on the real parts (nothing moved); nobody in view; mpzy's 9 files match the branch; `--plan` on
  mpzy: no problems, all 24 shifted grasps pass (341 s); the 15 stop-signal tests pass on the runner.
- If this leg dies mid-motion: the watcher dies with it, mpzy's heartbeat goes stale and the arm halts
  and HOLDS, motors on, wherever it is. A person must come to it. Don't power it off from a later run
  until it is parked (`arm_power.py check`).

## Sterling's rules from the thread (they hold for every later leg)

- **17:49 UTC: simulate first.** Use the Pis only to measure the printer and bed, check the
  cameras and test the 👎 through mpzy. Done that way.
- **18:18 and 18:28 UTC: be iterative, within limits.** Move closer in small steps, look at fresh
  frames from both cameras after each, decide the next move and note it in the progress comment.
  You may correct the path **without asking by up to 10 mm and 5° in total** from the approved
  path. Check that whole range in the simulation, use a smaller limit wherever 10 mm or 5° could
  touch the printer, and show the limits with the simulation. **Anything bigger, or a different
  grasp, needs a new simulation and a new 👍.** Nothing else changes: speed, force, wrist-cable and
  keep-out limits, two tries per part, the stop signal. The script's shift at the gate is that
  correction (≤ 10 mm in total, no turn, swept over the whole range: all pass).
- **19:12 UTC: one clip first**, with motion allowed in leg 1 for that clip after a 👍 on its own
  comment; then use what it taught (offsets, grip, force) for the other clip and the housing, each
  with its own simulation and 👍. **Not possible:** neither clip has a safe grasp. So the housing
  goes first, in leg 2, with its own motion comment and 👍; leg 1 didn't move the arm.

## Hardware as left at the end of leg 1

- The arm was not powered or moved: parked on its rest, relay off, `can0` down, no arm lock (checked 19:41 and 20:55 UTC).
- The A1 mini: idle since the housing print finished, bed parked forward, parts on the plate.
- Cameras: both streams up. 76zj off.
- **Changed on mpzy:** `~/print_removal/` (the folder's scripts plus `Arm Control/Up_and_Down.py`
  and `fake_piper.py`), copied 19:32 UTC for the stop test and refreshed to `6bfc58d` at 20:55 UTC
  (sha256 matches the branch). The test's files in `/dev/shm` and
  `/tmp` were removed. Nothing else on mpzy or eufi changed. Delete `~/print_removal/` to undo it.

## What went wrong in leg 1 (all before any motion, all fixed)

- The first move jumped back to READY. `follow()` now refuses any path that starts more than 1°
  from the arm.
- After a snag, "park" would have gone straight to READY through the part. It now backs out the
  way it came first.
- A fixed 3 A ceiling would have tripped on the arm's own weight this far out. It's now 1 A over
  what each joint draws just before a gripping move.
- The housing would have reached the table tilted 14.5°, its low corner 2 mm into the table,
  because the set-down check skipped the carried part. The tool now holds the grasp's pitch
  (within 1.4° of upright), and the set-down is measured at the pose it ends in.
- Sliding along the wall, a sleeve passed 4.7 mm from the housing's camera shelf, and nothing
  checked a part against its own approach. It now opens 58 mm, and the plan keeps the sleeves
  6 mm off the part on the way in (8 mm).
- The simulated arm's J5 current stepped at 23°, which faked a spike. Fixed in the script's
  simulated arm.
- The grasp shift at the gate would have crashed: its re-check called the plan's checks on a
  stand-in object. A gated run on the simulated arm (shift 3, −2 mm; down; park) found it. Fixed,
  and that run now backs out the way the arm really came, the shift included, and parks. After
  a shift the same step waits again under the next number (`go 3 shift …`, then `go 4`).
- The shift was capped per axis (±10 mm, so up to 14 mm on a diagonal). It's now 10 mm in total,
  measured from the planned grasp, as Sterling's rule says.

## Next: leg 2 (slow, careful motion; the housing only)

1. Re-mint the token. Check that no other run is using mpzy or eufi. Re-check the hardware
   yourself: relay off, `can0` down, both streams up.
2. Read the A1 mini's state over LAN from mpzy: bed under 30 °C, idle, nothing queued, the plate
   seated. Get fresh frames from both cameras straight from the Pis: nobody in view, and the parts
   where they were (compare with the 18:08 still; if the housing has moved, re-measure).
3. Copy `PiPER Sandbox Scripts/Print Removal/` and the two `Arm Control` files to `~/print_removal/`
   on mpzy, then check `sha256sum` against the branch. Run `python3 remove_parts.py --plan` there:
   no problems.
4. Post ONE motion comment: the simulation video and GIF from leg 1's post, both live-stream links
   (at 20:17 UTC: front https://www.youtube.com/watch?v=xn5qd-0jQzI, back
   https://www.youtube.com/watch?v=AuSQYSf7otc; check `video_id` in `~/picam-stream/broadcast.json`
   again, reading only that field), the plan in a few lines, and "thumbs-up = I have seen the
   simulation and am watching, go; thumbs-down = stop everything". Tag sgbaird.
   Start `campaign_watch.py` on that comment (README).
5. Wait up to 2 h for Sterling's 👍 on it. No 👍 means stop the leg without powering the arm. If the
   script, poses or speeds change, re-simulate, re-post and wait for a new 👍. (The shift of up
   to 10 mm in total at the gate is part of the posted plan; anything bigger is not.)
6. Run it through `arm_power.py run -- … remove_parts.py --go` (README) and step through the gates.
   At each one, look at fresh frames from both cameras, update the motion comment, then write
   `go N`. Halt for a person or anything unexpected in view, a camera dropping, the plate or printer
   shifting, or a current jump.
7. Park, power off, `bash trials_db/refresh.sh`, update this file.

**Leg 3 won't print.** It needs every part off and an empty plate on a fresh frame, and the clips stay
on. So check the plate after leg 2 and stop without printing unless the plate is empty.
