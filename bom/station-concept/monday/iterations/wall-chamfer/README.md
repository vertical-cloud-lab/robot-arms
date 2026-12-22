# A chamfer on the motor wall's top back edge (#94)

**Recommendation: print Monday's plate with a 1 mm, 45° chamfer on the wall's top back edge, and grip the motor at
`GRIP_EFFORT_NM` 3 instead of 2.** The chamfer is now in the CAD (`WALL_BACK_CHAMFER_MM = 1.0` in
[`doser_dfa.py`](../../../doser_dfa.py)), and the plate and the wall test print are regenerated and re-sliced.

- Today the motor can never be let go toward the wall: the bottom edge of its front face lands on the wall's top and
  stays there. The chamfer turns that edge into a ramp that pushes the motor back.
- How far back it can push depends on the arm and the grip, not on the chamfer's size. The arm has to give way
  sideways, and the push down that takes must stay under what the grip holds, or the motor slides up in the
  fingers. 1 mm is as big as it needs to be. 1.5 and 2 mm gave exactly the same windows.
- The clip's checks didn't change in any way that matters. The chamfer shortens the tongue's bearing on the wall's
  back face from 3.1 to 2.1 mm high. That only shows in the clip's worst cases, and only slightly.

![The motor's window along its axis by chamfer, grip and arm stiffness, and the push it takes](wall_chamfer.png)

## What was run

- **The motor** ([`sweep.py`](sweep.py), [`sweep.json`](sweep.json)). It uses [`insertion.py`](../../insertion.py)'s
  model and pass criteria, unchanged. Each run sets `insertion.F_SLIP` (2 × 0.3 × the grip) and builds
  `insertion.scene_xml(chamfer)`.
  - **The sweep:** chamfers of 0, 0.5, 1, 1.5 and 2 mm × grips of 16, 24 and 32 N a side (`GRIP_EFFORT_NM` 2, 3
    and 4) × arm stiffness 5, 10, 30 and 50 N/mm. Each is let go square and centred across, from 1.0 mm toward the
    wall to 2.0 mm back, in 0.25 mm steps. That is 780 runs. The brief stopped at 1.25 mm back; three more steps
    show where the stop ends the window.
  - **The two best set-ups, 1 mm at 24 N and at 32 N, and the plate as drawn at 16 N:** insertion.py's turned map at
    10 N/mm (±3°), and its across window, let go 0.5 mm back, for each grip and stiffness.
  - **Other checks:** the plate's friction on the motor at 0.2 and 0.5 instead of 0.35. And
    [`cradle_pick.py`](../../cradle_pick.py) at each grip, to check that a firmer grip doesn't hurt the pick.
- **The clip** ([`clip_checks.py`](clip_checks.py), [`clip_checks.json`](clip_checks.json)), with
  `clip_press.WALL_BACK_CHAMFER = 1 mm`, a new option whose default (0) leaves the model's XML byte for byte as it
  was. It reran:
  - clip_press.py's let-go map, for the clip as drawn and the GAP clip, at friction 0.35 and also 0.2 and 0.5;
  - its gear load, with the doser tilted 30° either way, at friction 0.35 and 0;
  - [`held_press.py`](../../held_press.py) at 10 N/mm, at the centre and the window's corners.

  `clip_checks.json` sets each run beside its committed counterpart ("compared with no chamfer").
- **The H2D slices** ([`slice_h2d.py`](slice_h2d.py)) are sliced twice, as `print-plan/print_plan.py` does, so the
  plate's PLA prints on the left nozzle.

## The motor

**The window along the motor's axis** (mm; − = toward the wall). Each cell is the plate as drawn → with the 1 mm
chamfer. "+" means the window runs past the sweep's end.

| Arm stiffness | Effort 2, 16 N a side (PR #114 now) | Effort 3, 24 N | Effort 4, 32 N |
|---|---|---|---|
| 5 N/mm | 0 to 1.5 → −0.75 to 1.5 | 0 to 2+ → −1+ to 2+ | 0 to 2+ → −1+ to 2+ |
| **10 N/mm (assumed)** | 0 to 1.0 → −0.25 to 1.0 | 0 to 1.25 → **−0.5 to 1.25** | 0 to 1.5 → −0.75 to 1.5 |
| 30 N/mm | 0 to 0.75 → 0 to 0.75 | 0 to 0.75 → −0.25 to 0.75 | 0 to 1.0 → −0.25 to 1.0 |
| 50 N/mm | 0 to 0.75 → 0 to 0.75 | 0 to 0.75 → 0 to 0.75 | 0 to 0.75 → 0 to 0.75 |

- **Toward the wall, the chamfer opens the window, and the grip and the arm's stiffness set how far.** Away from
  the wall, only the grip and the stiffness matter. The stop's chamfer pushes the motor forward only as hard as the
  grip lets the arm push down.
- **Other chamfer sizes.** 1.5 and 2 mm gave the 1 mm windows everywhere. 0.5 mm gave the same except at 5 N/mm
  (−0.5 mm) and at 10 N/mm with effort 4 (−0.5 mm).
- **At 50 N/mm, nothing helps** toward the wall: the arm can't give 0.25 mm sideways for the push the grip allows.
- **The push.** At 10 N/mm the arm pushes down at most 7.7 N inside the window at effort 2, 12.5 N at effort 3 and
  18 N at effort 4. That push is only needed near the window's edges: between flush and 0.5 mm back it is
  under 1 N. The most it can ever push is what the grip holds: 9.6, 14.4 and 19.2 N.
- **The slide in the fingers, along the axis, is all or nothing.** Every failure slid 6.5–32 mm, past the 2 mm that
  puts the sleeves' tips on the lip. Seated runs slid at most 0.02 mm, except one: 1.17 mm at effort 3, 30 N/mm,
  0.25 mm toward the wall. So a firmer grip moves the window's edges out. It doesn't swap failures for small slides.
- **Across**, let go 0.5 mm back with the chamfer, at 10 N/mm:
  - effort 2: ±1 mm, as insertion.json has it;
  - efforts 3 and 4: ±2 mm. Near the edges the motor slides 1.5–1.9 mm, under the 2.0 mm limit. Counting only
    runs that slid 1 mm or less, effort 3 gives −1.0 to +2.0 mm.

  At 30 N/mm: ±0.5 mm (efforts 2 and 3), ±1 mm (effort 4). At 50 N/mm: ±0.25 mm (effort 2), ±0.5 mm (3 and 4).
- **Turned**, at 10 N/mm:
  - as drawn at effort 2: ±1° at 0.5 mm back. At flush, only square seats;
  - 1 mm chamfer and effort 3: −1° to +2° at 0.5 mm back, with up to 1.9 mm of slide at +2°; ±1° counting only
    runs that slid 1 mm or less. ±2° at flush, and from −1° to +1° the whole −0.5 to 1.25 mm window holds;
  - 1 mm chamfer and effort 4: ±2° at 0.5 mm back; −2° to +1° counting only runs that slid 1 mm or less.
- **The plate's friction on the motor.** At 10 N/mm, effort 3, with the chamfer: −0.75 to 1.5 mm at friction 0.2,
  and −0.25 to 1.0 mm at 0.5. At 0.5 and 30 N/mm the chamfer gains nothing. It never made a window smaller.
- **The cradle pick at a firmer grip** (lips 1.0 mm off). At efforts 3 and 4 the motor still comes up level for a
  hand up to 3 mm off at 2 and 10 N/mm. At 50 N/mm it now picks up to 2.0 mm off instead of 1.5. The arm's side load
  at 10 N/mm is the same, 17–18 N for a hand 3 mm off. At 50 N/mm and 2 mm off it is 33 N, where effort 2 fails.

## The clip

| Check (as drawn → 1 mm chamfer) | Clip as drawn | GAP clip (tongue 0.5 mm back) |
|---|---|---|
| Let-go map, friction 0.35: went on, and the most press | 15/15, 6.6 N → 15/15, 6.7 N | 15/15, 5.8 N → 15/15, 6.0 N |
| Let-go map, friction 0.2 | 11/15 → 12/15 | 12/15 → 12/15 |
| Let-go map, friction 0.5 | 7/15 → 8/15 | 15/15 → 15/15, most press 12.2 → 17.3 N |
| Gear load, tilted motor end down, friction 0.35: motor rise, clip pitch, barbs' spread | 0.308 mm, 0.11°, 0.002 mm → 0.307 mm, 0.08°, 0.003 mm | 0.313 mm, 0.13°, 0.004 mm → 0.311 mm, 0.07°, 0.003 mm |
| Gear load, tilted pinion end down, friction 0.35 | 0.318 mm, 0.41°, 0.003 mm → 0.319 mm, 0.45°, 0.003 mm | 0.371 mm, 1.65°, 0.003 mm → 0.375 mm, 1.76°, 0.002 mm |
| Gear load, friction 0, the worse of the two tilts (the worst case) | 0.334 mm, 0.42°, 0.245 mm → 0.335 mm, 0.45°, 0.245 mm | 0.419 mm, 2.50°, 0.255 mm → 0.427 mm, 2.69°, 0.275 mm |

- **The held, turned clip at 10 N/mm** (C's press): all six went on, as before. Centre: 4.8 N, as before. Corners:
  up to 9.5 N, against 9.4 N before. Tongue pitch −0.45° to 0.94°, against −0.37° to 0.95°.
- **The cost is small, and only in the worst cases.** The GAP clip at friction 0 pitches 0.19° more and its barbs
  spread up to 0.03 mm more. They need 0.6 mm to let go. At friction 0.5, four of its let-go cases took more press (up to
  17.3 N, under the 20 N cap), and all of them went on.
- **The channels' closed ends aren't chamfered.** The chamfer runs between the channels only. The closed ends keep
  their full 1.1 mm reach toward the motor (`checks.json`); across them it would drop to 0.6 mm. The motor's front
  face and the tongue don't reach that far out.

## The CAD and the slices

- **[`doser_dfa.py`](../../../doser_dfa.py)** cuts the chamfer in `plate_dfa()`, step 5. It runs along the wall's top
  back edge from one channel to the other, so the slot's lead-in is trimmed only at its back edge, and the closed
  ends stay square.
- **The regenerated files** are `dfa/mounting-plate-dfa.{step,stl}`, `dfa/wall-test-print.{step,stl}` and
  `dfa/checks.json`. The clips' files came out byte for byte the same.
- **`checks.json`.**
  - Every overlap with the changed plate is still 0 mm³.
  - It has a new line: the tongue's bearing on the wall's back face, 2.1 mm.
  - The plate's volume is 98.49 cm³ instead of 98.50.
- **Re-sliced** with `bambu_slice.py`, now that its `preset()` merges the printers' own start G-code (fixed tonight
  by the coordinator). Every file reads back with `own_start_gcode` and `ams_load_in_start` true
  (`print-plan/print_plan.py --check`).

| Slice | Before (generic start G-code, no chamfer) | Now (chamfer, the printer's own G-code) | Supports |
|---|---|---|---|
| `sliced/mounting-plate-dfa` (A1 mini) | 2 h 32 min 24 s, 73.69 g | 2 h 43 min 27 s, 73.67 g | unchanged: 5.35 g, 0.2–37.8 mm |
| `sliced/wall-test-print` (A1 mini) | 43 min 54 s, 17.97 g | 52 min 48 s, 17.94 g | none, as before |
| `sliced/mounting-plate-dfa-h2d` | 2 h 20 min 47 s, 73.61 g, right nozzle | 2 h 25 min 45 s, 73.59 g, **left nozzle** | 5.33 g (5.29), 0.2–37.8 mm |
| `sliced/mounting-plate-dfa-h2d-breakaway` | 3 h 28 min 1 s, 84.02 + 4.63 g; PLA right, support left | 3 h 29 min 26 s, 83.93 + 4.63 g; **PLA left**, support right | 5.01 g (5.04), 0.2–38.0 mm |

- **Most of the change in time is the printers' own start sequence, not the chamfer.** Sliced before the G-code fix,
  the chamfer alone added 8 s to the plate and took 3 s off the test print.
- **The chamfer needs no support.** It faces up and back, as the plate prints.
- **The H2D slices.** `bambu_slice.py` run on its own would put the H2D's lone PLA back on the right nozzle. Use
  `slice_h2d.py` for the H2D jobs.
- **`sliced/plate_supports.png`** is redrawn from the new plate slice.

## What's assumed

- **insertion.py's model as it stands.**
  - The arm is springs, k sideways and 3k up and down, and k is unknown.
  - The motor is a sharp-edged box without its pinion. A real housing's rounded edge would help even without the
    chamfer.
  - Friction is 0.35 on the plate and 0.3 on the sleeves.
  - The chamfer is a smooth 45° plane. Printed in 0.2 mm layers, it is a five-step staircase.
- **Grip force is linear in `GRIP_EFFORT_NM`:** 8 N a side per step, from "5 is about 40 N", and the slip force
  scales with it. Nobody has measured either. If effort 3 holds less than 24 N, its windows fall between effort
  2's and effort 3's.
- **The arm pushes as hard as the grip allows,** up to 14.4 N at effort 3 and 19.2 N at effort 4. Neither the arm's
  limits nor PR #114's 2 A stop are modelled. 15 N is about what the arm's own weight covers (the runbook's
  torques), which is why effort 3 is the pick. Use effort 4 only if the kitchen-scale test shows the arm can push
  19 N without stopping.
- **The steps are 0.25 mm,** so each edge is known to ±0.25 mm. At 5 N/mm the windows reach the sweep's ends.
- **Teaching:** 0.5 mm back from flush still sits inside every window above. With the chamfer and effort 3, a
  motor taught there has 1.0 mm of room toward the wall at 10 N/mm (1.5 mm at 5 N/mm), against 0.5 mm today.

## CalculiX: the wall with and without the chamfer

**Does the chamfer weaken the wall? Not for the clip, and not enough to change Monday's plan, but it adds a load the
wall never had.** A motor let go short now pushes the outer post toward the pinion. In the worst case modelled, all
on one post at effort 3's grip limit, that takes the rail lip's inside corner on the wall's back face to 1.4 %,
PLA's once limit (1.36 %).

- **On Monday:** keep teaching the motor's let-go 0.5 mm back from the wall, as the runbook says. The chamfer is
  there to save a let-go that drifts toward the wall, not to aim at. After any run where the motor came down on
  the wall's top and slid in, look at the outer post's back face where the rail's lip meets it for a white line
  (the first sign of a crack).
- **After Monday:** a 1 mm fillet where the lip meets the wall's back face brings that corner from 1.42 % to
  0.58 % in this case, and the clip press from 0.78 % to 0.33 %
  ([`../wall-fillet/`](../wall-fillet/README.md)). It fits, but it comes within 0.07 mm of the motor's side, so it
  waits for the next plate and a test print.

![The outer post's back face and its strain along its height, with and without the chamfer](fea_wall.png)

| Case (no chamfer → 1 mm chamfer) | Root strain, away from corners | Lip's corner, as printed | Post's top moves toward the pinion | Bearing on the post's top |
|---|---|---|---|---|
| A. Gear load, clip seated | 0.13 → 0.13 % | about 0.2 → 0.2 % (scaled, not run) | 37 → 36 µm | tongue: 0.11 → 0.16 MPa average, 28 → 26 MPa Hertz |
| B. Motor let go 0.75 mm toward the wall, all on the outer post | 0.07 → 0.42 % | about 0.1 → **1.42 %** | −50 → **372 µm** | the motor's edge: 41 → 42 MPa |
| C. Clip pressed on at 17.3 N, all on the outer post | 0.24 → 0.23 % | 0.84 → 0.78 % | 221 → 205 µm | the tongue's edge: 2.2 → 2.9 MPa average, 124 → 111 MPa Hertz |

Allowed: 1.36 % once and 0.81 % repeated (PLA, [`fea/RESULTS.md`](../../fea/RESULTS.md)); 35 MPa in compression and
20 MPa sustained.

- **For the same load, the clip strains the wall as before, or a little less.**
  - The tongue bears 2.1 mm high instead of 3.1. Its average bearing rises from 0.11 to 0.16 MPa.
  - MuJoCo puts the tongue on the top line of that bearing, because the clip pitches 0.4°. The line is longer at
    the chamfer's lower edge than at the square corner (2.45 mm against 1.95), so Hertz falls from 28 to 26 MPa.
  - That is the friction-0 worst case. At friction 0.35 the tongue doesn't touch the wall's back face at all.
  - The chamfer did raise the GAP clip's worst press, from 12.2 to 17.3 N at friction 0.5 (the clip table above).
    At each design's own worst press, the lip's corner goes from about 0.59 % to 0.78 %, under 0.81 % both times.
  - While the clip is pressed on, its lead-in edge bears 111–124 MPa (Hertz) on the post's top edge in either
    design. It beds in a little, once per clip.
- **The motor let go short (B) is the change.** Without the chamfer the motor's edge only presses down on the post.
  With it, the ramp pushes the motor back and the motor pushes the post toward the pinion: 8.2 N at effort 3.
  - The post bends 0.37 mm at the top, about 22 N/mm. MuJoCo's wall is rigid, so in the sweep the arm (10 N/mm)
    did all the giving.
  - The bending peaks where the outer rail's lip meets the wall's back face (x −48.3, z 25.05 mm). As printed, that
    corner reaches 1.42 % (1.46 % meshed finer). Square, the two posts share it, about 0.7 %.
  - The press loads the same corner: 0.84 % at 17.3 N without the chamfer. It is the wall's weak spot in both
    designs.
  - The sideways push grows with the grip and falls with friction. `sweep.json` has up to 11.6 N at friction 0.2
    and 15–16 N at effort 4. Scaled from B, that is about 2 % and 3 % at the corner, all on one post: over the once
    limit. Effort 3 at 0.35 stays at it.
- **The chamfer itself is not a weak spot.** 0.5 mm or more from the load, the strain near it is 0.02–0.27 % with
  the chamfer and 0.02–0.34 % without.
- **The wall's base on the slab** stays under 0.11 % in every case.
- **The motor's sharp edge dents the post's top in either design.** In B, 16 N on 1 mm of the post's top gives
  41–52 MPa on a 0.4 mm strip, over 35 MPa. A real motor's edge is rounded, which spreads it.
- **The CAD's corners are sharp,** so their FE peak keeps growing as the mesh is refined: 0.74, 1.17 and 1.80 % for
  B at 0.9, 0.3 and 0.15 mm. That's why the table gives the corner rounded to 0.21 mm, as RESULTS.md does for the
  snaps, and meshed at 0.06 mm. 0.5 mm away, the strain settles at 0.33–0.34 % (0.42 % in the table, on the
  coarser mesh).
- **The chamfer takes 3.0 mm³ off the plate,** 98,496.4 → 98,493.5 mm³. That is checks.json's 98.50 → 98.49 cm³.

### What was modelled

- **The section.** [`fea_wall.py`](fea_wall.py) cuts the plate around the motor wall from `doser_dfa.plate_dfa()`:
  x −58 to −6, y 18 to 42 mm, with both posts, the slot, the channels, the grooves, the rails' first 10 mm and the
  slab. It sets `WALL_BACK_CHAMFER_MM` to 0 and then 1.0 on the imported module; `doser_dfa.py` isn't edited. The
  slab's underside is held.
- **As printed.** The dfa plate's slices use `bambu_slice.DOSER_PLATE`: 3 walls, 25 % grid infill, 5 top and 3
  bottom layers, PLA Basic, 0.2 mm layers, printed flat. That is `fea_parts.SLICE["PLA 3 walls 25 % grid"]`: walls
  and shells 2322 MPa, infill 161 MPa, ν 0.35.
- **The mesh.** 46,000 10-node tets per geometry, 0.25 mm at the outer post's top and 0.9 mm over the posts. Each
  case solves in about 30 s on one core. The corner runs refine to 0.06 mm at the lip.
- **The loads,** the same on both geometries:
  - **A** is `clip_press.gear_load` (PETG clip, the doser tilted, friction 0: the worst gear-load row above), rerun
    and every contact on the wall read out. It matches that row: pitch 0.42 → 0.45°. Per post: the tongue 0.91 →
    0.98 N on the wall's back face, the barb 6.68 N up on the groove's top, the leg's end 0.92 → 0.99 N on the
    channel's closed end.
  - **B** is `sweep.json`, effort 3 at 10 N/mm, let go 0.75 mm toward the wall, where the grip gives out: 14.4 N
    from the arm plus the motor's 1.77 N, down. With the chamfer, also 8.2 N toward the pinion, the sweep's peak
    along the motor's axis; without, 0.3 N.
  - **C** is the most press that still went on in `clip_checks.json`: 17.3 N, the GAP clip at friction 0.5. The
    tongue's 45° lead-in adds 5.8 N toward the pinion at that friction. C's held press (9.5 N) and the usual 6–7 N
    are smaller.
- **The output** is [`fea_wall.json`](fea_wall.json). Its `bearing` block has the closed forms: F / (bearing height
  × tongue width), as shigley.json's `projected_MPa`, and Hertz for the printed edge on the tongue's flat face
  (Shigley Sec. 3-19).

### What's assumed

- **B and C put everything on the outer post.** A turned motor or clip lands one side first. Square, each post
  takes about half.
- **B's edge lands 0.75 mm in front of the back face,** along a 0.4 mm strip. The motor's edge is sharp.
- **C's sideways part is a hand number:** 17.3 × (1 − 0.5)/(1 + 0.5) N. MuJoCo's let-go press can't give it,
  because its fingers are rigid across the wall and the contact forces there spike to 37–80 N.
- **Hertz on the tongue** takes the printed edge's radius as 0.21 mm (half the line) against the tongue's flat
  PETG face.
- **A printed inside corner is rounded to 0.21 mm,** RESULTS.md's figure for corners in the layer plane. Where the
  lip's top meets the back face, the corner is a step in the layers, and may be sharper.
- **Linear and isotropic,** with fea_parts' as-printed moduli and the slab's underside held. 35 MPa in compression
  is shigley.json's assumption (at least the 35 MPa tensile strength).
