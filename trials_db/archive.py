"""Archive the Pi's raw run files to the public Hugging Face dataset, and the database export.

    python -m trials_db.archive raw --mpzy-dir /tmp/mpzy            # prints the commit to pin links to
    python -m trials_db.archive export --out /tmp/trials-out         # sessions.jsonl, attempts.jsonl

The raw files are the session logs, traces and CSVs that exist only on mpzy's SD card. Before
upload, home-directory paths become `~/`, and names in TRIALS_DB_NAMES (people outside the lab)
become "a person"; lab members' names stay as written. Videos and images are not uploaded
(people can be in them). Uses HF_TOKEN; never print it.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys

from . import db

REPO_ID = "byu-vcl/piper-arm-runs"
RAW_DIRS = ["arm_power_runs", "laboween", "relay_test", "issue54", "joint_watch_runs", "results"]
RAW_FILES = ["arm_power.log"]
TEXT_EXT = (".log", ".csv", ".txt", ".json", ".sh", ".jsonl")
SKIP_EXT = (".mp4", ".jpg", ".png", ".gif", ".mkv", ".h264")

CARD = """---
license: mit
pretty_name: AgileX PiPER arm runs (BYU Vertical Cloud Lab)
tags:
- robotics
- agilex-piper
- teleoperation
- pick-and-place
---

# AgileX PiPER arm runs

Raw files from every run of the BYU Vertical Cloud Lab's AgileX PiPER arm that exist only on the
Raspberry Pi that drives it, plus an export of the lab's trials database.

- **`exports/`**: `sessions.jsonl` (one record per arm session) and `attempts.jsonl` (one per
  attempt: a graded pick-and-place run, a cycle-test leg, a teleop session, an up/down pass, a
  calibration start...). The same records as the MongoDB `robot-arms` database. Each record links
  to its raw files here and on GitHub. Schema and lookup examples:
  [`trials_db/`](https://github.com/vertical-cloud-lab/robot-arms/tree/main/trials_db).
- **`mpzy/arm_power.log`**: one line per relay, CAN and script event since 3 Nov 2026.
- **`mpzy/arm_power_runs/`**: each script's full output, one file per session. Teleop sessions
  (`follower.py`) carry a JSON status line (`@S`) about 19 times a second: joint angles, setpoints,
  motor currents, gripper and deadman.
- **`mpzy/laboween/`**: the 30 Oct 2026 demo loop, 28 passes of 3 up/down cycles, with 50 Hz traces.
- **`mpzy/results/`**: the auger pick-and-place workflow's CSVs and 50 Hz traces (PR #83).
- **`mpzy/relay_test/`, `mpzy/issue54/`, `mpzy/joint_watch_runs/`**: earlier traces and checks.

Edits from the originals: home-directory paths are written `~/`. No videos or images are included.
Times are UTC unless a file says otherwise; the Pi's clock is on America/Denver.

Source and documentation: https://github.com/vertical-cloud-lab/robot-arms
"""


def _stage(mpzy_dir, stage):
    if os.path.exists(stage):
        shutil.rmtree(stage)
    os.makedirs(os.path.join(stage, "mpzy"))
    n = 0
    paths = [(f, f) for f in RAW_FILES]
    for d in RAW_DIRS:
        root = os.path.join(mpzy_dir, d)
        for dirpath, _, files in os.walk(root):
            for f in files:
                rel = os.path.relpath(os.path.join(dirpath, f), mpzy_dir)
                paths.append((rel, rel))
    for src_rel, dst_rel in paths:
        src = os.path.join(mpzy_dir, src_rel)
        if not os.path.exists(src) or src_rel.lower().endswith(SKIP_EXT):
            continue
        dst = os.path.join(stage, "mpzy", dst_rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if src_rel.lower().endswith(TEXT_EXT) or "." not in os.path.basename(src_rel):
            with open(src, encoding="utf-8", errors="replace") as f:
                text = f.read()
            with open(dst, "w", encoding="utf-8") as f:
                f.write(db.scrub(text))
        else:
            shutil.copy2(src, dst)
        n += 1
    with open(os.path.join(stage, "README.md"), "w") as f:
        f.write(CARD)
    _check_typed_notes(stage)
    return n


def _check_typed_notes(stage):
    """Stop if a note someone typed at a grade prompt has a capitalised word we don't know.

    The logs are machine-written, but results.csv's `note` column is typed by the operator, so
    it's where a name would get in. Lab members' names may stay (lab_members.txt). Add real
    words to allowed_words.txt, and anyone else's name to TRIALS_DB_NAMES.
    """
    import csv
    import glob
    import re

    allow = db.allowed_words()
    bad = {}
    for p in glob.glob(os.path.join(stage, "**", "results.csv"), recursive=True):
        with open(p, newline="") as f:
            for row in csv.DictReader(f):
                for col in ("note", "why", "back_why"):
                    for w in re.findall(r"(?<![\w./-])([A-Z][a-z]{2,})\b", row.get(col) or ""):
                        if w not in allow:
                            bad.setdefault(w, os.path.relpath(p, stage))
    if bad and db.hide_unknown_words():
        _withhold_in_notes(stage, allow)
        print(f"::warning::Withheld {len(bad)} capitalised word(s) from typed notes in "
              f"{', '.join(sorted(set(bad.values())))}; run `python -m trials_db.archive raw --dry-run` "
              "by hand to see them.")
    elif bad:
        raise SystemExit("not uploading: typed notes have capitalised words that are neither in "
                         "allowed_words.txt nor lab members' names: "
                         + ", ".join(f"{w} ({p})" for w, p in sorted(bad.items()))
                         + ". Add real words to allowed_words.txt and lab members to lab_members.txt; "
                         "anyone else's name goes in TRIALS_DB_NAMES, which replaces it with \"a person\".")


def _withhold_in_notes(stage, allow):
    """Rewrite each staged results.csv with unknown capitalised words in its typed notes withheld."""
    import csv
    import glob

    for p in glob.glob(os.path.join(stage, "**", "results.csv"), recursive=True):
        with open(p, newline="") as f:
            rows = list(csv.reader(f))
        if not rows:
            continue
        cols = [i for i, name in enumerate(rows[0]) if name in ("note", "why", "back_why")]
        for row in rows[1:]:
            for i in cols:
                if i < len(row) and row[i]:
                    row[i] = db._CAPWORD.sub(
                        lambda m: m.group(1) if m.group(1) in allow else db.WITHHELD, row[i])
        with open(p, "w", newline="") as f:
            csv.writer(f).writerows(rows)


def _api():
    from huggingface_hub import HfApi

    return HfApi(token=os.environ["HF_TOKEN"])


def upload(folder, path_in_repo, message):
    api = _api()
    api.create_repo(REPO_ID, repo_type="dataset", private=False, exist_ok=True)
    info = api.upload_folder(repo_id=REPO_ID, repo_type="dataset", folder_path=folder,
                             path_in_repo=path_in_repo, commit_message=message)
    return info.oid


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("raw")
    r.add_argument("--mpzy-dir", required=True)
    r.add_argument("--stage", default="/tmp/trials-hf-stage")
    r.add_argument("--dry-run", action="store_true")
    e = sub.add_parser("export")
    e.add_argument("--out", required=True)
    a = p.parse_args(argv)
    if a.cmd == "raw":
        n = _stage(a.mpzy_dir, a.stage)
        print(f"staged {n} files in {a.stage}")
        if not a.dry_run:
            oid = upload(a.stage, ".", "Raw run files from mpzy (trials_db.archive raw)")
            print(f"commit {oid}")
            print(f"pin links with: --hf-base https://huggingface.co/datasets/{REPO_ID}/blob/{oid}")
    else:
        oid = upload(a.out, "exports", "Trials database export (trials_db.archive export)")
        print(f"commit {oid}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
