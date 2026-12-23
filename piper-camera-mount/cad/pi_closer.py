#!/usr/bin/env python3
"""Before and after the 2026-12-23 change (#10), cut across the gripper and seen from the fingertips:
the Pi 5 moved 4 mm nearer the J6 axis, its carrier plate built into the collar's wall with a notch
round the finger plate's edge, and the collar screws turned round (heads on the camera side, nuts in
slots in the carrier). "Before" is the bracket and carrier as exported at c0c0a16 (fetched from git),
with the Pi and screws where that commit had them.

    python pi_closer.py        # -> ../renders/pi_closer.png
"""
from __future__ import annotations

import io
import subprocess
from dataclasses import replace
from pathlib import Path

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection

import hardware
import reference
from piper_mount import COLORS, Params, build, make_pi5_local, pi_holes, place_pi, place_spacers

HERE = Path(__file__).resolve().parent
RENDERS = HERE.parent / "renders"
BEFORE = "c0c0a16"
STEEL, ALU = (0.55, 0.57, 0.62), (0.80, 0.81, 0.83)


def old_part(name: str) -> cq.Workplane:
    """A part as exported at BEFORE (world frame), read from git into memory."""
    blob = subprocess.run(["git", "show", f"{BEFORE}:piper-camera-mount/exports/{name}.step"], cwd=HERE,
                          check=True, capture_output=True).stdout
    tmp = Path("/tmp") / f"pi_closer_{BEFORE}_{name}.step"
    tmp.write_bytes(blob)
    return cq.importers.importStep(str(tmp))


def old_hardware(p: Params) -> list[tuple[cq.Workplane, tuple]]:
    """The collar screws and nuts as BEFORE had them: heads on the carrier side, nuts in the bracket."""
    X = cq.Vector(1, 0, 0)
    out = []
    for sz in (-1, 1):
        for y in p.clamp_y:
            z = p.ax_z + sz * p.clamp_r
            out.append((hardware.along(hardware.socket_head("M3", 18.0), cq.Vector(p.ax_x + 5.5, y, z), -X), STEEL))
            nut_x = p.ax_x - p.ear_w + p.m3_nut_depth - 0.3
            out.append((hardware.along(hardware.hex_nut("M3"), cq.Vector(nut_x, y, z), -X), STEEL))
    return out


def new_hardware(p: Params) -> list[tuple[cq.Workplane, tuple]]:
    hw = hardware.placed(p)
    out = []
    for key in ("clamp_screws", "clamp_nuts", "pi_screws", "pi_nuts"):
        for s in hw[key]["shapes"]:
            out.append((s, STEEL))
    return out


def scene(p: Params, before: bool) -> list[tuple[cq.Shape, tuple]]:
    sol = reference.gripper_solids()
    items = [(sol[i], ALU) for i in (0, 2, 3)]
    if before:
        q = replace(p, carrier_x0=27.0)
        items += [(old_part("bracket").val(), COLORS["bracket"]), (old_part("carrier").val(), COLORS["carrier"])]
        items += [(place_pi(q, make_pi5_local()).val(), COLORS["pi5"]), (place_spacers(q).val(), COLORS["pi_spacers"])]
        hw = hardware.placed(q)
        items += [(s.val(), STEEL) for key in ("pi_screws", "pi_nuts") for s in hw[key]["shapes"]]
        items += [(s.val(), c) for s, c in old_hardware(p)]
    else:
        parts = build(p)
        items += [(parts[n].val(), COLORS[n]) for n in ("bracket", "carrier", "pi5", "pi_spacers")]
        items += [(s.val(), c) for s, c in new_hardware(p)]
    return items


def section(shape: cq.Shape, y: float) -> list:
    """Triangles of the shape's cut at y, in (x, z)."""
    slab = cq.Solid.makeBox(400, 0.02, 400, cq.Vector(-200, y - 0.01, -200))
    try:
        cut = shape.intersect(slab)
    except Exception:
        return []
    tris = []
    for f in cut.Faces():
        n = f.normalAt()
        if abs(n.y) < 0.99 or f.Center().y < y:
            continue
        verts, idx = f.tessellate(0.02, 0.1)
        tris += [[(verts[i].x, verts[i].z) for i in t] for t in idx]
    return tris


def main() -> None:
    p = Params()
    planes = [(22.0, f"cut at y = 22: through the front pair of collar screws"),
              (11.0, f"cut at y = 11: through the Pi's front screws, beside the finger plate's edge")]
    fig, axes = plt.subplots(2, 2, figsize=(13, 11.5))
    for col, (before, label) in enumerate(((True, f"Before ({BEFORE})"), (False, "Now"))):
        items = scene(p, before)
        for row, (y, title) in enumerate(planes):
            ax = axes[row][col]
            for shape, color in items:
                tris = section(shape, y)
                if tris:
                    ax.add_collection(PolyCollection(tris, facecolors=[color], edgecolors=[color], linewidths=0.3))
            ax.axvline(p.ax_x, color="0.6", lw=0.6, ls=":")
            ax.set_xlim(-30, 58)
            ax.set_ylim(-52, 58 if row == 0 else 52)
            ax.set_aspect("equal")
            ax.set_title(f"{label}, {title}", fontsize=9.5)
            ax.set_xlabel("x (mm): + toward the Pi side")
            ax.set_ylabel("z (mm)")
            ax.grid(alpha=0.25)
            pi_x = (27.0 if before else p.carrier_x0) + p.carrier_t + p.pi_standoff
            ax.annotate(f"Pi board\nx = {pi_x:.0f}", (pi_x + 1, 30), (pi_x + 4, 4), fontsize=8.5,
                        arrowprops=dict(arrowstyle="->", lw=0.8))
    axes[0][0].annotate("screw heads under the Pi", (-2.4, 40.6), (8, 49), fontsize=8.5, color="crimson",
                        arrowprops=dict(arrowstyle="->", color="crimson", lw=0.8))
    axes[0][1].annotate("heads on the camera side", (-14, 40.6), (-29, 55), fontsize=8.5, color="crimson",
                        arrowprops=dict(arrowstyle="->", color="crimson", lw=0.8))
    axes[0][1].annotate("nut slot, open at the top", (-2.0, 45.5), (3, 50), fontsize=8.5, color="crimson",
                        arrowprops=dict(arrowstyle="->", color="crimson", lw=0.8))
    axes[1][1].annotate("notch round the\nfinger plate's edge", (24, 2), (30, -22), fontsize=8.5, color="crimson",
                        arrowprops=dict(arrowstyle="->", color="crimson", lw=0.8))
    fig.suptitle("The Pi 4 mm nearer the J6 axis, and the collar screws turned round (2026-12-23)", fontsize=12)
    fig.tight_layout()
    out = RENDERS / "pi_closer.png"
    fig.savefig(out, dpi=110)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
