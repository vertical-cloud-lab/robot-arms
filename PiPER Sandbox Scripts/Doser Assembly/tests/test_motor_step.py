#!/usr/bin/env python3
"""Tests for the decks (decks.py), the motor step (motor_step.py) and the clip pressed on while
held (deck C), with no arm: the numbers each deck sets and puts back, the motor's places and the
checks on its plan, and whole sessions (teach, then runs) against the simulated arm with the
motor cell (sim_motor.py) and the clip cell (sim_clip.py). About 6 minutes: the simulated arm
moves in real time.

    python tests/test_motor_step.py        # or: python -m pytest tests/
"""
import contextlib
import io
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import clip_step  # noqa: E402
import motor_step  # noqa: E402
import poses as P  # noqa: E402
from poses import C, K, M, S  # noqa: E402

READY = K.UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.3, S.PARK_J6_DEG])


def quiet(fn, *a, **k):
    """Run fn with its printing captured; return (result, the text)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = fn(*a, **k)
    return out, buf.getvalue()


_OUTER = []


@contextlib.contextmanager
def deck(name):
    """This deck's numbers for the block, then the deck before it (after the outermost block:
    whatever clip_settings.DECK, or CLIP_DECK, says)."""
    _OUTER.append(C.DECK)
    P.use_deck(name)
    try:
        yield
    finally:
        before = _OUTER.pop()
        P.use_deck(before if _OUTER else None)


def save_at(store, name, place, holding=True, gripper=62.9):
    q = P.solve(None, place[:3], place[3])
    rec = P.record(name, q, q, [0] * 6, gripper, True)
    rec["holding"] = holding
    store.save(name, rec)


# ---------------------------------------------------------------- decks.py
def test_decks_set_their_numbers_and_put_them_back():
    with deck("C"):
        assert C.DECK == "C" and C.PRESS_HELD and C.CLIP_TAB_MM == (16.0, 6.0, 12.0)
        assert "auger holder" in S.KEEP_OUT_BOXES and M.CRADLE_EXPECTED and M.SLOT_EXPECTED
    with deck("a"):
        assert C.DECK == "A" and C.TRAVEL_Z_MM == 87.0 and not C.PRESS_HELD
    with deck(""):
        assert C.DECK == "" and C.TRAVEL_Z_MM == 88.0 and not C.PRESS_HELD
        assert "auger holder" not in S.KEEP_OUT_BOXES and M.CRADLE_EXPECTED is None
        assert P.motor_places() == {}
        with deck("B"):
            assert C.WALL_EXPECTED == (172.9, 184.7, -27.0)
        try:
            P.use_deck("D")
            raise AssertionError("expected ValueError")
        except ValueError as e:
            assert "'D'" in str(e)
        assert C.DECK == ""  # a refused deck changes nothing


# ---------------------------------------------------------------- the motor's places and plan
def test_motor_places_on_every_deck():
    """Each deck's cradle and let-go places: the heights from motor_settings, the let-go 0.5 mm
    back from the seat (away from the wall), and straight down there and at the travel height
    passes every check."""
    for name in "CAB":
        with deck(name):
            places = P.motor_places()
            x, y, z, yaw = places["cradle"]
            assert abs(z - (M.CRADLE_FLOOR_MM + 11.6)) < 1e-9 and (x, y, yaw) == M.CRADLE_EXPECTED
            x, y, z, yaw = places["slot"]
            assert abs(z - (C.WALL_BASE_MM + M.RAIL_TOP_MM + M.LET_GO_GAP_MM + 11.6)) < 1e-9
            wx, wy = C.WALL_EXPECTED[:2]
            sx, sy = M.SLOT_EXPECTED[:2]
            back = math.hypot(x - wx, y - wy) - math.hypot(sx - wx, sy - wy)
            assert abs(back - M.LET_GO_BACK_MM) < 1e-6, (name, back)
            for x, y, z, yaw in places.values():
                q = P.solve(None, [x, y, z], yaw)
                top = P.solve(q, [x, y, M.TRAVEL_Z_MM], yaw)
                assert P.checks(q, P.motor_below_tcp()) == [] and P.checks(top) == [], name


def test_motor_plan_refuses_what_it_cant_do_safely():
    with deck("C"), tempfile.TemporaryDirectory() as d:
        store = P.Poses(os.path.join(d, "poses.json"))
        try:
            motor_step.Plan(store, READY)
            raise AssertionError("expected PlanError")
        except motor_step.PlanError as e:
            assert "no saved motor_pick or motor_release" in str(e)
        places = P.motor_places()
        save_at(store, "motor_pick", places["cradle"], holding=False)
        save_at(store, "motor_release", places["slot"])
        try:
            motor_step.Plan(store, READY)
            raise AssertionError("expected PlanError")
        except motor_step.PlanError as e:
            assert "not closed on the motor" in str(e)
        save_at(store, "motor_pick", places["cradle"])
        plan = motor_step.Plan(store, READY)
        # never climbs on the way down (the slow part starts at the travel height if lower)
        for path in (plan.down_pick + plan.onto_pick, plan.down_rel + plan.onto_rel):
            z = [P.tcp(q)[2] for q in path]
            assert all(b <= a + 1e-6 for a, b in zip(z, z[1:]))
        # slow from 3 mm before the tips reach the motor's top, and past the wall's top
        top_of_motor = places["cradle"][2] + M.MOTOR_W_MM - P.motor_below_tcp()
        assert P.tcp(plan.onto_pick[0])[2] >= top_of_motor + 6.0 + 3.0 - 0.7
        wall_top = C.WALL_BASE_MM + C.WALL_TOP_MM
        assert P.tcp(plan.onto_rel[0])[2] - P.motor_below_tcp() >= wall_top + 2.9 or \
            len(plan.down_rel) == 1
        # a pose taught on another deck points at that deck's spots: refused
        with deck("A"):
            try:
                motor_step.Plan(store, READY)
                raise AssertionError("expected PlanError")
            except motor_step.PlanError as e:
                assert "taught on deck C" in str(e), e
        assert C.DECK == "C"  # and back to C after the inner block
        motor_step.Plan(store, READY)
        old = M.TRAVEL_Z_MM
        try:  # carried too low, the motor's underside would skim the plate's wall
            M.TRAVEL_Z_MM = 70.0
            motor_step.Plan(store, READY)
            raise AssertionError("expected PlanError")
        except motor_step.PlanError as e:
            assert "over the plate's wall" in str(e), e
        finally:
            M.TRAVEL_Z_MM = old


def test_motor_step_needs_a_deck_and_guards_the_real_poses():
    with deck(""):
        rc, out = quiet(motor_step.main, ["--poses", "/nonexistent/poses.json"])
        assert rc == 0 and "places: none: set clip_settings.DECK" in out, out
        try:
            quiet(motor_step.main, ["teach", "--go", "--dry-run", "--poses", "/tmp/x.json"])
            raise AssertionError("expected SystemExit")
        except SystemExit as e:
            assert "clip_settings.DECK is" in str(e), e
    with deck("C"):
        try:
            quiet(motor_step.main, ["teach", "--dry-run", "--go"])
            raise AssertionError("expected SystemExit")
        except SystemExit as e:
            assert "real poses.json" in str(e)
        # On the real arm the deck comes only from clip_settings.DECK, never CLIP_DECK.
        before = os.environ.get("CLIP_DECK")
        os.environ["CLIP_DECK"] = "C"
        try:
            for main in (motor_step.main, clip_step.main):
                try:
                    quiet(main, ["run", "--go", "--poses", "/nonexistent/poses.json"])
                    raise AssertionError("expected SystemExit")
                except SystemExit as e:
                    assert "CLIP_DECK is set" in str(e), e
        finally:
            if before is None:
                del os.environ["CLIP_DECK"]
            else:
                os.environ["CLIP_DECK"] = before


def test_a_run_nobody_saw_is_not_graded():
    """--yes on the real arm: a run that ended without a snag is left ungraded, not called an A, and
    goes to the trials database as success with a note, as a cycle leg does."""
    import argparse
    import csv as csv_
    with tempfile.TemporaryDirectory() as d:
        args = argparse.Namespace(yes=True, dry_run=False, results=d)
        rec = {"run": 1, "session": "s", "time_utc": "t", "deck": "C", "seconds": 48.0}
        assert motor_step.grade(rec, args) == "" and rec["unseen"] and "not seen" in rec["note"]
        motor_step.log(rec, args)
        with open(os.path.join(d, "runs.csv"), newline="") as f:
            row = next(csv_.DictReader(f))
        assert row["grade"] == "" and row["suggested"] == "A" and row["deck"] == "C", row

        class Session:
            def attempt(self, **kw):
                self.kw = kw
        db = Session()
        motor_step.trials_attempt(db, rec, 0.0)
        assert db.kw["outcome"] == "success" and "not seen" in db.kw["notes"], db.kw
        # a dry run still takes the simulated cell's word, and a snag is still an F
        dry = argparse.Namespace(yes=True, dry_run=True, results=d)
        assert motor_step.grade({"run": 2, "sim_motor": "seated"}, dry) == "A"
        assert motor_step.grade({"run": 3, "stuck": True, "why": "snag"}, args) == "F"


def test_a_grip_on_the_leads_grommet_is_caught():
    """The motor's leads leave a side face through a grommet 3 mm proud, 1.4 mm past the sleeves'
    back edges when centred: a sleeve closed on it reads 3 mm wide. Teaching warns; a run refuses."""
    shut = 34.7
    assert motor_step.grip_problem(shut + M.MOTOR_W_MM, shut) == ""
    assert motor_step.grip_problem(shut + M.MOTOR_W_MM + 1.4, shut) == ""
    assert "grommet" in motor_step.grip_problem(shut + M.MOTOR_W_MM + 3.0, shut)

    class Arm:
        shut_mm, ready = shut, READY

        def gripper_to(self, mm, effort):
            return shut + M.MOTOR_W_MM + 3.0

        def gripper_mm(self):
            return shut + M.MOTOR_W_MM + 3.0
    with deck("C"), tempfile.TemporaryDirectory() as d:
        said = []
        t = motor_step.teacher(Arm(), P.Poses(os.path.join(d, "poses.json")), None,
                               type("A", (), {"dry_run": True})(), None)
        t.out = said.append
        t.grip()
        assert t.holding and "CHECK:" in said[-1] and "grommet" in said[-1], said
        said.clear()
        t.grip_check = None  # the clip step's teacher: no check
        t.grip()
        assert not any("CHECK:" in s for s in said), said


# ---------------------------------------------------------------- whole sessions, deck C
def motor_teach_commands():
    """The keys a person would press against sim_motor's cell (the motor 0.9 mm out and 0.7 mm
    right of the guess, the seat 0.6 mm in, 0.8 mm left and 0.2 mm lower)."""
    places = P.motor_places()
    down_c = M.TRAVEL_Z_MM - places["cradle"][2]
    down_s = M.TRAVEL_Z_MM - places["slot"][2]
    return f"""
goto cradle
gripper 72
down {down_c - 9.9:.2f}
out 0.9
right 0.7
down 9.9
grip
save motor_pick
up {down_c:.2f}
goto slot
down {down_s - 5.45:.2f}
in 0.6
left 0.8
down 5.65
save motor_release
left 100       # refused: the fence
goto motor_pick
gripper 72
up {down_c:.2f}
done
"""


def to_wall_sim(mm):
    """--sim "slot=..." for the plate moved mm toward the wall (negative: away) after teaching,
    on top of sim_motor's own offsets."""
    x, y, z, _ = P.motor_places()["slot"]
    wx, wy = C.WALL_EXPECTED[:2]
    d = math.hypot(wx - x, wy - y)
    t = [(wx - x) / d * mm, (wy - y) / d * mm, 0.0]
    o, l = P.radial((x, y, z))
    return f"slot={-0.6 + K.dot(t, o):.4f},{0.8 + K.dot(t, l):.4f},-0.2"


def test_motor_teach_then_run_on_deck_c():
    with deck("C"), tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "teach.txt")
        with open(path, "w") as f:
            f.write(motor_teach_commands())
        common = ["--dry-run", "--go", "--yes", "--poses", os.path.join(d, "poses.json"),
                  "--results", d]
        rc, out = quiet(motor_step.main, ["teach", "--commands", path] + common)
        assert rc == 0 and "the fence is 80 mm" in out, out
        store = P.Poses(os.path.join(d, "poses.json"))
        assert store.get("motor_pick")["holding"] and store.get("motor_release")["holding"]
        import sim_motor
        cell = sim_motor.MotorCell()
        # taught where the simulated cell really is, to a few hundredths of a mm
        assert math.dist(store.get("motor_pick")["tcp"], cell.cradle[:3]) < 0.05
        assert math.dist(store.get("motor_release")["tcp"], cell.let_go[:3]) < 0.05
        rc, out = quiet(motor_step.main, ["run"] + common)
        assert rc == 0 and "run 1: A" in out and "drops onto its rails" in out, out
        # the plate 0.7 mm further from the wall than when taught: with the wall's back chamfer
        # the motor still seats; on the plate as drawn its front edge comes down on the wall
        rc, out = quiet(motor_step.main, ["run", "--sim", to_wall_sim(-0.7)] + common)
        assert rc == 0 and "run 2: A" in out, out
        rc, out = quiet(motor_step.main, ["run", "--sim", to_wall_sim(-0.7) + ";chamfer=0"]
                        + common)
        assert "run 3: F" in out and "spike" in out, out
        rows = open(os.path.join(d, "runs.csv")).read().splitlines()
        assert [r.split(",")[4] for r in rows[1:]] == ["A", "A", "F"], rows


def clip_teach_commands():
    """The keys against sim_clip's cell on deck C (the rack 1.3 mm out and 0.6 mm left of the
    guess, the wall 0.8 mm in, 1.1 mm right and 0.35 mm lower)."""
    places = P.places()
    down_r = C.TRAVEL_Z_MM - places["rack"][2]
    down_w = C.TRAVEL_Z_MM - places["wall"][2]
    return f"""
goto rack
gripper 50
out 1.3
left 0.6
down {down_r:.2f}
grip
save clip_pick
up {down_r:.2f}
goto wall
down {down_w:.2f}
in 0.8
right 1.1
down 0.35
save clip_release
goto clip_pick
gripper 50
up {down_r:.2f}
done
"""


def test_clip_pressed_on_while_held_on_deck_c():
    with deck("C"), tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "teach.txt")
        with open(path, "w") as f:
            f.write(clip_teach_commands())
        common = ["--dry-run", "--go", "--yes", "--poses", os.path.join(d, "poses.json"),
                  "--results", d]
        rc, out = quiet(clip_step.main, ["teach", "--commands", path] + common)
        assert rc == 0, out
        plan = clip_step.Plan(P.Poses(os.path.join(d, "poses.json")), READY)
        z = [P.tcp(q)[2] for q in plan.down_rel + plan.onto_rel]  # no climb before the let-go
        assert all(b <= a + 1e-6 for a, b in zip(z, z[1:])) and z[0] <= C.TRAVEL_Z_MM + 1e-6
        try:
            quiet(clip_step.main, ["run", "--until", "ease"] + common)
            raise AssertionError("expected SystemExit")
        except SystemExit as e:
            assert "PRESS_HELD" in str(e)
        rc, out = quiet(clip_step.main, ["run"] + common)
        assert rc == 0 and "through the press (PRESS_HELD): no ease" in out, out
        assert "run 1: A" in out, out


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}", flush=True)
    print(f"{len(tests)} passed")
