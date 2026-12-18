import json
from pathlib import Path

import numpy as np
import pytest

import region_crops as rc
import regional_uv_bake as rb
from observed_uv_bake import bake
from test_observed_uv_bake import scene


def smooth_scene():
    v, f, uv, allowed, _, z, core, K = scene()
    y, x = np.indices((64, 64)).astype(np.float64)
    rgb = np.stack((60 + 2 * x, 40 + 2 * y, 120 + x + y), -1).clip(0, 255).astype(np.uint8)
    return v, f, uv, allowed, rgb, z, core, K


def layers_for(rgb, x0, y0, size, factor, method='lanczos'):
    native = rc.crop(rgb, x0, y0, size, size)
    out = [dict(name='native', rgb=native, x0=x0, y0=y0, factor=1, kind='observed_native')]
    if factor:
        out.append(dict(name=f'x{factor}', rgb=rc.upscale(native, factor, method), x0=x0, y0=y0, factor=factor, kind='derived_interpolated'))
    return out


def test_layer_frame_is_the_inverse_of_the_recorded_crop_transform():
    fwd, inv = rc.transform(17, 9, 4)
    assert np.allclose(rb.layer_frame(17, 9, 4), inv) and np.allclose(fwd @ inv, np.eye(3))
    # a layer pixel centre maps back to the native pixel it came from
    assert np.allclose(inv @ [4 * (30 - 17 + .5) - .5, 4 * (20 - 9 + .5) - .5, 1], [30, 20, 1])


def test_native_crop_bakes_exactly_the_matching_texels_of_the_full_photo():
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    full, _ = bake(v, f, uv, allowed, rgb, z, core, K, size=(64, 64))
    baked, rep = rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64), layers_for(rgb, 16, 8, 32, 0), size=(64, 64))
    prov = baked['native']['provenance']
    assert rep['layers']['native']['texels_supported'] == 32 * 32 and rep['layers']['native']['kind'] == 'observed_native'
    assert (prov[8:40, 16:48] == 1).all() and (prov == 1).sum() == 32 * 32
    assert np.array_equal(baked['native']['rgb'][8:40, 16:48], full['rgb'][8:40, 16:48])
    assert (prov[:8] == 2).all()  # outside the crop: unknown, never filled
    assert (baked['native']['rgb'][prov != 1] == 0).all()


def test_non_aligned_crop_offset_and_enlarged_layer_agree_with_native():
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    for x0, y0, factor in ((17, 9, 2), (5, 3, 4), (20, 12, 3)):
        baked, rep = rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64), layers_for(rgb, x0, y0, 24, factor), size=(64, 64))
        cmp = rep['layers'][f'x{factor}']['vs_native']
        assert cmp['texels_both'] == 24 * 24 and cmp['texels_only_layer'] == 0 and cmp['texels_only_reference'] == 0
        assert cmp['psnr'] is None or cmp['psnr'] > 38  # smooth image: interpolation reproduces the native samples
        assert rep['layers'][f'x{factor}']['kind'] == 'derived_interpolated'


def test_a_wrong_transform_would_be_detected():
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    native = rc.crop(rgb, 16, 8, 32, 32)
    wrong = dict(name='x2', rgb=rc.upscale(native, 2, 'lanczos'), x0=16, y0=8, factor=3, kind='derived_interpolated')  # factor lies
    _, rep = rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64),
                            [dict(name='native', rgb=native, x0=16, y0=8, factor=1, kind='observed_native'), wrong], size=(64, 64))
    c = rep['layers']['x2']['vs_native']
    assert c['texels_both'] != 32 * 32 or c['psnr'] is None or c['psnr'] < 30


def test_layer_rules_and_frame_validation():
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    ok = layers_for(rgb, 16, 8, 32, 2)
    with pytest.raises(ValueError, match='reference'):
        rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64), ok[::-1], size=(64, 64))
    with pytest.raises(ValueError, match='distinct'):
        rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64), [ok[0], dict(ok[1], name='native', kind='derived_sr')], size=(64, 64))
    with pytest.raises(ValueError, match='unknown layer kind'):
        rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64), [ok[0], dict(ok[1], kind='observed')], size=(64, 64))
    for bad in (np.eye(3) * [1, 1, 2], np.array([[1, 1, 0], [0, 1, 0], [0, 0, 1.]]), np.array([[-1, 0, 0], [0, 1, 0], [0, 0, 1.]]), np.eye(2)):
        with pytest.raises(ValueError, match='layer frame'):
            bake(v, f, uv, allowed, rgb, z, core, K, size=(64, 64), layer_to_native=bad, native_hw=(64, 64))
    with pytest.raises(ValueError, match='layer frame'):
        bake(v, f, uv, allowed, rgb, z, core, K, size=(64, 64), layer_to_native=np.eye(3), native_hw=None)


def test_default_bake_is_unchanged_without_a_layer_frame():
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    a, _ = bake(v, f, uv, allowed, rgb, z, core, K, size=(64, 64))
    b, _ = bake(v, f, uv, allowed, rgb, z, core, K, size=(64, 64), layer_to_native=np.eye(3), native_hw=(64, 64))
    assert np.array_equal(a['rgb'], b['rgb']) and np.array_equal(a['provenance'], b['provenance'])


def test_report_flags_and_no_merge():
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    _, rep = rb.bake_layers(v, f, uv, allowed, z, core, K, (64, 64), layers_for(rgb, 16, 8, 32, 2), size=(64, 64))
    assert rep['merged'] is False and rep['completion'] is False and rep['padding'] is False and rep['uv0_modified'] is False
    assert all(rep[x] is False for x in rb.FLAGS)
    assert 'not observations' in rep['note']


def write_run(tmp_path, rgb):
    run = tmp_path / 'run'; run.mkdir()
    native = rc.crop(rgb, 16, 8, 32, 32); up = rc.upscale(native, 2, 'lanczos')
    rc.write_png(run / 'visage_native.png', native); rc.write_png(run / 'visage_enlarged_x2_lanczos.png', up)
    fwd, inv = rc.transform(16, 8, 2)
    (run / 'run_report.json').write_text(json.dumps(dict(schema='sharp2.run_report/1', source_sha256='0' * 64, regions=dict(visage=dict(
        crop=dict(x0=16, y0=8, size=32), factor=2, transform=fwd.tolist(), inverse=inv.tolist(),
        layers={'enlarged_x2_lanczos': dict(kind='derived_interpolated')})))), encoding='utf-8')
    return run


def test_bake_run_writes_separate_atlases_outside_the_repo(tmp_path):
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    run = write_run(tmp_path, rgb)
    mesh = dict(vertices=v, faces=f, corner_uv=uv, face_allowed=allowed)
    res = rb.bake_run(run, mesh, z, core, K, (64, 64), tmp_path / 'atlas', size=(64, 64))
    files = sorted(p.name for p in (tmp_path / 'atlas').iterdir())
    assert 'visage__native.png' in files and 'visage__enlarged_x2_lanczos.png' in files and 'regional_uv_report.json' in files
    layers = res['regions']['visage']['layers']
    assert layers['native']['kind'] == 'observed_native' and layers['enlarged_x2_lanczos']['kind'] == 'derived_interpolated'
    assert res['executes_inference'] is False and all(res[x] is False for x in rb.FLAGS)
    text = (tmp_path / 'atlas' / 'regional_uv_report.json').read_text(encoding='utf-8')
    assert str(tmp_path) not in text
    # the derived atlas never replaces the observed one
    a = rc.read_rgb(tmp_path / 'atlas' / 'visage__native.png'); b = rc.read_rgb(tmp_path / 'atlas' / 'visage__enlarged_x2_lanczos.png')
    assert a.shape == b.shape


def test_bake_run_refuses_unsafe_outputs_and_foreign_reports(tmp_path):
    v, f, uv, allowed, rgb, z, core, K = smooth_scene()
    run = write_run(tmp_path, rgb)
    mesh = dict(vertices=v, faces=f, corner_uv=uv, face_allowed=allowed)
    repo = Path(rb.__file__).resolve().parents[2]
    for bad in (repo / 'atlas_x', run, run / 'sub'):
        with pytest.raises(ValueError, match='outside'):
            rb.bake_run(run, mesh, z, core, K, (64, 64), bad, size=(64, 64))
    assert not (repo / 'atlas_x').exists()
    (tmp_path / 'atlas').mkdir()
    with pytest.raises(FileExistsError):
        rb.bake_run(run, mesh, z, core, K, (64, 64), tmp_path / 'atlas', size=(64, 64))
    (run / 'run_report.json').write_text(json.dumps(dict(schema='other')), encoding='utf-8')
    with pytest.raises(ValueError, match='run report'):
        rb.bake_run(run, mesh, z, core, K, (64, 64), tmp_path / 'atlas2', size=(64, 64))
