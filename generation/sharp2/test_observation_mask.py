import numpy as np
import pytest
from PIL import Image
from scipy.spatial.transform import Rotation

from observation_mask import GRAZING, HOLE, SUPPORTED, classify, grazing_splats, mark_views


def quats(*degrees):
    return Rotation.from_euler('y', np.array(degrees)[:, None], degrees=True).as_quat()[:, [3, 0, 1, 2]]


def test_grazing_is_judged_against_the_source_ray():
    means = [[0, 0, 2]] * 3
    assert grazing_splats(means, quats(0, 70, 80)).tolist() == [False, False, True]
    # The same splat seen off axis: the ray, not the optical axis, decides.
    assert grazing_splats([[2, 0, 2]], quats(-45)).tolist() == [True]
    with pytest.raises(ValueError):
        grazing_splats(means, quats(0, 0, 0), min_cosine=1.)


def test_classify_prefers_hole_over_grazing():
    alpha = np.array([1., 1., .5, 0.])
    grazing = np.array([.1, .8, .5, 0.])
    assert classify(alpha, grazing).tolist() == [SUPPORTED, GRAZING, HOLE, HOLE]


def test_cpu_views_mark_holes_and_grazing_cover(tmp_path):
    from reference_raster import ReferenceRaster
    means = np.array([[0., 0., 2.]])
    gaussians = dict(means=means, quats=quats(0), scales=np.array([[.2, .2, .02]]),
                     opacities=np.array([.999]), srgb=np.array([[.5, .5, .5]]))
    K = [[20, 0, 7.5], [0, 20, 7.5], [0, 0, 1]]
    for flag, label in ((False, SUPPORTED), (True, GRAZING)):
        folder = tmp_path / str(flag)
        folder.mkdir()
        rows = mark_views(gaussians, [flag], K, (16, 16), folder, (0,), ReferenceRaster())
        labels = np.asarray(Image.open(folder / 'yaw_+00_labels.png'))
        assert labels[8, 8] == label and labels[0, 0] == HOLE
        assert rows[0]['supported'] + rows[0]['grazing'] + rows[0]['hole'] == 256
