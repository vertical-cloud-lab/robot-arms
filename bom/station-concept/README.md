# Prototyping cell concept: the PiPER building powder dosers (#94)

**For the next machine:** what this PR learned is written up as a step-by-step workflow in
[PR #116](https://github.com/vertical-cloud-lab/robot-arms/pull/116), in [`autonomous-assembly/`](https://github.com/vertical-cloud-lab/robot-arms/tree/ac48579/autonomous-assembly).
That PR also has [this PR's lessons](https://github.com/vertical-cloud-lab/robot-arms/blob/ac48579/autonomous-assembly/lessons/2026-12-22-powder-doser.md)
and a [screen](https://github.com/vertical-cloud-lab/robot-arms/blob/ac48579/autonomous-assembly/screen.py)
that sorts a new machine's joints before any CAD. Once it's on `main`, every `@claude` run on an arm assembly
starts from it and adds what it learned.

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

How each part prints, how the fixtures fix to the table, and why there is no soldering iron in the cell: [Printing it, fixing it to the table, and keeping heat out of the cell](#printing-it-fixing-it-to-the-table-and-keeping-heat-out-of-the-cell).

The whole cell from an empty table, with every fixture and one short doser printed on a single A1 mini: [From a bare table](#from-a-bare-table-the-cell-and-a-short-doser-printed-on-one-a1-mini).

How the arm could take on the rest of the build too (taking prints off, pressing gears, filling holders, the rest of the doser and testing it), with the problems in each and how to fix them: [`full-build-plan.md`](full-build-plan.md).

The doser itself, changed so the arm can build all of it except the soldering and wiring, with no screws, no tools and no supports to snap off: [`arm-doser/`](arm-doser/README.md).

That doser built by the arm from a bare deck, every part held in a fixture and every move planned and checked for contact, [as a video](https://www.youtube.com/watch?v=YnaTq2RrrnY): [The whole changed doser, built by the arm](#the-whole-changed-doser-built-by-the-arm-full_assemblypy).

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
| [`motor-clip-gap.step`](dfa/motor-clip-gap.step), [`.stl`](dfa/motor-clip-gap.stl), [`motor-clip-gap-print.stl`](dfa/motor-clip-gap-print.stl) | A second clip to try beside the first, its tongue 0.5 mm behind the wall's back face and GAP on its back ([below](#a-second-clip-to-print-beside-the-first-the-tongue-05-mm-off-the-wall)) |
| [`checks.json`](dfa/checks.json) | The fit checks below, and the second clip's |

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
stops the roll. That makes it the first change to try, and it is now a second clip to print beside
the first ([below](#a-second-clip-to-print-beside-the-first-the-tongue-05-mm-off-the-wall)), with its
CAD, the stability check and the rest of the clip check run on it. It isn't in the plan yet: the
seated clip has 0.5 mm of play toward the pinion, and a hand test should choose between them.

What the clip check leaves out:

- **The leg as printed is softer.** The check's leg is solid PETG at 2.0 GPa. Built from the sliced
  G-code, the printed leg is 0.72 as stiff at its barb, so the press peaks at 3.3 N, not 4.6 N, and
  with no friction at all the gear load spreads the legs 0.40 mm, not 0.25 mm. In the let-go map
  at friction 0.35, the clip as planned rolls off at 2 of the 15 places; with the tongue 0.5 mm
  behind the wall it still goes on at all 15
  ([the clip as printed](#the-clip-as-printed-in-finite-elements)).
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

### A second clip to print beside the first: the tongue 0.5 mm off the wall

![The two clips cut across the wall where the tongue's end meets it, and both from the motor's side](dfa/clip_gap_compare.png)

So that a hand test can compare the two, [`doser_dfa.py`](doser_dfa.py) also builds the clip from
the gap map above, with its tongue's front face 0.5 mm behind the wall's back face (`TONGUE_GAP` in
`animate_station.py`): [`motor-clip-gap.step`](dfa/motor-clip-gap.step),
[`.stl`](dfa/motor-clip-gap.stl) and, on its side to print,
[`motor-clip-gap-print.stl`](dfa/motor-clip-gap-print.stl). The plan and the animation still use the
first clip. Compared with the first:

- **The tongue starts 0.5 mm further back**, and the cap reaches back over the gap to meet it, as in
  the clip check. Its flat underside holds the motor down from 1.3 mm behind the motor's front face,
  not 0.8 mm, to the same 10 mm.
- **The seated clip has 0.5 mm of play toward the pinion.** All the way over, the tongue's front face
  is against the wall's back face, where the first clip's always is, and the barbs keep 4.4 mm of
  their 4.9 mm in the grooves. Toward the motor, both have 0.1 mm.
- **The plug runs on across the gap** to meet the tongue, so the tongue prints on it as the first
  clip's does. Without it, the tongue's lower half started as a 3 mm shelf in mid-air: Bambu Studio
  printed 21 mm³ of it as bridge, against the first clip's 4 mm³, and with supports allowed it put
  0.07 g under it. That shelf would sag into the gap. With the plug, the slice has 3.7 mm³ of bridge
  and needs no supports. The plug stays over the slot's lead-in, 0.2 mm in from it, where there's no
  wall, and its underside is 0.9 mm over the motor, so the gap is whole where the tongue's ends meet
  the wall. The clip check doesn't model the plug for either clip.
- **GAP is sunk 0.4 mm into the tongue's back face**, which is the top as it prints, so the two
  clips can be told apart. Nothing touches that face.
- It overlaps the motor, the plate, the auger tube and its gear by 0 mm³, also at both ends of its
  play ([`checks.json`](dfa/checks.json)).
- The legs are the first clip's. In the two slices, every layer through them puts down the same lines
  and the same filament; only where each loop starts differs. So the leg as sliced,
  [in finite elements](#the-clip-as-printed-in-finite-elements), is the same for both.

`clip_press.py --gap-checks` runs the clip check's press, pull, gear load and tilt, and the centred
let-go, on both clips back to back, then the station's stability check with each clip's contact
shapes ([`clip_gap_checks.json`](dfa/clip_gap_checks.json), MuJoCo 4.2.0). The first clip's numbers
reproduce `clip_press.json` and `stability_check.json`, to within 0.003 mm and 0.3° where this MuJoCo
differs. The let-go maps are from the earlier runs (`clip_gap.json` above, and
[`fea/clip_press_as_printed.json`](fea/clip_press_as_printed.json) with the leg as sliced).

| | First clip | Second clip |
|---|---|---|
| Press, peak, friction 0.2 / 0.35 / 0.5, leg as sliced | 2.3 / 3.3 / 4.6 N | 2.3 / 3.3 / 4.9 N |
| Pull, friction 0.35 | held at 60 N | held at 60 N |
| Pull, no friction, leg as sliced | let go at 17.5 N | let go at 17.5 N |
| Gear load, doser tilted 30° motor end down, friction 0.35, leg as sliced: load on the tongue; legs' spread | 12.0 N; 0.003 mm | 11.8 N; 0.003 mm |
| The same, tilted pinion end down | 11.5 N; 0.003 mm | 14.9 N; 0.003 mm. The clip slides to the wall and pitches 1.7° |
| Gear load, no friction, leg as sliced: legs' spread (0.6 mm lets go); the motor's front edge rises | 0.40 mm; 0.35 mm | 0.41 mm; 0.43 mm |
| Tilted 30°, motor idle, friction 0.2 to 0.5 | slides 0.11 mm toward the motor, or none toward the pinion | 0.11 mm toward the motor, or 0.5 mm toward the pinion, to the wall |
| Let go centred, then pressed, friction 0.2 / 0.35 / 0.5, the check's solid leg | goes on, at 3.2 / 5.9 / 12.4 N | goes on, at 3.2 / 4.6 / 6.8 N |
| Let-go map, 15 places, friction 0.2 / 0.35 / 0.5, leg as sliced | 12 / 13 / 8 go on | 12 / 15 / 15 go on |
| The station's stability check: the pinion rises; the gears' centre distance grows | 0.45 mm; 0.12 mm | the same |

- **The gap costs a little of the tongue's hold.** With its front face off the wall, nothing stops
  the clip pitching back until the gap closes, so under the gear's load it pitches up to 2.5° where
  the first clip pitches 0.4°, and the motor's front edge rises up to 0.43 mm against 0.35 mm. That
  lifts the pinion beside the gear, across the line of centres, so it changes the centre distance by
  under 0.01 mm. The legs spread about as far as the first clip's, nowhere near the 0.6 mm that lets
  go. The stability check holds the clip fixed, so it can't show the pitch and gives the same numbers
  for both.
- **It's easier to press on.** Let go centred, it needs 4.6 N at friction 0.35 against 5.9 N, and
  6.8 N at 0.5 against 12.4 N, and it ends 0.2 to 0.35 mm toward the pinion, inside its play.

**To print them**, both are sliced for the A1 mini in PETG HF with the first clip's settings (3 walls,
100 %), and neither needs supports:

| File | What | Time, filament |
|---|---|---|
| [`sliced/motor-clips-both.gcode.3mf`](sliced/motor-clips-both.gcode.3mf) | Both clips on one plate, 10 mm apart: the same filament, settings and day, so the test compares the designs | 29 min 25 s, 9.77 g |
| [`sliced/motor-clip-gap.gcode.3mf`](sliced/motor-clip-gap.gcode.3mf) | The second clip alone | 20 min 27 s, 4.91 g |
| [`sliced/motor-clip.gcode.3mf`](sliced/motor-clip.gcode.3mf) | The first clip alone, as before | 20 min 17 s, 4.93 g |

All three were re-sliced on 21 Dec with the A1 mini's own start G-code, which loads the filament from the AMS lite,
wipes the nozzle and draws its purge line on the bed. Before then they started with Studio's generic start G-code,
which loads no filament and draws its purge line past the bed's edge. The clips and settings are the same; in
Studio's numbers each print is 6.5 to 7 min longer and 0.02 g lighter.

**In the hand test**, with the [wall test print](dfa/wall-test-print.stl) and a motor:

- The press is the same for both: a kitchen scale under the wall should read about 230 to 500 g as
  each snaps in (2.3 to 4.9 N with the leg as sliced, by friction).
- Seated, the second clip slides 0.5 mm toward the pinion and back. That's its play, not a loose fit;
  pulled up, it should hold like the first.
- The difference is in the let-go. Hold each clip loosely by its tab with its legs just over the wall
  and a little toward the pinion (away from the motor), let it slide down between your fingers, and
  push on the tongue. There, at friction 0.5, the first clip stuck on the wall's top in the
  simulation, and the second went on.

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
  above. Print [`wall-test-print.stl`](dfa/wall-test-print.stl) and the two clips first: their sliced
  files are [`sliced/wall-test-print.gcode.3mf`](sliced/wall-test-print.gcode.3mf) (PLA, 53 min) and
  [`sliced/motor-clips-both.gcode.3mf`](sliced/motor-clips-both.gcode.3mf) (PETG HF, 29 min), or
  [`sliced/motor-clip.gcode.3mf`](sliced/motor-clip.gcode.3mf) alone (20 min).
- **Placing the clip is the least settled step.** Let go in the open, the clip tips over, so the
  fingers only ease off it, with its legs just over the wall. With friction 0.35 it then goes on
  from up to 1.0 mm sideways and 0.5 mm either way along the motor's axis. But the one finger that
  presses lands on the tongue, behind the barbs, and the fingers don't stop it rolling sideways, so
  at friction 0.2 or 0.5 on the wall some of those places fail ([map](#where-the-arm-can-let-go-of-the-clip)).
  The fingers' friction on the clip matters both ways: 0.5 mm toward the pinion, it went on with
  0.35 and stuck with 0.2 or 0.45, so smoother fingers aren't safer. Measure it on the real fingertips.
  Press past the snap, not to the seated height, since the finger presses behind the barbs. Measure
  how closely the arm puts the clip down, with the plate in its nest, and try the let-go on a printed
  wall and clip before relying on it. The second clip, with the 0.5 mm gap behind its tongue, went on
  everywhere in the map at friction 0.35 and 0.5 ([above](#where-the-arm-can-let-go-of-the-clip)), so
  print it beside the first and compare ([the second clip](#a-second-clip-to-print-beside-the-first-the-tongue-05-mm-off-the-wall));
  for the roll, fingertips with a rib that runs in a wide groove down each face of the tab.
- **The clip's overhangs.** Printed on its side, the tongue's two ends start as flat corners, 3.1 mm
  long and 3.7 mm wide tapering to 2.2 mm, held along two adjacent sides by the cap and the plug,
  their outer end and lower edge free: cantilevered, not bridged. Their underside is the tongue's
  front face where it sits against the wall's back face, so check that it prints flat: a droop of
  more than 0.1 mm would push the legs against the channels' closed ends. On the second clip the same
  corners hang over the gap, so a droop there would narrow the gap at the tongue's ends instead.
- **None of this has been printed.** The plate and the clip are first designs taken from the model.

### The rest of the doser, joint by joint (not modelled)

powder-doser's [assembly notes](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/assembly/README.md#fasteners-joint-by-joint)
list every fastened joint in a doser. Besides the stepper:

| Joint | Fasteners per doser | For the arm |
|---|---|---|
| C-clips to the plate | 4 × M3 × 20, locknuts under the plate | **Change the nest, not the plate:** a nut under the plate needs a second hand, so let the nest be it. A hex pocket in the nest under each hole holds a locknut while the screw goes in from above, with no heat and no change to the doser ([heat-set inserts and the other options](#heat-set-inserts-and-the-soldering-station)). Thread-forming screws in printed pilot holes are the next simplest, if powder-doser changes the holes. The arm would still turn the screws with the ratchet, which took 38 s for each short M2.5 here, so a person may stay quicker |
| Tap-collar base | M3 × 25 and M3 × 30, locknuts under the plate | **Change:** print it as part of the one-piece plate, unless it has to come off. It is the collar's hard stop, and the CAD sets its place either way |
| Tap-collar clamp | M3 × 20 and locknut, on an axis tilted 50° | **Leave it.** It holds the solenoid's collar on the tube, and a looser hold could change the taps |
| Solenoid to the tap collar | 2 × M3 × 5, from behind the collar's 1 mm flange | **Leave it**, or have a person fit the solenoids to their collars in a batch, as a sub-assembly |
| Servos to the Base, and their pinions | 8 × M3 × 14 and locknuts; 2 × M3 × 10 | **Leave them.** They carry the tilt loads: an MG996R can push about 140 N at its pinion's teeth |
| Hinge | 2 × M5 × 40 and locknuts | **Leave it.** It's a pivot, and the notes already flag that its locknut can't reach its nylon ring |
| Stand | 12 stand bolts and nuts, 3 wood legs | A person |

After the screws, wiring is the next limit: the stepper's 500 mm lead, and the servos' and the
solenoid's leads.

## From a bare table: the cell and a short doser, printed on one A1 mini

[![From a bare table to a short powder doser on one A1 mini: storyboard](from-scratch/storyboard.jpg)](https://www.youtube.com/watch?v=OF_-ywPkgMw)

[The video on YouTube](https://www.youtube.com/watch?v=OF_-ywPkgMw) (2 min 8 s, 1080p) runs the whole sequence, from an empty
wooden table with the PiPER and one Bambu Lab A1 mini to a finished doser. It's built by
[`from_scratch.py`](from_scratch.py):

1. **The A1 mini prints the cell's fixtures, one plate at a time:** 4 grid tiles, two datum bins on
   one plate, the nest, a second nest that is the print tray, the clip rack, and a motor bin. A person
   screws each tile to the table and drops each fixture into the grid.
2. **The arm finds the grid.** It closes its fingers on each datum post, across x and then across y.
3. **The A1 mini prints one short doser's parts:** the changed plate, the motor clip in PETG, a plate
   of small parts (the gears, the tap collar and its base, the auger cap, the C-clips and the Base's
   splice plate), the stand's side brackets, its back bracket, the Base's two halves and the auger.
   A person snaps off the supports, lays the plate in the tray and the clip in the rack, presses the
   20T pinion onto a NEMA-11 and lays it in the motor bin. The other parts go to a kit tray.
4. **The arm builds the stepper sub-assembly.** This is `plan_dfa()`, unchanged, with every fixture
   on the grid, 10.75 mm higher than in the other animation.
5. **A person builds the rest of the doser** from the kit. This step isn't simulated: the video just
   shows the finished doser.

Steps 2 and 4 are MuJoCo physics, as in the rest of this directory. The printer and the person are
scripted. Each print grows in 14 steps (the bed's meshes cut at 14 heights), and a person's moves are
curves that go round the arm.

### What the simulation shows

- **The plan works with the fixtures on the grid.** With every fixture 10.75 mm higher, `plan_dfa()`
  needed no changes. The arm touched nothing it shouldn't, in either part. Carried by its motor, the
  plate turns at most 0.99° and moves at most 0.66 mm on its seat. That is the check
  [Fixing the fixtures to the table](#fixing-the-fixtures-to-the-table) said was still to do.
- **Datum B moved to a cell with empty neighbours.** Put between the motor bin and the print tray,
  the fingers, open around its post, hit the motor bin's back stop (5 mm deep). The datums now sit at
  cells (5, −4) and (5, 1), 210 mm apart, and every cell a finger passes over is empty.

### The print queue

Each plate was sliced in Bambu Studio 2.09.02.62 for the A1 mini (0.20 mm Standard, Textured PEI). The
fixtures use the stock process, as in [`sliced/`](sliced). The doser's parts use powder-doser's
settings for its plate: 3 walls, 25 % infill, and tree supports from the plate only. The auger also
gets a 5 mm brim. The numbers are in [`from-scratch/queue.json`](from-scratch/queue.json), and the
sliced plates are in [`from-scratch/sliced/`](from-scratch/sliced) and [`sliced/`](sliced).

Every plate was re-sliced on 21 Dec with the A1 mini's own start G-code, which loads the filament from the
AMS lite, wipes the nozzle and draws its purge line on the bed. Before then each started with Studio's generic
start G-code, which loads no filament and draws its purge line past the bed's edge. The parts and settings are the
same. Each plate's time went up by 5.5 to 15 min: about 6 min is the printer's start sequence, and most of the rest
is the printer's timelapse move at each layer, which Studio counts but the printer only makes with timelapse
recording on. The mounting plate's row is its 21 Dec re-slice, which also has the wall's back chamfer.

| Plate | Prints | Each | Filament, each | Supports |
|---|---|---|---|---|
| Grid tile, 4 × 4 | 4 | 2 h 18 min | 82.6 g | none |
| Two datum bins | 1 | 38 min | 19.4 g | none |
| Nest on feet | 1 | 2 h 24 min | 93.3 g | none |
| Print tray (a second nest) | 1 | 2 h 24 min | 93.3 g | none |
| Clip rack on feet | 1 | 1 h 32 min | 51.0 g | none |
| Motor bin on feet (new) | 1 | 1 h 51 min | 68.3 g | none |
| **The cell, once** | **9** | **18 h 00 min** | **656 g** | |
| Mounting plate, changed | 1 | 2 h 43 min | 73.7 g | 5.4 g |
| Motor clip, PETG | 1 | 20 min | 4.9 g | none |
| Small parts | 1 | 2 h 14 min | 58.8 g | none |
| Stand brackets, sides | 1 | 1 h 52 min | 61.5 g | 0.8 g |
| Stand bracket, back, 75 mm shorter | 1 | 1 h 16 min | 42.0 g | 0.5 g |
| Base, left half | 1 | 1 h 36 min | 50.3 g | 0.7 g |
| Base, right half | 1 | 1 h 36 min | 50.3 g | 0.7 g |
| Auger, 75 mm shorter | 1 | 2 h 51 min | 49.0 g | 6.3 g |
| **One short doser** | **8** | **14 h 28 min** | **391 g** | |

After the cell's one-time 18 hours, each doser is about 14.5 hours on the A1 mini. That makes 25 dosers
about 360 hours, two weeks of printing around the clock. A second printer, or the H2D for the long
parts, would do more for the schedule than anything the arm does: its share is 30 s of arm time per
doser.

This cell needs 4 tiles, not the 10 in the grid's layout above. It has only the six fixtures that
the changed plate needs, and the print tray and the motor bin are now small grid fixtures (4 × 3 and
2 × 4 cells) rather than the flat placeholders that the layout above made into 8 × 5 and 3 × 5.

### The short doser

Three of the #193 doser's printed parts are too big for the A1mini's 180 mm cube: the auger (250 mm
tall), the back stand bracket (212.9 mm long) and the Base (190 × 190 mm).
[`short_doser.py`](short_doser.py) makes a version where every part fits, from the #193 Onshape
assembly exported through the API:

![The short doser beside the #193 doser](short-doser/short_doser.png)

- **The auger loses 75 mm of its plain tube**, the stretch between the stepper's back end and the
  cap's thread. The tube's section is the same all along it, so the cut leaves no step, and the auger
  stands 175 mm tall. The flight, the 44T gear, the outlet and the thread don't change. If that tube
  holds the powder, the doser holds about 26 cm³ less (a 10.5 mm bore, 75 mm long).
- **The back stand bracket loses the same 75 mm** from its two rails, which have a constant section
  and no holes there. It's 137.9 mm long.
- **The Base is cut in two** on its mirror plane. Each half lies on the bed turned 64.75° or 25.25°,
  at 167 mm square. A new 4 mm splice plate under the seam (44 × 58.6 mm) joins them, with four M3 × 16
  countersunk screws and nylon locknuts. The holes are countersunk from the Base's top because the
  mounting plate is only 3.7 mm above the Base at the rear holes. The back bracket, which already
  bolts across the seam at the Base's tail, joins the halves there.
- **The auger cap and the back leg move 75 mm** toward the mounting plate. Nothing else moves, and
  nothing new collides.
- **The small parts plate has PR #170's 20T, module 1.0 stepper pinion,** the one the simulated motor
  carries. #193's own stepper pinion is module 1.3, which doesn't mesh with the auger's module 1.0
  gear.

The sliced plates in [`from-scratch/sliced/`](from-scratch/sliced) contain every part's mesh as
printed. The new parts are also in [`short-doser/print/`](short-doser/print) as STLs: the back
bracket, the Base's halves and the splice plate. The short auger is only in its sliced plate
(`auger.gcode.3mf`), because its STL is 8 MB. `short_doser.py` rewrites all of them.

### What this doesn't show

- **The A1 mini is a stand-in shape,** about its size, not Bambu's CAD. The prints are drawn without
  their supports.
- **A person's steps aren't simulated:** taking prints off, removing supports, screwing tiles down,
  pressing the pinion on, loading the fixtures and building the rest of the doser. The video
  moves each part along a scripted path.
- **Nothing here has been printed.** That includes the motor bin, the split Base and its splice, and
  the shortened auger and bracket. The Base's split also needs a load check before a doser stands on
  it.

## The whole changed doser, built by the arm (`full_assembly.py`)

[![The arm building the changed doser from a bare deck: six moments from the video](full-assembly/storyboard.png)](https://www.youtube.com/watch?v=YnaTq2RrrnY)

**Video: [https://www.youtube.com/watch?v=YnaTq2RrrnY](https://www.youtube.com/watch?v=YnaTq2RrrnY)**: public, posted without notifying subscribers, 3 min 25 s. The [earlier cut](https://www.youtube.com/watch?v=7Xg6_tFL4l4) (3 min 9 s) started with the deck already set and left its parts on flat slabs.

[`full_assembly.py`](full_assembly.py) plans the PiPER's moves for [arm-doser](arm-doser/README.md)'s whole
build, everything but the soldering and wiring, and renders them. It uses the
[175 mm auger](arm-doser/README.md#a-175-mm-auger-for-the-a1-mini) and [Monday](monday/README.md)'s motor clip
with its tab turned into a fin. The parts are #193's, fetched from Onshape and changed in arm-doser.

**The video starts from a bare bench (15 s).** A person sets the deck up:

1. the stand jig into the well;
2. the three legs into its sockets;
3. the 31 nests and the auger station onto the bench;
4. each part into its nest.

Then the arm builds. The 32 steps follow [arm-doser's build order](arm-doser/README.md#how-the-arm-builds-it):

- **Steps 1–16, the stand:** the back bracket, the Base, then the side brackets, with 12 push pins.
- **Steps 17–25, on the stand:** the servos, the plate and its hinge caps, then the C-clips, the stepper and
  the motor clip.
- **Steps 26–29, at the auger station:** the tapper first (the collar, the solenoid and its strap), then the
  auger, slid in through the collar.
- **Steps 30–32:** the auger and tapper into the C-clips, the collar clip, then the cap.

### What holds each part ([`deck_fixtures.py`](deck_fixtures.py), [`deck_physics.py`](deck_physics.py))

`full_assembly.py` only moves parts along their planned paths. Nothing in it shows whether a part stays
put once the arm lets go of it, or while it waits on the deck.

[`deck_physics.py`](deck_physics.py) checks that in MuJoCo, with real contacts. Each such part becomes a free
body: its convex pieces (CoACD), with the printed or bought part's mass. Everything it rests on is fixed.
Each state runs:

- level, and tilted 10° four ways round, which is a 0.17 g push sideways, as from a bump or a shaking bench;
- at friction 0.35 (printed PLA or PETG on PLA) and at 0.05 (next to none).

A part that moves when level at 0.35 isn't held at all. One that stays level but slides when tilted at 0.05
is held by friction. One that stays put even then is held by its shape.

**As first planned, parts were held by friction, or by nothing**
([`physics_as_planned.json`](full-assembly/physics_as_planned.json)):

| As first planned | Held by shape | Held only by friction | Slides under a 0.17 g push | Falls or rolls with nothing pushing it |
| --- | --- | --- | --- | --- |
| The stand (4 states) | legs in 35 mm sockets; a side bracket on the Base's ear | | | the back bracket and the Base, each before its pins go in |
| On flat 4 mm slabs (31 parts or groups) | none | 11 | 6 | 13 |

The back bracket hangs on the back leg over the well until its two pins go in. The Base sits on the
bracket's rails, which end 50 mm short of its centre of mass. Both fell about 90 mm before the check
stopped them, and step 1 is the first thing the video shows. On the slabs:

- the brackets tip onto their flanges;
- the sideways pins roll;
- the motor clip, the auger, the collar, the solenoid and the strap topple.

**So every part now waits in a fixture made from the plan itself** ([`deck_fixtures.py`](deck_fixtures.py)):

![The fixtures: the deck from above, the auger station, the stand jig](full-assembly/fixtures.png)

- **31 nests,** one for each part or group on the deck. Each floor is the part's own underside seen from
  below, 0.4 mm under it and 0.5 mm clear sideways. Walls round it rise 6 mm above the floor beside them,
  so the part can only leave straight up, the way the arm takes it. The finger slots: wherever the hand
  (fingers, palm or camera mount) comes low over a nest in any frame of the plan, the nest is cut 1.5 mm
  below it.
- **The auger station,** shaped the same way to the collar, the solenoid, its strap and the auger, with each
  part's path in cut out of its floor.
  - **The tapper now goes on first.** With the auger in first, the collar slides along the whole tube. Its
    path would cut away everything under the tube, so nothing could hold the auger up.
  - **The auger slides in through the collar last.** It then lies on three things: its 44T gear, the
    collar's bore, and the tube in front of the collar.
- **A stand jig in the well:**
  - a socket 60 mm deep round each leg's foot (0.3 mm a side);
  - posts shaped to the parts' undersides, under both ends of the back bracket's rails and under the Base's
    two front corners. Each Base post has a peg up into a hole that no pin uses.

Every fixture clears, by the same 0.4 mm and 0.5 mm:

- every other part's path;
- each part's own way out, as planned. The plan's straight lines are inverse kinematics good to 1–3 mm, so a
  part drifts as much as 3 mm sideways in its first 25 mm of lift.

[`fixtures/index.json`](full-assembly/fixtures/index.json) lists the 33 fixtures' sizes and volumes. The script
writes their STLs, 0.5 mm cells (55 MB, not committed).

**With the fixtures** ([`physics_fixtures.json`](full-assembly/physics_fixtures.json)):

| With the fixtures | Held by shape | Held only by friction | Slides under a 0.17 g push | Falls or rolls with nothing pushing it |
| --- | --- | --- | --- | --- |
| The stand jig (5 states) | all 5: the legs; the back bracket and the Base, each before its pins go in; each side bracket on the Base's ear | | | |
| The auger station (3 states) | all 3: the collar; with the solenoid and its strap; with the auger in it too | | | |
| The nests (31 parts or groups) | all 31 | | | |

Notes on this run:

- **Shorter runs, screened.** Each state runs 0.5 s: level at 0.35 and tilted at 0.05 first. The other four
  run only if a part moves in one of those, since a part that stays put level with friction, and tilted
  without it, stays put in the other four too.
- **What counts as moving: 5 mm or 15°.** In the physics copy of a nest or the station, each part has 1.5 mm
  beside it rather than the printed 0.5 mm (see the next note), and 0.4 mm below. A part settles and leans
  into that room: a pin standing 6 mm deep could lean 14°. A part that isn't held keeps going; on the flat
  slabs, every part that moved went 80 mm in under a second. The largest moves with the fixtures were
  2.9 mm (the collar alone at the station) and 4.6° (the strap in its nest), so every part would pass at
  3 mm and 5° as well.
- **The nests and the station are height fields in 1 mm cells.**
  - At the printed 0.5 mm cells, one step took 0.2–2 s.
  - Each fixture is cut again for the physics, the same way, by the convex pieces of what it holds. The
    pieces stand up to 3.5 mm proud of a part in its hollows.
  - The cut is 1.5 mm wide, because a height field's triangles reach a cell into a pocket's corners.
- **The stand jig is boxes,** one per run of equal cells, as it prints, at the printed clearances. The
  legs are boards, in sockets 0.3 mm a side and 60 mm deep.
  - Against the height field, one of the long boxes the back bracket collides as came back 140 mm deep on
    the wrong side, and threw the bracket off its posts. Box against box doesn't do that.
  - In the height field's 1.5 mm, the legs leaned 3–4° and swung their tops 6–7 mm.
- **The back bracket and the Base collide as boxes on the stand,** one per run of their own 1.5 mm columns.
  The boxes keep the bracket's slot for the back leg and the Base's holes open; convex pieces fill them. In
  their nests nothing passes through those, so there they are convex pieces.
- **No noslip pass, and a 0.05 mm contact margin.**
  - A flat part resting on a height field makes 50 contacts per convex piece. The noslip pass's matrix of
    them outgrew memory: 3,100 contacts under the back bracket. Without that pass, friction creeps a
    little, which only makes a part likelier to move.
  - At a 0.2 mm margin, every face resting 0.4 mm over a nest's floor counted as a contact.
- **At the station, the collar, the solenoid and its strap are one body** once the strap is on, and the
  auger joins them: their convex pieces overlap round the pegs and in the collar's bore. So the solenoid on
  its pegs before its strap goes on isn't checked, and nor is the auger in the bore.

**Still held only by friction:**

- **The auger, back along its own path.** Its gear stops it sliding further into the collar, but only
  friction stops it sliding back out the 95 mm it came in. That is for the few seconds between the arm
  letting go of it at the station and taking the collar's ears, and while it is carried in the collar's
  bore. Carried 5° outlet-down, the gear would rest on the collar instead.
- **The push pins**, which hold by their fit, as in #193.

### What is solved and checked

- **Every pose is inverse kinematics** on Menagerie's PiPER. J5 stays within 69°, and J6 within −55…+180°,
  the limit set out under [the earlier cell](#the-earlier-cell-four-screws-and-a-bit-ratchet). Every step reaches.
- **Each grasp is found on the part's own mesh,** with the fingers closed onto it until they touch. The
  fingers', palm's and camera mount's meshes are then checked against the parts around them, at the pick
  and along the insertion line.
- **Every second frame is checked for contact** with python-fcl:
  - the arm against everything but the part it holds, the fixtures included;
  - that part against everything else, until its insertion line starts.

  The doser's parts are cut to 8,000 faces each for this check. A touch against a fixture, which clears its
  part by only 0.4 mm, is checked again with the part's full mesh. The fixtures are the printed 0.5 mm cells.
  The insertion lines themselves are [check_doser.py's](arm-doser/README.md#checks). Results are in
  [`full-assembly/plan.json`](full-assembly/plan.json).

**What planning found:**

1. **The arm can't hold its tool level near the bench.** At 5–10 cm above the bench and 20–36 cm out, the
   tool tilts from straight down by at most:
   - 45–75° away from the arm;
   - 0–45° sideways;
   - 0–15° back toward the arm.

   That rules out two steps of arm-doser's first plan:
   - screwing the cap on in 80° strokes of J6, about the auger's level axis;
   - a tapper station with the collar flange-down, whose ears would then point sideways.

   Instead:
   - **The tapper is built on the auger,** at the auger station, lying as it will in the doser.
   - **The cap goes on arm-doser's other way.**
     - The arm holds the cap still by its lugs, on the start of the thread.
     - The doser's own stepper turns the auger 7 turns into it.
     - The arm follows the cap the 25 mm it moves.

     That needs the stepper wired, so it comes after a person's soldering and wiring.
2. **The doser is turned half round,** so level x and y run along world −x and −y. The collar's ears lean
   toward level −x, and the collar clip and the auger and tapper go in along them. Turned this way, the
   arm tilts its tool outward to follow them, not back toward itself.
3. **The plate goes on bare,** then the hinge caps, then everything that sits on it
   ([why](arm-doser/README.md#how-the-arm-builds-it)).
4. **Some parts are let go short and pressed home:**
   - four of the 12 pins, let go 4 mm short;
   - both hinge caps and the solenoid, let go 8 mm short;
   - the collar clip, let go 4 mm short.

   Held all the way in, these parts would bring Menagerie's fingertips, 20.6 mm wide at the tip and 30 mm
   at the TCP, onto the parts around before they seated. So the gripper lets go short, closes, and pushes
   the part home. It pushes with its fingertips, or with the side of its closed fingers for
   the back leg's two sideways pins.
5. **The legs stand in a well through the bench,** so the Base's underside is at the bench top. The well
   is 380 × 435 mm (level x −205…175, y −290…145) and 285 mm deep, wide enough for the fingers to follow
   the legs' pins below the bench top. Its near edge is 8 cm from the arm's axis, 4 cm in front of its
   base.
6. **Joint use, in the real arm's degrees:**
   - **J1:** −149…150°.
   - **J5:** up to 69°, its limit.
   - **J6:** −47…124°, outside the camera cable's −52…+38° window (PR #83) on 16 of the 32 steps.
7. **The arm lifts 8 cm before each swing, and backs 5 cm off a part it has let go.** That was 5 cm and 3 cm.
   The auger lifts 12 cm, and comes down 10 cm onto its line behind the tapper. Lower, the joint moves
   swept the auger through the tapper, and parts in hand or open fingers across the parts round them.


**What the contact check still finds:**

- **The arm's links and the camera mount touch nothing, and nothing touches a fixture.**
- **The fingers touch a part four times,** for 0.3–0.9 s each:
  - **Steps 15 and 16, two of the leg pins:** a finger brushes the plate, then the collar clip, where
    they wait in their nests.
  - **The solenoid onto its pegs** (step 27): a finger touches the collar.
  - **The strap pushed on** (step 28): both fingers touch the solenoid.
- **The part in hand touches something twice,** on 4 sampled frames each:
  - the second C-clip clips the first on its way;
  - the strap touches the solenoid as it comes to the start of its line.

Lifting 8 cm before each swing removed the earlier cut's touches on the joint moves between a tray and the
doser, and the back pin clipping the Base. The two touches at the nests come from nests packed close
together, and spacing them out should remove them. The station's are as before: the planner's grasp
checks flag both grasps, and a printed pusher or narrower fingers would help there.

**What this doesn't show:**

- **It's kinematic.** A grasp holds its part rigidly, and a snap is drawn going home. Forces, friction
  and the fingers' give aren't simulated here; [`deck_physics.py`](deck_physics.py) covers what holds a part
  that the arm has let go of or hasn't taken yet. The pins are held only by their 12 mm heads, so they
  could slip; a printed pin carrier would be safer.
- **Menagerie's stock fingers,** not the lab's 162 mm finger sleeves ([`monday/`](monday/README.md)).
  The grasps, the reach and the finger slots would change with the sleeves.
- **Not the lab's cell.** J1 swings through ±150°, but [`monday/`](monday/README.md)'s cell keeps it to
  −20…+70°, between the black shelf and the A1 mini. This bench has a well cut through it, and nests and
  an auger station wherever the arm reaches. Each part lies in its nest at the angle the arm takes it;
  the collar, for one, lies tilted 18°. The jig's posts stand 280 mm tall from the well's floor and would
  screw to its sole plate.
- **Nothing here has been printed or sliced,** fixtures included. Each nest prints flat on its base. Drawn
  solid, the nests are 3.6–294 cm³ each (1,345 cm³ in all), the auger station 243 cm³ and the stand jig
  1,480 cm³ ([`fixtures/index.json`](full-assembly/fixtures/index.json)). Sparse infill would print them in
  a fraction of that.
- **A person still:**
  - sets out the jig, the nests and the station, and loads the parts (the video's first 15 s);
  - centres the servos and presses their pinions on;
  - does the soldering and wiring.

  The stepper comes with its pinion on as well: arm-doser presses it on at a lever press, which isn't
  planned here.

## Physics

Every part the arm handles is a free body with mass, friction and contacts: the plate, the
NEMA-11 (180 g) and the clip. The plate's mass, centre of mass and inertia are the printed part's,
summed over the beads of its Bambu Studio slice with the supports off: 68.3 g for the changed plate
and 63.1 g for powder-doser's, where solid they would be 124 and 116 g
([Sliced in Bambu Studio](#sliced-in-bambu-studio)). A part that nothing holds up falls or tips, and a part the arm bumps
moves. The finished sub-assembly is carried to the outbox by its motor, so the plate hangs on the
clip's tongue and the rails: nothing welds it to the motor. On the way, the plate turns at most 1.7°
on the motor, the bore's centre moves at most 1.1 mm from its seat, and it ends 0.64 mm along the
motor's axis, inside its 0.7 mm of play to the stop (`carry_check()`, which each run prints). With
the old 75 g estimate it was 1.9° and 1.2 mm, and the same 0.65 mm.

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
dropped 9.7 mm and tilted 25.2°. On the saddle it drops 0.4 mm and tilts 0.4°.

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
- **Fix the fixtures down.** The simulation holds the nest and racks still. On the real table they
  drop into a printed grid that is screwed to it once, on feet in each cell
  ([Fixing the fixtures to the table](#fixing-the-fixtures-to-the-table)). The layout constants in
  `animate_station.py` don't include the grid's 10.75 mm yet.
- **These parts have not been printed or tried on the arm.** They are first designs taken from the
  model.
- **Three more fixtures aren't designed yet.** The print tray, the motor bin and the outbox are
  flat placeholders in the simulation, with each plate and motor already where the arm reaches for
  it. On a real bench they need pockets or slots that put each part in a known place.

The wrist camera mount (PR #10's design, in the model) is the cell's other printed part. It is
already installed on the arm, so it isn't in `printed/`.

## Printing it, fixing it to the table, and keeping heat out of the cell

### Sliced in Bambu Studio

Every printed part here is sliced by Bambu Studio 2.09.02.62, the Linux AppImage of the GUI, run
from its own command line: [`bambu_slice.py`](bambu_slice.py). It slices with the same engine and
Bambu's own system presets (A1 mini or H2D, 0.4 mm nozzle, 0.20 mm Standard, Bambu PLA Basic or
PETG HF, Textured PEI plate), and it reads the G-code back. The results are in [`sliced/`](sliced):
a `.gcode.3mf` for each part and [`slicing.json`](sliced/slicing.json) with the time, the grams,
the supports, and the volume of each feature (walls, infill, supports). Each `.gcode.3mf` marks the
settings it changes from the stock preset, so Studio's GUI opens it with those changes in place and
a person can check it and send it with `@claude-print`.

![Bambu Studio's GUI with the changed plate's file open in Preview: 73.70 g with 5.38 g of supports, 2 h 32 min, and its 3 wall loops marked as changed from the stock preset](sliced/studio_preview.png)

Opened in the GUI (here on the runner's virtual display, before the 21 Dec re-slice below), the
changed plate's file showed the 73.70 g and 2 h 32 min of its slice then, with its changed settings
marked: the process reads `* 0.20mm Standard @BBL A1M` and the wall loops are in orange.

Every file in `sliced/` was re-sliced on 21 Dec with its printer's own start G-code, which loads the
filament from the AMS, wipes the nozzle and draws its purge line on the bed. Before then each started
with Studio's generic start G-code, which loads no filament and draws its purge line past the A1 mini's
bed. The parts and settings are the same, apart from the back chamfer that the changed plate and the
wall test print got that day. The times below are Studio's whole estimate. That includes the printer's
start sequence (about 6 min on the A1 mini) and its timelapse move at each layer, which Studio counts
but the printer only makes with timelapse recording on.

The check: powder-doser's plate, re-sliced with the lab's own settings from its
[print record](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ceda392b2cdfbc1027f39af57b07fbee4aa6/docs/new-dosers/print-files/mounting_plate_one_piece_print.json)
(3 walls, 25 % grid, tree supports from the plate only, 30°), gives 68.67 g with 5.61 g of
supports and 2 h 29.3 min of printing in the G-code's header (2 h 35.2 min with the start sequence).
The lab's own slice of it, in Studio 2.08, gave 68.71 g with 5.66 g of supports and 2 h 26.3 min
(2 h 23 min in Studio's panel).

| Part | Printer, filament | Settings | Time | Filament | Supports |
|---|---|---|---|---|---|
| powder-doser's plate, as it is | A1 mini, PLA | the lab's: 3 walls, 25 % grid, tree supports | 2 h 35 min | 68.7 g | 5.6 g |
| The changed plate ([`dfa/`](dfa)) | A1 mini, PLA | the same | 2 h 43 min | 73.7 g | 5.4 g |
| The changed plate | H2D, PLA | the same | 2 h 26 min | 73.6 g | 5.3 g |
| The changed plate, breakaway supports | H2D, PLA + Support for PLA | the same; the supports' top layers in Support for PLA, no gap | 3 h 29 min | 83.9 g + 4.6 g | 5.0 g |
| Wall test print | A1 mini, PLA | the lab's, no supports | 53 min | 17.9 g | none |
| Motor clip | A1 mini, PETG HF | 3 walls, 100 % | 20 min | 4.9 g | none |
| Motor clip, Studio's stock settings | A1 mini, PETG HF | 2 walls, 15 % grid | 18 min | 2.6 g | none |
| Nest | A1 mini, PLA | stock | 1 h 11 min | 51.9 g | none |
| Clip rack | A1 mini, PLA | stock | 42 min | 21.1 g | none |
| Grid tile, 4 × 4 ([below](#fixing-the-fixtures-to-the-table)) | A1 mini, PLA | stock | 2 h 18 min | 82.6 g | none |
| Nest on grid feet | A1 mini, PLA | stock | 2 h 24 min | 93.3 g | none |
| Clip rack on grid feet | A1 mini, PLA | stock | 1 h 32 min | 51.0 g | none |
| Datum bin | A1 mini, PLA | stock | 26 min | 9.9 g | none |

`slicing.json` also has each part sliced again with tree supports allowed anywhere, to ask Studio
whether a part needs any: only the plate does. The fixtures on grid feet would get about 1 g under
the magnet pockets in their feet, which bridge without it.

As sliced, the changed plate is 68.3 g once its supports are off; solid, it would be 124 g. Its
walls and solid skins put its centre of mass 1.4 mm from the solid part's. The simulation takes the
plate's mass, centre of mass and inertia from the slice (`bambu_slice.py --mass`, into
`slicing.json`), for each design's plate ([Physics](#physics)). Until now it used a 75 g estimate
with the original plate's centre of mass for both, 5.4 mm from the changed plate's. The clip is
4.93 g at 100 % infill, and the simulation's 5.1 g.

### Supports, and taking them off

![Each plate's toolpaths from above and from the side, supports in orange](sliced/plate_supports.png)

Only the doser plate needs supports. It prints with its slab flat on the bed and its two gears
standing up past the slab's end on their links, so the gears' lower teeth and the two hinge knuckles
hang in the air. With the lab's settings, Studio grows trees to them from the build plate:

- **Under each gear's lower teeth**, up to about 35 mm. The teeth are the gears' working faces, so
  where a tree touched them, scrape or file off what's left before the gear meshes.
- **Under the two hinge knuckles**, which start in mid-air 28 mm up, to about 38 mm.
- **On powder-doser's plate, one more, up into the 22 mm motor bore** (to 46 mm). The changed
  plate's slot takes the bore's top away, so that tree is gone, and the motor's seat comes off the
  printer as printed.

**Taking them off is a person's job at the printer, and needs no jig.** The trees touch only the
gears' lower teeth and the knuckles' undersides, all on the outside of the part, so they snap or
twist off with fingers or flush cutters when the plate comes off the build plate, before it goes
to the arm. That also keeps the arm from ever handling a plate with supports on, which would change
how it sits in its nest. The arm isn't suited to it anyway: a tree needs a twist while the plate is
held firmly, and the PiPER carries 1.5 kg.

**For clean teeth, print the supports' top layers in Bambu Support for PLA on the H2D.** It
barely sticks to PLA, so it is printed touching the teeth, with no gap, and still lifts off,
leaving a smoother tooth than PLA supports do. It costs 1 h 4 min, 10 g of PLA and 4.6 g of Support
for PLA over PLA alone on the H2D, almost all of it in the prime tower that each nozzle change
primes. The print uses both of the H2D's nozzles, so by this repo's printing rule both must be 0.2
or 0.4 mm.

**Could the plate print without supports?** Only with changes to powder-doser's design: the
knuckles would need something under them, such as a rib down to the slab where the hinge leaves
room for one, and the gears would have to print lying flat, as separate parts. That is for
powder-doser to weigh; nothing here changes them.

### The clip as printed, in finite elements

![The clip's leg as sliced, bead by bead; how full of plastic each voxel is; the strain along the leg as it spreads 0.6 mm over the wall; and its stiffness modelled four ways](fea/as_printed_leg.png)

The clip check took each leg as a solid 1.2 mm PETG cantilever with E = 2.0 GPa. A printed leg is
beads, so [`as_printed.py`](as_printed.py) builds the leg from the sliced G-code instead and solves
it in CalculiX:

1. Each extruding move becomes a bead: a strip as wide as the move's extruded area over the layer
   height (the spacing Studio uses), one layer high, with round ends.
2. The beads are rasterized at 25 µm and averaged into 0.1 × 0.2 mm voxels, one layer high, so each
   voxel knows how full it is. Walls, gap fill, sparse infill and the gaps between beads are where
   the G-code puts them.
3. CalculiX's C3D8I bricks solve the voxels, each with PETG HF's own stiffness scaled by its fill,
   in the layer and across it (transversely isotropic). The values are from Bambu's data sheet for
   [PETG HF](https://cdn.shopify.com/s/files/1/0584/7236/6216/files/Bambu_PETG_HF_Technical_Data_Sheet.pdf):
   1.81 GPa along the layers and 1.54 GPa across them. They are from printed, annealed bars at
   100 % infill, so they are an upper bound for a real part.

The cap and tongue are clamped 6 mm in from the leg, and the barb is pushed out. The numbers are in
[`fea/as_printed.json`](fea/as_printed.json).

| The leg | Stiffness at the barb | Relative to the clip check |
|---|---|---|
| Cantilever formula, solid, E = 2.0 GPa (the clip check) | 1.995 N/mm | 1 |
| FE of the solid CAD, E = 2.0 GPa | 1.76 N/mm | 0.88: the leg's root gives a little, where the formula clamps it |
| **FE as sliced: 3 walls, 100 % (the print file)** | **1.43 N/mm** | **0.72** |
| FE as sliced: Studio's stock 2 walls, 15 % grid | 1.38 N/mm | 0.69 |

- **Why 0.72.** The leg is all walls: two outer walls and a line of gap fill, the same with
  Studio's stock settings, so the infill setting doesn't reach it. The round beads leave gaps
  between them, so the section is 1.15 mm² per mm of width, not 1.2, and its second moment
  0.129 mm⁴ per mm, not 0.144 (0.89). PETG HF prints at 1.81 GPa, not 2.0 (0.91). And the leg's
  root gives the same 0.88 as the solid one's: 0.89 × 0.91 × 0.88 = 0.72.
- **Stress.** Spreading the leg the 0.6 mm it takes to clear the wall strains it 0.51 % at its root,
  0.59 % at the most. That is 10.0 MPa along the beads, against PETG HF's 34 MPa (a factor of 3.4),
  and 3.2 MPa across the layers, against 23 MPa (7). Its elongation at break is 8.6 % along the beads.
- **More infill hardly helps the leg.** The leg is the same walls either way. 100 % fills the cap
  that the leg's root is anchored in, which only takes it from 1.38 to 1.43 N/mm.

The clip check rerun with these stiffnesses (`as_printed.py --clip-check`, which runs
`clip_press.py`'s press, pull and gear load with its leg's hinge set to each stiffness;
[`fea/clip_press_as_printed.json`](fea/clip_press_as_printed.json)):

| Test | Clip check (2.0 N/mm) | As sliced (1.43 N/mm) |
|---|---|---|
| Press, peak, friction 0.2 / 0.35 / 0.5 | 3.2 / 4.6 / 6.9 N | 2.3 / 3.3 / 4.6 N |
| Drag down the channels, friction 0.35 | 1.0 N | 0.7 N |
| Pull, friction 0.35 | held at 60 N | held at 60 N |
| Pull, no friction | let go at 24.3 N | let go at 17.5 N |
| Gear load, tilted 30°, friction 0.35: the legs' spread | 0.002 mm | 0.003 mm |
| The same with no friction (0.6 mm lets it go) | 0.25 mm | 0.40 mm |

So the printed clip goes on more easily and still holds wherever there is friction between the
parts. With none at all, its margin under the gear's worst load is smaller: 0.40 of the 0.6 mm.
Measure it on a printed clip: push a leg out at its barb with a force gauge, or press a clip onto
the wall test print on a kitchen scale. The data sheet's bending modulus (2.05 GPa along the layers)
is 13 % higher than the tensile one used here, which would put the leg at about 0.81 of the clip
check's.

**The let-go map with the printed leg.** `as_printed.py --clip-check` also reruns the clip check's
map of where the fingers can let the clip go (15 places, three frictions on the wall) at 1.43 N/mm,
both as planned and with the tongue 0.5 mm behind the wall:

![The let-go map with the leg as sliced](fea/clip_window_as_printed.png)

| The clip went on, of 15 places | Friction 0.2 | 0.35 | 0.5 |
|---|---|---|---|
| As planned, solid leg (the clip check's map) | 11 | 15 | 7 |
| As planned, leg as sliced | 12 | 13 | 8 |
| Tongue 0.5 mm behind the wall, solid leg | 12 | 15 | 15 |
| Tongue 0.5 mm behind the wall, leg as sliced | 12 | 15 | 15 |

- **As planned, the softer leg loses two places at friction 0.35.** Let go 1.0 mm sideways and
  0.25 or 0.5 mm toward the pinion, the clip rolls off the wall, as it does from 1.0 mm sideways at
  friction 0.2. It gains one place at friction 0.2 and one at 0.5 where the solid leg stuck, and
  where it goes on it takes less force: at most 2.3, 5.0 and 12.3 N, against 3.2, 6.6 and 17.0 N.
- **With the tongue 0.5 mm behind the wall, the printed leg changes nothing.** The same 42 of 45
  places go on, the same three roll off at friction 0.2, and the press takes at most 2.3, 4.1 and
  8.7 N, against 3.2, 5.8 and 12.2 N.

So the printed leg's stiffness is one more reason to try the tongue gap first.

### Fixing the fixtures to the table

![The table grid: tiles under the nest, the clip rack, the print tray and the motor bin, with the arm's reach](dfa/tooling/grid/layout.png)

The one-time change to the table is a printed grid that every fixture drops into, built by
[`table_grid.py`](table_grid.py) into [`dfa/tooling/grid/`](dfa/tooling/grid):

- **Tiles screwed to the wooden table.** Each 4 × 4 tile is 168 mm square and 7.65 mm thick. It has
  a countersunk hole for a 4 mm (#8) wood screw in each corner cell and in a middle cell, five in
  all. Neighbouring tiles line up on 2 × 12 mm dowel pins, two per shared edge. Nothing has to be
  drilled to a tolerance and nothing hot is involved: the tiles carry the precision. Put the pins in
  before the screws, so the screws pull already-aligned tiles down.
- **The grid is Gridfinity's** (42 mm cells, its socket profile and its magnet positions, from
  [gridfinity-rebuilt-openscad](https://github.com/kennetek/gridfinity-rebuilt-openscad/blob/910e22d/src/core/standard.scad),
  MIT), so stock Gridfinity bins fit it too, for screws, nuts and tools.
- **Fixtures stand on feet**, one per cell. They are Gridfinity's foot but 41.8 mm across, not
  41.5 mm, so a fixture sits within 0.1 mm a side instead of 0.25 mm. That matters for where the arm
  lets go of the clip. The 45° flanks centre a fixture as it is set down, so it lifts out and drops
  back in from above. Four 6 × 2 mm magnets per cell, in the tile and in the foot, can hold it down:
  Gridfinity's 6.5 mm pockets take them with a drop of glue.
- **The arm finds the grid from two datum bins**, one cell each with a 30 mm square post centred
  on the cell. It closes its fingers on each post, once each way, to find the post's centre. Put
  them in cells far apart. After that, every fixture's place is known from its cell, and a fixture
  that is moved goes back to the same place.

| Part | Print | Size (mm) | Files |
|---|---|---|---|
| Grid tile, 4 × 4 | 10 for the layout above, flat | 168 × 168 × 7.65 | [STL](dfa/tooling/grid/grid-tile-4x4.stl), [STEP](dfa/tooling/grid/grid-tile-4x4.step) |
| Nest on feet, 3 × 4 cells | 1, flat | 125.8 × 167.8 × 23.75 | [STL](dfa/tooling/grid/nest-on-grid-3x4.stl), [STEP](dfa/tooling/grid/nest-on-grid-3x4.step) |
| Clip rack on feet, 2 × 3 cells | 1, flat | 83.8 × 125.8 × 27.75 | [STL](dfa/tooling/grid/clip_rack-on-grid-2x3.stl), [STEP](dfa/tooling/grid/clip_rack-on-grid-2x3.step) |
| Datum bin | 2, flat | 41.8 × 41.8 × 19.75 | [STL](dfa/tooling/grid/datum-bin-1x1.stl), [STEP](dfa/tooling/grid/datum-bin-1x1.step) |

Hardware for the layout above: 50 countersunk wood screws (4 × 20 mm), 24 dowel pins (2 × 12 mm)
for its 12 shared edges, and optionally 6 × 2 mm magnets, 8 per cell a fixture stands on (160 for
the nest, the clip rack and two datum bins). The ten tiles take about 23 h and 0.83 kg of PLA, one
at a time on the A1 mini or two at a time on the H2D.

What it changes in the cell:

- **The fixtures snap to the grid.** The nest stays where the model has it, and the grid is laid
  out from it. The clip rack moves 2 mm. The print tray and the motor bin, still flat placeholders,
  move 15 and 25 mm and become grid fixtures of 8 × 5 and 3 × 5 cells. The tiles stay 100 mm clear
  of the arm's axis. Weston Robot's docs give the PiPER's base as 4 × M5 on a 70 mm square; AgileX's
  own manual didn't download, so measure the base before laying out the tiles.
- **Everything on the grid sits 10.75 mm higher** (the tile's 3 mm floor, the 4.75 mm feet and a
  3 mm base plate). The layout constants in `animate_station.py` don't include that yet, so the
  simulation and the plans need rerunning with it before the grid is printed.
- **Why not drill the table instead?** A pattern of threaded inserts in the wood, like an optical
  breadboard, holds harder, but it needs drilling to a jig, and every fixture needs bolting down
  by a person. The grid needs neither, it can be laid out again, and the arm can move a fixture.

### Heat-set inserts, and the soldering station

**The soldering station in the model wasn't used by anything.** It was scenery: it stood 0.58 m
from the arm's axis, out of its reach, and neither plan touched it. It is now out of the model, so
the cell has no heater in it. Keep it that way: no soldering iron or heat-set tool on the arm's
table.

**There is no low-temperature heat-set insert.** An insert holds because the plastic round it
melts, flows into its knurls and sets, so the insert has to be hot enough for the plastic to flow,
around its printing temperature. Published guidance:

| Source | Insert temperature |
|---|---|
| [CNC Kitchen](https://www.cnckitchen.com/blog/tipps-amp-tricks-fr-gewindeeinstze-im-3d-druck-3awey) | 10 to 20 °C over the print temperature: about 225 °C for PLA, 245 °C for PETG |
| [Prusa](https://www.prusa3d.com/product/heat-set-inserts-m3-standard-100-pcs/) | the print temperature + 10 °C |
| [PEM](https://www.pemnet.com/products-overview/products-threaded-inserts/threaded-inserts-ultrasonic-heat-staking-inserts/), heat staking | about 20 °C over the melt, for plastics that crystallize; for PLA, which melts near 160 °C, that would be about 180 °C |
| [CNC Kitchen's 2019 test](https://www.cnckitchen.com/blog/threaded-inserts-for-3d-prints-cheap-vs-expensive) | went in at 210 °C in PLA "with minimal force", and held 181 kg |
| A soldering iron, as usually set ([Spirol](https://www.spirol.com/resources/white-papers/how-to-select-a-threaded-insert-for-your-3d-printed-assembly/)) | 343 to 399 °C |

So an insert tool can run about 120 to 220 °C cooler than a soldering iron, but not cool: 180 to
225 °C for PLA. For the wooden table, that is below wood's ignition from a short contact (about 300
to 365 °C at the surface with a flame present,
[Babrauskas 2002](https://doi.org/10.1177/10423910260620482); 300 to 400 °C in the USDA's
[Wood Handbook](https://research.fs.usda.gov/treesearch/37415)), but not far below paper's and
cotton's in slow heating (218 to 246 °C for papers, 241 °C for cotton flannel,
[Graf 1949](https://ir.library.oregonstate.edu/downloads/fj236300t)). Over months, wood held at
77 °C or more can char and ignite ([Babrauskas, Gray and Janssens 2007](https://doi.org/10.1002/fam.929)),
so nothing warm should rest on the table long-term either.

**Safer by design, if inserts are used at all:**

- **Install them off the arm**, at a bench, by a person, as a batch: the plates are printed in
  batches anyway. That keeps the hazard where someone is watching it.
- **A heater that can't run away.** A PTC ceramic heater limits itself: its resistance rises
  steeply at its Curie point, so its power falls until it balances its losses
  ([Murata](https://www.murata.com/en-global/products/thermistor/ptc/overview/basic/about)). The
  hottest stock elements reach 230 to 280 °C at the surface
  ([TDK](https://www.tdk-electronics.tdk.com/download/2852468/752b2fd3eacc42ead490598c9350ca6c/ptc-heating-presentation.pdf)),
  so one picked to settle near the insert's 220 to 230 °C can't reach soldering temperatures, and
  it has no controller to fail. It still burns skin and can scorch paper, so the measures below
  still apply. We found no insert tool built this way, so it would be a build: a PTC element clamped
  to an insert tip.
- **Whatever heats it:** a thermal fuse in series, a timer that cuts the power after a few minutes
  idle, a metal or ceramic stand and base (not the wooden table), and a guard round the tip, as on
  a press.
- **Heat only the insert.** Induction heats the insert itself, in 1 to 12 s, but its heat stations
  are 1 to 7.5 kW industrial units
  ([Ambrell](https://www.ambrell.com/hubfs/Ambrell_PDFs/411-0172-10.pdf)). Ultrasonic insertion
  melts the plastic by friction with no hot tool, but its machines cost about twice as much as
  heat-staking ones and a horn often over $1,000
  ([Spirol](https://www.spirol.com/resources/white-papers/heat-vs-ultrasonic-installation-of-inserts/)).
  Both are more than this needs.
- **The printer's own hot end.** A printer is already built to hold 200 to 300 °C unattended, with
  its firmware watching the heater, and the H2D is enclosed. G-code could heat the nozzle, lower it
  onto an insert sitting in its hole and press it in, with the part held in a jig on the bed. It is
  only a proposal so far, with no working system
  ([Fabbaloo, 2025](https://www.fabbaloo.com/news/automating-heat-set-inserts-using-a-3d-printers-hot-end)),
  and pressing on the nozzle could damage the hot end.

**Or no heat at all.** For the joints where a nut goes under the plate (the C-clips and the
tap-collar base in [the joint table](#the-rest-of-the-doser-joint-by-joint-not-modelled)), these
need no heat:

| Option | Changes to the plate | What it holds | Who does it |
|---|---|---|---|
| **Hold the locknut in the nest.** The nest gets a hex pocket under each hole. A locknut goes in each pocket, the plate goes on the nest, and the screw goes in from above while the pocket keeps the nut from turning. The nuts leave with the plate | none | as now | a person or the arm drops the nuts in; the arm or a person drives the screws |
| **Screws straight into the printed hole** (thread-forming, or plain M3 into a 2.7 mm hole) | the holes shrink to a pilot: 2.3 to 2.6 mm for M3, from 0.75 to 0.85 of the screw's diameter in PET, ABS and PC ([TR Fastenings](https://www.trfastenings.com/Knowledge-Base/Fasteners-for-Plastic/Plas-Tech-30-installation-guide); PLA isn't listed) | pulled out at 142 kg in PLA, against 157 to 181 kg with inserts; but strips at about 1 N·m of torque, against 3 to 4 N·m ([CNC Kitchen](https://www.cnckitchen.com/blog/threaded-inserts-for-3d-prints-cheap-vs-expensive)) | the arm or a person, from above |
| A nut pressed into a hex pocket in the plate | a pocket under each hole | 166 kg in PETG, stripping at about 2 N·m ([CNC Kitchen](https://www.cnckitchen.com/blog/helicoils-threaded-insets-and-embedded-nuts-in-3d-prints-strength-amp-strength-assessment)) | a person presses the nuts in, then from above |
| Self-tapping or press-in inserts | a larger hole | press-in M3s need 1.3 to 2.7 kN to install ([PEM](https://www.pemnet.com/products/product-finder/ipb-m3/)); self-tapping ones can back out of parts taken apart (Spirol) | a person, with a press or a driver |

An M3 nylon-insert locknut is 5.5 mm across its flats and 3.4 to 4.0 mm tall
([ISO 10511](https://fasten.it/en/norms/norm/din_en_iso_10511), DIN 985). Turning it along the screw
against its nylon ring takes at most 0.43 N·m the first time (ISO 2320's prevailing torque for M3,
[table](http://www.fasteners.eu/tech-info/ISO/2320)). Snugging it against the printed parts adds to
that, but a printed hex pocket only strips at about 2 N·m, so a pocket in the nest can hold the nut
while the screw turns.

**The recommendation: hold the locknuts in the nest.** It needs no heat and no change to the doser,
it keeps the locknut that powder-doser chose, and the nest is printed tooling that can be changed
freely. The nest's floor has to be deeper under those holes, for the nut and the screw's end. If
powder-doser would rather change the plate, screws straight into printed pilot holes are the next
simplest, as long as they aren't over-tightened or taken out many times. Heat-set inserts aren't
worth it here: they would need a hot tool in or near the cell for a joint that a nut in a pocket
holds as well.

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
| NEMA-11 of the earlier cell (28 × 28 × 32 mm), bit ratchet, bins, outbox | Placeholder shapes; masses estimated |
| Slicing: times, grams, supports, and the plates' mass, centre of mass and inertia in the simulation | Bambu Studio 2.09.02.62 with Bambu's own presets, in [`sliced/`](sliced) |
| The filaments' stiffness and strength | Bambu's data sheets for [PETG HF](https://cdn.shopify.com/s/files/1/0584/7236/6216/files/Bambu_PETG_HF_Technical_Data_Sheet.pdf) (V1.0) and [PLA Basic](https://cdn.shopify.com/s/files/1/0584/7236/6216/files/Bambu_PLA_Basic_Technical_Data_Sheet_bf3411ce-be39-4db7-9669-1b4671d2196b.pdf) (V3.0): printed, annealed test bars |
| The table grid | Gridfinity's profile; the table itself, and the PiPER's base on it, aren't modelled |
| Stock counts, reorder points and the reorder draft | Illustrative |

## Running it

```bash
pip install mujoco pillow numpy cadquery    # CadQuery tessellates the camera mount and the motor, once
sudo apt-get install -y libegl1 libegl-mesa0 gifsicle fonts-dejavu-core   # headless Linux
MUJOCO_GL=egl python doser_dfa.py           # dfa/: the changed plate, the clip, the test print, checks.json, the figure
MUJOCO_GL=egl python clip_press.py          # dfa/: the clip check's GIF, charts and clip_press.json (8 min)
MUJOCO_GL=egl python clip_press.py --prongs # dfa/clip_prongs.json: plain fingers against pronged fingertips
MUJOCO_GL=egl python clip_press.py --tongue-gap   # dfa/clip_gap.{json,png}: the map, the tongue 0.5 mm off the wall
MUJOCO_GL=egl python clip_press.py --gap-checks   # dfa/clip_gap_checks.json: both clips, and the stability check (5 min)
MUJOCO_GL=egl python doser_dfa.py --gap-figure    # dfa/clip_gap_compare.png (needs trimesh, shapely, matplotlib)
MUJOCO_GL=egl python animate_station.py --out station_concept.gif --stability-check stability_check.gif
MUJOCO_GL=egl python animate_station.py --design current --out station_concept_screws.gif --tip-check tipping_check.gif
MUJOCO_GL=egl python animate_station.py --no-compare --preview 0,100,200   # PNG stills only
MUJOCO_GL=egl python printed_tooling.py --design dfa   # dfa/tooling/: STL + STEP, tooling sheet, build plate
MUJOCO_GL=egl python printed_tooling.py                # printed/: the earlier cell's tooling
MUJOCO_GL=egl python table_grid.py     # dfa/tooling/grid/: the grid tile, fixtures on feet, datum bin, layout
python bambu_slice.py --install        # Bambu Studio's AppImage (about 190 MB), once
python bambu_slice.py                  # sliced/: every printed part, slicing.json, plate_supports.png
python bambu_slice.py --mass           # only the plates' mass properties, from the slices in sliced/
python bambu_slice.py --only motor-clip-gap motor-clips-both   # just the second clip, and both clips on one plate
sudo apt-get install -y calculix-ccx
python as_printed.py                   # fea/: the clip's leg as sliced, in CalculiX (6 min)
MUJOCO_GL=egl python as_printed.py --clip-check   # fea/clip_press_as_printed.json, clip_window_as_printed.png (5 min)
MUJOCO_GL=egl python short_doser.py    # short-doser/: the short doser, from #193's parts exported from Onshape
MUJOCO_GL=egl python from_scratch.py --cad          # from-scratch/: the motor bin on grid feet
python from_scratch.py --slice all                  # from-scratch/sliced/, queue.json: every plate, for the A1 mini
MUJOCO_GL=egl python from_scratch.py --still 0,900  # PNG stills
MUJOCO_GL=egl python from_scratch.py --video from_scratch.mp4 --workers 3   # the video (about 15 min on 4 CPUs)
(cd arm-doser && python fetch_193.py && python arm_doser.py && python short_auger.py)   # the parts, assembled, into /tmp/full-assembly/parts
MUJOCO_GL=egl python full_assembly.py --replan --no-check   # the plan alone (about 13 min)
MUJOCO_GL=egl python deck_fixtures.py            # the nests, station and jig, from the plan; fixtures/index.json (6 min)
python deck_fixtures.py --figure                 # full-assembly/fixtures.png
MUJOCO_GL=egl python full_assembly.py            # full-assembly/plan.json: the plan and its contact check, fixtures included
MUJOCO_GL=egl python full_assembly.py --no-check --stills 2000,4400   # PNG stills of those frames
MUJOCO_GL=egl python full_assembly.py --no-check --video /tmp/full-assembly/full-assembly.mp4 --workers 4   # about an hour on 4 CPUs
MUJOCO_GL=egl python full_assembly.py --no-check --storyboard 20,430,644,2994,5044,5690   # full-assembly/storyboard.png
pip install coacd manifold3d fast-simplification scipy embreex matplotlib   # for deck_fixtures.py and deck_physics.py
MUJOCO_GL=egl python deck_physics.py --as-planned   # full-assembly/physics_as_planned.json: without the fixtures
MUJOCO_GL=egl python deck_physics.py --fixtures --only stand   # physics_fixtures.json; also station, nests:1-4, nests:5-31
```

`full_assembly.py` keeps its plan in `/tmp/full-assembly/plan.pkl`, and a run without `--replan` reuses it.
With `--no-check`, it writes `plan.json` without its two contact sections, so run the checked one last.
`deck_fixtures.py` writes its fixtures to `/tmp/full-assembly/fixtures.pkl` and their STLs beside it, and the
other two read them from there. The nests' physics takes about 40 min on 4 CPUs, most of it the back
bracket's and the Base's. `fetch_193.py` needs the Onshape
API key pair.

`short_doser.py` reads #193's assembly (`a193.json`: each instance's transform) and every part's
STL from `/tmp/pd`, which this run exported through Onshape's REST API. That export script isn't in
this directory yet. `from_scratch.py` needs all of `short_doser.py`'s output, 61 MB of meshes, but
only `parts.json`, `assembly.json`, the figure and the new parts' STLs are committed. Until the
export is added, neither script runs on a fresh checkout. `from_scratch.py` also needs `doser_dfa.py`
and `table_grid.py` to have run.

`animate_station.py` builds the changed design by default. For the closing card it first runs
the earlier design's plan, without rendering it, to time it; `--no-compare` skips that. Run
`doser_dfa.py` first, since the animation loads the changed plate and the clip from `dfa/`.

`printed_tooling.py` runs the station's plan once (under a minute) for the in-use stills; pass
`--no-sim` to skip them. With PrusaSlicer installed (`sudo apt-get install prusa-slicer`), it also
slices each part (0.4 mm nozzle, 0.2 mm layers, 15 % gyroid, PLA) and adds the filament and time
to `parts.json` and the sheet. The committed sheets have none, because PrusaSlicer didn't finish
installing on the runner. Bambu Studio's numbers for every part are in [`sliced/`](sliced) instead, from
`bambu_slice.py`, which needs `doser_dfa.py`, `printed_tooling.py --design dfa` and `table_grid.py` to have run first.

The changed design's full run takes about 8 minutes on 4 CPUs, most of it rendering. It prints
the stability check's numbers, the parts' final positions, how far the plate moves on its motor
while it is carried, the arm time of each step and the arm's contact log. The script downloads the PiPER model, the doser meshes, the motor's STEP and
the camera mount's STEP, at the commits pinned above, into `/tmp/station-concept-cache` (set
`STATION_CACHE` to move it). The layout is the constants near the top of `animate_station.py`
(positions in metres from the arm's base axis), and the build sequences are `plan_dfa()` and
`plan()`.
