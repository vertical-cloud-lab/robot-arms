#!/usr/bin/env python3
"""The arm's end of the stop signal: read heartbeats from stdin, write them to a file.

campaign_watch.py on the runner starts this over SSH and writes one JSON line to it every time
it has just read GitHub and found no stop (about every 2 s), or a stop line when it has found
one. Each line is written to --path (default /dev/shm/print_removal_heartbeat.json) atomically
(temp file, then rename), with the time it arrived by THIS machine's clocks (wall and
monotonic), so the motion program (stop_guard.py) can tell how old it is without trusting the
runner's clock.

When stdin closes (the SSH connection dropped, the watcher crashed or the run was cancelled)
or this process is told to stop, it writes a stop with the reason first. If it is killed
outright or the connection hangs without closing, the file just stops changing, and the motion
program halts once the last heartbeat is more than 5 s old. Standard library only.

    python3 hb_receiver.py [--path FILE]
"""
import argparse
import json
import os
import signal
import sys
import time

DEFAULT_PATH = "/dev/shm/print_removal_heartbeat.json"


def write(path, record):
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        json.dump(record, f)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--path", default=DEFAULT_PATH)
    args = ap.parse_args()
    count = [0]
    last = {}

    def stop(reason):
        rec = {"state": "stop", "reason": reason, "seq": last.get("seq"),
               "sent": last.get("sent"), "recv": time.time(), "recv_mono": time.monotonic(),
               "count": count[0], "pid": os.getpid()}
        try:
            write(args.path, rec)
        except OSError:
            pass

    def on_signal(signum, _frame):
        stop(f"heartbeat receiver got signal {signum}")
        sys.exit(0)

    for s in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        signal.signal(s, on_signal)

    # Say we're here (state "start" is not "ok": nothing may move on it).
    write(args.path, {"state": "start", "reason": "receiver started, no heartbeat yet",
                      "recv": time.time(), "recv_mono": time.monotonic(), "count": 0,
                      "pid": os.getpid()})
    print(f"receiver ready, writing {args.path}", flush=True)
    while True:
        line = sys.stdin.readline()  # returns as soon as a line arrives; "" = stdin closed
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            stop(f"unreadable heartbeat line {line[:60]!r}")
            continue
        count[0] += 1
        last = msg
        state = msg.get("state")
        rec = {"state": state if state in ("ok", "stop") else "stop",
               "reason": msg.get("reason") if state in ("ok", "stop")
               else f"unknown state {state!r}",
               "seq": msg.get("seq"), "sent": msg.get("sent"), "recv": time.time(),
               "recv_mono": time.monotonic(), "count": count[0], "pid": os.getpid()}
        write(args.path, rec)
        if msg.get("echo"):  # for measuring the delay: answer on stdout
            print(json.dumps({"seq": msg.get("seq"), "recv": rec["recv"]}), flush=True)
    stop("heartbeat connection closed (stdin ended)")


if __name__ == "__main__":
    main()
