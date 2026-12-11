"""Synthetic fingertip press/release, XPBD CPU diagnostic only."""
import argparse
import json
from pathlib import Path
import numpy as np
from mesh_qualification import qualify_deformation
from xr_press_case import press_case
from xpbd_reference import Edge, ReferenceSolver
from xr_hand_contact import boundary_areas, contact_forces, interpolate


def run_press(*,steps=120,cells=4,iterations=12,probe="sphere"):
    if (type(steps) is not int or steps<4 or steps%2 or type(cells) is not int
            or not 2<=cells<=8 or type(iterations) is not int or iterations<1):
        raise ValueError("Invalid fixture settings")
    case=press_case(steps,cells,probe)
    dt=case["dt"]
    x,m,t,ids,free=(case[k] for k in ("rest","mass","tets","indices","free"))
    area=boundary_areas(x,ids)
    # A reduced spring network, not an anatomically calibrated continuum.
    # Per-tet contributions use the same local volume weighting as the
    # diagnostic XPBD baseline. No solver internals modified.
    from itertools import combinations
    stiff={}
    mu=case["mu"]
    for tet in ids:
        v=np.linalg.det((x[tet[1:]]-x[tet[:1]]).T)/6
        for a,b in combinations(sorted(map(int,tet)),2):
            l=np.linalg.norm(x[a]-x[b])
            stiff[a,b]=stiff.get((a,b),0.)+6*mu*v/l**2
    edges=[Edge(a,b,float(np.linalg.norm(x[a]-x[b])),float(1/k))
           for (a,b),k in sorted(stiff.items())]
    solver=ReferenceSolver(x,np.where(free,1/m,0.),edges,tets=t)
    prev=(case["probes"][0],)
    frames=[x.copy()]
    history=[]
    failure=None
    for i in range(1,steps+1):
        cur=(case["probes"][i],)
        samples,dropped=interpolate(prev,cur,dt)
        if dropped:
            failure="unexpected trajectory discontinuity"
            break
        prev=cur
        try:
            sampled_peak=0.
            sampled_contact=False
            for proxies in samples:
                force,pre=contact_forces(np.asarray(solver.x),area,free,proxies)
                if pre["ambiguous_nodes"]:
                    raise RuntimeError("Undefined contact normal")
                y=np.asarray(solver.step(dt/len(samples),forces={
                    int(j):tuple(force[j]) for j in np.flatnonzero(np.linalg.norm(force,axis=1)>0)
                },iterations=iterations,damping=4.,min_volume_ratio=.1))
                _,post=contact_forces(y,area,free,proxies)
                q=qualify_deformation(x,y,ids,np.zeros(len(ids),dtype=np.int64))
                sampled_peak=max(sampled_peak,pre["max_penetration_m"],post["max_penetration_m"])
                sampled_contact=sampled_contact or pre["contact_nodes"]>0
                if not q["accepted"] or post["ambiguous_nodes"]:
                    raise RuntimeError("Unsafe local deformation")
            frames.append(y.copy())
            history.append(dict(step=i,substeps=len(samples),pre=pre,post=post,
                                sampled_peak_penetration_m=sampled_peak,sampled_contact=sampled_contact,
                                min_j=q["summary"]["min_j"],
                                mean_local_volume_error=q["summary"]["mean_absolute_local_volume_error"],
                                max_displacement_m=float(np.linalg.norm(y-x,axis=1).max())))
        except Exception as e:
            failure=f"{type(e).__name__}: {e}"
            break
    report=dict(schema="gs.xr_press_diagnostic.v1",completed=failure is None and len(history)==steps,
                failure=failure,steps=len(history),requested_steps=steps,dt=dt,probe=probe,
                contact_observed=any(q["sampled_contact"] for q in history),
                peak_sampled_penetration_m=max((q["sampled_peak_penetration_m"] for q in history),default=0.),
                peak_displacement_m=max((q["max_displacement_m"] for q in history),default=0.),
                history=history,qualified_for_runtime=False,
                note="Explicit nodal penalty; not CCD, not a penetration guarantee, no grasp or friction.")
    return np.stack(frames),ids,report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=120)
    p.add_argument("--cells",type=int,default=4)
    p.add_argument("--iterations",type=int,default=12)
    p.add_argument("--probe",choices=("sphere","capsule"),default="sphere")
    a=p.parse_args()
    frames,tets,r=run_press(steps=a.steps,cells=a.cells,iterations=a.iterations,probe=a.probe)
    a.out.mkdir(parents=True,exist_ok=False)
    np.savez(a.out/"press.npz",positions=frames,tets=tets,times=np.arange(len(frames))*r["dt"])
    (a.out/"report.json").write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="history"},allow_nan=False))
    raise SystemExit(0 if r["completed"] and r["contact_observed"] else 1)
