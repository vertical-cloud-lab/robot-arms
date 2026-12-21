"""How wide Bambu Studio lays down the motor's slot in Monday's plate, layer by layer.

The motor's 22 mm boss runs down a 22.3 mm slot in the plate's wall, 0.15 mm a side, and the arm lets the motor go
0.3 mm over its seat, so the motor has to slide the rest of the way under its own weight. A slot that prints tight
stops it. MuJoCo can't see that, and the slicer is the last place the drawn 22.3 mm can change before the printer, so
this reads the sliced G-code itself.

For each layer through the slot it finds the outer-wall paths along the slot's two faces (the straight runs across
the wall's thickness, away from the counterbore on the motor's side) and takes the gap the nozzle leaves: the
distance between the two paths' centrelines, less one outer-wall line width (half a line on each side). That is
the slot as sliced. It also reads the other faces the motor slides past: the outer rail's lip beside it, and the
wall's back face and the stop that its body fits between. What the printer makes of it (how far the plastic squashes out past half a line, and the
printer's own X-Y accuracy) is what Monday's hand check measures.

    python slot_fit.py            # both of the plate's slices: slot_fit.json and slot_fit.png
"""
from __future__ import annotations

import json
import pathlib
import re
import struct
import sys
import zipfile

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]                                      # bom/station-concept
sys.path.insert(0, str(ROOT))
import animate_station as st                                # noqa: E402

MM = 1000.0
STL = ROOT / "dfa" / "mounting-plate-dfa.stl"
SLICES = {"A1 mini": ROOT / "sliced" / "mounting-plate-dfa.gcode.3mf",
          "H2D": ROOT / "sliced" / "mounting-plate-dfa-h2d.gcode.3mf"}
BX, BZ = st.BORE * MM                                       # the bore's centre (x, z) in the plate's frame, mm
R = st.SLOT_W / 2 * MM                                      # 11.15 mm
LEAD_DX, LEAD_DZ = (v * MM for v in st.SLOT_LEAD)
Z1 = st.WALL["z1"] * MM                                     # the wall's top, 53.35 mm
WY0, WY1 = st.WALL["y0"] * MM, st.WALL["y1"] * MM           # the wall's front and back (motor's side) faces
BOSS_D = 2 * st.BOSS_R * MM                                 # 22 mm


def stl_min(path: pathlib.Path) -> np.ndarray:
    b = path.read_bytes()
    n = struct.unpack("<I", b[80:84])[0]
    a = np.frombuffer(b[84:84 + 50 * n], dtype=np.dtype([("n", "<3f4"), ("v", "<9f4"), ("a", "<u2")]))
    return a["v"].reshape(-1, 3).min(0).astype(float)


def plate_to_bed(z: zipfile.ZipFile) -> np.ndarray:
    """The shift from the plate's frame (mm) to the bed's, from the 3MF's own mesh and transforms."""
    model = z.read("3D/3dmodel.model").decode()
    t = np.zeros(3)
    for tag in re.findall(r"<(?:item|component)\b[^>]*>", model):
        m = re.search(r'transform="([^"]+)"', tag)
        if m:
            f = np.array(m.group(1).split(), float)
            assert np.allclose(f[:9], np.eye(3).ravel()), "the plate is turned on the bed; this script expects it as drawn"
            t += f[9:]
    obj = next(n for n in z.namelist() if n.startswith("3D/Objects/") and n.endswith(".model"))
    v = np.array(re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', z.read(obj).decode()), float)
    return v.min(0) + t - stl_min(STL)


def nominal_gap(zc: float) -> float:
    """The drawn slot's width (mm) at height zc in the plate's frame: the bore's chord, the slot, or the lead-in."""
    if zc <= BZ - R:
        return 0.0
    if zc < BZ:
        return 2 * np.sqrt(R ** 2 - (zc - BZ) ** 2)
    if zc < Z1 - LEAD_DZ:
        return 2 * R
    # doser_dfa.lead_in() runs its 2 mm out to 0.1 mm over the wall's top, not to the top itself
    return 2 * (R + LEAD_DX * (zc - (Z1 - LEAD_DZ)) / (LEAD_DZ + 0.1))


def faces(gcode: str, shift: np.ndarray) -> list[dict]:
    """Per layer: the x of the outer-wall runs along the slot's two faces, in the plate's frame."""
    out, z_layer, feat, pos = {}, None, None, np.zeros(2)
    xmin, xmax = BX - R - 3.0, BX + R + 3.0                 # a band around the slot, inside the wall's posts
    for line in gcode.splitlines():
        if line.startswith("; Z_HEIGHT:"):
            z_layer = float(line.split(":")[1])
            continue
        if line.startswith("; FEATURE:"):
            feat = line.split(":", 1)[1].strip()
            continue
        if not line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            continue
        word = dict((w[0], float(w[1:])) for w in line.split(";")[0].split()[1:] if w[0] in "XYEZ" and len(w) > 1)
        new = pos.copy()
        if "X" in word:
            new[0] = word["X"]
        if "Y" in word:
            new[1] = word["Y"]
        if (line.startswith("G1 ") and word.get("E", 0) > 0 and feat == "Outer wall" and z_layer is not None):
            a, b = pos - shift[:2], new - shift[:2]          # back into the plate's frame
            # a straight run across the wall's thickness, at least 3 mm of it, clear of the counterbore
            if abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) > 3.0 and xmin < a[0] < xmax:
                y_lo, y_hi = sorted((a[1], b[1]))
                if y_lo < WY1 - 1.0 and y_hi > WY0 + 1.0:
                    out.setdefault(z_layer, []).append(a[0])
        pos = new
    rows = []
    for zl, xs in sorted(out.items()):
        zc = zl - shift[2] - 0.1                            # the plate's frame, mid-layer (0.2 mm layers)
        if zc < BZ - R + 0.3:                               # below the bore: the motor's two lower screw holes
            continue
        left = [x for x in xs if x < BX]
        right = [x for x in xs if x > BX]
        if not left or not right:
            continue
        rows.append(dict(z_mm=round(zl, 2), z_plate_mm=round(zc, 2), left_x_mm=round(max(left), 3),
                         right_x_mm=round(min(right), 3), drawn_mm=round(nominal_gap(zc), 3)))
    return rows


def outer_runs(gcode: str, shift: np.ndarray):
    """Every straight outer-wall move, as (layer's top z, start, end) in the plate's frame (mm)."""
    z_layer, feat, pos = None, None, np.zeros(2)
    for line in gcode.splitlines():
        if line.startswith("; Z_HEIGHT:"):
            z_layer = float(line.split(":")[1])
        elif line.startswith("; FEATURE:"):
            feat = line.split(":", 1)[1].strip()
        elif line.startswith(("G0 ", "G1 ", "G2 ", "G3 ")):
            word = dict((w[0], float(w[1:])) for w in line.split(";")[0].split()[1:] if w[0] in "XYE" and len(w) > 1)
            new = pos.copy()
            new[0], new[1] = word.get("X", pos[0]), word.get("Y", pos[1])
            if line.startswith("G1 ") and word.get("E", 0) > 0 and feat == "Outer wall" and z_layer is not None:
                yield z_layer - shift[2], pos - shift[:2], new - shift[:2]
            pos = new


def other_fits(gcode: str, shift: np.ndarray, w: float) -> dict:
    """The other faces the motor slides past on its way down, as sliced: the outer rail's lip beside it, and the
    wall's back face and the stop, between which its body has to fit along its axis."""
    lip_x1, stop_y0, back_y1 = (st.RAIL_BOXES[2][1] * MM, st.RAIL_BOXES[3][2] * MM, WY1)
    rail_top = st.RAIL_TOP * MM
    lip, stop, back = [], [], []
    for zt, a, b in outer_runs(gcode, shift):
        zc = zt - 0.1
        along_y = abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) > 3.0
        along_x = abs(a[1] - b[1]) < 0.01 and abs(a[0] - b[0]) > 2.0
        # the lip's inner face, straight from the rail's top to where its 1.5 mm lead-in chamfer starts
        if along_y and abs(a[0] - (lip_x1 - w / 2)) < 0.3 and rail_top + 0.2 < zc < rail_top + 3.9 - 1.5 - 0.1:
            lip.append(a[0] + w / 2)
        # the stop's front face, below its 1.5 mm chamfer
        if along_x and abs(a[1] - (stop_y0 + w / 2)) < 0.3 and rail_top + 0.2 < zc < rail_top + 9.0 - 1.5 - 0.1:
            stop.append(a[1] - w / 2)
        # the wall's back face, beside the slot, above the bore and below the back chamfer
        if along_x and abs(a[1] - (back_y1 - w / 2)) < 0.3 and BZ < zc < Z1 - 1.1:
            back.append(a[1] + w / 2)
    m_x0, motor_l = st.M_X0 * MM, st.MOTOR_L * MM
    return dict(
        lip_face_x_mm=dict(drawn=round(lip_x1, 3), sliced=sorted({round(float(v), 3) for v in lip}), runs=len(lip)),
        lip_to_motor_side_mm=dict(drawn=round(float(m_x0 - lip_x1), 3), sliced=round(float(m_x0 - max(lip)), 3)),
        wall_back_y_mm=dict(drawn=round(back_y1, 3), sliced=sorted({round(float(v), 3) for v in back}), runs=len(back)),
        stop_y_mm=dict(drawn=round(stop_y0, 3), sliced=sorted({round(float(v), 3) for v in stop}), runs=len(stop)),
        room_along_motor_mm=dict(drawn=round(stop_y0 - back_y1 - motor_l, 3),
                                 sliced=round(float(min(stop) - max(back) - motor_l), 3)),
    )


def main() -> None:
    res, fig = {}, {}
    for name, path in SLICES.items():
        with zipfile.ZipFile(path) as z:
            cfg = json.loads(z.read("Metadata/project_settings.config"))
            gcode = z.read("Metadata/plate_1.gcode").decode()
            shift = plate_to_bed(z)
        w = float(cfg["outer_wall_line_width"])
        rows = faces(gcode, shift)
        for r in rows:
            r["sliced_mm"] = round(r["right_x_mm"] - r["left_x_mm"] - w, 3)
            r["sliced_minus_drawn_mm"] = round(r["sliced_mm"] - r["drawn_mm"], 3)
        straight = [r for r in rows if BZ < r["z_plate_mm"] < Z1 - LEAD_DZ]
        d = np.array([r["sliced_minus_drawn_mm"] for r in straight])
        centre = np.array([(r["left_x_mm"] + r["right_x_mm"]) / 2 for r in straight])
        res[name] = dict(
            file=str(path.relative_to(ROOT)),
            settings={k: cfg.get(k) for k in ("printer_settings_id", "outer_wall_line_width", "wall_sequence",
                                              "xy_hole_compensation", "xy_contour_compensation",
                                              "elefant_foot_compensation", "precise_outer_wall", "layer_height")},
            plate_to_bed_mm=[round(v, 3) for v in shift],
            straight_slot=dict(layers=len(straight), drawn_mm=round(2 * R, 3),
                               sliced_mm_min=round(2 * R + d.min(), 3), sliced_mm_max=round(2 * R + d.max(), 3),
                               sliced_minus_drawn_mm_mean=round(float(d.mean()), 4),
                               centre_off_drawn_mm=round(float(centre.mean() - BX), 3),
                               clearance_a_side_mm=round((2 * R + float(d.min()) - BOSS_D) / 2, 3)),
            other_fits=other_fits(gcode, shift, w),
            layers=rows)
        fig[name] = rows
    (HERE / "slot_fit.json").write_text(json.dumps(res, indent=1) + "\n")
    for name, r in res.items():
        s = r["straight_slot"]
        print(f"{name}: {s['layers']} layers of straight slot, sliced {s['sliced_mm_min']}-{s['sliced_mm_max']} mm "
              f"against {s['drawn_mm']} drawn; centre {s['centre_off_drawn_mm']:+} mm; "
              f"{s['clearance_a_side_mm']} mm a side for the {BOSS_D:.0f} mm boss")
        o = r["other_fits"]
        print(f"  lip {o['lip_to_motor_side_mm']} mm off the motor's side ({o['lip_face_x_mm']['runs']} runs); "
              f"room along the motor {o['room_along_motor_mm']} mm "
              f"(wall {o['wall_back_y_mm']['sliced']}, stop {o['stop_y_mm']['sliced']})")
    plot(fig)


def plot(fig: dict) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    f, (ax, ax2) = plt.subplots(1, 2, figsize=(10, 4.6), gridspec_kw=dict(width_ratios=(1.25, 1)))
    style = {"A1 mini": dict(marker="o", ms=6, mfc="none", mew=1.0, color="#2a6fdb"),
             "H2D": dict(marker=".", ms=4, color="#d9822b")}           # the same numbers: one ring, one dot
    for name, rows in fig.items():
        z = [r["z_plate_mm"] for r in rows]
        ax.plot([r["sliced_mm"] for r in rows], z, ls="none", label=f"{name}, as sliced", **style[name])
        ax2.plot([r["sliced_minus_drawn_mm"] for r in rows], z, ls="none", label=name, **style[name])
    zz = np.linspace(BZ - R + 0.05, Z1, 400)
    ax.plot([nominal_gap(v) for v in zz], zz, "k-", lw=0.8, label="as drawn")
    ax.axvline(BOSS_D, color="#888", ls=":", lw=1)
    ax.text(BOSS_D - 0.15, 40.0, f"the boss, {BOSS_D:.0f} mm", rotation=90, ha="right", va="center",
            fontsize=8, color="#555")
    ax.set_xlim(14, 27)
    ax.set_xlabel("the slot's width, mm")
    ax.set_ylabel("height in the plate, mm")
    ax.set_title("The slot, layer by layer", fontsize=10)
    ax.legend(fontsize=8, loc="upper left", frameon=False)
    ax2.axvline(0, color="k", lw=0.8)
    for v in (-0.15, 0.15):
        ax2.axvline(v, color="#888", ls=":", lw=1)
    ax2.text(-0.145, Z1 - 0.5, "0.15 mm:\nthe boss's\nclearance\na side", fontsize=7, color="#555", va="top")
    ax2.axhspan(BZ, Z1 - LEAD_DZ, color="#eee", zorder=0)
    ax2.set_xlim(-0.2, 0.2)
    ax2.set_ylim(*ax.get_ylim())
    ax2.set_xlabel("as sliced − as drawn, mm")
    ax2.set_title("The difference (grey: the straight slot)", fontsize=10)
    ax2.legend(fontsize=8, loc="lower right", frameon=False)
    for a in (ax, ax2):
        a.spines[["top", "right"]].set_visible(False)
    f.suptitle("Monday's plate: the motor's slot in Bambu Studio's G-code (outer-wall centrelines less one line width)",
               fontsize=10)
    f.tight_layout()
    f.savefig(HERE / "slot_fit.png", dpi=130)


if __name__ == "__main__":
    main()
