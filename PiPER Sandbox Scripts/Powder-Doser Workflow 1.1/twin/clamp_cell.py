"""Workflow 1's test clamp in the Digital Twin: the twin's standard cell (no prints, no drop box)
plus a wood block with two of the powder doser's snap clips, where workflow 1's settings.py puts
the clamp, and one empty auger with the twin's snap-fit model acting on its tube.

Workflow 1's numbers (settings.py, PR #83): the holder frame has its origin on the auger's axis
at the auger's middle, x along the auger toward the gear (outlet, black) end, z up. The clamp is
at x 304.2, y 233.4 mm in the arm frame, turned -92.5 deg, the axis 48 mm above the table. The
clips sit 34-44 and 124-134 mm from the black end (centres 39 and 129), the gear 78-88, the grasp
170 (GRASP_OFFSET_MM = -45 from the middle). The clip is the doser's "Bracket Recreation".
"""
import os

import numpy as np

import twin_setup  # noqa: F401  (puts the Digital Twin on sys.path)
from digital_twin.physics.adhesion import BondCapacity
from digital_twin.physics.snap_fit import ClipGeometry, SnapFitField
from digital_twin.transforms import inv, make_pose, rot_z
from digital_twin.world.cell import Cell
from digital_twin.world.doser_cell import load_doser_config
from digital_twin.world.powder_doser import ASSETS, Auger, ClipSpec, clip_body_parts, load_geometry
from digital_twin.world.scene import Body, Bond, Geom, Site

HOLDER_ARM_MM = (304.2, 233.4)   # workflow 1 settings.HOLDER_EXPECTED (x, y)
HOLDER_YAW_DEG = -92.5           # ... its yaw
AXIS_HEIGHT_MM = 48.0            # settings.HOLDER_AXIS_HEIGHT_MM
HALF_LENGTH_MM = 125.0           # the auger's middle, from its outlet (black) end
CLIPS_S_MM = (39.0, 129.0)       # clip centres from the outlet end
GRASP_S_MM = 170.0               # where workflow 1 grips it (GRASP_OFFSET_MM = -45)
BOX_ARM_MM = (165.9, 274.4)      # settings.SPOTS["1"]: the box centre, spot 1
BOX_YAW_DEG = 103.0
BOX_OUTSIDE_MM = (344.0, 62.0, 30.0)


def holder_x(s_mm, shift_mm=0.0):
    """Holder x (mm) of the point s_mm from the outlet end, the auger shifted shift_mm along x."""
    return HALF_LENGTH_MM - s_mm + shift_mm


def arm_to_world(arm_pose, p_mm):
    """A point in workflow 1's arm frame (mm) -> the twin's world frame (m)."""
    return (arm_pose @ np.array([*(np.asarray(p_mm, float) / 1000.0), 1.0]))[:3]


def holder_pose_arm():
    """Holder frame in the arm's base frame (m)."""
    x, y = HOLDER_ARM_MM
    return make_pose(rot_z(np.radians(HOLDER_YAW_DEG)), (x / 1000, y / 1000, AXIS_HEIGHT_MM / 1000))


def auger_in_holder(shift_mm=0.0, lift_mm=0.0, across_mm=0.0):
    """The auger's twin frame (origin at the outlet end's centre, z toward the cap) in the holder
    frame: seated, then moved shift_mm along the holder's x, across_mm along its y, lift_mm up."""
    R = np.column_stack([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])  # x up, z = -x_holder
    return make_pose(R, ((HALF_LENGTH_MM + shift_mm) / 1000, across_mm / 1000, lift_mm / 1000))


def box_pose_arm():
    x, y = BOX_ARM_MM
    return make_pose(rot_z(np.radians(BOX_YAW_DEG)), (x / 1000, y / 1000, 0.0))


class RecordingSnapFit(SnapFitField):
    """The twin's snap-fit field, also keeping the last total force and torque it put on each
    auger (world frame, N and N*m about the auger's origin): it acts through xfrc_applied, so
    the engine's contact forces don't include it."""

    def apply(self, engine):
        if not self.enabled:
            return
        self.last = {}
        orig = engine.apply_wrench

        def keep(name, force, torque):
            F, T = self.last.get(name, (np.zeros(3), np.zeros(3)))
            self.last[name] = (F + np.asarray(force), T + np.asarray(torque))
            orig(name, force, torque)

        engine.apply_wrench = keep
        try:
            super().apply(engine)
        finally:
            engine.apply_wrench = orig


class ClampCell(Cell):
    """The twin's cell with workflow 1's clamp (two snap clips) and an empty auger.
    auger_pose_holder: where the auger starts (holder frame, auger_in_holder())."""

    def __init__(self, cfg, auger_pose_holder=None, with_box=True, clip_e_mpa=None, weld_to=None):
        cfg = cfg.copy()
        cfg.prints = {"prints": []}
        super().__init__(cfg)
        root = self.scene.root
        root.children = [c for c in root.children if c.name != "box"]   # the twin's drop box
        self.scene.tags = [t for t in self.scene.tags if t.body != "box"]
        self.dcfg = dcfg = load_doser_config(cfg.root)
        self.geo = geo = load_geometry(cfg.root)
        cg, ag = geo["clip"], geo["auger"]
        self.T_holder = self.arm_pose @ holder_pose_arm()           # world
        clamp = Body("clamp", pose=self.T_holder.copy(), kind="static")
        black = (0.12, 0.12, 0.13, 1.0)
        wood = (0.80, 0.66, 0.45, 1.0)
        w, cz = cg["width"] / 1000, cg["seat_center_xz"][1] / 1000
        mesh = os.path.join(cfg.root, ASSETS, "clip.stl")
        self.clips = []
        for i, s in enumerate(CLIPS_S_MM):
            # Seat frame: x across the mouth, y along the auger (holder x), z up.
            seat = make_pose(np.column_stack([[0.0, -1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]),
                             (holder_x(s) / 1000, 0.0, 0.0))
            T_clip = seat @ make_pose(None, (0.0, w / 2, -cz))
            geoms, seat2 = clip_body_parts(f"clamp_clip{i}", T_clip, cg, black,
                                           mesh if os.path.exists(mesh) else None)
            clamp.geoms += geoms
            clamp.sites.append(Site(f"clamp_clip{i}_seat", pose=seat2, size=0.003, rgba=(1, 0.5, 0, 0.8)))
            self.clips.append(ClipSpec(f"clamp_clip{i}", "clamp", seat2))
        # The wood block under the clips, from the table up to the clips' bases.
        z_top, z_bot = -cz, -AXIS_HEIGHT_MM / 1000
        clamp.geoms.append(Geom("clamp_block", "box", (0.060, 0.040, (z_top - z_bot) / 2),
                                make_pose(None, (0.040, 0.0, (z_top + z_bot) / 2)), "plywood", wood, "env"))
        root.add(clamp)
        if with_box:  # workflow 1's box (spot 1), as a plain open box: to look at only
            T_box = self.arm_pose @ box_pose_arm()
            L, W, H = (v / 1000 for v in BOX_OUTSIDE_MM)
            t = 0.004
            grey = (0.85, 0.85, 0.82, 1.0)
            box = Body("wf1_box", pose=T_box, kind="static")
            box.geoms += [Geom("wf1_box_floor", "box", (L / 2, W / 2, 0.001), make_pose(None, (0, 0, 0.001)), "pla", grey, "none"),
                          Geom("wf1_box_s1", "box", (L / 2, t / 2, H / 2), make_pose(None, (0, W / 2 - t / 2, H / 2)), "pla", grey, "none"),
                          Geom("wf1_box_s2", "box", (L / 2, t / 2, H / 2), make_pose(None, (0, -W / 2 + t / 2, H / 2)), "pla", grey, "none"),
                          Geom("wf1_box_e1", "box", (0.022, W / 2, H / 2), make_pose(None, (L / 2 - 0.022, 0, H / 2)), "pla", grey, "none"),
                          Geom("wf1_box_e2", "box", (0.022, W / 2, H / 2), make_pose(None, (-L / 2 + 0.022, 0, H / 2)), "pla", grey, "none")]
            root.add(box)
        # One empty test auger.
        a_cfg = {"name": "auger", "powder": "xanthan_gum", "fill": 0.0, "color": [0.1, 0.1, 0.11, 1],
                 "tag_id": 80, "start": "clamp"}
        self.auger = Auger(a_cfg, dcfg, geo, cfg.root)
        T_a = self.T_holder @ (auger_in_holder() if auger_pose_holder is None else auger_pose_holder)
        root.add(self.auger.build(T_a))
        self.augers = {"auger": self.auger}
        cc = dcfg["clip"]
        geom = ClipGeometry(seat_radius=cg["seat_radius"], wall=cg["wall_thickness"], width=cg["width"],
                            lip_x=cg["lip_xz"][0], lip_z=cg["lip_xz"][1] - cg["seat_center_xz"][1],
                            root_deg=cc["root_deg"], E_mpa=clip_e_mpa or cc["E_mpa"], yield_mpa=cc["yield_mpa"],
                            mu=cc["mu"])
        spans = [(0.0, ag["gear"]["z"][0] - 0.5), (ag["gear"]["z"][1] + 0.5, ag["thread"]["z"][0])]
        self.clip_geom = geom
        self.snap = RecordingSnapFit(self.clips, self.augers, geom, ag["tube_radius"], spans, cg["width"] / 2)
        self.scene.info["force_fields"] = [self.snap]
        if weld_to:  # a weld between the auger and weld_to (an unbreakable "bond"), off until
            # weld_now() sets it to where the two are and switches it on
            big = 1e9
            self.scene.bonds.append(Bond("auger", weld_to, BondCapacity(1.0, np.zeros(2), big, big, big, big, big)))
        self.poses0 = {b.name: T for b, T in root.walk()}

    def seat_world(self, i):
        return self.T_holder @ self.clips[i].seat

    def holder_to_world(self, T_h):
        return self.T_holder @ T_h

    def world_to_holder(self, T_w):
        return inv(self.T_holder) @ T_w


def weld_now(engine, body1="auger"):
    """Switch on the auger's weld (ClampCell(weld_to=...)) holding the two bodies as they are."""
    from digital_twin.transforms import mat_to_quat
    m, d = engine.m, engine.d
    b = engine.bonds[body1]
    eq = b["eq"]
    T1 = engine.body_pose(body1)
    T2 = engine.body_pose(m.body(m.eq_obj2id[eq]).name)
    rel = inv(T1) @ T2  # body2 in body1's frame (MuJoCo's weld relpose)
    m.eq_data[eq, 0:3] = 0.0
    m.eq_data[eq, 3:6] = rel[:3, 3]
    m.eq_data[eq, 6:10] = mat_to_quat(rel[:3, :3])
    d.eq_active[eq] = 1
    engine.mujoco.mj_forward(m, d)


def unweld(engine, body1="auger"):
    engine.d.eq_active[engine.bonds[body1]["eq"]] = 0
