"""Read-only camera-space Gaussian resolution diagnostics (9F.8b).

Activated standard deviations, unit WXYZ quaternions, camera XYZ in the
provider's own units. Camera K is on the integer-center evaluation raster.
No native raster visibility, metric qualification, mutation or split policy.
"""
import numpy as np
from camera_contract import intrinsics, projection_jacobian
from topology_moments import covariances


def analyze(means, scales, quats, normals, K, *, normal_valid=None,
            raster_hw, batch=16384, max_rows=2_000_000, grazing_ratio=1e-4,
            near_sigma=3.0):
    """Distinguish projected ellipsoid, tangent section and photo sampling.

    Marginal tangent covariance U.T C U differs from the central section
    of the ellipsoid along the supplied normal (conditional covariance).
    The normal is caller-supplied; unavailable normals are never inferred
    from the minor eigenvector. The geometric Jacobian is first order,
    not the renderer's filtered footprint or exact perspective integral.
    Row order is preserved; no identity or provenance is inferred.
    """
    p,s,q,n=map(np.asarray,(means,scales,quats,normals))
    count=len(p) if p.ndim else 0
    if (p.shape!=(count,3) or s.shape!=(count,3) or q.shape!=(count,4)
            or n.shape!=(count,3) or any(x.dtype.kind!='f' for x in (p,s,q,n))
            or type(batch) is not int or batch<1 or type(max_rows) is not int
            or not 1<=count<=max_rows
            or len(raster_hw)!=2 or any(type(x) is not int or x<1 for x in raster_hw)
            or not np.isfinite([grazing_ratio,near_sigma]).all()
            or not 0<grazing_ratio<1 or not 1<=near_sigma<=8):
        raise ValueError('invalid Gaussian resolution contract or budget')
    k=intrinsics(K)
    valid=np.ones(count,bool) if normal_valid is None else np.asarray(normal_valid)
    if valid.shape!=(count,) or valid.dtype!=np.bool_:
        raise ValueError('invalid normal availability mask')
    # Bounded batches; output arrays remain in row order on CPU.
    shapes=dict(center_uv_px=(2,),projected_covariance_px2=(2,2),
                projected_sigma_px=(2,),normal_sigma_units=(),
                tangent_basis=(3,2),tangent_marginal_cov_units2=(2,2),
                tangent_section_cov_units2=(2,2),tangent_section_sigma_units=(2,),
                tangent_sampling_px_per_unit=(2,),ideal_nyquist_cycles_per_unit=(2,),
                incidence_cos=())
    out={name:np.full((count,*shape),np.nan,dtype=np.float64)
         for name,shape in shapes.items()}
    for name in ('projection_resolved','normal_available','sampling_resolved',
                 'center_inside_raster'):
        out[name]=np.zeros(count,bool)
    h,w=raster_hw
    for start in range(0,count,batch):
        stop=min(start+batch,count); sl=slice(start,stop)
        pp,ss,qq,nn=(x[sl].astype(np.float64) for x in (p,s,q,n))
        if (not all(np.isfinite(x).all() for x in (pp,ss,qq))
                or (ss<=0).any() or (pp[:,2]<=0).any()
                or not np.allclose(np.linalg.norm(qq,axis=1),1,rtol=0,atol=1e-4)):
            raise ValueError('invalid activated scales, quaternion or camera XYZ')
        if (ss.max(1)/ss.min(1)>1e5).any():
            raise ValueError('ill-conditioned covariance')
        C=covariances(ss,qq)
        if not np.isfinite(C).all() or (np.linalg.eigvalsh(C)<=0).any():
            raise ValueError('invalid SPD covariance')
        J=projection_jacobian(pp,k)
        uv=pp[:,:2]/pp[:,2,None]@k[:2,:2].T+k[:2,2]
        if not np.isfinite(uv).all() or not np.isfinite(J).all():
            raise ValueError('nonfinite projection')
        out['center_uv_px'][sl]=uv
        out['center_inside_raster'][sl]=((uv[:,0]>=-.5)&(uv[:,0]<w-.5)&
                                        (uv[:,1]>=-.5)&(uv[:,1]<h-.5))
        # Near-camera support makes the local perspective approximation unsafe.
        # This is not a native clipping or visibility test.
        proj=pp[:,2]>near_sigma*np.sqrt(C[:,2,2])
        local=np.flatnonzero(proj)
        if len(local):
            pc=J[local]@C[local]@J[local].transpose(0,2,1)
            eig=np.linalg.eigvalsh(pc)
            if not np.isfinite(pc).all() or (eig<=0).any():
                raise ValueError('unstable projected covariance')
            ix=start+local
            out['projected_covariance_px2'][ix]=pc
            out['projected_sigma_px'][ix]=np.sqrt(eig)
            out['projection_resolved'][ix]=True
        available=valid[sl]
        normals_here=nn[available]
        if (not np.isfinite(normals_here).all() or
                not np.allclose(np.linalg.norm(normals_here,axis=1),1,rtol=0,atol=1e-4)):
            raise ValueError('available normals must be finite unit vectors')
        ii=np.flatnonzero(available)
        if not len(ii):continue
        ix=start+ii; N=nn[ii]; N=N/np.linalg.norm(N,axis=1)[:,None]
        # Deterministic orthonormal tangent frame, no eigenvector sign claim.
        ref=np.eye(3)[np.argmin(np.abs(N),axis=1)]
        a=np.cross(N,ref); a/=np.linalg.norm(a,axis=1)[:,None]
        U=np.stack((a,np.cross(N,a)),axis=2)
        cc=C[ii]; ut=U.transpose(0,2,1)
        cn=(cc@N[...,None])[...,0]
        v=np.einsum('ni,ni->n',N,cn)
        marginal=ut@cc@U
        coupling=(ut@cn[...,None])[...,0]
        # Schur complement: cross-section of the 3D ellipsoid through its center.
        section=marginal-coupling[:,:,None]*coupling[:,None,:]/v[:,None,None]
        section=(section+section.transpose(0,2,1))*.5
        es=np.linalg.eigvalsh(section)
        if not np.isfinite(section).all() or (es<=0).any() or (v<=0).any():
            raise ValueError('unstable tangent section')
        out['normal_available'][ix]=True
        out['normal_sigma_units'][ix]=np.sqrt(v)
        out['tangent_basis'][ix]=U
        out['tangent_marginal_cov_units2'][ix]=marginal
        out['tangent_section_cov_units2'][ix]=section
        out['tangent_section_sigma_units'][ix]=np.sqrt(es)
        ray=pp[ii]/np.linalg.norm(pp[ii],axis=1)[:,None]
        out['incidence_cos'][ix]=np.clip(np.abs(np.einsum('ni,ni->n',ray,N)),0,1)
        tangent_J=J[ii]@U
        sv=np.linalg.svd(tangent_J,compute_uv=False)[:,::-1]
        ok=(sv[:,0]>grazing_ratio*sv[:,1])&proj[ii]&np.isfinite(sv).all(1)
        out['sampling_resolved'][ix[ok]]=True
        out['tangent_sampling_px_per_unit'][ix[ok]]=sv[ok]
        # Ideal point-sampled Nyquist bound, not measured photographic MTF.
        out['ideal_nyquist_cycles_per_unit'][ix[ok]]=.5*sv[ok]
    return dict(schema='sharp2.gaussian_resolution/1',status='diagnostic_only',
                rows=count,raster_hw=list(raster_hw),axis_order='ascending',
                K=k,geometry_published=False,F_ready=False,metric_validated=False,
                native_parity_verified=False,
                units='provider_camera_units_not_certified_metres',
                near_sigma=near_sigma,grazing_ratio=grazing_ratio,**out)


def couple_frequency(resolution, evidence, *, band=0):
    """Directional energy x projected covariance, only on supported rows.

    Caller must verify exact row order, raster, camera and artifact revisions.
    This does NOT estimate wavelength or approve geometric operations.
    """
    if (resolution['schema']!='sharp2.gaussian_resolution/1'
            or evidence['schema']!='sharp2.frequency_evidence/1'
            or resolution['rows']!=evidence['rows']
            or resolution['raster_hw']!=evidence['raster_hw']
            or evidence['tensor_order']!=['xx','xy','yy']
            or type(band) is not int or not 0<=band<len(evidence['bands'])):
        raise ValueError('frequency/resolution contract mismatch')
    b=evidence['bands'][band]; count=resolution['rows']
    C=np.asarray(resolution['projected_covariance_px2'],dtype=np.float64)
    proj=np.asarray(resolution['projection_resolved'])
    support=np.asarray(b['supported'])
    if (C.shape!=(count,2,2) or proj.shape!=(count,) or support.shape!=(count,)
            or proj.dtype!=np.bool_ or support.dtype!=np.bool_):
        raise ValueError('invalid covariance or support shapes')
    admitted=proj&support
    ix=np.flatnonzero(admitted); cc=C[ix]
    if (not np.isfinite(cc).all() or not np.allclose(cc,cc.transpose(0,2,1))
            or (np.linalg.eigvalsh(cc)<=0).any()):
        raise ValueError('invalid projected covariance')
    result={}
    for name in ('target','render','residual'):
        t=np.asarray(b[name+'_tensor'],dtype=np.float64)
        if t.shape!=(count,3) or not np.isfinite(t[ix]).all():
            raise ValueError('invalid directional tensor')
        xx,xy,yy=t[ix].T
        T=np.stack((xx,xy,xy,yy),axis=1).reshape(-1,2,2)
        eig=np.linalg.eigvalsh(T)
        if (eig[:,0]<-1e-7-1e-4*np.maximum(eig[:,1],0)).any():
            raise ValueError('invalid non-PSD directional tensor')
        score=np.full(count,np.nan)
        score[ix]=np.maximum(np.einsum('nij,nji->n',cc,T),0)
        result[name+'_footprint_energy']=score
    return dict(schema='sharp2.resolution_frequency/1',status='diagnostic_only',
                radius_px=b['radius_px'],supported=admitted,
                geometry_published=False,F_ready=False,**result)
