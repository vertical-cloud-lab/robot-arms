"""Original music for the Short of the long cycle test: 120 BPM in E minor, 2 s bars, so the cuts
fall on bar lines. Calm under the explanation (bars 1-16, 0-32 s), full under the hyperspeed
(bars 17-25, 32-50 s), a tape stop as the arm comes to rest (48.6-50 s), then a resolve under
the end card (bars 26-29, 50-58 s, ending on E minor).

Writes main.mid (pad, marimba, arp, bass, lead), drums.mid (FluidR3's TR-808 kit), kick.mid (the
sidechain key) and end.mid, renders them with FluidSynth and FluidR3_GM, pumps the synths off the
kick, applies the tape stop, and writes theme.wav (48 kHz stereo, 58 s).
Run: python compose_music.py OUT_DIR   (needs fluidsynth, fluid-soundfont-gm, ffmpeg, mido, numpy, soundfile)
"""
import subprocess
import sys
from pathlib import Path

import mido

BPM, TPB = 120, 480
BAR, BEAT, S16 = 4 * TPB, TPB, TPB // 4
SR, END = 48000, 58.0
HYPER, REST = 17, 26                 # bars: the hyperspeed starts (32 s); the arm is at rest (50 s)
TAPE_STOP = (48.6, 50.0)             # s: the music winds down to a stop as the arm parks
SF2 = "/usr/share/sounds/sf2/FluidR3_GM.sf2"
# name: (bass, pad voicing, marimba 8ths, arp tones)
CH = {
    "Em9": (40, [52, 55, 59, 62, 66], [64, 71, 67, 74, 71, 67, 66, 71], [76, 79, 83, 86]),
    "Cmaj7": (36, [48, 55, 59, 62, 64], [64, 71, 67, 72, 71, 67, 64, 67], [76, 79, 83, 84]),
    "G": (43, [50, 55, 59, 62, 69], [62, 71, 67, 74, 71, 67, 69, 71], [74, 79, 83, 86]),
    "D/F#": (42, [50, 57, 62, 64, 66], [62, 69, 66, 74, 69, 66, 64, 69], [74, 78, 81, 86]),
}
LOOP = ["Em9", "Cmaj7", "G", "D/F#"]
ENDING = ["Cmaj7", "G", "D/F#", "Em9"]          # bars 26-29
LEAD = {  # bar: [(beat, beats, note)], a hook under the silent stretch of the hyperspeed
    19: [(0, 1, 71), (1, .5, 74), (1.5, .5, 76), (2, 1, 78), (3, 1, 76)],
    20: [(0, 1.5, 79), (1.5, .5, 78), (2, 1, 76), (3, 1, 71)],
    21: [(0, 1, 74), (1, .5, 76), (1.5, .5, 74), (2, 1, 71), (3, 1, 67)],
    22: [(0, 1.5, 69), (1.5, .5, 71), (2, 2, 74)],
    23: [(0, 1, 71), (1, .5, 74), (1.5, .5, 76), (2, 1, 78), (3, 1, 83)],
    24: [(0, 3, 79), (3, 1, 78)],
}


def section(b):
    return ("intro" if b <= 2 else "verse" if b <= 15 else "build" if b == 16 else
            "hyper" if b < REST else "end")


def new_file():
    mid = mido.MidiFile(ticks_per_beat=TPB)
    t = mido.MidiTrack(); mid.tracks.append(t)
    t.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM)))
    return mid


def add(mid, ch, program, name, events, reverb=60, chorus=20, pan=64):
    t = mido.MidiTrack(); mid.tracks.append(t)
    t.append(mido.MetaMessage("track_name", name=name))
    t.append(mido.Message("program_change", channel=ch, program=program, time=0))
    for cc, v in ((91, reverb), (93, chorus), (10, pan)):
        t.append(mido.Message("control_change", channel=ch, control=cc, value=v, time=0))
    msgs = []
    for s, d, n, v in events:
        msgs += [(int(s), 1, n, max(1, min(127, int(v)))), (int(s + d), 0, n, 0)]
    msgs.sort(key=lambda m: (m[0], m[1]))
    now = 0
    for tick, on, n, v in msgs:
        t.append(mido.Message("note_on" if on else "note_off", channel=ch, note=n, velocity=v, time=tick - now))
        now = tick


def compose():
    pad, mar, arp, bass, lead, drums, kick = [], [], [], [], [], [], []
    for b in range(1, REST):
        s, c = (b - 1) * BAR, section(b)
        root, voicing, pattern, tones = CH[LOOP[(b - 1) % 4]]
        pad += [(s, BAR - 10, n, {"intro": 40, "verse": 44, "build": 52, "hyper": 50}[c]) for n in voicing]
        # marimba: 8ths; sparse in the intro
        for k in range(8):
            if c == "intro" and (b == 1 and k < 4 or k % 2):
                continue
            v = {"intro": 46, "verse": 54, "build": 60, "hyper": 58}[c] + (10 if k in (0, 3, 6) else 0)
            mar.append((s + k * 2 * S16, 2 * S16 - 20, pattern[k], v))
        # saw arp, 16ths, only under the hyperspeed (and creeping in on the build)
        if c in ("hyper", "build"):
            order = [0, 1, 2, 3, 2, 1, 2, 3, 0, 1, 2, 3, 2, 3, 1, 2]
            for k in range(16):
                if c == "build" and k < 8:
                    continue
                v = (34 + 2 * k if c == "build" else 44) + (8 if k % 4 == 0 else 0)
                arp.append((s + k * S16, S16 - 15, tones[order[k]], v))
        # bass
        if c == "verse":
            bass += [(s, BAR // 2 - 30, root, 72), (s + BAR // 2, BAR // 4 - 30, root, 62),
                     (s + 3 * BAR // 4, BAR // 4 - 30, root + 12, 58)]
        elif c == "build":
            bass += [(s + k * 2 * S16, 2 * S16 - 40, root, 60 + 4 * k) for k in range(8)]
        elif c == "hyper":
            line = [0, 0, 12, 0, 0, 12, 0, 7]
            bass += [(s + k * 2 * S16, 2 * S16 - 40, root + o, 80 if k % 2 == 0 else 66) for k, o in enumerate(line)]
        for beat, beats, n in LEAD.get(b, []):
            lead.append((s + int(beat * BEAT), int(beats * BEAT) - 30, n, 70))
        # drums, TR-808 kit: 36 kick, 38 snare, 39 clap, 42 closed hat, 46 open hat, 49 crash, 70 maracas
        K = []
        if c == "verse":
            K = [0, 8] if b >= 3 else []
            drums += [(s + k * 2 * S16, S16, 70, 40 if k % 2 else 28) for k in range(8)]
            drums.append((s + 12 * S16, S16, 39, 46))
        elif c == "build":
            K = [0, 4, 8, 12]
            drums += [(s + k * S16, S16, 38, 40 + (k - 4) * 6) for k in range(4, 16)]
        elif c == "hyper":
            K = [0, 4, 8, 12]
            drums += [(s + 4 * S16, S16, 39, 86), (s + 12 * S16, S16, 39, 90)]
            drums += [(s + k * S16, S16, 42, 54 if k % 2 else 34) for k in range(16) if k % 4]
            drums += [(s + k * S16, 2 * S16, 46, 52) for k in (2, 6, 10, 14)]
        if b in (HYPER, HYPER + 4):
            drums.append((s, BAR, 49, 100))
        for k in K:
            v = 108 if k == 0 else (98 if c == "hyper" else 84)
            drums.append((s + k * S16, 2 * S16, 36, v)); kick.append((s + k * S16, 2 * S16, 36, v))
    # the end card, from its own t = 0 (50 s): ring out on E minor
    e_pad, e_mar, e_bass, e_str, e_drm = [], [], [], [], []
    for i, name in enumerate(ENDING):
        s = i * BAR
        root, voicing, pattern, _ = CH[name]
        last = i == len(ENDING) - 1
        e_pad += [(s, (2 * BAR if last else BAR) - 10, n, 46) for n in voicing]
        e_str += [(s, (2 * BAR if last else BAR) - 10, n + 12, 40) for n in voicing[1:4]]
        e_bass.append((s, (2 * BAR if last else BAR) - 40, root, 64))
        for k in range(8 if not last else 1):
            if k % 2 and not last:
                continue
            e_mar.append((s + k * 2 * S16, 2 * S16, pattern[k], 52 + (8 if k == 0 else 0)))
        if last:
            e_mar += [(s + 0, BAR, 76, 56), (s + BEAT, BAR, 79, 50), (s + 2 * BEAT, BAR, 83, 46)]
    e_drm.append((0, BAR, 36, 96))
    e_drm.append((0, 2 * BAR, 49, 64))
    return dict(pad=pad, mar=mar, arp=arp, bass=bass, lead=lead, drums=drums, kick=kick,
                e_pad=e_pad, e_mar=e_mar, e_bass=e_bass, e_str=e_str, e_drm=e_drm)


def write_midis(out):
    ev = compose()
    m = new_file()
    add(m, 0, 89, "pad", ev["pad"], reverb=90, chorus=60)            # Pad 2 (warm)
    add(m, 1, 12, "marimba", ev["mar"], reverb=55, chorus=10, pan=52)  # Marimba
    add(m, 2, 81, "arp", ev["arp"], reverb=70, chorus=40, pan=78)      # Lead 2 (sawtooth)
    add(m, 3, 38, "bass", ev["bass"], reverb=8, chorus=0)              # Synth Bass 1
    add(m, 4, 80, "lead", ev["lead"], reverb=80, chorus=50)            # Lead 1 (square)
    m.save(out / "main.mid")
    for name, key in (("drums", "drums"), ("kick", "kick")):
        d = new_file(); add(d, 9, 25, name, ev[key], reverb=25, chorus=0); d.save(out / f"{name}.mid")
    e = new_file()
    add(e, 0, 89, "pad", ev["e_pad"], reverb=100, chorus=60)
    add(e, 1, 12, "marimba", ev["e_mar"], reverb=80, chorus=10, pan=52)
    add(e, 2, 49, "strings", ev["e_str"], reverb=90, chorus=30)        # String Ensemble 2
    add(e, 3, 38, "bass", ev["e_bass"], reverb=10, chorus=0)
    add(e, 9, 25, "drums", ev["e_drm"], reverb=40, chorus=0)
    e.save(out / "end.mid")


def render(out):
    import numpy as np
    import soundfile as sf
    for n in ("main", "drums", "kick", "end"):
        subprocess.run(["fluidsynth", "-ni", "-q", "-g", "0.5", "-r", str(SR), "-F", str(out / f"{n}.wav"), SF2,
                        str(out / f"{n}.mid")], check=True)
    # the synths pumped off the kick, then the drums
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out / "main.wav"), "-i", str(out / "kick.wav"),
                    "-i", str(out / "drums.wav"), "-filter_complex",
                    "[0:a]volume=3dB[m];[1:a]volume=6dB,apad[k];"
                    "[m][k]sidechaincompress=threshold=0.05:ratio=4:attack=5:release=180:makeup=1[p];"
                    "[2:a]volume=-1dB,apad[d];[p][d]amix=inputs=2:normalize=0:duration=first,highpass=f=30[o]",
                    "-map", "[o]", "-ar", str(SR), str(out / "pumped.wav")], check=True)
    a, sr = sf.read(out / "pumped.wav", always_2d=True)
    e, _ = sf.read(out / "end.wav", always_2d=True)
    n = int(END * SR) + SR
    mix = np.zeros((n, 2))
    # tape stop: the playback rate falls linearly from 1 to 0 over TAPE_STOP
    t0, t1 = (int(x * SR) for x in TAPE_STOP)
    mix[:t0] = a[:t0]
    k = np.arange(t1 - t0) / SR
    d = TAPE_STOP[1] - TAPE_STOP[0]
    pos = t0 + (k - k * k / (2 * d)) * SR                 # integral of rate(t) = 1 - t/d
    for c in range(2):
        mix[t0:t1, c] = np.interp(pos, np.arange(len(a)), a[:, c])
    fade = np.ones(t1 - t0); fade[-int(0.25 * SR):] = np.linspace(1, 0, int(0.25 * SR))
    mix[t0:t1] *= fade[:, None]
    s = int((REST - 1) * 2 * SR)                          # the end card's music from 50 s
    m = min(len(e), n - s)
    mix[s:s + m] += 0.9 * e[:m]
    mix = mix[:int(END * SR)]
    f = int(1.8 * SR); mix[-f:] *= np.linspace(1, 0, f)[:, None]
    mix *= 0.89 / max(np.abs(mix).max(), 1e-6)
    sf.write(out / "theme.wav", mix.astype(np.float32), SR, subtype="PCM_24")
    print(f"theme.wav: {len(mix) / SR:.1f} s, bars {REST + 3}, tape stop {TAPE_STOP}")


if __name__ == "__main__":
    o = Path(sys.argv[1]); o.mkdir(parents=True, exist_ok=True)
    write_midis(o)
    render(o)
