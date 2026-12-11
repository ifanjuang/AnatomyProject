import numpy as np
import pytest
from native_reference import publish,verify
from enhanced_ply import write
from test_loss_aware_topology import state


def test_immutable_reference_and_integrity(tmp_path):
    job=tmp_path; (job/'cache').mkdir(); frame='000000'
    (job/'cache'/f'{frame}.png').write_bytes(b'image fixture')
    (job/'cache'/f'{frame}.npz').write_bytes(b'depth fixture')
    s=state(2);r=dict(grid_lhw=[2,1,1],native_global_scale=.8512)
    def writer(g,f,hw,path):write(path,g,f,hw[1],hw[0])
    record=publish(job,frame,s,100.,(16,12),r,writer)
    assert record==verify(job,frame)
    assert r['native_reference']['ply']=='native_reference/000000.ply'
    with pytest.raises(FileExistsError):publish(job,frame,s,100.,(16,12),r,writer)
    (job/'cache'/f'{frame}.png').write_bytes(b'changed')
    with pytest.raises(ValueError,match='integrity'):verify(job,frame)


def test_reference_rejects_wrong_grid_before_publication(tmp_path):
    (tmp_path/'cache').mkdir();(tmp_path/'cache/000000.png').write_bytes(b'a');(tmp_path/'cache/000000.npz').write_bytes(b'b')
    r=dict(grid_lhw=[2,2,2],native_global_scale=.85)
    def writer(g,f,hw,path):write(path,g,f,hw[1],hw[0])
    with pytest.raises(ValueError,match='grid count'):publish(tmp_path,'000000',state(2),100.,(16,12),r,writer)
    assert not list((tmp_path/'native_reference').glob('*.ply'))


def test_publication_validation_never_maps_temporary_files(tmp_path,monkeypatch):
    """Platform-independent regression: a retained traceback must not own a map."""
    from enhanced_ply import inspect
    from ply_audit import audit, read_vertices
    (tmp_path/'cache').mkdir();(tmp_path/'cache/000000.png').write_bytes(b'a');(tmp_path/'cache/000000.npz').write_bytes(b'b')
    def no_map(*args,**kwargs):raise AssertionError('publication must not memory-map a file it may remove')
    monkeypatch.setattr(np,'memmap',no_map)
    def writer(g,f,hw,path):write(path,g,f,hw[1],hw[0])
    report=dict(grid_lhw=[2,2,2],native_global_scale=.85)
    with pytest.raises(ValueError,match='grid count') as failure:
        publish(tmp_path,'000000',state(2),100.,(16,12),report,writer)
    assert failure.traceback
    assert not list((tmp_path/'native_reference').iterdir())
    report['grid_lhw']=[2,1,1]
    result=publish(tmp_path,'000000',state(2),100.,(16,12),report,writer)
    assert report['native_reference']['manifest']=='native_reference/000000.json'
    assert verify(tmp_path,'000000')==result
    p=tmp_path/'native_reference/000000.ply'
    v,_=read_vertices(p,mmap=False)
    assert v.flags.owndata
    np.testing.assert_array_equal(v,inspect(p,100.,12,16,mmap=False)[0])
    assert audit(p,mmap=False)['status']=='passed'


def test_invalid_camera_cleanup_with_retained_traceback(tmp_path):
    (tmp_path/'cache').mkdir();(tmp_path/'cache/000000.png').write_bytes(b'a');(tmp_path/'cache/000000.npz').write_bytes(b'b')
    def wrong_camera(g,f,hw,path):write(path,g,f+1,hw[1],hw[0])
    with pytest.raises(ValueError,match='camera mismatch') as failure:
        publish(tmp_path,'000000',state(2),100.,(16,12),dict(grid_lhw=[2,1,1],native_global_scale=.85),wrong_camera)
    assert failure.traceback
    assert not list((tmp_path/'native_reference').iterdir())


@pytest.mark.parametrize('bad,field,count',[ (float('inf'),'opacity','posinf'),
    (float('-inf'),'opacity','neginf'), (float('nan'),'f_dc_0','nan') ])
def test_invalid_reference_reports_field_and_cleans(tmp_path,bad,field,count):
    import json
    from native_reference import NativeReferenceAuditError
    from ply_audit import read_vertices
    (tmp_path/'cache').mkdir();(tmp_path/'cache/000000.png').write_bytes(b'a');(tmp_path/'cache/000000.npz').write_bytes(b'b')
    def writer(g,f,hw,path):
        write(path,g,f,hw[1],hw[0])
        v,_=read_vertices(path,mmap=False)
        with path.open('r+b') as stream:
            while stream.readline().strip()!=b'end_header':pass
            stream.seek(v.dtype.fields[field][1],1)
            stream.write(np.asarray([bad],dtype='<f4').tobytes())
    with pytest.raises(NativeReferenceAuditError) as err:
        publish(tmp_path,'000000',state(2),100.,(16,12),dict(grid_lhw=[2,1,1],native_global_scale=.85),writer)
    details=json.loads(str(err.value).split('failed: ',1)[1].split('; native tensors:',1)[0])
    assert details['nonfinite']==1
    assert details['nonfinite_fields'][field][count]==1
    assert details['nonfinite_fields'][field]['first_rows']==[0]
    assert not list((tmp_path/'native_reference').iterdir())


def test_raw_tensor_diagnostics_does_not_change_endpoints():
    from native_reference import _tensor_diagnostics
    from types import SimpleNamespace
    a=np.array([0.,1.,.5,np.nan,-.1])
    result=_tensor_diagnostics(SimpleNamespace(opacities=a))['opacities']
    assert result['zero']==1 and result['one']==1
    assert result['outside_unit_interval']==1 and result['nonfinite']==1
    np.testing.assert_array_equal(a,[0.,1.,.5,np.nan,-.1])
