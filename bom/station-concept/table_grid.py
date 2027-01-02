#!/usr/bin/env python3
"""A grid on the arm's wooden table that every fixture drops into, and feet for the fixtures (#94).

The one-time change to the table: printed grid tiles, pinned to each other and screwed down with
ordinary wood screws, cover the part of the table the arm works over. Nothing is drilled to a
tolerance and nothing hot is involved: the tiles carry the precision, and the arm measures where the
grid is once, by touching two datum sockets.

The grid is Gridfinity's (42 mm cells, its socket profile and magnet positions), so stock Gridfinity
bins fit it too, for screws, nuts and tools. A fixture gets a foot in each cell it covers. The feet are
Gridfinity's profile but 0.15 mm a side wider than a stock bin's (41.8 mm, not 41.5 mm), so a fixture
sits within 0.1 mm a side instead of 0.25 mm, which matters for where the arm lets go of the clip.
The 45-degree flanks centre a fixture as it is set down, so the arm can lift a fixture out and drop
it back in from above, its best move. Four 6 x 2 mm magnets in each cell and in each foot can hold it
down (Gridfinity's 6.5 mm pockets: a drop of glue, no heat).

Writes dfa/tooling/grid/: a 4 x 4 tile (168 mm square: it fits the A1 mini, and the H2D takes two at a
time), the nest and the clip rack on feet, a datum bin, grid.json, and layout.png, which places the
fixtures of animate_station.py's layout on the grid and counts the tiles. `tile(7, 7)` is one 294 mm
tile for the H2D (306 cm3 of plastic, 3 x the 4 x 4's), if fewer seams are worth the longer print.

    pip install cadquery numpy matplotlib
    python table_grid.py                 # the parts, grid.json and layout.png
    python table_grid.py --layout        # layout.png and grid.json's layout only
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import re

import cadquery as cq
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "dfa" / "tooling" / "grid"

# Gridfinity (mm). Socket in the tile, from its floor up: 0.7 at 45 degrees, 1.8 straight, 2.15 at 45
# degrees, 42 across at the top with a 4 mm corner radius. Stock bin foot, from its bottom up: 0.8 at
# 45 degrees, 1.8 straight, 2.15 at 45 degrees, 41.5 across at the top with 3.75 mm corners.
PITCH = 42.0
SOCKET = [(0.0, 0.7), (1.8, 0.0), (2.15, 2.15)]       # (rise, inset change) going up, after the 0.7 x 0.7 start
SOCKET_DEPTH = 0.7 + 1.8 + 2.15                     # 4.65
FOOT_H = 0.8 + 1.8 + 2.15                            # 4.75
FOOT_W = 41.8                                        # stock bins are 41.5; ours sit 0.1 mm a side in the socket
FLOOR = 3.0                                          # tile floor under the sockets: room for the magnets
MAG_D, MAG_H, MAG_OFF = 6.5, 2.4, 13.0               # magnet pockets, 13 mm each way from the cell's centre
SCREW_D, CSK_D = 4.5, 9.0                            # #8 / 4 mm countersunk wood screw, 90-degree countersink
PIN_D, PIN_DEPTH = 2.1, 6.0                          # 2 x 12 mm dowel pins between tiles, two per shared edge,
PIN_Z = 1.5                                          # in the floor's middle: 0.45 mm of floor over and under them
FIX_PLATE = 3.0                                      # a fixture's base plate, above its feet


def rr_wire(w: float, r: float, z: float) -> cq.Wire:
    """A rounded square, w across, corner radius r, at height z."""
    r = max(r, 0.05)
    return cq.Workplane("XY").box(w, w, 1.0).edges("|Z").fillet(r).faces("<Z").wires().val().translate((0, 0, z + 0.5))


def frustum(w0, r0, z0, w1, r1, z1) -> cq.Solid:
    return cq.Solid.makeLoft([rr_wire(w0, r0, z0), rr_wire(w1, r1, z1)], True)


def socket_cut(z_floor: float) -> cq.Shape:
    """One cell's socket, as a solid to cut, from the tile's floor to above its top."""
    top_w, top_r = PITCH, 4.0
    w2, r2 = top_w - 2 * 2.15, top_r - 2.15                       # 37.7, 1.85
    w1, r1 = w2 - 2 * 0.7, r2 - 0.7                               # 36.3, 1.15
    z1, z2, z3 = z_floor + 0.7, z_floor + 2.5, z_floor + SOCKET_DEPTH
    parts = [frustum(w1, r1, z_floor, w2, r2, z1), frustum(w2, r2, z1, w2, r2, z2),
             frustum(w2, r2, z2, top_w, top_r, z3), frustum(top_w, top_r, z3, top_w, top_r, z3 + 1.0)]
    s = parts[0]
    for p in parts[1:]:
        s = s.fuse(p)
    return s.clean()


def foot(width: float = FOOT_W) -> cq.Shape:
    """One foot, bottom at z = 0, top (FOOT_H) at the fixture's plate."""
    inset = (41.5 - width) / 2                                  # negative: ours is wider than a stock bin
    w0, r0 = 41.5 - 2 * 2.95 - 2 * inset, 0.8
    w1, r1 = w0 + 1.6, 1.6
    w3, r3 = width, 3.75
    s = frustum(w0, r0, 0.0, w1, r1, 0.8).fuse(frustum(w1, r1, 0.8, w1, r1, 2.6)).fuse(frustum(w1, r1, 2.6, w3, r3, FOOT_H))
    for sx in (-1, 1):
        for sy in (-1, 1):
            s = s.cut(cq.Solid.makeCylinder(MAG_D / 2, MAG_H, cq.Vector(sx * MAG_OFF, sy * MAG_OFF, 0)))
    return s.clean()


def tile(nx: int, ny: int) -> cq.Workplane:
    """A grid tile nx by ny cells: sockets, magnet pockets, a countersunk wood-screw hole in each corner
    cell and the middle one, and dowel-pin holes in its edges so neighbouring tiles line up."""
    W, D, H = nx * PITCH, ny * PITCH, FLOOR + SOCKET_DEPTH
    t = cq.Workplane("XY").box(W, D, H, centered=(True, True, False)).edges("|Z").fillet(4.0)
    cut = None
    for i in range(nx):
        for j in range(ny):
            cx, cy = (i - (nx - 1) / 2) * PITCH, (j - (ny - 1) / 2) * PITCH
            c = socket_cut(FLOOR).translate(cq.Vector(cx, cy, 0))
            for sx in (-1, 1):
                for sy in (-1, 1):
                    c = c.fuse(cq.Solid.makeCylinder(MAG_D / 2, MAG_H + 0.01, cq.Vector(cx + sx * MAG_OFF, cy + sy * MAG_OFF, FLOOR - MAG_H)))
            screw = (i in (0, nx - 1) and j in (0, ny - 1)) or (i == nx // 2 and j == ny // 2)
            if screw:
                c = c.fuse(cq.Solid.makeCylinder(SCREW_D / 2, FLOOR + 1, cq.Vector(cx, cy, -0.5)))
                c = c.fuse(cq.Solid.makeCone(0.0, CSK_D / 2 + 0.01, CSK_D / 2, cq.Vector(cx, cy, FLOOR - CSK_D / 2)))
            cut = c if cut is None else cut.fuse(c)
    t = t.cut(cq.Workplane().add(cut))
    # dowel-pin holes, mid-floor, two per edge, a cell in from each end
    zp = PIN_Z
    assert zp + PIN_D / 2 <= FLOOR - 0.4 and zp - PIN_D / 2 >= 0.4, "the pins must stay inside the floor"
    for edge in ("x0", "x1", "y0", "y1"):
        n = ny if edge[0] == "x" else nx
        for k in (0, n - 1) if n > 1 else (0,):
            u = (k - (n - 1) / 2) * PITCH
            if edge == "x0":
                c = cq.Solid.makeCylinder(PIN_D / 2, PIN_DEPTH, cq.Vector(-W / 2 - 0.01, u, zp), cq.Vector(1, 0, 0))
            elif edge == "x1":
                c = cq.Solid.makeCylinder(PIN_D / 2, PIN_DEPTH, cq.Vector(W / 2 + 0.01, u, zp), cq.Vector(-1, 0, 0))
            elif edge == "y0":
                c = cq.Solid.makeCylinder(PIN_D / 2, PIN_DEPTH, cq.Vector(u, -D / 2 - 0.01, zp), cq.Vector(0, 1, 0))
            else:
                c = cq.Solid.makeCylinder(PIN_D / 2, PIN_DEPTH, cq.Vector(u, D / 2 + 0.01, zp), cq.Vector(0, -1, 0))
            t = t.cut(cq.Workplane().add(c))
    return t


def on_feet(part: cq.Workplane, nx: int, ny: int) -> cq.Workplane:
    """A fixture on a plate with a foot in each of nx by ny cells; the part's own underside on the plate."""
    bb = part.val().BoundingBox()
    W, D = nx * PITCH - 0.5, ny * PITCH - 0.5
    plate = cq.Workplane("XY").box(W, D, FIX_PLATE, centered=(True, True, False)).edges("|Z").fillet(3.75).translate((0, 0, FOOT_H))
    feet = None
    for i in range(nx):
        for j in range(ny):
            f = foot().translate(cq.Vector((i - (nx - 1) / 2) * PITCH, (j - (ny - 1) / 2) * PITCH, 0))
            feet = f if feet is None else feet.fuse(f)
    base = plate.union(cq.Workplane().add(feet))
    p = part.translate((-(bb.xmin + bb.xmax) / 2, -(bb.ymin + bb.ymax) / 2, FOOT_H + FIX_PLATE - bb.zmin))
    return base.union(p)


def datum_bin() -> cq.Workplane:
    """One cell with a 10 mm post whose top centre is the cell's centre: the arm touches two of these to
    find the grid, and an AprilTag can go on the top."""
    base = cq.Workplane("XY").box(FOOT_W, FOOT_W, FIX_PLATE, centered=(True, True, False)).edges("|Z").fillet(3.75).translate((0, 0, FOOT_H))
    base = base.union(cq.Workplane().add(foot()))
    post = cq.Workplane("XY").box(30, 30, 12, centered=(True, True, False)).edges("|Z").fillet(2).translate((0, 0, FOOT_H + FIX_PLATE))
    return base.union(post).faces(">Z").edges().chamfer(0.8)


# ----------------------------------------------------------------------------- the layout on the table

# Which fixtures go on the grid, how many cells each covers (x, y), and whether it is designed yet.
# Centres and sizes come from animate_station.py's layout; a fixture's centre snaps to the grid.
GRID_FIXTURES = [
    # name, layout constant, cells (x, y), designed, model footprint (m, x by y)
    ("nest", "NEST", (3, 4), True, (0.120, 0.160)),
    ("clip rack", "CLIP_RACK", (2, 3), True, (0.048, 0.094)),
    ("print tray", "TRAY", (8, 5), False, (0.330, 0.180)),
    ("motor bin", "MOTOR_BIN", (3, 5), False, (0.090, 0.180)),
]
TILE_CELLS = 4
KEEP_CLEAR = 0.10      # m: no tile within this of the arm's axis (its base and the cables)


def layout() -> dict:
    """Snap each fixture's centre to a 42 mm lattice that puts the nest exactly where the model has it,
    move it a cell outward if it would share a cell with one placed before it, and cover the cells with
    4 x 4 tiles. Returns the lattice origin, the fixtures' new centres, and the tiles."""
    import animate_station as st
    P = PITCH / 1000
    nest = st.NEST
    # lattice: cell boundaries at origin + k P; the nest (3 x 4) centres on a cell in x, a boundary in y
    ox = nest[0] - P / 2 - math.floor((nest[0] - P / 2) / P) * P
    oy = nest[1] - math.floor(nest[1] / P) * P
    used, fixtures = set(), []
    for name, const, (nx, ny), designed, size in GRID_FIXTURES:
        c0 = np.array(getattr(st, const), float)
        def cells_at(i0, j0):
            return {(i0 + a, j0 + b) for a in range(nx) for b in range(ny)}
        # lower-left cell index for a footprint centred as near c0 as the lattice allows
        i0 = round((c0[0] - ox) / P - nx / 2)
        j0 = round((c0[1] - oy) / P - ny / 2)
        out = np.sign(c0) if np.any(c0) else np.array([1.0, 0.0])
        step = (int(out[0]), int(out[1])) if abs(c0[0]) < abs(c0[1]) else (int(out[0]), 0)
        step = (0, int(out[1])) if abs(c0[1]) >= abs(c0[0]) else step
        while cells_at(i0, j0) & used:
            i0, j0 = i0 + step[0], j0 + step[1]
        cells = cells_at(i0, j0)
        used |= cells
        c = np.array([ox + (i0 + nx / 2) * P, oy + (j0 + ny / 2) * P])
        fixtures.append({"name": name, "layout constant": const, "cells": [nx, ny], "designed": designed,
                         "model centre (m)": [round(float(v), 4) for v in c0],
                         "on the grid (m)": [round(float(v), 4) for v in c],
                         "moved (mm)": round(1000 * float(np.linalg.norm(c - c0)), 1),
                         "model footprint (m)": list(size), "_cells": cells})
    T = TILE_CELLS

    def tiles_for(sh):          # each tile's first cell, with the tiles' own lattice starting at cell sh
        return sorted({(((i - sh[0]) // T) * T + sh[0], ((j - sh[1]) // T) * T + sh[1]) for i, j in used})

    def clear(t):               # the tile's nearest point to the arm's axis is far enough away
        x0, y0 = ox + t[0] * P, oy + t[1] * P
        dx = max(x0 - 0.0, 0.0 - (x0 + T * P), 0.0)
        dy = max(y0 - 0.0, 0.0 - (y0 + T * P), 0.0)
        return math.hypot(dx, dy) > KEEP_CLEAR

    # the tiles' lattice can start on any cell: take the start that needs the fewest tiles, none at the base
    options = [tiles_for((si, sj)) for si in range(T) for sj in range(T)]
    tiles = min((o for o in options if all(clear(t) for t in o)), key=len)
    return {"origin (m)": [round(ox, 4), round(oy, 4)], "pitch (m)": P, "fixtures": fixtures,
            "tiles": [[round(ox + ti * P, 4), round(oy + tj * P, 4)] for ti, tj in tiles]}


def layout_figure(path: pathlib.Path, lay: dict) -> None:
    """The cell from above: the tiles, the fixtures on them, the rest of the model's layout, and the reach."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, Polygon, Rectangle, Wedge

    import animate_station as st
    ink, muted, rule = "#191919", "#666666", "#d9dce1"
    blue, orange = "#257de0", "#f47230"
    P = lay["pitch (m)"]
    T = TILE_CELLS * P
    fig, ax = plt.subplots(figsize=(10.5, 9.6))
    to_mm = 1000.0

    def rect(c, w, h, ang=0.0, **kw):
        cs, sn = math.cos(ang), math.sin(ang)
        pts = [(c[0] + cs * dx - sn * dy, c[1] + sn * dx + cs * dy) for dx, dy in
               ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2))]
        ax.add_patch(Polygon(np.array(pts) * to_mm, closed=True, **kw))

    # reach: straight-down picks to about 0.36 m at 11 cm up and 0.42 m at 5 cm; J1's dead wedge behind
    ax.add_patch(Wedge((0, 0), 470, 150, 210, facecolor="#f3f4f6", edgecolor="none", zorder=0))
    ax.text(-255, 85, "J1 can't turn\nhere (±150°)", ha="center", va="center", color=muted, fontsize=9)
    for r in (0.36, 0.42):
        ax.add_patch(Circle((0, 0), r * to_mm, fill=False, ls=(0, (4, 3)), lw=1.0, color="#9aa0a8", zorder=1))
        a = math.radians(190)
        ax.text(r * to_mm * math.cos(a), r * to_mm * math.sin(a), f"{r:.2f} m", color=muted, fontsize=8.5,
                ha="center", va="center", zorder=6, bbox=dict(facecolor="white", edgecolor="none", pad=1.0))
    ax.add_patch(Circle((0, 0), 50, facecolor="#c4c8ce", edgecolor="none", zorder=2))
    ax.text(0, 0, "arm", ha="center", va="center", color=ink, fontsize=9, zorder=3)

    # tiles and their cells
    for x0, y0 in lay["tiles"]:
        ax.add_patch(Rectangle((x0 * to_mm, y0 * to_mm), T * to_mm, T * to_mm, facecolor="#eef0f3",
                               edgecolor="#9aa0a8", lw=1.2, zorder=1))
        for k in range(1, TILE_CELLS):
            ax.plot([(x0 + k * P) * to_mm] * 2, [y0 * to_mm, (y0 + T) * to_mm], color=rule, lw=0.6, zorder=1)
            ax.plot([x0 * to_mm, (x0 + T) * to_mm], [(y0 + k * P) * to_mm] * 2, color=rule, lw=0.6, zorder=1)

    # the rest of the model's layout, for context
    ctx = dict(facecolor="none", edgecolor="#b4b9c0", lw=0.9, zorder=2)
    rect(st.OUTBOX, 0.36, 0.52, st.OUT_A, **ctx)
    ax.text(st.OUTBOX[0] * to_mm, st.OUTBOX[1] * to_mm, "outbox", ha="center", va="center", color=muted, fontsize=9)
    for th in st.BOX_TH:
        c = np.array([st.BOX_R * math.cos(th), st.BOX_R * math.sin(th)])
        rect(c, 0.11, 0.06, th, **ctx)
    ax.text(st.BOX_R * math.cos(st.BOX_TH[2]) * to_mm, (st.BOX_R + 0.06) * math.sin(st.BOX_TH[2]) * to_mm,
            "part boxes", ha="center", va="bottom", color=muted, fontsize=9)
    rect(st.AUGERS, 0.18, 0.18, **ctx)
    ax.text(st.AUGERS[0] * to_mm, st.AUGERS[1] * to_mm, "augers", ha="center", va="center", color=muted, fontsize=9)
    rect(st.HOLSTER, 0.07, 0.18, 0.6, **ctx)
    ax.text(st.HOLSTER[0] * to_mm, (st.HOLSTER[1] - 0.12) * to_mm, "hand tools", ha="center", va="top",
            color=muted, fontsize=9)

    # fixtures: where the model has them (thin), and on the grid (filled if designed, outlined if not)
    for f in lay["fixtures"]:
        c0, c = np.array(f["model centre (m)"]), np.array(f["on the grid (m)"])
        w, h = f["model footprint (m)"]
        rect(c0, w, h, facecolor="none", edgecolor=muted, lw=0.8, ls=(0, (2, 2)), zorder=3)
        nx, ny = f["cells"]
        kw = (dict(facecolor=blue, alpha=0.30, edgecolor=blue, lw=1.6) if f["designed"] else
              dict(facecolor="none", edgecolor=orange, lw=1.6, ls=(0, (5, 2))))
        ax.add_patch(Rectangle(((c[0] - nx * P / 2) * to_mm, (c[1] - ny * P / 2) * to_mm), nx * P * to_mm,
                               ny * P * to_mm, zorder=4, **kw))
        note = f"{f['name']}\n{nx} x {ny} cells" + ("" if f["designed"] else "\n(not designed yet)")
        if f["moved (mm)"] >= 1:
            note += f"\nmoved {f['moved (mm)']:.0f} mm"
        ax.text(c[0] * to_mm, c[1] * to_mm, note, ha="center", va="center", color=ink, fontsize=9, zorder=5)

    ax.set_xlim(-470, 560)
    ax.set_ylim(-560, 640)
    ax.set_aspect("equal")
    ax.set_xlabel("x from the arm's axis (mm)", color=muted)
    ax.set_ylabel("y (mm)", color=muted)
    ax.tick_params(colors=muted, labelsize=8)
    for sp in ax.spines.values():
        sp.set_color(rule)
    n = len(lay["tiles"])
    fig.text(0.02, 0.985, f"The table grid: {n} tiles of 4 x 4 cells (168 mm), screwed down and pinned together",
             color=ink, fontsize=12.5, fontweight="bold", va="top")
    fig.text(0.02, 0.955, "Blue: designed fixtures, on feet. Orange: fixtures still to design, as grid bins. Dotted: "
             "where animate_station.py has them now.\nGrey: the model's other items, off the grid. Dashed rings: "
             "straight-down reach, 0.36 m at 11 cm up and 0.42 m at 5 cm up.",
             color=muted, fontsize=9.5, va="top", linespacing=1.4)
    fig.tight_layout(rect=(0, 0, 1, 0.915))
    fig.savefig(path, dpi=110)
    plt.close(fig)
    print("wrote", path)


def mesh_bounds(stl: pathlib.Path) -> tuple[np.ndarray, np.ndarray]:
    """The exported mesh's bounds (OCC's bounding box is padded by the shapes' tolerances)."""
    data = stl.read_bytes()
    if data[:5] == b"solid":
        v = np.array([[float(t) for t in line.split()[1:4]] for line in data.decode().splitlines()
                      if line.strip().startswith("vertex")])
    else:
        n = int(np.frombuffer(data[80:84], np.uint32)[0])
        rec = np.frombuffer(data[84:84 + 50 * n], dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        v = rec["v"].reshape(-1, 3)
    return v.min(0), v.max(0)


def step_of(w, path: pathlib.Path) -> None:
    cq.exporters.export(w, str(path))
    path.write_text(re.sub(r"FILE_NAME\('Open CASCADE Shape Model','[^']*'",
                           f"FILE_NAME('{path.name}','2026-12-03T00:00:00'", path.read_text(), count=1))


def write_layout(info: dict) -> None:
    lay = layout()
    layout_figure(OUT / "layout.png", lay)
    info["layout"] = {k: v for k, v in lay.items() if k != "fixtures"}
    info["layout"]["fixtures"] = [{k: v for k, v in f.items() if not k.startswith("_")} for f in lay["fixtures"]]
    info["layout"]["tile count"] = len(lay["tiles"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--layout", action="store_true", help="only layout.png and grid.json's layout")
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    if a.layout:
        info = json.loads((OUT / "grid.json").read_text()) if (OUT / "grid.json").exists() else {}
        write_layout(info)
        (OUT / "grid.json").write_text(json.dumps(info, indent=1) + "\n")
        return
    tooling = HERE / "dfa" / "tooling"
    parts = {
        "grid-tile-4x4": tile(4, 4),
        "nest-on-grid-3x4": on_feet(cq.importers.importStep(str(tooling / "nest.step")), 3, 4),
        "clip_rack-on-grid-2x3": on_feet(cq.importers.importStep(str(tooling / "clip_rack.step")), 2, 3),
        "datum-bin-1x1": datum_bin(),
    }
    info = {}
    for name, w in parts.items():
        assert len(w.solids().vals()) == 1, f"{name} should be one solid"
        step_of(w, OUT / f"{name}.step")
        cq.exporters.export(w, str(OUT / f"{name}.stl"), tolerance=0.05, angularTolerance=0.3)
        lo, hi = mesh_bounds(OUT / f"{name}.stl")
        info[name] = {"size_mm": [round(float(v), 2) for v in hi - lo],
                      "volume_cm3": round(w.val().Volume() / 1000, 2)}
        print(name, info[name], flush=True)
    info["grid"] = {"pitch_mm": PITCH, "socket_depth_mm": SOCKET_DEPTH, "foot_height_mm": FOOT_H,
                    "foot_width_mm": FOOT_W, "tile_thickness_mm": FLOOR + SOCKET_DEPTH,
                    "magnets": f"{MAG_D} x {MAG_H} mm pockets for 6 x 2 mm magnets, {MAG_OFF} mm each way from a cell's centre",
                    "wood_screws": "4 mm (#8) countersunk, in the corner cells and the middle cell of each tile",
                    "dowel_pins": f"2 x 12 mm, in {PIN_D} mm holes {PIN_DEPTH} mm deep, two per shared edge",
                    "fixture_height_added_mm": round(FLOOR + FOOT_H + FIX_PLATE, 2)}
    write_layout(info)
    (OUT / "grid.json").write_text(json.dumps(info, indent=1) + "\n")


if __name__ == "__main__":
    main()
