#!/usr/bin/env bash
# Clean 1920x1080 stills from robot-arms PR #95's prototyping-cell animation (branch
# claude/issue-94-20261201-2147; the poster's still came from commit db44e88). From a robot-arms checkout:
#   mkdir -p /tmp/protorender/driver
#   git archive db44e88 bom/station-concept | tar -x -C /tmp/protorender
#   cp posters/2026-12-robot-arm/betterposter/sim/assembly/* /tmp/protorender/driver/
#   pip install mujoco pillow numpy cadquery ; sudo apt-get install -y libegl1 libegl-mesa0
set -euo pipefail
export STATION_CACHE=/tmp/protorender/cache MUJOCO_GL=egl
D=/tmp/protorender/driver/clean_stills.py
HQ="--ss 2 --shadowsize 8192 --shadowclip 0.8"   # 2x supersampled, finer shadow map; rendering only
python -P -E $D simulate --design dfa             # 308 frames at 10 fps, the same plan as the GIF (--no-compare)
# step 2/5: the NEMA-11, pinion on, held over the plate's cradle just before it goes straight down
python -P -E $D render --frames 93 --camera free --lookat 0.30,0.025,0.085 --pos 0.64,-0.33,0.30 --fovy 32 --name clean_motor.png $HQ
# step 3/5: the printed clip, held between the fingers, set on the wall over the seated motor
python -P -E $D render --frames 147 --camera free --lookat 0.30,0.04,0.085 --pos 0.66,0.33,0.30 --fovy 30 --name clean_clip.png $HQ
# step 2/5 again, the whole arm in profile
python -P -E $D render --frames 93 --camera free --lookat 0.18,-0.02,0.21 --pos 0.16,-1.04,0.50 --fovy 28 --name clean_arm_wide.png $HQ
