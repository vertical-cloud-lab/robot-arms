# Short of the 10 Dec 2026 auger tests

**[youtube.com/watch?v=2_wo0vxc-cA](https://www.youtube.com/watch?v=2_wo0vxc-cA)**: 62 s, vertical (a Short),
public on the BYU Vertical Cloud Lab channel, built from commit `acd4c6f`. It isn't in the
[6DOF AgileX PiPER](https://www.youtube.com/playlist?list=PLU7JKPBvtT1Y) playlist: this repo's upload-only token
can't add to playlists (YouTube answered 403, insufficient scopes). Add it in YouTube Studio, or with
`@claude-youtube` in byu-vcl.

![Test 1 starts; test 1 stops with the gear on the clip; test 2 at 63x; test 2 stops itself](preview.jpg)

A 62 s vertical Short (1080×1920, 30 fps) summarizing the day, most of it cycle test 2 (31 legs). Times
on screen are MST (UTC−7), as in the lab.

| Out (s) | Shot | Speed |
|---|---|---|
| 0–4 | Teaser: test 2, legs 10–12 | 30× |
| 4–8 | Earlier today: runs 5, 6, 7 and box → clips, all A (stills from [`../session-20261210/`](../session-20261210/README.md)) | stills |
| 8–16 | Cycle test 1, 4:55–5:02 PM: legs 1–9, then the gear jammed on the camera's clip | 52×, then 6× |
| 16–20 | Cycle test 2, first try, 5:55–6:01 PM: 9 legs, stopped early ([why](../session-20261211/cycles/README.md)) | 92× |
| 20–24 | Cycle test 2 starts, 6:03:05 PM: leg 1 picks the auger out of the box | 10× |
| 24–30 | Leg 1 pushes the auger into the clips | real time |
| 30–48 | Legs 2–30, and leg 31 starts | 63× |
| 48–56 | Leg 31: the spike check stops the lift at 6:22:56 PM | real time |
| 56–62 | End card: 15 full cycles | |

- **Start and stop.** Each test opens with a green START banner and ends with a red STOP banner, both with
  the time. Every shot also has a clock, a speed badge and a leg counter.
- **The gauge** under the picture shows where the gear sat between the clips after each push: the same
  numbers as [`../session-20261211/cycles/gear.png`](../session-20261211/cycles/gear.png). In test 1 it
  walks onto the camera's clip; in test 2 it stays within 4.5 mm of midway.
- **Footage:** mpzy's front camera, from the three recordings `cycle_test.py --video` made. They are
  805 MB, and they stay on mpzy under `results/cycles/<session>/video/`, not in this repo. Every shot
  is cropped to the arm's cell (`VCROP` in `make_short.py`). Nobody is in any frame of the three
  recordings.
- **Narration:** Kokoro-82M, voice `af_heart` (Apache-2.0), from [`narration.py`](narration.py). The
  captions are burned in, timed by Kokoro's own word times.
- **Music:** original. [`compose_music.py`](compose_music.py) writes it as 120 BPM synthwave in A minor,
  32 bars of 2 s, so the cuts fall on bar lines:
  - the drop comes as test 2 starts;
  - a half-time breakdown sits under the real-time push;
  - the lead melody plays under the fast stretch;
  - an impact lands on the stop at 54 s.

  It's rendered with FluidSynth and FluidR3_GM, with the synths pumped off the TR-808 kick. It ducks
  under the voice, and the mix is −14 LUFS.

To rebuild (needs ffmpeg with libass, `fluidsynth`, `fluid-soundfont-gm`, `espeak-ng` and the Inter font):

```bash
pip install kokoro soundfile mido
scp -l 12000 "mpzy:~/robot-arms/PiPER Sandbox Scripts/Powder-Doser Workflow 1/results/cycles/*/video/*.ts" videos/
python narration.py vo
mkdir -p music && (cd music && python ../compose_music.py && for f in music drums kick; do
  fluidsynth -ni -g 0.5 -r 48000 -F $f.wav /usr/share/sounds/sf2/FluidR3_GM.sf2 $f.mid; done)
python make_short.py --videos videos --vo vo --music music --out short.mp4
```
