"""Per-region comparison of explicitly aligned geometry hypotheses, not truth.
All depth maps must have the same K, pixel grid, frame and scale declared upstream.
Normals must already be in the same camera frame and orientation convention.
"""
import numpy as np


def compare(reference_depth,candidate_depth,region,allowed,*,reference_normals=None,candidate_normals=None):
    z,q=np.asarray(reference_depth,dtype=float),np.asarray(candidate_depth,dtype=float)
    r,m=np.asarray(region),np.asarray(allowed)
    if z.ndim!=2 or q.shape!=z.shape or r.shape!=z.shape or m.shape!=z.shape or r.dtype.kind not in 'iu' or m.dtype!=bool:
        raise ValueError('incompatible comparison raster')
    a=np.isfinite(z)&(z>0);b=np.isfinite(q)&(q>0)
    if (reference_normals is None)!=(candidate_normals is None):raise ValueError('paired common-frame normals required')
    if reference_normals is not None:
        n,p=np.asarray(reference_normals,dtype=float),np.asarray(candidate_normals,dtype=float)
        if n.shape!=z.shape+(3,) or p.shape!=n.shape:raise ValueError('incompatible normals')
        nn=np.linalg.norm(n,axis=-1);pn=np.linalg.norm(p,axis=-1)
        normal_ok=np.isfinite(nn)&np.isfinite(pn)&(np.abs(nn-1)<.025)&(np.abs(pn-1)<.025)
    out={}
    for id in np.unique(r[m]):
        s=m&(r==id);both=s&a&b;union=s&(a|b);count=int(both.sum())
        row=dict(region_pixels=int(s.sum()),reference_valid=int((s&a).sum()),candidate_valid=int((s&b).sum()),overlap=count,
                 supported_iou=float(count/union.sum()) if union.any() else None)
        if count:
            dz=q[both]-z[both];rel=dz/z[both]
            row.update(median_abs_depth_native=float(np.median(abs(dz))),p95_abs_depth_native=float(np.quantile(abs(dz),.95)),
                       reference_overlap_fraction=float(count/(s&a).sum()),candidate_overlap_fraction=float(count/(s&b).sum()),
                       median_signed_relative_depth=float(np.median(rel)),median_abs_relative_depth=float(np.median(abs(rel))),p95_abs_relative_depth=float(np.quantile(abs(rel),.95)))
        if reference_normals is not None:
            good=both&normal_ok;row['normal_samples']=int(good.sum())
            if good.any():
                dot=np.sum(n[good]*p[good],axis=-1)/(nn[good]*pn[good]);ang=np.degrees(np.arccos(np.clip(dot,-1,1)))
                row.update(median_normal_angle_deg=float(np.median(ang)),p95_normal_angle_deg=float(np.quantile(ang,.95)))
        out[str(int(id))]=row
    return dict(schema='sharp2.facial_comparison/1',regions=out,status='diagnostic_only',ground_truth=False,geometry_published=False)
