#!/usr/bin/env python3
"""Block until sgbaird adds a +1 to the motion comment, or something needs a person.

Returns (prints a JSON line and exits) on the first of:
  +1 from --by on the comment         -> {"result": "go"}
  any -1 on the comment               -> {"result": "stop", ...}
  the campaign-stop label             -> {"result": "stop", ...}
  a new comment in the thread from someone other than the bots  -> {"result": "comment", ...}
  --until (Unix time) passes          -> {"result": "timeout"}
  --max-s of this call passes         -> {"result": "still_waiting"}
Uses $DEFAULT_WORKFLOW_TOKEN (the job's token, which outlives the hour), then /tmp/.ghtok, then
$GH_TOKEN. Conditional requests (ETag), so unchanged answers don't count against the limit.
Never prints a token.
"""
import argparse, json, os, sys, time, urllib.error, urllib.request

ap = argparse.ArgumentParser()
ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY"))
ap.add_argument("--thread", type=int, required=True)
ap.add_argument("--comment", type=int, required=True)
ap.add_argument("--by", default="sgbaird")
ap.add_argument("--since", required=True, help="ISO time: comments after this count as new")
ap.add_argument("--seen", default="", help="comma-separated comment ids already read")
ap.add_argument("--until", type=float, required=True)
ap.add_argument("--max-s", type=float, default=3300)
ap.add_argument("--poll-s", type=float, default=10)
a = ap.parse_args()
ignore = {"claude[bot]", "github-actions[bot]"}
seen = {int(x) for x in a.seen.split(",") if x.strip()}

def tokens():
    out = []
    if os.environ.get("DEFAULT_WORKFLOW_TOKEN"):
        out.append(os.environ["DEFAULT_WORKFLOW_TOKEN"])
    try:
        t = open("/tmp/.ghtok").read().strip()
        if t:
            out.append(t)
    except OSError:
        pass
    if os.environ.get("GH_TOKEN"):
        out.append(os.environ["GH_TOKEN"])
    return out

etags, cache = {}, {}
def get(path):
    url = f"https://api.github.com/repos/{a.repo}{path}"
    last = None
    for tok in tokens():
        h = {"Accept": "application/vnd.github+json", "Authorization": f"Bearer {tok}",
             "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "print-removal-wait"}
        if url in etags:
            h["If-None-Match"] = etags[url]
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=15) as r:
                body = json.loads(r.read() or b"null")
                if r.headers.get("ETag"):
                    etags[url] = r.headers["ETag"]
                cache[url] = body
                return body
        except urllib.error.HTTPError as e:
            if e.code == 304:
                return cache.get(url)
            last = e
            if e.code == 401:
                continue
            raise
    raise RuntimeError(f"all tokens refused ({last})")

t_call = time.time()
errors = 0
while True:
    now = time.time()
    if now >= a.until:
        print(json.dumps({"result": "timeout", "utc": time.strftime("%H:%M:%SZ", time.gmtime())}))
        sys.exit(0)
    if now - t_call >= a.max_s:
        print(json.dumps({"result": "still_waiting", "utc": time.strftime("%H:%M:%SZ", time.gmtime())}))
        sys.exit(0)
    try:
        reacts = get(f"/issues/comments/{a.comment}/reactions?per_page=100") or []
        downs = [r for r in reacts if r.get("content") == "-1"]
        if downs:
            print(json.dumps({"result": "stop", "why": "thumbs-down", "user": downs[0]["user"]["login"],
                              "at": downs[0]["created_at"]}))
            sys.exit(0)
        ups = [r for r in reacts if r.get("content") == "+1" and r["user"]["login"] == a.by]
        if ups:
            print(json.dumps({"result": "go", "user": a.by, "at": ups[0]["created_at"],
                              "utc": time.strftime("%H:%M:%SZ", time.gmtime())}))
            sys.exit(0)
        labels = get(f"/issues/{a.thread}/labels") or []
        if any(lb.get("name") == "campaign-stop" for lb in labels):
            print(json.dumps({"result": "stop", "why": "campaign-stop label"}))
            sys.exit(0)
        comments = get(f"/issues/{a.thread}/comments?since={a.since}&per_page=100") or []
        new = [c for c in comments if c["user"]["login"] not in ignore and c["id"] not in seen
               and c["created_at"] >= a.since]
        if new:
            print(json.dumps({"result": "comment", "comments": [
                {"id": c["id"], "user": c["user"]["login"], "at": c["created_at"],
                 "body": c["body"][:1500]} for c in new]}))
            sys.exit(0)
        errors = 0
    except Exception as exc:  # noqa: BLE001
        errors += 1
        print(json.dumps({"poll_error": str(exc)[:200], "n": errors}), flush=True)
    time.sleep(a.poll_s)
