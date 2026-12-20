"""How accurately the motor has to be let down into the changed plate (#94): MuJoCo, the plate's real lead-ins, and
a hand that gives like an arm does.

The motor goes into the plate straight down: its 22 mm boss runs 29 mm down a slot only 0.3 mm wider than it, its
front face lands flush against the wall's back face, and its underside lands on two rails, with a lip outside one
of them and a stop behind it. cell.py's runs put the motor exactly where it belongs, so they can't say how far off
the taught pose may be. This does. It builds only the plate's motor wall, slot, rails, lip and stop, with the
lead-ins doser_dfa.py cuts (the slot's 2 mm a side over 4 mm, 1.5 mm chamfers on the lip and the stop), and the
motor's contact shapes from animate_station.py. The motor hangs from the commanded pose on springs:

- across the motor (plate x, the line the fingers close along): the arm's own stiffness, k. The gripper's two
  fingers move together, so they can't give sideways;
- along the motor (plate y) and up and down: k (stiffer up and down), but the motor slips in the fingers once the
  force passes what the grip's friction holds, 2 x 0.3 x 16 N = 9.6 N (PR #114's grip, effort 2 of 5);
- turning: the wrist's stiffness, k times (40 mm)^2.

The fingers themselves aren't in the model. Their sleeves' tips pass 2.0 mm over the outer rail's lip at the
let-go height, so a run in which the motor slides more than that up in the fingers counts as a failure, even when
the motor then falls into place.

Each run lowers the motor from 40 mm over its seat at 20 mm/s to 0.3 mm over it (cell.py's plan), offset by
(dx, dy) and turned by dyaw, lets go, and waits 0.6 s. Seated means its underside ends within 0.3 mm of the
rails and it sits within 1 degree of square. k is unknown for the PiPER: 2, 10 and 50 N/mm span a light arm's
wrist to a stiff one. Measure it on Monday (a luggage scale on the fingers, a dial gauge or calipers on the
plate).

    MUJOCO_GL=egl python monday/insertion.py          # about 2 min: insertion/insertion.json, insertion.png
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time

import mujoco
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import animate_station as st  # noqa: E402

OUT = HERE / "insertion"
MU = 0.35                   # printed PLA on the motor's aluminium housing (the FE's 0.35)
GRIP_N = 16.0               # PR #114's GRIP_EFFORT_NM 2 of 5, where 5 is about 40 N
MU_GRIP = 0.3               # the sleeves on the motor's sides: low, as torques.py's slip check
F_SLIP = 2 * MU_GRIP * GRIP_N
LEVER = 0.040               # turning stiffness = k * LEVER^2
DROP = 0.040                # start this far over the seat: the motor's underside 7.8 mm over the wall's top
END = 0.0003                # stop this far over it (cell.py's plan)
SPEED = 0.020               # m/s down
DT = 0.0002
LEAD_DX, LEAD_DZ = st.SLOT_LEAD
CHAMFER = 0.0015            # doser_dfa.py: the lip's and the stop's lead-ins
# the sleeves hold the motor with their tips 1.7 mm over the outer rail's lip when it's seated (animate_station.MG_DFA),
# so 2.0 mm at the let-go height: a motor that slides further up in the fingers puts the tips on the lip
TIPS_OVER_LIP = (st.BORE[1] - (0.020 - st.MG_DFA)) - st.RAIL_BOXES[2][5] + END


def prism_xz(pts, y0, y1):
    """Vertices of a prism: an (x, z) outline from y0 to y1."""
    return [(x, y, z) for y in (y0, y1) for x, z in pts]


def prism_yz(pts, x0, x1):
    return [(x, y, z) for x in (x0, x1) for y, z in pts]


def box_v(x0, x1, y0, y1, z0, z1):
    return [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def chamfered_wall(pts, y0, y1, z1, c):
    """A wall piece (an (x, z) outline from y0 to y1) with its top back edge (y1, z1) chamfered c at 45 degrees:
    the front outline, the back outline cut off at z1 - c, and the top edge moved forward to y1 - c. MuJoCo takes
    the convex hull, which is exactly the chamfered piece."""
    if c <= 0:
        return prism_xz(pts, y0, y1)
    zc = z1 - c
    back = []
    for (xa, za), (xb, zb) in zip(pts, pts[1:] + pts[:1]):        # the outline cut at zc (Sutherland-Hodgman)
        if za <= zc + 1e-12:
            back.append((xa, za))
        if (za - zc) * (zb - zc) < 0:
            back.append((xa + (xb - xa) * (zc - za) / (zb - za), zc))
    top = [(x, y1 - c, z) for x, z in pts if z >= z1 - 1e-12]
    return [(x, y0, z) for x, z in pts] + [(x, y1, z) for x, z in back] + top


def plate_pieces(back_chamfer: float = 0.0) -> dict[str, list]:
    """The motor's side of the changed plate, as convex pieces (plate frame, m), from animate_station's numbers and
    doser_dfa.py's lead-ins. back_chamfer: a 45-degree chamfer that size on the wall's top back edge (a proposed
    change; the plate as drawn has none)."""
    w, (bx, bz) = st.WALL, st.BORE
    r = st.SLOT_W / 2
    z1, y0, y1 = w["z1"], w["y0"], w["y1"]
    outer, ext, lip, stop, inner = st.RAIL_BOXES
    P = {
        # the wall either side of the slot, each with its half of the lead-in
        "wall_l": chamfered_wall([(w["x0"], 0.006), (bx - r, 0.006), (bx - r, z1 - LEAD_DZ), (bx - r - LEAD_DX, z1),
                                  (w["x0"], z1)], y0, y1, z1, back_chamfer),
        "wall_r": chamfered_wall([(bx + r, 0.006), (w["x1"], 0.006), (w["x1"], z1), (bx + r + LEAD_DX, z1),
                                  (bx + r, z1 - LEAD_DZ)], y0, y1, z1, back_chamfer),
        # under the bore: its round bottom as a flat one at the same depth
        "wall_b": box_v(bx - r, bx + r, y0, y1, 0.006, bz - r),
        "rail_o": box_v(*outer),
        "rail_ext": box_v(*ext),
        "rail_i": box_v(*inner),
        # the lip, its top inner edge chamfered
        "lip": prism_xz([(lip[0], lip[4]), (lip[1], lip[4]), (lip[1], lip[5] - CHAMFER), (lip[1] - CHAMFER, lip[5]),
                         (lip[0], lip[5])], lip[2], lip[3]),
        # the stop behind the motor, its top front edge chamfered
        "stop": prism_yz([(stop[2], stop[4]), (stop[3], stop[4]), (stop[3], stop[5]), (stop[2] + CHAMFER, stop[5]),
                          (stop[2], stop[5] - CHAMFER)], stop[0], stop[1]),
    }
    return P


def scene_xml(back_chamfer: float = 0.0) -> str:
    W, L = st.MOTOR_W, st.MOTOR_L
    assets, geoms = [], []
    for name, verts in plate_pieces(back_chamfer).items():
        v = " ".join(f"{a:.6f}" for p in verts for a in p)
        assets.append(f'<mesh name="{name}" vertex="{v}"/>')
        geoms.append(f'<geom name="{name}" type="mesh" mesh="{name}" rgba="0.85 0.55 0.2 1"/>')
    # the motor, its body's centre at its origin, axis along +y, boss out of -y (animate_station.motor_geoms)
    mg = [f'<geom name="m_body" type="box" size="{W / 2} {L / 2} {W / 2}" rgba="0.15 0.15 0.16 1"/>',
          f'<geom name="m_boss" type="cylinder" pos="0 {-L / 2 - st.BOSS_L / 2:.5f} 0" euler="1.5708 0 0" '
          f'size="{st.BOSS_R} {st.BOSS_L / 2}" rgba="0.7 0.7 0.72 1"/>',
          f'<geom name="m_lead" type="box" pos="{-W / 2 - 0.0015:.5f} 0.01785 0" size="0.0015 0.0025 0.006" '
          f'rgba="0.3 0.3 0.3 1"/>']
    m = st.MOTOR_MASS
    I = [m / 12 * (L * L + W * W), m / 12 * (2 * W * W), m / 12 * (L * L + W * W)]
    return f"""<mujoco model="motor into the changed plate">
  <option timestep="{DT}" gravity="0 0 -9.81" cone="elliptic" impratio="5">
    <flag multiccd="enable"/>
  </option>
  <default><geom friction="{MU} 0.005 0.0001" solref="0.002 1" solimp="0.95 0.99 0.0005" condim="3"/></default>
  <asset>{''.join(assets)}</asset>
  <worldbody>
    <geom name="bench" type="plane" size="0.2 0.2 0.01" rgba="0.9 0.9 0.9 1"/>
    {''.join(geoms)}
    <body name="motor" pos="0 0 0.2">
      <freejoint/>
      <inertial pos="0 0 0" mass="{m}" diaginertia="{I[0]:.3e} {I[1]:.3e} {I[2]:.3e}"/>
      {''.join(mg)}
    </body>
  </worldbody>
</mujoco>"""


def seat() -> np.ndarray:
    return np.array(st.MOTOR_IN_PLATE, float)


def rotvec(R: np.ndarray) -> np.ndarray:
    """The rotation vector of R (axis times angle)."""
    a = math.acos(max(-1.0, min(1.0, (np.trace(R) - 1) / 2)))
    if a < 1e-9:
        return np.zeros(3)
    v = np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return v * a / (2 * math.sin(a))


def run(m: mujoco.MjModel, dx: float, dy: float, dyaw_deg: float, k_n_mm: float) -> dict:
    """One insertion: the hand comes down offset by (dx, dy) m and turned dyaw, with stiffness k (N/mm)."""
    d = mujoco.MjData(m)
    b = m.body("motor").id
    k = k_n_mm * 1000.0
    K = np.array([k, k, 3 * k])                        # up and down: stiffer
    Kr = np.array([10, 10, 1.0]) * k * LEVER ** 2      # tilting is held by both sleeves' faces; turning, the wrist
    mass = st.MOTOR_MASS
    C = 2 * 0.7 * np.sqrt(K * mass)                    # damped at 0.7 of critical
    Ir = np.diag(m.body_inertia[b])
    Cr = 2 * 0.7 * np.sqrt(Kr * Ir.diagonal().max())
    s = seat()
    target0 = s + np.array([dx, dy, 0.0])
    yaw = math.radians(dyaw_deg)
    Rc = np.array([[math.cos(yaw), -math.sin(yaw), 0], [math.sin(yaw), math.cos(yaw), 0], [0, 0, 1.0]])
    slip = np.zeros(3)                                 # how far the motor has slid in the fingers (y, z)
    d.qpos[0:3] = target0 + np.array([0, 0, DROP])
    d.qpos[3:7] = st.mat2quat(Rc)
    mujoco.mj_forward(m, d)
    t_down = (DROP - END) / SPEED
    T = t_down + 0.25 + 0.6
    n = int(T / DT)
    peak = {"Fx": 0.0, "Fy": 0.0, "Fz_push": 0.0, "slipped_mm": 0.0, "slip_up_mm": 0.0}
    released = False
    at_release, touching = None, set()
    for i in range(n):
        t = i * DT
        h = DROP - min(t / t_down, 1.0) * (DROP - END)
        hold = t < t_down + 0.25
        p = d.xpos[b].copy()
        R = d.xmat[b].reshape(3, 3).copy()
        if hold:
            pc = target0 + np.array([0, 0, h]) + slip
            e = pc - p
            F = K * e - C * d.qvel[0:3] + np.array([0, 0, mass * 9.81])
            # the motor slides in the fingers along its axis (y) and up and down (z), past the grip's friction
            for ax in (1, 2):
                f_spring = F[ax] - (mass * 9.81 if ax == 2 else 0.0)
                if abs(f_spring) > F_SLIP:
                    over = (abs(f_spring) - F_SLIP) / K[ax]
                    slip[ax] -= math.copysign(over, f_spring)
                    F[ax] = math.copysign(F_SLIP, f_spring) + (mass * 9.81 if ax == 2 else 0.0)
            er = rotvec(Rc @ R.T)
            tau = Kr * er - Cr * d.qvel[3:6]
            peak["Fx"] = max(peak["Fx"], abs(F[0]))
            peak["Fy"] = max(peak["Fy"], abs(F[1]))
            peak["Fz_push"] = max(peak["Fz_push"], max(0.0, -(F[2] - mass * 9.81)))
            peak["slipped_mm"] = max(peak["slipped_mm"], float(np.abs(slip).max() * 1000))
            peak["slip_up_mm"] = max(peak["slip_up_mm"], float(slip[2] * 1000))
            d.xfrc_applied[b, 0:3] = F
            d.xfrc_applied[b, 3:6] = tau
        else:
            if not released:
                released = True
                # what holds it up as the fingers let go, if anything
                at_release = (d.xpos[b] - s) * 1000
                touching = set()
                for j in range(d.ncon):
                    c = d.contact[j]
                    for g1, g2 in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                        if m.geom_bodyid[g1] == b and m.geom_bodyid[g2] != b:
                            touching.add(m.geom(g2).name)
            d.xfrc_applied[b, :] = 0.0
        mujoco.mj_step(m, d)
        if not np.all(np.isfinite(d.qpos)):
            return {"dx_mm": dx * 1000, "dy_mm": dy * 1000, "dyaw_deg": dyaw_deg, "k_n_mm": k_n_mm,
                    "seated": False, "why": "unstable"}
    p = d.xpos[b]
    R = d.xmat[b].reshape(3, 3)
    off = (p - s) * 1000
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, R[2, 2]))))
    turn = math.degrees(math.atan2(R[1, 0], R[0, 0]))
    ok = abs(off[2]) < 0.3 and tilt < 1.0 and peak["slip_up_mm"] <= TIPS_OVER_LIP * 1000
    names = {"wall_l": "the wall's top", "wall_r": "the wall's top", "wall_b": "the bore", "lip": "the lip",
             "stop": "the stop", "rail_o": "the rails", "rail_i": "the rails", "rail_ext": "the rails"}
    held_up = sorted({names.get(g, g) for g in touching} - {"the rails", "the bore", "bench"})
    if ok:
        why = "seated"
    elif peak["slip_up_mm"] > TIPS_OVER_LIP * 1000:
        why = (f"slid {peak['slip_up_mm']:.1f} mm up in the fingers: the sleeves' tips would hit the lip"
               + (", though it then fell into place" if abs(off[2]) < 0.3 and tilt < 1.0 else ""))
    elif at_release is not None and at_release[2] > 0.6:
        why = "held up " + f"{at_release[2] - END * 1000:.1f} mm as it was let go" + (
            ", on " + " and ".join(held_up) if held_up else "")
    else:
        why = "tipped as it was let go"
    return {"dx_mm": round(dx * 1000, 2), "dy_mm": round(dy * 1000, 2), "dyaw_deg": dyaw_deg, "k_n_mm": k_n_mm,
            "seated": bool(ok), "why": why,
            "end_off_mm": [round(float(v), 2) for v in off], "end_tilt_deg": round(tilt, 2),
            "end_turn_deg": round(turn, 2),
            "at_release_off_mm": [round(float(v), 2) for v in at_release] if at_release is not None else None,
            "peak_side_N": round(peak["Fx"], 1), "peak_along_N": round(peak["Fy"], 1),
            "peak_push_N": round(peak["Fz_push"], 1), "slipped_in_fingers_mm": round(peak["slipped_mm"], 2),
            "slipped_up_mm": round(peak["slip_up_mm"], 2)}


def figure(res: dict, path: pathlib.Path) -> None:
    """Where the motor may be let go (two outcome maps at k = 10 N/mm) and the push it takes (each stiffness)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
    GOOD, BAD = "#0aac23", "#dc3c3d"
    SERIES = ["#257de0", "#f47230", "#00b894"]
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.titlesize": 10, "axes.titleweight": "bold"})
    fig, ax = plt.subplots(1, 3, figsize=(14, 4.6), gridspec_kw={"width_ratios": [1.3, 1.0, 1.15]})

    def outcome_map(a, rows, xkey, xlabel, title):
        for r in rows:
            if r["seated"]:
                a.scatter(r[xkey], r["dy_mm"], s=46, marker="o", color=GOOD, edgecolor="white", linewidth=1.5,
                          zorder=3)
            else:
                a.scatter(r[xkey], r["dy_mm"], s=46, marker="X", color=BAD, edgecolor="white", linewidth=1.0,
                          zorder=3)
        a.axhline(0, color=INK2, lw=1, ls=(0, (4, 3)), zorder=1)
        a.set_xlabel(xlabel)
        a.set_ylabel("let go this far back from flush with the wall (mm)")
        a.set_title(title, loc="left")
        a.grid(color=GRID, lw=0.8, zorder=0)
        a.set_axisbelow(True)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)

    outcome_map(ax[0], res["map"], "dx_mm", "across the motor (mm; − = toward the lip)",
                "Where it can be let go, square (k = 10 N/mm)")
    outcome_map(ax[1], res["map_turned"], "dyaw_deg", "turned this far (degrees)",
                "Turned (k = 10 N/mm)")
    h1 = ax[0].scatter([], [], s=46, marker="o", color=GOOD, edgecolor="white", label="seats")
    h2 = ax[0].scatter([], [], s=46, marker="X", color=BAD, edgecolor="white",
                       label="doesn't: held up on the wall's top or the stop, or the sleeves' tips reach the lip")
    fig.legend(handles=[h1, h2], loc="lower left", bbox_to_anchor=(0.04, 0.06), frameon=False, ncol=2,
               fontsize=8.5)

    a = ax[2]
    ks = sorted({r["k_n_mm"] for r in res["across"]})
    for i, k in enumerate(ks):
        rows = sorted([r for r in res["across"] if r["k_n_mm"] == k], key=lambda r: r["dx_mm"])
        x = [r["dx_mm"] for r in rows]
        y = [r["peak_push_N"] for r in rows]
        a.plot(x, y, color=SERIES[i], lw=2, zorder=2, label=f"k = {k:g} N/mm")
        ok = [r for r in rows if r["seated"]]
        bad = [r for r in rows if not r["seated"]]
        a.scatter([r["dx_mm"] for r in ok], [r["peak_push_N"] for r in ok], s=34, color=SERIES[i],
                  edgecolor="white", linewidth=1.5, zorder=3)
        a.scatter([r["dx_mm"] for r in bad], [r["peak_push_N"] for r in bad], s=40, marker="X", color=SERIES[i],
                  edgecolor="white", linewidth=1.0, zorder=3)
    a.axhline(F_SLIP, color=INK2, lw=1, ls=(0, (4, 3)), label=f"{F_SLIP:.1f} N: the motor slides up in the fingers")
    a.legend(loc="upper center", frameon=False, ncol=2, fontsize=8)
    a.set_xlabel("across the motor (mm), let go 0.5 mm back")
    a.set_ylabel("peak push down on the motor (N)")
    a.set_title("The push it takes, by the arm's stiffness", loc="left")
    a.grid(color=GRID, lw=0.8)
    a.set_axisbelow(True)
    a.set_ylim(0, 14.5)
    a.set_xlim(min(r["dx_mm"] for r in res["across"]) - 0.2, max(r["dx_mm"] for r in res["across"]) + 0.2)
    for sp in ("top", "right"):
        a.spines[sp].set_visible(False)
    fig.text(0.01, 0.01, "MuJoCo: the plate's wall, slot, rails, lip and stop with doser_dfa.py's lead-ins, and the motor "
             "on springs from the commanded pose (k across, the grip's friction along and up). Right: × didn't seat. "
             "monday/insertion.py", fontsize=7.5, color=INK2)
    fig.subplots_adjust(left=0.05, right=0.99, bottom=0.25, top=0.92, wspace=0.25)
    fig.savefig(path, dpi=90)
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--figure", action="store_true", help="only redraw insertion.png from insertion.json")
    a = ap.parse_args()
    if a.figure:
        figure(json.loads((OUT / "insertion.json").read_text()), OUT / "insertion.png")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    m = mujoco.MjModel.from_xml_string(scene_xml())
    t0 = time.time()
    ks = [10.0] if a.quick else [2.0, 10.0, 50.0]
    xs = [-2.5, -2.0, -1.5, -1.0, -0.5, -0.25, 0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 2.5]
    ys = [-0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 2.5, 3.0]
    yaws = [-3.0, -2.0, -1.0, 0.0, 1.0, 2.0, 3.0]
    if a.quick:
        xs, ys, yaws = [-1.0, 0.0, 1.0], [-0.25, 0.3], [0.0, 2.0]
    res = {"_method": __doc__.split("\n\n")[1].replace("\n", " "),
           "_assumed": {"mu_plate_motor": MU, "grip_N": GRIP_N, "mu_grip": MU_GRIP, "slip_N": F_SLIP,
                        "turning_lever_m": LEVER, "speed_mm_s": SPEED * 1000, "start_over_seat_mm": DROP * 1000,
                        "let_go_over_seat_mm": END * 1000},
           "_geometry_mm": {"slot_clearance_a_side": round((st.SLOT_W / 2 - st.BOSS_R) * 1000, 2),
                            "slot_lead_in": [LEAD_DX * 1000, LEAD_DZ * 1000],
                            "lip_clearance": round((st.RAIL_BOXES[2][1] - st.M_X0) * -1000, 2),
                            "lip_and_stop_chamfer": CHAMFER * 1000,
                            "stop_clearance": round((st.STOP_Y - st.WALL["y1"] - st.MOTOR_L) * 1000, 2)},
           "across": [], "along": [], "turned": []}
    def window(rows, key):
        ok = [r[key] for r in rows if r["seated"]]
        return [min(ok), max(ok)] if ok else None

    BACK = 0.0005                                      # across and turned: 0.5 mm back from flush (see along)
    for k in ks:
        for x in xs:
            res["across"].append(run(m, x / 1000, BACK, 0.0, k))
        for y in ys:
            res["along"].append(run(m, 0.0, y / 1000, 0.0, k))
        for yw in yaws:
            res["turned"].append(run(m, 0.0, BACK, yw, k))
        print(f"k {k}: {time.time() - t0:.0f} s", flush=True)
    res["map"], res["map_turned"] = [], []
    for x in (xs if not a.quick else []):
        for y in ys:
            res["map"].append(run(m, x / 1000, y / 1000, 0.0, 10.0))
    for yw in (yaws if not a.quick else []):
        for y in ys:
            res["map_turned"].append(run(m, 0.0, y / 1000, yw, 10.0))
    # the change this suggests: a chamfer on the wall's top back edge, where the motor's front face comes down
    if not a.quick:
        for c in (0.001,):
            mc = mujoco.MjModel.from_xml_string(scene_xml(c))
            key = f"wall_back_chamfer_{c * 1000:g}mm"
            res[key] = {"along": [run(mc, 0.0, y / 1000, 0.0, 10.0) for y in ys],
                        "map_turned": [run(mc, 0.0, y / 1000, yw, 10.0) for yw in yaws for y in ys]}
            res[key]["window_k10"] = {"along_mm": window(res[key]["along"], "dy_mm"),
                                      "turned_deg (0.5 mm back)": window([r for r in res[key]["map_turned"]
                                                                          if r["dy_mm"] == 0.5], "dyaw_deg")}
            print(key, json.dumps(res[key]["window_k10"]), flush=True)
    res["wall_s"] = round(time.time() - t0, 1)

    res["windows"] = {f"k {k:g} N/mm": {
        "across_mm (0.5 mm back)": window([r for r in res["across"] if r["k_n_mm"] == k], "dx_mm"),
        "along_mm (+ = away from the wall)": window([r for r in res["along"] if r["k_n_mm"] == k], "dy_mm"),
        "turned_deg": window([r for r in res["turned"] if r["k_n_mm"] == k], "dyaw_deg")} for k in ks}
    name = "insertion-quick.json" if a.quick else "insertion.json"
    (OUT / name).write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["windows"], indent=1))
    if not a.quick:
        figure(res, OUT / "insertion.png")


if __name__ == "__main__":
    main()
