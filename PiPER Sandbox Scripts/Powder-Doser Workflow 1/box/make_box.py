#!/usr/bin/env python3
"""The box the auger is placed in (Powder-Doser Workflow 1, PR #83): the CAD, a check that the
auger fits, and a drawing with every dimension.

    pip install build123d trimesh manifold3d matplotlib    # on a laptop; the Pi needs none of it
    python box/make_box.py

writes, next to this file:
- auger_box.step and auger_box.stl (mm, base on z = 0): the box to print;
- auger_box_dimensions.png: the drawing.

The sizes the workflow relies on come from settings.py: the auger, BOX_INSIDE_MM (10 mm longer
and 10 mm wider than the auger), BOX_LEDGE_MM, BOX_WALL_HEIGHT_MM, BOX_FLOOR_MM and BOX_TAGS.
Edit them there. The numbers below only matter for printing.

The check downloads the auger's STL from powder-doser PR 200 (the same file settings.py's auger
numbers came from). It lays the auger on the ledges both ways round, then moved 4.9 mm toward
each wall and each end, and fails if it overlaps the box anywhere.
"""
import math
import os
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import settings as S  # noqa: E402

# ---------------------------------------------------------------- print-only sizes, mm
WALL_MM = 3.0             # the long walls
END_BLOCK_MM = 42.0       # each end wall is a block with a tag pocket on top
# The pocket was sized for a 30 mm tag from tags_to_print.pdf with its white border, + 1 mm.
# The tags now in the printed box's pockets (37 and 49, 25 mm black squares) fit it, so it stays.
POCKET_MM = 38.5
POCKET_DEPTH_MM = 0.6     # three 0.2 mm layers
PAPER_MM = 0.1            # the tag's paper, for the tag's height in BOX_TAGS
CORNER_RADIUS_MM = 3.0    # outside vertical corners
# The gear: 10 mm thick, 78 mm from the auger's plain end (powder-doser PR 200's STL). The well
# between the ledges catches it with the auger either way round and up to 5 mm off along the
# box (the most the box's 10 mm allows), with this much to spare.
GEAR_FROM_PLAIN_END_MM = (78.0, 88.0)
THREAD_FROM_PLAIN_END_MM = 222.5  # the threaded end, 26 mm across, runs from here to the end
WELL_SPARE_MM = 4.0

AUGER_STL_URL = ("https://raw.githubusercontent.com/vertical-cloud-lab/powder-doser/"
                 "b1b464d1a33b2dff2856e63b24022bb8f332560f/cad/onshape-193/auger/"
                 "part-studio-1/stl/part-studio-1-part-1.stl")

# Derived sizes. x along the box, y across, z up from the table; origin at the box's centre.
L_IN, W_IN = S.BOX_INSIDE_MM
L_OUT, W_OUT = L_IN + 2 * END_BLOCK_MM, W_IN + 2 * WALL_MM
FLOOR = S.BOX_FLOOR_MM
LEDGE_TOP = FLOOR + S.BOX_LEDGE_MM
RIM = FLOOR + S.BOX_WALL_HEIGHT_MM          # also the top of the end blocks
PLAY = (L_IN - S.AUGER_LENGTH_MM) / 2       # 5 mm at each end
WELL_HALF = S.AUGER_LENGTH_MM / 2 - GEAR_FROM_PLAIN_END_MM[0] + PLAY + WELL_SPARE_MM
TAG_X = L_IN / 2 + END_BLOCK_MM / 2
TAG_Z = RIM - POCKET_DEPTH_MM + PAPER_MM - FLOOR   # box frame: above the inside floor


def tag_id(side):
    """The id of the tag in the pocket at side * TAG_X (settings.BOX_TAGS)."""
    return next(i for i, p in S.BOX_TAGS.items() if p[0] * side > 0)


def check_settings():
    """The numbers settings.py gives the workflow must be the box's."""
    want = [(-TAG_X, 0.0, TAG_Z), (TAG_X, 0.0, TAG_Z)]  # one tag in each pocket, any ids
    have = sorted(S.BOX_TAGS.values())
    if len(have) != 2 or any(max(abs(a - b) for a, b in zip(h, w)) > 0.05
                             for h, w in zip(have, want)):
        sys.exit(f"settings.BOX_TAGS should put one tag at each of {want} for this box")
    gear_hang = S.AUGER_GEAR_DIAMETER_MM / 2 - S.AUGER_TUBE_DIAMETER_MM / 2
    if S.BOX_LEDGE_MM < gear_hang + 2:
        sys.exit(f"BOX_LEDGE_MM must be at least {gear_hang + 2:g}: the gear would touch the floor")
    if S.BOX_WALL_HEIGHT_MM - S.BOX_LEDGE_MM < 13.5:
        sys.exit("the walls must rise at least 13.5 mm above the ledges (past the threaded "
                 "end's centre line), or the auger can roll out")


def build():
    """The box as a build123d solid, base on z = 0."""
    from build123d import Align, Axis, Box, Pos, fillet
    up = (Align.CENTER, Align.CENTER, Align.MIN)  # boxes grow up from their position
    box = Box(L_OUT, W_OUT, RIM, align=up)
    box = fillet(box.edges().filter_by(Axis.Z), CORNER_RADIUS_MM)
    box -= Pos(0, 0, FLOOR) * Box(L_IN, W_IN, RIM, align=up)              # the inside
    ledge = L_IN / 2 - WELL_HALF
    for side in (-1, 1):
        box += Pos(side * (WELL_HALF + ledge / 2 + 0.5), 0, FLOOR - 0.5) * Box(
            ledge + 1.0, W_IN + 1.0, S.BOX_LEDGE_MM + 0.5, align=up)        # overlaps, to fuse
        box -= Pos(side * TAG_X, 0, RIM - POCKET_DEPTH_MM) * Box(
            POCKET_MM, POCKET_MM, 1.0, align=up)                            # tag pocket
    return box


def auger_mesh():
    """The auger (trimesh), axis along x, plain end toward -x, middle at the origin."""
    import trimesh
    path = os.path.join(tempfile.gettempdir(), "powder_doser_auger.stl")
    if not os.path.exists(path):
        print("downloading the auger's STL from powder-doser PR 200 ...")
        urllib.request.urlretrieve(AUGER_STL_URL, path)
    m = trimesh.load(path)
    lo, hi = m.bounds
    if abs((hi[2] - lo[2]) - S.AUGER_LENGTH_MM) > 0.5 or \
            abs((hi[0] - lo[0]) - S.AUGER_GEAR_DIAMETER_MM) > 0.5:
        sys.exit(f"the auger STL is {hi - lo} mm; settings.py says otherwise")
    m.apply_translation([0, 0, -S.AUGER_LENGTH_MM / 2])
    m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    return m  # its z (plain end at 0) is now x (plain end at -125)


def rest_height():
    """The auger's axis above the table when it lies on the ledges: on its 26 mm threaded end,
    which is 0.5 mm fatter than the tube."""
    return LEDGE_TOP + 13.0


def check_fit(box_stl):
    """Lay the auger on the ledges both ways round, centred and pushed to each wall and each end;
    any overlap with the box is an error. Returns the box's mesh."""
    import trimesh
    box = trimesh.load(box_stl)
    auger = auger_mesh()
    for flip in (False, True):
        for dx, dy in ((0, 0), (PLAY - 0.1, 0), (-PLAY + 0.1, 0), (0, 4.9), (0, -4.9)):
            a = auger.copy()
            if flip:
                a.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 0, 1]))
            a.apply_translation([dx, dy, rest_height() + 0.01])
            overlap = trimesh.boolean.intersection([box, a], engine="manifold")
            vol = overlap.volume if len(overlap.faces) else 0.0
            if vol > 1e-3:
                sys.exit(f"the auger overlaps the box by {vol:.3f} mm3 "
                         f"(flipped={flip}, moved {dx:+.1f}, {dy:+.1f} mm)")
    lowest_gear = rest_height() - S.AUGER_GEAR_DIAMETER_MM / 2 - FLOOR
    print(f"fit OK: no overlap in 10 placements; the gear hangs {lowest_gear:.1f} mm above the "
          f"floor; the rim is {RIM - (LEDGE_TOP + S.AUGER_TUBE_DIAMETER_MM / 2):.1f} mm above "
          f"the tube's centre line")
    return box


# ---------------------------------------------------------------- the drawing
def draw(box, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

    ink, cut, dash = "#1d3557", "#a8dadc", dict(fill=False, ls="--", lw=0.9, ec="#e76f51")
    fig = plt.figure(figsize=(16, 12.5), dpi=110)
    fig.suptitle(f"Auger box for Powder-Doser Workflow 1: inside {L_IN:g} x {W_IN:g} mm "
                 f"(the auger, {S.AUGER_LENGTH_MM:g} x {S.AUGER_GEAR_DIAMETER_MM:g} mm, "
                 f"+ 10 mm), all sizes in mm.  Dashed orange: the auger lying in it.",
                 fontsize=13, y=0.985)

    def hdim(ax, x0, x1, y, text, ext=None, above=True):
        ax.annotate("", (x0, y), (x1, y), arrowprops=dict(arrowstyle="<->", lw=0.8, color=ink,
                                                          shrinkA=0, shrinkB=0))
        ax.text((x0 + x1) / 2, y + (1.2 if above else -1.2), text, ha="center",
                va="bottom" if above else "top", fontsize=9, color=ink)
        if ext is not None:
            for x in (x0, x1):
                ax.plot([x, x], [ext, y], lw=0.5, color="0.45")

    def vdim(ax, z0, z1, x, text, ext=None, right=True):
        ax.annotate("", (x, z0), (x, z1), arrowprops=dict(arrowstyle="<->", lw=0.8, color=ink,
                                                          shrinkA=0, shrinkB=0))
        ax.text(x + (1.5 if right else -1.5), (z0 + z1) / 2, text, ha="left" if right else
                "right", va="center", fontsize=9, color=ink)
        if ext is not None:
            for z in (z0, z1):
                ax.plot([ext, x], [z, z], lw=0.5, color="0.45")

    def note(ax, x, y, tx, ty, text):
        ax.annotate(text, (x, y), (tx, ty), fontsize=9, color=ink, ha="center",
                    arrowprops=dict(arrowstyle="-", lw=0.5, color="0.4"))

    # Top view ------------------------------------------------------------------------------
    ax = fig.add_axes([0.04, 0.60, 0.92, 0.33])
    ax.add_patch(FancyBboxPatch((-L_OUT / 2 + CORNER_RADIUS_MM, -W_OUT / 2 + CORNER_RADIUS_MM),
                                L_OUT - 2 * CORNER_RADIUS_MM, W_OUT - 2 * CORNER_RADIUS_MM,
                                boxstyle=f"round,pad={CORNER_RADIUS_MM}", fc="#f1faee", ec=ink,
                                lw=1.5))
    ax.add_patch(Rectangle((-L_IN / 2, -W_IN / 2), L_IN, W_IN, fc="white", ec=ink, lw=1.2))
    for side in (-1, 1):
        x0 = WELL_HALF if side > 0 else -L_IN / 2
        ax.add_patch(Rectangle((x0, -W_IN / 2), L_IN / 2 - WELL_HALF, W_IN, fc=cut, ec=ink,
                               lw=0.8, hatch="///", alpha=0.6))
        ax.add_patch(Rectangle((side * TAG_X - POCKET_MM / 2, -POCKET_MM / 2), POCKET_MM,
                               POCKET_MM, fc="white", ec=ink, lw=0.8))
        ax.text(side * TAG_X, 0, f"tag {tag_id(side)}\npocket", ha="center",
                va="center", fontsize=9, color=ink)
        ax.text(side * (WELL_HALF + (L_IN / 2 - WELL_HALF) / 2), -W_IN / 2 + 5, "ledge",
                ha="center", fontsize=9, color=ink)
    ax.text(0, -W_IN / 2 + 5, "well (for the gear)", ha="center", fontsize=9, color=ink)
    top_outline(ax, dash)
    hdim(ax, -L_OUT / 2, L_OUT / 2, W_OUT / 2 + 26, f"{L_OUT:g} overall", ext=W_OUT / 2)
    hdim(ax, -L_IN / 2, L_IN / 2, W_OUT / 2 + 12, f"{L_IN:g} inside", ext=W_IN / 2)
    hdim(ax, -TAG_X, TAG_X, -W_OUT / 2 - 26, f"{2 * TAG_X:g} between tag centres",
         ext=-POCKET_MM / 2, above=False)
    hdim(ax, -WELL_HALF, WELL_HALF, -W_OUT / 2 - 12, f"well {2 * WELL_HALF:g}", ext=-W_IN / 2,
         above=False)
    hdim(ax, WELL_HALF, L_IN / 2, -W_OUT / 2 - 12, f"ledge {L_IN / 2 - WELL_HALF:g}",
         ext=-W_IN / 2, above=False)
    hdim(ax, L_IN / 2, L_OUT / 2, -W_OUT / 2 - 12, f"end block {END_BLOCK_MM:g}",
         ext=-W_OUT / 2, above=False)
    hdim(ax, TAG_X - POCKET_MM / 2, TAG_X + POCKET_MM / 2, W_OUT / 2 + 3,
         f"{POCKET_MM:g} sq., {POCKET_DEPTH_MM:g} deep", ext=POCKET_MM / 2)
    vdim(ax, -W_OUT / 2, W_OUT / 2, -L_OUT / 2 - 10, f"{W_OUT:g}", ext=-L_OUT / 2, right=False)
    vdim(ax, -W_IN / 2, W_IN / 2, -L_IN / 2 + 8, f"{W_IN:g}\ninside", right=True)
    note(ax, -L_IN / 2 + 40, W_IN / 2 + 1.5, -L_IN / 2 + 70, W_OUT / 2 + 4, f"wall {WALL_MM:g}")
    hdim(ax, S.AUGER_LENGTH_MM / 2, L_IN / 2, 6, f"{PLAY:g}")
    hdim(ax, -L_IN / 2, -S.AUGER_LENGTH_MM / 2, 6, f"{PLAY:g}")
    ax.text(-L_OUT / 2, W_OUT / 2 + 40, "TOP VIEW", fontsize=11, weight="bold", color=ink)
    ax.plot([0, 0], [-W_OUT / 2 - 4, W_OUT / 2 + 4], color="0.5", lw=0.6, ls="-.")
    ax.plot([-L_OUT / 2 - 4, L_OUT / 2 + 4], [0, 0], color="0.5", lw=0.6, ls="-.")
    ax.text(-L_OUT / 2 - 4, 1, "A", fontsize=10, weight="bold", color=ink, ha="right")
    for x, lab in ((0, "C"), ((WELL_HALF + L_IN / 2) / 2, "B")):
        ax.plot([x, x], [-W_OUT / 2 - 4, W_OUT / 2 + 4], color="0.5", lw=0.6, ls="-.")
        ax.text(x + 2, W_OUT / 2 + 5, lab, fontsize=10, weight="bold", color=ink)
    finish(ax, (-L_OUT / 2 - 25, L_OUT / 2 + 8), (-W_OUT / 2 - 34, W_OUT / 2 + 44))

    # Section A-A: along the middle -------------------------------------------------------------
    ax = fig.add_axes([0.04, 0.33, 0.92, 0.25])
    p = POCKET_MM / 2
    prof = [(-L_OUT / 2, 0), (L_OUT / 2, 0), (L_OUT / 2, RIM), (TAG_X + p, RIM),
            (TAG_X + p, RIM - POCKET_DEPTH_MM), (TAG_X - p, RIM - POCKET_DEPTH_MM),
            (TAG_X - p, RIM), (L_IN / 2, RIM), (L_IN / 2, LEDGE_TOP), (WELL_HALF, LEDGE_TOP),
            (WELL_HALF, FLOOR)]
    prof += [(-x, z) for x, z in reversed(prof[1:])][:-1]
    ax.add_patch(Polygon(prof, closed=True, fc=cut, ec=ink, lw=1.2, hatch="///"))
    ax.plot([-L_IN / 2, L_IN / 2], [RIM, RIM], color=ink, lw=0.8)  # the far wall's top
    side_outline(ax, dash)
    hdim(ax, -WELL_HALF, WELL_HALF, RIM + 34, f"well {2 * WELL_HALF:g}", ext=FLOOR)
    vdim(ax, 0, RIM, L_OUT / 2 + 8, f"{RIM:g} overall", ext=L_OUT / 2)
    vdim(ax, 0, FLOOR, -L_OUT / 2 - 8, f"floor {FLOOR:g}", ext=-L_OUT / 2, right=False)
    vdim(ax, FLOOR, LEDGE_TOP, WELL_HALF - 4, f"ledge {S.BOX_LEDGE_MM:g}", right=False)
    vdim(ax, LEDGE_TOP, RIM, -L_IN / 2 + 14, f"{RIM - LEDGE_TOP:g} walls\nabove ledge")
    vdim(ax, FLOOR, RIM, 8, f"{S.BOX_WALL_HEIGHT_MM:g} inside")
    gx = -S.AUGER_LENGTH_MM / 2 + sum(GEAR_FROM_PLAIN_END_MM) / 2
    gb = rest_height() - S.AUGER_GEAR_DIAMETER_MM / 2
    vdim(ax, FLOOR, gb, gx + 16, f"{gb - FLOOR:.1f} under the gear")
    note(ax, TAG_X, RIM - 0.3, TAG_X, RIM + 18, f"tag pocket {POCKET_DEPTH_MM:g} deep")
    ax.text(-L_OUT / 2, RIM + 46, "SECTION A-A (along the middle)", fontsize=11, weight="bold",
            color=ink)
    finish(ax, (-L_OUT / 2 - 45, L_OUT / 2 + 45), (-6, RIM + 52))

    # Sections B-B (on a ledge) and C-C (across the well) ------------------------------------
    for k, (title, floor_z, circle_r) in enumerate((
            ("SECTION B-B (on a ledge)", LEDGE_TOP, S.AUGER_TUBE_DIAMETER_MM / 2),
            ("SECTION C-C (across the well)", FLOOR, S.AUGER_GEAR_DIAMETER_MM / 2))):
        ax = fig.add_axes([0.05 + 0.24 * k, 0.03, 0.21, 0.27])
        u = [(-W_OUT / 2, 0), (W_OUT / 2, 0), (W_OUT / 2, RIM), (W_IN / 2, RIM),
             (W_IN / 2, floor_z), (-W_IN / 2, floor_z), (-W_IN / 2, RIM), (-W_OUT / 2, RIM)]
        ax.add_patch(Polygon(u, closed=True, fc=cut, ec=ink, lw=1.2, hatch="///"))
        if floor_z == FLOOR:
            ax.plot([-W_IN / 2, W_IN / 2], [LEDGE_TOP] * 2, color=ink, lw=0.8)  # ledge beyond
        ax.add_patch(Circle((0, LEDGE_TOP + S.AUGER_TUBE_DIAMETER_MM / 2), circle_r, **dash))
        ax.plot([-W_OUT / 2 - 3, W_OUT / 2 + 3], [LEDGE_TOP + S.AUGER_TUBE_DIAMETER_MM / 2] * 2,
                color="#e76f51", lw=0.6, ls="-.")
        hdim(ax, -W_OUT / 2, W_OUT / 2, -5, f"{W_OUT:g}", ext=0, above=False)
        hdim(ax, -W_IN / 2, W_IN / 2, RIM + 30, f"{W_IN:g} inside", ext=RIM)
        hdim(ax, W_IN / 2, W_OUT / 2, RIM + 6, f"{WALL_MM:g}", ext=RIM)
        vdim(ax, 0, RIM, W_OUT / 2 + 5, f"{RIM:g}", ext=W_OUT / 2)
        vdim(ax, floor_z, RIM, -W_IN / 2 + 3, f"{RIM - floor_z:g}")
        if floor_z == LEDGE_TOP:
            vdim(ax, LEDGE_TOP + S.AUGER_TUBE_DIAMETER_MM / 2, RIM, W_IN / 2 - 4,
                 f"{RIM - LEDGE_TOP - S.AUGER_TUBE_DIAMETER_MM / 2:g}", right=False)
            ax.text(0, -13, "the tube (25) on the ledge: the walls\nrise 1.5 past its centre line",
                    ha="center", va="top", fontsize=8.5, color=ink)
        else:
            hdim(ax, S.AUGER_GEAR_DIAMETER_MM / 2, W_IN / 2, LEDGE_TOP + 12.5, "5")
            hdim(ax, -W_IN / 2, -S.AUGER_GEAR_DIAMETER_MM / 2, LEDGE_TOP + 12.5, "5")
            ax.text(0, -13, "the gear (46) hangs in the well,\n5 to each wall, clear of the floor",
                    ha="center", va="top", fontsize=8.5, color=ink)
        ax.text(-W_OUT / 2 - 6, RIM + 40, title, fontsize=11, weight="bold", color=ink)
        finish(ax, (-W_OUT / 2 - 8, W_OUT / 2 + 16), (-26, RIM + 44))

    # A rendered view ------------------------------------------------------------------------
    ax = fig.add_axes([0.52, 0.0, 0.47, 0.32], projection="3d")
    render(ax, [(box, "#a8dadc"), (auger_envelope(), "#e76f51")])
    ax.set_box_aspect((L_OUT, W_OUT * 2.2, 70))
    ax.set_xlim(-L_OUT / 2, L_OUT / 2)
    ax.set_ylim(-W_OUT * 1.1, W_OUT * 1.1)
    ax.set_zlim(0, 70)
    ax.view_init(elev=28, azim=-62)
    ax.set_axis_off()
    ax.set_title(f"The box ({L_OUT:g} x {W_OUT:g} x {RIM:g}) with the auger lying in it",
                 fontsize=10, color=ink, y=0.88)
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}")


def top_outline(ax, style):
    """The auger from above, lying in the box (tube, gear, threaded end)."""
    from matplotlib.patches import Rectangle
    L, r = S.AUGER_LENGTH_MM, S.AUGER_TUBE_DIAMETER_MM / 2
    g0, g1 = GEAR_FROM_PLAIN_END_MM
    G = S.AUGER_GEAR_DIAMETER_MM / 2
    ax.add_patch(Rectangle((-L / 2, -r), THREAD_FROM_PLAIN_END_MM, 2 * r, **style))
    ax.add_patch(Rectangle((-L / 2 + THREAD_FROM_PLAIN_END_MM, -13), L - THREAD_FROM_PLAIN_END_MM,
                           26, **style))
    ax.add_patch(Rectangle((-L / 2 + g0, -G), g1 - g0, 2 * G, **style))


def side_outline(ax, style):
    """The auger from the side, lying on the ledges."""
    from matplotlib.patches import Rectangle
    L, z = S.AUGER_LENGTH_MM, rest_height()
    g0, g1 = GEAR_FROM_PLAIN_END_MM
    r, G = S.AUGER_TUBE_DIAMETER_MM / 2, S.AUGER_GEAR_DIAMETER_MM / 2
    ax.add_patch(Rectangle((-L / 2, z - r), THREAD_FROM_PLAIN_END_MM, 2 * r, **style))
    ax.add_patch(Rectangle((-L / 2 + THREAD_FROM_PLAIN_END_MM, z - 13),
                           L - THREAD_FROM_PLAIN_END_MM, 26, **style))
    ax.add_patch(Rectangle((-L / 2 + g0, z - G), g1 - g0, 2 * G, **style))
    ax.text(-L / 2 + (g0 + g1) / 2, z + G + 2, "gear", ha="center", fontsize=8, color="#e76f51")


def finish(ax, xlim, ylim):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal")
    ax.axis("off")


def auger_envelope():
    """The auger's outside (tube, gear, threaded end) lying in the box, for the rendered view."""
    import trimesh
    L, z = S.AUGER_LENGTH_MM, rest_height()
    parts = []
    for x0, x1, r in ((0, THREAD_FROM_PLAIN_END_MM, S.AUGER_TUBE_DIAMETER_MM / 2),
                      (THREAD_FROM_PLAIN_END_MM, L, 13.0),
                      (*GEAR_FROM_PLAIN_END_MM, S.AUGER_GEAR_DIAMETER_MM / 2)):
        c = trimesh.creation.cylinder(radius=r, height=x1 - x0, sections=64)
        c.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
        c.apply_translation([-L / 2 + (x0 + x1) / 2, 0, z])
        parts.append(c)
    return trimesh.util.concatenate(parts)


def render(ax, meshes):
    """Flat-shaded triangles, lit from the upper left, cut small so matplotlib sorts them."""
    import numpy as np
    from matplotlib.colors import to_rgb
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    light = np.array([-0.3, -0.7, 1.0])
    light /= np.linalg.norm(light)
    tris, colours = [], []
    for mesh, colour in meshes:
        m = mesh.subdivide_to_size(max_edge=4.0)
        shade = 0.4 + 0.6 * np.clip(m.face_normals @ light, 0, 1)
        tris.append(m.triangles)
        colours.append(shade[:, None] * np.array(to_rgb(colour)))
    ax.add_collection3d(Poly3DCollection(np.concatenate(tris), facecolors=np.concatenate(colours),
                                         edgecolor="none"))


def main():
    check_settings()
    box = build()
    step = os.path.join(HERE, "auger_box.step")
    stl = os.path.join(HERE, "auger_box.stl")
    from build123d import export_step, export_stl
    export_step(box, step)
    export_stl(box, stl, tolerance=0.01, angular_tolerance=0.1)
    bb = box.bounding_box()
    print(f"wrote {step} and {stl}: {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm, "
          f"{box.volume / 1000:.0f} cm3 solid")
    draw(check_fit(stl), os.path.join(HERE, "auger_box_dimensions.png"))


if __name__ == "__main__":
    main()
