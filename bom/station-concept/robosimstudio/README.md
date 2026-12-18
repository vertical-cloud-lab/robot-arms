# Step 2 of `plan_dfa()` in RoboSimStudio

[RoboSimStudio](https://github.com/robosimstudio/robosimstudio) (UC Berkeley AUTOLab and NVIDIA,
Apache-2.0, alpha; [arXiv 2610.18835](https://arxiv.org/abs/2610.18835)) builds robot scenes on
Newton and checks them against one rule: a finished digital twin moves things only through finger
contact, with the arm driven by its servos. This PR's own scene ([`animate_station.py`](../animate_station.py))
does neither. Its arm follows the planned joint angles exactly, and a grasp becomes a weld once
both fingers touch. This folder rebuilds one step of the PR's plan under RoboSimStudio's rule, to
see whether the plan still works without the weld.

The step is step 2, "Motor bin → cradle": pick the 180 g motor out of its bin, carry it 0.48 m
and lower it into the plate's cradle. It is the tightest fit in the plan: the boss has 0.15 mm a
side in its slot, and the motor's front face is planned flush against the wall's back face.

![The PR's plan jams (top); aimed 0.5 mm toward the stop, it seats (bottom)](step2_jam_vs_aim_back.png)

*Top: the PR's joint path played through stiff servos, gripping with friction. The motor's front
edge lands on the wall's back top edge and the motor pitches. It ends 2.7 mm off its seat and
turned 9.7°. Bottom: the same path, re-planned to aim 0.5 mm toward the motor's stop, which
allows 0.7 mm of play. It seats 0.36 mm off and turned 0.6°. These are drawn with the PR's own
meshes from RoboSimStudio's traces.*

## What's here

| File | What it does |
| --- | --- |
| [`pr_step2.py`](pr_step2.py) | Runs the PR's `plan_dfa()` in its own MuJoCo scene at 50 frames a second. Writes step 2's joint path, gripper opening, weld frames and the parts' start and end poses to `step2_plan.json`. `--seat-dy 0.0005` re-plans with the motor aimed 0.5 mm behind its seat, written to `step2_plan_back0.5mm.json`. |
| [`rss_motor_step.py`](rss_motor_step.py) | Builds the scene in RoboSimStudio and plays the path through the PiPER's servos, one PR frame per 50 Hz control step. Then it lets the scene settle for 1 s and measures where the motor ended up. Variants are below. |
| [`results.json`](results.json) | Each variant's measurements. |

## Running it

```bash
# RoboSimStudio, CPU only (no CUDA on a GitHub runner); about 10 s with uv
git clone https://github.com/robosimstudio/robosimstudio /tmp/rss/src && git -C /tmp/rss/src checkout c418751
cd /tmp/rss/src && uv sync --extra cpu --no-group rtx --python 3.12
sudo apt-get install -y libegl1 libegl-mesa0 libgl1 libgles2   # mujoco's import needs EGL on a bare runner

# from bom/station-concept/
python robosimstudio/pr_step2.py                       # the PR's venv: mujoco 3.15.0, numpy, pillow, cadquery
python robosimstudio/pr_step2.py --seat-dy 0.0005
/tmp/rss/src/.venv/bin/python robosimstudio/rss_motor_step.py --out-dir /tmp/rss/out   # every variant, about 30 s
```

On the runner: `python -m robosimstudio.machine` reports `cpu (no CUDA device) · CUDA graphs off ·
renderer tiled`. The first build compiles Warp's kernels in about 20 s. After that, each variant
builds in 2–4 s and plays its 280 frames (5.6 s of motion) in about 1 s. RoboSimStudio then
steps with MuJoCo 3.15.0's C library at 2 ms (`MUJOCO_500HZ`: 10 substeps per control step).

## The scene

**The same as the PR's scene:**

- the arm: MuJoCo Menagerie's `agilex_piper` at the same commit, with J6 limited to −55…+180°;
- the world frame: the arm's base axis at the origin and the bench top at z = 0;
- contact shapes for the plate and the motor, parsed from the PR's own `plate_geoms()` and
  `motor_geoms()`, with condim 4;
- the plate's mass, centre of mass and inertia as sliced, and the motor's 180 g;
- the nest and the motor bin;
- friction 0.6 on the parts.

**Different:** the arm is servoed, and the grasp is friction. The camera mount from PR #10 is
left off; nothing in step 2 touched it in the PR's run. Only the fixtures that step 2 uses are
built.

**The gripper.** The PiPER's jaws are joint7, a slide of 0–35 mm, and joint8, which follows it
through an equality. RoboSimStudio's 0–1 grip command maps onto joint7's target. The command
follows the PR's opening while open. From the top of the PR's closing ramp it runs to fully
shut by the frame where the PR welds, as a real gripper told to close would squeeze at its
effort limit. It stays shut while the PR's weld is on, then opens again over the PR's opening
ramp.

## Variants and results

The seat offsets are in the plate's frame: x across the slot, y along the motor's axis (+y is
toward its stop), z up. "In its cradle" means within 1 mm and 2° of the seat. The PR's own run,
with a weld, ends 0.01 / 0.08 / −0.01 mm off and turned 0°.

| Variant | Arm servos | Gripper | Result | Motor vs seat x / y / z (mm), turn |
| --- | --- | --- | --- | --- |
| `as_shipped` | Menagerie's: kp 80/80/80/40/10/10 | Menagerie's: kp 40 N/m, capped at 10 N | Never lifted. The hand runs up to 51 mm off the path (J5 is 8° behind), and the fingers land on the motor's top, pushing down with 8 and 15 N. | stays in the bin |
| `stiff_arm` | 25 × Menagerie's kp, 5 × kv | Menagerie's | The hand stays within 4.9 mm of the path, but the 0.5 N squeeze lets the motor slide out of the fingers 0.8 mm up. | stays in the bin |
| `stiff_arm_rated_grip` | stiff | 40 N a jaw (80 N on joint7), jaws held in step | Picks and carries it (67.5 mm lift, 80 N squeeze). At the cradle its front edge lands on the wall's back top edge, it pitches, and one finger sees a 597 N spike. | 2.70 / 2.32 / −0.29, 9.7°: **not seated** |
| `stiff_arm_rated_grip_lead_in` | stiff | 40 N a jaw | The same, with the slot's lead-in from the CAD (`SLOT_LEAD`, 2 mm a side and 4 mm deep), which the PR's contact boxes leave out. Worse: the body's front edge wedges on the lead-in's strips at 20–27 N. | 0.42 / 0.72 / 5.43, 24.0°: **not seated** |
| `stiff_arm_rated_grip_aim_back` | stiff | 40 N a jaw | The PR's plan re-run with the motor aimed 0.5 mm toward its stop (`pr_step2.py --seat-dy 0.0005`). | 0.36 / 0.28 / −0.02, 0.6°: **seated** |
| `stiff_arm_rated_grip_lead_in_aim_back` | stiff | 40 N a jaw | Aimed back, with the lead-in. | 0.17 / 0.08 / −0.02, 0.1°: **seated** |

## What it found

1. **The cradle has no room for error toward the wall.** The seat puts the motor's front face at
   the wall's back face, 0 mm apart, with no chamfer on that edge. Carried by friction and a
   servoed arm, the motor arrives 0.2–0.5 mm toward the wall along its axis. About 0.2 mm of
   that is where it sits in the grasp, and up to 0.3 mm is the arm lagging the path. Its body
   then lands on top of the two walls beside the slot, at their back edge (first contact at
   t = 3.98 s, z = 53.2 mm in the plate, with and without the lead-in), and it pitches. The weld in the PR's scene hides this, since the
   welded motor goes exactly where the plan puts it.
2. **Aiming 0.5 mm toward the stop fixes it in both geometries.** The stop sits 0.7 mm behind
   the seat, so the motor can land there and still be in its cradle. That is a one-line change
   to the plan (`seat_m` in `plan_dfa()`). A chamfer on the wall's back top edge would do the
   same job in the CAD.
3. **Menagerie's PiPER as shipped can't do the step.** Its arm servos are far softer than a real
   PiPER's, which repeats to ±0.1 mm by its spec, and its gripper is capped at 10 N with
   kp 40 N/m. RoboSimStudio's REFERENCE.md says as much for Menagerie arms in general: replace
   their actuators with stiff position servos. Menagerie's actuator force range is applied in
   RoboSimStudio's MuJoCo; raising the gripper's effort limit alone left it at 10 N.
4. **The jaws have to be coupled.** Two independent jaw servos both saturate, with nothing to
   centre them. The motor then drifts up to 9 mm sideways in the hand, with 900 N spikes. The
   rated-grip variants keep Menagerie's equality (joint8 = −joint7) but make it stiff
   (solref 0.004), as a real gripper's linkage is.
5. **The 2 mm contact gap is for detection only.** RoboSimStudio's `rigid_gap` sets MuJoCo's
   `geom_gap`, but contacts only push when shapes touch (margin 0). Parts rest face to face, and
   the scene settles to 0.09 mm.

## What this didn't check

- **The arm's servo gains are a guess.** "25 × Menagerie's kp" is just stiff enough to follow the
  plan within 5 mm. The real PiPER's position loop isn't in Menagerie. On the real arm in
  [PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83), the auger landed about
  10 mm back from where the fingers let go, and the release point was moved to make up for it.
  This cradle jams at 0.2–0.5 mm.
- **The gripper force is the vendor's rating.** That is 40 N rated and 50 N at most
  ([Generation Robots](https://www.generationrobots.com/en/404354-gripper-for-piper-robotic-arm-agilex.html),
  [OpenELAB](https://openelab.com/products/agilex-robot-arm-piper-gripper)). The lab's teleop
  runs the gripper at effort 1.0 of its 0–2 range, so the real squeeze may be lower. Nobody has
  measured it.
- **The lead-in is my reading of `SLOT_LEAD`.** In this scene it is boxes (an outer block, a
  2 mm strip 4 mm lower and a chamfer slab on each side), not the CAD mesh.
- **Only step 2 was rebuilt.** The other four steps, and RoboSimStudio's `./ctl physics` checks
  (frozen, open, built, heavy), weren't run; those need its page server.
- **Contact settings are RoboSimStudio's, not the PR's.** RoboSimStudio uses a 2 ms step with
  stiffness 6e4 and damping 500. The PR's scene uses a 1 ms step with solref 0.004. The fingers
  are Menagerie's boxes at friction 1.0, where the PR uses 1.2.
