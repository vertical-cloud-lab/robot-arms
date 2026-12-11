# The cycle test at 1.5×, 2× and 3× speed (2026-12-11)

jss265 asked for the same cycles as session 3 ([`../cycles/`](../cycles/README.md)), sped up:
2 cycles at 1.5×, 2 at 2×, then 2 at 3×. They also asked for a check, before it ran, that those
speeds are safe.

**Result:** on the arm, all 12 legs finished at every speed and nothing stopped them.
- **Warnings:** one, the known wrist load on a lift out of the box: at 2×, J5 jumped 1.0 A.
- **The gear:** it landed +1.5 to +4.0 mm from midway between the clips after every push. Session 3 at 1× gave −0.2 to +4.0 mm.
- **Lag:** it stayed under what the check predicted.
- **Currents:** the pull and the push drew the same at every speed as at 1×.
- **Round trips:** 58 s at 1.5×, 48 s at 2× and 36 s at 3×. That's 1.3×, 1.6× and 2.1× quicker than session 3's 77 s.

![](speed.png)

*[`plot_speed.py`](plot_speed.py).*
- **Left:** the round trip, start to start, as a median. The 1.5× bar is cycle 2 only, because cycle 1 began with the rise from READY.
- **Middle:** the most any joint trailed its target.
- **Right:** the biggest current jump the spike check saw on a move without contact.

At 1×, both are session 3's 146 cycles. At the other speeds they come from 2 cycles each, so a rare event like the loaded lift may or may not show.

## The run (records in [`run/`](run/))

| UTC | What |
|---|---|
| 06:57:18 | jss265: "The workspace is clear and I am near the e-stop. We are ready to go". |
| 06:57:51 | Relay on. `arm_power.py run -- cycle_test.py --go --yes --video --wait-go 900 --speeds "1.5:2,2:2,3:2"`, started with `setsid nohup`. |
| 06:58 | The still matched 06:48's ([`run/plan.jpg`](run/plan.jpg)). The clamp came from tag 12 and the box from tags 37 and 49. The auger was in the box with its edge at +27.8 mm, and the plan was OK. |
| 06:58:51 | Go, after I checked the still. The video starts at 06:58:52.8. |
| 06:59:03 | Leg 1, box → clips, at 1.5×. |
| 07:01:08 | Leg 5, at 2×. |
| 07:02:06 | The one warning, leg 7 (2×): J5 jumped 1.0 A on the lift out of the box. |
| 07:02:44 | Leg 9, at 3×. |
| 07:03:59 | 12 legs done. To READY at 1×, then parked. |
| 07:04:29 | Relay off, `can0` down. |

| Speed | Box → clips | Clips → box | Round trip | Most lag | Biggest jump, no contact | Push, J2 peak | Pull, J2 peak | Gear after the push |
|---|---|---|---|---|---|---|---|---|
| 1× (session 3, 146 cycles) | 36.0 s | 38.7 s | 76.9 s | 0.53° | 1.14 A | 2.28–2.78 A | 2.79–2.99 A | −0.2 to +4.0 mm |
| 1.5× | 25.9 s (34.0 from READY) | 28.4 s | 58.4 s | 0.63° | 0.44 A | 2.33–2.54 A | 2.83 A | +2.8, +3.0 mm |
| 2× | 20.9 s | 22.8 s | 47.7 s | 0.74° | 1.01 A | 2.42–2.53 A | 2.80–2.85 A | +1.5, +3.8 mm |
| 3× | 15.9–16.2 s | 18.2–18.3 s | 36.5 s | 1.28° | 0.51 A | 2.62–2.65 A | 2.84 A | +3.2, +4.0 mm |

**Gear.** Where the gear sat is from [`../cycles/measure_gear.py`](../cycles/measure_gear.py), run on mpzy on the run's video ([`run/gear.csv`](run/gear.csv)). It reads the white tip, as it did for session 3, with the same sharpness, 1.8–2.0.

**The acceleration cap stretched the rise from the box at every speed,** not only at 3× as the simulated cell predicted. The real box sits a little differently from `SPOTS["1"]`, and the path up from it bends more:

| Speed | Rise from the box | Acceleration it would have asked |
|---|---|---|
| 1.5× | 1.8 → 2.7 s | 536°/s² |
| 2× | 1.4 → 2.0 s | 528°/s² |
| 3× | 0.9 → 2.3 s | 918°/s² |

At 3× it also stretched the lower into the box, from 1.8 to 1.9 s (364°/s²).

**1× is unchanged.** At 1× the rise from the box asks for 287°/s², and 289 on session 3's cell, both under the cap. [`cap_check.py`](cap_check.py) → [`cap_check.txt`](cap_check.txt) works this out. It rebuilds the plan from the holder and box in the log, and it gets the same stretched moves as the run did. A rough scaling had put the 1× figure near 350. That was too high, because how much a bend asks for depends on where the 20 ms steps fall around it.

**Why the round trip shrank less than the factor:**
- the gripper, the 1 s pauses and the camera's look between legs don't speed up;
- no move is shorter than 0.47 s;
- the cap slowed the rise from the box.

**Other notes:**
- **Temperatures:** the hottest motor stayed at or under 29 °C and the hottest driver at or under 32 °C.
- **Gripper:** it read 35.9 mm shut on nothing and 36.7–38.2 mm on the tube. Session 3 read 43.5 and 44.3–44.9, so the whole scale has shifted about 7.6 mm since then, and the grip is the same.

**The video** is on mpzy only, at `results/cycles/20261211-065756Z/video/20261211T065852Z.ts`: 131 MB, 06:58:52–07:04:24 UTC, 1080p at 15 fps. It isn't uploaded or blurred.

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
  *That held for the simulated cell only.* On the real cell, the cap also stretched the rise from the box at 1.5× and 2×. See [the run](#the-run-records-in-run).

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
