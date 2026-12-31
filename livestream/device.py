"""PiPER cell livestream with inline face blurring.

Pipeline::

    rpicam-vid (raw YUV420) -> this script (OpenCV: face blur, fixed masks,
    timestamp) -> ffmpeg (libx264) -> RTMP -> YouTube

The YouTube broadcast is created and ended through the lab's streaming Lambda
(vertical-cloud-lab/streamingLambda), with the same ``create``/``end`` calls as
the byu-vcl stream cams' ``device.py`` (ac-training-lab ``87a3ccb`` plus local
patches). Unlike those, every frame goes through Python, so faces can be
blurred on the Pi before anything is encoded or leaves it.

Two face detectors check every frame and the union of what they find is
pixelated: deface's CenterFace (the model and decoder from the ``deface``
package, run through OpenCV) and OpenCV's YuNet. ``STRICT_RECTS`` raise the
thresholds only over fixed objects they mistake for faces (the A1 mini's AMS
lite feeders). Nothing unblurred is ever
written to ffmpeg: if a detector cannot load, the script exits before going
live; if processing a frame fails, that frame is dropped.

The camera's picture keeps the shape of its sensor mode, so nothing of the
mode's field of view is cropped, and is turned by ``CAMERA_ROTATION`` for a
camera mounted on its side. If its shape differs from the stream's (a 4:3
mode, or a turned camera, in a 16:9 stream), it is shown whole, with black bars.

Settings come from ``my_secrets.py`` next to this file; see
``my_secrets_example.py``. A Pi with more than one camera runs one stream per
camera: ``picam-stream@<name>.service`` sets ``PICAM_INSTANCE=<name>``, which
reads ``my_secrets_<name>.py`` instead and keeps that stream's broadcast state
and snapshot apart from the others'.

``device.py --preview out.jpg`` saves one frame exactly as it would be sent
(turned, blurred, timestamped) and exits, without calling the Lambda. The
camera must be free, so stop that camera's stream first.

Another program on the Pi can borrow the camera without stopping the stream
(teleop.py does): it writes its PID to ``/tmp/picam-pause-<camera index>``.
Within a frame or so the stream lets go of the camera and sends a "camera in
use" card instead, so the broadcast and its link stay up, and once that process
has exited it takes the camera back. See ``lending.py``.

With ``SHARED_FEED`` set, the camera belongs to ``camera.py`` instead, a service of
its own, and this program reads the frames it shares. Local code can then read the
same camera's full-size frames at the same time, and the stream carries on.

YouTube can end a broadcast while video still reaches it, and nothing on the
Pi's side shows it. So ``ytlive.py`` (next to this file; from
vertical-cloud-lab/digital-alloy-lab, atomizer-viewport-cameras/camhub) reads
the broadcast's public watch page, with no credentials, before going back to a
saved broadcast and every ``LIVE_CHECK_SEC`` while streaming. Two "ended"
answers in a row replace it with a new broadcast; an unclear answer keeps it.
Refused requests for a new broadcast are spaced out (``CREATE_RETRY_SEC``).

YouTube keeps a recording only of broadcasts shorter than 12 hours, so every
``ROLLOVER_HOURS`` the stream moves to a new broadcast, without a reboot. See
``Rollover``.
"""

import argparse
import importlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import requests

import frameshare  # these three are next to this file
import ytlive
from lending import borrower, process_name

HERE = Path(__file__).resolve().parent

INSTANCE = os.environ.get("PICAM_INSTANCE", "")
if INSTANCE and not re.fullmatch(r"[A-Za-z0-9_]+", INSTANCE):
    raise SystemExit(f"PICAM_INSTANCE {INSTANCE!r}: use letters, digits and _ only")
S = importlib.import_module(f"my_secrets_{INSTANCE}" if INSTANCE else "my_secrets")
SUFFIX = f"-{INSTANCE}" if INSTANCE else ""

RESOLUTION_MAP = {
    "144p": (256, 144),
    "240p": (426, 240),
    "360p": (640, 360),
    "480p": (854, 480),
    "720p": (1280, 720),
    "1080p": (1920, 1080),
}

# Required settings.
CAM_NAME = S.CAM_NAME
WORKFLOW_NAME = S.WORKFLOW_NAME
LAMBDA_FUNCTION_URL = S.LAMBDA_FUNCTION_URL
PRIVACY_STATUS = getattr(S, "PRIVACY_STATUS", "private")

# Optional settings.
RESOLUTION = getattr(S, "RESOLUTION", "720p")
FRAME_RATE = getattr(S, "FRAME_RATE", 10)
SENSOR_MODE = getattr(S, "SENSOR_MODE", "2304:1296")
# Which camera, by the sensor name `rpicam-hello --list-cameras` prints
# ("imx708_wide", "imx477", ...). None takes the first. On a Pi with two
# cameras, name it: the index of a camera shifts if the other one is missing.
CAMERA_SENSOR = getattr(S, "CAMERA_SENSOR", None)
CAMERA_VFLIP = getattr(S, "CAMERA_VFLIP", False)
CAMERA_HFLIP = getattr(S, "CAMERA_HFLIP", False)
# Degrees clockwise to turn the picture, for a camera mounted on its side or
# upside down: 0, 90, 180 or 270. Done on the Pi, before face blurring, so
# MASK_RECTS and STRICT_RECTS are fractions of the upright picture.
CAMERA_ROTATION = getattr(S, "CAMERA_ROTATION", 0)
TIMESTAMP_OVERLAY = getattr(S, "TIMESTAMP_OVERLAY", True)
VIDEO_BITRATE = getattr(S, "VIDEO_BITRATE", "1500k")

# Face detectors run on every frame; their boxes are pooled. Each one sees a
# copy of the picture scaled so its longer side is at most its *_WIDTH.
FACE_DETECTORS = tuple(getattr(S, "FACE_DETECTORS", ("centerface", "yunet")))
# deface's CenterFace. deface's own default threshold is 0.2: it is tuned to
# blur anything that might be a face.
CENTERFACE_WIDTH = getattr(S, "CENTERFACE_WIDTH", 640)
CENTERFACE_THRESHOLD = getattr(S, "CENTERFACE_THRESHOLD", 0.2)
# OpenCV YuNet.
FACE_MODEL = getattr(S, "FACE_MODEL", str(HERE / "face_detection_yunet_2023mar.onnx"))
FACE_DETECT_WIDTH = getattr(S, "FACE_DETECT_WIDTH", 960)
FACE_SCORE_THRESHOLD = getattr(S, "FACE_SCORE_THRESHOLD", 0.5)
FACE_BOX_MARGIN = getattr(S, "FACE_BOX_MARGIN", 0.6)
FACE_HOLD_FRAMES = getattr(S, "FACE_HOLD_FRAMES", 8)
# Parts of the view, as (x0, y0, x1, y1) fractions of the frame, where a fixed
# object looks like a face (the A1 mini's AMS lite feeders: a dark housing with
# two orange couplers for eyes score up to about 0.4 with CenterFace and 0.55
# with YuNet). A box centred in one is blurred only if it scores at least
# STRICT_THRESHOLDS for its detector. Everywhere else nothing changes.
STRICT_RECTS = getattr(S, "STRICT_RECTS", [])
STRICT_THRESHOLDS = {"centerface": 0.6, "yunet": 0.7, **getattr(S, "STRICT_THRESHOLDS", {})}
# Rectangles that are always pixelated, as (x0, y0, x1, y1) fractions of the
# frame. Use them for parts of the view that look into the rest of the lab.
MASK_RECTS = getattr(S, "MASK_RECTS", [])
# OpenCV threads. The arm Pi also runs the arm, so leave it cores to spare.
CV_THREADS = getattr(S, "CV_THREADS", 2)
# Every SNAPSHOT_SEC, the last frame sent (already blurred) is saved here, so
# what goes out can be checked over SSH without opening YouTube.
SNAPSHOT_PATH = getattr(S, "SNAPSHOT_PATH", f"/tmp/picam-stream{SUFFIX}-latest.jpg")
SNAPSHOT_SEC = getattr(S, "SNAPSHOT_SEC", 30)
# A restart (stopping the stream to use the camera, a code update, a crash, a
# reboot) goes back to the broadcast that was live, so its link keeps working,
# if a frame went out less than BROADCAST_REUSE_SEC before. The Lambda creates
# broadcasts with enableAutoStop off, so YouTube keeps them live through the
# gap. Older than that, it ends that broadcast and starts a new one as before.
# The file holds the stream key, so only its owner can read it. 0 turns it off.
BROADCAST_STATE = Path(getattr(S, "BROADCAST_STATE", HERE / f"broadcast{SUFFIX}.json"))
BROADCAST_REUSE_SEC = getattr(S, "BROADCAST_REUSE_SEC", 600)
# YouTube can end a broadcast while video still reaches it (on 23 December
# 2026 every live broadcast on the lab's channel ended at 08:22 to 08:53 UTC,
# and the Pis went on sending to them). So its public page is checked before
# going back to it and every LIVE_CHECK_SEC while streaming, and one that has
# ended (two answers LIVE_CONFIRM_SEC apart) is replaced. 0 turns it off.
LIVE_CHECK_SEC = getattr(S, "LIVE_CHECK_SEC", 180)
LIVE_CONFIRM_SEC = getattr(S, "LIVE_CONFIRM_SEC", 30)
# A refused request for a new broadcast, or one that ends within an hour, makes
# the next request wait CREATE_RETRY_SEC, then twice that each time, up to
# CREATE_RETRY_MAX_SEC, so a stream that can't get a broadcast doesn't pile up
# scheduled ones or use up the channel's API quota. Kept in PACER_STATE, so a
# restart doesn't reset it; delete that file to ask again at once.
CREATE_RETRY_SEC = getattr(S, "CREATE_RETRY_SEC", 600)
CREATE_RETRY_MAX_SEC = getattr(S, "CREATE_RETRY_MAX_SEC", 7200)
PACER_STATE = Path(getattr(S, "PACER_STATE", HERE / f"pacer{SUFFIX}.json"))
# A private broadcast's page needs a login, so it can't be checked.
CHECKABLE = bool(LIVE_CHECK_SEC) and PRIVACY_STATUS != "private"
# YouTube saves no recording of a broadcast longer than 12 hours, so after ROLLOVER_HOURS the
# stream moves to a new one (0 turns it off). While the arm is in use (rollover_held()) it waits,
# so nobody watching loses the link, but never past ROLLOVER_LATEST_HOURS.
ROLLOVER_HOURS = getattr(S, "ROLLOVER_HOURS", 8)
ROLLOVER_LATEST_HOURS = getattr(S, "ROLLOVER_LATEST_HOURS", 11)
ROLLOVER_HOLD_FILE = Path(getattr(S, "ROLLOVER_HOLD_FILE", "/tmp/picam-hold-broadcast"))
ROLLOVER_HOLD_SEC = getattr(S, "ROLLOVER_HOLD_SEC", 3600)
# Exists once systemd-timesyncd has set the clock since boot.
CLOCK_SYNCED = Path("/run/systemd/timesync/synchronized")
# Where another program asks to borrow the camera: PAUSE_DIR/picam-pause-<index>.
PAUSE_DIR = Path(getattr(S, "PAUSE_DIR", "/tmp"))
# After the borrower exits, the card stays up this long before the camera is
# taken back, so that a program that borrows it twice in a row (teleop.py lists
# the camera's modes, which needs it free, then streams it) gets it back
# without the stream grabbing it in between.
LEND_GRACE_SEC = getattr(S, "LEND_GRACE_SEC", 5)
# The name camera.py shares this camera under, or None for this program to run the
# camera itself. SHARED_MODE is the sensor mode it runs, so its shape is the picture's.
SHARED_FEED = getattr(S, "SHARED_FEED", None)
if SHARED_FEED:
    SENSOR_MODE = getattr(S, "SHARED_MODE", "4608:2592")


def log(msg):
    print(msg, flush=True)


class Unreachable(RuntimeError):
    """The request never reached the Lambda: nothing was made."""


class Refused(RuntimeError):
    """The Lambda answered with an error, or didn't answer in time."""


def call_lambda(action, privacy_status="private"):
    payload = {
        "action": action,
        "cam_name": CAM_NAME,
        "workflow_name": WORKFLOW_NAME,
        "privacy_status": privacy_status,
    }
    print(f"Sending to Lambda: {payload}", flush=True)
    try:
        response = requests.post(LAMBDA_FUNCTION_URL, json=payload, timeout=(15, 60))
    except requests.exceptions.ConnectionError as e:  # its message holds the URL
        raise Unreachable(f"Lambda request failed: {type(e).__name__}")
    except requests.exceptions.RequestException as e:  # it may have acted
        raise Refused(f"Lambda request failed: {type(e).__name__}")
    print(f"Lambda status code: {response.status_code}", flush=True)
    if not response.ok:
        raise Refused(f"Lambda HTTP {response.status_code}: {response.text[:300]}")
    try:
        result = response.json()
    except ValueError:
        return response.text
    if isinstance(result, dict) and "statusCode" in result and "body" in result:
        return result["body"]
    return result


def save_broadcast(state):
    """Write the broadcast state atomically, readable by its owner only."""
    tmp = BROADCAST_STATE.with_name(BROADCAST_STATE.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(state, f)
    os.replace(tmp, BROADCAST_STATE)


def saved_broadcast(pacer):
    """The broadcast this camera was sending to, if a frame went out to it
    less than BROADCAST_REUSE_SEC ago and the settings still match. One too old
    to go back to is retired here."""
    if not BROADCAST_REUSE_SEC:
        return None
    # After a power cut the clock starts near the old time until NTP sets it,
    # which would make an old broadcast look recent: wait for the sync.
    for _ in range(30):
        if CLOCK_SYNCED.exists():
            break
        time.sleep(1)
    else:
        print("Clock not synchronised; starting a new broadcast", flush=True)
        return None
    try:
        state = json.loads(BROADCAST_STATE.read_text())
        age = time.time() - float(state["last_sent"])
        ok = (state["workflow_name"] == WORKFLOW_NAME
              and state["privacy_status"] == PRIVACY_STATUS
              and str(state["ffmpeg_url"]).startswith("rtmp"))  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if ok and 0 <= age < BROADCAST_REUSE_SEC:
        return state
    retire(state, pacer)
    return None


def retire(state, pacer):
    """A broadcast that won't be sent to again: tell the pacer how long it
    lasted, and keep its file as .ended."""
    pacer.lasted(state.get("created"))
    try:
        os.replace(BROADCAST_STATE, BROADCAST_STATE.with_name(BROADCAST_STATE.name + ".ended"))
    except OSError:
        pass


def create_broadcast(pacer):
    """The broadcast to send to: the saved one, unless YouTube says it has
    ended, or else a new one."""
    state = saved_broadcast(pacer)
    if state:
        age = time.time() - state["last_sent"]
        status, detail = (ytlive.confirmed(state.get("video_id"), LIVE_CONFIRM_SEC, log)
                          if CHECKABLE else ("not checked", "LIVE_CHECK_SEC = 0, or private"))  # fmt: skip
        if status != ytlive.ENDED:
            print(f"Going back to broadcast {state.get('video_id')} (last frame sent "
                  f"{age:.0f} s ago; YouTube: {status}, {detail}), so its link keeps "
                  "working", flush=True)  # fmt: skip
            state["reused"] = True
            return state
        print(f"Not going back to broadcast {state.get('video_id')}: it has ended on "
              f"YouTube ({detail}), though a frame went to it {age:.0f} s ago. "
              "Starting a new one", flush=True)  # fmt: skip
        retire(state, pacer)
    wait = pacer.wait()
    if wait > 0:
        print(f"Waiting {ytlive.span(wait)} before asking for a new broadcast "
              f"({pacer.why()})", flush=True)  # fmt: skip
        time.sleep(wait)
    try:
        call_lambda("end")
    except RuntimeError as e:
        print(f"Could not end previous broadcast; continuing: {e}", flush=True)
    state = request_broadcast(pacer)
    keep_broadcast(state)
    return state


def keep_broadcast(state):
    """Save a broadcast to go back to after a restart, if that's on."""
    if BROADCAST_REUSE_SEC:
        try:
            save_broadcast({k: v for k, v in state.items() if k != "reused"})
        except OSError as e:
            print(f"Could not save the broadcast state: {e}", flush=True)


def request_broadcast(pacer):
    """A new broadcast from the Lambda. It goes live when video reaches it."""
    try:
        body = call_lambda("create", privacy_status=PRIVACY_STATUS)
        result = json.loads(body) if isinstance(body, str) else body
        ffmpeg_url = result["result"]["ffmpeg_url"]
    except Refused:
        pacer.refused()
        raise
    except (KeyError, TypeError, ValueError) as e:
        pacer.refused()
        raise Refused(f"ffmpeg_url not in Lambda response: {type(e).__name__} {e}"[:300])
    pacer.created()
    # Log the watch link but never the stream key.
    info = {k: v for k, v in result["result"].items() if k != "ffmpeg_url"}
    print(f"Broadcast: {info}", flush=True)
    return {"ffmpeg_url": ffmpeg_url, "video_id": info.get("video_id"),
            "workflow_name": WORKFLOW_NAME, "privacy_status": PRIVACY_STATUS,
            "created": time.time(), "last_sent": time.time(), "reused": False}  # fmt: skip


def rollover_held():
    """Why the broadcast shouldn't change now, or None: the arm's CAN interface is up on this Pi,
    or someone touched ROLLOVER_HOLD_FILE within ROLLOVER_HOLD_SEC (for a Pi without the arm)."""
    for flags in Path("/sys/class/net").glob("can*/flags"):
        try:
            if int(flags.read_text(), 16) & 1:  # IFF_UP
                return f"{flags.parent.name} is up"
        except (OSError, ValueError):
            pass
    try:
        if time.time() - ROLLOVER_HOLD_FILE.stat().st_mtime < ROLLOVER_HOLD_SEC:
            return f"{ROLLOVER_HOLD_FILE} was touched"
    except OSError:
        pass
    return None


class Rollover:
    """Moves the stream to a new broadcast before the current one is too long for YouTube to save.

    In a thread, while video still goes to the old broadcast: make the next one, then end the old
    one. The Lambda's "end" ends only broadcasts that are live, and the next one isn't until video
    reaches it, so it is safe. Then .ready is set, and the stream switches: a gap of seconds. If
    no new broadcast can be made, the old one carries on and the pacer decides when to ask again."""

    def __init__(self, state, pacer):
        self.old, self.pacer, self.next = state, pacer, None
        self.ready = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="rollover", daemon=True)

    def start(self):
        if ROLLOVER_HOURS:
            self._thread.start()
        return self

    def stop(self):
        """Stop, once any change under way is done. True if there's a new broadcast to switch to."""
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join()
        return self.ready.is_set()

    def _run(self):
        said = None
        while not self._stop.wait(min(20, ROLLOVER_HOURS * 360)):
            hours = (time.time() - float(self.old.get("created") or 0)) / 3600
            if hours < ROLLOVER_HOURS or self.pacer.wait() > 0:
                continue
            why = rollover_held() if hours < ROLLOVER_LATEST_HOURS else None
            if why:
                if why != said:
                    log(f"Broadcast {self.old.get('video_id')} is {hours:.1f} h old; keeping it for now: {why}")
                said = why
                continue
            log(f"Broadcast {self.old.get('video_id')} is {hours:.1f} h old; making the next one")
            try:
                self.next = request_broadcast(self.pacer)
            except RuntimeError as e:
                log(f"No new broadcast ({e}); keeping the old one")
                self._stop.wait(60)
                continue
            for wait in (5, 15, 0):
                try:
                    call_lambda("end")
                    break
                except RuntimeError as e:
                    log(f"Could not end broadcast {self.old.get('video_id')}: {e}")
                    time.sleep(wait)
            self.ready.set()
            return


class CenterFaceDetector:
    """deface's detector: the CenterFace model and decoder from ``deface``.

    Installed with ``pip install --no-deps deface``: ``deface.centerface``
    needs only numpy and OpenCV, and with ``backend="opencv"`` it never
    imports onnxruntime.
    """

    name = "centerface"

    def __init__(self, width, height):
        try:
            from deface.centerface import CenterFace, default_onnx_path
        except ImportError as e:
            raise SystemExit(f"deface is not installed ({e}); refusing to stream")
        if not Path(default_onnx_path).exists():
            raise SystemExit(f"CenterFace model missing: {default_onnx_path}; refusing to stream")
        self.scale = min(1.0, CENTERFACE_WIDTH / max(width, height))
        self.size = (int(round(width * self.scale)), int(round(height * self.scale)))
        self.net = CenterFace(in_shape=self.size, backend="opencv")
        self.net(np.zeros((self.size[1], self.size[0], 3), np.uint8))  # fail here, not live

    def __call__(self, frame):
        small = frame if self.scale == 1.0 else cv2.resize(
            frame, self.size, interpolation=cv2.INTER_AREA)  # fmt: skip
        # deface feeds the model RGB frames (from imageio); ours are BGR.
        dets, _ = self.net(cv2.cvtColor(small, cv2.COLOR_BGR2RGB),
                           threshold=CENTERFACE_THRESHOLD)  # fmt: skip
        k = 1 / self.scale
        return [(x0 * k, y0 * k, (x1 - x0) * k, (y1 - y0) * k, float(s))
                for x0, y0, x1, y1, s in dets]  # fmt: skip


class YuNetDetector:
    """OpenCV's YuNet (opencv_zoo, face_detection_yunet_2023mar.onnx)."""

    name = "yunet"

    def __init__(self, width, height):
        if not Path(FACE_MODEL).exists():
            raise SystemExit(f"Face model missing: {FACE_MODEL}; refusing to stream")
        self.scale = min(1.0, FACE_DETECT_WIDTH / max(width, height))
        self.size = (int(round(width * self.scale)), int(round(height * self.scale)))
        self.net = cv2.FaceDetectorYN.create(
            FACE_MODEL, "", self.size, FACE_SCORE_THRESHOLD, 0.3, 5000
        )

    def __call__(self, frame):
        small = frame if self.scale == 1.0 else cv2.resize(frame, self.size)
        _, faces = self.net.detect(small)
        if faces is None:
            return []
        return [(*(f[:4] / self.scale).tolist(), float(f[-1])) for f in faces]


DETECTORS = {"centerface": CenterFaceDetector, "yunet": YuNetDetector}


class FaceBlur:
    def __init__(self, width, height):
        if not FACE_DETECTORS or set(FACE_DETECTORS) - set(DETECTORS):
            raise SystemExit(f"FACE_DETECTORS must name some of {sorted(DETECTORS)}, "
                             f"not {FACE_DETECTORS!r}; refusing to stream")  # fmt: skip
        base = {"centerface": CENTERFACE_THRESHOLD, "yunet": FACE_SCORE_THRESHOLD}
        if any(STRICT_THRESHOLDS[k] < v for k, v in base.items()):
            raise SystemExit(f"STRICT_THRESHOLDS {STRICT_THRESHOLDS} is below the base "
                             f"thresholds {base}; refusing to stream")  # fmt: skip
        self.width, self.height = width, height
        self.detectors = [DETECTORS[name](width, height) for name in FACE_DETECTORS]
        self.counts = {d.name: 0 for d in self.detectors}  # boxes found, for the log
        self.held = []  # [(x0, y0, x1, y1, frames_left)]
        self.masks = [self.to_pixels(r) for r in MASK_RECTS]
        self.strict = [self.to_pixels(r) for r in STRICT_RECTS]
        self.skipped = {d.name: [0, 0.0] for d in self.detectors}  # [count, max score]

    def to_pixels(self, rect):
        x0, y0, x1, y1 = rect
        if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
            raise SystemExit(f"Bad rectangle {rect!r}: want (x0, y0, x1, y1) fractions; "
                             "refusing to stream")  # fmt: skip
        w, h = self.width, self.height
        return int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)

    def describe(self):
        base = {"centerface": CENTERFACE_THRESHOLD, "yunet": FACE_SCORE_THRESHOLD}
        out = []
        for d in self.detectors:
            s = f"{d.name} at {d.size[0]}x{d.size[1]} (threshold {base[d.name]}"
            if self.strict:
                s += f", {STRICT_THRESHOLDS[d.name]} in strict rects"
            out.append(s + ")")
        return ", ".join(out) + f", {len(self.strict)} strict rects"

    def summary(self):
        """Boxes found since the last call, for the log; resets the counts."""
        s = ", ".join(f"{k} {v}" for k, v in self.counts.items())
        if self.strict:
            s += "; strict rects skipped " + ", ".join(
                f"{k} {n} (max {m:.2f})" for k, (n, m) in self.skipped.items())
        self.counts = dict.fromkeys(self.counts, 0)
        self.skipped = {k: [0, 0.0] for k in self.skipped}
        return s

    def keep(self, name, box):
        """False for a box centred in a strict rectangle that scores below
        its detector's STRICT_THRESHOLDS."""
        x, y, w, h, score = box
        cx, cy = x + w / 2, y + h / 2
        if score >= STRICT_THRESHOLDS[name] or not any(
            x0 <= cx < x1 and y0 <= cy < y1 for x0, y0, x1, y1 in self.strict
        ):
            return True
        n, m = self.skipped[name]
        self.skipped[name] = [n + 1, max(m, score)]
        return False

    def detect(self, frame):
        boxes = []
        for det in self.detectors:
            found = det(frame)
            if self.strict:
                found = [b for b in found if self.keep(det.name, b)]
            self.counts[det.name] += len(found)
            for x, y, w, h, _ in found:
                mx, my = w * FACE_BOX_MARGIN, h * FACE_BOX_MARGIN
                boxes.append(
                    (
                        max(0, int(x - mx)),
                        max(0, int(y - my * 1.3)),  # extra room for hair
                        min(self.width, int(x + w + mx)),
                        min(self.height, int(y + h + my)),
                    )
                )
        return boxes

    @staticmethod
    def pixelate(frame, x0, y0, x1, y1, block=12):
        roi = frame[y0:y1, x0:x1]
        if roi.size == 0:
            return
        h, w = roi.shape[:2]
        small = cv2.resize(
            roi, (max(1, w // block), max(1, h // block)), interpolation=cv2.INTER_AREA
        )
        frame[y0:y1, x0:x1] = cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)

    def __call__(self, frame):
        new = self.detect(frame)
        # Hold every box for a few frames, so a face the detector misses for a
        # frame or two (motion blur, turning away) stays covered.
        self.held = [(*b, FACE_HOLD_FRAMES) for b in new] + [
            (*b[:4], b[4] - 1) for b in self.held if b[4] > 1
        ]
        for x0, y0, x1, y1, _ in self.held:
            self.pixelate(frame, x0, y0, x1, y1, block=max(6, (x1 - x0) // 5))
        for x0, y0, x1, y1 in self.masks:
            self.pixelate(frame, x0, y0, x1, y1, block=24)
        return len(new)


class LatestFrame(threading.Thread):
    """Reads raw I420 frames from the camera and keeps only the newest."""

    def __init__(self, stream, width, height):
        super().__init__(daemon=True)
        self.stream, self.size = stream, width * height * 3 // 2
        self.width, self.height = width, height
        self.cond = threading.Condition()
        self.frame, self.seq, self.eof = None, 0, False

    def run(self):
        while True:
            buf = self.stream.read(self.size)
            if not buf or len(buf) < self.size:
                break
            with self.cond:
                self.frame, self.seq = buf, self.seq + 1
                self.cond.notify()
        with self.cond:
            self.eof = True
            self.cond.notify()

    def get(self, last_seq, timeout=5.0):
        with self.cond:
            self.cond.wait_for(lambda: self.seq != last_seq or self.eof, timeout)
            if self.eof or self.seq == last_seq:
                return None, last_seq
            yuv = np.frombuffer(self.frame, np.uint8).reshape(
                self.height * 3 // 2, self.width
            )
            return cv2.cvtColor(yuv, cv2.COLOR_YUV2BGR_I420), self.seq


ROTATIONS = {0: None, 90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
             270: cv2.ROTATE_90_COUNTERCLOCKWISE}  # fmt: skip


class View:
    """Where the camera's picture goes in the out_w x out_h frame sent.

    libcamera crops a sensor mode to the shape of the size asked for, so the
    camera is asked for the mode's own shape, which keeps its whole field of
    view. The picture, after CAMERA_ROTATION, is the largest of that shape that
    fits in the frame, and the rest of the frame is black. A mode with the
    stream's own shape (2304:1296 in a 16:9 stream) fills the frame, as before.
    """

    def __init__(self, out_w, out_h):
        turned = CAMERA_ROTATION in (90, 270)
        m = re.match(r"(\d+):(\d+)", str(SENSOR_MODE or ""))
        if m:
            sw, sh = (int(m[2]), int(m[1])) if turned else (int(m[1]), int(m[2]))
            if sw * out_h >= sh * out_w:  # as wide as the frame, or wider
                pic = (out_w, min(out_h, 2 * round(out_w * sh / sw / 2)))
            else:
                pic = (min(out_w, 2 * round(out_h * sw / sh / 2)), out_h)
        else:  # rpicam picks the mode, and libcamera crops it to fill the frame
            pic = (out_w, out_h)
        self.out, self.picture = (out_w, out_h), pic
        # Ask for a width that is a multiple of 64, so that rpicam-vid's raw
        # rows carry no padding and a frame is exactly width x height. The
        # picture is scaled to its size after it is turned.
        w, h = (pic[1], pic[0]) if turned else pic
        cap_w = -(-w // 64) * 64
        self.capture = (cap_w, 2 * round(cap_w * h / w / 2))
        left, top = (out_w - pic[0]) // 2, (out_h - pic[1]) // 2
        self.border = (top, out_h - pic[1] - top, left, out_w - pic[0] - left)

    def turn(self, frame):
        """The camera's frame, turned upright and scaled to the picture size."""
        if ROTATIONS[CAMERA_ROTATION] is not None:
            frame = cv2.rotate(frame, ROTATIONS[CAMERA_ROTATION])
        if frame.shape[1::-1] != self.picture:
            frame = cv2.resize(frame, self.picture, interpolation=cv2.INTER_AREA)
        return frame

    def place(self, picture):
        """The frame to send: the picture, with black bars around it if needed."""
        if not any(self.border):
            return picture
        return cv2.copyMakeBorder(picture, *self.border, cv2.BORDER_CONSTANT, value=(0, 0, 0))


def render(frame, view, blur):
    """A camera frame -> (the frame to send, face boxes found). It raises if
    anything fails, so that a frame that was not blurred is never sent."""
    picture = view.turn(frame)
    faces = blur(picture)
    out = view.place(picture)
    if TIMESTAMP_OVERLAY:
        draw_timestamp(out)
    return out, faces


def wait_for_camera():
    """Block until libcamera lists the camera; return its index, or None for
    rpicam's default when CAMERA_SENSOR is None.

    Called before the Lambda is touched, so a Pi that boots without its camera
    (a loose ribbon, or a reboot the firmware's auto-detect missed) neither ends
    the broadcast that is live nor opens one that never gets video. With a shared
    camera, block until camera.py delivers a frame or has lent the camera out.
    """
    while SHARED_FEED:
        info = frameshare.read_info(SHARED_FEED)
        if info:
            if borrower(info["index"], PAUSE_DIR):
                return info["index"]
            try:
                frameshare.Reader(f"{SHARED_FEED}-video").read_i420(timeout=5)
                print(f"Reading camera {info['index']} ({info['sensor']}) from camera.py's "
                      f"'{SHARED_FEED}-video'", flush=True)  # fmt: skip
                return info["index"]
            except TimeoutError:
                pass
        print("camera.py isn't sharing the camera yet; checking again in 10 s", flush=True)
        time.sleep(10)
    cmd = shutil.which("rpicam-hello") or shutil.which("libcamera-hello")
    if not cmd:
        raise SystemExit("rpicam-hello not found")
    while True:
        try:
            r = subprocess.run([cmd, "--list-cameras"], capture_output=True,
                               text=True, timeout=30)  # fmt: skip
            out = r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            out = ""
        if CAMERA_SENSOR is None:
            if "Available cameras" in out:
                return None
        else:
            # Lines like "1 : imx477 [4056x3040 12-bit RGGB] (/base/...)".
            for index, sensor in re.findall(r"^\s*(\d+) : (\S+) \[", out, re.M):
                if sensor == CAMERA_SENSOR:
                    print(f"Camera {index} is the {sensor}", flush=True)
                    return int(index)
        print(f"No {CAMERA_SENSOR or 'camera'} found; checking again in 60 s", flush=True)
        time.sleep(60)


def camera_cmd(width, height, index=None):
    cmd = shutil.which("rpicam-vid") or shutil.which("libcamera-vid")
    if not cmd:
        raise SystemExit("rpicam-vid not found")
    # Always name the camera (rpicam's default is 0), so that a program waiting
    # to borrow it can tell which rpicam-vid holds it: teleop.py waits while
    # `pgrep -f 'rpicam-vid .*--codec yuv420 .*--camera <index> '` finds one.
    args = [cmd, "--nopreview", "-t", "0", "--flush", "--codec", "yuv420",
            "--width", str(width), "--height", str(height),
            "--framerate", str(FRAME_RATE), "--camera", str(index or 0)]  # fmt: skip
    if SENSOR_MODE:
        args += ["--mode", SENSOR_MODE]
    if CAMERA_VFLIP:
        args.append("--vflip")
    if CAMERA_HFLIP:
        args.append("--hflip")
    return args + ["-o", "-"]


class SharedFeed:
    """The camera's shared video feed (camera.py), with the same calls as CameraFeed. This program
    never holds the camera, so local code reading it doesn't interrupt the stream."""

    def __init__(self):
        self.reader, self.due, self.running = frameshare.Reader(f"{SHARED_FEED}-video"), 0.0, False
        self.worker, self.coming = ThreadPoolExecutor(1), None

    def start(self):
        self.running = True

    def get(self):
        # The next frame is fetched while this one is blurred: one after the other, mpzy's stream
        # fell from 5 to 3.3 fps.
        frame = (self.coming or self.worker.submit(self._read)).result()
        self.coming = self.worker.submit(self._read)
        return frame

    def _read(self):
        # The camera runs faster than the stream: take every FRAME_RATE-th of a second's newest.
        self.due = max(self.due + 1 / FRAME_RATE, time.monotonic() - 1 / FRAME_RATE)
        time.sleep(max(0.0, self.due - time.monotonic()))
        try:
            frame = self.reader.read(timeout=5.0, fresh="next")
        except TimeoutError:
            return None
        flip = {(True, True): -1, (True, False): 0, (False, True): 1}.get((CAMERA_VFLIP, CAMERA_HFLIP))
        return frame if flip is None else cv2.flip(frame, flip)

    def stop(self):
        self.running = False
        self.coming = None  # so that a frame from before a loan isn't sent after it


class CameraFeed:
    """rpicam-vid and the thread reading its frames, so the camera can be let
    go of and taken back while ffmpeg, and so the broadcast, keeps running."""

    def __init__(self, view, index):
        self.cmd, self.size = camera_cmd(*view.capture, index), view.capture
        self.proc = self.reader = None
        self.seq = 0

    @property
    def running(self):
        return self.proc is not None

    def start(self):
        # Buffered stdout, so read(n) returns a whole frame rather than
        # whatever the pipe holds. The camera's own log goes to the journal.
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.PIPE)
        self.reader = LatestFrame(self.proc.stdout, *self.size)
        self.reader.start()
        self.seq = 0

    def get(self):
        frame, self.seq = self.reader.get(self.seq)
        return frame

    def stop(self):
        if self.proc is None:
            return
        if self.proc.poll() is None:
            self.proc.terminate()
        try:
            self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait()
        self.proc = self.reader = None


class Card:
    """What is sent while the camera is lent out: the last frame sent (already
    blurred) blurred beyond recognition and darkened, with a note. Nothing from
    the camera goes into it after the camera was let go of."""

    LINES = [("Camera in use", 1.6),
             ("Another program on this Pi is using the camera (teleoperation, say).", 0.75),
             ("The live picture comes back by itself when it is done.", 0.75)]  # fmt: skip

    def __init__(self, last, size):
        w, h = size
        if last is None:
            self.bg = np.zeros((h, w, 3), np.uint8)
        else:  # a 1/16-size copy, blurred and scaled back up: shapes and colours only
            small = cv2.resize(last, (w // 16, h // 16), interpolation=cv2.INTER_AREA)
            small = cv2.GaussianBlur(small, (0, 0), 2)
            self.bg = (cv2.resize(small, (w, h)) * 0.3).astype(np.uint8)

    def frame(self):
        out = self.bg.copy()
        h, w = out.shape[:2]
        k = h / 720
        y = h // 2 - int(60 * k)
        for text, scale in self.LINES:
            s, thick = scale * k, max(1, round(scale * k * 2))
            (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, s, thick)
            cv2.putText(out, text, ((w - tw) // 2, y + th), cv2.FONT_HERSHEY_SIMPLEX, s,
                        (255, 255, 255), thick, cv2.LINE_AA)  # fmt: skip
            y += th + base + int((24 if scale < 1 else 40) * k)
        if TIMESTAMP_OVERLAY:
            draw_timestamp(out)
        return out


def ffmpeg_cmd(ffmpeg_url, width, height):
    gop = str(FRAME_RATE * 2)
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-stats_period", "60",
        "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100",
        "-thread_queue_size", "64", "-use_wallclock_as_timestamps", "1",
        "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{width}x{height}",
        "-i", "pipe:0",
        "-map", "1:v", "-map", "0:a",
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency",
        "-pix_fmt", "yuv420p", "-r", str(FRAME_RATE), "-fps_mode", "cfr",
        "-g", gop, "-keyint_min", gop, "-sc_threshold", "0",
        "-b:v", VIDEO_BITRATE, "-maxrate", VIDEO_BITRATE, "-bufsize", "3000k",
        "-c:a", "aac", "-b:a", "64k",
        "-f", "flv", ffmpeg_url,
    ]  # fmt: skip


def start_ffmpeg(ffmpeg_url, width, height):
    """Start ffmpeg. It reads the stream key from a pipe, as a one-line preset, so the key
    isn't in the process list or in ffmpeg's error messages, which name the output address."""
    if not ffmpeg_url.startswith("rtmp"):  # a file, in the tests
        return subprocess.Popen(ffmpeg_cmd(ffmpeg_url, width, height), stdin=subprocess.PIPE)
    server, _, key = ffmpeg_url.rpartition("/")
    cmd = ffmpeg_cmd(server, width, height)
    r, w = os.pipe()
    try:
        os.write(w, f"rtmp_playpath={key}\n".encode())
        os.close(w)
        cmd[-3:-3] = ["-fpre", f"/dev/fd/{r}"]
        return subprocess.Popen(cmd, stdin=subprocess.PIPE, pass_fds=(r,))
    finally:
        os.close(r)


def draw_timestamp(frame):
    text = time.strftime("%Y-%m-%d %H:%M:%S %Z")
    scale = frame.shape[0] / 720 * 0.8
    thick = max(1, int(round(scale * 2)))
    (tw, th), base = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, thick)
    x, y = frame.shape[1] - tw - 12, 12 + th
    cv2.rectangle(frame, (x - 6, y - th - 6), (x + tw + 6, y + base + 4), (0, 0, 0), -1)
    cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale,
                (255, 255, 255), thick, cv2.LINE_AA)  # fmt: skip


def stream_once(state, view, blur, index=None, ended=None, rolled=None):
    """Run one camera -> blur -> ffmpeg session until something exits or the
    broadcast has ended (`ended`, a threading.Event) or been replaced (`rolled`,
    another). While another program
    borrows the camera (see borrower()), ffmpeg keeps running on a card, so the
    broadcast stays live."""
    enc = start_ffmpeg(state["ffmpeg_url"], *view.out)
    cam = SharedFeed() if SHARED_FEED else CameraFeed(view, index)
    n, cards, faces, t0, slow = 0, 0, 0, time.monotonic(), 0.0
    last_snap = last_beat = lent_at = 0.0
    sent = card = lent_to = gone_at = None  # last frame sent; card; borrower; when it exited
    try:
        while enc.poll() is None and not any(e and e.is_set() for e in (ended, rolled)):
            pid = borrower(index, PAUSE_DIR)
            if pid and pid != lent_to:
                cam.stop()  # the borrower is waiting for this rpicam-vid to exit
                if lent_to is None:
                    lent_at, card = time.monotonic(), Card(sent, view.out)
                lent_to = pid
                print(f"Camera lent to PID {pid} ({process_name(pid)}); sending a card "
                      "until it exits", flush=True)  # fmt: skip
            if pid:
                gone_at = None
            elif lent_to is not None:
                gone_at = gone_at or time.monotonic()
                if time.monotonic() - gone_at >= LEND_GRACE_SEC:
                    print(f"PID {lent_to} has exited; taking the camera back after "
                          f"{time.monotonic() - lent_at:.0f} s", flush=True)  # fmt: skip
                    lent_to = card = gone_at = None
            if lent_to is not None:
                frame = card.frame()
                cards += 1
                time.sleep(1 / FRAME_RATE)
            else:
                if not cam.running:
                    cam.start()
                frame = cam.get()
                if frame is None:
                    if borrower(index, PAUSE_DIR):
                        continue  # asked for while waiting for a frame
                    print("Camera stopped delivering frames", flush=True)
                    break
                t = time.monotonic()
                try:
                    frame, found = render(frame, view, blur)
                except Exception as e:  # never send a frame that was not blurred
                    print(f"Frame dropped, blur failed: {e}", flush=True)
                    continue
                faces += found
                slow = max(slow, time.monotonic() - t)
                n += 1
            enc.stdin.write(frame.tobytes())
            sent = frame
            if SNAPSHOT_PATH and time.monotonic() - last_snap >= SNAPSHOT_SEC:
                last_snap = time.monotonic()
                cv2.imwrite(SNAPSHOT_PATH + ".tmp.jpg", frame)
                os.replace(SNAPSHOT_PATH + ".tmp.jpg", SNAPSHOT_PATH)
            if BROADCAST_REUSE_SEC and time.monotonic() - last_beat >= 30:
                last_beat = time.monotonic()
                state["last_sent"] = time.time()
                try:
                    save_broadcast({k: v for k, v in state.items() if k != "reused"})
                except OSError as e:
                    print(f"Could not save the broadcast state: {e}", flush=True)
            if time.monotonic() - t0 >= 120:
                dt = time.monotonic() - t0
                lent = cards / FRAME_RATE
                line = (f"{n / max(dt - lent, 1.0):.1f} fps out, {faces} face boxes "
                        f"({blur.summary()}), slowest frame {slow * 1000:.0f} ms")  # fmt: skip
                if cards:
                    line += f"; camera lent out for about {lent:.0f} s of {dt:.0f}"
                print(line, flush=True)
                n, faces, cards, t0, slow = 0, 0, 0, time.monotonic(), 0.0
    except BrokenPipeError:
        print("ffmpeg closed its input", flush=True)
    finally:
        cam.stop()
        if enc.poll() is None:
            enc.terminate()
        try:
            enc.wait(timeout=1)  # it never stops when asked, with its endless silent audio
        except subprocess.TimeoutExpired:
            enc.kill()


def preview(path, view, blur, index=None):
    """Save one frame to path, made exactly as the stream makes the frames it
    sends, and return. Never calls the Lambda. The camera must be free, unless it
    is shared."""
    if SHARED_FEED:
        frame, faces = render(SharedFeed().get(), view, blur)
        cv2.imwrite(path, frame)
        print(f"Saved {path}: {faces} face boxes ({blur.summary()})", flush=True)
        return
    cam = subprocess.Popen(camera_cmd(*view.capture, index), stdout=subprocess.PIPE)
    reader = LatestFrame(cam.stdout, *view.capture)
    reader.start()
    try:
        seq = 0
        for _ in range(3 * FRAME_RATE):  # about 3 s, for exposure and white balance
            frame, seq = reader.get(seq, timeout=15)
            if frame is None:
                raise SystemExit("No frames from the camera; is its stream still running?")
        frame, faces = render(frame, view, blur)
        cv2.imwrite(path, frame)
        print(f"Saved {path}: {faces} face boxes ({blur.summary()})", flush=True)
    finally:
        cam.terminate()
        try:
            cam.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cam.kill()


def main(preview_path=None):
    if RESOLUTION not in RESOLUTION_MAP:
        raise SystemExit(f"Invalid RESOLUTION {RESOLUTION!r}")
    if not isinstance(FRAME_RATE, int) or FRAME_RATE <= 0:
        raise SystemExit(f"Invalid FRAME_RATE {FRAME_RATE!r}")
    if CAMERA_ROTATION not in ROTATIONS:
        raise SystemExit(f"Invalid CAMERA_ROTATION {CAMERA_ROTATION!r}: use 0, 90, 180 or 270")
    view = View(*RESOLUTION_MAP[RESOLUTION])
    cv2.setNumThreads(CV_THREADS)
    blur = FaceBlur(*view.picture)  # load before going live: fail closed
    print(f"{INSTANCE or 'picam-stream'}: {RESOLUTION} {view.out[0]}x{view.out[1]} @ "
          f"{FRAME_RATE} fps, camera {CAMERA_SENSOR or 'default'}, sensor mode "
          f"{SENSOR_MODE or 'auto'} captured at {view.capture[0]}x{view.capture[1]}, "
          f"turned {CAMERA_ROTATION} degrees to a {view.picture[0]}x{view.picture[1]} "
          f"picture, face detection: {blur.describe()}, {len(MASK_RECTS)} fixed masks",
          flush=True)  # fmt: skip

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    index = wait_for_camera()
    if preview_path:
        return preview(preview_path, view, blur, index)
    pacer = ytlive.Pacer(PACER_STATE, CREATE_RETRY_SEC, CREATE_RETRY_MAX_SEC, log=log)
    delay, replacing, state = 30, None, None
    while True:
        try:
            state = state or create_broadcast(pacer)
        except Unreachable as e:  # nothing was made: try again soon
            print(f"Could not reach the Lambda ({e}); trying again in {delay} s", flush=True)
            time.sleep(delay)
            delay = min(300, delay * 2)
            continue
        except Refused as e:  # YouTube may have been asked: the pacer spaces it out
            print(f"No new broadcast ({e}); asking again in "
                  f"{ytlive.span(pacer.wait())}", flush=True)  # fmt: skip
            continue
        delay = 30
        if replacing and not state["reused"]:
            print(f"Replaced broadcast {replacing}, which had ended, with broadcast "
                  f"{state.get('video_id')}", flush=True)  # fmt: skip
        replacing = None
        watch = ytlive.Watch(state.get("video_id"), every=LIVE_CHECK_SEC,
                             first=min(60, LIVE_CHECK_SEC), confirm=LIVE_CONFIRM_SEC,
                             log=log)  # fmt: skip
        if CHECKABLE:
            watch.start()
        roll = Rollover(state, pacer).start()
        quick = 0
        try:
            while True:
                if roll.ready.is_set() or (watch.ended.is_set() and roll.stop()):
                    log(f"Moving from broadcast {state.get('video_id')} to {roll.next.get('video_id')}")
                    break
                if watch.ended.is_set():
                    print(f"Stopped sending to broadcast {state.get('video_id')}, which "
                          "has ended; starting a new one", flush=True)  # fmt: skip
                    replacing = state.get("video_id")
                    retire(state, pacer)
                    break
                print("Starting stream", flush=True)
                t = time.monotonic()
                stream_once(state, view, blur, index, watch.ended, roll.ready)
                if watch.ended.is_set() or roll.ready.is_set():
                    continue
                if state["reused"]:
                    # A broadcast gone back to that keeps failing within a minute
                    # was probably ended (in YouTube Studio, say): forget it and
                    # start a new one.
                    quick = quick + 1 if time.monotonic() - t < 60 else 0
                    if quick >= 3:
                        retire(state, pacer)
                        print("The broadcast gone back to failed 3 times within a "
                              "minute; starting a new one", flush=True)  # fmt: skip
                        break
                    if time.monotonic() - t >= 60:
                        state["reused"] = False  # it works; from now on, as before
                print("Stream ended; retrying in 5 s", flush=True)
                watch.ended.wait(5)
        finally:
            watch.stop()
        old, state = state, roll.next if roll.stop() else None
        if state:
            retire(old, pacer)
            keep_broadcast(state)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PiPER cell livestream with face blurring.")
    ap.add_argument("--preview", metavar="JPG", type=os.path.abspath,
                    help="save one frame as it would be sent and exit, without calling "
                         "the Lambda (stop this camera's stream first)")  # fmt: skip
    args = ap.parse_args()  # before the chdir, so a relative path is the caller's
    os.chdir(HERE)
    main(args.preview)
