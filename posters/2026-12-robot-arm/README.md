# Poster: PiPER robot arm (ME EN 497 HIYER, 15 Dec 2026)

48 × 36 in, landscape. An editable rebuild of the first draft attached to
[issue #311](https://github.com/vertical-cloud-lab/digital-alloy-lab/issues/311). That draft was a
single flattened image, so nothing in it could be edited. This version is HTML and CSS, with the
charts drawn from data, and it reproduces the draft to within about 0.01 in on every block.

![Preview of the poster](poster-preview.png)

| File | What it is |
|---|---|
| `poster.html` | All text, layout and colours. Sizes are in inches and points, so a number is the size it prints at. |
| `build.py` | Draws the charts and QR codes, renders `poster.pdf` with headless Chrome, writes `poster-preview.png`, and checks the layout. Chart data and QR links are in its `CONFIG` block. |
| `data/auger-trials.csv` | Auger-swap trials ([robot-arms PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)), one row per trial. Empty for now, so the chart shows the placeholder. |
| `figures/` | Made by `build.py`: `reliability.svg`, `auger-trials.svg`, and `qr-project-page.svg` (plus a 1350 px `qr-project-page.png` for slides). Don't edit by hand. |
| `images/` | The render and camera frames, unchanged from robot-arms (sources below). |
| `fonts/` | Inter 4.1, regular, italic and bold, SIL Open Font License 1.1 (`fonts/LICENSE.txt`). Static files rather than the variable font, so Chrome embeds them in the PDF as TrueType. For another weight, add its file from the Inter release and an `@font-face` rule. |
| `poster.pdf`, `poster-preview.png` | Build output, committed so the PDF can be downloaded from GitHub. |

## Build

```bash
pip install -r requirements.txt
playwright install chromium     # skip if Chrome, Chromium or Edge is installed
python build.py                 # or: python build.py --figures (charts and QR codes only)
```

The build exits with an error if text runs out of a card or a box, an image or the font doesn't
load, the PDF isn't one 48 × 36 in page, or a QR code doesn't scan back to its link. It prints
the spare height left in each card, which tells you how much room an edit has.

## Common edits

- **Text:** edit `poster.html`, rebuild, and check the spare heights. If a card overflows, trim
  the text or reduce a margin above it.
- **Colours and type sizes:** the variables at the top of the `<style>` block.
- **Images:** replace a file in `images/`. Crops are set in CSS with
  `object-view-box: inset(top right bottom left)`, as percentages of the original image, so a
  crop changes without touching the image.
- **Auger results:** add one row per trial to `data/auger-trials.csv` (`spot` is `Spot 1` to
  `Spot 3`, `grade` is `A`, `B`, `C`, `D` or `F`). The chart switches from the placeholder to
  stacked bars on the next build. Then rewrite the orange "Placeholder: …" line under it in
  `poster.html`.
- **QR codes:** add a link to `QR_CODES` in `build.py`, and in the footer of `poster.html` turn
  the placeholder box into a `qr code` box like the first one.

## QR code

`figures/qr-project-page.svg` encodes `https://vertical-cloud-lab.github.io/digital-alloy-lab/`,
the project page being built in [issue #313](https://github.com/vertical-cloud-lab/digital-alloy-lab/issues/313)
and [PR #315](https://github.com/vertical-cloud-lab/digital-alloy-lab/pull/315) (`docs/index.html`).
**The link returns 404 until that PR is merged and GitHub Pages is turned on** for this repo
(Settings → Pages → deploy from branch `main`, folder `/docs`). It's a version 5 code with
error correction level Q (25 % of the code can be damaged), 2 in wide on the poster.

## Changes from the first draft

- The first footer placeholder is now the project-page QR code. The project page will hold the
  experiment videos; the second placeholder is still there for a video link.
- "Sterling G. Baird" stays on one line (the draft broke the line before "Baird").
- Everything else (text, references, colours, crops, and the placeholders for the acknowledgement,
  funding and auger results) is as in the draft.

## Sources

The draft's crops were found by template-matching the draft against these files.

| Poster | File in [robot-arms](https://github.com/vertical-cloud-lab/robot-arms) |
|---|---|
| Camera placement plan | [`robot-arm/enclosure/cameras/4-cameras-corners.png`](https://github.com/vertical-cloud-lab/robot-arms/blob/01e5a3e/robot-arm/enclosure/cameras/4-cameras-corners.png) at `01e5a3e` |
| Front camera | [`docs/images/picam-piper-stream-mpzy-2026-11-03.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/b45ba0e/docs/images/picam-piper-stream-mpzy-2026-11-03.jpg) at `b45ba0e` |
| Back-right camera | [`docs/issue-24/camera-check-2026-11-04/eufi_labeled.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/e1e21dd/docs/issue-24/camera-check-2026-11-04/eufi_labeled.jpg) at `e1e21dd` |
| Wrist camera | [`docs/issue-24/camera-check-2026-11-05/76zj_cam0_imx708wide.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/e1e21dd/docs/issue-24/camera-check-2026-11-05/76zj_cam0_imx708wide.jpg) at `e1e21dd` |

The reasoning behind each claim, number and reference is in the body of issue #311.

## Still to do before printing (from issue #311)

- [ ] Run the auger trials (robot-arms PR #83) and fill in `data/auger-trials.csv`
- [ ] Confirm the acknowledgement, the funding source and the 99 % target citation
- [ ] Make the experiment videos public or unlisted and add their QR codes
- [ ] Optional: a cleaner front-camera photo, a photo of the camera mounts, author headshots
