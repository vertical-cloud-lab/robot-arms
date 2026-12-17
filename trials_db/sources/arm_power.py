"""Sessions from mpzy's `~/arm_power.log`, and the attempts its own session logs describe.

`arm_power.py` (PiPER Sandbox Scripts/Arm Control) switches the arm's relay on, runs a script,
and switches it off. Since 3 Nov 2026 it has written one line per event to `~/arm_power.log`
and each script's output to `~/arm_power_runs/<start>.log`. This module turns each `run start`
into a session, each refused start and each relay window with no script into a session too,
and reads the session logs for teleop, up/down, calibration and limits checks. The auger runs'
attempts come from PR #83's CSVs instead (`sources/pr83.py`); their sessions come from here.

Copy the files first (read-only, rate-capped), e.g.:
    rsync -az --bwlimit=1000 "$CAM2_PI_USERNAME@$CAM2_PI_HOSTNAME:arm_power.log" \
        "$CAM2_PI_USERNAME@$CAM2_PI_HOSTNAME:arm_power_runs" /tmp/mpzy/
"""

from __future__ import annotations

import json
import os
import re
import shlex

from ..db import REPO, clean, gh_url, scrub, session_id, utc

PI = "mpzy"
ISSUE59_COMMIT = "819339f20c13fb309769c671b1bcce23382a1078"  # PR #60, the relay's first runs
ISSUE59_DIR = "PiPER Sandbox Scripts/runs/"
TELEOP_PATH = "PiPER Sandbox Scripts/Teleoperation/follower.py"
WF1 = "PiPER Sandbox Scripts/Powder-Doser Workflow 1/"
# PR #83's scripts, whose attempts come from their CSVs (sources/pr83.py).
WF1_SCRIPTS = ("auger_test.py", "cycle_test.py")

_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) (.*)$")


def _script_of(cmd):
    """('teleop', 'follower.py', args) from an arm_power command line."""
    try:
        parts = shlex.split(cmd)
    except ValueError:
        parts = cmd.split()
    py = [i for i, p in enumerate(parts) if p.endswith(".py")]
    if not py:
        return "other", None, ""
    i = py[0]
    script = os.path.basename(parts[i])
    args = " ".join(parts[i + 1:])
    if script == "follower.py":
        task = "teleop"
    elif script == "Up_and_Down.py":
        task = "up_down"
    elif script == "calibrate.py":
        task = "camera_calibration"
    elif script == "auger_test.py":
        task = "auger_step_check" if "--until" in args else "auger_pick_place"
    elif script == "cycle_test.py":
        task = "auger_speed_test" if "--speeds" in args else "auger_cycle_test"
    elif "arm_limits" in script:
        task = "arm_limits_check"
    else:
        task = "other"
    return task, script, scrub(args)


def parse_power_log(path):
    """Events from arm_power.log, as (datetime, text)."""
    events = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = _LINE.match(line.rstrip("\n"))
            if m:
                events.append((utc(m.group(1)), m.group(2)))
    return events


def sessions_from_power_log(path):
    """One dict per session: script runs, refused starts, and relay windows with no script."""
    events = parse_power_log(path)
    sessions = []
    power = None  # the open relay window
    run = None

    def close_power(off_t):
        nonlocal power
        if power is None:
            return
        power["off_at"] = off_t
        if not power["runs"]:
            sessions.append({
                "kind": "manual_power",
                "started_at": power["on_at"] or off_t,
                "ended_at": off_t,
                "power": power,
            })
        power = None

    for t, text in events:
        if text.startswith("relay ON"):
            # A second ON with no OFF between (e.g. around a Pi reboot) stays in the same window.
            if power is None:
                power = {"on_at": t, "runs": [], "off_refused": [], "relay_on_lines": 1}
            else:
                power["relay_on_lines"] = power.get("relay_on_lines", 1) + 1
        elif text.startswith("on: arm talking after"):
            m = re.search(r"after ([\d.]+) s", text)
            if power is not None and m:
                power["talking_after_s"] = float(m.group(1))
        elif text.startswith("run start:"):
            cmd, _, log = text[len("run start:"):].partition(" -> ")
            run = {"kind": "run", "started_at": t, "cmd": cmd.strip(), "log": os.path.basename(log.strip()),
                   "power": power}
            if power is not None:
                power["runs"].append(run)
            sessions.append(run)
        elif text.startswith("run end:"):
            m = re.search(r"exit (-?\d+)", text)
            if run is not None:
                run["ended_at"] = t
                run["exit_code"] = int(m.group(1)) if m else None
        elif text.startswith("run: left ON:"):
            if run is not None:
                run["left_on"] = scrub(text[len("run: left ON:"):].strip())
        elif text.startswith("run refused:"):
            sessions.append({"kind": "refused", "started_at": t, "ended_at": t,
                             "reason": scrub(text[len("run refused:"):].strip())})
        elif text.startswith("off refused:"):
            if power is not None:
                power["off_refused"].append({"at": t, "text": scrub(text[len("off refused:"):].strip())})
        elif text.startswith("relay OFF"):
            if power is None:  # an OFF with no ON logged (e.g. after a reboot)
                power = {"on_at": None, "runs": [], "off_refused": []}
            off_t = t
            close_power(off_t)
            run = None
        elif text.startswith("off: arm silent after") or text.startswith("off (forced): arm silent after"):
            m = re.search(r"after ([\d.]+) s", text)
            target = sessions[-1] if sessions else None
            if target is not None and target.get("power"):
                target["power"]["silent_after_s"] = float(m.group(1)) if m else None
                target["power"]["forced_off"] = text.startswith("off (forced)")
    if power is not None and not power["runs"]:
        close_power(None)
    return sessions


# --- the session logs -----------------------------------------------------------------------

def _teleop_metrics(lines):
    hello, bye, n = None, None, 0
    t0 = t_last = None
    dm_s = 0.0
    prev_t, prev_dm = None, False
    amps_max = [0.0] * 6
    q_min = [None] * 6
    q_max = [None] * 6
    late_max = 0
    grip = []
    phases = {}
    for line in lines:
        if line.startswith("@HELLO "):
            try:
                hello = json.loads(line[7:])
            except ValueError:
                pass
        elif line.startswith("@BYE "):
            try:
                bye = json.loads(line[5:])
            except ValueError:
                pass
        elif line.startswith("@S "):
            try:
                s = json.loads(line[3:])
            except ValueError:
                continue
            n += 1
            t = s.get("tpc")
            if t is not None:
                if t0 is None:
                    t0 = t
                if prev_t is not None and prev_dm:
                    dm_s += min(max(t - prev_t, 0.0), 0.5)
                prev_t, prev_dm = t, bool(s.get("dm"))
                t_last = t
            for j, a in enumerate((s.get("amps") or [])[:6]):
                if a is not None:
                    amps_max[j] = max(amps_max[j], abs(a))
            for j, q in enumerate((s.get("q") or [])[:6]):
                if q is None:
                    continue
                q_min[j] = q if q_min[j] is None else min(q_min[j], q)
                q_max[j] = q if q_max[j] is None else max(q_max[j], q)
            late_max = max(late_max, s.get("late") or 0)
            if s.get("grip") is not None:
                grip.append(s["grip"])
            ph = s.get("ph")
            if ph:
                phases[ph] = phases.get(ph, 0) + 1
    metrics = {
        "status_samples": n,
        "streamed_s": round(t_last - t0, 1) if t0 is not None and t_last is not None else None,
        "deadman_held_s": round(dm_s, 1) if n else None,
        "max_abs_current_a": [round(a, 2) for a in amps_max] if n else None,
        "joint_min_deg": q_min if n else None,
        "joint_max_deg": q_max if n else None,
        "max_late_samples": late_max if n else None,
        "grip_min_mm": min(grip) if grip else None,
        "grip_max_mm": max(grip) if grip else None,
        "phase_samples": phases or None,
    }
    return hello, bye, metrics


def _teleop_outcome(bye, exit_code):
    why = (bye or {}).get("why") or ""
    if why.startswith("refused"):
        return "refused", why
    if why.startswith("stopped"):
        return "stopped", why
    if "connection closed" in why:
        return "aborted", why
    if why.startswith("parked after"):
        return "success", why
    if exit_code not in (0, None):
        return "error", why or f"exit {exit_code}"
    return "success", why or None


def _up_down(lines):
    text = "\n".join(lines)
    m = re.search(r"completed (\d+)/(\d+) cycles", text)
    peaks = {}
    if m:
        return ("success" if m.group(1) == m.group(2) else "partial",
                None, {"cycles_done": int(m.group(1)), "cycles_planned": int(m.group(2))}, peaks)
    m2 = re.search(r"cycles? planned|--cycles (\d+)", text)
    if "enabled" not in text:
        return "refused", "did not enable (plan only, no --go)", {}, peaks
    return "failure", "did not report completed cycles", {}, peaks


def _calibration(lines):
    text = "\n".join(lines)
    metrics = {}
    m = re.search(r"the card was seen in (\d+) of (\d+) poses", text)
    if m:
        metrics["poses_seen"], metrics["poses"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"fit: RMS ([\d.]+) px \(worst pose ([\d.]+) px\), about ([\d.]+) mm median, ([\d.]+) mm worst", text)
    if m:
        metrics.update(rms_px=float(m.group(1)), worst_pose_px=float(m.group(2)),
                       median_mm=float(m.group(3)), worst_mm=float(m.group(4)))
    if "nothing sent" in text:
        i = next(k for k, l in enumerate(lines) if l.startswith("STOPPED"))
        reason = "; ".join(l.strip() for l in lines[i:i + 3] if l.strip() and not l.startswith("#"))
        return "refused", scrub(reason.replace("STOPPED: ", "")), metrics
    if re.search(r"^saved .*calibration\.json", text, re.M):
        return "success", None, metrics
    if "CALIBRATION FAILED" in text:
        line = next((l for l in lines if "CALIBRATION FAILED" in l), "")
        return "failure", scrub(line.split("?")[0].strip()), metrics
    if "not resting on the rest" in text or "not the gripper's usual" in text:
        reasons = [l.strip() for l in lines if "not resting" in l or "not the gripper's usual" in l]
        return "refused", scrub("; ".join(reasons)), metrics
    return "error", "no result in the log", metrics


def _limits(lines):
    lim, temps = {}, {}
    for l in lines:
        m = re.match(r"\s+J(\d): angle (-?\d+) to (-?\d+) deg, top speed (\d+) deg/s, acceleration (\d+) deg/s", l)
        if m:
            lim[f"J{m.group(1)}"] = {"min_deg": int(m.group(2)), "max_deg": int(m.group(3)),
                                    "top_speed_deg_s": int(m.group(4)), "accel_deg_s2": int(m.group(5))}
        m = re.match(r"\s+J(\d): ([\d.]+) V, driver (\d+), motor (\d+), flags (.*)$", l)
        if m:
            temps[f"J{m.group(1)}"] = {"volts": float(m.group(2)), "driver_c": int(m.group(3)),
                                      "motor_c": int(m.group(4)), "flags": m.group(5).strip()}
    m = next((re.search(r"collision protection level.*?: (.*)$", l) for l in lines if "collision protection" in l), None)
    return {"firmware_limits": lim or None, "drivers": temps or None,
            "collision_protection": m.group(1) if m else None}


_RELAY_FILES = {
    # arm_power session log -> PR #60's copies of the same run (the relay's first runs, 3 Nov)
    "20261102-184246.059.log": ["2026-11-03_relay/run2_up_and_down_log.txt", "2026-11-03_relay/run2_trace.csv",
                                "2026-11-03_relay/run2_console.txt", "2026-11-03_relay/arm_power_log.txt"],
    "20261102-184346.568.log": ["2026-11-03_relay/run2b_readonly_from_off_log.txt",
                                "2026-11-03_relay/run2b_console.txt"],
    "20261102-184828.151.log": ["2026-11-03_relay/run3_up_and_down_log.txt", "2026-11-03_relay/run3_trace.csv",
                                "2026-11-03_relay/run3_console.txt", "2026-11-03_relay/relay_run3.png",
                                "2026-11-03_relay/run3_eufi.gif"],
}
_ESTOP_FILES = ["2026-11-06_reboot_estop/1_relay_on_before_reboot.txt", "2026-11-06_reboot_estop/2_reboot.txt",
                "2026-11-06_reboot_estop/3_after_reboot.txt", "2026-11-06_reboot_estop/4_estop_watch.txt",
                "2026-11-06_reboot_estop/5_relay_off.txt", "2026-11-06_reboot_estop/mpzy_cam_2026-11-06T0258Z.jpg"]


def _kind_of(path):
    ext = path.rsplit(".", 1)[-1].lower()
    return {"csv": "trace", "txt": "log", "log": "log", "png": "image", "jpg": "image", "gif": "gif",
            "mp4": "video", "md": "readme"}.get(ext, "data")


def _issue59_files(names):
    return [{"kind": "trace" if n.endswith("_trace.csv") else _kind_of(n),
             "url": gh_url(ISSUE59_COMMIT, ISSUE59_DIR + n)} for n in names]


def build(mpzy_dir, hf_base=None):
    """(sessions, attempts) from a local copy of mpzy's arm_power.log and arm_power_runs/."""
    raw = sessions_from_power_log(os.path.join(mpzy_dir, "arm_power.log"))
    runs_dir = os.path.join(mpzy_dir, "arm_power_runs")
    sessions, attempts = [], []
    for r in raw:
        sid = session_id(r["started_at"])
        power = r.get("power") or {}
        relay = {
            "on_at": power.get("on_at"),
            "off_at": power.get("off_at"),
            "talking_after_s": power.get("talking_after_s"),
            "silent_after_s": power.get("silent_after_s"),
            "forced_off": power.get("forced_off"),
            "off_refused": [x["text"] for x in power.get("off_refused", [])] or None,
            "relay_on_lines": power.get("relay_on_lines") if (power.get("relay_on_lines") or 1) > 1 else None,
        }
        if relay["on_at"] and relay["off_at"]:
            relay["on_s"] = round((relay["off_at"] - relay["on_at"]).total_seconds(), 1)
        doc = {
            "_id": sid,
            "pi": PI,
            "started_at": r["started_at"],
            "ended_at": r.get("ended_at"),
            "relay": relay,
            "counted": False,
            "source": {"pi": PI, "path": "~/arm_power.log"},
        }
        if r["kind"] == "refused":
            doc.update(task="run_refused", outcome="refused", stop_reason=r["reason"],
                       notes="arm_power.py refused to start the script because can0 was down; the relay stayed off.")
            sessions.append(clean(doc))
            continue
        if r["kind"] == "manual_power":
            doc.update(task="manual_power", outcome="success" if relay.get("off_at") else None,
                       ended_at=relay.get("off_at"),
                       notes="The relay was switched on and off by hand (arm_power.py on/off), with no script.")
            if r["started_at"].strftime("%Y-%m-%d") == "2026-11-06":
                doc["task"] = "estop_check"
                doc["issue"] = 59
                doc["pr"] = 60
                doc["notes"] = ("Relay on, a Pi reboot and an E-stop check with no script running; "
                                "the relay was forced off with J6 outside its home range.")
                doc["files"] = _issue59_files(_ESTOP_FILES)
            sessions.append(clean(doc))
            continue

        task, script, args = _script_of(r["cmd"])
        log_name = r["log"]
        log_path = os.path.join(runs_dir, log_name)
        lines = []
        if os.path.exists(log_path):
            with open(log_path, encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        text = "\n".join(lines[:400])
        m = re.search(r"session (\d{8}-\d{6}Z)", text)
        doc.update(task=task, script=script, args=args, exit_code=r.get("exit_code"),
                   left_on=r.get("left_on"),
                   script_session=m.group(1) if m else None,
                   duration_s=round((r["ended_at"] - r["started_at"]).total_seconds(), 1) if r.get("ended_at") else None)
        files = []
        if hf_base:
            files.append({"kind": "log", "url": f"{hf_base}/mpzy/arm_power_runs/{log_name}",
                          "note": "the script's full output, copied from mpzy"})
        doc["files"] = files
        doc["outcome"] = "success" if r.get("exit_code") == 0 else ("error" if r.get("exit_code") else None)

        att = None
        if task == "teleop":
            hello, bye, metrics = _teleop_metrics(lines)
            outcome, why = _teleop_outcome(bye, r.get("exit_code"))
            env = re.search(r"--envelope (\S+)", args or "")
            gm = re.search(r"--grip-max-mm ([\d.]+)", args or "")
            att = {
                "task": "teleop", "kind": "session", "index": 1,
                "outcome": outcome, "stop_reason": scrub(why) if outcome != "success" else None,
                "params": {"envelope": env.group(1) if env else None, "gripper": "--gripper" in (args or ""),
                           "grip_max_mm": float(gm.group(1)) if gm else None,
                           "dry_run": (hello or {}).get("dry_run")},
                "metrics": metrics,
                "end_reason": scrub((bye or {}).get("why")),
                "issue": 46, "pr": 73,
                "code": {"repo": REPO, "path": TELEOP_PATH, "sha256_12": (hello or {}).get("sha256")},
                "notes": "SO-101 leader arm driving the PiPER through follower.py on mpzy.",
            }
            doc["outcome"] = outcome
            doc["stop_reason"] = att["stop_reason"]
            doc["issue"], doc["pr"] = 46, 73
        elif task == "up_down":
            outcome, why, metrics, _ = _up_down(lines)
            att = {"task": "up_down", "kind": "run", "index": 1, "outcome": outcome, "stop_reason": why,
                   "params": {"go": "--go" in (args or ""),
                              "cycles": int(re.search(r"--cycles (\d+)", args).group(1)) if re.search(r"--cycles (\d+)", args or "") else None},
                   "metrics": metrics, "issue": 59, "pr": 60,
                   "code": {"repo": REPO, "path": "PiPER Sandbox Scripts/Arm Control/Up_and_Down.py"},
                   "notes": "The relay's first runs: Up_and_Down.py through arm_power.py."}
            if "--go" not in (args or ""):
                att.update(outcome="success", stop_reason=None,
                           notes="Plan only (no --go): read the arm from power-off and printed the plan without moving.")
            doc["outcome"] = att["outcome"]
            doc["issue"], doc["pr"] = 59, 60
            doc["files"] += _issue59_files(_RELAY_FILES.get(log_name, []))
            att["files"] = _issue59_files(_RELAY_FILES.get(log_name, []))
        elif task == "camera_calibration":
            outcome, why, metrics = _calibration(lines)
            att = {"task": "camera_calibration", "kind": "run", "index": 1, "outcome": outcome,
                   "stop_reason": why, "metrics": metrics, "issue": 82, "pr": 83,
                   "code": {"repo": REPO, "path": WF1 + "calibrate.py"}}
            doc["outcome"] = outcome
            doc["stop_reason"] = why
            doc["issue"], doc["pr"] = 82, 83
        elif task == "arm_limits_check":
            cfg = _limits(lines)
            doc["config"] = cfg
            att = {"task": "arm_limits_check", "kind": "check", "index": 1,
                   "outcome": "success" if r.get("exit_code") == 0 else "error",
                   "metrics": cfg, "issue": 82, "pr": 83,
                   "code": {"repo": REPO, "path": WF1 + "arm_limits.py"},
                   "notes": "Read the arm's status, firmware limits and driver temperatures; the arm doesn't move."}
            doc["issue"], doc["pr"] = 82, 83
        elif script in WF1_SCRIPTS:
            doc["issue"], doc["pr"] = 82, 83
            doc["code"] = {"repo": REPO, "path": WF1 + script}
        else:
            # A script this module has no parser for: the session is recorded, with its outcome
            # from the exit code. Its tries become attempts once it logs them with
            # trials_db.log.Session, or once a parser for its log is added here.
            doc["notes"] = ("No parser for this script yet, so there are no attempt records and the "
                            "outcome is the exit code's.")

        if att is not None:
            att.update({
                "_id": f"{sid}/{att['kind']}{att['index']}" if att["kind"] != "run" else f"{sid}/run",
                "session_id": sid,
                "started_at": r["started_at"],
                "ended_at": r.get("ended_at"),
                "duration_s": doc.get("duration_s"),
                "pi": PI,
                "counted": False,
                "source": {"pi": PI, "path": f"~/arm_power_runs/{log_name}"},
            })
            if hf_base:
                att.setdefault("files", [])
                att["files"] = [{"kind": "log", "url": f"{hf_base}/mpzy/arm_power_runs/{log_name}"}] + att["files"]
            attempts.append(clean(att))
        sessions.append(clean(doc))
    return sessions, attempts
