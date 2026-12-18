import json

import numpy as np
from PIL import Image
import pytest

from direct_gs import save
from metric_integrity import digest
import pilot_color_batch as batch
from refine_surface import write_candidate


def test_color_candidate_verification_includes_opacity(tmp_path):
    original = tmp_path / 'base.ply'
    save(original, np.array([[0, 0, 2]], dtype=np.float32), np.zeros((1, 3), dtype=np.uint8),
         np.full((1, 3), .05), np.array([[1, 0, 0, 0]]))
    original_sha = digest(original)
    colors = np.full((1, 3), .5)
    candidate = tmp_path / 'color.ply'
    write_candidate(original, candidate, colors)
    batch.verify_color_only(original, candidate)
    changed = tmp_path / 'changed.ply'
    write_candidate(original, changed, colors, np.array([.5]))
    with pytest.raises(ValueError, match='immutable PLY attribute'):
        batch.verify_color_only(original, changed)
    assert digest(original) == original_sha


def test_failed_photo_keeps_other_results_and_preview(tmp_path, monkeypatch):
    photos = [tmp_path / f'{i}.png' for i in range(5)]
    for i, path in enumerate(photos):
        Image.new('RGB', (12, 12), (i, i, i)).save(path)
    existing = tmp_path / 'existing'
    existing.mkdir()
    calls = []

    def compare(photo, case, *, reuse, **options):
        calls.append(reuse)
        if photo == photos[1]:
            raise RuntimeError('simulated CUDA error')
        for name in ('target', 'before', 'after'):
            Image.new('RGB', (12, 12), (90, 90, 90)).save(case / (name + '.png'))
        return dict(status='no_material_improvement', preview_dir=str(case))

    monkeypatch.setattr(batch, 'compare_case', compare)
    output = tmp_path / 'batch'
    report = batch.run(photos, output, reuse=existing)
    assert calls == [existing, None, None, None, None]
    assert report['failed'] == 1 and len(report['cases']) == 5
    assert json.loads((output / 'report.json').read_text(encoding='utf-8')) == report
    assert digest(output / 'preview.png') == report['preview_sha256']
