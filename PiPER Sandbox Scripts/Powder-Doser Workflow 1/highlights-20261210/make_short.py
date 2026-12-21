"""Build the vertical Short of the 10 Dec 2026 auger tests (1080x1920, 30 fps, 62 s).

Mostly cycle test 2 (31 legs): its start, a push into the clips in real time, legs 3-30 at 63x,
and leg 31's stop in real time. Before it: a teaser, the four single runs from earlier in the day
(stills), cycle test 1 at 52x and test 2's first try at 92x. Each test gets a START and a STOP
banner with its time (MST), and every shot keeps a clock, a speed badge and a leg counter. Under
the picture, a gauge shows where the gear sat between the clips after each push.

Inputs:
  --videos  folder with mpzy's three cycle-test recordings (they stay on mpzy, not in the repo):
            20261210T235549Z.ts (test 1), 20261211T005500Z.ts (test 2, first try),
            20261211T010254Z.ts (test 2)
  --vo      narration.py's folder (line1.wav..line7.wav, words.json)
  --music   theme.wav (compose_music.py, FluidSynth, mix_music below)
  the stills, cycles.csv and gear readings already in this repo

Every shot is cropped to the arm's cell (VCROP), so the room around the table isn't in it.
Needs ffmpeg with libass, and the Inter and DejaVu fonts.
Run: python make_short.py --videos DIR --vo vo --music theme.wav --out short.mp4
"""
import argparse
import csv
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
W1 = HERE.parent                                   # Powder-Doser Workflow 1/
sys.path.insert(0, str(W1))
import settings as S  # noqa: E402

FPS, END = 30, 62.0
PANEL_Y, PANEL_W, PANEL_H = 330, 1080, 960
VCROP = "840:747:560:170"                          # 1920x1080 video -> the arm's cell
SCROP = "700:622:467:142"                          # the 1600x900 stills -> the same region
MST = dt.timezone(dt.timedelta(hours=-7), "MST")

VIDEOS = {  # name: (file, first frame UTC, cycles.csv)
    "t1": ("20261210T235549Z.ts", "2026-12-10T23:55:49.3", "session-20261210/cycles/cycles.csv"),
    "s1": ("20261211T005500Z.ts", "2026-12-11T00:55:00.8", "session-20261211/cycles/session1/cycles.csv"),
    "s2": ("20261211T010254Z.ts", "2026-12-11T01:02:54.617", "session-20261211/cycles/session2/cycles.csv"),
}
STILLS = {
    "run5": ("session-20261210/images/spot1_run05_after.jpg", "RUN 5 · 2:21 PM", "first full pick and place"),
    "run6": ("session-20261210/white-end/images/spot1_run06_after.jpg", "RUN 6 · 3:03 PM", "gripped by the white end"),
    "run7": ("session-20261210/run7/images/spot1_run07_after.jpg", "RUN 7 · 3:47 PM", "release moved 1 cm"),
    "back": ("session-20261210/back-to-clips/images/spot1_run01_after.jpg", "BOX → CLIPS · 4:25 PM", "pushed back into the clips"),
}
# (name, out start, out end, source, then src t0, src t1 in seconds into that video; or a still)
SHOTS = [
    ("teaser", 0.0, 4.0, "s2", 373.0, 493.0),
    ("run5", 4.0, 5.0, "still"), ("run6", 5.0, 6.0, "still"),
    ("run7", 6.0, 7.0, "still"), ("back", 7.0, 8.0, "still"),
    ("t1", 8.0, 14.4, "t1", 9.0, 345.0),
    ("t1jam", 14.4, 16.0, "t1", 349.0, 359.0),
    ("s1", 16.0, 20.0, "s1", 10.36, 379.4),
    ("s2start", 20.0, 24.0, "s2", 10.41, 50.0),
    ("s2push", 24.0, 30.0, "s2", 50.0, 56.0),
    ("s2fast", 30.0, 48.0, "s2", 56.0, 1195.84),
    ("s2stop", 48.0, 56.0, "s2", 1195.84, 1203.84),   # the stop (01:22:56.461 UTC) lands on 54.0 s
    ("end", 56.0, END, "end", 1207.0),
]
SECTIONS = [  # (out start, out end, title, subtitle)
    (0.0, 4.0, "CYCLES UNTIL FAILURE", "PiPER moves the auger: clips → box → clips"),
    (4.0, 8.0, "EARLIER TODAY", "4 single runs · all graded A"),
    (8.0, 16.0, "CYCLE TEST 1", "no camera between legs"),
    (16.0, 20.0, "CYCLE TEST 2 · FIRST TRY", "stopped early to fix a camera reading"),
    (20.0, 56.0, "CYCLE TEST 2", "the camera re-aims every pick"),
    (56.0, END, "10 DEC 2026", "PiPER · Powder-Doser Workflow 1"),
]
BANNERS = [  # (out start, out end, START/STOP, line 1, line 2)
    (8.0, 9.7, "START", "TEST 1 · START", "4:55:59 PM"),
    (14.5, 16.0, "STOP", "TEST 1 · STOPPED", "5:02 PM · 9 legs · gear jammed"),
    (16.0, 17.3, "START", "TEST 2, FIRST TRY · START", "5:55:11 PM"),
    (18.6, 20.0, "STOP", "STOPPED EARLY", "6:01 PM · 9 legs"),
    (20.0, 22.2, "START", "TEST 2 · START", "6:03:05 PM"),
    (54.0, 56.0, "STOP", "TEST 2 · STOPPED ITSELF", "6:22:56 PM · leg 31"),
]
NARRATION_AT = [0.25, 4.3, 8.5, 20.4, 30.6, 49.0, 57.0]   # line 6's "stopped" lands on the stop
CAPTIONS = {  # line: [(index of the first spoken word, caption text)]
    1: [(0, "How many times can PiPER"), (5, "move this auger"), (8, "before something goes wrong?")],
    2: [(0, "First, four single runs."), (6, "All graded A.")],
    3: [(0, "Test 1 looped it."), (5, "The auger crept about 8 mm a cycle,"), (14, "until its gear jammed on a clip.")],
    4: [(0, "For test 2, the camera"), (6, "checks every drop,"), (10, "and re-aims the next pick.")],
    5: [(0, "30 legs in 20 minutes."), (6, "The gear stayed"), (9, "within 4.5 mm of center.")],
    6: [(0, "Then, on leg 31,"), (6, "a sudden jump in wrist current"), (12, "tripped the spike check,"),
        (16, "and PiPER stopped itself.")],
    7: [(0, "15 full cycles."), (4, "Next: let it run"), (9, "until it really fails.")],
}
GEAR_FROM = {"t1": 8.0, "s1": 16.0, "s2": 20.0}     # the gauge shows from these out times


def run(cmd):
    subprocess.run(cmd, check=True)


def utc(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00") if s.endswith("Z") else s + "+00:00")


def mst(t, secs=True):
    return t.astimezone(MST).strftime("%-I:%M:%S %p" if secs else "%-I:%M %p")


def read_legs(name):
    with open(W1 / VIDEOS[name][2], newline="") as f:
        return list(csv.DictReader(f))


def gear_updates(name):
    """[(UTC, mm from midway, + toward the far clip)] after each push; the first entry may be the
    auger as it was put in. Same numbers as ../session-20261211/cycles/gear.png."""
    legs = {int(r["leg"]): r for r in read_legs(name)}
    out = []
    if name == "t1":
        rows = list(csv.DictReader(open(W1 / "session-20261210/cycles/drift.csv", newline="")))
        off = S.EDGE_TO_GEAR_MM - S.GEAR_TARGET_MM
        out.append((utc(legs[1]["start_utc"]), -31.8 + off))   # start frame (drift README)
        for r in rows:
            if r["auger_in"] == "clips" and r["edge_mm"]:
                out.append((utc(legs[int(r["leg"])]["released_utc"]), float(r["edge_mm"]) + off))
        return out
    folder = W1 / VIDEOS[name][2].rsplit("/", 1)[0]
    if name == "s1":
        out.append((utc(legs[1]["start_utc"]), -2.2))         # run_log: as it was put in
    for r in csv.DictReader(open(folder / "gear.csv", newline="")):
        if r["direction"] == "in" and r["gear_off_mm"]:
            out.append((utc(legs[int(r["leg"])]["released_utc"]), float(r["gear_off_mm"])))
    return out


# ------------------------------------------------------------------ pictures
def panel_and_backdrop(chain, darken=0.0):
    """The 1080x960 panel over a blurred, darkened copy of itself, on the 1080x1920 canvas."""
    dk = f",eq=brightness={-darken}" if darken else ""
    return (f"{chain},split[p][b];[p]null{dk}[p2];"
            "[b]scale=2160:1920,crop=1080:1920,boxblur=30:2,eq=brightness=-0.25:saturation=0.7[bg];"
            f"[bg][p2]overlay=0:{PANEL_Y},format=yuv420p")


def video_shot(src, t0, t1, dur, out):
    n, k = round(dur * FPS), (t1 - t0) / dur
    chain = (f"setpts=(PTS-STARTPTS)/{k:.6f},fps={FPS},crop={VCROP},"
             f"scale={PANEL_W}:{PANEL_H}:flags=lanczos,unsharp=5:5:0.4")
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0:.3f}", "-t", f"{t1 - t0 + 1:.3f}", "-i", str(src), "-an",
         "-filter_complex", panel_and_backdrop(chain), "-frames:v", str(n),
         "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-r", str(FPS), str(out)])
    return k


def still_shot(img, dur, out, zoom=0.06):
    n = round(dur * FPS)
    chain = (f"crop={SCROP},scale=2160:1920:flags=lanczos,"
             f"zoompan=z='1+{zoom}*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={PANEL_W}x{PANEL_H}:fps={FPS}")
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(img),
         "-filter_complex", panel_and_backdrop(chain), "-frames:v", str(n),
         "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-r", str(FPS), str(out)])


def end_shot(src, t, dur, out, work):
    n = round(dur * FPS)
    png = work / "end.png"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-i", str(src), "-frames:v", "1", str(png)])
    chain = (f"crop={VCROP},scale=2160:1920:flags=lanczos,"
             f"zoompan=z='1.0+0.05*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={PANEL_W}x{PANEL_H}:fps={FPS}")
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(png),
         "-filter_complex", panel_and_backdrop(chain, darken=0.38), "-frames:v", str(n),
         "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-r", str(FPS), str(out)])


# ------------------------------------------------------------------ overlay (ASS)
HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Brand,Inter,30,&H00D8D0C8,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,3,0,1,2,0,8,60,60,0,1
Style: Title,Inter,60,&H003FD2FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,3,0,8,40,40,0,1
Style: Sub,Inter,38,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,8,40,40,0,1
Style: Box,Inter,38,&H00FFFFFF,&H00FFFFFF,&H00181818,&H00000000,-1,0,0,0,100,100,0,0,3,12,0,7,0,0,0,1
Style: Banner,Inter,62,&H00FFFFFF,&H00FFFFFF,&H0054B91D,&H00000000,-1,0,0,0,100,100,1,0,3,22,0,5,0,0,0,1
Style: Gauge,Inter,28,&H00E0E0E0,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,2,0,5,0,0,0,1
Style: Shape,Inter,20,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Caption,Inter,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,8,70,70,1440,1
Style: Foot,Inter,28,&H00C0B8B0,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,2,60,60,46,1
Style: EndBig,Inter,92,&H003FD2FF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,2,0,1,4,0,5,40,40,0,1
Style: EndLine,Inter,46,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,5,40,40,0,1
Style: EndDim,Inter,40,&H00C8C8C8,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,3,0,5,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
GREEN, RED, YELLOW, BLUE, WHITE = "&H0054B91D&", "&H003B38E5&", "&H003FD2FF&", "&H00E07D25&", "&H00FFFFFF&"
GX, GW, GY = 160, 760, 1352              # gauge: left edge, width, track top
MM = GW / 100.0                           # px per mm over -50..+50 mm


def ass_time(s):
    s = max(s, 0.0)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


class Ass:
    def __init__(self):
        self.ev = []

    def add(self, style, a, b, text, layer=0):
        if b - a > 0.005:
            self.ev.append(f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{text}")

    def rect(self, a, b, x, y, w, h, color, alpha="00", layer=1, extra=""):
        self.add("Shape", a, b, rf"{{\an7\pos({x:.1f},{y:.1f})\1c{color}\1a&H{alpha}&\bord0\shad0{extra}\p1}}"
                 f"m 0 0 l {w:.1f} 0 {w:.1f} {h:.1f} 0 {h:.1f}{{\\p0}}", layer)

    def write(self, path):
        Path(path).write_text(HEAD + "\n".join(self.ev) + "\n", encoding="utf-8")


def gear_x(mm):
    """+ (toward the far clip) is left: on screen the far clip is up-left, the camera's clip down-right."""
    return GX + GW / 2 - max(-50.0, min(50.0, mm)) * MM


def shot_map(shot):
    """(out a, out b, video name, src t0, speed) for a video shot."""
    name, a, b, src, t0, t1 = shot
    return a, b, src, t0, (t1 - t0) / (b - a)


def overlay(ass, shots, vo_starts, words, lens):
    ass.add("Brand", 0, END, r"{\pos(540,104)}BYU VERTICAL CLOUD LAB")
    ass.add("Foot", 0, END, "github.com/vertical-cloud-lab/robot-arms · PR #83")
    for a, b, title, sub in SECTIONS:
        ass.add("Title", a, b, rf"{{\pos(540,150)\fad(120,0)}}{title}")
        ass.add("Sub", a, b, rf"{{\pos(540,232)\fad(120,0)}}{sub}")
    starts = {n: utc(v[1]) for n, v in VIDEOS.items()}
    legs = {n: read_legs(n) for n in VIDEOS}
    gears = {n: gear_updates(n) for n in VIDEOS}
    for shot in shots:
        name, a, b, kind = shot[:4]
        if kind == "still":
            _, label, what = STILLS[name]
            ass.add("Box", a, b, rf"{{\an1\pos(28,{PANEL_Y + PANEL_H - 24})}}{label}\N{{\b0\fs34}}{what}")
            ass.add("Box", a, b, rf"{{\an9\pos(1052,{PANEL_Y + 18})\fs64\3c{GREEN}}} A ")
            continue
        if kind == "end":
            continue
        a, b, src, t0, k = shot_map(shot)
        t_at = lambda out: starts[src] + dt.timedelta(seconds=t0 + (out - a) * k)
        # speed badge
        badge = "REAL TIME" if k < 1.05 else f"{k:.0f}× SPEED"
        dot = r"{\c&H3B38E5&}●{\c&HFFFFFF&} " if k < 1.05 else r"{\fnDejaVu Sans}▶▶{\fnInter} "
        ass.add("Box", a, b, rf"{{\an9\pos(1052,{PANEL_Y + 18})}}{dot}{badge}")
        # clock, in steps of 0.1 s of output, merged when the text doesn't change
        step, t, last, t_last = 0.1, a, None, a
        while t < b - 1e-6:
            txt = mst(t_at(t))
            if txt != last:
                if last:
                    ass.add("Box", t_last, t, rf"{{\an7\pos(28,{PANEL_Y + 18})\fnDejaVu Sans Mono}}{last}")
                last, t_last = txt, t
            t = round(t + step, 4)
        ass.add("Box", t_last, b, rf"{{\an7\pos(28,{PANEL_Y + 18})\fnDejaVu Sans Mono}}{last}")
        # leg counter: the leg that last started (not on the teaser)
        rows = legs[src] if name != "teaser" else []
        out_of = lambda when: a + ((when - starts[src]).total_seconds() - t0) / k
        for i, r in enumerate(rows):
            la = out_of(utc(r["start_utc"]))
            lb = out_of(utc(rows[i + 1]["start_utc"])) if i + 1 < len(rows) else b
            la, lb = max(la, a), min(lb, b)
            if lb <= la:
                continue
            way = "clips → box" if r["direction"] == "out" else "box → clips"
            ass.add("Box", la, lb, rf"{{\an1\pos(28,{PANEL_Y + PANEL_H - 24})}}LEG {r['leg']}{{\b0}} · {way}")
        # gauge
        if name == "teaser" or a < GEAR_FROM[src]:
            continue
        gauge(ass, a, b, [(out_of(w), mm) for w, mm in gears[src]])
    for a, b, kind, l1, l2 in BANNERS:
        col = GREEN if kind == "START" else RED
        sym = "▶" if kind == "START" else "■"
        ass.add("Banner", a, b, rf"{{\pos(540,{PANEL_Y + 170})\3c{col}\fad(120,150)}}{{\fnDejaVu Sans}}{sym}{{\fnInter}} {l1}"
                rf"\N{{\fs44\b0}}{l2}", layer=3)
    # captions from Kokoro's word times
    for line, chunks in CAPTIONS.items():
        ws, start = words[str(line)], vo_starts[line - 1]
        for j, (wi, text) in enumerate(chunks):
            ca = start + max(ws[wi][1], 0.0)
            cb = start + (max(ws[chunks[j + 1][0]][1], 0.0) if j + 1 < len(chunks) else lens[line - 1] + 0.15)
            ass.add("Caption", ca - 0.05, cb, text, layer=2)
    # end card
    e = SHOTS[-1][1]
    ass.add("EndBig", e + 0.1, END, rf"{{\pos(540,560)\fad(250,0)}}15 FULL CYCLES", layer=2)
    ass.add("EndLine", e + 0.5, END, rf"{{\pos(540,690)\fad(250,0)}}30 legs in 20 minutes", layer=2)
    ass.add("EndLine", e + 0.9, END, rf"{{\pos(540,770)\fad(250,0)}}gear within 4.5 mm of midway", layer=2)
    ass.add("EndDim", e + 1.3, END, rf"{{\pos(540,880)\fad(250,0)}}Test 1: the gear walked onto a clip in 4 cycles", layer=2)
    ass.add("EndLine", e + 1.7, END, rf"{{\pos(540,1010)\fad(250,0)\c{YELLOW}}}NEXT: run it until it really fails", layer=2)


def gauge(ass, a, b, updates):
    """Track with the clips at +-35..50 mm, a midway tick, and the gear's place after each push."""
    ass.add("Gauge", a, b, rf"{{\an4\pos({GX},{GY - 34})}}GEAR AFTER EACH PUSH")
    ass.rect(a, b, GX, GY, GW, 14, WHITE, alpha="A0")
    ass.rect(a, b, GX, GY - 10, 15 * MM, 34, BLUE, alpha="10")
    ass.rect(a, b, GX + GW - 15 * MM, GY - 10, 15 * MM, 34, BLUE, alpha="10")
    ass.rect(a, b, GX + GW / 2 - 2, GY - 12, 4, 38, WHITE, alpha="30")
    ass.add("Gauge", a, b, rf"{{\an5\pos({GX + 7.5 * MM:.0f},{GY + 46})\fs24\b0}}far clip")
    ass.add("Gauge", a, b, rf"{{\an5\pos({GX + GW / 2:.0f},{GY + 46})\fs24\b0}}midway")
    ass.add("Gauge", a, b, rf"{{\an5\pos({GX + GW - 7.5 * MM:.0f},{GY + 46})\fs24\b0}}camera clip")
    prev = None
    seen = [(t, mm) for t, mm in updates if t < b]
    for i, (t, mm) in enumerate(seen):
        ta = max(t, a)
        tb = min(seen[i + 1][0], b) if i + 1 < len(seen) else b
        if tb <= ta:
            prev = mm
            continue
        x1 = gear_x(prev if prev is not None and t >= a else mm) - 8
        x2 = gear_x(mm) - 8
        on_clip = abs(mm) > 35
        col = RED if on_clip else YELLOW
        mv = rf"\move({x1:.1f},{GY - 16},{x2:.1f},{GY - 16},0,280)" if t >= a and prev is not None else rf"\pos({x2:.1f},{GY - 16})"
        ass.add("Shape", ta, tb, rf"{{\an7{mv}\1c{col}\bord0\shad0\p1}}m 0 0 l 16 0 16 46 0 46{{\p0}}", layer=2)
        label = "ON THE CLIP" if on_clip else f"{abs(mm):.1f} mm off midway"
        ass.add("Gauge", ta, tb, rf"{{\an6\pos({GX + GW},{GY - 34})\1c{col}}}{label}", layer=2)
        prev = mm


# ------------------------------------------------------------------ sound
def mix_music(music_dir, out):
    """Pump the synths off the 808 kick, then add the drums."""
    d = Path(music_dir)
    run(["ffmpeg", "-v", "error", "-y", "-i", str(d / "music.wav"), "-i", str(d / "kick.wav"), "-i", str(d / "drums.wav"),
         "-filter_complex",
         "[0:a]volume=3dB[m];[1:a]volume=6dB,apad[k];"
         "[m][k]sidechaincompress=threshold=0.04:ratio=5:attack=4:release=170:makeup=1[p];"
         "[2:a]volume=-1dB,apad[d];[p][d]amix=inputs=2:normalize=0:duration=first,highpass=f=30,"
         "alimiter=limit=0.9:level=false[o]", "-map", "[o]", "-t", "64", str(out)])


def mix_audio(vo, music, starts, out, music_db=-5.0):
    inputs, chains = [], []
    for i, s in enumerate(starts):
        inputs += ["-i", str(Path(vo) / f"line{i + 1}.wav")]
        chains.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={int(s * 1000)}:all=1[v{i}]")
    n = len(starts)
    inputs += ["-i", str(music)]
    fc = ";".join(chains) + ";" + (
        "".join(f"[v{i}]" for i in range(n)) + f"amix=inputs={n}:normalize=0,volume=1.6,"
        "acompressor=threshold=-24dB:ratio=3:attack=5:release=150:makeup=4dB,"
        f"apad=whole_dur={END},atrim=0:{END},asplit=2[vo][sc];"
        f"[{n}:a]atrim=0:{END},volume={music_db}dB,afade=t=in:st=0:d=0.3,afade=t=out:st={END - 1.8:.2f}:d=1.8[mus];"
        "[mus][sc]sidechaincompress=threshold=0.02:ratio=5:attack=15:release=350[duck];"
        "[duck][vo]amix=inputs=2:normalize=0,alimiter=limit=0.89:level=false[out]")
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, "-map", "[out]",
         "-ar", "48000", "-c:a", "pcm_s16le", str(out)])


def duration(path):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                 str(path)], capture_output=True, text=True, check=True).stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--videos", required=True)
    ap.add_argument("--vo", required=True)
    ap.add_argument("--music", required=True, help="theme.wav, or the folder with music/kick/drums.wav")
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default="build")
    ap.add_argument("--only-overlay", action="store_true", help="reuse the rendered shots")
    args = ap.parse_args()
    work = Path(args.work); work.mkdir(parents=True, exist_ok=True)
    vids = Path(args.videos)

    files, info = [], []
    for shot in SHOTS:
        name, a, b, kind = shot[:4]
        f = work / f"shot_{name}.mp4"; files.append(f)
        if args.only_overlay and f.exists():
            continue
        if kind == "still":
            still_shot(W1 / STILLS[name][0], b - a, f)
        elif kind == "end":
            end_shot(vids / VIDEOS["s2"][0], shot[4], b - a, f, work)
        else:
            k = video_shot(vids / VIDEOS[kind][0], shot[4], shot[5], b - a, f)
            info.append((name, round(k, 2)))
    (work / "concat.txt").write_text("".join(f"file '{f.resolve()}'\n" for f in files))

    words = json.load(open(Path(args.vo) / "words.json"))
    lens = [duration(Path(args.vo) / f"line{i}.wav") for i in range(1, 8)]
    ass = Ass()
    overlay(ass, SHOTS, NARRATION_AT, words, lens)
    ass.write(work / "overlay.ass")
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "concat.txt"),
         "-vf", f"subtitles={work / 'overlay.ass'},fade=t=in:st=0:d=0.3,fade=t=out:st={END - 0.6:.2f}:d=0.6",
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-r", str(FPS),
         str(work / "video.mp4")])

    music = Path(args.music)
    if music.is_dir():
        mix_music(music, work / "theme.wav"); music = work / "theme.wav"
    mix_audio(args.vo, music, NARRATION_AT, work / "mix.wav")
    meas = subprocess.run(["ffmpeg", "-nostats", "-i", str(work / "mix.wav"), "-af", "loudnorm=print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True).stderr
    j = json.loads(meas[meas.rindex("{"): meas.rindex("}") + 1])
    gain = -14.0 - float(j["input_i"])
    run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "video.mp4"), "-i", str(work / "mix.wav"),
         "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-ar", "48000", "-shortest", "-movflags", "+faststart", args.out])
    json.dump({"shots": [list(s) for s in SHOTS], "speeds": info, "narration_at": NARRATION_AT,
               "gain_db": round(gain, 2)}, open(work / "timeline.json", "w"), indent=1)
    print(f"wrote {args.out}: {END} s; speeds {info}; gain {gain:+.2f} dB")


if __name__ == "__main__":
    main()
