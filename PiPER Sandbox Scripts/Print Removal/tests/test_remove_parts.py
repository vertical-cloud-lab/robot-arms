"""remove_parts.py --dry-run: the whole program on the simulated arm, driven through its gate.

    python3 -m unittest tests/test_remove_parts.py -v      (from the Print Removal folder; ~3 min)

The simulated arm moves in real time at the planned speeds, so this is slow. It covers the parts
of the program that only run when something goes off plan:
- a grasp shift over the limit (10 mm in total) is refused;
- a shift at the gate over the part re-plans, re-checks, moves over, and the same step waits
  again under the next number;
- "park" backs out the way the arm really came, shift included, and parks.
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
                write("go 3 shift 3 -2")
                wait_for("grasp shifted (+3.0, -2.0) mm")
                wait_for("STEP 4 next: down in front of housing")
                write("go 4")
                wait_for("STEP 5 next: along housing")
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


if __name__ == "__main__":
    unittest.main()
