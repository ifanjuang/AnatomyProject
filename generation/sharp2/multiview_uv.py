"""Conservative multi-photo UV1 accumulation, on an explicitly shared chart.

Inputs are sealed observed_uv_bake diagnostics, not automatically registered
photos. No inferred identity, pose, illumination, normals or hidden geometry.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from metric_integrity import digest
from metric_artifacts import atomic_manifest
from canonical_topology import match

MAX_TEXELS = 4_194_304
MAX_VIEWS = 32


def _check(view, shape):
    rgb, state, face, px, cos = (np.asarray(view[k]) for k in
        ('rgb', 'provenance', 'face', 'source_px', 'incidence'))
    if (rgb.shape != (*shape, 3) or rgb.dtype != np.uint8 or
        state.shape != shape or state.dtype != np.uint8 or np.any(state > 3) or
        face.shape != shape or face.dtype.kind != 'i' or
        px.shape != (*shape, 2) or px.dtype.kind != 'f' or
        cos.shape != shape or cos.dtype.kind != 'f'):
        raise ValueError('invalid observed atlas arrays')
    obs = state == 1
    if (np.any((state == 0) != (face == -1)) or np.any(face < -1) or
        not np.isfinite(px[obs]).all() or np.any(px[obs] < -1e-5) or
        not np.isfinite(cos[obs]).all() or np.any(cos[obs] <= 0) or
        np.any(cos[obs] > 1+1e-6) or np.any(rgb[~obs] != 0)):
        raise ValueError('invalid observed support')
    return rgb, state, face, px, cos


def accumulate(views, *, primary=0, max_rgb_difference=24):
    """Select a real baked sample; never average/recolor any observation.

    Primary image wins on its admitted texels. Else choose largest incidence
    cosine, stable input-order ties. A large color disagreement outside the
    primary's support is unresolved (no fill); inside it preserve the primary
    and flag conflict. The threshold is a diagnostic sRGB byte difference,
    not a calibrated measure of identity or illumination.
    Caller must independently qualify chart/identity/appearance consistency.
    """
    if (not 1 <= len(views) <= MAX_VIEWS or type(primary) is not int or
        not 0 <= primary < len(views) or type(max_rgb_difference) is not int or
        not 0 <= max_rgb_difference <= 255):
        raise ValueError('invalid view count, primary or disagreement threshold')
    shape = np.asarray(views[primary]['provenance']).shape
    if len(shape) != 2 or not 1 <= np.prod(shape) <= MAX_TEXELS:
        raise ValueError('invalid atlas size')
    rgb0, state0, face0, px0, cos0 = _check(views[primary], shape)
    rgb = np.zeros_like(rgb0); state = np.where(state0 == 0, 0, 2).astype(np.uint8)
    source = np.full(shape, -1, np.int16); px = np.full((*shape,2),np.nan,np.float32)
    best = np.zeros(shape,np.float32); count = np.zeros(shape,np.uint8)
    lo = np.full((*shape,3),255,np.uint8); hi = np.zeros((*shape,3),np.uint8)
    ambiguous = np.zeros(shape,bool)
    for i,view in enumerate(views):
        c,s,f,p,q = _check(view,shape)
        if not np.array_equal(f,face0) or not np.array_equal(s==0,state0==0):
            raise ValueError('atlas face ownership differs; rebake on one ordered canonical chart')
        ambiguous |= s==3
        o = s==1; count += o
        lo[o] = np.minimum(lo[o],c[o]); hi[o] = np.maximum(hi[o],c[o])
        take = o & ((source<0) | (q>best))
        rgb[take]=c[take]; source[take]=i; px[take]=p[take]; best[take]=q[take]
    # Use int16 before subtraction; unknown pixels have no valid range.
    spread = np.maximum(hi.astype(np.int16)-lo.astype(np.int16),0).max(-1).astype(np.uint8)
    conflict = (count>1)&(spread>max_rgb_difference)
    anchor = state0==1
    rgb[anchor]=rgb0[anchor];source[anchor]=primary;px[anchor]=px0[anchor];best[anchor]=cos0[anchor]
    admitted = (source>=0)&~ambiguous&(~conflict|anchor)
    state[admitted]=1;state[ambiguous]=3
    rgb[~admitted]=0;source[~admitted]=-1;px[~admitted]=np.nan;best[~admitted]=0
    report=dict(schema='sharp2.multiview_uv/1',status='diagnostic_only',
        primary=primary,views=len(views),size_hw=list(shape),max_rgb_difference=max_rgb_difference,
        primary_observed=int(anchor.sum()),primary_preserved=int((admitted&anchor).sum()),
        additional_observed=int((admitted&~anchor).sum()),observed=int(admitted.sum()),
        unknown=int((state==2).sum()),ambiguous=int((state==3).sum()),outside=int((state==0).sum()),
        conflicts=int(conflict.sum()),unresolved_conflicts=int((conflict&~admitted).sum()),
        selected_counts=[int((source==i).sum()) for i in range(len(views))],
        anatomical_binding_qualified=False,independent_view_validated=False,
        geometry_published=False,background_gaussians_added=0,
        note='Explicitly declared same subject and appearance; not identity-verified. No pose fitting, relighting, completion, normal fusion or geometry changes.')
    return dict(rgb=rgb,provenance=state,face=face0.copy(),source_view=source,source_px=px,
        incidence=best,observation_count=count,color_spread=spread,conflict=conflict),report


def load_view(root, mesh):
    root=Path(root);mesh=Path(mesh)
    rpath=root/'report.json'; rh=digest(rpath);r=json.loads(rpath.read_text(encoding='utf-8'))
    if r.get('schema')!='sharp2.observed_uv_bake/1' or r.get('status')!='diagnostic_only':
        raise ValueError('expected observed bake diagnostic')
    tile=r['tile']
    if type(tile) is not int or not 1001<=tile<=2000:raise ValueError('invalid UDIM tile')
    names=[f'observed_rgb.{tile}.png',f'observed_support.{tile}.npz']
    hashes={name:digest(root/name) for name in names};mh=digest(mesh)
    if (any(r['files'].get(n)!=h for n,h in hashes.items()) or
        r['input_sha256'].get('mesh')!=mh):raise ValueError('unsealed bake or posed mesh')
    photo_hash=r['input_sha256'].get('photo.png')
    if not isinstance(photo_hash,str) or len(photo_hash)!=64:raise ValueError('missing source photo identity')
    with Image.open(root/names[0]) as im:
        if im.mode!='RGB' or im.width*im.height>MAX_TEXELS:raise ValueError('invalid baked RGB')
        rgb=np.asarray(im).copy()
    with np.load(root/names[1],allow_pickle=False) as d:
        view={k:d[k] for k in ('provenance','face','source_px','incidence')}
    view['rgb']=rgb
    with np.load(mesh,allow_pickle=False) as m:
        f=m['faces']; uv=m['corner_uv'];n=len(m['vertices'])
    # Validate canonical chart even if reference and posed order are identical.
    chart=match(f,uv,f,vertex_count=n)['report']
    if np.any(view['face']>=len(f)):raise ValueError('face outside canonical chart')
    if r['size_hw']!=list(rgb.shape[:2]):raise ValueError('bake resolution mismatch')
    if rh!=digest(rpath) or mh!=digest(mesh) or hashes!={name:digest(root/name) for name in names}:
        raise ValueError('source changed during load')
    return view,dict(tile=tile,photo_sha256=photo_hash,bake_report_sha256=rh,mesh_sha256=mh,
        topology_sha256=chart['reference_topology_sha256'],uv_sha256=chart['reference_uv_sha256'])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--view',nargs=3,action='append',required=True,metavar=('ID','BAKE_DIR','POSED_MESH'))
    p.add_argument('--subject-id',required=True);p.add_argument('--appearance-id',required=True)
    p.add_argument('--primary',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--max-rgb-difference',type=int,default=24)
    a=p.parse_args(); ids=[v[0] for v in a.view]
    if (not a.subject_id.strip() or not a.appearance_id.strip() or not all(i.strip() for i in ids) or
        len(ids)!=len(set(ids)) or a.primary not in ids or not 1<=len(ids)<=MAX_VIEWS):
        raise ValueError('explicit unique view IDs, subject and appearance required')
    dest=a.output.resolve()
    if dest.exists() or any(dest.is_relative_to(Path(v[1]).resolve()) for v in a.view):
        raise ValueError('new independent output directory required')
    views=[];meta=[]
    for ident,root,mesh in a.view:
        view,m=load_view(root,mesh);m['view_id']=ident
        if meta and any(m[k]!=meta[0][k] for k in ('tile','topology_sha256','uv_sha256')):
            raise ValueError('canonical chart differs; explicit correspondence/rebake required')
        if any(m['photo_sha256']==old['photo_sha256'] for old in meta):raise ValueError('duplicate source photo')
        views.append(view);meta.append(m)
    data,r=accumulate(views,primary=ids.index(a.primary),max_rgb_difference=a.max_rgb_difference)
    r.update(subject_id=a.subject_id,appearance_id=a.appearance_id,identity_asserted_by_caller=True,
        tile=meta[0]['tile'],source_views=meta)
    dest.mkdir(parents=True,exist_ok=False);tile=r['tile']
    Image.fromarray(data.pop('rgb')).save(dest/f'multiview_rgb.{tile}.png')
    np.savez_compressed(dest/f'multiview_support.{tile}.npz',**data)
    r['files']={x.name:digest(x) for x in dest.iterdir()};atomic_manifest(dest/'report.json',r)
    print(json.dumps(r,indent=2))

if __name__=='__main__':main()
