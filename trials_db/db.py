"""Connection, record helpers and the rules every record follows.

The database is the lab's MongoDB `robot-arms` database (see CLAUDE.md, "MongoDB"). Two
collections hold the trials:

- `sessions`: one document per arm session, i.e. one script run with the arm powered.
- `attempts`: one document per attempt inside a session: a graded pick-and-place run, a
  cycle-test leg, a teleop session, one up/down pass, a calibration start, and so on.

`meta` holds one document, `_id: "schema"`, describing the schema version and the last import.

Everything in this database is published: byu-vcl's weekly backup puts every database on the
cluster in a public Zenodo record with a permanent DOI. So records carry no hostnames, IP
addresses or credentials, and no one's name but lab members' (`lab_members.txt`), which stay as
written. Free text goes through `scrub()` first.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import urllib.parse

SCHEMA_VERSION = 1
REPO = "vertical-cloud-lab/robot-arms"

# Outcomes an attempt or session can have. Keep this list short; put detail in stop_reason.
OUTCOMES = (
    "success",  # did what it was meant to
    "partial",  # some of it worked (e.g. gripped but didn't lift)
    "failure",  # ran to the end but didn't do the job
    "stopped",  # a limit or safety check stopped it
    "refused",  # the script refused to start or to move
    "aborted",  # a person or a lost connection ended it early
    "error",  # crashed
)

def _name_re():
    """Names of people outside the lab, from TRIALS_DB_NAMES (comma-separated), kept out of the repo.

    scrub() replaces these with "a person". Lab members' names aren't replaced: they're in
    lab_members.txt and published as written. check_names() then flags any other capitalised
    word in the records, so a name nobody listed is caught before it's published.
    """
    names = [n.strip() for n in os.environ.get("TRIALS_DB_NAMES", "").split(",") if n.strip()]
    if not names:
        return None
    return re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b")


def scrub(text):
    """Replace names in TRIALS_DB_NAMES with "a person", and remove home paths and anything
    host-like from free text."""
    if text is None:
        return None
    text = str(text)
    name_re = _name_re()
    if name_re:
        text = name_re.sub("a person", text)
    text = re.sub(r"/home/[A-Za-z0-9_.-]+/", "~/", text)
    text = re.sub(r"\b[\w-]+\.ts\.net\b", "<host>", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<ip>", text)
    for var in ("ARM_PI_HOSTNAME", "CAM_PI_HOSTNAME", "CAM2_PI_HOSTNAME", "H2D_IP", "A1_MINI_IP"):
        val = os.environ.get(var)
        if val and len(val) > 3:
            text = text.replace(val, "<host>")
    return text


def utc(s):
    """Parse an ISO-8601 or unix time into an aware UTC datetime (None passes through)."""
    if s is None or s == "":
        return None
    if isinstance(s, dt.datetime):
        return s if s.tzinfo else s.replace(tzinfo=dt.timezone.utc)
    if isinstance(s, (int, float)):
        return dt.datetime.fromtimestamp(float(s), tz=dt.timezone.utc)
    s = str(s).strip().replace("Z", "+00:00")
    return dt.datetime.fromisoformat(s).astimezone(dt.timezone.utc)


def compact(t):
    """2026-12-11T02:32:27Z -> 20261211T023227Z, the form used in _ids."""
    return utc(t).strftime("%Y%m%dT%H%M%SZ")


def session_id(t):
    return "s-" + compact(t)


def gh_url(commit, path):
    """A link to a file on GitHub, pinned to a full commit so it never moves."""
    return f"https://github.com/{REPO}/blob/{commit}/{urllib.parse.quote(path)}"


def num(x):
    """'1.25' -> 1.25, '' -> None, 'A' -> 'A'."""
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return x
    x = str(x).strip()
    if x == "":
        return None
    try:
        v = float(x)
    except ValueError:
        return x
    return int(v) if re.fullmatch(r"[+-]?\d+", x) else v


def clean(d):
    """Drop None values and empty containers, recursively, so documents stay small."""
    if isinstance(d, dict):
        out = {}
        for k, v in d.items():
            v = clean(v)
            if v is None or v == {} or v == []:
                continue
            out[k] = v
        return out
    if isinstance(d, list):
        return [clean(v) for v in d]
    return d


def connect(uri=None, database=None):
    """Return the `robot-arms` database. Reads MONGODB_URI and MONGODB_DATABASE; never print them."""
    import pymongo

    client = pymongo.MongoClient(uri or os.environ["MONGODB_URI"], serverSelectionTimeoutMS=20000,
                                 tz_aware=True)
    return client[database or os.environ.get("MONGODB_DATABASE", "robot-arms")]


def ensure_indexes(db):
    import pymongo

    db.sessions.create_index([("started_at", pymongo.ASCENDING)])
    db.sessions.create_index([("task", pymongo.ASCENDING), ("started_at", pymongo.ASCENDING)])
    db.attempts.create_index([("session_id", pymongo.ASCENDING)])
    db.attempts.create_index([("task", pymongo.ASCENDING), ("started_at", pymongo.ASCENDING)])
    db.attempts.create_index([("outcome", pymongo.ASCENDING)])
    db.attempts.create_index([("campaign", pymongo.ASCENDING), ("counted", pymongo.ASCENDING)])


def upsert(db, collection, docs):
    """Replace each document by _id (insert if new). Returns (inserted, replaced)."""
    import pymongo

    ops = [pymongo.ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in docs]
    if not ops:
        return 0, 0
    res = db[collection].bulk_write(ops, ordered=False)
    return res.upserted_count, res.modified_count + res.matched_count - res.modified_count


_CAPWORD = re.compile(r"(?<![\w./-])([A-Z][a-z]{2,})\b")


def allowed_words():
    """The capitalised words the name check lets through.

    `allowed_words.txt` holds ordinary words, and `lab_members.txt` lab members' names, which
    are published as written. Every word in either file counts; text after a `#` doesn't.
    """
    words = set()
    for name in ("allowed_words.txt", "lab_members.txt"):
        with open(os.path.join(os.path.dirname(__file__), name)) as f:
            for line in f:
                words.update(re.findall(r"[A-Za-z]+", line.split("#", 1)[0]))
    return words


def check_names(docs, allow):
    """Capitalised words in string values that aren't in `allow` (allowed_words()): these might
    be the name of someone outside the lab, so review them before publishing."""
    seen = {}

    def walk(v, where):
        if isinstance(v, str):
            if v.startswith("http"):
                return
            for m in _CAPWORD.finditer(v):
                w = m.group(1)
                if w not in allow:
                    seen.setdefault(w, where)
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, where)
        elif isinstance(v, list):
            for x in v:
                walk(x, where)

    for d in docs:
        walk(d, d.get("_id"))
    return seen


WITHHELD = "[withheld]"


def withhold_words(docs, allow):
    """Replace, in place, every capitalised word that check_names() would flag with WITHHELD.

    Returns the _ids of the records it changed.

    For unattended runs (the refresh at the end of every @claude run), whose logs are public:
    a word that might be a name is neither published nor printed, and the upload goes ahead.
    Every refresh rebuilds every record, so once the word is added to allowed_words.txt, or the
    name to lab_members.txt, the next refresh puts the text back. A name added to
    TRIALS_DB_NAMES instead comes back as "a person" (that one needs FORCE=1).
    """
    def fix(v):
        if isinstance(v, str):
            if v.startswith("http"):
                return v
            return _CAPWORD.sub(lambda m: m.group(1) if m.group(1) in allow else WITHHELD, v)
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        if isinstance(v, list):
            return [fix(x) for x in v]
        return v

    changed = []
    for d in docs:
        before = repr(d)
        for k in list(d):
            if k != "_id":
                d[k] = fix(d[k])
        if repr(d) != before:
            changed.append(d.get("_id"))
    return changed


def hide_unknown_words():
    """True when TRIALS_DB_UNKNOWN_WORDS=withhold: withhold unknown words instead of stopping."""
    return os.environ.get("TRIALS_DB_UNKNOWN_WORDS", "").strip().lower() == "withhold"
