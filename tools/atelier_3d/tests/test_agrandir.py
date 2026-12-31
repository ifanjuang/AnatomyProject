"""agrandir : tuiles, raccords, couleurs tenues et graphes, sans lancer ComfyUI"""
import sys
from pathlib import Path
import numpy as np, pytest
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete')); import agrandir as A, comfy_local as C, orbite360 as O


@pytest.mark.parametrize('l,h', [(2048, 3072), (4096, 1000), (800, 600), (1234, 777), (1600, 1600)])
def test_tuiles_couvrent_tout(l, h):
    tl, th, L = A.tuiles(l, h, 1.5); m = np.zeros((h, l), int); assert tl % 32 == th % 32 == 0
    for x, y in L: m[y:y + th, x:x + tl] += 1; assert len(L) == 1 or (x + tl <= max(l, tl) and y + th <= max(h, th) and tl * th <= 1.5e6)
    assert m.min() >= 1


def test_couleur_et_formes_larges_gardees():
    b = np.full((200, 200, 3), 100, np.float32); n = b + 40; n[::2] += 6; n[1::2] -= 6; r = A.cale(n, b, 8)
    assert abs(r.mean() - 100) < .5 and np.ptp(r[100:102, 100, 0]) > 10      # derive de couleur retiree, detail fin garde


class Faux:
    """ComfyUI remplace : rend la tuile recue, plus claire"""
    def __init__(self, d): self.D = d; (d / 'entree').mkdir(); (d / 'sortie').mkdir(); self.n = 0
    def complete(self, g): return g
    def execute(self, g, s, veille=None):
        self.n += 1; f = self.D / f'sortie/{self.n}.png'
        with Image.open(self.D / 'entree' / g['4']['inputs']['image']) as im: Image.fromarray((np.asarray(im).astype(int) + 30).clip(0, 255).astype(np.uint8)).save(f)
        return [f]


def test_raccord_sans_couture(tmp_path, monkeypatch):
    monkeypatch.setattr(A, 'poids', lambda m: {'diffusion_models': 'a', 'text_encoders': 'b', 'vae': 'c', 'loras': 'd'}); y, x = np.mgrid[:900, :1300]; a = np.stack([60 + x / 13, 60 + y / 9, np.full_like(x, 90)], -1).astype(np.uint8)
    c = Faux(tmp_path); r = A.redessine(c, Image.fromarray(a), 'klein3', 2, 4096); v = np.asarray(Image.fromarray(a).resize(r.size, Image.LANCZOS), int)
    assert c.n > 1 and r.size == (2600, 1800) and np.abs(np.asarray(r, int) - v).max() <= 2 and not list((tmp_path / 'entree').iterdir())
    assert np.array_equal(np.asarray(A.redessine(c, Image.fromarray(a), 'klein3', 1, 4096, detail=0)), a)


def test_couleur_corrigee_sur_la_photo_entiere(tmp_path, monkeypatch):
    """la correction large passe (le faux modele eclaircit), en une seule fois avant les tuiles ; sans but, la couleur ne bouge pas"""
    monkeypatch.setattr(A, 'poids', lambda m: {'diffusion_models': 'a', 'text_encoders': 'b', 'vae': 'c', 'loras': 'd'}); im = Image.new('RGB', (1300, 900), (90, 90, 90)); c = Faux(tmp_path)
    A.redessine(c, im, 'klein3', 2, 4096); n = c.n; r = A.redessine(c, im, 'klein3', 2, 4096, buts=['lumiere']); assert c.n == 2 * n + 1 and abs(np.asarray(r).mean() - 120) < 1
    g = A.graphe('klein3', 'a.png', 64, 64, A.poids('klein3'), 4, 'x', 'fix'); assert '5' not in g and g['6']['inputs']['text'] == 'fix x'
    with pytest.raises(ValueError, match='consigne'): A.images([im], 'faceup', buts=['couleur'])


@pytest.mark.parametrize('m', list(A.REDESSINE))
def test_graphe_relie(m):
    g = A.graphe(m, 'a.png', 1024, 768, {d: d for d in A.REDESSINE[m]['poids']}, 4, 'green eyes'); assert all(v[0] in g for n in g.values() for v in n['inputs'].values() if isinstance(v, list))
    assert 'green eyes' in str(g['6']['inputs'])


@pytest.mark.parametrize('s', list(O.STYLES))
@pytest.mark.parametrize('turbo', [False, True])
def test_orbite_relie(s, turbo):
    noms = {d: d for d in O.STYLES[s]['modeles']} | ({'turbo': 't'} if turbo else {}); g = O.graphe({'seed': 1, 'etapes': 20, 'force': 1., 'style': s, 'texte': 'a garden'}, 'p.png', noms, 'd.png')
    assert all(v[0] in g for n in g.values() for v in n['inputs'].values() if isinstance(v, list)) and 'a garden' in g['5']['inputs']['prompt'] and g['10']['inputs']['steps'] == (4 if turbo else 20)
    assert ('last_frame' in g['5']['inputs']) == (s == 'fige') and (g['8']['inputs']['conditioning'][0] == '15') == (s == 'face_dos')


def test_etat_dit_ce_qui_manque(tmp_path, monkeypatch):
    monkeypatch.setattr(C, 'racines', lambda: [tmp_path]); monkeypatch.setattr(C, '_TROUVES', {}); monkeypatch.setattr(C, 'absents', lambda: []); E = {x['cle']: x for x in A.etat()}
    assert len(E['ideogram']['manque']) == 4 and E['seedvr2']['video'] and not E['klein3']['video']
    with pytest.raises(ValueError, match='vidéo'): A.images([], 'klein3', video=True)
