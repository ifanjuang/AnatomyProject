"""Retrieve the audited UE lab without vendoring the Unity repo or renderer binaries."""
import argparse
from pathlib import Path

import subprocess
import tempfile

REPOSITORY = 'https://github.com/ifanjuang/Splatviewer_VR.git'
REVISION = '687f7e2034a529d0660d00a5635a10ff643621e6'
SPARSE_PATHS = ('projects/Splatviewer_UE', 'tools/unreal')


def _git(*args):
    return subprocess.check_output(['git', *map(str, args)], text=True, timeout=300).strip()


def retrieve(destination, repository=REPOSITORY, revision=REVISION):
    """New detached checkout only. Never modify an existing user's lab."""
    requested=Path(destination).expanduser()
    if requested.is_symlink():raise FileExistsError(str(requested))
    dest=requested.resolve()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f'Choose a new directory: {dest}')
    if len(revision)!=40 or any(c not in '0123456789abcdef' for c in revision):
        raise ValueError('A full pinned commit SHA is required')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.splatviewer-',dir=dest.parent) as tmp:
        stage=Path(tmp)/'checkout'
        _git('clone','--filter=blob:none','--no-checkout','--no-tags','--',repository,stage)
        _git('-C',stage,'sparse-checkout','set','--cone',*SPARSE_PATHS)
        _git('-C',stage,'checkout','--detach',revision)
        if _git('-C',stage,'rev-parse','HEAD')!=revision:
            raise RuntimeError('Viewer revision mismatch')
        for p in ('projects/Splatviewer_UE/Splatviewer.uproject','tools/unreal/PrepareRenderer.ps1','tools/unreal/Package.ps1'):
            if not (stage/p).is_file():raise RuntimeError('Missing expected UE lab file: '+p)
        if dest.exists() or dest.is_symlink():raise FileExistsError(str(dest))
        stage.rename(dest)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('destination',type=Path);args=p.parse_args()
    print(retrieve(args.destination))

if __name__=='__main__':main()
