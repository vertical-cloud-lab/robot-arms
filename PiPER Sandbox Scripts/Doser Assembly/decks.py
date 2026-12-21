"""Monday's decks (PR #95's bom/station-concept/monday): one line in clip_settings.py, DECK, sets
every number that changes between them, so nobody copies seven numbers by hand.

    DECK = ""    PR #114's wall test print on the table, as this folder had it (nothing changes)
    DECK = "C"   the clip with its tab turned 90 deg into a fin, pressed on while still held
    DECK = "A"   the clip as drawn, let go onto the wall's lead-ins, then pressed
    DECK = "B"   A on its own deck, with J6 opened to +60 deg (only after the cable check)

For each deck it sets the starting spots for teaching (the clip rack, the wall, the motor
cradle, the motor's seat), the heights, the clip's tab, whether the press holds the clip, the
travel height, and it adds the auger holder on PR #83's test clamp as a keep-out box. The spots
come from PR #95's bom/station-concept/monday/layout/deck-*.json, where each layout was searched
and run in MuJoCo, and checked with this folder's solver (pr114_check.py). They are only where
teaching starts: a run goes to the poses saved with teach, never to these.

PR #83's own settings.py is never edited. The auger holder's box is added in memory, by
poses.py, only while a deck is chosen, so PR #83's auger runs (whose grasp is inside it) are
untouched. B needs J6 to +60 deg; that stays a hand edit of PR #83's J6_RANGE_DEG, made only
after turning J6 by hand to +60 deg with the motors off and watching the camera's cable.
"""

import os

# The auger holder on PR #83's test clamp (clamp, wood blocks, tag 12): x, y, z from and to, mm,
# arm frame. A guess from PR #83's HOLDER_EXPECTED and photos (PR #95 monday/cell.py's
# REAL_KEEP_OUT). MEASURE it on Monday; if it reaches further, change it here.
AUGER_HOLDER_BOX = (255.0, 80.0, -10.0, 410.0, 390.0, 80.0)

DECKS = {
    "": {
        "about": "PR #114's wall test print on the table (clip_settings.py's own numbers)",
        "clip": {},
        "motor": {},
        "keep_out": {},
    },
    "C": {
        "about": "deck C: the turned clip (a fin along the wall), pressed on while held",
        "clip": {
            "WALL_EXPECTED": (163.6, 177.2, -139.0),  # the fingers close along the wall
            "WALL_BASE_MM": 4.0,                      # the plate in its nest
            "RACK_EXPECTED": (204.1, 28.4, 169.2),
            "RACK_CAP_MM": 20.0,
            "CLIP_TAB_MM": (16.0, 6.0, 12.0),         # the fin: 16 along the fingers' faces,
                                                      # 6 thick, 12 tall
            "PRESS_HELD": True,
        },
        "motor": {
            "CRADLE_EXPECTED": (156.9, 275.1, 41.6),  # the motor's middle; fingers across it
            "SLOT_EXPECTED": (180.1, 158.1, -139.0),
        },
        "keep_out": {"auger holder": AUGER_HOLDER_BOX},
    },
    "A": {
        "about": "deck A: the clip as drawn, let go onto the lead-ins, then pressed",
        "clip": {
            "WALL_EXPECTED": (162.4, 113.3, -120.0),  # the fingers close along the motor's axis
            "WALL_BASE_MM": 4.0,
            "RACK_EXPECTED": (214.0, 37.1, 171.1),
            "RACK_CAP_MM": 20.0,
            "TRAVEL_Z_MM": 87.0,                      # gives J5 0.29 deg instead of 0.04
            "PRESS_HELD": False,
        },
        "motor": {
            "CRADLE_EXPECTED": (131.0, 299.2, 47.7),
            "SLOT_EXPECTED": (149.8, 91.5, 150.0),
        },
        "keep_out": {"auger holder": AUGER_HOLDER_BOX},
    },
    "B": {
        "about": "deck B: A on its own deck, with J6 to +60 deg (PR #83's J6_RANGE_DEG, by hand, "
                 "only after the cable check)",
        "clip": {
            "WALL_EXPECTED": (172.9, 184.7, -27.0),
            "WALL_BASE_MM": 4.0,
            "RACK_EXPECTED": (220.3, 10.0, -27.1),
            "RACK_CAP_MM": 20.0,
            "PRESS_HELD": False,
        },
        "motor": {
            "CRADLE_EXPECTED": (137.9, 288.7, 34.8),
            "SLOT_EXPECTED": (195.4, 173.2, 63.0),
        },
        "keep_out": {"auger holder": AUGER_HOLDER_BOX},
    },
}


_BEFORE = {}  # (module, name) -> its value before any deck was applied (use_deck restores them)


def _set(module, key, value):
    _BEFORE.setdefault((module, key), getattr(module, key))
    setattr(module, key, value)


def apply(C, S, M=None, name=None):
    """Set the chosen deck's numbers on clip_settings (C), PR #83's settings (S, in memory only)
    and motor_settings (M). Returns the deck's description. Raises ValueError for an unknown
    deck. Called by poses.py, before anything else reads the settings. name: this deck instead
    of clip_settings.DECK (poses.use_deck, the tests); else CLIP_DECK in the environment, if set
    (dry runs); else clip_settings.DECK. Whatever an earlier call set is put back first."""
    given = name is not None
    env = None if given else os.environ.get("CLIP_DECK")
    if not given:
        name = _BEFORE.get((C, "DECK"), getattr(C, "DECK", "")) if env is None else env
    name = str(name or "").strip().upper()
    if name not in DECKS:
        where = "the deck" if given else "CLIP_DECK" if env is not None else "clip_settings.DECK"
        raise ValueError(f"{where} = {name!r}: use one of " + ", ".join(repr(k) for k in DECKS))
    for (module, key), value in _BEFORE.items():
        setattr(module, key, value)
    deck = DECKS[name]
    for key, value in deck["clip"].items():
        _set(C, key, value)
    if M is not None:
        for key, value in deck["motor"].items():
            _set(M, key, value)
    if deck["keep_out"]:
        boxes = dict(S.KEEP_OUT_BOXES)
        boxes.update(deck["keep_out"])
        _set(S, "KEEP_OUT_BOXES", boxes)
    _set(C, "DECK", name)
    return deck["about"] + (" (chosen in code: poses.use_deck)" if given
                            else " (CLIP_DECK in the environment)" if env is not None
                            else f" (clip_settings.DECK = {name!r})")
