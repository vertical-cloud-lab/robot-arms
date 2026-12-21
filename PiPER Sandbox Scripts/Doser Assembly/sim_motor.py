"""A simulated motor cell for motor_step.py --dry-run and the tests, so the motor step runs end to
end with no arm: PR #83's simulated PiPER (Arm Control/fake_piper.py), plus a printed cradle
with one NEMA-11 in it, and the changed plate's motor slot.

It is a stand-in, not physics. What it does:
- the motor and the plate sit a little off motor_settings' guesses (CRADLE_EXPECTED,
  SLOT_EXPECTED, set by clip_settings.DECK), as a real cell's would, so teaching has something
  to find;
- closing the fingers across the motor stops them on its sides (28.2 mm). Closing, they centre
  it between them, as the sleeves do in PR #95's cradle_pick.py; it then moves with the TCP;
- opening lets it go. Over the plate, it drops into its seat if it is inside the window PR #95's
  insertion.py and monday/iterations/wall-chamfer found at 10 N/mm with a grip of 3: 0.5 mm
  toward the wall (thanks to the wall's 1 mm back chamfer; 0 without it, --sim "chamfer=0") to
  1.25 mm back from flush with the wall's back face, 1 mm either way across, square within
  1 deg, let go less than 1 mm over its seat. Further toward the wall it lands on the wall's
  top; off to the side, on the outer rail's lip. Elsewhere it falls;
- lowered onto the wall's top or the lip while held, it loads J2 and J3 (made-up amounts), so
  the move stops on PR #83's spike check, as a real snag would.
"Toward the wall" is from the motor's middle toward the clip's seat on the wall
(clip_settings.WALL_EXPECTED). The simulated arm goes exactly where it's sent. Nothing here is
used on the real arm.
"""
import math

import poses as P
from poses import C, K, M, S
from fake_piper import FakePiper  # PR #83's simulated PiPER (../Arm Control, on the path)

SHUT_MM = 34.7                       # PR #83 (2026-12-04): the sleeves shut on nothing at 34.7 mm
MOTOR_READING_MM = SHUT_MM + M.MOTOR_W_MM  # on the motor's sides
# Where the motor still seats, let go square, at 10 N/mm with a grip of 3 (PR #95's monday/
# iterations/wall-chamfer): mm back from flush (- = toward the wall), by the wall's back chamfer
WINDOW_BACK_MM = {0.0: (0.0, 1.25), 1.0: (-0.5, 1.25)}
WINDOW_ACROSS_MM = 1.0               # ... and within 1 mm across (2 at a grip of 3; kept at 2's)
WINDOW_TURN_DEG = 1.0                # ... and square within 1 deg
JAM_A = 4.0                          # J2/J3 current when the held motor sits on the wall or a lip


def shifted(place, off, turn=0.0):
    """A place moved by off = (out, left, up) mm, in the arm's radial frame there, and turned."""
    x, y, z, yaw = place
    o, l = P.radial((x, y, z))
    return (x + off[0] * o[0] + off[1] * l[0], y + off[0] * o[1] + off[1] * l[1], z + off[2],
            yaw + turn)


class MotorCell:
    """cradle_off, slot_off: (out, left, up) mm of where the motor in its cradle and its seat in
    the plate really are, from motor_settings' guesses; slot_turn: the plate turned (deg)."""

    def __init__(self, cradle_off=(0.9, -0.7, 0.0), slot_off=(-0.6, 0.8, -0.2), slot_turn=0.0,
                 chamfer_mm=1.0):
        guess = P.motor_places()
        if "cradle" not in guess or "slot" not in guess:
            raise SystemExit("motor_settings has no CRADLE_EXPECTED or SLOT_EXPECTED: set "
                             "clip_settings.DECK (C, A or B)")
        self.cradle = shifted(guess["cradle"], cradle_off)   # TCP holding it in the cradle, true
        self.let_go = shifted(guess["slot"], slot_off, slot_turn)  # TCP at the let-go, true
        self.seat_z = self.let_go[2] - M.LET_GO_GAP_MM      # ... holding it seated
        wx, wy = C.WALL_EXPECTED[:2]
        sx, sy = M.SLOT_EXPECTED[:2]
        d = math.hypot(wx - sx, wy - sy) or 1.0
        self.to_wall = ((wx - sx) / d, (wy - sy) / d)       # from the motor's middle to the wall
        self.wall_top = C.WALL_BASE_MM + C.WALL_TOP_MM
        self.window_back = WINDOW_BACK_MM[float(chamfer_mm)]  # the plate's wall: 1.0 chamfered, 0 not
        self.reset()
        self.piper = None

    def reset(self):
        """What a person does between runs: a motor in the cradle, the plate's slot empty."""
        self.motor = "cradle"  # "cradle", "held", "seated", "on the wall", "on the lip", "dropped"
        self.pose = self.cradle  # (x, y, z, yaw) of the TCP that would hold the motor as it lies
        self.held = None       # while held: (along the motor's axis, up) from the TCP, mm
        self.landed = None     # where it was let go: (back from flush, across, turned, gap)

    def make_arm(self):
        self.piper = MotorSimArm(self)
        return self.piper

    # ---------------------------------------------------------------- geometry
    def tcp(self, q=None):
        return P.describe(self.piper.joints_now() if q is None else q)

    def motor_now(self, q=None):
        """The TCP pose that would hold the motor where it is now."""
        if self.motor != "held":
            return self.pose
        x, y, z, yaw, _ = self.tcp(q)
        axis, up = self.held
        a = math.radians(yaw)
        return (x - axis * math.sin(a), y + axis * math.cos(a), z + up, yaw)

    def at_seat(self, pose):
        """(back from flush, across, turned, up) of pose against the true let-go pose (which is
        motor_settings.LET_GO_BACK_MM back from flush): back = away from the wall's back face
        along the motor's axis, mm; across = along the fingers' line, mm."""
        dx, dy = pose[0] - self.let_go[0], pose[1] - self.let_go[1]
        back = M.LET_GO_BACK_MM - (dx * self.to_wall[0] + dy * self.to_wall[1])
        across = -dx * self.to_wall[1] + dy * self.to_wall[0]
        turned = K.wrap90(pose[3] - self.let_go[3])
        return back, across, turned, pose[2] - self.let_go[2]

    # ---------------------------------------------------------------- what the gripper meets
    def close_on(self, reading_before):
        """The fingers are closing: is the motor between them? Then they centre it and stop."""
        if self.motor not in ("cradle", "seated", "on the wall", "on the lip"):
            return False
        x, y, z, yaw, tl = self.tcp()
        a = math.radians(yaw)
        dx, dy = self.pose[0] - x, self.pose[1] - y
        along = dx * math.cos(a) + dy * math.sin(a)       # along the fingers' closing line
        axis = -dx * math.sin(a) + dy * math.cos(a)       # along the motor's axis
        up = self.pose[2] - z
        room = (reading_before - MOTOR_READING_MM) / 2
        turned = abs(K.wrap90(self.pose[3] - yaw))
        if abs(along) > room or abs(axis) > 8.0 or tl > 3.0 or turned > 6.0:
            return False
        tips_over_underside = M.TIPS_OVER_UNDERSIDE_MM - up
        if not 3.0 <= tips_over_underside <= 20.0:       # on the cradle's lips, or over the top
            return False
        self.held = (axis, up)  # centred across by the closing sleeves
        self.motor = "held"
        return True

    def opened(self):
        """The fingers opened: where does the motor go?"""
        now = self.motor_now()
        self.held = None
        back, across, turned, up = self.at_seat(now)
        gap = up + M.LET_GO_GAP_MM  # its underside over the seat
        if abs(back) < 20 and abs(across) < 20 and gap < 40:
            self.landed = (back, across, turned, gap)
            if back < self.window_back[0] - 1e-6:
                self.motor, self.pose = "on the wall", now  # its front edge on the wall's top
            elif (back <= self.window_back[1] + 1e-6 and abs(across) <= WINDOW_ACROSS_MM + 1e-6
                    and abs(turned) <= WINDOW_TURN_DEG + 1e-6 and -0.3 <= gap <= 1.0):
                self.motor = "seated"
                self.pose = (*self.let_go[:2], self.seat_z, self.let_go[3])
            else:
                self.motor, self.pose = "on the lip", now
            return
        x, y, z, yaw = self.cradle
        if math.hypot(now[0] - x, now[1] - y) < 3.0 and -0.5 <= now[2] - z <= 3.0:
            self.motor, self.pose = "cradle", self.cradle  # put back in the cradle
            return
        self.motor = "dropped"

    def load(self, q):
        """Extra current (A) on J2 and J3 from the held motor landing on something."""
        if self.motor != "held":
            return 0.0
        back, across, turned, up = self.at_seat(self.motor_now(q))
        gap = up + M.LET_GO_GAP_MM  # the underside over the seat
        if abs(back) < 25 and abs(across) < 20:
            # forward of flush, its front face's bottom edge comes down on the wall's top, 32.2 mm
            # over the seat (the wall's top, 53.35 mm, less the rails' 21.15)
            over_wall = gap - (self.wall_top - (C.WALL_BASE_MM + M.RAIL_TOP_MM))
            if back < self.window_back[0] - 1e-6 and over_wall < 0.0:
                return JAM_A
            if (abs(across) > WINDOW_ACROSS_MM + 1e-6 or back > self.window_back[1] + 1e-6
                    or abs(turned) > WINDOW_TURN_DEG + 1e-6) and gap < 3.9:
                return JAM_A  # on the outer rail's lip (3.9 mm over the rails) or the stop
            if gap < -0.3:
                return JAM_A  # pushing it down onto its rails
        return 0.0

    def hint(self, arm):
        """What a person would see (the `sim` command in a dry run's teach)."""
        x, y, z, yaw, _ = self.tcp()
        o, l = P.radial((x, y, z))
        if self.motor == "held":
            back, across, turned, up = self.at_seat(self.motor_now())
            d = [self.let_go[i] - self.motor_now()[i] for i in range(3)]
            return (f"holding the motor; the let-go pose is {K.dot(d, o):+.2f} mm out, "
                    f"{K.dot(d, l):+.2f} mm left and {d[2]:+.2f} mm up from here (the motor is "
                    f"{back:+.2f} mm back from flush, {across:+.2f} mm across, turned "
                    f"{turned:+.2f} deg; its underside {up + M.LET_GO_GAP_MM:.2f} mm over its seat)")
        if self.motor in ("cradle", "seated", "on the wall", "on the lip"):
            d = [self.pose[i] - (x, y, z)[i] for i in range(3)]
            return (f"the motor ({self.motor}): its middle is {K.dot(d, o):+.2f} mm out and "
                    f"{K.dot(d, l):+.2f} mm left of the fingers' middle, turned "
                    f"{K.wrap90(self.pose[3] - yaw):+.2f} deg; the sleeves' tips are "
                    f"{M.TIPS_OVER_UNDERSIDE_MM - d[2]:.2f} mm over its underside")
        return f"the motor has {self.motor}" + (
            f" (let go {self.landed[0]:+.2f} mm back from flush, {self.landed[1]:+.2f} mm across, "
            f"turned {self.landed[2]:+.2f} deg, {self.landed[3]:.2f} mm up)" if self.landed else "")


class MotorSimArm(FakePiper):
    """fake_piper's arm, whose gripper closes on the cell's motor."""

    def __init__(self, cell):
        super().__init__()
        self.cell = cell
        with self.lock:
            self.grip = self.grip_cmd = 80.0
        self.last_cmd = 80.0

    def joints_now(self):
        with self.lock:
            return list(self.q)

    def GripperCtrl(self, gripper_angle=0, gripper_effort=0, gripper_code=0, set_zero=0):
        cmd = gripper_angle / 1000
        cell = self.cell
        before = self.grip
        opening, closing = cmd > self.last_cmd + 1e-6, cmd < self.last_cmd - 1e-6
        self.last_cmd = cmd
        if cell.motor == "held" and opening and cmd > MOTOR_READING_MM + 0.4:
            cell.opened()
        elif closing and cmd < before - 0.05 and cell.motor != "held":
            cell.close_on(before)
        if cell.motor == "held":
            cmd = max(cmd, MOTOR_READING_MM)  # the fingers stop on the motor's sides
        cmd = max(cmd, SHUT_MM)
        super().GripperCtrl(round(cmd * 1000), gripper_effort, gripper_code, set_zero)

    def _currents(self):
        amps = super()._currents()
        if self.enabled and self.q[1] > 5.0:
            amps[4] = -1.8  # J5 holding the gripper up, as PR #83's sim.py
        if self.enabled:
            extra = self.cell.load(list(self.q))
            amps[1] += extra
            amps[2] -= extra
        return amps
