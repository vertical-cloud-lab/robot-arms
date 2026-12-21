#!/bin/bash
# The motor step's dry runs for one deck: plan, teach, plan, repeat, the --until steps, runs, and
# cells moved after teaching. Run from the Doser Assembly folder: bash dry-run/motor_dry_runs.sh C
set -u
D=${1:-C}
OUT=dry-run/motor-$D
PY=${PY:-python}   # e.g. PY=~/piper-venv/bin/python
export CLIP_DECK=$D
mkdir -p $OUT
rm -rf $OUT/results $OUT/poses.json
run() { local f=$1; shift; echo "\$ CLIP_DECK=$D python motor_step.py $*" > $OUT/$f; timeout 900 $PY motor_step.py "$@" >> $OUT/$f 2>&1; echo "(exit $?)" >> $OUT/$f; }
P="--poses $OUT/poses.json --results $OUT/results"
run 1_plan_before_teaching.txt $P
run 2_teach.txt teach --dry-run --go --yes --commands $OUT/teach_commands.txt $P
run 3_plan_after_teaching.txt $P
run 4_repeat.txt repeat --name motor_release --times 5 --dry-run --go --yes $P
run 5_until_above.txt run --until above --dry-run --go --yes $P
run 5_until_grip.txt run --until grip --dry-run --go --yes $P
run 5_until_release.txt run --until release --dry-run --go --yes $P
run 6_runs.txt run --runs 5 --dry-run --go --yes $P
if [ "$D" = "C" ]; then
  # after teaching, the cell moves (deck C: "left" at the slot is toward the wall)
  run 7_plate_moved_0.4mm_toward_wall.txt run --runs 1 --sim "slot=-0.6,1.2,-0.2" --dry-run --go --yes $P
  run 7_plate_moved_1.5mm_toward_wall.txt run --runs 1 --sim "slot=-0.6,2.3,-0.2" --dry-run --go --yes $P
  run 8_plate_moved_0.7mm_from_wall.txt run --runs 1 --sim "slot=-0.6,0.1,-0.2" --dry-run --go --yes $P
  run 8_plate_moved_0.7mm_from_wall_no_chamfer.txt run --runs 1 --sim "slot=-0.6,0.1,-0.2;chamfer=0" --dry-run --go --yes $P
  # the motor toward its shaft in the cradle: 0.4 mm (the end stops' play), then 1.2 mm
  run 9_motor_0.4mm_along_in_cradle.txt run --runs 1 --sim "cradle=1.028,-0.321,0" --dry-run --go --yes $P
  run 9_motor_1.2mm_along_in_cradle.txt run --runs 1 --sim "cradle=1.285,0.436,0" --dry-run --go --yes $P
fi
echo "done $D"
