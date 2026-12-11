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
from xr_hand_proxy import signed_distance
from xr_press_case import press_case, RADIUS


def run_press_newton(*,steps=120,cells=4,iterations=30,probe="sphere",device_name="cuda:0"):
    if type(iterations) is not int or iterations<1:
        raise ValueError("Invalid iterations")
    c=press_case(steps,cells,probe)
    if md.version("newton")!="1.8.0":
        raise RuntimeError("Require reviewed Newton 1.8.0")
    import newton
    import warp as wp
    wp.init()
    device=wp.get_device(device_name)
    x,m,t,free,dt=(c[k] for k in ("rest","mass","indices","free","dt"))
    b=newton.ModelBuilder(up_axis=newton.Axis.Y,gravity=wp.vec3(0.,0.,0.))
    for i,p in enumerate(x):
        idx=b.add_particle(pos=wp.vec3(*map(float,p)),vel=wp.vec3(0.,0.,0.),
                           mass=float(m[i]) if free[i] else 0.,radius=.0005)
        if idx!=i:
            raise RuntimeError("Node identity changed")
    for ids in t:
        if b.add_tetrahedron(*map(int,ids),k_mu=c["mu"],k_lambda=c["lame"],k_damp=0.)<=0:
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
                                      soft_contact_margin=.001,soft_contact_gap=.003,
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
            solver.step(state_in,state_out,control,contacts,dt)
            wp.synchronize_device(device)
            elapsed=time.perf_counter()-start
            y=state_out.particle_q.numpy().copy()
            if not np.isfinite(y).all():
                raise RuntimeError("Nonfinite soft state")
            q=qualify_deformation(x,y,t,np.zeros(len(t),dtype=np.int64))
            pin_error=float(np.linalg.norm(y[~free]-x[~free],axis=1).max())
            if not q["accepted"] or pin_error>1e-6:
                raise RuntimeError("Unsafe local deformation or pin drift")
            depth=np.maximum(-signed_distance(y,p),0.)
            history.append(dict(step=i,contact_candidates=count,step_seconds=elapsed,
                min_j=q["summary"]["min_j"],max_node_penetration_m=float(depth.max()),
                max_displacement_m=float(np.linalg.norm(y-x,axis=1).max()),
                max_pin_error_m=pin_error))
            frames.append(y)
            state_in,state_out=state_out,state_in
        except Exception as e:
            failure=f"{type(e).__name__}: {e}"
            break
    report=dict(schema="gs.newton_xr_press.v1",completed=failure is None and len(history)==steps,
                failure=failure,steps=len(history),requested_steps=steps,dt=dt,probe=probe,
                contact_candidates_observed=any(q["contact_candidates"]>0 for q in history),
                peak_node_penetration_m=max((q["max_node_penetration_m"] for q in history),default=0.),
                peak_displacement_m=max((q["max_displacement_m"] for q in history),default=0.),
                device=str(device),newton=md.version("newton"),warp=md.version("warp-lang"),
                friction=False,dat=False,qualified_for_runtime=False,history=history,
                note="Native sampled particle-shape contacts; not full-surface or CCD qualification. Candidate count is not actual force.")
    return np.stack(frames),t,report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--steps",type=int,default=120)
    p.add_argument("--cells",type=int,default=4)
    p.add_argument("--iterations",type=int,default=30)
    p.add_argument("--probe",choices=("sphere","capsule"),default="sphere")
    p.add_argument("--device",default="cuda:0")
    a=p.parse_args()
    frames,tets,r=run_press_newton(steps=a.steps,cells=a.cells,iterations=a.iterations,probe=a.probe,device_name=a.device)
    a.out.mkdir(parents=True,exist_ok=False)
    np.savez(a.out/"press.npz",positions=frames,tets=tets,times=np.arange(len(frames))*r["dt"])
    (a.out/"report.json").write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="history"},allow_nan=False))
    raise SystemExit(0 if r["completed"] and r["contact_candidates_observed"] else 1)
