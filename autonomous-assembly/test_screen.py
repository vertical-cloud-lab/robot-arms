"""Tests for screen.py: python -m unittest discover -s autonomous-assembly -p 'test_*.py' (from the repo's root)."""
import copy
import unittest
from pathlib import Path

import yaml

import screen

HERE = Path(__file__).resolve().parent
CELL = yaml.safe_load((HERE / "cell" / "piper-cell.yaml").read_text())
LIM = screen.limits(CELL)


def joint(**kw):
    base = {"id": "j", "fastening": "drop_in", "insert": "down", "held_by_shape": True, "clearance_mm": 0.5,
            "lead_in_mm": 1.0, "work_height_mm": 40}
    base.update(kw)
    return screen.screen_joint(base, LIM)


class Limits(unittest.TestCase):
    def test_from_the_cell(self):
        self.assertEqual(LIM["j6_window_deg"], 90.0)
        self.assertEqual(LIM["press_n"], 15.0)
        self.assertEqual(LIM["reach_mm"], 79.0)
        self.assertEqual(LIM["grip_mm"], 62.0)
        self.assertEqual(LIM["payload_g"], 1500.0)
        self.assertEqual(LIM["bed_mm"], 180.0)

    def test_a_wider_j6_window_lets_a_half_turn_through(self):
        cell = copy.deepcopy(CELL)
        cell["arm"]["joints_deg"]["J6"]["window"] = [-90, 120]
        lim = screen.limits(cell)
        r = screen.screen_joint({"id": "cap", "fastening": "thread", "turns": 0.5, "insert": "down",
                                 "held_by_shape": True, "work_height_mm": 40}, lim)
        self.assertNotIn("turn", [f.rule for f in r.findings])


class Joints(unittest.TestCase):
    def test_a_clean_drop_in_is_arm_as_it_is(self):
        r = joint()
        self.assertEqual(r.level, "arm")
        self.assertEqual(r.missing, [])

    def test_screws_need_a_design_change(self):
        r = joint(fastening="screw", count=4)
        self.assertEqual(r.level, "redesign")
        self.assertIn("4 screws to turn", r.findings[0].why)

    def test_a_quarter_turn_bayonet_fits_j6(self):
        self.assertEqual(joint(fastening="bayonet").level, "arm")

    def test_a_thread_the_machine_turns_is_only_a_check(self):
        r = joint(fastening="thread", turns=7, driven_by="machine")
        self.assertEqual(r.level, "checks")

    def test_heat_and_plugs_go_to_a_person(self):
        self.assertEqual(joint(fastening="solder").level, "person")
        self.assertEqual(joint(fastening="connector").level, "person")
        self.assertEqual(joint(heat=True).level, "person")

    def test_hard_push_needs_a_station(self):
        self.assertEqual(joint(fastening="snap", press_n=20).level, "station")
        self.assertEqual(joint(fastening="snap", press_n=12.5).level, "arm")

    def test_not_held_by_shape_needs_a_station(self):
        self.assertEqual(joint(held_by_shape=False).level, "station")

    def test_from_below_needs_a_design_change_and_sideways_a_check(self):
        self.assertEqual(joint(insert="up").level, "redesign")
        self.assertEqual(joint(insert="side").level, "checks")
        self.assertEqual(joint(insert_angle_deg=10).level, "arm")

    def test_a_tight_fit_needs_a_lead_in(self):
        self.assertEqual(joint(clearance_mm=0.15, lead_in_mm=0).level, "checks")
        self.assertEqual(joint(clearance_mm=0.15, lead_in_mm=1.0).level, "arm")

    def test_too_high_needs_a_station(self):
        self.assertEqual(joint(work_height_mm=120).level, "station")

    def test_every_insertion_needs_a_lead_in(self):
        self.assertEqual(joint(clearance_mm=0.5, lead_in_mm=0).level, "checks")
        self.assertEqual(joint(clearance_mm=2.0, lead_in_mm=0.5).level, "checks")

    def test_a_push_too_hard_for_a_station_is_a_persons_job(self):
        self.assertEqual(joint(fastening="press_fit", press_n=100).level, "station")
        self.assertEqual(joint(fastening="press_fit", press_n=490).level, "person")
        self.assertEqual(joint(fastening="press_fit", press_n="280-490").level, "person")
        self.assertEqual(joint(fastening="press_fit", press_n=[280, 490]).level, "person")

    def test_typos_are_errors_not_passes(self):
        for kw in ({"driven_by": "Arm"}, {"insert": "Down"}, {"insert_angle_deg": -10}, {"press_n": "hard"}):
            with self.assertRaises(ValueError, msg=str(kw)):
                joint(fastening="screw", count=4, **kw)

    def test_two_hands_and_nuts(self):
        self.assertEqual(joint(two_hands=True).level, "redesign")
        self.assertEqual(joint(nut_behind=True).level, "station")
        self.assertEqual(joint(fastening="bolt_nut", nut_behind=True).level, "redesign")

    def test_missing_fields_are_listed_not_guessed(self):
        r = screen.screen_joint({"id": "x", "fastening": "snap"}, LIM)
        self.assertEqual(r.level, "arm")
        self.assertEqual(len(r.missing), 6)

    def test_unknown_fastening_is_an_error(self):
        with self.assertRaises(ValueError):
            joint(fastening="velcro")


class Parts(unittest.TestCase):
    def test_parts(self):
        rules = lambda p: [f.rule for f in screen.screen_part(p, LIM)]
        self.assertEqual(rules({"source": "printed", "size_mm": [46, 46, 250], "supports": True}), ["supports", "bed"])
        self.assertEqual(rules({"source": "printed", "size_mm": [46, 46, 175]}), [])
        self.assertEqual(rules({"source": "bought", "mass_g": 2000, "grip_width_mm": 80}), ["payload", "grip"])
        self.assertEqual(rules({"source": "bought", "rests_stably": False, "flexible": True}), ["stable", "flex"])


class Examples(unittest.TestCase):
    """The rules have to reproduce what #95 found by hand on the powder doser."""

    def screen(self, name):
        m = yaml.safe_load((HERE / "examples" / name).read_text())
        return {r.id: r.level for r in (screen.screen_joint(j, LIM) for j in m["joints"])}

    def test_the_doser_as_designed(self):
        v = self.screen("doser-193.yaml")
        self.assertEqual(sum(x == "redesign" for x in v.values()), 11)
        self.assertEqual(v["stepper-to-plate"], "redesign")
        self.assertEqual(v["hinge"], "redesign")
        self.assertEqual(v["auger-into-clips"], "station")   # PR #83's move, but 320 mm up on its legs
        self.assertEqual(v["board-soldering"], "person")
        self.assertEqual(v["wiring"], "person")

    def test_the_doser_changed_for_the_arm(self):
        v = self.screen("doser-arm.yaml")
        self.assertNotIn("redesign", v.values())
        self.assertEqual(v["stepper-into-cradle"], "arm")
        self.assertEqual(v["stepper-pinion-on"], "station")
        self.assertEqual(sorted(k for k, x in v.items() if x == "person"),
                         ["board-soldering", "servo-pinions", "wiring"])

    def test_the_report_renders(self):
        m = yaml.safe_load((HERE / "examples" / "doser-193.yaml").read_text())
        text = screen.report(m, CELL, HERE / "cell" / "piper-cell.yaml")
        self.assertIn("Screws and bolts the arm would have to turn: 37", text)
        self.assertIn("Nuts held on the far side: 29", text)


if __name__ == "__main__":
    unittest.main()


class Machines(unittest.TestCase):
    def test_a_parts_problems_count_against_its_joints(self):
        m = {"parts": [{"id": "coil", "mass_g": 2500, "flexible": True}],
             "joints": [{"id": "in", "parts": ["coil"], "fastening": "drop_in", "insert": "down", "held_by_shape": True,
                         "clearance_mm": 1, "lead_in_mm": 1, "work_height_mm": 40}]}
        results, _ = screen.screen(m, LIM)
        self.assertEqual(results[0].level, "person")
        self.assertIn("redesign", [f.level for f in results[0].findings])

    def test_an_empty_machine_file_is_an_error(self):
        with self.assertRaises(ValueError):
            screen.screen({}, LIM)

    def test_the_explanations_come_from_the_cell(self):
        cell = copy.deepcopy(CELL)
        cell["reach"]["straight_down_tip_height_mm"]["value"] = [90, 100]
        m = {"joints": [{"id": "high", "fastening": "drop_in", "insert": "down", "held_by_shape": True,
                         "clearance_mm": 1, "lead_in_mm": 1, "work_height_mm": 150}]}
        text = screen.report(m, cell, HERE / "cell" / "piper-cell.yaml")
        self.assertIn("about 90-100 mm above the table", text)
