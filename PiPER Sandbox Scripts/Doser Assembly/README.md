# Doser Assembly: the motor and clip steps on the real arm

`clip_step.py` has the PiPER put a printed motor clip onto the doser's motor wall. This is
step 3 of the build plan in [PR #95](https://github.com/vertical-cloud-lab/robot-arms/pull/95)
(`plan_dfa()` in `bom/station-concept/animate_station.py`). It runs on
[PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)'s arm code in
`../Powder-Doser Workflow 1/`, which it uses without changing anything. That code powers the
arm up from its rest, checks every pose before the arm moves, stops on a jam, and parks.

What this folder adds is **teach mode**. You nudge the arm from the keyboard until the fingers
are exactly where they should be, as little as 0.1 mm at a time, and save that pose. A run
then sends the arm back to the saved joint angles. Arms go back to angles they have already
been at much more precisely than they reach a point worked out from a model. In PR #83 the
worked-out positions were about 1 cm off until a measured correction.

**Added for Monday (21 Dec, PR #95's [Monday runbook](https://github.com/vertical-cloud-lab/robot-arms/tree/claude/issue-94-20261201-2147/bom/station-concept/monday)):**

- **The motor step** (`motor_step.py`): the arm takes the NEMA-11 from its printed cradle and lets
  it go into the plate, taught and replayed exactly as the clip is. See [The motor step](#the-motor-step).
- **One line picks the deck.** `DECK` in `clip_settings.py` (`"C"`, `"A"` or `"B"`) sets every
  number that changes between Monday's decks. See [Decks](#decks-one-line).
- **Deck C's clip is pressed on while still held** (`PRESS_HELD`), in place of the
  `EASE_MM = -22` workaround.
- **The way down never climbs.** The slow last part of a descent used to start
  `SLOW_LAST_MM` over the target even when the travel height was lower. It then climbed 3 mm before
  the let-go, which J5 can't do on deck A. Now it starts at the travel height in that case.
- **`k` (check) lifts no higher than the travel height**, for the same reason.

**Nothing in this folder has moved the real arm yet.** Everything below ran against a simulated
arm (`--dry-run`); see [Dry run](#dry-run-2026-12-17) and, for the motor step and Monday's decks,
[Dry runs (2026-12-21)](#dry-runs-2026-12-21).

## One run

1. **Pick.** From READY to above the clip rack, open, straight down onto `clip_pick` (the saved
   angles), close on the clip's tab, and lift it off its rib. If the fingers close more than
   1.5 mm past the reading saved at teaching, they missed the tab, and the run stops before
   lifting.
2. **Carry.** Across at the travel height (88 mm), then straight down onto `clip_release`,
   where the clip's legs are 0.1 mm over the wall's top.
3. **Let go.** Ease the fingers 0.5 mm a side. The clip drops onto the wall's lead-ins, which
   keep it upright. On deck C (`PRESS_HELD`) it isn't let go: the fingers keep holding the fin
   through the press, which puts it on from the fingers (PR #95's `held_press.py`).
4. **Press.** Straight down 15.7 mm. The fingers' ends push the clip on until its barbs snap
   into their grooves. This is the one move that is meant to push. It stops if any joint's
   current rises more than 2 A over what it was just before.
5. **Leave.** Open, straight up, back to READY.
6. **Grade.** The script suggests a grade, and you press Enter to accept it or type another
   letter and a note. **A**: on and snapped. **B**: let go onto the wall, not pressed home.
   **C**: picked up, not let go onto the wall (tipped or fell). **D**: not picked up.
   **F**: stopped (a snag, a fault, no safe plan). It suggests A when the press got within 0.5 mm
   of seated: 15.1 mm down for a clip that was let go, 14.1 mm for one held through the press
   (deck C), since a held clip moves from the press's first millimetre.

Every move near the clip keeps the gripper pointing straight down, so the clip goes onto the
wall square.

## On the arm Pi (mpzy)

The clone in `~/robot-arms` is on PR #83's branch. Monday's code is on
`claude/doser-assembly-monday` (PR #115): PR #83's branch plus PR #114's clip step plus the motor
step, so switching to it keeps everything PR #83 has. (PR #114's `claude/clip-step-real-arm` has
no motor step.)

```bash
cd ~/robot-arms && git fetch origin && git checkout claude/doser-assembly-monday && git pull
cd "PiPER Sandbox Scripts/Doser Assembly"
A=~/arm_power.py; P=~/piper-venv/bin/python
```

Nothing new needs installing. Anything that moves the arm runs through `arm_power.py run`, as
PR #83's scripts do. The relay switches the arm off afterwards only if the script exits 0 with
the arm parked. **Teach mode needs a real terminal**: sit at mpzy, or use `ssh -t`. If that
terminal closes while teaching (an SSH drop), nothing more moves: the script says so and exits 1,
leaving the arm holding where it is, motors and relay on. Reconnect and run
`$P $A run -- $P clip_step.py --recover` (or `motor_step.py --recover`; if the motor is in the
fingers, hold it first, because the gripper opens first).

## First runs, in order

Every step that moves the arm needs the workspace clear except for the clip rack and the wall,
someone at the E-stop, and the arm resting on its rest with its motors off.

1. **Put the parts out.** Place the clip rack (PR #95's `dfa/tooling/clip_rack.stl`) with a clip
   in its first place, and the wall test print, near the spots in `clip_settings.py`
   (`RACK_EXPECTED`, `WALL_EXPECTED`). Those spots are only where teaching starts.
2. **Read-only check.** `$P clip_step.py` checks both spots and prints the plan. Until the
   poses are taught it ends `NO PLAN: no saved clip_pick or clip_release`.
3. **Practise the keys on the simulated arm.** Run
   `$P clip_step.py teach --dry-run --go --poses /tmp/practice.json`. Nothing is sent to the
   arm. Type `:sim` to see where the simulated clip and wall are compared with the fingers.
4. **Teach the two poses on the real arm** with `$P $A run -- $P clip_step.py teach --go`. The
   arm rises to READY, and then:
   - `m`, then `rack`: the arm goes over the rack's guessed spot, at the travel height.
   - `:gripper 50` to open wide. Nudge until the fingers are centred over the tab: `w`, `s`,
     `a` and `d`, with `5`, `4` and `3` for 10, 5 and 1 mm steps. Go down with `f`. Take the
     last millimetre at `1` (0.1 mm a press) until the fingertips are about 1 mm over the
     clip's cap.
   - `g` to grip, then `p` and the name `clip_pick`.
   - `m` and `wall`: the arm lifts the clip straight up to the travel height and takes it over
     the wall's guessed spot.
   - Nudge until the clip is centred over the wall, with its legs 0.1 mm over the wall's top. A
     sheet of printer paper is about 0.1 mm thick: lay it on the wall's top, lower until the
     legs just touch it, then slide it out. Save with `p` and `clip_release`.
   - `k` and `clip_release` check the pose: the arm goes up 10 mm and back down onto it,
     3 times, and says how far each landing was from where it was saved.
   - `m` and `clip_pick` put the clip back in the rack. `:gripper 50` lets go of it. `q`
     finishes: the arm goes up, back to READY and parks.

   The poses go in `poses.json`. Commit it.
5. **Repeatability.** `$P $A run -- $P clip_step.py repeat --name clip_release --times 5 --go`
   comes back onto the saved pose 5 times, from 10 mm up. It writes how far each landing was
   from the saved reading to `results/repeat.csv`.
6. **A step at a time.** Run each of these and check it by eye before the next. Each is a
   practice run that stops after its step and goes back.
   - `--until above` stops over the rack.
   - `--until grip` grips the clip and puts it back.
   - `--until release` carries the clip to the let-go pose and back.
   - `--until ease` lets it go onto the wall without pressing.

   For example: `$P $A run -- $P clip_step.py run --until above --go`.
7. **Runs.** `$P $A run -- $P clip_step.py run --runs 10 --go`. Between runs, put a clip in the
   rack's first place and take the last clip off the wall. Run numbers carry on from
   `results/runs.csv`.

## Decks: one line

Monday's runbook lays out three decks (PR #95's `monday/layout/`). Set the one on the table in
`clip_settings.py`:

```python
DECK = "C"   # "" = PR #114's wall test print, as before; "C", "A" or "B"
```

| | C (recommended) | A | B |
| --- | --- | --- | --- |
| The clip | its tab turned 90° into a fin along the wall, **pressed on while still held** (`PRESS_HELD`) | as drawn: let go onto the lead-ins, then pressed | as A |
| Travel height | 88 mm | 87 mm (J5 at the let-go) | 88 mm |
| J6 | as PR #83 | as PR #83 | +60° by hand in PR #83's `J6_RANGE_DEG`, **only after** turning J6 there by hand with the motors off and watching the camera's cable |

Every deck also sets the starting spots for teaching (the clip rack, the wall, the motor's
cradle and its seat in the plate), the plate's height in its nest (4 mm), and adds **the auger
holder on PR #83's test clamp as a keep-out box**. That box is added in memory only, so PR #83's
own auger runs are untouched. The numbers are in `decks.py`, with where each came from. For a
dry run without editing the file: `CLIP_DECK=C python motor_step.py …`.

## The motor step

`motor_step.py` is step 2 of the build plan, before the clip. It uses the same teach mode,
checks, poses file, records and recovery as the clip step. Its own numbers are in
`motor_settings.py`.

**One run:**

1. **Pick.** From READY to above the cradle, open to 8 mm wider than the motor, then straight down
   onto `motor_pick`. The last 26 mm are slow (15 mm/s), from 3 mm before the sleeves' tips reach
   the motor's top. Close on the motor's sides. If the reading is more
   than 1.5 mm off the one saved at teaching, the fingers missed, and the run stops before
   lifting. Then lift.
2. **Carry.** Across at 76 mm (the motor's underside 7 mm over the wall), then straight down
   onto `motor_release`, slowly for the last 35 mm (`SLOW_RELEASE_MM`), from where the motor's
   underside is 3 mm over the wall's top. There the motor's underside is 0.3 mm over its seat and its front face
   0.5 mm back from the wall's back face, the middle of the window MuJoCo found.
3. **Let go.** Open: it drops the last 0.3 mm onto its rails, its boss down the slot.
4. **Leave.** Straight up, slowly past the motor and the wall, then back to READY.
5. **Grade.** **A** seated (on both rails, flush, the boss down the slot). **B** in the slot,
   not down or not flush. **C** picked up but not into the slot. **D** not picked up.
   **F** stopped (a snag, a fault, no safe plan).

**Which way the motor faces.** The arm only turns the motor about the vertical, so it must lie in
its cradle the way it will lie in the plate:

- **Shaft and pinion toward the cradle's low stop**, as drawn on the deck's template. The cradle's
  stops hold it within 0.4 mm along its axis, and where it sits there is where it lands in the plate.
- **Leads out of the side away from the arm**, not up and not down: the template's "leads" arrow.
  The leads leave one side face near the back end, through a grommet 3 mm proud. The plate has room
  for it on that side. With the leads down the motor sits on the grommet, with them toward the arm
  they trail under it ([PR #95's motor-lead check](https://github.com/vertical-cloud-lab/robot-arms/tree/claude/issue-94-20261201-2147/bom/station-concept/monday/iterations/motor-lead)),
  and with them up, in MuJoCo, a stiff lead ends up under the clip.
- **Lay the leads flat on the table, away from the arm, curving toward the template's top edge
  past the auger holder's hatched box.** Laid straight out, they run into the auger holder. Keep
  them off the nest and the plate, and leave them loose: taped down where they lie, they go taut on
  the way to the plate and pull the motor off its seat. If they must be taped, leave at least
  25 cm loose between the motor and the tape.

**Teaching it** (after the read-only check `$P motor_step.py`):

```bash
$P $A run -- $P motor_step.py teach --go
```

- `m`, then `cradle`: over the cradle's guessed spot, at the travel height. `:gripper 72` opens
  4 mm clear of the motor each side.
- `:down 27`: the sleeves' tips are now about 3 mm over the motor's top. Look, and nudge until
  they straddle it evenly (`w` `s` `a` `d`). Then `:down 15.5`, to about 10 mm over the pick: look,
  and nudge until the sleeves are centred either side of the motor (or up to 1 mm toward the
  shaft, never toward the leads). Then go down the rest (`:down 9.9`). The sleeves' tips end
  about 5.6 mm over the motor's underside, level with the middle of its lower half.
- `g` to grip (the reading should be about 62.9 mm, 28.2 over shut), then `p` and `motor_pick`.
  Centred along the motor, the sleeves' back edges clear the leads' grommet by only 1.4 mm. Keep
  them centred, or up to 1 mm toward the shaft. A reading about 3 mm wider means a sleeve is on the
  grommet: teach mode says `CHECK: … grommet`, and a run refuses a pick taught that way.
- `m` and `slot`: up, across, over the plate. `:down 5`: the motor's underside is now about 2 mm
  over the wall's top. Look from the side and from above, and nudge until the boss is over the
  slot and the front face is just clear of the wall. Not one `:down 33.5`: that takes the motor
  past the wall's top before anyone has looked.
- `:down 28.5`: **about 5 mm over the let-go height**. The motor's underside is still clear of the
  rails' lips, so a miss can't snag. Look, and nudge until the motor is square over its seat.
- Go down to the let-go height (`:down 5`, then `1` and `f` for 0.1 mm presses). Its underside
  should be 0.3 mm over its seat (a sheet of paper is 0.1 mm). Its front face should be 0.5 mm
  back from the wall: touch the wall at 0.1 mm a press, then come back 5 presses. Then `p` and
  `motor_release`.
- `k` and `motor_release` checks it. `m` and `motor_pick` puts the motor back in its cradle.
  `:gripper 72` lets go. `q` finishes.

Then, as for the clip: `repeat --name motor_release --times 5`, `run --until above`,
`--until grip`, `--until release` and `run --runs 10`, each through `$P $A run -- $P motor_step.py … --go`.

**Why the grip is 3, not 2.** At 3 (about 24 N a side) the motor slides up in the sleeves at
14.4 N instead of 9.6 N. With the plate's new 1 mm chamfer on the wall's top back edge, that
widens where the motor can be let go: from 0.5 mm toward the wall to 1.25 mm back, at the
10–15 N/mm the arm most likely has. At 2 the range is −0.25 to 1.0 mm
([PR #95's wall-chamfer sweep](https://github.com/vertical-cloud-lab/robot-arms/tree/claude/issue-94-20261201-2147/bom/station-concept/monday/iterations/wall-chamfer)).

## Teach mode keys

| Key | What it does |
| --- | --- |
| `w` / `s` | out / in: away from or toward the arm's base |
| `a` / `d` | left / right, seen from the arm's base looking out |
| `r` / `f` | up / down |
| `[` / `]` | turn the fingers anticlockwise / clockwise, seen from above |
| `1` `2` `3` `4` `5` | the step: 0.1, 0.5, 1, 5 or 10 mm (0.1, 0.25, 0.5, 1 or 5 degrees for turning) |
| `o` / `c` | open / close the gripper by the step (at least 0.1 mm) |
| `g` | grip: close on what's between the fingers |
| `e` | ease: open 0.5 mm a side, as a run lets go |
| `p` | save this pose (asks for a name) |
| `m` | go to a saved pose or a place (`rack`, `wall`; the motor step's `cradle`, `slot`), from above |
| `k` | check a saved pose: up 10 mm (no higher than the travel height) and back down onto it, 3 times |
| `space` | where the arm is |
| `:` | type a command, e.g. `:down 7.5` or `:5x left` (`h` lists them) |
| `h` or `?` | help |
| `q` | finish: up, back to READY, park. Holding something, it asks first (`:q` refuses; `:q!` finishes anyway) |

After each nudge the script prints where the TCP is. Nudges add up exactly: each one starts
from the angles last sent, so ten 0.1 mm presses are 1.0 mm. The PiPER's rated repeatability
is 0.1 mm, so single 0.1 mm presses may show unevenly. Watch the fingers, not the numbers.

A held key can't queue up moves, because keys pressed while the arm moves are dropped. A closed
terminal isn't a key: if the SSH connection drops, teach mode moves nothing more and exits 1,
leaving the arm holding for `--recover` (`tests/test_teach_terminal.py`).

## What keeps it safe

- **Without `--go`, nothing is sent to the arm.** `--dry-run` uses a simulated arm and won't
  write to the real `poses.json`.
- **Every move is checked before it is sent**, with the same checks as PR #83: the joint limits,
  J1's range, J6's window, the table and the keep-out boxes. On top of those, J5 must stay at
  or under 69 (its limit is 70), and the gripper must point straight down. A move that fails
  isn't sent, and the script says why, e.g. `not moving: up 30: J5 = 69.1 is over J5_MAX_DEG 69`.
- **A nudge stays near where you sent the arm.** A nudge can't take the TCP more than 80 mm
  from where the last `m` (go to) put it, and one typed move goes at most 120 mm. Nudges go at
  10 mm/s.
- **PR #83's jam checks watch every move.** A move stops on a current spike or a stall, and the
  arm holds where it is. In teach mode you can carry on from there. A fault (the E-stop, the
  power, the arm's own collision protection) ends the session.
- **Ctrl-C stops the arm where it is.** The script asks whether to open, go straight up, go back
  to READY and park. Answer `q` to leave it holding instead. It exits 0 only once parked, so
  `arm_power.py` keeps the power on otherwise, because the PiPER has no brakes. If the arm was
  left holding, `$P $A run -- $P clip_step.py --recover` takes it from there to parked.
- **With nobody at the keyboard (`--yes`), files steer it**, as in PR #83.
  `/tmp/clip_step.stop` finishes and parks. After a stop, the arm holds until
  `/tmp/clip_step.recover` appears (back up and park) or `/tmp/clip_step.stop` appears (leave
  it holding). The motor step uses the same two files. A dry run with `--yes` backs up and
  parks straight away, since there is nothing real to clear.
- **After a stop while holding the motor, hold the motor before going on.** Recovery opens the
  gripper first, so a motor stopped over its seat drops onto the plate.
- **A saved pose belongs to the deck it was taught on.** Each pose records `DECK`. On another deck,
  a run refuses to plan with it and `m` won't go to it: its angles point at the other deck's spots,
  and every check would still pass. Poses saved before decks existed count as deck `""`.
- **On the real arm, the deck comes only from `clip_settings.DECK`.** `CLIP_DECK` in the
  environment is for dry runs. With `--go` and no `--dry-run`, the scripts refuse to start while it
  is set. Every mode prints the deck it is using.
- **Nobody looking means no grade.** With `--yes` on the real arm, a motor run that ends without a
  snag is left ungraded (`not seen (--yes)`), not called an A. Only eyes or the video can say the
  motor is down on both rails and flush. In the trials database it counts as `success`, as a
  cycle leg does, with that note, so it can be marked afterwards.

## Straight down: why the clip is carried low

The clip has to go onto the wall square, so the gripper points straight down. With the lab's
162 mm finger sleeves, that needs J5 near its 70-degree limit even low over the table:

| TCP pose (the wall about 250 mm out) | J5 |
| --- | --- |
| let go over the wall test print, on the table | 65.7 |
| at the travel height (88 mm), carrying | 68.2 |
| the bottom of the press | 61.9 |
| let go over the changed plate in its nest (4 mm higher) | 66.6 |
| let go over the wall on PR #95's grid (14.75 mm higher) | 69.1, refused |

The highest the TCP can be while pointing straight down with J5 at or under 69 is 88.6, 91.2,
91.6, 89.8 and 85.7 mm, at 200, 225, 250, 275 and 300 mm out. **On PR #95's grid, the clip step
doesn't fit as drawn.** The let-go pose there needs J5 = 69.1. Carrying the clip over that wall
with 5 mm to spare would need the TCP at about 97 mm, higher than straight down can reach. The
wall would need to sit lower there. Shorter finger sleeves might also do it, but I haven't
worked that out. PR #83's own IK (`kinematics.ik`) stops
J5 at 65 and tips the gripper 0.64 degrees at the let-go pose, which is why this folder solves
its straight-down poses itself (`poses.solve`).

## To measure on the real cell

Marked `MEASURE` in `clip_settings.py`:

- **The ease** (`EASE_MM`, 1.0). It assumes the gripper's reading is the gap between the
  fingers, so opening the reading by 1.0 mm opens each finger 0.5 mm. Check it with calipers.
  This is in-person step 3 in PR #95's thread.
- **The press's stop** (`PRESS_STOP_A`, 2 A on every joint). Set it from the first presses'
  traces (`results/traces/`). The real press needs about 5 N, a fraction of an amp.
- **That the sleeves grip the 6 mm tab.** Teaching shows the reading on the tab. It should be
  about 6 mm over the reading with the fingers shut on nothing (34.7 mm). If the sleeves' tips
  are rounded, it will be less.
- **The TCP** (`TCP_MM`, 156, 6 mm above the fingertips). The saved poses don't depend on it.
  Moving straight down, every point on the gripper's axis moves alike. It only sets the heights
  the plan checks, such as the clip's legs over the table.

## Results

In `results/`: `runs.csv` (one line per run, with its grade and the press's depth and current
rise), `currents.csv` (each move's peak currents), `traces/runNN.csv` (every 50 Hz sample:
angles sent, angles read, currents), `repeat.csv`, and a `teach-*.log` for each teach session.

Real runs are also meant to go to the lab's trials database (`trials_db`, on `main` since
PR #112), as a session with one attempt per run. This branch is built on PR #83's branch,
which doesn't have `trials_db` yet. Until it does, the script prints `not logging this session`
and carries on.

## Dry run (2026-12-17)

This ran against the simulated arm and clip cell (`sim_clip.py`). Each step's commands, console
output, saved poses and results are in [`dry-run/`](dry-run/). The simulated clip and wall sit
a little off `clip_settings.py`'s guesses, as a real cell's would, so teaching had something to
find. The clip is 1.3 mm further out and 0.6 mm to the left. The wall is 0.8 mm nearer, 1.1 mm
to the right and 0.35 mm lower.

| Step | Result |
| --- | --- |
| [`plan`](dry-run/1_plan_before_teaching.txt), before teaching | Both places can be reached pointing straight down (J5 65.7 at the wall, 68.2 at the travel height). `NO PLAN` until the poses are taught. |
| [`teach`](dry-run/2_teach.txt) ([its commands](dry-run/teach_commands.txt)) | 48 moves. `clip_pick` and `clip_release` were saved after taking the last millimetre in 0.1 mm nudges. Each was within 0.01 mm of where the simulated clip and wall really are. `check clip_release 3` landed 0.000 mm from it each time. `up 30` was refused (J5 69.1 is over 69), and so was `left 100` (the 80 mm fence): nothing was sent. |
| [`plan`](dry-run/3_plan_after_teaching.txt), after | plan OK, every path checked |
| [`repeat --times 5`](dry-run/4_repeat.txt) | 0.000 mm each time |
| `run --until above`, [`grip`](dry-run/5_until_grip.txt), `release`, [`ease`](dry-run/5_until_ease.txt) | Each stopped after its step and went back to READY. `ease` left the clip on the lead-ins. |
| [`run --runs 3`](dry-run/6_runs.txt) | A, A, A: on and snapped, pressed 15.70 mm. J2 and J3 rose 1.5 A, under the 2 A stop. 46 s a run. |
| [the wall moved 1.5 mm after teaching](dry-run/7_wall_moved_1.5mm.txt) | C: the clip was let go 1.5 mm off-centre, outside the ±1.0 mm window, and tipped over. |
| [the clip moved 3.4 mm in the rack](dry-run/8_rack_moved_3.4mm.txt) | D: the fingers closed on nothing (34.70 mm, not the 40.70 taught), so it didn't lift and went back to READY. |

All 9 runs and the teach session ended parked, with exit 0. The records are in
[`dry-run/results/`](dry-run/results/).

**What this shows, and what it doesn't.** The simulated arm goes exactly where it is sent. The
0.000 mm landings only show that a run sends exactly the saved angles. How close the real arm
lands is for `repeat` to measure on the real arm (step 5 above). The simulated clip is a
stand-in, not physics. It goes on if it is let go inside the window PR #95's `clip_press.py`
found, and its press loads J2 and J3 by a made-up amount.

## Dry runs (2026-12-21)

These ran the motor step and the clip step against the simulated arm, one deck at a time, with
`CLIP_DECK` set to the deck and the code as committed here. Each step's command, console output,
saved poses and records are in `dry-run/motor-C/`, `motor-A/`, `motor-B/`, `clip-C/` and `clip-A/`.
`dry-run/motor_dry_runs.sh` and `clip_dry_runs.sh` repeat them (`PY=~/piper-venv/bin/python bash
dry-run/motor_dry_runs.sh C`, from this folder). The 50 Hz traces are left out: for the simulated arm
they are only the commanded paths.

The simulated cell sits a little off each deck's starting spots, as a real one would, so teaching
had something to find. The motor in its cradle is 0.9 mm further out and 0.7 mm to the right. Its
seat in the plate is 0.6 mm nearer, 0.8 mm to the left and 0.2 mm lower.

**The motor step** (`sim_motor.py`):

| Step | C | A | B |
| --- | --- | --- | --- |
| [`plan`](dry-run/motor-C/1_plan_before_teaching.txt), before teaching | both places reachable; `NO PLAN` until taught | same | same |
| [`teach`](dry-run/motor-C/2_teach.txt) ([its commands](dry-run/motor-C/teach_commands.txt)) | 29 moves; `motor_pick` and `motor_release` saved 0.001 and 0.003 mm from where the simulated motor and its seat are; `up 60` refused (J5 69.0), and a move 108 mm from the last `m` refused (the 80 mm fence) | 29 moves; `up 60` refused (J5 69.1) | 29 moves; `up 60` refused (J5 69.1) |
| [`plan`](dry-run/motor-C/3_plan_after_teaching.txt), after | plan OK; carried at 76 mm with J5 up to 67.8 | plan OK; J5 up to 68.4 | plan OK; J5 up to 68.0 |
| [`repeat --times 5`](dry-run/motor-C/4_repeat.txt) | 0.000 mm each time | 0.000 mm | 0.000 mm |
| `run --until above`, [`grip`](dry-run/motor-C/5_until_grip.txt), [`release`](dry-run/motor-C/5_until_release.txt) | each stopped after its step, put the motor back and went back to READY | same | same |
| [`run --runs 5`](dry-run/motor-C/6_runs.txt) | A, A, A, A, A: seated. 54–55 s a run | A ×5, 58–59 s | A ×5, 55–56 s |

On deck C, the plate or the motor was then moved after teaching, as a nudged fixture would be:

| The cell moved after teaching | Where that lets go of the motor | Result |
| --- | --- | --- |
| [the plate, 0.4 mm](dry-run/motor-C/7_plate_moved_0.4mm_toward_wall.txt) | 0.9 mm back from flush | A: seated (inside the window, which runs to 1.25 mm back) |
| [the plate, 1.5 mm](dry-run/motor-C/7_plate_moved_1.5mm_toward_wall.txt) | 2.0 mm back: onto the slot's back stop | F: it came down on the rails' lip, 3.9 mm up, and the spike check stopped the arm before the let-go. Recovery backed up and parked |
| [the plate, 0.7 mm the other way](dry-run/motor-C/8_plate_moved_0.7mm_from_wall.txt) | 0.2 mm over the wall's top | A: the chamfer pushed it back into its seat |
| [the same, on a plate without the chamfer](dry-run/motor-C/8_plate_moved_0.7mm_from_wall_no_chamfer.txt) | 0.2 mm over the wall's top | F: its front edge came down on the wall's top, and the spike check stopped the arm |
| [the motor, 0.4 mm along in its cradle](dry-run/motor-C/9_motor_0.4mm_along_in_cradle.txt) (the end stops' play) | 0.1 mm back | A: seated |
| [the motor, 1.2 mm along](dry-run/motor-C/9_motor_1.2mm_along_in_cradle.txt) | 0.7 mm over the wall's top | F: past the chamfer's 0.5 mm, on the wall's top; stopped as above |

**The clip step** (`sim_clip.py`, with its held press on C):

| Step | C | A |
| --- | --- | --- |
| [`teach`](dry-run/clip-C/2_teach.txt) | 21 moves | 21 moves |
| [`plan`](dry-run/clip-C/3_plan_after_teaching.txt), after | plan OK; carried at 88 mm, J5 up to 68.7 | plan OK at 87 mm and the default `SLOW_LAST_MM = 10`; J5 up to 68.7 |
| [`run --until ease`](dry-run/clip-C/5_until_ease_refused.txt) | refused, as it should be: a turned clip let go over the wall tips | – |
| [`run --until release`](dry-run/clip-C/5_until_release.txt) | held at the let-go pose, carried back, READY | – |
| [`run`](dry-run/clip-C/6_runs.txt) | A, A, A: on and snapped, pressed 15.70 mm, 49 s a run | [A, A](dry-run/clip-A/6_runs.txt), 47 s |
| [the wall moved 1.5 mm after teaching](dry-run/clip-C/7_wall_moved_1.5mm.txt) | C: tipped, as on 17 Dec | – |

Every session ended parked with exit 0, apart from the `--until ease` refusal, which exits 1 before
anything moves. Teach mode never printed `CHECK` for the motor's grip: the simulated fingers stop at
62.90 mm, 28.2 over shut.

**What this shows.** The steps run end to end on each deck's numbers. The new checks refuse what
they should. The slower descents past the motor and the wall add about 6 s a run. The windows are
the simulated cell's: it lets the motor seat if it is let go within
`sim_motor.WINDOW_BACK_MM` of flush (0.5 mm over the wall's top to 1.25 mm back with the chamfer, 0 to
1.25 without, from PR #95's MuJoCo sweep), and stops on a snag otherwise. That is a stand-in, not
physics. As on 17 Dec, the 0.000 mm landings only show that a run sends exactly the saved angles.

## Files

| File | What it is |
| --- | --- |
| `clip_step.py` | the script: read-only check, `teach`, `repeat`, `run` |
| `teach.py` | teach mode: the keys, the nudges, saving and checking poses |
| `poses.py` | straight-down poses, the checks every pose passes, the saved poses' file |
| `clip_settings.py` | every number the clip step uses |
| `sim_clip.py` | the simulated clip cell for `--dry-run` and the tests (not physics) |
| `tests/test_clip_step.py` | `python tests/test_clip_step.py`, about 7 minutes (the simulated arm moves in real time) |
| `dry-run/` | the dry run above: its teach commands, console output, poses and results |
| `motor_step.py` | the motor step: read-only check, `teach`, `repeat`, `run` |
| `motor_settings.py` | every number the motor step uses |
| `decks.py` | Monday's decks: what `DECK` in `clip_settings.py` sets |
| `sim_motor.py` | the simulated motor cell for `--dry-run` and the tests (not physics) |
| `tests/test_motor_step.py` | the decks, the motor step, the leads' grommet check and deck C's held press: `python tests/test_motor_step.py`, about 8 minutes |
| `tests/test_teach_terminal.py` | teach mode's terminal closing mid-teach (an SSH drop), on both steps: `python tests/test_teach_terminal.py`, about a minute (Linux or macOS) |
| `dry-run/motor-C/`, `motor-A/`, `motor-B/`, `clip-C/`, `clip-A/` | the 21 Dec dry runs above, and the two scripts that repeat them |
