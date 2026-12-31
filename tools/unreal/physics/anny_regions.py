"""Reproduce local shell trials from anny_corps NPZ exports, without ML imports."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from mesh_qualification import qualify_rest
from regional_shell import shell, ShellRejected

TOPOLOGY = '72a1d21fc87e04b194835769265008a4bcac5fdb5a1b1be4846d850960c5bca1'
REGIONS = {'arm': (20019, .045), 'glute': (21076, .055), 'chest': (16247, .05)}
THICKNESSES = ([1, 5, 8], [1, 3, 4], [.5, 1, 1.5])


def load_body(path):
    with np.load(path, allow_pickle=False) as data:
        v, t, uv = data['V'], data['T'], data['UVt']
    if t.dtype.kind not in 'iu' or hashlib.sha256(t.astype('<i8').tobytes()).hexdigest() != TOPOLOGY:
        raise ValueError('Unsupported Anny topology')
    if v.shape != (13718, 3) or uv.shape != (27420, 3, 2) or not np.isfinite(v).all() or not np.isfinite(uv).all():
        raise ValueError('Invalid Anny geometry or UV')
    return dict(vertices=v, faces=t, corner_uv=uv)


def connected_patch(body, seed, radius):
    """Edge-connected component within a centroid ball on the reference body."""
    t = body['faces']
    centers = body['vertices'][t].mean(axis=1)
    candidates = np.flatnonzero(np.linalg.norm(centers-centers[seed], axis=1) < radius)
    edges = {}
    for i in candidates:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            edges.setdefault(tuple(sorted(t[i, [a, b]])), []).append(int(i))
    found, pending = {seed}, [seed]
    while pending:
        i = pending.pop()
        for a, b in ((0, 1), (1, 2), (2, 0)):
            for j in edges[tuple(sorted(t[i, [a, b]]))]:
                if j not in found:
                    found.add(j)
                    pending.append(j)
    return sorted(found)


def run(paths, out):
    bodies = [load_body(p) for p in paths]
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    selections = {name: connected_patch(bodies[0], *spec) for name, spec in REGIONS.items()}
    for name, ids in selections.items():
        for model, (path, body) in enumerate(zip(paths, bodies), 1):
            for h in THICKNESSES:
                row = dict(region=name, model=model, faces=len(ids), thickness_mm=h,
                           source_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
                try:
                    data = shell(body, ids, h)
                    row['quality'] = qualify_rest(data['rest'], data['tets'])
                    row['status'] = 'accepted_local'
                    np.savez_compressed(out/f'{name}-{model}-{"_".join(map(str,h))}.npz',
                                        **data, provenance='inferred', frame='RH_Y_UP_m')
                except ShellRejected as exc:
                    row.update(status='rejected', quality=exc.report)
                rows.append(row)
    report = dict(topology_sha256=TOPOLOGY, selections=selections, trials=rows, qualified=False)
    (out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('bodies', type=Path, nargs='+')
    args = p.parse_args()
    run(args.bodies, args.out)
