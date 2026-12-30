"""Read the arm's state off can0 without sending anything (piper_init=False): joints, gripper,
and each motor's current and driver/motor temperatures."""
import time
from piper_sdk import C_PiperInterface_V2
p = C_PiperInterface_V2("can0")
p.ConnectPort(can_init=False, piper_init=False, start_thread=True)
time.sleep(1.5)
j = p.GetArmJointMsgs().joint_state
print("joints:", [round(getattr(j, f"joint_{k}") / 1000.0, 2) for k in range(1, 7)])
g = p.GetArmGripperMsgs().gripper_state
print("gripper reading mm:", round(g.grippers_angle / 1000.0, 1))
hs = p.GetArmHighSpdInfoMsgs()
ls = p.GetArmLowSpdInfoMsgs()
for k in range(1, 7):
    h = getattr(hs, f"motor_{k}")
    l = getattr(ls, f"motor_{k}")
    print(f"J{k}: current {h.current / 1000.0:.2f} A, driver {l.foc_temp} C, motor {l.motor_temp} C, "
          f"bus {getattr(l, 'bus_current', 0) / 1000.0:.2f} A, vol {l.vol / 10.0:.1f} V")
st = p.GetArmStatus().arm_status
print("ctrl_mode", st.ctrl_mode, "arm_status", st.arm_status, "mode_feed", st.mode_feed,
      "motion_status", st.motion_status, "err", getattr(st, "err_code", None))
