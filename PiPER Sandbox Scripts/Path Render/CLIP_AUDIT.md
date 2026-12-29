# Recent PiPER clips against the video rule (issue 127)

The rule is in [`.claude/skills/arm-path-videos/SKILL.md`](../../.claude/skills/arm-path-videos/SKILL.md). This audit
was done on 2026-12-29 and covers the clips from about 13 Nov 2026 on: 24 uploads on the lab's YouTube channel that
mention the PiPER, plus GIFs and MP4s committed on recent PR branches. It was done by reading the script that made
each clip at the commit the clip names, and frames of the GIFs. Of 40 clips, 20 break the rule. The other 20 are
camera footage or show no arm moving. None meets it in full.

| Clip | Date | What it shows | How it breaks the rule |
|---|---|---|---|
| [Q1Hue16FM5c](https://youtu.be/Q1Hue16FM5c) and [print_removal_sim.gif](https://github.com/vertical-cloud-lab/robot-arms/blob/6bfc58d/PiPER%20Sandbox%20Scripts/Print%20Removal/media/print_removal_sim.gif) | 29 Dec | Print removal (#119), the planner's own path | Sleeves drawn as 28 mm boxes (an estimate), no camera mount, the printer drawn as its oversized keep-out boxes, labelled only in the description. **Redone:** [vE3HdizSJ8o](https://youtu.be/vE3HdizSJ8o) |
| [push_compare.gif](https://github.com/vertical-cloud-lab/robot-arms/blob/19419eb/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201.1/twin/media/push_compare.gif) | 29 Dec | Auger pushed into the clamp, two control modes (#121) | A scripted straight push, not workflow 1.1's planner. Box sleeves, no mount, the auger welded to the wrist |
| [render_demo.gif](https://github.com/vertical-cloud-lab/robot-arms/blob/465f456/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201.1/twin/media/render_demo.gif) | 29 Dec | Renderer demo (#121) | Made-up moves (it says "dummy moves"), box sleeves, a stand-in box, no checks |
| [YnaTq2RrrnY](https://youtu.be/YnaTq2RrrnY) | 22 Dec | The arm builds the changed doser from a bare deck (#95) | Menagerie's stock fingers, not the sleeves. Parts rise into their nests on their own, snaps are drawn rather than planned, the bench is boxes, and contacts were found but not reported |
| [7Xg6_tFL4l4](https://youtu.be/7Xg6_tFL4l4) | 21 Dec | The arm builds the whole doser (#95) | Stock fingers; snaps drawn; boxes labelled in the description, not in the video |
| [monday-turned-tab.gif](https://github.com/vertical-cloud-lab/robot-arms/blob/8538924/bom/station-concept/monday/layout/monday-turned-tab.gif) | 20 Dec | Monday cell: motor into the plate, clip onto the wall (#95) | Box sleeves, a stand-in printer and a guessed keep-out, unlabelled. The real arm runs taught poses, not this plan. The clip is held by a weld |
| [OF_-ywPkgMw](https://youtu.be/OF_-ywPkgMw) | 15 Dec | The cell built from a bare table (#94) | Stock fingers; the person's steps are parts moving by themselves; the rest of the doser is shown finished; welded grasps from a sim-only planner |
| [station_concept.gif](https://github.com/vertical-cloud-lab/robot-arms/blob/06cca33/bom/station-concept/station_concept.gif), [station_concept_screws.gif](https://github.com/vertical-cloud-lab/robot-arms/blob/06cca33/bom/station-concept/station_concept_screws.gif), and the page's `prototyping_cell.mp4` | 3 Dec | Concept cell building a stepper sub-assembly (#94) | Stock fingers, unlabelled placeholders, welded grasps and snaps, no check against the bench or the arm itself. The screws clip uses a placeholder motor; with the real one the path fails reach |
| [twin_vs_real.mp4](https://github.com/vertical-cloud-lab/robot-arms/blob/b8fde2d/docs/static/videos/twin_vs_real.mp4) and [piper_wrist_cameras_run3.mp4](https://github.com/vertical-cloud-lab/robot-arms/blob/c0c0a16/docs/media/mrs-2026/piper_wrist_cameras_run3.mp4) | 3 Dec, 30 Nov | Real run 3 beside the twin replaying its log | Fingers are static copies placed by eye. The cell is the 14 Nov layout, not 30 Oct's, without saying so. The printer is boxes. No checks |
| [twin_replay.mp4](https://github.com/vertical-cloud-lab/robot-arms/blob/b8fde2d/docs/static/videos/twin_replay.mp4) and the second half of `teaser.mp4` | 3 Dec | Tape-pick log replayed in the twin | The shelf is an estimate, labelled only on the page; the roll is placed wherever the gripper closes; no checks |
| [auger_swap.mp4](https://github.com/vertical-cloud-lab/robot-arms/blob/b8fde2d/docs/static/videos/auger_swap.mp4) and [swap_strategies.mp4](https://github.com/vertical-cloud-lab/robot-arms/blob/b8fde2d/docs/static/videos/swap_strategies.mp4) | 3 Dec | Auger-swap tools (#42) | Keyframed motion no arm script runs, no mount, and the arm isn't checked along the path. The strategies clip is out of reach on 20 frames but was rendered anyway |
| [sYAtdW0rxBI](https://youtu.be/sYAtdW0rxBI) | 28 Nov | AMP1 policy driving a simulated PiPER (#85) | Stock fingers, no mount, an unlabelled primitive printer, doser and crucible, policy motion that no arm script uses |
| [_PlBarOj3K4](https://youtu.be/_PlBarOj3K4) | 26 Nov | AMP1 on CaP-Gym and simulated PiPER tasks (#85) | As above |
| [z6yoRY2fVWU](https://youtu.be/z6yoRY2fVWU) (private) | 14 Nov | PR #77's twin clears seven prints | Box sleeves, no mount, a primitive printer, shelf and prints at an estimated layout, unlabelled (its checks do run and are listed) |

**Not covered (camera footage, or no arm motion):** [7RwugSSonzU](https://youtu.be/7RwugSSonzU),
[mP_OmJXa6UY](https://youtu.be/mP_OmJXa6UY), [mh68Wfz1ZEA](https://youtu.be/mh68Wfz1ZEA),
[2_wo0vxc-cA](https://youtu.be/2_wo0vxc-cA), [SLOu14lP1x4](https://youtu.be/SLOu14lP1x4),
[ATAJ3xOxMV8](https://youtu.be/ATAJ3xOxMV8), [QHEysggd8S4](https://youtu.be/QHEysggd8S4),
[E3Q9NqakqIE](https://youtu.be/E3Q9NqakqIE), the page's `print_removal.mp4`, `teleop.mp4`, `tape_pick.mp4`,
`cell_build.mp4` and `camera_mount_assembly.mp4`, and the 2-D or arm-free GIFs (`spring_vs_position.gif`,
`stability_check.gif`, `tipping_check.gif`, `clip_press.gif`, `fire-safety-upgrades.gif`). The overlays in the three
teleop videos people uploaded weren't checked, because YouTube can't be watched from the runner.

**Close to the rule:** [OMGKChMFWMw](https://youtu.be/OMGKChMFWMw) (the wrist Pi's wiring, 29 Dec) is an assembly
animation, not a path, but it leaves out the sleeves, and its step 14 turns J6 to ±120°. The lab's window is −52 to 38
because the camera cable jammed the wrist at −55.
