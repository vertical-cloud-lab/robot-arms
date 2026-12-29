# Print removal: the camera housing off the A1 mini's plate (issue 119)

Takes a finished print off the A1 mini's plate with the PiPER and sets it on the table. Built in
leg 1 of the lab campaign on [issue 119](https://github.com/vertical-cloud-lab/robot-arms/issues/119),
with no arm motion. **Only the housing has a safe grasp. The two clips stay on the plate**
(`pr_settings.py`, above `PARTS`, says why).

| File | What it is |
| --- | --- |
| `remove_parts.py` | The job: plans every move, checks it, then runs it one gated step at a time under the stop guard. `--plan`, `--dry-run` (simulated arm), `--go` (the real arm). |
| `pr_settings.py` | Every number: the plate and parts as the front camera measured them, the gripper, the joint rules, the keep-out boxes, the grasps, speeds and checks. |
| `pr_kin.py`, `pr_arm.py` | Kinematics and the clearance checks; streaming moves with the spike, stall and current checks. Adapted from the Powder-Doser Workflow (PR #83), which has run on the real arm. |
| `stop_guard.py`, `hb_receiver.py`, `campaign_watch.py` | The stop signal: the watcher on the runner, the heartbeat receiver on mpzy, the guard inside the motion program. |
| `parts_plate.json`, `front_camera_calibration.json` | The sliced parts (plate frame) and mpzy's front camera calibration (2026-12-04). |
| `render_sim.py` | Draws a trace from the front camera's calibrated viewpoint and close up. |
| `tests/` | The stop signal's tests: 15 on the runner against a stand-in GitHub, and the real path on mpzy (`mpzy_stop_test_2026-12-29.json`). `test_remove_parts.py` drives the whole program on the simulated arm through a refused shift, a shift, and backing out (~3 min). `shift_range_2026-12-29.json` is the check over the whole range of grasp shifts. |

## What it may and may not do

- It is the only arm script allowed over the bed. It goes over the bed only, and keeps
  the arm, the gripper and any part it carries away from keep-out boxes for the gantry
  (20 mm), toolhead (20 mm), Z column, screen, AMS lite and its tubes (25 mm), and the printer's
  base. It also keeps 15 mm above the plate, except the sleeves' tips while grasping (1.5 mm),
  5 mm above the table, 8 mm from parts still on the plate, and on the way in the sleeves stay
  6 mm from the part itself (its camera shelf and bosses). The boxes are deliberately
  oversized: placed with the nearer of the two plate fits, the gantry 11 mm lower than measured.
- The one limit it changes: J1 may go to −55 (the lab's window is −20..70) to reach the
  bed. J4 stays at 0, J5 at most 69, J6 inside −52..38 (the wrist camera's cable), at most 10 %
  speed (`MotionCtrl_2`), 8 deg/s in free space, 4 mm/s near the part, 3 mm/s lifting.
- Every path starts where the arm is (`follow()` refuses a jump of more than 1°). A spike
  (1 A in 0.5 s), a stall (3° behind) or, while gripping, a joint drawing 1 A more than before
  the move holds the arm and waits at the gate. Two tries at most per part.

## The stop signal

Stop means halt and hold with the motors on (the arm has no brakes), and never park, back out or
resume until Sterling replies in the thread and the stop is released on both ends.

- `campaign_watch.py` on the runner reads the motion comment's 👎 reactions every 2 s with
  conditional requests, and the `campaign-stop` label and new comments every 15 s. After every
  clean read it sends "ok" over SSH to `hb_receiver.py` on mpzy, which writes
  `/dev/shm/print_removal_heartbeat.json`.
- `stop_guard.py` checks that file every 20 ms inside `remove_parts.py`. It trips on a stop,
  or when the heartbeat is over 5 s old. Every motion command is also checked before it is
  sent. A killed watcher, a cancelled run, a dropped connection or GitHub being unreachable
  all stop the arm.
- Measured on mpzy against a simulated arm (`tests/mpzy_stop_test_2026-12-29.json`):
  - 👎 from GitHub: halted 0.6–1.7 s after it was added (worst case about 2.5 s).
  - Watcher killed: 0.25 s. Connection cut: 0.27 s.
  - Connection hung open: halted when the heartbeat reached 5.0 s old.

## Running it (leg 2)

On the runner (needs the session's GitHub token, `/tmp/.ghtok`, re-minted hourly):

```bash
python3 campaign_watch.py --thread 119 --comment <motion comment id> \
  --transport "ssh -o BatchMode=yes -o ServerAliveInterval=2 -o ServerAliveCountMax=2 $CAM2_PI_USERNAME@$CAM2_PI_HOSTNAME \"python3 -u 'print_removal/Print Removal/hb_receiver.py'\"" \
  --status /tmp/watch_status.json --log /tmp/watch.jsonl
```

On mpzy (the scripts are in `~/print_removal/`, the same layout as here). Start this only
once the watcher's heartbeat is flowing. It refuses to start without a heartbeat under 2 s
old:

```bash
cd ~/print_removal/"Print Removal"
python3 remove_parts.py --plan                       # the plan and its checks, about 30 s
~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python remove_parts.py --go
```

At each step it prints `WAITING at the gate` and holds. Look at fresh frames from both
cameras, then on mpzy write `echo 'go N' > /dev/shm/print_removal_go` to carry on, or
`echo park > /dev/shm/print_removal_go` to back out the way it came and park. At the step after
"above", `go N shift dx dy` moves the grasp if the frames show the gripper off the wall's line:
up to 10 mm in total, in any direction (plate frame), measured from the planned grasp, so a
second shift replaces the first rather than adding to it. It never turns the grasp. This is the
correction Sterling allowed without a new simulation (issue 119, 18:28 UTC on 2026-12-29: 10 mm
and 5°). `tests/shift_range_2026-12-29.json` has the checks over that whole range. The part is
re-planned and re-checked, the arm moves over, and the same step waits again under the next
step number.

The steps:

1. A 10° turn of the base and back, in free space.
2. Above the housing: over the empty plate in front of it, sleeves open 58 mm.
3. Down in front of it, tips 12 mm above the plate. Then along its wall with a sleeve on each
   side, without touching.
4. Grip: close to a 10 mm gap, squeezing at 1.5 (about 12 N).
5. Rock the wrist 2° each way, lift 12 mm at 3 mm/s, then back out the way it came.
6. Up, carry it round, set it down with its lowest point 4 mm above the table, let go. From the
   grip on, the tool keeps the grasp's pitch, so the housing stays upright: within 1.4° on the
   lift and 0.3° from the carry on.
7. Back to READY and park on the rest, motors off.

## Rebuilding the video

```bash
python3 remove_parts.py --dry-run --no-gate --trace /tmp/trace.json
MUJOCO_GL=egl python3 render_sim.py /tmp/trace.json sim.mp4 --gif sim.gif \
  --twin "<PR 77's branch>/PiPER Sandbox Scripts/Digital Twin"
```
