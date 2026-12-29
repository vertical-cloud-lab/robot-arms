# Workflow 1.1 in the Digital Twin

Simulations of workflow 1.1's push into the clamp, run in the Digital Twin from PR #77
(branch `claude/issue-76-20261114-0436`, pinned at commit `2600668`). Nothing here talks to
the arm.

| File | What it does |
| --- | --- |
| `twin_setup.py` | Finds the twin: `$DIGITAL_TWIN_DIR`, then `../../Digital Twin` (where it will be once PR #77 merges), then `/tmp/dt/...`. If none of those exist, it prints the command that fetches the pinned copy. |
| `clamp_cell.py` | Workflow 1's test clamp in the twin, placed with settings.py's numbers: a wood block with two of the doser's snap clips, an empty auger, and the box at spot 1. |
| `push_compare.py` | Pushes the auger into the clips four ways (below). Writes `media/push_compare.gif`, `.png` and `.json`. |
| `render_paths.py` | `render_side_by_side(panels, out_gif, ...)`. Renders arm paths (piper_sdk joint angles against time) side by side at the same wall-clock time. The demo writes `media/render_demo.gif`. |

```bash
MUJOCO_GL=egl python push_compare.py      # ~30 s; --no-gif skips rendering, --help lists the options
MUJOCO_GL=egl python render_paths.py      # ~15 s
```

## The push comparison

Each run starts with the auger held where workflow 1 grips it, 170 mm from its black end with
the tool pointing down. The tube's axis starts 50 mm above the seats, and the arm pushes it
straight down at 24 mm/s.

- **Position control:** the twin's stiff joint impedance (`robot_piper.yaml` kp, kd) tracks
  a straight line down to the seated pose. There is no force limit, so it behaves like
  workflow 1's streamed MOVE J.
- **Impedance control:** τ = Jᵀ(K e − D v) + g(q), the law workflow 1.1 sends through
  piper_sdk's `JointMitCtrl`. K is set in a frame along the auger:
  - 500 N/m along the auger, 300 N/m across it, 2000 N/m vertically;
  - 3 N·m/rad in roll and yaw, 40 N·m/rad in pitch;
  - D = 2√K.

  The equilibrium point descends at 24 mm/s toward 15 mm below the seat, but its lead over the
  measured TCP is clamped to 20 N / K_z, so the spring never pushes harder than 20 N. The run
  ends "seated" once both clips hold the tube within 2 mm of their seats. It ends "blocked"
  once the equilibrium has sat on its clamp for 0.5 s, and then it backs off 10 mm.

Results at the current defaults (`media/push_compare.json` has the time series):

| Run | Control | Fault | Outcome | Peak force from the clamp |
| --- | --- | --- | --- | --- |
| A1 | position | 3 mm off across the clips | seated | 11.2 N |
| B1 | impedance | 3 mm off across the clips | seated at 2.23 s | 9.9 N |
| A2 | position | gear comes down on a clip | not seated: the gear sits on the clip's tips, J2 at its torque limit | 70.7 N |
| B2 | impedance | gear comes down on a clip | blocked at 1.44 s, backed off 10 mm | 21.2 N |

In the twin, a 3 mm offset doesn't separate the two modes. The clips' flared tips centre the
tube, and the twin's position mode gives way sideways enough that it seats too. The gear on
a clip does separate them: 71 N, still rising until J2 saturates, against 21 N followed by a
retreat. The GIF plays at half speed: frames are taken every 1/30 s of sim time and played at
15 fps.

## Calibration: three settings that differ from the twin's defaults

1. **Clips softened to 5 N each** (E = 837 MPa instead of 3000; `--clip-n 0` restores the
   twin's). The twin's clip comes from beam theory and needs ~18 N to push in, so both clips
   take 36 N.
   - The real arm's J2 current moves only about ±1 A during a push (PR #83's cycle tests),
     roughly 3 to 5 N at the TCP.
   - With the twin's clips, its position mode stalls 4 mm short of seating, at 36 N.
   - No push under a 20 N cap could ever seat them.
2. **Impedance pitch stiffness 40 N·m/rad, not 3** (`--pitch-k`). The grip is outside the
   clips, 41 mm and 131 mm from them. At 3 N·m/rad the far clip's force tilts the auger, and
   the far clip never seats: B1 is blocked with that clip 10 mm up, and a lined-up push (B0)
   fails the same way. **Workflow 1.1 needs high rotational stiffness about the across axis
   while it grips outside the clips.**
3. **The auger is welded to the wrist** (`--no-weld` uses finger friction only). The twin's
   sleeves are flat and hold only ~0.4 N·m of tilt (torsional friction), so the auger pivots in
   the fingers and the far clip stays 17 to 45 mm up. The real sleeves' recess holds the tube level.
   As a result, the twin never shows grip slip, which on the real arm shows up as the fingers
   being forced open (19.5 mm wider on the 10 Dec leg-9 jam).

## Caveats

- **Arm masses.** The twin's arm uses the URDF's masses, 2.4 kg in total, where the real arm
  weighs 4.2 kg. Gravity compensation is exact in the sim, and on the real arm it isn't.
- **Position mode is softer than the real arm's.** kp is 400 N·m/rad on J1 to J3 (120 and 60
  on the wrist). The real servo is stiffer, by about 5x at J5. A real position-mode push into
  an offset would press harder than A1 does here.
- **Clips.** Their stiffness comes from beam theory (PLA at 3000 MPa, the arm's root at 155°),
  softened here without any measurement. The clip arms that the gear lands on are rigid, so
  the twin never spreads or breaks a clip.
- **Contacts.** MuJoCo contacts are soft (solref 4 ms) and let geometry interpenetrate by a
  fraction of a millimetre. Forces spike for a few milliseconds as each clip snaps in.
- **What gets measured.** The forces here are the sim's ground truth. The real arm can only
  infer them from motor currents and joint lag.
