import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import agrandi_externe as ag  # noqa: E402

PHOTO = np.dstack(list(np.meshgrid(np.arange(0, 240, 3), np.arange(0, 180, 3), indexing='xy')) + [np.full((60, 80), 90)]).astype(np.uint8)


def setup(tmp_path, big=None):
    d = tmp_path / 'agrandissement'
    (d / 'sorties').mkdir(parents=True)
    if big is not None:
        big.save(d / 'sorties' / 'v1.png')
    return d


def test_off_without_the_folder(tmp_path):
    assert ag.dossier(tmp_path) is None


def test_exports_input_and_waits_for_the_output(tmp_path):
    d = setup(tmp_path)
    assert ag.preparer(d, 'v1', PHOTO, tmp_path / 'o.png') is None
    assert np.array_equal(np.asarray(Image.open(d / 'entrees' / 'v1.png')), PHOTO)
    assert not (tmp_path / 'o.png').exists()


def test_accepts_a_matching_enlargement_and_fixes_rounding(tmp_path):
    big = Image.fromarray(PHOTO).resize((320, 242), Image.BICUBIC)  # 240 attendus : arrondi du modèle
    assert ag.preparer(setup(tmp_path, big), 'v1', PHOTO, tmp_path / 'o.png') < 3
    assert Image.open(tmp_path / 'o.png').size == (320, 240)


@pytest.mark.parametrize('bad, message', [
    (Image.fromarray(PHOTO), 'plus grand'),
    (Image.fromarray(PHOTO).resize((320, 320)), 'proportions'),
    (Image.fromarray(255 - PHOTO).resize((320, 240)), 'différente'),
])
def test_refuses_another_picture(tmp_path, bad, message):
    with pytest.raises(ValueError, match=message):
        ag.preparer(setup(tmp_path, bad), 'v1', PHOTO, tmp_path / 'o.png')
