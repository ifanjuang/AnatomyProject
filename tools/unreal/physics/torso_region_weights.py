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
DETAILED_REGIONS = ("thorax", "left_breast", "right_breast", *REGIONS[3:],
                    "left_glute", "right_glute", "left_upper_leg", "right_upper_leg")
DETAILED_COLORS = np.vstack((COLORS, [[21, 137, 199], [41, 183, 197], [162, 162, 162], [162, 162, 162]]))
SUPPORT_FIELDS = {"core_depth_m": "body_core", "rig_anchor_distance_m": "body_core_anchor"}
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


def _torso_frame(marks):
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
    return origin, np.stack((left, up, front)), np.linalg.norm(hips) / 2, abs(sternum_depth)


def torso_weights(points, torso, marks, width):
    """Partition torso vertices with a C2 blend in an authored torso frame."""
    return _torso_weights(points, torso, marks, width, _torso_frame(marks))


def _torso_weights(points, torso, marks, width, frame):
    points = np.asarray(points, dtype=np.float64)
    torso = np.asarray(torso)
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or torso.shape != (len(points),) or torso.dtype.kind != "b" or not torso.any()):
        raise ValueError("Expected finite proxy vertices and a nonempty torso mask")
    if not np.isfinite(width) or width <= 0:
        raise ValueError("Blend width must be positive, in meters")
    origin, axes, half_hips, sternum_depth = frame
    _, up, _ = axes
    upper = (_point(marks, "chest_boundary") - origin) @ up
    lower = (_point(marks, "pelvis_boundary") - origin) @ up
    if upper - lower < width:
        raise ValueError("Chest and pelvis transitions overlap or are out of order")

    lateral, height, depth = ((points[torso] - origin) @ axes.T).T
    chest = _ramp(height - upper, width)
    pelvis = 1 - _ramp(height - lower, width)
    front_chest = _ramp(depth - FRONT_FRACTION * sternum_depth, width)
    lateral_hip = _ramp(np.abs(lateral) - HIP_FRACTION * half_hips, width)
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


def _local_envelope(local_points, frame, name, envelope, side_sign, depth_sign):
    origin, axes, _, _ = frame
    center = (_point(envelope, "center_m") - origin) @ axes.T
    radii = np.asarray(envelope["radii_m"], dtype=np.float64)
    core = envelope["core_fraction"]
    if (radii.shape != (3,) or not np.isfinite(radii).all() or np.any(radii <= 0)
            or not isinstance(core, (int, float)) or not 0 <= core < 1):
        raise ValueError(f"{name} requires positive radii and 0 <= core_fraction < 1")
    if side_sign * center[0] < radii[0] or depth_sign * center[2] < radii[2]:
        raise ValueError(f"{name} envelope crosses its permitted side or front/back half of the proxy")
    distance = np.linalg.norm((local_points - center) / radii, axis=1)
    return _ramp((1 + core) / 2 - distance, 1 - core)


def detailed_torso_weights(points, labels, region_names, marks, width, envelopes):
    """Localize bilateral anterior breast and posterior glute envelopes on the proxy."""
    torso = labels == region_names.index("torso")
    frame = _torso_frame(marks)
    base = _torso_weights(points, torso, marks, width, frame)
    # The detailed profile replaces the broad anterior chest split with local footprints.
    base[:, 0] += base[:, 1:3].sum(axis=1)
    base[:, 1:3] = 0
    weights = np.zeros((len(points), len(DETAILED_REGIONS)), dtype=np.float64)
    weights[:, :len(REGIONS)] = base
    origin, axes, _, _ = frame
    local = (points - origin) @ axes.T
    patches = np.zeros_like(weights)
    for side, sign in (("left", 1), ("right", -1)):
        thigh_name = f"{side}_upper_leg"
        thigh = labels == region_names.index(thigh_name)
        weights[thigh, DETAILED_REGIONS.index(thigh_name)] = 1
        for region, allowed, depth_sign in (("breast", torso, 1), ("glute", torso | thigh, -1)):
            name = f"{side}_{region}"
            patches[allowed, DETAILED_REGIONS.index(name)] = _local_envelope(
                local[allowed], frame, name, envelopes[name], sign, depth_sign)
    return weights * (1 - patches.sum(axis=1, keepdims=True)) + patches


def _material_values(settings, key, region_names, *, zero_allowed=False):
    values = np.array([settings[key][name] for name in region_names], dtype=np.float64)
    if (values.shape != (len(region_names),) or not np.isfinite(values).all()
            or np.any(values < 0) or (not zero_allowed and np.any(values == 0))):
        raise ValueError(f"Invalid {key} value per region")
    return values


def export(proxy, landmarks, out):
    proxy, landmarks, out = Path(proxy), Path(landmarks), Path(out)
    metadata = proxy.with_suffix(".json")
    hashes = [digest(p) for p in (proxy, metadata, landmarks)]
    meta = json.loads(metadata.read_text(encoding="utf-8-sig"))
    settings = json.loads(landmarks.read_text(encoding="utf-8-sig"))
    landmark_schema = settings["schema"]
    if meta["schema"] != "sphysics.physics_proxy.v1" or landmark_schema not in (
            "gs.torso_landmarks.v1", "gs.torso_landmarks.v2"):
        raise ValueError("Unexpected proxy or landmark schema")
    if hashes[0] != settings["proxy_sha256"]:
        raise ValueError("Landmarks refer to a different proxy revision")
    detailed = landmark_schema == "gs.torso_landmarks.v2"
    with np.load(proxy, allow_pickle=False) as data:
        points, regions, faces = (data[key] for key in ("body_surface", "body_region", "body_faces"))
        supports = {name: data[key] for name, key in SUPPORT_FIELDS.items() if detailed and key in data}
    if (len(points) != meta["body_vertex_count"] or len(faces) != meta["body_face_count"]
            or regions.dtype.kind not in "iu" or np.any(regions < 0)
            or np.any(regions >= len(meta["region_names"]))
            or faces.ndim != 2 or faces.shape[1] != 3 or faces.dtype.kind not in "iu"
            or np.any(faces < 0) or np.any(faces >= len(points))):
        raise ValueError("Proxy topology or region data disagrees with metadata")
    source_regions = meta["region_names"]
    torso = regions == source_regions.index("torso")
    marks, width = settings["marks_m"], settings["blend_width_m"]
    region_names, palette = REGIONS, COLORS
    extra_arrays = {}
    extra_report = {}
    if detailed:
        region_names, palette = DETAILED_REGIONS, DETAILED_COLORS
        weights = detailed_torso_weights(points, regions, source_regions, marks, width, settings["envelopes"])
        material_mask = weights.any(axis=1)
        extra_arrays["material_mask"] = material_mask
        for key in ("density_kg_m3", "damping_pa_s"):
            if key in settings:
                values = _material_values(settings, key, region_names, zero_allowed=key == "damping_pa_s")
                field = np.full(len(points), np.nan)
                field[material_mask] = weights[material_mask] @ values
                extra_arrays[key] = field
                extra_report[key] = settings[key]
        for name, support in supports.items():
            if support.shape != points.shape or not np.isfinite(support).all():
                raise ValueError(f"Invalid proxy support coordinates for {name}")
            distance = np.full(len(points), np.nan)
            distance[material_mask] = np.linalg.norm(points[material_mask] - support[material_mask], axis=1)
            extra_arrays[name] = distance
    else:
        weights = torso_weights(points, torso, marks, width)
        material_mask = torso
    moduli = _material_values(settings, "young_kpa", region_names)
    young_kpa = np.full(len(points), np.nan)
    # Interpolate positive stiffness in log space, as in the material field reference.
    young_kpa[material_mask] = np.exp(weights[material_mask] @ np.log(moduli))
    colors = np.full((len(points), 3), 157, dtype=np.uint8)
    colors[material_mask] = np.rint(weights[material_mask] @ palette).astype(np.uint8)
    if hashes != [digest(p) for p in (proxy, metadata, landmarks)]:
        raise ValueError("Pilot sources changed while reading them")

    out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(out / "torso_weights.npz", region_names=region_names, weights=weights,
                        colors_rgb=colors, young_kpa=young_kpa, torso_mask=torso,
                        proxy_sha256=hashes[0], **extra_arrays)
    with (out / "torso_preview.ply").open("x", encoding="ascii") as ply:
        ply.write(f"ply\nformat ascii 1.0\nelement vertex {len(points)}\n"
                  "property float x\nproperty float y\nproperty float z\n"
                  "property uchar red\nproperty uchar green\nproperty uchar blue\n"
                  f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n")
        for point, color in zip(points, colors):
            ply.write(" ".join([*(f"{v:.9g}" for v in point), *(str(v) for v in color)]) + "\n")
        for a, b, c in faces:
            ply.write(f"3 {a} {b} {c}\n")
    report = dict(schema="gs.torso_weights.v2" if detailed else "gs.torso_weights.v1",
                  status="diagnostic_only", material_kind="authored_prior",
                  proxy_sha256=hashes[0], metadata_sha256=hashes[1], landmarks_sha256=hashes[2],
                  torso_vertices=int(torso.sum()), region_support=dict(zip(region_names, weights.sum(axis=0).tolist())),
                  blend_width_m=width, young_kpa=settings["young_kpa"],
                  geometry_published=False, metric_validated=False)
    if detailed:
        report.update(extra_report)
        report["support_distance_source"] = {key: SUPPORT_FIELDS[key] for key in supports}
        report["material_vertices"] = int(material_mask.sum())
        report["localized_vertices"] = {
            name: int(np.count_nonzero(weights[:, region_names.index(name)]))
            for name in ("left_breast", "right_breast", "left_glute", "right_glute")
        }
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proxy", type=Path, required=True)
    parser.add_argument("--landmarks", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(export(args.proxy, args.landmarks, args.out), indent=2))
