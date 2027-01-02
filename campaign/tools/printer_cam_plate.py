#!/usr/bin/env python3
"""Printer camera pixel -> slicer plate (X, Y) at gear-top height (12 mm), by a homography fitted to 8 known gear tops
(leg 1, plate 2). printer_cam_plate.py X,Y [X,Y ...]. Image +x is plate +Y, image +y is plate +X."""
import numpy as np, sys
img=np.array([(478,597),(410,672),(330,770),(238,890),(367,595),(295,665),(212,755),(115,860)],float)
pl=np.array([(28,72),(68,72),(108,72),(148,72),(28,32),(68,32),(108,32),(148,32)],float)
A=[]
for (x,y),(X,Y) in zip(img,pl):
    A.append([x,y,1,0,0,0,-X*x,-X*y,-X]); A.append([0,0,0,x,y,1,-Y*x,-Y*y,-Y])
_,_,V=np.linalg.svd(np.array(A)); H=V[-1].reshape(3,3)
def m(x,y):
    v=H@[x,y,1]; return v[:2]/v[2]
for (x,y),(X,Y) in zip(img,pl): print("fit",(X,Y),np.round(m(x,y),1))
for a in sys.argv[1:]:
    x,y=map(float,a.split(',')); print(a,"->",np.round(m(x,y),1))
