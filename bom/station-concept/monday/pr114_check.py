"""Each Monday deck through PR #114's own planner (#94): its straight-down solver and every check PR #83's arm code
makes before the arm moves.

cell.py checks the layouts in MuJoCo with Menagerie's PiPER, PR #83's limits and J6 shifted by PR #83's 64.3 deg.
This checks the same spots with the code that will drive the real arm: PR #114's poses.solve (piper_sdk's DH table,
J4 held at 0, the gripper straight down, the fingers' closing line at the deck's yaw) and poses.checks (PR #83's
kinematics.problems: the joint limits, J1's -20..70, J6's -52..38, the table, the keep-out boxes; then J5 under 69
and the tilt). For each deck it sets clip_settings as deck-*.json's pr114_clip_settings say, then solves and checks
the clip's pick in the rack, the let-go pose over the wall, both at the travel height, and the bottom of the press.
Nothing here talks to an arm: PR #114's modules are only imported.

    git worktree add --detach /tmp/pr114 origin/claude/clip-step-real-arm
    python monday/pr114_check.py --pr114 "/tmp/pr114/PiPER Sandbox Scripts/Doser Assembly"
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
DECKS = ("turned-tab", "as-drawn", "j6-to-60")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr114", required=True, help="PR #114's 'PiPER Sandbox Scripts/Doser Assembly' folder")
    ap.add_argument("--out", default=str(HERE / "layout" / "pr114_check.json"))
    a = ap.parse_args()
    sys.path.insert(0, a.pr114)
    import poses as P            # PR #114 (it puts PR #83's folder on the path)
    from poses import C, K, S
    base = {k: getattr(C, k) for k in ("WALL_EXPECTED", "WALL_BASE_MM", "RACK_EXPECTED", "RACK_CAP_MM", "EASE_MM",
                                       "CLIP_TAB_MM", "TRAVEL_Z_MM", "SLOW_LAST_MM")}
    j6_pr83 = tuple(S.J6_RANGE_DEG)
    out = {"_method": __doc__.split("\n\n")[1].replace("\n", " "), "pr114_tcp_mm": C.TCP_MM,
           "travel_z_mm": C.TRAVEL_Z_MM, "j5_max_deg": C.J5_MAX_DEG, "decks": {}}
    for deck in DECKS:
        info = json.loads((HERE / "layout" / f"deck-{deck}.json").read_text())
        st = info["pr114_clip_settings"]
        for k, v in base.items():
            setattr(C, k, v)
        for k, v in st.items():
            setattr(C, k, tuple(v) if isinstance(v, list) else v)
        # version B assumes J6 may go to +60 (if the camera's cable allows it): check each deck in its own window
        S.J6_RANGE_DEG = tuple(info.get("j6_window_deg", j6_pr83))
        pl = P.places()
        rows = {}
        seed = None
        press = C.CLIP_LEG_MM + C.LET_GO_GAP_MM + C.FINGERTIP_OVER_CAP_MM + C.PRESS_PAST_SEATED_MM
        wanted = {"rack: pick": pl["rack"], "rack: travel height": (*pl["rack"][:2], C.TRAVEL_Z_MM, pl["rack"][3]),
                  "wall: let go": pl["wall"], "wall: travel height": (*pl["wall"][:2], C.TRAVEL_Z_MM, pl["wall"][3]),
                  "wall: bottom of the press": (pl["wall"][0], pl["wall"][1], pl["wall"][2] - press, pl["wall"][3])}
        for name, (x, y, z, yaw) in wanted.items():
            try:
                q = P.solve(seed, (x, y, z), yaw)
                bad = P.checks(q, clip=name.startswith("wall"))
                rows[name] = {"tcp_mm": [round(x, 1), round(y, 1), round(z, 2)], "fingers_deg": round(yaw, 1),
                              "joints_deg": [round(v, 1) for v in q], "problems": bad,
                              "j6_room_deg": round(min(q[5] - S.J6_RANGE_DEG[0], S.J6_RANGE_DEG[1] - q[5]), 1),
                              "j5_room_deg": round(C.J5_MAX_DEG - q[4], 1),
                              "j1_room_deg": round(min(q[0] - S.J1_RANGE_DEG[0], S.J1_RANGE_DEG[1] - q[0]), 1)}
                seed = q
            except Exception as e:  # noqa: BLE001  (kinematics.IKError and friends: report, go on)
                rows[name] = {"tcp_mm": [round(x, 1), round(y, 1), round(z, 2)], "fingers_deg": round(yaw, 1),
                              "error": str(e)}
        ok = all(not r.get("error") and not r.get("problems") for r in rows.values())
        out["decks"][deck] = {"settings": st, "j6_window_deg": list(S.J6_RANGE_DEG), "travel_z_mm": C.TRAVEL_Z_MM,
                              "ok": ok, "places": rows}
        print(f"== {deck} (J6 window {S.J6_RANGE_DEG[0]:+.0f}..{S.J6_RANGE_DEG[1]:+.0f}, travel height "
              f"{C.TRAVEL_Z_MM:g} mm): "
              f"{'every place solves and passes' if ok else 'PROBLEMS'}")
        for name, r in rows.items():
            if "error" in r:
                print(f"  {name:28s} {r['tcp_mm']}  {r['error']}")
            else:
                print(f"  {name:28s} {r['tcp_mm']} fingers {r['fingers_deg']:+.1f}  J {r['joints_deg']}  "
                      f"room: J6 {r['j6_room_deg']} J5 {r['j5_room_deg']} J1 {r['j1_room_deg']}  {r['problems'] or ''}")
    S.J6_RANGE_DEG = j6_pr83
    for k, v in base.items():  # PR #114's own settings again (A's deck lowers TRAVEL_Z_MM)
        setattr(C, k, v)
    # J5 pointing straight down at the travel height, by distance out: where a fixture can move to on Monday if its
    # spot turns out to be off (the fingers' direction doesn't change J5)
    scan = {}
    for r in range(180, 321, 10):
        try:
            q = P.solve(None, (float(r), 0.0, C.TRAVEL_Z_MM), 0.0)
            scan[r] = round(q[4], 1)
        except Exception as e:  # noqa: BLE001
            scan[r] = str(e)[:60]
    out["j5_at_travel_height_by_r_mm"] = scan
    print("J5 at the travel height (TCP %.0f mm) by distance out:" % C.TRAVEL_Z_MM,
          ", ".join(f"{r}: {v}" for r, v in scan.items()))
    pathlib.Path(a.out).write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
