#!/usr/bin/env python3
"""Build the robot-arm poster: charts and QR codes, then the PDF, a preview and layout checks.

    pip install -r requirements.txt
    python build.py              # figures/*.svg, poster.pdf, poster-preview.png, checks
    python build.py --figures    # only redraw figures/*.svg

Text, layout and colours live in poster.html. The chart data and QR links live in the
CONFIG block below. The build fails (exit code 1) if text runs out of a card, an image or
the font doesn't load, or a QR code doesn't scan back to its link.
"""
from __future__ import annotations

import argparse
import csv
import functools
import http.server
import shutil
import sys
import tempfile
import threading
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
FIGURES = HERE / "figures"
FONTS = HERE / "fonts"
PDF = HERE / "poster.pdf"
PREVIEW = HERE / "poster-preview.png"

# ============================================================ CONFIG
PAGE_W_IN, PAGE_H_IN = 48, 36

# QR codes: file in figures/ -> link. poster.html's footer shows the files.
QR_CODES = {
    # This repo's project page: docs/index.html (#96, PR #97), deployed by .github/workflows/pages.yml
    "qr-project-page.svg": "https://vertical-cloud-lab.github.io/robot-arms/",
    # Highlight of the first auger runs and the teleop retry, 3 Dec 2026 (PR #83), public on the
    # BYU Vertical Cloud Lab channel. Swap in another video here if you prefer.
    "qr-video.svg": "https://youtu.be/SLOu14lP1x4",
}

# Reliability chart. Series model: a run of N independent actions finishes with no human help
# with probability p**N (NIST/SEMATECH e-Handbook, section 8.1.8.2).
N_ACTIONS = 50
HIGHLIGHTS = [  # (per-action success, label offset x and y in points, label alignment)
    (0.95, 9.3, 76.2, "left"),
    (0.98, 13.3, -28, "left"),
    (0.99, 10.1, -25, "left"),
    (0.999, -22, 0, "right"),
]

# Auger trials (PR #83): one row per trial in data/auger-trials.csv
AUGER_CSV = HERE / "data" / "auger-trials.csv"
AUGER_SPOTS = ["Spot 1", "Spot 2", "Spot 3"]
TRIALS_PER_SPOT = 30
GRADES = [  # grade letter, legend label, colour
    ("A", "A placed", "#1758ac"),
    ("B", "B picked", "#519ced"),
    ("C", "C found", "#9ec8f8"),
    ("D", "D not found", "#d9d9d9"),
    ("F", "F failed", "#a6a6a6"),
]

# colours shared with poster.html
INK, MUTED, GRID, SPINE = "#1f1f1f", "#5f5f5f", "#d9d9d9", "#5f5f5f"
BLUE, ORANGE, PLACEHOLDER_GREY = "#257ddf", "#f37231", "#b8b8b8"
# ============================================================ END CONFIG


# ------------------------------------------------------------ fonts for matplotlib
@functools.cache
def inter(weight: int = 400, italic: bool = False) -> str:
    """The bundled static Inter for this weight, converted from WOFF2 to TTF for matplotlib and
    cached in the temp directory."""
    from fontTools.ttLib import TTFont

    name = {(400, False): "Inter-Regular", (400, True): "Inter-Italic", (700, False): "Inter-Bold"}[weight, italic]
    src = FONTS / f"{name}.woff2"
    cache = Path(tempfile.gettempdir()) / "poster-inter"
    cache.mkdir(exist_ok=True)
    out = cache / f"{name}-{src.stat().st_size}.ttf"
    if not out.exists():
        font = TTFont(src)
        font.flavor = None
        font.save(out)
    return str(out)


def font(size: float, weight: int = 400):
    from matplotlib.font_manager import FontProperties

    return FontProperties(fname=inter(weight), size=size)


def new_figure(width_in: float, height_in: float):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    plt.rcParams.update({"svg.fonttype": "path", "svg.hashsalt": "poster"})
    return plt.figure(figsize=(width_in, height_in))


def axes_box(fig, left, top, right, bottom):
    """Add axes whose plot area spans these figure coordinates, in inches from the top-left."""
    w, h = fig.get_size_inches()
    return fig.add_axes([left / w, 1 - bottom / h, (right - left) / w, (bottom - top) / h])


def style_axes(ax, tick_size):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(SPINE)
        ax.spines[side].set_linewidth(1.8)
    ax.tick_params(colors=SPINE, width=1.8, length=8.5, labelcolor=MUTED)
    for label in ax.get_xticklabels() + ax.get_yticklabels():
        label.set_fontproperties(font(tick_size))


def save(fig, name):
    fig.savefig(FIGURES / name, transparent=True, metadata={"Date": None})
    import matplotlib.pyplot as plt

    plt.close(fig)


# ------------------------------------------------------------ figures
def reliability_chart():
    import numpy as np

    W, H = 10.12, 6.25  # the size it prints at; poster.html sets the same size
    fig = new_figure(W, H)
    ax = axes_box(fig, left=2.48, top=0.60, right=8.86, bottom=4.88)
    p = np.linspace(0.95, 1.0, 500)
    ax.plot(p * 100, p**N_ACTIONS * 100, color=BLUE, lw=5.5, solid_capstyle="round", clip_on=False, zorder=3)
    for q, dx, dy, ha in HIGHLIGHTS:
        y = q**N_ACTIONS * 100
        ax.plot([q * 100], [y], "o", ms=15, color=BLUE, mec="none", clip_on=False, zorder=4)
        ax.annotate(f"{q * 100:g}% → {y:.0f}%", (q * 100, y), xytext=(dx, dy), textcoords="offset points",
                    ha=ha, va="center", fontproperties=font(28, 700), color=INK)
    ax.set_xlim(95, 100)
    ax.set_ylim(0, 100)
    ax.set_xticks(range(95, 101), [f"{v}%" for v in range(95, 101)])
    ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.grid(axis="y", color=GRID, lw=1.4)
    ax.set_axisbelow(True)
    style_axes(ax, tick_size=26.3)
    fig.text(0.904 / W, 1 - 2.746 / H, f"{N_ACTIONS}-action runs that finish\nwith no human help", rotation=90,
             ha="center", va="center", multialignment="center", linespacing=1.25, fontproperties=font(27.6), color=INK)
    fig.text(5.672 / W, 1 - 5.906 / H, "Success rate of each robot action", ha="center", va="baseline",
             fontproperties=font(27.8), color=INK)
    save(fig, "reliability.svg")


def read_auger_trials():
    with AUGER_CSV.open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("grade") or "").strip()]
    counts = {spot: Counter() for spot in AUGER_SPOTS}
    for r in rows:
        spot, grade = r["spot"].strip(), r["grade"].strip().upper()
        if spot not in counts or grade not in {g for g, _, _ in GRADES}:
            sys.exit(f"{AUGER_CSV.name}: unexpected spot or grade in {r}")
        counts[spot][grade] += 1
    return rows, counts


def auger_chart():
    from matplotlib.patches import Rectangle

    rows, counts = read_auger_trials()
    W, H = 10.12, 4.9
    fig = new_figure(W, H)
    ax = axes_box(fig, left=1.47, top=0.21, right=7.07, bottom=4.18)
    bar_w = 0.64
    pad = 0.05 * (len(AUGER_SPOTS) - 1 + bar_w)  # matplotlib's default 5% margin around the bars
    ax.set_xlim(-bar_w / 2 - pad, len(AUGER_SPOTS) - 1 + bar_w / 2 + pad)
    ax.set_ylim(0, TRIALS_PER_SPOT * 1.2)
    ax.set_yticks(range(0, TRIALS_PER_SPOT + 1, 10))
    ax.set_xticks(range(len(AUGER_SPOTS)), AUGER_SPOTS)
    if not rows:  # placeholder until the trials are logged
        for i in range(len(AUGER_SPOTS)):
            ax.add_patch(Rectangle((i - bar_w / 2, 0), bar_w, TRIALS_PER_SPOT, fill=False, ec=PLACEHOLDER_GREY,
                                   lw=2.6, ls=(0, (4, 3))))
            ax.text(i, TRIALS_PER_SPOT / 2, "?", ha="center", va="center", fontproperties=font(59.5, 700),
                    color=PLACEHOLDER_GREY)
        ax.text(0, 1.0, "PLACEHOLDER: trials start this week", transform=ax.transAxes, ha="left", va="top",
                fontproperties=font(24, 700), color=ORANGE)
    else:
        bottom = [0] * len(AUGER_SPOTS)
        for grade, _, colour in GRADES:
            heights = [counts[s][grade] for s in AUGER_SPOTS]
            ax.bar(range(len(AUGER_SPOTS)), heights, bar_w, bottom=bottom, color=colour, ec="white", lw=1.5)
            bottom = [b + h for b, h in zip(bottom, heights)]
        for i, total in enumerate(bottom):
            ax.text(i, total + 0.6, f"n = {total}", ha="center", va="bottom", fontproperties=font(21), color=MUTED)
    style_axes(ax, tick_size=26.3)
    for label in ax.get_xticklabels():
        label.set_fontproperties(font(28))
    fig.text(0.57 / W, 1 - 2.206 / H, f"Trials (of {TRIALS_PER_SPOT})", rotation=90, ha="center", va="center",
             fontproperties=font(25.9), color=INK)
    # legend, drawn by hand so it sits where the draft had it
    for k, (_, label, colour) in enumerate(GRADES):
        top = 1.046 + 0.52 * k
        fig.patches.append(Rectangle((7.34 / W, 1 - (top + 0.288) / H), 0.336 / W, 0.288 / H, color=colour,
                                     transform=fig.transFigure, figure=fig))
        fig.text(7.932 / W, 1 - (top + 0.12) / H, label, ha="left", va="center", fontproperties=font(21.9),
                 color=INK)
    save(fig, "auger-trials.svg")


def qr_codes():
    import segno

    for name, url in QR_CODES.items():
        qr = segno.make(url, error="q", micro=False)
        qr.save(FIGURES / name, kind="svg", border=0, dark="#111111", light=None, xmldecl=False, omitsize=True)
        # a PNG with the standard 4-module quiet zone, for slides or tools that don't take SVG
        qr.save(FIGURES / Path(name).with_suffix(".png").name, kind="png", border=4, scale=30, dark="black", light="white")
        print(f"  {name}: version {qr.version}, error level {qr.error}, {qr.symbol_size(border=0)[0]} modules -> {url}")


def figures():
    FIGURES.mkdir(exist_ok=True)
    reliability_chart()
    auger_chart()
    qr_codes()
    print(f"figures written to {FIGURES.relative_to(HERE)}/")


# ------------------------------------------------------------ render
LAYOUT_CHECK = r"""
() => {
  const IN = 96, problems = [], cards = [];
  const boxes = [...document.querySelectorAll('.card')].map(el => [el, el.id]);
  boxes.push([document.querySelector('.footer'), 'footer']);
  for (const [box, id] of boxes) {
    const cs = getComputedStyle(box), r = box.getBoundingClientRect();
    const lim = {top: r.top + parseFloat(cs.paddingTop), bottom: r.bottom - parseFloat(cs.paddingBottom),
                 left: r.left + parseFloat(cs.paddingLeft), right: r.right - parseFloat(cs.paddingRight)};
    let lowest = lim.top;
    for (const el of box.querySelectorAll('*')) {
      const b = el.getBoundingClientRect();
      if (!b.width && !b.height) continue;
      if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue;
      lowest = Math.max(lowest, b.bottom);
      const over = Math.max(b.right - lim.right, lim.left - b.left);
      if (over > 1) problems.push(`${id}: <${el.tagName.toLowerCase()}> "${el.textContent.trim().slice(0, 40)}" sticks out sideways by ${(over / IN).toFixed(2)} in`);
      if (b.bottom > lim.bottom + 1) problems.push(`${id}: <${el.tagName.toLowerCase()}> "${el.textContent.trim().slice(0, 40)}" runs ${((b.bottom - lim.bottom) / IN).toFixed(2)} in past the bottom`);
    }
    cards.push({id, spare_in: +((lim.bottom - lowest) / IN).toFixed(2)});
  }
  for (const el of document.querySelectorAll('.step, .qr, .sq')) {
    if (el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1)
      problems.push(`text overflows its box: "${el.textContent.trim().slice(0, 40)}"`);
  }
  const de = document.documentElement;
  if (de.scrollWidth > 48 * IN + 1 || de.scrollHeight > 36 * IN + 1)
    problems.push(`content is ${(de.scrollWidth / IN).toFixed(2)} x ${(de.scrollHeight / IN).toFixed(2)} in, bigger than the page`);
  for (const img of document.images)
    if (!img.complete || !img.naturalWidth) problems.push(`image did not load: ${img.getAttribute('src')}`);
  const inter = [...document.fonts].filter(f => f.family.replace(/"/g, '') === 'Inter');
  if (!inter.length || inter.some(f => f.status !== 'loaded')) problems.push('the Inter font did not load');
  const qrs = [...document.querySelectorAll('.qr.code img')].map(img => {
    const b = img.getBoundingClientRect();
    return {src: img.getAttribute('src'), x: b.left / IN, y: b.top / IN, w: b.width / IN, h: b.height / IN};
  });
  return {problems, cards, qrs};
}
"""


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def _launch(pw):
    """Playwright's own Chromium if installed, else an installed Chrome/Chromium/Edge."""
    errors = []
    for kwargs in ({}, {"channel": "chrome"}, {"channel": "msedge"}):
        try:
            return pw.chromium.launch(**kwargs)
        except Exception as e:  # noqa: BLE001
            errors.append(str(e).splitlines()[0])
    for exe in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        if path := shutil.which(exe):
            return pw.chromium.launch(executable_path=path)
    sys.exit("No browser found. Run `playwright install chromium`.\n" + "\n".join(errors))


def render():
    from playwright.sync_api import sync_playwright

    # serve the folder over HTTP: Chrome won't always load fonts from file:// URLs
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_QuietHandler, directory=str(HERE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = _launch(pw)
            page = browser.new_page(viewport={"width": PAGE_W_IN * 96, "height": PAGE_H_IN * 96})
            page.on("pageerror", lambda e: errors.append(f"page error: {e}"))
            page.on("requestfailed", lambda r: errors.append(f"failed to load {r.url}"))
            page.on("response", lambda r: r.status >= 400 and errors.append(f"HTTP {r.status} for {r.url}"))
            page.emulate_media(media="print")
            page.goto(f"http://127.0.0.1:{server.server_port}/poster.html", wait_until="networkidle")
            page.evaluate("document.fonts.ready.then(() => true)")
            report = page.evaluate(LAYOUT_CHECK)
            page.pdf(path=str(PDF), width=f"{PAGE_W_IN}in", height=f"{PAGE_H_IN}in", print_background=True,
                     prefer_css_page_size=True, margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
            browser.close()
    finally:
        server.shutdown()
    report["problems"] = errors + report["problems"]
    return report


def drop_timestamps():
    """Clear Chrome's creation and modification dates, so rebuilding an unchanged poster
    leaves poster.pdf byte-for-byte the same (no spurious git diffs)."""
    import pymupdf

    doc = pymupdf.open(PDF)
    meta = doc.metadata
    meta.update(creationDate="", modDate="", creator="poster.html, rendered by build.py in headless Chrome")
    doc.set_metadata(meta)
    tmp = PDF.with_name(PDF.stem + ".tmp.pdf")
    doc.save(tmp, garbage=1, deflate=True, no_new_id=True)
    doc.close()
    tmp.replace(PDF)


def check_pdf(report):
    import pymupdf

    problems = []
    doc = pymupdf.open(PDF)
    page = doc[0]
    if doc.page_count != 1:
        problems.append(f"{PDF.name} has {doc.page_count} pages, expected 1")
    w, h = page.rect.width / 72, page.rect.height / 72
    if abs(w - PAGE_W_IN) > 0.01 or abs(h - PAGE_H_IN) > 0.01:
        problems.append(f"{PDF.name} is {w:.2f} x {h:.2f} in, expected {PAGE_W_IN} x {PAGE_H_IN}")
    page.get_pixmap(dpi=40).save(PREVIEW)
    # every QR code must scan back to its link (needs opencv-python-headless)
    try:
        import cv2
        import numpy as np
    except ImportError:
        print("  (skipping the QR scan check: pip install opencv-python-headless)")
        return problems
    links = {f"figures/{name}": url for name, url in QR_CODES.items()}
    for qr in report["qrs"]:
        pad = 0.3
        clip = pymupdf.Rect((qr["x"] - pad) * 72, (qr["y"] - pad) * 72, (qr["x"] + qr["w"] + pad) * 72,
                            (qr["y"] + qr["h"] + pad) * 72)
        pix = page.get_pixmap(dpi=150, clip=clip)
        img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(cv2.cvtColor(img[:, :, :3], cv2.COLOR_RGB2GRAY))
        want = links.get(qr["src"])
        if text != want:
            problems.append(f"QR code {qr['src']} scans as {text!r}, expected {want!r}")
        else:
            print(f"  QR code {qr['src']} scans as {text}")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--figures", action="store_true", help="only redraw figures/*.svg")
    args = ap.parse_args()
    figures()
    if args.figures:
        return
    report = render()
    drop_timestamps()
    problems = report["problems"] + check_pdf(report)
    print(f"{PDF.name} and {PREVIEW.name} written")
    for card in report["cards"]:
        print(f"  {card['id']:12s} spare height {card['spare_in']:+.2f} in")
    if problems:
        print("PROBLEMS:\n  " + "\n  ".join(problems))
        sys.exit(1)
    print("checks passed")


if __name__ == "__main__":
    main()
