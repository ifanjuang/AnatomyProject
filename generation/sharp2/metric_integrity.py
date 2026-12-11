"""Artifact identity and conservative local geometry diagnostics."""
import hashlib
from pathlib import Path
import numpy as np


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def verify(row, root):
    for key, expected in row.get('sha256',{}).items():
        if key not in ('ply','depth','image') or digest(Path(root)/row[key]) != expected:
            raise ValueError(f'artifact digest mismatch: {key}')


def local_geometry(vertices, depth, K, limit=20000):
    from real_view_fusion import classify_metric
    ids=np.linspace(0,len(vertices)-1,min(len(vertices),limit),dtype=int)
    p=np.column_stack([vertices[k][ids] for k in ('x','y','z')])
    codes=classify_metric(p,depth,K,np.eye(4))
    counts=np.bincount(codes,minlength=4)
    return dict(sampled=len(p),unknown=int(counts[0]),matching=int(counts[1]),behind=int(counts[2]),in_front=int(counts[3]),requires_independent_validation=True)
