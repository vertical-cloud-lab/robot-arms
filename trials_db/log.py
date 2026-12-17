"""Log a new session and its attempts as they happen.

    from trials_db.log import Session

    with Session(task="auger_cycle_test", script="cycle_test.py", issue=82, pr=83) as s:
        for leg in ...:
            s.attempt(task="auger_cycle_leg", index=leg, started_at=t0, ended_at=t1,
                      outcome="success", params={"direction": "clips_to_box"},
                      metrics={"grip_closed_mm": 37.5}, files=[{"kind": "trace", "url": ...}])

Each record goes to MongoDB as soon as it's logged, so a crash still leaves what ran. Where
MONGODB_URI isn't set (the Pis don't have it), records are appended to a JSONL queue instead
(`TRIALS_DB_QUEUE`, default ~/trials_db_queue.jsonl). On mpzy, refresh.sh copies the queue back
and builds it in (sources/queue.py), folding each logged session into the arm_power.py session
it ran in. Elsewhere, `python -m trials_db.log push <queue.jsonl>` uploads one as it is. Pass
dry_run=True to Session when the arm is simulated, so the refresh leaves it out.

Rules, because the database is published: lab members' names are fine (they're listed in
lab_members.txt; add a new member there), but say "a person" for anyone else. No hostnames, IPs
or credentials. Free text goes through scrub(). The 50 Hz joint streams and video don't go in:
link to them under `files` and `videos`.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import socket
import sys

from . import db


def _now():
    return dt.datetime.now(dt.timezone.utc)


class _Sink:
    def __init__(self):
        self.db = None
        self.queue = None
        if os.environ.get("MONGODB_URI"):
            self.db = db.connect()
        else:
            self.queue = os.path.expanduser(os.environ.get("TRIALS_DB_QUEUE", "~/trials_db_queue.jsonl"))

    def put(self, collection, doc):
        doc = db.clean(doc)
        if self.db is not None:
            self.db[collection].replace_one({"_id": doc["_id"]}, doc, upsert=True)
        else:
            with open(self.queue, "a") as f:
                f.write(json.dumps({"collection": collection, "doc": doc},
                                   default=lambda o: o.isoformat() if isinstance(o, dt.datetime) else str(o)) + "\n")


class Session:
    """One script run with the arm powered. Use as a context manager; it records its own end."""

    def __init__(self, task, script=None, args=None, issue=None, pr=None, pi=None, code=None,
                 campaign=None, counted=False, notes=None, started_at=None, **extra):
        self.started_at = db.utc(started_at) if started_at else _now()
        self.id = db.session_id(self.started_at)
        self.n = 0
        self.outcomes = {}
        self.sink = _Sink()
        self.doc = {
            "_id": self.id, "task": task, "script": script,
            "args": db.scrub(" ".join(args) if isinstance(args, (list, tuple)) else args),
            "started_at": self.started_at, "issue": issue, "pr": pr,
            "pi": pi or _pi_label(), "code": code, "campaign": campaign, "counted": counted,
            "notes": db.scrub(notes), "schema": db.SCHEMA_VERSION, "source": {"logger": "trials_db.log"},
            **extra,
        }
        self.sink.put("sessions", self.doc)

    def attempt(self, task, outcome, index=None, started_at=None, ended_at=None, kind="run", **fields):
        """Record one attempt. `outcome` is one of db.OUTCOMES."""
        if outcome not in db.OUTCOMES:
            raise ValueError(f"outcome must be one of {db.OUTCOMES}, not {outcome!r}")
        self.n += 1
        index = self.n if index is None else index
        started_at = db.utc(started_at) if started_at else _now()
        ended_at = db.utc(ended_at) if ended_at else None
        for k in ("notes", "stop_reason"):
            if k in fields:
                fields[k] = db.scrub(fields[k])
        doc = {
            "_id": f"{self.id}/{kind}{index:04d}" if isinstance(index, int) else f"{self.id}/{index}",
            "session_id": self.id, "task": task, "kind": kind, "index": index,
            "started_at": started_at, "ended_at": ended_at,
            "duration_s": round((ended_at - started_at).total_seconds(), 2) if ended_at else None,
            "outcome": outcome, "pi": self.doc["pi"], "issue": self.doc["issue"], "pr": self.doc["pr"],
            "code": self.doc["code"], "campaign": self.doc["campaign"], "counted": self.doc["counted"],
            "schema": db.SCHEMA_VERSION, "source": {"logger": "trials_db.log"},
            **fields,
        }
        self.outcomes[outcome] = self.outcomes.get(outcome, 0) + 1
        self.sink.put("attempts", doc)
        return doc["_id"]

    def end(self, outcome=None, exit_code=None, stop_reason=None, **fields):
        self.doc.update(ended_at=_now(), exit_code=exit_code, n_attempts=self.n,
                        attempt_outcomes=dict(self.outcomes), stop_reason=db.scrub(stop_reason), **fields)
        self.doc["duration_s"] = round((self.doc["ended_at"] - self.started_at).total_seconds(), 1)
        self.doc["outcome"] = outcome or ("success" if exit_code in (0, None) else "error")
        self.sink.put("sessions", self.doc)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            self.end(exit_code=0)
        elif exc_type is KeyboardInterrupt:
            self.end(outcome="aborted", exit_code=130, stop_reason="interrupted")
        else:
            self.end(outcome="error", exit_code=1, stop_reason=f"{exc_type.__name__}: {exc}")
        return False


def _pi_label():
    """'mpzy' or 'eufi' from the hostname's tag-style suffix; never the hostname itself."""
    h = socket.gethostname().lower()
    for tag in ("mpzy", "eufi", "76zj"):
        if tag in h:
            return tag
    return None


def push(path):
    """Upload a JSONL queue written where MONGODB_URI wasn't set."""
    d = db.connect()
    n = 0
    with open(path) as f:
        for line in f:
            rec = json.loads(line)
            doc = rec["doc"]
            for k in ("started_at", "ended_at", "released_at", "imported_at"):
                if isinstance(doc.get(k), str):
                    doc[k] = db.utc(doc[k])
            d[rec["collection"]].replace_one({"_id": doc["_id"]}, doc, upsert=True)
            n += 1
    print(f"pushed {n} records from {path}")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "push":
        push(sys.argv[2])
    else:
        print(__doc__)
