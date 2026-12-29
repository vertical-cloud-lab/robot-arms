# Files installed on the lab Pis

Copies of system files put on the lab's Raspberry Pis, so they can be reinstalled or undone.
CLAUDE.md records which Pi has what, and when it was installed.

| Folder | On | Since | What it is |
| --- | --- | --- | --- |
| [`wifi-watchdog/`](wifi-watchdog/README.md) | mpzy, eufi | 2026-12-29 | Rejoins the Wi-Fi after a drop, reboots after an hour if it's safe for the arm, and turns Wi-Fi power saving off |
| [`journald/60-keep-logs.conf`](journald/60-keep-logs.conf) | mpzy, eufi | 2026-12-28 | Keeps the journal on disk (200 MB at most): `/etc/systemd/journald.conf.d/` |
| [`wifi-reconnect/`](wifi-reconnect/) | mpzy, eufi | 2026-12-28; timer disabled since 2026-12-29 | The first reconnect timer, as found. `wifi-watchdog` replaced it; `wifi-watchdog/uninstall.sh` turns it back on |
