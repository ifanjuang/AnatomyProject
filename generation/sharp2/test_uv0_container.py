import json

import numpy as np
import pytest

import region_crops as rc
import uv0_container as uc


def photo(w=200, h=160):
    y, x = np.mgrid[0:h, 0:w].astype(float)
    return np.stack((60 + x, 40 + y, 100 + (x + y) / 2), -1).clip(0, 255).astype(np.uint8)


def make_run(tmp_path, img, regions=((20, 10, 64),), factor=2):
    run = tmp_path / 'run'; run.mkdir()
    rep = dict(schema='sharp2.run_report/1', source_sha256='a' * 64, regions={})
    for k, (x0, y0, s) in enumerate(regions):
        name = f'r{k}'
        nat = rc.crop(img, x0, y0, s, s); up = rc.upscale(nat, factor, 'lanczos')
        rc.write_png(run / f'{name}_native.png', nat); rc.write_png(run / f'{name}_enlarged_x{factor}_lanczos.png', up)
        fwd, inv = rc.transform(x0, y0, factor)
        rep['regions'][name] = dict(crop=dict(x0=x0, y0=y0, size=s), factor=factor, kind_native='observed_native',
                                    transform=fwd.tolist(), inverse=inv.tolist(),
                                    layers={f'enlarged_x{factor}_lanczos': dict(kind='derived_interpolated')})
    (run / 'run_report.json').write_text(json.dumps(rep), encoding='utf-8')
    return run


def test_build_keeps_layers_separate_and_flags_false(tmp_path):
    img = photo(); run = make_run(tmp_path, img)
    c = uc.build(run, (160, 200))
    layers = c['regions']['r0']['layers']
    assert [l['name'] for l in layers] == ['native', 'enlarged_x2_lanczos']
    assert layers[0]['kind'] == 'observed_native' and layers[1]['kind'] == 'derived_interpolated'
    assert layers[1]['size_hw'] == [128, 128]
    assert c['merged'] is False and c['uv0_modified'] is False and c['completion'] is False
    assert all(c[f] is False for f in uc.FLAGS) and c['executes_inference'] is False
    assert uc.verify(c, run) is True


def test_container_has_no_paths_or_photo_names(tmp_path):
    run = make_run(tmp_path, photo()); c = uc.build(run, (160, 200)); p = uc.write(c, tmp_path / 'out')
    text = p.read_text(encoding='utf-8')
    assert str(tmp_path) not in text and '\\\\' not in text and '.jpg' not in text.lower()


def test_verify_detects_a_changed_layer(tmp_path):
    run = make_run(tmp_path, photo()); c = uc.build(run, (160, 200))
    rc.write_png(run / 'r0_enlarged_x2_lanczos.png', np.zeros((128, 128, 3), np.uint8))
    with pytest.raises(ValueError, match='changed on disk'):
        uc.verify(c, run)


def test_region_outside_native_raster_and_foreign_report_refused(tmp_path):
    run = make_run(tmp_path, photo(300, 160), regions=((150, 10, 64),))
    with pytest.raises(ValueError, match='outside'):
        uc.build(run, (160, 200))   # the declared native raster is narrower than the region's far edge
    (run / 'run_report.json').write_text(json.dumps(dict(schema='x')), encoding='utf-8')
    with pytest.raises(ValueError, match='run report'):
        uc.build(run, (160, 200))


def test_validate_rejects_tampered_containers(tmp_path):
    run = make_run(tmp_path, photo()); c = uc.build(run, (160, 200))
    for mutate in (lambda d: d.update(merged=True), lambda d: d.update(F_ready=True),
                   lambda d: d['regions']['r0']['layers'].reverse(),
                   lambda d: d['regions']['r0']['layers'][1].update(kind='observed_native'),
                   lambda d: d['regions']['r0']['layers'][1].update(transform=np.eye(3).tolist()),
                   lambda d: d.update(schema='other')):
        bad = json.loads(json.dumps(c)); mutate(bad)
        with pytest.raises(ValueError):
            uc.validate(bad)


def test_native_to_layer_uses_the_recorded_transform(tmp_path):
    run = make_run(tmp_path, photo()); c = uc.build(run, (160, 200))
    layer = c['regions']['r0']['layers'][1]
    p, inside = uc.native_to_layer(layer, np.array([[20., 10.], [83., 73.], [19., 10.], [90., 40.]]))
    assert np.allclose(p[0], [0.5, 0.5]) and np.allclose(p[1], [2 * (83 - 20 + .5) - .5, 2 * (73 - 10 + .5) - .5])
    assert inside.tolist() == [True, True, False, False]
    fwd = np.asarray(layer['transform']); assert np.allclose(fwd[:2, :2], np.eye(2) * 2)


def test_native_layer_samples_equal_the_photo_and_derived_layer_agrees(tmp_path):
    img = photo(); run = make_run(tmp_path, img); c = uc.build(run, (160, 200))
    rng = np.random.default_rng(1)
    xy = np.stack((rng.integers(21, 82, 300), rng.integers(11, 72, 300)), 1).astype(float)
    ref = img[xy[:, 1].astype(int), xy[:, 0].astype(int)]
    out = uc.compare_with_observations(c, run, xy, ref, observation_hw=(160, 200))['r0']
    assert out['native']['observations_inside'] == 300 and out['native']['mean_abs_diff'] < 1e-9
    assert out['enlarged_x2_lanczos']['kind'] == 'derived_interpolated' and out['enlarged_x2_lanczos']['mean_abs_diff'] < 1.0


def test_observations_outside_every_region_are_not_counted(tmp_path):
    img = photo(); run = make_run(tmp_path, img); c = uc.build(run, (160, 200))
    out = uc.compare_with_observations(c, run, np.array([[150., 120.]]), np.array([[1., 2., 3.]]), observation_hw=(160, 200))['r0']
    assert out['native']['observations_inside'] == 0 and 'mean_abs_diff' not in out['native']


def test_coverage_counts_overlapping_regions(tmp_path):
    run = make_run(tmp_path, photo(), regions=((20, 10, 64), (50, 30, 64)))
    cov = uc.coverage(uc.build(run, (160, 200)))
    assert cov.max() == 2 and cov[0, 0] == 0 and cov[40, 60] == 2 and cov[15, 25] == 1


def test_sample_is_bilinear_and_stays_in_range():
    img = np.zeros((4, 4, 3), np.uint8); img[:, 2:] = 100
    s = uc.sample(img, np.array([[1.5, 1.], [0., 0.], [3., 3.]]))
    assert np.allclose(s[0], 50) and np.allclose(s[1], 0) and np.allclose(s[2], 100)


def test_observation_frame_must_match_or_be_explicit(tmp_path):
    img = photo(); run = make_run(tmp_path, img); c = uc.build(run, (160, 200))
    xy = np.array([[30., 20.]]); ref = img[20:21, 30:31].reshape(1, 3)
    with pytest.raises(ValueError, match='frame differs'):
        uc.compare_with_observations(c, run, xy, ref, observation_hw=(200, 160))
    with pytest.raises(ValueError, match='obs_to_raw'):
        uc.compare_with_observations(c, run, xy, ref, observation_hw=(200, 160), obs_to_raw=np.eye(2))


def test_oriented_to_raw_matches_exif_rotation_and_round_trips(tmp_path):
    H, W = 160, 200
    raw = photo(W, H)
    for ori, rot in ((1, 0), (3, 2), (6, 3), (8, 1)):           # np.rot90 k counter-clockwise turns yields the oriented image
        oriented = np.rot90(raw, rot)
        assert oriented.shape[:2] == uc.oriented_size(ori, (H, W))[::-1] or oriented.shape[:2] == uc.oriented_size(ori, (H, W))
        m = uc.oriented_to_raw(ori, (H, W))
        oy, ox = np.mgrid[0:oriented.shape[0]:7, 0:oriented.shape[1]:5]
        q = np.stack((ox.ravel(), oy.ravel(), np.ones(ox.size)), 1) @ m.T
        assert np.array_equal(raw[q[:, 1].astype(int), q[:, 0].astype(int)], oriented[oy.ravel(), ox.ravel()])
    with pytest.raises(ValueError, match='mirrored'):
        uc.oriented_to_raw(2, (H, W))


def test_compare_through_an_explicit_orientation(tmp_path):
    img = photo(); run = make_run(tmp_path, img); c = uc.build(run, (160, 200))
    oriented = np.rot90(img, 1)                                  # EXIF 8
    m = uc.oriented_to_raw(8, (160, 200)); rng = np.random.default_rng(2)
    xy = np.stack((rng.integers(0, oriented.shape[1], 4000), rng.integers(0, oriented.shape[0], 4000)), 1).astype(float)
    ref = oriented[xy[:, 1].astype(int), xy[:, 0].astype(int)]
    out = uc.compare_with_observations(c, run, xy, ref, observation_hw=oriented.shape[:2], obs_to_raw=m)['r0']
    assert out['native']['observations_inside'] > 100 and out['native']['mean_abs_diff'] < 1e-9
