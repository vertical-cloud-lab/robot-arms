import sys, os, math
D = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, D); sys.path.insert(0, os.path.join(D, "..", "Arm Control"))
import pr_kin as K
q126 = [-33.47, 49.66, -18.05, 0.0, 44.77, 22.98]
q128 = [-33.47, 46.85, -24.24, 0.0, 53.74, 22.98]
ready = [3.91, 20.10, -20.09, 0.0, 5.07, -51.99]
along, across, down = K.finger_axes(q126)
t = K.tips_centre(q126)
c = K.add(t, down, -17.1)
ends = (K.add(c, across, -26), K.add(c, across, 26))
def seg_d(p, a, b):
    ab = [y - x for x, y in zip(a, b)]; ap = [y - x for x, y in zip(a, p)]
    s = max(0, min(1, sum(i*j for i, j in zip(ab, ap)) / sum(i*i for i in ab)))
    return math.dist(p, [x + s*y for x, y in zip(a, ab)])
print("bar centre", [round(v,1) for v in c], "tips at release", [round(v,1) for v in t])
for name, path in (("lift 30 (#128)", K.joint_line(q126, q128, 30)), ("READY (#129)", K.joint_line(q128, ready, 200))):
    best = None
    for i, q in enumerate(path):
        for nm, p, rad in K.body_points(q, 24.2):
            if nm not in ("sleeve", "sleeve tip", "gripper"): continue
            d = seg_d(p, *ends) - 12.5 - rad
            if best is None or d < best[0]: best = (d, nm, i, [round(x,1) for x in q])
    print(name, "closest to the bar: %.1f mm (%s) at step %d/%d q %s" % (best[0], best[1], best[2], len(path)-1, best[3]))
q = q128
print("at #128 end, closest per step of READY path:")
for i, q in enumerate(K.joint_line(q128, ready, 20)):
    d = min(seg_d(p, *ends) - 12.5 - rad for nm, p, rad in K.body_points(q, 24.2) if nm in ("sleeve","sleeve tip","gripper"))
    print(i, round(d,1), [round(v,1) for v in K.tips_centre(q)])
