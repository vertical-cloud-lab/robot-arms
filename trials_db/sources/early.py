"""The early runs, 9-30 Oct 2026, curated by hand into `early_runs.json`.

Before arm_power.py's log (3 Nov) and PR #83's CSVs (Dec), each run left a log, a trace and a
README on its own branch, in its own format. Rather than parse each format, `early_runs.json`
lists one record per attempt, read off those files and the PR/issue threads, with every value
linked back to the file it came from (`source`, `files`). Edit that file to correct a record.
"""

from __future__ import annotations

import json
import os

from ..db import OUTCOMES, clean, scrub, utc

HERE = os.path.dirname(__file__)


def build(path=None):
    path = path or os.path.join(HERE, "early_runs.json")
    if not os.path.exists(path):
        return [], []
    with open(path) as f:
        records = json.load(f)
    attempts, sessions = [], {}
    for r in records:
        r = dict(r)
        for k in ("started_at", "ended_at"):
            r[k] = utc(r.get(k))
        if r.get("started_at") is None:
            # Not logged to the second: the session _id carries the best-known time (see notes).
            stamp = r["session_id"][2:]
            r["started_at"] = utc(f"{stamp[0:4]}-{stamp[4:6]}-{stamp[6:8]}T{stamp[9:11]}:{stamp[11:13]}:{stamp[13:15]}Z")
            r["started_at_approx"] = True
        if r.get("outcome") not in OUTCOMES:
            raise ValueError(f"{r['_id']}: outcome {r.get('outcome')!r} not in {OUTCOMES}")
        for k in ("notes", "stop_reason"):
            r[k] = scrub(r.get(k))
        r.setdefault("counted", False)
        attempts.append(clean(r))
        sid = r["session_id"]
        s = sessions.setdefault(sid, {
            "_id": sid, "task": r["task"], "started_at": r.get("started_at"), "ended_at": r.get("ended_at"),
            "pi": r.get("pi"), "issue": r.get("issue"), "pr": r.get("pr"), "code": r.get("code"),
            "files": [], "counted": False, "source": r.get("source"), "outcome": r.get("outcome"),
        })
        s["files"] += r.get("files", [])
        if r.get("ended_at") and (s.get("ended_at") is None or r["ended_at"] > s["ended_at"]):
            s["ended_at"] = r["ended_at"]
        if r.get("started_at") and (s.get("started_at") is None or r["started_at"] < s["started_at"]):
            s["started_at"] = r["started_at"]
        if r.get("outcome") != "success":
            s["outcome"] = r["outcome"] if s["outcome"] == "success" else s["outcome"]
    out = []
    for s in sessions.values():
        if s.get("started_at") and s.get("ended_at"):
            s["duration_s"] = round((s["ended_at"] - s["started_at"]).total_seconds(), 1)
        out.append(clean(s))
    return out, attempts
