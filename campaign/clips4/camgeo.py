import json, numpy as np
PR = "/home/runner/work/robot-arms/robot-arms/PiPER Sandbox Scripts/Print Removal"
cal = json.load(open(f"{PR}/front_camera_calibration.json"))
K = np.array(cal["K"]); k1, k2 = cal["dist"][:2]
C2A = np.array(cal["cam_in_arm"]); A2C = np.linalg.inv(C2A)
def proj(P):
    p = A2C @ np.array([*P, 1.0]); x, y = p[0]/p[2], p[1]/p[2]; r2 = x*x+y*y; f = 1+k1*r2+k2*r2*r2
    return (K[0,0]*x*f+K[0,2], K[1,1]*y*f+K[1,2])
def ray(u, v):
    xd, yd = (u-K[0,2])/K[0,0], (v-K[1,2])/K[1,1]; x, y = xd, yd
    for _ in range(20):
        r2 = x*x+y*y; f = 1+k1*r2+k2*r2*r2; x, y = xd/f, yd/f
    d = C2A[:3,:3] @ np.array([x, y, 1.0]); return C2A[:3,3], d/np.linalg.norm(d)
def to_plane(u, v, z=0.0):
    o, d = ray(u, v); t = (z-o[2])/d[2]; return o + t*d
