# 2026-12-10, back to the clips: the auger picked up out of the box and pushed into the clips

Clayton Blodgett asked for a run that picks the auger up out of the box and puts it in the clips,
with two corrections from runs 6 and 7 ([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)):
the grip was a little too close to the thread, and over both the auger and the box the gripper
was about 1 cm off-centre toward the E-stop edge of the table. Chris Policky and Clayton put the
auger in the box by hand and were at the table and the E-stop. **Grade A, 74 s**: out of the
box and snapped into the clips, gear between them.

| Time (UTC) | What |
|---|---|
| 22:58 | A still from mpzy: the auger in the clips, the box empty. |
| 23:16–23:22 | Chris, Clayton: the auger moved into the box, ready. |
| 23:24 | A still and the plan check ([`images/plan_2324utc.jpg`](images/plan_2324utc.jpg)): tag 41 showing (clips empty), the box at (169.5, 221.6) mm, turned 109.7°. Pick in the box: TCP (144, 263, 28.5) mm, J1 61.4°, J5 52.6°, J6 16.0°. Push in at the clips: J1 43.3°, J6 20.0°. |
| 23:25:23 | Relay on. `arm_power.py run -- auger_test.py --spot 1 --runs 1 --go --yes --from-box --results results/back-to-clips` |
| 23:27:24 | Parked, relay off, `can0` down. |

![Seated by hand at 22:58, and pushed in by the arm at 23:27](images/clips_by_hand_vs_arm.jpg)

The full stills: [before](images/spot1_run01_before.jpg) (the auger in the box), [after](images/spot1_run01_after.jpg).

## What changed for it ([`cdefd83`](https://github.com/vertical-cloud-lab/robot-arms/commit/cdefd83))

- `auger_test.py --from-box`: only the return. `--back-to-clips` does the round trip (clips →
  box, `BOX_PAUSE_S` = 1 s, then back), for the loop jss265 described; it hasn't run on the arm.
- **The pick in the box:** by the white part, with the TCP where the tube's axis would be if it lay
  level on the ledges (28.5 mm above the table, fingertips ~6.5 mm). Tag 49's end of the box is cut
  down, so the white end lies low and tilted; the closing sleeves lift it level.
  `AUGER_IN_BOX_MM` = 3 is where its middle lies along the box (from run 7's after still).
- **The push into the clips** is the pull backwards. At 50 mm/s, with the spike check, down to 38 mm
  above the clips; then 8 mm/s with no spike check (contact expected) to exactly where the pick
  closes on the tube. The stall check stays.
- **Clayton's corrections:** `GRASP_OFFSET_MM` −55 → −45 (10 mm further from the thread), and
  `REACH_SHIFT_MM` = −10: every grasp and release moves 10 mm across the auger or the box,
  toward the arm. A still at 22:58 with the camera's estimate of the tube drawn on it put the
  white tube's real centre line ~5 mm toward the arm from the estimate, so part of the 1 cm is
  the camera's and part the arm's.
- **A gate:** the clamp's own tags (40, 41) show only when the clips are empty, so `--from-box`
  refuses if they're hidden, and a normal run refuses if they show.

## The run

- **In the box:** closed at 35.7 mm (34.7 mm shut on nothing; 36.4 on the tube in the clips in
  run 7). The currents stayed level on the way down, so the fingertips didn't touch the box.
- **The push:** contact began at about 76 mm (the TCP's height), where J4, J5 and J6 started to
  pull. The tube snapped through the clips' arms at about 52 mm: J2 jumped 1.4 A, and J5 went back
  to 0. It ended at 47.8 mm against the 48 mm target. Peaks: J2 2.4 A, J4 0.7, J5 1.0, J6 0.8.
  That's much less than the pull out (run 7: J2 2.9, J4 1.9, J5 3.4).
- **Every other move** jumped at most 0.4 A against the 1 A spike check.
- **In the clips** the auger sits about 10–15 mm further toward the white end than it did seated by
  hand at 22:58 (the gear nearer the near clip). That's where it was picked up in the box, plus
  the arm: set `AUGER_IN_BOX_MM` (or move the grasp) to centre it.

![Currents through the run](currents.png)

Files: [`traces/spot1_run01.csv`](traces/spot1_run01.csv) (every reading),
[`logs/run_log.txt`](logs/run_log.txt) (`arm_power.py run`'s output), [`results.csv`](results.csv),
[`currents.csv`](currents.csv).
