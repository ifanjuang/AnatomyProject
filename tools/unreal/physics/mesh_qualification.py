"""Provider-neutral offline tetrahedral qualification in SI meters.

Does not repair, reorient, or mutate the supplied mesh. Element-local checks
do not establish global non-intersection or anatomical correctness.
"""
from collections import Counter
import numpy as np


def _nodes(value, name):
    x = np.asarray(value, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] != 3 or not len(x) or not np.isfinite(x).all():
        raise ValueError(f"Invalid {name} nodes")
    return x


def _elements(value, n):
    t = np.asarray(value)
    if (t.ndim != 2 or t.shape[1] != 4 or not len(t)
            or t.dtype.kind not in "iu" or np.any(t < 0) or np.any(t >= n)):
        raise ValueError("Invalid tetrahedral connectivity")
    return t.astype(np.int64, copy=False)


def _edges(vertices):
    return np.swapaxes(vertices[:, 1:] - vertices[:, :1], 1, 2)


def _topology(t):
    faces = {}
    seen = set()
    duplicates = repeated = nonmanifold = orientation_conflicts = 0
    for ids in t.tolist():
        key = tuple(sorted(ids))
        if len(set(ids)) != 4:
            repeated += 1
            continue
        if key in seen:
            duplicates += 1
        seen.add(key)
        for k in range(4):
            face = ids[:k] + ids[k+1:]
            parity = (k + sum(face[i] > face[j] for i in range(3)
                              for j in range(i+1, 3))) % 2
            faces.setdefault(tuple(sorted(face)), []).append(parity)
    counts = Counter(len(v) for v in faces.values())
    nonmanifold = sum(v for k, v in counts.items() if k > 2)
    orientation_conflicts = sum(len(v) == 2 and v[0] == v[1] for v in faces.values())
    return dict(duplicate_tets=duplicates, repeated_vertex_tets=repeated,
                nonmanifold_faces=nonmanifold, orientation_conflicts=orientation_conflicts,
                boundary_faces=counts[1], interior_faces=counts[2])


def _finite_float(value):
    return float(value) if np.isfinite(value) else None


def qualify_rest(nodes, tets, *, max_condition=1e4, min_mean_ratio=0.01):
    """Report quality without silently changing indices or repairing geometry.

    The mean ratio is 1 for an equilateral tet and approaches 0 for degeneracy.
    The condition threshold uses the same edge basis as binding_compiler.
    Thresholds are engineering policy, not validated biological criteria.
    """
    if not (np.isfinite(max_condition) and max_condition >= 1
            and np.isfinite(min_mean_ratio) and 0 < min_mean_ratio <= 1):
        raise ValueError("Invalid quality policy")
    x = _nodes(nodes, "rest")
    t = _elements(tets, len(x))
    topo = _topology(t)
    v = x[t]
    with np.errstate(over="ignore", invalid="ignore"):
        d = _edges(v)
        det = np.linalg.det(d)
        # 12 * (3 * |V|)^(2/3) / sum of the six squared edge lengths.
        edge2 = sum(np.sum((v[:, i] - v[:, j])**2, axis=1)
                    for i in range(4) for j in range(i+1, 4))
        ratio = np.divide(12 * (np.abs(det)/2)**(2/3), edge2,
                          out=np.zeros(len(t)), where=edge2 > 0)
    if not np.isfinite(d).all() or not np.isfinite(det).all() or not np.isfinite(ratio).all():
        raise ValueError("Nonfinite rest geometry metrics")
    with np.errstate(divide="ignore", invalid="ignore"):
        cond = np.linalg.cond(d)
    cond = np.where(np.isfinite(cond), cond, np.inf)
    rejected = (det <= 0) | (cond > max_condition) | (ratio < min_mean_ratio)
    bad_topology = any(topo[k] for k in ("duplicate_tets", "repeated_vertex_tets",
                                         "nonmanifold_faces", "orientation_conflicts"))
    report = dict(schema="gs.tet_rest_quality.v1", units="meters",
                  node_count=len(x), tet_count=len(t),
                  unused_nodes=len(x)-len(np.unique(t)),
                  **topo, inverted_tets=int(np.count_nonzero(det < 0)),
                  zero_volume_tets=int(np.count_nonzero(det == 0)),
                  rejected_tets=int(np.count_nonzero(rejected)),
                  min_mean_ratio=float(ratio.min()),
                  max_condition=_finite_float(cond.max()),
                  min_signed_volume_m3=_finite_float(det.min()/6),
                  total_absolute_volume_m3=_finite_float(np.sum(np.abs(det)/6)),
                  policy=dict(max_condition=float(max_condition),
                              min_mean_ratio=float(min_mean_ratio)))
    report["accepted"] = not (bad_topology or report["unused_nodes"]
                               or report["rejected_tets"]
                               or report["total_absolute_volume_m3"] is None
                               or report["total_absolute_volume_m3"] <= 0)
    return report


def qualify_deformation(rest_nodes, current_nodes, tets, regions, *,
                        min_j=0.1, max_j=10., max_stretch=4.,
                        max_condition=1e4, min_mean_ratio=0.01):
    """Measure F = Ds Dm^-1, J and principal stretches per element and region.

    A rigid pose should give J=1 and singular values=1. Regions are explicit
    compartment IDs, never inferred from proximity. Inversions fail regardless
    of global volume cancellation. No contact or collision claim is made.
    """
    if not (np.isfinite([min_j, max_j, max_stretch]).all()
            and 0 < min_j <= 1 <= max_j and max_stretch >= 1):
        raise ValueError("Invalid deformation policy")
    x = _nodes(rest_nodes, "rest")
    y = _nodes(current_nodes, "current")
    if y.shape != x.shape:
        raise ValueError("Current and rest node identities must match")
    t = _elements(tets, len(x))
    r = np.asarray(regions)
    if r.shape != (len(t),) or r.dtype.kind not in "iu" or np.any(r < 0):
        raise ValueError("Explicit nonnegative element regions required")
    rest = qualify_rest(x, t, max_condition=max_condition, min_mean_ratio=min_mean_ratio)
    if not rest["accepted"]:
        raise ValueError("Rest mesh failed qualification")
    dm = _edges(x[t])
    ds = _edges(y[t])
    f = np.swapaxes(np.linalg.solve(np.swapaxes(dm, 1, 2),
                                    np.swapaxes(ds, 1, 2)), 1, 2)
    if not np.isfinite(f).all():
        raise ValueError("Nonfinite deformation gradients")
    j = np.linalg.det(f)
    stretch = np.linalg.svd(f, compute_uv=False)
    if not np.isfinite(j).all() or not np.isfinite(stretch).all():
        raise ValueError("Nonfinite deformation metrics")
    weights = np.linalg.det(dm)/6
    rejected = ((j < min_j) | (j > max_j)
                | (stretch[:, 0] > max_stretch) | (stretch[:, -1] < 1/max_stretch))

    def summarize(mask):
        jj, ss, w = j[mask], stretch[mask], weights[mask]
        # Normalize before products; absolute local drift cannot cancel.
        w = w / w.sum()
        return dict(tet_count=int(mask.sum()),
                    inverted_tets=int(np.count_nonzero(jj < 0)),
                    collapsed_tets=int(np.count_nonzero(jj == 0)),
                    rejected_tets=int(np.count_nonzero(rejected[mask])),
                    min_j=float(jj.min()), max_j=float(jj.max()),
                    signed_volume_ratio=_finite_float(np.dot(w, jj)),
                    mean_absolute_local_volume_error=_finite_float(np.dot(w, np.abs(jj-1))),
                    min_principal_stretch=float(ss[:, -1].min()),
                    max_principal_stretch=float(ss[:, 0].max()))

    summary = summarize(np.ones(len(t), dtype=bool))
    return dict(schema="gs.tet_deformation_quality.v1",
                accepted=summary["rejected_tets"] == 0,
                policy=dict(min_j=float(min_j), max_j=float(max_j),
                            max_stretch=float(max_stretch)),
                rest=rest, summary=summary,
                regions={str(int(k)): summarize(r == k) for k in np.unique(r)})
