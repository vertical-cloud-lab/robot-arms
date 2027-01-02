"""Checks for redact_stream_keys.py and print_session_log.py, with made-up secrets only.

    python3 .claude/hooks/test_redact.py
"""
import base64
import contextlib
import io
import json
import os
import random
import string
import subprocess
import sys
import tempfile
import time
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
rng = random.Random(1)


def made_up(n, chars=string.ascii_letters + string.digits + "-_"):
    return "a1B2c3" + "".join(rng.choice(chars) for _ in range(n - 6))


KEY = "-".join(["f4ke", "t3st", "k3y0", "n0tr", "e4l9"])
TOK, REF, JWT = "AQC" + made_up(147), "AQA" + made_up(139), ".".join(["ey" + "J" + made_up(40), made_up(90), made_up(43)])
PW, USER, SEED = "Made-up p@ss/" + made_up(8), "someone.fake@example.org", base64.b32encode(b"made-up seed 1234567").decode()
CODE8, SIG = "3f9a07c1", made_up(40, string.hexdigits)
for name in [n for n in os.environ if n.startswith("BAMBU_")]:
    del os.environ[name]
import redact_stream_keys as r  # noqa: E402

always = {
    "stream key": f"key {KEY}", "stream address": f"rtmp://a.rtmp.youtube.com/live2/{KEY}?x=1",
    "JWT": f"got {JWT} ok", "bearer": f"Authorization: Bearer {TOK}", "GitHub": "ghs_" + "a1" * 20,
    "json": json.dumps({"accessToken": TOK, "refreshToken": REF, "expiresIn": 7776000}),
    "json in json": json.dumps({"body": json.dumps({"accessToken": TOK, "tfaKey": made_up(30)})}),
    "python dict": str({"access_token": TOK}), "env": f"ACCESS_TOKEN={TOK}", "camera": json.dumps({"ttcode": made_up(20), "authkey": made_up(10)}),
    "bind list": json.dumps({"dev_id": "x", "dev_access_code": CODE8}), "access code": f"A1_MINI_ACCESS_CODE={CODE8}",
    "bare Bambu token": f"-P {TOK}", "Studio settings": json.dumps({"access_code": {"01S00C123456789": CODE8}}, indent=2),
    "escaped newline": json.dumps({"dev_access_code": CODE8 + "\n"}), "camera address": f"rtsps://bblp:{CODE8}@printer/streaming/live/1",
    "tunnel": f"bambu:///tutk?uid=A&authkey=b1&passwd={CODE8}", "user code": str({"user_access_code": CODE8}),
}
OTHER = made_up(64)
PEM = "-----BEGIN PRIVATE KEY-----\n" + made_up(64) + "\n" + made_up(20) + "\n-----END PRIVATE KEY-----"
bad = [OTHER, PEM.split("\n")[2], TOK, REF, JWT, KEY, CODE8, PW, USER, SEED, SIG]
for what, text in always.items():
    out = r.basic(text)
    assert out != text and not any(b in out for b in bad), (what, out)
assert '"expiresIn": 7776000' in r.basic(always["json"])

harmless = [
    "550e8400-e29b-41d4-a716-446655440000", "5dc43deea0f8d637aef86e412c7fc4030542c83c", "claude/issue-139-20270102-0901",
    "sha256:cbe24006683f8eb669266162894b9a522a1af52f2665fbc63a4bb032ed26ac10", "s-20270101T071154Z", "x=123456 y=654321",
    'access_code = os.environ["A1_MINI_ACCESS_CODE"]', "accessToken = login(user, get_code2())", "HMS 0500-0500-0001-0007",
    "rtmp://a.rtmp.youtube.com/live2/$KEY", '{"accessToken": "", "expiresIn": 0}', "token = f(x1)", "Bearer $TOKEN", "https://x-access-token:$GH_TOKEN@github.com/a/b", '"01S00C123456789": "RUNNING"',
    "/home/runner/work/robot-arms/PiPER/Sandbox2/Print3/thing_Long-Name4.py", "https://github.com/a/b/actions/runs/53293249371",
    "https://www.youtube.com/watch?v=4sfxsVO5dhQ", "toolu_01XLfftt1jy6iANKuUiMChFf", "motion 2, 12.4 h, 200 C bed 65 C", "https://claude.ai/code/session_01M9ry6B5k2uhVdNgjySERBP",
    "C:/Users/me/.claude/projects/C--Users-me-Documents-GitHub-Lab-robot-arms-2/3f2a9c10-aaaa-4bbb-8ccc-123456789abc.jsonl",
    "PiPER-Sandbox/Print_Removal/campaign_2026-12-29T20-15-33Z_Front_Camera_Recording_720p.mp4",
]
for text in harmless:
    assert r.basic(text) == text, (text, r.basic(text))

os.environ.update(BAMBU_PASSWORD=PW, BAMBU_USERNAME=USER, BAMBU_TOTP_SEED=SEED)
now = time.time()
code = next(iter(r.login_codes(now, now)))
s = r.strict()
hidden = dict(always, **{
    "password": f"typed {PW}.", "url-encoded": "p=" + urllib.parse.quote(PW, safe=""), "base64": base64.b64encode(PW.encode()).decode(),
    "json-escaped": json.dumps({"p": PW}), "user": f"u={USER}", "seed": SEED, "other token": OTHER, "in a path": f"/users/{OTHER}/x", "base64 with +": made_up(30) + "+/" + made_up(30, string.ascii_letters), "login code": json.dumps({"account": "x", "code": "123456"}), "private key": PEM,
    "old upload link": f"https://s3.us-west-2.amazonaws.com/or-cloud-upload-prod/users/1/a?AWSAccessKeyId=A&Expires=1&Signature={SIG}",
    "model link": f"https://model-file.bambulab.com/a.3mf?at=1&key={SIG}", "code": f"{code}",
    "spaced code": f"{code[:3]} {code[3:]}", "cookie": f"Set-Cookie: token={TOK}; Path=/", "token field": json.dumps({"token": made_up(24)}),
    "signed": f"https://s3.us-west-2.amazonaws.com/b/f.3mf?X-Amz-Date=1&X-Amz-Signature={SIG}&x=1",
})
for what, text in hidden.items():
    out = s(text)
    assert out != text and not any(b in out for b in bad + [code, urllib.parse.quote(PW, safe="")]), (what, out)
for text in harmless:
    assert s(text) == text or "TOKEN>" in s(text) and "Bearer" in text, (text, s(text))
img = {"type": "image", "file": {"base64": "iVBORw0" + "aB3+" * 4000, "type": "image/png"}}
assert r.clean(img, s) == img, "Claude still sees its screenshots"

with tempfile.TemporaryDirectory() as d:
    p = os.path.join(d, "log.json")
    ts = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(now - 3 * 3600))
    old = next(iter(r.login_codes(now - 7200, now - 7200)))
    mid = {"assistant": [{"type": "thinking", "thinking": f"The code was {old}, so {TOK}"}, {"type": "text", "text": "Logged in."},
                         {"type": "tool_use", "name": "Bash", "input": {"command": f"curl -H 'Authorization: Bearer {TOK}' 100.101.102.103"}}],
           "user": [{"type": "tool_result", "is_error": True, "content": [{"type": "text", "text": f"::add-mask::x\n{hidden['json in json']} a.b@byu.edu pi.tail1234.ts.net"},
                                                         {"type": "image", "source": {"type": "base64", "data": img["file"]["base64"]}}]}]}
    msgs = [{"type": "system", "secretish": TOK}] + [{"type": k, "timestamp": ts, "message": {"content": v}} for k, v in mid.items()]
    for body in (json.dumps(msgs), "\n".join(map(json.dumps, msgs)) + '\n{"cut'):
        open(p, "w", encoding="utf-8").write(body)
        out = subprocess.run([sys.executable, "-B", os.path.join(HERE, "print_session_log.py"), p], capture_output=True, check=True).stdout.decode()
        assert not any(b in out for b in bad + [old, "iVBORw0", "byu.edu", "tail1234", "100.101"]), out
        assert all(w in out for w in ("thinking", "The code was <CODE>", "Logged in.", "[image left out]", "result, failed")), out
        assert out.startswith("::stop-commands::") and out.index("::add-mask::") < out.rindex("\n::"), out
    for fail in (0, 1):  # the shell filter, including a command that fails
        env = dict(os.environ, CLAUDE_ENV_FILE=os.path.join(d, f"env{fail}"))
        hook = os.path.join(HERE, "redact_stream_keys.py")
        subprocess.run([sys.executable, "-B", hook], input=b'{"hook_event_name": "SessionStart"}', env=env, check=True)
        if os.name == "posix":
            q = subprocess.run(["bash", "-c", f'source "$CLAUDE_ENV_FILE"; echo "{TOK}"; echo "$BAMBU_PASSWORD" >&2; exit {fail}'],
                               env=env, capture_output=True, text=True)
            assert q.returncode == fail and "<TOKEN>" in q.stdout and "<SECRET>" in q.stdout and TOK not in q.stdout + q.stderr, q
print("PASSED")
