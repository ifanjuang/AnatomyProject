"""Contact-free common loading protocols; all displacements in meters."""
import argparse
from pathlib import Path
import numpy as np
from nedo_case import compression_case, validate_case


def make_case(protocol, steps=120, cells=3, amplitude=.2):
    if protocol not in ("compression","shear","flexion","release"):
        raise ValueError("Unknown protocol")
    if type(steps) is not int or steps < 2:
        raise ValueError("At least two steps required")
    c=compression_case(steps=steps,cells=cells,strain=amplitude)
    if protocol=="compression":
        return c
    pins=c["rest"][c["pinned"]]
    height=float(c["rest"][:,1].max())
    top=np.isclose(pins[:,1],height)
    targets=np.repeat(pins[None],steps+1,axis=0)
    progress=np.linspace(0,1,steps+1)
    if protocol=="release":
        # Equal-time ramp up/down, with exact peak for odd step counts.
        half=steps//2
        progress=np.r_[np.linspace(0,1,half+1),
                       np.linspace(1,0,steps-half+1)[1:]]
        targets[:,top,1]-=height*amplitude*progress[:,None]
    elif protocol=="shear":
        targets[:,top,0]+=height*amplitude*progress[:,None]
    else:
        # Bend around the lower plate's z axis; top plate remains rigid.
        pivot=np.array([height/2,0,height/2])
        offset=pins[top]-pivot
        for i,u in enumerate(progress):
            theta=amplitude*u
            cs,sn=np.cos(theta),np.sin(theta)
            rot=np.array([[cs,-sn,0],[sn,cs,0],[0,0,1.]])
            targets[i,top]=offset@rot.T+pivot
    return validate_case(dict(c,pin_targets=targets))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("protocol",choices=("compression","shear","flexion","release"))
    p.add_argument("output",type=Path)
    p.add_argument("--steps",type=int,default=120)
    p.add_argument("--cells",type=int,default=3)
    p.add_argument("--amplitude",type=float,default=.2)
    a=p.parse_args()
    with a.output.open("xb") as f:
        np.savez(f,**make_case(a.protocol,a.steps,a.cells,a.amplitude))
