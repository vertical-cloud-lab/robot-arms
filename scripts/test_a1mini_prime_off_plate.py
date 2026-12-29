"""Tests for a1mini_prime_off_plate.py: python -m unittest scripts/test_a1mini_prime_off_plate.py"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import a1mini_prime_off_plate as p  # noqa: E402

# The two lines as Bambu Studio 02.09.02.65's A1 mini start G-code (dated 20260513) draws them,
# with some of the lines around them.
STOCK = """;===== machine: A1 mini =========================
;===== date: 20260513 ==================
G1 X-13.5 Y0 Z10 F10000
G1 E1.2 F500
M1002 judge_flag extrude_cali_flag
M622 J1
    M400
    M900 K0.0 L1000.0 M1.0
    G90
    M83
    G0 X68 Y-4 F30000
    G0 Z0.3 F18000 ;Move to start position
    M400
    G0 X88 E10  F{outer_wall_volumetric_speed/(24/20)    * 60}
    G0 X93 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)/4     * 60}
    G0 X98 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)     * 60}
    G0 X103 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)/4     * 60}
    G0 X108 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)     * 60}
    G0 X113 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)/4     * 60}
    G0 Y0 Z0 F20000
    M400

    G1 X-13.5 Y0 Z10 F10000
    M400

    G1 E10 F{outer_wall_volumetric_speed/2.4*60}
M623 ; end of "draw extrinsic para cali paint"

;===== extrude cali test ===============================
M104 S{nozzle_temperature_initial_layer[initial_extruder]}
G90
M83
G0 X68 Y-2.5 F30000
G0 Z0.3 F18000 ;Move to start position
G0 X88 E10  F{outer_wall_volumetric_speed/(24/20)    * 60}
G0 X93 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)/4     * 60}
G0 X98 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)     * 60}
G0 X103 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)/4     * 60}
G0 X108 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)     * 60}
G0 X113 E.3742  F{outer_wall_volumetric_speed/(0.3*0.5)/4     * 60}
G0 X115 Z0 F20000
G0 Z5
M400
"""


def executed(template: str) -> str:
    """Fill in the placeholders roughly as the slicer does, and add one layer and the end."""
    g = template.replace("{nozzle_temperature_initial_layer[initial_extruder]}", "220")
    g = re.sub(r"F\{[^}]*\}", "F600", g)
    return ("; EXECUTABLE_BLOCK_START\nG90\nM83\n" + g + "; MACHINE_START_GCODE_END\n"
            "; CHANGE_LAYER\nG1 X50 Y50 E1\n; MACHINE_END_GCODE_START\nG1 X-13 E-0.8\n")


class PrimeOffPlate(unittest.TestCase):
    def test_stock_leaves_two_lines_on_the_plate(self):
        runs, _ = p.plate_extrusions(executed(STOCK))
        self.assertEqual([r["y"] for r in runs], [[-4.0, -4.0], [-2.5, -2.5]])
        self.assertEqual([r["x"] for r in runs], [[68.0, 113.0]] * 2)
        self.assertEqual([r["filament_mm"] for r in runs], [11.871, 11.871])

    def test_patched_leaves_nothing_and_primes_as_much(self):
        patched, done = p.patch_start_gcode(STOCK)
        self.assertEqual(len(done), 2)
        self.assertEqual(p.plate_extrusions(executed(patched))[0], [])
        self.assertIn("G1 E11.87 F{outer_wall_volumetric_speed/2.4*60}", patched)
        self.assertIn("G1 E10 F{outer_wall_volumetric_speed/2.4*60}", patched)  # calibration's own purge stays

    def test_patching_twice_changes_nothing(self):
        once, _ = p.patch_start_gcode(STOCK)
        self.assertEqual(p.patch_start_gcode(once), (once, []))

    def test_refuses_a_changed_template(self):
        with self.assertRaises(SystemExit):
            p.patch_start_gcode(STOCK.replace("G0 X68 Y-2.5", "G0 X60 Y-2.5"))
        with self.assertRaises(SystemExit):
            p.patch_start_gcode(STOCK.replace("G0 X98 E.3742", "M106 S255\nG0 X98 E.3742", 1))

    def test_purge_spot_and_layers_pass_skirt_fails(self):
        runs, features = p.plate_extrusions("G90\nM83\nG1 X-13.5 Y0 Z10\nG1 E50\n; CHANGE_LAYER\n"
                                            "; FEATURE: Skirt\nG1 X10 Y10 E1\n")
        self.assertEqual(runs, [])
        self.assertEqual(features["Skirt"], 1)

    def test_extrusion_at_an_unknown_position_fails(self):
        runs, _ = p.plate_extrusions("G90\nM83\nG28\nG1 E2\n; CHANGE_LAYER\n")
        self.assertEqual(len(runs), 1)


if __name__ == "__main__":
    unittest.main()
