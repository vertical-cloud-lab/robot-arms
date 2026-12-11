#!/usr/bin/env python3
"""Render other ideas for the bottom of the plum column (Sterling's request on PR #102, 11 Dec 2026:
"come up with some different examples of what might be able to go in that sidebar"), each in the
poster's own page at its real size, into sidebar-options.png.

    python sidebar_options.py

Option 1 is what poster.html has now. The others replace the block between the overnight
schematic's comment and the top card, so their text is at least 21 pt on the page like the rest.
Every option is a picture of the idea, not a measured result: the arm has run 20 minutes on its own.
"""
from __future__ import annotations

import functools
import http.server
import math
import re
import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
X0, PH = 1.3, 0.625                      # 8 AM, and inches per hour, in the layout


def x(h):
    return X0 + PH * h


def timeline(intro, hand_marks, arm_marks, hand_night, arm_night, mark, icon_hand, icon_arm, legend=""):
    """The tridoser-style day: hour axis, a 'by hand' band that stops after work and an arm band
    that keeps going. hand_marks / arm_marks: hours with a mark; mark(x, y, k): SVG for one."""
    ticks = "".join(f'<path d="M{x(h):.3f} 21.55V21.8" stroke="rgba(255,255,255,0.55)" stroke-width="0.04"/>' for h in range(0, 25, 4))
    sun = '<circle cx="3.8" cy="20.6" r="0.2" fill="var(--yellow)"/>' + "".join(
        f'<path d="M{3.8 + 0.29 * math.cos(k * math.pi / 4):.3f} {20.6 + 0.29 * math.sin(k * math.pi / 4):.3f}'
        f'L{3.8 + 0.42 * math.cos(k * math.pi / 4):.3f} {20.6 + 0.42 * math.sin(k * math.pi / 4):.3f}" '
        'stroke="var(--yellow)" stroke-width="0.05" stroke-linecap="round"/>' for k in range(8))
    moon = '<circle cx="11.3" cy="20.6" r="0.3" fill="var(--yellow)"/><circle cx="11.44" cy="20.49" r="0.27" fill="var(--plum)"/>'
    end = x(max(hand_marks)) + 0.35
    svg = ('<svg class="overlay" style="left:0;top:17in;width:17.6in;height:13in" viewBox="0 17 17.6 13" aria-hidden="true">'
           + sun + moon + ticks
           + f'<rect x="1.0" y="23.0" width="{x(10) - 1.0:.3f}" height="2.45" rx="0.14" fill="#4b1b46"/>'
           + f'<rect x="{x(10):.3f}" y="23.0" width="{16.6 - x(10):.3f}" height="2.45" rx="0.14" fill="#1c0419"/>'
           + '<rect x="1.0" y="26.7" width="15.6" height="2.45" rx="0.14" fill="#4b1b46"/>'
           + f'<rect x="{x(10):.3f}" y="26.7" width="{16.6 - x(10):.3f}" height="2.45" rx="0.14" fill="#1c0419"/>'
           + f'<path d="M{end:.3f} 25.05H16.3" stroke="rgba(255,255,255,0.4)" stroke-width="0.05" stroke-dasharray="0.12 0.14"/>'
           + "".join(mark(x(h), 25.05, k) for k, h in enumerate(hand_marks))
           + "".join(mark(x(h), 28.75, k) for k, h in enumerate(arm_marks))
           + icon_hand(1.55, 23.25) + icon_arm(1.45, 26.85) + icon_arm(13.95, 26.85) + "</svg>")
    hrs = "\n".join(f'<p class="night hr" style="left:{x(h) - 1.0:.3f}in;top:20.95in">{t}</p>' for t, h in
                    [("8 AM", 0), ("12 PM", 4), ("4 PM", 8), ("8 PM", 12), ("12 AM", 16), ("4 AM", 20), ("8 AM", 24)])
    return f'''<p class="night in" style="left:1.3in;top:17.75in;width:15.2in">{intro}</p>
{svg}
{hrs}
<p class="night row" style="left:1.3in;top:22.05in;width:7in">By hand</p>
<p class="night row r" style="left:8.3in;top:22.05in;width:8in">stops after work</p>
<p class="night" style="left:{x(10) + 0.35:.3f}in;top:23.12in;width:5.6in">{hand_night}</p>
<p class="night row" style="left:1.3in;top:25.75in;width:7in">With the arm</p>
<p class="night row r" style="left:7.3in;top:25.75in;width:9in"><span class="tw">keeps going overnight</span></p>
<p class="night" style="left:{x(10) + 0.35:.3f}in;top:27.0in;width:5.6in">{arm_night}</p>
{legend}'''


def printer(x0, y0, colour="#fff"):
    return (f'<g transform="translate({x0} {y0})" stroke="{colour}" fill="none" stroke-linejoin="round">'
            '<path d="M0.05 1.3V0.1H1.25V1.3" stroke-width="0.08"/><path d="M0.05 0.42H1.25" stroke-width="0.06"/>'
            '<rect x="0.5" y="0.36" width="0.3" height="0.2" fill="#ccc" stroke="none"/>'
            '<path d="M0.2 1.12H1.1" stroke-width="0.1"/><rect x="0.45" y="0.86" width="0.4" height="0.22" fill="#aaa" stroke="none"/></g>')


def person_printer(x0, y0):
    return (f'<g transform="translate({x0} {y0})"><circle cx="0.42" cy="0.27" r="0.24" fill="#fff"/>'
            '<path d="M0 1.3V0.86C0 0.68 0.15 0.56 0.32 0.56H0.52C0.69 0.56 0.84 0.68 0.84 0.86V1.3Z" fill="#fff"/>'
            '<path d="M0.74 0.8L1.15 0.98" stroke="#fff" stroke-width="0.13" stroke-linecap="round"/></g>'
            + printer(x0 + 1.3, y0))


def arm_printer(x0, y0):
    return (f'<g transform="translate({x0} {y0})" stroke="var(--yellow)" stroke-linecap="round" stroke-linejoin="round" fill="none">'
            '<path d="M0 1.32h0.62" stroke-width="0.1"/><path d="M0.12 1.3V1.05h0.38V1.3" fill="var(--yellow)" stroke-width="0.06"/>'
            '<path d="M0.31 1.05L0.56 0.25L1.3 0.42L1.36 0.8" stroke-width="0.17"/>'
            '<circle cx="0.56" cy="0.25" r="0.1" fill="var(--plum)" stroke-width="0.06"/>'
            '<path d="M1.27 0.8v0.16M1.45 0.8v0.16" stroke-width="0.06"/></g>' + printer(x0 + 1.75, y0))


def option_prints():
    sq = lambda cx, cy, k: f'<rect x="{cx - 0.17:.3f}" y="{cy - 0.17:.3f}" width="0.34" height="0.34" rx="0.05" fill="#e9e9e9"/>'
    def arm_left(x0, y0):           # arm and printer are wider than the arm alone: keep the night one in its band
        return arm_printer(x0 - 1.3 if x0 > 10 else x0, y0)
    return timeline("Our 3D printer finishes a print every 2 hours, and someone has to clear the bed before the next:",
                    list(range(0, 11, 2)), list(range(0, 25, 2)), "gone home: the last print waits until 8 AM",
                    "the night shift", sq, person_printer, arm_left)


def option_week():
    """A week as 7 rows of 24 hours: by hand, weekdays 8 AM to 6 PM; with the arm, every hour."""
    def grid(top, filled, colour):
        cells = []
        for d in range(7):
            for h in range(24):
                on = filled(d, h)
                cells.append(f'<rect x="{1.3 + h * 0.62:.3f}" y="{top + d * 0.4:.3f}" width="0.54" height="0.32" rx="0.05" '
                             f'fill="{colour if on else "rgba(255,255,255,0.12)"}"/>')
        return "".join(cells)
    svg = ('<svg class="overlay" style="left:0;top:17in;width:17.6in;height:13in" viewBox="0 17 17.6 13" aria-hidden="true">'
           + grid(21.0, lambda d, h: d < 5 and 8 <= h < 18, "#fff") + grid(25.9, lambda d, h: True, "var(--yellow)") + "</svg>")
    return f'''<p class="night in" style="left:1.3in;top:17.75in;width:15.2in">A week is 168 hours. One square per hour, Monday to Sunday, midnight to midnight:</p>
{svg}
<p class="night row" style="left:1.3in;top:19.95in;width:7in">By hand</p>
<p class="night row r" style="left:8.3in;top:19.95in;width:8in">50 hours</p>
<p class="night row" style="left:1.3in;top:24.85in;width:7in">With the arm</p>
<p class="night row r" style="left:7.3in;top:24.85in;width:9in"><span class="tw">up to 168 hours</span></p>
<p class="night in" style="left:1.3in;top:29.0in;width:15.2in">So far it has run 20 minutes on its own.</p>'''


def option_jobs():
    """The jobs one small arm has done or could do, marked by how far each has got."""
    full = '<svg viewBox="0 0 1 1" style="width:0.62in;height:0.62in"><circle cx="0.5" cy="0.5" r="0.4" fill="var(--yellow)"/></svg>'
    half = ('<svg viewBox="0 0 1 1" style="width:0.62in;height:0.62in"><circle cx="0.5" cy="0.5" r="0.4" fill="none" stroke="var(--yellow)" stroke-width="0.08"/>'
            '<path d="M0.5 0.1A0.4 0.4 0 0 0 0.5 0.9Z" fill="var(--yellow)"/></svg>')
    ring = '<svg viewBox="0 0 1 1" style="width:0.62in;height:0.62in"><circle cx="0.5" cy="0.5" r="0.4" fill="none" stroke="var(--yellow)" stroke-width="0.08"/></svg>'
    rows = [(full, "Found a tape roll by camera and picked it up", True),
            (full, "Moved the doser’s auger 30 times in a row", True),
            (half, "Took a print off the printer, driven by hand", False),
            (half, "Swapped an auger, in simulation", False),
            (ring, "Swap augers and clear prints all night", False)]
    out = ['<p class="night row" style="left:1.3in;top:18.0in;width:15in">What one small arm can take on</p>']
    for i, (m, t, done) in enumerate(rows):
        y = 19.5 + i * 1.75
        out.append(f'<div class="night" style="left:1.3in;top:{y + 0.02:.2f}in;width:0.7in">{m}</div>')
        out.append(f'<p class="night" style="left:2.5in;top:{y:.2f}in;width:13.9in">{t}</p>')
    out.append('<p class="night in" style="left:1.3in;top:28.4in;width:15in">Full: on its own. Half: by hand or simulated. Empty: next.</p>')
    return "\n".join(out)


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    from playwright.sync_api import sync_playwright

    html = (HERE / "poster.html").read_text()
    a = html.index("<p class=\"night in\"")
    b = html.index("<!-- ===================== TOP CARD")
    options = [("1. Overnight auger swaps (on the poster)", None), ("2. Overnight prints", option_prints()),
               ("3. A week of lab hours", option_week()), ("4. Jobs one arm can take on", option_jobs())]
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(HERE.parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    shots = []
    try:
        with sync_playwright() as pw:
            br = pw.chromium.launch()
            page = br.new_page(viewport={"width": round(26.7 * 96), "height": round(20 * 96)})
            for i, (title, block) in enumerate(options):
                variant = html if block is None else html[:a] + block + "\n\n" + html[b:]
                tmp = HERE / f".sidebar-option-{i}.html"
                tmp.write_text(variant)
                page.goto(f"http://127.0.0.1:{server.server_port}/{HERE.name}/{tmp.name}", wait_until="networkidle")
                page.evaluate("document.fonts.ready.then(() => true)")
                small = page.evaluate("""() => { let m = 999; const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
                    while (w.nextNode()) { const n = w.currentNode; if (!n.textContent.trim() || n.parentElement.closest('svg')) continue;
                    m = Math.min(m, parseFloat(getComputedStyle(n.parentElement).fontSize) * 72 / 96); } return m; }""")
                out = HERE / f".sidebar-option-{i}.png"
                page.screenshot(path=str(out), clip={"x": 0, "y": 9.4 * 96, "width": 9.78 * 96, "height": 7.6 * 96})
                tmp.unlink()
                shots.append((title, out, small))
                print(f"{title}: smallest text {small * 5 / 9:.1f} pt on the page")
            br.close()
    finally:
        server.shutdown()
    ims = [Image.open(p) for _, p, _ in shots]
    w, h = ims[0].size
    sheet = Image.new("RGB", (2 * w + 60, 2 * (h + 70) + 20), "white")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 32)
    except OSError:
        font = ImageFont.load_default()
    for k, ((title, p, _), im) in enumerate(zip(shots, ims)):
        cx, cy = 20 + (k % 2) * (w + 20), 20 + (k // 2) * (h + 70)
        d.text((cx, cy), title, fill="black", font=font)
        sheet.paste(im, (cx, cy + 50))
        p.unlink()
    sheet.save(HERE / "sidebar-options.png", optimize=True)
    print("sidebar-options.png written")


if __name__ == "__main__":
    main()
