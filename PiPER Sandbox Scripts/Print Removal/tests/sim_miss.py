"""remove_parts.py on the simulated arm with nothing between the sleeves at the grip: the
simulated part never stops them, so they close to their target. For the missed-grip test in
test_remove_parts.py; takes remove_parts.py's arguments (use --dry-run)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
os.chdir(ROOT)
import remove_parts as RP  # noqa: E402

_new = RP.SimPiper.__new__


def _empty_new(cls):
    sim = _new(cls)
    type(sim).object_width = property(lambda self: None, lambda self, v: None)
    return sim


RP.SimPiper.__new__ = staticmethod(_empty_new)
sys.argv = [os.path.join(ROOT, "remove_parts.py")] + sys.argv[1:]
sys.exit(RP.main())
