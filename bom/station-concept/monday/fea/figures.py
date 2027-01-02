#!/usr/bin/env python3
"""Figures for RESULTS.md from fea.json and ../shigley.json (#94).

    python figures.py      # writes snaps.png and pin_sleeves.png
"""
from __future__ import annotations

import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = pathlib.Path(__file__).resolve().parent
FEA = json.loads((HERE / "fea.json").read_text())
SHIG = json.loads((HERE.parent / "shigley.json").read_text())

INK, MUTED, GRID, SURF = "#191919", "#666666", "#e3e5e8", "#ffffff"
S1, S2, S3 = "#257de0", "#f47230", "#00b894"      # categorical slots 1-3 (validated all-pairs, light mode)
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
                     "ytick.color": MUTED, "axes.titlecolor": INK, "figure.facecolor": SURF, "axes.facecolor": SURF})

SNAPS = [  # label, fea key, the key of the same snap with its printed (0.21 mm) inside corner, if run
    ("Hinge cap prong (PETG)", "hinge-cap", "hinge-cap-printed-corner"),
    ("Collar clip legs (PETG)", "collar-clip", "collar-clip-printed-corner"),
    ("Motor clip legs (PETG)", "motor-clip", "motor-clip-printed-corner"),
    ("Stand pin, 13.8 mm grip (PETG)", "stand-pin-13.8", None),
    ("C-clip hooks (PLA)", "c-clip-hook", None),
    ("Servo hooks (PLA)", "servo-hook", None),
]
ITERATED = [  # label, fea.json["iterations"] key: the changed features (iterate.py), drawn under a rule
    ("Hinge cap, 0.5 mm root fillets", "hinge-cap-fillet0.5"),
    ("Hinge cap, fillets, prong 12.2 mm", "hinge-cap-long-fillet0.5"),
    ("Hinge cap, fillets, prong 13.7 mm", "hinge-cap-long3-fillet0.5"),
    ("Hinge cap, fillets, 13.7 x 2.0 mm", "hinge-cap-t2-long3-fillet0.5"),
    ("Collar clip, 0.5 mm root fillets", "collar-clip-fillet0.5"),
]


def style(ax):
    ax.grid(axis="x", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(length=0)


def snaps_figure(out: pathlib.Path):
    rows = [(lab, FEA[k], FEA.get(kc) if kc else None) for lab, k, kc in SNAPS if k in FEA and "error" not in FEA[k]]
    it = FEA.get("iterations", {})
    rows_it = [(lab, it[k], None) for lab, k in ITERATED if k in it and "peak_principal_pct" in it[k]]
    allr = rows + rows_it
    n = len(allr)
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 2.2 + 0.52 * n), gridspec_kw={"width_ratios": [1.45, 1]})
    h = 0.24
    for i, (lab, r, rc) in enumerate(allr):
        y = n - 1 - i
        cf = r["closed_form"]["root_strain_pct"]
        nom = r["bending_strain_0.5mm_or_more_from_root_pct"]
        pk = rc["peak_principal_pct"] if rc else r["peak_principal_pct"]
        a1.barh(y + h, cf, h * 0.9, color=S1, label="Cantilever formula, at the root" if i == 0 else None)
        a1.barh(y, nom, h * 0.9, color=S2, label="FE, bending strain 0.5 mm or more from the root" if i == 0 else None)
        a1.barh(y - h, pk, h * 0.9, color=S3, label="FE, peak at the root's inside corner" if i == 0 else None)
        al = r["allowable_pct"]
        for v, ls in ((al["once_pct"], "-"), (al["repeated_pct"], ":")):
            a1.plot([v, v], [y - 0.42, y + 0.42], color=INK, lw=1.4, ls=ls)
        a1.text(max(pk, al["once_pct"]) + 0.06, y, f"{pk:.2f} %", va="center", color=INK, fontsize=8)
    if rows_it:
        for ax in (a1, a2):
            ax.axhline(len(rows_it) - 0.5, color=MUTED, lw=0.8)
        a1.text(3.15, len(rows_it) - 0.62, "changed in iterate.py", ha="right", va="top", color=MUTED, fontsize=7.5)
    a1.plot([], [], color=INK, lw=1.4, ls="-", label="Allowable, one-time assembly (TDS strength / modulus)")
    a1.plot([], [], color=INK, lw=1.4, ls=":", label="Allowable, repeated assembly (60 % of that, Bayer)")
    a1.set_yticks(range(n))
    a1.set_yticklabels([r[0] for r in allr][::-1], color=INK)
    a1.set_xlabel("strain at the barb's full depth (%)")
    a1.set_title("Strain in each snap as it goes on", loc="left", fontweight="bold", fontsize=10)
    a1.legend(loc="upper center", bbox_to_anchor=(0.42, -0.17 * 6 / n), ncol=2, fontsize=7.5, frameon=False)
    a1.set_xlim(0, 3.2)
    a1.set_ylim(-0.6, n - 0.4)
    style(a1)
    for i, (lab, r, rc) in enumerate(allr):
        y = n - 1 - i
        a2.barh(y + h / 2, r["closed_form"]["push_N"], h * 0.9, color=S1, label="Cantilever formula" if i == 0 else None)
        a2.barh(y - h / 2, r["push_N"], h * 0.9, color=S2, label="FE" if i == 0 else None)
        a2.text(max(r["push_N"], r["closed_form"]["push_N"]) + 0.3, y, f"{r['push_N']:.1f} N", va="center",
                color=INK, fontsize=8)
    a2.axvline(15.0, color=INK, lw=1.4)
    a2.text(15.2, n - 0.75, "the arm's 15 N", color=INK, fontsize=8)
    a2.set_yticks(range(n))
    a2.set_yticklabels([])
    a2.set_xlabel("push to seat, 45 degree lead-in, friction 0.35 (N)")
    a2.set_title("Push to seat it", loc="left", fontweight="bold", fontsize=10)
    a2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17 * 6 / n), ncol=2, fontsize=7.5, frameon=False)
    a2.set_xlim(0, 18)
    a2.set_ylim(-0.6, n - 0.4)
    style(a2)
    fig.text(0.01, 0.01, "PETG and PLA as sliced: Bambu TDS in-layer modulus x 0.90 (bead packing, from as_printed.py); "
             "closed forms at the same modulus. fea/fea.json\nFE peaks: the hinge cap, collar clip and motor clip at the printed "
             "0.21 mm inside corner, the changed ones at their 0.5 mm fillet, the rest at a sharp corner on a 0.15 mm "
             "mesh (mesh-dependent, an upper bound).\nAs fitted, the hinge cap's barb clears its seat by 0.1 mm and the collar "
             "clip's by 0.05 mm, so they really bend 0.5 and 0.4 mm: about 0.83 and 0.89 times these.", color=MUTED, fontsize=7.5)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    fig.savefig(out, dpi=110)
    plt.close(fig)


def pin_sleeves_figure(out: pathlib.Path):
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11.5, 4.9), gridspec_kw={"width_ratios": [1.3, 1]})
    alt = SHIG["hinge_pin"]["result"].get("alternatives_at_stall", {})
    models = ["cantilever (all through the gear end)", "clevis pin (gear and knuckle share it)", "fixed-fixed (rigid plate)"]
    short = ["all through the gear end", "gear and knuckle share it", "rigid plate"]
    opts = [k for k in alt if "PLA" in k or "steel" in k.lower()]
    cols = [S1, S2, S3]
    names = [k for k in opts if k.startswith("Ø6 PLA") or k.startswith("Ø8 PLA")]
    h = 0.36
    for j, k in enumerate(names):
        for i, m in enumerate(models):
            if m not in alt[k]:
                continue
            v = alt[k][m]["sigma_MPa"]
            y = len(models) - 1 - i + (h / 2 if j == 0 else -h / 2)
            a1.barh(y, v, h * 0.9, color=cols[j], label=k if i == 0 else None)
            a1.text(v + 0.8, y, f"{v:.0f} MPa, SF {alt[k][m]['SF']:.2f}", va="center", color=INK, fontsize=8,
                    bbox=dict(facecolor=SURF, edgecolor="none", pad=0.6))
    ph = FEA.get("plate-hinge", {}).get("cases", {})
    worst = max((c["sections"]["1 mm into the seat, gear side"]["peak_sigma_MPa"] for c in ph.values()
                 if "1 mm into the seat, gear side" in c.get("sections", {})), default=None)
    if worst:                                               # the plate FE: where the load really goes (Ø6 only)
        y = len(models) - 0.25
        a1.barh(y, worst, h * 0.9, color=cols[0])
        a1.text(worst + 0.8, y, f"{worst:.0f} MPa, SF {35.0 / worst:.2f}", va="center", color=INK, fontsize=8,
                bbox=dict(facecolor=SURF, edgecolor="none", pad=0.6))
        short = short + ["in the plate (FE, Ø6)"]
    a1.axvline(35.0, color=INK, lw=1.4, label="PLA strength in the layers, 35 MPa (TDS)")
    a1.axvline(17.5, color=INK, lw=1.4, ls=":", label="SF 2")
    ticks = list(range(len(models))) + ([len(models) - 0.25] if worst else [])
    a1.set_yticks(ticks)
    a1.set_yticklabels(short[:len(models)][::-1] + short[len(models):], color=INK)
    a1.set_xlabel("bending stress in the printed walls at the servos' stall (MPa)")
    a1.set_title("Hinge pin at the servos' stall (117 N a side)", loc="left", fontweight="bold", fontsize=10)
    a1.legend(loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=2, fontsize=7.5, frameon=False)
    a1.set_xlim(0, 70)
    style(a1)
    rows = []
    for key, lab in (("sleeve-162", "162 mm sleeve (now)"), ("sleeve-115", "115 mm assembly sleeve")):
        r = FEA.get(key)
        if r and "cases" in r:
            g = r["cases"]["grip 40 N across the 8 mm (at the tip)"]
            rows.append((lab, abs(g["tip_deflection_mm"][2]), g["peak_bending_stress_MPa"]))
    for i, (lab, d, s) in enumerate(rows):
        y = len(rows) - 1 - i
        a2.barh(y, d, 0.5, color=[S1, S2][i])
        a2.text(d + 0.05, y, f"{d:.2f} mm, {s:.1f} MPa at the root", va="center", color=INK, fontsize=8)
    a2.set_yticks(range(len(rows)))
    a2.set_yticklabels([r[0] for r in rows][::-1], color=INK)
    a2.set_xlabel("fingertip deflection under the 40 N grip, FE (mm)")
    a2.set_title("Finger sleeve, 8 x 28 mm PLA, 4 walls 40 %", loc="left", fontweight="bold", fontsize=10)
    a2.set_xlim(0, max([r[1] for r in rows] + [1]) * 1.6)
    style(a2)
    fig.text(0.01, 0.01, "Pin: closed forms (../shigley.json), walls-only section at the tower's face, for three ways the "
             "plate could share the gear's load; top bar: the plate FE, printed walls 1 mm into the seat, the worse "
             "direction.\nSleeve: the plain bar on its own (no aluminium finger), from the gripper's finger plate, "
             "69.5 mm from the flange. fea/fea.json", color=MUTED, fontsize=7.5)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out, dpi=110)
    plt.close(fig)


if __name__ == "__main__":
    snaps_figure(HERE / "snaps.png")
    pin_sleeves_figure(HERE / "pin_sleeves.png")
    for f in ("snaps.png", "pin_sleeves.png"):
        print(f, (HERE / f).stat().st_size // 1024, "KB")
