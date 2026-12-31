import sys, json, math
PR = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, PR)
import numpy as np
import pr_kin as K, pr_settings as S, jog as J
mesh = J.load_mesh()
pose = J.housing_pose_from_camera()
H = np.array(J.housing_points(mesh, pose, step=2))
Hm = np.array(mesh["body"]["v"][::2])           # mesh coords, same order
x, y, yaw = pose
u = np.array([math.cos(math.radians(yaw)), math.sin(math.radians(yaw))]); w = np.array([u[1], -u[0]])
YG = float(sys.argv[1]) if len(sys.argv) > 1 else 54.0
ZT = float(sys.argv[2]) if len(sys.argv) > 2 else 16.0
XC = 60.8 + 18.4 / 2   # middle of the width
g = np.array([x, y]) + (XC - 60.8) * w + (YG - 90.0) * u
wyaw = math.degrees(math.atan2(w[1], w[0]))
best = None
for j6 in np.arange(-52, 38.1, 0.5):
    try:
        q = K.ik([g[0], g[1], ZT], j6=float(j6))
    except K.IKError:
        continue
    off = abs(K.wrap90(K.finger_yaw(q) - wyaw))
    if best is None or off < best[0]:
        best = (off, q)
off, qg = best
print("grip at", g.round(1), "z", ZT, "q", [round(v, 2) for v in qg], "off-square", round(off, 1),
      "pitch", round(K.reach_and_pitch(qg)[2], 1))
print("grip pose problems (housing not an obstacle):", K.problems(qg, 20.0, grasping=True, on_plate=[], set_down=True)[:2])
R, p = K.tool(qg); R = np.array(R); p = np.array(p)
local = (H - p) @ R
far = (Hm[:, 1] > 146) & (Hm[:, 2] < 1.0)    # the far (barrel) end's bottom edge
print("far end points", far.sum())
def plate_xyz(C):
    x0, y0, z0, yw = S.PLATE_POSE
    c, s = math.cos(math.radians(yw)), math.sin(math.radians(yw))
    dx, dy = C[:, 0] - x0, C[:, 1] - y0
    return np.c_[c * dx + s * dy, -s * dx + c * dy, C[:, 2] - z0]
target = np.array([178.0, 152.0, 2.6 - 8.2])
yaw_arm = 130.0 + S.PLATE_POSE[3]
out = []
for pitch in (None, -85, -80, -75, -70, -65, -60):
    tcp = np.array(S.plate_to_arm(106, 88, 19 - 8.2 + 10))
    q = None
    for it in range(12):
        try:
            q = K.ik(list(tcp), yaw=yaw_arm, pitch=pitch, seed=q)
        except K.IKError as e:
            q = None; err = str(e); break
        R2, p2 = K.tool(q); C = local @ np.array(R2).T + np.array(p2)
        P = plate_xyz(C)
        fe = P[far]
        # the end's lowest far point
        k = np.argmin(fe[:, 2] - 0.01 * fe[:, 1])
        d = target - fe[k]
        tcp = tcp + np.array([-d[0], -d[1], d[2]])   # plate X,Y are roughly -x, -y in the arm frame
        if np.abs(d).max() < 0.5:
            break
    if q is None:
        print("pitch", pitch, "IK:", err); continue
    pts = [list(v) for v in C]
    bad = K.problems(q, 20.0, grasping=True, carried=pts, on_plate=[], tip_floor=-7.7)
    cl = K.clearances(q, 20.0, carried=pts)
    tilt = np.ptp(P[(Hm[:, 2] < 1.0)][:, 2])
    print(f"pitch {pitch}: q {[round(v,1) for v in q]} far end {fe[k].round(1)} housing low {P[:,2].min():.1f} "
          f"bottom spread {tilt:.1f} mm | problems {bad[:2]}")
    print("   clearances:", sorted(cl.items(), key=lambda kv: kv[1] if not isinstance(kv[1], tuple) else kv[1][0])[:7])
    if pitch is None:
        # the two draw legs, holding pitch and J6, the far end held at its height
        pitch0 = K.reach_and_pitch(q)[2]
        qq = q
        for leg, (L, ang) in enumerate(((81, 245), (68, 227))):
            a = math.radians(ang + S.PLATE_POSE[3])
            start = K.tcp(qq); end = [start[0] + L * math.cos(a), start[1] + L * math.sin(a), start[2]]
            try:
                path = K.line(qq, start, end, 2.0, None, qq[5], pitch0)
            except K.IKError as e:
                print("  leg", leg + 1, "IK:", e); break
            worst = None
            for qk in path:
                R2, p2 = K.tool(qk); C = local @ np.array(R2).T + np.array(p2)
                b = K.problems(qk, 20.0, grasping=True, carried=[list(v) for v in C], on_plate=[], tip_floor=-7.7)
                if b:
                    worst = b[0]; break
            P = plate_xyz(C)
            print(f"  leg {leg + 1}: {len(path)} poses, end q {[round(v,1) for v in path[-1]]}, problems: {worst}, housing low {P[:,2].min():.1f}, far end now {P[far][np.argmin(P[far][:,2])].round(1)}")
            qq = path[-1]

# --- start hover and the way in, as jog would run it
qs = K.ik(list(K.tcp(q_start)), yaw=None, j6=-21.8) if False else None
