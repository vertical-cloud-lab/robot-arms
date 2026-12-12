"""Narration for the 10 Dec 2026 Short: Kokoro-82M (Apache-2.0), voice af_heart.

Writes line1.wav..line7.wav (24 kHz, trimmed) and words.json, the word times Kokoro reports,
which make_short.py uses for the captions.
Run: python narration.py OUT_DIR
"""
import json
import sys
from pathlib import Path

# (what the voice says, what the caption shows)
LINES = [
    ("How many times can Piper move this auger before something goes wrong?",
     "How many times can PiPER move this auger before something goes wrong?"),
    ("First, four single runs. All graded A.",
     "First, four single runs. All graded A."),
    ("Test one looped it. The auger crept about eight millimeters a cycle, until its gear jammed on a clip.",
     "Test 1 looped it. The auger crept about 8 mm a cycle, until its gear jammed on a clip."),
    ("For test two, the camera checks every drop, and re-aims the next pick.",
     "For test 2, the camera checks every drop, and re-aims the next pick."),
    ("Thirty legs in twenty minutes. The gear stayed within four and a half millimeters of center.",
     "30 legs in 20 minutes. The gear stayed within 4.5 mm of center."),
    ("Then, on leg thirty-one, a sudden jump in wrist current tripped the spike check, and Piper stopped itself.",
     "Then, on leg 31, a sudden jump in wrist current tripped the spike check, and PiPER stopped itself."),
    ("Fifteen full cycles. Next, let it run until it really fails.",
     "15 full cycles. Next: let it run until it really fails."),
]


def main(out_dir, voice="af_heart", speed=1.0):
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
        print(i, f"{(idx[-1] + 2400 - a0) / 24000:.2f} s", " ".join(w for w, _, _ in toks))
    json.dump(words, open(out / "words.json", "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
