"""Measure vertical compression, lateral bulging and free rebound on Newton CPU."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from nedo_case import compression_case, validate_case
from newton_case_runner import mechanical_parameters, run


def benchmark(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for poisson in (.40, .48):
        case = compression_case(steps=120, cells=4, strain=.15)
        case["poisson"] = poisson
        case["young"].fill(20000.)
        case["density"].fill(1000.)
        tag = f"poisson-{poisson:.2f}"
        frames, _, _ = _run_stage(case, out, tag, 40.)
        final = frames[-1]
        rest, tets = case["rest"], case["tets"]
        midplane = np.isclose(rest[:, 1], .03)
        width_x, _, width_z = np.ptp(final[midplane], axis=0) * 1000
        rest_volume = mechanical_parameters(case)[3].sum()
        final_volume = np.linalg.det(final[tets[:, 1:]] - final[tets[:, :1]]).sum() / 6
        rows.append(dict(poisson=poisson, height_mm=float(np.ptp(final[:, 1]) * 1000),
                         midplane_width_x_mm=float(width_x), midplane_width_z_mm=float(width_z),
                         volume_retained_percent=float(100 * final_volume / rest_volume)))
    with (out / "lateral-bulge.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    return rows


def release_case(case, compressed_frames, steps):
    """Keep the compressed state and its estimated velocity, with the top freed."""
    rest = case["rest"]
    initial = np.asarray(compressed_frames[-1], dtype=np.float64)
    previous = np.asarray(compressed_frames[-2], dtype=np.float64)
    pinned = rest[:, 1] == rest[:, 1].min()
    velocity = (initial - previous) / case["dt"]
    velocity[pinned] = 0.
    return validate_case(dict(case, initial=initial, velocity=velocity, pinned=pinned,
                              pin_targets=np.repeat(initial[pinned][None], steps + 1, axis=0)))


def _run_stage(case, out, tag, damping):
    path = out / f"{tag}.npz"
    np.savez(path, **case)
    report = run(path, out / tag, iterations=60, device_name="cpu", gravity=0.,
                 damping_by_region={0: damping, 1: damping})
    if not report["accepted"]:
        raise RuntimeError(f"{tag}: {report['failure']}")
    with np.load(out / tag / "mechanical_rollout.npz", allow_pickle=False) as rollout:
        return rollout["positions"], rollout["times"], report["diagnostics"]


def benchmark_release(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    case = compression_case(steps=120, cells=4, strain=.15)
    case["poisson"] = .48
    case["young"].fill(20000.)
    case["density"].fill(1000.)
    targets = case["pin_targets"]
    case["pin_targets"] = np.concatenate([targets, np.repeat(targets[-1:], 120, axis=0)])
    compressed, _, _ = _run_stage(case, out, "compression-and-hold", 40.)
    release = release_case(case, compressed, steps=180)
    rest, tets = case["rest"], case["tets"]
    top = rest[:, 1] == rest[:, 1].max()
    middle = np.isclose(rest[:, 1], .03)
    rest_top = rest[top, 1].mean()
    rest_volume = mechanical_parameters(case)[3].sum()
    rows = []
    summary = {
        "solver": "Newton CPU", "poisson": case["poisson"],
        "initial_max_speed_mm_s": float(np.linalg.norm(release["velocity"], axis=1).max() * 1000),
        "release": [],
    }
    for damping in (40., 160.):
        positions, times, diagnostics = _run_stage(release, out, f"release-{damping:g}", damping)
        top_motion = (positions[:, top, 1].astype(np.float64).mean(axis=1) - rest_top) * 1000
        widths = np.ptp(positions[:, middle, :], axis=1) * 1000
        vertices = positions[:, tets].astype(np.float64)
        volumes = np.linalg.det(vertices[:, :, 1:] - vertices[:, :, :1]).sum(axis=1) / 6
        for i, time in enumerate(times):
            rows.append(dict(damping_pa_s=damping, time_s=float(time),
                             top_offset_mm=float(top_motion[i]),
                             midplane_width_x_mm=float(widths[i, 0]),
                             midplane_width_z_mm=float(widths[i, 2]),
                             volume_retained_percent=float(100 * volumes[i] / rest_volume)))
        summary["release"].append(dict(damping_pa_s=damping,
                                       peak_overshoot_mm=max(0., float(top_motion.max())),
                                       final_top_offset_mm=float(top_motion[-1]),
                                       min_tet_volume_ratio=min(frame["summary"]["min_j"] for frame in diagnostics),
                                       max_base_drift_mm=1000 * max(frame["max_pin_error_m"] for frame in diagnostics)))
    with (out / "release-curves.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    (out / "release-summary.json").write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n",
                                               encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--release", action="store_true", help="Compare rebound after removing the upper constraint")
    args = parser.parse_args()
    print(benchmark_release(args.out) if args.release else benchmark(args.out))
