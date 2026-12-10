#!/usr/bin/env python3
"""Read the arm's own limits and protections: what the PiPER's firmware enforces, whatever any
script asks of it (LIMITS.md, "The arm's own protections"). Read-only: it sends only queries,
never a setting or a move, and the motors stay off.

    ~/piper-venv/bin/python ~/arm_power.py run -- ~/piper-venv/bin/python arm_limits.py

It prints, for each joint:
- the collision protection level (0 = off, 1-8 = on, 1 the most sensitive). If a level trips,
  the arm stops and reports a collision; the workflow then grades the run F and stops;
- the firmware's angle limits and top speed, and its acceleration limit;
- the motor driver's temperature and its protection flags (over-current, stall, collision ...).
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Arm Control"))
import Up_and_Down as UD  # noqa: E402


def ask(piper, send, read, ready, timeout_s=1.0):
    """Send a query, then wait for its answer (ready(answer) is True once it has come)."""
    for _ in range(3):
        send()
        t0 = time.time()
        while time.time() - t0 < timeout_s:
            answer = read()
            if ready(answer):
                return answer
            time.sleep(0.05)
    return None


def main(can="can0"):
    from piper_sdk import C_PiperInterface_V2
    piper = C_PiperInterface_V2(can)
    piper.ConnectPort()
    if not UD.wait_for_feedback(piper):
        raise SystemExit("no joint feedback: is the arm powered (arm_power.py run)?")
    time.sleep(0.5)
    if any(piper.GetArmEnableStatus()):
        raise SystemExit("the motors are on: something else is driving the arm; not asking")
    print(f"joints (deg): {UD.fmt(UD.joints_deg(piper))}")
    st = piper.GetArmStatus().arm_status
    print(f"arm status {st.arm_status}, error code {st.err_code}")

    crash = ask(piper, lambda: piper.ArmParamEnquiryAndConfig(param_enquiry=0x02),
                piper.GetCrashProtectionLevelFeedback, lambda a: a.time_stamp > 0)
    if crash is None:
        print("collision protection levels: no answer")
    else:
        c = crash.crash_protection_level_feedback
        levels = [getattr(c, f"joint_{i}_protection_level") for i in range(1, 7)]
        print("collision protection level (J1-J6, 0 = off, 1 = most sensitive): "
              + ", ".join(f"J{i} {v}" for i, v in enumerate(levels, 1)))

    print("firmware limits per joint:")
    for i in range(1, 7):
        t0 = time.time()
        lim = ask(piper, lambda: piper.SearchMotorMaxAngleSpdAccLimit(i, 0x01),
                  piper.GetCurrentMotorAngleLimitMaxVel,
                  lambda a: a.time_stamp > t0 and a.current_motor_angle_limit_max_vel.motor_num == i)
        acc = ask(piper, lambda: piper.SearchMotorMaxAngleSpdAccLimit(i, 0x02),
                  piper.GetCurrentMotorMaxAccLimit,
                  lambda a: a.time_stamp > t0 and a.current_motor_max_acc_limit.joint_motor_num == i)
        line = f"  J{i}:"
        if lim is None:
            line += " angle and speed: no answer"
        else:
            m = lim.current_motor_angle_limit_max_vel
            line += (f" angle {m.min_angle_limit / 10:g} to {m.max_angle_limit / 10:g} deg,"
                     f" top speed {m.max_joint_spd / 1000 * 57.2958:.0f} deg/s")
        if acc is None:
            line += ", acceleration: no answer"
        else:
            line += (f", acceleration "
                     f"{acc.current_motor_max_acc_limit.max_joint_acc / 1000 * 57.2958:.0f} deg/s^2")
        print(line)

    low = piper.GetArmLowSpdInfoMsgs()
    print("motor drivers (temperatures in C; flags that are set):")
    for i in range(1, 7):
        m = getattr(low, f"motor_{i}")
        flags = [k for k, v in vars(m.foc_status).items() if v and k != "driver_enable_status"]
        print(f"  J{i}: {m.vol / 10:.1f} V, driver {m.foc_temp}, motor {m.motor_temp}, "
              f"flags {flags or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
