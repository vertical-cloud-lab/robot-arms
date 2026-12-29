#!/usr/bin/python3 -I
"""Bring a lab Pi's Wi-Fi back on its own after a drop (mpzy and eufi).

wifi-watchdog.timer runs this as root once a minute. Each check pings the gateway of every
IPv4 default route, and tries ARP if a gateway doesn't answer pings. While none answers:

  after RECONNECT_AFTER_S (10 min)  `nmcli connection up` the Wi-Fi connection; if the
                                    gateway still doesn't answer, restart NetworkManager.
                                    Again every RETRY_EVERY_S (10 min).
  after REBOOT_AFTER_S (1 h)        reboot. 0 means never, and so does a missing settings
                                    file. Each reboot that doesn't bring the gateway back
                                    doubles the wait for the next: 1, 2, 4, then every 8 h.

The arm guard (ARM_GUARD=1, the default) never reboots while arm_power.py's relay may be on
(GPIO17 read with `pinctrl get`, which changes nothing), while its lock is held or an
arm_power.py is running, or while can0 is up: a reboot pulls GPIO17 low and cuts the arm's
power. Before rebooting it takes arm_power.py's lock and holds it, so no session can start
in between. Reconnecting and restarting NetworkManager don't touch the arm (can0 is not
NetworkManager's), so they go ahead whatever the arm is doing.

Settings: /etc/default/wifi-watchdog. State: /run/wifi-watchdog/state.json (cleared at boot,
so the clock starts again at every boot) and, in /var/lib/wifi-watchdog/reboots, the number
of reboots since the gateway last answered. Only events are logged: journalctl -t wifi-watchdog

Changes nothing, as any user:
    wifi-watchdog --status
    wifi-watchdog --dry-run [--now SECONDS] [--gateway-down] [--fake-pinctrl LINE]
(--dry-run keeps its own state in /tmp/wifi-watchdog-dry/, so runs can be chained, and says
what it would run instead of running it.)

vertical-cloud-lab/robot-arms, pi/wifi-watchdog/README.md
"""
import argparse
import fcntl
import glob
import json
import os
import re
import subprocess
import sys
import time

CONFIG = "/etc/default/wifi-watchdog"
STATE = "/run/wifi-watchdog/state.json"
REBOOTS = "/var/lib/wifi-watchdog/reboots"
DRY_DIR = "/tmp/wifi-watchdog-dry"
DEFAULTS = {
    "WIFI_IFACE": "wlan0",
    "WIFI_CONNECTION": "",  # a connection UUID or name; empty: the one last up on WIFI_IFACE
    "RECONNECT_AFTER_S": "600",
    "RETRY_EVERY_S": "600",
    "REBOOT_AFTER_S": "0",  # 0: never reboot
    "ARM_GUARD": "1",
    "ARM_LOCK": "/tmp/arm_power.lock",
    "RELAY_GPIO": "17",
    "CAN_IFACE": "can0",
}
NUMERIC = ("RECONNECT_AFTER_S", "RETRY_EVERY_S", "REBOOT_AFTER_S", "RELAY_GPIO")
MAX_BACKOFF = 8  # the wait before a reboot doubles up to 8 x REBOOT_AFTER_S
HOLD_LOCK_S = 120  # after `systemctl reboot`, keep arm_power.py's lock until shutdown kills us
NOTICE, WARNING, ERR = 5, 4, 3
DRY = False


def log(level, msg):
    """One journal line. Under systemd the <N> prefix sets its priority (SyslogLevelPrefix)."""
    print(msg if DRY else f"<{level}>{msg}", flush=True)


def fmt(seconds):
    m = int(seconds // 60)
    return f"{m // 60} h {m % 60} min" if m >= 60 else f"{m} min" if m else f"{int(seconds)} s"


def run(cmd, timeout=10):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout + p.stderr).strip()
    except subprocess.TimeoutExpired:
        return 124, f"timed out after {timeout} s"
    except OSError as e:
        return 127, str(e)


def act(cmd, timeout=120):
    """Run a command that changes something, or in --dry-run only say so."""
    if DRY:
        log(NOTICE, "would run: " + " ".join(cmd))
        return 0, ""
    rc, out = run(cmd, timeout)
    tail = " ".join(out.split())[-300:]
    log(NOTICE if rc == 0 else WARNING, f"{' '.join(cmd)}: exit {rc}" + (f" ({tail})" if tail else ""))
    return rc, out


def sleep(seconds):
    if not DRY:
        time.sleep(seconds)


# ------------------------------------------------------------------ settings and state

def load_config(path=CONFIG):
    cfg = dict(DEFAULTS)
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = (s.strip() for s in re.split(r"\s#", line, maxsplit=1)[0].split("=", 1))
                    if k in DEFAULTS:
                        cfg[k] = v.strip("\"'")
    except FileNotFoundError:
        pass
    for k in NUMERIC:
        try:
            cfg[k] = int(cfg[k])
        except ValueError:
            log(ERR, f"{path}: {k}={cfg[k]!r} isn't a whole number; using {DEFAULTS[k]}")
            cfg[k] = int(DEFAULTS[k])
    cfg["ARM_GUARD"] = str(cfg["ARM_GUARD"]).lower() not in ("0", "no", "false", "off")
    return cfg


def uptime():
    with open("/proc/uptime") as f:
        return float(f.read().split()[0])


def boot_id():
    try:
        with open("/proc/sys/kernel/random/boot_id") as f:
            return f.read().strip()
    except OSError:
        return ""


def fresh_state(now):
    return {"boot_id": boot_id(), "last_ok": now, "last_try": None, "tries": 0, "conn": "",
            "outage_logged": False, "guard_logged": "", "last_check": ""}


def load_state(path, now):
    try:
        with open(path) as f:
            s = json.load(f)
        if not isinstance(s, dict) or s.get("boot_id") != boot_id():
            raise ValueError("from another boot")
        s["last_ok"] = float(s["last_ok"])
        s["tries"] = int(s.get("tries") or 0)
        s["last_try"] = None if s.get("last_try") is None else float(s["last_try"])
        return {**fresh_state(now), **s}
    except (OSError, ValueError, KeyError, TypeError):
        return fresh_state(now)


def save_state(path, s):
    try:
        _save_state(path, s)
    except OSError as e:
        log(ERR, f"can't save {path}: {e}")


def _save_state(path, s):
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def read_reboots(path):
    try:
        with open(path) as f:
            return max(0, int(f.read().strip() or 0))
    except (OSError, ValueError):
        return 0


def write_reboots(path, n):
    try:
        _write_reboots(path, n)
    except OSError as e:
        log(ERR, f"can't save {path}: {e}")


def _write_reboots(path, n):
    os.makedirs(os.path.dirname(path), mode=0o755, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        f.write(f"{n}\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ------------------------------------------------------------------ the network

def default_gateways():
    """[(gateway, dev)] of the main table's IPv4 default routes."""
    rc, out = run(["ip", "-4", "route", "show", "default"])
    gws = []
    for line in out.splitlines() if rc == 0 else []:
        via, dev = re.search(r"\bvia (\S+)", line), re.search(r"\bdev (\S+)", line)
        if via and dev and (via.group(1), dev.group(1)) not in gws:
            gws.append((via.group(1), dev.group(1)))
    return gws


def gateway_answers(simulate_down=False):
    """(what answered, None), or (None, why not)."""
    if simulate_down:
        return None, "--gateway-down"
    gws = default_gateways()
    if not gws:
        return None, "no IPv4 default route"
    for gw, dev in gws:
        if run(["ping", "-n", "-q", "-c", "3", "-W", "2", "-I", dev, gw], timeout=20)[0] == 0:
            return f"{gw} on {dev} answered ping", None
        if run(["arping", "-q", "-c", "1", "-w", "3", "-I", dev, gw], timeout=10)[0] == 0:
            return f"{gw} on {dev} answered ARP but not ping", None
    return None, "no answer from " + ", ".join(f"{gw} on {dev}" for gw, dev in gws)


def active_uuid(iface):
    rc, out = run(["nmcli", "-g", "GENERAL.CON-UUID", "device", "show", iface])
    out = out.strip()
    return out if rc == 0 and re.fullmatch(r"[0-9a-fA-F-]{36}", out) else ""


def saved_wifi():
    """UUIDs of saved Wi-Fi connections, autoconnect first, then by priority, then most recent."""
    rc, out = run(["nmcli", "-t", "-f", "UUID,TYPE,AUTOCONNECT,AUTOCONNECT-PRIORITY,TIMESTAMP",
                   "connection", "show"])
    found = []
    for line in out.splitlines() if rc == 0 else []:
        p = line.split(":")
        if len(p) == 5 and p[1] == "802-11-wireless":
            try:
                found.append((p[2] == "yes", int(p[3]), int(p[4]), p[0]))
            except ValueError:
                continue
    return [c[3] for c in sorted(found, reverse=True)]


def pick_connection(cfg, state):
    if cfg["WIFI_CONNECTION"]:
        return cfg["WIFI_CONNECTION"]
    return active_uuid(cfg["WIFI_IFACE"]) or state.get("conn") or next(iter(saved_wifi()), "")


def wait_for_gateway(seconds, args):
    if DRY:
        log(NOTICE, f"would wait up to {seconds} s for the gateway (taken as still silent)")
        return None
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        time.sleep(5)
        ok, _ = gateway_answers(args.gateway_down)
        if ok:
            return ok
    return None


def diagnostics(cfg):
    """What the Pi thought of its network when the gateway stopped answering (local journal)."""
    iface = cfg["WIFI_IFACE"]
    for cmd in (["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"],
                ["nmcli", "-g", "WIFI", "radio"],
                ["iw", "dev", iface, "link"],
                ["ip", "-4", "-br", "addr", "show", "dev", iface],
                ["ip", "-4", "route", "show", "default"]):
        rc, out = run(cmd, timeout=10)
        log(NOTICE, f"  {' '.join(cmd)}: " + (" | ".join(out.splitlines())[:400] or f"exit {rc}"))


def reconnect(cfg, state, args):
    """The 10-minute remedy. Returns what answered afterwards, or None."""
    rc, radio = run(["nmcli", "-g", "WIFI", "radio"])
    if radio.strip() == "disabled":
        act(["nmcli", "radio", "wifi", "on"])
        sleep(10)
    conn = pick_connection(cfg, state)
    if conn:
        act(["nmcli", "--wait", "60", "connection", "up", conn], timeout=90)
        ok = wait_for_gateway(45, args)
        if ok:
            return f"{ok}, after nmcli connection up"
    else:
        log(ERR, "no saved Wi-Fi connection to bring up")
    act(["systemctl", "restart", "NetworkManager"], timeout=120)
    ok = wait_for_gateway(90, args)
    return f"{ok}, after restarting NetworkManager" if ok else None


# ------------------------------------------------------------------ the arm guard (mpzy)

def relay_off(gpio, fake=None):
    """(True, line) only if GPIO<gpio> reads low or is at its boot default (no function,
    pulled down). Anything else, including an error, counts as maybe on."""
    rc, out = (0, fake) if fake is not None else run(["pinctrl", "get", str(gpio)])
    line = (out or "").splitlines()[0].strip() if out else ""
    if rc != 0 or "|" not in line or ":" not in line.partition("|")[0]:
        return False, f"can't read GPIO{gpio} with pinctrl ({line or f'exit {rc}'})"
    left, _, right = line.partition("|")
    fields = left.split(":", 1)[1].split() or ["?"]
    func, pull = fields[0], fields[-1]
    level = right.split("//")[0].strip()
    return level == "lo" or (func == "no" and pull == "pd" and level in ("--", "")), line


def can_is_up(iface):
    try:
        with open(f"/sys/class/net/{iface}/operstate") as f:
            state = f.read().strip()
    except FileNotFoundError:
        return False, f"{iface} absent"
    except OSError as e:
        return True, f"can't read {iface}'s state: {e}"
    return state != "down", f"{iface} is {state}"


def arm_power_pids():
    pids = []
    for path in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            with open(path, "rb") as f:
                if b"arm_power.py" in f.read():
                    pids.append(path.split("/")[2])
        except OSError:
            continue
    return pids


def lock_holders(path):
    """PIDs holding any lock on path, from /proc/locks, without taking it (for --status)."""
    try:
        st = os.stat(path, follow_symlinks=False)
        with open("/proc/locks") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    key = f"{os.major(st.st_dev):02x}:{os.minor(st.st_dev):02x}:{st.st_ino}"
    return [p[4] for p in (ln.split() for ln in lines) if len(p) > 5 and p[5] == key]


def take_lock(path):
    """(fd or None, why not). No lock file means no arm_power.py since /tmp was cleared.
    Never creates the file: arm_power.py's user has to be able to open it."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None, None
    except OSError as e:
        return None, f"can't open {path}: {e}"
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        try:
            holder = os.pread(fd, 200, 0).decode(errors="replace").strip()
        except OSError:
            holder = ""
        os.close(fd)
        return None, f"arm_power.py's lock is held ({holder or 'by another process'})"
    return fd, None


def arm_guard(cfg, args, hold):
    """(safe to reboot, lock fd to keep, reasons not to). With hold=False (status, dry run)
    it only looks at /proc/locks and never takes the lock."""
    def look(lock_too=True):
        found = []
        holders = lock_holders(cfg["ARM_LOCK"]) if lock_too else []
        if holders:
            found.append(f"arm_power.py's lock is held (pid {', '.join(holders)})")
        off, line = relay_off(cfg["RELAY_GPIO"], args.fake_pinctrl)
        if not off:
            found.append(f"the relay may be on: {line}")
        up, what = can_is_up(cfg["CAN_IFACE"])
        if up:
            found.append(what)
        pids = arm_power_pids()
        if pids:
            found.append(f"arm_power.py is running (pid {', '.join(pids)})")
        return found

    # Look first without the lock, so a blocked reboot never makes arm_power.py wait. Only
    # then take it, and look again in case a session started in between.
    reasons = look()
    if reasons or not hold:
        return not reasons, None, reasons
    fd, why = take_lock(cfg["ARM_LOCK"])
    reasons = [why] if why else look(lock_too=False)  # the lock is ours now
    if reasons and fd is not None:
        os.close(fd)
        fd = None
    return not reasons, fd, reasons


# ------------------------------------------------------------------ one check

def reboot_wait(cfg, reboots):
    return cfg["REBOOT_AFTER_S"] * min(2 ** reboots, MAX_BACKOFF) if cfg["REBOOT_AFTER_S"] > 0 else 0


def check(cfg, args, now):
    st = load_state(args.state, now)
    reboots = read_reboots(args.reboots)
    ok, why = gateway_answers(args.gateway_down)
    offline = now - st["last_ok"]

    if ok:
        if st["tries"] or st["outage_logged"]:
            log(NOTICE, f"the gateway answers again ({ok}) after {fmt(offline)}; "
                        f"{st['tries']} reconnect tries")
        if reboots:
            log(NOTICE, f"back after {reboots} watchdog reboot(s)")
            if not DRY or args.reboots != REBOOTS:
                write_reboots(args.reboots, 0)
        st.update(last_ok=now, last_try=None, tries=0, outage_logged=False, guard_logged="",
                  last_check=f"ok: {ok}",
                  conn=active_uuid(cfg["WIFI_IFACE"]) or st["conn"])
        save_state(args.state, st)
        return "ok"

    st["last_check"] = f"no gateway for {fmt(offline)}: {why}"
    if not st["outage_logged"]:
        log(WARNING, f"the gateway stopped answering: {why}")
        diagnostics(cfg)
        st["outage_logged"] = True

    wait = reboot_wait(cfg, reboots)
    if wait and offline >= wait:
        safe, fd, reasons = arm_guard(cfg, args, hold=not DRY) if cfg["ARM_GUARD"] else (True, None, [])
        if safe:
            log(WARNING, f"no gateway for {fmt(offline)}: rebooting "
                         f"(watchdog reboot {reboots + 1} since the gateway last answered)")
            if not DRY or args.reboots != REBOOTS:
                write_reboots(args.reboots, reboots + 1)
            save_state(args.state, st)
            rc, _ = act(["systemctl", "reboot"])
            if rc == 0 and fd is not None:
                sleep(HOLD_LOCK_S)  # keep arm_power.py's lock until shutdown stops this
            return "reboot" if rc == 0 else "reboot failed"
        why_not = "; ".join(reasons)
        if why_not != st.get("guard_logged"):
            log(WARNING, f"no gateway for {fmt(offline)}, but not rebooting: {why_not}")
            st["guard_logged"] = why_not

    if offline >= cfg["RECONNECT_AFTER_S"] and (
            st["last_try"] is None or now - st["last_try"] >= cfg["RETRY_EVERY_S"]):
        st["tries"] += 1
        st["last_try"] = now
        save_state(args.state, st)
        log(WARNING, f"no gateway for {fmt(offline)}: reconnect try {st['tries']}")
        back = reconnect(cfg, st, args)
        if back:
            log(NOTICE, f"the gateway answers again ({back}) after about {fmt(offline)}")
            st.update(last_ok=now if args.now is not None else uptime(), last_try=None, tries=0,
                      outage_logged=False, last_check=f"ok: {back}",
                      conn=active_uuid(cfg["WIFI_IFACE"]) or st["conn"])
        save_state(args.state, st)
        return "reconnected" if back else "reconnect failed"

    save_state(args.state, st)
    return "waiting"


def status(cfg, args):
    st = load_state(args.state, uptime())
    reboots = read_reboots(args.reboots)
    ok, why = gateway_answers()
    print(f"gateway: {ok or why}")
    print(f"settings: reconnect after {fmt(cfg['RECONNECT_AFTER_S'])}, retry every "
          f"{fmt(cfg['RETRY_EVERY_S'])}, reboot "
          + (f"after {fmt(reboot_wait(cfg, reboots))} offline" if cfg["REBOOT_AFTER_S"] else "never")
          + f", arm guard {'on' if cfg['ARM_GUARD'] else 'off'}")
    print(f"last check: {st['last_check'] or 'none yet this boot'}; reconnect tries this outage: "
          f"{st['tries']}; reboots since the gateway last answered: {reboots}")
    if cfg["ARM_GUARD"]:
        safe, _, reasons = arm_guard(cfg, args, hold=False)
        print("arm guard: " + ("a reboot would go ahead" if safe else "no reboot: " + "; ".join(reasons)))


def main(argv=None):
    global DRY
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="change nothing; say what would run")
    ap.add_argument("--status", action="store_true", help="print the state and exit")
    ap.add_argument("--config", default=CONFIG)
    ap.add_argument("--state")
    ap.add_argument("--reboots")
    ap.add_argument("--now", type=float, help="dry run: pretend this many seconds since boot")
    ap.add_argument("--gateway-down", action="store_true", help="dry run: pretend no gateway answers")
    ap.add_argument("--fake-pinctrl", help="dry run: use this line as `pinctrl get` output")
    args = ap.parse_args(argv)
    if (args.now is not None or args.gateway_down or args.fake_pinctrl) and not args.dry_run:
        ap.error("--now, --gateway-down and --fake-pinctrl only go with --dry-run")
    DRY = args.dry_run
    args.state = args.state or (os.path.join(DRY_DIR, "state.json") if DRY else STATE)
    args.reboots = args.reboots or (os.path.join(DRY_DIR, "reboots") if DRY else REBOOTS)
    cfg = load_config(args.config)
    if args.status:
        status(cfg, args)
        return 0
    result = check(cfg, args, args.now if args.now is not None else uptime())
    if DRY:
        print(f"-> {result}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
