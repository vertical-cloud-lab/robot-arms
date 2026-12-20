# Version B through PR #114's plan (#94)

Version B is the clip as drawn on its own deck, with J6's window opened to +60°. It is the one version PR #114's dry
run had not seen. This checks it with PR #114's own `clip_step.py plan --dry-run`, without teaching. B's settings:
- the j6-to-60 deck's spots: `WALL_EXPECTED = (172.9, 184.7, -27.0)` and `RACK_EXPECTED = (220.3, 10.0, -27.1)`;
- `WALL_BASE_MM = 4` and `RACK_CAP_MM = 20`;
- PR #114's own `EASE_MM = 1.0` and `CLIP_TAB_MM = (8, 6, 12)`;
- `SLOW_LAST_MM = 5`, and the 88 mm travel height;
- `J6_RANGE_DEG = (-52, 60)` and the auger holder's box in PR #83's `settings.py`.

**The poses aren't taught.** [`make_poses.py`](make_poses.py) writes the `clip_pick` and `clip_release` that a
perfect teach would save on the template's spots, using PR #114's own `places()` and straight-down solver. They are
in [`poses.json`](poses.json). Nothing here touched an arm, and B has not been through teach mode, `repeat` or a
run, even in the simulator.

**B's plan passes, and like A and C it wants `SLOW_LAST_MM = 5`.**

| Check | Result |
|---|---|
| [`settings_check.py --version B`](0_settings_check.txt) on this copy | Every setting `ok`: "everything that changes a run is set". |
| [`plan`](1_plan.txt) | plan OK, every path checked, the auger holder's box included. J6 is 4.0° at the rack and 48.2° at the let-go. |
| [`plan`](2_plan_j6_38.txt) with PR #83's own J6 window, −52..38 | **NO PLAN**: the let-go needs J6 = 48.2°. B needs the window opened to +60, which needs the camera cable check first. |
| [J5 along every path](3_j5_along_paths.txt), `SLOW_LAST_MM = 5` | J5 is at most 68.41°, on the carry 215 mm out: 0.59° of room. |
| The same, `SLOW_LAST_MM = 10` (PR #114's default) | Still plan OK, but the way down to the let-go first climbs 3.4 mm, to 91.4 mm, where J5 reaches 68.99°: 0.01° of room. |
| The same at a travel height of 87.5 or 87 | plan OK; J5 at most 68.29° and 68.16°. |

**What this doesn't show.** Taught spots land a few millimetres from the template's. B's carry passes 215 mm out and
its wall is 253 mm out, both well inside the band where J5 stays under 69° pointing down (196–288 mm at 88 mm up),
so a few millimetres shouldn't matter. Check it with `plan` after teaching, as for A and C.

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

`-B` keeps Python from writing bytecode. Two same-length edits to a settings file within one second otherwise leave
a stale `.pyc` that Python still trusts, and the run reads the old value. That happened once while making this
folder, and every file here was made again from a clean copy.
