"""Measure the thoracic fixture marker in the common UE placement frame."""

import argparse
import json
from pathlib import Path

import numpy as np

from newton_case_runner import digest
from thoracic_press_fixture import ue_cm


TRACE_HEADER = "time_s,x_cm,y_cm,z_cm,max_fixed_drift_cm"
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--speed", choices=("rapide", "lent"), required=True)
    parser.add_argument("--out", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--trace", type=Path, help="Marker measured in UE centimeters")
    source.add_argument("--newton", type=Path, help="Newton rollout directory")
    args = parser.parse_args()
    settings = json.loads((args.fixture / "fixture.json").read_text(encoding="utf-8"))
    if args.newton:
        trace = trace_from_newton(args.fixture, args.speed, args.newton, settings)
    else:
        trace = read_trace(args.trace)
    metrics = measure(trace, settings, args.speed)
    args.out.mkdir(parents=True, exist_ok=False)
    np.savetxt(args.out / "repere.csv", trace, fmt="%.10f", delimiter=",", header=TRACE_HEADER, comments="")
    (args.out / "mesures.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(metrics, indent=2))
