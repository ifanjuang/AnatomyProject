from pathlib import Path
import subprocess
import pytest
from viewer_sources import retrieve


def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],text=True).strip()


def test_sparse_retrieve(tmp_path):
    src=tmp_path/'upstream';src.mkdir();git(src,'init','-q');git(src,'config','user.name','Test');git(src,'config','user.email','test@example.invalid')
    for rel in ['projects/Splatviewer_UE/Splatviewer.uproject','tools/unreal/PrepareRenderer.ps1','tools/unreal/Package.ps1','projects/Splatviewer_VR/Assets/unity.cs']:
        p=src/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(rel)
    git(src,'add','.');git(src,'commit','-qm','fixture');sha=git(src,'rev-parse','HEAD')
    git(src,'config','uploadpack.allowFilter','true')
    dest=tmp_path/'new lab'
    assert retrieve(dest,src.as_uri(),sha)==dest
    assert git(dest,'rev-parse','HEAD')==sha
    assert (dest/'projects/Splatviewer_UE/Splatviewer.uproject').is_file()
    assert not (dest/'projects/Splatviewer_VR').exists()
    assert (dest/'tools/unreal/Package.ps1').is_file()
    with pytest.raises(FileExistsError):retrieve(dest,src.as_uri(),sha)
    broken=tmp_path/'broken';broken.symlink_to(tmp_path/'absent',target_is_directory=True)
    with pytest.raises(FileExistsError):retrieve(broken,src.as_uri(),sha)
    with pytest.raises(ValueError):retrieve(tmp_path/'other',src.as_uri(),'main')
    with pytest.raises(subprocess.CalledProcessError):retrieve(tmp_path/'failed',src.as_uri(),'0'*40)
    assert not (tmp_path/'failed').exists()
