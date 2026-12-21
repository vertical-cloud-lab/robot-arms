#!/usr/bin/env python3
"""The @claude run's side of cycle_test.py (PR #83): while the loop runs on mpzy, post its
warnings on the PR, and stop it when someone asks.

    python cycle_watch.py --since 2026-12-11T00:00:00Z --session-dir DIR --minutes 50 \\
        --comment-id N --template FILE

- Every 5 s it reads, over one shared SSH connection, whether cycle_test.py still runs, how many
  legs DIR/cycles.csv holds, and DIR/events.csv's new rows: cycle_test.py's warnings and stops.
- Every 5 s it reads the PR's comments made after --since (review comments and reviews every
  15 s). A comment from a person, not a bot, that says stop (or halt, abort, pause, park, kill)
  stops the loop: it touches /tmp/cycle_test.stop on mpzy, and the loop finishes its leg, goes
  to READY and parks. Any other comment from a person ends this script (exit 4), so the caller
  can read it and decide.
- With --comment-id and --template it keeps that comment's {status} up to date: the legs, the
  latest warnings (all of them are in events.csv), every --update-s and at once on a new one.
- It returns once cycle_test.py has ended (exit 0), after --minutes (exit 3), or on a comment
  that isn't a stop (exit 4). The loop doesn't depend on it: started without --heartbeat-s,
  cycle_test.py carries on when nobody watches. --heartbeat keeps /tmp/cycle_test.heartbeat
  fresh for a loop started with --heartbeat-s.

It reads and edits the PR with DEFAULT_WORKFLOW_TOKEN, the job's own token, which lasts as long
as the job (the app token dies after an hour). It never prints a token or the Pi's name.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

WF = "~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1"
STATE = "/tmp/cyc/watch_state.json"
STOP_WORDS = re.compile(r"\b(stop|stopp\w*|halt|abort|pause|park|kill|e-?stop)\b", re.I)
SHOW = 8  # warnings shown in the comment


def now():
    return dt.datetime.now(dt.timezone.utc)


def stamp(t=None):
    return (t or now()).strftime("%H:%M:%S")


def ssh(cmd, timeout=30):
    target = f"{os.environ['CAM2_PI_USERNAME']}@{os.environ['CAM2_PI_HOSTNAME']}"
    p = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                        "-o", "ControlMaster=auto", "-o", "ControlPath=/tmp/cyc/ssh-%C",
                        "-o", "ControlPersist=900", "-o", "ServerAliveInterval=15",
                        target, cmd], capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout


def gh(path, method="GET", body=None):
    req = urllib.request.Request(f"https://api.github.com{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode())
    req.add_header("Authorization", f"Bearer {os.environ['DEFAULT_WORKFLOW_TOKEN']}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"null")


def people_comments(repo, pr, since, check_reviews):
    """New comments (and reviews) by people on the PR since `since`: [(id, login, time, text)]."""
    iso = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    found = []
    items = gh(f"/repos/{repo}/issues/{pr}/comments?since={iso}&per_page=100")
    if check_reviews:
        items += gh(f"/repos/{repo}/pulls/{pr}/comments?since={iso}&per_page=100")
        items += [dict(r, created_at=r.get("submitted_at"))
                  for r in gh(f"/repos/{repo}/pulls/{pr}/reviews?per_page=100")]
    for c in items:
        user = c.get("user") or {}
        when = c.get("created_at")
        if not when or user.get("type") == "Bot" or user.get("login", "").endswith("[bot]"):
            continue
        t = dt.datetime.fromisoformat(when.replace("Z", "+00:00"))
        if t > since:
            found.append((c.get("id"), user.get("login", "?"), t, (c.get("body") or "").strip()))
    return sorted(found, key=lambda x: x[2])


def sections(out):
    """The status command's output, split at its @@NAME lines."""
    parts, name = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            name = line[2:].strip()
            parts[name] = []
        elif name:
            parts[name].append(line)
    return parts


def rows(lines):
    """CSV lines (header first) as dicts; [] if there's nothing whole to read."""
    try:
        return list(csv.DictReader(io.StringIO("\n".join(lines) + "\n")))
    except csv.Error:
        return []


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", required=True, help="ISO UTC time: comments after it count")
    ap.add_argument("--session-dir", required=True,
                    help="the loop's results folder on mpzy, relative to the workflow folder")
    ap.add_argument("--minutes", type=float, default=50.0)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--pr", type=int, default=83)
    ap.add_argument("--comment-id", type=int, help="the comment whose {status} to keep updated")
    ap.add_argument("--template", help="a file with the comment's body and one {status}")
    ap.add_argument("--update-s", type=float, default=300.0)
    ap.add_argument("--heartbeat", action="store_true",
                    help="touch /tmp/cycle_test.heartbeat (for a loop run with --heartbeat-s)")
    args = ap.parse_args()
    since = dt.datetime.fromisoformat(args.since.replace("Z", "+00:00"))
    os.makedirs("/tmp/cyc", exist_ok=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    state.setdefault("events", [])          # every events.csv row seen: [utc, leg, level, text]
    state.setdefault("comments_seen", [])   # comment ids already acted on
    d = f"{WF}/{args.session_dir}".replace("~/", "$HOME/")

    def status_cmd():  # (events.csv from the first row not seen yet)
        return ("touch /tmp/cycle_test.heartbeat; " if args.heartbeat else "") + (
            'pgrep -f "[c]ycle_test.py" >/dev/null && echo @@RUNNING || echo @@ENDED; '
            f'echo @@LEGS; [ -f "{d}/cycles.csv" ] && head -n 1 "{d}/cycles.csv" '
            f'&& tail -n 1 "{d}/cycles.csv" && echo "#$(tail -n +2 "{d}/cycles.csv" | wc -l)"; '
            f'echo @@EVENTS; [ -f "{d}/events.csv" ] && head -n 1 "{d}/events.csv" '
            f'&& tail -n +{len(state["events"]) + 2} "{d}/events.csv"; '
            'echo @@FREE; df -BM --output=avail "$HOME" | tail -n 1; true')
    t_end = time.time() + args.minutes * 60
    last_poll = last_reviews = last_update = last_print = 0.0
    running, legs, last, dirty, ssh_ok = True, 0, {}, True, None
    free = ""
    while True:
        t = time.time()
        try:
            rc, out = ssh(status_cmd())
            parts = sections(out)
            if rc == 0 and ("RUNNING" in parts or "ENDED" in parts):
                ssh_ok = stamp()
                running = "RUNNING" in parts
                leg_lines = parts.get("LEGS", [])
                if leg_lines and leg_lines[-1].startswith("#"):
                    legs = int(leg_lines[-1][1:] or 0)
                    got = rows(leg_lines[:-1])
                    last = got[-1] if got else last
                new = rows(parts.get("EVENTS", []))
                for e in new:
                    state["events"].append([e.get("utc", ""), e.get("leg", ""),
                                            e.get("level", ""), e.get("text", "")])
                    print(f"{stamp()} EVENT {e.get('level')} leg {e.get('leg')}: "
                          f"{e.get('text', '')[:200]}", flush=True)
                if new:
                    dirty = True
                    json.dump(state, open(STATE, "w"))
                free = (parts.get("FREE") or [""])[0].strip()
            else:
                print(f"{stamp()} ssh exit {rc}", flush=True)
        except subprocess.TimeoutExpired:
            print(f"{stamp()} ssh timed out", flush=True)
        if t - last_poll >= 5:
            last_poll = t
            check_reviews = t - last_reviews >= 15
            if check_reviews:
                last_reviews = t
            try:
                found = [c for c in people_comments(args.repo, args.pr, since, check_reviews)
                         if c[0] not in state["comments_seen"]]
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                print(f"{stamp()} GitHub read failed: {e}", flush=True)
                found = []
            for cid, login, when, text in found:
                state["comments_seen"].append(cid)
                json.dump(state, open(STATE, "w"))
                if STOP_WORDS.search(text) and not state.get("stop_sent"):
                    rc, _ = ssh("touch /tmp/cycle_test.stop")
                    state.update(stop_sent=stamp(), by=login, at=when.isoformat(),
                                 text=text[:300], ssh_rc=rc)
                    json.dump(state, open(STATE, "w"))
                    print(f"{stamp()} STOP: comment by {login} at {stamp(when)} UTC: "
                          f"{text[:120]!r}; stop file touched (ssh exit {rc})", flush=True)
                    dirty = True
                elif not STOP_WORDS.search(text):
                    print(f"{stamp()} COMMENT by {login} at {stamp(when)} UTC (not a stop): "
                          f"{text[:300]!r}", flush=True)
                    return 4
        if args.comment_id and args.template and (dirty or t - last_update >= args.update_s
                                                  or not running):
            last_update, dirty = t, False
            try:
                body = open(args.template).read().replace("{status}", status(
                    running, legs, last, state, ssh_ok, free))
                gh(f"/repos/{args.repo}/issues/comments/{args.comment_id}", "PATCH",
                   {"body": body})
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                print(f"{stamp()} comment update failed: {e}", flush=True)
        if t - last_print >= 60 or not running:
            last_print = t
            print(f"{stamp()} {'running' if running else 'ENDED'}; legs {legs}; last leg "
                  f"{last.get('leg', '-')} {last.get('direction', '')} "
                  f"{last.get('seconds', '')} s; warnings "
                  f"{sum(1 for e in state['events'] if e[2] == 'warn')}; free {free}", flush=True)
        if not running:
            return 0
        if time.time() > t_end:
            return 3
        time.sleep(max(0.0, 5.0 - (time.time() - t)))


def status(running, legs, last, state, ssh_ok, free):
    """The comment's {status}: the loop now, and its latest warnings."""
    warns = [e for e in state["events"] if e[2] == "warn"]
    stops = [e for e in state["events"] if e[2] == "stop"]
    if not running:
        head = f"**The loop has ended** ({legs} legs logged). Writing it up now."
    elif state.get("stop_sent"):
        head = (f"**Stopping:** {state['by']}'s comment at {state['at'][11:19]} UTC reached the "
                f"arm at {state['stop_sent']} UTC. It finishes the leg it's on, then parks. "
                f"{legs} legs so far.")
    else:
        head = (f"**Running:** {legs} legs done ({legs // 2} full cycle"
                f"{'' if legs // 2 == 1 else 's'}), checked {ssh_ok or '?'} UTC.")
    lines = [head]
    if last:
        temp = ""
        if last.get("motor_max_c") or last.get("driver_max_c"):
            temp = (f" Hottest motor {last.get('motor_max_c') or '?'} °C, driver "
                    f"{last.get('driver_max_c') or '?'} °C.")
        lines.append(f"Last leg: {last.get('leg')} ({'clips → box' if last.get('direction') == 'out' else 'box → clips'}), "
                     f"{last.get('seconds')} s, ended {last.get('end_utc', '')[11:19]} UTC.{temp}"
                     + (f" SD card: {int(free[:-1]) / 1000:.1f} GB free."
                        if free[:-1].isdigit() else ""))
    for e in stops:
        lines.append(f"\n> [!WARNING]\n> **Stop, {e[0][11:19]} UTC, leg {e[1]}:** {e[3]}")
    if warns:
        lines.append(f"\n**Warnings: {len(warns)}** (the old limits; the test carries on). "
                     f"The latest {min(len(warns), SHOW)}, UTC:")
        lines += [f"- {e[0][11:19]}, leg {e[1]}: {e[3]}" for e in warns[-SHOW:]]
    else:
        lines.append("\nNo warnings so far.")
    return "\n".join(lines)


if __name__ == "__main__":
    sys.exit(main())
