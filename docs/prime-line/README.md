# The A1 mini's prime line, and prints the arm takes off (issue 119)

Before every print, the A1 mini's stock start G-code primes the nozzle by drawing a line along the
front edge of the plate. After the camera housing printed on 2026-12-29, jss265 pointed out that the line
stays on the plate and the arm can't pick it up
([#119](https://github.com/vertical-cloud-lab/robot-arms/issues/119), with a photo). The rule that came
out of it is in CLAUDE.md's printing section. The tool is
[`scripts/a1mini_prime_off_plate.py`](../../scripts/a1mini_prime_off_plate.py).

![What the start G-code extrudes, before and after the patch](prime_line_before_after.png)

**As sent.** In `top_camera_A1mini_PLA_sent.gcode.3mf` (on `claude/issue-119-20261229-1535`), the start
G-code draws two lines, each 11.87 mm of filament, from X 68 to 113 at Z 0.3. The one at Y −4 is drawn
because flow calibration was on. The one at Y −2.5 is drawn on every print. `check` fails on this file
and lists both lines.

**Re-sliced with the patch.** The same plate was sliced again in black PLA with the housing's
`slice_a1mini.py --material pla` and Bambu Studio 02.09.02.65's CLI, with the machine preset patched
before slicing. `check` passes. In the executed G-code, the only changes to the start G-code are these:

- the Y −4 line is gone;
- the Y −2.5 line is now `G1 E11.87 F377.08` at X −13.5, Y 0, Z 10, after `M109 S220`, followed by
  7 s with the part fan at 70 % and Bambu's own wipe-and-shake moves.

The other differences from the file that was sent come from slicing with the CLI instead of Studio's
GUI: the acceleration limits (`M201`) and the time estimates (`M73`). The plate is otherwise the same:
330 layers and 44.8 g, against 44.9 g before.

**Not tested yet:** whether Studio's GUI keeps the patched start G-code when it opens the project (the
patch lists it in `different_settings_to_system` for this), and how the first layer prints without
the line. Run `check` on the file Studio exports before Send, and watch the first layer of the first
print that uses it.

`plot.py` draws the figure: `python docs/prime-line/plot.py SENT.gcode.3mf PATCHED.3mf`.
