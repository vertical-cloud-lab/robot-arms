# 2026-12-10, cycles until failure: the first loop (9 legs, stopped by Clayton)

Clayton Blodgett asked for a new, independent test on
[PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83) (23:34 UTC): move the auger back
and forth between the clips and the box, rising and waiting 1 s after every release, as fast as
possible at the usual speeds, until someone comments on the PR. Record video, and don't analyse or
grade anything between legs. He was at the table and the E-stop.

`cycle_test.py` ran it on mpzy by itself; `cycle_watch.py`, on the @claude run, watched the PR.
**Nothing here is graded.** The rows are what the arm and its gripper reported. Grading, if wanted,
comes later from the video.

| Time (UTC) | What |
|---|---|
| 23:54:01 | Relay on. `arm_power.py run -- cycle_test.py --go --yes --video --wait-go 900 --heartbeat-s 300 --max-hours 4.5` |
| 23:54:07 | The one still before the test: the auger in the clips (tags 40 and 41 hidden), the box empty, the clamp and box where they were for the box → clips run. The plan passed ([`images/plan_2354utc.jpg`](images/plan_2354utc.jpg)). |
| 23:55:47 | Go. |
| 23:55:49 | Video started. |
| 23:55:59 | Leg 1 (clips → box). |
| 00:01:19.8 | Leg 9 (clips → box) started. |
| 00:01:24 | Clayton: "stop it now". |
| 00:01:28 | The stop file reached mpzy. Leg 9 carried on to its end, as the loop is built to. |
| 00:01:56 | Leg 9 let go over the box. |
| 00:02:00 | Finishing: to READY, then parked. |
| 00:02:25 | Video stopped. |
| 00:02:30 | Relay off, `can0` down. |

## What ran

- **9 legs:** 5 clips → box, 4 box → clips, so 4 full round trips plus one leg out. No spike, stall or
  fault stopped any of them, and every move's currents are in [`moves.csv`](moves.csv).
- **Leg times, after the first:** clips → box 38.7–39.4 s, box → clips 36.0 s. A round trip
  took 76.7 s with the two 1 s waits, so about 47 round trips an hour.
- **Between legs:** after letting go, the arm rose for 2.2 s (clips) or 2.8 s (box), waited 1 s,
  and started the next leg 3.2 or 3.8 s after the release. The fingers were back down at the
  auger about 9 s after letting go of it in the clips, and about 12 s in the box (from the move
  times in the log): the last 70 mm down is at the approach speed (20 mm/s).
- **The slowest parts** are the pull out of the clips (70 mm at 8 mm/s, 13.7 s), the push into
  them (39 mm, 7.6 s) and the two slow 70 mm descents (5.5 s each). Shorter distances
  (`PULL_MM`, `APPROACH_MM`) would save time without changing any speed.

## The video

On mpzy, not in the repo:
`~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/cycles/20261210-235407Z/video/20261210T235549Z.ts`.
It's 6 min 35 s, 1920 × 1080 at 15 fps, H.264 in MPEG-TS, 155 MB, and starts at about 23:55:49 UTC.
Add the start times in [`cycles.csv`](cycles.csv) (UTC) to line a leg up with the video. It wasn't
blurred (the livestream blurs faces, this recording doesn't), so check for people before
publishing it.

## Files

- [`cycles.csv`](cycles.csv): one row per leg, with its start, release and end times and the
  gripper's readings. `grip_closed_mm` is where the fingers stopped when they closed on the auger.
  On nothing they shut at 36.2 mm.
- [`moves.csv`](moves.csv): each move's highest current and biggest jump, per joint.
- [`traces/`](traces/): every reading of every move, about 50 a second.
- [`logs/run_log.txt`](logs/run_log.txt): `arm_power.py run`'s output.
