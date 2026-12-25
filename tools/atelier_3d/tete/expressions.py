"""Expressions du visage pour le studio : curseurs (sourire, cligner...) et expression de chaque photo. worker.
usage : expressions.py <dossier tete>   -> <tete>/studio/expressions.json + .bin
Curseur : quelques reperes (paupieres, levres, sourcils) recoivent un deplacement, le modele GNM trouve la forme naturelle qui les suit.
Photo : difference entre la tete avec l'expression de la photo et la tete au repos. Cils, sourcils et bord des paupieres suivent la peau ; les globes ne bougent pas."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, struct, numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
from scipy.interpolate import PchipInterpolator
T = Path(__file__).parent; sys.path.insert(0, str(T))
VERSION = 14
SD = {'droit': [70, 63, 105, 66, 107, 55, 65, 52, 53, 46], 'gauche': [300, 293, 334, 296, 336, 285, 295, 282, 283, 276]}
HAUT = {'droit': [173, 157, 158, 159, 160, 161, 246], 'gauche': [398, 384, 385, 386, 387, 388, 466]}
BAS = {'droit': [155, 154, 153, 145, 144, 163, 7], 'gauche': [382, 381, 380, 374, 373, 390, 249]}
COIN_O = {'droit': [33, 133], 'gauche': [263, 362]}
L_HAUT, L_BAS = [0, 37, 267, 39, 269, 40, 270, 13, 82, 312, 81, 311, 80, 310], [14, 17, 84, 314, 87, 317, 178, 402, 181, 405, 91, 321, 88, 318]
COINS = {'droit': [61, 78, 146, 185, 95, 191], 'gauche': [291, 308, 375, 409, 324, 415]}; NEZ = [168, 6, 197, 195, 5, 4, 2, 98, 327, 129, 358]


class Morphs(list):
    """liste des morphs ; garde pour chacun les coefficients GNM qui l'ont produit (export OpenXR, openxr.py)"""
    def __init__(s): super().__init__(); s.pile, s.gnm = [], {}
    def append(s, m):
        if s.pile: s.gnm[m[0]] = sum(s.pile); s.pile = []
        super().append(m)


def lire_glb(p):
    b = p.read_bytes(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20 + n]); B = b[28 + n:]
    def acc(i): a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]; return np.frombuffer(B, np.float32, a['count'] * 3, v.get('byteOffset', 0)).reshape(-1, 3).astype(np.float64)
    at = j['meshes'][0]['primitives'][0]['attributes']; return acc(at['POSITION']), acc(at['NORMAL'])


def bases(V, raw_gnm):
    """derivee des sommets FLAME par composante d'expression GNM, dans le repere de la tete V (metres)"""
    from gnm_flame import convertir, CORR
    from flame_outils import idx
    import chemins
    z = np.load(chemins.CH.get('GNM_POIDS', (RAC + '/models/gnm/v4_0/gnm_head.npz'))); noms = z['expression_names']; B = z['expression_basis'].astype(np.float64); C = dict(np.load(CORR)); N = np.load(raw_gnm)['neutre'].astype(np.float64); F0 = convertir(N, C); f = idx('face')
    a, b = F0[f], V[f]; ca, cb = a.mean(0), b.mean(0); U, D, Vt = np.linalg.svd((a - ca).T @ (b - cb)); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); M = (D * np.diag(E)).sum() / ((a - ca) ** 2).sum() * (U @ E @ Vt)
    q = [i for i, n in enumerate(noms) if n.startswith(('left_eye', 'right_eye', 'lower_face'))]; _r['noms'] = [str(x) for x in noms]; J = np.stack([(convertir(N + B[i], C) - F0) @ M for i in q]); return J, np.array([str(noms[i]) for i in q]), interieur(z, N, B, q, (ca, M, cb), np.load(raw_gnm)['expression'])


def interieur(z, N, B, q, pose, expression):
    """dents, gencives, langue et fond de bouche de GNM, dans le repere de la tete. Teintes generiques : rien ne vient des photos"""
    n = list(z['vertex_group_names']); G = z['vertex_groups']; g = lambda k: G[n.index(k)] > .5; tri = z['triangles']; sock, dents, gen, lang = g('mouth_sock'), g('teeth'), g('gums'), g('tongue'); u = (sock | dents | gen | lang) & ~g('skin_exterior')
    t = tri[u[tri].all(1)]; ids = np.unique(t); T_ = np.searchsorted(ids, t); ca, M, cb = pose; P = (N[ids] - ca) @ M + cb; mat = np.where(dents[ids], 0, np.where(gen[ids], 1, np.where(lang[ids], 2, 3)))
    k = tri[(N[tri].mean(1)[:, 2] > N[:, 2].max() - .008)]; sens = np.sign(np.cross(N[k[:, 1]] - N[k[:, 0]], N[k[:, 2]] - N[k[:, 0]])[:, 2].sum())      # bout du nez : la face exterieure regarde vers l'avant
    return dict(sens=sens, P=P, F=T_, mat=mat, J=B[np.ix_(q, ids)] @ M, photos=np.einsum('pk,kvc->pvc', expression, B[:, ids]) @ M)


def ecrire_bouche(st, b, z_levre):
    from PIL import Image
    from cils import glb
    cul = np.array([[226, 214, 196], [176, 92, 88], [178, 88, 86], [112, 42, 40]], float); f = np.linspace(1, .1, 64); im = np.repeat(np.repeat((cul[:, None] * f[None, :, None]), 16, 0), 1, 1); Image.fromarray(np.dstack([im, np.full(im.shape[:2], 255.)]).astype(np.uint8)).save(st / 'bouche_rgba.png')
    Image.new('RGB', (8, 8), (128, 128, 255)).save(st / 'bouche_n.png'); Image.new('RGB', (8, 8), (255, 90, 0)).save(st / 'bouche_mr.png')
    P, F = b['P'], b['F']; t = P[F]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = sum(np.stack([np.bincount(F[:, k], fn[:, c], len(P)) for c in range(3)], 1) for k in range(3)); N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    N *= b['sens']
    prof = np.clip((z_levre - .004 - P[:, 2]) / .035, 0, 1); prof = np.where(b['mat'] == 3, np.maximum(prof, .45), prof); U = np.stack([.02 + .96 * prof, 1 - (b['mat'] + .5) / 4], 1); glb(st / 'bouche.glb', P, N, U, F, st / 'bouche_rgba.png', st / 'bouche_n.png', st / 'bouche_mr.png', nom='bouche')


M_HAUT, M_BAS = [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308], [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308]
_r = {}
def rabats(V):
    """FLAME s'arrete derriere les levres sur un trou ; les rangs entre ce trou et le bord des levres : (sommets, levre du haut ?, distance au bord en m)"""
    from flame_outils import F, ROW, reperes
    from scipy.sparse import csr_matrix
    from scipy.sparse.csgraph import dijkstra
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); A = csr_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (len(V), len(V))); c = A.tocoo(); b = np.unique(c.row[c.data == 1]); b = b[(np.abs(V[b, 0]) < .035) & (V[b, 2] > -.03) & (V[b, 1] > V[:, 1].max() - .25)]; A = (A > 0).astype(float)
    L_ = csr_matrix((np.linalg.norm(V[c.row] - V[c.col], axis=1), (c.row, c.col)), A.shape); t = cKDTree(V); su, sl = (dijkstra(L_, indices=np.unique(t.query(reperes(V, k))[1]), min_only=True) for k in ([0, 37, 267, 39, 269, 40, 270], [17, 84, 314, 181, 405, 91, 321]))
    ar = np.concatenate([reperes(V, M_HAUT), reperes(V, M_BAS)]); lig = np.concatenate([np.linspace(ar[i], ar[i + 1], 12) for i in range(len(ar) - 1) if i != len(M_HAUT) - 1]); barriere = cKDTree(lig).query(V)[0] < .0016; vu = np.zeros(len(V), bool); vu[b] = True
    for _ in range(9): n = np.asarray(A[vu].sum(0)).ravel() > 0; vu |= n & ~barriere & (V[:, 2] < np.interp(V[:, 0], np.sort(ar[:, 0]), ar[np.argsort(ar[:, 0]), 2]) + .0005)
    i = np.where(vu)[0]; dl_ = cKDTree(lig).query(V)[0]; j = np.where((dl_ < .006) & ~vu & (np.abs(V[:, 0]) < .03))[0]; return i, su[i] <= sl[i], dl_[i], j, su[j] <= sl[j]


def lisser_bord(V, D):
    """les rabats suivent leur levre ; quand la bouche s'ouvre, ils passent derriere elle au lieu de pendre dans l'ouverture"""
    from flame_outils import reperes
    if 'i' not in _r:                                                    # meme maillage pour tous : tri fait une fois, sur la tete neutre
        from gnm_flame import CORR
        from studio_serveur import repere
        n = np.load(CORR)['neutre'].astype(np.float64); o, R0 = repere(n); _r['i'] = rabats((n - o) @ R0)
    i, haut, rang, j, hj = _r['i']; D = D.copy()
    LH = [61, 40, 39, 37, 0, 267, 269, 270, 291]      # ligne externe : les reperes internes du haut tombent parfois sur la levre du bas
    def c(k, Q, x): a = reperes(V, k)[:, 0]; o = np.argsort(a); return np.stack([np.interp(x, a[o], reperes(Q, k)[o, q]) for q in range(3)], 1)
    bas = M_BAS; dj = np.where(hj[:, None], c(LH, D, V[j, 0]), c(bas, D, V[j, 0])); f = np.abs(D[j] - dj)[:, 1] > .0012
    x = V[i, 0]; dh, dl, ph, pl = c(LH, D, x), c(bas, D, x), c(M_HAUT, V, x), c(M_BAS, V, x); D[j[f]] = dj[f]; ecart = np.clip(((dh - dl)[:, 1]) / .003, 0, 1); d = np.where(haut[:, None], dh, dl); p = np.where(haut[:, None], ph, pl); sg = np.where(haut, 1, -1); y = p[:, 1] + d[:, 1] + sg * np.maximum(sg * (V[i, 1] - p[:, 1]), .0025 * np.clip(rang / .003, 0, 1))
    D[i] = d; D[i, 1] = d[:, 1] * (1 - ecart) + (y - V[i, 1]) * ecart; return D


def suit_coins(P, C, dC, centre, iris=.0068):
    """deplacement de la couche des coins d'un oeil : chaque bout (caroncule, coin exterieur) suit le coin de paupiere qui le touche,
    le milieu ne bouge pas (l'iris y est peint). C, dC : les deux coins et leur deplacement."""
    a = np.zeros_like(P)
    for c, d in zip(C, dC):
        s = np.sign(c[0] - centre[0]); t = np.clip(((P[:, 0] - centre[0]) * s - iris) / max(abs(c[0] - centre[0]) - iris, 1e-3), 0, 1); a += (t * t * (3 - 2 * t))[:, None] * d
    return a


def principal(R):
    from flame_outils import idx, reperes, F
    from studio_serveur import repere
    nom = R.name; raw = R / 'travail' / f'9F-bake-uv-{nom}-multi-20261216'; fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; X = np.load(raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0
    st = R / 'studio'; glb = R / 'cils'; bouche, Db = None, {}; yeux = np.zeros(5023, bool); yeux[np.r_[idx('left_eyeball'), idx('right_eyeball')]] = True; morphs = Morphs(); lm = lambda A, i: reperes(A, i); mm = 1e-3
    ce = {'gauche': V[idx('left_eyeball')].mean(0), 'droit': V[idx('right_eyeball')].mean(0)}; surf = np.concatenate([lire_glb(glb / f'{k}.glb')[0] for k in ('coin', 'cornee') if (glb / f'{k}.glb').exists()] + [V[yeux]]); lim = {}
    for s, c in ce.items():
        d = surf - c; r = np.linalg.norm(d, axis=1); m = (r < .02) & (d[:, 2] > 0); lim[s] = (cKDTree(d[m] / r[m, None]), r[m])
    peau = ~yeux; pres = {s: peau & (np.linalg.norm(V - c, axis=1) < .021) & (V[:, 2] > c[2] - .002) for s, c in ce.items()}

    def dehors(P):
        """une paupiere glisse devant le globe et la cornee, jamais dedans"""
        P = P.copy()
        for s, c in ce.items():
            i = np.where(pres[s])[0]; d = P[i] - c; r = np.linalg.norm(d, axis=1); arbre, rr = lim[s]; q = arbre.query(d / r[:, None], k=6)[1]; mini = rr[q].max(1) + .00035; r0 = np.linalg.norm(V[i] - c, axis=1); bouge = np.clip(np.linalg.norm(P[i] - V[i], axis=1) / .001, 0, 1); cible = np.maximum(r, np.minimum(mini, r0 + .004)); P[i] = c + d * ((r + (cible - r) * bouge) / r)[:, None]
        return P

    g = raw.parent / '9F-maps-20261216' / nom / 'gnm' / 'gnm.npz'
    if g.exists():
        J, noms, bouche = bases(V, g); J[:, yeux] = 0; dernier = {}; n_ = len(J); JL = {}
        def L(i): return JL.setdefault(tuple(i), np.stack([lm(j, i) for j in J]))
        def forme(cibles, fixes, region, lam=2.5e-7):
            """cibles : [(reperes, deplacement (n,3) ou (3,), poids)]"""
            k = np.where([n.startswith(region) for n in noms])[0]; A, b = [], []
            for i, d, w in cibles + [(fixes, np.zeros(3), .5)]: A.append(w * L(i)[k].reshape(len(k), -1).T); b.append(w * np.broadcast_to(d, (len(i), 3)).ravel())
            A, b = np.concatenate(A), np.concatenate(b); ec = np.linalg.norm(J[k], axis=2).max(1); c = np.linalg.solve(A.T @ A + lam * np.eye(len(k)), A.T @ b); dernier['b'] = np.einsum('k,kvc->vc', c, bouche['J'][k]); tout_c = np.zeros(len(_r['noms'])); tout_c[[_r['noms'].index(noms[i]) for i in k]] = c; morphs.pile.append(tout_c); return np.einsum('k,kvc->vc', c, J[k])
        v = lambda x, y, z=0.: np.array([x, y, z]) * mm; ex = {'gauche': 1, 'droit': -1}
        yeux_f = lambda s: HAUT[s] + BAS[s] + COIN_O[s]; oeil = {'gauche': 'left_eye', 'droit': 'right_eye'}; bouche_f = L_HAUT + L_BAS + COINS['droit'] + COINS['gauche']
        for s in ('gauche', 'droit'):
            h, b_ = lm(V, HAUT[s]), lm(V, BAS[s]); D = forme([(HAUT[s], (b_ - h) * .95, 1.), (BAS[s], (h - b_) * .05, 1.)], SD[s] + COIN_O[s], oeil[s])
            for _ in range(3):                                          # fermeture exacte : l'ecart qui reste est reparti en douceur
                P = V + D; e = np.concatenate([(b_ + .05 * (h - b_)) - lm(P, HAUT[s]), (b_ + .05 * (h - b_)) - lm(P, BAS[s])]); K = np.concatenate([h, b_]); d2 = ((V[:, None] - K[None]) ** 2).sum(-1); w = np.exp(-d2 / (2 * .0022 ** 2)); hautbas = np.r_[np.ones(len(h)), -np.ones(len(b_))]; cote = np.sign(V[:, 1] - np.interp(V[:, 0], np.sort(h[:, 0]), ((h + b_) / 2)[np.argsort(h[:, 0]), 1])); w = w * (cote[:, None] * hautbas[None] > 0); D[pres[s]] += ((w[:, :, None] * e[None]).sum(1) / np.maximum(w.sum(1), .35)[:, None])[pres[s]]
            fin = dehors(V + D) - V; mi = dehors(V + .5 * fin) - V - .5 * fin; morphs.append((f'cligner {s}', 'yeux', fin, mi))
        D = sum(forme([(HAUT[s], (lm(V, BAS[s]) - lm(V, HAUT[s])) * .22, 1.), (BAS[s], (lm(V, HAUT[s]) - lm(V, BAS[s])) * .28, 1.)], SD[s] + COIN_O[s], oeil[s]) for s in ex); morphs.append(('plisser les yeux', 'yeux', dehors(V + D) - V, None))
        D = sum(forme([(HAUT[s], v(0, 1.6, .2), 1.), (BAS[s], v(0, -.4), 1.)], SD[s] + COIN_O[s], oeil[s]) for s in ex); morphs.append(('ecarquiller', 'yeux', dehors(V + D) - V, None))
        D = sum(forme([(SD[s], v(0, 6.), 1.)], yeux_f(s), oeil[s]) for s in ex); morphs.append(('lever les sourcils', 'sourcils', D, None))
        D = sum(forme([(SD[s][3:7], v(-3. * ex[s], -3.2, .3), 1.), (SD[s][:3] + SD[s][7:], v(-1. * ex[s], -1.2), .6)], yeux_f(s), oeil[s]) for s in ex); morphs.append(('froncer', 'sourcils', D, None))
        mach = lambda y: [(L_BAS, v(0, -y, -.25 * y), 1.), (L_HAUT, v(0, .4), .8)] + [(COINS[s], v(-.8 * ex[s], -.38 * y, -.1 * y), .8) for s in ex]; bz = 'lower_face'
        D = lisser_bord(V, forme(mach(12.), NEZ, bz)); morphs.append(('ouvrir la bouche', 'bouche', D, None)); Db['ouvrir la bouche'] = dernier['b']
        D = lisser_bord(V, forme([(COINS[s], v(5. * ex[s], 4.6, -2.2), 1.) for s in ex] + [(L_HAUT, v(0, 1.2, -.8), .5), (L_BAS, v(0, .6, -.6), .5)], NEZ, bz)); morphs.append(('sourire', 'bouche', D, None)); Db['sourire'] = dernier['b']
        D = lisser_bord(V, forme([(COINS[s], v(.6 * ex[s], -4.2, -.6), 1.) for s in ex] + [(L_HAUT, v(0, -.3), .5), (L_BAS, v(0, .6, .3), .5)], NEZ, bz)); morphs.append(('coins vers le bas', 'bouche', D, None)); Db['coins vers le bas'] = dernier['b']
        D = lisser_bord(V, forme([(COINS[s], v(-5.5 * ex[s], 0, 2.2), 1.) for s in ex] + [(L_HAUT, v(0, .8, 2.8), .6), (L_BAS, v(0, -.4, 2.6), .6)], NEZ, bz)); morphs.append(('moue', 'bouche', D, None)); Db['moue'] = dernier['b']
    fixe = np.zeros(5023, bool); fixe[idx('scalp')] = True; fixe[idx('forehead')] = True; fixe[idx('nose')] = True; fixe &= peau; vus = json.loads((R / 'reglages.json').read_text(encoding='utf-8')).get('vues', {})
    ph_g = [str(x) for x in np.load(g)['photos']] if g.exists() else []
    for q in sorted(raw.glob('*/cam_tete.npz')):
        Y = np.load(q)['Xc'].astype(np.float64); i = np.where(fixe)[0]
        for _ in range(4): a, b = Y[i], V[i]; ca, cb = a.mean(0), b.mean(0); U, _s, Vt = np.linalg.svd((a - ca).T @ (b - cb)); M = U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt; e = np.linalg.norm((Y - ca) @ M + cb - V, axis=1); i = np.where(fixe & (e < np.quantile(e[fixe], .7)))[0]
        D = (Y - ca) @ M + cb - V; D[yeux] = 0; cou = np.clip(cKDTree(V[np.r_[idx('neck'), idx('boundary')]]).query(V)[0] / .015, 0, 1) * np.clip((V[:, 1] - V[idx('face')][:, 1].min() + .03) / .02, 0, 1); D *= cou[:, None]; D = lisser_bord(V, D); n = Path(vus.get(q.parent.name, q.parent.name)).name; morphs.append((n, 'photo', dehors(V + D) - V, None)); k = next((i for i, x in enumerate(ph_g) if x == q.parent.name or Path(x).name == n or Path(x).stem == Path(n).stem), None)
        if k is not None: Db[n] = bouche['photos'][k]; morphs.gnm[n] = np.load(g)['expression'][k]
    try:                                                                 # pas une expression : correction de la forme, dosee par son propre curseur
        from sapiens_forme import correction
        cs = correction(R, V)
        if cs is not None: morphs.append(('correction Sapiens2', 'forme', dehors(V + cs[0]) - V, None))
    except Exception as e_: print('correction Sapiens2 :', e_)
    try:                                                                 # forme d'un autre moteur, zone par zone
        import formes
        for n, d in formes.champs(R, V, morphs[-1][2] if morphs and morphs[-1][0] == 'correction Sapiens2' else None).items(): morphs.append((n, 'forme', dehors(V + d) - V, None))
    except Exception as e_: print('formes :', e_)
    try:                                                                 # une correction par zone : poids -1 = retiree, 0 = telle que calculee
        import zones
        for n, d in zones.champs(raw / pr, V, R0).items(): morphs.append((n, 'forme', V - dehors(V - d), None))
    except Exception as e_: print('zones :', e_)
    Fp = F; no = lambda P: (lambda t: (lambda fn: (lambda N: N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12))(sum(np.stack([np.bincount(Fp[:, k], fn[:, c], 5023) for c in range(3)], 1) for k in range(3))))(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])))(P[Fp]); N0 = no(V); sg = np.sign((N0 * (V - V.mean(0))).sum()); arbre = cKDTree(V); liste, tout = [], []
    couches = {'maillage': R / 'studio' / f'{nom}.glb', **{k: glb / f'{k}.glb' for k in ('cils', 'sourcils', 'paupiere', 'larme')}}; attache = {}; pi = np.where(peau)[0]; ap = cKDTree(V[pi])
    for k, p in couches.items():
        if not p.exists(): continue
        P = lire_glb(p)[0]
        if k == 'maillage': attache[k] = (arbre.query(P)[1][:, None], np.ones((len(P), 1)), len(P)); continue
        A = P
        if k == 'cils':                                                 # chaque rangee de poils suit sa racine, pas la peau sous sa pointe
            z = np.load(glb / 'cils.npz'); bord = cKDTree(np.concatenate([z[f'{s}_{h}'] for s in ('left', 'right') for h in ('haut', 'bas')])); fa, ba = z['F'], z['bande']; bv = np.zeros(len(P), int); bv[fa.ravel()] = np.repeat(ba, 3); d = bord.query(P)[0]; cle = np.unique(np.c_[bv, np.round(z['UV'][:, 0] * 1e4)], axis=0, return_inverse=True)[1].ravel(); o = np.lexsort((d, cle)); pre = np.r_[True, cle[o][1:] != cle[o][:-1]]; rac = np.zeros(cle.max() + 1, int); rac[cle[o][pre]] = o[pre]; A = P[rac[cle]]
        d, i = ap.query(A, k=4); w = 1 / (d + 2e-4) ** 2; attache[k] = (pi[i], w / w.sum(1, keepdims=True), len(P))
    z = np.load(glb / 'cils.npz') if (glb / 'cils.npz').exists() else None; suit = {}
    if z is not None:                                                    # cils et bord humide suivent la courbe du bord de la paupiere, du bon cote
        cote = {'left': 'gauche', 'right': 'droit'}; rims = [(cote[s_], h_, z[f'{s_}_{h_}'].astype(np.float64)) for s_ in cote for h_ in ('haut', 'bas')]; arb = [cKDTree(r_[2]) for r_ in rims]
        def courbe(D, s, h, P):
            k = (HAUT if h == 'haut' else BAS)[s] + COIN_O[s]; x = lm(V, k)[:, 0]; d = lm(D, k); o = np.argsort(x); return np.stack([PchipInterpolator(x[o], d[o, c], extrapolate=False)(np.clip(P[:, 0], x.min(), x.max())) for c in range(3)], 1)
        for k in ('cils', 'paupiere', 'larme'):
            if k not in attache: continue
            P = lire_glb(glb / f'{k}.glb')[0]; ref = P[rac[cle]] if k == 'cils' else P; d = np.stack([a.query(ref)[0] for a in arb]); suit[k] = (P, ref, d.argmin(0), [a.query(ref)[1] for a in arb])
    def bouger(k, n, grp, Q, bosse=False):
        i, w, c = attache[k]; a = (Q[i] * w[..., None]).sum(1)
        if k in suit:
            P, ref, qui, pr_ = suit[k]
            for j, (s, h, r_) in enumerate(rims):
                m = qui == j
                if not m.any(): continue
                b = r_[pr_[j][m]]; a[m] = courbe(Q, s, h, b)
                if n == f'cligner {s}':
                    if k == 'cils' and h == 'haut': t = np.radians(28); R_ = np.array([[1, 0, 0], [0, np.cos(t), np.sin(t)], [0, -np.sin(t), np.cos(t)]]); a[m] += ((P[m] - ref[m]) @ R_.T - (P[m] - ref[m])) if not bosse else 0
                    if k != 'cils' and not bosse: a[m] += [0, 0, -.0014]
        return a
    pos = 0; plan = {k: {'n': a[2], 'debut': {}} for k, a in attache.items()}
    for m, (n, grp, D, B) in enumerate(morphs):
        for suf, Q in (('', D), ('~', B)):
            if Q is None: continue
            dN = (no(V + (D if suf == '' else Q)) - N0) * sg if suf == '' else np.zeros_like(V)
            for k, (i, w, c) in attache.items():
                a = bouger(k, n, grp, Q, suf == '~').astype(np.float32); plan[k]['debut'][n + suf] = pos; tout.append(a.tobytes()); pos += a.nbytes
                if k == 'maillage' and suf == '': a = dN[i[:, 0]].astype(np.float32); tout.append(a.tobytes()); pos += a.nbytes
    def ajoute(k, n, a): nonlocal pos; a = a.astype(np.float32); plan[k]['debut'][n] = pos; tout.append(a.tobytes()); pos += a.nbytes
    for k in ('coin', 'cornee'):
        if not (glb / f'{k}.glb').exists(): continue
        P = lire_glb(glb / f'{k}.glb')[0]; plan[k] = {'n': len(P), 'debut': {}}
        for s, c in ce.items():
            m = np.linalg.norm(P - c, axis=1) < .025; d = np.where(m[:, None], (c - P) * .1, 0); ajoute(k, f'cligner {s}', d); ajoute(k, f'cligner {s}~', -.25 * d)
        if k == 'coin':                                                   # expressions et corrections de forme : la caroncule reste dans le coin des paupieres
            cote_ = {s: np.linalg.norm(P - c, axis=1) < .025 for s, c in ce.items()}; C0 = {s: lm(V, COIN_O[s]) for s in ce}
            for n, g_, D, B in morphs:
                if n.startswith('cligner '): continue
                for suf, Q in (('', D), ('~', B)):
                    if Q is None: continue
                    a = np.zeros_like(P, dtype=np.float64)
                    for s, c in ce.items(): a[cote_[s]] = suit_coins(P[cote_[s]].astype(np.float64), C0[s], lm(Q, COIN_O[s]), c)
                    if np.abs(a).max() > 1e-5: ajoute(k, n + suf, a)
    if bouche is not None:
        ecrire_bouche(st, bouche, lm(V, [13, 14])[:, 2].max()); plan['bouche'] = {'n': len(bouche['P']), 'debut': {}}
        for n, a in Db.items(): ajoute('bouche', n, a)
    try:                                                                 # distance au bord de chaque zone, un octet par sommet du maillage (128 = le bord, 3 par mm) : masques de texture de l'atelier
        w = formes.poids_zones(V, distances=True); a = np.stack([w[z] for z in formes.ZONES])[:, attache['maillage'][0][:, 0]]; pos0 = pos; tout.append(np.clip(np.round(a * 3 + 128), 0, 255).astype(np.uint8).tobytes()); zt = {'noms': list(formes.ZONES), 'debut': pos0}
    except Exception as e_: zt = None; print('zones de texture :', e_)
    (st / 'expressions.bin').write_bytes(b''.join(tout)); (st / 'expressions.json').write_text(json.dumps({'version': VERSION, 'zones': zt, 'morphs': [{'nom': n, 'groupe': g_, 'bosse': B is not None, 'max_mm': round(float(np.linalg.norm(D, axis=1).max() * 1000), 1)} for n, g_, D, B in morphs], 'couches': plan}, ensure_ascii=False, indent=1), encoding='utf-8'); np.savez_compressed(st / 'expressions.npz', noms=np.array([m[0] for m in morphs]), D=np.stack([m[2] for m in morphs]).astype(np.float32), B=np.stack([m[3] if m[3] is not None else np.zeros_like(V) for m in morphs]).astype(np.float32))
    if morphs.gnm: np.savez_compressed(st / 'expressions_gnm.npz', noms=np.array(list(morphs.gnm)), C=np.stack(list(morphs.gnm.values())).astype(np.float32), composantes=np.array(_r['noms']))
    else: (st / 'expressions_gnm.npz').unlink(missing_ok=True)
    print('OK expressions :', ', '.join(f'{n} {np.linalg.norm(D, axis=1).max() * 1000:.1f} mm' for n, _, D, _ in morphs))


if __name__ == '__main__': principal(Path(sys.argv[1]))
