"""Small-strain synthetic tissue comparison, SI units. No subject calibration."""
import argparse
from dataclasses import asdict, dataclass
import json
from pathlib import Path

import numpy as np

from material_field import blend
from nedo_case import compression_case, validate_case
from tet_bridge import compile_binding, evaluate_frame, map_centers
from tissue_field import layer_weights
from xpbd_case_runner import simulate


@dataclass(frozen=True)
class Profile:
    fat: float = .25
    skin: float = .125
    transition: float = .10
    muscle_pa: float = 30000.
    fat_pa: float = 8000.
    skin_pa: float = 60000.


def fixture(profile, mode, cells):
    layer_weights(.5, profile.fat, profile.skin, profile.transition)
    moduli = [profile.muscle_pa, profile.fat_pa, profile.skin_pa]
    if not np.isfinite(moduli).all() or min(moduli) <= 0:
        raise ValueError("Invalid Young modulus")
    c = compression_case(steps=12, strain=.01, cells=cells)
    x = c["rest"]
    if mode == "aligned":
        # Distribute whole cell rows across the three compartments.
        fractions = np.array([1-profile.fat-profile.skin, profile.fat, profile.skin])
        rows = np.ones(3, dtype=int)
        for _ in range(cells-3):
            rows[np.argmax(cells*fractions-rows)] += 1
        height = x[:, 1].max()
        x[:, 1] = np.interp(x[:, 1], height*np.r_[0, rows.cumsum()]/cells,
                            height*np.r_[0., fractions.cumsum()])
        c["initial"] = x.copy()
    depth = x[c["tets"], 1].mean(axis=1) / x[:, 1].max()
    labels = np.searchsorted([1-profile.skin-profile.fat, 1-profile.skin], depth)
    if mode == "uniform":
        weights = np.tile([1., 0., 0.], (len(labels), 1))
    elif mode in ("layers", "aligned"):
        weights = np.eye(3)[labels]
    elif mode == "smooth":
        weights = np.array([layer_weights(d, profile.fat, profile.skin, profile.transition)
                            for d in depth])
    else:
        raise ValueError("Unknown material mode")
    if mode != "uniform" and set(weights.argmax(axis=1)) != {0, 1, 2}:
        raise ValueError("Unresolved layer; refine the grid")
    c["regions"] = weights.argmax(axis=1)
    c["young"] = np.array([blend(moduli, w, logarithmic=True) for w in weights])
    c["density"] = weights @ [1050., 920., 1100.]
    return validate_case(c)


def elastic(c):
    """Linear isotropic P1 tetrahedra with prescribed face displacements."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve
    x, t, nu = c["rest"], c["tets"], c["poisson"]
    dm = x[t[:, 1:]] - x[t[:, :1]]
    g = np.linalg.inv(dm).transpose(0, 2, 1)
    g = np.concatenate([-g.sum(axis=1, keepdims=True), g], axis=1)
    mu = c["young"] / (2 * (1 + nu))
    lam = 2 * mu * nu / (1 - 2 * nu)
    # K_ai,bj = V (lambda ga_i gb_j + mu (ga_j gb_i + delta_ij ga.gb))
    blocks = (np.einsum("e,eai,ebj->eaibj", lam, g, g)
              + np.einsum("e,eaj,ebi->eaibj", mu, g, g)
              + np.einsum("e,eab,ij->eaibj", mu, g @ g.transpose(0, 2, 1), np.eye(3)))
    blocks *= (np.linalg.det(dm)/6)[:, None, None, None, None]
    ids = (3*t[:, :, None] + np.arange(3)).reshape(-1, 12)
    k = coo_matrix((blocks.ravel(), (ids.repeat(12, axis=1).ravel(),
                                     np.tile(ids, (1, 12)).ravel())), shape=(x.size, x.size)).tocsr()
    pin = c["pinned"]
    u = np.zeros_like(x)
    u[pin] = c["pin_targets"][-1] - x[pin]
    free = np.repeat(~pin, 3)
    u.ravel()[free] = spsolve(k[free][:, free], -(k @ u.ravel())[free])
    reaction = (k @ u.ravel()).reshape(x.shape)
    top = pin & (x[:, 1] == x[:, 1].max())
    return x + u, float(-reaction[top, 1].sum())


def surface(c, nodes):
    """Side-face centroids exercise the actual volume-to-surface transfer."""
    x, t = c["rest"], c["tets"]
    on_side = x[t, 0] == x[:, 0].max()
    owners = np.flatnonzero(on_side.sum(axis=1) == 3)
    faces = t[owners][on_side[owners]].reshape(-1, 3)
    points = x[faces].mean(axis=1)
    binding = compile_binding(x, t, points, owners)
    frame = evaluate_frame(binding, nodes)
    mapped, valid = map_centers(binding, frame)
    if not valid.all() or not frame.valid.all():
        raise ValueError("Invalid transfer")
    return dict(min_j=float(np.linalg.det(frame.gradients).min()),
                max_bulge_mm=float((mapped - points)[:, 0].max()*1000),
                transfer_error_m=float(np.abs(mapped - nodes[faces].mean(axis=1)).max()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--profile", type=Path)
    parser.add_argument("--xpbd", action="store_true", help="Also run the dynamic ramp at 4 cells")
    args = parser.parse_args()
    profile = Profile(**json.loads(args.profile.read_text())) if args.profile else Profile()
    args.out.mkdir(parents=True, exist_ok=False)
    results = []
    for mode in ("uniform", "layers", "smooth", "aligned"):
        for cells in (4, 8, 12):
            c = fixture(profile, mode, cells)
            np.savez(args.out / f"{mode}-{cells}.npz", **c)
            nodes, force = elastic(c)
            results.append(dict(method="static_fem", mode=mode, cells=cells,
                                reaction_n=force, **surface(c, nodes)))
            if args.xpbd and cells == 4:
                for iterations in (4, 12):
                    frames, report = simulate(c, iterations)
                    if not report["accepted"]:
                        raise RuntimeError(report["failure"])
                    results.append(dict(method="dynamic_xpbd", mode=mode, cells=cells,
                                        iterations=iterations, **surface(c, frames[-1])))
    summary = dict(profile=asdict(profile), synthetic=True, qualified=False, results=results)
    (args.out / "results.json").write_text(json.dumps(summary, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
