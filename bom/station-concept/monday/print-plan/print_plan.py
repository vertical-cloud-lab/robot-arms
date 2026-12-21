#!/usr/bin/env python3
"""Monday's prints split across the lab's printers (#94): the slices, and the schedules they give.

The runbook (../README.md, "Before Monday: print") puts every part on the A1 mini next to the arm, about 6.3 h of
printing one plate after another. This script slices the jobs that can go elsewhere, in Bambu Studio 02.09.02.62
through bambu_slice.py, and works out how soon tries 1 and 3 can start on each mix of printers:

- h2d-pla-fixtures: the nest, the motor cradle and both clip racks on one H2D plate, PLA Basic on the left nozzle.
- a1m-petg-basic-clips: a clip as drawn and a turned one, as plate-clips, in PETG Basic (the A1 mini's slot 4).
- a1m-petg-basic-clips-3x2: three of each, the spares.
- h2d-petg-basic-clips, h2d-petg-basic-clips-3x2: the same two clip plates on the H2D's left nozzle.
- a1m-pla-clip-rack, h2d-pla-clip-rack: the clip rack as drawn on its own. Try 1 needs it: PR #114's first runs
  start by placing dfa/tooling/clip_rack.stl with a clip in its first place, next to the wall test print.
- a1m-pla-cradle-turned-rack: the cradle and the turned clip's rack, for when the rack as drawn comes on its own.
- h2d-*-right: the H2D jobs on its right nozzle instead, for when only the right one is 0.4 mm.
- a1m-pla-nest, a1m-pla-fixtures: the nest and the fixtures plate on an A1 mini, re-sliced as committed (stock
  0.20 mm Standard) but with the printer's own start G-code (below). For the plans that use only A1 minis.

The clips keep the committed slices' settings (bambu_slice.CLIP: 3 walls, 100 % zig-zag infill); the fixtures keep
Studio's stock 0.20 mm Standard, as fixtures.py and bambu_slice.py slice them. Every job is also sliced a second time
with tree supports allowed anywhere, to ask Studio whether it needs any.

**One change from bambu_slice.py: the printers' own G-code.** Studio's system presets take their start, end,
layer-change and filament-change G-code from template presets listed under "include" (and the H2D's filaments
take their per-nozzle values from one). bambu_slice.preset() merged only "inherits" (until it was fixed the same
way on 21 Dec), so the command line fell back
to fdm_machine_common's generic start G-code: no AMS load (M620/T/M621), the nozzle heated to 205 C for a purge
line drawn from Y20 to Y200, and none of the printer's own homing, wiping and levelling. Every .gcode.3mf that
bambu_slice.py and fixtures.py had written by 21 Dec 2026 starts that way. preset_full() merges the templates in
Studio's order (parent, then includes, then the preset's own keys), and check() reads each new slice's G-code back.

**On the H2D, a lone filament goes on the nozzle asked for.** The command line gives a new plate Studio's "Auto For
Flush" map, which puts a single filament on the right nozzle (the master extruder) whatever the project's
filament_map says. So the H2D jobs are sliced twice: the first pass writes the project, its plate is set to a
manual map (filament 1 on extruder 1, the left nozzle; 2 for the right), and the second pass slices that.
check() confirms the G-code heats and uses only that nozzle, with no prime tower and no tool change.

    python monday/print-plan/print_plan.py               # slice every job here, write print_plan.json
    python monday/print-plan/print_plan.py --only a1m-petg-basic-clips h2d-pla-fixtures
    python monday/print-plan/print_plan.py --plan-only   # only the schedules, from the slices already here
    python monday/print-plan/print_plan.py --swap-min 15 --plan-only
    python monday/print-plan/print_plan.py --check sliced/wall-test-print.gcode.3mf "A1 mini"   # read a file back
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent          # monday/print-plan
SC = HERE.parent.parent                                  # bom/station-concept
sys.path.insert(0, str(SC))
import bambu_slice as bs                                 # noqa: E402

CACHE = pathlib.Path("/tmp/station-concept-cache/print-plan")
FIX = SC / "monday" / "fixtures"
TOOL = SC / "dfa" / "tooling"

PLA = {"A1 mini": "Bambu PLA Basic @BBL A1M", "H2D": "Bambu PLA Basic @BBL H2D"}
PETG_BASIC = {"A1 mini": "Bambu PETG Basic @BBL A1M 0.4 nozzle", "H2D": "Bambu PETG Basic @BBL H2D 0.4 nozzle"}
# The H2D's extruders in Studio: 1 is the left nozzle (printable x 0-325 mm, height 320), 2 the right (x 25-350,
# height 325, the master). Its firmware numbers them the other way round: T1 is the left nozzle, T0 the right.
EXTRUDER = {"left": "1", "right": "2"}
FIRMWARE_T = {"left": 1, "right": 0}
PROJECT_KEYS = {"filament_map_mode", "filament_map"}     # project settings, kept out of the process's
                                                         # different_settings_to_system


def on_nozzle(side: str) -> dict:
    return {"filament_map_mode": "Manual", "filament_map": [EXTRUDER[side]]}


START_MARK = {"A1 mini": ";===== machine: A1 mini", "H2D": ";===== machine: H2D"}

# ----------------------------------------------------------------------------- presets with their templates

_META = {"name", "type", "from", "instantiation", "inherits", "include", "setting_id"}
_PRESET = bs.preset                                      # bambu_slice's own, which builds its index of Studio's presets


def preset_full(name: str) -> dict:
    """bambu_slice.preset(), plus the templates a preset lists under "include", merged as Studio loads its system
    presets: the parent first, then each include, then the preset's own keys."""
    if not bs._INDEX:
        _PRESET(name)
    j = bs._INDEX[name]
    out = preset_full(j["inherits"]) if j.get("inherits") else {}
    for inc in j.get("include", []):
        out.update({k: v for k, v in bs._INDEX[inc].items() if k not in _META})
    out.update({k: v for k, v in j.items() if k != "include"})
    out["inherits"] = ""
    return out


@contextlib.contextmanager
def full_presets(area: int = 0):
    """bambu_slice with preset_full() in place of preset(), and its place_on_bed() centring the part on extruder
    `area`'s printable area (0, its default, is the H2D's left nozzle), for as long as the block runs."""
    old_preset, old_offset = bs.preset, bs.bed_offset

    def bed_offset(stl: pathlib.Path, machine: str) -> np.ndarray:
        import trimesh
        m = trimesh.load(stl)
        cfg = preset_full(machine)
        areas = cfg.get("extruder_printable_area") or [",".join(cfg["printable_area"])]
        pts = np.array([[float(v) for v in p.split("x")] for p in areas[min(area, len(areas) - 1)].split(",")])
        c = (pts.min(0) + pts.max(0)) / 2
        lo, hi = m.bounds
        return np.array([c[0] - (lo[0] + hi[0]) / 2, c[1] - (lo[1] + hi[1]) / 2, -lo[2]])

    bs.preset, bs.bed_offset = preset_full, bed_offset
    try:
        yield
    finally:
        bs.preset, bs.bed_offset = old_preset, old_offset


def plate_on_extruder(src: pathlib.Path, dst: pathlib.Path, extruder: str) -> None:
    """The first pass's project, unsliced, with its plate's filament map set to Manual, filament 1 on `extruder`.
    A plate loaded from a 3mf keeps its own map."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if item.filename.startswith("Metadata/plate_1.gcode") or item.filename == "Metadata/slice_info.config":
                continue
            data = zin.read(item.filename)
            if item.filename == "Metadata/model_settings.config":
                s = data.decode()
                s = re.sub(r'<metadata key="filament_map_mode" value="[^"]*"/>',
                           '<metadata key="filament_map_mode" value="Manual"/>', s)
                s = re.sub(r'<metadata key="filament_maps" value="[^"]*"/>',
                           f'<metadata key="filament_maps" value="{extruder}"/>', s)
                data = s.encode()
            zout.writestr(item, data)


def slice_job(stl: pathlib.Path, printer: str, filament: str, over: dict, out: pathlib.Path) -> pathlib.Path:
    """bambu_slice.slice_part() with the printers' own G-code. With a filament map in `over` (H2D), the part is
    centred on that nozzle's printable area, and the project the first pass writes is sliced again with its plate
    mapped to that nozzle."""
    extruder = over.get("filament_map", ["1"])[0]
    with full_presets(area=int(extruder) - 1):
        bs.slice_part(stl, printer, filament, over, out)
        if not PROJECT_KEYS & set(over):
            return out
        tmp = pathlib.Path(tempfile.mkdtemp(prefix="slice-map-", dir=CACHE))
        plate_on_extruder(out, tmp / "mapped.3mf", extruder)
        P = bs.PRINTERS[printer]
        files = []
        for kind, name in (("machine", P["machine"]), ("process", P["process"]), ("filament0", filament)):
            cfg = bs.preset(name)                       # as slice_part writes them
            if kind == "process":
                cfg.update(bs.BED)
                cfg.update(over)
            if kind == "filament0":
                cfg["filament_colour"] = ["#00AE42"]
            (tmp / f"{kind}.json").write_text(json.dumps(cfg))
            files.append(tmp / f"{kind}.json")
    cmd = [str(bs.studio()), "--debug", "1", "--arrange", "0", "--load-settings", f"{files[0]};{files[1]}",
           "--load-filaments", str(files[2]), "--slice", "0", "--outputdir", str(tmp / "out"),
           "--export-3mf", out.name, str(tmp / "mapped.3mf")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3000, env={**os.environ, "LC_ALL": "C"}, cwd=tmp)
    res = tmp / "out" / out.name
    if r.returncode != 0 or not res.exists():
        raise RuntimeError(f"Bambu Studio failed on the mapped pass ({r.returncode}): {(r.stdout + r.stderr)[-800:]}")
    bs.mark_changes(res, out, sorted(k for k in over if k not in bs.BED and k not in PROJECT_KEYS), 1)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


# ----------------------------------------------------------------------------- plates


def arrange(rows: list[list[tuple[pathlib.Path, float]]], out: pathlib.Path, gap: float = 10.0) -> pathlib.Path:
    """STLs as they lie (each turned about z by its angle, degrees), in rows along x, the rows gap mm apart along
    y, as one STL: one plate, one job. bambu_slice.place_on_bed then centres it on the nozzle's printable area."""
    import trimesh
    parts, y = [], 0.0
    for row in rows:
        x, depth = 0.0, 0.0
        for stl, turn in row:
            m = trimesh.load(stl)
            if turn:
                m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(turn), (0, 0, 1)))
            lo, hi = m.bounds
            m.apply_translation((x - lo[0], y - lo[1], -lo[2]))
            x += hi[0] - lo[0] + gap
            depth = max(depth, hi[1] - lo[1])
            parts.append(m)
        y += depth + gap
    out.parent.mkdir(parents=True, exist_ok=True)
    trimesh.util.concatenate(parts).export(out)
    return out


CLIP_DRAWN = SC / "dfa" / "motor-clip-print.stl"
CLIP_TURNED = FIX / "motor-clip-turned-print.stl"
CLIPS_1x2 = [[(CLIP_DRAWN, 0), (CLIP_TURNED, 0)]]                      # as plate-clips: drawn, then turned
CLIPS_3x2 = [[(CLIP_DRAWN, 0)] * 3, [(CLIP_TURNED, 0)] * 3]            # three of each, a row each
FIXTURES = [[(TOOL / "nest.stl", 0), (FIX / "plate-fixtures-print.stl", 0)]]   # the nest, then fixtures.py's plate:
                                                                                # cradle (turned 90), both racks


def jobs() -> list[dict]:
    out = [
        dict(name="a1m-petg-basic-clips", short="clips", printer="A1 mini", filament=PETG_BASIC["A1 mini"],
             over=dict(bs.CLIP), rows=CLIPS_1x2, parts="a clip as drawn and a turned one",
             why="plate-clips in PETG Basic, the spool loaded in the A1 mini's AMS lite (slot 4)"),
        dict(name="a1m-petg-basic-clips-3x2", short="spare clips", printer="A1 mini",
             filament=PETG_BASIC["A1 mini"], over=dict(bs.CLIP), rows=CLIPS_3x2,
             parts="three clips as drawn and three turned", why="spares, PETG Basic"),
        dict(name="a1m-pla-nest", short="nest", printer="A1 mini", filament=PLA["A1 mini"], over={},
             rows=[[(TOOL / "nest.stl", 0)]], parts="the nest",
             why="sliced/nest.gcode.3mf again, with the A1 mini's own start G-code"),
        dict(name="a1m-pla-fixtures", short="fixtures", printer="A1 mini", filament=PLA["A1 mini"], over={},
             rows=[[(FIX / "plate-fixtures-print.stl", 0)]],
             parts="the motor cradle, the clip rack as drawn and the turned clip's rack",
             why="fixtures/plate-fixtures.gcode.3mf again, with the A1 mini's own start G-code"),
        dict(name="a1m-pla-clip-rack", short="rack", printer="A1 mini", filament=PLA["A1 mini"], over={},
             rows=[[(TOOL / "clip_rack.stl", 0)]], parts="the clip rack as drawn (dfa/tooling/clip_rack.stl)",
             why="try 1 needs it: PR #114's first runs start with this rack, a clip in its first place, and the "
                 "wall test print; also version A's rack. sliced/clip_rack.gcode.3mf again, with the A1 mini's "
                 "own start G-code"),
        dict(name="a1m-pla-cradle-turned-rack", short="cradle+turned rack", printer="A1 mini",
             filament=PLA["A1 mini"], over={}, rows=[[(FIX / "motor-cradle-print.stl", 90),
                                                      (FIX / "clip-rack-turned-print.stl", 0)]],
             parts="the motor cradle and the turned clip's rack",
             why="plate-fixtures without the rack as drawn, for when that rack is printed on its own for try 1"),
    ]
    for side, tag in (("left", ""), ("right", "-right")):
        at = "" if side == "left" else " right"
        out += [
            dict(name=f"h2d-pla-fixtures{tag}", short=f"nest+fixtures@H2D{at}", printer="H2D", filament=PLA["H2D"],
                 over=on_nozzle(side), rows=FIXTURES, side=side,
                 parts="the nest, the motor cradle, the clip rack as drawn and the turned clip's rack",
                 why=f"the nest and fixtures.py's plate-fixtures side by side, stock 0.20 mm Standard, {side} nozzle"),
            dict(name=f"h2d-petg-basic-clips{tag}", short=f"clips@H2D{at}", printer="H2D", filament=PETG_BASIC["H2D"],
                 over={**bs.CLIP, **on_nozzle(side)}, rows=CLIPS_1x2, side=side,
                 parts="a clip as drawn and a turned one", why=f"plate-clips on the H2D's {side} nozzle, PETG Basic"),
            dict(name=f"h2d-petg-basic-clips-3x2{tag}", short=f"spare clips@H2D{at}", printer="H2D",
                 filament=PETG_BASIC["H2D"], over={**bs.CLIP, **on_nozzle(side)}, rows=CLIPS_3x2, side=side,
                 parts="three clips as drawn and three turned", why=f"spares on the H2D's {side} nozzle, PETG Basic"),
            dict(name=f"h2d-pla-clip-rack{tag}", short=f"rack@H2D{at}", printer="H2D", filament=PLA["H2D"],
                 over=on_nozzle(side), rows=[[(TOOL / "clip_rack.stl", 0)]], side=side,
                 parts="the clip rack as drawn (dfa/tooling/clip_rack.stl)",
                 why=f"the rack try 1 needs, on the H2D's {side} nozzle"),
        ]
    return out


# ----------------------------------------------------------------------------- reading a slice back


def check(path: pathlib.Path, printer: str, side: str | None = None) -> dict:
    """What the G-code actually does: whose start G-code it runs, which nozzles it heats and uses, tool changes,
    prime tower, supports."""
    with zipfile.ZipFile(path) as z:
        g = z.read("Metadata/plate_1.gcode").decode()
        info = z.read("Metadata/slice_info.config").decode()
        cfg = json.loads(z.read("Metadata/project_settings.config"))
    lines = g.splitlines()
    s = next(i for i, ln in enumerate(lines) if ln.startswith("; MACHINE_START_GCODE_END"))
    e = next(i for i, ln in enumerate(lines) if ln.startswith("; MACHINE_END_GCODE_START"))
    feats = sorted(set(re.findall(r"^; FEATURE: (.+)$", g, re.M)))
    meta = dict(re.findall(r'<metadata key="([^"]+)" value="([^"]*)"', info))
    nozzles = re.findall(r'<nozzle id="(\d+)" extruder_id="(\d+)" nozzle_diameter="([\d.]+)"', info)
    out = {"own_start_gcode": START_MARK[printer] in g,
           "ams_load_in_start": (any(re.match(r"M620 S\d+A", ln) for ln in lines[:s])
                                 and any(re.match(r"M621 S\d+A", ln) for ln in lines[:s])),
           "tool_changes_in_body": sorted(set(ln.split()[0] for ln in lines[s:e] if re.match(r"^\s*T\d+\b", ln))),
           "features": feats,
           "prime_tower": any("tower" in f.lower() for f in feats),
           "supports_printed": any("upport" in f for f in feats),
           "filament_settings_id": cfg.get("filament_settings_id"),
           "nozzle_temperature": cfg.get("nozzle_temperature"),
           "bed_temperature": cfg.get("textured_plate_temp"),
           "bed_type": cfg.get("curr_bed_type")}
    if printer == "H2D":
        heats = re.findall(r"^\s*M10[49] S(\d+)[^;\n]*?\bT(\d)\b", g, re.M)    # M104/M109 S<temp> ... T<n>
        out.update({
            "filament_map": cfg.get("filament_map"), "filament_map_mode": cfg.get("filament_map_mode"),
            "slice_info_filament_maps": meta.get("filament_maps"),
            "slice_info_nozzles": [{"id": a, "extruder_id": b, "diameter_mm": c} for a, b, c in nozzles],
            "heats_firmware_T": sorted({int(t) for temp, t in heats if int(temp) > 0}),
        })
        out["nozzle_used"] = {v: k for k, v in EXTRUDER.items()}.get(meta.get("filament_maps"), "?")
        side = side or out["nozzle_used"]
        out["one_nozzle_only"] = (side in EXTRUDER and out["nozzle_used"] == side
                                  and all(b == EXTRUDER[side] for _, b, _ in nozzles)
                                  and out["heats_firmware_T"] in ([FIRMWARE_T[side]], [])
                                  and not out["prime_tower"] and not out["tool_changes_in_body"])
    return out


def summary(path: pathlib.Path) -> dict:
    sm = bs.summarize(path)
    return {k: sm[k] for k in ("model_time", "total_time", "prediction_s", "filament_g", "support_g", "layers",
                                "filaments", "nozzle_diameters", "studio_warnings")} | {
        "settings": {k: sm["settings"].get(k) for k in ("print_settings_id", "printer_settings_id",
                                                        "filament_settings_id", "wall_loops",
                                                        "sparse_infill_density", "sparse_infill_pattern",
                                                        "enable_support", "curr_bed_type", "nozzle_temperature")}}


# ----------------------------------------------------------------------------- the schedules

# The jobs this script does not slice: the A1 mini slices in sliced/ (bambu_slice.py), as they are when this runs;
# they may be re-sliced tonight (a chamfer on the wall's top back edge). Their Studio times count fdm_machine_common's
# short start G-code, so each gets the A1 mini's own start sequence added: the extra time the same nest and fixtures
# plate took when re-sliced here with it (a1m-pla-nest against sliced/nest, a1m-pla-fixtures against
# fixtures/plate-fixtures).
COMMITTED = {
    "plate": dict(file="sliced/mounting-plate-dfa.gcode.3mf", printer="A1 mini", material="PLA",
                  parts="the changed plate"),
    "wall": dict(file="sliced/wall-test-print.gcode.3mf", printer="A1 mini", material="PLA",
                 parts="PR #114's wall test print"),
}
SAME_PARTS = {"a1m-pla-nest": "sliced/nest.gcode.3mf", "a1m-pla-fixtures": "monday/fixtures/plate-fixtures.gcode.3mf"}


def start_sequence_s() -> float:
    """The A1 mini's own start sequence's extra time: new slices against the same parts' old ones, where an old one
    still has the generic start G-code (fixtures/plate-fixtures was re-sliced with the fix on 21 Dec)."""
    d = [bs.slice_info(HERE / f"{new}.gcode.3mf")["prediction_s"] - bs.slice_info(SC / old)["prediction_s"]
         for new, old in SAME_PARTS.items() if (HERE / f"{new}.gcode.3mf").exists()
         and not check(SC / old, "A1 mini")["own_start_gcode"]]
    return float(np.mean(d)) if d else 0.0


def job_times() -> dict:
    """Studio's time (s), grams and material of every job a schedule can use, by short name. A committed slice that
    already runs the printer's own start G-code (re-sliced since bambu_slice.preset()'s fix) gets nothing added."""
    t, extra = {}, start_sequence_s()
    for k, c in COMMITTED.items():
        info = bs.slice_info(SC / c["file"])
        add = 0.0 if check(SC / c["file"], c["printer"])["own_start_gcode"] else extra
        t[k] = dict(c, studio_s_as_sliced=info["prediction_s"], start_sequence_s_added=round(add),
                    prediction_s=info["prediction_s"] + add, filament_g=info["weight_g"])
    for j in jobs():
        f = HERE / f"{j['name']}.gcode.3mf"
        if f.exists():
            info = bs.slice_info(f)
            t[j["short"]] = dict(file=str(f.relative_to(SC)), printer=j["printer"],
                                 material="PETG Basic" if "PETG" in j["filament"] else "PLA", parts=j["parts"],
                                 prediction_s=info["prediction_s"], filament_g=info["weight_g"])
    return t


# What each try needs. Try 1: PR #114's wall test print, one clip as drawn and the clip rack as drawn (PR #114's
# "First runs, in order", step 1: "Place the clip rack (PR #95's dfa/tooling/clip_rack.stl) with a clip in its first
# place, and the wall test print"). Try 3 (and 4, 5): the plate, the nest, the cradle, the chosen version's rack and
# its clips. Both racks are asked for, so the version can still be chosen after try 2: A's rack is try 1's.
NEEDS = {"try 1": {"wall", "clips", "rack"},
         "try 3": {"plate", "nest", "cradle", "rack", "turned rack", "clips"},
         "try 1 without the rack": {"wall", "clips"}}                  # if a clip can sit at the rack spot without it
ALIASES = {"nest+fixtures@H2D": {"nest", "cradle", "rack", "turned rack"},
           "fixtures": {"cradle", "rack", "turned rack"}, "cradle+turned rack": {"cradle", "turned rack"},
           "rack@H2D": {"rack"}, "clips@H2D": {"clips"}}

# Each schedule: printer -> its jobs in order. "A1 mini (arm)" is the one by the arm, with PLA Basic in AMS lite
# slots 1 and 3 and PETG Basic in slot 4. The other two printers' filaments and nozzles were not read.
SCHEDULES = {
    "(i) the A1 mini by the arm alone": {
        "A1 mini (arm)": ["wall", "clips", "rack", "plate", "nest", "cradle+turned rack"]},
    "(ii) the A1 mini by the arm + the H2D": {
        "A1 mini (arm)": ["wall", "clips", "plate"],
        "H2D": ["rack@H2D", "nest+fixtures@H2D"]},
    "(ii-b) as (ii), with the clips on the H2D (PETG on its left nozzle too)": {
        "A1 mini (arm)": ["wall", "plate"],
        "H2D": ["clips@H2D", "rack@H2D", "nest+fixtures@H2D"]},
    "(iii) both A1 minis (the H2D busy), PLA only on the second": {
        "A1 mini (arm)": ["clips", "rack", "plate"],
        "second A1 mini": ["wall", "nest", "cradle+turned rack"]},
    "(iv) all three printers": {
        "A1 mini (arm)": ["clips", "plate"],
        "second A1 mini": ["wall"],
        "H2D": ["rack@H2D", "nest+fixtures@H2D"]},
    "(iv-b) all three, the plate started first": {
        "A1 mini (arm)": ["wall", "clips", "rack"],
        "second A1 mini": ["plate"],
        "H2D": ["nest+fixtures@H2D"]},
}


def schedule(times: dict, plan: dict, swap_min: float, start_min: float = 0.0) -> dict:
    """Each printer runs its jobs back to back, with swap_min between them (clearing the plate, the @claude-print
    run and its approval). A job is done start + Studio's time after it starts. A try is ready when every job it
    needs is done."""
    done, rows = {}, []
    for printer, names in plan.items():
        t = start_min
        for k, name in enumerate(names):
            if k:
                t += swap_min
            j = times[name]
            end = t + j["prediction_s"] / 60
            rows.append({"printer": printer, "job": name, "material": j["material"], "start_min": round(t),
                         "end_min": round(end), "studio_min": round(j["prediction_s"] / 60), "file": j["file"]})
            for alias in ALIASES.get(name, {name}):
                done[alias] = min(done.get(alias, 1e9), round(end))
            t = end
    ready = {try_: round(max(done.get(n, float("inf")) for n in need)) for try_, need in NEEDS.items()}
    return {"jobs": rows, "ready_min": ready, "all_done_min": round(max(r["end_min"] for r in rows))}


def hm(minutes: float) -> str:
    return f"{int(minutes // 60)} h {int(round(minutes % 60)):02d} min"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="*", help="slice only these jobs")
    ap.add_argument("--plan-only", action="store_true", help="no slicing: the schedules from the slices here")
    ap.add_argument("--no-probe", action="store_true", help="skip the second slice with supports allowed")
    ap.add_argument("--swap-min", type=float, default=10.0,
                    help="minutes between jobs on one printer: clear the plate, comment, approve, send (10)")
    ap.add_argument("--check", nargs=2, metavar=("GCODE_3MF", "PRINTER"),
                    help='only read a sliced file back, e.g. --check sliced/wall-test-print.gcode.3mf "A1 mini" '
                         "(own_start_gcode and ams_load_in_start should both be true)")
    a = ap.parse_args()
    if a.check:
        f = pathlib.Path(a.check[0])
        print(json.dumps(check(f if f.is_absolute() or f.exists() else SC / f, a.check[1]), indent=1))
        return
    CACHE.mkdir(parents=True, exist_ok=True)
    out_json = HERE / "print_plan.json"
    res = json.loads(out_json.read_text()) if out_json.exists() else {}
    res.setdefault("jobs", {})
    if not a.plan_only:
        import trimesh
        res["bambu_studio"] = bs.studio_version()
        for j in jobs():
            if a.only and j["name"] not in a.only:
                continue
            print("slicing", j["name"], flush=True)
            stl = arrange(j["rows"], CACHE / f"{j['name']}-print.stl")
            out = slice_job(stl, j["printer"], j["filament"], j["over"], HERE / f"{j['name']}.gcode.3mf")
            lo, hi = trimesh.load(stl).bounds
            rec = {"file": str(out.relative_to(SC)), "printer": j["printer"], "nozzle_mm": 0.4,
                   "nozzle": j.get("side", "its only one"), "filament_preset": j["filament"], "parts": j["parts"],
                   "why": j["why"], "overrides": j["over"], "plate_size_mm": [round(float(v), 1) for v in hi - lo],
                   **summary(out), "check": check(out, j["printer"], j.get("side"))}
            if not a.no_probe:
                probe = CACHE / f"{j['name']}-probe.gcode.3mf"
                slice_job(stl, j["printer"], j["filament"], {**j["over"], **bs.SUPPORT_PROBE}, probe)
                p = bs.summarize(probe)
                rec["supports_if_allowed_anywhere"] = {"support_g": p["support_g"], "support_z_mm": p["support_z_mm"]}
            res["jobs"][j["name"]] = rec
            print(json.dumps(rec, indent=1), flush=True)
            out_json.write_text(json.dumps(res, indent=1) + "\n")
    res["jobs"] = {j["name"]: res["jobs"][j["name"]] for j in jobs() if j["name"] in res["jobs"]}
    for j in jobs():                                     # read every slice here back again, as check() reads now
        if j["name"] in res["jobs"]:
            res["jobs"][j["name"]]["check"] = check(HERE / f"{j['name']}.gcode.3mf", j["printer"], j.get("side"))
    times = job_times()
    res["job_times"] = times
    res["swap_min"] = a.swap_min
    res["schedules"] = {name: schedule(times, plan, a.swap_min) for name, plan in SCHEDULES.items()
                        if all(n in times for names in plan.values() for n in names)}
    out_json.write_text(json.dumps(res, indent=1) + "\n")
    for name, s in res["schedules"].items():
        print(f"{name}: try 1 {hm(s['ready_min']['try 1'])}, try 3 {hm(s['ready_min']['try 3'])}, "
              f"all done {hm(s['all_done_min'])}")
        for r in s["jobs"]:
            print(f"   {r['printer']:16s} {r['job']:20s} {r['material']:10s} {hm(r['start_min'])} -> {hm(r['end_min'])}")
    print("wrote", out_json)


if __name__ == "__main__":
    main()
