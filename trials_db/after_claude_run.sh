#!/usr/bin/env bash
# The last step of every @claude run (claude.yml) runs this. It brings the trials database up to
# date with mpzy, so sessions people start on the Pi themselves get uploaded too, without a
# scheduled workflow of their own. See README.md, "Adding new runs".
#
# The step clones main into $RUNNER_TEMP (shallow, blobless, only trials_db/) and runs main's copy
# of this script from there, so it works whichever branch the run was on, and after the run's
# GitHub token has expired: everything it fetches from GitHub is public. refresh.sh stops after
# one short look at mpzy if a session is running or nothing is new. The step has
# continue-on-error, so nothing here can fail the job.
set -euo pipefail
cd "$(dirname "$0")/.."

for v in CAM2_PI_USERNAME CAM2_PI_HOSTNAME MONGODB_URI HF_TOKEN; do
  if [ -z "${!v:-}" ]; then
    echo "$v isn't set, so the trials database can't be refreshed from this run."
    exit 0
  fi
done

# The log is public. Keep the Pi's name and TRIALS_DB_NAMES (people outside the lab) out of it,
# and withhold any capitalised word the build doesn't know instead of printing it. Lab members'
# names (lab_members.txt) can appear as written (README.md, "Names and the public log").
echo "::add-mask::$CAM2_PI_HOSTNAME"
IFS=',' read -ra names <<< "${TRIALS_DB_NAMES:-}"
for n in "${names[@]}"; do
  n=$(echo "$n" | xargs)
  if [ -n "$n" ]; then echo "::add-mask::$n"; fi
done
export TRIALS_DB_UNKNOWN_WORDS=withhold

venv="${RUNNER_TEMP:-/tmp}/trials-db-venv"
python3 -m venv "$venv"
"$venv/bin/pip" install -q --disable-pip-version-check -r trials_db/requirements.txt
PATH="$venv/bin:$PATH" bash trials_db/refresh.sh
