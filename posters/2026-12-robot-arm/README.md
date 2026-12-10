# Poster: PiPER robot arm (ME EN 497 HIYER, 15 Dec 2026)

48 × 36 in, landscape. An editable rebuild of the first draft attached to
[issue #98](https://github.com/vertical-cloud-lab/robot-arms/issues/98). That draft was a
single flattened image, so nothing in it could be edited. This version is HTML and CSS, with the
charts drawn from data, and it reproduces the draft to within about 0.01 in on every block.

The issue started in digital-alloy-lab as #311, and this folder was first built there, on the
branch [`claude/issue-311-20261202-1401`](https://github.com/vertical-cloud-lab/digital-alloy-lab/tree/5252015/posters/2026-12-robot-arm).
It moved here on 4 Dec 2026 with the issue. That branch keeps its three commits.

HIYER's poster requirements (handout checklist and template rules) and how this poster
meets them are in [`HIYER-REQUIREMENTS.md`](HIYER-REQUIREMENTS.md).

**The #betterposter version (10 Dec 2026) is in [`betterposter/`](betterposter/)**: the same project on
the lab's better-poster deck as powder-doser PR 227 settled it (the message in a plum column, four
panels in a 2 × 2 grid), on HIYER's 26.7 × 20 in slide, with the cell beside its digital twin and a
QR code to the front camera's live stream. It shares this folder's fonts, camera frames and auger-video QR code.
The 48 × 36 in three-column version below is kept for reference.

![Preview of the poster](poster-preview.png)

| File | What it is |
|---|---|
| `poster.html` | All text, layout and colours. Sizes are in inches and points, so a number is the size it prints at. |
| `build.py` | Draws the charts and QR codes, renders `poster.pdf` with headless Chrome, writes `poster-preview.png`, and checks the layout. Chart data and QR links are in its `CONFIG` block. |
| `data/auger-trials.csv` | Auger-swap trials ([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)), one row per trial. Holds the first 4 (Spot 1, 3 Dec 2026, all C), from [`session-20261204/results.csv`](https://github.com/vertical-cloud-lab/robot-arms/blob/909e075/PiPER%20Sandbox%20Scripts/Powder-Doser%20Workflow%201/session-20261204/results.csv), using the grades Chris gave (the script had suggested D for trials 1 and 2). |
| `figures/` | Made by `build.py`: `reliability.svg`, `auger-trials.svg`, `qr-project-page.svg` and `qr-video.svg` (plus 1350 px PNGs of the QR codes for slides). Don't edit by hand. |
| `images/` | The render and camera frames, unchanged from files elsewhere in this repo (sources below), and the VCL and BYU logos that `betterposter/` uses (from powder-doser's poster). |
| `fonts/` | `PosterSans-*.woff2` (for `betterposter/`) are Lato 2.015, renamed as its licence requires, under the SIL Open Font License 1.1 (`fonts/OFL-PosterSans.txt`), the same files as powder-doser's poster. The rest: Inter 4.1 by The Inter Project Authors ([rsms/inter](https://github.com/rsms/inter)), regular, italic and bold, under the SIL Open Font License 1.1 (`fonts/LICENSE.txt`), not this repo's MIT license. Static files rather than the variable font, so Chrome embeds them in the PDF as TrueType. For another weight, add its file from the Inter release and an `@font-face` rule. |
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
  `Spot 3`, `grade` is `A`, `B`, `C`, `D` or `F`) and rebuild. Then update the orange status line
  under the chart in `poster.html` (`<p class="pending">`) by hand.
- **QR codes:** the links are in `QR_CODES` in `build.py`. To swap the video, change the
  `qr-video.svg` link there and the label under it in the footer of `poster.html`.

## QR codes

`figures/qr-project-page.svg` encodes `https://vertical-cloud-lab.github.io/robot-arms/`, this
repo's project page: `docs/index.html`, from [issue #96](https://github.com/vertical-cloud-lab/robot-arms/issues/96)
and [PR #97](https://github.com/vertical-cloud-lab/robot-arms/pull/97), deployed from `main` by
`.github/workflows/pages.yml`. The page was live when the code was made (4 Dec 2026). It's a
version 5 code with error correction level Q (25 % of the code can be damaged), 2 in wide on the
poster.

In digital-alloy-lab the code pointed at that repo's own project page (its issue #313). Now that
the poster lives with the arm, it points at the arm's page, as PR #97 asked.

`figures/qr-video.svg` (labelled "Auger test video") encodes `https://youtu.be/SLOu14lP1x4`:
[*PiPER auger pick-and-place: autonomous runs vs teleop, 3 Dec 2026*](https://www.youtube.com/watch?v=SLOu14lP1x4),
a 28 s public highlight on the BYU Vertical Cloud Lab channel, made in
[PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83) from the first four auger
runs and Josh's teleop retry. It's a version 3 code at level Q.

## Changes from the first draft

- The two footer placeholders are now QR codes: the project page, and the auger test video.
- The auger chart shows the first 4 trials, and the orange line under it gives their status
  instead of "Placeholder: 3 spots × 30 trials, results pending".
- "Sterling G. Baird" stays on one line (the draft broke the line before "Baird").
- Everything else (text, references, colours, crops, and the placeholders for the acknowledgement
  and funding) is as in the draft.

## Sources

The draft's crops were found by template-matching the draft against these files.

| Poster | File in this repo |
|---|---|
| Camera placement plan | [`robot-arm/enclosure/cameras/4-cameras-corners.png`](https://github.com/vertical-cloud-lab/robot-arms/blob/01e5a3e/robot-arm/enclosure/cameras/4-cameras-corners.png) at `01e5a3e` |
| Front camera | [`docs/images/picam-piper-stream-mpzy-2026-11-03.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/b45ba0e/docs/images/picam-piper-stream-mpzy-2026-11-03.jpg) at `b45ba0e` |
| Back-right camera | [`docs/issue-24/camera-check-2026-11-04/eufi_labeled.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/e1e21dd/docs/issue-24/camera-check-2026-11-04/eufi_labeled.jpg) at `e1e21dd` |
| Wrist camera | [`docs/issue-24/camera-check-2026-11-05/76zj_cam0_imx708wide.jpg`](https://github.com/vertical-cloud-lab/robot-arms/blob/e1e21dd/docs/issue-24/camera-check-2026-11-05/76zj_cam0_imx708wide.jpg) at `e1e21dd` |

The reasoning behind each claim, number and reference is in the body of
[issue #98](https://github.com/vertical-cloud-lab/robot-arms/issues/98).

## Still to do before printing (from issue #98)

- [ ] Run the rest of the auger trials ([PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83)): 4 of 90 are in `data/auger-trials.csv`
- [ ] Confirm the acknowledgement, the funding source and the 99 % target citation
- [x] Second QR code: the 3 Dec auger highlight (swap it in `build.py` if another video suits better)
- [ ] Confirm the print size with HIYER: 40 × 30 in (the template's size) or 48 × 36 in (this file). Same shape, so it scales
- [ ] Add HIYER's acknowledgement sentence (see [`HIYER-REQUIREMENTS.md`](HIYER-REQUIREMENTS.md))
- [ ] Add a conclusion that ties back to the 99 % target, and a caption for the task workflow (handout checklist)
- [ ] Optional: a cleaner front-camera photo, a photo of the camera mounts, author headshots
