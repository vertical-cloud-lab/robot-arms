# Version A through PR #114's own dry run (#94)

PR #114's `clip_step.py --dry-run` drives a simulated arm and clip cell (`sim_clip.py`) with the code that drives the
real arm. This runs the fallback, version A (the clip as drawn), through it:
- the as-drawn deck's spots: `WALL_EXPECTED = (162.4, 113.3, -120.0)` and `RACK_EXPECTED = (214.0, 37.1, 171.1)`;
- `WALL_BASE_MM = 4`;
- PR #114's own `EASE_MM = 1.0` and `CLIP_TAB_MM = (8, 6, 12)`.

Nothing here touched an arm.

**At PR #114's defaults, A gets no plan. `SLOW_LAST_MM = 5` fixes that, and `TRAVEL_Z_MM = 87` gives J5 some room
(0.29° instead of 0.04°).**

| Step | Result |
|---|---|
| [`plan`](1_plan_before_teaching.txt), before teaching | Both places can be reached pointing straight down. J5 is 53.6° at the rack and 67.3° at the wall, and 68.4° and 68.9° at the 88 mm travel height. |
| [`teach`](2_teach.txt) ([its commands](teach_commands_a.txt)) | 42 moves. `clip_release` was saved at (162.37, 111.94, 81.10) mm, 197 mm out, with J6 at −51.1°: 0.9° from the end of PR #83's window. Its `check clip_release` was refused (line 110: J5 = 69.1), because teach mode's check lifts a fixed 10 mm ([what to do instead](../README.md#k-check)). |
| [`plan`](3_plan_after_teaching.txt), after | **NO PLAN**: "down to the let-go pose: J5 = 69.2 is over J5_MAX_DEG 69". |
| [`plan`](3b_plan_travel_87.txt), `TRAVEL_Z_MM = 87` | Still NO PLAN (J5 = 69.1). |
| [`plan`](3c_plan_wall_5mm_further_out.txt), the wall 5 mm further out and taught again | Still NO PLAN (J5 = 69.2). |
| [`plan`](4_plan_slow_last_5_travel_87.txt), `SLOW_LAST_MM = 5` and `TRAVEL_Z_MM = 87` | plan OK, every path checked. J5 is at most 68.7° carried. |
| [`repeat --times 3`](5_repeat.txt) | 0.000 mm each time |
| `run --until` [`above`](6_until_above.txt), [`grip`](6_until_grip.txt), [`release`](6_until_release.txt) | Each stopped after its step and went back to READY. The descent to the let-go is 1 mm down to the end of the fast part, then 5 mm slow. |
| [`plan`](8_plan_with_auger_box.txt) with the auger holder added to PR #83's `KEEP_OUT_BOXES`, as `(255, 80, -10, 410, 390, 80)` | plan OK: on no path does any point PR #83 checks along the arm and gripper enter it. |
| [`run --runs 2`](7_runs.txt) | Both graded A, "on and snapped": each pressed the full 15.70 mm, 47 s a run. J2's current rose 1.53 A and J3's 1.48 A at the press, under the 2 A stop. |

**Why A had no plan: the run climbs before the let-go.** PR #114's run makes its last `SLOW_LAST_MM` of the way
down to the let-go at `APPROACH_MM_S`.
- **Where the slow part starts.** `clip_step.py` starts it at the taught let-go + `SLOW_LAST_MM`: 81.1 + 10 =
  91.1 mm. That is 3.1 mm *above* the 88 mm travel height, so "down to the let-go pose" first goes up 3.1 mm.
- **What the climb costs.** Up there J5 is about 0.25° per mm higher. At A's let-go, 197 mm out, it reaches 69.73°
  ([`j5_along_paths.txt`](j5_along_paths.txt)). PR #114 reports the first pose over 69°, which is why its message
  says 69.2.
- **Why the other fixes don't work.** A lower travel height doesn't move the top of the climb. A wall 5 mm further
  out only brings it down to 69.54°.
- **Version C's dry run passed by a hair.** The same climb took J5 to 68.86°, 0.14° under 69°.
- **Why 5 mm is safe.** PR #114 already refuses a let-go less than 5 mm under the travel height, so with
  `SLOW_LAST_MM = 5` the slow part never starts above it. Teach mode's `goto` doesn't climb (`teach.py`, line 226:
  it skips the fast leg when there is no room for it). Only the run does.
- **With 5 mm,** the highest the wrist goes is the travel height. A's let-go then has 0.04° of J5 left at 88 mm and
  0.29° at 87 mm, hence `TRAVEL_Z_MM = 87`. At 87 the carried clip's legs still clear the wall's top by 6 mm.
- **A cleaner fix for PR #114:** start the slow part at the lower of the travel height and the let-go +
  `SLOW_LAST_MM`, as `teach.py` does.

![the climb before the let-go](climb.png)

[`climb_figure.py`](climb_figure.py) draws this from the same saved poses. [`j5_along_paths.py`](j5_along_paths.py)
builds PR #114's plan from a dry run's saved poses with the checks off. It
then prints the highest J5 on each path. [`j5_along_paths.txt`](j5_along_paths.txt) is its output for A and C at
each setting.

**What it can't check:** the simulated arm has no contact forces, so its currents are `sim_clip.py`'s model, not
the motor's. The joint traces aren't kept here.

The `--until` runs are numbered 1–3, so the runs in `7_runs.txt` are 4 and 5.

**To repeat it**, on a copy of PR #114's folder, never the one the arm uses:

    mkdir -p /tmp/pr114a && cp -r "<PR #114's checkout>/PiPER Sandbox Scripts" /tmp/pr114a/
    # in /tmp/pr114a/PiPER Sandbox Scripts/Doser Assembly/clip_settings.py: A's spots (above), WALL_BASE_MM = 4.0
    cd "/tmp/pr114a/PiPER Sandbox Scripts/Doser Assembly"
    O="--dry-run --poses /tmp/a-dry/poses.json --results /tmp/a-dry/results"
    python clip_step.py plan $O
    python clip_step.py teach $O --go --yes --commands <this folder>/teach_commands_a.txt
    python clip_step.py plan $O                       # NO PLAN; then TRAVEL_Z_MM = 87.0: NO PLAN again
    # SLOW_LAST_MM = 5.0 and TRAVEL_Z_MM = 87.0
    python clip_step.py plan $O
    python clip_step.py repeat $O --go --yes --times 3
    for u in above grip release; do python clip_step.py run $O --go --yes --until $u; done
    python clip_step.py run $O --go --yes --runs 2
