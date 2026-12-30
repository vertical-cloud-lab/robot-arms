"""Every number Powder-Doser Workflow 1 uses, in one place. Edit this file, not the scripts.

Units are mm and degrees. Positions are in the ARM FRAME, the one piper_sdk's forward
kinematics uses (Up_and_Down.fk): origin under the arm's base on the table, x straight out in
front of the arm (J1 = 0), y to the arm's left, z up.

Numbers marked MEASURE are estimates. Measure them on the real cell before the first real run.
"""

# --------------------------------------------------------------------------------------------
# The auger (powder-doser PR 200's auger; dimensions from its STL, see the Digital Twin on
# PR #77). "Outlet end" is the end nearest the gear.
# --------------------------------------------------------------------------------------------
AUGER_LENGTH_MM = 250.0          # end to end
AUGER_TUBE_DIAMETER_MM = 25.0    # where the gripper holds it
AUGER_GEAR_DIAMETER_MM = 46.0    # the widest part, so the auger's "width"
# Where the gripper holds the auger, measured along it from its middle (+ toward the gear).
# 0 = the middle. It must land clear of the holder's clips and the gear; the finger sleeves
# are about 28 mm wide.
# Since 2026-12-10 21:46 UTC the auger sits as it will in the powder doser: the gear in the
# middle between the clips, the white part sticking out past the clip nearer the camera (away
# from the A1 mini), and the gripper holds it by the white part (Chris). mpzy's still of 21:51
# UTC puts the black (plain) end 0 mm, the gear 78-88, the clips about 34-44 and 124-134, the
# white part from about 145, and its thread from about 215 to the tip at 250 (all measured
# from the black end; the middle is at 125). -55 is 180 from the black end, the middle of the
# smooth white part: the sleeves stay ~30 mm clear of the clip and ~20 mm clear of the thread.
# (Until then: -10, between the clips, with the gear just outside them.)
# 2026-12-10 22:55 UTC (Clayton): runs 6 and 7 gripped a little too close to the thread, so the
# grasp moved 10 mm toward the gear: -45 is 170 from the black end, the sleeves ~22 mm clear of
# the clip and ~30 mm clear of the thread (was -55).
GRASP_OFFSET_MM = -45.0

# --------------------------------------------------------------------------------------------
# The holder ("test clamp"): the wood block with the two clips, on wood blocks on the table.
#
# HOLDER FRAME: origin on the auger's axis at the auger's middle, x along the auger toward the
# gear (outlet) end, y to the left of x, z up. Each tag lies flat, face up: give its centre in
# this frame as (x, y, z), z negative because the tag is below the auger's axis. A fourth
# number, if given, is how far (deg) the tag's x axis (its right edge as printed) is turned
# from the holder's x.
#
# The tags on the table (2026-12-04): the clamp's own tags, 40 (under the auger, between the
# clips) and 41 (beside the clips), are hidden under the auger from mpzy's camera. So the
# holder is found by tag 12, a 50 mm tag on the table on the clamp's far side from the arm.
# One tag can't give the holder's height (it misjudges its distance from the camera by 5-20 mm),
# so that comes from HOLDER_AXIS_HEIGHT_MM. Tag 12's place relative to the auger was measured
# in mpzy's still of 2026-12-04 01:05 UTC: the outline of the auger's black tube and gear,
# fitted through the calibrated camera at the measured axis height (find_auger.py). It holds
# while tag 12, the clamp and the auger's place in the clips stay as they are: if any of them
# moves, measure again. 2026-12-10 21:51 UTC: measured again (find_auger.py on mpzy's still)
# after the auger moved 56 mm toward the camera, its gear now between the clips. Tag 12 and
# the clamp were where they were on 4 Dec, within 0.2 mm.
# --------------------------------------------------------------------------------------------
HOLDER_AXIS_HEIGHT_MM = 48.0     # the auger's axis above the table: its top measured at 59 mm
                                 # and its bottom at 37 (2026-12-04), so 46.5-49.5
HOLDER_TAGS = {                  # tag36h11 id: (x, y, z[, turn]) of the tag's centre, mm, deg
    12: (43.6, 76.0, -HOLDER_AXIS_HEIGHT_MM, -176.6),  # on the table, beyond the clamp
}
HOLDER_TAG_SIZE_MM = 50.0        # edge of the tag's black square (not the white border)
# How high the clips' arms reach above the auger's axis: the gripper stays clear of them.
HOLDER_CLIP_TOP_ABOVE_AXIS_MM = 21.0

# --------------------------------------------------------------------------------------------
# The box the auger goes into: box/auger_box.stl, made by box/make_box.py from these numbers.
# Its inside is 10 mm longer and 10 mm wider than the auger.
#
# On a flat floor the auger would rest tilted on its gear with one end in the air, so the box
# has a ledge at each end. The tube lies level on the ledges and the gear hangs in the well
# between them, clear of the floor. The walls rise just past the tube's centre line.
#
# BOX FRAME: origin at the centre of the box's inside floor (the bottom of the well), x along
# its long side, z up. The tags go in the pockets on the box's two end blocks, so their
# positions come from the box: nothing to measure.
# --------------------------------------------------------------------------------------------
BOX_INSIDE_MM = (AUGER_LENGTH_MM + 10.0, AUGER_GEAR_DIAMETER_MM + 10.0)  # length, width
BOX_LEDGE_MM = 14.0              # inside floor to the top of the ledges the tube lies on
BOX_WALL_HEIGHT_MM = 28.0        # inside floor to the top of the walls (14 mm above the ledges)
BOX_FLOOR_MM = 2.0               # the inside floor's height above the table
BOX_TAGS = {                     # tag36h11 id: (x, y, z) of the tag's centre, mm
    37: (-151.0, 0.0, 27.5),     # in the end blocks' pockets (either tag in either pocket):
    49: (151.0, 0.0, 27.5),      # the printed box's tags, 2026-12-01
}
BOX_TAG_SIZE_MM = 25.0           # the black square's edge (measured 2026-12-04)
BOX_ON_TABLE = True              # the box sits flat on the table: its height is known, so its
                                 # tags only need to give x, y and its turn

# Optional: a tag on the auger itself (a small flat flag on top of the tube, away from where
# the gripper holds it). With it, every run also measures where the auger landed in the box,
# which gives placement accuracy and repeatability in mm. None = no auger tag.
# AUGER TAG FRAME position: (x, y, z) of the tag's centre in the AUGER frame (origin on the
# axis at the auger's middle, x toward the gear end, z up when the flag is on top).
AUGER_TAG = None                 # e.g. {"id": 205, "size_mm": 20.0, "pos": (-80.0, 0.0, 16.0)}

# Where you expect things (arm frame: x, y, yaw of the object's x axis). The run finds the
# holder and box with the tags; these are only for the simulation (--dry-run) and to warn if
# something is more than SPOT_TOLERANCE_MM from where it should be (the box on the wrong spot).
# Lay the auger and the box ACROSS the arm's reach (yaw = J1 + 90): see "Orientation" in the
# README for why.
# This example (layout.png) keeps clear of the A1 mini at the arm's front right, so it uses
# the table in front of the arm and to its left, the camera's side.
HOLDER_EXPECTED = (304.2, 233.4, -92.5)  # the auger's middle in the clamp (2026-12-10 21:51)
SPOTS = {                        # name: (x, y, yaw) of the box's centre   MEASURE / choose
    "1": (165.9, 274.4, 103.0),  # 320 mm out at J1 +59, turned 15 deg from along y (2026-12-10:
                                 # with the grasp at the white end, along y needs J6 = 40)
    "2": (141.4, 141.4, 120.0),  # 200 mm out at J1 = 45, 15 deg off across the reach
    "3": (123.1, 157.6, 127.0),  # 200 mm out at J1 = 52, 15 deg off across the reach (J1 = 55
                                 # until RELEASE_SHIFT_MM, which took the release to J1 = 70.7)
}
SPOT_TOLERANCE_MM = 40.0
# Clayton, 2026-12-10 22:55 UTC: over the auger in the clips and over the box (runs 6 and 7) the
# gripper was about 1 cm off-centre toward the E-stop edge of the table, i.e. too far out from
# the arm. mpzy's camera puts the auger where it really is (to a few mm), so it's the arm's
# reach. Every grasp and release moves this far across the object (the auger in its clips, the
# box), toward the arm's base when negative, away from it when positive. Along the object it
# doesn't move. 0 in --dry-run (the simulated arm goes exactly where it's sent).
REACH_SHIFT_MM = -10.0
# The clamp's own tags, which the auger hides when it's in the clips: seen = the clips are empty.
HOLDER_CLIP_TAGS = (40, 41)

# --------------------------------------------------------------------------------------------
# The gripper, with the lab's custom finger sleeves.
# --------------------------------------------------------------------------------------------
# 2026-12-04: in mpzy's still with the gripper open above the auger, the sleeves reach about
# 162 mm from the flange, not 140. The tube is held 22 mm above their tips, low in the sleeves,
# so they stay clear of the clamp's board.                                          MEASURE
TCP_MM = 140.0                   # flange to where the tube sits between the finger sleeves
FINGERTIP_MM = 162.0             # flange to the fingertips
FINGER_THICKNESS_MM = 8.0        # one sleeve, inner face to outer face                            MEASURE
# The gripper's own reading (mm): 45.6 with the sleeves touching, 108.6 fully open (moved by
# hand, Teleoperation README). The gap between the sleeves is the reading minus this.
GRIPPER_CLOSED_READING_MM = 45.6
GRIPPER_MAX_READING_MM = 108.0
GRIP_EFFORT_NM = 4.0             # gripper effort while holding (piper_sdk's unit; 5 = its max, ~40 N):
                                 # firm, as the clips hold the auger with ~18 N each (PR #77)
GRIP_CLOSE_TO_MM = 30.0          # the gripper is told to close to this reading, well past where
                                 # the sleeves meet, so it stops on the tube and squeezes it at
                                 # GRIP_EFFORT_NM. The sleeves hold the tube in a recess: at 49.8 mm
                                 # they were around it but loose (Chris, 2026-12-04)
EASE_FOR_PULL_MM = 3.0           # after the close, open this much for the pull out of the clips:
                                 # the sleeves still cage the tube, but don't strain the arm
GRIP_TOLERANCE_MM = 6.0          # stopped more than this wider than the tube: on something else
NOTHING_MM = 0.3                 # stopped within this of where it shuts on nothing (the same
                                 # close, made at READY): closed on nothing. Small, so when in
                                 # doubt it lifts (Chris: keep it closed and lift)
SLIP_MM = 0.4                    # still holding = not shut further than this past where it closed
OPEN_FOR_GRASP_MM = 30.0         # on the way down, the gap is this much wider than the tube
OPEN_FOR_RELEASE_MM = 4.0        # in the box, open only this much wider: the open fingers are
                                 # then 45 mm across in the 56 mm box, 5.5 mm clear each side
GRIPPER_MM_S = 40.0              # how fast the gripper's target moves

# Which way the fingers close. With J4 = 0 and the gripper pointing down, the two fingers line
# up with the arm's reach (one nearer the base, one farther out) at this J6. From PR #20's
# rest-pose photo: the fingers closed across the arm at J6 = +64.3, so along it at -25.7, and
# on 2026-11-20 mpzy's frame shows them opening up and down at the park angle (J6 = -52).
# CHECK on the arm before the first run (README, "First run").
FINGERS_ALONG_REACH_J6_DEG = -25.7

# --------------------------------------------------------------------------------------------
# Where the arm may go.
# --------------------------------------------------------------------------------------------
# J6 (the gripper's twist) stays inside a 90 degree window, for the wrist camera's cables. It
# includes the park angle, -52 (arm_home.json parks J6 between -95 and -45; the cable stops
# J6 at about -55).
J6_RANGE_DEG = (-52.0, 38.0)
J4_DEG = 0.0                     # the forearm roll is held here (centred) the whole time
# J1 (the base) only turns inside this range. The A1 mini is at the arm's front right: the
# calibrated camera puts its bed between J1 = -29 and -49 deg, 300-600 mm out (2026-12-04),
# and the keep-out box below covers it. mpzy's camera is at the arm's front left (J1 = +46).
J1_RANGE_DEG = (-20.0, 70.0)     # +70 since 2026-12-04, for the box at J1 +59 (open table there)
# Boxes no part of the arm (or the auger it carries) may enter, arm frame, mm:
# (x_min, y_min, z_min, x_max, y_max, z_max).
# - The A1 mini, measured with the calibrated camera on 2026-12-04: its bed's corners at
#   (397, -451), (377, -210) and (209, -223), 80 mm up, its screen's foot at (108, -262) and
#   its base's far foot at (403, -634); the box is those plus 80 mm, and as tall as the printer.
#   (The Digital Twin's estimate, x -227..277, y -603..-157, came from a camera on the wrong
#   side and missed the bed's front.) The bed slides as it prints, and that frame shows it in
#   one place: check how far toward the arm it comes and widen the box to match.  MEASURE
# - The Digital Twin's "black shelf" at the arm's front right (no longer on the table on
#   2026-12-03, kept until someone checks).                                        MEASURE
KEEP_OUT_BOXES = {
    "A1 mini": (28.0, -714.0, -10.0, 483.0, -130.0, 450.0),
    "black shelf": (140.0, -495.0, -10.0, 500.0, -35.0, 95.0),
}
TABLE_CLEARANCE_MM = 5.0         # nothing below this height (the table is z = 0)
J5_COMFORT_DEG = 65.0            # the tool tips outward when pointing straight down needs more
                                 # J5 than this (J5's limit is 70)

# --------------------------------------------------------------------------------------------
# The moves.
# --------------------------------------------------------------------------------------------
APPROACH_MM = 70.0               # hover this far above the grasp / release point first
PULL_MM = 70.0                   # pull the auger straight up this far, slowly, out of the clips.
                                 # 70 since the grip moved to the white end (2026-12-10): held
                                 # outside the clips, the near clip lets go first and the auger
                                 # tips about the far one, which then has to be levered out too.
                                 # The pull has no spike check, so it covers both (was 40)
CARRY_CLEARANCE_MM = 50.0        # carried auger's lowest point this far above the clips / box rim
RELEASE_HEIGHT_MM = 30.0         # auger's lowest point (its gear) this far above the box floor
                                 # when let go: the fingertips stay 3 mm above the box's rim, as
                                 # the sleeves' width is unmeasured. The tube drops ~26 mm onto
                                 # the ledges
RELEASE_SHIFT_MM = 10.0          # the auger's middle is let go this far from the box's middle,
                                 # along the box toward tag 49 (BOX_TAGS' + x end; negative =
                                 # toward tag 37). At every spot the auger's black (gear) end
                                 # lies toward tag 37. Let go over the box's middle in run 6
                                 # (2026-12-10), the auger landed with its black end on tag 37's
                                 # end block instead of in the box; Chris: 1 cm toward tag 49
# Back to the clips (--back-to-clips, --from-box, cycle_test.py): where the fingers go down for
# the auger lying in the box, as how far its middle is from the box's middle along the box
# toward tag 49. It's picked up by the white part GRASP_OFFSET_MM from its middle, with the TCP
# where the tube's axis would be lying level on the ledges: tag 49's end of the box is cut down,
# so the white end lies lower, and the closing fingers lift it level into their recess.
# = RELEASE_SHIFT_MM: straight back down where the fingers let it go. The first cycle test
# (2026-12-10, session-20261210/cycles/drift/) showed the auger lands where it's let go, to
# about 2 mm. Until then this was +3 (from run 7's after still), so every pick in the box went
# down 7 mm toward tag 37 of where the auger was, the grip moved 7 mm toward its black end,
# and the auger crept ~8 mm a cycle toward tag 49 in the box and toward the camera's clip in
# the clamp, until its gear came down on that clip on the 4th push. Anything but "where it was
# let go" adds up the same way every cycle. For --from-box, lay the auger where the arm would
# have: let go at RELEASE_SHIFT_MM, it lay with both ends clear of the end blocks.
AUGER_IN_BOX_MM = RELEASE_SHIFT_MM
# cycle_test.py keeps the auger's gear between the clips with mpzy's camera (Clayton, 2026-12-11:
# the first cycle test's auger walked until its gear came down on the camera's clip). After each
# drop it reads where the auger's black/white edge lies in the box, and picks the auger up there
# so the push puts the gear GEAR_TARGET_MM along the clips; after each push it reads where the
# gear went, and learns how far the arm's pick-and-push puts it from where it aimed.
GEAR_TARGET_MM = 41.0            # holder x of the gear's middle: midway between the clips (34-44
                                 # and 124-134 mm from the black end in mpzy's still of 21:51 UTC),
                                 # over tag 40. Tag 40's centre seems ~5 mm toward the far clip
                                 # (46-48, if the clamp's board is 18-20 mm thick)
EDGE_TO_GEAR_MM = 62.0           # the gear's middle (83 mm from the black end) to the black/white
                                 # edge (145), along the auger (21:51 UTC still)
CENTRE_MAX_SHIFT_MM = 15.0       # the pick in the box moves at most this far from where the
                                 # fingers let go (the gear has ~35 mm to each clip)
BOX_PAUSE_S = 1.0                # after dropping it in the box, wait this long before picking it up
CLIPS_PAUSE_S = 1.0              # cycle_test.py: after pushing it into the clips and rising, wait this
                                 # long before going back down for it
# cycle_test.py stops (backs up and parks) when a push into the clips needs more than this much
# current (A, J1..J6) over the session's first push on any joint: the auger's gear on a clip.
# First cycle test (2026-12-10): pushes 1-3 were within 0.2 A of each other; the 4th, onto the
# clip, was +2.2 A on J2 and +3.4 A on J5.
PUSH_EXTRA_A = (1.5, 1.5, 1.5, 1.5, 1.5, 1.5)
MOVE_MM_S = 50.0                 # straight-line moves
APPROACH_MM_S = 20.0             # the last APPROACH_MM down to the grasp and to the release
PULL_MM_S = 8.0                  # pulling out of the clips, and pushing back into them
JOINT_DEG_S = 15.0               # peak joint speed (all moves)
MAX_JOINT_DEG_S2 = 360.0         # arm.follow() takes longer over a move whose stream would ask a
                                 # joint for more acceleration than this: teleop's follower's limit
                                 # (--max-deg-s2), so the arm stays where it has been. 1x never
                                 # reaches it (<= ~290 deg/s2, the rise from the box). On 2026-12-11
                                 # it stretched that rise at 1.5x, 2x and 3x (asked ~530, ~520, ~920)
                                 # and the lower into the box at 3x (session-20261211/speed/)
ACCEL_STEP = 1                   # arm.peak_accel reads the stream's acceleration over this many
                                 # 20 ms steps (1: a bend's sudden change of speed counts in full)
# cycle_test.py --arm-accel (jss265, 2026-12-12: the arm's limits, not teleop's, should govern):
# MAX_JOINT_DEG_S2 and ACCEL_STEP become these. 286 deg/s2 is 5 rad/s2, the top of piper_sdk's
# JointMaxAccConfig (0-500 in 0.01 rad/s2). arm_limits.py read raw 500 (acceleration) and 300 (top
# speed) on every joint on 2026-12-12; the SDK's readback docs give both in 0.001 units, 0.5 rad/s2
# and 0.3 rad/s (17 deg/s), which the arm already outruns in streamed MOVE J (25 deg/s at 3x, 45 in
# teleop), so the units, or whether those limits bind here, are unsure. Read over 60 ms, a bend's change of
# speed is at most 0.06 s x 286 = 17 deg/s, which the arm, taking it at 286 deg/s2, rounds off by
# at most 0.5 deg (~1 mm at the fingers). Read over 20 ms, one bend stretched a whole move 3-7x
# (session-20261212/speed/).
ARM_ACCEL_DEG_S2 = 286.0
ARM_ACCEL_STEP = 3
SPEED_PERCENT = 25               # the arm's own speed cap (MotionCtrl_2), 1-30
# cycle_test.py --speeds "1.5:2,2:2,3:2" (jss265, 2026-12-11): 2 cycles at 1.5x the speeds above,
# then 2 at 2x, then 2 at 3x, then it finishes and parks. A factor multiplies MOVE_MM_S,
# APPROACH_MM_S, PULL_MM_S and JOINT_DEG_S in the legs only: the rise to READY, the park and any
# back-up after a stop stay at 1x, and the gripper, the pauses and the camera's look don't change.
# Session 3's 292 legs at 1x (session-20261211/speed/README.md): the fastest joint target was
# 10.2 deg/s and the TCP 52 mm/s, so 3x asks for ~31 deg/s and ~155 mm/s. The arm is rated
# 180-225 deg/s, teleop's follower lets it go 45 deg/s, and SPEED_PERCENT 25 caps it at ~44
# deg/s (Up_and_Down.py: 20 was ~35 deg/s in #15).
# jss265, 2026-12-12: 25, 50, 75 and 100% of the fastest the joints could go, "about 7x faster
# than at 3x" (session-20261211/speed/max_speed.md: the 3x run's fastest joint, 25 deg/s, at the
# firmware's 172 deg/s), so 100% = 20.6x. The moves are too short to get anywhere near that:
# MAX_JOINT_DEG_S2 and the 0.47 s shortest move hold the fastest joint target to ~53 deg/s and
# the TCP to ~380 mm/s from about 10x up (session-20261212/speed/).
SPEED_FACTOR_MAX = 21.0          # --speeds refuses anything faster (3 until 2026-12-12)
SPEED_PERCENT_FAST = 30          # SPEED_PERCENT for factors over 2: ~52 deg/s, so the arm's own
                                 # cap stays well above the 31 deg/s 3x asks for
SPEED_PERCENT_FASTEST = 40       # ... and over 4: ~70 deg/s (teleop's follower runs at 40%), above
                                 # the ~53 deg/s the fastest moves ask for
# Watching the currents (LIMITS.md). This script sets NO current limit: how hard a joint may
# push is up to the arm itself (its motor drivers, and its collision protection, which was at
# level 1 on every joint on 2026-12-10). Chris, 2026-12-10: the arm's limits, not the script's.
# What the script watches for is a SPIKE where nothing should touch the arm: a joint's current
# jumping by more than SPIKE_A (A, J1..J6) within about SPIKE_WINDOW_S. The moves are smooth,
# so a joint's current only changes slowly unless something pushes on the arm. The pull out of
# the clips is the one move where contact is expected, so it has no spike check.
# On the real arm (2026-12-10: a free-moves test, then run 5, which put the auger in the box), no
# joint's current jumped more than 0.37 A in any move but the pull, so 1 A leaves a margin of
# almost 3. The pull itself, real contact at 8 mm/s, jumped J5 by 1.02 A; the other moves go at
# 20-50 mm/s, so running into something on them should jump a joint faster than that.
SPIKE_A = (1.0, 1.0, 1.0, 1.0, 1.0, 1.0)
SPIKE_WINDOW_S = 0.5             # compare with the currents over this long before ...
SPIKE_SAMPLES = 3                # ... the last 3 readings (60 ms), so one odd reading doesn't count
SPIKE_WINDOW_MIN_S = 0.15        # cycle_test.py --speeds: the window is SPIKE_WINDOW_S / the factor,
                                 # not under this, so the check still sees the short moves of a
                                 # fast leg (at 3x a 0.5 s window missed 45% of the free moving
                                 # time: session-20261211/speed/max_speed.md)
# A STALL on any move, the pull included: a joint more than this behind its target, because
# something stops it (it's pushing as hard as it can) or it can't keep up.
LAG_DEG = 5.0
# cycle_test.py runs for hours, largely unsupervised, and stops only in a real emergency (jss265,
# 2026-12-11). There the limits above, the 1 deg / 3 s arrival check, GRIP_TOLERANCE_MM,
# PUSH_EXTRA_A and a 0.5 s gap in the arm's feedback only WARN (cycle_test.py's events.csv,
# which cycle_watch.py posts on the PR). These STOP it. auger_test.py still stops at the ones
# above, and cycle_test.py --strict does too. What they rest on (LIMITS.md, "The cycle test"):
SPIKE_STOP_A = (3.0, 3.0, 3.0, 3.0, 3.0, 3.0)  # in the 49 legs of the cycle tests so far, no
                                 # move but the pull, the push and the lift out of the box jumped
                                 # more than 0.5 A. The lift's 1.0 A stopped leg 31 (2026-12-11):
                                 # the wrist letting go of a load of up to 1.7 A it took on as the
                                 # fingers closed in the box
LAG_STOP_DEG = 15.0              # no joint has lagged more than 0.43 deg in any cycle test
ARRIVE_STOP_DEG = 3.0            # a move not within 1 deg of its end 3 s after warns; it stops
ARRIVE_STOP_S = 10.0             # only if it isn't within this of its end this long after
GRIP_STOP_MM = 15.0              # the fingers stop this much wider than on the tube in leg 1 (they
                                 # vary by under 1 mm on it; on the auger jammed on its clip,
                                 # 2026-12-10 leg 9, they read 19.5 mm wider)
PUSH_STOP_A = (4.0, 4.0, 4.0, 4.0, 4.0, 4.0)   # a push this much over the session's first push
                                 # (the push onto a clip, 2026-12-10 leg 8: J5 +3.4, J2 +2.2 A;
                                 # the pulls of runs 5-7 drew J5 3.3-5.0 A and broke nothing)
FEEDBACK_WARN_S = 0.5            # a gap in the arm's joint feedback warns ...
FEEDBACK_STOP_S = 2.0            # ... and stops (Up_and_Down.STALE_S, 0.5 everywhere else)
DISK_FLOOR_GB = 2.0              # cycle_test.py finishes (and stops the video) below this much
                                 # free space on the SD card, rather than crash when it's full
VIDEO_FILE_HOURS = 1.0           # cycle_test.py --video starts a new file this often (~1.4 GB each)

# READY: the pose the arm waits in between runs (raised off its rest, like teleop's READY).
READY_LIFT_DEG = 20.0            # J2 up and J3 open by this
PARK_J6_DEG = -52.0              # J6 at READY and when parked (arm_home.json)
# Between runs the arm waits at READY with its motors on ("ready"), or lands on its rest and
# switches its motors off ("park"; slower, ~40 s more per run).
BETWEEN_RUNS = "ready"

# --------------------------------------------------------------------------------------------
# The camera: mpzy's front cam (Camera Module 3 Wide, on the front-left post). calibrate.py
# measures exactly where it is; these are the starting guesses and the --dry-run camera.
# --------------------------------------------------------------------------------------------
CAMERA_INDEX = 0
CAMERA_SIZE = (4608, 2592)       # full sensor
CAMERA_LENS_POSITION = 1.2       # fixed focus (dioptres, 1/m): autofocus would change the calibration
CAMERA_FEED = "front"            # the name livestream/camera.py shares it under, when it does
CAMERA_SETTLE_S = 1.5            # wait before a still from the shared camera (rpicam-still took as long)
CAMERA_FOCAL_PX = 1964.0         # nominal: 2.75 mm lens, 1.4 um pixels
CAMERA_GUESS_POSITION = (574.0, 602.0, 439.0)  # arm frame: calibrate.py on 2026-12-04, at the
CAMERA_GUESS_LOOK_AT = (136.0, 139.0, 149.0)    # arm's front left (calibration.json is exact)
CALIBRATION_FILE = "calibration.json"

# calibrate.py: the card the gripper holds, a tag on each face (README, "Calibrate").
CAL_TAG_IDS = (199, 200)
CAL_TAG_SIZE_MM = 40.0

RESULTS_DIR = "results"
