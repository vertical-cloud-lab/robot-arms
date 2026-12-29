"""Tests for wifi_watchdog.py: python3 -m pytest pi/wifi-watchdog -q (needs nothing but Linux)."""
import fcntl
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wifi_watchdog as ww  # noqa: E402

UUID = "15ae21d1-aedc-3937-969f-16b9a5ecd52d"
BOOT_DEFAULT = "17: no    pd | -- // GPIO17 = none"
RELAY_ON = "17: op dh pd | hi // GPIO17 = output"
RELAY_OFF = "17: op dl pd | lo // GPIO17 = output"


class Net:
    """A fake `run`: the gateway answers or not, and every command is recorded."""

    def __init__(self, up=True, pinctrl=BOOT_DEFAULT):
        self.up, self.pinctrl, self.calls = up, pinctrl, []

    def __call__(self, cmd, timeout=30):
        self.calls.append(cmd)
        if cmd[:3] == ["ip", "-4", "route"]:
            return 0, "default via 10.60.0.1 dev wlan0 proto dhcp src 10.60.56.59 metric 600"
        if cmd[0] in ("ping", "arping"):
            return (0, "") if self.up else (1, "")
        if cmd[:3] == ["nmcli", "-g", "GENERAL.CON-UUID"]:
            return 0, UUID if self.up else ""
        if cmd[:3] == ["nmcli", "-g", "WIFI"]:
            return 0, "enabled"
        if cmd[:2] == ["nmcli", "-t"] and "connection" in cmd:
            return 0, f"{UUID}:802-11-wireless:yes:0:1798565560\nlo-uuid:loopback:no:0:0"
        if cmd[0] == "pinctrl":
            return 0, self.pinctrl
        return 0, ""

    def ran(self, *prefix):
        return [c for c in self.calls if c[:len(prefix)] == list(prefix)]


@pytest.fixture
def env(tmp_path, monkeypatch):
    net = Net()
    monkeypatch.setattr(ww, "run", net)
    monkeypatch.setattr(ww, "boot_id", lambda: "boot-1")
    monkeypatch.setattr(ww.time, "sleep", lambda s: None)
    monkeypatch.setattr(ww, "arm_power_pids", lambda: [])
    monkeypatch.setattr(ww, "can_is_up", lambda iface: (False, f"{iface} absent"))
    conf = tmp_path / "default"
    conf.write_text("REBOOT_AFTER_S=3600\nARM_GUARD=1\n")
    base = ["--dry-run", "--config", str(conf), "--state", str(tmp_path / "state.json"),
            "--reboots", str(tmp_path / "reboots")]

    def step(now, *extra):
        ww.main(base + ["--now", str(now)] + list(extra))
        return net

    step.net, step.tmp, step.conf = net, tmp_path, conf
    return step


def last_result(capsys):
    return [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("-> ")][-1][3:]


def test_pinctrl_parsing():
    assert ww.relay_off(17, BOOT_DEFAULT)[0]
    assert ww.relay_off(17, RELAY_OFF)[0]
    assert not ww.relay_off(17, RELAY_ON)[0]
    assert not ww.relay_off(17, "17: ip pu | hi // GPIO17 = input")[0]
    assert not ww.relay_off(17, "garbage")[0]
    assert not ww.relay_off(17, "")[0]


def test_gateways(monkeypatch):
    monkeypatch.setattr(ww, "run", lambda cmd, timeout=30: (0, (
        "default via 10.60.0.1 dev wlan0 proto dhcp metric 600\n"
        "default dev tun0 scope link\n"
        "default via 192.168.1.1 dev eth0 metric 100")))
    assert ww.default_gateways() == [("10.60.0.1", "wlan0"), ("192.168.1.1", "eth0")]


def test_outage_ladder(env, capsys):
    env(300)  # gateway answers: the clock starts here
    assert last_result(capsys) == "ok"
    env.net.up = False
    env(600, "--gateway-down")
    out = capsys.readouterr().out
    assert "stopped answering" in out and "-> waiting" in out
    env(899, "--gateway-down")  # 9 min 59 s: still waiting, and says nothing new
    out = capsys.readouterr().out
    assert "stopped answering" not in out and "-> waiting" in out
    env(901, "--gateway-down")  # 10 min: nmcli first, then a NetworkManager restart
    out = capsys.readouterr().out
    assert f"would run: nmcli --wait 60 connection up {UUID}" in out
    assert "would run: systemctl restart NetworkManager" in out
    assert out.index("connection up") < out.index("restart NetworkManager")
    assert "-> reconnect failed" in out
    env(1200, "--gateway-down")  # only every 10 min
    assert last_result(capsys) == "waiting"
    env(1501, "--gateway-down")
    assert last_result(capsys) == "reconnect failed"
    env(3899, "--gateway-down")
    assert last_result(capsys) != "reboot"
    env(3901, "--gateway-down")  # an hour: reboot, guard clear
    out = capsys.readouterr().out
    assert "would run: systemctl reboot" in out and "-> reboot" in out
    assert (env.tmp / "reboots").read_text().strip() == "1"
    env(300 + 7199, "--gateway-down")  # the next reboot waits 2 h, not 1
    assert last_result(capsys) != "reboot"
    env(300 + 7201, "--gateway-down")
    assert last_result(capsys) == "reboot"
    assert (env.tmp / "reboots").read_text().strip() == "2"
    env.net.up = True
    env(300 + 7300)
    out = capsys.readouterr().out
    assert "answers again" in out and "back after 2 watchdog reboot(s)" in out
    assert (env.tmp / "reboots").read_text().strip() == "0"


def test_backoff_caps_at_8x():
    cfg = {"REBOOT_AFTER_S": 3600}
    assert [ww.reboot_wait(cfg, n) for n in range(6)] == [3600, 7200, 14400, 28800, 28800, 28800]
    assert ww.reboot_wait({"REBOOT_AFTER_S": 0}, 0) == 0


@pytest.mark.parametrize("pin", [RELAY_ON, "17: ip pu | hi // GPIO17 = input", "nonsense"])
def test_no_reboot_while_relay_may_be_on(env, capsys, pin):
    env(0)
    env(3601, "--gateway-down", "--fake-pinctrl", pin)
    out = capsys.readouterr().out
    assert "not rebooting" in out and "systemctl reboot" not in out
    assert "connection up" in out  # it still tries to reconnect
    assert not (env.tmp / "reboots").exists()


def test_no_reboot_while_can0_up_or_arm_power_runs(env, capsys, monkeypatch):
    env(0)
    monkeypatch.setattr(ww, "can_is_up", lambda iface: (True, "can0 is up"))
    env(3601, "--gateway-down")
    assert "not rebooting: can0 is up" in capsys.readouterr().out
    monkeypatch.setattr(ww, "can_is_up", lambda iface: (False, "can0 is down"))
    monkeypatch.setattr(ww, "arm_power_pids", lambda: ["4242"])
    env(3602, "--gateway-down")
    assert "arm_power.py is running (pid 4242)" in capsys.readouterr().out


def test_no_reboot_while_lock_held(env, capsys, tmp_path):
    lock = tmp_path / "arm_power.lock"
    lock.write_text("run teach.py (pid 99, since now)")
    env.conf.write_text(f"REBOOT_AFTER_S=3600\nARM_LOCK={lock}\n")
    with open(lock) as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        env(0)
        env(3601, "--gateway-down")
        out = capsys.readouterr().out
        assert "not rebooting: arm_power.py's lock is held" in out
    env(3602, "--gateway-down")  # released: now it may
    assert "would run: systemctl reboot" in capsys.readouterr().out


def test_take_lock(tmp_path):
    lock = str(tmp_path / "arm_power.lock")
    assert ww.take_lock(lock) == (None, None)  # no file: nothing to hold, and it isn't created
    assert not os.path.exists(lock)
    with open(lock, "w") as f:
        f.write("on (pid 7, since then)")
    with open(lock) as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        fd, why = ww.take_lock(lock)
        assert fd is None and "on (pid 7" in why
        assert str(os.getpid()) in ww.lock_holders(lock)
    fd, why = ww.take_lock(lock)
    assert fd is not None and why is None
    with open(lock) as other:  # held by the watchdog now, so arm_power.py would be refused
        with pytest.raises(BlockingIOError):
            fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.close(fd)


def test_missing_settings_never_reboot(env, capsys):
    env.conf.unlink()
    env(0)
    env(10 * 3600, "--gateway-down")
    out = capsys.readouterr().out
    assert "systemctl reboot" not in out and "connection up" in out


def test_guard_off_reboots_without_looking(env, capsys):
    env.conf.write_text("REBOOT_AFTER_S=3600\nARM_GUARD=0\n")
    env(0)
    env(3601, "--gateway-down", "--fake-pinctrl", RELAY_ON)
    assert "would run: systemctl reboot" in capsys.readouterr().out


def test_new_boot_starts_the_clock_again(env, capsys, monkeypatch):
    env(0)
    env(3000, "--gateway-down")
    capsys.readouterr()
    monkeypatch.setattr(ww, "boot_id", lambda: "boot-2")
    env(3700, "--gateway-down")  # state from the last boot is dropped: offline 0 s
    out = capsys.readouterr().out
    assert "systemctl reboot" not in out and "connection up" not in out


def test_real_run_executes_and_holds_lock(tmp_path, monkeypatch):
    """Not a dry run: the commands go to `run`, and the reboot happens with the lock held."""
    net = Net(up=False)
    monkeypatch.setattr(ww, "run", net)
    monkeypatch.setattr(ww, "boot_id", lambda: "boot-1")
    monkeypatch.setattr(ww, "arm_power_pids", lambda: [])
    monkeypatch.setattr(ww, "can_is_up", lambda iface: (False, "can0 absent"))
    lock = tmp_path / "arm_power.lock"
    lock.write_text("")
    held_during_sleep = []

    def fake_sleep(s):
        with open(lock) as other:
            try:
                fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held_during_sleep.append(False)
            except BlockingIOError:
                held_during_sleep.append(True)

    monkeypatch.setattr(ww.time, "sleep", fake_sleep)
    conf = tmp_path / "default"
    conf.write_text(f"REBOOT_AFTER_S=3600\nARM_LOCK={lock}\n")
    monkeypatch.setattr(ww, "uptime", iter([100.0, 4000.0]).__next__)
    args = ["--config", str(conf), "--state", str(tmp_path / "s.json"), "--reboots", str(tmp_path / "r")]
    ww.main(args)
    ww.main(args)
    assert net.ran("systemctl", "reboot")
    assert held_during_sleep and all(held_during_sleep)
    assert (tmp_path / "r").read_text().strip() == "1"


def test_dry_run_flags_need_dry_run():
    with pytest.raises(SystemExit):
        ww.main(["--gateway-down"])


def test_pulled_up_no_function_counts_as_maybe_on():
    assert not ww.relay_off(17, "17: no    pu | -- // GPIO17 = none")[0]


def test_inline_comments_in_settings(tmp_path):
    conf = tmp_path / "default"
    conf.write_text("REBOOT_AFTER_S=3600  # an hour\nARM_GUARD=1 # on\n")
    cfg = ww.load_config(str(conf))
    assert cfg["REBOOT_AFTER_S"] == 3600 and cfg["ARM_GUARD"] is True


def test_blocked_reboot_logged_once_per_reason(env, capsys):
    env(0)
    env(3601, "--gateway-down", "--fake-pinctrl", RELAY_ON)
    env(3661, "--gateway-down", "--fake-pinctrl", RELAY_ON)
    assert capsys.readouterr().out.count("not rebooting") == 1


def test_guard_never_takes_lock_while_relay_on(tmp_path, monkeypatch):
    net = Net(up=False, pinctrl=RELAY_ON)
    monkeypatch.setattr(ww, "run", net)
    monkeypatch.setattr(ww, "arm_power_pids", lambda: [])
    monkeypatch.setattr(ww, "can_is_up", lambda iface: (False, "can0 down"))
    taken = []
    monkeypatch.setattr(ww, "take_lock", lambda path: taken.append(path) or (None, None))
    cfg = ww.load_config(str(tmp_path / "missing"))

    class A:
        fake_pinctrl = None

    safe, fd, reasons = ww.arm_guard(cfg, A, hold=True)
    assert not safe and not taken and "relay may be on" in reasons[0]


def test_failed_writes_dont_stop_recovery(env, capsys, monkeypatch):
    env(0)

    def broken(*a):
        raise OSError(30, "Read-only file system")

    monkeypatch.setattr(ww, "_write_reboots", broken)
    env(3601, "--gateway-down")  # can't count the reboot, reboots anyway
    out = capsys.readouterr().out
    assert "can't save" in out and "would run: systemctl reboot" in out
    monkeypatch.setattr(ww, "_save_state", broken)
    env(0)  # nothing saved, but no crash
    assert "can't save" in capsys.readouterr().out
