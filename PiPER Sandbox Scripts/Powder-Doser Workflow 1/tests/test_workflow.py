#!/usr/bin/env python3
"""Tests for Powder-Doser Workflow 1, with no arm, camera or Pi: the simulated arm
(Arm Control/fake_piper.py) and rendered AprilTag images (sim.py).

    python tests/test_workflow.py          # or: python -m pytest tests

The whole-session tests run in real time (the simulated arm moves at the real one's speed),
so the full set takes about 5 minutes.
"""
import csv
import math
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
WF = os.path.dirname(HERE)
sys.path.insert(0, WF)

import numpy as np  # noqa: E402

import calibrate as C  # noqa: E402
import kinematics as K  # noqa: E402
import settings as S  # noqa: E402
import sim  # noqa: E402
import vision as V  # noqa: E402


# ---------------------------------------------------------------- kinematics
def test_ik_reaches_and_points_the_fingers():
    for target, yaw in [((313, -66, 60), -12.0), ((208, 97, 34), -5.0), ((300, 0, 200), 0.0),
                        ((166, 238, 34), 55.0)]:
        q = K.ik(target, yaw)
        assert math.dist(K.tcp(q), target) < 0.5, (target, K.tcp(q))
        assert abs(K.wrap90(K.finger_yaw(q) - yaw)) < 0.5
        assert S.J6_RANGE_DEG[0] <= q[5] <= S.J6_RANGE_DEG[1]
        assert q[3] == S.J4_DEG and q[4] <= S.J5_COMFORT_DEG + 1e-6
        _, _, pitch = K.reach_and_pitch(q)
        if target[2] < 70:
            assert pitch < -85, f"near the table the gripper should point straight down ({pitch})"


def test_j6_window_is_enforced():
    try:  # fingers along the reach (yaw 0 here) need J6 -25.7; turned 45 deg (yaw 45, the
        K.ik((300, 0, 60), 45.0)  # same line as -135) they need -70.7 or +109.3: both outside
    except K.IKError as e:
        assert "J6" in str(e)
    else:
        raise AssertionError("a J6 outside the window was accepted")


def test_keep_out_box_and_j1_range():
    q = K.ik((200, -250, 150), -50.0)  # over the A1 mini's corner, and J1 -51
    bad = " ".join(K.problems(q))
    assert "A1 mini" in bad and "J1_RANGE_DEG" in bad, bad
    q = K.ik((300, 0, 120), 0.0)
    assert K.problems(q) == []


def test_paths_are_continuous_and_straight():
    q = K.ik((313, -66, 154), -12.0)
    path = K.line(q, (313, -66, 154), (313, -66, 60), -12.0, -12.0)
    for q in path:
        p = K.tcp(q)
        assert abs(p[0] - 313) < 0.5 and abs(p[1] + 66) < 0.5


# ---------------------------------------------------------------- vision
def scene(holder, box, turns=None):
    tags = []
    for obj, layout, size in ((holder, S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM),
                              (box, S.BOX_TAGS, S.BOX_TAG_SIZE_MM)):
        for i, p in layout.items():
            turn = (p[3] if len(p) > 3 else 0.0) + (turns or {}).get(i, 0)
            tags.append((i, size, V.flat_tag_pose(*obj.to_arm(p), obj.yaw + turn)))
    return tags


def test_tags_locate_the_holder_and_box():
    cam = V.Camera.nominal()  # full resolution, as on mpzy
    holder = V.Found(313, -66.5, S.HOLDER_AXIS_HEIGHT_MM, 78, [], 0)
    box = V.Found(*S.SPOTS["2"][:2], S.BOX_FLOOR_MM, S.SPOTS["2"][2], [], 0)
    turned = {max(S.BOX_TAGS): 180}  # one of the box's tags stuck in its pocket the other way
    det = V.detect(V.render(cam, scene(holder, box, turned)))
    for truth, tags, size in ((holder, S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM),
                              (box, S.BOX_TAGS, S.BOX_TAG_SIZE_MM)):
        z = S.HOLDER_AXIS_HEIGHT_MM if len(tags) == 1 else None  # as auger_test.Eyes does
        f = V.locate(det, tags, size, cam, z)
        assert f is not None and len(f.tags) == len(tags)
        assert math.hypot(f.x - truth.x, f.y - truth.y) < 2.0, f
        assert abs(f.z - truth.z) < 2.0 and abs(K.wrap180(f.yaw - truth.yaw)) < 0.5, f


def test_one_tag_needs_a_known_height():
    cam = V.Camera.nominal()
    holder = V.Found(313, -66.5, 60, 78, [], 0)
    first = min(S.HOLDER_TAGS)
    only = [t for t in scene(holder, holder) if t[0] == first]
    det = V.detect(V.render(cam, only))
    assert V.locate(det, S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM, cam) is None
    f = V.locate(det, S.HOLDER_TAGS, S.HOLDER_TAG_SIZE_MM, cam, z=60.0)
    assert math.hypot(f.x - holder.x, f.y - holder.y) < 2.0, f


# ---------------------------------------------------------------- calibration
def test_calibration_recovers_the_camera():
    """calibrate.fit on simulated sightings of the card (with lens distortion and 0.2 px of
    noise): the camera's position comes back within a few mm."""
    true = V.Camera.nominal()
    true.dist = np.array([-0.04, 0.02, 0, 0, 0])
    cell = sim.SimCell(cal_tag=True)
    ready = K.UD.level([0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24, S.PARK_J6_DEG])
    rng = np.random.default_rng(1)
    obs = []
    for q in C.poses(ready):
        F = C.flange_T(q)
        for i, T in cell.cal_tags_in_flange.items():
            pose = F @ T
            if np.dot(pose[:3, 2], true.cam_in_arm[:3, 3] - pose[:3, 3]) <= 0:
                continue  # that face looks away from the camera
            h = S.CAL_TAG_SIZE_MM / 2
            corners = [(pose @ np.array([u, v, 0, 1]))[:3] for u, v in ((-h, h), (h, h), (h, -h), (-h, -h))]
            obs.append((q, i, true.project(corners) + rng.normal(0, 0.2, (4, 2))))
    assert len(obs) >= 12
    guess = V.Camera.nominal()
    cam0, tags0 = C.first_guess(obs, S.CAL_TAG_SIZE_MM, guess)
    cam, tags, f, k1, k2, err = C.fit(obs, sorted(tags0), S.CAL_TAG_SIZE_MM, guess.size, cam0,
                                      tags0, guess.K[0, 0])
    assert np.sqrt(np.mean(err ** 2)) < 0.5
    assert np.linalg.norm(cam[:3, 3] - true.cam_in_arm[:3, 3]) < 5.0, cam[:3, 3]
    assert abs(f - true.K[0, 0]) < 15


# ---------------------------------------------------------------- the layout and whole sessions
def test_every_spot_has_a_safe_plan():
    import layout
    _, plans = layout.plan_all()
    for spot, (plan, _) in plans.items():
        assert not isinstance(plan, str), f"spot {spot}: {plan}"


def test_release_shift_moves_the_auger_toward_tag_49():
    """RELEASE_SHIFT_MM moves where the auger is let go along the box toward tag 49 (the box's
    +x) and leaves the grasp alone. Held like the real one (sim.SEATED_TOWARD_GEAR_MM nearer
    its white end than GRASP_OFFSET_MM) and landing where it's let go, the auger then lies
    inside the box; without the shift its black end lands on tag 37's end block, as in run 6."""
    import layout
    shift = S.RELEASE_SHIFT_MM
    try:
        S.RELEASE_SHIFT_MM = 0.0
        _, unshifted = layout.plan_all()
    finally:
        S.RELEASE_SHIFT_MM = shift
    _, shifted = layout.plan_all()

    def ends(plan, box):
        """Where the auger's two ends land, mm along the box from its middle."""
        d = plan.auger_axis(plan.lower_slow[-1])  # toward the gear (black) end
        mid = K.add(plan.release, d, -S.GRASP_OFFSET_MM + sim.SEATED_TOWARD_GEAR_MM)
        return [K.dot([K.add(mid, d, e * S.AUGER_LENGTH_MM / 2)[i] - box.to_arm((0, 0, 0))[i]
                       for i in range(3)], box.axis()) for e in (1, -1)]

    for spot, (plan, box) in shifted.items():
        plan0 = unshifted[spot][0]
        moved = [a - b for a, b in zip(plan.release, plan0.release)]
        assert abs(K.dot(moved, box.axis()) - shift) < 0.5, (spot, moved)
        assert plan.grasp == plan0.grasp
        assert max(abs(e) for e in ends(plan, box)) <= S.BOX_INSIDE_MM[0] / 2, ends(plan, box)
        black, _ = ends(plan0, box)
        assert black < -S.BOX_INSIDE_MM[0] / 2, (spot, black)  # past the end at tag 37


def session(*extra, runs=1):
    d = tempfile.mkdtemp()
    p = subprocess.run([sys.executable, os.path.join(WF, "auger_test.py"), "--dry-run", "--go",
                        "--yes", "--results", d, "--runs", str(runs), *extra],
                       capture_output=True, text=True, timeout=900)
    rows = []
    if os.path.exists(os.path.join(d, "results.csv")):
        with open(os.path.join(d, "results.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
    return p, rows, d


def test_session_two_runs_both_A():
    p, rows, d = session("--spot", "2", runs=2)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    assert [r["grade"] for r in rows] == ["A", "A"], [(r["grade"], r["why"]) for r in rows]
    assert "firmware limits back to J2 >= 0" in p.stdout  # parked and switched off
    r = subprocess.run([sys.executable, os.path.join(WF, "report.py"), "--results", d],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "2/2 = 100%" in r.stdout, r.stdout + r.stderr


def test_recover_from_a_stop_down_at_the_auger():
    """A run stopped with the gripper down at the auger: recover() opens, goes straight up,
    back to READY and parks, with the motors off at the end."""
    from types import SimpleNamespace

    import arm as A
    import auger_test as T
    cell = sim.SimCell("1")
    arm = A.connect(True, cell)
    try:
        arm.start()
        plan = T.Plan(cell.holder, cell.box, arm.ready)
        assert arm.follow(plan.to_pick, "above the auger") is None
        assert arm.follow(plan.down_fast + plan.down_slow, "down to it") is None
        open(T.RECOVER, "w").close()  # with --yes, the person's "back up and park" (REMOTE)
        assert T.recover(arm, SimpleNamespace(yes=True)) == 0
        assert not any(cell.piper.GetArmEnableStatus())
    finally:
        cell.piper.close()
        if os.path.exists(T.RECOVER):
            os.remove(T.RECOVER)


def test_currents_logged_and_spike_check_set_from_the_command_line():
    """Every move's peak current and biggest jump go to currents.csv with the spike check in
    force (none for the pull), every reading to traces/; --spike-a and --grip-effort-nm change
    the spike check and the squeeze for the session only."""
    p, rows, d = session("--spot", "1", "--spike-a", "2,2.5,2.5,2,2.5,2",
                         "--grip-effort-nm", "1.5")
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    assert [r["grade"] for r in rows] == ["A"], [(r["grade"], r["why"]) for r in rows]
    assert "spike check (A, J1-J6) 2/2.5/2.5/2/2.5/2" in p.stdout
    assert "gripper effort 1.5" in p.stdout and "no spike check" in p.stdout
    with open(os.path.join(d, "currents.csv"), newline="") as f:
        steps = {r["step"]: r for r in csv.DictReader(f)}
    pull = steps["pull out of the clips"]
    assert [pull[f"spike_j{i}_a"] for i in range(1, 7)] == [""] * 6  # contact: no spike check
    assert [steps["lift"][f"spike_j{i}_a"] for i in range(1, 7)] == ["2", "2.5", "2.5", "2",
                                                                      "2.5", "2"]
    assert steps["gripper closed"]["jump_j1_a"] == "" and pull["grip_effort_nm"] == "1.5"
    assert all(0 <= float(pull[f"j{i}_a"]) < 10 for i in range(1, 7))
    assert "peak current (A, J1-J6)" in p.stdout and "biggest jump" in p.stdout
    with open(os.path.join(d, "traces", "spot1_run01.csv"), newline="") as f:
        trace = list(csv.DictReader(f))
    assert len(trace) > 500 and {"above the auger", "pull out of the clips"} <= {
        r["step"] for r in trace}
    bad = subprocess.run([sys.executable, os.path.join(WF, "auger_test.py"), "--dry-run",
                          "--spike-a", "3,7,6"], capture_output=True, text=True)
    assert bad.returncode != 0 and "six values" in bad.stderr, bad.stdout + bad.stderr


def test_jumps_ignore_slow_changes_and_one_odd_reading():
    """jumps(): a joint's current creeping up as the arm moves isn't a jump; one odd reading
    isn't either; a sudden step is, by its size."""
    from collections import deque

    import arm as A
    n = round(S.SPIKE_WINDOW_S / A.PERIOD_S) + S.SPIKE_SAMPLES
    recent = deque(maxlen=n)
    for k in range(n):  # J2 creeping up 0.02 A a reading (1 A a second)
        recent.append([0.2, 1.0 + 0.02 * k, -1.4, 0.1, -1.8, 0.0])
    assert max(A.jumps(recent)) < 0.5
    recent.append([0.2, 1.5, -1.4, 0.1, 9.0, 0.0])  # one odd J5 reading
    assert A.jumps(recent)[4] < 0.1
    for _ in range(S.SPIKE_SAMPLES):  # J5 pushed on: -1.8 A to +1.0 A and staying there
        recent.append([0.2, 1.5, -1.4, 0.1, 1.0, 0.0])
    assert abs(A.jumps(recent)[4] - 2.8) < 0.01


def test_spike_stops_a_free_move_but_not_the_pull():
    """Something in the way on the way to the auger: the spike check stops the arm within a
    fraction of a degree, before the stall check would. The pull expects contact, so the same
    push there only stops when the joint falls behind (a stall), never on a spike."""
    import arm as A
    import auger_test as T
    cell = sim.SimCell("1")
    arm = A.connect(True, cell)
    try:
        arm.start()
        plan = T.Plan(cell.holder, cell.box, arm.ready)
        q0, q1 = plan.to_pick[0][0], plan.to_pick[-1][0]
        block = q0 + 0.4 * (q1 - q0)  # J1 can't get past here
        cell.piper.obstacle = (0, block, 1 if q1 > q0 else -1)
        result = arm.follow(plan.to_pick, "above the auger")
        assert result and result[0] == "stuck" and "spike: J1" in result[1], result
        assert abs(arm.joints()[0] - block) < 0.5
        assert arm.moves[-1]["jump"][0] > S.SPIKE_A[0] and arm.moves[-1]["spike"]
        cell.piper.obstacle = None
        assert arm.go(arm.ready, "back to READY") is None
        assert arm.follow(plan.to_pick, "above the auger") is None
        assert arm.follow(plan.down_fast + plan.down_slow, "down to it") is None
        q = arm.joints()  # J2 can't rise: the pull pushes on, then stops as a stall
        cell.piper.obstacle = (1, q[1], 1 if plan.pull[-1][1] > q[1] else -1)
        result = arm.follow(plan.pull, "pull", S.PULL_MM_S, contact=True)
        assert result and result[0] == "stuck" and "spike" not in result[1], result
        assert arm.moves[-1]["spike"] is None and arm.moves[-1]["peak"][1] > 5
    finally:
        cell.piper.close()


def test_back_to_clips_round_trip_and_from_box():
    """--back-to-clips: clips -> box, then out of the box and pushed back into the clips, both
    legs A. --from-box: only the return, graded on it. The push into the clips has no spike
    check (contact expected), the moves around it do."""
    for extra in (("--back-to-clips",), ("--from-box",)):
        p, rows, d = session(*extra)
        assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
        assert [(r["grade"], r["back_grade"]) for r in rows] == [("A", "A")], \
            (extra, [(r["grade"], r["back_grade"], r["why"], r["back_why"]) for r in rows])
        assert "push into the clips" in p.stdout and "firmware limits back to J2 >= 0" in p.stdout
        with open(os.path.join(d, "currents.csv"), newline="") as f:
            moves = {r["step"]: r for r in csv.DictReader(f)}
        assert moves["push into the clips"]["spike_j1_a"] == ""
        assert moves["lower over the clips"]["spike_j1_a"] != ""


def test_reach_shift_moves_grasp_and_release_across_toward_the_arm():
    """REACH_SHIFT_MM moves the grasp and the release across the auger and the box, toward
    the arm's base when negative, and not along them."""
    import layout
    shift = S.REACH_SHIFT_MM
    try:
        S.REACH_SHIFT_MM = 0.0
        _, plain = layout.plan_all()
        S.REACH_SHIFT_MM = -10.0
        _, moved = layout.plan_all()
    finally:
        S.REACH_SHIFT_MM = shift
    for spot, (plan, box) in moved.items():
        p0 = plain[spot][0]
        for a, b, obj_axis in ((plan.grasp, p0.grasp, None), (plan.release, p0.release, box.axis())):
            d = [x - y for x, y in zip(a, b)]
            # (the release follows the carried auger's axis, which tips a little with the pose)
            assert abs(math.hypot(d[0], d[1]) - 10.0) < 0.5 and abs(d[2]) < 1.0, (spot, d)
            assert K.dot(d, b) < 0, (spot, d)  # toward the base
            if obj_axis:
                assert abs(K.dot(d, obj_axis)) < 0.5, (spot, d)  # not along the box


def test_no_auger_is_D_stuck_is_C_no_box_is_F():
    for extra, want in ((("--sim", "missing"), "D"), (("--sim", "stuck"), "C"),
                        (("--sim", "nobox"), "F")):
        p, rows, _ = session(*extra)
        assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
        assert [r["grade"] for r in rows] == [want], (extra, [(r["grade"], r["why"]) for r in rows])



def test_cycle_test_alternates_and_finishes_at_the_end_of_a_leg():
    """cycle_test.py: clips -> box -> clips -> box with no READY in between, then (--legs) to
    READY and parked; and from the box, finishing when the heartbeat it watches is stale."""
    for extra, want in ((("--legs", "3"), ["out", "in", "out"]),
                        (("--start", "box", "--heartbeat-s", "30"), ["in"])):
        if os.path.exists("/tmp/cycle_test.heartbeat"):  # a real session's: not this test's
            os.remove("/tmp/cycle_test.heartbeat")
        d = tempfile.mkdtemp()
        p = subprocess.run([sys.executable, os.path.join(WF, "cycle_test.py"), "--dry-run",
                            "--go", "--yes", "--results", d, *extra],
                           capture_output=True, text=True, timeout=900)
        assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
        (session_dir,) = os.listdir(d)
        with open(os.path.join(d, session_dir, "cycles.csv"), newline="") as f:
            rows = list(csv.DictReader(f))
        assert [r["direction"] for r in rows] == want, rows
        assert all(r["released_utc"] and not r["stopped"] for r in rows), rows
        assert "to READY" not in p.stdout.split("FINISHING")[0].split("LEG 1")[1]
        assert "firmware limits back to J2 >= 0" in p.stdout


def test_cycle_test_picks_up_where_it_let_go_so_the_auger_doesnt_creep():
    """The first cycle test (2026-12-10): the fingers went down for the auger in the box 7 mm
    toward tag 37 of where they had let go of it, so every cycle the grip moved 7 mm along the
    auger, and it crept ~8 mm a cycle toward the camera's clip until its gear came down on it on
    the 4th push. Now they go down where they let go, along the box, at every spot. And in the
    simulator, which leaves the auger wherever along the clips it was pushed in, two round trips
    close on the tube every time, at the same reading."""
    import auger_test as T
    import layout
    holder, plans = layout.plan_all()
    ready = K.UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0, S.PARK_J6_DEG])
    for spot, (plan, box) in plans.items():
        if isinstance(plan, str):
            continue
        back = T.Plan(holder, box, ready, back=True)
        moved = [a - b for a, b in zip(back.box_grasp, back.release)]
        assert abs(K.dot(moved, box.axis())) < 0.5, (spot, moved)
    d = tempfile.mkdtemp()
    p = subprocess.run([sys.executable, os.path.join(WF, "cycle_test.py"), "--dry-run", "--go",
                        "--yes", "--results", d, "--legs", "4"],
                       capture_output=True, text=True, timeout=1800)
    assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
    (session_dir,) = os.listdir(d)
    with open(os.path.join(d, session_dir, "cycles.csv"), newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["direction"] for r in rows] == ["out", "in"] * 2, rows
    assert all(not r["stopped"] for r in rows), rows
    closed = [float(r["grip_closed_mm"]) for r in rows]
    assert max(closed) - min(closed) < 0.5, closed
    # The camera (here, the simulation) holds the gear in one place: the simulator starts it 11 mm
    # toward the far clip, and its arm puts it ~10 mm off where the real arm does (A 17 against
    # 6.7, which isn't learned), so both pushes put it ~10 mm off midway, but in the same place.
    gear = [float(r["gear_off_mm"]) for r in rows if r["direction"] == "in"]
    assert abs(gear[1] - gear[0]) <= 1.0 and abs(gear[0] - 10.5) <= 2.0, gear
    assert all(r["edge_mm"] for r in rows), rows


def test_cycle_test_centre_aims_the_gear_midway_between_the_clips():
    """cycle_test.Centre, with the first cycle test's numbers (session-20261210/cycles/drift/):
    the edge in the box E before pushes 1-3, the pick P (AUGER_IN_BOX_MM was 3 then) and the
    gear after them G (its edge in the clips + EDGE_TO_GEAR_MM) give A = G + E - P of 8.4, 5.7
    and 6.0. The pick it then chooses puts the gear at GEAR_TARGET_MM by G = A - E + P, moves
    at most CENTRE_MAX_SHIFT_MM, and with --no-centre (or no edge seen) stays where the fingers
    let go."""
    import cycle_test as CT
    c = CT.Centre()
    n = CT.Centre.nominal()
    assert abs(n - (S.RELEASE_SHIFT_MM - S.GRASP_OFFSET_MM)) < 1e-9
    pushes = ((32.2, -37.8), (39.5, -47.8), (49.0, -57.0))
    c.box_edge, c.pick = 32.2, 3.0 - S.GRASP_OFFSET_MM
    c.learn(-37.8 + S.EDGE_TO_GEAR_MM)  # LEARN is off: the gripper hides the edge in the clips
    assert c.seen == [] and c.a() == CT.A_PRIOR_MM
    CT.LEARN = True
    try:
        for e, clips_edge in pushes:
            c.box_edge, c.pick = e, 3.0 - S.GRASP_OFFSET_MM
            c.learn(clips_edge + S.EDGE_TO_GEAR_MM)
    finally:
        CT.LEARN = False
    assert [round(a, 1) for a in c.seen] == [8.4, 5.7, 6.0], c.seen
    p = c.pick_for(32.2)  # drop 1's edge
    assert abs((c.a() - 32.2 + p) - S.GEAR_TARGET_MM) <= 0.25, p
    assert c.pick_for(32.2 + 40.0) == n + S.CENTRE_MAX_SHIFT_MM
    assert c.pick_for(None) == n
    c.learn(150.0)  # a bad reading isn't learned
    assert len(c.seen) == 3
    off = CT.Centre(on=False)
    assert off.pick_for(32.2) == n


def test_cycle_test_stops_on_a_wide_grip_or_a_hard_push():
    """cycle_test.py stops (backs up and parks) when the fingers close much wider than they did
    on the tube in leg 1, and when a push into the clips needs much more current than the first
    push did: the two signs, in the first cycle test, that the auger's gear was on a clip. Since
    2026-12-11 (jss265: run long, stop only in an emergency) the old limits only warn, and the
    STOP ones in settings.py stop; --strict (CT.STRICT) stops at the old ones."""
    import cycle_test as CT

    class FakeArm:
        def __init__(self, widths):
            self.widths, self.moves = list(widths), []

        def gripper_to(self, mm):
            return self.widths.pop(0)

    said = []
    keep = CT.EVENTS
    CT.EVENTS = lambda text, level="warn": said.append((level, text))
    try:
        for strict in (True, False):
            CT.STRICT = strict
            said.clear()
            arm = FakeArm([37.5, 37.9, 47.3, 57.3])
            CT.close_on_tube(arm, {})
            CT.close_on_tube(arm, {})
            if strict:  # 9.8 mm wider: over GRIP_TOLERANCE_MM
                try:
                    CT.close_on_tube(arm, {})
                    raise AssertionError("47.3 mm after 37.5 on the tube should stop (--strict)")
                except CT.Stopped as e:
                    assert e.kind == "grip" and "47.3" in e.why
            else:  # under GRIP_STOP_MM: a warning, and it lifts
                assert CT.close_on_tube(arm, {}) == 47.3
                assert said and said[-1][0] == "warn" and "47.3" in said[-1][1], said
            if not strict:  # 19.8 mm wider (2026-12-10, leg 9): past GRIP_STOP_MM too
                try:
                    CT.close_on_tube(arm, {})
                    raise AssertionError("57.3 mm after 37.5 on the tube should stop")
                except CT.Stopped as e:
                    assert e.kind == "grip" and "57.3" in e.why
            arm.moves = [{"peak": [0.3, 2.4, 1.4, 0.7, 1.0, 0.8]}]  # leg 2's push
            CT.check_push(arm)
            for peak in ([0.2, 2.6, 1.4, 0.7, 0.9, 0.7], [0.2, 2.4, 1.4, 0.6, 0.9, 0.7]):
                arm.moves = [{"peak": peak}]  # legs 4, 6
                CT.check_push(arm)
            said.clear()
            arm.moves = [{"peak": [0.6, 4.6, 2.2, 1.9, 4.4, 0.4]}]  # leg 8's, onto the clip
            try:
                CT.check_push(arm)
                assert not strict, "leg 8's push should stop with --strict"
                assert said and "J2 4.6" in said[-1][1] and "J5 4.4" in said[-1][1], said
            except CT.Stopped as e:
                assert strict and e.kind == "push" and "J2 4.6" in e.why and "J5 4.4" in e.why
            arm.moves = [{"peak": [0.6, 7.0, 2.2, 1.9, 5.5, 0.4]}]  # far harder: stops either way
            try:
                CT.check_push(arm)
                raise AssertionError("a push 4.6 A over the first should stop")
            except CT.Stopped as e:
                assert e.kind == "push" and "J2 7.0" in e.why
    finally:
        CT.STRICT, CT.EVENTS = False, keep


def test_cycle_test_relaxed_moves_warn_at_the_old_limits_and_stop_at_the_new():
    """Arm.relax (cycle_test.py's long runs): a current jump past SPIKE_A only warns, one past
    SPIKE_STOP_A stops; a gap in the arm's feedback warns past FEEDBACK_WARN_S and is a fault
    past FEEDBACK_STOP_S (Up_and_Down's 0.5 s everywhere else)."""
    import time
    import arm as A
    import auger_test as T
    cell = sim.SimCell("1")
    arm = A.connect(True, cell)
    keep_stale, said = A.UD.STALE_S, []
    try:
        arm.start()
        arm.relax(said.append)
        plan = T.Plan(cell.holder, cell.box, arm.ready)
        base = cell.piper._currents

        def bumped(extra):
            t0 = time.time()

            def currents():
                amps = base()
                if time.time() - t0 > 1.0:
                    amps[3] += extra  # J4 steps up, as if something leant on the wrist
                return amps
            return currents
        cell.piper._currents = bumped(1.6)
        assert arm.follow(plan.to_pick, "above the auger") is None
        assert said and "J4's current jumped 1.6 A" in said[-1], said
        cell.piper._currents = base
        assert arm.go(arm.ready, "back to READY") is None
        cell.piper._currents = bumped(3.5)
        result = arm.follow(plan.to_pick, "above the auger")
        assert result and result[0] == "stuck" and "spike: J4" in result[1], result
        cell.piper._currents = base
        assert arm.go(arm.ready, "back to READY") is None
        said.clear()
        cell.piper.fault_at = time.time() + 1.0  # the feedback stops 1 s into the move
        result = arm.follow(plan.to_pick, "above the auger")
        assert result and result[0] == "fault" and "no joint feedback for 2." in result[1], result
        assert said and "no joint feedback for" in said[-1], said
    finally:
        A.UD.STALE_S = keep_stale
        cell.piper.close()


def test_cycle_test_doesnt_push_an_empty_gripper_into_the_clips():
    """Fingers that shut on nothing in the box (the auger isn't there: say a pull left it in the
    clips) only warn, but the leg then doesn't push them down into the clips: it opens above
    them and rises to where the next leg starts."""
    from types import SimpleNamespace
    import cycle_test as CT

    class FakeArm:
        shut_mm, moves = 34.3, []

        def __init__(self):
            self.steps = []

        def follow(self, path, label, mm_s=None, contact=False):
            self.steps.append(label)

        def gripper_to(self, mm):
            return 34.4

        def gripper_mm(self):
            return 34.4

        def joints(self):
            return [0.0] * 6

    q = [[0.0] * 6, [1.0] * 6]
    plan = SimpleNamespace(**{k: q for k in ("to_box_auger", "down_box_fast", "down_box_slow",
                                             "lift_box", "lift_box_fast", "swing_back",
                                             "lower_clips", "push_in", "rise_clips")})
    said, keep = [], CT.EVENTS
    CT.EVENTS = lambda text, level="warn": said.append(text)
    try:
        arm, leg = FakeArm(), {}
        CT.leg_in(arm, plan, None, leg)
        assert "push into the clips" not in arm.steps and arm.steps[-1] == "up from over the clips"
        assert leg["released_utc"] and any("not pushing" in t for t in said), said
        assert any("closed on nothing in the box" in t for t in said), said
    finally:
        CT.EVENTS = keep


def test_cycle_test_video_starts_a_new_file_each_hour_and_after_a_stop():
    """cycle_test.Video.keep_going, between legs: a new file once the one being written is
    settings.VIDEO_FILE_HOURS old, or if the recorder stopped; none when the SD card is nearly
    full (the test finishes at DISK_FLOOR_GB)."""
    import time
    import cycle_test as CT

    class Proc:
        def __init__(self, alive):
            self.alive = alive

        def poll(self):
            return None if self.alive else 1

    calls, said, keep = [], [], CT.EVENTS
    CT.EVENTS = lambda text, level="warn": said.append(text)
    try:
        v = CT.Video(tempfile.mkdtemp())
        v.stop = lambda: calls.append("stop")
        v.start = lambda: calls.append("start") or True
        v.proc, v.started = Proc(True), time.time() - 600
        v.keep_going(10.0)
        assert calls == []
        v.started = time.time() - S.VIDEO_FILE_HOURS * 3600 - 1
        v.keep_going(10.0)
        assert calls == ["stop", "start"]
        calls.clear()
        v.started = time.time() - S.VIDEO_FILE_HOURS * 3600 - 1
        v.keep_going(S.DISK_FLOOR_GB + 1.0)
        assert calls == [] and "GB left" in said[-1]
        v.proc = Proc(False)
        v.keep_going(10.0)
        assert calls == ["stop", "start"] and "stopped" in said[-1]
    finally:
        CT.EVENTS = keep


def test_cycle_test_speeds_scale_the_legs_only():
    """cycle_test.py --speeds (jss265, 2026-12-11): "1.5:2,2:2,3:2" is 2 cycles at each factor,
    12 legs; each factor multiplies the four speeds, the arm's own cap goes up only over 2x (and
    again over 4x), the spike check's window shrinks with the factor, and set_speed(1) puts every
    one back as settings.py has it."""
    import cycle_test as CT
    blocks = CT.parse_speeds("1.5:2,2:2,3:2")
    assert blocks == [(1.5, 2), (2.0, 2), (3.0, 2)]
    assert [CT.speed_for(blocks, c) for c in range(1, 8)] == [1.5, 1.5, 2.0, 2.0, 3.0, 3.0, None]
    assert CT.speed_for([], 99) == 1.0
    assert CT.parse_speeds("5.15:2,10.3:2,15.45:2,20.6:2")[-1] == (20.6, 2)  # (jss265, 2026-12-12)
    for bad in ("22:2", "0.1:2", "2:0", "x"):
        try:
            CT.parse_speeds(bad)
            raise AssertionError(f"{bad!r} was accepted")
        except ValueError:
            pass
    base = (S.MOVE_MM_S, S.APPROACH_MM_S, S.PULL_MM_S, S.JOINT_DEG_S, S.SPEED_PERCENT)
    window = S.SPIKE_WINDOW_S
    try:
        CT.set_speed(2.0)
        assert (S.MOVE_MM_S, S.APPROACH_MM_S, S.PULL_MM_S, S.JOINT_DEG_S) == \
            tuple(2 * v for v in base[:4]) and S.SPEED_PERCENT == base[4]
        CT.set_speed(3.0)
        assert S.MOVE_MM_S == 3 * base[0] and S.SPEED_PERCENT == S.SPEED_PERCENT_FAST
        assert abs(S.SPIKE_WINDOW_S - window / 3) < 1e-9  # the spike check keeps up
        CT.set_speed(20.6)
        assert S.SPEED_PERCENT == S.SPEED_PERCENT_FASTEST and \
            S.SPIKE_WINDOW_S == S.SPIKE_WINDOW_MIN_S
    finally:
        CT.set_speed(1.0)
    assert (S.MOVE_MM_S, S.APPROACH_MM_S, S.PULL_MM_S, S.JOINT_DEG_S, S.SPEED_PERCENT) == base
    assert S.SPIKE_WINDOW_S == window
    # --pause-to-zero-at 20.6: the 1 s pauses shrink to none at 100% (jss265, 2026-12-12)
    assert [round(CT.pause_s("box", k, 20.6), 3) for k in (5.15, 10.3, 15.45, 20.6)] == \
        [0.75, 0.5, 0.25, 0.0] and CT.pause_s("clips", 3.0) == S.CLIPS_PAUSE_S
    # --arm-accel reads a bend over 60 ms: less than over 20 ms, the same on a straight line
    bend = [[0, 0, 0, 0, 0, 0], [10, 0, 0, 0, 0, 0], [10, 10, 0, 0, 0, 0]]
    assert CT.A.peak_accel(bend, 1.0, 3) < CT.A.peak_accel(bend, 1.0, 1) / 2
    line = [[0, 0, 0, 0, 0, 0], [20, 0, 0, 0, 0, 0]]
    assert abs(CT.A.peak_accel(line, 2.0, 3) - CT.A.peak_accel(line, 2.0, 1)) < 2.0


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"PASS {name}", flush=True)
            except Exception as e:  # noqa: BLE001
                failed += 1
                print(f"FAIL {name}: {e!r}", flush=True)
    sys.exit(1 if failed else 0)
