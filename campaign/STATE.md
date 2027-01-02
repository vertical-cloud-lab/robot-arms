# Lab campaign: servo pinions in batches, unattended, through Saturday 2 January 2027

Goal (Sterling): print the powder doser's 14T servo pinion several to a plate on the A1 mini (*Thumbelina*), sweep
each plate clear with the PiPER, and repeat with no 👍 per motion. 50 are needed for 25 dosers; 2 are done, so up to
48 more. `legs=5 motion=unattended effort=high`. Branch `claude/gear-campaign`. The previous campaign's state
(PR 136, the scraper) is in this file's history at commit b01da14.

**Cutoffs:** last print sent by 04:00 UTC on 3 January (9 pm Saturday MST). Arm parked and off by 06:00 UTC (11 pm),
then `stop`. Nothing runs on Sunday.

## Tally

| Plate | Gears | Sent | Finished | Swept off | Good | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 4 (one row, Y 70) | 03:12:50 | 04:01:34 | 05:08:49 | 4 | Bed 30 °C at 04:29. Sweeps 04:30–05:08: 18 `sweep` commands, 3 of them held on a current ceiling, learning the lanes (below). A purge blob at the front-left corner went with gear 1. Parked 05:12:34. |
| 2 | 8 (rows at Y 72 and 32) | 05:19:22 | 06:50:54 | front row 07:20–07:32 | 4 so far | First layers all down at 05:28; checked every ≤15 min; all 8 whole (1 h 31 min 32 s). Bed 30 °C at 07:19. Front row off (X 148, 108, 68, 28). **The back row's 4 are still on the plate** for leg 2. Parked 07:38:46. |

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

## Next (leg 2)

1. Check the hardware; the 4 back-row gears of plate 2 are on the plate. Sweep them first (bed is cold): lanes 89, 49,
   9, −31 from TCP Y ≈ 60, low ≈ −1 to −2, strokes of 80 then ~17 mm to reach TCP Y −35. Resend a held stroke; lower
   1–2 mm if a hold leaves the gear in place.
2. Then print `servo_pinion_x8_rows_noprime.gcode.3mf` again (8 per plate, 1 h 31 min) and repeat: print, cool, sweep
   front row then back row. About 2 h 45 min a round, so about one and a half rounds a leg.
3. Watch the table pile after each plate. Last print sent by 04:00 UTC on 3 January; arm off by 06:00 UTC.

## Hardware at the start (02:34 UTC, 2 January, from the streams)

Arm parked and off, plate empty, nobody in view. On the table: two pinions, two scrapers, the housing and the clips.
