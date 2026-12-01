# Prototyping cell concept: the PiPER building powder dosers (#94)

![PiPER prototyping cell, concept animation](station_concept.gif)

An animated sketch of the idea in [#94](https://github.com/vertical-cloud-lab/robot-arms/issues/94):
hand tools, fasteners and parts kept within reach of the arm, applied to
[building the 25 powder dosers](https://github.com/vertical-cloud-lab/powder-doser/issues/181).
In 43 s the arm does one pass of a mounting-plate sub-assembly for doser 8 of 25:

1. A printed mounting plate goes from the print tray to the fixture, gripped by its 6 mm motor tab.
2. A NEMA-11 stepper comes out of its bin and slides onto the tab.
3. The arm takes a stubby 2.5 mm hex driver from its holster.
4. It takes M3 × 20 screws from a screw presenter and drives them into the plate (2 of 4 shown).
5. The driver goes back in its holster, and the screws come off the stock count.
6. The finished sub-assembly goes to the outbox, carried by its motor, and the count goes to 8 / 25.
7. The wrist camera reads the tag on each lidded part box. M3 × 20 is now under its reorder point,
   so a reorder draft appears for a person to check and submit.

## What's real and what's a placeholder

| Thing | Source |
|---|---|
| The arm and its joint limits | MuJoCo Menagerie's [AgileX PiPER](https://github.com/google-deepmind/mujoco_menagerie/tree/79a68d43c43bf2a2b281495be4c0fe7759506db2/agilex_piper) (MIT), derived from AgileX's URDF |
| Mounting plate (tilt gears, links and motor tab in one piece) | powder-doser's [`mounting-plate-one-piece.stl`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/print-files/mounting-plate-one-piece.stl) |
| Augers in the rack | powder-doser's [`archimedes-auger.stl`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/cad/auger/archimedes-auger.stl) |
| NEMA-11 (28 × 28 × 32 mm block), bins, holsters, fixture, screw presenter, outbox, soldering station | Placeholder boxes |
| Where the motor sits on the tab, and where the screws go | Illustrative, not from the doser CAD |
| Stock counts, reorder points and the reorder draft | Illustrative |

It's a kinematic animation, not a simulation: nothing has mass, nothing collides, and a part
just follows the gripper once it's grasped. The arm's poses are real solutions, though. Each
waypoint is solved with damped-least-squares IK on a site 115 mm past the wrist flange (about
20 mm short of the fingertips), inside the model's joint limits.

## What the model says about laying out a real cell

These came out of solving the IK, and they constrain any layout, not just this one:

- **The gripper can only point straight down low and close in.** J5 bends at most ±70° in the
  model, so pointing straight down needs the forearm at least 20° below horizontal. Even with
  the upper arm vertical, that keeps the grip point below about 12 cm above the base plate:
  11 cm works, 14 cm doesn't at any radius from 0.15 to 0.45 m. At 11 cm the radius tops out
  near 0.36 m, and at 5 cm near 0.42 m. That's the green ring in the animation. So stations
  sit low, on a ring 0.25–0.35 m out, and moves between them run at 10.5 cm.
- **The sector behind the arm can't be reached.** J1 turns ±150°, which leaves a 60° wedge
  behind the base. Use it for things the arm never handles, such as its controller, the Pi,
  and cable runs. The outbox here starts just inside the limit, and a person empties it.
- **Long tools don't fit.** With the grip point capped at about 12 cm, a tool hangs its whole
  length below the gripper. A normal 150 mm screwdriver can't clear its own holster, so this
  uses a stubby driver (about 80 mm), a 35 mm holster and a 20 mm screw presenter.
- **Grip features matter more than the 70 mm stroke.** The plate is 108 × 150 mm, too wide
  to grip across, but its 6 mm motor tab is an easy grip. Once the motor is on, the motor is
  the handle.

These numbers come from the model's joint limits and a site 20 mm short of the fingertips.
Check them on the real arm before laying out a bench.

## Running it

```bash
pip install mujoco pillow numpy
sudo apt-get install -y libegl1 libegl-mesa0 gifsicle fonts-dejavu-core   # headless Linux
MUJOCO_GL=egl python animate_station.py --out station_concept.gif          # about 2 min on 4 CPUs
MUJOCO_GL=egl python animate_station.py --preview 0,200,400                # PNG stills only
```

The script downloads the PiPER model and the two doser meshes at the commits pinned above into
`/tmp/station-concept-cache` (set `STATION_CACHE` to move it). The layout is the constants
near the top of `animate_station.py` (positions in metres from the arm's base axis), and the
build sequence is `plan()`.
