#!/usr/bin/env python3
"""Tests for the clip step, with no arm: the nudges, the checks, the saved poses, and whole
sessions (teach, then runs) against the simulated arm and clip cell. About 4 minutes.

    python tests/test_clip_step.py        # or: python -m pytest tests/
"""
import contextlib
import io
import json
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import clip_step  # noqa: E402
import poses as P  # noqa: E402
from poses import C, K, S  # noqa: E402

WALL = P.places()["wall"]
RACK = P.places()["rack"]


def quiet(fn, *a, **k):
    """Run fn with its printing captured; return (result, the text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = fn(*a, **k)
    return out, buf.getvalue()


# ---------------------------------------------------------------- poses.py
def test_solve_points_straight_down_where_asked():
    for x, y, z, yaw in (WALL, RACK):
        q = P.solve(None, [x, y, z], yaw)
        assert math.dist(P.tcp(q), [x, y, z]) < 0.01
        assert P.tilt(q) < 0.01 and abs(K.wrap90(K.finger_yaw(q) - yaw)) < 0.01
        assert P.checks(q) == [], P.checks(q)


def test_tenth_millimetre_nudges_add_up_exactly():
    """Ten 0.1 mm nudges down, out and left are 1.000 mm each, straight, the fingers unturned."""
    x, y, z, yaw = WALL
    q = P.solve(None, [x, y, z], yaw)
    start = P.tcp(q)
    o, l = P.radial(start)
    for way, d in (("down", [0, 0, -0.1]), ("out", [0.1 * v for v in o]),
                   ("left", [0.1 * v for v in l])):
        q0 = q
        for _ in range(10):
            p = [a + b for a, b in zip(P.tcp(q), d)]
            q = P.line(q, p, K.finger_yaw(q), step_mm=0.5)[-1]
        moved = [a - b for a, b in zip(P.tcp(q), P.tcp(q0))]
        assert abs(math.hypot(*moved) - 1.0) < 0.002, (way, moved)
        assert P.tilt(q) < 0.01 and abs(K.wrap90(K.finger_yaw(q) - yaw)) < 0.01


def test_line_lands_on_the_saved_angles():
    x, y, z, yaw = WALL
    saved = [round(v, 3) for v in P.solve(None, [x, y, z], yaw)]
    top = P.solve(saved, [x, y, C.TRAVEL_Z_MM], yaw)
    path = P.line(top, [x, y, z], yaw, end=saved)
    assert path[-1] == saved
    try:  # a saved pose its own numbers don't match is refused
        P.line(top, [x, y, z + 2.0], yaw, end=saved)
        raise AssertionError("expected an IKError")
    except K.IKError:
        pass


def test_checks_refuse_what_the_arm_cant_or_mustnt_do():
    x, y, z, yaw = WALL
    try:  # straight down 40 mm higher needs more J5 than the arm has
        q = P.solve(None, [x, y, z + 40.0], yaw)
        assert any("J5" in b for b in P.checks(q)), P.checks(q)
    except K.IKError:
        pass
    q = P.solve(None, [x, y, z], yaw)
    q_low = P.solve(q, [x, y, 20.0], yaw)  # the held clip's legs into the table
    assert any("table" in b for b in P.checks(q_low, clip=True))
    q_right = P.solve(None, [150.0, -150.0, 80.0], -45.0)  # J1 -45: past J1's range
    assert any("J1" in b for b in P.checks(q_right))


def test_poses_file_keeps_history():
    with tempfile.TemporaryDirectory() as d:
        store = P.Poses(os.path.join(d, "poses.json"))
        q = P.solve(None, WALL[:3], WALL[3])
        store.save("clip_release", P.record("clip_release", q, q, [0] * 6, 40.7, True))
        store.save("clip_release", P.record("clip_release", q, q, [0] * 6, 40.8, True))
        data = json.load(open(store.path))
        assert data["poses"]["clip_release"]["gripper_mm"] == 40.8
        assert [r["gripper_mm"] for r in data["history"]] == [40.7]
        assert P.Poses(store.path).get("clip_release")["q_cmd"] == [round(v, 3) for v in q]


# ---------------------------------------------------------------- whole sessions (simulated)
TEACH = """
goto rack
gripper 50
out 1.3
left 0.6
down 58
grip
save clip_pick
up 58
goto wall
down 10.55
in 0.8
right 1.1
down 0.35
save clip_release
up 30          # refused: J5
left 100       # refused: the fence
goto clip_pick
gripper 50
up 58
done
"""


def teach(d):
    path = os.path.join(d, "teach.txt")
    with open(path, "w") as f:
        f.write(TEACH)
    rc, out = quiet(clip_step.main, ["teach", "--dry-run", "--go", "--yes", "--commands", path,
                                     "--poses", os.path.join(d, "poses.json"), "--results", d])
    assert rc == 0, out
    return out


def runs(d, *extra):
    rc, out = quiet(clip_step.main, ["run", "--dry-run", "--go", "--yes", "--poses",
                                     os.path.join(d, "poses.json"), "--results", d, *extra])
    return rc, out


def test_teach_then_run():
    with tempfile.TemporaryDirectory() as d:
        out = teach(d)
        assert "not moving: up 30: J5" in out and "the fence is 80 mm" in out, out
        store = P.Poses(os.path.join(d, "poses.json"))
        assert store.get("clip_pick")["holding"] and store.get("clip_pick")["dry_run"]
        # The taught let-go pose is where the simulated wall really is (0.8 in, 1.1 right,
        # 0.35 lower than clip_settings' guess), to a few hundredths of a mm.
        import sim_clip
        cell = sim_clip.ClipCell()
        assert math.dist(store.get("clip_release")["tcp"], cell.let_go[:3]) < 0.05
        rc, out = runs(d, "--runs", "2")
        assert rc == 0, out
        assert out.count("run 1: A") == 1 and out.count("run 2: A") == 1, out
        # the wall knocked 1.5 mm sideways after teaching: the clip lands off the lead-ins
        rc, out = runs(d, "--sim", "wall=-0.8,-2.6,-0.35")
        assert rc == 0 and "run 3: C" in out, out
        # the rack knocked 3.4 mm sideways: the fingers close on nothing
        rc, out = runs(d, "--sim", "rack=1.3,4.0,0")
        assert rc == 0 and "run 4: D" in out, out
        rc, out = runs(d, "--until", "release")
        assert rc == 0 and "practice run: held at the let-go pose" in out, out
        rows = open(os.path.join(d, "runs.csv")).read().splitlines()
        assert len(rows) == 6 and rows[1].split(",")[4] == "A"


def test_run_refuses_without_poses_and_dry_run_guards_the_real_file():
    with tempfile.TemporaryDirectory() as d:
        rc, out = runs(d)
        assert rc == 1 and "NO PLAN: no saved clip_pick or clip_release" in out, out
    try:
        quiet(clip_step.main, ["teach", "--dry-run", "--go"])
        raise AssertionError("expected SystemExit")
    except SystemExit as e:
        assert "real poses.json" in str(e)


def test_pick_saved_without_the_tab_is_refused():
    with tempfile.TemporaryDirectory() as d:
        store = P.Poses(os.path.join(d, "poses.json"))
        for name, place in (("clip_pick", RACK), ("clip_release", WALL)):
            q = P.solve(None, place[:3], place[3])
            rec = P.record(name, q, q, [0] * 6, 60.0, True)
            rec["holding"] = False
            store.save(name, rec)
        rc, out = runs(d)
        assert rc == 1 and "not closed on the tab" in out, out


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}", flush=True)
    print(f"{len(tests)} passed")
