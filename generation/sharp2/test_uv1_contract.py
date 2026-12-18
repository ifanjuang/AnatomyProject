import numpy as np
import pytest

import uv1_contract as uc


def grid(n=4, tile=(0, 0), mirror=False):
    """n x n quad grid split in triangles; UV = planar grid inside the tile (optionally mirrored in u)."""
    xs, ys = np.meshgrid(np.arange(n + 1), np.arange(n + 1))
    v = np.stack((xs.ravel(), ys.ravel(), np.zeros(xs.size)), 1).astype(float)
    ix = lambda i, j: j * (n + 1) + i
    f = []
    for j in range(n):
        for i in range(n):
            f += [[ix(i, j), ix(i + 1, j), ix(i + 1, j + 1)], [ix(i, j), ix(i + 1, j + 1), ix(i, j + 1)]]
    f = np.array(f)
    uvv = (v[:, :2] / n) * .9 + .05
    if mirror:
        uvv[:, 0] = 1 - uvv[:, 0]
    return len(v), f, uvv[f] + np.asarray(tile, float)


def tpl(**kw):
    g = {k: kw.pop(k) for k in ('n', 'tile', 'mirror') if k in kw}
    n, f, uv = grid(**g)
    base = dict(family='mhr', template_id='unit-grid', lod=0)
    base.update(kw)
    return uc.make_template(base['family'], base['template_id'], base['lod'], n, f, uv, tile=g.get('tile', (0, 0)))


def test_description_is_versioned_and_never_claims_validation():
    t = tpl()
    i = t['info']
    assert i['schema'] == uc.SCHEMA and i['face_count'] == 32 and i['seam_vertices'] == 0
    assert i['validated'] is False and i['anatomically_qualified'] is False and all(i[f] is False for f in uc.FLAGS)
    assert len(i['topology_sha256']) == 64 and len(i['uv_sha256']) == 64 and 'Not a fit' in i['note']


def test_digests_change_with_uv_or_topology_and_compatibility_is_strict():
    a, b = tpl()['info'], tpl()['info']
    assert uc.compatible(a, b)['compatible'] is True
    m = tpl(mirror=True)['info']
    assert uc.compatible(a, m) == dict(compatible=False, differing=['uv_sha256'])
    assert uc.compatible(a, tpl(family='flame')['info'])['differing'] == ['family']
    assert uc.compatible(a, tpl(lod=1)['info'])['differing'] == ['lod']
    assert uc.compatible(a, tpl(n=3)['info'])['differing'] == ['topology_sha256', 'uv_sha256']


def test_seam_vertices_are_counted():
    n, f, uv = grid(2)
    uv = uv.copy(); uv[f == 4] += [0.0, 0.0]            # vertex 4 untouched: no seam
    assert uc.make_template('mhr', 't', 0, n, f, uv)['info']['seam_vertices'] == 0
    uv2 = uv.copy(); first = np.argwhere(f == 4)[0]; uv2[first[0], first[1]] += [0.01, 0.0]
    assert uc.make_template('mhr', 't', 0, n, f, uv2)['info']['seam_vertices'] == 1


def test_invalid_templates_are_refused():
    n, f, uv = grid(2)
    with pytest.raises(ValueError, match='family'):
        uc.make_template('unknown', 't', 0, n, f, uv)
    with pytest.raises(ValueError, match='tile'):
        uc.make_template('mhr', 't', 0, n, f, uv + 1.5)
    with pytest.raises(ValueError, match='degenerate UV'):
        bad = uv.copy(); bad[0, 1] = bad[0, 0]
        uc.make_template('mhr', 't', 0, n, f, bad)
    with pytest.raises(ValueError):
        uc.make_template('mhr', 't', 0, n, f, uv[:-1])
    with pytest.raises(ValueError):
        uc.make_template('mhr', 't', 0, n, f, np.where(np.arange(uv.size).reshape(uv.shape) == 0, np.nan, uv))
    with pytest.raises(ValueError, match='identity'):
        uc.make_template('mhr', '', 0, n, f, uv)


def test_audit_detects_overlapping_charts():
    clean = uc.audit(tpl(), 128)
    assert clean['uv_overlap_free'] is True and clean['covered_texels'] > 0 and clean['validated'] is False
    n, f, uv = grid(2)
    uv = uv.copy(); uv[len(uv) // 2:] = uv[:len(uv) // 2][::-1] * [1, 1]       # second half lies on top of the first
    assert uc.audit(uc.make_template('mhr', 't', 0, n, f, uv), 128)['uv_overlap_free'] is False


def test_bind_unbind_roundtrip_is_exact_for_interior_points():
    t = tpl(n=4)
    rng = np.random.default_rng(3)
    fid = rng.integers(0, len(t['faces']), 200); b = rng.dirichlet([5, 5, 5], 200); b = np.clip(b, .15, None); b /= b.sum(1, keepdims=True)
    uv = uc.bind(t, fid, b)
    r = uc.unbind(t, uv, uc.owner_map(t, 512))
    assert (r['status'] == 'ok').all() and (r['face'] == fid).all() and np.allclose(r['bary'], b, atol=1e-9)


def test_unbind_never_guesses_outside_or_unresolved_points():
    t = tpl(n=2)
    r = uc.unbind(t, np.array([[0.01, 0.01], [0.5, 0.5], [1.5, 0.5]]), uc.owner_map(t, 64))
    assert r['status'][0] == 'outside' or r['status'][0] == 'unresolved'
    assert r['status'][2] == 'outside' and r['face'][2] == -1 and np.isnan(r['bary'][2]).all()


def test_mirrored_uv_still_round_trips():
    t = tpl(n=3, mirror=True)
    fid = np.arange(len(t['faces'])); b = np.full((len(fid), 3), 1 / 3)
    r = uc.unbind(t, uc.bind(t, fid, b), uc.owner_map(t, 256))
    assert (r['face'] == fid).all()


def test_checkerboard_roundtrip_report():
    c = uc.checkerboard_roundtrip(tpl(n=4), points_per_face=3, size=512)
    assert c['points'] == 96 and c['resolved'] == c['same_face'] == 96 and c['max_barycentric_error'] < 1e-9
    assert c['checkerboard_agrees'] is True and c['validated'] is False and all(c[f] is False for f in uc.FLAGS)


def test_udim_tile_and_bind_input_validation():
    t = tpl(tile=(2, 1), n=2)
    assert t['info']['tile'] == [2, 1]
    fid = np.arange(len(t['faces'])); b = np.full((len(fid), 3), 1 / 3)
    r = uc.unbind(t, uc.bind(t, fid, b), uc.owner_map(t, 128))
    assert (r['face'] == fid).all()
    for bad in (np.full((len(fid), 3), .5), -b, np.where(b > 0, np.nan, b)):
        with pytest.raises(ValueError):
            uc.bind(t, fid, bad)
    with pytest.raises(ValueError):
        uc.bind(t, np.array([10_000]), np.array([[1., 0, 0]]))


def test_v_origin_is_declared_never_guessed_and_flips_inside_the_tile():
    t = tpl()
    assert t['info']['v_origin'] is None
    with pytest.raises(ValueError, match='declare'):
        uc.to_bake_uv(t['corner_uv'], None)
    assert np.array_equal(uc.to_bake_uv(t['corner_uv'], 'bottom'), t['corner_uv'])
    up = uc.to_bake_uv(t['corner_uv'], 'top')
    assert np.allclose(up[..., 0], t['corner_uv'][..., 0]) and np.allclose(up[..., 1], 1 - t['corner_uv'][..., 1])
    assert np.allclose(uc.to_bake_uv(up, 'top'), t['corner_uv'])           # involution
    t2 = tpl(tile=(2, 1), n=2)
    f2 = uc.to_bake_uv(t2['corner_uv'], 'top', (2, 1))
    assert (f2[..., 1] >= 1).all() and (f2[..., 1] <= 2).all() and np.allclose(f2[..., 1] - 1, 1 - (t2['corner_uv'][..., 1] - 1))
    with pytest.raises(ValueError, match='v_origin'):
        n, f, uv = grid(2); uc.make_template('mhr', 't', 0, n, f, uv, v_origin='left')


def test_measured_conventions_file_matches_templates_only_on_all_digests(tmp_path):
    import json
    info = tpl()['info']
    row = dict(family=info['family'], lod=info['lod'], topology_sha256=info['topology_sha256'], uv_sha256=info['uv_sha256'], v_origin='top')
    p = tmp_path / 'c.json'; p.write_text(json.dumps(dict(templates=[row])), encoding='utf-8')
    assert uc.lookup_v_origin(info, p) == 'top'
    for k in ('uv_sha256', 'topology_sha256', 'family', 'lod'):
        other = dict(info); other[k] = 'x' if k != 'lod' else 9
        assert uc.lookup_v_origin(other, p) is None


def test_shipped_conventions_file_is_wellformed_and_references_no_paths():
    import json
    data = json.loads(uc.CONVENTIONS.read_text(encoding='utf-8'))
    assert data['schema'] == 'sharp2.uv1_template_conventions/1' and len(data['templates']) >= 2
    for r in data['templates']:
        assert r['v_origin'] in uc.V_ORIGINS and len(r['topology_sha256']) == 64 and len(r['uv_sha256']) == 64 and r['status'] == 'measured'
    text = uc.CONVENTIONS.read_text(encoding='utf-8')
    assert 'Q:' not in text and 'C:\\' not in text
