import copy
import json
from pathlib import Path

import pytest

import run_manifest as rm

ROOT = Path(__file__).resolve().parent


def base():
    return json.loads((ROOT / 'run-manifest.example.json').read_text(encoding='utf-8'))


def test_status_registry_is_valid_and_consistent():
    s = rm.load_status()
    assert set(s['outputs']) == set(rm.OUTPUTS) and set(s['uv']) == set(rm.UVS)
    assert s['enlargement']['lanczos']['status'] == 'qualified'
    assert s['enlargement']['kandinsky_imagesr_2_creativity0']['status'] != 'qualified'
    assert s['enlargement']['4xFaceUpSharpDAT']['status'] == 'rejected'


def test_example_manifest_resolves_without_running_anything():
    plan = rm.resolve(base())
    assert plan['executes_inference'] is False
    assert all(plan[f] is False for f in rm.FLAGS)
    assert plan['enlargement']['provenance'] == 'derived_sr'
    assert plan['enlargement']['detail'] == dict(method='kandinsky_imagesr_2_creativity0', strength=0.25)
    assert '4xNomos8kHAT-L-otf' in plan['to_test'] and 'gs' in plan['to_test']
    assert plan['to_run'] == [] and plan['set_aside'] == []


def test_without_opt_in_experimental_choices_are_skipped_not_run():
    m = base(); m['allow_experimental'] = False
    plan = rm.resolve(m)
    assert plan['to_test'] == [] and plan['to_run'] == []
    assert {'gs', 'mhr', '4xNomos8kHAT-L-otf'} <= set(plan['skipped_needs_opt_in'])


def test_qualified_baseline_runs_and_rejected_is_set_aside_with_reason():
    m = base(); m['allow_experimental'] = False
    m['enlargement'] = {'method': 'lanczos', 'factor': 4}
    assert 'lanczos' in rm.resolve(m)['to_run']
    m['enlargement'] = {'method': '4xFaceUpSharpDAT', 'factor': 4}
    plan = rm.resolve(m)
    assert plan['to_run'] == [] and [x['name'] for x in plan['set_aside']] == ['4xFaceUpSharpDAT']
    assert 'derive' in plan['set_aside'][0]['reason']


def test_zoom_and_extra_photos_toggles():
    m = base(); m['zoom'] = {'enabled': False}; m.pop('enlargement')
    plan = rm.resolve(m)
    assert plan['zoom'] == dict(enabled=False, regions=[]) and plan['enlargement'] is None
    m['extra_photos'] = {'enabled': True, 'sha256': ['a' * 64, 'b' * 64]}
    assert rm.resolve(m)['extra_photos'] == dict(enabled=True, count=2)


def test_notes_flag_unverified_combinations_and_x2():
    m = base(); m['outputs'] = ['gs', 'metahuman']; m['enlargement']['factor'] = 2
    notes = ' '.join(rm.resolve(m)['notes'])
    assert 'not verified' in notes and 'x2 was not measured' in notes


@pytest.mark.parametrize('mutate,match', [
    (lambda m: m.update(schema='x'), 'schema'),
    (lambda m: m.update(run_id='Bad Name'), 'run_id'),
    (lambda m: m.update(outputs=[]), 'outputs'),
    (lambda m: m.update(outputs=['gs', 'gs']), 'outputs'),
    (lambda m: m.update(outputs=['usdz']), 'outputs'),
    (lambda m: m.update(uv='uv2'), 'uv'),
    (lambda m: m.update(allow_experimental='yes'), 'allow_experimental'),
    (lambda m: m['flags'].update(F_ready=True), 'flags'),
    (lambda m: m['flags'].update(metric_validated=True), 'flags'),
    (lambda m: m['flags'].update(unknown=False), 'flags'),
    (lambda m: m['zoom'].update(regions=[]), 'regions'),
    (lambda m: m['zoom']['regions'][0].update(size=10), 'size'),
    (lambda m: m['zoom']['regions'][0].update(x0=-1), 'x0'),
    (lambda m: m['zoom']['regions'].append(dict(m['zoom']['regions'][0])), 'duplicate'),
    (lambda m: m['extra_photos'].update(enabled=True, sha256=['C:/photo.jpg']), 'SHA-256'),
    (lambda m: m['extra_photos'].update(sha256=['a' * 64]), 'while disabled'),
    (lambda m: m['enlargement'].update(factor=3), 'factor'),
    (lambda m: m['enlargement'].update(method='unknown-model'), 'base method'),
    (lambda m: m['enlargement'].update(method='refstar'), 'base method'),
    (lambda m: m['enlargement'].update(method='freeuv'), 'base method'),
    (lambda m: m['enlargement']['detail'].update(strength=0.9), 'strength'),
    (lambda m: m['enlargement']['detail'].update(strength=0), 'strength'),
    (lambda m: m['enlargement']['detail'].update(strength=True), 'strength'),
    (lambda m: m['enlargement']['detail'].update(method='4xFFHQDAT'), 'detail method'),
    (lambda m: m['enlargement'].update(method='bicubic', detail={'method': 'kandinsky_imagesr_2_creativity0'}), 'base from the blend'),
    (lambda m: m['enlargement'].update(method='kandinsky_imagesr_2_creativity4', detail={'method': 'kandinsky_imagesr_2_creativity0'}), 'base from the blend'),
])
def test_invalid_manifests_are_refused(mutate, match):
    m = copy.deepcopy(base()); mutate(m)
    with pytest.raises(ValueError, match=match):
        rm.resolve(m)


def test_duplicate_json_keys_are_refused(tmp_path):
    p = tmp_path / 'm.json'
    p.write_text('{"a": 1, "a": 2}', encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate'):
        json.loads(p.read_text(encoding='utf-8'), object_pairs_hook=rm._pairs)


def test_registry_refuses_generative_method_qualified_as_base(tmp_path):
    s = json.loads((ROOT / 'method-status.json').read_text(encoding='utf-8'))
    s['enlargement']['kandinsky_imagesr_2_creativity0']['status'] = 'qualified'
    (tmp_path / 'method-status.json').write_text(json.dumps(s), encoding='utf-8')
    with pytest.raises(ValueError, match='generative'):
        rm.load_status(tmp_path)


def test_tracked_manifest_and_registry_contain_no_local_paths_or_photo_names():
    text = (ROOT / 'run-manifest.example.json').read_text(encoding='utf-8') + (ROOT / 'method-status.json').read_text(encoding='utf-8')
    for needle in ('Q:\\', 'C:\\', 'Q:/', '/Users/', 'DSCF', 'IMG_', '.jpg', '.JPG'):
        assert needle not in text


def test_kandinsky_is_a_user_choice_with_level_4_as_default():
    s = rm.load_status()
    assert s['default_enlargement'] == 'kandinsky_imagesr_2_creativity4'
    m = base(); m['enlargement'] = {'factor': 4}
    plan = rm.resolve(m)
    assert plan['enlargement']['method'] == 'kandinsky_imagesr_2_creativity4'
    assert plan['enlargement']['provenance'] == 'derived_sr' and plan['enlargement']['detail'] is None
    assert 'kandinsky_imagesr_2_creativity4' in plan['to_test']
    assert any('invents detail' in n for n in plan['notes'])
    for level in ('0', '4', '8'):
        m['enlargement'] = {'method': f'kandinsky_imagesr_2_creativity{level}', 'factor': 2}
        assert f'kandinsky_imagesr_2_creativity{level}' in rm.resolve(m)['to_test']


def test_kandinsky_choice_still_needs_opt_in():
    m = base(); m['allow_experimental'] = False; m['enlargement'] = {'factor': 4}
    plan = rm.resolve(m)
    assert 'kandinsky_imagesr_2_creativity4' in plan['skipped_needs_opt_in'] and plan['to_test'] == []


def test_registry_default_must_exist(tmp_path):
    s = json.loads((ROOT / 'method-status.json').read_text(encoding='utf-8'))
    s['default_enlargement'] = 'nope'
    (tmp_path / 'method-status.json').write_text(json.dumps(s), encoding='utf-8')
    with pytest.raises(ValueError, match='default'):
        rm.load_status(tmp_path)


def test_provenance_follows_the_method_role():
    m = base(); m['enlargement'] = {'method': 'lanczos', 'factor': 4}
    assert rm.resolve(m)['enlargement']['provenance'] == 'derived_interpolated'
    m['enlargement'] = {'method': 'lanczos', 'factor': 4, 'detail': {'method': 'kandinsky_imagesr_2_creativity0'}}
    assert rm.resolve(m)['enlargement']['provenance'] == 'derived_sr'
    m['enlargement'] = {'method': '4xFFHQDAT', 'factor': 4}
    assert rm.resolve(m)['enlargement']['provenance'] == 'derived_sr'
