---
name: autonomous-assembly
description: Use for any work on the PiPER arm building a machine from parts in this repo, such as the powder doser of #94/#95 or a new machine. That covers design-for-assembly changes, fixtures and decks, layouts and simulations of the build, slicing its parts, arm scripts for its steps, and the tries on the arm. It follows autonomous-assembly/README.md one stage at a time and ends every run by recording what it learned there.
---

# Autonomous assembly

The workflow is `autonomous-assembly/README.md`. It was distilled from the powder doser (#94/#95), where most of the
time lost went on work redone after something turned up late. This skill is how a run uses it, and how the run
keeps it up to date.

## Start

1. Read `autonomous-assembly/README.md`, `cell/piper-cell.yaml`, and the newest files in `lessons/`. If this branch
   predates the folder (for example #95's), read them from `origin/main` with `git show origin/main:<path>`.
2. Say which stage or stages of the workflow the request is, and what that stage's gate is. If the request spans
   several stages, do them in order and stop at a gate that isn't met. Say why in the comment.
3. Check the stages before it. In particular, if no physical test of the riskiest joint (stage 3) has happened, say
   so before detailed simulation, and list what a person could measure instead of simulating around it.

## While working

- **Load the cell file in every script**; never take a simulator's joint limits, J6 zero or reach as the arm's.
  If PR #83's `settings.py` or PR #114/#115's `clip_settings.py` disagree with the cell file, those win: update it.
- **Follow the design rules** in the README: from above, no turning past a quarter turn, one hand, pushes of 15 N
  or less, 1 mm lead-ins, every part held by shape, grasps at a station closing the same way, build low, no
  supports, no heat. `python autonomous-assembly/screen.py <machine.yaml>` checks most of them.
- **Physics, not welds,** for every moment a part is let go, and every insertion run once with a friction grip.
- **Slice with each printer's own profile** and check every slice before committing it.
- **Dry-run the real arm's own code** on the plan's poses before calling a plan done.
- **Commit and push every 20 minutes or so.** Tokens and usage credits run out mid-run.
- **End each stage with an independent review** of the files and code, not of your conclusions. Anything a person
  does in the lab gets a one-page checklist.

## Close-out, every run (even a short one)

1. Write `autonomous-assembly/lessons/<YYYY-MM-DD>-<slug>-<comment id>.md` (the id of the comment that started the run, so two runs on one day never pick the same name) from `lessons/TEMPLATE.md`: what was done, what turned
   up late or had to be redone and what it cost, what was measured, and what it changes. Never edit another run's
   lessons file. It's fine to add the file on a branch that doesn't have the rest of the folder.
2. Put measured numbers into `cell/piper-cell.yaml` (or the machine's file) with their source and status. On a branch
   without the folder, list them in the lessons file instead, and a run on a branch that has it moves them in.
3. If a lesson changes how the next project should work, edit `autonomous-assembly/README.md` and `IDEAS.md` (on a
   branch that has them), and add a check to `screen.py` with a test when it's a rule the screen can check. Run
   `python -m unittest discover -s autonomous-assembly` after changing the screen.
4. Mention the lessons file in the run's final comment.
5. At the end of a project, or a long stretch of one, measure how long it took with `autonomous-assembly/run_hours.py`
   (see the README's "Keeping it up to date").
