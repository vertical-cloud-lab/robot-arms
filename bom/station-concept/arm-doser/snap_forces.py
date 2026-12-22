"""Push to seat each snap, and how hard it holds, from arm_doser.py's own dimensions. Writes snaps.json.

Each flexing member is a cantilever, built in at its root:

    strain   = 3 * delta * c / L**2          (c: root face to the section's centroid; t/2 for a rectangle)
    force    = 3 * E * I * delta / L**3      (at the barb, to bend it delta)
    push     = n * force * (1 + mu) / (1 - mu)   (n members, 45 degree lead-in, friction mu = 0.35)

delta is taken as the barb's full depth wherever the snap passes a flat face, which overstates it by the 0.05-0.1 mm
clearance. PLA E = 3500 MPa, PETG 2000 MPa. Holding is the barb sheared off where it passes the face it catches
behind, at 25 MPa, which printed PLA and PETG both reach across the layers; it is given per member. These are estimates to rank the snaps
and size them for the arm's 15 N, not a substitute for pressing a printed one.
"""
from __future__ import annotations

import json
import pathlib

import numpy as np

import arm_doser as a

HERE = pathlib.Path(__file__).resolve().parent
E = {"PLA": 3500.0, "PETG": 2000.0}
MU = 0.35
K45 = (1 + MU) / (1 - MU)
TAU = 25.0          # MPa, shear


def rect(name, mat, t, w, L, delta, n, hold_h=None, note=""):
    I = w * t ** 3 / 12
    P = 3 * E[mat] * I * delta / L ** 3
    out = dict(material=mat, thickness_mm=round(t, 2), width_mm=round(w, 2), length_mm=round(L, 2), delta_mm=round(delta, 2),
               members=n, strain_pct=round(1.5 * t * delta / L ** 2 * 100, 2), force_each_N=round(P, 2),
               push_N=round(n * P * K45, 1))
    if hold_h is not None:                       # the barb's height at the face it catches behind
        out["holds_each_N"] = round(w * hold_h * TAU)
    if note:
        out["note"] = note
    return name, out


def prong_section(r=a.SPIN_R, h=a.SPIN_SLOT / 2):
    """A stand pin's prong: the part of a radius-r circle beyond the split's half-width h. Area, I about its centroid
    (bending across the split), and c from the centroid to the farther face."""
    xs, ys = np.linspace(-r, r, 1601), np.linspace(h, r, 1601)
    X, Y = np.meshgrid(xs, ys)
    inside = X ** 2 + Y ** 2 <= r ** 2
    dA = (xs[1] - xs[0]) * (ys[1] - ys[0])
    A = inside.sum() * dA
    yc = (Y * inside).sum() * dA / A
    I = ((Y - yc) ** 2 * inside).sum() * dA
    return A, I, max(yc - h, r - yc)


def main():
    res = {}
    # C-clip hooks: free from the top of the clip's relief (z 20) down to the barb's middle
    L = 20.0 - (a.SLAB_Z[0] + 0.1 + a.HOOK_CATCH) / 2
    # it catches behind the slot's edge, 0.1 mm out from the hook's face, where the barb's 45 degree underside is 0.1 up
    k, v = rect("C-clip, 2 hooks", "PLA", a.HOOK_T, a.HOOK_W, L, a.BARB, 2,
                hold_h=a.HOOK_CATCH - (a.SLAB_Z[0] + 0.1 + 0.1))
    res[k] = v
    # servo hooks: rooted 3.8 mm down in the Base, the barb at the tab's top edge. The barb must bend past the case's
    # rib (SERVO_BARB - 0.1); it holds by its section at the tab's real face, 0.5 mm behind the rib
    tab = a.servo_tabs()["servo-body-1"]
    ytab = tab["y"][0]
    w = (ytab[1] - 0.15) - (ytab[0] + 0.15)
    L = (tab["z"][1] + a.SERVO_CATCH + 0.5) - (-3.8)
    over = a.SERVO_BARB - 0.1 - 0.5                     # how far the barb overlaps the tab's top
    h_at_face = 0.5 + a.SERVO_BARB - (0.1 + 0.5)        # the barb's height at the tab's face (its top slopes at 45)
    k, v = rect("servo, 2 hooks", "PLA", a.SERVO_HOOK_T, w, L, a.SERVO_BARB, 2, hold_h=h_at_face,
                note=f"each barb overlaps its tab's top by {over:.1f} mm. At stall (about 1 N m) the case's torque lifts "
                     "one end against its hook with about 22 N")
    res[k] = v
    # hinge cap: one prong, free below the cavity's top (zt + 7.5) down to the barb's middle (43.25)
    zt = 46.45
    # it catches behind the seat's back wall, 0.1 mm out from the prong, where the barb's underside is 0.1 up
    k, v = rect("hinge cap, 1 prong", "PETG", a.CAP_PRONG_T, a.CAP_W, (zt + 7.5) - 43.25, a.CAP_BARB, 1,
                hold_h=43.55 - (42.95 - a.CAP_BARB + 0.1),
                note="the barb carries 1.6-2 times the pin's lift, because the cap's tongue is in front of it and its "
                     "block bears behind it: 64-80 N at the servos' stall (40 N a side)")
    res[k] = v
    # solenoid strap: two legs, from the bridge over the yoke down to the barb behind the flange
    yk = a._seated_yoke()
    yb0 = yk["y"][1] + 0.1
    k, v = rect("solenoid strap, 2 legs", "PETG", a.STRAP_T, a.STRAP_W, yb0 - (a.FLANGE_Y[0] - 0.1 - 0.35),
                a.STRAP_BARB - 0.1, 2)
    res[k] = v
    # collar clip: two legs, from the bridge's underside to the barb's middle
    b0, catch = a.EAR_TOP + 0.3, a.GROOVE_B[1] - 0.05
    k, v = rect("collar clip, 2 legs", "PETG", a.CLIP_T, a.COLLAR_CLIP_Y[1] - a.COLLAR_CLIP_Y[0],
                b0 - (catch - 0.15 - a.CLIP_BARB / 2), a.CLIP_BARB - 0.05, 2)
    res[k] = v
    # stand pins: two prongs, from the split's root to the barbs' middle. Each barb's outside is the hole's circle moved
    # out by its reach past the hole, so the prong bends that much wherever the barb meets the hole's edge
    A, I, c = prong_section()
    delta = a.SPIN_R + a.SPIN_BARB - a.STAND_HOLE_R
    face = 0.3 + a.SPIN_BARB - (a.STAND_HOLE_R - a.SPIN_R)   # the barb's height at the hole's wall (45 degree underside)
    arc = a.STAND_HOLE_R * np.pi / 2                     # +-45 degrees of the hole's circumference
    for grip in (16.0, 15.5, 13.8):
        L = (grip + 0.45) - a.SPIN_ROOT
        P = 3 * E["PETG"] * I * delta / L ** 3
        res[f"stand pin, {grip:g} mm grip, 2 prongs"] = dict(
            material="PETG", length_mm=round(L, 2), delta_mm=round(delta, 2), members=2,
            strain_pct=round(3 * delta * c / L ** 2 * 100, 2), force_each_N=round(P, 2), push_N=round(2 * P * K45, 1),
            holds_each_N=round(arc * face * TAU), shear_at_joint_N=round(2 * A * TAU))
    res["_method"] = __doc__.strip()
    (HERE / "snaps.json").write_text(json.dumps(res, indent=1) + "\n")
    for k, v in res.items():
        if not k.startswith("_"):
            print(f"{k:34s} {v['material']:4s} strain {v['strain_pct']:5.2f} %  push {v['push_N']:5.1f} N"
                  + (f"  holds {v['holds_each_N']} N each" if "holds_each_N" in v else ""))


if __name__ == "__main__":
    main()
