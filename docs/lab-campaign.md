# Lab campaigns: up to a week of prints and arm motion on one approval

[`claude-campaign.yml`](../.github/workflows/claude-campaign.yml) runs Claude on one goal in legs of at
most 6 hours. A person approves once, at the start. After each leg, Claude decides whether another is
needed, up to the number of legs approved (28 is a week).

**Start:** comment `@claude-campaign` in an issue or PR, as with `@claude-print`, and say what to achieve and
when it's done. Optional: `legs=8` (1 to 28, default 4) and `motion=none`, `attended` (default) or
`unattended`. Then an approver approves the run. Only one campaign can run or wait at a time.

**Stop:** press the E-stop if anything is unsafe. Otherwise cancel the run or add the `campaign-stop`
label to the thread.

## What the approval covers

- **Prints on the A1 mini only.** The login works for every printer on the account, so this is a rule,
  not a lock. Follow CLAUDE.md's printing section: fresh camera frame, empty plate, nozzle check, 90 s
  wait. If the plate isn't clear, the arm may clear it only with a step that has already passed attended.
  Otherwise ask a person.
- **Arm motion, by the `motion` setting.** It replaces "the request says the workspace is clear" for this
  campaign only:
  - `none`: dry runs only.
  - `attended`: before each session of motion, ask in the thread and wait for someone with write access
    to reply that they're at the E-stop and the workspace is clear.
  - `unattended`: only steps that have already passed attended on the same setup, at the same or lower
    speed, with taught poses. Look at a fresh frame from every camera before each motion and don't move
    if a person, or anything unexpected, is in view, or if a camera is down.
- **Never:** raise or bypass a limit, move while another run is using the arm, buy anything, or change
  the workflows.

Before every print and every motion, check for the `campaign-stop` label and new comments in the thread.

**Stop and ask a person** after a jam, collision, fault or dropped part, after two failures in a row at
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
