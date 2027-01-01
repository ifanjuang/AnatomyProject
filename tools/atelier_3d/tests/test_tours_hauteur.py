import pytest, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import tours_hauteur as h


def anneau(c, r=2., n=24):
    W = np.tile(np.eye(4), (n, 1, 1))
    for M, a in zip(W, np.linspace(0, 2 * np.pi, n, endpoint=False)): f = np.array([np.sin(a), 0, np.cos(a)]); M[:3, :3] = np.stack([[np.cos(a), 0, -np.sin(a)], [0, 1, 0], f], 1); M[:3, 3] = c - r * f
    return np.linalg.inv(W)


def test_camera_levee_garde_centre_et_distance():
    c = np.array([.1, .2, .3]); V = anneau(c); assert np.allclose(h.centre(V), c)
    for d in (30, -60):
        X = h.leve(V, d); assert np.allclose(np.linalg.inv(X)[:, 1, 3], .2 - 2 * np.sin(np.radians(d))) and np.allclose((X @ np.r_[c, 1])[:, :3], [0, 0, 2])      # y vers le bas : plus haut = plus petit


def test_magenta_seulement_sur_la_personne():
    im = np.full((100, 100, 3), 90, np.uint8); a = np.zeros((100, 100)); a[20:80, 20:80] = 1; vu = np.ones((100, 100), bool); vu[:50] = False; o, p = h.peint(im, vu, a); assert tuple(o[30, 50]) == h.MAGENTA and tuple(o[70, 50]) == tuple(o[5, 50]) == (90,) * 3 and .4 < p < .6


def test_graphe():
    g = h.graphe(dict.fromkeys(('diffusion_models', 'text_encoders', 'vae', 'crossview', 'turbo'), 'x')); assert g['5']['inputs']['prompt'] == 'crossview' and g['5']['inputs']['length'] % 17 == 5 and all(v[0] in g for x in g.values() for v in x['inputs'].values() if isinstance(v, list))
    noms = dict.fromkeys(('diffusion_models', 'text_encoders', 'vae', 'crossview', 'turbo'), 'x')
    variante = h.graphe(noms, consigne='essai long', graine=17)
    assert variante['5']['inputs']['prompt'] == 'essai long'
    assert variante['7']['inputs']['noise_seed'] == 17


def test_vues_et_notes_par_hauteur(tmp_path):
    n = h.O.IMAGES - 1
    V = anneau(np.zeros(3), n=n)
    C = {i: (V[i], np.eye(3)) for i in range(0, n, 8)}
    for dossier, nombre in [('tour', n + 1), ('cv_30', n), ('cv_-30', n + 1)]:
        (tmp_path / dossier).mkdir()
        for i in range(nombre):
            (tmp_path / dossier / f'{i:03d}.png').touch()
    images, poses = h.E.vues(tmp_path, C, [30, -30], essai=True)
    assert len(images) == len(poses) == 3 * n
    assert [f.parent.name for f in images[::n]] == ['tour', 'cv_30', 'cv_-30']
    assert [int(f.stem) for f in images] == list(range(n)) * 3
    base = h.E.chemin(C, n)
    assert np.allclose(poses, np.concatenate([h.leve(base, a) for a in (0, 30, -30)]))
    _, juges = h.E.partage(len(images))
    notes = [20 + i // n for i in juges]
    assert h.E.scores(notes, juges, (0, 30, -30), len(images)) == {'0': 20, '30': 21, '-30': 22}
    (tmp_path / 'cv_-30/030.png').unlink()
    with pytest.raises(ValueError, match='cv_-30'):
        h.E.vues(tmp_path, C, [-30], essai=True)


def test_cli_essais(tmp_path, monkeypatch):
    appels = []
    monkeypatch.setattr(h.E, 'principal', lambda *args, **kw: appels.append((args, kw)))
    h.main(['entraine', str(tmp_path), 'incline', '3000', '30', '-30'])
    h.main(['entraine', str(tmp_path), 'temoin', '6000', '--depuis-brut'])
    assert appels == [
        ((tmp_path, 3000), dict(nom='incline', degres=[30, -30], depuis_brut=False)),
        ((tmp_path, 6000), dict(nom='temoin', degres=[], depuis_brut=True)),
    ]


def test_conservation_tour(tmp_path, monkeypatch):
    tour = tmp_path / 'tour'
    tour.mkdir()
    monkeypatch.setattr(h.E, 'principal', lambda S, pas: None)
    h.E.main([str(tmp_path), '--garde-tour'])
    assert tour.exists()
    h.E.main([str(tmp_path)])
    assert not tour.exists()


def test_refuse_ecrasement_brut_et_angles_doubles(tmp_path):
    with pytest.raises(ValueError, match='réservé'):
        h.entraine(tmp_path, 'BRUT', 3000, [30])
    for degres in ([0], [30, 30]):
        with pytest.raises(ValueError, match='répétée'):
            h.E.vues(tmp_path, {}, degres, essai=True)


def test_redessine_trace_les_reglages(tmp_path, monkeypatch):
    import json, comfy_local
    from PIL import Image
    from contextlib import nullcontext
    from types import SimpleNamespace
    monkeypatch.setattr(h.O, 'IMAGES', 5)
    monkeypatch.setattr(h, 'N', 8)
    monkeypatch.setattr(comfy_local, 'cherche', lambda k, nom: nom)
    monkeypatch.setattr(comfy_local, 'absents', lambda: [])
    monkeypatch.setattr(h, 'film', lambda p, images: None)
    (tmp_path / 'entree').mkdir()
    (tmp_path / 'guide_-60.mp4').touch()
    ref = tmp_path / 'cv_-30'
    ref.mkdir()
    for i in range(4):
        Image.new('RGB', (8, 8)).save(ref / f'{i:03d}.png')

    def execute(g, sortie):
        assert g['5']['inputs']['prompt'] == 'consigne de test'
        assert g['7']['inputs']['noise_seed'] == 7
        fichiers = [tmp_path / f'{i}.png' for i in range(5)]
        for f in fichiers:
            f.touch()
        return fichiers

    faux = SimpleNamespace(D=tmp_path, complete=lambda g: g, execute=execute)
    monkeypatch.setattr(comfy_local, 'Comfy', lambda options: nullcontext(faux))
    h.main(['redessine', str(tmp_path), '-60', str(ref), '--consigne', 'consigne de test', '--graine', '7'])
    fiche = json.loads((tmp_path / 'cv_-60/crossview.json').read_text(encoding='utf-8'))
    assert fiche == dict(degres=-60, consigne='consigne de test', graine=7, images=5,
                         reference='cv_-30', force=.8, etapes=8)


@pytest.mark.parametrize('cases', [('entrainer',), ('hauteurs',), ('difix',), ('hauteurs', 'difix')])
def test_le_tour_reste_pour_les_etapes_qui_le_relisent(tmp_path, monkeypatch, cases):
    import moteurs
    monkeypatch.setattr(moteurs, 'installation', lambda m: (tmp_path, Path(sys.executable)))
    monkeypatch.setattr(moteurs, 'manque_hauteurs', lambda: [])
    v = dict(seed=4, etapes=20, force=1.0, style='orb360', turbo=False, dos_auto=False, vues=16) | dict.fromkeys(cases, True)
    argv = dict((e[0], e[1]) for e in moteurs.commandes('orbite360', v, tmp_path, tmp_path))['entraînement']
    assert ('--garde-tour' in argv) == (cases != ('entrainer',))


@pytest.mark.parametrize('angle', [0, 20, -30, 90, -100, 180])
def test_une_tete_couchee_est_refusee_au_depart(angle):
    import orbite360 as o
    from facelift_tete import YEUX
    w = np.zeros((478, 2)); a = np.radians(angle); w[YEUX[1]] = 100 * np.cos(a), 100 * np.sin(a)
    assert (abs(o.penche(w)) > o.PENCHE) == (abs(angle) > 45)
