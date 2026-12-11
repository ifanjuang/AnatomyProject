import numpy as np
import pytest
from PIL import Image
from metric_integrity import digest
from subject_mask import trimap,matting_alpha,read_aligned_mask,sam_alpha


def test_soft_alpha_unknown_and_digest(tmp_path):
    a=np.array([[0,.01,.02,.5,.98,.99,1]],np.float32)
    assert trimap(a,a.shape).tolist()==[[0,0,128,128,128,255,255]]
    image=tmp_path/'rgb.png';Image.new('RGB',(7,1)).save(image)
    path=tmp_path/'a.npz';np.savez(path,alpha=a,image_sha256=digest(image))
    np.testing.assert_array_equal(read_aligned_mask(path,image,a.shape),trimap(a,a.shape))
    Image.new('RGB',(7,1),(255,0,0)).save(image)
    with pytest.raises(ValueError,match='digest'):read_aligned_mask(path,image,a.shape)
    with pytest.raises(ValueError):trimap(a*2,a.shape)
    with pytest.raises(ValueError):trimap(np.full(a.shape,np.nan),a.shape)


def test_matting_postprocess_no_crop():
    class Processor:
        do_pad=False;do_center_crop=False;do_resize=True
        def post_process_image_matting(self,outputs,*,target_sizes):
            assert target_sizes==[(4,6)]
            return [dict(alpha=np.zeros((1,4,6),np.float32))]
    p=Processor();assert matting_alpha(p,None,(4,6)).shape==(4,6)
    p.do_pad=True
    with pytest.raises(ValueError,match='crop/pad'):matting_alpha(p,None,(4,6))


def test_explicit_sam_choice_and_alignment(tmp_path):
    image=tmp_path/'rgb.png';Image.new('RGB',(8,4)).save(image)
    m=np.zeros((2,2,4),bool);m[0,:,:2]=True;m[1,:,2:]=True
    data=tmp_path/'sam.npz';np.savez(data,segments=m,segment_size=[4,2],image_hw=[4,8],image_sha256=digest(image),sam_model='fixture',sam_revision='test')
    a,report=sam_alpha(data,image,(4,8),[1]);assert report['segments']==[1] and np.all(a[:,:4]==0) and np.all(a[:,4:]==1)
    with pytest.raises(ValueError,match='unique'):sam_alpha(data,image,(4,8),[1,1])
    with pytest.raises(ValueError,match='bounds'):sam_alpha(data,image,(4,8),[2])
    with pytest.raises(ValueError,match='grid'):sam_alpha(data,image,(8,4),[1])
    np.savez(data,segments=m,segment_size=[4,2])
    with pytest.raises(ValueError,match='digest'):sam_alpha(data,image,(4,8),[1])
