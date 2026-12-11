"""Surface-aligned 3DGS footprints for Direct GS, in the +Z camera frame.

Local unprojection Jacobian maps pixel-space standard deviations to a 3D
covariance. A small normal thickness keeps it full rank. Depth discontinuities
and invalid pixels limit the tangent footprint, not the Gaussian centre.
No neural model, no CUDA dependency. Work in bounded-size point batches.
"""
import numpy as np


def _axis(depth, valid, x, y, z, width, focal, axis, edge):
    h, w = depth.shape
    # Local derivatives: use central differences when possible, otherwise
    # a one-sided derivative on the same surface, never across a depth jump.
    def adjacent(sign):
        xx = x + (sign if axis == 0 else 0)
        yy = y + (sign if axis == 1 else 0)
        inside = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
        xx = np.clip(xx, 0, w-1); yy = np.clip(yy, 0, h-1)
        other = depth[yy, xx]
        ok = inside & valid[yy, xx] & (np.abs(other-z) <= edge*z)
        return np.where(ok, other, z), ok
    plus, op = adjacent(1); minus, om = adjacent(-1)
    dz = (plus-minus) / np.maximum(op.astype(np.float32)+om.astype(np.float32), 1.)
    # d P / d pixel = ray * dz/dpixel + z * d ray/dpixel
    ray = np.stack(((x-(w-1)/2)/focal, (y-(h-1)/2)/focal, np.ones_like(z)), axis=1).astype(np.float32)
    tangent = ray * dz[:, None]
    tangent[:, axis] += z/focal
    # Search along both axes through the intended 2-sigma footprint. Cap
    # the search and footprint at 32 pixels of radius for bounded CPU work.
    # This is not a hard mask: Gaussian tails extend beyond 2 sigma.
    sigma = np.minimum(.65*width, 16.).astype(np.float32)
    steps = np.ceil(2*sigma+.5).astype(np.int32)
    for sign in (-1, 1):
        active = np.arange(len(x)); prev = z.copy()
        for step in range(1, int(steps.max(initial=0))+1):
            active = active[steps[active] >= step]
            if not len(active): break
            xx = x[active] + (sign*step if axis == 0 else 0)
            yy = y[active] + (sign*step if axis == 1 else 0)
            inside = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
            # Image border is not an observed depth discontinuity.
            active=active[inside]; xx=xx[inside]; yy=yy[inside]
            if not len(active): break
            other = depth[yy, xx]
            ok = valid[yy, xx] & (np.abs(other-prev[active]) <= edge*prev[active])
            hits = active[~ok]
            sigma[hits] = np.minimum(sigma[hits], max(.25,(step-.5)/2))
            prev[active[ok]] = other[ok]
            active = active[ok]
    return tangent, sigma


def footprints(depth, valid, x, y, wx, wy, focal, edge=.05, thickness=.15, batch=65536, max_stretch=4.):
    """Return positive standard deviations and normalized WXYZ rotations.

    Tangential covariance is J diag(sx**2,sy**2) J.T, where J is the local
    3x2 unprojection Jacobian. Eigenvectors become rotation columns.
    """
    from scipy.spatial.transform import Rotation
    if not (0 < edge < 1 and 0 < thickness < 1 and batch > 0 and np.isfinite(max_stretch) and max_stretch>=1):
        raise ValueError('Invalid footprint parameters')
    n = len(x); scales = np.empty((n,3), np.float32); quats = np.empty((n,4), np.float32)
    for i in range(0,n,batch):
        sl = slice(i,i+batch); xx=x[sl]; yy=y[sl]; z=depth[yy,xx]
        tx,sx=_axis(depth,valid,xx,yy,z,wx[sl],focal,0,edge)
        ty,sy=_axis(depth,valid,xx,yy,z,wy[sl],focal,1,edge)
        # SVD of the weighted tangents gives the covariance eigensystem,
        # without constructing an ill-conditioned 3x3 covariance matrix.
        j=np.stack((tx*sx[:,None],ty*sy[:,None]),axis=2)
        u,s,_=np.linalg.svd(j,full_matrices=False)
        # Bound grazing-angle / depth-gradient blowups relative to the local
        # projected footprint. Keep both singular directions and their rotation.
        cap=max_stretch*z/focal*np.maximum(sx,sy)
        s=np.minimum(s,cap[:,None])
        a,b=u[:,:,0],u[:,:,1]; normal=np.cross(a,b)
        # The third column is a cross product, ensuring a proper rotation.
        r=np.stack((a,b,normal),axis=2)
        q=Rotation.from_matrix(r).as_quat()[:,[3,0,1,2]]
        q[q[:,0]<0]*=-1
        scales[sl]=np.maximum(np.column_stack((s,s[:,1]*thickness)),1e-8)
        quats[sl]=q
    return scales, quats
