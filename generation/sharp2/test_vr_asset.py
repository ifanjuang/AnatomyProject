import json
import shutil
import numpy as np
import pytest
from enhanced_ply import write
from metric_integrity import digest
from test_loss_aware_topology import state
from vr_asset import publish,validate,remap_ids


def fixture(tmp):
    p=tmp/'model.ply'; s=state(3);s['ids']=np.array([12,42,99],np.int64)
    write(p,s,100,64,48)
    return p,s


def make(p,ids,**kw):
    return publish(p,ids,focal=100,width=64,height=48,source_sha256=digest(p),**kw)


def test_publish_preserves_ply_and_portable(tmp_path):
    p,s=fixture(tmp_path); sha=digest(p);m=make(p,s['ids']);r=validate(m)
    assert r['count']==3 and digest(p)==sha
    np.testing.assert_array_equal(np.fromfile(tmp_path/r['ids']['file'],dtype='<u8'),s['ids'])
    dest=tmp_path/'moved';dest.mkdir()
    for k in (m,p,tmp_path/r['ids']['file']):shutil.copy(k,dest/k.name)
    assert validate(dest/m.name)==r
    with pytest.raises(FileExistsError):make(p,s['ids'])


@pytest.mark.parametrize('bad',[[1,1,2],[-1,2,3],[1,2],[1.,2.,3.]])
def test_invalid_ids(tmp_path,bad):
    p,s=fixture(tmp_path)
    with pytest.raises(ValueError):make(p,bad)
    assert not list(tmp_path.glob('*.json')) and not list(tmp_path.glob('*.bin'))


@pytest.mark.parametrize('which',['geometry','ids'])
def test_tampering(tmp_path,which):
    p,s=fixture(tmp_path);m=make(p,s['ids']);r=validate(m)
    target=tmp_path/r[which]['file'];b=bytearray(target.read_bytes());b[-1]^=1;target.write_bytes(b)
    with pytest.raises(ValueError,match='digest mismatch'):validate(m)


@pytest.mark.parametrize('path',['../model.ply','C:/model.ply','/model.ply','model.ply:stream','..','model\\a.ply'])
def test_unsafe_path(tmp_path,path):
    p,s=fixture(tmp_path);m=make(p,s['ids']);r=validate(m);r['geometry']['file']=path;m.write_text(json.dumps(r))
    with pytest.raises(ValueError,match='member name'):validate(m)


def test_wrong_camera(tmp_path):
    p,s=fixture(tmp_path)
    with pytest.raises(ValueError,match='camera mismatch'):publish(p,s['ids'],focal=101,width=64,height=48,source_sha256=digest(p))


def test_remap():
    np.testing.assert_array_equal(remap_ids([12,42,99],[2,0,1]),[99,12,42])
    for bad in ([2,2,1],[-1,0,1],[3,0,1],[0,1],[0.,1.,2.]):
        with pytest.raises(ValueError):remap_ids([12,42,99],bad)


def test_optional_normals_identity(tmp_path):
    p,s=fixture(tmp_path);normal=tmp_path/'model.surface-normals.npz';sha=digest(p)
    fields={k:np.full((3,3),np.nan,np.float32) for k in ('normal_geometry_camera','normal_depth_camera','normal_external_camera','normal_geometry_local','normal_depth_local','normal_external_local')}
    np.savez(normal,ids=s['ids'][::-1],schema_version=1,ply_sha256=sha,normal_convention='camera_xyz_right_down_forward',surface_observation_valid=np.zeros(3,bool),**fields)
    with pytest.raises(ValueError,match='identity mismatch'):make(p,s['ids'],normals=normal)
    np.savez(normal,ids=s['ids'],schema_version=1,ply_sha256=sha,normal_convention='camera_xyz_right_down_forward',surface_observation_valid=np.zeros(3,bool),**fields)
    assert 'normals' in validate(make(p,s['ids'],normals=normal))


def test_shared_fixture_and_struct_decoder():
    from pathlib import Path
    import struct
    folder=Path(__file__).parent/'contracts'/'fixtures';m=validate(folder/'asymmetric.asset.json')
    ids=struct.unpack('<3Q',(folder/m['ids']['file']).read_bytes())
    assert ids==(12,42,99)
    assert tuple(remap_ids(ids,[2,0,1]))==(99,12,42)


def test_duplicate_manifest_key(tmp_path):
    p,s=fixture(tmp_path);m=make(p,s['ids']);m.write_text(m.read_text().replace('"count": 3','"count": 2, "count": 3'))
    with pytest.raises(ValueError,match='duplicate'):validate(m)


def test_failed_publication_does_not_remove_ply(tmp_path,monkeypatch):
    import vr_asset
    p,s=fixture(tmp_path);sha=digest(p)
    def fail(*args):raise OSError('disk error')
    monkeypatch.setattr(vr_asset,'atomic_report',fail)
    with pytest.raises(OSError):make(p,s['ids'])
    assert digest(p)==sha and not list(tmp_path.glob('*.json')) and not list(tmp_path.glob('*.bin'))
