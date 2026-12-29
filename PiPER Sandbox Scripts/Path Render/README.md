# Path Render: the planned path, on the real arm, in 3D (issue 127)

Renders a planned PiPER path with the arm, gripper, sleeves, camera mount, fixture and parts as they really are, after
checking that path for collisions and reach on those same meshes. It is the tool behind the lab's video rule, the
[`arm-path-videos`](../../.claude/skills/arm-path-videos/SKILL.md) skill. [`CLIP_AUDIT.md`](CLIP_AUDIT.md) lists
the recent clips that break that rule.

Its first clip, issue 119's print removal: [vE3HdizSJ8o](https://youtu.be/vE3HdizSJ8o) (unlisted, 29 Dec 2026),
which replaces [Q1Hue16FM5c](https://youtu.be/Q1Hue16FM5c). Its checks are in `runs/print-removal-119/checks.json`.

| File | What it is |
| --- | --- |
| `arm_scene.py` | The arm (`Arm`: AgileX's URDF chain and meshes), the hand (`Hand`: AgileX's gripper, the sleeves, the camera mount), and `Clearance`, exact mesh-to-mesh distances with python-fcl. Shared by every scene |
| `print_removal_119.py` | A worked scene: issue 119's print removal, from the planner's own dry run. It runs the checks, writes them to a report, then renders the video |
| `runs/print-removal-119/` | That run: the trace it used (`trace_6bfc58d.json.gz`), the checks (`checks.json`), the flags every 0.2 s that colour the video (`checks.flags.json.gz`), and stills of the grip and the problems card |
| `CLIP_AUDIT.md` | The recent PiPER clips, checked against the rule |

## What is real and what is approximate

| | Source | Status |
| --- | --- | --- |
| Path | `remove_parts.py --dry-run --no-gate --trace` at `6bfc58d` (`claude/lab-campaign-print-removal`): the script that runs the real arm, driving its simulated arm, at 25 Hz | Real plan. The dry run touches no hardware |
| Arm | AgileX's URDF and link meshes, [`agilexrobotics/piper_ros`](https://github.com/agilexrobotics/piper_ros) at `ac41fcb`, MIT, sha256-pinned | Maker's CAD. Matches piper_sdk's FK (`Up_and_Down.fk`) to 0.14 mm on the path, and its link 6 frame is the SDK's flange frame to 0.004° |
| Gripper | AgileX's 0–100 mm gripper STEP (164 mm finger plate) from AgileX's store, sha256-pinned as in PR #44 | Maker's CAD. **No licence, so it is downloaded at run time and neither it nor meshes made from it are committed.** The URDF's own gripper is the older 0–70 mm one, so it isn't used |
| Gripper's turn on the flange | 115.7° about the tool axis, from `pr_kin.FINGER_AXIS` (PR #83 measured the fingers closing along the reach at J6 = −25.7) | Measured. It agrees with the old render's `GRIP_TURN_DEG` |
| Sleeves | PR #44's two-shell sleeves, the STLs #53 printed in black PLA on 30 Oct 2026 | Lab CAD. **That these are the sleeves on the arm now is inferred, not checked** (see the problems below) |
| Camera mount | PR #10's `assembly.step` at `c0c0a16`: bracket, pod, carrier, HQ Camera and lens, Camera Module 3 Wide, Pi 5 | Lab CAD. **Which side of the hand it is on isn't known**: the two fingers look alike (the cell file's open question). `--mount-side a` is drawn; the checks also run the other side |
| Plate and parts | The plate pose from mpzy's calibrated camera (`pr_settings.PLATE_POSE`); the housing and clips as sliced (`parts_plate.json`) | Measured and real |
| A1 mini | Boxes from byu-vcl's spec model (`lab-models/cad/equipment.py` at `bdb25d3`), re-anchored to the planner's measured plate, gantry and column | **APPROXIMATE**: Bambu publishes no CAD. Labelled on every frame |
| Table | A plain slab, top at z = 0 | **APPROXIMATE** |
| Not drawn | The AMS lite and its tubes, the cell's frame and cameras | The checks keep the planner's keep-out boxes for them |

## The checks

They run before every render and go to `--report`:

- AgileX's URDF against piper_sdk's FK over the path.
- Every joint against AgileX's limits, and J1, J5 and J6 against the lab's windows. J4 must be held at 0.
- The CAD sleeves against the planner's numbers: fingertip distance and width.
- Every 0.2 s, links 1–6, the gripper body, each finger with its sleeve, the camera mount and the carried housing
  are checked against four things: the printer, the plate and bed, the table and the parts. Each is held to the
  planner's own margins. The hand is also checked against links 3–5, and against the housing before the grip and
  after the set-down. Through the grip, it measures how deep the sleeves would sit inside the housing.
- The grasp: closing the CAD sleeves from the planned opening, where they first meet the housing.
- The planner's own keep-out boxes against the real hand and links.
- All of the above again with the camera mount on the other side of the hand.

In the video, a piece is red in the frames where it touches or enters something. It is amber where it comes
inside the planner's margin, and the closest pair is named in the corner.

## Running it

```bash
pip install numpy trimesh python-fcl fast_simplification cadquery mujoco pillow   # and ffmpeg, libegl1
git worktree add /tmp/prb 6bfc58d                       # the planner, as it was when the trace was made
# the trace (already committed here as runs/print-removal-119/trace_6bfc58d.json.gz):
(cd "/tmp/prb/PiPER Sandbox Scripts/Print Removal" && python3 remove_parts.py --dry-run --no-gate --trace /tmp/trace.json)
MUJOCO_GL=egl python3 print_removal_119.py --pr-dir "/tmp/prb/PiPER Sandbox Scripts/Print Removal" \
    --trace runs/print-removal-119/trace_6bfc58d.json.gz --report runs/print-removal-119/checks.json \
    --out print_removal_119.mp4 --work /tmp/r119
# one frame, reusing the checks if neither the trace nor the code changed:
MUJOCO_GL=egl python3 print_removal_119.py ... --still 141.5 --out grip.jpg --reuse-checks
# an interrupted render: the same command with --resume renders only the frames missing from --work
```

On a 4-core runner the checks take about 9 minutes (5 for the side drawn, the rest for the keep-out boxes and the
other mount side), and the 3,763 frames about 31 minutes (2 a second). The checks give the same numbers every run (the depth check's
sample points are seeded). CadQuery is needed only once, to tessellate the two STEP files into
`~/.cache/arm-scene`.

## A new scene

Copy `print_removal_119.py`. Keep the trace from the real script's dry run, the fixture and parts from their CAD at
the measured poses, and the checks before the render, and label anything approximate. `arm_scene.py` stays shared:
if the hand changes (new sleeves, a tool), change it there, with its source and sha256.
