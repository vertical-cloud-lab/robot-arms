"""What a chamfer on the wall's top back edge costs the clip (#94).

The chamfer shortens the tongue's bearing on the wall's back face (3.1 mm high as drawn, 3.1 - c with it) and the
cap's seat on the wall's top. This reruns, with clip_press.WALL_BACK_CHAMFER set, the checks whose results are
committed, so they compare directly:

- clip_press.py's let-go map at friction 0.35 on the wall, for the clip as drawn (dfa/clip_press.json, "window
  map") and the GAP clip, its tongue 0.5 mm behind the wall (dfa/clip_gap.json);
- clip_press.py's gear load, the doser tilted 30 degrees either way, friction 0.35 and 0, for both clips
  (dfa/clip_gap_checks.json);
- held_press.py's turned clip, held through PR #114's press at k = 10 N/mm, at the centre and the window's
  corners (monday/insertion/held_press.json).

    MUJOCO_GL=egl python monday/iterations/wall-chamfer/clip_checks.py --chamfer 1.0      # 6 min on 2 cores
    MUJOCO_GL=egl python monday/iterations/wall-chamfer/clip_checks.py --chamfer 1.0 --only letgo --frictions 0.2 0.5
    MUJOCO_GL=egl python monday/iterations/wall-chamfer/clip_checks.py --compare   # beside the committed runs

Runs are added to clip_checks.json (a rerun of the same case replaces it); --compare rewrites its comparison.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import pathlib
import sys
import time

os.environ.setdefault("MUJOCO_GL", "egl")
HERE = pathlib.Path(__file__).resolve().parent
MONDAY = HERE.parents[1]
sys.path.insert(0, str(MONDAY))
sys.path.insert(0, str(MONDAY.parent))
import animate_station as st  # noqa: E402
import clip_press as cp  # noqa: E402
import held_press as hp  # noqa: E402

TAB = (st.CLIP_PARTS["tab"], st.CLIP_BOXES["tab"])   # held_press.turn_tab() swaps the tab for the fin: put it back

OUT = HERE / "clip_checks.json"
CLIPS = {"drawn": 0.0, "gap": cp.TONGUE_GAP}
EDGES = hp.EDGES                     # (0, 0), (1, 0), (0, 0.25), (0, -0.5), (1, 0.25), (1, -0.5): along, across mm


def job(args: tuple) -> dict:
    """One check (worker process), with the chamfer and the clip's tongue set first."""
    kind, c_mm, clip, a = args
    st.CLIP_PARTS["tab"], st.CLIP_BOXES["tab"] = TAB
    cp.WALL_BACK_CHAMFER = c_mm / 1000
    cp.set_tongue_gap(CLIPS[clip])
    t0 = time.time()
    if kind == "let go":
        dx, dy, mu = a
        r = cp.let_go_case((dx / 1000, dy / 1000, mu))
    elif kind == "gear":
        mu, tilt = a
        r = cp.gear_load(cp.MATERIALS["PETG"], mu, tilt=tilt * cp.TILT, T_end=2.0)
        r.update({"friction": mu, "tilt": "motor end down" if tilt > 0 else "pinion end down"})
    elif kind == "held":
        dx, dy = a
        r = hp.run(dx / 1000, dy / 1000, 10.0)
    else:
        raise ValueError(kind)
    cp.set_tongue_gap(0.0)
    return {"check": kind, "chamfer_mm": c_mm, "clip": clip, **r, "wall_s": round(time.time() - t0, 1)}


def jobs_for(c_mm: float, only: list[str], frictions: list[float]) -> list[tuple]:
    js = []
    if "held" in only:
        js += [("held", c_mm, "drawn", e) for e in EDGES]
    if "gear" in only:
        js += [("gear", c_mm, clip, (mu, t)) for clip in CLIPS for mu in (cp.MU, 0.0) for t in (1, -1)]
    if "letgo" in only:
        js += [("let go", c_mm, clip, (dx * 1000, dy * 1000, mu)) for mu in frictions for clip in CLIPS
               for dy in cp.WINDOW_DY for dx in cp.WINDOW_DX]
    return js


def compare(res: dict) -> dict:
    """Each run beside its committed counterpart without the chamfer (same model, same numbers)."""
    root = MONDAY.parent
    base_map = {"drawn": json.loads((root / "dfa" / "clip_press.json").read_text())["window map"],
                "gap": json.loads((root / "dfa" / "clip_gap.json").read_text())}
    gc = json.loads((root / "dfa" / "clip_gap_checks.json").read_text())
    gname = {"drawn": "first clip (dfa/motor-clip)",
             "gap": f"second clip, tongue {1000 * cp.TONGUE_GAP:.1f} mm behind the wall (dfa/motor-clip-gap)"}
    held = [r for r in json.loads((MONDAY / "insertion" / "held_press.json").read_text())["runs"]
            if r["k_n_mm"] == 10.0 and r.get("kz_n_mm") == hp.KZ]
    out = {}
    for c in sorted({r["chamfer_mm"] for r in res["runs"]}):
        runs = [r for r in res["runs"] if r["chamfer_mm"] == c]
        lg = {}
        for clip, mu in [(clip, mu) for mu in sorted({r["friction"] for r in runs if r["check"] == "let go"})
                         for clip in CLIPS]:
            rows = []
            for r in sorted((r for r in runs if r["check"] == "let go" and r["clip"] == clip and r["friction"] == mu),
                            key=lambda r: (r["toward the motor (mm)"], r["sideways (mm)"])):
                b = next(w for w in base_map[clip] if w["sideways (mm)"] == r["sideways (mm)"]
                         and w["toward the motor (mm)"] == r["toward the motor (mm)"] and w["friction"] == mu)
                rows.append({"sideways, toward the motor (mm)": [r["sideways (mm)"], r["toward the motor (mm)"]],
                             "result (no chamfer)": [r["result"], b["result"]],
                             "most press force, N (no chamfer)": [r["most press force (N)"], b["most press force (N)"]],
                             "most turned, deg (no chamfer)": [r["most turned (deg)"], b["most turned (deg)"]]})
            if rows:
                lg[f"{clip}, friction {mu:g}"] = {"went on": f"{sum(x['result (no chamfer)'][0] == 'on' for x in rows)} / {len(rows)}",
                            "went on, no chamfer": f"{sum(x['result (no chamfer)'][1] == 'on' for x in rows)} / {len(rows)}",
                            "most press force, N (no chamfer)": [max(x["most press force, N (no chamfer)"][0] for x in rows),
                                                                 max(x["most press force, N (no chamfer)"][1] for x in rows)],
                            "cases": rows}
        gear = []
        for r in sorted((r for r in runs if r["check"] == "gear"), key=lambda r: (r["clip"], -r["friction"], r["tilt"])):
            key = f"gear load, tilted 30 deg {r['tilt']}, PETG, friction {r['friction']}"
            b = gc[gname[r["clip"]]][key]
            gear.append({"clip": r["clip"], "tilt": r["tilt"], "friction": r["friction"],
                         **{f"{k} (no chamfer)": [r[k], b[k]] for k in b}})
        hl = []
        for r in sorted((r for r in runs if r["check"] == "held"), key=lambda r: (r["dx_mm"], r["dy_mm"])):
            b = next(x for x in held if x["dx_mm"] == r["dx_mm"] and x["dy_mm"] == r["dy_mm"])
            hl.append({"along, across (mm)": [r["dx_mm"], r["dy_mm"]],
                       **{f"{k} (no chamfer)": [r[k], b[k]] for k in
                          ("went_on", "height_left_mm", "most_push_before_snap_N", "most_pitch_tongue_down_deg",
                           "turned_in_fingers_deg", "arm_side_load_N")}})
        out[f"chamfer {c:g} mm"] = {"let go (clip_press.py's map)": lg,
                                    "gear load (clip_press.gear_load, 2 s)": gear,
                                    "held press, k 10 N/mm (held_press.py)": hl}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chamfer", type=float, nargs="+", default=[1.0], help="mm")
    ap.add_argument("--only", nargs="+", default=["held", "gear", "letgo"])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--frictions", type=float, nargs="+", default=[cp.MU], help="the let-go map's, on the wall")
    ap.add_argument("--compare", action="store_true", help="only write the comparison with the committed runs")
    ap.add_argument("--cases", nargs="*", default=None,
                    help="let-go cases only, as DX_MM:DY_MM (the clips both); default: the whole map")
    a = ap.parse_args()
    res = json.loads(OUT.read_text()) if OUT.exists() else {"runs": []}
    if a.compare:
        res["compared with no chamfer"] = compare(res)
        OUT.write_text(json.dumps(res, indent=1) + "\n")
        print(json.dumps(res["compared with no chamfer"], indent=1))
        return
    js = []
    for c in a.chamfer:
        js += jobs_for(c, a.only, a.frictions)
    if a.cases is not None:
        keep = {tuple(float(v) for v in s.split(":")) for s in a.cases}
        js = [j for j in js if j[0] != "let go" or (round(j[3][0], 3), round(j[3][1], 3)) in keep]
    t0 = time.time()
    with multiprocessing.get_context("fork").Pool(a.workers) as pool:
        for r in pool.imap_unordered(job, js):
            r.pop("trace", None)
            key = (r["check"], r["chamfer_mm"], r["clip"], r.get("sideways (mm)"), r.get("toward the motor (mm)"),
                   r.get("dx_mm"), r.get("dy_mm"), r.get("friction"), r.get("tilt"))
            res["runs"] = [x for x in res["runs"] if (x["check"], x["chamfer_mm"], x["clip"], x.get("sideways (mm)"),
                                                      x.get("toward the motor (mm)"), x.get("dx_mm"), x.get("dy_mm"),
                                                      x.get("friction"), x.get("tilt")) != key] + [r]
            OUT.write_text(json.dumps(res, indent=1) + "\n")
            print(f"{time.time() - t0:6.0f} s", json.dumps({k: v for k, v in r.items()
                                                            if not isinstance(v, (list, dict))}), flush=True)


if __name__ == "__main__":
    main()
