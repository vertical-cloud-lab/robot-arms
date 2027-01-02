"""Lending a camera to another program on the Pi: how a program asks, and who has asked.

A program asks by writing its PID to <pause_dir>/picam-pause-<camera index> (``echo $$ >
/tmp/picam-pause-0`` in a shell that then runs the camera, as teleop.py does). Used by device.py
and, when the camera is shared, camera.py.
"""
import os
from pathlib import Path

CLK_TCK = os.sysconf("SC_CLK_TCK")


def borrower(index, pause_dir="/tmp"):
    """The PID of a running program that has asked to borrow camera <index>, or None.

    The request lasts while that process runs, so a crash or a dropped SSH session ends it too,
    and nothing has to clean up. A zombie, or a process started after the file was written (its
    PID was reused), doesn't count.
    """
    path = Path(pause_dir) / f"picam-pause-{index or 0}"
    try:
        written = path.stat().st_mtime
        pid = int(path.read_text().split()[0])
        with open(f"/proc/{pid}/stat") as f:  # "pid (comm) state ppid ... starttime ..."
            state, *rest = f.read().rpartition(")")[2].split()
        with open("/proc/stat") as f:
            btime = next(int(ln.split()[1]) for ln in f if ln.startswith("btime "))
        started = btime + int(rest[18]) / CLK_TCK  # field 22, in clock ticks since boot
    except (OSError, ValueError, IndexError, StopIteration):
        return None
    return pid if state != "Z" and started <= written + 2 else None


def process_name(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\0", b" ").decode(errors="replace").strip()[:80]
    except OSError:
        return "?"
