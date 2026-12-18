import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image
import pytest

from direct_anatomy import export
from metric_fusion_export import inspect_additions
from metric_integrity import digest


@pytest.fixture
def capture_manifest(tmp_path):
    root = tmp_path / 'captures'
    root.mkdir()
    rows = []
    for index, depth in enumerate((2., 3., 3.)):
        pose = np.eye(4)
        pose[0, 3] = index * .1
        # Candidate centers coincide in metric space despite different camera poses.
        ply = root / f'{index}.ply'
        export(ply, dict(means=[[-pose[0, 3], 0., depth]],
                         rgb=np.array([[80, 90, 100]], dtype=np.uint8),
                         opacities=np.array([.5]), scales=np.full((1, 3), .02),
                         quats=np.array([[1., 0., 0., 0.]])))
        z = root / f'{index}.npy'
        np.save(z, np.full((5, 5), depth))
        photo = root / f'{index}.png'
        Image.new('RGB', (5, 5), color=(80, 90, 100 + index)).save(photo)
        inputs = dict(ply=ply, depth=z, image=photo)
        rows.append(dict(index=index, **{k: p.name for k, p in inputs.items()},
                         intrinsics=[[10, 0, 2], [0, 10, 2], [0, 0, 1]],
                         camera_to_world=pose.tolist(),
                         sha256={k: digest(p) for k, p in inputs.items()}))
    manifest = root / 'manifest.json'
    manifest.write_text(json.dumps(dict(frame='metric_camera_z_m', anchor=0,
                                        pose_convention='camera_to_world', views=rows)))
    return manifest


def test_addition_audit_seals_rows_and_keeps_anchor(capture_manifest, tmp_path):
    before = {path: digest(path) for path in capture_manifest.parent.iterdir()}
    out = tmp_path / 'audit'
    subprocess.run([sys.executable, str(Path(__file__).with_name('metric_fusion_export.py')),
                    str(capture_manifest), '--output', str(out), '--same-pose'],
                   check=True, timeout=30)
    report = json.loads((out / 'report.json').read_text())
    row = report['views'][0]
    assert row['index'] == 1 and row['rows'] == 1
    assert row['counts']['keep'] == 1
    assert row['masks_sha256'] == digest(out / row['masks'])
    with np.load(out / row['masks'], allow_pickle=False) as masks:
        assert masks['keep'].tolist() == [True]
        assert masks['anchor_depth_class'].tolist() == [2]
        assert masks['other_support_count'].tolist() == [1]
        assert sum(int(masks[k].sum()) for k in row['counts']) == 1
    assert report['anchor_count'] == 1 and not report['geometry_published']
    assert {path: digest(path) for path in before} == before
    assert {p.suffix for p in out.iterdir()} == {'.json', '.npz'}


def test_two_views_leave_new_surface_as_hypothesis(capture_manifest, tmp_path):
    data = json.loads(capture_manifest.read_text())
    data['views'].pop()
    capture_manifest.write_text(json.dumps(data))
    report = inspect_additions(capture_manifest, tmp_path / 'audit', same_pose=True)
    assert report['views'][0]['counts']['hypothesis'] == 1
    assert report['views'][0]['counts']['keep'] == 0


@pytest.mark.parametrize('fault, message', [
    ('duplicate_photo', 'duplicate source photo'),
    ('duplicate_center', 'distinct camera centers'),
    ('unsealed_depth', 'input seal mismatch'),
    ('unconfirmed_pose', 'same subject and pose'),
])
def test_audit_rejects_unqualified_inputs(capture_manifest, tmp_path, fault, message):
    data = json.loads(capture_manifest.read_text())
    if fault == 'duplicate_photo':
        first, second = data['views'][:2]
        second['image'] = first['image']
        second['sha256']['image'] = first['sha256']['image']
    elif fault == 'duplicate_center':
        data['views'][1]['camera_to_world'] = data['views'][0]['camera_to_world']
    elif fault == 'unsealed_depth':
        np.save(capture_manifest.parent / data['views'][0]['depth'], np.ones((5, 5)))
    capture_manifest.write_text(json.dumps(data))
    out = tmp_path / 'bad'
    with pytest.raises(ValueError, match=message):
        inspect_additions(capture_manifest, out, same_pose=fault != 'unconfirmed_pose')
    assert not out.exists()
