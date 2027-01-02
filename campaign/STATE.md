# Lab campaign: servo pinions in batches, unattended, through Saturday 2 January 2027

Goal (Sterling): print the powder doser's 14T servo pinion several to a plate on the A1 mini (*Thumbelina*), sweep
each plate clear with the PiPER, and repeat with no 👍 per motion. 50 are needed for 25 dosers; 2 are done, so up to
48 more. `legs=5 motion=unattended effort=high`. Leg 1 ran on PR 138 (branch `claude/gear-campaign`); from leg 2 the campaign runs
on [issue 139](https://github.com/vertical-cloud-lab/robot-arms/issues/139), branch `claude/issue-139-20270102-0901` (PR 138 couldn't start leg 2). The previous campaign's state
(PR 136, the scraper) is in this file's history at commit b01da14.

**Cutoffs:** last print sent by 04:00 UTC on 3 January (9 pm Saturday MST). Arm parked and off by 06:00 UTC (11 pm),
then `stop`. Nothing runs on Sunday.

## Tally

| Plate | Gears | Sent | Finished | Swept off | Good | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 4 (one row, Y 70) | 03:12:50 | 04:01:34 | 05:08:49 | 4 | Bed 30 °C at 04:29. Sweeps 04:30–05:08: 18 `sweep` commands, 3 of them held on a current ceiling, learning the lanes (below). A purge blob at the front-left corner went with gear 1. Parked 05:12:34. |
| 2 | 8 (rows at Y 72 and 32) | 05:19:22 | 06:50:54 | front row 07:20–07:32, back row 09:12–10:07 (leg 2) | 8 | First layers all down at 05:28; checked every ≤15 min; all 8 whole (1 h 31 min 32 s). Bed 30 °C at 07:19. Front row off (X 148, 108, 68, 28). Parked 07:38:46. Leg 2 swept the back row: 30 strokes, 11 of them held, see below. One stopped just past the plate's front-right corner, by the screen. |
| 3 | 8 (rows at Y 72 and 32) | 10:18:23 | 11:50:14 | 12:17–13:33 (leg 2), last one 14:06:44 (leg 3) | 8 | Sent from leg 2, fresh frame 10:16:08, no replies in the 90 s. All 8 whole (1 h 31 min 51 s). Bed 29.9 °C at 12:17. 36 strokes, 4 held. The back X 68 gear stayed stuck through 5 lanes and 2 `touch` probes; leg 3 freed it with a +X `push` (below). |
| 4 | 8 (rows at Y 72 and 32) | 14:19:09 | 15:50:42 | 2 off, 16:10–17:08 (leg 3); **6 still on the plate** | 8 | Sent from leg 3, fresh frames 14:17:05 and 14:19:00, no replies in the 90 s. All 8 whole (1 h 31 min). Bed 29.8 °C at 16:18. Front X 148 and the moved front X 108 are off. Front X 68 and back X 148 each failed 5 tries, and **the PEI sheet slid about 5 mm toward the front** during back X 148's strokes (below). |

### Plate 1's sweeps (04:30–05:08, `jog_run_20270102a`)

Setup from READY: `gone clip1`, `gone clip2`, `plateat -8.2`, `target both`, `joint 6 62`, `pto X 60 150`, `pto X 60 75`,
then `pitch` up to −60°. Low about −2.5 to −3.5 from the model (the plate touched at −8.2), so the sleeves' bottom
clears the plate by a few mm. Lanes are TCP X; each stroke ran −Y from behind the gear.

| Gear (slicer X) | Main lanes (TCP X) | Result |
| --- | --- | --- |
| 3 (105) | 44, then 56 | off the front edge |
| 4 (135) | 74, then 98 | off |
| 2 (75), 1 (45) | 24 twice: gear 2 slid sideways into gear 1, J4 held at 0.8 and 1.0 A, J5 at 1.2 A | pair jammed; neither off |
| 1 | −7.5 | moved apart |
| 2 | 15, then 19.4 to TCP Y −35.7 | off |
| 1 | −20.5, then −36.3 to TCP Y −34 | off, with the purge blob |

The pushing point works out to about TCP + (56, 26). TCP X −36 to about 112 is reachable; lane 132 met the screen
keep-out near Y 98 in simulation. The bed moved about 2 px on the front camera over the whole run.

### Plate 2's sweeps (07:19–07:36, `jog_run_20270102b`)

Same setup, then down over each lane with the TCP at Y 20–27 (so the pushing point sat about 8 mm behind the front
row). Lanes 89 (X 148) and 49 (X 108) took their gears in one 60 mm stroke each. Lane 9 (X 68) held on J2's ceiling
(−1.8 A) 3 mm in, with the gear untouched; the same stroke sent again took it. Lane −31 (X 28) held on J2 at the
start, then on J4 (0.8 A) 18 mm in without moving the gear; lowered about 1.5 mm (low −0.4 instead of +1.0), it
went in one stroke. The back row's X 28 gear (lane −31, down at TCP Y 60): two J4/J5 holds without moving it, and
the camera showed it where it was. Far out at −X the sleeves meet the gear's top unless they are low: go to low ≈ −1
to −2 there. Parking: `ready` from over the plate was refused as too long (386 mm); `pto 47 60 150` first, then
`ready`, then `park`.

### Plate 2's back row (leg 2, 09:12–10:07, `jog_run_20270102c`)

Same setup as leg 1 (`gone clip1/2`, `plateat -8.2`, `target both`, `joint 6 62`, `pto X 60 150`, `pto X 60 75`, `pitch` up
to −60), then leg 1's lanes for the back row (TCP Y 60, lanes 89 and 9). **Both gears moved about 28 mm backward (+Y),
not forward**, each after a J4 hold at contact. Lane −31 held on J4 three times without moving the X 28 gear.
What the arm's model shows (`pr_kin.body_points`): only sleeve A reaches a 12 mm gear. Sleeve B's lowest point is
about 18 mm above A's. Sleeve A's bottom edge runs diagonally (about 40° off plate X at J6 2°) and rises about 11 mm
along its 47 mm, so it pushes with a corner and the gear slides +X along the face. Coming down too far forward
puts that slanted face on the gear's back half, and the tilt wedges it backward.

What worked, with J6 at 2° (`joint 6 -8` from leg 1's 10°), gears found on the printer camera each time:
**lane = gear X − 67, lowered with the TCP at gear Y − 11, low +0.5 to +1.5, strokes of 40–60 mm** (some with a +X
part, e.g. `sweep 10 -30`, to follow the drift). Each stroke carried the gear 20–36 mm and drifted it +5 to +20 mm
in X, then lost it. So: stroke, lift 8 mm, look, re-aim. The four back-row gears took 5, 4, 7 and 6 strokes. Lift
to low ≥ 12 before crossing over a gear; at low 7–8 the sleeves cleared gear tops by only 3 mm.

Finding gears: `campaign/tools/printer_cam_plate.py` fits a homography from the printer camera to slicer (X, Y), from the 8 gear tops in
`frames/20270102T065139Z_a1mini_p2_finished.jpg` (pixel (478,597) = (28,72), (238,890) = (148,72),
(367,595) = (28,32), (115,860) = (148,32)). Image +x is plate +Y, image +y is plate +X. It reads gears to a few mm.
The first hard case: the printer camera's view, with its parallax from a raised sleeve, put the sleeves 20 mm off.
Judge the sleeves at gear-top height, or by what the gear does.

Where they land: gears pushed off at X ≥ 140 drifted to the front-right corner. One stopped on the printer's
base in front of the plate, by the screen (the printer camera sees it at the bed's front edge). The bed travelled
over it at the start of plate 3 with no alert. Keep the exit X at 130 or less.

### Plate 3's sweeps (leg 2, 12:09–13:36, `jog_run_20270102d`)

J6 30° (`joint 6 82`) first, because the model said it would square sleeve A's face: **2 strokes missed the X 28 gear
entirely**, so back to J6 2° (`joint 6 -4.65` six times, 50 mm up; near the plate a turn is limited to 5°). Lanes that
moved each gear, all at J6 2°, the TCP lowered at gear Y − 11 to − 14:

| Gear (slicer) | Lanes tried (TCP X) | Strokes | Result |
| --- | --- | --- | --- |
| front 28 | −39 (clipped its +X side), −55, −53, −47, −48, −42, −42 | 8 + 2 at J6 30 | off 12:35:44 |
| front 68 | −3 | 2 | off 12:39:51 |
| front 108 | 37 | 1 | off 12:42:06 |
| front 148 | 78 with `sweep -15 -50` (J5 hold), then 76 | 2 | off 12:45:16, landed on the table right of the pile |
| back 28 | −42, −33, −22 missed; `touch` at −33; −52, then −50, −45, −37, −25, −22 following it | 10 | off 13:07:46 |
| back 68 | −5 and −8 (J4 holds), −14, −22, +4; `touch` at −8 | 5 | **not moved** |
| back 108 | 36 (caught its −X side, +10 X), 52, 47 | 3 | off 13:26:33 |
| back 148 | 88 missed, 78, 78 | 3 | off 13:33:19 |

So **lane ≈ gear X − 70** (−75 to −80 near X 28, where the wrist yaws more), and a stroke that catches the gear's −X
side drifts it +X, so re-aim a few mm +X after each. `touch` met something at 2.4–3.3 mm over the model
at TCP Y 45–56 from X −8 to 88, read then as the back half being 3 mm high; leg 3's touches on bare plate found −5 to −6.7
there (below), so those were probably gear tops. Strokes at low 1.3–1.8 there held on J4. The printer camera showed sleeve B (higher, −X side) as the lowest part at first;
judge sleeve A by what the gear does. `find_gears.py` misses a gear near the edge or behind the wrist: look at the crop.

### Plate 3's last gear (leg 3, 13:46–14:10, `jog_run_20270102e`)

The first `jog.py` start was refused before anything moved: J2's firmware-limit read came back empty (`None`) while
J3's read fine. Relay off, then the second start worked. Setup as leg 2 (J6 2° in one `joint 6 54` from READY; `pto 60 -80
170` first, because `pto -5 60 150` straight from READY was refused as too big; then `prel` down). The printer camera
put the gear at slicer ≈ (62–69, 66.5).

- Lane −5, lowered at TCP Y 56: `touch` found no gear top, and the plate only at about −5 from the model (J2 and J3
  falling together from −4.3), not −8.2. Three −Y strokes, at low −0.9 and then −4.4, all met the gear at TCP Y
  48–49 and held: J4 0.8 A, then J5 0.7 A on a diagonal `sweep 20 -12`, then J4 again. The gear didn't move at all.
- **What freed it:** up over it, across to TCP X −21 (same Y 50), down (no contact to −6.4), then `push 10 0` twice.
  The first met nothing; the second went the full 10 mm and the gear shifted a few mm. Plate +X points almost straight
  at the arm's base (J1 −32°), so J2/J3 take that load, not J4 (a −Y stroke is mostly sideways to the arm: J4).
- Then lane 0 at TCP Y 53 (plate touched at −4.5 there): one 50 mm −Y stroke carried it from (65, 67) to (72, 29).
  Lane 4 at Y 15 clipped its −X side (to (80, 25)). Lane 13 at Y 10 took it off the edge at 14:06:44. The plate
  touched at −5.1 at (13, 10) too. Parked 14:09:44 (`pto 47 60 150`, `ready`, `park`), relay off 14:09:50.

### Plate 4 (leg 3, 16:05–17:17, `jog_run_20270102f`)

Setup as leg 2. The gears are 12 mm tall. **Touches on bare plate (J2 and J3 falling together):** −6.0 between the rows at
TCP (55, 27); −5.0 at TCP (70, 22); −6.7 at TCP (79, 60); −5.5 at TCP (69, 54). One touch at TCP (82, 66) stopped at
−1.5, probably on a gear's edge. So the plate is about 5–7 mm below the model everywhere we touched, not higher at +X.
After a touch below the `plateat` floor, lifts are refused: go back to `plateat -8.2`, lift, then set the found value.

| Gear (slicer) | What was tried | Result |
| --- | --- | --- |
| front 148 | 4 strokes, lane ≈ 78 | off; it landed on the printer's base in front of the plate by the screen, out of reach |
| front 108 | lane 40.5 at Y 13 clipped it to (139.5, 31.6); then lane 69.7 from Y 22 at plate + 2.5, `sweep 0 -58` to TCP Y −36 | off 17:07:53 |
| front 68 | 2 strokes (J5 hold, the sleeve digging in; J4 hold 21 mm in), 3 `push 10 0` (one passed behind it, two J5 holds at 1.5 A) | **5 tries, not moved** |
| back 148 | lane 77.7 Y 58 at low 4.3 missed; lane 79 from Y 60 at plate + 2.5 and + 3.2: J5 held after 2.7 and 1.2 mm; `push 10 0` from TCP (69, 54) at plate + 1 and + 2.5: J5 held at once | **5 tries, not moved** |

**The sheet moved, not the gears.** The printer camera shows the PEI sheet's right edge and rear tab shifted 24–35 px toward
the front (about 5 mm, and slightly turned) between 17:08 and 17:15, while the background didn't move
(`frames/20270102T171515Z_a1mini_p4_before_after.jpg`). So back X 148 holds the sheet better than the magnets do, and
the J5 holds were the sheet sliding until something stopped it. Don't stroke the sheet until a person has reseated it.

## Leg 3 (issue 139 leg 2, 13:41–17:30 UTC, 2 January)

- **Made:** plate 4 printed (8 whole). **3 swept off:** plate 3's last gear (14:06:44), then plate 4's front X 148 and
  X 108. 6 are on the plate. Printed so far 28 of the 48 wanted, **20 still to print**. Off the plate: 22, plus the 2
  from before. Two of them (plate 2's and plate 4's front X 148) are on the printer's base, out of reach.
- **Timings, plate 4:** send prep 3 min (Studio set up once, ~15 min), printing 1 h 31 min, cooling 28 min (to 29.8 °C),
  arm up at 16:05 inside the cooling, sweeping 16:10–17:14 (2 off, 2 gears to 5 tries each), parking 3 min.
- **Hardware as left (17:20):** arm parked on its rest, relay off at 17:17:26, `can0` down, `jog.py` exited. A1 mini
  `FINISH`, idle, bed 24 °C, no HMS, blue PLA in A1. **6 gears stuck on the plate, and the PEI sheet has slid about
  5 mm toward the front.** The table pile is clear of the bed, the base and the arm's path
  (`frames/20270102T171754Z_cell_parked.jpg`). Studio logged out, closed, and its config deleted.
- **Failed:** front X 68 and back X 148 (5 tries each), then the sheet moving. Nothing collided and no held part slipped.

## Leg 2 (issue 139, 09:01–14:16 UTC, 2 January)

- **Made:** plate 3 printed (8 whole). **11 swept onto the table** (plate 2's back row of 4, plate 3's 7). With leg 1's 8
  and the 2 from before, 21 are on the table (one of plate 2's stopped on the printer's base and later left the camera's
  view, so the table count may be 20). 1 is on the plate. Printed so far 20 of the 48 wanted, **28 still to print**.
- **Timings, plate 3:** send prep 3 min (Studio set up once, 15 min), printing 1 h 31 min 51 s, cooling 27 min
  (to 29.9 °C), arm up and set up 8 min inside the cooling, sweeping 7 gears 1 h 16 min (the J6 30 test and the back
  X 28 and X 68 gears took most of it; the front row took 28 min), parking 2 min.
- **Hardware as left (13:36):** arm parked, relay off at 13:36:04, `can0` down, `jog.py` exited, watcher stopped.
  A1 mini `FINISH`, idle, bed 23 °C, no HMS, blue PLA in A1. One gear standing on the plate at slicer ≈ (68, 72). The
  table pile in front of the printer is clear of the bed, the base and the arm's path
  (`frames/20270102T1336Z_cells_after_leg2.jpg`). Bambu Studio on the runner closes with the run.
- **Failed / to watch:** the back X 68 gear; holds on J2, J4 and J5, none harmful. Nothing collided or slipped.

## Leg 1 (02:45–08:00 UTC, 2 January)

- **Made:** 12 pinions printed (plate 1: 4, plate 2: 8), **8 swept onto the table**, 4 left on the plate. With the 2
  from before, 10 are on the table. Of the 48 wanted, 36 are still to print.
- **Timings:** plate 1, 48 min 44 s printing, 28 min cooling, 38 min sweeping (learning). Plate 2, 1 h 31 min 32 s
  printing, 28 min cooling (65 → 30 °C), 13 min for the front row's 4. A fresh frame, the 90 s wait and Send take about
  3 min; bringing the arm up and setting up takes about 3 min and fits inside the cooling.
- **Hardware as left (07:39):** arm parked, relay off, `can0` down, `jog.py` exited. A1 mini `FINISH`, idle, bed cold,
  4 pinions standing on the plate at slicer (28/68/108/148, 72). Blue PLA in A1. No HMS. The table pile in front of
  the printer base is clear of the bed, the base and the arm's path.
- **Failed / to watch:** holds on J2 (long reach at −X) and J4 (pushing), none harmful; the gear at slicer X 28 needs
  the sleeves low. Nothing collided and nothing slipped.

## Next: waiting on a person

The campaign stopped after leg 3 (`stop`): the rule says print nothing more until the plate is clear, and the sheet needs
hands. A person needs to:
1. Take the 6 gears off the sheet (flexing it off the bed pops them), reseat the sheet on the bed's rear pins, and
   pick up the two gears on the printer's base (in front of the plate by the screen, and under the bed's front edge).
2. Start a new `@claude-campaign` if more rounds are wanted before the cutoffs: the last print sent by 04:00 UTC on 3 January, the arm
   off by 06:00 UTC, nothing on Sunday. A round is about 1 h 32 min printing, 28 min cooling and 30–75 min sweeping.
3. A gear that holds J5 or J4 from the first mm is bonded to the sheet; more force only slides the sheet. 4 of 28 gears
   have stuck like this (plates 3 and 4). Leg 3 didn't test anything to loosen them.

## Hardware at the start (02:34 UTC, 2 January, from the streams)

Arm parked and off, plate empty, nobody in view. On the table: two pinions, two scrapers, the housing and the clips.
