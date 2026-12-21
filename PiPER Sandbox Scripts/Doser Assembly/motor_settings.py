"""Every number the motor step uses (motor_step.py), in one place. Edit this file, not the
script. The clip step's numbers are in clip_settings.py; the arm's own limits in PR #83's
settings.py; clip_settings.DECK picks the deck, which sets CRADLE_EXPECTED and SLOT_EXPECTED.

The motor step is step 2 of PR #95's build plan: the arm takes a NEMA-11 (its 20T pinion on)
from a printed cradle, gripping it across its sides, carries it over the changed plate's wall
and lets it go just over its seat, so it drops into the plate's motor slot and cradle: its boss
down the slot, its front face against the wall's back face, its body on the two rails.

Units are mm and degrees, in PR #83's ARM FRAME (x out in front of the arm at J1 = 0, y to its
left, z up from the table). The TCP is clip_settings.TCP_MM from the flange: 6 mm up from the
finger sleeves' tips (settings.FINGERTIP_MM, 162).

MEASURE = an estimate; measure it on the real cell. TEACH = only where teaching starts.
Numbers from PR #95: bom/station-concept/animate_station.py (the motor and the plate), monday/
fixtures.py (the cradle), monday/insertion.py and monday/cradle_pick.py (MuJoCo: where the motor
can be let go and picked), monday/cell.py (the grasp and the carry height).
"""

# ---------------------------------------------------------------------------------------------
# The motor, the cradle and the plate.
# ---------------------------------------------------------------------------------------------
MOTOR_W_MM = 28.2            # the NEMA-11's body is this square; the fingers close across it
MOTOR_L_MM = 44.5            # ... and this long (the boss, shaft and pinion stick out of the front)
CRADLE_FLOOR_MM = 12.0       # the motor's underside above the table, lying in the printed cradle
RAIL_TOP_MM = 21.15          # ... above the plate's underside, seated on the plate's two rails
                             # (the plate stands on clip_settings.WALL_BASE_MM: 4 in its nest)
TIPS_OVER_UNDERSIDE_MM = 5.6  # the sleeves' tips this far above the motor's underside while
                             # they hold it: low, so the hand can stay low (J5), but 2.0 mm over
                             # the outer rail's lip at the let-go (insertion.py)
LET_GO_GAP_MM = 0.3          # let go with the motor's underside this far over its seat (cell.py)
LET_GO_BACK_MM = 0.5         # ... and its front face this far back from the wall's back face: the
                             # middle of insertion.py's window (0 to 1 mm back at 10 N/mm)

# ---------------------------------------------------------------------------------------------
# Where things are. TEACH: starting points only, set by clip_settings.DECK (decks.py).
# (x, y) of the motor's middle, and the direction (deg, arm frame) the fingers close along:
# across the motor, square to its axis.
# ---------------------------------------------------------------------------------------------
CRADLE_EXPECTED = None       # in its printed cradle (DECK sets it)
SLOT_EXPECTED = None         # seated in the plate, flush against the wall, the plate in its nest
                             # (DECK sets it); the let-go place is LET_GO_BACK_MM back from it

# ---------------------------------------------------------------------------------------------
# The gripper on the motor.
# ---------------------------------------------------------------------------------------------
GRIP_EFFORT_NM = 3.0         # piper_sdk's 0-5 (5 is about 40 N): about 24 N a side, so the motor slides
                             # up in the sleeves past 14.4 N instead of 9.6 N at 2. With the wall's 1 mm
                             # back chamfer, at the 10-15 N/mm the arm likely has, that lets it be let go
                             # from 0.5 mm toward the wall to 1.25 mm back (PR #95's monday/iterations/
                             # wall-chamfer; at 2: -0.25 to 1.0). The cradle pick still works at 3.
GRIP_TOLERANCE_MM = 1.5      # closed more than this from the reading teach saved on the motor:
                             # not on the motor (the run stops before lifting)
OPEN_MARGIN_MM = 8.0         # open this much wider than the reading on the motor (4 mm a side),
                             # going down onto it and to let it go

# ---------------------------------------------------------------------------------------------
# The moves. Straight down near the cradle and the plate, as the clip's.
# ---------------------------------------------------------------------------------------------
TRAVEL_Z_MM = 76.0           # TCP height for the carry: the sleeves' tips 70 mm up, the motor's
                             # underside 7 mm over the wall's top (57.35 mm with the plate in its nest).
                             # Not higher: pointing straight down that far out, J5 runs out. At 78.5 deck
                             # A's cradle had 0.1 deg of J5 to spare, and none 2 mm further out; at 76 it
                             # has 0.6 deg, and 0.2 deg 6 mm further out (deck C: 1.3 and 0.9)
MOVE_MM_S = 40.0             # across, and to and from READY
APPROACH_MM_S = 15.0         # slow: near the motor, near the wall, and up from the plate
SLOW_PICK_MM = 26.0          # down onto the motor, the last 26 mm are slow: from 3 mm before the
                             # sleeves' tips reach the motor's top (the top is 16.6 mm over the TCP,
                             # the tips 6 mm under it)
SLOW_RELEASE_MM = 35.0       # down onto the let-go pose, the last 35 mm: from where the motor's
                             # underside is 3 mm over the wall's top, so it passes the wall slowly
                             # (both start at the travel height when that is lower)
LIFT_MM_S = 15.0             # lifting the motor out of its cradle
CHECK_LIFT_MM = 10.0         # repeat: up this far and back down onto the saved pose, each time
SETTLE_S = 0.5               # after letting go: time for it to drop the last 0.3 mm

# ---------------------------------------------------------------------------------------------
# The record.
# ---------------------------------------------------------------------------------------------
POSES_FILE = "poses.json"    # the same file as the clip step's poses (motor_pick, motor_release)
RESULTS_DIR = "results/motor"
