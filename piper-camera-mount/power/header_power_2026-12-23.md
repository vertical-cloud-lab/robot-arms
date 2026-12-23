# Powering a Raspberry Pi 5 through the 40-pin header's 5 V pins: what Raspberry Pi says

> Desk research by Claude for [#10](https://github.com/vertical-cloud-lab/robot-arms/pull/10#issuecomment-7983130287),
> 23 December 2026, from public sources only. "My estimate" and "inference" mark figures that
> nobody published. The summary and the recommendation are in [`hat.md`](hat.md).

Researched 2026-12-23. This was read-only web research: nothing was logged into or posted, and no Pi was touched.

Each section separates three kinds of source:

- **Official:** Raspberry Pi Ltd documentation, datasheets, white papers and repositories.
- **Raspberry Pi engineers:** posts whose author carries the forum rank "Raspberry Pi Engineer & Forum Moderator", or GitHub comments by Raspberry Pi engineers.
- **Community:** everyone else, plus my own inferences, which are always marked as such.

## Sources and versions

**Documentation.** The documentation was read from its source, [raspberrypi/documentation](https://github.com/raspberrypi/documentation) at `691dd27` (2026-12-15), which is what www.raspberrypi.com/documentation is built from. The live site returns 403 to scripts, so I spot-checked two passages on the live pages and they matched word for word: PSU_MAX_CURRENT, including its typo, and WAIT_FOR_POWER_BUTTON. Source links below are pinned to that commit with line numbers. Some live-page anchors are derived from AsciiDoc section titles, so they may differ slightly.

**PDFs:**

- **HAT+ specification:** [RP-008281-DS-2](https://datasheets.raspberrypi.com/hat/hat-plus-specification.pdf). Its release history ends "17 December 2026".
- **White paper "USB Power Delivery on Raspberry Pi 5":** [RP-009856-WP-1](https://pip-assets.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-009856-WP-1-USB%20Power%20delivery%20on%20Raspberry%20Pi%205.pdf), release 1, 5 Mar 2026.
- **White paper "Making a more resilient file system":** [RP-003610-WP](https://pip.raspberrypi.com/documents/RP-003610-WP). Its release history lists release 3 on 7 Aug 2026; the colophon says "Release 2".
- **White paper "Extra PMIC features":** [RP-004340-WP](https://pip.raspberrypi.com/documents/RP-004340-WP).
- **Raspberry Pi 5 product brief:** [RP-008348-DS-10](https://datasheets.raspberrypi.com/rpi5/raspberry-pi-5-product-brief.pdf).
- **CM5 datasheet:** [RP-008180-DS-9](https://datasheets.raspberrypi.com/cm5/cm5-datasheet.pdf). This is the CM5, not the Pi 5, and is labelled CM5 wherever it is used.
- **PoE+ HAT product brief:** [RP-008321-DS-1](https://datasheets.raspberrypi.com/poe/poe-plus-hat-product-brief.pdf).

**Repositories:**

- [raspberrypi/rpi-eeprom](https://github.com/raspberrypi/rpi-eeprom) at `21f50c3` (2026-12-16), `firmware-2712/release-notes.md`. The newest Pi 5 bootloader is 2026-12-15 ("latest"); the default is 2026-12-02.
- [raspberrypi/utils](https://github.com/raspberrypi/utils) `eeptools` at `c766eb3`.
- [raspberrypi/hats](https://github.com/raspberrypi/hats) at `348dbf8`, which is deprecated and from the Pi 1–3 era.
- [raspberrypi-ui/pplug-power](https://github.com/raspberrypi-ui/pplug-power) at `0e7ab50`, the desktop's power warnings.
- [raspberrypi/linux](https://github.com/raspberrypi/linux) `rpi-6.18.y` at `ffa0639`, for `raspberrypi-hwmon`.
- [RPi-Distro/raspi-config](https://github.com/RPi-Distro/raspi-config) `trixie` at `22cea75`.

**People:**

- jdb, jamesh, PhilE, timg236 and dp11 on the forums all carry the rank "Raspberry Pi Engineer & Forum Moderator".
- On GitHub, `pelwell` is Phil Elwell (PhilE on the forums) and `timg236` is Tim Gover, whose profile says "Raspberry Pi".
- Gordon Hollingworth (CTO Software) is quoted from comments marked "Raspberry Pi Staff" under the [Introducing Raspberry Pi 5](https://www.raspberrypi.com/news/introducing-raspberry-pi-5/) post.

---

## Short answers

1. **What header power bypasses.**
   - Raspberry Pi has published no Pi 5 schematic and no list of input-protection parts.
   - Its engineers say USB-C power passes an inline over-voltage-protection FET that "only applies to the USB-C port". The header 5 V pins sit on the board's 5 V rail after that FET (jdb), and they "aren't directly connected" to the USB-C contacts (dp11).
   - Header power therefore gets no over-voltage cut-off and no USB-PD negotiation, so the firmware assumes 3 A.
   - The PMIC's own monitoring still applies. Its under-voltage lockout at 4.1 V forces STANDBY, the 4.63 V low-voltage flag still works, and the PMIC still records reset reasons.
   - Nothing official describes a fuse, reverse-polarity protection or an ideal diode on the Pi 5 input.

2. **USB-C plugged in while the header is powered.**
   - Raspberry Pi nowhere says there is an ideal diode or switch blocking current from the 5 V rail back out of USB-C VBUS.
   - The HAT+ specification puts the burden on the HAT: a Power HAT+ "must only source current and tolerate accidental use while connected to USB-C power".
   - Phil Elwell: "multiple power supplies is not really recommended".
   - A community measurement shows USB-C VBUS rising to the header supply's voltage, which is back-feeding.
   - So treat it as "avoid, and make the HAT safe if it happens".

3. **Settings.**
   - **`PSU_MAX_CURRENT`** is documented only as a bootloader EEPROM setting (`sudo rpi-eeprom-config --edit`). The config.txt reference never mentions it. I found no Raspberry Pi statement on whether it is read from config.txt; community reports say putting it there does nothing.
   - **`usb_max_current_enable=1`** belongs in `config.txt`, or in the EEPROM's `[config.txt]` section. It raises the USB-port limit from 600 mA to 1.6 A and allows USB boot. It does not change `max_current`, so the desktop warning stays.
   - **HAT+ EEPROMs.**
     - An EEPROM at I2C address 0x53 (Power MODE1) makes the firmware set `usb_max_current_enable` itself.
     - The EEPROM's `current_supply` value, in mA, feeds `max_current` (bootloader 2025-03-19 or later for standard HAT+s, 2025-07-03 or later for all).
     - `max_current` is the maximum over all power sources.
   - **The warning** "This power supply is not capable of supplying 5A" appears whenever `max_current` < 5000. It is removed by:
     - `PSU_MAX_CURRENT=5000`;
     - a MODE1 HAT+ EEPROM;
     - a `current_supply` of 5000 or more;
     - a PD supply that offers 5 V at 5 A.

4. **Under-voltage.**
   - Documented at 4.63 V ±5% (all models since B+ except the Zeros). Below it the CPU and GPU are throttled and the kernel logs it. Raspberry Pi says to keep the supply above 4.8 V.
   - The PMIC also has an under-voltage lockout at 4.1 V that forces STANDBY.
   - `vcgencmd get_throttled` and `vcgencmd pmic_read_adc EXT5V_V` are documented for the Pi 5 with no exception for header power.
   - Raspberry Pi does not say what EXT5V_V measures in that case. Community readings show it follows the header supply.
   - The 2026-08-12 bootloader masks the PMIC's under-voltage and over-voltage reset flags when the Pi is powered through the header.

5. **HAT+ specification.**
   - A HAT that powers the Pi is a "Power HAT+".
   - It must only source current and must tolerate USB-C power being connected.
   - It must supply at least 3 A at 5.1 V; 5 A at 5.1 V is "strongly" recommended.
   - Its EEPROM address declares MODE0 (~3 A) or MODE1 (~5 A).
   - It must be safe in the STANDBY state.
   - The specification does not explicitly require an ideal diode. The old, deprecated HAT guide recommended one.

6. **Sudden power loss.**
   - Raspberry Pi's guidance:
     - power loss can corrupt storage, so shut down properly or use a UPS;
     - keep ext4 journaling and write barriers;
     - prefer a read-only root (raspi-config's overlay file system, or SquashFS/EROFS) with a small read-write data partition;
     - protect the FAT `/boot`;
     - write files with `fsync()` and `rename()`.
   - By default the Pi 5 boots by itself when power returns. A slowly rising supply can leave the PMIC in STANDBY, waiting for the power button.
   - Raspberry Pi publishes no hold-up time and no power-fail warning signal for the Pi 5.
   - The RTC keeps time on its optional battery "for months".

7. **Header current limit.**
   - I found no Raspberry Pi rating for current through the Pi 5's 5 V header pins.
   - Raspberry Pi's own HAT+ specification expects at least 3 A, and recommends 5 A at 5.1 V, through them. Its PoE+ HAT for Pi 3B+/4 is rated 5 V/4 A.
   - The GPIO page only says the 5 V pins "Provide power to compatible, low-current peripherals".

---

## 1. Protection on the Pi 5's USB-C input that the header 5 V pins bypass

### Official

- **Documentation, "Back-powering"** ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#back-powering), [source L234-L236](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L234-L236)). This is about badly made USB hubs, but it is the only official sentence saying that power entering other than through the supply input skips protection:
  > "We don't recommended this because power supplied to the Raspberry Pi through the hub bypasses the protection circuitry built into the Raspberry Pi, leaving it vulnerable to damage in the event of a power surge."

  It does not say what that circuitry is on the Pi 5.
- **Documentation, "Power supplies and Raspberry Pi OS"** ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-supplies-and-raspberry-pi-os), [source L215-L232](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L215-L232)):
  > "The PMIC has built-in ADCs that, among other things, can measure the supply voltage `EXT5V_V`."
  > "You can't see USB current or anything else connected directly to 5V, because this bypasses the PMIC."

  The second sentence concerns measurement: loads on the raw 5 V rail are not metered by the PMIC.
- **PMIC reset reasons** ([configuration.html, "Power supply properties /chosen/power"](https://www.raspberrypi.com/documentation/computers/configuration.html), [source L1063-L1099](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/reference.adoc?plain=1#L1063-L1099)):
  > "`power_reset`:: Raspberry Pi 5 only. A bit field indicating the reason why the PMIC was reset."

  The bits are: 0 Over voltage, 1 Under voltage, 2 Over temperature, 3 Enable signal, 4 Watchdog. No thresholds are published.
- **The PMIC part** ([Introducing Raspberry Pi 5](https://www.raspberrypi.com/news/introducing-raspberry-pi-5/)):
  > "the Renesas DA9091 "Gilmour" power-management IC (PMIC). This integrates eight separate switch-mode power supplies to generate the various voltages required by the board"

  The same post says it includes "a real-time clock (RTC)" and "a PC-style power button".
- **USB-C CC sensing** (white paper RP-004340-WP). This is why a header supply cannot be identified:
  > "On later revisions of Raspberry Pi 4 and Raspberry Pi 400, and all models of the Raspberry Pi 5, the ADCs are wired up to the USB-C power connector on CC1 and CC2."
- **No negotiation on the header** (white paper RP-009856-WP, "Bypassing USB PD negotiation"):
  > "In some circumstances, users may not wish to employ the USB-C power socket, preferring instead to supply power via the GPIO pins. … If USB PD is not present on the supply, the Raspberry Pi SBC will assume a 5V 3A supply by default."
- **The USB ports have a current limiter**, 600 mA or 1.6 A, plus over-current reporting (`usb_over_current_detected`). This protects downstream USB loads, not the input.
- **No Pi 5 schematic is published.** The documentation links "schematic drawings" for the 4B, 3B+ and 3B ([source L132](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/sbcs/sbc-models.adoc?plain=1#L132)) but nothing for the Pi 5.

### Raspberry Pi engineers

- **jdb, 16 Feb 2024** ([p=2194201](https://forums.raspberrypi.com/viewtopic.php?p=2194201#p2194201)), in "Raspberrypi 5 not booting directly when powered over GPiO" (t=364720):
  > "There's your answer - 25ms to go from 0 to >4.1V. There is an undervoltage lockout on the PMIC that will activate at 4.1V, forcing the STANDBY state, which incidentally cuts off VBUS as well. This is intended to prevent boot looping or cycling VBUS on/off if a weak PSU is used. With a slow rise time, the undervoltage lockout will operate because the time spent with the PMIC powered but below the critical threshold exceeds the UVLO debounce time. When powering from the USB-C port, there's an inline overvoltage protection FET that initially blocks input volts until the detection circuit powers up, which is why there's a steep rise to 5V."
- **jdb, same day** ([p=2194234](https://forums.raspberrypi.com/viewtopic.php?p=2194234#p2194234)). He was answering "Also looks like 5V from GPIO is bypassing said over voltage protection set, right?":
  > "Dunno, the debounce is not specified in our datasheet. The critical window is the rise from ~3.5V to 4.1V (PMIC power-on reset threshold to UVLO threshold). The overvoltage protection only applies to the USB-C port. It's there to stop fake/badly-behaving PD power supplies from incorrectly supplying 9/15/20V and exploding the Pi."
- **dp11, 26 Dec 2023** ([p=2173105](https://forums.raspberrypi.com/viewtopic.php?p=2173105#p2173105)), in "rpi5 (power) schematic" (t=362068). He was replying to a user who claimed the header 5 V and 0 V pins are wired straight to the USB-C socket's contacts:
  > "The 5V pins aren't directly connected on a Pi5"
- **timg236** ([p=2193965](https://forums.raspberrypi.com/viewtopic.php?p=2193965#p2193965), t=364720):
  > "if a critical undervoltage level is detected by the PMIC at any time then it will enter the STANDBY state and you would have to press the power button to exit standby state."
  > "The EEPROM does not have any influence on the PMIC init sequence."
- **jamesh** ([p=2183537](https://forums.raspberrypi.com/viewtopic.php?p=2183537#p2183537), t=362068), on releasing a Pi 5 schematic:
  > "I can ask around, but it'll take time even if it gets the go ahead"

### Community (not official)

- trejan, [t=362068](https://forums.raspberrypi.com/viewtopic.php?t=362068): "There is a big N-channel MOSFET." and "There is a current limited switch that feeds the 4 USB ports combined."
- rpdom, [p=2168149](https://forums.raspberrypi.com/viewtopic.php?p=2168149#p2168149): "There isn't any additional protection on the Pi 5 when powered from the USB plug."
- A user repairing a Pi 5 after shorting 5 V to GND ([p=2385774](https://forums.raspberrypi.com/viewtopic.php?p=2385774)) found only a MOSFET between USB-C and the header 5 V pins, and no fuse or e-fuse.

### Not found

- A Pi 5 schematic.
- Any official statement on whether the Pi 5 input has a fuse or polyfuse, reverse-polarity protection, TVS or surge protection, or an ideal diode.
- The over-voltage FET's threshold, or the PMIC's over-voltage threshold.

### Inference

On a header supply the Pi 5 has:

- **no** over-voltage cut-off;
- **no** known reverse-polarity protection, so treat it as none;
- **no** current limit on the input;
- **still** the PMIC's under-voltage lockout at 4.1 V, the 4.63 V low-voltage flag and the PMIC reset-reason logging;
- **still** the USB-port current limiter.

The HAT has to supply the protection that is missing: an over-voltage clamp or crowbar, reverse-polarity protection on the 24 V input, and current limiting or a fuse.

---

## 2. USB-C connected while the header 5 V pins are powered

### Official

- **HAT+ specification, §4 "Power HAT+s":**
  > "If a HAT+ supplies power to the Raspberry Pi via the 5V GPIO pins, it is called a Power HAT+."
  > "A Power HAT+ must only source current and tolerate accidental use while connected to USB-C power. Standard AC/DC power supplies, such as the Raspberry Pi 15W and 27W power supplies, also do not sink current."
- **Phil Elwell (pelwell), 2025-06-20** ([raspberrypi/linux PR 6678](https://github.com/raspberrypi/linux/pull/6678#issuecomment-2991703051)):
  > "`max_current` is calculated as the maximum of all the sources in the system, including any USB-C supply. In practice the available current may be higher than this, but probably not a simple summation, and multiple power supplies is not really recommended."
- **Legacy HAT rules** ([raspberrypi/hats README L28](https://github.com/raspberrypi/hats/blob/348dbf8/README.md?plain=1#L28)). This repository is deprecated and its design guide covers Pi 1–4-era boards:
  > "If back-powering via the 5V GPIO header pins you must make sure that it is safe to do so even if the Pi 5V supply is also connected. Adding an ideal 'safety' diode as per the relevant section of the design guide is the recommended way to do this."

  From the [design guide L79-L86](https://github.com/raspberrypi/hats/blob/348dbf8/designguide.md?plain=1#L75-L86):
  > "NOTE that the Raspberry Pi 3B+, 4B, Zero and ZeroW **do not** include an input ZVD. … If a HAT back-powers a Pi and uses a power source that does not try to sink current (and will safely stop/pause regulation if its input voltage is higher than its regulation voltage) it is OK to not include a ZVD on a HAT. If you are unsure or don't know then please include the ZVD! The HAT designer is responsible for the safety of their product."

  ZVD means an ideal-diode circuit.
- **Do not hot-plug HATs.** From the documentation, "Power button" ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-button), [source L17](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-button.adoc?plain=1#L17)):
  > "Connecting a HAT can reset the PMIC. Always disconnect your device from the power supply before connecting a HAT."

  timg236 in [documentation issue 3276](https://github.com/raspberrypi/documentation/issues/3276#issuecomment-1896624632):
  > "In the shutdown state the hat will still have 5v and possibly 3v3 connected so attempting to hotplug a hat in this state would be bad. Always remove power cable before adding or removing HATs. This applies to all rpi models"

### Raspberry Pi engineers on the Pi 5 power path

- jdb (above) describes the USB-C path as "an inline overvoltage protection FET that initially blocks input volts until the detection circuit powers up".
- dp11 (above): the header 5 V pins "aren't directly connected".

Neither says the FET blocks reverse current once it is on.

### Community (not official)

- **ANANDREDDY**, "Dual Power Source Behavior" ([t=388575](https://forums.raspberrypi.com/viewtopic.php?t=388575)):
  - The `EXT5V_V` reading was "5.111 V" on the USB-C adapter alone and "5.285 V" on a PoE+ HAT alone.
  - With both connected: "the voltage on the USB-C port rises to match the PoE+ HAT's 5.285 V… suggesting backfeeding from GPIO to USB-C".
  - In the same thread, W. H. Heydt wrote: "It is generally a bad idea to use two power sources simultaneously."
- **thagrol** ([p=2348271](https://forums.raspberrypi.com/viewtopic.php?p=2348271#p2348271)), on header power with USB-C connected to a host: back-powering "could go either way - to the USB host or to the Pi's PSU depending on which has the (slightly) higher voltage."

### Not found

- Any Raspberry Pi statement that the Pi 5 has an ideal diode, reverse-current blocking or a switch between USB-C VBUS and the 5 V rail.
- Any statement that having both connected is safe, or that it is unsafe, beyond the HAT+ rule above.

### Inference

- Once the over-voltage FET is on, a MOSFET conducts both ways. Treat VBUS and the header 5 V as one node: whichever source is higher feeds the other, as the community measurement shows.
- So the HAT must not sink current when a USB-C supply sits a little higher. It also must not push current into a USB-C supply or host when it is itself higher, unless that is acceptable.
- An ideal-diode or ORing controller on the HAT's 5 V output covers the first case.
- For the second case, either accept it (official supplies "do not sink current", so they just stop regulating), or tell users never to plug in USB-C while the HAT is powering the Pi.

---

## 3. Settings for header power

### 3a. `PSU_MAX_CURRENT`: bootloader EEPROM configuration

#### Official

- **Documentation, "Raspberry Pi bootloader configuration" → `PSU_MAX_CURRENT`** ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#PSU_MAX_CURRENT), [source L621-L629](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/eeprom-bootloader.adoc?plain=1#L621-L629)). The typo is in the original:
  > "Raspberry Pi 5 only.
  > If set, this property instructions the firmware to skip USB power-delivery negotiation and assume that it is connected to a power supply with the given current rating.
  > Typically, this is either set to `3000` or `5000` for either a low- or high-current capable power supply.
  > Default: `""`"
- **The section's scope** ([source L25](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/eeprom-bootloader.adoc?plain=1#L25)):
  > "This section describes all the configuration items available in the bootloader. The syntax is the same as config.txt but the properties are specific to the bootloader."
- **`/chosen/power` reference** ([source L1067](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/reference.adoc?plain=1#L1067)):
  > "`max_current`:: The maximum current in mA that the power supply can supply. The firmware reports the value indicated by the USB-C, USB-PD or PoE interfaces. For bench power supplies (for example, connected to the GPIO header) define `PSU_MAX_CURRENT` in the bootloader configuration to indicate the power supply current capability."
- **White paper RP-009856-WP:**
  > "Firmware EEPROM configuration: There is an option to bypass the USB PD system in the EEPROM settings used by the bootloader. PSU_MAX_CURRENT If set, this property instructs the firmware to skip USB Power Delivery negotiation and assume that it is connected to a power supply with the given current rating. Typically, this would be set to either 3000 or 5000, i.e. low- or high-current power supplies."
- **How to edit it.** The same documentation uses `sudo rpi-eeprom-config --edit` (or `-e`) for other bootloader keys, for example `POWER_OFF_ON_HALT` ([source L189-L198](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L189-L198)).
- **The config.txt reference** (`config_txt/*.adoc`) never mentions `PSU_MAX_CURRENT`.
- **The `[config.txt]` section** goes the other way, from EEPROM into config.txt ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#config_txt), [source L780-L783](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/eeprom-bootloader.adoc?plain=1#L780-L783)):
  > "After reading `config.txt` the GPU firmware `start4.elf` reads the bootloader EEPROM config and checks for a section called `[config.txt]`. If the `[config.txt]` section exists then the contents from the start of this section to the end of the file is appended in memory, to the contents of the `config.txt` file read from the boot partition."
- **rpi-eeprom:**
  - `PSU_MAX_CURRENT` appears nowhere else in the release notes.
  - In the 2026-12-15 Pi 5 bootloader image, the string `PSU_MAX_CURRENT` sits in the plaintext table of bootloader-config keys, next to `POWER_OFF_ON_HALT`, `BOOT_UART`, `BOOT_ORDER` and `WAKE_ON_GPIO`.
  - That is weak evidence of where it is parsed, and it is my inference from `strings`, not a statement.

#### Raspberry Pi engineers

- **timg236, 4 Oct 2023** ([p=2141123](https://forums.raspberrypi.com/viewtopic.php?p=2141123#p2141123), "Raspberry Pi5 USB-C PD"):
  > "If you are building a custom power supply then it may be simpler to not do USB-PD at all. There is an EEPROM config setting (e.g PSU_MAX_CURRENT=5000). This tells the Pi to skip USB-PD completely treat this as a bench power supply and assume that the supply can supply the given amount of current."
- **jamesh, 20 Dec 2023** ([p=2170925](https://forums.raspberrypi.com/viewtopic.php?p=2170925#p2170925), t=357129):
  > "So, it looks like the Bootloader EEPROM has had PSU_MAX_CURRENT=X set, which is not the right way of handling a lower spec supply. This is telling the firmware that this is bench power supply and that it should not attempt USB-PD and assume that it is 5A capable…"
  > "For a 3A supply put usb_max_current_enable in config.txt OR in the EEPROM config say [config.txt] usb_max_current_enable=1"
- **jamesh, 19 Dec 2023** ([p=2170627](https://forums.raspberrypi.com/viewtopic.php?p=2170627#p2170627)):
  > "The downside of setting the MAX_CURRENT flag is power brownouts."

  He suggests checking with `vcgencmd get_throttled`.
- **timg236, 2026-10-16** ([rpi-eeprom issue 899](https://github.com/raspberrypi/rpi-eeprom/issues/899#issuecomment-6218943184)):
  > "A temporary workaround is to add PSU_MAX_CURRENT=5000 in the EEPROM config"

#### Community (not official)

- RonR ([t=368060](https://forums.raspberrypi.com/viewtopic.php?t=368060)): it "belongs in the bootloader config rather than config.txt".
- g8gkq ([p=2159418](https://forums.raspberrypi.com/viewtopic.php?p=2159418#p2159418), [p=2159525](https://forums.raspberrypi.com/viewtopic.php?p=2159525#p2159525)) had `usb_max_current_enable=1` in config.txt and still saw the warning. Adding "PSU_MAX_CURRENT=5000" (to the EEPROM) "and rebooted, which solved the issue."
- aBUGSworstnightmare ([p=2306649](https://forums.raspberrypi.com/viewtopic.php?p=2306649#p2306649)), paraphrased: with `PSU_MAX_CURRENT=5000` in the EEPROM, the bootloader's diagnostic screen shows the supply as 5 A "custom". With only `usb_max_current_enable=1` it shows 3 A.
- Third-party forums report that `PSU_MAX_CURRENT` in config.txt had no effect (paraphrased): [Argon40](https://forum.argon40.com/t/argon-v3-power-supply-requires-5a/2274?page=2) and [Lyrion](https://forums.lyrion.org/forum/user-forums/3rd-party-hardware/1743204-build-new-raspberry-pi-5-picoreplayer-lms-server/page17).

#### Answer

Put it in the bootloader EEPROM configuration:

```
sudo rpi-eeprom-config --edit
#   PSU_MAX_CURRENT=5000
```

Reboot, then check it with `vcgencmd bootloader_config`. Raspberry Pi never documents it as a config.txt option. I found no official statement on whether a config.txt copy is read, and users report that it is not.

### 3b. `usb_max_current_enable` in config.txt

#### Official

- **White paper RP-009856-WP:**
  > "usb_max_current_enable=1 Informs the system to allow the USB ports to draw up to 1600mA (i.e. 1.6A) rather than 600mA."
  > "usb_max_current_enable will be set automatically if the Raspberry Pi SBC has successfully negotiated 5V 5A with a PD power supply, or if PSU_MAX_CURRENT has been set to 5000."
  > "On Raspberry Pi 5, USB boot will be disabled if 5V 5A is not available. Setting either PSU_MAX_CURRENT=5000 or usb_max_current_enable=1 will re-enable USB boot."
- **Documentation, "Differences on Raspberry Pi 5"** ([source L74-L78](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/bootflow-eeprom.adoc?plain=1#L74-L78)):
  > "USB boot is disabled by default when connected to a 3A power supply. Set `usb_max_current_enable=1` in `/boot/firmware/config.txt` to enable USB boot. Alternatively, you can press the power button a single time on a failed USB boot to temporarily enable `usb_max_current_enable` and continue booting."
- **`/chosen/power` reference** ([source L1093](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/reference.adoc?plain=1#L1093)):
  > "`usb_max_current_enable`:: Zero if the USB port current limiter was set to the low-limit during boot; or non-zero if the high limit was enabled. The high level is automatically enabled if the power supply claims 5A max-current OR `usb_max_current_enable=1` is forced in `config.txt`"
- **Documentation, "Enable or disable USB current limit"** ([live](https://www.raspberrypi.com/documentation/computers/configuration.html#usb-current-limit), [source L60-L79](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/performance.adoc?plain=1#L60-L79)):
  > "WARNING: Disabling the USB current limit can cause system instability, crashes, or data loss if connected USB devices require more power than the power supply can safely deliver."

  raspi-config's "P4 USB Current" writes exactly `usb_max_current_enable=1` into `/boot/firmware/config.txt` ([raspi-config L3655-L3689](https://github.com/RPi-Distro/raspi-config/blob/22cea75/raspi-config#L3655-L3689)).
- **Not from an overlay.** Phil Elwell, 2025-02-23 ([PR 6678](https://github.com/raspberrypi/linux/pull/6678#issuecomment-2676991856)):
  > "Setting the `usb_max_current_enable` property in your overlay has no effect except to add the property to the DTB - the firmware doesn't read it because it sees it too late."
- **A bootloader regression to avoid** ([rpi-eeprom release notes L247-L250](https://github.com/raspberrypi/rpi-eeprom/blob/21f50c3/firmware-2712/release-notes.md?plain=1#L247-L250), in 2026-10-21):
  > "pi5: Fix usb_max_current_enable config setting. The addition of the bootloader_allow_mfg_downgrade key in the 2026/09/23 release conflicted with usb_max_current_enable key."

  The affected builds are "latest" 2026-09-23 to 2026-10-15, and the 2026-09-25 build, which was the default until 2026-11-02.
- **Gordon Hollingworth, 3 Oct 2023** (blog comment, "Raspberry Pi Staff"):
  > "It is possible (as it has always been), to power through the GPIO connector, you would need to add a config parameter to config.txt or the EEPROM to set the USB current limit to 1.6A"

#### Raspberry Pi engineers

- **jamesh, 31 Jan 2024** ([p=2187937](https://forums.raspberrypi.com/viewtopic.php?p=2187937#p2187937)):
  > "When powering via GPIO, there is no negotiation at all, so 3A is assumed."
- **PhilE, 1 Feb 2024** ([p=2188345](https://forums.raspberrypi.com/viewtopic.php?p=2188345#p2188345)):
  > "I've checked the bootloader code, and I can confirm that a button press is only required if doing a USB mass storage device boot AND no 25W PD-capable supply is detected AND usb_max_current_enable=1 is not set in config.txt AND it is a cold boot (not a reboot)."

  And in [p=2188257](https://forums.raspberrypi.com/viewtopic.php?p=2188257#p2188257): "It applies to any non-PD supply."
- **jamesh, 22 Apr 2024** ([p=2214334](https://forums.raspberrypi.com/viewtopic.php?p=2214334#p2214334)):
  > "If you don't tell the Pi that the power supply is 5a capable, then you will get warning messages as the Pi then assumes a 3A maximum."

#### Community

rpdom ([t=357129](https://forums.raspberrypi.com/viewtopic.php?t=357129), "Powering the Raspberry Pi 5"):

> "The usb_max_current_enable option prevents the limit on USB, but the Pi still assumes a 3A PSU"

### 3c. HAT+ EEPROM fields that declare a power source

#### Official: HAT+ specification

- **Table 1, EEPROM I2C address suffixes:**
  - `10` Power (MODE0): "A HAT+ that provides sufficient power for a Raspberry Pi but not peripherals (∼3A), that does not electrically connect to GPIOs 2-27. Power HAT+s are not backwards-compatible with older firmware."
  - `11` Power (MODE1): "…sufficient power for a Raspberry Pi and peripherals (∼5A)…"
  - `00` Standard: "Any HAT+ that uses the typical HAT+ pins also used by legacy HATs, including HAT+s that also provide power."
  - The addresses are therefore 0x50 Standard, 0x51 Stackable, 0x52 MODE0 and 0x53 MODE1.
  - "Power HAT+ addresses determine how much power the host Raspberry Pi attempts to draw from the HAT+. Firmware treats the address as variable input to the associated overlay."
- **§4.1:**
  > "If the firmware sees a MODE1 Power HAT+, it automatically sets usb_max_current_enable=1."
- **§4.2:** the overlay may set `/chosen/power` `hat_current_supply` in mA. The example uses a default of `<2500>`, `mode0` → 3000 and `mode1` → 5000.

#### Official: eeptools

- [eeprom_settings.txt L30-L31](https://github.com/raspberrypi/utils/blob/c766eb3/eeptools/eeprom_settings.txt#L30-L31):
  > "# How much current the HAT+ can supply, in milliamps
  > current_supply 0"
- [eeplib.h](https://github.com/raspberrypi/utils/blob/c766eb3/eeptools/eeplib.h#L44) defines `ATOM_POWER_SUPPLY_TYPE = 0x0006` and `struct power_supply_d { uint32_t current_supply; /* In milliamps */ }`.
- [eepmake.c L353-L361](https://github.com/raspberrypi/utils/blob/c766eb3/eeptools/eepmake.c#L353-L361) treats `current_supply` as a HAT+-only feature. The old HAT field `back_power` is rejected for HAT+s ([L404-L406](https://github.com/raspberrypi/utils/blob/c766eb3/eeptools/eepmake.c#L404-L406)).
- The HAT+ specification's Table 5 still lists atom types "0x0006-0xfffe reserved for future use", so the tools are ahead of the specification.

#### Official: firmware history

From [rpi-eeprom firmware-2712/release-notes.md](https://github.com/raspberrypi/rpi-eeprom/blob/21f50c3/firmware-2712/release-notes.md):

- **2024-02-05:** "Add support for probing HAT+ POE HATs".
- **2024-04-05:** "arm_dt: Update max_current to match HAT value". Phil Elwell calls 2024-04-05 "the first version with full HAT+ support" ([PR 6257](https://github.com/raspberrypi/linux/pull/6257#issuecomment-2214344625)).
- **2025-03-19:** "Add current_supply to HAT+ support … check for a current_supply setting in the EEPROM of a normal (non-stackable) HAT+."
- **2025-07-03:** "Improve HAT+ current handling. In shipping firmware, the current_supply value is only being used in the case of a normal (non-stacked) HAT+, but that is unnecessarily restrictive. Also, the presence of MODE0 and MODE1 power HATs is not reflected in the value of max_current. See: https://github.com/raspberrypi/linux/pull/6678"
- **2025-08-20:** `force_eeprom_read=0` now cuts off "all HAT I2C probing … including any automatic settings of usb_max_current_enable".

#### Raspberry Pi engineers: how the firmware uses the fields

Phil Elwell's rules from 2025-06-20 ([PR 6678](https://github.com/raspberrypi/linux/pull/6678#issuecomment-2991703051)) became the 2025-07-03 change:

> "1. For each HAT, calculate a current supply value which is:
>   * for a MODE0 power HAT, its `current_supply` property if set, otherwise 3000,
>   * for a MODE1 power HAT, its `current_supply` property if set, otherwise 5000, and
>   * for a non-power HAT, the value of its `current_supply` property, where an absent `current_supply` property is equivalent to 0.
> 2. `max_current` is calculated as the maximum of all the sources in the system, including any USB-C supply. …
> 3. `usb_max_current_enable` is set whenever `max_current` is at least 5000 (or if running on a CM5)..
> 4. Any value of the `hat_current_supply` property set by an overlay is too late to influence `usb_max_current_enable`, but it will be included in `max_current`."

He also wrote:

- **2024-07-09** ([PR 6257](https://github.com/raspberrypi/linux/pull/6257#issuecomment-2217848087)):
  > "the presence of a Mode 1 Power HAT+ EEPROM address is used to indicate the presence of a high current supply. The value of `hat_current_supply`/`max_current` in DT is only there to provide more accurate information to the kernel and/or userspace."
- **2025-02-26** ([PR 6678](https://github.com/raspberrypi/linux/pull/6678#issuecomment-2684693695)):
  > "There is a hole in the specification - it doesn't address the concept of non-stackable HATs (those that use the GPIOs other than 0 & 1) that also supply power."

  The fix he describes is to let Standard (0x50) EEPROMs declare their power. He also said "We will relax the requirements on power HATs that they do not interact with the other GPIOs, with the proviso that any product description must clearly state that the result is not stackable."

The published HAT+ specification (17 Dec 2026) still does not contain these relaxations or the `current_supply` atom.

### 3d. What `/proc/device-tree/chosen/power/max_current` reports, and the 5 A warning

**Where the warning comes from:** pplug-power `check_psu()` ([src/power.c L80-L95](https://github.com/raspberrypi-ui/pplug-power/blob/0e7ab50/src/power.c#L80-L95)), run once at desktop start:

```c
if (system ("raspi-config nonint is_cmfive") == 0) return;
FILE *fp = fopen (POWER_PATH "max_current", "rb");   // POWER_PATH "/proc/device-tree/chosen/power/"
...
if (val < 5000) wrap_notify (pt->panel, _("This power supply is not capable of supplying 5A\nPower to peripherals will be restricted"));
```

The same plugin raises two other warnings:

- "Reset due to low power event", when `power_reset & 0x02` ([L97-L112](https://github.com/raspberrypi-ui/pplug-power/blob/0e7ab50/src/power.c#L97-L112)).
- "Low voltage warning", from the hwmon `in0_lcrit_alarm` ([L268-L280](https://github.com/raspberrypi-ui/pplug-power/blob/0e7ab50/src/power.c#L268-L280)).

The table below is mostly assembled from the statements above. Rows marked "inferred" have no single official sentence.

| Power source and settings | `max_current` | `usb_max_current_enable` | 5 A warning |
| --- | --- | --- | --- |
| USB-C PD supply offering 5 V/5 A | 5000 | 1 | no |
| USB-C without PD or without the 5 A PDO | 3 A assumed (white paper); 3000 inferred | 0 | yes |
| Header supply, nothing set | 3 A assumed (white paper, jamesh); 3000 inferred | 0 | yes |
| Header + `usb_max_current_enable=1` in config.txt | unchanged (inferred from the docs, community, pplug-power) | 1 | yes |
| Header + `PSU_MAX_CURRENT=5000` in the EEPROM | 5000 | 1, automatic (white paper) | no |
| Header + `PSU_MAX_CURRENT=N`, N < 5000 | N | 0 unless set | yes (e.g. N=4500, [geerlingguy issue 597](https://github.com/geerlingguy/raspberry-pi-pcie-devices/issues/597), community) |
| MODE1 Power HAT+ (0x53) | `current_supply` or 5000 (2025-07-03 or later) | 1, automatic | no, if ≥ 5000 |
| MODE0 Power HAT+ (0x52) | `current_supply` or 3000 (2025-07-03 or later) | 1 only if ≥ 5000 | yes, unless ≥ 5000 |
| Standard HAT+ (0x50) with `current_supply` | max of that and the other sources | 1 if ≥ 5000 | depends |
| Overlay sets `hat_current_supply` | counted in the max | not affected (too late) | depends |

**How to check.** Phil Elwell's command from [PR 6257](https://github.com/raspberrypi/linux/pull/6257) prints the current-related properties:

```
(cd /proc/device-tree/chosen/power/; for a in *current*; do echo -n $a; od -An -td4 --endian=big $a; done)
```

The reporter's output with a 0x53 EEPROM was `hat_current_supply 5000`, `max_current 5000`, `usb_max_current_enable 1`, `usb_over_current_detected 0`.

**What removes the warning.** Anything that makes `max_current` at least 5000:

- `PSU_MAX_CURRENT=5000` in the bootloader EEPROM configuration, for a plain header supply;
- a Power HAT+ EEPROM at 0x53, or a `current_supply` of 5000 or more;
- a 5 V/5 A PD supply.

`usb_max_current_enable=1` alone does not remove it. Only claim 5000 if the supply really delivers 5 A at the pins; jamesh warns the cost of over-claiming is brownouts.

---

## 4. Under-voltage detection when powered from the header

### Official

- **Documentation, "Power supply warnings"** ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-supply-warnings), [source L200-L204](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L200-L204)):
  > "On all models of Raspberry Pi since the Raspberry Pi B+ (2014) except the Zero range, there is low-voltage detection circuitry that will detect if the supply voltage drops below 4.63 V (±5%). This will result in an entry being added to the kernel log."
  > "Low quality power supplies can corrupt storage or cause unpredictable behaviour within the Raspberry Pi."
- **Documentation, "Monitoring voltage"** ([config_txt.html](https://www.raspberrypi.com/documentation/computers/config_txt.html#monitoring-voltage), [source L378-L391](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/config_txt/overclocking.adoc?plain=1#L378-L391)):
  > "It is essential to keep the supply voltage above 4.8 V for reliable performance."
  > "To monitor the Raspberry Pi device's PSU voltage, you will need to use a multimeter to measure between the VCC and GND pins on the GPIO."
  > "If the voltage drops below 4.63 V (±5%), the Arm cores and the GPU are throttled back, and a message indicating the low voltage state is added to the kernel log."
  > "The Raspberry Pi 5 PMIC has built in ADCs that allow the supply voltage to be measured. To view the current supply voltage, run the following command: `vcgencmd pmic_read_adc EXT5V_V`"
- **`vcgencmd get_throttled`** ([os.html](https://www.raspberrypi.com/documentation/computers/os.html), [source L45-L85](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/os/graphics-utilities.adoc?plain=1#L45-L85)). The bits include:
  - `0x1` "Undervoltage detected"
  - `0x2` "Arm frequency capped"
  - `0x4` "Currently throttled"
  - `0x10000` "Undervoltage has occurred"
  - `0x20000` "Arm frequency capping has occurred"
  - `0x40000` "Throttling has occurred"
- **`vcgencmd pmic_read_adc`** ([source L162-L207](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/os/graphics-utilities.adoc?plain=1#L162-L207)):
  > "On Raspberry Pi 5, displays the readings of the ADCs built into the PMIC: the current drawn from, and the voltage of, each PMIC supply rail, plus the supply voltage `EXT5V_V`."
  > "These readings don't include USB current or anything else connected directly to the 5V supply, because that power bypasses the PMIC."

  The example output is `EXT5V_V volt(24)=5.06520000V`.
- **rpi-eeprom 2026-08-12** ([L367-L378](https://github.com/raspberrypi/rpi-eeprom/blob/21f50c3/firmware-2712/release-notes.md?plain=1#L367-L378)). The duplicated "under-voltage" is in the original:
  > "Clear UV / OV PMIC power-on reset event for non-USB power supplies. If the Pi is powered through the 40-pin header then it's possible for the under-voltage or under-voltage PMIC reset events to be set even if the PMIC didn't actually reset. Mask out these bits in the device-tree node to avoid suprious under-voltage warnings in the desktop."
- **Kernel** ([raspberrypi-hwmon.c L28-L56](https://github.com/raspberrypi/linux/blob/ffa063910ce5/drivers/hwmon/raspberrypi-hwmon.c#L28-L56)):
  - It polls the firmware's `GET_THROTTLED` every 2 s, on the bit-16 "has occurred" flag.
  - It logs `"Undervoltage detected!"` and `"Voltage normalised"`.
  - It exposes `in0_lcrit_alarm`, which the desktop turns into "Low voltage warning".
  - Each poll asks the firmware to clear the sticky bits.

### Raspberry Pi engineers

- jdb (above): the PMIC's under-voltage lockout is 4.1 V. Its "power-on reset threshold" is ~3.5 V. A supply that takes too long to cross 3.5 V to 4.1 V trips the lockout and leaves the board in STANDBY. In the case he diagnosed, 25 ms from 0 V to above 4.1 V was too slow.
- timg236 (above): a "critical undervoltage" at any time puts the PMIC in STANDBY, which needs the power button.

### Community (not official)

- **hikinghack** ([t=392183](https://forums.raspberrypi.com/viewtopic.php?t=392183), Sep 2025) fed a Pi 5 through both 5 V pins from a custom HAT built around an XL4015 buck rated "5v 5a".
  - Result: "near constant "low voltage warnings" and random brown-out shut-downs", despite a measured "steadily around 5.25" V and both `usb_max_current_enable=1` and `PSU_MAX_CURRENT=5000`.
  - rpdom suggested `vcgencmd pmic_read_adc | grep EXT5V_V`. hikinghack had "never seen it drop below 5.0 v".
  - This shows the warnings do fire on header power, and that polled readings miss fast dips.
- ANANDREDDY (above): EXT5V_V read 5.285 V with only a PoE+ HAT powering the Pi, so the reading follows the header supply.

### Not found

- Where EXT5V_V is sensed: before or after the USB-C over-voltage FET.
- A Pi 5-specific under-voltage threshold. The documentation's 4.63 V covers "all models … since the B+" with no Pi 5 exception.
- Any statement that detection behaves differently on header power.

### Inference

The header 5 V and the PMIC input share the 5 V rail after the FET, per jdb and dp11. So on header power:

- `EXT5V_V` reads the header supply minus PCB drop.
- `get_throttled`, the kernel's `Undervoltage detected!` message and the desktop warning work as on USB-C.

Since the 2026-08-12 bootloader, the PMIC's under-voltage and over-voltage reset bits are masked on header power. A real brownout reset will therefore not show "Reset due to low power event", so use the kernel log and EXT5V_V logging instead.

---

## 5. HAT+ specification rules for HATs that power the Pi

### Official (RP-008281-DS-2)

- **§4:**
  > "If a HAT+ supplies power to the Raspberry Pi via the 5V GPIO pins, it is called a Power HAT+."
  > "A Power HAT+ must only source current and tolerate accidental use while connected to USB-C power. Standard AC/DC power supplies, such as the Raspberry Pi 15W and 27W power supplies, also do not sink current."
- **§6, HAT+ electrical specification:**
  > "If the board supplies power to the Raspberry Pi, the board is a Power HAT+. Power HAT+s must be able to supply at least 3A at 5.1V, but we strongly recommend that Power HAT+s should support 5A at 5.1V."
  > "Note: 13W PoE HAT+s are an allowed exception to these minimum power requirements."
  > "If the HAT+ board is powered from the 40-way GPIO header, it must be electrically compatible with the STANDBY power state, where the 5V power rail is powered, but the 3.3V rail is unpowered."
- **§2.2:**
  > "Historically, Raspberry Pi devices shut down via sudo halt transition to the WARM_STANDBY state with both the 5V and 3.3V rails still powered. Raspberry Pi 4 and later support a new STANDBY state that only powers the 5V rails."
- **Classes, modes and the automatic `usb_max_current_enable=1`:** see 3c.
- **No explicit ideal-diode requirement.** The requirement is behavioural: "must only source current". Nothing in the specification is Pi 5-only, but the USB-C rule and the MODE1 → `usb_max_current_enable` behaviour are Pi 5 features.

### Legacy rules (deprecated raspberrypi/hats, for older boards)

From the [design guide L75-L86](https://github.com/raspberrypi/hats/blob/348dbf8/designguide.md?plain=1#L75-L86):

- "It is possible to power the Pi by supplying 5V through the GPIO header pins 2,4 and GND. The acceptable input voltage range is 5V ±5%."
- "Make sure that the supply that does the back-powering can supply 5V at 2.5A."
- An ideal "safety" diode is recommended.

The README, requirement 6, says the HAT "must be able to supply a minimum of 1.3A continuously to the Pi (but ability to supply 2A continuously recommended)". The old EEPROM `back_power` field was "currently unsupported" by firmware ([design guide L16](https://github.com/raspberrypi/hats/blob/348dbf8/designguide.md?plain=1#L16)).

### From the engineers

Phil Elwell said the specification has "a hole" for non-stackable power HATs and that the GPIO 2–27 restriction would be relaxed (3c). The current PDF has not caught up.

---

## 6. Sudden power loss: the Pi 5 and its SD card

### Official guidance on corruption

From white paper RP-003610-WP, "Making a more resilient file system":

- **What corruption is:** "Corruption can occur when a writing process is interrupted before it completes, in a way that prevents the write from being completed, for example if power is lost."
- **Write caching:** "However, if power is lost between data being stored in the cache and it being written out, that data is lost."
- **Shutdown:** "When shutting down a computer system, including a Raspberry Pi, best practice is to use the shutdown option. This will ensure that all cached data is written out, and that the hardware has had time to actually write the data to the storage medium."
- **UPS:** "If power is lost, the UPS switches to battery power and notifies the computer system that power loss is imminent, allowing shutdown to proceed gracefully before the backup power supply runs out."
- **Journaling:** "Journaling protects the structural consistency of the file system: the integrity of its metadata, directory entries, and free-space accounting. It does not guarantee the content of an individual file that was being written to at the time of the corruption event."
  - It recommends `data=ordered`, the default, and notes ext4's default `errors=remount-ro`.
  - "Do not disable write barriers."
  - `commit=` defaults to 5 s; its example fstab uses `commit=30`.
- **Overlay file system:** "Raspberry Pi provides an option in raspi-config to enable an overlayfs on top of the standard Raspberry Pi OS ext4 rootfs. This makes the ext4 rootfs read only as the lower file system, and creates a RAM-based (tmpfs) upper file system for any writes. This gives a very similar result to the read-only ext4 file system described above, with all user changes being lost on reboot."
  - It prefers a native read-only image (SquashFS or EROFS) under an overlay, plus a small separate read-write partition for data that must persist.
  - It cautions that corruption after an unclean shutdown "is more commonly reported with F2FS".
- **The boot partition:** "FAT has no journal: if a corruption event interrupts a write to /boot, there is no recovery mechanism … a corrupted /boot partition can prevent the device from booting at all."
  - It recommends mounting `/boot` read-only except during updates.
- **Applications:** write to a temporary file, `fsync()` it, then `rename()` it over the target, because "rename() is atomic".
- **Conclusions** include: use a sensible journaling configuration, reduce writes, use a read-only rootfs, protect `/boot`, use off-device storage, protect application files with temp-file + `fsync()` + rename, and "Use a UPS."

From the documentation:

- **"Power supply warnings"**, quoting the white paper's summary ([source L210](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L210)): "Raspberry Pi devices are frequently used as data storage and monitoring devices, often in places where sudden power-downs can occur. As with any computing device, power dropouts can cause storage corruption."
- **"Enable or disable overlay file system"** ([live](https://www.raspberrypi.com/documentation/computers/configuration.html#overlay-filesystem), [source L82-L109](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/performance.adoc?plain=1#L82-L109)):
  - "any changes will be lost when your Raspberry Pi reboots or powers off".
  - There are two settings: "Set the root file system to read-only" and "Write-protect the boot partition".
  - In raspi-config: `4 Performance Options > P2 Overlay File System`.
  - Under the hood, raspi-config installs the `overlayroot` package and adds `overlayroot=tmpfs` to `cmdline.txt` ([raspi-config L3427-L3450](https://github.com/RPi-Distro/raspi-config/blob/22cea75/raspi-config#L3427-L3450)).

From the CM5 datasheet (this is the CM5, not the Pi 5):

- "To ensure file system consistency, shut down the operating system before removing power. If controlled shutdown isn't possible, consider using file systems like btrfs, f2fs, or overlayfs, which can be enabled through raspi-config."
- "The 5 V rail should rise monotonically to at least 4.75 V and remain above this level during operation."
- Its 5 V input is "4.75 V to 5.25 V", and its absolute maximum VIN is 6.0 V.

### Official: Pi 5 behaviour when power goes and comes back

- **"Power button"** ([source L1-L21](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-button.adoc?plain=1#L1-L21)):
  > "When you plug your Raspberry Pi into power for the first time, it will automatically turn on and boot into the operating system without having to push the button."
  > "To force a hard shutdown, press and hold the power button."
- **`WAIT_FOR_POWER_BUTTON`** ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#WAIT_FOR_POWER_BUTTON), [source L71-L78](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/eeprom-bootloader.adoc?plain=1#L71-L78)):
  > "If this property and `POWER_OFF_ON_HALT` are both set to `1` then the bootloader will immediately power-off and wait for the power to be pressed on the first boot after the power supply has been removed. This means that instead of booting immediately after power-loss the system will wait for the power button to be pressed. Default: `0`"

  So by default the board boots by itself when power returns.
- **`POWER_OFF_ON_HALT`** ([source L60-L69](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/eeprom-bootloader.adoc?plain=1#L60-L69)):
  > "On Raspberry Pi 5 and later … this places the PMIC in `STANDBY` mode where all outputs are switched off."

  The generic text warns this "might cause problems with some HATs because 5V will still be on." The default on a Pi 5 is 0, and off-power drops "to around 0.01 W" from "around 1 W to 1.4 W".
- **Power LED** ([source L104](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/led_blink_warnings.adoc?plain=1#L104)):
  > "After the operating system has been shut down, the LED changes to red to indicate the low-power standby state."

  The flash codes 4 long + 6 short mean "Power failure type A" and 4 + 7 mean "Power failure type B" ([source L229-L235](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/configuration/led_blink_warnings.adoc?plain=1#L229-L235)). Their meaning is not explained.
- **RTC** ([live](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#real-time-clock-rtc), [source](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/rtc.adoc?plain=1#L43-L50)):
  > "The RTC is still usable even when there's no backup battery attached to the J5 connector."
  > "This is suitable for powering the RTC when the main power supply for the board is disconnected. Since the current draw when powered down measures in single-digit µA, the retention time measures in months."

  The official cell is a rechargeable lithium-manganese one. "Charging of the battery is disabled by default" (`dtparam=rtc_bbat_vchg=…` enables it).
- **Gordon Hollingworth** (blog comments, "Raspberry Pi Staff"):
  - 28 Sep 2023: "Yes, don't worry we wouldn't require a button to turn on, it's my biggest bugbear with some of my server things at home, it's always a problem when I have a powercut!"
  - 30 Sep 2023: "At power up it always just powers up the same as every previous Raspberry Pi."

### Raspberry Pi engineers

- jdb and timg236 (sections 1 and 4): a supply that rises too slowly, or any "critical undervoltage", leaves the PMIC in STANDBY until the button is pressed.
- In a community comment on the launch blog (Stefan Sicklinger, 1 Jan 2024), a header-powered Pi 5 showed a red LED and needed the button. That is consistent with the slow-rise explanation.

### Not found

- A Pi 5 hold-up time after input loss.
- Any power-fail interrupt or GPIO warning to the OS.
- Any statement on how long the PMIC keeps the rails up as the input falls.
- Any Pi 5 statement on SD-card behaviour during brownout, beyond the generic corruption warnings.

### Inference

- Expect the Pi to stop within milliseconds of the 5 V collapsing.
- A clean shutdown on 24 V loss needs hold-up energy on the HAT, from supercapacitors or a battery, plus a "power lost" signal to a GPIO that triggers `shutdown`. Otherwise use a UPS.
- Without that, rely on a read-only root and `/boot`, a small journaled data partition, and `fsync()` plus `rename()`.
- Without the RTC battery, the clock is lost when power is cut, so NTP or a battery is needed.

---

## 7. Current through the Pi 5's 5 V header pins

### Official

- **No rating found** for the Pi 5's 5 V header pins or connector.
- **The GPIO documentation's pin table** lists the 5 V pins' "Primary purpose" as "Provide power to compatible, low-current peripherals" ([source L46-L62](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/gpio-on-raspberry-pi.adoc?plain=1#L46-L62)). Elsewhere: "There are two 5 V pins and two 3.3 V pins in the 40-pin GPIO header … These pins can't be reconfigured."
- **The power table's "GPIO pins (combined) 50 mA maximum" and "Up to 16 mA"** per pin ([source L140-L144](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L140-L144)) are for the 3.3 V GPIO signal pins, not the 5 V pins. This is my reading.
- **What Raspberry Pi's own designs assume through these pins:**
  - Power HAT+: at least 3 A, with 5 A at 5.1 V "strongly" recommended (HAT+ specification §6).
  - MODE1 means "∼5A".
  - Raspberry Pi PoE+ HAT, for Pi 3B+/4: "Output power: 5 V DC/4 A".
  - The legacy guide: 2.5 A.
- **The Pi 5's own budget:** a 5 A supply is recommended, giving 1.6 A to USB, and the "typical bare-board active current consumption" is 800 mA ([source L79-L82](https://github.com/raspberrypi/documentation/blob/691dd27/documentation/asciidoc/computers/raspberry-pi/power-supplies.adoc?plain=1#L79-L82)).

### Community (not official)

- Gavinmc42 ([p=2140701](https://forums.raspberrypi.com/viewtopic.php?p=2140701#p2140701), t=357129): "Those headers are not really rated for 5Amps per pin" and "Use both 5V pins and as many Gnd pins as you can."
- thagrol ([p=2348271](https://forums.raspberrypi.com/viewtopic.php?p=2348271#p2348271)): "I've powered Pi5 over the GPIO header in that situation. I did use both 5V pins and two ground pins."

### Inference

- Feed both 5 V pins (2 and 4) and return through several GND pins (6, 9, 14, 20, 25, 30, 34 and 39). At 5 A that is about 2.5 A per 5 V pin, if it shares evenly.
- The real limit is the header and connector parts and the HAT's copper. Check the datasheet of the stacking header you use.

---

## Practical checklist for a 24 V-to-5 V header supply (my inferences from the above)

1. **Voltage.**
   - Regulate to about 5.1 V at the header pins under load.
   - Stay above 4.8 V at the pins on load steps. Below 4.63 V the Pi throttles and warns, and below 4.1 V the PMIC drops to STANDBY.
   - Put bulk capacitance near the header.
2. **Start-up.**
   - The output must rise fast and monotonically through 3.5 V to 4.1 V. 25 ms from 0 V to 4.1 V was too slow in jdb's case.
   - Check the converter's soft-start time and its behaviour when 24 V ramps slowly. Otherwise the Pi can sit in STANDBY with a red LED until someone presses the button.
3. **No sinking and no back-feed.**
   - The HAT must only source current and must survive a USB-C supply being plugged in.
   - Put an ideal-diode or ORing controller on the 5 V output, or forbid USB-C while the HAT powers the Pi.
4. **Protection the Pi 5 won't give the HAT's output.** Add an over-voltage clamp or crowbar on 5 V, a fuse or current limit, and reverse-polarity protection on the 24 V input.
5. **Firmware.**
   - Update the bootloader (`sudo rpi-eeprom-update`) to 2026-10-21 or later. That fixes the `usb_max_current_enable` regression and includes the 2026-08-12 header-power reset-flag fix.
   - If the converter really gives 5 A at 5.1 V, run `sudo rpi-eeprom-config --edit` and add `PSU_MAX_CURRENT=5000`.
   - If it gives less, use `PSU_MAX_CURRENT=3000`, or leave it unset, and accept the 600 mA USB limit and the desktop notice.
   - Verify with `vcgencmd bootloader_config` and the `/proc/device-tree/chosen/power/*current*` readout.
   - A product HAT can instead carry a HAT+ EEPROM at 0x53, or `current_supply 5000`.
6. **Monitoring.**
   - Use `vcgencmd get_throttled`, `vcgencmd pmic_read_adc EXT5V_V`, and the kernel log (`journalctl -k | grep -i voltage`).
   - Since 2026-08-12, `power_reset` won't flag brownouts on header power.
7. **Wiring.** Use both 5 V pins and several GND pins, kept short and thick.
8. **Storage.**
   - Use raspi-config's overlay file system and a write-protected boot partition, or a read-only image, with a small journaled data partition.
   - In applications, use `fsync()` plus `rename()`.
   - If shutdowns must be clean, add a UPS or hold-up energy and a power-fail GPIO.
   - The Pi reboots by itself when power returns unless `WAIT_FOR_POWER_BUTTON=1` and `POWER_OFF_ON_HALT=1` are set.
9. **Handling.** Never connect or disconnect the HAT with power applied.

## What I could not find

- A Raspberry Pi 5 schematic, or any official description of the Pi 5's input protection: fuse, polyfuse, TVS, reverse polarity, ideal diode, or the over-voltage FET's threshold.
- An official statement on whether VBUS is back-fed when header-powered, or whether a reverse-current block exists.
- An official statement on whether `PSU_MAX_CURRENT` placed in config.txt is read. It is only ever documented as a bootloader EEPROM setting.
- An official definition of the EXT5V_V sense point, or of how under-voltage detection behaves on header power.
- An official current rating for the Pi 5's 5 V header pins.
- An official Pi 5 hold-up time, power-fail signal, or description of PMIC behaviour as the input decays, beyond the under-voltage lockout and STANDBY.
- Any update to the HAT+ specification for the 2025 firmware changes: the `current_supply` atom and the relaxed GPIO rule for power HATs.

## Source caveats

- **Inconsistencies in the documentation:**
  - The "Power supplies and Raspberry Pi OS" section lists `reset_event` and `uspd_power_data_objects`. The `/chosen/power` reference and pplug-power use `power_reset` and `usbpd_power_data_objects`.
  - The PSU_MAX_CURRENT text has the typo "instructions".
- **HAT+ specification:** Table 5 marks atom 0x0006 as reserved, while eeptools uses it for `current_supply`.
- **Resilient file system white paper:** the colophon says "Release 2" and the release history lists release 3 (7 Aug 2026). The PDF served is `RP-003610-WP-3`.
- **Forum access:** the forum blocks scripted access. Engineer posts were read from Wayback Machine copies or the live forum.
  - jdb's p=2194201 and p=2194234, and timg236's p=2193965, were read live in pieces of about 125 characters each and joined. Authorship was confirmed for each.
  - One other post in that thread was dropped because its author couldn't be confirmed.
- **Community claims** are included only where labelled. The Argon40 and Lyrion reports, and aBUGSworstnightmare's post, are paraphrased.
