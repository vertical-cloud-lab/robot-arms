"""jog.py's touch, plateat and sweep on the simulated arm, with a simulated plate (issue 119,
2026-12-30 15:51 UTC).

    python3 -m unittest tests/test_touch_sweep.py -v      (from the Print Removal folder)

The simulated plate sits SIM_PLATE_MM below the modelled one (the real sleeves seemed higher
than the model): a command that would put the lowest sleeve tip under it is not followed (the
arm stays where the plate stops it), and J2 and J3 draw 0.3 A more per mm it is pushed into
it. touch must stop on it within a step, back off, and never go deeper than the limit; sweep
must hold the lowest tip's height along a long stroke.
"""
import json
import os
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "Arm Control"))

import jog as J  # noqa: E402
import pr_arm as A  # noqa: E402
import pr_kin as K  # noqa: E402
import pr_settings as S  # noqa: E402
from remove_parts import SimPiper  # noqa: E402

SIM_PLATE_MM = -6.0
PLATE = [SIM_PLATE_MM]   # the simulated plate now (test 2 lowers it)


def gap_now(raw):
    return max(raw.grip - S.GRIPPER_CLOSED_READING_MM, 0.0)


def with_plate(raw, plate_mm):
    """Make the simulated arm stop on a plate plate_mm above the modelled one."""
    orig_ctrl, orig_cur = raw.JointCtrl, raw._currents
    raw.pressed_mm = 0.0
    raw.deepest_cmd = 99.0

    x0, y0, _, x1, y1, _ = S.BED_BOX

    def low(mdeg):  # the lowest sleeve tip over the bed, mm over the modelled plate
        q = [v / 1000 for v in mdeg]
        zs = [p[2] for n, p, _ in K.body_points(q, gap_now(raw))
              if n == "sleeve tip" and x0 <= p[0] <= x1 and y0 <= p[1] <= y1]
        return min(zs) - S.PLATE_TOP_Z if zs else 99.0

    def ctrl(*mdeg):
        lo = low(mdeg)
        plate_mm = PLATE[0]
        raw.deepest_cmd = min(raw.deepest_cmd, lo)
        raw.pressed_mm = max(0.0, plate_mm - lo)
        if lo < plate_mm:
            return None  # the plate is in the way: the arm stays where it is
        return orig_ctrl(*mdeg)

    def cur():
        a = orig_cur()
        if not raw.enabled:
            return a
        a[1] += 0.3 * raw.pressed_mm * (1 if a[1] >= 0 else -1)
        a[2] += 0.3 * raw.pressed_mm * (1 if a[2] >= 0 else -1)
        return a

    raw.JointCtrl, raw._currents = ctrl, cur
    return raw


class TouchSweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        J.CMD_FILE = os.path.join(cls.tmp.name, "cmd")
        J.STATUS_FILE = os.path.join(cls.tmp.name, "status.json")
        cls.raw = with_plate(SimPiper(), SIM_PLATE_MM)
        A.UD.wait_for_feedback(cls.raw)
        cls.arm = A.Arm(cls.raw, None)
        cls.jog = J.Jog(cls.arm, None, J.load_mesh(), True, cls.raw)
        cls.arm.start()
        cls.n = 0
        threading.Thread(target=cls.jog.loop, daemon=True).start()
        time.sleep(0.5)

    @classmethod
    def cmd(cls, text, timeout=240):
        cls.n += 1
        with open(J.CMD_FILE + ".tmp", "w") as f:
            f.write(f"{cls.n} {text}\n")
        os.replace(J.CMD_FILE + ".tmp", J.CMD_FILE)
        t0 = time.time()
        while time.time() - t0 < timeout:
            try:
                st = json.load(open(J.STATUS_FILE))
            except (OSError, ValueError):
                st = None
            if st and st.get("n") == cls.n:
                print(f"  #{cls.n} {text}: {st['result'][:150]} | low tip {st['low_tip_over_plate_mm']}")
                return st
            time.sleep(0.05)
        raise AssertionError(f"timeout on {text!r}")

    def test_1_touch_then_sweep(self):
        c = self.cmd
        self.assertTrue(c("open 38.5")["result"].startswith("gripper"))
        c("target both")
        self.assertEqual(c("joint 1 -40")["result"], "done")
        st = c("pto 65 70 75 -20")
        self.assertEqual(st["result"], "done", st["result"])
        while st["low_tip_over_plate_mm"] > 4.0:
            st = c(f"prel 0 0 {-min(10.0, st['low_tip_over_plate_mm'] - 3.0):.2f}")
            self.assertEqual(st["result"], "done", st["result"])
        # under 1.5 mm over the model: refused for ordinary moves
        self.assertTrue(c("prel 0 0 -1")["result"].startswith("refused"))
        # touch: 10 mm at most, 0.5 mm steps; the plate is at -6
        st = c("touch 10 0.5")
        self.assertTrue(st["result"].startswith("CONTACT"), st["result"])
        contact = st["touch_contact"]["meas_low_tip"]   # where the tip stopped: the plate
        self.assertAlmostEqual(contact, SIM_PLATE_MM, delta=0.3)
        self.assertGreaterEqual(st["touch_contact"]["cmd_low_tip"], SIM_PLATE_MM - 1.6)
        self.assertGreater(self.raw.deepest_cmd, SIM_PLATE_MM - 1.6)
        self.assertGreater(st["low_tip_over_plate_mm"], contact + 0.9, "didn't back off")
        TouchSweep.contact = contact
        # repeat from just above: the same height
        st = c("touch 4 0.25")
        self.assertTrue(st["result"].startswith("CONTACT"), st["result"])
        self.assertAlmostEqual(st["touch_contact"]["meas_low_tip"], contact, delta=0.3)
        # a touch can't go below TOUCH_MAX_BELOW_MODEL_MM, nor more than 10 mm, nor 1+ mm steps
        self.assertTrue(c("touch 11 0.5")["result"].startswith("refused"))
        self.assertTrue(c("touch 5 1.5")["result"].startswith("refused"))
        # sweep at the found plate + 1.5
        c(f"plateat {contact:.2f}")
        st = c("status")
        st = c(f"prel 0 0 {-(st['low_tip_over_plate_mm'] - (contact + 1.5)):.2f}")
        self.assertEqual(st["result"], "done", st["result"])
        z0 = st["low_tip_over_plate_mm"]
        st = c("sweep 40 0")
        self.assertEqual(st["result"], "done", st["result"])
        self.assertAlmostEqual(st["low_tip_over_plate_mm"], z0, delta=0.4)
        self.assertTrue(c("sweep 90 0")["result"].startswith("refused"))
        # under the found plate + 0.5: refused
        self.assertTrue(c("prel 0 0 -1.5")["result"].startswith("refused"))
        # the plain push sinks; the sweep doesn't (record both)
        print(f"  contact at {contact} (sim plate {SIM_PLATE_MM}); sweep held {z0} -> "
              f"{st['low_tip_over_plate_mm']}")

    def test_2_no_plate_stops_at_limit(self):
        """With the plate further down than the limit allows, touch stops at the limit."""
        c = self.cmd
        st = c("status")
        self.raw.deepest_cmd = 99.0
        PLATE[0] = -40.0   # nothing to touch: the simulated plate out of reach
        self.addCleanup(PLATE.__setitem__, 0, SIM_PLATE_MM)
        for _ in range(3):
            st = c("touch 10 1.0")
            if not st["result"].startswith("CONTACT"):
                break
        self.assertGreaterEqual(self.raw.deepest_cmd, -J.TOUCH_MAX_BELOW_MODEL_MM - 0.01)


if __name__ == "__main__":
    unittest.main()
