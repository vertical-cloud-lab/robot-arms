#!/usr/bin/env python3
"""The motor's carry height (#94, 21 Dec): each Monday deck's chosen layout run through the whole MuJoCo plan
(monday/cell.py, the cell as the lab has it) with the motor carried at the old height and the new one, to check
that 2.5 mm lower still touches nothing and both parts still seat.

motor_step.py (PR #114's folder, on the motor step's branch) lowered motor_settings.TRAVEL_Z_MM from 78.5 to 76 mm
(PR #114's TCP, 6 mm over the sleeves' tips): at 78.5, deck A's cradle had 0.1 deg of J5 to spare. In cell.py the
TCP is 20 mm over the tips, so the same heights are Z_STEP["motor"] = 0.0925 and 0.090 m.

    python monday/iterations/motor-travel/travel.py        # about 3 min; writes travel.json here
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
MONDAY = HERE.parent.parent
sys.path.insert(0, str(MONDAY))
sys.path.insert(0, str(MONDAY.parent))

import cell  # noqa: E402
import layout_search as ls  # noqa: E402

DECKS = {"C": "search-turned-tab.json", "A": "search.json", "B": "search-j6-60.json"}
HEIGHTS = {"78.5 mm (before)": 0.0925, "76 mm (now)": 0.090}


def main() -> None:
    out = []
    configure = cell.configure
    for deck, name in DECKS.items():
        _, lay = ls.chosen(MONDAY / "layout" / name)
        cell.LAYOUTS[f"deck {deck}"] = dict(lay, name=f"deck {deck}, the chosen layout of {name}")
        for label, z in HEIGHTS.items():
            def patched(layout, z=z):
                configure(layout)
                cell.st.Z_STEP["motor"] = z
            cell.configure = patched
            try:
                r, sim = cell.run(f"deck {deck}", "as modelled")
            finally:
                cell.configure = configure
            row = {"deck": deck, "motor carry (PR #114's TCP)": label, "z_step_motor_m": z,
                   **{k: r.get(k) for k in ("ok", "error", "contacts_mm", "seated", "arm_time_s", "overlaps")}}
            if sim is not None:
                row["max_joint_deg"] = {k: v for k, v in (r.get("joints_real_deg") or {}).items()}
            print(json.dumps(row), flush=True)
            out.append(row)
    (HERE / "travel.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
