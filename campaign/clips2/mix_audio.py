#!/usr/bin/env python3
"""Mix narration (at the cue times) over the generated music, ducking the music under speech."""
import json, wave, subprocess, sys
import numpy as np
SR = 44100
cues = json.load(open("/tmp/vid/cues.json")); total = cues["total"]
subprocess.run(["python3", "/tmp/vid/music.py", str(total), "/tmp/vid/music.wav"], check=True)
w = wave.open("/tmp/vid/music.wav"); m = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2) / 32768.0
n = int(total * SR); m = m[:n] if len(m) >= n else np.vstack([m, np.zeros((n - len(m), 2))])
voice = np.zeros(n); active = np.zeros(n)
for at, key in cues["cues"]:
    v = wave.open(f"/tmp/vid/tts/{key}.wav"); sr = v.getframerate()
    x = np.frombuffer(v.readframes(v.getnframes()), np.int16) / 32768.0
    xs = np.interp(np.arange(int(len(x) * SR / sr)) * sr / SR, np.arange(len(x)), x)
    i0 = int(at * SR); i1 = min(n, i0 + len(xs)); voice[i0:i1] += xs[: i1 - i0]; active[i0:i1] = 1
# duck: smooth the activity envelope (0.25 s attack / 0.6 s release)
env = np.zeros(n); a, r = 1 / (0.25 * SR), 1 / (0.6 * SR); e = 0.0
for i in range(0, n, 64):
    tgt = active[i]; step = (a if tgt > e else r) * 64
    e = min(tgt, e + step) if tgt > e else max(tgt, e - step); env[i:i + 64] = e
gain = 0.55 - 0.33 * env
mix = m * gain[:, None] + (voice * 0.95)[:, None]
mix /= max(1.0, np.max(np.abs(mix)) / 0.95)
out = wave.open("/tmp/vid/mix.wav", "wb"); out.setnchannels(2); out.setsampwidth(2); out.setframerate(SR)
out.writeframes((mix * 32767).astype(np.int16).tobytes()); out.close()
print("mix ok", round(total, 1), "s")
