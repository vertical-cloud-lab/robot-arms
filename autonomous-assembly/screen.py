#!/usr/bin/env python3
"""First-pass screen of a machine for the PiPER to build: joint by joint, can the arm do it?

It reads a machine file (templates/machine.yaml) and the cell (cell/piper-cell.yaml), applies the
design rules #94/#95 learned (README.md, "Design rules for this arm"), and writes a Markdown report:
a verdict for each joint, why, and what worked on the powder doser. Run it at stage 2 of the
workflow, before any CAD or simulation, to see where the design changes and printed stations are.

It is a checklist in code, not a simulation. It believes the machine file, so a wrong number in gives
a wrong verdict out, and it says when something it needs is missing instead of guessing.

    python autonomous-assembly/screen.py autonomous-assembly/examples/doser-193.yaml
    python autonomous-assembly/screen.py my-machine.yaml --out my-machine-screen.md
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
DEFAULT_CELL = HERE / "cell" / "piper-cell.yaml"

# Worst first. A joint's verdict is the worst level among its findings.
LEVELS = ["person", "redesign", "station", "checks", "arm"]
VERDICT = {
    "person": "a person",
    "redesign": "needs a design change",
    "station": "arm, with a printed station",
    "checks": "arm, with checks",
    "arm": "arm as it is",
}
FASTENINGS = {"screw", "bolt_nut", "thread", "bayonet", "snap", "press_fit", "drop_in", "pin", "strap", "glue",
              "solder", "connector", "wire"}
TURNED = {"screw", "bolt_nut", "thread", "bayonet"}
INSERT_ANGLE = {"down": 0.0, "side": 90.0, "up": 180.0}

B = "https://github.com/vertical-cloud-lab/robot-arms/blob/27a447f/bom/station-concept/"
# What worked on the powder doser (#94/#95) for each rule, to start the fix from.
PRECEDENT = {
    "turn": f"The stepper's 4 screws became a slot, a cradle and a snap clip: 7 steps and 195 s became 4 steps and "
            f"29.7 s ([#95]({B}README.md#the-change-to-the-doser-a-stepper-the-arm-fits-without-tools)). Every other "
            f"screw went the same way, holes kept so a person can still screw it ([arm-doser]({B}arm-doser/README.md))",
    "nut": f"The C-clips got hooks that snap down through slots. Short of a redesign, a pocket in the nest holds the "
           f"locknut while a screw goes in from above ([#95]({B}README.md#heat-set-inserts-and-the-soldering-station))",
    "two_hands": f"The hinge's long bolt became pins printed on the plate, dropping into open-top seats, held by snap "
                 f"caps ([arm-doser]({B}arm-doser/README.md#the-hinge))",
    "up": "The 22 mm bore opened upward into a slot, so the motor drops in from above",
    "side": f"The stand's sideways pins are held from above and pushed along, low on the bench "
            f"([full_assembly.py]({B}full_assembly.py)). Near the bench the tool tilts at most 45-75 deg from "
            f"straight down, away from the arm",
    "shape": f"Let go on its own, the stepper tipped 24.5 deg until a cradle held it; the back bracket and the Base fell "
             f"off the stand until a jig held them ([deck_physics.py]({B}deck_physics.py))",
    "press": f"Every snap in arm-doser was tuned under 15 N ([snap_forces.py]({B}arm-doser/snap_forces.py)). The "
             f"stepper's pinion gets a 5:1 lever press; the servo pinion's 280-490 N stays a person's job",
    "precision": f"The motor's slot (0.15 mm a side) got a 1 mm chamfer, so the let-go can miss by 0.5 mm toward the "
                 f"wall ([wall-chamfer]({B}monday/iterations/wall-chamfer/README.md)). Poses are taught, not "
                 f"calculated: calculated ones were 10 mm off on PR #83",
    "height": f"The doser is built in a well, legs first, so the Base sits at the bench and the highest push is 6 cm "
              f"([arm-doser]({B}arm-doser/README.md#how-the-arm-builds-it))",
    "heat": f"No heat in the cell: a person solders boards in batches, elsewhere "
            f"([#95]({B}README.md#heat-set-inserts-and-the-soldering-station))",
    "flex": f"A person wires it, for now. Leads lie away from the arm and stay loose: taped where they lay, they "
            f"dragged the motor off its seat ([motor-lead]({B}monday/iterations/motor-lead/README.md))",
    "machine": "The cap goes on while the doser's own stepper turns the auger into it, and the arm only holds the cap",
    "grip": f"The motor clip's tab was turned into a fin, so both grasps at the nest close the same way "
            f"([Monday's version C]({B}monday/README.md#which-version-to-build))",
    "supports": f"Gear cradles, webs under the knuckles and a sleeve round the auger: no supports to snap off "
                f"([arm-doser]({B}arm-doser/README.md#printing-without-supports))",
    "bed": f"A 175 mm auger, a shortened back bracket, the Base in two halves "
           f"([short_auger.py]({B}arm-doser/short_auger.py), [short_doser.py]({B}short_doser.py))",
    "stable": f"31 nests, each made from its part's own underside ([deck_fixtures.py]({B}deck_fixtures.py))",
    "payload": "",
    "person": "",
}


RULE_NAME = {
    "turn": "Turning fasteners", "nut": "Nuts held behind", "two_hands": "Two things at once",
    "side": "Going in sideways", "up": "Going in from below", "shape": "Not held by shape",
    "press": "Hard pushes", "precision": "Tight fits", "height": "Too high to reach", "heat": "Heat",
    "flex": "Leads and plugs", "machine": "Turned by the machine", "grip": "Too wide to grip",
    "supports": "Supports", "bed": "Too big for the A1 mini", "stable": "Doesn't wait stably",
    "payload": "Too heavy", "person": "A person's job",
}
# What each rule means for this arm, before what worked on the doser.
MEANS = {
    "turn": "No joint spins round, and J6 turns through a {j6:.0f} deg window (the wrist camera's cable), so every "
            "turn is a ratchet stroke or a re-grip. #95's simulated ratchet took 40 strokes, 38.5 s, for one short "
            "M2.5 screw. A turn of up to {j6:.0f} deg in one go is fine (a bayonet).",
    "nut": "The arm has one hand, so nothing holds the nut.",
    "two_hands": "The arm has one hand, so a fixture has to be the other.",
    "side": "Straight down is what the arm does best.",
    "up": "The arm can't reach under a part.",
    "shape": "A part let go where nothing holds it by its shape tips, rolls or slides.",
    "press": "Each newton of push adds about 0.2 N.m on J2 and J3; the arm's own weight covers about the first "
             "{press:g} N.",
    "precision": "Calculated poses land about 10 mm off and taught ones repeat far better, but a tight fit still "
                 "needs a lead-in to forgive the rest.",
    "height": "Pointing straight down with J5 at most 69 deg, the 162 mm sleeves' tips reach only about "
              "{reach:g}-86 mm above the table, 175-295 mm out.",
    "heat": "No soldering iron or heat-set tool in the cell, for fire safety.",
    "flex": "Robots plugging in cables is still research, and the arm has no sense of touch.",
    "machine": "The machine's own motor does the turning; the arm holds and follows.",
    "grip": "The sleeves open to about {grip:g} mm.",
    "supports": "Supports come off with a twist while the part is held: two hands.",
    "bed": "The A1 minis print up to {bed:g} mm; the H2D is bigger but shared.",
    "stable": "On a flat tray, 13 of #95's 31 parts moved with nothing pushing them.",
    "payload": "The arm carries 1.5 kg.",
    "person": "The machine file gives it to a person.",
}


def dur(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 120 else f"{seconds / 60:.0f} min"


@dataclass
class Finding:
    level: str
    rule: str
    why: str


@dataclass
class Result:
    id: str
    what: str
    now: str
    findings: list[Finding] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    @property
    def level(self) -> str:
        return min((f.level for f in self.findings), key=LEVELS.index, default="arm")


def value(node, default=None):
    """A cell entry is either a bare value or {value: ...}."""
    if isinstance(node, dict):
        return node.get("value", default)
    return default if node is None else node


def limits(cell: dict) -> dict:
    """The numbers the rules need, from the cell file."""
    j6 = cell["arm"]["joints_deg"]["J6"]["window"]
    reach = cell["reach"]["straight_down_tip_height_mm"]
    beds = [min(p["bed_mm"]) for p in cell["printers"].values() if isinstance(p, dict) and "bed_mm" in p]
    return {
        "j6_window_deg": float(j6[1] - j6[0]),
        "press_n": float(value(cell["arm"]["press"]["comfortable_n"])),
        "reach_mm": float(min(value(reach))),
        "grip_mm": float(value(cell["gripper"]["max_grip_width_mm"])),
        "payload_g": 1000.0 * float(value(cell["arm"]["payload_kg"])),
        "bed_mm": float(min(beds)) if beds else math.inf,
    }


def screen_joint(j: dict, lim: dict) -> Result:
    r = Result(j.get("id", "?"), j.get("what", ""), j.get("who_now", "person"))
    fast = j.get("fastening")
    if fast not in FASTENINGS:
        raise ValueError(f"joint {r.id}: fastening {fast!r} isn't one of {sorted(FASTENINGS)}")
    count = int(j.get("count") or 1)
    by = j.get("driven_by", "arm")
    add = lambda level, rule, why: r.findings.append(Finding(level, rule, why))

    if j.get("heat") or fast == "solder":
        add("person", "heat", "needs heat")
    if fast in ("connector", "wire"):
        add("person", "flex", "leads and plugs")
    if by == "person":
        add("person", "person", "a person's job, by the file")
    if r.level == "person":
        return r

    if fast in TURNED and by == "arm":
        turns = j.get("turns")
        if fast == "bayonet" and turns is None:
            turns = 0.25
        if turns is not None and 360.0 * float(turns) <= lim["j6_window_deg"]:
            pass  # a quarter turn fits in J6's window
        else:
            noun = {"screw": ("a screw", "screws"), "bolt_nut": ("a bolt", "bolts"), "thread": ("a thread", "threads"),
                    "bayonet": ("a bayonet", "bayonets")}[fast]
            what = noun[0] if count == 1 else f"{count} {noun[1]}"
            how = f" ({float(turns):g} turns)" if turns is not None else ""
            add("redesign", "turn", f"{what} to turn{how}")
    if fast in TURNED and by == "machine":
        add("checks", "machine", "turned by the machine while the arm holds it")
    if j.get("nut_behind"):
        add("redesign" if fast in TURNED else "station", "nut", "a nut held behind")
    if j.get("two_hands"):
        add("redesign", "two_hands", "two things held in line at once")

    insert = j.get("insert")
    angle = j.get("insert_angle_deg", INSERT_ANGLE.get(insert) if insert else None)
    if angle is None:
        r.missing.append("which way it goes in (insert)")
    elif angle > 135:
        add("redesign", "up", "goes in from below")
    elif angle > 15:
        add("checks", "side", "goes in sideways" if angle >= 75 else f"goes in {angle:.0f} deg off vertical")

    shape = j.get("held_by_shape")
    if shape is None:
        r.missing.append("whether it stays put by shape before it's fastened (held_by_shape)")
    elif not shape:
        add("station", "shape", "won't stay put until it's fastened")

    press = j.get("press_n")
    if press is not None and float(press) > lim["press_n"]:
        add("station", "press", f"a {float(press):g} N push")
    elif press is None and fast in ("snap", "press_fit", "pin", "strap"):
        r.missing.append("the push to seat it (press_n)")

    clear, lead = j.get("clearance_mm"), j.get("lead_in_mm")
    if clear is not None and float(clear) < 0.5 and (lead is None or float(lead) < 1.0):
        add("checks", "precision", f"{float(clear):g} mm a side, {'no' if not lead else f'{float(lead):g} mm'} lead-in")
    if clear is None and fast not in TURNED | {"glue"}:
        r.missing.append("the clearance where it goes in (clearance_mm)")

    h = j.get("work_height_mm")
    if h is not None and float(h) > lim["reach_mm"]:
        add("checks", "height", f"worked on {float(h):g} mm up")
    elif h is None:
        r.missing.append("how high above the table the arm works on it (work_height_mm)")
    return r


def screen_part(p: dict, lim: dict) -> list[Finding]:
    out = []
    mass, grip, size = p.get("mass_g"), p.get("grip_width_mm"), p.get("size_mm")
    if mass is not None and float(mass) > lim["payload_g"]:
        out.append(Finding("redesign", "payload", f"{float(mass):g} g"))
    if grip is not None and float(grip) > lim["grip_mm"]:
        out.append(Finding("station", "grip", f"held across {float(grip):g} mm"))
    if p.get("source") == "printed":
        if p.get("supports"):
            out.append(Finding("checks", "supports", "prints with supports"))
        if size and max(float(s) for s in size) > lim["bed_mm"] - 3.0:
            out.append(Finding("checks", "bed", f"{max(float(s) for s in size):g} mm long"))
    if p.get("rests_stably") is False:
        out.append(Finding("station", "stable", "rolls, tips or slides where it waits"))
    if p.get("flexible"):
        out.append(Finding("person", "flex", "flexible"))
    return out


def arm_steps(j: dict) -> int:
    """Roughly how many separate arm moves a joint takes: one per piece placed or pushed."""
    if j.get("fastening") in ("pin", "snap", "strap", "press_fit", "drop_in"):
        return int(j.get("count") or 1)
    return 1


def report(machine: dict, cell: dict, cell_path: Path) -> str:
    lim = limits(cell)
    joints = machine.get("joints") or []
    results = [screen_joint(j, lim) for j in joints]
    parts = [(p, screen_part(p, lim)) for p in machine.get("parts") or []]

    counts = {lv: sum(r.level == lv for r in results) for lv in LEVELS}
    turned = [j for j in joints if j.get("fastening") in ("screw", "bolt_nut") and j.get("driven_by", "arm") == "arm"]
    n_turned = sum(int(j.get("count") or 1) for j in turned)
    nuts = sum(int(j.get("count") or 1) for j in joints if j.get("nut_behind"))
    doable = [(j, r) for j, r in zip(joints, results) if r.level in ("arm", "checks", "station")]
    steps = sum(arm_steps(j) for j, _ in doable)
    sets = sorted({s for j in joints for s in (j.get("sets") or [])})
    by_level = lambda fs: sorted(fs, key=lambda f: LEVELS.index(f.level))

    L = [f"# Screen: {machine.get('machine', '?')}", ""]
    L += [f"Cell: `{cell_path.name}` (updated {cell.get('updated', '?')}): J6 window {lim['j6_window_deg']:.0f} deg, "
          f"comfortable press {lim['press_n']:g} N, straight-down reach about {lim['reach_mm']:g} mm up, sleeves open "
          f"{lim['grip_mm']:g} mm. Generated by `autonomous-assembly/screen.py`: a first pass from what the machine "
          f"file says, not a simulation.", ""]
    L += ["## Summary", "", "| Verdict | Joints |", "|---|---:|"]
    L += [f"| {VERDICT[lv]} | {counts[lv]} |" for lv in LEVELS]
    L += [""]
    if n_turned:
        L += [f"- **Screws and bolts the arm would have to turn: {n_turned}.** At #95's simulated 38.5 s for one short "
              f"M2.5 screw, that's {n_turned * 38.5 / 60:.0f} min or more of ratcheting, before any nut is held."]
    if nuts:
        L += [f"- **Nuts held on the far side: {nuts}.**"]
    if doable:
        n = f"The {len(doable)} joints" if len(doable) > 1 else "The one joint"
        L += [f"- **{n} the arm could do take about {steps} move{'s' if steps != 1 else ''}:** about "
              f"{dur(steps * 7.5)} at the simulated plan's speeds (7.5 s a move on #95) and {dur(steps * 55)} at "
              f"today's taught-script speeds (about 55 s a move in PR #115's dry runs)."]
    if sets:
        L += [f"- **What the joints set, to check after any change:** {'; '.join(sets)}."]
    L += ["", "## Joint by joint", "", "| # | Joint | Verdict | Why |", "|---|---|---|---|"]
    for i, r in enumerate(results, 1):
        why = "; ".join(f.why for f in by_level(r.findings)) or "nothing found"
        what = f"**{r.id}**" + (f": {r.what}" if r.what else "")
        L += [f"| {i} | {what} | {VERDICT[r.level]} | {why} |"]
    flagged = [(p, fs) for p, fs in parts if fs]
    if flagged:
        L += ["", "## Parts", "", "| Part | Why |", "|---|---|"]
        L += [f"| {p.get('id', '?')} | {'; '.join(f.why for f in by_level(fs))} |" for p, fs in flagged]

    fired: dict[str, list[str]] = {}
    for r in results:
        for f in r.findings:
            fired.setdefault(f.rule, []).append(r.id)
    for p, fs in parts:
        for f in fs:
            fired.setdefault(f.rule, []).append(p.get("id", "?"))
    if fired:
        fmt = {"j6": lim["j6_window_deg"], "press": lim["press_n"], "reach": lim["reach_mm"], "grip": lim["grip_mm"],
               "bed": lim["bed_mm"]}
        L += ["", "## What each finding means, and what worked on the powder doser", ""]
        for rule in sorted(fired, key=lambda k: list(RULE_NAME).index(k)):
            who = ", ".join(dict.fromkeys(fired[rule]))
            text = " ".join(t for t in (MEANS[rule].format(**fmt), PRECEDENT.get(rule, "")) if t)
            L += [f"- **{RULE_NAME[rule]}** ({who}). {text}"]
    missing = [(r.id, m) for r in results if r.level in ("arm", "checks", "station") for m in r.missing]
    if missing:
        L += ["", "## Missing from the machine file", "",
              "The screen can't judge these. Fill them in from the CAD or the bench, then run it again.", ""]
        L += [f"- `{jid}`: {m}" for jid, m in missing]
    return "\n".join(L) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("machine", type=Path, help="the machine file (see templates/machine.yaml)")
    ap.add_argument("--cell", type=Path, default=DEFAULT_CELL, help="the cell file (default: cell/piper-cell.yaml)")
    ap.add_argument("--out", type=Path, help="write the report here instead of printing it")
    a = ap.parse_args(argv)
    text = report(yaml.safe_load(a.machine.read_text()), yaml.safe_load(a.cell.read_text()), a.cell)
    if a.out:
        a.out.write_text(text)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
