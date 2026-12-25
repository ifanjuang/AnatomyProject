"""Ajoute a la bibliotheque de coiffures une coiffure en cartes (Daz ou autre), exportee en OBJ. worker.

usage : coiffure_daz.py <cheveux.obj> [--tete tete_de_la_figure.obj --paires paires.txt] [--meches 8000]

La coiffure est faite de bandes de quadrilateres : chaque bande est lue rang par rang, des meches sont
tirees dans sa largeur, de la racine (bout le plus proche du crane) vers la pointe. --tete : la tete de la
figure qui porte la coiffure ; paires.txt, « sommet_tete sommet_head_model », la pose sur le crane de la
bibliotheque (SAFE-Hair usc/hairstyles/head_model.obj). Sans elles, les deux sont supposes superposes.
La couleur et la transparence des cartes ne sont pas reprises : la couleur vient des photos, comme pour les
autres coiffures. Les fichiers Daz et leur conversion restent sur le poste.
"""
import argparse, json, struct, sys
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

T = Path(__file__).parent
sys.path.insert(0, str(T)); sys.path.append(str(T.parents[1] / 'head_body'))
import coiffure
from daz_morph import place, read_mesh

PREMIER = 900001                                              # numeros reserves aux coiffures importees


def lire_quads(chemin):
    V, Q, ignores = [], [], 0
    for ligne in Path(chemin).read_text(encoding='utf-8-sig', errors='replace').splitlines():
        t = ligne.split()
        if not t: continue
        if t[0] == 'v': V.append([float(x) for x in t[1:4]])
        elif t[0] == 'f':
            i = [int(c.split('/')[0]) for c in t[1:]]; i = [k - 1 if k > 0 else len(V) + k for k in i]
            if len(i) == 4: Q.append(i)
            else: ignores += 1
    return np.array(V, float), Q, ignores


def bandes(Q):
    """grilles de sommets (rangs, colonnes) de chaque bande de quadrilateres ; les formes non rectangulaires sont sautees"""
    voisins = {}                                              # arete -> quads
    for n, q in enumerate(Q):
        for k in range(4): voisins.setdefault(frozenset((q[k], q[(k + 1) % 4])), []).append(n)
    usage = {}
    for q in Q:
        for v in q: usage[v] = usage.get(v, 0) + 1
    vus, rendus = set(), []
    # on part d'un coin (sommet d'un seul quad) : chaque quad place ensuite ses voisins sur la grille
    for n0 in sorted(range(len(Q)), key=lambda n: min(usage[v] for v in Q[n])):
        if n0 in vus: continue
        place_ = dict(zip(Q[n0], ((0, 0), (0, 1), (1, 1), (1, 0)))); vus.add(n0); pile, ile, grille_ok = [n0], 1, True
        while pile:
            q = Q[pile.pop()]
            for k in range(4):
                a, b = q[k], q[(k + 1) % 4]
                for m in voisins[frozenset((a, b))]:
                    if m in vus: continue
                    vus.add(m); pile.append(m); ile += 1
                    pas = [x - y for x, y in zip(place_[a], place_[q[(k + 3) % 4]])]      # s'eloigne du quad connu
                    r = Q[m]; ia = r.index(a); s = 1 if r[(ia + 1) % 4] == b else -1
                    for v, source in ((r[(ia - s) % 4], a), (r[(ia - 2 * s) % 4], b)):
                        p = (place_[source][0] + pas[0], place_[source][1] + pas[1])
                        if place_.setdefault(v, p) != p: grille_ok = False
        cases = {p: v for v, p in place_.items()}
        i0, j0 = (min(p[k] for p in cases) for k in (0, 1)); h, l = (max(p[k] for p in cases) - m0 + 1 for k, m0 in ((0, i0), (1, j0)))
        if grille_ok and len(cases) == len(place_) == h * l and ile == (h - 1) * (l - 1):
            rendus.append(np.array([[cases[i0 + i, j0 + j] for j in range(l)] for i in range(h)]))
    return rendus


def reechantillonne(L, n=100):
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(L, axis=0), axis=1))]
    u = np.linspace(0, s[-1], n)
    return np.stack([np.interp(u, s, L[:, k]) for k in range(3)], 1)


def meches(V, grilles, crane, total=8000):
    """meches (n, 100, 3) : dans chaque bande, des courbes reparties dans la largeur, racine cote crane"""
    arbre = cKDTree(crane); cartes = []
    for g in grilles:
        P = V[g]
        long_0, long_1 = (np.linalg.norm(np.diff(P, axis=a), axis=-1).sum(a).mean() for a in (0, 1))
        if long_1 > long_0: P = P.transpose(1, 0, 2)          # rangs le long de la meche
        if arbre.query(P[-1])[0].mean() < arbre.query(P[0])[0].mean(): P = P[::-1]
        cartes.append(np.stack([reechantillonne(P[:, k]) for k in range(P.shape[1])]))
    if not cartes: raise SystemExit('aucune carte de quadrilateres reconnue : trianguler a l’export est a eviter')
    largeur = np.array([np.linalg.norm(np.diff(c, axis=0), axis=-1).sum(0).mean() for c in cartes])
    nombre = np.maximum(np.round(total * largeur / max(largeur.sum(), 1e-9)).astype(int), 1)
    alea, sorties = np.random.default_rng(0), []
    for c, n in zip(cartes, nombre):
        u = (np.arange(n) + alea.uniform(.2, .8, n)) / n * (len(c) - 1)
        i = np.minimum(u.astype(int), len(c) - 2); w = (u - i)[:, None, None]
        sorties.append(c[i] * (1 - w) + c[i + 1] * w)
    return np.concatenate(sorties)


def ecrire_usc(chemin, P_mm):
    """format USC-HairSalon, lu par coiffure.lire_usc"""
    brut = (P_mm / 1000 + coiffure.DECALAGE).astype('<f4')
    with open(chemin, 'xb') as f:
        f.write(struct.pack('<i', len(brut)))
        for m in brut: f.write(struct.pack('<i', len(m)) + m.tobytes())


def principal(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cheveux'); ap.add_argument('--tete'); ap.add_argument('--paires'); ap.add_argument('--meches', type=int, default=8000)
    a = ap.parse_args(argv)
    modele = coiffure.USC / 'head_model.obj'
    if not modele.is_file(): sys.exit(f'bibliotheque de coiffures absente : {modele}')
    Vm, F = read_mesh(modele); crane = (Vm - coiffure.DECALAGE) * 1000
    V, Q, ignores = lire_quads(a.cheveux)
    if a.paires:
        if not a.tete: sys.exit('--paires demande --tete')
        tete = read_mesh(a.tete)[0]
        V = place(np.r_[tete, V], crane, np.loadtxt(a.paires, dtype=int, ndmin=2))[0][len(tete):]  # meme deformation pour la coiffure
    elif a.tete: sys.exit('--tete demande --paires')
    etendue = np.ptp(V, axis=0).max()
    if not 20 < etendue < 2000: sys.exit(f'echelle improbable ({etendue:.3g} mm) : donner --tete et --paires')
    grilles = bandes(Q); P = meches(V, grilles, crane, a.meches)
    ident = PREMIER
    while (coiffure.USC / f'strands{ident}.data').exists(): ident += 1
    f = coiffure.USC / f'strands{ident}.data'; ecrire_usc(f, P)
    coiffure.VIG.mkdir(exist_ok=True); index = coiffure.VIG / 'index.json'
    liste = json.loads(index.read_text()) if index.exists() else []
    index.write_text(json.dumps(sorted(liste + [coiffure.vignette(f)], key=lambda x: x['cm'])))
    print(f'OK coiffure {ident} : {len(grilles)} cartes, {len(P)} meches' + (f', {ignores} faces non quadrilateres ignorees' if ignores else ''))


if __name__ == '__main__':
    principal()
