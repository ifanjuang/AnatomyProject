import unittest
from pathlib import Path
from worker_runtime import worker_python,worker_env

class WorkerTests(unittest.TestCase):
    def test_dedicated_path(self):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(worker_python(root,{}),Path(root).resolve()/'.sharp2-worker'/'Scripts'/'python.exe')
    def test_env_no_inherited_python(self):
        original={'PYTHONHOME':'host','PythonPath':'host','VIRTUAL_ENV':'host','PATH':'keep','PYTHONUSERBASE':'host'}
        env=worker_env('.',original)
        self.assertNotIn('PYTHONHOME',env);self.assertNotIn('PythonPath',env);self.assertNotIn('VIRTUAL_ENV',env);self.assertNotIn('PYTHONUSERBASE',env)
        self.assertEqual(env['PATH'],'keep');self.assertEqual(env['PYTHONNOUSERSITE'],'1');self.assertNotIn('PYTHONPATH',env);self.assertEqual(original['PYTHONHOME'],'host')


def test_profile_selection(tmp_path):
    from worker_runtime import worker_profile
    marker=tmp_path/'.sharp2-raster-profile'
    assert worker_profile(tmp_path,{})=='legacy'
    marker.write_text('modern\n')
    assert worker_python(tmp_path,{})==tmp_path/'.sharp2-worker-gsplat16'/'Scripts'/'python.exe'
    assert worker_profile(tmp_path,{'sharp2_worker_profile':'legacy'})=='legacy'
    marker.write_text('unknown')
    import pytest
    with pytest.raises(ValueError):worker_profile(tmp_path,{})


def test_modern_extension_cache_isolation(tmp_path):
    env=worker_env(tmp_path,{'SHARP2_WORKER_PROFILE':'modern','Torch_Extensions_Dir':'legacy-cache'})
    assert 'Torch_Extensions_Dir' not in env
    assert env['TORCH_EXTENSIONS_DIR']==str(tmp_path/'.sharp2-worker-gsplat16'/'torch_extensions')
    assert worker_env(tmp_path,{'SHARP2_WORKER_PROFILE':'legacy','TORCH_EXTENSIONS_DIR':'legacy-cache'})['TORCH_EXTENSIONS_DIR']=='legacy-cache'


def test_next_worker_and_cache_are_isolated(tmp_path):
    marker=tmp_path/'.sharp2-raster-profile';marker.write_text('next')
    assert worker_python(tmp_path,{})==tmp_path/'.sharp2-worker-cu132'/'Scripts'/'python.exe'
    env=worker_env(tmp_path,{'TORCH_EXTENSIONS_DIR':'old-cache'})
    assert env['TORCH_EXTENSIONS_DIR']==str(tmp_path/'.sharp2-worker-cu132'/'torch_extensions')
    assert worker_python(tmp_path,{'SHARP2_WORKER_PROFILE':'modern'})==tmp_path/'.sharp2-worker-gsplat16'/'Scripts'/'python.exe'
