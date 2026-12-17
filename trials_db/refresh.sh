#!/usr/bin/env bash
# Bring the trials database up to date with mpzy's arm sessions. Read-only on the Pi.
#
#   bash trials_db/refresh.sh            # if mpzy has anything new: copy, archive, rebuild, upsert, export
#   FORCE=1 bash trials_db/refresh.sh    # the same even if nothing changed since the last refresh
#   DRY_RUN=1 bash trials_db/refresh.sh  # copy and rebuild, but no uploads and no MongoDB write
#
# The last step of every @claude run runs this, through after_claude_run.sh. It starts with one
# short look at mpzy and stops there if
#   - a session is running (arm_power.py, or a known arm script, started under 12 h ago), so
#     nothing is copied over the Pi's Wi-Fi while someone is driving the arm;
#   - another refresh holds the lock (MongoDB meta, _id "refresh-lock"), e.g. one from a run
#     that finished at the same time; or
#   - mpzy's files and this folder's code are both unchanged since the last refresh. Their
#     fingerprints are kept in MongoDB too (meta, _id "refresh").
# If mpzy doesn't answer, it says so and exits 0: the files wait on the Pi for the next run.
#
# Needs CAM2_PI_USERNAME/CAM2_PI_HOSTNAME (mpzy, over Tailscale), MONGODB_URI and HF_TOKEN, as an
# @claude run has. Lab members' names (lab_members.txt) are published as written. Set
# TRIALS_DB_NAMES to the names of anyone else who might appear in run notes, so they become
# "a person" before anything is published; the build stops on any other capitalised word it
# doesn't know (see allowed_words.txt), or withholds it if TRIALS_DB_UNKNOWN_WORDS=withhold.
set -euo pipefail
cd "$(dirname "$0")/.."
M=${MPZY_DIR:-/tmp/mpzy}
R="$CAM2_PI_USERNAME@$CAM2_PI_HOSTNAME"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=20 -o StrictHostKeyChecking=accept-new -o LogLevel=ERROR"
WF1_RESULTS="robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results"
hide() { sed "s/$CAM2_PI_HOSTNAME/<host>/g"; }

# 1. One short, read-only look at mpzy. The [a] in each pattern keeps pgrep from matching
#    this probe's own command line.
PROBE=$(cat <<'EOF'
cd ~ || exit 1
busy=""
for pid in $(pgrep -f '[a]rm_power.py run|[f]ollower.py|[c]ycle_test.py|[a]uger_test.py|[c]alibrate.py|[U]p_and_Down.py'); do
  et=$(ps -o etimes= -p "$pid" 2>/dev/null | tr -d ' ')
  if [ -n "$et" ] && [ "$et" -lt 43200 ]; then busy="$busy ${et}s"; fi
done
echo "busy:$busy"
fp=$( { find arm_power.log arm_power_runs laboween relay_test issue54 joint_watch_runs trials_db_queue.jsonl \
          -type f ! -name '*.mp4' ! -name '*.py' ! -path '*/__pycache__/*' -printf '%p %s %T@\n' 2>/dev/null
        find "$1" -type f -name '*.csv' -printf '%p %s %T@\n' 2>/dev/null; } | sort | sha256sum | cut -c1-16)
echo "fingerprint:$fp"
EOF
)
if ! probe=$($SSH "$R" "bash -c $(printf %q "$PROBE") probe $(printf %q "$WF1_RESULTS")" 2>&1); then
  echo "mpzy didn't answer ($(tail -n 1 <<<"$probe" | hide)); nothing synced this time."
  exit 0
fi
busy=$(sed -n 's/^busy://p' <<<"$probe")
pi_fp=$(sed -n 's/^fingerprint://p' <<<"$probe")
if [ -n "$busy" ]; then
  echo "A session is running on mpzy (up for$busy); not copying anything until it ends."
  exit 0
fi
code_fp=$(find trials_db -type f ! -path '*/__pycache__/*' ! -name '*.yml' ! -name '*.md' -print0 \
  | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-16)
if [ -z "${DRY_RUN:-}" ]; then
  KEY=$(python -m trials_db.state lock) || exit 0
  trap 'python -m trials_db.state unlock "$KEY"' EXIT
  if [ -z "${FORCE:-}" ] && python -m trials_db.state unchanged "$pi_fp" "$code_fp"; then
    exit 0
  fi
fi

# PR #83's CSVs are read from one pinned commit (sources/pr83.py), which a fresh clone lacks.
C=$(python -c 'from trials_db.sources.pr83 import COMMIT; print(COMMIT)')
git cat-file -e "$C^{commit}" 2>/dev/null || git fetch -q --no-tags --depth=1 origin "$C"

# 2. Copy. 1 MB/s cap: the Pi is on constrained Wi-Fi and may be running the arm.
mkdir -p "$M/results"
rsync -az --bwlimit=1000 -e "$SSH" --exclude '*.mp4' --exclude '*.py' --exclude '__pycache__' \
  "$R:arm_power.log" "$R:arm_power_runs" "$R:laboween" "$R:relay_test" "$R:issue54" "$R:joint_watch_runs" "$M/" \
  2>&1 | hide
rsync -az --bwlimit=1000 -e "$SSH" --include='*/' --include='*.csv' --exclude='*' \
  "$R:$WF1_RESULTS/" "$M/results/" 2>&1 | hide
# Records scripts logged with trials_db.log.Session on the Pi (absent until a script does).
rsync -az --bwlimit=1000 -e "$SSH" "$R:trials_db_queue.jsonl" "$M/" 2>/dev/null || rm -f "$M/trials_db_queue.jsonl"

# 3. Archive the raw files, rebuild every record, upsert, export.
if [ -n "${DRY_RUN:-}" ]; then
  python -m trials_db.archive raw --mpzy-dir "$M" --dry-run
  python -m trials_db.build --mpzy-dir "$M" --out /tmp/trials-out-dry
  exit 0
fi
OID=$(python -m trials_db.archive raw --mpzy-dir "$M" | awk '/^commit /{print $2}')
[ -n "$OID" ] || { echo "the raw archive didn't report a commit; stopping before the database write" >&2; exit 1; }
python -m trials_db.build --mpzy-dir "$M" \
  --hf-base "https://huggingface.co/datasets/byu-vcl/piper-arm-runs/blob/$OID" --out /tmp/trials-out --write
python -m trials_db.archive export --out /tmp/trials-out
python -m trials_db.state save "$pi_fp" "$code_fp" "$OID"
python -m trials_db.query summary
