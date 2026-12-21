# How stiff the arm is: a prior for Monday

Monday builds version C unless try 2 finds the arm 50 N/mm or stiffer across C's wall. Until now there was no
number for the arm's stiffness. This estimates it from what already exists: PR #83's 54 real-arm traces, AgileX's
current-to-torque coefficients, MuJoCo Menagerie's PiPER, and published gearbox data. Nothing here touched an arm.

## The estimate

At C's let-go (241 mm out), in N/mm at the fingers. Each cell is the median, then the 10th to 90th percentile.

| Where the encoders sit | Across C's wall | Along it | Down |
|---|---|---|---|
| **On the motors (more likely)** | **12 (7.5–21)** | **9 (6–15)** | **22 (15–35)** |
| On the joints | 38 (16–78) | 27 (12–60) | 66 (39–128) |

- **The chance of 50 N/mm or more across the wall** is 0 % with the encoders on the motors and 32 % with them on
  the joints. Weighted 80/20 (a judgement, see step 6), that's about 6 %.
- **The other poses are close.** C's press bottom, the motor's let-go and try 2's spot are within 5 % of these. A's
  let-go is 9 N/mm across its wall (6–15), but A doesn't depend on it.
- **A cross-check agrees with the first row.** IIT's group reports a 15–19 Hz structural resonance on a PiPER-L.
  If that is the arm swinging about J1 at C's pose, J1 is 15–24 N/mm at the fingers (Menagerie's inertia about J1,
  0.099 kg·m²). That's only a rough check: their pose and method aren't given.

![The prior at Monday's poses, and where the arm bends across C's wall](estimate.png)

## What try 2 should see

Try 2 pushes at try 1's wall spot (249 mm out). The model gives the same stiffness there as at C's let-go (ratio
1.00, 0.97–1.02), so read try 2's numbers as C's. How far the sleeves should move:

| Push | Encoders on the motors, 5 N | 10 N | Encoders on the joints, 5 N | 10 N |
|---|---|---|---|---|
| Sideways (`a`/`d`, across C's wall) | 0.41 mm (0.23–0.67) | 0.83 mm (0.47–1.34) | 0.13 mm (0.06–0.32) | 0.27 mm (0.13–0.64) |
| Out and in (`w`/`s`, along C's wall) | 0.57 mm (0.33–0.89) | 1.15 mm (0.66–1.78) | 0.19 mm (0.08–0.41) | 0.37 mm (0.17–0.81) |
| Down | 0.24 mm (0.15–0.35) | 0.48 mm (0.29–0.70) | 0.08 mm (0.04–0.13) | 0.16 mm (0.08–0.26) |

**The reading that changes the plan** is 10 N sideways moving the sleeves 0.2 mm or less (50 N/mm or stiffer). Then
build A. Around 1 mm is the runbook's 10 N/mm rows. Anywhere between, C still goes: the runbook's 0.1–0.2 mm toward
the pinion sits inside both the 10 and the 50 N/mm windows.

- **Use a dial gauge if there is one.** Telling 0.2 mm from 0.4 mm takes about ±0.05 mm. Calipers held against a
  moving arm are marginal.
- **Push both ways and read at 0 N in between:** 0, +5, +10, 0, −5, −10, 0 N. The 0 N readings differ by the play.
  Take each push from the 0 N reading just before it.
- **Read as soon as the scale reaches the force, and again after 5 s.** The servo looks like it winds out slow
  loads (step 3), so a push held still may read stiffer than C's press feels. If the reading creeps back, use the
  first one.
- **Mind the wrist.** 10 N out and in puts about 2.5 N·m on J5 (2.3–3.2 A), and 10 N sideways 2.2 N·m on J4
  (2.1–2.9 A). [piper_sdk issue #120](https://github.com/agilexrobotics/piper_sdk/issues/120) (firmware S-V1.8-6)
  has J5 slipping at 3.7 A or less under an outside load, with its reading still on target. So stop at 5 N out and
  in. If a 0 N reading doesn't come back, suspect a slip. Then power the arm off and on (parked, through
  `arm_power.py`) before anything is taught. The issue's reporter says the joints only re-read their true position
  at boot.

## How it was done

1. **The readings move in steps of about 0.1°.** The median step is 0.09–0.11° on each joint that moved, about 0.4 mm
   at the fingers. One reading can't show a 0.1 mm move, so every fit below uses means of 10 readings (0.2 s).
2. **Amps to newton-metres.** AgileX's pyAgxArm gives 4.725 N·m/A on J1–J3 and 0.779 on J4–J6. Fitting the free
   moves' currents to Menagerie's gravity torques gives 3.0 (J2), 5.5 (J3) and 1.06 (J5) N·m/A, R² 0.91–0.97.
   0–0.3 kg in the gripper changes them by up to 12 %. That backs AgileX's coefficients to within 40 %. piper_sdk
   0.6.2's 1.18 N·m/A on J1–J3 is 2.5–4.6 times too low.
3. **The servo, as the encoders see it.**
   - **Gravity leaves no error.** J2's error doesn't change with its gravity load (1.4–12 N·m in the free moves).
     That puts it at 78,000 N·m/rad or more. The firmware cancels gravity or winds out steady loads.
   - **Outside loads do leave one.** Each pull out of the clips and push into them was fitted on its own:
     - J2: 4,700 N·m/rad (3,100–7,000) on 23 ordinary pushes (6 N·m), and 25,000 on leg 8's push that came down on
       the clip (28 N·m).
     - J3: 6,300 on the pushes, and 37,000 on leg 8's.
     - J5: 700 (240–1,200) on the pushes (0.8 N·m), and 8,400 on leg 8's (3.3 N·m).
   - **So the servo isn't a linear spring.** Each joint gives about 0.02–0.07° whatever the load, from 0.8 to
     28 N·m. Small loads read soft and large ones stiff.
   - **J1 and J4 take the load across C's wall, but the logs barely load them.** Their only outside load is the
     gripper closing on the clipped auger (3.7 and 1.5 N·m), which didn't move their readings. With 0.1° steps that
     only says J1 is 1,900 N·m/rad or more, and J4 800 or more. So they are taken by class: 3,000–40,000 N·m/rad on
     J1–J3, and 700–20,000 on J4–J6.
4. **What the encoders can't see** hasn't been measured on this arm, so it is a range:
   - The gearboxes: 1,500–13,000 N·m/rad on J1–J3 and 500–5,700 on J4–J6. The stiff ends are Harmonic Drive's
     CSF-17-50 and CSF-14-50. The soft ends are a guess for small planetary gearboxes, which don't publish this.
   - Links, bearings, base, gripper and sleeves: 100–600 N/mm sideways, 200–1,000 N/mm down.
5. **Through the arm's Jacobian.** This uses piper_sdk's DH table and PR #114's 156 mm TCP. The levers are:
   - Across C's wall: J1 240 mm and J4 225 mm.
   - Along it: J3 324 mm and J5 246 mm.
   - Down: J2 241 mm and J3 239 mm.

   A Monte Carlo draws every range log-uniformly (40,000 arms).
6. **Two cases for the encoders.** On the motors, the gearboxes are outside the loop and add their give. On the
   joints, the servo corrects for them. The motors are more likely, for three reasons:
   - In issue #120 the physical joint slips while the reading stays on its target. The reporter infers that the
     runtime position comes from the rotor.
   - The DexWrist paper (arXiv 2507.01008) calls the PiPER's joints "highly backdrivable QDD". Joints of that kind
     usually have one encoder, on the motor.
   - The 15–19 Hz resonance fits that case.

   Hence the 80/20 weighting.

![The servo, from PR #83's traces](servo.png)

## Where it bends

Across C's wall, with every range at its middle (encoders on the motors, 15 N/mm in all):

| Part | Share of the give |
|---|---|
| J4's gearbox | 45 % |
| J4's servo | 20 % |
| J1's gearbox | 19 % |
| J1's servo | 8 % |
| Links and gripper | 6 % |

The wrist roll (J4) is the soft spot.

## Measured and assumed

- **Measured on this arm:**
  - the reading steps
  - current to torque (AgileX's coefficients, checked against gravity to within 40 %)
  - the servo's stiffness on J2, J3 and J5 under outside loads
- **Assumed:**
  - where the encoders sit (80/20)
  - the gearboxes', links' and gripper's stiffness (published parts, no PiPER data)
  - J1's and J4's servo (by class)
  - that the 15–19 Hz mode is J1's at this pose
- **Not in the numbers: play.** Across the wall, J1 and J4 carry no gravity load, so any play in their gearboxes
  is free to move. Joint modules of this size quote 9–15 arcmin of backlash (CubeMars AK80-9: 11–15 arcmin). That would
  be about ±0.35–0.5 mm at the fingers per joint, and with the encoders on the motors the arm can't see it. Within
  the play the arm moves freely, so the lead-ins can centre the clip; it acts like a soft arm (the runbook's
  2 N/mm rows) and doesn't argue for A.

## Recommendation for Monday

- **Stay with C.** The prior puts the arm at about 12 N/mm across C's wall (7.5–21), so the 10 N/mm rows of the
  teaching tables apply. The chance of 50 N/mm or more is about 6 %.
- **Keep try 2.** It settles what this can't: where the encoders sit, and how much play there is. Judge it by the
  10 N sideways reading, as above.
- **Down is near the simulations' 30 N/mm** (22, 15–35), so PR #114's 0.6 mm past seated should do. If try 2 finds
  under 10 N/mm down, raise `PRESS_PAST_SEATED_MM`.

### A side finding: the 2 A press stop

PR #114 stops the press when any joint's current changes by 2 A. At C's let-go, that is:

| Push | Joint that trips first | Newtons at the fingers |
|---|---|---|
| Straight down | J2 | 25–40 N |
| Along the wall | J5 | 6–9 N |
| Across the wall | J4 | 7–9 N |

J4–J6 get about a sixth of J1–J3's newton-metres per amp, on nearly the same levers.

In `insertion/held_press.json`, at 10 N/mm, C's press puts 6 N of side load on the arm when the hand is 0.5 mm off
along the wall, and 10 N at 1 mm off. So C's press may stop on J5 before the snap when the hand is more than about
0.5 mm off along the wall. A's clip is let go first, so its press is mostly down and the stop doesn't affect it.

Don't raise J4–J6's stop to get past this: issue #120 has J5 slipping at 3.7 A or less. Keep the teach within 0.5 mm along
the wall, as the runbook already says. Read J4's and J5's rise in the first press traces.

## Files

| File | What it is |
|---|---|
| [`stiffness.py`](stiffness.py) | The analysis. Run `MUJOCO_GL=egl python monday/stiffness/stiffness.py` from `bom/station-concept`; it takes a few seconds. It reads PR #83's traces from its branch with `git archive` (or `--pr83 DIR`). |
| [`stiffness.json`](stiffness.json) | Every number: the fits, each push's servo stiffness, the ranges, the levers and Monte Carlo at each pose, what try 2 should see, and the press stop. |
| [`servo.png`](servo.png) | The reading steps, leg 8's blocked push, and current against gravity. |
| [`estimate.png`](estimate.png) | The prior at Monday's poses, and where the arm bends across C's wall. |
