"""Conversion vers Anny : squelette ecrit dans le GLB (sans Anny ni tete reelle)."""
import json
import struct
import sys
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip('scipy')
Image = pytest.importorskip('PIL.Image')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import conversion_anny as c  # noqa: E402


def test_glb_avec_squelette(tmp_path):
    V = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0]], float)
    M = np.stack([np.eye(4), np.eye(4)])
    M[1, :3, 3] = [0, 1, 0]
    Image.new('RGB', (4, 4)).save(tmp_path / 'a.png')
    poids = np.array([[1, 0], [.5, .5], [0, 1]], float)
    perdu = c.glb_rig(tmp_path / 'x.glb', V, np.array([[0, 1, 2]]), np.zeros((1, 3, 2)), M, np.array([-1, 0]), ['racine', 'tete'], poids, np.array([[0, 1]] * 3), tmp_path / 'a.png')
    b = (tmp_path / 'x.glb').read_bytes()
    n = struct.unpack('<I', b[12:16])[0]
    g = json.loads(b[20:20 + n])
    assert perdu < 1e-9 and g['skins'][0]['joints'] == [0, 1] and g['nodes'][0]['children'] == [1]
    assert g['nodes'][1]['translation'] == [0, 1, 0] and {'JOINTS_0', 'WEIGHTS_0'} <= set(g['meshes'][0]['primitives'][0]['attributes'])
    assert len(b) == struct.unpack('<I', b[8:12])[0]


def test_reperes_sur_une_tete_incomplete():
    with pytest.raises(ValueError):
        c.reperes(np.zeros((4, 3)), (np.array([.03, 0, 0]), np.array([-.03, 0, 0])))


def test_os_suivent_les_sommets_ou_leur_parent():
    dV = np.array([[0, 0, 1.0], [0, 0, 3.0]])
    d = c.suivre_os(np.array([-1, 0, 1]), np.array([[1.0], [1.0]]), np.array([[0], [0]]), dV, {2: np.array([1.0, 0, 0])})
    assert np.allclose(d, [[0, 0, 2], [0, 0, 2], [1, 0, 0]])


def test_archive_avec_note(tmp_path):
    for f in ('personne_anny.glb', 'personne_anny.obj', 'albedo.png', 'conversion.json'):
        (tmp_path / f).write_text('x')
    c.archive(tmp_path, 52)
    with c.zipfile.ZipFile(tmp_path / 'personne_anny.zip') as z:
        assert len(z.namelist()) == 5 and '52 os' in z.read('LISEZMOI.txt').decode()


def test_menton_loin_derriere_le_nez():
    """menton a 40 mm derriere le bout du nez : le repere est trouve, et ce n'est pas le cou"""
    g = lambda *p: np.array([p], float)
    V = np.concatenate([g(0, -.043, .038), g(0, -.07, .025), g(0, -.10, 0.), g(0, -.108, -.002), g(0, -.13, -.05), g(0, .125, -.06), g(0, .02, -.14), g(.08, -.01, -.08), g(-.08, -.01, -.08)])
    r = c.reperes(V, (np.array([.0315, 0, 0]), np.array([-.0315, 0, 0])))
    assert np.allclose(r[4], [0, -.108, -.002])
