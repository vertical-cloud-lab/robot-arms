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
6. While you wait, read every new comment since your last check. Use the exact time of that check, not a
   rounded one: a request at 19:44 was missed by a query from 19:45. Requests often ask for numbers first.

Their 👍 means they're watching and the workspace is clear. It's the only approval needed. **After it, keep
going without asking between steps.** In an `unattended` campaign there's no 👍: follow `docs/lab-campaign.md`.

Commands, the watcher, `jog.py`: [Print Removal README](../../../PiPER%20Sandbox%20Scripts/Print%20Removal/README.md).
Camera and printer helpers: [campaign/tools](../../../campaign/tools/README.md).

## Limits that don't change

- 10 % speed, 1.5 N m grip, the joint limits and the keep-out boxes. `jog.py` enforces them. Don't loosen
  them to finish a job.
- Stop means halt and hold with the motors on: the arm has no brakes. After a person's stop, wait
  for that person. A halted `jog.py` holds for hours: a `status` reads fresh joints, and a new motion comment,
  a watcher on it, `release` and `park` bring it down (11 h at READY, 2027-01-01).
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

- **Find the plate by touch first.** It's 5–8 mm below the arm's model all over (−8.2 at the front-left corner, −5 to
  −6.7 elsewhere; readings near +3 were gear tops), so model heights (a grip height too) come out that much high. Parts sit away
  from their slicer spot in jog's frame: the scraper sliced at (90, 62) was gripped at jog (44, 38). Find them by camera. Use `touch 10 1.0`, then
  `plateat`. Light contact with the plate is fine. Real contact is J2 and J3's settled currents falling
  together. Contact 6–7 mm over the model with no current change is J2 friction: go on, or touch elsewhere.
- **Sweep at constant height toward the front edge (−Y).** Start on bare plate behind the part and go past the
  edge, up to 80 mm a stroke. Try a few XY lanes. To get behind a part mid-plate, lower the pitch to about −61°
  (`pitch` up from `pto`'s −72°) or the toolhead keep-out stops the wrist. If `touch` meets something about the
  part's height over the plate, the corner is on the part: lift, go 3 mm further back and touch again. The
  sweep's path dips below the start, so lift 3–4 mm after `plateat` if it's refused.
- **Aim the part of the sleeves that pushes, not the TCP.** Thin parts need the lowest corner: with J6 at +10 it's
  about 28 mm +X and 15 mm −Y of the TCP, rising 2 mm per 11 mm away. For 12 mm pinions at J6 2°, pitch −60: lane
  TCP X ≈ part X − 70 (−75 to −80 near plate X 28), lowered at part Y − 11 to − 14; each stroke carries it 10–40 mm.
  **A part that holds J4 or J5 on −Y strokes is stuck down**: from its −X side, `push 10 0` (J2/J3 take that load; it
  freed one pinion). **If that holds too, stop: the sheet slides, not the part** (5 mm, 2027-01-02; see the printer camera).
- **Use a held part for reach, not depth.** The housing, held by its end block at 1.5 N m, got 96 mm past the
  sleeves into a corner they can't reach. Hooking a ring and drawing it out beat pushing. But the keep-out floor
  (about −10 mm from the model over the plate) applies to a held part too, so it can't get lower than the sleeves.
- **A printed tool can reach lower,** because `jog.py` doesn't model it. Before asking for the 👍, work out by hand
  how far it hangs below the sleeves, the lowest TCP you'll command, and its clearance from the printer's base
  (top 20 mm below the plate, front face at plate Y −60). Then measure it after gripping. Print it upright, grip end
  up. Far out on the plate the tool tilts only to about −73° (J5's limit), so plan for that. Hold it at its design
  pitch, or its foot tilts: at −67.5° instead of −71.3° only one end touched, and three strokes missed the strand
  that one stroke took off after `pitch -4` (2027-01-01). A narrow-based tool
  tips over when a sleeve catches it (2026-12-31): give it a wide foot and a round bar the sleeves were made for
  (`campaign/pinion/scraper2/`). A tipped tool lying on the plate sweeps off like a part.
- **To pick up a part,** open wide in front of it, slide along it, close in stages, then lift a few mm and look.
  Set it down at the pitch you picked it up at, and `target` it before lifting the open sleeves away. **Before
  `ready`, get the sleeves clear of the part's top by the model**: `ready` is a long joint move, and after a 30 mm
  lift the open sleeves were still around the scraper's bar and knocked it over (2027-01-01). A clear table
  spot the arm reaches with a held tool: arm (131, −87), between the printer's screen and the arm's base.
- **Look with the printer's camera,** with the arm lifted 25–30 mm. Lower than that, the wrist blocks its view.
  It rides on the gantry and looks toward −X *and* −Y (image x ≈ −4.3·ΔX + 6.8·ΔY px per mm near the gripper),
  so it misjudges Y badly: it put the first grip 60 mm off. Check on the cell cameras: the front one's left/right
  is plate X, the back one's is roughly plate Y. The front Pi's still can be a minute old: take frames with
  `frames.py --after` set to when the move finished.
- **If a long move holds partway while gripping,** send it again from where it stopped.

## What doesn't

- **Sweeping toward +X** (a 10 mm `push` to free a part is fine). It pushed a clip into the back corner by the Z column.
- **Working low over the plate from the model alone.** Two sessions swept right over the clips.
- **Gripping a 10 mm tall clip** (push it instead), or **batches of commands near a part** (send one, look).

## For a new print

- **Keep the edge prime line off the plate.** At the front edge the plate is at the keep-out floor, so the sleeves
  and a held part both pass over the start G-code's "extrude cali test" line (X 68–113, Y −2.5). Replace it with the
  same extrusion at the purge spot (X −13.5, Z 10), end its wipe off the plate (at X 0 it left a blob), and send
  with flow calibration off (its line is at Y −4). Pack the file G-code-only, like a Studio export, so the GUI sends
  it as is. Several parts to a plate: 40 mm apart in rows along X, front row swept first; 30 mm apart, an off-centre
  hit slid one into the next and they jammed (2027-01-02). Examples: `campaign/pinion/round2/`, `…/batch/`.

`jog.py` still checks against the 2026-12-29 print: say `gone clip1`, `gone clip2`, and `housing x y yaw` if it moved.
Other parts aren't in its checks: watch them by camera, or add them to `parts_plate.json` if they're tall.

## At the end of every run: update this file

If the run learned something, put it in this file on the run's branch, in the same pull request:

- **Replace or sharpen a line instead of adding one.** Keep the file under 120 lines.
- Delete advice that turned out wrong. Don't add a check because of a single miss.
- The story of the run, its logs and any files changed on mpzy go in
  [HISTORY.md](../../../PiPER%20Sandbox%20Scripts/Print%20Removal/HISTORY.md), in 15 lines or fewer, not here or in
  `CLAUDE.md`.
- Reply with before and after pictures, what worked and what didn't.
