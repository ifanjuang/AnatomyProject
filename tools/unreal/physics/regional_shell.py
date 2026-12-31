"""Offline material shell from an indexed patch of a local resting body OBJ."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from mesh_qualification import qualify_rest


class ShellRejected(ValueError):
    """Retain quality evidence for failed experiments."""

    def __init__(self, report):
        super().__init__("Rejected shell: check topology, curvature and thickness")
        self.report = report


def shell(body, face_ids, thickness_mm, *, normal_scope="patch"):
    ids = np.asarray(face_ids)
    if (ids.ndim != 1 or ids.dtype.kind not in "iu" or not len(ids)
            or ids.min() < 0 or ids.max() >= len(body["faces"]) or len(set(ids)) != len(ids)):
        raise ValueError("Invalid source face selection")
    h = np.asarray(thickness_mm, float)
    if h.shape != (3,) or not np.isfinite(h).all() or h.min() <= 0:
        raise ValueError("Expected positive skin, fat and muscle thicknesses in mm")
    triangles, corners, parents = [], [], []
    for i in ids:
        face = body["faces"][i]
        if len(face) not in (3, 4):
            raise ValueError("Only triangles and quads supported")
        for j in range(1, len(face)-1):
            order = [0, j, j+1]
            triangles.append(np.asarray(face)[order])
            corners.append(body["corner_uv"][i][order])
            parents.append(i)
    source, inv = np.unique(triangles, return_inverse=True)
    faces = inv.reshape(-1, 3)
    v = body["vertices"][source]
    p = v[faces]
    normals = np.cross(p[:, 1]-p[:, 0], p[:, 2]-p[:, 0])
    n = np.zeros_like(v)
    for k in range(3):
        np.add.at(n, faces[:, k], normals)
    if normal_scope == "body":
        full = np.asarray(body["vertices"])
        accum = np.zeros_like(full)
        for face in body["faces"]:
            for j in range(1, len(face)-1):
                tri = np.asarray(face)[[0,j,j+1]]
                a,b,c = full[tri]
                np.add.at(accum, tri, np.cross(b-a,c-a))
        n = accum[source]
    elif normal_scope != "patch":
        raise ValueError("Unknown normal scope")
    lengths = np.linalg.norm(n, axis=1)
    if np.any(lengths <= 1e-14):
        raise ValueError("Undefined surface normal")
    n /= lengths[:, None]
    nodes = np.vstack([v-d*n for d in np.r_[0., h.cumsum()/1000]])
    # Split each prism with the same diagonal on every shared side.
    a,b,c = np.sort(faces, axis=1).T
    m = len(v)
    A,B,C = a+m,b+m,c+m
    prism = np.array([[a,b,c,C], [a,b,C,B], [a,A,B,C]]).transpose(2,0,1)
    # Orient from the original winding, never repair inverted offsets.
    even = ((faces[:, 1]-faces[:, 0])*(faces[:, 2]-faces[:, 1])*
            (faces[:, 2]-faces[:, 0])) > 0
    prism[even] = prism[even][:,:, [1,0,2,3]]
    t = np.vstack([prism.reshape(-1,4)+i*m for i in range(3)])
    quality = qualify_rest(nodes, t)
    if not quality["accepted"]:
        raise ShellRejected(quality)
    return dict(rest=nodes, tets=t, layer=np.repeat(np.arange(3), len(t)//3),
                surface=faces, source_vertices=source, source_faces=np.asarray(parents),
                corner_uv=np.array(corners), thickness_mm=h, qualified=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("obj", type=Path)
    parser.add_argument("selection", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"generation/sharp2"))
    from topos_adapter import read_obj
    spec = json.loads(args.selection.read_text())
    digest = hashlib.sha256(args.obj.read_bytes()).hexdigest()
    if digest != spec["sha256"] or spec["frame"] not in ("RH_Y_UP_m", "RH_Y_UP_cm"):
        raise ValueError("Source or coordinate frame mismatch")
    body = read_obj(args.obj)
    if spec["frame"].endswith("_cm"):
        body["vertices"] *= .01
    data = shell(body, spec["faces"], spec["thickness_mm"])
    with args.out.open("xb") as stream:
        np.savez_compressed(stream, **data, source_sha256=digest, frame="RH_Y_UP_m",
                            region=spec["region"], provenance="inferred")


if __name__ == "__main__":
    main()
