"""Fit one shared 3D eyelid offset to landmarks seen in several photos.

All offsets are in the head frame, in metres. The same offset therefore applies to
the rest head and to every per-photo expression.
"""

import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu


def projection_jacobian(points, intrinsics, head_to_camera):
    """Pixels per metre of displacement in the head frame, for camera-space points."""
    x, y, z = np.asarray(points, float).T
    zero = np.zeros_like(x)
    fx, fy = intrinsics[0][0], intrinsics[1][1]
    camera = np.stack([np.stack([fx / z, zero, -fx * x / z**2], -1),
                       np.stack([zero, fy / z, -fy * y / z**2], -1)], 1)
    return camera @ head_to_camera


def solve_offsets(views, *, prior=(0.5, 0.5, 60.0), scale=0.008, max_offset=0.003, iterations=12):
    """Robust offset of each landmark.

    Each view holds ``error`` (photo minus mesh, pixels), ``jacobian``, ``eye_distance``
    (pixels) and ``weight``. Depth is held back by ``prior``: photos barely observe it.
    """
    count = len(views[0]["error"])
    offsets = np.zeros((count, 3))
    for k in range(count):
        robust = np.ones(len(views))
        for _ in range(iterations):
            normal, right = np.diag(np.asarray(prior, float)), np.zeros(3)
            for view, r in zip(views, robust):
                jac = view["jacobian"][k] / view["eye_distance"]
                normal += view["weight"] * r * jac.T @ jac
                right += view["weight"] * r * jac.T @ (view["error"][k] / view["eye_distance"])
            offsets[k] = np.linalg.solve(normal, right)
            rest = [np.linalg.norm(v["error"][k] - v["jacobian"][k] @ offsets[k]) / v["eye_distance"] for v in views]
            robust = 1 / np.maximum(np.array(rest) / scale, 1)
    length = np.linalg.norm(offsets, axis=1, keepdims=True)
    return offsets * np.minimum(1, max_offset / np.maximum(length, 1e-12))


def smooth_field(vertex_count, faces, free, landmark_faces, barycentric, offsets, *, hold=8.0):
    """Smoothest displacement of the free vertices that carries the landmark offsets."""
    faces, free = np.asarray(faces, int), np.flatnonzero(free)
    edges = np.unique(np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), 1), axis=0)
    rows, cols = np.r_[edges[:, 0], edges[:, 1]], np.r_[edges[:, 1], edges[:, 0]]
    adjacency = sparse.coo_matrix((np.ones(len(rows)), (rows, cols)), (vertex_count, vertex_count)).tocsr()
    degree = np.asarray(adjacency.sum(1)).ravel()
    laplacian = (sparse.eye(vertex_count) - sparse.diags(1 / np.maximum(degree, 1)) @ adjacency).tocsr()[:, free]
    count = len(landmark_faces)
    embed = sparse.coo_matrix((np.ravel(barycentric), (np.repeat(np.arange(count), 3), faces[landmark_faces].ravel())),
                              (count, vertex_count)).tocsr()[:, free]
    solver = splu((laplacian.T @ laplacian + hold * embed.T @ embed + 1e-6 * sparse.eye(len(free))).tocsc())
    field = np.zeros((vertex_count, 3))
    field[free] = np.stack([solver.solve(hold * (embed.T @ offsets[:, axis])) for axis in range(3)], 1)
    return field


def slide_on_globe(before, after, centre, new_centre, *, near=0.015, far=0.020):
    """Keep each lid vertex at its former distance from the globe, fading out from near to far."""
    radius = np.linalg.norm(before - centre, axis=1)
    moved = np.linalg.norm(after - new_centre, axis=1)
    keep = np.clip((far - radius) / (far - near), 0, 1)
    factor = 1 + keep * (radius / np.maximum(moved, 1e-12) - 1)
    return new_centre + (after - new_centre) * factor[:, None]
