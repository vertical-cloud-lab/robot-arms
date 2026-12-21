# The motor's leads: which way round it lies in the cradle (#94)

**On Monday:**

- **Lay the motor in its cradle with the shaft toward the low stop, and the leads coming out of the side away from
  the arm.** Not up, not down, not toward the arm.
- **Lay the leads straight out from that side, flat on the table, away from the arm.** Don't run them over the
  motor, under it or round the stops.
- **When teaching `motor_pick`, centre the sleeves along the motor, or keep them up to 1 mm toward the shaft.**
  Centred, a sleeve's back edge is 1.4 mm from the leads' grommet.
- **If `g` reads about 66 mm instead of about 63, a sleeve is on the grommet.** Open, move 2 mm toward the shaft
  and grip again.

![The motor in its cradle from above and from the leads' side, with the sleeves closed on it](lead.png)

## Why

- **The leads come out of a side face, not the back.** The 11HS18-0674S's four leads leave one side face near the
  back end, through a grommet.
  - The grommet is 12 mm tall, 5 mm long and stands 3 mm proud. It sits 1.9–6.9 mm from the back face.
  - That comes from the vendor's STEP, which `doser_dfa.py` and the MuJoCo cell also use.
  - The plate's design puts the leads out of the side that faces the plate's −x. Its checks keep room for the
    grommet there (`doser_dfa.checks`, "lead exit").
  - Until now, Monday's plan only said which way the shaft points, not which side the leads come out of.
- **The arm only turns the motor about the vertical.** Every pose points straight down. So the side the leads leave
  from in the cradle is the side they leave from in the plate.
- **The body is square, so it can lie in the cradle four ways round its axis.**
  [`lead.py`](lead.py) checks each way against the changed plate (`doser_dfa.plate_dfa`, seated and on its way
  straight down into the slot), the clip, the cradle (`fixtures.motor_cradle`), and the sleeves closed on the
  motor. The results are in [`lead.json`](lead.json).

| Leads | Plate, seated and on the way down | Cradle | Sleeves closed on the motor | Verdict |
| --- | --- | --- | --- | --- |
| **Out of the side away from the arm** (as `doser_dfa.py` draws it) | clear | clear | clear by 1.4 mm along the motor | **Use this** |
| Out of the side toward the arm | clear | clear | clear by 1.4 mm | Fits, but the leads trail under the arm and across the deck |
| Up | clear | clear | clear | Fits, but 20 mm of stiff lead stands up beside the sleeves, and the rest flops where the clip comes down |
| Down | the 20 mm wire stubs push into the plate (11 mm³) | **the motor sits on its grommet** (99 mm³ into the back support), 3 mm high at the back | – | No |

- **On every deck, the side the plate expects points away from the arm.** Below, "away" is the share of the leads'
  direction that points away from the arm's base, from 1 (straight away) to −1 (straight at it).

  | Deck | In the cradle | In the plate |
  | --- | --- | --- |
  | C | 41.6°, 0.94 away | 41.0°, 1.00 away |
  | A | 47.7°, 0.94 away | 330.0°, 0.48 away |
  | B | 34.8°, 0.86 away | 63.0°, 0.93 away |

  Angles are measured from the arm's x axis, from `layout/deck-*.json`. So "away from the arm" is the same rule on
  every deck, and the person setting out the cradle can see it.
- **The sleeves come within 1.4 mm of the grommet.** The 28 mm sleeves close on the motor's middle 28 mm. The
  grommet starts 1.4 mm past their back edge, at the height they hold the motor (20–32 mm up, against the sleeves'
  17.6 mm and up).
  - Taught more than 1.4 mm toward the back, the sleeve on that side closes on the grommet. The fingers stop
    3 mm wide: about 65.9 mm, not 62.9. The motor is pushed 1.5 mm sideways, until it meets the cradle's lip
    1 mm off its side.
  - A run then stops before lifting if its grip differs from the taught one by more than 1.5 mm. But a pick
    *taught* on the grommet would be repeated faithfully, so check the reading when teaching. PR #115's teach mode
    now warns when a grip comes out more than 1.5 mm wider than the motor, and a run refuses such a taught pick.
  - Keeping the sleeves up to 1 mm toward the shaft costs nothing. Their front edges are then 7.3 mm from the
    motor's front face, still on the body. The let-go is taught by where the motor is, not where the TCP is, so
    nothing else changes.
- **What the leads do on the way.** Carried at 76 mm, the leads leave the motor about 78 mm up and hang to the
  table on the side away from the arm.
  - On deck C the motor moves about 120 mm from the cradle to the plate, so the free part of the lead drags behind
    it. Their 500 mm is enough slack (`full-build-plan.md`, 4i).
  - Watch them in `--until grip` and `--until release`. If they catch on something, tape the lead's free end to the
    table about 20 cm out from the cradle and the plate, on the side away from the arm, with the lead loose in
    between.
  - Their pull on the motor is a few grams against its 180 g and the grip's 24 N a side. Don't plug them in: nothing
    on Monday runs the motor.

## Run it

```bash
MUJOCO_GL=egl python monday/iterations/motor-lead/lead.py            # lead.json and lead.png (about a minute)
MUJOCO_GL=egl python monday/iterations/motor-lead/lead.py --figure   # only redraw lead.png
```
