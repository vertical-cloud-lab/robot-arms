# Powering the Pi 5 on the PiPER's wrist

The Pi 5 rides on the gripper. Its power has to come about 3 to 3.5 m from a power strip at the arm's
base, up the arm, with a service loop at each joint. The lab has one supply for it so far, Raspberry
Pi's [27 W USB-C supply](https://www.raspberrypi.com/products/27w-power-supply/): 5.1 V / 5 A on a
captive 1.2 m, 17 AWG lead, from a bulky wall plug. That lead doesn't reach, and the plug can't ride
on the arm.

A lab Pi 5 has already lost its USB-C socket to a yanked cable
([#234](https://github.com/vertical-cloud-lab/byu-vcl/pull/234#issuecomment-5841723129), the CubXL
Pi). So besides getting power up the arm, the socket must never be what takes the pull.

## Cutting the Pi's draw for J6's XT30 port, and the full-load test (30 December 2026)

jss265 proposed on [#41](https://github.com/vertical-cloud-lab/robot-arms/pull/41) powering the
wrist Pi from the free XT30 port on J6 through the borrowed D24V22F5, instead of running a lead up
the arm. AgileX rates that port at 24 V, 2 A
([`hat.md` §3](https://github.com/vertical-cloud-lab/robot-arms/blob/4383d65/piper-camera-mount/power/hat.md#3-where-the-24-v-comes-from)).
sgbaird agreed, as long as the port isn't overdrawn. He asked about three ways to cut the Pi's draw:
a lower frame rate and resolution, sending the streams to another Pi for the face blur and upload,
or anything else.

**Where the power goes.** These readings are read-only, from eufi and mpzy, which run one
face-blurred stream each
([`measured_2026-12-30_stream_load.json`](measured_2026-12-30_stream_load.json)):

| Process | eufi | mpzy |
| --- | --- | --- |
| `device.py`: both face detectors on every frame, pixelation, timestamp | 1.84 cores | 1.89 cores |
| `ffmpeg`: libx264 encode of 1280×720 at 5 fps, and RTMP | 0.13 | 0.11 |
| Capture (`rpicam-vid`, or mpzy's camera-sharing `camera.py`) | 0.02 | 0.09 |

So the face blur is about 92 % of a stream's CPU, and the video itself under 10 %. Both Pis ran at
2.4 GHz throughout. On 76zj, the two gripper streams fill all four cores. It draws 6.5 W on average
and 8.8 W at most (issue 61), against 2.1 W idle.

**What each option leaves the Pi drawing from the port.** The figures are PMIC rail power through a
90 %-efficient regulator at 24 V, as in `hat.md`. Rows marked ~ are estimates from the readings
above. None was tried on 76zj, which is off.

| Option | Pi at 24 V, mean / max | Frames a second, HQ / wide | Cost |
| --- | --- | --- | --- |
| Now: both streams, all 4 cores | 0.30 / 0.41 A | 2.3 / 3.0–3.4 | |
| Lower the stream's resolution | the same, within 0.01 A | the same | The encoder takes only 0.13 core a stream |
| `FRAME_RATE = 1` | ~0.18 A / about as now | 1 / 1 | Choppy. Peaks stay, since each frame's detection still runs flat out on 2 cores |
| Face blur and upload on another Pi | ~0.13 / ~0.16 A | could rise | A spare Pi 5, a tailnet grant, and unblurred video leaving the arm |
| One gripper stream instead of two | ~0.24 / ~0.30 A | – / ~4.5 | One public view fewer. Estimated from eufi and mpzy, which run one stream each |
| Both streams pinned to 2 cores | ~0.24 / ~0.30 A | ~1.2 / ~1.6 | About half the frames |
| Clock capped at 1.5 GHz | ~0.21 / ~0.30 A | ~1.4 / ~2.0 | Everything on the Pi slows. The least certain estimate here |

**What it means.**

- **The cuts only matter in a narrow band.** With the Pi at 0.41 A at worst, the port has 1.59 A left
  for the gripper. AgileX's own figures put the gripper at 1.25 A averaged and 2.08 A at most. The
  cuts move the Pi's share by 0.1 to 0.25 A, so they only help if the gripper turns out to need
  between about 1.6 and 1.85 A. Below that nothing needs cutting, and above it even moving the face
  blur off doesn't fit.
- **The load is the face blur, not the picture's size.** Every cut made on the wrist Pi itself costs
  frames, unless the detection moves off it.
- **If it's tight, stream one gripper camera, or pin both streams to two cores.** For the pin, put
  `CPUAffinity=2 3` in a drop-in for `picam-stream@.service`; `rpicam-vid` and `ffmpeg` inherit it.
  Either is one change that reverts cleanly, and either caps the peaks as well as the average.
- **Moving the face blur to another Pi saves the most, and costs the most.**
  - Raw video doesn't fit through the Wi-Fi: 1280×720 I420 at 5 fps is 55 Mb/s a camera. So the
    wrist Pi still encodes, at about 0.15 core a stream.
  - The other Pi needs about four free cores. eufi and mpzy each give two to their own stream and
    keep two for the arm, and mpzy is 311 MB into swap, so it means a new Pi 5 on wall power.
  - The Pis can't reach each other on the tailnet, so it also needs a tailscale-policy PR for one
    port.
  - Faces would be blurred after the video leaves the arm (over WireGuard, never public) instead of
    on the camera's own Pi. Blurring on the camera's own Pi was the condition for going public.
- **Not these:**
  - **Dropping a detector or shrinking its input.** Each detector catches faces the other misses.
    In the known-face test, at about 15 px YuNet boxed 29 and CenterFace 21; at about 8 px
    CenterFace boxed 14 and YuNet none.
  - **Switching off the desktop or Bluetooth**, which saves tenths of a watt at most.
  - **An AI accelerator on the wrist**, which is more hardware, and the face blur would need
    checking again.
- **Possible later:** detect on every other frame but pixelate every frame, holding the output back
  a frame so the boxes cover both. That halves the detector load at today's frame rate. It needs
  code and the known-face test again, and a fast-moving face could slip its box for a frame.

### The full-load test

The port feeds only the gripper and the Pi; the joints draw from the arm's bus. So the test has two
parts.

1. **The gripper's current, first.** It needs no new wiring, and it decides the question.
   - **Procedure:** follow `hat.md` §3's "Measuring the gripper's current": a meter on the arm's
     main 24 V lead, the joints disabled, and the gripper enabled alone with `GripperCtrl`. A
     multimeter's 10 A range is fine here.
   - **Two changes:** grip something rigid (a wood or PLA block, not foam) at maximum effort for
     30 s, since a stalled motor draws its most. And note the peak and the steady current
     separately.
   - **Then:** add the gripper's current, less the baseline, to 0.41 A for the Pi, and compare the
     sum with 2 A.
2. **The whole system, with the Pi on the port.** The Pi streams both cameras as now, its worst
   case. The gripper holds the block at maximum effort while every joint swings through most of its
   range at full speed for 5 minutes, in the clear part of the cell. Log:
   - the Pi's lead, on an inline DC meter with peak hold between the J6 plug and the regulator
     (RC-hobby "watt meters" with XT30 leads do this);
   - the regulator's input, on a multimeter's MIN/MAX. The D24V22F5 takes 5.3 to 36 V, so this
     catches a sag, or a spike when the joints brake;
   - each driver's bus voltage and current from CAN (`GetArmLowSpdInfoMsgs()`, `vol` and
     `bus_current`), and the gripper's effort;
   - the Pi, with issue 61's
     [`pi_supply_monitor.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/18be045/pi_power/pi_supply_monitor.py)
     over SSH, and `vcgencmd get_throttled` at the end.

   Keep a multimeter's 10 A range out of the main lead for this part: with every joint moving, the
   arm can draw more than that.

**It passes if:**

- the gripper plus the Pi stays under 2 A steady;
- the regulator's input stays between about 20 and 30 V;
- the Pi stays up, its 5 V stays at 4.75 V or more, and `get_throttled` reads `0x0`.

AgileX doesn't say what enforces the 2 A: a fuse, a PTC, or only the wiring. So record how high and
how long any peak goes.

## Wiring it now with borrowed parts: the doser's brick and D24V22F5, no soldering (29 December 2026)

Under the 27 W supply and the AINOPE extension, the wrist Pi still drops to low voltage within a few
minutes of streaming both cameras. sgbaird asked on
[#41](https://github.com/vertical-cloud-lab/robot-arms/pull/41) to fix it now with parts on loan
rather than wait for the $46 kit: the powder doser's 12 V brick and its Pololu D24V22F5 (5 V, 2.5 A).
The highest draw measured on this Pi is about 1.8 A. The answers to his four questions (supplies on
hand, what to buy, the electrical work, what the doser loses) are in the
[PR thread](https://github.com/vertical-cloud-lab/robot-arms/pull/41#issuecomment-8195172129). This
section is the procedure, and [`cad/power_assembly.py`](../cad/power_assembly.py) animates it.

![The wiring, step by step](../renders/power_assembly.gif)

The same animation as an [MP4](../renders/power_assembly.mp4), with one still per step in
[`renders/power_assembly_steps/`](../renders/power_assembly_steps/). A one-page wiring sheet to print
and take to the arm: [`renders/power_wiring_sheet.pdf`](../renders/power_wiring_sheet.pdf)
([PNG](../renders/power_wiring_sheet.png)).

**The build, end to end:**

- The doser's brick plugs into a screw-terminal jack at the arm's base.
- 3 m of twisted red/black wire runs up the arm, with about 20 cm of loop where it crosses J4 and J5.
- At the wrist, a crimped 3-pin socket sits on the regulator's VIN, GND and VOUT pins.
- Three lever connectors join the 12 V wires, the regulator's leads and a cut USB-C lead.
- The regulator goes in 1 in heat shrink, zip-tied to the J6 motor housing 19 to 50 mm behind the
  flange face.
- Nothing is soldered, and the doser's regulator goes back untouched.

| # | Joint | How |
|---|---|---|
| 1 | Brick's 5.5 × 2.1 mm plug into the jack (centre positive) | plug-in |
| 2, 3 | Red to the jack's **+**, black to its **−** | screw terminals. A jack on flying leads instead needs 2 more two-way lever connectors |
| 4 to 6 | 22 AWG leads, about 10 cm, crimped into a 3-way 0.1 in housing on pins 3 to 5: **VIN red, GND black, VOUT orange** (any colour but red or black). PG and EN stay empty | 3 crimps |
| 7 | VIN lead + the 12 V red | two-way lever connector |
| 8 | GND lead + the 12 V black + the USB-C lead's GND | **three-way** lever connector |
| 9 | VOUT lead + the USB-C lead's VBUS | two-way lever connector |
| 10 | The USB-C plug into the Pi | plug-in |

### Steps

The numbers match the animation's.

1. **Overview.** No soldering. You crimp three wires, make the joints with lever connectors, and cut one
   USB-C lead.
2. **Shut the Pi down, then unplug it.**
   - `sudo shutdown -h now`, and wait until the green LED stops flashing.
   - Unplug the USB-C lead at the Pi and the 27 W supply at the wall.
   - The old AINOPE extension then comes off the arm, and it can be the lead you cut in step 6.
3. **Borrow from the doser.**
   - First unplug the doser's Pico USB lead and its brick. The Pi Zero back-feeds the doser's 5 V rail
     otherwise.
   - Photograph the regulator in place, then lift it out of its header.
   - Take the brick and the mains cord it uses with it.
4. **Pin order,** from Pololu's labelled photo
   ([`pololu_d24v22f5_pinout_2026-12-29.jpg`](pololu_d24v22f5_pinout_2026-12-29.jpg), Pololu's picture
   0J6802).
   - With the pin row on the left: **PG, EN, VIN, GND, VOUT** from top to bottom.
   - The square GND pad at the top right is a second ground, not used here.
5. **Crimp the socket.**
   - Crimp the three leads into a 3-way housing in the order VIN, GND, VOUT.
   - Push it onto pins 3 to 5, leaving PG and EN empty.
   - Check it against the photo before going on.
6. **Cut the USB-C lead** 25 to 30 cm from its C plug, and keep the plug end.
   - Strip about 3 cm of jacket.
   - Plug the C end into the USB-C breakout.
   - With the meter on continuity, beep from the breakout's VBUS pin to each wire, then from GND.
     Don't go by colour.
   - Cut back the other wires and tape each one separately.
7. **Lever connectors at the regulator end,** wired as in the table above.
   - Strip 11 mm.
   - Lift the lever, push the wire home, close the lever, and tug-test each wire.
8. **The jack** at the other end of the 3 m lead: red to **+**, black to **−**, screws tight. Plug the
   brick's barrel into it, but leave the brick out of the wall.
9. **Meter check, with the Pi not connected.**
   - USB-C plug in the breakout, meter on DC volts.
   - Red probe on VBUS, black probe on GND.
   - The brick's mains cord goes into the wall **last**.

   | Reading at the plug | Meaning |
   |---|---|
   | **+4.80 to +5.20 V** | Good (5 V ±4 %). Unplug the brick from the wall and go on |
   | about −5 V | The USB-C lead's red and black are swapped in the lever connectors. Swap them and measure again |
   | about +12 V | 12 V reaches the plug: the VIN and VOUT leads, or the red 12 V and the VOUT lead, are mixed up. Unplug, re-check against the table, measure again. Never connect the Pi at this reading |
   | 0 V | Measure across the VIN and GND lever connectors. About 12 V there means a socket or USB-C joint is open. 0 V there means check the jack's + and − and the brick. The regulator blocks a reversed input ("built-in reverse-voltage protection", [Pololu](https://www.pololu.com/product/2858)), so a reversed jack reads 0 V rather than doing damage |

10. **Heat shrink,** with the brick out of the wall.
    - 30 mm of **1 in (25 mm) clear heat shrink** over the board and the socket, leads out of the socket
      end, shrunk on low heat.
    - This corrects the ¾ in tube in the PR's parts list. The board's 17.8 mm square needs 71 mm of
      perimeter, and ¾ in tube opens to about 60 mm.
    - The lever connectors stay outside the tube.
11. **Mount it behind J6.**
    - Put it on link 5's Ø57 J6 motor housing, which doesn't turn with J6. It's bare between about 12
      and 50 mm behind the flange face.
    - Lay the package along the housing with its socket end toward J5, and the lever connectors beside
      it, entries toward J5.
    - Keep all of it at least 19 mm behind the flange face, and short of 50 mm.
      - The USB-C plug sticks out over the first 18 mm of the housing, 52 mm or more out from its axis.
      - Turning J6 carries the plug round over the package.
      - The animation puts the package's front end at 19 mm, and the plug clears it by 4.3 mm at about
        100° of J6.
      - Further forward the gap shrinks to 2.7 mm, the plug's underside over the package's top.
    - Hold them with two zip ties round the housing, about 24 and 41 mm behind the flange face.
    - In the animation the package sits on the top, about 140° round from the Pi's side.
12. **Run the 12 V lead down the arm** along the old USB-C lead's path.
    - Zip-tie it to each link, with a loose loop at every joint.
    - **Leave about 20 cm of pair between the last tie on the forearm and the tie on link 5,** and no
      less than 16 cm.
      - That stretch crosses J4 and J5 together. Pulled straight it's about 8 cm.
      - In the model it needs up to 15.7 cm with both joints at the ends of their travel.
      - The animation leaves 20 cm there, drawn as a loop over J5.
    - Put the jack at the base and the brick on the table, still unplugged.
13. **USB-C into the Pi,** fully seated. Tie the lead to link 5 under the front zip tie, leaving about
    16 cm free between that tie and the plug.
14. **Slack through the wrist's travel.** With the workspace clear, jog slowly and watch the cables.
    - **J6 (±120°):** take it to each end and watch the USB-C loop.
      - The loop mustn't pull the plug or catch on the mount.
      - Where the plug comes round to the package, it mustn't snag the lever connectors' levers.
      - In the model, the loop needs 11.5 cm at the worst end, so 16 cm leaves 4.5 cm spare
        ([`exports/power_assembly.json`](../exports/power_assembly.json)).
    - **J4 (±100°) and J5 (±70°):**
      - Take each to both ends.
      - Then try all four corners: each end of J4 with each end of J5.
      - The pair between the forearm tie and the link 5 tie mustn't go taut.
15. **Power on:** the brick's mains cord into the wall last. The Pi's green LED flickers as it boots.
16. **Check under load.** Stream both cameras for 10 minutes, then run:

    ```bash
    vcgencmd pmic_read_adc EXT5V_V    # should stay at 4.75 V or more
    vcgencmd get_throttled            # throttled=0x0 means never short of power; 0x50005 = it sagged
    ```

    If it reads under 4.75 V, or anything other than `0x0`, work through these in order:
    - feel the lever connectors and socket for warmth;
    - re-make any that are warm;
    - try a shorter or thicker USB-C lead.

**What the Pi should see at 1.8 A** (the summary of the model in the PR thread):

- The D24V22F5 gives 5.00 V, or 4.80 V at the bottom of its ±4 %.
- The lever connectors, socket and USB-C contacts take about 0.07 V.
- The 30 cm USB-C lead takes 0.04 V at 20 AWG, 0.09 V at 24 AWG and 0.23 V at 28 AWG.

That leaves:

| USB-C lead | Typical regulator | Lowest regulator in tolerance |
|---|---|---|
| 20 AWG | 4.90 V | 4.70 V |
| 24 AWG | 4.84 V | 4.64 V, at the Pi's 4.63 V warning |
| 28 AWG | 4.70 V | 4.50 V, low |

- **The lead's gauge matters.** Use the thickest USB-C cable on hand. The AINOPE 240 W extension
  carries 5 A, so its power wires are heavy.
- **The 12 V side doesn't matter:** about 0.85 A in at 12 V, and the 3 m lead drops 0.1 to 0.3 V.
- **No extra input capacitor.** Pololu asks for one only on its ceramic-input regulators, and the
  D24V22F5 has a 47 µF electrolytic on its input. Details are in the PR thread.

**The animation is built from real CAD where it exists:**

- the PiPER from `CAD/PIPER.STEP`, in its folded pose;
- AgileX's gripper;
- this branch's mount (`piper_mount.build()`);
- Raspberry Pi's official Pi 5 STEP;
- Pololu's D24V22F5 STEP;
- Mean Well's GST60A STEP.

The vendor models are fetched into `cad/.cache/` at run time and not committed. The connectors,
plugs, jack, lever connectors, meter and heat shrink are drawn from published dimensions in
[`cad/power_assets.py`](../cad/power_assets.py).

**How the visibility check works.** The script renders each step's active part alone, then with every
solid part in front of it, and scores the fraction still in view. Ghosted parts don't count as hiding
it. All 16 steps' results are in the JSON. The lowest is step 13, at 0.70, and that's mostly as it
should be. Of the 0.30 hidden, 0.20 is behind the Pi: once the plug is seated, its metal shell is
inside the USB-C socket. The other 0.09 is the lead, where it leaves the back of the plug.

**Clearance and slack through the wrist's travel.** [`cad/power_clearance.py`](../cad/power_clearance.py)
turns the model through the limits in AgileX's URDF: J4 ±100°, J5 ±69.9°, J6 ±120°. It writes
[`exports/power_clearance.json`](../exports/power_clearance.json).

- **J6.** Nothing that turns comes more than 18 mm behind the flange face within 80 mm of the axis. The
  closest pass is the USB-C plug over the package's front corner: 4.3 mm, at about 100°. The flange
  comes within 8.5 mm and the Pi and gripper 19 mm; the mount never gets near.
- **J5.** The new parts stay at least 21 mm from links 3 and 4.
- **The pair across J4 and J5.** Its last tie before the wrist is on link 3, the forearm, so the
  stretch to the tie on link 5 crosses both joints.
  - An elastic band kept 2 mm off the joint housings measures 7.7 cm there with both joints at zero.
    It needs up to 15.7 cm at the worst corner of J4's and J5's travel.
  - The housings are modelled as capped cylinders fitted to the STEP: the 57 mm tubes, and the
    cross-cylinders on J5's axis. The STEP's link 4 mesh has open edges, which flip the sign of the
    distance to it about 12 mm out, so the cylinders stand in for the meshes.
  - Started from the drawn loop instead of the surface route, the band gives the same 7.7 cm.
  - The first render drew that stretch 8.4 cm long, nearly taut. It now shows a 20 cm loop over J5.

To rebuild (needs `ffmpeg` and `gifsicle`):

```bash
cd cad
xvfb-run -a -s "-screen 0 1920x1080x24" python power_assembly.py --frames /tmp/frames --report /tmp/rep.json
python power_assembly.py --assemble /tmp/frames --reports /tmp/rep.json
xvfb-run -a python power_clearance.py     # clearances and slack, about 30 min
```

**Check by eye; the records don't settle these:**

- **The brick.** Read its label: the BOM says GST60A12-P1J, an ME order said Adafruit #352. Both are
  12 V 5 A on a 2.1 mm plug. Also find the mains cord it uses.
- **The regulator's pins.** Check it has straight male header pins, as the doser's female headers
  imply ([William's photo](https://github.com/vertical-cloud-lab/powder-doser/pull/76#issuecomment-5219697229)).
  Right-angle pins still take the socket.
- **The USB-C lead's conductors,** by continuity.
- **The housing behind J6.** Check it's bare on the real arm, and which side faces up at your J6 zero.
- **That the doser team can spare both parts.** The doser can't run until they go back; the PR thread
  covers how to refit them.

## Parts for the 12 V route: a Mean Well supply, the cord, the pigtail, the housing (28 November 2026, second pass)

sgbaird asked on [#41](https://github.com/vertical-cloud-lab/robot-arms/pull/41) for the four things
the first pass (next section) left open: a Mean Well 12 V supply from DigiKey or Mouser, the gauge of
the 12 V cord, a USB-C pigtail, and the housing. Prices and stock were read on 28 November, 22:26 to
22:58 UTC ([`shopping_2026-11-28_meanwell.json`](shopping_2026-11-28_meanwell.json)).

**Buy a Mean Well GST36U12-P1J in place of Pololu's 12 V adapter (#1774).** It has the same rating,
costs $6.75 less, and Mean Well publishes its cord.

| Supply | Output | DC cord, from Mean Well's datasheet | DigiKey | Mouser |
|---|---|---|---|---|
| **[GST36U12-P1J](https://www.meanwell.com/Upload/PDF/GST36U/GST36U-SPEC.PDF)** | 12 V 3 A, 36 W, wall plug | 1.0 m of UL2468 16 AWG | 1866-2135-ND, $15.20, 120 in stock | 709-GST36U12-P1J, $15.20, none in stock |
| [GST25U12-P1J](https://www.meanwell.com/Upload/PDF/GST25U/GST25U-SPEC.PDF) | 12 V 2.08 A, 25 W, wall plug | 1.0 m of UL2468 16 AWG | 1866-2113-ND, $14.30, 626 in stock | 709-GST25U12-P1J, $14.30, 194 in stock |
| [GST40A12-P1J](https://www.meanwell.com/Upload/PDF/GST40A/GST40A-SPEC.PDF) | 12 V 3.34 A, 40 W, desktop brick with a C14 inlet | 1.0 m of UL1185 16 AWG | 1866-2141-ND, $17.90, 880 in stock | 709-GST40A12-P1J, $17.90, 1,836 in stock |
| Pololu #1774, for comparison | 12 V 3 A, 36 W, wall plug | 1.5 m, gauge not given | | (Pololu: $21.95) |

- **Any of the three is enough for the D36V28F5.** It gives about 4 A at 5 V from 12 V, which
  takes 1.8 A from the supply, so even the 25 W GST25U12-P1J covers it. That one is in stock at both
  distributors. For the D42V55F5 (up to 5 A at the Pi, about 27 W from 12 V), take the 36 W or the
  40 W. The 40 W needs a mains cord with a C13 plug, the usual computer kind.
- **Their cords are 1.0 m, half a metre shorter than Pololu's,** so the lead up the arm becomes
  2.5 m rather than 2 m. The tables below already use 2.5 m.
- **All three have Mean Well's P1J plug** (5.5 × 2.1 mm, centre positive), which fits Pololu's
  barrel-jack terminal block (#2449).

**The 12 V cord's gauge doesn't matter.** At 12 V the cord carries only about 1.3 A for the Pi's
2.5 A. From [`voltage_drop.py`](voltage_drop.py), with the lead up the arm at its longest (2.5 m of
22 AWG), the regulator sees at least 10.7 V even if Pololu's cord were 28 AWG. It needs 6.3 V.

| 12 V cord + 2.5 m lead (22 AWG): volts at the regulator | at 1.5 A | at 2.0 A | at 2.5 A |
|---|---|---|---|
| Pololu #1774, 1.5 m cord, if 18 AWG | 11.73 V | 11.64 V | 11.54 V |
| Pololu #1774, 1.5 m cord, if 22 AWG (as assumed before) | 11.66 V | 11.54 V | 11.42 V |
| Pololu #1774, 1.5 m cord, if 26 AWG | 11.46 V | 11.27 V | 11.07 V |
| Pololu #1774, 1.5 m cord, if 28 AWG | 11.27 V | 11.00 V | 10.72 V |
| Mean Well GST36U12-P1J, GST25U12-P1J or GST40A12-P1J (1.0 m of 16 AWG) | 11.76 V | 11.68 V | 11.59 V |

- **Pololu's adapter is an MLF-E021203000CU**, according to the label in Pololu's own photo (MLF, UL
  file E245650, Level VI). No datasheet for that model turned up, and the gauge printed along the cord
  is too small to read in the photo. Anyone with the adapter can read it off the cord.

**The pigtail: an [Adafruit 4473](https://www.adafruit.com/product/4473).** It's a 0.3 m USB-A to
USB-C cable. Cut off the A end, solder red (VBUS) to the regulator's VOUT and black to GND, and trim
the white and green data wires. The housing has no room on the carrier and rides on the arm side of
J6 (below), so the pigtail has to cross the J6 service loop. Keep all 30 cm of it.

- **Why this one:** its molded C plug has its own strain-relief boot, and its round 4.5 mm jacket
  suits the housing's clamp. As an A-to-C cable, its C plug holds the 56 kΩ pull-up that tells the
  Pi a plain 5 V source is attached.
- **Where:** DigiKey 1528-4473-ND ($3.95, 2,252 in stock), Mouser 485-4473 ($3.95, 454), or Adafruit
  ($3.95).
- **Its power wires are 24 AWG,** thinner than the 20 AWG assumed in the first pass. Volts at the Pi
  from a D36V28F5 (5 V ±4 %), with the lowest unit in its tolerance in brackets:

  | Pigtail | at 1.5 A | at 2.0 A | at 2.5 A |
  |---|---|---|---|
  | 0.15 m of 20 AWG (assumed in the first pass) | 4.96 V (4.76 V) | 4.94 V (4.74 V) | 4.93 V (4.73 V) |
  | Adafruit 4473 cut to 0.2 m (24 AWG) | 4.92 V (4.72 V) | 4.89 V (4.69 V) | 4.87 V (4.67 V) |
  | **Adafruit 4473 whole, 0.3 m, to span the J6 loop** | **4.89 V (4.69 V)** | **4.86 V (4.66 V)** | **4.82 V (4.62 V, low)** |
  | 0.3 m of 20 AWG on a USB-C plug | 4.94 V (4.74 V) | 4.92 V (4.72 V) | 4.90 V (4.70 V) |

- **So check it on the arm.** A typical regulator leaves the Pi at about 4.82 V even at 2.5 A, but
  one at the bottom of its tolerance would sit just under 4.63 V. Read `vcgencmd pmic_read_adc
  EXT5V_V` during the real job (steps under "Checking it on the arm" in [The plan](#the-plan-extend-the-official-supply-24-october-2026)).
  If it reads under about 4.7 V, swap in a 20 AWG pigtail or the 5.3 V regulator.

- **For more margin from the start:** the 5.3 V regulator (D42V55F5.3) adds 0.3 V. Or build a 20 AWG
  pigtail on Adafruit's USB-C plug breakout ([5978](https://www.adafruit.com/product/5978), $2.95), at
  the cost of a rigid board in the Pi's socket. Its 5.1 kΩ on CC1 is a sink's resistor rather than a
  source's pull-up, so the Pi would see no source attached, though VBUS still powers it.
- **Like any non-PD supply,** either way the Pi caps its USB ports at 600 mA, as the first pass said.
- **No plain USB-C-to-wire-leads assembly turned up at DigiKey or Mouser.** Octopart's keyword search
  sent those queries to other categories, and both distributors' own sites refused the browser (below).

**The housing: inline on the lead, on the arm rather than the carrier**
([`cad/regulator_housing.py`](../cad/regulator_housing.py)).

![The regulator housing, closed and exploded](../renders/regulator_housing.png)

- **What it is:** a 48.6 × 30.3 × 15.7 mm box in PAHT-CF, built around Pololu's own STEP of the
  D36V28F5. The STEP is fetched into `cad/.cache/` at run time with a pinned sha256, like AgileX's
  gripper, and none of it goes into the exports. The 12 V lead comes in at one end next to VIN, and
  the pigtail leaves at the other next to VOUT. A 5 mm gutter along the board's pin edge takes the
  solder joints.
- **The board** sits on two 3 mm standoffs, held by M2 × 6 screws into nuts trapped underneath. Its
  lowest part is 1.9 mm off the floor, and the lid clears the tallest capacitor by 1.0 mm.
- **Strain relief at both ends:** each cable lies in a 6.4 mm ribbed channel under a clamp bar held by
  two M2 × 8 screws. The bar is reversible. Ridge down, it grips 0.8 to 3.2 mm (two loose 20 AWG
  wires). Flat face down, it grips 3.2 to 5.6 mm (a 4 to 6 mm two-core lead, or the 4473's 4.5 mm
  jacket). A pull on either cable goes into the clamp and the housing, not the solder joints. Tongues
  on the lid close the slots over the jackets.
- **Heat:** 1.6 mm vent slots in both side walls and six in the lid, for the regulator's roughly 1 W.
- **Lid:** two M2 × 6 screws into side nut slots, plus a locating lip. There's no snap fit, since it
  rides on a moving arm.
- **Mounting:** two zip-tie grooves (4.0 × 1.8 mm) under the base for ties round the link, and two
  M2.5 holes for screwing it to a flat face.
- **Printing:** all three parts print without supports: the base floor down, the lid top face down,
  and the two clamp bars flat face down. The overlap checks between the parts, the board, its wires,
  and every screw and nut all come out at zero
  ([`exports/regulator_housing.json`](../exports/regulator_housing.json)).

| Fastener | Count | Where | In the Prototyping Lab drawer? |
|---|---|---|---|
| M2 × 6 pan head and nut | 2 | board | yes |
| M2 × 6 pan head and nut | 2 | lid | yes |
| M2 × 8 pan head and nut | 4 | clamp bars | **no:** it has 6, 12, 18 and 25 mm. A 6 is too short for the bar's travel, and a 12 stands above the lid |
| zip tie, 2.5 to 3.6 mm wide, about 300 mm long | 2 | round the link | |

- **There's no room on the carrier,** so it goes on the arm side of J6: zip-tied round the link just
  behind the flange, with the pigtail crossing the J6 service loop. The numbers are under `placement`
  in the JSON:
  - Flat on the carrier plate's inner face, behind the collar: there are 19.0 mm between the collar
    and the J6 flange face, and the housing is 30.3 mm wide. Even the bare board would leave only 1.2 mm
    for walls.
  - The same pocket with the housing on its side clears everything, by 1.0 mm from the gripper body, but
    it sticks 15.9 mm out past the carrier's top or bottom edge, and only its outlet end would touch
    the carrier. That needs a new bracket on the carrier.
  - The triangular pockets between the collar's gussets and the plate are too small: 25.9 mm for
    width plus height, against the housing's 46.0. The clamp-screw channels cross them too.
- **Putting it on the gripper side instead** means adding that bracket to the carrier and reprinting
  it. Then 12 V would cross the J6 loop instead of 5 V, and a 15 to 20 cm pigtail would do.
- **Not checked:**
  - whether the housing clears the arm at J5's extremes. It stands about 17 mm proud of a link about
    66 mm across.
  - how hard a pull the clamps hold, and how hot it gets inside.
  - the gripper's real shape: the placement check used a plain Ø57 cylinder for the gripper body in
    place of AgileX's STEP, which wasn't downloaded for this run. That can't change the no-fit result.
- **To rebuild it:** `cd cad && xvfb-run -a -s "-screen 0 1920x1080x24" python regulator_housing.py`.

**How the search ran** ([screenshots](search_2026-11-28_distributors.png)): headed Chrome on the
runner, driven with xdotool (mouse moves, clicks and typed text, with no DevTools connection), with
its traffic sent through camera Pi 2 over an SSH SOCKS tunnel capped at 300 KB/s.

- **Chromium never ran on the Pi.** Its load and free memory were the same before and after, and its
  livestream ran throughout.
- **DigiKey's Cloudflare check never passed:** it kept reloading with a new Ray ID and offered no
  checkbox, and I didn't try to get round it.
- **Mouser refused searches and product pages** with its "Access Denied" page, from the runner and
  through the Pi, with and without DevTools attached.
- **So the DigiKey and Mouser listings above come from Octopart (through the Pi) and Findchips,**
  which show each distributor's own stock and prices. Octopart marked the DigiKey and Mouser rows as
  updated less than a minute earlier. Mean Well's datasheets came from meanwell.com.

## Is the extension enough? Not for a busy Pi: 12 V and a Pololu step-down (28 November 2026)

sgbaird asked on [#41](https://github.com/vertical-cloud-lab/robot-arms/pull/41) whether the
extension is solid, or whether the wrist needs a buck regulator, such as a Pololu in a printed
housing, fed with 12 V or 6 V. The six AINOPE extensions on ME order 13562 should already be in the
lab.

- **The extension should be fine for streaming, but not for a busy Pi.**
  - Streaming both cameras, the 8 GB board drew 1.5 A at most. At that, the model gives 4.78 V
    at the Pi, 0.15 V over the 4.63 V limit, if the AINOPE's wires really are 20 AWG.
  - Running a model or the arm's control beside the cameras takes 2 to 2.5 A. That gives
    4.67 to 4.57 V, at the limit or under it, where the Pi throttles its CPU. Doing that work is
    why the 8 GB board is on the wrist.
  - Two USB-C joints flexing on a moving arm only lose margin.
- **So yes: send 12 V up the arm and make 5 V on the carrier.** At 12 V the lead carries about
  1.2 A for the Pi's 2.5 A, the regulator sees 11.5 V or more, and the Pi gets the regulator's own
  output, whatever the lead does.
- **Not 6 V.** At 6 V the lead carries about as much current as at 5 V, so it drops almost as
  much. The regulator would see 4.8 to 5.3 V. The D36V28F5 needs 5 V plus its dropout, which
  Pololu's graph puts at 1.0 to 1.2 V at these loads, so 6.0 to 6.2 V.

From [`voltage_drop.py`](voltage_drop.py), with a 3.5 m lead of 22 AWG (the 12 V adapter's 1.5 m
cord plus 2 m), a 30 mΩ barrel joint, an 85 % efficient regulator (Pololu's graph gives 93 %, so
this is cautious), and a 15 cm USB-C pigtail of 20 AWG to the Pi:

| Supply up 3.5 m (22 AWG) to a Pololu 5 V step-down | at 1.5 A | at 2.0 A | at 2.5 A |
|---|---|---|---|
| 12 V supply: volts at the regulator's input | 11.70 V | 11.59 V | 11.49 V |
| 6 V supply: volts at the regulator's input | 5.34 V (under its minimum) | 5.07 V (under its minimum) | 4.76 V (under its minimum) |
| 12 V, D36V28F5 (5 V ±4 %): volts at the Pi (lowest unit) | 4.96 V (4.76 V) | 4.94 V (4.74 V) | 4.93 V (4.73 V) |
| 12 V, D42V55F5 (5 V ±3 %): volts at the Pi (lowest unit) | 4.96 V (4.81 V) | 4.94 V (4.79 V) | 4.93 V (4.78 V) |
| 12 V, D42V55F5.3 (5.3 V ±3 %): volts at the Pi (lowest unit) | 5.26 V (5.10 V) | 5.24 V (5.08 V) | 5.23 V (5.07 V) |
| For comparison, the 27 W supply + 2 m extension (20 AWG) | 4.78 V | 4.67 V | 4.57 V (low) |

**What to buy, all from Pololu** (read on 28 November through camera Pi 2, during Pololu's Black
Friday sale; [`shopping_2026-11-28_pololu.json`](shopping_2026-11-28_pololu.json)):

| Qty | Part | Price | In stock |
|---|---|---|---|
| 1 | [D36V28F5, 5 V 3.2 A step-down regulator (#3782)](https://www.pololu.com/product/3782). 5.3 to 50 V in, 5 V ±4 %. At 12 V in, Pololu's graphs give about 4 A continuous and 93 % efficiency at 2.5 A. 17.8 × 20.3 × 8.8 mm, two M2 holes. Reverse-voltage, over-current and thermal protection | $23.95 | 189 |
| 1 | [Wall power adapter, 12 V 3 A, 36 W (#1774)](https://www.pololu.com/product/1774). UL-listed, 100 to 240 V AC, 1.5 m cord, 5.5 × 2.1 mm centre-positive plug. **Second pass: buy Mean Well's GST36U12-P1J instead** ([above](#parts-for-the-12-v-route-a-mean-well-supply-the-cord-the-pigtail-the-housing-28-november-2026-second-pass)) | $21.95 | 1,165 |
| 1 | [DC barrel jack to 2-pin terminal block (#2449)](https://www.pololu.com/product/2449). Takes the adapter's plug at the base of the arm; the lead up the arm goes into its screw terminals | $2.95 | 851 |
| | **Pololu subtotal** (shipping is free in the US over $75) | **$48.85** | |

Plus, from campus or the lab:

- **The lead:** 2 to 2.5 m of two-core wire, 22 AWG or heavier. High-flex silicone wire suits the
  service loops best. The ELC sells 16 to 18 AWG hookup wire at $0.13 a foot.
- **A USB-C plug pigtail** of about 15 cm, from the regulator's VOUT and GND to the Pi. No Pololu
  part does this. The ELC's 24-pin USB-C male breakout ($2.20) is another way to make one. **Second
  pass: an Adafruit 4473, kept whole (30 cm) to cross the J6 loop** ([above](#parts-for-the-12-v-route-a-mean-well-supply-the-cord-the-pigtail-the-housing-28-november-2026-second-pass)).

Choices and cautions:

- **For more margin, the [D42V55F5 (#5571)](https://www.pololu.com/product/5571):** 5 V ±3 %,
  6 A, 25.4 mm square with three M2 holes, $47.95, 103 in stock. At 2.5 A it's far from its limit,
  so it runs cooler inside a closed housing. Its [5.3 V version (#5572)](https://www.pololu.com/product/5572)
  would put the Pi at about 5.2 V, like the official supply, but Pololu had only 4.
- **Not the D36V50F5** (5 V 5.5 A, $44.95). It's on backorder.
- **None of these offers USB-PD,** so the Pi assumes a 3 A supply and caps its USB ports at
  600 mA. The CSI cameras don't use them. Leave `PSU_MAX_CURRENT` alone with the D36V28F5, since
  3.2 A is all it gives. With a D42V55F5, `PSU_MAX_CURRENT=5000` is honest.
- **The 24 V supply already in the BOM's optional list works with the same regulators** (they take
  up to 50 and 60 V). At 12 V the regulator wastes less as heat.

**The housing** (drawn in the second pass, [above](#parts-for-the-12-v-route-a-mean-well-supply-the-cord-the-pigtail-the-housing-28-november-2026-second-pass); it doesn't fit on the carrier):

- **The board:** the D36V28F5 is 17.8 × 20.3 × 8.8 mm with two Ø2.2 mm holes for M2, the D42V55F5
  25.4 mm square with three. Take the hole positions from Pololu's dimension diagram.
- **Heat:** about 1 W at 2.5 A from 12 V. Pololu warns the board can get hot enough to burn, so print
  the housing in PAHT-CF like the other arm parts, not PLA, give it vent slots, and hold the board
  on standoffs.
- **Strain relief:** clamp the 12 V lead where it enters, so a pull loads the housing and the
  carrier, not the solder joints. The same goes for the pigtail where it leaves, with 10 to 15 cm
  of slack to the Pi's socket.
- **On the carrier:** screw or zip-tie the housing beside the Pi, clear of the Active Cooler's
  intake.

**A check that needs no purchase:** when the 8 GB board is back online (it and the arm Pi were
offline on 28 November), power it from a 27 W supply through one of the lab's AINOPE extensions,
stream both cameras, add `stress-ng --cpu 4`, and read `vcgencmd pmic_read_adc EXT5V_V` and
`vcgencmd get_throttled`. If it holds above about 4.75 V, the extension is enough for now. If not,
the parts above settle it.

**How the search ran:** headed Chromium on camera Pi 2's desktop, driven from the runner with
mouse moves, clicks and typed searches, with downloads capped at 300 KB/s
([screenshot](headed-chromium_camera-pi-2_2026-11-28.png),
[D36V28F5 page](pololu_d36v28f5_2026-11-28.jpg)).

- **Pololu loaded fine.** DigiKey answered with a Cloudflare check.
- **Use the 8 GB board for heavier sites.** Camera Pi 2 is a 1 GB board running a livestream.
  While DigiKey's check ran, its swap filled, so I closed Chromium after one try. The livestream
  kept running.

## The plan: extend the official supply (24 October 2026)

sgbaird's call on [#10](https://github.com/vertical-cloud-lab/robot-arms/pull/10): keep Raspberry
Pi's 27 W supply and add a USB-C extension. The 12 V and 24 V routes further down stay as the
fallbacks if the Pi sags.

**What to buy:** [AINOPE USB-C extension, 240 W, 6.6 ft (2 m), B09FDWG61C](https://www.amazon.com/dp/B09FDWG61C),
$8.99, in stock on 24 October ([`shopping_2026-10-24.json`](shopping_2026-10-24.json)).

- **It's rated 5 A** (48 V / 5 A), which is the most the supply can push. It's male to female with
  all 24 pins, so the CC line carries the supply's 5.1 V / 5 A USB-PD offer through to the Pi.
- **Reach:** with the supply's 1.2 m lead, 3.2 m. It has 4.7 stars from 33,714 ratings (model H338-2M).
- **Shorter, if the supply can plug in nearer the arm:** [Faracent 240 W, 5 ft (1.5 m), B0BX34WY6W](https://www.amazon.com/dp/B0BX34WY6W)
  ($12.23) or [Cable Matters USB4 240 W, 3.3 ft (1 m), B0CNY9NJ4B](https://www.amazon.com/dp/B0CNY9NJ4B)
  ($13.99). Each metre less gives the Pi about 0.1 V more at 1.5 A.
- **Not** the UGREEN 30205: its title says 100 W, but its spec table says 3 A.
- **Distributors:** Tripp Lite's USB-C extensions (the U421 series) are 3 A / 60 W parts, and Adafruit's
  2 m one (5216, also at DigiKey) lists 31/32 AWG wire and no current rating, so neither.
- **McMaster-Carr** turned up no plain USB-C extension: a search of its site found only active USB
  extenders (a transmitter and a receiver). Its catalogue pages need JavaScript, so I couldn't read
  part numbers from it.
- **No listing gives the gauge of the power wires**, so the voltages below assume 20 AWG.

**The draw, measured on the 8 GB board** ([`measured_2026-10-24.json`](measured_2026-10-24.json)).
Camera Pi 1 has the HQ Camera and the Camera Module 3 Wide. Both ran for 30 s, encoding H.264 in
software at 30 fps (2028 × 1520 and 2304 × 1296), with the output thrown away.

- The PMIC's own rail readings went from 2.1 W idle to 4.4–5.9 W. Taking 85 % for the PMIC's
  efficiency, that's about 0.5 A idle and 1.1 to 1.5 A streaming at the input, 1.3 A on average.
  That's within the 1.5 A this page has always used.
- Robot control or vision models on the same board push it toward 2 to 2.5 A.

**What it leaves at the Pi** ([`voltage_drop.py`](voltage_drop.py)): the official supply at 5.1 V
plus one 240 W extension.

| Official 27 W supply + one 240 W extension (20 AWG) | at 1.5 A | at 2.0 A | at 2.5 A |
|---|---|---|---|
| 1 m extension, 2.2 m in all | 4.88 V | 4.81 V | 4.73 V |
| 1.5 m extension, 2.7 m in all | 4.83 V | 4.74 V | 4.65 V |
| 2 m extension, 3.2 m in all | 4.78 V | 4.67 V | 4.57 V (low) |
| 3 m extension, 4.2 m in all | 4.68 V | 4.54 V (low) | 4.40 V (low) |

- **Streaming two cameras, the 2 m extension leaves 4.78 V,** 0.15 V above the 4.63 V limit. At a
  busier 2.5 A it goes under, and only the 1 m one keeps a clear margin.
- **The 27 W supplies on the arm Pi and camera Pi 2 read 5.12 to 5.15 V at the Pi, idle,** a little
  above the 5.1 V the model uses.

**The 8 GB board isn't on a 27 W supply now.** Camera Pi 1's supply offers no USB-PD, so the Pi
assumes 3 A. It has flagged under-voltage since this boot (`throttled=0x50000`), and in the test it
sagged to 4.67–4.82 V, which is no better than the extension should give. The arm Pi and camera Pi 2
are on Raspberry Pi 27 W supplies (PD vendor 0x2e8a, offering 5.1 V / 5 A). Move the 8 GB board to
one of the lab's 27 W supplies now, without waiting for the extension.

**Which board rides on the wrist** (sgbaird, 24 October): the 8 GB, or else the 8 GB goes on
whichever camera Pi streams and controls the arm. Either way the 8 GB board does the most work, so
it's the one the extension has to carry. Swapping SD cards between boards is fine: the hostname,
Tailscale identity and logins live on the card, so the role moves with the card and the RAM stays
with the board.

**Checking it on the arm:**

1. Plug the extension between the 27 W supply's lead and the Pi, with the lead clamped to the
   carrier ([below](#stopping-a-yank-from-reaching-the-socket)).
2. Check that the Pi still sees 5 A: `od -An -tu4 --endian=big /proc/device-tree/chosen/power/max_current`
   should print 5000. It prints 3000 if the extension drops the PD offer.
3. Stream both cameras, run the real job, and read `vcgencmd pmic_read_adc EXT5V_V` and
   `vcgencmd get_throttled`. Above about 4.7 V, with bits 0 and 16 clear after a fresh boot, it's
   fine.
4. If not, keep the supply and the extension and add the PD step-down board
   ([below](#supplies-not-made-by-raspberry-pi-8-october-2026)): it asks the same supply for 12 V
   and makes 5 V on the carrier.

## A supply with a longer lead instead? (24 October 2026)

sgbaird asked on [#41](https://github.com/vertical-cloud-lab/robot-arms/pull/41) whether a different
supply with a longer cable could do it. At 5 V, no. A third search through camera Pi 2 ran 17
Amazon searches (360 results), opened 10 product pages, and checked PiShop.us, Adafruit, SparkFun
and Vilros. DigiKey, Mouser, Newark, Jameco and Micro Center answered 403 to the Pi. The results
are in [`shopping_2026-10-24_long-leads.json`](shopping_2026-10-24_long-leads.json).

- **Every supply that gives 5 V at 3 A or more has a captive lead of 1.5 m at most.**
  - Pi 5 supplies (5.1 V / 5 A): Raspberry Pi's 45 W has 1.5 m of 17 AWG, Argon's 27 W 1.5 m,
    TRASKIT's 59 in and Vilros's 27 W 5 ft. The others that give a length are 1.2 m.
  - Vilros's own page says its cable is attached, which answers the question left open on
    8 October. No Pi 5 listing describes a USB-C socket that would take a longer cable.
  - Pi 4 supplies (3 to 4 A) are no longer: CanaKit's 3.5 A has 5 ft of 18 AWG, and Adafruit's
    5 V / 4 A has 1.5 m of 20 AWG.
- **Everything with a lead of 8 ft or more gives 3 A or less at 5 V.**
  - The 10 ft and 16 ft 5 V adapters are 1 to 2 A, for security cameras.
  - JSAUX's 45 W Steam Deck charger ([B0BHYN49SV](https://www.amazon.com/dp/B0BHYN49SV), $25.99)
    has a 10 ft captive cable, but its 5 V profile is 3 A.
  - Phone and laptop chargers sold with 10 or 15 ft cables give 5 V at 3 A at most. That's the "any
    PD charger" row [below](#why-not-a-usb-c-extension).

What the longer leads would leave at the Pi ([`voltage_drop.py`](voltage_drop.py), same model):

| Supply and lead | Reach | at 1.5 A | at 2.0 A | at 2.5 A |
|---|---|---|---|---|
| Raspberry Pi 27 W (1.2 m, 17 AWG) + 2 m extension: the plan | 3.2 m | 4.78 V | 4.67 V | 4.57 V (low) |
| Raspberry Pi 45 W (1.5 m, 17 AWG) + 1.5 m extension | 3.0 m | 4.81 V | 4.72 V | 4.62 V (low) |
| Raspberry Pi 45 W (1.5 m, 17 AWG) + 2 m extension | 3.5 m | 4.77 V | 4.65 V | 4.54 V (low) |
| iUniker 5.25 V / 4 A (1.5 m, if 18 AWG) + 2 m extension | 3.5 m | 4.90 V | 4.78 V | 4.66 V |
| JSAUX 45 W, its own 10 ft lead at 5 V / 3 A (if 20 AWG), no extension | 3.05 m | 4.67 V | 4.55 V (low) | 4.44 V (low) |

- **If 3.2 m turns out short, use Raspberry Pi's 45 W supply** (SC1731): $16.95 and in stock at
  [PiShop.us](https://www.pishop.us/product/raspberry-pi-45w-usb-c-power-supply-white/), $16.50
  and in stock at [Adafruit](https://www.adafruit.com/product/6320). It makes the same 5.1 V / 5 A
  PD offer as the 27 W, on a lead 0.3 m longer and just as thick. With the same 2 m extension it
  reaches 3.5 m, the far end of the run, and leaves the Pi what the 27 W does at 3.2 m. It adds
  reach, not margin.
- **A longer lead can't add margin on its own.** Each metre of 20 AWG costs about 0.1 V at 1.5 A,
  so the Pi only gets more if the supply starts higher. The iUniker's 5.25 V (its 8 October
  listing) does that, but it has no PD, so the Pi assumes 3 A. It's already in the BOM as the other
  cheap test.
- **The JSAUX's single 10 ft cable is worse than the extension.** A charger's 5 V profile is
  nominally 5.0 V, not 5.1 V, and no listing gives the wire, so 20 AWG is the best case.
- **One cable with real margin means sending more than 5 V:** 12 V over USB-C to the PD step-down
  board, 24 V to a buck converter, or PoE ([below](#what-people-do-instead-send-a-higher-voltage-and-convert-at-the-pi)).

## Why not a USB-C extension

The background from 27 September and 8 October, and the reason the plan above gets checked on the
arm.


- **At 5 V, every milliohm counts.** The Pi 5 flags under-voltage below **4.63 V**, measured after
  its input fuse. A 5.1 V supply leaves 0.47 V for everything between the supply and the board.
- **A compliant USB-C cable may drop 0.75 V on its own:** 500 mV on VBUS plus 250 mV on GND at its
  rated current ([Benson Leung](https://medium.com/@leung.benson/what-does-it-mean-when-a-usb-c-cable-is-rated-at-3a-52b4fd66385e),
  from the USB Type-C spec). Longer cables are only compliant because they use thicker wire.
- **Extensions aren't allowed by the USB-C spec.** They add length and a second mated connector
  that no cable's budget allows for. They can also pass the supply's 5 A advertisement on through a
  lead that can't carry it.
- **The Pi 5 draws about 1.5 A** streaming two cameras, and up to 2.5 A with a busy CPU and the
  fan at full speed.

[`voltage_drop.py`](voltage_drop.py) ([`voltage_drop.json`](voltage_drop.json)). Copper at 20 °C, VBUS and GND both carrying the current, 20 mΩ per mated USB-C pair:

| Route (3 to 3.5 m to the wrist) | at 1.5 A | at 2.5 A |
|---|---|---|
| Official 27 W supply alone: its 1.2 m, 17 AWG lead (too short to reach) | 5.01 V | 4.95 V |
| Official supply + 2 m USB-C extension (22 AWG, one more mated pair) | 4.66 V | 4.37 V (low) |
| Official supply + 2 m 240 W (5 A) extension, if it really is 20 AWG | 4.78 V | 4.57 V (low) |
| Official supply + 2 m extension of a thin 3 A cable (26 AWG) | 4.18 V (low) | 3.56 V (low) |
| 5 A PD supply + one 3 m 5 A cable (20 AWG) | 4.77 V | 4.55 V (low) |
| 5 A PD supply + one 3 m 3 A cable (24 AWG) | 4.31 V (low) | 3.79 V (low) |
| iUniker 5.25 V / 4 A, 1.5 m lead (if 18 AWG) + 2 m 240 W extension (20 AWG) | 4.90 V | 4.66 V |
| Any PD charger's 5 V / 3 A profile (5.0 V) + a 3 m 240 W cable (20 AWG) | 4.64 V | 4.39 V (low) |
| 5 V / 2 A camera adapter with its 3 m USB-A to C cable (if 24 AWG) | 4.17 V (low) | 3.62 V (low) |
| 24 V up 3.5 m of 22 AWG, 5.1 V buck converter at the Pi | 5.10 V | 5.10 V (the converter sees 23.78 V; 0.9 % lost) |
| 12 V up 3.5 m of 22 AWG, 5.1 V buck converter at the Pi | 5.10 V | 5.10 V (the converter sees 11.56 V; 3.6 % lost) |
| Any PD charger with a 12 V profile + one 3 m 240 W cable, PD step-down board at the Pi | 5.10 V | 5.10 V (the board sees 11.71 V; 2.4 % lost) |
| Official supply's 12 V profile + 2 m 240 W extension, PD step-down board at the Pi | 5.10 V | 5.10 V (the board sees 11.72 V; 2.3 % lost) |

Even the best 5 V route, one continuous 3 m cable with 20 AWG conductors, sags under load. Any
extension is marginal at best.

## If you'd rather try an extension first (8 October 2026)

At the 1.5 A the Pi draws streaming two cameras, an extension rated for 240 W (5 A) leaves the Pi
at about 4.78 V, if its conductors are really 20 AWG. That's above 4.63 V, but only by 0.15 V. A
busy CPU (2.5 A) takes it under. No listing gives the gauge, so it's a $9 experiment, not a
design:

- **What to buy:** [AINOPE 240 W USB-C extension, 6.6 ft, B09FDWG61C](https://www.amazon.com/dp/B09FDWG61C),
  $8.99, in stock, checked through the CubXL Pi on 8 October. With the official supply's 1.2 m
  lead it reaches about 3.2 m.
- **How to tell whether it works:** on the wrist, stream both cameras and load the CPU, then read
  `vcgencmd pmic_read_adc EXT5V_V` (the Pi's own input voltage) and `vcgencmd get_throttled`.
  Any bit 0 or 16 set means under-voltage. If either shows up, go to the 24 V route below.
- **It still needs the strain relief.** An extension adds a second plug that can lever on a
  socket, so clamp the lead to the carrier as below.

## Supplies not made by Raspberry Pi (8 October 2026)

A second search through the CubXL Pi looked for any supply that both powers the Pi 5 and reaches
the wrist. The details are in [`shopping_2026-10-08.md`](shopping_2026-10-08.md).

- **At 5 V, none does.**
  - Where a supply with 3 A or more at 5 V gives its lead's length, it's 1 to 1.5 m.
  - The 3 m and 5 m 5 V adapters are 2 A (10 W) camera chargers, and they'd leave the Pi at 4.2 V.
  - Chargers sold with 10 ft cables give only 3 A at 5 V, and through 3 m that's 4.64 V.
- **The best 5 V-only test:** [iUniker's 5.25 V / 4 A supply](https://www.amazon.com/dp/B097P2NLVH)
  ($9.99) through the same 2 m extension. Its extra 0.15 V puts the Pi at 4.90 V streaming and
  4.66 V with a busy CPU, if its lead is 18 AWG. It has no PD, which CSI cameras don't need.
- **What does reach with margin is 12 V on the USB-C cable,** turned into 5 V on the carrier by a
  PD step-down board such as [eleUniverse's](https://www.amazon.com/dp/B0FR8VRWFJ) ($20.99, 34 g,
  9 to 24 V in, 5 V / 5 A out).
  - **Which cables work:** the board asks the charger for 12 V, so either the official supply
    through the extension, or any 12 V-capable charger and a 10 ft 240 W cable. At about 1.2 A on
    the cable, the drop no longer matters.
  - **Check the charger:** many phone and laptop chargers skip 12 V and offer only 5, 9, 15 and
    20 V.
  - **On the carrier:** fixed there, it puts its own socket, not the Pi's, at the end of the long
    cable. The carrier's CAD has no place for it yet.

## What people do instead: send a higher voltage and convert at the Pi

Robot integrators rarely send 5 V up an arm. They send 24 V (the arm's own tool voltage) or 48 V
Power over Ethernet, and put the 5 V converter next to the load. At 24 V the current is a fifth as
much for the same power, so the loss is a twenty-fifth. Thin, flexible wire is enough, and the
converter holds the Pi at 5.1 V whatever the lead does.

1. **24 V (or 12 V) plus a buck converter on the carrier (recommended).** Use a small 24 V supply at
   the base, and a two-core high-flex lead up the arm with the service loops. A 5 V / 5 A buck
   converter with a USB-C output sits on the carrier, with a 10 to 15 cm USB-C lead to the Pi. It's
   light and cheap, and a breakaway on a two-wire DC lead is easy. Don't take the 24 V from the
   PiPER's J6 XT30: the gripper shares that 2 A.
   - Almost none of these converters speak USB-PD. Without it, the Pi 5 assumes 3 A and caps its
     USB ports at 600 mA, which CSI cameras don't notice.
   - Setting `PSU_MAX_CURRENT=5000` in the bootloader EEPROM tells the Pi the supply can do 5 A,
     which removes the cap and the boot warning. Only set it if the converter can really deliver
     5 A.
2. **Power over Ethernet**, if the camera streams should be on a wire too. One Cat6 cable carries
   802.3at power (25.5 W at ~50 V) and gigabit Ethernet. At the base it needs a PoE+ injector or
   switch. At the Pi it needs a PoE HAT that fits a Pi 5, or an inline splitter with a USB-C output.
   It's heavier than option 1, and the RJ45 latch holds on, so a yank goes straight into the jack
   unless the cable is clamped.
3. **One continuous USB-C cable from a 5 V / 5 A supply**, no extension, 2 m at most, with 20 AWG
   (5 A, e-marked) conductors. That only works if the supply can sit within 2 m of the wrist along
   the arm, and at 3 m it's already below 4.63 V at 2.5 A (table above).

## Stopping a yank from reaching the socket

1. **Clamp the lead to the carrier** 20 to 30 mm from the plug, with slack between the clamp and the
   plug. A pull then loads the printed part, not the solder joints of the Pi's socket.
   `../sim/ccx_stress.py` checks what the carrier takes (see the main README's
   [Stress](../README.md#stress-calculix) section).
2. **Put a weak link on the arm's side of the clamp.** Use a magnetic breakaway, rated for the
   current, in the lead. The pull that separates it should sit well below what damages the socket or
   the mount. On the 24 V route this can be a two-pin magnetic DC connector, which only has to carry
   about 0.6 A.
3. **Use right-angle plugs at the Pi.** They put the plug body along the board, not sticking out
   from it, which shortens the lever a sideways pull acts through.

## What to buy

A shopping search on 2026-09-27 ran through the CubXL Pi's campus connection, since Amazon blocks
datacenter IPs. It recorded 69 candidates. The shortlist, with prices, specs and reasons, is in
[`shopping_2026-09-27.md`](shopping_2026-09-27.md), and all the candidates are in
[`shopping_2026-09-27.json`](shopping_2026-09-27.json). What it found:

- **No 5.1 V / 5 A supply has a lead longer than 1.5 m.** None has a detachable cable either.
  Raspberry Pi's new 45 W supply (SC1731, $16.95 at PiShop.us) is the longest official one, at
  1.5 m and 17 AWG. So no off-the-shelf 5 V supply reaches the wrist on one continuous cable.
- **Plain 5 V sources work.** PoE splitters, most PoE HATs and most buck converters offer no USB-PD.
  In that case the Pi 5 caps its USB ports at 600 mA, which doesn't matter for CSI cameras. If the
  source really can deliver 5 A, `PSU_MAX_CURRENT=5000` in the bootloader EEPROM (or
  `usb_max_current_enable=1` in `config.txt`) lifts the cap.
- **No magnetic breakaway publishes its pull-off force.** Measure it with a luggage scale, and
  compare it with the carrier's numbers in the main README's [Stress](../README.md#stress-calculix)
  section.

The parts for option 1, plus the alternatives:

| For | Part | Price | Note |
|---|---|---|---|
| 24 V at the base | [Mean Well GST36B24-P1J](https://www.amazon.com/dp/B0CNWH3N3H), 24 V 1.5 A | $23.99 | 36 W covers the Pi's worst case through the converter. Needs an IEC C8 mains lead |
| 5 V at the wrist | [PlusRoc 12/24 V to 5 V 5 A USB-C, potted, 2-pack](https://www.amazon.com/dp/B0FD735LFG) | $15.99 | No PD (the listing says so), so set `PSU_MAX_CURRENT=5000`. Weigh it before it goes on the carrier |
| 5 V at the wrist, with PD | [eleUniverse 5 V 5 A PD step-down board for Pi 5](https://www.amazon.com/dp/B0FR8VRWFJ) | $20.99 | Takes 9 to 24 V, or USB-C PD in at 12 V. It could run off any PD charger through one long 240 W USB-C cable. 34 g, open board. PD out is unverified |
| Breakaway | [Adafruit 5521](https://www.adafruit.com/product/5521) magnetic right-angle USB-C adapter | $14.95 | Passes every pin, so PD should get through. Check that the Pi reports 5 A at boot |
| PoE instead | [Waveshare PoE HAT (G)](https://www.amazon.com/dp/B0D7L5S9CK) + [TP-Link TL-POE160S injector](https://www.amazon.com/dp/B08LZZRX5N) | $22.99 + $19.99 | 802.3at, 5 V 5 A, and fits with the Active Cooler. It adds height the mount's CAD doesn't allow for yet |

Raspberry Pi's own PoE+ HAT for the Pi 5 isn't on sale yet.

![Amazon results for 10 ft USB-C cables, as seen through the Pi](search_long-usb-c-cables.png)
