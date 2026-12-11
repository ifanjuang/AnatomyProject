"""Axial bar reference: SI units, fixed cross section, lumped mass.
This is a one-dimensional calibration, not a volumetric tissue benchmark.
"""
import argparse
import json
import math
from xpbd_reference import ReferenceSolver, Edge

def run(n, length=.2, area=.01, modulus=10000., density=1000., force=1., dt=1/120, duration=5., iterations=64):
    if type(n) is not int or n<1 or not all(math.isfinite(v) and v>0 for v in (length,area,modulus,density,dt,duration)) or not math.isfinite(force):
        raise ValueError("Invalid benchmark parameters")
    h=length/n
    mass=density*area*h
    p=[(0.,0.,i*h) for i in range(n+1)]
    w=[0.]+[1/mass]*(n-1)+[2/mass]
    edges=[Edge(i,i+1,h,h/(modulus*area)) for i in range(n)]
    s=ReferenceSolver(p,w,edges)
    for _ in range(math.ceil(duration/dt)):
        s.step(dt,forces={n:(0,0,force)},iterations=iterations,damping=8.)
    expected=force*length/(modulus*area)
    measured=s.x[-1][2]-length
    return dict(elements=n,total_mass=density*area*length,expected_displacement=expected,
                measured_displacement=measured,absolute_error=abs(measured-expected),
                relative_error=abs(measured-expected)/abs(expected) if expected else None,
                dt=dt,iterations=iterations,duration=duration)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--elements",nargs="+",type=int,default=[4,8,16])
    p.add_argument("--iterations",type=int,default=64)
    a=p.parse_args()
    print(json.dumps([run(n,iterations=a.iterations) for n in a.elements],indent=2))
