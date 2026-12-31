"""Experimental closed radial Anny patch and linear modal diagnostics.

The contracted inner patch is an inferred support, not a segmented thorax.
Linear unloading is only a numerical consistency check, not finite-strain recovery.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.linalg import eigh
from scipy.integrate import solve_ivp
from anny_regions import load_body, connected_patch
from regional_shell import shell
from gravity_free import Body
from blind_recovery import DENSITY
from mesh_qualification import qualify_rest


def volume(reference, modified, levels=3, refine=0, inner_fraction=.25):
    if not isinstance(levels,int) or levels<1 or not 0<inner_fraction<1:
        raise ValueError("Invalid radial construction")
    ids=connected_patch(reference,16247,.05)
    seed=shell(modified,ids,[.5,1,1.5])
    v=modified['vertices'][seed['source_vertices']].copy()
    faces=seed['surface'].copy()
    original_count=len(v)
    for _ in range(refine):
        vertices=list(v);cache={};new=[]
        def middle(a,b):
            key=tuple(sorted((int(a),int(b))))
            if key not in cache:
                cache[key]=len(vertices);vertices.append((v[a]+v[b])/2)
            return cache[key]
        for a,b,c in faces:
            ab,bc,ca=middle(a,b),middle(b,c),middle(c,a)
            new.extend([[a,ab,ca],[ab,b,bc],[ca,bc,c],[ab,bc,ca]])
        v=np.asarray(vertices);faces=np.asarray(new)
    center=v[:original_count].mean(0);center[2]=v[:original_count,2].min()-.03
    x=np.vstack([center+(v-center)*f for f in np.linspace(1,inner_fraction,levels+1)])
    m=len(v);a,b,c=np.sort(faces,axis=1).T;A,B,C=a+m,b+m,c+m
    prism=np.array([[a,b,c,C],[a,b,C,B],[a,A,B,C]]).transpose(2,0,1)
    even=((faces[:,1]-faces[:,0])*(faces[:,2]-faces[:,1])*(faces[:,2]-faces[:,0]))>0
    prism[even]=prism[even][:,:,[1,0,2,3]]
    t=np.vstack([prism.reshape(-1,4)+i*m for i in range(levels)])
    pin=np.zeros(len(x),bool);pin[-m:]=True
    return x,t,pin,seed


def operators(x,t,pin,young=8000.):
    body=Body(x,t,pin,young,(0,-9.81,0))
    _,k=body.derivatives(x)
    mass=np.zeros(len(x))
    for corner in range(4):np.add.at(mass,t[:,corner],DENSITY*body.volume/4)
    free=body.free
    return body,k[np.ix_(free,free)],np.repeat(mass,3)[free]


def diagnose(x,t,pin):
    q=qualify_rest(x,t)
    body,k,m=operators(x,t,pin)
    values,modes=eigh(k,np.diag(m),subset_by_index=[0,7])
    if values.min()<=0:raise ValueError('Nonpositive mode')
    hz=np.sqrt(values)/(2*np.pi)
    from scipy.linalg import solve
    load=body.load.ravel()[body.free]
    sag=solve(k,load,assume_a='pos')
    # Linear recovery and reload under identical K and supports.
    recovered=-sag
    error=float(np.max(np.abs(recovered+solve(k,load,assume_a='pos'))))
    return dict(quality=q,frequency_hz=hz.tolist(),mass_kg=float(body.volume.sum()*DENSITY),
                max_linear_sag_mm=float(np.linalg.norm(sag.reshape(-1,3),axis=1).max()*1000),
                linear_reload_error_m=error), (body,k,m,values,modes)


def motion(ops):
    body,k,m,values,modes=ops
    # Relative coordinates: M u'' + C u' + K u = -M a_support.
    # Modal viscous damping is applied to deformation velocity only.
    influence=np.tile([0.,1.,0.],len(m)//3)
    participation=modes.T@(m*influence)
    w=np.sqrt(values);zeta=.2;times=np.linspace(0,2,401)
    results=[]
    for name in ('translation','pulse','release','zero_damping','free_fall'):
        initial=np.zeros(16)
        if name in ('release','zero_damping'):initial[0]=.005/max(np.abs(modes[:,0]))
        if name=='free_fall':
            if body is None:
                initial[0]=.005/max(np.abs(modes[:,0]))
            else:
                initial[:8]=(modes.T@body.load.ravel()[body.free])/values
        damping=0 if name=='zero_damping' else zeta
        def rhs(time,state):
            acceleration=2*np.sin(2*np.pi*3*time) if name=='pulse' and time<.5 else 0.
            q,v=state[:8],state[8:]
            return np.r_[v,-values*q-2*damping*w*v-participation*acceleration]
        sol=solve_ivp(rhs,(0,2),initial,t_eval=times,rtol=1e-8,atol=1e-11)
        if not sol.success:raise RuntimeError(sol.message)
        u=sol.y[:8].T@modes.T
        energy=.5*np.sum(sol.y[8:]**2+values[:,None]*sol.y[:8]**2,axis=0)
        results.append(dict(case=name,max_relative_mm=float(np.abs(u).max()*1000),
                            initial_energy_j=float(energy[0]),final_energy_j=float(energy[-1]),
                            max_energy_increase_j=float(np.diff(energy).max()),
                            single_mode_rms_difference_mm=float(np.sqrt(np.mean((u-sol.y[0,:,None]*modes[:,0])**2))*1000),
                            zeta=damping,final_relative_mm=float(np.abs(u[-1]).max()*1000)))
    return results


def run(reference,modified,out):
    a,b=load_body(reference),load_body(modified);out.mkdir(parents=True,exist_ok=False)
    rows=[];ops=None
    # Same triangulated skin across radial refinements; spatial surface refinement separate.
    for levels in (3,5,7):
        x,t,pin,seed=volume(a,b,levels,inner_fraction=.5)
        quality=qualify_rest(x,t)
        if not quality['accepted']:
            rows.append(dict(radial_cells=levels,quality=quality,status='rejected_geometry'))
            continue
        row,current=diagnose(x,t,pin);row['radial_cells']=levels;rows.append(row)
        if levels==3:
            ops=current
            np.savez_compressed(out/'volume.npz',rest=x,tets=t,pinned=pin,
                                source_vertices=seed['source_vertices'],surface=seed['surface'],
                                corner_uv=seed['corner_uv'],qualified=False)
    report=dict(qualified=False,provenance='inferred',young_pa=8000.,
                construction='radial contraction to inferred support',inner_fraction=.5,
                source_sha256=hashlib.sha256(modified.read_bytes()).hexdigest(),meshes=rows,
                motion=motion(ops),limitations=['regional patch, not full breast',
                'no global intersection proof','linear mechanics','no measured calibration',
                'no contact or native Unreal run'])
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('reference',type=Path);p.add_argument('modified',type=Path);p.add_argument('out',type=Path)
    args=p.parse_args();run(args.reference,args.modified,args.out)
