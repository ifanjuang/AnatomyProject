import json
import numpy as np
import pytest
from PIL import Image
from benchmark_depth_sources import pack,compare


def test_common_support_and_no_scale_fit(tmp_path):
    image=tmp_path/'rgb.png';Image.new('RGB',(16,12)).save(image)
    d=np.full((12,16),2.,np.float32);d[:,8:]=4
    paths={}
    for name,z in [('ref',d),('exact',d.copy()),('scaled',d*2)]:
        if name=='exact':z[0,0]=np.nan
        source=tmp_path/(name+'.npy');np.save(source,z);target=tmp_path/(name+'.npz');pack(image,source,target,50);paths[name]=target
    r=compare(image,paths['ref'],{k:paths[k] for k in ('exact','scaled')})
    assert r['common_pixels']==191 and r['reference_kind']=='prediction' and r['no_scale_fit']
    assert r['results']['exact']['abs_relative_to_reference']==0 and r['results']['scaled']['abs_relative_to_reference']==1
    assert r['results']['scaled']['delta1_to_reference']==0 and r['results']['scaled']['adjacent_jump_f1']==1
    json.dumps(r,allow_nan=False)
    bad=tmp_path/'bad.npz';pack(image,tmp_path/'ref.npy',bad,51)
    with pytest.raises(ValueError,match='camera'):compare(image,paths['ref'],{'bad':bad})
    Image.new('RGB',(16,12),(1,2,3)).save(image)
    with pytest.raises(ValueError,match='digest'):compare(image,paths['ref'],{'bad':bad})


def test_pack_no_resize(tmp_path):
    image=tmp_path/'rgb.png';Image.new('RGB',(16,12)).save(image);source=tmp_path/'z.npy';np.save(source,np.ones((6,8)))
    with pytest.raises(ValueError,match='grid'):pack(image,source,tmp_path/'z.npz',50)


def test_pack_preserves_mask_and_refuses_existing_focal(tmp_path):
    image=tmp_path/'rgb.png';Image.new('RGB',(16,12)).save(image);source=tmp_path/'z.npz';mask=np.ones((12,16),bool);mask[0,0]=False
    np.savez(source,depth=np.ones((12,16),np.float32),valid=mask,focallength_px=50.)
    target=tmp_path/'packed.npz';pack(image,source,target,50)
    with np.load(target,allow_pickle=False) as d:np.testing.assert_array_equal(d['valid'],mask)
    with pytest.raises(ValueError,match='focal'):pack(image,source,tmp_path/'bad.npz',51)
