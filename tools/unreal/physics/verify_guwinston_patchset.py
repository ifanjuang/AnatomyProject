"""Exercise all pinned source transforms on a disposable upstream checkout.

Run in CI without compiling UE. Does not execute generated C++.
"""
from pathlib import Path
import argparse
import shutil
import tempfile

import patch_guwinston_async as async_patch
import patch_guwinston_gpu_cache as gpu_patch
from patch_guwinston_mapping import blob


def verify(plugin):
    root=Path(plugin)
    # Copy only affected files; no mutations of upstream checkout.
    files={**async_patch.PIN,**gpu_patch.PIN}
    for path,sha in files.items():
        if blob((root/path).read_bytes())!=sha:
            raise ValueError(f"Unexpected upstream blob: {path}")
    with tempfile.TemporaryDirectory() as work:
        dest=Path(work)
        for path in files:
            (dest/path).parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/path,dest/path)
        async_patch.apply(dest,with_mapping=True)
        result=gpu_patch.apply(dest)
        if set(result)!=set(map(str,(gpu_patch.H,gpu_patch.C,gpu_patch.API))):
            raise ValueError("Unexpected patch output")
        cpp=(dest/gpu_patch.C).read_bytes()
        if cpp.count(b"static void LabUploadStaticBufferToPooled(")!=1:
            raise ValueError("Shared uploader missing")
        if cpp.count(b"LabUploadStaticBufferToPooled(RHICmdList,")!=18:
            raise ValueError("Unexpected upload call count")
        print("Pinned async + mapping + GPU cache transforms verified (not compiled)")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plugin")
    verify(p.parse_args().plugin)
