"""Where Monday's fixtures go (#94): a search over the nest's, the clip rack's and the motor holder's spots on the
table, inside the real PiPER's limits, then the best few run through the whole plan in MuJoCo (cell.py).

Monday's job is steps 2 and 3: a person puts the plate in the nest, the arm brings a motor from the holder and a
clip from the rack. For every spot (5 mm and 2 deg apart) the search turns each fixture the way cell.configure
does and scores it on

- J6: room left in PR #83's window (-52..+38 deg) for the grasps at the nest (the motor's and the clip's are 90
  deg apart, so this is the tight one); at the rack and the holder the fixture is turned to put J6 mid-window;
- J1: room inside -20..+70 deg at every pick and place;
- reach: how far the lab sleeves' ends can rise above the height each part is carried at, pointing straight down
  with J5 at most 69 deg (reach.py's ceiling, piper_sdk's DH): 72.5 mm with a motor, 81.5 mm with a clip;
- gaps between the fixtures, and to PR #83's keep-out boxes (the A1 mini, the black shelf).

A layout's score is its worst margin, each divided by what counts as comfortable (3 deg of J6, 5 deg of J1, 4 mm of
reach, 20 mm of gap). The top layouts, at least 15 mm apart, then run in MuJoCo.

    python monday/layout_search.py            # writes monday/layout/search.json
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cell                                    # noqa: E402  (puts animate_station on the path)
import animate_station as st                   # noqa: E402
from shapely import affinity                   # noqa: E402
from shapely.geometry import Polygon, box as sbox   # noqa: E402

OUT = HERE / "layout"
REACH = json.loads((HERE / "reach.json").read_text())
R_MM = np.array(REACH["r_mm"])
CEIL = np.array(REACH["ceiling_mm"]["lab sleeves, 162 mm, tilted 0 deg"])
TIP_CARRY = {"motor": (0.0925 - 0.020) * 1000, "clip": (0.1015 - 0.020) * 1000}   # mm, cell.configure's Z_STEP
COMFORT = {"j6": 3.0, "j1": 5.0, "reach": 4.0, "gap": 20.0, "path": 10.0}
SLEEVE_HALF_MM = 18.0       # the sleeves' half-width (14 mm) and 4 mm, around the carried part's path
STEPS = (2, 3)


def ceiling(p) -> float:
    return float(np.interp(math.hypot(p[0], p[1]) * 1000, R_MM, CEIL))


def j1_margin(p) -> float:
    a = math.degrees(math.atan2(p[1], p[0]))
    return min(a - st.REAL_J1[0], st.REAL_J1[1] - a)


def rect(c, x0, x1, y0, y1, yaw):
    return affinity.translate(affinity.rotate(sbox(x0, y0, x1, y1), yaw, origin=(0, 0), use_radians=True), c[0], c[1])


def nests():
    """Every nest spot, with the plate turned for the best own score (J6 room, J1 room and reach at its seats):
    with the tab as drawn that is the yaw with the most J6 room; with the tab turned, J6 has room to spare and
    the yaw can serve reach instead."""
    out = []
    n = st.NEST_BOXES[0]
    used = cell.nest_grasps(STEPS)
    yaws = np.arange(-180.0, 180.0, 1.0)
    for r in np.arange(0.215, 0.2851, 0.005):
        for th in np.arange(14.0, 56.1, 2.0):
            c = st.polar(r, th)
            cands = []
            for yd in yaws:
                R = st.rotz(math.radians(yd))[:2, :2]
                j6 = min(st.finger_margin(c + R @ q, math.radians(yd) + a) for q, a in used)
                if j6 <= 0:
                    continue
                seats = {"motor": c + R @ st.MOTOR_IN_PLATE[:2], "clip": c + R @ st.CLIP_ORIGIN[:2]}
                j1 = min(j1_margin(p) for p in seats.values())
                reach = min(ceiling(p) - TIP_CARRY[k] for k, p in seats.items())
                own = min(j6 / COMFORT["j6"], j1 / COMFORT["j1"], reach / COMFORT["reach"])
                cands.append((own, yd, j6, j1, reach))
            # the best few yaws, at least 20 deg apart: the plate's outline turns with it, and which one leaves the
            # most room for the rack and the holder is for the pairwise part to decide
            cands.sort(key=lambda t: -t[0])
            kept = []
            for t in cands:
                if t[0] < 0.5 * cands[0][0]:
                    break
                if all(abs((t[1] - u[1] + 180) % 360 - 180) >= 10 for u in kept):
                    kept.append(t)
            for best in kept:
                yaw, m6, way = cell.best_nest_yaw(c, STEPS, best[1])
                R = st.rotz(yaw)[:2, :2]
                out.append(dict(spot=(round(r, 3), round(th, 1)), yaw=yaw, way=way, j6=m6, j1=best[3],
                                reach=best[4], poly=rect(c, n[0], n[1], n[2], n[3], yaw),
                                seat_m=c + R @ st.MOTOR_IN_PLATE[:2], seat_c=c + R @ st.CLIP_ORIGIN[:2]))
    return out


def racks(way: int):
    out = []
    b = st.CLIP_RACK_BOXES[0]
    for r in np.arange(0.200, 0.3001, 0.005):
        for th in np.arange(-14.0, 50.1, 2.0):
            c = st.polar(r, th)
            yaw = cell.rack_yaw(c, way)
            gp = c + st.rotz(yaw)[:2, :2] @ st.CLIP_SLOTS[0][:2]
            m6 = st.window_margin(st.j6_real(gp, yaw + cell.CLIP_A, way))
            out.append(dict(spot=(round(r, 3), round(th, 1)), yaw=yaw, j6=m6, j1=j1_margin(gp), pick=gp,
                            reach=ceiling(gp) - TIP_CARRY["clip"], poly=rect(c, b[0], b[1], b[2], b[3], yaw)))
    return out


def holders(way: int):
    out = []
    for r in np.arange(0.230, 0.3451, 0.005):
        for th in np.arange(36.0, 70.1, 2.0):
            c = st.polar(r, th)
            yaw = cell.bin_yaw(c, way)
            frame = yaw + math.pi / 2
            gp = c + st.rotz(frame)[:2, :2] @ cell.HOLDER_PICK
            m6 = st.window_margin(st.j6_real(gp, yaw, way))
            out.append(dict(spot=(round(r, 3), round(th, 1)), yaw=yaw, j6=m6, j1=j1_margin(gp), pick=gp,
                            reach=ceiling(gp) - TIP_CARRY["motor"],
                            poly=rect(c, -cell.HOLDER_HALF[0], cell.HOLDER_HALF[0], -cell.HOLDER_HALF[1],
                                      cell.HOLDER_HALF[1], frame)))
    return out


def arc(p0, p1, n: int = 16) -> np.ndarray:
    """The plan-view path of a joint-space move from p0 to p1: J1 and the reach both change evenly."""
    r0, r1 = math.hypot(*p0), math.hypot(*p1)
    t0, t1 = math.atan2(p0[1], p0[0]), math.atan2(p1[1], p1[0])
    t1 = t0 + (t1 - t0 + math.pi) % (2 * math.pi) - math.pi
    u = np.linspace(0, 1, n)
    r, t = r0 + (r1 - r0) * u, t0 + (t1 - t0) * u
    return np.c_[r * np.cos(t), r * np.sin(t)]


def path_clearance(p0, p1) -> float:
    """How far (mm) the sleeves pass from the nearest keep-out box, carrying a part from p0 to p1 (m)."""
    pts = arc(p0, p1)
    best = 1e9
    for x0, y0, _, x1, y1, _ in st.REAL_KEEP_OUT.values():
        dx = np.maximum.reduce([x0 - pts[:, 0], np.zeros(len(pts)), pts[:, 0] - x1])
        dy = np.maximum.reduce([y0 - pts[:, 1], np.zeros(len(pts)), pts[:, 1] - y1])
        best = min(best, float(np.hypot(dx, dy).min()))
    return best * 1000 - SLEEVE_HALF_MM


def own_score(f) -> float:
    return min(f["j6"] / COMFORT["j6"], f["j1"] / COMFORT["j1"], f["reach"] / COMFORT["reach"])


def keep_out_gap(poly) -> float:
    return min(poly.distance(Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))
               for x0, y0, _, x1, y1, _ in st.REAL_KEEP_OUT.values()) * 1000


def search(top: int = 40, tab: str = "as drawn", j6=(-52.0, 38.0)):
    # the module's real-cell globals (keep-outs, J1 and J6 windows) and the clip's tab
    cell.configure(dict(cell.LAYOUTS["L1"], tab=tab, j6=j6))
    N = nests()
    RK = {w: racks(w) for w in (1, -1)}
    H = {w: holders(w) for w in (1, -1)}
    for f in N + RK[1] + RK[-1] + H[1] + H[-1]:
        f["own"] = own_score(f)
        f["ko"] = keep_out_gap(f["poly"])
    # drop spots that fail on their own, to keep the pairwise part small
    N = [f for f in N if f["own"] > 0 and f["ko"] > 0]
    RK = {w: [f for f in v if f["own"] > 0 and f["ko"] > 0] for w, v in RK.items()}
    H = {w: [f for f in v if f["own"] > 0 and f["ko"] > 0] for w, v in H.items()}
    best = []
    rh = {}
    for wc in (1, -1):
        for wm in (1, -1):
            if not RK[wc] or not H[wm]:
                continue
            rh[wc, wm] = np.array([[a["poly"].distance(b["poly"]) * 1000 for b in H[wm]] for a in RK[wc]])
    for n in N:
        wc, wm = n["way"]["clip"], n["way"]["motor"]
        if (wc, wm) not in rh:
            continue
        rk, hs = RK[wc], H[wm]
        g_nr = np.array([n["poly"].distance(a["poly"]) * 1000 for a in rk])
        g_nh = np.array([n["poly"].distance(b["poly"]) * 1000 for b in hs])
        # the carries: clip from the rack to its seat, motor from the holder to its seat, clear of keep-outs
        p_nr = np.array([path_clearance(a["pick"], n["seat_c"]) for a in rk])
        p_nh = np.array([path_clearance(b["pick"], n["seat_m"]) for b in hs])
        s_r = np.array([min(a["own"], a["ko"] / COMFORT["gap"]) for a in rk])
        s_h = np.array([min(b["own"], b["ko"] / COMFORT["gap"]) for b in hs])
        S = np.minimum.reduce([
            np.full((len(rk), len(hs)), min(n["own"], n["ko"] / COMFORT["gap"])),
            s_r[:, None] + 0 * s_h[None, :], s_h[None, :] + 0 * s_r[:, None],
            (g_nr / COMFORT["gap"])[:, None] + 0 * s_h[None, :], (g_nh / COMFORT["gap"])[None, :] + 0 * s_r[:, None],
            (p_nr / COMFORT["path"])[:, None] + 0 * s_h[None, :], (p_nh / COMFORT["path"])[None, :] + 0 * s_r[:, None],
            rh[wc, wm] / COMFORT["gap"]])
        flat = np.argsort(S, axis=None)[::-1][:top]
        for f in flat:
            j, k = np.unravel_index(f, S.shape)
            best.append((float(S[j, k]), n, rk[j], hs[k], float(g_nr[j]), float(g_nh[k]), float(rh[wc, wm][j, k]),
                         float(p_nr[j]), float(p_nh[k])))
    best.sort(key=lambda t: -t[0])
    picked = []
    for t in best:
        pts = [st.polar(*t[i]["spot"]) for i in (1, 2, 3)]
        if all(max(np.linalg.norm(a - b) for a, b in zip(pts, [st.polar(*u[i]["spot"]) for i in (1, 2, 3)])) > 0.015
               or abs(t[1]["yaw"] - u[1]["yaw"]) > 0.2 for u in picked):
            picked.append(t)
        if len(picked) >= top:
            break
    return picked, dict(nests=len(N), racks=sum(len(v) for v in RK.values()), holders=sum(len(v) for v in H.values()))


def describe(t) -> dict:
    s, n, r, h, g_nr, g_nh, g_rh, p_nr, p_nh = t
    worst = {"nest J6 (deg)": n["j6"], "J1 (deg)": min(n["j1"], r["j1"], h["j1"]),
             "reach (mm)": min(n["reach"], r["reach"], h["reach"]),
             "gap (mm)": min(g_nr, g_nh, g_rh, n["ko"], r["ko"], h["ko"]),
             "carry path past keep-outs (mm)": min(p_nr, p_nh)}
    return {"score": round(s, 3),
            "spots": {"nest": n["spot"], "clip rack": r["spot"], "motor bin": h["spot"]},
            "yaw_deg": {"nest": round(math.degrees(n["yaw"]), 2), "clip rack": round(math.degrees(r["yaw"]), 1),
                        "motor holder": round(math.degrees(h["yaw"] + math.pi / 2), 1)},
            "margins": {k: round(v, 1) for k, v in worst.items()},
            "detail": {"nest": {k: round(n[k], 1) for k in ("j6", "j1", "reach", "ko")},
                       "clip rack": {k: round(r[k], 1) for k in ("j6", "j1", "reach", "ko")},
                       "motor holder": {k: round(h[k], 1) for k in ("j6", "j1", "reach", "ko")},
                       "gaps_mm": {"nest/rack": round(g_nr, 1), "nest/holder": round(g_nh, 1),
                                   "rack/holder": round(g_rh, 1)},
                       "carry_clear_of_keep_outs_mm": {"clip": round(p_nr, 1), "motor": round(p_nh, 1)}}}


def chosen(path) -> tuple[dict, dict]:
    """The best layout a search ran in MuJoCo without a failure, a contact or an overlap: (its ranked row, the
    layout dict cell.configure takes)."""
    s = json.loads(pathlib.Path(path).read_text())
    clean = [r for r in s["simulated"] if r.get("ok") and not r.get("contacts_mm") and not r.get("overlaps")]
    row = clean[0]["search"] if clean else s["ranked"][0]
    layout = dict(spots=dict(row["spots"]), steps=STEPS, z_safe=0.1, tab=s.get("tab", "as drawn"),
                  j6=tuple(s.get("j6_window_deg", (-52.0, 38.0))), nest_yaw=row["yaw_deg"]["nest"])
    return row, layout


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", type=int, default=6, help="how many of the best layouts to run in MuJoCo")
    ap.add_argument("--tab", default="as drawn", choices=("as drawn", "turned"), help="the clip's grip tab")
    ap.add_argument("--j6-max", type=float, default=38.0, help="the top of J6's window (PR #83: 38)")
    ap.add_argument("--out", default=str(OUT / "search.json"))
    a = ap.parse_args()
    t0 = time.time()
    j6 = (-52.0, a.j6_max)
    picked, counts = search(tab=a.tab, j6=j6)
    print(f"search: {counts}, {time.time() - t0:.0f} s", flush=True)
    rows = [describe(t) for t in picked]
    for row in rows[:10]:
        print(json.dumps({k: row[k] for k in ("score", "spots", "margins")}), flush=True)
    sims = []
    for i, row in enumerate(rows[:a.sim]):
        key = f"S{i}"
        cell.LAYOUTS[key] = dict(name=f"search #{i}", spots=dict(row["spots"]), steps=STEPS, z_safe=0.1,
                                 tab=a.tab, j6=j6, nest_yaw=row["yaw_deg"]["nest"])
        res, _ = cell.run(key, "as modelled")
        res["search"] = row
        sims.append(res)
        print(json.dumps({k: res.get(k) for k in ("layout", "ok", "error", "overlaps", "seated", "joints_real_deg",
                                                  "arm_time_s", "wall_s")}), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    pathlib.Path(a.out).write_text(json.dumps({"_method": __doc__, "tab": a.tab, "j6_window_deg": j6,
                                               "comfort": COMFORT, "counts": counts, "ranked": rows,
                                               "simulated": sims}, indent=1))


if __name__ == "__main__":
    main()
