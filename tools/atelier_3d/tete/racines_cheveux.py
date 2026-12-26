"""Implantation des meches sur une tete convertie (topologie.py). Les meches de cheveux/meches.npz sont calees sur la tete au repos ; la conversion reconstruit le crane, les racines flottaient alors a cote de lui.
1. champ : chaque point suit le deplacement de la peau la plus proche ; il s'eteint en s'eloignant du crane, la silhouette calee sur la photo reste ;
2. racine : ramenee sur la surface finale, juste sous la peau, la meche suit en douceur ;
3. ce qui traverse la tete est repousse dehors ; les meches plantees hors du cuir chevelu, sur la peau du visage, sont retirees."""
import numpy as np
from scipy.spatial import cKDTree
REG = dict(champ_mm=30., fondu_mm=45., sous_mm=.6, marge_mm=1., bord_mm=6., tours=6)


def echantillons(V, f, n=400000):
    """points de surface et normales vers l'exterieur"""
    a, b, c = V[f[:, 0]], V[f[:, 1]], V[f[:, 2]]; N = np.cross(b - a, c - a); ar = np.linalg.norm(N, axis=1); g = np.random.default_rng(0); i = g.choice(len(f), n, p=ar / ar.sum()); u, v = g.random((2, n)); k = u + v > 1; u[k], v[k] = 1 - u[k], 1 - v[k]
    S = a[i] + u[:, None] * (b - a)[i] + v[:, None] * (c - a)[i]; N = (N / np.maximum(ar, 1e-15)[:, None])[i]; return S, N * (np.sign(((S - S.mean(0)) * N).sum(1).mean()) or 1)


def ecart(K, N, P):
    """distance signee (m, positive dehors), plus proche point et normale"""
    d, j = K.query(P, workers=-1); n = N[j]; s = ((P - K.data[j]) * n).sum(-1); return d * np.where(s < 0, -1, 1), K.data[j], n


def longueurs(P, seg):
    """rend a chaque segment sa longueur, de la racine a la pointe"""
    d = np.diff(P, axis=1); d = d / (np.linalg.norm(d, axis=-1, keepdims=True) + 1e-12) * seg[..., None]; return np.concatenate([P[:, :1], P[:, :1] + np.cumsum(d, 1)], 1)


def lisse(D):
    """poussee etalee le long de la meche : pas de pli ; la racine ne bouge pas"""
    for _ in range(3): Q = np.concatenate([D[:, :1], D, D[:, -1:]], 1); D = .25 * Q[:, :-2] + .5 * D + .25 * Q[:, 2:]
    D[:, 0] = 0; return D


def recale(P, A, B, F, V, f, idx, r=None):
    """P (n, m, 3) meches sur la tete A ; B la meme tete convertie (sommets FLAME) ; V, f la surface finale. Rend P, les meches gardees et les mesures"""
    r = {**REG, **(r or {})}; P = P.astype(np.float64); hors = np.zeros(len(A), bool)
    for k in ('left_eyeball', 'right_eyeball', 'neck', 'boundary'): hors[idx(k)] = True
    s = np.nonzero(~hors)[0]; T = cKDTree(A[s]); D = (B - A)[s]; S, N = echantillons(V, f); K = cKDTree(S); avant = ecart(K, N, P[:, 0])[0]
    cuir = cKDTree(A[idx('scalp')]).query(P[:, 0])[0]; pres = T.query(P[:, 0])[0]; garde = cuir - pres < r['bord_mm'] / 1000      # racine sur le cuir chevelu, ou a son bord
    P = P[garde]; seg = np.linalg.norm(np.diff(P, axis=1), axis=-1); ab = np.c_[np.zeros(len(P)), seg.cumsum(1)]
    d, j = T.query(P, k=8, workers=-1); w = 1 / (d + .003) ** 2; w /= w.sum(-1, keepdims=True); P = P + (D[j] * w[..., None]).sum(-2) * np.exp(-(d[..., 0] / (r['champ_mm'] / 1000)) ** 2)[..., None]
    _, q, n = ecart(K, N, P[:, 0]); P = P + (q - n * r['sous_mm'] / 1000 - P[:, 0])[:, None] * np.exp(-(ab / (r['fondu_mm'] / 1000)) ** 2)[..., None]
    marge = np.minimum(r['marge_mm'] / 1000, ab * .3); P = longueurs(P, seg)
    for _ in range(int(r['tours'])):      # le bas des meches longues passe sur le cou et le buste, qui peuvent manquer a la surface : on ne repousse que pres d'elle
        e, q, n = ecart(K, N, P); franc = np.abs(e) - np.abs(((P - q) * n).sum(-1)) < .15 * np.abs(e) + .0003      # au bord ou dans un pli, le cote n'est pas sur
        po = (np.where((ab > .002) & franc & (e < marge) & (e > -.025), marge - e, 0.)[..., None] * n); P = longueurs(P + lisse(po), seg)
    apres = ecart(K, N, P[:, 0])[0]; e = ecart(K, N, P[:, 1:])[0]; mm = lambda x: [round(float(v), 1) for v in np.percentile(1000 * np.abs(x), [50, 95])]
    return P, garde, dict(racines_avant_mm=mm(avant), racines_apres_mm=mm(apres), retirees_pct=round(float(100 * (~garde).mean()), 1), points_dans_la_tete_pct=round(float(100 * ((e < -.001) & (e > -.04)).mean()), 2))
