"""Offline Écorché forearm audit and landmark registration in right-handed metres."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def names(side):
    if side not in ("left", "right"):
        raise ValueError("Expected left or right")
    return [f"{side.title()} {part}" for part in
            ("radius", "ulna", "brachioradialis", "pronator quadratus")] + [
        f"{head} head of {side} pronator teres" for head in ("Humeral", "Ulnar")]


def frame(marks):
    """Elbow to wrist, roll fixed by the direction from ulna to radius."""
    points = np.array([marks[end + "_" + bone] for end in ("elbow", "wrist")
                       for bone in ("ulna", "radius")], dtype=float)
    if points.shape != (4, 3) or not np.isfinite(points).all():
        raise ValueError("Expected four finite 3D landmarks")
    pairs = points.reshape(2, 2, 3)
    origin, wrist = pairs.mean(axis=1)
    length = np.linalg.norm(wrist - origin)
    if length < 1e-6:
        raise ValueError("Coincident elbow and wrist")
    axis = (wrist - origin) / length
    spans = pairs[:, 1] - pairs[:, 0]
    spans -= np.outer(spans @ axis, axis)
    if np.min(np.linalg.norm(spans, axis=1)) < 1e-6 or spans[0] @ spans[1] <= 0:
        raise ValueError("Ambiguous roll or crossed landmarks; use a neutral pose")
    radial = spans.mean(axis=0)
    radial /= np.linalg.norm(radial)
    return points, origin, length, np.column_stack((radial, np.cross(axis, radial), axis))


def registration(spec, side):
    if spec["side"] != side or spec["units"] != "m" or spec["frame"] != "RH_Y_UP":
        raise ValueError("Side, frame or units mismatch")
    src, a, la, ra = frame(spec["atlas"])
    dst, b, lb, rb = frame(spec["target"])
    # Change length only. Two pairs of points cannot establish tissue thickness.
    matrix = np.eye(4)
    matrix[:3, :3] = rb @ np.diag([1., 1., lb / la]) @ ra.T
    matrix[:3, 3] = b - matrix[:3, :3] @ a
    errors = np.linalg.norm(src @ matrix[:3, :3].T + matrix[:3, 3] - dst, axis=1)
    return matrix, float(errors.max() * 1000)


def topology(mesh):
    counts = np.bincount(mesh.edges_unique_inverse)
    degenerate = int(np.count_nonzero(mesh.area_faces <= 1e-14))
    closed = bool(mesh.is_volume and not degenerate and mesh.body_count == 1)
    return dict(boundary_edges=int(sum(counts == 1)), branching_edges=int(sum(counts > 2)),
                degenerate_faces=degenerate, components=mesh.body_count,
                winding_consistent=bool(mesh.is_winding_consistent),
                closed_single_volume_candidate=closed,
                signed_volume_m3=float(mesh.volume) if closed else None)


def extract(model, side, spec=None):
    import trimesh
    paths = [model / "ecorche.glb", model / "ecorche.structures.json"]
    records = json.loads(paths[1].read_text(encoding="utf-8"))
    scene = trimesh.load_scene(paths[0], process=False)
    transform, error = registration(spec, side) if spec is not None else (np.eye(4), None)
    report = dict(schema="forearm.atlas.v1", side=side, units="m", frame="RH_Y_UP",
                  provenance="inferred", fem_qualified=False, registered=spec is not None,
                  atlas_to_target=transform.tolist(), max_landmark_error_mm=error,
                  sources={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},
                  structures=[])
    arrays = {}
    for i, name in enumerate(names(side)):
        matches = [r for r in records if r["name"] == name]
        if len(matches) != 1 or matches[0]["side"] != side:
            raise ValueError(f"Missing or ambiguous atlas entry: {name}")
        world, key = scene.graph[name]
        mesh = scene.geometry[key].copy().apply_transform(transform @ world)
        if mesh.is_empty or not np.isfinite(mesh.vertices).all():
            raise ValueError(f"Invalid surface: {name}")
        arrays[f"vertices_{i}"] = mesh.vertices
        arrays[f"faces_{i}"] = mesh.faces
        report["structures"].append(dict(index=i, atlas=matches[0], **topology(mesh)))
    return report, arrays


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--side", required=True, choices=["left", "right"])
    parser.add_argument("--marks", type=Path)
    args = parser.parse_args()
    spec = json.loads(args.marks.read_text(encoding="utf-8")) if args.marks else None
    if args.marks and not isinstance(spec, dict):
        parser.error("Expected a JSON landmark object")
    report, arrays = extract(args.model, args.side, spec)
    args.out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(args.out / "surfaces.npz", **arrays)
    (args.out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    main()
