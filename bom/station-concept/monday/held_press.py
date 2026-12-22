"""The turned clip pressed on while the fingers still hold it (#94): MuJoCo, with clip_press.py's snap-fit model.

Version C turns the clip's tab into a fin along the wall, and the fingers close on the fin along the wall. PR #114
runs it with EASE_MM = -22, so the fingers keep squeezing the fin all the way down instead of easing off it first
(0 would move the gripper's target onto the fin and stop the squeeze: monday/README.md).
clip_press.py checked the drawn clip let go between eased fingers. There the clip is free, so the lead-ins can
centre it. Held, the hand has to move to centre it. This checks how far off the hand can be and the clip still
go on, and how hard the arm then pushes.

The wall and the clip are clip_press.py's. The legs are on sprung hinges, as stiff as the printed 14 x 1.2 mm PETG
cantilevers. The barbs, the wall's top with its channels, grooves and 45-degree lead-ins, the tongue's lead-in and
the motor's top under the tongue are all from the CAD. The clip is free, and its tab is cell.set_tab("turned")'s
fin. The hand holds it on springs and goes from the let-go pose (legs 0.1 mm over the wall) straight down PR
#114's PRESS_MM = 15.7 mm at its 3 mm/s. It holds for 0.1 s, then the fingers open:

- Along the wall, the fingers' closing line: the arm's stiffness k. Two fingers that close together can't give
  along that line.
- Across the wall and up, along the sleeves' faces: the arm's k across, and 30 N/mm up (insertion.py's 3k at
  k = 10 N/mm, for every k; a few runs at 6 N/mm show what a softer arm does to the press). The clip slips in the
  fingers once the grip's friction is passed (2 x 0.3 x 16 N = 9.6 N, PR #114's grip).
- Up, the slip stops after 1.0 mm (PR #114's FINGERTIP_OVER_CAP_MM). There the sleeves' tips reach the cap and push
  it directly, up to 20 N (clip_press.py's PRESS_MAX).
- Turning: the wrist, 20 N m/rad. Tipping toward or away from the motor turns the fin in its own plane between the
  sleeves, so only the grip's friction holds it: about 0.05 N m, from 0.3 x 16 N on each side at a 5 mm mean
  radius. Once the tips are on the cap, they hold it flat.

Went on: seated (the barbs snapped in), within 0.5 mm of its place and 2 degrees of square, after the fingers open.

    MUJOCO_GL=egl python monday/held_press.py           # about 20 min on 4 cores: insertion/held_press.{json,png}
    MUJOCO_GL=egl python monday/held_press.py --grippy     # 3 min: the failures again, sleeve faces at friction 0.6
    MUJOCO_GL=egl python monday/held_press.py --friction   # 4 min: k 10's window edges, the clip on the wall at 0.2, 0.5
    MUJOCO_GL=egl python monday/held_press.py --one 0.5 0 10
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
import multiprocessing
import os
import pathlib
import sys
import time

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import animate_station as st  # noqa: E402
import clip_press as cp  # noqa: E402
import mujoco  # noqa: E402

OUT = HERE / "insertion"
GRIP_N, MU_GRIP = 16.0, 0.3
F_SLIP = 2 * MU_GRIP * GRIP_N           # 9.6 N along the sleeves' faces
TIP_GAP = 0.001                         # PR #114's FINGERTIP_OVER_CAP_MM
PRESS_MM = 0.0157                       # PR #114's PRESS_MM: legs 14 + gap 0.1 + tips 1.0 + 0.6 past seated
V = 0.003                               # PR #114's PRESS_MM_S
HOLD, SETTLE = 0.1, 0.1
PRESS_MAX = cp.PRESS_MAX                # 20 N
KZ = 30.0                               # N/mm: the arm up and down (insertion.py's 3k, at k = 10)
KR = 20.0                               # the wrist, N m/rad
TAU_ROLL = GRIP_N * 0.011               # tipping along the wall: the grip's pressure moves to the patch's edge
TAU_YAW = GRIP_N * 0.016
TIPS_HALF = 0.008                       # the tips on the cap and tongue: half their 16 mm, against tipping
FIN = (st.BORE[0] - 0.003, st.BORE[0] + 0.003, st.WALL["y0"], st.WALL["y1"] + 0.010,
       st.WALL["z1"] + st.CLIP_BAR, st.WALL["z1"] + st.CLIP_BAR + st.TAB_H)    # cell.set_tab("turned")


def turn_tab() -> None:
    """The clip's tab becomes the turned fin (6 mm along the wall, over the cap and the tongue, 12 mm tall)."""
    o = st.CLIP_ORIGIN
    st.CLIP_PARTS["tab"] = FIN
    st.CLIP_BOXES["tab"] = (FIN[0] - o[0], FIN[1] - o[0], FIN[2] - o[1], FIN[3] - o[1], FIN[4] - o[2], FIN[5] - o[2])


def run(dx: float, dy: float, k_n_mm: float, kz_n_mm: float = KZ, mu_grip: float = MU_GRIP, mu: float = cp.MU,
        v: float = V, trace: bool = False) -> dict:
    """The hand dx along the wall and dy across it (+: toward the motor) off the clip's place, arm stiffness k
    across and kz up."""
    turn_tab()
    m = mujoco.MjModel.from_xml_string(cp.model_xml(cp.MATERIALS["PETG"], mu, free=True, lift=cp.LET_GO,
                                                    motor="fixed"))
    d = mujoco.MjData(m)
    ja, jv, b = m.joint("clip").qposadr[0], m.joint("clip").dofadr[0], m.body("clip").id
    mass = float(m.body_subtreemass[b])
    z0 = cp.Z1 + cp.LET_GO
    d.qpos[ja:ja + 3] = (cp.BX + dx, cp.YC + dy, z0)
    mujoco.mj_forward(m, d)
    assert d.ncon == 0, f"started inside the wall: {d.ncon} contacts"
    k = k_n_mm * 1000.0
    K = np.array([k, k, kz_n_mm * 1000.0])
    f_slip = 2 * mu_grip * GRIP_N                    # 9.6 N at PR #114's grip and friction 0.3
    tau_pitch = f_slip * 0.005
    C = 2 * 0.7 * np.sqrt(K * mass * 20)            # damped as if the hand's mass were 20 times the clip's
    g = np.array([0.0, 0.0, mass * 9.81])
    o = st.CLIP_ORIGIN
    r_grip = np.array([0.0, (FIN[2] + FIN[3]) / 2 - o[1], FIN[4] + TIP_GAP + (FIN[5] - FIN[4] - TIP_GAP) / 2 - o[2]])
    r_tips = np.array([0.0, r_grip[1], FIN[4] - o[2]])
    slip = np.zeros(3)                               # how far the clip has slid in the fingers
    rslip = 0.0                                      # how far it has turned in them, toward the motor
    tips_on, snapped_push = False, None
    n_press, n_all = int(PRESS_MM / v / cp.DT), int((PRESS_MM / v + HOLD) / cp.DT)
    most = {"push": 0.0, "side": 0.0, "across": 0.0, "tilt": 0.0, "pitch": 0.0}
    rows = []
    for i in range(n_all):
        s = min(v * i * cp.DT, PRESS_MM)
        hand = np.array([cp.BX + dx, cp.YC + dy, z0 - s])
        vt = np.array([0.0, 0.0, -v if i < n_press else 0.0])
        p, vel = d.qpos[ja:ja + 3], d.qvel[jv:jv + 3]
        F = K * (hand + slip - p) + C * (vt - vel) + g
        if not tips_on:                              # the grip's friction, along the sleeves' faces (y, z)
            n = math.hypot(F[1], F[2])
            if n > f_slip:
                Fc = np.array([F[1], F[2]]) * f_slip / n
                slip[1:] += (Fc - F[1:]) / K[1:]
                F[1:] = Fc
                if slip[2] >= TIP_GAP:
                    tips_on, slip[2] = True, TIP_GAP
        push = max(0.0, -(F[2] - g[2]))
        if tips_on:
            lim = f_slip + cp.MU_TIP * push           # across: the grip and the tips' friction on the cap
            if abs(F[1]) > lim:
                Fc = math.copysign(lim, F[1])
                slip[1] += (Fc - F[1]) / K[1]
                F[1] = Fc
        if push > PRESS_MAX:                         # the arm stalls
            F[2] = g[2] - PRESS_MAX
            push = PRESS_MAX
        q = d.qpos[ja + 3:ja + 7]
        rv = 2.0 * math.copysign(1.0, q[0]) * q[1:]
        w = d.qvel[jv + 3:jv + 6]
        tau = -KR * rv - 0.02 * w
        tau[0] += KR * rslip
        lim_p = tau_pitch + (push * TIPS_HALF if tips_on else 0.0)
        if abs(tau[0]) > lim_p:                      # the fin turns between the sleeves
            tc = math.copysign(lim_p, tau[0])
            rslip += (tc - tau[0]) / KR
            tau[0] = tc
        tau[1] = max(-TAU_ROLL, min(TAU_ROLL, tau[1]))
        tau[2] = max(-TAU_YAW, min(TAU_YAW, tau[2]))
        R = d.xmat[b].reshape(3, 3)
        at = d.xpos[b] + R @ (r_tips if tips_on else r_grip)
        d.xfrc_applied[b, :3] = F
        d.xfrc_applied[b, 3:] = tau + np.cross(at - d.xipos[b], F)
        mujoco.mj_step(m, d)
        h = d.qpos[ja + 2] - cp.Z1
        if snapped_push is None and h < cp.SEATED:
            snapped_push = round(most["push"], 1)
        if snapped_push is None:
            most["push"] = max(most["push"], push)
        most["side"] = max(most["side"], abs(F[0]))
        most["across"] = max(most["across"], abs(F[1]))
        if i % 20:
            continue
        tilt = cp.tilt_of(d.qpos[ja + 3:ja + 7])
        most["tilt"] = max(most["tilt"], tilt)
        pitch = -math.degrees(2.0 * math.copysign(1.0, d.qpos[ja + 3]) * d.qpos[ja + 4])   # +: tongue down
        most["pitch"] = pitch if abs(pitch) > abs(most["pitch"]) else most["pitch"]
        if trace and i % 500 == 0:
            rows.append((round(i * cp.DT, 4), round(h * 1000, 3), round((d.qpos[ja] - cp.BX) * 1000, 3),
                         round((d.qpos[ja + 1] - cp.YC) * 1000, 3), round(push, 2), round(float(F[0]), 2),
                         round(tilt, 2), round(slip[2] * 1000, 3)))
        if not np.isfinite(d.qpos[ja:ja + 7]).all():  # checked every 20 steps
            return {"dx_mm": round(dx * 1000, 2), "dy_mm": round(dy * 1000, 2), "k_n_mm": k_n_mm, "went_on": False,
                    "why": "diverged"}
    h_end_press = (d.qpos[ja + 2] - cp.Z1) * 1000
    d.xfrc_applied[b, :] = 0.0                       # the fingers open
    for _ in range(int(SETTLE / cp.DT)):
        mujoco.mj_step(m, d)
    q = d.qpos[ja:ja + 7]
    h, side, across, tilt = (q[2] - cp.Z1) * 1000, (q[0] - cp.BX) * 1000, (q[1] - cp.YC) * 1000, cp.tilt_of(q[3:])
    on = -0.5 < h < cp.SEATED * 1000 and max(abs(side), abs(across)) < 0.5 and tilt < 2.0
    out = {"dx_mm": round(dx * 1000, 2), "dy_mm": round(dy * 1000, 2), "k_n_mm": k_n_mm, "kz_n_mm": kz_n_mm,
           "mu_grip": mu_grip, "mu": mu,
           "went_on": bool(on), "height_left_mm": round(h, 2), "height_at_press_bottom_mm": round(h_end_press, 2),
           "end_along_mm": round(side, 2), "end_across_mm": round(across, 2), "end_tilt_deg": round(tilt, 2),
           "most_tilt_deg": round(most["tilt"], 2), "most_pitch_tongue_down_deg": round(most["pitch"], 2),
           "most_push_before_snap_N": round(most["push"], 1),
           "snapped": snapped_push is not None, "tips_reached_cap": tips_on,
           "arm_side_load_N": round(most["side"], 1), "most_across_N": round(most["across"], 1),
           "slid_up_in_fingers_mm": round(slip[2] * 1000, 2), "slid_across_in_fingers_mm": round(slip[1] * 1000, 2),
           "turned_in_fingers_deg": round(math.degrees(rslip), 2), "clip_mass_g": round(mass * 1000, 2)}
    if trace:
        out["trace"] = rows
    return out


def figure(res: dict, path: pathlib.Path) -> None:
    """Where the held clip goes on (one map per arm stiffness) and the push it takes along the wall."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    GOOD, BAD = "#0aac23", "#dc3c3d"
    SERIES = ["#257de0", "#f47230", "#00b894"]
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.titlesize": 10, "axes.titleweight": "bold"})
    fig, ax = plt.subplots(1, 4, figsize=(15.5, 4.5), gridspec_kw={"width_ratios": [1, 1, 1, 1.25]})
    main_rows = [r for r in res["runs"] if r.get("kz_n_mm", KZ) == KZ]
    for a, k in zip(ax[:3], KS):
        for r in (r for r in main_rows if r["k_n_mm"] == k):
            ok = r["went_on"]
            a.scatter(r["dx_mm"], r["dy_mm"], s=52, marker="o" if ok else "X", color=GOOD if ok else BAD,
                      edgecolor="white", linewidth=1.5 if ok else 1.0, zorder=3)
        a.axhline(0, color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
        a.set_xlim(-0.25, max(DX) + 0.25)
        a.set_ylim(min(DY) - 0.15, max(DY) + 0.15)
        a.set_xticks(DX)
        a.set_yticks(DY)
        a.set_xlabel("hand off along the wall (mm)")
        a.set_title(f"k = {k:g} N/mm sideways", loc="left")
        a.grid(color=GRID, lw=0.8, zorder=0)
        a.set_axisbelow(True)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
    ax[0].set_ylabel("hand off across the wall (mm; + toward the motor)")
    h1 = ax[0].scatter([], [], s=52, marker="o", color=GOOD, edgecolor="white", label="goes on, square")
    h2 = ax[0].scatter([], [], s=52, marker="X", color=BAD, edgecolor="white",
                       label="doesn't: stuck on the wall's top or wedged before the snap")
    fig.legend(handles=[h1, h2], loc="lower left", bbox_to_anchor=(0.04, 0.06), frameon=False, ncol=2,
               fontsize=8.5)
    a = ax[3]
    for i, k in enumerate(KS):
        rows = sorted([r for r in main_rows if r["k_n_mm"] == k and r["dy_mm"] == 0], key=lambda r: r["dx_mm"])
        x, y = [r["dx_mm"] for r in rows], [r["most_push_before_snap_N"] for r in rows]
        a.plot(x, y, color=SERIES[i], lw=2, zorder=2, label=f"k = {k:g} N/mm")
        for r in rows:
            a.scatter(r["dx_mm"], r["most_push_before_snap_N"], s=40 if r["went_on"] else 46,
                      marker="o" if r["went_on"] else "X", color=SERIES[i], edgecolor="white",
                      linewidth=1.5 if r["went_on"] else 1.0, zorder=3)
    a.axhline(F_SLIP, color=INK2, lw=1, ls=(0, (4, 3)))
    a.text(0.02, F_SLIP + 0.4, f"{F_SLIP:.1f} N: the clip slides up in the fingers, then the tips push", fontsize=8,
           color=INK2)
    a.axhline(PRESS_MAX, color=INK2, lw=1, ls=(0, (1, 2)))
    a.text(0.02, PRESS_MAX - 1.4, f"{PRESS_MAX:.0f} N: the most the press pushes here", fontsize=8, color=INK2)
    a.legend(loc="upper left", bbox_to_anchor=(0.0, 0.83), frameon=False, fontsize=8)
    a.set_xlim(-0.1, max(DX) + 0.1)
    a.set_ylim(0, 22)
    a.set_xticks(DX)
    a.set_xlabel("hand off along the wall (mm), centred across")
    a.set_ylabel("most push before the barbs snap in (N)")
    a.set_title("The push it takes", loc="left")
    a.grid(color=GRID, lw=0.8)
    a.set_axisbelow(True)
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)
    fig.text(0.01, 0.01, "MuJoCo: clip_press.py's wall and clip (legs on sprung hinges, barbs, lead-ins, the motor under "
             "the tongue) with the turned fin, held through PR #114's press (15.7 mm at 3 mm/s) on springs: k along "
             "the wall, k across and 30 N/mm up with the grip's 9.6 N of friction. monday/held_press.py",
             fontsize=7.5, color=INK2)
    fig.subplots_adjust(left=0.05, right=0.99, bottom=0.25, top=0.92, wspace=0.28)
    fig.savefig(path, dpi=90)
    plt.close(fig)


def case(args: tuple) -> dict:
    return run(*args)


DX = (0.0, 0.5, 1.0, 1.5)                    # mirrored: the clip and the wall are symmetric along the wall
DY = (-0.5, -0.25, 0.0, 0.25, 0.5)           # +: toward the motor
KS = (2.0, 10.0, 50.0)
SOFT_Z = ((0.0, 0.0), (0.0, 0.5), (0.0, -0.5), (1.0, 0.0))   # at k 2 N/mm and 6 N/mm up
GRIPPY = ((0.0, 0.5, 10.0), (0.5, 0.5, 10.0), (1.0, 0.5, 10.0), (0.0, 0.25, 50.0), (0.0, 0.5, 50.0),
          (0.0, -0.5, 50.0), (1.0, 0.0, 50.0), (0.5, 0.25, 50.0))   # where it failed, with sleeve faces at friction 0.6
EDGES = ((0.0, 0.0), (1.0, 0.0), (0.0, 0.25), (0.0, -0.5), (1.0, 0.25), (1.0, -0.5))   # k 10's window, its corners


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--one", nargs="+", type=float, metavar="DX_MM DY_MM K_N_MM [KZ_N_MM]")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--figure", action="store_true", help="only redraw the figure from held_press.json")
    ap.add_argument("--grippy", action="store_true", help="only rerun the failures with grippier sleeve faces, "
                                                          "into held_press.json")
    ap.add_argument("--friction", action="store_true", help="only rerun k 10's window edges with the clip on the "
                                                            "wall at friction 0.2 and 0.5, into held_press.json")
    a = ap.parse_args()
    if a.friction:
        res = json.loads((OUT / "held_press.json").read_text())
        jobs = [(dx / 1000, dy / 1000, 10.0, KZ, MU_GRIP, mu) for mu in (0.2, 0.5) for dx, dy in EDGES]
        with concurrent.futures.ProcessPoolExecutor(a.workers, mp_context=multiprocessing.get_context("fork")) as ex:
            res["wall_friction_k10"] = list(ex.map(case, jobs))
        (OUT / "held_press.json").write_text(json.dumps(res, indent=1) + "\n")
        for r in res["wall_friction_k10"]:
            print({kk: r.get(kk) for kk in ("mu", "dx_mm", "dy_mm", "went_on", "height_left_mm",
                                            "most_push_before_snap_N", "turned_in_fingers_deg")})
        return
    if a.grippy:
        res = json.loads((OUT / "held_press.json").read_text())
        jobs = [(dx / 1000, dy / 1000, k, KZ, 0.6) for dx, dy, k in GRIPPY]
        with concurrent.futures.ProcessPoolExecutor(a.workers, mp_context=multiprocessing.get_context("fork")) as ex:
            res["grippy_sleeves_mu_0.6"] = list(ex.map(case, jobs))
        (OUT / "held_press.json").write_text(json.dumps(res, indent=1) + "\n")
        for r in res["grippy_sleeves_mu_0.6"]:
            print({kk: r.get(kk) for kk in ("dx_mm", "dy_mm", "k_n_mm", "went_on", "height_left_mm",
                                            "most_push_before_snap_N", "turned_in_fingers_deg")})
        return
    if a.figure:
        figure(json.loads((OUT / "held_press.json").read_text()), OUT / "held_press.png")
        return
    if a.one:
        t0 = time.time()
        r = run(a.one[0] / 1000, a.one[1] / 1000, a.one[2], *(a.one[3:4] or [KZ]), trace=True)
        tr = r.pop("trace")
        print(json.dumps(r, indent=1))
        for row in tr[:: max(1, len(tr) // 30)]:
            print(row)
        print(f"{time.time() - t0:.1f} s")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    jobs = [(dx / 1000, dy / 1000, k) for k in KS for dx in DX for dy in DY]
    jobs += [(dx / 1000, dy / 1000, 2.0, 6.0) for dx, dy in SOFT_Z]
    with concurrent.futures.ProcessPoolExecutor(a.workers, mp_context=multiprocessing.get_context("fork")) as ex:
        rows = list(ex.map(case, jobs))
    win = {}
    for k in KS:
        rk = [r for r in rows if r["k_n_mm"] == k and r["kz_n_mm"] == KZ]
        ok = [r for r in rk if r["went_on"]]
        win[f"k {k:g} N/mm"] = {
            "went on / runs": f"{len(ok)} / {len(rk)}",
            "along the wall at dy 0, went on up to (mm)": max((r["dx_mm"] for r in ok if r["dy_mm"] == 0), default=None),
            "across at dx 0, went on (mm)": sorted(r["dy_mm"] for r in ok if r["dx_mm"] == 0),
            "most push before the snap, where it went on (N)": max((r["most_push_before_snap_N"] for r in ok),
                                                                   default=None),
            "most side load on the arm, where it went on (N)": max((r["arm_side_load_N"] for r in ok), default=None)}
    win["k 2 N/mm, 6 N/mm up"] = [{kk: r.get(kk) for kk in ("dx_mm", "dy_mm", "went_on", "height_left_mm",
                                                           "most_push_before_snap_N", "tips_reached_cap")}
                                  for r in rows if r["kz_n_mm"] != KZ]
    res = {"_method": " ".join(__doc__.split("\n\n")[1:4]).replace("\n", " "), "windows": win, "runs": rows,
           "wall_s": round(time.time() - t0, 1)}
    (OUT / "held_press.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(win, indent=1))
    figure(res, OUT / "held_press.png")


if __name__ == "__main__":
    main()
