"""Render a remove_parts.py trace as a video: the front camera's view and a close-up of the bed.

    MUJOCO_GL=egl python render_sim.py trace.json out.mp4 --gif out.gif --twin <PR 77 twin dir>

The arm is PR #77's digital twin (its meshes and joint chain, which match Up_and_Down.fk to
0.1 mm), with the gripper turned to the fingers' direction PR #83 measured on the real arm and
the lab's 28 mm sleeves added. The printer is drawn as the keep-out boxes the plan is checked
against (pr_settings.KEEP_OUT_BOXES, deliberately oversized), the plate and the parts where the
front camera measured them, and the front view uses that camera's calibration. Needs numpy,
mujoco, imageio (with imageio-ffmpeg) and Pillow.
"""
import argparse
import json
import math
import os
import struct
import sys
import xml.etree.ElementTree as ET

import imageio.v2 as imageio
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import pr_kin as K  # noqa: E402
import pr_settings as S  # noqa: E402
import remove_parts as RP  # noqa: E402
import Up_and_Down as UD  # noqa: E402

BED_CAM_MM = (560.0, -200.0, 250.0)  # the close-up: past the plate's far (X = 0) edge, looking back
FRONT_CROP = (0.06, 0.15)  # top left of the front view's crop, as a fraction of the frame
GRIP_TURN_DEG = 115.7   # from the twin's finger axis (link6 y) to the measured one (pr_kin.FINGER_AXIS)


def quat_z(deg):
    a = math.radians(deg) / 2
    return np.array([math.cos(a), 0.0, 0.0, math.sin(a)])


def mat_to_quat(R):
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.asarray(R, float).reshape(9))
    return q


def write_stl(path, verts, tris, scale=0.001):
    v = np.asarray(verts, float) * scale
    with open(path, "wb") as f:
        f.write(b"\0" * 80 + struct.pack("<I", len(tris)))
        for a, b, c in tris:
            n = np.cross(v[b] - v[a], v[c] - v[a])
            n = n / (np.linalg.norm(n) or 1.0)
            f.write(struct.pack("<12fH", *n, *v[a], *v[b], *v[c], 0))


def fmt(v):
    return " ".join(f"{x:.6g}" for x in v)


def look_at(pos, target):
    f = np.asarray(target, float) - np.asarray(pos, float)
    f /= np.linalg.norm(f)
    x = np.cross(f, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(x, f)
    return np.concatenate([x, y])


def build_scene(twin, workdir, parts_mesh):
    root = ET.parse(os.path.join(twin, "output", "_build", "scene.xml")).getroot()
    meshes = [m for m in root.find("asset").findall("mesh") if "assets/piper/" in m.get("file", "")]
    for m in meshes:  # the twin's build points at absolute paths on its own machine
        m.set("file", os.path.join(twin, "assets", "piper", os.path.basename(m.get("file"))))
    base = root.find(".//body[@name='piper_base']")
    base.set("pos", "0 0 0")
    base.set("quat", "1 0 0 0")
    link6 = base.find(".//body[@name='link6']")
    turn = ET.Element("body", name="grip_turn", quat=fmt(quat_z(GRIP_TURN_DEG)))
    for child in list(link6):
        if child.tag in ("geom", "body"):
            link6.remove(child)
            turn.append(child)
    link6.append(turn)
    # the lab's sleeves: 28 mm across, 8 thick, from 82 to 162 mm below the flange, their inner
    # faces where the twin's thin sleeves have theirs (3.5 mm in from each finger's slide)
    for name, y in (("finger1", -0.0005), ("finger2", 0.0005)):
        f = turn.find(f".//body[@name='{name}']")
        ET.SubElement(f, "geom", type="box", size="0.014 0.004 0.040", pos=f"0 {y} 0.122",
                      rgba="0.95 0.6 0.2 1", contype="0", conaffinity="0", group="1")
    names = {m.get("name") for m in meshes}
    for parent in list(base.iter()):  # drop what isn't the arm (the twin's AprilTags and so on)
        for g in list(parent):
            if g.tag == "geom" and ((g.get("mesh") and g.get("mesh") not in names) or g.get("material")):
                parent.remove(g)
            elif g.tag in ("site", "camera", "light"):
                parent.remove(g)
    for g in base.iter("geom"):
        g.set("contype", "0")
        g.set("conaffinity", "0")

    x0, y0, z0, yaw = S.PLATE_POSE
    asset = ET.Element("asset")
    ET.SubElement(asset, "texture", name="sky", type="skybox", builtin="gradient",
                  rgb1="0.92 0.92 0.9", rgb2="0.7 0.7 0.68", width="256", height="256")
    for m in meshes:
        asset.append(m)
    world = ET.Element("worldbody")
    ET.SubElement(world, "light", pos="0.3 -0.2 1.6", dir="0 0 -1", diffuse="0.5 0.5 0.5",
                  directional="true", castshadow="true")
    ET.SubElement(world, "light", pos="0.9 0.6 0.9", dir="-0.6 -0.5 -0.6", diffuse="0.22 0.22 0.22",
                  directional="true", castshadow="false")
    ET.SubElement(world, "geom", type="box", size="0.75 0.75 0.01", pos="0.35 -0.25 -0.01",
                  rgba="0.78 0.74 0.66 1", contype="0", conaffinity="0")
    colours = {"base": "0.25 0.25 0.27 1", "Z column": "0.82 0.82 0.84 1", "screen": "0.08 0.08 0.1 1",
               "toolhead": "0.92 0.92 0.92 1", "gantry": "0.7 0.72 0.75 1",
               "AMS lite": "0.85 0.85 0.87 0.8"}
    for name, box in S.KEEP_OUT_BOXES.items():
        if name == "PTFE tubes":  # (a box around where the tubes loop; drawn, it hides the view)
            continue
        lo, hi = np.array(box[:3]) / 1000, np.array(box[3:]) / 1000
        ET.SubElement(world, "geom", name=f"keepout {name}", type="box", size=fmt((hi - lo) / 2),
                      pos=fmt((hi + lo) / 2), rgba=colours.get(name, "0.6 0.6 0.6 1"),
                      contype="0", conaffinity="0")
    # the plate (textured PEI, dark) and the bed under it
    c = S.plate_to_arm(92.0, 92.0, -1.0)
    q = quat_z(yaw)
    ET.SubElement(world, "geom", name="plate", type="box", size="0.092 0.092 0.001",
                  pos=fmt(np.array(c) / 1000), quat=fmt(q), rgba="0.18 0.17 0.16 1", contype="0", conaffinity="0")
    c = S.plate_to_arm(92.0, 92.0, -12.0)
    ET.SubElement(world, "geom", name="bed", type="box", size="0.098 0.098 0.01",
                  pos=fmt(np.array(c) / 1000), quat=fmt(q), rgba="0.45 0.45 0.47 1", contype="0", conaffinity="0")
    origin = np.array(S.plate_to_arm(0.0, 0.0, 0.0)) / 1000
    colour = {"body": "0.35 0.62 0.88 1", "clip1": "0.35 0.62 0.88 1", "clip2": "0.35 0.62 0.88 1"}
    for name, mesh in parts_mesh.items():
        path = os.path.join(workdir, f"part_{name}.stl")
        write_stl(path, mesh["v"], mesh["t"])
        ET.SubElement(asset, "mesh", name=f"part_{name}", file=path)
        b = ET.SubElement(world, "body", name=f"part_{name}", pos=fmt(origin), quat=fmt(q),
                          **({"mocap": "true"} if name == "body" else {}))
        ET.SubElement(b, "geom", type="mesh", mesh=f"part_{name}", rgba=colour.get(name, "0.5 0.5 0.9 1"),
                      contype="0", conaffinity="0")
    world.append(base)
    # cameras: the front camera from its calibration, and a close-up of the bed
    cal = json.load(open(os.path.join(HERE, "front_camera_calibration.json")))
    T = np.array(cal["cam_in_arm"], float)
    fovy = math.degrees(2 * math.atan(cal["image_size"][1] / 2 / cal["K"][1][1]))
    ET.SubElement(world, "camera", name="front", pos=fmt(T[:3, 3] / 1000),
                  xyaxes=fmt(np.concatenate([T[:3, 0], -T[:3, 1]])), fovy=f"{fovy:.3f}")
    target = np.array(S.plate_to_arm(80.0, 85.0, 25.0)) / 1000
    pos = np.array(BED_CAM_MM) / 1000
    ET.SubElement(world, "camera", name="bed", pos=fmt(pos), xyaxes=fmt(look_at(pos, target)), fovy="52")
    mj = ET.Element("mujoco", model="print removal")
    ET.SubElement(mj, "compiler", angle="radian", autolimits="true")
    vis = ET.SubElement(mj, "visual")
    ET.SubElement(vis, "global", offwidth="1920", offheight="1080")
    ET.SubElement(vis, "quality", shadowsize="8192", offsamples="8")
    ET.SubElement(vis, "map", znear="0.02", zfar="6", shadowclip="1.2", shadowscale="0.6")
    ET.SubElement(vis, "headlight", ambient="0.3 0.3 0.3", diffuse="0.15 0.15 0.15", specular="0 0 0")
    mj.append(asset)
    mj.append(world)
    path = os.path.join(workdir, "scene.xml")
    ET.ElementTree(mj).write(path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("trace")
    ap.add_argument("out")
    ap.add_argument("--gif", default=None)
    ap.add_argument("--twin", required=True, help="PR 77's 'PiPER Sandbox Scripts/Digital Twin' folder")
    ap.add_argument("--work", default="/tmp/render_sim")
    ap.add_argument("--speed", type=float, default=2.0, help="video time = trace time / this")
    ap.add_argument("--fps", type=int, default=25)
    ap.add_argument("--size", default="960x540", help="each view")
    ap.add_argument("--gif-speed", type=float, default=10.0)
    ap.add_argument("--gif-fps", type=int, default=6)
    ap.add_argument("--gif-width", type=int, default=400, help="each view")
    ap.add_argument("--caption", default="")
    ap.add_argument("--still", default=None, help="write one frame at this trace time (s) and stop")
    args = ap.parse_args()
    os.makedirs(args.work, exist_ok=True)
    tr = json.load(open(args.trace))
    cols = tr["columns"]
    rows = tr["trace"]
    t = np.array([r[0] for r in rows])
    qs = np.array([r[2:8] for r in rows], float)
    grip = np.array([r[cols.index("gripper_mm")] for r in rows], float)
    steps = [r[1] for r in rows]
    events = {label: when for when, label in tr["events"]}
    mesh = RP.load_parts()
    model = mujoco.MjModel.from_xml_path(build_scene(args.twin, args.work, mesh))
    data = mujoco.MjData(model)
    jadr = [model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, f"joint{i}")] for i in range(1, 7)]
    fadr = [model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)]
            for n in ("finger1_slide", "finger2_slide")]
    housing = model.body_mocapid[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "part_body")]
    w, h = (int(v) for v in args.size.split("x"))
    renderer = mujoco.Renderer(model, height=h, width=w)
    # the front view is rendered twice as large and cropped to the printer and the arm (the
    # same viewpoint, zoomed in 2x): the whole frame is mostly tent and table
    front = mujoco.Renderer(model, height=2 * h, width=2 * w)
    cx, cy = round(FRONT_CROP[0] * 2 * w), round(FRONT_CROP[1] * 2 * h)
    origin = np.array(S.plate_to_arm(0.0, 0.0, 0.0)) / 1000
    H0 = np.eye(4)
    H0[:3, :3] = np.array([[math.cos(math.radians(S.PLATE_POSE[3])), -math.sin(math.radians(S.PLATE_POSE[3])), 0],
                           [math.sin(math.radians(S.PLATE_POSE[3])), math.cos(math.radians(S.PLATE_POSE[3])), 0],
                           [0, 0, 1]])
    H0[:3, 3] = origin

    def flange(q):
        R, p = UD.fk(list(q))
        F = np.eye(4)
        F[:3, :3] = np.array(R)
        F[:3, 3] = np.array(p) / 1000
        return F

    tg, tr_ = events.get("gripped housing"), events.get("let go of housing")
    rel = None
    if tg is not None:
        rel = np.linalg.inv(flange([np.interp(tg, t, qs[:, j]) for j in range(6)])) @ H0
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", max(14, h // 30))
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", max(12, h // 40))
    except OSError:
        font = small = ImageFont.load_default()

    def frame_at(tt):
        q = [np.interp(tt, t, qs[:, j]) for j in range(6)]
        g = np.interp(tt, t, grip)
        k = min(np.searchsorted(t, tt), len(t) - 1)
        for a, v in zip(jadr, q):
            data.qpos[a] = math.radians(v)
        s = (max(g - S.GRIPPER_CLOSED_READING_MM, 0.0) / 2 + 3.5) / 1000
        for a in fadr:
            data.qpos[a] = min(max(s, 0.0035), 0.035)
        Hn = H0
        if rel is not None and tt >= tg:
            if tr_ is None or tt < tr_:
                Hn = flange(q) @ rel
            else:
                Hn = flange([np.interp(tr_, t, qs[:, j]) for j in range(6)]) @ rel
                Hn = Hn.copy()
                Hn[2, 3] -= S.SET_DOWN_GAP_MM / 1000  # let go just above the table
        data.mocap_pos[housing] = Hn[:3, 3]
        data.mocap_quat[housing] = mat_to_quat(Hn[:3, :3])
        mujoco.mj_kinematics(model, data)
        mujoco.mj_camlight(model, data)  # (cameras are placed here, not in mj_kinematics)
        views = []
        front.update_scene(data, camera="front")
        views.append(Image.fromarray(front.render()).crop((cx, cy, cx + w, cy + h)))
        renderer.update_scene(data, camera="bed")
        views.append(Image.fromarray(renderer.render()))
        img = Image.new("RGB", (2 * w, h))
        img.paste(views[0], (0, 0))
        img.paste(views[1], (w, 0))
        d = ImageDraw.Draw(img)
        label = steps[k]
        mm, ss = divmod(int(tt - t[0]), 60)
        d.rectangle([0, 0, 2 * w, int(font.size * 1.6)], fill=(0, 0, 0))
        d.text((10, 3), f"{label}", font=font, fill=(255, 255, 255))
        d.text((2 * w - 10, 3), f"sim time {mm}:{ss:02d}   gripper gap {max(g - S.GRIPPER_CLOSED_READING_MM, 0):.0f} mm",
               font=font, fill=(255, 255, 255), anchor="ra")
        d.text((10, h - 10), "front camera's view (calibrated, cropped 2x)", font=small, fill=(255, 255, 255), anchor="ld",
               stroke_width=2, stroke_fill=(0, 0, 0))
        d.text((w + 10, h - 10), "close-up of the bed", font=small, fill=(255, 255, 255), anchor="ld",
               stroke_width=2, stroke_fill=(0, 0, 0))
        if args.caption:
            d.text((2 * w - 10, h - 10), args.caption, font=small, fill=(255, 255, 255), anchor="rd",
                   stroke_width=2, stroke_fill=(0, 0, 0))
        return img

    if args.still is not None:
        frame_at(float(args.still)).save(args.out)
        return
    times = np.arange(t[0], t[-1], args.speed / args.fps)
    writer = imageio.get_writer(args.out, fps=args.fps, codec="libx264", quality=7, macro_block_size=8,
                                ffmpeg_params=["-pix_fmt", "yuv420p"])
    gif_frames = []
    gif_every = max(1, round(args.gif_speed / args.speed * args.fps / args.gif_fps))
    for i, tt in enumerate(times):
        img = frame_at(tt)
        writer.append_data(np.asarray(img))
        if args.gif and i % gif_every == 0:
            gw = args.gif_width
            gif_frames.append(img.resize((2 * gw, round(h * gw / w)), Image.LANCZOS)
                              .convert("P", palette=Image.ADAPTIVE, colors=96))
        if i % 250 == 0:
            print(f"{i}/{len(times)} frames", flush=True)
    writer.close()
    if args.gif:
        gif_frames[0].save(args.gif, save_all=True, append_images=gif_frames[1:], loop=0,
                           duration=round(1000 / args.gif_fps), optimize=True)
    print(f"wrote {args.out}" + (f" and {args.gif} ({len(gif_frames)} frames)" if args.gif else ""))


if __name__ == "__main__":
    main()
