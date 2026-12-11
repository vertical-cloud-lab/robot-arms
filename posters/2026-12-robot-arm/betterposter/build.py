#!/usr/bin/env python3
"""Build the #betterposter version of the robot-arm poster: QR code, PDF, preview and checks.

    pip install -r ../requirements.txt
    python build.py              # figures/qr-livestream.svg, poster.pdf, poster.png, checks

Text, layout and colours live in poster.html; photos are cropped by make_images.py and the
digital-twin render comes from twin/render_front.py (see README.md). The page is HIYER's slide,
26.7 x 20 in; poster.html lays the poster out at 48.06 x 36 in and shrinks it by 5/9 onto it.
The build fails (exit 1) if an image or the font doesn't load, an emoji doesn't draw in colour,
text spills out of its box or off the page, live text is smaller than 30 pt in the layout (16.7 pt
on the page, 25 pt on HIYER's 40 x 30 in board; picture credits excepted), or a QR code doesn't
scan back to its link.
"""
from __future__ import annotations

import functools
import http.server
import sys
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # served over HTTP, so ../fonts and ../images resolve
FIGURES = HERE / "figures"
PDF = HERE / "poster.pdf"
PREVIEW = HERE / "poster.png"
PAGE_W_IN, PAGE_H_IN = 26.7, 20        # HIYER's slide; their board is this at 150 %, 40 x 30 in
SCALE = 5 / 9                           # poster.html's layout (48.06 x 36 in) -> the page
BOARD = 1.5                             # the page -> HIYER's 40 x 30 in board
MIN_PT = 30                             # smallest live text in the layout, as on powder-doser's poster
SMALL_OK = (".credit",)                 # picture credits may be smaller

# QR codes this folder makes: file in figures/ -> link
QR_CODES = {
    # The front camera's (mpzy's) live-stream playlist on BYU VCL Hardware Streams (#61): each
    # broadcast gets a new link, but the playlist's stays the same.
    "qr-livestream.svg": "https://www.youtube.com/playlist?list=PLEplFHLNPMWo",
}
# QR codes the poster borrows from ../build.py: path relative to poster.html -> link
BORROWED_QR = {
    "../figures/qr-video.svg": "https://youtu.be/SLOu14lP1x4",
}


def qr_codes():
    import segno

    FIGURES.mkdir(exist_ok=True)
    for name, url in QR_CODES.items():
        qr = segno.make(url, error="q", micro=False)
        qr.save(FIGURES / name, kind="svg", border=0, dark="#111111", light=None, xmldecl=False, omitsize=True)
        qr.save(FIGURES / Path(name).with_suffix(".png").name, kind="png", border=4, scale=30, dark="black", light="white")
        print(f"  {name}: version {qr.version}, error level {qr.error} -> {url}")


CHECK = r"""
([W, H, MIN_PT, SMALL_OK]) => {
  const IN = 96, problems = [], page = document.querySelector('.poster-page');
  const pr = page.getBoundingClientRect();
  for (const el of page.querySelectorAll('*')) {
    const b = el.getBoundingClientRect();
    if (!b.width && !b.height) continue;
    if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue;
    if (b.right > pr.right + 1 || b.bottom > pr.bottom + 1 || b.left < pr.left - 1 || b.top < pr.top - 1)
      problems.push(`<${el.tagName.toLowerCase()}> "${el.textContent.trim().slice(0, 40)}" runs off the page`);
    if (el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1) {
      const cs = getComputedStyle(el);
      // captions, labels and prompt bubbles have a fixed box, so text past it is clipped or spills
      const boxed = el.matches('figcaption, .label, .tag, .prompt');
      if (boxed || (cs.overflow !== 'visible' && el.tagName.toLowerCase() !== 'figure'))
        problems.push(`text overflows its box: "${el.textContent.trim().slice(0, 40)}"`);
    }
  }
  // the absolutely placed text boxes must not spill past their width either
  for (const el of page.querySelectorAll(':scope > p, :scope > div, :scope > h1')) {
    const r = el.getBoundingClientRect();
    for (const c of el.querySelectorAll('*')) {
      const b = c.getBoundingClientRect();
      if (b.width && b.right > r.right + 2) { problems.push(`"${c.textContent.trim().slice(0, 40)}" sticks out of its box by ${((b.right - r.right) / IN).toFixed(2)} in`); break; }
    }
  }
  let smallest = 999;
  const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const n = walker.currentNode;
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (el.closest('svg')) continue;
    const pt = parseFloat(getComputedStyle(el).fontSize) * 72 / 96;
    if (SMALL_OK.some(s => el.closest(s))) continue;
    smallest = Math.min(smallest, pt);
    if (pt < MIN_PT - 0.01) problems.push(`${pt.toFixed(1)} pt text (layout size): "${n.textContent.trim().slice(0, 40)}"`);
  }
  // emoji come from the system's colour emoji font: draw each one and look for its colour (a face is
  // yellow), so a missing font fails here instead of printing an empty box
  for (const el of page.querySelectorAll('.emoji')) {
    const cs = getComputedStyle(el), c = document.createElement('canvas'), ctx = c.getContext('2d');
    c.width = c.height = 160;
    ctx.font = `${cs.fontWeight} 100px ${cs.fontFamily}`;
    ctx.textBaseline = 'top';
    ctx.fillText(el.textContent.trim(), 10, 10);
    const d = ctx.getImageData(0, 0, 160, 160).data;
    let coloured = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 128 && d[i] - d[i + 2] > 80) coloured++;
    if (coloured < 200) problems.push(`emoji "${el.textContent.trim()}" did not draw in colour: install a colour emoji font (Noto Color Emoji on Linux)`);
  }
  for (const img of document.images)
    if (!img.complete || !img.naturalWidth) problems.push(`image did not load: ${img.getAttribute('src')}`);
  const fams = [...document.fonts].filter(f => f.family.replace(/"/g, '') === 'PosterSans');
  if (!fams.some(f => f.status === 'loaded') || fams.some(f => f.status === 'error')) problems.push('the PosterSans font did not load');
  const qrs = [...document.querySelectorAll('img.qr')].map(img => {
    const b = img.getBoundingClientRect();
    return {src: img.getAttribute('src'), x: b.left / IN, y: b.top / IN, w: b.width / IN, h: b.height / IN};
  });
  return {problems, qrs, smallest};
}
"""


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def render():
    from playwright.sync_api import sync_playwright

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(ROOT)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": round(PAGE_W_IN * 96), "height": round(PAGE_H_IN * 96)})
            page.on("pageerror", lambda e: errors.append(f"page error: {e}"))
            page.on("requestfailed", lambda r: errors.append(f"failed to load {r.url}"))
            page.on("response", lambda r: r.status >= 400 and errors.append(f"HTTP {r.status} for {r.url}"))
            page.emulate_media(media="print")
            page.goto(f"http://127.0.0.1:{server.server_port}/{HERE.name}/poster.html", wait_until="networkidle")
            page.evaluate("document.fonts.ready.then(() => true)")
            report = page.evaluate(CHECK, [PAGE_W_IN, PAGE_H_IN, MIN_PT, list(SMALL_OK)])
            page.pdf(path=str(PDF), width=f"{PAGE_W_IN}in", height=f"{PAGE_H_IN}in", print_background=True,
                     prefer_css_page_size=True, margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
            browser.close()
    finally:
        server.shutdown()
    report["problems"] = errors + report["problems"]
    return report


def finish_pdf(report):
    """Drop Chrome's timestamps (so an unchanged poster rebuilds byte for byte), write the
    preview, and scan every QR code back out of the PDF."""
    import cv2
    import numpy as np
    import pymupdf

    doc = pymupdf.open(PDF)
    meta = doc.metadata
    meta.update(creationDate="", modDate="", creator="poster.html, rendered by build.py in headless Chrome")
    doc.set_metadata(meta)
    tmp = PDF.with_name(PDF.stem + ".tmp.pdf")
    doc.save(tmp, garbage=1, deflate=True, no_new_id=True)
    doc.close()
    tmp.replace(PDF)

    problems = []
    doc = pymupdf.open(PDF)
    page = doc[0]
    w, h = page.rect.width / 72, page.rect.height / 72
    if doc.page_count != 1 or abs(w - PAGE_W_IN) > 0.01 or abs(h - PAGE_H_IN) > 0.01:
        problems.append(f"{PDF.name}: {doc.page_count} page(s), {w:.2f} x {h:.2f} in")
    zoom = 2400 / page.rect.width                                  # 2400 px wide
    page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom)).save(PREVIEW)
    links = {f"figures/{k}": v for k, v in QR_CODES.items()} | BORROWED_QR
    for qr in report["qrs"]:
        pad = 0.3
        clip = pymupdf.Rect((qr["x"] - pad) * 72, (qr["y"] - pad) * 72, (qr["x"] + qr["w"] + pad) * 72,
                            (qr["y"] + qr["h"] + pad) * 72)
        pix = page.get_pixmap(dpi=200, clip=clip)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.cvtColor(img[:, :, :3], cv2.COLOR_RGB2GRAY))
        want = links.get(qr["src"])
        if text != want:
            problems.append(f"QR code {qr['src']} scans as {text!r}, expected {want!r}")
        else:
            print(f"  QR code {qr['src']} ({qr['w'] * 2.54:.1f} cm) scans as {text}")
    return problems


def main():
    qr_codes()
    report = render()
    problems = report["problems"] + finish_pdf(report)
    s = report["smallest"]
    print(f"{PDF.name} ({PAGE_W_IN} x {PAGE_H_IN} in) and {PREVIEW.name} written; smallest live text "
          f"{s:.1f} pt in the layout = {s * SCALE:.1f} pt on the page = {s * SCALE * BOARD:.1f} pt at 40 x 30 in")
    if problems:
        print("PROBLEMS:\n  " + "\n  ".join(problems))
        sys.exit(1)
    print("checks passed")


if __name__ == "__main__":
    main()
