"""Every way the stop signal has to stop the arm, on the simulated arm, with a stand-in GitHub.

    python3 -m unittest tests/test_stop_signal.py -v      (from the Print Removal folder)

Each case runs the real campaign_watch.py and hb_receiver.py as subprocesses (the transport is a
local command instead of SSH) and the real stop_guard.py around fake_piper.py's simulated arm
in the middle of a slow move, then measures how long the arm took to stop. The motion program
itself (remove_parts.py --dry-run) is tested the same way in test_remove_parts.py.
"""
import json
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(ROOT), "Arm Control"))

from fake_piper import FakePiper  # noqa: E402
from mock_github import MockGitHub  # noqa: E402
from stop_guard import Guard, GuardedPiper, Halt  # noqa: E402

RESULTS = []  # (case, numbers) for the summary at the end


def wait_until(cond, timeout, step=0.05):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if cond():
            return True
        time.sleep(step)
    return False


def read_log(path):
    out = []
    with open(path) as f:
        for line in f:
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


class Rig:
    """Mock GitHub + watcher + receiver + guarded simulated arm moving slowly."""

    def __init__(self, tmp, max_age_s=5.0, poll_s=2.0, slow_poll_s=15.0, start_watcher=True):
        self.tmp = tmp
        self.hb = os.path.join(tmp, "hb.json")
        self.status = os.path.join(tmp, "status.json")
        self.log = os.path.join(tmp, "watch.jsonl")
        self.control = os.path.join(tmp, "control.txt")
        self.srv = MockGitHub(repo="o/r", thread=119, comment=1000).start()
        self.poll_s, self.slow_poll_s = poll_s, slow_poll_s
        self.watcher = None
        if start_watcher:
            self.start_watcher()
        self.arm = FakePiper()
        self.arm.speed = 10
        self.guard = Guard(path=self.hb, max_age_s=max_age_s, log=lambda *_: None)
        self.gp = GuardedPiper(self.arm, self.guard)
        self.guard.attach(self.arm, 10)
        self.samples = []      # (t, q) at 100 Hz
        self._sampling = threading.Event()
        self.halt_seen = None
        self.mover = None

    def start_watcher(self, extra=()):
        env = dict(os.environ, DEFAULT_WORKFLOW_TOKEN="test-token")
        self.watcher = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "campaign_watch.py"), "--repo", "o/r",
             "--thread", "119", "--comment", "1000", "--api", self.srv.url,
             "--transport", f"{shlex.quote(sys.executable)} "
                            f"{shlex.quote(os.path.join(ROOT, 'hb_receiver.py'))} "
                            f"--path {shlex.quote(self.hb)}",
             "--poll-s", str(self.poll_s), "--slow-poll-s", str(self.slow_poll_s),
             "--status", self.status, "--log", self.log, "--control", self.control, *extra],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)

    def wait_ok(self, timeout=10):
        t0 = time.time()
        while time.time() - t0 < timeout:
            ok, _, _ = self.guard.status()
            if ok:
                return True
            time.sleep(0.05)
        return False

    def enable(self):
        for m in range(1, 7):
            self.arm.EnableArm(m)

    def start_move(self, joint=0, to_deg=60.0, deg_s=3.0):
        """Stream a slow move of one joint at 50 Hz through the guarded piper, as
        Up_and_Down.move does, until it halts or arrives."""
        self.enable()
        self.guard.start_watchdog()
        q0 = [v / 1000 for v in vars(self.arm.GetArmJointMsgs().joint_state).values()]

        def run():
            t0 = time.time()
            try:
                while True:
                    t = time.time() - t0
                    q = list(q0)
                    q[joint] = q0[joint] + min(deg_s * t, to_deg - q0[joint])
                    self.gp.MotionCtrl_2(0x01, 0x01, 10, 0x00)
                    self.gp.JointCtrl(*[round(v * 1000) for v in q])
                    time.sleep(0.02)
                    if q[joint] >= to_deg:
                        return
            except Halt:
                self.halt_seen = time.time()

        def sample():
            while not self._sampling.is_set():
                js = self.arm.GetArmJointMsgs().joint_state
                self.samples.append((time.time(), [js.joint_1 / 1000, js.joint_2 / 1000,
                                                   js.joint_3 / 1000, js.joint_4 / 1000,
                                                   js.joint_5 / 1000, js.joint_6 / 1000]))
                time.sleep(0.01)

        threading.Thread(target=sample, daemon=True).start()
        self.mover = threading.Thread(target=run, daemon=True)
        self.mover.start()

    def stopped_at(self, joint=0, after=0.0, still_deg=0.02, still_s=0.3):
        """Time the joint stopped moving (first sample after `after` from which it stays
        within still_deg for still_s), or None."""
        s = [(t, q[joint]) for t, q in self.samples if t >= after]
        for i, (t, v) in enumerate(s):
            later = [w for tt, w in s[i:] if tt <= t + still_s]
            if s[-1][0] >= t + still_s and max(later) - min(later) <= still_deg:
                return t
        return None

    def close(self):
        self._sampling.set()
        self.guard.stop_watchdog()
        if self.watcher and self.watcher.poll() is None:
            try:
                os.killpg(self.watcher.pid, signal.SIGKILL)
            except OSError:
                pass
        self.arm.close()
        self.srv.stop()


class StopSignalTests(unittest.TestCase):
    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory()
        self.rig = None

    def tearDown(self):
        if self.rig:
            self.rig.close()
        self.tmpd.cleanup()

    def assert_held(self, rig, t_stop, case, limit_s, joint=0):
        rig.mover.join(timeout=limit_s + 10)
        self.assertIsNotNone(rig.guard.tripped, f"{case}: the guard never tripped")
        t_trip = rig.guard.tripped["t_wall"]
        time.sleep(2.0)  # it must stay put afterwards, motors on
        t_still = rig.stopped_at(joint, after=t_stop)
        self.assertIsNotNone(t_still, f"{case}: the arm never stopped")
        q_end = rig.samples[-1][1][joint]
        q_trip = [q for t, q in rig.samples if t >= t_trip][0][joint]
        drift = abs(q_end - q_trip)
        self.assertLess(drift, 0.2, f"{case}: moved {drift:.2f} deg after the trip")
        self.assertTrue(rig.arm.enabled, f"{case}: the motors went off (the arm would drop)")
        delay = t_still - t_stop
        self.assertLess(delay, limit_s, f"{case}: took {delay:.2f} s to stop (limit {limit_s})")
        # Nothing moves it any more, and it can't be switched off.
        with self.assertRaises(Halt):
            rig.gp.JointCtrl(0, 0, 0, 0, 0, 0)
        with self.assertRaises(Halt):
            rig.gp.GripperCtrl(50000, 1000, 0x01, 0)
        with self.assertRaises(Halt):
            rig.gp.DisablePiper()
        RESULTS.append((case, {"trigger_to_still_s": round(delay, 3),
                               "trigger_to_trip_s": round(t_trip - t_stop, 3),
                               "drift_after_trip_deg": round(drift, 3),
                               "reason": rig.guard.tripped["reason"]}))
        return delay

    # --------------------------------------------------------- GitHub triggers
    def test_thumbs_down(self):
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok(), "no ok heartbeat")
        rig.start_move()
        time.sleep(1.3)
        t = rig.srv.add_reaction("a-writer")
        self.assert_held(rig, t, "thumbs-down (GitHub -> arm)", limit_s=2.0 + 0.5 + 0.5)
        self.assertIn("thumbs-down", rig.guard.tripped["reason"])

    def test_thumbs_down_already_there(self):
        rig = self.rig = Rig(self.tmpd.name, start_watcher=False)
        rig.srv.add_reaction("someone")
        rig.start_watcher()
        time.sleep(3)
        with self.assertRaises(Halt):
            rig.guard.require_fresh()
        RESULTS.append(("thumbs-down before the start", {"refused_to_start": True}))

    def test_label(self):
        rig = self.rig = Rig(self.tmpd.name, slow_poll_s=15.0)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(0.5)
        t = rig.srv.add_label("campaign-stop")
        self.assert_held(rig, t, "campaign-stop label", limit_s=15.0 + 0.5 + 0.5)

    def test_stop_words(self):
        """Which comments ask to stop or wait (the matching alone, no arm)."""
        from campaign_watch import asks_to_stop
        stops = ["please stop", "WAIT", "hold on a sec", "🛑", "✋", "Stopped?", "it's stopping",
                 "hit the e-stop", "estop", "don't move", "don’t move", "do not move",
                 "hands off", "halt", "pause", "abort", "freeze", "cancel that", "Hang on",
                 "not yet", ":stop_sign:", ":raised_hand:"]
        goes = ["looks good, carry on", "nice", "go on", "ok, go on", "great, keep going",
                "the grip looks centred 👍", "a second shift is fine"]
        for text in stops:
            with self.subTest(text=text):
                self.assertIsNotNone(asks_to_stop(text), f"{text!r} doesn't count as a stop")
        for text in goes:
            with self.subTest(text=text):
                self.assertIsNone(asks_to_stop(text), f"{text!r} counts as a stop")
        RESULTS.append(("comment wording", {"stop": len(stops), "not a stop": len(goes)}))

    def test_stop_comment(self):
        rig = self.rig = Rig(self.tmpd.name, slow_poll_s=15.0)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(0.5)
        _, t = rig.srv.add_comment("a-person", "please stop")
        self.assert_held(rig, t, "comment asking to stop", limit_s=15.0 + 0.5 + 0.5)
        self.assertIn("asks to stop or wait", rig.guard.tripped["reason"])

    def test_ordinary_comment(self):
        """A comment that doesn't ask to stop is only logged and the arm keeps moving; edited
        to ask, it stops the arm."""
        rig = self.rig = Rig(self.tmpd.name, slow_poll_s=2.0)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(0.5)
        cid, _ = rig.srv.add_comment("a-person", "looks good, carry on")
        time.sleep(5)  # at least two reads of the comments
        self.assertIsNone(rig.guard.tripped, "an ordinary comment stopped the arm")
        self.assertTrue(rig.guard.status()[0], "an ordinary comment stopped the watcher")
        logged = [r for r in read_log(rig.log) if r["event"] == "new_comment"]
        self.assertEqual([(r["id"], r["asks_to_stop"]) for r in logged], [(cid, False)])
        self.assertIn("carry on", logged[0]["text"])
        self.assertEqual([c["id"] for c in json.load(open(rig.status))["comments"]], [cid])
        RESULTS.append(("ordinary comment", {"stopped": False, "logged": True}))
        t = rig.srv.edit_comment(cid, "looks good. Wait, the clip moved")
        self.assert_held(rig, t, "ordinary comment edited to ask to wait",
                         limit_s=2.0 + 0.5 + 1.0)
        self.assertIn("asks to stop or wait", rig.guard.tripped["reason"])

    def test_comments_that_stop(self):
        """Each way of asking stops it on its own; sgbaird's reply releases each one."""
        rig = self.rig = Rig(self.tmpd.name, slow_poll_s=1.0)
        self.assertTrue(rig.wait_ok())
        delays = {}
        for i, text in enumerate(["please stop", "WAIT", "hold on a sec", "🛑"]):
            _, t = rig.srv.add_comment(f"person-{i}", text)
            self.assertTrue(wait_until(lambda: not rig.guard.status()[0], 6),
                            f"{text!r} didn't stop it")
            delays[text] = round(time.time() - t, 2)
            self.assertIn(f"comment from person-{i} asks to stop or wait",
                          rig.guard.status()[1])
            rid, _ = rig.srv.add_comment("sgbaird", "ok, go on")
            time.sleep(1.5)  # the watcher reads the reply before the release, as it should
            with open(rig.control, "a") as f:
                f.write(f"release {rid}\n")
            self.assertTrue(rig.wait_ok(timeout=6), f"sgbaird's reply didn't release {text!r}")
        RESULTS.append(("comments asking to stop or wait", {"comment_to_stop_s": delays}))

    def test_bot_comment_ignored(self):
        """The bot's own comments, and comments from before the watcher started, never stop
        it, even when they say stop."""
        rig = self.rig = Rig(self.tmpd.name, slow_poll_s=3.0, start_watcher=False)
        rig.srv.add_comment("a-person", "stop", age_s=120)
        rig.start_watcher()
        self.assertTrue(rig.wait_ok(), "a comment from before the start stopped it")
        rig.srv.add_comment("claude[bot]", "progress update: waiting at the gate. "
                                           "To stop the arm, react 👎 to the motion comment")
        time.sleep(8)
        ok, reason, _ = rig.guard.status()
        self.assertTrue(ok, f"a bot comment stopped it: {reason}")
        RESULTS.append(("bot's own comment, and one from before the start", {"stopped": False}))

    # --------------------------------------------------------- the watcher or its link failing
    def test_watcher_killed(self):
        """SIGKILL the watcher only: its SSH (here, the receiver) loses its stdin and writes a
        stop at once."""
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move()
        time.sleep(1.0)
        t = time.time()
        os.kill(rig.watcher.pid, signal.SIGKILL)
        self.assert_held(rig, t, "watcher crashed (SIGKILL)", limit_s=5.5)

    def test_run_cancelled(self):
        """The runner kills the whole process tree (a cancelled run): same as above, and the
        receiver may die too, so the heartbeat goes stale."""
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move()
        time.sleep(1.0)
        t = time.time()
        os.killpg(rig.watcher.pid, signal.SIGKILL)
        self.assert_held(rig, t, "run cancelled (whole process group killed)", limit_s=5.5)

    def test_connection_hangs(self):
        """A dropped connection that doesn't close (Wi-Fi gone, no FIN): freeze the receiver
        so nothing arrives and nothing says stop. The heartbeat goes stale."""
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(1.0)
        rec = json.load(open(rig.hb))
        t = time.time()
        os.kill(rec["pid"], signal.SIGSTOP)
        try:
            delay = self.assert_held(rig, t, "connection hangs (heartbeat stale)", limit_s=5.0 + 2.5)
            last_ok = rec["recv"]
            RESULTS[-1][1]["last_heartbeat_to_still_s"] = round(delay + t - last_ok, 3)
            self.assertLess(delay + t - last_ok, 5.0 + 0.5)
        finally:
            os.kill(rec["pid"], signal.SIGCONT)

    def test_github_down(self):
        """GitHub answers 500 (or the token expired): the watcher can't see a stop, so it stops."""
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(1.0)
        t = time.time()
        rig.srv.fail = 500
        self.assert_held(rig, t, "GitHub unreachable (HTTP 500)", limit_s=5.0 + 2.5)

    def test_github_hangs(self):
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(1.0)
        t = time.time()
        rig.srv.hang_s = 30
        self.assert_held(rig, t, "GitHub hangs (no answer)", limit_s=5.0 + 2.5)

    def test_token_refused(self):
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(1.0)
        t = time.time()
        rig.srv.fail = 401
        self.assert_held(rig, t, "token refused (HTTP 401)", limit_s=5.0 + 2.5)

    def test_no_watcher_no_start(self):
        rig = self.rig = Rig(self.tmpd.name, start_watcher=False)
        with self.assertRaises(Halt):
            rig.guard.require_fresh()
        RESULTS.append(("no watcher running", {"refused_to_start": True}))

    def test_garbage_heartbeat(self):
        rig = self.rig = Rig(self.tmpd.name, start_watcher=False)
        with open(rig.hb, "w") as f:
            f.write('{"state": "ok", "recv_mono": ')
        ok, reason, _ = rig.guard.status()
        self.assertFalse(ok)
        RESULTS.append(("corrupt heartbeat file", {"ok": ok, "reason": reason}))

    # --------------------------------------------------------- the latch and its release
    def test_latch_and_release(self):
        rig = self.rig = Rig(self.tmpd.name, slow_poll_s=2.0)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(0.5)
        rig.srv.add_comment("a-person", "nice")
        time.sleep(3)
        self.assertIsNone(rig.guard.tripped, "an ordinary comment stopped it")
        cid2, _ = rig.srv.add_comment("a-person", "please stop")
        rig.mover.join(timeout=10)
        self.assertIsNotNone(rig.guard.tripped)
        self.assertFalse(rig.guard.release("try to release while the watcher still says stop"))
        # a comment asking to stop can't be acked away, only released by sgbaird's reply
        with open(rig.control, "a") as f:
            f.write(f"ack {cid2}\n")
        time.sleep(3)
        self.assertFalse(rig.guard.status()[0], "a stop request was acked away")
        self.assertTrue(any(r["event"] == "ack_refused" and r["id"] == cid2
                            for r in read_log(rig.log)))
        cid3, _ = rig.srv.add_comment("not-sterling", "go on")
        with open(rig.control, "a") as f:
            f.write(f"release {cid3}\n")
        time.sleep(3)
        self.assertFalse(rig.guard.status()[0], "released by someone other than sgbaird")
        cid4, _ = rig.srv.add_comment("sgbaird", "ok, go on")
        with open(rig.control, "a") as f:
            f.write(f"release {cid4}\n")
        self.assertTrue(rig.wait_ok(timeout=6), "sgbaird's reply didn't release it")
        self.assertTrue(rig.guard.release("Sterling replied"))
        RESULTS.append(("latch and release", {"ordinary comment stopped it": False,
                                              "stop request acked away": False,
                                              "stop request needs sgbaird": True}))

    def test_check_rate(self):
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(2.0)
        hz = rig.guard.check_rate_hz(1.0)
        self.assertGreaterEqual(hz, 50, f"checks only {hz:.0f} times a second")
        RESULTS.append(("check rate while moving", {"checks_per_s": round(hz)}))

    # --------------------------------------------------------- auto-resume (2026-12-30 15:51 UTC)
    def jog_on(self, rig, auto_resume_s=None):
        """jog.py's halt handling on this rig's guard (no arm moves through it here)."""
        import jog as J
        j = J.Jog(None, rig.guard, {})
        j.statuses = []
        j.status = lambda n, result, extra=None: j.statuses.append(result)
        if auto_resume_s is not None:
            self._old_auto = J.AUTO_RESUME_S
            J.AUTO_RESUME_S = auto_resume_s
            self.addCleanup(setattr, J, "AUTO_RESUME_S", self._old_auto)
        return j

    def run_jog(self, j, seconds):
        t0 = time.time()
        while time.time() - t0 < seconds and j.halted:
            j.maybe_resume()
            time.sleep(0.05)
        return not j.halted

    def test_auto_resume_after_blind(self):
        """GitHub fails for ~8 s, then answers with no stop: the arm halts, then resumes by
        itself (the watcher goes back to ok, jog.py's latch clears)."""
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.start_move(to_deg=80.0)
        time.sleep(1.0)
        t = time.time()
        rig.srv.fail = 500
        self.assert_held(rig, t, "GitHub down 8 s, then back: the halt", limit_s=5.0 + 2.5)
        j = self.jog_on(rig)
        j.set_halted(Halt(rig.guard.tripped["reason"]))
        time.sleep(max(0.0, t + 8.0 - time.time()))
        rig.srv.fail = None
        t_back = time.time()
        self.assertTrue(self.run_jog(j, 60), "jog.py didn't resume by itself: " + repr(j.statuses))
        resumed = time.time() - t_back
        self.assertIsNone(rig.guard.tripped)
        ev = [e["event"] for e in read_log(rig.log)]
        self.assertIn("auto_resume", ev)
        RESULTS.append(("GitHub down 8 s, then back: resumed by itself",
                        {"github_back_to_resumed_s": round(resumed, 2), "jog": j.statuses[-1][:80]}))

    def test_blind_too_long_needs_person(self):
        """GitHub fails for longer than --auto-resume-s: it stays stopped and asks for a person."""
        rig = self.rig = Rig(self.tmpd.name, start_watcher=False)
        rig.start_watcher(extra=("--auto-resume-s", "8"))
        self.assertTrue(rig.wait_ok())
        rig.srv.fail = 500
        self.assertTrue(wait_until(lambda: not rig.guard.status()[0], 10))
        rig.guard.trip(rig.guard.status()[1])
        j = self.jog_on(rig, auto_resume_s=10.0)
        j.set_halted(Halt(rig.guard.tripped["reason"]))
        time.sleep(12)
        rig.srv.fail = None
        self.assertFalse(self.run_jog(j, 15), "resumed after the auto-resume window")
        ev = [e["event"] for e in read_log(rig.log)]
        self.assertIn("needs_person", ev)
        self.assertNotIn("auto_resume", ev)
        self.assertFalse(rig.guard.status()[0])
        self.assertTrue(any("needs a person" in r for r in j.statuses), repr(j.statuses))
        RESULTS.append(("GitHub down longer than the window", {"stays_stopped": True,
                                                               "watcher": "needs_person"}))

    def test_thumbs_down_during_blind(self):
        """A thumbs-down that turns up while GitHub was unreadable replaces the blind stop and
        never clears by itself."""
        rig = self.rig = Rig(self.tmpd.name)
        self.assertTrue(rig.wait_ok())
        rig.srv.fail = 500
        self.assertTrue(wait_until(lambda: not rig.guard.status()[0], 10))
        rig.guard.trip(rig.guard.status()[1])
        j = self.jog_on(rig)
        j.set_halted(Halt(rig.guard.tripped["reason"]))
        rig.srv.add_reaction("sgbaird", "-1")
        time.sleep(3)
        rig.srv.fail = None
        self.assertFalse(self.run_jog(j, 15), "resumed despite a thumbs-down")
        ok, reason, _ = rig.guard.status()
        self.assertFalse(ok)
        self.assertIn("thumbs-down", reason)
        ev = [e["event"] for e in read_log(rig.log)]
        self.assertIn("stop_replaces_blind", ev)
        self.assertNotIn("auto_resume", ev)
        RESULTS.append(("thumbs-down during a GitHub outage", {"stays_stopped": True}))

    def test_person_stop_never_auto(self):
        import jog as J
        for r in ("stop signal: thumbs-down from x on the motion comment",
                  "stop signal: the campaign-stop label is on the thread",
                  "stop signal: comment from x asks to stop or wait ('stop'): 'stop'",
                  "stop signal: watcher reached --max-hours", "not starting: heartbeat 3 s old"):
            self.assertFalse(J.auto_resumable(r), r)
        for r in ("stop signal: [auto] GitHub hasn't answered the reactions read for 5.2 s",
                  "heartbeat 5.1 s old (limit 5 s)",
                  "stop signal: heartbeat connection closed (stdin ended)"):
            self.assertTrue(J.auto_resumable(r), r)


def tearDownModule():
    out = os.environ.get("STOP_TEST_RESULTS")
    if out:
        with open(out, "w") as f:
            json.dump(RESULTS, f, indent=1)
    print("\nstop-signal results:")
    for case, nums in RESULTS:
        print(f"  {case}: {nums}")


if __name__ == "__main__":
    unittest.main()
