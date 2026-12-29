"""Workflow 1.1's numbers: what changes from workflow 1's settings.py, and the impedance steps.

apply() writes the changed values into workflow 1's settings module (`import settings as S`), so
workflow 1's code (auger_test.Plan, cycle_test's loop, the checks) runs on them unchanged. Call it
before importing workflow 1's cycle_test: its speed factor reads settings.py's speeds at import.
Everything not listed here is workflow 1's (../Powder-Doser Workflow 1/settings.py).

Where each number comes from (PR #83 unless it says otherwise):
- Speeds: 3x workflow 1's 1x speeds. 3x was "the speed it should run at" (7612436072): 12 legs
  at 3x and 4 more at 5-21x, no stop. It never became the default and never had a long run, so
  watch the first 20-30 minutes.
- TCP_CAP_MM_S 250: ISO 10218-1's reduced speed. The 3x run peaked at 158 mm/s; 50% and up
  reached 340 mm/s (session-20261212/speed/).
- JOINT_DEG_S2 286: AgileX's ceiling, JointMaxAccConfig's top (5 rad/s^2). Workflow 1's
  --arm-accel uses the same number, read over 60 ms. Here the timing itself never asks a joint
  for more, so nothing has to be stretched afterwards.
- PULL_FREE_MM 30: the auger came free of the clips 28 mm into the pull (7601588478). The pull
  stops being slow once the spring says it is free, not at PULL_MM (70).
- SLOW_ZONE_MM 30: the last 30 mm before a grasp or a release are slow, not the last 70
  (APPROACH_MM). That's 7604159224's "APPROACH_MM 70 -> 30", done as a speed zone inside one
  move rather than a separate stop.
- GRIPPER_*: workflow 1 moves the gripper's target at 40 mm/s and then waits 0.3 s to be sure it
  stopped, about 10 s per round trip. Here it opens at 100 mm/s, closes fast until 6 mm short
  of the tube and at 40 mm/s from there, stops waiting after 0.15 s still, and opens while the
  arm is moving whenever nothing is between the fingers.
"""
import impedance as I

# ---------------------------------------------------------------- speeds (applied to settings.py)
SPEED_BASE = 3.0                  # workflow 1's 1x speeds times this
MOVE_MM_S_1X, APPROACH_MM_S_1X, PULL_MM_S_1X, JOINT_DEG_S_1X = 50.0, 20.0, 8.0, 15.0
SPEED_PERCENT = 30                # MotionCtrl_2's cap (~50 deg/s, over the 45 deg/s asked at 3x)
SPIKE_WINDOW_S = 0.17             # 0.5 s / 3, as workflow 1's speed factor sets it
BOX_PAUSE_S = 0.5                 # after the drop (the camera's look counts toward it)
CLIPS_PAUSE_S = 0.0               # after the push (that look only logs: it's skipped)

# ---------------------------------------------------------------- motion.py
TCP_CAP_MM_S = 250.0
JOINT_DEG_S2 = 286.0
SLOW_ZONE_MM = 30.0
BLEND_MM = 25.0

# ---------------------------------------------------------------- the gripper
GRIPPER_OPEN_MM_S = 100.0         # opening, with nothing to squeeze
GRIPPER_CLOSE_FAST_MM_S = 100.0   # closing, until CLOSE_SLOW_FROM_MM short of the tube
GRIPPER_CLOSE_MM_S = 40.0         # then at workflow 1's speed onto the tube
CLOSE_SLOW_FROM_MM = 6.0
GRIPPER_STILL_S = 0.15            # done once it has moved < 0.2 mm in this long
EASE_FOR_PULL_MM = 0.0            # workflow 1 eases 3 mm before the pull so the stiff arm doesn't
                                  # fight a slightly off-centre grip; in 1.1 the arm gives way
                                  # sideways instead, so the grip stays closed through the pull
                                  # (with --impedance off it is workflow 1's 3 mm)

# ---------------------------------------------------------------- the impedance steps
# Stiffness at the gripper, in the auger's frame: along it / across it (level) / up, N/mm; and
# about those axes, N m/rad. Starting points for the first attended trials, not tuned values:
#   across 0.3 N/mm: a grip 2 mm off-centre pushes the arm 0.6 N, not the ~5 A on J5 of 4 Dec;
#   up 2.0 N/mm: with the force cap 25 N the spring's target can lead the gripper by 12.5 mm;
#   rotation 20 N m/rad: an off-axis contact tilts the auger ~6 deg per 2 N m instead of loading
#   J5 like leg 8's 4.45 A (10 Dec).
# f_cap: the spring stops advancing past this (N, along the step); f_stop: any direction, stop.
SPECS = {
    "grip":  I.CartesianSpec((0.5, 0.3, 1.0), (20, 20, 20), f_cap_n=10, f_stop_n=25),
    "pull":  I.CartesianSpec((0.5, 0.3, 2.0), (20, 20, 20), f_cap_n=25, f_stop_n=40),
    "push":  I.CartesianSpec((0.5, 0.3, 2.0), (20, 20, 20), f_cap_n=25, f_stop_n=40),
    "box":   I.CartesianSpec((0.5, 0.3, 1.5), (20, 20, 20), f_cap_n=15, f_stop_n=30),
}
IMPEDANCE_MODE = "joint"          # "joint" (springs on the drivers), "cartesian" (on the Pi), "off"
PULL_FREE_MM = 30.0               # the pull may end once this far up with the spring slack...
PULL_FREE_N = 3.0                 # ... (under this many N along the pull for 0.15 s)
BOX_LIFT_MM = 25.0                # the first part of the lift out of the box is compliant too
SEAT_TOL_MM = 2.0                 # the push is "seated" once the gripper is this close to the end
BLOCK_S = 0.5                     # "blocked": the spring at its cap this long, short of the end


def apply(S):
    """Write 1.1's speeds and pauses into workflow 1's settings module S."""
    k = SPEED_BASE
    S.MOVE_MM_S = MOVE_MM_S_1X * k
    S.APPROACH_MM_S = APPROACH_MM_S_1X * k
    S.PULL_MM_S = PULL_MM_S_1X * k
    S.JOINT_DEG_S = JOINT_DEG_S_1X * k
    S.SPEED_PERCENT = SPEED_PERCENT
    S.SPIKE_WINDOW_S = SPIKE_WINDOW_S
    S.BOX_PAUSE_S = BOX_PAUSE_S
    S.CLIPS_PAUSE_S = CLIPS_PAUSE_S
    S.MAX_JOINT_DEG_S2 = JOINT_DEG_S2   # (workflow 1's own checks read these)
    S.ACCEL_STEP = 3
    S.SPEED_FACTOR_MAX = 7.0 / k        # --speeds on top: at most 7x workflow 1's 1x
