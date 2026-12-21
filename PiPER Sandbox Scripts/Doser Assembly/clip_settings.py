"""Every number the clip step uses, in one place. Edit this file, not the scripts.

The clip step is step 3 of PR #95's build plan (bom/station-concept/animate_station.py,
plan_dfa()): the arm picks a printed motor clip out of its rack by its tab, holds it over the
changed plate's motor wall with its legs 0.1 mm over the wall's top, eases its fingers open
0.5 mm a side so the clip drops onto the wall's lead-ins between them, then presses it on with
the fingers' ends until its barbs snap into their grooves.

Units are mm and degrees, in PR #83's ARM FRAME: origin under the arm's base on the table, x
straight out in front of the arm (J1 = 0), y to the arm's left, z up.

The arm's own limits are not here. They come from PR #83's settings.py, unchanged: J1's range
(-20..70), J6's 90-degree window (-52..38), J4 held at 0, the keep-out boxes (the A1 mini), the
table clearance, the spike and stall checks, READY and the park.

MEASURE = an estimate; measure it on the real cell. TEACH = only where teaching starts: a run
goes to the poses saved with `clip_step.py teach`, never to these.

DECK (just below) picks one of PR #95's Monday decks, and sets every number that changes between
them: the spots, the heights, the clip's tab, PRESS_HELD and the travel height (decks.py). Leave
it "" for PR #114's wall test print, which uses the numbers in this file as they are.
"""

# --------------------------------------------------------------------------------------------
# Which deck. "" = the wall test print on the table; "C", "A" or "B" = PR #95's Monday decks.
# --------------------------------------------------------------------------------------------
DECK = ""

# --------------------------------------------------------------------------------------------
# The clip and the wall (PR #95: animate_station.py's CLIP_PARTS, LET_GO, EASE, CLIP_REST,
# doser_dfa.py's clip and wall test print, clip_press.py's let-go and press).
# --------------------------------------------------------------------------------------------
WALL_TOP_MM = 53.35          # the wall's top above whatever the wall test print stands on
CLIP_LEG_MM = 14.0           # the legs reach this far below the cap's underside
CLIP_CAP_MM = 3.0            # the cap: it lies on the wall's top once the clip is on
CLIP_TAB_MM = (8.0, 6.0, 12.0)  # the tab: along the wall, across it (the fingers close on these
                             # 6 mm, along the motor's axis), and how far it stands above the cap
LET_GO_GAP_MM = 0.1          # when the fingers ease, the legs' ends are this far over the wall
DROP_MM = 1.2                # eased, the clip drops this far onto the lead-ins (clip_press.py)
REST_ABOVE_SEATED_MM = 12.9  # resting on the lead-ins, the clip is this far above seated (CLIP_REST)
PRESS_PAST_SEATED_MM = 0.6   # the press goes this far past seated (clip_press.py's let-go)
# The window clip_press.py found for the let-go (friction 0.35, the lead-ins): the clip goes on
# from up to 1.0 mm off sideways (along the wall) and 0.5 mm either way along the motor's axis.
# Only the simulated cell (sim_clip.py) uses these; the real clip is what it is.
WINDOW_SIDEWAYS_MM = 1.0
WINDOW_ALONG_MM = 0.5

# --------------------------------------------------------------------------------------------
# The gripper on the clip.
# --------------------------------------------------------------------------------------------
# PR #83's TCP (settings.TCP_MM, 140) is where the auger's tube sits in the finger sleeves'
# recess. The clip's tab is held at the sleeves' tips instead: their last 12 mm, with the tips
# FINGERTIP_OVER_CAP_MM over the cap. So this script's TCP, the point every pose and nudge is
# about, is 6 mm up from the fingertips (settings.FINGERTIP_MM, 162).                   MEASURE
TCP_MM = 156.0
FINGERTIP_OVER_CAP_MM = 1.0  # the fingertips this far over the cap while they hold the tab
# The press: from the let-go pose straight down by the legs, the gap and the fingertips' height
# over the cap (the cap then sits on the wall), plus PRESS_PAST_SEATED_MM. 15.7 mm.
PRESS_MM = CLIP_LEG_MM + LET_GO_GAP_MM + FINGERTIP_OVER_CAP_MM + PRESS_PAST_SEATED_MM
EASE_MM = 1.0                # the ease: the gripper's reading opens this much, 0.5 mm a side,
                             # if the reading is the gap between the fingers.        MEASURE
                             # (check with calipers: In-person step 3 in PR #95's thread)
OPEN_MARGIN_MM = 8.0         # open this much wider than the reading on the tab before going down
                             # onto it (4 mm a side), and after the press, to let go
GRIP_CLOSE_TO_MM = 30.0      # told to close to this reading, well past where the sleeves meet,
                             # so it stops on the tab and squeezes it (as PR #83's grasp)
GRIP_EFFORT_NM = 2.0         # piper_sdk's 0-5 (5 is about 40 N): the clip is 4 g of PETG
TAB_TOLERANCE_MM = 1.5       # closed more than this from the reading teach saved on the tab:
                             # not on the tab (the run stops before lifting)
PRESS_HELD = False           # True: press the clip on while the fingers still hold it, with no
                             # ease (deck C's turned clip, whose fin the fingers close on); False:
                             # ease first, so the clip drops onto the wall's lead-ins (as drawn)

# --------------------------------------------------------------------------------------------
# Where things are. TEACH: starting points only. Placed in the free sector PR #83's layout
# leaves in front of the arm: J1 between the black shelf's keep-out box (y < -35) and PR #83's
# auger holder (J1 = 37), about 250 mm out, where the gripper can point straight down lowest
# on J5 (see "Straight down" in the README).
# --------------------------------------------------------------------------------------------
# The wall: (x, y) of the middle of the wall's top, the direction (deg, arm frame) of the
# motor's axis (the fingers close along it), and the height of what the wall stands on: 0 for
# the wall test print on the table, 4 for the changed plate in its nest, + 10.75 on PR #95's grid.
WALL_EXPECTED = (248.0, 25.0, 5.8)
WALL_BASE_MM = 0.0
# The clip rack (PR #95's dfa/tooling/clip_rack.stl, on the table): (x, y) of the middle of the
# first clip's cap, the direction of the clips' motor-axis line, and the cap's underside above
# the table (the rack holds each clip's cap 20 mm up).
RACK_EXPECTED = (205.0, 98.0, 25.5)
RACK_CAP_MM = 20.0

# --------------------------------------------------------------------------------------------
# The moves.
# --------------------------------------------------------------------------------------------
# Straight down. The clip has to go onto the wall square, so every move with the clip near the
# rack or the wall keeps the gripper pointing straight down. With the sleeves' 162 mm, that
# needs J5 near its 70-degree limit even low over the table, so the arm carries the clip low:
TRAVEL_Z_MM = 88.0           # TCP height for moves between the rack and the wall: the clip's
                             # legs 64 mm up, 10.6 mm over the wall test print's top
J5_MAX_DEG = 69.0            # no pose of this script needs more J5 than this (the limit is 70)
TILT_MAX_DEG = 0.5           # no pose of this script tips the gripper more than this off
                             # straight down
SETTLE_S = 0.6               # after the ease: time for the clip to drop onto the lead-ins
MOVE_MM_S = 40.0             # between the rack and the wall, and up to READY
APPROACH_MM_S = 15.0         # straight down onto the clip in the rack and the let-go pose
SLOW_LAST_MM = 10.0          # ... at APPROACH_MM_S only for this last part; above it, MOVE_MM_S.
                             # The slow part starts at the travel height if that is lower, so
                             # the arm never climbs on the way down
LIFT_MM_S = 15.0             # lifting the clip off its rib in the rack
PRESS_MM_S = 3.0             # the press (5 s for its 15.7 mm)
# The press is the one move meant to push on something, so it has no spike check (as PR #83's
# pull out of the clips). It stops if any joint's current rises this far over its value just
# before the press, which caps the force. The real press needs about 5 N (clip_press.py), a
# fraction of an amp. MEASURE: set it from the first presses' traces.
PRESS_STOP_A = (2.0, 2.0, 2.0, 2.0, 2.0, 2.0)

# --------------------------------------------------------------------------------------------
# Teaching.
# --------------------------------------------------------------------------------------------
STEPS_MM = (0.1, 0.5, 1.0, 5.0, 10.0)   # the keys 1-5: how far one key press nudges
TURNS_DEG = (0.1, 0.25, 0.5, 1.0, 5.0)  # ... and turns the fingers (the keys [ and ])
JOG_MM_S = 10.0              # how fast a nudge goes
JOG_FENCE_MM = 80.0          # a nudge may not take the TCP further than this from where the
                             # last goto put it (so a held key can't walk the arm away)
LINE_MAX_MM = 120.0          # one typed move (": down 50") goes at most this far
READ_SAMPLES = 25            # a saved pose's measured joints: the mean of this many readings
READ_S = 0.5                 # ... over this long

POSES_FILE = "poses.json"    # the saved poses, next to this file (commit it after teaching)
RESULTS_DIR = "results"
