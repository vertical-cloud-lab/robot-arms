"""Run measure_gear.py over each hourly video file of session 3 (the long run), with that file's legs.

    # on mpzy, after the run (the videos stay there); writes /tmp/gear3/part<n>/gear.csv
    nice -n 19 ~/piper-venv/bin/python measure_gear_session3.py

The start of each file is when the log says it started recording ("since about"), as for
session 2; the stops are from the log's "VIDEO stopped" lines.

A leg's frame is taken 0.6 s after it ended. If that falls after its file stopped (the file
switch comes right after a leg), the frame is taken 0.1 s before the stop instead: the arm has
let go and risen by the leg's end, and waits there until the next leg. In session 3 that never
came up, but the three drops just before a switch (legs 92, 186 and 280) still got no frame:
each file's last second or so was never written. Every push has one.
"""
import csv, datetime as dt, os, subprocess, sys

WF = os.path.expanduser("~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1")
SESSION = os.path.join(WF, "results/cycles/20261211-023228Z")
MG = os.path.join(WF, "session-20261211/cycles/measure_gear.py")
FILES = [("20261211T023310Z.ts", "02:33:10.250", "03:33:14.741"),
         ("20261211T033315Z.ts", "03:33:15.754", "04:33:33.500"),
         ("20261211T043334Z.ts", "04:33:34.512", "05:33:52.996"),
         ("20261211T053354Z.ts", "05:33:54.009", "05:42:03.960")]
OUT = "/tmp/gear3"
DELAY = 0.6


def t(hms):
    return dt.datetime.fromisoformat(f"2026-12-11T{hms}+00:00")


def end(leg):
    return dt.datetime.fromisoformat(leg["end_utc"].replace("Z", "+00:00"))


with open(os.path.join(SESSION, "cycles.csv"), newline="") as f:
    legs = list(csv.DictReader(f))
fields = list(legs[0])
for i, (name, start, stop) in enumerate(FILES, 1):
    part = os.path.join(OUT, f"part{i}")
    os.makedirs(part, exist_ok=True)
    keep = []
    for leg in legs:
        e = end(leg)
        if not (t(start) <= e < t(stop)):
            continue
        if e + dt.timedelta(seconds=DELAY) > t(stop) - dt.timedelta(seconds=0.1):
            leg = dict(leg, end_utc=(t(stop) - dt.timedelta(seconds=0.1 + DELAY)).isoformat(
                timespec="milliseconds").replace("+00:00", "Z"))
            print(f"file {i}: leg {leg['leg']} ended {e.time()}, frame taken 0.1 s before the stop",
                  flush=True)
        keep.append(leg)
    with open(os.path.join(part, "cycles.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fields)
        w.writeheader()
        w.writerows(keep)
    print(f"file {i}: {name}, legs {keep[0]['leg']}-{keep[-1]['leg']} ({len(keep)})", flush=True)
    with open(os.path.join(part, "measure.log"), "w") as log:
        rc = subprocess.run([sys.executable, MG, part, os.path.join(SESSION, "video", name),
                             "--start", start, "--crops", os.path.join(OUT, "crops")],
                            env=dict(os.environ, PD_W1=WF), stdout=log, stderr=subprocess.STDOUT).returncode
    print(f"file {i}: measure_gear exit {rc} at {dt.datetime.now(dt.timezone.utc).time()}", flush=True)
print("all done", flush=True)
