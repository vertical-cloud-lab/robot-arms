# Lab campaign: print the round-handled scraper and scrape the old prime line off (PR 136)

Goal (Sterling, [PR 136](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8273175701)):
print `campaign/pinion/scraper2/` on the A1 mini (*Thumbelina*), pick it up with the PiPER, and take the old
prime line off the plate's front edge with it. Done when the line is off, the scraper is on the table clear of
the bed, and the plate is empty. `legs=2 motion=remote effort=high`; the `arm-by-eye` skill's steps replace the
simulation and video. One motion comment for pick up, scrape and put away, tagging Sterling, with both stream
links; his 👍 there means he's watching. Branch `claude/bar-scraper-campaign`. The previous campaign's state
(issue 133, the two pinions) is in this file's history at commit 64ce825.

## Leg 1 (2027-01-01, from 04:36 UTC)

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/53075281582). Progress comment:
[136#issuecomment-8273175701](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8273175701).
Frames: `campaign/pinion/scraper2/frames/`.

- **Hardware at 04:38.** A1 mini idle (`FINISH`, bed 21.8 °C, no HMS), nozzle 0.4 mm stainless (LAN report),
  AMS lite A1 blue PLA, A2 empty, A3 black PLA, A4 PETG. mpzy free, `can0` down, no arm script. The arm scripts
  on mpzy match the branch (`~/arm_power.py` differs only in CRLF line endings). Hold files touched on mpzy and
  eufi. Streams: front `_gLiDhQX3hg`, back `citet_JCFGk` (both since 21:51 UTC on 31 Dec; the IDs in the last
  STATE were from before that rollover).
- **The old line's left end sticks up** (front camera zoom and printer camera, 04:39): a blue strand about
  10–20 mm long rises from the front edge at about plate X 70–80, leaning toward +X. The start G-code moves the
  nozzle along the front edge at Z 5 (from (90, 0) to (−1, 10), then to (90, −4)) and touches down 10 times at
  X 90–99, Y −4, so the strand is in the hot nozzle's way. Asked Sterling at 04:42
  ([8273254406](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8273254406)) to choose:
  A, sleeves knock it down first (needs a 👍); B, print with the approach rerouted behind it at Z 15; C, by hand.
- **Gripper by camera:** sleeves look seated at stream resolution; too coarse for a 1 mm shift. First step after a
  👍: `open 44.8`, then `grip 35.4 1.0` on nothing at READY (30 Dec: 35.4; 31 Dec: 42.8). The rib needs a gap of
  2.2 mm, a reading of about 37.2 (gap = reading − 35.0), so a gripper that stops at 42.8 won't hold the bar.
- **Sliced** (`campaign/pinion/scraper2/slice/`, README there): `bar_scraper_noprime.gcode.3mf`, 59 min, 23.4 g,
  3 walls, 15 % infill, no brim, tips' centre at slicer plate (90, 62), part at X 53–122, Y 45–88. Option B's file
  is `bar_scraper_noprime_approachB.gcode.3mf`. Send with flow dynamics calibration off, timelapse off.
- **Studio** 02.09.02.65 AppImage on the runner (Xvfb `:99`, openbox), logged in with password + `bambu-totp`,
  no e-mailed code. Device page reads Thumbelina.
- **Sterling chose A** (05:49, [8274279660](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8274279660)).
  Sterling's local Claude Code session adds the 👍s from his account and watches the streams, at his request.
- **Motion 1** ([8274302898](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8274302898),
  👍 05:52:46; `jog_run_20270101a.log`, `trace_jog_20270101a.json`). READY 05:53:26. `grip 35.4 1.0` on nothing stopped
  at **38.4**, squeezing. Then `gone clip1/2`, `plateat -8.2`, `target both`, `joint 6 62`, `pto 47 45 150`, `pto 47 45 75`
  (pitch −71.7), and down in 10 mm `prel` steps. Four `sweep 0 -40` strokes across the front edge: lowest corner at about
  X 75, 90 (twice) and 100, at −5.8, −5.3, −6.8 and −6.8 mm from the model. `touch` found the plate at −8.19 commanded in the
  X 90 lane, 29 mm behind the edge, and no plate down to −8.45 in the X 100 lane. The strand didn't move: it stands lower
  than the sleeves reach at the keep-out floor (under about 3–5 mm), not the 10–20 mm I'd guessed from the pictures.
  Moves of more than 10 mm near the plate are refused (a diagonal `prel 8 10 0` is 12.8 mm). Parked 06:13:58, relay off
  06:14:05, `can0` down.
- **Print:** frame 06:14:53, no replies, frame again 06:16:44, **sent 06:17:10**:
  `bar_scraper_noprime_approachB.gcode.3mf`, A1 blue PLA, timelapse off, ABL on, flow calibration off. The nozzle-wipe
  stage (14) ran 06:20:33–06:21:05 with no HMS, and the first layer started at 06:22.
- **Printed:** finished 07:10:41 and stands upright, clean. Motion 2
  ([8275524925](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8275524925), 👍 07:06:47;
  `jog_run_20270101b.log`, `trace_jog_20270101b.json`), arm on 07:12:06, bed 34.7 °C at the grip.
- **Pick-up:** the first close (07:35) met nothing (38.7). The printer camera looks toward −X and −Y, so it misjudged
  Y, and I'd read the skill's "25 mm" note the wrong way round. Sterling's stream tips (07:30, 07:43) and the front
  camera put it right. **Gripped 07:47:58** at jog plate (≈44, 38), reading 43.4, squeezing. The scraper slid
  into line, so it was already loose. Slicer (90, 62) → jog (44, 38).
- **Scrape:** `touch` met the plate 12.6–13.7 mm over the commanded low tip. Strokes of 30, 20 and 12 mm toward −Y
  left the strand, because at pitch −67.5° the foot was tilted about 3.7 mm across its length. After `pitch -4`
  (−71.5°, flat to 0.4 mm by the design axes), a touch, a 1.5 mm press and `sweep 0 -32` at 08:06 **took the strand
  off**. The front camera shows a clean edge from 08:07:17
  (`frames/front_edge_before_after.jpg`). I couldn't find the strand at stream resolution: it's off the plate,
  and neither camera shows it on the base.
- **Put away:** carried to arm (131.7, −87.1), between the screen and the arm's base. The keep-outs refused several
  routes nearer the printer (J1 −55 limit, J5 limit, screen 25 mm, base 10 mm). Lowered to about 5 mm, `open 60`
  at 08:18:57, `rel 0 0 30`: **standing on its foot** (frame 08:19:51).
- **Then `ready` (#129, 08:19:59–08:20:18) knocked it over.** The open sleeves (gap 24.2 mm) were still level with
  the Ø25 bar, which sits 17 mm above the grip. READY's first ~20 mm went +X and up (`sim/ready_replay_output.txt`).
  Sterling added a 👎 at 08:20:49 and the arm halted at READY, motors on. Per Sterling it's on the table next to
  the auger and housing. His 08:21 comment asked for the log facts and a park-only plan; both are in motion 3
  ([8276930428](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8276930428)), with the path
  checked in pr_kin (`sim/park_sim.py`: at least 73 mm from the table and 96 mm from the base).
- **Leg 1 ended at 09:41 with the arm NOT parked.** I asked for the 👍 on motion 3 at 08:25 and again at 09:13
  ([8277700103](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8277700103)); none came. As
  left: `jog.py` (`jog_run_20270101b.log`) still running on mpzy, halted at READY, J [3.91, 20.01, −20.09, 0, 5.07,
  −51.99], **motors on, relay on, `can0` up**, gripper open at 59.2. The watcher ends with this run, so the heartbeat
  stops, but the arm was already halted. A1 mini idle, plate empty.

## Park (2027-01-01, from 19:30 UTC; campaign `legs=1`, a new request)

[Run](https://github.com/vertical-cloud-lab/robot-arms/actions/runs/53187386658). Request:
[8288995571](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8288995571), park and power off only.
Progress comment: [8289125331](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8289125331).

- **As found, 19:31–19:32.** `jog.py` still running on mpzy, halted since the 👎. A `131 status` was refused
  ("needs 'release'") but wrote fresh joints: [3.91, 20.01, −20.09, 0, 5.07, −51.99], the same as at 08:21. `can0` up,
  motors holding (J5 −1.7 A). Both cameras showed the arm at READY and nobody in the cell
  (`frames/20270101T193213Z_before_park_composite.jpg`). The blurred patch at the back camera's top left is there at
  night too. Hold files touched on mpzy and eufi.
- **Motion 4** ([8289167002](https://github.com/vertical-cloud-lab/robot-arms/pull/136#issuecomment-8289167002), park
  only, reusing motion 3's check), posted 19:32:48, 👍 sgbaird 19:33:07. Watcher on it from 19:33:15, heartbeat `ok`
  (0.3 s old). `132 release` at 19:33:36, then `133 park`: down to home in 4.0 s, landed in 1.2 s, J5 lowered to 23.57,
  motors disabled, J2/J3 firmware limits back to 0. **Parked 19:34:00** at [3.91, −2.02, 2.18, −0.45, 23.79, −52.30].
  **Relay off 19:34:27**, arm silent 1.5 s later, **`can0` down**. Watcher stopped 19:34:39, nothing latched.
  Frame: `frames/20270101T193440Z_parked_composite.jpg`.
- **Trials database** refreshed: motion 2 and the park are session `s-20270101T071154Z` (relay on 12.4 h).
- **Hardware as left:** arm parked and off, relay off, `can0` down, no arm script on mpzy. A1 mini idle, plate empty.
  The scraper lies on the table where `ready` knocked it over.

## Next

1. **Campaign 136 is done.** The line is off, the plate is empty, the scraper is on the table clear of the bed, and the
   arm is parked and off. Nothing is waiting.
2. For the next job with the scraper: after letting go of a standing part, get the sleeves clear of its top by the
   model before `ready` (in the skill).
