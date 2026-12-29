"""The PiPER as it stands in the lab, posed from a planned joint path: for 3D path renders
and for the collision and reach checks that come before them (issue 127).

    from arm_scene import Hand, Arm, Checker, Renderer

What it is built from:

- The arm: AgileX's own URDF and link meshes (agilexrobotics/piper_ros, MIT licence), pinned
  at a commit and checked by sha256. Its joint angles are piper_sdk's: the URDF's zero is
  the SDK's zero, which `Arm.check_fk` confirms against `Up_and_Down.fk` on every run.
- The gripper: AgileX's own 0-100 mm gripper STEP, the one the lab's arm carries (164 mm
  finger plate). AgileX publishes it with no licence, so it is downloaded at run time and
  checked by sha256, and neither it nor meshes made from it are ever committed (as PR #10 and
  PR #44 already do). The URDF's own gripper is the older 0-70 mm one, so it is not used.
- The finger sleeves: PR #44's two-shell sleeves, as printed in black PLA on 30 Oct 2026
  (#53's plate, round 4). That these are the sleeves on the arm now is inferred, not checked.
- The wrist camera mount: PR #10's assembly (bracket, pod, carrier, HQ Camera and lens,
  Camera Module 3 Wide, Pi 5), as PR #95's station concept uses it.

Everything here is millimetres in the arm frame (origin on the table under the base, x
forward at J1 = 0, y left, z up) unless a name says otherwise. MuJoCo gets metres.
"""
from __future__ import annotations

import hashlib
import math
import os
import struct
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import trimesh

CACHE = Path(os.environ.get("ARM_SCENE_CACHE", os.path.expanduser("~/.cache/arm-scene")))

# ------------------------------------------------------------------------------ sources
PIPER_ROS = ("https://raw.githubusercontent.com/agilexrobotics/piper_ros/"
             "ac41fcbcdda598f01b51cf6175ed9a24d0dacadc/src/piper_description/")
URDF_FILES = {   # path under piper_description -> sha256
    "urdf/piper_description.urdf": "c1a5c29ae9b91160557ed02bddd47365a71f0eb1653abb4997eb34f124021486",
    "meshes/base_link.STL": "fd4a3d6d0266205fe3f725f048645be66592c23564db22e08b0807d5569b2c64",
    "meshes/link1.STL": "9ee6e1d67c0241f42a0dbaf5c676d19230375ed078ee1943bb8c4c37ab303d14",
    "meshes/link2.STL": "0d37675b699b643f2e15348de99aed535fac10dc5f09a79b8e4b0acfaf4e0378",
    "meshes/link3.STL": "e8ae51f17c0c7f6d67b753922e2cc269f5e8372a65734f859231639a64fe8fad",
    "meshes/link4.STL": "efa33022976218f246f736a6133494b5d0e5486e8b50b52900c42f285ae85558",
    "meshes/link5.STL": "a1c69d1c7f6f8c60e2c82331c0f444725200ed4053d3e5ec23aa82cb5db5b29f",
    "meshes/link6.STL": "88374973bc3bd9e7389b5853cd6e555af9731c30b658b1ee6f85be34a126cb92",
}
GRIPPER_URL = "https://cdn.shopify.com/s/files/1/0673/6848/5000/files/AgileX_Gripper-1-STP.STEP?v=1782224095"
GRIPPER_SHA256 = "6e6c9bb04d7e4b3c7ebcd452dd5e730a4eba2af08b1b80f1e1d2607956a5815d"
LAB = "https://raw.githubusercontent.com/vertical-cloud-lab/robot-arms/"
SLEEVE_FILES = {   # #53's plate (claude/issue-53-20261029-2353): the STLs that were printed
    "sleeve_main": ("e559c4234e722d49ce34bfee8dde660a9ab5f12f",
                    "print-jobs/issue-53-a1mini/stl/sleeve_main_shell_x2.stl",
                    "ed0d632e8df864d46ef6e8274ab5b8ff89a755786243db1a7e2ac95bf113f276"),
    "sleeve_fixing": ("e559c4234e722d49ce34bfee8dde660a9ab5f12f",
                      "print-jobs/issue-53-a1mini/stl/sleeve_fixing_shell_x2.stl",
                      "e707c4542cdd2b7489d93b97a058ff50f5cbfd6156431ca415c63a40f5fc532c"),
}
MOUNT_FILE = ("c0c0a16c101b32324f9949216fbd9ad1ee7fa289", "piper-camera-mount/exports/assembly.step",
              "02eec89adc715cbd2f5ca10e7bc3e7a13b037e41f6fe01f83b3e55b47a37a704")
# Its 19 solids in file order (the STEP's products: bracket, pod, carrier, pi_spacers x4, hq_pcb,
# hq_mount, hq_tripod_screws x2, hq_lens, hq_lens_screws x2, cm_pcb, cm_module, pi5, tag_wedges x2).
# PR #95's animate_station.py names the first 17 and drops the last two. The tag wedges held
# AprilTags on the stock fingers before the sleeves went on, so they are left out here.
MOUNT_PARTS = ["bracket", "pod", "carrier", "spacer1", "spacer2", "spacer3", "spacer4", "hq_pcb",
               "hq_mount", "hq_screw1", "hq_screw2", "hq_lens", "small1", "small2", "cm3w_a",
               "cm3w_b", "pi5", "tag_wedge1", "tag_wedge2"]
MOUNT_LEFT_OUT = ("tag_wedge1", "tag_wedge2")

# ------------------------------------------------------------------------------ the gripper
# AgileX's gripper STEP frame (PR #44's agilex.py, measured from the file): +Y from the
# fingertips toward the arm, the J6 face at y = 64.98, Z the finger travel, the J6 axis along Y
# through (x, z) = (-7.91, 1.92). Solids 0-4 are the body, 5-8 the +Z finger (carriage, pad,
# finger, spacer), 9-12 the other finger. The fingers are modelled 58.38 mm apart, pad to pad.
AX_X, AX_Z, FLANGE_Y = -7.91, 1.92, 64.98
BODY_SOLIDS, UPPER_SOLIDS, LOWER_SOLIDS = (0, 1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12)
OPENING_AS_MODELLED = 31.11 - (-27.27)
GRIPPER_CLOSED_READING_MM = 45.6   # the lab's gripper reads this with the sleeves touching (PR #83)


def T(xyz=(0.0, 0.0, 0.0), R=None):
    M = np.eye(4)
    if R is not None:
        M[:3, :3] = R
    M[:3, 3] = xyz
    return M


def rot_z(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rpy(r, p, y):
    cr, sr, cp, sp, cy, sy = math.cos(r), math.sin(r), math.cos(p), math.sin(p), math.cos(y), math.sin(y)
    Rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    Ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    Rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


# STEP frame -> link6 (PR #44's agilex.step_to_base): z out of the flange toward the fingertips,
# the fingers travelling along y. A proper rotation.
STEP_TO_LINK6 = T((AX_X, AX_Z, FLANGE_Y), np.array([[-1.0, 0, 0], [0, 0, -1.0], [0, -1.0, 0]]))
# The +Z finger's parts turned 180 deg about the J6 axis: the other finger's (agilex.lower_of).
LOWER_OF = T(np.array([AX_X, 0.0, AX_Z]) - np.diag([-1.0, 1.0, -1.0]) @ np.array([AX_X, 0.0, AX_Z]),
             np.diag([-1.0, 1.0, -1.0]))


# ------------------------------------------------------------------------------ fetching
def fetch(url: str, dest: Path, sha256: str | None) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (arm-scene)"})
        with urllib.request.urlopen(req, timeout=180) as r:
            data = r.read()
        dest.write_bytes(data)
    h = hashlib.sha256(dest.read_bytes()).hexdigest()
    if sha256 and h != sha256:
        dest.unlink()
        raise SystemExit(f"{dest.name}: sha256 {h[:12]} is not the pinned {sha256[:12]}; refusing to use it")
    return dest


def write_stl(path: Path, mesh: trimesh.Trimesh, scale: float = 1.0) -> None:
    v = np.asarray(mesh.vertices, float) * scale
    f = np.asarray(mesh.faces)
    n = np.asarray(mesh.face_normals, float)
    with open(path, "wb") as fh:
        fh.write(b"\0" * 80 + struct.pack("<I", len(f)))
        for (a, b, c), nn in zip(f, n):
            fh.write(struct.pack("<12fH", *nn, *v[a], *v[b], *v[c], 0))


def _tessellate_step(step: Path, out_prefix: Path, names: list[str] | None, tol=0.08, ang=0.2):
    """Each solid of a STEP as an STL in the STEP's own frame (mm), cached."""
    import cadquery as cq   # only for tessellating; the STLs are cached afterwards
    solids = cq.importers.importStep(str(step)).solids().vals()
    names = names or [f"solid{i}" for i in range(len(solids))]
    if len(solids) != len(names):
        raise SystemExit(f"{step.name}: {len(solids)} solids, expected {len(names)}")
    for name, s in zip(names, solids):
        verts, tris = s.tessellate(tol, ang)
        V = np.array([(p.x, p.y, p.z) for p in verts])
        m = trimesh.Trimesh(V, np.array(tris), process=True)
        write_stl(out_prefix.parent / f"{out_prefix.name}{name}.stl", m)


def _load(path: Path, scale=1.0) -> trimesh.Trimesh:
    m = trimesh.load(str(path), force="mesh", process=True)
    if scale != 1.0:
        m.apply_scale(scale)
    return m


# ------------------------------------------------------------------------------ the arm
class Arm:
    """AgileX's URDF chain and meshes (mm). Joint angles in degrees, piper_sdk's convention."""

    def __init__(self):
        d = CACHE / "piper_ros"
        for rel, sha in URDF_FILES.items():
            fetch(PIPER_ROS + rel, d / rel, sha)
        root = ET.parse(d / "urdf/piper_description.urdf").getroot()
        self.joints = {}
        for j in root.findall("joint"):
            o = j.find("origin")
            xyz = [float(v) * 1000 for v in o.get("xyz").split()]
            r, p, y = (float(v) for v in o.get("rpy").split())
            ax = j.find("axis")
            lim = j.find("limit")
            self.joints[j.get("name")] = dict(
                parent=j.find("parent").get("link"), child=j.find("child").get("link"), type=j.get("type"),
                T=T(xyz, rpy(r, p, y)), axis=np.array([float(v) for v in ax.get("xyz").split()]) if ax is not None else None,
                limit=(math.degrees(float(lim.get("lower"))), math.degrees(float(lim.get("upper"))))
                if lim is not None and j.get("type") == "revolute" else None)
        self.links = ["base_link", "link1", "link2", "link3", "link4", "link5", "link6"]
        self.meshes = {n: _load(d / f"meshes/{n}.STL", 1000.0) for n in self.links}

    def limits(self):
        return [self.joints[f"joint{i}"]["limit"] for i in range(1, 7)]

    def poses(self, q_deg) -> dict:
        """4x4 pose (mm) of every link for six joint angles in degrees."""
        out = {"base_link": np.eye(4)}
        Tm = np.eye(4)
        for i in range(1, 7):
            j = self.joints[f"joint{i}"]
            a = math.radians(q_deg[i - 1])
            k = j["axis"] / np.linalg.norm(j["axis"])
            K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
            R = np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K
            Tm = Tm @ j["T"] @ T(R=R)
            out[j["child"]] = Tm.copy()
        return out

    def check_fk(self, qs, fk_sdk) -> float:
        """Largest gap (mm) between this URDF's flange and piper_sdk's FK over the given poses."""
        worst = 0.0
        for q in qs:
            R, p = fk_sdk(list(q))
            worst = max(worst, float(np.linalg.norm(self.poses(q)["link6"][:3, 3] - np.asarray(p, float))))
        return worst


# ------------------------------------------------------------------------------ the hand
class Hand:
    """AgileX's gripper with the lab's sleeves and camera mount, as rigid pieces on link6.

    `turn_deg` is how far the gripper sits turned about the tool axis from the URDF's own
    (fingers along link6 y), from the fingers' closing direction PR #83 measured on the arm."""

    def __init__(self, turn_deg: float):
        self.turn_deg = turn_deg
        g = CACHE / "agilex_gripper"
        step = fetch(GRIPPER_URL, g / "AgileX_Gripper.STEP", GRIPPER_SHA256)
        if not (g / "gripper_solid12.stl").exists():
            _tessellate_step(step, g / "gripper_", None)
        solids = [_load(g / f"gripper_solid{i}.stl") for i in range(13)]
        self.body = trimesh.util.concatenate([solids[i] for i in BODY_SOLIDS])
        self.finger_up = trimesh.util.concatenate([solids[i] for i in UPPER_SOLIDS])
        self.finger_lo = trimesh.util.concatenate([solids[i] for i in LOWER_SOLIDS])
        s = CACHE / "sleeves"
        self.sleeve = trimesh.util.concatenate([
            _load(fetch(LAB + sha + "/" + path, s / f"{name}.stl", h)) for name, (sha, path, h) in SLEEVE_FILES.items()])
        m = CACHE / "camera_mount"
        sha, path, h = MOUNT_FILE
        mstep = fetch(LAB + sha + "/" + path, m / "assembly.step", h)
        if not (m / f"mount_{MOUNT_PARTS[-1]}.stl").exists():
            _tessellate_step(mstep, m / "mount_", MOUNT_PARTS)
        self.mount = {n: _load(m / f"mount_{n}.stl") for n in MOUNT_PARTS if n not in MOUNT_LEFT_OUT}
        # the sleeves' gap (closest approach of the two, the number the gripper reading gives
        # less 45.6) with the fingers where the STEP models them
        lower = self.sleeve.copy()
        lower.apply_transform(LOWER_OF)
        self.gap_as_modelled = float(min_distance(self.sleeve, lower))
        # the sleeves' tips: how far the lowest point of a sleeve is from the flange face
        self.tip_from_flange = float(FLANGE_Y - self.sleeve.bounds[0][1])

    def dz_for_gap(self, gap_mm: float) -> float:
        """How far each finger moves along STEP Z from where it's modelled for a sleeve gap."""
        return (gap_mm - self.gap_as_modelled) / 2.0

    def check_pieces(self, gap_mm: float, simple: bool = False) -> list:
        """The hand as four rigid groups for the clearance checks: [(name, mesh, 4x4 to link6)].
        Each finger carries its sleeve (the lower sleeve is the upper one turned about J6)."""
        if not hasattr(self, "_groups"):
            lo_sleeve = self.sleeve.copy()
            lo_sleeve.apply_transform(LOWER_OF)
            mount = trimesh.util.concatenate(list(self.mount.values()))
            self._groups = {
                "gripper body": self.body,
                "finger + and sleeve +": trimesh.util.concatenate([self.finger_up, self.sleeve]),
                "finger - and sleeve -": trimesh.util.concatenate([self.finger_lo, lo_sleeve]),
                "camera mount": mount,
            }
        G = T(R=rot_z(self.turn_deg)) @ STEP_TO_LINK6
        dz = self.dz_for_gap(gap_mm)
        return [("gripper body", self._groups["gripper body"], G),
                ("finger + and sleeve +", self._groups["finger + and sleeve +"], G @ T((0, 0, dz))),
                ("finger - and sleeve -", self._groups["finger - and sleeve -"], G @ T((0, 0, -dz))),
                ("camera mount", self._groups["camera mount"], G)]

    def group_of(self, piece: str) -> str:
        """Which check group a render piece belongs to."""
        if piece in ("finger +", "sleeve +"):
            return "finger + and sleeve +"
        if piece in ("finger -", "sleeve -"):
            return "finger - and sleeve -"
        if piece.startswith("mount "):
            return "camera mount"
        return piece

    def pieces(self, gap_mm: float) -> list:
        """[(name, mesh in its own frame, 4x4 from that frame to link6, rgba)]."""
        G = T(R=rot_z(self.turn_deg)) @ STEP_TO_LINK6
        dz = self.dz_for_gap(gap_mm)
        black, steel, dark = (0.06, 0.06, 0.07, 1), (0.62, 0.63, 0.66, 1), (0.26, 0.26, 0.28, 1)
        out = [("gripper body", self.body, G, dark),
               ("finger +", self.finger_up, G @ T((0, 0, dz)), dark),
               ("finger -", self.finger_lo, G @ T((0, 0, -dz)), dark),
               ("sleeve +", self.sleeve, G @ T((0, 0, dz)), black),
               ("sleeve -", self.sleeve, G @ LOWER_OF @ T((0, 0, dz)), black)]
        colours = {"hq_pcb": (0.08, 0.35, 0.18, 1), "cm3w_a": (0.08, 0.35, 0.18, 1), "pi5": (0.10, 0.42, 0.22, 1),
                   "hq_screw1": steel, "hq_screw2": steel, "small1": steel, "small2": steel,
                   "hq_lens": (0.04, 0.04, 0.04, 1)}
        for n, mesh in self.mount.items():
            out.append((f"mount {n}", mesh, G, colours.get(n, black)))
        return out


def min_distance(a: trimesh.Trimesh, b: trimesh.Trimesh) -> float:
    m = trimesh.collision.CollisionManager()
    m.add_object("a", a)
    return m.min_distance_single(b)


def simplified(mesh: trimesh.Trimesh, faces: int = 6000) -> trimesh.Trimesh:
    """A lighter copy for the clearance checks (rendering keeps the full mesh)."""
    if len(mesh.faces) <= faces:
        return mesh
    try:
        return mesh.simplify_quadric_decimation(face_count=faces)
    except Exception:   # no fast_simplification: use the full mesh
        return mesh


def mesh_error(full: trimesh.Trimesh, light: trimesh.Trimesh, n: int = 3000) -> float:
    """Largest distance (mm) from points on the full mesh to the lighter one."""
    if light is full:
        return 0.0
    pts = full.sample(n, seed=1) if "seed" in full.sample.__code__.co_varnames else full.sample(n)
    _, d, _ = trimesh.proximity.closest_point(light, pts)
    return float(np.max(d))


# ------------------------------------------------------------------------------ clearances
class Clearance:
    """Exact mesh-to-mesh distances with python-fcl, BVHs built once. Static objects carry a
    group name; `nearest` gives the closest object of a group to a moving mesh at a pose."""

    def __init__(self):
        import fcl   # noqa: PLC0415
        self.fcl = fcl
        self.static = {}     # name -> (CollisionObject, group, aabb lo, aabb hi)
        self.moving = {}     # key -> (CollisionObject, local corners)

    def _bvh(self, mesh):
        m = self.fcl.BVHModel()
        m.beginModel(len(mesh.vertices), len(mesh.faces))
        m.addSubModel(np.asarray(mesh.vertices, float), np.asarray(mesh.faces, np.int32))
        m.endModel()
        return m

    def _tf(self, M):
        return self.fcl.Transform(np.asarray(M[:3, :3], float), np.asarray(M[:3, 3], float))

    def add_static(self, name, mesh, group, M=None):
        M = np.eye(4) if M is None else M
        o = self.fcl.CollisionObject(self._bvh(mesh), self._tf(M))
        v = trimesh.transform_points(mesh.vertices, M)
        self.static[name] = (o, group, v.min(0), v.max(0))

    def _moving(self, key, mesh):
        if key not in self.moving:
            lo, hi = mesh.bounds
            corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
            self.moving[key] = (self.fcl.CollisionObject(self._bvh(mesh), self.fcl.Transform()), corners)
        return self.moving[key]

    def _d(self, a, b):
        req, res = self.fcl.DistanceRequest(), self.fcl.DistanceResult()
        d = self.fcl.distance(a, b, req, res)
        if d <= 0:   # touching or overlapping: fcl gives 0 or -1
            return 0.0 if d == 0 else -1.0
        return float(d)

    def nearest(self, key, mesh, M, group, names=None):
        """(distance, object) to the nearest static object of `group` (or of `names`)."""
        o, corners = self._moving(key, mesh)
        o.setTransform(self._tf(M))
        w = trimesh.transform_points(corners, M)
        lo, hi = w.min(0), w.max(0)
        cands = []
        for n, (so, g, slo, shi) in self.static.items():
            if (names is None and g != group) or (names is not None and n not in names):
                continue
            gap = np.maximum(0.0, np.maximum(slo - hi, lo - shi))
            cands.append((float(np.linalg.norm(gap)), n, so))
        best = (float("inf"), None)
        for lb, n, so in sorted(cands, key=lambda c: c[0]):
            if lb >= best[0]:
                break
            d = self._d(o, so)
            if d < best[0]:
                best = (d, n)
        return best

    def between(self, key_a, mesh_a, Ma, key_b, mesh_b, Mb):
        a, _ = self._moving(key_a, mesh_a)
        b, _ = self._moving(key_b, mesh_b)
        a.setTransform(self._tf(Ma))
        b.setTransform(self._tf(Mb))
        return self._d(a, b)
