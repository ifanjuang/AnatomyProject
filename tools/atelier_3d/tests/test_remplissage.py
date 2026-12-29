"""Remplissage des zones vides par un autre moteur : la photo ne bouge pas, le GLB non plus, sauf sa couleur."""
import io, json, sys
from pathlib import Path
import pytest
np = pytest.importorskip('numpy'); pytest.importorskip('scipy'); pytest.importorskip('PIL')
from PIL import Image
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import remplir_texture as r


def png(c, n=8):
    s = io.BytesIO(); Image.new('RGB', (n, n), c).save(s, 'PNG'); return s.getvalue()


def test_glb_seule_la_couleur_change():
    j = {'asset': {'version': '2.0'}, 'bufferViews': [{'buffer': 0}, {'buffer': 0}, {'buffer': 0}], 'images': [{'bufferView': 1, 'mimeType': 'image/jpeg'}, {'bufferView': 2, 'mimeType': 'image/png'}], 'textures': [{'source': 0}, {'source': 1}],
         'materials': [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}}, 'normalTexture': {'index': 1}}]}
    V = [b'points!', png((10, 20, 30)), png((128, 128, 255))]; b = r.ecrit_glb(json.loads(json.dumps(j)), V); n = r.change_couleur(b, lambda im: im + 100)
    k, B = r.lit_glb(n); lit = lambda i: B[k['bufferViews'][i]['byteOffset']:][:k['bufferViews'][i]['byteLength']]
    assert int.from_bytes(n[8:12], 'little') == len(n) and lit(0) == V[0] and lit(2) == V[2]
    assert Image.open(io.BytesIO(lit(1))).getpixel((0, 0)) == (110, 120, 130)


def test_melange_garde_la_photo_et_ecarte_les_cheveux():
    n, mm = 512, 1.1; g = np.random.default_rng(0); vu = np.zeros((n, n), bool); vu[:, :200] = True; plein = np.ones((n, n), bool); plein[:20] = False; vu &= plein
    im = np.full((n, n, 3), (200., 150, 120)) + g.normal(0, 3, (n, n, 1)); im[~vu] = 0
    autre = np.full((n, n, 3), (120., 95, 80)); autre[300:360, 300:420] = (5, 5, 5)      # meche noire, et lumiere deux fois plus sombre
    L = np.log((autre / 255) ** 2.2 + .004); W = np.ones((n, n)); visage = np.ones((n, n), bool); visage[:, 460:] = False
    o, bon = r.melange(im, vu, L, W, visage, np.zeros((n, n), bool), mm, plein)
    loin = vu.copy(); loin[:, 180:] = False; loin[:40] = False
    assert np.array_equal(o[loin], im[loin]) and np.array_equal(o[~plein], im[~plein])
    assert not bon[300:360, 300:420].any() and not bon[:, 470:].any() and bon[200, 300]
    assert np.abs(o[60:, 230:] - (200, 150, 120)).max() < 12


def test_route_ouverte():
    s = (Path(r.__file__).parent / 'atelier.py').read_text(encoding='utf-8')
    assert "['api', 'remplir']" in s and "'remplissage', 'details', 'fix', 'mix')" in s and "['api', 'fix']" in s


def test_glb_vue_ajoutee_reste_lisible():
    """Une vue ajoutée doit nommer son tampon, sinon les lecteurs GLB refusent le fichier."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
    from remplir_texture import ecrit_glb, lit_glb
    j, B = lit_glb(ecrit_glb({'asset': {'version': '2.0'}, 'bufferViews': [{'target': 34963}]}, [b'abcde']))
    assert j['bufferViews'] == [{'target': 34963, 'buffer': 0, 'byteOffset': 0, 'byteLength': 5}] and B[:5] == b'abcde'
