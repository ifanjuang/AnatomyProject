"""Coiffure d'une tete : reglages (couleur, epaisseur, frisottis, longueur, segments) et bibliotheque de coiffures USC-HairSalon. worker.
usage : coiffure.py <dossier tete>      reecrit cheveux/cheveux.abc (Unreal) avec les reglages de cheveux/coiffure.json
        coiffure.py --vignettes         fabrique les vignettes et l'index de la bibliotheque
L'apercu du studio (studio.html, cheveuxGPU) fait les memes calculs sur la carte graphique : toute formule changee ici doit l'etre la-bas.
Rien n'est destructif : meches.npz garde la coiffure d'origine."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, struct, numpy as np
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
USC = Path((moteur('SAFE-Hair') + '/usc/hairstyles')); VIG = USC.parent / 'vignettes'; DECALAGE = np.array([-1.209e-3, 1.7178046, 8.1104999e-3])      # metres -> repere mm de la tete modele SAFE-Hair (usc_template.npz)
LARGEUR_CM = .009; FRISE_MM = 6.
# courbes de Bezier racine -> pointe : y0, x1, y1, x2, y2, y3
DEFAUT = dict(couleur='#7a4a2a', force=0, teinte=0, saturation=100, clarte=0, epaisseur=100, frisottis=0, longueur=100, segments=39,
              courbes=dict(epaisseur=[1, .33, 1, .67, .75, .25], frisottis=[0, .33, .2, .67, .6, 1], clarte=[1, .33, 1, .67, 1, 1]))
BORNES = dict(force=(0, 100), teinte=(-180, 180), saturation=(0, 200), clarte=(-100, 100), epaisseur=(10, 400), frisottis=(0, 100), longueur=(10, 150), segments=(4, 39))


def valide(r):
    o = json.loads(json.dumps(DEFAUT)); r = r or {}
    for k, (a, b) in BORNES.items():
        if k in r: o[k] = min(max(float(r[k]), a), b)
    c = str(r.get('couleur', o['couleur']))
    if len(c) == 7 and c[0] == '#': int(c[1:], 16); o['couleur'] = c
    for k in o['courbes']:
        v = (r.get('courbes') or {}).get(k)
        if v is not None:
            v = [float(x) for x in v]
            if len(v) != 6: raise ValueError('courbe : 6 valeurs attendues')
            o['courbes'][k] = [min(max(x, 0.), 1. if i in (1, 3) else 2.) for i, x in enumerate(v)]
    o['segments'] = int(o['segments']); return o


def lire(R):
    f = Path(R) / 'cheveux' / 'coiffure.json'
    try: j = json.loads(f.read_text(encoding='utf-8'))
    except (OSError, ValueError): j = {}
    return {'source': str(j.get('source', 'photo')), 'photo': j.get('photo'), 'reglages': valide(j.get('reglages'))}


def photo_auto(R):
    """photo dont on tire les cheveux : la principale, sauf si une autre les montre nettement plus longs (cheveux attaches, chapeau, cadrage serre)"""
    R = Path(R); raw = next(R.glob('travail/9F-bake-uv-*')); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; N = {}
    for v in fo['vues']:
        f = raw / v / f'seg_{v}.npz'; m = raw / v / 'mp.json'
        if not f.exists() or not m.exists(): continue
        L = np.array(json.loads(m.read_text())[v]['L'])[:, :2]; z = np.load(f); h = z['seg'] == 4; a, b = z['crop_xy']; ht = np.linalg.norm(L[10] - L[152])
        if h.sum() < 200: continue
        yy, xx = np.nonzero(h); xx = xx + a; yy = yy + b; pres = np.abs(xx - L[:, 0].mean()) < 1.6 * ht; bas = (np.quantile(yy[pres], .97) - L[152][1]) / ht if pres.any() else -1; lar = abs(L[4][0] - L[[234, 454], 0].mean()) / max(np.ptp(L[:, 0]), 1)
        N[v] = float(min(bas, 1.5) - 1.2 * lar - (.4 if ht < 200 else 0))
    if not N: return pr
    m = max(N, key=N.get); return m if N[m] > N.get(pr, -9) + .4 else pr


def garder(R, **k):
    j = {**lire(R), **k}; f = Path(R) / 'cheveux' / 'coiffure.json'; f.parent.mkdir(exist_ok=True); f.write_text(json.dumps(j, indent=1), encoding='utf-8'); return j


def bezier(c, t):
    """y de la courbe a l'abscisse t (0 racine, 1 pointe)"""
    y0, x1, y1, x2, y2, y3 = c; u = np.linspace(0, 1, 257); a, b, d, e = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3; return np.interp(t, b * x1 + d * x2 + e, a * y0 + b * y1 + d * y2 + e * y3)


def hasard(n, k):
    """nombre 0..1 par meche, identique dans studio.html"""
    M = 0xFFFFFFFF; x = (np.arange(1, n + 1, dtype=np.uint64) * 0x9E3779B1 + k * 0x85EBCA6B) & M; x ^= x >> np.uint64(15); x = x * 0x2C1B3CED & M; x ^= x >> np.uint64(12); x = x * 0x297A2D39 & M; x ^= x >> np.uint64(15); return x.astype(np.float64) / 2 ** 32


def couleurs(C, t, r, lum):
    f = lambda v: np.where(v <= .04045, v / 12.92, ((v + .055) / 1.055) ** 2.4); W = np.array([.2126, .7152, .0722]); te = f(np.array([int(r['couleur'][i:i + 2], 16) for i in (1, 3, 5)]) / 255.); C = C.astype(np.float64)
    l = (C @ W)[..., None]; C = C + (te * l / max(lum, 1e-4) - C) * r['force'] / 100
    a = np.radians(r['teinte']); c, s = np.cos(a), np.sin(a); k = (1 - c) / 3; q = s / np.sqrt(3); C = np.maximum(C @ np.array([[c + k, k + q, k - q], [k - q, c + k, k + q], [k + q, k - q, c + k]]), 0)
    l = (C @ W)[..., None]; C = np.maximum(l + (C - l) * r['saturation'] / 100, 0); return C * 2 ** (r['clarte'] / 25) * bezier(r['courbes']['clarte'], t)[None, :, None]


def appliquer(P, C, r, lum):
    """P (n, m, 3) en metres, repere du studio. Rend P, C, largeur (cm)"""
    n, m = P.shape[:2]; t = np.linspace(0, 1, r['segments'] + 1); L = np.linalg.norm(np.diff(P, axis=1), axis=-1).sum(1)[:, None]; s = t * r['longueur'] / 100; u = np.minimum(s, 1) * (m - 1); i = np.minimum(u.astype(int), m - 2); a = (u - i)[None, :, None]
    Q = P[:, i] * (1 - a) + P[:, i + 1] * a; K = C[:, i] * (1 - a) + C[:, i + 1] * a
    d = P[:, -1] - P[:, -2]; d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9; d = d + [0, -1, 0]; d /= np.linalg.norm(d, axis=1, keepdims=True) + 1e-9; Q = Q + (np.maximum(s - 1, 0)[None] * L)[..., None] * d[:, None]
    if r['frisottis']:
        h = [hasard(n, k)[:, None] for k in range(4)]; x = s[None] * L; am = r['frisottis'] / 100 * FRISE_MM / 1000 * (.2 + 1.8 * h[3] ** 2) * bezier(r['courbes']['frisottis'], t)[None]
        Q = Q + np.stack([am * (np.sin(6.2832 * (x / .025 + h[k])) * .7 + np.sin(6.2832 * (x / .009 + h[(k + 1) % 3])) * .3) for k in range(3)], -1)
    return Q, couleurs(K, t, r, lum), LARGEUR_CM * r['epaisseur'] / 100 * np.maximum(bezier(r['courbes']['epaisseur'], t), .02)[None] * np.ones((n, 1))


def exporte(R, O=None, reglages=None):
    """cheveux.abc a cote de meches.npz : ceux de la tete, ou ceux recales sur une tete convertie (O)"""
    import ogawa
    O = Path(O or Path(R) / 'cheveux'); d = np.load(O / 'meches.npz'); C = d['couleurs'].astype(np.float64); lum = float(np.median(C.reshape(-1, 3), 0) @ [.2126, .7152, .0722]); P, K, l = appliquer(d['points'].astype(np.float64), C, reglages or lire(R)['reglages'], lum)
    tmp = O / 'cheveux.abc.tmp'; ogawa.ecrire(tmp, P[..., [0, 2, 1]] * 100, d['guides'], d['uv'], l, np.clip(K, 0, 1)); tmp.replace(O / 'cheveux.abc')


def lire_usc(f):
    b = Path(f).read_bytes(); n = struct.unpack_from('<i', b)[0]; o, L = 4, []
    for _ in range(n):
        k = struct.unpack_from('<i', b, o)[0]; o += 4
        if k == 100: L.append(np.frombuffer(b, '<f4', 300, o).reshape(100, 3))
        o += 12 * k
    return (np.array(L, np.float64) - DECALAGE) * 1000


def style(ident, photo_npz, sortie, total=24000):
    """coiffure de la bibliotheque, epaissie a `total` meches et teinte avec les couleurs lues sur la photo -> meme format que SAFE-Hair"""
    from scipy.spatial import cKDTree
    if not ident.isdigit() or not (USC / f'strands{ident}.data').exists(): raise SystemExit('coiffure inconnue')
    P = lire_usc(USC / f'strands{ident}.data'); g = np.random.default_rng(int(ident)); K = cKDTree(P[:, 0]); q = max(total - len(P), 0)
    i = g.integers(0, len(P), q); j = K.query(P[i, 0], k=6)[1][np.arange(q), g.integers(1, 6, q)]; w = g.uniform(.15, .85, (q, 1, 1)); D = P[j] - P[i]; loin = np.linalg.norm(D, axis=-1).max(1) > 35; D[loin] = D[loin][:, :1]; P = np.concatenate([P, P[i] + w * D])
    d = np.load(photo_npz, allow_pickle=True); c = d['colors'].astype(np.float32); v = cKDTree(d['points'][:, 0]).query(P[:, 0], k=6)[1][np.arange(len(P)), g.integers(0, 6, len(P))]; u = np.linspace(0, c.shape[1] - 1, 100).round().astype(int)
    np.savez(sortie, points=P.astype(np.float32), colors=c[v][:, u], guide_strand_index=np.sort(g.choice(len(P), 512, replace=False)))


def vignette(f):
    import cv2
    ident = f.stem[7:]; P = lire_usc(f)[::2]; long_ = float(np.median(np.linalg.norm(np.diff(P, axis=1), axis=-1).sum(1)) / 10); L = [l.split() for l in open(USC / 'head_model.obj') if l[:2] in ('v ', 'f ')]
    V = (np.array([l[1:4] for l in L if l[0] == 'v'], float) - DECALAGE) * 1000; F = np.array([[int(x.split('/')[0]) - 1 for x in l[1:4]] for l in L if l[0] == 'f']); g = np.random.default_rng(0); t = F[g.integers(0, len(F), 400000)]; b = g.dirichlet([1, 1, 1], len(t))
    S = (V[t] * b[..., None]).sum(1); N = np.cross(V[t[:, 1]] - V[t[:, 0]], V[t[:, 2]] - V[t[:, 0]]); N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    a = np.linspace(0, 1, 5)[:-1][None, None, :, None]; H = (P[:, :-1, None] * (1 - a) + P[:, 1:, None] * a).reshape(len(P), -1, 3); G = np.gradient(H, axis=1); G /= np.linalg.norm(G, axis=-1, keepdims=True) + 1e-9; k = np.sqrt(1 - np.clip(G @ [.3, .5, .81], -1, 1) ** 2); r = g.uniform(.8, 1.2, (len(P), 1))
    X = np.concatenate([S, H.reshape(-1, 3)]); C = np.concatenate([np.outer(.35 + .6 * np.clip(abs(N @ [.35, .4, .85]), 0, 1), [150, 175, 205]), ((.25 + .9 * k ** 3) * r)[..., None].reshape(-1, 1) * [48, 78, 125]])
    y = np.radians(28); x, z = X[:, 0] * np.cos(y) + X[:, 2] * np.sin(y), -X[:, 0] * np.sin(y) + X[:, 2] * np.cos(y); T_ = 440; e = T_ / 560; i = np.round(np.c_[T_ / 2 + x * e, T_ * .42 - (X[:, 1] - 10) * e]).astype(int); ok = ((i >= 0) & (i < T_)).all(1); o = np.argsort(z[ok])
    im = np.full((T_, T_, 3), 32, np.float32); q = i[ok][o]; im[q[:, 1], q[:, 0]] = C[ok][o]; cv2.imwrite(str(VIG / f'{ident}.jpg'), cv2.resize(im, (220, 220), interpolation=cv2.INTER_AREA).clip(0, 255).astype(np.uint8), [1, 88]); return {'id': ident, 'cm': round(long_, 1), 'meches': len(P) * 2}


if __name__ == '__main__':
    if sys.argv[1] == '--vignettes':
        from concurrent.futures import ProcessPoolExecutor
        VIG.mkdir(exist_ok=True)
        with ProcessPoolExecutor(10) as e: L = list(e.map(vignette, sorted(USC.glob('strands*.data')), chunksize=4))
        (VIG / 'index.json').write_text(json.dumps(sorted(L, key=lambda x: x['cm']))); print('OK', len(L), 'coiffures')
    else: exporte(sys.argv[1]); print('OK cheveux.abc')
