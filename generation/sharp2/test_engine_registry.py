import json
from pathlib import Path
import shutil
import pytest
from engine_registry import ROOT, load_registry, describe, torch_requirements
from worker_runtime import WORKER_PROFILES


def copy_config(tmp_path):
    for name in ('engine-registry.json','sources-lock.json','worker-constraints.txt','worker-constraints-next.txt'):
        shutil.copyfile(ROOT/name,tmp_path/name)
    return tmp_path/'engine-registry.json'


def test_catalogue_preserves_distinct_environments():
    d=load_registry(); assert len(set(WORKER_PROFILES.values()))==3
    assert d['profiles']['modern']['bootstrap_gsplat']=='gsplat==1.5.3'
    assert d['profiles']['modern']['target_gsplat']=='1.6.0'
    assert d['profiles']['next']['bootstrap_gsplat']=='gsplat==1.6.0'
    assert torch_requirements(ROOT,d['profiles']['next'])==['torch==2.15.0+cu132','torchvision==0.29.2+cu132']
    assert torch_requirements(ROOT,d['profiles']['modern'])==['torch==2.7.1+cu128','torchvision==0.22.1+cu128']


def test_capability_filter_is_not_availability():
    r=describe(profile='next',capability='normals')
    assert set(r['providers'])=={'sapiens2','marigold'}
    assert set(r['profiles'])=={'next'}
    assert not r['availability_verified'] and not r['native_cuda_verified']
    assert describe(capability='unknown')['providers']=={}


@pytest.mark.parametrize('field,value',[('directory','../worker'),('directory','.sharp2-worker'),('constraints','../lock.txt'),('cuda','13.4'),('wheel_index','https://invalid.example'),('sharp_source','unknown'),('isolated_extensions','true'),('target_gsplat','invalid')])
def test_profile_rejects_invalid_values(tmp_path,field,value):
    p=copy_config(tmp_path);d=json.loads(p.read_text());d['profiles']['next'][field]=value;p.write_text(json.dumps(d))
    with pytest.raises(ValueError):load_registry(tmp_path)


def test_rejects_duplicate_keys(tmp_path):
    p=copy_config(tmp_path);p.write_text(p.read_text().replace('"schema_version": 1','"schema_version": 1, "schema_version": 1'))
    with pytest.raises(ValueError,match='duplicate'):load_registry(tmp_path)


def test_rejects_cuda_constraint_drift(tmp_path):
    copy_config(tmp_path);p=tmp_path/'worker-constraints-next.txt';p.write_text(p.read_text().replace('+cu132','+cu128'))
    with pytest.raises(ValueError,match='CUDA constraint'):load_registry(tmp_path)


def test_registry_is_shared_by_powershell_scripts():
    for name in ('worker-env.ps1','migrate-gsplat.ps1'):
        assert 'engine-registry.json' in (ROOT/name).read_text()
    for name in ('setup.ps1','worker-env.ps1','migrate-gsplat.ps1'):
        script=(ROOT/name).read_text()
        assert 'torch==2.15.0+cu132' not in script and 'torch==2.7.1+cu128' not in script


def test_rejects_missing_source_pin(tmp_path):
    copy_config(tmp_path);p=tmp_path/'sources-lock.json';d=json.loads(p.read_text());del d['REFINE'];p.write_text(json.dumps(d))
    with pytest.raises(ValueError,match='source locks'):load_registry(tmp_path)
