"""Monday's deck, drawn (#94): where each fixture goes on the table, in PR #83's arm frame, with the limits that put
it there, and a 1:1 paper template to lay the fixtures out by.

    python monday/deck.py --search monday/layout/search.json --name as-drawn   # its best clean layout

Writes monday/layout/deck-<name>.png (the plan view with the reach ring, J1's window and the keep-out boxes) and
monday/layout/template-<name>.pdf: one page at 1:1 (print it at "actual size", tiled if the printer needs to; the
100 mm bar checks the scale). The template's origin is the arm's axis and its x axis points along J1 = 0.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cell                                    # noqa: E402
import animate_station as st                   # noqa: E402
import matplotlib                              # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt                # noqa: E402
from matplotlib.patches import Polygon as MPoly, Wedge, Circle   # noqa: E402

OUT = HERE / "layout"
REACH = json.loads((HERE / "reach.json").read_text())
FIX_COL = {"nest": "#2b6cb0", "clip rack": "#2f855a", "motor holder": "#b7791f"}


def ring(need_mm: float, key: str = "lab sleeves, 162 mm, tilted 0 deg") -> tuple[float, float]:
    """The distances (m) between which the sleeves' ends can rise to need_mm, pointing straight down."""
    r = np.array(REACH["r_mm"])
    c = np.array(REACH["ceiling_mm"][key])
    ok = r[c >= need_mm]
    return (ok.min() / 1000, ok.max() / 1000) if len(ok) else (0.0, 0.0)


def points() -> dict:
    """Where the fingers pick and place (world, m)."""
    Rn = st.rotz(st.NEST_YAW)
    nest3 = np.r_[st.NEST, 0.0]
    return {"motor pick": st.BIN_SLOTS[0][:2],
            "clip pick": (np.r_[st.CLIP_RACK, 0.0] + st.rotz(st.CLIP_RACK_YAW) @ st.CLIP_SLOTS[0])[:2],
            "motor seat": (nest3 + Rn @ st.MOTOR_IN_PLATE)[:2],
            "clip seat": (nest3 + Rn @ st.CLIP_ORIGIN)[:2]}


def draw(ax, fp: dict, title: str, template: bool = False) -> None:
    lo, hi = ring(81.5)
    lo2, hi2 = ring(72.5)
    j1a, j1b = st.REAL_J1
    if not template:
        ax.add_patch(Wedge((0, 0), hi2 * 1000, j1a, j1b, width=(hi2 - lo2) * 1000, color="#fbd38d", alpha=0.25, lw=0))
        ax.add_patch(Wedge((0, 0), hi * 1000, j1a, j1b, width=(hi - lo) * 1000, color="#9ae6b4", alpha=0.35, lw=0))
    for a in (j1a, j1b):
        ax.plot([0, 560 * math.cos(math.radians(a))], [0, 560 * math.sin(math.radians(a))], color="0.4", lw=0.8,
                ls="--")
        ax.text(480 * math.cos(math.radians(a)), 480 * math.sin(math.radians(a)), f" J1 {a:+.0f}°", fontsize=7,
                color="0.3")
    ax.add_patch(Circle((0, 0), 60, fill=False, color="0.2", lw=1.0))
    ax.plot([-80, 80], [0, 0], color="0.2", lw=0.6)
    ax.plot([0, 0], [-80, 80], color="0.2", lw=0.6)
    ax.annotate("", xy=(140, 0), xytext=(62, 0), arrowprops=dict(arrowstyle="->", color="0.2", lw=1))
    ax.text(70, 6, "x (J1 = 0)", fontsize=7)
    ax.text(-58, -76, "arm's axis", fontsize=7)
    for name, poly in fp.items():
        xy = np.array(poly.exterior.coords) * 1000
        if name.startswith("keep-out"):
            ax.add_patch(MPoly(xy, closed=True, fill=not template, color="#feb2b2", alpha=0.35 if not template else 1,
                               hatch="///", ec="#c53030", lw=0.8))
            cx, cy = np.clip(xy[:, 0], -150, 560).mean(), np.clip(xy[:, 1], -260, 460).mean()
            ax.text(cx, cy, name.replace("keep-out: ", "keep out:\n"), fontsize=7, ha="center", color="#9b2c2c")
            continue
        if name not in FIX_COL:
            continue
        ax.add_patch(MPoly(xy, closed=True, fill=False, ec=FIX_COL[name], lw=1.6))
        c = np.array(poly.centroid.coords[0]) * 1000
        ax.plot(*c, "+", color=FIX_COL[name], ms=14, mew=1.2)
        yaw = {"nest": st.NEST_YAW, "clip rack": st.CLIP_RACK_YAW, "motor holder": st.BIN_FRAME_YAW}[name]
        ax.plot([c[0], c[0] + 40 * math.cos(yaw)], [c[1], c[1] + 40 * math.sin(yaw)], color=FIX_COL[name], lw=1.2)
        lab = f"{name}\n({c[0]:.0f}, {c[1]:.0f}) mm\nits x at {math.degrees(yaw) % 360:.1f}°"
        ax.text(c[0] + 8, c[1] - 30, lab, fontsize=7, color=FIX_COL[name])
        if name == "motor holder":
            # which way round the motor lies (iterations/motor-lead): its shaft to the holder's -x, and its leads
            # out of the holder's +y side, near the back end, which is the side away from the arm on every deck
            u, v = np.array([math.cos(yaw), math.sin(yaw)]), np.array([-math.sin(yaw), math.cos(yaw)])
            mid = c + (cell.HOLDER_PICK[0] * u + cell.HOLDER_PICK[1] * v) * 1000
            L, W = st.MOTOR_L * 1000, st.MOTOR_W * 1000
            front, lead = mid - L / 2 * u, mid + (L / 2 - 4.4) * u + (W / 2 + 4) * v
            ax.annotate("", xy=front - 28 * u, xytext=front - 6 * u,
                        arrowprops=dict(arrowstyle="-|>", color=FIX_COL[name], lw=1.2))
            ax.text(*(front - 34 * u), "shaft", fontsize=7, color=FIX_COL[name], ha="center", va="center")
            ax.annotate("", xy=lead + 32 * v, xytext=lead, arrowprops=dict(arrowstyle="-|>", color="#b45309", lw=1.4))
            ax.text(*(lead + 40 * v), "leads", fontsize=7, color="#b45309", ha="center", va="center")
    for k, p in points().items():
        ax.plot(p[0] * 1000, p[1] * 1000, "o", ms=4, mfc="white", mec="k", mew=0.8)
        if not template:
            ax.text(p[0] * 1000 + 4, p[1] * 1000 + 4, k, fontsize=6)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=9)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--search", default=str(OUT / "search.json"))
    ap.add_argument("--name", default=None)
    a = ap.parse_args()
    import layout_search as ls
    row, layout = ls.chosen(a.search)
    tab, j6 = layout["tab"], layout["j6"]
    cell.configure(layout)
    fp = cell.footprints()
    fp.pop("tray", None)
    fp.pop("outbox", None)
    name = a.name or pathlib.Path(a.search).stem.replace("search", "monday").strip("-")
    m = row["margins"]
    title = (f"Monday deck ({name}; clip tab {tab}, J6 window {j6[0]:+.0f}..{j6[1]:+.0f}°). Worst margins: J6 at the "
             f"nest {m['nest J6 (deg)']}°, J1 {m['J1 (deg)']}°, reach {m['reach (mm)']} mm, gap {m['gap (mm)']} mm,\n"
             f"carries {m.get('carry path past keep-outs (mm)', '?')} mm clear of keep-outs. "
             f"Green: the lab sleeves can carry a clip (tips 81.5 mm up). Amber: a motor (72.5 mm). Arm frame, mm.")
    fig, ax = plt.subplots(figsize=(9, 8.2))
    draw(ax, fp, title)
    ax.set_xlim(-150, 560)
    ax.set_ylim(-260, 460)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    OUT.mkdir(exist_ok=True)
    fig.savefig(OUT / f"deck-{name}.png", dpi=120)
    plt.close(fig)
    # the template, 1:1: the figure's size in inches is the table's in mm / 25.4
    x0, x1, y0, y1 = -110, 380, -60, 420
    fig = plt.figure(figsize=((x1 - x0) / 25.4, (y1 - y0) / 25.4))
    ax = fig.add_axes((0, 0, 1, 1))
    draw(ax, fp, "", template=True)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.axis("off")
    ax.plot([x0 + 20, x0 + 120], [y0 + 20, y0 + 20], color="k", lw=2)
    ax.text(x0 + 20, y0 + 25, "100 mm: check this with a ruler before using the sheet", fontsize=9)
    ax.text(x0 + 20, y1 - 20, f"#94 Monday deck, {name}. Put the arm's axis on the + at (0, 0) and the x line along "
                              f"J1 = 0.\nEach fixture's + is its centre, and its short line its own x. Units mm.",
            fontsize=10, va="top")
    fig.savefig(OUT / f"template-{name}.pdf")
    plt.close(fig)
    # where PR #114's teaching starts (clip_settings.py, read by its poses.places()): the middle of the wall's top and
    # the first clip's cap in the rack, each with the line the fingers close along (deg, arm frame): the motor's
    # axis for the clip as drawn, along the wall for the turned tab
    Rn, Rr = st.rotz(st.NEST_YAW), st.rotz(st.CLIP_RACK_YAW)
    wall = np.r_[st.NEST, 0.0] + Rn @ st.CLIP_ORIGIN
    cap = np.r_[st.CLIP_RACK, 0.0] + Rr @ st.CLIP_SLOTS[0]
    deg = lambda a: round((math.degrees(a) + 180) % 360 - 180, 1)          # noqa: E731
    a = cell.CLIP_A
    pr114 = {"WALL_EXPECTED": [round(wall[0] * 1000, 1), round(wall[1] * 1000, 1), deg(st.NEST_YAW + a)],
             "WALL_BASE_MM": round(st.NEST_H * 1000, 2),
             "RACK_EXPECTED": [round(cap[0] * 1000, 1), round(cap[1] * 1000, 1), deg(st.CLIP_RACK_YAW + a)],
             "RACK_CAP_MM": round(st.CLIP_RACK_H * 1000, 2),
             # PR #114's run starts its slow last SLOW_LAST_MM (10) at the let-go + 10 = 91 mm, above the 88 mm travel
             # height, so it climbs 3 mm first, where J5 is 0.25 deg/mm higher: A's plan fails on that (69.2 deg) and
             # C's passes by 0.14 deg. PR #114 keeps the let-go 5 mm under the travel height, so 5 never climbs
             "SLOW_LAST_MM": 5.0}
    if tab != "turned" and j6[1] <= 38.0:  # A: the clip as drawn, in PR #83's J6 window (not B's +60)
        # A's let-go, about 197 mm out, has 0.04 deg of J5 left at 88 mm in PR #114's dry run, 0.29 at 87
        pr114["TRAVEL_Z_MM"] = 87.0
    if tab == "turned":
        # the fingers hold the fin through the press, and PR #114's code takes CLIP_TAB_MM[1] as the thickness they
        # close on: the fin's 6 mm along the wall; [0] is its 16 mm along the fingers' faces. Its let-go step moves
        # the gripper's target to the reading plus EASE_MM: 0 would leave the target on the fin (about 41 mm) and stop
        # the squeeze, so -22 puts it 22 mm past the fin, like GRIP_CLOSE_TO_MM (30), and it squeezes on
        pr114.update({"EASE_MM": -22.0, "CLIP_TAB_MM": [16.0, 6.0, 12.0]})
    info = {"name": name, "tab": tab, "j6_window_deg": list(j6), "spots": row["spots"], "margins": m,
            "centres_mm": {k: [round(v * 1000) for v in fp[k].centroid.coords[0]] for k in FIX_COL},
            "fixture_x_deg": {"nest": deg(st.NEST_YAW), "clip rack": deg(st.CLIP_RACK_YAW),
                              "motor holder": deg(st.BIN_FRAME_YAW)},
            "pick_place_mm": {k: [round(v * 1000, 1) for v in p] for k, p in points().items()},
            "pr114_clip_settings": pr114}
    (OUT / f"deck-{name}.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


if __name__ == "__main__":
    main()
