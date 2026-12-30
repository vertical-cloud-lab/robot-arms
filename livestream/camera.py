"""Own one camera and share its frames, so the stream and local code can use it at the same time.

libcamera gives a camera to one process at a time. Here that process is this one, and it does
nothing but publish frames through shared memory (frameshare.py). Two feeds, from one running
camera:

- ``<SHARED_FEED>``: the sensor's full size (4608 x 2592 on a Camera Module 3), for stills and
  measurements. vision.capture() reads it.
- ``<SHARED_FEED>-video``: a smaller copy the ISP makes of the same frame (1920 wide), for the
  livestream (device.py) and recordings (feed_video.py).

A frame is copied only when somebody has asked for one. The stream runs in its own service, so
YouTube, the network or the stream failing doesn't take the camera away from the arm's code.
Frames are shared as the sensor sees them, whatever CAMERA_ROTATION, CAMERA_HFLIP and CAMERA_VFLIP
say (device.py applies those), so a calibration made with rpicam-still still holds.

Programs that borrow the camera the old way (a PID in /tmp/picam-pause-<index>, then waiting until
no ``rpicam-vid ... --codec yuv420 ... --camera <index>`` runs) still can. The camera belongs to a
child process whose command line matches that pattern; it exits when somebody asks, and is started
again LEND_GRACE_SEC after they have gone.

Settings: the same my_secrets.py (or my_secrets_<name>.py with PICAM_INSTANCE=<name>) as device.py.
Runs with the system Python, for picamera2.
"""
import importlib
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import frameshare  # noqa: E402
from lending import borrower, process_name  # noqa: E402

INSTANCE = os.environ.get("PICAM_INSTANCE", "")
if INSTANCE and not re.fullmatch(r"[A-Za-z0-9_]+", INSTANCE):
    raise SystemExit(f"PICAM_INSTANCE {INSTANCE!r}: use letters, digits and _ only")
S = importlib.import_module(f"my_secrets_{INSTANCE}" if INSTANCE else "my_secrets")
FEED = getattr(S, "SHARED_FEED", None)
MODE = getattr(S, "SHARED_MODE", "4608:2592")
FPS = getattr(S, "SHARED_FPS", 14)
VIDEO_WIDTH = getattr(S, "SHARED_VIDEO_WIDTH", 1920)
LENS_POSITION = getattr(S, "SHARED_LENS_POSITION", None)
SENSOR = getattr(S, "CAMERA_SENSOR", None)
PAUSE_DIR = getattr(S, "PAUSE_DIR", "/tmp")
LEND_GRACE_SEC = getattr(S, "LEND_GRACE_SEC", 5)
STALL_SEC = 10  # no frame for this long: the camera has hung, so start again


def log(msg):
    print(msg, flush=True)


def find_camera():
    """The index of the camera to use (the first, or the one CAMERA_SENSOR names), or None."""
    r = subprocess.run([sys.executable, "-c", "import json; from picamera2 import Picamera2; "
                        "print('CAMERAS', json.dumps(Picamera2.global_camera_info()))"],
                       capture_output=True, text=True, timeout=60)  # fmt: skip
    found = re.search(r"^CAMERAS (.*)$", r.stdout, re.M)
    for c in json.loads(found[1]) if found else []:
        if SENSOR in (None, c["Model"]):
            return c["Num"]
    return None


def split_i420(flat, w, h, stride):
    """The Y, U and V planes in one of picamera2's YUV420 buffers, without the row padding."""
    cs, ch = stride // 2, h // 2
    y = flat[: h * stride].reshape(h, stride)[:, :w]
    u = flat[h * stride : h * stride + ch * cs].reshape(ch, cs)[:, : w // 2]
    v = flat[h * stride + ch * cs : h * stride + 2 * ch * cs].reshape(ch, cs)[:, : w // 2]
    return y, u, v


def exposed_at(meta):
    """When a frame's exposure began, on CLOCK_MONOTONIC (ns). A reader gets only frames exposed
    after it asked, so one still in the pipeline from while the arm was moving is never used."""
    t = meta.get("SensorTimestamp")
    return t - int(meta.get("ExposureTime", 0)) * 1000 if t else None


def own(index):
    """The child: run the camera and publish frames until told to stop."""
    import numpy as np
    from libcamera import ColorSpace, controls
    from picamera2 import MappedArray, Picamera2

    w, h = (int(v) // 2 * 2 for v in MODE.split(":"))
    vw = min(VIDEO_WIDTH, w) // 64 * 64  # a width the ISP needn't pad
    vh = round(vw * h / w / 2) * 2
    cam = Picamera2(index)
    ctl = {"FrameRate": FPS}
    if "AfMode" in cam.camera_controls:
        if LENS_POSITION is None:
            ctl["AfMode"] = controls.AfModeEnum.Continuous
        else:
            ctl.update(AfMode=controls.AfModeEnum.Manual, LensPosition=float(LENS_POSITION))
    cam.configure(cam.create_video_configuration(
        main={"size": (w, h), "format": "YUV420"}, lores={"size": (vw, vh), "format": "YUV420"},
        sensor={"output_size": (w, h)}, controls=ctl, buffer_count=4,
        colour_space=ColorSpace.Smpte170m()))  # what OpenCV's I420 conversion expects
    got = cam.camera_config
    if tuple(got["main"]["size"]) != (w, h) or tuple(got["sensor"]["output_size"]) != (w, h):
        raise SystemExit(f"asked for {w}x{h}, got {got['main']['size']} from sensor mode "
                         f"{got['sensor']['output_size']}")  # fmt: skip
    feeds = [(name, *got[name]["size"], got[name]["stride"], frameshare.Publisher(feed, *got[name]["size"]))
             for name, feed in (("main", FEED), ("lores", f"{FEED}-video"))]  # fmt: skip
    last = [time.monotonic(), 0]

    def on_frame(request):
        try:
            last[0], last[1] = time.monotonic(), last[1] + 1
            t = exposed_at(request.get_metadata())
            for name, fw, fh, stride, pub in feeds:
                if not pub.wanted(t):
                    continue
                with MappedArray(request, name, reshape=False, write=False) as m:
                    planes = split_i420(np.asarray(m.array).reshape(-1), fw, fh, stride)
                    pub.publish_i420(*planes, taken_ns=t)
                    del planes  # no view of the camera's buffer may outlive the mapping
        except Exception as e:  # noqa: BLE001 (one bad frame mustn't stop the camera)
            log(f"frame failed: {e}")

    cam.post_callback = on_frame
    cam.start()
    frameshare.write_info(FEED, {
        "index": index, "sensor": cam.camera_properties.get("Model"), "width": w, "height": h,
        "video": f"{FEED}-video", "video_width": vw, "video_height": vh, "fps": FPS,
        "lens_position": LENS_POSITION})  # fmt: skip
    log(f"Camera {index} shared as '{FEED}' ({w}x{h}) and '{FEED}-video' ({vw}x{vh}) at {FPS} fps, "
        f"focus {'continuous' if LENS_POSITION is None else LENS_POSITION}")

    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    beat = time.monotonic()
    while not stop.wait(0.5):
        if time.monotonic() - last[0] > STALL_SEC:
            log(f"No frame for {STALL_SEC} s; starting the camera again")
            os._exit(1)  # a hung camera may not stop cleanly
        if time.monotonic() - beat >= 600:
            log(f"{last[1] / (time.monotonic() - beat):.1f} fps from the camera; frames shared so far: "
                + ", ".join(f"{f[4].name} {f[4].published}" for f in feeds))
            beat, last[1] = time.monotonic(), 0
    cam.stop()
    cam.close()


def child_cmd(index):
    # The last argument is what programs that borrow the camera look for with pgrep -f, to see
    # whether the camera has been let go of.
    return [sys.executable, "-u", os.path.abspath(__file__), "--own", str(index),
            f"rpicam-vid (shared by camera.py) --codec yuv420 --camera {index} ."]  # fmt: skip


def end(child):
    if child and child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


def supervise():
    """The parent: keep the child running, except while the camera is lent out."""
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    child, index, lent_to, gone_at = None, None, None, 0.0
    delay, retry_at, started = 5, 0.0, 0.0
    try:
        while True:
            now = time.monotonic()
            if index is None:
                index = find_camera()
                if index is None:
                    log(f"No {SENSOR or 'camera'} found; checking again in 60 s")
                    time.sleep(60)
                    continue
            pid = borrower(index, PAUSE_DIR)
            if pid:
                if pid != lent_to:
                    end(child)
                    child = None
                    log(f"Camera lent to PID {pid} ({process_name(pid)})")
                lent_to, gone_at = pid, None
            elif lent_to:
                gone_at = gone_at or now
                if now - gone_at >= LEND_GRACE_SEC:
                    log(f"PID {lent_to} has exited; taking the camera back")
                    lent_to, retry_at = None, 0.0
            elif child is None and now >= retry_at:
                child, started = subprocess.Popen(child_cmd(index)), now
            elif child is not None and child.poll() is not None:
                delay = 5 if now - started > 120 else min(60, delay * 2)
                log(f"The camera process exited ({child.returncode}); starting it again in {delay} s")
                child, retry_at, index = None, now + delay, None  # its number may have changed
            time.sleep(0.1)
    finally:
        end(child)


if __name__ == "__main__":
    if not FEED:
        raise SystemExit("SHARED_FEED isn't set in the settings: this camera isn't shared")
    own(int(sys.argv[2])) if sys.argv[1:2] == ["--own"] else supervise()
