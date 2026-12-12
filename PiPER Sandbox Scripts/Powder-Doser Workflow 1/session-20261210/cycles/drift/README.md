# Why the auger crept toward the camera's clip in the first cycle test

Clayton Blodgett (PR #83, 2026-12-11 00:10 UTC): after each drop in the box, the arm rose and
moved a few millimetres toward tag 37; over the cycles the auger moved further and further from
tag 37, until its gear got in the way of the clip nearer the camera, after about 6 iterations.

Measured from the session's video (on mpzy, see [`../README.md`](../README.md)) with
[`measure_drift.py`](measure_drift.py). Nothing on the arm or the Pis changed for this.

## What the video shows

The auger's black/white edge (where the black tube meets the white part), half a second after each
leg ended, with the arm risen and waiting:

| Leg | The auger is in | Edge (mm) | Change since the last time there |
|---|---|---|---|
| (start) | the clips | −31.8 | |
| 1 out | the box | +32.2 | |
| 2 in | the clips | −37.8 | −6.0 |
| 3 out | the box | +39.5 | +7.3 |
| 4 in | the clips | −47.8 | −10.0 |
| 5 out | the box | +49.0 | +9.5 |
| 6 in | the clips | −57.0 | −9.2 |
| 7 out | the box | +55.0 | +6.0 |
| 8 in | the clips | about −68, crooked on the clip | about −11 |
| 9 out | (nothing in the box) | | |

In the box, + is toward tag 49; in the clips, − is toward the camera (the auger's white end).
(start) is a frame at 23:55:55 UTC, before leg 1. The table is [`../drift.csv`](../drift.csv).

- **About 8 mm a cycle, always the same way:** 7.6 mm a cycle toward tag 49 in the box, 9 mm a
  cycle toward the camera in the clips. The box and the clamp didn't move (their tags sit on the
  same pixels in every frame).
- **Leg 8's push came down on the clip.** It peaked at J2 4.6 A, J4 1.9 A and J5 4.4 A; pushes
  1–3 peaked at 2.4–2.6, 0.6–0.7 and 0.9–1.0. Leg 9's fingers then stopped at 57.3 mm (37.4–37.9
  on the tube every other time) and closed to 36.2 mm, empty, after the pull.

![The box after each drop](box_drops.jpg)

*The box after drops 1–4. White: drop 1's edge. Red: this drop's.*

![The clips after each push](clips_pushes.jpg)

*The clips at the start and after pushes 1–4. White: the start's edge. Red: this push's.*

## Why

- **The arm let go in one place and picked up in another.** In the box the fingers let go 55 mm
  along the box from its middle (`RELEASE_SHIFT_MM` 10 + the grip's 45 mm), then went back down
  at 48 mm (`AUGER_IN_BOX_MM` 3 + 45): **7 mm toward tag 37**, the move Clayton saw. `AUGER_IN_BOX_MM`
  came from run 7's after still, where the auger seemed to land ~7 mm back from where it was let go.
- **In this test it landed where it was let go.** The gear lands right under where it was held
  ([`held_vs_landed.jpg`](held_vs_landed.jpg), drops 1 and 4), and the creep per cycle (7.6 mm in
  the box) is the 7 mm move plus about half a millimetre.
- **So each pick in the box gripped the auger 7 mm nearer its black end.** The clamp and the box
  are always at the same place, so the auger itself moved 7 mm toward its white end: toward the
  camera in the clips, toward tag 49 in the box. Nothing in the loop pushes it back, so it adds
  up. The gear has about 35 mm to each clip (mpzy's still of 21:51 UTC: gear 78–88 mm from the
  black end, clips at 34–44 and 124–134). Push 3 went in 25 mm toward the camera from where the
  auger started; push 4, about 36 mm, came down on the clip.
- **What's left, about 1 mm a cycle, is too small to pin on anything from this video:** a slip in
  the fingers during the pull, the push, or the measurement (the clamp is found from one tag).

![Held and landed](held_vs_landed.jpg)

*Drops 1 and 4: the auger held 1.2 s before the fingers open, and 0.6 s after they did. It lands
where it was held. By drop 4 the fingers hold it right at its black/white edge, about 20 mm nearer
the black end than in drop 1, and its white tip lands on tag 49's end block.*

## What changed for the next try

- **`AUGER_IN_BOX_MM = RELEASE_SHIFT_MM`** (`settings.py`): the fingers go back down where they let
  go, so the grip stays where it was. In the plans for all three spots the pick is now within
  0.01 mm of the release along the box (it was 6.99 mm toward tag 37).
- **`cycle_test.py` stops at the first sign of a jam,** backs up and parks:
  - the fingers close more than `GRIP_TOLERANCE_MM` (6 mm) wider than they did on the tube in leg 1
    (leg 9: 57.3 against 37.5). The old check compared with `TUBE_READING`, 70.6 mm, so it never
    tripped;
  - a push into the clips needs more than `PUSH_EXTRA_A` (1.5 A) over the first push on any joint
    (leg 8: J2 +2.2 A, J5 +3.4 A; pushes 2 and 3 were within 0.2 A of push 1).
- **The simulator** now leaves the auger wherever along the clips it was pushed in (it used to snap
  it back to the middle, which hid any creep), lets it land where it's let go, and holds it the
  10 mm off that `RELEASE_SHIFT_MM` makes up for. A push more than 30 mm off leaves it jammed on a clip.
