"""Before Monday's runs (#94): are PR #114's clip_settings.py and PR #83's settings.py set for the version being built?

Read-only. It loads the two settings files by path (neither imports anything, so nothing of the arm's code runs) and
compares them with the version's settings: layout/deck-<version>.json's "pr114_clip_settings" when that file sits next
to this one, else the copy in DECK_SETTINGS below, so the script also works on its own. It also checks:
- PR #83's KEEP_OUT_BOXES has the auger holder, in mm, where the holder is (take it out again for PR #83's auger runs);
- J6's window: PR #83's -52..38, or -52..60 for B (and for A or C only if the camera cable check passed).

On mpzy, where PR #114 runs from ~/robot-arms:

    git -C ~/robot-arms fetch origin claude/issue-94-20261201-2147
    git -C ~/robot-arms show origin/claude/issue-94-20261201-2147:bom/station-concept/monday/settings_check.py \
        > /tmp/settings_check.py
    python3 /tmp/settings_check.py --version C --pr114 ~/robot-arms/"PiPER Sandbox Scripts"

--version: C (the turned tab), A (as drawn) or B (as drawn, J6 to +60). OFF lines are errors (exit 1). WARN lines are
the runbook's allowed alternatives, which need a reason: a spot that differs (WALL_EXPECTED, RACK_EXPECTED), since a
spot is only where teaching starts, or a fallback travel height. WALL_BASE_MM and RACK_CAP_MM are errors, not warnings:
they set the heights teach mode's first goto to each place drives the fingers to.

On the branch with the motor step (claude/doser-assembly-monday, stacked on PR #114), one line, DECK in
clip_settings.py, sets all of this through decks.py, so the script checks that line instead: DECK is the version, and
decks.py's numbers for it match the deck's (the spots, heights, tab, travel height, the held press for C, and the
auger holder's box, which decks.py adds in memory: PR #83's settings.py needs no edit). EASE_MM must be PR #114's 1.0
(C no longer uses it) and SLOW_LAST_MM between 5 and 10 (the climb it worked around is fixed there).
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import types

HERE = pathlib.Path(__file__).resolve().parent
DECKS = {"C": "turned-tab", "A": "as-drawn", "B": "j6-to-60"}
# layout/deck-*.json's pr114_clip_settings, copied here so the script works without them (they win when present)
DECK_SETTINGS = {
    "turned-tab": {"WALL_EXPECTED": [163.6, 177.2, -139.0], "WALL_BASE_MM": 4.0, "RACK_EXPECTED": [204.1, 28.4, 169.2],
                   "RACK_CAP_MM": 20.0, "SLOW_LAST_MM": 5.0, "EASE_MM": -22.0, "CLIP_TAB_MM": [16.0, 6.0, 12.0]},
    "as-drawn": {"WALL_EXPECTED": [162.4, 113.3, -120.0], "WALL_BASE_MM": 4.0, "RACK_EXPECTED": [214.0, 37.1, 171.1],
                 "RACK_CAP_MM": 20.0, "SLOW_LAST_MM": 5.0, "TRAVEL_Z_MM": 87.0},
    "j6-to-60": {"WALL_EXPECTED": [172.9, 184.7, -27.0], "WALL_BASE_MM": 4.0, "RACK_EXPECTED": [220.3, 10.0, -27.1],
                 "RACK_CAP_MM": 20.0, "SLOW_LAST_MM": 5.0},
}
SPOTS = ("WALL_EXPECTED", "RACK_EXPECTED")
# PR #114's defaults for what a version leaves unset: going from C back to A has to undo C's
DEFAULTS = {"EASE_MM": 1.0, "CLIP_TAB_MM": [8.0, 6.0, 12.0], "TRAVEL_Z_MM": 88.0}
AUGER_BOX = [255.0, 80.0, -10.0, 410.0, 390.0, 80.0]  # the runbook's guess (step 3), mm; measure it on Monday
WHY_TRAVEL = {  # (the deck's value, a different one in 87..88): why the other one is allowed
    ("A", 87.5): "only if PR #114 says A's let-go is less than 5 mm under 87",
    ("A", 88.0): "only if PR #114 says A's let-go is less than 5 mm under 87; at 88 A has 0.04 deg of J5 to spare",
    ("B", 87.0): "the fallback if a taught spot trips the J5 check",
    ("B", 87.5): "the fallback if a taught spot trips the J5 check",
    ("C", 87.0): "the fallback if a taught spot trips the J5 check",
    ("C", 87.5): "the fallback if a taught spot trips the J5 check",
}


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


def box_problem(b) -> str:
    """Why an auger-holder box can't be right, or '' (x0, y0, z0, x1, y1, z1 in mm, arm frame)."""
    try:
        x0, y0, z0, x1, y1, z1 = (float(v) for v in b)
    except (TypeError, ValueError):
        return "it isn't six numbers"
    if not (x0 < x1 and y0 < y1 and z0 < z1):
        return "each min has to be less than its max (x0, y0, z0, x1, y1, z1)"
    if max(abs(v) for v in (x0, y0, x1, y1)) < 5.0:
        return "it looks like metres: PR #83's boxes are in mm"
    g = AUGER_BOX
    if x1 <= g[0] or x0 >= g[3] or y1 <= g[1] or y0 >= g[4]:
        return "it doesn't overlap where the runbook puts the holder (x 255-410, y 80-390 mm)"
    if z1 < 40.0:
        return "its top is under 40 mm: the holder stands higher than that"
    return ""


def check_deck_line(version: str, clip, decks, src: dict, j6_state: tuple) -> int:
    """The branch with decks.py: DECK = the version, and decks.py's numbers for it match the deck's."""
    bad, warn = [], []
    have = str(getattr(clip, "DECK", "") or "").strip().upper()
    ok = have == version
    print(f"  {'ok  ' if ok else 'OFF '} DECK = {clip.DECK!r}" + ("" if ok else f", want {version!r}"))
    if not ok:
        bad.append("DECK")
    entry = decks.DECKS.get(version, {})
    deck_clip = entry.get("clip", {})
    print(f"decks.py's numbers for {version}:")
    for k, v in src.items():
        if k in ("SLOW_LAST_MM", "EASE_MM"):
            continue  # the old workarounds: see below
        got = deck_clip.get(k, getattr(clip, k, None))
        good = got is not None and same(got, v)
        print(f"  {'ok  ' if good else 'OFF '} {k} = {got!r}" + ("" if good else f", want {v!r}"))
        if not good:
            bad.append(k)
    held = deck_clip.get("PRESS_HELD", getattr(clip, "PRESS_HELD", False))
    want_held = version == "C"
    print(f"  {'ok  ' if bool(held) == want_held else 'OFF '} PRESS_HELD = {held!r}"
          + ("" if bool(held) == want_held else f", want {want_held!r}"))
    if bool(held) != want_held:
        bad.append("PRESS_HELD")
    box = entry.get("keep_out", {}).get("auger holder")
    problem = box_problem(box) if box is not None else "decks.py doesn't add it"
    print(f"  {'OFF ' if problem else 'ok  '} the auger holder's keep-out box = {box!r}"
          + (f": {problem}" if problem else (" (the runbook's guess: measure it)" if same(box, AUGER_BOX) else "")
             + "; added in memory while a deck is chosen, so PR #83's own runs are untouched"))
    if problem:
        bad.append("auger holder")
    print("clip_settings.py, by hand:")
    ease = getattr(clip, "EASE_MM", None)
    ok = ease is not None and same(ease, 1.0)
    print(f"  {'ok  ' if ok else 'OFF '} EASE_MM = {ease!r}" + ("" if ok else ", want 1.0 (C presses while held "
                                                                  "now; A and B ease 0.5 mm a side)"))
    if not ok:
        bad.append("EASE_MM")
    slow = getattr(clip, "SLOW_LAST_MM", None)
    ok = slow is not None and 5.0 - 1e-6 <= float(slow) <= 10.0 + 1e-6
    print(f"  {'ok  ' if ok else 'OFF '} SLOW_LAST_MM = {slow!r}" + ("" if ok else ", want 5 to 10"))
    if not ok:
        bad.append("SLOW_LAST_MM")
    state, why = j6_state
    print("PR #83's settings.py:")
    print(f"  {state} J6_RANGE_DEG" + (f" ({why})" if why else ""))
    if state.strip() == "OFF":
        bad.append("J6_RANGE_DEG")
    elif state == "WARN":
        warn.append("J6_RANGE_DEG")
    if bad:
        print("OFF: " + ", ".join(dict.fromkeys(bad)) + ". Fix these before teaching or running.")
    elif warn:
        print("set, except for the WARN lines (" + ", ".join(warn) + "): each needs the reason it gives")
    else:
        print("everything that changes a run is set")
    return 1 if bad else 0


def j6_check(version: str, arm) -> tuple:
    j6 = tuple(float(v) for v in arm.J6_RANGE_DEG)
    if version == "B":
        state, why = ("ok  ", "") if same(j6, (-52.0, 60.0)) else ("OFF ", "want (-52.0, 60.0), and only if the "
                                                                    "camera cable check passed")
    elif same(j6, (-52.0, 38.0)):
        state, why = "ok  ", ""
    elif same(j6, (-52.0, 60.0)):
        state, why = "WARN", "fine only if the camera cable check passed; else (-52.0, 38.0)"
    else:
        state, why = "OFF ", "want (-52.0, 38.0)"
    return state, f"= {j6!r}" + (f": {why}" if why else "")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True, choices=sorted(DECKS))
    ap.add_argument("--pr114", required=True, help="PR #114's 'PiPER Sandbox Scripts' folder")
    a = ap.parse_args()
    root = pathlib.Path(a.pr114)
    clip = load(root / "Doser Assembly" / "clip_settings.py")
    arm = load(root / "Powder-Doser Workflow 1" / "settings.py")
    deck = DECKS[a.version]
    js = HERE / "layout" / f"deck-{deck}.json"
    src = DECK_SETTINGS[deck]
    if js.exists():
        src = json.loads(js.read_text())["pr114_clip_settings"]
        if src != DECK_SETTINGS[deck]:
            print(f"note: {js.name} differs from this script's own copy; using {js.name}")
    decks_py = root / "Doser Assembly" / "decks.py"
    if hasattr(clip, "DECK") and decks_py.exists():
        print(f"version {a.version} ({deck}; from {js.name if js.exists() else 'the copy in this script'}), the "
              "branch with decks.py: one line, DECK, sets the deck's numbers")
        state, why = j6_check(a.version, arm)
        return check_deck_line(a.version, clip, load(decks_py), src, (state, why))
    want = dict(DEFAULTS)
    want.update(src)
    bad, warn = [], []
    print(f"version {a.version} ({deck}; from {js.name if js.exists() else 'the copy in this script'}), "
          f"PR #114's clip_settings.py:")
    for k, v in want.items():
        have = getattr(clip, k, None)
        ok = have is not None and same(have, v)
        why = ""
        if not ok and k in SPOTS:
            why = "only where teaching starts: fine if you moved the fixture and are teaching it afresh"
        elif not ok and k == "TRAVEL_Z_MM" and have is not None:
            why = WHY_TRAVEL.get((a.version, float(have)), "")
        print(f"  {'ok  ' if ok else 'WARN' if why else 'OFF '} {k} = {have!r}" + ("" if ok else f", want {v!r}")
              + (f" ({why})" if why else ""))
        if not ok:
            (warn if why else bad).append(k)
    print("PR #83's settings.py:")
    j6 = tuple(float(v) for v in arm.J6_RANGE_DEG)
    if a.version == "B":
        state, why = ("ok  ", "") if same(j6, (-52.0, 60.0)) else ("OFF ", "want (-52.0, 60.0), and only if the "
                                                                    "camera cable check passed")
    elif same(j6, (-52.0, 38.0)):
        state, why = "ok  ", ""
    elif same(j6, (-52.0, 60.0)):
        state, why = "WARN", "fine only if the camera cable check passed; else (-52.0, 38.0)"
    else:
        state, why = "OFF ", "want (-52.0, 38.0)"
    print(f"  {state} J6_RANGE_DEG = {j6!r}" + (f" ({why})" if why else ""))
    if state.strip() == "OFF":
        bad.append("J6_RANGE_DEG")
    elif state == "WARN":
        warn.append("J6_RANGE_DEG")
    boxes = {n: b for n, b in arm.KEEP_OUT_BOXES.items() if "auger" in n.lower()}
    if not boxes:
        print("  OFF  KEEP_OUT_BOXES has no auger holder: add the measured one for Monday's runs (runbook, step 3)")
        bad.append("KEEP_OUT_BOXES")
    for n, b in boxes.items():
        problem = box_problem(b)
        print(f"  {'OFF ' if problem else 'ok  '} KEEP_OUT_BOXES[{n!r}] = {tuple(b)}"
              + (f": {problem}" if problem else (" (the runbook's guess: measure it)" if same(b, AUGER_BOX) else "")
                 + "; take it out again for PR #83's auger runs"))
        if problem:
            bad.append("KEEP_OUT_BOXES")
    if bad:
        print("OFF: " + ", ".join(dict.fromkeys(bad)) + ". Fix these before teaching or running.")
    elif warn:
        print("set, except for the WARN lines (" + ", ".join(warn) + "): each needs the reason it gives")
    else:
        print("everything that changes a run is set")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
