"""Build every session and attempt record from the sources, check them, and load them.

    python -m trials_db.build --mpzy-dir /tmp/mpzy --out /tmp/trials-out            # dry run: JSONL only
    python -m trials_db.build --mpzy-dir /tmp/mpzy --out /tmp/trials-out --write    # and upsert to MongoDB

Re-running is safe: every record has a stable _id and is replaced, not duplicated. The database
is published, and the only names allowed in it are lab members'. So before writing, it checks
every string for capitalised words that are neither in `allowed_words.txt` nor lab members'
names (`lab_members.txt`), and stops if it finds any. Put real words in allowed_words.txt, lab
members in lab_members.txt, and anyone else's name in TRIALS_DB_NAMES (comma-separated), which
replaces it with "a person".
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import sys

from . import db
from .sources import arm_power, early, laboween, pr83, queue


def _dedupe(items, key="url"):
    seen, out = set(), []
    for x in items or []:
        k = x.get(key) if isinstance(x, dict) else x
        if k in seen:
            continue
        seen.add(k)
        out.append(x)
    return out


def collect(mpzy_dir, hf_base=None, early_path=None):
    s1, a1 = arm_power.build(mpzy_dir, hf_base)
    a2, updates = pr83.build(s1)
    for s in s1:
        u = updates.get(s["_id"])
        if not u:
            continue
        s["files"] = _dedupe(s.get("files", []) + u.pop("files", []))
        s["videos"] = _dedupe(s.get("videos", []) + u.pop("videos", []))
        for k, v in u.items():
            if v is not None:
                s[k] = v
    # Auger sessions newer than PR #83's pinned commit, from the Pi's own results/ folder.
    known = {a["_id"] for a in a1 + a2}
    a5, updates5 = pr83.build_local(os.path.join(mpzy_dir, "results"), s1, known, hf_base)
    for s in s1:
        u = updates5.get(s["_id"])
        if u:
            for k, v in u.items():
                if v and k not in ("files", "videos"):
                    s[k] = v
    # Records scripts logged with trials_db.log.Session on the Pi (refresh.sh copies the queue).
    s6, a6, updates6 = queue.build(os.path.join(mpzy_dir, "trials_db_queue.jsonl"), s1)
    for s in s1:
        u = updates6.get(s["_id"])
        if u:
            if (s.get("notes") or "").startswith("No parser"):
                s.pop("notes")  # it logged its own attempts
            s.update({k: v for k, v in u.items() if v is not None})
    s3, a3 = laboween.build(mpzy_dir, hf_base)
    s4, a4 = early.build(early_path)
    sessions = s1 + s3 + s4 + s6
    known = {a["_id"] for a in a1 + a2 + a5 + a3 + a4}
    attempts = a1 + a2 + a5 + a3 + a4 + [a for a in a6 if a["_id"] not in known]

    # Calibration and teleop attempts get their session's files too.
    by_sid = {s["_id"]: s for s in sessions}
    for a in attempts:
        s = by_sid.get(a["session_id"])
        if s is None:
            raise KeyError(f"attempt {a['_id']} has no session {a['session_id']}")
        if a["task"] == "camera_calibration":
            a["files"] = _dedupe(a.get("files", []) + s.get("files", []))
        if s.get("videos") and not a.get("videos") and a["task"] in ("auger_pick_place",):
            a["videos"] = s["videos"]

    n = collections.Counter(a["session_id"] for a in attempts)
    outcomes = collections.defaultdict(collections.Counter)
    for a in attempts:
        outcomes[a["session_id"]][a.get("outcome")] += 1
    now = dt.datetime.now(dt.timezone.utc)
    for s in sessions:
        s["n_attempts"] = n.get(s["_id"], 0)
        if outcomes.get(s["_id"]):
            s["attempt_outcomes"] = dict(outcomes[s["_id"]])
        s["schema"] = db.SCHEMA_VERSION
        s["imported_at"] = now
        s.setdefault("counted", False)
        for k in ("files", "videos"):
            if k in s:
                s[k] = _dedupe(s[k])
        if not s.get("files"):
            s.pop("files", None)
        if not s.get("videos"):
            s.pop("videos", None)
    for a in attempts:
        a["schema"] = db.SCHEMA_VERSION
        a["imported_at"] = now
        if "files" in a:
            a["files"] = _dedupe(a["files"])

    for name, docs in (("sessions", sessions), ("attempts", attempts)):
        dup = [k for k, c in collections.Counter(d["_id"] for d in docs).items() if c > 1]
        if dup:
            raise ValueError(f"duplicate {name} _ids: {dup[:5]}")
    sessions.sort(key=lambda d: d.get("started_at") or now)
    attempts.sort(key=lambda d: (d.get("started_at") or now, d["_id"]))
    return sessions, attempts


def _json(o):
    if isinstance(o, dt.datetime):
        return o.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    raise TypeError(type(o))


def write_jsonl(path, docs):
    with open(path, "w") as f:
        for d in docs:
            f.write(json.dumps(d, default=_json, ensure_ascii=False) + "\n")


def summary(sessions, attempts):
    rows = collections.Counter((a["task"], a.get("outcome")) for a in attempts)
    tasks = sorted({t for t, _ in rows})
    lines = [f"{len(sessions)} sessions, {len(attempts)} attempts"]
    for t in tasks:
        parts = ", ".join(f"{o} {c}" for (tt, o), c in sorted(rows.items(), key=lambda x: str(x[0][1])) if tt == t)
        lines.append(f"  {t}: {sum(c for (tt, _), c in rows.items() if tt == t)} ({parts})")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mpzy-dir", required=True, help="local copy of mpzy's arm_power.log, arm_power_runs/ and laboween/")
    p.add_argument("--hf-base", help="base URL of the raw files on Hugging Face, pinned to a revision")
    p.add_argument("--early", help="early_runs.json (default: the one in sources/)")
    p.add_argument("--out", help="write sessions.jsonl and attempts.jsonl here")
    p.add_argument("--write", action="store_true", help="upsert into MongoDB (MONGODB_URI, MONGODB_DATABASE)")
    args = p.parse_args(argv)

    sessions, attempts = collect(args.mpzy_dir, args.hf_base, args.early)
    print(summary(sessions, attempts))

    allow = db.allowed_words()
    flagged = db.check_names(sessions + attempts, allow)
    if flagged and db.hide_unknown_words():
        # Unattended, with a public log: withhold the words rather than print or publish them.
        where = sorted(db.withhold_words(sessions + attempts, allow), key=str)
        print(f"::warning::Withheld {len(flagged)} capitalised word(s) that are neither in "
              f"allowed_words.txt nor lab members' names, in {len(where)} record(s): "
              f"{', '.join(map(str, where[:8]))}{' ...' if len(where) > 8 else ''}. "
              "Run the build by hand to see them. Add real words to allowed_words.txt and lab members "
              "to lab_members.txt, and the next refresh puts the text back; anyone else's name goes "
              "in TRIALS_DB_NAMES, which publishes it as \"a person\".")
    elif flagged:
        print("\nCapitalised words that are neither in allowed_words.txt nor lab members' names "
              "(lab_members.txt). The only names that may be published are lab members':",
              file=sys.stderr)
        for w, where in sorted(flagged.items()):
            print(f"  {w}  (first in {where})", file=sys.stderr)
        print("Add real words to allowed_words.txt and lab members to lab_members.txt. Put anyone "
              "else's name in TRIALS_DB_NAMES (it becomes \"a person\"), or set "
              "TRIALS_DB_UNKNOWN_WORDS=withhold to publish without these words.", file=sys.stderr)
        return 2

    if args.out:
        os.makedirs(args.out, exist_ok=True)
        write_jsonl(os.path.join(args.out, "sessions.jsonl"), sessions)
        write_jsonl(os.path.join(args.out, "attempts.jsonl"), attempts)
        print(f"wrote {args.out}/sessions.jsonl and attempts.jsonl")

    if args.write:
        d = db.connect()
        db.ensure_indexes(d)
        si, sr = db.upsert(d, "sessions", sessions)
        ai, ar = db.upsert(d, "attempts", attempts)
        d.meta.replace_one({"_id": "schema"}, {
            "_id": "schema",
            "version": db.SCHEMA_VERSION,
            "collections": {
                "sessions": "one document per arm session (one script run with the arm powered)",
                "attempts": "one document per attempt in a session (run, leg, pass, check, teleop session)",
            },
            "docs": "https://github.com/vertical-cloud-lab/robot-arms/tree/main/trials_db",
            "last_import": {"at": dt.datetime.now(dt.timezone.utc), "by": "trials_db.build",
                            "sessions": len(sessions), "attempts": len(attempts)},
        }, upsert=True)
        print(f"MongoDB: sessions {si} new, {sr} replaced; attempts {ai} new, {ar} replaced")
        print(f"MongoDB now holds {d.sessions.count_documents({})} sessions and {d.attempts.count_documents({})} attempts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
