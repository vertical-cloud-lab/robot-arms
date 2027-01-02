"""Hide secrets that GitHub can't mask in what Claude's tools print.

GitHub masks only the secrets it knows. YouTube stream keys are made fresh for every
broadcast, and a Bambu login makes fresh tokens, so a command that prints one would put it
in Claude's context, and from there in a comment or the public run log.

settings.json runs this two ways, because neither covers everything:
  PostToolUse   filters any tool's result (Read, Grep, MCP...), but Claude Code doesn't
                let hooks change the output of a command that fails.
  SessionStart  makes every Bash command send its output through `--filter`, which covers
                the ones that fail.
Runs that hold the Bambu login (BAMBU_PASSWORD is set) get the stricter rules too. The
workflows also use `strict()` from here, through print_session_log.py.
Text without a secret is left as it is. Tests: test_redact.py.
"""
import base64
import hashlib
import hmac
import json
import math
import os
import re
import shlex
import struct
import sys
import time
import urllib.parse

G = r"[a-z0-9]{4}"
ALWAYS = [
    # YouTube stream keys, alone or in a stream address
    (re.compile(r"(rtmps?://[^\s\"'<>\\]*?/live2/)(?=[\w-]*[0-9])[\w-]{8,}"), r"\1<KEY>"),
    (re.compile(rf"(?<![A-Za-z0-9-])(?=[a-z-]*[0-9])(?=[0-9-]*[a-z]){G}(?:-{G}){{3,4}}(?![A-Za-z0-9-])"), "<KEY>"),
    # Tokens with a recognizable form: JWTs, bearer headers, GitHub tokens minted mid-run
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), "<TOKEN>"),
    (re.compile(r"(?i)(\bbearer\s+)(?=[A-Za-z._~+/=-]*\d)[A-Za-z0-9._~+/=-]{20,}"), r"\1<TOKEN>"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{50,})"), "<TOKEN>"),
    # ...and other services' tokens: Claude, Hugging Face, Google, AWS, Slack, Tailscale
    (re.compile(r"\b(?:sk-ant-[\w-]{20,}|hf_[A-Za-z0-9]{30,}|AIza[\w-]{35}|ya29\.[\w-]{20,}|GOCSPX-[\w-]{20,}|1//0[\w-]{30,}|(?:AKIA|ASIA)[A-Z0-9]{16}\b|xox[a-z]-[\w-]{20,}|tskey-[\w-]{20,})"), "<TOKEN>"),
    # Bambu's access and refresh tokens, which are the whole login
    (re.compile(r"(?<![A-Za-z0-9_-])AQ[A-Z][A-Za-z0-9_-]{80,}={0,2}"), "<TOKEN>"),
    # A password inside an address, as in a printer camera's rtsps://bblp:CODE@...
    (re.compile(r"(://[^/\s:@\"'<>]+:)(?=[^/\s@\"'<>]*\d)[^/\s@\"'<>${]{6,}(?=@)"), r"\1<CODE>"),
    (re.compile(r"(bambu:///)(?=\S*(?:authkey|passwd|:))[^\s\"'<>]+"), r"\1<CODE>"),
    # BambuStudio.conf lists every printer's access code by serial number, in plain text
    (re.compile(r"""(\\*["'][0-9A-Z]{15}\\*["']\s*:\s*\\*["'])[0-9A-Za-z]{8}(?=\\*["'])"""), r"\1<CODE>"),
    # Fields of Bambu's login, camera and printer replies, as JSON (escaped or not) or Python
    (re.compile(r"""(?ix)((?:access_?token|refresh_?token|tfa_?key|tt_?code|auth_?key|(?:dev_|user_)?access_?code|ttcode_enc|stream_(?:key|salt)|bbl_csrf_token|upload_ticket)
                    \\*["']\s*[:=]\s*\\*["'])(?=[^"'\\]*\d)[^"'\\\s]{6,}"""), r"\1<TOKEN>"),
    # ...and unquoted, as in an env listing, a cookie or a form
    (re.compile(r"(?i)((?:access_?token|refresh_?token|tfa_?key)\s*[:=]\s*)(?=[\w+/=-]*\d)[\w+/=-]{20,}"), r"\1<TOKEN>"),
    (re.compile(r"(?i)(access_?code\w*\s*[:=]\s*)(?=[a-z]*\d)[a-z0-9]{8}\b(?!\s*[(.\[])"), r"\1<CODE>"),
]
STRICT = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)"), "<PRIVATE KEY>"),
    # Signed upload and download links, whose query string is the permission
    (re.compile(r"(https?://[^\s\"'<>?/]*(?:bambulab\.com|amazonaws\.com)[^\s\"'<>?]*\?)[^\s\"'<>]+", re.I), r"\1<SIGNED>"),
    (re.compile(r"(https?://[^\s\"'<>?]*\?)[^\s\"'<>]*(?:X-Amz-|Signature=|sig=|token=|auth_key=)[^\s\"'<>]*", re.I), r"\1<SIGNED>"),
    (re.compile(r"(?i)((?:set-)?cookie\\*[\"']?\s*[:=]\s*\\*[\"']?)[^\r\n\"']{8,}"), r"\1<COOKIE>"),
    (re.compile(r"""(?ix)((?:\bcode|\bticket|passwd|tfa_?code)\\*["']\s*:\s*\\*["'])(?=[^"'\\]*\d)[^"'\\\s]{6,}"""), r"\1<CODE>"),
    (re.compile(r"""(?ix)((?:\btoken|passwd|password|secret)\\*["']?\s*[:=]\s*\\*["']?)
                    (?=[^\s"'\\,;)}]*\d)(?=[^\s"'\\,;)}]*[a-z])[^\s"'\\,;)}<]{8,}"""), r"\1<TOKEN>"),
]
# Any other long random string: URL-safe (judged between slashes, so paths stay), or base64 with + and /
OPAQUE = re.compile(r"(?<![A-Za-z0-9_=+-])[A-Za-z0-9_-]{32,}={0,2}(?![A-Za-z0-9_=-])|(?<![A-Za-z0-9+/=])(?=[A-Za-z0-9/]*\+)[A-Za-z0-9+/]{32,}={0,2}")
SECRET_NAME = re.compile(r"(PASSWORD|PASSWD|SECRET|TOKEN|SEED|_KEY|_PAT(?:_|$)|ACCESS_CODE|SERIAL|MONGODB_URI|LAMBDA_FUNCTION_URL|USERNAME$|_IP$)")


def looks_random(s):
    """A long opaque token, as opposed to a hash, a name or words joined by dashes."""
    if re.fullmatch(r"[0-9a-f-]+|[0-9A-F-]+|session_\w{24}", s) or len(s) / len(re.split("[-_+/]+", s)) < 9:
        return False
    n = len(s)
    entropy = -sum(c / n * math.log2(c / n) for c in (s.count(ch) for ch in set(s)))
    return all(re.search(c, s) for c in ("[a-z]", "[A-Z]", r"\d")) and len(re.findall(r"\d", s)) >= 3 and entropy >= 4.2


def known_values():
    """Secrets in the environment, as they are and in the forms GitHub doesn't mask."""
    found, env = set(), list(os.environ.items())
    for name, v in list(env):  # a login inside an address, such as the database's
        inside = re.match(r"\w[\w+.-]*://[^/:@\s]*:([^/@\s]+)@", v)
        if inside:
            env += [(name + "_PASSWORD", inside[1]), (name + "_PASSWORD", urllib.parse.unquote(inside[1]))]
    for name, v in env:
        short = 4 if re.search("PASSWORD|ACCESS_CODE", name) else 7
        if not SECRET_NAME.search(name) or len(v) < short or os.path.exists(v):
            continue
        raw = v.encode()
        for before in range(3):  # base64 of a longer text that has it somewhere inside
            b64 = base64.b64encode(bytes(before) + raw).decode().rstrip("=")
            part = b64[[0, 2, 3][before]:len(b64) - (1 if (before + len(raw)) % 3 else 0)]
            if len(part) >= 8:
                found |= {part, part.replace("+", "-").replace("/", "_")}
        found |= {v, urllib.parse.quote(v, safe=""), urllib.parse.quote_plus(v), json.dumps(v)[1:-1],
                  raw.hex()}
    return sorted(found, key=len, reverse=True)


def login_codes(start, end):
    """The authenticator codes that bambu-totp could have shown between two times."""
    seed = os.environ.get("BAMBU_TOTP_SEED", "").replace(" ", "").upper()
    codes = set()
    try:
        key = base64.b32decode(seed + "=" * (-len(seed) % 8))
    except ValueError:
        return codes
    for step in range(int(start) // 30 - 2, int(end) // 30 + 3) if key else ():
        digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
        at = digest[-1] & 0x0F
        codes.add(f"{(struct.unpack('>I', digest[at:at + 4])[0] & 0x7FFFFFFF) % 10**6:06d}")
    return codes


def strict(start=None, end=None):
    """A function that applies every rule, for text printed between two times (default: now)."""
    values, span = known_values(), (start, end) if start else None
    fixed = login_codes(*span) if span else None

    def apply(text):
        for v in values:
            text = text.replace(v, "<SECRET>")
        text = basic(text)
        for rx, new in STRICT:
            text = rx.sub(new, text)
        text = OPAQUE.sub(lambda m: "<TOKEN>" if looks_random(m.group()) else m.group(), text)
        if re.search(r"(?<!\d)\d{3} ?\d{3}(?!\d)", text):
            codes = fixed if fixed is not None else login_codes(time.time() - 300, time.time())
            text = re.sub(r"(?<!\d)(\d{3}) ?(\d{3})(?!\d)", lambda m: "<CODE>" if m[1] + m[2] in codes else m.group(), text)
        return text
    return apply


def basic(text):
    for rx, new in ALWAYS:
        text = rx.sub(new, text)
    return text


# Runs in Claude's shell before each command. On exit it waits for the filter to finish
# printing, up to 2 s in case a background program still holds the output open. `trap` is
# wrapped so that a command's own EXIT trap runs before that wait instead of replacing it.
SHELL = """
if [ -n "$BASH_VERSION" ] && [ -z "$_KEY_FILTER" ] && [ -x "@PYTHON@" ]; then
  _KEY_FILTER=1
  exec > >(exec "@PYTHON@" -u @SCRIPT@ --filter) 2>&1
  _key_filter_pid=$!
  _key_filter_wait() {
    [ "$BASHPID" = "$$" ] || return 0
    exec >&- 2>&-
    for _ in {1..40}; do kill -0 $_key_filter_pid 2>/dev/null || break; sleep 0.05; done
  }
  trap() {
    [ "$1" = "--" ] && shift
    if [ "$BASHPID" != "$$" ] || [ $# -lt 2 ] || [[ "$1" == -?* ]]; then builtin trap "$@"; return; fi
    local do=$1 sig
    for sig in "${@:2}"; do
      case $sig in
        0|EXIT|exit) [ "$do" = "-" ] && builtin trap _key_filter_wait EXIT || builtin trap "$do"$'\\n_key_filter_wait' EXIT ;;
        *) builtin trap -- "$do" "$sig" ;;
      esac
    done
  }
  builtin trap _key_filter_wait EXIT
fi
"""


def clean(value, rule, key=""):
    if isinstance(value, str):
        return value if key in ("base64", "data") and len(value) > 1000 else rule(value)  # an image
    if isinstance(value, list):
        return [clean(v, rule) for v in value]
    if isinstance(value, dict):
        return {k: clean(v, rule, k) for k, v in value.items()}
    return value


def filter_stdin(rule):
    for line in sys.stdin.buffer:
        text = line.decode("utf-8", "surrogateescape")
        sys.stdout.buffer.write(rule(text).encode("utf-8", "surrogateescape"))
        sys.stdout.buffer.flush()


def main():
    rule = strict() if os.environ.get("BAMBU_PASSWORD") else basic
    if "--filter" in sys.argv:
        return filter_stdin(rule)
    event = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    if event["hook_event_name"] == "SessionStart":
        if os.environ.get("CLAUDE_ENV_FILE"):
            path = lambda p: p.replace("\\", "/")  # noqa: E731
            with open(os.environ["CLAUDE_ENV_FILE"], "a", newline="\n") as f:
                f.write(SHELL.replace("@PYTHON@", path(sys.executable)).replace(
                    "@SCRIPT@", shlex.quote(path(os.path.abspath(__file__)))))
    else:
        before = event.get("tool_response")
        after = clean(before, rule)
        if after != before:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PostToolUse", "updatedToolOutput": after}}))


if __name__ == "__main__":
    main()
