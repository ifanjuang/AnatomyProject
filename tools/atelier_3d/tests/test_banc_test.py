"""Test de ressemblance : tri des photos cachees, controle par une autre personne, bilan et planche. Sans GPU ni modele."""
import json, sys
from pathlib import Path
import numpy as np
import pytest
from PIL import Image

pytest.importorskip('cv2'); pytest.importorskip('scipy'); pytest.importorskip('plyfile')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tete'))
import banc_test as T


def note(nom, ident=None, **v):
    return dict(nom=nom, ressemblance_pct=ident, largeurs={'nez': 1.1, 'bouche': 1., 'visage': .9, 'machoire': 1.}, **v)


def test_photos_cachees_triees(tmp_path):
    F = {}
    for k, c in (('entree', 0), ('copie', 0), ('bonne', 1), ('autre', 2), ('vide', 3)):
        F[k] = tmp_path / f'{k}.png'; Image.fromarray(np.full((8, 8, 3), c * 40, np.uint8)).save(F[k])

    def lire(p):
        if p == F['vide']: raise ValueError('visage non detecte')
        return np.zeros((8, 8, 3), np.uint8) + (p == F['autre']), np.zeros((478, 2)), (8, 8)
    E, bon, non = T.tri(F['entree'], [F[k] for k in ('copie', 'bonne', 'bonne', 'autre', 'vide')], lire, lambda I, L: [.1 if I[0].any() else .7])
    assert [p.name for p, _, _ in bon] == ['bonne.png'] and bon[0][2] == .7
    assert [x['photo'] for x in non] == ['copie.png', 'bonne.png', 'autre.png', 'vide.png']
    assert 'same file' in non[0]['raison'] and 'another person' in non[2]['raison'] and 'no face' in non[3]['raison']


def test_controle_et_bilan():
    P = [dict(photo='a', tour=0., resultats=[note('A', 90., global_pct=3., relief_deg=10., contour_pct=None), note('B', None, global_pct=2., relief_deg=12.), note('X', 20., global_pct=4., relief_deg=11.)]),
         dict(photo='b', tour=.3, resultats=[note('A', 70., global_pct=5., relief_deg=20.), dict(nom='B', echec='perdu'), note('X', 25., global_pct=4., relief_deg=15.)])]
    R = T.bilan(P, ['A', 'B'], ['X'])
    assert R['A']['ressemblance_pct'] == 80 and R['A']['controle']['ressemblance_pct'] == [2, 2]
    assert R['A']['controle']['global_pct'] == [1, 2] and R['A']['controle']['relief_deg'] == [1, 2]      # plus petit = mieux
    assert R['B']['notees'] == 1 and R['B']['ressemblance_pct'] is None and R['B']['controle']['relief_deg'] == [0, 1]
    assert R['A']['contour_pct'] is None and R['A']['largeurs_pct']['nez'] == 10


def test_planche_avec_tete_non_notee(tmp_path):
    P = [dict(photo='a', tour=0., resultats=[note('A', 90., global_pct=3., relief_deg=10.), dict(nom='X', echec='perdu')], images={'temoin': np.zeros((64, 64, 3), np.uint8), 'A': np.zeros((64, 64, 3), np.uint8)})]
    T.planche(P, ['A'], ['X'], T.bilan(P, ['A'], ['X']), 'essai', tmp_path / 'p.png'); assert Image.open(tmp_path / 'p.png').size[0] >= 1180


def test_essai_complet(tmp_path, monkeypatch):
    from test_banc import deplace, detecte, ecrit_ply, nuage, temoin
    photo, hw, L = temoin(tmp_path); a, b = tmp_path / 'e.png', tmp_path / 't.png'; Image.fromarray(photo).save(b); Image.fromarray(photo[::2, ::2]).save(a)
    P, C = nuage(); ecrit_ply(tmp_path / 'x.ply', deplace(P), C)
    monkeypatch.setattr(T.B, 'temoin_reperes', lambda p, D: (L, hw)); monkeypatch.setattr(T.B, 'detecteur_mediapipe', detecte); monkeypatch.setattr(T.B, 'detecteur_fin', detecte)
    monkeypatch.setattr(T.B, 'moteur_de_rendu', lambda: (T.B.rendu_points, 'points')); monkeypatch.setattr(T.B, 'second_juge', lambda *_: None); monkeypatch.setattr(T.B, 'identite', lambda *_: None)
    monkeypatch.setattr(T.B, 'identite_locale', lambda I, L: [.8] if len(I) == 2 else [.6] * (len(I) - 1)); monkeypatch.setattr(T, 'releve', lambda p, c: [None] * len(p))
    s = T.main(dict(entree=str(a), temoins=[str(b)], tetes=[dict(nom='A', fichier=str(tmp_path / 'x.ply'))], sortie=str(tmp_path / 's')))
    x = s['photos'][0]['resultats'][0]; assert x['ressemblance_pct'] == 100 and x['global_pct'] < 10
    assert (tmp_path / 's/test.png').is_file() and 'A' in (tmp_path / 's/test.csv').read_text(encoding='utf-8') and json.loads((tmp_path / 's/resume.json').read_text(encoding='utf-8'))['bilan']['A']['notees'] == 1
    with pytest.raises(ValueError): T.main(dict(entree=str(a), temoins=[str(a)], tetes=[dict(nom='A', fichier='x')], sortie=str(tmp_path / 'v')))


def test_sens_de_lecture_departage(monkeypatch):
    """une tete lue a l'envers tombe presque juste sur les reperes : l'identite, sinon le relief, choisit le bon sens"""
    B = T.B; haut, bas = np.eye(3), np.diag([-1., -1, 1]); e = lambda g, k, R: (g, k, (R, 0, 0, k, 0, 0, 0, k, k)); E = [e(2., 0, bas), e(3., 1, haut)]; appels = []
    monkeypatch.setattr(B, 'identite_locale', lambda I, L: appels.append(1) or [.01, .6]); assert B.bon_sens(E, 0, 0, True, None)[0] is haut
    monkeypatch.setattr(B.BR, 'relief', lambda z, a, K, *_: (30., 25.) if K == 0 else (12., 9.)); assert B.bon_sens(E, 0, 0, False, (0, 0))[0] is haut
    n = len(appels); assert B.bon_sens([E[0], e(3., 1, bas)], 0, 0, True, None)[0] is bas and len(appels) == n      # deux fois le meme sens : rien a departager
    monkeypatch.setattr(B, 'identite_locale', lambda I, L: None); assert B.bon_sens(E, 0, 0, True, None)[0] is bas


def test_vue_de_la_camera_d_origine():
    """un sujet devant un decor, pose devant sa camera : revu depuis l'origine ; une tete centree sur l'origine ne l'est pas"""
    g = np.random.default_rng(0); P = np.r_[g.normal(0, .1, (500, 3)) + [0, 0, 2], g.uniform(-3, 3, (900, 3)) * [1, 1, .1] + [0, 0, 8]]; C = T.B.camera_origine(P, 200)
    assert len(C) == 5 and all(np.allclose(R, np.eye(3)) and np.allclose(t, 0) for R, t, _ in C)
    q = P @ C[0][2].T; q = q[:, :2] / q[:, 2:]; assert ((q > -20) & (q < 220)).all(1).mean() > .9
    assert T.B.camera_origine(P - [0, 0, 6], 200) == []


def test_pas_de_contour_avec_le_decor():
    R = T.B.BR; seg = np.full((200, 200), R.FOND); y, x = np.mgrid[:200, :200]; d = np.hypot(x - 100, y - 100) < 60; seg[d] = R.PEAU; v = np.ones((200, 200), bool)
    assert R.contour(d * 1., seg, 60, v) < 3 and R.contour(np.ones((200, 200)), seg, 60, v) is None


def test_peau_manquante():
    R = T.B.BR; seg = np.full((200, 200), R.FOND); seg[40:160, 40:160] = R.PEAU; a = np.ones((200, 200)); assert R.manque(a, seg, 60) == 0
    a[:, 100:] = 0; assert 45 < R.manque(a, seg, 60) < 55 and R.manque(a, np.full((200, 200), R.FOND), 60) is None


def test_faux_visage_ecarte(monkeypatch):
    """le plus grand candidat est un faux, perdu une fois regarde de face : le suivant, confirme, est garde"""
    B = T.B; vrai, faux = np.zeros((478, 3)), np.ones((478, 3)); L = [np.r_[[[0., 0]] * 478]] * 24; g = np.random.default_rng(0); A = {'P': g.normal(0, .1, (200, 3))}
    for i, x in ((33, -1), (133, -1), (362, 1), (263, 1)): L[0][i] = [x, 0]
    R = iter([faux, vrai, *[vrai] * 400]); monkeypatch.setattr(B, 'releve', lambda *a: next(R)); monkeypatch.setattr(B, 'en_relief', lambda *a: True); monkeypatch.setattr(B, 'camera_origine', lambda *a: [])
    monkeypatch.setattr(B, 'de_face', lambda A, P, *a: ([P], P is vrai)); assert B.reperes_3d(A, lambda I: L[:len(I)], lambda A, *c: (np.zeros((9, 9, 3)), 0, 0), tous=True)[0] is vrai
