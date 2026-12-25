"""Raccord au cou d'un corps genere (GNM Body, Anny) avec la tete de la personne, comme le corps SAM-3D-Body (head_body/neck_join.py).

Le corps garde sa taille ; il reste droit et c'est la tete qui penche. Le cou du corps epouse celui de la tete a la
jointure, le col de la tete passe sous la peau du corps. Dessin plausible : rien n'est mesure sur la personne.
"""
import json, sys
from pathlib import Path

import numpy as np

T = Path(__file__).parent; sys.path.insert(0, str(T)); sys.path.insert(0, str(T.parents[1] / 'head_body'))
from scipy import sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from neck_join import laplacian, signed_gap, fit_body_to_head, hug_neck, oblique_cut, vertex_normals

GRIS = (168, 160, 152)


def reperes(V, yeux):
    from conversion_anny import reperes as r
    return r(V, yeux)


def soude(V, F):
    """sommets doubles (coutures) reunis : la deformation doit etre continue"""
    _, i, inv = np.unique(np.round(V, 6), axis=0, return_index=True, return_inverse=True); inv = inv.reshape(-1)
    G = inv[F]; ok = (G[:, 0] != G[:, 1]) & (G[:, 1] != G[:, 2]) & (G[:, 2] != G[:, 0]); return V[i], G, inv, ok


def dehors(V, F):
    """normales vers l'exterieur, quel que soit le sens des faces"""
    a, b, c = (V[F[:, k]] - V.mean(0) for k in range(3)); return vertex_normals(V, F) * (1 if np.einsum('ij,ij->i', a, np.cross(b, c)).sum() >= 0 else -1)


def rapport_tetes(V, tete_corps, yeux_corps, H, yeux_tete, visage):
    """taille de la tete de la personne / celle de la tete du modele de corps"""
    P = V[tete_corps]; g = [0, 1, 2, 3, 4, 7, 8]; return fit_body_to_head(reperes(P, yeux_corps)[g], reperes(H, yeux_tete)[g], P, H[visage])[0]


def affine(V, F, garde):
    """triangles gardes coupes en quatre, voisins recousus (pas de fente) : cou assez fin pour une jointure nette"""
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); cle = e[:, 0].astype(np.int64) * len(V) + e[:, 1]; n = len(F)
    coupees = np.unique(cle[np.tile(garde, 3)]); W = np.concatenate([V, (V[coupees // len(V)] + V[coupees % len(V)]) / 2])
    pos = np.searchsorted(coupees, cle); pos = np.minimum(pos, len(coupees) - 1); m = np.where(coupees[pos] == cle, len(V) + pos, -1).reshape(3, n).T; S = []
    for f, k in zip(F, m):
        a, b, c = f; ab, bc, ca = k; q = (k >= 0).sum()
        if q == 0: S.append((a, b, c))
        elif q == 3: S += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
        else:
            r = next(r for r in range(3) if (k[r] >= 0 and (q == 1 or k[(r + 1) % 3] >= 0))); a, b, c = np.roll(f, -r); ab, bc, _ = np.roll(k, -r)
            S += [(a, ab, c), (ab, b, c)] if q == 1 else [(ab, b, bc), (a, ab, bc), (a, bc, c)]
    return W, np.array(S, int)


def plaque(W, G, D, NH, coupe, centre, maille=.004):
    """autour de la jointure : maillage affine si besoin, puis pose juste sous la peau de la tete (au-dessus) ; rien ne bouge plus bas"""
    pres = lambda P: (np.abs(coupe(P)) < .03) & (np.hypot(P[:, 0] - centre[0], P[:, 2] - centre[2]) < .13); tree = cKDTree(D)
    for _ in range(3):
        g = pres(W)[G].any(1); e = np.linalg.norm(W[G[g][:, 0]] - W[G[g][:, 1]], axis=1)
        if not g.any() or np.median(e) < maille: break
        W, G = affine(W, G, g)
    for _ in range(3):
        c = coupe(W); i = np.where(pres(W))[0]; sd, n, d = signed_gap(W[i], tree, D, NH); ok = d < .03; i = i[ok]; c = c[i]
        w = np.clip((c + .012) / .012, 0, 1); W[i] += n[ok] * (w * (-.004 * np.clip(c / .008, 0, 1) - sd[ok]))[:, None]
    # bande sous la jointure : surface la plus lisse entre la peau posee sur la tete et le cou du corps (sinon un bourrelet)
    c = coupe(W); z = (np.hypot(W[:, 0] - centre[0], W[:, 2] - centre[2]) < .16) & (c < -.001) & (c > -.055); i = np.where(z)[0]
    if len(i):
        L = laplacian(G, len(W)); L = sparse.diags(1 / np.maximum(L.diagonal(), 1)) @ L; Q = (L.T @ L + .4 * L).tocsr(); f = np.where(~z)[0]; Q = Q[i]
        tenu = np.clip((-c[i] - .03) / .025, 0, 1) ** 2 * .02 + 1e-7; A = (Q[:, i] + sparse.diags(tenu)).tocsc(); W = W.copy(); W[i] = spsolve(A, tenu[:, None] * W[i] - Q[:, f] @ W[f])
    return W, G


def rentre(D, coupe, W, NW):
    """col de la tete sous la jointure : court et resserre vers l'axe du cou, donc cache dans le corps. Evase comme il
    l'est (epaules), il ressortirait devant un cou plus etroit ou plus court."""
    c = coupe(D); E = D.copy(); a = np.where(np.abs(c) < .007)[0]; ax = (D[a].min(0) + D[a].max(0)) / 2; q = D[a] - ax; th = np.arctan2(q[:, 0], q[:, 2]); ray = np.hypot(q[:, 0], q[:, 2])
    i = np.where(c < 0)[0]; p = D[i] - ax; t = np.arctan2(p[:, 0], p[:, 2]); w = np.exp(4 * (np.cos(t[:, None] - th[None]) - 1) / .05) + 1e-12; r = (w @ ray) / w.sum(1)
    prof = -c[i]; fond = .02 * (1 - np.exp(-prof / .02)); r = r * (1 - .3 * fond / .02) - .003 * np.clip(prof / .004, 0, 1); x, z = ax[0] + r * np.sin(t), ax[2] + r * np.cos(t)
    cible = np.c_[x, D[i, 1], z]; cible[:, 1] += -fond - coupe(cible); k = np.clip(prof / .01, 0, 1)[:, None]; E[i] = D[i] * (1 - k) + cible * k
    arbre = cKDTree(W)
    for _ in range(3):                                                            # encore dehors : pousse sous la peau du corps
        sd, n, _d = signed_gap(E[i], arbre, W, NW); E[i] -= n * np.maximum(sd + .004 * np.clip(prof / .01, 0, 1), 0)[:, None]
    return E


def raccorde(V, F, tete_corps, yeux_corps, H, FH, yeux_tete, visage, cou):
    """V, F : peau du corps entier (sa tete comprise). tete_corps : masque de sa tete. H, FH : tete de la personne ;
    visage, cou : indices de ses sommets. Rend le corps deforme et le col range, tous deux dans le repere debout,
    la rotation et le decalage (tete = debout @ r + t), la jointure et les deplacements."""
    B, G, inv, ok = soude(V, F); G = G[ok]; tb = np.zeros(len(B), bool); tb[inv[tete_corps]] = True
    pc, pt = reperes(V[tete_corps], yeux_corps), reperes(H, yeux_tete); garde = [0, 1, 2, 3, 4, 7, 8]                  # yeux, nez, bouche, menton, oreilles
    s, r, t, _ = fit_body_to_head(pc[garde], pt[garde], B[tb], H[visage])
    a = np.arctan2(r[1, 2], r[1, 1]); r = np.array([[1, 0, 0], [0, np.cos(a), np.sin(a)], [0, -np.sin(a), np.cos(a)]])     # corps droit : seule l'inclinaison avant-arriere
    # taille du corps gardee : hauteur calee sur les yeux, profondeur sur le cou
    D = H @ r.T; yt, yc = np.mean(yeux_tete, 0) @ r.T, np.mean(yeux_corps, 0); ymach = D[visage, 1].min(); d = yt - yc
    tranche = lambda P, y: P[np.abs(P[:, 1] - y) < .012]
    ny = ymach - .03; col = tranche(D[cou], ny); pc_ = tranche(B, ny - d[1]); pc_ = pc_[np.hypot(pc_[:, 0] - yc[0], pc_[:, 2] - np.median(B[tb][:, 2])) < .12]
    milieu = lambda P: (P[:, 2].min() + P[:, 2].max()) / 2
    if len(col) > 5 and len(pc_) > 5: d[2] = milieu(col) - milieu(pc_)
    D = D - d; NH = dehors(D, FH); ymach -= d[1]                                      # tete posee sur le corps, qui ne bouge pas
    g = cou[(np.abs(D[cou, 0]) < .015) & (np.abs(D[cou, 1] - (ymach - .012)) < .012)]; zg = D[g, 2].max() if len(g) else D[cou, 2].max(); coupe = oblique_cut(ymach, zg)
    axe = np.hypot(B[:, 0] - yc[0], B[:, 2] - D[cou, 2].mean()); W = hug_neck(B, G, D, NH, coupe, axe, passes=8, reach=.08)
    W, G = plaque(W, G, D, NH, coupe, D[cou].mean(0))
    col_ = rentre(D, coupe, W, dehors(W, G)); c = coupe(W); axe = np.hypot(W[:, 0] - yc[0], W[:, 2] - D[cou, 2].mean()); reste = ~(((c > .022) & (axe < .2)) | (c > .12))
    return dict(D=D, cH=coupe(D), V=W, F=G, N=dehors(W, G), garde=reste, coupe=c, col=col_, r=r, t=d @ r, dep_col=float(np.linalg.norm(col_ - D, axis=1).max()))


def buste_uni(V, F, rayon=.02):
    """buste du corps gris lisse comme une sous-couche : volumes generaux seulement, aucun detail"""
    B, G, inv, ok = soude(V, F); G = G[ok]; h = np.ptp(B[:, 1]); y = (B[:, 1] - B[:, 1].min()) / h
    w = np.clip((y - .43) / .03, 0, 1) * np.clip((.80 - y) / .03, 0, 1) * np.clip((.115 - np.abs(B[:, 0] - np.median(B[:, 0])) / h) / .02, 0, 1); g = w[G].max(1) > 0
    if not g.any(): return V
    e = np.median(np.linalg.norm(B[G[g][:, 0]] - B[G[g][:, 1]], axis=1)); L = laplacian(G, len(B)); L = sparse.diags(1 / np.maximum(L.diagonal(), 1)) @ L
    S = spsolve((sparse.eye(len(B)) + 4 * (rayon / e) ** 2 * L).tocsc(), B); return (B + w[:, None] * (S - B))[inv]


def facteur(tete, h, V, tete_corps, yeux_corps):
    """facteur a appliquer au corps pour que la tete ait la bonne taille : proportion des photos en pied si on l'a, sinon
    celle du modele de corps a cette taille (la vraie taille de la tete est inconnue : une tete moyenne sur un corps de
    185 cm ferait 9 tetes). Rend (facteur, vient des photos)"""
    from flame_outils import idx
    cam = next(Path(tete).glob('travail/9F-bake-uv-*'), None); hp = None
    if cam:
        pr = json.loads((cam / 'forme.json').read_text(encoding='utf-8'))['principale']; hp = hauteur_photos(tete, np.load(cam / pr / 'cam_tete.npz')['Xc'])
    H = h['V']; k = hp / np.ptp(V[:, 1]) if hp else rapport_tetes(V, tete_corps, yeux_corps, H, [H[i].mean(0) for i in h['yeux']], np.asarray(idx('face'), int))
    return float(np.clip(k, .85, 1.15)), hp is not None


def hauteur_photos(R, X, cadre=80):
    """hauteur du corps (m, a l'echelle de notre tete) mesuree sur les photos en pied par le calcul commun tete-corps
    (corps_commun.py) ; None sans photo ou la personne est presque entiere, ou si la tete a trop change depuis"""
    C = Path(R) / 'travail' / 'corps'
    try:
        if max(json.loads((C / 'cadre.json').read_text(encoding='utf-8'))) < cadre: return None
        z = np.load(C / 'commun.npz'); P = z['commun_points']
        if P.shape != X.shape or np.linalg.norm(P - X, axis=1).mean() > .006: return None      # retouche de quelques mm : la taille reste bonne
        return float(z['commun_taille']) * float(np.ptp(np.load(C / 'morpho.npz')['V'][:, 1]))
    except (OSError, KeyError, ValueError): return None


def teintes_cou(albedo, uv, P, angle, coupe, lignes=32):
    """teinte de la peau de la personne a la jointure, de la gorge (0) a la nuque (pi), gauche et droite confondues"""
    from PIL import Image
    a = np.asarray(Image.open(albedo).convert('RGB').resize((1024, 1024), Image.BOX), float); x = np.clip((uv * [1, -1] + [0, 1]) * 1023, 0, 1023).astype(int); p = a[x[:, 1], x[:, 0]]
    g = (np.abs(coupe) < .02) & (p.sum(1) > 90)
    if g.sum() < 8: return np.tile(np.array(GRIS, float), (lignes, 1))
    c = np.linspace(0, np.pi, lignes); w = np.exp(-.5 * ((c[:, None] - angle[g][None]) / .35) ** 2) + 1e-9; return (w @ p[g]) / w.sum(1, keepdims=True)


def ecrit(dossier, tete, V, F, tete_corps, yeux_corps, moteur):
    """corps.glb, corps.json et tete_col.npz pour la tete generee dans le dossier « tete ». Corps gris opaque, cou couleur peau."""
    from PIL import Image
    from cils import glb
    from conversion_anny import lire_tete
    from flame_outils import idx
    h = lire_tete(Path(tete)); H, FH = h['V'], h['F']; ix = [np.asarray(idx(n), int) for n in ('face', 'neck')]
    V = buste_uni(V, F); k, hp = facteur(tete, h, V, tete_corps, yeux_corps); V = V * k; yeux_corps = [np.asarray(y) * k for y in yeux_corps]
    R = raccorde(V, F, tete_corps, yeux_corps, H, FH, [H[i].mean(0) for i in h['yeux']], *ix)
    F = R['F']; Fg = F[R['garde'][F].all(1)]; u, inv = np.unique(Fg, return_inverse=True); Fg = inv.reshape(-1, 3); w = np.clip((R['coupe'][u] + .095) / .07, 0, 1); w = w * w * (3 - 2 * w)
    # peau autour du cou seulement : les bras et les epaules, a la meme hauteur, restent gris
    cx = R['V'][R['garde'] & (np.abs(R['coupe']) < .01)].mean(0) if (R['garde'] & (np.abs(R['coupe']) < .01)).any() else np.mean(yeux_corps, 0); w *= np.clip((.16 - np.hypot(*(R['V'][u] - cx)[:, [0, 2]].T)) / .05, 0, 1)
    uvn = np.zeros((len(H), 2)); uvn[FH.reshape(-1)] = h['UV'].reshape(-1, 2); angle = lambda P: np.abs(np.arctan2(P[:, 0] - cx[0], P[:, 2] - cx[2])); cou = np.zeros(len(H), bool); cou[np.concatenate(ix)] = True
    peau = teintes_cou(h['albedo'], uvn[cou], R['D'][cou], angle(R['D'][cou]), R['cH'][cou])[:, None]
    D = Path(dossier); D.mkdir(parents=True, exist_ok=True); im = np.full((len(peau), 256, 4), 255, np.uint8); im[..., :3] = np.rint(np.linspace(0, 1, 256)[None, :, None] * (peau - GRIS) + GRIS); Image.fromarray(im).save(D / 'gnm_rgba.png')
    for nom, c in (('gnm_n.png', (128, 128, 255)), ('gnm_mr.png', (255, 170, 0))): Image.new('RGB', (8, 8), c).save(D / nom)
    P = R['V'][u] @ R['r'] + R['t']; N = R['N'][u] @ R['r']; a, b, c = (P[Fg[:, k]] for k in range(3))
    if (np.cross(b - a, c - a) * N[Fg[:, 0]]).sum() < 0: Fg = Fg[:, ::-1]
    glb(D / 'corps.glb', P, N, np.c_[(w * 254 + .5 + .5) / 256, 1 - (angle(R['V'][u]) / np.pi * (len(peau) - 1) + .5) / len(peau)], Fg, D / 'gnm_rgba.png', D / 'gnm_n.png', D / 'gnm_mr.png', nom='corps', alpha='OPAQUE')
    np.savez(D / 'tete_col.npz', V=R['col'] @ R['r'] + R['t'])
    centre = (V.min(0) + V.max(0)) / 2 @ R['r'] + R['t']; incl = float(np.degrees(np.arctan2(R['r'][1, 2], R['r'][1, 1])))
    (D / 'corps.json').write_text(json.dumps({'moteur': moteur, 'rotation': R['r'].tolist(), 'inclinaison': incl, 'centre': centre.tolist(), 'hauteur': float(np.ptp(V[:, 1])), 'habits': {}, 'proportion': 'photos' if hp else 'modele', 'facteur': k}), encoding='utf-8')
    D = (H - R['t']) @ R['r'].T; m = reperes(H, [H[i].mean(0) for i in h['yeux']])[4]; tete_h = D[:, 1].max() - ((m - R['t']) @ R['r'].T)[1]; total = D[:, 1].max() - V[:, 1].min()      # tete debout
    print(f"proportion : {'photos en pied' if hp else 'modele de corps, pas de photo en pied'}, corps x {k:.3f} ; {100 * total:.0f} cm pour une tete de {100 * tete_h:.1f} cm, soit {total / tete_h:.2f} tetes")
    print(f"raccord : tete inclinee de {incl:.1f} deg, col de la tete de {1000 * R['dep_col']:.0f} mm")
    return R
