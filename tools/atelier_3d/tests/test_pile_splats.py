"""pile de calques de splats, sans carte graphique : meme vue simulee que test_fusion.py"""
import sys
from pathlib import Path
import numpy as np, pytest
sys.path.insert(0, str(Path(__file__).parent)); from test_fusion import K, N_, F, nuage, vue
import splats_pile as P


def scene():
    y, x = np.mgrid[:N_, :N_]; lab = np.full((N_, N_), P.AVANT.index('cheek')); lab[np.hypot(x - 100, y - 100) < 25] = P.AVANT.index('nose'); lab[y < 40] = P.AVANT.index('hair'); lab = lab + 100 * (x >= 100)      # photo : la gauche de la personne est a droite
    R = np.array([[1., 0, 0], [0, -1, 0], [0, 0, -1]]); return {'lab': lab, 'bord': 90. - np.maximum(np.abs(x - 100), np.abs(y - 100)), 'poids': None, 'K': K, 'vue': vue, 'px_mm': .8, 'o': np.array([0, 0, .5]), 'R': R, 'rep': {'plan': -.03, 'haut': .1, 'bas': -.05, 'cou': -.1, 'fin': -.16, 'oreilles': [np.array([.07, 0, -.03]), np.array([-.07, 0, -.03])], 'rayon': .036}}


def met(B, V, zones, **c): return P.pose_calque(B, V, {'zones': zones, 'raccord_mm': 4, **c}, scene())


def couleur(N, x, y): d = np.hypot(N['P'][:, 0] / N['P'][:, 2] * 400 + 100 - x, N['P'][:, 1] / N['P'][:, 2] * 400 + 100 - y) < 4; return np.average(N['c'][d, 0], weights=N['o'][d])


def test_un_calque_ne_prend_que_ses_zones():
    N, _ = met(nuage(0, .4), nuage(0, .5), ['hf:nose:L', 'hf:nose:R']); assert np.isclose(couleur(N, 100, 100), .5) and np.isclose(couleur(N, 160, 120), .4)
    N, _ = met(nuage(0, .4), nuage(0, .5), ['hf:nose:L']); assert np.isclose(couleur(N, 112, 100), .5) and abs(couleur(N, 78, 100) - .4) < .002      # sans deteindre plus loin que le raccord


def test_le_calque_du_dessus_gagne():
    Z = [f'hf:{n}:{c}' for n in ('nose', 'cheek') for c in 'LR']; N, _ = met(nuage(0, .4), nuage(0, .5), Z); N, _ = met(N, nuage(0, .45), Z[:2]); assert np.isclose(couleur(N, 100, 100), .45) and np.isclose(couleur(N, 160, 120), .5)


def test_un_relief_etire_est_ramene_a_la_base_et_rejoint_le_bord():
    """un moteur qui double la profondeur ne fait pas un nez deux fois trop long"""
    N, st = met(nuage(.02, .4), nuage(.04, .5), ['hf:nose:L', 'hf:nose:R']); z = N['P'][(np.hypot(*N['P'][:, :2].T) < .004) & (N['c'][:, 0] > .45), 2]
    assert .4 < st['amplitude'] < .7 and abs(z.mean() - .48) < .004


def test_arriere_coupe_dans_l_espace():
    S = scene(); X = np.array([[.05, .02, -.1], [-.05, .02, -.1], [.05, .16, -.1], [.05, .02, .05], [.05, -.13, -.1]]); w = lambda *z: P.poids_arriere(X, z, S['rep'], .008).round(2).tolist()
    assert w('hb:back of head:L') == [1, 0, 0, 0, 0] and w('hb:crown:L') == [0, 0, 1, 0, 0] and w('bb:neck:L') == [0, 0, 0, 0, 1]
    assert w(*[z for z in P.TOUT if z[1] == 'b']) == [1, 1, 1, 0, 1]      # aucune couture entre zones voisines


def test_demande_verifiee():
    assert P.verifie([{'zones': ['hf:nose:L', 'hf:tail:L', 'hf:nose:L'], 'raccord_mm': 99}])[0] == {'zones': ['hf:nose:L'], 'raccord_mm': 40, 'mode': 'remplacer', 'relief': 100, 'couleur': 100}
    for L in ([], [{'zones': []}], [{'zones': ['bf:chest:L']}], None):
        with pytest.raises(ValueError): P.verifie(L)
    assert len(P.TOUT) == 34


def test_etirement_et_inclinaison_lus_separement():
    """profondeur doublee et demie, penchee : les deux sont retrouves, un visage sans rapport est refuse par le reste"""
    y, x = np.mgrid[:200, :200] / 200; G = .5 - .03 * np.exp(-((x - .5) ** 2 + (y - .5) ** 2) / .02) + .02 * (x - .5) ** 2; q = np.ones(G.shape, bool)
    e, plan, garde, reste = F.etirement(2.5 * G + .1 * x - .2 * y, G, q); assert abs(e - 2.5) < .01 and np.allclose(plan[:2], [.1, -.2], atol=.01) and garde > .5 and reste / e < .001
    assert F.etirement(G, G, np.zeros(G.shape, bool)) is None
