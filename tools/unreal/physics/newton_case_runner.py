"""Newton VBD offline reference for the shared contact-free tet case.

Native ModelBuilder preserves rest geometry and per-tet material parameters.
Host copies and synchronization are intentional for diagnostic correctness,
not a real-time benchmark or an Unreal integration.
"""
import argparse
import hashlib
import importlib.metadata as md
import json
from pathlib import Path
import sys
import time
import numpy as np
from nedo_case import load_case, validate_case
from mesh_qualification import qualify_deformation

NEWTON_VERSION="1.8.0"


def mechanical_parameters(case):
    c=validate_case(case)
    x,t=c["rest"],c["tets"]
    d=(x[t[:,1:]]-x[t[:,:1]]).transpose(0,2,1)
    v=np.linalg.det(d)/6
    m=np.zeros(len(x))
    for k in range(4):
        np.add.at(m,t[:,k],c["density"]*v/4)
    nu=c["poisson"]
    mu=c["young"]/(2*(1+nu))
    lam=c["young"]*nu/((1+nu)*(1-2*nu))
    # Newton VBD converts conventional Lame lambda to lambda + mu internally.
    if not all(np.isfinite(a).all() for a in (m,mu,lam,v)) or np.any(m<=0):
        raise ValueError("Invalid mechanical parameters")
    return m,mu,lam,v


def digest(path):
    with open(path,"rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def regional_damping(regions, coefficients):
    """Resolve Newton's viscous damping coefficient for each rest tetrahedron."""
    damping = np.zeros(len(regions), dtype=np.float64)
    for region, value in coefficients.items():
        if type(region) is not int or not np.isfinite(value) or not 0 <= value <= np.finfo(np.float32).max:
            raise ValueError("Invalid regional damping coefficient")
        selected = regions == region
        if not selected.any():
            raise ValueError(f"Damping region {region} is absent from the mesh")
        damping[selected] = value
    return damping


def run(case_path,out,iterations=30,device_name="cuda:0",*,gravity=0.,damping_by_region=None):
    if type(iterations) is not int or iterations<1:
        raise ValueError("Invalid iteration count")
    if not np.isfinite(gravity) or not 0 <= gravity <= np.finfo(np.float32).max:
        raise ValueError("Invalid gravity magnitude")
    c=load_case(case_path)
    coefficients = {} if damping_by_region is None else damping_by_region
    damping = regional_damping(c["regions"], coefficients)
    if md.version("newton")!=NEWTON_VERSION:
        raise RuntimeError("Unqualified Newton version")
    import warp as wp
    import newton
    wp.init()
    device=wp.get_device(device_name)
    mass,mu,lam,vol=mechanical_parameters(c)
    b=newton.ModelBuilder(up_axis=newton.Axis.Y,gravity=wp.vec3(0.,-float(gravity),0.))
    for i,x in enumerate(c["rest"]):
        idx=b.add_particle(pos=wp.vec3(*map(float,x)),vel=wp.vec3(0.,0.,0.),
                           mass=0. if c["pinned"][i] else float(mass[i]))
        if idx!=i:
            raise RuntimeError("Unexpected particle order")
    for i,ids in enumerate(c["tets"]):
        v=b.add_tetrahedron(*map(int,ids),k_mu=float(mu[i]),
                            k_lambda=float(lam[i]),k_damp=float(damping[i]))
        if not np.isclose(v,vol[i],rtol=1e-5,atol=0.):
            raise RuntimeError("Newton rejected or changed a rest tetrahedron")
    if not np.array_equal(np.asarray(b.tet_indices),c["tets"]):
        raise RuntimeError("Unexpected tetrahedron order")
    b.color()
    model=b.finalize(device=device)
    if not np.array_equal(model.tet_indices.numpy(),c["tets"]):
        raise RuntimeError("Finalization changed tetrahedron order")
    if not np.allclose(model.particle_q.numpy(),c["rest"],rtol=0,atol=1e-7):
        raise RuntimeError("Finalization changed rest nodes")
    solver=newton.solvers.SolverVBD(model,iterations=iterations,
                                     particle_enable_self_contact=False)
    state_in,state_out=model.state(),model.state()
    control=model.control()
    def upload(dst,a):
        f=np.asarray(a,dtype=np.float32)
        if not np.isfinite(f).all():
            raise ValueError("Unrepresentable float32 state")
        wp.copy(dst,wp.array(f,dtype=wp.vec3,device=device))
    upload(state_in.particle_q,c["initial"])
    upload(state_in.particle_qd,c["velocity"])
    frames=[c["initial"].copy()]
    diagnostics,timings=[],[]
    failure=None
    for i,targets in enumerate(c["pin_targets"][1:],1):
        try:
            q=state_in.particle_q.numpy()
            qd=state_in.particle_qd.numpy()
            q[c["pinned"]]=targets
            qd[c["pinned"]]=(targets-c["pin_targets"][i-1])/c["dt"]
            # Prescribe kinematic position before the step in both buffers.
            # Do not overwrite output after solve: pin drift must remain visible.
            upload(state_in.particle_q,q)
            upload(state_in.particle_qd,qd)
            upload(state_out.particle_q,q)
            upload(state_out.particle_qd,qd)
            state_in.clear_forces()
            wp.synchronize_device(device)
            start=time.perf_counter()
            solver.step(state_in,state_out,control,None,c["dt"])
            wp.synchronize_device(device)
            timings.append(time.perf_counter()-start)
            y=state_out.particle_q.numpy().copy()
            if not np.isfinite(y).all():
                raise RuntimeError("Nonfinite node positions")
            frames.append(y)
            report=qualify_deformation(c["rest"],y,c["tets"],c["regions"])
            err=float(np.linalg.norm(y[c["pinned"]]-targets,axis=1).max())
            report.update(step=i,max_pin_error_m=err)
            diagnostics.append(report)
            if not report["accepted"] or err>1e-6:
                failure="deformation or pin gate"
                break
            state_in,state_out=state_out,state_in
        except Exception as e:
            failure=f"{type(e).__name__}: {e}"
            break
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    np.savez(out/"mechanical_rollout.npz",positions=np.stack(frames),
             tets=c["tets"],regions=c["regions"],times=np.arange(len(frames))*c["dt"])
    result=dict(schema="gs.newton_rollout.v1",accepted=failure is None and len(frames)==len(c["pin_targets"]),
                steps=len(frames)-1,requested_steps=len(c["pin_targets"])-1,failure=failure,
                dt=c["dt"],iterations=iterations,contact=False,runtime_cache=False,
                device=str(device),newton=md.version("newton"),warp=md.version("warp-lang"),
                gravity_m_s2=[0.,-float(gravity),0.],
                damping_by_region={str(k):float(v) for k,v in coefficients.items()},
                constitutive_model="stable_neo_hookean_conventional_lame",
                total_mass_kg=float(mass.sum()),solver_step_seconds=timings,
                case_sha256=digest(case_path),rollout_sha256=digest(out/"mechanical_rollout.npz"),
                diagnostics=diagnostics)
    (out/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("case",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--iterations",type=int,default=30)
    p.add_argument("--device",default="cuda:0")
    p.add_argument("--gravity",type=float,default=0.,help="Gravity magnitude in m/s² along -Y")
    p.add_argument("--region-damping",action="append",nargs=2,metavar=("REGION","VALUE"),default=[],
                   help="Newton viscous damping coefficient in Pa·s for a region; repeat as needed")
    a=p.parse_args()
    try:
        coefficients = {int(region):float(value) for region,value in a.region_damping}
    except ValueError:
        p.error("--region-damping requires an integer region and a numeric coefficient")
    if len(coefficients) != len(a.region_damping):
        p.error("Each damping region must be specified once")
    r=run(a.case,a.out,a.iterations,a.device,gravity=a.gravity,damping_by_region=coefficients)
    print(json.dumps({k:v for k,v in r.items() if k!="diagnostics"},allow_nan=False))
    sys.exit(0 if r["accepted"] else 1)
