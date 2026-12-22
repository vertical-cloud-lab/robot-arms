# Version B through PR #114's own dry run (#94)

Version B is the clip as drawn on its own deck, with J6's window opened to +60°. PR #114's `clip_step.py --dry-run`
drives a simulated arm and clip cell (`sim_clip.py`) with the code that drives the real arm. This runs B through it:
- the j6-to-60 deck's spots: `WALL_EXPECTED = (172.9, 184.7, -27.0)` and `RACK_EXPECTED = (220.3, 10.0, -27.1)`;
- `WALL_BASE_MM = 4` and `RACK_CAP_MM = 20`;
- PR #114's own `EASE_MM = 1.0` and `CLIP_TAB_MM = (8, 6, 12)`;
- `SLOW_LAST_MM = 5`, and the 88 mm travel height;
- `J6_RANGE_DEG = (-52, 60)` and the auger holder's box in PR #83's `settings.py`.

Nothing here touched an arm.

**B passes every step: taught, `repeat`, the four `--until` steps, and two runs graded A, "on and snapped". Like A and
C, it wants `SLOW_LAST_MM = 5`.**

**First, untaught.** [`make_poses.py`](make_poses.py) writes the `clip_pick` and `clip_release` that a perfect teach
would save on the template's spots ([`poses.json`](poses.json)), using PR #114's own `places()` and straight-down
solver. That let the plan be checked under other settings without teaching each time.

| Check, on the template's spots | Result |
|---|---|
| [`settings_check.py --version B`](0_settings_check.txt) on this copy | Every setting `ok`: "everything that changes a run is set". |
| [`plan`](1_plan.txt) | plan OK, every path checked, the auger holder's box included. J6 is 4.0° at the rack and 48.2° at the let-go. |
| [`plan`](2_plan_j6_38.txt) with PR #83's own J6 window, −52..38 | **NO PLAN**: the let-go needs J6 = 48.2°. B needs the window opened to +60, which needs the camera cable check first. |
| [J5 along every path](3_j5_along_paths.txt), `SLOW_LAST_MM = 5` | J5 is at most 68.41°, on the carry 215 mm out: 0.59° of room. |
| The same, `SLOW_LAST_MM = 10` (PR #114's default) | Still plan OK, but the way down to the let-go first climbs 3.4 mm, to 91.4 mm, where J5 reaches 68.99°: 0.01° of room. |
| The same at a travel height of 87.5 or 87 | plan OK; J5 at most 68.29° and 68.16°. |

**Then taught, as on the arm,** into a fresh poses file ([`poses_taught.json`](poses_taught.json)).
`sim_clip.py` puts the clip and the wall off the guesses by the same amounts in the arm's radial frame for every deck,
so [`teach_commands_b.txt`](teach_commands_b.txt) is A's command list unchanged.

| Step | Result |
|---|---|
| [`teach`](4_teach.txt) | 48 moves. `clip_release` was saved at (173.15, 183.36, 81.10) mm with J6 at 47.9°. Teach mode's `check clip_release` passed (0.000 mm, three times), unlike on A. |
| [`plan`](5_plan_after_teaching.txt) | plan OK, every path checked. J5 is at most 68.4° carried. |
| [`repeat --times 3`](6_repeat.txt) | 0.000 mm each time |
| `run --until` [`above`](7_until_above.txt), [`grip`](7_until_grip.txt), [`release`](7_until_release.txt), [`ease`](7_until_ease.txt) | Each stopped after its step and went back to READY. `ease` let the clip go onto the wall. |
| [`run --runs 2`](8_runs.txt) | Both graded A, "on and snapped": each pressed the full 15.70 mm, 51 s a run. J2's current rose 1.53 A and J3's 1.48 A at the press, under the 2 A stop. |

The `--until` runs are numbered 1–4, so the runs in `8_runs.txt` are 5 and 6. [`results/`](results) has PR #114's
CSVs from the taught session.

**What this doesn't show.** The simulator doesn't know about the camera's cable, which J6 at +48° has to allow:
check it by hand first (Monday's step 2). Taught spots on the arm land a few millimetres from the template's; B's
carry passes 215 mm out and its wall is 253 mm out, both well inside the band where J5 stays under 69° pointing down
(196–288 mm at 88 mm up).

**To repeat it**, on a copy of PR #114's folder, never the one the arm uses:

    mkdir -p /tmp/pr114b && cp -r "<PR #114's checkout>/PiPER Sandbox Scripts" /tmp/pr114b/
    cd "/tmp/pr114b/PiPER Sandbox Scripts/Doser Assembly"
    # in clip_settings.py here: B's spots (above), WALL_BASE_MM = 4.0, SLOW_LAST_MM = 5.0
    # in ../Powder-Doser Workflow 1/settings.py: J6_RANGE_DEG = (-52.0, 60.0), and in KEEP_OUT_BOXES
    #   "auger holder": (255.0, 80.0, -10.0, 410.0, 390.0, 80.0),
    python3 <this folder>/../settings_check.py --version B --pr114 /tmp/pr114b/"PiPER Sandbox Scripts"
    python -B <this folder>/make_poses.py /tmp/b-dry/poses.json
    python -B clip_step.py plan --dry-run --poses /tmp/b-dry/poses.json
    python -B <this folder>/../pr114-dry-run-a/j5_along_paths.py . /tmp/b-dry/poses.json [SLOW_LAST_MM=10]
    O="--dry-run --poses /tmp/bt-dry/poses.json --results /tmp/bt-dry/results"
    python -B clip_step.py teach $O --go --yes --commands <this folder>/teach_commands_b.txt
    python -B clip_step.py plan $O
    python -B clip_step.py repeat $O --go --yes --times 3
    for u in above grip release ease; do python -B clip_step.py run $O --go --yes --until $u; done
    python -B clip_step.py run $O --go --yes --runs 2

`-B` keeps Python from writing bytecode. Two same-length edits to a settings file within one second otherwise leave
a stale `.pyc` that Python still trusts, and the run reads the old value. That happened once while making this
folder, and every file here was made again from a clean copy.
