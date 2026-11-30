"""One frame every 2 s of a video, in a grid with each frame's time under it."""
import sys, subprocess, json
from PIL import Image, ImageDraw, ImageFont

src, out = sys.argv[1], sys.argv[2]
step, cols, tw = 2.0, 5, 384
dur = float(json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", src],
                                      capture_output=True, text=True).stdout)["format"]["duration"])
times = [i * step for i in range(int(dur // step) + 1) if i * step < dur - 0.05]
th = tw * 9 // 16
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 18)
rows = (len(times) + cols - 1) // cols
sheet = Image.new("RGB", (cols * tw + (cols + 1) * 8, rows * (th + 30) + 8), "white")
d = ImageDraw.Draw(sheet)
for i, t in enumerate(times):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.3f}", "-i", src, "-frames:v", "1", "-vf", f"scale={tw}:{th}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    im = Image.frombytes("RGB", (tw, th), raw)
    x, y = 8 + (i % cols) * (tw + 8), 8 + (i // cols) * (th + 30)
    sheet.paste(im, (x, y))
    d.text((x + tw // 2, y + th + 4), f"{t:.0f} s", font=font, fill=(40, 40, 40), anchor="mt")
sheet.save(out, quality=88)
print(out, sheet.size, len(times), "frames")
