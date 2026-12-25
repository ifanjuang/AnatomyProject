"""Garde des sourcils : une meche sur un seul sourcil ne doit pas l'epaissir ; deux sourcils proches ne changent pas."""
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip('cv2'); pytest.importorskip('scipy')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
try: from sourcils import egalise
except (ImportError, OSError, KeyError) as e: pytest.skip(f'dependance absente : {e}', allow_module_level=True)

FIN = np.full(11, .003)


def test_meche_sur_un_sourcil():
    gros = FIN.copy(); gros[5:8] = .0075
    B = {'left': {'h': gros, 'p': 'photo'}, 'right': {'h': FIN, 'p': 'photo'}}
    r = egalise(B, {'left': {'h': FIN * 1.2, 'p': 'texture'}, 'right': None})
    assert r['left']['p'] == 'texture' and (r['left']['h'] <= FIN).all() and r['right'] is B['right']


def test_sourcils_proches_inchanges():
    B = {'left': {'h': FIN * 1.3}, 'right': {'h': FIN}}
    assert egalise(B, {}) is B and egalise({'left': B['left'], 'right': None}, {})['right'] is None
