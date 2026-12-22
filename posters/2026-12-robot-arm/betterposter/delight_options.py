#!/usr/bin/env python3
"""Render alternatives for poster B's "surprise and delight" (Sterling's request on PR #102, 11 Dec 2026:
"add a surprise and delight and brainstorm some other ones that might be alternatives"), each in
poster-b.html's own page at its real size, into delight-options.png.

    python delight_options.py

Option 1 is what poster-b.html has now: the neon OPEN 24 HRS sign at the foot of the night column.
Each other option takes the sign out and puts its own idea in, so only one delight is on the page at
a time, and its text is at least 21 pt on the page like the rest. They follow the rule in byu-vcl's
presentations-and-posters/principles.md: Morrison's fun has to carry the finding, or it is a seductive
detail. None of them is a result: the arm has run 20 minutes on its own.
"""
from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
SCALE = 5 / 9                     # poster-b.html's layout (48.06 x 36 in) -> the 26.7 x 20 in page
PORTRAIT = HERE / ".delight-piper.jpg"   # option 3's headshot of the arm, cropped below, deleted after

# the regions to show, in the layout's inches: x, y, width, height
PLUM_FOOT = (0, 25.45, 17.6, 10.55)
FOOTER = (28.95, 29.9, 18.05, 6.0)
TOP_RIGHT = (30.9, 1.2, 16.1, 15.6)


def without_sign(html):
    a = html.index('<div class="neon"')
    b = html.index("</div>", a) + len("</div>")
    return html[:a] + html[b:]


def option_closed(html):
    """2. The shop sign: the lab is closed for the people, not for the arm."""
    sign = '''<div style="left:4.3in;top:29.95in;width:9.0in;height:5.5in">
  <svg style="position:absolute;left:0;top:0;width:9.0in;height:5.5in" viewBox="0 0 9.0 5.5" aria-hidden="true">
    <path d="M1.6 1.45L4.5 0.25L7.4 1.45" stroke="#c9b9c6" stroke-width="0.05" fill="none"/><circle cx="4.5" cy="0.22" r="0.1" fill="#c9b9c6"/>
    <rect x="0.55" y="1.3" width="7.9" height="3.0" rx="0.25" fill="#fffaf0" transform="rotate(-2.5 4.5 2.8)"/>
  </svg>
  <p style="position:absolute;left:1.1in;top:1.55in;width:6.8in;font-size:46pt;line-height:1;color:var(--plum);transform:rotate(-2.5deg)">Sorry, we’re</p>
  <p style="position:absolute;left:1.05in;top:2.38in;width:7.2in;font-size:122pt;line-height:1;font-weight:900;color:#b3261e;letter-spacing:0.02em;transform:rotate(-2.5deg)">CLOSED</p>
  <p style="position:absolute;left:4.0in;top:4.55in;width:5.0in;text-align:right;font-size:54pt;line-height:1;font-weight:700;color:var(--yellow)">The arm isn’t.</p>
</div>'''
    html = without_sign(html)
    i = html.index("<!-- ===================== TOP CARD")
    return html[:i] + sign + "\n\n" + html[i:]


def option_piper(html):
    """3. The arm in the people row, with a headshot and its shift for a surname."""
    im = Image.open(HERE / "images" / "cell-real.jpg")
    im.crop((770, 555, 1080, 865)).resize((400, 400), Image.LANCZOS).save(PORTRAIT, quality=90)
    html = without_sign(html)
    a = html.index('<img class="head" src="images/heads/jss265.jpg"')
    b = html.index('<!-- credits, grey and short')
    people = [("jss265", "Josh Spiesman", "Josh", "Spiesman"), ("chris-policky", "Chris Policky", "Chris", "Policky"),
              ("claytonblodgett", "Clay Blodgett", "Clay", "Blodgett"), ("sgbaird", "Sterling Baird", "Sterling", "Baird")]
    rows = []
    for k, (login, alt, first, last) in enumerate(people + [(None, "The PiPER arm", "PiPER", "night shift")]):
        x = 29.3 + 2.2 * k
        src = f"images/heads/{login}.jpg" if login else PORTRAIT.name
        rows.append(f'<img class="head" src="{src}" alt="{alt}" style="left:{x:.2f}in;top:30.45in;width:1.75in;height:1.75in">')
        rows.append(f'<p class="name" style="left:{x - 0.38:.2f}in;top:32.33in;width:2.51in"><b>{first}</b><br>{last}</p>')
    html = html[:a] + "\n".join(rows) + "\n" + html[b:]
    return html.replace('<p class="ack" style="left:29.6in;top:34.2in', '<p class="ack" style="left:29.3in;top:34.2in')


def option_minding(html):
    """4. The live stream's QR code asks who is minding the lab while its people are at the poster."""
    html = without_sign(html)
    old = '<p class="cam" style="margin-top:0.15in">Scan to watch the<br>front camera live</p>'
    assert old in html
    new = ('<p class="cam" style="margin-top:0.15in">We’re at this poster.<br>Who’s minding the lab?<br>'
           '<span style="font-weight:400">Scan to watch live</span></p>')
    return html.replace(old, new).replace('<div class="live" style="left:39.96in;top:7.66in', '<div class="live" style="left:39.96in;top:7.0in')


def option_augers(html):
    """5. The loop's 30 marks drawn as little augers, the way Morrison's example turned a poster's
    bullet points into pathogens: a shaft with four flights, in the same blue."""
    html = without_sign(html)
    # a gear at one end, then a threaded shaft: zigzag edges, the bottom half a pitch behind the top
    top = " ".join(f"{x},{y}" for k in range(5) for x, y in ((14 + 9 * k, 22), (18.5 + 9 * k, 14)))
    bot = " ".join(f"{x},{y}" for k in reversed(range(5)) for x, y in ((23 + 9 * k, 48), (18.5 + 9 * k, 40)))
    auger = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 62 62'>"
             "<rect x='2' y='9' width='9' height='44' rx='2' fill='%23257ddf'/>"
             f"<polygon points='11,22 {top} 59,31 {bot} 11,40' fill='%23257ddf'/>"
             "</svg>")
    old = ".sq.ok { background: var(--ok); }"
    assert old in html
    return html.replace(old, f'.sq.ok {{ background: url("{auger}") center / contain no-repeat; }}')


BOTTOM_RIGHT = (33.1, 16.75, 13.8, 9.85)

OPTIONS = [
    ("1. A neon sign: OPEN 24 HRS (on poster B)", None, PLUM_FOOT),
    ("2. A shop sign: Sorry, we’re CLOSED. The arm isn’t.", option_closed, PLUM_FOOT),
    ("3. The arm in the people row, on the night shift", option_piper, FOOTER),
    ("4. At the live stream: who’s minding the lab?", option_minding, TOP_RIGHT),
    ("5. The loop’s 30 marks drawn as augers", option_augers, BOTTOM_RIGHT),
]


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


SMALLEST = """() => { let m = 999; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim() || n.parentElement.closest('svg')) continue;
  m = Math.min(m, parseFloat(getComputedStyle(n.parentElement).fontSize) * 72 / 96); } return m; }"""


def main():
    from playwright.sync_api import sync_playwright

    html = (HERE / "poster-b.html").read_text()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(HERE.parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    shots = []
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch()
            page = br.new_page(viewport={"width": round(26.7 * 96), "height": round(20 * 96)}, device_scale_factor=1.25)
            page.emulate_media(media="print")
            for i, (title, change, (x, y, w, h)) in enumerate(OPTIONS):
                tmp = HERE / f".delight-option-{i}.html"
                tmp.write_text(html if change is None else change(html))
                page.goto(f"http://127.0.0.1:{server.server_port}/{HERE.name}/{tmp.name}", wait_until="networkidle")
                page.evaluate("document.fonts.ready.then(() => true)")
                small = page.evaluate(SMALLEST)
                out = HERE / f".delight-option-{i}.png"
                k = 96 * SCALE
                page.screenshot(path=str(out), clip={"x": x * k, "y": y * k, "width": w * k, "height": h * k})
                tmp.unlink()
                shots.append((title, out))
                print(f"{title}: smallest text {small * SCALE:.1f} pt on the page")
            br.close()
    finally:
        server.shutdown()
        PORTRAIT.unlink(missing_ok=True)
    cell_w, cell_h, pad, head = 1180, 900, 30, 64
    ims = []
    for title, p in shots:
        im = Image.open(p).convert("RGB")
        im.thumbnail((cell_w, cell_h), Image.LANCZOS)
        ims.append(im)
        p.unlink()
    rows = [max(im.height for im in ims[r:r + 2]) for r in range(0, len(ims), 2)]
    sheet = Image.new("RGB", (2 * cell_w + 3 * pad, sum(rows) + len(rows) * (head + pad) + pad), "white")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(str(HERE.parent / "fonts" / "PosterSans-Bold.woff2"), 40)
    except OSError:
        font = ImageFont.load_default()
    for k, ((title, _), im) in enumerate(zip(shots, ims)):
        cx = pad + (k % 2) * (cell_w + pad)
        cy = pad + sum(rows[:k // 2]) + (k // 2) * (head + pad)
        d.text((cx, cy), title, fill="black", font=font)
        sheet.paste(im, (cx, cy + head))
        d.rectangle((cx - 1, cy + head - 1, cx + im.width, cy + head + im.height), outline="#999999", width=2)
    sheet.save(HERE / "delight-options.png", optimize=True)
    print("delight-options.png written")


if __name__ == "__main__":
    main()
