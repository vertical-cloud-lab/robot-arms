"""Count which hardware and electronics show up across the lab's repos (#94).

Scans two kinds of evidence for each repo in vertical-cloud-lab:

* files: the text files on the default branch (docs, code, BOMs, print records),
  minus the boilerplate every repo shares (CLAUDE.md, .github/, .claude/) and
  literature dumps (Edison/Kosmos answers, .bib, papers' templates), which talk
  about hardware without the lab using it;
* threads: issue and PR bodies plus all their comments.

Each item in ITEMS is a regular expression. An item is "in" a repo if any kept
file or any thread matches it. The output ranks items by how many repos they
are in, which is what the BOM in ../README.md is built from.

Usage (the inputs are made by the commands in ../README.md, "Re-running the survey"):

    python hardware_survey.py --root /tmp/survey --out .

Writes mentions_by_repo.csv (one row per item, file and thread counts per repo)
and examples.md (a few matching lines per item, to check the regexes by eye).

    python hardware_survey.py --fill-bom ../common_hardware_bom.csv

fills the BOM's n_repos and repos_using columns from mentions_by_repo.csv
(matching on survey_id) without re-scanning.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

REPOS = [
    "byu-vcl",
    "robot-arms",
    "powder-doser",
    "tensegrity-optimization",
    "digital-wetlab",
    "digital-alloy-lab",
    "custom-induction-furnace",
    "caliber",
    "CubOS",
]

TEXT_SUFFIXES = {
    ".md", ".csv", ".tsv", ".txt", ".py", ".yaml", ".yml", ".tex", ".ino", ".cpp",
    ".h", ".c", ".scad", ".toml", ".cfg", ".ini", ".json", ".rst", ".sh", ".html",
    ".service", ".rules",
}

# Path fragments that are shared boilerplate or literature, not lab hardware.
EXCLUDE = re.compile(
    r"(^|/)(\.git|\.github|\.claude|\.vscode|node_modules|literature|literature-search|"
    r"sterling-cv|kosmos-context|edison-trajectories|edison_artifacts|edison-feedback|"
    r"edison-section-drafts|reviews|wrtg-316|template)(/|$)"
    r"|(^|/)(CLAUDE|AGENTS|THIRD_PARTY_ASSETS)\.md$|\.bib$|package-lock\.json$"
    r"|(^|/)docs/edison(/|$)"
    r"|(^|/)(results|data_log|optical|SEM)(/|$)"  # run data, not hardware docs
    r"|^bom/",  # this survey's own output, when robot-arms is scanned
)
# Pi hostnames and tailnet addresses never go into examples.md (see CLAUDE.md).
HOSTLIKE = re.compile(r"rpi-5-[a-z0-9]{4}|[\w.-]+\.ts\.net|\b100\.\d+\.\d+\.\d+\b")
MAX_BYTES = 300_000  # bigger files are data dumps (run logs, results JSON)

I = re.IGNORECASE

# (id, category, label, pattern, flags). Patterns are deliberately specific:
# e.g. M3 must be upper-case and not part of "kg/m3", "PLA" must be upper-case
# so Python's abs() doesn't count as ABS.
ITEMS: list[tuple[str, str, str, str, int]] = [
    # ---- fasteners -------------------------------------------------------
    ("m2", "Fasteners", "M2 screws/nuts", r"(?<![/\w.])M2(?:\s*[x×]\s*\d+(?:\.\d+)?)?(?![\w.])(?!\s*(?:Max|Pro|Ultra|chip|Mac))", 0),
    ("m2_5", "Fasteners", "M2.5 screws/standoffs", r"(?<![/\w.])M2\.5(?![\d])", 0),
    ("m3", "Fasteners", "M3 screws/nuts", r"(?<![/\w.])M3(?:\s*[x×]\s*\d+(?:\.\d+)?)?(?![\w.])(?!\s*(?:Max|Pro|Ultra|chip|Mac))", 0),
    ("m4", "Fasteners", "M4 screws/nuts", r"(?<![/\w.])M4(?:\s*[x×]\s*\d+(?:\.\d+)?)?(?![\w.])(?!\s*(?:Max|Pro|Ultra|chip|Mac))", 0),
    ("m5", "Fasteners", "M5 screws/nuts", r"(?<![/\w.])M5(?:\s*[x×]\s*\d+(?:\.\d+)?)?(?![\w.])(?!\s*(?:Max|Pro|Ultra|chip|Mac|Stack))", 0),
    ("m6", "Fasteners", "M6 screws/nuts", r"(?<![/\w.])M6(?:\s*[x×]\s*\d+(?:\.\d+)?)?(?![\w.])", 0),
    ("quarter20", "Fasteners", "1/4-20 (camera/tripod) screws", r"1/4\s*\"?\s*-\s*20|1/4-20", 0),
    ("imperial_small", "Fasteners", "#4-40 / #6-32 / #8-32 / #10-32 screws", r"(?<![\d/.-])#?(?:4-40|6-32|8-32|10-32|10-24)(?![\d])", 0),
    ("heatset", "Fasteners", "Heat-set threaded inserts", r"heat[- ]?set|threaded inserts?|brass inserts?|ruthex", I),
    ("shcs", "Fasteners", "Socket-head cap screws", r"socket[- ]head|\bSHCS\b|cap screws?", I),
    ("bhcs", "Fasteners", "Button-head screws", r"button[- ]head|\bBHCS\b", I),
    ("fhcs", "Fasteners", "Flat/countersunk screws", r"countersunk|flat[- ]head|\bFHCS\b", I),
    ("setscrew", "Fasteners", "Set/grub screws", r"set ?screws?|grub screws?", I),
    ("nut", "Fasteners", "Hex/lock nuts", r"\bhex nuts?|nyloc|lock ?nuts?|nylon[- ]insert|\bnuts?\b(?! and bolts)", I),
    ("washer", "Fasteners", "Washers", r"\bwashers?\b", I),
    ("standoff", "Fasteners", "Standoffs/spacers", r"standoffs?\b|\bspacers?\b", I),
    ("selftap", "Fasteners", "Self-tapping/thread-forming screws", r"self[- ]tapping|thread[- ]forming|plastite|wood screws?", I),
    ("tnut", "Fasteners", "T-nuts / drop-in nuts", r"\bt-?nuts?\b|tee nuts?|drop-?in nuts?|hammer nuts?", I),
    ("dowel", "Fasteners", "Dowel pins", r"dowel pins?|dowels?\b", I),
    ("zipties", "Fasteners", "Zip ties", r"zip[- ]?ties?|cable ties?", I),
    ("velcro", "Fasteners", "Hook-and-loop (Velcro)", r"velcro|hook[- ]and[- ]loop", I),
    ("magnets", "Fasteners", "Neodymium magnets", r"neodymium|\bN5[02]\b|\bmagnets?\b", I),
    ("clamp", "Fasteners", "Clamps (pipe/C/spring)", r"\bclamps?\b", I),
    # ---- compute / controllers ------------------------------------------
    ("pi5", "Compute", "Raspberry Pi 5", r"(?:raspberry\s*pi|\brpi|\bpi)\s*-?\s*5\b", I),
    ("pi4", "Compute", "Raspberry Pi 4", r"(?:raspberry\s*pi|\brpi|\bpi)\s*-?\s*4\b(?!\s*(?:mm|v))", I),
    ("pizero", "Compute", "Raspberry Pi Zero 2 W", r"pi\s*zero", I),
    ("pico", "Compute", "Raspberry Pi Pico / Pico W", r"\bpico(?:\s*2)?(?:\s*w)?\b(?!scope)", I),
    ("arduino", "Compute", "Arduino (Uno/Nano/Mega)", r"\barduino\b", I),
    ("esp32", "Compute", "ESP32 boards", r"\besp32|esp-?32", I),
    ("esp8266", "Compute", "ESP8266", r"esp8266|esp-12", I),
    ("teensy", "Compute", "Teensy", r"\bteensy", I),
    ("jetson", "Compute", "NVIDIA Jetson", r"\bjetson", I),
    ("grbl", "Compute", "GRBL/CNC motion controller", r"\bgrbl|fluidnc|cnc shield", I),
    ("duet", "Compute", "Duet/BTT/Klipper printer-style boards", r"\bduet\s*\d|duet3d|bigtreetech|\bbtt\b|\bskr\b|octopus pro|klipper", I),
    ("microsd", "Compute", "microSD cards", r"micro\s*-?sd|\bsd cards?", I),
    ("ssd", "Compute", "NVMe/USB SSD", r"\bnvme|\bssd\b", I),
    ("cooler", "Compute", "Pi active cooler / heat sinks / fans", r"active cooler|heat ?sinks?|\bfans?\b", I),
    # ---- motion ----------------------------------------------------------
    ("nema17", "Motion", "NEMA 17 stepper", r"nema\s*-?\s*17|\b17hs\d", I),
    ("nema11", "Motion", "NEMA 11 stepper", r"nema\s*-?\s*11|\b11hs\d", I),
    ("nema23", "Motion", "NEMA 23 stepper", r"nema\s*-?\s*23|\b23hs\d", I),
    ("nema_other", "Motion", "NEMA 8/14 stepper", r"nema\s*-?\s*(?:8|14)\b", I),
    ("stepper", "Motion", "Stepper motors (any)", r"stepper", I),
    ("tmc", "Motion", "TMC2209/2208 stepper drivers", r"tmc\s*-?\s*2(?:209|208|130|226|2100)|tmc5160", I),
    ("a4988", "Motion", "A4988 stepper driver", r"a4988", I),
    ("drv8825", "Motion", "DRV8825 stepper driver", r"drv8825", I),
    ("tic", "Motion", "Pololu Tic stepper controller", r"\btic\s*t(?:500|825|834|249)|pololu tic", I),
    ("servo_hobby", "Motion", "Hobby servos (SG90/MG90S/MG996R/metal gear)", r"\bsg-?9[02]r?\b|\bmg-?9[06]s?\b|mg-?996r?|hd-?1810mg|micro[- ]?servo|metal[- ]gear servo", I),
    ("servo", "Motion", "Servos (any)", r"\bservos?\b", I),
    ("feetech", "Motion", "Feetech STS3215 bus servos (SO-101)", r"sts\s*-?3215|feetech", I),
    ("dynamixel", "Motion", "Dynamixel servos", r"dynamixel|xl330|xl430|xm430", I),
    ("dc_motor_driver", "Motion", "DC motor drivers (DRV8871/L298N/TB6612)", r"drv8871|l298n?\b|tb6612|bts7960|drv8833", I),
    ("dc_motor", "Motion", "DC gear motors (N20 etc.)", r"\bn20\b|gear ?motors?|dc motors?", I),
    ("vibration_motor", "Motion", "Vibration motors (ERM/LRA)", r"vibrat\w* motor|\berm\b|\blra\b|drv2605", I),
    ("solenoid", "Motion", "Solenoids (push-pull)", r"solenoid(?!\s*valve)", I),
    ("linear_actuator", "Motion", "Linear actuators (Actuonix)", r"actuonix|linear actuators?", I),
    ("gt2", "Motion", "GT2 belt / pulleys", r"\bgt2\b|timing belt|timing pulley", I),
    ("leadscrew", "Motion", "Lead screws (T8)", r"lead ?screws?|\bt8\b|trapezoidal", I),
    ("rail", "Motion", "Linear rails/guides (MGN)", r"\bmgn\s*\d+|linear rails?|linear guides?", I),
    ("linbearing", "Motion", "Linear bearings / smooth rod", r"lm\d+uu|linear bearings?|smooth rods?", I),
    ("bearing", "Motion", "Ball bearings (608/625/623)", r"\b(?:608|625|623|688|6\d{3})(?:zz|-?2rs)\b|ball bearings?|flanged bearings?|bearing (?:seat|bore|press)|\bbearings\b", I),
    ("coupler", "Motion", "Shaft couplers", r"shaft coupl\w*|flexible coupl\w*|\bcouplers?\b", I),
    ("spring", "Motion", "Springs", r"(?:compression|extension|torsion|coil|return|leaf|wave)[- ]springs?|\bsprings\b(?! (?:semester|term|break))", I),
    ("extrusion", "Motion", "Aluminum extrusion (2020/80-20)", r"\b20[2-4]0\b(?:\s*alumin\w*)?\s*extrusions?|alumin(?:um|ium) extrusions?|v-?slot|t-?slot(?:ted)? (?:extrusion|aluminum|frame|rail)|80/20 (?:extrusion|aluminum|t-slot|framing)|\b8020\b", I),
    ("limit_switch", "Motion", "Limit switches / endstops", r"limit switch|end-?stops?|micro ?switch", I),
    # ---- power -----------------------------------------------------------
    ("psu12", "Power", "12 V power supply", r"12\s*-?\s*v(?:dc)?\b[^.\n]{0,25}?(?:power supply|psu|supply|adapter|brick)", I),
    ("psu24", "Power", "24 V power supply", r"24\s*-?\s*v(?:dc)?\b[^.\n]{0,25}?(?:power supply|psu|supply|adapter|brick)", I),
    ("psu5", "Power", "5 V / USB-C power supply", r"\b5\s*-?\s*v(?:dc)?\b[^.\n]{0,25}?(?:power supply|psu|supply|adapter|wall)|27\s*w\b|usb-?c (?:power supply|psu|charger)", I),
    ("meanwell", "Power", "Mean Well supplies", r"mean\s*well", I),
    ("bench_psu", "Power", "Bench power supply", r"bench (?:power )?supply|bench psu|lab power supply|dc power supply", I),
    ("buck", "Power", "Buck converters / regulators", r"buck(?:[- ]boost)? (?:converter|regulator)|step-?down (?:regulator|converter)|lm2596|mp1584|xl4015|\bd24v\d+|\bd36v\d+|voltage regulator", I),
    ("pd_trigger", "Power", "USB-C PD trigger boards", r"pd trigger|pd decoy|zy12pdn|usb-?c pd\b|power delivery trigger", I),
    ("barrel", "Power", "DC barrel jacks (5.5 × 2.1 mm)", r"barrel[- ]?jack|5\.5\s*(?:mm)?\s*[x×]\s*2\.[15]|dc jack", I),
    ("battery", "Power", "Batteries (LiPo/18650)", r"\blipo\b|18650|li-?ion", I),
    ("relay", "Power", "Relays / smart plugs / IoT Relay", r"relay (?:module|board|hat|channel|coil|outlet)|iot relay|solid[- ]state relay|\bssr\b|\d[- ]channel relay|smart plugs?|\bkasa\b", I),
    ("mosfet", "Power", "MOSFETs / transistors", r"mosfets?|irlz44n|irf520|irl540|\btransistors?\b|2n2222|tip120", I),
    ("diode", "Power", "Flyback diodes", r"1n400[1-7]|1n5819|flyback diode|\bdiodes?\b", I),
    ("estop", "Power", "E-stop / power switches", r"e-?stop|emergency stop|rocker switch|toggle switch|power switch", I),
    ("fuse", "Power", "Fuses", r"fuse holders?|(?:blade|glass|cartridge|inline|resettable|ptc)\s+fuses?|polyfuse|\d+\s*a fuses?", I),
    ("extension_cord", "Power", "Extension cords / power strips", r"extension cords?|power strips?|surge protector", I),
    # ---- connectors & wiring --------------------------------------------
    ("dupont", "Wiring", "Dupont jumper wires / headers", r"dupont|jumper wires?|jumper cables?|pin headers?|header pins?|female[- ]female|male[- ]female", I),
    ("jst", "Wiring", "JST connectors (XH/PH/SH)", r"\bjst\b|jst[- ]?(?:xh|ph|sh|gh)", I),
    ("qwiic", "Wiring", "Qwiic / STEMMA QT cables", r"qwiic|stemma", I),
    ("screw_terminal", "Wiring", "Screw terminals / terminal blocks", r"screw terminals?|terminal blocks?|terminal strips?", I),
    ("wago", "Wiring", "Wago lever nuts", r"\bwago\b|lever nuts?", I),
    ("xt60", "Wiring", "XT60/XT30 connectors", r"\bxt[36]0\b", I),
    ("ferrule", "Wiring", "Ferrules / crimp terminals", r"ferrules?|crimp terminals?|spade connectors?|ring terminals?", I),
    ("heatshrink", "Wiring", "Heat-shrink tubing", r"heat[- ]?shrink", I),
    ("wire_awg", "Wiring", "Hook-up wire (AWG)", r"\b(?:1[0-9]|2[0-8])\s*awg\b|hook-?up wire|silicone wire|stranded wire", I),
    ("breadboard", "Wiring", "Breadboards", r"breadboards?", I),
    ("perfboard", "Wiring", "Perfboard / Perma-Proto", r"perf ?board|proto ?boards?|perma-?proto|stripboard", I),
    ("usbc_cable", "Wiring", "USB-C cables / adapters", r"usb[- ]?c (?:cables?|adapters?|extension|to)|usb-?c\b", I),
    ("microusb", "Wiring", "Micro-USB cables", r"micro[- ]?usb", I),
    ("usb_hub", "Wiring", "USB hubs", r"usb hubs?|powered hub", I),
    ("ethernet", "Wiring", "Ethernet cables / PoE", r"ethernet cables?|\bcat ?(?:5e|6a?)\b|\bpoe\b", I),
    ("hdmi", "Wiring", "HDMI / micro-HDMI", r"\bhdmi", I),
    ("can", "Wiring", "CAN bus / USB-CAN adapter", r"usb[- ]?(?:to[- ])?can\b|can adapter|canable|candlelight|can ?bus|\bcan0\b|socketcan|mcp2515|gs_usb", I),
    ("csi_cable", "Wiring", "Pi camera ribbon (CSI/FPC) cables", r"\bcsi\b|ribbon cables?|\bfpc\b|camera cables?", I),
    ("cable_chain", "Wiring", "Cable chains / sleeves / loom", r"cable chains?|drag chains?|cable sleev\w*|wire loom|spiral wrap|cable management", I),
    # ---- sensing & vision ------------------------------------------------
    ("webcam", "Sensing", "USB webcams (UVC)", r"webcams?|usb cam(?:era)?s?|\buvc\b|logitech|\bc9[23]0e?\b|\bc270\b|\bbrio\b", I),
    ("picam", "Sensing", "Raspberry Pi Camera Module 3 / HQ Camera", r"camera module\s*(?:3|v[23])|\bhq camera|high quality camera|picamera2?|rpicam|imx(?:708|477|219|296)", I),
    ("arducam", "Sensing", "Arducam / other CSI cameras", r"arducam", I),
    ("realsense", "Sensing", "Depth cameras (RealSense/OAK-D)", r"realsense|\bd4[13]5i?\b|oak-?d", I),
    ("endoscope", "Sensing", "Endoscope / borescope cameras", r"endoscope|borescope", I),
    ("loadcell", "Sensing", "Load cells / HX711", r"load ?cells?|hx711|nau7802|strain gauges?", I),
    ("balance", "Sensing", "Lab balances / scales", r"(?:analytical|precision|lab|digital|micro|top-?loading)\s*(?:balance|scale)s?|mettler|ohaus|sartorius|\bkern\b", I),
    ("thermo", "Sensing", "Thermocouples / thermistors / DS18B20", r"thermocouples?|max318\d\d|max6675|thermistors?|ds18b20|\bpt1000?\b|\bntc\b", I),
    ("env_sensor", "Sensing", "Temp/humidity/CO2 sensors (BME280/SHT/SCD)", r"bme[26]80|bmp280|sht[34]\d|dht(?:11|22)|aht[12]0|scd[34]\d|airgradient|pms5003", I),
    ("color_sensor", "Sensing", "Color/spectral sensors (AS7341/TCS34725)", r"as7341|as726[25]|as7265x|tcs34725|tcs3200|colou?r sensors?|spectral sensors?", I),
    ("imu", "Sensing", "IMUs (MPU-6050/BNO055)", r"mpu-?6050|mpu-?9250|bno0(?:55|85)|lsm6ds|icm-?20948|\bimu\b", I),
    ("tof", "Sensing", "ToF/distance sensors (VL53L0X)", r"vl53l[014]x?|vl6180|time[- ]of[- ]flight|ultrasonic sensor|hc-?sr04", I),
    ("current_sensor", "Sensing", "Current/power sensors (INA219)", r"ina2[1-6]\d|acs712|current sensors?", I),
    ("adc", "Sensing", "ADCs (ADS1115) / DAQ", r"ads1[01]15|mcp3008|labjack|\bdaq\b", I),
    ("ph", "Sensing", "pH probes", r"\bph (?:probe|meter|electrode|sensor)s?", I),
    ("apriltag", "Sensing", "Fiducials (AprilTag/ArUco/ChArUco)", r"apriltags?|aruco|charuco|fiducials?", I),
    ("potentiostat", "Sensing", "Potentiostats", r"potentiostats?|ezstat|palmsens", I),
    ("led", "Sensing", "LEDs / NeoPixels / light", r"\bLEDs?\b|NeoPixels?|WS2812|LED strips?|[Rr]ing light", 0),
    ("display", "Sensing", "Small displays (OLED/LCD)", r"\boled\b|ssd1306|\blcd\b|e-?ink|e-?paper", I),
    ("button", "Sensing", "Push buttons", r"push ?buttons?|tactile switch|momentary switch", I),
    # ---- fluidics / pneumatics -------------------------------------------
    ("pushfit", "Fluidics", "Push-to-connect fittings", r"push[- ]to[- ]connect|push[- ]fit|pneumatic fittings?|\bpy-?6\b|\bpc\d+-\d+\b", I),
    ("tubing", "Fluidics", "Tubing (PTFE/silicone/PE)", r"ptfe tub\w*|silicone tub\w*|\bpe tub\w*|polyurethane tub\w*|\btubing\b", I),
    ("luer", "Fluidics", "Luer fittings / syringes", r"\bluer|syringes?", I),
    ("pump", "Fluidics", "Pumps (peristaltic/diaphragm/vacuum)", r"peristaltic|diaphragm pumps?|air pumps?|vacuum pumps?|syringe pumps?", I),
    ("valve", "Fluidics", "Valves (solenoid/pinch/check)", r"solenoid valves?|pinch valves?|check valves?|ball valves?|needle valves?", I),
    ("oring", "Fluidics", "O-rings / gaskets", r"\bo-?rings?\b|\bgaskets?\b", I),
    ("barb", "Fluidics", "Hose barbs", r"hose barbs?|barbed fittings?|\bbarbs?\b", I),
    ("pipette_tips", "Fluidics", "Pipettes and tips", r"pipette tips?|\btips? rack|p(?:20|200|300|1000)\b|pipettes?", I),
    ("vials", "Fluidics", "Vials / well plates / labware", r"\bvials?\b|well ?plates?|96-well|scintillation|falcon tubes?|centrifuge tubes?", I),
    # ---- printing & materials --------------------------------------------
    ("pla", "Printing", "PLA filament", r"\bPLA\b", 0),
    ("petg", "Printing", "PETG filament", r"\bPETG\b", I),
    ("tpu", "Printing", "TPU filament", r"\bTPU\b", 0),
    ("abs_asa", "Printing", "ABS/ASA filament", r"\bABS\b|\bASA\b", 0),
    ("bambu", "Printing", "Bambu Lab printers (H2D/A1 mini/X1C/P1S)", r"\bh2d\b|a1[- ]?mini|\bx1c?\b|\bp1[sp]\b|bambu", I),
    ("nozzle", "Printing", "Nozzles (0.2/0.4/0.6 mm)", r"0\.[246]\s*mm nozzles?|\bnozzles?\b", I),
    ("plate", "Printing", "Build plates (PEI)", r"\bpei\b|build plates?|textured plate|cool plate|engineering plate", I),
    ("pvc", "Printing", "PVC pipe", r"\bpvc\b", I),
    ("acrylic", "Printing", "Acrylic / polycarbonate sheet", r"acrylic|polycarbonate|plexiglass?|lexan", I),
    ("aluminum_stock", "Printing", "Aluminum plate/bar stock", r"alumin(?:um|ium) (?:plate|sheet|bar|stock|angle|tube|channel)", I),
    # ---- adhesives & tape ------------------------------------------------
    ("ca_glue", "Adhesives", "Super glue (CA)", r"super ?glue|cyanoacrylate|\bca glue", I),
    ("epoxy", "Adhesives", "Epoxy", r"\bepoxy", I),
    ("hot_glue", "Adhesives", "Hot glue", r"hot[- ]?glue|glue gun", I),
    ("tape_ds", "Adhesives", "Double-sided / VHB tape", r"double[- ]sided|\bvhb\b|mounting tape", I),
    ("tape_kapton", "Adhesives", "Kapton tape", r"kapton|polyimide tape", I),
    ("tape_other", "Adhesives", "Masking/painter's/duct/electrical tape", r"masking tape|painter'?s tape|duct tape|electrical tape|gaffer|\btape\b", I),
    ("threadlocker", "Adhesives", "Threadlocker (Loctite)", r"loctite|threadlock\w*|thread ?lock", I),
    ("lube", "Adhesives", "Grease / lubricant", r"\bgrease\b|lubric\w*|super ?lube|wd-?40", I),
    # ---- tools -----------------------------------------------------------
    ("solder_iron", "Tools", "Soldering iron / station", r"soldering (?:iron|station)|\bhakko\b|pinecil|\bts10[01]\b", I),
    ("solder", "Tools", "Solder / flux", r"\bsolder(?:ed|ing)?\b|\bflux\b", I),
    ("multimeter", "Tools", "Multimeter", r"multimeters?|\bdmm\b", I),
    ("scope", "Tools", "Oscilloscope / logic analyzer", r"oscilloscopes?|logic analy[sz]ers?", I),
    ("calipers", "Tools", "Calipers", r"calipers?", I),
    ("hexkeys", "Tools", "Hex keys / hex drivers", r"hex keys?|allen (?:keys?|wrench\w*)|hex drivers?|hex bits?|ball[- ]end", I),
    ("screwdriver", "Tools", "Screwdrivers / bit sets", r"screwdrivers?|driver bits?|bit sets?", I),
    ("pliers", "Tools", "Pliers", r"pliers", I),
    ("cutters", "Tools", "Flush cutters / wire cutters", r"flush cutters?|side cutters?|wire cutters?|diagonal cutters?|snips\b", I),
    ("stripper", "Tools", "Wire strippers", r"wire strip\w*|strippers?\b", I),
    ("crimper", "Tools", "Crimpers", r"crimpers?|crimping tool|ratchet\w* crimp|pa-?09|iwiss", I),
    ("heatgun", "Tools", "Heat gun", r"heat guns?", I),
    ("tweezers", "Tools", "Tweezers", r"tweezers?", I),
    ("deburr", "Tools", "Deburring tool / files", r"deburr\w*|needle files?|diamond files?", I),
    ("knife", "Tools", "Hobby / utility knife", r"x-?acto|hobby knife|utility knife|scalpel|razor blade", I),
    ("drill", "Tools", "Drill / drill bits", r"\bdrill(?:s|ing| bits?| press)?\b", I),
    ("tap", "Tools", "Taps / tap set", r"\btap set|tap and die|thread taps?|\bM\d(?:\.\d)? tap\b|tapped hole|\btapping\b", I),
    ("torque", "Tools", "Torque driver / wrench", r"torque (?:screwdriver|driver|wrench)", I),
    ("wrench", "Tools", "Wrenches", r"wrench(?:es)?\b|spanners?", I),
    ("measure", "Tools", "Tape measure / rulers / squares", r"tape measure|steel rule|\brulers?\b|machinist square|speed square", I),
    ("label", "Tools", "Label maker", r"label makers?|label printers?|p-?touch|labell?ers?\b", I),
    ("vise", "Tools", "Vise / clamps for work holding", r"\bvises?\b|bench vice|helping hands?", I),
    ("magnifier", "Tools", "Magnifier / microscope", r"magnif\w+|usb microscope|loupe", I),
    ("safety", "Tools", "Safety glasses / gloves", r"safety glasses|safety goggles|nitrile gloves|\bgloves\b", I),
    ("glovebox", "Tools", "Glovebox", r"glove ?box", I),
    # ---- robots & big equipment (context, not stock) ----------------------
    ("piper", "Equipment", "AgileX PiPER arm", r"\bpiper\b", I),
    ("so101", "Equipment", "SO-100/SO-101 arms (LeRobot)", r"so-?10[01]\b|lerobot", I),
    ("ot2", "Equipment", "Opentrons OT-2", r"\bot-?2\b|opentrons", I),
    ("cubxl", "Equipment", "CubXL gantry / Cub", r"cubxl|\bcub\b|cubos", I),
    ("gripper", "Equipment", "Grippers / end effectors", r"grippers?|end[- ]effectors?", I),
    ("magstir", "Equipment", "Magnetic stirrer / stir bars", r"magnetic stirr\w*|stir bars?|stir plates?", I),
    ("hotplate", "Equipment", "Hot plate", r"hot ?plates?", I),
]


def iter_repo_files(repo_dir: Path):
    for path in repo_dir.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        rel = path.relative_to(repo_dir).as_posix()
        if EXCLUDE.search(rel):
            continue
        try:
            if path.stat().st_size > MAX_BYTES:
                continue
            yield rel, path.read_text(errors="ignore")
        except OSError:
            continue


def iter_threads(gh_dir: Path, repo: str):
    """Yield (thread_url, text) with each issue/PR body merged with its comments."""
    threads: dict[str, list[str]] = defaultdict(list)
    issues = gh_dir / f"rest-issues-{repo}.jsonl"
    comments = gh_dir / f"rest-comments-{repo}.jsonl"
    api_to_html: dict[str, str] = {}
    if issues.exists():
        for line in issues.read_text().splitlines():
            row = json.loads(line)
            url = row["url"]
            api_to_html[str(row["number"])] = url
            threads[url].append((row.get("title") or "") + "\n" + (row.get("body") or ""))
    if comments.exists():
        for line in comments.read_text().splitlines():
            row = json.loads(line)
            number = row["issue_url"].rsplit("/", 1)[-1]
            url = api_to_html.get(number, row["url"].split("#")[0])
            threads[url].append(row.get("body") or "")
    for url, parts in threads.items():
        yield url, "\n".join(parts)


def fill_bom(bom_csv: Path, mentions_csv: Path) -> None:
    """Copy each survey item's repo list into the BOM rows that cite it."""
    mentions = {row["id"]: row for row in csv.DictReader(open(mentions_csv))}
    with open(bom_csv, newline="") as fh:
        rows = list(csv.DictReader(fh))
    for row in rows:
        m = mentions.get(row["survey_id"])
        repos = [r for r in REPOS if m and (int(m[f"{r}:files"]) or int(m[f"{r}:threads"]))]
        row["n_repos"] = str(len(repos)) if m else ""
        row["repos_using"] = "; ".join(repos)
    with open(bom_csv, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"filled {sum(1 for r in rows if r['n_repos'])} of {len(rows)} BOM rows")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, help="dir with one checkout per repo, plus _gh/")
    ap.add_argument("--out", type=Path, default=Path(__file__).parent)
    ap.add_argument("--fill-bom", type=Path, help="fill this BOM CSV's repo columns and exit")
    args = ap.parse_args()
    if args.fill_bom:
        fill_bom(args.fill_bom, args.out / "mentions_by_repo.csv")
        return
    if not args.root:
        ap.error("--root is required unless --fill-bom is given")

    compiled = [(iid, cat, label, re.compile(pat, flags)) for iid, cat, label, pat, flags in ITEMS]
    files = {iid: defaultdict(set) for iid, *_ in ITEMS}
    threads = {iid: defaultdict(set) for iid, *_ in ITEMS}
    examples: dict[str, list[str]] = defaultdict(list)

    for repo in REPOS:
        repo_dir = args.root / repo
        if repo_dir.exists():
            for rel, text in iter_repo_files(repo_dir):
                for iid, _cat, _label, rx in compiled:
                    m = rx.search(text)
                    if m:
                        files[iid][repo].add(rel)
                        if len(examples[iid]) < 6:
                            line = text[max(0, text.rfind("\n", 0, m.start()) + 1):text.find("\n", m.end()) % (len(text) + 1)]
                            examples[iid].append(f"{repo}/{rel}: {line.strip()[:160]}")
        for url, text in iter_threads(args.root / "_gh", repo):
            for iid, _cat, _label, rx in compiled:
                if rx.search(text):
                    threads[iid][repo].add(url)

    rows = []
    for iid, cat, label, _rx in compiled:
        in_repos = [r for r in REPOS if files[iid][r] or threads[iid][r]]
        in_repo_files = [r for r in REPOS if files[iid][r]]
        rows.append({
            "id": iid,
            "category": cat,
            "item": label,
            "repos_any": len(in_repos),
            "repos_files": len(in_repo_files),
            "files_total": sum(len(files[iid][r]) for r in REPOS),
            "threads_total": sum(len(threads[iid][r]) for r in REPOS),
            **{f"{r}:files": len(files[iid][r]) for r in REPOS},
            **{f"{r}:threads": len(threads[iid][r]) for r in REPOS},
        })
    rows.sort(key=lambda r: (-r["repos_any"], -r["repos_files"], -r["threads_total"], r["item"]))

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "mentions_by_repo.csv", "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with open(args.out / "examples.md", "w") as fh:
        fh.write("# First matching lines per item (files only)\n\n")
        fh.write("Generated by `hardware_survey.py`; use it to check the regexes by eye.\n\n")
        for iid, _cat, label, _rx in compiled:
            fh.write(f"## {label} (`{iid}`)\n\n")
            for ex in examples[iid] or ["(no file matches)"]:
                ex = HOSTLIKE.sub("<host>", ex).replace("|", "\\|")
                fh.write(f"- {ex}\n")
            fh.write("\n")
    print(f"wrote {len(rows)} items to {args.out}")


if __name__ == "__main__":
    main()
