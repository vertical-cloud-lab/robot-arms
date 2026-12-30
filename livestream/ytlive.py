#!/usr/bin/env python3
"""Is a YouTube broadcast still live? Asked of its public watch page, with no credentials.

A program sending video to a broadcast over RTMP can't tell from its side that YouTube has ended the broadcast:
the ingest server goes on taking the video, and the program's logs look healthy. This reads the broadcast's watch
page, as a browser would, and answers one of:

    live      YouTube says it is live now
    ended     it has an end time; or the video no longer exists (the page says "unavailable" and oEmbed, which
              answers for any public or unlisted video, says 404)
    waiting   it exists but hasn't gone live yet (scheduled, waiting for video)
    unknown   anything else: no network, an HTTP error, a "confirm you're not a bot" page (what a datacenter address
              gets), a private video, a page laid out differently. Keep the broadcast.

It works for public and unlisted broadcasts, not private ones (whose page needs a login). A page is about 1.3 MB, under 0.3 MB over gzip, and
takes under a second. No API quota is used.

Watch checks one broadcast every few minutes in a thread of its own, and sets .ended only after two checks in a
row, 30 s apart, say "ended". Pacer spaces out requests for new broadcasts when they are refused or end soon after
they're made, and keeps its count in a file, so a restart doesn't start it over: a stream that can't get a
broadcast then can't pile up scheduled ones or use up the channel's API quota.

Standard library only, and nothing in it is specific to one lab or camera, so other streaming programs (robot-arms'
livestream/device.py) can use it as is.

    python3 ytlive.py VIDEO_ID ...     # each broadcast's status, and why
"""
import ctypes
import gzip
import http.client
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LIVE, ENDED, WAITING, UNKNOWN = "live", "ended", "waiting", "unknown"
WATCH_URL = "https://www.youtube.com/watch?v={}&hl=en&gl=US"
OEMBED_URL = "https://www.youtube.com/oembed?format=json&url=" + urllib.parse.quote(
    "https://www.youtube.com/watch?v=", safe="") + "{}"
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 "
                         "Safari/537.36",
           "Accept-Language": "en-US,en;q=0.8", "Accept-Encoding": "gzip"}
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
PLAYER = re.compile(r"ytInitialPlayerResponse\s*=\s*(?=\{)")
try:  # glibc keeps the few MB a page takes to parse; give them back after each check (a 1 GB Pi notices 25 MB)
    _malloc_trim = ctypes.CDLL("libc.so.6").malloc_trim
except (OSError, AttributeError):
    _malloc_trim = None


def fetch(url, timeout=20):
    """(HTTP status, text). Raises when there's no answer at all."""
    req = urllib.request.Request(url, headers=HEADERS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, code, enc = r.read(), r.status, r.headers.get("Content-Encoding")
    except urllib.error.HTTPError as e:
        e.close()
        return e.code, ""
    if enc == "gzip":
        raw = gzip.decompress(raw)
    return code, raw.decode("utf-8", "replace")


def player_response(html):
    """The ytInitialPlayerResponse object a watch page carries, or None."""
    m = PLAYER.search(html)
    if not m:
        return None
    try:
        return json.JSONDecoder().raw_decode(html, m.end())[0]
    except ValueError:
        return None


def classify(video_id, pr):
    """(status, detail) from a watch page's player response. "gone?" means the page says the video is unavailable,
    for check() to confirm with oEmbed."""
    ps = pr.get("playabilityStatus") or {}
    vd = pr.get("videoDetails") or {}
    lbd = ((pr.get("microformat") or {}).get("playerMicroformatRenderer") or {}).get("liveBroadcastDetails") or {}
    status, reason = ps.get("status"), " ".join(str(ps.get("reason") or "").split())[:100]
    said = f"playability {status}" + (f": {reason}" if reason else "")
    if status == "ERROR" and not vd:
        return "gone?", said
    if vd.get("videoId") != video_id:  # a bot check or a consent page has no details for the video
        return UNKNOWN, f"no details for this video ({said})"
    if vd.get("isLive") is True or lbd.get("isLiveNow") is True:
        return LIVE, f"live since {lbd.get('startTimestamp', '?')}"
    if lbd.get("endTimestamp"):
        return ENDED, f"ended at {lbd['endTimestamp']}"
    if vd.get("isUpcoming") is True or status == "LIVE_STREAM_OFFLINE":
        return WAITING, "not live yet" + (f", scheduled for {lbd['startTimestamp']}" if lbd.get("startTimestamp") else "")
    return UNKNOWN, f"neither live nor ended ({said})"


def check(video_id, timeout=20):
    """(status, detail) for one broadcast: LIVE, ENDED, WAITING or UNKNOWN. Never raises."""
    if not isinstance(video_id, str) or not VIDEO_ID.fullmatch(video_id):
        return UNKNOWN, "no video ID to check"
    try:
        return _check(video_id, timeout)
    finally:
        if _malloc_trim is not None:
            _malloc_trim(0)


def _check(video_id, timeout):
    try:
        code, html = fetch(WATCH_URL.format(video_id), timeout)
        if code != 200:
            return UNKNOWN, f"watch page: HTTP {code}"
        pr = player_response(html)
        if pr is None:
            return UNKNOWN, "the watch page has no player response (a consent or bot-check page?)"
        status, detail = classify(video_id, pr)
        if status != "gone?":
            return status, detail
        code, _ = fetch(OEMBED_URL.format(video_id), timeout)
        if code == 404:
            return ENDED, f"gone ({detail}; oEmbed: 404)"
        return UNKNOWN, f"{detail}, but oEmbed answers HTTP {code}"
    except (OSError, ValueError, EOFError, http.client.HTTPException) as e:  # no network, a timeout, a cut-off page
        return UNKNOWN, f"no answer ({type(e).__name__})"
    except Exception as e:  # anything else is still only a failed check
        return UNKNOWN, f"check failed ({type(e).__name__})"


def confirmed(video_id, wait=30, log=print, check=check):
    """check(), and if it says ENDED, check again after `wait` s: ENDED only if both say so."""
    status, detail = check(video_id)
    if status != ENDED:
        return status, detail
    log(f"YouTube says broadcast {video_id} has ended ({detail}); checking again in {wait:.0f} s")
    time.sleep(wait)
    status, detail = check(video_id)
    if status != ENDED:
        log(f"Broadcast {video_id}: the second check says {status} ({detail}), so not ended")
    return status, detail


def span(seconds):
    """A wait, for a log: "45 s", "12 min", "2.0 h"."""
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.0f} min" if seconds < 5400 else f"{seconds / 3600:.1f} h"


class Watch:
    """Checks one broadcast every `every` s (the first time after `first` s) in a thread of its own. .ended is set
    once two checks in a row, `confirm` s apart, say it has ended. An unclear answer never sets it. Logs the first
    answer, every change, and a reminder every 10 checks while it can't tell or the broadcast hasn't gone live."""

    def __init__(self, video_id, every=180, first=60, confirm=30, log=print, check=check):
        self.video_id, self.every, self.first, self.confirm = video_id, every, first, confirm
        self.log, self.check = log, check
        self.ended = threading.Event()
        self.status, self.detail = None, ""  # the last clear answer
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"watch-{video_id}", daemon=True)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()

    def _run(self):
        delay, unknown, same, suspect = self.first, 0, 0, None
        vid = self.video_id
        while not self._stop.wait(delay):
            status, detail = self.check(vid)
            delay = self.every
            if status == ENDED:
                if suspect:
                    self.status, self.detail = status, detail
                    self.log(f"Broadcast {vid} has ended: two checks {self.confirm:.0f} s apart say so ({detail})")
                    self.ended.set()
                    return
                suspect = detail
                self.log(f"YouTube says broadcast {vid} has ended ({detail}); checking again in {self.confirm:.0f} s")
                delay = self.confirm
                continue
            if suspect:
                self.log(f"Broadcast {vid}: the second check says {status} ({detail}), so not ended; keeping it")
                suspect = None
            if status == UNKNOWN:
                unknown += 1
                if unknown == 1 or unknown % 10 == 0:
                    self.log(f"Can't tell whether broadcast {vid} is live ({detail}); keeping it"
                             + (f" ({unknown} checks in a row)" if unknown > 1 else ""))
                continue
            if unknown:
                self.log(f"Broadcast {vid}: the check works again after {unknown} that couldn't tell")
            unknown = 0
            same = same + 1 if status == self.status else 0
            if same == 0:
                self.log(f"Broadcast {vid} is {status} on YouTube ({detail})")
            elif status == WAITING and same % 10 == 0:
                self.log(f"Broadcast {vid} still hasn't gone live on YouTube ({same + 1} checks in a row)")
            self.status, self.detail = status, detail


class Pacer:
    """Spaces out requests for new broadcasts. A request that is refused, or that gives a broadcast that ends less
    than `ok_after` s after it was made, makes the wait before the next one longer: `base` s, then twice that, up to
    `cap`. A broadcast that lasts longer resets it. Kept in a file, so restarting doesn't reset it."""

    def __init__(self, path, base=600, cap=7200, ok_after=3600, log=print):
        self.path, self.base, self.cap, self.ok_after, self.log = Path(path), base, cap, ok_after, log
        self.fails, self.last = 0, 0.0
        try:
            d = json.loads(self.path.read_text())
            self.fails, self.last = max(0, int(d["fails"])), float(d["last"])
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def gap(self):
        return 0 if not self.fails else min(self.cap, self.base * 2 ** min(self.fails - 1, 30))

    def wait(self):
        """Seconds until a new broadcast may be asked for: 0 for now. Never more than the gap, whatever the clock
        did since the last request."""
        g = self.gap()
        return max(0.0, min(g, self.last + g - time.time())) if g else 0.0

    def why(self):
        return f"{self.fails} in a row refused or ended within {self.ok_after / 60:.0f} min"

    def refused(self):
        """A request for a new broadcast was refused (or got no clear answer)."""
        self.fails += 1
        self.last = time.time()
        self._save()

    def created(self):
        """A request gave a new broadcast."""
        self.last = time.time()
        self._save()

    def lasted(self, created):
        """The broadcast made at `created` (time.time()) won't be sent to again: count it as a failure if it was
        younger than ok_after, and reset the count if older."""
        try:
            age = time.time() - float(created)
        except (TypeError, ValueError):
            return
        self.fails = self.fails + 1 if 0 <= age < self.ok_after else 0
        self._save()

    def _save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_text(json.dumps({"fails": self.fails, "last": self.last}))
            tmp.replace(self.path)
        except OSError as e:
            self.log(f"Could not save {self.path}: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for v in sys.argv[1:]:
        print(v, *check(v))
