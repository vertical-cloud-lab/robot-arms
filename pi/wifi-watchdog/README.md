# wifi-watchdog: mpzy and eufi rejoin the Wi-Fi on their own

On 23 Dec, mpzy, eufi and 76zj dropped off the Wi-Fi within 8 minutes of each other. They
stayed off for five days, still running, until a person power-cycled them on 28 Dec
([PR 95](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-8168274859)).
This was installed on mpzy and eufi on 2026-12-29
([PR 95](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-8194010635)),
and replaced the `wifi-reconnect` timer put on both on 28 Dec ([`../wifi-reconnect/`](../wifi-reconnect/)).

## What it does

Every minute, `wifi-watchdog.timer` runs `/usr/local/sbin/wifi-watchdog` (this folder's
`wifi_watchdog.py`) as root. It pings the gateway of each IPv4 default route, and tries ARP if
a gateway doesn't answer pings. While no gateway answers:

| Gateway silent for | It does |
| --- | --- |
| 10 min, then every 10 min | `nmcli connection up` on the Wi-Fi connection: the one last up on `wlan0`, else the best saved one. It also switches the radio on if it's off. If the gateway still hasn't answered after 45 s, it runs `systemctl restart NetworkManager` |
| 1 h | It reboots. If the gateway still doesn't answer, the next reboot waits 2 h, then 4 h, then every 8 h. The count goes back to zero once the gateway answers |

The clock starts again at every boot, so a Pi that comes up without a network waits another
10 minutes before its first try. A missing `/etc/default/wifi-watchdog` means it never reboots.

## The arm guard

A reboot pulls GPIO17 low, which switches the arm's relay off and drops the arm wherever it
is (`arm_power.py`'s docstring). So on both Pis it doesn't reboot while any of these holds:

- `pinctrl get 17` reads anything but low or its boot default. `pinctrl get` changes nothing,
  and an unreadable pin counts as on;
- `/tmp/arm_power.lock` is held, or an `arm_power.py` process is running;
- `can0` is up.

Before rebooting, it takes `arm_power.py`'s lock and holds it until shutdown stops it, so no
session can start in between. It never creates the lock file, since `arm_power.py`'s user has to
be able to open it. If any check fails, it keeps reconnecting every 10 minutes instead.

Reconnecting and restarting NetworkManager don't touch `can0`, which NetworkManager lists as
unmanaged. So those go ahead whatever the arm is doing.

On eufi, which has no arm, the guard finds GPIO17 at its boot default and no `can0`. It stays
on in case the arm ever moves there. `ARM_GUARD=0` in `/etc/default/wifi-watchdog` turns it off.

## Files

| Here | On the Pi |
| --- | --- |
| `wifi_watchdog.py` | `/usr/local/sbin/wifi-watchdog` (0755) |
| `wifi-watchdog.service`, `wifi-watchdog.timer` | `/etc/systemd/system/`, timer enabled |
| `wifi-watchdog.default` | `/etc/default/wifi-watchdog`: `REBOOT_AFTER_S=3600`, `ARM_GUARD=1`. The other settings and their defaults are at the top of the script |
| `60-wifi-powersave-off.conf` | `/etc/NetworkManager/conf.d/`: `wifi.powersave = 2` for every connection that doesn't set its own |
| (made at run time) | `/run/wifi-watchdog/state.json` (cleared at boot) and `/var/lib/wifi-watchdog/reboots` |

## Checking it

```bash
/usr/local/sbin/wifi-watchdog --status      # any user; changes nothing
journalctl -t wifi-watchdog                 # its events: drops, tries, reboots, recoveries
systemctl list-timers wifi-watchdog.timer
/usr/sbin/iw dev wlan0 get power_save       # "Power save: off"
```

The minute-by-minute check logs nothing (`LogLevelMax=notice`), so the journal only holds
outages. When the gateway first stops answering, it also logs these:

- NetworkManager's view of the devices;
- the radio's state;
- `iw dev wlan0 link`;
- the address and the routes.

## Trying it without cutting the Wi-Fi

`--dry-run` runs the real checks but only says what it would run. It keeps its own state in
`/tmp/wifi-watchdog-dry/`, so runs can be chained. Three options go with it:

- `--now` sets the seconds since boot;
- `--gateway-down` pretends nothing answers;
- `--fake-pinctrl` replaces the relay's reading.

Both Pis were tried like this before installing:

```bash
W="python3 -I wifi_watchdog.py --config ./wifi-watchdog.default --dry-run"
$W --now 0                        # -> ok
$W --now 601 --gateway-down       # would run nmcli connection up, then restart NetworkManager
$W --now 3601 --gateway-down --fake-pinctrl "17: op dh pd | hi // GPIO17 = output"
                                  # not rebooting: the relay may be on
$W --now 3602 --gateway-down      # would run: systemctl reboot
```

Tests (any Linux, no Pi needed): `python3 -m pytest pi/wifi-watchdog -q`.

## Install, and undo

Copy this folder to the Pi, then run `sudo ./install.sh` in it. It does five things:

1. Installs the files above.
2. Disables `wifi-reconnect.timer` and enables `wifi-watchdog.timer`.
3. Has NetworkManager reread its config (`nmcli general reload conf`).
4. Turns power saving off at once with `iw dev wlan0 set power_save off`.
5. Runs one check, then prints `--status`.

Nothing in it drops the Wi-Fi.

`sudo ./uninstall.sh` undoes it:

- removes the watchdog, its settings and its state;
- removes the NetworkManager file and turns power saving back on;
- switches `wifi-reconnect.timer` back on if its files are still there.

The journald file is separate: delete `/etc/systemd/journald.conf.d/60-keep-logs.conf`, then run
`sudo systemctl restart systemd-journald`.

## Not covered

- **A gateway that answers while everything beyond it is down.** The watchdog sees nothing
  wrong, though Tailscale can't connect.
- **76zj.** It has been off since 28 Dec, on purpose. Install it there the same way once it's
  back.
- **What caused the 23 Dec drop.** That's still unknown. The journal is kept on disk now, so the
  next drop will leave a record.
