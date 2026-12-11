# Sources for the project page

Every clip and image under `docs/static/` comes from one of four places:

- a public video on YouTube;
- a file in a public `vertical-cloud-lab` repo at a pinned commit;
- a photo attached to a comment in a public lab issue;
- data in this repo at a pinned commit, drawn or rendered by the scripts here.

[`make_media.py`](make_media.py) rebuilds them all, and [`make_twin_replay.py`](make_twin_replay.py) renders the twin replay.
[`check_refs.py`](check_refs.py) looks up every DOI on the page on Crossref and writes
[`refs_crossref.md`](refs_crossref.md). [`count_sessions.py`](count_sessions.py) counts the agent sessions in the repo's threads, the
number the overview gives.

```bash
python make_media.py fetch --proxy socks5://127.0.0.1:1080   # sources into /tmp/robot-arms-page-src
python make_media.py build                                    # clips, stills and the twin replay
python make_media.py teaser                                   # the teaser
python check_refs.py                                          # the reference check
python count_sessions.py                                      # the session count in the overview
```

YouTube refuses datacenter IPs, so in CI `fetch` runs through an SSH SOCKS tunnel to a lab Pi,
rate-capped. All clips are silent H.264 (yuv420p, `+faststart`). A clip's label or caption says
when it is a render or a simulation; everything else is real footage. Two source files have a lab
device's name in their file names, so `make_media.py` fetches them by blob SHA and this file
names only their folders.

## Clips

| File | Source | What was done |
|---|---|---|
| `videos/teaser.mp4` | Two clips from below, joined with a 0.5 s crossfade:<br>1. `videos/print_removal.mp4`, 10.5 to 17.5 s, real time: the print lifted off the bed and dropped in the box.<br>2. `videos/twin_replay.mp4`, 6.5 to 20 s. | Both carry their own panel titles, so no label is added. 20 s, 1280×720. |
| `videos/print_removal.mp4` | [`iP7FLfve1CI`](https://youtu.be/iP7FLfve1CI), *Teleoperated Print Removal - First Attempt*, posted 14 Nov 2026 (robot-arms #73). A 1080×1920 composite of three views: the cell camera (rows 0 to 605), the follower's status window, and the leader arm (rows 1011 to 1916). | The cell camera scaled to 1280×720, with the leader view as a 380×318 inset at the lower right; the status window is left out. 3 to 23.6 s, real time, 20.6 s. Labels drawn by `make_media.py`. |
| `videos/twin_replay.mp4` | Made for this page by [`make_twin_replay.py`](make_twin_replay.py) from: [`M5MEyZLKfgI`](https://youtu.be/M5MEyZLKfgI) (test 2, run 4, 16 Oct 2026); robot-arms [`e258e11`](https://github.com/vertical-cloud-lab/robot-arms/tree/e258e11/docs/issue-19) `docs/issue-19/test2-2026-10-16-seek/run4_trace.csv` and `run4_vision.csv`, and `docs/issue-19/test1-2026-10-16-shelf-to-start/camera_refit.json` (robot-arms #20); and the MuJoCo twin at robot-arms [`2600668`](https://github.com/vertical-cloud-lab/robot-arms/tree/2600668/PiPER%20Sandbox%20Scripts/Digital%20Twin) `PiPER Sandbox Scripts/Digital Twin` (robot-arms #77). The right panel is a **simulation**. | The twin is rendered at the fitted camera's pose and focal length, distorted with its fitted k1 and cropped as the real clip is. Only the table, the arm, the shelf (estimated from the view) and the roll are shown, and the twin's fingers are turned to match the real gripper. The plot is the joint log. 4×, 23 s, 1280×720. |
| `videos/twin_vs_real.mp4` | robot-arms [`c0c0a16`](https://github.com/vertical-cloud-lab/robot-arms/blob/c0c0a16/docs/media/mrs-2026/README.md) `docs/media/mrs-2026/piper_wrist_cameras_run3.mp4`: run 3 of robot-arms #54, 30 Oct 2026. Only the top-left panel is real footage. | Scaled to 1280 px wide. |
| `videos/tape_pick.mp4` | [`M5MEyZLKfgI`](https://youtu.be/M5MEyZLKfgI), *PiPER camera-guided tape pick*: test 2, run 4, 16 Oct 2026 (robot-arms #19, #20). | Recorded at 14 fps. Shown at 3×, 720 px tall. |
| `videos/teleop.mp4` | [`E3Q9NqakqIE`](https://youtu.be/E3Q9NqakqIE), *Teleoperation between SO-101 Leader and PiPER*, posted 13 Nov 2026 (robot-arms #47, #68, #73). | 60 to 100 s, shown at 1.5×. Cropped to the leader arm, the laptop and the cell (1040×600 from x=240, y=120). |
| `videos/swap_strategies.mp4` | robot-arms [`2678913`](https://github.com/vertical-cloud-lab/robot-arms/tree/2678913/end-effectors/auger-swap) `end-effectors/auger-swap/renders/`: `s1.gif`, `s2.gif`, `alt_a.gif` and `alt_b.gif`, the four strategies generated in robot-arms #42. **Renders.** | A 2×2 grid of 640×416 cells, cut at 20.5 s, where the shortest ends. Each GIF carries its own title. |
| `videos/auger_swap.mp4` | robot-arms [`2678913`](https://github.com/vertical-cloud-lab/robot-arms/tree/2678913/end-effectors/auger-swap) `end-effectors/auger-swap/renders/alt_a_cf.gif`. **Render.** | GIF to H.264 at 15 fps, 960 px wide. |
| `videos/prototyping_cell.mp4` | robot-arms [`59f17f6`](https://github.com/vertical-cloud-lab/robot-arms/tree/59f17f6/bom/station-concept) `bom/station-concept/station_concept.gif`: the prototyping cell as a concept, with MuJoCo physics (robot-arms #94, #95). **Simulation.** | GIF to H.264 at its own 10 fps and 768×432, 71.5 s. The GIF carries its own titles. |
| `videos/camera_mount_assembly.mp4` | robot-arms [`c0c0a16`](https://github.com/vertical-cloud-lab/robot-arms/tree/c0c0a16/piper-camera-mount) `piper-camera-mount/renders/assembly_steps.gif`. **Render.** | GIF to H.264 at 15 fps, 760 px wide. |
| `videos/cell_build.mp4` | Five dated photos of the PiPER cell going up:<br>1. 1 Oct 2026, attached to robot-arms [#2](https://github.com/vertical-cloud-lab/robot-arms/issues/2).<br>2. 7 Oct 2026, also on #2.<br>3. 22 Oct 2026, attached to robot-arms [#38](https://github.com/vertical-cloud-lab/robot-arms/issues/38).<br>4. A second 22 Oct photo on #38.<br>5. The front camera's still from the 30 Oct camera check, in robot-arms `e1e21dd` `docs/issue-24/camera-check-2026-10-30/` (robot-arms #40), fetched by blob SHA. | Each photo is fitted to 1280×720 over a blurred copy of itself and captioned. 2.6 s per photo with 0.6 s crossfades, 10.6 s. No video of the build exists. |

## Stills

| File | Source | What was done |
|---|---|---|
| `images/teaser.jpg` | `videos/teaser.mp4` at 3 s | Poster frame |
| `images/twin_replay.jpg`, `twin_vs_real.jpg`, `tape_pick.jpg`, `teleop.jpg`, `print_removal.jpg`, `auger_swap.jpg`, `camera_mount_assembly.jpg`, `prototyping_cell.jpg` | Their clips at 9, 10, 11, 8, 13.5, 19, 40 and 36 s | Poster frames |
| `images/swap_strategies.jpg`, `cell_build.jpg` | Their clips at 9 and 0.5 s | Poster frames |
| `images/talk_title.jpg` | [`eUNQRj4TdqA`](https://youtu.be/eUNQRj4TdqA), the Fall MRS 2026 talk on Sterling Baird's channel: the video's own YouTube thumbnail, `maxresdefault.jpg` | Saved at 1280×720 as the poster for the talk's click-to-play embed. `make_media.py thumbs` |
| `images/talk_vertical_lab.jpg` | [`eUNQRj4TdqA`](https://youtu.be/eUNQRj4TdqA) at 1815 s | Poster frame for the vertical-lab embed |
| `images/yt/<video id>.jpg` | YouTube's own thumbnail for each of the ten videos in the gallery under *Videos, code and files*: [`SLOu14lP1x4`](https://youtu.be/SLOu14lP1x4), [`M5MEyZLKfgI`](https://youtu.be/M5MEyZLKfgI), [`iP7FLfve1CI`](https://youtu.be/iP7FLfve1CI), [`QHEysggd8S4`](https://youtu.be/QHEysggd8S4), [`E3Q9NqakqIE`](https://youtu.be/E3Q9NqakqIE), [`A3GhipWPi3Q`](https://youtu.be/A3GhipWPi3Q), [`sYAtdW0rxBI`](https://youtu.be/sYAtdW0rxBI), [`9xfo0sK6lpc`](https://youtu.be/9xfo0sK6lpc), [`iHHqM0oNW2M`](https://youtu.be/iHHqM0oNW2M) (the lab's channel) and [`eUNQRj4TdqA`](https://youtu.be/eUNQRj4TdqA) (the talk). `maxresdefault.jpg` where the video has one, else `sddefault.jpg`, from `i.ytimg.com`, 3 Dec 2026 (`SLOu14lP1x4` on 11 Dec 2026) | `sddefault` (640×480) cropped to its 16:9 picture; all resized to 640×360, JPEG quality 80. Fetched and built by `make_media.py thumbs`; the page serves them itself, so it makes no requests to YouTube until someone presses play |
| `images/robot_cell.jpg` | robot-arms `c0c0a16` `docs/media/mrs-2026/enclosure_cameras.jpg`: a composite of two stills from the 30 Oct 2026 camera check (robot-arms #40) | Resized to 1600 px |
| `images/mount_photos.jpg` | Two photos of the printed wrist-camera mount on the gripper, attached to robot-arms [#54](https://github.com/vertical-cloud-lab/robot-arms/issues/54), 30 Oct 2026 | Set side by side at 900 px tall |
| `images/box_print.jpg` | robot-arms [`f80fd0b`](https://github.com/vertical-cloud-lab/robot-arms/tree/f80fd0b/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201) `PiPER Sandbox Scripts/Powder-Doser Workflow 1/box/print-20261130/frames/montage.jpg`: nine frames from the H2D's camera as the auger box printed, 30 Nov 2026 (robot-arms #83) | The white band above the frames cropped off; resized to 1200 px |
| `images/auger_swap_twin.jpg` | robot-arms `2600668` `PiPER Sandbox Scripts/Digital Twin/docs/swap_augers_frames.jpg`. **Simulation.** | Resized to 1920 px |
| `images/twin_prints.jpg` | robot-arms [`2600668`](https://github.com/vertical-cloud-lab/robot-arms/tree/2600668/PiPER%20Sandbox%20Scripts/Digital%20Twin) `PiPER Sandbox Scripts/Digital Twin/docs/clear_bed_frames.jpg`: six frames of the twin clearing seven prints off the A1 mini's plate, 14 Nov 2026 (robot-arms #77). **Simulation.** | Re-saved at 1280 px |
| `images/reach_map.png` | robot-arms `2600668` `PiPER Sandbox Scripts/Digital Twin/docs/reach_map.png`, from the twin's `reach_map` scenario (robot-arms #77). **Simulation.** | Copied unchanged |
| `images/apriltags.jpg` | Four panels:<br>a. robot-arms `f80fd0b` `PiPER Sandbox Scripts/Powder-Doser Workflow 1/test1-20261201/tags_seen.jpg`<br>b. `2600668` `PiPER Sandbox Scripts/AprilTags/printer_apriltags.jpg`<br>c. the tag cubes rendered in the twin's cell, in `2600668` `PiPER Sandbox Scripts/AprilTags/Tag Cubes/docs/`, fetched by blob SHA. **Render.**<br>d. `f80fd0b` `PiPER Sandbox Scripts/Powder-Doser Workflow 1/layout.png` | Each fitted to a 960×640 cell and labelled a to d |
| `images/arm_accuracy.jpg` | robot-arms `e258e11` `docs/issue-19/test1-2026-10-16-shelf-to-start/test1_figure.png`: tape-pick test 1, 16 Oct 2026 (robot-arms #20) | Resized to 1375 px |
| `images/joint_map.jpg` | robot-arms [`99cda88`](https://github.com/vertical-cloud-lab/robot-arms/blob/99cda88/SO-101%20leader/analysis/joint_map.png) `SO-101 leader/analysis/joint_map.png`, drawn by `joint_map.py` from the PiPER's DH table in `piper_sdk` and the SO-101's URDF, 27 Oct 2026 (robot-arms #47). The same file is on `main` as `PiPER Sandbox Scripts/Teleoperation/analysis/joint_map.png`. | Resized to 1600 px |
| `images/sessions.png` | Drawn for this page by `make_media.py` from [`sessions_weekly.csv`](sessions_weekly.csv), which [`count_sessions.py`](count_sessions.py) `--weekly` wrote on 2 Dec 2026: the comments the agent posted in this repo's issues and pull requests, nearly all of them one tracking comment per session, by week (Monday start, UTC) up to 2 Dec 2026 15:00 UTC. The milestones above the bars are dated in the threads the page cites for them. | Bars per week, the unfinished last week paler; only the peak is numbered. |
| `images/park_trace.png` | Drawn for this page by `make_media.py` from robot-arms [`56eef28`](https://github.com/vertical-cloud-lab/robot-arms/tree/56eef28/PiPER%20Sandbox%20Scripts/runs/2026-10-30_issue54_run3) `PiPER Sandbox Scripts/runs/2026-10-30_issue54_run3/run4_trace.csv`: the fourth parking run of robot-arms #54, 30 Oct 2026, logged at 50 Hz | Joint angles and motor currents of J2, J3, J5 and J6 against time. The drop at power-off is the settled reading minus the last reading 0.1 s before the first motor reports off, as in the run's own log. |
