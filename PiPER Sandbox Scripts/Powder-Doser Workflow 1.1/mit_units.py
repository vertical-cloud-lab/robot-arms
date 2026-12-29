"""Measure what MIT mode's numbers mean on the lab's PiPER, before workflow 1.1's impedance control
uses them (#121). Workflow 1.1 refuses MIT mode until all three stages below have passed.

Why. 1.1 sends JointMitCtrl(motor, pos_ref, vel_ref, kp, kd, t_ref); each driver then applies
tau = kp (pos_ref - q) + kd (vel_ref - qdot) + t_ref. What one unit of each does at the joint
isn't in piper_sdk, and what is written elsewhere depends on the firmware:
  - AgileX (piper_sdk assets/Q&A.MD, section 3): "if you send 1N, the motor executes 4N", and on
    firmware 1.8-2 and earlier J1-J3's effort has to be multiplied by 4. The arm read S-V1.8-1
    (PR #16), so t_ref and the effort gravity.py was fitted in should both be 4x on J1-J3.
  - Reimagine Robotics' piper_control: before S-V1.7-3, J1, J2, J4 and J6 run reversed in MIT
    mode; from S-V1.8-8 the MIT frame changed (12-bit t_ref, no CRC) and MOVE M became 0x06, so
    piper_sdk 0.6.2's C_PiperInterface_V2 frames would be misread.
  - Nobody says what kp and kd are at the joint (1x, 4x, or 16x if positions are geared too).
  - piper_sdk doesn't clamp: t_ref past +-8 wraps round and changes sign (9 becomes -7.1).

Run each stage on mpzy through arm_power.py, with a person at the E-stop and the workspace clear
(see the README, "Before the first powered test"):

  python mit_units.py firmware     the firmware version only. Nothing enabled, nothing moves.
  python mit_units.py rest
      The arm stays on its rest with the motors on. Only J1 and J6 move, by a few degrees:
      1 hold     MOVE M, every joint's spring at where it is, from half to full stiffness.
                 Nothing may move more than 1 deg: pos_ref's zero and sign match the readings.
      2 step     J1, then J6: the spring's target 2 deg along and back. The joint must follow it
                 the right way: pos_ref is in rad, not reversed.
      3 ratio    J1, then J6: t_ref steps against a fixed kp. How far the joint gives per unit of
                 t_ref says kp's unit in t_ref's (friction drops out of the slope). J6 only turns
                 positive, away from its cable stop at -54.8 deg (it parks at -52).
      4 pull     J1: a luggage scale hooked on the wrist, pulled sideways to the three
                 readings it asks for (about 1, 2 and 3 deg if the units are right). Force x
                 radius / deflection = kp's unit in N m/rad, independently of AgileX's note.
      5 dropout  J2 presses down on its rest with a small t_ref (a steady current), then MIT
                 frames stop for 0.3 s and 1 s. Do the drivers keep the last command, go limp, or
                 fault? (On the rest, any of these is safe.)
  python mit_units.py float
      Workflow 1's start (rise to READY), then MIT mode there as 1.1 enters it: stiff with the
      gravity model as t_ref, then softened to the push step's springs. The sag says whether the
      gravity model and the units agree. Any joint 3 deg off ends it stiff, back in MOVE J; parks.

  python mit_units.py --dry-run all   all three on the simulated arm (sim11), into
                                      mit_units.dry-run.json

Each stage adds its results to mit_units.json next to this file (commit it), and exits 0 only with
the arm parked and the motors off, as arm_power.py run expects.
"""
import argparse
import datetime as dt
import json
import math
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WF1 = os.path.join(os.path.dirname(HERE), "Powder-Doser Workflow 1")
for p in (WF1, HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

import numpy as np  # noqa: E402

import settings as S  # noqa: E402  (workflow 1's)
import settings11 as S11  # noqa: E402

S11.apply(S)

import arm as A  # noqa: E402
import gravity as G  # noqa: E402
import impedance as I  # noqa: E402

UD = A.UD
DEG = math.pi / 180.0
RATE_HZ = 200.0

# ---------------------------------------------------------------- the tests' numbers, as SENT
# (wire units). They stay small whatever the units turn out to be: at 16x, KP_HOLD's 5 on J1 is
# 80 N m/rad; at 4x, T_RATIO's 0.45 on J1 is 1.8 N m.
KP_HOLD = [5.0, 5.0, 5.0, 12.0, 12.0, 8.0]   # the wrist's: J4 may carry the camera's 0.2 N m
KD_HOLD = [0.3] * 6
KP_TEST = {0: 10.0, 5: 4.0}                    # J1, J6: the step and ratio springs
T_RATIO = {0: [0.15, 0.25, 0.35, 0.45], 5: [0.10, 0.15, 0.20, 0.25]}
KP_PULL = 20.0                                 # J1's spring for the pull
T_DROPOUT = -0.15                              # J2's t_ref (down onto the rest) while frames stop
STEP_DEG = 2.0
HOLD_PASS_DEG = [1.0] * 3 + [1.5] * 3   # the hold passes with every joint this close
HOLD_STOP_DEG = [2.0] * 3 + [3.0] * 3   # any joint this far from where it was ends the stage
TEST_STOP_DEG = 6.0       # J1/J6 this far from where they started ends it too
FLOAT_STOP_DEG = 3.0
FEEDBACK_STOP_S = 0.1


def now():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def say(*a):
    print(*a, flush=True)


class Stop(Exception):
    pass


def ask_terminal(prompt):
    """The person's answer (arm_power.py run passes stdin through and relays output as it comes)."""
    print(prompt, end="", flush=True)
    line = sys.stdin.readline()
    if not line:
        raise Stop("no answer (stdin closed): run the rest stage from a terminal")
    return line.strip()


def number(text, what):
    try:
        return float(text)
    except ValueError:
        raise Stop(f"{what}: {text!r} isn't a number") from None


# ---------------------------------------------------------------- the MIT stream
class Stream:
    """Sends one MIT command to all six joints at 200 Hz from a thread (MotionCtrl_2 MOVE M, then
    six JointMitCtrl), and watches the arm: feedback gap, arm status, and how far each joint is
    from where it was (self.home) against self.limit_deg. kp, kd, t are as SENT. On a problem it
    stops sending and puts the arm in MOVE J where it is; the caller sees self.fault."""

    def __init__(self, piper, q_home_deg, limit_deg):
        self.piper = piper
        self.home = list(q_home_deg)
        self.limit = list(limit_deg)
        self.cmd = ([v * DEG for v in q_home_deg], [0.0] * 6, [0.0] * 6, [0.0] * 6)
        self.lock = threading.Lock()
        self.paused = False
        self.fault = None
        self.log = []          # (t, q x6, amps x6, mode_feed)
        self.stop_ev = threading.Event()
        self.t0 = time.monotonic()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def set(self, q_ref_deg=None, kp=None, kd=None, t=None):
        with self.lock:
            q, k, d, tt = self.cmd
            self.cmd = ([v * DEG for v in q_ref_deg] if q_ref_deg is not None else q,
                        list(kp) if kp is not None else k, list(kd) if kd is not None else d,
                        list(t) if t is not None else tt)

    def start(self):
        self.thread.start()
        return self

    def _run(self):
        period = 1.0 / RATE_HZ
        nxt = time.monotonic()
        while not self.stop_ev.is_set():
            try:
                js = self.piper.GetArmJointMsgs()
                s = js.joint_state
                q = [s.joint_1 / 1000, s.joint_2 / 1000, s.joint_3 / 1000, s.joint_4 / 1000,
                     s.joint_5 / 1000, s.joint_6 / 1000]
                amps = UD.currents_a(self.piper)
                st = self.piper.GetArmStatus().arm_status
                self.log.append((time.monotonic() - self.t0, q, amps, getattr(st, "mode_feed", None)))
                problem = None
                if time.time() - js.time_stamp > FEEDBACK_STOP_S and not self.paused:
                    problem = f"no joint feedback for {time.time() - js.time_stamp:.2f} s"
                elif st.arm_status != 0:
                    problem = f"arm status {st.arm_status} (err code {st.err_code})"
                else:
                    far = [(j, q[j] - self.home[j]) for j in range(6)
                           if abs(q[j] - self.home[j]) > self.limit[j]]
                    if far:
                        j, d = far[0]
                        problem = f"J{j + 1} moved {d:+.2f} deg (limit {self.limit[j]:g})"
                if problem and not self.fault:
                    self.fault = problem
                    self._to_move_j(q)
                    return
                if not self.paused:
                    with self.lock:
                        q_ref, kp, kd, t = self.cmd
                    self.piper.MotionCtrl_2(*I.MIT_MODE)
                    for j in range(6):
                        self.piper.JointMitCtrl(
                            j + 1, max(-I.POS_RANGE, min(I.POS_RANGE, q_ref[j])), 0.0,
                            max(0.0, min(I.KP_RANGE[1], kp[j])), max(-I.KD_MAX, min(I.KD_MAX, kd[j])),
                            max(-I.T_MAX[j], min(I.T_MAX[j], t[j])))
            except Exception as e:  # noqa: BLE001 (anything: hand the arm back to MOVE J)
                self.fault = self.fault or f"{type(e).__name__}: {e}"
                try:
                    self._to_move_j(UD.joints_deg(self.piper))
                except Exception:  # noqa: BLE001
                    pass
                return
            nxt += period
            time.sleep(max(0.0, nxt - time.monotonic()))

    def _to_move_j(self, q):
        self.piper.MotionCtrl_2(0x01, 0x01, 10, 0x00)
        self.piper.JointCtrl(*[round(v * 1000) for v in UD.clamp(q)])

    def finish(self):
        """Stop the stream and hand the arm to MOVE J where it is."""
        self.stop_ev.set()
        if self.thread.is_alive():
            self.thread.join(1.0)
        q = UD.joints_deg(self.piper)
        for _ in range(10):
            self._to_move_j(q)
            time.sleep(0.02)
        return q

    def q(self):
        return UD.joints_deg(self.piper)

    def wait(self, s):
        """Sleep s seconds, raising Stop if the stream faulted."""
        end = time.monotonic() + s
        while time.monotonic() < end:
            if self.fault:
                raise Stop(self.fault)
            time.sleep(0.01)
        if self.fault:
            raise Stop(self.fault)

    def mean_q(self, s):
        """Mean joint angles over the last s seconds of the log."""
        t_end = self.log[-1][0]
        rows = [r[1] for r in self.log if r[0] >= t_end - s]
        return [sum(r[j] for r in rows) / len(rows) for j in range(6)]

    def mean_amps(self, s):
        t_end = self.log[-1][0]
        rows = [r[2] for r in self.log if r[0] >= t_end - s]
        return [sum(r[j] for r in rows) / len(rows) for j in range(6)]

    def ramp(self, s, **ends):
        """Move the command linearly from where it is to ends over s seconds."""
        with self.lock:
            q0, k0, d0, t0 = self.cmd
        start = {"q_ref_deg": [v / DEG for v in q0], "kp": k0, "kd": d0, "t": t0}
        n = max(1, int(s * 50))
        for i in range(1, n + 1):
            f = i / n
            self.set(**{k: [a + f * (b - a) for a, b in zip(start[k], v)] for k, v in ends.items()})
            self.wait(s / n)


# ---------------------------------------------------------------- results file
def results_path(dry_run):
    return os.path.join(HERE, "mit_units.dry-run.json" if dry_run else "mit_units.json")


def load_results(dry_run):
    p = results_path(dry_run)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return {"what": "mit_units.py's measurements (impedance.Units reads 'units')", "stages": {}}


def save_results(d, dry_run):
    p = results_path(dry_run)
    with open(p, "w") as f:
        json.dump(d, f, indent=1)
    say(f"wrote {os.path.relpath(p, HERE)}")


# ---------------------------------------------------------------- stage: firmware
def stage_firmware(piper, res):
    fw = I.read_firmware(piper)
    problem = I.firmware_problem(fw)
    guess = I.Units.agilex(fw)
    say(f"firmware: {fw}")
    if problem:
        say(f"FAIL: {problem}. 1.1's impedance mode can't be used with this firmware.")
    else:
        say("OK for 1.1's V2 MIT frames (S-V1.7-3 up to, not including, S-V1.8-8).")
        say(f"AgileX's note for this firmware: t_ref and effort x{guess.t[0]:g} on J1-J3, "
            f"x{guess.t[3]:g} on J4-J6.")
    res["firmware"] = fw
    res["stages"]["firmware"] = {"passed": problem is None, "utc": now(), "firmware": fw,
                                 "problem": problem}
    return problem is None


# ---------------------------------------------------------------- stage: rest
def enable_on_rest(arm):
    """Workflow 1's start(), without the rise: widen J2/J3's limits to the rest, enable joints
    1-6 holding where they are (MOVE J). Returns the rest pose."""
    problems = arm.at_rest_problems()
    if problems:
        raise A.ArmError("not starting, nothing sent:\n  " + "\n  ".join(problems))
    q0 = arm.joints()
    arm.rest = q0
    before = UD.firmware_limits(arm.piper, 2), UD.firmware_limits(arm.piper, 3)
    if None in before or before[0][0] != 0 or before[1][1] != 0:
        raise A.ArmError(f"J2/J3 firmware limits read {before}, not the stock 0 deg; nothing sent")
    widen = (min(q0[1] - 0.5, 0.0), max(q0[2] + 0.5, 0.0))
    if not UD.set_rest_limits(arm.piper, *widen):
        UD.set_rest_limits(arm.piper, 0.0, 0.0)
        raise A.ArmError("couldn't widen the J2/J3 limits (set back to 0); nothing moved")
    arm.widened = True
    UD.LIMITS[1] = (widen[0], UD.LIMITS[1][1])
    UD.LIMITS[2] = (UD.LIMITS[2][0], widen[1])
    t0 = time.time()
    while True:
        UD.send(arm.piper, q0, 10)
        if UD.enable_joints(arm.piper):
            break
        if time.time() - t0 > 5:
            arm.disable()
            raise A.ArmError("motors did not all enable within 5 s; disabled again")
        time.sleep(0.01)
    arm.enabled = True
    for _ in range(25):  # hold the rest in MOVE J for half a second
        UD.send(arm.piper, q0, 10)
        time.sleep(0.02)
    say(f"enabled on the rest in {time.time() - t0:.2f} s: {UD.fmt(q0)}")
    return q0


def fit_slope(xs, ys):
    x, y = np.array(xs, float), np.array(ys, float)
    A_ = np.column_stack([x, np.ones_like(x)])
    (m, c), *_ = np.linalg.lstsq(A_, y, rcond=None)
    return float(m), float(c)


def test_hold(st, q0, out):
    say("1 hold: MOVE M, every spring at where its joint is, half stiff, stiffening over 1 s")
    st.set(kp=[0.5 * k for k in KP_HOLD], kd=KD_HOLD)   # (not from 0: a limp wrist can roll)
    st.ramp(1.0, kp=KP_HOLD)
    st.wait(1.0)
    q = st.mean_q(0.3)
    dev = [b - a for a, b in zip(q0, q)]
    modes = sorted({r[3] for r in st.log[-100:] if r[3] is not None})
    ok = all(abs(d) < p for d, p in zip(dev, HOLD_PASS_DEG)) and 0x04 in modes
    say(f"  moved (deg): {UD.fmt(dev)}; mode reported {[hex(m) for m in modes]} "
        f"(MOVE M is 0x4): {'OK' if ok else 'FAIL'}")
    out["hold"] = {"moved_deg": dev, "mode_feed": modes, "passed": ok}
    return ok


def test_step(st, q0, j, out):
    for k_test in (KP_TEST[j], 3 * KP_TEST[j]):  # 3x only if it didn't move: kp's unit is small
        say(f"2 step J{j + 1}: kp {k_test:g} (as sent), the spring's target {STEP_DEG:+g} deg over "
            "1 s, held 1 s, then back")
        kp = list(KP_HOLD)
        kp[j] = k_test
        st.ramp(0.5, kp=kp)
        target = list(q0)
        target[j] += STEP_DEG
        st.ramp(1.0, q_ref_deg=target)
        st.wait(1.0)
        moved = st.mean_q(0.3)[j] - q0[j]
        st.ramp(1.0, q_ref_deg=q0)
        st.wait(0.7)
        back = st.mean_q(0.3)[j] - q0[j]
        if abs(moved) >= 0.2:
            break
        say(f"  J{j + 1} moved only {moved:+.2f} deg: friction holds it at this kp")
    ok = 0.2 <= moved <= STEP_DEG + 1.0
    say(f"  J{j + 1} followed {moved:+.2f} of {STEP_DEG:+g} deg and came back to {back:+.2f}: "
        + ("OK (pos_ref is rad, same zero and sign)" if ok else
           "FAIL (didn't follow, or went the wrong way)"))
    out[f"step_J{j + 1}"] = {"kp_sent": k_test, "moved_deg": moved, "back_deg": back,
                             "passed": ok}
    return ok


def test_ratio(st, q0, j, out):
    """t_ref steps against kp: dq/dt_ref = c_t / (c_kp kp), so c_kp / c_t = 1 / (kp slope)."""
    # J6 only turns positive: it parks at -52 deg, 3 deg from its cable stop (-54.8, where the
    # roll jammed in #54). One direction is enough for the slope; J1 does both as a check.
    signs = (1, -1) if j == 0 else (1,)
    say(f"3 ratio J{j + 1}: kp {KP_TEST[j]:g} (as sent); t_ref stepped "
        + ", ".join(f"{v:g}" for v in T_RATIO[j])
        + (" each way" if len(signs) == 2 else ", positive only (away from J6's cable stop)"))
    kp = list(KP_HOLD)
    kp[j] = KP_TEST[j]
    st.ramp(0.5, kp=kp)
    st.wait(0.5)
    t = [0.0] * 6
    rows = []
    ratios = []
    for sign in signs:
        xs, ys = [0.0], [0.0]
        base = st.mean_q(0.3)[j]
        for T in T_RATIO[j]:
            t[j] = sign * T
            st.ramp(0.3, t=t)
            st.wait(1.0)
            d = st.mean_q(0.4)[j] - base
            amps = st.mean_amps(0.4)[j]
            rows.append({"t_ref": sign * T, "shift_deg": d, "amps": amps})
            say(f"  t_ref {sign * T:+.2f}: J{j + 1} gave {d:+.3f} deg ({amps:+.2f} A)")
            xs.append(sign * T)
            ys.append(d * DEG)
            if abs(d) > 4.0:
                say("  (4 deg: no further)")
                break
        t[j] = 0.0
        st.ramp(0.3, t=t)
        st.wait(0.7)
        moved = [i for i in range(1, len(xs)) if abs(ys[i] - ys[i - 1]) > 0.05 * DEG]
        if len(moved) >= 2:
            m, _ = fit_slope([xs[i] for i in moved], [ys[i] for i in moved])
            if m * sign * sign > 0:
                ratios.append(1.0 / (KP_TEST[j] * m))
    ok = len(ratios) == len(signs) and min(ratios) > 0 and max(ratios) / min(ratios) < 1.5
    r = sum(ratios) / len(ratios) if ratios else None
    say(f"  kp's unit / t_ref's unit on J{j + 1}: "
        + (f"{r:.2f} (each way: " + ", ".join(f"{v:.2f}" for v in ratios) + ")" if r else "n/a")
        + (": OK" if ok else ": FAIL (the joint didn't give smoothly both ways)"))
    out[f"ratio_J{j + 1}"] = {"kp_sent": KP_TEST[j], "rows": rows, "ratio_each_way": ratios,
                              "kp_per_t": r, "passed": ok}
    return ok, r


def test_pull(st, q0, out, ask, kp_unit_expected):
    say("4 pull J1: hook a luggage scale on the wrist and pull sideways, square to the arm, "
        "slowly")
    kp = list(KP_HOLD)
    kp[0] = KP_PULL
    st.ramp(0.5, kp=kp)
    r_mm = number(ask("  radius: J1's axis (the centre of the base) to the hook, mm? "), "radius")
    k_expect = kp_unit_expected * KP_PULL                     # N m/rad, if the units are right
    pts = []
    base = st.mean_q(0.3)[0]
    for deg in (1.0, 2.0, 3.0):
        kg = k_expect * deg * DEG / (9.81 * r_mm / 1000.0)
        ask(f"  pull until the scale reads {kg:.2f} kg, hold it steady, press Enter ")
        d = abs(st.mean_q(0.3)[0] - base)
        got = number(ask(f"  J1 gave {d:.2f} deg (expected about {deg:g}). What did the scale "
                         "read (kg)? "), "scale reading")
        pts.append((d * DEG, got * 9.81 * r_mm / 1000.0))
    ask("  ease off slowly and let go, then press Enter ")
    # the slope, not force/deflection at one point: J1's friction drops out
    m, _ = fit_slope([p[0] for p in pts], [p[1] for p in pts])   # N m per rad
    c_kp = m / KP_PULL
    say(f"  J1's stiffness {m:.1f} N m/rad at kp {KP_PULL:g}: kp's unit {c_kp:.2f} N m/rad "
        f"(expected {kp_unit_expected:.2f})")
    out["pull_J1"] = {"radius_mm": r_mm, "kp_sent": KP_PULL, "points_rad_nm": pts,
                      "stiffness_nm_rad": m, "kp_unit": c_kp, "passed": c_kp > 0}
    return c_kp


def test_dropout(st, q0, out):
    say(f"5 dropout: J2 presses on its rest (t_ref {T_DROPOUT:g}), then no MIT frames for "
        "0.3 s and 1 s")
    kp = list(KP_HOLD)
    t = [0.0] * 6
    t[1] = T_DROPOUT
    st.ramp(0.3, kp=kp, t=t)
    st.wait(1.0)
    J = 1
    before_a = st.mean_amps(0.4)[J]
    before_q = st.mean_q(0.4)[J]
    found = []
    for gap in (0.3, 1.0):
        en0 = all(st.piper.GetArmEnableStatus())
        st.paused = True
        time.sleep(gap)
        a = st.mean_amps(gap / 2)[J]
        q = st.mean_q(gap / 2)[J]
        modes = sorted({r[3] for r in st.log[-int(gap * RATE_HZ):] if r[3] is not None})
        en = all(st.piper.GetArmEnableStatus())
        st.paused = False
        st.wait(1.0)
        if not en and en0:
            what = "faulted: the motors disabled themselves"
        elif abs(before_a) > 0.05 and abs(a) < 0.2 * abs(before_a):
            what = "went limp (the current fell to nothing)"
        elif abs(a) >= 0.5 * abs(before_a) and abs(q - before_q) < 0.5:
            what = "kept the last command"
        else:
            what = "unclear"
        say(f"  {gap:g} s without frames: J2 {before_a:+.2f} -> {a:+.2f} A, moved "
            f"{q - before_q:+.2f} deg, mode {[hex(m) for m in modes]}: {what}")
        found.append({"gap_s": gap, "amps_before": before_a, "amps_during": a,
                      "moved_deg": q - before_q, "mode_feed": modes, "enabled": en, "what": what})
        if not en:
            break
    t[1] = 0.0
    st.ramp(0.3, t=t)
    out["dropout_J2"] = {"gaps": found, "passed": True}
    return found


def stage_rest(arm, res, pull, ask):
    fw = res.get("firmware")
    if not res["stages"].get("firmware", {}).get("passed"):
        say("run the firmware stage first (it must pass)")
        return False
    if fw != I.read_firmware(arm.piper):
        say("the arm's firmware isn't what the firmware stage read: run it again")
        return False
    guess = I.Units.agilex(fw)
    out = {"utc": now()}
    q0 = enable_on_rest(arm)
    limit = list(HOLD_STOP_DEG)
    st = Stream(arm.piper, q0, limit).start()
    ok = True
    ratio = {}
    c_kp_pull = None
    try:
        ok &= test_hold(st, q0, out)
        if ok:
            st.limit[0] = st.limit[5] = TEST_STOP_DEG
            for j in (0, 5):
                ok &= test_step(st, q0, j, out)
        if ok:
            for j in (0, 5):
                good, r = test_ratio(st, q0, j, out)
                ok &= good
                ratio[j] = r
        if ok and pull:
            st.limit[0] = 12.0
            c_kp_pull = test_pull(st, q0, out, ask, guess.t[0] * ratio[0])
            st.limit[0] = TEST_STOP_DEG
        if ok:
            test_dropout(st, q0, out)
    except Stop as e:
        ok = False
        out["stopped"] = str(e)
        say(f"STOPPED: {e}")
    finally:
        q = st.finish()
        say(f"back in MOVE J at {UD.fmt(q)}")
        time.sleep(0.5)
        arm.disable()
    units = None
    if ok:
        # t and effort: AgileX's note for this firmware. kp: t's unit times the measured ratio,
        # per group (J1 for J1-J3, J6 for J4-J6). kd: assumed to scale like kp.
        kp_unit = [guess.t[0] * ratio[0]] * 3 + [guess.t[3] * ratio[5]] * 3
        units = {"t": guess.t, "kp": kp_unit, "kd": kp_unit, "effort": guess.effort}
        say("units at the joint (per unit sent): t " + "/".join(f"{v:g}" for v in guess.t)
            + ", kp and kd " + "/".join(f"{v:.2f}" for v in kp_unit))
        if c_kp_pull is None:
            say("  no pull: kp's unit rests on AgileX's note alone; the stage doesn't pass")
            ok = False
        else:
            agree = 0.6 < c_kp_pull / kp_unit[0] < 1.6
            out["pull_agrees"] = agree
            say(f"  the pull says J1's kp unit is {c_kp_pull:.2f}: "
                + ("agrees" if agree else "DISAGREES: don't use these units; ask on #121"))
            ok &= agree
        res["units"] = units
    out["passed"] = bool(ok)
    res["stages"]["rest"] = out
    res["stages"].pop("float", None)  # a new rest result needs a new float test
    say("rest stage: " + ("PASSED" if ok else "FAILED"))
    return ok


# ---------------------------------------------------------------- stage: float
def stage_float(arm, res):
    try:
        units = I.Units.load(results_path(arm.dry_run), need=("firmware", "rest"))
    except RuntimeError as e:
        say(str(e))
        return False
    if units.firmware != I.read_firmware(arm.piper):
        say("the arm's firmware isn't what the earlier stages read: run them again")
        return False
    out = {"utc": now()}
    gravity = G.Gravity.load()
    arm.start()
    q0 = arm.joints()
    g = [a * e for a, e in zip(gravity.torque(q0), units.effort)]   # joint N m
    J, tcp, _ = I.jacobian(q0, UD.DH, S.TCP_MM)
    Rt = I.task_frame((tcp[0], tcp[1]))
    kd_max = [I.KD_MAX * u for u in units.kd]
    kp_soft, kd_soft = I.joint_gains(J, S11.SPECS["push"], Rt, kd_max=kd_max)
    kd_entry = [min(m, 2 * I.ZETA * math.sqrt(k * i)) for k, i, m in zip(I.KP_ENTRY, I.INERTIA,
                                                                          kd_max)]
    t_max = [m * u for m, u in zip(I.T_MAX, units.t)]

    def wire(kp, kd, tau):
        """Joint units -> as sent, with 1.1's split of the torque past T_MAX into the spring."""
        pos, t = I.split_torque(tau, kp, [v * DEG for v in q0], t_max)
        return ([p / DEG for p in pos], [k / u for k, u in zip(kp, units.kp)],
                [d / u for d, u in zip(kd, units.kd)], [x / u for x, u in zip(t, units.t)])

    say(f"float at READY {UD.fmt(q0)}: gravity (joint N m) " + "/".join(f"{v:+.2f}" for v in g))
    st = Stream(arm.piper, q0, [FLOAT_STOP_DEG] * 6)
    q_ref, kp_w, kd_w, t_w = wire(I.KP_ENTRY, kd_entry, g)
    st.cmd = ([v * DEG for v in q_ref], kp_w, kd_w, t_w)
    ok = True
    try:
        st.start()
        st.wait(0.5)
        sag = [a - b for a, b in zip(q0, st.mean_q(0.25))]
        err = [k * s * DEG for k, s in zip(I.KP_ENTRY, sag)]
        say("  entry, stiff: sag (deg) " + "/".join(f"{v:+.2f}" for v in sag)
            + "; the gravity model is off by (joint N m) " + "/".join(f"{v:+.2f}" for v in err))
        out["entry"] = {"sag_deg": sag, "model_error_nm": err}
        big = [j for j in range(3) if abs(err[j]) > 0.35 * max(1.0, abs(g[j]))]
        if big:
            ok = False
            say("  FAIL: the model is off by more than 35% on J" + ", J".join(
                str(j + 1) for j in big) + "; not softening")
        else:
            bias = err
            q_ref, kp_w, kd_w, t_w = wire(kp_soft, kd_soft, [a + b for a, b in zip(g, bias)])
            st.ramp(1.0, q_ref_deg=q_ref, kp=kp_w, kd=kd_w, t=t_w)
            st.wait(2.0)
            sag2 = [a - b for a, b in zip(q0, st.mean_q(0.5))]
            ok = max(abs(v) for v in sag2[:3]) < 1.0 and max(abs(v) for v in sag2[3:]) < 2.0
            say("  softened to the push step's springs (kp " + "/".join(f"{k:.0f}" for k in kp_soft)
                + " N m/rad): sag (deg) " + "/".join(f"{v:+.2f}" for v in sag2)
                + (": OK" if ok else ": FAIL"))
            out["soft"] = {"kp_joint": kp_soft, "sag_deg": sag2}
            q_ref, kp_w, kd_w, t_w = wire(I.KP_ENTRY, kd_entry, [a + b for a, b in zip(g, bias)])
            st.ramp(0.3, q_ref_deg=q_ref, kp=kp_w, kd=kd_w, t=t_w)
    except Stop as e:
        ok = False
        out["stopped"] = str(e)
        say(f"STOPPED: {e}")
    finally:
        q = st.finish()
        say(f"back in MOVE J at {UD.fmt(q)}")
        time.sleep(0.5)
        try:
            arm.park()
        except A.ArmError as e:
            say(f"PARK FAILED: {e}. The arm is holding itself up: park it by hand-guided "
                "means before arm_power.py off")
            raise
    out["passed"] = bool(ok)
    res["stages"]["float"] = out
    say("float stage: " + ("PASSED" if ok else "FAILED"))
    return ok


# ---------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=("firmware", "rest", "float", "all"))
    ap.add_argument("--no-pull", action="store_true",
                    help="rest: skip the luggage-scale pull (the stage then can't pass)")
    ap.add_argument("--dry-run", action="store_true", help="the simulated arm (sim11)")
    ap.add_argument("--can", default="can0")
    args = ap.parse_args(argv)
    if args.stage == "all" and not args.dry_run:
        ap.error("'all' is for --dry-run: on the arm, run each stage on its own")
    ask = ask_terminal
    sim = None
    if args.dry_run:
        import sim11
        sim = sim11.SimCell11("1", auger="holder")
        ask = dry_run_person(sim)
    res = load_results(args.dry_run)
    arm = A.connect(args.dry_run, sim, args.can)
    arm.dry_run = args.dry_run
    ok = True
    try:
        if args.stage in ("firmware", "all"):
            ok &= stage_firmware(arm.piper, res)
            save_results(res, args.dry_run)
        if ok and args.stage in ("rest", "all"):
            ok &= stage_rest(arm, res, not args.no_pull, ask)
            save_results(res, args.dry_run)
        if ok and args.stage in ("float", "all"):
            ok &= stage_float(arm, res)
    finally:
        save_results(res, args.dry_run)
    parked = not any(arm.piper.GetArmEnableStatus())
    if not parked:
        say("the motors are still on: park the arm before switching it off")
    return 0 if ok and parked else 1


def dry_run_person(sim):
    """--dry-run's person with the luggage scale: pulls J1 with the scale's force at 250 mm."""
    state = {"kg": 0.0}

    def ask(prompt):
        say(prompt.strip())
        if "radius" in prompt:
            return "250"
        if "until the scale reads" in prompt:
            state["kg"] = float(prompt.split("reads ")[1].split(" kg")[0]) * 0.97
            sim.piper.ext_tau[0] = state["kg"] * 9.81 * 0.250
            time.sleep(1.5)
            return ""
        if "What did the scale read" in prompt:
            return f"{state['kg']:.2f}"
        if "let go" in prompt:
            sim.piper.ext_tau[0] = 0.0
            time.sleep(0.5)
        return ""
    return ask


if __name__ == "__main__":
    sys.exit(main())
