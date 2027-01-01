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
