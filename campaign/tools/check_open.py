import sys, time
sys.path.insert(0, "."); sys.path.insert(0, "../Arm Control")
import pr_settings as S
gap = float(sys.argv[1])
S.PARTS[0]["open_mm"] = gap
import remove_parts as RP
ready = [-3.34, 20.0, -20.0, 0.0, 5.0, -52.0]
t0 = time.time()
plan = RP.Plan(RP.load_parts(), ready=ready)
probs, clear = plan.check()
print(f"open {gap} mm: problems:", probs or "none", f"({time.time()-t0:.0f} s)")
for k in ("housing itself", "clip 1", "clip 2", "toolhead", "gantry", "table"):
    if k in clear:
        d, who, what = clear[k]; print(f"  closest to the {k}: {d:.1f} mm ({who}, {what})")
if len(sys.argv) > 2:
    sh = plan.check_shifts()
    print(f"shifted grasps (24, up to {S.SHIFT_MAX_MM} mm):", sh or "all pass", f"({time.time()-t0:.0f} s)")
