#!/usr/bin/env python3
"""Slice the station's printed parts in Bambu Studio, and read back what it would print (#94).

Every number in sliced/ comes from Bambu Studio itself (the Linux AppImage of the GUI, run through
its own command line, which slices with the same engine and presets as the GUI). The script:

1. finds Bambu Studio (BAMBU_STUDIO_DIR, default /tmp/bambu-x/squashfs-root; see --install),
2. flattens the system presets it needs (machine, process, filament) out of Studio's own
   resources/profiles/BBL, since the command line ignores a preset's `inherits`,
3. slices each part twice: with the settings it should be printed with, and with tree supports on
   (threshold 30 degrees, anywhere), to ask Studio whether the part needs supports at all,
4. reads the G-code back: time, grams, grams of support, and the extruded volume of each feature
   (outer wall, sparse infill, support, ...), and draws the toolpaths with supports in orange.

The doser plate is sliced with powder-doser's own settings for it (mounting_plate_one_piece_print.json:
A1 mini, PLA Basic, 3 walls, 25 % grid infill, tree supports from the bed), and the unchanged plate
is re-sliced the same way first, as a check against the lab's own G-code.

    python bambu_slice.py --install        # download and unpack Bambu Studio (about 190 MB) once
    python bambu_slice.py                  # writes sliced/
    python bambu_slice.py --only motor-clip nest     # just these, kept with the others in slicing.json
    python bambu_slice.py --figure         # redraws sliced/plate_supports.png
    python bambu_slice.py --mass           # the plates' mass, centre of mass and inertia as printed, for
                                           # animate_station.py, from the slices already in sliced/
"""

from __future__ import annotations

import argparse
import glob
import json
import math
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import zipfile

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "sliced"
STUDIO_TAG = "v02.09.02.62"
STUDIO_ASSET = "BambuStudio_ubu24-v02.09.02.62-20261124164959.AppImage"
STUDIO_DIR = pathlib.Path(os.environ.get("BAMBU_STUDIO_DIR", "/tmp/bambu-x/squashfs-root"))
FIL_AREA = math.pi * 0.875 ** 2          # 1.75 mm filament, mm2

PRINTERS = {
    "A1 mini": dict(machine="Bambu Lab A1 mini 0.4 nozzle", process="0.20mm Standard @BBL A1M",
                    filament={"PLA": "Bambu PLA Basic @BBL A1M", "PETG": "Bambu PETG HF @BBL A1M"}),
    "H2D": dict(machine="Bambu Lab H2D 0.4 nozzle", process="0.20mm Standard @BBL H2D",
                filament={"PLA": "Bambu PLA Basic @BBL H2D", "PETG": "Bambu PETG HF @BBL H2D 0.4 nozzle"}),
}
BED = {"curr_bed_type": "Textured PEI Plate"}
# powder-doser's settings for the one-piece plate, from its mounting_plate_one_piece_print.json
DOSER_PLATE = {"wall_loops": "3", "sparse_infill_density": "25%", "skeleton_infill_density": "25%",
               "skin_infill_density": "25%", "enable_support": "1", "support_type": "tree(auto)",
               "support_on_build_plate_only": "1", "support_threshold_angle": "30"}
SUPPORT_PROBE = {"enable_support": "1", "support_type": "tree(auto)", "support_on_build_plate_only": "0",
                 "support_threshold_angle": "30"}
SUPPORT_FEATURES = ("Support", "Support interface", "Support transition")

DOSER_SHA = "4093ceda392b2cdfbc1027f39af57b07fbee4aa6"
ORIG_STL_URL = (f"https://raw.githubusercontent.com/vertical-cloud-lab/powder-doser/{DOSER_SHA}/"
                "docs/new-dosers/print-files/mounting-plate-one-piece.stl")


# ----------------------------------------------------------------------------- Bambu Studio


def install(dest: pathlib.Path = STUDIO_DIR.parent) -> None:
    """Download the AppImage from bambulab/BambuStudio's release and unpack it (no FUSE needed).
    Ubuntu also needs: libwebkit2gtk-4.1-0 libjavascriptcoregtk-4.1-0 libgstreamer-plugins-base1.0-0
    libwayland-server0."""
    dl = pathlib.Path(tempfile.mkdtemp(prefix="bambu-dl-"))
    subprocess.run(["gh", "release", "download", STUDIO_TAG, "-R", "bambulab/BambuStudio", "-p", STUDIO_ASSET,
                    "-D", str(dl)], check=True)
    app = dl / STUDIO_ASSET
    app.chmod(0o755)
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(app), "--appimage-extract"], cwd=dest, check=True, stdout=subprocess.DEVNULL)
    print("unpacked to", dest / "squashfs-root")


def studio() -> pathlib.Path:
    app = STUDIO_DIR / "AppRun"
    if not app.exists():
        raise SystemExit(f"Bambu Studio not found at {app}: run `python bambu_slice.py --install`, "
                         "or set BAMBU_STUDIO_DIR to an unpacked AppImage")
    return app


def studio_version() -> str:
    out = subprocess.run([str(studio()), "--help"], capture_output=True, text=True, timeout=120,
                         cwd=tempfile.gettempdir()).stdout                 # Studio writes result.json in its cwd
    m = re.search(r"BambuStudio-([\d.]+)", out)
    return m.group(1) if m else "?"


_INDEX: dict[str, dict] = {}


_META = {"name", "type", "from", "instantiation", "inherits", "include", "setting_id"}


def preset(name: str) -> dict:
    """A system preset with everything it inherits merged in, as Studio loads its system presets: the
    parent first, then each template the preset lists under "include", then the preset's own keys.
    The templates hold the printer's own start, end, layer-change and filament-change G-code (the
    A1 mini's AMS-lite load, homing, wipe and levelling). Without them the command line falls back to
    fdm_machine_common's generic start G-code: no filament load, the nozzle heated to 205 C and a purge
    line out to Y200. Every slice written before 21 Dec 2026 started that way (found by
    monday/print-plan/print_plan.py, whose --check reads a slice's start G-code back)."""
    if not _INDEX:
        for f in glob.glob(str(STUDIO_DIR / "resources/profiles/BBL/*/*.json")):
            try:
                j = json.load(open(f))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if isinstance(j, dict) and "name" in j:
                _INDEX[j["name"]] = j
    j = _INDEX[name]
    out = preset(j["inherits"]) if j.get("inherits") else {}
    for inc in j.get("include", []):
        out.update({k: v for k, v in _INDEX[inc].items() if k not in _META})
    out.update({k: v for k, v in j.items() if k != "include"})
    out["inherits"] = ""
    return out


def place_on_bed(stl: pathlib.Path, out: pathlib.Path, machine: str) -> None:
    """The STL as it lies, moved to the middle of the first nozzle's printable area, on the bed. Studio's
    own arrange keeps a skirt's width clear all round, which a 156 mm plate on the A1 mini's 180 mm bed
    doesn't have, though the plate itself fits."""
    import trimesh
    m = trimesh.load(stl)
    m.apply_translation(bed_offset(stl, machine))
    m.export(out)


def bed_offset(stl: pathlib.Path, machine: str) -> np.ndarray:
    """How far place_on_bed moves the STL: the G-code's frame is the STL's frame plus this (mm)."""
    import trimesh
    m = trimesh.load(stl)
    cfg = preset(machine)
    area = (cfg.get("extruder_printable_area") or [",".join(cfg["printable_area"])])[0]
    pts = np.array([[float(v) for v in p.split("x")] for p in area.split(",")])
    c = (pts.min(0) + pts.max(0)) / 2
    lo, hi = m.bounds
    return np.array([c[0] - (lo[0] + hi[0]) / 2, c[1] - (lo[1] + hi[1]) / 2, -lo[2]])


def slice_part(stl: pathlib.Path, printer: str, material: str, overrides: dict, out3mf: pathlib.Path,
               log: pathlib.Path | None = None) -> pathlib.Path:
    """Slice one STL as it lies (Studio centres it on the plate), and write a sliced .gcode.3mf."""
    P = PRINTERS[printer]
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="slice-"))
    files = []
    materials = material.split("+")          # "PLA+Support for PLA": the second is the support interface
    presets = [("machine", P["machine"]), ("process", P["process"])]
    presets += [(f"filament{k}", P["filament"].get(mat, mat)) for k, mat in enumerate(materials)]
    colours = ["#00AE42", "#FFFFFF", "#F4EE2A", "#0086D6"]
    for kind, name in presets:
        cfg = preset(name)
        if kind == "process":
            cfg.update(BED)
            cfg.update({k: v for k, v in overrides.items()})
        if kind.startswith("filament"):
            cfg["filament_colour"] = [colours[int(kind[8:])]]
        path = tmp / f"{kind}.json"
        path.write_text(json.dumps(cfg))
        files.append(path)
    place_on_bed(stl, tmp / stl.name, P["machine"])
    cmd = [str(studio()), "--debug", "1", "--arrange", "0", "--load-settings", f"{files[0]};{files[1]}",
           "--load-filaments", ";".join(str(f) for f in files[2:]), "--slice", "0", "--outputdir",
           str(tmp / "out"), "--export-3mf", out3mf.name, str(tmp / stl.name)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3000, env={**os.environ, "LC_ALL": "C"}, cwd=tmp)
    if log:
        log.write_text(r.stdout + r.stderr)
    res = tmp / "out" / out3mf.name
    if r.returncode != 0 or not res.exists():
        raise RuntimeError(f"Bambu Studio failed on {stl.name} ({r.returncode}): {(r.stdout + r.stderr)[-800:]}")
    out3mf.parent.mkdir(parents=True, exist_ok=True)
    mark_changes(res, out3mf, sorted(k for k in overrides if k not in BED), len(materials))
    shutil.rmtree(tmp, ignore_errors=True)
    return out3mf


def mark_changes(src: pathlib.Path, dst: pathlib.Path, process_keys: list[str], n_filaments: int) -> None:
    """List the process settings changed from the stock preset in the project's different_settings_to_system,
    as Studio does when it saves a project. Without it the GUI opens a CLI-sliced project with the stock
    preset of the same name and drops the changes (powder-doser's print-files README, 22 Oct 2026). Only
    Metadata/project_settings.config changes; the G-code is untouched."""
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "Metadata/project_settings.config":
                cfg = json.loads(data)
                cfg["different_settings_to_system"] = [";".join(process_keys)] + [""] * n_filaments + [""]
                data = json.dumps(cfg, indent=4).encode()
            zout.writestr(item, data)


# ----------------------------------------------------------------------------- G-code


def gcode_of(path: pathlib.Path) -> str:
    with zipfile.ZipFile(path) as z:
        return z.read("Metadata/plate_1.gcode").decode()


def slice_info(path: pathlib.Path) -> dict:
    with zipfile.ZipFile(path) as z:
        xml = z.read("Metadata/slice_info.config").decode()
    meta = dict(re.findall(r'<metadata key="([^"]+)" value="([^"]*)"', xml))
    warn = re.findall(r'<warning msg="([^"]+)" level="(\d)"', xml)
    fil = [dict(re.findall(r'(\w+)="([^"]*)"', f)) for f in re.findall(r"<filament ([^>]*)/>", xml)]
    return {"prediction_s": float(meta.get("prediction", "nan")), "weight_g": float(meta.get("weight", "nan")),
            "filaments": [{"type": f.get("type"), "used_g": float(f.get("used_g", "nan")),
                           "nozzle_diameter": f.get("nozzle_diameter")} for f in fil],
            "nozzle_diameters": meta.get("nozzle_diameters"),
            "support_used": meta.get("support_used") == "true", "warnings": sorted({w for w, _ in warn})}


def parse_gcode(text: str, arc_step: float = 0.3) -> dict:
    """Every extruding move, as segments per layer: x0, y0, x1, y1, bead area (mm2), feature index, and the
    bead's height (the layer's, or the nozzle's for Studio's thick bridges, which hang below the layer).
    A layer's own height is its distance from the one below. Handles Bambu's relative extrusion (M83)
    and its arcs (G2/G3 with I, J)."""
    feats: list[str] = []
    fid = {}
    layers, cur = [], None
    x = y = z = 0.0
    feat = "Custom"
    rel_e = True
    lh = 0.2
    for line in text.splitlines():
        if line.startswith(";"):
            if line.startswith("; FEATURE: "):
                feat = line[11:].strip()
            elif line.startswith("; Z_HEIGHT: "):
                z = float(line[12:])
                cur = {"z": z, "h": z - (layers[-1]["z"] if layers else 0.0), "segs": []}
                layers.append(cur)
            elif line.startswith("; LAYER_HEIGHT: "):
                lh = float(line[16:])
            continue
        if line.startswith("M83"):
            rel_e = True
            continue
        if line.startswith("M82"):
            rel_e = False
            continue
        code = line.split(";", 1)[0].split()
        if not code or code[0] not in ("G0", "G1", "G2", "G3"):
            continue
        args = {}
        for w in code[1:]:
            try:
                args[w[0]] = float(w[1:])
            except ValueError:
                pass
        nx, ny = args.get("X", x), args.get("Y", y)
        e = args.get("E", 0.0)
        if not rel_e:
            raise RuntimeError("absolute extrusion not handled")
        if e > 0 and cur is not None and feat not in ("Custom", "Prime tower", "Wipe tower"):
            if feat not in fid:
                fid[feat] = len(feats)
                feats.append(feat)
            if code[0] in ("G2", "G3"):
                cx, cy = x + args.get("I", 0.0), y + args.get("J", 0.0)
                a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                r = math.hypot(x - cx, y - cy)
                if code[0] == "G3" and a1 <= a0:
                    a1 += 2 * math.pi
                if code[0] == "G2" and a1 >= a0:
                    a1 -= 2 * math.pi
                n = max(2, int(abs(a1 - a0) * r / arc_step) + 1)
                aa = np.linspace(a0, a1, n + 1)
                px, py = cx + r * np.cos(aa), cy + r * np.sin(aa)
                L = abs(a1 - a0) * r
                area = e * FIL_AREA / L / 1.0 if L > 1e-6 else 0.0
                for k in range(n):
                    cur["segs"].append((px[k], py[k], px[k + 1], py[k + 1], area, fid[feat], lh))
            else:
                L = math.hypot(nx - x, ny - y)
                if L > 1e-6:
                    cur["segs"].append((x, y, nx, ny, e * FIL_AREA / L, fid[feat], lh))
        x, y = nx, ny
    for la in layers:
        la["segs"] = np.array(la["segs"], dtype=float).reshape(-1, 7)
    return {"features": feats, "layers": [la for la in layers if len(la["segs"])]}


def volumes(g: dict) -> dict:
    """Extruded volume (mm3) of each feature type."""
    v = np.zeros(len(g["features"]))
    for la in g["layers"]:
        s = la["segs"]
        L = np.hypot(s[:, 2] - s[:, 0], s[:, 3] - s[:, 1])
        np.add.at(v, s[:, 5].astype(int), L * s[:, 4])
    return {f: round(float(v[i]), 1) for i, f in enumerate(g["features"])}


# the parts the station simulates as free bodies, by the slice that gives their mass: the plate as each
# design prints it (animate_station.py reads these from slicing.json)
MASS_JOBS = ("mounting-plate-original", "mounting-plate-dfa")


def mass_properties(path: pathlib.Path, stl: pathlib.Path, machine: str) -> dict:
    """The part as printed, with its supports off: mass (g), centre of mass (mm) and inertia about the
    centre of mass (kg m2, the tensor's ixx iyy izz ixy ixz iyz, as MuJoCo's fullinertia takes them),
    summed over the G-code's beads, each a rod as long as its move. The frame is the STL's, which is the
    simulation's body frame: the part is sliced as it lies, only moved (bed_offset). The density is the
    one that gives Studio's own weight for everything it extrudes."""
    import trimesh
    g = parse_gcode(gcode_of(path))
    rho = slice_info(path)["weight_g"] / sum(volumes(g).values())          # g/mm3
    keep = [i for i, f in enumerate(g["features"]) if "upport" not in f]
    P, m, D = [], [], []
    for la in g["layers"]:
        s = la["segs"][np.isin(la["segs"][:, 5].astype(int), keep)]
        d = s[:, 2:4] - s[:, 0:2]
        P.append(np.c_[(s[:, 0:2] + s[:, 2:4]) / 2, la["z"] - s[:, 6] / 2])
        m.append(np.hypot(d[:, 0], d[:, 1]) * s[:, 4] * rho)
        D.append(np.c_[d, np.zeros(len(s))])
    P, m, D = np.vstack(P), np.concatenate(m), np.vstack(D)
    M = m.sum()
    c = (m[:, None] * P).sum(0) / M
    r = P - c
    I = np.eye(3) * (m * (r ** 2).sum(1)).sum() - np.einsum("i,ij,ik->jk", m, r, r)
    L2 = (D ** 2).sum(1)
    u = D / np.sqrt(np.maximum(L2, 1e-12))[:, None]
    rod = m * L2 / 12                                                    # a rod about its own middle
    I += np.eye(3) * rod.sum() - np.einsum("i,ij,ik->jk", rod, u, u)
    I *= 1e-9                                                            # g mm2 -> kg m2
    solid = trimesh.load(stl)
    return {"mass_g": round(float(M), 2), "com_mm": [round(float(v), 2) for v in c - bed_offset(stl, machine)],
            "inertia_kg_m2": [float(f"{v:.4g}") for v in (I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[0, 2], I[1, 2])],
            "solid_com_mm": [round(float(v), 2) for v in solid.center_mass],
            "solid_mass_g": round(float(solid.volume * rho), 1)}


def header(text: str) -> dict:
    h = {}
    for k, pat in (("model_time", r"; model printing time: ([^;]+);"), ("total_time", r"total estimated time: (.+)"),
                   ("filament_g", r"; total filament weight \[g\] : ([\d.]+)"),
                   ("filament_mm", r"; total filament length \[mm\] : ([\d.]+)"),
                   ("layers", r"; total layer number: (\d+)"), ("density", r"; filament_density: ([\d.]+)")):
        m = re.search(pat, text)
        if m:
            h[k] = m.group(1).strip()
    for k in ("wall_loops", "sparse_infill_density", "sparse_infill_pattern", "layer_height", "enable_support",
              "support_type", "support_on_build_plate_only", "filament_settings_id", "print_settings_id",
              "printer_settings_id", "curr_bed_type", "nozzle_temperature", "filament_map", "top_shell_layers",
              "bottom_shell_layers", "wall_generator"):
        m = re.search(rf"^; {k} = (.*)$", text, re.M)
        if m:
            h[k] = m.group(1).strip().strip('"')
    return h


def summarize(path: pathlib.Path) -> dict:
    text = gcode_of(path)
    g = parse_gcode(text)
    vol = volumes(g)
    h = header(text)
    dens = float(h.get("density", "1.26").split(",")[0])
    sup = sum(v for f, v in vol.items() if f in SUPPORT_FEATURES)
    total = sum(vol.values())
    info = slice_info(path)
    sup_ids = [i for i, f in enumerate(g["features"]) if f in SUPPORT_FEATURES]
    zs = [la["z"] for la in g["layers"] if np.isin(la["segs"][:, 5], sup_ids).any()]
    return {"file": path.name, "model_time": h.get("model_time"), "total_time": h.get("total_time"),
            "prediction_s": info["prediction_s"], "filament_g": info["weight_g"],
            "filaments": info["filaments"], "nozzle_diameters": info["nozzle_diameters"],
            "support_g": round(sup * dens / 1000, 2), "support_share": round(sup / total, 4) if total else 0,
            "support_z_mm": [round(min(zs), 2), round(max(zs), 2)] if zs else None,
            "layers": int(h.get("layers", 0)), "volume_by_feature_mm3": vol,
            "studio_warnings": info["warnings"],
            "settings": {k: h[k] for k in h if k not in ("model_time", "total_time", "filament_g", "filament_mm",
                                                         "layers", "density")}}


# ----------------------------------------------------------------------------- jobs

CACHE = pathlib.Path(os.environ.get("STATION_CACHE", "/tmp/station-concept-cache"))
# the motor clips: PETG HF, solid. The legs and cap are walls anyway, so 100 % only fills the tab and tongue
CLIP = {"wall_loops": "3", "sparse_infill_density": "100%", "skeleton_infill_density": "100%",
        "skin_infill_density": "100%", "sparse_infill_pattern": "zig-zag"}


def side_by_side(stls: list[pathlib.Path], out: pathlib.Path, gap: float = 10.0) -> pathlib.Path:
    """Print STLs as they lie, in a row along x with gap mm between them, as one STL: one plate, one job."""
    import trimesh
    parts, x = [], 0.0
    for stl in stls:
        m = trimesh.load(stl)
        lo, hi = m.bounds
        m.apply_translation((x - lo[0], -lo[1], -lo[2]))
        x += hi[0] - lo[0] + gap
        parts.append(m)
    out.parent.mkdir(parents=True, exist_ok=True)
    trimesh.util.concatenate(parts).export(out)
    return out


def jobs(orig_stl: pathlib.Path) -> list[dict]:
    d = HERE / "dfa"
    t = d / "tooling"
    return [
        dict(name="mounting-plate-original", stl=orig_stl, printer="A1 mini", material="PLA", over=DOSER_PLATE,
             why="powder-doser's plate as it is, re-sliced with the lab's own settings as a check"),
        dict(name="mounting-plate-dfa", stl=d / "mounting-plate-dfa.stl", printer="A1 mini", material="PLA",
             over=DOSER_PLATE, why="the changed plate, with the same settings as the lab's plate"),
        dict(name="mounting-plate-dfa-h2d", stl=d / "mounting-plate-dfa.stl", printer="H2D", material="PLA",
             over=DOSER_PLATE, why="the changed plate on the H2D, PLA only, as a baseline for the breakaway one"),
        dict(name="mounting-plate-dfa-h2d-breakaway", stl=d / "mounting-plate-dfa.stl", printer="H2D",
             material="PLA+Bambu Support For PLA @BBL H2D",
             over={**DOSER_PLATE, "support_interface_filament": "2", "support_filament": "0",
                   "support_top_z_distance": "0", "support_bottom_z_distance": "0",
                   "wipe_tower_x": ["255"], "wipe_tower_y": ["40"]},
             why="the changed plate on the H2D, PLA with Bambu Support for PLA as the supports' interface, "
                 "so the trees break away from the part"),
        dict(name="wall-test-print", stl=d / "wall-test-print.stl", printer="A1 mini", material="PLA",
             over={k: v for k, v in DOSER_PLATE.items() if not k.startswith("support") and k != "enable_support"},
             why="the test piece: the plate's settings, no supports"),
        dict(name="motor-clip", stl=d / "motor-clip-print.stl", printer="A1 mini", material="PETG", over=CLIP,
             why="the clip, PETG, solid: the legs and cap are walls anyway, so 100 % only fills the tab and tongue"),
        dict(name="motor-clip-gap", stl=d / "motor-clip-gap-print.stl", printer="A1 mini", material="PETG",
             over=CLIP, why="the second clip, its tongue 0.5 mm behind the wall and GAP on its back, with the "
                            "first clip's settings"),
        dict(name="motor-clips-both", stl=side_by_side([d / "motor-clip-print.stl", d / "motor-clip-gap-print.stl"],
                                                       CACHE / "motor-clips-both-print.stl"),
             printer="A1 mini", material="PETG", over=CLIP,
             why="both clips on one plate, 10 mm apart, so the hand test compares two clips printed together"),
        dict(name="motor-clip-stock", stl=d / "motor-clip-print.stl", printer="A1 mini", material="PETG", over={},
             why="the clip at Studio's stock 0.20 mm Standard (2 walls, 15 % grid), for comparison"),
        dict(name="nest", stl=t / "nest.stl", printer="A1 mini", material="PLA", over={},
             why="fixture, stock 0.20 mm Standard"),
        dict(name="clip_rack", stl=t / "clip_rack.stl", printer="A1 mini", material="PLA", over={},
             why="fixture, stock 0.20 mm Standard"),
        dict(name="grid-tile-4x4", stl=t / "grid" / "grid-tile-4x4.stl", printer="A1 mini", material="PLA",
             over={}, why="table grid tile, stock 0.20 mm Standard"),
        dict(name="nest-on-grid-3x4", stl=t / "grid" / "nest-on-grid-3x4.stl", printer="A1 mini", material="PLA",
             over={}, why="the nest on grid feet"),
        dict(name="clip_rack-on-grid-2x3", stl=t / "grid" / "clip_rack-on-grid-2x3.stl", printer="A1 mini",
             material="PLA", over={}, why="the clip rack on grid feet"),
        dict(name="datum-bin-1x1", stl=t / "grid" / "datum-bin-1x1.stl", printer="A1 mini", material="PLA",
             over={}, why="the grid's datum: the arm touches two"),
    ]


# ----------------------------------------------------------------------------- figure


def support_figure(out: pathlib.Path, jobs_: list[tuple[str, str]]) -> None:
    """Each sliced plate from above and from the side, every bead drawn thin, supports in orange."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    ink, muted, part_c, sup_c = "#191919", "#666666", "#c4c8ce", "#f47230"
    fig, axes = plt.subplots(len(jobs_), 2, figsize=(13, 5.2 * len(jobs_)), gridspec_kw={"width_ratios": [1.0, 1.25]})
    axes = np.atleast_2d(axes)
    for row, (name, title) in enumerate(jobs_):
        g = parse_gcode(gcode_of(OUT / f"{name}.gcode.3mf"))
        sid = [i for i, f in enumerate(g["features"]) if f in SUPPORT_FEATURES]
        top_p, top_s, side_p, side_s = [], [], [], []
        for la in g["layers"]:
            s = la["segs"]
            m = np.isin(s[:, 5], sid)
            top_p.append(s[~m, :4]); top_s.append(s[m, :4])
            zz = np.full(len(s), la["z"])
            side_p.append(np.c_[s[~m, 1], zz[~m], s[~m, 3], zz[~m]]); side_s.append(np.c_[s[m, 1], zz[m], s[m, 3], zz[m]])
        for ax, P, S, xl, yl in ((axes[row, 0], top_p, top_s, "x on the bed (mm)", "y on the bed (mm)"),
                                 (axes[row, 1], side_p, side_s, "y on the bed (mm)", "height (mm)")):
            P, S = np.vstack(P), np.vstack(S)
            ax.add_collection(LineCollection(P.reshape(-1, 2, 2), colors=part_c, linewidths=0.25, rasterized=True))
            if len(S):
                ax.add_collection(LineCollection(S.reshape(-1, 2, 2), colors=sup_c, linewidths=0.35, rasterized=True))
            allp = np.vstack([P.reshape(-1, 2), S.reshape(-1, 2)]) if len(S) else P.reshape(-1, 2)
            lo, hi = allp.min(0), allp.max(0)
            ax.set_xlim(lo[0] - 4, hi[0] + 4)
            ax.set_ylim(lo[1] - 4, hi[1] + 4)
            ax.set_aspect("equal")
            ax.set_xlabel(xl, color=muted)
            ax.set_ylabel(yl, color=muted)
            ax.tick_params(colors=muted, labelsize=8)
            for sp in ax.spines.values():
                sp.set_color("#d9dce1")
        s = summarize(OUT / f"{name}.gcode.3mf")
        axes[row, 0].set_title(title, loc="left", color=ink, fontsize=12, fontweight="bold")
        axes[row, 1].set_title(f"{s['support_g']:.1f} g of tree supports (orange), of {s['filament_g']:.1f} g; "
                               f"{s['model_time']}", loc="left", color=muted, fontsize=10)
    fig.tight_layout()
    fig.savefig(out, dpi=110)
    plt.close(fig)
    print("wrote", out)


FIGURE_JOBS = [("mounting-plate-original", "powder-doser's plate as it is, A1 mini"),
               ("mounting-plate-dfa", "the changed plate (slot for the motor), A1 mini"),
               ("mounting-plate-dfa-h2d-breakaway", "the changed plate, H2D, breakaway interface")]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", action="store_true", help="download and unpack Bambu Studio, then exit")
    ap.add_argument("--only", nargs="*", help="slice only these jobs")
    ap.add_argument("--figure", action="store_true", help="only redraw sliced/plate_supports.png")
    ap.add_argument("--mass", action="store_true",
                    help="only work out the simulated parts' mass, centre of mass and inertia from their "
                         "slices, into slicing.json")
    a = ap.parse_args()
    if a.install:
        install()
        return
    if a.figure:
        support_figure(OUT / "plate_supports.png", FIGURE_JOBS)
        return
    OUT.mkdir(exist_ok=True)
    cache = CACHE
    cache.mkdir(parents=True, exist_ok=True)
    orig = cache / "mounting-plate-one-piece.stl"
    if not orig.exists():
        subprocess.run(["curl", "-fsSL", ORIG_STL_URL, "-o", str(orig)], check=True)

    def add_mass(parts: dict) -> None:
        for j in jobs(orig):
            if j["name"] in MASS_JOBS and j["name"] in parts:
                parts[j["name"]]["as printed, supports off"] = mass_properties(
                    OUT / f"{j['name']}.gcode.3mf", j["stl"], PRINTERS[j["printer"]]["machine"])
                print(j["name"], json.dumps(parts[j["name"]]["as printed, supports off"]), flush=True)

    if a.mass:
        results = json.loads((OUT / "slicing.json").read_text())
        add_mass(results["parts"])
        (OUT / "slicing.json").write_text(json.dumps(results, indent=1) + "\n")
        print("wrote", OUT / "slicing.json")
        return
    results = {"bambu_studio": studio_version(), "presets": PRINTERS, "bed": BED["curr_bed_type"], "parts": {}}
    old = OUT / "slicing.json"
    if a.only and old.exists():
        results["parts"] = json.loads(old.read_text()).get("parts", {})
    logs = pathlib.Path(tempfile.mkdtemp(prefix="slice-logs-"))
    for j in jobs(orig):
        if a.only and j["name"] not in a.only:
            continue
        print("slicing", j["name"], flush=True)
        f = slice_part(j["stl"], j["printer"], j["material"], j["over"], OUT / f"{j['name']}.gcode.3mf",
                       logs / f"{j['name']}.log")
        s = summarize(f)
        # does it need supports at all? the same part with tree supports allowed anywhere
        probe = slice_part(j["stl"], j["printer"], j["material"], {**j["over"], **SUPPORT_PROBE},
                           logs / f"{j['name']}-probe.gcode.3mf")
        p = summarize(probe)
        s["supports_if_allowed_anywhere"] = {"support_g": p["support_g"], "support_z_mm": p["support_z_mm"]}
        results["parts"][j["name"]] = {"printer": j["printer"], "material": j["material"], "why": j["why"],
                                       "overrides": j["over"], **s}
        print(json.dumps(results["parts"][j["name"]], indent=1), flush=True)
    add_mass(results["parts"])
    (OUT / "slicing.json").write_text(json.dumps(results, indent=1) + "\n")
    print("wrote", OUT / "slicing.json")
    sliced_now = {j["name"] for j in jobs(orig) if not a.only or j["name"] in a.only}
    if sliced_now & {n for n, _ in FIGURE_JOBS} and all((OUT / f"{n}.gcode.3mf").exists() for n, _ in FIGURE_JOBS):
        support_figure(OUT / "plate_supports.png", FIGURE_JOBS)


if __name__ == "__main__":
    main()
