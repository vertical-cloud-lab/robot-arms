# Highlight of the 3 December 2026 auger tests

**[youtube.com/watch?v=SLOu14lP1x4](https://www.youtube.com/watch?v=SLOu14lP1x4)**: 28 s, vertical, public on the
BYU Vertical Cloud Lab channel, built from commit `6cf5231`.

- **Footage:** Thursday's autonomous-run stills from [`../session-20261204/`](../session-20261204/README.md), and
  the teleop video [youtu.be/ATAJ3xOxMV8](https://youtu.be/ATAJ3xOxMV8) at 4–16× speed. The teleop shots are
  cropped to the arm's cell, so nobody is in frame.
- **Narration:** Kokoro-82M, voice `af_heart` (Apache-2.0). The captions are burned in.
- **Music:** original. [`compose_music.py`](compose_music.py) writes `theme.mid` (96 BPM, 11 bars in D major: warm
  pad, electric-piano arpeggio, finger bass, soft hats), rendered with FluidSynth and the FluidR3_GM soundfont.
  It sits about 10 dB under the voice and ducks further while the voice speaks. The final mix is −14.5 LUFS.

To rebuild (needs ffmpeg with libass, `fluidsynth` and `fluid-soundfont-gm`):

```bash
pip install kokoro soundfile mido yt-dlp
yt-dlp -f "248+251" -o teleop.mkv https://youtu.be/ATAJ3xOxMV8   # from CI, through a lab Pi's SOCKS tunnel
python compose_music.py
fluidsynth -ni -g 0.6 -r 48000 -F theme.wav /usr/share/sounds/sf2/FluidR3_GM.sf2 theme.mid
mkdir -p vo && python make_highlight.py --make-narration --teleop teleop.mkv --vo vo --music theme.wav --out highlight.mp4
```

The caption times in `make_highlight.py` are the narration's word times, read back with Whisper. Change the
narration and they need reading again.
