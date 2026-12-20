"""Before Monday's runs (#94): are PR #114's clip_settings.py and PR #83's settings.py set for the version being built?

Read-only. It loads the two settings files by path (neither imports anything, so nothing of the arm's code runs) and
compares them with the version's deck file, layout/deck-<version>.json ("pr114_clip_settings"). It also checks:
- that PR #83's KEEP_OUT_BOXES has the auger holder (take it out again for PR #83's auger runs);
- for B, that J6 is opened to +60.

    python settings_check.py --version C --pr114 "<PR #114's checkout>/PiPER Sandbox Scripts"

--version: C (the turned tab), A (as drawn) or B (as drawn, J6 to +60). It exits 1 if anything that changes a run is
off. A spot that differs (WALL_EXPECTED, RACK_EXPECTED) is only a warning, since spots are only where teaching starts,
and so is a travel height of 87-88 mm other than the deck's (the runbook's fallbacks, which PR #114's plan checks).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
DECKS = {"C": "turned-tab", "A": "as-drawn", "B": "j6-to-60"}
SPOTS = ("WALL_EXPECTED", "RACK_EXPECTED")
TRAVEL_OK = (87.0, 88.0)  # the runbook's travel heights: 87 for A, and 88 for B and C, or 87 if a spot trips J5
# PR #114's defaults for what a version leaves unset: going from C back to A has to undo C's
DEFAULTS = {"EASE_MM": 1.0, "CLIP_TAB_MM": [8.0, 6.0, 12.0], "TRAVEL_Z_MM": 88.0}
AUGER_BOX = [255.0, 80.0, -10.0, 410.0, 390.0, 80.0]  # the runbook's guess (step 3); measure it on Monday


def load(path: pathlib.Path):
    """The file as it is now: compiled from its source, never from __pycache__, which can lag an edit made within
    the same second that leaves the file the same size."""
    mod = types.ModuleType(path.stem + "_checked")
    exec(compile(path.read_text(), str(path), "exec"), mod.__dict__)
    return mod


def same(a, b) -> bool:
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return abs(float(a) - float(b)) < 1e-6


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, choices=sorted(DECKS))
    ap.add_argument("--pr114", required=True, help="PR #114's 'PiPER Sandbox Scripts' folder")
    a = ap.parse_args()
    root = pathlib.Path(a.pr114)
    clip = load(root / "Doser Assembly" / "clip_settings.py")
    arm = load(root / "Powder-Doser Workflow 1" / "settings.py")
    want = dict(DEFAULTS)
    want.update(json.loads((HERE / "layout" / f"deck-{DECKS[a.version]}.json").read_text())["pr114_clip_settings"])
    bad, warn = [], []
    print(f"version {a.version} ({DECKS[a.version]}), PR #114's clip_settings.py:")
    for k, v in want.items():
        have = getattr(clip, k, None)
        ok = have is not None and same(have, v)
        soft = k in SPOTS or (k == "TRAVEL_Z_MM" and have is not None and TRAVEL_OK[0] <= have <= TRAVEL_OK[1])
        print(f"  {'ok  ' if ok else 'WARN' if soft else 'OFF '} {k} = {have!r}" + ("" if ok else f", want {v!r}")
              + ("" if ok or not soft else " (only where teaching starts)" if k in SPOTS else
                 " (a fallback in the runbook; PR #114's plan checks it)"))
        if not ok:
            (warn if soft else bad).append(k)
    j6 = (-52.0, 60.0) if a.version == "B" else (-52.0, 38.0)
    ok = same(arm.J6_RANGE_DEG, j6)
    print("PR #83's settings.py:")
    print(f"  {'ok  ' if ok else 'OFF '} J6_RANGE_DEG = {arm.J6_RANGE_DEG!r}" + ("" if ok else f", want {j6!r}"
          + (" (only if the camera cable check passed)" if a.version == "B" else "")))
    if not ok:
        bad.append("J6_RANGE_DEG")
    boxes = {n: b for n, b in arm.KEEP_OUT_BOXES.items() if "auger" in n.lower()}
    if not boxes:
        print("  OFF  KEEP_OUT_BOXES has no auger holder: add the measured one for Monday's runs (runbook, step 3)")
        bad.append("KEEP_OUT_BOXES")
    for n, b in boxes.items():
        guess = same(b, AUGER_BOX)
        print(f"  ok   KEEP_OUT_BOXES[{n!r}] = {tuple(b)}" + (" (the runbook's guess: measure it)" if guess else "")
              + "; take it out again for PR #83's auger runs")
    print(("OFF: " + ", ".join(bad) + ". Fix these before teaching or running.") if bad else
          "everything that changes a run is set" + (f" ({', '.join(warn)}: see the WARN lines)" if warn else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
