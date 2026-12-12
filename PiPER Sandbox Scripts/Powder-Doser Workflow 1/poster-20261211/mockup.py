#!/usr/bin/env python3
"""Mock up the poster's bottom-right panel (PR #102) with the long cycle test (session 3).

    python current_chart.py --fonts <poster>/fonts     # the chart, first
    python mockup.py

This doesn't change PR #102. It copies that PR's poster folder, at POSTER_COMMIT, into a
temporary folder, swaps the bottom-right panel of both posters (A: poster.html, B: poster-b.html)
for the one below, and builds them with the poster's own build.py, which fails on text under 21 pt
on the page, text running into other text or a picture, and images that don't load. It writes:

    panel_before_after.png   poster A's bottom right now (left) and with session 3 (right)
    panel_b.png              poster B's bottom right with session 3
    poster_a.jpg, poster_b.jpg   both posters with the new panel, 1600 px wide

To put the panel on the poster: replace the BOTTOM RIGHT block of poster.html (and poster-b.html)
with PANEL below (PANEL_B's text for B), add CSS to the <style>, and copy round_trip_current.svg
to betterposter/figures/round-trip-current.svg.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = Path(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=HERE, text=True).strip())
POSTER_BRANCH = "claude/issue-98-20261204-2120"     # PR #102
POSTER_COMMIT = "621b74b"                          # its head when this was made (11 Dec 2026)
FOLDER = "posters/2026-12-robot-arm"

CSS = """
/* ---------- bottom right: the long cycle test, 292 moves in a row (session 3, PR #83) ---------- */
.kpis { display: flex; gap: 0.3in; }
.kpi { flex: 1; display: flex; flex-direction: column; }
.kpi b { font-size: 72pt; line-height: 1.0; font-weight: 900; }
.kpi span { font-size: 38pt; line-height: 1.2; }
.chart { object-fit: contain; }
"""

# The long cycle test, session 3 of 11 Dec 2026 (PR #83, ca80dff): 02:33-05:42 UTC (10 Dec
# 7:33-10:42 pm MT), 292 legs, 146 round trips (box -> clips -> box), nothing stopped it; jss265
# stopped it by comment. 77 s a round trip, start to start (median). The chart and its numbers
# come from current_chart.py; the gear readings from session3/gear.csv (145 of 146 pushes within
# 4 mm of midway; push 89, after the camera's only missed look, 7 mm).
HEADING = ('<div class="hd" style="left:33.32in;top:16.95in;width:13.33in"><span>On its own for 3 hours, the arm</span><br>'
           '<b>moved the auger 292 times in a row,</b><br><span class="q">and kept going until we stopped it</span></div>')
BODY = """<div class="card" style="left:33.32in;top:19.85in;width:13.33in;height:9.75in"></div>
<div class="kpis" style="left:33.7in;top:20.15in;width:12.57in">
  <div class="kpi"><b>146</b><span>round trips</span></div>
  <div class="kpi"><b>0</b><span>failures</span></div>
  <div class="kpi"><b>77&nbsp;s</b><span>per round trip</span></div>
</div>
<p class="trial" style="left:33.7in;top:22.0in;width:12.57in"><b>Motor current,</b> all 146 round trips overlaid</p>
<img class="chart" src="figures/round-trip-current.svg" alt="Chart: the current in the arm's six motors, added up, through a round trip, with all 146 round trips drawn on top of each other; they lie almost exactly on one another. Each step's average: pick 2.5 A, carry 3.0 A, push in 3.6 A, pull out 3.4 A, carry and drop 2.8 A" style="left:33.7in;top:22.7in;width:12.57in;height:4.6in">
"""
TEXT_A = ('<p class="trial" style="left:33.7in;top:27.55in;width:12.57in">Pushing in and pulling out took the most current. '
          '145&nbsp;of&nbsp;146 pushes landed <b>within 4&nbsp;mm</b> of&nbsp;the&nbsp;target.</p>')
TEXT_B = ('<p class="trial" style="left:33.7in;top:27.55in;width:12.57in">The <b>auger</b> is our doser’s printed screw. '
          '145&nbsp;of&nbsp;146 pushes landed <b>within 4&nbsp;mm</b> of&nbsp;the&nbsp;target.</p>')
PANEL = HEADING + "\n" + BODY + TEXT_A + "\n"
PANEL_B = HEADING + "\n" + BODY + TEXT_B + "\n"

START, END = "<!-- ===================== BOTTOM RIGHT ===================== -->", "<!-- ===================== FOOTER ===================== -->"


def swap(html: str, panel: str) -> str:
    a, b = html.index(START), html.index(END)
    note = ("<!-- Mockup (PR #83, poster-20261211/mockup.py): the long cycle test, session 3, 11 Dec 2026, "
            "in place of the 20-minute loop. -->\n")
    html = html[:a] + START + "\n" + note + panel + "\n" + html[b:]
    return html.replace("</style>", CSS + "</style>", 1)


def crop(pdf: Path, out: Path, dpi=150):
    """The bottom-right panel, heading included, from a poster PDF (layout inches x 5/9 = page inches)."""
    import pymupdf

    s = 5 / 9 * 72
    page = pymupdf.open(pdf)[0]
    clip = pymupdf.Rect(32.95 * s, 16.6 * s, 47.0 * s, 30.0 * s)
    page.get_pixmap(dpi=dpi, clip=clip).save(out)


def side_by_side(left: Path, right: Path, out: Path, titles):
    from PIL import Image, ImageDraw, ImageFont

    a, b = Image.open(left).convert("RGB"), Image.open(right).convert("RGB")
    pad, head = 30, 80
    sheet = Image.new("RGB", (a.width + b.width + 3 * pad, max(a.height, b.height) + head + pad), "white")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 40)
    except OSError:
        font = ImageFont.load_default()
    for x, im, title in ((pad, a, titles[0]), (2 * pad + a.width, b, titles[1])):
        d.text((x, 20), title, fill="black", font=font)
        sheet.paste(im, (x, head))
        d.rectangle((x - 1, head - 1, x + im.width, head + im.height), outline="#999999", width=2)
    sheet.save(out, optimize=True)


def shrink(src: Path, out: Path, width=1600):
    from PIL import Image

    im = Image.open(src).convert("RGB")
    im.resize((width, round(im.height * width / im.width)), Image.LANCZOS).save(out, quality=90, optimize=True)


def main():
    chart = HERE / "round_trip_current.svg"
    if not chart.exists():
        sys.exit("run current_chart.py first")
    subprocess.run(["git", "fetch", "-q", "origin", POSTER_BRANCH], cwd=REPO, check=False)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        tar = subprocess.run(["git", "archive", POSTER_COMMIT, FOLDER], cwd=REPO, check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=tar, check=True)
        bp = tmp / FOLDER / "betterposter"
        before = tmp / "before"
        before.mkdir()
        shutil.copy(bp / "poster.pdf", before / "poster.pdf")
        (bp / "poster.html").write_text(swap((bp / "poster.html").read_text(), PANEL))
        (bp / "poster-b.html").write_text(swap((bp / "poster-b.html").read_text(), PANEL_B))
        shutil.copy(chart, bp / "figures" / "round-trip-current.svg")
        build = subprocess.run([sys.executable, "build.py"], cwd=bp, capture_output=True, text=True)
        print(build.stdout + build.stderr)
        crop(before / "poster.pdf", tmp / "before.png")
        crop(bp / "poster.pdf", tmp / "after_a.png")
        crop(bp / "poster-b.pdf", HERE / "panel_b.png")
        side_by_side(tmp / "before.png", tmp / "after_a.png", HERE / "panel_before_after.png",
                     ("Now: the 20-minute loop (session 2)", "Mockup: the 3-hour run (session 3)"))
        shrink(bp / "poster.png", HERE / "poster_a.jpg")
        shrink(bp / "poster-b.png", HERE / "poster_b.jpg")
        if build.returncode:
            sys.exit("the poster's checks failed (above)")
    print("panel_before_after.png, panel_b.png, poster_a.jpg and poster_b.jpg written")


if __name__ == "__main__":
    main()
