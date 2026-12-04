"""A 27.5 s calm theme for a robotics-lab highlight: 96 BPM, 11 bars of 4/4 in D major.
Warm pad chords, an electric-piano arpeggio, a finger bass and very soft hats."""
import mido

BPM, TPB = 96, 480
BAR = 4 * TPB
# (bass root, chord tones for pad, arpeggio tones) per bar
D, Bm, G, Em, A = 38, 35, 31, 40, 33
chords = [
    (D,  [62, 66, 69, 73, 76], [62, 66, 69, 73, 76, 73, 69, 66]),   # Dmaj9
    (D,  [62, 66, 69, 73, 76], [62, 69, 73, 76, 78, 76, 73, 69]),
    (Bm, [59, 62, 66, 69, 73], [59, 66, 69, 73, 74, 73, 69, 66]),   # Bm9
    (Bm, [59, 62, 66, 69, 73], [62, 66, 69, 73, 78, 73, 69, 66]),
    (G,  [59, 62, 66, 67, 71], [55, 62, 66, 71, 74, 71, 66, 62]),   # Gmaj7
    (G,  [59, 62, 66, 67, 71], [59, 62, 67, 71, 78, 71, 67, 62]),
    (Em, [59, 62, 66, 67, 71], [55, 59, 62, 66, 71, 66, 62, 59]),   # Em9
    (A,  [57, 62, 64, 67, 71], [57, 62, 64, 69, 71, 69, 64, 62]),   # A13sus
    (D,  [62, 66, 69, 73, 76], [62, 66, 69, 73, 76, 73, 69, 66]),   # Dmaj9
    (G,  [59, 62, 66, 69, 71], [55, 62, 66, 69, 74, 69, 66, 62]),   # Gmaj9
    (D,  [62, 66, 69, 73, 76], [62, 66, 69, 73, 76]),               # Dmaj9, ring out
]

mid = mido.MidiFile(ticks_per_beat=TPB)
def track(ch, program, name):
    t = mido.MidiTrack(); mid.tracks.append(t)
    t.append(mido.MetaMessage("track_name", name=name))
    if ch != 9:
        t.append(mido.Message("program_change", channel=ch, program=program, time=0))
    t.append(mido.Message("control_change", channel=ch, control=91, value=70, time=0))  # reverb send
    return t

def add_notes(t, ch, events):
    """events: (start_tick, dur_tick, note, vel). Write as delta-timed on/off messages."""
    msgs = []
    for s, d, n, v in events:
        msgs.append((s, 1, n, v)); msgs.append((s + d, 0, n, 0))
    msgs.sort(key=lambda m: (m[0], m[1]))
    now = 0
    for tick, on, n, v in msgs:
        t.append(mido.Message("note_on" if on else "note_off", channel=ch, note=n, velocity=v, time=tick - now))
        now = tick

tempo = mido.MidiTrack(); mid.tracks.append(tempo)
tempo.append(mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(BPM)))

pad = track(0, 89, "pad")            # Pad 2 (warm)
ep = track(1, 4, "e-piano")          # Electric Piano 1
bass = track(2, 33, "bass")          # Electric Bass (finger)
hats = track(9, 0, "drums")

pad_ev, ep_ev, bass_ev, dr_ev = [], [], [], []
for i, (root, tones, arp) in enumerate(chords):
    b = i * BAR
    last = i == len(chords) - 1
    pad_ev += [(b, BAR * (2 if last else 1) - 10, n, 44 if i else 30) for n in tones]
    if i >= 1:                                   # arpeggio from bar 2
        step = TPB // 2
        for k, n in enumerate(arp):
            vel = 46 + (8 if k % 4 == 0 else 0) - (10 if last else 0)
            ep_ev.append((b + k * step, step * (6 if last and k == len(arp) - 1 else 2), n + 12, vel))
    if 2 <= i:                                   # bass from bar 3
        if last:
            bass_ev.append((b, BAR * 2, root, 58))
        else:
            bass_ev += [(b, int(TPB * 1.5), root, 62), (b + int(TPB * 1.5), TPB // 2, root + 12, 44),
                        (b + 2 * TPB, 2 * TPB - 20, root + 7 if i % 2 else root, 54)]
    if 2 <= i <= 9:                              # light pulse, bars 3-10
        for k in range(8):
            dr_ev.append((b + k * TPB // 2, TPB // 4, 42, 30 if k % 2 else 38))   # closed hat
        dr_ev += [(b, TPB // 2, 36, 52), (b + 2 * TPB + TPB // 2, TPB // 2, 36, 40)]  # soft kick
        if i % 2:
            dr_ev.append((b + 3 * TPB, TPB // 2, 37, 30))                          # side stick

add_notes(pad, 0, pad_ev); add_notes(ep, 1, ep_ev); add_notes(bass, 2, bass_ev); add_notes(hats, 9, dr_ev)
mid.save("theme.mid")
print("bars", len(chords), "seconds", len(chords) * 4 * 60 / BPM)
