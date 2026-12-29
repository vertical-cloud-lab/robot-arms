"""Teach mode (clip_step.py teach): nudge the arm from the keyboard, as little as 0.1 mm at a
time, and save the pose it is in under a name.

Every nudge is a straight move of the TCP with the gripper pointing straight down. Before it is
sent, the new pose goes through PR #83's checks (joint limits, J1's range, J6's window, the
table, the keep-out boxes) and this folder's (J5, straight down); a nudge that fails one isn't
sent, and the reason is printed. While it moves, PR #83's arm.follow() watches for a spike in
any joint's current and for a stall, and holds the arm where it is if either happens.

Nudges add up exactly: each starts from the joint angles last sent, not from the arm's own
reading, so ten 0.1 mm nudges are 1.0 mm of commanded travel. Whether the arm itself moves
0.1 mm is another matter: the PiPER's rated repeatability is 0.1 mm, so expect single 0.1 mm
nudges to show unevenly, and watch the fingers, not the numbers.

Keys (no Enter needed; a terminal on mpzy, or `ssh -t` to it):
    w / s     out / in: away from / toward the arm's base
    a / d     left / right, seen from the arm's base looking out
    r / f     up / down
    [ / ]     turn the fingers anticlockwise / clockwise (seen from above)
    1 2 3 4 5 the step: 0.1, 0.5, 1, 5 or 10 mm (and 0.1, 0.25, 0.5, 1 or 5 deg for [ and ])
    o / c     open / close the gripper by the step (at least 0.1 mm)
    g         grip: close on what's between the fingers
    e         ease: open the gripper clip_settings.EASE_MM (0.5 mm a side)
    p         save this pose (asks for a name)
    m         go to a saved pose or a place (asks for a name), from above
    k         check a saved pose: go up 10 mm (at most to the travel height) and back down
              onto it, 3 times
    z         zero the load reading
    space     where the arm is
    :         type a command (below)
    h or ?    this help
    q         finish: up, back to READY, park
Ctrl-C stops: the arm holds where it is and asks what to do. If the terminal closes (an SSH
drop), nothing more moves: the arm holds where it is, motors on, for --recover.

Typed commands (also what --commands FILE holds, one per line; # starts a comment):
    out|in|left|right|up|down [MM]   move that way MM (default: the step)
    x|y|z MM                         move along the arm frame's axis
    turn DEG                         turn the fingers (+ = anticlockwise from above)
    step MM                          the step for the keys
    gripper MM | wider MM | narrower MM | grip | ease
    goto NAME [MM_ABOVE]             a saved pose, or a place: rack, wall
    save NAME [note...]              save this pose
    check NAME [TIMES]               up 10 mm (at most to the travel height) and back down
                                     onto it, TIMES times
    where | zero | list | ready | help | done
    Nx COMMAND                       COMMAND N times (as N key presses), e.g. 5x down
"""
import contextlib
import io
import math
import os
import select
import sys
import time

import poses as P
from poses import C, K, S

HELP = __doc__[__doc__.index("Keys"):]
KEYS = {"w": "out", "s": "in", "a": "left", "d": "right", "r": "up", "f": "down"}
STEP_KEYS = {str(i + 1): i for i in range(len(C.STEPS_MM))}


def say_now(text):
    """print, flushed: under arm_power.py run this script's output is a pipe, which Python
    would otherwise hold back in a buffer."""
    print(text, flush=True)


class Stop(Exception):
    """A fault (E-stop, power, the arm's own protection, no feedback): stop teaching."""


class Closed(Exception):
    """The terminal the keys come from has closed (an SSH drop): nobody can see the arm or press
    a key, so nothing more moves. The arm is left holding where it is, motors on."""


class Teacher:
    """The teach session. arm: PR #83's arm.Arm, already risen to READY. poses: poses.Poses.
    places: {name: (x, y, z, yaw)} of the TCP where the fingers hold the clip (rack, wall).
    hint(text): the simulated cell's view (dry runs: the `sim` command)."""

    def __init__(self, arm, poses, places, log=None, dry_run=False, hint=None, out=say_now):
        self.arm, self.poses, self.places = arm, poses, places
        self.q = list(arm.ready)       # the joint angles last sent
        self.down = False              # pointing straight down (after the first goto)
        self.anchor = None             # the TCP where the last goto put it (the fence's centre)
        self.step = 0                  # index into C.STEPS_MM / C.TURNS_DEG
        self.base_amps = None          # the currents when the load reading was zeroed
        self.holding = False           # the gripper closed on something
        self.log = log                 # a file: every command, and arm.follow()'s own lines
        self.dry_run, self.hint, self.out = dry_run, hint, out
        self.moves = 0
        self.keymode = False           # keys: where() after every key; typed: a short line
        # What is being taught. The clip step's defaults; motor_step.py sets the motor's.
        self.travel = C.TRAVEL_Z_MM    # the TCP's height for moves across
        self.held = True               # what P.checks() gets while holding: True = a clip
                                       # (legs 24 mm below the TCP), a number = mm below the TCP
        self.grip_effort = C.GRIP_EFFORT_NM
        self.pose_names = ("clip_pick", "clip_release")  # saved holding what's taught
        self.thing = "the tab"
        self.grip_check = None         # grip_check(width, shut) -> a warning ('' if none)

    # ---------------------------------------------------------------- reading the arm
    def say(self, text):
        self.out(text)
        if self.log:
            self.log.write(text + "\n")
            self.log.flush()

    def where(self):
        x, y, z, yaw, tl = P.describe(self.q)
        text = (f"TCP ({x:.2f}, {y:.2f}, {z:.2f}) mm, fingers {yaw:+.2f} deg, J5 {self.q[4]:.1f}, "
                f"gripper {self.arm.gripper_mm():.2f} mm, step {C.STEPS_MM[self.step]:g} mm")
        if self.anchor and self.down:
            o, l = P.radial(self.anchor)
            d = [a - b for a, b in zip((x, y, z), self.anchor)]
            text += (f" | since the goto: out {K.dot(d, o):+.2f}, left {K.dot(d, l):+.2f}, "
                     f"up {d[2]:+.2f}")
        if self.base_amps:
            amps = self.arm.amps()
            text += " | load (A) " + " ".join(f"J{j + 1} {amps[j] - self.base_amps[j]:+.2f}"
                                              for j in (1, 2, 4))
        return text

    def zero(self):
        self.base_amps = self.arm.amps()
        self.say("load reading zeroed (J2, J3 and J5's current from here on: a rough contact "
                 "sign, a few tenths of an amp)")

    # ---------------------------------------------------------------- moving
    def send(self, path, label, mm_s, straight=True):
        """Check the path (straight: pointing straight down all along), then stream it with
        arm.follow(). True once there. A snag (spike, stall) holds the arm where it stopped and
        returns False; a fault raises Stop."""
        try:
            P.check_path(path, label, self.held if self.holding else False, straight)
        except K.IKError as e:
            self.say(f"  not moving: {e}")
            return False
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):  # arm.follow()'s own lines go to the log
            result = self.arm.follow(path, label, mm_s)
        if self.log:
            self.log.write(buf.getvalue())
        self.moves += 1
        if result is None:
            self.q = list(path[-1])
            return True
        kind, why = result
        self.out(buf.getvalue().rstrip())
        if kind == "fault":
            raise Stop(why)
        from_arm = P.K.UD.last_target[0]  # arm.hold() sent the pose it stopped at
        self.q = list(from_arm) if from_arm else self.arm.joints()
        self.say(f"  STOPPED: {why}. It holds there: nudge it clear, or q to finish")
        return False

    def nudge(self, d, turn=0.0, label=None):
        """Move the TCP by d (mm, arm frame) and turn the fingers by turn (deg)."""
        if not self.down:
            self.say("  goto a place or a saved pose first (from READY the gripper isn't "
                     "pointing down)")
            return False
        p = [a + b for a, b in zip(P.tcp(self.q), d)]
        length = math.dist(p, P.tcp(self.q))
        if length > C.LINE_MAX_MM + 1e-6:
            self.say(f"  not moving: {length:.0f} mm is more than one move may go "
                     f"({C.LINE_MAX_MM:g}); use goto")
            return False
        far = math.dist(p, self.anchor)
        if far > C.JOG_FENCE_MM:
            self.say(f"  not moving: that's {far:.0f} mm from where the last goto put it (the "
                     f"fence is {C.JOG_FENCE_MM:g} mm): goto somewhere nearer first")
            return False
        try:
            path = P.line(self.q, p, K.finger_yaw(self.q) + turn, step_mm=0.5)
        except K.IKError as e:
            self.say(f"  not moving: {e}")
            return False
        moved = self.send(path, label or "nudge", C.JOG_MM_S)
        if moved and not self.keymode:
            x, y, z, yaw, _ = P.describe(self.q)
            self.say(f"  TCP ({x:.2f}, {y:.2f}, {z:.2f}) mm, fingers {yaw:+.2f} deg")
        return moved

    def move(self, way, mm=None):
        mm = C.STEPS_MM[self.step] if mm is None else mm
        o, l = P.radial(P.tcp(self.q))
        d = {"out": o, "in": [-v for v in o], "left": l, "right": [-v for v in l],
             "up": [0, 0, 1], "down": [0, 0, -1], "x": [1, 0, 0], "y": [0, 1, 0],
             "z": [0, 0, 1]}[way]
        return self.nudge([v * mm for v in d], label=f"{way} {mm:g}")

    def turn(self, deg=None):
        deg = C.TURNS_DEG[self.step] if deg is None else deg
        return self.nudge([0, 0, 0], deg, label=f"turn {deg:+g}")

    def goto(self, name, above=None):
        """To a saved pose (exactly) or a place (clip_settings), from above: straight up to the
        travel height if pointing down, across at that height, then straight down. above: stop
        this many mm over it instead (a place's default: at the travel height)."""
        rec = self.poses.get(name)
        if rec and P.deck_problem(name, rec):
            self.say(f"  not moving: {P.deck_problem(name, rec)}")
            return False
        if rec:
            target, yaw, exact = rec["tcp"], rec["yaw"], rec["q_cmd"]
        elif name in self.places:
            *target, yaw = self.places[name]
            exact = None
            if above is None:
                above = max(0.0, self.travel - target[2])
        else:
            self.say(f"  no saved pose or place called {name!r} (saved: "
                     f"{', '.join(self.poses.names()) or 'none'}; places: "
                     f"{', '.join(self.places)})")
            return False
        above = above or 0.0
        exact = exact if not above else None
        final = [target[0], target[1], target[2] + above]
        travel = max(self.travel, final[2])
        legs = []  # (label, path, straight down all along, mm/s)
        fast, slow = C.MOVE_MM_S, C.APPROACH_MM_S
        try:
            q = self.q
            if self.down:
                p = P.tcp(q)
                if p[2] < travel - 0.01:
                    legs.append(("up to the travel height",
                                 P.line(q, [p[0], p[1], travel], K.finger_yaw(q)), True, fast))
                    q = legs[-1][1][-1]
                if math.dist(P.tcp(q)[:2], final[:2]) > 0.01 \
                        or abs(K.wrap90(K.finger_yaw(q) - yaw)) > 0.01:
                    legs.append(("across", P.line(q, [final[0], final[1], travel], yaw), True,
                                 fast))
                    q = legs[-1][1][-1]
            else:  # from READY: one joint move to above it, as PR #83's runs start
                hover = P.solve(None, [final[0], final[1], travel], yaw)
                legs.append(("READY to above it", K.joint_line(q, hover), False, fast))
                q = hover
            # Down: the last SLOW_LAST_MM at APPROACH_MM_S, as a run comes onto a saved pose.
            if travel - final[2] > C.SLOW_LAST_MM + 0.01:
                legs.append(("down", P.line(q, [final[0], final[1], final[2] + C.SLOW_LAST_MM],
                                            yaw), True, fast))
                q = legs[-1][1][-1]
            if travel - final[2] > 0.01 or exact is not None:  # (a saved pose: onto its angles)
                legs.append(("onto it" if exact else "down", P.line(q, final, yaw, end=exact),
                             True, slow))
        except K.IKError as e:
            self.say(f"  not moving: {e}")
            return False
        for label, path, straight, mm_s in legs:
            if not self.send(path, f"goto {name}: {label}", mm_s, straight=straight):
                return False
            self.down = True
        self.anchor = P.tcp(self.q)
        self.say(f"  at {name}" + (f", {above:g} mm above it" if above else ""))
        return True

    def ready(self):
        """Straight up to the travel height, then back to READY."""
        if self.down:
            p = P.tcp(self.q)
            if p[2] < self.travel and not self.send(
                    P.line(self.q, [p[0], p[1], self.travel], K.finger_yaw(self.q)),
                    "up to the travel height", C.MOVE_MM_S):
                return False
        if not self.send(K.joint_line(self.q, self.arm.ready), "back to READY", C.MOVE_MM_S,
                         straight=False):
            return False
        self.down, self.anchor = False, None
        return True

    # ---------------------------------------------------------------- the gripper
    def gripper(self, mm):
        w = self.arm.gripper_to(mm, self.grip_effort)
        self.holding = w > self.arm.shut_mm + 1.0 and mm < w - 0.3  # stopped on something
        self.say(f"  gripper at {w:.2f} mm" + (" (holding something)" if self.holding else ""))
        return w

    def grip(self):
        w = self.arm.gripper_to(C.GRIP_CLOSE_TO_MM, self.grip_effort)
        self.holding = w > self.arm.shut_mm + 1.0
        self.say(f"  gripped: the fingers stopped at {w:.2f} mm (shut on nothing: "
                 f"{self.arm.shut_mm:.2f}), so {'holding something about ' if self.holding else ''}"
                 + (f"{w - self.arm.shut_mm:.1f} mm thick" if self.holding else "nothing between them"))
        warn = self.grip_check(w, self.arm.shut_mm) if self.grip_check and self.holding else ""
        if warn:
            self.say(f"  CHECK: {warn}. Open, move about 2 mm toward the shaft, and grip again")
        return w

    def ease(self):
        w0 = self.arm.gripper_mm()
        w = self.arm.gripper_to(w0 + C.EASE_MM, self.grip_effort)
        self.holding = False
        self.say(f"  eased from {w0:.2f} to {w:.2f} mm")
        return w

    # ---------------------------------------------------------------- saving and checking
    def read(self):
        """The arm's own reading, averaged: (mean, max - min) per joint."""
        time.sleep(0.3)
        reads = []
        for _ in range(C.READ_SAMPLES):
            reads.append(self.arm.joints())
            time.sleep(C.READ_S / C.READ_SAMPLES)
        mean = [sum(r[j] for r in reads) / len(reads) for j in range(6)]
        return mean, [max(r[j] for r in reads) - min(r[j] for r in reads) for j in range(6)]

    def save(self, name, note=""):
        if not self.down:
            self.say("  not saved: goto a place first (a saved pose points straight down)")
            return False
        if not name.replace("_", "").replace("-", "").isalnum():
            self.say(f"  not saved: {name!r} isn't a name (letters, digits, _ and -)")
            return False
        if not self.holding and name in self.pose_names:
            self.say(f"  NOTE: the gripper isn't closed on anything. A run checks its grip "
                     f"against the reading saved with {self.pose_names[0]}, and is refused "
                     f"unless both {' and '.join(self.pose_names)} were saved holding it: "
                     f"press g on {self.thing} first")
        q_read, spread = self.read()
        rec = P.record(name, self.q, q_read, spread, self.arm.gripper_mm(), self.dry_run, note)
        rec["holding"] = self.holding
        self.poses.save(name, rec)
        off = math.dist(P.tcp(q_read), P.tcp(self.q))
        self.say(f"  saved {name}: TCP ({', '.join(f'{v:.2f}' for v in rec['tcp'])}) mm, fingers "
                 f"{rec['yaw']:+.2f} deg, gripper {rec['gripper_mm']:.2f} mm; sent "
                 f"{K.UD.fmt(rec['q_cmd'])}, read back {K.UD.fmt(rec['q_read'])} "
                 f"({off:.3f} mm from the sent pose at the TCP) -> {self.poses.path}")
        return True

    def check(self, name, times=3, lift=10.0):
        """Go up lift mm and back down onto a saved pose, times times; after each, read where
        the arm is (its own reading, averaged) and say how far that is from where it read when
        the pose was saved, at the TCP. The lift goes no higher than the travel height: above
        it, pointing straight down needs more J5 (the let-go poses are only 5-7 mm under it)."""
        rec = self.poses.get(name)
        if not rec:
            self.say(f"  no saved pose {name!r}")
            return None
        room = self.travel - rec["tcp"][2]
        if lift > room:
            self.say(f"  (up {room:.1f} mm, to the travel height, not {lift:g})")
            lift = max(0.5, room)
        if math.dist(P.tcp(self.q), rec["tcp"]) > 0.01 and not self.goto(name):
            return None
        saved = P.tcp(rec["q_read"])
        offs = []
        for i in range(times):
            try:
                up = P.line(self.q, [*rec["tcp"][:2], rec["tcp"][2] + lift], rec["yaw"])
                down = P.line(up[-1], rec["tcp"], rec["yaw"], end=rec["q_cmd"])
            except K.IKError as e:
                self.say(f"  not moving: {e}")
                return None
            if not (self.send(up, f"check {name}: up", C.APPROACH_MM_S)
                    and self.send(down, f"check {name}: down", C.APPROACH_MM_S)):
                return None
            q_read, _ = self.read()
            offs.append(P.tcp(q_read))
            self.say(f"  check {i + 1}/{times}: {math.dist(offs[-1], saved):.3f} mm from where "
                     f"it read when saved")
        mid = [sum(p[k] for p in offs) / len(offs) for k in range(3)]
        spread = max(math.dist(p, mid) for p in offs)
        self.say(f"  {name}: back within {max(math.dist(p, saved) for p in offs):.3f} mm of the "
                 f"saved reading every time; the {times} readings lie within {spread:.3f} mm of "
                 "their mean (the arm's own encoders: watch the fingers too)")
        return offs

    # ---------------------------------------------------------------- commands
    def command(self, line):
        """Do one typed command. False when it's time to finish."""
        line = line.split("#", 1)[0].strip()
        if not line:
            return True
        self.say(f"> {line}")
        head, _, rest = line.partition(" ")
        if head[:-1].isdigit() and head.endswith("x") and rest:  # Nx COMMAND
            for _ in range(int(head[:-1])):
                if not self.command(rest):
                    return False
            return True
        words = line.split()
        cmd, args = words[0].lower(), words[1:]
        num = (lambda i, d=None: float(args[i]) if len(args) > i else d)  # noqa: E731
        try:
            if cmd in ("out", "in", "left", "right", "up", "down", "x", "y", "z"):
                self.move(cmd, num(0))
            elif cmd == "turn":
                self.turn(num(0))
            elif cmd == "step":
                mm = num(0)
                self.step = min(range(len(C.STEPS_MM)), key=lambda i: abs(C.STEPS_MM[i] - mm))
                self.say(f"  step {C.STEPS_MM[self.step]:g} mm, turn {C.TURNS_DEG[self.step]:g} deg")
            elif cmd in ("gripper", "open"):
                self.gripper(num(0))
            elif cmd == "wider":
                self.gripper(self.arm.gripper_mm() + num(0, C.STEPS_MM[self.step]))
            elif cmd == "narrower":
                self.gripper(self.arm.gripper_mm() - num(0, C.STEPS_MM[self.step]))
            elif cmd == "grip":
                self.grip()
            elif cmd == "ease":
                self.ease()
            elif cmd == "goto":
                self.goto(args[0], num(1))
            elif cmd == "save":
                self.save(args[0], " ".join(args[1:]))
            elif cmd == "check":
                self.check(args[0], int(num(1, 3)))
            elif cmd == "where":
                self.say("  " + self.where())
            elif cmd == "zero":
                self.zero()
            elif cmd == "list":
                for n in self.poses.names():
                    r = self.poses.get(n)
                    self.say(f"  {n}: TCP ({', '.join(f'{v:.2f}' for v in r['tcp'])}), saved "
                             f"{r['saved_utc']}{' (dry run)' if r.get('dry_run') else ''}")
                self.say(f"  places: {', '.join(self.places)}")
            elif cmd == "ready":
                self.ready()
            elif cmd == "sim":
                self.say("  " + (self.hint(self.arm) if self.hint else "(no simulated cell)"))
            elif cmd in ("help", "?"):
                self.say(HELP)
            elif cmd in ("done", "quit", "q", "finish", "done!", "quit!", "q!", "finish!"):
                if self.holding and not cmd.endswith("!"):
                    self.say(f"  still holding {self.thing}: finishing parks the arm with it in the "
                             f"fingers. Put it down first, or type {cmd}! to finish anyway")
                    return True
                return False
            else:
                self.say(f"  don't know {cmd!r} (help lists the commands)")
        except (IndexError, ValueError):
            self.say(f"  {cmd}: missing or wrong number (help lists the commands)")
        return True

    def run_file(self, path):
        with open(path) as f:
            for line in f:
                if not self.command(line):
                    return

    # ---------------------------------------------------------------- the keyboard
    def keys(self):
        """Single key presses from a terminal. Keys pressed while the arm is moving are thrown
        away, so holding a key down can't queue up moves. A closed terminal (an SSH drop) reads
        as "" (no key), and its settings can't be read or set: nothing moves, and Closed is
        raised. Keys are compared with tuples, never strings: "" is in every string."""
        import termios
        import tty
        fd = sys.stdin.fileno()
        saved = termios.tcgetattr(fd)
        self.keymode = True
        self.out(HELP)
        self.say("  " + self.where())

        def ask(prompt):
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)  # a normal line for typing
            try:
                return input(prompt).strip()
            finally:
                tty.setcbreak(fd)

        tty.setcbreak(fd)  # keys arrive one at a time; Ctrl-C still stops
        try:
            while True:
                select.select([sys.stdin], [], [])
                try:
                    k = sys.stdin.read(1)
                except OSError:  # (EIO: how some systems report the hang-up)
                    k = ""
                if not k:  # the end of input, not a key: the terminal has closed
                    raise EOFError
                if k in KEYS:
                    self.say(f"[{k}] {KEYS[k]}")
                    self.move(KEYS[k])
                elif k in ("[", "]"):
                    self.say(f"[{k}] turn")
                    self.turn(C.TURNS_DEG[self.step] * (1 if k == "[" else -1))
                elif k in STEP_KEYS:
                    self.step = STEP_KEYS[k]
                    self.say(f"[{k}] step {C.STEPS_MM[self.step]:g} mm, turn "
                             f"{C.TURNS_DEG[self.step]:g} deg")
                    continue
                elif k in ("o", "c"):
                    mm = max(0.1, C.STEPS_MM[self.step])
                    self.gripper(self.arm.gripper_mm() + (mm if k == "o" else -mm))
                elif k == "g":
                    self.grip()
                elif k == "e":
                    self.ease()
                elif k == "p":
                    name = ask(f"save as (Enter = {self.pose_names[1]}): ") or self.pose_names[1]
                    self.save(name, ask("note (Enter = none): "))
                elif k == "m":
                    name = ask(f"go to (saved: {', '.join(self.poses.names()) or 'none'}; "
                               f"places: {', '.join(self.places)}): ")
                    if name:
                        self.goto(name)
                elif k == "k":
                    name = ask("check which saved pose: ")
                    if name:
                        self.check(name)
                elif k == "z":
                    self.zero()
                elif k == ":":
                    if not self.command(ask(": ")):
                        return
                elif k in ("h", "?"):
                    self.out(HELP)
                elif k == "q":
                    held = (f"STILL HOLDING {self.thing.upper()}: it will be parked in the fingers. "
                            if self.holding else "")
                    if ask(f"{held}finish: up, back to READY and park? y = yes: ").lower().startswith("y"):
                        return
                elif k != " ":
                    continue
                self.say("  " + self.where())
                termios.tcflush(fd, termios.TCIFLUSH)  # drop keys pressed during the move
        except (EOFError, termios.error):  # an empty read, input() at its end, or a setting
            # that can't be set: the terminal has closed. Between moves, so nothing is moving.
            self.say("  THE TERMINAL CLOSED (an SSH drop?): no key, so nothing more moves. The "
                     "arm holds here, motors on: " + self.where())
            raise Closed("the terminal closed while teaching") from None
        finally:
            with contextlib.suppress(termios.error):  # (fails once the terminal has closed)
                termios.tcsetattr(fd, termios.TCSADRAIN, saved)


def stdin_is_terminal():
    return os.isatty(sys.stdin.fileno())
