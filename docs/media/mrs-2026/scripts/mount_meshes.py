"""Tessellate this PR's exports/assembly.step (gripper-STEP frame, mm) and write each solid as an
STL in the Digital Twin's flange frame (DH frame 6, metres), for two candidate orientations."""
import sys, json, numpy as np, cadquery as cq, trimesh

STEP = sys.argv[1]
OUT = sys.argv[2]
AX_X, AX_Z, FLANGE_Y = -7.91, 1.92, 64.98          # piper_mount.Params: J6 axis and flange face
NAMES = {0: "bracket", 1: "pod", 2: "carrier", 3: "spacer1", 4: "spacer2", 5: "spacer3", 6: "spacer4",
         7: "hq_pcb", 8: "hq_mount", 9: "hq_screw1", 10: "hq_screw2", 11: "hq_lens", 12: "small1",
         13: "small2", 14: "cm3w_a", 15: "cm3w_b", 16: "pi5"}

def to_flange(v, sign):
    """Gripper-STEP frame (mm) -> twin flange frame (m). The fingers travel along STEP z and
    the twin housing's long axis (flange x); the camera side (STEP -x) is the twin's camera
    tab (flange +y); the tool axis is STEP -y = flange +z. `sign` flips x and y together."""
    v = np.asarray(v, float)
    x, y, z = v[:, 0] - AX_X, v[:, 1], v[:, 2] - AX_Z
    return np.c_[sign * z, -sign * x, FLANGE_Y - y] / 1000.0

solids = cq.importers.importStep(STEP).solids().vals()
info = {}
for i, s in enumerate(solids):
    if i not in NAMES:
        continue
    verts, tris = s.tessellate(0.15, 0.3)
    V = np.array([(p.x, p.y, p.z) for p in verts]); F = np.array(tris)
    for sign in (1, -1):
        m = trimesh.Trimesh(to_flange(V, sign), F, process=False)   # a rotation: winding is kept
        m.export(f"{OUT}/{NAMES[i]}_{'p' if sign > 0 else 'n'}.stl")
    info[NAMES[i]] = {"volume_mm3": round(s.Volume(), 1)}
json.dump(info, open(f"{OUT}/meshes.json", "w"), indent=1)
print(info)
