"""How long a project's `@claude` runs took, from the times on their progress comments.

Each run keeps one progress comment: it is created when the run starts and last edited when
the run finishes, so (last edit - creation) is roughly the run's length. A comment edited
later by hand would make its run look longer; a run refused at the start shows up as a few
seconds and is dropped.

    python run_hours.py fetch 95 > lessons/<date>-runs.csv     # needs gh logged in
    python run_hours.py plot lessons/<date>-runs.csv lessons/<date>-runs.png --until 2026-12-22

`fetch` writes one row per run on that PR or issue: the comment id, start, end, minutes,
who asked and the first words of their request. Commit the CSV next to the lessons file, so
the figure can be redrawn without GitHub.
"""

import argparse
import csv
import json
import subprocess
import sys
from datetime import datetime, timedelta

REPO = "vertical-cloud-lab/robot-arms"
BOT = "claude[bot]"
MIN_MINUTES = 1.0  # shorter "runs" are refusals, such as "PR was updated after the trigger"


def when(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def fetch(number, repo):
    out = subprocess.run(
        ["gh", "api", "--paginate", f"repos/{repo}/issues/{number}/comments"],
        check=True, capture_output=True, text=True).stdout
    # --paginate prints one JSON array per page
    comments, dec, i = [], json.JSONDecoder(), 0
    while i < len(out):
        while i < len(out) and out[i].isspace():
            i += 1
        if i < len(out):
            page, i = dec.raw_decode(out, i)
            comments += page
    w = csv.writer(sys.stdout)
    w.writerow(["comment_id", "start", "end", "minutes", "asked_by", "request"])
    asked = None
    for c in comments:
        if c["user"]["login"] != BOT:
            asked = c
            continue
        minutes = (when(c["updated_at"]) - when(c["created_at"])).total_seconds() / 60
        if minutes < MIN_MINUTES:
            continue
        request = " ".join((asked or {}).get("body", "").split())[:100]
        w.writerow([c["id"], c["created_at"], c["updated_at"], f"{minutes:.1f}",
                    (asked or {}).get("user", {}).get("login", ""), request])


def plot(csv_path, png_path, until, notes, title=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    runs = sorted(csv.DictReader(open(csv_path)), key=lambda r: r["start"])
    runs = [r for r in runs if not until or r["start"] < until]
    t0 = when(runs[0]["start"]).replace(hour=0, minute=0, second=0)
    spans = [(when(r["start"]), when(r["end"])) for r in runs]
    end = (datetime.strptime(until, "%Y-%m-%d") if until
           else max(b for _, b in spans) + timedelta(hours=12))

    def done(t):  # run-hours finished by time t; runs that overlap add up
        return sum(min(max((t - a) / (b - a), 0), 1) * (b - a).total_seconds() / 3600
                   for a, b in spans)

    xs = sorted({t0, end, *(a for a, _ in spans), *(b for _, b in spans)})
    ys = [done(t) for t in xs]
    total = ys[-1]

    ink, ink2, grid, axis, blue = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#257de0"
    fig, ax = plt.subplots(figsize=(9, 4.6), dpi=150)
    ax.plot(xs, ys, color=blue, lw=2, solid_capstyle="round", solid_joinstyle="round")
    ax.set_xlim(t0, end + timedelta(hours=6))
    ax.set_ylim(0, total * 1.12)
    ax.grid(axis="y", color=grid, lw=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(axis)
    ax.tick_params(colors=ink2, labelsize=9, length=0)
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    ax.set_ylabel("hours of runs, added up", color=ink2, fontsize=9)
    for day, text in notes:
        x = datetime.strptime(day, "%Y-%m-%d %H:%M")
        y = done(x)
        ax.plot([x], [y], "o", ms=6, color=blue, mec="white", mew=2, zorder=3)
        left = (x - t0) < (end - t0) * 0.3  # near the left edge, write it to the right
        ax.annotate(text, (x, y), xytext=(10, 14) if left else (-8, 12),
                    textcoords="offset points", ha="left" if left else "right",
                    va="bottom", fontsize=8.5, color=ink, linespacing=1.3)
    fig.text(0.01, 0.97, title or f"{len(runs)} @claude runs, {total:.1f} hours", fontsize=13,
             color=ink, weight="bold", va="top")
    fig.text(0.01, 0.905, f"Each run's length from its progress comment's times; "
             f"{t0:%-d %b} to {end - timedelta(days=1):%-d %b %Y}.",
             fontsize=9, color=ink2, va="top")
    fig.subplots_adjust(left=0.07, right=0.98, top=0.83, bottom=0.09)
    fig.savefig(png_path, facecolor="white")
    print(f"{len(runs)} runs, {total:.1f} h -> {png_path}")


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("number", type=int, help="the PR or issue number")
    f.add_argument("--repo", default=REPO)
    g = sub.add_parser("plot")
    g.add_argument("csv")
    g.add_argument("png")
    g.add_argument("--until", help="leave out runs that start on or after this date (YYYY-MM-DD)")
    g.add_argument("--note", nargs=2, action="append", default=[], metavar=("WHEN", "TEXT"),
                   help="'YYYY-MM-DD HH:MM' and a label to pin to the line there")
    g.add_argument("--title", help="replaces '<n> @claude runs, <h> hours'")
    a = p.parse_args()
    if a.cmd == "fetch":
        fetch(a.number, a.repo)
    else:
        plot(a.csv, a.png, a.until, a.note, a.title)


if __name__ == "__main__":
    main()
