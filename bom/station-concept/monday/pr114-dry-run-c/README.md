# Version C through PR #114's own dry run (#94)

PR #114's `clip_step.py --dry-run` drives a simulated arm and clip cell (`sim_clip.py`) with the code that drives the
real arm. This runs version C's settings through it:
- the turned-tab deck's spots;
- `WALL_BASE_MM = 4`;
- `EASE_MM = -22`;
- `CLIP_TAB_MM = (16, 6, 12)`;
- and, from step `7_…` on, `SLOW_LAST_MM = 5` (step `10_…` also has the auger holder's box).

[`../README.md`](../README.md) explains each one. Nothing here touched an arm.

| Step | Result |
|---|---|
| [`plan`](1_plan_before_teaching.txt), before teaching | Both places can be reached pointing straight down. J5 is 53.7° at the rack and 66.6° at the wall, and 68.7° and 68.1° at the travel height. `NO PLAN` until the poses are taught. |
| [`teach`](2_teach.txt) ([its commands](teach_commands_c.txt)) | 48 moves. `clip_pick` and `clip_release` were saved where the simulated clip and wall are. J6 is −6.8° at the rack and −19.7° at the wall. The `ease` with `EASE_MM = -22` printed "eased from 40.70 to 40.70 mm": the fingers stayed shut on the fin. |
| [`plan`](3_plan_after_teaching.txt), after | plan OK, every path checked |
| [`repeat --times 3`](4_repeat.txt) | 0.000 mm each time |
| `run --until` [`above`](5_until_above.txt), [`grip`](5_until_grip.txt), [`release`](5_until_release.txt) | Each stopped after its step and went back to READY. |
| [`run --runs 2`](6_runs.txt) | Both pressed the full 15.70 mm with the fin still gripped at 40.70 mm, 52 s a run. `sim_clip.py` grades both C, "tipped". It has no held press, so a clip still in the fingers at the press counts as never let go. Grade C's real runs by eye. |
| [`plan`](7_plan_slow_last_5.txt) with `SLOW_LAST_MM = 5` | plan OK. J5 is now at most 68.7°, on the carry. With PR #114's 10 mm, the run's way down to the let-go first climbed to 91.1 mm, where J5 reached 68.86°, 0.14° under 69° ([why](../pr114-dry-run-a/README.md)). |
| [`run --until release`](8_until_release_slow_last_5.txt) and [`run`](9_run_slow_last_5.txt), with `SLOW_LAST_MM = 5` | The way down is now 2 mm down to the end of the fast part, then 5 mm slow. Before it was 3 mm *up*, then 10 mm slow ([`5_until_release.txt`](5_until_release.txt)). The run pressed the full 15.70 mm; graded C, "tipped", as before. |
| [`plan`](10_plan_with_auger_box.txt) with the auger holder added to PR #83's `KEEP_OUT_BOXES`, as `(255, 80, -10, 410, 390, 80)` | plan OK: on no path does any point PR #83 checks along the arm and gripper enter it. |
| [`run`](11_run_move_mm_s_20.txt) with `MOVE_MM_S = 20` as well (and the auger box), on a copy of the same poses | Pressed the full 15.70 mm, graded C as before. 82 s instead of 51 s ([run 7](9_run_slow_last_5.txt)): the moves at `MOVE_MM_S` (down to the clip, the carry, up from the wall, back to READY) each took twice as long. |
| [`run`](12_run_travel_87.txt) with `TRAVEL_Z_MM = 87` (`MOVE_MM_S` back to 40), the fallback if a taught spot trips the J5 check | plan OK, J5 at most 68.4° carried (68.7° at 88). Pressed the full 15.70 mm, 51 s, graded C as before. |

**What this checks that [`../pr114_check.py`](../pr114_check.py) doesn't:**
- every path of the plan through PR #114's checks: the carry, both descents, the press and the rise;
- its 5 mm clearances under the travel height;
- teaching;
- that a negative `EASE_MM` goes through every step without an error.

**What it can't check:** the simulated arm has no contact forces. The currents barely rise (0.03 A), so the 2 A
press stop is never tested.

The runs in `6_runs.txt` are numbered 4 and 5 because the `--until` runs count as 1–3; `8_…` and `9_…` are runs 6
and 7. The joint traces aren't
kept here (1.4 MB).

**To repeat it**, on a copy of PR #114's folder, never the one the arm uses:

    mkdir -p /tmp/pr114c && cp -r "<PR #114's checkout>/PiPER Sandbox Scripts" /tmp/pr114c/
    # in /tmp/pr114c/PiPER Sandbox Scripts/Doser Assembly/clip_settings.py: C's values (above)
    cd "/tmp/pr114c/PiPER Sandbox Scripts/Doser Assembly"
    O="--dry-run --poses /tmp/c-dry/poses.json --results /tmp/c-dry/results"
    python clip_step.py plan $O
    python clip_step.py teach $O --go --yes --commands <this folder>/teach_commands_c.txt
    python clip_step.py plan $O
    python clip_step.py repeat $O --go --yes --times 3
    for u in above grip release; do python clip_step.py run $O --go --yes --until $u; done
    python clip_step.py run $O --go --yes --runs 2
    # then SLOW_LAST_MM = 5.0
    python clip_step.py plan $O
    python clip_step.py run $O --go --yes --until release
    python clip_step.py run $O --go --yes --runs 1
    # then, with the auger box in PR #83's settings.py and MOVE_MM_S = 20.0, on a copy of poses.json:
    python clip_step.py run --dry-run --poses /tmp/c20-dry/poses.json --results /tmp/c20-dry/results --go --yes --runs 1
    # then MOVE_MM_S = 40.0 and TRAVEL_Z_MM = 87.0, on another copy of poses.json:
    python clip_step.py run --dry-run --poses /tmp/c87-dry/poses.json --results /tmp/c87-dry/results --go --yes --runs 1
