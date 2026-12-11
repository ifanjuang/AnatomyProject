import hashlib
import json
from pathlib import Path
import subprocess
from unittest.mock import patch
import pytest
from viewer_manager import source_status, retrieve_side_by_side, discover_builds
from viewer_sources import REPOSITORY, REVISION
from viewer_bridge import resolve_result, launch_viewer
from viewer_exchange import shared_modules


def test_shared_snapshot_integrity():
    root=Path(__file__).parent/'viewer_exchange'
    manifest=json.loads((root/'upstream.json').read_text())
    for name, expected in manifest['files'].items():
        data=(root/name).read_bytes()
        assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()==expected


def test_sequence_natural_order_and_common_launcher(tmp_path):
    p=tmp_path/'Scene avec espaces';p.mkdir()
    for name in ['frame10.ply','frame2.ply','frame1.ply']:(p/name).write_bytes(b'splat')
    (p/'asset.json').write_text('{"schema_version":1,"fps":24}')
    exe=tmp_path/'Splatviewer.exe';exe.write_bytes(b'exe')
    s=resolve_result(p)
    assert s.asset_folder==p and s.path.name=='frame1.ply' and s.sequence_count==3
    assert [f.name for f in s.asset_frames]==['frame1.ply','frame2.ply','frame10.ply']
    a,l=shared_modules();assert a.inspect_asset(p).fps==24
    _,cmd=l.build_launch(exe,p,mode='desktop',async_ply=True)
    assert f'-Asset="{p.as_posix()}"' in cmd and '-LibraryUI' in cmd and '-desktop -nohmd -AsyncPly' in cmd
    with patch.object(l,'launch_viewer') as call:
        launch_viewer(s,exe,'desktop','unreal',async_ply=True)
        call.assert_called_once_with(exe,p,mode='desktop',async_ply=True)
    (p/'frame2.ply').rename(p/'frame3.ply')
    with pytest.raises(ValueError,match='Unexpected PLY members'):
        launch_viewer(s,exe,'desktop','unreal')


def test_folder_rejects_mixed_sequence_invalid_manifest_and_symlink(tmp_path):
    p=tmp_path/'asset';p.mkdir();(p/'a.ply').write_bytes(b'ply');(p/'b.spz').write_bytes(b'spz')
    e=tmp_path/'Splatviewer.exe';e.write_bytes(b'exe')
    with pytest.raises(ValueError,match='dedicated PLY folder'):
        launch_viewer(resolve_result(p),e,'desktop','unreal')
    with pytest.raises(ValueError,match='requires an Unreal PLY asset folder'):
        launch_viewer(resolve_result(p/'a.ply'),e,'desktop','unreal',async_ply=True)
    (p/'b.spz').unlink();(p/'asset.json').write_text('{"schema_version":2}')
    with pytest.raises(ValueError,match='schema_version'):resolve_result(p)
    (p/'asset.json').unlink();outside=tmp_path/'outside.ply';outside.write_bytes(b'ply')
    (p/'zz.ply').symlink_to(outside)
    with pytest.raises(ValueError,match='Unsafe or empty'):resolve_result(p)


def test_refined_candidate_does_not_open_other_variants(tmp_path):
    from test_viewer_bridge import make_job
    job,base,candidate,_=make_job(tmp_path)
    assert resolve_result(job).asset_folder==candidate.parent
    (candidate.parent/'other.ply').write_bytes(b'alt')
    s=resolve_result(job)
    assert s.path==candidate and s.asset_folder is None
    (candidate.parent/'other.ply').unlink()
    (candidate.parent/'asset.json').write_text('{"schema_version":1,"source_scale":2}')
    assert resolve_result(job).asset_folder is None


def test_discover_game_not_wrapper(tmp_path):
    (tmp_path/'Splatviewer.exe').write_bytes(b'wrapper')
    bin=tmp_path/'Windows'/'Splatviewer'/'Binaries'/'Win64';bin.mkdir(parents=True)
    exe=bin/'Splatviewer-Win64-Shipping.exe';exe.write_bytes(b'game')
    (bin/'Other.exe').write_bytes(b'other');(bin/'Splatviewer.exe').touch()
    assert discover_builds(tmp_path)==(exe,)
    assert discover_builds(bin)==(exe,)
    assert discover_builds(bin.parent)==()
    with pytest.raises(FileNotFoundError):discover_builds(tmp_path/'missing')


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()


def test_inspect_checkout_and_safe_retrieval(tmp_path):
    repo=tmp_path/'source';repo.mkdir();git(repo,'init','-q');git(repo,'config','user.name','Test');git(repo,'config','user.email','test@example.invalid')
    p=repo/'projects/Splatviewer_UE/Splatviewer.uproject';p.parent.mkdir(parents=True);p.write_text('{}')
    git(repo,'add','.');git(repo,'commit','-qm','fixture');git(repo,'remote','add','origin',REPOSITORY)
    assert source_status(repo).state=='different source revision'
    assert source_status(p.parent).state=='not a source checkout'
    assert source_status(tmp_path/'missing').state=='missing'
    p.write_text('{"modified":true}');assert source_status(repo).state=='local modifications — preserved'
    git(repo,'remote','set-url','origin','https://example.invalid/other.git');assert source_status(repo).state=='foreign origin'
    with patch('viewer_manager.retrieve') as call:
        retrieve_side_by_side(tmp_path)
        call.assert_called_once_with(tmp_path/('Splatviewer_UE-'+REVISION[:12]))
