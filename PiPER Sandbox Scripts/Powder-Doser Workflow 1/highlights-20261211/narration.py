"""Narration for the Short of the long cycle test (session 3, 10 Dec 2026 MST): Kokoro-82M
(Apache-2.0), male voice am_michael.

Writes line1.wav..line8.wav (24 kHz, trimmed) and words.json, the word times Kokoro reports,
which make_short.py uses for the captions.
Run: python narration.py OUT_DIR [VOICE]
"""
import json
import sys
from pathlib import Path

# (what the voice says, caption chunks: (index of the first spoken word, text))
LINES = [
    ("Our Piper arm ran this test on its own, for three hours and eight minutes.",
     [(0, "Our PiPER arm ran this test on its own,"), (10, "for 3 hours and 8 minutes.")]),
    ("That's a hundred forty-six full cycles, and two hundred ninety-two moves.",
     [(0, "That's 146 full cycles,"), (7, "and 292 moves.")]),
    ("Left alone, the auger would creep a few millimeters every cycle, until its gear hit a clip.",
     [(0, "Left alone, the auger would creep"), (7, "a few millimeters every cycle,"), (13, "until its gear hit a clip.")]),
    ("So after every drop, the camera measures where the auger landed, and the arm shifts its next grip to match.",
     [(0, "So after every drop, the camera"), (7, "measures where the auger landed,"), (13, "and the arm shifts its next grip to match.")]),
    ("That puts the gear right back between the clips. Every time.",
     [(0, "That puts the gear right back between the clips."), (10, "Every time.")]),
    ("Here's all three hours.",
     [(0, "Here's all three hours.")]),
    ("At ten forty-one, we told it to stop. It finished the move, and parked.",
     [(0, "At 10:41 PM, we told it to stop."), (10, "It finished the move, and parked.")]),
    ("A hundred forty-five of a hundred forty-six pushes landed the gear within four millimeters of center.",
     [(0, "145 of 146 pushes landed the gear"), (11, "within 4 mm of center.")]),
]


def main(out_dir, voice="am_michael", speed=1.0):
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    words = {}
    for i, (said, _) in enumerate(LINES, 1):
        chunks, toks, t0 = [], [], 0.0
        for r in pipe(said, voice=voice, speed=speed):
            a = np.asarray(r.audio, dtype=np.float32)
            for t in (r.tokens or []):
                if t.start_ts is not None:
                    toks.append((t.text, round(t0 + t.start_ts, 3), round(t0 + (t.end_ts or t.start_ts), 3)))
            chunks.append(a); t0 += len(a) / 24000
        audio = np.concatenate(chunks)
        idx = np.where(np.abs(audio) > 0.01)[0]
        a0 = max(idx[0] - 600, 0)
        sf.write(out / f"line{i}.wav", audio[a0: idx[-1] + 2400], 24000)
        words[i] = [(w, round(s - a0 / 24000, 3), round(e - a0 / 24000, 3)) for w, s, e in toks]
        print(i, f"{(idx[-1] + 2400 - a0) / 24000:.2f} s", " ".join(f"{k}:{w}" for k, (w, _, _) in enumerate(toks)))
    json.dump(words, open(out / "words.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], *(sys.argv[2:3] or []))
