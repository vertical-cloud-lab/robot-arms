"""The stop signal inside the motion program: halt and hold within half a second of a stop, or
once the heartbeat from the runner is more than 5 s old.

hb_receiver.py (started over SSH by campaign_watch.py on the runner) keeps a small file up to
date: state "ok" each time the watcher has just read GitHub and found no stop, "stop" with the
reason when it found one or the connection closed. Guard reads that file:

- in the motion program's own loops, before every command that could move the arm or the
  gripper (GuardedPiper below wraps the piper object, so every move in Up_and_Down.py and
  arm.py goes through it without changing them), and
- in a watchdog thread, every 20 ms (50 Hz), so it halts even while the program is waiting,
  sleeping, or stuck somewhere.

A stop ("trip") is latched: the guard commands every joint to hold where it measures it is,
with the motors left ON (the arm has no brakes, so switching them off would drop it), leaves
the gripper on its last command (so a part it holds stays held), and from then on refuses
every command that could move the arm, open or close the gripper, or switch the motors off.
Only release() clears it, and only while a fresh "ok" heartbeat is arriving again; the motion
program calls that only when told to after Sterling has replied in the thread.

Heartbeat age is measured with this machine's monotonic clock, as hb_receiver.py records it.
"""
import json
import os
import threading
import time

DEFAULT_PATH = "/dev/shm/print_removal_heartbeat.json"
MAX_AGE_S = 5.0        # older than this: halt
PERIOD_S = 0.02        # the watchdog checks the file this often (50 Hz)
HOLD_FRAMES = 10       # hold command repeated this many times, PERIOD_S apart (a frame can drop)
MDEG = 1000


class Halt(Exception):
    """The stop signal tripped: the arm is holding where it was. Nothing may move it now."""


class Guard:
    def __init__(self, path=DEFAULT_PATH, max_age_s=MAX_AGE_S, period_s=PERIOD_S,
                 clock=time.monotonic, log=print):
        self.path = path
        self.max_age_s = max_age_s
        self.period_s = period_s
        self.clock = clock
        self.log = log
        self.lock = threading.RLock()
        self.tripped = None        # {"reason", "t_wall", "t_mono", "q", "by"} once tripped
        self.raw = None            # the unwrapped piper, for the hold
        self.speed = 10
        self.checks = 0            # file reads so far (watchdog and loops)
        self.check_times = []      # monotonic time of recent checks (for the rate report)
        self._stop = threading.Event()
        self._thread = None
        self.last = None           # last record read
        self.events = []           # (t_wall, text) of trips and releases, for the log

    # ------------------------------------------------------------ reading the heartbeat
    def status(self):
        """(ok, reason, age_s) from the heartbeat file right now."""
        self.checks += 1
        now = self.clock()
        self.check_times.append(now)
        if len(self.check_times) > 500:
            del self.check_times[:250]
        try:
            with open(self.path) as f:
                rec = json.load(f)
        except FileNotFoundError:
            return False, "no heartbeat file (is the watcher running?)", None
        except (OSError, ValueError) as exc:
            return False, f"heartbeat file unreadable ({type(exc).__name__})", None
        self.last = rec
        mono = rec.get("recv_mono")
        age = now - mono if isinstance(mono, (int, float)) else None
        state = rec.get("state")
        if state != "ok":
            return False, f"stop signal: {rec.get('reason') or state}", age
        if age is None:
            return False, "heartbeat has no receive time", None
        if age > self.max_age_s:
            return False, f"heartbeat {age:.1f} s old (limit {self.max_age_s:g} s)", age
        if age < -1.0:  # a record from the future: another boot's clock, or a bad file
            return False, f"heartbeat time is {-age:.1f} s in the future", age
        return True, None, age

    def check_rate_hz(self, window_s=1.0):
        now = self.clock()
        recent = [t for t in self.check_times if now - t <= window_s]
        return len(recent) / window_s

    # ------------------------------------------------------------ tripping
    def attach(self, raw_piper, speed):
        """The unwrapped piper (for the hold) and the speed cap to hold with."""
        self.raw = raw_piper
        self.speed = speed

    def trip(self, reason, by="watchdog"):
        """Latch a stop and hold every joint where it is now, motors on. Idempotent."""
        with self.lock:
            if self.tripped:
                return self.tripped
            t_wall, t_mono = time.time(), self.clock()
            q = None
            if self.raw is not None:
                try:
                    js = self.raw.GetArmJointMsgs().joint_state
                    q = [js.joint_1 / MDEG, js.joint_2 / MDEG, js.joint_3 / MDEG,
                         js.joint_4 / MDEG, js.joint_5 / MDEG, js.joint_6 / MDEG]
                    for _ in range(HOLD_FRAMES):
                        self.raw.MotionCtrl_2(0x01, 0x01, self.speed, 0x00)
                        self.raw.JointCtrl(*[round(v * MDEG) for v in q])
                        time.sleep(self.period_s)
                except Exception as exc:  # noqa: BLE001 - the latch must hold whatever happens
                    self.log(f"STOP: hold command failed ({exc!r}); latched anyway")
            self.tripped = {"reason": reason, "t_wall": t_wall, "t_mono": t_mono, "q": q,
                            "by": by}
            self.events.append((t_wall, f"TRIPPED ({by}): {reason}"))
        self.log(f"STOP ({by}) at {time.strftime('%H:%M:%S', time.gmtime(t_wall))}"
                 f".{int(t_wall % 1 * 1000):03d} UTC: {reason}. Holding at "
                 + ("[" + ", ".join(f"{v:.2f}" for v in q) + "]" if q else "(no reading)")
                 + " with the motors on. Not parking, retreating or resuming until released.")
        return self.tripped

    def check(self, by="loop"):
        """Raise Halt if tripped, or trip (and raise) if the heartbeat says stop or is stale."""
        if self.tripped:
            raise Halt(self.tripped["reason"])
        ok, reason, _ = self.status()
        if not ok:
            self.trip(reason, by=by)
            raise Halt(reason)

    def require_fresh(self, max_age_s=2.0):
        """Before starting: a heartbeat that is ok and under max_age_s old, else Halt."""
        ok, reason, age = self.status()
        if not ok:
            raise Halt(f"not starting: {reason}")
        if age is not None and age > max_age_s:
            raise Halt(f"not starting: heartbeat {age:.1f} s old (want < {max_age_s:g})")
        return age

    def release(self, note):
        """Clear a latched stop, only while the heartbeat is ok again. Returns True if cleared."""
        with self.lock:
            ok, reason, _ = self.status()
            if not ok:
                self.log(f"not released: {reason}")
                return False
            self.events.append((time.time(), f"RELEASED: {note}"))
            self.tripped = None
        self.log(f"released: {note}")
        return True

    # ------------------------------------------------------------ watchdog thread
    def start_watchdog(self):
        if self._thread:
            return
        self._stop.clear()

        def run():
            while not self._stop.is_set():
                if not self.tripped:
                    ok, reason, _ = self.status()
                    if not ok:
                        self.trip(reason, by="watchdog")
                time.sleep(self.period_s)

        self._thread = threading.Thread(target=run, name="stop-guard", daemon=True)
        self._thread.start()

    def stop_watchdog(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None


class GuardedPiper:
    """The piper object with every motion command checked against the guard first.

    JointCtrl, GripperCtrl, EnableArm and the firmware-limit setter raise Halt once the guard
    has tripped (or trips now); DisablePiper is refused too, because a halted arm must keep
    its motors on. Everything else (the readings) passes straight through."""

    def __init__(self, piper, guard):
        self._piper = piper
        self._guard = guard

    def _gate(self, what):
        with self._guard.lock:
            self._guard.check(by=f"loop ({what})")

    def JointCtrl(self, *a, **k):
        with self._guard.lock:
            self._guard.check(by="loop (JointCtrl)")
            return self._piper.JointCtrl(*a, **k)

    def GripperCtrl(self, *a, **k):
        with self._guard.lock:
            self._guard.check(by="loop (GripperCtrl)")
            return self._piper.GripperCtrl(*a, **k)

    def MotionCtrl_2(self, *a, **k):
        with self._guard.lock:
            self._guard.check(by="loop (MotionCtrl_2)")
            return self._piper.MotionCtrl_2(*a, **k)

    def EnableArm(self, *a, **k):
        with self._guard.lock:
            self._guard.check(by="loop (EnableArm)")
            return self._piper.EnableArm(*a, **k)

    def MotorAngleLimitMaxSpdSet(self, *a, **k):
        with self._guard.lock:
            self._guard.check(by="loop (limits)")
            return self._piper.MotorAngleLimitMaxSpdSet(*a, **k)

    def DisablePiper(self, *a, **k):
        with self._guard.lock:
            if self._guard.tripped:
                raise Halt("refusing to switch the motors off while stopped: the arm would drop")
            return self._piper.DisablePiper(*a, **k)

    def __getattr__(self, name):
        return getattr(self._piper, name)
