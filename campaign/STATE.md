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

### Round 2: not started

File ready: `campaign/pinion/round2/servo_pinion_A1mini_PLA_noprime.gcode.3mf`, the same G-code with the
"extrude cali test" line replaced by the same extrusion at the purge position (X −13.5, Z 10) and a wipe;
MD5 updated. Send it with **flow dynamics calibration off** so the Y −4 line isn't drawn either.

## Hardware as left

(Filled in at the end of the leg.)

## Next

(Filled in at the end of the leg.)
