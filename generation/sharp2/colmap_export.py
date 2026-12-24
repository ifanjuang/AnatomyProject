"""Scène COLMAP (images/ + sparse/0 binaire) depuis une orbite et ses images générées, pour ArtiFixer ou un 3DGS.

    colmap_export.py ORBITE IMAGES SORTIE --photo PHOTO [--ply splat.ply]

Les caméras sont celles de l'orbite (connues, non estimées). La photo est la seule observation réelle ; toutes les
autres images sont **générées** : provenance.json le dit, et une reconstruction apprendra aussi leurs inventions.
"""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from orbit_refine import SCHEMA, new_folder, repaired_files


def quaternion(R):
    """(w, x, y, z) d'une matrice de rotation, convention COLMAP."""
    m = np.asarray(R, np.float64)
    k = np.array([
        [m[0, 0] - m[1, 1] - m[2, 2], 0, 0, 0],
        [m[0, 1] + m[1, 0], m[1, 1] - m[0, 0] - m[2, 2], 0, 0],
        [m[0, 2] + m[2, 0], m[1, 2] + m[2, 1], m[2, 2] - m[0, 0] - m[1, 1], 0],
        [m[2, 1] - m[1, 2], m[0, 2] - m[2, 0], m[1, 0] - m[0, 1], m[0, 0] + m[1, 1] + m[2, 2]]]) / 3
    values, vectors = np.linalg.eigh(k)
    q = vectors[[3, 0, 1, 2], np.argmax(values)]
    return q if q[0] >= 0 else -q


def scene_points(orbit, ply=None, limit=20000):
    if ply:
        from ply_audit import columns, read_vertices
        from refine_direct import RGB_FIELDS, rgb_from_sh
        v = read_vertices(ply)
        v = v[np.random.default_rng(0).permutation(len(v))[:limit]]
        xyz = columns(v, ("x", "y", "z"))
        rgb = np.clip(rgb_from_sh(columns(v, RGB_FIELDS)), 0, 1)
        return xyz, (rgb * 255).astype(np.uint8)
    with np.load(Path(orbit) / "points.npz") as d:
        return d["xyz"], d["rgb"]


def observations(xyz, view, camera, cell=6):
    """(indices des points visibles, positions en pixels) : devant la caméra, dans l'image, non masqués."""
    w, h, fx, fy, cx, cy = camera
    P = xyz @ view[:3, :3].T + view[:3, 3]
    z = P[:, 2]
    u = fx * P[:, 0] / np.maximum(z, 1e-9) + cx
    v = fy * P[:, 1] / np.maximum(z, 1e-9) + cy
    ids = np.nonzero((z > .01) & (u >= 0) & (u < w) & (v >= 0) & (v < h))[0]
    if not len(ids):
        return ids, np.zeros((0, 2))
    wide = int(w // cell) + 1
    cells = (v[ids] // cell).astype(np.int64) * wide + (u[ids] // cell).astype(np.int64)
    nearest = np.full(cells.max() + 1, np.inf)
    np.minimum.at(nearest, cells, z[ids])
    ids = ids[z[ids] <= nearest[cells] * 1.03]  # ce qui est derrière la surface de la case est écarté
    return ids, np.stack([u[ids], v[ids]], 1)


def export(orbit, frames, out, photo, *, ply=None):
    orbit = Path(orbit)
    cams = json.loads((orbit / "cameras.json").read_text(encoding="utf-8"))
    if cams.get("schema") != SCHEMA:
        raise ValueError("cameras.json inattendu")
    files = repaired_files(frames, cams["views"])
    xyz, rgb = scene_points(orbit, ply)
    out = new_folder(out)
    (out / "images").mkdir()
    (out / "sparse" / "0").mkdir(parents=True)
    K, (w0, h0) = np.asarray(cams["K"], np.float64), cams["size"]
    entries = [("photo.png", Path(photo), np.eye(4))]  # la vue de la photo est le repère de l'orbite
    entries += [(f"orbite_{i:04d}.png", f, np.asarray(v["world_to_camera"], np.float64))
                for i, (f, v) in enumerate(zip(files, cams["views"]))]
    cameras, images = [], []
    for number, (name, source, view) in enumerate(entries, 1):
        im = Image.open(source).convert("RGB")
        w, h = im.size
        im.save(out / "images" / name)
        key = (w, h, K[0, 0] * w / w0, K[1, 1] * h / h0, K[0, 2] * w / w0, K[1, 2] * h / h0)
        if key not in cameras:
            cameras.append(key)
        seen, xys = observations(np.asarray(xyz, np.float64), view, key)
        images.append((number, quaternion(view[:3, :3]), view[:3, 3], cameras.index(key) + 1, name, seen, xys))
    tracks = [[] for _ in range(len(xyz))]
    sparse = out / "sparse" / "0"
    with open(sparse / "cameras.bin", "wb") as f:
        f.write(struct.pack("<Q", len(cameras)))
        for i, (w, h, *params) in enumerate(cameras, 1):
            f.write(struct.pack("<iiQQ4d", i, 1, w, h, *params))  # modèle 1 : PINHOLE
    with open(sparse / "images.bin", "wb") as f:
        f.write(struct.pack("<Q", len(images)))
        for number, q, t, camera, name, seen, xys in images:
            f.write(struct.pack("<i4d3di", number, *q, *t, camera) + name.encode() + b"\0"
                    + struct.pack("<Q", len(seen)))
            for index, (point, (x, y)) in enumerate(zip(seen, xys)):
                f.write(struct.pack("<ddq", x, y, point + 1))
                tracks[point].append((number, index))
    with open(sparse / "points3D.bin", "wb") as f:
        f.write(struct.pack("<Q", len(xyz)))
        for i, (p, c) in enumerate(zip(xyz, rgb), 1):
            track = tracks[i - 1]
            f.write(struct.pack("<Q3d3BdQ", i, *map(float, p), *map(int, c), 0.0, len(track)))
            f.write(b"".join(struct.pack("<ii", *t) for t in track))
    (out / "provenance.json").write_text(json.dumps(dict(
        observed=["photo.png"], generated=[name for name, _, _ in entries[1:]],
        cameras="orbite connue, non estimée", metric_validated=False), indent=1), encoding="utf-8")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("orbite")
    ap.add_argument("images")
    ap.add_argument("sortie")
    ap.add_argument("--photo", required=True)
    ap.add_argument("--ply", help="points tirés de ce splat (sinon ceux du maillage)")
    a = ap.parse_args(argv)
    try:
        export(a.orbite, a.images, a.sortie, a.photo, ply=a.ply)
    except ValueError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
