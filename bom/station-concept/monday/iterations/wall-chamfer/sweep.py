"""A 45-degree chamfer on the motor wall's top back edge: how much wider does it make the motor's window, and at
which grip and arm stiffness (#94)?

insertion.py lowers the motor into the changed plate from a hand on springs (the arm's stiffness k) and lets it go
0.3 mm over its seat. Let go toward the wall, the bottom edge of the motor's front face lands on the wall's top and
stays there. A chamfer on that edge turns the landing into a ramp that pushes the motor back, but only as far as the
arm gives before the push down passes what the grip holds (2 x 0.3 x grip, a side) and the motor slides up in the
fingers. So this sweeps the chamfer's size, the grip and the arm's stiffness, with insertion.py's own model and
criteria. Nothing in insertion.py changes: each worker sets insertion.F_SLIP for its grip and builds
insertion.scene_xml(chamfer).

    MUJOCO_GL=egl python monday/iterations/wall-chamfer/sweep.py              # the sweep (4 min on 2 cores)
    MUJOCO_GL=egl python monday/iterations/wall-chamfer/sweep.py --best 1.0:24 1.0:32   # turned map, across (2.5 min)
    MUJOCO_GL=egl python monday/iterations/wall-chamfer/sweep.py --friction  # the plate's friction 0.2, 0.5 (2 min)
    MUJOCO_GL=egl python monday/iterations/wall-chamfer/sweep.py --cradle    # cradle_pick.py at each grip (20 s)
    MUJOCO_GL=egl python monday/iterations/wall-chamfer/sweep.py --figure    # wall_chamfer.png from sweep.json

Each mode adds its runs to sweep.json and rewrites its "summary".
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
import insertion as ins  # noqa: E402
import mujoco  # noqa: E402

OUT = HERE / "sweep.json"
CHAMFERS = (0.0, 0.5, 1.0, 1.5, 2.0)            # mm, 45 degrees, on the wall's top back edge
GRIPS = {16.0: 2, 24.0: 3, 32.0: 4}             # N a side: PR #114's GRIP_EFFORT_NM (5 is about 40 N)
KS = (5.0, 10.0, 30.0, 50.0)                    # N/mm, the arm sideways
DYS = (-1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0)   # + away from the wall
DXS = (-2.5, -2.0, -1.5, -1.0, -0.5, -0.25, 0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 2.5)     # insertion.py's across
YAWS = (-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0)                                       # insertion.py's turned
BACK = 0.5                                      # mm: insertion.py's across and turned runs are let go this far back
WORKERS = 2

_models: dict[tuple, mujoco.MjModel] = {}
MU0 = ins.MU


def model(c_mm: float, mu: float = MU0) -> mujoco.MjModel:
    """insertion.py's scene with the chamfer, and the plate's friction on the motor (insertion.MU, 0.35)."""
    if (c_mm, mu) not in _models:
        ins.MU = mu
        _models[(c_mm, mu)] = mujoco.MjModel.from_xml_string(ins.scene_xml(c_mm / 1000))
        ins.MU = MU0
    return _models[(c_mm, mu)]


def case(args: tuple) -> dict:
    """One insertion.run, with the grip's slip force set for this grip (worker process)."""
    kind, c_mm, grip, k, dx, dy, dyaw, *mu = args
    mu = mu[0] if mu else MU0
    ins.F_SLIP = 2 * ins.MU_GRIP * grip
    r = ins.run(model(c_mm, mu), dx / 1000, dy / 1000, dyaw, k)
    return {"set": kind, "chamfer_mm": c_mm, "grip_n_a_side": grip, "grip_effort_nm": GRIPS[grip],
            "slip_n": round(ins.F_SLIP, 1), "mu_plate_motor": mu, **r}


def cradle_case(args: tuple) -> dict:
    """cradle_pick.py's pick from the cradle (lips 1.0 mm off, as fixtures.py draws them) at another grip (worker)."""
    import cradle_pick as cr
    grip, k, dy = args
    cr.GRIP_N = grip
    return {"set": "cradle", "grip_n_a_side": grip, "grip_effort_nm": GRIPS[grip], **cr.run(0.0010, k, dy / 1000)}


def run_all(jobs: list[tuple], workers: int = WORKERS) -> list[dict]:
    t0 = time.time()
    out = []
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(cradle_case if jobs[0][0] == "cradle" else case,
                                                  [j[1:] if j[0] == "cradle" else j for j in jobs], chunksize=2)):
            out.append(r)
            if (i + 1) % 50 == 0:
                print(f"{i + 1}/{len(jobs)} runs, {time.time() - t0:.0f} s", flush=True)
    print(f"{len(jobs)} runs, {time.time() - t0:.0f} s", flush=True)
    return out


def window(rows: list[dict], key: str, around: float) -> list[float] | None:
    """The unbroken run of seated values that contains `around` (or the longest one, if `around` failed)."""
    rows = sorted(rows, key=lambda r: r[key])
    runs, cur = [], []
    for r in rows:
        if r["seated"]:
            cur.append(r[key])
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    if not runs:
        return None
    best = next((r for r in runs if r[0] <= around <= r[-1]), max(runs, key=len))
    return [best[0], best[-1]]


def strict(rows: list[dict], most_mm: float = 1.0) -> list[dict]:
    """The same runs, counting a slide of more than most_mm up in the fingers as a failure too."""
    return [{**r, "seated": r["seated"] and r["slipped_up_mm"] <= most_mm} for r in rows]


def summarise(res: dict) -> dict:
    s = {}
    sw = res.get("sweep", [])
    for c in CHAMFERS:
        for g in GRIPS:
            for k in KS:
                rows = [r for r in sw if r["chamfer_mm"] == c and r["grip_n_a_side"] == g and r["k_n_mm"] == k]
                if not rows:
                    continue
                win = window(rows, "dy_mm", BACK)
                seated = [r for r in rows if r["seated"]]
                s[f"c {c:g} mm, grip {g:g} N ({GRIPS[g]}), k {k:g} N/mm"] = {
                    "along_mm (+ away from the wall)": win,
                    "width_mm": round(win[1] - win[0], 2) if win else 0.0,
                    "seated_dy_mm": [r["dy_mm"] for r in sorted(seated, key=lambda r: r["dy_mm"])],
                    "most_slide_up_where_seated_mm": max((r["slipped_up_mm"] for r in seated), default=None),
                    "most_push_where_seated_N": max((r["peak_push_N"] for r in seated), default=None),
                    "failures": {f"{r['dy_mm']:g}": r["why"] for r in sorted(rows, key=lambda r: r["dy_mm"])
                                 if not r["seated"]}}
    acr = res.get("across", [])
    for c, g, k in sorted({(r["chamfer_mm"], r["grip_n_a_side"], r["k_n_mm"]) for r in acr}):
        rows = [r for r in acr if (r["chamfer_mm"], r["grip_n_a_side"], r["k_n_mm"]) == (c, g, k)]
        s.setdefault("across, let go 0.5 mm back", {})[f"c {c:g} mm, grip {g:g} N, k {k:g} N/mm"] = {
            "across_mm (- toward the lip)": window(rows, "dx_mm", 0.0),
            "across_mm, slid no more than 1 mm": window(strict(rows), "dx_mm", 0.0),
            "most_slide_up_where_seated_mm": max((r["slipped_up_mm"] for r in rows if r["seated"]), default=None),
            "most_push_where_seated_N": max((r["peak_push_N"] for r in rows if r["seated"]), default=None)}
    fr = res.get("friction", [])
    for mu, c, g, k in sorted({(r["mu_plate_motor"], r["chamfer_mm"], r["grip_n_a_side"], r["k_n_mm"]) for r in fr}):
        rows = [r for r in fr if (r["mu_plate_motor"], r["chamfer_mm"], r["grip_n_a_side"], r["k_n_mm"]) == (mu, c, g, k)]
        s.setdefault("the plate's friction on the motor", {})[f"mu {mu:g}, c {c:g} mm, grip {g:g} N, k {k:g} N/mm"] = {
            "along_mm (+ away from the wall)": window(rows, "dy_mm", BACK),
            "most_push_where_seated_N": max((r["peak_push_N"] for r in rows if r["seated"]), default=None)}
    cra = res.get("cradle", [])
    for g, k in sorted({(r["grip_n_a_side"], r["k_n_mm"]) for r in cra}):
        rows = [r for r in cra if (r["grip_n_a_side"], r["k_n_mm"]) == (g, k)]
        ok = [r["dy_mm"] for r in rows if r["picked"]]
        bad = [r["dy_mm"] for r in rows if not r["picked"]]
        s.setdefault("cradle pick, lips 1.0 mm off (cradle_pick.py)", {})[f"grip {g:g} N, k {k:g} N/mm"] = {
            "picked_up_to_mm": max(ok) if ok else None, "first_failure_mm": min(bad) if bad else None,
            "most_side_load_where_picked_N": max((r["side_load_on_arm_N"] for r in rows if r["picked"]), default=None)}
    tur = res.get("turned", [])
    for c, g in sorted({(r["chamfer_mm"], r["grip_n_a_side"]) for r in tur}):
        rows = [r for r in tur if (r["chamfer_mm"], r["grip_n_a_side"]) == (c, g)]
        per_yaw = {f"{yw:g}": window([r for r in rows if r["dyaw_deg"] == yw], "dy_mm", BACK) for yw in YAWS}
        s.setdefault("turned, k 10 N/mm", {})[f"c {c:g} mm, grip {g:g} N"] = {
            "along_mm at each turn (deg)": per_yaw,
            "along_mm at each turn (deg), slid no more than 1 mm": {
                f"{yw:g}": window(strict([r for r in rows if r["dyaw_deg"] == yw]), "dy_mm", BACK) for yw in YAWS},
            "turned_deg at 0.5 mm back": window([r for r in rows if r["dy_mm"] == BACK], "dyaw_deg", 0.0),
            "turned_deg at 0.5 mm back, slid no more than 1 mm": window(strict([r for r in rows if r["dy_mm"] == BACK]),
                                                                        "dyaw_deg", 0.0),
            "turned_deg at 0 mm (flush)": window([r for r in rows if r["dy_mm"] == 0.0], "dyaw_deg", 0.0)}
    return s


def figure(res: dict, path: pathlib.Path) -> None:
    """The window along the motor's axis: one panel per grip, the chamfer across, a bar per arm stiffness; and the
    push it takes at k = 10 N/mm with a 1 mm chamfer, by grip."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    SERIES = {5.0: "#257de0", 10.0: "#f47230", 30.0: "#7e57c2", 50.0: "#00b894"}   # k 10 and 50 as insertion.png
    GREYS = {16.0: "#b3b3b3", 24.0: "#7a7a7a", 32.0: INK}
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.titlesize": 10, "axes.titleweight": "bold"})
    fig, ax = plt.subplots(1, 4, figsize=(16, 5.0), gridspec_kw={"width_ratios": [1, 1, 1, 1.05]})
    sw = res["sweep"]
    w = 0.1
    for a, g in zip(ax[:3], GRIPS):
        for i, k in enumerate(KS):
            for c in CHAMFERS:
                rows = [r for r in sw if r["chamfer_mm"] == c and r["grip_n_a_side"] == g and r["k_n_mm"] == k]
                win = window(rows, "dy_mm", BACK)
                if not win:
                    continue
                x = c + (i - 1.5) * w
                a.add_patch(plt.Rectangle((x - w * 0.4, win[0] - 0.06), w * 0.8, win[1] - win[0] + 0.12,
                                          facecolor=SERIES[k], edgecolor="white", lw=1.0, zorder=2))
                for end, mk, dz in ((min(DYS), "v", -0.16), (max(DYS), "^", 0.16)):   # cut off by the sweep
                    if end in win:
                        a.scatter(x, end + dz, s=14, marker=mk, color=SERIES[k], lw=0, zorder=3)
        a.axhline(0, color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
        a.axhline(0.7, color=INK2, lw=0.8, ls=(0, (1, 2)), zorder=1)
        if g == min(GRIPS):
            a.text(2.98, 0.03, "flush", fontsize=7.5, color=INK2, va="bottom", ha="right")
            a.text(2.98, 0.73, "stop", fontsize=7.5, color=INK2, va="bottom", ha="right")
        a.set_xlim(-0.3, 3.0)
        a.set_ylim(min(DYS) - 0.25, max(DYS) + 0.25)
        a.set_xticks(CHAMFERS)
        a.set_yticks([v for v in DYS if abs(v * 2 - round(v * 2)) < 1e-9])
        a.set_xlabel("chamfer on the wall's top back edge (mm, 45°)")
        a.set_title(f"Grip {g:g} N a side (effort {GRIPS[g]}): slips at {2 * ins.MU_GRIP * g:.1f} N", loc="left")
        a.grid(axis="y", color=GRID, lw=0.8, zorder=0)
        a.set_axisbelow(True)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
    for a in ax[1:3]:
        a.tick_params(labelleft=False)
    ax[0].set_ylabel("let go this far back from flush (mm; − = toward the wall)")
    handles = [plt.Rectangle((0, 0), 1, 1, color=SERIES[k], label=f"k = {k:g} N/mm") for k in KS]
    handles.append(plt.Line2D([], [], ls="", marker="^", color=INK2, ms=5, label="cut off by the sweep's ends"))
    fig.legend(handles=handles, loc="lower left", bbox_to_anchor=(0.04, 0.085), frameon=False, ncol=5, fontsize=8.5)
    fig.text(0.045, 0.165, "Bars: where the motor seats, by the arm's stiffness sideways (k)", fontsize=8.5, color=INK)
    a = ax[3]
    for g, lw in zip(sorted(GRIPS, reverse=True), (5.0, 3.2, 1.5)):    # nested strokes: all three show where equal
        rows = sorted([r for r in sw if r["chamfer_mm"] == 1.0 and r["grip_n_a_side"] == g and r["k_n_mm"] == 10.0],
                      key=lambda r: r["dy_mm"])
        ok = [r for r in rows if r["seated"]]
        a.plot([r["dy_mm"] for r in ok], [r["peak_push_N"] for r in ok], color=GREYS[g], lw=lw, zorder=2,
               solid_capstyle="round")
        a.scatter([r["dy_mm"] for r in ok], [r["peak_push_N"] for r in ok], s=34, color=GREYS[g], edgecolor="white",
                  linewidth=1.5, zorder=3)
        bad = [r for r in rows if not r["seated"]]
        a.scatter([r["dy_mm"] for r in bad], [r["peak_push_N"] for r in bad], s=40, marker="X", color=GREYS[g],
                  edgecolor="white", linewidth=1.0, zorder=3)
        a.text(ok[-1]["dy_mm"] + 0.07, ok[-1]["peak_push_N"], f"{g:g} N a side", fontsize=8, color=INK,
               va="center")
    a.axhline(15, color=INK2, lw=1, ls=(0, (4, 3)))
    a.text(-1.1, 21.0, "dashed: 15 N, about what the arm's own weight covers", fontsize=7.5, color=INK2)
    a.set_xlim(-1.15, 2.45)
    a.set_ylim(0, 22.5)
    a.set_xlabel("let go this far back from flush (mm), centred across")
    a.set_ylabel("peak push down on the motor (N)")
    a.set_title("Push, 1 mm chamfer, k = 10 N/mm", loc="left")
    a.grid(color=GRID, lw=0.8)
    a.set_axisbelow(True)
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)
    fig.text(0.01, 0.012, "MuJoCo, monday/insertion.py's model and criteria: seated, square, and slid no more than "
             "2.0 mm up in the fingers. Let go square and centred across, in 0.25 mm steps from −1.0 to +2.0 mm; a bar "
             "spans the seated points.\nRight: × didn't seat (it slid up in the fingers at the grip's limit). "
             "monday/iterations/wall-chamfer/sweep.py", fontsize=7.5, color=INK2)
    fig.subplots_adjust(left=0.045, right=0.99, bottom=0.27, top=0.92, wspace=0.16)
    fig.savefig(path, dpi=90)
    plt.close(fig)


def dump(res: dict) -> str:
    """The results as JSON, one run to a line, so the file stays small and diffs stay readable."""
    parts = []
    for key, val in res.items():
        if isinstance(val, list):
            rows = ",\n".join("  " + json.dumps(r, separators=(",", ":")) for r in val)
            parts.append(f" {json.dumps(key)}: [\n{rows}\n ]")
        else:
            parts.append(f" {json.dumps(key)}: " + json.dumps(val, indent=1).replace("\n", "\n "))
    return "{\n" + ",\n".join(parts) + "\n}\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--best", nargs="*", metavar="CHAMFER_MM:GRIP_N",
                    help="the turned map at k 10 for these (and the drawn plate at grip 16), and the across window")
    ap.add_argument("--across-chamfer", type=float, default=None, help="the chamfer for the across runs")
    ap.add_argument("--figure", action="store_true")
    ap.add_argument("--summary", action="store_true", help="only recompute the summary in sweep.json")
    ap.add_argument("--workers", type=int, default=WORKERS)
    ap.add_argument("--cradle", action="store_true", help="only cradle_pick.py's pick at each grip")
    ap.add_argument("--friction", action="store_true",
                    help="only the plate's friction on the motor at 0.2 and 0.5: no chamfer and 1 mm, k 10 and 30")
    a = ap.parse_args()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    if a.figure:
        figure(res, HERE / "wall_chamfer.png")
        return
    if a.summary:
        pass
    elif a.friction:
        res["friction"] = run_all([("friction", c, g, k, 0.0, dy, 0.0, mu) for mu in (0.2, 0.5) for c in (0.0, 1.0)
                                   for g in GRIPS for k in (10.0, 30.0) for dy in DYS], a.workers)
    elif a.cradle:
        res["cradle"] = run_all([("cradle", g, k, dy) for g in GRIPS for k in (2.0, 10.0, 50.0)
                                 for dy in (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0)], a.workers)
    elif a.best is None:
        jobs = [("sweep", c, g, k, 0.0, dy, 0.0) for c in CHAMFERS for g in GRIPS for k in KS for dy in DYS]
        res["sweep"] = run_all(jobs, a.workers)
    else:
        combos = [(0.0, 16.0)] + [tuple(float(v) for v in s.split(":")) for s in a.best]
        jobs = [("turned", c, g, 10.0, 0.0, dy, yw) for c, g in combos for yw in YAWS for dy in DYS]
        ca = a.across_chamfer if a.across_chamfer is not None else combos[-1][0]
        jobs += [("across", ca, g, k, dx, BACK, 0.0) for g in GRIPS for k in KS for dx in DXS]
        rows = run_all(jobs, a.workers)
        res["turned"] = [r for r in rows if r["set"] == "turned"]
        res["across"] = [r for r in rows if r["set"] == "across"]
    res["_assumed"] = {"insertion.py": "its model, criteria and every constant except F_SLIP (set per grip)",
                       "mu_grip": ins.MU_GRIP, "slip_N = 2 x mu_grip x grip": {f"{g:g}": round(2 * ins.MU_GRIP * g, 1)
                                                                             for g in GRIPS},
                       "grip_effort_nm": {f"{g:g} N a side": e for g, e in GRIPS.items()},
                       "tips_over_lip_mm (slide-up limit)": round(ins.TIPS_OVER_LIP * 1000, 2),
                       "mujoco": mujoco.__version__}
    res["summary"] = summarise(res)
    OUT.write_text(dump(res))
    for kk, v in res["summary"].items():
        if isinstance(v, dict) and "along_mm (+ away from the wall)" in v:
            print(f"{kk}: {v['along_mm (+ away from the wall)']}  slide {v['most_slide_up_where_seated_mm']}  "
                  f"push {v['most_push_where_seated_N']}")
        else:
            print(kk, json.dumps(v))


if __name__ == "__main__":
    main()
