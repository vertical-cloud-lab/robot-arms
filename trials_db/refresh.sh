#!/usr/bin/env bash
# Bring the trials database up to date after an arm session. Read-only on the Pi.
#
#   bash trials_db/refresh.sh            # copy from mpzy, archive raw files, rebuild, upsert, export
#   DRY_RUN=1 bash trials_db/refresh.sh  # everything except the uploads and the MongoDB write
#
# Needs CAM2_PI_USERNAME/CAM2_PI_HOSTNAME (mpzy, over Tailscale), MONGODB_URI and HF_TOKEN, as an
# @claude run has. Set TRIALS_DB_NAMES to the first names that might appear in run notes, so
# they're replaced before anything is published; the build stops on any other capitalised word
# it doesn't know (see allowed_words.txt).
set -euo pipefail
cd "$(dirname "$0")/.."
M=${MPZY_DIR:-/tmp/mpzy}
R="$CAM2_PI_USERNAME@$CAM2_PI_HOSTNAME"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20"
mkdir -p "$M/results"
# 1 MB/s cap: the Pi is on constrained Wi-Fi and may be running the arm.
rsync -az --bwlimit=1000 -e "$SSH" --exclude '*.mp4' --exclude '*.py' --exclude '__pycache__' \
  "$R:arm_power.log" "$R:arm_power_runs" "$R:laboween" "$R:relay_test" "$R:issue54" "$R:joint_watch_runs" "$M/" \
  2>&1 | sed "s/$CAM2_PI_HOSTNAME/<host>/g"
rsync -az --bwlimit=1000 -e "$SSH" --include='*/' --include='*.csv' --exclude='*' \
  "$R:robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/" "$M/results/" \
  2>&1 | sed "s/$CAM2_PI_HOSTNAME/<host>/g"

if [ -n "${DRY_RUN:-}" ]; then
  python -m trials_db.archive raw --mpzy-dir "$M" --dry-run
  python -m trials_db.build --mpzy-dir "$M" --out /tmp/trials-out-dry
  exit 0
fi
OID=$(python -m trials_db.archive raw --mpzy-dir "$M" | awk '/^commit /{print $2}')
python -m trials_db.build --mpzy-dir "$M" \
  --hf-base "https://huggingface.co/datasets/byu-vcl/piper-arm-runs/blob/$OID" --out /tmp/trials-out --write
python -m trials_db.archive export --out /tmp/trials-out
python -m trials_db.query summary
