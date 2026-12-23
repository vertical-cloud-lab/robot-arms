# Powering the wrist Pi through a HAT (2026-12-23)

Sterling asked on [#10](https://github.com/vertical-cloud-lab/robot-arms/pull/10#issuecomment-7983130287)
for a look at powering the wrist Pi (76zj) through a power HAT instead of the LM2596S converter in one
of regions A–E ([main README](../README.md#where-the-24-v-to-5-v-converter-could-go)). The reason is
[issue 61's 10-minute test](https://github.com/vertical-cloud-lab/robot-arms/issues/61#issuecomment-7973969147):
76zj was under voltage 2% of the time, and its 5 V input averaged 4.83 V against 5.11–5.14 V on the
other two Pis. This was desk work only. Nothing was bought, printed or sliced, the arm wasn't powered,
and no Pi was changed.

The detail behind this page:

- [`hat_survey_2026-12-23.md`](hat_survey_2026-12-23.md) and
  [`.json`](hat_survey_2026-12-23.json): the 16 boards and modules compared, with a source for every
  number.
- [`header_power_2026-12-23.md`](header_power_2026-12-23.md): what Raspberry Pi says about powering a
  Pi 5 through its header.
- [`agilex_j6_2026-12-23.md`](agilex_j6_2026-12-23.md): what AgileX says about the J6 port, the
  gripper and the arm's supply.
- [`../cad/power_hat.py`](../cad/power_hat.py): the fit check, writing
  [`../exports/power_hat.json`](../exports/power_hat.json) and the renders below.

## Recommendation

**Use Electrokit's Power Supply HAT for Raspberry Pi 5 (EKM002). Feed it from its own 24 V supply at
the base, through a thin lead up the arm, and not from J6.**

- **Of the two best HATs, it's the one that fits as it comes.**
  - Both camera ribbons go straight up through its slot. The slot is open at one edge, so the HAT
    slides on and off over the ribbons.
  - Its window over the fan and its 15 mm spacers suit the Active Cooler.
  - It clears the gripper, the collar screws, both cameras' pictures and the arm at J5's and
    J6's limits.
  - No printed part changes. The Pi's four screws become longer (M2.5 × 30 with three washers
    under each head) and go into the nuts the carrier already has.
- **It's the right part electrically.**
  - It takes 6–36 V and gives 5.1 V at up to 5 A.
  - Its input is protected against reversed polarity.
  - Its output is protected against back-feed, so a USB-C supply can be plugged in alongside it.
- **The catch is buying it.**
  - Electrokit's [terms](https://www.electrokit.com/en/general-terms) say "We do not deliver
    outside the EU, with the exception of Norway". I found no US seller.
  - It costs 249 SEK with VAT, and 149 were in stock on 23 December.
  - Someone in Europe, or a forwarding service, has to get one to the lab.
- **If that can't happen, don't fall back to UUGear's Witty Pi 5 HAT+.** It's the best HAT sold in
  the US, but it doesn't fit as it comes:
  - It needs taller standoffs and a riser.
  - One standoff has to be left out to let the Wide's ribbon past.
  - It covers the whole cooler.
  - It has its own microcontroller between the supply and the Pi, and that has to be set up before
    the Pi boots by itself.

  Fall back instead to the converter route: a Pololu D36V28F5 regulator in region B, wired to header
  pins 4 and 6 (with [the cautions below](#4-powering-through-the-header)).

What the HAT fixes:

- **Why 76zj sags now.** Its 5 V comes about 3.2 m from the base: the 27 W supply's lead plus the
  USB-C extension, with their connectors. Issue 61 put the sag there rather than in the Pi.
- **What the HAT changes.** It makes 5.1 V 15 mm from the Pi's header.
- **Why the lead can be thin.** At 24 V the Pi's worst case, 8.8 W in issue 61, is about 0.41 A
  through a 90%-efficient converter.

## 1. The HATs

Prices and stock as of 23 December 2026. Every figure is linked in the
[survey](hat_survey_2026-12-23.md), along with what wasn't published.

| Board | In | 5 V out | Ribbons and Active Cooler | Weight | Protection | Price, US stock |
|---|---|---|---|---|---|---|
| [**Electrokit EKM002**](https://www.electrokit.com/en/stromforsorjningskort-for-raspberry-pi-6-32vin-5a) ([manual](https://www.electrokit.com/upload/quick/00/9e/90ee_Power-Supply-HAT-manual-en.pdf)) | 6–36 V | 5 A | 10 mm slot over both camera connectors, open at the edge; window over the fan; 15 mm spacers and riser included | Not published; ~18 g estimated from its STEP | Input reverse polarity; output reverse polarity and back-feed | 249 SEK; **not sold to the US** |
| [**UUGear Witty Pi 5 HAT+**](https://www.uugear.com/product/witty-pi-5/) ([manual](https://www.uugear.com/doc/WittyPi5_UserManual.pdf)) | 6–30 V | Up to 5 A | One 2 mm slot, by CAM/DISP 0 only; its 11 mm standoffs leave it about 1 mm over the cooler | 28 g | None stated | [$59.95 at Adafruit](https://www.adafruit.com/product/6449), 84 in stock |
| [Joy-IT PiEnergy Mini](https://joy-it.net/en/products/RB-PE01) | 6–36 V | 3 A | Covers header pins 1–10 only; probably hits the cooler | 15 g | None stated | No US seller |
| [Waveshare 2-CH CAN HAT+](https://www.waveshare.com/2-ch-can-hat-plus.htm) | 7–36 V | Not rated | Not stated | Not found | Not stated | $24.99 |
| [Pololu D36V28F5](https://www.pololu.com/product/3782) (baseline, wired to the header) | 5.3–50 V | ~3.6 A at 24 V in | Off the Pi | 3.3 g | Reverse voltage, over-current, over-temperature | $31.95, 11 available |
| [Pololu D42V55F5](https://www.pololu.com/product/5571) (baseline) | 5–60 V | ~7.1 A at 24 V in | Off the Pi | 6.5 g | Reverse voltage, over-current, over-temperature | $47.95, 383 available |
| [LM2596S module](https://protosupplies.com/product/lm2596s-adjustable-dc-dc-step-down-module/) (baseline) | 4.5–40 V | 1.5 A continuous (retailer's rating) | Off the Pi | 10.5 g | Current limit and thermal shutdown in the chip only | $1.59 |

- **The LM2596S module is too small for a Pi 5.** Its 1.5 A continuous rating is below the Pi's
  1.76 A worst case in issue 61 (8.8 W), before any USB load.
- **Ruled out as well:**
  - The boards rated to 24 V at most have no margin on a 24 V bus: Yahboom YB-MPP01, 52Pi EP-0225,
    Geekworm Pi5-5V5APD and Sequent's Watchdog HAT.
  - Joy-IT's StromPi 3 is "not compatible" with the Pi 5.
  - Pi-Plates' POWERplate24 is bigger than the Pi.
  - UUGear's Zero2Go Omini gives 2 A.
- **Couldn't find:**
  - The Electrokit board's weight, and its riser's dimensions.
  - Any US seller of it.
  - The Witty Pi 5's input protection, and its efficiency at 24 V.
  - A current rating for Waveshare's board.
  - The survey lists the rest.

## 2. Fit on the mount (485abc6)

`power_hat.py` puts each HAT on the Pi as the mount is now. Each HAT is boxes taken from its maker's
STEP file, part by part:

- Electrokit's [EKM002_03-STEP.zip](https://docs.electrokit.com/modules/EKM002/EKM002_03-STEP.zip).
- UUGear's [WittyPi5.step](https://www.uugear.com/repo/WittyPi5/WittyPi5.step).

The Pi's camera connectors are where Raspberry Pi's own
[STEP](https://datasheets.raspberrypi.com/rpi5/RaspberryPi5-step.zip) has them. They are 1.6 to 2.8 mm
further along the board than in `piper_mount.py`'s box model of the Pi.

![Now, with Electrokit's HAT, and with the Witty Pi 5, from the Pi's side and from the fingertips](../renders/power_hat.png)

![Where the ribbons leave the Pi under each HAT](../renders/power_hat_ribbons.png)

**Electrokit's HAT fits as it comes. The Witty Pi doesn't.** Numbers from
[`power_hat.json`](../exports/power_hat.json):

| Check | Now | Electrokit EKM002 | Witty Pi 5 HAT+ |
|---|---|---|---|
| Spacers | — | Its own 15 mm ones | 16 mm, not supplied; its 11 mm ones would put it on the cooler |
| Gripper, fingers 0–100% open | — | 11.6 mm clear | 11.6 mm clear |
| Mount, HQ thumbscrews, screwdriver runs to the collar and tab screws | — | Clear | Clear |
| Either camera's picture | — | Clear | Clear |
| Flange face (nothing may go behind it) | 1.5 mm in front | 1.5 mm in front | Its USB-C socket 0.02 mm behind |
| Ribbons | — | Both straight up its slot, 0.7 and 1.0 mm from the HAT | The HQ's touches the end of its 2 mm slot. The Wide's can only leave under the HAT, 1.1 mm over the Ethernet jack and 1.3 mm under the board, through one of the standoffs |
| Ribbon route, HQ and Wide | 203 and 209 mm | 235 and 206 mm | 237 and 196 mm |
| Over the Active Cooler | — | 5.0 mm of air; 16% of the cooler's top open | 6.0 mm of air; 1% open |
| Pi side's reach from the J6 axis | 72.7 mm | 75.3 mm | 81.9 mm, 85.3 mm with its lead |
| Weight added | — | About 28 g (the board's 18 g is my estimate) | 37 g |
| M2.5 screw length that works, under the head | — | 26.9–29.4 mm | 27.3–29.8 mm |

- **The wrist swings no wider.** The camera side already reaches 110 mm from the J6 axis, and
  both HATs stay inside that.
- **The ribbons.** The routes are the model's paths from each camera to its connector. Both fit the
  300 mm cables on order. Both HATs need the HQ on CAM/DISP 0 and the Wide on CAM/DISP 1, the
  other way round from now.
- **The screws.** Each one goes from the HAT's top face down into the carrier's existing nut. Below
  26.9 mm the thread doesn't fill the nut, and above 29.4 mm it reaches the gripper body. An
  M2.5 × 30 with three 0.5 mm washers under its head leaves 28.5 mm: it fills the nut and stops
  1 mm short of the gripper.

**At the arm.** `power_hat.py` swept the gripper, the mount and each HAT against the PiPER's links
with [`arm_sweep.py`](../cad/arm_sweep.py), over 11,160 poses. It took each HAT twice: as the board
alone, and with its lead drawn as a stiff 20 mm stub leaving the terminal. The poses:

- J1–J3 at rest (0, 0, 0) and in the ready pose (0, 60, −60);
- J4 from −100 to 100 in 50° steps;
- J5 from −75 to 75 in 5° steps;
- J6 all the way round in 10° steps.

Results:

- **Ready pose: clear everywhere.** Both HATs clear J5's full ±75° at every J4 and J6 tried.
  - Both boards stay at least 65.7 mm from link 4. Electrokit's lead stub comes to 54.5 mm.
  - Both come within 15.3 mm of link 5. The mount is already 2.6 mm from link 5, so neither HAT is
    the closest part.
- **Folded rest pose: the boards change nothing, but Electrokit's lead might.** Folded, the gripper alone
  meets the arm's base and links 1 and 2 past J5 +35 (at J4 0), and the mount past J5 +20.
  - Neither board narrows the range: each alone is clear to J5 +25 at J4 0, past the mount's +20.
  - Electrokit's lead touches when drawn as a stiff 20 mm stub pointing at the arm:
    - link 2 at J4 ±100 with J5 below −20;
    - link 1 or 2 at J4 between −50 and 50 with J5 above +10.
  - A real lead bends. Tie it to the carrier straight away and run it back along the arm. Today's
    USB-C lead leaves from the same edge, and it isn't in the model either.

![The ready pose at J5's limits, with J6 turned to bring Electrokit's HAT and lead nearest link 4](../renders/power_hat_arm.png)

**What would have to change on the carrier.**

- **For Electrokit's HAT, nothing.** Only the Pi's four screws get longer.
- **For the Witty Pi, nothing either, but its stack would change:**
  - 16 mm standoffs in place of its 11 mm ones, and a 5 mm header extender.
  - Leave out the standoff at the Pi's USB-C/Ethernet corner so the Wide's ribbon can pass under
    the board. It would then be held by three.
  - Widen its 2 mm slot for the HQ's ribbon.
  - Its USB-C socket, 0.02 mm behind the flange face, can stay: the sweep keeps it 15 mm from
    link 5.
  - Even then it covers 99% of the cooler.

## 3. Where the 24 V comes from

**Take it from a supply of its own, not from J6.**

**AgileX's own numbers.** The lab's note that J6 gives 24 V / 2 A is AgileX's:

- The English user manual
  ([V1.0 2025.06, PDF p. 34](https://cdn.shopify.com/s/files/1/0551/0630/6141/files/PIPER_Product_User_Manual_EN_1.pdf?v=1794214904)):
  "The end joint reserves the XT30 2+2 interface … Voltage: 24V, current: 2A MAX."
- The current Chinese manual
  ([V2.1.0, 2026-11-18, §5.4](https://agilexsupport.yuque.com/staff-hso6mo/alxgtf/ge7fevr2roh4tx33))
  says the same: DC 24 V, 2 A maximum.

AgileX gives no current for the gripper, only power: "Maximum power consumption ≤50W . The
comprehensive power consumption ≤30W" at DC 24 V (English manual, p. 12).

**The budget doesn't fit.**

- By that figure the gripper alone may draw up to 2.08 A at 24 V (1.25 A averaged).
- The Pi adds about 0.41 A at its worst.
- Together that's about 2.5 A, from a port rated 2 A.

**AgileX doesn't allow it either.**

- §5.4 of the Chinese manual: "末端接口仅适配松灵生产设备，严禁接入其他 CAN 设备"
  ("the end interface is only for AgileX's own devices; connecting other CAN devices is strictly
  forbidden").
- §1 of the same manual: no modification of the arm of any kind.
- The only J6 splitter AgileX documents is a cable for its own TEGO handle and Pika gripper.

**What a power cut does to a Pi on J6.**

- **When the arm is off.** The arm's brick is on the IoT Relay's normally-off outlet, switched by
  mpzy's GPIO17. It is on only while `arm_power.py run` runs a program
  ([Arm Control README](https://github.com/vertical-cloud-lab/robot-arms/blob/main/PiPER%20Sandbox%20Scripts/Arm%20Control/README.md)).
  So the arm is unpowered most of the day.
- **When the power goes.** Unplugging the arm, AgileX's optional E-stop module and a reboot of
  mpzy all cut the arm's whole 24 V too.
- **What the Pi does.** A Pi on J6 would stop within milliseconds every time.
  - Raspberry Pi publishes no hold-up time and no power-fail signal for the Pi 5
    ([header power notes, §6](header_power_2026-12-23.md#6-sudden-power-loss-the-pi-5-and-its-sd-card)).
  - It does boot by itself when power returns.
- **The SD card.** Every cut is a hard power-off, so a write in flight can be lost or leave a file
  corrupt. ext4's journal protects the file system's structure, not the data being written, and the
  FAT `/boot` partition has no journal. Raspberry Pi's
  [resilient file system white paper](https://pip.raspberrypi.com/documents/RP-003610-WP) recommends
  a read-only root (raspi-config's overlay file system) for a Pi that loses power like this.
- **The streams.** The cameras would be dark whenever the arm is off, and for the Pi's boot at the
  start of each run. They couldn't show the cell before the arm powers up, which is when someone
  checks that the workspace is clear.

**A supply of its own avoids all of that.**

- It is a small 24 V supply at the base, always on, and a two-core lead up the arm.
- At 0.41 A the lead can be thin. 3 m of 24 AWG drops about 0.2 V there and back, and the HAT takes
  anything from 6 V up.
- Use the 24 V route already in the BOM, without its converter (parts below).

**Measuring the gripper's current**, since AgileX doesn't publish it. For someone at the arm:

1. **What you need.** An inline DC power meter that holds the peak current, with XT30 plugs or
   adapters. RC-hobby "watt meters" do this; 0.01 A resolution is enough.
2. **Where it goes.** Between the arm's 24 V brick and its XT30 adapter lead. That puts it on the
   arm's main supply, not at J6, so nothing on the arm is opened or modified.
3. **The arm's pose.** The arm is in its rest pose on its stops, motors disabled, as it is at power-on.
   The test never enables the joints, so nothing but the fingers moves.
4. **Clear the fingers.** Keep hands away from the fingers. Have a block of foam ready to grip.
5. **Baseline.** Power the arm with `arm_power.py run -- <your script>` from mpzy, or the relay as
   usual. Read the meter with the arm powered but disabled.
6. **Enable the gripper only.** Use piper_sdk's `GripperCtrl` with the enable code. Don't use
   `EnablePiper()`, which also enables the joints and sends the gripper hunting for its zero
   ([Arm Control README](https://github.com/vertical-cloud-lab/robot-arms/blob/main/PiPER%20Sandbox%20Scripts/Arm%20Control/README.md)).
   Read the meter with the gripper holding still.
7. **Open and close.** Open and close fully five times at the default speed. Note the peak and the
   running current.
8. **Grip at full force.** Close on the foam block at the gripper's maximum effort and hold for
   5 s. Note the peak and the steady current.
9. **Work out the gripper's share.** It is each reading minus the step 5 baseline. Compare it with
   2 A.
10. **Afterwards.** Disable the gripper and let `arm_power.py` cut the power. The trials database picks the session
    up at its next refresh.

## 4. Powering through the header

The HAT feeds the Pi through header pins 2 and 4 (5 V) and the ground pins, not through USB-C. The
detail, with quotes and links, is in [`header_power_2026-12-23.md`](header_power_2026-12-23.md).

**What it bypasses.** USB-C power goes through an over-voltage protection FET. Raspberry Pi engineer
jdb says "The overvoltage protection only applies to the USB-C port"
([forum](https://forums.raspberrypi.com/viewtopic.php?p=2194234#p2194234)).

- **No PD negotiation.** On the header there is none, so the Pi assumes a 3 A supply unless told
  otherwise.
- **Probably no other input protection.** Raspberry Pi publishes no Pi 5 schematic and says nothing
  about a fuse or reverse-polarity protection, so assume there is none.
- **Still working:** the PMIC's under-voltage lockout at 4.1 V, the 4.63 V under-voltage flag and
  the USB ports' current limiter.
- **So the HAT carries the protection.** Electrokit's protects its input against reversed polarity
  and its output against back-feed, and its regulator (TI LMR14050) has current limiting and
  thermal shutdown.

**USB-C plugged in at the same time.**

- **Raspberry Pi** says nothing stops current flowing from the header back out of the USB-C socket.
  Phil Elwell: "multiple power supplies is not really recommended"
  ([raspberrypi/linux #6678](https://github.com/raspberrypi/linux/pull/6678#issuecomment-2991703051)).
- **The HAT+ specification** puts it on the HAT: a Power HAT+ "must only source current and tolerate
  accidental use while connected to USB-C power".
- **Electrokit** says its output is protected against back-feed, "which allows the Raspberry Pi to be
  supplied via the USB-C connector and the Power Pi HAT simultaneously".
- **So with Electrokit's HAT** it's safe to plug USB-C in, for example on the bench. In normal use
  leave it unplugged, so there's one supply.
- **With a bare Pololu regulator on the header** it isn't safe: never plug USB-C in, and tape over the
  socket.

**Settings.**

- **`PSU_MAX_CURRENT=5000` goes in the bootloader EEPROM** (`sudo rpi-eeprom-config --edit`), as
  [`README.md`](README.md) already says.
  - Raspberry Pi documents it only as a bootloader setting
    ([docs](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#PSU_MAX_CURRENT)).
  - Its `/chosen/power` reference says header-powered Pis should "define `PSU_MAX_CURRENT` in the
    bootloader configuration".
  - Users who put it in `config.txt` report it did nothing.
  - **Electrokit's manual has it in `config.txt`, which is the wrong place.**
  - It tells the firmware to skip PD and assume 5 A. That lifts the USB ports' 600 mA cap and the
    desktop's 5 A warning.
  - The cameras are on CSI, so the Pi runs without it. Set it anyway, since the HAT really gives 5 A.
- **`usb_max_current_enable=1`** is a `config.txt` setting.
  - It only raises the USB ports' limit, from 600 mA to 1.6 A.
  - `PSU_MAX_CURRENT=5000` turns it on by itself, so it isn't needed.
  - Bootloaders from 23 September to 15 October 2026 lost this setting. That was fixed on 21 October.
- **Update the bootloader first.** Use 2026-10-21 or later. The default channel had 2026-12-02 on
  23 December.
- **Watch the voltage, not the reset flags.** Since the 2026-08-12 bootloader, the PMIC's
  under- and over-voltage reset flags are masked when the Pi is powered through the header.
  `vcgencmd pmic_read_adc EXT5V_V`, `vcgencmd get_throttled` and the kernel log still work.
- **Check that it boots by itself.** By default a Pi 5 boots on its own when power returns. But a
  5 V that rises too slowly (one case was 25 ms to 4.1 V) leaves the PMIC in standby until someone
  presses the power button. Test it by switching the 24 V off and on a few times (below).

## 5. Parts list

For the recommendation. Prices as listed on the date shown.

| Qty | Part | Price | Note |
|---|---|---|---|
| 1 | [Electrokit Power Supply HAT for Raspberry Pi 5](https://www.electrokit.com/en/stromforsorjningskort-for-raspberry-pi-6-32vin-5a) (art. 41022175) | 249 SEK with VAT (23 Dec) | EU and Norway only. Comes with four 15 mm M2.5 spacers, eight M2.5 screws and the 40-pin riser |
| 1 | [Mean Well GST36U24-P1J](https://www.trcelectronics.com/products/mean-well-gst36u24-p1j), 24 V 1.5 A, 2.1 mm plug | $19.48 (7–8 Oct, BOM) | Already in the BOM's 24 V route |
| 2 | [Adafruit 327](https://www.adafruit.com/product/327) 2.1 mm barrel extension, 1.5 m | 2 × $2.95 (BOM) | With the supply's own lead, enough to reach the wrist |
| 1 | [Adafruit 368](https://www.adafruit.com/product/368) 2.1 mm jack to screw terminals | $2.00 (BOM) | Tied to the carrier; two short pieces of solid 22 AWG from it into the HAT's WAGO terminal, which is made for solid wire |
| 4 | M2.5 × 30 screws, plus 12 M2.5 washers (0.5 mm) | Stock parts | Through the HAT, its spacers, the Pi and the printed spacers into the carrier's nuts. Three washers under each head leave 28.5 mm, which fills the nut and stops 1 mm short of the gripper. No stock M2.5 × 28 turned up |
| 2 | Raspberry Pi 5 camera cables, 300 mm | Already on the PiShop order | The HQ's route grows to about 235 mm |

That's about $27 in the US plus the HAT and its shipping. The BOM's PlusRoc converter ($15.99) and
the USB-C extension drop out.

**If the HAT can't be had:** a [Pololu D36V28F5](https://www.pololu.com/product/3782) ($31.95, 11
available, rationed) or [D42V55F5](https://www.pololu.com/product/5571) ($47.95) in region B. Wire it
to header pins 4 and 6 through a 2×3 socket, with a fuse in the 24 V lead (Pololu suggests one
for the D42V55F5). Region B means making the carrier's plate longer.

## 6. Install and test

1. **On USB-C, before anything changes.**
   - Update the bootloader to 2026-10-21 or later (`sudo rpi-eeprom-update -a`).
   - Set `PSU_MAX_CURRENT=5000` with `sudo rpi-eeprom-config --edit`, then reboot.
   - Check with `vcgencmd bootloader_config` and `cat /proc/device-tree/chosen/power/max_current`.
2. **Shut down and unplug USB-C.**
3. **Swap the ribbons.** Plug the HQ's ribbon into CAM/DISP 0 and the Wide's into CAM/DISP 1. The
   model's routes have them the other way round, so they cross over the connectors. Through the
   slot they mustn't cross. Afterwards check which camera number each one comes up as in the
   streaming setup.
4. **Fit the HAT.**
   - Push the riser onto the Pi's header.
   - Take out the Pi's four screws and put in the M2.5 × 30 screws, with three washers each. They go
     through the HAT, the 15 mm spacers, the Pi, the printed spacers and the carrier, into the
     existing nuts.
   - Slide the HAT down so both ribbons enter its slot from the open edge.
5. **Wire the 24 V.**
   - Check the polarity with a meter before connecting.
   - Run the two short solid wires from the jack adapter into the WAGO terminal, + and − as marked.
   - Tie the lead to the carrier 20–30 mm from the HAT, where the USB-C lead is tied now, with a
     service loop.
6. **Power on and check.**
   - Switch on the 24 V. The Pi should boot.
   - `vcgencmd pmic_read_adc EXT5V_V` should read about 5.1 V.
   - `vcgencmd get_throttled` should be `0x0`.
   - `dmesg | grep -i voltage` should show nothing.
7. **Rerun issue 61's 10-minute monitor** with both streams on.
   [`pi_power/pi_supply_monitor.py`](https://github.com/vertical-cloud-lab/robot-arms/blob/18be045/pi_power/pi_supply_monitor.py)
   is on issue 61's branch. Pass means:
   - 0 ms under voltage (2.0% before);
   - 5 V mean 5.0 V or more (4.83 before);
   - SoC temperature within a few °C of issue 61's 60.5 °C mean, since the HAT sits over the cooler.
8. **Power-cycle the 24 V five times.** The Pi should come up by itself every time. If it ever waits
   with a red LED, the 5 V is rising too slowly (section 4).
9. **With someone at the arm and the workspace clear,** run the arm through J5's limits with J6 turned
   each way. Check that the 24 V lead and the ribbons don't catch.

## 7. Decisions for Josh and Sterling

1. **Can someone get an Electrokit HAT from Europe?** That could be a colleague, a forwarding service,
   or asking Electrokit for an exception. If not, the fallback is the Pololu in region B. The Witty
   Pi isn't the fallback.
2. **Is a separate 24 V supply and lead up the arm acceptable?** J6 is out: AgileX's 2 A is the
   gripper's alone, AgileX forbids third-party loads there, and the arm is off between runs.
3. **Can the camera ports be swapped (HQ on CAM/DISP 0)?** The streaming setup on 76zj may name the
   cameras by number.
4. **Is anyone willing to measure the gripper's current** (section 3)? It's only needed if J6 power
   ever comes back up.
