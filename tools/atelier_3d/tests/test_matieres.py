"""Matieres (cartes generees, par defaut ou fournies, melangees) et carte d'eau."""
import base64, io, sys
from pathlib import Path
import numpy as np, pytest
from PIL import Image
T = Path(__file__).resolve().parents[1] / 'tete'; sys.path.insert(0, str(T))
import eau, matieres as m


def png(a): b = io.BytesIO(); Image.fromarray(a).save(b, 'PNG'); return b.getvalue()


def test_reglages_verifies():
    v = m.valide({'cils.couleur': {'src': 'defaut', 'op': 9, 'teinte': '#ABCDEF'}, 'peau.normal': {'src': '../x', 'op': float('nan')}, 'nez.couleur': {}, 'yeux.normal': {}, 'peau.sss': 3})
    assert v == {'cils.couleur': {'src': 'defaut', 'op': 1., 'teinte': '#abcdef'}, 'peau.normal': {'src': 'genere', 'op': 1.}} and m.valide(None) == {}


def test_image_fournie(tmp_path):
    u = lambda a: 'data:image/png;base64,' + base64.b64encode(png(a)).decode()
    f = m.garder_image(tmp_path, 'peau.normal', u(np.full((32, 32, 3), 128, np.uint8))); assert m.presentes(tmp_path) == {'peau.normal': f}
    for c, a in (('peau.normal', np.zeros((8, 16, 3), np.uint8)), ('../x.couleur', np.zeros((8, 8, 3), np.uint8)), ('yeux.normal', np.zeros((8, 8, 3), np.uint8))):
        with pytest.raises(ValueError): m.garder_image(tmp_path, c, u(a))
    with pytest.raises(ValueError): m.garder_image(tmp_path, 'peau.sss', 'texte')


def test_melange(tmp_path):
    g = np.full((8, 8), 200, np.uint8); f = lambda **v: m.melange(g, 'peau.roughness', {'src': 'genere', 'op': 1., **v}, tmp_path)
    assert (f() == 200).all() and (f(src='defaut') == 128).all() and abs(int(f(op=.5)[0, 0]) - 164) <= 1
    n = m.melange(np.full((4, 4, 3), (200, 128, 200), np.uint8), 'peau.normal', {'src': 'defaut', 'op': 1.}, tmp_path); assert np.abs(n.astype(int) - (128, 128, 255)).max() <= 1
    c = m.melange(np.zeros((4, 4, 3), np.uint8), 'cils.couleur', {'src': 'defaut', 'op': 1., 'teinte': '#804020'}, tmp_path); assert np.abs(c.astype(int) - (128, 64, 32)).max() <= 1


def test_glb_garde_alpha_et_iris(tmp_path):
    im = np.zeros((64, 64, 4), np.uint8); im[..., :3] = 90; im[..., 3] = 77; g = {'materials': [{'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}}}], 'textures': [{'source': 0}], 'images': [{'bufferView': 0}]}
    vw = [png(im)]; m.images_glb('cils', g, vw, m.valide({'cils.couleur': {'src': 'defaut', 'teinte': '#ff0000'}}), tmp_path); a = np.array(Image.open(io.BytesIO(vw[0]))); assert (a[..., 3] == 77).all() and (a[..., 0] == 255).all() and a[..., 1].max() == 0
    (tmp_path / 'cils').mkdir(); fond = im[..., :3].copy(); Image.fromarray(fond).save(tmp_path / 'cils/coin_fond.png'); im[20:44, 20:44, :3] = 10; vw = [png(im)]
    m.images_glb('coin', g, vw, m.valide({'yeux.couleur': {'src': 'defaut', 'teinte': '#ffffff'}}), tmp_path); a = np.array(Image.open(io.BytesIO(vw[0]))); assert a[32, 32, 0] < 14 and a[2, 2, 0] == 255


def test_memes_valeurs_dans_la_page():
    s = (T / 'matieres.js').read_text(encoding='utf-8')
    for k, v in m.DEFAUT.items(): assert f"'{k}': " + (f"'{v}'" if isinstance(v, str) else f'{v:g}'.lstrip('0')) in s


def test_eau(tmp_path):
    a = np.asarray(Image.open(eau.fabrique(tmp_path / 'e.png'))).astype(float); assert a.shape == (1024, 1024, 3) and .01 < a[..., 0].mean() / 255 < .2 and a[..., 1].max() > 200
    for x in (a, a.transpose(1, 0, 2)): assert np.abs(x[0] - x[-1])[..., :2].mean() < 2.5 * np.abs(x[500] - x[501])[..., :2].mean() + 1      # se repete sans couture


def test_dosage(tmp_path):
    a = np.full((4, 4, 3), (200, 120, 90), np.uint8); assert m.dose_couleur(a, None) is a and m.dose_couleur(a, {'src': 'genere', 'op': 1.}) is a
    v = m.valide({'peau.couleur': {'sat': 0}, 'peau.sss': {'int': 9, 'gam': 0}})
    g = m.dose_couleur(a, v['peau.couleur'])[0, 0].astype(int); assert np.ptp(g) <= 1 and v['peau.sss']['int'] == 2 and v['peau.sss']['gam'] == .3
    assert m.dose_couleur(a, {'int': 1.5}).mean() > a.mean() > m.dose_couleur(a, {'int': .5}).mean() and m.dose_couleur(a, {'gam': 2.}).mean() > a.mean()
    gris = np.full((4, 4, 3), 130, np.uint8); assert np.abs(m.dose_couleur(gris, {'int': .5}, True).astype(int) - 130).max() <= 1      # la sous-couche du corps ne change pas
    r = m.melange(np.full((4, 4), 100, np.uint8), 'peau.roughness', {'src': 'genere', 'op': 1., 'int': 1.5}, tmp_path); assert abs(int(r[0, 0]) - 150) <= 1
