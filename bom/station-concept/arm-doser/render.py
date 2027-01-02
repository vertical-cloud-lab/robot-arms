"""Small off-screen renderer for trimesh meshes, through MuJoCo (EGL), with a fixed light rig."""
from __future__ import annotations

import os
import pathlib
import tempfile

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco  # noqa: E402
import trimesh  # noqa: E402
from PIL import Image  # noqa: E402


def hex_rgba(h: str, a: float = 1.0) -> str:
    h = h.lstrip("#")
    return " ".join(f"{int(h[i:i + 2], 16) / 255:.3f}" for i in (0, 2, 4)) + f" {a}"


def render(parts: list[tuple[trimesh.Trimesh, str]], az: float, el: float, size=(1200, 900), dist: float | None = None,
           center=None, ortho: bool = True, bg="ffffff", fovy: float = 30.0) -> Image.Image:
    """parts: (mesh in mm, '#rrggbb' or '#rrggbbaa'). az/el in degrees, as MuJoCo's free camera."""
    tmp = pathlib.Path(tempfile.mkdtemp())
    assets, geoms = [], []
    allv = []
    for k, (m, col) in enumerate(parts):
        if len(m.faces) == 0:
            continue
        mm = m.copy()
        if len(mm.faces) > 150_000:
            import fast_simplification
            v, f = fast_simplification.simplify(mm.vertices, mm.faces, target_reduction=1 - 140_000 / len(mm.faces))
            mm = trimesh.Trimesh(v, f)
        mm.apply_scale(0.001)
        f = tmp / f"m{k}.stl"
        mm.export(f)
        a = 1.0
        if len(col.lstrip("#")) == 8:
            a = int(col.lstrip("#")[6:8], 16) / 255
            col = col[:7]
        assets.append(f'<mesh name="m{k}" file="{f}"/>')
        geoms.append(f'<geom type="mesh" mesh="m{k}" rgba="{hex_rgba(col, a)}" contype="0" conaffinity="0"/>')
        allv.append(mm.bounds)
    b = np.array(allv)
    lo, hi = b[:, 0].min(0), b[:, 1].max(0)
    c = (lo + hi) / 2 if center is None else np.asarray(center) * 0.001
    ext = float(np.linalg.norm(hi - lo))
    xml = f"""<mujoco><compiler meshdir="{tmp}"/>
<visual><global offwidth="{size[0]}" offheight="{size[1]}" fovy="{fovy}"/><quality shadowsize="4096"/>
<headlight ambient="0.42 0.42 0.42" diffuse="0.45 0.45 0.45" specular="0.05 0.05 0.05"/>
<rgba haze="1 1 1 1"/></visual>
<asset><texture type="skybox" builtin="flat" rgb1="1 1 1" rgb2="1 1 1" width="32" height="32"/>{''.join(assets)}</asset>
<worldbody>
<light directional="true" pos="0 0 3" dir="-0.3 0.4 -1" diffuse="0.35 0.35 0.35" castshadow="false"/>
{''.join(geoms)}
</worldbody></mujoco>"""
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    r = mujoco.Renderer(model, size[1], size[0])
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = c
    cam.distance = dist * 0.001 if dist else ext * 1.6
    cam.azimuth, cam.elevation = az, el
    r.update_scene(data, cam)
    if ortho:
        model.vis.global_.orthographic = 1
        r.update_scene(data, cam)
    img = r.render()
    r.close()
    im = Image.fromarray(img)
    if bg != "ffffff":
        pass
    return im
