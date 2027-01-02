#!/usr/bin/env python3
"""Step 2 of plan_dfa(), as this PR's own MuJoCo simulation runs it: the joint path to replay elsewhere.

Runs animate_station.py's plan_dfa() at 50 frames a second (one frame per 50 Hz control step of
RoboSimStudio's MUJOCO_500HZ) and writes step2_plan.json:

- the arm's six joint angles and the gripper's opening at every frame of step 2, "Motor bin -> cradle";
- where the plate, motor and clip are when step 2 starts and when it ends;
- the frames at which the plan closes on the motor and lets it go.

    pip install mujoco==3.15.0 numpy pillow cadquery     # cadquery tessellates the motor and camera mount, once
    python robosimstudio/pr_step2.py                      # from bom/station-concept/
    python robosimstudio/pr_step2.py --seat-dy 0.0005     # aim the motor 0.5 mm behind its seat (toward its stop)
"""

from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import animate_station as st  # noqa: E402

FPS = 50
STEP = "2/5"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seat-dy", type=float, default=0.0,
                    help="aim the motor this far behind its seat along its axis [m]; the stop is 0.7 mm behind it")
    a = ap.parse_args()
    seat_true = st.MOTOR_IN_PLATE.copy()
    st.MOTOR_IN_PLATE = seat_true + np.array([0.0, a.seat_dy, 0.0])   # read by plan_dfa() for seat_m
    model_dir = st.fetch_assets()
    m = st.build(model_dir, "dfa")
    sim = st.Sim(m, FPS)
    # record the gripper's commanded opening with each frame
    widths = []
    step_to = sim._step_to

    def _step_to(q1, w1):
        step_to(q1, w1)
        widths.append(float(w1))

    sim._step_to = _step_to
    welds = []
    weld = sim._weld

    def _weld(name, body1, body2, on):
        welds.append({"frame": len(sim.frames), "name": name, "on": bool(on), "step": sim.ui["step"]})
        weld(name, body1, body2, on)

    sim._weld = _weld
    st.plan_dfa(sim)
    assert len(widths) == len(sim.frames), (len(widths), len(sim.frames))

    idx = [i for i, f in enumerate(sim.frames) if f["ui"]["step"] == STEP]
    i0, i1 = idx[0], idx[-1]
    qadr, f7 = sim.arm.qadr, sim.f7
    d = st.mujoco.MjData(m)

    def poses(frame):
        d.qpos[:] = sim.frames[frame]["qpos"]
        st.mujoco.mj_kinematics(m, d)
        out = {}
        for name in ("plate", "motor", "clip"):
            b = m.body(name).id
            out[name] = {"pos": [round(float(v), 6) for v in d.xpos[b]],
                         "quat_wxyz": [round(float(v), 6) for v in d.xquat[b]]}
        return out

    before = i0 - 1   # the last frame of step 1: the state step 2 starts from
    plan = {
        "source": "animate_station.py plan_dfa(), step 2/5: motor bin -> cradle",
        "fps": FPS,
        "speed": st.SPEED,
        "joint_names": [f"joint{i}" for i in range(1, 7)],
        "q_start": [round(float(v), 6) for v in sim.frames[before]["qpos"][qadr]],
        "width_start": round(widths[before], 6),
        "q": [[round(float(v), 6) for v in sim.frames[i]["qpos"][qadr]] for i in idx],
        "width": [round(widths[i], 6) for i in idx],
        "finger_q7": [round(float(sim.frames[i]["qpos"][f7]), 6) for i in idx],
        "welds": [w | {"frame": w["frame"] - i0} for w in welds if w["step"] == STEP],
        "start": poses(before),
        "end": poses(i1),
        "seat_motor_in_plate": [round(float(v), 6) for v in seat_true],
        "aimed_behind_seat_m": a.seat_dy,
        "motor_mg": st.MG_DFA,
    }
    out = HERE / ("step2_plan.json" if not a.seat_dy else f"step2_plan_back{a.seat_dy * 1000:g}mm.json")
    out.write_text(json.dumps(plan, indent=1))
    print(f"step 2: frames {i0}..{i1} ({len(idx)} frames, {len(idx) / FPS:.2f} s at {FPS} fps)")
    print("welds:", plan["welds"])
    print("motor start", plan["start"]["motor"], "end", plan["end"]["motor"])
    print("wrote", out)


if __name__ == "__main__":
    main()
