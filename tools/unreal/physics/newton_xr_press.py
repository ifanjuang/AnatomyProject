"""Native Newton VBD rigid-soft probe diagnostic, pinned Newton 1.8.0.

One-way prescribed rigid motion, fixed probe geometry and frictionless contact
initially. Native soft-contact pipeline replaces explicit nodal force injection.
This does not enable full-surface CCD/DAT or live hand tracking.
"""
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import time
import numpy as np
from mesh_qualification import qualify_deformation
from nedo_case import load_case
from newton_case_runner import NEWTON_VERSION, digest, mechanical_parameters
from xr_hand_proxy import Capsule, signed_distance
from xr_press_case import RADIUS, SIZE, isolate_region, press_case, probe_trajectory


def prepare_press(steps, cells, probe, case_path, region, contact_point):
    """Resolve the proxy, frozen anchors and probe in a single metric frame."""
    if region is not None and (type(region) is not int or region < 0):
        raise ValueError("Expected a nonnegative region ID")
    if case_path is None:
        case = press_case(steps, cells, probe)
        regions = np.zeros(len(case["indices"]), dtype=np.int64)
        if region is not None:
            regions = (case["rest"][case["indices"]].mean(axis=1)[:, 0] >= SIZE/2).astype(np.int64)
            if contact_point is None and region in (0, 1):
                contact_point = [SIZE*(.25 + .5*region), SIZE, SIZE/2]
    else:
        if region is None or contact_point is None:
            raise ValueError("A proxy file requires both a region and an explicit contact point")
        proxy = load_case(case_path)
        rest, pinned = proxy["rest"], proxy["pinned"]
        if (not np.array_equal(proxy["initial"], rest) or np.any(proxy["velocity"])
                or not np.all(proxy["pin_targets"] == rest[pinned])):
            raise ValueError("Regional contact requires a posed rest mesh, zero initial velocity and fixed anchors")
        mass, mu, lame, _ = mechanical_parameters(proxy)
        regions = proxy["regions"]
        case = dict(rest=rest, indices=proxy["tets"], free=~pinned,
                    mass=mass, mu=mu, lame=lame, dt=proxy["dt"])
    if region is not None:
        case["free"] = isolate_region(case["indices"], regions, case["free"], region)
    if contact_point is not None:
        case["probes"], case["half_height"] = probe_trajectory(steps, probe, contact_point)
    case["regions"] = regions
    case["contact_point"] = ([SIZE/2, SIZE, SIZE/2] if contact_point is None
                             else [float(value) for value in contact_point])
    return case


def load_sphere_trajectory(path, dt):
    """Explicit sampled sphere centers in the same SI frame as the proxy."""
    with Path(path).open(encoding="utf-8-sig") as stream:
        if stream.readline().strip() != "time_s,x_m,y_m,z_m":
            raise ValueError("Invalid sphere trajectory header or units")
        samples = np.loadtxt(stream, delimiter=",", ndmin=2)
    if (samples.shape[1] != 4 or len(samples) < 2 or not np.isfinite(samples).all()
            or not np.allclose(samples[:, 0], np.arange(len(samples)) * dt, rtol=0, atol=1e-8)):
        raise ValueError("Sphere trajectory must cover consecutive fixed time steps from zero")
    return tuple(Capsule(33, p, p, RADIUS) for p in samples[:, 1:])


def run_press_newton(*,steps=120,cells=4,iterations=30,probe="sphere",device_name="cuda:0",
                     case_path=None,region=None,contact_point=None,trajectory_path=None,
                     gravity=0.,damping=0.):
    if type(iterations) is not int or iterations<1:
        raise ValueError("Invalid iterations")
    if not all(np.isfinite(v) and 0 <= v <= np.finfo(np.float32).max for v in (gravity, damping)):
        raise ValueError("Invalid gravity or viscous damping")
    if trajectory_path is not None and (case_path is None or probe != "sphere"):
        raise ValueError("An explicit sphere trajectory requires a prepared proxy and the sphere probe")
    case_hash = digest(case_path) if case_path is not None else None
    c=prepare_press(steps,cells,probe,case_path,region,contact_point)
    if case_path is not None and digest(case_path) != case_hash:
        raise RuntimeError("Proxy file changed while loading")
    if trajectory_path is not None:
        trace_hash = digest(trajectory_path)
        c["probes"] = load_sphere_trajectory(trajectory_path, c["dt"])
        if digest(trajectory_path) != trace_hash:
            raise RuntimeError("Sphere trajectory changed while loading")
        steps = len(c["probes"]) - 1
    if md.version("newton")!=NEWTON_VERSION:
        raise RuntimeError(f"Require reviewed Newton {NEWTON_VERSION}")
    import newton
    import warp as wp
    wp.init()
    device=wp.get_device(device_name)
    x,m,t,free,dt=(c[k] for k in ("rest","mass","indices","free","dt"))
    b=newton.ModelBuilder(up_axis=newton.Axis.Y,gravity=wp.vec3(0.,-float(gravity),0.))
    for i,p in enumerate(x):
        idx=b.add_particle(pos=wp.vec3(*map(float,p)),vel=wp.vec3(0.,0.,0.),
                           mass=float(m[i]) if free[i] else 0.,radius=.0005)
        if idx!=i:
            raise RuntimeError("Node identity changed")
    mu = np.broadcast_to(c["mu"], (len(t),))
    lame = np.broadcast_to(c["lame"], (len(t),))
    for ids, shear, first_lame in zip(t, mu, lame):
        if b.add_tetrahedron(*map(int,ids),k_mu=float(shear),k_lambda=float(first_lame),
                             k_damp=float(damping))<=0:
            raise RuntimeError("Rejected rest tetrahedron")
    if not np.array_equal(b.tet_indices,t):
        raise RuntimeError("Tet identity changed")
    def pose(p):
        return wp.transform(wp.vec3(*map(float,(p.a+p.b)*.5)),wp.quat_identity())
    body=b.add_body(xform=pose(c["probes"][0]),is_kinematic=True,label="xr_probe")
    cfg=newton.ModelBuilder.ShapeConfig(density=0.,ke=2500.,kd=0.,mu=0.,
          has_shape_collision=False,has_particle_collision=True)
    if probe=="sphere":
        b.add_shape_sphere(body,radius=RADIUS,cfg=cfg)
    else:
        # Newton capsule extends along local Z, matching the common fixture.
        b.add_shape_capsule(body,radius=RADIUS,half_height=c["half_height"],cfg=cfg)
    b.color()
    model=b.finalize(device=device)
    if not np.array_equal(model.tet_indices.numpy(),t):
        raise RuntimeError("Finalization changed tet identity")
    model.soft_contact_ke=2500.
    model.soft_contact_kd=0.
    model.soft_contact_mu=0.
    pipeline=newton.CollisionPipeline(model,soft_contact_max=max(1024,4*len(x)),
                                      soft_contact_gap=.003,
                                      verify_buffers=True)
    contacts=pipeline.contacts()
    solver=newton.solvers.SolverVBD(model,iterations=iterations,
          integrate_with_external_rigid_solver=True,particle_enable_self_contact=False,
          rigid_soft_enable_dat=False)
    state_in,state_out=model.state(),model.state()
    control=model.control()
    frames=[x.copy()]
    history=[]
    failure=None
    for i,p in enumerate(c["probes"][1:],1):
        try:
            # One-way coupling: previous rigid pose in state_in, target pose
            # in state_out. Query contacts at target pose and old soft state.
            wp.copy(state_out.particle_q,state_in.particle_q)
            wp.copy(state_out.particle_qd,state_in.particle_qd)
            state_out.body_q.assign(wp.array([pose(p)],dtype=wp.transform,device=device))
            state_out.body_qd.zero_()
            state_in.clear_forces()
            wp.synchronize_device(device)
            start=time.perf_counter()
            pipeline.collide(state_out,contacts,dt=dt)
            count=int(contacts.soft_contact_count.numpy()[0])
            if count>=contacts.soft_contact_max:
                raise RuntimeError("Contact capacity reached")
            active_count = 0
            if count:
                contact_nodes = contacts.soft_contact_particle.numpy()[:count]
                if np.any((contact_nodes < 0) | (contact_nodes >= len(free))):
                    raise RuntimeError("Contact contains an invalid particle index")
                active_count = int(np.count_nonzero(free[contact_nodes]))
            solver.step(state_in,state_out,control,contacts,dt)
            wp.synchronize_device(device)
            elapsed=time.perf_counter()-start
            y=state_out.particle_q.numpy().copy()
            if not np.isfinite(y).all():
                raise RuntimeError("Nonfinite soft state")
            q=qualify_deformation(x,y,t,c["regions"])
            displacement = np.linalg.norm(y-x,axis=1)
            pin_error=float(displacement[~free].max())
            if not q["accepted"] or pin_error>1e-6:
                raise RuntimeError("Unsafe local deformation or pin drift")
            depth=np.maximum(-signed_distance(y,p),0.)
            history.append(dict(step=i,contact_candidates=count,step_seconds=elapsed,
                active_contact_candidates=active_count,
                min_j=q["summary"]["min_j"],max_node_penetration_m=float(depth.max()),
                max_displacement_m=float(displacement.max()),
                max_pin_error_m=pin_error))
            frames.append(y)
            state_in,state_out=state_out,state_in
        except Exception as e:
            failure=f"{type(e).__name__}: {e}"
            break
    report=dict(schema="gs.newton_xr_press.v1",completed=failure is None and len(history)==steps,
                failure=failure,steps=len(history),requested_steps=steps,dt=dt,probe=probe,
                contact_candidates_observed=any(q["contact_candidates"]>0 for q in history),
                active_contact_candidates_observed=any(q["active_contact_candidates"]>0 for q in history),
                peak_node_penetration_m=max((q["max_node_penetration_m"] for q in history),default=0.),
                peak_displacement_m=max((q["max_displacement_m"] for q in history),default=0.),
                peak_fixed_node_drift_m=max((q["max_pin_error_m"] for q in history),default=0.),
                device=str(device),newton=md.version("newton"),warp=md.version("warp-lang"),
                region=region,free_nodes=int(free.sum()),fixed_nodes=int((~free).sum()),
                contact_point_m=c["contact_point"],
                case_sha256=case_hash,frame="right_handed_y_up_m",
                friction=False,dat=False,qualified_for_runtime=False,history=history,
                note="Native sampled particle-shape contacts; not full-surface or CCD qualification. Candidate count is not actual force.")
    if gravity or damping or trajectory_path is not None:
        report.update(gravity_m_s2=[0.,-float(gravity),0.], damping_pa_s=float(damping), iterations=iterations)
    if trajectory_path is not None:
        report["trajectory_sha256"] = trace_hash
    return np.stack(frames),t,report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=120)
    p.add_argument("--cells",type=int,default=4)
    p.add_argument("--iterations",type=int,default=30)
    p.add_argument("--probe",choices=("sphere","capsule"),default="sphere")
    p.add_argument("--device",default="cuda:0")
    p.add_argument("--case",type=Path,help="Prepared posed tetrahedral proxy in right-handed Y-up meters")
    p.add_argument("--region",type=int,help="Only allow deformation of nodes owned by this region")
    p.add_argument("--contact-point",type=float,nargs=3,metavar=("X","Y","Z"),
                   help="Surface reference point in proxy meters, with default probe approach from +Y")
    p.add_argument("--sphere-trajectory",type=Path,help="CSV of fixed-step sphere centers in proxy meters")
    p.add_argument("--gravity",type=float,default=0.,help="Gravity along -Y in m/s²")
    p.add_argument("--damping",type=float,default=0.,help="Uniform viscous tetrahedron damping in Pa·s")
    a=p.parse_args()
    frames,tets,r=run_press_newton(steps=a.steps,cells=a.cells,iterations=a.iterations,probe=a.probe,
                                 device_name=a.device,case_path=a.case,region=a.region,
                                 contact_point=a.contact_point,trajectory_path=a.sphere_trajectory,
                                 gravity=a.gravity,damping=a.damping)
    a.out.mkdir(parents=True,exist_ok=False)
    np.savez(a.out/"press.npz",positions=frames,tets=tets,times=np.arange(len(frames))*r["dt"])
    (a.out/"report.json").write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="history"},allow_nan=False))
    contact_detected = ("contact_candidates_observed" if a.region is None
                        else "active_contact_candidates_observed")
    raise SystemExit(0 if r["completed"] and r[contact_detected] else 1)
