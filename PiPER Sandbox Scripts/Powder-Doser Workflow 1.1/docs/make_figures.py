#!/usr/bin/env python3
"""The explanatory figures for Workflow 1.1's impedance control (issue #121):

    impedance_loop.png       how MIT-mode impedance works on the PiPER: what is measured,
                             what is commanded, and what comes out
    stiffness_measure.png    how you'd measure the stiffness you actually got, and what the
                             motor current can and can't tell you (real data, 10 Dec 2026)
    piper_sensing.png        everything the PiPER reports, from piper_sdk 0.6.2
    spring_vs_position.gif   a 1-D cartoon of the issue's video: 0.6 mm of error under
                             position control vs under a spring

    python make_figures.py            # all four, into this folder
    python make_figures.py --no-gif   # the three PNGs only

Needs numpy, matplotlib and pillow. Nothing here talks to the arm.

The real data in stiffness_measure.png is the push into the clips from the 10 Dec cycle test
(PR #83, session-20261210/cycles/traces/leg0002, 4, 6 and 8). Those traces aren't in
Workflow 1's copy on main, so the push steps are kept here in data/push_currents_20261210.csv.
If the full traces are around (PR #83's branch, or WF1_TRACES=<folder>), the CSV is rebuilt
from them first.
"""
import argparse
import csv
import io
import math
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data", "push_currents_20261210.csv")

# ---------------------------------------------------------------- the look (dataviz palette)
SURFACE = "#ffffff"
INK = "#191919"          # primary text
INK2 = "#666666"         # secondary text: axes, notes
GRID = "#e7e7e7"         # hairline grid
AXIS = "#c2c2c2"         # baseline / axis / box edges
BLUE = "#257de0"         # categorical slot 1
ORANGE = "#f47230"       # categorical slot 2
AQUA = "#00b894"         # categorical slot 3
CRITICAL = "#dc3c3d"     # status: critical (always with an icon and a label)
GOOD = "#0aac23"         # status: good

# What each colour means in the diagrams (always next to a text label, never alone).
MEASURED, COMMANDED, RESULT = BLUE, ORANGE, AQUA

# The SDK's current -> torque coefficients ("effort", piper_sdk 0.6.2,
# arm_feedback_high_spd.py: cal_effort): N*m per A.
EFFORT_NM_PER_A = [1.18125, 1.18125, 1.18125, 0.95844, 0.95844, 0.95844]

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 15,
    "axes.titlesize": 17,
    "axes.titleweight": "bold",
    "axes.labelsize": 15,
    "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2,
    "axes.linewidth": 1.0,
    "xtick.color": INK2,
    "ytick.color": INK2,
    "xtick.labelsize": 13,
    "ytick.labelsize": 13,
    "text.color": INK,
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "legend.frameon": False,
    "legend.fontsize": 13,
})


def wash(hex_color, alpha=0.10):
    """The colour as a light wash on white (for box fills)."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return (1 - alpha + alpha * r, 1 - alpha + alpha * g, 1 - alpha + alpha * b)


def box(ax, x, y, w, h, title, body="", color=AXIS, fill=None, title_size=16, body_size=13.5):
    """A rounded block (x, y = lower left), a bold title and a few lines under it."""
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=1.2",
                                linewidth=1.4, edgecolor=color, facecolor=fill or SURFACE,
                                mutation_aspect=1))
    ax.text(x + w / 2, y + h - 2.2, title, ha="center", va="top", fontsize=title_size,
            fontweight="bold", color=INK)
    if body:
        ax.text(x + w / 2, y + h - 2.2 - title_size * 0.32, body, ha="center", va="top",
                fontsize=body_size, color=INK, linespacing=1.35)


def arrow(ax, a, b, color=INK2, width=2.0, style="-|>", rad=0.0, ls="-"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle=style, mutation_scale=18, linewidth=width,
                                 color=color, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))


def badge(ax, x, y, color, label, size=12.5):
    """A small coloured square and its label in ink: the colour never carries meaning alone."""
    ax.add_patch(FancyBboxPatch((x, y - 0.9), 1.8, 1.8, boxstyle="round,pad=0,rounding_size=0.4",
                                linewidth=0, facecolor=color))
    ax.text(x + 2.6, y, label, ha="left", va="center", fontsize=size, fontweight="bold",
            color=INK)


# ---------------------------------------------------------------- 1. the impedance loop
def impedance_loop(path):
    fig = plt.figure(figsize=(16, 11.4), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 160)
    ax.set_ylim(0, 114)
    ax.axis("off")

    ax.text(4, 110.5, "Impedance isn't measured. It's imposed.", fontsize=26, fontweight="bold",
            va="top")
    ax.text(4, 104.4, "MIT mode on the PiPER: MotionCtrl_2(0x01, 0x04, 0, 0xAD) = MOVE M + MIT, "
            "firmware V1.5-2 or later.\nEach joint's driver acts like a spring and a damper "
            "around the target the Pi sends.", fontsize=14, color=INK2, va="top",
            linespacing=1.35)

    # The three roles (a colour swatch always next to its label).
    badge(ax, 4, 95.0, MEASURED, "MEASURED by the arm")
    badge(ax, 42, 95.0, COMMANDED, "COMMANDED by our code")
    badge(ax, 84, 95.0, RESULT, "RESULT: torque, and force on the world")

    # Top lane: what goes out.
    top = 66
    box(ax, 3, top, 25, 25, "Raspberry Pi",
        "mpzy, our loop,\nup to ~200 Hz\n\nchooses the spring:\n"
        "kp, kd, and its\nrest point q*", color=AXIS)
    box(ax, 41, top, 36, 25, "Joint motor driver (×6)",
        "runs the spring law itself:\n\nτ = kp·(q* − q) + kd·(q̇* − q̇) + t_ref\n\n"
        "q and q̇ from its own encoder", color=COMMANDED, fill=wash(COMMANDED, 0.08))
    box(ax, 90, top, 25, 25, "Current loop (FOC)",
        "turns the torque τ\ninto motor current i", color=AXIS)
    box(ax, 128, top, 28, 25, "Motor + gearbox",
        "the joint turns, or\npushes on whatever\nit's touching", color=RESULT,
        fill=wash(RESULT, 0.10))
    arrow(ax, (28.5, top + 16), (40.5, top + 16), color=COMMANDED, width=2.6)
    ax.text(34.5, top + 13.6, "CAN\n0x15A–\n0x15F", ha="center", va="top", fontsize=11.5,
            color=INK, fontweight="bold", linespacing=1.15)
    ax.text(34.5, top + 4.6, "JointMitCtrl", ha="center", va="top", fontsize=11, color=INK2)
    arrow(ax, (77.5, top + 12), (89.5, top + 12), color=INK2, width=2.2)
    ax.text(83.5, top + 14, "τ", ha="center", fontsize=17, fontweight="bold")
    arrow(ax, (115.5, top + 12), (127.5, top + 12), color=INK2, width=2.2)
    ax.text(121.5, top + 14, "i", ha="center", fontsize=17, fontweight="bold")
    ax.text(142, top + 3.2, "F ≈ K × (how far it's\npushed off q*)", ha="center",
            fontsize=12.5, color=INK, fontweight="bold", va="bottom", linespacing=1.2)

    # Bottom lane: what comes back.
    bot = 34
    box(ax, 128, bot, 28, 18, "Encoder", "joint angle q\nand speed q̇", color=MEASURED,
        fill=wash(MEASURED, 0.08))
    box(ax, 90, bot, 25, 18, "Current sensor",
        "motor current i\n(× 1.18 or 0.96 =\nthe SDK's \"effort\")", color=MEASURED,
        fill=wash(MEASURED, 0.08))
    arrow(ax, (142, top - 0.5), (142, bot + 18.5), color=INK2, width=2.0)
    arrow(ax, (102.5, top - 0.5), (102.5, bot + 18.5), color=INK2, width=2.0)
    # The encoder feeds the driver's own loop: that's where the spring is.
    arrow(ax, (134, bot + 18.5), (59, top - 0.5), color=MEASURED, width=2.8, rad=0.0)
    ax.text(62, bot + 19.5, "q, q̇ back into the spring law,\ninside the driver",
            ha="center", fontsize=12.5, color=INK, fontweight="bold", va="center")
    # Both readings also go to the Pi over CAN, for our checks and logs.
    arrow(ax, (128, bot + 3), (28.5, bot + 3), color=MEASURED, width=1.8, ls=(0, (6, 4)))
    arrow(ax, (89.5, bot + 8), (28.5, bot + 8), color=MEASURED, width=1.8, ls=(0, (6, 4)))
    ax.text(59, bot + 9.4, "current: CAN 0x251–0x256", ha="center", fontsize=12,
            color=INK2)
    ax.text(59, bot + 0.6, "joint angles: CAN 0x2A5–0x2A7 · speed: 0x251–0x256", ha="center", fontsize=12,
            color=INK2, va="top")
    box(ax, 3, bot - 2, 25, 22, "Raspberry Pi",
        "reads them back to\ncheck for snags,\nestimate force and\nlog every reading",
        color=AXIS)

    # The take-away and the SDK's numbers (left), the opposite approach (right).
    ax.text(4, 25.5, "The spring comes from measuring POSITION.", fontsize=17,
            fontweight="bold", va="top")
    ax.text(4, 20.6, "Current is the loop's output (and, at best, a noisy estimate of force),\n"
            "not its input. Stiffness = how much torque per degree the driver adds.",
            fontsize=14, va="top", linespacing=1.35)
    ax.text(4, 11.2, "JointMitCtrl in piper_sdk 0.6.2: q* ±12.5 rad (16-bit) · q̇* ±45 (12-bit, "
            "units not stated)\nkp 0–500 (12-bit) · kd −5…5 (12-bit) · t_ref 8-bit over ±8 N·m "
            "(≈0.063 N·m steps;\nthe public docstring says ±18). Whether kp is per radian at "
            "the joint or at\nthe motor isn't documented: the first powered test measures it.",
            fontsize=12, color=INK2, va="top", linespacing=1.35)
    box(ax, 98, 2.5, 58, 24.5, "The opposite: admittance control",
        "measure FORCE → work out a motion → command POSITION\n\n"
        "It needs a force/torque sensor at the wrist\n(or torque sensors in the joints).\n"
        "The PiPER has neither, so impedance it is.", color=AXIS, title_size=15,
        body_size=13)
    fig.savefig(path, dpi=100)
    plt.close(fig)


# ---------------------------------------------------------------- 2. measuring stiffness
def find_traces():
    cands = [os.environ.get("WF1_TRACES", ""),
             os.path.join(HERE, "..", "..", "Powder-Doser Workflow 1", "session-20261210",
                          "cycles", "traces"),
             "/tmp/wf1/PiPER Sandbox Scripts/Powder-Doser Workflow 1/session-20261210/cycles/traces"]
    for c in cands:
        if c and os.path.exists(os.path.join(c, "leg0008.csv")):
            return c
    return None


def rebuild_push_csv(folder):
    """The push into the clips from legs 2, 4, 6 and 8 of the 10 Dec cycle test."""
    rows = []
    for leg in (2, 4, 6, 8):
        with open(os.path.join(folder, f"leg{leg:04d}.csv")) as f:
            for r in csv.DictReader(f):
                if r["step"] == "push into the clips":
                    rows.append([leg, r["t_s"]] + [r[f"q{j}_deg"] for j in range(1, 7)]
                                + [r[f"target{j}_deg"] for j in range(1, 7)]
                                + [r[f"j{j}_a"] for j in range(1, 7)])
    os.makedirs(os.path.dirname(DATA), exist_ok=True)
    with open(DATA, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["leg", "t_s"] + [f"q{j}_deg" for j in range(1, 7)]
                   + [f"target{j}_deg" for j in range(1, 7)] + [f"j{j}_a" for j in range(1, 7)])
        w.writerows(rows)


def load_pushes():
    legs = {}
    with open(DATA) as f:
        for r in csv.DictReader(f):
            legs.setdefault(int(r["leg"]), []).append({k: float(v) for k, v in r.items()})
    return legs


def fk_tcp(q_deg, tcp_mm=140.0):
    """The TCP (mm, arm frame): Up_and_Down.fk's flange plus tcp_mm along the tool axis."""
    sys.path.insert(0, os.path.join(HERE, "..", "..", "Arm Control"))
    sys.dont_write_bytecode = True  # leave no __pycache__ in Arm Control
    import Up_and_Down as UD  # noqa: E402
    R, p = UD.fk(q_deg)
    return [p[i] + R[i][2] * tcp_mm for i in range(3)]


def stiffness_measure(path):
    traces = find_traces()
    if traces:
        rebuild_push_csv(traces)
    legs = load_pushes()

    fig = plt.figure(figsize=(16, 10.4), dpi=100)
    gs = fig.add_gridspec(2, 2, width_ratios=[1.0, 1.15], left=0.06, right=0.985, top=0.80,
                          bottom=0.25, wspace=0.22, hspace=0.42)
    fig.text(0.06, 0.965, "How you'd measure the impedance you actually got",
             fontsize=24, fontweight="bold", va="top")
    fig.text(0.06, 0.905, "Left: push the gripper with a known force and read how far it moved "
             "from the encoders. Right: what the motor current saw in a real push.",
             fontsize=14, color=INK2, va="top")

    # (a) The stiffness test: simulated numbers, said so in the panel.
    ax = fig.add_subplot(gs[:, 0])
    rng = np.random.default_rng(7)
    for K, fric, color, name in ((0.3, 0.25, BLUE, "across the auger"),
                                 (2.0, 0.25, ORANGE, "up and down")):
        F_up = np.arange(0.0, 5.01, 0.5)
        F_dn = F_up[::-1]
        # Friction in the joints: the arm moves a little less on the way out than back.
        x_up = np.maximum(F_up - fric, 0) / K + rng.normal(0, 0.05, F_up.size)
        x_dn = np.maximum(F_dn + fric * 0.2, 0) / K + rng.normal(0, 0.05, F_dn.size)
        x_dn[-1] = max(x_dn[-1], fric * 0.3 / K)
        ax.plot(x_up, F_up, "o", ms=9, color=color, mec=SURFACE, mew=1.5, zorder=3)
        ax.plot(x_dn, F_dn, "o", ms=9, color=SURFACE, mec=color, mew=2, zorder=3)
        xs = np.concatenate([x_up, x_dn])
        Fs = np.concatenate([F_up, F_dn])
        k_fit = np.polyfit(xs, Fs, 1)[0]
        xx = np.linspace(0, 5.0 / K * 1.02, 50)
        ax.plot(xx, k_fit * xx, color=color, lw=2, zorder=2, label=f"{name}: K ≈ {k_fit:.2f} N/mm")
        if K < 1:  # a slope triangle on the soft line: K is the rise over the run
            x1, x2 = 8.0, 13.0
            f1, f2 = k_fit * x1, k_fit * x2
            ax.plot([x1, x2, x2], [f1, f1, f2], color=INK2, lw=1.5, zorder=4)
            ax.text((x1 + x2) / 2, f1 - 0.12, f"Δx = {x2 - x1:.1f} mm", ha="center", va="top",
                    fontsize=12.5, color=INK)
            ax.text(x2 + 0.25, (f1 + f2) / 2, f"ΔF = {f2 - f1:.1f} N", ha="left",
                    va="center", fontsize=12.5, color=INK)
            ax.text(x2 + 0.25, f1 - 0.55, "K = ΔF / Δx", ha="left", va="top", fontsize=14,
                    fontweight="bold", color=INK)
    ax.set_xlim(0, 18.5)
    ax.set_ylim(0, 7.2)
    ax.set_xlabel("Deflection from the held pose (mm), from the joint encoders through FK")
    ax.set_ylabel("Force from a luggage scale (N)")
    ax.grid(True, color=GRID, lw=1)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("(a) A stiffness test, SIMULATED (illustrative numbers)", loc="left", pad=12)
    ax.plot([], [], "o", ms=9, color=INK2, mec=SURFACE, mew=1.5, label="pulling out (filled)")
    ax.plot([], [], "o", ms=9, color=SURFACE, mec=INK2, mew=2, label="letting back (open)")
    ax.legend(loc="lower right", fontsize=12.5)
    ax.text(0.4, 7.05, "Hold a pose in MIT mode. Hang weights or pull with a scale, in steps.\n"
            "Encoders read 0.001°, so deflection is measured finely; the gap between\n"
            "filled and open dots is joint friction.", fontsize=12, color=INK2, va="top")

    # (b), (c) J2 and J5 through the push, the 10 Dec cycle test (real data).
    normal = [2, 4, 6]
    t_n = None
    spreads = {}
    for row, (j, jname) in enumerate(((2, "J2, the shoulder"), (5, "J5, the wrist"))):
        ax = fig.add_subplot(gs[row, 1])
        coef = EFFORT_NM_PER_A[j - 1]
        stack = []
        for leg in normal:
            d = legs[leg]
            t = np.array([r["t_s"] for r in d])
            y = np.array([r[f"j{j}_a"] for r in d]) * coef
            ax.plot(t, y, color=BLUE, lw=1.6, alpha=0.9, zorder=2)
            stack.append(y)
            t_n = t
        n = min(len(s) for s in stack)
        spread = np.max([s[:n] for s in stack], axis=0) - np.min([s[:n] for s in stack], axis=0)
        spreads[j] = (float(np.median(spread)), float(np.percentile(spread, 95)))
        d8 = legs[8]
        t8 = np.array([r["t_s"] for r in d8])
        y8 = np.array([r[f"j{j}_a"] for r in d8]) * coef
        ax.plot(t8, y8, color=ORANGE, lw=2.2, zorder=3)
        ax.set_xlim(0, 7.8)
        ax.grid(True, color=GRID, lw=1)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.set_ylabel(f"{jname}\ncurrent × {coef:.2f} (N·m)")
        ax.axhline(0, color=AXIS, lw=1, zorder=1)
        # Two series named where they run (ends well apart), so no legend box.
        up = y8[-1] > 0
        ax.annotate(f"leg 8, onto the clip: {y8[-1]:+.1f} N·m ({d8[-1][f'j{j}_a']:+.2f} A)",
                    (t8[-1], y8[-1]), xytext=(-4, 12 if up else -14), textcoords="offset points",
                    ha="right", va="bottom" if up else "top", fontsize=12, color=INK)
        ax.text(0.15, -3.3 if j == 2 else 0.75, "legs 2, 4, 6: normal pushes", fontsize=12,
                color=INK, va="center")
        if row == 0:
            ax.set_title("(b) What the current saw: real pushes, 10 Dec", loc="left", pad=12)
            ax.set_ylim(-4, 7.5)
        else:
            ax.set_xlabel("Time into the push (s), 50 readings a second")
            ax.set_ylim(-6.4, 1.6)

    # The numbers the notes quote.
    lag8 = max(abs(r[f"q{k}_deg"] - r[f"target{k}_deg"]) for r in legs[8] for k in range(1, 7))
    q_end = [legs[8][-1][f"q{k}_deg"] for k in range(1, 7)]
    try:
        tcp = fk_tcp(q_end)
        r_mm = math.hypot(tcp[0], tcp[1])
    except Exception:  # noqa: BLE001 (only a note)
        r_mm = None
    dj2 = (legs[8][-1]["j2_a"] - np.mean([legs[k][-1]["j2_a"] for k in normal])) \
        * EFFORT_NM_PER_A[1]
    lever = (f", about {abs(dj2) / (r_mm / 1000):.0f} N at the fingers if it all came through "
             f"J2's {r_mm:.0f} mm lever (rough)") if r_mm else ""
    note = "\n".join([
        f"Leg 8: the arm stayed within {lag8:.2f}° of its target through the whole push. "
        "Position control doesn't give way, so only the current shows the crash:",
        f"J2 ended {dj2:+.1f} N·m off the normal pushes{lever}.",
        f"Repeats of the same move agree closely: normal pushes differ by a median "
        f"{spreads[2][0]:.2f} N·m on J2 and {spreads[5][0]:.2f} N·m on J5 (95th percentile "
        f"{spreads[2][1]:.2f} and {spreads[5][1]:.2f}),",
        "so against a recorded baseline of the same move, current catches a change of a few "
        "tenths of a N·m. Without one, gravity, friction and acceleration",
        "must be modelled out first, and models miss by more (PR #23: the URDF over-predicted "
        "J2's current by at least 1.7×). Current catches a crash;",
        "holding a gentle push steady is easier with a spring (MIT mode), which works from "
        "position."])
    fig.text(0.06, 0.02, note, fontsize=12.2, color=INK2, va="bottom", linespacing=1.45)
    fig.savefig(path, dpi=100)
    plt.close(fig)
    return {"lag8_deg": lag8, "dj2_nm": dj2, "r_mm": r_mm, "spread_nm": spreads}


# ---------------------------------------------------------------- 3. what the PiPER measures
SENSING = [
    ("Each joint (×6), from its motor driver", MEASURED, [
        ("Joint angle", "0.001°", "0x2A5–0x2A7 · GetArmJointMsgs"),
        ("Motor speed", "0.001 rad/s", "0x251–0x256 · GetArmHighSpdInfoMsgs"),
        ("Motor current", "0.001 A", "0x251–0x256 · GetArmHighSpdInfoMsgs"),
        ("    → \"effort\" (an estimate)", "current × 1.18125 N·m/A (J1–J3), × 0.95844 (J4–J6)",
         "computed by the SDK (cal_effort)"),
        ("Motor position", "int32 (the SDK's docs say \"rad\")", "0x251–0x256 · GetArmHighSpdInfoMsgs"),
        ("Bus voltage · driver temp · motor temp", "0.1 V · 1 °C · 1 °C",
         "0x261–0x266 · GetArmLowSpdInfoMsgs"),
        ("Bus current", "0.001 A (the 1.5 kg joint motors send 0)",
         "0x261–0x266 · GetArmLowSpdInfoMsgs"),
        ("Driver flags", "voltage low, motor over-temp, driver over-current, driver over-temp,\n"
         "collision protection tripped, driver error, enabled, stall protection tripped",
         "0x261–0x266 · GetArmLowSpdInfoMsgs"),
    ]),
    ("The arm's controller", MEASURED, [
        ("Status", "control mode; E-stop, no IK solution, singularity, target past a limit,\n"
         "joint comms error, brake not released, collision, over-speed in drag-teach,\n"
         "over-temperature; reached the target or not; per-joint limit and comms bits",
         "0x2A1 · GetArmStatus"),
        ("End pose (its own FK)", "X, Y, Z 0.001 mm · RX, RY, RZ 0.001°",
         "0x2A2–0x2A4 · GetArmEndPoseMsgs"),
    ]),
    ("The gripper", MEASURED, [
        ("Opening · effort · status", "0.001 mm · 0.001 N·m (0–5; ~40 N clamp rated) · flags",
         "0x2A8 · GetArmGripperMsgs"),
    ]),
    ("Settings it reports back when asked", AXIS, [
        ("Angle and speed limits, per joint", "0.1° · 0.001 rad/s", "0x473"),
        ("Max acceleration, per joint", "set in 0.01 rad/s² (5 rad/s² = 286°/s² at most);\n"
         "the readback's units are unsure (Workflow 1's LIMITS.md)", "0x47C"),
        ("Collision-protection level, per joint", "0–8 (0 = off)", "0x47B"),
        ("End-effector speed / acceleration params · firmware version", "", "0x478 · 0x4AF"),
    ]),
]
NOT_THERE = ("Joint torque sensors", "A wrist force/torque sensor", "An IMU or accelerometer",
             "Touch or force sensing in the fingers")
CELL_ADDS = ("mpzy's fixed camera (Camera Module 3 Wide), and the AprilTags it reads",
             "The wrist Pi's cameras (HQ Camera + Camera Module 3 Wide, PR #10)")


def piper_sensing(path):
    fig = plt.figure(figsize=(16, 15.2), dpi=100)
    ax = fig.add_axes([0, 0, 1, 1])
    H = 152.0
    ax.set_xlim(0, 160)
    ax.set_ylim(0, H)
    ax.axis("off")
    y = H - 4
    ax.text(4, y, "What the PiPER can measure", fontsize=26, fontweight="bold", va="top")
    y -= 6.2
    ax.text(4, y, "Everything piper_sdk 0.6.2 reads back over CAN. Position, speed and current "
            "are measured; torque and force are not: they're only ever worked out.",
            fontsize=14, color=INK2, va="top")
    y -= 6.5
    cols = (6, 52, 116)
    ax.text(cols[0], y, "What", fontsize=13, color=INK2, fontweight="bold", va="top")
    ax.text(cols[1], y, "Resolution / what's in it", fontsize=13, color=INK2, fontweight="bold",
            va="top")
    ax.text(cols[2], y, "CAN ID · SDK call", fontsize=13, color=INK2, fontweight="bold", va="top")
    y -= 3.2
    ax.plot([4, 156], [y, y], color=AXIS, lw=1)
    y -= 2.0
    for title, color, rows in SENSING:
        ax.add_patch(FancyBboxPatch((4, y - 2.2), 1.6, 2.4, boxstyle="round,pad=0,rounding_size=0.4",
                                    linewidth=0, facecolor=color))
        ax.text(cols[0] + 1.0, y, title, fontsize=16, fontweight="bold", va="top")
        y -= 4.2
        for what, res, where in rows:
            lines = res.count("\n") + 1
            ax.text(cols[0] + 1.0, y, what, fontsize=13.5, va="top")
            ax.text(cols[1], y, res, fontsize=13, va="top", linespacing=1.3)
            ax.text(cols[2], y, where, fontsize=12.5, color=INK2, va="top")
            y -= 2.9 * lines + 1.0
            ax.plot([cols[0] + 1.0, 156], [y + 0.6, y + 0.6], color=GRID, lw=1)
        y -= 1.6
    # Not on the arm.
    ax.text(cols[0] + 1.0, y, "Not on the PiPER at all", fontsize=16, fontweight="bold", va="top")
    y -= 4.4
    for i, what in enumerate(NOT_THERE):
        x = cols[0] + 1.0 + (i % 2) * 70
        yy = y - (i // 2) * 3.4
        ax.text(x, yy, "✕", fontsize=15, color=CRITICAL, fontweight="bold", va="top")
        ax.text(x + 3.0, yy, what, fontsize=14, va="top")
    y -= 7.4
    ax.text(cols[0] + 1.0, y, "So torque and contact force are only ever inferred: from the "
            "current (noisy: gravity, friction, inertia),\nor from how far a known spring is "
            "pushed off its rest point (MIT mode).", fontsize=13.5, va="top", fontweight="bold",
            linespacing=1.35)
    y -= 8.4
    ax.text(cols[0] + 1.0, y, "What our cell adds", fontsize=16, fontweight="bold", va="top")
    y -= 4.2
    for what in CELL_ADDS:
        ax.text(cols[0] + 1.0, y, "+", fontsize=15, color=GOOD, fontweight="bold", va="top")
        ax.text(cols[0] + 4.0, y, what, fontsize=14, va="top")
        y -= 3.4
    y -= 1.0
    ax.text(cols[0] + 1.0, y, "Each feedback stream's live rate is in the SDK's .Hz on every "
            "message; the SDK doesn't document nominal rates.", fontsize=12, color=INK2,
            va="top")
    fig.savefig(path, dpi=100, bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    return y


# ---------------------------------------------------------------- 4. the cartoon
def spring_vs_position(path, fps=12):
    """0.6 mm of depth error, as in the issue's video. Left: a stiff position loop (300 N/mm for
    arm plus surface, illustrative) turns it into 150 N and a protective stop. Right: a 1 N/mm
    spring turns it into 0.6 N. The approach takes 2.5 s, the last 0.6 mm another 2.5 s."""
    from PIL import Image

    err_mm, k_pos, k_imp, f_stop = 0.6, 300.0, 1.0, 150.0
    start_mm, approach_s, press_s, hold_s = 12.0, 2.5, 2.5, 1.5

    def command(t):  # mm above the real surface
        if t <= approach_s:
            return start_mm * (1 - t / approach_s)
        return -err_mm * min((t - approach_s) / press_s, 1.0)

    frames = []
    total = approach_s + press_s + hold_s
    stop_cmd = None
    for i in range(int(total * fps) + 1):
        t = i / fps
        fig = plt.figure(figsize=(8.0, 4.8), dpi=100)
        for col, (name, K) in enumerate((("Position control", k_pos),
                                         ("Impedance (a spring)", k_imp))):
            ax = fig.add_axes([0.03 + col * 0.5, 0.10, 0.27, 0.76])
            axf = fig.add_axes([0.34 + col * 0.5, 0.10, 0.09, 0.64])
            cmd = command(t)
            if col == 0 and stop_cmd is not None:
                cmd = stop_cmd  # the protective stop froze it
            F = K * max(0.0, -cmd)
            stopped = col == 0 and F >= f_stop
            if stopped:
                F = f_stop
                stop_cmd = cmd if stop_cmd is None else stop_cmd
            peg = max(cmd, 0.0)  # the peg can't go into the surface (rigid)
            draw = lambda z: z if z >= 0 else z * 6  # noqa: E731 (the 0.6 mm drawn x6)
            ax.set_xlim(-6, 6)
            ax.set_ylim(-6, 17)
            ax.axis("off")
            ax.add_patch(plt.Rectangle((-6, -6), 12, 6, color="#d9d9d9", lw=0))
            ax.plot([-6, 6], [draw(-err_mm)] * 2, color=INK2, lw=1.5, ls=(0, (6, 4)))
            ax.text(5.8, draw(-err_mm) - 0.4, "where the plan put the surface\n(0.6 mm lower, "
                    "drawn ×6)", fontsize=7.5, color=INK, ha="right", va="top")
            ax.add_patch(plt.Rectangle((-1.2, peg), 2.4, 10, color=BLUE, lw=0))
            if cmd < 0:
                ax.add_patch(plt.Rectangle((-1.2, draw(cmd)), 2.4, 10, fill=False, ec=ORANGE,
                                           lw=1.8, ls=(0, (4, 3))))
            ax.text(0, 16.6, name, ha="center", fontsize=12, fontweight="bold", va="top")
            if stopped:
                ax.text(0, 14.2, "⚠ protective stop: motors fault", ha="center", fontsize=10,
                        fontweight="bold", color=INK, va="top")
            elif cmd < 0:
                ax.text(0, 14.2, f"F = K × error = {K:g} N/mm × {-cmd:.2f} mm", ha="center",
                        fontsize=9.5, color=INK, va="top")
            # Force bar, the same 0-160 N scale on both sides.
            axf.set_xlim(0, 1)
            axf.set_ylim(0, 160)
            axf.bar([0.5], [F], width=0.55, color=CRITICAL if stopped else AQUA)
            axf.axhline(f_stop, color=INK2, lw=1.2, ls=(0, (6, 4)))
            axf.text(0.02, f_stop + 3, "150 N stop", fontsize=7.5, color=INK)
            axf.set_xticks([])
            axf.tick_params(labelsize=8)
            for side in ("top", "right"):
                axf.spines[side].set_visible(False)
            axf.set_title(f"{F:.1f} N", fontsize=11, fontweight="bold", color=INK)
        fig.text(0.5, 0.965, f"The surface is 0.6 mm higher than planned   (t = {t:.1f} s)",
                 ha="center", fontsize=12.5, fontweight="bold", va="top")
        fig.text(0.5, 0.025, "Cartoon (1-D, illustrative numbers): blue = where the peg is, "
                 "orange outline = where it's commanded to be", ha="center", fontsize=8.5,
                 color=INK2)
        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=100)
        plt.close(fig)
        buf.seek(0)
        frames.append(Image.open(buf).convert("P", palette=Image.ADAPTIVE, colors=64))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=int(1000 / fps),
                   loop=0, optimize=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--no-gif", action="store_true")
    args = ap.parse_args()
    impedance_loop(os.path.join(HERE, "impedance_loop.png"))
    info = stiffness_measure(os.path.join(HERE, "stiffness_measure.png"))
    piper_sensing(os.path.join(HERE, "piper_sensing.png"))
    if not args.no_gif:
        spring_vs_position(os.path.join(HERE, "spring_vs_position.gif"))
    print("stiffness_measure numbers:", info)


if __name__ == "__main__":
    main()
