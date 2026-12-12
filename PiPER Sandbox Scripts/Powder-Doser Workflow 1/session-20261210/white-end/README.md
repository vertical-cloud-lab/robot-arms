# 2026-12-10, run 6: the auger gripped by its white end, as it sits in the powder doser

Chris Policky set the auger in the clamp the way it sits in the powder doser: the gear in the
middle between the two clips, the white part sticking out past the clip nearer mpzy's camera
(away from the A1 mini). He asked for one run that picks it up by the white part and puts it in
the box ([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)). He was at the
table and the E-stop, with the workspace clear. **Run 6: grade A, 81 s.** The auger came out of
both clips and lies in the box.

| Time (UTC) | What |
|---|---|
| 21:51 | A still from mpzy ([`cell_2151utc.jpg`](cell_2151utc.jpg)). Fitting the auger's black tube and gear through the calibrated camera (`find_auger.py`'s fit) put it 56 mm closer to the camera than in run 5. Tag 12 and the clamp hadn't moved. [`auger_ticks_2151utc.jpg`](auger_ticks_2151utc.jpg) shows 10 mm marks from the black end. |
| 21:57 | The plan with the grasp on the white part failed at the box. The gripper holds the auger 55 mm from its middle, so in the box it ends up near tag 49's end, where a box lying along y needs J6 = 44°, outside the wrist cables' 90° window (−52..38). The box was asked onto a spot turned 15° ([`box_target_2151utc.jpg`](box_target_2151utc.jpg)). |
| 22:02 | Box moved (Chris). A new still found it at (160, 264) mm, turned 103.7°, and the plan passed: grasp J1 43°, J6 20°; release J1 65°, J6 26°. |
| 22:03–22:05 | **Run 6**, then parked, relay off, `can0` down. |

## What changed in `settings.py` for it

- `GRASP_OFFSET_MM` −10 → **−55**: 180 mm from the black end, the middle of the smooth white
  part (about 145–215 mm; the thread runs from about 215 to the tip at 250). The sleeves stay
  about 30 mm clear of the near clip (124–134 mm) and 20 mm clear of the thread.
- `HOLDER_TAGS[12]` (−12.0, 76.4) → (43.6, 76.0), turn −176.6°: tag 12 relative to the auger's
  new middle. `HOLDER_EXPECTED` moved with it.
- `PULL_MM` 40 → **70**. Held outside the clips, the near clip should let go first and the
  auger tip about the far clip, so the slow pull, which has no spike check, was made long
  enough for the far clip too. In the event the auger came free 28 mm up.
- `SPOTS["1"]` turned to 103°, where the box is now.

## Run 6

![Run 6's currents](run06.png)

![Before and after run 6, close up](images/run06_before_after.jpg)

The full stills: [before](images/spot1_run06_before.jpg), [after](images/spot1_run06_after.jpg).

- **The grip:** closed at 36.6 mm (34.9 mm shut on nothing), eased to 40.7 mm for the pull,
  and closed again at 35.8 mm once the auger was out.
- **The squeeze** loaded J5 a little less than in run 5 and J4 about the same: J5 −4.2 A and
  J4 −2.6 A just after the close, then −3.4 and −1.9 A once eased (run 5: −4.7 and −2.2, then
  −4.5 and −1.8).
- **The pull** (70 mm in 13.7 s, no spike check): J2 peaked at −2.8 A, J4 at −1.9 A and J5 at
  −3.3 A, all lower than run 5's −3.2, −2.0 and −5.0 A. J4 eased off from about 8 mm up,
  then J2–J5 all dropped to their carrying level at once, 28 mm up (5.8 s in): the auger came
  out of the clips there. The largest lag behind the target was 0.42°, far from the 5° stall
  check.
- **Every other move** jumped at most 0.34 A (J2 lowering into the box, J3 rising from it),
  well inside the 1 A spike check. No reading left the band.

**Measuring tag 12 again** used `find_auger.fit` on the full-resolution still
[`cell_2151utc_full.jpg`](cell_2151utc_full.jpg), with `roi = (1820, 1620, 2260, 1980)` and
`START_PX = ((70, 60), (370, 290))` in place of the 4 Dec still's: black end at (298.7, 108.5),
axis yaw 87.5°, cost 6724. Its fitted black part (133 mm) is shorter than the tick marks show
(about 145 mm), probably because the near clip hides where black meets white; the grasp sits
clear of both.

Files: [`traces/run06.csv`](traces/run06.csv) (every reading), [`logs/run6_log.txt`](logs/run6_log.txt)
(`arm_power.py run`'s log), and run 6's rows in [`../results.csv`](../results.csv) and
[`../currents.csv`](../currents.csv).
