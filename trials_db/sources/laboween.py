"""The Lab-o-ween demo on 30 Oct 2026 (issue #56): two up/down runs, then a loop of up to 30
passes of `Up_and_Down.py --cycles 3`. It ran before arm_power.py's log existed, and its files
are only on mpzy, in `~/laboween/` (copy them with rsync, as in arm_power.py's docstring).
"""

from __future__ import annotations

import csv
import glob
import os
import re

from ..db import REPO, clean, session_id, utc

ISSUE = 56
CODE = {"repo": REPO, "path": "PiPER Sandbox Scripts/Arm Control/Up_and_Down.py"}
LOOP_ARGS = "--cycles 3 --lift-deg 30 --deg-s 20 --speed 25 --go"


def _trace(path):
    """Start, end and peak |current| per joint from an Up_and_Down.py trace."""
    t0 = t1 = None
    peak = [0.0] * 6
    with open(path, newline="") as f:
        for row in csv.DictReader(f):
            t = float(row["t_unix"])
            t0 = t if t0 is None else t0
            t1 = t
            for j in range(6):
                v = row.get(f"current_j{j + 1}_a")
                if v not in (None, ""):
                    peak[j] = max(peak[j], abs(float(v)))
    return utc(t0), utc(t1), [round(p, 2) for p in peak]


def _log(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    m = re.search(r"completed (\d+)/(\d+) cycles", text)
    plan = re.search(r"(\d+) up/down cycle\(s\) in all at up to ([\d.]+) deg/s", text)
    dropped = re.search(r"dropped \(deg\): (.*)$", text, re.M)
    return {
        "cycles_done": int(m.group(1)) if m else 0,
        "cycles_planned": int(m.group(2)) if m else (int(plan.group(1)) if plan else None),
        "top_speed_deg_s": float(plan.group(2)) if plan else None,
        "dropped_after_disable": dropped.group(1).strip() if dropped else None,
    }


def build(mpzy_dir, hf_base=None):
    d = os.path.join(mpzy_dir, "laboween")
    if not os.path.isdir(d):
        return [], []
    sessions, attempts = [], []

    def files(*names):
        if not hf_base:
            return []
        return [{"kind": "trace" if n.endswith(".csv") else "log", "url": f"{hf_base}/mpzy/laboween/{n}"}
                for n in names]

    def attempt(sid, slug, idx, log, trace, extra=None):
        t0, t1, peak = _trace(os.path.join(d, trace))
        info = _log(os.path.join(d, log))
        done = info["cycles_done"]
        planned = info["cycles_planned"]
        a = {
            "_id": f"{sid}/{slug}", "session_id": sid, "task": "up_down", "kind": "run" if slug == "run" else "pass",
            "index": idx, "started_at": t0, "ended_at": t1, "duration_s": round((t1 - t0).total_seconds(), 1),
            "outcome": "success" if planned and done == planned else "failure",
            "params": {"cycles": planned, "top_speed_deg_s": info["top_speed_deg_s"]} | (extra or {}),
            "metrics": {"cycles_done": done, "max_abs_current_a": peak,
                        "dropped_after_disable_deg": info["dropped_after_disable"]},
            "issue": ISSUE, "pi": "mpzy", "code": CODE, "counted": False,
            "files": files(log, trace),
            "source": {"pi": "mpzy", "path": f"~/laboween/{log}"},
        }
        return clean(a)

    for n in (1, 2):
        log, trace = f"arm_run{n}.log", f"arm_run{n}_trace.csv"
        if not os.path.exists(os.path.join(d, trace)):
            continue
        t0, t1, _ = _trace(os.path.join(d, trace))
        sid = session_id(t0)
        a = attempt(sid, "run", 1, log, trace)
        attempts.append(a)
        sessions.append(clean({
            "_id": sid, "task": "up_down", "script": "Up_and_Down.py", "started_at": t0, "ended_at": t1,
            "duration_s": a["duration_s"], "outcome": a["outcome"], "pi": "mpzy", "issue": ISSUE, "code": CODE,
            "files": files(log, trace), "counted": False,
            "notes": f"Lab-o-ween warm-up run {n}, before the demo loop.",
            "source": {"pi": "mpzy", "path": f"~/laboween/{log}"},
        }))

    passes = sorted(glob.glob(os.path.join(d, "loop_*.log")), key=lambda p: int(re.search(r"loop_(\d+)", p).group(1)))
    loop = []
    for p in passes:
        i = int(re.search(r"loop_(\d+)", p).group(1))
        loop.append((i, f"loop_{i}.log", f"loop_{i}.csv"))
    if loop:
        t0, _, _ = _trace(os.path.join(d, loop[0][2]))
        sid = session_id(t0)
        for i, log, trace in loop:
            attempts.append(attempt(sid, f"pass{i:02d}", i, log, trace, {"script_args": LOOP_ARGS}))
        mine = [a for a in attempts if a["session_id"] == sid]
        stop = os.path.exists(os.path.join(d, "STOP"))
        sessions.append(clean({
            "_id": sid, "task": "up_down_loop", "script": "arm_loop.sh -> Up_and_Down.py", "args": LOOP_ARGS,
            "started_at": mine[0]["started_at"], "ended_at": mine[-1]["ended_at"],
            "duration_s": round((mine[-1]["ended_at"] - mine[0]["started_at"]).total_seconds(), 1),
            "outcome": "success" if all(a["outcome"] == "success" for a in mine) else "failure",
            "n_attempts": len(mine), "pi": "mpzy", "issue": ISSUE, "code": CODE, "counted": False,
            "files": files("arm_loop.sh"),
            "notes": (f"Lab-o-ween demo loop: {len(mine)} passes of 3 up/down cycles, 4 s apart"
                      + (", ended by a person (the STOP file) before the 30-pass limit." if stop and len(mine) < 30 else ".")),
            "source": {"pi": "mpzy", "path": "~/laboween/"},
        }))
    return sessions, attempts
