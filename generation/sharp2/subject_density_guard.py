"""Conservative subject-only topology admission, in the *source* camera.
A finite projected support is a proxy for the raster footprint, not an absolute
zero-tail guarantee. No foreground/background inference from RGB gradients.
"""
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt
from scipy.spatial.transform import Rotation
from camera_contract import intrinsics, projection_jacobian
from metric_integrity import digest


class SubjectGuard:
    def __init__(self, alpha):
        a=np.asarray(alpha,dtype=np.float32)
        if a.ndim!=2 or not np.isfinite(a).all() or np.any((a<0)|(a>1)):
            raise ValueError('invalid subject alpha')
        self.core=a>=.99
        if not self.core.any() or not (a<=.01).any():
            raise ValueError('subject mask needs confident foreground and background')
        # Outside the frame is unobserved, hence protected as well.
        self.distance=distance_transform_edt(np.pad(self.core,1))[1:-1,1:-1]
        self.alpha=a.copy()

    def safe(self,data,K):
        """Require a conservative circle enclosing the projected 3.5-sigma ellipse.
        Includes the classic rasterizer covariance floor and a pixel-cell margin.
        Uses all three Gaussian axes, not merely its tangential covariance.
        """
        K=intrinsics(K);uv=np.asarray(data['uv']);n=len(uv);h,w=self.core.shape
        if uv.shape!=(n,2) or not np.issubdtype(uv.dtype,np.integer) or (uv<0).any() or (uv[:,0]>=w).any() or (uv[:,1]>=h).any():
            raise ValueError('invalid subject sample coordinates')
        ok=np.zeros(n,bool)
        for i in range(0,n,32768):
            sl=slice(i,min(i+32768,n));x,y=uv[sl].T
            p=np.asarray(data['means'][sl],float);s=np.asarray(data['scales'][sl],float);q=np.asarray(data['quats'][sl],float)
            if not np.isfinite(s).all() or (s<=0).any() or not np.isfinite(q).all():raise ValueError('invalid Gaussian footprint')
            pr=p@K.T; center=pr[:,:2]/pr[:,2:]
            if not np.allclose(center,uv[sl],rtol=0,atol=.002):raise ValueError('subject footprint projection mismatch')
            R=Rotation.from_quat(q[:,[1,2,3,0]]).as_matrix();A=projection_jacobian(p,K)@(R*s[:,None,:]);C=A@A.transpose(0,2,1)
            radius=3.5*np.sqrt(np.maximum(np.linalg.eigvalsh(C)[:,-1],0)+.3)+np.sqrt(.5)
            ok[sl]=self.core[y,x]&(self.distance[y,x]>radius)
        return ok

    def report(self):
        return dict(policy='subject_only',foreground_threshold=.99,background_threshold=.01,protected_pixels=int((~self.core).sum()),foreground_pixels=int(self.core.sum()),background_pixels=int((self.alpha<=.01).sum()),support_sigma=3.5,raster_variance_px2=.3,source_camera_only=True)


def load_guard(path,raw,*,image_sha256,context_sha256,shape):
    """Require exactly the HD matting artifact used to create the raw pointmap."""
    path=Path(path);sha=digest(path)
    with np.load(path,allow_pickle=False) as d:
        if str(d['image_sha256'].item())!=image_sha256 or str(d['context_sha256'].item())!=context_sha256:
            raise ValueError('subject mask provenance mismatch')
        a=d['alpha']
        if a.shape!=tuple(shape):raise ValueError('subject mask grid mismatch')
    with np.load(raw,allow_pickle=False) as d:
        if 'mask_sha256' not in d or str(d['mask_sha256'].item())!=sha:
            raise ValueError('pointmap must use the same subject mask')
    if digest(path)!=sha:raise ValueError('subject mask changed')
    return SubjectGuard(a)


def protect_raster(gate,base_folder,candidate_folder,base_views,candidate_views,guard):
    """No extra spill into protected source pixels beyond one 8-bit code value."""
    from PIL import Image
    if not gate['native_raster']:
        gate['status']='diagnostic_gate_not_passed';gate['subject_background']=dict(status='native_raster_required');return gate
    def source(folder,views,key):
        v=next(x for x in views['views'] if x['yaw']==0)
        return np.asarray(Image.open(Path(folder)/v[key]),dtype=np.int16)
    mask=~guard.core; a=source(base_folder,base_views,'alpha');b=source(candidate_folder,candidate_views,'alpha');c=source(base_folder,base_views,'rgb');d=source(candidate_folder,candidate_views,'rgb')
    if a.shape!=mask.shape or b.shape!=mask.shape or c.shape!=(*mask.shape,3) or d.shape!=c.shape:raise ValueError('subject render grid mismatch')
    delta_a=np.abs(a-b)[mask];delta_c=np.abs(c-d)[mask];bad=int(np.count_nonzero((np.abs(a-b)>1)[mask]|(np.abs(c-d).max(2)>1)[mask]))
    gate['subject_background']=dict(status='passed' if bad==0 else 'rejected',protected_pixels=int(mask.sum()),changed_pixels_above_one_code=bad,max_alpha_code_change=int(delta_a.max(initial=0)),max_rgb_code_change=int(delta_c.max(initial=0)))
    if bad:gate['status']='diagnostic_gate_not_passed'
    return gate
