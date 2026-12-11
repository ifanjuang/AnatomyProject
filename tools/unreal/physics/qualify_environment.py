"""No installation or changes to the active environment. Run in an isolated venv."""
import argparse
import importlib.metadata as md
import json
import platform
import sys
import traceback
import subprocess
import unittest
from pathlib import Path

def driver_info():
    try:
        return subprocess.run(['nvidia-smi','--query-gpu=name,driver_version,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=15,check=True).stdout.strip()
    except (OSError,subprocess.SubprocessError) as e:
        return str(e)

def probe(backend, expected=None):
    result={"backend":backend,"python":sys.version,"platform":platform.platform(),
            "status":"failed","packages":{}, "executable":sys.executable,"driver":driver_info()}
    try:
        for name in ("newton","warp-lang","torch","kaolin","numpy"):
            try: result["packages"][name]=md.version(name)
            except md.PackageNotFoundError: pass
        # Explicit version checks distinguish a candidate from a qualified lock.
        for name, version in (expected or {}).items():
            try: installed=md.version(name)
            except md.PackageNotFoundError: installed=None
            result["packages"][name]=installed
            if installed!=version:
                raise RuntimeError(f"Package {name}: expected {version}, found {installed}")
        if backend=="reference":
            suite=unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent),pattern="test_*.py")
            run=unittest.TextTestRunner(stream=sys.stderr,verbosity=2).run(suite)
            result.update(tests=run.testsRun,failures=len(run.failures),errors=len(run.errors),skipped=len(run.skipped))
            if not run.wasSuccessful() or not run.testsRun:
                raise RuntimeError("Reference tests failed or no tests discovered")
        elif backend=="newton":
            import warp as wp
            import newton
            wp.init()
            device=wp.get_device("cuda:0")
            a=wp.array([1.,2.,3.],dtype=wp.float32,device=device)
            a.fill_(3.)
            wp.synchronize_device(device)
            if a.numpy().tolist()!=[3.,3.,3.]:
                raise RuntimeError("Warp device round-trip failed")
            result["gpu"]=str(device)
            result["vbd_available"]=callable(newton.solvers.SolverVBD)
            if not result["vbd_available"]:
                raise RuntimeError("VBD missing")
        elif backend=="freeform":
            import torch
            import kaolin
            from kaolin.physics.simplicits import rkpm
            if not torch.cuda.is_available():
                raise RuntimeError("CUDA unavailable")
            a=torch.arange(3,device="cuda")
            if a.square().cpu().tolist()!=[0,1,4]:
                raise RuntimeError("Torch device calculation failed")
            torch.cuda.synchronize()
            result["gpu"]=torch.cuda.get_device_name(0)
            result["torch_cuda"]=torch.version.cuda
            result["rkpm_module"]=rkpm.__name__
        else:
            raise ValueError("Unknown backend")
        result["status"]="capability_pass"
    except Exception:
        result["error"]=traceback.format_exc()
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("backend",choices=("reference","newton","freeform"))
    p.add_argument("--output",type=Path)
    p.add_argument("--expect-package",action="append",default=[],metavar="NAME=VERSION",
                   help="Require an exact installed package version; repeat for each package")
    a=p.parse_args()
    expected={}
    for spec in a.expect_package:
        name, sep, version = spec.partition("=")
        if not sep or not name or not version or name in expected or "=" in version:
            p.error("Expected unique NAME=VERSION entries")
        expected[name]=version
    r=probe(a.backend,expected)
    data=json.dumps(r,indent=2)
    if a.output:
        a.output.write_text(data+"\n",encoding="utf-8")
    print(data)
    sys.exit(0 if r["status"]=="capability_pass" else 1)
