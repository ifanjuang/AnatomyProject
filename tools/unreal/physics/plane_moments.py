"""CPU reference, SI units, column-vector affine maps. No solver dependency.
Two half-space maps must coincide on the plane. Finite tet support is NOT implied.
"""
from dataclasses import dataclass
import math
import numpy as np


def checked_gaussian(mean, covariance):
    p, s = np.asarray(mean, dtype=float), np.asarray(covariance, dtype=float)
    if p.shape != (3,) or s.shape != (3,3) or not np.isfinite(p).all() or not np.isfinite(s).all():
        raise ValueError('Invalid Gaussian')
    if not np.allclose(s,s.T,rtol=1e-12,atol=0) or np.any(np.linalg.eigvalsh(s)<=0):
        raise ValueError('Covariance must be symmetric positive definite')
    return p,s


def face_risks(mean, covariance, origins, inward_normals):
    """Probability of crossing each inward half-space; union bound, not mesh ownership."""
    p,s=checked_gaussian(mean,covariance)
    o,n=np.asarray(origins,float),np.asarray(inward_normals,float)
    if o.ndim!=2 or o.shape[1]!=3 or n.shape!=o.shape or not np.isfinite(o).all() or not np.isfinite(n).all():
        raise ValueError('Invalid faces')
    lengths=np.linalg.norm(n,axis=1)
    if np.any(lengths<=0) or not np.isfinite(lengths).all():
        raise ValueError('Invalid normal')
    n=n/lengths[:,None]
    d=np.einsum('ij,ij->i',p-o,n)
    sd=np.sqrt(np.einsum('ij,jk,ik->i',n,s,n))
    return np.array([.5*math.erfc(float(z)/math.sqrt(2)) for z in d/sd])


@dataclass(frozen=True)
class PlaneMoments:
    offset: np.ndarray
    covariance: np.ndarray
    normal: np.ndarray
    swapped: bool
    probability: float
    rectified_mean: float
    residual_variance: float


def compile_plane(mean,covariance,face_point,normal):
    """Precompute moments for the rarer half-space (avoid positive-tail cancellation)."""
    p,s=checked_gaussian(mean,covariance)
    o,n=np.asarray(face_point,float),np.asarray(normal,float)
    if o.shape!=(3,) or n.shape!=(3,) or not np.isfinite(o).all() or not np.isfinite(n).all():
        raise ValueError('Invalid plane')
    length=np.linalg.norm(n)
    if not np.isfinite(length) or length<=0:
        raise ValueError('Invalid normal')
    n=n/length
    delta=p-o
    m=float(n@delta)
    swapped=m>0
    if swapped:
        n=-n
        m=-m
    sigma=math.sqrt(float(n@s@n))
    z=m/sigma
    prob=.5*math.erfc(-z/math.sqrt(2))
    phi=math.exp(-.5*z*z)/math.sqrt(2*math.pi)
    # Standardized moments. At |z| > 38 the omitted tail underflows in FP64.
    if z < -38:
        e=second=0.
    else:
        e=max(0.,phi+z*prob)
        second=max(0.,(1+z*z)*prob+z*phi)
    residual=max(0.,second-e*e-prob*prob)*sigma*sigma
    return PlaneMoments(delta.copy(),s.copy(),n,swapped,prob,sigma*e,residual)


def transport_plane(binding, minus, plus, face_image, tolerance=1e-8):
    """Exact first two moments of the infinite two-half-space map in FP64.
    Reject nonmatching tangential derivatives or inverted affine transforms.
    No per-Gaussian SH rotation is inferred from the moment covariance.
    """
    a,b,y=np.asarray(minus,float),np.asarray(plus,float),np.asarray(face_image,float)
    if a.shape!=(3,3) or b.shape!=(3,3) or y.shape!=(3,) or not all(np.isfinite(v).all() for v in (a,b,y)) or not math.isfinite(tolerance) or tolerance<0:
        raise ValueError('Invalid deformation')
    if np.linalg.det(a)<=0 or np.linalg.det(b)<=0:
        raise ValueError('Inverted or singular deformation')
    if binding.swapped:
        a,b=b,a
    n=binding.normal
    jump=b-a
    v=jump@n
    if np.linalg.norm(jump-np.outer(v,n))>tolerance*max(1.,np.linalg.norm(a),np.linalg.norm(b)):
        raise ValueError('Discontinuous tangential mapping')
    mean=y+a@binding.offset+v*binding.rectified_mean
    # Regression term + nonnegative orthogonal residual; avoids cancellation.
    f=a+binding.probability*np.outer(v,n)
    cov=f@binding.covariance@f.T+binding.residual_variance*np.outer(v,v)
    cov=.5*cov+.5*cov.T
    if not np.isfinite(mean).all() or not np.isfinite(cov).all() or np.any(np.linalg.eigvalsh(cov)<=0):
        raise ValueError('Invalid output moments')
    return mean,cov


def sigma_points(mean,covariance,count=6):
    """Positive equal-weight cubature; exact first two moments for affine maps."""
    p,s=checked_gaussian(mean,covariance)
    if count==6:
        q=np.sqrt(3)*np.vstack((np.eye(3),-np.eye(3)))
    elif count==4:
        q=np.array([[1,1,1],[1,-1,-1],[-1,1,-1],[-1,-1,1]])
    else:
        raise ValueError('Expected 4 or 6 samples')
    return p+q@np.linalg.cholesky(s).T


def sample_moments(samples):
    q=np.asarray(samples,float)
    if q.ndim!=2 or q.shape[1]!=3 or not len(q) or not np.isfinite(q).all():
        raise ValueError('Invalid samples')
    p=q.mean(axis=0)
    d=q-p
    return p,d.T@d/len(q)
