"""Quasistatic frictionless contact between two identical mirrored synthetic volumes.

Symmetry reduces the second volume to a unilateral bound on all nodes.
Only valid for mirrored loading and gravity tangent to the symmetry plane.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

from blind_recovery import mesh
from gravity_free import Body, _cofactor, STANDING
from layered_press import Profile
from tissue_field import layer_weights
from material_field import blend

REGIONS = {"arm": ("Bras postérieur", (4, 12, 4)),
           "glute": ("Région fessière", (6, 6, 4)),
           "chest": ("Poitrine", (6, 6, 4))}


def proxy(region, fine=False):
    cells = REGIONS[region][1]
    if fine:
        cells = tuple(n + (4 if n == 12 else 2) for n in cells)
    x, t, pin, grid = mesh("arm" if region == "arm" else "chest", cells)
    if region == "glute":
        x *= [1.45, 1.38, 1.25]  # wider synthetic dome
    if region == "arm":
        # Present the posterior half at +Z, bone along X.
        x[:, 2] *= -1
        t = t[:, [0, 2, 1, 3]]
    depth = np.zeros(len(x))
    depth[grid] = np.linspace(0, 1, cells[2]+1)
    return x, t, pin, grid, depth


def solve(body, initial, pins, limit):
    free = body.free.reshape(-1, 3)[:, 0]
    x = initial.copy()
    x[~free] = pins
    if pins[:, 2].max() >= limit:
        raise ValueError("Support crosses contact plane")

    def objective(q):
        x[free] = q.reshape(-1, 3)
        f = body.deformation(x)
        j = np.linalg.det(f)
        stress = (body.mu[:, None, None]*f +
                  (body.lam*(j-body.alpha))[:, None, None]*_cofactor(f))
        grad = -body.load.copy()
        np.add.at(grad, body.tets, np.einsum("e,eij,eaj->eai", body.volume, stress, body.gradient))
        return body.energy(x), grad[free].ravel()

    bounds = [(None, None), (None, None), (None, limit)] * int(free.sum())
    r = minimize(objective, x[free].ravel(), jac=True, method="L-BFGS-B", bounds=bounds,
                 options=dict(ftol=1e-15, gtol=1e-7, maxiter=2000))
    x[free] = r.x.reshape(-1, 3)
    g = r.jac.reshape(-1, 3).copy()
    active = (x[free, 2] >= limit-1e-10) & (g[:, 2] < 0)
    reaction = abs(g[active, 2].sum())
    g[active, 2] = 0
    residual = float(np.abs(g).max())
    if not r.success or not np.isfinite(residual) or residual > 1e-4:
        raise RuntimeError(f"Unresolved equilibrium: {r.message}, {residual} N")
    return x, float(reaction), residual


def contact_area_mm2(x, tets, limit):
    """Count exterior facets completely flattened against the symmetry plane."""
    faces = tets[:, [[0, 1, 2], [0, 1, 3], [0, 2, 3], [1, 2, 3]]].reshape(-1, 3)
    faces, count = np.unique(np.sort(faces, axis=1), axis=0, return_counts=True)
    tri = x[faces[count == 1]]
    tri = tri[np.all(np.abs(tri[:, :, 2]-limit) < 1e-9, axis=1)]
    cross = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    return float(5e5*np.linalg.norm(cross, axis=1).sum())


def judge(body, x, support, limit):
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite state")
    f = body.deformation(x)
    j = np.linalg.det(f)
    stretches = np.linalg.svd(f, compute_uv=False)
    gap = 2*(limit-x[:, 2].max())
    err = np.linalg.norm(x[~body.free[::3]]-support, axis=1).max()
    if j.min() <= 0 or gap < -1e-9 or err > 1e-9:
        raise ValueError("Inversion, penetration or anchor drift")
    return dict(flat_area_mm2=contact_area_mm2(x, body.tets, limit), min_j=float(j.min()), max_j=float(j.max()),
                volume_change_pct=float(100*np.average(j-1, weights=body.volume)),
                max_stretch=float(stretches.max()), min_stretch=float(stretches.min()),
                gap_mm=float(1000*gap), anchor_error_mm=float(1000*err))


def run(region, profile=Profile(), fine=False):
    rest, t, pin, grid, depth = proxy(region, fine)
    d = depth[t].mean(axis=1)
    weights = np.array([layer_weights(z, profile.fat, profile.skin, profile.transition) for z in d])
    young = np.array([blend([profile.muscle_pa, profile.fat_pa, profile.skin_pa], w,
                            logarithmic=True) for w in weights])
    if not np.isfinite(young).all() or young.min() <= 0 or len(set(weights.argmax(1))) < 3:
        raise ValueError("Invalid or unresolved layers")
    body = Body(rest, t, pin, young, (0., 0., 0.))
    weight = np.zeros_like(rest)
    np.add.at(weight[:, 1], t.ravel(), np.repeat(
        STANDING[1]*body.volume*(weights @ [1050., 920., 1100.])/4, 4))
    z = rest[:, 2].max()
    x = rest.copy()
    results, frames = [], []
    for stage, gravity, stretch, offset_mm in [
            ("Repos", 0, 1., 6), ("Gravité", 1, 1., 6), ("Étirement", 1, 1.06, 6),
            ("Contact", 1, 1., -2), ("Compression", 1, 1., -6), ("Relâché", 1, 1., 6)]:
        body.load = gravity * weight
        support = rest[pin].copy()
        axis = 0 if region == "arm" else 1
        support[:, axis] += (stretch-1)*(support[:, axis]-support[:, axis].mean())
        limit = z + offset_mm/1000
        x, force, residual = solve(body, x, support, limit)
        metrics = judge(body, x, support, limit)
        if stage == "Gravité":
            baseline = x.copy()
        if stage == "Relâché":
            metrics["return_mm"] = float(1000*np.linalg.norm(x-baseline, axis=1).max())
        results.append(dict(stage=stage, force_n=force, residual_n=residual,
                            sag_mm=float(1000*(rest[:, 1]-x[:, 1]).mean()),
                            **metrics))
        frames.append(x - [0, 0, limit])
    return results, np.stack(frames), grid, depth, t


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--fat", type=float, default=.25)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    profile = Profile(fat=args.fat)
    for region in REGIONS:
        results, frames, grid, depth, t = run(region, profile, args.fine)
        np.savez_compressed(args.out / f"{region}.npz", frames=frames, grid=grid, depth=depth, tets=t)
        report = dict(region=region, synthetic=True, qualified=False, profile=vars(profile),
                      fine=args.fine, results=results)
        (args.out / f"{region}.json").write_text(json.dumps(report, allow_nan=False, indent=2))
        print(region, results[-2], results[-1]["return_mm"], flush=True)


if __name__ == "__main__":
    main()
