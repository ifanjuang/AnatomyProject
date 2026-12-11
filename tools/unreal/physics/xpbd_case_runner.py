"""XPBD baseline for the same contact-free NeDO mechanical fixture.

Edge + volume constraints are a reduced model, NOT equivalent to NeDO's
Neo-Hookean energy. The edge weighting is an explicit heuristic to be
calibrated separately. No production solver changes.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
from itertools import combinations
import numpy as np
from nedo_case import load_case, validate_case
from mesh_qualification import qualify_deformation
from xpbd_reference import Edge, Tet, ReferenceSolver


def build_reference(case):
    c = validate_case(case)
    x, t = c["rest"], c["tets"]
    d = (x[t[:, 1:]] - x[t[:, :1]]).transpose(0, 2, 1)
    v = np.linalg.det(d)/6
    mass = np.zeros(len(x))
    stiffness = {}
    nu = c["poisson"]
    mu = c["young"] / (2*(1+nu))
    bulk = c["young"] / (3*(1-2*nu))
    tets = []
    for i, ids in enumerate(t):
        ids = tuple(map(int, ids))
        mass[list(ids)] += c["density"][i]*v[i]/4
        tets.append(Tet(ids, float(v[i]/bulk[i])))
        for a,b in combinations(sorted(ids),2):
            length = float(np.linalg.norm(x[a]-x[b]))
            # Add contributions from every incident tet. This is a reduced
            # spring-network weighting, not a consistent FE discretization.
            stiffness[a,b] = stiffness.get((a,b),0.) + 6*mu[i]*v[i]/length**2
    edges = [Edge(a,b,float(np.linalg.norm(x[a]-x[b])),float(1/k))
             for (a,b),k in sorted(stiffness.items())]
    if not np.isfinite(mass).all() or np.any(mass <= 0):
        raise ValueError("Invalid lumped mass")
    inv = np.where(c["pinned"],0.,1/mass)
    solver = ReferenceSolver(x, inv, edges, tets=tets)
    solver.x = list(map(tuple,c["initial"]))
    solver.v = list(map(tuple,c["velocity"]))
    return solver, mass


def digest(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def simulate(case, iterations=30):
    if type(iterations) is not int or iterations < 1:
        raise ValueError("Invalid iteration count")
    c = validate_case(case)
    solver,mass = build_reference(c)
    ids = list(map(int,np.flatnonzero(c["pinned"])))
    frames = [c["initial"].copy()]
    diagnostics,timings = [],[]
    failure = None
    for i,targets in enumerate(c["pin_targets"][1:],1):
        try:
            start = time.perf_counter()
            y = np.asarray(solver.step(c["dt"],anchors=dict(zip(ids,targets)),
                                       iterations=iterations,damping=0.,min_volume_ratio=.1))
            timings.append(time.perf_counter()-start)
            if not np.isfinite(y).all():
                raise RuntimeError("Nonfinite node positions")
            frames.append(y.copy())
            q = qualify_deformation(c["rest"],y,c["tets"],c["regions"])
            err = float(np.linalg.norm(y[c["pinned"]]-targets,axis=1).max())
            q.update(step=i,max_pin_error_m=err)
            diagnostics.append(q)
            if not q["accepted"] or err > 1e-6:
                failure = "deformation or pin gate"
                break
        except Exception as e:
            failure = f"{type(e).__name__}: {e}"
            break
    report = dict(schema="gs.xpbd_rollout.v1",
                  accepted=failure is None and len(frames)==len(c["pin_targets"]),
                  steps=len(frames)-1, requested_steps=len(c["pin_targets"])-1,
                  failure=failure, dt=c["dt"], iterations=iterations,
                  contact=False, device="cpu", runtime_cache=False,
                  constitutive_model="edge_volume_heuristic_v1",
                  total_mass_kg=float(mass.sum()),solver_step_seconds=timings,
                  diagnostics=diagnostics)
    return np.stack(frames), report


def run(case_path,out,iterations=30):
    c = load_case(case_path)
    y,r = simulate(c,iterations)
    out = Path(out)
    out.mkdir(parents=True,exist_ok=False)
    np.savez(out/"mechanical_rollout.npz",positions=y,tets=c["tets"],
             regions=c["regions"],times=np.arange(len(y))*c["dt"])
    r.update(case_sha256=digest(case_path),rollout_sha256=digest(out/"mechanical_rollout.npz"))
    (out/"report.json").write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    return r


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--iterations",type=int,default=30)
    a=p.parse_args()
    r=run(a.case,a.out,a.iterations)
    print(json.dumps({k:v for k,v in r.items() if k!="diagnostics"},allow_nan=False))
    sys.exit(0 if r["accepted"] else 1)
