"""Records a script logged with `trials_db.log.Session` on a Pi, from its queue file.

The Pis have no MONGODB_URI, so `log.Session` appends each record to `~/trials_db_queue.jsonl`
there, and refresh.sh copies that file back. Records go through the same build as everything
else: the name check, `scrub()`, the upsert and the export.

A script run through `arm_power.py` already has a session, from `arm_power.log`. Its logged
session is folded into that one (the arm_power session whose run contains the logged start),
and its attempts are renamed to match, so the run is counted once. A logged session with no
arm_power run around it (a script run without the relay) keeps its own `_id`. Sessions logged
with `dry_run=True` (a simulated arm) and their attempts are left out.
"""

from __future__ import annotations

import datetime as dt
import json
import os

from ..db import utc

TIME_KEYS = ("started_at", "ended_at", "released_at")
SLACK = dt.timedelta(seconds=5)
# The arm_power session's own fields, which a logged session doesn't replace.
KEEP = {"_id", "started_at", "ended_at", "duration_s", "relay", "left_on", "source", "pi", "script",
        "args", "exit_code", "script_session", "files", "videos", "schema", "imported_at"}


def _read(path):
    sessions, attempts = {}, {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                doc = rec["doc"]
                coll = rec["collection"]
            except (ValueError, KeyError, TypeError):
                raise ValueError(f"{path}, line {n}: not a trials_db.log record")
            for k in TIME_KEYS:
                if isinstance(doc.get(k), str):
                    doc[k] = utc(doc[k])
            # A session is logged at its start and again at its end; the last line wins.
            (sessions if coll == "sessions" else attempts)[doc["_id"]] = doc
    return sessions, list(attempts.values())


def build(path, arm_sessions):
    """(new sessions, attempts, {arm_power session _id: fields to add}) from a queue file."""
    if not path or not os.path.exists(path):
        return [], [], {}
    logged, attempts = _read(path)
    runs = sorted((s for s in arm_sessions if s.get("script") and s.get("started_at")),
                  key=lambda s: s["started_at"])

    remap, skip = {}, set()
    for sid, doc in logged.items():
        if doc.get("dry_run"):
            skip.add(sid)
            continue
        t = doc.get("started_at")
        for s in runs:
            end = s.get("ended_at") or (s.get("relay") or {}).get("off_at")
            if t and s["started_at"] - SLACK <= t and (end is None or t <= end + SLACK):
                remap[sid] = s["_id"]
                break

    new_sessions, updates = [], {}
    for sid, doc in logged.items():
        if sid in skip:
            continue
        if sid in remap:
            updates[remap[sid]] = {k: v for k, v in doc.items() if k not in KEEP}
        else:
            new_sessions.append(doc)

    out = []
    for a in attempts:
        sid = a.get("session_id")
        if sid in skip:
            continue
        if sid in remap:
            a["_id"] = remap[sid] + a["_id"][len(sid):]
            a["session_id"] = remap[sid]
        out.append(a)
    return new_sessions, out, updates
