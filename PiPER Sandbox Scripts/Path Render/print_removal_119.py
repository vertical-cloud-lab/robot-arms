"""Issue 119's print removal, rendered with the real arm, gripper, sleeves, camera mount and
parts, after checking that planned path for collisions and reach (issue 127).

    # 1. the planned path: the planner's own dry run on the simulated arm (no hardware)
    git worktree add /tmp/prb 6bfc58d
    (cd "/tmp/prb/PiPER Sandbox Scripts/Print Removal" &&
     python3 remove_parts.py --dry-run --no-gate --trace /tmp/trace.json)
    # 2. checks, then the video (the checks run first, every time, and are written to --report)
    MUJOCO_GL=egl python3 print_removal_119.py --pr-dir "/tmp/prb/PiPER Sandbox Scripts/Print Removal" \
        --trace /tmp/trace.json --report checks_119.json --out print_removal_119.mp4

What is real and what is approximate is in README.md and on the video's first card. In short:
the joint path, the arm, the gripper, the sleeves, the camera mount, the plate pose and the
three printed parts are the real ones; the A1 mini is a box model (Bambu publishes no CAD),
the table is a plain slab, and which side of the hand the camera mount is on is not known.
Needs numpy, trimesh, python-fcl, fast_simplification, cadquery (once, to tessellate the two
STEP files), mujoco (EGL), Pillow and ffmpeg.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import trimesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import arm_scene as AS  # noqa: E402

PLANNER_COMMIT = "6bfc58d"   # claude/lab-campaign-print-removal, the commit the trace was made at
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
WHITE, GREY, ALU, DARK, BLACK, BRASS, PEI = ((0.90, 0.90, 0.88, 1), (0.55, 0.56, 0.58, 1), (0.72, 0.73, 0.75, 1),
                                             (0.22, 0.22, 0.24, 1), (0.05, 0.05, 0.06, 1), (0.80, 0.62, 0.25, 1),
                                             (0.45, 0.36, 0.22, 1))   # Bambu's textured PEI plate is bronze
PART_RGBA = (0.13, 0.13, 0.14, 1)      # the housing and clips printed in black PLA (#119)
RED, AMBER = (0.95, 0.12, 0.10, 1), (1.0, 0.62, 0.05, 1)


# ------------------------------------------------------------------------------ the planner
def load_planner(pr_dir: str):
    pr_dir = os.path.abspath(pr_dir)
    sys.path.insert(0, pr_dir)
    sys.path.insert(0, os.path.join(os.path.dirname(pr_dir), "Arm Control"))
    import pr_kin as K  # noqa: PLC0415
    import pr_settings as S  # noqa: PLC0415
    import remove_parts as RP  # noqa: PLC0415
    import Up_and_Down as UD  # noqa: PLC0415
    return S, K, RP, UD


def load_trace(path: str) -> dict:
    op = gzip.open if path.endswith(".gz") else open
    with op(path, "rt") as f:
        tr = json.load(f)
    cols = tr["columns"]
    rows = tr["trace"]
    return dict(t=np.array([r[0] for r in rows], float), step=[r[1] for r in rows],
                q=np.array([r[2:8] for r in rows], float),
                grip=np.array([r[cols.index("gripper_mm")] for r in rows], float),
                events={label: when for when, label in tr["events"]})


# ------------------------------------------------------------------------------ the cell
def plate_matrix(S, pose=None) -> np.ndarray:
    x0, y0, z0, yaw = pose or S.PLATE_POSE
    return AS.T((x0, y0, z0), AS.rot_z(yaw))


def a1_mini_boxes(S) -> list:
    """The A1 mini as boxes in plate coordinates (mm; Z from the plate's top), parked as the
    planner assumes: bed fully forward, toolhead at X -13, Y 180, nozzle 163 mm up.

    APPROXIMATE. Bambu publishes no CAD of the A1 mini. The sizes are byu-vcl's spec model
    (lab-models/cad/equipment.py at bdb25d3: Bambu's 347 x 315 x 365 mm envelope and outline
    drawing), re-anchored to what the planner measured from mpzy's calibrated camera
    (pr_settings.py): the plate pose, the gantry's underside 48 mm above the nozzle, the screen
    at the plate's front right and the Z column behind its right edge."""
    tb = -S.PLATE_POSE[2]          # the table, in plate Z
    return [
        ("A1 mini base (Y rail)", (49.5, -2.0, tb), (131.5, 293.0, tb + 51.0), WHITE),
        ("A1 mini column base", (179.5, -12.0, tb), (254.5, 303.0, tb + 51.0), WHITE),
        ("A1 mini base cross", (123.5, 168.0, tb), (183.5, 248.0, tb + 28.0), GREY),
        ("A1 mini screen", (192.0, -14.0, tb + 12.0), (242.0, -12.0, tb + 44.0), BLACK),
        ("A1 mini bed carriage", (52.5, 22.0, tb + 51.0), (128.5, 162.0, -12.0), GREY),
        ("A1 mini heatbed", (-3.5, -3.5, -7.0), (187.5, 187.5, -1.0), ALU),
        ("A1 mini Z column", (191.5, 232.0, tb + 51.0), (243.5, 274.0, tb + 359.0), WHITE),
        ("A1 mini column cap", (189.5, 230.0, tb + 359.0), (245.5, 276.0, tb + 365.0), GREY),
        ("A1 mini gantry", (-58.5, 206.0, 211.0), (200.5, 230.0, 232.0), ALU),
        ("A1 mini Z carriage", (198.5, 224.0, 189.0), (237.5, 282.0, 256.0), WHITE),
        ("A1 mini X motor", (236.5, 222.0, 199.0), (298.5, 284.0, 261.0), WHITE),
        ("A1 mini arm end cap", (-61.5, 202.0, 156.0), (-41.5, 230.0, 237.0), GREY),
        ("A1 mini toolhead", (-45.5, 154.0, 175.0), (19.5, 206.0, 281.0), WHITE),
        ("A1 mini hotend", (-18.0, 175.0, 163.0), (-8.0, 185.0, 175.0), BRASS),
        ("A1 mini extruder", (-27.0, 165.0, 281.0), (1.0, 195.0, 321.0), GREY),
    ]


def box_mesh(lo, hi) -> trimesh.Trimesh:
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    return trimesh.creation.box(extents=hi - lo, transform=AS.T((hi + lo) / 2))


def build_env(S, RP) -> dict:
    """{name: (mesh in arm frame (mm), rgba, group)} of everything that doesn't move."""
    P = plate_matrix(S)
    env = {}
    for name, lo, hi, rgba in a1_mini_boxes(S):
        m = box_mesh(lo, hi)
        m.apply_transform(P)
        env[name] = (m, rgba, "printer")
    plate = box_mesh((0, 0, -1.0), (S.PLATE_SIZE_MM, S.PLATE_SIZE_MM, 0.0))
    plate.apply_transform(P)
    env["build plate"] = (plate, PEI, "plate")
    table = box_mesh((-450, -900, -30.0), (950, 650, 0.0))
    env["table"] = (table, (0.80, 0.70, 0.55, 1), "table")
    for name, part in RP.load_parts().items():
        m = trimesh.Trimesh(np.asarray(part["v"], float), np.asarray(part["t"]), process=True)
        m.apply_transform(P)
        env[f"part {name}"] = (m, PART_RGBA, "parts")
    return env


def grip_turn(K) -> float:
    """Turn of the gripper about the tool axis (deg) that closes its fingers along pr_kin's
    FINGER_AXIS, the direction PR #83 measured on the arm. The URDF's link6 is piper_sdk's
    flange frame (checked in main), so FINGER_AXIS is already in link6's frame."""
    a = K.FINGER_AXIS
    return math.degrees(math.atan2(-a[0], a[1]))


# ------------------------------------------------------------------------------ poses
class Path_:
    """The arm's state at any time of the trace: joints, sleeve gap, the housing's pose."""

    def __init__(self, S, tr, arm: AS.Arm, hand: AS.Hand):
        self.S, self.tr, self.arm, self.hand = S, tr, arm, hand
        self.t = tr["t"]
        self.t_grip = tr["events"].get("gripped housing")
        self.t_free = tr["events"].get("let go of housing")
        P = plate_matrix(S)
        self.H0 = P
        self.rel = None
        if self.t_grip is not None:
            self.rel = np.linalg.inv(self.flange(self.t_grip)) @ P

    def q(self, tt):
        return [float(np.interp(tt, self.t, self.tr["q"][:, j])) for j in range(6)]

    def gap(self, tt):
        return max(float(np.interp(tt, self.t, self.tr["grip"])) - self.S.GRIPPER_CLOSED_READING_MM, 0.0)

    def step(self, tt):
        return self.tr["step"][min(int(np.searchsorted(self.t, tt)), len(self.t) - 1)]

    def flange(self, tt):
        return self.arm.poses(self.q(tt))["link6"]

    def housing(self, tt):
        """The housing's plate-frame mesh -> arm frame, and whether the gripper holds it."""
        if self.rel is None or tt < self.t_grip:
            return self.H0, False
        if self.t_free is None or tt < self.t_free:
            return self.flange(tt) @ self.rel, True
        H = self.flange(self.t_free) @ self.rel
        H = H.copy()
        H[2, 3] -= self.S.SET_DOWN_GAP_MM   # let go 4 mm above the table: it drops onto it
        return H, False

    def pieces(self, tt):
        """[(name, mesh, 4x4 to arm frame, rgba)] of everything that moves."""
        q = self.q(tt)
        L = self.arm.poses(q)
        out = [(n, self.arm.meshes[n], L[n], (0.12, 0.12, 0.13, 1) if n != "base_link" else (0.10, 0.10, 0.11, 1))
               for n in self.arm.links]
        F = L["link6"]
        for n, mesh, M, rgba in self.hand.pieces(self.gap(tt)):
            out.append((n, mesh, F @ M, rgba))
        return out


# ------------------------------------------------------------------------------ checks
CHECK_GROUPS = ("printer", "plate", "table", "parts")


def env_group(name, group):
    """The heatbed and its carriage are under the plate: they go with it, not the printer."""
    return "plate" if name in ("A1 mini heatbed", "A1 mini bed carriage") else group


def run_checks(S, K, UD, tr, arm, hand, env, path, dt=0.2) -> tuple:
    """Collision, clearance, joint-limit and reach checks on the planned path, with the full
    meshes (no simplification). Returns (report, per-time flags for colouring the video)."""
    rep = dict(planner_commit=PLANNER_COMMIT, samples_every_s=dt, problems=[], notes=[])
    t0 = time.time()
    # --- the model agrees with the planner's kinematics
    idx = np.linspace(0, len(tr["t"]) - 1, 400).astype(int)
    fk_mm = arm.check_fk([tr["q"][i] for i in idx], UD.fk)
    rep["urdf_vs_piper_sdk_fk_mm"] = round(fk_mm, 3)
    if fk_mm > 0.5:
        rep["problems"].append(f"AgileX's URDF and piper_sdk's FK disagree by up to {fk_mm:.2f} mm on this path")
    # --- joint limits: AgileX's (the URDF) and the lab's
    lab = {1: S.J1_RANGE_DEG, 5: (-70.0, S.J5_MAX_DEG), 6: S.J6_RANGE_DEG}
    moving = np.array([not st.startswith(("rest", "rise", "park")) for st in tr["step"]])
    rows = []
    for j in range(6):
        lo, hi = arm.limits()[j]
        qa = tr["q"][:, j]
        qm = qa[moving] if moving.any() else qa
        row = dict(joint=f"J{j + 1}", path_min=round(float(qa.min()), 2), path_max=round(float(qa.max()), 2),
                   urdf=(round(lo, 1), round(hi, 1)))
        if qm.min() < lo - 0.05 or qm.max() > hi + 0.05:
            rep["problems"].append(f"J{j + 1} leaves AgileX's URDF limits ({lo:.1f}..{hi:.1f}) while moving: "
                                   f"{qm.min():.1f}..{qm.max():.1f}")
        elif qa.min() < lo - 0.05 or qa.max() > hi + 0.05:
            rep["notes"].append(f"J{j + 1} reads {qa.min():.1f}..{qa.max():.1f} on the rest, outside AgileX's URDF limits "
                                f"({lo:.1f}..{hi:.1f}); the planner widens the firmware limit by up to 4 deg for the rest")
        if j + 1 in lab:
            llo, lhi = lab[j + 1]
            row["lab"] = (llo, lhi)
            if qm.min() < llo - 0.05 or qm.max() > lhi + 0.05:
                rep["problems"].append(f"J{j + 1} leaves the lab's window ({llo:g}..{lhi:g}) while moving: "
                                       f"{qm.min():.1f}..{qm.max():.1f}")
            elif qa.min() < llo - 0.05 or qa.max() > lhi + 0.05:
                rep["notes"].append(f"J{j + 1} reads {qa.min():.1f}..{qa.max():.1f} at rest, just outside the lab's "
                                    f"{llo:g}..{lhi:g}: the arm's resting reading, not a planned move")
        rows.append(row)
    j4 = float(np.abs(tr["q"][moving, 3]).max())
    if j4 > 0.05:
        rep["problems"].append(f"J4 is not held at 0 while moving: up to {j4:.2f} deg")
    rep["joint_limits"] = rows
    # --- the real sleeves against the planner's model of them
    sw = float(hand.sleeve.bounds[1][0] - hand.sleeve.bounds[0][0])
    rep["sleeves_cad_vs_planner"] = dict(tip_from_flange_mm=(round(hand.tip_from_flange, 1), S.FINGERTIP_MM),
                                        width_mm=(round(sw, 1), S.SLEEVE_WIDTH_MM))
    if abs(hand.tip_from_flange - S.FINGERTIP_MM) > 2.0:
        rep["problems"].append(
            f"Sleeve tips: {hand.tip_from_flange:.0f} mm from the flange in the CAD (PR #44's sleeves on AgileX's gripper STEP), "
            f"{S.FINGERTIP_MM:.0f} mm in the planner (estimated from a still, PR #83). The render shows the CAD.")
    if abs(sw - S.SLEEVE_WIDTH_MM) > 3.0:
        rep["problems"].append(
            f"Sleeve width: {sw:.0f} mm in the CAD (the cradle along the tube), {S.SLEEVE_WIDTH_MM:.0f} mm in the planner "
            f"(estimated). The planner's grasp and clearance checks use {S.SLEEVE_WIDTH_MM:.0f}.")
    # --- collision and clearance, every dt of the path
    C = AS.Clearance()
    for n, (m, _, g) in env.items():
        if n != "part body":    # the housing moves: checked on its own below
            C.add_static(n, m, env_group(n, g))
    housing = env["part body"][0].copy()
    housing.apply_transform(np.linalg.inv(path.H0))    # back to plate coordinates
    C.add_static("housing, before the grip", housing, "housing before", path.H0)
    if path.t_free is not None:
        C.add_static("housing, after letting go", housing, "housing after", path.housing(path.t_free + 1.0)[0])
    links = ("link1", "link2", "link3", "link4", "link5", "link6")
    times = np.arange(tr["t"][0], tr["t"][-1] + 1e-9, dt)
    margin = {"printer": S.KEEPOUT_MARGIN_MM, "plate": S.PLATE_CLEARANCE_MM, "table": S.TABLE_CLEARANCE_MM,
              "parts": S.PART_CLEARANCE_MM, "housing": S.PART_SELF_CLEARANCE_MM, "arm": 0.5}
    worst = {}
    per_time = []
    t_grip = path.t_grip if path.t_grip is not None else 1e9
    t_free = path.t_free if path.t_free is not None else 1e9
    inside_spans = {}

    def lim(piece, against, tt):
        if against == "plate" and piece.startswith("finger"):
            return S.FINGER_PLATE_CLEARANCE_MM          # the tips may go this low to grasp
        if piece == "carried housing":
            if against == "plate":
                return 0.5 * S.PARTS[0]["lift_mm"] if path.step(tt).startswith(("lift", "out with")) else S.CARRY_Z_MM
            if against == "table":
                return 0.0 if path.step(tt).startswith(("set down", "let go")) else S.TABLE_CLEARANCE_MM
        return margin[against]

    def note(piece, against, d, tt, obj, here):
        key = (piece, against)
        L_ = lim(piece, against, tt)
        if key not in worst or d < worst[key][0]:
            worst[key] = (float(d), float(tt), obj, L_)
        if d < L_ and (piece not in here or d < here[piece][0]):
            here[piece] = (round(float(d), 2), against, obj)

    for tt in times:
        P = arm.poses(path.q(tt))
        F = P["link6"]
        here = {}
        movers = [(n, arm.meshes[n], P[n]) for n in links]
        hand_now = [(n, m, F @ M) for n, m, M in hand.check_pieces(path.gap(tt), simple=False)]
        for n, m, M in movers + hand_now:
            for g in CHECK_GROUPS:
                if n == "link1" and g != "printer":
                    continue
                d, obj = C.nearest(n, m, M, g)
                note(n, g, d, tt, obj, here)
        for n, m, M in hand_now:
            if tt < t_grip - 6.0:      # the sleeves keep clear of the part until they close on it
                d, obj = C.nearest(n, m, M, "housing before")
                note(n, "housing", d, tt, obj, here)
            elif tt > t_free + 2.0:
                d, obj = C.nearest(n, m, M, "housing after")
                note(n, "housing", d, tt, obj, here)
            for ln in ("link3", "link4", "link5"):   # the hand and mount against the arm itself
                d = C.between(n, m, M, ln, arm.meshes[ln], P[ln])
                note(n, "arm", d, tt, ln, here)
        H, held = path.housing(tt)
        if t_grip - 6.0 <= tt <= t_free + 2.0:
            # through the close, the hold and the release: how deep each finger and sleeve
            # would sit inside the housing, drawn at the planned gap (touching is the point;
            # more than 0.5 mm inside means the real one couldn't be there)
            for n, m, M in hand_now:
                if n.startswith("finger"):
                    depth = inside_depth(housing, H, m, M)
                    key = (n, "housing (depth)")
                    if key not in worst or -depth < worst[key][0]:
                        worst[key] = (-depth, float(tt), "housing", -0.5)
                    if depth > 0.5:
                        span = inside_spans.setdefault(n, [float(tt), float(tt)])
                        span[1] = float(tt)
                        if n not in here or -depth < here[n][0]:
                            here[n] = (round(-depth, 1), "housing", "housing")
        if held:
            for g in ("printer", "parts", "table"):
                d, obj = C.nearest("carried housing", housing, H, g)
                note("carried housing", g, d, tt, obj, here)
            if tt > t_grip + 13.0:   # once the rock is over and the lift has started
                d, obj = C.nearest("carried housing", housing, H, "plate")
                note("carried housing", "plate", d, tt, obj, here)
        per_time.append((float(tt), here))
    rep["clearances"] = sorted(
        [dict(piece=k[0], against=k[1], closest_mm=round(v[0], 1), at_s=round(v[1], 1), step=path.step(v[1]),
              object=v[2], limit_mm=v[3]) for k, v in worst.items()], key=lambda r: r["closest_mm"])
    for r in rep["clearances"]:
        if r["against"] == "housing (depth)":
            if r["closest_mm"] < r["limit_mm"]:
                a_, b_ = inside_spans[r["piece"]]
                rep["problems"].append(f"{r['piece']} is drawn up to {-r['closest_mm']:.1f} mm inside the housing from t = {a_:.1f} "
                                       f"to {b_:.1f} s ({path.step(a_)} to {path.step(b_)}), at the planned gap: the real "
                                       f"sleeve would stop on the part first")
            continue
        if r["closest_mm"] <= 0.0:
            rep["problems"].append(f"COLLISION: {r['piece']} touches or enters {r['object']} at t = {r['at_s']:.1f} s ({r['step']})")
        elif r["closest_mm"] < r["limit_mm"]:
            rep["problems"].append(f"{r['piece']} comes {r['closest_mm']:.1f} mm from {r['object']} at t = {r['at_s']:.1f} s "
                                   f"({r['step']}), inside the planner's {r['limit_mm']:g} mm")
    # --- the grasp itself, with the CAD sleeves
    g = grasp_check(S, path, hand, housing, C)
    rep["grasp"] = g
    if g:
        if g["first_contact_gap_mm"] is None:
            rep["problems"].append(f"At the grip the CAD sleeves never touch the housing, even at the planned {g['planned_gap_mm']:.0f} mm gap")
        elif g["first_contact_gap_mm"] > g["planned_gap_mm"] + 1.0:
            rep["problems"].append(
                f"Grip: closing, the CAD sleeves first touch the housing at a {g['first_contact_gap_mm']:.1f} mm gap "
                f"({g['first_contact_piece']}, at plate X {g['contact_plate_xyz'][0]:.0f}, Y {g['contact_plate_xyz'][1]:.0f}, "
                f"{g['contact_plate_xyz'][2]:.0f} mm up the {housing.bounds[1][2]:.0f} mm part), not on its wall at the "
                f"planned {g['planned_gap_mm']:.1f} mm. The planner aims the 28 mm sleeves at the flat stretch between "
                f"the bosses (Y 76-124); the CAD's are 48 mm wide. A parallel gripper stops when one sleeve meets the part.")
        rep["notes"].append(f"At the grip the CAD sleeves' lowest point is {g['tip_above_plate_mm']:.1f} mm above the plate "
                            f"(planned: {g['planned_tip_mm']:g} mm)")
    rep["check_seconds"] = round(time.time() - t0, 1)
    return rep, per_time


_SAMPLES = {}


def inside_depth(part, Tp, mesh, Tm, n=2500) -> float:
    """How far (mm) points on `mesh` (at Tm) reach inside the watertight `part` (at Tp); 0 if none."""
    key = id(mesh)
    if key not in _SAMPLES:
        _SAMPLES[key] = np.asarray(mesh.sample(n, seed=1), float)  # seeded: same numbers every run
    pts = trimesh.transform_points(_SAMPLES[key], np.linalg.inv(Tp) @ Tm)
    lo, hi = part.bounds
    near = np.all((pts > lo - 1.0) & (pts < hi + 1.0), axis=1)
    if not near.any():
        return 0.0
    pts = pts[near]
    inside = part.contains(pts)
    if not inside.any():
        return 0.0
    _, d, _ = trimesh.proximity.closest_point(part, pts[inside])
    return float(d.max())


def grasp_check(S, path, hand, housing_plate, C) -> dict | None:
    """At the moment the fingers have closed: close the CAD sleeves from the planned opening
    toward the planned gap and find where one first meets the housing, and where."""
    if path.t_grip is None:
        return None
    tt = path.t_grip
    F = path.flange(tt)
    planned = path.gap(tt)
    part = next(p for p in S.PARTS if p["name"] == "housing")
    first = None
    for gap in np.arange(part["open_mm"], planned - 0.01, -0.25):
        for n, mesh, M, _ in hand.pieces(gap):
            if not n.startswith(("sleeve", "finger")):
                continue
            d, _ = C.nearest(f"grasp {n}", mesh, F @ M, "housing before")
            if d <= 0.0:
                first = (float(gap), n, F @ M, mesh)
                break
        if first:
            break
    contact = None
    if first:
        # where: the housing's vertices closest to that sleeve
        pts = trimesh.transform_points(housing_plate.vertices, path.H0)
        sl = first[3].copy()
        sl.apply_transform(first[2])
        _, dist, _ = trimesh.proximity.closest_point(sl, pts)
        k = int(np.argmin(dist))
        contact = [round(float(v), 1) for v in housing_plate.vertices[k]]
    low = min(float(trimesh.transform_points(mesh.vertices, F @ M)[:, 2].min())
              for n, mesh, M, _ in hand.pieces(planned) if n.startswith("sleeve"))
    return dict(at_s=round(tt, 2), planned_gap_mm=round(planned, 2),
                first_contact_gap_mm=None if not first else round(first[0], 2),
                first_contact_piece=None if not first else first[1], contact_plate_xyz=contact,
                tip_above_plate_mm=round(low - S.PLATE_TOP_Z, 1), planned_tip_mm=part["tip_z"])


def keepout_check(S, path, hand, arm, times) -> list:
    """The planner's own keep-out boxes (pr_settings.KEEP_OUT_BOXES) against the real hand and
    links 3-6: how close each comes, against the margin the planner keeps from that box."""
    C = AS.Clearance()
    for n, b in S.KEEP_OUT_BOXES.items():
        C.add_static(n, box_mesh(b[:3], b[3:]), "keepout")
    best = {}
    for tt in times:
        P = arm.poses(path.q(tt))
        F = P["link6"]
        movers = [(n, arm.meshes[n], P[n]) for n in ("link3", "link4", "link5", "link6")]
        movers += [(n, m, F @ M) for n, m, M in hand.check_pieces(path.gap(tt))]
        for n, m, M in movers:
            for box in S.KEEP_OUT_BOXES:
                d, _ = C.nearest(n, m, M, "keepout", names=(box,))
                if box not in best or d < best[box][0]:
                    best[box] = (d, tt, n)
    out = []
    for box, (d, tt, n) in sorted(best.items(), key=lambda kv: kv[1][0]):
        out.append(dict(box=box, closest_mm=round(d, 1), at_s=round(tt, 1), step=path.step(tt), piece=n,
                        planner_margin_mm=S.KEEPOUT_MARGINS.get(box, S.KEEPOUT_MARGIN_MM)))
    return out


# ------------------------------------------------------------------------------ rendering
def VIEWS(S):
    """Virtual cameras besides the calibrated front one: (name, position, target, fovy), mm."""
    grasp = S.plate_to_arm(62.0, 100.0, 30.0)
    return [("grasp", (grasp[0] + 60.0, grasp[1] - 330.0, grasp[2] + 120.0), grasp, 38),
            ("bed", (560.0, -200.0, 250.0), S.plate_to_arm(70.0, 95.0, 30.0), 50)]


def scene_xml(env, sample_pieces, workdir: Path, S, cal, size) -> str:
    import xml.etree.ElementTree as ET
    w, h = size
    root = ET.Element("mujoco", model="print removal 119, issue 127")
    ET.SubElement(root, "compiler", angle="radian", autolimits="true")
    vis = ET.SubElement(root, "visual")
    ET.SubElement(vis, "global", offwidth=str(2 * w), offheight=str(2 * h))
    ET.SubElement(vis, "quality", shadowsize="8192", offsamples="8")
    ET.SubElement(vis, "map", znear="0.01", zfar="8", shadowclip="1.5", shadowscale="0.5")
    ET.SubElement(vis, "headlight", ambient="0.32 0.32 0.32", diffuse="0.18 0.18 0.18", specular="0 0 0")
    asset = ET.SubElement(root, "asset")
    ET.SubElement(asset, "texture", name="sky", type="skybox", builtin="gradient", rgb1="0.93 0.92 0.89",
                  rgb2="0.74 0.73 0.70", width="256", height="256")
    ET.SubElement(asset, "texture", name="wood", type="2d", builtin="flat", rgb1="0.86 0.76 0.60",
                  rgb2="0.80 0.70 0.55", width="512", height="512", mark="random", random="0.05", markrgb="0.78 0.66 0.50")
    ET.SubElement(asset, "material", name="wood", texture="wood", texrepeat="4 4", specular="0.05", shininess="0.1")
    world = ET.SubElement(root, "worldbody")
    ET.SubElement(world, "light", pos="0.3 -0.3 1.8", dir="0 0.15 -1", diffuse="0.55 0.55 0.55", directional="true",
                  castshadow="true")
    ET.SubElement(world, "light", pos="1.0 0.8 1.0", dir="-0.6 -0.5 -0.6", diffuse="0.25 0.25 0.25", directional="true",
                  castshadow="false")
    ET.SubElement(world, "light", pos="-0.6 -0.8 0.8", dir="0.5 0.6 -0.4", diffuse="0.12 0.12 0.12", directional="true",
                  castshadow="false")

    def fmt(v):
        return " ".join(f"{x:.6g}" for x in v)

    def add_mesh(name, mesh, rgba, body_attrs, material=None):
        path = workdir / f"{abs(hash(name))}.stl"
        if not path.exists():
            AS.write_stl(path, mesh, 0.001)
        mname = f"m_{len(asset)}"
        ET.SubElement(asset, "mesh", name=mname, file=str(path), inertia="shell")
        b = ET.SubElement(world, "body", name=name, **body_attrs)
        g = dict(type="mesh", mesh=mname, rgba=fmt(rgba), contype="0", conaffinity="0", name=f"g {name}")
        if material:
            g["material"] = material
            g.pop("rgba")
        ET.SubElement(b, "geom", **g)

    for n, (m, rgba, grp) in env.items():
        if n == "part body":
            continue
        add_mesh(n, m, rgba, {}, material="wood" if n == "table" else None)
    housing = env["part body"][0].copy()
    housing.apply_transform(np.linalg.inv(plate_matrix(S)))
    add_mesh("housing", housing, PART_RGBA, {"mocap": "true"})
    for n, mesh, M, rgba in sample_pieces:
        add_mesh(n, mesh, rgba, {"mocap": "true"})
    T = np.array(cal["cam_in_arm"], float)
    fovy = math.degrees(2 * math.atan(cal["image_size"][1] / 2 / cal["K"][1][1]))
    ET.SubElement(world, "camera", name="front", pos=fmt(T[:3, 3] / 1000),
                  xyaxes=fmt(np.concatenate([T[:3, 0], -T[:3, 1]])), fovy=f"{fovy:.3f}")
    for name, pos, target, fov in VIEWS(S):
        pos, target = np.array(pos) / 1000, np.array(target) / 1000
        f = target - pos
        f /= np.linalg.norm(f)
        x = np.cross(f, [0, 0, 1.0])
        x /= np.linalg.norm(x)
        y = np.cross(x, f)
        ET.SubElement(world, "camera", name=name, pos=fmt(pos), xyaxes=fmt(np.concatenate([x, y])), fovy=str(fov))
    path = workdir / "scene.xml"
    ET.ElementTree(root).write(path)
    return str(path)


_W = {}


def _init_worker(cfg):
    os.environ.setdefault("MUJOCO_GL", "egl")
    import mujoco
    S, K, RP, UD = load_planner(cfg["pr_dir"])
    arm = AS.Arm()
    hand = AS.Hand(cfg["turn"])
    tr = load_trace(cfg["trace"])
    path = Path_(S, tr, arm, hand)
    model = mujoco.MjModel.from_xml_path(cfg["xml"])
    data = mujoco.MjData(model)
    w, h = cfg["size"]
    _W.update(mujoco=mujoco, S=S, path=path, model=model, data=data, cfg=cfg,
              front=mujoco.Renderer(model, height=2 * h, width=2 * w), view=mujoco.Renderer(model, height=h, width=w),
              per_time=cfg["per_time"])


def _quat(R):
    import mujoco
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.asarray(R, float).reshape(9))
    return q


def _render(job):
    i, tt, out = job
    from PIL import Image, ImageDraw, ImageFont
    mj, model, data, path, cfg, S = (_W[k] for k in ("mujoco", "model", "data", "path", "cfg", "S"))
    w, h = cfg["size"]
    flags = {}
    if _W["per_time"]:
        ts = [p[0] for p in _W["per_time"]]
        k = min(int(np.searchsorted(ts, tt)), len(ts) - 1)
        flags = _W["per_time"][k][1]
    for n, mesh, M, rgba in path.pieces(tt):
        bid = model.body(n).mocapid[0]
        data.mocap_pos[bid] = M[:3, 3] / 1000
        data.mocap_quat[bid] = _quat(M[:3, :3])
        gid = model.geom(f"g {n}").id
        grp = n if n.startswith("link") else path.hand.group_of(n)
        col = rgba
        if grp in flags:
            d = flags[grp][0]
            col = RED if d <= 0 else AMBER
        model.geom_rgba[gid] = col
    H, held = path.housing(tt)
    if "carried housing" in flags:
        model.geom_rgba[model.geom("g housing").id] = RED if flags["carried housing"][0] <= 0 else AMBER
    else:
        model.geom_rgba[model.geom("g housing").id] = PART_RGBA
    bid = model.body("housing").mocapid[0]
    data.mocap_pos[bid] = H[:3, 3] / 1000
    data.mocap_quat[bid] = _quat(H[:3, :3])
    mj.mj_kinematics(model, data)
    mj.mj_camlight(model, data)
    fr = _W["front"]
    fr.update_scene(data, camera="front")
    big = Image.fromarray(fr.render())
    cx, cy = round(0.06 * 2 * w), round(0.15 * 2 * h)
    v1 = big.crop((cx, cy, cx + w, cy + h))
    vr = _W["view"]
    vr.update_scene(data, camera=cfg.get("view2", "grasp"))
    v2 = Image.fromarray(vr.render())
    img = Image.new("RGB", (2 * w, h + 64), (16, 16, 18))
    img.paste(v1, (0, 34))
    img.paste(v2, (w, 34))
    d = ImageDraw.Draw(img)
    f1 = ImageFont.truetype(FONT, 18)
    f2 = ImageFont.truetype(FONT, 14)
    mm, ss = divmod(int(tt - path.t[0]), 60)
    d.text((10, 7), path.step(tt), font=f1, fill=(255, 255, 255))
    d.text((2 * w - 10, 7), f"planned time {mm}:{ss:02d}   sleeve gap {path.gap(tt):.0f} mm   shown at {cfg['speed']:g}x",
           font=f1, fill=(255, 255, 255), anchor="ra")
    for x0, label in ((0, "front camera's calibrated view (cropped 2x)"),
                      (w, "close-up of the grasp, looking along the housing's wall" if cfg.get("view2", "grasp") == "grasp"
                       else "close-up of the bed")):
        bb = d.textbbox((x0 + 10, h + 28), label, font=f2, anchor="ld")
        d.rectangle([bb[0] - 5, bb[1] - 3, bb[2] + 5, bb[3] + 3], fill=(0, 0, 0))
        d.text((x0 + 10, h + 28), label, font=f2, fill=(235, 235, 235), anchor="ld")
    d.text((10, h + 56), cfg["footer"], font=f2, fill=(200, 200, 200), anchor="ld")
    if flags:
        worst = min(flags.items(), key=lambda kv: kv[1][0])
        txt = (f"{worst[0]}: {worst[1][0]:.1f} mm from {worst[1][2]}" if worst[1][0] > 0
               else f"{worst[0]}: touching or inside {worst[1][2]}")
        bb = d.textbbox((2 * w - 10, h + 4), txt, font=f2, anchor="rd")
        d.rectangle([bb[0] - 5, bb[1] - 3, bb[2] + 5, bb[3] + 3], fill=(0, 0, 0))
        d.text((2 * w - 10, h + 4), txt, font=f2, fill=(255, 170, 50) if worst[1][0] > 0 else (255, 90, 80), anchor="rd")
    img.save(out, quality=92)
    return i


def card(lines, size, out, title=None):
    """A card the size of a frame. A line starting with '!' is amber. Lines wrap to the card's width (a '- ' item
    keeps a hanging indent), and the type shrinks until every line fits."""
    from PIL import Image, ImageDraw, ImageFont
    w, h = size
    W, H = 2 * w, h + 64
    img = Image.new("RGB", (W, H), (18, 18, 20))
    d = ImageDraw.Draw(img)
    y = 40
    if title:
        d.text((50, y), title, font=ImageFont.truetype(FONT_B, 30), fill=(255, 255, 255))
        y += 60
    for pt in range(19, 10, -1):
        f = ImageFont.truetype(FONT, pt)
        step = round(1.5 * pt)
        rows = []
        for ln in lines:
            colour = (255, 175, 60) if ln.startswith("!") else (255, 255, 255)
            ln = ln[1:] if ln.startswith("!") else ln
            rows += [(r, colour) for r in wrap_px(ln, f, W - 100)]
        if y + step * len(rows) <= H - 16:
            break
    for r, colour in rows:
        d.text((50, y), r, font=f, fill=colour)
        y += step
    img.save(out, quality=92)


def wrap_px(text, font, width):
    """Greedy word wrap to `width` pixels; a '- ' item's later rows are indented to line up with its text."""
    indent = "    " if text.startswith("- ") else ""
    rows, row = [], ""
    for word in text.split(" "):
        trial = f"{row} {word}" if row else word
        if row and font.getlength(trial) > width:
            rows.append(row)
            row = indent + word
        else:
            row = trial
    rows.append(row)
    return rows


# ------------------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--pr-dir", required=True, help="the 'Print Removal' folder at 6bfc58d")
    ap.add_argument("--trace", required=True, help="remove_parts.py --dry-run --trace output (.json or .json.gz)")
    ap.add_argument("--report", default="checks_119.json")
    ap.add_argument("--out", default=None, help="the video (.mp4); left out, only the checks run")
    ap.add_argument("--still", type=float, default=None, help="write one frame at this trace time to --out (.jpg)")
    ap.add_argument("--speed", type=float, default=2.0)
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--size", default="960x540", help="each view")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--mount-side", choices=["a", "b"], default="a",
                    help="which side of the hand the camera mount is drawn on (not known; see README)")
    ap.add_argument("--work", default=None, help="where frames and cards go (a new temporary folder if left out)")
    ap.add_argument("--resume", action="store_true",
                    help="with --work, keep frames already there and render only the missing ones (same trace, size, "
                         "speed and drawing code; delete any frame that should change)")
    ap.add_argument("--reuse-checks", action="store_true",
                    help="reuse --report's checks if the trace and the code are unchanged (for stills)")
    args = ap.parse_args()
    S, K, RP, UD = load_planner(args.pr_dir)
    tr = load_trace(args.trace)
    arm = AS.Arm()
    turn = grip_turn(K) + (180.0 if args.mount_side == "b" else 0.0)
    hand = AS.Hand(turn)
    env = build_env(S, RP)
    path = Path_(S, tr, arm, hand)
    print(f"gripper turned {turn:.1f} deg about the tool axis; sleeve gap {hand.gap_as_modelled:.2f} mm as modelled; "
          f"tips {hand.tip_from_flange:.1f} mm from the flange", flush=True)
    # ---- the checks come first, every time (a still may reuse them for the same trace and code)
    import hashlib
    trace_sha = hashlib.sha256(Path(args.trace).read_bytes()).hexdigest()
    code_sha = hashlib.sha256((Path(__file__).read_bytes() + (HERE / "arm_scene.py").read_bytes())).hexdigest()
    flags_path = Path(args.report).with_suffix(".flags.json.gz")
    if args.reuse_checks and Path(args.report).exists() and flags_path.exists():
        old_rep = json.loads(Path(args.report).read_text())
        if old_rep.get("trace_sha256") == trace_sha and old_rep.get("code_sha256") == code_sha:
            print("reusing the checks in", args.report, flush=True)
            per_time = json.loads(gzip.open(flags_path, "rt").read())
            cfg_render(args, S, tr, env, path, old_rep, per_time, turn)
            return
    rep, per_time = run_checks(S, K, UD, tr, arm, hand, env, path)
    rep["keepout_boxes"] = keepout_check(S, path, hand, arm, np.arange(tr["t"][0], tr["t"][-1], 0.5))
    for r in rep["keepout_boxes"]:
        if r["closest_mm"] < r["planner_margin_mm"]:
            rep["problems"].append(f"Against the planner's own keep-out boxes, the real {r['piece']} comes "
                                   f"{r['closest_mm']:.1f} mm from '{r['box']}' at t = {r['at_s']:.1f} s "
                                   f"(margin {r['planner_margin_mm']:g} mm)")
    # the other side for the camera mount, the one this render doesn't draw
    alt = AS.Hand(turn + 180.0)
    alt_path = Path_(S, tr, arm, alt)
    alt_rep, _ = run_checks(S, K, UD, tr, arm, alt, env, alt_path, dt=0.5)
    rep["mount_other_side"] = dict(turn_deg=round(turn + 180.0, 1),
                                   problems=[p for p in alt_rep["problems"] if "mount" in p],
                                   camera_mount_closest=[c for c in alt_rep["clearances"] if c["piece"] == "camera mount"][:4])
    rep.update(gripper_turn_deg=round(turn, 1), mount_side=args.mount_side,
               sleeve_gap_as_modelled_mm=round(hand.gap_as_modelled, 2), trace_sha256=trace_sha, code_sha256=code_sha)
    Path(args.report).write_text(json.dumps(rep, indent=1, default=float))
    with gzip.open(flags_path, "wt") as f:
        json.dump(per_time, f, default=float)
    print(f"checks: {len(rep['problems'])} problems, report in {args.report}", flush=True)
    for p in rep["problems"]:
        print(" -", p, flush=True)
    if not args.out:
        return
    cfg_render(args, S, tr, env, path, rep, per_time, turn)


def cfg_render(args, S, tr, env, path, rep, per_time, turn):
    # ---- the render
    w, h = (int(v) for v in args.size.split("x"))
    work = Path(args.work or tempfile.mkdtemp(prefix="render119_"))
    (work / "frames").mkdir(parents=True, exist_ok=True)
    cal = json.load(open(os.path.join(args.pr_dir, "front_camera_calibration.json")))
    xml = scene_xml(env, path.pieces(tr["t"][0]), work, S, cal, (w, h))
    footer = (f"Planned path: remove_parts.py --dry-run at {PLANNER_COMMIT}, 25 Hz.  Arm: AgileX URDF meshes.  Gripper: AgileX STEP, "
              f"PR #44 sleeves, PR #10 camera mount.  A1 mini: APPROXIMATE boxes.  Red: touching, amber: inside the planner's margin.")
    cfg = dict(pr_dir=args.pr_dir, trace=args.trace, turn=turn, xml=xml, size=(w, h), speed=args.speed, footer=footer,
               per_time=per_time)
    if args.still is not None:
        _init_worker(cfg)
        _render((0, args.still, args.out))
        print("wrote", args.out)
        return
    times = np.arange(tr["t"][0], tr["t"][-1], args.speed / args.fps)
    jobs = [(i, float(tt), str(work / "frames" / f"f{i:05d}.jpg")) for i, tt in enumerate(times)]
    todo = [j for j in jobs if not (args.resume and Path(j[2]).exists())]
    print(f"{len(todo)} of {len(jobs)} frames to render", flush=True)
    t0 = time.time()
    with Pool(args.jobs, initializer=_init_worker, initargs=(cfg,)) as pool:
        for k, _ in enumerate(pool.imap_unordered(_render, todo, chunksize=8)):
            if k % 200 == 0:
                print(f"{k}/{len(todo)} frames, {time.time() - t0:.0f} s", flush=True)
    # cards: what is real and approximate first, the problems found last
    intro = ["Issue 119's print removal: the planned joint path, replayed on the real arm's CAD.",
             f"Path: remove_parts.py --dry-run --no-gate at {PLANNER_COMMIT} (25 Hz joint trace). Simulation only: the real arm did not move.",
             "Arm: AgileX's URDF meshes (piper_ros, MIT). Matches piper_sdk's FK to "
             f"{rep['urdf_vs_piper_sdk_fk_mm']:.2f} mm on this path.",
             "Gripper: AgileX's 0-100 mm gripper STEP. Sleeves: PR #44's two-shell sleeves as printed in #53.",
             "Camera mount: PR #10's (HQ Camera, Camera Module 3 Wide, Pi 5). Which side of the hand it is on is not known.",
             "Parts: the housing and two clips as sliced (#119), on the plate where the front camera measured it.",
             "!APPROXIMATE: the A1 mini (boxes; Bambu publishes no CAD), the table (a plain slab).",
             "!Not drawn: the AMS lite, its tubes, the cell's frame and its cameras."]
    card(intro, (w, h), work / "intro.jpg", title="What this shows")
    probs = rep["problems"] or ["None found."]
    lines = ["- " + p for p in probs[:9]]
    lines += ["", f"All checks: {Path(args.report).name} (arm, gripper, sleeves, mount and the carried housing against the "
              "printer, plate, table and parts, every 0.2 s; the planner's keep-out boxes; joint limits; the grasp)."]
    card(lines, (w, h), work / "problems.jpg", title=f"Checked before rendering: {len(rep['problems'])} problems")
    lst = work / "list.txt"
    with open(lst, "w") as f:
        f.write(f"file '{work / 'intro.jpg'}'\nduration 7\n")
        f.write(f"file '{work / 'problems.jpg'}'\nduration 9\n")
        for i in range(len(jobs)):
            f.write(f"file '{work / 'frames' / f'f{i:05d}.jpg'}'\nduration {1 / args.fps:.5f}\n")
        f.write(f"file '{work / 'problems.jpg'}'\nduration 8\n")
        f.write(f"file '{work / 'problems.jpg'}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                    "-vf", f"fps={args.fps},format=yuv420p", "-c:v", "libx264", "-crf", "20", "-preset", "medium",
                    "-movflags", "+faststart", args.out], check=True)
    print(f"wrote {args.out} ({len(jobs)} frames in {time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
