"""Validate explicitly exported native facial meshes and camera replay.
Projection replay checks conventions, not physical scale or anatomical accuracy.
"""
import argparse,json
from pathlib import Path
import numpy as np
from camera_contract import intrinsics
from metric_integrity import digest
from hd_context import load as load_context


def replay(vertices,faces,K,world_to_camera,native_pixels,native_visible,*,max_px=.05):
    v=np.asarray(vertices,dtype=float); f=np.asarray(faces); k=intrinsics(K)
    T=np.asarray(world_to_camera,dtype=float); uv=np.asarray(native_pixels,dtype=float); visible=np.asarray(native_visible)
    if (v.ndim!=2 or v.shape[1]!=3 or not 3<=len(v)<=2_000_000 or not np.isfinite(v).all() or
        f.ndim!=2 or f.shape[1]!=3 or f.dtype.kind not in 'iu' or not len(f) or f.min()<0 or f.max()>=len(v) or
        T.shape!=(4,4) or not np.isfinite(T).all() or not np.allclose(T[3],[0,0,0,1],atol=1e-8) or
        not np.allclose(T[:3,:3].T@T[:3,:3],np.eye(3),atol=1e-5) or not np.isclose(np.linalg.det(T[:3,:3]),1,atol=1e-5) or
        uv.shape!=(len(v),2) or visible.shape!=(len(v),) or visible.dtype!=bool or not visible.any() or
        not np.isfinite(uv[visible]).all() or not 0<max_px<=.5):raise ValueError('invalid native replay')
    vc=v@T[:3,:3].T+T[:3,3]; z=vc[:,2]
    if (z<=1e-5).any():raise ValueError('mesh crosses near plane')
    proj=(vc@k.T)[:,:2]/z[:,None]; err=np.linalg.norm(proj[visible]-uv[visible],axis=1)
    if err.max()>max_px:raise ValueError('native camera replay mismatch')
    return vc,dict(projection_max_px=float(err.max()),projection_p95_px=float(np.quantile(err,.95)),
        checked_vertices=int(visible.sum()),metric_validated=False,identity_qualified=False,geometry_published=False)


def run(context,mesh,output):
    root=Path(context).resolve(); src=Path(mesh).resolve(); out=Path(output).resolve()
    r,img,K=load_context(root); job=Path(r['job']).resolve()
    if out.exists() or out.is_relative_to(root) or out.is_relative_to(job):raise ValueError('new independent output required')
    hashes={str(p):digest(p) for p in (src,img,root/'context.json')}
    if hashes[str(img)]!=r['rgb_sha256']:raise ValueError('context changed')
    with np.load(src,allow_pickle=False) as d:
        if str(d['source_rgb_sha256'].item())!=r['rgb_sha256'] or tuple(d['image_hw'])!=tuple(r['target_hw']):raise ValueError('source identity mismatch')
        vc,report=replay(d['vertices'],d['faces'],d['K'],d['world_to_camera'],d['native_pixels'],d['native_visible'])
        native_k=intrinsics(d['K']);faces=d['faces'].copy()
        extras={}
        if 'canonical_identity_vertices' in d:
            neutral=d['canonical_identity_vertices']
            if neutral.shape!=vc.shape or not np.isfinite(neutral).all():raise ValueError('invalid canonical identity mesh')
            extras['canonical_identity_vertices']=neutral.copy()
        report.update(schema='sharp2.facial_replay/1',status='diagnostic_only',input_sha256=hashes,
            native_K=native_k.tolist(),sharp2_K=intrinsics(K).tolist(),camera_replaced=False,
            native_camera_equal=bool(np.allclose(native_k,K,rtol=1e-5,atol=.01)),
            association='declared_native_export_not_attested',registration_qualified=False)
    if any(digest(p)!=s for p,s in hashes.items()):raise ValueError('inputs changed')
    with out.open('xb') as fd:
        try:np.savez_compressed(fd,vertices=vc,faces=faces,K=native_k,**extras,report_json=np.array(json.dumps(report,allow_nan=False)))
        except BaseException:
            fd.close();out.unlink();raise
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('context');p.add_argument('mesh');p.add_argument('--output',required=True);a=p.parse_args();print(json.dumps(run(a.context,a.mesh,a.output),indent=2))
