# Prototyping cell concept: the PiPER building powder dosers (#94)

![PiPER prototyping cell, concept animation: the changed plate, no screws](station_concept.gif)

An animated sketch of the idea in [#94](https://github.com/vertical-cloud-lab/robot-arms/issues/94):
hand tools, fasteners and parts kept within reach of the arm, applied to
[building the 25 powder dosers](https://github.com/vertical-cloud-lab/powder-doser/issues/181).
In a MuJoCo physics simulation, the arm does one stepper sub-assembly for doser 8 of 25. The
doser's mounting plate is [changed](#the-change-to-the-doser-a-stepper-the-arm-fits-without-tools)
so that the arm can fit the stepper without screws or tools:

1. A printed mounting plate goes from the print tray to a printed nest, gripped by its motor wall
   beside the new slot.
2. A NEMA-11, its pinion already on, comes out of its bin and goes straight down into a cradle on
   the plate, its boss down a slot that used to be the 22 mm bore.
3. A printed clip comes off its rack. Held by its tab with its legs just over the wall's top, it is
   let go: the fingers ease open 0.5 mm a side, and it drops onto the wall between them, which keep
   it upright while its lead-ins centre it. The fingers' ends then press it home: its legs snap into
   grooves in the wall, and its tongue holds the motor's front end down.
4. The sub-assembly goes to the outbox, carried by its motor, and the count goes to 8 / 25.
5. The wrist HQ camera reads the tag on each lidded part box. M3 × 20 is now under its reorder
   point, so a reorder draft appears for a person to check and submit.

The closing card compares this with the earlier version of the cell, which screwed the motor on
([`station_concept_screws.gif`](station_concept_screws.gif), [below](#the-earlier-cell-four-screws-and-a-bit-ratchet)).

| The same sub-assembly | Now: 4 screws | Changed: drop in, clip on |
|---|---|---|
| Parts | plate, motor, 4 × M2.5 × 8 | plate, motor, printed clip |
| Arm steps | 7 | 4 |
| Screws driven | 4, in 160 ratchet strokes | none |
| Hand tools | bit ratchet | none |
| Printed fixtures | nest, 3 saddles and their rack, ratchet holster and sleeve, screw comb (8 parts) | nest, clip rack (2 parts) |
| Arm time at the plan's speeds | 195 s, 154 s of it on the screws | 29.7 s |

The arm times are the sums of the planned move times. The GIFs play them 1.35 times faster, and
speed up the screw strokes further: all of them on screws 2 to 4, and screw 1's after its first
three.

## The change to the doser: a stepper the arm fits without tools

![The plate now, the changed plate, and how its parts go in](dfa/plate_before_after.png)

Four screws through a wall, driven from the side, are the hardest thing in the sub-assembly for
the arm. The PiPER can't spin a driver (J6 turns 235°), so the earlier cell worked a bit ratchet
40° a stroke. It needed a saddle to hold the motor up until the screws were in, and a holster,
sleeve and comb for the ratchet and screws. All of that comes from how the motor is fastened, not
from anything the doser needs. So the plate changes, and the motor goes in from above, the one
direction the arm is good at.

[`doser_dfa.py`](doser_dfa.py) makes the changes in CadQuery to powder-doser's own
[one-piece plate STEP](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/print-files/mounting-plate-one-piece.step),
from the numbers in `animate_station.py`, so the part and the simulation agree. It writes
[`dfa/`](dfa):

| File | What it is |
|---|---|
| [`mounting-plate-dfa.step`](dfa/mounting-plate-dfa.step), [`.stl`](dfa/mounting-plate-dfa.stl) | The changed plate, in the original STEP's frame |
| [`motor-clip.step`](dfa/motor-clip.step), [`.stl`](dfa/motor-clip.stl) | The clip, where it sits on the plate |
| [`motor-clip-print.stl`](dfa/motor-clip-print.stl) | The clip on its side, the way it prints: its pinion-side face on the bed (334 mm²), so its legs flex in the plane of the layers. The only overhangs are where the tongue's two ends start: flat corners 3.1 mm long, 3.7 mm wide tapering to 2.2 mm (9.2 mm² each), held along two adjacent sides by the cap and the plug, their outer end and lower edge free. They are cantilevered, not bridged ([risks](#risks-to-check-on-the-first-printed-one)) |
| [`wall-test-print.step`](dfa/wall-test-print.step), [`.stl`](dfa/wall-test-print.stl) | A test print: the changed plate's motor wall, slot, rails, lip and stop, on the slab under them (23 cm³, against the plate's 98.5 cm³). Print it and a clip, flat as the plate prints, and fit a motor, to check the slot, the cradle and the snap before printing a whole plate. The STEP is in the plate's frame |
| [`checks.json`](dfa/checks.json) | The fit checks below |

### What changes

| Change | What it does |
|---|---|
| **The 22 mm bore opens upward into a 22.3 mm slot**, with a lead-in 2 mm a side and 4 mm deep at the top, and a 0.5 mm counterbore on the motor's side for the fillet at the root of its boss | The motor goes in from above, its boss down the slot. The bore's lower half keeps its shape, 0.15 mm larger in radius |
| **Two rails under the motor**, the outer one with a 3.9 mm lip | Hold the motor at the bore's height, so the slot never carries its weight |
| **The outer rail runs on 6.5 mm past the plate's back edge, to a stop 0.7 mm behind the motor**, over a 45° underside that prints without supports | Stops the motor sliding back out of the slot. It can move 0.7 mm, and its 1.5 mm boss keeps 0.8 mm in the slot |
| **A printed clip, pressed on from above**: a cap over the wall's top with a plug that fills the lead-in, a tongue 0.1 mm over the motor's front end and 1 mm past its sides, a grip tab, and a 14 mm leg on each side whose barb snaps into a groove in a channel on the wall's outer face | Closes the slot again, holds the motor down against the gear's lift, and gives the arm a tab to carry it by |
| **The legs' channels and grooves stop 1 mm short of the wall's back face**, and the legs 0.1 mm short of that | Keeps the clip on the wall. With the channels open at both ends, nothing but friction held it there, and [the clip check](#pressing-the-clip-on-and-keeping-it-on) found a 30° tilt slides it off in 0.08 s |
| **45° lead-ins: 1 mm across the top of each closed end and along the wall's top edge over each channel, and 0.8 mm on the tongue's lower front edge.** The tongue's ends reach 2.0 mm past the slot's own lead-in, so its lead-in lands on the wall's flat top | The fingers let go of the clip just over the wall, and the lead-ins centre it as it drops between them and as they press it on. With friction 0.35 it goes on from up to 1.0 mm off sideways and 0.5 mm either way along the motor's axis, or both at once ([where it works](#where-the-arm-can-let-go-of-the-clip)). Without the lead-ins the arm would have to put it down within 0.1 mm sideways and toward the motor, and dead on toward the pinion |
| **The upper two motor holes are filled**, since the slot runs through them. The lower two stay | Two M2.5s can still go in from the pinion side if the clip proves not to be enough |
| **The motor comes with its pinion on** | Only the screw heads forced the pinion on last. A person or a press puts it on before the motor goes in the bin |

The plate gains 6.8 cm³ of solid (98.5 cm³ against 91.7 cm³, 7 %), and the clip is 4.0 cm³.

### Why the doser works as before

- **The gear mesh keeps its centre distance.** The auger's axis is 32 mm beside the motor's, at
  the same height, so the line of centres is horizontal. The slot's side walls set the centre
  distance, just as the bore did. The gear's separating force always pushes the pinion away from
  the gear, which puts the boss against the slot's outer wall. The motor's front end can rise
  0.3 mm before the tongue stops it (0.1 mm under the tongue, and the barbs' 0.2 mm of play in their
  grooves), which lifts the pinion, further out, about 0.45 mm. That is across the line of centres,
  so it changes the centre distance by 0.003 mm.
- **What the slot can add is clearance.** At 22.3 mm it lets the boss sit up to 0.15 mm further
  from the gear than a 22.0 mm bore would (0.12 mm under full load in the stability check), about
  0.1 mm more backlash at the teeth. That matters only if the auger reverses. Printed slots come
  out undersize, so print the [test piece](dfa/wall-test-print.stl) and tune `SLOT_W` before the
  plate.
- **The motor can't turn on its axis.** Its square body sits flat on the two rails, with the tongue
  over its front end. Sideways, the boss in the slot holds its front end. The outer rail's lip
  stops its back end moving one way, and only friction on the rails stops it moving the other. Under
  the gear's full load in the stability check, the motor turned 0.5° in all.
- **The tongue takes the gear's lift.** The 11HS18-0674S holds 10 N·cm, so the most the pinion can
  pass is 10 N tangential and 3.6 N separating at its 10 mm pitch radius. Without the clip, that
  lifts the pinion beside the gear until its teeth skip ([check below](#stability-check)).
- **The gears stay in face contact.** The 0.7 mm of play along the axis leaves at least 6.4 mm of
  the 8 mm-wide pinion on the 44T gear.

### Checks

From [`dfa/checks.json`](dfa/checks.json), with the motor from the
[11HS18-0674S STEP](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/hardware/vendor-files/stepperonline-11hs18-0674s/cad/11HS18-0674S.STEP)
in powder-doser's BOM, placed as in the #193 assembly (lead out of the side away from the auger):

- **Nothing overlaps.** The motor, the changed plate, the clip and the pinion meet with 0 mm³ of
  overlap. So do the clip and the auger's 25 mm tube with its 44T gear, the rails and the tube,
  and the rails and the rear C-clip's foot.
- **The way in is clear on the changed plate, and only there.** The motor's body, boss, shaft,
  pinion and lead exit, each swept straight up from its seat, cross the changed plate by 0 mm³.
  On the original plate the boss crosses the wall by 304 mm³ and the shaft by 216 mm³.
- **Clearances:** the pinion is 2.0 mm from the tap-collar base, and the clip's inner leg is 1.6 mm
  from the auger's tube.
- **The clip's legs** are 14 × 1.2 × 4.9 mm cantilevers that spread 0.6 mm over the wall. In PETG
  (E ≈ 2 GPa), with the wall pushing where the barb is, 12.85 mm down the leg, that takes 1.2 N a
  leg and strains the leg's root 0.65 %. [The clip check](#pressing-the-clip-on-and-keeping-it-on)
  simulates the whole press: 4.6 N at the peak with friction 0.35, and 6.9 N with 0.5.

### Stability check

![The motor in its cradle: no clip, level; no clip, with the gear's load; clip on, loaded, tilted 30°](stability_check.gif)

[`stability_check.gif`](stability_check.gif) releases the motor in its cradle 0.3 mm up, as the
arm does, with the plate held as the doser holds it, and runs 2.5 s of physics three times
([`stability_check.json`](stability_check.json) has the numbers):

| Case | After 2.5 s | Result |
|---|---|---|
| No clip, level | the motor moved 0.01 mm | Stays on its rails. No saddle needed |
| No clip, the gear's worst load on the pinion (10 N up, 3.6 N away from the gear, for as long as the teeth still mesh) | the pinion rose 8.1 mm beside the gear and moved 0.6 mm away from it, which together grew the centre distance 1.6 mm; the motor turned 7.7° | The teeth skip: 0.4 mm of their 2 mm working depth is left. This is what the clip is for |
| Clip on, the same load, the doser tilted 30° with the motor's end down | the motor slid 0.7 mm back to its stop; the pinion rose 0.45 mm and moved 0.11 mm away from the gear, so the centre distance grew 0.12 mm (0.24 mm at most on the way) | Stays in mesh. The rise is across the line of centres, so it adds almost nothing to the centre distance |

Rising alone doesn't unmesh the gears. With the line of centres level, the pinion can rise a long
way beside the gear before the centre distance grows much, and its teeth come out only as it grows.
So the load fades out as the centre distance grows from 1.25 mm to 2 mm, and a case counts as
skipping once it has grown past 1.25 mm at any point.

The clip counts as part of the plate in this check, as it is once it has snapped on. It sits
0.2 mm up, at the top of its barbs' play in their grooves, so the motor's front end has 0.3 mm to
rise before the tongue stops it. [The clip check](#pressing-the-clip-on-and-keeping-it-on) has the
clip free, with its legs flexing, under the same load and tilt: it holds.

### Pressing the clip on, and keeping it on

![The clip pressed on, pulled straight up and left on a tilted wall; let go centred, in the open and between eased fingers; and let go off-centre toward the motor and sideways, then pressed on by the fingers' ends, in MuJoCo with its legs flexing](dfa/clip_press.gif)

In the station's animation the clip's settling and its snap are welds. [`clip_press.py`](clip_press.py)
simulates them, on the clip and the wall's top alone. Each leg is a rigid bar on a sprung hinge at
its root, as stiff as the real 14 × 1.2 × 4.9 mm PETG cantilever where the barb touches the wall
(3EI/a, with a = 12.85 mm). The barbs, channels, grooves and lead-ins, and the wall's top with the
slot's own lead-in, are the CAD's shapes, with a 0.15 mm radius on each barb's tip. MuJoCo's noslip
solver holds static friction, so a barb that friction should hold doesn't creep: without it, a
steady 35 N pull crept the barbs out in 1.5 s. The numbers are in
[`dfa/clip_press.json`](dfa/clip_press.json).

![Press force against height for PETG and PLA; pulling it off, with friction and without; the clip let go off toward the motor, the pinion and sideways, with and without the lead-ins; the tilt test before and after the channels were closed; and how far the clip turns when it's let go in the open or between eased fingers](dfa/clip_checks.png)

| Test | Result |
|---|---|
| **Press**: a stiff servo drives the clip down at 10 mm/s, as the arm presses it | PETG: 4.6 N at the peak, as the barbs' slopes ride over the chamfers on the wall's top edges (3.2 to 6.9 N for friction 0.2 to 0.5), then 1.0 N to drag the barbs down the channels. The legs snap back 0.19 mm above the seat. PLA: 8.1 N at the peak. The wedge formula gives 4.2 N and 0.84 N for PETG. The simulation's peak is higher because the barb's slope tilts as the leg bends, and its drag because the tilted barb's corner rides the channel floor |
| **Pull**: the cap pulled straight up until it lets go, or to 60 N | With friction 0.35 it held at 60 N, only 0.2 mm up (the barbs' play), with the legs not spread at all. With none it let go at 24 N: the barbs' flat tops tilt as the legs bend, and the grooves' top corners push them out. A steady pull, held for 1.5 s, finds where friction stops holding: with 0.1, 60 N didn't move the barbs at all; with 0.08, 35 N crept them out 0.03 mm every 0.5 s |
| **Gear load**: the free clip on the wall, the motor pitching about its back end on the rails, the gear's worst load on the pinion, the doser tilted 30°, for 2 s | The tongue carries 12.0 N and the barbs 12.8 N. The clip rose 0.2 mm, to the top of its play, and the legs spread 0.002 mm of the 0.6 mm that would let it go (0.25 mm with no friction at all) |
| **Let go, centred**: held by its tab with its legs 0.1 mm over the wall, then let go, free to fall, slide, tip and roll. Either the fingers open wide, or they ease off its 6 mm tab 0.5 mm a side | In the open it tipped over onto the motor, 130° within 0.2 s. Half the clip is its tongue, so its centre of mass is 2.9 mm behind the barbs it lands on. Between the eased fingers it dropped 1.2 mm onto the chamfers and turned only 1.2°. Then the fingers came down at 10 mm/s. The one on the motor side landed on the tongue (the other is in front of the clip, over nothing) and pressed the clip home at 5.9 N |
| **Let go off-centre**: the fingers 0.5 mm toward the motor, 0.5 mm toward the pinion or 1.0 mm sideways, then eased and pressed the same way | Without the lead-ins it stuck, the fingers at their 20 N limit: 14.0 mm up with its legs on the closed ends, or 4.0 mm up with its tongue on the wall's top. Sideways, a leg's end landed on the wall's top and the clip rolled off. With the lead-ins it went on every time, at 5.8 to 6.6 N. It also went on from 1.0 mm sideways together with 0.5 mm either way. From 0.6 mm either way along the axis it sticks at the 20 N limit. Toward the motor, the press pitches it 3.9° and its legs jam on the channels' closed ends, with the tongue on the wall's top; no finger is touching the tab by then. Toward the pinion, the tongue's lead-in lands on the wall's top. From 1.1 mm sideways it rolls off the wall: the fingers hold the tab only across its thickness, so nothing stops it rolling sideways |
| **Friction** ([map below](#where-the-arm-can-let-go-of-the-clip)) | The finger that presses is behind the barbs, so it pitches the clip, and the press depends on friction. Toward the pinion, the tongue's lead-in has to slide the clip toward the motor under that finger. With friction 0.5 on the wall, even 0.2 mm toward the pinion stuck, 3.2 mm up. With 0.35, the 0.5 mm case went on with 0.35 on the fingers, but stuck at the 20 N limit with 0.2 (4.1 mm up, having slid on to 0.65 mm toward the pinion) and with 0.45 (3.3 mm up). A simple wedge, (1 − μ)/(1 + μ) for friction μ on the wall against the fingers' friction, would have let both go on, so smoother fingers aren't safer. Centred, it went on at 3.2 N with friction 0.2 on the wall and the fingers, at 10.1 N with 0.5 on the wall and 0.2 on the fingers, and at 7.2 N with 0.5 on the wall and grippy fingers (0.8) |
| **Tilted 30°, motor idle**: the free clip on the wall, nothing pushing on it | With the channels open at the back, as first designed, the clip slid off the wall toward the motor in 0.08 s (0.14 s at friction 0.5). With them closed 1 mm short of the back face, it moved its 0.1 mm of play and stopped |

The tilt row is why the channels now stop short of the wall's back face. The barbs sit loose in
their grooves. The tongue's front face, against the wall's back face, stops the clip moving toward
the pinion but not toward the motor. So only the clip's own 5 g held it on, and a tilt or the
motor's vibration would have walked it off. With the channels closed, and only 0.1 mm of room
either side of the legs, the arm would have to put the clip down within 0.1 mm sideways and toward
the motor, and dead on toward the pinion. The lead-ins widen that to 1.0 mm sideways and 0.5 mm
along the axis, at friction 0.35.

#### Where the arm can let go of the clip

![Where the arm can let go of the clip and it still goes on: 15 places, at friction 0.2, 0.35 and 0.5 on the wall](dfa/clip_window.png)

The map lets go of the clip from 15 places, up to 1.0 mm sideways and 0.5 mm either way along the
motor's axis, at three frictions between the clip and the wall, with 0.35 on the fingers:

- **Friction 0.35:** it went on from all 15, at 5.4 to 6.6 N.
- **Friction 0.2:** 11 of 15, at 2.2 to 3.2 N. From 1.0 mm sideways it rolled off the wall, unless
  it was also 0.25 or 0.5 mm toward the motor, and from 0.5 mm sideways and 0.25 mm toward the
  motor it stuck 4.2 mm up.
- **Friction 0.5:** 7 of 15, at 12.3 to 17.0 N. Every place toward the pinion stuck, 3.2 to 3.5 mm
  up with the tongue's lead-in on the wall's top, and so did two of the three 0.25 mm toward the
  motor.

So at friction 0.35 the let-go works anywhere in the window, but it doesn't cope with the whole
range of friction between printed parts, and its failures don't follow a simple pattern that
aiming could avoid. Its weak points are the press, which comes from the one finger behind the
barbs, and the roll, which nothing stops. `clip_press.py --prongs` tries printed fingertips with a
prong at each finger's end, 5.5 mm wide, that reaches over the cap beside the tab, so that the
fingers press the clip over its barbs as well. It retried six failures, at all three frictions
and with friction 0.45 on the fingers. With prongs, four of them went on, at 2.3 to 11.6 N
([`clip_prongs.json`](dfa/clip_prongs.json)). The two that still stuck were 0.5 mm toward the
pinion. A seventh, with friction 0.8 on the fingers, goes on without prongs now that the fingers
press past seated. Prongs that reach 6.5 mm in from each fingertip would hit the motor and the plate when the
same fingers pick those up, though, so they would mean a second pair of fingertips and a tool
change. That is why the plan doesn't use them yet.

![The same map with the tongue 0.5 mm behind the wall's back face](dfa/clip_gap.png)

A change to the clip alone looks more useful. The press tips the clip a few degrees toward the
motor, which swings the tongue's lower front edge onto the wall's top, and at friction 0.5 that is
where it sticks. `clip_press.py --tongue-gap` sets the tongue's front face 0.5 mm behind the wall's
back face, with the cap reaching back over the gap, and runs the same map
([`clip_gap.json`](dfa/clip_gap.json)):

- **Friction 0.35:** all 15 still went on, at 2.5 to 5.8 N.
- **Friction 0.2:** 12 of 15, at 1.7 to 3.2 N: only the three roll-offs from 1.0 mm sideways remain.
- **Friction 0.5:** all 15 went on, at 3.6 to 12.2 N. With the tongue off the wall the clip tips
  further under the finger, so toward the motor it needs the fingers to press past seated: with
  their target only 0.1 mm past it, as first run, those six stalled 0.3 mm up.

So with the gap, the let-go works anywhere in the window, 1.0 mm across the wall and 0.5 mm either
way along it, at friction 0.35 and 0.5, and at 0.2 everywhere but 1.0 mm sideways, where nothing
stops the roll. That makes it the first change to try. It isn't in the plan yet: the seated clip
would have 0.5 mm of play toward the pinion, and the CAD, the stability check and the rest of the
clip check haven't been run with it.

What the clip check leaves out:

- **The leg bends along its length.** The model's bar only pivots at its root. Pushed at the barb,
  the two deflect the same, but the real leg's end turns 1.5 times as far (Fa²/2EI against
  Fa²/3EI), and under a moment, as in the pull, it deflects 1.5 times as far too. So the real barb
  tilts more. The press peak would be a little higher, and with no friction the pull-off would be
  lower and the gear load's spread 0.37 mm in place of 0.25 mm. With friction of 0.1 or more the
  barbs don't move, so those results stand. The tension in the leg stiffens it, which works the
  other way.
- **Friction between printed parts** runs from about 0.2 to 0.5, so the press and the let-go are
  run at 0.2, 0.35 and 0.5, and the pull down to none.
- **How deep the fingers press.** They press on to 0.6 mm past seated, and the force given for a
  let-go is the most before the barbs snap in. The press is a stiff spring toward its target (0.05 mm
  of lag a newton). With the target only 0.1 mm past seated, as first run, eight let-go runs stopped
  0.3 to 0.8 mm up at 5.6 to 12.8 N, under the 20 N limit: pressed behind the barbs, the clip pitches
  under the finger, and the finger ran out of travel before the barbs snapped in. Pressed 0.5 mm
  deeper, seven of them went on. The eighth, 0.6 mm toward the motor, then jammed at 20 N. So the
  real arm should press past the snap, to a depth or until the force drops, not stop at the seated
  height.
- **The fingers are two rigid plates**, 10 mm wide and 3 mm thick, that ease open and then press
  straight down, and the arm doesn't give. The PiPER's real fingers, and what their ends are made
  of, set the friction on the clip.
- **The model clip is 4.4 g.** The plug is only drawn, so the real clip is about 5.1 g, with its
  centre of mass about 4.1 mm behind the wall's middle where the model's is 4.8 mm. That is still
  behind the barbs, so it still tips in the open.

### Risks to check on the first printed one

- **Creep.** Under the gear's worst load the clip's barbs carry about 13 N (15 N with no friction),
  next to a motor that runs warm, so print it in PETG, not PLA.
- **The barbs' catch.** Its flat faces hold by friction as well as by shape. Friction of 0.1 holds
  them under a steady 60 N pull, and at 0.08 they creep out (printed PETG on PETG is about 0.2 to
  0.5). With none at all, a 24 N pull would spread the legs off it. A catch that hooks under (its
  face tilted down toward the wall) wouldn't need friction. In the plate, which prints standing up,
  that face would start as an unsupported edge, which is why it is flat here.
- **Buzz.** The motor sits in its cradle with small clearances (0.2 mm at the lip, and 0.3 mm under
  the tongue with the barbs' play), so it may rattle at some step rates. If it does, a strip of foam
  tape under the tongue takes up the gap; so would lowering `CLIP_TOP` into a slight preload, at the
  cost of more creep.
- **The Base.** The outer rail's extension and its stop hang 6.5 mm past the plate's back edge, from
  3.5 mm above the plate's underside. The Base isn't in this model, so check that the plate still
  tilts clear of it.
- **Estimated neighbours.** The rear C-clip's foot and the tap-collar base are estimated from their
  holes. Fit a motor to a printed plate before the base goes on.
- **Tolerances.** The slot, the rails' lip and the clip's barbs are designed to the nominal sizes
  above. Print [`wall-test-print.stl`](dfa/wall-test-print.stl) and a clip first.
- **Placing the clip is the least settled step.** Let go in the open, the clip tips over, so the
  fingers only ease off it, with its legs just over the wall. With friction 0.35 it then goes on
  from up to 1.0 mm sideways and 0.5 mm either way along the motor's axis. But the one finger that
  presses lands on the tongue, behind the barbs, and the fingers don't stop it rolling sideways, so
  at friction 0.2 or 0.5 on the wall some of those places fail ([map](#where-the-arm-can-let-go-of-the-clip)).
  The fingers' friction on the clip matters both ways: 0.5 mm toward the pinion, it went on with
  0.35 and stuck with 0.2 or 0.45, so smoother fingers aren't safer. Measure it on the real fingertips.
  Press past the snap, not to the seated height, since the finger presses behind the barbs. Measure
  how closely the arm puts the clip down, with the plate in its nest, and try the let-go on a printed
  wall and clip before relying on it. If it isn't reliable, the first change to try is the 0.5 mm gap
  behind the tongue, which went on everywhere in the map at friction 0.35 and 0.5
  ([above](#where-the-arm-can-let-go-of-the-clip)); for the roll, fingertips with a rib that runs in
  a wide groove down each face of the tab.
- **The clip's overhangs.** Printed on its side, the tongue's two ends start as flat corners, 3.1 mm
  long and 3.7 mm wide tapering to 2.2 mm, held along two adjacent sides by the cap and the plug,
  their outer end and lower edge free: cantilevered, not bridged. Their underside is the tongue's
  front face where it sits against the wall's back face, so check that it prints flat: a droop of
  more than 0.1 mm would push the legs against the channels' closed ends.
- **None of this has been printed.** The plate and the clip are first designs taken from the model.

### The rest of the doser, joint by joint (not modelled)

powder-doser's [assembly notes](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/assembly/README.md#fasteners-joint-by-joint)
list every fastened joint in a doser. Besides the stepper:

| Joint | Fasteners per doser | For the arm |
|---|---|---|
| C-clips to the plate | 4 × M3 × 20, locknuts under the plate | **Change:** a nut under the plate needs a second hand, so put heat-set inserts in the plate, or use thread-forming screws, with the holes and screw lengths changed to suit. Then every screw goes in and tightens from above. The arm would still turn them with the ratchet, which took 38 s for each short M2.5 here, so a person may stay quicker |
| Tap-collar base | M3 × 25 and M3 × 30, locknuts under the plate | **Change:** print it as part of the one-piece plate, unless it has to come off. It is the collar's hard stop, and the CAD sets its place either way |
| Tap-collar clamp | M3 × 20 and locknut, on an axis tilted 50° | **Leave it.** It holds the solenoid's collar on the tube, and a looser hold could change the taps |
| Solenoid to the tap collar | 2 × M3 × 5, from behind the collar's 1 mm flange | **Leave it**, or have a person fit the solenoids to their collars in a batch, as a sub-assembly |
| Servos to the Base, and their pinions | 8 × M3 × 14 and locknuts; 2 × M3 × 10 | **Leave them.** They carry the tilt loads: an MG996R can push about 140 N at its pinion's teeth |
| Hinge | 2 × M5 × 40 and locknuts | **Leave it.** It's a pivot, and the notes already flag that its locknut can't reach its nylon ring |
| Stand | 12 stand bolts and nuts, 3 wood legs | A person |

After the screws, wiring is the next limit: the stepper's 500 mm lead, and the servos' and the
solenoid's leads.

## Physics

Every part the arm handles is a free body with mass, friction and contacts: the plate (75 g), the
NEMA-11 (180 g) and the clip. A part that nothing holds up falls or tips, and a part the arm bumps
moves. The finished sub-assembly is carried to the outbox by its motor, so the plate hangs on the
clip's tongue and the rails: nothing welds it to the motor. On the way, the plate swings at most 2.2°
and 1.3 mm (at the bore's centre) from its seat on the motor, and settles 0.55 mm along the motor's
axis, inside its 0.7 mm of play to the stop.

What is and isn't simulated:

- **The arm follows its planned joint path exactly.** The real PiPER is position-controlled and
  far stronger than these parts, so contacts push the parts, not the arm. Its links, fingers and
  camera mount collide with parts and fixtures. The run logs every contact between them and
  anything but the part in hand, and this run has none. The spare clips, motors and finished
  sub-assemblies in the racks, bins and outbox are only drawn, so they can't log contacts. The
  closest pass is at the clip pick, where the open fingertips clear the next clip's tongue by
  1 mm above it and 1 mm beside it.
- **A grasp is a weld that switches on only once both fingers touch the part.** The run stops
  if they don't. Friction grasping itself isn't simulated.
- **The clip's settling and its snap are welds.** The clip collides as its cap, tongue and tab;
  its legs flex in reality, so they pass through the wall here. When the fingers ease off it over
  the wall, a weld holds it where its barbs land on the chamfers, 1.2 mm down. While the fingers'
  ends press it down, it moves with the hand, 0.2 mm under them, and once it is home it is welded to
  the plate. So the animation's fingers stop 0.4 mm over the seated cap, where the real arm would
  press on past the snap (0.6 mm past seated in `clip_press.py`).
  [`clip_press.py`](clip_press.py) simulates the settling and the snap themselves, with the legs
  flexing ([above](#pressing-the-clip-on-and-keeping-it-on)).
- **The motor collides as a box for its body, cylinders for its boss and pinion, and a block for its
  lead's exit.** What you see is its STEP.
- **The plate collides as boxes**: 24 merged from a 3 mm height map of its STL, 3 for the slotted
  wall and 5 for the rails, lip and stop. What you see is the changed plate's STL.

## The earlier cell: four screws and a bit ratchet

![The earlier cell: four M2.5 screws through the wall with a bit ratchet](station_concept_screws.gif)

`python animate_station.py --design current` re-creates the earlier animation, in which the motor
is screwed to powder-doser's plate as it is. It keeps that run's 28 × 28 × 32 mm placeholder motor
and its motor bin. With the real 44.5 mm motor, the arm's path changes enough that J6 meets its
−55° stop on the fourth screw. The arm times don't depend on the motor.

1. The mounting plate goes from the print tray to the nest, gripped by its 6 mm motor wall.
2. A printed **saddle** goes onto the plate beside the wall, to hold the stepper at the bore's height.
3. A NEMA-11 comes out of its bin, onto the saddle, and slides forward until its 22 mm boss is in the bore.
4. The arm takes a bit ratchet (2 mm hex bit, printed keyed sleeve on the handle) from its holster.
5. It picks four M2.5 × 8 socket-head screws off a printed comb with the magnetic bit, pushes each
   through the wall and drives it into the motor, 40° a stroke. The close-up counts the strokes;
   after the first three it runs 6–10 times faster.
6. The ratchet goes back. The saddle slides out from under the screwed motor and goes back in its rack.
7. The sub-assembly goes to the outbox, carried by its motor.
8. The inventory scan; there, M2.5 × 8 runs low.

**Why the saddle.** The motor's underside is 15 mm above the slab, and until the screws are in,
only its boss in the bore holds it up. [`tipping_check.gif`](tipping_check.gif) lets go of the
motor at the wall twice. With nothing under it, the motor sags off the wall: after 2 s it has
dropped 9.8 mm and tilted 24.5°. On the saddle it drops 0.4 mm and tilts 0.4°.

![Stepper let go at the wall, with and without the printed saddle](tipping_check.gif)

**No continuous rotation.** By hand, the real J6 turns from −55° to +188°, and its camera cable
stops it at −55° (see the [Teleoperation README](../../PiPER%20Sandbox%20Scripts/Teleoperation/README.md)).
The model limits J6 to −55°…+180°, so it can't spin a screwdriver. A straight driver wouldn't fit
anyway: in front of three of the four holes there is only 64–70 mm of clear line from the wall
before other parts of the plate are in the way, less than a driver plus the gripper.

So the arm works a bit ratchet the way a person works a wrench. The handle stands up from the
screw. Each stroke leans it 40° toward the arm about the screw's axis, which the pawl slips
through, and brings it back upright, which turns the screw. The gripper points between straight
down and 40° outward. An M2.5 × 8 through a 6 mm wall has 2 mm of thread in the motor: 4.4 turns
at 0.45 mm pitch, so 40 strokes a screw and 160 in all, at 0.8 s a stroke. With picking each screw
off the comb and taking it to its hole, the screws take 154 s of the sub-assembly's 195 s.

## Printed tooling

### For the changed plate

![The changed cell's two printed fixtures on one build plate](dfa/tooling/build_plate.png)

The changed cell needs two printed fixtures, in [`dfa/tooling/`](dfa/tooling), from
`python printed_tooling.py --design dfa`:

| Part | Print | Size (mm) | Files | What it does |
|---|---|---|---|---|
| Nest | 1, flat | 120 × 160 × 16 | [STL](dfa/tooling/nest.stl), [STEP](dfa/tooling/nest.step) | The same nest as before. The changed plate's longer outer rail passes over its tray, clear of its posts |
| Clip rack | 1, flat | 48 × 94 × 20 | [STL](dfa/tooling/clip_rack.stl), [STEP](dfa/tooling/clip_rack.step) | Four clips upright, 24 mm apart, each on a rib narrower than its barbs, with a post under each end of its cap (either side of its plug, 0.5 mm clear of its tongue) and a ledge under its tongue. The clip's centre of mass is 4.1 mm behind the wall's middle, past the posts, so without the ledge it tips back off the rack. With it, it stays level at friction 0.2–0.5, and leans 1.2° if the ledge prints 0.2 mm low. The fingers take a clip by its tab, opening only 10 mm round it so they clear the next clip |

![The changed cell's printed fixtures, on their own and in use](dfa/tooling/tooling_sheet.png)

The clip itself is a doser part, not tooling: print [`dfa/motor-clip-print.stl`](dfa/motor-clip-print.stl).

### For the earlier cell

![All eight printed parts on one build plate](printed/build_plate.png)

The earlier cell needs eight printed parts, from six designs. [`printed_tooling.py`](printed_tooling.py)
builds them in CadQuery from the same boxes the simulation collides with (`NEST_BOXES`,
`SADDLE_BOXES`, `RACK_BOXES`, `HOLSTER_BOXES`, `SLEEVE_BOX` and `COMB_BOXES` in
`animate_station.py`), so a part printed from [`printed/`](printed) has the shape the arm handled
in the simulation. Each part has an STL and a STEP, both already turned the way up it prints. All
eight fit on one 256 mm plate. On the A1 mini's 180 mm plate, the nest has to go on its own.

| Part | Print | Size (mm) | Files | What it does |
|---|---|---|---|---|
| Nest | 1, flat | 120 × 160 × 16 | [STL](printed/nest.stl), [STEP](printed/nest.step) | A 4 mm tray with five posts along the plate's edges, so the plate always lies in the same place |
| Saddle | 3, upside down | 33 × 23 × 21 | [STL](printed/saddle.stl), [STEP](printed/saddle.step) | Holds the NEMA-11 at the bore's height until its screws are in. Its shorter end stands on the plate's 6 mm slab and its taller end on the nest, with the step at the slab's edge. It is 33 mm wide, so the fingers clear the motor as they pull it out |
| Saddle rack | 1, flat | 64 × 110 × 10 | [STL](printed/saddle_rack.stl), [STEP](printed/saddle_rack.step) | Three saddles, each on a 6 mm step like the slab, so the arm handles a saddle the same way in the rack and on the plate |
| Ratchet holster | 1, flat | 44 × 44 × 36 | [STL](printed/ratchet_holster.stl), [STEP](printed/ratchet_holster.step) | The ratchet stands in it head down. The low front wall under the bit stops it tipping out, which it did in the simulation before the wall was added |
| Ratchet sleeve | 1, standing | 15 × 11 × 22 | [STL](printed/ratchet_sleeve.stl), [STEP](printed/ratchet_sleeve.step) | Slides onto the ratchet's handle and gives the fingers two flat 15 × 22 mm faces. Its rectangular bore stops it turning on the handle |
| Screw comb | 1, flat | 60 × 16 × 26.5 | [STL](printed/screw_comb.stl), [STEP](printed/screw_comb.step) | Holds four M2.5 × 8s level at a 10 mm pitch, heads out toward the bit. A person refills it |

Together the eight parts are 223 cm³ of solid, so under 280 g of PLA even at 100 % infill.

![Each printed part on its own, and in use in the simulation](printed/tooling_sheet.png)

The CAD is the simulated shapes plus a few details, none of which moves a face that the arm or a
part touches:

- Rounded corners on the nest, racks, holster and comb.
- Lead-in chamfers on the nest's posts (1 mm), the saddle's top and the rack's steps (0.8 mm), the
  comb's teeth (0.5 mm) and the sleeve's outside corners (0.8 mm).
- The sleeve's bore: the handle plus 0.2 mm a side.
- A floor between each pair of the comb's teeth, so the screw's shank rests on it with its axis
  where the simulation has it.
- The holster's low front wall runs out to the side walls' outer faces. In the simulation it only
  meets them along an edge, which made the STL non-manifold there.

### Before printing any of it

- **Size the sleeve to the real ratchet** (earlier cell). It fits the model's 12 × 8 mm placeholder
  handle. Measure the handle of the ratchet you buy and change `HANDLE_BOX`, which also updates the
  simulation.
- **Fix the fixtures down.** The simulation holds the nest and racks still. They have no screw holes
  yet, so clamp or tape them at the positions in `animate_station.py`'s layout constants.
- **These parts have not been printed or tried on the arm.** They are first designs taken from the
  model.
- **Three more fixtures aren't designed yet.** The print tray, the motor bin and the outbox are
  flat placeholders in the simulation, with each plate and motor already where the arm reaches for
  it. On a real bench they need pockets or slots that put each part in a known place.

The wrist camera mount (PR #10's design, in the model) is the cell's other printed part. It is
already installed on the arm, so it isn't in `printed/`.

## The wrist camera mount

The gripper carries the mount from [#4](https://github.com/vertical-cloud-lab/robot-arms/issues/4) /
[PR #10](https://github.com/vertical-cloud-lab/robot-arms/pull/10): the bracket on the gripper's
camera tab, the pod with the HQ Camera and Camera Module 3 Wide, and the carrier with the Pi 5.
The first time the script runs, it tessellates PR #10's `exports/assembly.step` (pinned at
[`c0c0a16`](https://github.com/vertical-cloud-lab/robot-arms/blob/c0c0a16c101b32324f9949216fbd9ad1ee7fa289/piper-camera-mount/exports/assembly.step))
with CadQuery. It places the mount on Menagerie's link6 the way PR #10's `mount_meshes.py` places
it on its digital twin, plus the 90° turn Menagerie gives the gripper housing.

The bracket, pod, carrier, Pi 5 and HQ lens collide with parts and fixtures, as the arm's links
do. This is the design on that branch, so a part printed since may differ in detail.

## What the model says about laying out a real cell

- **The gripper can only point straight down low and close in.** J5 bends at most ±70°, so
  pointing straight down needs the forearm at least 20° below horizontal. Straight-down picks
  work at 11 cm and not at 14 cm. At 11 cm the radius tops out near 0.36 m, and at 5 cm near
  0.42 m; the green ring is drawn at 0.4 m. Parts far out are carried at 7.5 cm, not 10.5 cm.
- **Design parts to go in from above.** Straight down is the move the arm does best, which is
  why the changed plate takes 29.7 s where the screwed one takes 195 s.
- **J6's range decides which way round a part can be picked.** A two-finger grip looks the same
  turned 180°, but the part doesn't, and with 235° of J6 some picks and places can only be done
  one way round. Plates lie in the tray, and motors in their bin, turned 90° so that J6 hardly
  turns on the way to the nest, and the planner tries both ways round before every pick.
- **The sector behind the arm can't be reached.** J1 turns ±150°, which leaves a 60° wedge behind
  the base. Use it for things the arm never handles, such as its controller, the Pi, and cable runs.
- **Moves with a tool in hand need routing.** A joint-space move swings the tool through whatever
  lies between, so in the earlier cell, moves near the plate go along its open side as straight lines.
- **Near the wrist's singularity, the arm's history matters.** With J5 near 0, J4 and J6 can drift
  together over many small moves, and in the earlier cell that decides whether J6 has room left for
  the fourth screw's strokes.

These numbers come from the model, so check them on the real arm before laying out a bench.

## What's real and what's a placeholder

| Thing | Source |
|---|---|
| The arm and its joint limits | MuJoCo Menagerie's [AgileX PiPER](https://github.com/google-deepmind/mujoco_menagerie/tree/79a68d43c43bf2a2b281495be4c0fe7759506db2/agilex_piper) (MIT), derived from AgileX's URDF; J6 limited to −55°…+180° |
| Wrist camera mount | robot-arms PR #10's [`assembly.step`](https://github.com/vertical-cloud-lab/robot-arms/blob/c0c0a16c101b32324f9949216fbd9ad1ee7fa289/piper-camera-mount/exports/assembly.step) |
| Mounting plate (tilt gears, links and motor wall in one piece) | powder-doser's [`mounting-plate-one-piece.step`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/print-files/mounting-plate-one-piece.step) and [`.stl`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/print-files/mounting-plate-one-piece.stl) |
| The changed plate and the motor clip | This directory's [`dfa/`](dfa), from [`doser_dfa.py`](doser_dfa.py); not yet printed or tried |
| NEMA-11 (changed cell) | StepperOnline 11HS18-0674S, powder-doser's [STEP](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/hardware/vendor-files/stepperonline-11hs18-0674s/cad/11HS18-0674S.STEP): 28.2 mm square, 44.5 mm long, 180 g |
| Pinion and the auger's gear | 20T and 44T, module 1, 8 mm wide (powder-doser PR #170's), with straight-sided teeth |
| The bore, the four screw holes, and M2.5 × 8 through the wall from the pinion side (earlier cell) | The STL, and powder-doser's [assembly notes](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/assembly/README.md) |
| Which face of the wall the motor's body is on, and that its lead leaves away from the auger | Those notes and the #193 assembly |
| Augers in the rack | powder-doser's [`archimedes-auger.stl`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/cad/auger/archimedes-auger.stl) |
| Printed tooling | First designs in [`dfa/tooling/`](dfa/tooling) and [`printed/`](printed), built from the simulated shapes; not yet printed or tried |
| The tap-collar base and the rear C-clip's foot (in the fit checks) | Estimated from their holes |
| NEMA-11 of the earlier cell (28 × 28 × 32 mm), bit ratchet, bins, outbox, soldering station | Placeholder shapes; masses estimated |
| Stock counts, reorder points and the reorder draft | Illustrative |

## Running it

```bash
pip install mujoco pillow numpy cadquery    # CadQuery tessellates the camera mount and the motor, once
sudo apt-get install -y libegl1 libegl-mesa0 gifsicle fonts-dejavu-core   # headless Linux
MUJOCO_GL=egl python doser_dfa.py           # dfa/: the changed plate, the clip, the test print, checks.json, the figure
MUJOCO_GL=egl python clip_press.py          # dfa/: the clip check's GIF, charts and clip_press.json (8 min)
MUJOCO_GL=egl python clip_press.py --prongs # dfa/clip_prongs.json: plain fingers against pronged fingertips
MUJOCO_GL=egl python clip_press.py --tongue-gap   # dfa/clip_gap.{json,png}: the map, the tongue 0.5 mm off the wall
MUJOCO_GL=egl python animate_station.py --out station_concept.gif --stability-check stability_check.gif
MUJOCO_GL=egl python animate_station.py --design current --out station_concept_screws.gif --tip-check tipping_check.gif
MUJOCO_GL=egl python animate_station.py --no-compare --preview 0,100,200   # PNG stills only
MUJOCO_GL=egl python printed_tooling.py --design dfa   # dfa/tooling/: STL + STEP, tooling sheet, build plate
MUJOCO_GL=egl python printed_tooling.py                # printed/: the earlier cell's tooling
```

`animate_station.py` builds the changed design by default. For the closing card it first runs
the earlier design's plan, without rendering it, to time it; `--no-compare` skips that. Run
`doser_dfa.py` first, since the animation loads the changed plate and the clip from `dfa/`.

`printed_tooling.py` runs the station's plan once (under a minute) for the in-use stills; pass
`--no-sim` to skip them. With PrusaSlicer installed (`sudo apt-get install prusa-slicer`), it also
slices each part (0.4 mm nozzle, 0.2 mm layers, 15 % gyroid, PLA) and adds the filament and time
to `parts.json` and the sheet. The committed sheets have none, because PrusaSlicer didn't finish
installing on the runner.

The changed design's full run takes about 8 minutes on 4 CPUs, most of it rendering. It prints
the stability check's numbers, the parts' final positions, the arm time of each step and the
arm's contact log. The script downloads the PiPER model, the doser meshes, the motor's STEP and
the camera mount's STEP, at the commits pinned above, into `/tmp/station-concept-cache` (set
`STATION_CACHE` to move it). The layout is the constants near the top of `animate_station.py`
(positions in metres from the arm's base axis), and the build sequences are `plan_dfa()` and
`plan()`.
