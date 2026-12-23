#!/usr/bin/env python3
"""Does anything on the gripper reach the arm when J5 and J6 go to their limits? (#10, 2026-12-23)

The arm is PR #77's digital twin at commit 2600668: AgileX's link meshes (MIT licence, from AgileX's
URDF by way of RosenYin's piper repo and MuJoCo Menagerie), re-expressed in piper_sdk's modified-DH
frames, so DH frame i carries link i with no offset. They are fetched at run time into
cad/.cache/twin/, the same way reference.py fetches AgileX's gripper STEP, and are checked against
the SHA-256 they had on 2026-12-23.

The gripper and everything on it (gripper-STEP frame, mm) go onto DH frame 6, the flange, the way the
MRS 2026 replay put them (docs/media/mrs-2026/scripts/twin_scene.py, `step_to_flange` with sign +1:
cameras on the flange's +y side). J6 is swept all the way round, so that choice can't change a result.

    from arm_sweep import sweep
    res = sweep({"mount": trimesh_in_gripper_frame_mm, ...})

The twin's meshes are coarse (2,500 to 6,000 triangles a link), so clearances are good to a few mm.
Link 6 (AgileX's gripper housing) and the fingers aren't checked: the mount's own checks use AgileX's
real gripper STEP for those.
"""
from __future__ import annotations

import hashlib
import itertools
import urllib.request
from functools import lru_cache
from pathlib import Path

import numpy as np
import trimesh

CACHE = Path(__file__).resolve().parent / ".cache" / "twin"
TWIN_SHA = "2600668dba8986f879d2a9ac199e927bc2dde8c9"
TWIN_URL = ("https://raw.githubusercontent.com/vertical-cloud-lab/robot-arms/{sha}/"
            "PiPER%20Sandbox%20Scripts/Digital%20Twin/assets/piper/{name}.stl")
MESH_SHA256 = {          # as fetched 2026-12-23 (the same bytes as commit 2600668)
    "base": "591c12cebf4d36745780d0a33f44f4f4ae7b0935b5e918dfd55ed6581b5f111c",
    "link1": "ef111f3085795ef6f0ee77c25a619e742721f6b6d4d64ee39abb054c20654474",
    "link2": "12881cf1b4f3db0fa2e53d1f21d610d2d5eec54e85e823bc3388f1441e7ccc79",
    "link3": "e4edc2a27f1efb45fc54880e058822e1838f78f8b60c2f89c586e442767b7634",
    "link4": "d93bda914a85cb8b71e3631846856068fbf1b4cd43bc68a43447f51c8eac89b1",
    "link5": "2d7ad55a9b0070d0b8c87403472f83a0d232fef7347e2043efa443e935929b47",
}
LINKS = ("base", "link1", "link2", "link3", "link4", "link5")

# piper_sdk's modified-DH table, dh_is_offset_1 (newer firmware), as in the twin's
# config/robot_piper.yaml: rows (a_{i-1} mm, alpha_{i-1} deg, theta offset deg, d_i mm).
DH = [(0.0, 0.0, 0.0, 123.0),
      (0.0, -90.0, -172.22, 0.0),
      (285.03, 0.0, -102.78, 0.0),
      (-21.98, 90.0, 0.0, 250.75),
      (0.0, -90.0, 0.0, 0.0),
      (0.0, 90.0, 0.0, 91.0)]
# The twin's limits (piper_sdk's JointCtrl docstring; J6 as the firmware reports it, -180..180).
LIMITS = [(-150, 150), (0, 180), (-170, 0), (-100, 100), (-70, 70), (-180, 180)]
REST = (0.0, 0.0, 0.0, 0.0)          # J1-J4 folded on the stand (the twin's home_deg)
READY = (0.0, 60.0, -60.0, 0.0)      # the twin's ready_deg, wrist up and clear

AX_X, AX_Z, FLANGE_Y = -7.91, 1.92, 64.98       # piper_mount.Params: the J6 axis and the flange face

# Gripper-STEP frame (mm) -> flange frame (mm): x_f = z - AX_Z, y_f = -(x - AX_X), z_f = FLANGE_Y - y.
GRIPPER_TO_FLANGE = np.array([[0.0, 0.0, 1.0, -AX_Z],
                              [-1.0, 0.0, 0.0, AX_X],
                              [0.0, -1.0, 0.0, FLANGE_Y],
                              [0.0, 0.0, 0.0, 1.0]])


def fetch(name: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{name}.stl"
    if not path.exists():
        req = urllib.request.Request(TWIN_URL.format(sha=TWIN_SHA, name=name), headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            path.write_bytes(r.read())
    return path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=None)
def link_meshes() -> dict[str, trimesh.Trimesh]:
    """Each link in its own DH frame, in mm."""
    out = {}
    for n in LINKS:
        path = fetch(n)
        if MESH_SHA256.get(n) and sha256(path) != MESH_SHA256[n]:
            raise SystemExit(f"{path.name}: sha256 changed since 2026-12-23")
        m = trimesh.load(path, force="mesh")
        m.apply_scale(1000.0)
        out[n] = m
    return out


def dh_transform(a, alpha, theta, d) -> np.ndarray:
    ca, sa = np.cos(alpha), np.sin(alpha)
    ct, st = np.cos(theta), np.sin(theta)
    return np.array([[ct, -st, 0.0, a],
                     [st * ca, ct * ca, -sa, -sa * d],
                     [st * sa, ct * sa, ca, ca * d],
                     [0.0, 0.0, 0.0, 1.0]])


def frames(q_deg) -> list[np.ndarray]:
    """World (base) poses of DH frames 1..6, mm, for joint angles in degrees."""
    T = np.eye(4)
    out = []
    for (a, al, th, d), q in zip(DH, q_deg):
        T = T @ dh_transform(a, np.radians(al), np.radians(th + q), d)
        out.append(T.copy())
    return out


def poses(j4_values=(-100, -50, 0, 50, 100), j5_lim=(-75.0, 75.0), j5_step=5.0, j6_step=10.0,
          bases=(("rest", REST), ("ready", READY))):
    j5 = np.arange(j5_lim[0], j5_lim[1] + 1e-9, j5_step)
    j6 = np.arange(LIMITS[5][0], LIMITS[5][1], j6_step)          # -180 and +180 are the same pose
    for (bname, b), j4, a5, a6 in itertools.product(bases, j4_values, j5, j6):
        yield bname, (b[0], b[1], b[2], float(j4), float(a5), float(a6))


def _bvh(m: trimesh.Trimesh):
    import fcl
    b = fcl.BVHModel()
    b.beginModel(len(m.vertices), len(m.faces))
    b.addSubModel(np.asarray(m.vertices, float), np.asarray(m.faces, np.int32))
    b.endModel()
    return b


def _tf(T: np.ndarray):
    import fcl
    return fcl.Transform(T[:3, :3], T[:3, 3])


def sweep(objects: dict[str, trimesh.Trimesh], skip=(), **pose_kw) -> dict:
    """objects: name -> mesh in the gripper-STEP frame (mm). For each object and each link (base to
    link 5): the smallest distance over every pose, and where. Distance 0 means contact. Also, for
    each object, every pose at which it touches a link. `skip` lists (object, link) pairs that touch by
    design (the gripper's flange is bolted to link 5's face)."""
    import fcl
    links = link_meshes()
    link_objs = {n: fcl.CollisionObject(_bvh(m), _tf(np.eye(4))) for n, m in links.items()}
    objs = {k: fcl.CollisionObject(_bvh(v.copy().apply_transform(GRIPPER_TO_FLANGE)), _tf(np.eye(4)))
            for k, v in objects.items()}
    best = {k: {n: (np.inf, None) for n in LINKS} for k in objects}
    touching = {k: [] for k in objects}
    count = 0
    req = fcl.DistanceRequest()
    for bname, q in poses(**pose_kw):
        F = frames(q)
        for i, n in enumerate(LINKS):
            link_objs[n].setTransform(_tf(np.eye(4) if n == "base" else F[i - 1]))
        T6 = _tf(F[5])
        for k, o in objs.items():
            o.setTransform(T6)
            hit = []
            for n in LINKS:
                if (k, n) in skip:
                    continue
                d = max(0.0, fcl.distance(o, link_objs[n], req, fcl.DistanceResult()))
                if d <= 0.0:
                    hit.append(n)
                if d < best[k][n][0]:
                    best[k][n] = (float(d), {"base_pose": bname, "q_deg": [round(x, 1) for x in q]})
            if hit:
                touching[k].append((bname, q, hit))
        count += 1
    out = {"poses_checked": count, "min_distance_mm": {}, "touching": touching}
    for k in objects:
        out["min_distance_mm"][k] = {n: {"mm": round(v[0], 1), "at": v[1]} for n, v in best[k].items()
                                     if (k, n) not in skip}
    return out


def j5_free_range(touching: list, base: str, j4: float, j6_values, j5_values) -> dict:
    """For one J1-J4 pose: the J5 interval around 0 with no contact, at each J6; and the narrowest."""
    hit = {(q[4], q[5]) for b, q, _ in touching if b == base and q[3] == j4}
    per_j6 = {}
    for a6 in j6_values:
        lo = hi = 0.0
        if (0.0, a6) in hit:
            per_j6[a6] = None
            continue
        for a5 in sorted(v for v in j5_values if v > 0):
            if (a5, a6) in hit:
                break
            hi = a5
        for a5 in sorted((v for v in j5_values if v < 0), reverse=True):
            if (a5, a6) in hit:
                break
            lo = a5
        per_j6[a6] = (lo, hi)
    return per_j6


if __name__ == "__main__":
    for n in LINKS:
        print(n, sha256(fetch(n)))
