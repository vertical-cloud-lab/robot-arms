"""Count the agent sessions in this repo's issue and pull-request threads.

Each @claude or @claude-print run posts one tracking comment as claude[bot], and a run that
finishes writes "Claude finished @<person>'s task in <time>" at its top. This lists every comment
in the repo through the GitHub API (set GH_TOKEN to avoid the anonymous rate limit), keeps those
created before the cut-off, and prints the number of claude[bot] comments, how many people the
finished runs were for, and the median length of the finished runs. Nearly every claude[bot] comment
is a run's tracking comment; of the 251 before the page's cut-off, three were not (two error notes
from one run on #40 and a note closing PR #91), so the count is of sessions to within a few.

    python count_sessions.py                 # cut-off 2026-12-02T15:00:00Z, as on the page
    python count_sessions.py --before 2027-01-01T00:00:00Z
    python count_sessions.py --weekly sessions_weekly.csv   # also the weekly counts make_media.py draws
"""
import argparse
import collections
import csv
import datetime
import json
import os
import re
import statistics
import urllib.request

API = "https://api.github.com/repos/vertical-cloud-lab/robot-arms/issues/comments?per_page=100&page={}"


def comments():
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "robot-arms-session-count/1.0"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    page = 1
    while True:
        with urllib.request.urlopen(urllib.request.Request(API.format(page), headers=headers), timeout=30) as r:
            batch = json.load(r)
        if not batch:
            return
        yield from batch
        page += 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--before", default="2026-12-02T15:00:00Z")
    ap.add_argument("--weekly", help="write tracking comments per week (weeks start on Monday, UTC) to this CSV")
    args = ap.parse_args()
    bot = [c for c in comments() if c["user"]["login"] == "claude[bot]" and c["created_at"] < args.before]
    runs = []
    for c in bot:
        m = re.search(r"Claude finished @([\w-]+)'s task in (?:(\d+)h )?(?:(\d+)m )?(\d+)s", c["body"] or "")
        if m:
            h, mi, s = (int(x) if x else 0 for x in m.groups()[1:])
            runs.append((m.group(1), 3600 * h + 60 * mi + s))
    print(f"comments by claude[bot] before {args.before} (nearly all tracking comments): {len(bot)}")
    print(f"finished runs: {len(runs)}, for {len({who for who, _ in runs})} people")
    if runs:
        print(f"median length: {statistics.median(t for _, t in runs) / 60:.1f} min")
    if args.weekly:
        weeks = collections.Counter()
        for c in bot:
            day = datetime.date.fromisoformat(c["created_at"][:10])
            weeks[day - datetime.timedelta(days=day.weekday())] += 1
        with open(args.weekly, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["week_starting", "sessions"])
            monday = min(weeks)
            while monday <= max(weeks):
                w.writerow([monday.isoformat(), weeks.get(monday, 0)])
                monday += datetime.timedelta(days=7)
        print(f"wrote {args.weekly}")


if __name__ == "__main__":
    main()
