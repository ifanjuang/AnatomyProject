"""Local worker paths must not alter versioned profiles or share native caches."""
import json
from pathlib import Path

import pytest
from worker_runtime import WORKER_PROFILES, worker_directory, worker_env, worker_python


MARKER = '.sharp2-worker-local.json'
LOCAL = '.sharp2-worker-py313'
LEGACY = {'SHARP2_WORKER_PROFILE': 'legacy'}


def write_local(root, directories):
    (root / MARKER).write_text(json.dumps({'schema_version': 1, 'directories': directories}), encoding='utf-8')


def test_local_legacy_override(tmp_path):
    write_local(tmp_path, {'legacy': LOCAL})
    assert worker_directory(tmp_path, LEGACY) == LOCAL
    assert worker_python(tmp_path, LEGACY) == tmp_path.resolve()/LOCAL/'Scripts'/'python.exe'
    env = worker_env(tmp_path, {**LEGACY, 'torch_extensions_dir': 'wrong-cache'})
    assert env['TORCH_EXTENSIONS_DIR'] == str(tmp_path.resolve()/LOCAL/'torch_extensions')
    assert 'torch_extensions_dir' not in env
    assert worker_directory(tmp_path, {'SHARP2_WORKER_PROFILE': 'modern'}) == WORKER_PROFILES['modern']
    assert worker_directory(tmp_path, {'SHARP2_WORKER_PROFILE': 'next'}) == WORKER_PROFILES['next']


def test_no_local_config_preserves_default(tmp_path):
    assert worker_directory(tmp_path, LEGACY) == WORKER_PROFILES['legacy']
    env = worker_env(tmp_path, {**LEGACY, 'TORCH_EXTENSIONS_DIR': 'legacy-cache'})
    assert env['TORCH_EXTENSIONS_DIR'] == 'legacy-cache'


def test_profile_marker(tmp_path):
    write_local(tmp_path, {'legacy': LOCAL})
    (tmp_path/'.sharp2-raster-profile').write_text('legacy', encoding='utf-8')
    assert worker_directory(tmp_path, {}) == LOCAL


@pytest.mark.parametrize('directories', [
    {'legacy': '../outside'}, {'legacy': r'C:\worker'},
    {'legacy': '.sharp2-worker-py313\n'}, {'legacy': 7},
    {'LEGACY': LOCAL}, {'unknown': LOCAL}, [],
])
def test_invalid_local_directory(tmp_path, directories):
    write_local(tmp_path, directories)
    with pytest.raises(ValueError):
        worker_python(tmp_path, LEGACY)
    with pytest.raises(ValueError):
        worker_env(tmp_path, LEGACY)


def test_invalid_schema(tmp_path):
    (tmp_path/MARKER).write_text('{"schema_version": 2, "directories": {}}', encoding='utf-8')
    with pytest.raises(ValueError):
        worker_python(tmp_path, LEGACY)
