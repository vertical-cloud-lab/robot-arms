"""Meshes for power_assembly.py: the PiPER arm, the gripper and mount, the Pi 5, the doser's
brick and regulator, and the connectors, all as pyvista meshes in millimetres.

Vendor models are fetched at run time into cad/.cache/ (as reference.py does with AgileX's
gripper), never committed:

    PiPER arm        CAD/PIPER.STEP in this repo, split into its eight top-level components
    Raspberry Pi 5   Raspberry Pi's official STEP (MIT), coloured as Raspberry Pi coloured it
    Mean Well GST60A Mean Well's own STEP of the brick (no licence given, so cache only)
    D24V22F5         Pololu's STEP (regulator_housing.BOARDS), coloured from the STEP

Everything else is drawn here from published dimensions: the USB-C plug (USB Type-C spec shell,
8.25 x 2.40 mm), the 5.5 x 2.1 mm barrel plug and jack, WAGO 221-412 and 221-413 lever
connectors (WAGO's drawing: 18.6 x 13.1 x 8.3 and 18.6 x 18.8 x 8.4 mm), a 0.1 in header and a
3-way crimp housing, a USB-C test socket, the Pi's Active Cooler (Raspberry Pi's drawing), and a
meter with its probes.
"""
from __future__ import annotations

import hashlib
import io
import math
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

import cadquery as cq
import numpy as np
import pyvista as pv

HERE = Path(__file__).resolve().parent
CACHE = HERE / ".cache" / "power"
REPO = HERE.parent.parent
PIPER_STEP = REPO / "CAD" / "PIPER.STEP"
PI5_URL = "https://datasheets.raspberrypi.com/rpi5/RaspberryPi5-step.zip"
MEANWELL_URL = "https://www.meanwell.com/Upload/PDF/GST60A/GST60A-3D.zip"


# --- STEP reading ---------------------------------------------------------------------------------

def _fetch(url: str, name: str) -> Path:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / name
    if not path.exists():
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=180) as r:
            path.write_bytes(r.read())
    return path


def _step_from_zip(zpath: Path, name: str) -> Path:
    out = CACHE / name
    if not out.exists():
        with zipfile.ZipFile(zpath) as z:
            steps = [n for n in z.namelist() if n.lower().endswith((".step", ".stp"))]
            out.write_bytes(z.read(max(steps, key=lambda n: z.getinfo(n).file_size)))
    return out


def _tri_mesh(shape, tol: float) -> pv.PolyData | None:
    from OCP.BRep import BRep_Tool
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS

    BRepMesh_IncrementalMesh(shape, tol, False, 0.35, True)
    pts, faces, n0 = [], [], 0
    ex = TopExp_Explorer(shape, TopAbs_FACE)
    while ex.More():
        f = TopoDS.Face_s(ex.Current())
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is not None:
            trsf = loc.Transformation()
            nn = tri.NbNodes()
            for i in range(1, nn + 1):
                p = tri.Node(i).Transformed(trsf)
                pts.append((p.X(), p.Y(), p.Z()))
            rev = f.Orientation() == TopAbs_REVERSED
            for i in range(1, tri.NbTriangles() + 1):
                a, b, c = tri.Triangle(i).Get()
                if rev:
                    b, c = c, b
                faces.append((3, n0 + a - 1, n0 + b - 1, n0 + c - 1))
            n0 += nn
        ex.Next()
    if not faces:
        return None
    return pv.PolyData(np.array(pts, float), np.array(faces, np.int64).ravel())


def step_by_colour(path: Path, tol: float = 0.1) -> dict[str, pv.PolyData]:
    """Every face of a STEP, grouped by its colour (#rrggbb), as meshes in the file's frame."""
    from OCP.BRep import BRep_Builder
    from OCP.Quantity import Quantity_Color, Quantity_TOC_RGB
    from OCP.STEPCAFControl import STEPCAFControl_Reader
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDF import TDF_Label, TDF_LabelSequence
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopAbs import TopAbs_FACE
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopLoc import TopLoc_Location
    from OCP.TopoDS import TopoDS_Compound
    from OCP.XCAFDoc import XCAFDoc_ColorTool, XCAFDoc_ColorType, XCAFDoc_DocumentTool

    doc = TDocStd_Document(TCollection_ExtendedString("doc"))
    r = STEPCAFControl_Reader()
    r.SetColorMode(True)
    r.ReadFile(str(path))
    r.Transfer(doc)
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())

    def colour(obj, is_label):
        c = Quantity_Color()
        for t in (XCAFDoc_ColorType.XCAFDoc_ColorSurf, XCAFDoc_ColorType.XCAFDoc_ColorGen):
            ok = XCAFDoc_ColorTool.GetColor_s(obj, t, c) if is_label else ct.GetColor(obj, t, c)
            if ok:
                v = c.Values(Quantity_TOC_RGB)
                return "#%02x%02x%02x" % tuple(int(round(min(max(x, 0), 1) * 255)) for x in v)
        return None

    groups: dict[str, list] = defaultdict(list)

    def walk(lab, loc, inherited):
        col = colour(lab, True) or inherited
        if st.IsReference_s(lab):
            ref = TDF_Label()
            st.GetReferredShape_s(lab, ref)
            walk(ref, loc.Multiplied(st.GetLocation_s(lab)), col)
            return
        if st.IsAssembly_s(lab):
            comps = TDF_LabelSequence()
            st.GetComponents_s(lab, comps, False)
            for i in range(1, comps.Length() + 1):
                walk(comps.Value(i), loc, col)
            return
        shape = st.GetShape_s(lab)
        ex = TopExp_Explorer(shape, TopAbs_FACE)
        while ex.More():
            f = ex.Current()
            groups[colour(f, False) or col or "#9a9a9a"].append(f.Moved(loc))
            ex.Next()

    free = TDF_LabelSequence()
    st.GetFreeShapes(free)
    for i in range(1, free.Length() + 1):
        walk(free.Value(i), TopLoc_Location(), None)
    out = {}
    for hx, faces in groups.items():
        comp, b = TopoDS_Compound(), BRep_Builder()
        b.MakeCompound(comp)
        for f in faces:
            b.Add(comp, f)
        m = _tri_mesh(comp, tol)
        if m is not None:
            out[hx] = m
    return out


def _cached_group(key: str, build) -> dict[str, pv.PolyData]:
    d = CACHE / key
    if d.exists() and any(d.glob("*.vtp")):
        return {p.stem: pv.read(p) for p in sorted(d.glob("*.vtp"))}
    meshes = build()
    d.mkdir(parents=True, exist_ok=True)
    for k, m in meshes.items():
        m.save(d / f"{k.lstrip('#')}.vtp")
    return {k.lstrip("#"): m for k, m in meshes.items()}


def arm_components() -> dict[str, pv.PolyData]:
    """CAD/PIPER.STEP's eight top-level components, c1 (J1 base) to c8 (the J6 flange), in its own
    frame: +Y up from the base, the arm folded, the flange facing -Z."""
    def build():
        from OCP.STEPCAFControl import STEPCAFControl_Reader
        from OCP.TCollection import TCollection_ExtendedString
        from OCP.TDF import TDF_LabelSequence
        from OCP.TDocStd import TDocStd_Document
        from OCP.XCAFDoc import XCAFDoc_DocumentTool
        doc = TDocStd_Document(TCollection_ExtendedString("doc"))
        r = STEPCAFControl_Reader()
        r.ReadFile(str(PIPER_STEP))
        r.Transfer(doc)
        st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
        roots = TDF_LabelSequence()
        st.GetFreeShapes(roots)
        comps = TDF_LabelSequence()
        st.GetComponents_s(roots.Value(1), comps)
        return {f"c{i}": _tri_mesh(st.GetShape_s(comps.Value(i)), 0.15) for i in range(1, comps.Length() + 1)}
    return _cached_group("arm", build)


def pi5() -> dict[str, pv.PolyData]:
    """Raspberry Pi's STEP: origin at the board's corner, +X along the 85 mm edge, +Y along the 56 mm
    edge (USB-C and micro-HDMI on y = 0), +Z the component side. Keys are the STEP's colours."""
    return _cached_group("pi5", lambda: step_by_colour(
        _step_from_zip(_fetch(PI5_URL, "RaspberryPi5-step.zip"), "RaspberryPi5.step"), tol=0.2))


def meanwell() -> dict[str, pv.PolyData]:
    """Mean Well's GST60A STEP, in its own frame."""
    return _cached_group("meanwell", lambda: step_by_colour(
        _step_from_zip(_fetch(MEANWELL_URL, "GST60A-3D.zip"), "GST60A.step"), tol=0.15))


def d24v22f5() -> dict[str, pv.PolyData]:
    """Pololu's D24V22F5 STEP, PCB on z = 0..1.02, the pin row along y = 1.27."""
    import regulator_housing as rh
    return _cached_group("d24v22f5", lambda: step_by_colour(rh.fetch_board("d24v22f5"), tol=0.03))


# --- small parts drawn from published dimensions ------------------------------------------------------

def mesh(wp, tol: float = 0.05) -> pv.PolyData:
    shape = wp.val() if isinstance(wp, cq.Workplane) else wp
    verts, tris = shape.tessellate(tol, 0.25)
    return pv.PolyData(np.array([(v.x, v.y, v.z) for v in verts]), np.hstack([[3, *t] for t in tris]))


def rbox(x, y, z, r=0.0, centre=(0, 0, 0)) -> cq.Workplane:
    b = cq.Workplane("XY").box(x, y, z)
    if r > 0:
        b = b.edges("|Z").fillet(min(r, x / 2 - 0.01, y / 2 - 0.01))
    return b.translate(centre)


def usb_c_plug() -> dict[str, cq.Workplane]:
    """Plug end of a cable. Mating axis Z: the shell runs from z = -6.65 to 0 (its tip at -6.65),
    the overmould from 0 to 18, the cable leaves at +Z. The shell's long side is along X."""
    shell = (cq.Workplane("XY").slot2D(8.25, 2.40).extrude(6.65)
             .faces(">Z").workplane().slot2D(7.45, 1.60).cutBlind(-6.4).translate((0, 0, -6.65)))
    tongue = cq.Workplane("XY").slot2D(6.7, 0.7).extrude(5.6).translate((0, 0, -6.2))
    over = (cq.Workplane("XY").slot2D(12.0, 6.5).extrude(16.0)
            .faces(">Z").workplane().slot2D(12.0, 6.5).workplane(offset=2.0).circle(2.6).loft())
    return {"shell": shell, "insulator": tongue, "overmould": over}


def barrel_plug() -> dict[str, cq.Workplane]:
    """5.5 x 2.1 mm plug, mating axis Z: barrel from z = -10 to 0, overmould 0 to 24, cable at +Z."""
    barrel = cq.Workplane("XY").circle(2.75).circle(1.05).extrude(10.0).translate((0, 0, -10.0))
    over = (cq.Workplane("XY").circle(4.75).extrude(16.0).faces(">Z").workplane()
            .circle(4.75).workplane(offset=8.0).circle(2.4).loft())
    return {"barrel": barrel, "overmould": over}


def barrel_jack_inline() -> dict[str, cq.Workplane]:
    """Female 5.5 x 2.1 mm jack on a lead: opening at z = 0 facing +Z, body down to -26, lead at -Z."""
    body = (cq.Workplane("XY").circle(5.5).extrude(20.0).faces("<Z").workplane()
            .circle(5.5).workplane(offset=6.0).circle(2.4).loft()).translate((0, 0, -20.0))
    body = body.cut(cq.Workplane("XY").circle(2.85).extrude(11.0).translate((0, 0, -10.5)))
    pin = cq.Workplane("XY").circle(1.0).extrude(9.0).translate((0, 0, -10.0))
    return {"body": body, "pin": pin}


def wago(ways: int, lever_open: float = 0.0) -> dict[str, cq.Workplane]:
    """WAGO 221-41x: X across the ways (pitch 5.7 mm), conductors enter from -Y, the clamp's top at
    z = 8.3. lever_open 0 (closed, flat on top) to 1 (up at 90 degrees). Clear housing, orange levers."""
    w = 13.1 if ways == 2 else 18.8
    housing = rbox(w, 18.6, 8.3, 1.2, (0, 0, 4.15))
    holes = None
    for i in range(ways):
        x = (i - (ways - 1) / 2) * 5.7
        h = cq.Workplane("XZ").center(x, 3.6).circle(1.6).extrude(-14.0).translate((0, -9.4, 0))
        holes = h if holes is None else holes.union(h)
    housing = housing.cut(holes)
    levers = None
    a = math.radians(90 * lever_open)
    for i in range(ways):
        x = (i - (ways - 1) / 2) * 5.7
        lv = rbox(4.6, 15.0, 2.2, 0.8, (0, 7.5, 1.1))
        lv = lv.rotate((0, 0, 0), (1, 0, 0), math.degrees(a)).translate((x, -6.5, 8.3))
        levers = lv if levers is None else levers.union(lv)
    clamp = None
    for i in range(ways):
        x = (i - (ways - 1) / 2) * 5.7
        c = rbox(3.0, 8.0, 3.0, 0.0, (x, 1.0, 3.6))
        clamp = c if clamp is None else clamp.union(c)
    return {"housing": housing, "levers": levers, "clamp": clamp}


def header_5(board_pcb_t: float = 1.02) -> dict[str, cq.Workplane]:
    """A 5 x 1 straight 0.1 in male header soldered into the D24V22F5's pin row (y = 1.27), its
    spacer under the board and the long pins pointing down, as on the doser's board."""
    spacer = rbox(12.7, 2.54, 2.5, 0.0, (6.35, 1.27, -1.25))
    pins = None
    for i in range(5):
        x = 1.27 + 2.54 * i
        p = cq.Workplane("XY").rect(0.64, 0.64).extrude(11.5).translate((x, 1.27, -8.5))
        p = p.union(cq.Workplane("XY").circle(0.75).extrude(0.6).translate((x, 1.27, board_pcb_t)))   # solder
        pins = p if pins is None else pins.union(p)
    return {"spacer": spacer, "pins": pins}


def crimp_housing_3() -> cq.Workplane:
    """3-way 0.1 in female crimp housing on pins 3 to 5 (VIN, GND, VOUT): x 5.08..12.70, 14.5 long."""
    h = rbox(7.62, 2.54, 14.5, 0.3, (8.89, 1.27, -2.5 - 7.25))
    for i in range(3):
        h = h.cut(cq.Workplane("XY").rect(1.0, 1.0).extrude(3.0).translate((6.35 + 2.54 * i, 1.27, -2.6)))
    return h


def usb_c_test_socket() -> dict[str, cq.Workplane]:
    """A USB-C receptacle breakout (the ELC's 24-pin test socket kind): 26 x 18 mm PCB, receptacle
    opening at the -Y edge facing -Y, and labelled VBUS and GND pins along the +Y edge."""
    pcb = rbox(26.0, 18.0, 1.6, 1.0, (0, 0, 0.8))
    rec = (cq.Workplane("XZ").slot2D(8.94, 3.16).extrude(-7.3).translate((0, -9.0, 1.6 + 1.6)))
    rec = rec.cut(cq.Workplane("XZ").slot2D(8.34, 2.56).extrude(-6.5).translate((0, -9.1, 3.2)))
    pins = None
    for i, x in enumerate((-7.62, -5.08, 5.08, 7.62)):
        p = cq.Workplane("XY").rect(0.64, 0.64).extrude(8.0).translate((x, 6.5, 1.6))
        pins = p if pins is None else pins.union(p)
    return {"pcb": pcb, "receptacle": rec, "pins": pins}


def active_cooler() -> dict[str, cq.Workplane]:
    """Raspberry Pi's Active Cooler in the Pi 5 STEP's frame, from its mechanical drawing
    (RP-008187-DS-1): a 63.5 x 42.5 mm footprint at x 0.75..64.25, y 6.75..49.25, from 2.8 mm above the
    board's underside to 16.5 mm, with a 30 mm fan centred at (43.25, 32.95)."""
    base = rbox(63.5, 42.5, 2.0, 2.0, (32.5, 28.0, 3.8))
    fins = None
    for i in range(8):
        f = rbox(1.2, 40.0, 11.7, 0.0, (2.5 + i * 3.4, 28.0, 4.8 + 5.85))
        fins = f if fins is None else fins.union(f)
    fan = rbox(30.0, 30.0, 11.7, 3.0, (43.25, 32.95, 4.8 + 5.85))
    fan = fan.cut(cq.Workplane("XY").circle(13.5).extrude(10.0).translate((43.25, 32.95, 7.5)))
    hub = cq.Workplane("XY").circle(5.5).extrude(10.0).translate((43.25, 32.95, 6.0))
    blades = None
    for k in range(7):
        bl = rbox(8.5, 2.0, 7.0, 0.0, (9.5, 0, 11.0)).rotate((0, 0, 0), (0, 0, 1), k * 360 / 7)
        bl = bl.translate((43.25, 32.95, 0))
        blades = bl if blades is None else blades.union(bl)
    return {"heatsink": base.union(fins), "fan_frame": fan, "fan": hub.union(blades)}


def jack_terminal() -> dict[str, cq.Workplane]:
    """Female 5.5 x 2.1 mm jack with a 2-way screw terminal (Pololu 2449 / Adafruit 368 kind): opening at
    z = 0 facing +Z, round body to z = -15, block to -22, green terminal -30..-21.5 with its screws on
    +Y and the wire entries facing -Z; + at x = +2.5, - at x = -2.5."""
    body = cq.Workplane("XY").circle(5.75).extrude(15.0).translate((0, 0, -15.0))
    body = body.union(rbox(12.0, 11.0, 7.0, 1.0, (0, 0, -18.5)))
    body = body.cut(cq.Workplane("XY").circle(2.85).extrude(13.0).translate((0, 0, -12.5)))
    pin = cq.Workplane("XY").circle(1.0).extrude(10.0).translate((0, 0, -11.0))
    term = rbox(10.0, 8.0, 8.5, 0.5, (0, 0, -25.75))
    for x in (-2.5, 2.5):
        term = term.cut(cq.Workplane("XY").rect(2.6, 2.6).extrude(5.0).translate((x, -1.0, -30.5)))
    screws = None
    for x in (-2.5, 2.5):
        s = cq.Workplane("XZ").center(x, -26.0).circle(1.4).extrude(-1.0).translate((0, 4.0, 0))
        screws = s if screws is None else screws.union(s)
    return {"body": body, "pin": pin, "terminal": term, "screws": screws}


def power_strip() -> dict[str, cq.Workplane]:
    """A desk power strip, 260 x 55 x 40 mm, sockets on +Z, one socket's centre at (60, 0)."""
    case = rbox(260, 55, 40, 8, (0, 0, 20))
    sockets = None
    for x in (-90, -30, 30, 90):
        s = cq.Workplane("XY").rect(30, 30).extrude(1.2).edges("|Z").fillet(4).translate((x, 0, 40))
        sockets = s if sockets is None else sockets.union(s)
    return {"case": case, "sockets": sockets}


def multimeter() -> dict[str, cq.Workplane]:
    """A handheld meter lying on its back: display up (+Z), jacks toward -Y. 75 x 150 x 40 mm."""
    case = rbox(75, 150, 38, 8, (0, 0, 19))
    lcd = rbox(58, 38, 1.0, 2, (0, 42, 38.2))
    dial = cq.Workplane("XY").circle(19).extrude(4).translate((0, -10, 38))
    jacks = None
    for x in (-24, -8, 8, 24):
        j = cq.Workplane("XY").circle(4.0).extrude(2).translate((x, -60, 38))
        jacks = j if jacks is None else jacks.union(j)
    return {"case": case, "lcd": lcd, "dial": dial, "jacks": jacks}


def probe() -> dict[str, cq.Workplane]:
    """A meter probe with its tip at the origin, pointing -Z (the body runs up +Z)."""
    tip = cq.Workplane("XY").circle(0.5).workplane(offset=14).circle(1.0).loft().translate((0, 0, 0))
    body = (cq.Workplane("XY").circle(3.2).workplane(offset=8).circle(4.5).loft()
            .faces(">Z").workplane().circle(4.5).extrude(90).translate((0, 0, 14)))
    guard = cq.Workplane("XY").circle(6.5).extrude(3).translate((0, 0, 30))
    return {"tip": tip, "body": body.union(guard)}


# --- swept cables -------------------------------------------------------------------------------------

def tube_path(points, radius: float, n: int = 120, sides: int = 14) -> pv.PolyData:
    pts = np.asarray(points, float)
    if len(pts) > 2:
        spl = pv.Spline(pts, n)
    else:
        spl = pv.lines_from_points(np.linspace(pts[0], pts[1], n))
    return spl.tube(radius=radius, n_sides=sides, capping=True)


def spline_length(points, n: int = 200) -> float:
    pts = np.asarray(points, float)
    spl = pv.Spline(pts, n) if len(pts) > 2 else pv.lines_from_points(pts)
    return float(np.linalg.norm(np.diff(spl.points, axis=0), axis=1).sum())


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()
