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
| 2 | 8 (rows at Y 72 and 32) | 05:19:22 | 06:50:54 | | | First layers all down at 05:28; checked every ≤15 min; all 8 whole at the end (1 h 31 min 32 s). |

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

## Hardware at the start (02:34 UTC, 2 January, from the streams)

Arm parked and off, plate empty, nobody in view. On the table: two pinions, two scrapers, the housing and the clips.

## Next

Plate 1, small (about 4 gears), to learn how a group sweeps off and where it lands.
