#!/bin/bash
# Install wifi-watchdog and turn Wi-Fi power saving off on this Pi. Run from this folder:
#   sudo ./install.sh
# Nothing here drops the Wi-Fi: the watchdog does nothing while the gateway answers, power
# saving goes off with `iw` (no reconnect), and NetworkManager only rereads its config.
# Undo with ./uninstall.sh. See README.md.
set -euo pipefail
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }

install -m 0755 wifi_watchdog.py /usr/local/sbin/wifi-watchdog
install -m 0644 wifi-watchdog.service wifi-watchdog.timer /etc/systemd/system/
[ -e /etc/default/wifi-watchdog ] || install -m 0644 wifi-watchdog.default /etc/default/wifi-watchdog
install -m 0644 60-wifi-powersave-off.conf /etc/NetworkManager/conf.d/
systemctl daemon-reload

# This replaces the wifi-reconnect timer put on mpzy and eufi on 2026-12-28. Its files stay,
# so uninstall.sh can switch it back on.
if systemctl is-enabled --quiet wifi-reconnect.timer 2>/dev/null; then
  systemctl disable --now wifi-reconnect.timer
fi
systemctl enable --now wifi-watchdog.timer

nmcli general reload conf             # new connection default: wifi.powersave = 2
iw dev wlan0 set power_save off       # and off now, without reconnecting
iw dev wlan0 get power_save
systemctl start wifi-watchdog.service # one check now
/usr/local/sbin/wifi-watchdog --status
