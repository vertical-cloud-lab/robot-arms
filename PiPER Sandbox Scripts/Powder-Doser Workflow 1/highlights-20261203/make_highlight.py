"""Build the <30 s narrated highlight of the 3 Dec auger tests (vertical, 1080x1920).

Inputs:
  --teleop   the teleop video "Auger and Print Removal - 12-3-2026"
             (youtu.be/ATAJ3xOxMV8; fetch it with yt-dlp, through a lab Pi from CI)
  --vo       folder with line1.wav..line4.wav (make_narration() below, Kokoro af_heart)
  --music    theme.wav, FluidSynth render of compose_music.py's theme.mid
  the stills from Thursday's autonomous runs, already in this repo

Needs ffmpeg built with libass, and the DejaVu fonts.
Run: python make_highlight.py --teleop teleop.mkv --vo vo --music theme.wav --out out.mp4
"""
import argparse
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
W1 = HERE.parent                      # Powder-Doser Workflow 1/
FPS = 30
PANEL_Y = 420                         # top of the 1080x1080 picture panel

NARRATION = [
    "On Thursday, Piper gripped the auger on its own four times, but never pulled it free. "
    "The wrist hit the script's current limit.",
    "So we tried it by teleoperation. Try one crashed the script, and the arm dropped.",
    "Try two hit the limits too, with J four at two amps, but it worked the auger free and into the box, "
    "then moved a print off the printer.",
    "Next for Workflow One: unlock J four, raise the current thresholds, and add current limiting.",
]
# Captions: (line, start s within the line, text). Start times are word times read back from the audio.
CAPTIONS = [
    (1, 0.00, "On Thursday, PiPER gripped the auger"), (1, 1.98, "on its own four times,"),
    (1, 3.52, "but never pulled it free."), (1, 5.30, "The wrist hit the script's current limit."),
    (2, 0.00, "So we tried it by teleoperation."), (2, 2.36, "Try one crashed the script,"),
    (2, 3.40, "and the arm dropped."),
    (3, 0.00, "Try two hit the limits too,"), (3, 1.78, "with J4 at two amps,"),
    (3, 3.52, "but it worked the auger free"), (3, 4.76, "and into the box,"),
    (3, 6.10, "then moved a print off the printer."),
]
END_ITEMS = [(1.58, "Unlock J4"), (2.88, "Raise current thresholds"), (4.44, "Add current limiting")]
LEAD, GAP, TAIL = 0.40, 0.35, 1.30


def run(cmd):
    subprocess.run(cmd, check=True)


def make_narration(out_dir, voice="af_heart"):
    """Kokoro-82M (Apache-2.0). Writes line1.wav..line4.wav at 24 kHz, trimmed of silence."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline
    pipe = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    for i, text in enumerate(NARRATION, 1):
        audio = np.concatenate([np.asarray(a) for _, _, a in pipe(text, voice=voice)])
        idx = np.where(np.abs(audio) > 0.01)[0]
        sf.write(Path(out_dir) / f"line{i}.wav", audio[max(idx[0] - 600, 0): idx[-1] + 2400], 24000)


def duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out)


def timeline(vo):
    """Start time of each narration line, and the video's length."""
    starts, t = [], LEAD
    lens = [duration(Path(vo) / f"line{i}.wav") for i in range(1, 5)]
    for n in lens:
        starts.append(round(t, 3))
        t += n + GAP
    return starts, lens, round(starts[3] + lens[3] + TAIL, 3)


def panel_and_backdrop(panel_filter):
    """Square panel over a blurred, darkened copy of itself, on a 1080x1920 canvas."""
    return (f"{panel_filter},split[p][b];"
            "[b]scale=1920:1920,crop=1080:1920,boxblur=40:2,eq=brightness=-0.22:saturation=0.75[bg];"
            f"[bg][p]overlay=0:{PANEL_Y},format=yuv420p")


def still_shot(img, crop, dur, out, zoom=0.10):
    n = round(dur * FPS)
    vf = panel_and_backdrop(
        f"crop={crop},scale=2160:2160:flags=lanczos,"
        f"zoompan=z='1+{zoom}*on/{n}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1080:fps={FPS}")
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(img),
         "-filter_complex", vf, "-frames:v", str(n), "-c:v", "libx264", "-crf", "16", "-preset", "fast", str(out)])


def video_shot(src, t0, t1, dur, out, crop="460:460:620:500"):
    """Speed source seconds t0..t1 up to fill dur. The crop keeps only the arm's cell, not the room."""
    n, k = round(dur * FPS), (t1 - t0) / dur
    vf = panel_and_backdrop(
        f"setpts=(PTS-STARTPTS)/{k:.4f},fps={FPS},crop={crop},"
        "scale=1080:1080:flags=lanczos,unsharp=5:5:0.5")
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t0}", "-t", f"{t1 - t0 + 1}", "-i", str(src), "-an",
         "-filter_complex", vf, "-frames:v", str(n), "-c:v", "libx264", "-crf", "16", "-preset", "fast", str(out)])
    return k


def end_shot(src, t, dur, out):
    """The walk-up close-up (arm at rest, auger in the box, print on the shelf), darkened, slow zoom."""
    n = round(dur * FPS)
    vf = (f"scale=2160:3840:flags=lanczos,zoompan=z='1.04+0.06*on/{n}':x='iw/2-(iw/zoom/2)':"
          f"y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps={FPS},"
          "eq=brightness=-0.12:saturation=0.85,"
          "drawbox=x=0:y=560:w=1080:h=760:color=black@0.55:t=fill,format=yuv420p")
    still = Path(out).with_suffix(".png")
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t}", "-i", str(src), "-frames:v", "1", str(still)])
    run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", str(FPS), "-i", str(still),
         "-vf", vf, "-frames:v", str(n), "-c:v", "libx264", "-crf", "16", "-preset", "fast", str(out)])


def ass_time(s):
    h, rem = divmod(max(s, 0), 3600)
    m, sec = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{sec:05.2f}"


def write_ass(path, shots, starts, lens, end):
    head = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Brand,DejaVu Sans,34,&H00D8D0C8,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,2,0,1,2,0,8,60,60,120,1
Style: Title,DejaVu Sans,54,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,8,60,60,175,1
Style: Chip,DejaVu Sans,38,&H00F7C34F,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,1,0,1,3,0,8,50,50,300,1
Style: Badge,DejaVu Sans,40,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,3,0,9,40,40,440,1
Style: Caption,DejaVu Sans,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,4,2,2,70,70,250,1
Style: Foot,DejaVu Sans,30,&H00C0B8B0,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,2,0,2,60,60,70,1
Style: EndHead,DejaVu Sans,50,&H00F7C34F,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,3,0,1,3,0,5,60,60,0,1
Style: EndItem,DejaVu Sans,72,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    def add(style, a, b, text):
        ev.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{text}")
    end_start = shots[-1][0]
    add("Brand", 0, end_start, "BYU VERTICAL CLOUD LAB")
    add("Title", 0, end_start, "PiPER · Powder-Doser Workflow 1")
    add("Foot", 0, end, "github.com/vertical-cloud-lab/robot-arms · PR #83")
    for a, b, chip, badge in shots[:-1]:
        add("Chip", a, b, chip)
        if badge:
            add("Badge", a, b, badge)
    caps = [(starts[line - 1] + t, text) for line, t, text in CAPTIONS]
    for i, (a, text) in enumerate(caps):
        line = CAPTIONS[i][0]
        line_end = starts[line - 1] + lens[line - 1]
        b = caps[i + 1][0] if i + 1 < len(caps) and CAPTIONS[i + 1][0] == line else line_end + 0.15
        add("Caption", a, b, text)
    t4 = starts[3]
    add("EndHead", t4 - 0.2, end, r"{\pos(540,640)\fad(250,0)}NEXT FOR WORKFLOW 1")
    for k, (dt, text) in enumerate(END_ITEMS):
        add("EndItem", t4 + dt - 0.1, end, rf"{{\pos(540,{800 + k * 150})\fad(250,0)}}{text}")
    Path(path).write_text(head + "\n".join(ev) + "\n")


def mix_audio(vo, music, starts, end, out, music_db=-7.0):
    """Narration at about -16 LUFS; the music about 15 dB under it, ducked further while the voice speaks."""
    inputs, chains = [], []
    for i in range(4):
        inputs += ["-i", str(Path(vo) / f"line{i + 1}.wav")]
        ms = int(starts[i] * 1000)
        chains.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}:all=1[v{i}]")
    inputs += ["-i", str(music)]
    fc = ";".join(chains) + ";" + (
        "[v0][v1][v2][v3]amix=inputs=4:normalize=0,volume=1.6,"
        "acompressor=threshold=-24dB:ratio=3:attack=5:release=150:makeup=4dB,"
        f"apad=whole_dur={end},atrim=0:{end},asplit=2[vo][sc];"
        f"[4:a]atrim=0:{end},highpass=f=45,highpass=f=45,lowpass=f=11000,volume={music_db}dB,"
        f"afade=t=in:st=0:d=0.5,afade=t=out:st={end - 1.6:.2f}:d=1.6[mus];"
        "[mus][sc]sidechaincompress=threshold=0.02:ratio=4:attack=20:release=400[duck];"
        "[duck][vo]amix=inputs=2:normalize=0,alimiter=limit=0.89:level=false[out]")
    run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fc, "-map", "[out]",
         "-ar", "48000", "-c:a", "pcm_s16le", str(out)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teleop", required=True)
    ap.add_argument("--vo", required=True)
    ap.add_argument("--music", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--work", default="build")
    ap.add_argument("--make-narration", action="store_true")
    args = ap.parse_args()
    work = Path(args.work); work.mkdir(parents=True, exist_ok=True)
    if args.make_narration:
        make_narration(args.vo)

    starts, lens, end = timeline(args.vo)
    t1, t2, t3, t4 = starts
    cut = lambda t: round(t - 0.15, 3)
    # (start, end, chip, speed badge) per shot; teleop source times are seconds into the teleop video.
    plan = [
        ("A1", 0.0, 3.9, "THU 3 DEC · AUTONOMOUS RUNS", W1 / "session-20261204/practice3/images/spot1_run01_grasp.jpg", "760:760:330:40"),
        ("A2", 3.9, cut(t2), "4 RUNS · ALL GRADE C", W1 / "session-20261204/diag_closed.jpg", "729:729:100:0"),
        ("B", cut(t2), cut(t3), "TELEOP · TRY 1", (116, 137)),
        ("C", cut(t3), round(t3 + 3.45, 3), "TRY 2 · J4 AT ITS 2 A LIMIT", (336, 357)),
        ("D", round(t3 + 3.45, 3), round(t3 + 6.0, 3), "FREE · INTO THE BOX", (381, 423)),
        ("E", round(t3 + 6.0, 3), cut(t4), "BONUS · A PRINT OFF THE A1 MINI", (448, 480)),
        ("F", cut(t4), end, "", 497.29),
    ]
    shots, files = [], []
    for name, a, b, chip, *src in plan:
        f = work / f"shot_{name}.mp4"; dur = b - a
        badge = ""
        if name.startswith("A"):
            still_shot(src[0], src[1], dur, f)
        elif name == "F":
            end_shot(args.teleop, src[0], dur, f)
        else:
            k = video_shot(args.teleop, src[0][0], src[0][1], dur, f)
            badge = f"{k:.0f}× speed"
        shots.append((a, b, chip, badge)); files.append(f)

    (work / "concat.txt").write_text("".join(f"file '{f.resolve()}'\n" for f in files))
    write_ass(work / "overlay.ass", shots, starts, lens, end)
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(work / "concat.txt"),
         "-vf", f"subtitles={work / 'overlay.ass'},fade=t=in:st=0:d=0.4,fade=t=out:st={end - 0.5:.2f}:d=0.5",
         "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", str(work / "video.mp4")])
    mix_audio(args.vo, args.music, starts, end, work / "mix.wav")
    # Gain to about -14 LUFS (YouTube's reference); a limiter catches the voice's peaks.
    meas = subprocess.run(["ffmpeg", "-nostats", "-i", str(work / "mix.wav"), "-af", "loudnorm=print_format=json",
                           "-f", "null", "-"], capture_output=True, text=True).stderr
    j = json.loads(meas[meas.rindex("{"): meas.rindex("}") + 1])
    gain = -14.5 - float(j["input_i"])
    run(["ffmpeg", "-v", "error", "-y", "-i", str(work / "video.mp4"), "-i", str(work / "mix.wav"),
         "-af", f"volume={gain:.2f}dB,alimiter=limit=0.84:level=false", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-shortest", "-movflags", "+faststart", args.out])
    json.dump({"starts": starts, "lens": lens, "end": end, "shots": shots, "gain_db": round(gain, 2)},
              open(work / "timeline.json", "w"), indent=1, default=str)
    print(f"wrote {args.out}: {end:.2f} s, narration at {starts}, gain {gain:+.2f} dB")


if __name__ == "__main__":
    main()
