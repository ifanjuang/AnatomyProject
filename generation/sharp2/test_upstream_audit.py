import json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pytest
from PIL import Image
from metric_integrity import digest
from pipeline import Cache
from runtime_cache import semantic_key
import runtime_cache
from sapiens_hf_export import REVIEWED_TRANSFORMERS,export_outputs
from source_adapters import sapiens_input_contract

ROOT=Path(__file__).parent


def test_source_manifest_and_safe_isolation():
    lock=json.loads((ROOT/'sources-lock.json').read_text())
    assert lock['ml-sharp-modern']=='aed6527499ef91cba3b54c18d49a870f25947190'
    assert lock['ml-sharp']=='cdb4ddc6796402bee5487c7312260f2edd8bd5f0'
    script=(ROOT/'migrate-gsplat.ps1').read_text()
    assert 'source_manifest_sha256' in script and '--require-updated-sharp' in script
    assert "ConvertFrom-Json).'gsplat-modern'" in script
    assert '--reinstall-package' in (ROOT/'setup.ps1').read_text()


def test_semantic_cache_invalidated_by_runtime(tmp_path,monkeypatch):
    job=tmp_path/'job'; d=job/'cache'; d.mkdir(parents=True)
    (d/'depth_manifest.json').write_text(json.dumps({'frames':[{'name':'000000'}]}))
    (d/'000000.png').write_bytes(b'rgb')
    cache=Cache(tmp_path/'runtime')
    monkeypatch.setattr(runtime_cache,'semantic_runtime_versions',lambda:{'transformers':'5.24.1'})
    a=semantic_key(cache,job,'sam','model',768,'a'*40)
    monkeypatch.setattr(runtime_cache,'semantic_runtime_versions',lambda:{'transformers':'5.26.0'})
    b=semantic_key(cache,job,'sam','model',768,'a'*40)
    assert a!=b


def test_sapiens_records_processor_version(tmp_path):
    assert '5.24.1' in REVIEWED_TRANSFORMERS and '5.26.0' in REVIEWED_TRANSFORMERS
    assert '5.27.0' in REVIEWED_TRANSFORMERS and '5.28.0' not in REVIEWED_TRANSFORMERS
    image=tmp_path/'rgb.png';Image.new('RGB',(3,2)).save(image)
    mask=tmp_path/'mask.npz';np.savez(mask,alpha=np.ones((2,3),np.float32),image_sha256=digest(image))
    native=SimpleNamespace(pointmaps=np.ones((1,3,2,3),np.float32),scales=np.array([[.5]]))
    class Processor:
        def post_process_pointmap_estimation(self,outputs,**kwargs):
            return [{'pointmap':outputs.pointmaps[0]/outputs.scales.item()}]
    output=tmp_path/'out.npz'
    export_outputs(Processor(),native,image,mask,output,np.eye(3),'model','revision',processor_version='5.24.1')
    with np.load(output,allow_pickle=False) as data:
        scale,report=sapiens_input_contract(data)
        assert scale==1 and report['processor_version']=='5.24.1'
        np.testing.assert_array_equal(data['points'],2.)


def test_native_sapiens_contract_if_installed():
    from importlib.metadata import version,PackageNotFoundError
    try: actual=version('transformers')
    except PackageNotFoundError: pytest.skip('Transformers not installed')
    if actual not in REVIEWED_TRANSFORMERS: pytest.skip('Unreviewed Transformers')
    from native_contract_probe import probe_sapiens_processor
    assert probe_sapiens_processor()['status']=='passed'


def test_read_only_inventory(tmp_path,monkeypatch):
    import audit_dependencies as ad
    (tmp_path/'sources-lock.json').write_bytes((ROOT/'sources-lock.json').read_bytes())
    def forbidden(*args,**kw): raise AssertionError('Offline inventory must not call git for absent sources')
    monkeypatch.setattr(ad,'_git',forbidden)
    report=ad.inventory(tmp_path,profile='modern')
    assert report['sources']['ml-sharp-modern']['active_for_profile']
    assert not report['sources']['ml-sharp']['active_for_profile']
    assert not report['native_cuda_verified_by_this_report']
    assert 'transformers' in report['packages'] and not report['remote_requested']


def test_remote_audit_deduplicates_and_reports_unknown(tmp_path,monkeypatch):
    import audit_dependencies as ad
    (tmp_path/'sources-lock.json').write_bytes((ROOT/'sources-lock.json').read_bytes())
    calls=[]
    def remote(args):
        calls.append(args)
        if 'ml-sharp.git' in args[1]:return 'a'*40+'\tHEAD'
        return None
    monkeypatch.setattr(ad,'_git',remote)
    report=ad.inventory(tmp_path,remote=True,profile='legacy')
    assert len(calls)==6 and all(args[0]=='ls-remote' for args in calls)
    assert report['sources']['ml-sharp']['upstream_head']=='a'*40
    assert report['sources']['ml-sharp-modern']['upstream_matches_pin'] is False
    assert report['sources']['REFINE']['upstream_matches_pin'] is None


@pytest.mark.parametrize('which',['same','ancestor','descendant','existing'])
def test_pycolmap_refuses_destructive_paths(tmp_path,which):
    from pycolmap_refine import refine
    src=tmp_path/'root'/'source';src.mkdir(parents=True)
    marker=src/'cameras.bin';marker.write_bytes(b'original')
    paths={'same':src,'ancestor':src.parent,'descendant':src/'nested','existing':tmp_path/'existing'}
    dst=paths[which]
    if which=='existing':dst.mkdir();(dst/'keep').write_bytes(b'existing')
    with pytest.raises((ValueError,FileExistsError)):refine(src,dst)
    assert marker.read_bytes()==b'original'
    if which=='existing':assert (dst/'keep').read_bytes()==b'existing'


def test_latest_version_inventory_excludes_prerelease_yanked_and_python_mismatch(monkeypatch):
    import audit_dependencies as ad
    data={'releases':{'1.0':[{'requires_python':'>=3.10'}],
        '2.0':[{'requires_python':'>=3.10','yanked':True}],
        '1.9':[{'requires_python':'>=4'}], '3.0rc1':[{'requires_python':'>=3.10'}]}}
    assert ad.latest_stable(data,'3.13.15')==dict(latest_stable='1.9',latest_python_advertised='1.0')
    monkeypatch.setattr(ad,'PUBLIC_PACKAGES',('torch',))
    monkeypatch.setattr(ad,'_pypi',lambda name:data)
    record=ad.package_updates({'torch':'1.0+cu128'})['torch']
    assert record['status']=='newer_release_exists' and record['installed']=='1.0+cu128'


def test_latest_inventory_reports_network_errors(monkeypatch):
    import audit_dependencies as ad
    from urllib.error import URLError
    def fail(name):raise URLError('offline')
    monkeypatch.setattr(ad,'_pypi',fail);monkeypatch.setattr(ad,'PUBLIC_PACKAGES',('numpy',))
    assert ad.package_updates({'numpy':'2.0'})['numpy']['status']=='unknown'
