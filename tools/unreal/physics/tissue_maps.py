"""Per-vertex tissue thickness, bone distance and anchoring maps on a Baker proxy.

Diagnostic priors computed from the mesh and rig only. Bones are joint-to-joint
segments, not bone surfaces: rib cage, pelvis, skull and other broad bones are
only approximated by the per-region depth cap and by authored features.
Thicknesses are illustrative defaults, not measurements.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from audit_renderer_plugins import digest
from material_field import radial_weight, smootherstep


PRIOR_KEYS = ("bone_radius_m", "skin_m", "fat_m", "max_soft_depth_m")
# Region name -> PRIOR_KEYS. Override any value in the settings file.
DEFAULT_PRIORS = {
    "unknown": (.010, .0020, .006, .030),
    "torso": (.020, .0022, .012, .060),
    "head_neck": (.020, .0020, .003, .015),
    "upper_arm": (.013, .0015, .006, .070),
    "lower_arm": (.012, .0015, .004, .050),
    "hand": (.008, .0012, .002, .015),
    "upper_leg": (.016, .0020, .012, .110),
    "lower_leg": (.015, .0018, .006, .070),
    "foot": (.012, .0020, .004, .025),
}
# Regions whose bones a vertex may measure against: its own and the next ones
# along the same limb. An arm vertex never measures against the torso or a leg.
CHAINS = (("upper_arm", "lower_arm", "hand"), ("upper_leg", "lower_leg", "foot"))
MOBILE_DEPTH_M = .030
FEATURE_KINDS = ("bony", "retaining")


def _base(region):
    """Side-independent region name: left_upper_leg -> upper_leg."""
    for prefix in ("left_", "right_"):
        if region.startswith(prefix):
            return region[len(prefix):]
    return region


def neighbour_regions(region, region_names):
    base = _base(region)
    side = region[:len(region) - len(base)]
    for chain in CHAINS:
        if base in chain:
            i = chain.index(base)
            return [side + name for name in chain[max(0, i-1):i+2] if side + name in region_names]
    return [region]


def bone_segments(joints, parents, structural, joint_regions):
    """(start, end, region id) from each structural joint to its structural parent.

    A segment belongs to the region of its parent joint: hip to knee is thigh.
    """
    starts, ends, regions = [], [], []
    for child in np.flatnonzero(structural):
        parent, seen = int(parents[child]), set()
        while parent >= 0 and parent not in seen and not structural[parent]:
            seen.add(parent)
            parent = int(parents[parent])
        if parent < 0 or not structural[parent]:
            continue
        if np.linalg.norm(joints[child] - joints[parent]) <= 1e-6:
            continue
        starts.append(joints[parent])
        ends.append(joints[child])
        regions.append(int(joint_regions[parent]))
    if not starts:
        raise ValueError("No bone segment in the rig")
    return np.array(starts), np.array(ends), np.array(regions)


def segment_distance(points, starts, ends):
    """Distance from each point to each segment, shape (points, segments)."""
    axis = ends - starts
    offset = points[:, None, :] - starts[None, :, :]
    t = np.clip((offset * axis).sum(axis=2) / (axis * axis).sum(axis=1), 0, 1)
    return np.linalg.norm(offset - t[:, :, None] * axis, axis=2)


def bone_distance(points, regions, region_names, starts, ends, segment_regions):
    """Nearest allowed segment per vertex, plus the regions that had none."""
    distance = np.full(len(points), np.nan)
    segment = np.full(len(points), -1, dtype=np.int32)
    fallback = []
    for rid in np.unique(regions):
        name = region_names[rid]
        allowed = [region_names.index(n) for n in neighbour_regions(name, region_names)]
        ids = np.flatnonzero(np.isin(segment_regions, allowed))
        if name == "unknown" or not len(ids):
            ids = np.arange(len(starts))
            fallback.append(name)
        vertices = np.flatnonzero(regions == rid)
        for chunk in np.array_split(vertices, max(1, len(vertices) // 4096)):
            d = segment_distance(points[chunk], starts[ids], ends[ids])
            nearest = d.argmin(axis=1)
            distance[chunk] = d[np.arange(len(chunk)), nearest]
            segment[chunk] = ids[nearest]
    return distance, segment, fallback


def _priors(overrides):
    unknown = set(overrides) - set(DEFAULT_PRIORS)
    if unknown:
        raise ValueError(f"Unknown region in priors: {sorted(unknown)}")
    table = {}
    for name, defaults in DEFAULT_PRIORS.items():
        values = dict(zip(PRIOR_KEYS, defaults))
        extra = overrides.get(name, {})
        if set(extra) - set(PRIOR_KEYS):
            raise ValueError(f"Unknown prior key for {name}")
        values.update(extra)
        if any(not np.isfinite(v) or v < 0 for v in values.values()) or values["max_soft_depth_m"] == 0:
            raise ValueError(f"Invalid prior for {name}")
        table[name] = values
    return table


def layers(distance, regions, region_names, priors, fat_m=None):
    """Split the soft depth into absolute skin, fat and muscle thicknesses."""
    per_region = {key: np.array([priors[_base(n)][key] for n in region_names]) for key in PRIOR_KEYS}
    raw = np.maximum(distance - per_region["bone_radius_m"][regions], 0)
    cap = per_region["max_soft_depth_m"][regions]
    depth = np.minimum(raw, cap)
    skin_wanted = per_region["skin_m"][regions]
    if fat_m is None:
        fat_wanted = per_region["fat_m"][regions]
    else:
        fat_wanted = np.asarray(fat_m, dtype=np.float64)
        if fat_wanted.shape != distance.shape or not np.isfinite(fat_wanted).all() or np.any(fat_wanted < 0):
            raise ValueError("Fat thickness must be one finite nonnegative value per vertex")
    skin = np.minimum(skin_wanted, depth)
    fat = np.minimum(fat_wanted, depth - skin)
    counts = dict(depth_capped_vertices=int(np.count_nonzero(raw > cap)),
                  zero_depth_vertices=int(np.count_nonzero(depth == 0)),
                  skin_clipped_vertices=int(np.count_nonzero(skin < skin_wanted)),
                  fat_clipped_vertices=int(np.count_nonzero(fat < fat_wanted)))
    return dict(soft_depth_m=depth, skin_m=skin, fat_m=fat, muscle_m=depth - skin - fat), counts


def feature_weights(points, regions, region_names, features):
    """Bony prominences and retaining lines, as polylines limited to named regions."""
    weights = {kind: np.zeros(len(points)) for kind in FEATURE_KINDS}
    support = {}
    for feature in features:
        name, kind = feature["name"], feature["kind"]
        if kind not in FEATURE_KINDS or name in support:
            raise ValueError(f"Invalid or duplicate feature: {name}")
        line = np.asarray(feature["points_m"], dtype=np.float64)
        if line.ndim != 2 or line.shape[1] != 3 or not len(line) or not np.isfinite(line).all():
            raise ValueError(f"{name} needs finite XYZ points in proxy meters")
        strength = feature.get("strength", 1.0)
        if not 0 <= strength <= 1:
            raise ValueError(f"{name} strength must be within [0, 1]")
        if not feature["regions"] or set(feature["regions"]) - set(region_names):
            raise ValueError(f"{name} needs existing region names")
        mask = np.isin(regions, [region_names.index(n) for n in feature["regions"]])
        starts, ends = (line, line) if len(line) == 1 else (line[:-1], line[1:])
        axis = ends - starts
        length2 = (axis * axis).sum(axis=1)
        offset = points[mask][:, None, :] - starts[None, :, :]
        t = np.clip((offset * axis).sum(axis=2) / np.where(length2 > 0, length2, 1), 0, 1)
        distance = np.linalg.norm(offset - t[:, :, None] * axis, axis=2).min(axis=1)
        inner, outer = feature["inner_m"], feature["outer_m"]
        w = np.zeros(len(points))
        w[mask] = [strength * radial_weight(float(d), inner, outer) for d in distance]
        weights[kind] = 1 - (1 - weights[kind]) * (1 - w)
        support[name] = int(np.count_nonzero(w))
    return weights["bony"], weights["retaining"], support


def tissue_maps(proxy_arrays, region_names, priors=None, features=(), fat_m=None):
    points = np.asarray(proxy_arrays["body_surface"], dtype=np.float64)
    regions = np.asarray(proxy_arrays["body_region"])
    joints = np.asarray(proxy_arrays["joint_positions"], dtype=np.float64)
    parents, structural, joint_regions = (np.asarray(proxy_arrays[k]) for k in
                                          ("joint_parent", "joint_structural_mask", "joint_region"))
    if (points.ndim != 2 or points.shape[1] != 3 or not np.isfinite(points).all()
            or regions.shape != (len(points),) or regions.dtype.kind not in "iu"
            or np.any(regions < 0) or np.any(regions >= len(region_names))):
        raise ValueError("Proxy vertices or regions are invalid")
    if (joints.ndim != 2 or joints.shape[1] != 3 or not np.isfinite(joints).all()
            or any(a.shape != (len(joints),) for a in (parents, structural, joint_regions))
            or np.any(parents >= len(joints)) or np.any(joint_regions >= len(region_names))):
        raise ValueError("Proxy rig arrays are invalid")
    unknown = {_base(n) for n in region_names} - set(DEFAULT_PRIORS)
    if unknown:
        raise ValueError(f"No tissue prior for regions: {sorted(unknown)}")
    table = _priors(priors or {})
    starts, ends, segment_regions = bone_segments(joints, parents, structural.astype(bool), joint_regions)
    distance, segment, fallback = bone_distance(points, regions, region_names, starts, ends, segment_regions)
    thickness, counts = layers(distance, regions, region_names, table, fat_m)
    bony, retaining, support = feature_weights(points, regions, region_names, features)
    anchor = 1 - (1 - bony) * (1 - retaining)
    depth_ramp = np.array([smootherstep(d / MOBILE_DEPTH_M) for d in thickness["soft_depth_m"]])
    arrays = dict(bone_distance_m=distance, bone_segment=segment, **thickness,
                  bony_weight=bony, retaining_weight=retaining, anchor_weight=anchor,
                  mobility=(1 - anchor) * depth_ramp)
    report = dict(vertices=len(points), bone_segments=len(starts), all_bone_fallback_regions=fallback,
                  feature_support=support, priors=table, mobile_depth_m=MOBILE_DEPTH_M, **counts)
    return arrays, report


def _write_preview(path, points, faces, values, high):
    """Blue (low) to yellow (high) vertex colors on the proxy."""
    t = np.clip(values / high, 0, 1)[:, None]
    colors = np.rint((1 - t) * [40, 70, 160] + t * [245, 210, 60]).astype(np.uint8)
    with path.open("x", encoding="ascii") as ply:
        ply.write(f"ply\nformat ascii 1.0\nelement vertex {len(points)}\n"
                  "property float x\nproperty float y\nproperty float z\n"
                  "property uchar red\nproperty uchar green\nproperty uchar blue\n"
                  f"element face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n")
        for point, color in zip(points, colors):
            ply.write(" ".join([*(f"{v:.9g}" for v in point), *(str(v) for v in color)]) + "\n")
        for a, b, c in faces:
            ply.write(f"3 {a} {b} {c}\n")


def export(proxy, out, settings=None, fat=None):
    """settings: gs.tissue_features.v1 JSON. fat: NPZ with fat_m per vertex."""
    proxy, out = Path(proxy), Path(out)
    metadata = proxy.with_suffix(".json")
    sources = [proxy, metadata] + [Path(p) for p in (settings, fat) if p is not None]
    hashes = [digest(p) for p in sources]
    meta = json.loads(metadata.read_text(encoding="utf-8-sig"))
    if meta["schema"] != "sphysics.physics_proxy.v1":
        raise ValueError("Unexpected proxy schema")
    priors, features = {}, []
    if settings is not None:
        authored = json.loads(Path(settings).read_text(encoding="utf-8-sig"))
        if authored["schema"] != "gs.tissue_features.v1":
            raise ValueError("Unexpected settings schema")
        if authored["proxy_sha256"] != hashes[0]:
            raise ValueError("Settings refer to a different proxy revision")
        priors, features = authored.get("priors", {}), authored.get("features", [])
    fat_m = None
    if fat is not None:
        with np.load(fat, allow_pickle=False) as data:
            if str(data["proxy_sha256"]) != hashes[0]:
                raise ValueError("Fat thickness refers to a different proxy revision")
            fat_m = data["fat_m"]
    keys = ("body_surface", "body_faces", "body_region", "joint_positions",
            "joint_parent", "joint_structural_mask", "joint_region")
    with np.load(proxy, allow_pickle=False) as data:
        source = {key: data[key] for key in keys}
    points, faces = source["body_surface"], source["body_faces"]
    if (len(points) != meta["body_vertex_count"] or faces.ndim != 2 or faces.shape[1] != 3
            or faces.dtype.kind not in "iu" or np.any(faces < 0) or np.any(faces >= len(points))):
        raise ValueError("Proxy topology disagrees with metadata")
    arrays, report = tissue_maps(source, meta["region_names"], priors, features, fat_m)
    if hashes != [digest(p) for p in sources]:
        raise ValueError("Sources changed while reading them")

    out.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(out / "tissue_maps.npz", proxy_sha256=hashes[0], **arrays)
    _write_preview(out / "soft_depth_preview.ply", points, faces, arrays["soft_depth_m"], .06)
    _write_preview(out / "mobility_preview.ply", points, faces, arrays["mobility"], 1.0)
    report = dict(schema="gs.tissue_maps.v1", status="diagnostic_only",
                  material_kind="illustrative_prior" if fat is None else "illustrative_prior_with_external_fat",
                  proxy_sha256=hashes[0], source_sha256=hashes,
                  metric_validated=False, geometry_published=False, **report)
    (out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proxy", type=Path, required=True, help="physics_proxy.npz from the Baker")
    parser.add_argument("--out", type=Path, required=True, help="new directory")
    parser.add_argument("--settings", type=Path, help="gs.tissue_features.v1 JSON")
    parser.add_argument("--fat", type=Path, help="NPZ with fat_m and proxy_sha256")
    args = parser.parse_args()
    print(json.dumps(export(args.proxy, args.out, args.settings, args.fat), indent=2))
