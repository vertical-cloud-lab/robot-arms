# Monday on one page

This is the short version of [the runbook](README.md). The arm puts a motor into the changed plate, then presses a
clip on over it. A person puts the plate in its nest first. **Every move the arm makes is taught first**: you
nudge it into place from the keyboard, save the pose, and later runs go back to exactly those joint angles.

**Always:** the workspace is clear except for the parts, someone has a hand on the E-stop, and anything that moves
the arm starts with `~/piper-venv/bin/python ~/arm_power.py run -- …`. In the steps below, `$P` is
`~/piper-venv/bin/python` and `$A` is `~/arm_power.py`. Without `--go`, nothing moves.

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
  Then `cd "PiPER Sandbox Scripts/Doser Assembly"`.
- [ ] **Motor in the slot, by hand.** Lower a motor into the plate's slot, boss first, without pushing. It should
  slide down flush under its own weight. If it sticks, the slot printed tight (the slice is exact): sand its two flat
  faces lightly until the motor drops in, and say so in the thread.
- [ ] **Hand test.** Press each clip onto the plate's wall by hand, with a motor in the slot, on a kitchen scale.
  Write down the peak force.
- [ ] **J6 and the camera cable.** Motors off, turn J6 slowly by hand toward +60°. Does the cable pull?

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

## Set out deck C

- [ ] Print `layout/template-turned-tab.pdf` at actual size, check the 100 mm bar, and tape it down: its + under the
  arm's base, its x line where the arm points at rest.
- [ ] Measure the auger holder against the hatched box. If it pokes out further, say so in the thread.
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
  - `m` `cradle`, `:gripper 72`, `:down 42.5`, look, nudge until centred (or up to 1 mm toward the shaft, never
    toward the leads), `:down 9.9`, `g` (about 63 mm; about 66 means a sleeve is on the leads' grommet), `p`
    `motor_pick`.
  - `m` `slot`, `:down 33.5` (stop 5 mm over and look), nudge until square, go down the rest. Underside 0.3 mm over
    its seat; front face touching the wall, then 5 presses of 0.1 mm back. `p` `motor_release`.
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

- [ ] `motor_step.py run --go`, then `clip_step.py run --go`. Reset between pairs.

## If something goes wrong

- **The arm stops by itself** (a snag, a jam): it holds where it is. **If it is holding the motor, hold the motor**,
  then press Enter: it opens, goes straight up, back to READY, and parks. `q` leaves it holding instead.
- **Ctrl-C** stops it where it is and asks the same question. Later: `$P $A run -- $P motor_step.py --recover`
  (or `clip_step.py --recover`).
- **Anything else:** hit the E-stop, then describe what happened in the PR thread.

## Write down

Each try's grade and note, the push readings (try 2), the auger holder's size, how far each motor landed from
flush, whether the clip clicked on, and photos from the side. The scripts keep their own records in `results/`.
