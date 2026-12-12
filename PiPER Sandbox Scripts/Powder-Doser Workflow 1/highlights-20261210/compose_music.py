"""Original music for the 10 Dec 2026 Short: 120 BPM synthwave in A minor, 32 bars (2 s each).

The sections follow the edit (bar n starts at 2(n-1) s): intro, the earlier runs, test 1 and test 2's
first try (groove), test 2's start (crash, four on the floor), a breakdown under the real-time drop,
full energy under the 60x stretch, tension under leg 31 in real time, an impact on the stop (bar 28,
54 s), then a resolve under the end card.

Writes music.mid (pad, arp, bass, lead), drums.mid (FluidR3's TR-808 kit) and kick.mid (the
sidechain key). Render each with FluidSynth and FluidR3_GM, and mix_music() in make_short.py
pumps the synths off the kick.
"""
import mido

BPM, TPB = 120, 480
BAR, BEAT, S16 = 4 * TPB, TPB, TPB // 4
CH = {  # name: (root, pad voicing, 8-note arpeggio)
    "Am": (33, [57, 60, 64, 67, 71], [69, 72, 76, 79, 83, 79, 76, 72]),
    "F": (29, [53, 57, 60, 64, 67], [65, 69, 72, 76, 79, 76, 72, 69]),
    "C": (36, [55, 60, 64, 67, 71], [67, 72, 76, 79, 83, 79, 76, 72]),
    "G": (31, [55, 59, 62, 64, 69], [67, 71, 74, 76, 79, 76, 74, 71]),
}
CHORDS = ["Am", "F", "C", "G", "Am", "F", "C", "G", "Am", "F",   # 1-10: intro, stills, test 1, try 1
          "Am", "F", "C", "G", "G",                                # 11-15: test 2 starts; real-time drop
          "Am", "F", "C", "G", "Am", "F", "C", "G", "Am",          # 16-24: the 60x stretch
          "F", "F", "G", "Am",                                     # 25-28: leg 31, the stop at bar 28
          "F", "C", "Am", "Am"]                                    # 29-32: end card, ring out
SECTION = {}
for b in range(1, 33):
    SECTION[b] = ("intro" if b <= 2 else "stills" if b <= 4 else "groove" if b <= 10 else
                  "drop" if b <= 12 else "break" if b <= 15 else "full" if b <= 24 else
                  "tension" if b <= 27 else "impact" if b == 28 else "end")
LEAD = {  # bar: [(beat, beats, note)]
    19: [(0, 1, 74), (1, .5, 76), (1.5, .5, 74), (2, 1, 71), (3, 1, 67)],
    20: [(0, 1.5, 69), (1.5, .5, 72), (2, 1, 76), (3, 1, 79)],
    21: [(0, 1.5, 77), (1.5, .5, 76), (2, 1, 72), (3, 1, 69)],
    22: [(0, 1.5, 76), (1.5, .5, 74), (2, 2, 72)],
    23: [(0, 1, 74), (1, 1, 71), (2, 1, 67), (3, .5, 69), (3.5, .5, 71)],
    24: [(0, 3, 69)],
}


def track(mid, ch, program, name, reverb=60, chorus=30):
    t = mido.MidiTrack(); mid.tracks.append(t)
    t.append(mido.MetaMessage("track_name", name=name))
    t.append(mido.Message("program_change", channel=ch, program=program, time=0))
    t.append(mido.Message("control_change", channel=ch, control=91, value=reverb, time=0))
    t.append(mido.Message("control_change", channel=ch, control=93, value=chorus, time=0))
    return t


def write(t, ch, events):
    """events: (start tick, length ticks, note, velocity) -> delta-timed note on/off."""
    msgs = []
    for s, d, n, v in events:
        msgs += [(int(s), 1, n, max(1, min(127, int(v)))), (int(s + d), 0, n, 0)]
    msgs.sort(key=lambda m: (m[0], m[1]))
    now = 0
    for tick, on, n, v in msgs:
        t.append(mido.Message("note_on" if on else "note_off", channel=ch, note=n, velocity=v, time=tick - now))
        now = tick


def new_file():
    mid = mido.MidiFile(ticks_per_beat=TPB)
    tempo = mido.MidiTrack(); mid.tracks.append(tempo)
    tempo.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM)))
    return mid


def main():
    pad, arp, bass, lead, drums, kick = [], [], [], [], [], []
    for b in range(1, 33):
        s, c = (b - 1) * BAR, SECTION[b]
        root, voicing, pattern = CH[CHORDS[b - 1]]
        # pad: every bar but the impact's gap and the last ring-out
        if c != "impact":
            vel = {"intro": 38, "stills": 44, "break": 58, "tension": 54, "end": 46}.get(c, 42)
            pad += [(s, BAR - 8, n, vel) for n in voicing]
        else:
            pad += [(s, BAR // 2, n, 30) for n in voicing]
        # arpeggio: 16ths, softer in the intro, breakdown and end
        if c in ("intro", "stills", "groove", "drop", "break", "full", "end") and b < 32:
            step = S16 if c not in ("end",) else 2 * S16
            n_steps = BAR // step
            for k in range(n_steps):
                if c == "intro" and b == 1 and k < 8:
                    continue
                v = {"intro": 26 + k, "stills": 40, "break": 42, "end": 32}.get(c, 46) + (8 if k % 4 == 0 else 0)
                arp.append((s + k * step, step - 20, pattern[k % 8], v))
        # bass
        if c in ("stills", "groove", "drop", "full"):
            line = [0, 0, 12, 0, 0, 0, 12, 0] if c != "full" else [0, 0, 12, 0, 0, 12, 0, 7]
            for k, off in enumerate(line):
                bass.append((s + k * 2 * S16, 2 * S16 - 30, root + off, 70 if k % 2 == 0 else 56))
        elif c == "break":
            bass += [(s, BAR // 2 - 20, root, 68), (s + BAR // 2, BAR // 2 - 20, root, 60)]
        elif c == "tension":
            for k in range(8):
                bass.append((s + k * 2 * S16, 2 * S16 - 40, 33 if b < 27 else 31, 50 + (b - 25) * 8 + k))
        elif c == "impact":
            bass.append((s, BAR, 21 + 12, 110))       # A1, long
        elif c == "end" and b < 32:
            bass.append((s, BAR - 20, root, 56))
        # lead
        for beat, beats, n in LEAD.get(b, []):
            lead.append((s + beat * BEAT, beats * BEAT - 30, n, 64))
        # drums (TR-808 kit): 36 kick, 39 clap, 38 snare, 42 closed hat, 46 open hat, 49 crash
        K = []
        if c == "groove":
            K = [0, 8, 10]
            drums += [(s + 4 * S16, S16, 39, 70), (s + 12 * S16, S16, 39, 74)]
            drums += [(s + k * S16, S16, 42, 46 if k % 2 else 30) for k in range(0, 16, 1)]
        elif c == "stills":
            drums += [(s + k * 2 * S16, S16, 42, 34 if k % 2 else 26) for k in range(8)]
        elif c in ("drop", "full"):
            K = [0, 4, 8, 12]
            drums += [(s + 4 * S16, S16, 39, 80), (s + 12 * S16, S16, 39, 84)]
            drums += [(s + k * S16, S16, 42, 52 if k % 2 else 34) for k in range(16) if k % 4 != 2]
            drums += [(s + k * S16, 2 * S16, 46, 50) for k in (2, 6, 10, 14)]
        elif c == "break":                             # half time: kick on 1 and 3, soft clap on 3
            K = [0, 8]
            drums += [(s + k * 2 * S16, S16, 42, 36 if k % 2 else 28) for k in range(8)]
            drums.append((s + 8 * S16, S16, 39, 50))
        elif c == "tension":
            drums += [(s + k * S16, S16, 42, 22 + (b - 25) * 8 + (6 if k % 4 == 0 else 0)) for k in range(16)]
        elif c == "end" and b == 29:
            K = [0]
        if b in (3, 11, 16, 28):
            drums.append((s, BAR, 49, 96 if b != 3 else 70))
        if b in (10, 27):                              # snare roll into test 2's start and into the stop
            first = 12 if b == 10 else 8
            drums += [(s + k * S16, S16, 38, 50 + (k - first) * 8) for k in range(first, 16)]
        if b == 28:
            K = [0]
        for k in K:
            v = 108 if k == 0 else 96
            drums.append((s + k * S16, S16 * 2, 36, v)); kick.append((s + k * S16, S16 * 2, 36, v))

    mid = new_file()
    write(track(mid, 0, 89, "pad", reverb=90, chorus=60), 0, pad)          # Pad 2 (warm)
    write(track(mid, 1, 81, "arp", reverb=70, chorus=40), 1, arp)          # Lead 2 (sawtooth)
    write(track(mid, 2, 38, "bass", reverb=10, chorus=0), 2, bass)         # Synth Bass 1
    write(track(mid, 3, 80, "lead", reverb=80, chorus=50), 3, lead)        # Lead 1 (square)
    mid.save("music.mid")
    for name, ev in (("drums.mid", drums), ("kick.mid", kick)):
        m = new_file()
        write(track(m, 9, 25, "drums", reverb=30, chorus=0), 9, ev)       # TR-808 kit
        m.save(name)
    print("bars 32, seconds", 32 * 4 * 60 / BPM)


if __name__ == "__main__":
    main()
