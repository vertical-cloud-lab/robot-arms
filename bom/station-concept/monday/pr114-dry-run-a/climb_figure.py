"""The climb before the let-go, as a figure (#94): TCP height and J5 along PR #114's run from the end of the carry to
the let-go pose, from the dry runs' saved poses, at PR #114's defaults and with SLOW_LAST_MM = 5.

    python climb_figure.py "<copy of PR #114's Doser Assembly folder>" <A's poses.json> <C's poses.json>

Nothing here talks to an arm: PR #114's modules are only imported, and its plan is built with the checks off (as in
j5_along_paths.py) so that the failing plan can be drawn too.
"""
import math
import os
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
folder, a_json, c_json = (os.path.abspath(v) for v in sys.argv[1:4])  # before the chdir, so relative paths work
os.chdir(folder)
sys.path.insert(0, folder)
import clip_step as CS  # noqa: E402  (PR #114)
from clip_step import C, P, S, UD  # noqa: E402

INK, INK2, CRIT = "#191919", "#666666", "#dc3c3d"
CASES = [  # (label, poses, SLOW_LAST_MM, TRAVEL_Z_MM, colour)
    ("A, PR #114's defaults (SLOW_LAST_MM 10, travel 88 mm)", a_json, 10.0, 88.0, "#257de0"),
    ("C, PR #114's defaults", c_json, 10.0, 88.0, "#00b894"),
    ("A, SLOW_LAST_MM 5 and travel 87 mm", a_json, 5.0, 87.0, "#f47230"),
]
CARRY_TAIL = 15  # mm of the carry shown before the way down


def path_of(poses_json, slow, travel):
    C.SLOW_LAST_MM, C.TRAVEL_Z_MM = slow, travel
    ready = UD.level([0.0, S.READY_LIFT_DEG, -S.READY_LIFT_DEG, S.J4_DEG, 24.0, S.PARK_J6_DEG])
    check_path = P.check_path
    P.check_path = lambda *a, **k: None
    plan = CS.Plan(P.Poses(poses_json), ready)
    P.check_path = check_path
    qs = plan.carry[-CARRY_TAIL - 1:] + plan.down_rel[1:] + plan.onto_rel[1:]
    pts = [P.tcp(q) for q in qs]
    d = [0.0]
    for p0, p1 in zip(pts, pts[1:]):
        d.append(d[-1] + math.dist(p0, p1))
    d = [v - d[CARRY_TAIL] for v in d]  # 0 where the carry ends over the wall
    return d, [p[2] for p in pts], [q[4] for q in qs]


fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.0, 6.4), sharex=True, gridspec_kw={"hspace": 0.12})
for label, pj, slow, travel, col in CASES:
    d, z, j5 = path_of(pj, slow, travel)
    # A's and C's heights are the same at the defaults: C's dashed over A's, so both show
    ax1.plot(d, z, color=col, lw=2, label=label, solid_capstyle="round",
             ls=(0, (4, 3)) if col == "#00b894" else "-", zorder=3 if col == "#00b894" else 2)
    ax2.plot(d, j5, color=col, lw=2, label=label, solid_capstyle="round")
    ax2.annotate({"#257de0": "A, defaults", "#00b894": "C, defaults", "#f47230": "A, fixed"}[col], (d[-1], j5[-1]),
                 xytext=(6, -3), textcoords="offset points", color=INK, fontsize=8.5)
    i = max(range(len(j5)), key=j5.__getitem__)
    ax2.plot([d[i]], [j5[i]], "o", ms=8, color=col, mec="white", mew=2, zorder=5)
    ax2.annotate(f"{j5[i]:.2f}°", (d[i], j5[i]), xytext=(8, 4 if col != "#00b894" else -14),
                 textcoords="offset points", color=INK, fontsize=9)
    ax1.annotate(f"{z[i]:.1f} mm" if z[i] > travel + 0.5 else "", (d[i], z[i]), xytext=(8, 2),
                 textcoords="offset points", color=INK, fontsize=9)
ax2.axhline(C.J5_MAX_DEG, color=CRIT, lw=1.2, ls="--")
ax2.text(-CARRY_TAIL + 0.3, C.J5_MAX_DEG + 0.04, "J5_MAX_DEG, 69°: no plan over it", color=CRIT,
         fontsize=9, va="bottom")
ax1.axhline(88.0, color=INK2, lw=0.8, ls=":")
ax1.text(-CARRY_TAIL + 0.3, 88.15, "travel height, 88 mm", color=INK2, fontsize=8.5, va="bottom")
ax1.axvline(0, color=INK2, lw=0.8)
ax2.axvline(0, color=INK2, lw=0.8)
ax1.text(-0.4, 89.4, "the carry ends over the wall;\nthe way down starts", color=INK2, fontsize=8.5, ha="right",
         va="bottom")
ax1.text(6.0, 89.6, "A and C at PR #114's defaults\n(the same heights)", color=INK, fontsize=8.5, va="bottom")
ax1.text(-14.6, 86.75, "A, SLOW_LAST_MM 5, travel 87 mm", color=INK, fontsize=8.5, va="top")
ax1.set_ylabel("TCP height (mm)", color=INK)
ax2.set_ylabel("J5 (°)", color=INK)
ax2.set_xlabel("distance along the run's path (mm), from the end of the carry", color=INK)
ax1.set_title("PR #114's run climbs 3 mm before the let-go: its slow last 10 mm start at the let-go + 10 mm",
              color=INK, fontsize=10.5, loc="left")
ax2.legend(loc="lower left", fontsize=8.5, frameon=False)
ax2.set_xlim(right=17.5)
for ax in (ax1, ax2):
    ax.grid(True, color="#e6e6e6", lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(INK2)
    ax.tick_params(colors=INK2, labelsize=9)
fig.savefig(HERE / "climb.png", dpi=130, bbox_inches="tight")
print("wrote", HERE / "climb.png")
