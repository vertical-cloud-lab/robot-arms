#!/usr/bin/env python3
"""Build the #betterposter version of the robot-arm poster: QR code, PDF, preview and checks.

    pip install -r ../requirements.txt
    python build.py              # figures/qr-livestream.svg, the posters' PDFs and previews, the comparisons, checks

There are four posters (PR #102, 11 Dec 2026): poster.html (A); poster-b.html (B), the comparison
poster Chris asked for; poster-c.html (C), B with "$3k" back in the billboard and the long cycle
test (PR #83's session 3) in the bottom right, his second comparison; and poster-d.html (D), C with
three photos of one round trip in place of the motor-current chart and the print removal without its
dashed line, his third. Each builds to its own PDF and preview (poster.pdf / poster.png,
poster-b.pdf / poster-b.png and so on), with the same checks. comparison.png sets all four side by
side, comparison-b-c.png B and C, and comparison-c-d.png C and D.

Text, layout and colours live in poster.html; photos are cropped by make_images.py and the
digital-twin render comes from twin/render_front.py (see README.md). The page is HIYER's slide,
26.7 x 20 in; poster.html lays the poster out at 48.06 x 36 in and shrinks it by 5/9 onto it.
Chrome rounds a PDF's paper to whole millimetres (26.7 in = 678.18 mm comes out 678 mm, 26.693 in),
so the build sets each PDF's page to exactly 26.7 x 20 in afterwards; the 0.007 in that adds on the
right is the poster's white margin.
The build fails (exit 1) if an image or the font doesn't load, an emoji doesn't draw in colour,
text spills out of its box or off the page or runs into other text or a picture, any live text is
under HIYER's 21 pt on the page (37.8 pt in the layout, 31.5 pt on the 40 x 30 in board; no
exceptions, picture credits included), a PDF isn't exactly one 26.7 x 20 in page or has any text
under 21 pt (measured again in the PDF itself, as printed), or a QR code doesn't scan back to its
link. Lettering inside photos and logos is part of the picture, so neither check can see it: see
README.md for what there is.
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
# source -> its title on the comparison sheets
POSTERS = {"poster.html": "A: poster.html",
           "poster-b.html": "B: poster-b.html, with Chris’s edits",
           "poster-c.html": "C: poster-c.html, B with “$3k” and the 3-hour run",
           "poster-d.html": "D: poster-d.html, C with three photos for the chart"}
# comparison sheet -> the posters on it, left to right
COMPARISONS = {"comparison.png": ["poster.html", "poster-b.html", "poster-c.html", "poster-d.html"],
               "comparison-b-c.png": ["poster-b.html", "poster-c.html"],
               "comparison-c-d.png": ["poster-c.html", "poster-d.html"]}
PAGE_W_IN, PAGE_H_IN = 26.7, 20        # HIYER's slide; their board is this at 150 %, 40 x 30 in
SCALE = 5 / 9                           # poster.html's layout (48.06 x 36 in) -> the page
BOARD = 1.5                             # the page -> HIYER's 40 x 30 in board
MIN_PAGE_PT = 21                        # HIYER's template: text "roughly 21 pt font or larger", on this page
MIN_PT = MIN_PAGE_PT / SCALE            # the same in poster.html's layout: 37.8 pt

# QR codes this folder makes: file in figures/ -> link
QR_CODES = {
    # The front camera's (mpzy's) live-stream playlist on BYU VCL Hardware Streams (#61): each
    # broadcast gets a new link, but the playlist's stays the same.
    "qr-livestream.svg": "https://www.youtube.com/playlist?list=PLEplFHLNPMWo",
}
# QR codes the poster borrows from ../build.py: path relative to poster.html -> link
BORROWED_QR = {
    # the project page, which has the videos (Sterling, 11 Dec 2026)
    "../figures/qr-project-page.svg": "https://vertical-cloud-lab.github.io/robot-arms/",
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
([W, H, MIN_PT, SCALE]) => {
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
  // text must not run into another element's text or picture (cards, the plum column and the
  // camera lines are drawn under or over things on purpose)
  const parts = [...page.children].filter(el => !el.matches('.card, .plum, svg.overlay'));
  const textRects = el => {
    const out = [], w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      if (!w.currentNode.textContent.trim()) continue;
      const r = document.createRange(); r.selectNodeContents(w.currentNode);
      for (const b of r.getClientRects()) if (b.width && b.height) out.push(b);
    }
    return out;
  };
  const picRects = el => (el.matches('img, figure, svg') ? [el] : [...el.querySelectorAll('img, figure, svg')])
    .map(e => e.getBoundingClientRect());
  const meet = (a, b) => a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1;
  const rects = parts.map(el => ({text: textRects(el), pics: picRects(el)}));
  parts.forEach((el, i) => {
    const r = el.getBoundingClientRect();
    if (rects[i].text.some(a => a.left < r.left - 2 || a.right > r.right + 2))
      problems.push(`a line of "${el.textContent.trim().slice(0, 40)}" runs past its box's sides`);
  });
  for (let i = 0; i < parts.length; i++)
    for (let j = 0; j < parts.length; j++) {
      if (i === j) continue;
      const other = (j > i ? rects[j].text : []).concat(rects[j].pics);
      if (rects[i].text.some(a => other.some(b => meet(a, b))))
        problems.push(`text runs into another element: "${parts[i].textContent.trim().slice(0, 40)}" and "${(parts[j].textContent.trim() || parts[j].getAttribute('alt') || parts[j].tagName).slice(0, 40)}"`);
    }
  let smallest = 999;
  const walker = document.createTreeWalker(page, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const n = walker.currentNode;
    if (!n.textContent.trim()) continue;
    const el = n.parentElement;
    if (el.closest('svg')) continue;
    const pt = parseFloat(getComputedStyle(el).fontSize) * 72 / 96;
    smallest = Math.min(smallest, pt);
    if (pt < MIN_PT - 0.01)
      problems.push(`${(pt * SCALE).toFixed(1)} pt on the page (${pt.toFixed(1)} pt in the layout): "${n.textContent.trim().slice(0, 40)}"`);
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


def render(html, pdf):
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
            page.goto(f"http://127.0.0.1:{server.server_port}/{HERE.name}/{html}", wait_until="networkidle")
            page.evaluate("document.fonts.ready.then(() => true)")
            report = page.evaluate(CHECK, [PAGE_W_IN, PAGE_H_IN, MIN_PT, SCALE])
            page.pdf(path=str(pdf), width=f"{PAGE_W_IN}in", height=f"{PAGE_H_IN}in", print_background=True,
                     prefer_css_page_size=True, margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
            browser.close()
    finally:
        server.shutdown()
    report["problems"] = errors + report["problems"]
    return report


def finish_pdf(report, PDF, PREVIEW):
    """Drop Chrome's timestamps (so an unchanged poster rebuilds byte for byte), set the page to
    exactly 26.7 x 20 in, write the preview, measure the PDF's text and scan every QR code back out
    of it. Returns the problems found and the PDF's smallest text in points on the page."""
    import cv2
    import numpy as np
    import pymupdf

    doc = pymupdf.open(PDF)
    meta = doc.metadata
    meta.update(creationDate="", modDate="", creator="poster.html, rendered by build.py in headless Chrome")
    doc.set_metadata(meta)
    # Chrome's page is 678 x 508 mm (26.693 x 20 in); the poster's top left stays where it is
    for page in doc:
        page.set_mediabox(pymupdf.Rect(0, 0, PAGE_W_IN * 72, PAGE_H_IN * 72))
    tmp = PDF.with_name(PDF.stem + ".tmp.pdf")
    doc.save(tmp, garbage=1, deflate=True, no_new_id=True)
    doc.close()
    tmp.replace(PDF)

    problems = []
    doc = pymupdf.open(PDF)
    page = doc[0]
    w, h = page.rect.width / 72, page.rect.height / 72
    if doc.page_count != 1 or abs(w - PAGE_W_IN) > 0.001 or abs(h - PAGE_H_IN) > 0.001:
        problems.append(f"{PDF.name}: {doc.page_count} page(s), {w:.3f} x {h:.3f} in")
    # the text again, as the PDF has it: each span's size on the page, whatever scaled it there
    spans = [(s["size"], s["text"].strip()) for b in page.get_text("dict")["blocks"] if b["type"] == 0
             for line in b["lines"] for s in line["spans"] if s["text"].strip()]
    for size, text in spans:
        if size < MIN_PAGE_PT - 0.01:
            problems.append(f"{PDF.name}: text at {size:.2f} pt in the PDF: {text[:40]!r}")
    if not spans:
        problems.append(f"{PDF.name}: no text found in the PDF")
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
    return problems, min((s for s, _ in spans), default=0)


def comparison(previews, out):
    """The posters' previews side by side, each under its name, for choosing between them."""
    from PIL import Image, ImageDraw, ImageFont

    ims = [Image.open(p).convert("RGB") for _, p in previews]
    w, h = 1600, round(ims[0].height * 1600 / ims[0].width)
    pad, head = 40, 90
    sheet = Image.new("RGB", (len(ims) * (w + pad) + pad, h + head + pad), "white")
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(str(ROOT / "fonts" / "PosterSans-Bold.woff2"), 48)
    except OSError:
        font = ImageFont.load_default()
    for k, ((title, _), im) in enumerate(zip(previews, ims)):
        x = pad + k * (w + pad)
        d.text((x, 22), title, fill="black", font=font)
        sheet.paste(im.resize((w, h), Image.LANCZOS), (x, head))
        d.rectangle((x - 1, head - 1, x + w, head + h), outline="#999999", width=2)
    sheet.save(out, optimize=True)
    print(f"{out.name} written")


def main():
    qr_codes()
    problems, previews = [], {}
    for html, name in POSTERS.items():
        pdf, preview = HERE / Path(html).with_suffix(".pdf").name, HERE / Path(html).with_suffix(".png").name
        report = render(html, pdf)
        found, in_pdf = finish_pdf(report, pdf, preview)
        problems += [f"{html}: {p}" for p in report["problems"] + found]
        s = report["smallest"]
        print(f"{pdf.name} ({PAGE_W_IN} x {PAGE_H_IN} in) and {preview.name} written; smallest live text "
              f"{s * SCALE:.1f} pt on the page (HIYER's floor: {MIN_PAGE_PT} pt) = {s:.1f} pt in the layout "
              f"= {s * SCALE * BOARD:.1f} pt at 40 x 30 in; smallest text in the PDF {in_pdf:.2f} pt")
        previews[html] = (name, preview)
    for out, htmls in COMPARISONS.items():
        comparison([previews[h] for h in htmls], HERE / out)
    if problems:
        print("PROBLEMS:\n  " + "\n  ".join(problems))
        sys.exit(1)
    print("checks passed")


if __name__ == "__main__":
    main()
