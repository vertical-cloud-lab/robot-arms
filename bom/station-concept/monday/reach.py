"""How high the real PiPER can hold its fingertips while pointing straight down (or tilted a little), as a
function of how far out they are, for the lab's 162 mm finger sleeves and for shorter assembly sleeves (#94).

Uses piper_sdk's own DH table (as PR #83's Up_and_Down.fk, on claude/issue-82-20261123-2331), J4 held at 0,
and J5 at most J5_MAX (69 deg in PR #114's clip step; the joint's limit is 70). Pointing straight down, J2, J3
and J5 all turn about parallel axes, so for every (J2, J3) on a 0.25 deg grid there is one J5 that points the
tool down; the pose counts if that J5 is inside its limit. Writes reach.json and reach.png.

    python monday/reach.py
"""
from __future__ import annotations

import json
import math
import pathlib

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
DH = [(0, 0, 0, 123), (0, -90, -172.22, 0), (285.03, 0, -102.78, 0), (-21.98, 90, 0, 250.75),
      (0, -90, 0, 0), (0, 90, 0, 91)]          # a, alpha, theta offset, d (mm, deg): piper_sdk's
J2_LIM, J3_LIM, J5_LIM = (0.0, 180.0), (-170.0, 0.0), (-70.0, 70.0)   # Up_and_Down.LIMITS
J5_MAX = 69.0
SLEEVES = {"lab sleeves, 162 mm": 162.0, "assembly sleeves, 135 mm": 135.0, "assembly sleeves, 120 mm": 120.0}
TIP_ABOVE = 0.0      # the heights below are the fingertips'


def fk(q: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Vectorised: q (..., 6) in degrees -> R (..., 3, 3), flange position (..., 3) in mm."""
    q = np.asarray(q, float)
    T = np.broadcast_to(np.eye(4), q.shape[:-1] + (4, 4)).copy()
    for i, (a, al, th0, d) in enumerate(DH):
        ca, sa = math.cos(math.radians(al)), math.sin(math.radians(al))
        th = np.radians(th0 + q[..., i])
        ct, st = np.cos(th), np.sin(th)
        L = np.zeros(q.shape[:-1] + (4, 4))
        L[..., 0, 0], L[..., 0, 1], L[..., 0, 3] = ct, -st, a
        L[..., 1, 0], L[..., 1, 1], L[..., 1, 2], L[..., 1, 3] = st * ca, ct * ca, -sa, -sa * d
        L[..., 2, 0], L[..., 2, 1], L[..., 2, 2], L[..., 2, 3] = st * sa, ct * sa, ca, ca * d
        L[..., 3, 3] = 1.0
        T = T @ L
    return T[..., :3, :3], T[..., :3, 3]


def down_j5_offset() -> float:
    """J5 = c - J2 - J3 points the tool straight down (J1 = J4 = 0): find c."""
    q = np.array([0.0, 90.0, -50.0, 0.0, 0.0, 0.0])
    # bisect on the tool axis' x component
    lo, hi = -70.0, 70.0
    f = lambda j5: fk(np.r_[q[:4], j5, 0.0])[0][0, 2]   # noqa: E731
    for _ in range(80):
        mid = 0.5 * (lo + hi)
        if np.sign(f(lo)) == np.sign(f(mid)):
            lo = mid
        else:
            hi = mid
    j5 = 0.5 * (lo + hi)
    assert fk(np.r_[q[:4], j5, 0.0])[0][2, 2] < -0.999
    return j5 + q[1] + q[2]


def envelope(L: float, tilt: float = 0.0, step: float = 0.25):
    """Fingertip (r, z) for every (J2, J3) whose straight-down J5 (minus tilt: the tool tipped outward by
    tilt deg) is within its limits; tilt > 0 lowers J5. Returns r, z, J5 arrays (mm, mm, deg)."""
    c = down_j5_offset()
    j2, j3 = np.meshgrid(np.arange(J2_LIM[0], J2_LIM[1] + 1e-9, step), np.arange(J3_LIM[0], J3_LIM[1] + 1e-9, step))
    j5 = c - j2 - j3 - tilt
    ok = (j5 >= J5_LIM[0]) & (j5 <= J5_MAX)
    q = np.zeros(j2[ok].shape + (6,))
    q[:, 1], q[:, 2], q[:, 4] = j2[ok], j3[ok], j5[ok]
    R, p = fk(q)
    tip = p + R[..., :, 2] * L
    return tip[:, 0], tip[:, 2], j5[ok]


def ceiling(r, z, bins):
    out = np.full(len(bins) - 1, np.nan)
    idx = np.digitize(r, bins) - 1
    for i in range(len(bins) - 1):
        zz = z[idx == i]
        if zz.size:
            out[i] = zz.max()
    return out


def main() -> None:
    bins = np.arange(100.0, 460.0, 10.0)
    mid = 0.5 * (bins[1:] + bins[:-1])
    res = {"_method": __doc__.strip().splitlines()[0], "j5_max_deg": J5_MAX, "r_mm": mid.tolist(), "ceiling_mm": {}}
    for name, L in SLEEVES.items():
        for tilt in (0.0, 10.0, 20.0):
            r, z, _ = envelope(L, tilt)
            res["ceiling_mm"][f"{name}, tilted {tilt:g} deg"] = [None if np.isnan(v) else round(float(v), 1)
                                                                 for v in ceiling(r, z, bins)]
    (HERE / "reach.json").write_text(json.dumps(res, indent=1))
    # a short table
    for k, v in res["ceiling_mm"].items():
        row = {int(m): v[i] for i, m in enumerate(mid) if int(m) in (175, 205, 235, 265, 295, 325, 355)}
        print(f"{k:45s}", row)
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=110)
        colors = {"lab sleeves, 162 mm": "#3b6fb6", "assembly sleeves, 135 mm": "#d08a2e",
                  "assembly sleeves, 120 mm": "#4a9a5b"}
        for name in SLEEVES:
            for tilt, ls in ((0.0, "-"), (20.0, ":")):
                v = np.array([np.nan if x is None else x for x in res["ceiling_mm"][f"{name}, tilted {tilt:g} deg"]])
                ax.plot(mid, v, ls, color=colors[name], lw=2 if tilt == 0 else 1.4,
                        label=f"{name}" + ("" if tilt == 0 else ", tool tipped 20° outward"))
        ax.axhspan(0, 60, color="#bbbbbb", alpha=0.25, lw=0)
        ax.text(112, 30, "doser plate's wall top,\nmotor and clip work: 50–60 mm", fontsize=8, color="#555555", va="center")
        ax.set_xlim(100, 450)
        ax.set_ylim(0, 220)
        ax.set_xlabel("fingertips' distance out from the arm's axis (mm)")
        ax.set_ylabel("highest fingertip height (mm)")
        ax.set_title("How high the PiPER can point its fingertips down, J5 ≤ 69°", fontsize=10)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7.5, loc="upper right")
        fig.tight_layout()
        fig.savefig(HERE / "reach.png")
    except Exception as e:   # noqa: BLE001
        print("no figure:", e)


if __name__ == "__main__":
    main()
