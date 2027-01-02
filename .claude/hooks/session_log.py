"""Show a Claude session as it happens: reasoning, commands and results, filtered.

    python3 session_log.py start       # before the Claude step: runs in the background
    python3 session_log.py rest        # after it: shows whatever the live log missed
    python3 session_log.py read RUN    # print a session, running or finished (needs gh)

Used in place of show_full_output, which also publishes every image Claude opens (camera
stills, screenshots of the Bambu login) and filters nothing but registered secrets. Here
images are left out, every rule in redact_stream_keys.py applies to everything, including what
Claude wrote, and e-mail addresses, IP addresses and tailnet names are hidden too.

Claude Code writes each message of a session to a file as it goes. `start` follows that file
and writes each new message to two places:
  - the Claude step's log, for people watching the run's page. GitHub's API can be many
    minutes behind with a step that is still running, so this isn't enough for sessions.
  - a check run named "Session log <run id>" on the run's commit, which `read` reads. It needs
    CHECKS_TOKEN, with checks: write. A new one starts every 60,000 characters.
"""
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time
import urllib.request

from redact_stream_keys import strict

CLIP = 20_000  # characters of one result
PART = 60_000  # characters in one check run, which can hold 65,535 bytes
WORK = os.path.join(os.environ.get("RUNNER_TEMP") or "/tmp", "session-log")
STATE = os.path.join(WORK, "state.json")  # when it started, and how much of each file is printed
PERSONAL = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), "<EMAIL>"),
    (re.compile(r"\b(?:[a-z0-9-]+\.)?tail[0-9a-f]{4,}\.ts\.net\b"), "<TAILNET>"),
    (re.compile(r"(?<![\d.])(?!127\.0\.0\.1|0\.0\.0\.0)(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\d.])"), "<IP>"),
    (re.compile(r"\bfd7a:115c:a1e0:[0-9a-f:]+", re.I), "<IP>"),
]


def flat(value):
    """Text of a tool's input or result, without images or other binary data."""
    if isinstance(value, str):
        return "[data left out]" if re.match(r"(data:[\w/+.-]+;base64,)?[A-Za-z0-9+/=]{2000,}", value) else value
    if isinstance(value, list):
        return "\n".join(flat(v) for v in value)
    if isinstance(value, dict):
        if value.get("type") in ("image", "document"):
            return f"[{value['type']} left out]"
        if value.get("type") == "text":
            return flat(value.get("text", ""))
        return "\n".join(f"{k}: {flat(v)}" for k, v in value.items())
    return json.dumps(value)


def parts(messages):
    """(time, title, text) for each thing Claude thought, wrote, ran or got back."""
    for m in messages:
        who = "subagent " if m.get("isSidechain") else ""
        content = (m.get("message") or {}).get("content") if m.get("type") in ("assistant", "user") else None
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for c in content or []:
            kind = c.get("type")
            if kind == "thinking" and c.get("thinking"):
                yield (m.get("timestamp") or "")[11:19], f"{who}thinking", c["thinking"]
            elif kind == "text":
                yield (m.get("timestamp") or "")[11:19], who + ("Claude" if m["type"] == "assistant" else "prompt"), c.get("text", "")
            elif kind == "tool_use":
                yield (m.get("timestamp") or "")[11:19], f"{who}{c.get('name')}", flat(c.get("input"))
            elif kind == "tool_result":
                yield (m.get("timestamp") or "")[11:19], who + ("result, failed" if c.get("is_error") else "result"), flat(c.get("content", ""))


def session_files():
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.expanduser("~/.claude")
    return sorted(glob.glob(os.path.join(home, "projects", "**", "*.jsonl"), recursive=True), key=os.path.getmtime)


def save(state):
    with open(STATE + ".new", "w") as f:
        json.dump(state, f)
    os.replace(STATE + ".new", STATE)


def new_entries(state):
    """What was added to the session files since last time, filtered, as blocks of lines."""
    rule = None
    for path in session_files():
        done = state["read"].get(path, 0)
        if os.path.getsize(path) <= done:
            continue
        with open(path, "rb") as f:
            f.seek(done)
            new = f.read()
        new = new[:new.rfind(b"\n") + 1]  # the last line may be half written
        # Login codes change every 30 s; cover all since the start.
        rule = rule or strict(state["since"], time.time() + 60)
        for line in new.splitlines(keepends=True):
            try:
                message = json.loads(line)
            except ValueError:
                message = {}
            for at, title, text in parts([message] if isinstance(message, dict) else []):
                text = rule(text)  # before clipping, so that no secret is cut into a form the rules miss
                for rx, hidden in PERSONAL:
                    text = rx.sub(hidden, text)
                if len(text) > CLIP:
                    text = f"{text[:CLIP]}\n[{len(text) - CLIP} more characters]"
                # "| " and "# #[" keep GitHub from taking anything in it as a workflow command.
                state["text"] += f"=== {at} {title}\n" + "".join(
                    f"| {x}\n" for x in re.split(r"\r\n|\r|\n", text.replace("##[", "# #[")))
            done += len(line)
        state["read"][path] = done


def show(fd, state):
    """Write what isn't in the step's log yet."""
    data = state["text"].encode("utf-8", "replace")
    while len(data) > state["shown"]:
        block = data[state["shown"]:state["shown"] + 4096]  # written whole up to this size
        block = block[:block.rfind(b"\n") + 1] or block
        state["shown"] += os.write(fd, block)


def post(state):
    """Put what isn't in a check run yet into the newest one, or into new ones."""
    token = os.environ.get("CHECKS_TOKEN")
    while token and len(state["text"]) > state["posted"]:
        first = state["part_from"]
        text = state["text"][first:first + PART]
        while len(text.encode()) > PART:
            text = text[:len(text) * 9 // 10]
        full = first + len(text) < len(state["text"])
        if full:
            text = text[:text.rfind("\n") + 1] or text
        run = os.environ["GITHUB_RUN_ID"]
        body = {"name": f"Session log {run}", "status": "completed", "conclusion": "neutral",
                "details_url": f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{run}",
                "output": {"title": "What Claude is doing in this run", "text": f"~~~~~~text\n{text}~~~~~~",
                           "summary": "Filtered, without images. Updated while the session runs."}}
        url = f"{os.environ['GITHUB_API_URL']}/repos/{os.environ['GITHUB_REPOSITORY']}/check-runs"
        if state["check"]:
            url += f"/{state['check']}"
        else:
            with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as f:  # a PR's own commit, not its test merge
                pr = json.load(f).get("pull_request") or {}
            body["head_sha"] = (pr.get("head") or {}).get("sha") or os.environ["GITHUB_SHA"]
        request = urllib.request.Request(url, json.dumps(body).encode(), method="PATCH" if state["check"] else "POST",
                                         headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=20) as reply:
            state["check"] = json.load(reply)["id"]
        state["posted"] = first + len(text)
        if full:
            state["part_from"], state["check"] = state["posted"], None


def claude_log():
    """The output of the process that started Claude, or None while Claude isn't running."""
    procs = {}
    for d in glob.glob("/proc/[0-9]*"):
        try:
            args = open(d + "/cmdline", "rb").read()
            parent = open(d + "/stat", "rb").read().rsplit(b")", 1)[1].split()[1].decode()
        except OSError:
            continue
        procs[os.path.basename(d)] = (b"stream-json" in args, parent)
    for is_claude, parent in procs.values():
        up, inside = parent, False  # a Claude that this session started isn't the one
        while up in procs and not inside:
            inside, up = procs[up]
        if is_claude and parent in procs and not inside:
            try:
                return os.open(f"/proc/{parent}/fd/1", os.O_WRONLY)
            except OSError:
                continue
    return None


def follow():
    """Until told to stop, show new messages in the Claude step's log and the check run."""
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    state, next_post = json.load(open(STATE)), 0
    while not stop:
        before = (len(state["text"]), state["shown"], state["posted"], len(state["read"]))
        new_entries(state)
        # Only open it while there's something to write: the step can't end while we hold it.
        fd = claude_log() if len(state["text"].encode("utf-8", "replace")) > state["shown"] else None
        if fd is not None:
            try:
                show(fd, state)
            except BrokenPipeError:
                pass  # that step is over; `rest` shows it
            finally:
                os.close(fd)
        if time.time() > next_post and len(state["text"]) > state["posted"]:
            next_post = time.time() + 20  # GitHub allows 1,000 requests an hour for the whole repo
            try:
                post(state)
            except OSError as e:  # includes HTTP errors; try again later
                print(f"check run: {type(e).__name__} {getattr(e, 'code', '')}", file=sys.stderr, flush=True)
                next_post = time.time() + 60
        if before != (len(state["text"]), state["shown"], state["posted"], len(state["read"])):
            save(state)
        time.sleep(1)


def read(run):
    repo = os.environ.get("GITHUB_REPOSITORY") or "vertical-cloud-lab/robot-arms"

    def gh(path, jq):
        return subprocess.run(["gh", "api", "--paginate", path, "--jq", jq], capture_output=True, check=True).stdout.decode()
    sha = gh(f"repos/{repo}/actions/runs/{run}", ".head_sha").strip()
    found = gh(f"repos/{repo}/commits/{sha}/check-runs?check_name=Session%20log%20{run}&filter=all&per_page=100",
               ".check_runs[] | [.id, .output.text] | @json").splitlines()
    for _, text in sorted(json.loads(x) for x in found):
        sys.stdout.write(text.removeprefix("~~~~~~text\n").removesuffix("~~~~~~"))
    if not found:
        sys.exit("No session log for that run yet")


def main():
    if sys.argv[1] == "start":
        os.makedirs(WORK, exist_ok=True)
        save({"since": time.time(), "read": {p: os.path.getsize(p) for p in session_files()},
              "text": "", "shown": 0, "posted": 0, "part_from": 0, "check": None})
        with open(os.path.join(WORK, "errors.txt"), "w") as err:
            child = subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "follow"], start_new_session=True,
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err)
        with open(os.path.join(WORK, "pid"), "w") as f:
            f.write(str(child.pid))
        print("Showing the session in the Claude step's log as it happens, filtered and without images")
    elif sys.argv[1] == "follow":
        follow()
    elif sys.argv[1] == "rest":
        pid = int(open(os.path.join(WORK, "pid")).read())
        try:
            os.kill(pid, signal.SIGTERM)
            for _ in range(100):
                os.kill(pid, 0)
                if open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] == "Z":
                    break
                time.sleep(0.1)
        except OSError:
            pass  # it has stopped
        sys.stdout.reconfigure(line_buffering=True)
        errors = open(os.path.join(WORK, "errors.txt")).read().strip().splitlines()
        if errors:
            print("The live log had a problem:", re.sub(r"[^\w .:]", "", errors[-1])[:80])
        state = json.load(open(STATE))
        new_entries(state)
        missed = len(state["text"].encode("utf-8", "replace")) > state["shown"]
        show(1, state)
        print("That was what the live log missed" if missed else "Everything was shown live")
        post(state)
        save(state)
    elif sys.argv[1] == "read":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        read(sys.argv[2])


if __name__ == "__main__":
    main()
