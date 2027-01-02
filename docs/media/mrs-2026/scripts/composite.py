"""Composite run 3 (#54): the real front-camera recording, the Digital Twin replay, and the
simulated HQ and Wide wrist-camera views, into a 1920x1080, 30 fps, muted H.264 video."""
import sys, os, subprocess, datetime as dt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REAL = sys.argv[1]          # run3_mpzy.mp4 (1280x720, 30 fps)
FRAMES = sys.argv[2]        # render_twin.py output folder
OUT = sys.argv[3]           # output .mp4
POSTER_K = int(sys.argv[4]) if len(sys.argv) > 4 else 300
T0, FPS, N, LAG = 6.4, 30, 1170, 0.505
V0 = 1793336077.595767217
MDT = dt.timezone(dt.timedelta(hours=-6), "MDT")
W, H, M = 1920, 1080, 24
CROP = (300, 0, 720, 405)                     # x, y, w, h in the 1280x720 recording
P_REAL = (M, M, 924, 520)
P_TWIN = (W - M - 924, M, 924, 520)
P_HQ = (M + (924 - 651) // 2, 2 * M + 520, 651, 488)
P_WIDE = (W - M - 924 + (924 - 868) // 2, 2 * M + 520, 868, 488)
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FR = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
f_lab, f_clk = ImageFont.truetype(FB, 24), ImageFont.truetype(FR, 20)
LABELS = {"real": "Real arm, cell camera", "twin": "Digital twin, same joint log",
          "hq": "HQ wrist camera (simulated)", "wide": "Wide wrist camera (simulated)"}


def tag(d, xy, text, font, anchor="lt", pad=(10, 6)):
    x, y = xy
    l, t, r, b = d.textbbox((0, 0), text, font=font)
    w, h = r - l, b - t
    if anchor == "rt":
        x -= w + 2 * pad[0]
    d.rounded_rectangle((x, y, x + w + 2 * pad[0], y + h + 2 * pad[1]), radius=6, fill=(20, 20, 22, 215))
    d.text((x + pad[0] - l, y + pad[1] - t), text, font=font, fill=(255, 255, 255, 255))


def compose(k, real_rgb):
    tv = T0 + k / FPS
    clock = dt.datetime.fromtimestamp(V0 + LAG + tv, MDT).strftime("%H:%M:%S MDT")
    canvas = Image.new("RGB", (W, H), "white")
    x, y, w, h = CROP
    real = Image.fromarray(real_rgb).crop((x, y, x + w, y + h)).resize(P_REAL[2:], Image.LANCZOS)
    panels = {"real": (real, P_REAL),
              "twin": (Image.open(f"{FRAMES}/twin_{k:05d}.jpg"), P_TWIN),
              "hq": (Image.open(f"{FRAMES}/hq_{k:05d}.jpg"), P_HQ),
              "wide": (Image.open(f"{FRAMES}/wide_{k:05d}.jpg"), P_WIDE)}
    over = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    for name, (im, (px, py, pw, ph)) in panels.items():
        canvas.paste(im.convert("RGB").resize((pw, ph)), (px, py))
        d.rectangle((px - 1, py - 1, px + pw, py + ph), outline=(200, 200, 204, 255), width=1)
        tag(d, (px + 12, py + 12), LABELS[name], f_lab)
        if name in ("real", "twin"):
            tag(d, (px + pw - 12, py + 12), clock, f_clk, anchor="rt")
    canvas.paste(over, (0, 0), over)
    return canvas


def main():
    os.makedirs(os.path.dirname(os.path.abspath(OUT)), exist_ok=True)
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", f"{T0:.3f}", "-i", REAL, "-frames:v", str(N),
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-preset", "slow", "-crf", "22",
                            "-tune", "film", "-pix_fmt", "yuv420p", "-movflags", "+faststart", OUT],
                           stdin=subprocess.PIPE)
    fs = 1280 * 720 * 3
    for k in range(N):
        buf = dec.stdout.read(fs)
        if len(buf) < fs:
            print("real video ended at frame", k); break
        im = compose(k, np.frombuffer(buf, np.uint8).reshape(720, 1280, 3))
        if k == POSTER_K:
            im.save(os.path.splitext(OUT)[0] + "_poster.jpg", quality=92)
        enc.stdin.write(im.tobytes())
    enc.stdin.close(); enc.wait(); dec.terminate()
    print("wrote", OUT)


if __name__ == "__main__":
    main()
