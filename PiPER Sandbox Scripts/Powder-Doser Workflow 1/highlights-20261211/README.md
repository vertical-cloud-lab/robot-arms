# Short of the long cycle test (session 3, 10 Dec 2026)

**Video:** [youtube.com/watch?v=mh68Wfz1ZEA](https://www.youtube.com/watch?v=mh68Wfz1ZEA), built from commit `e209e56`. It's 58 s and vertical (a Short), public on the BYU Vertical Cloud Lab
channel. It isn't in the [6DOF AgileX PiPER](https://www.youtube.com/playlist?list=PLU7JKPBvtT1Y)
playlist, because this repo's YouTube token can only upload and read. Someone has to add it in
YouTube Studio, or with `@claude-youtube` in byu-vcl.

![The summary over one cycle; the camera check; the hyperspeed under the clock; the arm at rest; the end card](preview.jpg)

It covers [session 3](../session-20261211/cycles/README.md#session-3-the-long-run-146-full-cycles-until-asked-to-stop):
292 legs (146 full cycles) in 3 h 8 min, run unattended, from 7:33 to 10:42 PM MST on 10 Dec.
Times on screen are MST (UTC−7).

| Out (s) | Shot | Speed |
|---|---|---|
| 0–13 | Leg 2, 7:34 PM: the arm pulls the auger out of the clips and carries it to the box | 2.8× |
| 13–19.8 | The drop and the camera's look. The box is outlined, and the black/white edge the camera found is marked in magenta | 1.25× |
| 19.8–32 | Leg 3: the arm picks the auger up where the camera said, and pushes it back into the clips | 2.8× |
| 32–50 | The rest of the run, 7:35–10:42 PM, under a turning clock. It speeds up to 867× in 1 s, then slows exponentially over the last 5 s to real time as the arm parks | 2.8× → 867× → 1× |
| 50–58 | End card on the parked arm: 3 h 8 min, 146 cycles and 292 moves, 145 of 146 pushes within 4 mm | |

- **The narration explains the cycle** during the first 32 s (summary, why the auger walked, how the camera
  corrects it). It doesn't mention the cycle test's stop and warning limits.
- **The gauge** under the picture shows where the gear sat between the clips after each push, from
  [`session3/gear.csv`](../session-20261211/cycles/session3/gear.csv), the same numbers as
  [`gear_offsets.png`](gear_offsets.png). In the hyperspeed it counts the pushes within 4 mm.
- **The hyperspeed** blends the frames each output frame spans, up to 6 s of them (three keyframes),
  so the arm leaves a short trail.
- **Footage:** mpzy's front camera, from session 3's four recordings. They stay on mpzy, in
  `results/cycles/20261211-023228Z/video/`; the cuts below were made there and copied off at up to
  1.5 MB/s. Every frame is cropped to the arm's cell (`CROP` in [`make_short.py`](make_short.py)).
- **Nobody is in it.** A scan of all 5,667 keyframes, and of every frame of the two real-time clips,
  found nothing entering the edges of the crop. The only change there was the arm itself, at the
  clamp. The frames looked at by eye agree.
- **Narration:** Kokoro-82M (Apache-2.0), male voice `am_michael`, from [`narration.py`](narration.py). The
  captions are burned in, timed by Kokoro's own word times.
- **Music:** original, from [`compose_music.py`](compose_music.py). It's 120 BPM in E minor
  (Em9–Cmaj7–G–D/F#): a marimba ostinato, a warm pad and synth bass, rendered with FluidSynth and
  FluidR3_GM (MIT). It sits under the explanation, builds into the hyperspeed with TR-808 drums and a
  saw arpeggio, does a tape stop as the arm comes to rest, and resolves on E minor under the end card.
- **Mix:** the music sits 10 dB under the voice between lines and 19 dB under it while it speaks. In
  the hyperspeed's silent stretch it's 4 dB under. The whole mix is −14 LUFS.

To rebuild:

```bash
# on mpzy, in ~/robot-arms/"PiPER Sandbox Scripts/Powder-Doser Workflow 1"/results/cycles/20261211-023228Z/video
O=/tmp/pdw1_short; mkdir -p $O
nice -n 19 ffmpeg -ss 50 -t 95 -i 20261211T023310Z.ts -map 0:v -c copy -copyts $O/segA.ts
nice -n 19 ffmpeg -ss 400 -i 20261211T053354Z.ts -map 0:v -c copy -copyts $O/end.ts
for f in 20261211T0*.ts; do nice -n 19 ffmpeg -skip_frame nokey -i $f -vf crop=920:900:520:100 \
  -fps_mode passthrough -c:v libx264 -preset veryfast -crf 24 -an $O/kf_${f%.ts}.mkv; done
# then copy $O off (scp -l 12000) and delete it; here, with ffmpeg (libass), fluidsynth,
# fluid-soundfont-gm, espeak-ng and the Inter and DejaVu fonts:
pip install kokoro soundfile mido numpy scipy opencv-python-headless pyloudnorm matplotlib
python narration.py vo
python compose_music.py music
python make_short.py --src <the copied folder> --vo vo --music music/theme.wav --out short.mp4
python gear_offsets.py              # the chart
```
