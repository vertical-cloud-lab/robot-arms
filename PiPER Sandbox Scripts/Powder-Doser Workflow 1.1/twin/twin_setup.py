"""Find the Digital Twin package (PR #77, `PiPER Sandbox Scripts/Digital Twin/`) and put it on
sys.path, without changing the working directory.

Looked for, in this order:
1. the folder in the environment variable DIGITAL_TWIN_DIR;
2. `../../Digital Twin` from this file, where it sits once PR #77 is merged;
3. /tmp/dt/PiPER Sandbox Scripts/Digital Twin (where these scripts were first run).

The scripts here were written against PR #77's branch `claude/issue-76-20261114-0436` at commit
2600668. To fetch exactly that copy:

    git fetch origin claude/issue-76-20261114-0436
    mkdir -p /tmp/dt && git archive 2600668 "PiPER Sandbox Scripts/Digital Twin" | tar -x -C /tmp/dt
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PINNED = "2600668"
FETCH = ('git fetch origin claude/issue-76-20261114-0436 && mkdir -p /tmp/dt && '
         f'git archive {PINNED} "PiPER Sandbox Scripts/Digital Twin" | tar -x -C /tmp/dt')
CANDIDATES = [
    os.environ.get("DIGITAL_TWIN_DIR", ""),
    os.path.normpath(os.path.join(HERE, "..", "..", "Digital Twin")),
    "/tmp/dt/PiPER Sandbox Scripts/Digital Twin",
]


def twin_dir():
    """The Digital Twin folder (the one holding the `digital_twin` package), on sys.path."""
    for d in CANDIDATES:
        if d and os.path.isdir(os.path.join(d, "digital_twin")):
            if d not in sys.path:
                sys.path.insert(0, d)
            return d
    raise RuntimeError("The Digital Twin (PR #77) wasn't found. Set DIGITAL_TWIN_DIR, or fetch "
                       f"the pinned copy from the repo's root:\n    {FETCH}")


TWIN_DIR = twin_dir()
os.environ.setdefault("MUJOCO_GL", "egl")  # headless rendering (osmesa also works)
