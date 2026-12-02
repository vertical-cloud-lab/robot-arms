# Prototyping cell concept: the PiPER building powder dosers (#94)

![PiPER prototyping cell, concept animation](station_concept.gif)

An animated sketch of the idea in [#94](https://github.com/vertical-cloud-lab/robot-arms/issues/94):
hand tools, fasteners and parts kept within reach of the arm, applied to
[building the 25 powder dosers](https://github.com/vertical-cloud-lab/powder-doser/issues/181).
In a MuJoCo physics simulation, the arm does one stepper sub-assembly for doser 8 of 25:

1. A printed mounting plate goes from the print tray to a printed nest, gripped by its 6 mm motor wall.
2. A printed **saddle** goes onto the plate beside the wall, to hold the stepper at the bore's height.
3. A NEMA-11 comes out of its bin, onto the saddle, and slides forward until its 22 mm boss is in the bore.
4. The arm takes a bit ratchet (2 mm hex bit, printed keyed sleeve on the handle) from its holster.
5. It picks four M2.5 × 8 socket-head screws off a printed comb with the magnetic bit, pushes each
   through the wall and drives it into the motor, 40° a stroke. The close-up counts the strokes;
   after the first three it runs 6–10 times faster.
6. The ratchet goes back. The saddle slides out from under the screwed motor and goes back in its rack.
7. The sub-assembly goes to the outbox, carried by its motor, and the count goes to 8 / 25.
8. The wrist HQ camera reads the tag on each lidded part box. M2.5 × 8 is now under its reorder
   point, so a reorder draft appears for a person to check and submit.

## Physics

Every part the arm handles is a free body with mass, friction and contacts: the plate (75 g),
the NEMA-11 (110 g), the saddle and the ratchet. A part that nothing holds up falls or tips, and
a part the arm bumps moves. In an early run, a joint-space move swung the ratchet's head into the
motor, so moves near the plate are straight lines along its open side.

**Why the saddle.** The motor's underside is 15 mm above the slab, and until the screws are in,
only its boss in the bore holds it up. [`tipping_check.gif`](tipping_check.gif) lets go of the
motor at the wall twice. With nothing under it, the motor sags off the wall: after 2 s it has
dropped 9.8 mm and tilted 24.5°. On the saddle it drops 0.4 mm and tilts 0.4°.

![Stepper let go at the wall, with and without the printed saddle](tipping_check.gif)

What is and isn't simulated:

- **The arm follows its planned joint path exactly.** The real PiPER is position-controlled and
  far stronger than these parts, so contacts push the parts, not the arm. Its links, fingers and
  camera mount collide with parts and fixtures. The run logs every contact between them and
  anything but the part in hand, and this run has none.
- **A grasp is a weld that switches on only once both fingers touch the part.** The run stops
  if they don't. Friction grasping itself isn't simulated.
- **Screws aren't bodies.** They ride on the bit and then stay in their holes, and thread torque
  isn't simulated. Once all four are in, the motor is welded to the plate.
- **The plate collides as 28 boxes**: 24 merged from a 3 mm height map of its STL, and 4 for the
  wall, leaving the 22 mm bore open. What you see is the STL itself.

## No continuous rotation

By hand, the real J6 turns from −55° to +188°, and its camera cable stops it at −55° (see the
[Teleoperation README](../../PiPER%20Sandbox%20Scripts/Teleoperation/README.md)). The model
limits J6 to −55°…+180°, so it can't spin a screwdriver. A straight driver wouldn't fit anyway:
in front of three of the four holes there is only 64–70 mm of clear line from the wall before
other parts of the plate are in the way, less than a driver plus the gripper.

So the arm works a bit ratchet the way a person works a wrench. The handle stands up from the
screw. Each stroke leans it 40° toward the arm about the screw's axis, which the pawl slips
through, and brings it back upright, which turns the screw. The gripper points between straight
down and 40° outward. An M2.5 × 8 through a 6 mm wall has 2 mm of thread in the motor: 4.4 turns
at 0.45 mm pitch, so 40 strokes a screw and 160 in all.

## Printed tooling

![All eight printed parts on one build plate](printed/build_plate.png)

The cell needs eight printed parts, from six designs. [`printed_tooling.py`](printed_tooling.py)
builds them in CadQuery from the same boxes the simulation collides with (`NEST_BOXES`,
`SADDLE_BOXES`, `RACK_BOXES`, `HOLSTER_BOXES`, `SLEEVE_BOX` and `COMB_BOXES` in
`animate_station.py`), so a part printed from [`printed/`](printed) has the shape the arm handled
in the simulation. Each part has an STL and a STEP, both already turned the way up it prints. All
eight fit on one 256 mm plate. On the A1 mini's 180 mm plate, the nest has to go on its own.

| Part | Print | Size (mm) | Files | What it does |
|---|---|---|---|---|
| Nest | 1, flat | 120 × 160 × 16 | [STL](printed/nest.stl), [STEP](printed/nest.step) | A 4 mm tray with five posts along the plate's edges, so the plate always lies in the same place |
| Saddle | 3, upside down | 33 × 23 × 21 | [STL](printed/saddle.stl), [STEP](printed/saddle.step) | Holds the NEMA-11 at the bore's height until its screws are in. Its shorter end stands on the plate's 6 mm slab and its taller end on the nest, with the step at the slab's edge. It is 33 mm wide, so the fingers clear the motor as they pull it out |
| Saddle rack | 1, flat | 64 × 110 × 10 | [STL](printed/saddle_rack.stl), [STEP](printed/saddle_rack.step) | Three saddles, each on a 6 mm step like the slab, so the arm handles a saddle the same way in the rack and on the plate |
| Ratchet holster | 1, flat | 44 × 44 × 36 | [STL](printed/ratchet_holster.stl), [STEP](printed/ratchet_holster.step) | The ratchet stands in it head down. The low front wall under the bit stops it tipping out, which it did in the simulation before the wall was added |
| Ratchet sleeve | 1, standing | 15 × 11 × 22 | [STL](printed/ratchet_sleeve.stl), [STEP](printed/ratchet_sleeve.step) | Slides onto the ratchet's handle and gives the fingers two flat 15 × 22 mm faces. Its rectangular bore stops it turning on the handle |
| Screw comb | 1, flat | 60 × 16 × 26.5 | [STL](printed/screw_comb.stl), [STEP](printed/screw_comb.step) | Holds four M2.5 × 8s level at a 10 mm pitch, heads out toward the bit. A person refills it |

Together the eight parts are 223 cm³ of solid, so under 280 g of PLA even at 100 % infill.

![Each printed part on its own, and in use in the simulation](printed/tooling_sheet.png)

The CAD is the simulated shapes plus a few details, none of which moves a face that the arm or a
part touches:

- Rounded corners on the nest, rack, holster and comb.
- Lead-in chamfers on the nest's posts (1 mm), the saddle's top and the rack's steps (0.8 mm), the
  comb's teeth (0.5 mm) and the sleeve's outside corners (0.8 mm).
- The sleeve's bore: the handle plus 0.2 mm a side.
- A floor between each pair of the comb's teeth, so the screw's shank rests on it with its axis
  where the simulation has it.
- The holster's low front wall runs out to the side walls' outer faces. In the simulation it only
  meets them along an edge, which made the STL non-manifold there.

Before printing:

- **Size the sleeve to the real ratchet.** It fits the model's 12 × 8 mm placeholder handle.
  Measure the handle of the ratchet you buy and change `HANDLE_BOX`, which also updates the
  simulation.
- **Fix the fixtures down.** The simulation holds the nest, rack, holster and comb still. They have
  no screw holes yet, so clamp or tape them at the positions in `animate_station.py`'s layout
  constants.
- **These parts have not been printed or tried on the arm.** They are first designs taken from the
  model.
- **Three more fixtures aren't designed yet.** The print tray, the motor bin and the outbox are
  flat placeholders in the simulation, with each plate and motor already where the arm reaches for
  it. On a real bench they need pockets or slots that put each part in a known place.

The wrist camera mount (PR #10's design, in the model) is the cell's other printed part. It is
already installed on the arm, so it isn't in `printed/`.

## The wrist camera mount

The gripper carries the mount from [#4](https://github.com/vertical-cloud-lab/robot-arms/issues/4) /
[PR #10](https://github.com/vertical-cloud-lab/robot-arms/pull/10): the bracket on the gripper's
camera tab, the pod with the HQ Camera and Camera Module 3 Wide, and the carrier with the Pi 5.
The first time the script runs, it tessellates PR #10's `exports/assembly.step` (pinned at
[`c0c0a16`](https://github.com/vertical-cloud-lab/robot-arms/blob/c0c0a16c101b32324f9949216fbd9ad1ee7fa289/piper-camera-mount/exports/assembly.step))
with CadQuery. It places the mount on Menagerie's link6 the way PR #10's `mount_meshes.py` places
it on its digital twin, plus the 90° turn Menagerie gives the gripper housing.

The bracket, pod, carrier, Pi 5 and HQ lens collide with parts and fixtures, as the arm's links
do. This is the design on that branch, so a part printed since may differ in detail.

## What the model says about laying out a real cell

- **The gripper can only point straight down low and close in.** J5 bends at most ±70°, so
  pointing straight down needs the forearm at least 20° below horizontal. Straight-down picks
  work at 11 cm and not at 14 cm. At 11 cm the radius tops out near 0.36 m, and at 5 cm near
  0.42 m; the green ring is drawn at 0.4 m. The saddle the arm picks is 0.36 m out, so the arm
  carries saddles at 7.5 cm, not 10.5 cm.
- **J6's range decides which way round a part can be picked.** A two-finger grip looks the same
  turned 180°, but the part doesn't, and with 235° of J6 some picks and places can only be done
  one way round. Plates lie in the tray, and motors in their bin, turned 90° so that J6 hardly
  turns on the way to the nest, and the planner tries both ways round before every pick.
- **The sector behind the arm can't be reached.** J1 turns ±150°, which leaves a 60° wedge behind
  the base. Use it for things the arm never handles, such as its controller, the Pi, and cable runs.
- **Moves with a tool in hand need routing.** A joint-space move swings the tool through whatever
  lies between, so moves near the plate go along its open side as straight lines.
- **The screws set the cycle time.** The sub-assembly takes 2.6 minutes in the model, and 96 s of
  that is the 160 ratchet strokes, at 0.6 s each.

These numbers come from the model, so check them on the real arm before laying out a bench.

## What's real and what's a placeholder

| Thing | Source |
|---|---|
| The arm and its joint limits | MuJoCo Menagerie's [AgileX PiPER](https://github.com/google-deepmind/mujoco_menagerie/tree/79a68d43c43bf2a2b281495be4c0fe7759506db2/agilex_piper) (MIT), derived from AgileX's URDF; J6 limited to −55°…+180° |
| Wrist camera mount | robot-arms PR #10's [`assembly.step`](https://github.com/vertical-cloud-lab/robot-arms/blob/c0c0a16c101b32324f9949216fbd9ad1ee7fa289/piper-camera-mount/exports/assembly.step) |
| Mounting plate (tilt gears, links and motor wall in one piece) | powder-doser's [`mounting-plate-one-piece.stl`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/print-files/mounting-plate-one-piece.stl) |
| The bore, the four screw holes, and M2.5 × 8 through the wall from the pinion side | The STL, and powder-doser's [assembly notes](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/assembly/README.md) |
| Which face of the wall the motor's body is on | Assumed from those notes; the other face would mirror step 5 |
| Augers in the rack | powder-doser's [`archimedes-auger.stl`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/cad/auger/archimedes-auger.stl) |
| Printed tooling: nest, saddles, saddle rack, ratchet holster and sleeve, screw comb | First designs in [`printed/`](printed), built from the simulated shapes; not yet printed or tried |
| NEMA-11 (28 × 28 × 32 mm), bit ratchet, bins, outbox, soldering station | Placeholder shapes; masses estimated |
| Stock counts, reorder points and the reorder draft | Illustrative |

## Running it

```bash
pip install mujoco pillow numpy cadquery    # CadQuery only tessellates the camera mount, once
sudo apt-get install -y libegl1 libegl-mesa0 gifsicle fonts-dejavu-core   # headless Linux
MUJOCO_GL=egl python animate_station.py --out station_concept.gif --tip-check tipping_check.gif
MUJOCO_GL=egl python animate_station.py --preview 0,200,400                # PNG stills only
MUJOCO_GL=egl python printed_tooling.py      # printed/: STL + STEP, tooling sheet, build plate
```

`printed_tooling.py` runs the station's plan once (about a minute) for the in-use stills; pass
`--no-sim` to skip them. With PrusaSlicer installed (`sudo apt-get install prusa-slicer`), it also
slices each part (0.4 mm nozzle, 0.2 mm layers, 15 % gyroid, PLA) and adds the filament and time
to `printed/parts.json` and the sheet. The committed sheet has none, because PrusaSlicer didn't
finish installing on the runner.

The full run takes about 5 minutes on 4 CPUs, 40 s of it physics and planning. It prints the
tipping check's numbers, the parts' final positions and the arm's contact log. The script
downloads the PiPER model, the two doser meshes and the camera mount's STEP, at the commits
pinned above, into `/tmp/station-concept-cache` (set `STATION_CACHE` to move it). The layout is
the constants near the top of `animate_station.py` (positions in metres from the arm's base
axis), and the build sequence is `plan()`.
