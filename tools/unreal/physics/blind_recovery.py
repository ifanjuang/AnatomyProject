"""Blind parameter recovery on synthetic arm, shoulder and chest soft volumes.

A hidden "truth" (finer mesh, smaller time step, noisy markers) is generated
from random stiffness and damping. The fit sees only the markers of one motion,
then is judged on a motion it never saw. Synthetic only: nothing here says
anything about human tissue values.
"""
import argparse
import json
import math
from pathlib import Path
import time

import numpy as np

from nedo_case import SCHEMA, validate_case
from newton_case_runner import NEWTON_VERSION, mechanical_parameters
from tissue_field import Tissue
from volume_fixture import build

DENSITY = 1000.0
POISSON = 0.45
FPS = 60
# VBD is under-converged with few iterations and high damping: see BlindRecovery.md.
FIT_SOLVER = dict(substeps=8, iterations=48)
TRUTH_SOLVER = dict(substeps=32, iterations=24)
BOUNDS = {"young_pa": (4000.0, 60000.0), "damping_pa_s": (5.0, 400.0)}


def _arm(u, v, w):
    """Full sleeve around a 15 mm bone, axis X, outer radius 45 mm."""
    angle = 2 * np.pi * v
    r = .015 + w * .030
    return np.stack((u * .20, r * np.cos(angle), r * np.sin(angle)), axis=1)


def _shoulder(u, v, w):
    """Lateral cap over a 22 mm joint head, pointing +X."""
    azimuth, elevation = (u - .5) * np.radians(130), (v - .5) * np.radians(120)
    r = .022 + w * .033
    return np.stack((r * np.cos(elevation) * np.cos(azimuth), r * np.sin(elevation),
                     -r * np.cos(elevation) * np.sin(azimuth)), axis=1)


def _chest(u, v, w):
    """Dome of 60 mm protruding +Z from a flat wall of radius 65 mm."""
    a, b = 2 * u - 1, 2 * v - 1
    x, y = a * np.sqrt(1 - b * b / 2), b * np.sqrt(1 - a * a / 2)
    height = .008 + .052 * np.sqrt(np.clip(1 - x * x - y * y, 0, 1))
    return np.stack((.065 * x, .065 * y, w * height), axis=1)


# name -> (map from parametric (u, v, w), cells for the fit, cells for the truth, closed in v)
SHAPES = {
    "arm": (_arm, (8, 12, 3), (12, 18, 4), True),
    "shoulder": (_shoulder, (6, 6, 3), (10, 10, 4), False),
    "chest": (_chest, (8, 8, 3), (12, 12, 5), False),
}


def mesh(name, cells):
    """Tetrahedral volume, its parametric grid and the pinned (bone side) nodes."""
    mapping, _, _, closed = SHAPES[name]
    nodes, _, elements = build(*cells, (1.0, 1.0, 1.0), Tissue(1., 1., 1., 1., 0., 0.))
    parametric = np.asarray(nodes, dtype=np.float64)
    points = mapping(*parametric.T)
    tets = np.asarray([e.indices for e in elements], dtype=np.int64)
    ids = np.arange(len(points))
    if closed:  # v = 0 and v = 1 are the same nodes
        _, first, inverse = np.unique(np.round(points, 9), axis=0, return_index=True, return_inverse=True)
        ids = inverse.reshape(-1)
        points, tets = points[first], ids[tets]
    edges = (points[tets[:, 1:]] - points[tets[:, :1]]).transpose(0, 2, 1)
    flipped = np.linalg.det(edges) < 0
    tets[flipped] = tets[flipped][:, [0, 2, 1, 3]]
    pinned = np.zeros(len(points), dtype=bool)
    pinned[ids[np.isclose(parametric[:, 2], 0)]] = True
    grid = ids.reshape(tuple(c + 1 for c in cells))
    return points, tets, pinned, grid


def marker_weights(grid, coords):
    """Node ids and weights for markers given as (u, v) on the free surface."""
    nu, nv = grid.shape[0] - 1, grid.shape[1] - 1
    nodes, weights = np.zeros((len(coords), 4), dtype=np.int64), np.zeros((len(coords), 4))
    for k, (u, v) in enumerate(coords):
        i, j = min(int(u * nu), nu - 1), min(int(v * nv), nv - 1)
        s, t = u * nu - i, v * nv - j
        nodes[k] = grid[i, j, -1], grid[i+1, j, -1], grid[i, j+1, -1], grid[i+1, j+1, -1]
        weights[k] = (1-s)*(1-t), s*(1-t), (1-s)*t, s*t
    return nodes, weights


def marker_coords():
    return [(u, v) for u in np.linspace(.15, .85, 5) for v in np.linspace(.15, .85, 5)]


def base_motion(kind, times):
    """Displacement of the bone side. Gravity is switched on at t = 0 in both.

    Calibration: sideways stroke (+Z, 10 mm). Held out: longer downward stroke
    (-Y, 15 mm), another direction, amplitude and duration.
    """
    axis, size, start, length = {"calibration": (2, .010, .25, .10),
                                 "heldout": (1, -.015, .35, .16)}[kind]
    offset = np.zeros((len(times), 3))
    offset[:, axis] = size * np.sin(.5 * np.pi * np.clip((times - start) / length, 0, 1)) ** 2
    return offset


def simulate(name, cells, params, motion, *, duration=.9, substeps=8, iterations=48):
    """Newton VBD rollout; returns marker positions at FPS, shape (frames, markers, 3)."""
    import importlib.metadata as md
    if md.version("newton") != NEWTON_VERSION:
        raise RuntimeError("Unqualified Newton version")
    import warp as wp
    import newton

    points, tets, pinned, grid = mesh(name, cells)
    frames, dt = int(round(duration * FPS)), 1.0 / (FPS * substeps)
    times = np.arange(frames * substeps + 1) * dt
    offsets = base_motion(motion, times)
    case = validate_case(dict(
        schema=SCHEMA, frame="right_handed_y_up_m", rest=points, initial=points.copy(),
        velocity=np.zeros_like(points), tets=tets, regions=np.zeros(len(tets), dtype=np.int64),
        density=np.full(len(tets), DENSITY), young=np.full(len(tets), params["young_pa"]),
        poisson=POISSON, pinned=pinned, pin_targets=points[pinned][None] + offsets[:2, None, :], dt=dt))
    mass, mu, lam, _ = mechanical_parameters(case)
    builder = newton.ModelBuilder(up_axis=newton.Axis.Y, gravity=wp.vec3(0., -9.81, 0.))
    for i, x in enumerate(points):
        builder.add_particle(pos=wp.vec3(*map(float, x)), vel=wp.vec3(0., 0., 0.),
                             mass=0. if pinned[i] else float(mass[i]))
    for i, ids in enumerate(tets):
        builder.add_tetrahedron(*map(int, ids), k_mu=float(mu[i]), k_lambda=float(lam[i]),
                                k_damp=float(params["damping_pa_s"]))
    builder.color()
    model = builder.finalize(device="cpu")
    solver = newton.solvers.SolverVBD(model, iterations=iterations, particle_enable_self_contact=False)
    state, after, control = model.state(), model.state(), model.control()
    nodes, weights = marker_weights(grid, marker_coords())

    def sample(q):
        return (q[nodes] * weights[:, :, None]).sum(axis=1)

    markers = [sample(points)]
    for step in range(1, len(times)):
        for buffer in (state, after):  # CPU warp arrays share memory with numpy
            buffer.particle_q.numpy()[pinned] = points[pinned] + offsets[step]
            buffer.particle_qd.numpy()[pinned] = (offsets[step] - offsets[step-1]) / dt
        state.clear_forces()
        solver.step(state, after, control, None, dt)
        state, after = after, state
        if step % substeps == 0:
            q = state.particle_q.numpy()
            if not np.isfinite(q).all():
                raise RuntimeError(f"{name}: nonfinite positions")
            markers.append(sample(q.astype(np.float64)))
    return np.array(markers)


def rmse_mm(a, b):
    """Root mean square marker distance in millimetres."""
    return float(np.sqrt(np.mean(np.sum((a - b) ** 2, axis=-1))) * 1000)


def pattern_search(cost, bounds, *, steps=(1.0, .5, .25, .125, .0625)):
    """Derivative-free search in log2 space: coarse grid, then shrinking moves."""
    names = list(bounds)
    low, high = (np.log2([bounds[n][i] for n in names]) for i in (0, 1))
    cache = {}

    def value(x):
        key = tuple(np.round(x, 6))
        if key not in cache:
            cache[key] = cost({n: float(2 ** v) for n, v in zip(names, key)})
        return cache[key]

    starts = [low + (high - low) * np.array([a, b]) for a in (.2, .5, .8) for b in (.25, .75)]
    best = min(starts, key=value)
    for step in steps:
        moved = True
        while moved:
            moved = False
            for axis in range(len(names)):
                for sign in (1, -1):
                    trial = best.copy()
                    trial[axis] = np.clip(trial[axis] + sign * step, low[axis], high[axis])
                    if value(trial) < value(best):
                        best, moved = trial, True
    return {n: float(2 ** v) for n, v in zip(names, best)}, value(best), len(cache)


def draw_truth(seed):
    rng = np.random.default_rng(seed)
    return {name: {key: float(np.exp(rng.uniform(np.log(lo * 1.4), np.log(hi / 1.4))))
                   for key, (lo, hi) in BOUNDS.items()} for name in SHAPES}


def observe(name, params, motion, noise_m, rng):
    """What a camera would give: fine-mesh markers plus independent noise."""
    markers = simulate(name, SHAPES[name][2], params, motion, **TRUTH_SOLVER)
    return markers + rng.normal(0, noise_m, markers.shape)


def fit(name, observed):
    """Recover parameters from the calibration motion only. Never sees the truth."""
    cells = SHAPES[name][1]

    def cost(params):
        return rmse_mm(simulate(name, cells, params, "calibration", **FIT_SOLVER), observed)

    return pattern_search(cost, BOUNDS)


def run(seed, noise_mm, out, shapes=tuple(SHAPES)):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    truth = draw_truth(seed)
    rng = np.random.default_rng(seed + 1)
    observations = {name: {m: observe(name, truth[name], m, noise_mm / 1000, rng)
                           for m in ("calibration", "heldout")} for name in shapes}
    report = dict(schema="gs.blind_recovery.v1", status="synthetic_only", seed=seed, noise_mm=noise_mm,
                  markers=len(marker_coords()), fit_solver=FIT_SOLVER, truth_solver=TRUTH_SOLVER, poisson=POISSON, density=DENSITY, shapes={})
    for name in shapes:
        started = time.perf_counter()
        found, residual, evaluations = fit(name, observations[name]["calibration"])
        # Truth is only read from here on, to score the result.
        held = observations[name]["heldout"]
        predicted = simulate(name, SHAPES[name][1], found, "heldout", **FIT_SOLVER)
        oracle = simulate(name, SHAPES[name][1], truth[name], "heldout", **FIT_SOLVER)
        times = np.arange(len(held)) / FPS
        skinning = predicted[0][None] + base_motion("heldout", times)[:, None, :]
        report["shapes"][name] = dict(
            truth=truth[name], found=found,
            ratio={k: found[k] / truth[name][k] for k in found},
            calibration_rmse_mm=residual,
            heldout_rmse_mm=rmse_mm(predicted, held),
            heldout_with_true_parameters_mm=rmse_mm(oracle, held),
            heldout_skinning_only_mm=rmse_mm(skinning, held),
            evaluations=evaluations, seconds=round(time.perf_counter() - started, 1))
        print(name, json.dumps(report["shapes"][name]), flush=True)
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--noise-mm", type=float, default=1.0)
    parser.add_argument("--shapes", nargs="+", choices=list(SHAPES), default=list(SHAPES))
    args = parser.parse_args()
    run(args.seed, args.noise_mm, args.out, tuple(args.shapes))
