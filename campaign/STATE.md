# Lab campaign: print removal (issue 119)

Branch `claude/lab-campaign-print-removal`, from main. Motion `attended`, with Sterling's one-time exception:
nobody at the E-stop, Sterling watches on YouTube, and a thumbs-down on the motion comment stops
everything (the goal text is in the campaign run's settings).

## Leg 1 of 3 (2026-12-29, 17:37–22:30 UTC, no arm motion): done

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/52576366031). Progress comment:
[119#issuecomment-8194275913](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8194275913).
Simulation post: VIDEO_POST.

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
  Closest planned approaches: the clips 17 mm, the plate 18 (the carried housing), the table 19,
  the base 20, the toolhead 30, the gantry 35, the screen 43, the Z column 79, the AMS 112.
  A hover correction of 10 mm toward the toolhead would come 19.x mm from its box, under the
  20 mm margin, so the script refuses that one shift and waits to park.
- **Stop signal.** Built and tested. 15 tests pass on the runner against a stand-in GitHub. On mpzy,
  real GitHub against a simulated arm (`tests/mpzy_stop_test_2026-12-29.json`):
  - 👎: halted 0.6, 1.7 and 1.2 s after it was added.
  - Watcher killed: 0.25 s. Connection cut: 0.27 s.
  - Connection hung open: halted when the heartbeat reached 5.0 s old.
- **Simulation.** The whole job ran on the simulated arm with the exact script, poses and speeds:
  about 5 minutes of motion, every move passing its checks. Video VIDEO_YT, GIF in the post. The
  render's front view lines up with the real camera still (`align_front.jpg` in the post).

## Hardware as left at the end of leg 1

- The arm was not powered or moved: parked on its rest, relay off, `can0` down (checked 19:41 UTC).
- The A1 mini: idle since the housing print finished, bed parked forward, parts on the plate.
- Cameras: both streams up. 76zj off.
- **Changed on mpzy:** `~/print_removal/` (the folder's scripts plus `Arm Control/Up_and_Down.py`
  and `fake_piper.py`), copied 19:32 UTC for the stop test. The test's files in `/dev/shm` and
  `/tmp` were removed. Nothing else on mpzy or eufi changed. Delete `~/print_removal/` to undo it.

## What went wrong in leg 1 (all before any motion, all fixed)

- The first move jumped back to READY. `follow()` now refuses any path that starts more than 1°
  from the arm.
- After a snag, "park" would have gone straight to READY through the part. It now backs out the
  way it came first.
- A fixed 3 A ceiling would have tripped on the arm's own weight this far out. It's now 1 A over
  what each joint draws just before a gripping move.
- The simulated arm's J5 current stepped at 23°, which faked a spike. Fixed in the script's
  simulated arm.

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
   (check the current video IDs), the plan in a few lines, and "thumbs-up = I have seen the
   simulation and am watching, go; thumbs-down = stop everything". Tag sgbaird.
   Start `campaign_watch.py` on that comment (README).
5. Wait up to 2 h for Sterling's 👍 on it. No 👍 means stop the leg without powering the arm. If the
   script, poses or speeds change, re-simulate, re-post and wait for a new 👍. (The ≤ 10 mm hover
   correction is part of the posted plan.)
6. Run it through `arm_power.py run -- … remove_parts.py --go` (README) and step through the gates.
   At each one, look at fresh frames from both cameras, update the motion comment, then write
   `go N`. Halt for a person or anything unexpected in view, a camera dropping, the plate or printer
   shifting, or a current jump.
7. Park, power off, `bash trials_db/refresh.sh`, update this file.

**Leg 3 won't print.** It needs every part off and an empty plate on a fresh frame, and the clips stay
on. So check the plate after leg 2 and stop without printing unless the plate is empty.
