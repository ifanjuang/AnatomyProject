"""Real 3DGS SH rotation, channel-major coefficients, degrees 1–3."""
import numpy as np
try:
    from scipy.special import sph_harm_y
    def sph_harm(m,l,t,p): return sph_harm_y(l,m,p,t)
except ImportError:
    from scipy.special import sph_harm


def basis(directions, degree):
    x,y,z=np.asarray(directions).T
    theta=np.arctan2(y,x); phi=np.arccos(np.clip(z,-1,1))
    cols=[]
    for m in range(-degree,degree+1):
        h=sph_harm(abs(m),degree,theta,phi)
        cols.append(np.sqrt(2)*h.imag if m<0 else np.sqrt(2)*h.real if m>0 else h.real)
    return np.column_stack(cols)


def blocks(rotation, degree):
    # Overdetermined deterministic spherical sampling; each band is closed under rotation.
    i=np.arange(64)+.5; z=1-2*i/64; a=i*np.pi*(3-np.sqrt(5)); r=np.sqrt(1-z*z)
    d=np.column_stack((r*np.cos(a),r*np.sin(a),z))
    for l in range(1,degree+1):
        A=basis(d,l); B=basis(d@rotation,l)
        M=np.linalg.lstsq(A,B,rcond=None)[0]
        if not np.allclose(A@M,B,atol=1e-12) or not np.allclose(M.T@M,np.eye(2*l+1),atol=1e-12):
            raise ValueError('SH rotation failed numerical validation')
        yield l,M


def rotate_rest(vertices, out, rotation):
    names=[k for k in vertices.dtype.names if k.startswith('f_rest_')]
    if not names or not any(np.any(vertices[k]!=0) for k in names): return
    n=len(names); degree={9:1,24:2,45:3}.get(n)
    if degree is None or set(names)!={f'f_rest_{i}' for i in range(n)}: raise ValueError('unsupported directional SH schema')
    stride=n//3
    for l,M in blocks(rotation,degree):
        start=l*l-1; end=(l+1)**2-1
        for c in range(3):
            keys=[f'f_rest_{c*stride+j}' for j in range(start,end)]
            for offset in range(0,len(vertices),65536):
                sl=slice(offset,offset+65536); v=np.column_stack([vertices[k][sl] for k in keys])
                if not np.isfinite(v).all(): raise ValueError('nonfinite SH')
                v=v@M.T
                for j,k in enumerate(keys): out[k][sl]=v[:,j]
