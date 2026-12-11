"""9E CPU diagnostic: aligned surface samples -> UV1 -> canonical Gaussian transport.
All correspondences and semantic regions are operator supplied. No model fitting,
no replacement of the original asset, and no inferred FLAME/MHR equivalence.
"""
import argparse,json
from pathlib import Path
import numpy as np
from canonical_topology import match
from facial_registration import register
from canonical_transport import transport
from metric_integrity import digest


def qualify(*,sample_points,means,covariance,normals,point_region,point_allowed,
            vertices_camera,faces_camera,face_region,face_allowed,K,
            canonical_vertices,canonical_faces,canonical_corner_uv,thickness='constant',
            absolute_depth_tol=None,footprint_sigma=3.5,strict_footprint=False,compact=False,
            multiface=False,max_patch_faces=64,multiface_curved=False):
    v=np.asarray(vertices_camera); c=np.asarray(canonical_vertices); f=np.asarray(faces_camera)
    if c.shape!=v.shape or c.ndim!=2 or c.shape[1]!=3 or not np.isfinite(c).all():
        raise ValueError('explicit common control-point namespace required')
    topology=match(canonical_faces,canonical_corner_uv,f,vertex_count=len(v))
    if np.any(topology['winding']<0):raise ValueError('inconsistent face winding; explicit repair required')
    if np.asarray(means).shape!=np.asarray(sample_points).shape:raise ValueError('row identity mismatch')
    binding=register(sample_points,point_region,point_allowed,v,f,face_region,face_allowed,K,absolute_depth_tol=absolute_depth_tol)
    # Transfer the aligned posed surface into the known canonical reference.
    moved=transport(v[f],c[f],binding['face'],binding['barycentric'],means,covariance,normals,binding['accepted'],thickness=thickness,footprint_sigma=footprint_sigma,strict_footprint=strict_footprint)
    patch={}
    if multiface_curved and not multiface:raise ValueError('curved chart requires multiface')
    if multiface:
        if strict_footprint:raise ValueError('multiface and strict footprint are mutually exclusive')
        from multiface_support import audit,REASONS
        patch=audit(v,c,f,topology['corner_uv'],face_region,face_allowed,binding['face'],means,covariance,moved['accepted'],sigma=footprint_sigma,thickness=thickness,max_faces=max_patch_faces,curved=multiface_curved)
        reject=moved['accepted']&(patch['patch_reason']!=0)
        moved['accepted'][reject]=False;moved['reason'][reject]=9
        for key,original in [('means',means),('covariance',covariance),('normals',normals)]:moved[key][reject]=np.asarray(original)[reject]
        moved['gradient'][reject]=np.nan
    accepted=moved['accepted']; uv=np.full((len(accepted),2),np.nan)
    uv_anchor=uv.copy(); uv_cov=np.full((len(accepted),2,2),np.nan)
    ids=binding['face'][accepted]; corners=topology['corner_uv'][ids]
    uv_anchor[accepted]=np.einsum('ni,nij->nj',binding['barycentric'][accepted],corners)
    uv[accepted]=np.einsum('ni,nij->nj',moved['center_barycentric'][accepted],corners)
    J=corners.transpose(0,2,1)@moved['barycentric_gradient'][accepted]
    uv_cov[accepted]=J@np.asarray(covariance)[accepted]@J.transpose(0,2,1)
    rr=np.asarray(point_region); allowed=np.asarray(point_allowed)
    regions={str(int(r)):dict(requested=int(np.sum(allowed&(rr==r))),registered=int(np.sum(binding['accepted']&(rr==r))),transported=int(np.sum(accepted&(rr==r)))) for r in np.unique(rr[allowed])}
    report=dict(schema='sharp2.canonical_binding/2',status='diagnostic_only',topology=topology['report'],
        requested=int(allowed.sum()),registered=int(binding['accepted'].sum()),transported=int(accepted.sum()),
        unadmitted=int((~allowed).sum()),regions=regions,thickness_model=thickness,
        absolute_depth_tol_native=absolute_depth_tol,footprint_sigma=footprint_sigma,
        strict_footprint=strict_footprint,
        transported_footprint_inside=int((accepted&moved['footprint_inside']).sum()),
        transported_footprint_crossing=int((accepted&~moved['footprint_inside']).sum()),
        registration_reasons={str(int(k)):int((binding['reason']==k).sum()) for k in np.unique(binding['reason'])},
        transport_reasons={str(int(k)):int((moved['reason']==k).sum()) for k in np.unique(moved['reason'])},
        output_layout='canonical_subset' if compact else 'mixed_source_diagnostic',
        independent_geometry_validated=False,semantic_correspondence_qualified=False,
        geometry_published=False,background_modified=False,
        note=('Only accepted canonical rows, indexed by source_row; still diagnostic, not a complete posed asset.' if compact else
              'Mixed frames: only accepted rows in canonical frame; all others are original source-frame diagnostic rows. Never render together.'))
    arrays=dict(canonical_means=moved['means'],canonical_covariance=moved['covariance'],canonical_normals=moved['normals'],
        source_face=binding['face'],source_barycentric=binding['barycentric'],center_barycentric=moved['center_barycentric'],
        uv1=uv,uv1_ray_anchor=uv_anchor,uv1_covariance=uv_cov,accepted=accepted,
        registration_reason=binding['reason'],transport_reason=moved['reason'],relative_depth_error=binding['relative_depth_error'],
        absolute_depth_error=binding['absolute_depth_error'],gradient=moved['gradient'],
        footprint_margin=moved['footprint_margin'],footprint_inside=moved['footprint_inside'],source_row=np.arange(len(accepted),dtype=np.int64))
    if multiface:
        report.update(schema='sharp2.canonical_binding/3',multiface=True,max_patch_faces=max_patch_faces,
            patch_reasons={REASONS[int(k)]:int((patch['patch_reason']==k).sum()) for k in np.unique(patch['patch_reason'])},
            patch_policy=('bounded_near_planar_chart' if multiface_curved else 'planar_connected_affine_compatibility'),
            patch_curved=multiface_curved,patch_max_normal_angle_deg=5.,patch_plane_sigma_tol=.25,patch_warp_sigma_tol=.05,
            patch_gradient_tol=.05,patch_uv_error_tol=1e-6,patch_plane_tol=1e-8,patch_seam_tol=1e-9)
        arrays.update(patch)
    if compact:
        arrays={k:value[accepted] for k,value in arrays.items()}
    return arrays,report


def run(source,output,thickness='constant',**kwargs):
    source=Path(source).resolve(strict=True); out=Path(output).resolve()
    if out.exists() or out.suffix.lower()!='.npz':raise ValueError('new NPZ required')
    h=digest(source)
    with np.load(source,allow_pickle=False) as d:
        names=('sample_points','means','covariance','normals','point_region','point_allowed','vertices_camera','faces_camera','face_region','face_allowed','K','canonical_vertices','canonical_faces','canonical_corner_uv')
        data,report=qualify(**{k:d[k] for k in names},thickness=thickness,**kwargs)
    if digest(source)!=h:raise ValueError('input changed')
    report['source_sha256']=h
    with out.open('xb') as f:
        try:np.savez_compressed(f,**data,report_json=np.array(json.dumps(report,allow_nan=False)))
        except BaseException:
            f.close();out.unlink();raise
    return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source');p.add_argument('--output',required=True);p.add_argument('--thickness',choices=['constant','area_sqrt'],default='constant');p.add_argument('--absolute-depth-tol',type=float);p.add_argument('--footprint-sigma',type=float,default=3.5);p.add_argument('--strict-footprint',action='store_true');p.add_argument('--compact',action='store_true');p.add_argument('--multiface',action='store_true');p.add_argument('--max-patch-faces',type=int,default=64);p.add_argument('--multiface-curved',action='store_true');a=p.parse_args();print(json.dumps(run(a.source,a.output,a.thickness,absolute_depth_tol=a.absolute_depth_tol,footprint_sigma=a.footprint_sigma,strict_footprint=a.strict_footprint,compact=a.compact,multiface=a.multiface,max_patch_faces=a.max_patch_faces,multiface_curved=a.multiface_curved),indent=2))
