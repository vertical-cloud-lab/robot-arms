"""Read the gripper's state off can0 without sending anything (piper_init=False): its reading,
measured effort and status flags, sampled for 3 s."""
import time
from piper_sdk import C_PiperInterface_V2
p = C_PiperInterface_V2("can0")
p.ConnectPort(can_init=False, piper_init=False, start_thread=True)
time.sleep(1.0)
for _ in range(6):
    g = p.GetArmGripperMsgs().gripper_state
    fs = g.foc_status
    flags = {k: getattr(fs, k) for k in dir(fs) if not k.startswith("_") and isinstance(getattr(fs, k), bool)}
    on = [k for k, v in flags.items() if v]
    print(f"gripper reading {g.grippers_angle / 1000.0:.2f} mm, effort {g.grippers_effort / 1000.0:.3f} N m, "
          f"flags on: {on}", flush=True)
    time.sleep(0.5)
