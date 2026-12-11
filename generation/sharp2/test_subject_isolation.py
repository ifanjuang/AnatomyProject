import json
import numpy as np
import pytest
import torch
from PIL import Image
from multisource_job import G
from reference_raster import ReferenceRaster
from subject_isolation import classify, mask_regions, source_gate, subset, run
from native_reference import publish
from native_transport import state
from enhanced_ply import write, inspect
from metric_integrity import digest


def scene():
    p=torch.tensor([[[-.7,0.,2.],[.7,0.,2.],[1.4,0.,4.],[0.,0.,2.]]])
    q=torch.tensor([[[1.,0.,0.,0.]]*4]);s=torch.full_like(p,.035)
    g=G(p,s,q,torch.full_like(p,.25),torch.tensor([[.99,.99,.00001,.99]]))
    mask=torch.full((24,32),128,dtype=torch.uint8);mask[:,:14]=255;mask[:,18:]=0
    return g,mask


def test_source_visibility_labels_and_gate():
    g,m=scene();r=ReferenceRaster();out=classify(g,m,24.,r)
    assert out['label'].tolist()==[1,2,0,0]
    keep=out['label']!=2;candidate=subset(g,keep)
    assert torch.equal(candidate.mean_vectors,g.mean_vectors[:,keep])
    assert source_gate(g,candidate,m,24.,r)['accepted']
    assert not source_gate(g,subset(g,torch.tensor([False,True,True,True])),m,24.,r)['accepted']


def test_mask_margin_and_invalid_regions():
    g,m=scene();fg,bg=mask_regions(m,2)
    assert not (fg&bg).any() and not fg[:,12:].any() and not bg[:,:20].any()
    with pytest.raises(ValueError,match='nonempty'):classify(g,torch.full_like(m,255),24.,ReferenceRaster())
    with pytest.raises(ValueError):mask_regions(m.float())


def test_sealed_job_without_grade_or_transport(tmp_path):
    g,m=scene();job=tmp_path/'job';(job/'cache').mkdir(parents=True)
    (job/'cache/000000.npz').write_bytes(b'depth')
    Image.new('RGB',(32,24),(137,137,137)).save(job/'cache/000000.png')
    (job/'animation.json').write_text(json.dumps(dict(kind='image',frames=[dict(name='000000')],metric_scale=1)))
    # Use small but finite opacities, native writer preserves source bytes.
    nr=publish(job,'000000',state(g),24.,(24,32),dict(grid_lhw=[1,1,4],native_global_scale=1.),lambda a,f,hw,p:write(p,a,f,hw[1],hw[0]))
    mp=tmp_path/'mask.png';Image.fromarray(m.numpy()).save(mp)
    out=tmp_path/'isolation';report=run(job,mp,out,export=True,device='cpu',backend=ReferenceRaster())
    assert report['status']=='source_gate_passed' and not report['geometry_published']
    assert report['counts']==dict(unknown=2,subject=1,background=1)
    assert digest(job/'native_reference/000000.ply')==nr['ply_sha256']
    assert not list(out.rglob('*.ply'))
    with np.load(out/'row_labels.npz') as data:assert data['kept_native_ids'].tolist()==[0,2,3]
    with pytest.raises(ValueError,match='outside'):run(job,mp,job/'isolation',device='cpu',backend=ReferenceRaster())
    Image.new('L',(16,12)).save(mp)
    with pytest.raises(ValueError,match='no automatic resize'):run(job,mp,tmp_path/'wrong',device='cpu',backend=ReferenceRaster())


def test_subset_export_preserves_original_attributes(tmp_path):
    g,_=scene();source=tmp_path/'source.ply';dest=tmp_path/'cut.ply'
    original=state(g);write(source,original,24.,32,24)
    v,_=inspect(source,24.,32,24,mmap=False)
    keep=torch.tensor([True,False,True,True]);final=state(subset(g,keep));final['ids']=np.flatnonzero(keep.numpy())
    write(dest,final,24.,32,24,source_vertices=v,original_state=original)
    np.testing.assert_array_equal(inspect(dest,24.,32,24,mmap=False)[0],v[keep.numpy()])


@pytest.mark.skipif(not torch.cuda.is_available(),reason='requires native gsplat CUDA')
def test_native_cuda_isolation():
    from raster_backend import RasterBackend
    g,m=scene();g=G(*(x.cuda() for x in g));m=m.cuda();r=RasterBackend()
    out=classify(g,m,24.,r)
    assert out['label'].tolist()==[1,2,0,0]
    assert source_gate(g,subset(g,out['label']!=2),m,24.,r)['accepted']
