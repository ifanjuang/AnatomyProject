"""Read sealed native surface candidates and measure their projected Gaussian size."""

import numpy as np
from scipy.special import expit
from scipy.spatial.transform import Rotation

from camera_contract import projection_jacobian
from direct_xyz import require
from metric_integrity import digest
from ply_audit import audit, columns, read_vertices
from refine_direct import RGB_FIELDS, SH0


def load_candidate(root, name, meta, hw, stride):
    folder = (root / name).resolve()
    require(folder.is_relative_to(root), 'candidate folder outside report')
    ply = folder / 'surface.ply'
    samples = folder / 'samples.npz'
    require(ply.resolve().is_relative_to(folder) and samples.resolve().is_relative_to(folder),
            'candidate path escaped')
    require((root / meta['ply']).resolve() == ply.resolve(), 'unexpected PLY path')
    require(digest(ply) == meta['ply_sha256'] and digest(samples) == meta['samples_sha256'],
            'candidate seal mismatch')
    encodings = ('color_encoding', 'quaternion', 'scale_encoding', 'opacity_encoding')
    require(tuple(meta[key] for key in encodings) == ('sRGB_SH0', 'WXYZ', 'log', 'logit'),
            'encoding mismatch')
    audited = audit(ply, mmap=False)
    require(audited['status'] == 'passed' and not audited['nonpositive_z']
            and not audited['nonunit_quaternion'], 'PLY audit failed')
    vertices, _ = read_vertices(ply, mmap=False)
    require(not any(key.startswith('f_rest_') for key in vertices.dtype.names)
            and len(vertices) == meta['gaussians'], 'expected sealed SH0 rows')
    with np.load(samples, allow_pickle=False) as data:
        uv, normal = data['uv'], data['normal']
    h, w = hw
    require(uv.shape == (len(vertices), 2) and uv.dtype.kind in 'iu'
            and np.all(uv >= 0) and np.all(uv[:, 0] < w) and np.all(uv[:, 1] < h)
            and not (uv % stride).any(), 'invalid source UV')
    keys = uv[:, 1].astype(np.int64) * w + uv[:, 0]
    require(np.all(np.diff(keys) > 0), 'expected unique raster-ordered samples')
    require(normal.shape == (len(vertices), 3) and np.isfinite(normal).all()
            and np.allclose(np.linalg.norm(normal, axis=1), 1, atol=1e-4, rtol=0),
            'invalid normals')
    quats = columns(vertices, ('rot_0', 'rot_1', 'rot_2', 'rot_3'))
    rotation = Rotation.from_quat(quats[:, [1, 2, 3, 0]]).as_matrix()
    require(np.allclose(np.abs((rotation[:, :, 2] * normal).sum(1)), 1, atol=1e-4, rtol=0),
            'normal/rotation mismatch')
    color = .5 + SH0 * columns(vertices, RGB_FIELDS)
    require(np.isfinite(color).all() and (color >= -1e-6).all() and (color <= 1 + 1e-6).all(),
            'invalid DC color')
    data = dict(
        means=columns(vertices, ('x', 'y', 'z')),
        quats=quats,
        scales=np.exp(columns(vertices, ('scale_0', 'scale_1', 'scale_2'))),
        opacities=expit(vertices['opacity']),
        srgb=color.clip(0, 1),
        normal=normal,
        uv=uv,
    )
    return data, {ply: meta['ply_sha256'], samples: meta['samples_sha256']}


def projected_sigma(data, K):
    """Minor and major one-sigma sizes in pixels, before raster filters."""
    means = data['means']
    sigma = np.empty((len(means), 2), dtype=np.float64)
    for start in range(0, len(means), 65536):
        batch = slice(start, start + 65536)
        rotation = Rotation.from_quat(data['quats'][batch][:, [1, 2, 3, 0]]).as_matrix()
        axes = projection_jacobian(means[batch], K) @ (rotation * data['scales'][batch, None, :])
        variance = np.linalg.eigvalsh(axes @ axes.transpose(0, 2, 1))
        sigma[batch] = np.sqrt(np.maximum(variance, 0))
    return sigma


def stats(values):
    values = np.asarray(values)
    require(np.isfinite(values).all(), 'nonfinite diagnostic')
    if not values.size:
        return None
    return dict(count=int(values.size), median=float(np.median(values)),
                p95=float(np.quantile(values, .95)))
