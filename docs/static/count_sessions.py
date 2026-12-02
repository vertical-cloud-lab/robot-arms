"""Count the agent sessions in this repo's issue and pull-request threads.

Each @claude or @claude-print run posts one tracking comment as claude[bot], and a run that
finishes writes "Claude finished @<person>'s task in <time>" at its top. This lists every comment
in the repo through the GitHub API (set GH_TOKEN to avoid the anonymous rate limit), keeps those
created before the cut-off, and prints the number of tracking comments, how many people the
finished runs were for, and the median length of the finished runs.

    python count_sessions.py                 # cut-off 2026-12-02T15:00:00Z, as on the page
    python count_sessions.py --before 2027-01-01T00:00:00Z
"""
import argparse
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
    args = ap.parse_args()
    bot = [c for c in comments() if c["user"]["login"] == "claude[bot]" and c["created_at"] < args.before]
    runs = []
    for c in bot:
        m = re.search(r"Claude finished @([\w-]+)'s task in (?:(\d+)h )?(?:(\d+)m )?(\d+)s", c["body"] or "")
        if m:
            h, mi, s = (int(x) if x else 0 for x in m.groups()[1:])
            runs.append((m.group(1), 3600 * h + 60 * mi + s))
    print(f"tracking comments by claude[bot] before {args.before}: {len(bot)}")
    print(f"finished runs: {len(runs)}, for {len({who for who, _ in runs})} people")
    if runs:
        print(f"median length: {statistics.median(t for _, t in runs) / 60:.1f} min")


if __name__ == "__main__":
    main()
