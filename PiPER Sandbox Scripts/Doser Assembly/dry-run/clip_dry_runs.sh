#!/bin/bash
# The clip step's dry runs for one deck (C: every step; A: teach, plan, runs). Run from the Doser
# Assembly folder: bash dry-run/clip_dry_runs.sh C
set -u
D=${1:-C}
OUT=dry-run/clip-$D
PY=${PY:-python}   # e.g. PY=~/piper-venv/bin/python
export CLIP_DECK=$D
rm -rf $OUT/results $OUT/poses.json $OUT/[0-9]_*.txt
run() { local f=$1; shift; echo "\$ CLIP_DECK=$D python clip_step.py $*" > $OUT/$f; timeout 900 $PY clip_step.py "$@" >> $OUT/$f 2>&1; echo "(exit $?)" >> $OUT/$f; }
P="--poses $OUT/poses.json --results $OUT/results"
run 1_plan_before_teaching.txt $P
run 2_teach.txt teach --dry-run --go --yes --commands $OUT/teach_commands.txt $P
run 3_plan_after_teaching.txt $P
if [ "$D" = "C" ]; then
  run 5_until_ease_refused.txt run --until ease --dry-run --go --yes $P
  run 5_until_release.txt run --until release --dry-run --go --yes $P
  run 6_runs.txt run --runs 3 --dry-run --go --yes $P
  run 7_wall_moved_1.5mm.txt run --runs 1 --sim "wall=-0.8,-2.6,-0.35" --dry-run --go --yes $P
else
  run 6_runs.txt run --runs 2 --dry-run --go --yes $P
fi
echo "done $D"
