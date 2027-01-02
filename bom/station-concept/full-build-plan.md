# The rest of the build: a plan for the arm (#94)

So far the arm's share of a powder doser is one step, and only in simulation: it drops the
stepper motor into the [changed mounting plate](README.md#the-change-to-the-doser-a-stepper-the-arm-fits-without-tools)
and snaps a clip over it (about 30 s). A person still does the rest:

1. takes the prints off the printer and snaps off their supports;
2. presses a gear onto each motor;
3. fills the holders the arm picks from;
4. builds the rest of the doser: the tube, tapper, servos, hinge, stand, wiring and circuit board;
5. tests it.

This plan goes through each job: what makes it hard for the arm, and a fix for each problem.
Nothing in it has been built, printed or tried. [The order to do it in](#the-order-to-do-it-in) is at the end.

Almost every fix is one of three kinds:

- **Change the doser** so parts go in from above and click into place, with no screws, nuts or
  threads. These are powder-doser's parts, so each change is theirs to agree to, and each needs a
  test print and a dose test to show the doser still doses as well.
- **Add a printed station to the cell:** a jig that does what a second hand or a strong push would
  do, such as holding a nut, bending a build plate or pressing a gear.
- **Batch the fiddly work for a person.** Some jobs take a person minutes and would take months to
  automate, wiring above all. Those become a chore done ten dosers at a time.

![powder-doser's exploded view of the doser, each part's label tinted by who could fit it under this plan: blue for steps the arm has done, in simulation or on the real arm (the auger and the stepper), orange for the arm once the part changes or a printed station exists, aqua for a person for now](full-build-plan.png)

The picture is powder-doser's own exploded view of the doser
([`doser_193_exploded.png`](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/assembly/doser_193_exploded.png)),
with each label tinted by who could fit that part under this plan.
[`full_build_plan_figure.py`](full_build_plan_figure.py) draws it.

## The plan on one page

| Job | The hardest problem | The fix | Whose call | How big |
|---|---|---|---|---|
| [1a. Prints off the printer](#1a-getting-the-prints-off) | The arm is kept out of the printer, and can't reach down onto its bed | Swap whole build plates, and unload them at a bending station beside the arm | Sterling: where the printer sits, and how prints get started | Big: a new station, new code, the printer moved |
| [1b. Supports](#1b-snapping-off-the-supports) | Snapping one off takes two hands | Change the parts so they print without any | powder-doser | Small for each part |
| [2. Gear onto each motor](#2-pressing-the-gear-onto-each-motor) | A hard push, with the motor held still and the flat lined up | A printed lever press | | Medium |
| [3. Filling the holders](#3-filling-the-holders) | Bought parts come jumbled in bags | Magazines a person fills once a batch; printed parts go straight from the bending station | | Medium |
| [4a. Tube](#4a-the-tube-into-its-clips-the-arm-has-nearly-done-this-already) | Its gear has to mesh with the motor's as it goes in | Pointed tooth tips, so the teeth slide into mesh, and a camera check | | Small: the arm has done the push 182 times |
| [4b. C-clips](#4b-the-c-clips-onto-the-plate) | Screws with nuts underneath | Dovetail feet that click in | powder-doser | Small |
| [4c. Cap](#4c-the-augers-cap) | About 7 turns | A quarter-turn cap | powder-doser | Small |
| [4d. Tapper](#4d-the-tapper-the-solenoid-its-collar-and-the-collars-base) | Five screws, and its fit sets the taps | powder-doser's own plate-mounted tapper ([#203](https://github.com/vertical-cloud-lab/powder-doser/issues/203)), printed with the plate | powder-doser | Medium |
| [4e. Servos](#4e-the-servos-and-their-pinions) | They must be held rigidly, and nothing reads their angle | A person fits them to the Base in batches, centred; later, a drop-in pocket if it proves as stiff as screws | powder-doser | Medium, and the riskiest change |
| [4f. Hinge](#4f-the-hinge) | A long screw through three holes held in line | Pins that drop into open seats, and snap caps | powder-doser | Medium |
| [4g. Stand](#4g-the-stand) | Twelve bolts, and too tall for the arm | A person, last | | |
| [4h. Board](#4h-the-circuit-board) | Soldering | A person, in batches, away from the cell; later, ordered assembled | powder-doser | |
| [4i. Wiring](#4i-the-wiring) | Floppy leads and tiny plugs | A person; later, plugs that meet as parts go in | powder-doser | The hardest job here |
| [5. Testing](#5-testing-it) | Power, powder, and a balance that feels the arm move | A test stand with a dock, a sealed test auger, and a written pass rule | powder-doser: the pass rule | Big |

## Words used here

- **J1 to J6:** the arm's six joints, counted from its base. J1 turns the whole arm, J5 bends the
  wrist up and down, and J6 twists it.
- **Keep-out box:** a region the arm's code never moves into; here, the space round the printer.
- **G-code:** the list of moves a printer follows. The **end G-code** is the last few, run after a
  print finishes.
- **Build plate:** the thin, flexible steel sheet a print is made on. It sits on the printer's bed,
  held by magnets.
- **Supports:** extra plastic the printer adds under parts of a print that would otherwise hang in
  the air; they're snapped off afterwards.
- **Pinion:** the small gear on a motor's shaft. **20T, 44T:** 20 teeth, 44 teeth.
- **C-clips:** the two printed clips the doser's tube (the **auger**) snaps into.
- **Locknut:** a nut with a nylon ring inside that grips the screw so vibration can't loosen it.
- **Dovetail:** a flared tongue that slides into a matching slot and can't pull straight out.
- **Bayonet (quarter-turn) cap:** a cap that pushes on and locks with a short twist, like a camera
  lens.
- **Magazine:** a printed rack that holds many of one part, all the same way round, for the arm to
  pick from.
- **Tic, DRV8871:** small ready-made boards on the doser's circuit board: the Tic drives the
  stepper motor, and the DRV8871 drives the solenoid tapper.
- **LAN-only mode:** a setting where the printer talks only to computers on the lab's own network,
  not to Bambu's cloud.
- **PR #83, PR #114 and so on:** earlier pieces of work in this repo, each a pull request with its
  own code and notes.

## What the arm can and can't do

These limits are why the fixes below look the way they do.

| The arm | Source | So |
|---|---|---|
| has one hand with two fingers | | a printed fixture has to be the second hand: it holds the nut, the motor, the plate |
| twists its wrist (J6) only within a 90° window, because of the wrist camera's cable | [PR #83's `settings.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/settings.py#L161-L164) | no screws, nuts or threads, or else a ratchet at about 40 strokes a screw |
| can't feel | it reads its joint angles, how far its fingers are open, and its motors' currents. PR #83's [spike check](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/LIMITS.md) stops it when a joint's current jumps, but it's off for the pull out of the clips, where contact is expected, and it can't see a very slow push | parts should click against a stop, and a camera checks each step |
| lands about 10 mm from where it aims, until corrected | [PR #83](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/settings.py#L110-L116) | holders with lead-ins, and poses taught by nudging the arm ([PR #114](https://github.com/vertical-cloud-lab/robot-arms/pull/114)) |
| points straight down only low and close in. With the lab's 162 mm finger sleeves, and its wrist bent (J5) no more than 69°, its fingertips can be at most about 80–86 mm above the table, 200–300 mm out | [PR #114](https://github.com/vertical-cloud-lab/robot-arms/blob/c0ab101/PiPER%20Sandbox%20Scripts/Doser%20Assembly/README.md#straight-down-why-the-clip-is-carried-low) | everything it builds on has to sit low and close; the doser is built without its legs |
| carries 1.5 kg | [AgileX](https://global.agilex.ai/products/piper) | pressing goes through a lever |
| is kept out of the A1 mini's corner: J1 stays within −20° to +70°, and a keep-out box covers the printer | [PR #83](https://github.com/vertical-cloud-lab/robot-arms/blob/459196e/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/settings.py#L166-L183) | it needs a gated way in to unload the printer |
| works where nothing is hot | [fire safety](README.md#heat-set-inserts-and-the-soldering-station) | no soldering and no heat-set inserts in the cell |
| has done one assembly move nearly 200 times: putting the doser's auger back into a pair of clips. The trials database counts 182 of 184 tries as successes, but it counts a try as a success unless the script stopped it or someone marked it failed from the video | PR #83's cycle tests, in the [trials database](https://github.com/vertical-cloud-lab/robot-arms/blob/841d001/trials_db/README.md) | the tube is the closest step to done |

## 1. Taking prints off the printer, and their supports

### 1a. Getting the prints off

**Problems**

1. **The arm isn't allowed near the printer.** PR #83 measured the A1 mini's bed 0.3–0.6 m from
   the arm's base, at J1 −29° to −49°, 80 mm above the table. That is outside the arm's J1 window
   and inside its keep-out box, which are there so it never hits the printer.
2. **It can't reach down onto the bed.** At bed height the arm can point straight down only within
   0.33 m of its base, with the stock fingers ([PR #9's reach study](https://github.com/vertical-cloud-lab/robot-arms/blob/01e5a3e/robot-arm/enclosure/a1-mini/README.md#taking-the-print-off-the-bed-level-or-only-from-above)),
   and with the lab's long sleeves its fingertips can't point down from higher than about 80 mm at
   0.3 m out. A level grip, coming in from the side with the fingers flat or tipped down up to 10°,
   works from about 0.35 m out (0.50 m if they must be dead flat), but only on things within 35 mm of
   the bed's edge, because the gripper's body can't go over the bed (also PR #9, which used the
   stock 76 mm fingers, not the lab's sleeves).
3. **Prints stick to the plate.** A person bends the flexible plate and the parts pop off. Pulling a
   part straight off takes more force than the arm should use, and needs a second hand on the plate.
4. **Parts that pop off land anywhere.** Picking jumbled parts is much harder for the arm than
   picking parts lying where they were printed. The small parts (pinions, collar, cap) are the worst.
5. **The printer is hot and moves.** The arm must never be in it while it prints, or before the
   nozzle and bed have cooled.
6. **Starting the next print needs a person.** While the printer is bound to Bambu's cloud, it
   refuses print commands that Bambu's own apps didn't sign. So sending a print takes the lab's
   Bambu login, which only a `@claude-print` run has, and a person approves each of those runs.

**Fixes**

1. **Swap the whole build plate instead of picking parts off it.** When a print finishes, the end
   G-code (the printer's last commands) parks the bed with the plate's open edge toward the arm: the
   back edge, in PR #9's best layout (fix 5). The arm grips that edge with a level grip, peels the
   plate off the magnetic bed, slides it out, and puts in an empty plate from a rack. A printed
   handle clipped to each plate's edge gives the fingers something to hold. A plate put back a
   little off still prints: the A1 mini checks that a plate is there and levels the bed before each
   print, because a magnetic plate never lands in exactly the same place
   ([Bambu's FAQ](https://wiki.bambulab.com/en/a1-mini/manual/faq),
   [plate detection](https://wiki.bambulab.com/en/a1-mini/manual/build-plate-detection)).
2. **Unload at a station beside the arm, not in the printer.** A printed bending station holds one
   end of the plate while the arm presses the other end down over a curved form, as a person bends
   it by hand. The hope, still to test, is that the parts let go but stay about where they were
   printed. The plate then lies flat in
   a nest, and the arm picks each part from where the slicer put it, with the camera correcting
   for any shift. A low wall round the station catches anything that jumps. This happens while the
   next print runs.
3. **Ask the printer when it's done.** The printer reports its state and bed temperature over the
   lab network, which a Pi can read with the printer's access code and no Bambu login (this repo's
   CLAUDE.md). The arm goes in only when the printer says it is idle and the bed has cooled.
4. **Open the keep-out only then.** The arm's code opens the A1 mini's keep-out box only while the
   printer reports idle and cool, and closes it before the next print is sent.
5. **Move the printer to where the arm can grip the plate's edge.** PR #9 tried five layouts. The
   level grip worked at 6 of 10 spots along the bed's edge with the printer against the wall, and at
   5 of 5 at the back edge with the printer at the front middle and the arm 125 mm back. Its check
   should be rerun with the lab's 162 mm sleeves and the printer where PR #83 measured it.
6. **Starting prints:** either keep `@claude-print`, with a person approving each run, or the lab
   switches one printer to LAN-only mode with Developer Mode on, so the cell's own computer can send
   it prints. Since firmware 01.05.00.00, the A1 mini refuses most commands from software other than
   Bambu's own apps unless Developer Mode is on, and Developer Mode cuts it off from Bambu's cloud
   and app, and isn't officially supported ([Bambu's wiki](https://wiki.bambulab.com/en/software/third-party-integration)). That
   changes how everyone uses that printer, so it's Sterling's call.

**Alternatives, and why they come second**

- **A bought plate changer.** Mods for the A1 mini slide the finished plate off and feed in a fresh
  one from a stack behind the printer: SwapMod uses a wedge that peels the plate off the magnets, and
  Chitu's PlateCycler C1M costs $79 with four spare plates. In Hackaday's test of the C1M, plates
  with parts on them crashed onto each other in its catch box
  ([test](https://hackaday.com/2026/01/16/testing-a-continuous-printing-mod-for-the-bambu-lab-a1-mini),
  [SwapMod](https://hackaday.com/2024/09/30/3d-printer-swaps-build-plates-to-automate-print-jobs)).
  If it pushed each plate onto a rack the arm can reach instead, the arm would never go into the
  printer and the printer wouldn't need to move. Worth a look before fixes 1, 4 and 5, but it changes
  the printer, so it's Sterling's call too.
- **The printer pushes its own prints off.** End G-code lowers the cooled toolhead and drives the
  bed so the toolhead sweeps the parts off, as some print farms do. The arm never goes into the
  printer, but the parts land jumbled in a bin (problem 4). A kit that does this on the A1 mini
  skips prints under 5.5 mm tall and the back 30 mm of the bed, and warns that the printer isn't
  built for forceful pushing
  ([Infinity Flow](https://infinityflow3d.com/blogs/3d-printer-automation/a1-mini-automatic-bed-clearing-with-print-head)).
- **Pulling each part straight off the bed.** Only works within 35 mm of the edge, and prints stick.

### 1b. Snapping off the supports

**Problems**

1. **Six of the short doser's eight print plates grow some support** (Bambu Studio's slices, in
   [`from-scratch/queue.json`](from-scratch/queue.json)):

   | Plate | Support | What it holds up |
   |---|---|---|
   | Mounting plate | 5.4 g, up to 38 mm high | the two tilt gears' lower teeth and the two hinge knuckles |
   | Auger | 6.3 g, up to 78 mm high | the underside of its 44T gear |
   | Base, each half | 0.7 g | a few small overhangs (powder-doser's one-piece Base, printed on the H2D, has a tree under each hinge boss) |
   | Side stand brackets, back stand bracket | 0.8 g, 0.5 g | a few small overhangs |
   | Motor clip; small parts (pinions, tap collar and its base, cap, C-clips, the Base's splice plate) | none | |

2. **A support tree comes off with a twist while the part is held firmly:** two hands, or one hand
   and a clamp. The arm has one hand, and its wrist only turns within its 90° window.
3. **What's left on a gear's teeth has to be scraped or filed,** which a person judges by eye and
   feel.
4. **Loose bits fall into the cell,** where they can jam a holder or end up in a joint.

**Fixes**

1. **Design the supports out.** Each one holds up an overhang that could change. They're
   powder-doser's parts, so it's their call:
   - the plate's tilt gears stand up past the plate's slab as it prints. Printed lying flat, as
     separate gears that key onto the plate, they need nothing under them. (Clayton has asked for
     the plate to be printed "in an orientation that makes the gears flat"
     ([powder-doser PR 200, 13 Nov](https://github.com/vertical-cloud-lab/powder-doser/pull/200#issuecomment-6839800610)).
     Printed that way, the changed plate's motor slot would have its top face hanging instead.)
   - a rib or a 45° slope under each hinge knuckle;
   - a 45° slope under the auger's gear, so that each layer sits on the one below, checked against
     the pinion's clearance; or the gear printed as a separate ring that keys onto the tube;
   - 45° chamfers, or teardrop-shaped holes, for the small overhangs on the Base and brackets.

   Slicing a changed part in Bambu Studio, as [`bambu_slice.py`](bambu_slice.py) does, shows at
   once whether it still needs supports, so each change is checked before anything prints.
2. **Where a support has to stay, make it come off by itself.** On the H2D, the supports' top
   layers can be printed in Bambu Support for PLA, which barely sticks to PLA and lifts off
   ([above](README.md#supports-and-taking-them-off)). Or a support can be a designed break-off tab
   with a thin neck, which snaps when the arm presses the part into a fixture.
3. **A catch tray** under the bending station, emptied by a person, for anything that breaks off.

## 2. Pressing the gear onto each motor

**Problems**

1. **It takes a hard push.** The 20-tooth pinion has no set screw: its D-shaped hole is a push fit
   on the motor's 5 mm D-shaped shaft
   ([powder-doser PR #170](https://github.com/vertical-cloud-lab/powder-doser/blob/7f5b3b7/cad/full-assembly/README.md#fasteners)),
   so it has to be pressed on. How hard isn't recorded, and depends on how tight the hole prints.
   (This is PR #170's module 1.0 pinion, the one the short doser uses; #193's own pinion doesn't
   mesh with the auger's gear, [as the README says](README.md#the-short-doser).)
   The arm carries 1.5 kg, and a hard push looks like what PR #83's spike check stops on, so a
   pushing move needs its own current limit instead, as PR #114's press has.
   The motor isn't made for a hard push along its shaft either: one NEMA 11 maker rates its 5 mm
   shaft for 7 N along its length ([Nanotec ST2818](https://www.nanotec.com/fileadmin/files/Datenblaetter/Schrittmotoren/ST2818/L/ST2818L1404-A.pdf)).
   That's a rating for running, not for one press, but it's a reason to need as little push as
   possible.
2. **A second hand.** The motor has to be held still, shaft up, while the gear is pushed down.
3. **Lining up the flat.** The shaft is D-shaped, and so is the gear's hole. With the power off, the
   shaft turns freely, so its flat can point anywhere.
4. **Depth.** The gear has to stop at the right height on the shaft, or it won't line up with the
   auger's 44-tooth gear.
5. **No feel.** The arm wouldn't know if a gear went on crooked or split.

**Fixes**

1. **A printed lever press.** A nest holds the motor shaft-up. The arm drops the gear into a guide
   over the shaft, then pushes down on a lever. A 5 : 1 lever turns a 15 N push into 75 N, and a hard
   stop sets the depth. The same press can push the hinge pins into the plate (4f). Small crush
   ribs inside the gear's hole would let it go on with a lighter push and still grip, which spares
   the motor's bearings; the first test print should measure the push.
2. **Let the hole line the shaft up.** A short twisted lead-in at the mouth of the gear's D-shaped
   hole turns the shaft into line as the gear starts on. With its power off, a stepper's shaft turns
   by hand, held only by a slight notchiness: for one NEMA 11 that's a tenth of its holding torque,
   about 2 N at the shaft's surface ([Joy-it NEMA11-01](https://www.electrokit.com/upload/quick/28/8c/c3c3_41032657-tds.pdf)).
   It needs a test print. Or the motor's own test (job 5)
   can power it and turn the flat to a known angle first.
3. **Check every one.** The camera reads the gear's height against the motor's face, and the motor's
   spin test shows a wobble.
4. **Or a person does them in a batch** with a hand press: about 25 motors, a few seconds each.

## 3. Filling the holders

**Problems**

1. **Bought parts come in boxes and bags,** loose and jumbled: motors boxed one by one, servos and
   solenoids in bags, screws and nuts by the hundred. The arm can't open packaging, and can't reliably
   pick one part out of a pile.
2. **The holders in the plan hold one doser's worth:** one plate, one motor, one clip. Refilling
   them for every doser keeps a person coming back every 14.5 hours of printing.
3. **The arm can't tell an empty holder from a full one** without looking.
4. **There isn't much room.** The arm can only point straight down over a small band of table inside
   its J1 window, and the layout work for the motor step alone found it fits
   [only just](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7823017938).
   Every station in this plan needs space in that band.

**Fixes**

1. **Printed parts go straight from the bending station into their holders,** moved by the arm.
   They come off the plate in known places, so nothing needs sorting.
2. **Magazines for bought parts.** A printed magazine holds 10 to 25 of one part, all the same way
   round, with one pick-up spot: a stack that drops the next motor down when one is taken, or a tray
   with a pocket for each. A person unpacks parts into the magazines once a batch, a few minutes for
   every ten dosers instead of a visit every doser.
3. **The camera checks a holder before every pick,** and the cell keeps count, like the tag-based
   stock count in the animation.
4. **Bring the holders to the arm.** A printed turntable or a sliding tray, turned by a small
   stepper, brings the next magazine into the band the arm can reach, so many magazines share one
   spot. The A1 mini's moving bed is already this kind of shuttle.

## 4. Building the rest of the doser

> **Since this plan:** [`arm-doser/`](arm-doser/README.md) changes #193 so the arm can do all of
> this section except the board (4h) and the wiring (4i). Snaps, pegs and printed pins replace every
> screw and nut, the stand's included, and no part needs supports. It builds the stand first, with
> the legs held in a well below the bench, because the side brackets sit on top of the Base's ears.

powder-doser's [exploded view](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/assembly/doser_193_exploded.png)
and [build guide](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/README.md#1-what-youre-building)
list what's left after the motor: the auger (the tube) and its cap, two C-clips, the tap collar with
its solenoid and the collar's base, two MG996R servos with their pinions, the hinge, the Base, three
stand brackets and three wooden legs, the circuit board and the wiring. A person holds it together
with 38 screws and nuts (42 before the changed plate dropped the motor's four screws), plus 12 stand
bolts. There's no glue, no heat-set insert and no bearing anywhere in it.

There's no build order written for #193 itself. The guide points to
[PR #170's build steps](https://github.com/vertical-cloud-lab/powder-doser/blob/7f5b3b7/cad/full-assembly/BOM.md#build-steps),
written for the older design. Adapted, they go: the Base, the servos and their pinions, the plate onto
the hinge, the motor and its pinion, the collar's base and the C-clips, the collar slid onto the auger,
the auger lowered into the clips, the collar's clamp, the solenoid and the cap. The arm would keep
that order. Every joint is in powder-doser's
[assembly notes](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/assembly/README.md#fasteners-joint-by-joint).

### Build it low, legs last

Finished, the doser stands about 34 cm tall on 250 mm legs (from the CAD). With the lab's finger
sleeves, the arm's fingertips can't point straight down from more than about 8 cm above the table.
So the arm builds the doser on its Base, lying in a printed cradle on the table, and the stand
brackets and legs go on last. Before relying on this, check the #193 CAD: the tube, the clips and
the tapper have to stay under that height with the Base in its cradle. If they don't, the cradle can
sit lower than the table, or the arm can use shorter fingertips for those steps (PR #114 found the
same limit for the clip).

### 4a. The tube into its clips: the arm has nearly done this already

The C-clips are snap-in: the auger presses down into them and pulls up out of them. In PR #83's cycle
tests the arm took the auger out of a pair of clips and put it back 184 times, and the trials
database counts 182 of those as successes. That count can't see a push that lands on a clip: the
failures in it were found by watching the video. The camera aimed each pick, but its check after
the push is logged and not yet used.

| Problem | Fix |
|---|---|
| In the doser, the auger's 44-tooth gear also has to mesh with the motor's 20-tooth pinion as it goes in. A person turns the auger about its length as it comes down so the teeth roll into mesh. The arm can't: it holds the tube across, and a tooth landing on a tooth stops it short | Point the tooth tips with a small chamfer, so a tooth that lands on a tooth slides off into the gap. With its power off, the motor's shaft turns easily, so the pinion turns out of the way. The camera checks the mesh, and if the tube stopped short, the arm lifts and tries again |
| Today the tap collar has to be on the tube first: it slides on from the outlet end, and takes its solenoid and wiring with it | powder-doser is already working on a tapper that stays on the plate ([#203](https://github.com/vertical-cloud-lab/powder-doser/blob/8312d30/design/cad/tap-mount-concepts/README.md)), so that "the auger lifts straight out and the tapper is never touched". That makes the tube a plain push-in, exactly what PR #83 practised (4d) |
| The clips are at a different place and height on the doser than on PR #83's test stand | Teach the poses on a real doser by nudging the arm, as PR #114 does for the clip |

### 4b. The C-clips onto the plate

Two M3 × 20 screws and two locknuts each. They print flat with no supports.

| Problem | Fix |
|---|---|
| Each screw takes many turns, and the wrist only turns 90° | **Best:** C-clips with a dovetail foot that slides into a matching slot on the plate and clicks home. Printing them as part of the plate would be simpler still, but they'd stand up on the bed with their layers across the bend, where a flexing part is weakest |
| The nut under the plate needs a second hand | **Until then:** the nest holds the locknuts in hex pockets while the arm drives the screws from above with the ratchet ([README](README.md#heat-set-inserts-and-the-soldering-station)). Each M3 × 20 takes many more turns than the short M2.5 screws the earlier cell drove at 38 s each, and turns against the locknut's nylon ring, so it's well over 2.5 min for the four, and the builder's note to not overtighten them still applies, which the arm can't judge |
| The tapper hammers the tube, and vibration already loosened plain nuts on powder-doser's bench rig ([#117](https://github.com/vertical-cloud-lab/powder-doser/issues/117#issuecomment-5097409563)) | Whatever replaces the screws gets a tapping test before it's adopted |

### 4c. The auger's cap

| Problem | Fix |
|---|---|
| It screws on: a 3.5 mm thread over about 27 mm, so about 7 turns (measured from the CAD meshes; the repo doesn't say). The wrist turns 90° at a time | A quarter-turn (bayonet) cap that clicks shut, which the wrist can turn in one go. An O-ring under it if powder gets past |

### 4d. The tapper: the solenoid, its collar and the collar's base

Today the solenoid is held in the collar by two M3 × 5 screws. The collar is a split ring that slides
onto the auger and clamps with an M3 × 20 and a locknut, and the collar's base, which stops it turning,
takes an M3 × 25, an M3 × 30 and two locknuts.

| Problem | Fix |
|---|---|
| Five small screws, three of them with nuts | One of [#203](https://github.com/vertical-cloud-lab/powder-doser/blob/8312d30/design/cad/tap-mount-concepts/README.md)'s plate-mounted tappers: a tower on the plate that holds the solenoid beside the tube. For the arm it would be printed as part of the plate, or as part of the front C-clip as #203's concept 2 already does, so it isn't a separate part to fit |
| The solenoid's screws go in from behind a 1 mm flange | A person fits solenoids into their towers or collars in batches; or a pocket the solenoid clicks into |
| The tap's strength depends on the plunger starting 3–4 mm from the tube, a window about 1.5 mm wide (#203) | Printing the tower in one piece with the plate shortens the chain of parts that sets the gap. Adopt it only after dose tests show it taps as well |

### 4e. The servos and their pinions

Each MG996R sits between two posts on the Base with four M3 × 14 screws and locknuts. Its 14-tooth
pinion is held on its shaft by an M3 × 10, and turns one of the plate's 28-tooth tilt gears: 2 : 1, so
45° of tilt is 90° at the servo.

| Problem | Fix |
|---|---|
| Eight screws and eight nuts, and the servos must be held rigidly: powder-doser found that "a rigid, fully screwed-down servo mount is essential", after a servo held with tape stripped its gears ([July draft](https://github.com/vertical-cloud-lab/powder-doser/blob/8ec8956/BUILD-INSTRUCTIONS.md?plain=1#L325-L348)) | **For now, a person fits the servos to the Base in batches,** and the arm starts each doser from a Base with its servos on. Later, a pocket the servo drops into, with a strap that snaps over its mounting ears. **That's the riskiest change in this plan:** the pocket has to be as stiff as the screws, so it needs a load test before it's adopted |
| The pinion goes on with a screw into the servo's shaft, which lies on its side | Part of the same batch |
| Nothing reads the servo's angle, and an unpowered servo can sit at any angle. Each pinion has to mesh with the plate level, and one tooth off is 13° of tilt | The person centres each servo with a servo tester before fitting its pinion, so the plate goes on level. The last few degrees are set in software at the test (job 5), with the camera watching the plate |

### 4f. The hinge

An M5 × 40 from outside each tilt gear, through the gear, the Base's tower and the plate's knuckle.
The plate turns on the screws' shanks; there's no bearing. powder-doser's own notes flag the nut:
an M5 × 40 leaves 2.2 mm of thread past the knuckle, too little to reach a locknut's nylon ring, and
there's only 3.7 mm between the knuckle and the tube for a 5 mm nut
([assembly notes](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/assembly/README.md#worth-checking)).

| Problem | Fix |
|---|---|
| A 40 mm screw has to go through three holes held in line: two hands | Hinge seats open at the top. Each knuckle carries a short steel pin, pressed in at the gear press, which drops into a U-shaped seat on the Base's tower, and a printed cap snaps over it, as the motor's clip does. It's the same motion as the motor: straight down |
| The locknut takes many turns, and its pocket is fiddly | Gone with the screw |
| The tilt gears have to mesh with the servos' pinions as the plate goes on | Servos centred before their pinions go on (4e), so the plate goes on level |

### 4g. The stand

Six bolts hold the three brackets to the Base and six hold the legs to the brackets. The legs are
9.5 × 59 × 250 mm wood, cut in the lab, with two columns of eight 7 mm holes that set the height.

| Problem | Fix |
|---|---|
| Twelve bolts and nuts, all horizontal | **A person, for now.** It's the same every time, needs no judgement, and takes a few minutes. Later: brackets that slide onto the Base on dovetails, and printed snap pins through the legs' holes |
| The legs are too long for the arm's low working height | Legs last, after the doser's top is built and tested (job 5) |

### 4h. The circuit board

The doser's V2 board is a custom 2-layer PCB, ordered bare. A person solders a set of modules onto it
by hand: a Pico 2 WH, a Tic T500 stepper controller, a DRV8871 solenoid driver, a DRV2605L haptic
driver, a 5 V regulator, an RS-232 board for the balance, a barrel jack, capacitors and headers
([guide §3.4](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/README.md#34-ordering-more-v2-pcbs)).
The repo has the board's manufacturing files, but not its schematic or design files.

| Problem | Fix |
|---|---|
| Soldering means heat, and the cell has none | **Make boards away from the cell, in batches.** The rule is no heat near the arm, not no soldering: a person solders and checks ten boards at a bench, and the arm only fits finished ones, into a printed holder they click into |
| Soldering by hand is the slowest, most skilled job in the doser | Later, a board the board house solders completely. That needs the schematic redrawn first, since only the manufacturing files are in the repo, and it's powder-doser's design |
| The program has to be loaded, and the Tic set up over its own USB port | The Tic is set up during the board batch, before the board reaches the cell. The test station's computer loads the Pico's program when the doser is first connected (job 5): a Pico with nothing on it starts up waiting for one over USB |

### 4i. The wiring

The servos plug onto 3-pin pin headers on the board. The stepper's 500 mm lead lands on a 4-pin
footprint. The solenoid's wires go into the screw terminals on the DRV8871 module. Power comes
through a barrel jack, the computer through a micro-USB cable, and the balance through a DB9 cable.
Lead lengths other than the stepper's aren't recorded.

| Problem | Fix |
|---|---|
| Wires are floppy: the arm can't predict where a loose lead is, or pick it up by its end reliably | **A person, for now.** Robots plugging in cables is still a research problem |
| Small connectors with tight fits, and a 3-pin servo plug on bare pins goes on either way round | Keyed plugs everywhere, so each fits only one way |
| Screw terminals need a screwdriver | A plug instead: a keyed 2-pin connector for the solenoid |
| The stepper's lead runs from the plate, which tilts, to the board | A pre-made harness, cut to length, that clips into printed channels, with a set loop of slack across the hinge |
| Plugging each lead in is a separate fiddly move | **Connectors that plug in as a part goes in.** If each lead's plug is held in a printed holder at a fixed spot, the board goes down onto all of them at once, the way a card goes into a slot, with lead-ins to line it up. The person who fits the servos to the Base clips their plugs into their holders |
| Power, USB and the balance's cable | One dock at the test station that meets the board's sockets as the doser goes into place (job 5) |

## 5. Testing it

There's no written pass rule for a new doser. powder-doser's guide tests each one by hand
([§5.2](https://github.com/vertical-cloud-lab/powder-doser/blob/4093ced/docs/new-dosers/README.md#52-per-doser-in-order)):
check the board's voltages before fitting the modules, set up the Tic, load the Pico's program and set
the doser's own settings, then "bench-test every channel": the auger both ways, both servos, the
solenoid's tap, the balance's readings, and one dose of salt. Test scripts exist for each channel.

**Problems**

1. **It needs power, USB and the balance's cable plugged in,** which is wiring again.
2. **It needs powder in the tube,** which is messy, and a cap that screws on.
3. **The balance weighs to a ten-thousandth of a gram.** An arm moving nearby shakes the table and
   stirs the air. And there are only two balances for 25 dosers.
4. **Nothing reads the servos' angle.** Someone has to watch them move, and set each doser's
   directions and the tilt's zero.
5. **Where it stands:** a doser doses from its legs into a cup on the balance, and the arm builds it
   without legs (job 4).
6. **What counts as a pass** isn't written down, so each doser could be judged differently.

**Fixes**

1. **A test stand, with a dock.** The finished top of the doser goes into a stand that holds it over
   a cup, and a dock in the stand meets the board's power, USB and balance sockets as it goes in.
   If the dock can't line up with today's sockets, a person plugs three cables per doser, which
   takes seconds.
2. **A sealed test auger.** A person fills one auger with salt, caps it, and keeps it for tests. The
   arm puts it in for the test and takes it out afterwards, the move PR #83 has made nearly 200
   times. Each doser's own auger is checked separately.
3. **Quick checks in the cell, the dose test at a balance.** Under the cup in the cell, a cheap load
   cell is enough to show that powder comes out when the auger turns. The dose test itself runs on
   one of the analytical balances with the arm parked and still, or at the bench.
4. **Run powder-doser's own test scripts** from the test station's computer, which also loads the
   Pico's program and checks each channel's direction. The camera watches the tilt, finds
   the plate's level, and that sets the servos' zero in software.
5. **Test parts before they go in:** spin each motor, sweep each servo, click each solenoid, so a dud
   is caught before it's built in. The motor's spin can also turn its shaft's flat to a known angle
   for the gear press (job 2).
6. **Write the pass rule down with powder-doser.** For example, their optimization runs aim for
   0.5 g of salt within 20 mg in under 3 minutes
   ([campaign setup](https://github.com/vertical-cloud-lab/powder-doser/blob/306bbee/docs/optimization/campaign-setup.md?plain=1#L16)).
   Log every doser's test in the trials database, one record per test, so a bad batch of parts shows
   up as a pattern.

## What others have done

From a web search on 18 Dec 2026. The links are to the pages that were read; for the papers, only
their abstracts.

- **Robot arms swapping build plates.** A research team's arm took prints off a printer's steel
  sheet and put the sheet back: the prints came off in 20 of 21 tries, and the sheet went back
  every time ([IEEE Robotics & Automation Magazine, 2022](https://doi.org/10.1109/MRA.2021.3103478)).
  Voodoo Manufacturing used a UR10 arm to move plates between printers
  ([3DPrint.com, 2017](https://3dprint.com/167938/project-skywalker-voodoo/)). Both arms are much
  bigger than the PiPER. Plate changers and push-off kits made for the A1 mini are in 1a.
- **Supports.** No one turned up with a robot snapping off supports. The one automated line found
  dissolves them in a heated bath instead, and its authors say a fully automated system for
  ready-to-use printed parts "does not yet exist"
  ([KIT, 2024](https://publikationen.bibliothek.kit.edu/1000177515/156124173)). Design guides back
  1b's fix: slopes of 45° or steeper and bridges under about 5 mm print without supports
  ([Hubs](https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/)), and holes on
  their side print best as teardrops ([Pollen AM](https://pollen.am/design_for_3d_printing_holes)).
- **Press fits.** Nobody seems to have published the force for a printed gear on a 5 mm D-shaft.
  Crush ribs make printed press fits more forgiving
  ([Hackaday](https://hackaday.com/2020/10/15/adding-crush-ribs-to-3d-printed-parts-for-a-better-press-fit)),
  and REV presses pinions onto its motors with an arbor press, the shaft's far end held up by a
  screw ([REV](https://docs.revrobotics.com/brushless/neo/v1.1/pinion-pressing)).
- **Plugging in wires:** fitting wiring harnesses "remains a largely manual process" in industry
  ([Kienle et al., 2025](https://arxiv.org/abs/2503.09409)). Robots that do it well feel the push
  with a force sensor at the wrist, which the PiPER doesn't have, and learn each plug from many
  tries: one reached 100% on USB plugs after 1 to 2.5 hours of practice per task
  ([HIL-SERL, 2024](https://arxiv.org/abs/2410.21845)), and another over 90% on five kinds of
  connector from up to 300 demonstrations ([Kernbach et al., 2026](https://arxiv.org/abs/2602.22100)).
  Two things help a robot without one: soft fingers that give (fin-ray fingers plugged in with up
  to 7.5 mm of error in [a 2023 study](https://arxiv.org/abs/2301.08431)), and spring-loaded
  pogo pins where two parts can't be lined up exactly
  ([DigiKey](https://forum.digikey.com/t/contacts-spring-loaded-pogo-pins-and-pressure/32041)).
  Pogo pins would suit the test stand's dock (job 5).
- **The PiPER itself:** AgileX rates it to come back to the same pose within 0.1 mm, though PR #83
  found it lands about 10 mm from where it aims, so poses taught on the real arm should repeat well.
  It has no obstacle sensing ([AgileX](https://global.agilex.ai/products/piper)).

## The order to do it in

The rule of thumb: start next to what already works, change the doser before building stations
around it, and leave the printer for later, because a person takes a plate off in seconds.

| Stage | What | Needs | Why then |
|---|---|---|---|
| **Now** | The clip step on the real arm ([PR #114](https://github.com/vertical-cloud-lab/robot-arms/pull/114)), the hand test of the printed clips, and finishing the layout that fits the real arm's limits (that run [stopped part-way](https://github.com/vertical-cloud-lab/robot-arms/pull/95#issuecomment-7823017938)) | the arm, a person at the E-stop | Everything after this uses the same teaching, checks and layout |
| **1. Change the doser** | One list of changes agreed with powder-doser: no supports, pointed tooth tips, dovetail C-clips, #203's tapper on the plate, a quarter-turn cap, drop-in hinge seats; later, a servo pocket and a board ordered assembled | powder-doser's agreement; a test print of each changed region (as the wall test print does for the motor), then one doser built the new way and dose-tested against an old one | Every station is designed around the parts, so the parts come first |
| **2. Stations** | The Base's cradle, the gear press, magazines, the test station | prints and code | Each is a printed fixture plus a short script, tried on its own before it joins a build |
| **3. The arm builds the doser's top** | In order: the Base, its servos already on, into its cradle; the plate onto its hinge seats; the motor and its clip; the C-clips; the tube into the clips; the cap. Then the test | stages 1 and 2 | Each step is tried alone, about ten times, then in sequence |
| **4. The printer** | Plate swaps and the bending station; where the printer sits; how prints get started | Sterling's call on the printer's place and LAN mode | The biggest new piece, and not on the critical path |
| **A person, for now** | Wiring; the stand and legs; boards, servos and solenoids, in batches; loading the magazines; emptying the catch tray | | The first is a research problem; the rest are minutes, done in batches |

Every try at every step goes in the [trials database](https://github.com/vertical-cloud-lab/robot-arms/blob/841d001/trials_db/README.md)
(one record per attempt), so the success rate of each step is known before the next one is added.

## What a person would still do

Once all of this is built, a person's part of each doser shrinks to:

- **Every doser:** the stand and legs, the wiring until the plug-in design exists, and plugging in
  the test cables if the dock can't.
- **Every batch of about ten:** soldering, checking and setting up boards, fitting centred servos to
  Bases, fitting solenoids, loading the magazines, filling the test auger, emptying the catch tray, and checking
  anything the camera flagged.
- **Always:** being at the E-stop whenever the arm runs, as the lab's rules require.

The printing still sets the pace: about 14.5 hours on the A1 mini for each short doser
([print queue](README.md#the-print-queue), re-sliced on 21 Dec with the A1 mini's own start G-code), against a
few minutes of arm time.
