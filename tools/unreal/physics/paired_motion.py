"""Dynamic mirrored contact, lumped mass, symplectic Euler, SI."""
import argparse
from pathlib import Path
import numpy as np
from gravity_free import Body, STANDING, _cofactor
from paired_press import REGIONS, proxy, solve
from tissue_field import layer_weights
from material_field import blend


def approach(t):
    # 12 mm travel, including the initial 6 mm clearance per half.
    s = np.clip(min((t-.04)/.16, (.40-t)/.10), 0., 1.)
    return .006*(1-np.cos(np.pi*s))


def motion(region, hz=32000, damping=18.):
    if hz < 1000 or hz % 200 or not np.isfinite(damping) or damping < 0:
        raise ValueError("Invalid integration settings")
    x, tet, pin, grid, depth = proxy(region)
    weights = np.array([layer_weights(d, .25, .125, .1) for d in depth[tet].mean(1)])
    young = np.array([blend([30000., 8000., 60000.], w, logarithmic=True) for w in weights])
    b = Body(x, tet, pin, young, (0., 0., 0.))
    mass = np.bincount(tet.ravel(), weights=np.repeat(b.volume*(weights @ [1050,920,1100])/4, 4))
    b.load[:] = mass[:, None]*STANDING
    plane = x[:, 2].max()+.006
    base, _, _ = solve(b, x, x[pin], plane)
    y = base.copy()
    v = np.zeros_like(y)
    frames, forces = [y.copy()], [0.]
    dt = 1/hz
    impulse = 0.
    min_j = 1.
    for step in range(1, int(.8*hz)+1):
        f = b.deformation(y)
        j = np.linalg.det(f)
        if not np.isfinite(j).all() or j.min() <= 0:
            raise RuntimeError(f"Invalid volume at step {step}")
        min_j = min(min_j, j.min())
        stress = b.mu[:, None, None]*f + (b.lam*(j-b.alpha))[:, None, None]*_cofactor(f)
        local = np.einsum("e,eij,eaj->eai", b.volume, stress, b.gradient)
        internal = np.stack([np.bincount(tet.ravel(), weights=c.ravel())
                             for c in local.transpose(2, 0, 1)], axis=1)
        v += dt*((b.load-internal)/mass[:, None] - damping*v)
        v[pin] = 0
        y += dt*v
        y[pin, 2] = x[pin, 2]+approach(step*dt)
        hit = y[:, 2] > plane
        impulse += mass[hit] @ v[hit, 2]
        v[hit, 2] = 0.
        y[hit, 2] = plane
        if step % (hz//200) == 0:
            frames.append(y.copy())
            forces.append(impulse*200)
            impulse = 0.
    frames = np.asarray(frames)
    tip = base[:, 2].argmax()
    signal = 1000*(frames[:, tip, 2]-base[tip, 2])
    return dict(frames=frames-[0,0,plane], force=forces, signal=signal, min_j=min_j,
                grid=grid, depth=depth, tet=tet, hz=hz, damping=damping)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--hz", type=int, default=32000)
    p.add_argument("--damping", type=float, default=18.)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    for region in REGIONS:
        data = motion(region, a.hz, a.damping)
        np.savez_compressed(a.out/f"{region}.npz", **data)
        print(region, data["min_j"], max(data["force"]), data["signal"][80:].min(), flush=True)
