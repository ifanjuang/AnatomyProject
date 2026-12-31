"""Small-strain displacement-controlled pilot on the modified Anny chest.

Fixed inner surface, central outer nodes displaced backwards. No indenter
contact, gravity, physiological calibration or global intersection claim.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from anny_regions import load_body, connected_patch
from regional_shell import shell, ShellRejected
from mesh_qualification import qualify_rest
from layered_press import elastic


def run(reference, modified, out):
    a,b = load_body(reference),load_body(modified)
    ids = connected_patch(a,16247,.05)
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for scope in ('patch','body'):
        for h in ([1,5,8],[1,3,4],[.5,1,1.5]):
            row=dict(normal_scope=scope,thickness_mm=h)
            try:
                d=shell(b,ids,h,normal_scope=scope)
                row['quality']=qualify_rest(d['rest'],d['tets'])
            except ShellRejected as e:
                row['quality']=e.report
            rows.append(row)
    d=shell(b,ids,[.5,1,1.5])
    x,t=d['rest'],d['tets'];m=len(d['source_vertices'])
    center=x[:m].mean(axis=0)
    pushed=np.linalg.norm(x[:m,:2]-center[:2],axis=1)<.015
    if not pushed.any():raise ValueError('Empty loaded patch')
    pin=np.zeros(len(x),bool);pin[3*m:]=True;pin[:m]=pushed
    trials=[]
    for depth in (.025,.05,.1):
        target=x[pin].copy();target[np.flatnonzero(pin)<m,2]-=depth/1000
        c=dict(rest=x,tets=t,poisson=.4,young=np.array([60000.,8000.,30000.])[d['layer']],
               pinned=pin,pin_targets=target[None])
        y,_=elastic(c)
        dm=(x[t[:,1:]]-x[t[:,:1]]).transpose(0,2,1)
        ds=(y[t[:,1:]]-y[t[:,:1]]).transpose(0,2,1)
        f=ds@np.linalg.inv(dm);j=np.linalg.det(f)
        trials.append(dict(depth_mm=depth,min_j=float(j.min()),max_j=float(j.max()),
                           max_displacement_mm=float(np.linalg.norm(y-x,axis=1).max()*1000),
                           support_error_m=float(np.abs(y[3*m:]-x[3*m:]).max()),
                           inverted_tets=int((j<=0).sum())))
        np.savez_compressed(out/f'indent-{depth}.npz',rest=x,current=y,tets=t,
                            source_vertices=d['source_vertices'],surface=d['surface'],qualified=False)
    report=dict(construction=rows,indentation=trials,loaded_nodes=int(pushed.sum()),
                qualified=False,model='linear_P1_poisson_0.4',thickness_mm=[.5,1,1.5])
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('reference',type=Path);p.add_argument('modified',type=Path);p.add_argument('out',type=Path)
    args=p.parse_args();print(json.dumps(run(args.reference,args.modified,args.out)['indentation'],indent=2))
