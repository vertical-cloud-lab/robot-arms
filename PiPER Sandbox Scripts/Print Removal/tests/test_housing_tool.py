"""jog.py with the housing as a tool, on the simulated arm (issue 119, 2026-12-30 18:13 UTC).

    python3 -m unittest tests/test_housing_tool.py -v      (from the Print Removal folder)

Pick the housing up off the table (target housing: its box leaves the checks), check that its
mesh then moves with the tool in the checks (the lowest point is the housing's, the keep-outs
refuse it), take it to the reach found for clip 2, and set it down again (its box comes back
where it was let go).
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


class HousingTool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        J.CMD_FILE = os.path.join(cls.tmp.name, "cmd")
        J.STATUS_FILE = os.path.join(cls.tmp.name, "status.json")
        cls.raw = SimPiper()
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
                print(f"  #{cls.n} {text}: {st['result'][:160]} | low {st['low_tip_over_plate_mm']}"
                      f" sleeve {st['low_sleeve_over_plate_mm']} held {st['held']}")
                return st
            time.sleep(0.05)
        raise AssertionError(f"timeout on {text!r}")

    def test_pick_carry_reach_set_down(self):
        c = self.cmd
        c("gone clip1")
        hx, hy, hyaw = self.jog.housing_pose
        # the grip spot: mesh Y 100 on the wall's middle (the flat stretch between the pads)
        import math
        u = (math.cos(math.radians(hyaw)), math.sin(math.radians(hyaw)))
        w = (u[1], -u[0])
        gx, gy = hx + 1.5 * w[0] + 10.0 * u[0], hy + 1.5 * w[1] + 10.0 * u[1]
        self.assertTrue(c("open 97")["result"].startswith("gripper"))
        # without target housing, going down onto it is refused (its box is a keep-out)
        st = c(f"to {gx:.1f} {gy:.1f} 110 -51.5")
        self.assertEqual(st["result"], "done", st["result"])
        st = c("rel 0 0 -95")
        self.assertTrue(st["result"].startswith("refused") and "housing" in st["result"], st["result"])
        st = c("target housing")
        self.assertIn("target: housing", st["result"])
        st = c("rel 0 0 -95")
        self.assertEqual(st["result"], "done", st["result"])
        st = c("grip 35 1.5 3")
        self.assertIn("SQUEEZING", st["result"])
        self.assertEqual(st["held"], "housing")
        self.assertFalse(st["housing_on_table"])
        # the housing hangs below the sleeves: the lowest point is now the housing's
        self.assertLess(st["low_tip_over_plate_mm"], st["low_sleeve_over_plate_mm"] - 5)
        st = c("target clip2")
        self.assertIn("target: clip2", st["result"])
        st = c("rel 0 0 80")
        self.assertEqual(st["result"], "done", st["result"])
        st = c("status")
        st = c(f"to {st['tcp'][0]:.1f} {st['tcp'][1]:.1f} 220")   # straight up, joint-interpolated
        self.assertEqual(st["result"], "done", st["result"])
        self.assertEqual(st["result"], "done", st["result"])
        # over to the reach found for clip 2: over the front of the plate first (the gantry's
        # keep-out blocks coming in high), then in 10 mm steps
        st = c("to 285 -275 175 -5")
        self.assertEqual(st["result"], "done", st["result"])
        st = c("plateat -8.2")
        import math as m
        for _ in range(30):
            st = c("status")
            d = [254 - st["tcp"][0], -336 - st["tcp"][1], 103 - st["tcp"][2]]
            L = m.sqrt(sum(v * v for v in d))
            if L < 1.0:
                break
            k = min(1.0, 9.9 / L)
            st = c("rel " + " ".join(f"{v * k:.2f}" for v in d))
            if st["result"] != "done":
                break
        print("  reached", st["tcp"], st["low_tip_over_plate_mm"], st["result"])
        # coming straight in from the front, the housing's far end arrives over clip 2: lowering
        # it there is refused (a held part never presses down on a target clip)
        self.assertIn("held part", st["result"])
        self.assertIn("clip 2", st["result"])
        # toward the Z column: refused within a few steps (the housing keeps the column's margin)
        bad = [c("prel 0 10 0")["result"] for _ in range(8)]
        self.assertTrue(any(b.startswith("refused") for b in bad), bad)
        # back up and away, set it down on the table
        for _ in range(8):
            st = c("rel 3 6 7")
        st = c("to 250 -20 150 -51.5")
        self.assertEqual(st["result"], "done", st["result"])
        st = c("open 97")
        self.assertTrue(st["housing_on_table"])
        self.assertIsNone(st["held"])
        box = self.jog.housing_box
        self.assertLess(box[0], 260)


if __name__ == "__main__":
    unittest.main()
