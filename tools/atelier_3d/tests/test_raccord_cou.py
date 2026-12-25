"""Raccord au cou des corps generes, sur des formes simples : pas de poids ni de photo dans le depot."""
import json
import sys
from pathlib import Path

import numpy as np

T = Path(__file__).resolve().parents[1] / 'tete'
sys.path.insert(0, str(T))
import raccord_cou as rc  # noqa: E402


def tube(rayon, bas, haut, n=48, m=40, z=0.):
    """tube vertical, faces vers l'exterieur ; rayon(y)"""
    y = np.linspace(bas, haut, m); a = np.arange(n) * 2 * np.pi / n; Y, A = np.meshgrid(y, a, indexing='ij'); r = np.vectorize(rayon)(Y)
    V = np.stack([r * np.sin(A), Y, r * np.cos(A) + z], -1).reshape(-1, 3); q = np.arange(n * (m - 1)).reshape(m - 1, n); s = np.roll(q, -1, 1)
    return V, np.concatenate([np.stack([q, s, s + n], -1).reshape(-1, 3), np.stack([q, s + n, q + n], -1).reshape(-1, 3)])


def bords(F):
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); return int((np.unique(e, axis=0, return_counts=True)[1] == 1).sum())


def test_affine_sans_fente():
    V, F = tube(lambda y: .06, 0, .2, 16, 8); g = V[F][:, :, 1].mean(1) > .1
    W, G = rc.affine(V, F, g); aire = lambda P, Q: np.linalg.norm(np.cross(P[Q[:, 1]] - P[Q[:, 0]], P[Q[:, 2]] - P[Q[:, 0]]), axis=1).sum()
    e = np.sort(np.concatenate([G[:, [0, 1]], G[:, [1, 2]], G[:, [2, 0]]]), 1)
    assert len(G) > len(F) and abs(aire(W, G) - aire(V, F)) < 1e-9
    assert np.unique(e, axis=0, return_counts=True)[1].max() == 2 and bords(F) == 32 and bords(G) == 48      # seul le bord du haut, affine, a deux fois plus d'aretes
    n = np.cross(W[G[:, 1]] - W[G[:, 0]], W[G[:, 2]] - W[G[:, 0]]); assert (n * (W[G].mean(1) * [1, 0, 1])).sum(1).min() > 0


def test_corps_plus_maigre_vient_sur_la_tete_et_col_cache():
    D, FD = tube(lambda y: .06 + max(0, -y - .03) * 1.2, -.12, .1); V, F = tube(lambda y: .045 + max(0, -y - .05), -.3, .08, 32, 40); coupe = lambda P: P[:, 1]
    W, G = rc.plaque(V, F, D, rc.dehors(D, FD), coupe, np.zeros(3)); c = W[:, 1]; r = np.hypot(W[:, 0], W[:, 2])
    assert np.abs(r[(c > .009) & (c < .025)] - .056).max() < .002                    # 4 mm sous la peau de la tete, au-dessus
    assert np.allclose(np.sort(r[c < -.06]), np.sort(np.hypot(V[:, 0], V[:, 2])[V[:, 1] < -.06]))      # le bas du corps ne bouge pas
    col = rc.rentre(D, coupe, W, rc.dehors(W, G)); h = D[:, 1] >= 0; assert np.allclose(col[h], D[h])
    b = col[D[:, 1] < -.03]; sd, _, _ = rc.signed_gap(b, rc.cKDTree(W), W, rc.dehors(W, G)); assert sd.max() < 0 and b[:, 1].min() > -.03


def test_proportion_des_photos_en_pied(tmp_path):
    C = tmp_path / 'travail' / 'corps'; C.mkdir(parents=True); X = np.random.default_rng(0).normal(size=(50, 3)); V = np.array([[0, 0, 0], [0, 1.6, 0.]])
    assert rc.hauteur_photos(tmp_path, X) is None
    np.savez(C / 'morpho.npz', V=V); np.savez(C / 'commun.npz', commun_points=X, commun_taille=1.05); (C / 'cadre.json').write_text(json.dumps([40, 100]))
    assert abs(rc.hauteur_photos(tmp_path, X) - 1.68) < 1e-9
    assert rc.hauteur_photos(tmp_path, X + .01) is None                              # la tete a change : mesure perimee
    (C / 'cadre.json').write_text(json.dumps([40, 60])); assert rc.hauteur_photos(tmp_path, X) is None      # personne coupee : pas une mesure
