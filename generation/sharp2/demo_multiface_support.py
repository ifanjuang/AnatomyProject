"""Reproducible CPU comparison of same-face and multiface admission.
Synthetic only, no real anatomy or renderer performance claimed.
"""
import argparse,json
from pathlib import Path
import numpy as np
from qualify_canonical_binding import qualify


def demo():
    v=np.array([[0,0,2.],[0,1,2],[1,0,2],[1,1,2]])
    f=np.array([[0,1,2],[2,1,3]])
    uv=v[f][:,:,:2]; A=np.array([[1.3,.25,0],[.1,.85,0],[0,0,1.]])
    t=np.array([.2,-.4,1.]);p=v@A.T+t
    x,y=np.meshgrid(np.linspace(.05,.95,32),np.linspace(.053,.947,32))
    m=np.stack([x.ravel(),y.ravel(),np.full(x.size,2.)],axis=1)
    n=len(m);C=np.broadcast_to(np.diag([.035**2,.035**2,.005**2]),(n,3,3)).copy()
    regions=np.where(m[:,0]+m[:,1]<1,1,2)
    kw=dict(sample_points=m,means=m,covariance=C,normals=np.tile([0.,0.,-1.],(n,1)),point_region=np.ones(n,int),point_allowed=np.ones(n,bool),vertices_camera=v,faces_camera=f,face_region=np.ones(2,int),face_allowed=np.ones(2,bool),K=np.array([[100.,0,50],[0,100,50],[0,0,1.]]),canonical_vertices=p,canonical_faces=f,canonical_corner_uv=uv)
    results={}
    for name,options in [('legacy',{}),('strict_triangle',dict(strict_footprint=True)),('multiface',dict(multiface=True)),('semantic_boundary',dict(multiface=True,point_region=regions,face_region=np.array([1,2])))]:
        d,r=qualify(**(kw|options));ok=d['accepted'];expected=m@A.T+t;expected_c=A@C@A.T
        results[name]=dict(requested=r['requested'],registered=r['registered'],accepted=r['transported'],crossing=r['transported_footprint_crossing'],rejected=r['requested']-r['transported'],
            max_mean_error=float(np.max(np.abs(d['canonical_means'][ok]-expected[ok]))) if ok.any() else None,
            max_covariance_error=float(np.max(np.abs(d['canonical_covariance'][ok]-expected_c[ok]))) if ok.any() else None,
            patch_reasons=r.get('patch_reasons'),rejected_rows_unchanged=bool(np.array_equal(d['canonical_means'][~ok],m[~ok]) and np.array_equal(d['canonical_covariance'][~ok],C[~ok])))
    return dict(schema='sharp2.multiface_demo/1',synthetic=True,points=n,footprint_sigma=3.5,results=results)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path);a=p.parse_args();text=json.dumps(demo(),indent=2,allow_nan=False)
    if a.output:
        with a.output.open('x',encoding='utf-8') as f:f.write(text+'\n')
    print(text)
