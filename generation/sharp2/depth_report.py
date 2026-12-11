"""Read-only camera-Z comparison for a completed Sharp2 job; no neural inference."""
import argparse
import json
from pathlib import Path
import numpy as np


def grade_options(profile, source_kind):
    if profile == 'auto':
        profile = 'bounded' if source_kind == 'image' else 'legacy'
    if profile == 'bounded':
        return dict(profile=profile, grade_curve='histogram', grade_min_slope=0.)
    if profile == 'legacy':
        return dict(profile=profile, grade_curve='polynomial', grade_min_slope=1.)
    raise ValueError('Unknown depth grade profile')


def stats(values):
    x=np.asarray(values); x=x[np.isfinite(x)&(x>0)]
    if not len(x): return None
    q=np.percentile(x,[0,1,5,50,95,99,100])
    return {**dict(zip(('min','p01','p05','median','p95','p99','max'),map(float,q))), 'count':int(len(x))}


def collapse_check(depth, z, *, reference_fraction=.1, maximum_fraction=.25):
    """Detect gross near-field collapse, not general metric accuracy.

    Compare against un-clipped calibrated reference. Thresholds are deliberately
    conservative heuristics; a failed check must not silently delete Gaussians.
    """
    ref=stats(depth)
    z=np.asarray(z).reshape(-1)
    if ref is None or not z.size:
        raise ValueError('Missing valid depth or Gaussian centers')
    good=np.isfinite(z)&(z>0)
    if not good.any():
        raise ValueError('No positive finite Gaussian camera Z')
    threshold=reference_fraction*ref['p01']
    fraction=float(np.mean(z[good]<threshold))
    return dict(reference_p01_m=ref['p01'],threshold_m=threshold,
                fraction_below_threshold=fraction,maximum_fraction=maximum_fraction,
                positive_finite_count=int(good.sum()),total_count=int(z.size),
                status='failed' if fraction>maximum_fraction or not good.all() else 'passed')


def compare(depth,focal,xyz,opacity_logit,grid=128):
    d=np.asarray(depth,dtype=np.float64)
    xyz=np.asarray(xyz,dtype=np.float64); o=np.asarray(opacity_logit).reshape(-1)
    if d.ndim!=2 or xyz.ndim!=2 or xyz.shape[1]!=3 or len(o)!=len(xyz) or not np.isfinite(focal) or focal<=0 or grid<1:
        raise ValueError('Invalid depth / camera / Gaussian arrays')
    h,w=d.shape
    good=np.isfinite(xyz).all(axis=1)&(xyz[:,2]>0)&np.isfinite(o)&(o>=0) # alpha >= .5
    x,y,z=xyz[good].T
    u=x/z*focal+(w-1)/2; v=y/z*focal+(h-1)/2
    inside=np.isfinite(u)&np.isfinite(v)&(u>=-.5)&(u<w-.5)&(v>=-.5)&(v<h-.5)
    u,v,z=u[inside],v[inside],z[inside]
    # One frontmost Gaussian center per coarse image cell. This is a proxy, not a rendered depth map.
    gw,gh=min(grid,w),min(grid,h)
    pu=np.clip(np.rint(u).astype(int),0,w-1); pv=np.clip(np.rint(v).astype(int),0,h-1)
    cell=(pv*gh//h)*gw+pu*gw//w
    order=np.lexsort((z,cell)); cell=cell[order]
    idx=order[np.r_[True,cell[1:]!=cell[:-1]]] if len(order) else order
    target=d[pv[idx],pu[idx]]
    zz=z[idx]; valid=np.isfinite(target)&(target>0)
    target,zz=target[valid],zz[valid]
    ref=stats(d); all_z=stats(xyz[:,2]); ratio=zz/target
    result=dict(reference_depth_m=ref,gaussian_center_z_m=all_z,front_proxy_z_m=stats(zz),
                matched_reference_z_m=stats(target),front_to_reference_ratio=stats(ratio),
                sampled_cells=int(len(idx)),matched_cells=int(len(zz)),total_grid_cells=gw*gh,
                positive_finite_opaque_centers=int(good.sum()),in_image_centers=int(inside.sum()),
                warning='Frontmost center proxy, not rendered depth. Occlusion, sparse coverage and clipping can bias ratios.')
    if ref and all_z:
        zall=xyz[:,2]; zall=zall[np.isfinite(zall)&(zall>0)]
        result['gaussian_fraction_below_0_1x_reference_p01']=float(np.mean(zall<.1*ref['p01']))
    if len(ratio):
        cuts=np.percentile(target,[0,33.333,66.667,100]); bands=[]
        for i in range(3):
            mask=(target>=cuts[i])&((target<cuts[i+1]) if i<2 else (target<=cuts[i+1]))
            bands.append(dict(reference_range_m=list(map(float,cuts[i:i+2])),ratio=stats(ratio[mask])))
        result['ratio_by_reference_depth_band']=bands
    return result


def report(job):
    from ply_audit import read_vertices,columns
    job=Path(job); meta=json.loads((job/'animation.json').read_text(encoding='utf-8-sig'))
    cache=job/'cache'; scale=float(meta.get('metric_scale',1))
    if not np.isfinite(scale) or scale<=0:raise ValueError('Invalid calibration scale')
    results=[]
    for frame in meta['frames']:
        name=frame['name']; ply=job/'PLY'/(name+'.ply'); npz=cache/(name+'.npz')
        if not ply.is_file() or not npz.is_file():continue
        with np.load(npz) as data:
            depth=data['depth']*scale; focal=float(data['focallength_px'])
        v,_=read_vertices(ply)
        results.append(dict(frame=name,focal_px=focal,depth_size=list(depth.shape[::-1]),**compare(depth,focal,columns(v,('x','y','z')),v['opacity'])))
    if not results:raise ValueError('No matching PLY and cached depth. Use a completed enhanced or direct job.')
    return dict(job=str(job),metric_scale=scale,depth_grade=meta.get('depth_grade'),near=meta.get('near'),far=meta.get('far'),frames=results)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('job',type=Path);a=p.parse_args()
    print(json.dumps(report(a.job),indent=2,allow_nan=False))

if __name__=='__main__':main()
