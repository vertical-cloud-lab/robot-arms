# The trials database: every run of the PiPER arm, in one place

Before this, each run of the arm left its data wherever the run happened: logs and traces on a
PR branch, CSVs in a session folder, and the rest only on the Pi's SD card. This folder builds a
**database with one record per attempt**, so a question like "how often has the pull out of the
clips stopped on a current spike?" is a query, not an afternoon of reading branches.

| Where | What | Who can read it |
| --- | --- | --- |
| MongoDB `robot-arms` database, collections `sessions` and `attempts` | The records | `@claude` runs, and anyone with `MONGODB_URI`. Also published weekly to Zenodo by byu-vcl's backup |
| [`byu-vcl/piper-arm-runs`](https://huggingface.co/datasets/byu-vcl/piper-arm-runs) on Hugging Face | `exports/sessions.jsonl` and `exports/attempts.jsonl` (the same records), and the raw logs and traces that were only on the Pi | Anyone |
| GitHub, at pinned commits | The logs, traces and READMEs each run committed; records link to them | Anyone |

## What's in it

As of 17 Dec 2026: <!-- trials-summary -->

| Task | Attempts | Worked | Other outcomes | Dates |
| --- | ---: | ---: | --- | --- |
| `up_down`: raise and lower the arm (`Up_and_Down.py` and its first versions) | 41 | 36 | 2 stopped, 2 partial, 1 refused | 9 Oct – 3 Nov |
| `tape_pick`, `tape_place`, `tape_pick_place`: the tape roll (#19, #30) | 18 | 7 | 6 stopped, 3 partial, 2 failed | 10–16 Oct |
| `camera_seek`, `joint_check`: find the roll on camera (#19) | 6 | 2 | 2 failed, 2 refused | 16 Oct |
| `teleop`: the SO-101 leader driving the PiPER (`follower.py`) | 34 | 27 | 3 aborted (the PC's connection closed), 3 refused, 1 stopped | 13 Nov – 4 Dec |
| `camera_calibration` (`calibrate.py`) | 4 | 1 | 2 refused, 1 failed | 3–4 Dec |
| `auger_step_check`: a run stopped on purpose part-way | 4 | 2 | 2 failed (closed on nothing) | 4–10 Dec |
| `auger_pick_place`: graded A–F (`auger_test.py`) | 8 | 4 (A) | 4 failed (C) | 4–10 Dec |
| `arm_limits_check`: read the firmware limits | 2 | 2 | | 10–12 Dec |
| `auger_cycle_leg`: one move of a cycle test (`cycle_test.py`) | 369 | 366 | 2 failed, 1 stopped | 10–12 Dec |

486 attempts in 100 sessions, about 7 hours of scripts running. Run `python -m trials_db.query summary` for the
current numbers.

**None of these are counted trials.** They're development and demo runs. PR #89's reliability
campaign hasn't started; its records will carry `campaign` and `counted: true`, and its
pre-registration says where its ledger lives, so follow that first.

## Looking things up

**Ask `@claude`** in an issue or PR, e.g. "how many cycle-test legs warned on J5's current?" It
has the database's credentials.

**From the command line** (`pip install -r trials_db/requirements.txt`, from the repo's root):

```bash
python -m trials_db.query summary
python -m trials_db.query attempts --task auger_cycle_leg --outcome stopped
python -m trials_db.query attempts --task teleop --since 2026-11-14 --until 2026-11-15
python -m trials_db.query session s-20261211T023227Z          # the 3-hour cycle test
python -m trials_db.query csv --task auger_cycle_leg > legs.csv   # a flat table for a spreadsheet
```

Without `MONGODB_URI`, download `exports/` from the Hugging Face dataset and add
`--jsonl <that folder>` to any of these.

**From Python:**

```python
import os, pymongo
db = pymongo.MongoClient(os.environ["MONGODB_URI"])[os.environ["MONGODB_DATABASE"]]

# Every leg that didn't do its job, and why
for a in db.attempts.find({"task": "auger_cycle_leg", "outcome": {"$ne": "success"}}):
    print(a["_id"], a["outcome"], a.get("stop_reason"))

# J5's peak current in each "lift out of the box" move of the 3-hour run (J5 is index 4)
pipe = [
    {"$match": {"session_id": "s-20261211T023227Z"}},
    {"$unwind": "$moves"},
    {"$match": {"moves.step": {"$regex": "^lift out of the box"}}},
    {"$project": {"index": 1, "j5_a": {"$arrayElemAt": ["$moves.current_a", 4]}}},
    {"$sort": {"index": 1}},
]
print([round(x["j5_a"], 2) for x in db.attempts.aggregate(pipe)])
```

## The records

Times are UTC. Sizes are in mm, angles in degrees, currents in A. Fields that weren't recorded
are left out rather than stored as empty.

**`sessions`**: one per script run with the arm powered (or a refused start, or the relay
switched on by hand with no script).

| Field | Meaning |
| --- | --- |
| `_id` | `s-` and the start time, e.g. `s-20261211T023227Z` |
| `task` | What the session was for: `teleop`, `auger_cycle_test`, `auger_pick_place`, `up_down_loop`, `estop_check`, `run_refused`… |
| `started_at`, `ended_at`, `duration_s` | When the script ran |
| `script`, `args` | e.g. `cycle_test.py`, `--go --yes --video --wait-go 900` |
| `outcome`, `stop_reason`, `exit_code` | How it ended (outcomes below) |
| `relay` | When `arm_power.py` switched the relay on and off, how long the arm took to talk, and whether the off was forced |
| `left_on` | Why `arm_power.py` left the relay on afterwards (the arm wasn't home) |
| `script_session` | The script's own session id, as in its CSVs (`20261211-023228Z`) |
| `n_attempts`, `attempt_outcomes` | How many attempts, by outcome |
| `events` | Warnings and stops the script logged |
| `config` | Firmware limits and driver temperatures, from `arm_limits.py` |
| `issue`, `pr`, `code` | Which issue and PR, and the script (with the commit when known) |
| `files`, `videos` | Links to logs, traces, READMEs (GitHub, pinned) and YouTube edits |
| `pi` | `mpzy` or `eufi` |
| `source` | The file the record was read from |
| `campaign`, `counted` | For PR #89's campaign; `counted: false` for everything so far |

**`attempts`**: one per try at the task.

| Field | Meaning |
| --- | --- |
| `_id` | `<session _id>/<what>`: `/run3`, `/leg0031`, `/pass07`, `/session1` (teleop), `/check` |
| `session_id`, `task`, `kind`, `index` | Which session, what kind of attempt, and its number in the session |
| `started_at`, `ended_at`, `released_at`, `duration_s` | Timings (`released_at`: when the gripper let go) |
| `outcome`, `stop_reason`, `warnings` | How it went |
| `grade`, `suggested_grade`, `why`, `grader_note` | Graded runs: the operator's A–F grade, the script's suggestion and reasons |
| `params` | Settings: direction (`clips_to_box` or `box_to_clips`), speed, spot, cycles, envelope… |
| `metrics` | Measured numbers: gripper readings, motor temperatures, where the camera found the holder and box, teleop's peak currents and deadman time, calibration error… `metrics.video` is where the auger landed, measured from the video afterwards |
| `moves` | Cycle legs and graded runs: each move's `step`, peak `current_a` and biggest `jump_a`, J1–J6 |
| `files`, `code`, `issue`, `pr`, `pi`, `source`, `notes` | As for sessions |

**Outcomes:** `success` (did its job), `partial`, `failure` (ran but didn't do the job),
`stopped` (a limit or safety check stopped it), `refused` (the script wouldn't start or move),
`aborted` (a person or a lost connection ended it), `error` (crashed). Graded runs: A is
`success`, B `partial`, C, D and F `failure`. Teleop: ending with Q or H is `success`, the PC's
connection closing is `aborted`.

**A cycle leg is `success` unless the script stopped it or someone marked it afterwards.**
`cycles.csv` can't see a push that lands on a clip, so the two failed legs of 10 Dec come from
that session's video review (`LEG_OVERRIDES` in `sources/pr83.py`). Likewise two of 4 Dec's
graded runs read D in the Pi's own `results.csv` and C on PR #83's branch, where they were
regraded after review; the branch's grades are used.

## Adding new runs: it happens on its own

Every arm session goes in the database without anyone having to remember. Two things do it:

- **Every hour**, the [`trials-db-sync`](trials-db-sync.yml) workflow runs `refresh.sh`, which
  starts with one short, read-only look at mpzy:
  - **A session is running:** it stops there, so nothing is copied over the Pi's Wi-Fi while
    someone is driving the arm. "Running" means `arm_power.py run`, `follower.py`,
    `cycle_test.py`, `auger_test.py`, `calibrate.py` or `Up_and_Down.py` started less than
    12 h ago; an older one is taken to be stuck and doesn't block.
  - **Nothing new:** mpzy's files and this folder's code are the same as at the last refresh.
    It stops there too, after about 2 s. Both fingerprints are kept in MongoDB, `meta` with
    `_id: "refresh"`.
  - **Otherwise** it copies the Pi's logs and CSVs (1 MB/s), archives them on Hugging Face,
    rebuilds every record and upserts it.

  So a session is in the database within about an hour of ending. If mpzy is off, the run says
  so and does nothing, and the files wait on the Pi.
- **An `@claude` run that powered the arm** runs `bash trials_db/refresh.sh` itself before its
  final comment, once the arm is off, so it can link the new records (CLAUDE.md says so).

**The workflow needs a person to switch it on.** The Claude GitHub App can't write
`.github/workflows/`, so once this folder is on `main`, someone with write access runs
`git mv trials_db/trials-db-sync.yml .github/workflows/` and pushes it to `main`. GitHub runs
scheduled workflows only from the default branch. It uses secrets the repo already has
(`MONGODB_URI`, `MONGODB_DATABASE`, `HF_TOKEN`, and the Tailscale identity's two), plus an
optional new one, `TRIALS_DB_NAMES` (see [Names](#names-and-the-public-log)).

**By hand:**

```bash
bash trials_db/refresh.sh            # what the hourly run does
FORCE=1 bash trials_db/refresh.sh    # rebuild and re-upload even if nothing changed
DRY_RUN=1 bash trials_db/refresh.sh  # copy and rebuild, with no uploads and no MongoDB write
python -m trials_db.state show       # when the last refresh ran, and from which workflow run
```

or Actions → *Trials database sync* → *Run workflow*, with *force* ticked to rebuild.

**What's picked up with no code change:**

| From | Gives |
| --- | --- |
| Any script run through `arm_power.py` | A session: start, end, script and arguments, exit code, relay times, and the log on Hugging Face |
| `follower.py`, `Up_and_Down.py`, `calibrate.py`, `arm_limits.py` | Attempts too, read from each session's log |
| `auger_test.py`, `cycle_test.py` | Attempts from the Pi's `results/` CSVs |
| Anything a script logs with `trials_db.log.Session` | Its own sessions and attempts (below) |

A new kind of script that does none of these still gets a session, with its outcome from the
exit code and a note that it has no parser. To get its tries as attempts, have it log them, or
add a parser in `sources/arm_power.py`.

**From a script**, log as it runs:

```python
from trials_db.log import Session

with Session(task="auger_cycle_test", script="cycle_test.py", issue=82, pr=83) as s:
    s.attempt(task="auger_cycle_leg", kind="leg", index=1, outcome="success",
              started_at=t0, ended_at=t1, params={"direction": "clips_to_box"},
              metrics={"grip_closed_mm": 37.5})
```

The Pis have no `MONGODB_URI`, so there the records go to `~/trials_db_queue.jsonl`, and the
refresh copies that file back and builds it in with everything else. A session logged inside an
`arm_power.py` run is folded into that run's session, and its attempts renamed to match, so the
run is counted once. Pass `dry_run=True` to `Session` when the arm is simulated; those sessions
are left out. On a machine that does have `MONGODB_URI`, records go straight to MongoDB.

### Names and the public log

The hourly run's log is public, like everything in this repo's Actions. So it runs with
`TRIALS_DB_UNKNOWN_WORDS=withhold`: a capitalised word the build doesn't know is replaced with
`[withheld]` in the records and isn't printed, and the log lists the records instead. To see
the word, run `python -m trials_db.build` by hand (an `@claude` run can), then add it to
`allowed_words.txt` if it's a word, or to the `TRIALS_DB_NAMES` secret if it's a name (those
become "a person"). Every refresh rebuilds every record, so the next one puts the text back
(start it with *force* if only the secret changed). Run by hand without that setting, the build
stops and lists the words, as before.

Two of 4 Dec's grade notes name a person, so without `TRIALS_DB_NAMES` the hourly run
publishes those two notes with the name withheld.

## Rules (the database is public)

byu-vcl's weekly backup publishes every database on the cluster to Zenodo with a permanent DOI.
So:

- **No people's names**, anywhere: write "a person" or "the operator". The build replaces names
  listed in `TRIALS_DB_NAMES` and then stops if any other capitalised word isn't in
  `allowed_words.txt`, so check what it flags before adding a word.
- **No hostnames, IP addresses or credentials.** `scrub()` removes home paths, `*.ts.net` names
  and IP addresses from free text.
- **No video or 50 Hz streams in MongoDB.** Link to them: traces on GitHub or Hugging Face,
  video on YouTube.

## What isn't in it yet

- **Video.** The cycle tests' footage (about 5 GB) is only on mpzy's SD card. It shows people,
  so it isn't uploaded; the YouTube edits are linked from their sessions.
- **The arm Pi `eufi`'s own files from October.** It didn't answer; October's runs come from
  what their branches committed. 23 of October's 32 attempts weren't logged to the second, so
  their start comes from the branch's comment history and carries `started_at_approx: true`;
  four have no committed log and rest on the run's PR or issue comments.
- **Images and stills**, which may show people.

## Files

| File | What it does |
| --- | --- |
| `build.py` | Reads every source, checks the records, writes JSONL and upserts to MongoDB |
| `sources/arm_power.py` | Sessions from mpzy's `~/arm_power.log` (since 3 Nov), and teleop, up/down, calibration and limits attempts from each session's log |
| `sources/pr83.py` | Graded runs, step checks and cycle legs from PR #83's CSVs, pinned to commit `459196e`, plus newer sessions from the Pi's `results/` |
| `sources/laboween.py` | The 30 Oct demo loop (issue #56), whose files were only on mpzy |
| `sources/early.py`, `sources/early_runs.json` | October's runs, read off each branch's logs by hand, with links to every file |
| `db.py` | Connection, `scrub()`, the name check, ids and links |
| `log.py` | Logging from a script as it runs |
| `sources/queue.py` | Records scripts logged with `log.Session` on the Pi, folded into their `arm_power.py` sessions |
| `query.py` | Summaries, lists and CSV export |
| `archive.py` | Uploads the Pi's raw files and the export to Hugging Face |
| `refresh.sh` | All of the above, when mpzy has something new and no session is running |
| `state.py` | The last refresh's fingerprints, kept in MongoDB |
| `trials-db-sync.yml` | The hourly workflow; belongs in `.github/workflows/` |
