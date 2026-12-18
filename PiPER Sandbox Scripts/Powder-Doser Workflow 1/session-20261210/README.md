# 2026-12-10: the spike check, and the first auger in the box

Chris Policky was at the table and the E-stop, with the workspace clear
([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)). He asked for the arm's own
limits in place of the script's current limits, and a check for current spikes where nothing
should touch the arm. This session built that check, measured the real arm's currents, and ran
one full pick and place with it. **Run 5 put the auger in the box: grade A**, the first
autonomous run to do so.

## What ran

| Time (UTC) | What | Result |
|---|---|---|
| 21:02 | One still from mpzy's camera (read-only) | The clamp, found by tag 12, was 0.2 mm from where it was on 4 Dec; the box 2 mm. The camera hasn't moved. [`images/cell_2102utc.jpg`](images/cell_2102utc.jpg) |
| 21:07 | [`arm_limits.py`](../arm_limits.py): the arm powered with its motors off, read, powered down | Collision protection **on, level 1 on every joint** (0 = off, 1 = the most sensitive of 8). No driver flags; drivers 23 °C, motors 21 °C. |
| 21:15–21:17 | **Free moves only** (`--until above`): rise, above the auger, open, a still, straight up, READY, park | Nothing tripped. The biggest jump in any joint's current was 0.32 A. [`traces/free_moves.csv`](traces/free_moves.csv), [`free_moves.png`](free_moves.png) |
| 21:21–21:23 | **Run 5, spot 1**: the full pick and place | **A**, 71 s. The auger came out of the clips and lies in the box. [`traces/run05.csv`](traces/run05.csv), [`run05.png`](run05.png) |
| 22:03–22:05 | **Run 6, spot 1**: gripped by the white end, the gear between the clips, as in the powder doser | **A**, 81 s. [`white-end/`](white-end/README.md) |
| 22:47–22:49 | **Run 7, spot 1**: let go 10 mm closer to tag 49 (`RELEASE_SHIFT_MM`), as run 6's black end hadn't gone all the way into the box | **A**, 80 s; the black end went in. [`run7/`](run7/README.md) |
| 23:25–23:27 | **Back to the clips**: picked up out of the box by the white end and pushed into the clips (`--from-box`), the grasp 10 mm further from the thread and 10 mm closer to the arm | **A**, 74 s. [`back-to-clips/`](back-to-clips/README.md) |

Both moved with the spike check at 1.5/2/2/1.5/2/1.5 A (J1–J6). After them, `SPIKE_A` became
1 A on every joint. Against 1 A, neither run would have tripped (the plots).

## Run 5

![Run 5's currents](run05.png)

| | Before | After |
|---|---|---|
| | ![](images/spot1_run05_before.jpg) | ![](images/spot1_run05_after.jpg) |

- **The grip:** closed at 36.1 mm (35.1 mm shut on nothing), eased to 39.8 mm for the pull,
  and closed again at 36.1 mm after it.
- **The squeeze loads the wrist.** Just after the close, J5 drew −4.7 A and J4 −2.2 A, and
  easing off 3 mm only took J5 to −4.5 A. The clips hold the tube still, so the closing fingers
  push on the wrist.
- **The pull** (no spike check, no current limit from the script): J2 peaked at −3.2 A about
  1.5 s in (2.5 mm up), then J5 at −5.0 A and J4 at −2.0 A about 2.4–2.8 s in (9–12 mm up).
  The wrist's load then eased off as the auger slid out of the clips. By 25 mm up (4.6 s in)
  every current was down to the carry's level. The old fixed limits (J5 4.5 A, J4 2 A) would
  have stopped this pull, as they stopped runs 3 and 4.
- **Every other move** had jumps of at most 0.37 A (J3, coming down to the auger).

## Jumps on the moves the spike check watches

The biggest jump (A) per move, from run 5's trace: the middle of the last 3 readings against
the middle of the half second before them, as `arm.jumps()` computes it. The pull isn't
watched; it's shown for comparison.

| Move | J1 | J2 | J3 | J4 | J5 | J6 |
|---|---|---|---|---|---|---|
| above the auger | 0.20 | 0.24 | 0.23 | 0.07 | 0.28 | 0.21 |
| down | 0.01 | 0.30 | 0.02 | 0.02 | 0.09 | 0.09 |
| down to the auger | 0.03 | 0.28 | 0.37 | 0.06 | 0.33 | 0.06 |
| *pull out of the clips* | *0.18* | *0.62* | *0.74* | *0.73* | *1.02* | *0.17* |
| lift | 0.01 | 0.23 | 0.32 | 0.04 | 0.28 | 0.09 |
| carry to the box | 0.16 | 0.28 | 0.24 | 0.07 | 0.15 | 0.20 |
| lower into the box | 0.03 | 0.25 | 0.35 | 0.05 | 0.28 | 0.06 |
| rise from the box | 0.03 | 0.25 | 0.36 | 0.04 | 0.18 | 0.12 |
| to READY | 0.20 | 0.25 | 0.23 | 0.06 | 0.34 | 0.24 |

Over all the watched moves (1,740 readings at about 48 a second), the 99th percentile was
0.16–0.30 A on J1–J3, J5 and J6, and 0.05 A on J4.

## Files

- [`results.csv`](results.csv): runs 5 and 6, as `auger_test.py` wrote them.
- [`currents.csv`](currents.csv): each move's highest current and biggest jump, for both
  sessions (the free-moves test is run `5-practice`).
- [`traces/`](traces/): every reading of every move, about 48 a second.
- [`logs/`](logs/): both sessions' output, from `arm_power.py run`.
- [`images/`](images/): the stills, 1600 px with the tags outlined.

The wrist cameras (the gripper Pi, `76zj`) were offline. Its SD card needs reformatting
(Chris, 21:10), so today's tests go without them.
