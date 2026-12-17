"""Look things up in the trials database.

    python -m trials_db.query summary                         # counts by task and outcome, hours, dates
    python -m trials_db.query attempts --task auger_cycle_leg --outcome stopped
    python -m trials_db.query attempts --since 2026-12-11 --until 2026-12-12 --limit 20
    python -m trials_db.query session s-20261211T023227Z      # one session and its attempts
    python -m trials_db.query csv --task auger_cycle_leg > legs.csv   # flat table for a spreadsheet

Reads MongoDB (MONGODB_URI) by default. Without the URI, point --jsonl at a folder holding
sessions.jsonl and attempts.jsonl (the export on Hugging Face, or `build --out`).
"""

from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import sys

from . import db


class _Jsonl:
    def __init__(self, folder):
        self.data = {}
        for name in ("sessions", "attempts"):
            with open(os.path.join(folder, f"{name}.jsonl")) as f:
                docs = [json.loads(l) for l in f]
            for d in docs:
                for k in ("started_at", "ended_at", "released_at", "imported_at"):
                    if isinstance(d.get(k), str):
                        d[k] = db.utc(d[k])
            self.data[name] = docs

    def find(self, name, flt):
        def ok(d):
            for k, v in flt.items():
                if isinstance(v, dict):
                    x = d.get(k)
                    if x is None:
                        return False
                    if "$gte" in v and not x >= v["$gte"]:
                        return False
                    if "$lt" in v and not x < v["$lt"]:
                        return False
                elif d.get(k) != v:
                    return False
            return True
        return sorted((d for d in self.data[name] if ok(d)), key=lambda d: (str(d.get("started_at")), d["_id"]))


class _Mongo:
    def __init__(self):
        self.db = db.connect()

    def find(self, name, flt):
        return list(self.db[name].find(flt).sort([("started_at", 1), ("_id", 1)]))


def _filter(a):
    f = {}
    if getattr(a, "task", None):
        f["task"] = a.task
    if getattr(a, "outcome", None):
        f["outcome"] = a.outcome
    rng = {}
    if getattr(a, "since", None):
        rng["$gte"] = db.utc(a.since + ("T00:00:00Z" if len(a.since) == 10 else ""))
    if getattr(a, "until", None):
        rng["$lt"] = db.utc(a.until + ("T00:00:00Z" if len(a.until) == 10 else ""))
    if rng:
        f["started_at"] = rng
    return f


def _fmt_t(t):
    return t.strftime("%Y-%m-%d %H:%M:%S") if t else "-"


def cmd_summary(src, a):
    sessions = src.find("sessions", {})
    attempts = src.find("attempts", {})
    by = collections.defaultdict(collections.Counter)
    first, last = {}, {}
    for x in attempts:
        by[x["task"]][x.get("outcome")] += 1
        t = x.get("started_at")
        if t:
            first[x["task"]] = min(first.get(x["task"], t), t)
            last[x["task"]] = max(last.get(x["task"], t), t)
    hours = sum((s.get("duration_s") or 0) for s in sessions) / 3600
    print(f"{len(sessions)} sessions ({hours:.1f} h of script time), {len(attempts)} attempts\n")
    print(f"{'task':<20} {'n':>5}  {'success':>7}  {'other outcomes':<38} first .. last")
    for task in sorted(by, key=lambda t: first.get(t) or db.utc("2100-01-01T00:00:00Z")):
        c = by[task]
        other = ", ".join(f"{k} {v}" for k, v in sorted(c.items(), key=lambda kv: str(kv[0])) if k != "success")
        print(f"{task:<20} {sum(c.values()):>5}  {c.get('success', 0):>7}  {other:<38} "
              f"{_fmt_t(first.get(task))[:10]} .. {_fmt_t(last.get(task))[:10]}")


def cmd_attempts(src, a):
    rows = src.find("attempts", _filter(a))
    for x in rows[: a.limit]:
        why = x.get("stop_reason") or x.get("notes") or ""
        print(f"{x['_id']:<36} {x['task']:<17} {x.get('outcome', '-'):<8} {x.get('grade') or '':<2} "
              f"{_fmt_t(x.get('started_at'))}  {why[:70]}")
    if len(rows) > a.limit:
        print(f"... {len(rows) - a.limit} more (--limit)")


def cmd_session(src, a):
    s = src.find("sessions", {"_id": a.id})
    if not s:
        print("no such session", file=sys.stderr)
        return 1
    print(json.dumps(s[0], default=str, indent=1)[:6000])
    for x in src.find("attempts", {"session_id": a.id}):
        print(f"  {x['_id']:<36} {x.get('outcome', '-'):<8} {x.get('grade') or '':<2} {x.get('duration_s', '')}")


def _flat(d, prefix=""):
    out = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_flat(v, key + "."))
        elif isinstance(v, list):
            if all(not isinstance(i, (dict, list)) for i in v):
                for i, x in enumerate(v):
                    out[f"{key}.{i + 1}"] = x
            else:
                out[key] = json.dumps(v, default=str)
        else:
            out[key] = v
    return out


def cmd_csv(src, a):
    rows = [_flat(x) for x in src.find("attempts", _filter(a))]
    rows = [{k: v for k, v in r.items() if not k.startswith(("moves", "files", "videos"))} for r in rows]
    cols = []
    for r in rows:
        cols += [k for k in r if k not in cols]
    w = csv.DictWriter(sys.stdout, fieldnames=cols)
    w.writeheader()
    for r in rows:
        w.writerow(r)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--jsonl", help="read sessions.jsonl/attempts.jsonl from this folder instead of MongoDB")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("summary")
    for name in ("attempts", "csv"):
        q = sub.add_parser(name)
        q.add_argument("--task")
        q.add_argument("--outcome")
        q.add_argument("--since", help="YYYY-MM-DD (UTC)")
        q.add_argument("--until", help="YYYY-MM-DD (UTC), exclusive")
        q.add_argument("--limit", type=int, default=50)
    q = sub.add_parser("session")
    q.add_argument("id")
    a = p.parse_args(argv)
    src = _Jsonl(a.jsonl) if a.jsonl else _Mongo()
    return {"summary": cmd_summary, "attempts": cmd_attempts, "session": cmd_session, "csv": cmd_csv}[a.cmd](src, a) or 0


if __name__ == "__main__":
    sys.exit(main())
