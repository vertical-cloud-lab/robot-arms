# Robot-arm poster, #betterposter layout

The robot-arm poster (#98, PR #102) rebuilt on the lab's better-poster deck
(`powder-doser-betterposter.pptx`), the layout powder-doser's PR 227 settled on for the three-auger
doser poster: **54 × 36 in**, a plum column on the left with the message in one sentence, four
panels in a 2 × 2 grid on the right, and the people along the bottom. The HIYER template isn't
used. Where the deck, Doumont and Morrison disagree, the lab's own review comments on PR 227 win.

![preview](poster.png)

| File | What it is |
|---|---|
| [`poster.pdf`](poster.pdf) | The poster, 54 × 36 in, for the printer |
| [`poster.png`](poster.png) | Preview, 2400 px wide |
| [`poster.html`](poster.html) | The source: all text, layout and colours, sizes in inches and points |
| [`build.py`](build.py) | Makes the live-stream QR code, renders the PDF in headless Chrome, checks it |
| [`make_images.py`](make_images.py) | Crops the photos in `images/` from files already in this repo's history |
| [`twin/render_front.py`](twin/render_front.py) | Renders the digital twin from the front camera's fitted pose (`images/cell-twin.jpg`) |
| [`twin/compare.jpg`](twin/compare.jpg) | The real frame and the render side by side, blended, and the twin's edges on the photo |
| [`SOURCES.md`](SOURCES.md) | Where every word, number and picture comes from (the poster carries no references) |

## What goes where

| Place | Panel |
|---|---|
| Plum column | The billboard (one sentence, the subject in black weight, the twist in yellow), and under it a unit chart of what one arm costs: 35 squares of $1,000 for a UR5e, 3 and a sliver for our PiPER |
| Top left | Six photos: five published self-driving labs that move samples with robot arms (A-Lab, Liverpool, Ada, Polybot, Argonne's RPL) and our cell, each tagged with its arm's price, and a one-line picture credit (all CC BY 4.0) |
| Top right | The cell as the front camera sees it, beside the digital twin rendered from the same fitted camera; the wrist and back cameras' feeds below, each joined to its camera by a line; a QR code to the front camera's live stream |
| Bottom left | Three real requests to the agent, in the students' words, each with what the arm did |
| Bottom right | Sample sizes and outcomes so far (10 tape grasps; 4 auger trials of 90), and why 99 % per step is the target |
| Footer | QR code to the auger test video with the project page's address; the four authors with headshot slots; affiliation, the HIYER line and the arm's loan; the VCL and BYU logos |

## Building

```bash
pip install -r ../requirements.txt && playwright install chromium
python make_images.py      # images/cell-real.jpg and the three chain photos (needs git)
python build.py            # figures/qr-livestream.svg, poster.pdf, poster.png, checks
```

The mosaic tiles (`images/mosaic-*.jpg`, except `mosaic-piper.jpg`, which `make_images.py` makes)
are crops of figures in open-access papers. The source figures aren't in this repo: `SOURCES.md`
gives each paper's DOI, the figure and the crop box. Each crop was fitted within 1400 px and saved
as JPEG at quality 88.

`build.py` fails if an image or the font doesn't load, text spills out of its box or off the page,
live text is under 30 pt (the picture credits excepted), or a QR code doesn't scan back to its link
from the PDF. The auger-video QR code is the one `../build.py` makes (`../figures/qr-video.svg`).

**The twin render** (`images/cell-twin.jpg`) needs MuJoCo with EGL or OSMesa:

```bash
git archive 2600668 "PiPER Sandbox Scripts/Digital Twin" | tar -x -C /tmp/twin-src     # the twin (PR #77)
git show "909e075:PiPER Sandbox Scripts/Powder-Doser Workflow 1/calibration.json" > /tmp/work/twin/calibration_909e075.json
git show "909e075:PiPER Sandbox Scripts/Powder-Doser Workflow 1/session-20261204/fits/cell_0105utc.jpg" > /tmp/work/real/session-20261204_fits_cell_0105utc.jpg
pip install mujoco opencv-python-headless scipy pyyaml
MUJOCO_GL=egl python twin/render_front.py      # -> /tmp/work/twin/sim_front_v2.png (4608 x 2592)
```

then crop it as `make_images.py` crops the real frame (x 576 to 4608, all rows) and save it at
2400 px wide. The camera is the front camera's fit from the 3 Dec calibration (1.37 px RMS), placed
on the twin's arm base, with the same lens distortion. The table is resized to the photo's edges,
and the A1 mini, pink box, auger clamp and tray are placed where the photo puts them, measured by
projecting points in the photo onto the table. The twin's printer is boxes, its rest stand is the
twin's small block, and cables, the Pi, curtains and loose tags are left out.

## Before printing

- [ ] Pick the billboard (options in the PR comment; the poster shows the base sentence from the
      request, with "cameras" in place of "a camera")
- [ ] Headshots: the grey squares with initials are slots. Put a square photo of each author in
      `images/heads/` and swap each `<div class="initials">` for an `<img class="head">`
- [ ] Confirm the loan acknowledgement (in brackets) and whether a funding line is needed
- [ ] Check the front camera is still streaming on the day. On 10 Dec it was: the playlist's latest
      broadcast had been live since 20 Nov. If it has stopped, the QR code opens a playlist of past
      broadcasts
- [ ] Check the arm prices in the mosaic and the unit chart against a current quote
- [ ] Board size: HIYER's template slide is 4:3 (26.7 × 20 in, printed at 150 % as 40 × 30 in). This
      poster is 3:2. powder-doser's `landscape-c/fit_hiyer.py` shows how it relaid its 3:2 poster
      for that slide; ask HIYER first
- [ ] Scan both QR codes from a print at the final size
