"""Ways to do Monday's assembly, side by side (#94): what each needs, and how much room it leaves, from the layout
searches (layout_search.py) and MuJoCo runs of the same plan (cell.py).

- "as drawn": the parts as they are; a person puts the plate in the nest, the arm brings the motor and the clip.
- "clip tab turned": the same, with the clip's grip tab turned 90 deg (fixtures.py prints it and its rack).
- "J6 to +60": the same as "as drawn", if Monday's check shows the camera's cable lets J6 reach +60 deg.
- "shorter sleeves": "as drawn"'s layout with 135 mm assembly sleeves in place of the lab's 162 mm ones.
- "arm does all four steps": animate_station's whole sub-assembly (plate from a tray, outbox), layout L2.

    python monday/ways.py      # writes monday/layout/ways.json
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import cell                                   # noqa: E402
import layout_search as ls                    # noqa: E402

SEARCHES = {"as drawn": "search.json", "clip tab turned": "search-turned-tab.json", "J6 to +60": "search-j6-60.json"}
NEEDS = {"as drawn": "nothing new but the motor cradle",
         "clip tab turned": "the turned clip and its rack (fixtures.py: 52 min, 28 g on the A1 mini); PR #114's "
                            "clip step with EASE_MM = -22, so that it presses the clip on while still gripping it",
         "J6 to +60": "a check that the camera's cable lets J6 reach +60 deg (PR #83's window stops at +38)",
         "shorter sleeves": "135 mm assembly sleeves, and a new TCP in PR #83 and PR #114 (FINGERTIP_MM)",
         "arm does all four steps": "a tray and an outbox inside the ring, and the plate gripped by its wall"}


def summary(res: dict) -> dict:
    return {k: res.get(k) for k in ("ok", "error", "overlaps", "contacts_mm", "seated", "joints_real_deg",
                                    "arm_time_s", "nest_j6_margin_deg")}


def main() -> None:
    out = {"_method": __doc__, "ways": {}}
    for name, f in SEARCHES.items():
        row, layout = ls.chosen(HERE / "layout" / f)
        cell.LAYOUTS[f"W {name}"] = layout
        res, _ = cell.run(f"W {name}", "as modelled")
        out["ways"][name] = {"needs": NEEDS[name], "spots": row["spots"], "margins": row["margins"],
                             "sim": summary(res)}
        print(name, json.dumps(out["ways"][name]["margins"]), res.get("ok"), res.get("contacts_mm"), flush=True)
    # shorter sleeves, on "as drawn"'s layout
    row, layout = ls.chosen(HERE / "layout" / SEARCHES["as drawn"])
    cell.LAYOUTS["W short"] = layout
    res, _ = cell.run("W short", "as modelled", sleeve_mm=135.0)
    reach = json.loads((HERE / "reach.json").read_text())["ceiling_mm"]
    gain = max(a - b for a, b in zip(reach["assembly sleeves, 135 mm, tilted 0 deg"],
                                     reach["lab sleeves, 162 mm, tilted 0 deg"]))
    m = dict(row["margins"])
    m["reach (mm)"] = round(m["reach (mm)"] + gain, 1)
    out["ways"]["shorter sleeves"] = {"needs": NEEDS["shorter sleeves"], "spots": row["spots"], "margins": m,
                                      "sim": summary(res)}
    print("shorter sleeves", json.dumps(m), res.get("ok"), res.get("contacts_mm"), flush=True)
    # the arm does all four steps (L2: animate_station's spots for it, inside the ring)
    res, _ = cell.run("L2", "as modelled")
    out["ways"]["arm does all four steps"] = {"needs": NEEDS["arm does all four steps"],
                                              "spots": cell.LAYOUTS["L2"]["spots"], "margins": None,
                                              "sim": summary(res)}
    print("all four", res.get("ok"), res.get("error"), res.get("overlaps"), res.get("contacts_mm"), flush=True)
    (HERE / "layout" / "ways.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
