"""Tiny CPU ray/surfel reference, for testing UVs (not gsplat parity or GPU rendering)."""
import numpy as np
from camera_contract import intrinsics
from photo_uv import sample_photo
from enhanced_ply import to_linear,to_srgb


def render(data, mapping, rgb, native_core, z, core, K, hw, *, view=None, normals=None,
           max_pairs=8_000_000, track_texture=False):
    h,w=hw; count=len(data['means']); K=intrinsics(K)
    if min(h,w,count)<1 or count*h*w>max_pairs:raise ValueError('CPU reference budget exceeded')
    V=np.eye(4) if view is None else np.asarray(view,float)
    if V.shape!=(4,4) or not np.isfinite(V).all() or not np.allclose(V[3],[0,0,0,1]) or not np.allclose(V[:3,:3].T@V[:3,:3],np.eye(3),atol=1e-6) or np.linalg.det(V[:3,:3])<0:raise ValueError('invalid rigid view')
    # Ray parameter is axial Z in the target camera. World is the source camera.
    yy,xx=np.indices((h,w)); rays=np.stack((xx.ravel(),yy.ravel(),np.ones(h*w)),1)@np.linalg.inv(K).T@V[:3,:3]
    origin=-V[:3,:3].T@V[:3,3]
    shape=(count,h*w); depths=np.full(shape,np.inf,np.float32); alpha=np.zeros(shape,np.float32)
    colors={k:np.zeros((*shape,3),np.float32) for k in ('flat','exact','affine')}
    textured=np.zeros(shape,bool) if track_texture else None
    if normals is not None:colors.update(normal_base=np.zeros((*shape,3),np.float32),normal_detail=np.zeros((*shape,3),np.float32))
    photo=to_linear(rgb.astype(np.float32)/255)
    flat=to_linear(data['srgb'] if 'srgb' in data else data['rgb'].astype(np.float32)/255)
    samples=exact_ok=affine_ok=normal_ok=0
    light=np.array([-.35,-.4,1.]);light/=np.linalg.norm(light)
    for i,(p,R,s,o) in enumerate(zip(data['means'],mapping['frame'],data['scales'],data['opacities'])):
        n=R[:,2];den=rays@n
        t=np.divide((p-origin)@n,den,out=np.full(len(rays),-1.),where=np.abs(den)>1e-8)
        world=origin+t[:,None]*rays
        st=((world-p)@R[:,:2])/s[:2]
        d2=np.sum(st**2,axis=1); idx=np.flatnonzero((t>1e-6)&(d2<=3.5**2))
        if not len(idx):continue
        ww=world[idx];ss=st[idx];a=o*np.exp(-.5*d2[idx]);alpha[i,idx]=a;depths[i,idx]=t[idx]
        colors['flat'][i,idx]=flat[i];samples+=len(idx)
        exact=sample_photo(ww,ss,mapping,i,photo,native_core,z,core,normals=normals)
        approx=sample_photo(ww,ss,mapping,i,photo,native_core,z,core,affine=True)
        exact_ok+=int(exact['valid'].sum());affine_ok+=int(approx['valid'].sum())
        colors['exact'][i,idx]=np.where(exact['valid'][:,None],exact['rgb'],flat[i]);colors['affine'][i,idx]=np.where(approx['valid'][:,None],approx['rgb'],flat[i])
        if textured is not None:textured[i,idx]=exact['valid']
        if normals is not None:
            # Diagnostic lighting only. Normal residual never modifies RGB photo mode or geometry.
            q=exact['normal_local']@R.T;normal_ok+=int(exact['normal_valid'].sum())
            shade=lambda vec:.12+.7*np.maximum(0,(vec@V[:3,:3].T)@light)
            colors['normal_base'][i,idx]=shade(n);colors['normal_detail'][i,idx]=shade(q)[:,None]
    order=np.argsort(depths,axis=0,kind='stable');a=np.take_along_axis(alpha,order,0)
    trans=np.concatenate((np.ones((1,h*w),np.float32),np.cumprod(1-a[:-1],axis=0)),axis=0); weights=a*trans
    result={k:np.rint(to_srgb(np.sum(weights[...,None]*np.take_along_axis(v,order[...,None],axis=0),axis=0).reshape(h,w,3).clip(0,1))*255).astype(np.uint8) for k,v in colors.items()}
    result['alpha']=weights.sum(0).reshape(h,w)
    if textured is not None:
        mass=np.sum(weights*np.take_along_axis(textured,order,0),axis=0).reshape(h,w)
        result['texture_share']=np.divide(mass,result['alpha'],out=np.zeros_like(mass),where=result['alpha']>0)
    return result,dict(ray_surfel_samples=samples,exact_texture_samples=exact_ok,affine_texture_samples=affine_ok,normal_samples=normal_ok,invalid_texture_policy='same alpha; constant surface color fallback',independent_view_validated=False)
