#!/usr/bin/env python3
"""Calm 'robot lab' backing track, generated from scratch (no samples): pads, a plucked arpeggio,
soft ticks and a sub pulse. music.py SECONDS OUT.wav"""
import sys, wave
import numpy as np
SR = 44100
dur = float(sys.argv[1]); out = sys.argv[2]
n = int(dur * SR); t = np.arange(n) / SR
rng = np.random.default_rng(7)
bpm = 84.0; beat = 60.0 / bpm; bar = 4 * beat
def midi(m): return 440.0 * 2 ** ((m - 69) / 12)
# Am9 - Fmaj7 - Cmaj7 - G6, slow
prog = [[57, 64, 67, 71, 72], [53, 60, 64, 67, 69], [48, 55, 59, 64, 67], [55, 59, 62, 64, 67]]
mix = np.zeros(n); left = np.zeros(n); right = np.zeros(n)
def env_ad(length, a, d):
    e = np.ones(length)
    ai = max(1, int(a * SR)); di = max(1, int(d * SR))
    e[:ai] = np.linspace(0, 1, ai)
    if di < length: e[-di:] = np.linspace(1, 0, di)
    return e
# pads: detuned saws, low-passed by a one-pole filter, 2 bars per chord
def lp(x, fc):
    a = np.exp(-2 * np.pi * fc / SR); y = np.empty_like(x); s = 0.0
    for i in range(len(x)):
        s = (1 - a) * x[i] + a * s; y[i] = s
    return y
chord_len = 2 * bar
k = 0; start = 0.0
pad = np.zeros(n)
while start < dur:
    ch = prog[k % len(prog)]
    i0 = int(start * SR); i1 = min(n, int((start + chord_len + 1.0) * SR))
    tt = np.arange(i1 - i0) / SR
    seg = np.zeros(i1 - i0)
    for m in ch:
        f = midi(m)
        for det in (-0.12, 0.0, 0.11):
            ph = 2 * np.pi * f * (1 + det / 100) * tt + rng.uniform(0, 6.28)
            seg += 0.5 * np.sin(ph) + 0.18 * np.sin(2 * ph) + 0.08 * np.sin(3 * ph)
    seg *= env_ad(len(seg), 1.2, 1.4) / (len(ch) * 3)
    pad[i0:i1] += seg
    start += chord_len; k += 1
pad = lp(pad, 900.0)
# arpeggio: soft plucks on eighth notes, chord tones an octave up, sparse
arp = np.zeros(n)
step = beat / 2; s = 4 * bar  # starts after 4 bars
pattern = [0, 2, 4, 3, 1, 3, 2, 4]
j = 0
while s < dur - 2:
    ch = prog[int(s // chord_len) % len(prog)]
    if (j % 16) not in (7, 15):
        m = ch[pattern[j % 8] % len(ch)] + 12
        f = midi(m); L = int(0.9 * SR); i0 = int(s * SR); i1 = min(n, i0 + L)
        tt = np.arange(i1 - i0) / SR
        e = np.exp(-tt * 5.0)
        tone = (np.sin(2 * np.pi * f * tt) + 0.3 * np.sin(4 * np.pi * f * tt) * np.exp(-tt * 9)) * e
        arp[i0:i1] += 0.16 * tone
    s += step; j += 1
# ticks: filtered noise clicks on off-beats, and a soft sub pulse on beats 1 and 3
ticks = np.zeros(n); sub = np.zeros(n)
s = 8 * bar; b = 0
while s < dur - 4:
    i0 = int(s * SR)
    if b % 2 == 1:
        L = int(0.05 * SR); i1 = min(n, i0 + L)
        nz = rng.standard_normal(i1 - i0) * np.exp(-np.arange(i1 - i0) / SR * 90)
        nz = np.diff(np.concatenate([[0], nz]))  # brighter
        ticks[i0:i1] += 0.05 * nz
    if b % 4 in (0, 2):
        L = int(0.5 * SR); i1 = min(n, i0 + L); tt = np.arange(i1 - i0) / SR
        sub[i0:i1] += 0.22 * np.sin(2 * np.pi * 52 * tt * (1 + 0.6 * np.exp(-tt * 30))) * np.exp(-tt * 7)
    s += beat; b += 1
# occasional 'lab' blips
blips = np.zeros(n)
for bt in np.arange(6 * bar, dur - 3, 3 * bar):
    for q, m in enumerate((84, 88, 91)):
        i0 = int((bt + q * 0.09) * SR); L = int(0.08 * SR); tt = np.arange(L) / SR
        blips[i0:i0 + L] += 0.05 * np.sin(2 * np.pi * midi(m) * tt) * np.exp(-tt * 40)
mono = pad * 0.9 + sub + ticks
left = mono + arp * 0.9 + blips * 0.6
right = mono + np.roll(arp, int(0.012 * SR)) * 0.9 + blips
# fade in and out
fade = np.ones(n); fi = int(2.5 * SR); fo = int(4 * SR)
fade[:fi] = np.linspace(0, 1, fi); fade[-fo:] = np.linspace(1, 0, fo)
st = np.stack([left * fade, right * fade], axis=1)
st /= np.max(np.abs(st)) + 1e-9
st *= 0.85
w = wave.open(out, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((st * 32767).astype(np.int16).tobytes()); w.close()
print("ok", out, dur)
