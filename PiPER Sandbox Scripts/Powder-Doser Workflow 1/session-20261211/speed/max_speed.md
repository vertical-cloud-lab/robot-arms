# How fast the arm could and should go (after the speed test, 2026-12-11)

jss265 asked, once the speed test had run, for the fastest the arm **could** go and the fastest
it **should** go. The numbers are from [`max_speed.py`](max_speed.py) → [`max_speed.txt`](max_speed.txt),
run on the speed test's records ([`run/`](run/)) and session 3's at 1× ([`../cycles/session3/`](../cycles/session3/)).

**Video of the speed test:** [youtube.com/watch?v=mP_OmJXa6UY](https://www.youtube.com/watch?v=mP_OmJXa6UY)
(public, 5.5 min, real time). It's mpzy's recording, cropped to the arm's cell, with the speed, the
leg and a UTC clock on screen. [`make_video.py`](make_video.py) builds it. Nobody is in it: I looked
at a frame every 2 s, and checked all 4,952 frames for anything coming in at the crop's edges.

## Short answer

Speeds are multiples of the 3-hour run's (session 3, 1×).

- **Should, now: 3×.** It's the fastest that has run on the arm, and it matched 1× on every count.
  Only 2 cycles have run at 3×, so watch the first long run at 3× for its first 20–30 min.
- **Next: 4×,** once the spike check keeps up (below) and `SPEED_FACTOR_MAX` allows it, after
  2 supervised cycles like today's.
- **Could, with the code as it is: 3×.**
  - `cycle_test.py --speeds` refuses anything faster (`SPEED_FACTOR_MAX = 3.0`).
  - Past that, the arm's own speed cap in the code (30%, about 52°/s) would start to slow the
    fastest joint at about 5×.
- **Could, on the hardware:** the joints could turn about 7× faster than they did at 3×. But a
  round trip never gets under about 12.5 s, however fast the arm moves.

## What the test showed

| | 1× (session 3) | 1.5× | 2× | 3× |
|---|---|---|---|---|
| Round trip, start to start | 76.9 s | 58.4 s | 47.7 s | 36.6 s |
| Each leg: moving / not moving | 33.6 / 5.1 s | 23.5 / 5.0 s | 16.7 / 5.1 s | 11.9 / 5.2 s |
| Fastest joint (measured) | 12°/s | 16°/s | 20°/s | 25°/s |
| Fastest gripper tip | 52 mm/s | 78 mm/s | 101 mm/s | 151 mm/s |
| Most lag | 0.53° | 0.63° | 0.74° | 1.28° |
| Gear after the push, from midway | −0.2 to +4.0 mm | +3.0, +3.0 | +3.8, +1.5 | +4.0, +3.2 |
| Spike check: share of the free moving time it watched | 82% | 77% | 66% | **55%** |
| … with its window scaled to the speed (0.5 s ÷ factor) | 82% | 83% | 82% | 82% |
| … biggest jump it would then see (warns at 1 A) | 1.14 A | 0.44 A | 0.66 A | 0.42 A |

The pull and the push drew the same at every speed (J2 2.8–2.9 A on the pull), and the motors
stayed at or under 29 °C. There was one warning: at 2×, J5's current jumped 1.0 A on the lift out
of the box. That's the known wrist load, which happened 4 times in session 3's 146 cycles.

## Could: the hardware

- **Joint speed.** At 3× the fastest joint turned at 25°/s.
  - The PiPER's joints are rated 180–225°/s. AgileX's own page gives 225°/s for J5; resellers list
    J1 180, J2 195, J3 180 and J4–J6 225°/s.
  - The firmware takes a top speed per joint of at most 3 rad/s (172°/s): piper_sdk 0.6.2's
    `MotorAngleLimitMaxSpdSet`.
  - So the joints could turn about 7× faster than at 3×, about 1 m/s at the gripper.
- **Acceleration.** piper_sdk's `JointMaxAccConfig` sets at most 5 rad/s² (286°/s²).
  `arm.follow()` caps its moves at 360°/s² (`MAX_JOINT_DEG_S2`). That cap already stretched the
  rise from the box at 1.5×, 2× and 3× (not at 1×), so the shortest moves stop getting shorter.
- **The round trip doesn't follow the arm's speed.** About 12.5 s of it doesn't speed up:
  - about 5.1 s per leg of not moving, mostly the gripper opening and closing
    (`GRIPPER_MM_S`, 40 mm/s, doesn't scale with the factor);
  - about 1.1 s between legs, the 1 s pause, which the camera's look counts toward.

  At 3× that's a third of the 36.6 s. Even if the moves took no time at all, a round trip would
  take about 12.5 s.

## Could: the code as it is

- **`SPEED_FACTOR_MAX = 3.0`:** `--speeds` refuses anything faster.
- **The arm's own speed cap:** `SPEED_PERCENT_FAST`, 30% over 2×. That's about 52°/s, scaled
  from #15's 20% ≈ 35°/s.
  - The fastest joint target at 3× was about 31°/s, so the cap would start to slow it at about 5×.
  - For comparison, teleop's follower runs the cap at 40% and the joints at up to 45°/s by default.

## Should: 3× now, 4× next

1. **3× is tested, and it was as good as 1×,** as the table shows: the same gear placement, the
   same pull, and lag well under the 5° warning.
2. **The spike check falls behind as the arm speeds up.**
   - `arm.jumps()` needs the first 0.5 s of a move, plus 3 readings, before it can see a jump.
   - At 3×, 10 of the 28 moves without contact were shorter than that, so it never looked at
     them. Overall it watched 55% of the free moving time, against 82% at 1×.
   - The stall check, the arm's own collision protection (level 1) and the E-stop still cover
     every move.
   - **The fix:** scale `SPIKE_WINDOW_S` with the speed factor (0.5 s ÷ factor). Replayed on
     this run, that watches 82% at every speed, and sees no more than 0.42 A at 3×, against the
     1 A warning. I'd make it before running 3× for hours, and before anything faster.
3. **Past 3×, each step saves less.**
   - From the moving and not-moving times above: about 30 s per round trip at 4× and 27 s at 5×,
     against 36.6 s at 3×. The acceleration cap stretches more moves the faster they go, so these
     are best cases.
   - Speeding up the gripper would save up to about 5 s per round trip, nearly as much as going
     from 3× to 4×.
4. **People stand next to this cell.**
   - Industrial-robot safety standards (ISO 10218-1, reduced speed) keep the tool under
     250 mm/s when a person may be next to a robot.
   - At 3× the gripper tip peaked at 151 mm/s; 4× would be about 200 mm/s and 5× about 250.
   - People reset and watch this cell by hand, and the E-stop is the only hard stop, so I'd stay
     at or under 4×.

## Sources

- AgileX's joint ratings: [OpenELAB's PiPER-H listing](https://openelab.com/products/agilex-robot-arm-piper-h),
  and [AgileX's PiPER page](https://global.agilex.ai/products/piper) (J5 225°/s). I found no
  per-joint table for the base PiPER's J1–J3 from AgileX itself.
- piper_sdk 0.6.2 (`pip install piper_sdk`), `interface/piper_interface_v2.py`:
  - `MotorAngleLimitMaxSpdSet`: `max_joint_spd`, 0–3000 × 0.001 rad/s;
  - `JointMaxAccConfig`: 0–500 × 0.01 rad/s²;
  - `MotionCtrl_2`: `move_spd_rate_ctrl`, 0–100%.
