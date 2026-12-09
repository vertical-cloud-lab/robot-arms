"""Compose the PiPER enclosure + cameras figure for the MRS 2026 slide.

Main panel: the front cam's (mpzy) full-resolution still from 2026-10-30 02:24 UTC.
Right column: close-ups of the back cam (cut from the same still) and of the
wrist cams (cut from the back cam's still, eufi, 2026-10-30 02:30 UTC).

Usage: python compose.py <front_still.jpg> <back_still.jpg> <out_labeled.jpg> <out_unlabeled.jpg>
"""
import sys
from PIL import Image, ImageDraw, ImageFont

front_path, back_path, out_lab, out_plain = sys.argv[1:5]
front = Image.open(front_path).convert("RGB")   # 4608 x 2592
back = Image.open(back_path).convert("RGB")     # 4608 x 2592
S = front.width / 1600.0                        # coords below are in 1600-wide units

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
RING = (255, 196, 0)       # yellow ring, with a dark outer stroke for contrast
DARK = (25, 25, 25)

M = 40                      # outer margin
MAIN_W, MAIN_H = 1920, 1080
COL_W = 540
GAP = 40
CAP_H = 128                 # caption block under each inset
W = M + MAIN_W + GAP + COL_W + M
H = M + MAIN_H + M

def box(b):                 # 1600-unit box -> full-res pixel box
    return tuple(int(round(v * S)) for v in b)

# Main panel ------------------------------------------------------------------
main = front.resize((MAIN_W, MAIN_H), Image.LANCZOS)
k = MAIN_W / 1600.0         # 1600-unit -> main-panel pixels

# Insets (crop boxes in 1600 units of their own still) -------------------------
backcam_box = (1470, 16, 1600, 176)         # back cam on the back-right post, from the front still
wrist_box = (590, 310, 790, 475)            # wrist cam pod, from the back still
inset_back = front.crop(box(backcam_box))
inset_wrist = back.crop(box(wrist_box))

def fit(im, w, h):
    r = min(w / im.width, h / im.height)
    return im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)

slot_h = (MAIN_H - GAP) // 2 - CAP_H        # image height available per inset
inset_back = fit(inset_back, COL_W, slot_h)
inset_wrist = fit(inset_wrist, COL_W, slot_h)

def render(labeled):
    canvas = Image.new("RGB", (W, H), "white")
    canvas.paste(main, (M, M))
    d = ImageDraw.Draw(canvas)
    f_lab = ImageFont.truetype(FONT, 38)
    f_cap = ImageFont.truetype(FONT, 36)
    f_sub = ImageFont.truetype(FONT_R, 28)

    def ring(b, pad=10):
        x0, y0, x1, y1 = (M + b[0] * k - pad, M + b[1] * k - pad, M + b[2] * k + pad, M + b[3] * k + pad)
        d.rounded_rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), radius=18, outline=DARK, width=11)
        d.rounded_rectangle((x0, y0, x1, y1), radius=16, outline=RING, width=6)
        return x0, y0, x1, y1

    def tag(text, xy, anchor="la"):
        x, y = xy
        l, t, r, b = d.textbbox((x, y), text, font=f_lab, anchor=anchor)
        d.rounded_rectangle((l - 14, t - 10, r + 14, b + 10), radius=10, fill=DARK)
        d.text((x, y), text, font=f_lab, fill="white", anchor=anchor)
        return l - 14, t - 10, r + 14, b + 10

    # inset positions
    col_x = M + MAIN_W + GAP
    y_top = M
    y_bot = M + (MAIN_H + GAP) // 2
    pos_back = (col_x + (COL_W - inset_back.width) // 2, y_top)
    pos_wrist = (col_x + (COL_W - inset_wrist.width) // 2, y_bot)
    canvas.paste(inset_back, pos_back)
    canvas.paste(inset_wrist, pos_wrist)

    if labeled:
        # rings on the main panel, at the two cameras it shows
        bc = ring((1508, 52, 1580, 118), pad=8)          # back cam
        wr = ring((668, 318, 826, 478), pad=8)           # wrist cams on the gripper
        tag("back cam", (bc[0] - 16, (bc[1] + bc[3]) / 2), anchor="rm")
        wl = tag("wrist cams", ((wr[0] + wr[2]) / 2, wr[3] + 26), anchor="mt")
        tag("front cam view", (M + 22, M + 22), anchor="la")
        # matching yellow frames on the insets, with captions
        for (px, py), im, cap, subs in (
            (pos_back, inset_back, "back cam", ("Camera Module 3 Wide", "on the back-right post")),
            (pos_wrist, inset_wrist, "wrist cams", ("HQ + Camera Module 3 Wide", "seen from the back cam")),
        ):
            d.rectangle((px - 4, py - 4, px + im.width + 3, py + im.height + 3), outline=RING, width=6)
            cx = col_x + COL_W // 2
            d.text((cx, py + im.height + 14), cap, font=f_cap, fill=DARK, anchor="mt")
            for i, sub in enumerate(subs):
                d.text((cx, py + im.height + 56 + 34 * i), sub, font=f_sub, fill=(90, 90, 90), anchor="mt")
    return canvas

render(True).save(out_lab, quality=93, subsampling=0)
render(False).save(out_plain, quality=93, subsampling=0)
print("canvas", W, H, "insets", inset_back.size, inset_wrist.size)
