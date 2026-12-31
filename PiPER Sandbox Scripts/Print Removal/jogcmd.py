#!/usr/bin/env python3
"""Send jog.py one command and wait for its status (issue 119, the clips, 2026-12-30).

    python3 jogcmd.py "target clip1"        # numbers it one more than the last status's n
    python3 jogcmd.py --timeout 120 "prel 0 0 -5"

Runs where jog.py runs (mpzy, or the runner with --dry-run). Prints the status JSON's main
fields on one line. Exit 0 if the result starts with "done", "target", "gripper", "status",
"released", "parked" or names a clip; 1 if refused; 2 if halted or held; 3 on timeout.
"""
import argparse
import json
import sys
import time

CMD_FILE = "/dev/shm/print_removal_jog"
STATUS_FILE = "/dev/shm/print_removal_jog_status.json"
KEYS = ("n", "t", "result", "tips_centre", "low_tip_over_plate_mm", "pitch_deg",
        "finger_yaw_plate_deg", "joints", "gripper_reading_mm", "gap_mm", "gripper_effort_nm",
        "peak_a", "jump_a", "target", "halted", "tcp", "low_sleeve_over_plate_mm", "held")


def read():
    try:
        return json.load(open(STATUS_FILE))
    except (OSError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd")
    ap.add_argument("--timeout", type=float, default=90.0)
    a = ap.parse_args()
    st = read()
    if st is None:
        print("no status yet: is jog.py running?")
        return 3
    n = int(st["n"]) + 1
    with open(CMD_FILE + ".tmp", "w") as f:
        f.write(f"{n} {a.cmd}\n")
    import os
    os.replace(CMD_FILE + ".tmp", CMD_FILE)
    t0 = time.time()
    while time.time() - t0 < a.timeout:
        st = read()
        if st and int(st.get("n", -1)) == n and st.get("result") != "ready for commands":
            print(json.dumps({k: st.get(k) for k in KEYS if k in st}, default=str))
            r = st["result"]
            if r.startswith("refused"):
                return 1
            if r.startswith(("HALTED", "HELD")):
                return 2
            return 0
        time.sleep(0.1)
    print(f"timeout waiting for #{n}")
    return 3


if __name__ == "__main__":
    sys.exit(main())
