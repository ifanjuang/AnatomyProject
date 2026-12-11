from pathlib import Path

ROOT=Path(__file__).parent

def test_setup_installs_semantic_dependencies_by_default():
    setup=(ROOT/'setup.ps1').read_text(encoding='utf-8')
    assert 'semantic-deps.ps1' in setup
    assert '-Install' in setup
    assert 'SkipSemantic' in setup

def test_semantic_worker_reports_actionable_missing_dependency():
    worker=(ROOT/'semantic_worker.py').read_text(encoding='utf-8')
    assert 'Semantic SAM dependency missing: transformers' in worker
    assert 'semantic-deps.ps1 -Install' in worker


def test_core_sources_are_pinned():
    setup=(ROOT/'setup.ps1').read_text(encoding='utf-8')
    import json,re
    lock=json.loads((ROOT/'sources-lock.json').read_text(encoding='utf-8'))
    assert set(lock)=={'ml-depth-pro-2','Sharp_Depth_Injection','ml-sharp','ml-sharp-modern','splatreg','REFINE','gsplat-modern'}
    assert all(re.fullmatch('[0-9a-f]{40}',sha) for sha in lock.values())
    assert "Get-Content -Raw -LiteralPath 'sources-lock.json'" in setup
    assert lock['ml-sharp'] != lock['ml-sharp-modern']
    assert '$Sharp2ProfileSpec.sharp_source' in setup
    assert all(sha not in setup for sha in lock.values())



def test_worker_contract_is_python313_and_installed_sharp_ext():
    setup=(ROOT/'setup.ps1').read_text(encoding='utf-8')
    env=(ROOT/'worker_runtime.py').read_text(encoding='utf-8')+(ROOT/'worker-env.ps1').read_text(encoding='utf-8')
    assert "uv @('python','install','3.13')" in setup
    assert "--python','3.13'" in setup
    assert './sources/Sharp_Depth_Injection' in setup
    assert "env['PYTHONPATH']" not in env and 'env["PYTHONPATH"]' not in env
    assert '$env:PYTHONPATH =' not in env
    assert "'PYTHONPATH'" in env  # inherited path is explicitly removed

def test_semantic_stack_is_hub_v1_compatible_and_uv_managed():
    sem=(ROOT/'semantic-deps.ps1').read_text(encoding='utf-8')
    from engine_registry import load_registry
    packages=load_registry()['semantic_packages']
    assert '$Sharp2Registry.semantic_packages' in sem
    assert {'huggingface-hub>=1.32,<2','transformers==5.24.1','diffusers==0.43.0'} <= set(packages)
    assert 'uv pip install --python' in sem
