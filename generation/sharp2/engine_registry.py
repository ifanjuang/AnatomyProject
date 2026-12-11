"""Read-only provider/profile catalogue; no importing models or installing packages.
Source commits and package constraints remain in their existing lock files.
Catalogue entries describe intended capabilities, not runtime availability.
"""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate registry key: {key}')
        result[key] = value
    return result


def load_registry(root=ROOT):
    root = Path(root)
    data = json.loads((root / 'engine-registry.json').read_text(encoding='utf-8'), object_pairs_hook=_pairs)
    if data['schema_version'] != 1 or set(data['profiles']) != {'legacy','modern','next'}:
        raise ValueError('unsupported engine registry')
    dirs = set()
    for name, row in data['profiles'].items():
        directory = row['directory']
        if not re.fullmatch(r'\.sharp2-worker(?:-[a-z0-9]+)?', directory) or directory in dirs:
            raise ValueError('unsafe or duplicate worker directory')
        dirs.add(directory)
        if not re.fullmatch(r'worker-constraints(?:-[a-z0-9]+)?\.txt', row['constraints']):
            raise ValueError('unsafe constraints path')
        if row['sharp_source'] not in data['sources'] or type(row['isolated_extensions']) is not bool:
            raise ValueError('invalid profile source or isolation policy')
        if not re.fullmatch(r'[0-9]+\.[0-9]+', row['cuda']) or row['wheel_index'] != 'https://download.pytorch.org/whl/cu' + row['cuda'].replace('.',''):
            raise ValueError('CUDA wheel index mismatch')
        if not re.fullmatch(r'gsplat==[0-9]+\.[0-9]+\.[0-9]+', row['bootstrap_gsplat']) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', row['target_gsplat']):
            raise ValueError('invalid gsplat version')
        packages = torch_requirements(root, row)
        if any(not x.endswith('+cu' + row['cuda'].replace('.','')) for x in packages):
            raise ValueError('CUDA constraint mismatch')
    for source, repo in data['sources'].items():
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', source) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            raise ValueError('invalid source mapping')
    locks = json.loads((root / 'sources-lock.json').read_text(encoding='utf-8'), object_pairs_hook=_pairs)
    if set(locks) != set(data['sources']) or any(not re.fullmatch('[0-9a-f]{40}', rev) for rev in locks.values()):
        raise ValueError('invalid source locks')
    for name, provider in data['providers'].items():
        if not re.fullmatch(r'[a-z0-9-]+', name) or not provider['capabilities'] or len(set(provider['capabilities'])) != len(provider['capabilities']) or provider['runtime'] not in {'worker','semantic_shared','reference'} or provider['source'] not in {None,'profile:sharp_source','profile:gsplat',*data['sources']}:
            raise ValueError('invalid provider declaration')
    if not data['semantic_packages'] or any(not re.fullmatch(r'[a-z0-9-]+[<>=0-9.,]+', p) for p in data['semantic_packages']):
        raise ValueError('invalid semantic requirement')
    return data


def torch_requirements(root, profile):
    rows = (Path(root) / profile['constraints']).read_text(encoding='utf-8').splitlines()
    result = []
    for package in ('torch','torchvision'):
        matches = [r for r in rows if r.startswith(package+'==')]
        if len(matches) != 1 or not re.fullmatch(r'[a-z]+==[0-9.]+\+cu[0-9]+', matches[0]):
            raise ValueError(f'invalid {package} constraint')
        result.append(matches[0])
    return result


def describe(root=ROOT, *, profile=None, capability=None):
    data = load_registry(root)
    profiles = {k:dict(v,torch_requirements=torch_requirements(root,v)) for k,v in data['profiles'].items() if profile is None or k==profile}
    if not profiles:
        raise ValueError('unknown profile')
    providers = {k:v for k,v in data['providers'].items() if capability is None or capability in v['capabilities']}
    return {'schema_version':1,'profiles':profiles,'providers':providers,'semantic_packages':data['semantic_packages'],
            'sources':data['sources'],'availability_verified':False,'native_cuda_verified':False}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--profile', choices=('legacy','modern','next'))
    p.add_argument('--capability')
    a=p.parse_args()
    print(json.dumps(describe(profile=a.profile,capability=a.capability),indent=2))

if __name__=='__main__': main()
