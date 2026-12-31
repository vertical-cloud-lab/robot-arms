"""remove_parts.py --dry-run: the whole program on the simulated arm, driven through its gate.

    python3 -m unittest tests/test_remove_parts.py -v      (from the Print Removal folder; ~8 min)

The simulated arm moves in real time at the planned speeds, so this is slow. It covers the parts
of the program that only run when something goes off plan:
- a grasp shift over the limit (10 mm in total) is refused, and so is one that fails the plan
  (toward +X the carry to the table would need J5 past 69);
- a shift at the gate over the part re-plans, re-checks, moves over, and the same step waits
  again under the next number;
- "park" backs out the way the arm really came, shift included, and parks;
- a grip with nothing between the sleeves (tests/sim_miss.py) is a miss: they open where they
  are and the grip gate waits again, where a shift moves the grasp; still the same try.
"""
import os
import re
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def read(path):
    with open(path) as f:
        return f.read()


class GatedDryRun(unittest.TestCase):
    def test_shift_then_park_backs_out(self):
        with tempfile.TemporaryDirectory() as d:
            gate, log_path = os.path.join(d, "gate"), os.path.join(d, "log")
            with open(log_path, "w") as log:
                proc = subprocess.Popen([sys.executable, "-u", os.path.join(ROOT, "remove_parts.py"),
                                         "--dry-run", "--gate", "--gate-file", gate],
                                        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            try:
                def wait_for(text, timeout=300):
                    t0 = time.time()
                    while time.time() - t0 < timeout and proc.poll() is None:
                        if text in read(log_path):
                            return
                        time.sleep(0.2)
                    if text not in read(log_path):
                        self.fail(f"never saw {text!r}:\n" + read(log_path)[-3000:])

                def write(words):
                    time.sleep(0.3)
                    with open(gate, "w") as f:
                        f.write(words + "\n")

                for text, words in (("STEP 1 next", "go 1"), ("STEP 2 next", "go 2"),
                                    ("STEP 3 next", "go 3 shift 8 8")):  # 11.3 mm in total
                    wait_for(text)
                    write(words)
                wait_for("mm in total: refused")
                # toward +X the carry to the table needs J5 past 69: refused, not a crash
                write("go 3 shift 3 -2")
                wait_for("shifted (+3, -2) mm: refused, it fails a check")
                wait_for("STEP 4 next: down in front of housing")
                write("go 4 shift -3 2")
                wait_for("grasp shifted (-3.0, +2.0) mm")
                wait_for("STEP 5 next: down in front of housing")
                write("go 5")
                wait_for("STEP 6 next: along housing")
                write("park")
                self.assertEqual(proc.wait(timeout=300), 2)  # 2: parked before finishing
            finally:
                if proc.poll() is None:
                    proc.kill()
            out = read(log_path)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("SNAG", out)
        self.assertIn("shift over housing", out)
        self.assertIn("back: down in front of housing", out)
        # backing out over "above" includes the move over, so it's longer than the way in
        way_in = float(re.search(r"^above housing: (\d+) mm", out, re.M).group(1))
        way_out = float(re.search(r"^back: above housing: (\d+) mm", out, re.M).group(1))
        self.assertGreater(way_out, way_in)
        self.assertIn("disabled; settled", out)

    def test_missed_grip_backs_out(self):
        """Nothing between the sleeves at the grip (tests/sim_miss.py): they close to their
        target and the gripper reads no squeeze, which is a miss, not a grip. In a gated run the
        sleeves open where they are and the grip gate waits again (Sterling's "don't reset"): a
        shift there re-plans and moves at the grasp, the grip runs again (a miss again), and
        "park" then backs out the way it really came and parks."""
        with tempfile.TemporaryDirectory() as d:
            gate, log_path = os.path.join(d, "gate"), os.path.join(d, "log")
            with open(log_path, "w") as log:
                proc = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "sim_miss.py"),
                                         "--dry-run", "--gate", "--gate-file", gate],
                                        cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
            try:
                def wait_for(text, timeout=300):
                    t0 = time.time()
                    while time.time() - t0 < timeout and proc.poll() is None:
                        if text in read(log_path):
                            return
                        time.sleep(0.2)
                    if text not in read(log_path):
                        self.fail(f"never saw {text!r}:\n" + read(log_path)[-3000:])

                def write(words):
                    time.sleep(0.3)
                    with open(gate, "w") as f:
                        f.write(words + "\n")

                for text, words in (("STEP 1 next", "go 1"), ("STEP 2 next", "go 2"),
                                    ("STEP 3 next", "go 3"), ("STEP 4 next", "go 4"),
                                    ("STEP 5 next: grip housing", "go 5")):
                    wait_for(text)
                    write(words)
                wait_for("housing: missed (no squeeze")
                wait_for("STEP 6 next: grip housing again, after a miss (regrip 1 of 3)")
                write("go 6 shift -2 1")
                wait_for("grasp shifted (-2.0, +1.0) mm")
                wait_for("STEP 7 next: grip housing again")
                write("go 7")
                wait_for("regrip 2 of 3, the same try")
                wait_for("STEP 8 next: grip housing again")
                write("park")
                self.assertEqual(proc.wait(timeout=300), 2)
            finally:
                if proc.poll() is None:
                    proc.kill()
            out = read(log_path)
        self.assertNotIn("Traceback", out)
        self.assertNotIn("SNAG", out)
        self.assertNotIn("gripped housing", out)
        self.assertNotIn("try 1 of 2", out)  # regrips are the same try
        self.assertIn("shift over housing", out)
        self.assertIn("back: along housing", out)
        self.assertIn("back: above housing", out)
        self.assertIn("disabled; settled", out)

if __name__ == "__main__":
    unittest.main()
