"""Fix de topologie : meme maillage apres deplacement, couleurs, reperes d'ecran, modeles d'agrandissement."""
import json, struct, sys
from pathlib import Path
import pytest
np = pytest.importorskip('numpy'); pytest.importorskip('scipy'); pytest.importorskip('cv2'); pytest.importorskip('PIL')
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import fix_tete as f, remplir_texture as r

F = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 1], [1, 3, 2]]); V = np.array([[0, 0, 0], [.1, 0, 0], [0, .1, 0], [0, 0, .1]], float)


def glb(P):
    d = P.astype('<f4').tobytes(); n = np.tile(np.float32([0, 0, 1]), (len(P), 1)).tobytes()
    j = {'asset': {'version': '2.0'}, 'buffers': [{'byteLength': 0}], 'bufferViews': [{'buffer': 0}, {'buffer': 0}], 'accessors': [{'bufferView': i, 'componentType': 5126, 'type': 'VEC3', 'count': len(P)} for i in (0, 1)], 'meshes': [{'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1}}]}]}
    return r.ecrit_glb(j, [d, n])


def test_deplace_garde_les_points():
    P = np.concatenate([V, V[:1]]); D = np.zeros((4, 3)); D[0] = (0, 0, -.01); j, B = r.lit_glb(f.deplace(glb(P), V, D, F)); X = np.frombuffer(B, '<f4', 15).reshape(-1, 3)
    assert np.allclose(X - P, np.concatenate([D, D[:1]]), atol=1e-6) and np.allclose(j['accessors'][0]['min'], X.min(0))
    n = np.frombuffer(B, '<f4', 15, 60).reshape(-1, 3); assert np.allclose(np.linalg.norm(n, axis=1), 1, atol=1e-5)
    with pytest.raises(ValueError): f.deplace(glb(P + .5), V, D, F)


def test_blancs_ne_touchent_pas_le_vide():
    im = np.zeros((2, 2, 3), np.float32); im[0] = 128; o = f.applique_blancs(im, np.diag([1.2, 1, .8]))
    assert (o[1] == 0).all() and o[0, 0, 0] > 128 > o[0, 0, 2] and abs(o[0, 0, 1] - 128) < .01


def test_familles_distinctes():
    assert not set(f.TETE) & set(f.SPLATS) and set(f.FUSION) < set(f.SPLATS)
    assert all((a is None) != (b is None) for a, b in f.FUSION.values())


def test_tetes_mal_calees_refusees():
    f.superpose({'ecart_couleur': 13.4})
    with pytest.raises(SystemExit): f.superpose({'ecart_couleur': 55.7})


def test_modeles_aussi_dans_le_dossier_de_windows(tmp_path, monkeypatch):
    import comfy_local as c
    a, b = tmp_path / 'a', tmp_path / 'b'; a.mkdir(); (b / 'upscale_models').mkdir(parents=True); (b / 'upscale_models/4xFaceUpDAT.pth').write_bytes(b'x'); monkeypatch.setitem(c.CH, 'COMFY_MODELES', str(a)); monkeypatch.setattr(c, 'absents', lambda: [])
    monkeypatch.delenv('COMFYUI_DOWNLOAD_MODEL_BASE', raising=False); manque = lambda: next(m['manque'] for m in c.etat() if m['cle'] == 'faceup'); assert any('4xFaceUpDAT' in x for x in manque())
    monkeypatch.setenv('COMFYUI_DOWNLOAD_MODEL_BASE', str(b)); assert not any('4xFaceUpDAT' in x for x in manque())
