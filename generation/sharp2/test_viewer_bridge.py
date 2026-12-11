import json
from pathlib import Path
import hashlib
from unittest.mock import patch
import pytest
from viewer_bridge import prepare_command, resolve_result, viewer_command, launch_viewer


def make_job(tmp_path):
    p=tmp_path/'job';(p/'PLY').mkdir(parents=True);(p/'refinement'/'topology-a').mkdir(parents=True)
    base=p/'PLY'/'000000.ply';base.write_bytes(b'base')
    candidate=p/'refinement'/'topology-a'/'000000.ply';candidate.write_bytes(b'candidate')
    d=lambda f:hashlib.sha256(f.read_bytes()).hexdigest()
    r=dict(status='accepted',source=str(base),output=str(candidate),source_sha256=d(base),output_sha256=d(candidate))
    (p/'topology_refinement.json').write_text(json.dumps(r))
    return p,base,candidate,r


def test_accepted_selection_and_manual_original(tmp_path):
    job,base,candidate,_=make_job(tmp_path)
    assert resolve_result(job).path==candidate
    assert resolve_result(job,False).path==base

@pytest.mark.parametrize('bad',['changed_source','changed_candidate','rollback','outside','invalid_json','missing_hash'])
def test_invalid_candidate_retains_original(tmp_path,bad):
    job,base,candidate,r=make_job(tmp_path); report=job/'topology_refinement.json'
    if bad=='changed_source':base.write_bytes(b'other')
    elif bad=='changed_candidate':candidate.write_bytes(b'other')
    elif bad=='rollback':r['status']='rollback'
    elif bad=='outside':r['output']=str(tmp_path/'external.ply');Path(r['output']).write_bytes(b'candidate')
    elif bad=='missing_hash':del r['output_sha256']
    report.write_text('broken' if bad=='invalid_json' else json.dumps(r))
    s=resolve_result(job);assert s.path==base and s.warning


def test_sequence_and_existing(tmp_path):
    job,base,candidate,_=make_job(tmp_path);(base.parent/'000001.ply').write_bytes(b'next')
    s=resolve_result(job);assert s.path==base and s.sequence_count==2
    assert resolve_result(candidate).path==candidate
    invalid=tmp_path/'bad.txt';invalid.write_text('x')
    with pytest.raises(ValueError):resolve_result(invalid)


def test_fixture():
    p=Path(__file__).parent/'contracts'/'fixtures'/'asymmetric.asset.json'
    assert resolve_result(p).path==p.with_name('asymmetric.ply')


def test_modes_and_command(tmp_path):
    job,base,_,_=make_job(tmp_path);s=resolve_result(base)
    exe=tmp_path/'Viewer folder'/'SplatViewer_VR.exe';exe.parent.mkdir();exe.write_bytes(b'exe')
    assert viewer_command(s,exe,'vr')==[str(exe),str(base)]
    with pytest.raises(ValueError,match='Desktop build required'):viewer_command(s,exe,'desktop')
    marker=exe.parent/'stablesplat-viewer-mode.json'
    marker.write_text(json.dumps(dict(schema=1,mode='desktop',xr_init_on_start=False,executable=exe.name)))
    assert viewer_command(s,exe,'desktop')==[str(exe),str(base)]
    with pytest.raises(ValueError,match='Incompatible'):viewer_command(s,exe,'vr')
    with patch('viewer_bridge.subprocess.Popen') as popen:
        launch_viewer(s,exe,'desktop');popen.assert_called_once_with([str(exe),str(base)],cwd=str(exe.parent),shell=False)


def test_preparation_arguments_and_constraints(tmp_path):
    p=tmp_path/'test image.jpg';p.write_bytes(b'test');video=tmp_path/'test video.mp4';video.write_bytes(b'test')
    exe=tmp_path/'Python.exe';exe.write_bytes(b'worker')
    with patch('worker_runtime.worker_python',return_value=exe):
        a=prepare_command(tmp_path,p,topology='lm',focal=35,focal_unit='mm',sensor_width_mm=36)
        assert a[:4]==[str(exe),'-u',str(tmp_path/'engine.py'),str(p)]
        assert '--enhanced-topology' in a and a[a.index('--topology-geometry-solver')+1]=='lm' and a[a.index('--sensor-width-mm')+1]=='36'
        assert '--enhanced-topology' not in prepare_command(tmp_path,video)
        for kw in [dict(topology='lm',quality='direct'),dict(focal=35,focal_unit='mm'),dict(max_mp=-1),dict(focal=180,focal_unit='hfov')]:
            with pytest.raises(ValueError):prepare_command(tmp_path,p,**kw)
        with pytest.raises(ValueError):prepare_command(tmp_path,video,topology='gradient')


def test_image_sequence_output_root(tmp_path):
    sequence=tmp_path/'sequence';sequence.mkdir();(sequence/'01.jpg').write_bytes(b'photo')
    exe=tmp_path/'Python.exe';exe.write_bytes(b'worker');out=tmp_path/'Outputs with spaces'
    with patch('worker_runtime.worker_python',return_value=exe):
        a=prepare_command(tmp_path,sequence,output_root=out,step=3)
        assert a[a.index('--output')+1]==str(out) and a[a.index('--step')+1]=='3'
        with pytest.raises(ValueError):prepare_command(tmp_path,sequence,topology='gradient')
        with pytest.raises(ValueError):prepare_command(tmp_path,sequence,step=0)
        with pytest.raises(ValueError):prepare_command(tmp_path,sequence,output_root=exe)


@pytest.mark.parametrize('mode,flags',[('vr',['-vr']),('desktop',['-desktop','-nohmd'])])
def test_unreal_command(tmp_path,mode,flags):
    from viewer_bridge import unreal_windows_commandline
    ply=tmp_path/'Scène avec espaces.ply';ply.write_bytes(b'ply')
    exe=tmp_path/'UE Player'/'Splatviewer.exe';exe.parent.mkdir();exe.write_bytes(b'exe')
    selection=resolve_result(ply)
    expected=[str(exe),'-Splat='+str(ply),'-d3d12','-sm6',*flags]
    assert viewer_command(selection,exe,mode,'unreal')==expected
    line=unreal_windows_commandline(expected)
    assert line.startswith('"'+str(exe)+'" -Splat="'+str(ply)+'" ')
    assert line.endswith(' '.join(flags))
    with patch('viewer_bridge.subprocess.Popen') as popen:
        launch_viewer(selection,exe,mode,'unreal')
        import sys
        if sys.platform == 'win32':
            popen.assert_called_once_with(line,executable=str(exe),cwd=str(exe.parent),shell=False)
        else:
            popen.assert_called_once_with(expected,cwd=str(exe.parent),shell=False)


def test_unreal_rejects_non_ply(tmp_path):
    p=tmp_path/'a.spz';p.write_bytes(b'spz');exe=tmp_path/'Splatviewer.exe';exe.write_bytes(b'exe')
    with pytest.raises(ValueError,match='PLY only'):viewer_command(resolve_result(p),exe,'vr','unreal')
    with pytest.raises(ValueError,match='Unity or Unreal'):viewer_command(resolve_result(p),exe,'vr','unknown')
