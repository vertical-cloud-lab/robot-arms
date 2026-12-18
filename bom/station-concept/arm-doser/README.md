# The #193 doser, changed so the arm can build it (#94)

The [build plan](../full-build-plan.md) lists every job a person still does to build one of
powder-doser's #193 dosers. This folder redesigns the doser itself so that the PiPER can do all of
them except soldering and wiring. Nothing changes in how the doser doses or how it is set up.

- **Every screw and nut is gone.** #193 has 42 screws and nuts per doser and 12 stand bolts with
  their nuts. Snaps, pegs and printed clips take their places, in the same holes and at the same
  positions.
- **No tools.**
- **No support material to snap off.**
- **Straight pushes.** Every snap goes home with a straight push of at most 12.5 N, within the
  arm's 1.5 kg payload. The auger's cap still screws on, in short turns of the wrist.

Every part is changed in CadQuery from #193's own parts, at #193's own position, so the checks
compare like with like. None of it has been printed or tried on the arm yet.

![#193 as it is, and as changed](figures/arm_doser.png)

| | #193 | Changed |
|---|---|---|
| Screws, bolts and nuts | 42 + 12 stand bolts and nuts | none |
| Hand tools | a driver for each screw size, and spanners for the nuts | none |
| Support material to remove | 13.4 g: 5.5 g on the plate and 6.6 g on the auger at powder-doser's settings, and 1.4 g on the Base | none |
| Printed parts per doser | 14 | 30: the same parts, most of them changed where they meet, plus 2 hinge caps, a solenoid strap, a collar clip, this PR's motor clip and 12 stand pins (8.4 g of PETG) |
| What a person still does | everything | solders the board; wires the stepper, servos, solenoid and board; centres the servos with a tester before their pinions go on; sets the doser up over its balance |

The table counts the printed parts this way:

- **#193's 14 printed parts:** the plate, the collar's base, the Base, the auger and its cap, 2
  C-clips, the tap collar, 2 servo pinions, the stepper pinion and 3 stand brackets. The legs are wood.
- **The redesign's 30:** the collar's base is now printed with the plate, so the 14 become 13. To
  those add 2 hinge caps, a strap, a collar clip, the motor clip and 12 stand pins:
  13 + 2 + 1 + 1 + 1 + 12 = 30. The stand brackets are unchanged.
- **Print aids:** the two gear cradles and the auger's sleeve aren't counted. They come off with the
  print and are reused or recycled.

## What changes, joint by joint

The rows follow powder-doser's own
[fastener table](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/assembly/README.md#fasteners-joint-by-joint).
The first two rows have their own sections below.

| Joint in #193 | Fasteners | Changed to | What keeps it working the same |
|---|---|---|---|
| Hinge: 28T gear, Base tower, plate knuckle | 2 × M5 × 40 + locknut | Ø6 pins printed on the plate drop into open-top seats in the towers, and a snap cap (PETG) holds each one down | Hinge axis exactly where #193's is. Radial play goes from up to 0.7 mm to 0.2 mm across |
| Servo to the Base's posts | 8 × M3 × 14 + locknut | Each servo is pushed down into channels. A hook snaps over the top of each mounting tab, and stops close the tabs' ends | The servo sits where its screws held it, so its pinion meshes the plate's 28T gear as before |
| Servo pinion to the servo | 2 × M3 × 10 into the shaft | A 4.7 mm socket in the pinion, pressed onto the servo's 25T spline, which cuts its own teeth in the plastic. The M3 hole stays | Same pinion and position. The press sets its angle so the plate drops in level |
| Stepper to the plate | 4 × M2.5 × 8 | This PR's slot, cradle and motor clip ([`../dfa/`](../dfa/)) | Unchanged from the PR: the slot's walls set the centre distance as the bore did |
| C-clip to the plate | 4 × M3 × 20 + locknut | Two 1.2 mm hooks on each clip snap down through slots in the plate. Their barbs catch in pockets under the slab. The screw holes stay | Clips at #193's positions, so the auger's axis doesn't move |
| Tap-collar base, 2 holes | M3 × 25 and M3 × 30 + locknuts | Printed as part of the plate, its holes filled | Same shape and position. It is still the collar's stop |
| Tap-collar clamp | M3 × 20 + locknut | A printed U (PETG) pushed down over the collar's two ears. Its barbs catch in grooves in the ears | Holds the split at its printed width, which sets how the collar fits the turning tube. Also drawn closing 0.3 and 0.6 mm, to tune on the first doser |
| Solenoid to the tap collar | 2 × M3 × 5 into the solenoid's ears | Two pegs on the collar's flange, in the screws' places. The solenoid's ears drop onto them by their own M3 holes, and a printed strap (PETG) over the solenoid catches behind the flange | The solenoid sits where the screws held it, so the plunger's line and its gap to the tube are unchanged |
| Side and back stand brackets to the Base | 6 bolts + nuts | Printed push pins (PETG) in the same 7 mm holes. The two under the plate sit in 2.2 mm counterbores | Brackets, Base positions and every adjustment hole unchanged |
| Wood legs to the stand brackets | 6 bolts + nuts | The same push pins | Legs, height holes and height unchanged |
| The auger's cap | screws on, about 7 turns | The same thread, with two lugs to grip | Same thread and seal |

### The hinge

The plate can only go on straight down if the hinge is open at the top:

- **On the plate:** a Ø6 mm pin is printed on each side, from the 28T gear to the knuckle. It has a
  flat on its underside, 2.55 mm below the axis, so it prints as a clean bridge across the tower's
  gap. With the plate level, the flat lowers the pin's seat by 0.02 mm.
- **On the Base:** each tower's hole becomes a 6.2 mm seat open at the top, with a 45° funnel and
  lead-ins along its top edges.
- **The caps:** a cap (PETG) pushed into the top of each seat holds the pin down. A rigid tongue goes
  down the front of the seat and a flexing prong down the back, and the prong's barb snaps into a
  pocket in the seat's wall. A 2 mm hole in the tower's back lets a person push the barb out to take
  the cap off.

The caps are needed because each servo's pinion sits directly under the hinge, so the gears'
separating force lifts the plate's pin. That is about 40 N a side at the servos' stall.

The plate's x play along the hinge grows from 0.60 to 0.90 mm: the right tower's inner face comes in
0.3 mm so the knuckle clears it by 0.44 mm on the way down (#193 has 0.14 mm). That axial play
doesn't move the gears' centre distance.

### The servos

powder-doser found that "a rigid, fully screwed-down servo mount is essential", after a servo held
with tape stripped its gears
([July draft](https://github.com/vertical-cloud-lab/powder-doser/blob/8ec8956/BUILD-INSTRUCTIONS.md?plain=1#L325-L348)).
The channels are built with that in mind:

- **What carries the load:** the gear's reaction pushes each servo down into the Base, not up
  against its hooks. The channel walls and the end stops take the case's torque.
- **What the hooks do:** only stop the servo lifting out.
- **The risk:** this is still the change most likely to need a second try, so it gets a stall test
  before it's adopted (see the [risks](#risks-to-check-on-the-first-print)).

## How the arm builds it

![Each changed joint](figures/joints.png)

Every step is a straight move, and the checks below sweep each one. The stations are small printed
fixtures. They are described here but not modelled yet. Four of them do work before the doser
itself:

- **Print removal:** no part needs supports, so the build plates carry parts only (job 1 of the plan).
- **Pinion presses:**
  - The 20T pinion goes onto the stepper's D-shaft at the plan's lever press. It now has a 45°
    lead-in at its bore.
  - Each servo pinion goes onto a centred servo, at the angle that lets the plate drop in level (see
    the pinion check below). Centring needs the servo powered from a tester, so a person does it in
    the electronics batch.
- **Tapper station:** the collar stands flange-down.
  1. The solenoid, plunger in, slides in along its plunger's line, 2.5 mm above its seat. The
     collar's window is run on 2.5 mm to let the plunger through.
  2. The solenoid drops onto the two pegs.
  3. The strap is pushed down over the solenoid.
- **Auger station:**
  1. The auger lies as it will in the doser, and the tapper slides on from the outlet end.
  2. The cap goes onto the back end. Its thread takes about 7 turns, and J6 turns only 90°, so the
     arm turns it in 80° strokes, about 32 of them. Or the cap is finished at the test stand: the
     arm holds it by its lugs while the doser's own stepper turns the auger.

![The build order](figures/build_order.png)

Then the doser itself, in the order the storyboard shows. Pushes are straight down unless noted.

1. **Legs in their jig,** at the height chosen at setup.
2. **Back bracket** down over the back leg, then 2 pins in sideways.
3. **Base** down onto the back bracket's rails, then 2 pins down through its counterbores.
4. **Side brackets** down over the side legs and onto the Base's ears. Then 4 pins down, and 4 in
   sideways through the brackets' walls into the legs.
5. **Servos** pushed down into their channels.
6. **At the plate station:** the C-clips snap onto the plate, the stepper drops into its cradle, and
   the motor clip goes on.
7. **Auger and tapper** together into the C-clips, carried by the collar's ears. Then the collar clip
   goes on.
8. **The plate,** with everything on it, down onto the towers.
9. **The hinge caps.**

Two reasons for the order:

- **The stand goes first** because the side brackets sit on top of the Base's ears, so they have to go
  on from above. Because the arm can't point straight down from more than about 8 cm above the table
  ([plan](../full-build-plan.md#build-it-low-legs-last)), the jig holds the legs in a well below the
  bench top, so the Base sits low.
- **The auger and tapper travel together** because the tapper hangs off-centre on the tube, with its
  centre of mass 28.6 mm off the axis. The arm grips the collar's ears and lowers the two into the
  clips as one, with the auger hanging in the collar (it tilts 1.35°). It then presses the tube home at
  the rear clip with its fingertips.

**Gears that mesh as parts go in:**

- **The auger's 44T** meets the stepper's 20T. The stepper is unpowered, so its pinion turns to let
  the teeth in.
- **The plate's two 28T gears** come down onto the servo pinions. They are phased by the press.

**Force to push each snap home.** Each is a cantilever: strain = 1.5·t·δ/L², and push = 2.08 × the
bending force (a 45° lead-in, friction 0.35). PLA is taken as E = 3500 MPa and PETG as 2000 MPa.

| Snap | Material | Strain | Push |
|---|---|---:|---:|
| C-clip, 2 hooks | PLA | 0.44 % | 10.8 N |
| Servo, 2 hooks | PLA | 0.28 % | 2.5 N |
| Hinge cap, 1 prong | PETG | 1.26 % | 12.5 N |
| Solenoid strap, 2 legs | PETG | 0.54 % | 6.5 N |
| Collar clip, 2 legs | PETG | 0.87 % | 11.4 N |
| Stand pin, 16 / 15.5 / 13.8 mm grip | PETG | 0.52 / 0.56 / 0.71 % | 7.7 / 8.5 / 12.4 N |
| Motor clip (this PR's, from [`clip_press.py`](../clip_press.py)) | PETG | | 4.6 N |

How these were tuned:

- **Collar clip:** its barb is 0.45 mm. At 0.6 mm it would need 15.7 N, which is more than the arm
  should push.
- **Hinge cap:** its prong is 1.6 mm thick. A 2 mm prong with a 0.8 mm barb would need 29 N.

How well each holds, by the barb's shear at a printed 25 MPa:

- **Hinge cap:** about 108 N, against the 40 N stall load.
- **Servo hook:** about 115 N.
- **Stand pin:** about 190 N in pull-out. In shear at the joint, about 500 N.

## Printing without supports

Sliced in Bambu Studio 02.09.02.62 ([`slicing.json`](slicing.json), [`slice_doser.py`](slice_doser.py)).

- **Plate and auger:** sliced on powder-doser's own settings (3 walls, 25 %, `tree(auto)` supports
  from the build plate only).
- **Every other part:** sliced with supports allowed anywhere, as a probe for overhangs.

| Part | Printer, material | #193: support | Changed: support | Filament, #193 → changed |
|---|---|---:|---:|---:|
| Plate and collar base (powder-doser's settings) | A1 mini, PLA | 5.48 g | 0 g with the cradles, supports off | 77.3 → 87.7 g |
| Base, posts up | H2D, PLA | 1.36 g | 0 | 80.8 → 81.0 g |
| Auger, on its outlet end (powder-doser's settings) | H2D, PLA | 6.58 g | 0 with the sleeve | 62.5 → 70.5 g |
| C-clip, on its side | A1 mini, PLA | 0 | 0 | 6.8 → 7.7 g |
| Tap collar, flange down | A1 mini, PLA | 0 | 0 | 8.9 → 8.9 g |
| Cap, closed end down | A1 mini, PLA | 0 | 0 | 5.3 → 6.0 g |
| Servo pinion / 20T pinion | A1 mini, PLA | 0 / 0 | 0 / 0 | 2.5 → 2.6 / 2.5 → 2.5 g |
| Hinge caps (both), strap, collar clip | A1 mini, PETG | (new) | 0 | 2.8, 0.9, 0.5 g |
| Stand pins (all 12, on their heads) | A1 mini, PETG | (new) | 0 | 8.4 g |

**The plate.** The lowest teeth of each 28T tilt gear are the ones that mesh, so nothing can be
added under them.

- **Gear cradles** ([`cad/gear-cradles.stl`](cad/gear-cradles.stl)) are two blocks printed under the
  gears, 0.2 mm clear of the teeth. They stay on the bed when the plate lifts off.
- **The knuckles** get 45° webs beneath them.
- **The hinge pins** get a flat underneath.

How the slices bear this out:

- **Supports allowed anywhere:** Studio still adds 3.0 g (5.6 g on #193's plate). It goes under the
  pins' flats, which bridge the 13 mm tower gaps, and into the tooth gaps beside the cradles. Ticking
  *Don't support bridges* doesn't remove it with tree supports. On powder-doser's own settings, 2.8 g.
- **With supports off,** Studio slices it with no warning. It does the same for #193's plate,
  though, so that's no proof by itself.
- **On the first test print,** look at the pins' bridges and the teeth against the cradles. A 13 mm
  bridge is routine in PLA.
- **The plate is one piece** with its gears and links, as powder-doser now intends
  ([guide](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/README.md)).
  Doser #1's was printed as 5 parts.

**The auger.** The 44T gear's underside is a flat ring 80 mm up, so it needs supports either way up.
A 1.2 mm sleeve ([`cad/auger-sleeve.stl`](cad/auger-sleeve.stl)) is printed round the tube and holds
the ring 0.2 mm below it. It slides off over the outlet end. The internal flight still prints without
supports, as before.

**Other parts:**

- The Base's tower heads get 45° gussets.
- The C-clips' hooks run their full length, so they start on the bed.
- The hinge caps print on their side, so the prong flexes in the layers.
- The stand pins print on their heads. Each barb's 0.4 mm catch face is the only overhang.

The slices of the changed parts are in [`sliced/`](sliced/). Re-slice the auger with
`python slice_doser.py auger-arm-sleeve-lab`; its file is 11 MB.

## Checks

[`check_doser.py`](check_doser.py) loads every part as a mesh at its place in #193's assembly, with
the plate level. The results are in [`checks.json`](checks.json).

**At rest, nothing overlaps that #193's own CAD doesn't already overlap:**

| Pair | #193 | Changed | Why |
|---|---:|---:|---|
| Auger / cap | 595 mm³ | 595 mm³ | #193 draws the cap 0.7 mm off the auger's axis, so the threads cross |
| Tap collar / its base | 332 mm³ | 332 mm³ (base now part of the plate) | #193 draws the collar's lower ear 3 mm inside the base, which is its stop |
| Solenoid coil / plunger | 0.47 mm³ | 0.47 mm³ | The vendor's model |
| Solenoid yoke / tap collar | | 0.63 mm³ | The solenoid's ears are 24.76 mm apart in the model, but the collar's holes are 24.23 mm apart (see below) |
| Servo pinion / spline | 34 and 37 mm³ | 0 | The socket |
| Plate / stepper | 3.7 mm³ | 0 | This PR's slot |

**The tilt.** Turning the plate about the hinge, the first contact outlet-up is at −1.0°, before and
after. That contact is the plate's slab landing on the Base, its rest. Outlet-down, it is clear to
+90° in both.

**Each step, swept in a straight line** to its place, from 12–95 mm away (2.5 mm for the
solenoid's drop onto its pegs):

- **Where a snap passes:** the only overlaps are a barb going past its catch, and #193's own C-clips
  opening round the tube. At most 1.7–15.8 mm³ of barb, depending on the snap; the C-clips' arms
  reach 306 mm³: they open round the tube, as #193's do.
- **Clean:** the solenoid's slide in under its window, the tapper's slide along the auger, the plate
  onto the towers, the brackets over the legs, and the Base onto its rails.

**Nothing that sets how it doses moves:**

- **Unchanged:**
  - The hinge axis.
  - The auger's axis and outlet, since the clips are at #193's positions.
  - The gears' centre distances: the plate's 28T gears to the servo pinions, the auger's 44T gear to
    the stepper's 20T.
  - The collar's stop.
  - The solenoid's position. Its first hole sits on the first peg, its second on the line through
    both.
  - The stand's brackets, legs and holes.
- **What does change:**
  - **The plate's weight:** 8.5 % more plastic, counting the collar's base in both (107.4 → 116.5 cm³).
    Most of it is this PR's motor cradle; the rest is the hinge pins and the knuckles' webs. Its moment about the hinge goes from 64 to 74 N·mm, about 2 % of what the two servos hold
    through their gears at stall (about 4000 N·mm).
  - **The hinge's play,** as above.

**Servo pinion phase.** #193's CAD draws the pinions on the 28T gears with no backlash (27.22 mm
apart where 27.3 is nominal), so no angle is completely clear:

- **Best angles:** 7.5° (1.06 mm³) for one pinion and 20.5° (1.23 mm³) for the other.
- **Worst angles:** 87 mm³.

The press sets the pinion's angle on the spline from these.

## What #193's CAD gets wrong

These turned up along the way. Each one is in #193 itself, not in the changes:

- **The solenoid's two M3 × 5s can't both go in.** The solenoid model's ears are 24.76 mm apart,
  but the collar's holes are 24.23 mm apart, and the solenoid sits 0.3 mm off them.
  - Here, the second peg is a diamond that takes up 0.35 mm of the 0.53 mm difference.
  - Measure one real solenoid. #117 also says its ears may be clearance holes rather than tapped; if
    so, the pegs grow to 3.1 mm.
- **The back stand bracket's bolt heads would hold the plate up.** Over the back bracket's holes,
  the plate's slab is only 2.0 mm above the Base when level, and 1° further it rests on the Base. A
  bolt head there is at least 2 mm tall. powder-doser's notes measured about 5 mm and asked for a
  check. Here, those two pins sit in counterbores, below the Base's top.
- **The cap is drawn 0.7 mm off the auger's axis,** and **the collar's ear 3 mm inside its base.**
  powder-doser's notes report 42 mm³ for the second pair; this model gives 332 mm³. Neither changes
  here.
- **The plunger is drawn with its tip on the tube's axis.** At rest it is 3.5 mm off the tube, so
  the checks draw it 16 mm back.

## Risks to check on the first print

1. **Servo stiffness.** Test the channels with the servo held at stall, and watch for the case
   rocking. powder-doser's July draft is the warning here.
2. **The solenoid's ears.** Measure their spacing, and check whether they're tapped or clearance
   holes. Then test the tap: the plan asks that anything replacing these screws be tap-tested,
   because vibration loosened nuts on the bench rig
   ([#117](https://github.com/vertical-cloud-lab/powder-doser/issues/117#issuecomment-5097409563)).
3. **The collar clip's fit on the turning tube.** The clamp screw set how tightly the collar holds
   the tube; the clip holds the split at its printed width instead.
   - Print the 0 version first.
   - The 0.3 and 0.6 mm closing versions push harder, about 15 and 20 N with this barb, if the
     collar's ring doesn't give.
4. **Printed hinge pins.** The plate turns on Ø6 PLA pins instead of steel screw shanks. Bending at
   stall is about 6 MPa, but look for wear and for the flat's bridge.
5. **The hinge caps' strain,** 1.26 % in PETG. Test that they can come out and go back in.
6. **The servo pinion press.** How hard a 25T spline is to press into a 5.6 mm socket isn't known.
   Measure it, as the plan's 20T press needs measuring too.
7. **Teeth landing on teeth.** This applies to the 44T gear onto the unpowered stepper's pinion, and
   to the 28T gears onto the pressed servo pinions. The camera checks each mesh, and the arm lifts
   and retries.
8. **The stand's stiffness.**
   - **The play:** pins hold each joint with up to 0.1 mm of play, where a bolt clamps. In a leg,
     that's up to about 0.8°, so about 3 mm at the foot.
   - **If the stand wobbles:** crush ribs in the brackets' leg slots take that up (not drawn yet), or
     a person bolts the legs, since every hole is unchanged.
9. **The plate's bridges** under the hinge pins, and the teeth printed against the cradles.

## What powder-doser would need to agree to

These are changes to powder-doser's parts, so they're for powder-doser to adopt or not.

- **The plate:**
  - this PR's motor slot and clip;
  - the hinge pins and webs;
  - the collar's base printed with it;
  - the C-clips' slots and pockets.
- **The Base:** open seats, servo channels, gussets, the back counterbores and the right tower's face.
- **The C-clips:** hooks.
- **The tap collar:** pegs, the longer window, and the ears' grooves and lead-ins.
- **Lugs and sockets:** lugs on the cap, a socket in the servo pinion, and lead-ins on the 20T
  pinion's bore.
- **New parts:** hinge caps, strap, collar clip and stand pins, plus the two print aids.

**#203's plate-mounted tapper** ([concepts](https://github.com/vertical-cloud-lab/powder-doser/blob/8312d30/design/cad/tap-mount-concepts/README.md))
would change how the solenoid sits against the tube, so this keeps #193's collar. If powder-doser
adopts #203, the pegs and strap carry over, but the collar clip goes.

## What this doesn't do

- **Nothing has been printed, assembled or tested.** The forces are beam estimates, and the
  checks are geometric (straight-line sweeps, no physics). The motor clip, from this PR, is the
  exception: [`../clip_press.py`](../clip_press.py) simulates its snap in MuJoCo.
- **The stations aren't modelled:** the leg jig and its well, the plate, tapper and auger stations,
  and the pinion presses.
- **The arm's moves aren't planned,** and there's no animation of this build yet.
  [`../animate_station.py`](../animate_station.py) builds only the stepper sub-assembly.
- **The legs are still wood,** cut and drilled by a person or bought cut. Loading the racks of pins
  and clips is a person's job too, as in the plan.
- **Soldering and wiring stay with a person,** as asked.

## Files

| File | What |
|---|---|
| [`fetch_193.py`](fetch_193.py) | Fetches #193's parts and assembly from Onshape into `$PD193_DIR` (default `/tmp/pd193`) |
| [`doser193.py`](doser193.py) | Places #193's parts as assembled, with the plate level |
| [`arm_doser.py`](arm_doser.py) | Builds every changed and new part. Writes [`cad/`](cad/): STEP and STL, each in its #193 part's own frame, and [`parts.json`](cad/parts.json) |
| [`check_doser.py`](check_doser.py) → [`checks.json`](checks.json) | The checks above |
| [`slice_doser.py`](slice_doser.py) → [`slicing.json`](slicing.json), [`sliced/`](sliced/) | The slices |
| [`figures.py`](figures.py) → [`figures/`](figures/) | The figures |
| [`render.py`](render.py) | The renderer the figures use (MuJoCo, off-screen) |

```bash
pip install cadquery trimesh manifold3d mujoco shapely   # with PIP_TIMEOUT=600 PIP_RETRIES=2
python fetch_193.py          # needs ONSHAPE_ACCESS_KEY / ONSHAPE_SECRET_KEY
python arm_doser.py          # about 25 s
python check_doser.py        # about 2 min
python slice_doser.py        # needs Bambu Studio; see ../bambu_slice.py
python figures.py
```
