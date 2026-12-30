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

## Leg 2 of 3 (2026-12-29 20:57 UTC to 2026-12-30 00:32 UTC): two tries, the housing still on the plate

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/52576366031). Motion comments:
[8200061867](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8200061867) (try 1, Sterling's 👍 21:37:34) and
[8202969286](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8202969286) (try 2, corrected plan, 👍 23:26:46). The
"Print removal" README's "What leg 2 learned" has the details. Frames and measurements are in
`campaign/leg2/`.

- **Try 1** (run `20261229T213919Z`): gates 1–2 fine, then held at gate 3 (the hover) while I
  measured, and a comment in the thread (jss265, 21:48:58, about the purge line) latched the stop.
  It held with the motors on until Sterling's "keep going" (22:06), then parked (22:15–22:16).
  Relay off 22:16:47. **The gripper had reached the hover 15.6 ± 2 mm toward plate −X of plan**:
  the arm's own error ([measurement](https://github.com/vertical-cloud-lab/robot-arms/blob/e1c325f/campaign/leg2/20261229T2235Z_gate3_alignment.md)).
- **Corrected plan**: `ARM_CORRECTION_PLATE_MM = (19.6, 0)` (commit 341d0ae), new simulation
  ([YouTube](https://www.youtube.com/watch?v=IKjciK-L9cs)), new 👍.
- **Try 2** (run `20261229T232842Z`, 23:28–23:52): the hover measured 6.5 mm toward +X, a −2.5 mm
  shift at the gate, down in front, 96 mm along the wall without touching it, then the grip at
  23:43. The sleeves closed to their target, a reading of 52.3, with no squeeze (−0.05 N m of 1.5).
  I parked by hand at 23:49 (the sleeves opened first, then it backed out the way it came). Motors
  off 23:51:46, **relay off 23:52:17**, `can0` down.
- **The housing turned about 9–10° during that close and is loose now** (Sterling saw it on the
  stream; [stills with the arm parked](https://github.com/vertical-cloud-lab/robot-arms/blob/e533253/campaign/leg2/frames/0001Z_housing_turned_front_still.jpg)).
  I said it hadn't moved; that was wrong. Why it happened: the planner's sleeves and closed reading
  are wrong (below), so the real 48.4 mm sleeves' corners reached the wall about where the target
  stopped them, and pushed the loose housing round.
- **No second try this leg.** Sterling asked for one (23:55, 23:57) with changes that need a new plan
  for the turned housing and the real sleeve shape. That's about three hours with its checks,
  simulation, 👍 and run; the leg had under two left ([reply](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8204330418)).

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

- **22:06 UTC: keep going after a stop** once he's replied ("if you are [watching] then keep going").
- **23:55 and 23:57 UTC, for the second try** ([1](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8203987502),
  [2](https://github.com/vertical-cloud-lab/robot-arms/issues/119#issuecomment-8204019825)):
  measure where the housing is and treat it as loose; use the attachments' real shape in the plan
  and the simulation (they stay on); close until the gripper reads a real squeeze, within the same
  force limit; **don't reset after a near miss**: open, re-measure, correct within 10 mm / 5°, grip
  again, as the same try, and back out and park only for a stop, a snag, or something that can't be
  corrected that way (say so in the motion comment so the 👍 covers it); be quicker between steps (a
  GIF is enough, no YouTube render; short notes); write down what was learned in the README; check
  the closed reading; ordinary comments no longer stop the arm (done: only stop or wait requests do).
  It still needs its own simulation and a 👍 on a new motion comment.

## Hardware as left at the end of leg 2 (checked 00:12 UTC on 2026-12-30)

- The arm: parked on its rest, all motors disabled, **relay off** (23:52:17 UTC), `can0` down, no
  arm process running.
- The A1 mini: `FINISH`/idle, bed 21.6 °C (target 0), nozzle 21.8 °C. On the plate: the housing,
  **loose and turned about 9–10°**, and both clips (unmoved), plus the purge line.
- Cameras: both streams up. 76zj off.
- **Changed on mpzy in leg 2:** `~/print_removal/Print Removal/pr_settings.py` (the 19.6 mm
  correction, 22:40; the leg-1 copy is `pr_settings.py.bak-leg2-first-try`), then the post-leg-2
  scripts with the `--go` guard (see CLAUDE.md). New logs: `~/print_removal/run_20261229T213919Z.log`,
  `run_20261229T232842Z.log`, their `trace_*.json`, and `~/arm_power_runs/20261229-213926.170Z.log`
  and `20261229-232850.553Z.log`. Temporary files in `/tmp` and `/dev/shm` were removed.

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

## What went wrong in leg 2

- A comment that didn't ask to stop latched the stop (try 1). The watcher now stops only for a stop
  or wait request.
- The planner's sleeves are wrong: 28 × 8 mm blocks, flat at the bottom, where the real ones are
  48.4 mm wide and 22–33.5 mm deep, with a 25.2 mm bore and only two 2 mm strips that can hold a flat
  wall. The closed reading was 45.6 where it's about 35. So every clearance and grip width it worked
  out was off. `--go` now refuses to run until the model is replaced (`SLEEVE_MODEL_CHECKED`).
- The grip check only caught a close past the part, so a close to the target with no squeeze passed
  as a grip. It now needs a squeeze (the gripper's effort at least 40 % of what it was given).
- I said the housing hadn't moved after the grip from a still in which a sleeve hid it. Compare a
  still with the arm parked against the empty scene before saying so.
- A shift at the gate that fails the J5 limit ended the program with a traceback (found by the
  test, not on the arm). It's refused now.
- `remove_parts.py` has no parser in the trials database, so tonight's two sessions
  (`s-20261229T213926Z`, `s-20261229T232850Z`) are there as task "other" with no attempts. Give it
  a parser in `trials_db/sources/arm_power.py`, or log through `trials_db.log.Session`.
- The first watcher was killed by the harness's 30-minute default for background commands (no
  effect: the arm was already halted). Give it the 2 h limit.

## From the sleeve simulation on PR 77 (cancelled before it could confirm them)

[PR 77, comment 8204036715](https://github.com/vertical-cloud-lab/robot-arms/pull/77#issuecomment-8204036715),
as Sterling passed them on (00:13 UTC):
- By the CAD, each sleeve is **48.4 mm wide and 22 mm thick**; `pr_settings.py` has 28 and 8, so
  the clearances worked out so far are wrong too.
- A flat wall touches only two 2 mm strips on each sleeve: 1–3 mm and 31–33 mm above the tip.
- The sleeves probably meet at a reading of about 32.5–34.7 mm, not 45.6, so 52.3 was a gap of
  about 18–20 mm.
- The closing line was about 21° off the wall's normal, so the corners probably pushed the
  housing round.
This leg's own check of the CAD and the logs agrees (README, "What leg 2 learned").

## What works and what doesn't (end of leg 2)

- **Works, on the arm:** the gates, the stop signal and its hold, backing out and parking; the
  gripper measurement from a full-resolution still; down in front and along the wall without
  touching; a shift at the gate.
- **Works, simulated arm only (commit 4612eb5):** the squeeze check, the regrip gate (after a miss:
  open where it is, then grip again or shift, as the same try), refusing a shift that fails the
  plan, the watcher stopping only on stop or wait requests (18 tests).
- **Doesn't work yet:** the planner's sleeve model (wrong size and shape, `FINGERTIP_MM` in doubt),
  so `--go` refuses to run; no plan for the turned, loose housing; no 5° turn at the regrip gate;
  no trials-database parser for `remove_parts.py`.

## Next: a regular session for the housing's second try (Sterling, 00:13 UTC)

The campaign ends here (`stop`): leg 3 only prints, and the plate isn't empty. The next try is a
regular session, not another campaign leg. It needs:
1. The real sleeves in `pr_kin.py`, `pr_settings.py` and `render_sim.py` (the README has the
   shape), `FINGERTIP_MM` settled (CAD 152.1 mm vs 162; gate 5's still fits 152.1 better), then
   `SLEEVE_MODEL_CHECKED = True`.
2. A close on nothing at READY with the removal's effort, to confirm the closed reading (~35) and
   what a squeeze reads.
3. The housing's pose measured again (loose, turned 9–10°; ±1 mm across the wall, ±10 mm along
   it from `campaign/tools/fit_moved.py`), and a plan for it: slide and grasp along the turned
   wall, the set-down spot moved if the carry fails J5, the sleeves' corners off the bosses.
4. Sterling's "don't reset": the regrip gate is in the script (after a miss the sleeves open where
   they are, and the grip gate takes `go N`, `go N shift dx dy` or `park`; the same try, up to 3
   times), tested on the simulated arm only. A turn of up to 5° isn't in it yet (J6 is 2° from its
   stop, so only one way).
5. The plan checks and a GIF, ONE motion comment saying all that and how comments work now, the 👍,
   then the run as in leg 2.
