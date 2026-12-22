"""Re-slice the changed plate's two H2D jobs (bambu_slice.py's mounting-plate-dfa-h2d and -h2d-breakaway) with the
plate's PLA on the H2D's LEFT nozzle, and write them into sliced/ and sliced/slicing.json as bambu_slice.py does.

Studio's command line gives a new plate its "Auto For Flush" filament map, which puts a lone filament on the right
nozzle (the master), whatever the settings say. So this slices twice, as monday/print-plan/print_plan.py does: the
first pass writes the project with the part centred on the left nozzle's printable area, and the second slices that
project again with its plate's map set to Manual: filament 1 (PLA) on extruder 1, the left nozzle, and for the
breakaway job filament 2 (Bambu Support for PLA, the supports' interface) on extruder 2, the right one.
bambu_slice.preset() merges the presets' "include" templates (fixed 21 Dec 2026), so both start with the H2D's own
start G-code. Each file is read back with print_plan.check().

    python monday/iterations/wall-chamfer/slice_h2d.py
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
SC = HERE.parents[2]                                   # bom/station-concept
sys.path.insert(0, str(SC))
sys.path.insert(0, str(SC / "monday" / "print-plan"))
import bambu_slice as bs  # noqa: E402
import print_plan as pp  # noqa: E402

JOBS = {"mounting-plate-dfa-h2d": ["1"], "mounting-plate-dfa-h2d-breakaway": ["1", "2"]}   # filament -> extruder


def remap(src: pathlib.Path, dst: pathlib.Path, maps: list[str]) -> None:
    """The first pass's project, unsliced, with its plate's filament map set to Manual and these extruders."""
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
                           f'<metadata key="filament_maps" value="{" ".join(maps)}"/>', s)
                data = s.encode()
            zout.writestr(item, data)


def slice_mapped(job: dict, maps: list[str], out: pathlib.Path) -> pathlib.Path:
    over = {**job["over"], "filament_map_mode": "Manual", "filament_map": maps}
    P = bs.PRINTERS[job["printer"]]
    materials = job["material"].split("+")
    with pp.full_presets(area=int(maps[0]) - 1):           # centred on the left nozzle's printable area
        bs.slice_part(job["stl"], job["printer"], job["material"], over, out)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="slice-map-"))
    remap(out, tmp / "mapped.3mf", maps)
    colours = ["#00AE42", "#FFFFFF"]
    files = []
    for kind, name in [("machine", P["machine"]), ("process", P["process"])] + [
            (f"filament{k}", P["filament"].get(m, m)) for k, m in enumerate(materials)]:
        cfg = bs.preset(name)
        if kind == "process":
            cfg.update(bs.BED)
            cfg.update(over)
        if kind.startswith("filament"):
            cfg["filament_colour"] = [colours[int(kind[8:])]]
        (tmp / f"{kind}.json").write_text(json.dumps(cfg))
        files.append(tmp / f"{kind}.json")
    cmd = [str(bs.studio()), "--debug", "1", "--arrange", "0", "--load-settings", f"{files[0]};{files[1]}",
           "--load-filaments", ";".join(str(f) for f in files[2:]), "--slice", "0", "--outputdir", str(tmp / "out"),
           "--export-3mf", out.name, str(tmp / "mapped.3mf")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3000, env={**os.environ, "LC_ALL": "C"}, cwd=tmp)
    res = tmp / "out" / out.name
    if r.returncode != 0 or not res.exists():
        raise RuntimeError(f"Bambu Studio failed on the mapped pass ({r.returncode}): {(r.stdout + r.stderr)[-800:]}")
    bs.mark_changes(res, out, sorted(k for k in over if k not in bs.BED and k not in pp.PROJECT_KEYS),
                    len(materials))
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def main() -> None:
    orig = bs.CACHE / "mounting-plate-one-piece.stl"
    jobs = {j["name"]: j for j in bs.jobs(orig) if j["name"] in JOBS}
    results = json.loads((bs.OUT / "slicing.json").read_text())
    logs = pathlib.Path(tempfile.mkdtemp(prefix="slice-logs-"))
    for name, maps in JOBS.items():
        j = jobs[name]
        print("slicing", name, "filament map", maps, flush=True)
        f = slice_mapped(j, maps, bs.OUT / f"{name}.gcode.3mf")
        s = bs.summarize(f)
        with pp.full_presets(area=int(maps[0]) - 1):       # does it need supports at all? one pass is enough
            probe = bs.slice_part(j["stl"], j["printer"], j["material"], {**j["over"], **bs.SUPPORT_PROBE},
                                  logs / f"{name}-probe.gcode.3mf")
        p = bs.summarize(probe)
        s["supports_if_allowed_anywhere"] = {"support_g": p["support_g"], "support_z_mm": p["support_z_mm"]}
        chk = pp.check(f, "H2D", side="left")
        nozzles = {"1": "left", "2": "right"}
        s["nozzles, read back from the slice"] = {
            m: nozzles.get(e, e) for m, e in zip(j["material"].split("+"), chk["slice_info_filament_maps"].split())}
        results["parts"][name] = {"printer": j["printer"], "material": j["material"],
                                  "why": j["why"] + "; the PLA on the left nozzle (two passes, as print_plan.py)",
                                  "overrides": {**j["over"], "filament_map_mode": "Manual", "filament_map": maps},
                                  **s}
        print(json.dumps({k: chk[k] for k in ("own_start_gcode", "ams_load_in_start", "slice_info_filament_maps",
                                             "heats_firmware_T", "tool_changes_in_body", "prime_tower",
                                             "one_nozzle_only")}), flush=True)
        print(json.dumps({k: s[k] for k in ("total_time", "filament_g", "support_g", "support_z_mm",
                                            "nozzles, read back from the slice")}), flush=True)
    (bs.OUT / "slicing.json").write_text(json.dumps(results, indent=1) + "\n")
    print("wrote", bs.OUT / "slicing.json")


if __name__ == "__main__":
    main()
