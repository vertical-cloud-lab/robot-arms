# Monday on one page

This is the short version of [the runbook](README.md). The arm puts a motor into the changed plate, then presses a
clip on over it. A person puts the plate in its nest first. **Every move the arm makes is taught first**: you
nudge it into place from the keyboard, save the pose, and later runs go back to exactly those joint angles.

**Always:** the workspace is clear except for the parts, someone has a hand on the E-stop, and anything that moves
the arm starts with `~/piper-venv/bin/python ~/arm_power.py run -- …`. In the steps below, `$P` is
`~/piper-venv/bin/python` and `$A` is `~/arm_power.py`. Without `--go`, nothing moves, except `--recover`, which
always does.

## Bring

- The printed parts in the runbook's [print table](README.md#before-monday-print): the plate, the wall test print,
  the nest, the cradle with both racks, and the clips (one of each kind for try 1 and the hand test, three of each
  for the repeats).
- At least one NEMA-11 with its 20T pinion pressed on. A bare motor will do for the first tries.
- `layout/template-turned-tab.pdf`, printed at actual size, and masking tape. Two #4 wood screws and a screwdriver
  for the cradle.
- A kitchen scale (the hand test), a luggage scale, and a dial gauge or calipers (try 2).
- Fine sandpaper and a flat stick, in case the motor's slot printed tight. A phone for photos from the side.

## Before the arm moves

- [ ] **Print.** Use the files in the runbook's [print table](README.md#before-monday-print) from this branch, not a
  copy sliced before 21 Dec. First: the wall test print, a clip as drawn and a turned one, and the clip rack. Then the plate,
  the nest, and the cradle with both racks. On the A1 mini alone that takes about 8 h; with the H2D too, about
  4.5 h ([`print-plan/`](print-plan/README.md) has the `@claude-print` comments).
- [ ] **mpzy's code:** `cd ~/robot-arms && git fetch origin && git checkout claude/doser-assembly-monday && git pull`.
  Then `cd "PiPER Sandbox Scripts/Doser Assembly"` and `P=~/piper-venv/bin/python; A=~/arm_power.py`, so that `$P`
  and `$A` below work. (PR #115's README checks out PR #114's branch here, which has no motor step: use this one.)
- [ ] **Teach at mpzy's own keyboard and screen, not over SSH,** until PR #115 fixes this: if the SSH connection
  drops while teach mode waits for a key, it reads nothing, takes that as `]`, turns the fingers one step (up to 5°)
  and exits, leaving the arm powered and holding ([found 28 Dec](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-8150244136)).
  mpzy has no `tmux` to keep a session alive through a drop. It boots to a login screen, so bring its password.
- [ ] **J6 and the camera cable.** Motors off, turn J6 slowly by hand toward +60°. Does the cable pull? Check
  again after any change to the wrist Pi or its cables (it's off while its power is fixed; these steps don't need it).

## Try 1: the clip on PR #114's wall test print

- [ ] Leave `DECK = ""` in `clip_settings.py`. Put out the wall test print and the clip rack with a clip in it.
- [ ] Follow "First runs, in order" in the folder's README: `$P clip_step.py` (read-only), teach, `repeat`,
  `--until above`, `grip`, `release`, `ease`, then `run --runs 10`.
- [ ] Afterwards: `mv poses.json poses-wall-test.json`.

## Try 2: how stiff the arm is

- [ ] In teach mode at try 1's wall spot, push the sleeves with a luggage scale and read the movement with a dial
  gauge. Go 0, +5, +10, 0, −5, −10, 0 N sideways (`a`/`d`). Out/in (`w`/`s`) and down **only to 5 N** (J5 can slip).
- [ ] **Expect about 0.8 mm at 10 N sideways.** At 0.2 mm or less, build version A instead of C (the runbook says
  how). Otherwise C. Changing deck means teaching every pose again: the scripts refuse poses from another deck.

## Once the plate is printed (before try 3)

It prints after try 1's parts, so these come after tries 1 and 2.

- [ ] **Motor in the slot, by hand.** Lower a motor into the plate's slot, boss first, without pushing. It should
  slide down flush under its own weight. If it sticks, the slot printed tight (the slice is exact): sand its two flat
  faces lightly until the motor drops in, and say so in the thread.
- [ ] **Hand test.** Press each clip onto the plate's wall by hand, with a motor in the slot, on a kitchen scale.
  Write down the peak force.

## Set out deck C

- [ ] Print `layout/template-turned-tab.pdf` at actual size. It is one 490 × 480 mm page, so tile it (a poster
  option) and tape the sheets together. Check the 100 mm bar, cut out the circle around the + (60 mm radius), and
  tape it down: its + under the arm's base, its x line where the arm points at rest. It calls the cradle "motor
  holder".
- [ ] Measure the auger holder against the hatched box. If it pokes out further, make `AUGER_HOLDER_BOX` in
  `decks.py` cover it (x0, y0, z0, x1, y1, z1 in mm, the arm's frame), and say so in the thread.
- [ ] Put the nest, the cradle and the turned clip's rack on their outlines. Screw the cradle down.
- [ ] Set `DECK = "C"` in `clip_settings.py`. Then run the settings check (the runbook's step 6). It should end
  "everything that changes a run is set".

## Try 3: the motor (`motor_step.py`)

- [ ] Plate in its nest. Motor in the cradle, **shaft toward the cradle's low stop, pushed back against the tall
  stop, leads coming out of the side away from the arm** (not up, not down): the template's two arrows at the
  cradle, "shaft" and "leads". Never leads up (in MuJoCo a stiff lead then ends up under the clip).
- [ ] Lay the leads flat on the table, away from the arm, curving toward the template's top edge past the auger
  holder's hatched box (straight out, they run into it). Not over the nest or the plate. Leave them loose: taped
  down where they lie, they go taut on the way to the plate and pull the motor off its seat. If they must be taped,
  leave at least 25 cm loose between the motor and the tape.
- [ ] `$P motor_step.py` (read-only). Then teach: `$P $A run -- $P motor_step.py teach --go`.
  - `m` `cradle`, `:gripper 72`, `:down 27`: the sleeves' tips are now about 3 mm over the motor's top. Look, and
    nudge until they straddle it evenly. `:down 15.5`, look, nudge until centred (or up to 1 mm toward the shaft,
    never toward the leads), `:down 9.9`, `g` (about 63 mm; about 66 means a sleeve is on the leads' grommet), `p`
    `motor_pick`.
  - `m` `slot`, `:down 5`: the motor's underside is now about 2 mm over the wall's top. Look from the side and from
    above, and nudge until the boss is over the slot and the front face is just clear of the wall. `:down 28.5`
    (5 mm over the let-go), look, nudge until square, then `:down 5` and 0.1 mm presses. Underside 0.3 mm over its
    seat; front face touching the wall, then 5 presses of 0.1 mm back. `p` `motor_release`.
  - `m` `motor_pick`, `:gripper 72`, `q`.
- [ ] `repeat --name motor_release --times 5`, `run --until above`, `--until grip`, `--until release`,
  then `run --runs 10`. Grade each by eye: A means on both rails, flush, and the boss down the slot.
- [ ] If a motor comes down on the wall's top and slides in, look at the wall's outer post where the rail's lip
  meets its back face. A white line there is the start of a crack: say so in the thread.

## Try 4: the clip (`clip_step.py`), on the motor the arm placed

- [ ] Teach `clip_pick` and `clip_release`. Teach the press 0.1–0.2 mm toward the pinion, and within 0.5 mm along
  the wall.
- [ ] `--until above`, `grip`, `release`, then `run --runs 10`. On deck C there's no `--until ease`: the script
  refuses it.

## Try 5: motor, then clip, in one go

- [ ] `$P $A run -- $P motor_step.py run --go`, then `$P $A run -- $P clip_step.py run --go`. Reset between pairs.

## If something goes wrong

- **In a run, the arm stops by itself** (a snag, a jam): it holds where it is and first asks for the run's grade
  (Enter records F). Then it asks "Clear what stopped it". **If it is holding the motor, hold the motor**, then press
  Enter: it opens, goes straight up, back to READY, and parks. `q` leaves it holding instead.
- **In teach mode,** a move that snags stops and holds there. Nudge it clear and carry on, or `q` then `y` to
  finish: it goes up and parks, still holding whatever it holds. To let the motor go first, hold it and type `:gripper 72`.
- **Ctrl-C** stops it where it is and asks the same question as a run. If it was left holding:
  `$P $A run -- $P motor_step.py --recover` (or `clip_step.py --recover`). That moves the arm even without `--go`,
  and opens the gripper first, so hold the motor.
- **Anything else:** hit the E-stop, then describe what happened in the PR thread.

## Write down

Each try's grade and note, the push readings (try 2), the auger holder's size, how far each motor landed from
flush, whether the clip clicked on, and photos from the side. The scripts keep their own records in `results/`.
