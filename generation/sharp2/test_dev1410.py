import numpy as np
from PIL import Image
from metric_integrity import digest
from sapiens_guidance import prepare
from human_depth import fuse

def test_normal_transport(tmp_path):
    im=tmp_path/'rgb.png'; Image.new('RGB',(16,16)).save(im)
    raw=tmp_path/'raw.npz'; out=tmp_path/'out.npz'
    p=np.zeros((16,16,3)); p[...,2]=-2
    n=np.zeros_like(p); n[...,2]=-1
    np.savez(raw,points=p,alpha=np.ones(p.shape[:2]),normals=n,normal_convention='pointmap_xyz',rgb_to_map=[[1,0,0],[0,1,0]],axes=np.diag([1,-1,-1]),metres_per_unit=1,convention='camera_xyz_explicit',image_sha256=digest(im))
    prepare(raw,im,out)
    with np.load(out) as d: np.testing.assert_allclose(d['normals'][...,2],1)

def test_no_cross_surface_blur():
    d=np.ones((80,80),np.float32)*2; d[:,40:]=4
    h=d.copy(); h[:,40:]*=1.2
    o,r=fuse(d,h,np.ones_like(d),strength=1,detail=1)
    np.testing.assert_allclose(o[20:60,35:40],o[20:60,20:25],rtol=1e-5)
