# Forces, torques and stresses for Monday's build (#94)

This covers the arm-built doser in [`../../arm-doser/`](../../arm-doser/README.md), the motor clip, and the
arm's finger sleeves. Two sources:

- Closed forms, in [`../shigley.py`](../shigley.py) → [`../shigley.json`](../shigley.json). Each one names its
  section of Shigley's *Mechanical Engineering Design* (10th ed.).
- CalculiX finite elements, in [`fea_parts.py`](fea_parts.py) → [`fea.json`](fea.json), with the design changes
  in [`iterate.py`](iterate.py) → [`iterations/`](iterations/).

Nothing here has been printed or pressed. Every number is computed. Inputs are measured from the CAD where they
can be, and assumed (and said so) where not.

**Status, 20 Dec 2026, 08:25 UTC:** every case and iteration below has run.

## How "as printed" is modelled

Each part is meshed in gmsh (10-node tetrahedra). Each element then gets the stiffness of the printed region it
falls in, from that part's own Bambu Studio settings. This is the region route, not
[`../../as_printed.py`](../../as_printed.py)'s voxels.

- **Walls:** within n × line width of a side face: 0.83 mm for 2 walls, 1.23 mm for 3, 1.64 mm for 4.
- **Top and bottom shells:** within 1.0 mm of an up-facing face and 0.6 mm of a down-facing one.
- **Moduli:** walls and shells get Bambu's TDS in-layer modulus × 0.90:
  - PLA Basic: 2580 × 0.90 = 2322 MPa.
  - PETG HF: 1810 × 0.90 = 1629 MPa.
  - Where the 0.90 comes from: `as_printed.py`'s bead-by-bead model of the motor clip's sliced leg came out 0.90 as
    stiff as the same CAD solid at the same modulus.
- **Sparse infill:** E × ρ², grid at ±45°: PLA at 15 % is 58 MPa, at 25 % 161 MPa, at 40 % 413 MPa.
- **The PETG snaps** are sliced at 3 walls and 100 %, so they are all "wall".
- **Check against `as_printed.py`:**
  - At 0.6 mm of spread, this model gives 0.83 N for the motor clip's leg; the voxel model gave 0.86 N.
  - Bending strain: 0.56 % here against 0.51 % there.

**Allowable strain**, bending along the beads (every snap flexes in its layers):

- **One-time assembly:** the TDS tensile strength over the modulus.
  - PLA: 35 / 2580 = 1.36 %.
  - PETG: 34 / 1810 = 1.88 %.
- **Repeated assembly:** 60 % of that, following Bayer's *Snap-Fit Joints for Plastics* design guide.
  - PLA: 0.81 %.
  - PETG: 1.13 %.
  - This applies to anything meant to come off again: the hinge caps (README risk 5), the collar clip (sized on
    the first doser) and the motor clip.

**Push to seat:** the force at the barb × (μ + 1)/(1 − μ) per member. That is a 45° lead-in at μ = 0.35, as in
`snap_forces.py`.

**Inside corners:** a printed inside corner in the layer plane is rounded by the bead, to about 0.21 mm (half the
line width). The three highest-strain snaps (hinge cap, collar clip, motor clip) were also meshed with that radius
at 0.06 mm. At a sharp corner the FE peak keeps growing as the mesh gets finer.

![FE strain and push for each snap](snaps.png)

## Snaps: deflected to the barb's full depth

| Snap | Push, FE (formula) | Bending strain at the root, formula | FE, 0.5 mm or more from the root | FE peak at the root's inside corner | Allowed: once / repeated | Verdict |
|---|---:|---:|---:|---:|---:|---|
| Hinge cap, 1 prong, 0.6 mm (PETG) | 9.1 N (10.2) | 1.26 % | 1.06 % | **2.11 %** (printed corner); 2.46 % sharp | 1.88 / 1.13 % | **Fails** at full depth. At the 0.5 mm it really bends, 1.76 %: once only, just |
| Collar clip, 2 legs, 0.45 mm (PETG) | 9.8 N (10.7) | 0.99 % | 0.78 % | **1.61 %** (printed corner); 1.84 % sharp | 1.88 / 1.13 % | OK once. **Over for repeated use** (1.43 % at the 0.4 mm it really bends) |
| Motor clip, 2 legs, 0.6 mm (PETG) | 3.5 N (4.1) | 0.65 % | 0.56 % | **0.99 %** (printed corner); 1.17 % sharp | 1.88 / 1.13 % | OK, also for repeated use |
| Stand pin, 13.8 mm grip, 2 prongs, 0.3 mm (PETG) | 7.6 N (10.1) | 0.71 % | 0.46 % | 0.50 % (the slot's round end) | 1.88 / 1.13 % | OK |
| C-clip, 2 hooks, 0.7 mm (PLA) | 6.8 N (7.0) | 0.43 % | 0.41 % | 1.09 % (sharp) | 1.36 / 0.81 % | OK (one-time) |
| Servo, 2 hooks, 1.3 mm (PLA) | 2.3 N (2.3) | 0.40 % | 0.36 % | 0.75 % (sharp) | 1.36 / 0.81 % | OK |

Notes on the table:

- **What they really bend.** The hinge cap's prong stands 0.1 mm off its seat's wall, and the collar clip's legs
  0.05 mm off the ears. So as fitted they bend 0.5 mm and 0.4 mm, not their barbs' full 0.6 and 0.45 mm (iterations
  below).
- **Every push is under 15 N** at μ 0.35, and so the arm can push every snap.
- **Friction 0.5** puts the hinge cap, collar clip and the 13.8 mm stand pin at 15–16 N in the closed form
  (`shigley.json`, at the TDS modulus and the barbs' full depth). With the FE's stiffness and what they really bend,
  they stay under 15 N even then: 11 N, 13 N and 11 N.
- **The README's pushes** (`snap_forces.py`) used E = 3500 MPa for PLA and 2000 for PETG. The printed moduli are
  lower, so the FE pushes come out 10–30 % below the README's.
- **Remaining snaps.** The solenoid strap (0.54 %) and the other two stand-pin lengths (0.52 % and 0.56 %) have
  only closed forms, all well inside the allowables.
- **Where the formula and the FE differ:** the formula's root strain is 5–55 % above the FE's bending strain (the
  stand pin's the most). The formula takes the root as rigid; in the FE the block under the root gives, so the root
  strain falls.
  - That only holds away from the corner. At a printed inside corner the FE strain is 1.5–1.7 times the formula's
    (hinge cap, collar clip, motor clip), and up to 2.5 times at the sharp ones. This is the number that cracks a
    snap, and the formula can't see it.
- Computed (FE and formula). Geometry is measured from `arm_doser.py`'s own builders, which rebuild the
  committed STEPs to within 0.001 cm³.

### The hinge cap holding the pin down

The cap's job is to hold the plate's pin down against the gears' lift. From the gears alone that is 40 N a side
at the servos' stall. The README puts 64–80 N on the barb, because the block pivots on the tower behind it. The barb's catch
face sits 1.1 mm outside the prong's centre line. A pull on it therefore bends the prong, and the bending peels
the barb out of its pocket. This case is from `fea_parts.py case_hinge_cap_hold`:

| | FE | Closed form (`shigley.json`) |
|---|---:|---:|
| Barb slides out, frictionless | 0.021 mm per N | |
| Lets go with no friction (0.5 mm overlap) | **23 N** | 44 N |
| Friction at the catch that stops it sliding out | 0.16 | 0.155 |
| Prong's strain at 80 N (frictionless), away from the root and barb | **2.94 % (48 MPa)** | |
| Load at which the prong reaches PETG's 34 MPa | **about 57 N** | |
| Prong's strain at 40 N (the lift alone) | 1.47 % (24 MPa) | |

- **Friction:** printed PETG on PLA is well over 0.16, so the barb shouldn't slide out. Below μ 0.1 it would let go
  at about 61 N.
- **Strength:** at 64–80 N the prong itself goes past PETG's strength (34 MPa) in bending, though the barb's shear
  (165 N) is fine. So the cap fails at the servos' stall on bending, not on its barb.
- **At the lift alone** (40 N, if the block didn't lever on the tower behind the barb) it holds at SF 1.4.
- **The lift can be more than 40 N.** If the servos drive the plate down onto a stop under the slab's far end (the
  Base is 1° past level there), the stop's reaction adds to the gears' lift. The plate FE below puts 63 N on the
  seat's top then (56 N if the stop were a simple support), so the barb would see 1.6 times that, about 90–100 N.
  Driven the other way, the seat's top sees 17 N. Where the stop is, is assumed.
- **The lever.** The tongue bears on the pin's crown 3.3 mm in front of the barb's catch. The block's back edge is
  5.8 mm behind it, which gives 1 + 3.3 / 5.8 = 1.6, the low end of the README's 1.6–2.

## Hinge pins (Ø6 PLA, printed on the plate)

- **The load is bigger than the README's.** At stall each 1 N·m servo drives its 14T module-1.3 pinion against the
  28T gear with W_t = 1000 / 9.1 = 110 N. Because the pinion sits directly under the hinge, that 110 N is
  horizontal, and the tower's seat walls react it. The radial W_r = 110 × tan 20° = 40 N is the README's lift. So
  each pin carries the resultant, **117 N**, not 40 N. The servo stall torque is assumed from the README's "about
  4000 N·mm" for two servos through 2:1 gears.
- **Where the load goes** is what decides the pin. The gear's force can go straight through the pin's short stub
  into the tower, or around through the gear's link, the slab and the knuckle to the pin's other end.

Closed forms at the tower's face (`shigley.json`), stresses in the printed walls (the section with its 3 walls
only), against PLA's 35 MPa:

| How the plate shares the gear's load | Ø6 printed (now) | Ø8 printed | Ø6 steel dowel |
|---|---:|---:|---:|
| All through the gear's end (a cantilever) | **47 MPa, SF 0.75** | SF 1.5 | SF ≥ 10 |
| Gear and knuckle share it (a clevis pin) | **34 MPa, SF 1.04** | SF 2.1 | SF ≥ 10 |
| Rigid plate (fixed at both ends) | 7.5 MPa, SF 4.7 | | |

FE of the pin alone (`fea.json` "pin"), as printed (3 walls, 25 %; 66 % of elements are wall or shell):

- **Rigid plate** (gear and knuckle segments one rigid body): 10–12 MPa at the seat's edges, **SF 3.0–3.5.**
- **All through the gear's end:**
  - The moment at the tower's face is set by statics: 117 N × 6.6 mm = 770 N·mm.
  - 1 mm inside the seat, the section still carries 344 N·mm and its walls 31 MPa (**SF 1.1**). 3 mm in, it is
    230 N·mm and 23 MPa.
  - At the seat's edge, this model's rigid seat makes a singular corner (175 MPa, not a real number). The closed
    form's 47 MPa stands there.
- **The README's own case** (40 N lift only, gear end): 13 MPa 1 mm inside the seat. That is close to the README's
  "about 6 MPa" only if the plate shares the load.

### The pin in the plate (`fea.json` "plate-hinge")

The pin-only cases above bracket the answer, so the plate was modelled too, to see which way the load goes:

- **Model:** the half of the plate with the left hinge, from its own STEP (`arm-doser/cad/mounting-plate-arm.step`),
  as printed (3 walls, 25 %), 130k nodes. The right half mirrors it, so the cut is a symmetry plane.
- **Seat:** the tower holds the pin radially on the arc that faces the load (±60°) and lets it turn.
- **Load:** 110 N + 40 N on the lowest tooth of the 28T gear, where the pinion pushes it.
- **Stop:** the gear's torque goes to a stop under the far end of the slab. That is assumed: something has to hold
  the plate for the servo to stall.

| Load | Through the gear's stub / round through the knuckle | Moment: in the gap by the gear / 1 mm into the seat | Stress in the walls 1 mm into the seat | SF on 35 MPa |
|---|---:|---:|---:|---:|
| Stall, the gear pushed toward +y (the far end driven up) | 70 % / 29 % | 217 / 285 N·mm | 27.0 MPa | **1.3** |
| Stall, toward −y (the far end driven down onto a stop) | 77 % / 31 % | 97 / 132 N·mm | 13.6 MPa | 2.6 |
| The lift alone, 40 N up | 98 % / 2 % | 76 / 104 N·mm | 10.3 MPa | 3.4 |

A finer mesh over the seat's last 1.5 mm (0.3 mm elements instead of up to 0.6) changes the +y row by 3 % or less:
70 % through the stub, 221 / 288 N·mm, 26.1 MPa (`fea.json` "plate-hinge-finer-mesh").

- **The moment is far below the cantilever's 770 N·mm.** The pin is one piece with the gear, which is stiff and
  held by its link to the slab. So the gear's force goes into the pin right at the gear's inner face, not 6.6 mm out
  at the gear's middle. The stub then works like a short beam held at both ends.
- **The weak spots are the two edges of the 0.44 mm gap** between the gear and the tower, both at the edge of the
  pin's flat. In the +y case:
  - the stress climbs from 27 MPa 1 mm into the seat to 56 MPa at the seat's edge;
  - it is 48 MPa in the gap;
  - it is 58 MPa where the pin meets the gear's face;
  - 0.3 mm into the gear it is back to 27 MPa.

  Both edges are sharp in the model, so those peaks depend on the mesh and are upper bounds. A printed inside
  corner is rounded to about 0.2 mm, and the tower's edge bears less sharply than a rigid seat, but both still
  concentrate stress.
- **The seat takes the 110 N side load in full.** Vertically it takes 17 N (+y) or 63 N (−y), because the stop's
  reaction subtracts from or adds to the 40 N lift.
  - The −y case is the plate's far end driven down onto a stop under it, such as the Base 1° past level.
  - That 63 N goes up into the hinge cap (see the cap's holding, above). It includes a small couple from the stop
    being an 8 mm strip; a simple support would give 56 N.

**Verdict.** At the servos' stall the printed Ø6 pin is at SF 1.3 in its walls a millimetre from the gap, in its
worse direction. That is under the SF 2 target. At the gap's edges the model passes PLA's strength, so a stall may
start a crack there. The cantilever case had it breaking on the first stall; the plate model doesn't.

Two servos that fight each other would hold that load continuously, and PLA creeps under it. That happens if their
pinions are pressed out of phase, or the servos are centred differently. In normal running (no stall) the pin is
fine.

Fatigue, closed form (rough; endurance assumed at 25 % of UTS, 8.75 MPa at 10⁶ cycles, for printed PLA):

- **Normal tilting** (0.6 kg on the plate and a 400 N·mm holding moment, assumed): 5.5 MPa at most. Goodman
  n ≥ 2.5, infinite life.
- **Stall cycles** (0 → 117 N), on a straight S–N line from the strength at 1 cycle to the endurance at 10⁶ (with
  Goodman for the mean stress):
  - The plate FE's 27 MPa (+y) lasts about 10³ stalls; its 13.6 MPa (−y) is infinite. The edges of the gap are
    worse, and this mesh can't say by how much.
  - The closed-form brackets: the cantilever fails on the first stall, the clevis lasts about 4, the rigid plate is
    infinite.
- **Contact on the seat's side wall:** Hertz gives 38 MPa at stall, about PLA's yield, so expect the seat to bed
  in a little. The average bearing pressure is only 1.6 MPa.

## Press fits

Closed forms, `shigley.json` "press_fits". Shigley Sec. 3-16 and the torque capacity of Sec. 7-8.

**Servo pinion's Ø5.6 × 4.7 mm socket on the 25T spline.** The spline's OD is assumed 5.9 mm (MG996R type); measure
a real one.

- The PLA yields: the bore's hoop strain is 5.4 %, so the spline ploughs its own grooves.
- **Push: about 280–490 N at μ 0.35. The arm can't** (19–33 × its 15 N).
- Once broached, the teeth hold 2.6 N·m in shear against the 1 N·m stall. The flanks bear 20 MPa at stall, **SF 1.8**.
- Recommendation: a person presses these when centring the servos, since the tester is in hand anyway.

**20T pinion on the NEMA 11's Ø5 D-shaft.**

- The CAD's bore is Ø5.2, with its flat 2.1 mm from the axis: a 0.2 mm clearance. PR #170 relies on the print
  closing it up.
- Each 0.01 mm of diametral interference adds about 210 N of push.
- With 15 N the arm reaches about 1 µm of interference. A bore that prints 0.05 mm tight needs about 1 kN
  (an upper bound, since bead ridges crush first).
- The D-flat carries the 10 N·cm holding torque at **SF 4.2** whatever the fit.

**Lever press.**

- The build plan's 5:1 lever (75 N) only suits a slip fit.
- Size it **10:1 (150 N)**, with three 0.1 mm crush ribs 3–4 mm long in the bore.
- Lever: 12 × 16 mm PLA, 150 mm from pivot to the arm. 10.5 MPa, SF 3.3, 3.1 mm of deflection, 100 mm of arm
  travel per 10 mm of press.
- A hard stop sets the pinion's depth. The motor is nested by its face, so the press load stays off the arm and
  off the motor's bearings: the motor is rated 7 N axial while running.

## Auger cap thread

Closed form, Shigley Sec. 8-2. The thread is measured from `auger-cap-arm.step`:

- 3.5 mm pitch, single start, right hand.
- Minor diameter 23.5 mm, major 27.0 mm.
- 24.5 mm engaged, 7.0 turns.

Torque to seat it:

| Preload | Torque | SF on J6 |
|---|---:|---:|
| 20 N | 0.19 N·m | 7.4 |
| 50 N | 0.47 N·m | 3.0 |
| 100 N | 0.94 N·m | 1.5 |

J6's limit is assumed at 1.4 N·m (1.5 A × 0.96 N·m/A). The thread self-locks.

- **Time:** 7 turns in 80° strokes is 32 strokes with a regrip each, about 6 min.
- **A quarter-turn bayonet** would take one stroke (about 6 s) at about the same torque. That changes
  powder-doser's auger and seal, so it is theirs to adopt.

## Gears (Lewis, Shigley Sec. 14-1)

| Gear | Load | σ | SF on 35 MPa |
|---|---|---:|---:|
| 20T pinion, module 1.0 | holding torque 10 N·cm | 3.5 MPa | 10 |
| 44T on the auger, module 1.0 | holding torque 10 N·cm | 2.8 MPa | 12.5 |
| 14T servo pinion, module 1.3 | servo stall 1 N·m | 25 MPa | **1.4** |
| 28T on the plate, module 1.3 | servo stall 1 N·m | 19.7 MPa | 1.6 |

These are #193's own margins; the redesign doesn't change the gears. The tilt drive is the thin one at stall, and
the hinge pin (above) is thinner still.

## #193's screws, for comparison

Closed form (`shigley.json` "screws_193"): T = K F d, with K = 0.2 and the preload limited by PLA's bearing under
the head, plus an ISO 2320 nylon locknut's prevailing torque (approximate).

- **Workload:** the 25 screws and 12 stand bolts come to about 1500 wrist strokes of 80°, about 4.9 h of arm time.
  The nuts need holding too.
- **Torque:** the M5 hinge locknuts (1.6 N·m) and the stand bolts (about 1.8 N·m, assumed M6) are over J6's
  assumed 1.4 N·m.

## The arm's finger sleeves

The sleeve CAD exists on another branch (`end-effectors/auger-swap/`, branch `claude/issue-42-20261026-0528`;
printed in issue 55: PLA, 4 walls, 40 % grid). But it wraps AgileX's aluminium finger, whose model isn't in the
repo. So this is the plain 8 × 28 mm section the request allowed:

- PLA as sliced (4 walls, 40 %).
- Held at the gripper's finger plate, 69.5 mm from the flange (from the auger-swap README).
- Out to the fingertip.

| | 162 mm sleeve (now) | 115 mm assembly sleeve |
|---|---:|---:|
| Free length | 92.5 mm | 45.5 mm |
| 40 N grip at the tip: deflection (FE) | **4.5 mm** | 0.55 mm |
| 40 N grip: stress at the root, SF on 35 MPa | 14.6 MPa, SF 2.4 | 6.9 MPa, SF 5.0 |
| 15 N push along it, 4 mm off-centre and 5° off-axis: tip moves | 0.04 mm | 0.01 mm |
| Buckling under a push along it (FE; Euler) | 671 N; 673 N | 2660 N; 2781 N |

- **The push is harmless** either way.
- **The grip is what bends a plastic finger.** The bar above is the sleeve carrying the grip on its own.
- **The 162 mm sleeve doesn't do that.** It wraps AgileX's aluminium finger for the finger's 71 mm, so only about
  22 mm of plastic sticks out past it. A closed form with the finger as a tapered aluminium beam (`fea.json`
  "sleeve-162-on-finger") gives 0.07–0.08 mm at the tip and 3.4 MPa in the plastic where the finger ends (SF 10).
  The finger's sizes are from the auger-swap README: 56 × 24.5 mm at the carriage, 20 × 7 mm at the tip. Taking it
  solid is assumed; 0.6 times as stiff (for the channel down its back) gives the 0.08 mm.
- **A 115 mm fingertip is shorter than the stock finger** (its tip is at 140 mm). So an "assembly sleeve" that
  short has to replace the finger, on the gripper's carriage. The bar models exactly that: 0.55 mm and SF 5 at a
  40 N grip.
- **What a shorter finger buys** is less moment on the gripper's carriages: 40 N × 92.5 mm = 3.7 N·m against
  1.8 N·m.

![Hinge pin stress at stall, and the sleeves' deflection under a 40 N grip](pin_sleeves.png)

## Recommended changes

**For Monday, with the parts as printed:**

- **Keep the tilt servos off stall.** Set their end points so the plate never drives onto the Base or another
  stop, and centre and phase the two servos alike so they don't fight. At stall the hinge pins are at SF 1.3 (and
  past PLA's strength at the edges of the tower gap), and the caps' prongs are past PETG's strength. In normal
  running both are fine.
- **Snap each hinge cap on once and leave it.** Its root sees 1.76 %, just under the one-time 1.88 %.
- **Fit the collar clip once if you can** (1.43 % against 1.13 % for repeated use).
- **Press the servo pinions by hand** (280–490 N), and the 20T pinion in a press, not with the arm.
- **Plan on 32 wrist strokes (about 6 min) for the auger cap.**

**For the next print** (each one in the iterations below, with its slice):

1. **Hinge cap, going on:** 0.5 mm root fillets and the cavity 1.5 mm taller, so the prong is 12.2 mm long.
   - The peak strain at the real 0.5 mm falls from 1.76 % to 1.02 %, under the repeated-use 1.13 %.
   - The push falls from 7.7 N to 5.5 N.
   - Both caps take 0.4 g and 60 s more, with no support. The cap grows 1.5 mm taller.
   - The 3 mm taller cap gives 0.81 % and 3.9 N.
2. **Hinge cap, holding:** the prong's bending limits it to 52–57 N whatever its length; a 2.0 mm prong reaches
   65 N. At stall the barb sees 64–100 N, so no prong size on its own gets to SF 2. Change the load path:
   - a second flexing prong down the seat's front, with its barb in a pocket in the front wall, and the cap bearing
     on the pin's crown between the two. Each barb then takes about half the lift, with no lever: about 32 N of the
     63 N. By superposing the one-prong FE results:
     - two 1.6 × 13.7 mm prongs push on with 2 × 3.9 = 7.8 N (11 N at μ 0.5) and hold to about 2 × 53 = 106 N:
       SF 1.7 on 63 N, 2.6 on the gears' 40 N;
     - two 2.0 mm prongs would hold to 130 N (SF 2.1), but need 2 × 7.4 = 14.8 N to push on, at the arm's limit;
   - or the block carried further back along the tower's top. The lever falls from 1.6 to about 1.2 if it bears
     20 mm behind the barb, which isn't enough alone.

   Both change the Base's towers or need its CAD (#193's cache), so neither is modelled here. Keeping the servos
   off stall avoids the load altogether.
3. **Hinge pins:** a Ø6 × 40 steel dowel pressed into the plate (the build plan's own idea, job 4f), SF ≥ 10. Or a
   Ø8 printed pin: about SF 1.8 at stall (estimated), with Ø8.2 seats and the caps moved out 1 mm. Each pin slices
   with 0.17 g and 19 s more than the Ø6.
4. **Collar clip:** 0.5 mm fillets where the legs meet the bridge.
   - At the 0.4 mm it really bends: 1.43 % → 1.08 %, inside both allowables.
   - The push goes from 8.9 N to 9.4 N, with the same filament and 1 s more.
5. **Presses:** the 20T pinion in a 10:1 lever press (150 N) with three 0.1 mm crush ribs in the bore, not the
   plan's 5:1.
6. **Auger cap:** a quarter-turn bayonet, one stroke instead of 32, if powder-doser agrees.

## Iterations

[`iterate.py`](iterate.py) changes one feature at a time. For each change it:

- builds a small CadQuery model of the feature (the builders in `fea_parts.py`, with the new sizes);
- runs the same CalculiX case as the original;
- writes STEP and STL into [`iterations/`](iterations/);
- slices it in Bambu Studio 02.09.02.62: the A1 mini, the part's own material and settings, and supports allowed
  anywhere except under bridges (`slice_doser.py`'s probe).

The originals go through the same export and slice, so the times compare like for like. They match
`arm-doser/slicing.json`: both hinge caps 2.77 g and 908 s, the collar clip 0.44 g and 614 s.

The slices here were redone on 21 Dec with the A1 mini's own start G-code, which loads the filament from the AMS
lite; so were those in `arm-doser/sliced/`, each with its printer's own. Before then they all started with Studio's
generic start G-code, which loads none. The parts and settings are the same. Each slice here is 6 to 7.5 min longer
and 0.01 to 0.02 g lighter, and the differences between the variants moved by 5 s at most.

- The STEPs are in `arm_doser.py`'s level frame, not #193's part frames.
- The `-print.stl` files are turned as they print.
- Nothing in `arm-doser/` was changed.

### Hinge cap, going on

PETG, 3 walls, 100 %. The prong stands 0.1 mm off the seat's wall, so it bends 0.5 mm as its 0.6 mm barb passes.
The strain is the FE's peak at the prong's root.

| Variant | Prong, thick × free length | Push at 0.5 mm (0.6 mm) | Peak strain at 0.5 mm (0.6 mm) | Within once 1.88 % / repeated 1.13 % | Both caps: filament, time, support |
|---|---|---:|---:|---|---:|
| Now (printed 0.21 mm corner) | 1.6 × 10.7 mm | 7.7 N (9.3) | 1.76 % (2.11) | once only, just | 2.77 g, 15 min 8 s, 0 g |
| 0.5 mm root fillets | 1.6 × 10.7 mm | 8.1 N (9.7) | 1.41 % (1.69) | once only | 2.78 g, 15 min 31 s, 0 g |
| Fillets, cavity 1.5 mm taller | 1.6 × 12.2 mm | 5.5 N (6.6) | **1.02 %** (1.22) | **both** | 3.15 g, 16 min 8 s, 0 g |
| Fillets, cavity 3 mm taller | 1.6 × 13.7 mm | 3.9 N (4.7) | **0.81 %** (0.97) | **both** | 3.53 g, 16 min 38 s, 0 g |
| 2.0 mm prong, fillets, 3 mm taller | 2.0 × 13.7 mm | 7.4 N (8.9) | 1.25 % (1.50) | once only | 3.56 g, 16 min 49 s, 0 g |

- **The longer prongs make the cap 1.5 or 3 mm taller.** The barb and the tower don't change.
- Check that the taller cap clears the plate at full tilt. That check needs #193's cache, so it wasn't run here.

### Hinge cap, holding the pin down

Same FE as above (`case_hinge_cap_hold`), for each variant:

| Variant | Lets go with no friction | Self-locking above μ | Prong at the 40 N lift | Load that takes the prong to 34 MPa |
|---|---:|---:|---:|---:|
| Now (sharp root) | 23 N | 0.16 | 1.47 % (24 MPa) | about 57 N |
| 0.5 mm root fillets | 24 N | 0.17 | 1.60 % (26 MPa) | 52 N |
| Fillets, 12.2 mm | 19 N | 0.15 | 1.57 % (26 MPa) | 53 N |
| Fillets, 13.7 mm | 15 N | 0.13 | 1.57 % (26 MPa) | 53 N |
| 2.0 mm prong, 13.7 mm | 25 N | 0.15 | 1.28 % (21 MPa) | **65 N** |

- **Length doesn't change the holding strength.** The pull bends the prong through the barb's offset from its centre
  line, and that offset doesn't depend on the length.
- **Friction:** printed PETG on PLA is well above these μ, so the barb won't slide out.
- **The limit is the prong's bending strength, 52–57 N.** That is above the 40 N lift, but below the README's
  64–80 N at stall.
- **A 2.0 mm prong holds to 65 N**, the bottom of the README's range, but not 80 N (42 MPa there). It is back
  over the repeated-use strain going on (1.25 %). No single prong does both.

### Collar clip

PETG, 3 walls, 100 %. Its legs stand 0.05 mm off the ears, so they bend 0.4 mm as the 0.45 mm barbs pass.

| Variant | Push at 0.4 mm (0.45 mm) | Peak strain at 0.4 mm (0.45 mm) | Within once / repeated | Filament, time, support |
|---|---:|---:|---|---:|
| Now (printed 0.21 mm corner) | 8.9 N (10.0) | 1.43 % (1.61) | once only | 0.44 g, 10 min 14 s, 0 g |
| 0.5 mm fillets at the legs' roots | 9.4 N (10.5) | **1.08 %** (1.22) | **both** at the 0.4 mm it bends | 0.44 g, 10 min 15 s, 0 g |

### Hinge pin, Ø8 printed

- **The change:** a Ø8 pin, flat 3.4 mm below the axis. The seats would become Ø8.2, and the caps' tongue and prong
  move out 1 mm. Those are on the Base, and aren't modelled here.
- **Pin-alone FE** (3 walls, 25 %), with all the load through the gear's end: 1 mm into the seat it carries
  324 N·mm and 22.8 MPa (SF 1.5). The Ø6 carries 344 N·mm and 31.4 MPa (SF 1.1).
- **In the plate** (estimated, not run): scaling the plate FE's Ø6 result by that same 0.73 gives about 20 MPa,
  SF 1.8, in the worse direction.
- **Slice:** the pin between a gear hub and a knuckle block, as on the plate (PLA, the plate's settings).

  | | Filament | Time | Probe's support |
  |---|---:|---:|---:|
  | Ø8 | 9.05 g | 30 min 5 s | 0.19 g |
  | Ø6 (now) | 8.88 g | 29 min 46 s | 0.16 g |

  - Both put a little support under the pin's flat, where it bridges the 13 mm tower gap. The README found the
    same on the real plate, which is printed with supports off and bridges it.
  - The Ø8's flat is 4.2 mm wide (the Ø6's is 3.2 mm). Its edges overhang at the same 32° from flat.
- **A Ø6 steel dowel** (SF ≥ 10, closed form) is the stronger fix, but it needs a hole through the gear and the
  knuckle in place of the printed pin.

### Not iterated

- **The press fits.** The fix is a tool (the 10:1 lever press) or a person, not a part's size. The push with crush
  ribs needs a plastic model. Closed forms only.
- **The hinge cap's holding at stall.** It needs a different load path (recommended change 2), which changes the
  Base's towers.
- **The motor clip.** With its printed 0.21 mm corner it is 0.99 %, under the repeated-use 1.13 %, so it needs no
  change.

## Files

| File | What |
|---|---|
| [`../shigley.py`](../shigley.py) → [`../shigley.json`](../shigley.json) | Closed forms, each with its Shigley section, inputs (measured or assumed) and result |
| [`fea_parts.py`](fea_parts.py) → [`fea.json`](fea.json) | The FE cases. CalculiX decks are written to `$FEA_WORK/monday-fea` (default `/tmp`) |
| [`iterate.py`](iterate.py) → [`iterations/`](iterations/) | Changed features (results in `fea.json` "iterations"). For each: `<name>.step` and `<name>.stl` in the level frame; `-print.stl` turned as it prints (`-both-print.stl`: both hinge caps, as sliced); `.gcode.3mf`, the A1 mini slice |
| [`figures.py`](figures.py) → [`snaps.png`](snaps.png), [`pin_sleeves.png`](pin_sleeves.png) | The figures |

```bash
OMP_NUM_THREADS=2 python fea_parts.py     # about 30 min on 2 cores; needs ccx, gmsh, cadquery
OMP_NUM_THREADS=2 python iterate.py       # about 20 min; needs Bambu Studio too (../../bambu_slice.py)
python figures.py
python ../shigley.py
```
