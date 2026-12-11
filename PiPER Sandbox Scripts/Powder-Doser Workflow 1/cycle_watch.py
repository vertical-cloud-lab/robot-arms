#!/usr/bin/env python3
"""The @claude run's side of cycle_test.py (PR #83): while the loop runs on mpzy, keep its
heartbeat fresh, watch the PR for a new comment, and stop the loop when one appears.

    python cycle_watch.py --since 2026-12-11T00:00:00Z --session-dir DIR --minutes 50

- Every 5 s it touches /tmp/cycle_test.heartbeat on mpzy, over one shared SSH connection, and
  reads how many legs DIR/cycles.csv holds and whether cycle_test.py still runs.
- Every 5 s it reads the PR's comments made after --since (review comments and reviews every
  15 s). A comment from a person, not a bot, stops the loop: it touches /tmp/cycle_test.stop
  on mpzy, and the loop finishes its leg, goes to READY and parks.
- It returns once cycle_test.py has ended (exit 0), or after --minutes (exit 3) so the caller
  can call it again. If nobody calls it again, the heartbeat goes stale and the loop finishes
  by itself (cycle_test.py --heartbeat-s).
- With --comment-id and --template it also keeps that comment's {status} line up to date.

It reads and edits the PR with DEFAULT_WORKFLOW_TOKEN, the job's own token, which lasts as long
as the job (the app token dies after an hour). It never prints a token or the Pi's name.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import settings as S

WF = "~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1"
STATE = "/tmp/cyc/watch_state.json"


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
    """New comments (and reviews) by people on the PR since `since`: [(login, time, text)]."""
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
            found.append((user.get("login", "?"), t, (c.get("body") or "").strip()))
    return sorted(found, key=lambda x: x[1])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", required=True, help="ISO UTC time: comments after it stop the loop")
    ap.add_argument("--session-dir", required=True,
                    help="the loop's results folder on mpzy, relative to the workflow folder")
    ap.add_argument("--minutes", type=float, default=50.0)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--pr", type=int, default=83)
    ap.add_argument("--comment-id", type=int, help="the comment whose {status} to keep updated")
    ap.add_argument("--template", help="a file with the comment's body and one {status}")
    ap.add_argument("--update-s", type=float, default=300.0)
    args = ap.parse_args()
    since = dt.datetime.fromisoformat(args.since.replace("Z", "+00:00"))
    os.makedirs("/tmp/cyc", exist_ok=True)
    state = json.load(open(STATE)) if os.path.exists(STATE) else {}
    csv_path = f'{WF}/{args.session_dir}/cycles.csv'.replace("~/", "$HOME/")
    status_cmd = ('touch /tmp/cycle_test.heartbeat; '
                  'pgrep -f "[c]ycle_test.py" >/dev/null && echo RUNNING || echo ENDED; '
                  f'[ -f "{csv_path}" ] && tail -n +2 "{csv_path}" | wc -l || echo 0; '
                  f'[ -f "{csv_path}" ] && tail -n 1 "{csv_path}" | cut -d, -f1-7 || echo; '
                  # cycle_test.py's camera: where the fingers went down in the box (leg:mm)
                  f'[ -f "{csv_path}" ] && awk -F, \'NR>1 && $3=="in" && $15!="" {{print $1":"$15}}\' '
                  f'"{csv_path}" | tail -n 8 | tr "\\n" " "; true')
    t_end = time.time() + args.minutes * 60
    last_poll = last_reviews = last_update = last_print = 0.0
    running, legs, last_leg, gears = True, 0, "", []
    while True:
        t = time.time()
        try:
            rc, out = ssh(status_cmd)
            lines = out.strip().splitlines()
            if rc == 0 and lines:
                running = lines[0] == "RUNNING"
                legs = int(lines[1]) if len(lines) > 1 and lines[1].isdigit() else legs
                last_leg = lines[2] if len(lines) > 2 else last_leg
                gears = lines[3].split() if len(lines) > 3 else gears
            else:
                print(f"{stamp()} ssh exit {rc}", flush=True)
        except subprocess.TimeoutExpired:
            print(f"{stamp()} ssh timed out", flush=True)
        if not state.get("stop_sent") and t - last_poll >= 5:
            last_poll = t
            check_reviews = t - last_reviews >= 15
            if check_reviews:
                last_reviews = t
            try:
                found = people_comments(args.repo, args.pr, since, check_reviews)
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                print(f"{stamp()} GitHub read failed: {e}", flush=True)
                found = []
            if found:
                login, when, text = found[0]
                rc, _ = ssh("touch /tmp/cycle_test.stop")
                state.update(stop_sent=stamp(), by=login, at=when.isoformat(),
                             text=text[:300], ssh_rc=rc)
                json.dump(state, open(STATE, "w"))
                print(f"{stamp()} STOP: comment by {login} at {stamp(when)} UTC: "
                      f"{text[:120]!r}; stop file touched (ssh exit {rc})", flush=True)
                last_update = 0.0
        if args.comment_id and args.template and (t - last_update >= args.update_s
                                                  or not running):
            last_update = t
            if not running:
                status = f"**The loop has ended** ({legs} legs logged). Writing it up now."
            elif state.get("stop_sent"):
                status = (f"**Stopping:** {state['by']}'s comment at {state['at'][11:19]} UTC "
                          f"reached the arm at {state['stop_sent']} UTC. It finishes the leg "
                          f"it's on, then parks. {legs} legs so far.")
            else:
                status = (f"**Running:** {legs} legs done ({legs // 2} full round trips), "
                          f"checked {stamp()} UTC.")
            if gears:  # cycle_test.py's camera
                n = S.AUGER_IN_BOX_MM - S.GRASP_OFFSET_MM
                status += ("\n\nThe camera's correction: where the fingers went down for the "
                           "auger in the box, mm from where they let go of it (+ toward tag 49), "
                           "so the push lands the gear midway between the clips: " + ", ".join(
                               f"leg {g.split(':')[0]} {float(g.split(':')[1]) - n:+.1f}"
                               for g in gears if g.count(":") == 1) + ".")
            try:
                body = open(args.template).read().replace("{status}", status)
                gh(f"/repos/{args.repo}/issues/comments/{args.comment_id}", "PATCH",
                   {"body": body})
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                print(f"{stamp()} comment update failed: {e}", flush=True)
        if t - last_print >= 60 or not running:
            last_print = t
            print(f"{stamp()} {'running' if running else 'ENDED'}; legs {legs}; last: {last_leg}",
                  flush=True)
        if not running:
            return 0
        if time.time() > t_end:
            return 3
        time.sleep(max(0.0, 5.0 - (time.time() - t)))


if __name__ == "__main__":
    sys.exit(main())
