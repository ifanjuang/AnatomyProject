import ast
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest

import region_crops as rc
import run_manifest as rm
import run_plan as rp

ROOT = Path(__file__).resolve().parent

STUB = '''
import json, sys
from pathlib import Path
import cv2
job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
out = Path(job["out_dir"]); out.mkdir(parents=True, exist_ok=True)
for it in job["items"]:
    img = cv2.imread(str(Path(job["in_dir"]) / (it["name"] + ".png")))
    k = it["factor"]
    cv2.imwrite(str(out / (it["name"] + ".png")), cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC))
'''


def photo(tmp_path, w=300, h=220):
    y, x = np.mgrid[0:h, 0:w].astype(np.float64)
    g = (110 + 60 * np.sin(x / 7.) + 50 * np.cos(y / 9.)).clip(0, 255)
    img = np.stack([g, g * .9, g * .8], -1).astype(np.uint8)
    path = tmp_path / 'in' / 'photo.png'
    path.parent.mkdir(parents=True, exist_ok=True)
    rc.write_png(path, img)
    return path


def manifest(method='lanczos', factor=2, detail=None, allow=True, regions=None):
    enl = {'method': method, 'factor': factor}
    if detail:
        enl['detail'] = detail
    return {'schema': rm.SCHEMA, 'run_id': 'essai', 'outputs': ['gs'], 'uv': 'mhr', 'allow_experimental': allow,
            'zoom': {'enabled': True, 'regions': regions or [{'name': 'visage', 'x0': 20, 'y0': 10, 'size': 128}]},
            'extra_photos': {'enabled': False}, 'enlargement': enl}


def stub_workers(tmp_path):
    script = tmp_path / 'stub_worker.py'
    script.write_text(STUB, encoding='utf-8')
    cfg = {'python': sys.executable, 'script': str(script)}
    return {'dat': dict(cfg, models_dir=str(tmp_path)), 'kandinsky': dict(cfg, model_dir=str(tmp_path))}


def test_dry_run_describes_and_writes_nothing(tmp_path):
    d = rp.describe(manifest('4xNomos8kHAT-L-otf', 4, {'method': 'kandinsky_imagesr_2_creativity0', 'strength': 0.25}))
    assert d['writes_nothing'] is True and len(d['steps']) == 3 and 'needs --allow-gpu' in d['steps'][1]
    assert list(tmp_path.iterdir()) == []


def test_cpu_baseline_run_writes_traced_derived_layers(tmp_path):
    src = photo(tmp_path); before = rc.sha256(src)
    r = rp.execute(manifest(), src, tmp_path / 'out')
    run_dir = next((tmp_path / 'out').iterdir())
    assert (run_dir / 'visage_native.png').is_file() and (run_dir / 'visage_enlarged_x2_lanczos.png').is_file()
    assert rc.read_rgb(run_dir / 'visage_enlarged_x2_lanczos.png').shape[:2] == (256, 256)
    e = r['regions']['visage']
    assert e['kind_native'] == 'observed_native' and e['layers']['enlarged_x2_lanczos']['kind'] == 'derived_interpolated'
    fwd, inv = rc.transform(20, 10, 2)
    assert np.allclose(e['transform'], fwd) and np.allclose(e['inverse'], inv)
    assert e['layers']['enlarged_x2_lanczos']['roundtrip']['psnr'] > 40
    assert r['executes_inference'] is False and all(r['plan'][f] is False for f in rm.FLAGS)
    assert rc.sha256(src) == before  # source untouched
    saved = json.loads((run_dir / 'run_report.json').read_text(encoding='utf-8'))
    assert saved['source_sha256'] == before


def test_report_contains_no_paths_or_photo_name(tmp_path):
    src = photo(tmp_path)
    rp.execute(manifest(), src, tmp_path / 'out')
    text = (next((tmp_path / 'out').iterdir()) / 'run_report.json').read_text(encoding='utf-8')
    assert str(tmp_path) not in text and 'photo.png' not in text and '\\\\' not in text


def test_worker_methods_need_the_explicit_gpu_switch_and_write_nothing(tmp_path):
    src = photo(tmp_path)
    for m in ('4xFFHQDAT', 'kandinsky_imagesr_2_creativity4'):
        with pytest.raises(PermissionError, match='allow-gpu'):
            rp.execute(manifest(m, 4), src, tmp_path / 'out', stub_workers(tmp_path))
    assert not (tmp_path / 'out').exists()


def test_worker_base_and_generative_detail_blend_with_stub_workers(tmp_path):
    src = photo(tmp_path)
    detail = {'method': 'kandinsky_imagesr_2_creativity0', 'strength': 0.25}
    r = rp.execute(manifest('4xFFHQDAT', 4, detail), src, tmp_path / 'out', stub_workers(tmp_path), allow_gpu=True)
    run_dir = next((tmp_path / 'out').iterdir())
    layers = r['regions']['visage']['layers']
    assert layers['enlarged_x4_4xFFHQDAT']['kind'] == 'derived_sr' and layers['blend_x4']['kind'] == 'derived_sr'
    assert (run_dir / 'visage_blend_x4.png').is_file() and r['executes_inference'] is True
    assert sorted(r['methods_run']) == ['4xFFHQDAT', 'kandinsky_imagesr_2_creativity0']
    assert (run_dir / '_work' / 'job_dat_4xFFHQDAT.json').is_file()


def test_default_kandinsky_level_4_runs_through_the_worker(tmp_path):
    m = manifest(); m['enlargement'] = {'factor': 2}
    r = rp.execute(m, photo(tmp_path), tmp_path / 'out', stub_workers(tmp_path), allow_gpu=True)
    assert r['methods_run'] == ['kandinsky_imagesr_2_creativity4']
    job = json.loads((next((tmp_path / 'out').iterdir()) / '_work' / 'job_kandinsky_kandinsky_imagesr_2_creativity4.json').read_text(encoding='utf-8'))
    assert job['level'] == 4 and job['items'] == [{'name': 'visage', 'factor': 2}]


def test_set_aside_and_unopted_methods_are_not_run(tmp_path):
    src = photo(tmp_path)
    r = rp.execute(manifest('4xFaceUpSharpDAT', 4), src, tmp_path / 'out', stub_workers(tmp_path), allow_gpu=True)
    assert r['methods_run'] == [] and r['executes_inference'] is False and any('not run' in n for n in r['notes'])
    assert not list(next((tmp_path / 'out').iterdir()).glob('*_enlarged_*'))
    r2 = rp.execute(manifest('4xFFHQDAT', 4, allow=False), src, tmp_path / 'out2', stub_workers(tmp_path), allow_gpu=True)
    assert r2['methods_run'] == [] and any('skipped_needs_opt_in' in n for n in r2['notes'])


def test_unsafe_outputs_and_regions_are_refused_before_writing(tmp_path):
    src = photo(tmp_path)
    repo = Path(rp.__file__).resolve().parents[2]
    with pytest.raises(ValueError):
        rp.execute(manifest(), src, repo / 'out_test_x')
    with pytest.raises(ValueError):
        rp.execute(manifest(), src, src.parent)
    assert not (repo / 'out_test_x').exists()
    big = manifest(regions=[{'name': 'visage', 'x0': 250, 'y0': 10, 'size': 128}])
    with pytest.raises(ValueError, match='outside'):
        rp.execute(big, src, tmp_path / 'out')
    assert not (tmp_path / 'out').exists()
    off = manifest(); off['zoom'] = {'enabled': False}; off.pop('enlargement')
    with pytest.raises(ValueError, match='zoom is disabled'):
        rp.execute(off, src, tmp_path / 'out')


def test_each_run_gets_its_own_new_folder(tmp_path):
    src = photo(tmp_path)
    rp.execute(manifest(), src, tmp_path / 'out')
    assert len(list((tmp_path / 'out').iterdir())) == 1


def test_workers_config_validation(tmp_path):
    p = tmp_path / 'w.json'
    p.write_text(json.dumps({'dat': {'python': 'x', 'models_dir': 'y'}}), encoding='utf-8')
    assert 'dat' in rp.load_workers(p)
    for bad in ({'dat': {'python': 'x'}}, {'gpu': {}}, {'kandinsky': {'python': '', 'model_dir': 'm'}}):
        p.write_text(json.dumps(bad), encoding='utf-8')
        with pytest.raises(ValueError):
            rp.load_workers(p)
    p.write_text('{"dat": {}, "dat": {}}', encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate'):
        rp.load_workers(p)


def test_worker_scripts_and_example_config_are_clean():
    for name in ('dat_worker.py', 'kandinsky_worker.py'):
        text = (ROOT / 'workers' / name).read_text(encoding='utf-8')
        ast.parse(text)
        assert 'requests' not in text and 'urllib' not in text and 'http' not in text.replace('HF_HUB_OFFLINE', '')
    assert "HF_HUB_OFFLINE'] = '1'" in (ROOT / 'workers' / 'kandinsky_worker.py').read_text(encoding='utf-8')
    cfg = json.loads((ROOT / 'workers.example.json').read_text(encoding='utf-8'))
    for section in cfg.values():
        assert all(v.startswith('<') for v in section.values())
