import json

import numpy as np
from PIL import Image

from direct_gs import initialize, save
from metric_artifacts import atomic_manifest, record
from metric_integrity import digest
from pilot_sptx import run
from pipeline import Cache
from refine_surface import write_candidate


def test_sptx_pilot_rereads_written_texture_and_preserves_input(tmp_path):
    folder = tmp_path / 'batch'
    job = folder / 'surface'
    cache = job / 'cache'
    cache.mkdir(parents=True)
    (job / 'PLY').mkdir()
    y, x = np.indices((80, 80))
    rgb = np.stack((x * 3, y * 3, (x + y) % 80 * 3), axis=-1).astype(np.uint8)
    Image.fromarray(rgb).save(cache / '000000.native.png')
    small = Image.fromarray(rgb).resize((40, 40))
    small.save(cache / '000000.png')
    Cache(job).commit('cache', ['000000.png', '000000.native.png'])
    depth = np.full((40, 40), 2., np.float32)
    f = 75.
    source = job / 'PLY' / '000000.ply'
    splats = initialize(depth, np.asarray(small), f, sampling='surface')
    save(source, *splats)
    refined = folder / 'refined.ply'
    write_candidate(source, refined, np.full((len(splats[0]), 3), .45))
    frame = dict(frame=0, name='000000', native_width=80, native_height=80)
    atomic_manifest(job / 'animation.json', dict(kind='image', quality='direct', sampling='surface', frames=[frame]))
    row = record(job, 0, '000000', depth, f, frame)
    atomic_manifest(job / 'metric_local.json', dict(frame='metric_camera_z_m', views=[row]))
    batch = folder / 'report.json'
    atomic_manifest(batch, dict(schema='sharp2.color_photo_batch/1', cases=[dict(decision='accepted',
                    source_ply=str(source), candidate_ply=str(refined), source_sha256=digest(source))]))
    old = {p: digest(p) for p in folder.rglob('*') if p.is_file()}
    out = tmp_path / 'pilot'
    result = run(batch, 1, out, (.5, .5), 16)
    assert result['rows'] > 0 and result['views'][0]['exact_texture_samples'] > 0
    assert [view['angle'] for view in result['views']] == [0, 15]
    assert digest(out / 'runtime' / 'texture.sptx')
    with Image.open(out / 'preview.png') as image:
        assert image.size == (768, 556)
    master = json.loads((out / 'master.json').read_text(encoding='utf-8'))
    assert master['uv_sets']['UV1']['status'] == 'not_bound'
    assert {p: digest(p) for p in old} == old
