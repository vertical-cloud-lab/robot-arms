#!/bin/bash
# Undo install.sh: remove wifi-watchdog, turn Wi-Fi power saving back on, and switch the
# 2026-12-28 wifi-reconnect timer back on if its files are still there.   sudo ./uninstall.sh
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run with sudo" >&2; exit 1; }
systemctl disable --now wifi-watchdog.timer 2>/dev/null || true
systemctl stop wifi-watchdog.service 2>/dev/null || true   # a check that's running now
rm -f /etc/systemd/system/wifi-watchdog.service /etc/systemd/system/wifi-watchdog.timer \
      /usr/local/sbin/wifi-watchdog /etc/default/wifi-watchdog \
      /etc/NetworkManager/conf.d/60-wifi-powersave-off.conf
rm -rf /run/wifi-watchdog /var/lib/wifi-watchdog
systemctl daemon-reload
if [ -e /etc/systemd/system/wifi-reconnect.timer ]; then systemctl enable --now wifi-reconnect.timer; fi
nmcli general reload conf || true
iw dev wlan0 set power_save on || true
