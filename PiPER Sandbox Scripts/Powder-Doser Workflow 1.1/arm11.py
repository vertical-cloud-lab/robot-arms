"""Workflow 1.1's arm: workflow 1's Arm (../Powder-Doser Workflow 1/arm.py) with
- smoother, quicker moves (motion.py): several of workflow 1's paths joined into one move, timed
  as fast as the joints' limits allow with bounded jerk, streamed at 200 Hz;
- a gripper that opens while the arm moves and stops waiting as soon as it has stopped;
- the contact steps in impedance control (impedance.py): close on the tube and pull it out of
  the clips, close on it in the box and lift it, push it into the clips.
Everything else is workflow 1's: the rise from the rest and the park (Up_and_Down.py's moves),
the snag checks and their limits (spike, stall, arrival, feedback), the gripper's readings.

follow(path, label, mm_s, contact) keeps workflow 1's signature and result (None, or
("stuck" | "fault", why)), so workflow 1's own code (auger_test.back_up, Arm.park, cycle_test's
loop) runs on 1.1's motion unchanged.
"""
import math
import os
import sys
import time
from collections import deque

HERE = os.path.dirname(os.path.abspath(__file__))
WF1 = os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1")
for p in (HERE, WF1):
    if p not in sys.path:
        sys.path.insert(0, p)

import arm as A  # noqa: E402  (workflow 1)
import kinematics as K  # noqa: E402
import settings as S  # noqa: E402

import gravity as G  # noqa: E402
import impedance as I  # noqa: E402
import motion as M  # noqa: E402
import settings11 as S11  # noqa: E402

UD = A.UD
CHECK_EVERY = 4  # the snag checks run every 4th tick: 50 Hz, as in workflow 1, so its limits hold


class GripperJob:
    """A gripper move that runs alongside the arm's: tick() streams its target (call it every
    tick, any rate), done once the fingers have stopped. Opening ramps at GRIPPER_OPEN_MM_S;
    closing at GRIPPER_CLOSE_FAST_MM_S until CLOSE_SLOW_FROM_MM short of expect_mm (where the
    fingers should meet the tube), then at GRIPPER_CLOSE_MM_S."""

    def __init__(self, arm, reading_mm, effort_nm=None, expect_mm=None, timeout_s=4.0):
        self.arm = arm
        self.target = min(max(reading_mm, 0.0), S.GRIPPER_MAX_READING_MM)
        self.effort = S.GRIP_EFFORT_NM if effort_nm is None else effort_nm
        self.start = arm.gripper_mm()
        self.t0 = time.monotonic()
        self.timeout_s = timeout_s
        self.history = deque(maxlen=400)
        self.result = None
        closing = self.target < self.start
        if closing:
            slow_from = (expect_mm + S11.CLOSE_SLOW_FROM_MM) if expect_mm else self.start
            slow_from = min(max(slow_from, self.target), self.start)
            fast = (self.start - slow_from) / S11.GRIPPER_CLOSE_FAST_MM_S
            self.legs = [(fast, self.start, slow_from),
                         ((slow_from - self.target) / S11.GRIPPER_CLOSE_MM_S, slow_from,
                          self.target)]
        else:
            self.legs = [((self.target - self.start) / S11.GRIPPER_OPEN_MM_S, self.start,
                          self.target)]
        self.ramp_s = sum(leg[0] for leg in self.legs)
        self.last_send = 0.0

    def command(self, t):
        for dur, a, b in self.legs:
            if t <= dur and dur > 0:
                return a + (b - a) * t / dur
            t -= dur
        return self.target

    def tick(self):
        """Stream the target (at most every 20 ms) and say whether the fingers have stopped:
        True once done (self.result is then the reading they stopped at)."""
        if self.result is not None:
            return True
        now = time.monotonic()
        t = now - self.t0
        if now - self.last_send >= 0.02:
            cmd = self.command(t)
            self.arm.piper.GripperCtrl(round(cmd * 1000), round(self.effort * 1000), 0x01, 0)
            self.last_send = now
            w = self.arm.gripper_mm()
            self.history.append((t, w, cmd))
            # still: no more than 0.2 mm of movement since GRIPPER_STILL_S ago. The window reaches
            # back to the last reading before it, so it holds at any loop rate (a fixed count of
            # readings inside the window never filled when the loop ran at ~60 Hz).
            recent = [h for h in self.history if h[0] >= t - S11.GRIPPER_STILL_S]
            older = [h for h in self.history if h[0] < t - S11.GRIPPER_STILL_S]
            if older:
                recent = [older[-1]] + recent
            still = (len(recent) >= 3 and t - recent[0][0] >= S11.GRIPPER_STILL_S
                     and max(r[1] for r in recent) - min(r[1] for r in recent) < 0.2)
            there = abs(w - self.target) < 0.5
            blocked = cmd < w - 2.0 and self.target < self.start  # stopped on something
            if still and (there or blocked or t >= self.ramp_s):
                self.result = w
            elif t > self.ramp_s + self.timeout_s:
                self.result = w
        return self.result is not None

    def wait(self):
        while not self.tick():
            time.sleep(0.005)
        return self.result


class Arm11(A.Arm):
    def __init__(self, piper, impedance_mode=None):
        super().__init__(piper)
        self.impedance_mode = impedance_mode or S11.IMPEDANCE_MODE
        self.gravity = G.Gravity.load()
        self.imp = None
        if self.impedance_mode != "off":
            self.imp = I.Impedance(piper, UD.DH, S.TCP_MM, self.gravity, mode=self.impedance_mode,
                                   units=mit_units(piper))
        self.grip_job = None
        self.timing = []      # per move: (label, planned s, taken s)
        self.contact = []     # per impedance step: its Result and peak spring force

    # ---------------------------------------------------------------- the gripper
    def gripper_to(self, reading_mm, effort_nm=None, timeout_s=4.0):
        """Workflow 1's gripper_to (move there, wait until stopped, return the reading), with 1.1's
        faster ramps and shorter wait."""
        expect = None
        if reading_mm < self.gripper_mm():
            expect = getattr(self, "tube_mm", None) or (S.GRIPPER_CLOSED_READING_MM
                                                        + S.AUGER_TUBE_DIAMETER_MM)
        return GripperJob(self, reading_mm, effort_nm, expect, timeout_s).wait()

    def gripper_start(self, reading_mm, effort_nm=None):
        """Start a gripper move that runs alongside the next arm moves (opening only)."""
        self.grip_job = GripperJob(self, reading_mm, effort_nm)
        return self.grip_job

    def _grip_tick(self):
        if self.grip_job is not None and self.grip_job.tick():
            done, self.grip_job = self.grip_job, None
            return done.result
        return None

    def gripper_finish(self):
        """Wait for a gripper move started with gripper_start, if one is still going."""
        if self.grip_job is not None:
            self.grip_job.wait()
            self.grip_job = None

    # ---------------------------------------------------------------- moving
    def check_points(self, carried=None):
        """A check for motion.blend: a rounded corner must pass workflow 1's checks too."""
        def check(points):
            for q in points[::2] + points[-1:]:
                bad = K.problems(q, carried)
                if bad:
                    return bad[0]
            return None
        return check

    def follow(self, path, label, mm_s=None, contact=False):
        """Workflow 1's follow (same arguments, same result), on 1.1's timing and 200 Hz stream."""
        mm_s = S.MOVE_MM_S if mm_s is None else mm_s
        return self.move([M.Piece(path, mm_s, label)], label, contact=contact)

    def move(self, pieces, label, contact=False, carried=None, open_by=None):
        """Join pieces (motion.Piece) into one move, time it, stream it at 200 Hz with workflow 1's
        snag checks at 50 Hz. open_by: the label (or part of it) of the piece the gripper must
        have finished opening before (the stream holds there until it has, up to 3 s). Returns
        None once there, else ("stuck", why) or ("fault", why), the arm holding where it is."""
        pieces = [p for p in pieces if p.path]
        here = self.joints()
        if max(abs(a - b) for a, b in zip(here, pieces[0].path[0])) > 1.0:
            pieces[0].path = [here] + pieces[0].path  # start from where the arm really is
        else:
            pieces[0].path[0] = here
        prof = M.plan_move(pieces, K.tcp, S.JOINT_DEG_S, S11.JOINT_DEG_S2, S11.TCP_CAP_MM_S,
                           S11.BLEND_MM, self.check_points(carried))
        hold_at = prof.first_tick_at(open_by) if open_by else None
        length = sum(math.dist(prof.tcp(k), prof.tcp(k + 1)) for k in range(0, prof.ticks - 1, 4))
        print(f"{label}: {length:.0f} mm in one move ({' + '.join(p.label for p in pieces)}), "
              f"{prof.duration:.2f} s" + (" (contact expected: no spike check)" if contact else ""),
              flush=True)
        peak, jump = [0.0] * 6, [0.0] * 6
        recent = deque(maxlen=round(S.SPIKE_WINDOW_S / A.PERIOD_S) + S.SPIKE_SAMPLES)
        relaxed = self.warn is not None
        spike_stop = S.SPIKE_STOP_A if relaxed else S.SPIKE_A
        lag_stop = S.LAG_STOP_DEG if relaxed else S.LAG_DEG
        flagged = {}

        def flag(key, value):
            flagged[key] = max(flagged.get(key, value), value)

        t0 = time.monotonic()
        k = 0        # the profile's tick (it stops advancing while waiting for the gripper)
        n = 0        # ticks sent
        held_s = 0.0
        last = t0
        end = prof.ticks - 1
        try:
            while True:
                now = time.monotonic()
                t = now - t0
                if hold_at is not None and k >= hold_at and self.grip_job is not None:
                    held_s += now - last
                    if held_s > 3.0:
                        self.hold()
                        return "stuck", f"{label}: the gripper hadn't opened 3 s after it should have"
                else:
                    k = min(end, int(round((t - held_s) / M.DT)))
                last = now
                target = prof.target(k)
                UD.send(self.piper, target, S.SPEED_PERCENT)
                self._grip_tick()
                n += 1
                time.sleep(max(0.0, t0 + n * M.DT - time.monotonic()))
                if n % CHECK_EVERY:
                    continue
                fault = UD.arm_fault(self.piper)
                if fault:
                    return "fault", fault
                if relaxed:
                    age = time.time() - self.piper.GetArmJointMsgs().time_stamp
                    if age > S.FEEDBACK_WARN_S:
                        flag("feedback", age)
                q = self.joints()
                amps = UD.currents_a(self.piper)
                sent = UD.last_target[0]
                self.trace.append([label, round(t, 3), *q, *sent, *amps])
                recent.append(amps)
                jnow = A.jumps(recent)
                peak = [max(p, abs(a)) for p, a in zip(peak, amps)]
                jump = [max(a, b) for a, b in zip(jump, jnow)]
                spiked = [] if contact else [j for j in range(6) if jnow[j] > spike_stop[j]]
                lag = [abs(a - b) for a, b in zip(q, sent)]
                worst = max(range(6), key=lambda j: lag[j])
                why = None
                if spiked:
                    why = "; ".join(f"spike: J{j + 1}'s current jumped {jnow[j]:.1f} A to "
                                    f"{amps[j]:+.1f} A (spike check {spike_stop[j]:g} A)"
                                    for j in spiked)
                elif lag[worst] > lag_stop:
                    why = f"stall: J{worst + 1} is {lag[worst]:.1f} deg behind its target"
                if why:
                    self.hold()
                    return "stuck", f"{label}: {why}, at {UD.fmt(q)}"
                if relaxed:
                    for j in range(6):
                        if not contact and jnow[j] > S.SPIKE_A[j]:
                            flag(f"spike J{j + 1}", jnow[j])
                    if lag[worst] > S.LAG_DEG:
                        flag(f"stall J{worst + 1}", lag[worst])
                goal = prof.target(end)
                off = max(abs(a - b) for a, b in zip(q, goal))
                late = t - held_s - prof.duration
                if k >= end and off <= 1.0:
                    self.timing.append((label, round(prof.duration, 2), round(t, 2)))
                    return None
                if late > 3.0:
                    if not relaxed:
                        return "stuck", f"{label}: not within 1 deg of the end 3 s after: {UD.fmt(q)}"
                    flag("late", off)
                    if late > S.ARRIVE_STOP_S:
                        if off <= S.ARRIVE_STOP_DEG:
                            return None
                        return "stuck", (f"{label}: not within {S.ARRIVE_STOP_DEG:g} deg of the "
                                         f"end {S.ARRIVE_STOP_S:g} s after: {UD.fmt(q)}")
        finally:
            print(f"  peak current (A, J1-J6) {A.slashed(peak)}; biggest jump {A.slashed(jump)}"
                  + ("" if contact else f", spike check {A.slashed(spike_stop, '{:g}')}"),
                  flush=True)
            self.moves.append({"step": label, "peak": peak, "jump": jump,
                               "spike": None if contact else list(spike_stop)})
            if flagged:
                self.warn(f"{label}: " + "; ".join(A.describe(k_, v) for k_, v in flagged.items()))

    # ---------------------------------------------------------------- contact
    def comply(self, path, label, mm_s, which, auger_axis, until="end", before=None, after=None,
               before_check=None):
        """A contact step under impedance control (impedance.Impedance.run): the spring's target
        moves along path at mm_s, as settings11.SPECS[which] says. before / after: GripperJob
        factories run with the spring holding at the start / end (close on the tube first, let
        go of it after). before_check(reading_mm) -> None, or why not to go on (e.g. the fingers
        closed on something wider than the tube): the step then ends there, cleanly. With
        --impedance off it is workflow 1's way: position mode, no spike check, the gripper moved
        before / after. Returns workflow 1's result: None, or ("stuck" | "fault", why)."""
        self.grip_results = {}
        if self.imp is None:
            if before:
                w = self.grip_results["before"] = before().wait()
                why = before_check(w) if before_check else None
                if why:
                    return "stuck", f"{label}: {why}"
            result = self.follow(path, label, mm_s, contact=True)
            if result is None and after:
                after().wait()
            return result
        spec = S11.SPECS[which]
        jobs = {}

        def run_job(key, factory, check=None):
            if factory is None:
                return None

            def tick():
                if key not in jobs:
                    jobs[key] = factory()
                if not jobs[key].tick():
                    return False
                why = check(jobs[key].result) if check else None
                return why or True  # a string stops the step
            return tick

        res = self.imp.run(path, label, mm_s, spec, auger_axis, until=until,
                           min_mm=S11.PULL_FREE_MM, f_free_n=S11.PULL_FREE_N,
                           seat_tol_mm=S11.SEAT_TOL_MM, block_s=S11.BLOCK_S,
                           speed_percent=S.SPEED_PERCENT,
                           before=run_job("before", before, before_check),
                           after=run_job("after", after))
        self.grip_results = {k: j.result for k, j in jobs.items()}
        f = [r[-7:-4] for r in self.imp.trace if r[0] == label]
        top = max((math.sqrt(sum(v * v for v in x)) for x in f), default=0.0)
        self.contact.append({"step": label, "kind": res.kind, "why": res.why,
                             "peak_spring_n": round(top, 1), **res.info})
        UD.last_target[0] = self.joints()
        if res.ok:
            return None
        return ("fault" if res.kind == "fault" else "stuck"), res.why


def mit_units(piper):
    """The units the MIT commands are sent in: the dry run's simulated arm knows its own; on the
    arm, mit_units.json once all of mit_units.py's stages have passed, measured on the firmware
    the arm reports now. Raises A.ArmError (nothing sent but the version query) otherwise."""
    units = getattr(piper, "true_units", None)
    if units is not None:
        return units
    try:
        units = I.Units.load()
    except RuntimeError as e:
        raise A.ArmError(str(e)) from None
    fw = I.read_firmware(piper)
    problem = I.firmware_problem(fw)
    if problem:
        raise A.ArmError(f"{problem}; use --impedance off")
    if fw != units.firmware:
        raise A.ArmError(f"the arm reports firmware {fw}, but mit_units.json was measured on "
                         f"{units.firmware}: run mit_units.py's stages again")
    print(f"MIT mode: firmware {fw}, {units}", flush=True)
    return units


_wf1_connect = A.connect  # (cycle_test.py points A.connect at connect() below)


def connect(dry_run=False, sim=None, can="can0", impedance_mode=None):
    """Workflow 1's connect, returning an Arm11 (dry run: sim11's simulated arm, which also
    answers MIT-mode commands)."""
    base = _wf1_connect(dry_run, sim, can)
    return Arm11(base.piper, impedance_mode)
