"""Profondeur du visage mesuree sur d'autres photos : tete de synthese aplatie, photos calculees sur la vraie."""
import sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).parents[1] / 'tete'))
import relief_photos as RP

K = np.array([[3000., 0, 1000], [0, 3000, 1000], [0, 0, 1]])


def tete(relief=1.):
    """478 reperes a 1 m ; paires symetriques, nez en avant, asymetrie vraie de 2 mm sur une joue"""
    g = np.random.default_rng(0); Q = np.zeros((478, 3)); Q[:, 0], Q[:, 1] = g.uniform(-.06, .06, 478), g.uniform(-.08, .08, 478)
    for a, b in RP.PAIRES: Q[b, :2] = Q[a, :2] * [-1, 1]
    for i, k in enumerate(RP.MILIEU): Q[k, :2] = 0, -.08 + .16 * i / 19
    Q[10, :2], Q[152, :2], Q[1, :2], Q[4, :2] = (0, -.09), (0, .09), (0, .01), (0, .005); Q[33, :2], Q[263, :2], Q[61, :2], Q[291, :2], Q[50, :2], Q[280, :2] = (-.045, -.03), (.045, -.03), (-.025, .045), (.025, .045), (-.045, .015), (.045, .015)
    x, y = Q[:, 0], Q[:, 1]; z = 5 * x ** 2 + 1.5 * y ** 2 - .028 * np.exp(-(x / .014) ** 2 - ((y - .008) / .025) ** 2) + .002 * np.exp(-((x - .04) ** 2 + (y - .02) ** 2) / .0004); Q[:, 2] = 1 + relief * z
    Q[:, :2] = Q[:, :2] / 1.; return Q


def plate(V, r):
    """meme photo de face, relief reduit : chaque point glisse sur son rayon"""
    z = 1 + (V[:, 2] - 1) * r; return V * (z / V[:, 2])[:, None]


def photo(V, tour, f=2500., l=2000, d=1.2):
    X = (V - [0, 0, 1.08]) @ RP.rot([0, np.radians(tour), 0]).T + [0, 0, d]; return {'L': X[:, :2] / X[:, 2:] * f + l / 2, 'taille': (l, l), 'f': f}


def avance(Q): return RP.saillie(Q)


@pytest.mark.parametrize('tours', [(75,), (35,), (-40, 25, 80)])
def test_visage_plat_retrouve_du_relief(tours):
    V = tete(); A = plate(V, .6); M, i = RP.essaie(A, [photo(V, t) for t in tours]); B = RP.pose_sur(A, M)
    assert abs(avance(B) - avance(V)) < .6 * abs(avance(A) - avance(V)) and all(b < a for a, b in zip(i['reste_avant'], i['reste'])) and all(b < a for a, b in i['cachees'])
    k = np.isfinite(B).all(1); assert np.allclose(B[k, :2] / B[k, 2:], A[k, :2] / A[k, 2:], atol=1e-12)                    # de face, rien ne bouge


def test_visage_juste_reste_tel_quel():
    V = tete(); M, _ = RP.essaie(V, [photo(V, 70), photo(V, -30)]); assert np.abs((M['k'] - 1) * V[M['reperes'], 2]).max() < 5e-4


def test_refuse_ce_qui_ne_mesure_rien():
    V = tete()
    with pytest.raises(ValueError, match='from the front'): RP.essaie(V, [photo(V, 4)])
    p = photo(V, 60); p['L'] = np.random.default_rng(1).uniform(500, 1500, (478, 2))
    with pytest.raises(ValueError, match='do not match'): RP.essaie(V, [p])
    W = V.copy(); W[:, 2] = np.nan
    with pytest.raises(ValueError, match='hidden'): RP.essaie(W, [photo(V, 60)])


def test_deux_photos_qui_se_contredisent_sont_refusees():
    V = tete()
    with pytest.raises(ValueError, match='disagree'): RP.essaie(V, [photo(plate(V, 2.2), 60), photo(plate(V, .1), -60)])


def test_nuage_suit_sans_dechirure():
    V = tete(); A = plate(V, .6); M, _ = RP.essaie(A, [photo(V, 70)]); g = np.linspace(-.12, .12, 60); P = np.array([[x, y, 1.] for x in g for y in g]); n = len(P)
    N = dict(P=P, s=np.full((n, 3), .001), c=np.zeros((n, 3)), o=np.ones(n), q=np.tile([1., 0, 0, 0], (n, 1))); R = RP.applique(N, A, M, K); dz = (R['P'][:, 2] - 1).reshape(60, 60)
    assert np.allclose(R['P'][:, :2] / R['P'][:, 2:], P[:, :2]) and max(np.abs(np.diff(dz, axis=k)).max() for k in (0, 1)) < .004 and np.isfinite(dz).all()


def test_la_mesure_remplace_l_estimation(tmp_path, monkeypatch):
    import fix_tete as X
    monkeypatch.setattr(X, 'profondeur_juste', lambda H, f, g: (g, 1.3)); assert X.visage_juste(tmp_path, tmp_path, 'f', 'g') == ('g', 1.3, False)
    V = tete(); A = plate(V, .6); M, _ = RP.essaie(A, [photo(V, 70)]); D = tmp_path / 'fix/profondeur_photos'; D.mkdir(parents=True); np.savez(D / 'mesure.npz', Q=A, K=K, **{k: M[k] for k in ('reperes', 'k', 'hauteur')})
    from calage_rayons import ecrire_ply
    from splats_fusion import lit
    n = len(A); f, g = tmp_path / 'a.ply', tmp_path / 'b.ply'; ecrire_ply(f, A, np.full((n, 3), .5), np.full(n, .9), np.full((n, 3), .001)); r = X.visage_juste(tmp_path, tmp_path, f, g)
    assert r == (g, None, True) and np.abs(lit(g)['P'][:, 2] - A[:, 2]).max() > .003


def test_gaussiennes_etirees_avec_la_surface():
    V = tete(); A = plate(V, .6); M, _ = RP.essaie(A, [photo(V, 70)]); g = np.linspace(-.05, .05, 40); P = np.array([[x, y, 1.] for x in g for y in g]); n = len(P); N = dict(P=P, s=np.full((n, 3), .001), c=np.zeros((n, 3)), o=np.ones(n), q=np.tile([1., 0, 0, 0], (n, 1)))
    R = RP.applique(N, A, M, K); assert R['s'].max() > .00115 and R['s'].min() > .0005 and np.allclose(np.linalg.norm(R['q'], axis=1), 1)


def carre(nez):
    """visage de profil tourne vers la gauche, vu par l'outil de decoupe : 1 peau, 0 fond"""
    m = np.zeros((400, 400), np.uint8); m[50:350, 150:300] = 1
    for y in range(180, 230): m[y, 150 - int(nez * (1 - abs(y - 205) / 25)):150] = 1
    return m


def test_contour_lu_et_bord_cache_ignore():
    u, v, o = np.array([-1., 0]), np.array([0, 1.]), np.array([200., 200.]); b = np.array([0, 0, 400, 400.]); m = carre(40); m[60:120, 0:150] = 2; C = RP.contour(m, b, u, v, o)
    lu = lambda y: C[np.abs(C[:, 0] - (y - 200)).argmin(), 1]
    assert abs(lu(205) - 90) < 4 and abs(lu(300) - 50) < 3 and np.isnan(lu(90))                                              # des cheveux devant le front : pas un bord
    assert len(RP.contour(np.zeros((400, 400), np.uint8), b, u, v, o)) == 0


def test_bord_entierement_cache_n_arrete_pas_la_mesure():
    V = tete(); Q = plate(V, .6); p = photo(V, 60); L = p['L']; a, b = L.min(0) - 200, L.max(0) + 200; m = np.full((400, 400), 2, np.uint8); e = (b - a) / 400
    i = ((L - a) / e).astype(int); m[i[:, 1].min():i[:, 1].max(), i[:, 0].min():i[:, 0].max()] = 1                              # visage colle a des cheveux de tous cotes : aucun bord lisible
    M = RP.mesure(Q, [dict(p, masque=m, boite=np.r_[a, b])]); assert not M['bords']; assert avance(RP.pose_sur(Q, M)) > avance(Q)


def test_bouche_ouverte_sur_l_autre_photo_ne_deforme_pas_les_levres():
    V = tete(); V[13, :2], V[14, :2] = (0, .045), (0, .046); V[[13, 14], 2] = V[17, 2]; O = V.copy(); bas = np.isin(np.arange(478), RP.BAS) & (V[:, 1] > .045); O[bas, 1] += .02      # machoire baissee de 2 cm, meme visage
    d = {k: RP.mesure(V, [photo(x, 60)])['d'][RP.BAS] for k, x in (('fermee', V), ('ouverte', O))}; assert np.abs(d['fermee']).max() < .02
    o = RP.OUVRE
    try: RP.OUVRE = 1e6; sans = RP.mesure(V, [photo(O, 60)])['d'][RP.BAS]
    finally: RP.OUVRE = o
    assert np.abs(d['ouverte']).mean() < .7 * np.abs(sans).mean()
