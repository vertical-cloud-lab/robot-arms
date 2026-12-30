#!/usr/bin/env python3
"""The runner's end of the stop signal: watch GitHub, send heartbeats to the arm's Pi.

While the arm is powered, this runs on the GitHub runner next to the session:

- every --poll-s (2 s) it asks GitHub for the thumbs-down reactions on the motion comment, with
  a conditional request (If-None-Match), so an unchanged answer costs nothing against the API
  limit (a 304 isn't counted);
- every --slow-poll-s (15 s) it reads the thread's labels and the comments posted since it
  started, the same way;
- after every reactions read that found no stop, it sends one "ok" heartbeat line to
  hb_receiver.py on the arm's Pi, through --transport (an SSH command whose stdin is the
  receiver's stdin). The arm halts if no "ok" arrives for 5 s, so a crash here, a cancelled
  run, a dropped connection or GitHub being unreachable all stop the arm too;
- on a stop it sends "stop" lines (every 0.5 s) and latches: it never goes back to "ok" by
  itself.

A stop is:
- ANY thumbs-down on the motion comment. The campaign's rule is a thumbs-down from anyone with
  write access; this stops on everyone's, which is the safe side of that rule, and is also how
  a bot (which GitHub reports as having no access) can test the real path. The log says
  whether the person has write access;
- the campaign-stop label on the thread;
- a new comment in the thread that asks to stop or wait: posted after this started, by anyone
  but the bots in --ignore-authors, with one of STOP_PHRASES or STOP_SYMBOLS (below) in it, in
  any case, as whole words with their endings ("stop", "Stopped", "WAIT", "hold on", "don't
  move", "hands off", "🛑", "✋"...). The list is deliberately broad, because a false stop is
  safe and a missed one isn't, so a few ordinary comments ("no problems so far") stop it too.
  An edited comment is checked again. Any other comment stops nothing and needs nothing done:
  it is only logged (the log, stdout, and the last 10 in the status file's "comments");
- GitHub not answering the reactions read for --blind-s (5 s): it can't see a stop, so it stops.
  This one (kind "blind", its reason starting "[auto]") clears by itself (Sterling, issue 119,
  2026-12-30 15:51 UTC, after a 6.9 s answer held the arm for three hours): if, within
  --auto-resume-s (120 s) of the stop, a reactions read and a labels-and-comments read both
  succeed again and find no thumbs-down, label or stop comment, it goes back to "ok" and logs
  "auto_resume". If it can't within that time, it stays stopped and logs "needs_person"; the
  status file's latched.needs_person says so, and a person has to release it as below. A
  thumbs-down, label or stop comment found while it is blind-stopped replaces the blind stop,
  and never clears by itself.

Releasing (never automatic). Write a line to --control:
    release <comment id>   clears any stop, if that comment is in the thread, is by
                           --release-by (sgbaird) and was posted after the stop. A thumbs-down
                           still on the motion comment trips it again at once: post a new
                           motion comment and restart this with it instead.
Sterling's reply is read like any other comment, so write the release line only once the log
shows it (new_comment); otherwise a stop word in it ("no problem, go on") stops it again. There
is no "ack" any more (2026-12-30): a comment that doesn't ask to stop never stops anything, and
one that does needs a release. An "ack" line is refused and logged.
The motion program on the Pi keeps its own latch and needs its own release too.

    python3 campaign_watch.py --thread 119 --comment 123456 \\
        --transport "ssh -o BatchMode=yes USER@HOST python3 print_removal/hb_receiver.py" \\
        --status /tmp/watch_status.json --log /tmp/watch.jsonl

Tokens, tried in this order on a 401: $DEFAULT_WORKFLOW_TOKEN (the job's own token, which lasts
as long as the job), /tmp/.ghtok (scripts/refresh_github_app_token.py), $GH_TOKEN, $GITHUB_TOKEN.
No token value is ever printed or logged. Standard library only.
"""
import argparse
import datetime as dt
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# What makes a comment ask to stop or wait. Phrases match in any case, as whole words; a
# trailing \w* takes in the word's endings (stops, stopped, stopping). "stop\w*" also covers
# "e-stop", "e stop" and GitHub's :stop_sign: shortcode. Deliberately broad: a false stop costs a
# release, a missed one could cost the arm.
STOP_PHRASES = [
    r"stop\w*", r"estop\w*", r"halt\w*", r"wait\w*", r"paus\w*", r"hold\w*", r"abort\w*",
    r"cancel\w*", r"freez\w*", r"froze\w*", r"kill\w*", r"ceas\w*",
    r"no", r"nope", r"don['’]?t", r"do\s+not", r"not\s+yet", r"hands?\s+off", r"hang\s+on",
    r"stand\s*-?\s*by", r"whoa", r"woah",
    r"(?:a|one)\s+(?:sec|moment|min|minute)", r"(?:just\s+a|one)\s+second",
    r"emergency", r"danger\w*", r"careful\w*", r"unsafe",
]
STOP_SYMBOLS = ["🛑", "✋", "🤚", "🖐", "⛔", "🚫", "👎", "⚠", "🚨",
                ":octagonal_sign:", ":hand:", ":raised_hand:", ":raised_back_of_hand:",
                ":raised_hand_with_fingers_splayed:", ":hand_with_fingers_splayed:",
                ":no_entry:", ":no_entry_sign:", ":-1:", ":thumbsdown:", ":warning:",
                ":rotating_light:"]
STOP_WORDS = re.compile(r"\b(?:" + "|".join(STOP_PHRASES) + r")\b|"
                        + "|".join(re.escape(s) for s in STOP_SYMBOLS), re.I)


def asks_to_stop(text):
    """The word or symbol that makes a comment ask to stop or wait, or None if it doesn't."""
    m = STOP_WORDS.search(text or "")
    return m.group(0) if m else None


def utc(t=None):
    t = time.time() if t is None else t
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse_gh_time(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()


class Tokens:
    """The tokens to try, in order; moves on after a 401. Values are never printed."""

    def __init__(self):
        self.names = ["DEFAULT_WORKFLOW_TOKEN", "/tmp/.ghtok", "GH_TOKEN", "GITHUB_TOKEN"]
        self.i = 0

    def value(self, name):
        if name.startswith("/"):
            try:
                return open(name).read().strip()
            except OSError:
                return ""
        return os.environ.get(name, "")

    def current(self):
        for k in range(len(self.names)):
            name = self.names[(self.i + k) % len(self.names)]
            v = self.value(name)
            if v:
                self.i = (self.i + k) % len(self.names)
                return name, v
        return None, ""

    def failed(self):
        self.i = (self.i + 1) % len(self.names)


class GitHub:
    def __init__(self, api, repo, tokens, timeout_s=5.0):
        self.api = api.rstrip("/")
        self.repo = repo
        self.tokens = tokens
        self.timeout_s = timeout_s
        self.etags = {}     # url -> etag
        self.cache = {}     # url -> parsed body of the last 200
        self.counts = {"200": 0, "304": 0, "error": 0}
        self.remaining = None

    def get(self, path, conditional=True):
        """(status, body): body is the cached body on a 304. Raises on network/HTTP errors."""
        url = f"{self.api}/repos/{self.repo}{path}"
        for _attempt in range(len(self.tokens.names)):
            name, tok = self.tokens.current()
            h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                 "User-Agent": "print-removal-campaign-watch"}
            if tok:
                h["Authorization"] = f"Bearer {tok}"
            if conditional and url in self.etags:
                h["If-None-Match"] = self.etags[url]
            req = urllib.request.Request(url, headers=h)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as r:
                    body = json.loads(r.read() or b"null")
                    if r.headers.get("ETag"):
                        self.etags[url] = r.headers["ETag"]
                    self.cache[url] = body
                    self.remaining = r.headers.get("X-RateLimit-Remaining", self.remaining)
                    self.counts["200"] += 1
                    return 200, body
            except urllib.error.HTTPError as e:
                if e.code == 304:
                    self.counts["304"] += 1
                    self.remaining = e.headers.get("X-RateLimit-Remaining", self.remaining)
                    return 304, self.cache.get(url)
                if e.code == 401:
                    self.tokens.failed()
                    continue
                self.counts["error"] += 1
                raise
        self.counts["error"] += 1
        raise RuntimeError("every token was refused (401)")


class Transport:
    """The heartbeat line's way to the Pi: a subprocess whose stdin is hb_receiver.py's stdin."""

    def __init__(self, cmd, log):
        self.cmd = cmd
        self.log = log
        self.proc = None
        self.rtts = []          # seconds, send -> echo back, for the report
        self.sent_at = {}
        self.restarts = 0
        self.lock = threading.Lock()

    def start(self):
        self.proc = subprocess.Popen(self.cmd, shell=True, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     text=True, bufsize=1)
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        threading.Thread(target=self._read_err, args=(self.proc,), daemon=True).start()
        self.log("transport_start", pid=self.proc.pid)

    def _read(self, proc):
        for line in proc.stdout:
            line = line.strip()
            try:
                msg = json.loads(line)
            except ValueError:
                self.log("transport_out", text=line[:200])
                continue
            t = self.sent_at.pop(msg.get("seq"), None)
            if t is not None:
                self.rtts.append(time.time() - t)
                self.rtts = self.rtts[-200:]

    def _read_err(self, proc):
        for line in proc.stderr:
            self.log("transport_err", text=line.strip()[:300])

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def send(self, msg):
        with self.lock:
            if not self.alive():
                return False
            try:
                if msg.get("echo"):
                    self.sent_at[msg["seq"]] = time.time()
                    if len(self.sent_at) > 100:
                        self.sent_at.pop(next(iter(self.sent_at)))
                self.proc.stdin.write(json.dumps(msg) + "\n")
                self.proc.stdin.flush()
                return True
            except (BrokenPipeError, OSError, ValueError):
                return False

    def restart(self):
        self.restarts += 1
        try:
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
        except OSError:
            pass
        self.start()

    def close(self):
        if self.proc and self.proc.poll() is None:
            try:
                self.proc.stdin.close()
                self.proc.wait(timeout=3)
            except Exception:  # noqa: BLE001
                self.proc.kill()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--thread", type=int, required=True)
    ap.add_argument("--comment", type=int, required=True, help="the motion comment's id")
    ap.add_argument("--transport", required=True,
                    help="shell command whose stdin is hb_receiver.py's (ssh ... on the Pi)")
    ap.add_argument("--api", default="https://api.github.com")
    ap.add_argument("--poll-s", type=float, default=2.0)
    ap.add_argument("--slow-poll-s", type=float, default=15.0)
    ap.add_argument("--blind-s", type=float, default=5.0,
                    help="stop if no reactions read has succeeded for this long")
    ap.add_argument("--slow-blind-s", type=float, default=50.0,
                    help="stop if the label/comments read hasn't succeeded for this long")
    ap.add_argument("--label", default="campaign-stop")
    ap.add_argument("--ignore-authors", default="claude[bot],github-actions[bot]")
    ap.add_argument("--release-by", default="sgbaird")
    ap.add_argument("--control", default="/tmp/campaign_watch_control.txt")
    ap.add_argument("--status", default="/tmp/campaign_watch_status.json")
    ap.add_argument("--log", default="/tmp/campaign_watch.jsonl")
    ap.add_argument("--echo", action="store_true", help="ask the receiver to echo (latency)")
    ap.add_argument("--max-hours", type=float, default=6.0, help="exit after this long")
    ap.add_argument("--auto-resume-s", type=float, default=120.0,
                    help="a blind stop clears by itself if GitHub answers again within this long")
    args = ap.parse_args()
    if not args.repo:
        sys.exit("--repo or $GITHUB_REPOSITORY is needed")

    t_start = time.time()
    since_iso = dt.datetime.fromtimestamp(t_start - 1, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    logf = open(args.log, "a")
    lock = threading.Lock()

    def log(event, **kw):
        rec = {"t": round(time.time(), 3), "utc": utc(), "event": event, **kw}
        with lock:
            logf.write(json.dumps(rec) + "\n")
            logf.flush()
        if event in ("start", "stop", "release", "transport_dead", "blind", "exit", "auto_resume",
                     "needs_person", "stop_replaces_blind",
                     "new_comment", "comment_edited", "ack_refused"):
            print(f"{rec['utc']} {event}: " + json.dumps(kw), flush=True)

    gh = GitHub(args.api, args.repo, Tokens())
    ignore = {a.strip() for a in args.ignore_authors.split(",") if a.strip()}
    transport = Transport(args.transport, log)
    transport.start()
    log("start", thread=args.thread, comment=args.comment, poll_s=args.poll_s,
        slow_poll_s=args.slow_poll_s, since=since_iso)

    state = {"latched": None, "comments": {}, "recent_comments": [], "seq": 0,
             "last_fast_ok": None, "last_slow_ok": None, "fast_polls": 0, "slow_polls": 0,
             "detect": None, "last_send": 0.0, "control_pos": 0, "last_error": None,
             "perm": {}}
    running = [True]

    def on_signal(signum, _f):
        running[0] = False

    signal.signal(signal.SIGTERM, on_signal)
    signal.signal(signal.SIGINT, on_signal)

    def latch(reason, kind, **kw):
        L = state["latched"]
        if L and not (L["kind"] == "blind" and kind != "blind"):
            return
        if L:  # a person's stop found while blind-stopped: it replaces the blind one
            log("stop_replaces_blind", was=L)
        if kind == "blind":
            reason = "[auto] " + reason
        state["latched"] = {"reason": reason, "kind": kind, "t": time.time(), **kw}
        state["detect"] = time.time()
        log("stop", reason=reason, kind=kind, **kw)
        send("stop", reason)

    def send(st, reason=None):
        state["seq"] += 1
        msg = {"seq": state["seq"], "state": st, "reason": reason, "sent": round(time.time(), 3)}
        if args.echo:
            msg["echo"] = True
        ok = transport.send(msg)
        state["last_send"] = time.time()
        if not ok:
            log("transport_dead", seq=state["seq"])
            transport.restart()
            time.sleep(0.3)
            transport.send(msg)
        return ok

    def permission(user):
        if user not in state["perm"]:
            try:
                _, body = gh.get(f"/collaborators/{urllib.parse.quote(user)}/permission",
                                 conditional=False)
                state["perm"][user] = (body or {}).get("permission", "unknown")
            except Exception:  # noqa: BLE001
                state["perm"][user] = "unknown"
        return state["perm"][user]

    def poll_reactions():
        state["fast_polls"] += 1
        status, body = gh.get(f"/issues/comments/{args.comment}/reactions?content=-1&per_page=100")
        downs = [r for r in (body or []) if r.get("content") == "-1"]
        if downs and (not state["latched"] or state["latched"]["kind"] == "blind"):
            r = downs[0]
            who = (r.get("user") or {}).get("login", "?")
            latch(f"thumbs-down from {who} on the motion comment", "thumbs-down",
                  user=who, reaction_created=r.get("created_at"), http=status)
            log("stop_detail", user=who, write_access=permission(who),
                reaction_created=r.get("created_at"))
        return status

    def poll_slow():
        state["slow_polls"] += 1
        _, labels = gh.get(f"/issues/{args.thread}/labels?per_page=100")
        if any(lb.get("name") == args.label for lb in (labels or [])):
            latch(f"the {args.label} label is on the thread", "label")
        _, comments = gh.get(f"/issues/{args.thread}/comments?since={since_iso}&per_page=100")
        for c in comments or []:
            who = (c.get("user") or {}).get("login", "?")
            created = parse_gh_time(c["created_at"])
            if who in ignore or created < t_start - 1:
                continue
            text = (c.get("body") or "").strip().replace("\n", " ")
            seen = state["comments"].get(c["id"])
            if seen is not None and seen == text:
                continue        # read before and not edited since
            state["comments"][c["id"]] = text
            word = asks_to_stop(text)
            info = {"id": c["id"], "user": who, "created": c["created_at"],
                    "asks_to_stop": word is not None, "word": word, "text": text[:200]}
            log("comment_edited" if seen is not None else "new_comment", **info)
            state["recent_comments"] = (state["recent_comments"] + [info])[-10:]
            if word is not None and (not state["latched"] or state["latched"]["kind"] == "blind"):
                latch(f"comment from {who} asks to stop or wait ({word!r}): {text[:80]!r}",
                      "comment", comment_id=c["id"], word=word)

    def read_control():
        try:
            with open(args.control) as f:
                f.seek(state["control_pos"])
                lines = f.readlines()
                state["control_pos"] = f.tell()
        except FileNotFoundError:
            return
        for line in lines:
            parts = line.split()
            if len(parts) != 2 or parts[0] not in ("release", "ack") or not parts[1].isdigit():
                continue
            cmd, cid = parts[0], int(parts[1])
            if cmd == "ack":
                log("ack_refused", id=cid, why="no acks any more: a comment that doesn't ask to "
                    "stop or wait stops nothing, and one that does needs a release")
            else:
                L = state["latched"]
                try:
                    _, c = gh.get(f"/issues/comments/{cid}", conditional=False)
                except Exception as exc:  # noqa: BLE001
                    log("release_refused", id=cid, why=f"can't read it ({exc})")
                    continue
                who = (c.get("user") or {}).get("login")
                in_thread = str(c.get("issue_url", "")).endswith(f"/issues/{args.thread}")
                after = L is None or parse_gh_time(c["created_at"]) >= L["t"] - 1
                if who == args.release_by and in_thread and after:
                    log("release", how=f"comment {cid} by {who}", was=L)
                    state["latched"] = None
                else:
                    log("release_refused", id=cid, user=who, in_thread=in_thread, after=after)

    def write_status():
        now = time.time()
        st = {"utc": utc(now), "latched": state["latched"],
              "heartbeat": "stop" if state["latched"] else
              ("ok" if transport.alive() else "not reaching the Pi"),
              "last_fast_ok_age_s": None if state["last_fast_ok"] is None
              else round(now - state["last_fast_ok"], 2),
              "last_slow_ok_age_s": None if state["last_slow_ok"] is None
              else round(now - state["last_slow_ok"], 2),
              "fast_polls": state["fast_polls"], "slow_polls": state["slow_polls"],
              "http": gh.counts, "rate_remaining": gh.remaining,
              "transport_alive": transport.alive(), "transport_restarts": transport.restarts,
              "rtt_ms_median": round(sorted(transport.rtts)[len(transport.rtts) // 2] * 1000, 1)
              if transport.rtts else None,
              "seq": state["seq"], "last_error": state["last_error"],
              "comments_read": len(state["comments"]), "comments": state["recent_comments"]}
        tmp = args.status + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, args.status)

    next_fast = time.time()
    next_slow = time.time()
    next_status = 0.0
    try:
        while running[0]:
            now = time.time()
            if now - t_start > args.max_hours * 3600:
                latch("watcher reached --max-hours", "timeout")
                break
            read_control()
            if now >= next_slow:
                next_slow = now + args.slow_poll_s
                try:
                    poll_slow()
                    state["last_slow_ok"] = time.time()
                except Exception as exc:  # noqa: BLE001
                    state["last_error"] = f"slow poll: {exc}"
                    log("poll_error", which="slow", error=str(exc)[:200])
            if now >= next_fast:
                next_fast = max(next_fast + args.poll_s, now + 0.2)
                try:
                    status = poll_reactions()
                    state["last_fast_ok"] = time.time()
                    log("poll", http=status) if status == 200 else None
                except Exception as exc:  # noqa: BLE001
                    state["last_error"] = f"reactions poll: {exc}"
                    log("poll_error", which="reactions", error=str(exc)[:200])
                    status = None
                L = state["latched"]
                if L and L["kind"] == "blind" and status is not None:
                    slow_since = state["last_slow_ok"] is not None and state["last_slow_ok"] > L["t"]
                    if not slow_since:
                        next_slow = time.time()       # read labels and comments now
                    elif time.time() - L["t"] <= args.auto_resume_s:
                        log("auto_resume", was=L, after_s=round(time.time() - L["t"], 2))
                        state["latched"] = None
                        send("ok")
                        L = None
                    elif not L.get("needs_person"):
                        L["needs_person"] = True
                        log("needs_person", was=L)
                if L:
                    send("stop", L["reason"])
                elif status is not None:
                    blind_slow = state["last_slow_ok"] is None or \
                        time.time() - state["last_slow_ok"] > args.slow_blind_s
                    if blind_slow and time.time() - t_start > args.slow_blind_s:
                        latch("can't read the thread's labels and comments", "blind")
                    elif state["last_slow_ok"] is not None:
                        send("ok")
            now = time.time()
            if not state["latched"]:
                ref = state["last_fast_ok"] or t_start
                if now - ref > args.blind_s:
                    latch(f"GitHub hasn't answered the reactions read for {now - ref:.1f} s",
                          "blind")
            elif now - state["last_send"] >= 0.5:
                send("stop", state["latched"]["reason"])
            if not transport.alive():
                log("transport_dead", code=transport.proc.poll() if transport.proc else None)
                time.sleep(1.0)
                transport.restart()
            if now >= next_status:
                next_status = now + 0.5
                write_status()
            time.sleep(0.05)
    finally:
        write_status()
        log("exit", latched=state["latched"], polls=state["fast_polls"], http=gh.counts)
        transport.close()


if __name__ == "__main__":
    main()
