"""Attempts from PR #83's auger pick-and-place sessions (Powder-Doser Workflow 1), 3-12 Dec 2026.

Reads the CSVs the scripts wrote, pinned to one commit of PR #83's branch with `git show`, so
it works from any clone that has fetched that branch:

- graded runs (`auger_test.py`): `results.csv` (one row per run, graded A-F), plus each move's
  peak and jump currents from `currents.csv`;
- step checks (`auger_test.py --until ...`): the practice folders;
- cycle-test legs (`cycle_test.py`): `cycles.csv` (one row per leg), `moves.csv` (each move's
  peak and jump currents), `gear.csv`/`drift.csv` (where the auger landed, from the video), and
  `events.csv` (warnings and stops).

The sessions themselves come from mpzy's arm_power.log (`sources/arm_power.py`); `build()` takes
those so each attempt gets its session's _id, and returns extra files and videos for them.
"""

from __future__ import annotations

import csv
import glob
import io
import os
import subprocess

from ..db import REPO, clean, gh_url, num, scrub, utc

COMMIT = "459196e36185edf8ff2f1b65a1cb1411a57f735a"  # PR #83's branch head, claude/issue-82-20261123-2331
BRANCH = "claude/issue-82-20261123-2331"
D = "PiPER Sandbox Scripts/Powder-Doser Workflow 1/"
ISSUE, PR = 82, 83

GRADE_OUTCOME = {"A": "success", "B": "partial", "C": "failure", "D": "failure", "F": "failure"}

# What each graded or practice run's folder holds besides results.csv: (log, trace, readme)
RUN_FILES = {
    ("20261204-014019Z", 1): ["session-20261204/logs/run1_log.txt"],
    ("20261204-015055Z", 2): ["session-20261204/logs/run2_log.txt"],
    ("20261204-015839Z", 3): ["session-20261204/logs/run3-4_log.txt"],
    ("20261204-015839Z", 4): ["session-20261204/logs/run3-4_log.txt"],
    ("20261210-212118Z", 5): ["session-20261210/logs/run5_log.txt", "session-20261210/traces/run05.csv"],
    ("20261210-220335Z", 6): ["session-20261210/white-end/logs/run6_log.txt", "session-20261210/white-end/traces/run06.csv",
                              "session-20261210/white-end/README.md"],
    ("20261210-224703Z", 7): ["session-20261210/run7/logs/run7_log.txt", "session-20261210/run7/traces/run07.csv",
                              "session-20261210/run7/README.md"],
    ("20261210-232528Z", 1): ["session-20261210/back-to-clips/logs/run_log.txt",
                              "session-20261210/back-to-clips/traces/spot1_run01.csv",
                              "session-20261210/back-to-clips/README.md"],
}
SESSION_README = {"20261204": "session-20261204/README.md", "20261210": "session-20261210/README.md"}

# Step checks: script session -> (folder with results.csv or None, extra files)
STEP_CHECKS = {
    "20261204-012814Z": (None, []),
    "20261204-013343Z": ("session-20261204/practice2/results.csv", []),
    "20261204-014231Z": ("session-20261204/practice3/results.csv", []),
    "20261210-211528Z": (None, ["session-20261210/logs/free_moves_log.txt", "session-20261210/traces/free_moves.csv"]),
}

# Cycle tests: folder -> trace layout ("files" = traces/legNNNN.csv, "tar" = traces.tar.xz)
CYCLE_DIRS = [
    ("session-20261210/cycles", "files", "session-20261210/cycles/README.md"),
    ("session-20261211/cycles/session1", "files", "session-20261211/cycles/README.md"),
    ("session-20261211/cycles/session2", "files", "session-20261211/cycles/README.md"),
    ("session-20261211/cycles/session3", "tar", "session-20261211/cycles/README.md"),
    ("session-20261211/speed/run", "tar", "session-20261211/speed/README.md"),
    ("session-20261212/speed/run", "tar", "session-20261212/speed/README.md"),
]

# Legs whose failure the CSVs don't show, from session-20261210/cycles/drift/README.md.
LEG_OVERRIDES = {
    ("session-20261210/cycles", 8): ("failure", "the push came down on the clip instead of between the clips"),
    ("session-20261210/cycles", 9): ("failure", "the fingers stopped at 57.3 mm, not on the tube, and closed empty "
                                                "to 36.2 mm after the pull"),
}

VIDEOS = {
    # script session -> YouTube edits that show it (from PR #83's highlights READMEs)
    "20261204": [("https://www.youtube.com/watch?v=SLOu14lP1x4", "28 s highlight of the 4 Dec runs (highlights-20261203)")],
    "20261210": [("https://www.youtube.com/watch?v=2_wo0vxc-cA", "62 s highlight of 10 Dec: runs 5-7, box to clips, cycle tests 1-2")],
    "20261211-005412Z": [("https://www.youtube.com/watch?v=2_wo0vxc-cA", "62 s highlight; this cycle test at 92x")],
    "20261211-023228Z": [("https://www.youtube.com/watch?v=mh68Wfz1ZEA", "the 3-hour cycle test")],
    "20261212-004202Z": [("https://www.youtube.com/watch?v=7RwugSSonzU", "the speed test at 5-21x")],
}


def _show(path, binary=False):
    spec = f"{COMMIT}:{D}{path}"
    out = subprocess.run(["git", "show", spec], capture_output=True)
    if out.returncode:
        err = out.stderr.decode("utf-8", errors="replace").strip()
        # Is the file just not at that commit? Callers skip the optional ones (moves.csv,
        # events.csv...). Asking the commit's tree needs no file contents, so this works in a
        # blobless clone; git show's own message can't tell, since it says "does not exist"
        # after a failed fetch too.
        ls = subprocess.run(["git", "ls-tree", "--name-only", COMMIT, "--", D + path], capture_output=True)
        if ls.returncode == 0 and not ls.stdout.strip():
            raise subprocess.CalledProcessError(out.returncode, ["git", "show", spec], stderr=err)
        # Anything else (no network, a partial clone whose token has expired, a missing commit)
        # would drop data silently if a caller skipped it, so stop the build instead.
        raise RuntimeError(f"git show {spec} failed: {err}")
    return out.stdout if binary else out.stdout.decode("utf-8", errors="replace")


def _rows(path):
    return list(csv.DictReader(io.StringIO(_show(path))))


def _url(path):
    return gh_url(COMMIT, D + path)


class _Local:
    """A local copy of mpzy's results/ folder, for sessions not yet on any branch."""

    def __init__(self, root, hf_base=None):
        self.root, self.hf_base = root, hf_base

    def rows(self, path):
        full = os.path.join(self.root, path)
        if not os.path.exists(full):
            raise subprocess.CalledProcessError(1, ["open", full])
        with open(full, newline="", encoding="utf-8", errors="replace") as f:
            return list(csv.DictReader(f))

    def url(self, path):
        return f"{self.hf_base}/mpzy/results/{path}" if self.hf_base else None


def _kind(path):
    if "/traces/" in path or path.endswith((".tar.xz",)) or path.startswith("traces"):
        return "trace"
    return {"txt": "log", "md": "readme", "csv": "data", "json": "data", "jpg": "image", "png": "image"}.get(
        path.rsplit(".", 1)[-1], "data")


def _files(paths):
    return [{"kind": _kind(p), "url": _url(p)} for p in paths]


def _six(row, fmt):
    vals = [num(row.get(fmt.format(j))) for j in range(1, 7)]
    return vals if any(v is not None for v in vals) else None


def _move(row):
    return clean({"step": row.get("step"), "current_a": _six(row, "j{}_a"), "jump_a": _six(row, "jump_j{}_a"),
                  "spike_limit_a": _six(row, "spike_j{}_a"), "grip_effort_nm": num(row.get("grip_effort_nm"))})


def _code(path):
    return {"repo": REPO, "branch": BRANCH, "commit": COMMIT, "path": D + path}


def _graded(row, sid, results_path, moves, direction):
    sess, run = row["session"], int(row["run"])
    grade = (row.get("grade") or "").strip() or None
    extra = RUN_FILES.get((sess, run), [])
    readme = SESSION_README.get(sess[:8])
    metrics = {
        "seconds": num(row.get("seconds")),
        "holder": clean({k: num(row.get(f"holder_{k}")) for k in ("x", "y", "z", "yaw", "fit_px")}),
        "box": clean({k: num(row.get(f"box_{k}")) for k in ("x", "y", "z", "yaw", "fit_px")}),
        "grip_closed_mm": num(row.get("grip_closed_mm")),
        "grip_after_pull_mm": num(row.get("grip_after_pull_mm")),
        "grip_before_release_mm": num(row.get("grip_before_release_mm")),
        "grip_in_box_mm": num(row.get("grip_in_box_mm")),
        "auger_in_box": clean({"x": num(row.get("auger_in_box_x")), "y": num(row.get("auger_in_box_y")),
                               "yaw": num(row.get("auger_in_box_yaw"))}),
    }
    return {
        "_id": f"{sid}/run{run}",
        "session_id": sid,
        "task": "auger_pick_place",
        "kind": "run",
        "index": run,
        "started_at": utc(row["time_utc"]) if row.get("time_utc") else None,
        "duration_s": num(row.get("seconds")),
        "outcome": GRADE_OUTCOME.get(grade),
        "grade": grade,
        "suggested_grade": (row.get("suggested") or "").strip() or None,
        "stop_reason": scrub(row.get("why")) if grade != "A" else None,
        "why": scrub(row.get("why")),
        "grader_note": scrub(row.get("note")) or None,
        "params": {"spot": num(row.get("spot")), "run": run, "direction": direction, "script_session": sess},
        "metrics": metrics,
        "moves": moves or None,
        "files": _files(extra + [results_path] + ([readme] if readme else [])),
        "code": _code("auger_test.py"),
        "issue": ISSUE, "pr": PR, "pi": "mpzy", "counted": False,
        "source": {"repo": REPO, "branch": BRANCH, "commit": COMMIT, "path": D + results_path},
    }


def build(sessions):
    """(attempts, session_updates) given the sessions from arm_power.build()."""
    by_script = {s["script_session"]: s for s in sessions if s.get("script_session")}
    attempts, updates = [], {}

    def upd(sid, files=(), videos=(), **kw):
        u = updates.setdefault(sid, {"files": [], "videos": []})
        u["files"] += list(files)
        u["videos"] += list(videos)
        u.update(kw)

    # Graded runs, with each move's currents where currents.csv has them.
    currents = {}
    for cpath in ("session-20261210/currents.csv", "session-20261210/back-to-clips/currents.csv"):
        for r in _rows(cpath):
            currents.setdefault((r["session"], r["run"]), []).append(_move(r))
    for rpath, direction in (("session-20261204/results.csv", "clips_to_box"),
                             ("session-20261210/results.csv", "clips_to_box"),
                             ("session-20261210/back-to-clips/results.csv", "box_to_clips")):
        for row in _rows(rpath):
            s = by_script.get(row["session"])
            if s is None:
                raise KeyError(f"no arm_power session for {row['session']}")
            moves = currents.get((row["session"], row["run"]))
            a = _graded(row, s["_id"], rpath, moves, direction)
            if direction == "box_to_clips":
                a["grade_back"] = (row.get("back_grade") or "").strip() or None
            attempts.append(clean(a))
            vids = VIDEOS.get(row["session"][:8], [])
            upd(s["_id"], files=a["files"], videos=[{"url": u, "note": n} for u, n in vids])

    # Step checks
    for sess, (rpath, extra) in STEP_CHECKS.items():
        s = by_script[sess]
        until = "above" if "until above" in (s.get("args") or "") else "grasp"
        row = _rows(rpath)[0] if rpath else None
        grade = (row or {}).get("grade") or None
        practice_moves = [m for (ss, run), ms in currents.items() if ss == sess for m in ms]
        a = {
            "_id": f"{s['_id']}/check",
            "session_id": s["_id"],
            "task": "auger_step_check",
            "kind": "check",
            "index": 1,
            "started_at": utc(row["time_utc"]) if row else s["started_at"],
            "ended_at": None if row else s.get("ended_at"),
            "duration_s": num(row.get("seconds")) if row else s.get("duration_s"),
            "params": {"until": until, "spot": 1, "script_session": sess},
            "outcome": (GRADE_OUTCOME.get(grade) if grade else ("success" if s.get("exit_code") == 0 else "error")),
            "grade": grade,
            "why": scrub(row.get("why")) if row else None,
            "stop_reason": scrub(row.get("why")) if grade and grade != "A" else None,
            "metrics": {"grip_closed_mm": num(row.get("grip_closed_mm"))} if row else None,
            "moves": practice_moves or None,
            "notes": (f"Stopped on purpose at '{until}' to check the plan one step at a time."),
            "files": _files(([rpath] if rpath else []) + extra),
            "code": _code("auger_test.py"),
            "issue": ISSUE, "pr": PR, "pi": "mpzy", "counted": False,
            "source": {"repo": REPO, "branch": BRANCH, "commit": COMMIT, "path": D + (rpath or "")} if rpath
            else {"pi": "mpzy", "path": "~/arm_power.log"},
        }
        attempts.append(clean(a))
        upd(s["_id"], files=a["files"])

    # Calibration: the two runs PR #83 documents, and the result
    cal = {"20261203T234648Z": "calibration-20261203/run1_log.txt", "20261204T000057Z": "calibration-20261203/run2_log.txt"}
    for s in sessions:
        if s.get("task") == "camera_calibration":
            key = s["_id"][2:]
            files = ["calibration-20261203/README.md"] + ([cal[key]] if key in cal else [])
            if key == "20261204T000057Z":
                files.append("calibration.json")
            upd(s["_id"], files=_files(files))

    # Cycle tests
    for folder, layout, readme in CYCLE_DIRS:
        legs = _rows(f"{folder}/cycles.csv")
        first = utc(legs[0]["start_utc"])
        s = next((x for x in sessions if x.get("task", "").startswith("auger_")
                  and x["started_at"] <= first <= (x.get("ended_at") or first)), None)
        if s is None:
            raise KeyError(f"no session holds {folder}'s first leg at {first}")
        source = {"repo": REPO, "branch": BRANCH, "commit": COMMIT, "path": D + f"{folder}/cycles.csv"}
        legs_out, events = _cycle_folder(_rows, _url, folder, layout, s, source)
        attempts += legs_out
        log = f"{folder}/run_log.txt" if folder != "session-20261210/cycles" else f"{folder}/logs/run_log.txt"
        common_files = [log, f"{folder}/cycles.csv", f"{folder}/moves.csv", readme]
        vids = VIDEOS.get(s.get("script_session") or "", []) or VIDEOS.get((s.get("script_session") or "")[:8], [])
        upd(s["_id"], files=_files(common_files + ([f"{folder}/events.csv"] if events else [])),
            videos=[{"url": u, "note": n} for u, n in vids], events=events or None, n_legs=len(legs))
    return attempts, updates


def _cycle_folder(rows, url, folder, layout, s, source):
    """One attempt per leg of a cycle test, from cycles.csv, moves.csv, gear/drift.csv and events.csv."""
    legs = rows(f"{folder}/cycles.csv")
    moves = {}
    try:
        for r in rows(f"{folder}/moves.csv"):
            moves.setdefault(int(r["leg"]), []).append(_move(r))
    except subprocess.CalledProcessError:
        pass
    gear = {}
    for name in ("gear.csv", "drift.csv"):
        try:
            for r in rows(f"{folder}/{name}"):
                gear[int(r["leg"])] = {k: num(v) for k, v in r.items() if k not in ("leg", "direction", "after")}
        except subprocess.CalledProcessError:
            pass
    events = []
    try:
        events = rows(f"{folder}/events.csv")
    except subprocess.CalledProcessError:
        pass
    warn = {}
    for e in events:
        if e.get("level") == "warn":
            warn.setdefault(int(e["leg"]), []).append(scrub(e["text"]))
    session_events = [clean({"at": utc(e["utc"]), "leg": num(e["leg"]), "level": e["level"],
                             "text": scrub(e["text"])}) for e in events]
    out = []
    for row in legs:
        leg = int(row["leg"])
        stopped = scrub(row.get("stopped")) or None
        outcome, reason = ("stopped", stopped) if stopped else ("success", None)
        if (folder, leg) in LEG_OVERRIDES:
            outcome, reason = LEG_OVERRIDES[(folder, leg)]
        trace = f"{folder}/traces/leg{leg:04d}.csv" if layout == "files" else f"{folder}/traces.tar.xz"
        metrics = {k: num(row.get(k)) for k in (
            "seconds", "grip_closed_mm", "grip_eased_mm", "grip_after_pull_mm", "grip_before_release_mm",
            "edge_mm", "gear_mm", "gear_off_mm", "pick_in_box_mm", "a_mm", "look_s", "warnings",
            "motor_max_c", "driver_max_c")}
        if leg in gear:
            metrics["video"] = gear[leg]
        trace_url = url(trace)
        a = {
            "_id": f"{s['_id']}/leg{leg:04d}",
            "session_id": s["_id"],
            "task": "auger_cycle_leg",
            "kind": "leg",
            "index": leg,
            "started_at": utc(row["start_utc"]),
            "released_at": utc(row.get("released_utc")) if row.get("released_utc") else None,
            "ended_at": utc(row["end_utc"]) if row.get("end_utc") else None,
            "duration_s": num(row.get("seconds")),
            "outcome": outcome,
            "stop_reason": reason,
            "warnings": warn.get(leg),
            "params": {"cycle": num(row.get("cycle")),
                       "direction": {"out": "clips_to_box", "in": "box_to_clips"}.get(row.get("direction"), row.get("direction")),
                       "speed": num(row.get("speed")), "pause_s": num(row.get("pause_s")),
                       "script_session": s.get("script_session")},
            "metrics": metrics,
            "moves": moves.get(leg),
            "files": [{"kind": "trace", "url": trace_url,
                       "note": None if layout == "files" else f"traces/leg{leg:04d}.csv inside the archive"}] if trace_url else None,
            "code": _code("cycle_test.py"),
            "issue": ISSUE, "pr": PR, "pi": "mpzy", "counted": False,
            "source": source,
        }
        out.append(clean(a))
    return out, session_events


def build_local(results_dir, sessions, known_ids, hf_base=None):
    """Attempts from a copy of mpzy's results/ folder that aren't already in `known_ids`.

    This is how sessions run after PR #83's pinned commit get in: copy the CSVs back from the Pi
    (`rsync -a --include='*/' --include='*.csv' --exclude='*' ...results/ /tmp/mpzy/results/`)
    and rebuild. Graded runs come from every results.csv, legs from cycles/<session>/cycles.csv.
    """
    if not results_dir or not os.path.isdir(results_dir):
        return [], {}
    r = _Local(results_dir, hf_base)
    by_script = {s["script_session"]: s for s in sessions if s.get("script_session")}
    attempts, updates = [], {}
    for cyc in sorted(glob.glob(os.path.join(results_dir, "cycles", "*", "cycles.csv"))):
        sess = os.path.basename(os.path.dirname(cyc))
        s = by_script.get(sess)
        if s is None:
            continue
        folder = f"cycles/{sess}"
        layout = "files"
        source = {"pi": "mpzy", "path": f"~/robot-arms/{D}results/{folder}/cycles.csv"}
        legs, events = _cycle_folder(r.rows, r.url, folder, layout, s, source)
        new = [a for a in legs if a["_id"] not in known_ids]
        if new:
            attempts += new
            updates[s["_id"]] = {"files": [], "videos": [], "events": events or None, "n_legs": len(legs)}
    currents = {}
    for cpath in glob.glob(os.path.join(results_dir, "**", "currents.csv"), recursive=True):
        rel = os.path.relpath(cpath, results_dir)
        for row in r.rows(rel):
            currents.setdefault((row["session"], row["run"]), []).append(_move(row))
    for rpath in sorted(glob.glob(os.path.join(results_dir, "**", "results.csv"), recursive=True)):
        rel = os.path.relpath(rpath, results_dir)
        direction = "box_to_clips" if "back-to-clips" in rel or "from-box" in rel else "clips_to_box"
        for row in r.rows(rel):
            s = by_script.get(row.get("session"))
            if s is None or s.get("task") == "auger_step_check":
                continue
            a = _graded(row, s["_id"], rel, currents.get((row["session"], row["run"])), direction)
            if a["_id"] in known_ids:
                continue
            a["files"] = [{"kind": "data", "url": r.url(rel)}] if r.url(rel) else None
            a["source"] = {"pi": "mpzy", "path": f"~/robot-arms/{D}results/{rel}"}
            attempts.append(clean(a))
    return attempts, updates
