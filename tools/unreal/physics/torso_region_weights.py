"""Export an authored, diagnostic torso field on an existing Baker proxy."""

import argparse
import json
from pathlib import Path

import numpy as np

from audit_renderer_plugins import digest
from material_field import smootherstep


REGIONS = ("thorax", "left_chest", "right_chest", "abdomen", "pelvis", "left_hip", "right_hip")
COLORS = np.array([
    [61, 110, 150], [195, 86, 124], [155, 88, 167], [235, 167, 60],
    [42, 168, 138], [102, 158, 71], [61, 134, 83],
])
FRONT_FRACTION = .5
HIP_FRACTION = .7


def _point(marks, key):
    p = np.asarray(marks[key], dtype=np.float64)
    if p.shape != (3,) or not np.isfinite(p).all():
        raise ValueError(f"{key} must be a finite XYZ point in proxy meters")
    return p


def _unit(vector, label):
    length = np.linalg.norm(vector)
    if length <= 1e-8:
        raise ValueError(f"Degenerate torso {label}")
    return vector / length


def _ramp(offset, width):
    return np.fromiter((smootherstep(.5 + x / width) for x in offset),
                       dtype=np.float64, count=len(offset))


def torso_weights(points, torso, marks, width):
    """Partition torso vertices with a C2 blend in an authored torso frame."""
    points = np.asarray(points, dtype=np.float64)
    torso = np.asarray(torso)
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or torso.shape != (len(points),) or torso.dtype.kind != "b" or not torso.any()):
        raise ValueError("Expected finite proxy vertices and a nonempty torso mask")
    if not np.isfinite(width) or width <= 0:
        raise ValueError("Blend width must be positive, in meters")
    left_hip, right_hip = (_point(marks, k) for k in ("left_hip", "right_hip"))
    origin = (left_hip + right_hip) / 2
    up = _unit(_point(marks, "shoulder_center") - origin, "up axis")
    hips = left_hip - right_hip
    hips -= (hips @ up) * up
    left = _unit(hips, "left axis")
    front = np.cross(left, up)
    sternum_depth = (_point(marks, "sternum") - origin) @ front
    if abs(sternum_depth) <= 1e-8:
        raise ValueError("Sternum must be away from the torso midplane")
    front *= np.sign(sternum_depth)
    upper = (_point(marks, "chest_boundary") - origin) @ up
    lower = (_point(marks, "pelvis_boundary") - origin) @ up
    if upper - lower < width:
        raise ValueError("Chest and pelvis transitions overlap or are out of order")

    relative = points[torso] - origin
    height, lateral, depth = relative @ up, relative @ left, relative @ front
    chest = _ramp(height - upper, width)
    pelvis = 1 - _ramp(height - lower, width)
    front_chest = _ramp(depth - FRONT_FRACTION * abs(sternum_depth), width)
    lateral_hip = _ramp(np.abs(lateral) - HIP_FRACTION * np.linalg.norm(hips) / 2, width)
    left_share = _ramp(lateral, width)

    weights = np.zeros((len(points), len(REGIONS)), dtype=np.float64)
    weights[torso] = np.column_stack((
        chest * (1-front_chest),
        chest * front_chest * left_share,
        chest * front_chest * (1-left_share),
        1-chest-pelvis,
        pelvis * (1-lateral_hip),
        pelvis * lateral_hip * left_share,
        pelvis * lateral_hip * (1-left_share),
    ))
    return weights


def export(proxy, landmarks, out):
    proxy, landmarks, out = Path(proxy), Path(landmarks), Path(out)
    metadata = proxy.with_suffix(".json")
    hashes = [digest(p) for p in (proxy, metadata, landmarks)]
    meta = json.loads(metadata.read_text(encoding="utf-8-sig"))
    settings = json.loads(landmarks.read_text(encoding="utf-8-sig"))
    if meta["schema"] != "sphysics.physics_proxy.v1" or settings["schema"] != "gs.torso_landmarks.v1":
        raise ValueError("Unexpected proxy or landmark schema")
    if hashes[0] != settings["proxy_sha256"]:
        raise ValueError("Landmarks refer to a different proxy revision")
    with np.load(proxy, allow_pickle=False) as data:
        points, regions, faces = (data[key] for key in ("body_surface", "body_region", "body_faces"))
    if (len(points) != meta["body_vertex_count"] or len(faces) != meta["body_face_count"]
            or regions.dtype.kind not in "iu" or np.any(regions < 0)
            or np.any(regions >= len(meta["region_names"]))
            or faces.ndim != 2 or faces.shape[1] != 3 or faces.dtype.kind not in "iu"
            or np.any(faces < 0) or np.any(faces >= len(points))):
        raise ValueError("Proxy topology or region data disagrees with metadata")
    torso = regions == meta["region_names"].index("torso")
    weights = torso_weights(points, torso, settings["marks_m"], settings["blend_width_m"])
    moduli = np.array([settings["young_kpa"][name] for name in REGIONS], dtype=np.float64)
    if moduli.shape != (len(REGIONS),) or not np.isfinite(moduli).all() or np.any(moduli <= 0):
        raise ValueError("Expected one positive Young modulus per region, in kPa")
    young_kpa = np.full(len(points), np.nan)
    # Interpolate positive stiffness in log space, as in the material field reference.
    young_kpa[torso] = np.exp(weights[torso] @ np.log(moduli))
    colors = np.full((len(points), 3), 157, dtype=np.uint8)
    colors[torso] = np.rint(weights[torso] @ COLORS).astype(np.uint8)
    if hashes != [digest(p) for p in (proxy, metadata, landmarks)]:
        raise ValueError("Pilot sources changed while reading them")

    out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(out / "torso_weights.npz", region_names=REGIONS, weights=weights,
                        colors_rgb=colors, young_kpa=young_kpa, torso_mask=torso,
                        proxy_sha256=hashes[0])
    with (out / "torso_preview.ply").open("x", encoding="ascii") as ply:
        ply.write(f"ply\nformat ascii 1.0\nelement vertex {len(points)}\n"
                  "property float x\nproperty float y\nproperty float z\n"
                  "property uchar red\nproperty uchar green\nproperty uchar blue\n"
                  f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n")
        for point, color in zip(points, colors):
            ply.write(" ".join([*(f"{v:.9g}" for v in point), *(str(v) for v in color)]) + "\n")
        for a, b, c in faces:
            ply.write(f"3 {a} {b} {c}\n")
    report = dict(schema="gs.torso_weights.v1", status="diagnostic_only", material_kind="authored_prior",
                  proxy_sha256=hashes[0], metadata_sha256=hashes[1], landmarks_sha256=hashes[2],
                  torso_vertices=int(torso.sum()), region_support=dict(zip(REGIONS, weights.sum(axis=0).tolist())),
                  blend_width_m=settings["blend_width_m"], young_kpa=settings["young_kpa"],
                  geometry_published=False, metric_validated=False)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proxy", type=Path, required=True)
    parser.add_argument("--landmarks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(export(args.proxy, args.landmarks, args.out), indent=2))
