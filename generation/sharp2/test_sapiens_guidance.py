import numpy as np
import pytest
from sapiens_guidance import convert,prepare
from metric_integrity import digest
from PIL import Image

def test_crop_axes_and_scale():
    p=np.zeros((4,5,3)); p[...,2]=-200; a=np.ones((4,5)); z,m=convert(p,a,(6,7),[[1,0,-1],[0,1,-1]],np.diag([1,-1,-1]),.01)
    np.testing.assert_allclose(z[1:5,1:6],2); assert np.isnan(z[0]).all(); assert not m[0].any()

def test_invalid_support():
    p=np.ones((4,4,3)); p[1,1]=np.nan
    z,a=convert(p,np.ones((4,4)),(3,3),[[1,0,.5],[0,1,.5]],np.eye(3),1)
    assert np.isnan(z[0,0]); assert a[0,0]==0

def test_prepare(tmp_path):
    im=tmp_path/'rgb.png'; Image.new('RGB',(16,16)).save(im); raw=tmp_path/'raw.npz'; out=tmp_path/'out.npz'
    np.savez(raw,points=np.ones((16,16,3)),alpha=np.ones((16,16)),rgb_to_map=[[1,0,0],[0,1,0]],axes=np.eye(3),metres_per_unit=2,convention='camera_xyz_explicit',image_sha256=digest(im))
    prepare(raw,im,out)
    with np.load(out) as d: assert np.all(d['depth']==2)
    Image.new('RGB',(17,16)).save(im)
    with pytest.raises(ValueError,match='digest'): prepare(raw,im,out)
