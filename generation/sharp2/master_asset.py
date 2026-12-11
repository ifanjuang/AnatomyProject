"""Sharp2 master manifest v1. Wrap the validated SPTEX001 export without changing it.
Only observed photo UV is active; anatomical and atlas bindings are not inferred.
"""
import argparse
import json
from pathlib import Path
import tempfile
import math
from export_ue_texture import export, HEADER, MAGIC, MAX_BYTES, MAX_ROWS, MAX_PIXELS
from metric_integrity import digest

SCHEMA = 'sharp2.master/1'
PAYLOAD = ('surface.ply', 'texture.sptx', 'texture.json')
MAX_JSON = 65536


def _pairs(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate JSON key')
        out[key] = value
    return out


def _json(path):
    if not path.is_file() or path.is_symlink() or path.stat().st_size > MAX_JSON:
        raise ValueError('invalid manifest path or size')
    def bad(_):
        raise ValueError('nonfinite JSON')
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_pairs, parse_constant=bad)


def describe(root):
    """Derive a deterministic descriptor from a previously qualified runtime export.

    Structural/identity checks, not a second rasterizer or a signature check.
    No user-provided resource paths are followed.
    """
    root = Path(root)
    runtime = root / 'runtime'
    if runtime.is_symlink() or not runtime.is_dir():
        raise ValueError('invalid runtime directory')
    for name in PAYLOAD:
        p = runtime / name
        if p.is_symlink() or not p.is_file():
            raise ValueError('missing or linked payload')
    meta = _json(runtime / 'texture.json')
    if (meta.get('schema') != 'sharp2.sptx/1' or meta.get('status') != 'diagnostic_complete'
            or meta.get('background_gaussians_added') != 0 or meta.get('geometry_published') is not False
            or meta.get('renderer_qualified') is not False):
        raise ValueError('expected subject-only diagnostic exchange')
    p = runtime / 'texture.sptx'
    size = p.stat().st_size
    if not HEADER.size <= size <= MAX_BYTES:
        raise ValueError('invalid exchange size')
    with p.open('rb') as f:
        h = HEADER.unpack(f.read(HEADER.size))
    magic, ver, hb, n, ph, pw, gh, gw, flags, sha, *K = h
    if (magic != MAGIC or ver != 1 or hb != HEADER.size or not 1 <= n <= MAX_ROWS
            or not all(1 <= d <= 16384 for d in (ph,pw,gh,gw))
            or max(ph*pw, gh*gw) > MAX_PIXELS or flags not in (0,1)
            or size != hb + n*64 + 4*ph*pw + (4+12*flags)*gh*gw):
        raise ValueError('invalid SPTEX header')
    for k in (K[:9],K[9:]):
        if not all(map(math.isfinite,k)) or k[0]<=0 or k[4]<=0 or (k[3],k[6],k[7],k[8])!=(0,0,0,1):
            raise ValueError('invalid camera matrix')
    # Exporter already validated PLY geometry; independently re-read its row count.
    from ply_audit import read_vertices, REQUIRED
    v, info = read_vertices(runtime / 'surface.ply', mmap=True)
    if (len(v) != n or info['format'] != 'binary_little_endian'
            or not info.get('exact_length_checked') or tuple(v.dtype.names) != tuple(REQUIRED)):
        raise ValueError('PLY row count or format mismatch')
    del v
    files = {f'runtime/{name}': {'sha256':digest(runtime/name), 'bytes':(runtime/name).stat().st_size} for name in PAYLOAD}
    ps = files['runtime/surface.ply']['sha256']
    ts = files['runtime/texture.sptx']['sha256']
    if (ps != sha.hex() or meta.get('files') != {'surface.ply':ps,'texture.sptx':ts}
            or meta.get('rows') != n or meta.get('photo_hw') != [ph,pw]
            or meta.get('geometry_hw') != [gh,gw] or meta.get('normals') is not bool(flags)
            or meta.get('bytes') != size):
        raise ValueError('runtime identity mismatch')
    return {
        'schema': SCHEMA, 'status':'diagnostic_complete',
        'asset_id': f'sha256:{ts}',
        'geometry': {'resource':'runtime/surface.ply','rows':n,'sha256':ps,
                     'identity_scope':'exact_ply_revision','row_index_base':0,
                     'coordinate_frame':'source_camera_x_right_y_down_z_forward',
                     'units':'source_depth_units_not_metric_certified'},
        'uv_sets': {
            'UV0': {'kind':'photographic_projective','status':'available','source_id':'photo0',
                    'resource':'runtime/texture.sptx','convention':'top_left_pixel_center_plus_half_normalized'},
            'UV1': {'kind':'canonical_anatomical','status':'not_bound'},
            'UV2': {'kind':'subject_atlas','status':'not_built'}},
        'photographs': [{'id':'photo0','hw':[ph,pw],'K':K[:9],
                         'rgb':'native_srgb_subject_support_only','alpha':'binary_texture_support_not_opacity'}],
        'surface_evidence': {'hw':[gh,gw],'K':K[9:],'depth':'camera_z',
                            'normals':'signed_camera_xyz' if flags else 'absent'},
        'runtime': {'encoding':'SPTEX001','resource':'runtime/texture.sptx',
                    'mapping':'actual_packed_to_source_required','fallback':'runtime/surface.ply',
                    'renderer_qualified':False},
        'policy': {'scope':'subject_only_diagnostic','background_gaussians_added':0,
                   'full_sharp_composite':False,'canonical_binding_qualified':False,
                   'geometry_published':False},
        'files': files,
    }


def verify(root):
    root = Path(root).resolve(strict=True)
    stored = _json(root/'master.json')
    actual = describe(root)
    if stored != actual:
        raise ValueError('master manifest does not match payload')
    return actual


def build(source, output):
    source=Path(source).resolve(strict=True); out=Path(output).resolve()
    if out.exists() or out.is_relative_to(source):
        raise ValueError('new directory outside input required')
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.master-',dir=out.parent) as temp:
        stage=Path(temp)/'asset';stage.mkdir()
        export(source,stage/'runtime')
        report=describe(stage)
        (stage/'master.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        verify(stage)
        if out.exists():raise ValueError('output already exists')
        stage.rename(out)
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('build');a.add_argument('source');a.add_argument('output')
    a=sub.add_parser('verify');a.add_argument('asset')
    a=p.parse_args();print(json.dumps(build(a.source,a.output) if a.command=='build' else verify(a.asset),indent=2))
