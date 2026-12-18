# Robot-arm poster, #betterposter layout

The robot-arm poster (#98, PR #102) rebuilt on the lab's better-poster deck
(`powder-doser-betterposter.pptx`), the layout powder-doser's PR 227 settled on for the three-auger
doser poster: a plum column on the left with the message in one sentence, four panels in a 2 × 2
grid on the right, and the people along the bottom. The HIYER template isn't used, but its slide
size is: the page is **26.7 × 20 in** (Chris's request on PR #102, 10 Dec 2026), which HIYER
prints at 150 % as a 40 × 30 in board. Where the deck, Doumont and Morrison disagree, the lab's
own review comments on PR 227 win.

**Sizes in `poster.html` are layout sizes.** The poster is laid out at 48.06 × 36 in and shrunk
by 5/9 onto the page, so the deck's proportions carry over unchanged. Multiply by 5/9 for the size
on the 26.7 × 20 in page, or by 5/6 for the size on the 40 × 30 in board:

| | Layout | Page, 26.7 × 20 in | Board, 40 × 30 in |
|---|---|---|---|
| Billboard | 124 pt | 69 pt | 103 pt |
| Panel headings | 48 pt | 26.7 pt | 40 pt |
| Camera names | 40 pt | 22.2 pt | 33.3 pt |
| Everything else, picture credit included | 38 pt | 21.1 pt | 31.7 pt |
| QR codes: live stream, project page | 2.75 in, 4.1 in | 1.53 in, 2.28 in | 2.3 in, 3.4 in |

**Every line meets HIYER's "roughly 21 pt font or larger", measured on this 26.7 × 20 in page**
(Chris's request on PR #102, 11 Dec 2026). The template's own text boxes are set in slide points:
the box with that rule is 21.33 pt and the title 48 pt, which at 150 % are the handout's 32 pt body
text and 72 pt title. So 21 pt here is about 32 pt on the 40 × 30 in board. `build.py` fails on any
text under 21 pt on the page (37.8 pt in the layout), with no exceptions. It measures twice: in the
browser, and again in each finished PDF, span by span, as it will print.

Neither check can see lettering inside a picture. On poster D the only such lettering under 21 pt is
in the BYU logo: "BRIGHAM YOUNG" is about 17 pt and "UNIVERSITY" about 13 pt (from their capital
height on the page). It is BYU's logo as supplied, so it is left as it is; the VCL logo's lettering
is about 26 pt. Poster D's copy of Clay's photo (`images/chain-clips-d.jpg`) has the tag numbers
the camera wrote on it painted out, because they were about 9 pt; A, B and C still have them. The
rest is lettering on things in the photos (the printer, stickers on the arm).

To get there, the small text went up to 38 pt and the words were cut to fit the same boxes. Dropped:
the dates on the three requests, "two, on the gripper" and "on the right-hand post" under the
camera names (the lines show where each camera is), the affiliation line (the BYU logo and the
HIYER line carry it), the run times (71–81 s) and the places in the mosaic captions. The quotes,
the auger results, the chart's labels, the picture credit and the HIYER line are shorter.
PR #102 has a table of every change; `SOURCES.md` still has the full quotes and the dates.

![preview](poster.png)

### Four posters: A, B, C and D

On 11 Dec 2026 Chris asked for a comparison poster beside this one, and then for a third and a fourth (PR #102).
**A** is `poster.html`, as it was. **B** is `poster-b.html`, which differs in six places:

- the billboard says "A robot arm could…", without "$3k";
- the plum column's schematic is the overnight prints (option 2 of `sidebar-options.png`), not the
  auger swaps;
- the top left drops the simulated unload. The print taken off the printer is bigger and easier to
  read: each moment's arm is cut out against a clean picture of the cell, the cell is lightened, and a
  dashed line follows the print from the plate to the box (`images/ghost-print-removal-b.jpg`). A
  "Next:" line leads to the simulated assembly;
- the top right drops the wrist and back cameras' feeds. The cell and its twin are stacked and bigger,
  beside a bigger live-stream QR code;
- the bottom right's last line says what the auger is, since the plum column no longer does;
- the plum column ends on a surprise and delight (Sterling, 11 Dec): a neon **OPEN 24 HRS** sign
  with the arm drawn in tubes, like the schematic's icon. Below.

**C** is `poster-c.html`: poster B with two changes, at Chris's request (11 Dec, 06:17 UTC).

- The billboard has "$3k" back: "A **$3k robot arm** could take over…", as on A.
- The bottom right is the long cycle test, PR #83's session 3. The panel is PR #83's mockup
  (`poster-20261211/mockup.py`, `b9afa01`). It replaces everything poster B had there: the 30-move
  streak, the trip photos and the auger line. The panel has:
  - the heading "On its own for 3 hours, the arm **moved the auger 292 times in a row,** and kept
    going until we stopped it";
  - three numbers: 146 round trips, 0 failures, 77 s per round trip;
  - the motor current through a round trip, all 146 overlaid, with each step's average
    (`figures/round-trip-current.svg`, from PR #83's `current_chart.py`);
  - one line: "The **auger** is our doser's printed screw. Pushing in and pulling out took the most
    current. 145 of 146 pushes landed **within 4 mm** of the target." Its first sentence keeps what
    an auger is, since C's plum column (B's) doesn't say.

**D** is `poster-d.html`: poster C with two changes, at Chris's request ([11 Dec, 06:30 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/102#issuecomment-7612211815)).

- The bottom right has three photos of one round trip of the long cycle test in place of the
  motor-current chart: **1 pick** (the fingers closed on the auger in the box), **2 carry** (the
  auger in the air) and **3 push in** (the auger pushed into the clips). Each number and word sits
  under its photo, so it doesn't cover the arm. They are frames of round trip 61 (leg 121), about
  8:51 pm MT on 10 Dec, from the front camera's recording on mpzy, all with the same crop
  (`long_run_stills.py`; `images/long-run-*.jpg`). C's three numbers and its line under the chart
  stay, word for word.
- The print taken off the printer (top left) has no dashed line: only the numbers with one word
  each, "1 grip", "2 carry" and "3 drop", as on poster A. The picture is B's and C's.

Chris then asked for D as the print file ([11 Dec, 06:53 UTC](https://github.com/vertical-cloud-lab/robot-arms/pull/102#issuecomment-7612653174)):
`poster-d.pdf` is one page of exactly 26.7 × 20 in, and every piece of text in it is 21.1 pt or more,
measured in the PDF itself. For that, D also differs from C in two small ways:

- Clay's photo is `images/chain-clips-d.jpg`: the same still without the tag numbers the camera wrote
  on it (37, 49 and 12, about 9 pt on the page). The green outlines stay (`make_images.py`'s
  `NO_TAG_NUMBERS`).
- "3 drop" is 0.25 in further left (in the layout), inside its picture. On B and C its end runs
  0.06 in past the picture's right edge and is cut off.

### Surprise and delight

Morrison's #betterposter gen-2 talk ([13:25](https://www.youtube.com/watch?v=SYk29tnxASs&t=805s))
calls it "the most fun user experience rule of all": make the poster "unexpectedly rewarding in
some way". His examples are SpongeBob searching on a poster about searching sea sponges, and a
pathogen poster whose bullet points became little pathogens. The lab's
[`principles.md`](https://github.com/vertical-cloud-lab/byu-vcl/blob/67f9a34/presentations-and-posters/principles.md)
(byu-vcl PR 495) sets the limit: interesting but irrelevant additions lower learning (the
seductive-details effect), so the fun has to carry the finding. Its poster skill adds: draw your own,
because film stills and stock characters are someone else's.

Poster B's delight (and C's) is the night column's last word: the lab's own neon sign, **OPEN 24 HRS**,
with the arm in it. It sits in the space under the overnight schematic that had been empty plum,
and it says the billboard's payoff (the lab keeps going while people sleep) in a form nobody expects
on a research poster. Like the schematic above it, it's a picture of the idea, not a result: the
longest the arm has run on its own is 3 hours (poster C's bottom right). The glow comes out of Chrome as a 300 dpi image under vector
tubes and letters, and `OPEN` (120 pt in the layout) stays smaller than the billboard (124 pt).

[`delight-options.png`](delight-options.png) renders it and four alternatives in the poster at
their real size (`python delight_options.py`; every line is 21.1 pt or more on the page):

1. The neon sign (on poster B).
2. A shop sign: "Sorry, we're **CLOSED**", and under it "The arm isn't."
3. The arm in the people row, its headshot cropped from the front camera's photo, named "**PiPER**,
   night shift".
4. The live stream's QR code asks: "We're at this poster. Who's minding the lab? Scan to watch live".
   Better still if the arm runs a loop during the session.
5. The loop's 30 marks drawn as little augers, after Morrison's pathogen bullets.

![The neon sign and four alternatives](delight-options.png)

`python build.py` builds and checks all four. It sets their previews side by side in
[`comparison.png`](comparison.png), B and C in [`comparison-b-c.png`](comparison-b-c.png), and C and D
in [`comparison-c-d.png`](comparison-c-d.png). `SOURCES.md` has a section each for what is new in B, C
and D.

![A, B, C and D side by side](comparison.png)

| File | What it is |
|---|---|
| [`poster.pdf`](poster.pdf) | Poster A, 26.7 × 20 in, for the printer |
| [`poster.png`](poster.png) | Preview, 2400 px wide |
| [`poster.html`](poster.html) | The source: all text, layout and colours, sizes in inches and points |
| [`poster-b.pdf`](poster-b.pdf), [`poster-b.png`](poster-b.png), [`poster-b.html`](poster-b.html) | Poster B, the comparison poster (11 Dec): its PDF, preview and source |
| [`poster-c.pdf`](poster-c.pdf), [`poster-c.png`](poster-c.png), [`poster-c.html`](poster-c.html) | Poster C, the second comparison poster (11 Dec): B with "$3k" and the long cycle test |
| [`figures/round-trip-current.svg`](figures/round-trip-current.svg) | Poster C's chart: the motor current through a round trip of the long cycle test, from PR #83 (`b9afa01`) |
| [`poster-d.pdf`](poster-d.pdf), [`poster-d.png`](poster-d.png), [`poster-d.html`](poster-d.html) | Poster D, the third comparison poster (11 Dec): C with three photos of a round trip for the chart, and the print removal without its dashed line. `poster-d.pdf` is the print file Chris asked for: 26.7 × 20 in, all text 21.1 pt or more |
| [`long_run_stills.py`](long_run_stills.py) | Poster D's three photos (`images/long-run-*.jpg`): frames of the long cycle test's round trip 61, from the front camera's recording on mpzy |
| [`comparison.png`](comparison.png), [`comparison-b-c.png`](comparison-b-c.png), [`comparison-c-d.png`](comparison-c-d.png) | A, B, C and D side by side; B and C; C and D |
| [`build.py`](build.py) | Makes the live-stream QR code, renders the four posters' PDFs in headless Chrome, checks them, and makes the comparison sheets |
| [`make_images.py`](make_images.py) | Crops the photos in `images/` from files already in this repo's history (and poster D's copy of Clay's photo without the tag numbers), and draws the tape pick as a motion trail from the project page's clip |
| [`sidebar_options.py`](sidebar_options.py), [`sidebar-options.png`](sidebar-options.png) | Four ideas for the bottom of the plum column, rendered in the poster at their real size (option 1 is on it) |
| [`delight_options.py`](delight_options.py), [`delight-options.png`](delight-options.png) | Poster B's surprise and delight (the neon sign) and four alternatives, rendered in poster B at their real size |
| [`twin/render_front.py`](twin/render_front.py) | Renders the digital twin from the front camera's fitted pose (`images/cell-twin.jpg`) |
| [`twin/compare.jpg`](twin/compare.jpg) | The real frame and the render side by side, blended, and the twin's edges on the photo |
| [`SOURCES.md`](SOURCES.md) | Where every word, number and picture comes from (the poster carries no references) |

## What goes where

| Place | Panel |
|---|---|
| Plum column | The billboard (one sentence, the subject in black weight, the twist in yellow), and under it a schematic of a day after the tridoser poster's (Sterling, 11 Dec): each powder in the doser has its own auger; one dose an hour of powder A or B, with a swap between, stops after work by hand and keeps going overnight with the arm. It replaced a unit chart of what one arm costs. Other ideas for this space: [`sidebar-options.png`](sidebar-options.png) |
| Top left | What the arm is for: our own workflows, prototyping and assembly first, then auger swaps and other lab tasks (Sterling, 11 Dec: low-cost arms for self-driving labs are already in the literature, so the arm's price isn't the point). A ghost picture of Josh taking a print off the printer with the arm steered by hand (14 Nov): the grip on the plate and the drop into the box faint, the carry solid, numbered 1 to 3. Under it, the same two jobs done by the arm on its own in simulation: the twin clearing the printer's plate (PR #77) and the prototyping cell assembling a doser part (PR #95). Until 11 Dec this panel was a mosaic of five published self-driving labs and our cell, each photo tagged with its arm's price |
| Top right | The cell as the front camera sees it, beside the digital twin rendered from the same fitted camera; the wrist and back cameras' feeds below, each joined to its camera by a line; a QR code to the front camera's live stream |
| Bottom left | Three real requests to the agent, in the students' words (Josh, Chris and Clay), each with what the arm did. Josh's is his issue's title, "PiPER to pick up the tape", and its picture a motion trail: the arm carrying the roll it found by camera round its base, at eight moments on one picture (`make_images.py`). Clay's is his box-to-clips request of 10 Dec (PR #83), and the arm did it on its first try: the auger back in the clips, "Done, first try 😎" (Chris's wording) |
| Bottom right | Only the cycles-until-failure loop of 10 Dec (PR #83), at Clay's request (11 Dec): 30 moves of the auger in a row, 15 round trips box → clips → box, drawn as one square per move, two to a round trip, five round trips a row, with the 31st (the safety stop) as an orange ✕. Under it, the clamp after round trips 1, 8 and 15, and a line on what the arm did with the auger (out of a box, into clips like the doser's, back) and the 4.5 mm. The heading puts the success in bold and "a first step toward running all night" in grey |
| Footer | A QR code to the project page (which has the videos), 4.1 in in the layout; the four authors with their GitHub profile photos; "Credit: HIYER, BYU Mech Eng" and "Robot on loan: Dr. Taylor Sparks, UofU" in grey, left of the VCL and BYU logos (Sterling, 11 Dec) |

## Building

```bash
pip install -r ../requirements.txt && playwright install chromium
python make_images.py      # the photos in images/, both ghost pictures and the motion trail (needs git, and imageio-ffmpeg)
python sidebar_options.py  # sidebar-options.png: other ideas for the bottom of the plum column
python delight_options.py  # delight-options.png: poster B's neon sign and four other delights
python long_run_stills.py --fetch  # poster D's three photos: 30 MB of the long cycle test's video from mpzy (needs the tailnet)
python build.py            # figures/qr-livestream.svg, poster(-b,-c,-d).pdf and .png, comparison(-b-c,-c-d).png, checks
```

The two simulation stills (`images/sim-unload.jpg`, `images/sim-assemble.jpg`) are clean renders, with no labels or overlays, from the twin (PR #77) and the prototyping cell (PR #95). The scripts in `sim/` re-render them from those branches (each script's docstring has the `git archive` step), and `SOURCES.md` gives the commits and crops.

`build.py` fails if an image or the font doesn't load, text spills out of its box or off the page
(captions, labels and prompt bubbles included), a line of text runs into other text or a picture,
any text is under 21 pt on the page (37.8 pt in the layout; no exceptions), a PDF isn't exactly one
26.7 × 20 in page or has text under 21 pt in it, or a QR code doesn't scan back to its link from the
PDF. Chrome rounds a PDF's paper to whole millimetres (26.7 in comes out 678 mm, 26.693 in), so
`build.py` sets each page to exactly 26.7 × 20 in afterwards; the 0.007 in that adds is white margin
on the right. The project-page QR code is the one `../build.py` makes (`../figures/qr-project-page.svg`).

The 😎 in Clay's caption comes from the system's colour emoji font, so building needs one: Noto
Color Emoji on Linux (`sudo apt install fonts-noto-color-emoji`; macOS and Windows have their
own, which draw it differently). `build.py` fails if the emoji doesn't draw in colour.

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

- [x] Billboard: option 5 of the eight in `billboard-options.png`, Chris's pick (10 Dec)
- [x] Headshots: each author's GitHub profile photo, in `images/heads/` (10 Dec). To use a
      different photo, replace that person's file with a square one
- [x] Clay's box-to-clips test (PR #83): mpzy's after still (`images/chain-clips.jpg`), captioned
      "Done, first try 😎" at Chris's request (11 Dec)
- [x] Bottom right: the loop test's second try, 15 round trips in 20 min before it stopped itself
      (PR #83), at Clay's request (11 Dec). It took the place of "Next: 30 runs in a row, then a
      loop until it fails", and the heading's "3 runs" became 30 moves
- [x] Bottom right: only the loop, at Clay's request (11 Dec). The 3 Dec and earlier 10 Dec auger
      runs and the 99 % chart are out; the heading's bold line is now the 30 moves, and the way
      still to go is the grey line. `SOURCES.md` keeps what was taken out
- [ ] Bottom right of A and B: a longer run has now beaten the loop's 30 moves. The long cycle
      test made 292 (PR #83, session 3), and poster C shows it in a new panel in place of the streak.
      To keep the streak on A or B instead: it (`.streak`) is one `sq` square per move, two to a
      `pair` (a round trip), five pairs to a `row`, `ok` or `fail`; a new row fits only by making
      the squares or the photos smaller. Change the heading's 30 and 20 minutes, the "15 round
      trips" beside the streak, and the trip photos (`make_images.py`) to match
- [x] Credits: "Credit: HIYER, BYU Mech Eng" and "Robot on loan: Dr. Taylor Sparks, UofU", Sterling's wording (11 Dec); the brackets are gone
- [ ] Pick poster A, B, C or D (`comparison.png`), or a mix. B, C and D have the overnight prints in the
      plum column, A the overnight auger swaps; `sidebar-options.png` has two more ideas. C and D differ
      only in the bottom right's chart or photos and in the print removal's dashed line
- [ ] The surprise and delight: B and C end the plum column on a neon OPEN 24 HRS sign (Sterling, 11 Dec);
      `delight-options.png` has four alternatives. A has none yet; the sign would fit under its
      auger-swaps schematic too
- [ ] Whether a funding line is needed
- [ ] Check the front camera is still streaming on the day. On 10 Dec it was: the playlist's latest
      broadcast had been live since 20 Nov. If it has stopped, the QR code opens a playlist of past
      broadcasts
- [x] Top left: our own workflows (prototyping and assembly, auger swaps, other lab tasks) in place of
      the price-tagged mosaic, with the ghost picture of the print taken off the printer and two
      simulation stills (Sterling, 11 Dec)
- [ ] The billboard: A, C and D open with "$3k robot arm" (C at Chris's request, 11 Dec); B says "A robot arm could…" (Chris, 11 Dec)
- [x] HIYER's "roughly 21 pt or larger" on this page: every line is 21.1 pt or more, and the build
      checks it (11 Dec, Chris's request)
- [x] Poster D as the print file (Chris, 11 Dec): `poster-d.pdf`, exactly 26.7 × 20 in, every piece of
      text 21.1 pt or more in the PDF, and Clay's photo without the camera's tag numbers. Only the BYU
      logo's lettering is smaller (about 13–17 pt), as BYU supplies the logo
- [ ] Ask HIYER whether they print the 26.7 × 20 in slide at 150 % (40 × 30 in) or as it is
- [ ] Scan both QR codes from a print at the final size
