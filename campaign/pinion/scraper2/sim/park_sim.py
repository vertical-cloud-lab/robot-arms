import sys, os, json
D = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, D); sys.path.insert(0, os.path.join(D, "..", "Arm Control"))
import pr_kin as K, pr_settings as S
import Up_and_Down as UD
now = [3.91, 20.01, -20.09, 0.0, 5.07, -51.99]
rest = [3.99, -1.87, 1.74, -0.46, 23.18, -52.35]      # jog_run_20270101b.log line 4
ready = UD.level([rest[0], 20.0, -20.0, S.J4_DEG, rest[4], S.PARK_J6_DEG])
home = UD.level([rest[0], 0.0, 0.0, S.J4_DEG, rest[4], S.PARK_J6_DEG])
land = UD.level([rest[0], min(rest[1] + 0.4, 0.0), max(rest[2] - 0.4, 0.0), *home[3:]])
lower = [*land[:4], rest[4] + 0.5, land[5]]
print("ready", ready, "\nhome", home, "\nland", land, "\nlower", lower)
gap = 24.2
segs = [("now->READY", now, ready), ("READY->home", ready, home), ("home->land", home, land), ("land->lower gripper", land, lower)]
rows = []
for name, a, b in segs:
    worst = {}
    for q in K.joint_line(a, b, 80):
        c = K.clearances(q, gap)
        for k, v in c.items():
            d = v[0] if isinstance(v, tuple) else v
            if k not in worst or d < worst[k][0]:
                worst[k] = (round(d, 1), v[1] if isinstance(v, tuple) else "", [round(x, 2) for x in q])
        tips = K.tips_centre(q)
    print(f"\n{name}: end tips {[round(t,1) for t in K.tips_centre(b)]}")
    for k, (d, who, q) in sorted(worst.items(), key=lambda kv: kv[1][0]):
        print(f"   {k:10s} closest {d:7.1f} mm ({who})")
    rows.append((name, worst))
