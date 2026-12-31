"""The PiPER for remove_parts.py: rise from the rest, stream moves along planned paths, open
and close the gripper, park. Adapted from the Powder-Doser Workflow's arm.py (PR #83,
459196e), which has run on the real arm, with Up_and_Down.py's start and park moves (the
same as teleop's follower.py).

What changed: the settings (pr_settings.py: 10 % speed cap, slower moves, tighter stall
check), every command goes through stop_guard.GuardedPiper (a stop from the thread, or a
heartbeat over 5 s old, halts the arm and holds it where it is, motors on), and a move that
grips or lifts a part is watched against a ceiling on each joint's current instead of the
spike check (lifting is meant to pull).

- start(): only from the rest, motors off. Widen J2/J3's firmware limits to just past the
  rest, enable joints 1-6 (never the gripper with them), level the wrist, rise to READY.
- park(): back to READY, down, land, lower the gripper onto the rest, disable, limits back.
- follow(): streamed at 50 Hz with a smooth start and stop. A SPIKE (a joint's current jumping
  over SPIKE_A within half a second, where nothing should touch), a PEAK (while gripping or
  lifting, a joint LIFT_EXTRA_A over what it drew before the move) or a STALL (a joint over LAG_DEG behind) holds the arm
  where it is and returns ("stuck", why).
"""
import math
import os
import statistics
import sys
import threading
import time
from collections import deque
from types import SimpleNamespace

import pr_kin as K
import pr_settings as S

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "Arm Control"))
import Up_and_Down as UD  # noqa: E402

PERIOD_S = UD.PERIOD_S


class ArmError(Exception):
    """Something stopped the arm; the message says what and where it was left."""


def slashed(values, fmt="{:.1f}"):
    return "/".join(fmt.format(v) for v in values)


def jumps(recent):
    if len(recent) < recent.maxlen:
        return [0.0] * 6
    before, now = list(recent)[:-S.SPIKE_SAMPLES], list(recent)[-S.SPIKE_SAMPLES:]
    return [abs(statistics.median(r[j] for r in now) - statistics.median(r[j] for r in before))
            for j in range(6)]


def along(path, s):
    n = len(path) - 1
    i = min(int(s * n), n - 1)
    f = s * n - i
    return [a + f * (b - a) for a, b in zip(path[i], path[i + 1])]


def peak_accel(path, duration, step=1):
    q = [along(path, 0.5 - 0.5 * math.cos(math.pi * min(k * PERIOD_S / duration, 1.0)))
         for k in range(int(duration / PERIOD_S) + 3)]
    q = [q[0]] * (step - 1) + q + [q[-1]] * (step - 1)
    return max((abs(a - 2 * b + c) / (step * PERIOD_S) ** 2
                for p0, p1, p2 in zip(q, q[step:], q[2 * step:])
                for a, b, c in zip(p0, p1, p2)), default=0.0)


class Arm:
    def __init__(self, piper, guard=None):
        self.piper = piper          # a stop_guard.GuardedPiper on a real run
        self.guard = guard
        self.ua = SimpleNamespace(
            speed=S.SPEED_PERCENT, deg_s=8.0, tol_deg=1.0, lag_deg=4.0,
            max_current_a=[1.5, 3, 4, 1.5, 4.5, 1.5], backoff_deg=3.0, settle_s=3.0,
            contact_a=0.7, rest_current_a=0.7, lower_deg_s=4.0, wrist_pitch_deg=0.0,
            camera_up_j6_deg=0.0, pause_s=0.5)
        self.rest = None
        self.ready = None
        self.widened = False
        self.enabled = False
        self.moves = []
        self.label = "rest"
        self.trace = []             # [t, label, q x6, gripper reading, amps x6], ~25 Hz
        self._t0 = time.time()
        self._rec = threading.Event()

    # ---------------------------------------------------------------- a 25 Hz record
    def record(self, period_s=0.04):
        """Sample joints, gripper and currents into self.trace until stop_record()."""
        self._rec.set()

        def run():
            while self._rec.is_set():
                try:
                    self.trace.append([round(time.time() - self._t0, 3), self.label,
                                       *[round(v, 3) for v in self.joints()],
                                       round(self.gripper_mm(), 2),
                                       *[round(a, 3) for a in self.amps()]])
                except Exception:  # noqa: BLE001 (a missed sample is only a gap)
                    pass
                time.sleep(period_s)
        threading.Thread(target=run, daemon=True).start()

    def stop_record(self):
        self._rec.clear()

    # ---------------------------------------------------------------- reading the arm
    def joints(self):
        return UD.joints_deg(self.piper)

    def off_by(self, q):
        """How far (deg, the worst joint) the arm is from q."""
        return max(abs(a - b) for a, b in zip(self.joints(), q))

    def gripper_mm(self):
        return self.piper.GetArmGripperMsgs().gripper_state.grippers_angle / 1000

    def gripper_effort(self):
        """The gripper's own effort reading, N m: about 0 with nothing between the sleeves."""
        return self.piper.GetArmGripperMsgs().gripper_state.grippers_effort / 1000

    def amps(self):
        return UD.currents_a(self.piper)

    # ---------------------------------------------------------------- rise and park
    def at_rest_problems(self):
        q = self.joints()
        out = []
        if any(self.piper.GetArmEnableStatus()):
            out.append("the motors are on: something else is driving the arm")
        if abs(q[0]) > 10:
            out.append(f"J1 is {q[0]:.1f} deg (must start within 10 of 0)")
        if not (q[1] <= 0.5 and q[2] >= -0.5):
            out.append(f"J2/J3 at {q[1]:.1f}/{q[2]:.1f} deg: not resting on the rest")
        elif q[1] < -UD.MAX_WIDEN_DEG + 0.5 or q[2] > UD.MAX_WIDEN_DEG - 0.5:
            out.append(f"J2/J3 rest at {q[1]:.2f}/{q[2]:.2f}, past what Up_and_Down.py widens")
        if not 10 <= q[4] <= 35:
            out.append(f"J5 at {q[4]:.1f}: not the gripper's usual droop on its rest")
        return out

    def start(self):
        problems = self.at_rest_problems()
        if problems:
            raise ArmError("not starting, nothing sent:\n  " + "\n  ".join(problems))
        q0 = self.joints()
        self.rest = q0
        lift = S.READY_LIFT_DEG
        self.ready = UD.level([q0[0], lift, -lift, S.J4_DEG, q0[4], S.PARK_J6_DEG])
        before = UD.firmware_limits(self.piper, 2), UD.firmware_limits(self.piper, 3)
        if None in before or before[0][0] != 0 or before[1][1] != 0:
            raise ArmError(f"J2/J3 firmware limits read {before}, not the stock 0; nothing sent")
        widen = (min(q0[1] - 0.5, 0.0), max(q0[2] + 0.5, 0.0))
        if not UD.set_rest_limits(self.piper, *widen):
            UD.set_rest_limits(self.piper, 0.0, 0.0)
            raise ArmError("couldn't widen the J2/J3 limits (set back to 0); nothing moved")
        self.widened = True
        UD.LIMITS[1] = (widen[0], UD.LIMITS[1][1])
        UD.LIMITS[2] = (UD.LIMITS[2][0], widen[1])
        t0 = time.time()
        while True:
            UD.send(self.piper, q0, self.ua.speed)
            if UD.enable_joints(self.piper):
                break
            if time.time() - t0 > 5:
                self.disable()
                raise ArmError("motors did not all enable within 5 s; disabled again")
            time.sleep(0.01)
        self.enabled = True
        print(f"enabled in {time.time() - t0:.2f} s; rising to READY", flush=True)
        self.label = "rise to READY"
        self._ud_move(UD.level(q0), "level the wrist")
        self._ud_move(UD.level([q0[0], lift, -lift, *q0[3:]]), "up off the rest")
        self._ud_move(self.ready, "READY")
        self.gripper_on()

    def park(self):
        self.label = "park"
        q = self.joints()
        if max(abs(a - b) for a, b in zip(q, self.ready)) > 1.0:
            why = self.go(self.ready, "back to READY")
            if why:
                raise ArmError(why[1])
        q0 = self.rest
        home = UD.level([q0[0], 0.0, 0.0, S.J4_DEG, q0[4], S.PARK_J6_DEG])
        self._ud_move(home, "down to home")
        land = UD.level([q0[0], min(q0[1] + 0.4, 0.0), max(q0[2] - 0.4, 0.0), *home[3:]])
        why = UD.move(self.piper, self.joints(), land,
                      SimpleNamespace(**{**vars(self.ua), "deg_s": 2.0}), "land on the rest")
        if why:
            print(f"  landing stopped ({why[1]}); lowering the gripper and disabling here",
                  flush=True)
        UD.lower_gripper(self.piper, self.joints(), q0[4], self.ua)
        self.disable()

    def disable(self):
        q = self.joints()
        t0 = time.time()
        while self.piper.DisablePiper() and time.time() - t0 < 5:
            time.sleep(0.01)
        self.enabled = False
        time.sleep(3.0)
        q2 = self.joints()
        print("disabled; settled (deg): " + ", ".join(f"J{i + 1} {b - a:+.2f}"
                                                      for i, (a, b) in enumerate(zip(q, q2))),
              flush=True)
        if self.widened and not any(self.piper.GetArmEnableStatus()):
            ok = UD.set_rest_limits(self.piper, 0.0, 0.0)
            self.widened = not ok
            print("firmware limits back to J2 >= 0, J3 <= 0" if ok else
                  "WARNING: couldn't confirm the J2/J3 firmware limits are back at 0", flush=True)

    def hold(self):
        return UD.hold_here(self.piper, self.ua)

    def _ud_move(self, goal, label):
        why = UD.move(self.piper, self.joints(), goal, self.ua, label)
        if why:
            raise ArmError(f"{label}: {why[1]}")

    # ---------------------------------------------------------------- moving
    def go(self, goal, label):
        return self.follow([self.joints(), list(goal)], label)

    def follow(self, path, label, mm_s=S.MOVE_MM_S, gripping=False, deg_s=S.JOINT_DEG_S,
               extra_a=None):
        """Stream the arm along path (joint angles a few mm apart). Duration from the TCP's
        path at mm_s and the joints' travel at deg_s, whichever is slower. gripping: the
        fingers hold a part that may still be stuck to the plate: each joint's current is
        held under what it drew just before the move plus LIFT_EXTRA_A, instead of the
        spike check. extra_a (one number, A): the same ceiling with this allowance instead of
        LIFT_EXTRA_A, for pushing a part on purpose (jog.py's "push"). Returns None once there, else
        ("stuck", why) or ("fault", why); after a snag the arm holds where it is. A stop from
        the guard raises stop_guard.Halt (the guard has already halted and is holding)."""
        self.label = label
        here = self.joints()
        start_off = max(abs(x - y) for x, y in zip(here, path[0]))
        if start_off > 1.0:  # never jump: every path starts where the arm is
            return "stuck", f"{label}: the path starts {start_off:.1f} deg from where the arm is, at {UD.fmt(here)}"
        length = sum(math.dist(K.tcp(a), K.tcp(b)) for a, b in zip(path, path[1:]))
        travel = max(sum(abs(b[j] - a[j]) for a, b in zip(path, path[1:])) for j in range(6))
        mean_s = max(length / mm_s, travel / deg_s, 0.3)
        duration = math.pi / 2 * mean_s
        accel = peak_accel(path, duration, S.ACCEL_STEP)
        if accel > S.MAX_JOINT_DEG_S2:
            duration *= accel / S.MAX_JOINT_DEG_S2
        print(f"{label}: {length:.0f} mm, {duration:.1f} s"
              + (" (gripping: current ceiling, no spike check)" if gripping else ""), flush=True)
        peak, jump = [0.0] * 6, [0.0] * 6
        recent = deque(maxlen=round(S.SPIKE_WINDOW_S / PERIOD_S) + S.SPIKE_SAMPLES)
        ceiling = None
        if extra_a is not None:
            gripping = True
        over_n = [0] * 6
        need_n = 1
        if gripping:  # what each joint draws holding still here, plus the allowance
            samples = []
            if extra_a is None:
                for _ in range(5):
                    samples.append([abs(x) for x in UD.currents_a(self.piper)])
                    time.sleep(PERIOD_S)
                ceiling = [statistics.mean(c) + extra for c, extra in zip(zip(*samples), S.LIFT_EXTRA_A)]
            else:  # a push (jog.py): the median of 10 samples, and 2 samples over in a row
                for _ in range(10):
                    samples.append([abs(x) for x in UD.currents_a(self.piper)])
                    time.sleep(PERIOD_S)
                allow = list(extra_a) if isinstance(extra_a, (list, tuple)) else [extra_a] * 6
                ceiling = [statistics.median(c) + extra for c, extra in zip(zip(*samples), allow)]
                need_n = 2
            print("  current ceiling (A) " + slashed(ceiling), flush=True)
        t0 = time.time()
        try:
            while True:
                t = time.time() - t0
                s = 0.5 - 0.5 * math.cos(math.pi * min(t / duration, 1.0))
                target = along(path, s)
                UD.send(self.piper, target, S.SPEED_PERCENT)
                time.sleep(PERIOD_S)
                fault = UD.arm_fault(self.piper)
                if fault:
                    return "fault", fault
                q = self.joints()
                amps = UD.currents_a(self.piper)
                sent = UD.last_target[0]
                recent.append(amps)
                now = jumps(recent)
                peak = [max(p, abs(a)) for p, a in zip(peak, amps)]
                jump = [max(a, b) for a, b in zip(jump, now)]
                why = None
                if gripping:
                    over_n = [n + 1 if abs(amps[j]) > ceiling[j] else 0 for j, n in enumerate(over_n)]
                    over = [j for j in range(6) if over_n[j] >= need_n]
                    if over:
                        why = "; ".join(f"peak: J{j + 1} drew {amps[j]:+.1f} A (ceiling "
                                        f"{ceiling[j]:.1f} A)" for j in over)
                else:
                    spiked = [j for j in range(6) if now[j] > S.SPIKE_A[j]]
                    if spiked:
                        why = "; ".join(f"spike: J{j + 1}'s current jumped {now[j]:.1f} A to "
                                        f"{amps[j]:+.1f} A" for j in spiked)
                lag = [abs(a - b) for a, b in zip(q, sent)]
                worst = max(range(6), key=lambda j: lag[j])
                if not why and lag[worst] > S.LAG_DEG:
                    why = f"stall: J{worst + 1} is {lag[worst]:.1f} deg behind its target"
                if why:
                    self.hold()
                    return "stuck", f"{label}: {why}, at {UD.fmt(q)}"
                off = max(abs(a - b) for a, b in zip(q, path[-1]))
                if t >= duration and off <= 1.0:
                    return None
                if t > duration + 3.0:
                    return "stuck", f"{label}: not within 1 deg of the end 3 s after: {UD.fmt(q)}"
        finally:
            print(f"  peak current (A, J1-J6) {slashed(peak)}; biggest jump {slashed(jump)}",
                  flush=True)
            self.moves.append({"step": label, "peak": peak, "jump": jump, "gripping": gripping})

    # ---------------------------------------------------------------- the gripper
    def gripper_on(self):
        hold = min(max(self.gripper_mm(), S.GRIPPER_CLOSED_READING_MM), S.GRIPPER_MAX_READING_MM)
        for _ in range(10):
            self.piper.GripperCtrl(round(hold * 1000), round(1.0 * 1000), 0x01, 0)
            time.sleep(0.05)

    def gripper_to(self, reading_mm, effort_nm, timeout_s=4.0):
        """Move the gripper's target to reading_mm at GRIPPER_MM_S, then wait until it stops
        (at the target, or on what is between the sleeves). Returns the reading."""
        reading_mm = min(max(reading_mm, S.GRIPPER_CLOSED_READING_MM), S.GRIPPER_MAX_READING_MM)
        start = self.gripper_mm()
        ramp_s = abs(reading_mm - start) / S.GRIPPER_MM_S
        t0, history = time.time(), []
        while True:
            t = time.time() - t0
            cmd = start + (reading_mm - start) * min(t / ramp_s, 1.0) if ramp_s else reading_mm
            self.piper.GripperCtrl(round(cmd * 1000), round(effort_nm * 1000), 0x01, 0)
            time.sleep(PERIOD_S)
            history.append((t, self.gripper_mm()))
            recent = [w for tt, w in history if tt >= t - 0.3]
            if t >= ramp_s + 0.3 and max(recent) - min(recent) < 0.2:
                return history[-1][1]
            if t > ramp_s + timeout_s:
                return history[-1][1]
