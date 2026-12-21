"""The NEMA-11's lead on Monday (#94): which way round the motor has to lie in its cradle.

The 11HS18-0674S's four leads leave one of its side faces near the back, through a grommet that stands 3 mm proud
(the vendor's STEP, which doser_dfa.py and the MuJoCo cell use). The arm only ever turns the motor about the
vertical, so the side the leads come out of in the cradle is the side they come out of in the plate. The motor's
body is square, so a person can lay it in the cradle four ways round its axis. This checks each of the four
against the changed plate (doser_dfa.plate_dfa: seated, and on its way down into the slot) and against the cradle
(fixtures.motor_cradle, and the sleeves closing on the motor), and says where the leads point on each deck.

    MUJOCO_GL=egl python monday/iterations/motor-lead/lead.py            # lead.json and lead.png here
    MUJOCO_GL=egl python monday/iterations/motor-lead/lead.py --figure   # only redraw lead.png
"""
from __future__ import annotations

import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
MON = HERE.parents[1]
SC = MON.parent
sys.path.insert(0, str(MON))
sys.path.insert(0, str(SC))
import cell                      # noqa: E402,F401  (puts animate_station on the path)
import animate_station as st     # noqa: E402
import cadquery as cq            # noqa: E402
import doser_dfa as dd           # noqa: E402
import fixtures as fx            # noqa: E402

MM = 1000.0
ROLLS = {0: "leads out of the side doser_dfa draws (the plate's -x)", 90: "leads up", 180: "leads out of the other side",
         270: "leads down"}


def motor_parts():
    """The motor in its own frame (z along the axis, shaft to -z, body 0..44.5 mm), split into the body with its
    grommet, the grommet alone, and the four 20 mm wire stubs the STEP draws."""
    path = st.CACHE / "agilex_piper" / "assets" / "11HS18-0674S.STEP"
    if not path.exists():
        st.fetch_assets()
    sols = cq.importers.importStep(str(path)).solids().vals()
    body = max(sols, key=lambda s: s.Volume())
    wires = [s for s in sols if s.Volume() < 100]
    bb = body.BoundingBox()
    # the grommet: everything of the body more than 14.15 mm out on -y (the square is 28.2 mm)
    grommet = body.intersect(cq.Workplane("XY").box(60, 30, 120, centered=(True, False, True))
                             .translate((0, -14.15 - 30, 0)).val())
    return body, grommet, wires


def rolled(shape, deg):
    return shape.rotate(cq.Vector(0, 0, 0), cq.Vector(0, 0, 1), deg)


def in_plate(shape):
    """doser_dfa.motor_solids' placement: motor x -> plate z, y -> x, z -> y, seated."""
    bx, bz, y1 = st.BORE[0] * MM, st.BORE[1] * MM, st.WALL["y1"] * MM
    return shape.transformGeometry(cq.Matrix([[0, 1, 0, bx], [0, 0, 1, y1], [1, 0, 0, bz]]))


def in_cradle(shape):
    """The cradle's frame (fixtures.motor_cradle): x along the motor's axis, shaft to -x, the motor's middle at
    HOLDER_PICK, its underside BIN_H up. The arm turns the motor only about the vertical between the cradle and the
    plate, so the plate's frame maps onto the cradle's by a turn of -90 deg: motor x -> z, y -> -y, z -> x."""
    L, W = st.MOTOR_L * MM, st.MOTOR_W * MM
    front = cell.HOLDER_PICK[0] * MM - L / 2
    z_axis = st.BIN_H * MM + W / 2
    return shape.transformGeometry(cq.Matrix([[0, 0, 1, front], [0, -1, 0, 0], [1, 0, 0, z_axis]]))


def vol(a, b) -> float:
    return round(a.intersect(b).Volume(), 2)


def bbox(s) -> list:
    b = s.BoundingBox()
    return [round(v, 2) for v in (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax)]


def main() -> None:
    body, grommet, wires = motor_parts()
    out = {"motor": {"body_bbox_mm": bbox(body), "grommet_bbox_mm": bbox(grommet),
                     "wire_stubs_bbox_mm": [bbox(w) for w in wires],
                     "note": "motor frame: z along the axis (shaft to -z, body 0 to 44.5), the grommet on -y"}}
    gb = grommet.BoundingBox()
    out["motor"]["grommet_from_back_face_mm"] = [round(st.MOTOR_L * MM - gb.zmax, 2),
                                                 round(st.MOTOR_L * MM - gb.zmin, 2)]
    out["motor"]["grommet_proud_mm"] = round(-14.1 - gb.ymin, 2)

    orig = dd.plate_original(st.CACHE)
    plate = dd.plate_dfa(orig).val()
    clip = dd.clip_solid().val()
    cradle = fx.motor_cradle().val()
    # the sleeves closed on the motor in the cradle: 28 mm along the axis, centred on the motor's middle, 8 mm thick,
    # their inner faces on the motor's sides, from the tips 5.6 mm over the underside to 60 mm up
    mx, W = cell.HOLDER_PICK[0] * MM, st.MOTOR_W * MM
    z0 = st.BIN_H * MM + 5.6
    sleeves = [cq.Workplane("XY").box(28, 8, 60, centered=(True, False, False)).translate((mx, W / 2, z0)).val(),
               cq.Workplane("XY").box(28, 8, 60, centered=(True, False, False)).translate((mx, -W / 2 - 8, z0)).val()]
    rows = {}
    for deg, what in ROLLS.items():
        g, b = rolled(grommet, deg), rolled(body, deg)
        gp, bp, gc, bc = in_plate(g), in_plate(b), in_cradle(g), in_cradle(b)
        wp = [in_plate(rolled(w, deg)) for w in wires]
        wc = [in_cradle(rolled(w, deg)) for w in wires]
        row = {
            "what": what,
            "plate: grommet vs plate, seated (mm3)": vol(gp, plate),
            "plate: grommet's way down, 80 mm straight down into the slot, vs plate (mm3)": vol(dd.sweep_up(gp), plate),
            "plate: grommet vs clip (mm3)": vol(gp, clip),
            "plate: body vs plate, seated (mm3)": vol(bp, plate),
            "plate: wire stubs vs plate (mm3)": round(sum(vol(w, plate) for w in wp), 2),
            "cradle: grommet vs cradle (mm3)": vol(gc, cradle),
            "cradle: body vs cradle (mm3)": vol(bc, cradle),
            "cradle: grommet vs closed sleeves (mm3)": round(sum(vol(gc, s) for s in sleeves), 2),
            "cradle: wire stubs vs cradle (mm3)": round(sum(vol(w, cradle) for w in wc), 2),
            "cradle: wire stubs vs closed sleeves (mm3)": round(sum(vol(w, s) for w in wc for s in sleeves), 2),
            "cradle: grommet bbox (mm)": bbox(gc),
            "plate: grommet bbox (mm)": bbox(gp),
        }
        # the gap along the axis between the sleeves' back edge and the grommet, in the cradle
        row["cradle: grommet clear of the sleeves along the axis (mm)"] = round(gc.BoundingBox().xmin - (mx + 14), 2)
        rows[deg] = row
        print(deg, what, {k: v for k, v in row.items() if "bbox" not in k}, flush=True)
    out["rolls"] = rows

    # where the leads point on each deck: the cradle's +y and the plate's -x, in the deck's frame (arm base at 0)
    decks = {}
    for name, f in (("C", "deck-turned-tab.json"), ("A", "deck-as-drawn.json"), ("B", "deck-j6-to-60.json")):
        d = json.loads((MON / "layout" / f).read_text())
        rot = d["fixture_x_deg"]
        hold, nest = d["centres_mm"]["motor holder"], d["centres_mm"]["nest"]
        seat = d["pick_place_mm"]["motor seat"]
        lead_cradle = (rot["motor holder"] + 90.0) % 360          # the cradle's +y
        lead_plate = (rot["nest"] + 180.0) % 360                  # the plate's -x
        shaft = (rot["motor holder"] + 180.0) % 360               # the cradle's -x
        def away(at, ang):
            r = math.degrees(math.atan2(at[1], at[0]))
            return round(math.cos(math.radians(ang - r)), 3)
        decks[name] = {"leads in the cradle (deg)": round(lead_cradle, 1), "leads in the plate (deg)": round(lead_plate, 1),
                       "shaft (deg)": round(shaft, 1),
                       "cradle: leads' share pointing away from the arm's base": away(hold, lead_cradle),
                       "plate: leads' share pointing away from the arm's base": away(seat, lead_plate),
                       "cradle centre (mm)": hold, "motor seat (mm)": seat}
        print(name, decks[name], flush=True)
    out["decks"] = decks
    (HERE / "lead.json").write_text(json.dumps(out, indent=1) + "\n")


def figure(path: pathlib.Path) -> None:
    """Top and side views of the motor in its cradle, the leads out of the side away from the arm, the sleeves
    closed on it: how close the sleeves' back edges come to the leads' grommet."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle, FancyArrowPatch
    d = json.loads((HERE / "lead.json").read_text())
    g = d["rolls"]["0"]["cradle: grommet bbox (mm)"]
    L, W = st.MOTOR_L * MM, st.MOTOR_W * MM
    mx = cell.HOLDER_PICK[0] * MM
    front, back, zb = mx - L / 2, mx + L / 2, st.BIN_H * MM
    ink, mute, accent, warm = "#1f2937", "#9ca3af", "#2563eb", "#d97706"
    fig, (top, side) = plt.subplots(1, 2, figsize=(11, 4.4), gridspec_kw={"width_ratios": [1, 1]})

    def rect(ax, x0, x1, y0, y1, **kw):
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, **kw))

    # top view (x along the motor's axis, y across; the arm's base is toward -y on every deck)
    for x0, x1 in ((front, mx - 16), (mx + 16, back)):
        for s in (-1, 1):
            rect(top, x0, x1, *sorted((s * (W / 2 + 1), s * (W / 2 + 3.5))), fc="#e5e7eb", ec=mute, lw=0.8)
    rect(top, back + 0.4, back + 2.9, -W / 2 + 2, W / 2 - 2, fc="#e5e7eb", ec=mute, lw=0.8)
    rect(top, front - 2.9, front - 0.4, -W / 2 + 2, W / 2 - 2, fc="#e5e7eb", ec=mute, lw=0.8)
    rect(top, front, back, -W / 2, W / 2, fc="#f3f4f6", ec=ink, lw=1.2)
    rect(top, front - 20, front, -2.5, 2.5, fc="#f3f4f6", ec=ink, lw=1.0)                  # shaft
    rect(top, g[0], g[1], g[2], g[3], fc=warm, ec=ink, lw=1.0)                              # grommet
    for xw in (g[0] + 2.0, g[0] + 3.0):
        top.plot([xw, xw], [g[3], g[3] + 17], color=warm, lw=1.4)                           # wire stubs
    for s in (-1, 1):
        rect(top, mx - 14, mx + 14, *sorted((s * W / 2, s * (W / 2 + 8))), fc=accent, ec=ink, lw=1.0, alpha=0.35)
    top.annotate("", xy=(mx + 14, W / 2 + 10), xytext=(g[0], W / 2 + 10),
                 arrowprops=dict(arrowstyle="<->", color=ink, lw=1))
    top.text((mx + 14 + g[0]) / 2, W / 2 + 11.5, f"{g[0] - (mx + 14):.1f} mm", ha="center", va="bottom", fontsize=9,
             color=ink)
    top.add_patch(FancyArrowPatch((back - 2, W / 2 + 22), (back - 2, W / 2 + 34), arrowstyle="-|>",
                                  mutation_scale=12, color=warm, lw=1.4))
    top.text(back - 4, W / 2 + 28, "leads: away\nfrom the arm", ha="right", va="center", fontsize=9, color=warm)
    top.text(front - 21, 4, "shaft and pinion\n(low stop)", ha="left", va="bottom", fontsize=9, color=ink)
    top.text(back + 3.5, -W / 2 - 2, "tall\nstop", ha="left", va="top", fontsize=9, color=mute)
    top.text(mx, -W / 2 - 9.5, "sleeve (closed)", ha="center", va="center", fontsize=9, color=accent)
    top.text(mx, W / 2 + 4, "sleeve (closed)", ha="center", va="center", fontsize=9, color=accent)
    top.set_title("From above: the motor in its cradle", fontsize=10, color=ink, loc="left")
    top.set_xlim(front - 24, back + 12)
    top.set_ylim(-W / 2 - 14, W / 2 + 38)

    # side view from the leads' side
    rect(side, mx + 16, back, 3, zb + 4, fc="#e5e7eb", ec=mute, lw=0.8)                     # back lip
    rect(side, front, mx - 16, 3, zb + 4, fc="#e5e7eb", ec=mute, lw=0.8)                    # front lip
    rect(side, back + 0.4, back + 2.9, 3, zb + 6, fc="#e5e7eb", ec=mute, lw=0.8)            # tall stop
    rect(side, front - 2.9, front - 0.4, 3, zb + 2.5, fc="#e5e7eb", ec=mute, lw=0.8)        # low stop
    rect(side, -45, 45, 0, 3, fc="#e5e7eb", ec=mute, lw=0.8)                                # base
    rect(side, front, back, zb, zb + W, fc="#f3f4f6", ec=ink, lw=1.2)
    rect(side, g[0], g[1], g[4], g[5], fc=warm, ec=ink, lw=1.0)
    rect(side, mx - 14, mx + 14, zb + 5.6, zb + W + 18, fc=accent, ec=ink, lw=1.0, alpha=0.35)
    side.text(mx, zb + W + 9, "sleeve", ha="center", fontsize=9, color=accent)
    side.annotate("leads' grommet:\n3 mm proud, 5 mm long", xy=((g[0] + g[1]) / 2, g[5]), xytext=(26, zb + W + 6),
                  ha="left", va="bottom", fontsize=9, color=warm,
                  arrowprops=dict(arrowstyle="-", color=warm, lw=0.8))
    side.text(mx + 19, zb - 1, "lip", ha="center", va="top", fontsize=8, color=mute)
    side.set_title("From the leads' side", fontsize=10, color=ink, loc="left")
    side.set_xlim(front - 24, back + 26)
    side.set_ylim(-2, zb + W + 26)
    for ax in (top, side):
        ax.set_aspect("equal")
        ax.set_xlabel("along the motor (mm)", fontsize=9, color=ink)
        ax.tick_params(labelsize=8, colors=mute)
        for sp in ax.spines.values():
            sp.set_color(mute)
    top.set_ylabel("across (mm)", fontsize=9, color=ink)
    side.set_ylabel("up from the table (mm)", fontsize=9, color=ink)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


if __name__ == "__main__":
    if "--figure" not in sys.argv:
        main()
    figure(HERE / "lead.png")
