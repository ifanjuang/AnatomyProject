"""UV1 contract (gate G-UV): a versioned description of a canonical template's topology and face-corner UVs,
plus exact surface<->UV bindings and an audit (CPU, no fitting, no inference, no third-party asset).

A passing audit proves COMBINATORIAL/UV consistency only (valid corners, no overlapping charts at the audit
resolution, bijective face<->UV lookups). It never proves anatomical fit, visibility or texture validity:
`validated` and the four project flags stay false. UV1 is shared only between meshes with the same family,
template id, LOD, topology digest and UV digest. UV0 is never touched.
"""
import hashlib
import json
import struct
from pathlib import Path

import numpy as np

from canonical_topology import _faces

SCHEMA = 'sharp2.uv1_contract/1'
FLAGS = ('metric_validated', 'independent_view_validated', 'geometry_published', 'F_ready')
FAMILIES = ('mhr', 'flame', 'smplx', 'metahuman', 'topos')
MAX_AUDIT_PIXELS = 4_194_304
V_ORIGINS = ('top', 'bottom')
CONVENTIONS = Path(__file__).resolve().parent / 'uv1-template-conventions.json'


def _uv_digest(uv):
    a = np.ascontiguousarray(uv, dtype='<f8')
    return hashlib.sha256(b'uv1-corner-uv' + struct.pack('<Q', len(a)) + a.tobytes()).hexdigest()


def _topo_digest(faces, count):
    h = hashlib.sha256(b'uv1-topology' + struct.pack('<QQ', count, len(faces)))
    h.update(np.ascontiguousarray(faces, dtype='<i8').tobytes())
    return h.hexdigest()


def _signed_area(uv):
    a, b, c = uv[:, 0], uv[:, 1], uv[:, 2]
    return 0.5 * ((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))


def make_template(family, template_id, lod, vertex_count, faces, corner_uv, *, tile=(0, 0), revision=1, v_origin=None):
    """Validate and describe a template. Returns dict(info=<json-safe>, faces=, corner_uv=)."""
    if family not in FAMILIES:
        raise ValueError(f'unknown template family {family!r}')
    if not isinstance(template_id, str) or not template_id or not isinstance(lod, int) or lod < 0 \
            or not isinstance(revision, int) or revision < 1:
        raise ValueError('invalid template identity')
    if len(tile) != 2 or any(type(x) is not int or x < 0 for x in tile) or tile[0] > 9:
        raise ValueError('invalid UDIM tile')
    if v_origin is not None and v_origin not in V_ORIGINS:
        raise ValueError("v_origin must be 'top', 'bottom' or None (undeclared)")
    f, _ = _faces(faces, vertex_count)
    uv = np.asarray(corner_uv, dtype=np.float64)
    if uv.shape != (len(f), 3, 2) or not np.isfinite(uv).all():
        raise ValueError('corner_uv must be finite (F,3,2)')
    lo = np.asarray(tile, dtype=np.float64)
    if (uv < lo - 1e-9).any() or (uv > lo + 1 + 1e-9).any():
        raise ValueError('corner UV outside its declared tile; explicit chart split required')
    area = _signed_area(uv)
    if (np.abs(area) < 1e-14).any():
        raise ValueError('degenerate UV triangle')
    # a vertex with several distinct UV positions lies on a seam
    seam_vertices = 0
    order = np.argsort(f.reshape(-1), kind='stable'); vid = f.reshape(-1)[order]; puv = uv.reshape(-1, 2)[order]
    start = np.r_[0, np.flatnonzero(np.diff(vid)) + 1, len(vid)]
    for s, e in zip(start[:-1], start[1:]):
        if e - s > 1 and (np.ptp(puv[s:e], axis=0) > 1e-12).any():
            seam_vertices += 1
    flipped = int(min((area > 0).sum(), (area < 0).sum()))
    info = dict(schema=SCHEMA, family=family, template_id=template_id, lod=lod, revision=revision, tile=list(tile),
                vertex_count=int(vertex_count), face_count=int(len(f)),
                topology_sha256=_topo_digest(f, vertex_count), uv_sha256=_uv_digest(uv),
                seam_vertices=seam_vertices, uv_orientation_minority_faces=flipped, v_origin=v_origin,
                validated=False, anatomically_qualified=False, **{k: False for k in FLAGS},
                note='Combinatorial/UV description only. Not a fit, not a visibility or texture validation.')
    return dict(info=info, faces=f, corner_uv=uv, tile=tuple(tile))


def compatible(a, b):
    """UV1 can be shared only between identical family, template id, LOD, topology and UV."""
    why = [k for k in ('family', 'template_id', 'lod', 'topology_sha256', 'uv_sha256', 'tile') if a[k] != b[k]]
    return dict(compatible=not why, differing=why)


def owner_map(template, size=512):
    """Rasterise the chart: face owner per texel (-1 none), number of strictly covering faces, barycentrics."""
    h = w = int(size)
    if h < 8 or h * w > MAX_AUDIT_PIXELS:
        raise ValueError('invalid audit size')
    uv = template['corner_uv']; t = np.asarray(template['tile'], dtype=np.float64)
    owner = np.full((h, w), -1, np.int32); count = np.zeros((h, w), np.int16)
    for i, c in enumerate(uv):
        p = (c - t) * [w, h] - .5
        a, b, d = p; ab = b - a; ad = d - a; det = ab[0] * ad[1] - ab[1] * ad[0]
        x0, y0 = np.maximum(np.ceil(p.min(0)), 0).astype(int); x1, y1 = np.minimum(np.floor(p.max(0)) + 1, [w, h]).astype(int)
        if x1 <= x0 or y1 <= y0:
            continue
        yy, xx = np.ogrid[y0:y1, x0:x1]; dx = xx - a[0]; dy = yy - a[1]
        u = (dx * ad[1] - dy * ad[0]) / det; v = (ab[0] * dy - ab[1] * dx) / det
        inside = (u > 1e-9) & (v > 1e-9) & (1 - u - v > 1e-9)
        count[y0:y1, x0:x1] += inside; sub = owner[y0:y1, x0:x1]; sub[inside & (sub < 0)] = i
    return dict(owner=owner, count=count)


def audit(template, size=512):
    """Chart audit: overlap and coverage at the given resolution. Overlap means two faces cover one texel."""
    m = owner_map(template, size)
    covered = int((m['count'] >= 1).sum()); overlap = int((m['count'] >= 2).sum())
    return dict(size=int(size), covered_texels=covered, overlapping_texels=overlap, uv_overlap_free=overlap == 0,
                face_count=int(len(template['faces'])), seam_vertices=template['info']['seam_vertices'],
                validated=False, **{k: False for k in FLAGS})


def bind(template, face_ids, bary):
    """UV position of explicit (face, barycentric) surface points; never assigns a face."""
    fid = np.asarray(face_ids); b = np.asarray(bary, dtype=np.float64)
    if fid.ndim != 1 or b.shape != (len(fid), 3) or not np.isfinite(b).all() or (b < 0).any() or (b > 1).any() \
            or not np.allclose(b.sum(1), 1, atol=1e-9) or fid.dtype.kind not in 'iu' or (fid < 0).any() \
            or (fid >= len(template['faces'])).any():
        raise ValueError('invalid binding input')
    return np.einsum('ni,nij->nj', b, template['corner_uv'][fid])


def unbind(template, uv, owners=None, tol=1e-9):
    """Face and barycentrics of UV points via the chart raster; status 'ok' | 'outside' | 'unresolved'.
    A point is never snapped, wrapped or moved across a seam: if the raster face does not contain it exactly
    (within tol) the status is 'unresolved'."""
    q = np.asarray(uv, dtype=np.float64)
    if q.ndim != 2 or q.shape[1] != 2 or not np.isfinite(q).all():
        raise ValueError('invalid uv points')
    m = owners if owners is not None else owner_map(template, 512)
    h, w = m['owner'].shape; t = np.asarray(template['tile'], dtype=np.float64)
    px = np.floor((q - t) * [w, h]).astype(int)
    inb = (px[:, 0] >= 0) & (px[:, 0] < w) & (px[:, 1] >= 0) & (px[:, 1] < h)
    face = np.full(len(q), -1, np.int64); bary = np.full((len(q), 3), np.nan); status = np.array(['outside'] * len(q), dtype=object)
    idx = np.flatnonzero(inb)
    own = m['owner'][px[idx, 1], px[idx, 0]]; cnt = m['count'][px[idx, 1], px[idx, 0]]
    for k, o, c in zip(idx, own, cnt):
        if o < 0 or c != 1:
            status[k] = 'unresolved'
            continue
        a, b, d = template['corner_uv'][o]; ab = b - a; ad = d - a; det = ab[0] * ad[1] - ab[1] * ad[0]
        dx, dy = q[k] - a
        u = (dx * ad[1] - dy * ad[0]) / det; v = (ab[0] * dy - ab[1] * dx) / det
        bb = np.array([1 - u - v, u, v])
        if (bb < -tol).any():
            status[k] = 'unresolved'
            continue
        face[k] = o; bary[k] = bb; status[k] = 'ok'
    return dict(face=face, bary=bary, status=status)


def checkerboard_roundtrip(template, points_per_face=2, seed=0, size=512, squares=16):
    """Bind random interior surface points to UV, read a UV checkerboard there, unbind, compare.
    Interior = barycentrics >= 0.1, so seam and edge ambiguity is excluded on purpose and reported separately."""
    rng = np.random.default_rng(seed); n = len(template['faces']) * points_per_face
    fid = np.repeat(np.arange(len(template['faces'])), points_per_face)
    r = rng.dirichlet([4, 4, 4], size=n); r = np.clip(r, .1, None); r /= r.sum(1, keepdims=True)
    uv = bind(template, fid, r); t = np.asarray(template['tile'], dtype=np.float64)
    board = lambda p: (np.floor((p[:, 0] - t[0]) * squares).astype(int) + np.floor((p[:, 1] - t[1]) * squares).astype(int)) % 2
    back = unbind(template, uv, owner_map(template, size))
    ok = back['status'] == 'ok'
    same_face = ok & (back['face'] == fid)
    err = float(np.nanmax(np.abs(back['bary'][same_face] - r[same_face]))) if same_face.any() else None
    uv2 = bind(template, back['face'][same_face], back['bary'][same_face]) if same_face.any() else np.zeros((0, 2))
    return dict(points=int(n), resolved=int(ok.sum()), same_face=int(same_face.sum()),
                unresolved=int((back['status'] == 'unresolved').sum()), outside=int((back['status'] == 'outside').sum()),
                max_barycentric_error=err, checkerboard_agrees=bool((board(uv2) == board(uv[same_face])).all()) if same_face.any() else None,
                validated=False, **{k: False for k in FLAGS})


def lookup_v_origin(info, path=None):
    """Qualified V origin of a template from the measured conventions file, matched on family, LOD,
    topology digest and UV digest together. None when the template is not listed: never guessed."""
    data = json.loads(Path(path or CONVENTIONS).read_text(encoding='utf-8'))
    for row in data['templates']:
        if all(row[k] == info[k] for k in ('family', 'lod', 'topology_sha256', 'uv_sha256')):
            return row['v_origin']
    return None


def to_bake_uv(corner_uv, v_origin, tile=(0, 0)):
    """Corner UVs in the convention `observed_uv_bake` expects (V grows UP, atlas rows run top-down).
    A 'top' origin is flipped inside its tile; 'bottom' is returned unchanged; an undeclared origin is refused."""
    if v_origin not in V_ORIGINS:
        raise ValueError('declare the V origin (top or bottom) before baking; it is never guessed')
    uv = np.array(corner_uv, dtype=np.float64, copy=True)
    if v_origin == 'top':
        uv[..., 1] = 2 * tile[1] + 1 - uv[..., 1]
    return uv
