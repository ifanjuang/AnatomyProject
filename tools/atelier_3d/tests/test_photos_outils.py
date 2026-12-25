"""photos : versions, tailles et essai de focale ; graphes ComfyUI sans lancer ComfyUI"""
import json, sys
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); import comfy_local as C, photos_outils as P


def test_version_garde_son_origine(tmp_path):
    o = tmp_path / 'a.jpg'; o.write_bytes(b'x'); f = P.nom_version(tmp_path, o, True, 'kandinsky'); f.parent.mkdir(); f.write_bytes(b'y')
    assert P.version(o)['origine'] == o.as_posix() and not P.version(o)['sans_fond']
    (f.parent / 'index.json').write_text(json.dumps({f.name: {'origine': o.as_posix(), 'sans_fond': True, 'agrandie': 'kandinsky'}}), encoding='utf-8'); assert P.version(f) == {'origine': o.as_posix(), 'sans_fond': True, 'agrandie': 'kandinsky'}
    assert P.nom_version(tmp_path, tmp_path / 'b/a.jpg', True, 'kandinsky') != f


def test_tailles_et_focale():
    assert C.taille(1000, 500, 2, 4096) == (2000, 1000) and C.taille(3000, 1000, 4, 4096)[0] == 4096 and C.taille(5000, 1000, 2, 4096) == (5000, 1000)
    assert P.en_px(43.27, 300, 400) == pytest.approx(500)


@pytest.mark.parametrize('m', list(C.MODELES))
def test_graphe_relie(m):
    g = C.graphe(m, 'a.png', 800, 600, 2); assert g['6']['class_type'] == 'SaveImage' and g['5']['inputs']['width'] == 800
    assert all(v[0] in g for n in g.values() for v in n['inputs'].values() if isinstance(v, list))
