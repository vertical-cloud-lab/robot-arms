#!/usr/bin/env python3
"""Teach mode when its terminal closes mid-teach (an SSH drop), on the simulated arm, deck C.

Each test starts clip_step.py or motor_step.py teach with a pseudo-terminal as its keyboard, the
way arm_power.py run starts a program (hang-ups ignored, output through a pipe), goes over the
wall or the slot, sets the biggest turn step, and closes the terminal. Nothing more may move:
the script says so and exits 1 without a traceback, which leaves the arm holding, motors on,
for --recover (arm_power.py keeps the relay on after a non-zero exit). Before the fix, the
empty read that a closed terminal gives was taken as the ] key: the fingers turned 5 degrees,
then a termios error ended the script. About a minute.

    python tests/test_teach_terminal.py        # or: python -m pytest tests/
"""
import glob
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.dirname(HERE)
FINGERS = r"TCP \([^)]*\) mm, fingers ([+-]\d+\.\d+) deg"


class Terminal:
    """A script's teach mode, deck C, with a pseudo-terminal as its keyboard."""

    def __init__(self, script, d):
        import pty
        self.master, slave = pty.openpty()
        hup = signal.signal(signal.SIGHUP, signal.SIG_IGN)  # as arm_power.py run: inherited
        try:
            self.p = subprocess.Popen(
                [sys.executable, script, "teach", "--dry-run", "--go", "--yes", "--poses",
                 os.path.join(d, "poses.json"), "--results", d],
                cwd=FOLDER, stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                env=dict(os.environ, CLIP_DECK="C", PYTHONUNBUFFERED="1"))
        finally:
            signal.signal(signal.SIGHUP, hup)
        os.close(slave)
        self.text, self.lock = "", threading.Lock()
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        for chunk in iter(lambda: self.p.stdout.read1(4096), b""):
            with self.lock:
                self.text += chunk.decode(errors="replace")

    def output(self):
        with self.lock:
            return self.text

    def wait_for(self, pattern, start=0, timeout_s=120):
        """The first match of pattern in the output after start, once it appears."""
        t_end = time.time() + timeout_s
        while time.time() < t_end:
            m = re.compile(pattern, re.M).search(self.output(), start)
            if m:
                return m
            if self.p.poll() is not None:
                self.reader.join(5)
                break
            time.sleep(0.1)
        raise AssertionError(f"no {pattern!r} in the output:\n{self.output()}")

    def type(self, text):
        os.write(self.master, text.encode())

    def command(self, line, done, start):
        """: then a typed command, as a person would: wait for each prompt."""
        self.type(":")
        start = self.wait_for(r"^: ", start).end()
        self.type(line + "\n")
        m = self.wait_for(done, start)
        return self.wait_for(FINGERS, m.end())

    def close(self):
        """The SSH connection drops: the terminal's other end closes."""
        os.close(self.master)
        try:
            return self.p.wait(timeout=60)
        finally:
            self.reader.join(5)


def close_mid_teach(script, place, at_prompt):
    """Over place at the biggest step (5 degrees a turn), then close the terminal while teach
    mode waits for a key (or, at_prompt, for a typed command after :)."""
    with tempfile.TemporaryDirectory() as d:
        t = Terminal(script, d)
        try:
            start = t.wait_for(r"^Keys \(no Enter").end()
            start = t.wait_for(FINGERS, start).end()
            there = t.command(f"goto {place}", rf"^  at {place}\b", start)
            t.type("5")
            start = t.wait_for(r"^\[5\] step \S+ mm, turn 5 deg", there.end()).end()
            if at_prompt:
                t.type(":")
                start = t.wait_for(r"^: ", start).end()
            rc = t.close()
        finally:
            if t.p.poll() is None:
                t.p.kill()
                t.p.wait()
        out = t.output()
        after = out[start:]
        assert "Traceback" not in out and "termios" not in out, out
        assert rc == 1, f"exit {rc}, not 1 (left holding):\n{out}"  # arm_power.py: relay stays on
        assert "[] turn" not in out and " turn" not in after, after  # no key, no move
        closed = re.search(r"THE TERMINAL CLOSED.*" + FINGERS, after)
        assert closed, after
        assert closed.group(1) == there.group(1), after  # the fingers didn't turn
        assert f"{script} --recover" in after and "relay stays on" in after, after
        assert "back to READY" not in after and "park" not in after.replace("parks", ""), after
        logs = glob.glob(os.path.join(d, "teach-*.log"))
        assert len(logs) == 1, logs
        with open(logs[0]) as f:
            log = f.read()
        assert "THE TERMINAL CLOSED" in log and "nudge" not in log and "turn -5" not in log, log
        return out


def test_clip_step_closed_while_waiting_for_a_key():
    close_mid_teach("clip_step.py", "wall", at_prompt=False)


def test_motor_step_closed_at_a_prompt():
    out = close_mid_teach("motor_step.py", "slot", at_prompt=True)
    assert "IF IT IS HOLDING THE MOTOR" in out, out


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]
    for name, fn in tests:
        fn()
        print(f"ok  {name}", flush=True)
    print(f"{len(tests)} passed")
