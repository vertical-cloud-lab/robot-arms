---
name: arm-path-videos
description: Use whenever a run makes a video, GIF or still of the PiPER (or any arm) moving that isn't camera footage, such as a simulation, a plan, a twin replay or a concept animation. It holds the lab's rule for those clips (the actual planned path, with the actual arm, tool, fixture and parts, in 3D, checked for collisions and reach first) and how to meet it with PiPER Sandbox Scripts/Path Render.
---

# Arm path videos

**The rule** (sgbaird, [#127](https://github.com/vertical-cloud-lab/robot-arms/issues/127)): show the actual planned
path with the actual arm, gripper or tool, fixture and parts, in 3D. No flat path diagrams, stand-in tools or
motion that wasn't planned. Use the maker's CAD where its licence allows, and label anything approximate. Check
for collisions and reach before rendering, and list the problems found.

Camera footage of the real arm is the real thing and is not covered; a simulated panel beside it is.

## What counts

- **Path:** the joint trace of the script that would run on the arm, from its own dry run on the simulated arm
  (for example `remove_parts.py --dry-run --trace`) or a logged run. Not keyframes, not IK posed for the camera,
  not a simulator's own planner unless that planner is what runs. Parts move only when the hand moves them; a
  drop is drawn as a drop.
- **Arm:** AgileX's URDF meshes (`agilexrobotics/piper_ros`, MIT). `Arm.check_fk` confirms on every run that they
  match piper_sdk's FK (0.14 mm).
- **Tool:** AgileX's 0-100 mm gripper STEP, the lab's sleeves (PR #44, printed in #53) and the wrist camera mount
  (PR #10), turned to the finger direction measured on the arm (`pr_kin.FINGER_AXIS`). A new tool means its own
  CAD, mounted where it really mounts.
- **Fixture and parts:** the sliced or CAD meshes, placed where the calibrated camera measured them.
- **Licences:** commit the maker's files only if the licence allows. AgileX's gripper STEP has none, so fetch it
  with its sha256 at run time and never commit it or meshes made from it.
- **Approximate:** where no usable CAD exists (Bambu publishes none for the A1 mini or H2D), use a model from the
  spec and photos, and write APPROXIMATE on the video itself, not only in the description.
- **3D:** at least the calibrated cell camera's view, so it can be held up against real footage, plus a close-up
  of the contact.

## Before rendering

Run the checks on the meshes the video draws, and list every problem in the PR, in the upload's description and
on a card in the video:

- the model against the planner's kinematics, and every joint against AgileX's limits and the lab's windows
  (`autonomous-assembly/cell/piper-cell.yaml` where the branch has it);
- every moving piece (links, hand, mount, carried part) against the fixture, the parts, the table and the arm
  itself, every 0.2 s, with the planner's own margins;
- the contact: where the real fingers or tool first meet the part on closing, against where the plan says;
- each place the CAD and the planner's numbers disagree (fingertip length, sleeve width), and which one the
  render shows. Don't quietly fit the CAD to the planner.

In the frames where a piece touches something, colour it red; where it comes inside a margin, amber. A render
whose checks found problems still gets published, with the problems on it: that's what it's for.

## Tools

`PiPER Sandbox Scripts/Path Render/arm_scene.py` holds the arm, the hand and the fcl clearance checker.
`print_removal_119.py` is a worked scene (issue 119's print removal). For a new job, copy the scene script and
keep `arm_scene.py` shared. Its README says what is real and what is approximate, and gives the commands.

## Publishing

Upload with `youtube/yt_service.py`, unlisted for a review cut. In the description give the commit, what is real
and what is approximate, and the problems found. If the new video replaces an older clip, link the older one.
