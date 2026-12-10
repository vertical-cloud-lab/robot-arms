#!/usr/bin/env python3
"""The open-sided auger box (v2), for runs where the arm picks the auger back up out of the box
(Powder-Doser Workflow 1, PR #83): the CAD, checks that the auger lies in it as before and that
the gripper's finger sleeves can come down around it, and drawings.

    pip install build123d trimesh manifold3d matplotlib    # on a laptop; the Pi needs none of it
    python box/make_open_box.py

writes, next to this file:
- auger_box_open.step and auger_box_open.stl (mm, base on z = 0): the box to print;
- auger_box_open_dimensions.png: the drawing;
- auger_box_open_changes.png: the old box with what was cut away, next to the new one.

It is make_box.py's box with tag 49's end opened up, as marked on Joshua's photo (PR #83,
2026-12-10). The arm holds the auger by its white part, 55 mm from its middle, and at every
spot in settings.py the white end lands toward tag 49's end (box frame +x). To pick the auger
back up, the finger sleeves come down on both sides of the tube there, to 22 mm below its
axis, wherever the auger lies in its 5 mm of play either way. So on that end:
- the walls are gone, from OPEN_FROM_MM (just past the middle) to the end block;
- the ledge is lowered to the floor;
- except for a V-cradle against the end block, under the threaded tip. It holds the tube level,
  at the height it had on the ledges. Without it the tip would rest on the floor, the auger
  would tilt about 4.3 deg, and the white part would sit too low for the sleeves to get under:
  its axis about 20 mm above the table, the fingertips 2 mm below it.
Tag 37's half is the old box: its ledge, and the walls either side of the gear, which keep the
auger from rolling out. Everything the workflow measures from is unchanged: the inside
(260 x 56 mm), the floor, the ledge's height, the tag pockets and settings.BOX_TAGS.
"""
import math
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_box as C  # noqa: E402  the closed box: its sizes, the auger's STL, drawing helpers

S = C.S

# ---------------------------------------------------------------- what's new, mm
# x is along the box, toward tag 49's end (the box frame's x, settings.BOX_TAGS); 0 = the middle.
OPEN_END_TAG = 49         # the open end. The auger's white end lands here (see the docstring)
OPEN_FROM_MM = -20.0      # the walls stop here: 12 mm past the farthest the gear can sit
CRADLE_FROM_MM = 104.0    # the V-cradle runs from here to the end block, under the thread
CRADLE_LAND_MM = 3.0      # the flat top either side of the V
LABEL_DEPTH_MM = 0.6      # the tag ids, sunk into the end blocks beside their pockets
# The finger sleeves, for the clearance check only: two blocks coming straight down beside the
# tube, open OPEN_FOR_GRASP_MM wider than it. settings.FINGER_THICKNESS_MM (8) isn't measured
# and the sleeves look thicker in mpzy's stills, so the check uses more.
SLEEVE_WIDTH_MM = 28.0    # along the tube (settings: "about 28 mm wide")
SLEEVE_THICKNESS_MM = 20.0

# Derived. z is up from the table, as in the STL.
GRASP_X = -S.GRASP_OFFSET_MM                      # +55: the white end is toward +x
THREAD_R = 13.0                                   # the threaded tip is 26 mm across
AXIS_AT_V = C.rest_height()                       # 29: the thread's axis, as on the old ledges
V_APEX_Z = AXIS_AT_V - THREAD_R * math.sqrt(2)    # a 90 deg V that holds it there
V_HALF_TOP = C.RIM - V_APEX_Z                     # the V's half-width at its top
CRADLE_HALF_W = V_HALF_TOP + CRADLE_LAND_MM
AUGER_TIP_X = S.AUGER_LENGTH_MM / 2               # centred; it can be C.PLAY either way
# The black end rests on the ledge (axis 28.5) and the thread in the V (29): the axis at the grasp
AXIS_AT_GRASP = (C.LEDGE_TOP + S.AUGER_TUBE_DIAMETER_MM / 2) + (
    AXIS_AT_V - C.LEDGE_TOP - S.AUGER_TUBE_DIAMETER_MM / 2) * (
    (GRASP_X + AUGER_TIP_X) / (CRADLE_FROM_MM + AUGER_TIP_X))
TIPS_Z = AXIS_AT_GRASP - (S.FINGERTIP_MM - S.TCP_MM)  # the fingertips, tube in the sleeves


def tag_id(side):
    return C.tag_id(side)


def check_settings():
    C.check_settings()
    if tag_id(1) != OPEN_END_TAG:
        sys.exit(f"settings.BOX_TAGS should put tag {OPEN_END_TAG} at +x, the open end")
    if OPEN_FROM_MM < -S.AUGER_LENGTH_MM / 2 + C.GEAR_FROM_PLAIN_END_MM[1] + C.PLAY + 5:
        sys.exit("OPEN_FROM_MM must leave the walls either side of the gear")
    if CRADLE_FROM_MM < GRASP_X + C.PLAY + SLEEVE_WIDTH_MM / 2 + 20:
        sys.exit("CRADLE_FROM_MM must leave the sleeves 20 mm clear")
    if CRADLE_FROM_MM > AUGER_TIP_X - C.PLAY - 10:
        sys.exit("the V-cradle must hold at least 10 mm of the tip")


# ---------------------------------------------------------------- the CAD
def build(labels=True):
    """The box as a build123d solid, base on z = 0."""
    from build123d import (Align, Axis, Box, FontStyle, Plane, Polygon, Pos, Text, extrude,
                           fillet)
    up = (Align.CENTER, Align.CENTER, Align.MIN)  # boxes grow up from their position
    box = Box(C.L_OUT, C.W_OUT, C.RIM, align=up)
    box = fillet(box.edges().filter_by(Axis.Z), C.CORNER_RADIUS_MM)
    box -= Pos(0, 0, C.FLOOR) * Box(C.L_IN, C.W_IN, C.RIM, align=up)                # the inside
    # Tag 37's end: the ledge, as in the closed box.
    ledge = C.L_IN / 2 - C.WELL_HALF
    box += Pos(-(C.WELL_HALF + ledge / 2 + 0.5), 0, C.FLOOR - 0.5) * Box(
        ledge + 1.0, C.W_IN + 1.0, S.BOX_LEDGE_MM + 0.5, align=up)
    # Tag 49's end: no walls, down to the floor, from OPEN_FROM_MM to the end block.
    length = C.L_IN / 2 - OPEN_FROM_MM
    box -= Pos(OPEN_FROM_MM + length / 2, 0, C.FLOOR) * Box(length, C.W_OUT + 2, C.RIM, align=up)
    # The V-cradle, against the end block, under the threaded tip.
    length = C.L_IN / 2 - CRADLE_FROM_MM + 0.5   # 0.5 mm into the end block, to fuse
    cradle = Pos(CRADLE_FROM_MM + length / 2, 0, C.FLOOR - 0.5) * Box(
        length, 2 * CRADLE_HALF_W, C.RIM - C.FLOOR + 0.5, align=up)
    h = C.RIM - V_APEX_Z + 1.0
    v = Plane.YZ * Polygon((0, V_APEX_Z), (h, V_APEX_Z + h), (-h, V_APEX_Z + h), align=None)
    cradle -= Pos(CRADLE_FROM_MM - 1.0, 0, 0) * extrude(v, amount=length + 2.0)
    box += cradle
    for side in (-1, 1):
        box -= Pos(side * C.TAG_X, 0, C.RIM - C.POCKET_DEPTH_MM) * Box(
            C.POCKET_MM, C.POCKET_MM, 1.0, align=up)                                 # tag pocket
        if labels:  # the tag's id beside its pocket, so 49 goes on the open end
            text = Text(str(tag_id(side)), font_size=8, font_style=FontStyle.BOLD)
            y = -(C.POCKET_MM / 2 + (C.W_OUT / 2 - C.POCKET_MM / 2) / 2)
            box -= Pos(side * C.TAG_X, y, C.RIM - LABEL_DEPTH_MM) * extrude(text, amount=1.0)
    return box


def mesh(solid):
    """A build123d solid as a trimesh mesh."""
    import trimesh
    from build123d import export_stl
    path = os.path.join(tempfile.mkdtemp(), "part.stl")
    export_stl(solid, path, tolerance=0.01, angular_tolerance=0.1)
    return trimesh.load(path)


# ---------------------------------------------------------------- the checks
def auger_at(dx=0.0, turn_deg=0.0, dz=0.0, flip=False):
    """The auger's real STL lying in the box: the thread in the V, the tube level at the V's
    height; moved dx along the box, turned turn_deg about the middle of where the V holds it (so
    its black end swings sideways, and it rides up the V's sides as it must), and dz up.
    flip: the wrong way round, black end in the V."""
    import trimesh
    a = C.auger_mesh()
    if flip:
        a.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 0, 1]))
    held = (max(CRADLE_FROM_MM, C.THREAD_FROM_PLAIN_END_MM - AUGER_TIP_X + dx),
            min(C.L_IN / 2, AUGER_TIP_X + dx))         # where the V holds the tip
    ride = (held[1] - held[0]) / 2 * math.tan(math.radians(abs(turn_deg)))
    a.apply_translation([dx, 0, AXIS_AT_V + dz + ride])
    a.apply_transform(trimesh.transformations.rotation_matrix(
        math.radians(turn_deg), [0, 0, 1], [sum(held) / 2, 0, 0]))
    return a


def sleeves(dx=0.0, open_mm=S.OPEN_FOR_GRASP_MM, height=200.0):
    """The two finger sleeves at the grasp as blocks, fingertips at TIPS_Z, open open_mm wider
    than the tube (0 = closed on it), with the auger moved dx along the box."""
    import trimesh
    inner = S.AUGER_TUBE_DIAMETER_MM / 2 + open_mm / 2
    parts = []
    for side in (-1, 1):
        b = trimesh.creation.box(extents=[SLEEVE_WIDTH_MM, SLEEVE_THICKNESS_MM, height])
        b.apply_translation([GRASP_X + dx, side * (inner + SLEEVE_THICKNESS_MM / 2),
                             TIPS_Z + height / 2])
        parts.append(b)
    return trimesh.util.concatenate(parts)


def overlap(a, b):
    import trimesh
    m = trimesh.boolean.intersection([a, b], engine="manifold")
    return m.volume if len(m.faces) else 0.0


def check(box_stl, old_stl):
    """Fails if the auger, laid in the box every way it can land, overlaps it; or if the
    sleeves, open or closed, overlap it at the grasp. Each check is also run where it should
    fail, to check the check."""
    import trimesh
    box = trimesh.load(box_stl)
    gear_room = (C.W_IN - S.AUGER_GEAR_DIAMETER_MM) / 2           # 5 mm each side
    pivot_to_gear = ((CRADLE_FROM_MM + AUGER_TIP_X) / 2
                     + S.AUGER_LENGTH_MM / 2 - sum(C.GEAR_FROM_PLAIN_END_MM) / 2)
    turn = math.degrees(math.asin((gear_room - 0.5) / pivot_to_gear))
    for flip in (False, True):
        for dx, t in ((0, 0), (C.PLAY - 0.1, 0), (-C.PLAY + 0.1, 0), (0, turn), (0, -turn)):
            v = overlap(box, auger_at(dx, t, 0.01, flip))
            if v > 1e-3:
                sys.exit(f"the auger overlaps the box by {v:.3f} mm3 (flipped={flip}, moved "
                         f"{dx:+.1f} mm, turned {t:+.2f} deg)")
    should = {"0.3 mm lower": auger_at(dz=-0.3),
              f"moved {C.PLAY + 0.6:g} mm along": auger_at(dx=C.PLAY + 0.6, dz=0.01),
              "turned so its gear is 6 mm off": auger_at(
                  turn_deg=math.degrees(math.asin(6.0 / pivot_to_gear)), dz=0.01)}
    for what, a in should.items():
        if overlap(box, a) < 1e-3:
            sys.exit(f"the check is broken: the auger {what} should overlap the box")
    print(f"fit OK: the auger lies clear in 10 placements; it turns at most {turn:.1f} deg, "
          f"its gear between the walls")
    for dx in (0, C.PLAY, -C.PLAY):
        for open_mm in (S.OPEN_FOR_GRASP_MM, 0.0):
            v = overlap(box, sleeves(dx, open_mm))
            if v > 1e-3:
                sys.exit(f"the sleeves (open {open_mm:g}) overlap the box by {v:.1f} mm3 at "
                         f"dx {dx:+g}")
    old = trimesh.load(old_stl)
    if overlap(old, sleeves()) < 1e-3:
        sys.exit("the check is broken: the sleeves should hit the old box's walls and ledge")
    if overlap(box, sleeves(CRADLE_FROM_MM - GRASP_X - SLEEVE_WIDTH_MM / 2 + 1, 0.0)) < 1e-3:
        sys.exit("the check is broken: sleeves closed over the cradle should hit it")
    clear = {"fingertips above the floor": TIPS_Z - C.FLOOR,
             "sleeves to the cradle": CRADLE_FROM_MM - (GRASP_X + C.PLAY + SLEEVE_WIDTH_MM / 2),
             "sleeves to the walls": GRASP_X - C.PLAY - SLEEVE_WIDTH_MM / 2 - OPEN_FROM_MM}
    print("sleeves OK, open and closed, with the auger anywhere along the box: " + ", ".join(
        f"{k} {v:.1f} mm" for k, v in clear.items()) + "; in the old box they hit the walls "
        "and the ledge")
    return box, clear


# ---------------------------------------------------------------- the drawings
INK, CUT, NEW = "#1d3557", "#a8dadc", "#f4a261"
DASH = dict(fill=False, ls="--", lw=0.9, ec="#e76f51")
SLEEVE = dict(fc="0.25", ec="0.1", lw=0.6, alpha=0.35)


def hdim(ax, x0, x1, y, text, ext=None, above=True, size=9):
    ax.annotate("", (x0, y), (x1, y), arrowprops=dict(arrowstyle="<->", lw=0.8, color=INK,
                                                      shrinkA=0, shrinkB=0))
    ax.text((x0 + x1) / 2, y + (1.2 if above else -1.2), text, ha="center",
            va="bottom" if above else "top", fontsize=size, color=INK)
    if ext is not None:
        for x in (x0, x1):
            ax.plot([x, x], [ext, y], lw=0.5, color="0.45")


def vdim(ax, z0, z1, x, text, ext=None, right=True, size=9):
    ax.annotate("", (x, z0), (x, z1), arrowprops=dict(arrowstyle="<->", lw=0.8, color=INK,
                                                      shrinkA=0, shrinkB=0))
    ax.text(x + (1.5 if right else -1.5), (z0 + z1) / 2, text, ha="left" if right else "right",
            va="center", fontsize=size, color=INK)
    if ext is not None:
        for z in (z0, z1):
            ax.plot([ext, x], [z, z], lw=0.5, color="0.45")


def note(ax, x, y, tx, ty, text, size=9):
    ax.annotate(text, (x, y), (tx, ty), fontsize=size, color=INK, ha="center",
                arrowprops=dict(arrowstyle="-", lw=0.5, color="0.4"))


def draw(box, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Circle, FancyBboxPatch, Polygon, Rectangle

    L, W, LI, WI = C.L_OUT, C.W_OUT, C.L_IN, C.W_IN
    inner = S.AUGER_TUBE_DIAMETER_MM / 2 + S.OPEN_FOR_GRASP_MM / 2   # open sleeves' inner faces
    T = SLEEVE_THICKNESS_MM
    fig = plt.figure(figsize=(16, 15), dpi=110)
    fig.suptitle(f"Open-sided auger box (v2): tag {OPEN_END_TAG}'s end opened up so the gripper "
                 f"can pick the auger back out. Sizes in mm.\nDashed orange: the auger lying in "
                 f"it. Grey: the finger sleeves at the grasp, open {S.OPEN_FOR_GRASP_MM:g} mm "
                 f"wider than the tube\n(drawn {SLEEVE_WIDTH_MM:g} x {T:g} mm each, on the "
                 f"generous side: they aren't measured). Orange fill: the new V-cradle",
                 fontsize=12, y=0.995)

    # Top view ------------------------------------------------------------------------------
    ax = fig.add_axes([0.04, 0.655, 0.92, 0.30])
    r = C.CORNER_RADIUS_MM
    ax.add_patch(FancyBboxPatch((-L / 2 + r, -W / 2 + r), L - 2 * r, W - 2 * r,
                                boxstyle=f"round,pad={r}", fc="#f1faee", ec=INK, lw=1.5))
    ax.add_patch(Rectangle((-LI / 2, -WI / 2), OPEN_FROM_MM + LI / 2, WI, fc="white", ec=INK,
                           lw=1.2))                                          # inside, walled
    ax.add_patch(Rectangle((OPEN_FROM_MM, -W / 2), LI / 2 - OPEN_FROM_MM, W, fc="white",
                           ec="none"))                                       # the open floor
    for y in (-W / 2, W / 2):
        ax.plot([OPEN_FROM_MM, LI / 2], [y, y], color=INK, lw=1.2)
    ax.plot([LI / 2, LI / 2], [-W / 2, W / 2], color=INK, lw=1.2)
    for s in (-1, 1):
        ax.plot([OPEN_FROM_MM] * 2, [s * WI / 2, s * W / 2], color=INK, lw=1.2)  # wall ends
    ax.add_patch(Rectangle((-LI / 2, -WI / 2), LI / 2 - C.WELL_HALF, WI, fc=CUT, ec=INK,
                           lw=0.8, hatch="///", alpha=0.6))                  # tag 37's ledge
    ax.add_patch(Rectangle((CRADLE_FROM_MM, -CRADLE_HALF_W), LI / 2 - CRADLE_FROM_MM,
                           2 * CRADLE_HALF_W, fc=NEW, ec=INK, lw=0.9))       # the V-cradle
    for yy in (-V_HALF_TOP, V_HALF_TOP):
        ax.plot([CRADLE_FROM_MM, LI / 2], [yy, yy], color=INK, lw=0.7)
    ax.plot([CRADLE_FROM_MM, LI / 2], [0, 0], color=INK, lw=0.5, ls=":")
    for side in (-1, 1):
        ax.add_patch(Rectangle((side * C.TAG_X - C.POCKET_MM / 2, -C.POCKET_MM / 2),
                               C.POCKET_MM, C.POCKET_MM, fc="white", ec=INK, lw=0.8))
        ax.text(side * C.TAG_X, 0, f"tag {tag_id(side)}\npocket", ha="center", va="center",
                fontsize=9, color=INK)
        ax.text(side * C.TAG_X, -(C.POCKET_MM / 2 + (W / 2 - C.POCKET_MM / 2) / 2),
                f"{tag_id(side)} (sunk {LABEL_DEPTH_MM:g})", ha="center", va="center",
                fontsize=7, color="0.35", weight="bold")
    ax.text(-(C.WELL_HALF + LI / 2) / 2, -WI / 2 + 4, "ledge (as before)", ha="center",
            fontsize=9, color=INK)
    ax.text((OPEN_FROM_MM + GRASP_X) / 2 - 8, -W / 2 + 4, "floor only", ha="center",
            fontsize=9, color=INK)
    ax.text((CRADLE_FROM_MM + LI / 2) / 2, -CRADLE_HALF_W - 5, "V-cradle", ha="center",
            fontsize=9, color=INK)
    C.top_outline(ax, DASH)
    for side in (-1, 1):
        ax.add_patch(Rectangle((GRASP_X - SLEEVE_WIDTH_MM / 2, side * inner - (T if side < 0
                                                                                 else 0)),
                               SLEEVE_WIDTH_MM, T, **SLEEVE))
    ax.text(GRASP_X, inner + T + 2, "finger sleeves", ha="center", fontsize=9, color="0.25")
    hdim(ax, -L / 2, L / 2, W / 2 + 42, f"{L:g} overall", ext=W / 2)
    hdim(ax, -LI / 2, LI / 2, W / 2 + 30, f"{LI:g} inside", ext=W / 2)
    y_clear = W / 2 + 8
    hdim(ax, OPEN_FROM_MM, GRASP_X - SLEEVE_WIDTH_MM / 2, y_clear,
         f"{GRASP_X - SLEEVE_WIDTH_MM / 2 - OPEN_FROM_MM:g} clear", size=8.5)
    hdim(ax, GRASP_X + SLEEVE_WIDTH_MM / 2, CRADLE_FROM_MM, y_clear,
         f"{CRADLE_FROM_MM - GRASP_X - SLEEVE_WIDTH_MM / 2:g} clear", size=8.5)
    hdim(ax, -LI / 2, OPEN_FROM_MM, -W / 2 - 24, f"walls as before: {OPEN_FROM_MM + LI / 2:g}",
         ext=-WI / 2, above=False)
    hdim(ax, OPEN_FROM_MM, LI / 2, -W / 2 - 24, f"open, no walls: {LI / 2 - OPEN_FROM_MM:g}",
         ext=-W / 2, above=False)
    hdim(ax, OPEN_FROM_MM, 0, -W / 2 - 40, f"{-OPEN_FROM_MM:g}", ext=-W / 2, above=False,
         size=8.5)
    hdim(ax, 0, GRASP_X, -W / 2 - 40, f"grasp {GRASP_X:g}", ext=0, above=False, size=8.5)
    ax.text(OPEN_FROM_MM - 3, -W / 2 - 41.5, "from the middle:", ha="right", va="top",
            fontsize=8.5, color=INK)
    hdim(ax, CRADLE_FROM_MM, LI / 2, -W / 2 - 40, f"cradle {LI / 2 - CRADLE_FROM_MM:g}",
         ext=-CRADLE_HALF_W, above=False, size=8.5)
    vdim(ax, -CRADLE_HALF_W, CRADLE_HALF_W, CRADLE_FROM_MM - 3, f"{2 * CRADLE_HALF_W:.1f}",
         right=False, size=8.5)
    vdim(ax, -W / 2, W / 2, -L / 2 - 10, f"{W:g}", ext=-L / 2, right=False)
    vdim(ax, -WI / 2, WI / 2, -32, f"{WI:g}\ninside", right=True, size=8.5)
    ax.text(-L / 2, W / 2 + 50, "TOP VIEW", fontsize=11, weight="bold", color=INK)
    ax.plot([-L / 2 - 4, L / 2 + 4], [0, 0], color="0.5", lw=0.6, ls="-.")
    ax.text(-L / 2 - 4, 1, "A", fontsize=10, weight="bold", color=INK, ha="right")
    for lab, x in (("B", -(C.WELL_HALF + LI / 2) / 2), ("C", GRASP_X),
                   ("D", (CRADLE_FROM_MM + LI / 2) / 2)):
        ax.plot([x, x], [-W / 2 - 4, W / 2 + 4], color="0.5", lw=0.6, ls="-.")
        ax.text(x + (SLEEVE_WIDTH_MM / 2 + 2 if lab == "C" else 2), -W / 2 - 8, lab,
                fontsize=10, weight="bold", color=INK)
    C.finish(ax, (-L / 2 - 25, L / 2 + 8), (-W / 2 - 52, W / 2 + 56))

    # Section A-A: along the middle -------------------------------------------------------------
    ax = fig.add_axes([0.04, 0.40, 0.92, 0.24])
    p = C.POCKET_MM / 2
    x0, x1 = -L / 2, L / 2
    prof = [(x0, 0), (x1, 0), (x1, C.RIM), (C.TAG_X + p, C.RIM),
            (C.TAG_X + p, C.RIM - C.POCKET_DEPTH_MM), (C.TAG_X - p, C.RIM - C.POCKET_DEPTH_MM),
            (C.TAG_X - p, C.RIM), (LI / 2, C.RIM), (LI / 2, C.FLOOR),
            (-C.WELL_HALF, C.FLOOR), (-C.WELL_HALF, C.LEDGE_TOP), (-LI / 2, C.LEDGE_TOP),
            (-LI / 2, C.RIM), (-C.TAG_X + p, C.RIM), (-C.TAG_X + p, C.RIM - C.POCKET_DEPTH_MM),
            (-C.TAG_X - p, C.RIM - C.POCKET_DEPTH_MM), (-C.TAG_X - p, C.RIM), (x0, C.RIM)]
    ax.add_patch(Polygon(prof, closed=True, fc=CUT, ec=INK, lw=1.2, hatch="///"))
    ax.add_patch(Rectangle((CRADLE_FROM_MM, C.FLOOR), LI / 2 - CRADLE_FROM_MM,
                           V_APEX_Z - C.FLOOR, fc=NEW, ec=INK, lw=1.0, hatch="///"))
    ax.plot([-LI / 2, OPEN_FROM_MM, OPEN_FROM_MM], [C.RIM, C.RIM, C.FLOOR], color=INK,
            lw=0.8)                                                    # the far wall, beyond
    ax.plot([CRADLE_FROM_MM, CRADLE_FROM_MM, LI / 2], [V_APEX_Z, C.RIM, C.RIM], color=INK,
            lw=0.8)                                                    # the cradle's far side
    C.side_outline(ax, DASH)
    ax.add_patch(Rectangle((GRASP_X - SLEEVE_WIDTH_MM / 2, TIPS_Z), SLEEVE_WIDTH_MM, 44,
                           **SLEEVE))
    ax.text(GRASP_X, TIPS_Z + 46, "finger sleeves\n(either side)", ha="center", fontsize=8.5,
            color="0.25")
    vdim(ax, C.FLOOR, TIPS_Z, GRASP_X + SLEEVE_WIDTH_MM / 2 + 3, "", size=8.5)
    ax.text(GRASP_X + SLEEVE_WIDTH_MM / 2 + 5, TIPS_Z + 3, f"{TIPS_Z - C.FLOOR:.1f} under\nthe "
            "fingertips", fontsize=8.5, color=INK, va="bottom")
    vdim(ax, 0, C.RIM, L / 2 + 8, f"{C.RIM:g} overall", ext=L / 2)
    vdim(ax, 0, C.FLOOR, -L / 2 - 8, f"floor {C.FLOOR:g}", ext=-L / 2, right=False)
    vdim(ax, C.FLOOR, C.LEDGE_TOP, -C.WELL_HALF + 2.5, f"{S.BOX_LEDGE_MM:g}", size=8.5)
    vdim(ax, C.FLOOR, C.RIM, OPEN_FROM_MM - 2.5, f"{S.BOX_WALL_HEIGHT_MM:g}", right=False,
         size=8.5)
    ax.text(-(C.WELL_HALF + C.L_IN / 2) / 2, -3, f"ledge {S.BOX_LEDGE_MM:g} and walls "
            f"{S.BOX_WALL_HEIGHT_MM:g} above the floor, as before", ha="center", va="top",
            fontsize=8.5, color=INK)
    y_top = C.RIM + 66
    hdim(ax, -LI / 2, OPEN_FROM_MM, y_top, "walls and ledge, as before", ext=C.RIM)
    hdim(ax, OPEN_FROM_MM, CRADLE_FROM_MM, y_top, "no walls, floor only", ext=C.RIM)
    hdim(ax, CRADLE_FROM_MM, LI / 2, y_top, "V-cradle", ext=C.RIM)
    ax.text(-L / 2, y_top + 12, "SECTION A-A (along the middle). The far wall and the "
            "cradle's far side are drawn beyond it.", fontsize=11, weight="bold", color=INK)
    C.finish(ax, (-L / 2 - 45, L / 2 + 45), (-6, y_top + 18))

    # Sections across: B-B on the ledge, C-C at the grasp, D-D on the cradle ------------------
    tube_r = S.AUGER_TUBE_DIAMETER_MM / 2
    half = inner + T + 6                                  # the same scale for all three
    for k, (title, kind) in enumerate((("B-B: the ledge", "ledge"),
                                       ("C-C: at the grasp", "grasp"),
                                       ("D-D: the V-cradle", "cradle"))):
        ax = fig.add_axes([0.02 + 0.16 * k, 0.03, 0.15, 0.33])
        if kind == "ledge":
            u = [(-W / 2, 0), (W / 2, 0), (W / 2, C.RIM), (WI / 2, C.RIM), (WI / 2, C.LEDGE_TOP),
                 (-WI / 2, C.LEDGE_TOP), (-WI / 2, C.RIM), (-W / 2, C.RIM)]
            ax.add_patch(Polygon(u, closed=True, fc=CUT, ec=INK, lw=1.2, hatch="///"))
            ax.add_patch(Circle((0, C.LEDGE_TOP + tube_r), tube_r, **DASH))
            vdim(ax, C.LEDGE_TOP, C.RIM, -WI / 2 + 3, f"{C.RIM - C.LEDGE_TOP:g}", size=8.5)
            vdim(ax, 0, C.RIM, W / 2 + 4, f"{C.RIM:g}", ext=W / 2, size=8.5)
            ax.text(0, C.RIM + 22, "the tube (25) on the ledge,\nbetween the walls",
                    ha="center", fontsize=8.5, color=INK)
        elif kind == "grasp":
            ax.add_patch(Rectangle((-W / 2, 0), W, C.FLOOR, fc=CUT, ec=INK, lw=1.2, hatch="///"))
            ax.add_patch(Circle((0, AXIS_AT_GRASP), tube_r, **DASH))
            for side in (-1, 1):
                ax.add_patch(Rectangle((side * inner - (T if side < 0 else 0), TIPS_Z), T, 58,
                                       **SLEEVE))
            vdim(ax, C.FLOOR, TIPS_Z, inner + T + 2, f"{TIPS_Z - C.FLOOR:.1f}", size=8.5)
            hdim(ax, -inner, inner, TIPS_Z + 50, f"open: {2 * inner:g}", size=8.5)
            vdim(ax, 0, AXIS_AT_GRASP, -6, f"axis\n{AXIS_AT_GRASP:.1f}", right=False, size=8)
        else:
            u = [(-CRADLE_HALF_W, 0), (CRADLE_HALF_W, 0), (CRADLE_HALF_W, C.RIM),
                 (V_HALF_TOP, C.RIM), (0, V_APEX_Z), (-V_HALF_TOP, C.RIM),
                 (-CRADLE_HALF_W, C.RIM)]
            ax.add_patch(Rectangle((-W / 2, 0), W, C.FLOOR, fc=CUT, ec=INK, lw=1.0, hatch="///"))
            ax.add_patch(Polygon(u, closed=True, fc=NEW, ec=INK, lw=1.2, hatch="///"))
            ax.add_patch(Circle((0, AXIS_AT_V), THREAD_R, **DASH))
            hdim(ax, -CRADLE_HALF_W, CRADLE_HALF_W, -5, f"{2 * CRADLE_HALF_W:.1f}", ext=0,
                 above=False, size=8.5)
            vdim(ax, 0, V_APEX_Z, CRADLE_HALF_W + 3, f"{V_APEX_Z:.1f}", ext=CRADLE_HALF_W,
                 size=8.5)
            vdim(ax, 0, AXIS_AT_V, -CRADLE_HALF_W - 3, f"axis\n{AXIS_AT_V:g}", right=False,
                 size=8.5)
            vdim(ax, 0, C.RIM, CRADLE_HALF_W + 13, f"{C.RIM:g}", ext=CRADLE_HALF_W, size=8.5)
            ax.text(0, C.RIM + 24, "a 90° V: it centres the thread (26)\nat the ledge's height",
                    ha="center", fontsize=8.5, color=INK)
        if kind != "cradle":
            hdim(ax, -W / 2, W / 2, -5, f"{W:g}", ext=0, above=False, size=8.5)
        ax.text(-half, C.RIM + 76, "SECTION " + title, fontsize=10, weight="bold", color=INK,
                va="top")
        C.finish(ax, (-half, half), (-14, C.RIM + 78))

    # A rendered view --------------------------------------------------------------------------
    ax = fig.add_axes([0.49, 0.01, 0.51, 0.36], projection="3d")
    scene(ax, [(box, "#e9ecef")], auger=True, elev=26, azim=-58, zoom=1.0)
    ax.set_title(f"The box ({L:g} x {W:g} x {C.RIM:g}) with the auger in it and the open "
                 "sleeves at the grasp", fontsize=10, color=INK, y=0.95)
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}")


def scene(ax, parts, auger=False, elev=28, azim=-150, zoom=1.5):
    """Render meshes [(mesh, colour)], plus the auger and the open sleeves if auger."""
    meshes = list(parts)
    if auger:
        meshes += [(C.auger_envelope(), "#e76f51"), (sleeves(height=60.0), "#495057")]
    C.render(ax, meshes)
    ax.set_box_aspect((C.L_OUT, C.W_OUT * 2.0, 95), zoom=zoom)
    ax.set_xlim(-C.L_OUT / 2, C.L_OUT / 2)
    ax.set_ylim(-C.W_OUT, C.W_OUT)
    ax.set_zlim(0, 95)
    ax.view_init(elev=elev, azim=azim)
    ax.set_axis_off()


def draw_changes(old_solid, new_solid, path):
    """The old box with what's cut away (walls blue, ledge red, as on Joshua's photo), the new
    box with the V-cradle in orange, and the new box with the auger and the open sleeves; all
    seen along the box from tag 37's end, toward the open end."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from build123d import Align, Box, Pos
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    length = C.L_IN / 2 - OPEN_FROM_MM
    walls = Pos(OPEN_FROM_MM + length / 2, 0, C.FLOOR) * (
        Box(length, C.W_OUT + 2, C.RIM, align=up) - Box(length + 2, C.W_IN - 0.02, C.RIM,
                                                        align=up))
    length = C.L_IN / 2 - C.WELL_HALF
    ledge = Pos(C.WELL_HALF + length / 2, 0, C.FLOOR) * Box(length, C.W_IN - 0.02, C.RIM,
                                                            align=up)
    walls, ledge = old_solid & walls, old_solid & ledge
    length = C.L_IN / 2 - CRADLE_FROM_MM
    cradle = new_solid & (Pos(CRADLE_FROM_MM + length / 2, 0, C.FLOOR) * Box(
        length, 2 * CRADLE_HALF_W + 1, C.RIM, align=up))
    new_rest = new_solid - cradle
    panels = (
        ("Before: the box on the table now.\nBlue: walls removed. Red: ledge lowered to the "
         "floor", [(mesh(old_solid - walls - ledge), "#e9ecef"), (mesh(walls), "#3a86ff"),
                   (mesh(ledge), "#e63946")], False),
        ("After: auger_box_open.stl.\nOrange: the V-cradle that holds the threaded tip",
         [(mesh(new_rest), "#e9ecef"), (mesh(cradle), NEW)], False),
        ("After, with the auger in it and the\nfinger sleeves open around its white part",
         [(mesh(new_rest), "#e9ecef"), (mesh(cradle), NEW)], True))
    fig = plt.figure(figsize=(18, 6.4), dpi=110)
    for k, (title, parts, with_auger) in enumerate(panels):
        ax = fig.add_axes([k / 3, 0.07, 1 / 3, 0.83], projection="3d")
        scene(ax, parts, auger=with_auger, elev=30, azim=-152, zoom=1.5)
        ax.set_title(title, fontsize=11.5, color=INK, y=0.97)
    fig.text(0.5, 0.025, f"Seen along the box from tag 37's end, looking toward tag "
             f"{OPEN_END_TAG}'s end, where the auger's white end lands", ha="center",
             fontsize=10.5, color="0.35")
    fig.savefig(path)
    plt.close(fig)
    print(f"wrote {path}")


def main():
    check_settings()
    from build123d import export_step, export_stl
    box = build()
    step = os.path.join(HERE, "auger_box_open.step")
    stl = os.path.join(HERE, "auger_box_open.stl")
    export_step(box, step)
    export_stl(box, stl, tolerance=0.01, angular_tolerance=0.1)
    bb = box.bounding_box()
    print(f"wrote {step} and {stl}: {bb.size.X:.1f} x {bb.size.Y:.1f} x {bb.size.Z:.1f} mm, "
          f"{box.volume / 1000:.0f} cm3 solid (the closed box: "
          f"{C.build().volume / 1000:.0f} cm3)")
    print(f"the V-cradle: {2 * CRADLE_HALF_W:.1f} mm wide, its V's bottom {V_APEX_Z:.2f} mm up; "
          f"the tube's axis {AXIS_AT_GRASP:.2f} mm up at the grasp, the fingertips "
          f"{TIPS_Z:.2f}")
    old_stl = os.path.join(tempfile.mkdtemp(), "closed.stl")
    export_stl(C.build(), old_stl, tolerance=0.01, angular_tolerance=0.1)
    mesh_box, _ = check(stl, old_stl)
    draw(mesh_box, os.path.join(HERE, "auger_box_open_dimensions.png"))
    draw_changes(C.build(), build(labels=False), os.path.join(HERE, "auger_box_open_changes.png"))


if __name__ == "__main__":
    main()
