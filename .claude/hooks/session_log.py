"""Show a Claude session in the run log as it happens: reasoning, commands and results, filtered.

    python3 session_log.py start    # before the Claude step: runs in the background
    python3 session_log.py rest     # after it: prints whatever the live log missed

Used in place of show_full_output, which also publishes every image Claude opens (camera
stills, screenshots of the Bambu login) and filters nothing but registered secrets. Here
images are left out, every rule in redact_stream_keys.py applies to everything, including what
Claude wrote, and e-mail addresses, IP addresses and tailnet names are hidden too.

Claude Code writes each message of a session to a file as it goes. `start` follows that file
and writes to the output of the process that started Claude, which is the Claude step's log.
If it can't, nothing is lost: `rest` prints it all after the session.
"""
import glob
import json
import os
import re
import signal
import subprocess
import sys
import time

from redact_stream_keys import strict

CLIP = 20_000  # characters of one result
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


def show(fd, state):
    """Print the messages added to the session files since last time."""
    rule = None
    for path in session_files():
        done = state["printed"].get(path, 0)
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
                write(fd, f"=== {at} {title}", text)
            done += len(line)
            state["printed"][path] = done
            save(state)


def write(fd, title, text):
    # "| " and "# #[" keep GitHub from taking anything in the session as a workflow command.
    lines = [title] + ["| " + x for x in re.split(r"\r\n|\r|\n", text.replace("##[", "# #["))]
    block = b""
    for line in lines:
        line = line.encode("utf-8", "replace") + b"\n"
        if block and len(block) + len(line) > 4096:  # written whole up to this size
            os.write(fd, block)
            block = b""
        block += line
    while block:
        block = block[os.write(fd, block):]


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
    """Until told to stop, print new messages to the Claude step's log."""
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(1))
    state = json.load(open(STATE))
    while not stop:
        # Only open it while there's something to write: the step can't end while we hold it.
        if any(os.path.getsize(p) > state["printed"].get(p, 0) for p in session_files()):
            fd = claude_log()
            if fd is not None:
                try:
                    show(fd, state)
                except BrokenPipeError:
                    pass  # that step is over; `rest` prints this message
                finally:
                    os.close(fd)
        time.sleep(1)


def main():
    if sys.argv[1] == "start":
        os.makedirs(WORK, exist_ok=True)
        save({"since": time.time(), "printed": {p: os.path.getsize(p) for p in session_files()}})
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
        errors = open(os.path.join(WORK, "errors.txt")).read().strip().splitlines()
        if errors:
            print("The live log stopped early:", re.sub(r"[^\w .:]", "", errors[-1].split(":")[0]))
        state = json.load(open(STATE))
        before = sum(state["printed"].values())
        show(1, state)
        print("Everything was shown live" if sum(state["printed"].values()) == before else "That was what the live log missed")


if __name__ == "__main__":
    main()
