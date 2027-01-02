"""The motor picked out of its printed cradle when the hand is off to one side (#94): MuJoCo.

The cradle (fixtures.py) holds the motor on two supports, with a lip either side of each support 0.4 mm off the
motor's sides. The PiPER's two fingers close together, centred on the hand, so when the hand comes down off to one
side, one sleeve reaches the motor first and pushes it sideways. Within the lips' clearance the motor just slides
and the sleeves centre it. Past it, the motor is against a lip, and something has to give: the arm bends sideways
(its stiffness k), or the motor tips over the lip, since the sleeve pushes on it well above the lip's top.

This builds the cradle's supports, lips and stops from fixtures.motor_cradle's numbers, the motor as a box, and the
hand on three springs (k across, stiff along and up), with two 8 mm x 28 mm sleeves that close together at 16 N
on each side (PR #114's grip). Each run: down beside the motor with the sleeves open 40 mm (the tips 5.6 mm above its underside,
cell.py's grasp), close, then lift 20 mm. Picked means both sleeves on the motor and it came up level (under 2
degrees). Sides: the lips as first drawn (0.4 mm off the motor) and as fixtures.py now draws them
(1.0 mm). The arm's side load is k times how far the sleeves push the hand over.

    MUJOCO_GL=egl python monday/cradle_pick.py        # about 1 min: insertion/cradle_pick.json and .png
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

import mujoco
import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import animate_station as st  # noqa: E402
import cell  # noqa: E402

OUT = HERE / "insertion"
MM = 0.001
GRIP_N = 16.0
MU_SLEEVE, MU_CRADLE = 0.3, 0.35
DT = 0.0002
SLEEVE_T, SLEEVE_W = 0.008, 0.028
TIP_OVER_UNDERSIDE = (st.MOTOR_W / 2) - (0.020 - st.MG_DFA)     # 5.6 mm


def cradle_boxes(side_clear: float) -> list[tuple]:
    """fixtures.motor_cradle's supports, lips and stops (holder frame, m: x along the motor's axis)."""
    mx = cell.HOLDER_PICK[0]
    W, L = st.MOTOR_W, st.MOTOR_L
    zb = st.BIN_H
    sleeve, clear = SLEEVE_W / 2, 0.002
    front, back = mx - L / 2, mx + L / 2
    out = [(-cell.HOLDER_HALF[0], cell.HOLDER_HALF[0], -cell.HOLDER_HALF[1], cell.HOLDER_HALF[1], 0.0, 0.003)]
    for x0, x1 in ((front, mx - sleeve - clear), (mx + sleeve + clear, back)):
        out.append((x0, x1, -W / 2 + 0.001, W / 2 - 0.001, 0.003, zb))
        for s in (-1, 1):
            y0, y1 = s * (W / 2 + side_clear), s * (W / 2 + side_clear + 0.0025)
            out.append((x0, x1, min(y0, y1), max(y0, y1), 0.003, zb + 0.004))
    out.append((back + 0.0004, back + 0.0029, -W / 2 + 0.002, W / 2 - 0.002, 0.003, zb + 0.006))
    out.append((front - 0.0029, front - 0.0004, -W / 2 + 0.002, W / 2 - 0.002, 0.003, zb + 0.0025))
    return out


def scene_xml(side_clear: float, k: float) -> str:
    W, L, zb = st.MOTOR_W, st.MOTOR_L, st.BIN_H
    mx = cell.HOLDER_PICK[0]
    geoms = []
    for i, (x0, x1, y0, y1, z0, z1) in enumerate(cradle_boxes(side_clear)):
        geoms.append(f'<geom name="cradle{i}" type="box" pos="{(x0 + x1) / 2:.5f} {(y0 + y1) / 2:.5f} {(z0 + z1) / 2:.5f}" '
                     f'size="{(x1 - x0) / 2:.5f} {(y1 - y0) / 2:.5f} {(z1 - z0) / 2:.5f}" rgba="0.95 0.8 0.15 1" '
                     f'friction="{MU_CRADLE} 0.005 0.0001"/>')
    m = st.MOTOR_MASS
    I = [m / 12 * (W * W + W * W), m / 12 * (L * L + W * W), m / 12 * (L * L + W * W)]
    tip_z = zb + TIP_OVER_UNDERSIDE
    H = 0.040                                         # the sleeves' height modelled (from the tips up)
    ks = f'{k * 1000:.1f}'
    return f"""<mujoco model="motor out of its cradle">
  <option timestep="{DT}" gravity="0 0 -9.81" cone="elliptic" impratio="5"><flag multiccd="enable"/></option>
  <default><geom solref="0.002 1" solimp="0.95 0.99 0.0005" condim="3"/></default>
  <worldbody>
    <geom type="plane" size="0.2 0.2 0.01" rgba="0.9 0.9 0.9 1"/>
    {''.join(geoms)}
    <body name="motor" pos="{mx} 0 {zb + W / 2 + 0.0001}">
      <freejoint/>
      <inertial pos="0 0 0" mass="{m}" diaginertia="{I[0]:.3e} {I[1]:.3e} {I[2]:.3e}"/>
      <geom name="motor" type="box" size="{L / 2} {W / 2} {W / 2}" rgba="0.15 0.15 0.16 1" friction="{MU_SLEEVE} 0.005 0.0001"/>
    </body>
    <body name="hand" pos="{mx} 0 {tip_z + 0.030}">
      <joint name="hx" type="slide" axis="1 0 0" stiffness="200000" damping="400"/>
      <joint name="hy" type="slide" axis="0 1 0" stiffness="{ks}" damping="{2 * 0.7 * math.sqrt(k * 1000 * 0.6):.2f}"/>
      <joint name="hz" type="slide" axis="0 0 1" stiffness="200000" damping="400"/>
      <inertial pos="0 0 {H / 2}" mass="0.5" diaginertia="1e-3 1e-3 1e-3"/>
      <body name="fa" pos="0 0 0">
        <joint name="fa" type="slide" axis="0 -1 0" range="-0.001 0.030" damping="20"/>
        <inertial pos="0 0 0" mass="0.05" diaginertia="1e-5 1e-5 1e-5"/>
        <geom name="sleeve_a" type="box" pos="0 {0.020 + SLEEVE_T / 2} {H / 2}" size="{SLEEVE_W / 2} {SLEEVE_T / 2} {H / 2}"
              rgba="0.15 0.35 0.85 1" friction="{MU_SLEEVE} 0.005 0.0001"/>
      </body>
      <body name="fb" pos="0 0 0">
        <joint name="fb" type="slide" axis="0 1 0" range="-0.001 0.030" damping="20"/>
        <inertial pos="0 0 0" mass="0.05" diaginertia="1e-5 1e-5 1e-5"/>
        <geom name="sleeve_b" type="box" pos="0 {-0.020 - SLEEVE_T / 2} {H / 2}" size="{SLEEVE_W / 2} {SLEEVE_T / 2} {H / 2}"
              rgba="0.15 0.35 0.85 1" friction="{MU_SLEEVE} 0.005 0.0001"/>
      </body>
    </body>
  </worldbody>
  <equality><joint joint1="fb" joint2="fa" polycoef="0 1 0 0 0" solref="0.002 1"/></equality>
  <actuator><position name="grip" joint="fa" kp="4000" forcerange="{-2 * GRIP_N} {2 * GRIP_N}"/></actuator>
</mujoco>"""


def run(side_clear: float, k_n_mm: float, dy: float) -> dict:
    m = mujoco.MjModel.from_xml_string(scene_xml(side_clear, k_n_mm))
    d = mujoco.MjData(m)
    b = m.body("motor").id
    jy, jz = m.joint("hy").qposadr[0], m.joint("hz").qposadr[0]
    ga, gb = m.geom("sleeve_a").id, m.geom("sleeve_b").id
    gm = m.geom("motor").id
    # gravity on the hand and sleeves is carried by the vertical spring: offset its reference so it hangs at 0
    m_hand = 0.5 + 2 * 0.05
    sag = m_hand * 9.81 / 200000
    m.qpos_spring[jy] = dy
    d.qpos[jy] = dy
    m.qpos_spring[jz] = sag
    mujoco.mj_forward(m, d)
    tip0 = 0.030                                       # the hand starts with the tips 30 mm over the grasp height
    phases = [("down", 0.030 / 0.020), ("close", 0.6), ("lift", 0.020 / 0.020), ("hold", 0.3)]
    t_end = sum(p[1] for p in phases)
    n = int(t_end / DT)
    out = {"side_clear_mm": side_clear * 1000, "k_n_mm": k_n_mm, "dy_mm": round(dy * 1000, 2)}
    max_tilt, both, pushed = 0.0, False, 0.0
    p0 = d.xpos[b].copy()
    t = 0.0
    for i in range(n):
        t = i * DT
        t_down, t_close, t_lift = phases[0][1], phases[0][1] + phases[1][1], phases[0][1] + phases[1][1] + phases[2][1]
        # h: the tips' height over the grasp height. The hand's joint is 0 where it starts, tip0 up
        if t < t_down:
            h = tip0 * (1 - t / t_down)
            d.ctrl[0] = 0.0
        elif t < t_close:
            h = 0.0
            d.ctrl[0] = 0.030                          # told to close well past the motor: stops on it at 16 N
        elif t < t_lift:
            h = 0.020 * (t - t_close) / (t_lift - t_close)
        else:
            h = 0.020
        m.qpos_spring[jz] = (h - tip0) + sag
        mujoco.mj_step(m, d)
        R = d.xmat[b].reshape(3, 3)
        max_tilt = max(max_tilt, math.degrees(math.acos(max(-1.0, min(1.0, R[2, 2])))))
        if t_close - DT <= t < t_close:                # the arm's side load as the grip finishes closing
            pushed = (d.qpos[jy] - dy) * 1000
        if t_close - 0.05 < t < t_close:
            touch = set()
            for j in range(d.ncon):
                c = d.contact[j]
                if gm in (c.geom1, c.geom2):
                    touch.add(c.geom2 if c.geom1 == gm else c.geom1)
            both = ga in touch and gb in touch
    p1 = d.xpos[b]
    R = d.xmat[b].reshape(3, 3)
    tilt = math.degrees(math.acos(max(-1.0, min(1.0, R[2, 2]))))
    lifted = (p1[2] - p0[2]) * 1000
    ok = both and tilt < 2.0 and lifted > 15.0
    out.update({"picked": bool(ok), "both_sleeves_on_it": bool(both), "lifted_mm": round(float(lifted), 1),
                "end_tilt_deg": round(tilt, 2), "max_tilt_deg": round(max_tilt, 2),
                "motor_moved_across_mm": round(float((p1[1] - p0[1]) * 1000), 2),
                "hand_pushed_across_mm": round(float(pushed), 2),
                "side_load_on_arm_N": round(float(abs(pushed) * k_n_mm), 1),
                "why": "picked" if ok else ("tipped over a lip" if max_tilt > 5 else
                                            "not both sleeves on it" if not both else "not lifted level")})
    return out


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rows = []
    for side in (0.0004, 0.0010):
        for k in (2.0, 10.0, 50.0):
            for dy in (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0):
                r = run(side, k, dy * MM)
                rows.append(r)
        print(f"side {side * 1000} mm: {time.time() - t0:.0f} s", flush=True)

    def window(side, k):
        ok = [r["dy_mm"] for r in rows if r["side_clear_mm"] == side * 1000 and r["k_n_mm"] == k and r["picked"]]
        bad = [r["dy_mm"] for r in rows if r["side_clear_mm"] == side * 1000 and r["k_n_mm"] == k and not r["picked"]]
        return {"picked_up_to_mm": max(ok) if ok else None, "first_failure_mm": min(bad) if bad else None}

    res = {"_method": __doc__.split("\n\n")[1].replace("\n", " "),
           "runs": rows,
           "windows": {f"sides {s * 1000:g} mm, k {k:g} N/mm": window(s, k) for s in (0.0004, 0.0010)
                       for k in (2.0, 10.0, 50.0)},
           "wall_s": round(time.time() - t0, 1)}
    (OUT / "cradle_pick.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res["windows"], indent=1))


if __name__ == "__main__":
    main()
