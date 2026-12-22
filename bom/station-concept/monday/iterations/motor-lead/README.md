# The motor's leads: which way round it lies in the cradle (#94)

**On Monday:**

- **Lay the motor in its cradle with the shaft toward the low stop, and the leads coming out of the side away from
  the arm.** Not up, not down, not toward the arm.
- **Lay the leads flat on the table, away from the arm, curving toward the template's top edge past the auger
  holder's hatched box.** Straight out of the grommet they run into the auger holder about 10 cm from the cradle, on
  every deck ([below](#the-auger-holder)). Don't run them over the motor, under it, round the stops, or over the
  nest and the plate. Laid that way on deck C, MuJoCo's lead touches nothing but the table in either step
  ([below](#the-whole-lead-in-mujoco-cablepy)).
- **Leave the leads loose. Don't tape them down where they lie.** On its way to the plate the motor ends up 5–20 cm
  further from the tape, and the lead, pulled taut, drags it off its seat ([below](#taping-the-lead-down)).
- **Never leads up.** In MuJoCo a stiff lead standing up from the motor ends up under the clip, which stops 3.5 mm
  high.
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
  - Watch them in `--until grip` and `--until release`. If they catch on something, move that thing rather than
    tape the lead. If it has to be taped, tape it at least 20 cm out, on the side away from the arm, with at least
    25 cm of lead lying loose between the motor and the tape ([below](#taping-the-lead-down)).
  - Their pull on the motor is a few grams against its 180 g and the grip's 24 N a side: in MuJoCo, at most 0.06 N
    on deck C and 0.3 N on A ([below](#the-whole-lead-in-mujoco-cablepy)). Don't plug them in: nothing on Monday
    runs the motor.

## The whole lead in MuJoCo ([`cable.py`](cable.py))

lead.py checks the grommet. This checks the 500 mm of lead hanging from it, through both of Monday's steps.

- **The run.** Each deck's whole plan in [`cell.py`](../../cell.py): the motor from its cradle into the plate,
  carried at PR #115's 76 mm, then the clip onto the wall. Each runs once without a lead, then with one.
- **The lead.** 20 capsules of 25 mm on sprung ball joints, 4.5 g in all (four AWG26 leads, drawn as one 2.2 mm
  bundle). Nobody has measured how stiff it is, so every case runs twice:
  - **loose,** EI 1e-5 N m²: it droops within a couple of centimetres;
  - **stiff,** EI 1e-4 N m²: about 10 cm sticks out before it droops, as when the four leads' copper bends as one.

  To tell which the real lead is, hold the motor with the grommet level and watch the lead leave it. If it bends
  down within 2–3 cm, read the loose column. If most of the first 10 cm stays out, read the stiff one.
- **Set-up.** The plate goes in the nest first. The lead then starts straight out of the grommet, level, and falls
  onto whatever is below it before the arm moves.

![The lead through the motor step and the clip step: on deck C the template's way and leads up, on deck B leads toward the arm](cable.png)

What the lead touched besides the table. "Seats" means the motor and the clip ended within 0.05 mm and 0.05° of
where they end with no lead.

| Deck | Leads | Loose lead | Stiff lead |
|---|---|---|---|
| **C** | **away from the arm (the template)** | **nothing; seats; pulls the motor at most 0.06 N** | **nothing; seats; 0.05 N** |
| C | toward the arm | lies over the nest and the plate, brushes a sleeve (0.6 mm); seats; 0.22 N | rests on the nest; seats |
| C | up | brushes a sleeve (0.5 mm); seats | **caught between a sleeve and the clip: the clip stops 3.5 mm high, turned 6.5°**; the motor is 0.6 mm off; 1.3 N |
| A | away (the template) | brushes a sleeve (0.8 mm), drags over the plate and the nest; seats; 0.30 N | brushes a sleeve (0.4 mm); seats |
| A | toward the arm | brushes a sleeve, the plate and the nest; seats | nothing; seats |
| A | up | presses on a sleeve (1.9 mm), lies on the plate and the nest; seats | presses on a sleeve (3.3 mm); seats |
| B | away (the template) | brushes a sleeve (0.2 mm); seats | nothing; seats |
| B | toward the arm | runs into the plate (so laid over it); brushes a sleeve; seats; 0.50 N | **the motor ends 4.7 mm off its seat, turned 11°, and the clip 2.4 mm off, turned 13°** |
| B | up | touches a sleeve; seats | presses on a sleeve (1.6 mm); seats; 1.3 N |

The millimetres are how far MuJoCo let the lead into the other part. They measure how hard the lead was pressed,
not a real overlap.

- **The template's way is clean on deck C.** The lead touches nothing but the table. The motor and the clip end
  within 0.02 mm of where they end without a lead. It pulls on the motor with at most 0.06 N, 3 % of the motor's
  weight.
- **On A and B the same lay brushes a sleeve beside the grommet,** with the loose lead. The motor turns on its way
  to the plate, 78° on A and 28° on B. On A the lead then drags across the plate and the nest. Neither changes how
  anything seats.
- **Leads up is the one to avoid.** The stiff lead stands up beside a sleeve. On deck C it gets between the sleeve
  and the clip as the clip goes on: the clip stops 3.5 mm high, and the lead pulls the motor with 1.3 N, 73 % of
  its weight. The loose lead flops over and does no harm.
- **Leads toward the arm lie across the nest and the plate.** On deck B, straight out from the grommet runs into the
  plate, so the lead is laid up and over it. With the stiff lead the motor ended 4.7 mm off its seat. That lead
  starts 1–2 mm into the plate, even laid over it, so trust the direction more than the size.
- **Left out:**
  - the lead's set from the reel (here it is straight when unloaded);
  - its four wires being separate;
  - whatever is on its end (nothing is added);
  - the cradle's walls (cell.py's holder is a flat pad);
  - animate_station's lidded part boxes (scenery nothing collides with, hidden in the figure).

### Taping the lead down

The same runs on the template's way, with the lead taped to the table: either where it lies, 150, 250 or 350 mm
along it, or 350 or 475 mm along it after bringing that point 150 or 250 mm back toward the motor, so that much
lead lies loose in between ([`cable_tape.json`](cable_tape.json)).

| Deck | The motor ends up further from the tape by | Taped where it lies | 15 cm loose | 25 cm loose |
|---|---|---|---|---|
| C | about 8 cm | **pulls 2.8–3.4 N, more than the motor weighs: the motor ends 0.4–0.7 mm off its seat and turned up to 1.7°, the clip 1.7–1.9 mm off** | 0.03 N; both seat | 0.03 N; both seat |
| A | about 20 cm | **pulls the motor out of the plate or stops the run (150 mm), or MuJoCo blows up (250 and 350 mm)** | taut by the end: 4–12 N, the lead pressed into a sleeve, the motor turned 0.5° | 0.2–0.35 N; seats |
| B | about 5 cm | **pulls 1.3–2.3 N: the motor turned 0.3–0.5°, the clip up to 0.9 mm off** | 0.03 N; seats | 0.03 N; seats |

- **Taped where it lies, the lead has no slack.** The tape is out along the lead, on the side away from the arm,
  and the plate isn't, so the motor moves away from the tape on its way there. The lead goes taut and pulls it off
  its seat on every deck.
- **25 cm loose is enough on every deck; 15 cm is not, on A,** where the motor ends about 20 cm further from the
  tape.
- **Untaped is simplest:** laid flat away from the arm, it pulls with at most 0.06 N on C and 0.3 N on A.

### The auger holder

The runs above let the lead pass through the keep-out boxes, which in `cell.py` stop only the arm. But the auger
holder's box is a real block on the table, 80 mm tall, and the lead straight out of the grommet runs into it about
10 cm from the cradle on every deck. So the template's way ran again with the boxes solid to the lead, laid either
straight (where it hits the holder, it is laid over it) or curved over its 2nd to 4th joints to head up the
template (+y, 95°) past the holder's corner ([`cable_auger.json`](cable_auger.json)).

| Deck | Laid straight | Curved toward the template's top edge |
|---|---|---|
| C | drapes over the holder; pulls 0.1–0.25 N; seats | loose: touches nothing; stiff: brushes the holder's corner (0.25 mm); at most 0.05 N; seats |
| A | swept into the holder by the motor's turn, and over the plate and the nest; 0.17–0.32 N; seats | loose: misses the holder but drags over the plate and the nest; stiff: swept into the holder; at most 0.36 N; seats |
| B | drapes over the holder; 0.09–0.19 N; seats | touches nothing; 0.03 N; seats |

- **Everything seats either way,** so the holder isn't a risk to the motor's seat in MuJoCo. It is a smooth box
  there, though, and the real holder has edges a lead can catch on. Curving the lead past it keeps the lead off it
  on C and B.
- **On deck A the motor turns 78° on its way,** which sweeps the lead toward the holder however it was laid. Watch
  it in `--until grip`.

## Run it

```bash
MUJOCO_GL=egl python monday/iterations/motor-lead/lead.py            # lead.json and lead.png (about a minute)
MUJOCO_GL=egl python monday/iterations/motor-lead/lead.py --figure   # only redraw lead.png
MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py           # cable.json and cable.png (about 5 min)
MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py C         # one deck, printed only
MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py --figure  # only the three runs cable.png shows
MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py --tape    # the lead taped down: cable_tape.json (about 9 min)
MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py --auger   # the auger holder solid: cable_auger.json (about 3 min)
```
