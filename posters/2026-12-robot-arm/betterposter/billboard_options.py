#!/usr/bin/env python3
"""Set each candidate billboard in the plum column, at its printed size, side by side.

    python billboard_options.py      # -> billboard-options.png

Each panel is the poster's plum column (20.37 in wide) with the billboard at 125 pt, so the
line breaks and the number of lines are what the poster would get. To use one, copy its
markup into the <h1 class="bill"> in poster.html.
"""
from __future__ import annotations

import functools
import http.server
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "billboard-options.png"

# <strong> = the subject (black weight); class="tw" = the twist (yellow); &nbsp; keeps words together
OPTIONS = [
    'A <strong class="nw">$3k robot arm</strong>, programmed by&nbsp;AI and guided by&nbsp;cameras, can&nbsp;take&nbsp;over <strong class="tw nw">repetitive lab tasks</strong>',
    'Self-driving labs don’t need a <strong class="nw">$35k robot arm</strong>: a&nbsp;$3k arm coached by&nbsp;AI can&nbsp;do <strong class="tw">the&nbsp;busywork</strong>',
    'We teach a <strong class="nw">$3k robot arm</strong> lab chores <strong class="tw">in&nbsp;plain words</strong>, and&nbsp;cameras check its&nbsp;work',
    'A <strong class="nw">$3k robot arm</strong> could do the lab work that self-driving labs <strong class="tw">buy $35k&nbsp;arms&nbsp;for</strong>',
    'A <strong class="nw">$3k robot arm</strong> could take over repetitive lab tasks, so <strong class="tw">researchers can go&nbsp;home at&nbsp;night</strong>',
    '<strong>Lab robots don’t have to cost&nbsp;$35k</strong>: with AI and cameras, a&nbsp;$3k&nbsp;arm can&nbsp;learn <strong class="tw">repetitive lab tasks</strong>',
    'A <strong class="nw">$3k arm</strong>, an AI&nbsp;agent and three&nbsp;cameras: <strong class="tw">a lab assistant any lab can&nbsp;afford</strong>',
    'Our <strong class="nw">$3k robot arm</strong> takes requests in plain English and <strong class="tw">checks its own work</strong> with&nbsp;cameras',
]

PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face { font-family: "PosterSans"; font-weight: 400; src: url("../fonts/PosterSans-Regular.woff2") format("woff2"); }
@font-face { font-family: "PosterSans"; font-weight: 900; src: url("../fonts/PosterSans-Black.woff2") format("woff2"); }
html, body { margin: 0; background: #fff; }
.grid { display: grid; grid-template-columns: repeat(4, 20.37in); gap: 0.6in; padding: 0.6in; width: max-content; }
.col { position: relative; width: 20.37in; height: 15.2in; background: #31092d; }
.n { position: absolute; left: 1.42in; top: 0.55in; font: 700 40pt "PosterSans", sans-serif; color: #fbe2a3; }
.bill { position: absolute; left: 1.42in; top: 1.6in; width: 18.4in; margin: 0;
        font: 400 125pt/1.13 "PosterSans", sans-serif; color: #fff; }
.bill strong { font-weight: 900; }
.bill .tw { color: #fbe2a3; }
.bill .nw { white-space: nowrap; }
</style></head><body><div class="grid">
""" + "".join(f'<div class="col"><span class="n">{i}</span><h1 class="bill">{o}</h1></div>\n' for i, o in enumerate(OPTIONS, 1)) + "</div></body></html>"


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    from playwright.sync_api import sync_playwright

    page_file = HERE / "_billboard_options.html"
    page_file.write_text(PAGE)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(HERE.parent)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            width_px = int((4 * 20.37 + 5 * 0.6) * 96)
            page = browser.new_page(viewport={"width": width_px, "height": 800}, device_scale_factor=2400 / width_px)
            page.goto(f"http://127.0.0.1:{server.server_port}/{HERE.name}/{page_file.name}", wait_until="networkidle")
            page.evaluate("document.fonts.ready.then(() => true)")
            page.screenshot(path=str(OUT), full_page=True)
            browser.close()
    finally:
        server.shutdown()
        page_file.unlink(missing_ok=True)
    print(f"{OUT.name} written ({len(OPTIONS)} options)")


if __name__ == "__main__":
    main()
