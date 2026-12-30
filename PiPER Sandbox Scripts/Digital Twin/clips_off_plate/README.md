# Clips off the A1 mini's plate (issue 119), in MuJoCo

This is a simulation of the PiPER's auger sleeves taking issue 119's two clips off the A1 mini's
plate, which [PR 77](https://github.com/vertical-cloud-lab/robot-arms/pull/77) asked for on
2026-12-30. The question has three parts:

1. Which way should a closed gripper push each clip, and how high and how hard?
2. Can the sleeves then grip a clip?
3. If not, which edge should it go off?

It is simulation only: nothing here connects to a Pi, the arm or the printer.

```shell
pip install mujoco numpy trimesh shapely scipy networkx pillow
python clip_sim.py                       # every case, about 3 minutes -> docs/clip_report.json
MUJOCO_GL=egl python clip_sim.py --gif   # also docs/clips_plan.gif (headless rendering)
```

![The plan in the simulation](docs/clips_plan.gif)

## Coordinates

Everything is in plate coordinates, in mm, as in `Print Removal/pr_settings.py`:

- **X** runs along the plate. +X points toward the arm, and X = 0 is the printer's open left side.
- **Y** runs from the front (Y = 0) to the back. The bed rolls along Y.
- **Z** is height above the plate.

The **lowest corner** is the lowest point of either sleeve. The tool leans, so the corner
sits 1–7 mm below the tips' centre.

## What is modelled, and where (`clip_sim.py`)

| Piece | How | Where to change it |
|---|---|---|
| **Clips** | `clip1` and `clip2` from Print Removal's `parts_plate.json` (copied into `clips_plate.json`). Each is a 10 mm prism, cut into 1 mm rows of boxes, with 28 contact feet. PLA at 1100 kg/m³ comes to 4.5 g per clip. | `clip_boxes`, `CLIP_*` |
| **Stuck clips** | A spring bond to the plate that breaks under shear, pull and twist combined. It holds what the 410 mm² footprint holds at `kpa`: 5 kPa ≈ 2 N, 10 kPa ≈ 4 N. | `Stick` |
| **Sleeves** | PR 44's auger sleeves, as described on PR 77 and in `pr_settings.py`: 48.4 mm wide and 22 mm thick, with tips 152.1 mm from the flange. The inner face touches only on two 2 mm lip pads, 1–3 mm above the tip, either side of a 10 mm notch, which is assumed to be 3 mm deep. Above the lips is the 25.2 mm bore. Each sleeve has a servo limited to 12 N, which is about the 1.5 N m effort limit. | `sleeve_geoms`, `SQUEEZE_N` |
| **Arm** | Kinematic. Every pose comes from Print Removal's own IK (`vendor/pr_kin.py` at `0cea738`): J4 = 0, J5 ≤ 69, J6 in −52..38. That fixes the tool's lean (4–15°) and the directions the fingers can close along, which are 65–160° in the plate frame. Every pose also goes through `pr_kin`'s keep-out checks. | `tool_pose`, `vendor/` |
| **Printer** | The plate, plus a guessed pedestal under its middle. The keep-out boxes (screen, gantry, toolhead, Z column, tubes) are only checked, not built as geometry. | `PEDESTAL_X` |

## What it found

**Push directions.**
- **+X (toward the arm), from a clip's rounded −X side.** Clean every time. The clip slides
  flat (tilt ≤ 0.2°) and turns about 10°. A loose clip needs about 0.03 N. A stuck one breaks
  free at 1.4 N (5 kPa) or 2.6 N (10 kPa).
- **−Y (toward the front), with a sleeve's flat back leading** (closing line 90°). Also
  clean, and the clip stays flat. Over the front edge, both clips dropped onto the table about
  40 mm in front of it. This direction presses the bed against its front stop: the toolhead is
  parked over the plate's back, so the bed is already fully forward. +Y would roll the bed.
- **−X (away from the arm, to the left edge).** It stalled every time, in 8 continuous or
  stepped runs. The clip turned 30–140° and stopped short at X 30–90:
  - Pushing from the clip's +X side meets its C opening, and the open ends slipped into the
    notch between the closed sleeves' lip pads.
  - Pushing outward, the lean undercuts the leading face.
  - At the end, the gripper comes within 9 mm of the parked toolhead's keep-out box.

**Gripping only holds where the tool leans about 4.5° or less.** That is near the front edge,
or at about X 150, Y 57. The grip is along the clip's length: closing line 90–105°, open to
56 mm, lowest corner 1.5 mm, then close at 12 N.
- Partly over the front edge, it held through a 20 mm lift in 10 of 10 runs. The clip hung
  5–6° tilted.
- At (148, 57) it held in 4 of 6 runs. In the other 2, the clip turned out of the grip.
- In both carries, it slipped out once the arm moved sideways.
- Where clip 2 is, and wherever pushing can take it, the tool leans 6.5–9° and 0 of 16 grips
  held. The far sleeve's lips ride over the 10 mm clip.

**Clip 2 can't be pushed toward the front from behind.** The tips would start at Y ≈ 166. There
the wrist is 11 mm inside the gantry's keep-out box and the forearm 3 mm from the PTFE tubes'.
What works is walking it:
- Closed sleeves go at its −X side with the closing line at 150°, pushing +X. The angled flat
  back drives the clip +X and about 20 mm toward the front each time.
- Two 40 mm pushes took it to about (160, 78).
- From there a −Y push from Y ≈ 126 takes it off the front edge.

## What's uncertain

- **What is under each edge.** The pedestal is a guess. PR #9's base box reaches 60 mm in front
  of the plate, and the screen sits at X 185–250, Y −12..40. The cameras must show table under
  the front edge before anything goes off it.
- **The sleeves' notch depth and bore**, which decide the −X stall. Friction (0.35 on the plate,
  0.40 on the sleeves). How stuck the clips really are.
- **The arm's aim.** It lands about 5–16 mm off, while the simulation places every pose
  exactly.
- **Clip mass**, assumed 4.5 g. A heavier clip is easier to push and harder to hold.

## Files

- `clip_sim.py`: the model, the scenarios and the report.
- `clips_plate.json`: the clips' meshes.
- `vendor/pr_kin.py`, `vendor/pr_settings.py`: Print Removal's kinematics and limits, copied
  from `claude/issue-119-20261230-0033` at `0cea738`.
- `docs/clip_report.json`: every case's numbers.
- `docs/clips_plan.gif`: the plan.
