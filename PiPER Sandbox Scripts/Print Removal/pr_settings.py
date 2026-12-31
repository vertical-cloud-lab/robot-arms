"""Settings for remove_parts.py: taking the finished camera housing and its two clips (issue
119) off the A1 mini's plate and setting them on the table.

Everything here is in the arm frame unless it says "plate": millimetres, origin on the table
under the arm's base, x forward (J1 = 0), y to the arm's left, z up. Plate coordinates are
the A1 mini's own (as in the sliced file): X along the bed's width, Y from its front to its
back, Z up from the plate's top.

The positions were measured on 2026-12-29 from mpzy's calibrated camera (calibration.json,
2026-12-04): a full-resolution still at 18:08 UTC, the plate's four edges and the outlines of
the three parts. The sliced file (plate_1.json) gives where each part sits on the plate.

This is the one script allowed over the A1 mini's bed. Every other limit is the lab's usual
one (piper-cell.yaml, PR #83's settings): J4 held at 0, J5 at most 69, J6 inside -52..38 for
the wrist camera's cable, nothing below 5 mm above the table, the arm's own joint limits,
speed at most 10 %. Inside the printer's footprint the arm may only be above the plate; the
gantry, toolhead, Z column, screen, AMS lite and its tubes are keep-out boxes with a margin.
"""
import math

# ---------------------------------------------------------------- where the plate is
# Plate pose (x0, y0, z0, yaw): where the plate's origin (X = Y = 0, its front left corner)
# is, how high its top is, and which way its X axis points. Fitted to the three parts'
# outlines in the still (1.5 px mean misfit), with the height from the plate's edges.
PLATE_POSE_FITTED = (423.75, -209.83, 88.36, 180.45)
# The plate's edges, fitted on their own, put it 20 mm further from the camera (y0 -229.8):
# the plate is taken to cover both, so its keep-out is the larger of the two.
PLATE_POSE_EDGES_FITTED = (424.68, -229.80, 88.00, 179.85)
# The arm's own error over the plate, measured at the first real try (leg 2, 2026-12-29;
# campaign/leg2/20261229T2235Z_gate3_alignment.md): at the hover in front of the housing the
# gripper landed 15.6 +- 2 mm toward plate -X of where it aimed (about 15.6 mm further out along
# the arm's +x), and within 5 mm along plate Y. The planner moves the plate this far toward
# plate +X, so the arm aims that much further and lands about 4 mm on the plate's +X side of
# the planned grasp, where the slide along the housing's wall has the most room (10.4 mm, and
# 6.4 mm or more from 0 to +8 mm). Everything placed from the plate pose (the parts, the
# printer's keep-out boxes) moves with it, because the arm's error moves the arm relative to
# all of them. The fitted poses above stay as the camera saw them.
ARM_CORRECTION_PLATE_MM = (19.6, 0.0)


def _moved(pose, dX, dY):
    x0, y0, z0, yaw = pose
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return (round(x0 + c * dX - s * dY, 2), round(y0 + s * dX + c * dY, 2), z0, yaw)


PLATE_POSE = _moved(PLATE_POSE_FITTED, *ARM_CORRECTION_PLATE_MM)
PLATE_POSE_EDGES = _moved(PLATE_POSE_EDGES_FITTED, *ARM_CORRECTION_PLATE_MM)
PLATE_SIZE_MM = 184.0
# How well the camera alone places a part: along its line of sight (mostly the arm's y)
# about +-6 mm, across it about +-2 mm; and the arm's own pose error is about 10 mm
# (piper-cell.yaml, PR #83 runs 6-7). The fingers open wide along the line of sight, and the
# hover check (remove_parts.py, step "above") may shift a grasp by up to SHIFT_MAX_MM in total,
# in any direction (Sterling, issue 119, 2026-12-29: up to 10 mm and 5 deg without asking;
# the script never turns a grasp).
SHIFT_MAX_MM = 10.0


def plate_to_arm(X, Y, Z=0.0, pose=PLATE_POSE):
    x0, y0, z0, yaw = pose
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return (x0 + c * X - s * Y, y0 + s * X + c * Y, z0 + Z)


def plate_dir_to_arm(angle_deg, pose=PLATE_POSE):
    """A direction given as an angle in the plate frame (0 = plate +X), in the arm frame."""
    return angle_deg + pose[3]


PLATE_TOP_Z = PLATE_POSE[2]

# ---------------------------------------------------------------- the gripper
# The lab's printed finger sleeves (piper-cell.yaml; PR #83 settings.py).
# WRONG, found 2026-12-30 (issue 119, campaign leg 2): the sleeves on the arm are the auger-swap
# attachments (PR 44's alt_b_sleeves.step; the printed shell is
# print-jobs/issue-55-a1mini/print-20261103-main-shell/stl/sleeve_main_shell_x2.stl). They are
# 48.4 mm wide (not 28), 22.1 mm deep face to back at the lip and 33.5 with the finger and fixing
# shell (not 8), and their faces are a 25.2 mm bore with only two 2 mm flat strips that can hold
# a flat wall: 1.0-3.05 mm and 31.15-33.15 mm above the tip (the lower one in two 19.2 mm pads
# either side of a 10 mm notch). The CAD also puts the tips 152.1 mm from the J6 face, not 162.
# Every clearance and grip width the plan works out with the numbers below is off until they're
# replaced (see the README's "What leg 2 learned"), so --go refuses to run until then.
# 2026-12-30 (issue 119, Sterling: "a simple box is enough"): each sleeve is now a box
# SLEEVE_WIDTH_MM across the closing line and SLEEVE_THICKNESS_MM along it, from the fingers'
# bases down to tips FINGERTIP_MM from the flange (the CAD's 152.1). The bore and the two
# contact strips aren't modelled; the grip is judged by eye and by the gripper's effort reading.
SLEEVE_MODEL_CHECKED = True
FINGERTIP_MM = 152.1             # flange to the sleeves' tips (CAD; gate 5's still agrees)
SLEEVE_THICKNESS_MM = 22.0       # one sleeve, inner face to outer face (CAD, 22.1 at the lip)
SLEEVE_WIDTH_MM = 48.4           # across the closing direction (CAD)
SLEEVE_FLAT_MM = 20.0            # how far up from the tips their inner faces are flat (the
                                 # recess for the doser's tube is 22 mm up)
# Reading with the sleeves touching (gap = reading - this): 34.7-36.2 shut on nothing under
# power (Dec 4-10: the doser README, the #94 runbook). The 45.6 used before came from teleop on
# 2026-11-12 with the gripper moved by hand, so try 1's "6.7 mm" grip was really about 17.6 mm and
# its open sleeves 64.8 mm apart, not 53.9. Confirm it with a close on nothing at the removal's
# effort before relying on it.
GRIPPER_CLOSED_READING_MM = 35.0
GRIPPER_MAX_READING_MM = 99.5    # the most it opened to on 2026-12-29 (asked for 103.6)
GRIPPER_MM_S = 10.0              # how fast the gripper's target moves (PR #83: 40)
# The gripper above the sleeves, kept clear of everything, from MuJoCo Menagerie's PiPER
# meshes (link6 and the fingers, as PR #77's twin uses them), sliced by height below the
# flange: a neck 58 x 58 mm down to 45 mm, then the body, 146 mm across the closing line and
# 72 along it (-30..+42), 45 to 70 mm down, then the fingers' bases, 56 mm across and 23 along
# each, 60 to 82 mm down, where the sleeves start. The lab's wrist camera mount adds to one
# side along the closing line, so the neck and body are taken as 90 mm along.
NECK_MM = (60.0, 90.0, 45.0)        # across, along, down to
BODY_MM = (150.0, 90.0, 45.0, 70.0)  # across, along, from, to
FINGER_BASE_MM = (56.0, 23.0, 60.0)  # across, along (each finger), from
HOUSING_DOWN_MM = 82.0              # where the sleeves start below the flange
# The TCP the inverse kinematics places: on the tool's axis, this far from the flange. The
# sleeves' tips are FINGERTIP_MM out, so the TCP is 10 mm above them.
TCP_MM = 152.0
FINGERS_ALONG_REACH_J6_DEG = -25.7  # PR #83: J6 that closes the fingers along the arm's reach

# ---------------------------------------------------------------- joint rules (unchanged)
J4_DEG = 0.0
J5_MAX_DEG = 69.0                # PR #114's margin under J5's 70 deg stop (piper-cell.yaml)
J6_RANGE_DEG = (-52.0, 38.0)     # the wrist camera's cable (it jammed the wrist at -55)
# J1: the lab's scripts stay inside -20..70, which keeps them off the printer. This script
# may also turn to the bed, and no further: the parts are at J1 -35 to -48.
J1_RANGE_DEG = (-55.0, 70.0)
TABLE_CLEARANCE_MM = 5.0
PARK_J6_DEG = -52.0
READY_LIFT_DEG = 20.0

# ---------------------------------------------------------------- the printer, keep-out
# Boxes (x_min, y_min, z_min, x_max, y_max, z_max), arm frame, mm, built from the plate pose
# and the A1 mini's layout (PR #9's model, the end G-code and mpzy's still): the bed parked
# fully forward (toolhead at X -13, Y 180, nozzle 163 mm above the plate), motors off.
KEEPOUT_MARGIN_MM = 25.0         # nothing on the arm comes closer than this to a box below
PLATE_CLEARANCE_MM = 15.0        # the arm stays this far above the plate, except the sleeves'
FINGER_PLATE_CLEARANCE_MM = 1.5  # tips, which may go down to this above it to grasp


def _plate_box(X0, Y0, Z0, X1, Y1, Z1, pose=PLATE_POSE):
    """A box given in plate coordinates (the plate is turned 180.45 deg), as an arm-frame box
    that contains it."""
    pts = [plate_to_arm(X, Y, Z, pose) for X in (X0, X1) for Y in (Y0, Y1) for Z in (Z0, Z1)]
    return (min(p[0] for p in pts), min(p[1] for p in pts), min(p[2] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts), max(p[2] for p in pts))


def _union(a, b):
    return tuple(min(a[i], b[i]) for i in range(3)) + tuple(max(a[i], b[i]) for i in range(3, 6))


# The bed: everything from the table up to the plate's top, over the plate (both fits).
BED_BOX = _union(_plate_box(-3, -3, -PLATE_POSE[2], 187, 187, 0.0),
                 _plate_box(-3, -3, -PLATE_POSE_EDGES[2], 187, 187, 0.0, PLATE_POSE_EDGES))
KEEP_OUT_BOXES = {
    # the toolhead, parked past the plate's X = 0 edge at its back (Y 180), nozzle at Z 163
    "toolhead": _plate_box(-48, 150, 150, 22, 215, 290),
    # the X axis beam it hangs on, from the Z column across past the toolhead: its bottom
    # edge is 48 +- 8 mm above the nozzle's tip in mpzy's still (PR #77's twin: 42), so 200
    # mm above the plate is taken; PR #9: 30 mm deep, centred over plate Y 180
    "gantry": _plate_box(-60, 163, 200, 215, 197, 245),
    # the Z column, at the plate's +X side, behind the bed (PR #9)
    "Z column": _plate_box(190, 215, -PLATE_POSE[2] - 10, 250, 280, 300),
    # the screen, on the base at the plate's front right (PR #9)
    "screen": _plate_box(185, -12, -PLATE_POSE[2] - 10, 250, 40, 10),
    # the base, around and under the bed, below the plate
    "base": _plate_box(-40, -60, -PLATE_POSE[2] - 10, 300, 260, -20),
    # the AMS lite and its spools, behind the printer at the arm's right (2026-12-04 layout)
    "AMS lite": (-150.0, -650.0, -10.0, 60.0, -250.0, 342.0),
    # the AMS's PTFE tubes, looping over the back of the printer to the toolhead
    "PTFE tubes": (-100.0, -480.0, 330.0, 480.0, -380.0, 560.0),
}
# The margin for each box: the base is under the plate, so only the plate's own clearance
# applies above it. The toolhead and the gantry get 20 mm on top of their boxes, which are
# already generous: placed with the plate pose nearer the camera of the two fits (the other
# puts them 20 mm further away), and the gantry's bottom 11 mm lower than measured.
KEEPOUT_MARGINS = {"base": 10.0, "gantry": 20.0, "toolhead": 20.0}

# ---------------------------------------------------------------- the parts
# Each part: where it is (plate X, Y of the grasp point), how the fingers close (plate angle
# of the closing line), the gap they close to on the part, how high the sleeves' tips go
# (plate Z), how hard they squeeze, and where on the table it's set down.
#   - The clips: no safe grasp, so the job leaves them on the plate (2026-12-29). They lie
#     end to end with 9 mm between them (clip 1's ring, clip 2's tab). The J6 window and the
#     lean (J5 can't pass 69, so the tool leans outward over the bed) only allow closing
#     lines from about 75 to 160 deg on the plate, and only lines near the low end, end to end
#     along a clip, keep both sleeves low enough to meet a 10 mm clip. End to end, one 8 mm
#     sleeve has to go into that 9 mm gap and open into the other clip. Lines across a clip are
#     clear of the other clip but run along the lean, so the far sleeve's tip ends up level
#     with the clip's top. Even end to end, with the other clip gone, the far sleeve would meet
#     only the top 2 mm (clip 1) or nothing (clip 2). Their entries stay for the record and
#     as obstacles.
#   - The housing: across its 3 mm wall, in the middle of the flat stretch between the
#     wall's two bosses (Y 76-124), low down. Square across the wall would need J6 = -62 to
#     -72, past the camera cable's stop, so J6 goes to -50, 2 deg inside its window, and the
#     fingers close about 16 deg off square. Its barrel and camera shelf are too close to the
#     wall and its bosses for the 28 mm sleeves. It goes in low and sideways: down in front of
#     the part over the empty plate, then along the wall with the sleeves open either side of
#     it, grip, rock, lift a little, and back out the same way, which keeps the gripper's wide
#     body well below the gantry beam.
#     Grip, from the first real grip (issue 119, campaign leg 2, 2026-12-29 23:43 UTC): aimed
#     4 mm past the 10.7 mm where 28 mm sleeves 16 deg off square should meet the wall, the
#     sleeves closed to that target (a 6.7 mm gap) and stopped there without touching it (the
#     gripper read -0.05 N m of effort, and the housing didn't move). So the sleeves meet the
#     wall squarer than modelled, or are narrower than 28 mm, and contact is somewhere between
#     3 and 6.7 mm. The grip now closes toward a 0.5 mm gap and lets the effort limit stop the
#     sleeves on the wall. Stopping within 1 mm of that target, or under grip_min_gap_mm,
#     means nothing was between them: a miss. (The wall's vent slots, Y 77-122 at Z 15-51.5,
#     5 mm wide with 5 mm ribs between, are in the mesh; below Z 15 it's solid.)
PARTS = [
    {"name": "housing", "grasp": (62.28, 100.0), "j6_deg": -50.0, "width_mm": 3.0,
     "open_mm": 58.0, "tip_z": 12.0, "effort_nm": 1.5, "height_mm": 66.0, "hover_mm": 40.0,
     "rock_deg": 2.0, "lift_mm": 12.0, "slide_from_y": 4.0, "table": (170.0, -55.0),
     "close_gap_mm": 0.5, "grip_min_gap_mm": 2.0, "mesh": "body"},
    {"name": "clip 1", "grasp": (122.0, 62.0), "close_deg": 77.0, "width_mm": 46.9,
     "open_mm": 62.0, "tip_z": 3.0, "effort_nm": 1.0, "height_mm": 10.0, "hover_mm": 20.0,
     "rock_deg": 0.0, "lift_mm": 25.0, "table": (225.0, -70.0), "mesh": "clip1",
     "skip": "no safe grasp: the other clip is 9 mm away along the only closing lines that reach low enough, and the far sleeve would meet at most its top 2 mm"},
    {"name": "clip 2", "grasp": (122.0, 118.0), "close_deg": 72.0, "width_mm": 46.9,
     "open_mm": 60.0, "tip_z": 3.0, "effort_nm": 1.0, "height_mm": 10.0, "hover_mm": 10.0,
     "rock_deg": 0.0, "lift_mm": 20.0, "table": (275.0, -80.0), "mesh": "clip2",
     "skip": "no safe grasp: the other clip is 9 mm away along the only closing lines that reach low enough, and the far sleeve would meet none of it"},
]
# Sleeve tips: tip_z is the lowest corner of the lower sleeve. The clips close 13 and 18 deg off their length (toward the C's open side, as far as J6's
# window allows with 2 deg to spare), so the leaning gripper's two tips end up 3-4 mm apart in
# height instead of 4-7: the far sleeve meets the ring 15-20 deg short of its free end, the
# near one the tab's end.
# "rock": J6 turns rock_deg each way and back (inside its window), gripping; the clips skip it
# (turning the leaning wrist would lower a sleeve tip toward the plate; their lift is the peel)
CARRY_Z_MM = 20.0                # carried part's lowest point at least this far above the plate
                                 # while it is carried away (then down to the table)
PART_SELF_CLEARANCE_MM = 6.0     # on the way in, the sleeves stay this far from the part itself
                                 # (its camera shelf and bosses stand out from the wall)
PART_CLEARANCE_MM = 8.0          # the arm and a carried part stay this far from parts still on
                                 # the plate (their bounding boxes)
SET_DOWN_GAP_MM = 4.0            # part's lowest point this far above the table when let go

# ---------------------------------------------------------------- speeds and checks
SPEED_PERCENT = 10               # the arm's own speed cap (MotionCtrl_2): at most 10 %
JOINT_DEG_S = 8.0                # peak joint speed in free space (PR #83: 15)
MOVE_MM_S = 25.0                 # straight lines in free space (PR #83: 50)
NEAR_MM_S = 10.0                 # anywhere over the bed
APPROACH_MM_S = 4.0              # the last HOVER_MM down to the grasp, and the set-down
LIFT_MM_S = 3.0                  # lifting the part off the plate
PEEL_DEG_S = 2.0                 # the rock
MAX_JOINT_DEG_S2 = 120.0         # follow() slows a move whose stream asks more than this
ACCEL_STEP = 1
SPIKE_A = (1.0, 1.0, 1.0, 1.0, 1.0, 1.0)   # a joint's current jumping this much = something hit
SPIKE_WINDOW_S = 0.5
SPIKE_SAMPLES = 3
LAG_DEG = 3.0                    # a joint this far behind its target = stalled (PR #83: 5)
LIFT_EXTRA_A = (1.0, 1.0, 1.0, 1.0, 1.0, 1.0)  # while gripping (rock, lift, carry): stop if a
                                 # joint draws this much more than it did just before the move
                                 # (holding the arm out this far already takes ~3 A on J2, so a
                                 # fixed ceiling like PR #83's 3 A would mean nothing here)
GRIP_TOLERANCE_MM = 6.0          # the closed gripper must read within this of the part's width
GRIP_SQUEEZE_FRACTION = 0.4      # a grip counts only if the gripper's own effort reading is at
                                 # least this share of the effort it was given (it read -0.05 N m
                                 # of 1.5 on 2026-12-29, when nothing was between the sleeves)
TRY_LIMIT = 2                    # at most two tries per part
REGRIP_LIMIT = 3                 # after a missed grip, in a gated run: open where it is and grip
                                 # again (shifted at that gate if need be), up to this many times,
                                 # as the same try (Sterling, issue 119, 2026-12-29 23:55 UTC);
                                 # after that a miss backs out and counts a try
STEP_GATE = "/dev/shm/print_removal_go"      # the run waits here between steps (see README)
HEARTBEAT = "/dev/shm/print_removal_heartbeat.json"
