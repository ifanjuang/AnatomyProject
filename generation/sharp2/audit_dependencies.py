"""Read-only inventory of Sharp2's worker packages and pinned source checkouts.

--remote explicitly asks git for upstream HEADs. No fetch, checkout, install,
model download, API-key access, or automatic upgrade is performed.
"""
from __future__ import annotations
import argparse
import importlib.metadata as md
import json
from pathlib import Path
import re
import subprocess
import sys
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen
from urllib.error import URLError
from worker_runtime import worker_profile

from engine_registry import load_registry, describe
REPOS = load_registry()['sources']
# Distributions rather than import names. Optional external workers may be in
# separate environments; missing here does NOT mean missing on the workstation.
PACKAGES = ('torch','torchvision','gsplat','sharp','depth-pro-2','sharp-ext','splatreg',
    'numpy','scipy','pillow','plyfile','OpenEXR','av','opencv-python-headless',
    'opencv-python','transformers','diffusers','accelerate','huggingface-hub',
    'safetensors','tokenizers','kernels','pycolmap','litecalib','vggt-omega',
    'romaomega','psutil','timm','pytest','packaging','setuptools','wheel','ninja','imageio','pillow-heif','rich','click')
# Explicit public packages only; do not query private source distribution names.
PUBLIC_PACKAGES=tuple(p for p in PACKAGES if p not in ('sharp','depth-pro-2','sharp-ext','splatreg','litecalib','vggt-omega','romaomega'))


def _git(args, timeout=15):
    env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GIT_OPTIONAL_LOCKS='0')
    try:
        p=subprocess.run(['git',*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,env=env)
    except (OSError,subprocess.TimeoutExpired):
        return None
    return p.stdout.strip() if p.returncode==0 else None


def _pypi(name):
    with urlopen(f'https://pypi.org/pypi/{name}/json',timeout=12) as response:
        return json.load(response)


def latest_stable(metadata,python_version):
    """Non-yanked final release and Python-advertised compatibility only.

    This is not a wheel-platform or dependency solver. An unspecified
    Requires-Python is unknown, not proof of compatibility.
    """
    from packaging.version import Version,InvalidVersion
    from packaging.specifiers import SpecifierSet,InvalidSpecifier
    all_versions=[]; compatible=[]
    for key,files in metadata['releases'].items():
        try:v=Version(key)
        except InvalidVersion:continue
        if v.is_prerelease or v.is_devrelease:continue
        live=[f for f in files if not f.get('yanked',False)]
        if not live:continue
        all_versions.append(v)
        for f in live:
            spec=f.get('requires_python')
            if not spec:continue
            try:ok=SpecifierSet(spec).contains(python_version,prereleases=True)
            except InvalidSpecifier:continue
            if ok:compatible.append(v);break
    return dict(latest_stable=str(max(all_versions)) if all_versions else None,
                latest_python_advertised=str(max(compatible)) if compatible else None)


def package_updates(packages):
    from packaging.version import Version,InvalidVersion
    python_version='.'.join(map(str,sys.version_info[:3]))
    def lookup(name):
        record=dict(installed=packages.get(name),index='PyPI',status='unknown')
        try:
            record.update(latest_stable(_pypi(name),python_version))
            v=record['installed'];latest=record['latest_stable']
            # Compare public versions only: +cu128 / +cu132 is a separate ABI choice.
            if v is not None and latest is not None:
                current=Version(Version(v).public);available=Version(latest)
                record['status']='newer_release_exists' if current<available else ('same_public_version' if current==available else 'installed_newer')
            elif v is None:record['status']='not_installed'
        except (URLError,OSError,ValueError,KeyError,TypeError,InvalidVersion) as exc:
            record['error']=type(exc).__name__
        return name,record
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(pool.map(lookup,PUBLIC_PACKAGES))


def inventory(root,*,remote=False,profile=None,latest=False):
    root=Path(root).resolve()
    profile=profile or worker_profile(root)
    if profile not in ('legacy','modern','next'): raise ValueError('Unknown profile')
    locks=json.loads((root/'sources-lock.json').read_text(encoding='utf-8'))
    if set(locks)!=set(REPOS) or any(not re.fullmatch('[0-9a-f]{40}',sha) for sha in locks.values()):
        raise ValueError('Invalid source manifest')
    source_records={}; heads={}
    for name,repo in REPOS.items():
        active=name not in ('ml-sharp','ml-sharp-modern','gsplat-modern') or name==('ml-sharp' if profile=='legacy' else 'ml-sharp-modern') or (name=='gsplat-modern' and profile in ('modern','next'))
        path=root/'sources'/('gsplat-next' if name=='gsplat-modern' and profile=='next' else name)
        record={'repo':repo,'approved_sha':locks[name],'active_for_profile':active,'checkout_present':path.is_dir()}
        if path.is_dir():
            args=['-C',str(path)]
            sha=_git([*args,'rev-parse','HEAD']); dirty=_git([*args,'status','--porcelain']); origin=_git([*args,'remote','get-url','origin'])
            record.update(local_sha=sha,local_matches_pin=sha==locks[name] if sha else None,
                          clean=(dirty=='') if dirty is not None else None,
                          origin_matches=(origin in (f'https://github.com/{repo}.git',f'https://github.com/{repo}')) if origin else None)
        if remote:
            if repo not in heads:
                value=_git(['ls-remote',f'https://github.com/{repo}.git','HEAD'])
                sha=value.split()[0] if value else None
                heads[repo]=sha if sha and re.fullmatch('[0-9a-f]{40}',sha) else None
            record.update(upstream_head=heads[repo],upstream_matches_pin=heads[repo]==locks[name] if heads[repo] else None)
        source_records[name]=record
    packages={}
    for name in PACKAGES:
        try: packages[name]=md.version(name)
        except md.PackageNotFoundError: packages[name]=None
    marker=root/('.gsplat-next-validation.json' if profile=='next' else '.gsplat-modern-validation.json')
    cert=None
    if marker.is_file():
        import hashlib
        try:
            raw=json.loads(marker.read_text(encoding='utf-8-sig'))
            cert={'reported_status':raw.get('status'),'revision':raw.get('revision'),
                  'manifest_matches':raw.get('source_manifest_sha256')==hashlib.sha256((root/'sources-lock.json').read_bytes()).hexdigest()}
        except (ValueError,OSError): cert={'reported_status':'unreadable'}
    return {'schema_version':1,'profile':profile,'python':sys.version,'executable':sys.executable,
            'sources':source_records,'packages':packages,'modern_validation_record':cert,
            'remote_requested':remote,'latest_requested':latest,'public_package_updates':package_updates(packages) if latest else {},'native_cuda_verified_by_this_report':False,
            'engine_profile':describe(profile=profile)['profiles'][profile],
            'notes':['Versions describe only this interpreter, not separate external services.',
                     'A matching checkout or installed version is not proof of API, CUDA or model compatibility.',
                     'Latest PyPI releases are not CUDA wheel recommendations; Python compatibility does not check platforms or dependency resolution.',
                     'No update has been applied by this command.']}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path(__file__).parent);p.add_argument('--remote',action='store_true');p.add_argument('--latest',action='store_true');p.add_argument('--profile',choices=['legacy','modern','next']);p.add_argument('--output',type=Path);a=p.parse_args()
    text=json.dumps(inventory(a.root,remote=a.remote,profile=a.profile,latest=a.latest),indent=2,allow_nan=False)
    if a.output:
        # Never overwrite existing reports or other files.
        with a.output.open('x',encoding='utf-8') as f:f.write(text+'\n')
    print(text)

if __name__=='__main__':main()
