"""External inference environment. Never use LichtFeld's plugin .venv."""
import os
from pathlib import Path

if __package__:
    from .engine_registry import load_registry
else:
    from engine_registry import load_registry

_PROFILE_ROWS = load_registry()['profiles']
WORKER_PROFILES = {name: row['directory'] for name, row in _PROFILE_ROWS.items()}
WORKER_DIR = WORKER_PROFILES['legacy']
PROFILE_FILE = '.sharp2-raster-profile'


def worker_profile(root, inherited=None):
    env = os.environ if inherited is None else inherited
    override = next((v for k,v in env.items() if k.upper() == 'SHARP2_WORKER_PROFILE'), None)
    marker = Path(root)/PROFILE_FILE
    profile = override if override is not None else (marker.read_text(encoding='utf-8-sig').strip() if marker.exists() else 'legacy')
    if profile not in WORKER_PROFILES:
        raise ValueError(f'Invalid Sharp2 worker profile: {profile!r}')
    return profile


def worker_directory(root, inherited=None):
    """Resolve a local directory override without changing the registered profile."""
    import json
    import re
    profile = worker_profile(root, inherited)
    marker = Path(root)/'.sharp2-worker-local.json'
    if not marker.exists():
        return WORKER_PROFILES[profile]
    local = json.loads(marker.read_text(encoding='utf-8-sig'))
    if (not isinstance(local, dict) or local.get('schema_version') != 1
            or not isinstance(local.get('directories'), dict)):
        raise ValueError('Invalid local worker configuration')
    directories = local['directories']
    for name, value in directories.items():
        if (name not in WORKER_PROFILES or not isinstance(value, str)
                or re.fullmatch(r'\.sharp2-worker(?:-[a-z0-9]+)?', value) is None):
            raise ValueError('Invalid local worker directory')
    return directories.get(profile, WORKER_PROFILES[profile])


def worker_python(root, inherited=None):
    return Path(root).resolve()/worker_directory(root, inherited)/'Scripts'/'python.exe'

def worker_env(root, inherited=None):
    env = dict(os.environ if inherited is None else inherited)
    # Windows environment keys are case-insensitive; os.environ normally uppercases them.
    for key in tuple(env):
        if key.upper() in {'PYTHONHOME','PYTHONPATH','VIRTUAL_ENV','PYTHONEXECUTABLE','__PYVENV_LAUNCHER__','PYTHONUSERBASE'}:
            env.pop(key)
    env.update(PYTHONNOUSERSITE='1', PYTHONIOENCODING='utf-8')
    # Never let the newer JIT kernels contaminate the legacy extension cache.
    profile=worker_profile(root, env)
    directory = worker_directory(root, env)
    if _PROFILE_ROWS[profile]['isolated_extensions'] or directory != WORKER_PROFILES[profile]:
        for key in tuple(env):
            if key.upper() == 'TORCH_EXTENSIONS_DIR':
                env.pop(key)
        env['TORCH_EXTENSIONS_DIR'] = str(Path(root).resolve()/directory/'torch_extensions')
    return env
