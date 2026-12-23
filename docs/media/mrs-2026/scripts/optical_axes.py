"""Write the HQ's and Camera Module 3 Wide's CAD poses (lens front, view direction, image up,
in the gripper-STEP frame, mm) and fields of view to optical_axes.json. Run from
piper-camera-mount/cad/ (needs cadquery): python optical_axes.py <out.json>"""
import json, sys
import piper_mount as pm

p = pm.Params()
out = {k: [list(v.toTuple()) for v in vs] for k, vs in pm.optical_axes(p).items()}
out.update(hq_fov=list(pm.hq_fov(p)), cm3w_fov=list(pm.CM3W_FOV), hq_roll=p.hq_roll, toe=p.toe_deg)
json.dump(out, open(sys.argv[1], "w"), indent=1)
