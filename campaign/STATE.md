# Lab campaign: print a doser part, take it off with the arm, print the next one (issue 133)

Goal (Sterling, [issue 133](https://github.com/vertical-cloud-lab/robot-arms/issues/133)): print the powder
doser's 14T servo pinion on the A1 mini on the robot table (*Thumbelina*), take it off with the PiPER, print
a second one, take that off too. Done when two good parts are off and the plate is empty again.
`legs=2 motion=remote effort=high`. For this campaign the `arm-by-eye` skill's steps replace the simulation
and video in `docs/lab-campaign.md`. One short motion comment per removal, tagging Sterling, with both
stream links; his 👍 there means he's watching. Branch `claude/issue-133-20261231-1703`.

## Leg 1 (2026-12-31, from 17:03 UTC)

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/53003497420). Progress comment:
[133#issuecomment-8260394187](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8260394187).
Frames: `campaign/pinion/round1/`.

### Round 1: done (pinion off, prime line left)

- **Print.** Bambu Studio 02.09.02.65 on the runner (Xvfb), logged in with password + `bambu-totp`, no
  e-mailed code. Printer read on the Device page and over LAN (`campaign/tools/a1_status.py`,
  `a1_camera.py` through an SSH `-L` via mpzy). Nozzle 0.4 mm stainless. AMS lite: A1 blue PLA, A2 empty,
  A3 black PLA, A4 PETG. The file (powder-doser `79c8f32`, `servo_pinion_A1mini_PLA.gcode.3mf`) was sent
  as sliced, filament mapped to **A1 blue PLA**, timelapse off, ABL and flow calibration on. Frame posted
  17:12:52, no replies, sent **17:15:21**, `FINISH` **17:33:34** (18 min 13 s).
- **Cooling** to 30 °C: 17:56:29 (22 min 55 s). The bed stays where it was before the print (front
  camera). The printer camera rides on the gantry, so its view moves with the last print's height.
- **Removal** (motion comment [8261004373](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8261004373),
  👍 17:31:37): `jog.py --go` on mpzy, log `~/print_removal/jog_run_20261231a.log`, trace
  `trace_jog_20261231a.json`, `~/arm_power_runs/` for the relay. READY 17:47:16; `gone clip1`, `gone clip2`,
  `plateat -8.2`, `joint 6 62` (J6 to +10), `pto 62 60 150`, down to tips 55 mm, `prel 0 10 0` ×6 to Y 120
  (higher up the wrist meets the toolhead keep-out), down, one more to Y 127, `target both`, `touch 10 1.0`
  then `touch 6 1.0`: contact at −8.55 commanded. `plateat -9`, `sweep 0 -80` (17:57:38): the pinion let go
  and slid to the front edge. Up 30, look, down, `sweep 0 -60` (17:59:26): off the edge, onto the table in
  front of the printer's base by the ArUco tags, clear of the bed. Parked 18:06:53, relay off 18:07:00,
  `can0` down.
- **The prime line** (the start G-code's "extrude cali test", X 68–113 at Y −2.5, plus the flow
  calibration's line at Y −4) stays flat on the front edge. Two lanes (TCP X 69 and 80): `touch` with 1 mm
  steps hit the printer-base keep-out (floor ≈ −10 mm from the model; refused at −9.06 commanded) with no
  contact, and a sweep at −8.76 passed over it. Sterling (18:09) asked for it to come off with the arm
  before round 2: housing as a tool first, a printed scraper if that fails, limits unchanged.
- **Gripper oddity:** `grip 35.4 1.0` at READY stopped at 42.8 with a squeeze (−2.4 N m); on 30 Dec the
  same command reached 35.4 with no squeeze. Nothing visible between the sleeves. Opened to 44.8.

### The prime line (Sterling, 18:09: off with the arm before round 2; keep-outs and limits unchanged)

- **Sleeves** (motion comment [8261898686](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8261898686),
  👍 19:15:00; log `jog_run_20261231b.log`, trace `trace_jog_20261231b.json`): `touch 10 0.5` at plate (68, 21) found
  no plate down to −9.04 mm commanded (−7.96 measured), then the base keep-out refused the next step. A sweep at
  −8.1 left the line.
- **The housing as a tool** (same run, 19:26–19:44): picked up as on 30 Dec (`open 96.3`, `target housing`,
  `to 221 13.6 109.6 -49`, `rel` down to z 17.4, grips 71 → 60.7 → squeeze at 60.3, then `grip 57.0 1.5` held at
  60.2, −1.05 N m, about 1.4 mm wider and softer than on 30 Dec). Its lowest corner touched the plate 6 mm behind the
  line at −9.18 commanded. Two −Y strokes across the line (−9.0, −9.6) and one along it from X 64 (−9.9, no contact)
  left the line untouched on the printer camera. The same keep-out floor applies to a held part, so the housing gives
  reach, not depth. The housing went back to its spot (let go 3.5 mm over the table, pitch within 0.4° of pickup).
  Parked 19:45:21, relay off, `can0` down.
- **A printed scraper** (`campaign/pinion/scraper/`, README there): a grip block (26 mm between the jaws), a stem,
  and a 2 mm blade at 45° whose edge is 33 mm below the block. It's sliced with the CLI from the pinion's own
  settings, 2 walls, 10 % infill, its edge prime line moved off the plate, and packed G-code-only so Studio sends
  it as is. Sent 19:55:14 in A1 blue PLA, flow calibration off. FINISH 20:26:00 (30 min 46 s), bed at 30 °C
  20:49:41 (23 min 41 s). It stands at plate X 55–85, Y 38–73, blade toward −Y.
- **Its motion comment** [8264074620](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8264074620)
  (posted 19:56:37). Sterling (19:44, 19:57) asked for the blade's reach to be worked out by hand first, and it was
  edited in at 20:06. The plan, rehearsed on the simulated arm:
  - pick it up at J6 +23 (jaws along plate Y) and pitch −73 (J5's limit at that reach), TCP 53 mm over the plate;
  - measure the blade by touch on bare plate and on camera;
  - lowest TCP = touched height − 1 mm; −Y strokes in lanes X 65–95 and 85–115, to Y −8 at most, then straight up;
  - put it away on the table at about plate (61, −112), let go 25 mm up.

### Round 2 file

`campaign/pinion/round2/servo_pinion_A1mini_PLA_noprime.gcode.3mf`: the same G-code with the "extrude cali test"
line replaced by the same extrusion at the purge position (X −13.5, Z 10) and a wipe; MD5 updated. Send it with
**flow dynamics calibration off** so the Y −4 line isn't drawn either.

## Leg 2 (2026-12-31, from 21:35 UTC)

Branch `claude/issue-133-20261231-2135`. Progress comment
[133#issuecomment-8265978366](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8265978366).
Frames: `campaign/pinion/leg2/`.

- **Scraper pickup** (👍 22:19:57 on the leg-1 comment; log `jog_run_20261231c2.log`; the first start,
  `…c.log`, was refused with the heartbeat 2.1 s old): three misses. The sleeves closed too high, because the
  plate model is 8.2 mm above the real plate and the tilted sleeves overlapped the block only at one corner.
  10 mm lower, a sleeve caught the block and **the scraper tipped over** (22:39:37). Asked
  ([8267199774](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8267199774)), parked 22:53.
- **Scraper swept off** (👍 23:10:42; `jog_run_20261231d.log`): the first descent landed on the lying scraper
  (J2 at its 1.9 A ceiling), so up, +20 mm Y, down to the plate by touch, three `sweep 0 -40` strokes
  (23:20–23:22). It's on the table in front of the base. Parked 23:24:44.
- **Sterling (23:13):** (a) print round 2 with the old line on the front edge (it doesn't count against the
  empty-plate check; anything else does); then (b) a tube-grip scraper if there's time.
- **Round 2 print:** fresh frame 23:25:41, no replies in 90 s, sent **23:28:27** (A1 blue PLA, timelapse off,
  ABL on, flow calibration off), `FINISH` **23:45:12** (16 min 45 s). Good part. The old line still looks the
  same on the printer camera. Bed under 30 °C about 00:07 (28.1 °C at 00:12:41).
- **(b)** designed, not printed: `campaign/pinion/scraper2/` (README there has the steps before printing).
- **Removal of pinion 2:** motion comment
  [8268324821](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8268324821), posted 23:47:38.
  ROUND2_REMOVAL
## Hardware as left (21:35 UTC)

- **Arm:** parked at 19:45:21 (J1–J6 −3.95, −2.00, 2.17, −0.52, 23.62, −52.37), relay off, `can0` down. Checked
  at 21:31: no `jog.py` or `arm_power.py` running. Gripper left closed to 46.7. Its readings are wider than on
  30 Dec (it closed on nothing at 42.8 with a squeeze at 17:47; it held the housing at 60.2), so a person could
  check the sleeves.
- **A1 mini:** idle, FINISH (the scraper), bed cool. On the plate: **the scraper** (blue, standing, block centre
  at plate X 70, Y 60, blade edge toward −Y at Y 38–41) and **the old prime line** at the front edge (X 68–113,
  Y −2.5). AMS lite: A1 blue PLA (used for both prints), A2 empty, A3 black PLA, A4 PETG. Nozzle 0.4 mm.
- **Table:** round 1's pinion lies in front of the printer's base by the ArUco tags. The housing stands on its
  30 Dec spot (jog.py's default `housing_pose_from_camera()`), and the two clips are beside it.
- **Streams:** front `ixy97CtbWyM`, back `HFjC-zw2erU`, hold files last touched 20:45. They roll over by about 21:50
  UTC unless touched again, so leg 2 should check the links first.
- **mpzy:** no script changes; new logs `jog_run_20261231{a,b}.log` and traces.

## Next (leg 2)

1. Read the thread first: anything after 21:30 UTC, and the 👍 on
   [8264074620](https://github.com/vertical-cloud-lab/robot-arms/issues/133#issuecomment-8264074620). If it's stale,
   post a fresh motion comment with the same numbers.
2. **Scraper**, with 👍. Its plan is in that comment and was rehearsed on the simulated arm:
   - `gone clip1`, `gone clip2`, `open 96`, `joint 6 75` (J6 +23), `pto 70 60 120`, `pitch -5` and `pitch -2`
     (to −73);
   - `prel` down to TCP about 53 mm over the plate (tips about 37); close in stages to about 61 (gap 26); lift and
     measure the blade;
   - `prel` to TCP plate (80, 23.5) for lane 1, touch the blade on bare plate (0.5 mm steps), then `sweep 0 -9` and
     up 10 mm; lane 2 at TCP X 100;
   - put it on the table at about plate (61, −112), letting go at TCP z 80 or higher (the base keep-out stops the
     sleeves lower).
3. **If the line comes off:** round 2 with `campaign/pinion/round2/servo_pinion_A1mini_PLA_noprime.gcode.3mf`, flow
   calibration off, A1 blue PLA. Use round 1's removal (J6 +10, touch, `plateat`, −Y sweeps), and check where it
   lands. If the scraper misses too, ask Sterling whether to print round 2 anyway, since its own line is moved off
   the plate.
4. At the end: park and check it, then STATE, the skill, HISTORY, PR (this branch), `stop` or `continue`.
