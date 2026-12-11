"""Conservative source-order GS association in the locked Sapiens camera frame.
A supplied, independently calibrated proper similarity is required. No fit or
nearest-neighbor fallback; rejected samples retain their original positions.
"""
from dataclasses import dataclass
import numpy as np

STATUS = ("invalid","projection","no_observation","low_evidence","observed_distance","shell","semantic","no_face","ray_miss","anatomy","body_offset","normal","body")
STATUS_ID = {name: i for i, name in enumerate(STATUS)}
_STATUS_NAMES = np.asarray(STATUS, dtype='<U24')

@dataclass(frozen=True)
class Result:
    centers_m: np.ndarray
    face_ids: np.ndarray
    barycentric: np.ndarray
    confidence: np.ndarray
    status_code: np.ndarray

    @property
    def status(self):
        """Compatibility/debug view; allocates strings only if requested."""
        return _STATUS_NAMES[self.status_code]

    def counts(self):
        counts = np.bincount(self.status_code, minlength=len(STATUS))
        return {name: int(n) for name, n in zip(STATUS, counts) if n}


def camera(K):
    K = np.asarray(K, float)
    if (K.shape != (3,3) or not np.isfinite(K).all() or K[0,0] <= 0 or K[1,1] <= 0
            or not np.allclose(K, [[K[0,0],0,K[0,2]],[0,K[1,1],K[1,2]],[0,0,1]], rtol=0, atol=1e-10)):
        raise ValueError('Expected positive focal, zero-skew OpenCV intrinsics')
    return K


def project(p, K):
    with np.errstate(divide='ignore', invalid='ignore', over='ignore'):
        return p[:,:2]/p[:,2,None]*np.diag(K)[:2]+K[:2,2]


def associate(centers, source_K, target_K, source_hw, scale, rotation, translation,
              body, faces, regions, face_map, surface, body_labels, shell_labels,
              compatible, *, max_offset_m, max_observed_error_m,
              max_reprojection_px=2., min_confidence=.7, min_normal_cos=.5,
              chunk_size=65536):
    """Surface is a sparse raster archive in *locked metric* camera space.
    compatible[label, region] is supplied by the anatomical producer.
    face_map must be rasterized with target_K, source_hw, and locked body.
    Only status 'body' is admitted to the surface bridge. Shell is diagnostic.
    """
    p,x=np.asarray(centers,float),np.asarray(body,float)
    f,r,fmap=np.asarray(faces),np.asarray(regions),np.asarray(face_map)
    R,t=np.asarray(rotation,float),np.asarray(translation,float)
    K0,K1=camera(source_K),camera(target_K)
    if (p.ndim!=2 or p.shape[1]!=3 or x.ndim!=2 or x.shape[1]!=3 or not np.isfinite(x).all()
        or f.ndim!=2 or f.shape[1]!=3 or f.dtype.kind not in 'iu' or np.any(f<0) or np.any(f>=len(x))
        or r.shape!=(len(x),) or r.dtype.kind not in 'iu' or fmap.ndim!=2 or fmap.dtype.kind!='i'
        or np.any(fmap < -1) or np.any(fmap>=len(f))):
        raise ValueError('Invalid geometry or raster')
    if (R.shape!=(3,3) or t.shape!=(3,) or not np.isfinite(R).all() or not np.isfinite(t).all()
        or not np.isfinite(scale) or scale<=0 or not np.allclose(R.T@R,np.eye(3),atol=1e-8,rtol=0)
        or not np.isclose(np.linalg.det(R),1.,atol=1e-8,rtol=0)):
        raise ValueError('Explicit proper similarity required')
    H,W=source_hw; h,w=fmap.shape
    if (min(H,W,h,w)<2 or not all(isinstance(v,(int,np.integer)) for v in (H,W,h,w))
        or not all(np.isfinite(v) and v>0 for v in (max_offset_m,max_observed_error_m,max_reprojection_px))
        or not 0<=min_confidence<=1 or not 0<=min_normal_cos<=1 or type(chunk_size) is not int or chunk_size<1):
        raise ValueError('Invalid calibration or policy limits')
    compat=np.asarray(compatible)
    if compat.ndim!=2 or compat.dtype!=np.bool_ or np.any(r<0) or np.any(r>=compat.shape[1]):
        raise ValueError('Invalid compatibility map')
    xy=np.asarray(surface['source_grid_xy']); pos=np.asarray(surface['vertices'],float)
    normals=np.asarray(surface['normal_phys'],float); labels=np.asarray(surface['semantic_label'])
    conf=np.asarray(surface['geometry_confidence'],float); alpha=np.asarray(surface['alpha'],float)
    n=len(pos)
    if (pos.shape!=(n,3) or normals.shape!=pos.shape or xy.shape!=(n,2) or xy.dtype.kind not in 'iu'
        or labels.shape!=(n,) or labels.dtype.kind not in 'iu' or np.any(labels<0) or np.any(labels>=compat.shape[0])
        or conf.shape!=(n,) or alpha.shape!=(n,) or not np.isfinite(pos).all() or not np.isfinite(normals).all()
        or not np.isfinite(conf).all() or not np.isfinite(alpha).all() or np.any((conf<0)|(conf>1)) or np.any((alpha<0)|(alpha>1))
        or np.any(xy<0) or np.any(xy[:,0]>=w) or np.any(xy[:,1]>=h)):
        raise ValueError('Invalid observed raster evidence')
    index=np.full((h,w),-1,dtype=np.int64)
    if len(np.unique(xy[:,1].astype(np.int64)*w+xy[:,0]))!=n:
        raise ValueError('Duplicate observed pixel')
    index[xy[:,1],xy[:,0]]=np.arange(n)
    q=scale*(p@R.T)+t
    ids=np.full(len(p),-1,dtype=np.int64); bary=np.zeros((len(p),3)); confidence=np.zeros(len(p))
    status=np.full(len(p),STATUS_ID['invalid'],dtype=np.uint8)
    factor=np.array([(w-1)/(W-1),(h-1)/(H-1)])
    for start in range(0,len(p),chunk_size):
        j=np.arange(start,min(start+chunk_size,len(p)))
        a,b=project(p[j],K0),project(q[j],K1)
        good=np.isfinite(a).all(axis=1)&np.isfinite(b).all(axis=1)&(p[j,2]>0)&(q[j,2]>0)
        status[j[good]]=STATUS_ID['projection']
        good &= (np.linalg.norm(a-b,axis=1)<=max_reprojection_px)&(b>=0).all(axis=1)&(b<=np.array([W-1,H-1])).all(axis=1)&(a>=0).all(axis=1)&(a<=np.array([W-1,H-1])).all(axis=1)
        j,b=j[good],b[good]
        if not len(j): continue
        grid=np.clip(b*factor,0,np.array([w-1,h-1])); pix=np.rint(grid).astype(np.int64); u,v=pix.T
        obs=index[v,u]; fi=fmap[v,u]; status[j]=STATUS_ID['no_observation']
        good=obs>=0; j,b,grid,obs,fi=j[good],b[good],grid[good],obs[good],fi[good]
        if not len(j): continue
        # All enclosing pixels must agree semantically; no interpolation across a cut.
        lo=np.floor(grid).astype(int); hi=np.ceil(grid).astype(int)
        evidence=np.minimum(conf[obs],alpha[obs]); lab=labels[obs]
        stable=np.ones(len(j),bool)
        for U,V in ((lo[:,0],lo[:,1]),(lo[:,0],hi[:,1]),(hi[:,0],lo[:,1]),(hi[:,0],hi[:,1])):
            ii=index[V,U]; safe=np.maximum(ii,0)
            stable &= (ii>=0)&(labels[safe]==lab)
            evidence=np.minimum(evidence,np.minimum(conf[safe],alpha[safe]))
        status[j]=STATUS_ID['low_evidence']; good=stable&(evidence>=min_confidence)
        j,b,obs,fi,evidence,lab=[a[good] for a in (j,b,obs,fi,evidence,lab)]
        status[j]=STATUS_ID['observed_distance']; good=np.linalg.norm(q[j]-pos[obs],axis=1)<=max_observed_error_m
        j,b,obs,fi,evidence,lab=[a[good] for a in (j,b,obs,fi,evidence,lab)]
        shell=np.isin(lab,list(shell_labels)); status[j[shell]]=STATUS_ID['shell']; status[j[~shell]]=STATUS_ID['semantic']
        good=np.isin(lab,list(body_labels))&~shell
        j,b,obs,fi,evidence,lab=[a[good] for a in (j,b,obs,fi,evidence,lab)]
        status[j]=STATUS_ID['no_face']; good=fi>=0
        j,b,obs,fi,evidence,lab=[a[good] for a in (j,b,obs,fi,evidence,lab)]
        if not len(j): continue
        tri=x[f[fi]]; o=tri[:,0]; e1=tri[:,1]-o; e2=tri[:,2]-o
        normal=np.cross(e1,e2); ray=np.column_stack(((b-K1[:2,2])/np.diag(K1)[:2],np.ones(len(j))))
        dot=lambda a,b: np.einsum('ij,ij->i',a,b)
        with np.errstate(divide='ignore',invalid='ignore',over='ignore'):
            depth=dot(normal,o)/dot(normal,ray); anchor=ray*depth[:,None]; d=anchor-o
            aa,ab,bb=dot(e1,e1),dot(e1,e2),dot(e2,e2); den=aa*bb-ab*ab
            c1=(bb*dot(d,e1)-ab*dot(d,e2))/den; c2=(aa*dot(d,e2)-ab*dot(d,e1))/den
            weights=np.column_stack((1-c1-c2,c1,c2))
            cosine=np.abs(dot(normal,normals[obs]))/(np.linalg.norm(normal,axis=1)*np.linalg.norm(normals[obs],axis=1))
        status[j]=STATUS_ID['ray_miss']; good=(depth>0)&np.isfinite(weights).all(axis=1)&(weights.min(axis=1)>=-1e-7)
        j,obs,fi,evidence,lab,anchor,weights,cosine=[a[good] for a in (j,obs,fi,evidence,lab,anchor,weights,cosine)]
        weights=np.maximum(weights,0); weights/=weights.sum(axis=1,keepdims=True)
        status[j]=STATUS_ID['anatomy']; good=(weights*compat[lab[:,None],r[f[fi]]]).sum(axis=1)>=.95
        j,obs,fi,evidence,anchor,weights,cosine=[a[good] for a in (j,obs,fi,evidence,anchor,weights,cosine)]
        status[j]=STATUS_ID['body_offset']; good=np.linalg.norm(q[j]-anchor,axis=1)<=max_offset_m
        j,fi,evidence,weights,cosine=[a[good] for a in (j,fi,evidence,weights,cosine)]
        status[j]=STATUS_ID['normal']; good=np.isfinite(cosine)&(cosine>=min_normal_cos)
        j,fi,evidence,weights=[a[good] for a in (j,fi,evidence,weights)]
        ids[j]=fi; bary[j]=weights; confidence[j]=evidence; status[j]=STATUS_ID['body']
    return Result(q,ids,bary,confidence,status)


def associate_proxy(centers, source_K, source_hw, scale, rotation, translation,
                    proxy, proxy_meta, alignment, alignment_meta, surface, surface_meta,
                    **policy):
    """Adapter for the existing Sapiens Physics Baker NPZ/JSON archives.
    Caller supplies source-order GS centers and calibrated source-to-locked Sim(3).
    Use the installed sphysics worker; regenerate its raster with the real size.
    """
    from sphysics.workers.physics_proxy import (rasterize_mhr_projection,
        semantic_region_penalty, BODY_LABELS, SHELL_LABELS, REGION_NAMES)
    if (proxy_meta.get('schema')!='sphysics.physics_proxy.v1'
        or alignment_meta.get('schema')!='sphysics.geometry_alignment.v1'
        or surface_meta.get('schema')!='sphysics.surface_mesh.v1'):
        raise ValueError('Unsupported upstream archive schema')
    hw=tuple(alignment_meta['source_size_hw'])
    if hw!=tuple(source_hw):
        raise ValueError('Source image size mismatch; crop/resize mapping required')
    h,w=surface_meta['raster_size_hw']
    H,W=hw
    lock=float(proxy_meta['scale']['global_scale_factor'])
    if not np.isfinite(lock) or lock<=0:
        raise ValueError('Invalid locked scale')
    body=np.asarray(proxy['body_surface'],float)
    faces=np.asarray(proxy['body_faces']); regions=np.asarray(proxy['body_region'])
    K=camera(alignment['pointmap_intrinsics'])
    # body_surface is already scale-locked; sparse observed surface is not.
    observed={k:surface[k] for k in ('source_grid_xy','vertices','normal_phys',
              'semantic_label','geometry_confidence','alpha')}
    observed['vertices']=np.asarray(observed['vertices'],float)*lock
    if not all(isinstance(v,(int,np.integer)) and v>=2 for v in (h,w,H,W)):
        raise ValueError('Invalid raster/source size')
    # Do not consume the old cached projection raster: its dimensions may
    # have been inferred from a non-centered principal point.
    fmap,_,_=rasterize_mhr_projection(body,faces,K,W,H,w,h,np)
    compatibility=np.zeros((max(BODY_LABELS|SHELL_LABELS)+1,len(REGION_NAMES)),bool)
    for label in BODY_LABELS:
        compatibility[label]=semantic_region_penalty(label,np.arange(len(REGION_NAMES)),np)<=.04
    return associate(centers,source_K,K,hw,scale,rotation,translation,body,faces,regions,
                     fmap,observed,BODY_LABELS,SHELL_LABELS,compatibility,**policy)
