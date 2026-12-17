"""What the last refresh saw, so a refresh can tell when there's nothing new, and a lock so two
refreshes don't run at once.

    python -m trials_db.state unchanged <pi fingerprint> <code fingerprint>   # exit 0 if both match
    python -m trials_db.state save <pi fingerprint> <code fingerprint> [<HF commit>]
    python -m trials_db.state show
    python -m trials_db.state lock      # prints a key and exits 0, or exits 1 if another refresh holds it
    python -m trials_db.state unlock <key>

refresh.sh computes the fingerprints: one over the names, sizes and times of the files it copies
from mpzy, one over this folder's code. They're kept in MongoDB, `meta` with `_id: "refresh"`,
next to the schema document. Both are hashes, so nothing private is stored.

The lock (`meta`, `_id: "refresh-lock"`) matters because every @claude run ends with a refresh,
and two runs often finish together. It lapses after LOCK_MINUTES, so a refresh that dies
without unlocking holds it up for no longer than that.
"""

from __future__ import annotations

import datetime as dt
import os
import secrets
import sys

from . import db

LOCK_MINUTES = 45  # longer than a full refresh takes (a full copy from mpzy is about 2 min)


def _by():
    """Which workflow run did the refresh, from GitHub's own variables (public anyway)."""
    run = os.environ.get("GITHUB_RUN_ID")
    if not run:
        return None
    repo = os.environ.get("GITHUB_REPOSITORY", db.REPO)
    return {"workflow": os.environ.get("GITHUB_WORKFLOW"),
            "run": f"https://github.com/{repo}/actions/runs/{run}"}


def lock(d):
    """Take the refresh lock. Returns its key, or None if another refresh holds it."""
    import pymongo

    now = dt.datetime.now(dt.timezone.utc)
    key = secrets.token_hex(8)
    try:
        # Matches only a lapsed lock; if a live one exists, the upsert's insert collides on _id.
        d.meta.find_one_and_update(
            {"_id": "refresh-lock", "until": {"$lt": now}},
            {"$set": {"key": key, "at": now, "until": now + dt.timedelta(minutes=LOCK_MINUTES),
                      "by": _by()}},
            upsert=True)
    except pymongo.errors.DuplicateKeyError:
        held = d.meta.find_one({"_id": "refresh-lock"}) or {}
        at, run = held.get("at"), (held.get("by") or {}).get("run")
        about = ", ".join(b for b in (at and f"since {at:%H:%M} UTC", run) if b)
        print(f"Another refresh is running{f' ({about})' if about else ''}; leaving it to that one.",
              file=sys.stderr)
        return None
    return key


def unlock(d, key):
    d.meta.delete_one({"_id": "refresh-lock", "key": key})


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("unchanged", "save", "show", "lock", "unlock"):
        print(__doc__)
        return 2
    d = db.connect()
    if argv[0] == "lock":
        key = lock(d)
        if key is None:
            return 1
        print(key)
        return 0
    if argv[0] == "unlock":
        unlock(d, argv[1])
        return 0
    last = d.meta.find_one({"_id": "refresh"}) or {}
    if argv[0] == "show":
        for k, v in last.items():
            print(f"{k}: {v}")
        return 0
    pi_fp, code_fp = argv[1], argv[2]
    if argv[0] == "unchanged":
        if last and last.get("pi_fingerprint") == pi_fp and last.get("code_fingerprint") == code_fp:
            at = last.get("at")
            print("Nothing new on mpzy since the last refresh"
                  + (f" ({at.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M} UTC)." if at else "."))
            return 0
        if last:
            what = [w for w, k, v in (("mpzy's files", "pi_fingerprint", pi_fp),
                                       ("the trials_db code", "code_fingerprint", code_fp))
                    if last.get(k) != v]
            print(f"Changed since the last refresh: {' and '.join(what)}.")
        else:
            print("No earlier refresh recorded; refreshing.")
        return 1
    d.meta.replace_one({"_id": "refresh"}, db.clean({
        "_id": "refresh",
        "at": dt.datetime.now(dt.timezone.utc),
        "pi_fingerprint": pi_fp,
        "code_fingerprint": code_fp,
        "hf_commit": argv[3] if len(argv) > 3 else None,
        "by": _by(),
        "sessions": d.sessions.count_documents({}),
        "attempts": d.attempts.count_documents({}),
    }), upsert=True)
    print("Saved this refresh's fingerprints.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
