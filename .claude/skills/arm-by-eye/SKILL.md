---
name: arm-by-eye
description: Do a hands-on job with the PiPER arm by eye, in small camera-checked steps (take prints off the A1 mini's plate, push, sweep, pick up or set down a part). Use whenever a request asks the real arm to move something, and update it at the end of the run.
---

# Working the PiPER by eye

Look, make one small move, look again. This got everything off the A1 mini's plate on 2026-12-30.
The long plans and simulations before it mostly ended with the arm parked and the part still there.

**The aim is to finish the job.** A miss is normal: change one thing and try again.

## Before the 👍 (aim for 10 minutes)

1. Check that mpzy and the arm are free, the printer is idle, and both streams are live and current.
   Take fresh frames. If the job is already done, say so and leave the arm off.
2. Compare the scripts on mpzy with main (sha256) and copy over what differs.
3. On mpzy and eufi, `touch /tmp/picam-hold-broadcast` so the stream links don't change. Repeat hourly.
4. Post a **new, short** comment tagging the person who asked: both stream links, what you'll do in
   a line or two, 👍 to go, 👎 to stop.
5. Start the watcher on that comment and check that its heartbeat reaches mpzy.

Their 👍 means they're watching and the workspace is clear. It's the only approval needed. **After it, keep
going without asking between steps.**

Commands, the watcher and how to start `jog.py`:
[Print Removal README](../../../PiPER%20Sandbox%20Scripts/Print%20Removal/README.md).
Camera and printer helpers: [campaign/tools](../../../campaign/tools/README.md).

## Limits that don't change

- 10 % speed, 1.5 N m grip, the joint limits and the keep-out boxes. `jog.py` enforces them. Don't loosen
  them to finish a job.
- Stop means halt and hold with the motors on: the arm has no brakes. After a person's stop, wait
  for that person.
- Always end parked, relay off and `can0` down, and check it. Leave time for that before the job's 6 h limit.

## What not to add

- **No simulation, new code or video** unless the by-eye tries have failed or the job can't be done without
  it. A simulation can go in a separate run on PR 77 while this one carries on.
- **No repeat of the stop tests** unless `jog.py`, `pr_arm.py`, `stop_guard.py`, `campaign_watch.py` or
  `hb_receiver.py` changed. Otherwise the heartbeat check is enough.
- **No parking to ask or retune.** These are not reasons to stop: a miss, a refused move, a false touch, a
  current ceiling reached on a long reach, or a short GitHub drop (it resumes by itself).

Do stop for: a person in view, a 👎 or a stop comment, contact with anything other than the part and the
plate, a held part slipping, or the sensible options running out. Then say what you tried and what's next.

## What works

- **Find the plate by touch first.** It's about 8.2 mm below the arm's model. Use `touch 10 1.0`, then
  `plateat`. Light contact with the plate is fine. Real contact is J2 and J3's settled currents falling
  together. Contact 6–7 mm over the model with no current change is J2 friction: go on, or touch elsewhere.
- **Sweep at constant height toward the front edge (−Y).** Start on bare plate behind the part and go past the
  edge, up to 80 mm a stroke. Try a few XY lanes.
- **Aim the sleeves' lowest corner, not the TCP.** With J6 at +10 it's about 28 mm toward +X and 15 mm toward −Y
  of the TCP, and the bottom rises about 2 mm for every 11 mm away from it. Thin parts need that corner.
- **Use a held part for reach.** The housing, held by its end block at 1.5 N m, got 96 mm past the sleeves into a
  corner they can't reach. Hooking a ring and drawing it out beat pushing.
- **To pick up a part,** open wide in front of it, slide along it, close in stages, then lift a few mm and look.
  Set it down at the pitch you picked it up at, and `target` it before lifting the open sleeves away.
- **Look with the printer's camera,** with the arm lifted 25–30 mm. Lower than that, the wrist blocks its view.
- **If a long move holds partway while gripping,** send it again from where it stopped.

## What doesn't

- **Sweeping toward +X.** It pushed a clip into the back corner by the Z column, out of the sleeves' reach.
- **Working low over the plate from the model alone.** Two sessions swept right over the clips.
- **Gripping a 10 mm tall clip.** Push it instead.
- **Batches of commands near a part.** Send one at a time, and look at each result.

## For a new print

`jog.py` still checks against the 2026-12-29 print. Say `gone clip1` and `gone clip2` once they're off, and
`housing x y yaw` if the housing has moved. Other parts aren't in its checks: watch them by camera, or
add them to `parts_plate.json` if they're tall.

## At the end of every run: update this file

If the run learned something, put it in this file on the run's branch, in the same pull request:

- **Replace or sharpen a line instead of adding one.** Keep the file under 120 lines.
- Delete advice that turned out wrong. Don't add a check because of a single miss.
- The story of the run, its logs and any files changed on mpzy go in
  [HISTORY.md](../../../PiPER%20Sandbox%20Scripts/Print%20Removal/HISTORY.md), in 15 lines or fewer, not here or in
  `CLAUDE.md`.
- Reply with before and after pictures, what worked and what didn't.
