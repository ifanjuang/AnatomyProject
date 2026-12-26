"""Recover a gravity-free rest shape from a shape observed under gravity.

Static equilibrium is solved directly (Newton-Raphson on linear tetrahedra,
stable neo-Hookean, NumPy only), then the rest nodes are corrected by the error
with the observed shape (Sellier's fixed point). One pose cannot give stiffness;
a second pose (lying on the back) is used to choose it. Synthetic volumes only. Optional third orientation for held-out evaluation.
"""
import argparse
import json
from pathlib import Path

import numpy as np

from blind_recovery import DENSITY, POISSON, SHAPES, mesh, rmse_mm

STANDING = (0.0, -9.81, 0.0)
SUPINE = (0.0, 0.0, -9.81)  # the chest dome protrudes along +Z


def tet_volumes(points, tets):
    edges = (points[tets[:, 1:]] - points[tets[:, :1]]).transpose(0, 2, 1)
    return np.linalg.det(edges) / 6


def _cofactor(f):
    a, b, c = f[..., 0], f[..., 1], f[..., 2]
    return np.stack((np.cross(b, c), np.cross(c, a), np.cross(a, b)), axis=-1)


class Body:
    """Elastic body of given rest shape; same energy as Newton's VBD tetrahedra."""

    def __init__(self, rest, tets, pinned, young, gravity):
        edges = (rest[tets[:, 1:]] - rest[tets[:, :1]]).transpose(0, 2, 1)
        inverse = np.linalg.inv(edges)
        self.volume = np.linalg.det(edges) / 6
        if np.any(self.volume <= 0):
            raise ValueError("Inverted rest element")
        # F = sum over the four corners of position outer gradient.
        self.gradient = np.concatenate((-inverse.sum(axis=1, keepdims=True), inverse), axis=1)
        self.tets, self.free = tets, np.repeat(~pinned, 3)
        self.mu = young / (2 * (1 + POISSON))
        self.lam = young * POISSON / ((1 + POISSON) * (1 - 2 * POISSON)) + self.mu
        self.alpha = 1 + self.mu / self.lam
        load = np.zeros_like(rest)
        for corner in range(4):
            np.add.at(load, tets[:, corner], DENSITY * self.volume[:, None] / 4 * np.asarray(gravity))
        self.load = load
        self.dofs = (3 * tets[:, :, None] + np.arange(3)).reshape(len(tets), 12)
        # 12 unit nodal displacements per element, as deformation gradient changes.
        basis = np.eye(12).reshape(12, 4, 3)
        self.dF = np.einsum("kai,eaj->ekij", basis, self.gradient)

    def deformation(self, x):
        return np.einsum("eai,eaj->eij", x[self.tets], self.gradient)

    def energy(self, x):
        f = self.deformation(x)
        j = np.linalg.det(f)
        density = .5 * self.mu * (np.sum(f * f, axis=(1, 2)) - 3) + .5 * self.lam * (j - self.alpha) ** 2
        return float(np.sum(self.volume * density) - np.sum(self.load * x))

    def derivatives(self, x):
        f = self.deformation(x)
        j = np.linalg.det(f)
        cof = _cofactor(f)
        stress = self.mu * f + (self.lam * (j - self.alpha))[:, None, None] * cof
        force = np.einsum("e,eij,eaj->eai", self.volume, stress, self.gradient)
        gradient = -self.load.copy()
        np.add.at(gradient, self.tets, force)
        d = self.dF
        a, b, c = (f[:, None, :, i] for i in range(3))
        da, db, dc = (d[..., i] for i in range(3))
        d_cof = np.stack((np.cross(db, c) + np.cross(b, dc), np.cross(dc, a) + np.cross(c, da),
                          np.cross(da, b) + np.cross(a, db)), axis=-1)
        d_stress = (self.mu * d + self.lam * np.einsum("eij,ekij->ek", cof, d)[:, :, None, None] * cof[:, None]
                    + (self.lam * (j - self.alpha))[:, None, None, None] * d_cof)
        blocks = np.einsum("e,ekij,elij->ekl", self.volume, d, d_stress)
        hessian = np.zeros((x.size, x.size))
        np.add.at(hessian, (self.dofs[:, :, None], self.dofs[:, None, :]), blocks)
        return gradient.ravel(), hessian


def settle(rest, tets, pinned, young, gravity, *, start=None, tolerance=1e-9, max_steps=200):
    """Static equilibrium of `rest` under gravity, pinned nodes held at rest."""
    body = Body(rest, tets, pinned, young, gravity)
    x = rest.copy() if start is None else np.where(pinned[:, None], rest, start)
    free, damping = body.free, 0.0
    for _ in range(max_steps):
        gradient, hessian = body.derivatives(x)
        g = gradient[free]
        if np.abs(g).max() < tolerance:
            return x
        h = hessian[np.ix_(free, free)]
        while True:  # raise the diagonal until the step goes downhill
            try:
                np.linalg.cholesky(h + damping * np.eye(len(g)))
                break
            except np.linalg.LinAlgError:
                damping = max(damping * 10, 1e-3 * np.abs(np.diag(h)).mean())
        step = np.zeros(x.size)
        step[free] = -np.linalg.solve(h + damping * np.eye(len(g)), g)
        before, scale = body.energy(x), 1.0
        while True:
            trial = x + scale * step.reshape(x.shape)
            if np.all(tet_volumes(trial, tets) > 0) and body.energy(trial) <= before + 1e-12:
                break
            scale /= 2
            if scale < 1e-6:
                raise RuntimeError("Line search failed")
        x, damping = trial, damping / 10
    raise RuntimeError("Shape did not settle")


def unload(observed, tets, pinned, young, *, gravity=STANDING, alpha=1.0, rounds=60, goal_mm=0.01):
    """Rest shape that sags into `observed`; returns it with the residual history (mm)."""
    rest, history = observed.copy(), []
    for _ in range(rounds):
        loaded = settle(rest, tets, pinned, young, gravity)
        history.append(rmse_mm(loaded, observed))
        if history[-1] < goal_mm:
            break
        if len(history) > 1 and history[-1] > history[-2]:
            alpha /= 2  # overshoot: shorten the next corrections
        step = alpha
        while True:
            trial = rest + step * np.where(pinned[:, None], 0.0, observed - loaded)
            if np.all(tet_volumes(trial, tets) > 0):
                break
            step /= 2
            if step < .02:
                raise RuntimeError("Rest shape would invert elements")
        rest = trial
    return rest, history


def smooth_error(points, rms_mm, rng, wavelength=.08):
    """Spatially smooth scan and registration error with the requested RMS."""
    waves = rng.normal(0, 2 * np.pi / wavelength, (8, 3))
    phase = rng.uniform(0, 2 * np.pi, 8)
    field = np.sin(points @ waves.T + phase) @ rng.normal(0, 1, (8, 3))
    norm = np.sqrt(np.mean(np.sum(field ** 2, axis=1)))
    return field * (rms_mm / 1000 / norm)


def run(out, young=10000.0, noise_mm=0.0, seed=1, *, shape="chest", margin_mm=None, candidates_pa=None):
    if not np.isfinite(young) or young <= 0 or not np.isfinite(noise_mm) or noise_mm < 0:
        raise ValueError("Invalid stiffness or noise")
    if margin_mm is not None and (not np.isfinite(margin_mm) or margin_mm < 0):
        raise ValueError("Expected a finite nonnegative comparison margin in mm")
    if candidates_pa is None:
        candidates_pa = [young * factor for factor in (0.5, 0.67, 0.8, 1.0, 1.25, 1.5, 2.0)]
    if (not len(candidates_pa) or len(set(candidates_pa)) != len(candidates_pa)
            or any(not np.isfinite(x) or x <= 0 for x in candidates_pa)):
        raise ValueError("Expected distinct positive finite candidates in Pa")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    rest, tets, pinned, grid = mesh(shape, SHAPES[shape][1])
    surface = np.unique(grid[:, :, -1])
    rng = np.random.default_rng(seed)

    def scan(gravity):
        points = settle(rest, tets, pinned, young, gravity)
        return points + np.where(pinned[:, None], 0.0, smooth_error(points, noise_mm, rng))

    standing, supine = scan(STANDING), scan(SUPINE)
    report = dict(schema="gs.gravity_free.v1", status="synthetic_only", young_true_pa=young,
                  noise_mm=noise_mm, standing_vs_rest_mm=rmse_mm(standing[surface], rest[surface]),
                  trials=[])
    candidates = {}
    report.update(shape=shape, seed=seed)
    for modulus in candidates_pa:
        trial = dict(young_pa=modulus)
        try:
            found, history = unload(standing, tets, pinned, modulus)
            if history[-1] >= .01:
                raise RuntimeError("Unloading did not converge")
            predicted = settle(found, tets, pinned, modulus, SUPINE)
            candidates[trial["young_pa"]] = found
            trial.update(standing_residual_mm=history[-1], rounds=len(history),
                         rest_error_mm=rmse_mm(found[surface], rest[surface]),
                         supine_error_mm=rmse_mm(predicted[surface], supine[surface]))
        except (RuntimeError, ValueError) as error:
            trial["failure"] = str(error)
        report["trials"].append(trial)
        print(json.dumps(trial), flush=True)
    solved = [t for t in report["trials"] if "failure" not in t]
    report["chosen_young_pa"] = min(solved, key=lambda t: t["supine_error_mm"])["young_pa"] if solved else None
    if margin_mm is not None:
        # Freeze the candidate set before generating the third scan.
        cutoff = min((t["supine_error_mm"] for t in solved), default=0.0) + margin_mm
        plausible = [t["young_pa"] for t in solved if t["supine_error_mm"] <= cutoff]
        check = dict(margin_mm=margin_mm, compatible_pa=plausible,
                     selection="none" if not plausible else "unique" if len(plausible) == 1 else "ambiguous",
                     gravity_m_s2=[9.81, 0.0, 0.0], predictions=[])
        report["holdout"] = check
        if plausible:
            target = scan(check["gravity_m_s2"])
            for modulus in plausible:
                item = dict(young_pa=modulus)
                try:
                    test = settle(candidates[modulus], tets, pinned, modulus, check["gravity_m_s2"])
                    item["surface_rmse_mm"] = rmse_mm(test[surface], target[surface])
                except (ValueError, RuntimeError) as error:
                    item["failure"] = str(error)
                check["predictions"].append(item)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory")
    parser.add_argument("--young", type=float, default=10000.0, help="true stiffness in Pa")
    parser.add_argument("--noise-mm", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--shape", choices=sorted(SHAPES), default="chest")
    parser.add_argument("--margin-mm", type=float, help="retain near ties in pose 2 and evaluate on pose 3")
    parser.add_argument("--candidates-pa", type=float, nargs="+", help="fixed grid independent of synthetic truth")
    args = parser.parse_args()
    result = run(args.out, args.young, args.noise_mm, args.seed,
                 shape=args.shape, margin_mm=args.margin_mm, candidates_pa=args.candidates_pa)
    print(json.dumps(result.get("holdout", result["chosen_young_pa"])))
