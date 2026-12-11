# The cycle test at 1.5×, 2× and 3× speed (2026-12-11)

jss265 asked for the same cycles as session 3 ([`../cycles/`](../cycles/README.md)), sped up:
2 cycles at 1.5×, 2 at 2×, then 2 at 3×. They also asked for a check, before it ran, that those
speeds are safe.

## How the speed-up works

`cycle_test.py --speeds "1.5:2,2:2,3:2"` runs 2 cycles at each factor, 12 legs, then finishes and
parks.

**What scales:** the factor multiplies all four of the arm's speeds, but only during the legs:

| Setting | What it is | 1× |
|---|---|---|
| `MOVE_MM_S` | carrying | 50 mm/s |
| `APPROACH_MM_S` | the last 70 mm down and up | 20 mm/s |
| `PULL_MM_S` | the pull and the push | 8 mm/s |
| `JOINT_DEG_S` | joint speed | 15°/s |

**What stays at 1×:**
- the rise to READY, the park, and any back-up after a stop;
- the gripper;
- the 1 s pauses;
- the camera's look between legs.

**The arm's own speed cap** (`SPEED_PERCENT`, 25%) goes to `SPEED_PERCENT_FAST` (30%) over 2×.

**Each leg's factor** is in `cycles.csv`'s `speed` column.

## The check (no arm): [`check_speeds.py`](check_speeds.py) → [`check_speeds.txt`](check_speeds.txt)

**1. Session 3's 292 real legs at 1×, sped up.**

| | 1× (measured) | 1.5× | 2× | 3× | Compared with |
|---|---|---|---|---|---|
| Fastest joint target | 10.2°/s | 15.3 | 20.4 | 30.6 | rated 180–225°/s; teleop allows 45°/s; the arm's cap ~44°/s at 25%, ~52°/s at 30% |
| Fastest TCP | 52 mm/s | 77 | 103 | 155 | |
| Most lag | 0.53° | 0.80 | 1.06 | 1.59 | warns at 5°, stops at 15° |
| Spike check, worst free move | 1.16 A | 1.38 | 1.54 | 1.43 | warns at 1 A, stops at 3 A |

How each row is worked out:
- **Joint speeds** are from the targets the arm was sent.
- **The 25% cap** is from `Up_and_Down.py`: 20% was about 35°/s in #15.
- **The arm trails its target by 24 ms**, so lag is that latency times the speed.
- **The spike check** runs on the currents squeezed k times closer together, which is what a k× faster move does to the arm's weight shifting.
- **The worst move is always the lift out of the box,** where the wrist sometimes lets go of a load (session 3's 4 warnings). The rest stay at or under 0.46 A, apart from J4 on that same lift.

**2. The planned paths through `arm.follow()`'s own timing** (simulated cell, spot 1, no noise):

| | Moving time a cycle | Most acceleration asked |
|---|---|---|
| 1× | 64 s | 182°/s² |
| 1.5× | 43 s | 306°/s² |
| 2× | 32 s | 299°/s² |
| 3× | 22 s | **661°/s²** |

- **Where the 661 comes from:** at 3× it's asked for at a bend in the path, on the rise from the box and the lift out of it. That's more than teleop's follower allows this arm (360°/s²).
- **The fix:** `arm.follow()` now takes longer over any move that would ask a joint for more than `settings.MAX_JOINT_DEG_S2` = 360°/s².
- **What the fix changes:** at 3× it stretches those two moves, adding about 1 s a cycle (23 s moving). It changes nothing at 1×, 1.5× or 2×.

**3. The simulated arm** (`cycle_test.py --dry-run --speeds "1.5:2,2:2,3:2"`): all 12 legs ran, with no warnings or stops, then it parked.
- **Box → clips and clips → box:** 25 and 28 s at 1.5×, 20 and 22 s at 2×, 15 and 17 s at 3×.
- **The cap:** a second simulated 3× cycle ran with the cap. The lift out of the box went from 1.8 to 2.4 s and the rise from the box from 0.9 to 1.7 s; the legs took 21 s and 17 s. On the real arm, session 3 took 36 and 39 s at 1×.

**What can't be checked without the arm:**
- **The snap into the clips and out of them,** at 12, 16 and 24 mm/s. The clips' force doesn't depend on speed, but the snap comes quicker.
- **The arm's collision protection** (level 1, the most sensitive). It hasn't seen these speeds. If it trips, the arm stops and holds for a person.

## Running it

On mpzy, from the workflow folder:

```bash
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python cycle_test.py --go --video --speeds "1.5:2,2:2,3:2"
```
