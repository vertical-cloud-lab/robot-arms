# Common hardware and electronics BOM (#94)

A stock list for a prototyping station beside the PiPER cell, built from the hardware the lab's
projects already use. The idea in [#94](https://github.com/vertical-cloud-lab/robot-arms/issues/94)
is to keep hand tools, fasteners and common electronics within reach of the arm, and to reorder
what runs out. This folder covers the first step: what to stock.

- [`common_hardware_bom.csv`](common_hardware_bom.csv) is the BOM: 97 lines across fasteners,
  compute, motion, power, wiring, sensing, passives, printing, adhesives and tools. Each line has
  a spec, a quantity to keep on hand, a reorder point, an example part with a link where a
  project already chose one, its status in the lab, and the repos that mention it. GitHub
  renders it as a searchable table.
- [`survey/hardware_survey.py`](survey/hardware_survey.py) is how the "repos that mention it"
  column was made. [`survey/mentions_by_repo.csv`](survey/mentions_by_repo.csv) has the full
  counts and [`survey/examples.md`](survey/examples.md) shows matching lines, so you can check
  the patterns.

## How the survey worked

Nine vertical-cloud-lab repos were scanned on 2026-12-01: byu-vcl (`f1deaa4`), robot-arms,
powder-doser (`8fc099f`), tensegrity-optimization (`ece1bd8`), digital-wetlab (`11c943f`),
digital-alloy-lab (`ecac08e`), custom-induction-furnace (`7b43a1c`), caliber (`ea764da`) and
CubOS (`b4f18ec`). Forks (opentrons, BambuStudio) and repos with no hardware were skipped.

Two kinds of evidence were counted for 177 items, each a regular expression:

- **Committed files:** the text files on each default branch: docs, BOMs, build notes, firmware
  and print records. The boilerplate every repo shares (`CLAUDE.md`, `.github/`) and literature
  dumps (Edison and Kosmos answers, `.bib` files, paper templates) are left out, because they
  mention hardware the lab doesn't use. So are run logs and results data.
- **Issue and PR threads:** all 1,344 issues and PRs in those repos (robot-arms' arm issues
  moved here from byu-vcl, so none is counted twice) and their ~11,000 comments. Most of
  robot-arms' hardware (the relay, E-stop, camera mounts, USB-C adapters) exists only in
  threads and unmerged branches, not on `main`.

An item counts for a repo if a file or a thread there matches. The tally below is for specific
parts; generic words over-count and are only in the CSV (see [Caveats](#caveats)).

| Item | Repos (of 9) | Committed files in | Issue/PR threads |
|---|---:|---|---:|
| PLA filament | 7 | byu-vcl (29), powder-doser (6), tensegrity (9) | 127 |
| PETG filament | 7 | byu-vcl (28), powder-doser (6) | 88 |
| Raspberry Pi Camera Module 3 / HQ Camera | 7 | byu-vcl (6), robot-arms (3), CubOS (7) | 74 |
| Solder / flux | 7 | byu-vcl (22), powder-doser (3), alloy-lab (3), furnace (1) | 43 |
| Calipers | 7 | byu-vcl (6), CubOS (2) | 33 |
| Raspberry Pi 5 | 6 | byu-vcl (14), robot-arms (6), powder-doser (1) | 101 |
| TPU filament | 6 | byu-vcl (3), tensegrity (9) | 89 |
| Solenoids (push-pull) | 6 | byu-vcl (3), powder-doser (26), furnace (2) | 82 |
| Pi camera ribbon (CSI/FPC) cables | 6 | byu-vcl (2), alloy-lab (3) | 35 |
| microSD cards | 6 | byu-vcl (8), powder-doser (3) | 33 |
| Arduino (Uno/Nano/Mega) | 6 | byu-vcl (32), powder-doser (1), CubOS (15) | 30 |
| M4 screws/nuts | 6 | byu-vcl (3), powder-doser (3), tensegrity (1), wetlab (3), alloy-lab (3) | 25 |
| M5 screws/nuts | 6 | byu-vcl (5), powder-doser (2), tensegrity (1), wetlab (3), alloy-lab (3) | 22 |
| M3 screws/nuts | 5 | byu-vcl (20), powder-doser (7), wetlab (3), alloy-lab (3) | 62 |
| M2 screws/nuts | 5 | byu-vcl (6), powder-doser (5), wetlab (3), alloy-lab (6) | 41 |
| Stepper motors (any) | 5 | byu-vcl (22), powder-doser (21), CubOS (5) | 87 |
| USB-C cables / adapters | 5 | byu-vcl (5), robot-arms (1) | 27 |
| 5 V / USB-C power supply | 5 | byu-vcl (5), powder-doser (2) | 27 |
| Dupont jumper wires / headers | 5 | byu-vcl (11), robot-arms (1), powder-doser (2), tensegrity (1) | 19 |
| Raspberry Pi Pico / Pico W | 4 | byu-vcl (28), powder-doser (5) | 78 |
| Servos (any) | 4 | byu-vcl (7), robot-arms (3), powder-doser (11), alloy-lab (1) | 72 |
| Raspberry Pi Zero 2 W | 4 | byu-vcl (3), powder-doser (6) | 39 |
| NEMA 11 stepper | 4 | byu-vcl (5), powder-doser (9) | 36 |
| Load cells / HX711 | 4 | byu-vcl (2), powder-doser (10) | 34 |
| Heat-set threaded inserts | 4 | byu-vcl (12), powder-doser (2) | 24 |
| 12 V power supply | 4 | byu-vcl (8), powder-doser (3) | 18 |
| Multimeter | 4 | byu-vcl (7), powder-doser (2) | 16 |
| GRBL/CNC motion controller | 4 | byu-vcl (15), powder-doser (2), CubOS (73) | 15 |
| MOSFETs / transistors | 4 | byu-vcl (26), powder-doser (1) | 12 |
| Relays / smart plugs / IoT Relay | 4 | robot-arms (2), powder-doser (1) | 11 |
| Limit switches / endstops | 4 | byu-vcl (16), powder-doser (1), CubOS (10) | 11 |
| CAN bus / USB-CAN adapter | 3 | robot-arms (8) | 30 |
| Pololu Tic stepper controller | 3 | byu-vcl (8), powder-doser (5) | 24 |
| TMC2209/2208 stepper drivers | 3 | byu-vcl (13) | 17 |
| DC barrel jacks (5.5 × 2.1 mm) | 3 | byu-vcl (3), powder-doser (5) | 16 |
| JST connectors (XH/PH/SH) | 3 | byu-vcl (8) | 13 |
| Buck converters / regulators | 3 | powder-doser (5) | 13 |
| DRV8825 stepper driver | 2 | byu-vcl (1), powder-doser (8) | 7 |

## What the lab's projects have in common

- **Metric socket-head screws into 3D-printed parts, with heat-set inserts.** M3 is the
  workhorse; M2/M2.5 hold boards and cameras, and M4–M6 hold gantry and frame parts. byu-vcl's
  [drill-and-bits note](https://github.com/vertical-cloud-lab/byu-vcl/blob/f1deaa4/docs/lab-drill-and-bits.md)
  says the same: "Most of the lab's hardware is M3–M6 socket-head screws."
- **A Raspberry Pi 5 with a Camera Module 3 (often the Wide)** is the lab's standard compute and
  vision unit: the arm Pi and both camera Pis here, the CubXL Pi and the stream cams in byu-vcl.
  It brings along the 27 W USB-C supply, an Active Cooler, a microSD card and the Pi 5's narrow
  camera cable.
- **Small motion runs on small steppers and hobby actuators:** NEMA 11/17 steppers on a Pololu
  Tic T500, DRV8825 or TMC2209; SG-92R and metal-gear servos; 5 V push-pull solenoids and
  vibration motors (powder-doser and byu-vcl's doser modules). Power is a 12 V brick stepped
  down to 5 V with a Pololu regulator where one supply feeds everything. byu-vcl's CubXL
  pipette runs on a TMC2209 breakout (Adafruit 6121); a Tic T500 was set up as its replacement
  when the first board failed ([setup note](https://github.com/vertical-cloud-lab/byu-vcl/blob/f1deaa4/cubos/docs/tic-t500-pipette-setup.md)),
  and it is powder-doser's default driver. The Tic sets its current limit in software, so a new
  board can't burn out a small motor before anyone has turned a trimmer.
- **Microcontrollers:** Arduino Uno on the CubXL tool heads (capper, stirrer, pipette), Pico W
  in the wireless color sensor, Pi Zero 2 W in the powder-doser design.
- **Printing is everywhere:** PLA by default, PETG for load and heat, TPU for compliant parts
  (the TPU pads on the PiPER's gripper sleeves, tension members in tensegrity-optimization).
- **The basic toolset is already ordered.** byu-vcl's
  [lab-supplies list](https://github.com/vertical-cloud-lab/byu-vcl/blob/f1deaa4/docs/lab-supplies.md)
  went in as ME orders 13641–13643 on 2026-11-04: soldering station, insert bundle, M2–M4 screw
  kit, multimeter, pliers, knives, drill and bits, driver bits, wrenches, tapes and hot glue. Its
  Order 5 (zip ties, heat shrink, optional heat gun) hasn't been placed. Those lines in the CSV
  are marked `ordered 2026-11-04` or `listed but not ordered`. The receipts don't yet say which
  products were on each order, so what arrived may differ from the picks.

The project BOMs most of the example parts come from:
[powder-doser's electronics BOM](https://github.com/vertical-cloud-lab/powder-doser/blob/8fc099f/hardware/vibration-motor-and-solenoid.md),
[byu-vcl's electromagnetic capper](https://github.com/vertical-cloud-lab/byu-vcl/blob/f1deaa4/modules/electromagnetic-capper/BOM.md),
[byu-vcl's vial stirrer](https://github.com/vertical-cloud-lab/byu-vcl/blob/f1deaa4/hardware/vial-stirrer-cubxl/BUILD.md),
and, in robot-arms, the arm's [IoT Relay power control (#60)](https://github.com/vertical-cloud-lab/robot-arms/pull/60),
[E-stop (#18)](https://github.com/vertical-cloud-lab/robot-arms/issues/18) and
[USB-C adapters and fiducial mat (#66)](https://github.com/vertical-cloud-lab/robot-arms/issues/66).

## What's missing: lines marked `gap`

Things the projects mention that aren't in any lab order or project BOM in these repos. The lab
may own some already, so check the shelf before ordering. Several are what a person reaches for
first when prototyping:

- **Measuring and hand tools:** digital calipers, metric ball-end hex L-keys (1.5–10 mm),
  a precision screwdriver set, flush cutters, wire strippers, a Dupont/JST crimper, tweezers,
  a deburring tool, M2–M5 taps, a label maker and safety glasses.
- **Electronics bench:** an adjustable bench supply with a current limit, breadboards, screw
  terminals, NEMA 17 steppers, limit switches, a load cell with an HX711, a thermocouple
  amplifier.
- **Small hardware and adhesives:** set screws, 1/4-20 camera screws, dowel pins, springs,
  608ZZ/625ZZ bearings, double-sided mounting tape, Kapton tape, CA glue, epoxy, blue
  threadlocker and PTFE grease.
- **Printer spares:** 0.2 and 0.4 mm nozzles and a textured PEI plate. Every nozzle a print here
  uses must be 0.2 or 0.4 mm, so a spare of each keeps a worn nozzle from blocking prints.
- **Filament:** a working stock of PLA, PETG and TPU.

Lines marked `(generic)` have no chosen part yet. The brand names in parentheses are examples,
not researched picks, and they have no price. Price them before ordering.

## Keeping it within reach of the arm

The PiPER sets the limits ([spec table, #2](https://github.com/vertical-cloud-lab/robot-arms/issues/2#issuecomment-6089391777)):
626 mm reach to the flange (about 0.77 m to the fingertips), 1.5 kg payload, a 0–70 mm gripper
stroke and 40 N rated grip. That suggests:

- **Containers, not loose parts.** The gripper can carry a lidded compartment box or a kitted
  tray to a person or a fixture. It can't reliably pick one M3 screw out of a mixed compartment;
  that takes a screw presenter or a magnetic tray. Keep every container one size, with a grip
  feature under 70 mm wide, under 1.5 kg loaded, on a fixed shelf inside the reach, and tag
  each one with an AprilTag the wrist camera can read. That last part is why fiducial targets
  and a label maker are in the BOM.
- **Light tools in fixed holsters.** Screwdrivers, hex keys, cutters and calipers each get a
  printed handle or holster the gripper grasps one repeatable way. The cordless drill (well
  over a kilogram with its battery, and too wide for the gripper) stays with people.
- **Fixed stations for hot or powered tools.** The soldering iron stays in its stand and the arm
  brings the part to it (heat-set inserts from a printed tray, for example). Mains-powered tools
  are switched by a Pi through an IoT Relay, as the PiPER is.

None of this is designed yet; these are constraints for whoever lays out the station.

## Toward automatic purchasing

Lab purchases go through BYU ME orders that a person submits (the lab-supplies list keeps their
fields), so the realistic version is a reorder draft, not a purchase:

1. Keep a count per BOM line, by hand at first, later from the wrist camera reading tagged bins.
2. When a count reaches `reorder_at`, draft the ME order lines (merchant, item, link, unit cost,
   quantity) from the CSV's `example_part`, `link` and `approx_usd` columns, grouped by vendor
   as the lab-supplies list does.
3. Open a PR or issue with the draft for a person to check and submit.

Nothing in this folder does that yet. The `stock_qty` and `reorder_at` columns are there so it
can.

## Caveats

- **The counts are mentions, not confirmed use.** A thread that weighed a part and rejected it
  still counts, and Claude's long research comments name many parts. The example parts and
  links come from project BOMs and orders, which are firmer evidence.
- **Generic words over-count.** "Clamp", "nozzle", "magnet", "e-stop", "safety" and "tape" match
  software and prose as well as hardware (for example, `clamp` matches firmware that clamps a
  volume). They are in `mentions_by_repo.csv` but not in the tally above. Specific part numbers
  and sizes (M3, NEMA 11, DRV8825, Pi 5) are reliable; `survey/examples.md` shows matching
  lines for every item.
- **Only default branches were scanned.** Work on unmerged branches shows up only through its
  PR thread.
- **Prices are as recorded in the source docs** (mostly November 2026) and weren't re-checked.
- **Out of scope:** custom-induction-furnace's RF, vacuum and pyrometry parts and the rePowder
  atomizer's gas fittings in byu-vcl and digital-alloy-lab are specialized, not prototyping
  stock. caliber and CubOS are mostly software. digital-wetlab's wet-lab consumables (its
  `SHOPPING_LIST.md`) aren't covered either.

## Re-running the survey

```bash
mkdir -p /tmp/survey/_gh && cd /tmp/survey
ln -s "$OLDPWD" robot-arms   # run this from the robot-arms checkout's root
for r in byu-vcl powder-doser tensegrity-optimization digital-wetlab digital-alloy-lab \
         custom-induction-furnace caliber CubOS; do
  git clone -q --depth 1 --filter=blob:limit=400k --no-checkout \
    "https://github.com/vertical-cloud-lab/$r.git" "$r"
  git -C "$r" sparse-checkout set --no-cone '*.md' '*.csv' '*.tsv' '*.txt' '*.py' '*.yaml' \
    '*.yml' '*.tex' '*.bib' '*.ino' '*.cpp' '*.h' '*.c' '*.scad' '*.toml' '*.cfg' '*.ini' \
    '*.json' '*.rst' '*.sh' '*.html' '*.service' '*.rules'
  git -C "$r" checkout -q
done
for r in byu-vcl robot-arms powder-doser tensegrity-optimization digital-wetlab \
         digital-alloy-lab custom-induction-furnace caliber CubOS; do
  gh api --paginate "repos/vertical-cloud-lab/$r/issues?state=all&per_page=100" \
    --jq '.[] | {number, title, body, url: .html_url, is_pr: (.pull_request != null)}' \
    > "_gh/rest-issues-$r.jsonl"
  gh api --paginate "repos/vertical-cloud-lab/$r/issues/comments?per_page=100" \
    --jq '.[] | {issue_url, body, url: .html_url, user: .user.login}' \
    > "_gh/rest-comments-$r.jsonl"
done
cd robot-arms/bom/survey
python hardware_survey.py --root /tmp/survey --out .              # about 3 minutes
python hardware_survey.py --fill-bom ../common_hardware_bom.csv   # refresh the BOM's repo columns
```

To add a part, add a line to `ITEMS` in `hardware_survey.py`, re-run both commands, and give its
BOM line the item's `id` in `survey_id`.
