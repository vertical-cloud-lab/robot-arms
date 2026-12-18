#!/usr/bin/env python3
"""Rebuild the project page's videos and images from their pinned sources.

Every clip and figure on docs/index.html comes from one of three places:
  * a file in a public vertical-cloud-lab repo, fetched at a pinned commit (GitHub API),
  * a public video on YouTube (the lab channel, or the MRS Fall 2026 talk), or
  * this script and make_twin_replay.py, from data in this repo at a pinned commit.
SOURCES.md says where each output came from and what was done to it. This script does the
same thing as code, so the page can be rebuilt from the list below.

    python make_media.py fetch [--proxy socks5://127.0.0.1:1080]   # sources into /tmp/robot-arms-page-src
    python make_media.py build                                    # videos/ and images/ next to this file
    python make_media.py teaser
    python make_media.py thumbs                                   # only the YouTube thumbnails (no proxy needed)
    python make_media.py all   [--proxy ...]

YouTube refuses datacenter IPs, so from CI pass --proxy with an SSH SOCKS tunnel through a lab Pi
(`ssh -D 1080 -N <pi>`), rate-capped. Needs gh, git, yt-dlp, ffmpeg, Pillow and matplotlib, plus
mujoco and opencv-python for the twin replay (MUJOCO_GL=egl on a headless machine).
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = Path("/tmp/robot-arms-page-src")
VID = HERE / "videos"
IMG = HERE / "images"
REPO = "https://github.com/vertical-cloud-lab/robot-arms"

# Files in public lab repos, pinned: (key, repo, commit, path)
GH = [
    # The real arm beside its twin, with simulated wrist views (robot-arms #10, made for the MRS talk)
    ("wrist_run3", "robot-arms", "c0c0a16", "docs/media/mrs-2026/piper_wrist_cameras_run3.mp4"),
    ("mount_steps", "robot-arms", "c0c0a16", "piper-camera-mount/renders/assembly_steps.gif"),
    ("cell_photo", "robot-arms", "c0c0a16", "docs/media/mrs-2026/enclosure_cameras.jpg"),
    # The auger swap (#42, #44, #77)
    ("auger_swap_cf", "robot-arms", "2678913", "end-effectors/auger-swap/renders/alt_a_cf.gif"),
    ("swap_twin_frames", "robot-arms", "2600668", "PiPER Sandbox Scripts/Digital Twin/docs/swap_augers_frames.jpg"),
    ("swap_s1", "robot-arms", "2678913", "end-effectors/auger-swap/renders/s1.gif"),
    ("swap_s2", "robot-arms", "2678913", "end-effectors/auger-swap/renders/s2.gif"),
    ("swap_alt_a", "robot-arms", "2678913", "end-effectors/auger-swap/renders/alt_a.gif"),
    ("swap_alt_b", "robot-arms", "2678913", "end-effectors/auger-swap/renders/alt_b.gif"),
    # AprilTags (#77, #83)
    ("tags_printer", "robot-arms", "2600668", "PiPER Sandbox Scripts/AprilTags/printer_apriltags.jpg"),
    ("wf1_layout", "robot-arms", "f80fd0b", "PiPER Sandbox Scripts/Powder-Doser Workflow 1/layout.png"),
    ("wf1_tags_seen", "robot-arms", "f80fd0b", "PiPER Sandbox Scripts/Powder-Doser Workflow 1/test1-20261201/tags_seen.jpg"),
    # The auger box for Workflow 1 printing on the H2D, frames from the printer's camera (#83)
    ("box_print", "robot-arms", "f80fd0b", "PiPER Sandbox Scripts/Powder-Doser Workflow 1/box/print-20261130/frames/montage.jpg"),
    # Tape-pick test 1: where the joint angles say the roll is, against where the camera saw it (#20)
    ("test1_figure", "robot-arms", "e258e11", "docs/issue-19/test1-2026-10-16-shelf-to-start/test1_figure.png"),
    # Tape-pick test 2, run 4: the 100 Hz joint log, the camera's detections, and the fitted camera (#20)
    ("run4_trace", "robot-arms", "e258e11", "docs/issue-19/test2-2026-10-16-seek/run4_trace.csv"),
    ("run4_vision", "robot-arms", "e258e11", "docs/issue-19/test2-2026-10-16-seek/run4_vision.csv"),
    ("camera_refit", "robot-arms", "e258e11", "docs/issue-19/test1-2026-10-16-shelf-to-start/camera_refit.json"),
    # How the SO-101 leader's five joints map onto the PiPER's six (#47)
    ("joint_map", "robot-arms", "99cda88", "SO-101 leader/analysis/joint_map.png"),
    # The fourth parking run of #54, 50 Hz joint angles and currents
    ("park_run4", "robot-arms", "56eef28", "PiPER Sandbox Scripts/runs/2026-10-30_issue54_run3/run4_trace.csv"),
    # The twin clearing seven prints off the A1 mini's plate, and where it can grasp there (#77)
    ("twin_prints", "robot-arms", "2600668", "PiPER Sandbox Scripts/Digital Twin/docs/clear_bed_frames.jpg"),
    ("reach_map", "robot-arms", "2600668", "PiPER Sandbox Scripts/Digital Twin/docs/reach_map.png"),
    # The prototyping cell as a concept, with MuJoCo physics (#94, #95)
    ("station_concept", "robot-arms", "59f17f6", "bom/station-concept/station_concept.gif"),
]

# Images attached to public issue comments: key -> URL
URLS = {
    # robot-arms #54 (30 Oct 2026): the printed wrist-camera mount on the PiPER's gripper
    "mount_photo1": "https://github.com/user-attachments/assets/a309f8c8-d12f-4dd6-93f4-4aff0d2936f7",
    "mount_photo2": "https://github.com/user-attachments/assets/a1048a4d-bd7c-40b3-8aed-3c7e022eb68f",
    # Building the PiPER cell: robot-arms #2 (1 and 7 Oct) and #38 (22 Oct)
    "build_1001": "https://github.com/user-attachments/assets/ad3559a1-3f4f-4b6a-89a3-3cf8b85465f6",
    "build_1007": "https://github.com/user-attachments/assets/378476cd-fea9-4703-8adc-b68a9e2c99ba",
    "build_1022a": "https://github.com/user-attachments/assets/4fe6e404-f497-485a-8710-42a965d30652",
    "build_1022b": "https://github.com/user-attachments/assets/1013d981-4ba4-4010-84b8-bb7a93ce35c9",
}

# Files fetched by blob SHA, because their file names name a lab device: key -> (repo, blob sha).
#   build_1030: the cell camera's still of 30 Oct 2026 (robot-arms e1e21dd, docs/issue-24/camera-check-2026-10-30/)
#   tags_cubes: tag cubes in the twin's cell, rendered from the front camera's pose (robot-arms 2600668,
#               PiPER Sandbox Scripts/AprilTags/Tag Cubes/docs/)
BLOBS = {
    "build_1030": ("robot-arms", "29a5c47586b2242a46a2937f50dba3ff3df1700f"),
    "tags_cubes": ("robot-arms", "a4f909c5f606ac68a9c969c28c1a812a3830379a"),
}

# The MuJoCo twin from robot-arms #77, checked out sparsely at its pinned commit
TWIN = ("2600668", "PiPER Sandbox Scripts/Digital Twin")

# Public YouTube videos (video track only, H.264): key -> video id
FMT = "bv*[height<=720][vcodec^=avc1]"
YT = {
    "tape_pick": "M5MEyZLKfgI",     # PiPER camera-guided tape pick, test 2 run 4, 2026-10-16 (lab channel)
    "teleop_first": "E3Q9NqakqIE",  # Teleoperation between SO-101 Leader and PiPER, 2026-11-13 (lab channel)
    "print_removal": "iP7FLfve1CI",  # Teleoperated Print Removal - First Attempt, posted 2026-11-14 (lab channel), 1080x1920
    "talk": "eUNQRj4TdqA",          # Fall MRS 2026 talk (posters for the click-to-play embeds only)
}

# The print-removal clip is a vertical composite, so it is fetched at full height.
YT_FMT = {"print_removal": "bv*[height<=1920][vcodec^=avc1]"}

# Poster stills for the talk embeds: output name -> seconds into the talk. The talk section's own
# poster, talk_title.jpg, is the video's YouTube thumbnail (see THUMBS).
TALK_POSTERS = {"talk_vertical_lab": 1815}

# YouTube's own thumbnails, for the video gallery at the foot of the page (images/yt/<id>.jpg, 640x360)
# and the talk section's poster (images/talk_title.jpg, 1280x720). i.ytimg.com serves datacenter IPs,
# so these need no proxy. In the gallery's order.
THUMBS = [
    "SLOu14lP1x4",  # auger pick-and-place, autonomous runs and teleoperation (lab channel)
    "M5MEyZLKfgI",  # camera-guided tape pick (lab channel)
    "iP7FLfve1CI",  # teleoperated print removal, first attempt (lab channel)
    "QHEysggd8S4",  # teleoperation and print removal, the longer session (lab channel)
    "E3Q9NqakqIE",  # teleoperation, first test (lab channel)
    "A3GhipWPi3Q",  # PiPER, can I have a Coke? (lab channel)
    "sYAtdW0rxBI",  # the PiPER in simulation, driven by AMP1 (lab channel)
    "9xfo0sK6lpc",  # human redesign of an AI-made tap collar (lab channel)
    "iHHqM0oNW2M",  # auger bracket redimension (lab channel)
    "eUNQRj4TdqA",  # the Fall MRS 2026 talk (Sterling Baird's channel)
]


def sh(*args, **kw):
    print("+", " ".join(str(a) for a in args)[:220], flush=True)
    subprocess.run([str(a) for a in args], check=True, **kw)


def src(key):
    hits = sorted(SRC.glob(key + ".*"))
    if not hits:
        sys.exit(f"missing source {key}; run `fetch` first")
    return hits[0]


def fetch(proxy):
    SRC.mkdir(parents=True, exist_ok=True)
    for key, repo, sha, path in GH:
        out = SRC / (key + Path(path).suffix)
        if out.exists() and out.stat().st_size:
            continue
        url = f"repos/vertical-cloud-lab/{repo}/contents/{urllib.parse.quote(path)}?ref={sha}"
        with open(out, "wb") as f:
            sh("gh", "api", url, "-H", "Accept: application/vnd.github.raw", stdout=f)
    for key, url in URLS.items():
        out = SRC / (key + ".png")
        if not out.exists():
            sh("curl", "-sSfL", "-o", out, url)
    for key, (repo, sha) in BLOBS.items():
        out = SRC / (key + ".jpg")
        if not out.exists():
            with open(out, "wb") as f:
                sh("gh", "api", f"repos/vertical-cloud-lab/{repo}/git/blobs/{sha}", "-H", "Accept: application/vnd.github.raw",
                   stdout=f)
    twin = SRC / "twin-repo"
    if not twin.exists():
        sh("git", "clone", "--quiet", "--filter=blob:none", "--no-checkout", REPO, twin)
        sh("git", "-C", twin, "sparse-checkout", "set", "--no-cone", f"/{TWIN[1]}/")
        sh("git", "-C", twin, "checkout", "--quiet", TWIN[0])
    for key, vid in YT.items():
        if list(SRC.glob(key + ".*")):
            continue
        args = ["yt-dlp", "--no-warnings", "--no-progress", "--js-runtimes", "node", "--remote-components", "ejs:github",
                "-f", YT_FMT.get(key, FMT), "-o", str(SRC / (key + ".%(ext)s")), f"https://www.youtube.com/watch?v={vid}"]
        if proxy:
            args[1:1] = ["--proxy", proxy, "--limit-rate", "1.5M"]
        sh(*args)
    fetch_thumbs()


def fetch_thumbs():
    """The largest thumbnail YouTube made for each video: maxresdefault (1280x720) if the video has one,
    else sddefault (640x480, the 16:9 picture letterboxed)."""
    SRC.mkdir(parents=True, exist_ok=True)
    for vid in THUMBS:
        out = SRC / f"thumb_{vid}.jpg"
        if out.exists() and out.stat().st_size:
            continue
        for name in ("maxresdefault", "sddefault"):
            url = f"https://i.ytimg.com/vi/{vid}/{name}.jpg"
            print("+ curl", url, flush=True)
            if subprocess.run(["curl", "-sSfL", "-o", str(out), url]).returncode == 0:
                break
        else:
            sys.exit(f"no thumbnail for {vid}")


def thumbs():
    """YouTube's thumbnails cut to 16:9: 640x360 for the gallery, and the talk's at 1280x720 as its poster."""
    from PIL import Image
    (IMG / "yt").mkdir(parents=True, exist_ok=True)
    for vid in THUMBS:
        im = Image.open(src(f"thumb_{vid}")).convert("RGB")
        w, h = im.size
        if w * 9 != h * 16:  # sddefault: keep the 16:9 picture between the letterbox bars
            ch = w * 9 // 16
            im = im.crop((0, (h - ch) // 2, w, (h - ch) // 2 + ch))
        if vid == YT["talk"]:
            im.resize((1280, 720), Image.LANCZOS).save(IMG / "talk_title.jpg", quality=85, optimize=True,
                                                       progressive=True)
            print("  -> talk_title.jpg")
        im.resize((640, 360), Image.LANCZOS).save(IMG / "yt" / f"{vid}.jpg", quality=80, optimize=True,
                                                 progressive=True)
        print("  ->", f"yt/{vid}.jpg")


def x264(inp, out, vf, extra_in=(), crf=26, fps=30, preset="slow"):
    """Silent, web-friendly H.264 (yuv420p, faststart)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    sh("ffmpeg", "-v", "error", "-y", *extra_in, "-i", inp, "-an", "-vf", f"{vf},fps={fps},format=yuv420p",
       "-c:v", "libx264", "-preset", preset, "-crf", crf, "-movflags", "+faststart", out)


def poster(video, out, t):
    sh("ffmpeg", "-v", "error", "-y", "-ss", t, "-i", video, "-frames:v", "1", "-q:v", "3", out)


def jpg(inp, out, width=1600, quality=85):
    from PIL import Image
    im = Image.open(inp).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, quality=quality, optimize=True, progressive=True)
    print("  ->", out.name, im.size)


def box_print():
    """The H2D montage from #83, with the white band above its frames cropped off."""
    from PIL import Image
    im = Image.open(src("box_print")).convert("RGB")
    box = im.convert("L").point(lambda v: 255 if v < 245 else 0).getbbox()
    tmp = SRC / "box_print_cropped.png"
    im.crop(box).save(tmp)
    jpg(tmp, IMG / "box_print.jpg", width=1200, quality=80)


def build():
    # Real arm beside its MuJoCo twin replaying the run's 50 Hz joint log, plus the simulated wrist views.
    x264(src("wrist_run3"), VID / "twin_vs_real.mp4", "scale=1280:-2:flags=lanczos", crf=25)
    poster(VID / "twin_vs_real.mp4", IMG / "twin_vs_real.jpg", 10)
    # Camera-guided tape pick: real time is 92 s at 14 fps; shown 3x.
    x264(src("tape_pick"), VID / "tape_pick.mp4", "setpts=PTS/3,scale=-2:720:flags=lanczos", crf=26)
    poster(VID / "tape_pick.mp4", IMG / "tape_pick.jpg", 11)
    # Teleoperation, first session (13 Nov 2026): 60-100 s, cropped to the leader, the laptop and the cell.
    x264(src("teleop_first"), VID / "teleop.mp4", "crop=1040:600:240:120,setpts=PTS/1.5,scale=-2:600:flags=lanczos",
         extra_in=("-ss", "60", "-t", "40"), crf=26)
    poster(VID / "teleop.mp4", IMG / "teleop.jpg", 8)
    print_removal()
    # Auger swap with the finger fixture (render, custom fingers, tilt-lock slider), 7.14 fps GIF.
    x264(src("auger_swap_cf"), VID / "auger_swap.mp4", "scale=960:-2:flags=lanczos", crf=24, fps=15)
    poster(VID / "auger_swap.mp4", IMG / "auger_swap.jpg", 19)
    # The prototyping cell (simulation, 10 fps GIF, 71.5 s).
    x264(src("station_concept"), VID / "prototyping_cell.mp4", "scale=768:-2:flags=lanczos", crf=25, fps=10)
    poster(VID / "prototyping_cell.mp4", IMG / "prototyping_cell.jpg", 36)
    # Generative prototyping of the wrist-camera mount: the assembly steps (render).
    x264(src("mount_steps"), VID / "camera_mount_assembly.mp4", "scale=760:-2:flags=lanczos", crf=24, fps=15)
    poster(VID / "camera_mount_assembly.mp4", IMG / "camera_mount_assembly.jpg", 40)
    # Stills
    jpg(src("swap_twin_frames"), IMG / "auger_swap_twin.jpg", width=1920)
    jpg(src("cell_photo"), IMG / "robot_cell.jpg", width=1600)
    jpg(src("test1_figure"), IMG / "arm_accuracy.jpg", width=1375, quality=88)
    jpg(src("joint_map"), IMG / "joint_map.jpg", width=1600, quality=90)
    jpg(src("twin_prints"), IMG / "twin_prints.jpg", width=1280, quality=85)
    box_print()
    shutil.copyfile(src("reach_map"), IMG / "reach_map.png")  # a flat-colour chart: smaller as the original PNG
    mount_photos()
    swap_strategies()
    cell_build()
    for name, t in TALK_POSTERS.items():
        poster(src("talk"), IMG / f"{name}.jpg", t)
    thumbs()
    apriltag_figure()
    park_figure(src("park_run4"), IMG / "park_trace.png")
    sessions_figure(HERE / "sessions_weekly.csv", IMG / "sessions.png")
    twin_replay()


# Teaser: real clips, 1280x720, joined with a short crossfade. (key, start s, source s, speed, layout, label)
# Both clips are built first (build()) and carry their own panel titles, so neither gets an extra label.
TEASER = [
    ("print_removal", 10.5, 7, 1, "full", ""),
    ("twin_replay", 6.5, 13.5, 1, "full", ""),
]
XFADE = 0.5


def label_png(text, out):
    """A caption box for the lower left of the teaser, as a transparent PNG."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
    im = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    if not text:  # a clip that carries its own titles gets a fully transparent overlay
        im.save(out)
        return
    d = ImageDraw.Draw(im)
    x0, y0 = d.textbbox((0, 0), text, font=font)[2:]
    d.rounded_rectangle([18, 720 - 18 - y0 - 20, 18 + x0 + 24, 720 - 18], 8, fill=(0, 0, 0, 165))
    d.text((30, 720 - 18 - y0 - 10), text, fill=(255, 255, 255, 255), font=font)
    im.save(out)


def teaser():
    """docs/static/videos/teaser.mp4: it opens on the action, and every panel but the twin is real footage."""
    tmp = SRC / "teaser"
    tmp.mkdir(exist_ok=True)
    layouts = {"full": "scale=1280:720:flags=lanczos"}
    sources = {"twin_replay": VID / "twin_replay.mp4", "print_removal": VID / "print_removal.mp4"}
    parts = []
    for i, (key, ss, dur, speed, lay, text) in enumerate(TEASER):
        png = tmp / f"label{i}.png"
        label_png(text, png)
        out = tmp / f"seg{i}.mp4"
        fc = (f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps=30,{layouts[lay]},setsar=1[v];"
              f"[v][1:v]overlay=0:0,format=yuv420p[o]")
        sh("ffmpeg", "-v", "error", "-y", "-ss", ss, "-t", dur, "-i", sources.get(key) or src(key), "-loop", "1", "-i", png,
           "-filter_complex", fc, "-map", "[o]", "-t", round(dur / speed, 3), "-an",
           "-c:v", "libx264", "-preset", "slow", "-crf", 18, out)
        parts.append((out, dur / speed))
    ins, chain, t, prev = [], [], 0.0, "[0:v]"
    for pth, _ in parts:
        ins += ["-i", pth]
    for i in range(1, len(parts)):
        t += parts[i - 1][1] - XFADE
        chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XFADE}:offset={t:.3f}[x{i}]")
        prev = f"[x{i}]"
    sh("ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(chain) + f";{prev}format=yuv420p[o]",
       "-map", "[o]", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", 24, "-movflags", "+faststart",
       VID / "teaser.mp4")
    poster(VID / "teaser.mp4", IMG / "teaser.jpg", 3)


def print_removal(start=3, dur=20.6, inset_w=380, margin=14):
    """Teleoperated print removal, first attempt: the cell camera, with the leader arm as an inset (real time).

    The source stacks three panels in a 1080x1920 frame: the cell camera (rows 0-605), the follower's status
    window, and a phone's view of the leader arm (rows 1011-1916). The first 3 s, before the arm moves, are cut.
    """
    from PIL import Image, ImageDraw, ImageFont
    tmp = SRC / "print_removal"
    tmp.mkdir(exist_ok=True)
    W, H = 1280, 720
    iw = inset_w
    ih = round(iw * 906 / 1080 / 2) * 2
    ix, iy = W - iw - margin, H - ih - margin
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
    small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 17)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([ix - 3, iy - 3, ix + iw + 2, iy + ih + 2], outline=(255, 255, 255, 255), width=3)

    def tag(x, y, text, f):
        x1, y1 = d.textbbox((0, 0), text, font=f)[2:]
        d.rounded_rectangle([x, y, x + x1 + 20, y + y1 + 14], 7, fill=(0, 0, 0, 165))
        d.text((x + 10, y + 6), text, fill=(255, 255, 255, 255), font=f)

    tag(18, 18, "Cell camera: the PiPER follows the leader arm", font)
    tag(ix + 8, iy + 8, "Leader: an SO-101, moved by hand", small)
    png = tmp / "overlay.png"
    im.save(png)
    fc = ("[0:v]split[a][b];"
          f"[a]crop=1080:606:0:0,scale={W}:{H}:flags=lanczos,setsar=1[m];"
          f"[b]crop=1080:906:0:1011,scale={iw}:{ih}:flags=lanczos,setsar=1[i];"
          f"[m][i]overlay={ix}:{iy}[mi];[mi][1:v]overlay=0:0,fps=30,format=yuv420p[o]")
    sh("ffmpeg", "-v", "error", "-y", "-ss", start, "-i", src("print_removal"), "-loop", "1", "-i", png,
       "-filter_complex", fc, "-map", "[o]", "-t", dur, "-an", "-c:v", "libx264", "-preset", "slow", "-crf", 24,
       "-movflags", "+faststart", VID / "print_removal.mp4")
    poster(VID / "print_removal.mp4", IMG / "print_removal.jpg", 13.5)


def twin_replay():
    """Tape test 2, run 4 beside the #77 twin driven by its own joint log, from the fitted camera (4x)."""
    work = SRC / "twin_replay_src"
    work.mkdir(exist_ok=True)
    links = {"twin": SRC / "twin-repo" / TWIN[1], "tape_pick.mp4": src("tape_pick"), "run4_trace.csv": src("run4_trace"),
             "run4_vision.csv": src("run4_vision"), "camera_refit.json": src("camera_refit")}
    for name, target in links.items():
        p = work / name
        if not p.exists():
            p.symlink_to(target)
    env = dict(os.environ, MUJOCO_GL=os.environ.get("MUJOCO_GL", "egl"))
    sh(sys.executable, HERE / "make_twin_replay.py", work, VID / "twin_replay.mp4", "--speed", 4, "--fps", 30,
       "--frames", SRC / "twin_replay_frames", env=env)
    poster(VID / "twin_replay.mp4", IMG / "twin_replay.jpg", 9)


def mount_photos():
    """The two #54 photos of the printed mount on the gripper, side by side at one height."""
    from PIL import Image
    ims = [Image.open(src(k)).convert("RGB") for k in ("mount_photo1", "mount_photo2")]
    h, gap = 900, 12
    ims = [im.resize((round(im.width * h / im.height), h), Image.LANCZOS) for im in ims]
    out = Image.new("RGB", (sum(im.width for im in ims) + gap, h), "white")
    out.paste(ims[0], (0, 0))
    out.paste(ims[1], (ims[0].width + gap, 0))
    out.save(IMG / "mount_photos.jpg", quality=84, optimize=True, progressive=True)
    print("  -> mount_photos.jpg", out.size)


def swap_strategies():
    """2x2 grid of the four generated swap strategies (each GIF carries its own title), cut at the shortest (20.5 s)."""
    keys = ["swap_s1", "swap_s2", "swap_alt_a", "swap_alt_b"]
    ins = []
    for k in keys:
        ins += ["-i", src(k)]
    fc = ";".join(f"[{i}:v]fps=15,scale=640:416,setsar=1[g{i}]" for i in range(4))
    fc += ";[g0][g1][g2][g3]xstack=inputs=4:layout=0_0|644_0|0_420|644_420:fill=white:shortest=1,format=yuv420p[o]"
    sh("ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", fc, "-map", "[o]", "-t", "20.5", "-an",
       "-c:v", "libx264", "-preset", "slow", "-crf", 26, "-movflags", "+faststart", VID / "swap_strategies.mp4")
    poster(VID / "swap_strategies.mp4", IMG / "swap_strategies.jpg", 9)


CELL_BUILD = [
    ("build_1001", "1 Oct: the plan, a shelf sketched in yellow over the table"),
    ("build_1007", "7 Oct: the shelf, built"),
    ("build_1022a", "22 Oct: the PVC frame"),
    ("build_1022b", "22 Oct: the first canvas wall"),
    ("build_1030", "30 Oct: walls up, seen by the cell's front camera"),
]


def cell_build(hold=2.6, fade=0.6):
    """The PiPER cell going up, from dated photos (no video of the build exists): 1280x720 slides, crossfaded."""
    from PIL import Image, ImageFilter, ImageEnhance, ImageOps
    tmp = SRC / "cell_build"
    tmp.mkdir(exist_ok=True)
    clips = []
    for i, (key, text) in enumerate(CELL_BUILD):
        im = ImageOps.exif_transpose(Image.open(src(key))).convert("RGB")
        bg = im.copy()
        sc = max(1280 / bg.width, 720 / bg.height)
        bg = bg.resize((round(bg.width * sc), round(bg.height * sc)), Image.LANCZOS)
        bg = bg.crop(((bg.width - 1280) // 2, (bg.height - 720) // 2, (bg.width - 1280) // 2 + 1280, (bg.height - 720) // 2 + 720))
        bg = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(30))).enhance(0.8)
        sc = min(1280 / im.width, 720 / im.height)
        fg = im.resize((round(im.width * sc), round(im.height * sc)), Image.LANCZOS)
        bg.paste(fg, ((1280 - fg.width) // 2, (720 - fg.height) // 2))
        frame = tmp / f"slide{i}.png"
        bg.save(frame)
        label = tmp / f"label{i}.png"
        label_png(text, label)
        out = tmp / f"slide{i}.mp4"
        sh("ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", frame, "-loop", "1", "-i", label, "-filter_complex",
           "[0:v][1:v]overlay=0:0,fps=30,format=yuv420p[o]", "-map", "[o]", "-t", hold, "-c:v", "libx264",
           "-preset", "slow", "-crf", 18, out)
        clips.append(out)
    ins, chain, t, prev = [], [], 0.0, "[0:v]"
    for c in clips:
        ins += ["-i", c]
    for i in range(1, len(clips)):
        t += hold - fade
        chain.append(f"{prev}[{i}:v]xfade=transition=fade:duration={fade}:offset={t:.3f}[x{i}]")
        prev = f"[x{i}]"
    sh("ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(chain) + f";{prev}format=yuv420p[o]",
       "-map", "[o]", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", 26, "-movflags", "+faststart",
       VID / "cell_build.mp4")
    poster(VID / "cell_build.mp4", IMG / "cell_build.jpg", 0.5)


def apriltag_figure():
    """Four panels: tags found on a real frame, tags on the printer, tag cubes in the twin, the workflow layout."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 34)
    panels = [("a", "wf1_tags_seen"), ("b", "tags_printer"), ("c", "tags_cubes"), ("d", "wf1_layout")]
    W, H, G = 960, 640, 16
    out = Image.new("RGB", (2 * W + G, 2 * H + G), "white")
    for i, (lab, key) in enumerate(panels):
        im = Image.open(src(key)).convert("RGB")
        s = min(W / im.width, H / im.height)
        im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
        x0 = (i % 2) * (W + G) + (W - im.width) // 2
        y0 = (i // 2) * (H + G) + (H - im.height) // 2
        out.paste(im, (x0, y0))
        d = ImageDraw.Draw(out)
        bx, by = (i % 2) * (W + G) + 10, (i // 2) * (H + G) + 10
        d.rounded_rectangle([bx, by, bx + 48, by + 48], 8, fill=(255, 255, 255), outline=(54, 54, 54), width=2)
        d.text((bx + 13, by + 4), lab, fill=(54, 54, 54), font=font)
    out.save(IMG / "apriltags.jpg", quality=86, optimize=True, progressive=True)
    print("  -> apriltags.jpg", out.size)


# The parking figure: one categorical slot per joint, in a fixed order (palette checked with the dataviz
# skill's validator: adjacent CVD separation 11.8, normal-vision 23.8; the lines carry direct labels).
SERIES = [("j2", "J2", "#257de0"), ("j3", "J3", "#f47230"), ("j5", "J5", "#00b894"), ("j6", "J6", "#f2a600")]
INK, SOFT, GRID = "#191919", "#666666", "#e6e6e6"


def park_figure(trace_csv, out_png):
    """Joint angles and motor currents of #54's fourth parking run (30 Oct 2026), from its 50 Hz log."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = list(csv.DictReader(open(trace_csv)))
    t0 = float(rows[0]["t_unix"])
    t = [float(r["t_unix"]) - t0 for r in rows]
    col = {k: [float(r[k]) for r in rows] for k in rows[0] if k.startswith(("j", "current_"))}
    on = [r["motors_enabled"] != "0" for r in rows]
    t_on = t[on.index(True)]
    t_off = t[len(on) - 1 - on[::-1].index(True)]

    def first(cond, after=0.0):
        return next(ti for i, ti in enumerate(t) if ti > after and cond(i))

    j2, j5, j6 = col["j2"], col["j5"], col["j6"]
    t_level = first(lambda i: j5[i] < 5.6, t_on)
    t_up = first(lambda i: j2[i] > 19.8, t_level)
    t_roll0 = first(lambda i: j6[i] < j6[0] - 0.5, t_up)
    t_roll1 = first(lambda i: j6[i] < -51.9, t_roll0)
    t_down = first(lambda i: j2[i] < 0.5, t_roll1)
    t_lower = first(lambda i: j5[i] > 5.6, t_down)
    phases = [(t_on, t_level, "level\nwrist"), (t_level, t_up, "rise\n"), (t_roll0, t_roll1, "roll\ngripper"),
              (t_roll1, t_lower, "down\nand land"), (t_lower, t_off, "lower the\ngripper"), (t_off, t[-1], "motors\noff")]
    # The drop: the last reading with every motor on, against the settled reading at the end. The joints
    # start to sag a frame before the status word reports the first motor off, so take the reading 0.1 s
    # before that report, as the run's own log does.
    full = max(int(r["motors_enabled"]) for r in rows)
    i_first_off = next(i for i, r in enumerate(rows) if i > 0 and int(r["motors_enabled"]) < full
                       and int(rows[i - 1]["motors_enabled"]) == full)
    i_held = max(i for i in range(i_first_off) if t[i] < t[i_first_off] - 0.1)
    drop = {k: col[k][-1] - col[k][i_held] for k in ("j2", "j3")}

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "axes.edgecolor": SOFT,
                         "axes.labelcolor": INK, "xtick.color": SOFT, "ytick.color": SOFT})
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 6.25), dpi=160, sharex=True,
                                 gridspec_kw={"height_ratios": [1.45, 1], "hspace": 0.08})
    for ax in (a1, a2):
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.axvspan(t_off, t[-1], color="#f3f3f3", lw=0)
        ax.axvline(t_off, color=SOFT, lw=1, ls=(0, (2, 2)))

    def end_labels(ax, ends, gap):
        """Direct labels at the right end of each line, nudged apart so none overlap."""
        ends = sorted(ends, key=lambda e: e[1])
        ys = [y for _, y in ends]
        for i in range(1, len(ys)):
            ys[i] = max(ys[i], ys[i - 1] + gap)
        for (name, _), y in zip(ends, ys):
            ax.text(t[-1] + 0.3, y, name, color=INK, va="center", fontsize=11)

    for k, name, c in SERIES:
        a1.plot(t, col[k], color=c, lw=2, solid_capstyle="round")
        a2.plot(t, col[f"current_{k}_a"], color=c, lw=1.4, alpha=0.95)
    end_labels(a1, [(n, col[k][-1]) for k, n, _ in SERIES], 5.5)
    end_labels(a2, [(n, col[f"current_{k}_a"][-1]) for k, n, _ in SERIES], 0.2)
    for a, b, name in phases:
        a1.text((a + b) / 2, 41, name, ha="center", va="top", color=SOFT, fontsize=10, linespacing=1.1)
    a1.set_ylim(-60, 30)
    a1.set_ylabel("joint angle (deg)")
    a1.annotate(f"at power-off J2 dropped {abs(drop['j2']):.2f}°\nand J3 {abs(drop['j3']):.2f}°, "
                "against about 2° before", xy=(t_off + 0.15, col["j3"][-1] - 1.5), xytext=(14.6, -40),
                fontsize=10, color=INK, arrowprops=dict(arrowstyle="-", color=SOFT, lw=1))
    a2.set_ylabel("motor current (A)")
    a2.set_xlabel("seconds since the log started")
    a2.text(t[-1] - 0.2, a2.get_ylim()[0] + 0.1, "readings after power-off are stale", ha="right", va="bottom",
            color=SOFT, fontsize=9)
    a2.set_xlim(0, t[-1] + 1.6)
    fig.suptitle("Parking the PiPER without a drop: the fourth run, 30 Oct 2026 (robot-arms #54)",
                 x=0.07, ha="left", y=0.995, fontsize=12.5, color=INK)
    fig.subplots_adjust(left=0.08, right=0.95, top=0.88, bottom=0.09)
    fig.savefig(out_png, facecolor="white")
    print("  ->", Path(out_png).name)

# What the arm did, by UTC date, each from the thread the page cites for it.
MILESTONES = [
    ("2026-10-01", "arm first runs\nin the lab (#5)"),
    ("2026-10-09", "first move from\na comment (#16)"),
    ("2026-10-16", "camera-guided\ntape pick (#20)"),
    ("2026-10-22", "enclosure\ngoes up (#38)"),
    ("2026-10-30", "parks without\na drop (#54)"),
    ("2026-11-12", "first teleoperation\nsessions (#73)"),
    ("2026-11-28", "AMP1 in\nsimulation (#87)"),
    ("2026-12-01", "auger workflow,\ntest 1 (#83)"),
]


def sessions_figure(csv_path, out_png, last_day="2026-12-02"):
    """Agent sessions per week in the repo's threads (from count_sessions.py --weekly), under a strip of milestones."""
    import datetime as dt
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    rows = list(csv.DictReader(open(csv_path)))
    weeks = [dt.date.fromisoformat(r["week_starting"]) for r in rows]
    n = [int(r["sessions"]) for r in rows]
    last = dt.date.fromisoformat(last_day)
    blue = SERIES[0][2]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12.5, "axes.edgecolor": SOFT,
                         "axes.labelcolor": INK, "xtick.color": SOFT, "ytick.color": SOFT})
    fig, (tl, ax) = plt.subplots(2, 1, figsize=(10, 5.0), dpi=180, sharex=True,
                                 gridspec_kw={"height_ratios": [1, 2.1], "hspace": 0.05})
    # The strip: milestones alternate above and below the line so their labels don't collide.
    tl.axis("off")
    tl.set_ylim(-1.15, 1.15)
    tl.axhline(0, color=SOFT, lw=1)
    for i, (d, label) in enumerate(MILESTONES):
        x = dt.date.fromisoformat(d)
        up = i % 2 == 0
        tl.plot([x, x], [0, 0.32 if up else -0.32], color=SOFT, lw=0.9)
        tl.plot([x], [0], marker="o", ms=5, color=INK, zorder=3)
        tl.text(x, 0.38 if up else -0.38, label, ha="center", va="bottom" if up else "top",
                fontsize=10, color=INK, linespacing=1.15)
    # The bars: one per week, the unfinished last week paler and labelled, and only the peak numbered.
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for w, k in zip(weeks, n):
        mid = w + dt.timedelta(days=3.5)
        partial = w + dt.timedelta(days=6) > last
        ax.bar(mid, k, width=5.4, color=blue, alpha=0.4 if partial else 1, lw=0)
        if k == max(n):
            ax.text(mid, k + 1.5, str(k), ha="center", va="bottom", fontsize=12, color=INK)
        if partial:
            ax.text(mid, k + 1.5, f"{k} so far", ha="center", va="bottom", fontsize=11, color=SOFT)
    ax.set_ylim(0, 66)
    ax.set_yticks([0, 20, 40, 60])
    ax.set_xlim(weeks[0] - dt.timedelta(days=1), weeks[-1] + dt.timedelta(days=10))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_minor_locator(mdates.WeekdayLocator(byweekday=0))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    ax.tick_params(axis="x", which="minor", length=3, color=SOFT)
    ax.set_ylabel("sessions per week")
    fig.suptitle("Agent sessions in this repo's threads, by week, and what the arm did",
                 x=0.085, ha="left", y=0.985, fontsize=14, color=INK)
    fig.text(0.085, 0.015, "Weeks start on Monday, UTC; the last bar covers three days. Counted by count_sessions.py.",
             fontsize=10.5, color=SOFT)
    fig.subplots_adjust(left=0.085, right=0.985, top=0.92, bottom=0.135)
    fig.savefig(out_png, facecolor="white")
    print("  ->", Path(out_png).name)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["fetch", "build", "teaser", "thumbs", "all"])
    ap.add_argument("--proxy", help="proxy for YouTube, e.g. socks5://127.0.0.1:1080")
    a = ap.parse_args()
    if a.cmd in ("fetch", "all"):
        fetch(a.proxy)
    if a.cmd in ("build", "all"):
        build()
    if a.cmd in ("teaser", "all"):
        teaser()
    if a.cmd == "thumbs":
        fetch_thumbs()
        thumbs()
