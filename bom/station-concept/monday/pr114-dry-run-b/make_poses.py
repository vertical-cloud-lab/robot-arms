"""Version B's two poses at the deck's own spots, for PR #114's plan to check (#94).

B (the clip as drawn, J6's window opened to +60) has not been taught, even in the simulator. This writes the
clip_pick and clip_release poses a perfect teach would save on the template's spots: clip_settings' RACK_EXPECTED,
WALL_EXPECTED, WALL_BASE_MM and RACK_CAP_MM, through PR #114's own places() and straight-down solver. The gripper
reading is the 40.70 mm the dry runs taught. Nothing here talks to an arm.

    cd "<copy of PR #114's PiPER Sandbox Scripts>/Doser Assembly"   # with B's settings, as in README.md
    python -B <this folder>/make_poses.py /tmp/b-dry/poses.json
    python -B clip_step.py plan --dry-run --poses /tmp/b-dry/poses.json
"""
import os
import sys

sys.path.insert(0, os.getcwd())
import poses as P  # noqa: E402  (PR #114)

out = sys.argv[1]
places = P.places()
book = P.Poses(out)
for name, key, note in (("clip_pick", "rack", "B's nominal rack spot, not taught"),
                        ("clip_release", "wall", "B's nominal wall spot, not taught")):
    x, y, z, yaw = places[key]
    q = P.solve(None, [x, y, z], yaw)
    rec = P.record(name, q, q, [0.0] * 6, 40.7, True, note)
    rec["holding"] = True
    book.save(name, rec)
    print(name, rec["tcp"], "yaw", rec["yaw"], "J", rec["q_cmd"])
