"""The 8-hourly change of broadcast in device.py, on any Linux machine with ffmpeg.

    python3 livestream/test_rollover.py       # needs numpy, opencv-python-headless and requests; ~30 s

device.py's main() is the real one. The Lambda, the camera and the face detectors are stand-ins, and
an "hour" is a second. ffmpeg writes to a file for each broadcast instead of YouTube.
"""
import json
import os
import signal
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="roll-test-")
sys.dont_write_bytecode = True
calls, live, made, fail = [], set(), [], {"create": 0, "end": 0}
T0 = time.time()


class Lambda(BaseHTTPRequestHandler):
    def do_POST(self):
        action = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["action"]
        code, out = 200, {"status": "ended"}
        if fail[action]:
            fail[action] -= 1
            code, out = 400, {"error": "test"}
        elif action == "create":
            time.sleep(0.5)
            made.append(f"video{len(made):06d}")
            out = {"result": {"ffmpeg_url": f"rtmp://test/{made[-1]}", "video_id": made[-1]}}
        else:
            live.clear()  # like the real one: ends every broadcast that is live
        calls.append((round(time.time() - T0, 1), action, code, len(made)))
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(out).encode())

    def log_message(self, *a):
        pass


server = HTTPServer(("127.0.0.1", 0), Lambda)
threading.Thread(target=server.serve_forever, daemon=True).start()
with open(os.path.join(TMP, "my_secrets.py"), "w") as f:
    f.write(f"""
CAM_NAME, WORKFLOW_NAME, LAMBDA_FUNCTION_URL = "t", "t", "http://127.0.0.1:{server.server_port}/"
SHARED_FEED, FRAME_RATE, SNAPSHOT_PATH, PAUSE_DIR = "front", 10, None, {TMP!r}
BROADCAST_STATE, PACER_STATE = {TMP + "/b.json"!r}, {TMP + "/p.json"!r}
ROLLOVER_HOURS, ROLLOVER_LATEST_HOURS = 5 / 3600, 11 / 3600
ROLLOVER_HOLD_FILE, CREATE_RETRY_SEC = {TMP + "/hold"!r}, 1
""")
sys.path[:0] = [TMP, HERE]
import numpy as np  # noqa: E402

import device  # noqa: E402


class Camera:
    running = True

    def start(self): pass
    def stop(self): pass

    def get(self):
        time.sleep(0.1)
        return np.random.randint(0, 255, (90, 160, 3), np.uint8).repeat(8, 0).repeat(8, 1)


class Blur:
    def __init__(self, *a): pass
    def describe(self): return "none"
    summary = describe


real_cmd = device.ffmpeg_cmd


def cmd(url, w, h):
    live.add(url.rsplit("/", 1)[1])
    starts.append((url.rsplit("/", 1)[1], time.time()))
    return real_cmd(url, w, h)[:-1] + [os.path.join(TMP, url.rsplit("/", 1)[1] + ".flv")]


starts = []
device.ffmpeg_cmd, device.SharedFeed, device.FaceBlur = cmd, Camera, Blur
device.render = lambda f, v, b: (f, 0)
device.wait_for_camera = lambda: 0
device.CHECKABLE = False
device.CLOCK_SYNCED = device.Path(TMP)
sizes = {}


def script():
    time.sleep(8)                                 # video0 -> video1 at 5 "hours"
    sizes["after first"] = (list(made), set(live))
    open(TMP + "/hold", "w").close()              # someone is watching the arm
    time.sleep(6.5)                               # video1 is now over 5, under 11: must stay
    sizes["held"] = (list(made), set(live))
    time.sleep(5)                                 # past 11: moves anyway
    sizes["past the latest"] = (list(made), set(live))
    os.remove(TMP + "/hold")
    fail.update(create=1, end=1)                  # the next change has one refusal of each
    time.sleep(4)
    sizes["during a refusal"] = (list(made), set(live))
    os.kill(os.getpid(), signal.SIGTERM)


device.time = type("T", (), {**{k: getattr(time, k) for k in ("time", "monotonic", "strftime", "localtime", "gmtime")
                                if hasattr(time, k)},
                             "sleep": staticmethod(lambda s: time.sleep(min(s, 0.5)))})
threading.Thread(target=script, daemon=True).start()
try:
    device.main()
except SystemExit:
    pass
print(json.dumps(calls), "\n", sizes)
assert sizes["after first"] == (["video000000", "video000001"], {"video000001"}), "first change"
assert sizes["held"] == sizes["after first"], "held while the arm is in use"
assert sizes["past the latest"] == (made[:3], {"video000002"}), "moves by the latest time"
acts = [(a, c) for _, a, c, _ in calls]
assert acts[:4] == [("end", 200), ("create", 200), ("create", 200), ("end", 200)], "make the next before ending"
saved = json.load(open(TMP + "/b.json"))
assert saved["video_id"] == made[-1] or saved["video_id"] in made, "saved for a restart"
gaps = [round(starts[i][1] - T0 - [t for t, a, c, n in calls if a == "end" and c == 200][i], 1) for i in (1, 2)]
print("from the old broadcast's end to sending to the new one:", gaps, "s")
assert max(gaps) < 2, "quick switch"
for v in made[:2]:
    assert os.path.getsize(f"{TMP}/{v}.flv") > 10_000, f"{v} got video"
print("PASSED")
