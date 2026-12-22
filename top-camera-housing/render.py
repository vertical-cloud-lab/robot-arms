"""Figures for the #119 top-camera housing.

    xvfb-run -a python render.py     # after build.py

1-location.png   the cell (#38's PVC cube, PR #9's table layout) and where the housing hangs, with its view
2-parts.png      the printed parts, as printed
3-body-dims.png  the body's fastening dimensions next to the Pi 5's and the camera's
4-clip-dims.png  the clip's fastening dimensions next to the rail's and the M4 pivot's
5-assembly.png   assembled on the rail, and exploded
6-balance.png    side section: pivot, centre of mass, and the 65 deg view axis
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pyvista as pv  # noqa: E402
import trimesh  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, Polygon as MPoly, Rectangle  # noqa: E402

import build as B  # noqa: E402

pv.OFF_SCREEN = True
HERE = B.HERE
RES = json.loads((HERE / "results.json").read_text())
U_PLATE = RES["u_plate_mm"]
PART_C = "#f4f1ea"      # white PETG
PART_EDGE = "#8a8578"
PI_C, CAM_C, LENS_C = "#2f7d4f", "#1f6b45", "#141414"
PVC_C, PLY_C, CLOTH_C = "#f7f7f2", "#e2cfa6", "#e9e1cf"
ACCENT = "#d9480f"
BG = "#eef1f5"


def pvm(m):
    f = np.hstack([np.full((len(m.faces), 1), 3), m.faces]).ravel()
    return pv.PolyData(np.asarray(m.vertices, float), f)


def body_to_view(p):
    """Body frame (u, v, s) -> render frame (x = s along the rail, y = u into the cell, z = v up)."""
    p = np.asarray(p, float)
    return np.stack([p[..., 2], p[..., 0], p[..., 1]], -1)


def tf(m, fn):
    o = m.copy()
    o.vertices = fn(o.vertices)
    return o


def parts():
    body, conn, t_axis = B.make_body(U_PLATE)
    clip = B.make_clip()
    clip_a = clip.copy(); clip_a.apply_translation((0, 0, -B.CLIP_GAP - B.CLIP_W))
    clip_b = clip.copy(); clip_b.apply_translation((0, 0, B.W + B.CLIP_GAP))
    pi = B.pi_meshes(U_PLATE)
    cam = B.cam_meshes(conn, t_axis)
    bolts = []
    for z0, z1, zh in ((-B.CLIP_GAP - B.CLIP_W, -B.CLIP_GAP - B.CLIP_W + B.BOLT_L, -B.CLIP_GAP - B.CLIP_W - 4),
                       (B.W + B.CLIP_GAP + B.CLIP_W, B.W + B.CLIP_GAP + B.CLIP_W - B.BOLT_L, B.W + B.CLIP_GAP + B.CLIP_W + 4)):
        bolts.append(B.cyl((0, 0, z0), (0, 0, z1), 2.0, 24))
        bolts.append(B.cyl((0, 0, z0), (0, 0, zh), 3.5, 24))
    for z0 in (-B.CLIP_GAP, B.W + 0.5):
        bolts.append(B.cyl((0, 0, z0), (0, 0, z0 + B.M4_NUT_H), 4.0, 6))
    pipe = B.cyl((0, B.PIV, -110), (0, B.PIV, B.W + 110), B.PIPE_OD / 2, 64)
    return dict(body=body, clip_a=clip_a, clip_b=clip_b, pi=pi, cam=cam, bolts=bolts, pipe=pipe, conn=conn, t_axis=t_axis)


def add(pl, m, color, fn=body_to_view, **kw):
    pl.add_mesh(pvm(tf(m, fn)), color=color, smooth_shading=False, **kw)


def add_assembly(pl, P, fn=body_to_view, explode=0.0, show_pipe=True):
    e = explode
    sh = lambda d: (lambda v: fn(v + np.asarray(d) * e))
    add(pl, P["body"], PART_C, fn, specular=0.2)
    add(pl, P["clip_a"], PART_C, sh((0, 0, -40)), specular=0.2)
    add(pl, P["clip_b"], PART_C, sh((0, 0, 40)), specular=0.2)
    for k, m in P["pi"].items():
        c = {"pcb": PI_C, "cooler": "#9aa3ad", "usb_c_plug": "#222222", "sd": "#555555"}.get(k, "#c9ccd1")
        add(pl, m, c, sh((45, 0, 0)))
    for k, m in P["cam"].items():
        c = {"cam_pcb": CAM_C, "cam_fpc": "#3a2a1a"}.get(k, LENS_C)
        add(pl, m, c, sh((30 * B.D[0], 30 * B.D[1], 0)))
    for i, m in enumerate(P["bolts"]):
        d = (0, 0, -70) if (m.vertices[:, 2].mean() < B.W / 2) else (0, 0, 70)
        add(pl, m, "#5b5f66", sh(d), metallic=0.6)
    if show_pipe:
        add(pl, P["pipe"], PVC_C, fn, opacity=0.55)


# ------------------------------------------------------------------ 1. location in the cell
def to_arm(v):
    v = np.asarray(v, float)
    return np.stack([B.H_RAIL - v[..., 0], v[..., 2] - B.W / 2, B.Z_RAIL - B.PIV + v[..., 1]], -1)


def fig_location(P):
    pl = pv.Plotter(window_size=(1700, 1150))
    pl.set_background(BG)
    h, r = B.H_RAIL, B.PIPE_OD / 2
    zb, zt = r - B.PLY_T, B.Z_RAIL
    pipes = []
    for a in (-h, h):
        pipes += [((a, -h, zt), (a, h, zt)), ((-h, a, zt), (h, a, zt)), ((a, -h, zb), (a, h, zb)), ((-h, a, zb), (h, a, zb))]
    for a in (-h, h):
        for b in (-h, h):
            pipes.append(((a, b, zb), (a, b, zt)))
    for p0, p1 in pipes:
        wall_top = abs(p0[0] - h) < 1 and abs(p1[0] - h) < 1 and p0[2] > 1000
        pl.add_mesh(pv.Tube(pointa=p0, pointb=p1, radius=r, n_sides=24), color=ACCENT if wall_top else PVC_C,
                    opacity=1.0 if wall_top else 0.9)
    for a in (-h, h):
        for b in (-h, h):
            for z in (zb, zt):
                pl.add_mesh(pv.Sphere(radius=r * 1.25, center=(a, b, z)), color=PVC_C)
    P2 = B.IN * 24
    pl.add_mesh(pv.Box((-P2, P2, -P2, P2, -B.PLY_T, 0)), color=PLY_C)
    # the A1 mini and AMS lite along the wall (PR #9's layout), the arm's reach, and J1
    pl.add_mesh(pv.Box((400 - 157, 400 + 157, 360 - 173, 360 + 173, 0, 365)), color="#b9bec6", opacity=0.6)
    pl.add_mesh(pv.Box((440 - 110, 440 + 110, -40 - 150, -40 + 150, 0, 400)), color="#c7ccd3", opacity=0.5)
    sph = pv.Sphere(radius=766, center=(0, 0, 123), theta_resolution=60, phi_resolution=60).clip("z", origin=(0, 0, 0), invert=False)
    pl.add_mesh(sph, color="#3b6fd8", opacity=0.10)
    pl.add_mesh(pv.Cylinder(center=(0, 0, 60), direction=(0, 0, 1), radius=60, height=120), color="#444444")
    # the housing
    add_assembly(pl, P, fn=to_arm, show_pipe=False)
    # the camera's view, out to the plywood
    lens = np.array(RES["lens_arm_mm"])
    fwd = np.array(RES["view_arm"]); fwd /= np.linalg.norm(fwd)
    side = np.array([0, 1.0, 0])
    up = np.cross(side, fwd)
    th, tv = np.tan(np.radians(B.HFOV / 2)), np.tan(np.radians(B.VFOV / 2))
    corners = []
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        d = fwd + sx * th * side + sy * tv * up
        ts = [-lens[2] / d[2] if d[2] < -1e-6 else 1e9]
        ts.append((-h - lens[0]) / d[0] if d[0] < -1e-6 else 1e9)
        ts += [((sg * h) - lens[1]) / d[1] for sg in (-1, 1) if abs(d[1]) > 1e-6 and ((sg * h) - lens[1]) / d[1] > 0]
        corners.append(lens + min(ts) * d)
    pts = np.vstack([lens] + corners)
    faces = np.hstack([[3, 0, 1, 2], [3, 0, 2, 3], [3, 0, 3, 4], [3, 0, 4, 1]])
    pl.add_mesh(pv.PolyData(pts, faces), color="#f08c00", opacity=0.12)
    pl.add_mesh(pv.lines_from_points(np.vstack([corners, corners[:1]])), color="#f08c00", line_width=3)
    pl.add_point_labels([(h, h * 0.55, zt + 60)], ["Wall-side top rail (block wall)"], font_size=20, text_color=ACCENT,
                        shape_opacity=0.0, show_points=False, always_visible=True)
    pl.add_point_labels([(h, 0, zt - 150)], ["Housing: middle of the rail"], font_size=22, text_color="black",
                        shape_color="white", shape_opacity=0.85, show_points=False, always_visible=True)
    pl.add_point_labels([(-h, 0, 40)], ["Front (open side)"], font_size=18, shape_opacity=0.0, show_points=False, always_visible=True)
    pl.add_point_labels([(400, 360, 420)], ["A1 mini"], font_size=16, shape_opacity=0.0, show_points=False, always_visible=True)
    pl.add_point_labels([(0, -560, 900)], ["Arm reach (766 mm)"], font_size=16, text_color="#3b6fd8", shape_opacity=0.0,
                        show_points=False, always_visible=True)
    pl.camera_position = [(-2900, -2500, 2500), (150, 0, 550), (0, 0, 1)]
    pl.camera.zoom(1.0)
    a = pl.screenshot(None, return_img=True)
    pl.close()
    # zoom on the rail
    pl = pv.Plotter(window_size=(800, 1150))
    pl.set_background(BG)
    pl.add_mesh(pv.Tube(pointa=(h, -h, zt), pointb=(h, h, zt), radius=r, n_sides=32), color=PVC_C)
    pl.add_mesh(pv.Tube(pointa=(-h, h, zt), pointb=(h, h, zt), radius=r, n_sides=32), color=PVC_C)
    pl.add_mesh(pv.Tube(pointa=(h, h, zt), pointb=(h, h, zt - 400), radius=r, n_sides=32), color=PVC_C)
    add_assembly(pl, P, fn=to_arm, show_pipe=False)
    pl.add_mesh(pv.PolyData(pts, faces), color="#f08c00", opacity=0.12)
    pl.camera_position = [(h - 520, -330, zt - 250), (h, 0, zt - 80), (0, 0, 1)]
    b = pl.screenshot(None, return_img=True)
    pl.close()
    fig = plt.figure(figsize=(17, 8.4), dpi=110)
    ax = fig.add_axes([0, 0, 0.67, 0.93]); ax.imshow(a); ax.axis("off")
    ax2 = fig.add_axes([0.675, 0.0, 0.32, 0.93]); ax2.imshow(b); ax2.axis("off")
    ax2.set_title("Seen from inside the cell", fontsize=13)
    fig.suptitle("Where it hangs: middle of the wall-side top rail (PR #9's layout 4 top camera), looking 65° down into the cell",
                 fontsize=15, y=0.985)
    fig.savefig(HERE / "1-location.png", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ 2. the printed parts
def fig_parts(P):
    imgs = []
    for name, m, cp in (("Body (print 1)", B.make_body(U_PLATE)[0], [(260, 200, 220), (0, 0, 33), (0, 0, 1)]),
                        ("Rail clip (print 2)", B.make_clip(), [(110, 80, 120), (0, 10, 5), (0, 0, 1)])):
        pl = pv.Plotter(window_size=(900, 900))
        pl.set_background("white")
        mm = m.copy()
        lo = mm.bounds[0]
        mm.apply_translation((-(mm.bounds[0][0] + mm.bounds[1][0]) / 2, -(mm.bounds[0][1] + mm.bounds[1][1]) / 2, -lo[2]))
        pl.add_mesh(pvm(mm), color=PART_C, specular=0.3, show_edges=False)
        pl.add_mesh(pvm(mm).extract_feature_edges(40), color=PART_EDGE, line_width=1.2)
        pl.add_mesh(pv.Plane(center=(0, 0, -0.2), i_size=200, j_size=200), color="#2b2b2b", opacity=0.25)
        pl.camera_position = cp
        pl.reset_camera(); pl.camera.zoom(1.25)
        imgs.append((name, pl.screenshot(None, return_img=True), m))
        pl.close()
    fig, axs = plt.subplots(1, 2, figsize=(15, 7.6), dpi=110)
    for ax, (name, im, m) in zip(axs, imgs):
        ax.imshow(im); ax.axis("off")
        e = m.extents
        ax.set_title(f"{name}\n{e[0]:.0f} × {e[1]:.0f} mm footprint, {e[2]:.0f} mm tall, as it sits on the bed",
                     fontsize=13)
    fig.suptitle("Printed parts, in print orientation (no supports: every part is a profile standing on the bed)",
                 fontsize=15)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(HERE / "2-parts.png", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ dimension helpers (matplotlib)
def dim(ax, p0, p1, text, off=(0, 0), color="#c92a2a", fs=10, rot=None):
    p0, p1, off = np.asarray(p0, float), np.asarray(p1, float), np.asarray(off, float)
    a, b = p0 + off, p1 + off
    for p, q in ((p0, a), (p1, b)):
        if np.linalg.norm(off) > 0:
            ax.plot([p[0], q[0]], [p[1], q[1]], color=color, lw=0.6)
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<|-|>", mutation_scale=9, color=color, lw=1.0))
    m = (a + b) / 2
    ang = np.degrees(np.arctan2(b[1] - a[1], b[0] - a[0])) if rot is None else rot
    if ang > 90: ang -= 180
    if ang < -90: ang += 180
    ax.text(m[0], m[1], text, color=color, fontsize=fs, ha="center", va="center", rotation=ang,
            bbox=dict(fc="white", ec="none", pad=0.6))


def poly_patch(ax, geom, fc=PART_C, ec="#333", lw=1.0, **kw):
    geoms = getattr(geom, "geoms", [geom])
    for g in geoms:
        ax.add_patch(MPoly(np.asarray(g.exterior.coords), closed=True, fc=fc, ec=ec, lw=lw, **kw))
        for i in g.interiors:
            ax.add_patch(MPoly(np.asarray(i.coords), closed=True, fc="white", ec=ec, lw=lw))


# ------------------------------------------------------------------ 3. body dims + Pi 5 + camera
def fig_body_dims(P):
    prof, conn, t_axis = B.body_profile(U_PLATE, (conn0 := B.cam_frame(U_PLATE)[0] - (B.SHELF_T + B.STANDOFF) * B.D
                                                 + 30 * B.cam_frame(U_PLATE)[1])[1])
    fig = plt.figure(figsize=(18, 10), dpi=110)
    # (a) the body's front (Pi side), looking from inside the cell: pads and the Pi outline
    ax = fig.add_axes([0.02, 0.06, 0.30, 0.84])
    v_top, v_bot = 5.0, prof.bounds[1]
    ax.add_patch(Rectangle((0, v_bot), B.W, v_top - v_bot, fc=PART_C, ec="#333"))
    hole_pts = []
    for xb, yb in B.PI_HOLES:
        p = B.pi_to_body(xb, yb, 0, U_PLATE)
        hole_pts.append((p[2], p[1]))
        ax.add_patch(Circle((p[2], p[1]), B.PAD_D / 2, fc="#ddd6c6", ec="#333"))
        ax.add_patch(Circle((p[2], p[1]), B.PI_PILOT / 2, fc="white", ec="#333"))
    for v in [B.pi_to_body(x, 0, 0, U_PLATE)[1] for x in (14.0, 24.0, 34.0, 44.0, 54.0)]:
        ax.add_patch(Rectangle((14.0, v - 2.5), B.W - 28.0, 5.0, fc="white", ec="#777", lw=0.6))
    s0 = (B.W - B.PI_W) / 2
    ax.add_patch(Rectangle((s0, B.PI_TOP - B.PI_L), B.PI_W, B.PI_L, fc="none", ec=PI_C, lw=1.6, ls="--"))
    ax.text(B.W / 2, B.PI_TOP - B.PI_L / 2 + 8, "Pi 5 outline\n(component side\nfaces you)", color=PI_C, ha="center", fontsize=10)
    (x0, y0), (x1, y1) = hole_pts[0], hole_pts[3]
    dim(ax, (min(x0, x1), min(y0, y1)), (max(x0, x1), min(y0, y1)), f"{B.PI_W - 7:.0f}", off=(0, -9))
    dim(ax, (max(x0, x1), max(y0, y1)), (max(x0, x1), min(y0, y1)), f"{61.5 - 3.5:.0f}", off=(10, 0))
    dim(ax, (0, v_bot - 4), (B.W, v_bot - 4), f"{B.W:.0f} (along the rail)", off=(0, -3))
    ax.annotate("4 pads Ø6.5 × 5 mm tall\npilot Ø2.2 for M2.5 × 12", xy=hole_pts[1], xytext=(B.W + 6, hole_pts[1][1] + 12),
                fontsize=10, arrowprops=dict(arrowstyle="->"))
    ax.annotate("Ø4.5 bore through the\nbarrel (pivot, on M4)", xy=(B.W - 3, 0), xytext=(B.W + 6, 20), fontsize=10,
                arrowprops=dict(arrowstyle="->"))
    ax.add_patch(Rectangle((0, -B.BAR_R), B.W, 2 * B.BAR_R, fc="#e8e2d4", ec="#333"))
    ax.plot([0, B.W], [0, 0], "k-.", lw=0.8)
    ax.set_xlim(-14, B.W + 40); ax.set_ylim(v_bot - 18, 32); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Body, front: Pi 5 mount (from inside the cell)", fontsize=13)
    # (b) Pi 5 with its holes
    ax = fig.add_axes([0.33, 0.50, 0.23, 0.40])
    ax.add_patch(Rectangle((0, 0), B.PI_L, B.PI_W, fc="#3c9a62", ec="#123", lw=1.2))
    for xb, yb in B.PI_HOLES:
        ax.add_patch(Circle((xb, yb), 1.35, fc="white", ec="#123"))
    ax.add_patch(Rectangle((10, 9), 45, 38, fc="#aab2bb", ec="#555")); ax.text(32.5, 28, "Active\nCooler", ha="center", va="center", fontsize=9)
    ax.add_patch(Rectangle((66, 2), 21.5, 52, fc="#c9ccd1", ec="#555")); ax.text(77, 28, "USB /\nEth", ha="center", va="center", fontsize=9)
    ax.add_patch(Rectangle((7.6, -1.2), 7.2, 7.5, fc="#888", ec="#333")); ax.text(11.2, -6.5, "USB-C", ha="center", fontsize=9)
    ax.add_patch(Rectangle((-2.5, 21), 4, 14, fc="#666", ec="#333")); ax.text(-15, 28, "PCIe\nedge", ha="right", va="center", fontsize=8)
    dim(ax, (3.5, 52.5), (61.5, 52.5), "58", off=(0, 8))
    dim(ax, (3.5, 52.5), (3.5, 3.5), "49", off=(-10, 0))
    dim(ax, (0, -10), (85, -10), "85", off=(0, -3))
    dim(ax, (88, 0), (88, 56), "56", off=(4, 0))
    ax.text(42, 71, "Raspberry Pi 5: 4 × M2.5 holes Ø2.7, 3.5 mm in from each edge", ha="center", fontsize=10)
    ax.set_xlim(-26, 100); ax.set_ylim(-20, 76); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Mates with: Raspberry Pi 5 (top view)", fontsize=12)
    # (c) camera mount on the shelf, seen along the lens axis
    ax = fig.add_axes([0.58, 0.50, 0.20, 0.40])
    ax.add_patch(Rectangle((-14.2, 4.0), 28.4, 26.0, fc=PART_C, ec="#333"))
    ax.text(0, 31.5, "shelf underside", ha="center", fontsize=9)
    for sc, t in B.CAM_HOLES:
        ax.add_patch(Circle((sc, t), B.BOSS_D / 2, fc="#ddd6c6", ec="#333"))
        ax.add_patch(Circle((sc, t), B.CAM_PILOT / 2, fc="white", ec="#333"))
    ax.add_patch(Rectangle((-B.CAM_W / 2, 0), B.CAM_W, B.CAM_H, fc="none", ec=CAM_C, lw=1.6, ls="--"))
    dim(ax, (-10.5, 21.86), (10.5, 21.86), "21", off=(0, 6))
    dim(ax, (10.5, 21.86), (10.5, 9.36), "12.5", off=(7, 0))
    ax.annotate("4 bosses Ø4.6 × 3 mm\npilot Ø1.8 for M2 × 6", xy=(-10.5, 9.36), xytext=(-24, -9), fontsize=10,
                arrowprops=dict(arrowstyle="->"))
    ax.text(0, 1.2, "connector edge (ribbon) →", ha="center", fontsize=8, color=CAM_C)
    ax.set_xlim(-26, 26); ax.set_ylim(-14, 36); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Body, camera shelf (25° from horizontal)", fontsize=12)
    # (d) Camera Module 3 Wide
    ax = fig.add_axes([0.79, 0.50, 0.20, 0.40])
    ax.add_patch(Rectangle((-B.CAM_W / 2, 0), B.CAM_W, B.CAM_H, fc="#2a8a58", ec="#123"))
    for sc, t in B.CAM_HOLES:
        ax.add_patch(Circle((sc, t), 1.1, fc="white", ec="#123"))
    ax.add_patch(Rectangle((-5.4, B.CAM_LENS_T - 5.4), 10.8, 10.8, fc="#222", ec="#000"))
    ax.add_patch(Circle((0, B.CAM_LENS_T), 3.5, fc="#111", ec="#555"))
    ax.add_patch(Rectangle((-B.CAM_FPC[0] / 2, -0.6), B.CAM_FPC[0], 2.0, fc="#c8b48a", ec="#333"))
    dim(ax, (-10.5, 21.86), (10.5, 21.86), "21", off=(0, 6))
    dim(ax, (10.5, 21.86), (10.5, 9.36), "12.5", off=(7, 0))
    dim(ax, (-12.5, -3.5), (12.5, -3.5), "25", off=(0, -2))
    dim(ax, (-15.5, 0), (-15.5, B.CAM_H), "23.9", off=(-2, 0))
    ax.text(0, -12, "4 × M2 holes Ø2.2; lens 9.5 mm in from the connector edge", ha="center", fontsize=9)
    ax.set_xlim(-26, 26); ax.set_ylim(-14, 36); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Mates with: Camera Module 3 Wide (lens side)", fontsize=12)
    # (e) side profile with the angle and depths
    ax = fig.add_axes([0.36, 0.02, 0.62, 0.44])
    poly_patch(ax, prof)
    ax.plot([0], [0], "k+", ms=12)
    tip = conn + B.SHELF_STOP_T * t_axis - (B.SHELF_T + B.STANDOFF) * B.D
    L = 40
    ax.plot([tip[0], tip[0] + L * np.cos(np.radians(25))], [tip[1], tip[1] + L * np.sin(np.radians(25))], color="#c92a2a", lw=0.6)
    ax.plot([tip[0] - L, tip[0] + L], [tip[1], tip[1]], color="#c92a2a", lw=0.6, ls=":")
    ax.text(tip[0] + 14, tip[1] + 2.5, "25°", color="#c92a2a", fontsize=11)
    ax.text(5, 8, "barrel Ø12, bore Ø4.5", fontsize=10)
    ax.annotate(f"plate {B.PLATE_T:.0f} mm", xy=(U_PLATE + 1.5, -40), xytext=(U_PLATE - 40, -40), fontsize=10,
                arrowprops=dict(arrowstyle="->"))
    pc = B.pi_to_body(3.5, 0, 0, U_PLATE)
    ax.add_patch(Rectangle((U_PLATE + B.PLATE_T, pc[1] - 3.25), B.PAD_H, 6.5, fc="#ddd6c6", ec="#333"))
    dim(ax, (U_PLATE + B.PLATE_T, pc[1] + 6), (U_PLATE + B.PLATE_T + B.PAD_H, pc[1] + 6), "5", off=(0, 3))
    ax.text(prof.bounds[2] + 6, -60, "Side section (looking along the rail):\nthe profile is the whole part,\n"
            "extruded 66 mm. The lens points\n65° below horizontal, into the cell.", fontsize=11, va="center")
    ax.set_xlim(prof.bounds[0] - 50, prof.bounds[2] + 75); ax.set_ylim(prof.bounds[1] - 8, 14)
    ax.set_aspect("equal"); ax.axis("off")
    fig.suptitle("Body: what fastens to it, and the dimensions that have to match (mm)", fontsize=16)
    fig.savefig(HERE / "3-body-dims.png", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ 4. clip dims + rail + bolt
def fig_clip_dims():
    prof = B.clip_profile()
    fig = plt.figure(figsize=(16, 7.6), dpi=110)
    ax = fig.add_axes([0.02, 0.04, 0.42, 0.86])
    poly_patch(ax, prof)
    pc = np.array([0, B.PIV])
    ax.add_patch(Circle(pc, B.PIPE_OD / 2, fc="none", ec="#868e96", ls="--", lw=1.2))
    dim(ax, pc + (-B.BORE / 2, 0), pc + (B.BORE / 2, 0), f"Ø{B.BORE:.1f} bore", off=(0, 0))
    a = np.radians(B.OPEN_HALF)
    t1 = pc + (B.BORE / 2 * np.cos(a), B.BORE / 2 * np.sin(a))
    t2 = pc + (B.BORE / 2 * np.cos(a), -B.BORE / 2 * np.sin(a))
    dim(ax, t1, t2, f"opening {RES['dims']['clip_opening']:.1f}\n(snaps over Ø26.7)", off=(13, 0), fs=9)
    dim(ax, (0, 0), pc, f"{B.PIV:.1f}", off=(-24, 0))
    ax.annotate(f"Ø{B.M4_CLEAR} hole: M4 × 30 pivot bolt", xy=(0, 0), xytext=(12, -14), fontsize=10,
                arrowprops=dict(arrowstyle="->"))
    ax.text(8, B.PIV + 24, f"wall {B.RING_T} mm, {360 - 2 * B.OPEN_HALF:.0f}° of wrap,\n{B.CLIP_W:.0f} mm wide along the rail",
            fontsize=10)
    ax.text(14, B.PIV + 10, "→ into the cell", fontsize=10)
    ax.annotate(f"Ø{B.PIN6} hole: #6 × ½ in pan head\ninto the rail (pins the clip)", xy=(0, B.PIV + B.RO), xytext=(-36, B.PIV + 30),
                fontsize=10, arrowprops=dict(arrowstyle="->"))
    ax.set_xlim(-40, 52); ax.set_ylim(-22, 66); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Rail clip (×2), looking along the rail", fontsize=13)
    ax = fig.add_axes([0.47, 0.50, 0.25, 0.40])
    ax.add_patch(Circle((0, 0), B.PIPE_OD / 2, fc=PVC_C, ec="#555", lw=1.5))
    ax.add_patch(Circle((0, 0), B.PIPE_OD / 2 - 0.113 * B.IN, fc="white", ec="#555", lw=1.0))
    dim(ax, (-B.PIPE_OD / 2, 0), (B.PIPE_OD / 2, 0), "Ø26.7 OD", off=(0, 0))
    ax.text(0, -19, "¾ in Sch 40 PVC top rail (#38)", ha="center", fontsize=10)
    ax.set_xlim(-22, 22); ax.set_ylim(-22, 18); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Mates with: the rail", fontsize=12)
    ax = fig.add_axes([0.73, 0.50, 0.26, 0.40])
    ax.add_patch(Rectangle((0, -2), 30, 4, fc="#adb5bd", ec="#333"))
    ax.add_patch(Rectangle((-4, -3.5), 4, 7, fc="#868e96", ec="#333"))
    dim(ax, (0, 4.5), (30, 4.5), "30", off=(0, 2))
    ax.add_patch(Rectangle((34, -4), 3.2, 8, fc="#868e96", ec="#333"))
    ax.text(35.6, -8.5, "nyloc\nM4", ha="center", fontsize=9, va="top")
    ax.text(14, -11, "M4 × 30 socket head", ha="center", fontsize=10)
    ax.set_xlim(-8, 44); ax.set_ylim(-16, 12); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Mates with: M4 bolt + nyloc nut (×2)", fontsize=12)
    ax = fig.add_axes([0.47, 0.04, 0.52, 0.40])
    ax.set_xlim(-30, 110); ax.set_ylim(-14, 20); ax.set_aspect("equal"); ax.axis("off")
    x = 0
    for w, lab, c in ((4, "head", "#868e96"), (B.CLIP_W, "clip", PART_C), (B.M4_NUT_H, "nut", "#868e96"), (0.5, "", "white"),
                      (B.W, "body barrel (Ø4.5 bore, turns on the bolt)", "#e8e2d4"), (0.5, "", "white"), (B.M4_NUT_H, "nut", "#868e96"),
                      (B.CLIP_W, "clip", PART_C), (4, "head", "#868e96")):
        sc = 1.0 if w < 20 else 0.5
        ax.add_patch(Rectangle((x, -5), w * sc, 10, fc=c, ec="#333" if lab else "none"))
        if lab:
            ax.text(x + w * sc / 2, 7 if lab != "nut" else -8, lab, ha="center", fontsize=9)
        x += w * sc
    ax.plot([-2, x + 2], [0, 0], "k-.", lw=0.8)
    ax.text(x / 2, 14, "Pivot stack along the rail (barrel drawn at half length). Each bolt is clamped to its clip by\n"
            "the nut; the barrel turns on the two bolt shanks (16 mm of each inside it), so the body swings free.", ha="center", fontsize=10)
    fig.suptitle("Rail clip: what fastens to it, and the dimensions that have to match (mm)", fontsize=16)
    fig.savefig(HERE / "4-clip-dims.png", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ 5. assembly
def fig_assembly(P):
    shots = []
    for explode, cp in ((0.0, [(-170, 260, -120), (33, 0, -45), (0, 0, 1)]),
                        (0.0, [(-260, -120, 60), (33, 0, -45), (0, 0, 1)]),
                        (1.0, [(-260, 300, -60), (33, 20, -45), (0, 0, 1)])):
        pl = pv.Plotter(window_size=(950, 1000))
        pl.set_background(BG)
        add_assembly(pl, P, explode=explode)
        pl.camera_position = cp
        pl.reset_camera(); pl.camera.zoom(1.3 if explode == 0 else 1.2)
        shots.append(pl.screenshot(None, return_img=True))
        pl.close()
    fig, axs = plt.subplots(1, 3, figsize=(20, 7.6), dpi=110)
    for ax, im, t in zip(axs, shots, ("From inside the cell, below", "From the wall side", "Exploded")):
        ax.imshow(im); ax.axis("off"); ax.set_title(t, fontsize=14)
    fig.suptitle("Assembled on the rail: Pi 5 (Active Cooler up), Camera Module 3 Wide under the shelf, two clips and two M4 pivots",
                 fontsize=15)
    fig.tight_layout()
    fig.savefig(HERE / "5-assembly.png", facecolor="white")
    plt.close(fig)


# ------------------------------------------------------------------ 6. balance
def fig_balance(P):
    prof, conn, t_axis = B.body_profile(U_PLATE, B.make_body(U_PLATE)[0].bounds[0][1])
    fig, ax = plt.subplots(figsize=(10, 11), dpi=110)
    pc = np.array([0, B.PIV])
    ax.add_patch(Circle(pc, B.PIPE_OD / 2, fc=PVC_C, ec="#555", lw=1.5, zorder=1))
    poly_patch(ax, B.clip_profile(), fc="#ece6d8", ec="#999", lw=0.8, zorder=0)
    poly_patch(ax, prof, zorder=2)
    # Pi and camera outlines (side view)
    for k, m in P["pi"].items():
        hull = trimesh.convex.convex_hull(m.vertices[:, :2] if False else np.c_[m.vertices[:, :2], np.zeros(len(m.vertices))])
    def outline(m, **kw):
        pts = m.vertices[:, :2]
        from scipy.spatial import ConvexHull
        h = ConvexHull(pts)
        ax.add_patch(MPoly(pts[h.vertices], closed=True, **kw))
    for k, m in P["pi"].items():
        if k in ("usb_c_plug",):
            continue
        outline(m, fc={"pcb": PI_C}.get(k, "#c9ccd1"), ec="#333", lw=0.6, alpha=0.9, zorder=3)
    for k, m in P["cam"].items():
        outline(m, fc={"cam_pcb": CAM_C}.get(k, LENS_C), ec="#333", lw=0.6, zorder=3)
    com = RES["com_body_frame_mm"]
    ax.plot([0, 0], [B.PIV + 25, com[1] - 40], color="#1971c2", lw=1.2, ls="--", zorder=4)
    ax.add_patch(Circle((com[0], com[1]), 3.2, fc="#1971c2", ec="white", lw=1.5, zorder=5))
    ax.text(com[0] - 4, com[1], f"centre of mass\n(body + Pi 5 + cooler + camera,\n{RES['mass_g']['total_swinging']:.0f} g)\n"
            f"{RES['com_below_pivot_mm']:.0f} mm straight under the pivot", color="#1971c2", fontsize=11, ha="right", va="center")
    ax.plot([0], [0], marker="o", ms=7, color="#e8590c", zorder=6)
    ax.text(-8, 2, "pivot (M4)", color="#e8590c", fontsize=11, ha="right")
    lens = B.cam_point(conn, t_axis, 0, B.CAM_LENS_T, B.CAM_T + B.CAM_LENS_H)
    ax.add_patch(FancyArrowPatch(lens[:2], lens[:2] + 70 * B.D, arrowstyle="-|>", mutation_scale=16, color="#f08c00", lw=2, zorder=6))
    ax.plot([lens[0], lens[0] + 70], [lens[1], lens[1]], color="#f08c00", lw=0.8, ls=":")
    ax.text(lens[0] + 32, lens[1] - 20, "65°", color="#f08c00", fontsize=14)
    ax.text(lens[0] + 40, lens[1] - 55, "camera view axis\n(into the cell)", color="#f08c00", fontsize=11)
    ax.text(0, B.PIV + 20, "top rail", ha="center", fontsize=11)
    ax.text(40, B.PIV, "→ into the cell", fontsize=11)
    ax.text(-75, B.PIV, "wall ←", fontsize=11)
    s = RES["tilt_sensitivity_deg"]
    ax.text(-95, -150, f"Gravity sets the tilt: the body turns on the M4 shanks until its centre of mass is under the pivot.\n"
            f"Friction on a Ø4 bolt can hold it within ±{RES['stiction_band_deg']['on_m4_bolt_mu0.3']:.1f}° of that (±{RES['stiction_band_deg']['if_it_turned_on_the_pipe_mu0.3']:.1f}° if it turned on the pipe).\n"
            f"If the Pi's centre of mass is 1.5 mm off my estimate: {s['pi_com_low']:.1f}° to {s['pi_com_high']:.1f}°. Plastic ±25 %: {s['plastic_heavy']:.1f}° to {s['plastic_light']:.1f}°.",
            fontsize=10.5, va="top")
    ax.set_xlim(-100, 110); ax.set_ylim(-175, 60); ax.set_aspect("equal"); ax.axis("off")
    ax.set_title("Side section, looking along the rail: it hangs, and gravity sets the 65°", fontsize=14)
    fig.tight_layout()
    fig.savefig(HERE / "6-balance.png", facecolor="white")
    plt.close(fig)


def main():
    P = parts()
    fig_location(P)
    fig_parts(P)
    fig_body_dims(P)
    fig_clip_dims()
    fig_assembly(P)
    fig_balance(P)


if __name__ == "__main__":
    main()
