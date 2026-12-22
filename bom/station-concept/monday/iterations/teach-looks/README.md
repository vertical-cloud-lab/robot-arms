# Look before the motor reaches the wall's top: teach mode in PR #115's simulator (#94)

**Why.** An independent read of the checklist against PR #115's code found a gap in how the motor is taught. PR #115's
steps say to stop and look over the slot after `:down 33.5`. That one move takes the motor's underside from 7 mm over
the wall's top to 26 mm below it, so the first look comes after the motor has already passed the wall's top. If the
slot's spot on the template is off toward the wall, the motor lands on the wall's top before anyone has looked.

**The fix, now in the checklist and the runbook:** split the move and look twice.
- **Over the slot:** `:down 5` (the motor's underside about 2 mm over the wall's top), look and nudge, then
  `:down 28.5` (5 mm over the let-go), look again.
- **At the cradle, the same idea:** `:down 27` (the sleeves' tips about 3 mm over the motor's top), look and nudge, then
  `:down 15.5`.

The moves end in the same places as before.

## What was run

PR #115's own teach mode on its simulated arm and cell, deck C, at PR #115's head (`b57f8af`):

```bash
CLIP_DECK=C python motor_step.py teach --dry-run --go --yes --poses /tmp/poses.json --commands <file> [--sim slot=-0.6,-2.0,-0.2]
```

| Commands | The slot's spot | What happened | `motor_release` saved |
|---|---|---|---|
| [PR #115's](pr115.txt) ([log](pr115.log)) | as in PR #115's dry run | no stop | TCP (179.45, 157.93, 36.85) mm |
| [The checklist's](looks.txt) ([log](looks.log)) | the same | no stop. Both poses are the same as PR #115's, joint for joint | the same |
| [PR #115's](pr115_over_wall.txt) ([log](pr115_over_wall.log)) | off, so the motor starts 1.5 mm over the wall | **`:down 33.5` stopped on a current spike** (J2's current jumped 4.0 A, to 6.7 A), with the motor's underside 32 mm over its seat: on the wall's top | 26 mm too high, because the scripted session carried on regardless |
| [The checklist's](looks_over_wall.txt) ([log](looks_over_wall.log)) | the same | the first look, with the motor 2.3 mm over the wall's top, shows it 1.5 mm over the wall. Nudged 2 mm back, it goes down with no stop | TCP (181.29, 155.82, 36.85) mm, the right height |

- **On the real arm** the same jam check (PR #83's current-spike check) would stop the move. So the cost of skipping
  the first look is a stop, with the motor resting on the wall's top and pressing on it. That is the load the
  [wall-chamfer](../wall-chamfer/README.md#calculix-the-wall-with-and-without-the-chamfer) CalculiX check found
  takes one corner of the wall to PLA's once limit in the worst case.
- **The look over the slot catches more than the chamfer forgives.** The chamfer lets a let-go 0.5 mm toward the wall
  slide in. A template spot 1–2 mm off is easy to make by hand, and only a look before the wall's top catches it.

PR #115's README still says `:down 33.5`. The checklist and the runbook here give the split moves.
