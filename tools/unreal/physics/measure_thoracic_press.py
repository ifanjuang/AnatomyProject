"""Measure the thoracic fixture marker in the common UE placement frame."""

import argparse
import json
from pathlib import Path

import numpy as np

from newton_case_runner import digest
from thoracic_press_fixture import ue_cm


TRACE_HEADER = "time_s,x_cm,y_cm,z_cm,max_fixed_drift_cm"
COMPARISON_HEADER = ("time_s,reference_x_mm,reference_y_mm,reference_z_mm,"
                     "candidate_x_mm,candidate_y_mm,candidate_z_mm,absolute_error_mm,dynamic_error_mm")
RETURN_TOLERANCE_MM = .2


def read_trace(path):
    with Path(path).open(encoding="utf-8-sig") as stream:
        if stream.readline().strip() != TRACE_HEADER:
            raise ValueError(f"Expected CSV header {TRACE_HEADER}")
        return np.loadtxt(stream, delimiter=",", ndmin=2)


def trace_from_newton(fixture, speed, rollout, settings):
    volume = fixture / "volume.npz"
    trajectory = fixture / f"sonde-{speed}-si.csv"
    report = json.loads((rollout / "report.json").read_text(encoding="utf-8"))
    if not (report["completed"] and report["active_contact_candidates_observed"]
            and report["case_sha256"] == digest(volume) and report["trajectory_sha256"] == digest(trajectory)):
        raise ValueError("Newton rollout is incomplete or comes from a different case or trajectory")
    with np.load(volume, allow_pickle=False) as case, np.load(rollout / "press.npz", allow_pickle=False) as run:
        nodes = run["positions"]
        rest, pinned = case["rest"], case["pinned"]
        if nodes.shape[1:] != rest.shape or not np.array_equal(run["tets"], case["tets"]):
            raise ValueError("Newton rollout changes the fixture topology or indexing")
        drift = np.linalg.norm(nodes[:, pinned] - rest[pinned], axis=2).max(axis=1)
        return np.column_stack((run["times"], ue_cm(nodes[:, settings["tip_node"]]), drift * 100))


def measure(trace, settings, speed):
    expected_count = settings["release_end"][speed] + settings["observation_steps"] + 1
    hz = settings["sample_hz"]
    time = np.arange(expected_count) / hz
    if (trace.shape != (expected_count, 5) or not np.isfinite(trace).all() or np.any(trace[:, 4] < 0)
            or not np.allclose(trace[:, 0], time, rtol=0, atol=1e-8)):
        raise ValueError("Marker trace must contain one finite sample per shared simulation step")
    xyz_mm = 10 * trace[:, 1:4]
    settled, release = (settings[k] for k in ("settled_frame", "release_start"))
    release_end = settings["release_end"][speed]
    delta = xyz_mm - xyz_mm[settled]
    recovery = np.linalg.norm(delta[release_end:], axis=1)
    remaining = np.maximum.accumulate(recovery[::-1])[::-1]
    stable = np.flatnonzero(remaining <= RETURN_TOLERANCE_MM)
    return dict(speed=speed, sample_hz=hz, measured_frames=expected_count,
                gravity_sag_mm=float(xyz_mm[0, 2] - xyz_mm[settled, 2]),
                max_marker_motion_last_settling_100ms_mm=float(np.linalg.norm(delta[settled-hz//10:settled], axis=1).max()),
                peak_compression_mm=float(max(0., -delta[settled:release+1, 0].min())),
                compression_end_of_hold_mm=float(-delta[release, 0]),
                peak_rebound_after_retreat_mm=float(max(0., delta[release_end:, 0].max())),
                return_tolerance_mm=RETURN_TOLERANCE_MM,
                return_after_retreat_ms=float(stable[0]*1000/hz) if len(stable) else None,
                final_offset_mm=float(recovery[-1]), max_fixed_drift_mm=float(trace[:, 4].max() * 10))


def compare_traces(reference, candidate, settings, speed):
    """Use synchronized simulation times and keep native candidate sampling visible."""
    reference_metrics = measure(reference, settings, speed)
    hz = settings["sample_hz"]
    end = reference[-1, 0]
    time_tolerance = 1e-8
    if (candidate.ndim != 2 or candidate.shape[1] != 5 or len(candidate) < 2
            or not np.isfinite(candidate).all() or np.any(candidate[:, 4] < 0)):
        raise ValueError("Candidate trace must contain finite UE marker positions and anchor drift")
    time = candidate[:, 0]
    if (abs(time[0]) > time_tolerance or np.any(np.diff(time) <= 0)
            or time[-1] < end - time_tolerance):
        raise ValueError("Candidate times must increase from the shared start and cover the full protocol")
    settled, loaded, release = (settings[name] / hz for name in ("settled_frame", "loaded_frame", "release_start"))
    retreat = settings["release_end"][speed] / hz

    # Keep one sample just past the reference endpoint for interpolation when needed.
    last_sample = min(np.searchsorted(time, end, side="left") + 1, len(time))
    candidate = candidate[:last_sample]
    time = candidate[:, 0]
    steps = np.diff(time)
    candidate_grid = float(np.median(steps)) > 1/hz + time_tolerance
    grid = time[(time >= 0.) & (time <= end)] if candidate_grid else reference[:, 0]

    def marker_mm(trace, t):
        return 10 * np.stack([np.interp(t, trace[:, 0], trace[:, col]) for col in (1, 2, 3)], axis=-1)

    # Offsets at rest are kept in the report and removed only from the dynamic error.
    ref_rest = marker_mm(reference, settled)
    cand_rest = marker_mm(candidate, settled)
    ref_xyz = marker_mm(reference, grid)
    cand_xyz = marker_mm(candidate, grid)
    error_absolute = np.linalg.norm(cand_xyz - ref_xyz, axis=1)
    error_dynamic = np.linalg.norm((cand_xyz - cand_rest) - (ref_xyz - ref_rest), axis=1)
    phase_errors = {}
    for label, lo, hi in (("settling", 0., settled), ("approach", settled, loaded),
                           ("hold", loaded, release), ("retreat", release, retreat),
                           ("recovery", retreat, float("inf"))):
        phase = (grid >= lo) & (grid < hi)
        errors = error_dynamic[phase]
        phase_errors[label] = dict(samples=len(errors), rms_dynamic_mm=float(np.sqrt(np.mean(errors**2)))
                                   if len(errors) else None)

    measured = candidate[time <= end + time_tolerance]
    time = measured[:, 0]
    relative = measured[:, 1:4] * 10 - cand_rest
    compression = relative[(time >= settled - time_tolerance) & (time <= release + time_tolerance), 0]
    recovery_mask = time >= retreat - time_tolerance
    recovery = relative[recovery_mask]
    within = np.linalg.norm(recovery, axis=1) <= RETURN_TOLERANCE_MM
    stable = np.flatnonzero(np.logical_and.accumulate(within[::-1])[::-1])
    comparison = dict(
        schema="gs.thoracic_trace_comparison.v1", speed=speed, fixture_cells=settings["cells"],
        fixture_lateral_symmetry=settings.get("lateral_symmetry", False),
        status="diagnostic_comparison", chaos_flesh_verified=False,
        comparison_grid="candidate" if candidate_grid else "reference", comparison_samples=len(grid),
        candidate_median_hz=float(1/np.median(steps)), candidate_max_gap_ms=float(1000*steps.max()),
        initial_marker_offset_mm=float(np.linalg.norm(marker_mm(candidate, 0.) - marker_mm(reference, 0.))),
        rest_marker_offset_mm=float(np.linalg.norm(cand_rest - ref_rest)),
        reference=reference_metrics,
        candidate=dict(measured_frames=len(measured), gravity_sag_mm=float(10*candidate[0, 3] - cand_rest[2]),
                       peak_compression_mm=float(max(0., -compression.min())) if len(compression) else None,
                       peak_rebound_after_retreat_mm=float(max(0., recovery[:, 0].max())) if len(recovery) else None,
                       return_after_retreat_ms=float(max(0., time[recovery_mask][stable[0]]-retreat)*1000)
                       if len(stable) else None,
                       max_fixed_drift_mm=float(10 * measured[:, 4].max())),
        absolute_rms_mm=float(np.sqrt(np.mean(error_absolute**2))),
        dynamic_rms_mm=float(np.sqrt(np.mean(error_dynamic**2))), phase_errors=phase_errors,
    )
    curves = np.column_stack((grid, ref_xyz, cand_xyz, error_absolute, error_dynamic))
    return comparison, curves


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--speed", choices=("rapide", "lent"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--trace", type=Path, help="Marker measured in UE centimeters")
    source.add_argument("--newton", type=Path, help="Newton rollout directory")
    parser.add_argument("--reference", type=Path, help="Reference marker CSV for comparison with --trace")
    args = parser.parse_args()
    if args.reference and not args.trace:
        parser.error("--reference requires --trace")
    settings = json.loads((args.fixture / "fixture.json").read_text(encoding="utf-8"))
    if args.reference:
        hashes = digest(args.reference), digest(args.trace)
        comparison, curves = compare_traces(read_trace(args.reference), read_trace(args.trace), settings, args.speed)
        if hashes != (digest(args.reference), digest(args.trace)):
            raise RuntimeError("A marker CSV changed while being read")
        comparison.update(reference_sha256=hashes[0], candidate_sha256=hashes[1])
        args.out.mkdir(parents=True, exist_ok=False)
        np.savetxt(args.out / "courbes-comparees.csv", curves, fmt="%.10f", delimiter=",",
                   header=COMPARISON_HEADER, comments="")
        result = json.dumps(comparison, indent=2, allow_nan=False)
        (args.out / "comparaison.json").write_text(result + "\n", encoding="utf-8")
        print(result)
        raise SystemExit(0)
    if args.newton:
        trace = trace_from_newton(args.fixture, args.speed, args.newton, settings)
    else:
        trace = read_trace(args.trace)
    metrics = measure(trace, settings, args.speed)
    args.out.mkdir(parents=True, exist_ok=False)
    np.savetxt(args.out / "repere.csv", trace, fmt="%.10f", delimiter=",", header=TRACE_HEADER, comments="")
    (args.out / "mesures.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
