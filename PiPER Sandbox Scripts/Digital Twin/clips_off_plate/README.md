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

## Clip 2 with the housing as a tool (`housing_tool.py`)

Added on 2026-12-30 for the clip 2 that issue 119 left behind: half over the plate's back
corner on the arm side, with the Z column's foot behind it. The idea is to pick up the
housing and draw the clip out with it.

```shell
pip install mujoco numpy trimesh shapely scipy networkx pillow
python housing_tool.py --plan --bare --iters 8 --pop 24 --train-seeds 8 --eval-seeds 40
#   -> docs/housing_report.json, about 25 min per mode on 4 cores
```

**What changed from `clip_sim.py`:**
- **The plate is 8.2 mm lower** than the arm's model (`PLATE_DZ_MM`). Heights in this
  section are above the real plate, so ask the IK for real − 8.2.
- **Clip 2's start** comes from the 1816Z front frame (`SCENE = "photo"`). It lies with its
  long axis across the +X edge and its centre near (178, 150), with the ring on the plate and
  the tab over the printer's base. Set `CLIP2_SCENE=plus_x` for the other reading: (175, 140)
  with its long axis along Y and the foot beside it.
- **New geometry:**
  - The Z column's foot, a box just behind the clip.
  - The base under the overhang.
  - The housing's real mesh (issue 119's `parts_plate.json` "body" at `052b901`, in
    `housing_plate.json` and `housing.stl`), with 116 merged voxel boxes for contact.
- **The housing hangs in the grip the way the sleeves held it before.** It sits on a 3 mm
  compliant mount and can turn about the closing line against a slipping torsion spring
  (`GripSlip`, which slips at 0.05–0.14 N·m).
- **Every pose goes through `pr_kin`'s keep-outs** with the housing counted as carried. The
  sleeves may go to 0.5 mm above the real plate.
- **The planner is a cross-entropy method.** It searches over the grip (on the wall, or on
  either end block), which end leads, the tilt in the grip, the closing line, the start, the
  height, and two draw legs given as a direction and a length each. Training uses 8
  randomised seeds (common random numbers); the 3 best distinct plans then run on 40 new seeds.
- **What the seeds randomise:**
  - friction on the plate (0.25–0.45) and on PLA (0.30–0.50);
  - how the housing sits in the grip (±5° tilt, ±4° yaw, slip torque);
  - aim error, up to 3 mm across and ±1 mm in height;
  - the clip's position (±6 mm in X, ±10 mm in Y) and angle (±25°);
  - where the foot and the base are.
- **What counts as a success:** the clip ends flat in the open part of the plate (or off the
  front or left edge), the housing never pushes on the foot with more than 1 N, and it doesn't
  turn more than 40° in the grip.

**What it found** (housing; `docs/housing_report.json`):
- **One strategy wins.** Grip the housing on the end block at the 30 mm end (sliced-file Y 54,
  across its 17.8 mm width), with the other end leading, about 96 mm out. Put that end's bottom
  edge into the clip's ring, 2.6–4.2 mm above the plate, and draw it toward the front left in
  two legs: 70–80 mm at 245–260°, then 50–90 mm at 220–230° (0° = +X, 90° = +Y).
- **Its 3 best variants worked in 26, 24 and 23 of 40 new seeds.**
- **The failures split two ways:**
  - **The clip stays wedged on the edge** (8–12 of 40). This happens when it sits 2–4 mm
    further +X, so more of it is over the base.
  - **The housing touches the foot** (3–9 of 40). This happens when the clip is turned 8–13°
    and the foot sits further −X than guessed.
- **Measuring the clip's overhang and the foot's X in a frame before the run** would remove
  most of both.
- The housing turns a median of 17° in the grip; the peak push is about 3 N.
- **Bare sleeves: 0 of 40 for each of their 3 best plans.** The tips stop at Y ≈ 100–107, in
  front of the clip.
- **Plan 1 (the first in `housing_best`) holds up when the clip is somewhere else; the other
  two don't:**

  | Clip 2 scene | Plan 1 | Plan 2 | Plan 3 |
  |---|---|---|---|
  | Photo reading, (178, 150) | 65% | 60% | 58% |
  | `plus_x`, (175, 140) along Y | 68% | 8% | 35% |
  | SAM 2.1 + CAD fit of the 1816Z frame, (182, 143), yaw +47° | 65% | 5% | 25% |

  These are `housing_best_in_plus_x_scene` and `housing_best_at_fitted_pose` in the report.
  The fit is from `../vision/pose_fit.py`.

![Plan 1](docs/housing_plan_1.gif)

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
  from `claude/issue-119-20261230-0033` at `0cea738`; `pr_kin.py` updated to `052b901` (adds `tip_floor`).
- `docs/clip_report.json`: every case's numbers.
- `docs/clips_plan.gif`: the plan.
- `housing_tool.py`: clip 2 with the housing (or the bare sleeves) and the CEM planner.
- `housing_plate.json`, `housing.stl`, `housing_boxes.json`: the housing's mesh and its contact boxes.
- `tip_map.npz`: where the bare tool's tips can go (a quick filter for the planner).
- `docs/housing_report.json`, `docs/housing_plan_*.gif`: the planner's results and plans.
