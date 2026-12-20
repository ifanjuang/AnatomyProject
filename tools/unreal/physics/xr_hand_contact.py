"""Offline hand-to-mechanics bridge. SI units, no engine dependencies.

No continuous collision guarantee: interpolate bounded kinematic trajectories
and evaluate explicit penalty contact on boundary nodes at substeps.
"""
import numpy as np
from xr_hand_proxy import Capsule

IDS = set(range(37)) | set(range(100,137))


def _checked(proxies):
    out={}
    for c in proxies:
        a,b=np.asarray(c.a,dtype=float),np.asarray(c.b,dtype=float)
        if (type(c.primitive_id) is not int or c.primitive_id not in IDS
                or c.primitive_id in out or a.shape!=(3,) or b.shape!=(3,)
                or not np.isfinite([*a,*b,c.radius]).all() or c.radius<=0):
            raise ValueError("Invalid hand capsule")
        out[c.primitive_id]=Capsule(c.primitive_id,a.copy(),b.copy(),float(c.radius))
    return out


def transform_capsules(proxies, basis, origin, meters_per_unit):
    """p_mech = origin_m + meters_per_unit * basis @ p_engine.

    Explicit orthogonal basis permits handedness changes. No nonuniform
    scale; origin is already in mechanical meters. Caller resolves placement.
    """
    b=np.asarray(basis,dtype=float)
    o=np.asarray(origin,dtype=float)
    if (b.shape!=(3,3) or o.shape!=(3,) or not np.isfinite(b).all()
            or not np.isfinite(o).all() or not np.isfinite(meters_per_unit)
            or meters_per_unit<=0 or not np.allclose(b.T@b,np.eye(3),atol=1e-8,rtol=0)):
        raise ValueError("Explicit orthogonal metric transform required")
    return tuple(Capsule(c.primitive_id,o+meters_per_unit*(b@c.a),
                         o+meters_per_unit*(b@c.b),meters_per_unit*c.radius)
                 for c in _checked(proxies).values())


def interpolate(previous,current,dt,*,max_speed=3.,max_travel=.002,max_substeps=32,
                same_epoch=True):
    """Return bounded substep samples and discontinuity IDs.

    Newly acquired or discontinuous primitives do not exert contact during
    this interval; a fresh pair of valid samples is required. Lost IDs
    disappear immediately. Epoch must change on recenter/teleport/asset swap.
    Endpoint/radius travel bound is not continuous collision detection.
    """
    if (not np.isfinite([dt,max_speed,max_travel]).all()
            or min(dt,max_speed,max_travel)<=0 or type(max_substeps) is not int
            or max_substeps<1):
        raise ValueError("Invalid interpolation policy")
    a,b=_checked(previous),_checked(current)
    accepted={}
    discarded=set(a)^set(b)
    for k in sorted(a.keys()&b.keys()):
        u,v=a[k],b[k]
        travel=max(np.linalg.norm(v.a-u.a),np.linalg.norm(v.b-u.b))+abs(v.radius-u.radius)
        if (not same_epoch or travel>max_speed*dt or travel>max_travel*max_substeps):
            discarded.add(k)
        else:
            accepted[k]=travel
    n=max(1,int(np.ceil(max(accepted.values(),default=0.)/max_travel)))
    samples=[]
    for i in range(1,n+1):
        t=i/n
        samples.append(tuple(Capsule(k,(1-t)*a[k].a+t*b[k].a,
                                     (1-t)*a[k].b+t*b[k].b,
                                     (1-t)*a[k].radius+t*b[k].radius)
                             for k in accepted))
    return samples,tuple(sorted(discarded))


def contact_forces(points,area,free,proxies,*,pressure_gradient=2e6,
                   max_pressure=2e4,max_node_force=2.):
    """F = min(k*depth, pressure_cap)*tributary_area*normal.

    Deepest overlapping proxy per hand avoids multiplying force by the
    number of overlapping capsules. Opposing hands remain independent.
    Interior nodes must have zero area; pinned nodes receive no force.
    Exact centerline has undefined outward direction and is flagged.
    No friction, adhesion, grasp or contact constraint in this baseline.
    """
    x=np.asarray(points,dtype=float)
    a=np.asarray(area,dtype=float)
    f=np.asarray(free)
    if (x.ndim!=2 or x.shape[1]!=3 or a.shape!=(len(x),) or f.shape!=(len(x),)
            or f.dtype.kind!="b" or not np.isfinite(x).all()
            or not np.isfinite(a).all() or np.any(a<0)
            or not np.isfinite([pressure_gradient,max_pressure,max_node_force]).all()
            or min(pressure_gradient,max_pressure,max_node_force)<=0):
        raise ValueError("Invalid contact inputs")
    active=f&(a>0)
    forces=np.zeros_like(x)
    max_depth=np.zeros(len(x))
    ambiguous=np.zeros(len(x),bool)
    proxies=_checked(proxies)
    for side in (0,100):
        best=np.zeros(len(x))
        normal=np.zeros_like(x)
        for k,c in sorted(proxies.items()):
            if not side<=k<side+37:
                continue
            ab=c.b-c.a
            l2=float(ab@ab)
            u=np.clip((x-c.a)@ab/l2,0,1) if l2>0 else np.zeros(len(x))
            d=x-c.a-u[:,None]*ab
            length=np.linalg.norm(d,axis=1)
            depth=np.maximum(c.radius-length,0.)
            take=active&(depth>best)
            best[take]=depth[take]
            normal[take]=0
            good=take&(length>1e-10)
            normal[good]=d[good]/length[good,None]
        ambiguous|=(best>0)&(np.linalg.norm(normal,axis=1)<.5)
        max_depth=np.maximum(max_depth,best)
        magnitude=np.minimum(pressure_gradient*best,max_pressure)*a
        forces+=magnitude[:,None]*normal
    norm=np.linalg.norm(forces,axis=1)
    forces*=np.minimum(1.,max_node_force/np.maximum(norm,1e-30))[:,None]
    return forces,dict(contact_nodes=int(np.count_nonzero(max_depth)),
                       max_penetration_m=float(max_depth.max(initial=0.)),
                       ambiguous_nodes=int(ambiguous.sum()),
                       max_node_force_n=float(np.linalg.norm(forces,axis=1).max(initial=0.)))


def boundary_triangles(tets):
    """Oriented outer triangles of a qualified tetrahedral mesh."""
    faces = tets[:, [[0, 2, 1], [0, 3, 2], [0, 1, 3], [1, 2, 3]]].reshape(-1, 3)
    _, inverse, counts = np.unique(np.sort(faces, axis=1), axis=0, return_inverse=True, return_counts=True)
    return faces[counts[inverse] == 1]


def boundary_areas(nodes,tets):
    """Lumped rest boundary triangle areas; no interior-node penalty."""
    from mesh_qualification import qualify_rest
    x=np.asarray(nodes,dtype=float)
    t=np.asarray(tets)
    if not qualify_rest(x,t)["accepted"]:
        raise ValueError("Unqualified mesh")
    b=boundary_triangles(t)
    area=.5*np.linalg.norm(np.cross(x[b[:,1]]-x[b[:,0]],x[b[:,2]]-x[b[:,0]]),axis=1)
    out=np.zeros(len(x))
    for k in range(3):
        np.add.at(out,b[:,k],area/3)
    return out
