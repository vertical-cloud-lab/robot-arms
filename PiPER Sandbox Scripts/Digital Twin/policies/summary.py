"""The comparison table from docs/policy_*.json -> docs/summary.json and a markdown table."""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "docs")
ROWS = [
    ("planner_close", "Planner choosing the closing line too (60-160 deg), 32 simulated pushes per decision", "the twin and the clip's pose"),
    ("planner_wide", "Wide planner: sampling MPC in the twin, 24 simulated pushes per decision from any side", "the twin (mesh, IK, keep-outs) and the clip's pose"),
    ("planner", "Planner: the same, 16 pushes from behind only", "the twin and the clip's pose"),
    ("scripted", "Scripted sweep (what took clip 1 off)", "the clip's pose"),
    ("bc", "DAgger imitation of the sweep (2x64 MLP)", "the clip's pose; 220 sim episodes to train (90 s)"),
    ("distilled", "Distilled planner (2x64 MLP imitating the wide planner)", "the clip's pose; 200 planner episodes to train"),
    ("smolvla", "SmolVLA base (450M), zero-shot", "front + wrist images, joint state; nothing else"),
    ("random", "Random steps (the floor)", "nothing"),
]


def pushes(trace):
    """Number of times the sleeves came down (up -> down) in a trace."""
    n, prev = 0, 1
    for t in trace:
        if prev == 1 and t[2] == 0:
            n += 1
        prev = t[2]
    return max(n, 1)


def main():
    out = []
    for key, what, needs in ROWS:
        row = {"key": key, "method": what, "needs": needs}
        # main set: 60 steps; hard set: 150 steps for every method
        for tag, suf in (("main", ""), ("hard", "_hard")):
            p = os.path.join(D, f"policy_{key}{suf}.json")
            if not os.path.exists(p):
                continue
            r = json.load(open(p))
            runs = r["runs"]
            row[tag] = {"n": len(runs), "success": int(sum(x["success"] for x in runs)),
                        "off_other_edge": int(sum(x.get("off_elsewhere", False) for x in runs)),
                        "never_moved_mm<5": int(sum(np.hypot(x["clip_end"][0] - x["start"][0], x["clip_end"][1] - x["start"][1]) < 5
                                                    for x in runs)),
                        "median_refused": float(np.median([x.get("refused", 0) for x in runs])),
                        "landed_on_clip": int(sum(x.get("landed_on_clip", 0) > 0 for x in runs))}
            if tag == "main":
                if key == "smolvla":
                    # the median over episodes run with the CPU to itself (others shared it with a planner run)
                    row["s_per_decision"] = f"{np.median([x['s_per_chunk'] for x in runs if x.get('chunks') and x['s_per_chunk'] < 3]):.1f} s per 50-action chunk on 4 CPU threads (re-planned every 10 steps)"
                elif key.startswith("planner"):
                    row["s_per_decision"] = f"{np.median([x['wall_s'] / pushes(x['trace']) for x in runs if x['decisions']]):.1f} s per push (planning + executing, 1 core)"
                else:
                    row["s_per_decision"] = "< 1 ms per step (the step itself, simulated, ~50 ms)"
        out.append(row)
    json.dump(out, open(os.path.join(D, "summary.json"), "w"), indent=1)
    print("| Method | Needs | Time per decision | Main (Y 25-75) | Hard (Y 75-125) |")
    print("|---|---|---|---|---|")
    for r in out:
        m, h = r.get("main"), r.get("hard")
        f = lambda s: f"{s['success']}/{s['n']} ({s['success'] / s['n']:.0%})" if s else "-"
        print(f"| {r['method']} | {r['needs']} | {r.get('s_per_decision', '-')} | {f(m)} | {f(h)} |")


if __name__ == "__main__":
    main()
