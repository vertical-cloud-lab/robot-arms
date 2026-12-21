"""A simulated clip cell for --dry-run and the tests, so clip_step.py runs end to end with no arm:
PR #83's simulated PiPER (Arm Control/fake_piper.py, through Powder-Doser Workflow 1's habits),
plus a clip rack, a wall and one clip the gripper can hold.

It is a stand-in, not physics. What it does:
- the clip and the wall sit a little off clip_settings' guesses (RACK_EXPECTED, WALL_EXPECTED),
  as a real cell's would, so teaching has something to find;
- closing the fingers with the clip's tab between them stops them on the tab; the clip then
  moves with the TCP, held where the fingers met it;
- easing or opening lets it go. Over the wall it lands on the lead-ins if it is inside the
  window clip_press.py found (1.0 mm sideways, 0.5 mm along the motor's axis) with its legs'
  ends just over the wall's top; elsewhere it tips over, or falls;
- pressed, it moves down with the fingertips until it is seated (snapped). Pushing past that,
  or the fingertips running into the clip's cap, raises J2's and J3's current, as a real press
  would load the arm (the amounts are made up);
- pressed while still held (clip_settings.PRESS_HELD, deck C), it goes on if the hand is within
  the window held_press.py found at 10 N/mm (PR #95: 1.0 mm along the wall, and across it 0.25
  mm toward the motor, the narrower side, taken both ways here); outside it, its legs land on
  the wall's top and the press stops on the current.
The simulated arm goes exactly where it's sent. Nothing here is used on the real arm.
"""
import math

import poses as P
from poses import C, K, S
from fake_piper import FakePiper  # PR #83's simulated PiPER (../Arm Control, on the path)

SHUT_MM = 34.7               # PR #83 (2026-12-04): the sleeves shut on nothing at 34.7 mm
TAB_READING_MM = SHUT_MM + C.CLIP_TAB_MM[1]  # on the 6 mm tab (if their tips are flat)
TIPS_BELOW_TCP_MM = S.FINGERTIP_MM - C.TCP_MM  # 6
PRESS_A_PER_MM = 2.5         # J2 and J3: extra current per mm pushed past seated (made up)
SNAP_A = 0.3                 # ... while pushing the clip down the lead-ins (made up)
JAM_A = 4.0                  # ... when the fingertips or the clip's legs run into something
HELD_ALONG_MM = 1.0          # PRESS_HELD: held_press.py's window at 10 N/mm, along the fingers'
HELD_ACROSS_MM = 0.25        # closing line (along the wall, for the turned fin) and across it


def shifted(place, off):
    """A place moved by off = (out, left, up) mm, in the arm's radial frame there."""
    x, y, z, yaw = place
    o, l = P.radial((x, y, z))
    return (x + off[0] * o[0] + off[1] * l[0], y + off[0] * o[1] + off[1] * l[1], z + off[2], yaw)


class ClipCell:
    """rack_off, wall_off: (out, left, up) mm of where the first clip in the rack and the wall
    really are, from clip_settings' guesses."""

    def __init__(self, rack_off=(1.3, 0.6, 0.0), wall_off=(-0.8, -1.1, -0.35)):
        guess = P.places()
        self.rack = shifted(guess["rack"], rack_off)     # TCP holding clip 0, true
        self.let_go = shifted(guess["wall"], wall_off)   # TCP at the let-go height, true
        self.seat_z = self.let_go[2] - C.CLIP_LEG_MM - C.LET_GO_GAP_MM  # ... clip seated
        self.reset()
        self.piper = None

    def reset(self):
        """What a person does between runs: a clip in the rack, the wall bare."""
        self.clip = "rack"   # "rack", "held", "lead-ins", "on", "tipped", "dropped"
        self.pose = self.rack  # (x, y, z, yaw) of the TCP that would hold the clip as it lies
        self.held = None     # while held: (across, up) of the clip from the TCP, mm
        self.landed = None   # where it was let go over the wall: (along, sideways, legs' gap)
        self.held_on = False  # PRESS_HELD: pressed on (seated) while still held

    def make_arm(self):
        self.piper = SimArm(self)
        return self.piper

    # ---------------------------------------------------------------- geometry
    def tcp(self, q=None):
        """(x, y, z, yaw, tilt) of the TCP, from the simulated arm's joints (or q)."""
        return P.describe(self.piper.joints_now() if q is None else q)

    def offset(self, of, frm):
        """(along, across, up): of minus frm, along frm's fingers' closing line (the motor's
        axis), across it (sideways along the wall) and up, mm."""
        a = math.radians(frm[3])
        d = [of[0] - frm[0], of[1] - frm[1]]
        return (d[0] * math.cos(a) + d[1] * math.sin(a),
                -d[0] * math.sin(a) + d[1] * math.cos(a), of[2] - frm[2])

    def clip_now(self, q=None):
        """The TCP pose that would hold the clip where it is now."""
        if self.clip != "held":
            return self.pose
        x, y, z, yaw, _ = self.tcp(q)
        across, up = self.held
        a = math.radians(yaw)
        return (x - across * math.sin(a), y + across * math.cos(a), z + up, yaw)

    # ---------------------------------------------------------------- what the gripper meets
    def close_on(self, reading_before):
        """The fingers are closing: is the tab between them? Then they stop on it."""
        if self.clip not in ("rack", "lead-ins", "on"):
            return False
        x, y, z, yaw, tl = self.tcp()
        along, across, up = self.offset(self.pose, (x, y, z, yaw))
        room = (reading_before - TAB_READING_MM) / 2  # how far off the tab may be, each side
        if abs(along) > room or abs(across) > C.CLIP_TAB_MM[0] / 2 - 1.0 or tl > 3.0:
            return False
        if not -C.CLIP_TAB_MM[2] + 6.0 <= up <= 1.0:  # tips over the cap, 6 mm of tab held
            return False
        self.held = (across, up)
        self.clip = "held"
        return True

    def opened(self):
        """The fingers opened: where does the clip go?"""
        now = self.clip_now()
        self.held = None
        if self.held_on:  # pressed on while held: it stays on, at the wall
            self.clip, self.held_on = "on", False
            self.pose = (*self.let_go[:2], self.seat_z, self.let_go[3])
            return
        along, across, up = self.offset(now, self.let_go)
        gap = up + C.LET_GO_GAP_MM  # the legs' ends over the wall's top
        if abs(along) <= C.WINDOW_ALONG_MM and abs(across) <= C.WINDOW_SIDEWAYS_MM \
                and -0.5 <= gap <= 1.0:
            self.clip = "lead-ins"
            self.pose = (*self.let_go[:2], self.seat_z + C.REST_ABOVE_SEATED_MM, self.let_go[3])
            self.landed = (along, across, gap)
            return
        if abs(along) < 12 and abs(across) < 20 and gap < 30:
            self.clip, self.landed = "tipped", (along, across, gap)
            return
        along, across, up = self.offset(now, self.rack)
        if abs(along) <= 1.5 and abs(across) <= 1.5 and -0.5 <= up <= 2.5:
            self.clip, self.pose = "rack", self.rack  # put back in the rack
            return
        self.clip = "dropped"

    def load(self, q):
        """Extra current (A) on J2 and J3 from pushing on the clip, at joints q; and the clip
        moving down when pressed."""
        x, y, z, yaw, _ = self.tcp(q)
        if self.clip in ("lead-ins", "on"):
            along, across, up = self.offset(self.pose, (x, y, z, yaw))
            if abs(along) < 6 and abs(across) < 10:  # the fingertips over the cap and tongue
                push = (self.pose[2] - 1.0) - z  # how far the tips are into its resting height
                if push > 0:
                    if self.clip == "lead-ins":
                        self.pose = (*self.pose[:2], max(self.seat_z, self.pose[2] - push),
                                     self.pose[3])
                        if self.pose[2] <= self.seat_z + 1e-6:
                            self.clip = "on"
                        return SNAP_A
                    return min(JAM_A * 2, PRESS_A_PER_MM * push)
        if self.clip == "rack":  # the fingertips onto clip 0's cap, beside the tab?
            along, across, up = self.offset(self.pose, (x, y, z, yaw))
            if abs(across) < 18 and abs(along) < 8 and up > 1.2:
                return JAM_A
        if self.clip == "held" and C.PRESS_HELD:  # pressed on while held (deck C)
            along, across, up = self.offset(self.clip_now(q), self.let_go)
            if up + C.LET_GO_GAP_MM < -0.5 and abs(along) < 6 and abs(across) < 18:
                if abs(along) > HELD_ALONG_MM or abs(across) > HELD_ACROSS_MM:
                    return JAM_A  # its legs on the wall's top: the press stops on the current
                past = -up - C.CLIP_LEG_MM - C.LET_GO_GAP_MM  # mm past seated
                if past >= 0.0:
                    # snapped: the sleeves slide down the fin until their tips are on the cap
                    # (FINGERTIP_OVER_CAP_MM), then push it
                    self.held_on = True
                    on_cap = max(0.0, past - C.FINGERTIP_OVER_CAP_MM)
                    return min(JAM_A * 2, SNAP_A + PRESS_A_PER_MM * on_cap)
                return SNAP_A  # the barbs riding the lead-ins
        if self.clip == "held":  # the held clip's legs onto the wall's top, off the window?
            along, across, up = self.offset(self.clip_now(q), self.let_go)
            if up + C.LET_GO_GAP_MM < -0.5 and abs(along) < 6 and abs(across) < 18 and not (
                    abs(along) <= C.WINDOW_ALONG_MM and abs(across) <= C.WINDOW_SIDEWAYS_MM):
                return JAM_A
        return 0.0

    def hint(self, arm):
        """What a person would see (the `sim` command in a dry run's teach)."""
        x, y, z, yaw, _ = self.tcp()
        o, l = P.radial((x, y, z))
        if self.clip == "held":
            c = self.clip_now()
            d = [self.let_go[i] - c[i] for i in range(3)]
            return (f"holding the clip; the let-go pose is {K.dot(d, o):+.2f} mm out, "
                    f"{K.dot(d, l):+.2f} mm left and {d[2]:+.2f} mm up from here: the legs' "
                    f"ends are {C.LET_GO_GAP_MM - d[2]:.2f} mm over the wall's top")
        if self.clip in ("rack", "lead-ins", "on"):
            d = [self.pose[i] - (x, y, z)[i] for i in range(3)]
            return (f"the clip ({self.clip}): its tab is {K.dot(d, o):+.2f} mm out and "
                    f"{K.dot(d, l):+.2f} mm left of the fingers' middle; the fingertips are "
                    f"{C.FINGERTIP_OVER_CAP_MM - d[2]:.2f} mm over its cap")
        return f"the clip has {self.clip}" + (f" (let go {self.landed[0]:+.2f} mm along, "
                                               f"{self.landed[1]:+.2f} mm sideways, legs "
                                               f"{self.landed[2]:.2f} mm up)"
                                               if self.landed else "")


class SimArm(FakePiper):
    """fake_piper's arm, whose gripper closes on the cell's clip."""

    def __init__(self, cell):
        super().__init__()
        self.cell = cell
        with self.lock:
            self.grip = self.grip_cmd = 70.0  # a reading the real gripper could have
        self.last_cmd = 70.0

    def joints_now(self):
        with self.lock:
            return list(self.q)

    def GripperCtrl(self, gripper_angle=0, gripper_effort=0, gripper_code=0, set_zero=0):
        cmd = gripper_angle / 1000
        cell = self.cell
        before = self.grip
        opening, closing = cmd > self.last_cmd + 1e-6, cmd < self.last_cmd - 1e-6
        self.last_cmd = cmd
        if cell.clip == "held" and opening and cmd > TAB_READING_MM + 0.4:
            cell.opened()
        elif closing and cmd < before - 0.05 and cell.clip != "held":
            cell.close_on(before)
        if cell.clip == "held":
            cmd = max(cmd, TAB_READING_MM)  # the fingers stop on the tab
        cmd = max(cmd, SHUT_MM)             # ... or on each other
        super().GripperCtrl(round(cmd * 1000), gripper_effort, gripper_code, set_zero)

    def _currents(self):
        """fake_piper's, with J5 holding the gripper up while the arm is off its rest (as PR
        #83's sim.py), and the clip's load on J2 and J3."""
        amps = super()._currents()
        if self.enabled and self.q[1] > 5.0:
            amps[4] = -1.8
        if self.enabled:  # (called with self.lock held: read self.q directly)
            extra = self.cell.load(list(self.q))
            amps[1] += extra
            amps[2] -= extra
        return amps
