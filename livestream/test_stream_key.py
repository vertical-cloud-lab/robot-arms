"""device.py's stream key stays out of the process list and ffmpeg's messages, and still arrives.

    python3 livestream/test_stream_key.py     # Linux with ffmpeg, numpy, opencv and requests; ~10 s

ffmpeg sends to another ffmpeg on this machine instead of YouTube. The key is made up.
"""
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp(prefix="key-test-")
sys.dont_write_bytecode = True
with open(os.path.join(TMP, "my_secrets.py"), "w") as f:
    f.write('CAM_NAME, WORKFLOW_NAME, LAMBDA_FUNCTION_URL = "t", "t", "http://127.0.0.1:9/"\n')
sys.path[:0] = [TMP, HERE]

import device  # noqa: E402

KEY = "-".join(["f4ke", "t3st", "k3y0", "n0tr", "e4l9"])
W, H = 320, 180
messages = os.path.join(TMP, "messages")


def send(port, seconds):
    """Stream black frames, and return (command lines while running, ffmpeg's messages)."""
    keep, log = os.dup(2), os.open(messages, os.O_CREAT | os.O_TRUNC | os.O_WRONLY)
    os.dup2(log, 2)  # ffmpeg writes its messages to our stderr
    try:
        enc = device.start_ffmpeg(f"rtmp://127.0.0.1:{port}/live2/{KEY}", W, H)
    finally:
        os.dup2(keep, 2)
    ps = subprocess.run(["ps", "-ww", "-p", str(enc.pid), "-o", "args="], capture_output=True, text=True).stdout
    try:
        for _ in range(int(seconds * device.FRAME_RATE)):
            enc.stdin.write(bytes(W * H * 3))
            time.sleep(1 / device.FRAME_RATE)
    except BrokenPipeError:
        pass
    enc.kill()
    enc.wait()
    return ps, open(messages).read()


server = subprocess.Popen(
    ["ffmpeg", "-hide_banner", "-loglevel", "debug", "-listen", "1", "-i",
     f"rtmp://127.0.0.1:19350/live2/{KEY}", "-f", "null", "-"],
    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
time.sleep(1)
ps, said = send(19350, 5)
got = server.communicate(timeout=10)[0]
assert "rtmp://127.0.0.1:19350/live2" in ps and KEY not in ps, "key in the process list"
assert KEY not in said, "key in ffmpeg's messages"
assert "Unexpected stream" not in got, "the server expected another key"
assert "Video: h264" in got, "video arrived"
ps, said = send(19, 3)  # nothing listens there
assert "Error opening output" in said and KEY not in said, "key in the error message"
print("PASSED")
