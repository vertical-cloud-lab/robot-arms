#!/usr/bin/env python3
"""Plan view of what the A1 mini's start G-code extrudes, before and after
scripts/a1mini_prime_off_plate.py, for the #119 housing plate (issue 119, 2026-12-29).

    python docs/prime-line/plot.py SENT.gcode.3mf PATCHED.3mf

SENT is the file sent on 2026-12-29 (top-camera-housing/print-20261229/top_camera_A1mini_PLA_sent.gcode.3mf
on claude/issue-119-20261229-1535); PATCHED is the same plate re-sliced with the patch
(slice_a1mini.py --material pla, with the machine preset patched first).
"""
import math
import sys
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

LINE, PURGE, PARTS = "#257de0", "#f47230", "#b4b4b4"   # series 1, series 2, context gray
TEXT, TEXT2 = "#191919", "#666666"
PURGE_X_MAX = -10.0


def segments(gcode):
    """(section, x0, y0, x1, y1, e) for every extruding move in the start G-code and layer 1."""
    x = y = None
    absolute, section, out = True, "start", []
    for raw in gcode.splitlines():
        if raw.startswith("; CHANGE_LAYER"):
            if section == "layer1":
                break
            section = "layer1"
        code = raw.split(";", 1)[0].split()
        if not code:
            continue
        if code[0] in ("G90", "G91"):
            absolute = code[0] == "G90"
        elif code[0] == "G28":
            x = y = None
        elif code[0] in ("G0", "G1", "G2", "G3"):
            p = {}
            for w in code[1:]:
                try:
                    p[w[0]] = float(w[1:])
                except (ValueError, IndexError):
                    pass
            nx = p.get("X", x) if absolute else (x + p.get("X", 0) if x is not None else None)
            ny = p.get("Y", y) if absolute else (y + p.get("Y", 0) if y is not None else None)
            if p.get("E", 0) > 0 and None not in (x, y, nx, ny):
                pts = [(x, y), (nx, ny)]
                if code[0] in ("G2", "G3") and ("I" in p or "J" in p):  # arcs, not chords
                    cx, cy = x + p.get("I", 0), y + p.get("J", 0)
                    a0, a1 = math.atan2(y - cy, x - cx), math.atan2(ny - cy, nx - cx)
                    if code[0] == "G3" and a1 <= a0:
                        a1 += 2 * math.pi
                    if code[0] == "G2" and a1 >= a0:
                        a1 -= 2 * math.pi
                    r = math.hypot(x - cx, y - cy)
                    pts = [(cx + r * math.cos(a0 + (a1 - a0) * k / 24), cy + r * math.sin(a0 + (a1 - a0) * k / 24))
                           for k in range(25)]
                e = p["E"] / (len(pts) - 1)
                out += [(section, *pts[k], *pts[k + 1], e) for k in range(len(pts) - 1)]
            x, y = nx, ny
    return out


def gcode_of(path):
    with zipfile.ZipFile(path) as z:
        return z.read("Metadata/plate_1.gcode").decode(errors="replace")


def panel(ax, segs, title, layer1, purge_note):
    for s, x0, y0, x1, y1, e in layer1:
        ax.plot([x0, x1], [y0, y1], color=PARTS, lw=0.6, solid_capstyle="round", zorder=1)
    ax.add_patch(plt.Rectangle((0, 0), 180, 180, fill=False, ec=TEXT2, lw=1, zorder=0))
    on = [(x0, y0, x1, y1, e) for s, x0, y0, x1, y1, e in segs if s == "start" and max(x0, x1) > PURGE_X_MAX]
    off = [e for s, x0, y0, x1, y1, e in segs if s == "start" and max(x0, x1) <= PURGE_X_MAX]
    for x0, y0, x1, y1, e in on:
        ax.plot([x0, x1], [y0, y1], color=LINE, lw=3, solid_capstyle="round", zorder=3)
    ax.plot([-13.5], [0], "o", ms=9, color=PURGE, mec="white", mew=2, zorder=4)
    ax.text(-13.5, 6, purge_note, color=TEXT, fontsize=9, ha="left", va="bottom",
            bbox=dict(fc="white", ec="none", pad=1.5), zorder=5)
    if on:
        ax.text(90.5, -9, f"left on the plate: two lines, {sum(e for *_, e in on):.1f} mm of filament,\n"
                f"X 68–113 at Y −4 and Y −2.5", color=TEXT, fontsize=9, ha="center", va="top")
    else:
        ax.text(90.5, -9, "nothing left on the plate", color=TEXT, fontsize=9, ha="center", va="top")
    ax.text(90, 182, "print area, 180 × 180 mm", color=TEXT2, fontsize=8, ha="center", va="bottom")
    ax.set_title(title, color=TEXT, fontsize=11, loc="left")
    ax.set_xlim(-22, 186)
    ax.set_ylim(-26, 192)
    ax.set_aspect("equal")
    ax.set_xlabel("X (mm)", color=TEXT2, fontsize=9)
    ax.tick_params(colors=TEXT2, labelsize=8)
    for sp in ax.spines.values():
        sp.set_visible(False)


def main():
    sent, patched = (Path(a) for a in sys.argv[1:3])
    g_sent, g_new = gcode_of(sent), gcode_of(patched)
    s_sent, s_new = segments(g_sent), segments(g_new)
    layer1 = [s for s in s_sent if s[0] == "layer1"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 6.2), dpi=150)
    panel(axes[0], s_sent, "As sent on 29 Dec (stock start G-code)", layer1, "purge spot, off the plate")
    panel(axes[1], s_new, "Re-sliced with a1mini_prime_off_plate.py", [s for s in s_new if s[0] == "layer1"],
          "purge spot, off the plate: 11.9 mm more\nis extruded here, as much as one line")
    axes[0].set_ylabel("Y (mm); the front of the plate is at the bottom", color=TEXT2, fontsize=9)
    fig.suptitle("What the A1 mini's start G-code extrudes before the first layer (#119 housing plate, from above)",
                 color=TEXT, fontsize=12, x=0.01, ha="left")
    handles = [plt.Line2D([], [], color=LINE, lw=3, label="prime line, left on the plate"),
               plt.Line2D([], [], color=PURGE, marker="o", ls="", ms=8, label="purge spot, off the plate"),
               plt.Line2D([], [], color=PARTS, lw=1.5, label="the parts' first layer")]
    fig.legend(handles=handles, loc="upper right", ncol=3, frameon=False, fontsize=9, labelcolor=TEXT,
               bbox_to_anchor=(0.995, 0.955))
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    out = Path(__file__).resolve().parent / "prime_line_before_after.png"
    fig.savefig(out, facecolor="white", bbox_inches="tight", pad_inches=0.15)
    print(out)


if __name__ == "__main__":
    main()
