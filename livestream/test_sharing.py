"""The shared camera, end to end on any Linux machine with ffmpeg, without a camera or YouTube.

    python3 livestream/test_sharing.py        # needs numpy, opencv-python-headless and requests; ~1 min

camera.py, device.py's stream loop, feed_video.py and the powder doser workflow's vision.py are the
real ones. Only picamera2 is simulated: full-size frames at 14 fps, delivered 4 frames after they
are exposed, as a real camera's are, with the time of exposure drawn into the picture.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORKFLOW = os.path.join(HERE, "..", "PiPER Sandbox Scripts", "Powder-Doser Workflow 1")
TMP = tempfile.mkdtemp(prefix="share-test-")
FEEDS = tempfile.mkdtemp(prefix="share-test-", dir="/dev/shm")
os.environ.update(FRAMESHARE_DIR=FEEDS, PYTHONPATH=TMP, PYTHONDONTWRITEBYTECODE="1")
sys.dont_write_bytecode = True
sys.path[:0] = [TMP, HERE, WORKFLOW]

FILES = {
    "my_secrets.py": f"""
CAM_NAME, WORKFLOW_NAME, LAMBDA_FUNCTION_URL = "test", "test", "http://127.0.0.1:9/"
SHARED_FEED, SHARED_LENS_POSITION, FRAME_RATE, LEND_GRACE_SEC = "front", 1.2, 5, 1
PAUSE_DIR, SNAPSHOT_PATH, BROADCAST_STATE = {TMP!r}, None, {TMP + "/broadcast.json"!r}
""",
    "libcamera.py": """
class ColorSpace:
    Smpte170m = staticmethod(lambda: "smpte170m")
class controls:
    class AfModeEnum:
        Manual, Continuous = 0, 2
""",
    "picamera2.py": """
import collections, threading, time
import numpy as np

class Picamera2:
    global_camera_info = staticmethod(lambda: [{"Num": 0, "Model": "imx708_wide"}])
    camera_controls, camera_properties = {"AfMode": 0}, {"Model": "imx708_wide"}
    def __init__(self, n): self.on = True
    def create_video_configuration(self, **k): return k
    def configure(self, c):
        self.camera_config = c
        for name, pad in ("main", 64), ("lores", 0):
            w, h = c[name]["size"]
            c[name]["stride"] = w + pad                        # padded rows, as some sizes have
            c[name]["buf"] = np.full((w + pad) * h * 3 // 2, 128, np.uint8)
        assert c["controls"]["LensPosition"] == 1.2
    def start(self): self.t = threading.Thread(target=self.run, daemon=True); self.t.start()
    def run(self):
        line = collections.deque()
        while self.on:
            line.append(time.monotonic_ns())
            time.sleep(1 / 14)
            if len(line) > 4:
                self.post_callback(Request(self.camera_config, line.popleft()))
    def stop(self): self.on = False; self.t.join()
    def close(self): pass

class Request:
    def __init__(self, c, t): self.c, self.t = c, t
    def get_metadata(self): return {"SensorTimestamp": self.t + 10_000_000, "ExposureTime": 10_000}

class MappedArray:
    def __init__(self, r, name, **k): self.r, self.name = r, name
    def __enter__(self):
        c = self.r.c[self.name]
        w, h = c["size"]
        y = c["buf"][: h * c["stride"]].reshape(h, c["stride"])
        for i in range(48):  # the time, as 48 black or white bars across the top half
            y[: h // 2, w * i // 48 : w * (i + 1) // 48] = 235 if self.r.t // 1_000_000 >> i & 1 else 16
        y[h // 2 :, :w] = 128
        self.array = c["buf"]
        return self
    def __exit__(self, *a): pass
""",
}
for name, text in FILES.items():
    with open(os.path.join(TMP, name), "w") as f:
        f.write(text)

import cv2  # noqa: E402
import numpy as np  # noqa: E402

import device  # noqa: E402
import frameshare  # noqa: E402
import lending  # noqa: E402
import vision  # noqa: E402

vision.S.CAMERA_SETTLE_S = 0.0


def drawn_ms(bgr):
    """The time drawn into a frame (CLOCK_MONOTONIC, ms)."""
    h, w = bgr.shape[:2]
    return sum(1 << i for i in range(48) if bgr[h // 4, w * (2 * i + 1) // 96].mean() > 128)


def ms():
    return time.monotonic_ns() / 1e6


def holding():
    """Whether the camera is held, by the check programs that borrow it already use."""
    return subprocess.run(["pgrep", "-f", "[r]picam-vid .*--codec yuv420 .*--camera 0 "],
                          capture_output=True).returncode == 0  # fmt: skip


def wait(what, check, seconds=15):
    t = time.monotonic()
    while not check():
        assert time.monotonic() - t < seconds, f"timed out: {what}"
        time.sleep(0.05)


class Blur:
    """Stands in for the face detectors, and notes what the stream loop was given."""

    def __init__(self):
        self.seen = []

    def __call__(self, picture):
        self.seen.append((ms(), drawn_ms(picture)))
        return 0

    def summary(self):
        return "test"


def main():
    camera = subprocess.Popen([sys.executable, "-u", os.path.join(HERE, "camera.py")])
    try:
        wait("camera.py sharing", lambda: os.path.exists(f"{FEEDS}/front.json"))
        assert holding()
        assert device.wait_for_camera() == 0

        # The livestream loop, writing to a file, through everything below.
        view, blur, ended = device.View(1280, 720), Blur(), threading.Event()
        assert view.picture == (1280, 720)
        cards, card = [], device.Card.frame
        device.Card.frame = lambda self: cards.append(ms()) or card(self)
        flv = os.path.join(TMP, "stream.flv")
        stream = threading.Thread(target=device.stream_once, daemon=True,
                                  args=({"ffmpeg_url": flv}, view, blur, 0, ended))  # fmt: skip
        stream.start()
        wait("the stream's first frames", lambda: len(blur.seen) > 5)

        # A recording, as cycle_test.py makes one.
        ts = os.path.join(TMP, "rec.ts")
        rec = subprocess.Popen([sys.executable, os.path.join(HERE, "feed_video.py"), "front-video", ts, "--fps", "15"],
                               stdout=subprocess.PIPE, text=True)  # fmt: skip

        # Stills: full size, exposed after they were asked for, and quick.
        waits = []
        for _ in range(8):
            t = ms()
            image = vision.capture(os.path.join(TMP, "still.jpg"))
            waits.append(ms() - t)
            assert image.shape == (2592, 4608, 3)
            assert drawn_ms(image) >= t - 1, "a still from before it was asked for"
        gray = image[-1, -1]
        assert max(abs(int(c) - 130) for c in gray) <= 2, gray  # Y 128 in video range
        print(f"stills: 8, median {np.median(waits):.0f} ms each")
        time.sleep(4)
        assert not cards, "the stream showed its card while the camera was shared"
        t = [a for a, _ in blur.seen]
        gaps = np.diff(t)
        new = np.diff([b for _, b in blur.seen])
        rate = 1000 * (len(t) - 1) / (t[-1] - t[0])
        print(f"stream: {rate:.1f} fps, no card, longest gaps "
              f"{[(round(gaps[i]), round(t[i] - t[0])) for i in np.argsort(gaps)[-4:]]} (ms, when)")
        assert 4.5 < rate < 5.6 and gaps.max() < 1000 and (new > 0).all()

        rec.send_signal(signal.SIGINT)
        said = rec.communicate(timeout=20)[0]
        assert rec.returncode == 0
        read, seconds = int(said.split()[0]), float(said.split()[3])
        print(f"recording: {read / seconds:.1f} new frames per second")
        assert read / seconds > 11, "the recording repeats frames"
        cap, n = cv2.VideoCapture(ts), 0
        ok, last = cap.read()
        while ok:
            n, last, (ok, image) = n + 1, last, cap.read()
        print(f"recording: {n} frames of {last.shape[1]}x{last.shape[0]}")
        assert n > 60 and last.shape == (1080, 1920, 3)

        # The wrong focus isn't used: the calibration wouldn't hold.
        vision.S.CAMERA_LENS_POSITION = 2.0
        assert vision.shared_camera() is None
        vision.S.CAMERA_LENS_POSITION = 1.2

        # The old way still works: ask, see the camera let go of, and it comes back by itself.
        other = subprocess.Popen(["sleep", "3"])
        with open(os.path.join(TMP, "picam-pause-0"), "w") as f:
            f.write(str(other.pid))
        assert lending.borrower(0, TMP) == other.pid
        wait("the camera let go of", lambda: not holding(), 5)
        wait("the card", lambda: cards, 5)
        other.wait()
        wait("the camera taken back", holding)
        n = len(blur.seen)
        wait("the stream back on the camera", lambda: len(blur.seen) > n + 5)
        assert vision.capture(os.path.join(TMP, "still.jpg")).shape == (2592, 4608, 3)
        print("borrowing the old way: card shown, camera and stream back")

        # The camera process dying: it comes back, and so do the readers.
        pid = subprocess.run(["pgrep", "-f", "[r]picam-vid .*--camera 0 "], capture_output=True, text=True).stdout
        os.kill(int(pid.split()[0]), signal.SIGKILL)
        time.sleep(1)
        wait("a still after a crash", lambda: frameshare.Reader("front").read(timeout=15) is not None, 20)
        print("camera process killed: shared again")
        ended.set()
        stream.join(20)
        assert not stream.is_alive() and os.path.getsize(flv) > 10_000
    finally:
        camera.terminate()
        camera.wait(15)
    assert not holding(), "camera.py left its camera process behind"
    print("PASSED", json.dumps(frameshare.feeds()))


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
        shutil.rmtree(FEEDS, ignore_errors=True)
