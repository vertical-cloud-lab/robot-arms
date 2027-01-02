# Monday's prints, split across the lab's printers (#94)

The runbook ([`../README.md`](../README.md), "Before Monday: print") puts every part on the A1 mini by the arm,
one plate after another. That is about 8 h of printing and plate swaps before try 3 can start. With the H2D or the
second A1 mini as well, the same parts are ready in about 4–4.5 h. With all three printers they are ready in
3 h 23 min, or 2 h 40 min if try 1 can wait.
Everything here was sliced in Bambu Studio 02.09.02.62 by [`print_plan.py`](print_plan.py), on the same presets as
the committed slices (0.20 mm Standard, Textured PEI plate).

## First: the committed slices started with the wrong G-code (fixed 21 Dec)

- **What was wrong.** Until 21 Dec, all 48 `.gcode.3mf` files then committed on this branch started with Studio's
  generic `fdm_machine_common` start G-code, not the printer's own. They are in `sliced/`, `monday/fixtures/`,
  `monday/fea/iterations/`, `arm-doser/sliced/` and `from-scratch/sliced/`, and include every file in the runbook's
  print table: the plate, the wall test print, the nest, `plate-fixtures`, `plate-clips`, `motor-clip`,
  `motor-clip-turned` and `clip_rack`.
- **Why.** Studio's system presets pull their start, end, layer-change and filament-change G-code from template
  presets listed under `"include"`. `bambu_slice.preset()` merged only `"inherits"`, so the templates were
  dropped.
- **What that start G-code does on an A1 mini.**
  - It never loads filament from the AMS lite: no `M620`/`T`/`M621`. The print would run with whatever is in the
    hotend, or with nothing.
  - It heats the nozzle to 205 °C for a purge line drawn at X10 from Y20 to Y200. The A1 mini's bed is 180 mm deep.
  - It skips the printer's own wiping, flushing and levelling.
- **The fix.** `print_plan.py`'s `preset_full()` merges the templates as Studio does: the parent first, then the
  includes, then the preset's own keys. Every file in this folder starts with its printer's own G-code
  (`;===== machine: A1 mini` or `;===== machine: H2D`), and loads its filament from the AMS. Since 04:00 UTC on
  21 Dec, `bambu_slice.preset()` itself merges them the same way, so anything sliced through `bambu_slice.py` from
  now on is right too.
- **Re-sliced with the fix (21 Dec):** the plate (A1 mini, H2D, H2D breakaway) and the wall test print in `sliced/`,
  by `monday/iterations/wall-chamfer/`. `monday/fixtures/` was re-sliced by `monday/fixtures.py`. Every other
  committed slice (the rest of `sliced/`, `monday/fea/iterations/`, `arm-doser/sliced/` and `from-scratch/sliced/`)
  was re-sliced by the scripts that made them, with the same parts and settings. **All 62 committed `.gcode.3mf`
  files pass the check below.** The re-slices take 5–15 min longer by Studio's estimate: about 6 min of the
  printer's own start sequence, and a timelapse block at every layer that only runs with timelapse recording on.
- **Before sending any file,** read it back with:

  ```bash
  python monday/print-plan/print_plan.py --check sliced/wall-test-print.gcode.3mf "A1 mini"
  ```

  Both `own_start_gcode` and `ams_load_in_start` must be `true`.
- **On the H2D, a lone filament goes on the right nozzle** unless the job is sliced twice, as `print_plan.py` and
  `monday/iterations/wall-chamfer/slice_h2d.py` do: Studio's command line maps it to the H2D's master nozzle.
  `bambu_slice.py` on its own still does that.

## Try 1 needs the clip rack too

PR #114's "First runs, in order" starts with: *"Place the clip rack (PR #95's `dfa/tooling/clip_rack.stl`) with a
clip in its first place, and the wall test print"*. So try 1 needs three prints: the wall test print, a clip as
drawn, and the rack as drawn. The schedules below count the rack. The "without the rack" column gives the times if
a clip can sit at the rack spot without it.

The same rack is version A's rack, so printing it early for try 1 costs nothing later. The plans that print it on
its own then print the cradle with only the turned clip's rack (`a1m-pla-cradle-turned-rack`).

## The schedules

Times are hours:minutes from the first send.

- **Between jobs on one printer:** 10 min, to clear the plate and run `@claude-print` with its approval
  (`--swap-min` changes it).
- **Each job's time** is Studio's estimate.
- **The plate and the wall test print** are the A1 mini slices in `sliced/`, re-sliced at 04:00 UTC on 21 Dec with
  the wall's back chamfer and the A1 mini's own start G-code: 2 h 43 min and 53 min. No committed slice has the
  generic start G-code any more, so nothing is added to any of them.

| Plan | A1 mini by the arm | H2D | Second A1 mini | Try 1 ready | Without the rack | Try 3 ready |
|---|---|---|---|---|---|---|
| (i) the A1 mini alone | wall → clips → rack → plate → nest → cradle + turned rack | – | – | 2:29 | 1:36 | **8:02** |
| (ii) + the H2D | wall → clips → plate | rack → nest + fixtures | – | 1:36 | 1:36 | **4:30** |
| (ii-b) + the H2D, clips on it | wall → plate | clips → rack → nest + fixtures | – | 1:17 | 0:53 | **3:59** |
| (iii) both A1 minis (H2D busy) | clips → rack → plate | – | wall → nest → cradle + turned rack | 1:26 | 0:53 | **4:19** |
| (iv) all three | clips → plate | rack → nest + fixtures | wall | **0:53** | 0:53 | **3:27** |
| (iv-b) all three, plate first | wall → clips → rack | nest + fixtures | plate | 2:29 | 1:36 | **2:43** |

- **The plate is the longest job** (2 h 43 min), so whichever printer takes it should start it early. In every
  plan but (ii-b), try 3 waits for it.
- **If the H2D is free,** (ii) needs only PLA on it. (ii-b) is about 30 min sooner to try 3 if its left nozzle also
  has PETG.
- **If all three are free,** (iv) starts try 1 at 0:53 and has every try 3 part by 3:27. Tries 1 and 2 (teaching,
  repeat checks, 10 runs, the stiffness pushes) fill most of that gap. (iv-b) has the try 3 parts by 2:43, but try 1
  waits until 2:29.
- **For example,** sent at 08:30 in the lab, (iv) is ready for try 1 at 09:23 and for try 3 at 11:57. (i) would be
  ready at 10:59 and 16:32.
- **Spare clips** (3 + 3) go on whichever printer is free first with PETG on it. They take 1 h 19 min on the A1
  mini and 1 h 09 min on the H2D.

**Filament each printer needs:**
- **The A1 mini by the arm:** nothing to load. PLA Basic is in AMS lite slots 1 and 3 and PETG Basic in slot 4
  (read 21 Dec, 03:20 UTC). Map the PETG jobs to slot 4.
- **The H2D:** PLA (any colour) on an AMS that feeds the left nozzle, for the rack and the nest + fixtures. For
  (ii-b), PETG there as well.
- **The second A1 mini:** PLA for (iii), (iv) and (iv-b).

## The jobs

All sliced for a 0.4 mm nozzle. Each was also sliced a second time with tree supports allowed anywhere: Studio
added none to any of them. Each was read back from its G-code:
- it runs its printer's own start G-code, with the AMS load;
- it has no tool change, no prime tower and no supports;
- the H2D ones heat and use only their one nozzle.

| File (in this folder) | Printer, nozzle | Filament (Studio preset) | Parts | Studio's time | Filament |
|---|---|---|---|---|---|
| [`a1m-petg-basic-clips.gcode.3mf`](a1m-petg-basic-clips.gcode.3mf) | A1 mini | PETG Basic (`Bambu PETG Basic @BBL A1M 0.4 nozzle`) | a clip as drawn and a turned one (as `plate-clips`) | 33 min | 10.2 g |
| [`a1m-petg-basic-clips-3x2.gcode.3mf`](a1m-petg-basic-clips-3x2.gcode.3mf) | A1 mini | PETG Basic | three as drawn, three turned | 1 h 19 min | 30.5 g |
| [`a1m-pla-clip-rack.gcode.3mf`](a1m-pla-clip-rack.gcode.3mf) | A1 mini | PLA Basic | the clip rack as drawn | 42 min | 21.1 g |
| [`a1m-pla-nest.gcode.3mf`](a1m-pla-nest.gcode.3mf) | A1 mini | PLA Basic | the nest | 1 h 11 min | 51.9 g |
| [`a1m-pla-cradle-turned-rack.gcode.3mf`](a1m-pla-cradle-turned-rack.gcode.3mf) | A1 mini | PLA Basic | the motor cradle and the turned clip's rack | 1 h 08 min | 35.8 g |
| [`a1m-pla-fixtures.gcode.3mf`](a1m-pla-fixtures.gcode.3mf) | A1 mini | PLA Basic | the cradle and both racks (as `plate-fixtures`) | 1 h 42 min | 56.8 g |
| [`h2d-pla-fixtures.gcode.3mf`](h2d-pla-fixtures.gcode.3mf) | H2D, left | PLA Basic (`Bambu PLA Basic @BBL H2D`) | the nest, the cradle and both racks | 2 h 32 min | 108.5 g |
| [`h2d-pla-clip-rack.gcode.3mf`](h2d-pla-clip-rack.gcode.3mf) | H2D, left | PLA Basic | the clip rack as drawn | 37 min | 21.0 g |
| [`h2d-petg-basic-clips.gcode.3mf`](h2d-petg-basic-clips.gcode.3mf) | H2D, left | PETG Basic (`Bambu PETG Basic @BBL H2D 0.4 nozzle`) | a clip as drawn and a turned one | 30 min | 10.3 g |
| [`h2d-petg-basic-clips-3x2.gcode.3mf`](h2d-petg-basic-clips-3x2.gcode.3mf) | H2D, left | PETG Basic | three as drawn, three turned | 1 h 09 min | 30.8 g |
| `h2d-*-right.gcode.3mf` (four files) | H2D, right | as the left ones | as the left ones | within 1 min of the left | the same |

- **The settings.** The clips keep the committed clip slices' settings (`bambu_slice.CLIP`: 3 walls, 100 %
  zig-zag infill), in PETG Basic: 245 °C on the A1 mini, 250 °C on the H2D, bed 70 °C. The PLA parts are Studio's
  stock 0.20 mm Standard, as the committed fixture slices.
- **Why PETG Basic is slower.** The clips take longer than the committed PETG HF slice's 24 min: the A1 mini's own
  start sequence is about 6 min, and PETG Basic's profile caps the flow at 13 mm³/s, where PETG HF's allows 18.
- **The H2D plate** is the nest beside `fixtures/plate-fixtures-print.stl`, 286 × 160 mm. It is centred on the
  left nozzle's area (x 0–325 mm). The `-right` files are centred on the right nozzle's (x 25–350 mm).
- **How it is put on one nozzle.** Studio's command line gives a new plate the "Auto For Flush" map, which puts a
  lone filament on the right nozzle. So each H2D job is sliced twice. The second pass slices the first pass's
  project, with its plate set to a manual map, filament 1 on the left nozzle (extruder 1). The G-code then heats
  only the left nozzle (`M104 … T1`, `G151 P1`; the firmware calls the left nozzle T1).
- **Not printed here.** The plate and the wall test print, which are being changed tonight (see the top), and any
  0.2 mm version.

## Comments to start each print

One comment per job, from a person, once the printer's plate is clear. A member of `bambu-print-approvers`
approves each run. Don't paste these into a comment that isn't meant to start a print: each one starts a run.

The A1 mini by the arm:

```text
@claude-print please print bom/station-concept/monday/print-plan/a1m-petg-basic-clips.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
@claude-print please print bom/station-concept/monday/print-plan/a1m-pla-clip-rack.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
@claude-print please print bom/station-concept/monday/print-plan/a1m-pla-nest.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
@claude-print please print bom/station-concept/monday/print-plan/a1m-pla-cradle-turned-rack.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
@claude-print please print bom/station-concept/monday/print-plan/a1m-petg-basic-clips-3x2.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
```

The plate and the wall test print, re-sliced with the A1 mini's own start G-code on 21 Dec (each passes the
`--check` above):

```text
@claude-print please print bom/station-concept/sliced/wall-test-print.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
@claude-print please print bom/station-concept/sliced/mounting-plate-dfa.gcode.3mf from branch claude/issue-94-20261201-2147 on the A1 mini by the arm
```

The H2D. These use the left nozzle; if only the right one is 0.4 mm, use the same names with `-right` before
`.gcode.3mf`:

```text
@claude-print please print bom/station-concept/monday/print-plan/h2d-pla-clip-rack.gcode.3mf from branch claude/issue-94-20261201-2147 on the H2D
@claude-print please print bom/station-concept/monday/print-plan/h2d-pla-fixtures.gcode.3mf from branch claude/issue-94-20261201-2147 on the H2D
@claude-print please print bom/station-concept/monday/print-plan/h2d-petg-basic-clips.gcode.3mf from branch claude/issue-94-20261201-2147 on the H2D
@claude-print please print bom/station-concept/monday/print-plan/h2d-petg-basic-clips-3x2.gcode.3mf from branch claude/issue-94-20261201-2147 on the H2D
```

The second A1 mini (name it as Studio's Device page lists it). The wall test print and the plate there too:

```text
@claude-print please print bom/station-concept/sliced/wall-test-print.gcode.3mf from branch claude/issue-94-20261201-2147 on the other A1 mini (not the one by the arm)
@claude-print please print bom/station-concept/sliced/mounting-plate-dfa.gcode.3mf from branch claude/issue-94-20261201-2147 on the other A1 mini (not the one by the arm)
@claude-print please print bom/station-concept/monday/print-plan/a1m-pla-nest.gcode.3mf from branch claude/issue-94-20261201-2147 on the other A1 mini (not the one by the arm)
@claude-print please print bom/station-concept/monday/print-plan/a1m-pla-cradle-turned-rack.gcode.3mf from branch claude/issue-94-20261201-2147 on the other A1 mini (not the one by the arm)
```

## What a person checks first

- **The H2D's nozzles: read both diameters** off the printer (Studio's Device page, or its status report over LAN
  from a Pi), as CLAUDE.md asks. Every H2D job here uses one nozzle and is sliced for 0.4 mm. The rule (sgbaird,
  2026-11-13) is that every nozzle a print uses must be 0.2 or 0.4 mm and match the slice. The unused nozzle can be
  any size.
  - **Left 0.4 mm:** send the files as named. They use the left nozzle, CLAUDE.md's default for one filament.
  - **Left not 0.4 mm, right 0.4 mm:** send the `-right` files.
  - **A 0.2 mm nozzle and no 0.4 mm one:** don't send. Re-slice for 0.2 mm first; nothing here is sliced for it.
  - **Neither 0.2 nor 0.4 mm** (tensegrity-optimization prints with 0.6 mm), **or a diameter you can't read:**
    don't send. Say what is installed and wait for a person to swap a nozzle.
- **The H2D's filament.** PLA has to be on an AMS (or the external spool) that feeds the nozzle the file uses. For
  the clips, PETG has to be there too. In Studio's send dialog, map the filament to a tray on that side. The H2D's
  filaments could not be read for this plan.
- **The A1 minis' nozzles.** The one by the arm had a 0.4 mm stainless nozzle on 21 Dec at 03:20 UTC; read it
  again before sending. Read the second A1 mini's before its first job.
- **The plate type.** Everything is sliced for the Textured PEI plate. On it, PLA's bed is 65 °C on the A1 mini
  and 55 °C on the H2D, and PETG's 70 °C. Check that each printer has that plate in. CLAUDE.md's print run also
  records the plate type the file was sliced for.
- **The plate is clear.** The A1 mini by the arm was at `FINISH` on 20 Dec, so its last print may still be on the
  plate. The print run reads the plate from the camera before every send. The rest of CLAUDE.md's print runbook
  stands: working hours, the recording, someone near the printer.

## PETG Basic instead of PETG HF

The loaded spool is PETG Basic, but the clip's FE and snap checks used PETG HF's data sheet. Bambu's technical data
sheets give, for printed bars along the layers (X-Y):

| | Young's modulus | Bending modulus | Tensile strength | Elongation at break |
|---|---|---|---|---|
| PETG HF (TDS V1.0, as in `as_printed.py` and `shigley.py`) | 1810 MPa | 2050 ± 120 MPa | 34 ± 4 MPa | 8.6 % |
| PETG Basic (TDS V2.0) | 1460 ± 190 MPa | 1790 ± 120 MPa | 48 ± 5 MPa | 11.2 % |

An older PETG Basic sheet, as retailers list it, gives 32 ± 4 MPa and a bending modulus of 1670 ± 120 MPa. The
V2.0 bars were printed at 255 °C, 100 % infill, and annealed and dried at 65 °C for 8 h.

- **The press force.** It scales with the modulus for the same deflection, so PETG Basic presses on with 13–19 %
  less force. clip_press.py's 4.6 N becomes about 3.7–4.0 N, CalculiX's 3.5 N about 2.8–3.1 N, and the held
  press's 4.8 N snap about 3.9–4.2 N.
- **The hold.** The clip holds on the wall 13–19 % less firmly, for the same reason.
- **The legs' strain stays 0.99 %.** The barb's depth sets how far the legs bend, so the strain doesn't depend on
  the modulus. `shigley.py` says the same: the modulus only changes the forces. The stress at the inside corner
  drops by the same 13–19 %.
- **PETG Basic's own limits are wider.** The repo's rule is tensile strength over modulus, and 60 % of that for a
  clip that comes off and goes on again.
  - **PETG Basic:** 48 / 1460 = 3.3 % one-time, about 2.0 % repeated. From the older sheet's 32 MPa, 2.2 % and
    1.3 %.
  - **PETG HF:** 1.88 % and 1.13 %.
  - So 0.99 % has more room in PETG Basic than in PETG HF.
- **Does it matter?** No, against the runbook's numbers. The press stays well under the grip's 9.6 N and the
  runbook's 15 N for any snap, and the strain stays inside the limit. The kitchen-scale hand test measures the real
  clip anyway.

## Files

| File | What it is |
|---|---|
| [`print_plan.py`](print_plan.py) | Slices every job here (through `bambu_slice.py`, with the printers' own G-code), reads each one back, and works out the schedules. `--plan-only` redoes the schedules, `--swap-min` changes the time between jobs, and `--check FILE PRINTER` reads any sliced file back. |
| [`print_plan.json`](print_plan.json) | Per job: printer, nozzle, filament preset, parts, Studio's time and grams, the support probe and the read-back. Also every schedule, job by job. |
| `*.gcode.3mf` | The sliced jobs. They open in Studio as sliced, with the changed settings listed as changes. |
