# MRS 2026: PiPER wrist-camera video and enclosure photo

Media for the PiPER wrist-camera slide in the MRS Fall Meeting talk (30 November 2026). Requested
on [PR #10](https://github.com/vertical-cloud-lab/robot-arms/pull/10).

| File | What it is |
| --- | --- |
| [`piper_wrist_cameras_run3.mp4`](piper_wrist_cameras_run3.mp4) | The video: 1920×1080, 30 fps, 39 s, H.264, no audio track |
| [`piper_wrist_cameras_run3_poster.jpg`](piper_wrist_cameras_run3_poster.jpg) | One frame of it (10 s in, arm raised), for a placeholder |
| [`piper_wrist_cameras_run3_contact_sheet.jpg`](piper_wrist_cameras_run3_contact_sheet.jpg) | One frame every 2 s |
| [`enclosure_cameras.jpg`](enclosure_cameras.jpg) | The enclosure with its cameras, labeled (2580×1160) |
| [`enclosure_cameras_unlabeled.jpg`](enclosure_cameras_unlabeled.jpg) | The same without labels |
| [`scripts/`](scripts/) | How each was made |

## The video: the real arm, its digital twin, and the wrist cameras' views

![](piper_wrist_cameras_run3_poster.jpg)

It shows run 3 of [#54](https://github.com/vertical-cloud-lab/robot-arms/issues/54), with this PR's
mount on the gripper. The run uses `Up_and_Down.py`:
1. level the wrist;
2. raise it 94 mm and roll the gripper to J6 = −52°;
3. three up-and-down cycles at up to 12°/s;
4. land, lower the gripper onto its rest, and switch the motors off.

| Panel | What it is | Real or simulated |
| --- | --- | --- |
| Top left, "Real arm, cell camera" | mpzy's Camera Module 3 Wide (the front cell camera), recorded during the run, cropped to the arm | **Real** |
| Top right, "Digital twin, same joint log" | The Digital Twin from [PR #77](https://github.com/vertical-cloud-lab/robot-arms/pull/77) (MuJoCo), replaying the run's 50 Hz joint log. This PR's mount is on the gripper: bracket, pod, carrier, Pi 5, the HQ with its 6 mm lens, and the Camera Module 3 Wide | Simulated, from the real joint angles |
| Bottom left, "HQ wrist camera (simulated)" | What the HQ sees from its CAD pose (`optical_axes()` in `cad/piper_mount.py`): 55 × 43°, rolled 90° so the fingertips are at the bottom | Simulated |
| Bottom right, "Wide wrist camera (simulated)" | The same for the Camera Module 3 Wide (102 × 67°) | Simulated |

**The clocks are lab time (MDT).** The two top panels show the same clock.

### Why this clip, and why the wrist views are simulated

I searched issues 2, 3, 5, 6, 9, 16, 38, 40, 54 and 77 and this PR, and checked all 30 YouTube
links posted anywhere in the repo's threads.

**No video shows the real wrist cameras' view while the arm moves.**
- **The wrist Pi (76zj) was offline during every arm run.** That covers #54's runs on 30 October
  and the first teleop sessions on 12–13 November.
- **While the wrist cameras streamed (5–11 November), the arm stayed parked.** It was waiting on a
  power adapter (#40, #61).

**The livestream archives were checked on 30 November**, through mpzy, with the page fetches
rate-capped ([`scripts/livestream_archive_check.sh`](scripts/livestream_archive_check.sh)).
- **Gripper HQ and gripper Wide, 5 November: playable.**
  - `bK-Dzzfh9gs` / `Z7DO_7wrgVo`, 00:40–02:05 UTC;
  - `f2l5Qgu7Dik` / `ruxhMLJqZh0`, the last 12 h of 02:05–18:51 UTC;
  - `jRS2IjKwXCw` / `2sLWW-N15BE`, 18:52 UTC to 00:05 UTC on 6 November.

  The arm doesn't move in any of them. mpzy's `~/arm_power.log` has no arm run between
  3 November 01:48 UTC and the 12 November teleop sessions. The relay was switched on once, on
  6 November 02:39–02:59 UTC, after these broadcasts ended, and nothing was run.
- **Front and back cams, 3–13 November: gone.** Each broadcast ran longer than 12 h, and YouTube
  says "This live stream recording is not available" (`HtO2Uf6cmp8`, `j3-MVzhi3H4`,
  `PD9pOL_cWgg`, `8bnqmq5-khc`).

**The other videos don't fit the slide:**
- **Simulation only:** the Digital Twin's own video (`z6yoRY2fVWU`, #77) and the AMP1 videos
  (#85, #87).
- **Before the mount existed:** the tape-pick clips (#20, #30).

**Why run 3:** it is the best footage of the arm wearing this mount.
- The motion is smooth, and no one is in the frame during the clip.
- mpzy still has the original 1280×720, 30 fps recording, and the 50 Hz joint log is committed.

### Sources

| Source | Where | When | Who (by role) |
| --- | --- | --- | --- |
| Run 3's recording | mpzy, `~/issue54/run3_mpzy.mp4`. Not in the repo; sha256 `e4257113ff87860a…`. Copied read-only (scp, rate-capped) on 30 Nov | 2026-10-30 04:54 UTC (22:54 MDT on 29 Oct) | Requested by a student on the project, who stood at the E-stop. The Claude bot ran it from CI and recorded it ([request](https://github.com/vertical-cloud-lab/robot-arms/issues/54#issuecomment-6515074524), [report](https://github.com/vertical-cloud-lab/robot-arms/issues/54#issuecomment-6515079421) on #54) |
| Run 3's joint log, 50 Hz | [`PiPER Sandbox Scripts/runs/2026-10-30_issue54_run3/trace.csv`](https://github.com/vertical-cloud-lab/robot-arms/blob/56eef28/PiPER%20Sandbox%20Scripts/runs/2026-10-30_issue54_run3/trace.csv) at `56eef28`, identical to mpzy's copy | same run | same |
| Digital Twin | [`PiPER Sandbox Scripts/Digital Twin/`](https://github.com/vertical-cloud-lab/robot-arms/tree/2600668/PiPER%20Sandbox%20Scripts/Digital%20Twin) on PR #77 at `2600668` | 14 Nov 2026 | The Claude bot, at a student's request |
| Mount and camera poses | [`piper-camera-mount/exports/assembly.step`](../../../piper-camera-mount/exports/assembly.step) and `optical_axes()` in [`cad/piper_mount.py`](../../../piper-camera-mount/cad/piper_mount.py), this PR at `1b7acd5` | | This PR |

**Syncing the panels.** mpzy wrote the recording's start time (04:54:37.596 UTC) when it started
the camera, but the first frame came later.
- **Measured offset: 0.505 s** (r = 0.85), from cross-correlating the video's frame-to-frame
  motion near the arm with the joint speed in the log. The replay uses it.
- **The clip is 6.4–45.4 s of the recording.** The arm moves from 7.2 to 43.6 s. A lab member
  reaches in at about 48 s, after the clip ends.

**Two corrections to the twin, made only in this replay; the twin's own files are unchanged:**
1. **The fingers.** The twin slides its fingers along the flange's y axis, but its own gripper
   housing runs along x, and so do the real fingers in this video.
   - The replay hides the twin's fingers and draws static copies turned 90°.
   - Each sits about 25 mm out, judged by eye. The gripper doesn't move in run 3.
2. **Which way the mount faces.** The cameras sit on the housing's tab side (flange +y), with
   the Pi opposite. Two pictures agree:
   - in the video at J6 = −52°, the HQ lens sits below the gripper axis on the side facing mpzy;
   - in the back cam's 30 October still, the pod is on the arm's left at rest.

   `Up_and_Down.py`'s default `--camera-up-j6-deg 0` assumes the cameras point straight up at
   J6 = 0, which looks about 90° off. That only affects the script's "Pi side of the gripper"
   log lines.

**What the simulated panels leave out:**
- They have no lens distortion or noise.
- The twin's cell is its 14 November layout (printer, shelf, box and AprilTags), not the cell as
  it stood on 30 October. The real panel shows the 30 October cell.

## The enclosure with its cameras

![](enclosure_cameras.jpg)

**No single photo shows the built enclosure with its cameras well.** The as-built photos on #38
(22 October) show the empty frame before any camera was mounted. So this is a composite of two
stills from the 30 October camera check on PR #40.

| Panel | Source | Taken | Who (by role) |
| --- | --- | --- | --- |
| Main view and back-cam close-up | The front cam's full-resolution still, [`mpzy_cam0_imx708wide.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/4f6502f/docs/issue-24/camera-check-2026-10-30d/mpzy_cam0_imx708wide.jpg) (4608×2592) | 2026-10-30 02:24 UTC | Requested by a student on the project ([PR #40](https://github.com/vertical-cloud-lab/robot-arms/pull/40#issuecomment-6513394484)). The Claude bot captured and posted it from CI |
| Wrist-cam close-up | The back cam's still, [`eufi_cam0_imx708wide.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/4f6502f/docs/issue-24/camera-check-2026-10-30d/eufi_cam0_imx708wide.jpg), cropped to the gripper | 2026-10-30 02:30 UTC | same |

**How each label was checked:**
- **Front cam:** mpzy's Camera Module 3 Wide, on the front-left post (#61, `livestream/README.md`).
  It took the main view.
- **Back cam:** eufi's Camera Module 3 Wide, on the back-right post (`livestream/README.md`).
  Its orange ribbon runs down to its Pi in that corner.
- **Wrist cams:** the backs of the HQ's and the Camera Module 3 Wide's boards, with their ribbons,
  on this PR's pod. Seen from the back cam.
- **Not labeled:** the overhead camera, which wasn't installed on 30 October.

**Privacy.** No one is in the front still. The back still's left third looks out into the lab and
has a person in it, already blurred in the committed file. The close-up is cropped well clear of
both.

## Making them again

```bash
pip install cadquery trimesh mujoco pillow numpy pyyaml   # plus ffmpeg; EGL for headless MuJoCo
export MRS_WORK=/tmp/mrs TWIN_DIR="<checkout of PR #77>/PiPER Sandbox Scripts/Digital Twin"
cd piper-camera-mount/cad && python ../../docs/media/mrs-2026/scripts/optical_axes.py $MRS_WORK/optical_axes.json && cd -
python docs/media/mrs-2026/scripts/mount_meshes.py piper-camera-mount/exports/assembly.step $MRS_WORK/meshes
MUJOCO_GL=egl python docs/media/mrs-2026/scripts/render_twin.py 0 1170 $MRS_WORK/frames <run 3 trace.csv>
python docs/media/mrs-2026/scripts/composite.py <run3_mpzy.mp4> $MRS_WORK/frames piper_wrist_cameras_run3.mp4 300
python docs/media/mrs-2026/scripts/contact_sheet.py piper_wrist_cameras_run3.mp4 piper_wrist_cameras_run3_contact_sheet.jpg
python docs/media/mrs-2026/scripts/enclosure_compose.py <front still> <back still> enclosure_cameras.jpg enclosure_cameras_unlabeled.jpg
```

`render_twin.py` takes a range of frames, so four copies can share the 1170 frames. That took
about 7 minutes on a 4-core runner.
