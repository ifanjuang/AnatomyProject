"""Optional TOPOS preparation and MetaHuman OBJ topology/UV audit.

No inference, mesh fitting, rig activation, or asset redistribution. OBJ
control-point order is retained, including seams and polygon boundaries.
Never infer anatomical IDs from position or UV proximity.
"""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from canonical_topology import match


def prepare(points,normals,rotation,*,max_points=100_000):
    """Explicit proper rotation from native to TOPOS axes, then AABB sphere.

    Inputs are an already selected HEAD cloud with oriented unit normals.
    No automatic crop, sampling, reflection, unit change or pose recovery.
    The returned centroid is in rotated coordinates, scale in native units.
    """
    p,n,R=(np.asarray(a,dtype=np.float64) for a in (points,normals,rotation))
    if (p.ndim!=2 or p.shape[1:]!=(3,) or not 3<=len(p)<=max_points
            or n.shape!=p.shape or R.shape!=(3,3)
            or not all(np.isfinite(a).all() for a in (p,n,R))
            or not np.allclose(R@R.T,np.eye(3),atol=1e-8,rtol=0)
            or not np.isclose(np.linalg.det(R),1,atol=1e-8,rtol=0)
            or not np.allclose(np.linalg.norm(n,axis=1),1,atol=1e-4,rtol=0)):
        raise ValueError('invalid head cloud or explicit rotation')
    q=p@R.T
    center=(q.max(0)+q.min(0))*.5
    scale=float(np.linalg.norm(q-center,axis=1).max())
    if not np.isfinite(scale) or scale<=0:raise ValueError('degenerate sphere')
    return dict(points=((q-center)/scale).astype(np.float32),
                normals=(n@R.T).astype(np.float32),
                rotation=R.copy(),center=center,scale=scale)


def restore(vertices,rotation,center,scale):
    v,R,c=(np.asarray(a,dtype=np.float64) for a in (vertices,rotation,center))
    if (v.ndim!=2 or v.shape[1:]!=(3,) or not len(v) or R.shape!=(3,3)
            or c.shape!=(3,) or not all(np.isfinite(a).all() for a in (v,R,c))
            or not np.isfinite(scale) or scale<=0
            or not np.allclose(R@R.T,np.eye(3),rtol=0,atol=1e-8)
            or not np.isclose(np.linalg.det(R),1,rtol=0,atol=1e-8)):
        raise ValueError('invalid inverse normalization')
    return (v*scale+c)@R


def read_obj(path,*,max_bytes=64_000_000,max_vertices=500_000,max_faces=1_000_000):
    """Strict bounded OBJ polygon reader; no weld, reindex or triangulation.

    A single mesh/control-point namespace is caller responsibility. Face
    corners need texture coordinates. Positive or relative OBJ indices are
    accepted if already defined. Normals are intentionally not consumed:
    TOPOS's writer can leave template vn lines unchanged.
    """
    path=Path(path)
    if path.stat().st_size>max_bytes:raise ValueError('OBJ byte budget exceeded')
    vertices=[]; uv=[]; faces=[]; corners=[]
    def index(s,count):
        i=int(s)
        j=i-1 if i>0 else count+i
        if i==0 or not 0<=j<count:raise ValueError('invalid OBJ index')
        return j
    with path.open(encoding='utf-8-sig') as f:
        for line in f:
            if len(line)>65536:raise ValueError('OBJ line budget exceeded')
            t=line.split('#',1)[0].split()
            if not t:continue
            if t[0]=='v':
                if len(t)!=4 or len(vertices)>=max_vertices:raise ValueError('unsupported vertex or budget')
                vertices.append(tuple(map(float,t[1:])))
            elif t[0]=='vt':
                if len(t)!=3 or len(uv)>=4*max_vertices:raise ValueError('unsupported UV or budget')
                uv.append(tuple(map(float,t[1:])))
            elif t[0]=='f':
                if not 4<=len(t)<=5 or len(faces)>=max_faces:
                    raise ValueError('only triangles/quads within budget supported')
                fs=[]; ts=[]
                for item in t[1:]:
                    a=item.split('/')
                    if len(a) not in (2,3) or not a[1]:
                        raise ValueError('face-corner UV required')
                    fs.append(index(a[0],len(vertices)));ts.append(index(a[1],len(uv)))
                if len(set(fs))!=len(fs):raise ValueError('degenerate face')
                faces.append(tuple(fs));corners.append(tuple(ts))
            elif t[0] not in ('vn','o','g','s','usemtl','mtllib'):
                raise ValueError('unsupported OBJ record: '+t[0])
    v=np.asarray(vertices,dtype=np.float64); t=np.asarray(uv,dtype=np.float64)
    if (v.ndim!=2 or v.shape[1:]!=(3,) or t.ndim!=2 or t.shape[1:]!=(2,)
            or not faces or not np.isfinite(v).all() or not np.isfinite(t).all()):
        raise ValueError('invalid OBJ arrays')
    return dict(vertices=v,faces=faces,corner_uv=[t[list(i)] for i in corners])


def _key(f):
    # Sort cyclic rotations in both orientations, not unordered vertex sets:
    # quadrilateral diagonal/order changes must not compare equal.
    return min(tuple(a[i:]+a[:i]) for a in (f,f[::-1]) for i in range(len(f)))


def audit(reference,candidate,*,candidate_to_reference=None,uv_atol=1e-6):
    """Compare local template and candidate, not an automatic identity solver.

    A supplied full bijection must be independently established; otherwise
    compare raw control-point indices as a hypothesis. Polygon cycles are
    preserved, and all UV values compared per corresponding corner, no
    wrapping/flipping or inferred triangulation. Compatibility never grants rig.
    """
    nv=len(reference['vertices']); nc=len(candidate['vertices'])
    if not np.isfinite(uv_atol) or not 0<=uv_atol<=1e-4:raise ValueError('invalid UV tolerance')
    if nv!=nc:raise ValueError('different control-point counts')
    if candidate_to_reference is None:ids=np.arange(nv)
    else:
        ids=np.asarray(candidate_to_reference)
        if ids.shape!=(nv,) or ids.dtype.kind not in 'iu' or not np.array_equal(np.sort(ids),np.arange(nv)):
            raise ValueError('explicit vertex mapping must be a bijection')
    rf=reference['faces']; cf=[tuple(int(ids[i]) for i in f) for f in candidate['faces']]
    if len(rf)!=len(cf):raise ValueError('different polygon counts')
    lookup={}
    for i,f in enumerate(rf):
        key=_key(f)
        if key in lookup:raise ValueError('duplicate reference polygon')
        lookup[key]=i
    seen=set(); winding=0; mismatches=0; maxerr=0.; face_map=[]; corner_map=[]
    for j,f in enumerate(cf):
        key=_key(f)
        if key not in lookup or key in seen:raise ValueError('different or duplicate polygon cycle')
        seen.add(key);i=lookup[key];r=rf[i]
        ci=[r.index(k) for k in f]
        reversed_order=(ci[1]-ci[0])%len(f)!=1
        winding+=int(reversed_order)
        a=np.asarray(reference['corner_uv'][i])[ci]
        b=np.asarray(candidate['corner_uv'][j])
        err=np.abs(a-b)
        maxerr=max(maxerr,float(err.max()))
        mismatches+=int((err.max(axis=1)>uv_atol).sum())
        face_map.append(i);corner_map.append(ci)
    # Reuse canonical topology's stricter UV triangle validation if already
    # triangular. Do not triangulate a quad mesh or guess its diagonal.
    triangular=all(len(f)==3 for f in rf)
    tri_report=None
    if triangular:
        tri_report=match(np.asarray(rf),np.asarray(reference['corner_uv']),
                         np.asarray(cf),vertex_count=nv)['report']
    return dict(schema='sharp2.template_uv_audit/1',
                status='index_hypothesis_match' if candidate_to_reference is None else 'declared_mapping_match',
                control_points=nv,polygons=len(rf),triangular=triangular,
                reversed_polygons=winding,uv_mismatch_corners=mismatches,max_abs_uv_error=maxerr,
                uv_atol=uv_atol,uv_values_match=mismatches==0,
                face_cycle_match=True,face_map=face_map,corner_map=corner_map,
                triangle_diagnostic=tri_report,
                anatomical_binding_qualified=False,rig_qualified=False,
                geometry_published=False,F_ready=False)


def _sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('audit');a.add_argument('--reference',required=True);a.add_argument('--candidate',required=True)
    a.add_argument('--vertex-map');a.add_argument('--output',required=True)
    a=sub.add_parser('prepare');a.add_argument('--input',required=True,help='trusted head NPZ points,normals')
    a.add_argument('--rotation',required=True,help='JSON file with explicit 3x3 proper rotation')
    a.add_argument('--output',required=True,help='new NPZ including reversible normalization')
    z=p.parse_args()
    if z.command=='audit':
        paths=[Path(z.reference),Path(z.candidate)]
        if z.vertex_map:paths.append(Path(z.vertex_map))
        hashes=[_sha(x) for x in paths]
        ids=np.load(z.vertex_map,allow_pickle=False) if z.vertex_map else None
        r=audit(read_obj(paths[0]),read_obj(paths[1]),candidate_to_reference=ids)
        if hashes!=[_sha(x) for x in paths]:raise ValueError('source changed')
        r['input_sha256']=dict(zip(('reference','candidate','vertex_map'),hashes))
        with Path(z.output).open('x',encoding='utf-8') as f:json.dump(r,f,indent=2,allow_nan=False)
    else:
        hashes=[_sha(z.input),_sha(z.rotation)]
        with np.load(z.input,allow_pickle=False) as a:
            r=prepare(a['points'],a['normals'],json.loads(Path(z.rotation).read_text(encoding='utf-8')))
        if hashes!=[_sha(z.input),_sha(z.rotation)]:raise ValueError('source changed')
        with Path(z.output).open('xb') as f:
            np.savez_compressed(f,**r,source_sha256=hashes[0],rotation_sha256=hashes[1])
    print('diagnostic only; no anatomical or rig qualification')


if __name__=='__main__':main()
