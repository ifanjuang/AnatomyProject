import json
import numpy as np
import pytest
from hd_semantics import labels_contract,map_regions,regions
from test_prepare_9e_binding import context
from metric_integrity import digest


def taxonomy():return {str(i):('background' if i==0 else f'part{i}') for i in range(29)}


def test_mapping_preserves_boundaries():
    z=np.zeros((12,12),np.uint8);z[1:11,1:6]=1;z[1:11,6:11]=2
    r,a=map_regions(z,taxonomy(),{'part1':5,'part2':5},1)
    assert (r[1:11,1:11]==5).all() and not a[:,5:7].any() and a.sum()==48 and not a[0].any()


@pytest.mark.parametrize('m',[{'missing':1},{'background':1},{'part1':-1},{'part1':True}])
def test_mapping_rejects(m):
    with pytest.raises(ValueError):map_regions(np.ones((8,8),int),taxonomy(),m)


def test_bad_labels():
    with pytest.raises(ValueError):labels_contract(np.full((3,4),29),taxonomy(),(3,4))
    with pytest.raises(ValueError):labels_contract(np.ones((3,4)),taxonomy(),(3,4))


def test_regions_sealed(tmp_path):
    _,ctx,r,image,K=context(tmp_path);d=tmp_path/'sem';d.mkdir();f=d/'evidence.npz';names=taxonomy();sha=digest(image);ch=digest(ctx/'context.json');hw=r['target_hw']
    labels=np.ones(hw,np.uint8);np.savez(f,labels=labels,image_sha256=sha,context_sha256=ch,reference_intrinsics=K,id2label_json=json.dumps(names))
    rep=dict(schema='sharp2.hd_evidence/1',mode='segmentation',rgb_sha256=sha,context_sha256=ch,artifact_sha256=digest(f),model='test',revision='a'*40,id2label=names)
    (d/'report.json').write_text(json.dumps(rep));cfg=tmp_path/'cfg';cfg.mkdir();m=cfg/'map.json';m.write_text(json.dumps(dict(model='test',revision='a'*40,region_namespace='reviewed-template',mapping={'part1':12},erosion_px=0)))
    out=tmp_path/'result';rr=regions(ctx,d,m,out);assert rr['allowed_pixels']==np.prod(hw)
    with np.load(out/'regions.npz') as a:assert (a['region']==12).all() and a['allowed'].all()
    f.write_bytes(b'changed')
    with pytest.raises(ValueError,match='seal'):regions(ctx,d,m,tmp_path/'bad')
