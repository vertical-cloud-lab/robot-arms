# A fillet where the outer rail's lip meets the motor wall (#94)

**Verdict: a 1 mm fillet on that corner fits and fixes it. Case B drops from 1.42 % to 0.58 % and case C from
0.78 % to 0.33 %, both under PLA's repeated-use limit (0.81 %), and nothing touches it.** 1.5 mm fits too and gives
0.44 % and 0.25 %. 0.5 mm only gets B under the once limit (0.89 %).

This is a candidate for the next plate. **Monday's plate is unchanged:** `doser_dfa.py`, `dfa/` and `sliced/` are
not touched, and every number here comes from [`fea_fillet.py`](fea_fillet.py), which builds the fillet on its own
copy of the plate.

**Not for Monday.** With the motor as far toward the lip as its boss lets it go, the 1 mm fillet's end comes within
0.07 mm of the motor's side (0.11 mm today). That is inside print tolerance, and a printed fillet is a staircase of
layers. Print Monday's plate as committed. Before adopting the fillet, print the wall test print with it and check
that a motor drops in.

![Peak strain at the lip's corner against the fillet's radius, for cases B and C](fea_fillet.png)

| Lip's corner on the wall's back face | B at the corner | C at the corner | 0.5 mm in from the surface, B / C | Post's top toward the pinion, A / B / C | Least clearance to the seated motor | Plastic added |
|---|---|---|---|---|---|---|
| As printed today: no fillet, the bead rounds it to 0.21 mm | 1.42 % | 0.78 % | 0.35 / 0.16 % | 36 / 369 / 202 µm | 0.11 mm (to the lip itself) | 0 |
| 0.5 mm fillet | 0.89 % | 0.50 % | 0.28 / 0.16 % | 36 / 367 / 201 µm | 0.11 mm | 1.2 mm³ |
| **1.0 mm fillet** | **0.58 %** | **0.33 %** | 0.26 / 0.16 % | 36 / 365 / 200 µm | 0.07 mm | 4.7 mm³ |
| 1.5 mm fillet | 0.44 % | 0.25 % | 0.26 / 0.13 % | 35 / 359 / 197 µm | 0.05 mm | 10.8 mm³ |

Allowed: 1.36 % once and 0.81 % repeated (PLA, [`fea/RESULTS.md`](../../fea/RESULTS.md)). The clearance is with the
motor pushed 0.15 mm toward the lip, as far as its boss's play in the slot lets it go. Centred, it is 0.26, 0.26,
0.22 and 0.20 mm.

- **Which edges.** The three inside edges where the outer rail meets the wall's back face (y 32.233 mm):
  - the rail's outer face, x −48.3 mm, z 6 to 25.05 mm;
  - the lip's top, z 25.05 mm;
  - the lip's 45° lead-in, down to where it meets the lip's inner face (x −46.3, z 23.55 mm).

  These are the edges `fea_wall.py` rounds to 0.21 mm "as printed". The 1 mm back chamfer stays.
- **What stays square.** The lip's inner face, the rail's top and the inner rail. The motor sits on them, flush
  against the wall, so a fillet there would push it off the wall. The fillet ends flush with the lip's inner face.
- **The inner post isn't the same shape.** Its rail has no lip and sits under the motor (x −23.9 to −17.9 mm, top
  z 21.15 mm), so only that rail's vertical outboard edge could take a fillet. B and C as modelled load the outer
  post. Not done.
- **The peak moves onto the fillet.** It sits where the rail's outer-face fillet and the lip-top fillet meet round the
  rail's top outer edge: x −48.33, z 25.08 mm, 0.7 mm behind the back face for 1 mm.
- **More push.** `sweep.json` has up to 11.6 N sideways at friction 0.2 and 15–16 N at effort 4, against B's
  8.2 N. Scaled from B, as `wall-chamfer` does: 0.8 % and 1.1 % with a 1 mm fillet, 0.6 % and 0.9 % with 1.5 mm.
  Both stay under the once limit; today it would be about 2 % and 3 %.
- **Case A, the gear load, doesn't change.** The post's top moves 36.3 µm toward the pinion today and 35.6 µm with
  1 mm. The inner post moves 42.6–42.7 µm in every design. The corner's strain in A falls from 0.18 % to 0.09 %.
- **The mesh holds.** The 1 mm fillet meshed at 0.1 mm instead of 0.2 mm gives 0.59 % for B (0.58 %) and 0.34 %
  for C (0.33 %). The baseline reproduces `fea_wall.json`'s 1.415 % and 0.784 % exactly.
- **Where the fillet ends.** Its flat end, flush with the lip's inner face, carries that face's inside corner with the
  back face up by r × √2 (1.4 mm for 1 mm). That corner is sharp in the model, so its FE peak grows as the mesh is
  refined. Rounded to 0.21 mm as a print rounds it, and meshed at 0.06 mm, it reaches 0.41 % in B and 0.20 % in C
  with 1 mm (0.36 % and 0.18 % with 1.5 mm). That is under the fillet's own peak and under the repeated limit, and
  the fillet's peak doesn't change.

## Does it get in the way? No

Overlap with the fillet's added plastic is 0 mm³ for every radius and every position below.

- **The motor seated** (the vendor STEP, 11HS18-0674S, as `doser_dfa.motor_solids()` places it): 0, 0.35 and 0.7 mm
  back from the wall (the stop's play), each centred and 0.15 mm either way across.
  - The fillet stays behind the plane of the lip's inner face, x −46.3 mm, which already sits 0.2 mm off the
    motor's side.
  - Today the motor comes closest to the lower edge of the lip's lead-in, 0.11 mm. Its long edges are rounded
    3 mm, so its flat side only starts 3 mm above its underside, at z 24.15 mm.
  - The fillet's flat end rises beside that flat side, up to z 23.55 + r × √2 at the back face. So the 1 mm and
    1.5 mm fillets come closer: 0.07 and 0.05 mm, and only within r of the wall.
- **The motor on its way straight down**, from 6 mm over its seat to where it first meets the plate as drawn: let go
  from 0.5 mm toward the wall to 1.75 mm back, in 15 steps, and as far across toward the lip as the boss allows at
  each. That is 0.15 mm while the boss is in the slot's full depth (under 1.0 mm back), 0.65 mm while only the
  0.5 mm counterbore holds it (1.0–1.5 mm back), and 2 mm once it is behind the wall. 84 cases per radius.
  - Let go toward the wall, the wall itself stops it 6 mm over the seat. The back chamfer has to push it back
    before it gets near the lip.
  - The fillet reaches at most r behind the wall's back face. A motor let go further back than r can't reach it.
- **The clips**, both the first clip and the GAP clip, seated: 13.3 mm clear with 1 mm (12.8 mm with 1.5 mm). The
  legs' ends are at z 39.35 mm, and the fillet's top is at z 25.05 + r. Pressing them on only comes down to there.
- **The fingers' sleeves** are 28 mm wide, centred on the motor's middle (`fixtures.py`). Their front edges are
  about 8 mm behind the wall's back face.
- **It prints without support.** Every face of the fillet faces up, back or sideways, as the plate prints.

## The slice (1 mm fillet)

Sliced with `bambu_slice.slice_part()`, the A1 mini, PLA Basic and `bambu_slice.DOSER_PLATE`, as
`sliced/mounting-plate-dfa` was. `fea_fillet.py --slice 1` writes `mounting-plate-dfa-fillet1mm.gcode.3mf` here in
about 20 s. It isn't committed, so that nobody prints it by mistake on Monday.

| Slice | Time | Mass | Supports |
|---|---|---|---|
| `sliced/mounting-plate-dfa` (committed, Monday's) | 2 h 43 min 27 s | 73.67 g | 5.35 g, z 0.2–37.8 mm |
| With the 1 mm fillet | 2 h 43 min 44 s | 73.66 g | 5.35 g, z 0.2–37.8 mm |

- 17 s longer and the same mass to 0.01 g. Both have 274 layers and Studio's one stock warning (no traditional
  timelapse). The fillet adds 4.7 mm³ to the plate's 98,493 mm³.
- It is a check, not a file to print: if the fillet is adopted, `doser_dfa.plate_dfa()` gets it as a step, and the
  plate, the wall test print and their slices are regenerated the usual way.

## What was run

- **The geometry.** [`fea_fillet.py`](fea_fillet.py) takes the section `fea_wall.wall_section(1.0)` cuts from
  `doser_dfa.plate_dfa()` and applies CadQuery's fillet to the three edges. That's the same edge selection as
  `fea_wall.py`'s printed corner, at radius r. Every fillet came out a valid single solid. On the whole plate, 1 and
  1.5 mm add the same volume as on the section.
- **The interference.** OCC booleans and distances between the fillet's added plastic (filleted minus as drawn) and
  the motor's STEP, or each clip's solid (`doser_dfa.clip_solid()`), at each position. On the way down, the motor is
  moved in 0.1 mm steps and stops at the first step that overlaps the plate as drawn by more than 0.001 mm³.
- **CalculiX.** `fea_wall.py`'s own functions: its section, gmsh C3D10 mesh and boxes, PLA as sliced (3 walls,
  25 % grid), held slab, and loads A, B and C. Case A's contact forces are read from `fea_wall.json`.
  - The corner is meshed at r/5: 0.1, 0.2 and 0.3 mm. The baseline uses `fea_wall.py`'s 0.06 mm.
  - The fillet is the corner's radius, so it gets no extra 0.21 mm rounding.
  - The fillet's end, rounded as printed and meshed at 0.06 mm, is run for 1 and 1.5 mm (B and C).
  - The jobs run in parallel, one core each.
- **Reported.**
  - **At the corner:** the peak max-principal strain within r + 0.35 mm of the filleted edges, 0.5 mm or more
    from the loads.
  - **0.5 mm in from the surface:** the peak 0.5 mm or more from the fillet's surface, within r + 2 mm of the
    edges.
  - **The post's top:** the mean movement of the tongue's bearing face on the outer post, as `fea_wall.json`.
- **Run time.** About 10 minutes on 4 cores; `--slice 1` takes 20 s more.

## What's assumed

- **`fea_wall.py`'s model as it stands.** Linear and isotropic, the as-printed moduli, the slab's underside held.
  B and C put everything on the outer post; square, each post takes about half.
- **The fillet prints as drawn.** In 0.2 mm layers, the lip-top part is a staircase of 5 steps for 1 mm. Each step
  is a small inside corner the model doesn't have.
- **The motor goes in square and level.** Turned or tilted let-goes (±1–2° in `wall-chamfer`) weren't swept here.
  With its boss in the slot the motor turns about the boss, so a turn moves its front corner toward or away from the
  wall (as the let-go distances above do), and hardly across toward the lip.
- **The boss's play in the slot is 0.15 mm a side,** from the CAD (22.3 mm slot, 22 mm boss), and 0.65 mm in the
  0.5 mm counterbore. A print that comes out tight or loose changes both the play and the clearances.
