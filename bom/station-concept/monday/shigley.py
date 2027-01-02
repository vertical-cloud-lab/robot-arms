#!/usr/bin/env python3
"""Closed-form checks for the arm-built #193 doser, before Monday's first try (#94). Writes shigley.json.

Every number here is a hand formula from R. G. Budynas and J. K. Nisbett, *Shigley's Mechanical Engineering
Design*, 10th ed. (McGraw-Hill, 2015), named in a comment at the point it is used, with its inputs tagged
"measured" (from the committed STEP/STL, the CAD constants in arm-doser/arm_doser.py and ../animate_station.py, or
a slice preset) or "assumed" (with the reason). The FE in fea/ checks the snaps and the hinge pin against these.

Items:
  1. snaps:        every snap in arm-doser/snaps.json plus this PR's motor clip: bending force and root strain,
                   push on the lead-in with friction, retention, strain against an allowable for printed PLA/PETG.
  2. hinge_pin:    the printed Ø6 PLA pins that replace #193's 2 x M5 x 40, at the servos' stall: bending (three
                   ways the load can share), shear, bearing and contact, the cap's lift, and a rough fatigue look.
  3. press_fits:   the servo pinion's socket on the 25T spline, and the 20T pinion on the NEMA 11's 5 mm D-shaft;
                   the push, what each holds, and the lever press the arm would need.
  4. auger_cap:    the cap's thread as a power screw, the turns and wrist strokes it takes, and a bayonet instead.
  5. gears:        Lewis bending of the printed gears, as context (the redesign doesn't change them).
  6. screws_193:   #193's own screws and nuts: tightening torque, prevailing torque and turns, i.e. what driving
                   them would ask of the arm.

    python shigley.py          # about 2 s; reads arm-doser/snaps.json and the cap/pinion meshes in arm-doser/cad/
"""
from __future__ import annotations

import json
import math
import pathlib

import numpy as np
import trimesh

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent                                   # bom/station-concept
DOSER = ROOT / "arm-doser"
CAD = DOSER / "cad"

SHIGLEY = "Budynas & Nisbett, Shigley's Mechanical Engineering Design, 10th ed. (2015)"

# ============================================================================= shared constants
# Bambu Lab's technical data sheets, printed test bars (as in ../as_printed.py): PLA Basic TDS V3.0, PETG HF TDS V1.0.
# X-Y is along the beads (in a layer), Z across the layers. Tensile modulus and tensile strength, MPa.
MAT = {
    "PLA": dict(name="Bambu PLA Basic", E_xy=2580.0, E_z=2060.0, St_xy=35.0, St_z=31.0, nu=0.35, E_snaps_json=3500.0),
    "PETG": dict(name="Bambu PETG HF", E_xy=1810.0, E_z=1540.0, St_xy=34.0, St_z=23.0, nu=0.35, E_snaps_json=2000.0),
}
STEEL = dict(E=207000.0, nu=0.292)                   # Shigley Table A-5, carbon steel
REPEAT = 0.6                                         # Bayer: ~60 % of the one-time permissible strain for frequent use


def eps_single(m: str) -> float:
    """Permissible strain for one snap (bending along the beads): the TDS tensile strength over its modulus, the
    linear strain at which a printed bar reaches its strength. %"""
    return 100 * MAT[m]["St_xy"] / MAT[m]["E_xy"]


def eps_repeat(m: str) -> float:
    """For a snap that is taken apart and put back (Bayer MaterialScience, 'Snap-Fit Joints for Plastics: A Design
    Guide': for frequent separation use about 60 % of the one-time permissible strain). %"""
    return REPEAT * eps_single(m)


def eps_z(m: str) -> float:
    """Across the layers: TDS Z strength over Z modulus. %"""
    return 100 * MAT[m]["St_z"] / MAT[m]["E_z"]


MU = 0.35                        # printed plastic on printed plastic (snaps.json, clip_press.py); swept below
MUS = (0.2, 0.35, 0.5)
LEAD_IN_DEG = 45.0               # the snaps' lead-ins
PUSH_LIMIT_N = 15.0              # the arm's practical push at the fingertips
GRIP_N = 40.0                    # gripper at effort 5 (piper_sdk units), PR #83 settings.py
SF_TARGET = 2.0
TAU_BARB = 25.0                  # MPa, the README's/snaps.json's barb shear strength, printed PLA and PETG
S_SY = {m: 0.577 * MAT[m]["St_xy"] for m in MAT}   # Sec. 5-5 distortion-energy shear strength, 0.577 S_y (S_y = TDS St)

# servo and gear data used in several items
SERVO_STALL_NM = 1.0             # assumed: MG996R-class, 9.4-11 kg cm (0.92-1.08 N m) at 4.8-6 V; the README's "about 1 N m"
TILT_M = 1.3                     # measured: 14T pinion tip Ø20.8 = m (14 + 2); 28T/14T centre distance 27.3 = m (28 + 14) / 2
PRESSURE_ANGLE = 20.0            # assumed standard
STEPPER_HOLD_NM = 0.10           # assumed: NEMA 11 holding torque about 10 N cm (task brief)
J6_TORQUE_NM = 1.4               # assumed working limit: 1.5 A (the cell's J6 current limit rising/parking, PR #83 LIMITS.md)
                                 # x 0.96 N m/A (piper_sdk 0.6.2 cal_effort torque constant for J4-J6)
J6_DEG_S = 15.0                  # PR #83 settings.py JOINT_DEG_S
J6_WINDOW_DEG = 90.0             # PR #83 settings.py J6_RANGE_DEG (-52, 38)

# slice settings (bambu_slice.py / slice_doser.py, and Studio's "0.20mm Standard @BBL A1M" preset)
SLICE = {
    "A1M 0.20 Standard (every PLA part but the plate and auger)": dict(
        walls=2, outer_line=0.42, inner_line=0.45, top_layers=5, bottom_layers=3, layer=0.2, infill="15 % grid, 45 deg"),
    "plate and auger (powder-doser's settings, DOSER_PLATE)": dict(
        walls=3, outer_line=0.42, inner_line=0.45, top_layers=5, bottom_layers=3, layer=0.2, infill="25 % grid, 45 deg"),
    "PETG parts (bambu_slice.CLIP)": dict(
        walls=3, outer_line=0.42, inner_line=0.45, top_layers=5, bottom_layers=3, layer=0.2, infill="100 % zig-zag"),
}


def wall_t(walls: int, outer=0.42, inner=0.45) -> float:
    return outer + (walls - 1) * inner


def wedge(mu: float, deg: float) -> float:
    """Push per unit of the member's bending force over a lead-in at `deg` from the push direction's normal, with
    friction mu on it: the inclined plane with friction, as in Sec. 8-2's derivation of power-screw torque (a thread
    is a wedge wrapped round a cylinder); the same as Bayer's mating force W = P (mu + tan a) / (1 - mu tan a)."""
    t = math.tan(math.radians(deg))
    return (mu + t) / (1 - mu * t) if mu * t < 1 else float("inf")


def r(x, n=3):
    if isinstance(x, (float, np.floating)):
        return round(float(x), n)
    return x


# ============================================================================= 1. snaps
# arm_doser.py's constants (copied: importing arm_doser needs #193's Onshape cache, PD193_DIR)
SLAB_Z = (2.17, 8.17)
CAP_PRONG_T, CAP_BARB, CAP_W = 1.6, 0.6, 6.0
HOOK_T, HOOK_W, BARB = 1.2, 12.0, 0.7
SERVO_HOOK_T, SERVO_BARB = 1.2, 1.3
STRAP_T, STRAP_W, STRAP_BARB = 1.5, 6.0, 0.7
CLIP_T, CLIP_BARB = 1.2, 0.45
SPIN_R, SPIN_SLOT, SPIN_BARB, STAND_HOLE_R = 3.4, 2.4, 0.4, 3.5
# the motor clip (this PR's, ../animate_station.py and ../clip_press.py), mm
MC = dict(T=1.2, LEG_L=14.0, LEG_W=4.9, A=12.85, SPREAD=0.6, BARB=0.7, BARB_RISE=0.8, BARB_H=1.5,
          THETA_DEG=math.degrees(math.atan2(0.8, 0.7)))

USE = {  # which allowable applies: a snap taken off and put back gets the repeated-use one
    "C-clip, 2 hooks": ("single", "stays on once the plate is built"),
    "servo, 2 hooks": ("single", "stays on; a person releases it to change a servo"),
    "hinge cap, 1 prong": ("repeated", "the README asks to test that the caps come out and go back in (risk 5), and "
                                       "the 2 mm hole is there to push the barb out"),
    "solenoid strap, 2 legs": ("single", "stays on"),
    "collar clip, 2 legs": ("repeated", "tuned on the first doser: the 0, 0.3 and 0.6 mm versions go on and off"),
    "stand pin": ("single", "stays in; the stand is taken apart rarely"),
    "motor clip, 2 legs": ("repeated", "the motor comes out for service; the cycle tests press it many times"),
}
MUST_HOLD = {  # what each member's barb has to hold, N, and where it comes from
    "hinge cap, 1 prong": (80.0, "1.6-2 x the pin's 40 N lift at the servos' stall (README): 64-80 N"),
    "servo, 2 hooks": (22.0, "the case's torque at stall lifts one end against its hook with about 22 N (README)"),
    "C-clip, 2 hooks": (9.0, "pulling the auger out of a clip takes about 18 N (PR #77), about 9 N a hook"),
    "motor clip, 2 legs": (7.3, "clip_press.py's gear-load test: 12.8-14.5 N on the barbs, both legs, doser tilted 30 deg"),
}


def prong_section(r_=SPIN_R, h=SPIN_SLOT / 2):
    """A stand pin's prong: the part of a radius-r circle beyond the split's half-width h (as snap_forces.py).
    Area, I about its centroid (bending across the split), c to the farther face."""
    xs, ys = np.linspace(-r_, r_, 1601), np.linspace(h, r_, 1601)
    X, Y = np.meshgrid(xs, ys)
    inside = X ** 2 + Y ** 2 <= r_ ** 2
    dA = (xs[1] - xs[0]) * (ys[1] - ys[0])
    A = inside.sum() * dA
    yc = (Y * inside).sum() * dA / A
    I = ((Y - yc) ** 2 * inside).sum() * dA
    return A, I, max(yc - h, r_ - yc)


def snap_case(name, mat, t, w, L, delta, n, I=None, c=None, hold_each=None, lead_deg=LEAD_IN_DEG, extra=None,
              source=None):
    """One snap. Shigley Table A-9, cantilever with an end load: y = F L^3 / (3 E I), so the force to bend the member
    delta at its barb is F = 3 E I delta / L^3. Sec. 3-10, sigma = M c / I with M = F L at the root, so the root strain
    is eps = sigma / E = 3 delta c / L^2, independent of E (the snap is displacement-driven)."""
    I = w * t ** 3 / 12 if I is None else I
    c = t / 2 if c is None else c
    eps = 3 * delta * c / L ** 2 * 100
    m = MAT[mat]
    F = 3 * m["E_xy"] * I * delta / L ** 3
    F_json = 3 * m["E_snaps_json"] * I * delta / L ** 3
    use, why = USE.get(name.split(",")[0] if name.startswith("stand pin") else name, USE.get(name, ("single", "")))
    allow = eps_repeat(mat) if use == "repeated" else eps_single(mat)
    margin = allow / eps
    push = {f"mu {mu}": r(n * F * wedge(mu, lead_deg), 2) for mu in MUS}
    out = dict(
        inputs=dict(material=mat, thickness_mm=r(t, 3), width_mm=r(w, 3), length_to_barb_mm=r(L, 3),
                    deflection_mm=r(delta, 3), members=n, I_mm4=r(I, 4), c_mm=r(c, 3), lead_in_deg=r(lead_deg, 2),
                    E_MPa=m["E_xy"], friction=MU),
        source=source or dict(geometry="measured: arm_doser.py constants via snaps.json (snap_forces.py's lengths)",
                              E="assumed: Bambu TDS printed-bar modulus along the beads (the member flexes in its layers)",
                              friction="assumed: 0.35, printed plastic on printed plastic, swept 0.2-0.5"),
        shigley="Table A-9 cantilever with end load (F = 3EI delta / L^3); Sec. 3-10 sigma = Mc/I at the root "
                "(eps = 3 delta c / L^2); push: inclined plane with friction (Sec. 8-2's thread-as-wedge), "
                "W = n F (mu + tan a)/(1 - mu tan a) (Bayer's mating force)",
        result=dict(
            root_strain_pct=r(eps, 3),
            root_stress_MPa=r(m["E_xy"] * eps / 100, 2),
            force_each_N=r(F, 3), force_each_N_at_snaps_json_E=r(F_json, 3),
            push_N=push, push_N_at_snaps_json_E_mu_0_35=r(n * F_json * wedge(MU, lead_deg), 2),
            push_over_15N_at=[k for k, v in push.items() if v > PUSH_LIMIT_N],
            allowable_strain_pct=dict(single=r(eps_single(mat), 3), repeated=r(eps_repeat(mat), 3),
                                      across_layers=r(eps_z(mat), 3)),
            use=use, use_why=why,
            strain_margin=r(margin, 2),
            stress_safety_factor=r(m["St_xy"] / (m["E_xy"] * eps / 100), 2),
        ),
    )
    if hold_each is not None:
        need, need_why = MUST_HOLD.get(name, (None, None))
        out["result"]["holds_each_N"] = r(hold_each, 1)
        out["result"]["holds_how"] = ("barb sheared off at the face it catches behind, at 25 MPa. The catch faces are "
                                      "square (90 deg), steeper than the self-locking angle atan(1/mu) = "
                                      f"{math.degrees(math.atan(1 / MU)):.1f} deg, so a pull can't cam the barb out: "
                                      "it has to shear it")
        if need:
            out["result"]["must_hold_each_N"] = need
            out["result"]["must_hold_why"] = need_why
            out["result"]["hold_safety_factor"] = r(hold_each / need, 2)
    if extra:
        out["result"].update(extra)
    worst_push = max(push.values())
    if eps > allow:
        v = ("fails", f"root strain {eps:.2f} % is over the {use}-use allowable {allow:.2f} % for {mat}")
    elif eps > 0.8 * allow:
        v = ("marginal", f"root strain {eps:.2f} % is {100 * eps / allow:.0f} % of the {use}-use allowable {allow:.2f} %")
    else:
        v = ("ok", f"root strain {eps:.2f} % against {allow:.2f} % ({use} use)")
    if push["mu 0.35"] > PUSH_LIMIT_N:
        v = ("fails", v[1] + f"; push {push['mu 0.35']:.1f} N > 15 N at mu 0.35")
    elif worst_push > PUSH_LIMIT_N:
        v = (v[0] if v[0] != "ok" else "marginal", v[1] + f"; push {worst_push:.1f} N > 15 N if mu reaches 0.5")
    out["verdict"], out["verdict_why"] = v
    return out


PEEL = {  # name: (material, t, w, L, e, overlap): e is the catch's contact (the middle of the barb's overlap) off the
          # member's centre line; overlap is how far the barb reaches over the face it catches behind (arm_doser.py)
    "C-clip, 2 hooks": ("PLA", HOOK_T, HOOK_W, 17.11, HOOK_T / 2 + 0.1 + (BARB - 0.1) / 2, BARB - 0.1),
    "servo, 2 hooks": ("PLA", SERVO_HOOK_T, 6.06, 24.13, SERVO_HOOK_T / 2 + 0.6 + 0.35, 0.7),
    "hinge cap, 1 prong": ("PETG", CAP_PRONG_T, CAP_W, 10.7, CAP_PRONG_T / 2 + 0.1 + (CAP_BARB - 0.1) / 2,
                           CAP_BARB - 0.1),
    "motor clip, 2 legs": ("PETG", MC["T"], MC["LEG_W"], MC["A"], MC["T"] / 2 + 0.1 + MC["SPREAD"] / 2, MC["SPREAD"]),
}


def peel(name: str, P_need: float) -> dict:
    """A square catch can't cam out, but the pull on it is off the member's axis by e, so it bends the member away from
    its catch. The member is in tension: the beam-column counterpart of Shigley's eccentrically loaded column (the
    secant formula, 'Columns with Eccentric Loading'), with cosh in place of cos. Tip deflection under P at offset e:
    y = e (1 - sech kL), k = sqrt(P / EI). With no friction at the catch it lets go when y reaches the overlap. With
    friction mu it holds if mu P can supply the lateral tip force H that keeps the tip still,
    H / P = e k (1 - sech kL) / (kL - tanh kL)  (-> 1.5 e / L for small kL: Table A-9's cantilever with an end moment
    against one with an end load)."""
    mat, t, w, L, e, ov = PEEL[name]
    EI = MAT[mat]["E_xy"] * w * t ** 3 / 12
    if ov >= e:
        P_rel = float("inf")
    else:
        P_rel = (math.acosh(1 / (1 - ov / e)) / L) ** 2 * EI
    k = math.sqrt(P_need / EI)
    x = k * L
    y = e * (1 - 1 / math.cosh(x))
    mu_req = e * k * (1 - 1 / math.cosh(x)) / (x - math.tanh(x))
    return dict(e_mm=r(e, 2), overlap_mm=r(ov, 2), EI_Nmm2=r(EI, 0), load_N=P_need,
                tip_deflection_at_load_frictionless_mm=r(y, 2),
                lets_go_frictionless_at_N=(r(P_rel, 1) if P_rel != float("inf") else "never"),
                friction_needed_to_hold=r(mu_req, 3), friction_assumed=MU,
                holds=bool(P_rel >= P_need or MU >= mu_req),
                shigley="eccentric loading, the secant-formula beam-column in tension (cosh); Table A-9 cantilever "
                        "with end moment and with end load")


def snaps() -> dict:
    js = json.loads((DOSER / "snaps.json").read_text())
    res = {}
    for name, s in js.items():
        if name.startswith("_"):
            continue
        if name.startswith("stand pin"):
            A, I, c = prong_section()
            res[name] = snap_case(name, s["material"], SPIN_R - SPIN_SLOT / 2, None, s["length_mm"],
                                  s["delta_mm"], s["members"], I=I, c=c, hold_each=s.get("holds_each_N"),
                                  extra=dict(prong_area_mm2=r(A, 3), shear_at_joint_N=s.get("shear_at_joint_N"),
                                             note="prong: the segment of the Ø6.8 shank outside the 2.4 mm split; "
                                                  "I and c computed numerically as snap_forces.py does"))
            res[name]["inputs"]["width_mm"] = "segment of Ø6.8 beyond the split"
            res[name]["inputs"]["thickness_mm"] = "2.2 (prong depth, split to the shank's edge)"
            continue
        res[name] = snap_case(name, s["material"], s["thickness_mm"], s["width_mm"], s["length_mm"], s["delta_mm"],
                              s["members"], hold_each=s.get("holds_each_N"))
    # the solenoid strap and the collar clip have no hold number in snaps.json: their barbs' shear, the same way.
    # strap: barb 0.7 deep, 0.9 mm tall at the leg's face (0.2 mm flat catch + 0.7 at 45 deg), 0.8 mm at the
    # flange's edge 0.1 mm out; collar clip: 0.45 deep, 0.6 mm tall at the leg, 0.55 mm at 0.05 mm out
    for name, w, h in (("solenoid strap, 2 legs", STRAP_W, 0.8), ("collar clip, 2 legs", 6.0, 0.55)):
        res[name]["result"]["holds_each_N"] = r(w * h * TAU_BARB, 1)
        res[name]["result"]["holds_how"] = (f"barb sheared at the face it catches behind ({w:g} x {h:g} mm at 25 MPa; "
                                            "measured from arm_doser.py's barb polygons)")
    # this PR's motor clip: the leg is loaded at its barb's working faces, a = 12.85 mm below the root; the barb's
    # underside is at 48.8 deg (0.8 rise over 0.7), and the wall's top has a 45 deg lead-in
    mc = snap_case("motor clip, 2 legs", "PETG", MC["T"], MC["LEG_W"], MC["A"], MC["SPREAD"], 2,
                   hold_each=MC["LEG_W"] * (MC["BARB_RISE"] + MC["BARB_H"]) * TAU_BARB,
                   lead_deg=MC["THETA_DEG"],
                   source=dict(geometry="measured: animate_station.py / clip_press.py constants (leg 14 x 1.2 x 4.9 mm, "
                                        "contact a = 12.85 mm, spread 0.6 mm, barb underside 48.8 deg)",
                               E="assumed: Bambu TDS PETG HF along the beads",
                               friction="assumed: 0.35, swept 0.2-0.5"),
                   extra=dict(
                       comparison=dict(
                           clip_press_mujoco_peak_press_N={"mu 0.2": 3.23, "mu 0.35": 4.6, "mu 0.5": 6.88,
                                                           "E": "2.0 GPa, rigid bar on a sprung hinge"},
                           as_printed_voxel_FE=dict(
                               stiffness_at_barb_N_per_mm={"solid CAD, E 2.0 GPa": 1.76,
                                                           "as sliced, 3 walls 100 %": 1.433,
                                                           "formula, solid, E 2.0 GPa": 1.995},
                               force_at_0_6_mm_N={"solid CAD": 1.056, "as sliced": 0.86},
                               peak_strain_near_root_pct={"solid CAD": 0.836, "as sliced": 0.588},
                               nominal_strain_0_4_to_1_2_mm_below_root_pct={"solid CAD": 0.523, "as sliced": 0.514},
                               source="../fea/as_printed.json"),
                           note="the formula's root strain (load at a = 12.85 mm, root rigid) is an upper bound on the "
                                "nominal strain; the voxel FE puts the leg's root rotation and its beads in, and finds "
                                "0.51 % nominal, 0.59 % peak as sliced"),
                       barb_shear_area_mm2=r(MC["LEG_W"] * (MC["BARB_RISE"] + MC["BARB_H"]), 2)))
    res["motor clip, 2 legs"] = mc
    for name in PEEL:
        need = MUST_HOLD[name][0]
        pr = peel(name, need)
        if name == "motor clip, 2 legs":
            pr["compare"] = ("clip_press.py's frictionless pull let go at 24.3 N for both legs (rigid-bar legs, 0.15 mm "
                             f"barb-tip radius); this formula gives {2 * pr['lets_go_frictionless_at_N']:.0f} N for both")
        res[name]["result"]["peel_under_its_load"] = pr
        if not pr["holds"]:
            res[name]["verdict"] = "fails"
            res[name]["verdict_why"] += f"; the off-axis pull bends it off its catch at {pr['lets_go_frictionless_at_N']} N"
        elif pr["lets_go_frictionless_at_N"] != "never" and pr["lets_go_frictionless_at_N"] < need:
            res[name]["verdict_why"] += (f"; holds its {need:g} N only by friction at the catch (needs mu > "
                                         f"{pr['friction_needed_to_hold']:.2f}); frictionless it would bend off its catch "
                                         f"at {pr['lets_go_frictionless_at_N']} N")
    # options for the hinge cap's prong (repeated use: 1.13 % in PETG), each keeping the 80 N it must hold
    opts = {}
    for t, L, b in ((1.6, 10.7, 0.6), (1.6, 11.7, 0.6), (1.6, 12.7, 0.6), (1.4, 10.7, 0.6), (1.6, 10.7, 0.5),
                    (1.8, 12.7, 0.6)):
        delta = b                                          # snaps.json bends it the barb's full depth
        eps = 1.5 * t * delta / L ** 2 * 100
        F = 3 * MAT["PETG"]["E_xy"] * (CAP_W * t ** 3 / 12) * delta / L ** 3
        PEEL["_opt"] = ("PETG", t, CAP_W, L, t / 2 + 0.1 + (b - 0.1) / 2, b - 0.1)
        pr = peel("_opt", 80.0)
        opts[f"t {t} mm, free length {L} mm, barb {b} mm"] = dict(
            strain_pct=r(eps, 2), within_repeated=bool(eps <= eps_repeat("PETG")),
            push_N_mu_0_35=r(F * wedge(MU, LEAD_IN_DEG), 1), push_N_mu_0_5=r(F * wedge(0.5, LEAD_IN_DEG), 1),
            frictionless_release_N=pr["lets_go_frictionless_at_N"], friction_needed_at_80N=pr["friction_needed_to_hold"],
            barb_shear_hold_N=r(CAP_W * (0.5 + b) * TAU_BARB, 0))     # the barb's height at the pocket's face: 0.5 + b
    PEEL.pop("_opt")
    res["hinge cap, 1 prong"]["result"]["options"] = dict(
        cases=opts,
        how="Table A-9 / Sec. 3-10 as above; the free length grows by deepening the cap's cavity (it now stops 7.5 mm "
            "over the tower's top); the barb's shear area scales with its height (1.1 mm now: 165 N)",
        pick="free length 11.7 mm (cavity 1 mm deeper) brings the strain to 1.05 % (repeated use) and the push to "
             "~8.7 N at mu 0.35, keeping the barb; 12.7 mm gives 0.89 %")
    summary = {k: dict(strain_pct=v["result"]["root_strain_pct"], allowable_pct=(
        v["result"]["allowable_strain_pct"]["repeated" if v["result"]["use"] == "repeated" else "single"]),
        use=v["result"]["use"], push_mu_0_35_N=v["result"]["push_N"]["mu 0.35"],
        push_mu_0_5_N=v["result"]["push_N"]["mu 0.5"], verdict=v["verdict"]) for k, v in res.items()}
    return dict(summary=summary, cases=res,
                note="Strain is set by the geometry (displacement-driven), so the TDS modulus only changes the forces: "
                     "PLA's printed-bar 2580 MPa is 0.74 x snaps.json's 3500, PETG HF's 1810 is 0.905 x 2000. "
                     "delta is the barb's full depth (snaps.json's choice), which overstates the bend by the 0.05-0.1 mm "
                     "clearance where a barb passes a flat face. Root fillets are not drawn (sharp roots): a real root "
                     "strain concentration of 1.5-2 x is expected at a sharp inside corner, which the FE shows.")


# ============================================================================= 2. hinge pins
PIN_R, PIN_FLAT = 3.0, 2.55
GEARS = {"left": (-70.34, -58.04), "right": (25.56, 37.86)}
TOWERS = {"left": (-57.6, -45.3), "right": (12.8, 24.8)}        # right tower's inner face comes in 0.3 mm (12.5 -> 12.8)
KNUCKLES = {"left": (-44.84, -32.34), "right": (-0.14, 12.36)}


def pin_section(R=PIN_R, flat=PIN_FLAT, walls=None, top=1.0, bottom=0.6, step=0.005):
    """The pin's cross-section (y across, z up; axis at 0), a circle with a flat at z = -flat. walls=None: solid.
    Otherwise the as-printed section with the core left out: only what's within `walls` mm (horizontally) of the
    outline in its own layer, `top` mm under an upward-facing surface or `bottom` mm over a downward-facing one carries
    load (the plate prints flat, so the pin lies along x, every layer a strip along it; the 25 % grid's +-45 deg lines
    add next to nothing along x). Returns A, z_c, I about the horizontal axis (vertical loads), I about the vertical
    axis (horizontal loads), and the grid for stress evaluation."""
    ys = np.arange(-R, R + step, step)
    zs = np.arange(-flat, R + step, step)
    Y, Z = np.meshgrid(ys, zs)
    inside = (Y ** 2 + Z ** 2 <= R ** 2) & (Z >= -flat)
    if walls is not None:
        half = np.sqrt(np.clip(R ** 2 - Z ** 2, 0, None))              # the layer's half-width at this z
        z_top = np.sqrt(np.clip(R ** 2 - Y ** 2, 0, None))
        z_bot = np.maximum(-np.sqrt(np.clip(R ** 2 - Y ** 2, 0, None)), -flat)
        keep = (np.abs(Y) >= half - walls) | (Z >= z_top - top) | (Z <= z_bot + bottom)
        inside &= keep
    dA = step * step
    A = inside.sum() * dA
    zc = (Z * inside).sum() * dA / A
    I_h = (((Z - zc) ** 2) * inside).sum() * dA
    I_v = ((Y ** 2) * inside).sum() * dA
    return dict(A=A, zc=zc, I_h=I_h, I_v=I_v, Y=Y[inside], Z=Z[inside])


def max_bending(sec, M_h, M_v):
    """Largest |sigma| over the section for bending moments M_h (from a vertical load, about the horizontal axis) and
    M_v (from a horizontal load, about the vertical axis). Sec. 3-10, sigma = Mc/I in each plane; the section is
    symmetric about its vertical axis, so I_yz = 0 and the two add point by point."""
    s = M_h * (sec["Z"] - sec["zc"]) / sec["I_h"] + M_v * sec["Y"] / sec["I_v"]
    return float(np.abs(s).max())


def hinge_pin() -> dict:
    m = MAT["PLA"]
    r_pinion = TILT_M * 14 / 2                                      # 9.1 mm
    Wt = SERVO_STALL_NM * 1000 / r_pinion                          # N, horizontal: the pinion is right under the hinge
    Wr = Wt * math.tan(math.radians(PRESSURE_ANGLE))               # N, vertical, lifts the pin
    W = math.hypot(Wt, Wr)
    sol = pin_section()
    wt = wall_t(3)                                                 # 3 walls: 0.42 + 2 x 0.45 = 1.32 mm
    asp = pin_section(walls=wt)
    geo = {}
    for side in ("left", "right"):
        g0, g1 = GEARS[side]
        t0, t1 = TOWERS[side]
        k0, k1 = KNUCKLES[side]
        if side == "left":
            gap_g, gap_k = t0 - g1, k0 - t1
        else:
            gap_g, gap_k = g0 - t1, t0 - k1
        geo[side] = dict(gear_mm=r(g1 - g0, 2), tower_mm=r(t1 - t0, 2), knuckle_mm=r(k1 - k0, 2),
                         gap_gear_tower_mm=r(gap_g, 2), gap_tower_knuckle_mm=r(gap_k, 2))
    # the worse side for an overhung gear: the right, its gear 0.76 mm off its tower (left 0.44)
    a, b = geo["right"]["gear_mm"], geo["right"]["tower_mm"]
    g, gk = geo["right"]["gap_gear_tower_mm"], geo["right"]["gap_tower_knuckle_mm"]
    L_ff = g + b + gk

    def models(F):
        # Table A-9 cantilever with end load: all of the gear's load goes into the pin's gear end; the pin is built in
        # at the tower's face (the tower's seat carries it), M = F (a/2 + gap)
        # Clevis (knuckle) pin, Sec. 3-2 statics with uniformly distributed bearing loads: the tower pushes F over b
        # in the middle, the gear and the knuckle each take F/2 over their lengths, M = F/2 (a/2 + g) + F b / 8
        # Table A-9 fixed supports with a uniform load: gear and knuckle held rigidly by a rigid plate, M = F L / 12
        return {"cantilever (all through the gear end)": (F * (a / 2 + g), F),
                "clevis pin (gear and knuckle share it)": (F / 2 * (a / 2 + g) + F * b / 8, F / 2),
                "fixed-fixed (rigid plate)": (F * L_ff / 12, F / 2)}

    cases = {}
    for label, (Fh, Fv) in {"stall, resultant (110 N horizontal + 40 N up)": (Wt, Wr),
                            "stall, lift only (the README's 40 N)": (0.0, Wr),
                            "stall, horizontal only (110 N)": (Wt, 0.0)}.items():
        F = math.hypot(Fh, Fv)
        row = {}
        for mname, (M, V) in models(F).items():
            Mh, Mv = M * Fv / F, M * Fh / F
            s_sol = max_bending(sol, Mh, Mv)
            s_asp = max_bending(asp, Mh, Mv)
            tau = 4 * V / (3 * sol["A"])                          # Sec. 3-11 / Table 3-2, round section 4V/3A
            sf = m["St_xy"] / s_asp
            # the pin size that gives SF 2 in this model (sigma ~ 1/d^3, the flat scaled with it)
            d_req = 2 * PIN_R * (SF_TARGET * s_asp / m["St_xy"]) ** (1 / 3)
            row[mname] = dict(M_Nmm=r(M, 1), sigma_solid_MPa=r(s_sol, 2), sigma_as_printed_walls_only_MPa=r(s_asp, 2),
                              shear_MPa=r(tau, 2), shear_SF=r(S_SY["PLA"] / tau, 2), bending_SF=r(sf, 2),
                              diameter_for_SF2_mm=r(max(d_req, 0.0), 2))
        cases[label] = dict(F_N=r(F, 1), **row)
    # bearing and contact (Sec. 3-19, two cylinders: half-width b = sqrt(2F/(pi l) (sum (1-nu^2)/E) / (1/d1 + 1/d2)),
    # p_max = 2F/(pi b l)). Horizontal load: the pin on the seat's straight side wall (a flat, 1/d2 = 0), PLA on PLA.
    # Lift: the pin on the cap's flat tongue and prong ends (PETG), over the cap's 6 mm width.
    def hertz(F, l, d1, d2_inv, E1, E2, nu=0.35):
        k = (1 - nu ** 2) / E1 + (1 - nu ** 2) / E2
        bh = math.sqrt(2 * F / (math.pi * l) * k / (1 / d1 + d2_inv))
        return bh, 2 * F / (math.pi * bh * l)
    bh_h, p_h = hertz(Wt, b, 6.0, 0.0, m["E_xy"], m["E_xy"])
    bh_u, p_u = hertz(W, b, 6.0, -1 / 6.2, m["E_xy"], m["E_xy"])
    bh_c, p_c = hertz(Wr, 6.0, 6.0, 0.0, m["E_xy"], MAT["PETG"]["E_xy"])
    bearing = dict(
        projected_MPa=r(W / (2 * PIN_R * b), 2),
        hertz_on_side_wall=dict(F_N=r(Wt, 1), half_width_mm=r(bh_h, 3), p_max_MPa=r(p_h, 1)),
        hertz_in_U_seat_6_2=dict(F_N=r(W, 1), half_width_mm=r(bh_u, 3), p_max_MPa=r(p_u, 1)),
        hertz_on_cap_PETG=dict(F_N=r(Wr, 1), half_width_mm=r(bh_c, 3), p_max_MPa=r(p_c, 1)),
        note=f"contact pressures are compressive and local; printed PLA's compressive yield is assumed at least its "
             f"35 MPa tensile strength, so the side wall's {p_h:.0f} MPa peak at stall is about at yield: expect the seat "
             f"to bed in by a few microns at the first stall, and look for wear (README risk 4). The average bearing "
             f"pressure, {W / (2 * PIN_R * b):.1f} MPa, is low.")
    # seat friction twists the pin: T = mu N r
    T_fric = MU * W * PIN_R
    tau_t = 16 * T_fric / (math.pi * (2 * PIN_R) ** 3)            # Sec. 3-12, solid round, 16 T / (pi d^3)
    # fatigue (rough). Sec. 6-12/6-13 modified Goodman, 1/n = sa/Se + sm/Sut, with assumed polymer data (Shigley's
    # Marin factors are for metals): Se assumed 25 % of the TDS strength at 1e6 cycles, the middle of the printed-PLA
    # bending-fatigue range reported (about 20-35 % of UTS). S-N assumed log-linear from (1 cycle, Sut) to (1e6, Se).
    Sut = m["St_xy"]
    Se = 0.25 * Sut

    def goodman(smax):
        sa = sm = smax / 2                                         # one-sided: 0 -> smax -> 0 each cycle
        n = 1 / (sa / Se + sm / Sut)
        sar = sa / (1 - sm / Sut) if sm < Sut else float("inf")    # equivalent fully reversed amplitude (Goodman)
        logN = 6 * (1 - sar / Sut) / (1 - Se / Sut) if sar < Sut else 0.0
        return n, (float("inf") if sar <= Se else 10 ** logN)
    # operating load per pin: the loaded plate (plate, stepper, auger, tapper: about 0.6 kg assumed) hanging on two pins,
    # plus holding a 400 N mm moment about the hinge (assumed: about 10 % of the two servos' stall; the bare plate's own
    # is 73 N mm, README) through the 28T gears (pitch radius 18.2 mm)
    w_op = 0.6 * 9.81 / 2
    Wt_op = 400 / 2 / (TILT_M * 28 / 2)
    Fv_op = w_op + Wt_op * math.tan(math.radians(PRESSURE_ANGLE))    # upper bound: weight and lift taken together
    F_op = math.hypot(Wt_op, Fv_op)
    fat = {}
    for mname, (M, _) in models(F_op).items():
        s = max_bending(asp, M * Fv_op / F_op, M * Wt_op / F_op)
        n, N = goodman(s)
        fat.setdefault("tilting, operating load", {})[mname] = dict(F_N=r(F_op, 1), sigma_max_MPa=r(s, 2),
                                                                    goodman_n=r(n, 2), cycles="infinite" if N == float("inf") else f"{N:.2g}")
    for mname, (M, _) in models(W).items():
        s = max_bending(asp, M * Wr / W, M * Wt / W)
        n, N = goodman(s)
        fat.setdefault("each stall (servo driven past a stop, 0 -> 117 N)", {})[mname] = dict(
            F_N=r(W, 1), sigma_max_MPa=r(s, 2), goodman_n=r(n, 2),
            cycles=("fails on the first stall" if s >= Sut else ("infinite" if N == float("inf") else f"{N:.2g}")))
    alts = {}
    for d_, mat_, S_ in ((6.0, "PLA as printed (walls only)", m["St_xy"]), (7.0, "PLA as printed (walls only)", m["St_xy"]),
                         (8.0, "PLA as printed (walls only)", m["St_xy"]), (6.0, "steel dowel (S_y 400 MPa, assumed)", 400.0)):
        R_ = d_ / 2
        sec_ = pin_section(R=R_, flat=PIN_FLAT / PIN_R * R_, walls=(wt if "PLA" in mat_ else None))
        row = {}
        for mname, (M, V) in models(W).items():
            sg = max_bending(sec_, M * Wr / W, M * Wt / W)
            row[mname] = dict(sigma_MPa=r(sg, 1), SF=r(S_ / sg, 2))
        alts[f"Ø{d_:g} {mat_}"] = row
    st = cases["stall, resultant (110 N horizontal + 40 N up)"]
    worst = st["cantilever (all through the gear end)"]
    clev = st["clevis pin (gear and knuckle share it)"]
    ff = st["fixed-fixed (rigid plate)"]
    return dict(
        inputs=dict(pin_diameter_mm=2 * PIN_R, flat_below_axis_mm=PIN_FLAT, lengths_mm=geo,
                    servo_stall_Nm=SERVO_STALL_NM, pinion="14T, module 1.3, pitch radius 9.1 mm",
                    pressure_angle_deg=PRESSURE_ANGLE, slice="3 walls (1.32 mm), 25 % grid, top 5 / bottom 3 layers",
                    material="PLA (Bambu PLA Basic), bending along the beads: St 35 MPa"),
        source=dict(geometry="measured: arm_doser.py PIN_R, PIN_FLAT, GEARS, TOWERS, KNUCKLES (the right tower's face "
                             "moved in 0.3 mm)",
                    module="measured: servo-pinion-arm.stl tip Ø20.8 (14T) and the 27.3 mm centre distance",
                    stall="assumed: about 1 N m per servo (README; MG996R-class)",
                    slice="measured: bambu_slice.DOSER_PLATE and Studio's A1M 0.20 Standard preset"),
        shigley="Sec. 13-14 force analysis of spur gearing, W_t = T/r and W_r = W_t tan(phi); "
                "Sec. 3-10 sigma = Mc/I with M from Table A-9 (cantilever end load; fixed supports, uniform load) "
                "and the clevis-pin statics of Sec. 3-2; Sec. 3-11 Table 3-2 tau = 4V/3A; Sec. 3-19 cylindrical "
                "contact; Sec. 3-12 torsion; Sec. 6-12 modified Goodman",
        gear_forces_at_stall=dict(W_t_horizontal_N=r(Wt, 1), W_r_lift_N=r(Wr, 1), resultant_N=r(W, 1),
                                  note="the pinion is directly under the hinge (27.22 mm, 0.44 mm off vertical), so W_t "
                                       "is horizontal: the seat's side walls take it. The README's 40 N is only W_r, the "
                                       "lift the cap holds; the pin itself carries the 117 N resultant"),
        section=dict(solid=dict(A_mm2=r(sol["A"], 3), centroid_above_axis_mm=r(sol["zc"], 3), I_h_mm4=r(sol["I_h"], 3),
                                I_v_mm4=r(sol["I_v"], 3)),
                     as_printed_walls_only=dict(A_mm2=r(asp["A"], 3), centroid_above_axis_mm=r(asp["zc"], 3),
                                                I_h_mm4=r(asp["I_h"], 3), I_v_mm4=r(asp["I_v"], 3),
                                                I_ratio_to_solid=dict(h=r(asp["I_h"] / sol["I_h"], 3),
                                                                      v=r(asp["I_v"] / sol["I_v"], 3)))),
        result=dict(bending=cases, alternatives_at_stall=alts,
                    alternatives_note=("a bigger printed pin needs a wider seat (6.2 -> d + 0.2), a re-sized cap and the "
                                       "gear's and knuckle's bores; the tower head is ~Ø17.8, so Ø8 leaves ~4.8 mm walls. "
                                       "A steel dowel pressed into the plate is the build plan's own first idea "
                                       "(full-build-plan.md, the hinge row)"),
                    bearing=bearing,
                    seat_friction_torsion=dict(T_Nmm=r(T_fric, 1), tau_MPa=r(tau_t, 2)),
                    fatigue=fat,
                    fatigue_assumptions=dict(Se_MPa=r(Se, 2), Sut_MPa=Sut, SN="log-linear, (1, Sut) to (1e6, Se)",
                                             operating_load=("0.6 kg on the plate over two pins and a 400 N mm holding "
                                                             "moment (assumed; the bare plate's own moment is 73 N mm)")),
                    servos_fighting=dict(
                        what="if the two pinions are pressed out of phase, the two servos hold the plate at different "
                             "angles and both sit at stall: each pin carries the 117 N resultant continuously, in "
                             "opposite directions, and the plate twists",
                        sigma_MPa={k: v["sigma_as_printed_walls_only_MPa"] for k, v in st.items() if isinstance(v, dict)},
                        creep_note="assumed: printed PLA carries roughly 40 % of its strength (about 14 MPa) for "
                                   "1000 h at room temperature; above that it creeps to rupture. Only the rigid-plate "
                                   "model stays under it")),
        safety_factor=dict(cantilever=worst["bending_SF"], clevis=clev["bending_SF"], fixed_fixed=ff["bending_SF"]),
        verdict="fails" if clev["bending_SF"] < SF_TARGET else "ok",
        verdict_why=(f"at stall the pin's 117 N gives {worst['sigma_as_printed_walls_only_MPa']:.0f} MPa (cantilever), "
                     f"{clev['sigma_as_printed_walls_only_MPa']:.0f} MPa (clevis) or "
                     f"{ff['sigma_as_printed_walls_only_MPa']:.0f} MPa (rigid plate) in the walls, against 35 MPa: "
                     f"SF {worst['bending_SF']:.2f} / {clev['bending_SF']:.2f} / {ff['bending_SF']:.2f}. The FE decides "
                     f"which sharing is right; for SF 2 in the clevis model the pin needs Ø{clev['diameter_for_SF2_mm']:.1f}, "
                     f"in the cantilever model Ø{worst['diameter_for_SF2_mm']:.1f}. Steel M5 shanks (#193) had SF > 20"),
    )


# ============================================================================= 3. press fits
def lame_p(delta_r, R, ro_hub, E_hub, nu_hub, E_sh=STEEL["E"], nu_sh=STEEL["nu"], ri_sh=0.0):
    """Sec. 3-16, press and shrink fits: the interface pressure for a hub (outer radius ro_hub) on a shaft (inner
    radius ri_sh) of different materials, radial interference delta_r at nominal radius R:
    p = delta / { R/E_o [(ro^2 + R^2)/(ro^2 - R^2) + nu_o] + R/E_i [(R^2 + ri^2)/(R^2 - ri^2) - nu_i] }."""
    ko = R / E_hub * ((ro_hub ** 2 + R ** 2) / (ro_hub ** 2 - R ** 2) + nu_hub)
    ki = R / E_sh * ((R ** 2 + ri_sh ** 2) / (R ** 2 - ri_sh ** 2) - nu_sh)
    return delta_r / (ko + ki)


def hub_yield_p(R, ro, Sy):
    """First yield at the hub's bore (Tresca; Lame's hoop stress at the bore, Sec. 3-14/3-16):
    sigma_t - sigma_r = p (ro^2 + R^2)/(ro^2 - R^2) + p = Sy -> p_y = Sy (ro^2 - R^2) / (2 ro^2).
    And the pressure at which the whole hub is plastic, p_c = Sy ln(ro / R) (thick cylinder, Tresca), the most it holds."""
    return Sy * (ro ** 2 - R ** 2) / (2 * ro ** 2), Sy * math.log(ro / R)


def press_fits() -> dict:
    pla = MAT["PLA"]
    Sy = pla["St_xy"]          # printed PLA is nearly linear to its strength: its tensile strength is used as yield
    # ---------------- (a) the servo pinion's socket on the servo's 25T spline
    # measured on servo-pinion-arm.stl: socket r 2.80 for 4.7 mm (+ 0.5 mm 45 deg lead-in), M3 hole r 1.70 through,
    # root circle r 7.475 (14T m 1.3), tip r 10.4, face 12.3 mm
    R, L_s, ro = 2.8, 4.7, 7.475
    OD, root_d, z_sp = 5.9, 5.4, 25        # assumed: MG996R-type 25T spline (measure one)
    h = (OD - 2 * R) / 2                   # radial tooth engagement into the PLA, 0.15 mm
    p_el = lame_p(h, R, ro, pla["E_xy"], pla["nu"])
    p_y, p_pl = hub_yield_p(R, ro, Sy)
    A_bore = math.pi * 2 * R * L_s
    F_fric = {f"mu {mu}": (r(mu * p_y * A_bore * 0.5, 0), r(mu * p_y * A_bore, 0)) for mu in MUS}
    # ploughing 25 grooves 0.15 mm deep (90 deg serrations: 0.0225 mm2 each) at a flow pressure ~3 Sy (assumed,
    # indentation hardness of a ductile polymer)
    F_plough = z_sp * 0.5 * (2 * h) * h * 3 * Sy
    F_lo = F_plough + MU * p_y * A_bore * 0.5
    F_hi = F_plough + MU * p_y * A_bore
    T_need = SERVO_STALL_NM * 1000
    # torque: friction (Sec. 7-8, T = (pi/2) f p l d^2), and the broached teeth: shear of the PLA left between the
    # grooves on the spline's tip cylinder (half of it, Sec. 5-5 shear strength 0.577 Sy) and flank bearing on the
    # 25 x 0.15 mm x 4.7 mm engaged faces at the pitch radius
    T_fric = math.pi / 2 * MU * p_y * L_s * (2 * R) ** 2
    T_shear = S_SY["PLA"] * (math.pi * OD * L_s * 0.5) * OD / 2
    A_flank = z_sp * h * L_s
    sig_flank = T_need / ((R + h / 2) * A_flank)
    servo = dict(
        inputs=dict(socket_d_mm=2 * R, socket_depth_mm=L_s, hub_outer_r_mm=ro, spline_teeth=z_sp,
                    spline_OD_mm=OD, spline_root_d_mm=root_d, radial_engagement_mm=r(h, 3), friction=MU),
        source=dict(socket="measured: servo-pinion-arm.stl sections (r 2.80 to 4.7 mm deep, then the Ø3.4 M3 hole)",
                    hub="measured: root circle r 7.475 (teeth add little hoop stiffness)",
                    spline="assumed: MG996R-type 25T, OD 5.9, root 5.4 mm; measure one before Monday",
                    flow_pressure="assumed: 3 x Sy to plough a groove (indentation hardness)"),
        shigley="Sec. 3-16 interface pressure; Sec. 3-14 Lame hoop stress for the yield cap; Sec. 7-8 F = pi f p l d "
                "and T = (pi/2) f p l d^2; Sec. 5-5 S_sy = 0.577 S_y",
        result=dict(
            elastic_pressure_if_smooth_MPa=r(p_el, 1),
            bore_first_yield_pressure_MPa=r(p_y, 1), fully_plastic_pressure_MPa=r(p_pl, 1),
            hoop_strain_at_bore_pct=r(100 * h / R, 2),
            push_N=dict(plough_25_grooves=r(F_plough, 0), friction_at_first_yield_half_to_full_bore=F_fric,
                        estimate_mu_0_35=[r(F_lo, 0), r(F_hi, 0)]),
            torque_holds_Nm=dict(friction_at_first_yield=r(T_fric / 1000, 2), broached_teeth_shear=r(T_shear / 1000, 2)),
            flank_bearing_at_stall_MPa=r(sig_flank, 1), flank_bearing_SF=r(Sy / sig_flank, 2),
            torque_needed_Nm=SERVO_STALL_NM,
            with_OD_5_8=dict(engagement_mm=0.1, flank_bearing_MPa=r(T_need / ((R + 0.05) * z_sp * 0.1 * L_s), 1)),
            with_OD_6_0=dict(engagement_mm=0.2, flank_bearing_MPa=r(T_need / ((R + 0.1) * z_sp * 0.2 * L_s), 1)),
            arm_can_push=bool(F_lo <= PUSH_LIMIT_N),
            lever_ratio_needed=[math.ceil(F_lo / PUSH_LIMIT_N), math.ceil(F_hi / PUSH_LIMIT_N)]),
        verdict="fails",
        verdict_why=(f"the push is about {F_lo:.0f}-{F_hi:.0f} N (hoop strain {100 * h / R:.1f} % at the bore: the PLA "
                     f"yields and the spline ploughs its own grooves), {F_lo / PUSH_LIMIT_N:.0f}-{F_hi / PUSH_LIMIT_N:.0f} x the arm's 15 N. It holds stall by its "
                     f"broached teeth (shear {T_shear / 1000:.1f} N m), but the flanks bear {sig_flank:.0f} MPa at "
                     f"stall, SF {Sy / sig_flank:.1f} with 0.15 mm engagement. A person presses it while centring the "
                     f"servo (they hold the tester anyway), or a {math.ceil(F_lo / PUSH_LIMIT_N)}-{math.ceil(F_hi / PUSH_LIMIT_N)}:1 press"),
    )
    # ---------------- (b) the 20T pinion on the NEMA 11's 5 mm D-shaft
    # measured on stepper-pinion-20t-arm.stl: D-bore Ø5.2 with its flat 2.1 mm from the axis (0.5 mm 45 deg lead-ins
    # both ends), teeth z 0-9.9 (root Ø17.5, module 1.0), hub Ø9.0 z 9.9-16.1
    Rs, flat_s = 2.5, 2.0                 # assumed: NEMA 11 5 mm shaft, flat 0.5 mm deep (4.5 across)
    zones = {"teeth (root Ø17.5)": (9.9, 8.75), "hub (Ø9.0)": (6.2, 4.5)}
    frac = 1 - 2 * math.acos(flat_s / Rs) / (2 * math.pi)        # round part of the shaft that touches: 0.795
    rows = []
    for dd in (0.0, 0.01, 0.02, 0.03, 0.05, 0.1, 0.15, 0.2):
        row = dict(diametral_interference_mm=dd, hoop_strain_at_bore_pct=r(100 * dd / 2 / Rs, 2))
        F_tot = T_tot = 0.0
        for zn, (lz, roz) in zones.items():
            pe = lame_p(dd / 2, Rs, roz, pla["E_xy"], pla["nu"])
            py, pc = hub_yield_p(Rs, roz, Sy)
            p = min(pe, py)
            F = MU * p * math.pi * 2 * Rs * lz * frac
            T = math.pi / 2 * MU * p * lz * (2 * Rs) ** 2 * frac
            row[zn] = dict(p_MPa=r(p, 1), p_elastic_MPa=r(pe, 1), yielded=bool(pe > py), push_N=r(F, 1))
            F_tot += F
            T_tot += T
        row["push_N_mu_0_35"] = r(F_tot, 1)
        row["push_N_range_mu_0_2_to_0_5"] = [r(F_tot * 0.2 / MU, 1), r(F_tot * 0.5 / MU, 1)]
        row["friction_torque_Nm"] = r(T_tot / 1000, 3)
        row["arm_alone_15N"] = bool(F_tot <= PUSH_LIMIT_N)
        rows.append(row)
    # interference the arm reaches with 15 N, 75 N (the plan's 5:1) and 150 N (10:1): the elastic range is linear
    k_F = sum(MU * lame_p(1.0 / 2, Rs, roz, pla["E_xy"], pla["nu"]) * math.pi * 2 * Rs * lz * frac
              for lz, roz in zones.values())             # N per mm of diametral interference, elastic
    reach = {f"{F:g} N": r(F / k_F * 1000, 1) for F in (15.0, 75.0, 150.0)}
    dy_teeth, dy_hub = (2 * hub_yield_p(Rs, roz, Sy)[0] / lame_p(1.0, Rs, roz, pla["E_xy"], pla["nu"])
                        for _, roz in zones.values())
    # D-flat drives the torque: bearing across the 3 mm flat, linear from its middle (one half bears):
    # T = l p_max (w/2)^2 / 3
    w_flat = 2 * math.sqrt(Rs ** 2 - flat_s ** 2)
    T_hold = STEPPER_HOLD_NM * 1000
    p_flat = 3 * T_hold / (16.1 * (w_flat / 2) ** 2)
    # crush ribs: 3 ribs, 90 deg, crushed 0.1 mm: contact width 0.2 mm at a flow pressure ~3 Sy (assumed)
    rib_N_per_mm = (MU + 0.1) * 3 * Sy * 0.2        # push per mm of rib length (friction + ploughing ~0.1)
    ribs = {f"{F:g} N": r(F / (3 * rib_N_per_mm), 1) for F in (15.0, 75.0, 150.0)}
    stepper = dict(
        inputs=dict(bore_cad_mm=5.2, bore_flat_from_axis_cad_mm=2.1, shaft_d_mm=5.0, shaft_flat_from_axis_mm=flat_s,
                    zones={k: dict(length_mm=v[0], outer_r_mm=v[1]) for k, v in zones.items()},
                    round_contact_fraction=r(frac, 3), friction=MU, holding_torque_Nm=STEPPER_HOLD_NM),
        source=dict(bore="measured: stepper-pinion-20t-arm.stl sections (PR #170's bore, 0.5 mm 45 deg lead-ins added)",
                    shaft="assumed: NEMA 11 Ø5 D-shaft, 0.5 mm flat",
                    printed_bore="assumed: printed holes come out 0.1-0.3 mm small, so the CAD's 0.2 mm clearance "
                                 "becomes anything from 0.1 clearance to 0.1 interference"),
        shigley="Sec. 3-16 interface pressure (hub on a solid steel shaft), capped at the bore's first yield (Lame/Tresca); "
                "Sec. 7-8 F = pi f p l d, T = (pi/2) f p l d^2",
        result=dict(
            cad_fit="clearance: 0.2 mm on the diameter, 0.1 mm at the flat. PR #170 relies on the print closing it up",
            note_upper_bound=("these are Lame's numbers for a smooth bore; a printed bore's bead ridges (~0.05 mm) crush "
                              "first, so a bore that measures tight at its ridges grips less than this. Treat them as "
                              "an upper bound and measure the push on the first print (plan, job 2)"),
            by_interference=rows,
            interference_the_push_reaches_um=reach,
            note_interference=(f"first yield at the bore comes at {dy_teeth:.3f} mm (teeth zone) / {dy_hub:.3f} mm (hub) "
                               f"diametral interference; past {2 * Rs * eps_single('PLA') / 100:.3f} mm the bore's hoop "
                               f"strain passes PLA's {eps_single('PLA'):.2f} %, so the hub may split"),
            D_flat=dict(width_mm=r(w_flat, 2), p_max_MPa_at_holding_torque=r(p_flat, 1), SF=r(Sy / p_flat, 1),
                        note="the flat, not friction, carries the torque, whatever the fit"),
            retention=("spur gears put no axial load on the pinion; the fit only has to keep it where the press put it, "
                       "against vibration and the tapper. Any fit the arm can press (<= 15 N) also holds ~15 N"),
            crush_ribs_length_mm_for_push=ribs,
            crush_rib_assumption="3 ribs, 90 deg, crushed 0.1 mm, flow pressure 3 Sy, friction 0.35 + ploughing 0.1",
            NEMA11_axial=("Nanotec ST2818 rates its 5 mm shaft for 7 N axially, running. A press load goes through "
                          "the rear bearing to the case; keep it under ~75-100 N or support the shaft's far end "
                          "(REV's pinion press does that)"),
        ),
        verdict="fails",
        verdict_why=(f"with 15 N the arm only reaches {reach['15 N']:.0f} um of interference (75 N: {reach['75 N']:.0f} um; "
                     f"150 N: {reach['150 N']:.0f} um), far inside the ±100 um a printed bore varies. A bore that prints "
                     f"even 0.05 mm tight takes ~{rows[4]['push_N_mu_0_35']:.0f} N. So the arm alone can only push a "
                     f"slip fit; the D-flat carries the torque at SF {Sy / p_flat:.0f} regardless"),
    )
    # ---------------- the lever press (sized for the 20T with crush ribs, and the build plan's 5:1)
    F_eff = PUSH_LIMIT_N
    lever = {}
    for ratio, F_out in ((5, 75.0), (10, 150.0)):
        a_load = 15.0                                   # mm, pivot to the pinion's push point (assumed)
        a_eff = ratio * a_load
        Wd, Hd = 12.0, 16.0                             # printed lever section, mm (assumed), PLA 2 walls 15 %
        I_s = Wd * Hd ** 3 / 12
        wt2 = wall_t(2)
        I_w = I_s - (Wd - 2 * wt2) * (Hd - 1.0 - 0.6) ** 3 / 12     # walls + top/bottom shells only
        M = F_eff * (a_eff - a_load)                     # at the pivot, from the arm's end
        sig = M * (Hd / 2) / I_w
        defl = F_eff * (a_eff - a_load) ** 3 / (3 * pla["E_xy"] * I_w)
        stroke_mm = 10.0                                # the pinion's travel onto the shaft (assumed)
        lever[f"{ratio}:1"] = dict(
            push_out_N=F_out, pivot_to_pinion_mm=a_load, pivot_to_arm_mm=a_eff, section_mm=[Wd, Hd],
            I_solid_mm4=r(I_s, 0), I_walls_only_mm4=r(I_w, 0), sigma_MPa=r(sig, 1), SF=r(pla["St_xy"] / sig, 1),
            arm_end_deflection_mm=r(defl, 1), arm_travel_mm_for_10mm_press=r(stroke_mm * ratio, 0),
            pivot_pin_d6_double_shear_MPa=r(4 * (F_out - F_eff) / 2 / (3 * math.pi * 9), 1),
            layout="second-class lever: pivot at one end, the pinion's push 15 mm from it, the arm's push at the far end")
    return dict(servo_pinion_on_spline=servo, pinion_20T_on_D_shaft=stepper,
                lever_press=dict(
                    shigley="Sec. 3-10 sigma = Mc/I, Table A-9 cantilever deflection, Table 3-2 shear",
                    designs=lever,
                    recommendation=("10:1 (150 N) for the 20T with three 0.1 mm crush ribs ~3-4 mm long "
                                    "(see crush_ribs_length_mm_for_push), a hard stop at the pinion's depth, the motor "
                                    "nested by its face so the press load goes into the nest, not the arm. The build "
                                    "plan's 5:1 (75 N) is enough only for a slip fit plus ribs about 2 mm long. The servo "
                                    "pinions are better pressed by the person who centres the servos")))


# ============================================================================= 4. the auger cap's thread
def measure_cap_thread() -> dict:
    """The cap's internal thread from auger-cap-arm.stl (#193's cap frame: axis along z through x = y = 0): rays from
    the axis outward at 4 angles, every 0.02 mm along z; the first wall each ray meets is the thread's surface."""
    m = trimesh.load(CAD / "auger-cap-arm.stl", force="mesh")
    zs = np.arange(-24.9, 1.95, 0.02)
    out = {}
    for ang in (0, 90, 180, 270):
        t = np.array([math.cos(math.radians(ang)), math.sin(math.radians(ang)), 0.0])
        o = np.c_[np.zeros_like(zs), np.zeros_like(zs), zs]
        loc, ir, _ = m.ray.intersects_location(o, np.tile(t, (len(zs), 1)), multiple_hits=True)
        rad = np.full(len(zs), np.nan)
        for i in range(len(zs)):
            hits = loc[ir == i]
            if len(hits):
                rad[i] = np.linalg.norm(hits[:, :2], axis=1).min()
        sel = (zs > -24.5) & (zs < -0.5)
        crest = np.nonzero((rad < (np.nanmin(rad) + 0.15)) & sel)[0]
        runs = np.split(crest, np.nonzero(np.diff(crest) > 1)[0] + 1)
        out[ang] = dict(r=rad, crests=[float(zs[rn].mean()) for rn in runs if len(rn)])
    r0 = out[0]["r"]
    r_min, r_max = float(np.nanmin(r0[(zs > -24.5) & (zs < -0.5)])), float(np.nanmax(r0[(zs > -24.5) & (zs < -0.5)]))
    c0 = np.array(out[0]["crests"])
    pitch = float(np.mean(np.diff(c0)))
    shift90 = (out[90]["crests"][0] - out[0]["crests"][0]) % pitch
    # flank: the axial distance over which the radius goes from r_min + 0.25 to r_max - 0.5 on a flank
    i0 = np.nonzero((zs > c0[1] - pitch / 2) & (zs < c0[1]))[0]
    zf, rf = zs[i0], r0[i0]
    a_ = zf[np.argmin(np.abs(rf - (r_max - 0.5)))]
    b_ = zf[np.argmin(np.abs(rf - (r_min + 0.25)))]
    flank_half = math.degrees(math.atan(abs(b_ - a_) / ((r_max - 0.5) - (r_min + 0.25))))
    span = (-24.5, 0.0)
    return dict(pitch_mm=round(pitch, 3), starts=1 if abs(shift90 - pitch / 4) < 0.1 else "?",
                hand="right" if abs(shift90 - pitch / 4) < 0.1 else "left?",
                minor_d_mm=round(2 * r_min, 2), major_d_mm=round(2 * r_max, 2), depth_mm=round(r_max - r_min, 2),
                flank_half_angle_deg=round(flank_half, 1), crest_z_mm=[round(c, 2) for c in c0],
                engaged_length_mm=span[1] - span[0], turns=round((span[1] - span[0]) / pitch, 2))


def auger_cap() -> dict:
    th = measure_cap_thread()
    p = th["pitch_mm"]
    dm = (th["major_d_mm"] + th["minor_d_mm"]) / 2
    alpha = math.radians(15.0)                         # use 15 deg: the measured ~13 deg rounds to the 30 deg trapezoidal family
    f, fc, dc = MU, MU, 24.0                           # assumed: PLA on PLA; the cap's end face bears on the tube's end
    sec = 1 / math.cos(alpha)

    def T_raise(F):
        # Sec. 8-2, raising torque with the thread angle (Eq. 8-5) plus the collar (Eq. 8-6)
        Tt = F * dm / 2 * (p + math.pi * f * dm * sec) / (math.pi * dm - f * p * sec)
        Tc = F * fc * dc / 2
        return Tt, Tc
    seat = {}
    for F in (20.0, 50.0, 100.0):
        Tt, Tc = T_raise(F)
        seat[f"{F:g} N"] = dict(thread_Nm=r(Tt / 1000, 3), collar_Nm=r(Tc / 1000, 3), total_Nm=r((Tt + Tc) / 1000, 3),
                                SF_on_J6=r(J6_TORQUE_NM / ((Tt + Tc) / 1000), 1))
    eff = 50.0 * p / (2 * math.pi * sum(T_raise(50.0)))  # Eq. 8-4 efficiency e = F l / (2 pi T_R), with the collar
    stroke = 80.0
    strokes = math.ceil(th["turns"] * 360 / stroke)
    # one stroke: turn 80 deg, open 3 mm, turn back 80 deg, close 3 mm (gripper 40 mm/s, ~0.5 s to settle each)
    t_stroke = 2 * stroke / J6_DEG_S + 2 * (3 / 40 + 0.5)
    # bayonet: 2 lugs on the tube, a 0.5 mm ramp over 60 deg (assumed): an equivalent lead of 3 mm per turn
    l_eq = 0.5 * 360 / 60
    Tb = 50.0 * dm / 2 * (l_eq + math.pi * f * dm) / (math.pi * dm - f * l_eq) + 50.0 * fc * dc / 2
    lug = dict(width_mm=4.0, height_mm=2.0, n=2)       # assumed lug size
    tau_lug = 100.0 / (lug["n"] * lug["width_mm"] * lug["height_mm"])
    return dict(
        inputs=dict(thread=th, mean_d_mm=r(dm, 3), lead_mm=p, flank_half_angle_used_deg=15.0, friction_thread=f,
                    friction_collar=fc, collar_d_mm=dc, J6_window_deg=J6_WINDOW_DEG, stroke_deg=stroke,
                    J6_speed_deg_s=J6_DEG_S, J6_torque_limit_Nm=J6_TORQUE_NM),
        source=dict(thread="measured: auger-cap-arm.stl, rays from its axis every 0.02 mm at 0/90/180/270 deg",
                    friction="assumed: 0.35 PLA on PLA", collar_d="assumed: the tube's end face (Ø25 tube)",
                    preload="assumed: 20-100 N to seat it snug against powder (no pressure to seal)",
                    J6="assumed: 1.5 A x 0.96 N m/A (PR #83 LIMITS.md, piper_sdk cal_effort); the joint's own rating "
                       "isn't in the repo", stroke_time="J6 at 15 deg/s (PR #83 settings), gripper 40 mm/s, 0.5 s "
                                                        "to settle each open and close"),
        shigley="Sec. 8-2 power screws: raising torque with thread angle (Eq. 8-5), collar torque (Eq. 8-6), "
                "self-locking if pi f d_m > l (Eq. 8-3), efficiency (Eq. 8-4)",
        result=dict(
            self_locking=bool(math.pi * f * dm > p),
            seating_torque=seat,
            efficiency_at_50N=r(eff, 3),
            running_torque_Nm="assumed 0.02-0.1: only the fit's own drag; the cap weighs 6 g",
            turns=th["turns"], strokes_of_80_deg=strokes, seconds_per_stroke=r(t_stroke, 1),
            minutes=r(strokes * t_stroke / 60, 1),
            lugs_bearing=("the fingers turn the cap by its two 3 x 8 x 14 mm lugs at r ~15.5 mm: 0.5 N m is 16 N a lug, "
                          "0.14 MPa in shear at the lug's root"),
            bayonet=dict(
                strokes=1, seconds=r(t_stroke / 2, 1), torque_at_50N_Nm=r(Tb / 1000, 3),
                lug_shear_at_100N_pull_MPa=r(tau_lug, 2), lug_SF=r(S_SY["PLA"] / tau_lug, 1),
                assumptions="2 lugs 4 x 2 mm at their roots on the tube, 0.5 mm ramp over 60 deg, a detent at the end",
                note="changes powder-doser's auger and its seal, so it is theirs to adopt; one 80-90 deg stroke fits "
                     "J6's window"),
        ),
        verdict="ok",
        verdict_why=(f"seating takes {seat['50 N']['total_Nm']:.2f} N m at 50 N preload, inside J6's assumed "
                     f"{J6_TORQUE_NM} N m, but {th['turns']:.0f} turns are {strokes} strokes of 80 deg, about "
                     f"{strokes * t_stroke / 60:.0f} min with a regrip each time, against one stroke for a bayonet"),
    )


# ============================================================================= 5. gears (Lewis)
LEWIS_Y = {12: 0.245, 13: 0.261, 14: 0.277, 15: 0.290, 16: 0.296, 17: 0.303, 18: 0.309, 19: 0.314, 20: 0.322,
           21: 0.328, 22: 0.331, 24: 0.337, 26: 0.346, 28: 0.353, 30: 0.359, 34: 0.371, 38: 0.384, 43: 0.397,
           50: 0.409, 60: 0.422, 75: 0.435, 100: 0.447, 150: 0.460, 300: 0.472, 400: 0.480}   # Table 14-2, 20 deg FD


def lewis_y(n: int) -> float:
    ks = sorted(LEWIS_Y)
    if n in LEWIS_Y:
        return LEWIS_Y[n]
    lo = max(k for k in ks if k < n)
    hi = min(k for k in ks if k > n)
    return LEWIS_Y[lo] + (LEWIS_Y[hi] - LEWIS_Y[lo]) * (n - lo) / (hi - lo)


def gears() -> dict:
    pla = MAT["PLA"]
    out = {}
    # Sec. 14-1, Lewis bending in SI units sigma = Kv Wt / (F m Y); Kv for a cast (rough) profile (3.05 + V)/3.05
    # (Eq. 14-4a), V the pitch-line speed in m/s: printed teeth are the roughest profile Shigley lists
    pairs = [
        ("stepper drive, 20T pinion", 20, 1.0, 9.9, STEPPER_HOLD_NM, 20, 5.0,
         "XY (prints flat, teeth bend in the layers)", "face measured: teeth z 0-9.9 on stepper-pinion-20t-arm.stl"),
        ("stepper drive, 44T on the auger", 44, 1.0, 9.9, STEPPER_HOLD_NM, 20, 5.0,
         "XY (the auger prints on its outlet end)", "face assumed: about 10 mm (PR #83's still: gear 78-88 mm); the mesh "
                                                     "is the narrower 9.9"),
        ("tilt drive, 14T servo pinion", 14, TILT_M, 12.3, SERVO_STALL_NM, 14, 0.5,
         "XY (prints flat)", "face measured: servo-pinion-arm.stl 12.3 mm"),
        ("tilt drive, 28T on the plate", 28, TILT_M, 12.3, SERVO_STALL_NM, 14, 0.5,
         "Z: the plate prints flat, the gear stands on edge, and the lowest teeth (the ones that mesh) bend across "
         "the layers", "face measured: arm_doser.py GEARS, 12.3 mm"),
    ]
    for name, z, mod, F, T, z_drive, rps, orient, face_src in pairs:
        r_drive = mod * z_drive / 2
        Wt = T * 1000 / r_drive
        V = 2 * math.pi * rps * r_drive / 1000                                # m/s, pitch-line speed (the same on both)
        Kv = (3.05 + V) / 3.05
        Y = lewis_y(z)
        s = Kv * Wt / (F * mod * Y)
        S = pla["St_z"] if orient.startswith("Z") else pla["St_xy"]
        out[name] = dict(
            inputs=dict(teeth=z, module=mod, face_mm=F, torque_Nm=T, Wt_N=r(Wt, 1), Y=r(Y, 4), V_m_s=r(V, 3),
                        Kv=r(Kv, 3), strength_direction=orient, allowable_MPa=S),
            source=dict(face=face_src, torque=("assumed: stepper holding torque ~10 N cm" if T == STEPPER_HOLD_NM
                                               else "assumed: servo stall ~1 N m"),
                        speed="assumed: the stepper's pinion at 5 rev/s, the servo's at 0.5 rev/s (Kv ~1 either way)"),
            shigley="Sec. 14-1 Lewis equation (SI), Table 14-2 Y for 20 deg full depth (interpolated), Eq. 14-4a Kv",
            result=dict(sigma_MPa=r(s, 2), SF=r(S / s, 2)),
            verdict="ok" if S / s >= SF_TARGET else "marginal",
            verdict_why=f"{s:.1f} MPa against {S:g} MPa: SF {S / s:.2f}. Unchanged from #193")
    return dict(cases=out, note="#193's gears; the redesign doesn't change a tooth. At stall the tilt pinion and the "
                                "plate's 28T run at SF ~1.4-1.6, the same margins #193 has; the stepper drive at ~10-13")


# ============================================================================= 6. #193's own screws
def screws_193() -> dict:
    # Sec. 8-8 bolt torque T = K Fi d (Eq. 8-27), K = 0.2 (unspecified finish). The preload is set by what printed
    # PLA under the head takes without creeping, assumed 20 MPa of bearing (about 0.6 of its strength), not by the
    # screw's proof load (0.75 At Sp would crush the plastic). Nylon-insert locknuts add their prevailing torque
    # (ISO 2320 first-assembly maxima, approximate: M3 0.43, M5 1.6, M6 3.0 N m).
    K, p_b = 0.2, 20.0
    heads = {"M2.5": (2.5, 0.45, 4.5, 2.9), "M3": (3.0, 0.5, 5.5, 3.4), "M5": (5.0, 0.8, 8.5, 5.5),
             "M6": (6.0, 1.0, 12.0, 6.6)}                  # d, pitch, head (or washer) Ø, hole Ø (assumed ISO 4762 / washer)
    prevail = {"M3": 0.43, "M5": 1.6, "M6": 3.0}
    nut_h = {"M3": 4.0, "M5": 5.0, "M6": 6.0}             # ISO 10511 thin nylon-insert nut heights, approximate
    joints = [  # (joint, count, size, length, how it ends, threaded travel mm, clamps?)
        ("hinge: 28T gear, tower, knuckle (a pivot, snug only)", 2, "M5", 40, "nylon locknut", 5.0 + 1.6, False),
        ("servo to the Base's posts", 8, "M3", 14, "nylon locknut", 4.0 + 1.0, True),
        ("servo pinion into the servo's shaft", 2, "M3", 10, "tapped shaft", 5.0, True),
        ("stepper to the plate", 4, "M2.5", 8, "tapped motor face", 4.0, True),
        ("C-clip to the plate", 4, "M3", 20, "nylon locknut", 5.0, True),
        ("tap-collar base (M3 x 25, M3 x 30)", 2, "M3", 27.5, "nylon locknut", 5.0, True),
        ("tap-collar clamp", 1, "M3", 20, "nylon locknut", 5.0, True),
        ("solenoid to the tap collar", 2, "M3", 5, "tapped ears", 4.0, True),
        ("stand: brackets to the Base, legs to the brackets (M6 assumed)", 12, "M6", 30, "plain nut", 6.0 + 2.0, True),
    ]
    rows, tot_turns, tot_strokes = {}, 0.0, 0
    for name, n, size, Lmm, end, travel, clamps in joints:
        d, pitch, dh, dhole = heads[size]
        A_b = math.pi / 4 * (dh ** 2 - dhole ** 2)
        Fi = p_b * A_b if clamps else 0.0
        T_tight = K * Fi * d / 1000
        T_prev = prevail.get(size, 0.0) if end == "nylon locknut" else 0.0
        T_tot = T_tight + T_prev
        turns = travel / pitch
        strokes = math.ceil(turns * 360 / 80)
        rows[name] = dict(count=n, size=f"{size} x {Lmm:g}", ends_in=end, preload_N=r(Fi, 0),
                          tightening_Nm=r(T_tight, 3), prevailing_Nm=T_prev, total_Nm=r(T_tot, 3),
                          turns_under_torque=r(turns, 1), strokes_of_80_deg=strokes,
                          over_J6_limit=bool(T_tot > J6_TORQUE_NM),
                          nut_held=("a hex pocket in the nest, or a second hand" if "nut" in end else "-"))
        tot_turns += n * turns
        tot_strokes += n * strokes
    t_stroke = 2 * 80 / J6_DEG_S + 2 * (3 / 40 + 0.5)
    return dict(
        inputs=dict(K=K, head_bearing_limit_MPa=p_b, J6_torque_limit_Nm=J6_TORQUE_NM),
        source=dict(K="Sec. 8-8: K = 0.2 when the finish isn't stated",
                    bearing="assumed: 20 MPa under the head on printed PLA, about 0.6 of its strength, to stay below creep",
                    prevailing="ISO 2320 first-assembly maxima for nylon-insert nuts (approximate; the station README "
                               "quotes M3 0.43 N m from the same table)",
                    sizes="#193's fastener table (README); stand bolt size assumed M6 from the 7 mm holes",
                    travel="assumed: the screw drops through its clearance holes, and turns only through the nut "
                           "(its height plus 2 threads) or its tapped engagement"),
        shigley="Sec. 8-8 bolt torque and tension, T = K Fi d (Eq. 8-27)",
        result=dict(joints=rows, screws=sum(v[1] for v in joints), turns_total=r(tot_turns, 0),
                    strokes_total=tot_strokes, hours_at_one_regrip_per_80_deg=r(tot_strokes * t_stroke / 3600, 1),
                    what_it_asks_of_the_arm=(
                        "a driver end effector (hex bits M2.5/M3/M5/M6, or the printed ratchet sleeve in ../printed/), "
                        "every nut held (hex pockets in a nest) or a second hand, and J6 regripping every 80 deg: "
                        f"{tot_strokes} strokes, ~{tot_strokes * t_stroke / 3600:.1f} h. Torques of 0.1-0.6 N m (M2.5/M3) "
                        "are inside J6's assumed 1.4 N m; the M5 pivots' 1.6 N m locknut and the M6 stand bolts' ~1.8 N m "
                        "are over it")),
        verdict="context", verdict_why="#193's screws, for comparison: the snaps replace all of this")


# ============================================================================= main
def main():
    out = dict(
        _about=__doc__.strip().splitlines()[0],
        _reference=SHIGLEY,
        shared_constants=dict(
            materials_MPa=MAT, steel=STEEL,
            allowable_strain_pct={m: dict(single=r(eps_single(m), 3), repeated=r(eps_repeat(m), 3),
                                          across_layers=r(eps_z(m), 3)) for m in MAT},
            allowable_source=("single assembly: TDS tensile strength / modulus along the beads (Bambu PLA Basic TDS V3.0, "
                              "PETG HF TDS V1.0); repeated assembly: 60 % of that, after Bayer MaterialScience, "
                              "'Snap-Fit Joints for Plastics: A Design Guide' (about 60 % of the one-time permissible "
                              "strain for frequent separation); across the layers: Z strength / Z modulus"),
            shear_strength_MPa=dict(barb=TAU_BARB, distortion_energy=S_SY,
                                    note="barb: the README's 25 MPa; elsewhere Sec. 5-5, 0.577 x the TDS strength"),
            friction=MU, friction_sweep=list(MUS), lead_in_deg=LEAD_IN_DEG,
            self_locking_catch_angle_deg=r(math.degrees(math.atan(1 / MU)), 1),
            arm_push_limit_N=PUSH_LIMIT_N, gripper_N=GRIP_N, safety_factor_target=SF_TARGET,
            servo_stall_Nm=SERVO_STALL_NM, stepper_holding_Nm=STEPPER_HOLD_NM, J6_torque_limit_Nm=J6_TORQUE_NM,
            slices=SLICE),
        snaps=snaps(),
        hinge_pin=hinge_pin(),
        press_fits=press_fits(),
        auger_cap=auger_cap(),
        gears=gears(),
        screws_193=screws_193(),
    )
    path = HERE / "shigley.json"
    path.write_text(json.dumps(out, indent=1, default=float) + "\n")
    s = out["snaps"]["summary"]
    for k, v in s.items():
        print(f"{k:36s} strain {v['strain_pct']:5.2f} % / {v['allowable_pct']:4.2f} ({v['use']:8s}) "
              f"push {v['push_mu_0_35_N']:5.1f} N (mu .5: {v['push_mu_0_5_N']:5.1f})  {v['verdict']}")
    hp = out["hinge_pin"]
    print("hinge pin SF (cantilever / clevis / fixed):", hp["safety_factor"], hp["verdict"])
    print("servo pinion:", out["press_fits"]["servo_pinion_on_spline"]["verdict_why"])
    print("20T:", out["press_fits"]["pinion_20T_on_D_shaft"]["verdict_why"])
    print("cap:", out["auger_cap"]["inputs"]["thread"], out["auger_cap"]["verdict_why"])
    for k, v in out["gears"]["cases"].items():
        print(k, v["result"])
    print("screws:", out["screws_193"]["result"]["strokes_total"], "strokes,",
          out["screws_193"]["result"]["hours_at_one_regrip_per_80_deg"], "h")
    print("wrote", path)


if __name__ == "__main__":
    main()
