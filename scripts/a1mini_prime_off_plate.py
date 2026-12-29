#!/usr/bin/env python3
"""Keep the A1 mini's prime line off the plate, for prints the arm will take off (issue 119).

Before every print, Bambu's A1 mini start G-code primes the nozzle by drawing a line along the
front edge of the plate: X 68 to 113 at Y -2.5, 0.3 mm high, thick for its first 20 mm
("extrude cali test"). With flow dynamics calibration on, it draws a second one at Y -4 first
("draw extrinsic para cali paint"). Both stay stuck to the PEI after the print. They are far too
flat for the gripper, so the plate is never empty after the arm has taken the parts off
(jss265 on #119, 2026-12-29, with a photo).

    patch MACHINE.json            rewrite machine_start_gcode in a flattened machine preset,
                                  before slicing it with the Bambu Studio CLI
    patch PROJECT.3mf             the same in a project's settings, and list machine_start_gcode
                                  in its different_settings_to_system, so Studio keeps it on
                                  opening the project. Run it after the CLI exports the project
    check FILE.gcode.3mf|.gcode   list everything the start and end G-code extrude over the plate,
                                  and any skirt or prime tower. Exit 1 if there is any

What `patch` changes, and nothing else:
- the Y -2.5 line becomes the same 11.87 mm of filament extruded at X -13.5, Y 0, Z 10, the purge
  spot left of the bed that the start G-code already uses, followed by Bambu's own fan, wait and
  "wipe and shake" moves, so the nozzle still reaches the first layer primed and wiped;
- the Y -4 line (flow calibration only) is dropped. The calibration block extrudes 10 mm at the
  purge spot right after it, before it measures anything, so the calibration still runs as before.
Everything else, including the nozzle taps at X 90-99, Y -4 that clean the tip before homing, is
left as Bambu wrote it. Running `patch` twice changes nothing the second time.

Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

MARK = "; robot-arms #119: prime at the purge spot (X -13.5), not along the plate's front edge"

# The flow-calibration line (Y -4): from its first move to the move that drags the nozzle off it.
CALI_LINE = re.compile(r"^[ \t]*G0 X68 Y-4 F30000[^\n]*\n(?:[^\n]*\n){0,10}?[ \t]*G0 Y0 Z0 F20000[^\n]*\n", re.M)
# The prime line (Y -2.5): from its first move to the lift after the drag at X 115.
PRIME_LINE = re.compile(r"^[ \t]*G0 X68 Y-2\.5 F30000[^\n]*\n(?:[^\n]*\n){0,10}?[ \t]*G0 X115 Z0 F20000[^\n]*\n"
                        r"[ \t]*G0 Z5[^\n]*\n", re.M)
OFF_PLATE_PRIME = f"""{MARK}
G1 X-13.5 Y0 Z10 F10000
M109 S{{nozzle_temperature_initial_layer[initial_extruder]}}
G1 E11.87 F{{outer_wall_volumetric_speed/2.4*60}}
M400
M106 P1 S178
M400 S7
G1 X0 F18000
G1 X-13.5 F3000
G1 X0 F18000 ;wipe and shake
G1 X-13.5 F3000
G1 X0 F12000 ;wipe and shake
G1 X-13.5 F3000
M400
M106 P1 S0
"""
PURGE_X_MAX = -10.0   # extrusion with the nozzle left of this is at the purge spot, off the plate
PROJECT = "Metadata/project_settings.config"


def _only_moves(block: str) -> None:
    """Refuse to delete anything but moves and waits, in case Bambu's template changes."""
    for line in block.splitlines():
        code = line.split(";", 1)[0].strip()
        if code and not re.match(r"^(G0|G1|M400)\b", code):
            raise SystemExit(f"unexpected line inside the prime line, not patching: {line.strip()!r}")


def patch_start_gcode(gcode: str) -> tuple[str, list[str]]:
    """Return the start G-code without the on-plate lines, and what was changed."""
    if MARK in gcode:
        return gcode, []
    if "A1 mini" not in gcode.split("\n", 1)[0]:
        raise SystemExit("this isn't the A1 mini's start G-code (its first line doesn't say A1 mini)")
    done = []
    m = PRIME_LINE.search(gcode)
    if not m or len(PRIME_LINE.findall(gcode)) != 1:
        raise SystemExit("can't find the A1 mini's prime line (G0 X68 Y-2.5 ... G0 Z5) exactly once; "
                         "Bambu may have changed the start G-code, so update this script")
    _only_moves(m.group(0))
    gcode = gcode[:m.start()] + OFF_PLATE_PRIME + gcode[m.end():]
    done.append("prime line at Y -2.5 -> 11.87 mm at the purge spot, X -13.5")
    found = CALI_LINE.findall(gcode)
    if len(found) > 1:
        raise SystemExit("found the flow-calibration line more than once; update this script")
    if found:
        _only_moves(found[0])
        gcode = CALI_LINE.sub("", gcode)
        done.append("flow-calibration line at Y -4 dropped")
    return gcode, done


def patch_preset(path: Path) -> list[str]:
    cfg = json.loads(path.read_text())
    cfg["machine_start_gcode"], done = patch_start_gcode(cfg["machine_start_gcode"])
    path.write_text(json.dumps(cfg, indent=2) + "\n")
    return done


def patch_project(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as z:
        entries = [(info, z.read(info.filename)) for info in z.infolist()]
    data = dict((i.filename, d) for i, d in entries)
    project = json.loads(data[PROJECT])
    project["machine_start_gcode"], done = patch_start_gcode(project["machine_start_gcode"])
    # [process, filament..., machine]: Studio keeps only the listed keys when it opens the project
    diff = project.get("different_settings_to_system")
    if not isinstance(diff, list) or not diff:
        raise SystemExit(f"{path}: no different_settings_to_system to mark machine_start_gcode in")
    keys = [k for k in diff[-1].split(";") if k]
    if "machine_start_gcode" not in keys:
        diff[-1] = ";".join(sorted(keys + ["machine_start_gcode"]))
        done.append("machine_start_gcode listed in different_settings_to_system")
    tmp = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
        for info, blob in entries:
            out.writestr(info, (json.dumps(project, indent=4) + "\n").encode() if info.filename == PROJECT else blob)
    tmp.replace(path)
    stale = [n for n in data if n.endswith(".gcode") and plate_extrusions(data[n].decode(errors="replace"))[0]]
    if stale:
        print(f"WARNING: {', '.join(stale)} in {path.name} was sliced before the patch and still has the "
              "line: slice again", file=sys.stderr)
    return done


def plate_extrusions(gcode: str) -> tuple[list[dict], dict[str, int]]:
    """Extrusions over the plate outside the layers (start and end G-code), merged into runs, and
    the number of skirt and prime-tower features in the layers."""
    x = y = z = None
    absolute, section, runs, last = True, "start", [], None
    features = {"Skirt": 0, "Prime tower": 0}
    for n, raw in enumerate(gcode.splitlines(), 1):
        if raw.startswith("; CHANGE_LAYER") and section == "start":
            section = "layers"
        elif raw.startswith("; MACHINE_END_GCODE_START"):
            section = "end"
        elif raw.startswith("; FEATURE: ") and raw[11:].strip() in features:
            features[raw[11:].strip()] += 1
        code = raw.split(";", 1)[0].split()
        if not code:
            continue
        cmd = code[0]
        if cmd in ("G90", "G91"):
            absolute = cmd == "G90"
        elif cmd == "G28":
            x = y = z = None  # homed: unknown until the next explicit move
        elif cmd in ("G0", "G1", "G2", "G3"):
            p = {}
            for w in code[1:]:
                try:
                    p[w[0]] = float(w[1:])
                except (ValueError, IndexError):
                    pass
            def axis(cur, key):
                if key not in p:
                    return cur
                return p[key] if absolute else (None if cur is None else cur + p[key])
            nx, ny, nz = axis(x, "X"), axis(y, "Y"), axis(z, "Z")
            de = p.get("E", 0.0)
            if de > 0 and section != "layers":
                xs = [v for v in (x, nx) if v is not None]
                on_plate = not xs or len(xs) < 2 or max(xs) > PURGE_X_MAX
                if on_plate:
                    if last is not None and last["end_line"] == n - 1 and last["section"] == section:
                        run = last
                    else:
                        run = {"section": section, "line": n, "x": [], "y": [], "z": [], "filament_mm": 0.0}
                        runs.append(run)
                    for v, key in ((x, "x"), (nx, "x"), (y, "y"), (ny, "y"), (nz, "z")):
                        if v is not None:
                            run[key].append(v)
                    run["filament_mm"] += de
                    run["end_line"], last = n, run
            x, y, z = nx, ny, nz
    out = []
    for r in runs:
        rng = lambda v: [round(min(v), 2), round(max(v), 2)] if v else None
        out.append({"section": r["section"], "lines": [r["line"], r["end_line"]], "x": rng(r["x"]),
                    "y": rng(r["y"]), "z": rng(r["z"]), "filament_mm": round(r["filament_mm"], 3)})
    return out, features


def check(path: Path) -> int:
    if path.suffix == ".gcode":
        plates = {path.name: path.read_text(errors="replace")}
    else:
        with zipfile.ZipFile(path) as z:
            plates = {n: z.read(n).decode(errors="replace") for n in z.namelist() if n.endswith(".gcode")}
        if not plates:
            raise SystemExit(f"{path} has no sliced G-code in it: slice it first")
    bad = False
    for name, gcode in sorted(plates.items()):
        runs, features = plate_extrusions(gcode)
        extra = {k: v for k, v in features.items() if v}
        print(json.dumps({"plate": name, "on_plate_outside_layers": runs, "features": extra}, indent=1))
        bad |= bool(runs or extra)
    print("FAIL: this print leaves something on the plate besides the parts" if bad else
          "OK: nothing is extruded on the plate outside the parts' own layers")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("patch", help="patch a flattened machine preset (.json) or a project (.3mf)").add_argument(
        "file", type=Path)
    sub.add_parser("check", help="check a sliced .gcode.3mf or .gcode").add_argument("file", type=Path)
    args = ap.parse_args()
    if args.cmd == "check":
        return check(args.file)
    done = patch_project(args.file) if args.file.suffix == ".3mf" else patch_preset(args.file)
    print(f"{args.file.name}: " + ("; ".join(done) if done else "already patched"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
