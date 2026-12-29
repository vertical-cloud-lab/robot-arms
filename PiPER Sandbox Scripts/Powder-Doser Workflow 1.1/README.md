# Powder-Doser Workflow 1.1 (improved motion and impedance control)

A draft of workflow 1's cycle test (`../Powder-Doser Workflow 1/`, PR #83 and #123) whose moves
are quicker and smoother, and whose contact steps run under impedance control. Asked for in
[#121](https://github.com/vertical-cloud-lab/robot-arms/issues/121), following
[the position-vs-impedance answer there](https://github.com/vertical-cloud-lab/robot-arms/issues/121#issuecomment-8133344160).

**Status: dry runs only. The arm has never run this code.** Read "Before the first powered test"
first. 1.1 imports workflow 1's code from `../Powder-Doser Workflow 1/`, so that folder must be
there (it is on main once #123 is merged).

## Running it

Same command line as workflow 1's `cycle_test.py`, plus two options:

```bash
python cycle_test.py --dry-run --go --yes --legs 4                 # simulated arm and camera
python cycle_test.py --dry-run --go --yes --legs 2 --gear-on-clip  # the gear lands on a clip
python cycle_test.py --go --legs 2 --impedance off                 # on the arm: 1.1's motion only
python cycle_test.py --go --legs 2                                 # and impedance control
```

- `--impedance joint` (the default) / `cartesian` / `off`: how the contact steps are controlled.
  `off` does them in position control, as workflow 1 does.
- `--speeds "1:2"` and the rest work as in workflow 1. 1.1's base speed is workflow 1's 3×.

## What changed, and why

Workflow 1's moves stop at the end of every path: one leg is 10–14 moves, each starting and
ending at rest on a raised-cosine profile. At 3× that was 36.5 s per round trip on the arm. Above
about 10× the arm only spent about 11.6 s per round trip moving, because short moves hit the
acceleration cap; the gripper took about 10 s and the camera 0.6–2.6 s
([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7612436072),
[the shorten-before-speeding-up note on #95](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7764153821)).
Going faster also costs something: lag up to 4.7°, more drift of the gear along the clips, and
TCP speeds up to 340 mm/s, above ISO 10218-1's 250 mm/s reduced speed. So 1.1 cuts the stops
and the waiting rather than raising the speed:

| | Workflow 1 | 1.1 |
| --- | --- | --- |
| Moves per leg | 10–14, each from rest to rest | 3–4 contact-free moves: the paths are joined, with corners rounded within 25 mm (`motion.blend`). Every rounded corner is re-checked with workflow 1's own reach and collision checks. |
| Timing | raised cosine per path, at the path's speed | time-optimal along the whole move under per-joint velocity (`JOINT_DEG_S`) and acceleration (286°/s², AgileX's own, [asked for by Joshua](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7640076385)) limits and a 250 mm/s TCP cap; then a 0.1 s moving average bounds the jerk (`motion.time_path`) |
| Speed zones | one speed per path | the same speeds per stretch: the last approach into the clips or box still goes at `APPROACH_MM_S`, the move speed everywhere else |
| Stream | 50 Hz | 200 Hz. The spike, stall and arrival checks still run at 50 Hz, so their limits mean the same. |
| Gripper | moves with the arm stopped, then waits 0.3 s | opens while the arm moves (the stream holds at the approach if it hasn't finished); faster ramps; done once the fingers have stopped for 0.15 s |
| Pull out of the clips | 70 mm at `PULL_MM_S`, position control | impedance control, done as soon as the tube comes free (30 mm minimum); it came free at 28 mm on the arm ([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7601588478)). The rest of the lift is joined to the carry. |
| Push into the clips | position control; current check afterwards (`check_push`) | impedance control. The spring's pull is capped at 25 N, and the push stops if the gripper falls 12 mm behind its target or the spring passes 40 N. |
| Close on the tube, box lift | position control | under the spring (the fingers can centre the arm on the tube); the first 25 mm of the lift out of the box too |

**Dry-run timing** (same simulator and runner, 29 Dec; per leg from `cycles.csv`, camera look and
pauses included):

| | Leg 1 out (from READY) | Leg 2 in | Leg 3 out | Leg 4 in | Round trip (legs 3+4) |
| --- | --- | --- | --- | --- | --- |
| Workflow 1 at 3× | 23.5 s | 15.6 s | 17.4 s | 15.3 s | 32.8 s |
| 1.1, `--impedance off` (its motion only) | 11.8 s | 8.4 s | 8.9 s | 8.4 s | 17.3 s |
| 1.1 (impedance control) | 13.4 s | 13.4 s | 10.6 s | 13.3 s | 24.0 s |

The carry alone (lift, swing, lower), from workflow 1's own paths: 11.9 s in 4 moves at 1×
becomes 7.5 s in one move at the same speeds, and 4.5 s becomes 2.7 s at 3×. Peak jerk at 3× is
about 2,900°/s³. Impedance control currently costs 6.7 s per round trip over `--impedance off`:
each of its three contact steps spends about 0.7 s entering and leaving MIT mode, and its
gripper moves wait inside the step. Trimming that (closing the gripper during the softening,
shorter entry once the float test has checked the gravity model) is the next thing to do.

## Impedance control: what it is, and what the PiPER can measure

![impedance loop](docs/impedance_loop.png)

Impedance isn't measured: the controller **imposes** it. In MIT mode each joint driver runs
`τ = kp (q_ref − q) + kd (q̇_ref − q̇) + t_ref` on its own encoder, so the arm behaves like a
spring and damper pulling toward a reference that `impedance.py` moves along the path.
`impedance.py` picks per-joint `kp` so the gripper is about 0.5 N/mm along the auger, 0.3 N/mm
across it and 2 N/mm vertically (`settings11.SPECS`). `t_ref` carries the gravity model.

**It is not just current.** Current is the output, and gives only a noisy force estimate. The
force on the gripper is read as the spring's stretch (`kp × (q_ref − q)`, from the encoders),
which is what the caps and stops use. Stiffness is measured the usual way: push with a known
force and read the deflection, `K = ΔF/Δx`:

![stiffness measurement](docs/stiffness_measure.png)

What the PiPER reports (`docs/piper_sensing.png`): joint angles; per motor its speed, current,
position, bus voltage, driver and motor temperatures and fault bits (collision, stall,
over-current…); the arm's status and end pose; and the gripper's opening, effort and status.
It has **no joint torque sensors, no force/torque sensor, no IMU and no tactile sensing**. Joint
torque is estimated from motor current × torque constant (1.18 N·m/A on J1–J3, 0.96 on J4–J6).
`gravity.py`'s fit suggests that underestimates the real torque by about 3×
(`docs/gravity_fit.png`), the same direction PR #23 found.

![piper sensing](docs/piper_sensing.png)

## The digital twin (`twin/`)

PR #77's MuJoCo twin, with workflow 1's clamp, pushing the auger into the clips from 50 mm
above at 24 mm/s (`twin/push_compare.py`; details and caveats in `twin/README.md`):

![push compare](twin/media/push_compare.gif)

| | Position control (twin's gains) | Impedance (1.1) |
| --- | --- | --- |
| 3 mm off across the clips | seated, peak 11 N | seated, peak 10 N |
| Gear lands on a clip | not seated, gear on the clip tips, 71 N, J2 at its torque limit | blocked at 1.4 s, backed off 10 mm, 21 N |

In 1.1's own dry run with `--gear-on-clip`, the push stopped at the 12 mm deflection limit with
10.4 N on the spring, then backed up and parked. The twin calls for some changes before trusting
the numbers: its clips were softened to about 5 N each, and the auger was welded to the
fingers. It also showed that pitch stiffness has to stay high (≥ 40 N·m/rad) while the grip is
outside the clips, or the far clip tilts the auger.

## Safety layer

On top of workflow 1's checks (spike, stall, arrival, feedback gap, grip width, faults):

- The spring's force is capped (`f_cap`). The reference stops advancing along the path once
  the spring's pull along it reaches the cap, so the arm can't wind up.
- The step stops if the spring passes `f_stop` or the gripper falls `deflect_stop_mm` behind.
- Joint feedback older than 0.1 s gives a fault: the arm holds for a person. A control loop
  more than 0.1 s late gives a stop: back up and park.
- Entering MIT mode starts stiff (`KP_ENTRY`) for 0.25 s and measures the sag, which becomes the
  torque bias, before softening over 0.3 s. On leaving, the joints stiffen over 0.15 s before
  going back to position mode at the current pose. Any exception does the same.
- After a stop, the back-up runs at workflow 1's 1× speeds, not 1.1's.

## Before the first powered test

None of this has run on the arm. In this order, with someone at the E-stop:

1. **Units of `kp`, `kd` and `t_ref`.** The SDK's ranges are `kp` 0–500, `kd` −5..5 and `t_ref`
   ±8 (the public docstring says ±18). Nothing here confirms their units. Start at a tenth of
   the gains, at a safe pose.
2. **A float test.** With `kp = kd = 0` and `t_ref = gravity.torque(q)`, the arm should neither
   sag nor rise. Scale the gravity model until it doesn't, since the current-to-torque factor
   looks about 3× low.
3. **The switch between MOVE J and MOVE M**, both ways, at rest, and **what the drivers do
   if MIT frames stop.** Unplug CAN in the middle of a hold, with the arm over a soft surface.
4. **A stiffness test.** Pull on the gripper with a luggage scale. The deflection should match
   `impedance.effective_stiffness` to within about 30%.
5. Then `--impedance off` for the motion alone, then one leg with impedance at `--speeds 0.5:1`.

## Files

| File | What |
| --- | --- |
| `cycle_test.py` | the entry point: workflow 1's cycle test, with 1.1's two legs |
| `arm11.py` | workflow 1's `Arm` with blended moves, the overlapping gripper and `comply()` |
| `motion.py` | blending, time-optimal timing with bounded jerk, stream statistics |
| `impedance.py` | MIT-mode impedance control: gain fitting, the control loop, the safety layer |
| `gravity.py`, `gravity_fit.json` | gravity and friction model fitted to workflow 1's 50 Hz traces |
| `settings11.py` | 1.1's settings (`apply()` patches workflow 1's `settings`) |
| `sim11.py` | the dry run's arm: workflow 1's simulated arm, which also answers MIT mode, with clip and gear contact |
| `docs/` | the figures and the script that makes them |
| `twin/` | MuJoCo twin comparisons and a path renderer |
| `tests/test_11.py` | unit tests |

## Not done

- Not run on the arm. No powered tests at all.
- Tests: `python -m pytest tests -q` (motion limits, the gain fit, the torque split) and the dry
  runs (`--dry-run`, with and without `--gear-on-clip` and `--impedance off`). No test yet runs
  the dry run itself.
- `--impedance cartesian` is written but has had only a sanity check, no dry run.
- `PULL_MM` and `APPROACH_MM` are still 70 mm. The 70 → 45 and 70 → 30 proposals
  ([1](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7601588478),
  [2](https://github.com/vertical-cloud-lab/robot-arms/pull/83#issuecomment-7604159224)) would
  save more. The pull now ends early on its own.
- The clips' camera look still runs after each push, about 0.6–2.6 s.
