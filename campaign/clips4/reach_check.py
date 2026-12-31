"""Quick reach check (not a simulation): grip the housing on the table, carry its mesh, and look
for poses where its lowest edge is beside clip 2 with every check passing."""
import sys, json, math, itertools
PR = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
sys.path.insert(0, PR)
import numpy as np
import pr_kin as K, pr_settings as S
mesh = json.load(open(f"{PR}/parts_plate.json"))["parts"]["body"]["v"]
M = np.array(mesh)[::3]
# housing on the table, camera: near face bottom from barrel end A to shelf end B (arm mm)
A = np.array([285.3, -68.3]); B = np.array([230.4, 40.2])
ERR = np.array([float(sys.argv[1]) if len(sys.argv) > 1 else -12.0, 0.0])  # model = camera + ERR
u = (A - B) / np.linalg.norm(A - B)           # mesh +Y (shelf -> barrel)
w = np.array([u[1], -u[0]])                    # mesh +X (u turned -90 deg)
mid = (A + B) / 2 + ERR
def h2arm(P):
    X, Y, Z = P[:, 0] - 60.8, P[:, 1] - 90.0, P[:, 2]
    xy = mid[None, :] + X[:, None] * w[None, :] + Y[:, None] * u[None, :]
    return np.c_[xy, Z]
H = h2arm(M)
def toolRT(q):
    R, p = K.tool(q); return np.array(R), np.array(p)
TF = float(sys.argv[2]) if len(sys.argv) > 2 else -7.7      # tip floor after plateat -8.2
clipX = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0    # shift of clip 2 in plate X
c2 = (175 + clipX, 145, 195 + clipX, 170)                    # clip 2, model plate X0 Y0 X1 Y1
yaw_w = math.degrees(math.atan2(w[1], w[0]))
results = []
import os
YG=[float(a) for a in os.environ.get('YG','100').split(',')]
ZT=[float(a) for a in os.environ.get('ZT','12').split(',')]
for Yg in YG:
    for Zt in ZT:
        g = mid + (62.3 - 60.8) * w + (Yg - 90.0) * u
        try:
            qg = K.ik([g[0], g[1], Zt], j6=-51.5)
            off = K.wrap90(K.finger_yaw(qg) - yaw_w)
        except K.IKError as e:
            print("grip", Yg, Zt, "IK:", e); continue
        R, p = toolRT(qg)
        local = (H - p) @ R                      # tool frame
        bad = K.problems(qg, 6.0, grasping=True, on_plate=[], set_down=True)
        print(f"grip Y{Yg:g} Z{Zt:g} off-square {off:.1f}: q {[round(v,1) for v in qg]} problems {bad[:1]}")
        if bad: continue
        best = None
        for j6 in [int(a) for a in os.environ.get('J6','-50,-35,-20,-5,10,25,37').split(',')]:
            for pitch in (None, -70, -55):
                for x in range(150, 340, 8):
                    for y in range(-400, -220, 8):
                        zz = 150.0
                        okz = False
                        for _ in range(4):
                            try:
                                q = K.ik([x, y, zz], seed=qg, j6=j6, pitch=pitch)
                            except K.IKError:
                                break
                            R2, p2 = toolRT(q)
                            C = local @ R2.T + p2
                            x0, y0, z0, yaw = S.PLATE_POSE
                            c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
                            dx, dy = C[:, 0] - x0, C[:, 1] - y0
                            PX, PY, PZ = c * dx + s * dy, -s * dx + c * dy, C[:, 2] - z0
                            err = PZ.min() - (TF + 2.0)
                            if abs(err) < 0.5:
                                okz = True; break
                            zz -= err
                        if not okz:
                            continue
                        low = PZ < TF + 6.0
                        inside = (PX > c2[0]) & (PX < c2[2]) & (PY > c2[1]) & (PY < c2[3]) & (PZ < 10 + TF + 8.2)
                        if inside.any(): continue
                        sideX = low & (PX >= c2[2]) & (PX < c2[2] + 12) & (PY > c2[1] - 5) & (PY < c2[3] + 5)
                        sideY = low & (PY >= c2[3]) & (PY < c2[3] + 12) & (PX > c2[0] - 5) & (PX < c2[2] + 5)
                        if not (sideX.any() or sideY.any()): continue
                        pts = [list(v) for v in C[::2]]
                        bad = K.problems(q, 0.0, grasping=True, carried=pts, on_plate=[], tip_floor=TF)
                        side = "+X" if sideX.any() else "+Y"
                        results.append((Yg, Zt, j6, pitch, x, y, round(zz, 1), side, bad[:1], [round(v, 2) for v in q]))
                        if not bad:
                            print("  OK", Yg, Zt, j6, pitch, (x, y, round(zz, 1)), side, [round(v,1) for v in q], flush=True)
ok = [r for r in results if not r[-1]]
from collections import Counter
print("candidates", len(results), "ok", len(ok))
print(Counter(r[-1][0].split(" (")[0][:60] for r in results if r[-1]).most_common(8))
json.dump(results, open(os.environ.get("OUT","/tmp/c2/reach_results.json"), "w"))
