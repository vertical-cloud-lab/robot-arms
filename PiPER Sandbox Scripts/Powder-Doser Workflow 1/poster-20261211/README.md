# The long cycle test on the poster: a mockup of the bottom-right panel

Chris Policky on [PR #83](https://github.com/vertical-cloud-lab/robot-arms/pull/83) (11 Dec 2026):
summarise the workflow jss265 had just stopped (the long cycle test, session 3), with a graph of the
amps at different points, and show what the poster's bottom-right panel
([PR #102](https://github.com/vertical-cloud-lab/robot-arms/pull/102)) would look like with it in
place of what's there. **This is a mockup only. PR #102 is unchanged.**

![Poster A's bottom right now, and with session 3](panel_before_after.png)

*Poster A's bottom-right panel now (left) and with session 3 (right), cut from PDFs built by the
poster's own `build.py`. All of its checks pass: no text under 21 pt on the page, nothing running into
other text or a picture, every image loaded. Poster B's panel is [`panel_b.png`](panel_b.png), and
the whole posters are [`poster_a.jpg`](poster_a.jpg) and [`poster_b.jpg`](poster_b.jpg).*

## Where the numbers come from

All from session 3's record, [`../session-20261211/cycles/session3/`](../session-20261211/cycles/session3/)
(the notes are in [its README](../session-20261211/cycles/README.md#session-3-the-long-run-146-full-cycles-until-asked-to-stop)):

| On the panel | From |
|---|---|
| 3 hours, 292 moves, 146 round trips | `cycles.csv`: legs 1–292, 02:33:20 to 05:41:38 UTC, 3 h 8 min |
| 0 failures | Nothing stopped the loop (`events.csv`). After every push the video shows the auger in the clips (`gear.csv`, 146 readings), and every pick from the box found it there. |
| 77 s per round trip | median start to start, 76.9 s (76.6–90.7 s) |
| 145 of 146 pushes within 4 mm | `gear.csv`: the gear −0.2 to +4.0 mm from midway between the clips. Push 89 was −7.0 mm, after the camera's only missed look. |
| The chart and its averages | `traces.tar.xz`, through [`current_chart.py`](current_chart.py); the table is [`phase_currents.csv`](phase_currents.csv) |

## The chart

![Motor current through a round trip](round_trip_current.png)

- **What's drawn.** The current in the arm's six motors, added up as |J1| + … + |J6|, through one
  round trip (box → clips → box), with all 146 round trips drawn on top of each other. It's what
  the joints' drivers report, about 48 times a second. It isn't what the power supply delivers.
- **The dark line is each step's average** over all 146, and the number under each step is that
  average. From one round trip to the next, each step’s average stays within 0.3 A
  (`total_min_a`, `total_max_a` in the table).
- **The steps.** Pick (down to the auger in the box), carry (up and over to the clips), push in
  (into the clips, then up), pull out (down to the auger in the clips, then out), carry and drop
  (over to the box and back up). Each move is stretched to its median length. The pauses between
  moves, while the gripper closes or opens or the arm waits, aren't traced and show as gaps.
  Round trip 1's first move started from READY, so it's left out.
- **The faint spike at the start of "carry"** is the 30 lifts out of the box that started with the
  wrist loaded, including the 4 that warned (the session's README explains them).

## Rebuilding it

```bash
pip install numpy matplotlib fonttools brotli playwright segno pymupdf opencv-python-headless pillow
python -m playwright install chromium
git fetch origin claude/issue-98-20261204-2120                    # PR #102's branch
git archive 621b74b posters/2026-12-robot-arm/fonts | tar -x -C /tmp
python current_chart.py --fonts /tmp/posters/2026-12-robot-arm/fonts
python mockup.py
```

`mockup.py` copies PR #102's poster folder at `621b74b` to a temporary folder, swaps the bottom
right of both posters for the panel in its `PANEL` (poster A) and `PANEL_B` (poster B, whose last
line says what the auger is), and runs the poster's `build.py`. To put the panel on the poster for
real, do the same in PR #102: replace the BOTTOM RIGHT block, add `CSS` to the `<style>`, copy
`round_trip_current.svg` to `betterposter/figures/round-trip-current.svg`, and note the sources in
`betterposter/SOURCES.md`.
