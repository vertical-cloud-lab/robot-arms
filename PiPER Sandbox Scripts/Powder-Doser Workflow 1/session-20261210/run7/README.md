# 2026-12-10, run 7: let go 10 mm closer to tag 49

After run 6, Chris Policky saw the auger land in the box with its black end not all the way
into the cavity, and asked for it to be let go 1 cm closer to tag 49
([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)). **Run 7: grade A, 80 s.**
The black end went into the box this time.

| Time (UTC) | What |
|---|---|
| 22:39 | A still from mpzy ([`cell_2239utc.jpg`](cell_2239utc.jpg)): the clamp empty, the box off the table. A go was asked for in the PR. |
| 22:45 | Chris: box and auger back, go. A still and the plan check ([`plan_2245utc.jpg`](plan_2245utc.jpg)): tags 37 and 49 found the box at (167.6, 226.6) mm, turned 110.2°. That's 38 mm and 6.5° from run 6's place, and the plan passed: grasp J1 43.2°, J6 20.0°; release J1 63.2°, J6 17.3°. |
| 22:46:56 | Relay on. **Run 7**: `arm_power.py run -- auger_test.py --spot 1 --runs 1 --go --yes` |
| 22:49:07 | Parked, relay off, `can0` down. |

## What changed for it

`RELEASE_SHIFT_MM = 10` in `settings.py`. The auger's middle is let go 10 mm from the box's
middle along the box toward tag 49. Before that, it was let go over the box's middle. At every
spot the auger's black (gear) end lies toward tag 37, so the shift moves the black end 10 mm
into the box. The grasp didn't change.

**The box was cut down before this run.** The half at tag 49's end has no side walls, and that
end's ledge is cut down to the floor, with the infill showing. The workflow still treats it as
the full box (`BOX_WALL_HEIGHT_MM` 28, `BOX_LEDGE_MM` 14), so its clearance checks are on the
safe side. The auger now rests tilted: the black end on tag 37's ledge, and the white end
lower, at tag 49's end.

## Run 7

![Before and after run 7, close up](images/run07_before_after.jpg)

The full stills: [before](images/spot1_run07_before.jpg), [after](images/spot1_run07_after.jpg).

- **Where it landed:** the black end is inside the box, below the rim at tag 37's end, and
  tag 37 is fully visible. In run 6 the black end sat on the end block over part of tag 37.
  The white end lies close to tag 49's end block, below its top.
- **The grip:** closed at 36.4 mm (34.8 mm shut on nothing), eased to 39.9 mm for the pull, and
  closed again at 35.7 mm once the auger was out. Run 6: 36.6, 40.7 and 35.8 mm.
- **The pull** (70 mm in 13.7 s, no spike check): J2 peaked at 2.9 A, J4 at 1.9 A and J5 at 3.4 A.
  Run 6 peaked at 2.8, 1.9 and 3.3 A.
- **Every other move** jumped at most 0.33 A, inside the 1 A spike check.

![Run 7's currents](run07.png)

- **Before the run:** J6 was at −25.9° when the relay came on, so it had been turned by hand
  since run 6 parked it at −52°. That's outside `arm_power.py`'s home range (−95 to −45). The
  script still started from the rest, and READY turned J6 back to −52°.

Files: [`traces/run07.csv`](traces/run07.csv) (every reading), [`logs/run7_log.txt`](logs/run7_log.txt)
(`arm_power.py run`'s log), and run 7's rows in [`../results.csv`](../results.csv) and
[`../currents.csv`](../currents.csv).
