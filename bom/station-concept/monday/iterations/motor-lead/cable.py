#!/usr/bin/env python3
"""The motor's lead in MuJoCo (#94, 21 Dec): does the 500 mm lead get in the way of the motor step or the clip step?

lead.py showed which way round the motor has to lie so that its grommet clears the cradle, the sleeves and the
plate. This runs each Monday deck's whole plan (monday/cell.py: the motor from its cradle into the plate at
PR #115's 76 mm carry height, then the clip onto the wall) with the lead hanging from the grommet, and asks:

- does the lead touch the arm or the sleeves (a lead caught on a sleeve could lift the motor back out)?
- does it end up under the motor or against the clip, and does the motor or the clip seat any differently?
- how hard does it pull on the motor (the motor weighs 1.77 N)?

and the same with the motor laid in its cradle two of the wrong ways lead.py allows (its grommet clears everything
either way, so only the template's arrows stop them): rolled half a turn about its axis, leads out of the side
toward the arm, and rolled a quarter turn, leads up between the sleeves (bent over at the grommet, away from the arm).

The lead is the 11HS18-0674S's four AWG26 wires (500 mm; about 4.5 g), drawn as one 2.2 mm bundle: 20 capsules of
25 mm on ball joints with springs. Bending stiffness is the unknown, so each deck runs twice: EI = 1e-5 N m2
(loose wires, which droop within a couple of centimetres) and 1e-4 N m2 (four wires' copper strands bending
together, which stick out about 10 cm before they droop). It starts straight out of the grommet, level, and falls
onto the deck before the arm moves. The plate starts in the nest (a person puts it there on Monday).

    MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py        # about 6 min; cable.json and cable.png here
    MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py C      # one deck, printed only
    MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py --figure   # only the three runs cable.png shows
    MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py --tape     # the lead taped down: cable_tape.json
    MUJOCO_GL=egl python monday/iterations/motor-lead/cable.py --auger    # the auger holder solid: cable_auger.json
"""
from __future__ import annotations

import json
import math
import pathlib
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
MONDAY = HERE.parent.parent
sys.path.insert(0, str(MONDAY))
sys.path.insert(0, str(MONDAY.parent))

import mujoco  # noqa: E402
import numpy as np  # noqa: E402

import cell  # noqa: E402
import layout_search as ls  # noqa: E402

st = cell.st
DECKS = {"C": "search-turned-tab.json", "A": "search.json", "B": "search-j6-60.json"}
MOTOR_CARRY_M = 0.090            # PR #115's TRAVEL_Z_MM = 76 in cell.py's TCP (motor-travel/travel.py)
LEAD_M, LEAD_KG, LEAD_R = 0.500, 0.0045, 0.0011
N_SEG = 20
STIFFNESS = {"loose (EI 1e-5 N m2)": 1e-5, "stiff (EI 1e-4 N m2)": 1e-4}
# where the grommet's outer face is in animate_station's motor frame (axis +y, shaft out of -y; the model's lead
# block is on -x), centred 4.6 mm in from the back face and 3 mm proud; the way the lead leaves it; and the way the
# rest of the lead lies (the same, except when it leaves upward and is bent over away from the arm)
W2 = st.MOTOR_W / 2 + 0.003
WAYS = {
    "side, away from the arm (the template's arrows)": ((-W2, 0.01785, 0.0), (-1, 0, 0), (-1, 0, 0)),
    "side, toward the arm (rolled half a turn)": ((W2, 0.01785, 0.0), (1, 0, 0), (1, 0, 0)),
    "up, between the sleeves (rolled a quarter turn)": ((0.0, 0.01785, W2), (0, 0, 1), (-1, 0, 0)),
}
LEAD_CLS = 'contype="1" conaffinity="5" condim="3" friction="0.6 0.005 0.0001"'


def frame(u) -> np.ndarray:
    """A rotation whose x axis is u (u is an axis of the motor's frame)."""
    x = np.asarray(u, float)
    z = np.array([0, 0, 1.0]) if abs(x[2]) < 0.5 else np.array([1.0, 0, 0])
    y = np.cross(z, x)
    return np.column_stack([x, y, np.cross(x, y)])


def lead_xml(EI: float, way: str) -> str:
    start, u, lay = WAYS[way]
    seg = LEAD_M / N_SEG
    k = EI / seg                               # N m/rad: a ball joint every segment
    R0, R1 = frame(u), frame(lay)
    out = []
    for i in range(N_SEG):
        if i == 0:
            attrs = f'pos="{start[0]:.5f} {start[1]:.5f} {start[2]:.5f}" quat="{st.fmt(st.mat2quat(R0))}"'
        elif i == 1 and not np.allclose(R0, R1):
            attrs = f'pos="{seg:.5f} 0 0" quat="{st.fmt(st.mat2quat(R0.T @ R1))}"'     # bent over at the grommet
        else:
            attrs = f'pos="{seg:.5f} 0 0"'
        out.append(f'<body name="lead{i}" {attrs}>'
                   f'<joint name="lead{i}" type="ball" stiffness="{k:.3g}" damping="1e-5" armature="2e-8"/>'
                   f'<geom name="lead{i}" type="capsule" fromto="0 0 0 {seg:.5f} 0 0" size="{LEAD_R}" '
                   f'mass="{LEAD_KG / N_SEG:.4g}" rgba="0.85 0.12 0.10 1" {LEAD_CLS}/>')
    out.append("</body>" * N_SEG)
    return "\n".join(out)


def build(EI: float | None, way: str = "", tape: int | None = None) -> mujoco.MjModel:
    """cell.build's model, with the lead added to the motor's body (and, to tape it down, a pin from that segment's
    start to the table, switched on once the lead lies on it)."""
    m = cell.build(cell.SLEEVE_MM, cell.CAMERA["as modelled"])
    if EI is None:
        return m
    md = st.fetch_assets()
    xml = (md / "cell_monday.xml").read_text()
    i = xml.index('<body name="motor"')
    j = xml.index("</body>", i)                # the motor has no child bodies: this closes it
    xml = xml[:j] + lead_xml(EI, way) + "\n" + xml[j:]
    if tape is not None:
        assert xml.count("<equality>") == 1
        xml = xml.replace("<equality>", f'<equality>\n    <connect name="tape" body1="lead{tape}" anchor="0 0 0" '
                                        f'active="false"/>')
    path = md / "cell_monday_lead.xml"
    path.write_text(xml)
    return mujoco.MjModel.from_xml_path(str(path))


class Watch:
    """What the lead touches (other than itself and the deck), how deep, and when; and how hard it pulls."""

    def __init__(self, sim: st.Sim):
        m = self.m = sim.m
        self.sim = sim
        self.lead = {m.geom(f"lead{i}").id: i for i in range(N_SEG)} if "lead0" in {
            m.geom(g).name for g in range(m.ngeom)} else {}
        self.b0 = m.body("lead0").id if self.lead else None
        self.bodies = [m.body(f"lead{i}").id for i in range(N_SEG)] if self.lead else []
        self.touch: dict[str, dict] = {}
        self.pull: dict[str, float] = {}
        self.tension: dict[str, float] = {}
        spots = {"nest": st.NEST, "motor holder": st.MOTOR_BIN, "clip rack": st.CLIP_RACK}
        self.spots = {k: np.asarray(v, float)[:2] for k, v in spots.items()}
        orig = sim._contacts

        def hook():
            orig()
            self.record()
        sim._contacts = hook

    def name(self, g: int) -> str:
        m = self.m
        b = m.geom_bodyid[g]
        if b != 0:
            n = m.body(b).name
            return "the motor" if n == "motor" else n
        if m.geom_contype[g] == 4:
            return "deck"
        p = self.sim.d.geom_xpos[g][:2]
        for k, (x0, y0, _, x1, y1, _) in st.KEEP_OUT.items():
            if m.geom_contype[g] == 0 and x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                return k
        k, dist = min(((k, np.linalg.norm(p - c)) for k, c in self.spots.items()), key=lambda t: t[1])
        return k if dist < 0.09 else f"fixture geom {g}"

    def record(self) -> None:
        if not self.lead:
            return
        m, d, sim = self.m, self.sim.d, self.sim
        step = sim.ui["step"] or "set-up"
        for c in d.contact[:d.ncon]:
            a, b = c.geom1 in self.lead, c.geom2 in self.lead
            if a == b:
                continue                       # not the lead, or the lead on itself
            seg = self.lead[c.geom1 if a else c.geom2]
            other = self.name(c.geom2 if a else c.geom1)
            if other == "deck":
                continue
            t = self.touch.setdefault(other, {"first": f"step {step}, t={sim._n / sim.fps:.1f} s", "depth_mm": 0.0,
                                              "segments": [seg, seg], "steps": []})
            t["depth_mm"] = round(max(t["depth_mm"], -c.dist * 1000), 2)
            t["segments"] = [min(t["segments"][0], seg), max(t["segments"][1], seg)]
            if step not in t["steps"]:
                t["steps"].append(step)
        mujoco.mj_rnePostConstraint(m, d)
        f0 = float(np.linalg.norm(d.cfrc_int[self.b0, 3:6]))
        fmax = max(float(np.linalg.norm(d.cfrc_int[b, 3:6])) for b in self.bodies)
        self.pull[step] = round(max(self.pull.get(step, 0.0), f0), 3)
        self.tension[step] = round(max(self.tension.get(step, 0.0), fmax), 3)


def inside(sim: st.Sim, w: Watch) -> list[str]:
    """What the lead, as laid, already cuts into by more than 0.2 mm (other than the deck)."""
    m, d = sim.m, sim.d
    mujoco.mj_forward(m, d)
    out = set()
    for c in d.contact[:d.ncon]:
        a, b = c.geom1 in w.lead, c.geom2 in w.lead
        if a != b and c.dist < -0.0002:
            other = w.name(c.geom2 if a else c.geom1)
            if other != "deck":
                out.add(other)
    return sorted(out)


def under_motor(sim: st.Sim) -> list[int]:
    """Lead segments whose ends lie in the motor's footprint and below its underside (pinched under it)."""
    m, d = sim.m, sim.d
    p, R = sim.body_pose("motor")
    out = []
    for i in range(N_SEG):
        g = m.geom(f"lead{i}").id
        c, Rg = d.geom_xpos[g], d.geom_xmat[g].reshape(3, 3)
        half = m.geom_size[g][1]
        for s in (-1, 1):
            q = R.T @ (c + Rg[:, 2] * s * half - p)
            if abs(q[0]) < st.MOTOR_W / 2 and abs(q[1]) < st.MOTOR_L / 2 and q[2] < -st.MOTOR_W / 2 + LEAD_R + 0.001:
                out.append(i)
                break
    return out


def lead_heading(sim: st.Sim, way: str) -> tuple[float, float]:
    """World direction the lead lies (deg), and the share of it pointing away from the arm's base."""
    p, R = sim.body_pose("motor")
    v = R @ np.asarray(WAYS[way][2], float)
    return round(math.degrees(math.atan2(v[1], v[0])) % 360, 1), round(float(v[:2] @ p[:2] / np.linalg.norm(p[:2])), 2)


def run(deck: str, EI: float | None, way: str = "", tape_mm: float | None = None,
        slack_mm: float = 0.0, solid: bool = False, heading_deg: float | None = None) -> tuple[dict, st.Sim | None, list]:
    """One deck's plan with the lead. solid: the keep-out boxes (the auger holder, the shelf, the printer) stop the
    lead as well as the arm. heading_deg: lay the lead in a gentle curve, over its 2nd to 4th joints, so that the
    rest of it heads that way (world degrees) instead of straight out of the grommet."""
    lay = cell.LAYOUTS[f"deck {deck}"]
    cell.configure(lay)
    st.Z_STEP["motor"] = MOTOR_CARRY_M
    tape = None if tape_mm is None else int(round(tape_mm / (LEAD_M * 1000 / N_SEG)))
    m = build(EI, way, tape)
    t0 = time.time()
    res = {"deck": deck, "lead": "none" if EI is None else next(k for k, v in STIFFNESS.items() if v == EI)}
    if solid:
        for k in range(m.ngeom):
            if m.geom_bodyid[k] == 0 and m.geom_contype[k] == 0 and m.geom_conaffinity[k] == 2:
                m.geom_conaffinity[k] |= 1
        res["keep_outs"] = "solid to the lead"
    g = m.opt.gravity.copy()
    m.opt.gravity[:] = 0                        # nothing falls until the plate is in the nest and the lead laid out
    lead_geoms = [k for k in range(m.ngeom) if m.geom(k).name.startswith("lead")]
    flags = m.geom_contype[lead_geoms].copy(), m.geom_conaffinity[lead_geoms].copy()
    m.geom_contype[lead_geoms], m.geom_conaffinity[lead_geoms] = 0, 0   # ... nor touches anything: Sim settles at once
    sim = st.Sim(m, 25)
    m.geom_contype[lead_geoms], m.geom_conaffinity[lead_geoms] = flags
    w = Watch(sim)
    if 1 not in lay["steps"]:
        # a person puts the plate in the nest before laying the motor in its cradle (cell.plan does it at its
        # start, which would put the plate down on top of a lead that had already fallen across the nest)
        b = m.body("plate").id
        adr, dof = m.jnt_qposadr[m.body_jntadr[b]], m.jnt_dofadr[m.body_jntadr[b]]
        sim.d.qpos[adr:adr + 3] = st.plate_world(np.zeros(3)) + np.array([0, 0, 0.0005])
        sim.d.qpos[adr + 3:adr + 7] = st.mat2quat(st.rotz(st.NEST_YAW))
        sim.d.qvel[dof:dof + 6] = 0
        mujoco.mj_forward(m, sim.d)
    if EI is not None:
        res["way"] = way
        res["lead_lies_deg"], res["lead_away_from_base"] = lead_heading(sim, way)
        res["laid"] = "straight out of the grommet, level"
        if heading_deg is not None:
            turn = (heading_deg - res["lead_lies_deg"] + 180) % 360 - 180
            for i in (2, 3, 4):
                j = m.jnt_qposadr[m.joint(f"lead{i}").id]
                a = math.radians(turn / 3)
                sim.d.qpos[j:j + 4] = [math.cos(a / 2), 0, 0, math.sin(a / 2)]
            mujoco.mj_forward(m, sim.d)
            res["laid"] = f"out of the grommet, then curved over 50-100 mm to head {heading_deg:g} deg"
        went = inside(sim, w)
        if went:
            # straight out it would go through the plate or the nest: lay it over them instead (up at 60 deg for
            # three segments, then level about 90 mm up) and let it fall onto them
            for i, a in ((1, -math.pi / 3), (4, math.pi / 3)):
                j = m.jnt_qposadr[m.joint(f"lead{i}").id]
                sim.d.qpos[j:j + 4] = [math.cos(a / 2), 0, math.sin(a / 2), 0]
            still = inside(sim, w)
            res["laid"] = (f"up and over: straight out it went through the {' and the '.join(went)}"
                           + (f" (and still cuts into the {' and the '.join(still)})" if still else ""))
    m.opt.gravity[:] = g
    sim.settle(0.3)
    if EI is not None:
        sim.settle(2.5)                         # the lead falls onto the deck (and whatever is on it) first
    if tape is not None:
        # taped to the table `tape_mm` along the lead from the grommet: where it lies, or brought `slack_mm` closer
        # to the grommet first (by hand, over 1.5 s), so that much of the lead lies loose between
        e = m.equality("tape").id
        pt = sim.d.xpos[m.body(f"lead{tape}").id].copy()
        m.eq_data[e, 0:3] = 0.0
        m.eq_data[e, 3:6] = pt
        sim.d.eq_active[e] = 1
        if slack_mm:
            g0 = sim.d.xpos[m.body("lead0").id].copy()
            v = pt - g0
            v[2] = 0
            dist = float(np.linalg.norm(v))
            to = pt - v / dist * slack_mm / 1000
            for k in range(1, 31):
                m.eq_data[e, 3:6] = pt + (to - pt) * k / 30
                sim.settle(0.05)
            pt = to
            sim.settle(1.0)
        sim.settle(0.3)
        res["tape_mm"] = tape * LEAD_M * 1000 / N_SEG
        res["slack_mm"] = slack_mm
        res["tape_from_grommet_mm"] = {"in the cradle": round(float(np.linalg.norm(
            pt - sim.d.xpos[m.body("lead0").id])) * 1000, 1)}
    snaps = []
    orig_grip = sim.grip

    def grip(w_, dur=0.4):
        if sim.ui["step"] == "2" and not snaps:
            snaps.append(("the motor in its cradle, the plate in the nest", sim.d.qpos.copy()))
        orig_grip(w_, dur)
    sim.grip = grip
    orig_release = sim.release

    def release(width, dur=0.3):
        orig_release(width, dur)
        if sim.ui["step"] == "2":
            snaps.append(("let go in the plate", sim.d.qpos.copy()))
    sim.release = release
    orig_line = sim.line

    def line(p1, R1, dur):
        orig_line(p1, R1, dur)
        if sim.ui["step"] == "2" and sim.held == "motor" and len(snaps) == 1 and p1[2] >= MOTOR_CARRY_M - 1e-6:
            snaps.append(("lifted out of the cradle", sim.d.qpos.copy()))
    sim.line = line
    try:
        cell.plan(sim, lay["steps"])
        res["ok"] = True
    except RuntimeError as e:
        res["ok"] = False
        res["error"] = str(e)[:300]
    snaps.append(("the clip on: the end" if res["ok"] else "where the plan stopped", sim.d.qpos.copy()))
    bad = int(sim.d.warning[mujoco.mjtWarning.mjWARN_BADQACC].number)
    if bad:
        # MuJoCo found the physics blowing up and reset everything to the start: what follows isn't physical
        res["unstable"] = f"MuJoCo reset the simulation {bad} time(s): a lead pulled taut between the tape and " \
                          f"the arm. The numbers below are not physical"
    res["arm_contacts_mm"] = {k: round(v * 1000, 2) for k, v in sorted(sim.contacts.items())}
    res["seated"] = cell.seated(sim, lay["steps"])
    if tape is not None:
        res["tape_from_grommet_mm"]["at the end"] = round(float(np.linalg.norm(
            pt - sim.d.xpos[m.body("lead0").id])) * 1000, 1)
    if EI is not None:
        res["lead_touches"] = w.touch
        res["pull_on_motor_N"] = w.pull
        res["max_tension_N"] = w.tension
        res["under_motor_segments"] = under_motor(sim)
    res["wall_s"] = round(time.time() - t0, 1)
    return res, sim, snaps


def tiles(sim: st.Sim, snaps: list, W: int = 400, H: int = 300) -> list:
    """Each snapshot from above the cradle and the nest, outside the arm's reach, with its caption."""
    from PIL import Image, ImageDraw, ImageFont
    m, d = sim.m, mujoco.MjData(sim.m)
    rgba = m.geom_rgba.copy()
    for g in range(m.ngeom):          # animate_station's lidded part boxes: scenery nothing collides with, not on
        p = m.geom_pos[g]               # Monday's deck, and in the way of the view
        if (m.geom_bodyid[g] == 0 and m.geom_contype[g] == 0 and m.geom_conaffinity[g] == 0 and p[2] < 0.05
                and abs(np.hypot(p[0], p[1]) - st.BOX_R) < 0.07):
            m.geom_rgba[g, 3] = 0.0
    r = mujoco.Renderer(m, H, W)
    cam = mujoco.MjvCamera()
    mid = (np.asarray(st.MOTOR_BIN, float) + np.asarray(st.NEST, float)) / 2
    cam.lookat[:] = [mid[0], mid[1], 0.03]
    cam.distance = 0.40
    cam.azimuth = math.degrees(math.atan2(mid[1], mid[0])) + 180 + 35
    cam.elevation = -48
    font = ImageFont.truetype(st.FONT, 13)
    out = []
    for cap, q in snaps:
        d.qpos[:] = q
        mujoco.mj_forward(m, d)
        r.update_scene(d, camera=cam)
        img = Image.fromarray(r.render()).convert("RGB")
        dr = ImageDraw.Draw(img)
        bb = dr.textbbox((8, 6), cap, font=font)
        dr.rounded_rectangle((bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3), radius=4, fill=(255, 255, 255))
        dr.text((8, 6), cap, font=font, fill=(25, 28, 33))
        out.append(img)
    r.close()
    m.geom_rgba[:] = rgba
    return out


def figure(rows: list, title: str, out: pathlib.Path, W: int = 400, H: int = 300) -> None:
    """rows: (label, the run's result, its tiles)."""
    from PIL import Image, ImageDraw, ImageFont
    fb, fl, fs = (ImageFont.truetype(st.FONT_B, 17), ImageFont.truetype(st.FONT_B, 14),
                  ImageFont.truetype(st.FONT, 14))
    top, band = 36, 46
    sheet = Image.new("RGB", (4 * W, top + len(rows) * (H + band)), (255, 255, 255))
    dr = ImageDraw.Draw(sheet)
    dr.text((10, 9), title, font=fb, fill=(25, 28, 33))
    for k, (label, res, imgs) in enumerate(rows):
        y = top + k * (H + band)
        dr.text((10, y + 4), label, font=fl, fill=(25, 28, 33))
        dr.text((10, y + 23), verdict(res), font=fs, fill=(25, 28, 33))
        for j, img in enumerate(imgs[:4]):
            sheet.paste(img, (j * W, y + band))
    sheet.save(out)


def verdict(res: dict) -> str:
    """One line: what the lead touched besides the deck, and how the motor seated."""
    names = {"link7": "a sleeve", "link8": "a sleeve", "plate": "the plate", "clip": "the clip"}
    touched = sorted({names.get(k, f"the {k}") for k in res.get("lead_touches", {})})
    parts = [("the lead touched " + ", ".join(touched)) if touched else "the lead touched nothing but the deck"]
    for part in ("motor", "clip"):
        s = res.get("seated", {}).get(part)
        if s:
            off = max(abs(v) for v in s["off_mm"])
            parts.append(f"{part} seated" + ("" if off < 0.3 and s["turned_deg"] < 0.3 else
                                              f" {off:.1f} mm off, turned {s['turned_deg']:.1f} deg"))
    parts.append(f"it pulled the motor with at most {max(res.get('pull_on_motor_N', {0: 0}).values()):.2f} N")
    return "; ".join(parts)


STIFF = STIFFNESS["stiff (EI 1e-4 N m2)"]
FIGURE = {("C", STIFF, "side, away from the arm (the template's arrows)"): "Deck C, leads out of the side away from the arm "
                                                                             "(the template's arrows)",
          ("C", STIFF, "up, between the sleeves (rolled a quarter turn)"): "Deck C, leads up (the motor rolled a quarter "
                                                                             "turn)",
          ("B", STIFF, "side, toward the arm (rolled half a turn)"): "Deck B, leads toward the arm (the motor rolled half "
                                                                       "a turn)"}


TAPES = ((150.0, 0.0), (250.0, 0.0), (350.0, 0.0), (350.0, 150.0), (475.0, 250.0))


def tape_study(only: list) -> None:
    """The template's way, with the lead taped to the table 150, 250 or 350 mm along it where it lies, or 350 or
    475 mm along it with 150 or 250 mm of it loose in between."""
    rows = []
    for deck, name in DECKS.items():
        if only and deck not in only:
            continue
        _, lay = ls.chosen(MONDAY / "layout" / name)
        cell.LAYOUTS[f"deck {deck}"] = dict(lay, name=f"deck {deck}, the chosen layout of {name}")
        for tape_mm, slack_mm in TAPES:
            for EI in STIFFNESS.values():
                res, _, _ = run(deck, EI, next(iter(WAYS)), tape_mm, slack_mm)
                print(json.dumps(res), flush=True)
                rows.append(res)
    if not only:
        (HERE / "cable_tape.json").write_text(json.dumps(rows, indent=1))


AUGER_HEADING_DEG = 95.0


def auger_study(only: list) -> None:
    """The template's way with the keep-out boxes solid to the lead (the auger holder is a real 80 mm block on the
    table): the lead laid straight out of the grommet, which on every deck runs into the auger holder about 10 cm
    out, and laid in a curve up the template (toward +y), past the holder's corner."""
    rows = []
    for deck, name in DECKS.items():
        if only and deck not in only:
            continue
        _, lay = ls.chosen(MONDAY / "layout" / name)
        cell.LAYOUTS[f"deck {deck}"] = dict(lay, name=f"deck {deck}, the chosen layout of {name}")
        for heading in (None, AUGER_HEADING_DEG):
            for EI in STIFFNESS.values():
                res, _, _ = run(deck, EI, next(iter(WAYS)), solid=True, heading_deg=heading)
                print(json.dumps(res), flush=True)
                rows.append(res)
    if not only:
        (HERE / "cable_auger.json").write_text(json.dumps(rows, indent=1))


def main() -> None:
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--auger" in sys.argv:
        auger_study(only)
        return
    if "--tape" in sys.argv:
        tape_study(only)
        return
    figure_only = "--figure" in sys.argv
    rows, fig = [], []
    for deck, name in DECKS.items():
        if only and deck not in only:
            continue
        _, lay = ls.chosen(MONDAY / "layout" / name)
        cell.LAYOUTS[f"deck {deck}"] = dict(lay, name=f"deck {deck}, the chosen layout of {name}")
        runs = [(None, "")] + [(EI, way) for way in WAYS for EI in STIFFNESS.values()]
        if figure_only:
            runs = [(EI, way) for d, EI, way in FIGURE if d == deck]
        for EI, way in runs:
            res, sim, snaps = run(deck, EI, way)
            print(json.dumps(res), flush=True)
            rows.append(res)
            if (deck, EI, way) in FIGURE:
                fig.append((FIGURE[(deck, EI, way)], res, tiles(sim, snaps)))
    if len(fig) == len(FIGURE):            # only with every row it shows (not after a one-deck run)
        fig.sort(key=lambda row: list(FIGURE.values()).index(row[0]))
        figure(fig, "The motor's 500 mm lead (red; the stiffer of the two) through the motor step and the clip step, "
                    "MuJoCo", HERE / "cable.png")
    if not only and not figure_only:
        (HERE / "cable.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
