"""Experimental support sensitivity, modal refinement, unloading and rigid-plane contact."""
import argparse,json,numpy as np
from pathlib import Path
from anny_closed import *
from paired_press import solve
from gravity_free import unload,settle
from scipy.linalg import solve as linear_solve
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('reference',type=Path);p.add_argument('modified',type=Path);p.add_argument('out',type=Path)
args=p.parse_args();args.out.mkdir(parents=True,exist_ok=False)
a=load_body(args.reference);b=load_body(args.modified)
supports=[]
for fraction in (.25,.5,.75):
 x,t,pin,_=volume(a,b,3,inner_fraction=fraction)
 r,_=diagnose(x,t,pin);r['inner_fraction']=fraction;supports.append(r)
(args.out/'supports.json').write_text(json.dumps(supports,indent=2))
rows=[]
for n in (3,5,7):
 x,t,pin,_=volume(a,b,n,inner_fraction=.5);r,ops=diagnose(x,t,pin);r['radial_cells']=n;rows.append(r)
 print('modal',n,r['frequency_hz'][0],r['quality']['accepted'],flush=True)
(args.out/'convergence.json').open('w').write(json.dumps(rows,indent=2))
x,t,pin,_=volume(a,b,3,inner_fraction=.5);young=8000.
try:
 rest,history=unload(x,t,pin,young,rounds=15,goal_mm=.1)
 if history[-1]>=.1:raise RuntimeError('Unloading did not reach 0.1 mm RMS')
 loaded=settle(rest,t,pin,young,(0,-9.81,0))
 report=dict(history_mm=history,converged=history[-1]<.1,qualified=False)
 np.savez_compressed(args.out/'unloaded.npz',rest=rest,loaded=loaded,target=x,tets=t,pinned=pin)
 print('unload',report,flush=True)
 body=Body(rest,t,pin,np.full(len(t),young),(0,-9.81,0));y=loaded.copy();front=y[:,2].max();contact=[]
 for depth in (0,2,5,10,0):
  limit=front+.001 if depth==0 else front-depth/1000
  y,f,res=solve(body,y,rest[pin],limit);j=np.linalg.det(body.deformation(y))
  contact.append(dict(depth_mm=depth,force_n=f,residual_n=res,min_j=float(j.min()),penetration_mm=float(max(0,y[:,2].max()-limit)*1000)))
  print('contact',contact[-1],flush=True)
 report['contact']=contact
 report['release_rms_mm']=float(np.sqrt(np.mean(np.sum((y-loaded)**2,axis=1)))*1000)
except (RuntimeError,ValueError) as e:report=dict(failure=str(e))
(args.out/'nonlinear.json').open('w').write(json.dumps(report,indent=2))
