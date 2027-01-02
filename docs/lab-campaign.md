# Lab campaigns: up to a week of prints and arm motion on one approval

[`claude-campaign.yml`](../.github/workflows/claude-campaign.yml) runs Claude on one goal in legs of at
most 6 hours. A person approves once, at the start. After each leg, Claude decides whether another is
needed, up to the number of legs approved (28 is a week).

**Start:** comment `@claude-campaign` in an issue or PR, as with `@claude-print`, and say what to achieve and
when it's done. Optional: `legs=8` (1 to 28, default 4), `motion=none`, `attended` (default), `remote` or
`unattended`, and `effort=high` (`low`, `medium`, `high`, `xhigh` or `max`, the default; lower is faster).
Then an approver approves the run. Only one campaign can run or wait at a time.

**Stop:** press the E-stop if anything is unsafe. Otherwise cancel the run or add the `campaign-stop`
label to the thread.

## What the approval covers

- **Prints on the A1 mini only.** The login works for every printer on the account, so this is a rule,
  not a lock. Follow CLAUDE.md's printing section: fresh camera frame, empty plate, nozzle check, 90 s
  wait. If the plate isn't clear, the arm may clear it only with a step that has already passed
  attended or remote. Otherwise ask a person.
- **Arm motion, by the `motion` setting.** It replaces "the request says the workspace is clear" for this
  campaign only:
  - `none`: dry runs only.
  - `attended`: before each session of motion, ask in the thread and wait for someone with write access
    to reply that they're at the E-stop and the workspace is clear.
  - `remote`: nobody is at the E-stop; a person watches the live streams instead.
    - **First,** run the whole job in simulation with the exact script, poses and speeds, and post the video,
      forces and clearances. Tag the person in one motion comment with that video and the stream links.
    - **👍 on that comment** from someone with write access means "I've seen it and I'm watching". Wait for
      it, for up to 2 hours, before powering the arm. If the plan changes, post a new simulation and wait for
      a new 👍.
    - **👎 on it means stop everything now.** Check for it about every 2 s while the arm is powered, and send
      mpzy a heartbeat, so that a 👎, a cancelled run or a lost connection halts the arm. Halt means hold
      position with the power on: the arm has no brakes. Then wait for a reply. Test every one of these on
      the simulated arm first.
    - **Taking a reaction back:** track reactions by ID, not by count, so a quick remove and re-add is noticed.
      Removing the 👍 while the arm is powered halts it, like a 👎. Removing the 👎 never restarts it. To go
      again, the 👎 must be gone and a 👍 added after the halt, once a new comment has said what happened and
      what the next move is. A 👍 from before the halt or the latest simulation doesn't count.
    - **Comments:** a new comment halts the arm only if a person asks in it to stop or wait. Read the others
      between steps.
    - **Close miss:** if a grip misses or the part shifts, stay there, open, measure again, correct within what
      the 👍 covers, and retry, rather than parking and starting over.
    - **Go slowly:** at most 10% speed, in small steps, with fresh frames from two cameras between steps.
  - `unattended`: nobody is watching, and no 👍 is needed after the approval.
    - **Only kinds of job the arm has already done** attended or remote, at the same or lower speed. By-eye work counts:
      what has to match is the kind of part, tool, move and area of the plate, not the exact pose. Example: sweeping
      small parts off the front edge. Use the `arm-by-eye` skill, without a simulation or video.
    - **Look before every motion** at a fresh frame from both cell cameras. Don't start if a person or anything unexpected
      is in view, a camera is down, or it's too dark to see. Try again later. If a person appears during a motion,
      hold still, then park once they've gone.
    - **Keep the watcher running** while the arm is powered, on one motion comment per leg that says what the arm will do.
      A 👎, the label or a stop comment still halts the arm, and only a person can restart it. After an automatic
      halt (a dropped connection, GitHub not answering), look at fresh frames, restart the watcher, `release`, and go on
      or park.
    - **When a removal fails,** change one thing and try again, up to five times. Then park, power off, say so in the
      thread, and print nothing more until the plate is clear. Don't leave the arm up to wait for a person.
    - **After a collision, a fault or a held part slipping,** don't try again: park if the path is clear, then end the campaign.
- **Never:** raise or bypass a limit, move while another run is using the arm, buy anything, or change
  the workflows.

Before every print and every motion, check for the `campaign-stop` label and new comments in the thread.

**Stop and ask a person** (`unattended` has its own rules for the arm, above) after a jam, collision, fault or dropped part, after two failures in a row at
the same step, or when a pose needs teaching.

## Each leg

Update your progress comment at every step, and at least every 10 minutes, so people can follow along. If the
run didn't make one, post it yourself first. Edits don't notify anyone, so post a new comment only when a
person has to act and in step 5.

1. Read `campaign/STATE.md` on your branch, which starts from the last leg's. Then check the printer, the arm
   and the cameras. Don't trust the last leg's word for the state of the hardware.
2. Work on the goal. Commit and push often, and re-mint the GitHub token hourly (CLAUDE.md).
3. Leave the hardware safe: the arm parked and powered off. A print may keep running between legs.
4. Update `campaign/STATE.md`: what was done, what the hardware is doing, what failed, what's next.
5. Post a short comment in the thread, then write `continue` or `stop` to `$RUNNER_TEMP/campaign-next`.
   No word, or a crash, stops the campaign.
