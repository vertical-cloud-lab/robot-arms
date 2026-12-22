# Ideas for making autonomous assembly quicker and simpler

A brainstorm from looking back at the powder doser (#94/#95), ranked within each group by how much it would save
for the effort. Each idea says what it would have saved on the doser, from
[the look back](lessons/2026-12-22-powder-doser.md). Keep this list current: when a run starts, finishes or drops an
idea, change its status and say so in that run's lessons file.

**Status:** `idea` (not started), `started` (link it), `done` (link it), `dropped` (say why).
**Who:** *remote* means an `@claude` run can do it; *lab* needs someone at the bench; *decision* needs Sterling or the
machine's owner to choose.

## Do next: cheap, and each one removes a big unknown

| # | Idea | What it would have saved on the doser | Who | Effort | Status |
|---|---|---|---|---|---|
| 1 | **Print and hand-test the riskiest joint first**: the wall test print and both clips (44 + 22 min on the A1 mini), then a motor dropped into the slot, each clip pressed on over a kitchen scale, let go from just above, pulled off | The friction and fit questions that the 20 and 21 Dec runs (9.8 h) designed around | lab | 1 h of printing, 30 min | idea (sliced since 3 Dec) |
| 2 | **A cell calibration hour**, once, for every machine after: J6 with the fingers along the reach and a photo of which side the camera mount is on; how far the sleeves open and ease (calipers); the arm's stiffness three ways (luggage scale and dial gauge); tilt tests for friction (PLA and PETG on PLA, the sleeves on PETG); the table's edges and a photo from above; the auger holder's footprint. Results into [`cell/piper-cell.yaml`](cell/piper-cell.yaml) | The 64.3° J6 offset and its half-turn question, the stiffness estimate, the guessed auger-holder box, and every "assumed" in the cell file | lab | 1 h | idea |
| 3 | **Every simulation loads the cell file**: `monday/cell.py`, `animate_station.py`, `full_assembly.py` and the rest read the J6 window, offset, keep-outs and reach from one place, and refuse a plan outside it | Two weeks of layouts outside the real limits; `full_assembly.py` still uses J1 ±150° and leaves J6's window on 16 of 32 steps, which it reports but doesn't enforce | remote | half a day | idea |
| 4 | **One stage per `@claude` run**, with the stage and its gate in the request ([README](README.md#asking-claude-for-each-stage)) | Long runs that covered several stages and were hard to check | everyone | none | started (this workflow) |
| 5 | **A pull request per stage**, merged when it passes its gate; STEP files, slices and renders in a Hugging Face dataset | #95: 594,000 lines in one PR that nobody can review, so nothing is on `main` | remote, decision | small, each time | idea |
| 6 | **Snapshot the source CAD at intake** into the repo or a dataset, with its version | Runs re-fetching powder-doser#193 from Onshape into `/tmp`, a skipped check on 20 Dec, scripts that don't run on a fresh checkout | remote | 1 h | idea |
| 7 | **Run the screen at intake** ([`screen.py`](screen.py)) | Two days of planning a screwed motor before the snap clip | remote | 15 min | done (this workflow) |

## Worth building: tools the next machine would reuse

| # | Idea | What it would have saved | Who | Effort | Status |
|---|---|---|---|---|---|
| 8 | **A shared library from #95's scripts**: the PiPER with its camera mount and sleeves, straight-down IK inside the cell's windows, a plan format (pick, place, press, let go), resting-state physics, the contact check, nests from the plan, slicing with the check, Shigley snaps, CalculiX on the slice. #95 has about 25,700 lines in 55 scripts, with the arm model and limits copied between them | Each new question started a new 500–2,000-line script; the next machine would write a plan file instead | remote | 2–3 days | idea |
| 9 | **Export a plan straight into the real arm's settings**: the deck's spots and `DECK` line written into PR #115's files, so teaching only nudges | The hand-copied settings tables in Monday's runbook, and `settings_check.py` needed to catch mistakes in them | remote | 1 day | idea |
| 10 | **Close the loop after each lab session**: compare each try (trials database) with what the simulation predicted, and update friction, stiffness and windows in the cell file | Simulations re-run at three frictions and two stiffnesses because nothing was measured | remote, after each session | 1–2 h a session | idea |
| 11 | **A snap-fit designer**: from the push wanted (15 N or less), the material and the space, the cantilever's size, then a CalculiX check of it as sliced | The same calculation, done by hand for each snap: the motor clip, C-clips, servo hooks, hinge caps, collar clip, strap and stand pins | remote | 1 day | idea |
| 12 | **Gates as checks a run can't skip**: the slice check, the settings check and the screen run on every push (a GitHub Actions job, which a person has to add under `.github/workflows/`) | 48 slices with the wrong start G-code for up to 18 days | remote, then a person | half a day | idea |
| 13 | **A saved review workflow**: several reviewers each read one runbook or stage against the code, and a last one checks their findings. It only runs when someone writes "use a workflow" | Five runbook reads and three CAD reviews set up by hand, all of which found problems | remote | half a day | idea |

## Bigger bets: change the cell

| # | Idea | What it would change | Who | Effort | Status |
|---|---|---|---|---|---|
| 14 | **Widen J6's window** by re-routing the wrist camera's cable (a loop with slack, a cable carrier, or a slip ring) | J6's 90° was the tightest limit: at the nest it left 1.2° for the clip as drawn, and forced the turned clip. A wider window would also allow more than a quarter turn | decision, lab | a day, a part | idea |
| 15 | **Shorter finger sleeves, or a quick change between sleeves** | The 162 mm sleeves let the tips reach only 79–86 mm up pointing down; the doser had to be built in a well | decision, lab | printing, an hour | idea |
| 16 | **A camera check after each step**: the cell camera is already calibrated to about 0.4 mm with AprilTags (PR #83) | The arm can't feel a snap go home; at present a person grades by eye | remote | 1–2 days | idea |
| 17 | **Feel through the motor currents**: PR #83's spike check already stops on a 1 A jump; a press that watches J2 and J3's current could tell a snap from a jam | A press stopped at the taught depth instead of when the snap goes home | remote, lab | 1–2 days | idea |
| 18 | **A reusable deck kit**: the template on the table, datum posts, standard racks and cradles, and nests made by `deck_fixtures.py`, so only the nests change for a new machine | Fixtures designed one by one for each version of the deck | remote, lab | 1–2 days | idea |
| 19 | **Let the arm unload the printers**: build plates swapped into a bending station, or a plate changer that pushes plates to a rack in reach | A person between every print and the arm; printing is about 14.5 h per doser against the arm's minutes | decision | weeks | idea |
| 20 | **Keyed plugs and a pre-made harness**, so a board goes down onto its plugs as the parts go in | Wiring, the biggest job a person still does on every doser | decision, the machine's owner | weeks | idea |

## People and the lab

| # | Idea | Why | Who | Status |
|---|---|---|---|---|
| 21 | **A regular lab hour** with a named person, for test prints, measurements and photos the remote runs ask for | The bench loop never closed on the doser: three weeks without a print | lab | idea |
| 22 | **Batch the person's jobs**, ten machines at a time: soldering, centring servos, pressing pinions, loading racks | A person's minutes per machine instead of a context switch per step | lab | idea |
| 23 | **Agree design changes with the machine's owner at stage 2**, in an issue on their repo | The arm-doser changes are powder-doser's parts and still need their agreement | decision | idea |
| 24 | **Post each print's GitHub link in the lab's printing Slack channel** | How the lab shares its three printers ([Sterling, 17 Dec](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7822833595)) | lab (runs have no Slack) | started |
