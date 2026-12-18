"""Bounded CPU diagnostic: inverse bake original subject photo into a UV chart.

No mesh registration or canonical correspondence inference. Input mesh must
already be aligned to the source camera, with explicit per-face admission.
Atlas rows run top-down; input UVs use bottom-left, UDIM integer offsets.
Unknown/ambiguous texels stay empty; no filling, padding, background or PLY edits.
"""
import argparse
import json
from pathlib import Path
import math
import numpy as np
from PIL import Image
from camera_contract import intrinsics, resize_crop
from photo_uv import project, photo_camera, strict_sample, native_support
from mhr_evidence import raster_envelope
from metric_integrity import digest
from metric_artifacts import atomic_manifest


def bake(vertices, faces, corner_uv, face_allowed, rgb, depth, core, K, *,
         tile=(0, 0), size=(512, 512), depth_tol=.015, occlusion_tol=1e-4, min_cos=.25,
         max_work=40_000_000, layer_to_native=None, native_hw=None, vertex_normals=None):
    v=np.asarray(vertices,dtype=np.float64); f=np.asarray(faces)
    uv=np.asarray(corner_uv,dtype=np.float64); allowed=np.asarray(face_allowed)
    rgb=np.asarray(rgb); z=np.asarray(depth); core=np.asarray(core)
    if (v.ndim!=2 or v.shape[1]!=3 or not 3<=len(v)<=2_000_000 or
        not np.isfinite(v).all() or (v[:,2]<=1e-5).any() or
        f.ndim!=2 or f.shape[1]!=3 or not 1<=len(f)<=4_000_000 or
        f.dtype.kind not in 'iu' or f.min()<0 or f.max()>=len(v) or
        uv.shape!=(len(f),3,2) or not np.isfinite(uv).all() or
        allowed.shape!=(len(f),) or allowed.dtype!=bool):
        raise ValueError('invalid explicit mesh/UV/face support')
    vn=None
    if vertex_normals is not None:
        # Optional smooth incidence: per-texel interpolated vertex normals replace the flat face normal in the
        # grazing test only (visibility and depth tests are unchanged), so the admission edge is not a triangle edge.
        vn=np.asarray(vertex_normals,dtype=np.float64)
        if vn.shape!=v.shape or not np.isfinite(vn).all() or (np.linalg.norm(vn,axis=1)<1e-9).any():
            raise ValueError('invalid vertex normals')
    if (len(tile)!=2 or any(type(x) is not int for x in tile) or not 0<=tile[0]<10 or not 0<=tile[1]<=99 or
        len(size)!=2 or any(type(x) is not int for x in size) or min(size)<1 or size[0]*size[1]>4_194_304 or
        not 0<depth_tol<=.035 or not 0<occlusion_tol<=depth_tol or not 0<min_cos<=1 or type(max_work) is not int or max_work<1):
        raise ValueError('invalid tile or diagnostic budget')
    if (rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8 or z.ndim!=2 or
        core.shape!=z.shape or core.dtype!=bool or not core.any() or
        not np.isfinite(z[core]).all() or (z[core]<=0).any()):
        raise ValueError('invalid source photo/evidence')
    h,w=size; H,W=rgb.shape[:2]
    if layer_to_native is None:Kp,A=photo_camera(K,z.shape,(H,W))
    else:
        # `rgb` is a traced crop/enlargement layer: layer_to_native maps layer pixel centres to native
        # photo pixels (inverse of the crop transform); native_hw is the full native photo raster.
        M=np.asarray(layer_to_native,dtype=np.float64)
        if (M.shape!=(3,3) or not np.isfinite(M).all() or not np.allclose(M[2],[0,0,1]) or
            not np.allclose(M[[0,1],[1,0]],0) or M[0,0]<=0 or M[1,1]<=0 or native_hw is None or len(native_hw)!=2):
            raise ValueError('invalid layer frame')
        _,An=photo_camera(K,z.shape,tuple(native_hw)); A=An@M; Kp=np.linalg.solve(A,intrinsics(K))
    # All triangles, including rejected faces, occlude the source. Never cull
    # hidden triangles out of the envelope just because they cannot be baked.
    near,_=raster_envelope(v,f,K,z.shape,max_work=max_work)
    near_ok=np.isfinite(near)&(near>0)
    native=native_support(z,core,A,(H,W),jump=depth_tol)
    # Linear-light interpolation; convert only the 256 possible channel values.
    x=np.arange(256,dtype=np.float64)/255
    lut=np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4).astype(np.float32)
    # Work in chunks later rather than converting the entire native photo.
    owner=np.full((h,w),-1,np.int32); bary=np.zeros((h,w,3),np.float64)
    ambiguous=np.zeros((h,w),bool); work=0
    # Reject tile-spanning triangles: chart splitting must be explicit upstream.
    for i,coords in enumerate(uv):
        lo=coords.min(0); hi=coords.max(0)
        if np.any(hi<=tile) or np.any(lo>=np.asarray(tile)+1):continue
        if np.any(lo<np.asarray(tile)-1e-9) or np.any(hi>np.asarray(tile)+1+1e-9):
            raise ValueError('triangle crosses UDIM tile; explicit chart split required')
        p=(coords-np.asarray(tile))*[w,-h]+[-.5,h-.5]
        a,b,c=p; ab=b-a; ac=c-a; det=np.linalg.det(np.stack((ab,ac)))
        if abs(det)<1e-10:raise ValueError('degenerate UV triangle')
        x0,y0=np.maximum(np.ceil(p.min(0)),0).astype(int)
        x1,y1=np.minimum(np.floor(p.max(0))+1,[w,h]).astype(int)
        if x1<=x0 or y1<=y0:continue
        work+=(x1-x0)*(y1-y0)
        if work>max_work:raise ValueError('UV raster work budget exceeded')
        yy,xx=np.ogrid[y0:y1,x0:x1]; dx=xx-a[0];dy=yy-a[1]
        u=(dx*ac[1]-dy*ac[0])/det; t=(ab[0]*dy-ab[1]*dx)/det
        q=np.stack((1-u-t,u,t),-1); inside=(q>=-1e-9).all(-1)
        os=owner[y0:y1,x0:x1]; bs=bary[y0:y1,x0:x1]; am=ambiguous[y0:y1,x0:x1]
        overlap=inside&(os>=0)
        if overlap.any():
            old=os[overlap]; oldb=bs[overlap]; newb=q[overlap]
            # Accept a shared geometric edge/vertex only, not coincident islands.
            shared=(f[old,:,None]==f[i,None,:]).any(-1)
            shared_new=(f[i,None,:,None]==f[old,None,:]).any(-1)
            same=((np.abs(oldb)*~shared).sum(-1)<1e-8)&((np.abs(newb)*~shared_new).sum(-1)<1e-8)
            same &= (oldb.min(-1)<1e-8)&(newb.min(-1)<1e-8)
            same &= np.linalg.norm(np.einsum('ni,nij->nj',oldb,v[f[old]])-newb@v[f[i]],axis=1)<=1e-8*np.maximum(v[f[i],2].max(),1.)
            am[overlap]|=~same
        new=inside&(os<0);os[new]=i;bs[new]=q[new]
    status=np.zeros((h,w),np.uint8) # 0 outside, 1 observed, 2 unknown, 3 ambiguous
    status[owner>=0]=2;status[ambiguous]=3
    out=np.zeros((h,w,3),np.uint8); source_px=np.full((h,w,2),np.nan,np.float32)
    incidence=np.zeros((h,w),np.float32)
    counts=dict(backface_or_grazing=0,unadmitted_face=0,depth_or_occlusion=0,invalid_photo_taps=0)
    tri=v[f]; normal=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); length=np.linalg.norm(normal,axis=-1)
    normal=np.divide(normal,length[:,None],out=np.zeros_like(normal),where=length[:,None]>1e-15)
    idx=np.flatnonzero((owner>=0)&~ambiguous)
    from photo_uv import _taps
    for start in range(0,len(idx),32768):
        j=idx[start:start+32768]; yy,xx=np.unravel_index(j,(h,w)); ids=owner[yy,xx]
        p=np.einsum('ni,nij->nj',bary[yy,xx],tri[ids])
        nrm=normal[ids]
        if vn is not None:
            nrm=np.einsum('ni,nij->nj',bary[yy,xx],vn[f[ids]]); nrm/=np.maximum(np.linalg.norm(nrm,axis=1,keepdims=True),1e-12)
        cos=np.sum(nrm*(-p),axis=-1)/np.linalg.norm(p,axis=-1)
        accept=allowed[ids]; counts['unadmitted_face']+=int((~accept).sum())
        front=cos>=min_cos; counts['backface_or_grazing']+=int((accept&~front).sum());accept &=front
        gp=project(p,K); pp=project(p,Kp)
        zg,ok=strict_sample(z,core,gp,inverse_depth=True,jump=depth_tol)
        zm,mok=strict_sample(near,near_ok,gp,inverse_depth=True,jump=depth_tol)
        good=ok&mok&(np.abs(zg-p[:,2])<=depth_tol*zg)&(np.abs(zm-p[:,2])<=occlusion_tol*zm)
        counts['depth_or_occlusion']+=int((accept&~good).sum());accept &=good
        sx,sy,sw,valid=_taps(pp,(H,W));valid &= np.all((sw==0)|native[sy,sx],axis=-1)
        counts['invalid_photo_taps']+=int((accept&~valid).sum());accept &=valid
        lin=np.sum(sw[...,None]*lut[rgb[sy,sx]],axis=1).clip(0,1)
        srgb=np.where(lin<=.0031308,12.92*lin,1.055*lin**(1/2.4)-.055)
        y,x=yy[accept],xx[accept]; out[y,x]=np.rint(srgb[accept]*255).astype(np.uint8)
        status[y,x]=1;source_px[y,x]=pp[accept];incidence[y,x]=cos[accept]
    report=dict(schema='sharp2.observed_uv_bake/1',status='diagnostic_only',tile=1001+tile[0]+10*tile[1],size_hw=list(size),
        uv_convention='bottom-left canonical UV; top-down image rows; no UE import flip applied',
        observed=int((status==1).sum()),unknown=int((status==2).sum()),ambiguous=int((status==3).sum()),outside=int((status==0).sum()),
        rejected=counts,depth_tolerance_relative=depth_tol,mesh_occlusion_tolerance_relative=occlusion_tol,min_incidence_cos=min_cos,raster_work=int(work),
        independent_view_validated=False,anatomical_binding_qualified=False,geometry_published=False,background_gaussians_added=0,
        note='Observed means source-supported diagnostic resampling, not independently verified anatomy. UV0 remains immutable. No completion or padding.')
    return dict(rgb=out,provenance=status,face=owner,source_px=source_px,incidence=incidence),report


def is_closed_oriented(faces):
    """True when every edge is shared by exactly two faces and every directed edge has its reverse
    (closed, manifold, consistently wound). Only then is the signed volume a valid orientation test."""
    f = np.asarray(faces, dtype=np.int64)
    d = np.concatenate((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    und = np.sort(d, axis=1); _, counts = np.unique(und, axis=0, return_counts=True)
    if (counts != 2).any():
        return False
    n = int(d.max()) + 1
    fwd = np.unique(d[:, 0] * n + d[:, 1]); rev = np.unique(d[:, 1] * n + d[:, 0])
    return bool(len(fwd) == len(d) and np.array_equal(fwd, rev))


def signed_volume(vertices, faces):
    """Signed volume; positive for outward normals ((b-a) x (c-a)). Meaningful only for closed meshes."""
    v = np.asarray(vertices, dtype=np.float64); t = v[np.asarray(faces)]
    return float(np.einsum('ij,ij->', t[:, 0], np.cross(t[:, 1], t[:, 2])) / 6.0)


def bake_mesh_only(vertices, faces, corner_uv, face_allowed, rgb, K, *, grid_scale=None, winding='auto', **kwargs):
    """Bake a photo into a UV chart using ONLY the mesh for visibility (no independent depth map).

    The depth grid is the mesh's own nearest-surface envelope at `grid_scale` of the photo, so the depth
    and occlusion tests can only reject texels hidden by other triangles of the same mesh: weaker evidence
    than `bake` with a measured depth, and a mesh that overshoots the subject can bake background pixels
    near its silhouette. `K` is the PHOTO camera (3x3) in photo pixels. `grid_scale=None` picks the finest grid within the budget. The winding is decided explicitly from
    `winding`: 'outward' (normals as given), 'inward' (face order and corner UVs are swapped together) or
    'auto', which uses the signed volume and is allowed ONLY for a closed, consistently wound mesh; an open mesh
    needs an explicit choice (its volume depends on the origin). The report states what was done. Returns (data, report).
    """
    v = np.asarray(vertices, dtype=np.float64); f = np.asarray(faces); uv = np.asarray(corner_uv, dtype=np.float64)
    rgb = np.asarray(rgb)
    if rgb.ndim != 3 or rgb.shape[2] != 3:
        raise ValueError('invalid photo')
    H, W = rgb.shape[:2]
    if grid_scale is None:       # finest envelope grid the CPU budget allows (a coarse one wrongly rejects texels on small photos)
        grid_scale = min(1.0, math.sqrt(0.98 * 1_100_000 / (H * W)))
    if not 0 < grid_scale <= 1:
        raise ValueError('invalid grid scale')
    h, w = max(8, int(round(H * grid_scale))), max(8, int(round(W * grid_scale)))
    if h * w > 1_100_000:
        raise ValueError('mesh envelope grid exceeds the CPU budget; lower grid_scale')
    if winding not in ('auto', 'outward', 'inward'):
        raise ValueError('winding must be auto, outward or inward')
    if winding == 'auto':
        if not is_closed_oriented(f):
            raise ValueError('open or inconsistently wound mesh: choose winding explicitly (outward or inward)')
        flipped = signed_volume(v, f) < 0
    else:
        flipped = winding == 'inward'
    if flipped:
        f = f[:, [0, 2, 1]]; uv = uv[:, [0, 2, 1]]
    A = resize_crop(np.eye(3), w / W, h / H)
    Kg = A @ intrinsics(K)
    near, _ = raster_envelope(v, f, Kg, (h, w))
    core = np.isfinite(near) & (near > 0)
    if not core.any():
        raise ValueError('mesh does not project into the photo')
    z = np.where(core, near, 1.0).astype(np.float64)
    data, report = bake(v, f, uv, face_allowed, rgb, z, core, Kg, **kwargs)
    report.update(schema='sharp2.observed_uv_bake_mesh_only/1', depth_source='mesh_envelope_only',
                  independent_depth=False, grid_hw=[h, w], winding_flipped=bool(flipped), winding_mode=winding,
                  note='Visibility from the mesh envelope only; no independent depth. Observed means source-supported diagnostic resampling. '
                       'A mesh that overshoots the subject can bake background pixels near its silhouette. UV0 and the photo are untouched; no fill, no padding.')
    return data, report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('photo_export',type=Path);p.add_argument('mesh',type=Path,help='trusted NPZ: vertices, faces, corner_uv, face_allowed; explicit camera alignment and face admission')
    p.add_argument('--output',type=Path,required=True);p.add_argument('--udim',type=int,default=1001);p.add_argument('--size',type=int,default=512)
    a=p.parse_args(); root=a.photo_export.resolve(); dest=a.output.resolve()
    if dest.exists() or dest.is_relative_to(root):raise ValueError('new independent diagnostic directory required')
    names=('report.json','photo.png','support.npz'); paths={k:root/k for k in names}; paths['mesh']=a.mesh.resolve()
    hashes={k:digest(x) for k,x in paths.items()}; r=json.loads(paths['report.json'].read_text(encoding='utf-8'))
    if r.get('schema')!='sharp2.photo_uv/1' or r.get('status')!='diagnostic_complete' or any(r['files'].get(k)!=hashes[k] for k in names[1:]):raise ValueError('unsealed photo export')
    with Image.open(paths['photo.png']) as im:rgb=np.asarray(im.convert('RGB'))
    with np.load(paths['support.npz'],allow_pickle=False) as d,np.load(paths['mesh'],allow_pickle=False) as m:
        data,report=bake(m['vertices'],m['faces'],m['corner_uv'],m['face_allowed'],rgb,d['depth'],d['core'],r['geometry_K'],tile=((a.udim-1001)%10,(a.udim-1001)//10),size=(a.size,a.size))
    if hashes!={k:digest(x) for k,x in paths.items()}:raise ValueError('input changed during bake')
    dest.mkdir(parents=True,exist_ok=False)
    Image.fromarray(data['rgb']).save(dest/f'observed_rgb.{a.udim}.png')
    np.savez_compressed(dest/f'observed_support.{a.udim}.npz',**{k:v for k,v in data.items() if k!='rgb'})
    report['input_sha256']=hashes;report['files']={x.name:digest(x) for x in dest.iterdir()};atomic_manifest(dest/'report.json',report)
    print(json.dumps(report,indent=2))

if __name__=='__main__':main()
