"""Print a finished Claude session to the run log: reasoning, commands and results, filtered.

    python3 print_session_log.py LOG.json     # the action's execution_file, or a session .jsonl

Used in place of show_full_output, which prints every image Claude opens (camera stills,
screenshots of the Bambu login) and filters nothing but registered secrets. Here images are
left out, every rule in redact_stream_keys.py applies to everything, including what Claude
wrote, and e-mail addresses, IP addresses and tailnet names are hidden too.
"""
import datetime
import json
import re
import secrets
import sys

from redact_stream_keys import strict

CLIP = 20_000  # characters of one result
PERSONAL = [
    (re.compile(r"\b[A-Za-z0-9._%+-]+@(?!users\.noreply\.github\.com)[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), "<EMAIL>"),
    (re.compile(r"\b(?:[a-z0-9-]+\.)?tail[0-9a-f]{4,}\.ts\.net\b"), "<TAILNET>"),
    (re.compile(r"(?<![\d.])(?!127\.0\.0\.1|0\.0\.0\.0)(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}(?![\d.])"), "<IP>"),
    (re.compile(r"\bfd7a:115c:a1e0:[0-9a-f:]+", re.I), "<IP>"),
]


def load(path):
    text = open(path, encoding="utf-8", errors="replace").read()
    try:
        data = json.loads(text)
        return data if isinstance(data, list) else [data]
    except ValueError:  # one message per line; the last may be cut off
        out = []
        for line in text.split("\n"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
        return out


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
    for m in messages:
        who = "subagent " if m.get("parent_tool_use_id") or m.get("isSidechain") else ""
        content = (m.get("message") or {}).get("content") if m.get("type") in ("assistant", "user") else None
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for c in content or []:
            kind = c.get("type")
            if kind == "thinking" and c.get("thinking"):
                yield m, f"{who}thinking", c["thinking"]
            elif kind == "text":
                yield m, who + ("Claude" if m["type"] == "assistant" else "prompt"), c.get("text", "")
            elif kind == "tool_use":
                yield m, f"{who}{c.get('name')}", flat(c.get("input"))
            elif kind == "tool_result":
                yield m, who + ("result, failed" if c.get("is_error") else "result"), flat(c.get("content", ""))


def main():
    messages = load(sys.argv[1])
    times = [datetime.datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")).timestamp()
             for m in messages if m.get("timestamp")]
    now = datetime.datetime.now().timestamp()
    rule = strict(min(times, default=now - 6 * 3600), now)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    stop = secrets.token_hex(16)  # so that nothing in the session acts as a workflow command
    print(f"::stop-commands::{stop}")
    n = 0
    for m, title, text in parts(messages):
        for rx, new in PERSONAL:
            text = rx.sub(new, text)
        text = rule(text)  # before clipping, so that no secret is cut into a form the rules miss
        if len(text) > CLIP:
            text = f"{text[:CLIP]}\n[{len(text) - CLIP} more characters]"
        print(f"\n=== {(m.get('timestamp') or '')[:19]} {title}\n{text}")
        n += 1
    print(f"\n::{stop}::")
    print(f"{n} entries, filtered; images left out")


if __name__ == "__main__":
    main()
