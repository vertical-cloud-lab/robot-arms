#!/usr/bin/env python3
"""Blue gears on the A1 mini plate in a printer-camera JPEG (a1_camera.py), as slicer (X, Y). find_gears.py IMG... Rough:
merged or shadowed gears come out as one blob; check by eye with printer_cam_plate.py."""
import sys, numpy as np
from PIL import Image
from scipy import ndimage
sys.argv += []
import os
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'printer_cam_plate.py')).read().split('for (x,y),(X,Y) in zip(img,pl): print')[0])
for f in sys.argv[1:]:
    a=np.asarray(Image.open(f).convert('RGB')).astype(int); r,g,b=a[...,0],a[...,1],a[...,2]
    m=(b>25)&(b>r+20)&(b>g+12)
    m[:540,:]=False; m[:,860:]=False   # plate region only (rough)
    lab,n=ndimage.label(m); out=[]
    for i in range(1,n+1):
        ys,xs=np.nonzero(lab==i)
        if len(xs)<1500: continue
        # top centre: mean x, and y at 30% from top of blob
        y0,y1=ys.min(),ys.max(); xc=xs.mean(); yc=ys.mean()
        P=(lambda v:v[:2]/v[2])(H@[xc,yc,1]); P=(round(0.936*P[0]+10.7,1),round(P[1],1))
        if (abs(xc-130)<25 and abs(yc-726)<25) or (abs(xc-623)<25 and abs(yc-554)<25): continue
        out.append((len(xs),int(xc),int(yc),P,np.round(m_(xc,yc),1) if False else np.round((lambda v:v[:2]/v[2])(H@[xc,yc,1]),1)))
    print(f); [print("  ",o) for o in sorted(out,key=lambda o:o[1])]
