# Print removal: prints off the A1 mini's plate with the PiPER (issue 119)

Takes finished prints off the A1 mini's plate with the PiPER. On 2026-12-30 it got everything off the plate:
the housing, both clips and a loose strip.

- **How to do a job like this:** the [arm-by-eye skill](../../.claude/skills/arm-by-eye/SKILL.md). Start there.
- **What happened on each run:** [HISTORY.md](HISTORY.md).
- **This file:** the programs and their commands. `jog.py`, one small move at a time, is the one to use.
  `remove_parts.py`, which plans the whole job first, never got a part off the plate.

| File | What it is |
| --- | --- |
| `jog.py`, `jogcmd.py` | The arm by eye: `jog.py` holds the arm and runs one checked move at a time; `jogcmd.py "<command>"` numbers a command, sends it and prints the result. |
| `remove_parts.py` | The older way: the whole job in one program. It plans every move, checks it, then runs it one gated step at a time under the stop guard. `--plan`, `--dry-run` (simulated arm), `--go` (the real arm). |
| `pr_settings.py` | Every number: the plate and parts as the front camera measured them, the gripper, the joint rules, the keep-out boxes, the grasps, speeds and checks. |
| `pr_kin.py`, `pr_arm.py` | Kinematics and the clearance checks; streaming moves with the spike, stall and current checks. Adapted from the Powder-Doser Workflow (PR #83), which has run on the real arm. |
| `stop_guard.py`, `hb_receiver.py`, `campaign_watch.py` | The stop signal: the watcher on the runner, the heartbeat receiver on mpzy, the guard inside the motion program. |
| `parts_plate.json`, `front_camera_calibration.json` | The sliced parts (plate frame) and mpzy's front camera calibration (2026-12-04). |
| `render_sim.py` | Draws a trace from the front camera's calibrated viewpoint and close up. |
| `tests/` | The stop signal's tests: 18 on the runner against a stand-in GitHub, and the real path on mpzy (`mpzy_stop_test_2026-12-29.json`). `test_remove_parts.py` drives the whole program on the simulated arm through refused shifts (too far, and one that fails the J5 limit), a shift and backing out, and through a missed grip (`sim_miss.py`: nothing between the sleeves), about 6 min. `shift_range_2026-12-29.json` is the check over the whole range of grasp shifts. |

## What it may and may not do

- `jog.py` and `remove_parts.py` are the only arm scripts allowed over the bed. They go over the bed only, and keep
  the arm, the gripper and any part it carries away from keep-out boxes for the gantry
  (20 mm), toolhead (20 mm), Z column, screen, AMS lite and its tubes (25 mm), and the printer's
  base. They also keep 15 mm above the plate, except the sleeves' tips while grasping (1.5 mm),
  5 mm above the table, 8 mm from parts still on the plate, and on the way in the sleeves stay
  6 mm from the part itself (its camera shelf and bosses). The boxes are deliberately
  oversized: placed with the nearer of the two plate fits, the gantry 11 mm lower than measured.
- The one limit they change: J1 may go to −55 (the lab's window is −20..70) to reach the
  bed. J4 stays at 0, J5 at most 69, J6 inside −52..38 (the wrist camera's cable), at most 10 %
  speed (`MotionCtrl_2`), 8 deg/s in free space, 4 mm/s near the part, 3 mm/s lifting.
- Every path starts where the arm is (`follow()` refuses a jump of more than 1°). A spike
  (1 A in 0.5 s), a stall (3° behind) or, while gripping, a joint drawing 1 A more than before
  the move holds the arm and waits at the gate. `remove_parts.py` allows two tries per part;
  `jog.py` has no such cap.

## The stop signal

Stop means halt and hold with the motors on (the arm has no brakes), and never park, back out or
resume until a person replies in the thread and the stop is released on both ends. The one exception:
a stop caused only by GitHub not answering, or by the link dropping, clears by itself if both work again
within 2 minutes and nobody has asked for a stop.

- `campaign_watch.py` on the runner reads the motion comment's 👎 reactions every 2 s with
  conditional requests, and the `campaign-stop` label and new comments every 15 s. After every
  clean read it sends "ok" over SSH to `hb_receiver.py` on mpzy, which writes
  `/dev/shm/print_removal_heartbeat.json`.
- A new comment stops the arm only if it asks to stop or wait, meaning it contains stop, wait,
  hold, pause, halt, don't, hands off or a similar word, or 🛑 or ✋. The full list is
  deliberately broad: it is `STOP_PHRASES` and `STOP_SYMBOLS` in `campaign_watch.py`. Edited
  comments are checked again. Any other comment is only logged. The bot's own comments, and
  comments from before the watcher started, are ignored.
- `stop_guard.py` checks that file every 20 ms inside `remove_parts.py`. It trips on a stop,
  or when the heartbeat is over 5 s old. Every motion command is also checked before it is
  sent. A killed watcher, a cancelled run, a dropped connection or GitHub being unreachable
  all stop the arm.
- Measured on mpzy against a simulated arm (`tests/mpzy_stop_test_2026-12-29.json`):
  - 👎 from GitHub: halted 0.6–1.7 s after it was added (worst case about 2.5 s).
  - Watcher killed: 0.25 s. Connection cut: 0.27 s.
  - Connection hung open: halted when the heartbeat reached 5.0 s old.

## Running it: the watcher, and `remove_parts.py`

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
4. Grip: close toward a 0.5 mm gap, squeezing at 1.5 (about 12 N), so the wall stops the
   sleeves. It counts as a grip only if the gripper then reads at least 40 % of that effort.
5. Rock the wrist 2° each way, lift 12 mm at 3 mm/s, then back out the way it came.
6. Up, carry it round, set it down with its lowest point 4 mm above the table, let go. From the
   grip on, the tool keeps the grasp's pitch, so the housing stays upright: within 1.4° on the
   lift and 0.3° from the carry on.
7. Back to READY and park on the rest, motors off.

## By eye, one move at a time: `jog.py` (2026-12-30)

After leg 2, Sterling asked for the housing to be taken off by eye instead: look, move a little,
look again, with no plan or simulation up front. `jog.py` does that. It rises to READY, then
holds the arm and runs one command at a time from `/dev/shm/print_removal_jog`, each line
numbered one more than the last. After each one it writes the arm's state to
`/dev/shm/print_removal_jog_status.json`: joints, TCP, the sleeves' lowest tip over the plate,
the gripper's reading, gap and effort, and the move's peak currents.

| Command | What it does |
| --- | --- |
| `N rel dx dy dz` / `N prel dX dY dZ` | A straight line of the TCP, arm frame / plate axes, mm; J6 and the tool's pitch held |
| `N pitch d` | Tilts the tool d° about the TCP (negative is steeper) |
| `N joint J d` | One joint (1, 2, 3, 5 or 6) by d° |
| `N to x y z [j6]` / `N pto X Y Z [j6]` | Joint-interpolated to a TCP point, arm / plate frame; not near the plate |
| `N ready`, `N park` | Back to READY; from READY, onto the rest with the motors off (then it exits) |
| `N grip READING EFFORT`, `N open READING` | The gripper, at most 1.5 N m. A grip that reads at least 40 % of its effort counts as holding. From then on, moves use the current ceiling instead of the spike check, and the part's mesh moves with the tool in the checks |
| `N target NAME` | What the sleeves may touch: `clip1`, `clip2`, `both`, `housing` or `none`. Needed before `push` and `sweep` |
| `N touch DOWN [STEP]` | Straight down in steps of at most 1 mm (0.5 by default) until it feels contact, then up 2 mm. At most 10 mm a command |
| `N plateat H` | Where touch found the plate, in mm from the model (about -8.2). Sweeps may then go down to H + 0.5 |
| `N sweep dX dY` | A stroke of up to 80 mm along the plate at constant height, plate axes |
| `N push dX dY` | A gentle push of up to 10 mm, plate axes; stops if the part doesn't give |
| `N moved clip1 dX dY`, `N gone clip1` | Where a clip is now, as a shift from where it was printed; or that it's off the plate |
| `N housing x y yaw` | Where the housing stands on the table, arm frame |
| `N status`, `N release` | Read only; clear the guard's latch after a stop, once the heartbeat is ok again |

Every move is checked pose by pose before it's sent: the joint limits (J6 −52..38), the keep-out
boxes, the table, the clips and the plate. The housing on the table is
a keep-out, and its mesh is checked with the tool while it's held. Near the plate (the sleeves' lowest tip under 60 mm over it) a
move is at most 10 mm and 5°. The stop signal is the same as `remove_parts.py`'s.

```bash
# runner: the watcher, detached so no session time limit can kill it (it uses the job's token)
setsid nohup python3 -u campaign_watch.py --thread 119 --comment <motion comment> --transport "<ssh … hb_receiver.py>" … &
# mpzy
cd ~/print_removal/"Print Removal"
setsid nohup ~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python jog.py --go > /tmp/jog_run.log 2>&1 &
echo "1 status" > /dev/shm/print_removal_jog
```

`python3 jog.py --dry-run` runs it on the simulated arm (`grip` takes a third number there, the
width of a simulated part). The real 👎 path through mpzy halted a simulated arm under `jog.py`
0.8–1.3 s after the reaction was added (2026-12-30 00:46 UTC).

## Rebuilding the video

```bash
python3 remove_parts.py --dry-run --no-gate --trace /tmp/trace.json
MUJOCO_GL=egl python3 render_sim.py /tmp/trace.json sim.mp4 --gif sim.gif \
  --twin "<PR 77's branch>/PiPER Sandbox Scripts/Digital Twin"
```
