"""What the last refresh saw, so the hourly sync can tell when there's nothing new.

    python -m trials_db.state unchanged <pi fingerprint> <code fingerprint>   # exit 0 if both match
    python -m trials_db.state save <pi fingerprint> <code fingerprint> [<HF commit>]
    python -m trials_db.state show

refresh.sh computes the fingerprints: one over the names, sizes and times of the files it copies
from mpzy, one over this folder's code. They're kept in MongoDB, `meta` with `_id: "refresh"`,
next to the schema document. Both are hashes, so nothing private is stored.
"""

from __future__ import annotations

import datetime as dt
import os
import sys

from . import db


def _by():
    """Which workflow run did the refresh, from GitHub's own variables (public anyway)."""
    run = os.environ.get("GITHUB_RUN_ID")
    if not run:
        return None
    repo = os.environ.get("GITHUB_REPOSITORY", db.REPO)
    return {"workflow": os.environ.get("GITHUB_WORKFLOW"),
            "run": f"https://github.com/{repo}/actions/runs/{run}"}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("unchanged", "save", "show"):
        print(__doc__)
        return 2
    d = db.connect()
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
