# Does the arm-buildable doser dose like #193? MuJoCo results

[`../doser_sim.py`](../doser_sim.py) builds one model of the doser's moving parts and runs it twice. One run is
powder-doser's #193 (screws, M5 hinge bolts, locknuts). The other is the doser as changed in
[`../../arm-doser/`](../../arm-doser/README.md) (printed hinge pins under snap caps, servos in hooked channels, the
stepper in its cradle and clip, C-clips on hooks, the tap collar held by a U-clip, the solenoid on pegs under a strap,
the stand on printed pins). Both get the same inputs, taken from powder-doser's firmware (`trickle_tap/config.py`).
Every number below is in [`results.json`](results.json): the runs, and under `model` the model's inputs and the
plate group's mass.

![Tilt, outlet movement by function, taps and the stand, for #193 and the changed doser](doser_sim.png)

## The answer

| Function | #193 | Changed | Verdict |
|---|---|---|---|
| 1. Tilt: where the plate stops, 0–30° | within 0.035°; up vs down under 0.001° | within 0.015°; 0.000° | No change |
| 1. Tilt: snap move 0→15° | 0.92° over, settled in 0.19 s | 1.14° over, 0.17 s | Small change: 0.2° more overshoot |
| 2. Stepper turning, 60 and 240 rpm | outlet moves 0.003 mm | 0.008 mm; backlash +0.11 mm | Small change |
| 2. Stepper against a jammed auger | outlet 0.03 mm | 0.42 mm (auger lifts 0.25 mm) | Small change, drops back after |
| 3. Taps at 15° | 400 g peak; outlet moves 0.12 mm | 408 g; 0.31 mm (tube lifts 0.18 mm) | Same tap, but the tube bounces: fix |
| 4. Worst loads | bolts take 237 N | caps 38 N each, hooks 30 N | Nothing unseats, but at a stall the hinge caps' prongs are past their strength (section 4) |
| 5. The stand | bolted: 0.024 mm | pinned: up to 3.0 mm across | Worse: tighten one side leg |

- The plate tilts the same, and the auger turns the same. No change matters for dosing.
- The tap that reaches the outlet is the same (peak 408 g against 400 g). What changes is the tube. #193 bolts its
  C-clips down and clamps its collar. The changed doser leaves the tube 0.25 mm to lift under the C-clips' barbs and
  the collar 0.20 mm loose on the tube, so each tap bounces the tube up to 0.18 mm. Either fix stops it: hold the
  collar snug on the tube, or cut the C-clips' lift to 0.05 mm.
- On pins, the stand has no stiffness inside its play. A bump or a tilt move can leave the outlet up to 3.0 mm
  across and 1.2 mm along from where it was over the balance. Making one side leg's two joints tight cuts that to
  0.02 mm across and 0.5 mm along.
- Under the worst loads every play is reached and none is passed. Every snap holds with margin except the hinge
  caps at a servo stall: their barbs then carry more than CalculiX's prong can take in bending (section 4). Keep
  the servos off stall.

## 1. Tilt

**What ran.** Both servos as position servos with a ±0.25° deadband, a torque-speed line and a 1.0 N·m stall, told
the angle at 50 Hz like the firmware. The plate was swept through the dosing range, 0→30→0°, at 5, 30 (the
firmware's speed at the plate) and 60°/s. It was also stepped up and down in 5° moves, ramped or as snap moves
(`SERVO_SPEED_DEG_PER_S = 0`). Every run uses the plate's zero as set at the first test (see below).

- **Where the plate stops.** In #193 the plate settles 0.009–0.035° from the command; in the changed doser,
  −0.001 to +0.015°. Going up and coming down, the settled angle differs by at most 0.0005° and 0.000°. That is no
  hysteresis.
- **Why there is none.** The plate group weighs 412 g (#193) and 409 g (changed), with its centre of mass 87–88 mm
  behind the hinge: a 0.35 N·m moment. That holds every play of the tilt drive to one side across the whole range.
  The teeth stay on one flank. The hinge pins stay pressed back (and, in the changed doser, up against the caps).
  The servo cases stay rocked onto their hooks. The plays only matter when the load reverses: the end of a snap
  move, a tap, a stall.
- **The zero.** The plays put the plate 2.39° (#193) and 1.02° (changed) off the servos' zero. Most of #193's is
  its hinge: the plate's hole sits 0.6 mm off the M5 bolt, which turns the 28T gear 1.9° on its pinion. It is the
  same at every angle, so setting the zero in software removes it.
- **The outlet.** Settled, the outlet sits 0.60 mm (#193) and 0.23 mm (changed) from where it would be with no
  play, the same at every angle (up to 0.63 and 0.26 mm after snap moves). At the firmware's 30°/s it comes back to
  the same place going up and coming down, within 0.01 mm in both. After snap moves, up and down can land up to
  0.11 mm (#193) and 0.17 mm (changed) apart, as the plate slides along its hinge in the end play (0.60 and
  0.90 mm). How far it slides depends on the step size (0.07 and 0.04 mm at half the step), so take it as up to
  0.1–0.2 mm in both.
- **While moving.** The plate lags the command by the same amount in both. Going up against coming down at the
  same command, it differs by 0.32° at 5°/s, 1.6–1.7° at 30°/s and 3.0–3.3° at 60°/s. That is the servo, not the
  joints.
- **Snap moves.** 0→15°: 0.92° overshoot (#193) against 1.14° (changed), within 0.05° after 0.19 s against
  0.17 s. The outlet rings out 0.40 mm against 0.65 mm after first reaching the angle. 0→30°: 1.12° against 1.32°,
  0.30 s against 0.27 s. Moves down and 1° steps are the same in both (0.29–0.37° and 0.10° overshoot).
- **Where the extra 0.2° comes from.** The gears' separating force holds the changed doser's hinge pins up against
  their caps, 0.2 mm above the seat's centre. With the servo cases rocked onto their hooks, that leaves the servo
  meshes 0.22 mm of backlash where the plate settles, against 0.15–0.17 mm in #193 (0.10 mm assumed at the nominal
  centre distance). When the load reverses at the end of a snap move, the teeth part, the pins drop onto their seats,
  and the plate swings further before the teeth catch it. Taking the plays out one at a time: with the pins held at
  the caps the overshoot is 1.00° and the ring-out 0.31 mm; with the servo cases screwed, 1.12°; with the motor
  screwed, 1.11°; with all three, 0.97° (#193: 0.92°). At the firmware's 30°/s ramp the load does not reverse, so
  none of it shows.
- **Verdict: no change** in where the plate doses from. A small change in snap moves: 0.2° more overshoot, settled
  in the same time.

## 2. Stepper

**What ran.** The stepper as a position drive with its 0.10 N·m holding torque (the stability check's value) and
the firmware's 4 rev/s² ramp. It turned the auger at 60 and 240 rpm (the firmware's default and top), both ways,
with the plate at 15°. Then the auger was held fast and the stepper driven past it at full torque: 10 N at the teeth.

- **Turning.** The teeth carry about 1 N (the assumed 0.02 N·m auger load). That is not enough to lift the auger
  (71 g, with the collar and solenoid riding on it) or the motor (180 g), so nothing lifts: the pinion rises
  0.004 mm in #193 and 0.0001 mm in the changed doser, and the auger stays down in its C-clips. The outlet moves
  0.003 mm and 0.008 mm. 240 rpm is the same as 60 rpm.
- **Centre distance.** #193: +0.001 mm. Changed: the motor's boss slid to the end of its slot, +0.15 mm from
  centred (+0.09 mm while the plate tilted to 15°, the rest as the teeth took load). That opens the backlash by
  0.11 mm (2 × tan 20° × 0.15). The auger lags the motor by up to 0.26° of auger turn instead of 0.12°. At
  powder-doser's guess of 0.5 g per auger turn, the extra 0.14° is 0.2 mg. The stability check found +0.12 mm
  (0.24 mm worst) for the same slot.
- **Jam.** #193: the teeth's 10 N opens the centre distance 0.01 mm and presses the auger 0.03 mm into its bolted
  C-clips' grip; the outlet moves 0.03 mm. Changed: one way, the 10 N lifts the auger the full 0.25 mm into its
  C-clips' barbs, and the outlet moves 0.42 mm. The other way, it lifts the motor's pinion the full 0.45 mm into its
  clip; the outlet moves 0.07 mm. The teeth stay in mesh: both lifts are along the teeth, and the centre distance
  stays at +0.16 mm. Both drop back when the jam clears.
- **Verdict: small change.** The auger turns the same. Backlash is 0.11 mm larger. Under a jam the auger or the
  motor lifts its play.
- In the model the motor slides because MuJoCo's friction is soft. The real clip may hold it centred until a jam.
  Either way it stays inside the slot's 0.15 mm.

## 3. Taps

**What ran.** A fine-phase burst: 2 taps (`DOSE_TAPS_PER_BURST`), 60 ms on and 150 ms off, the coil pulling 3 N
(assumed), the plate at 15°, the stepper unpowered. The plunger hits the tube through the collar's window. The
collar, with the solenoid on it, rides on the turning tube. All four collar fits by both solenoid mounts ran on
both dosers, plus two fixes on the changed doser.

| Configuration (plate at 15°) | Peak at the outlet, 2 kHz | RMS, first 20 ms | Outlet moves | Tube lifts in its C-clips |
|---|---:|---:|---:|---:|
| #193: screw clamp, solenoid screwed | 400 g | 14.8 g | 0.12 mm | 0 (bolted) |
| Changed: U-clip at printed width (0.20 mm gap), pegs + strap | 408 g | 15.7 g | 0.31 mm | 0.18 mm |
| Changed, with a screw clamp, pegs + strap | 400 g | 14.7 g | 0.11 mm | 0.03 mm |
| Changed, with a screw clamp, solenoid screwed | 410 g | 14.8 g | 0.21 mm | 0.04 mm |
| Changed, U-clip 0, solenoid screwed | 400 g | 15.0 g | 0.23 mm | 0.11 mm |
| Changed, U-clip 0.3 (0.15 mm gap), pegs / screwed | 390 / 402 g | 14.5 / 15.2 g | 0.13 / 0.23 mm | 0.06 / 0.03 mm |
| Changed, U-clip 0.6 (0.10 mm gap), pegs / screwed | 381 / 372 g | 14.6 / 15.0 g | 0.13 / 0.39 mm | 0.07 / 0.24 mm |
| Changed, U-clip 0, C-clips' lift cut to 0.05 mm | 408 g | 15.5 g | 0.18 mm | 0.05 mm |
| Changed, U-clip 0.6, C-clips' lift cut to 0.05 mm | 401 g | 15.7 g | 0.19 mm | 0.05 mm |
| #193 with any U-clip (C-clips bolted) | 385–413 g | 15.1–17.6 g | 0.10–0.18 mm | 0 |

- **The tap itself does not change.** In all 18 runs the peak at the outlet is 372–413 g and the RMS 14.4–17.6 g.
  The collar's fit and the solenoid's mount don't set it.
- **The tube's bounce does.** It needs both of the changed doser's new plays: the collar's gap and the C-clips' lift.
  With the gap, the collar and solenoid (about 50 g) rattle on the tube, and the tube jumps up under its C-clips'
  barbs. The outlet then moves about 2.6 times as far per tap (0.31 mm against 0.12 mm), mostly up and down.
  #193 with a gappy collar doesn't bounce, because its C-clips are bolted.
- **The U-clip's 0.3 and 0.6 mm versions are not a reliable fix.** They still leave a 0.10–0.15 mm gap, and the tube
  bounced 0.03–0.24 mm with them. A collar with no gap (as #193's clamp screw makes it) lifts 0.03–0.04 mm. Cutting
  the C-clips' lift to 0.05 mm caps the bounce at 0.05 mm whatever the collar does.
- **Other differences.** The collar swings through 2.0° on the tube (0.06° clamped, in #193), inside its
  1.5°-each-way stop. The solenoid shifts 0.07–0.09 mm on its pegs. The plate slides 0.1–0.3 mm along its hinge in
  both dosers.
- **What it means for dosing.** The dose is closed-loop on the balance (`DOSE_TOLERANCE_G` 5 mg). A bouncing tube is
  likely to change how much powder each burst shakes loose, or how evenly, rather than the final dose. Only powder
  on a balance can tell which.
- **Verdict: the same tap, but the tube bounces.** Fix: hold the collar snug on the tube, or cut the C-clips' lift to
  0.05 mm. On Monday, weigh 20 or so bursts with the U-clip, and again with the collar held snug, if there is time.

## 4. Worst loads

- **Servos stalled with the plate on the Base** (commanded 10° below level, so the slab lands at its −1° rest and
  both servos push at 1.0 N·m). Each 14T's teeth carry 110–112 N, with 40–41 N separating, in both dosers.
  - #193: the plate's holes slide 1.16 mm across the M5 bolts, their whole clearance, with 237 N on the bolts. The
    outlet moves 1.35 mm.
  - Changed: the pins slide 0.20 mm in their seats. The caps hold them down with 76 N in all, 38 N a cap. The
    arm-doser README has the barb carry 1.6–2 times the pin's force, because the cap's block bears on the tower
    behind it: 61–76 N here. That is past the 52–57 N at which CalculiX breaks the prong in bending
    ([`../fea/RESULTS.md`](../fea/RESULTS.md)), though short of the barb's 165 N in shear. (An earlier draft of this
    file read the README's 64–80 N as what the barb holds. It is what the barb carries at 40 N of lift.)
    The servo cases rock 0.19° onto their hooks, with 30 N on a hook, which shears at about 180 N. (The README's 22 N leaves out the separating
    force's moment about the tabs.) The outlet moves 0.62 mm. All of it comes back when the servos stop pushing.
- **Servos stalled against a jammed outlet at 15°.** The same forces. The outlet moves 0.11 mm (#193) and 0.004 mm
  (changed). The changed doser's hook carries 13 N.
- **A tap at full tilt (45°).** #193: 381 g, the outlet moves 0.12 mm. Changed: 386 g, 0.33 mm, the tube lifts
  0.19 mm, 7.8 N on the C-clips' barbs. With the U-clip's 0.6 mm version: 0.13 mm and 0.07 mm.
- **The coil's force doubled (6 N) at 45°.** #193: 559 g, 0.14 mm. Changed: 572 g, 0.46 mm. The tube reaches the
  barbs (0.26 mm) with 13 N on them; each C-clip's hooks hold 345 N.
- **Stepper jam** (above): about 10 N on the C-clips' barbs, or the motor lifted 0.45 mm into its clip.
- **Verdict: nothing unseats.** Every play is reached and none is passed by more than 0.01 mm, the model's stop
  compliance. The hinge caps have the least margin: 38 N against 64–80 N.

## 5. The stand

**What ran.** The Base as a free body on three wooden legs, each taken as a 9.5 × 60 mm board (E = 10 GPa,
assumed). The feet are held where they stand: a 2 N push is well under what their friction holds. Bolted, each leg's
joint at its bracket is clamped and only the leg bends. Pinned, each 7 mm hole has 0.1 mm radial play on its pin, so
a leg can cock ±0.37° across its pins and ±0.14° along them before a pin bears. The doser swept 0→30→0° at 30°/s,
moved to 15° and tapped twice, then took a 2 N push on the Base along x and then y, 0.3 s each.

- **Bolted.** The outlet moves at most 0.024 mm and comes back to within 0.001 mm, with either doser on it.
- **Pinned: how far it can go.** Inside the play nothing holds the Base. From the joints' geometry it can shift and
  turn (up to 0.27°) until a pin bears. That lets the outlet sit anywhere within ±1.51 mm across the doser and
  ±0.58 mm along it: 3.0 by 1.2 mm, edge to edge.
- **Pinned, frictionless pins** (the worst case). The sweep moved the outlet up to 0.76 mm, the move to 15° and the
  taps up to 0.56 mm, and the pushes 3.0 mm, from one edge of the play to the other, where it stayed. At half the
  step the same runs gave 0.43, 0.50 and 1.9 mm. Inside the play the path is chaotic; only its bounds are firm.
- **Pinned, with friction at the pins** (0.01 N·m a joint, estimated). The sweep moved the outlet about 0.6 mm and
  left it 0.4–0.6 mm from where it started. The move and taps moved it another 0.2 mm. The pushes moved it up to
  1.6–1.7 mm and left it 0.4–0.8 mm away. (Each range spans the run and its half-step repeat.)
- **Verdict: worse,** for the outlet's place over the balance, not for the dose, which is weighed. It matters only if
  the outlet must hit something smaller than a few mm. Fix: make one side leg's two joints tight (bolts, or pins
  with no play). The reach drops to ±0.01 mm across and ±0.23 mm along. Two tight legs take it to zero. Not the
  back leg: made tight on its own, it still leaves ±1.35 mm across.

## What is modelled

- **Bodies.** The plate group as one rigid body: plate, gears, collar base, hardware or motor clip. On it, on their
  own joints: the stepper (180 g) and its rotor; the auger with 15 g of powder (71 g); the two C-clips; the collar
  (8.9 g); the solenoid body (35.5 g); the plunger (6 g). Both servo cases (55 g each) and their pinions. For the
  stand, the Base (0.20 kg) and three legs.
- **Masses** of printed parts from the Bambu slices ([`slicing.json`](../../arm-doser/slicing.json)), supports
  off; steel at ISO sizes. Centres of mass and positions from [`checks.json`](../../arm-doser/checks.json) and
  [`arm_doser.py`](../../arm-doser/arm_doser.py), in its level frame.
- **Plays are joints, not contact.** Sub-millimetre gaps between printed parts would need contact resolving 0.01 mm.
  Instead, each play is a joint or tendon with stops at its ends (0.2 ms time constant), and each compliance is a
  spring. The plays are the CAD values:

  | Joint | #193 | Changed |
  |---|---|---|
  | Hinge, across | round: the hole up to 0.6 mm off the M5 bolt (shank 4.9 mm in 5.3 and 5.7 mm holes) | ±0.10 mm along y; −0.12 to +0.20 mm up to the cap |
  | Hinge, along its axis | 0.60 mm | 0.90 mm |
  | Servo case | screwed | a tab lifts 0.15 mm to its hook (0.19°) |
  | Stepper | screwed | ±0.15 mm across its slot, 0–0.45 mm up, 0.70 mm back |
  | C-clips | bolted | the tube lifts 0–0.25 mm to the barbs |
  | Collar on the tube | clamped | 0.20 mm radial gap (0.15 and 0.10 mm for the 0.3 and 0.6 mm U-clips) |
  | Solenoid | 2 × M3 screws | ±0.03 mm on its pegs, ±0.10 mm along under the strap |
  | Stand legs | bolted | 0.1 mm radial play a pin |

- **Gear meshes** are tendons along the line of action, with backlash. The backlash grows with the centre distance,
  so the separating force (tan 20°) lands on the hinge pin or the motor.
- **The collar** meets the tube through one spring (1e6 N/m), clamped or clipped, with a dead band for a clip's gap.
  Its damping acts only while they touch.
- **The plunger's tip** is the one real contact: a sphere on the tube.
- **Drives** as in the firmware: servo commands at 50 Hz, the stepper's 4 rev/s² ramp, taps of 60 ms on and 150 ms
  off.

## What is assumed

- Coil force 3 N over the 3.5 mm stroke. Plunger 6 g, solenoid body 35.5 g (of the tapper's 50.4 g).
- Backlash 0.10 mm in the servo meshes and 0.08 mm in the stepper's.
- Servo: 1.0 N·m stall (from the README's 40 N separating force), 6.2 rad/s with no load, 19 N·m/rad gain, ±0.25°
  deadband, 1e-3 kg·m² reflected rotor, 0.03 N·m gear friction.
- Stepper: 0.10 N·m holding torque. Auger load 0.02 N·m. Powder 15 g.
- Stiffness: each C-clip's grip 2e5 N/m; the collar on the tube 1e6 N/m with damping ratio 0.2; the plunger on the
  tube about 1e7 N/m with damping ratio 0.25. The tap's g values depend on the last one. Compare the two dosers, not
  the g.
- Friction: 3 N for the hinge pins to slide, 0.5 N for the motor in its slot.
- Dosing range 0–30°, full tilt 45°.
- Stand: legs as 9.5 × 60 mm boards of E = 10 GPa, Base 0.20 kg, feet that don't slide, 0.01 N·m of pin friction
  in the "with friction" runs.

## What only a printed doser can show

- **The real plays.** Each one here is the CAD value. Printing moves most of them by about ±0.1 mm.
- **Powder.** How much a tap or a turn releases, and whether the tube's bounce changes the mg per burst.
- **The collar on the turning tube.** Whether each U-clip version lets the tube turn freely under 0.1 N·m.
- **The snaps' real holding force,** and whether the PETG caps creep under repeated stalls.
- **The motor's clip.** Whether it keeps the motor centred in its slot.
- **The stand's real friction,** and whether taps walk it over a session.
- **Vibration into the balance** through the stand and the bench, and its settling time (`DOSE_SETTLE_MS` 1.5 s).

## Timestep check

Tilt, stepper and stall runs use a 5e-5 s step; taps and the stand, 1e-5 s. MuJoCo's solver gets up to 500
iterations a step. A run that MuJoCo had to reset would be listed under `unstable_runs` in `results.json`; none was.
These runs were repeated at half the step (first number: the step used above; second: half of it):

- Calibration: 2.3912° → 2.3905° (#193), 1.0181° → 1.0181° (changed).
- Staircases, snap and 30°/s: each settled angle moves by at most 0.0045°; hysteresis 0.000–0.0005° either way.
- Sweep at 30°/s: the up/down gap 1.664° → 1.602° (#193) and 1.612° → 1.611° (changed).
- Snap 0→15°: overshoot 0.918° → 0.921° and 1.144° → 1.141°; settled in 0.186 → 0.1825 s and 0.167 → 0.1675 s;
  ring-out 0.3999 → 0.4013 mm and 0.6505 → 0.6487 mm.
- Stall on the Base: tooth force 112.0 → 111.1 N and 109.9 → 109.9 N; caps 76.0 → 76.0 N; outlet 1.351 → 1.350 mm
  and 0.615 → 0.616 mm.
- Stepper at 60 rpm: the auger's lag 0.104° → 0.104° and 0.246° → 0.246°; centre distance +0.151 → +0.151 mm.
- Stepper jam: 10.02 → 10.01 N; the auger's lift 0.253 → 0.253 mm.
- Taps: #193 400 → 405 g, 0.119 → 0.117 mm; changed 408 → 392 g, 0.315 → 0.300 mm, lift 0.178 → 0.177 mm.
- Stand, bolted: the same to 0.0001 mm.

Three things do not converge, and the text above gives them as ranges or doesn't lean on them:

- **The pinned stand's path.** With nothing holding the Base inside the play, its path is chaotic. Without pin
  friction, the pushes moved the outlet 3.0 mm at one step and 1.9 mm at half of it; with friction, 1.56 and
  1.71 mm. Its reach (±1.51 mm) is set by the geometry.
- **Where the plate ends up along its hinge after a snap move.** Up and down land 0.11 and 0.17 mm apart at one
  step and 0.07 and 0.04 mm at half of it. At 30°/s it is under 0.01 mm at both.
- **#193's hinge in sweeps.** The plate's round hole on the bolt chatters: tooth-force spikes reach 162 N at 60°/s,
  and at 30°/s they go from 34 N to 73 N at half the step. #193's 30°/s up/down gap moves by 0.06° with it.
  The changed doser's seat doesn't chatter.

## How #193 was modelled

#193's own parts are in Onshape, which this work didn't use. So #193 is the changed model with each change undone:
the same geometry; #193's plate mass from its slice (71.8 g with the collar base); steel hardware at ISO masses
(13.7 g on the plate, 1.85 g on the collar, 1.0 g on the solenoid); and #193's joints (round M5 hinge holes, screwed
servo tabs, a screwed motor, bolted C-clips, a clamped collar, a screwed solenoid, bolted legs).

One note on the hinge. The README says #193's radial play goes "from up to 0.7 mm to 0.2 mm across". Those are
different measures. #193's hole can sit up to 0.6 mm (0.5–0.7 mm, by shank tolerance) off the bolt in any direction,
so it travels up to 1.2 mm across. The changed seat allows 0.2 mm along y and 0.32 mm up to the cap.

## Running it

```
python doser_sim.py            # every case, both dosers, the timestep check: 6–8 minutes on 2 cores
python doser_sim.py --quick    # shorter runs, to check everything works; writes results-quick.json
python doser_sim.py --figures  # only redraw doser_sim.png from results.json
```

MuJoCo 4.2.0, Python 3.14, numpy and matplotlib.
