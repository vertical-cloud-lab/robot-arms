#!/usr/bin/env python3
"""Voltage at the Pi 5 on the PiPER's wrist for the ways of getting power up the arm.

Copper at 20 C, VBUS and GND of the same gauge, both carrying the load current. A mated USB-C pair
is taken as 20 mOhm (VBUS + GND). The Pi 5 flags under-voltage below 4.63 V, measured after its
input fuse. A USB-C cable is allowed to drop 500 mV on VBUS plus 250 mV on GND at its rated current,
so even a compliant cable can lose 0.75 V.

    python power/voltage_drop.py        # prints a markdown table, writes power/voltage_drop.json
"""
from __future__ import annotations

import json
from pathlib import Path

OHM_PER_M = {16: 0.0132, 17: 0.0167, 18: 0.0210, 20: 0.0333, 22: 0.0530, 24: 0.0842, 26: 0.1339, 28: 0.2129}
R_MATED = 0.020            # ohm per mated USB-C pair, VBUS + GND
UV = 4.63                  # V, Pi 5 under-voltage threshold
LOADS = (1.5, 2.5)         # A: two cameras streaming; plus a busy CPU and the fan at full speed
V_OFFICIAL = 5.1           # V, Raspberry Pi 27 W supply


def usb(v0: float, legs: list[tuple[float, int]], mated: int, amps: float) -> float:
    """Volts at the Pi: supply v0 through cable legs [(metres, AWG)] and `mated` connector pairs
    between the supply's cable and the Pi's socket (the Pi's own socket counts as one)."""
    r = sum(2 * m * OHM_PER_M[g] for m, g in legs) + mated * R_MATED
    return v0 - amps * r


def buck(v0: float, metres: float, awg: int, amps_5v: float, eff: float = 0.9) -> tuple[float, float]:
    """24 V (say) up the arm to a buck converter at the Pi: (volts at the converter, % lost)."""
    i = 5.1 * amps_5v / eff / v0
    drop = i * 2 * metres * OHM_PER_M[awg]
    return v0 - drop, 100 * drop / v0


def main() -> None:
    # (route, supply volts, cable legs, mated pairs). The 8 October 2026 rows are the longest
    # non-Raspberry Pi supplies found (power/shopping_2026-10-08.md); none of them states a wire
    # gauge, so the gauges are guesses, generous ones for the 5.25 V supply.
    rows = [
        ("Official 27 W supply alone: its 1.2 m, 17 AWG lead (too short to reach)", V_OFFICIAL, [(1.2, 17)], 1),
        ("Official supply + 2 m USB-C extension (22 AWG, one more mated pair)", V_OFFICIAL, [(1.2, 17), (2.0, 22)], 2),
        ("Official supply + 2 m 240 W (5 A) extension, if it really is 20 AWG", V_OFFICIAL, [(1.2, 17), (2.0, 20)], 2),
        ("Official supply + 2 m extension of a thin 3 A cable (26 AWG)", V_OFFICIAL, [(1.2, 17), (2.0, 26)], 2),
        ("5 A PD supply + one 3 m 5 A cable (20 AWG)", V_OFFICIAL, [(3.0, 20)], 1),
        ("5 A PD supply + one 3 m 3 A cable (24 AWG)", V_OFFICIAL, [(3.0, 24)], 1),
        ("iUniker 5.25 V / 4 A, 1.5 m lead (if 18 AWG) + 2 m 240 W extension (20 AWG)", 5.25, [(1.5, 18), (2.0, 20)], 2),
        ("Any PD charger's 5 V / 3 A profile (5.0 V) + a 3 m 240 W cable (20 AWG)", 5.0, [(3.05, 20)], 2),
        ("5 V / 2 A camera adapter with its 3 m USB-A to C cable (if 24 AWG)", 5.0, [(3.05, 24)], 2),
    ]
    out = {"assumptions": __doc__.split("\n\n")[1].replace("\n", " "), "under-voltage (V)": UV, "usb": [], "buck": []}
    print(f"| Route (3 to 3.5 m to the wrist) | at {LOADS[0]} A | at {LOADS[1]} A |\n|---|---|---|")
    for name, v0, legs, mated in rows:
        v = [usb(v0, legs, mated, a) for a in LOADS]
        out["usb"].append({"route": name, "volts at the Pi": [round(x, 2) for x in v]})
        print(f"| {name} | {v[0]:.2f} V{'' if v[0] > UV else ' (low)'} | {v[1]:.2f} V{'' if v[1] > UV else ' (low)'} |")
    for v0, awg in ((24.0, 22), (12.0, 22), (24.0, 26)):
        vin, pct = buck(v0, 3.5, awg, LOADS[1])
        out["buck"].append({"supply (V)": v0, "AWG": awg, "volts at the converter": round(vin, 2), "lost (%)": round(pct, 2)})
        print(f"| {v0:.0f} V up 3.5 m of {awg} AWG, 5.1 V buck at the Pi | 5.10 V | 5.10 V (converter sees {vin:.2f} V, {pct:.1f} % lost) |")
    # 12 V over USB-C PD to a PD step-down board on the carrier: the cable's own resistance plus its
    # mated pairs, at the 12 V current the board draws for the Pi's 2.5 A.
    for name, legs, mated in (
        ("Any PD charger with a 12 V profile + one 3 m 240 W cable (20 AWG), PD step-down board at the Pi", [(3.05, 20)], 2),
        ("Official supply's 12 V profile + 2 m 240 W extension (20 AWG), PD step-down board at the Pi", [(1.2, 17), (2.0, 20)], 3),
    ):
        i = 5.1 * LOADS[1] / 0.9 / 12.0
        drop = i * (sum(2 * m * OHM_PER_M[g] for m, g in legs) + mated * R_MATED)
        out["buck"].append({"route": name, "supply (V)": 12.0, "volts at the converter": round(12.0 - drop, 2),
                            "lost (%)": round(100 * drop / 12.0, 2)})
        print(f"| {name} | 5.10 V | 5.10 V (board sees {12.0 - drop:.2f} V, {100 * drop / 12.0:.1f} % lost) |")
    # 24 October 2026: the official supply through one 240 W (5 A) extension, by extension length,
    # at the 8 GB board's measured draw streaming both cameras (about 1.5 A), with more CPU (2.0 A)
    # and the 2.5 A worst case. Extension conductors taken as 20 AWG; no listing gives them.
    amps = (1.5, 2.0, 2.5)
    out["extension_by_length"] = []
    print(f"\n| Official 27 W supply + one 240 W extension (20 AWG) | " + " | ".join(f"at {a} A" for a in amps) + " |")
    print("|---|" + "---|" * len(amps))
    for metres in (1.0, 1.5, 2.0, 3.0):
        v = [usb(V_OFFICIAL, [(1.2, 17), (metres, 20)], 2, a) for a in amps]
        out["extension_by_length"].append({"extension (m)": metres, "reach (m)": round(1.2 + metres, 1),
                                           "amps": list(amps), "volts at the Pi": [round(x, 2) for x in v]})
        print(f"| {metres:g} m extension, {1.2 + metres:.1f} m in all | "
              + " | ".join(f"{x:.2f} V{'' if x > UV else ' (low)'}" for x in v) + " |")
    # 24 October 2026, second search: supplies with a longer lead than the 27 W's 1.2 m
    # (power/shopping_2026-10-24_long-leads.json). The 45 W and its 17 AWG are from Raspberry Pi's
    # spec; the iUniker's and JSAUX's gauges are guesses, as above.
    out["longer_leads"] = []
    print(f"\n| Supply and lead | Reach | " + " | ".join(f"at {a} A" for a in amps) + " |")
    print("|---|---|" + "---|" * len(amps))
    for name, v0, legs, mated in (
        ("Raspberry Pi 27 W (1.2 m, 17 AWG) + 2 m extension: the plan", V_OFFICIAL, [(1.2, 17), (2.0, 20)], 2),
        ("Raspberry Pi 45 W (1.5 m, 17 AWG) + 1.5 m extension", V_OFFICIAL, [(1.5, 17), (1.5, 20)], 2),
        ("Raspberry Pi 45 W (1.5 m, 17 AWG) + 2 m extension", V_OFFICIAL, [(1.5, 17), (2.0, 20)], 2),
        ("iUniker 5.25 V / 4 A (1.5 m, if 18 AWG) + 2 m extension", 5.25, [(1.5, 18), (2.0, 20)], 2),
        ("JSAUX 45 W, its own 10 ft lead at 5 V / 3 A (if 20 AWG), no extension", 5.0, [(3.05, 20)], 1),
    ):
        v = [usb(v0, legs, mated, a) for a in amps]
        reach = sum(m for m, _ in legs)
        out["longer_leads"].append({"route": name, "reach (m)": round(reach, 2), "amps": list(amps),
                                    "volts at the Pi": [round(x, 2) for x in v]})
        print(f"| {name} | {reach:.2f} m | " + " | ".join(f"{x:.2f} V{'' if x > UV else ' (low)'}" for x in v) + " |")
    # 28 November 2026: 12 V (or 6 V) up the arm to a Pololu step-down regulator on the carrier
    # (power/shopping_2026-11-28_pololu.json). Pololu's 12 V 3 A adapter (#1774) has a 1.5 m cord;
    # a 2 m two-wire lead through its barrel-jack-to-terminal adapter (#2449) takes it to 3.5 m. No
    # gauge is given for the cord, so both legs are taken as 22 AWG, and the barrel pair as 30 mOhm.
    # The regulator is taken as 85 % efficient (Pololu's graph for the D36V28F5 at 12 V in gives
    # 93 % at 2.5 A, so this overstates the lead's current). Its minimum input is 5 V plus its
    # dropout, which Pololu's D36V28F5 graph puts at about 0.95 V at 1 A, 1.1 V at 2 A and 1.3 V at
    # 3 A. After it, a 0.15 m USB-C pigtail (20 AWG) and the Pi's socket.
    out["step_down_at_the_wrist"] = []
    r_lead = 2 * (1.5 * OHM_PER_M[22] + 2.0 * OHM_PER_M[22]) + 0.030
    r_pigtail = 2 * 0.15 * OHM_PER_M[20] + R_MATED

    def dropout(a: float) -> float:  # D36V28F5, volts, read from Pololu's graph
        pts = [(0.5, 0.9), (1.0, 0.95), (2.0, 1.1), (3.0, 1.3)]
        for (a0, d0), (a1, d1) in zip(pts, pts[1:]):
            if a <= a1:
                return d0 + (d1 - d0) * (a - a0) / (a1 - a0)
        return pts[-1][1]
    print(f"\n| Supply up 3.5 m (22 AWG) to a Pololu 5 V step-down | " + " | ".join(f"at {a} A" for a in amps) + " |")
    print("|---|" + "---|" * len(amps))
    for v0 in (12.0, 6.0):
        vin, row = [], []
        for a in amps:
            # input current depends on the input voltage: solve v = v0 - r * P / (eff * v)
            p_in = 5.0 * a / 0.85
            v = v0
            for _ in range(50):
                v = v0 - r_lead * p_in / v
            vin.append(v)
        out["step_down_at_the_wrist"].append({"supply (V)": v0, "amps at the Pi": list(amps),
                                              "volts at the regulator": [round(x, 2) for x in vin]})
        print(f"| {v0:.0f} V supply: volts at the regulator's input | " + " | ".join(
            f"{x:.2f} V{'' if x >= 5.0 + dropout(a) else ' (under its minimum)'}" for x, a in zip(vin, amps)) + " |")
    for name, vout, tol in (("D36V28F5, 5 V ±4 %", 5.0, 0.04), ("D42V55F5, 5 V ±3 %", 5.0, 0.03),
                            ("D42V55F5.3, 5.3 V ±3 %", 5.3, 0.03)):
        v = [vout - a * r_pigtail for a in amps]
        lo = [vout * (1 - tol) - a * r_pigtail for a in amps]
        out["step_down_at_the_wrist"].append({"regulator": name, "amps at the Pi": list(amps),
                                              "volts at the Pi (nominal)": [round(x, 2) for x in v],
                                              "volts at the Pi (lowest in tolerance)": [round(x, 2) for x in lo]})
        print(f"| 12 V, {name}: volts at the Pi (lowest unit) | " + " | ".join(
            f"{x:.2f} V ({y:.2f} V)" for x, y in zip(v, lo)) + " |")
    # 28 November 2026, second run: does the 12 V cord's gauge matter? Pololu doesn't give the
    # gauge of #1774's 1.5 m cord (an MLF-E021203000CU, per its label), so sweep it from 18 to
    # 28 AWG, with the lead up the arm at its longest (2.5 m of 22 AWG) and the same 30 mOhm barrel
    # pair and 85 % regulator. Mean Well publishes its cords: the GST25U12-P1J has 1.0 m of UL2468
    # 16 AWG, the GST40A12-P1J 1.0 m of UL1185 16 AWG (their datasheets, cable tables on p. 4).
    # The regulator needs 5 V plus its dropout, about 1.3 V at 3 A, so 6.3 V covers every load here.
    out["cord_gauge_12v"] = []
    v_min_in = 5.0 + dropout(3.0)

    def v_regulator(v0: float, r: float, a: float) -> float:
        p_in, v = 5.0 * a / 0.85, v0
        for _ in range(50):
            v = v0 - r * p_in / v
        return v
    print(f"\n| 12 V cord + 2.5 m lead (22 AWG) to the regulator | " + " | ".join(f"at {a} A" for a in amps) + " |")
    print("|---|" + "---|" * len(amps))
    cords = [(f"Pololu #1774, 1.5 m cord if {g} AWG", 1.5, g) for g in (18, 20, 22, 24, 26, 28)]
    cords += [("Mean Well GST25U12-P1J or GST40A12-P1J, 1.0 m of 16 AWG", 1.0, 16)]
    for name, metres, g in cords:
        r = 2 * (metres * OHM_PER_M[g] + 2.5 * OHM_PER_M[22]) + 0.030
        vin = [v_regulator(12.0, r, a) for a in amps]
        out["cord_gauge_12v"].append({"cord": name, "amps at the Pi": list(amps),
                                      "volts at the regulator": [round(x, 2) for x in vin],
                                      "regulator's minimum input (V)": round(v_min_in, 2)})
        print(f"| {name} | " + " | ".join(f"{x:.2f} V" for x in vin) + " |")
    # The pigtail: Adafruit #4473 (a 0.3 m USB-A to C cable with 24 AWG power wires and the C plug's
    # 56 kOhm pull-up), cut to 0.2 m, against the 0.15 m of 20 AWG assumed above. The housing
    # (cad/regulator_housing.py) has no room on the carrier and rides on the arm side of J6, so the
    # pigtail spans the J6 service loop: hence the uncut 0.3 m, and 0.3 m of 20 AWG for comparison.
    out["pigtail"] = []
    print(f"\n| D36V28F5 (5 V ±4 %) through the pigtail: volts at the Pi (lowest unit) | "
          + " | ".join(f"at {a} A" for a in amps) + " |")
    print("|---|" + "---|" * len(amps))
    for name, metres, g in (("0.15 m of 20 AWG (assumed above)", 0.15, 20),
                            ("Adafruit #4473 cut to 0.2 m (24 AWG power wires)", 0.2, 24),
                            ("Adafruit #4473 uncut, 0.3 m", 0.3, 24),
                            ("0.3 m of 20 AWG, e.g. on a USB-C plug breakout", 0.3, 20)):
        r = 2 * metres * OHM_PER_M[g] + R_MATED
        v = [5.0 - a * r for a in amps]
        lo = [5.0 * 0.96 - a * r for a in amps]
        out["pigtail"].append({"pigtail": name, "amps at the Pi": list(amps),
                               "volts at the Pi (nominal)": [round(x, 2) for x in v],
                               "volts at the Pi (lowest in tolerance)": [round(x, 2) for x in lo]})
        print(f"| {name} | " + " | ".join(f"{x:.2f} V ({y:.2f} V)" for x, y in zip(v, lo)) + " |")
    (Path(__file__).with_suffix(".json")).write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
