"""Shared synthetic rigid probe trajectory. Independent of Newton and XR.
A fixed-size capsule/sphere moves vertically; no rotation or tracking jitter.
"""
import numpy as np
from xr_hand_proxy import Capsule
from tissue_field import Tissue
from volume_fixture import build

SIZE=.06
DT=1/300
YOUNG=20000.
POISSON=.4
DENSITY=1000.
RADIUS=.012


def press_case(steps=120,cells=4,probe="sphere"):
    if (type(steps) is not int or steps<4 or steps%2 or type(cells) is not int
            or not 2<=cells<=8 or probe not in ("sphere","capsule")):
        raise ValueError("Invalid fixture settings")
    mu=YOUNG/(2*(1+POISSON))
    bulk=YOUNG/(3*(1-2*POISSON))
    tissue=Tissue(YOUNG,YOUNG,bulk,DENSITY,0.,0.)
    x,m,t=build(cells,cells,cells,(SIZE,)*3,tissue)
    x=np.asarray(x); m=np.asarray(m)
    ids=np.asarray([e.indices for e in t],dtype=np.int64)
    free=x[:,1]>1e-8
    half=.008 if probe=="capsule" else 0.
    frames=[]
    for i in range(steps+1):
        u=1-abs(2*i/steps-1)
        p=np.array([SIZE/2,SIZE+RADIUS+.003-.009*u,SIZE/2])
        delta=np.array([0.,0.,half])
        frames.append(Capsule(33 if probe=="sphere" else 8,p-delta,p+delta,RADIUS))
    return dict(rest=x,mass=m,tets=t,indices=ids,free=free,probes=tuple(frames),
                dt=DT,mu=mu,lame=YOUNG*POISSON/((1+POISSON)*(1-2*POISSON)),
                bulk=bulk,half_height=half,probe=probe)
