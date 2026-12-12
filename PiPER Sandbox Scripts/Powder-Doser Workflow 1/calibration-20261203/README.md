# Calibrating mpzy's camera, 2026-12-03/04

`calibrate.py --go --yes --remote 10` ran twice on the real arm, from an `@claude` run on
PR #83, with someone at the E-stop. Each time, the arm held the gripper open in front of
itself, Chris put the card in, and the gripper closed once the camera had seen it.

| File | What it shows |
| --- | --- |
| [`cell_before.jpg`](cell_before.jpg) | The table cleared for calibration, 23:18 UTC. Tags 39, 44, 45 and 48 are marked. |
| [`run1_log.txt`](run1_log.txt) | Run 1, 23:46–23:53 UTC. The card was seen in only 7 of 18 poses, so nothing was saved. The poses had been aimed at a guess of the camera's position that was on the wrong side of the arm. |
| [`run2_log.txt`](run2_log.txt) | Run 2, 00:00–00:11 UTC, with the poses re-aimed using run 1's sightings. The card was seen in 16 of 20 poses, and the fit wrote [`../calibration.json`](../calibration.json): 1.37 px RMS, and about 0.4 mm median and 0.8 mm worst at the card. |
| [`validate_poses.jpg`](validate_poses.jpg) | Four of run 2's stills (poses 1, 5, 13 and 19). Drawn on each, where the calibration puts them, are the arm's joints from its joint readings (yellow) and the card's tag (magenta). |
| [`cell_map.jpg`](cell_map.jpg) | The 23:18 still, with these drawn through the calibrated camera: J1's range and the reach, the A1 mini's keep-out box, and the example holder and box spots from `settings.py`. |

Both runs parked on the rest, and `arm_power.py` switched the relay off afterwards.
