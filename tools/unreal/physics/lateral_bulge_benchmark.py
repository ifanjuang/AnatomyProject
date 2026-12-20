"""Reproduce the Newton CPU benchmark for vertical compression and lateral bulging."""

import argparse
import csv
from pathlib import Path

import numpy as np

from nedo_case import compression_case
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
        path = out / f"{tag}.npz"
        np.savez(path, **case)
        report = run(path, out / tag, iterations=60, device_name="cpu", gravity=0.,
                     damping_by_region={0: 40., 1: 40.})
        if not report["accepted"]:
            raise RuntimeError(f"{tag}: {report['failure']}")
        with np.load(out / tag / "mechanical_rollout.npz", allow_pickle=False) as rollout:
            final = rollout["positions"][-1]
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    print(benchmark(parser.parse_args().out))
