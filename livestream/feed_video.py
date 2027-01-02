"""Record a shared camera feed to a file (H.264 in MPEG-TS), leaving the livestream running.

    python3 feed_video.py front-video out.ts [--fps 14] [--crf 24]

Stops on Ctrl+C (SIGINT) or SIGTERM and finishes the file. Exits 1 if the camera stops for 10 s.
"""
import argparse
import os
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from frameshare import Reader  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("feed")
    ap.add_argument("out")
    ap.add_argument("--fps", type=int, default=14)
    ap.add_argument("--crf", type=int, default=24)
    a = ap.parse_args()
    stop = []
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.append(1))
    cam = Reader(a.feed)
    frame = cam.read_i420(timeout=5)
    # Its own session, so that Ctrl+C reaches only this script, which then ends ffmpeg cleanly.
    enc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-use_wallclock_as_timestamps", "1",
         "-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", f"{cam.width}x{cam.height}", "-i", "pipe:0",
         "-r", str(a.fps), "-fps_mode", "cfr", "-c:v", "libx264", "-preset", "ultrafast",
         "-tune", "zerolatency", "-crf", str(a.crf), "-g", str(2 * a.fps),
         "-colorspace", "smpte170m", "-color_range", "tv", "-flush_packets", "1", "-f", "mpegts", a.out],
        stdin=subprocess.PIPE, start_new_session=True)  # fmt: skip
    n, t0, code, due = 0, time.monotonic(), 0, time.monotonic()
    try:
        while not stop and enc.poll() is None:
            enc.stdin.write(frame.tobytes())
            n += 1
            due = max(due + 1 / a.fps, time.monotonic() - 1 / a.fps)
            time.sleep(max(0.0, due - time.monotonic() - 0.5 / a.fps))
            frame = cam.read_i420(timeout=10, fresh="next")
    except TimeoutError as e:
        print(f"recording stopped: {e}", flush=True)
        code = 1
    except BrokenPipeError:
        code = 1
    try:
        enc.stdin.close()
    except BrokenPipeError:
        pass
    code = enc.wait() or code
    print(f"{n} frames in {time.monotonic() - t0:.1f} s to {a.out}", flush=True)
    return code


if __name__ == "__main__":
    sys.exit(main())
