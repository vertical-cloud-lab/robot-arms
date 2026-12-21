# The motor's carry height: 76 mm, not 78.5 (21 Dec)

The motor step carries the motor at `motor_settings.TRAVEL_Z_MM`, measured at PR #114's TCP (6 mm over the
sleeves' tips). I lowered it from 78.5 mm to 76 mm, which leaves the motor's underside 7 mm over the plate's wall
instead of 9.5.

## Why

Pointing straight down from far out, J5 runs out of room. The motor's cradle is the furthest spot on every deck
(317–327 mm out), and its hover at the travel height is the tightest pose. PR #114's solver gives J5 there for the
cradle's spot and for teaching it further out (the arm refuses J5 over 69°):

| Deck | J5 at 78.5 mm: spot / +3 mm / +6 mm out | J5 at 76 mm |
|---|---|---|
| C | 68.3 / 68.5 / 68.7 | 67.7 / 67.9 / 68.1 |
| A | 68.9 / **69.1** / **69.3** (refused) | 68.4 / 68.6 / 68.8 |
| B | 68.5 / 68.7 / 68.9 | 67.9 / 68.1 / 68.3 |

At 78.5 mm, deck A's motor step would have no plan if the cradle were taught 2 mm further out than its spot.

## MuJoCo: still clear, still seated

`travel.py` runs each deck's chosen layout through the whole plan in [`../../cell.py`](../../cell.py): the motor,
then the clip, in the cell as the lab has it. It runs once with the motor carried at each height. In `cell.py` the
TCP is 20 mm over the tips, so the heights there are `Z_STEP["motor"]` = 0.0925 and 0.090 m.
[`travel.json`](travel.json) has the full results.

| Deck | Carry | Plan | Contacts | Motor seated within | Clip seated within | J5 max over the plan |
|---|---|---|---|---|---|---|
| C | 78.5 mm | ok | none | 0.04 mm | 0.12 mm | 68.5° |
| C | 76 mm | ok | none | 0.04 mm | 0.12 mm | 68.5° |
| A | 78.5 mm | ok | none | 0.04 mm | 0.22 mm | 68.9° |
| A | 76 mm | ok | none | 0.02 mm | 0.22 mm | 68.8° |
| B | 78.5 mm | ok | none | 0.11 mm | 0.23 mm | 68.5° |
| B | 76 mm | ok | none | 0.12 mm | 0.23 mm | 68.2° |

The highest J5 over the whole plan is set by the clip's carry at 88 mm, so it barely changes. The motor's own hover
is where the lower height helps.

    python monday/iterations/motor-travel/travel.py      # from bom/station-concept/, about 1 min
