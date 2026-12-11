"""Versioned, portable manifest for accepted native SHARP SH0 assets.
No renderer or torch dependency. IDs are local to this exported revision.
"""
import argparse
import json
import math
import re
import uuid
from pathlib import Path
import numpy as np
from metric_integrity import digest
from ply_audit import audit
from transaction_runner import atomic_report

SCHEMA = 'stablesplat.asset/1'
CONVENTIONS = dict(coordinates='RDF', units='metres', scale_status='estimated_or_user_scaled',
                   quaternion='wxyz', scale_encoding='log_e', opacity_encoding='logit',
                   sh_degree=0, dc_color_space='srgb', pixel_centers='half_integer')


def _member(root, name):
    # Flat, portable filenames only; no path traversal, URLs or alternate streams.
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or name.endswith('.'):
        raise ValueError('invalid asset member name')
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]}:
        raise ValueError('invalid asset member name')
    p = root / name
    if p.is_symlink() or not p.is_file():
        raise ValueError('missing or unsafe asset member')
    return p


def _descriptor(path):
    return dict(file=path.name, bytes=path.stat().st_size, sha256=digest(path))


def _verify_member(root, row):
    if not isinstance(row, dict) or set(row) != {'file','bytes','sha256'}:
        raise ValueError('invalid member descriptor')
    p = _member(root, row['file'])
    if type(row['bytes']) is not int or row['bytes'] <= 0 or p.stat().st_size != row['bytes'] or digest(p) != row['sha256']:
        raise ValueError('asset member size or digest mismatch')
    return p


def _ids(ids, count):
    a = np.asarray(ids)
    if a.shape != (count,) or a.dtype.kind not in 'iu' or np.any(a < 0) or np.unique(a).size != count:
        raise ValueError('invalid Gaussian IDs')
    return a.astype('<u8', copy=False)


def _camera(focal, width, height):
    if type(width) is not int or type(height) is not int or min(width,height)<=0 or isinstance(focal,bool) or not isinstance(focal,(int,float)) or not math.isfinite(focal) or focal<=0:
        raise ValueError('invalid camera')
    return dict(width=width,height=height,focal_px=float(focal))


def _inspect(ply, camera):
    from enhanced_ply import inspect
    v, _ = inspect(ply,camera['focal_px'],camera['width'],camera['height'])
    r = audit(ply)
    if r['status'] != 'passed' or r['nonunit_quaternion'] or r['nonpositive_z']:
        raise ValueError('invalid native geometry')
    return len(v)


def _validate_normals(path, ids, ply_sha):
    # Existing optional surface-evidence artifact; unknown samples remain NaN.
    with np.load(path,allow_pickle=False) as n:
        if (n['schema_version'].item()!=1 or n['ply_sha256'].item()!=ply_sha or
            n['normal_convention'].item()!='camera_xyz_right_down_forward' or
            not np.array_equal(n['ids'],ids)):
            raise ValueError('normal artifact identity mismatch')
        valid=n['surface_observation_valid']
        if valid.shape!=ids.shape or valid.dtype.kind!='b':
            raise ValueError('invalid normal validity mask')
        for k in ('normal_geometry_camera','normal_depth_camera','normal_external_camera','normal_geometry_local','normal_depth_local','normal_external_local'):
            a=n[k]
            if a.shape!=(len(ids),3) or a.dtype.kind!='f' or np.isinf(a).any():
                raise ValueError('invalid normal array')


def _unique_pairs(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate manifest key')
        result[key]=value
    return result


def validate(manifest):
    """Return verified manifest, never infer missing conventions or row identities."""
    manifest=Path(manifest)
    if manifest.is_symlink() or manifest.stat().st_size>65536:
        raise ValueError('unsafe asset manifest')
    m=json.loads(manifest.read_text(encoding='utf-8'),object_pairs_hook=_unique_pairs)
    return _validate_data(m,manifest.parent)


def _validate_data(m,root):
    required={'schema','asset_id','identity_scope','conventions','camera','count','geometry','ids','source_sha256'}
    if not isinstance(m,dict) or not required<=m.keys() or set(m)-required-{'normals'} or m['schema']!=SCHEMA or m['conventions']!=CONVENTIONS or m['identity_scope']!='asset_revision':
        raise ValueError('unsupported asset contract')
    if str(uuid.UUID(m['asset_id']))!=m['asset_id'] or not re.fullmatch('[0-9a-f]{64}',m['source_sha256']):
        raise ValueError('invalid asset identity')
    if type(m['count']) is not int or m['count']<=0:raise ValueError('invalid asset count')
    camera=m['camera']
    if not isinstance(camera,dict) or set(camera)!={'focal_px','width','height'}:raise ValueError('invalid camera schema')
    c=_camera(camera['focal_px'],camera['width'],camera['height'])
    p=_verify_member(root,m['geometry']); i=_verify_member(root,m['ids'])
    if p.suffix!='.ply' or i.suffix!='.bin' or i.stat().st_size!=8*m['count'] or _inspect(p,c)!=m['count']:
        raise ValueError('asset count or format mismatch')
    ids=_ids(np.fromfile(i,dtype='<u8'),m['count'])
    if 'normals' in m:
        n=_verify_member(root,m['normals'])
        if n.suffix!='.npz':raise ValueError('invalid normal format')
        _validate_normals(n,ids,m['geometry']['sha256'])
    return m


def publish(ply, ids, *, focal, width, height, source_sha256, normals=None):
    """Publish alongside an immutable accepted PLY; no second geometry copy.

    Call only from the exclusive owner of a newly created output directory.
    The manifest is the final publication marker; no partial manifest on error.
    """
    ply=Path(ply)
    if ply.is_symlink():raise ValueError('unsafe geometry symlink')
    ply=ply.resolve(); root=ply.parent
    c=_camera(focal,width,height); count=_inspect(ply,c); a=_ids(ids,count)
    manifest=ply.with_suffix('.asset.json'); id_path=ply.with_suffix('.ids.bin')
    if manifest.exists() or id_path.exists():raise FileExistsError('asset already exists')
    if not isinstance(source_sha256,str) or not re.fullmatch('[0-9a-f]{64}',source_sha256):raise ValueError('invalid source digest')
    g=_descriptor(ply)
    m=dict(schema=SCHEMA,asset_id=str(uuid.uuid4()),identity_scope='asset_revision',conventions=CONVENTIONS,camera=c,count=count,geometry=g,source_sha256=source_sha256)
    if normals is not None:
        n=Path(normals)
        if n.is_symlink():raise ValueError('unsafe normal symlink')
        n=n.resolve()
        if n.parent!=root:raise ValueError('normal artifact must be adjacent')
        _validate_normals(n,a,g['sha256']); m['normals']=_descriptor(n)
    with id_path.open('xb') as f:
        try:a.tofile(f)
        except BaseException:
            f.close();id_path.unlink(missing_ok=True);raise
    try:
        m['ids']=_descriptor(id_path)
        _validate_data(m,root)
        atomic_report(manifest,m)
    except BaseException:
        manifest.unlink(missing_ok=True);id_path.unlink(missing_ok=True);raise
    return manifest


def remap_ids(ids, packed_to_source):
    """Full permutation only. LOD/compaction require a different explicit contract."""
    ids=np.asarray(ids); a=_ids(ids,len(ids)); p=np.asarray(packed_to_source)
    if p.shape!=a.shape or p.dtype.kind not in 'iu' or np.any(p<0) or np.any(p>=len(a)) or np.unique(p).size!=len(a):
        raise ValueError('invalid packed-to-source permutation')
    return a[p.astype(np.intp)]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('manifest',type=Path)
    a=p.parse_args();print(json.dumps(validate(a.manifest),indent=2,allow_nan=False))

if __name__=='__main__':main()
