"""Same-control-point topology/face-corner UV diagnostic.

This is NOT a correspondence solver between different human meshes. The caller
must establish that control-point IDs have identical anatomical meaning from a
pinned, licensed reference. A successful face match proves combinatorial
compatibility only, not anatomical fit, visibility or texture validity.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import numpy as np

MAX_VERTICES = 2_000_000
MAX_FACES = 4_000_000


def _faces(faces, count):
    a = np.asarray(faces)
    if (type(count) is not int or not 3 <= count <= MAX_VERTICES or
            a.ndim != 2 or a.shape[1:] != (3,) or not 1 <= len(a) <= MAX_FACES or
            a.dtype.kind not in 'iu' or a.min() < 0 or a.max() >= count):
        raise ValueError('invalid control-point topology')
    a = np.ascontiguousarray(a, dtype='<i8')
    keys = np.sort(a, axis=1)
    if np.any(keys[:, 1:] == keys[:, :-1]):
        raise ValueError('degenerate control-point triangle')
    return a, keys


def _digest(a, count, label):
    h = hashlib.sha256(label + struct.pack('<QQ', count, len(a)))
    h.update(np.ascontiguousarray(a, dtype='<i8').tobytes())
    return h.hexdigest()


def match(reference_faces, reference_corner_uv, posed_faces, *, vertex_count,
          max_uv_condition=1e6):
    """Reindex canonical face-corner UVs into the posed face/corner order.

    Both inputs MUST already use the same control-point identity namespace.
    Reversed winding is reported, not silently corrected in the posed geometry.
    UVs are copied exactly in float64, including distinct seam corners and UDIM
    coordinates. Ambiguous face keys, missing faces and invalid UV triangles
    fail closed. No interpolation, UV unwrap, or nearest-neighbor guessing.
    """
    ref, rkey = _faces(reference_faces, vertex_count)
    posed, pkey = _faces(posed_faces, vertex_count)
    uv = np.asarray(reference_corner_uv, dtype=np.float64)
    if (uv.shape != (len(ref), 3, 2) or not np.isfinite(uv).all() or
            not np.isfinite(max_uv_condition) or max_uv_condition < 1):
        raise ValueError('invalid face-corner UVs')
    mat = np.stack((uv[:, 1]-uv[:, 0], uv[:, 2]-uv[:, 0]), axis=-1)
    s = np.linalg.svd(mat, compute_uv=False)
    if (np.any(s[:, 0] <= 0) or np.any(s[:, 1] <= s[:, 0]/max_uv_condition)):
        raise ValueError('degenerate or ill-conditioned UV triangle')
    if len(ref) != len(posed):
        raise ValueError('different face counts; external correspondence required')
    def order(k):
        return np.lexsort((k[:, 2], k[:, 1], k[:, 0]))
    ri, pi = order(rkey), order(pkey)
    if np.any(np.all(rkey[ri][1:] == rkey[ri][:-1], axis=1)) or np.any(np.all(pkey[pi][1:] == pkey[pi][:-1], axis=1)):
        raise ValueError('ambiguous duplicate triangle')
    if not np.array_equal(rkey[ri], pkey[pi]):
        raise ValueError('different control-point faces; external correspondence required')
    face = np.empty(len(posed), dtype=np.int64)
    face[pi] = ri
    corners = (posed[:, :, None] == ref[face, None, :]).argmax(axis=2)
    winding = np.where((corners[:, 1]-corners[:, 0]) % 3 == 1, 1, -1).astype(np.int8)
    return dict(reference_face=face, reference_corner=corners.astype(np.int8),
                corner_uv=uv[face[:, None], corners], winding=winding,
                report=dict(schema='sharp2.canonical_topology/1', status='combinatorial_match_only',
                    vertex_count=vertex_count, face_count=len(ref),
                    reversed_winding=int(np.count_nonzero(winding < 0)),
                    reference_topology_sha256=_digest(ref, vertex_count, b'ordered-faces-v1'),
                    posed_topology_sha256=_digest(posed, vertex_count, b'ordered-faces-v1'),
                    common_face_set_sha256=_digest(rkey[ri], vertex_count, b'face-set-v1'),
                    reference_uv_sha256=hashlib.sha256(np.ascontiguousarray(uv,dtype='<f8').tobytes()).hexdigest(),
                    anatomical_binding_qualified=False, visibility_qualified=False,
                    geometry_published=False))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('reference', type=Path, help='trusted NPZ: faces, corner_uv, vertex_count')
    p.add_argument('posed', type=Path, help='trusted NPZ: faces, vertices in the SAME known control-point ID order')
    p.add_argument('--output', type=Path, required=True, help='new diagnostic NPZ, not an activated UV1 binding')
    a = p.parse_args()
    if a.output.suffix.lower() != '.npz':
        raise ValueError('output must be .npz')
    with np.load(a.reference, allow_pickle=False) as r, np.load(a.posed, allow_pickle=False) as m:
        n = r['vertex_count']
        v = m['vertices']
        if n.ndim != 0 or n.dtype.kind not in 'iu' or v.shape != (int(n), 3) or not np.isfinite(v).all():
            raise ValueError('invalid reference/posed control-point count')
        result = match(r['faces'], r['corner_uv'], m['faces'], vertex_count=int(n))
    report = result.pop('report')
    with a.output.open('xb') as f:
        np.savez_compressed(f, **result, report_json=np.asarray(json.dumps(report, allow_nan=False)))
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
