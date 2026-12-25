"""Pose le maillage MetaHuman (MHC) de l'utilisateur sur la personne convertie, sans changer sa topologie.

Gabarit : un ou plusieurs FBX exportes d'Unreal, ranges dans <racine de l'atelier>/metahuman/. Jamais dans le depot :
ce sont des fichiers Epic. Sommets, ordre, faces et UV sont rendus tels quels, seules les positions changent, pour
l'outil « From Template » de MetaHuman Creator (cocher « Match Vertices by UVs » : l'export FBX est triangule).
Sortent le corps (plus grand maillage de plus d'un metre) et la peau de la tete ; yeux, dents et cils sont laisses a
MetaHuman.
"""
from pathlib import Path

import numpy as np
from scipy import sparse
from scipy.signal import find_peaks
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree

import fbx_lire
from conversion_anny import composantes, distances, glb_statique, obj, reperes
from daz_morph import closest_on_triangles, place
from neck_join import laplacian, vertex_normals

# os MetaHuman -> os du squelette Anny (articulations qui designent le meme point dans les deux)
OS = {'head': 'head', 'neck_01': 'neck01'}
for c, a in (('l', 'L'), ('r', 'R')):
    OS |= {f'{m}_{c}': f'{n}.{a}' for m, n in (('clavicle', 'clavicle'), ('upperarm', 'upperarm01'), ('lowerarm', 'lowerarm01'), ('hand', 'wrist'), ('thigh', 'upperleg01'), ('calf', 'lowerleg01'), ('foot', 'foot'))}
    OS |= {f'{d}_{k:02d}_{c}': f'finger{i}-{k}.{a}' for i, d in enumerate(('thumb', 'index', 'middle', 'ring', 'pinky'), 1) for k in (1, 2, 3)}


def haut(p):
    """repere du FBX (cm, z en haut, face vers -y) -> atelier (m, y en haut, face vers +z)"""
    return np.asarray(p, float)[..., [0, 2, 1]] * [.01, .01, -.01]


def dossier():
    from chemins import RAC
    return Path(RAC) / 'metahuman'


def fichiers():
    d = dossier()
    return sorted(f for f in d.iterdir() if f.suffix.lower() == '.fbx') if d.is_dir() else []


def parties(g):
    """dans un FBX : {'corps' et/ou 'tete' : indices des sommets} et les deux globes (ou [] sans tete)"""
    V = haut(g['V']); comp = composantes(g['F'], len(V)); idx = [np.flatnonzero(comp == c) for c in range(comp.max() + 1)]
    idx.sort(key=len, reverse=True); ext = [np.ptp(V[i], axis=0) for i in idx]; P, reste = {}, []
    for i, e in zip(idx, ext):
        if e[1] > 1 and 'corps' not in P: P['corps'] = i
        else: reste.append(i)
    if not reste or np.ptp(V[reste[0]], axis=0)[1] < .2: return P, []
    P['tete'] = t = reste[0]; milieu = V[t].mean(0)[0]; globes = []
    for cote in (1, -1):                                   # globe : la piece interne la plus « ronde » de chaque cote
        c = [i for i in reste[1:] if (V[i].mean(0)[0] - milieu) * cote > .015 and np.ptp(V[i], axis=0).max() < .045]
        if c: globes.append(max(c, key=lambda i: np.ptp(V[i], axis=0).min()))
    if len(globes) != 2 or min(np.ptp(V[i], axis=0).min() for i in globes) < .015: raise ValueError('globes oculaires introuvables dans la tête du gabarit : exporter la tête MetaHuman complète')
    return P, globes


def caches(V, F, points):
    """sommets dont la normale bute sur le maillage a moins de 3 cm : bouche, narines, orbites"""
    N = vertex_normals(V, F)[points]; o = V[points] + 2e-4 * N; tri = V[F]; arbre = cKDTree(tri.mean(1))
    voisins = np.concatenate([arbre.query(o + t * N, k=min(24, len(F)))[1].reshape(len(o), -1) for t in (.002, .006, .012, .022)], axis=1)
    touche = np.zeros(len(o), bool)
    for a in range(0, len(o), 4000):
        T_ = tri[voisins[a:a + 4000]]; d = N[a:a + 4000, None]; e1, e2 = T_[:, :, 1] - T_[:, :, 0], T_[:, :, 2] - T_[:, :, 0]
        p = np.cross(d, e2); det = (e1 * p).sum(-1); inv = np.divide(1, det, out=np.zeros_like(det), where=np.abs(det) > 1e-14)
        s = o[a:a + 4000, None] - T_[:, :, 0]; u = (s * p).sum(-1) * inv; q = np.cross(s, e1); v = (d * q).sum(-1) * inv; t = (e2 * q).sum(-1) * inv
        touche[a:a + 4000] = ((inv != 0) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < .03)).any(1)
    return touche


def profil(V, F, x0, pas=.00025):
    """contour avant de la coupe du maillage par le plan x = x0 : hauteurs y et avancee z (nan hors maillage)"""
    t = V[F]; d = t[:, :, 0] - x0; t = t[(d > 0).any(1) & (d <= 0).any(1)]; d = t[:, :, 0] - x0
    a, b, da, db = t, t[:, [1, 2, 0]], d, d[:, [1, 2, 0]]; coupe = (da > 0) != (db > 0)
    P = (a[coupe] + (da[coupe] / (da[coupe] - db[coupe]))[:, None] * (b[coupe] - a[coupe])).reshape(-1, 2, 3)
    y = np.arange(P[:, :, 1].min(), P[:, :, 1].max(), pas); z = np.full(len(y), -np.inf)
    for p, q in P:
        if p[1] > q[1]: p, q = q, p
        i, j = np.searchsorted(y, (p[1], q[1]))
        if j > i: np.maximum.at(z, np.arange(i, j), p[2] + (y[i:j] - p[1]) / (q[1] - p[1]) * (q[2] - p[2]))
    return y, np.where(np.isfinite(z), z, np.nan)


def levres(V, F, nez):
    """onze reperes de la bouche : ligne de contact (commissures, quarts, milieu) puis sommets des deux levres
    (quart, milieu, quart). nez : le bout du nez."""
    x0 = nez[0] + 1.3e-4; y, z = profil(V, F, x0); zone = (y > nez[1] - .06) & (y < nez[1] - .008)
    y, z = y[zone][::-1], z[zone][::-1]                    # du nez vers le menton
    bosses = find_peaks(np.nan_to_num(z, nan=-1), prominence=.0004)[0]
    if len(bosses) < 2: raise ValueError('lèvres introuvables : bouche fermée attendue')
    h, b = bosses[:2]; c = h + int(np.nanargmin(z[h:b])); yh, yc, yb = y[h], y[c], y[b]

    def creux(x, attendu):                                  # la ligne de contact dans la coupe en x
        y_, z_ = profil(V, F, x); zone = np.abs(y_ - attendu) < .006; y_, z_ = y_[zone], np.nan_to_num(z_[zone], nan=-1)
        i, pr = find_peaks(-z_, prominence=.0004)
        return (y_[i[np.argmin(np.abs(y_[i] - attendu))]], True) if len(i) else (attendu, False)

    coins = []
    for sens in (1, -1):
        attendu, bout = yc, .012
        for k in range(1, 20):
            v, vu = creux(x0 + sens * .002 * k, attendu)
            if not vu: break
            attendu, bout = v, .002 * k
        coins.append(bout)
    demi = min(coins)

    def point(x, hauteur):                                  # la levre la plus en avant : pas le fond de la fente
        y_, z_ = profil(V, F, x); return [x, hauteur, np.nanmax(z_[np.abs(y_ - hauteur) < .0025])]

    contact = []
    for f in (-1, -.5, 0, .5, 1):
        attendu = yc
        for k in range(1, int(abs(f) * demi / .002) + 1): attendu = creux(x0 + np.sign(f) * .002 * k, attendu)[0]
        contact.append(point(x0 + f * demi, attendu))
    bords = []
    for sommet in (yh, yb):
        for f in (-.5, 0, .5):
            y_, z_ = profil(V, F, x0 + f * demi); zone = np.abs(y_ - sommet) < .004; bords.append(point(x0 + f * demi, y_[zone][np.nanargmax(z_[zone])]))
    return np.array(contact + bords)


def pose(g, cible):
    """g : FBX lu. cible : V, F (peau), yeux (centre et rayon, gauche puis droit), articulations {nom Anny : position}.
    Rend {partie : (sommets, triangles, UV par coin, mesures)} dans le repere de l'atelier."""
    P, globes = parties(g)
    if not P: raise ValueError('ni corps ni tête reconnus dans le gabarit')
    V = haut(g['V']); F = g['F']
    if (np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]) * (V[F].mean(1) - V.mean(0))).sum(1).mean() < 0: F = F[:, ::-1]; UV = g['UV'][:, ::-1]
    else: UV = g['UV']
    garde = np.zeros(len(V), bool); garde[np.concatenate(list(P.values()))] = True
    num = np.full(len(V), -1); num[garde] = np.arange(garde.sum()); faces = garde[F].all(1)
    W, F_, UV = V[garde], num[F[faces]], UV[faces]
    W, soude = np.unique(np.round(W, 6), axis=0, return_inverse=True); soude = soude.ravel(); Fs = soude[F_]   # le raccord du cou reste ferme
    tete = np.zeros(len(W), bool); oeil = np.zeros(len(W), bool); source, but = [], []; yt = []; bouches = None
    if 'tete' in P:
        tete[soude[num[P['tete']]]] = True; yt = [V[i].mean(0) for i in globes]
        source.append(reperes(W[tete], yt)); c, ct = cible['V'], [y for y, _ in cible['yeux']]
        haut_c = (np.abs(c[:, 0] - (ct[0][0] + ct[1][0]) / 2) < .13) & (c[:, 1] > (ct[0][1] + ct[1][1]) / 2 - .2)
        but.append(reperes(c[haut_c], ct))
        bouches = levres(W, Fs[tete[Fs].all(1)], source[-1][2]), levres(c, cible['F'], but[-1][2])
        for liste, b in zip((source, but), bouches):       # le repere unique « bouche » laisse la place aux levres
            liste[-1] = np.r_[np.delete(liste[-1], 3, axis=0), b]
    J = g['articulations']; communs = [n for n, a in OS.items() if n in J and a in cible['articulations']]
    if 'corps' in P:
        if len(communs) < 8: raise ValueError('squelette MetaHuman introuvable dans le gabarit (exporter le maillage squelettique)')
        source.append(haut([J[n] for n in communs])); but.append(np.array([cible['articulations'][OS[n]] for n in communs]))
    pts = (np.concatenate(source), np.concatenate(but))
    avant = place(W, cible['V'], points=pts)[0]                                    # deformation douce : garde les details
    colle = place(W, cible['V'], faces=(Fs, cible['F']), points=pts)[0]
    fiable = distances(colle, cible['V'], cible['F']) < .006
    poids = np.where(tete, 1., 1e4); D = colle - avant
    if tete.any():
        i = np.flatnonzero(tete); fiable[i] &= ~caches(avant, Fs, i)
        for o, (oc, rc), globe in zip(yt, cible['yeux'], globes):          # orbites : deplacees en bloc avec l'oeil
            r = np.median(np.linalg.norm(V[globe] - o, axis=1)); o_avant = V[globe].mean(0)
            pres = tete & (np.linalg.norm(W - o_avant, axis=1) < 1.35 * r)
            D[pres] = oc + rc / r * (W[pres] - o) - avant[pres]; oeil |= pres
        poids[oeil] = 100
    poids[tete & ~fiable & ~oeil] = 1e-6
    if bouches:                                             # chaque levre ne se pose que sur sa levre
        contact = [b[:5][np.argsort(b[:5, 0])] for b in bouches]; demi = np.ptp(contact[0][:, 0]) / 2; m_ = contact[0][2]
        zone = tete & (np.abs(W[:, 0] - m_[0]) < demi + .006) & (np.abs(W[:, 1] - m_[1]) < .019) & (W[:, 2] > m_[2] - .03)
        au_dessus = lambda p, c: p[:, 1] > np.interp(p[:, 0], c[:, 0], c[:, 1])
        centres = cible['V'][cible['F']].mean(1); dedans = caches(avant, Fs, np.flatnonzero(zone)); i = np.flatnonzero(zone)
        poids[i] = 1e-6
        for cote in (True, False):
            v = i[~dedans & (au_dessus(W[i], contact[0]) == cote)]; f = cible['F'][au_dessus(centres, contact[1]) == cote]
            if not len(v) or not len(f): continue
            tri = cible['V'][f]; pres = cKDTree(tri.mean(1)).query(avant[v], k=min(24, len(f)))[1].reshape(len(v), -1)
            bary, d = closest_on_triangles(avant[v][:, None], tri[pres]); k = d.argmin(1); r_ = np.arange(len(v))
            but_ = (bary[r_, k][:, :, None] * tri[pres[r_, k]]).sum(1); ok = d[r_, k] < .004
            D[v[ok]] = but_[ok] - avant[v[ok]]; poids[v[ok]] = 1.
    A = (sparse.diags(poids) + laplacian(Fs, len(W))).tocsc(); res = avant + splu(A).solve(poids[:, None] * D)
    res = res[soude]; R = {}
    for nom, ids in P.items():
        v = num[ids]; v.sort(); n2 = np.full(len(res), -1); n2[v] = np.arange(len(v)); f = np.isin(F_, v).all(1)
        d = distances(res[v], cible['V'], cible['F']) * 1000
        R[nom] = (res[v], n2[F_[f]], UV[f], {'sommets': len(v), 'ecart_median_mm': round(float(np.median(d)), 2), 'ecart_95_mm': round(float(np.quantile(d, .95)), 2)})
    return R


def exporte(cible, sortie, sources=None):
    """ecrit mhc_<partie>.glb et .obj dans `sortie` ; rend les mesures"""
    S = Path(sortie); S.mkdir(parents=True, exist_ok=True); mesures = {}
    for f in S.glob('mhc_*'): f.unlink()
    for chemin in (fichiers() if sources is None else sources):
        for nom, (V, F, UV, m) in pose(fbx_lire.lire(chemin), cible).items():
            if nom in mesures and mesures[nom]['sommets'] >= m['sommets']: continue      # plusieurs FBX : le plus detaille
            obj(S / f'mhc_{nom}.obj', V, F, UV); glb_statique(S / f'mhc_{nom}.glb', V, F, UV, nom); mesures[nom] = m | {'gabarit': Path(chemin).name}
    if not mesures: raise ValueError(f'aucun gabarit MetaHuman (.fbx) dans {dossier()}')
    return mesures
