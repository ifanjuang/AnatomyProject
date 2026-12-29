"""Forme GNM (Google) convertie en topologie FLAME : remplace pixel3dmm.npz pour le reste du pipeline. worker.
usage : gnm_flame.py construire                         -> gnm_flame_corr.npz (une seule fois : correspondance des deux modeles neutres)
        gnm_flame.py calibrer <gnm_mp.npz> <dossiers.json>  -> reperes MediaPipe sur GNM (une seule fois, avant construire)
        gnm_flame.py <gnm.npz> <sortie.npz>             -> canonical (5023,3), frames (N,5023,3), cles (comme pixel3dmm.py)
Correspondance : le neutre FLAME est deforme sur le neutre GNM (68 reperes communs + surface la plus proche, lissage laplacien decroissant),
puis chaque sommet FLAME est attache a un triangle GNM (barycentriques + petit ecart le long de la normale). GNM ayant une topologie fixe,
la meme attache vaut pour toute personne et toute expression. Les globes suivent les globes GNM (similitude)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, donnee, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json
from pathlib import Path
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T)); CORR = donnee('gnm_flame_corr.npz')
GNM_M = (RAC + '/models/gnm/v4_0/gnm_head.npz'); GNM_L = (moteur('GNM') + '/gnm/shape/data/landmarks/head_sparse_68.txt')
FLAME_P = (RAC + '/Face3D/RealDenseFace/weights/flame/flame2023.pkl'); EMB = (RAC + '/Face3D/MICA/data/FLAME2020/landmark_embedding.npy')


def normales(V, F):
    t = V[F]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V)
    for k in range(3): np.add.at(N, F[:, k], fn)
    return N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)

def proche_tri(P, A, B, C):
    """point le plus proche de P sur les triangles ABC (..,3), barycentriques"""
    ab, ac, ap = B - A, C - A, P - A; d = lambda x, y: (x * y).sum(-1)
    d00, d01, d11, d20, d21 = d(ab, ab), d(ab, ac), d(ac, ac), d(ap, ab), d(ap, ac); den = np.maximum(d00 * d11 - d01 ** 2, 1e-20)
    v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den; best = np.stack([1 - v - w, v, w], -1)
    dans = (best >= 0).all(-1); dist = np.where(dans, np.linalg.norm((best[..., None] * np.stack([A, B, C], -2)).sum(-2) - P, axis=-1), np.inf)
    for i, j, X, Y in ((0, 1, A, B), (1, 2, B, C), (2, 0, C, A)):
        e = Y - X; t = np.clip(d(P - X, e) / np.maximum(d(e, e), 1e-20), 0, 1); q = np.linalg.norm(X + t[..., None] * e - P, axis=-1); m = ~dans & (q < dist)
        b = np.zeros(best.shape); b[..., i] = 1 - t; b[..., j] = t; best = np.where(m[..., None], b, best); dist = np.where(m, q, dist)
    return best, dist

class Surface:
    def __init__(s, V, F):
        s.V, s.F = V, F; s.N = normales(V, F); s.fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); s.fn /= np.maximum(np.linalg.norm(s.fn, axis=1, keepdims=True), 1e-12)
        s.arbre = cKDTree(V[F].mean(1))
    def proche(s, P, N=None, k=24, cosmin=.4):
        _, c = s.arbre.query(P, k=k); A, B, C = (s.V[s.F[c][..., i]] for i in range(3)); b, d = proche_tri(np.repeat(P[:, None], k, 1), A, B, C)
        if N is not None: d = np.where((s.fn[c] * N[:, None]).sum(-1) < cosmin, np.inf, d)
        j = np.argmin(d, 1); r = np.arange(len(P)); return c[r, j], b[r, j], d[r, j]

def modeles():
    import pickle
    from flame_outils import F
    class Vide:                                                       # remplace les objets chumpy : garde leurs donnees, n'execute rien
        def __init__(self, *a, **k): pass
        def __setstate__(self, e): self.__dict__.update(e if isinstance(e, dict) else {})
    class S(pickle.Unpickler):                                       # fichier officiel FLAME : numpy et matrices creuses seulement
        def find_class(self, mod, name):
            if mod.split('.')[0] == 'numpy' or mod.startswith('scipy.sparse') or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
            if mod.split('.')[0] == 'chumpy': return Vide
            if (mod, name) in (('__builtin__', 'set'), ('builtins', 'set')): return set
            raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
    V = S(open(FLAME_P, 'rb'), encoding='latin1').load()['v_template']; V = np.asarray(V.x if isinstance(V, Vide) else V, np.float64)
    e = np.load(EMB, allow_pickle=True, encoding='latin1')[()]; num = lambda x: np.asarray(x.numpy() if hasattr(x, 'numpy') else x)
    lf, lb = num(e['full_lmk_faces_idx']).reshape(-1).astype(int), num(e['full_lmk_bary_coords']).reshape(-1, 3)
    g = np.load(GNM_M); gr = {str(n): w > .5 for n, w in zip(g['vertex_group_names'], g['vertex_groups'])}
    t = np.loadtxt(GNM_L); return V, F, lf, lb, g['template_vertex_positions'].astype(np.float64), g['triangles'].astype(int), gr, t[:, ::2].astype(int), t[:, 1::2]

def calibrer(sortie, dossiers):
    """ou tombent les reperes MediaPipe sur GNM : rayon du repere dans chaque photo de construction -> point du maillage GNM ajuste,
    ramene sur le neutre, mediane sur les photos de toutes les personnes. dossiers : [[gnm.npz, RAW], ...]"""
    from flame_outils import ELI, mp
    g = np.load(GNM_M); G = g['template_vertex_positions'].astype(np.float64); GF = g['triangles'].astype(int); gr = {str(n): w > .5 for n, w in zip(g['vertex_group_names'], g['vertex_groups'])}
    ext = gr['skin_exterior'] & ~gr['eye_interiors'] & ~gr['mouth_sock'] & ~gr['eye_sockets']; FE = GF[ext[GF].all(1)]; t = np.loadtxt(GNM_L); zmin = (G[t[17:, ::2].astype(int)] * t[17:, 1::2, None]).sum(1)[:, 2].min() - .015
    FE = FE[G[FE][..., 2].min(1) > zmin]; pts = {int(i): [] for i in ELI}
    for gz, raw in dossiers:
        D = np.load(gz)
        for k, n in enumerate(json.load(open(Path(gz).parent / 'job.json', encoding='utf-8'))['vues']):
            X = D['vertices'][k].astype(np.float64); L = mp(Path(raw) / n); q = X @ D['K'][k].T; P = q[:, :2] / q[:, 2:]; t = P[FE]; z = X[FE][..., 2]
            a, b, c = t[:, 0], t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; dt = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]; fn = np.cross(X[FE[:, 1]] - X[FE[:, 0]], X[FE[:, 2]] - X[FE[:, 0]]); fn /= np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-12)
            cv = np.abs((fn * X[FE].mean(1)).sum(1)) / np.linalg.norm(X[FE].mean(1), axis=1)
            vs = np.unique(FE[cv > .3])
            for i in pts:
                g_ = L[i] - a; u = (g_[:, 0] * c[:, 1] - g_[:, 1] * c[:, 0]) / dt; v = (b[:, 0] * g_[:, 1] - b[:, 1] * g_[:, 0]) / dt; m = np.where((u >= 0) & (v >= 0) & (u + v <= 1))[0]
                if not len(m):                                       # ouverture des paupieres ou des levres : sommet visible le plus proche, a 4 % de l'ecart des yeux pres
                    d2 = np.linalg.norm(P[vs] - L[i], axis=1); j = int(np.argmin(d2))
                    if d2[j] < .04 * np.linalg.norm(L[33] - L[263]): pts[i].append(G[vs[j]])
                    continue
                j = m[np.argmin(z[m].mean(1))]
                if cv[j] > .5: pts[i].append(G[FE[j]].T @ [1 - u[j] - v[j], u[j], v[j]])
    ids = [i for i in pts if len(pts[i]) >= 3]; M = np.array([np.median(pts[i], 0) for i in ids]); dsp = [np.median(np.linalg.norm(np.array(pts[i]) - m, axis=1)) for i, m in zip(ids, M)]
    np.savez(sortie, ids=ids, points=M, dispersion=dsp); print('OK reperes MediaPipe sur GNM :', len(ids), '; dispersion entre photos %.1f mm' % (1000 * np.median(dsp)))

def construire(mpz=None, sortie=CORR):
    from flame_outils import idx
    V0, F, lf, lb, G, GF, gr, li, lw = modeles(); lw = lw / lw.sum(1, keepdims=True)
    LG = (G[li] * lw[..., None]).sum(1); lm = lambda V: (V[F[lf]] * lb[..., None]).sum(1)
    a, b = lm(V0), LG; use = np.arange(17, 68); U, D, Vt = np.linalg.svd((a[use] - a[use].mean(0)).T @ (b[use] - b[use].mean(0))); R = U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt
    s = np.trace(np.diag(D)) / ((a[use] - a[use].mean(0)) ** 2).sum(); V = s * (V0 - a[use].mean(0)) @ R + b[use].mean(0)
    print('calage neutre : echelle %.3f, ecart 68 reperes %.1f mm' % (s, 1000 * np.linalg.norm(lm(V) - LG, axis=1)[use].mean()))
    ext = gr['skin_exterior'] & ~gr['eye_interiors'] & ~gr['mouth_sock'] & ~gr['eye_sockets']; surf = Surface(G, GF[ext[GF].all(1)])
    n = len(V); globes = {c: idx(f'{c}_eyeball') for c in ('left', 'right')}; glob = np.zeros(n, bool)
    for i in globes.values(): glob[i] = True
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); e = e[~glob[e].any(1)]
    Ai = sparse.coo_matrix((np.r_[np.ones(len(e)), -np.ones(len(e))], (np.tile(np.arange(len(e)), 2), np.r_[e[:, 0], e[:, 1]])), shape=(len(e), n)).tocsr(); Lp = Ai.T @ Ai
    B = sparse.coo_matrix((lb.ravel(), (np.repeat(np.arange(68), 3), F[lf].ravel())), shape=(68, n)).tocsr(); wl = np.r_[np.full(17, .05), np.full(51, 1.)]
    mpz = mpz or (donnee('gnm_mp.npz') if donnee('gnm_mp.npz').exists() else None)
    if not mpz: print('ATTENTION : gnm_mp.npz absent, correspondance GNM -> FLAME sans etalonnage, moins precise', flush=True)
    if mpz:                                                          # reperes MediaPipe calibres : ils remplacent les 68 (definitions differentes d'un modele a l'autre)
        from flame_outils import ROW, EFI, EBC
        Z = np.load(mpz); r = [ROW[int(i)] for i in Z['ids']]; B2 = sparse.coo_matrix((EBC[r].ravel(), (np.repeat(np.arange(len(r)), 3), F[EFI[r]].ravel())), shape=(len(r), n)).tocsr()
        B = sparse.vstack([B, B2]).tocsr(); LG = np.r_[LG, Z['points']]; wl = np.r_[wl * .05, np.clip(.0015 / np.maximum(Z['dispersion'], 1e-4), .2, 1.)]
    base = V.copy(); bd = np.zeros(n, bool); bd[idx('boundary')] = True; oreilles = np.zeros(n, bool); oreilles[idx('left_ear')] = oreilles[idx('right_ear')] = True
    # poches des orbites et bord interne des paupieres : tournes vers le globe, caches ; ils suivent la paupiere (lissage), jamais la peau exterieure de GNM
    N0 = normales(V0, F); N0 = N0 if (N0[idx('nose')] * (V0[idx('nose')] - V0.mean(0))).sum(1).mean() > 0 else -N0; poche = np.zeros(n, bool)
    for i in globes.values():
        c0 = V0[i].mean(0); r0 = np.linalg.norm(V0[i] - c0, axis=1).mean(); d0 = V0 - c0; l0 = np.linalg.norm(d0, axis=1); poche |= (l0 < 1.45 * r0) & ((N0 * d0).sum(1) / np.maximum(l0, 1e-9) < .35) & ~glob
    print('  poches des orbites :', int(poche.sum()), 'sommets libres')
    for k, lam in enumerate(np.geomspace(60, .15, 28)):              # deplacement lisse par rapport au neutre cale, de plus en plus souple
        N = normales(V, F); N = N if (N[idx('nose')] * (V[idx('nose')] - V.mean(0))).sum(1).mean() > 0 else -N
        f, bc, d = surf.proche(V, N * orient(surf, G)); ok = (d < max(.03 * .85 ** k, .004)) & ~glob & ~bd & ~poche; w = ok * np.where(oreilles, .3, 1.)
        C = (surf.V[surf.F[f]] * bc[..., None]).sum(1); wL = 20 * max(.82 ** k, .1)
        # distance surtout le long de la normale (glissement libre), un peu point a point
        M = (sparse.diags(w + 1e-6) + lam * Lp + wL * B.T @ sparse.diags(wl) @ B).tocsc(); lu = splu(M)
        V = base + np.stack([lu.solve((w * (C - base)[:, j]) + 1e-6 * (V - base)[:, j] + wL * (B.T @ (wl * (LG - B @ base)[:, j]))) for j in range(3)], 1)
        if k % 9 == 0 or k == 27: print(f'  passe {k} : {int(ok.sum())} sommets apparies, ecart median {1000 * np.median(d[ok]):.2f} mm, reperes {1000 * np.linalg.norm(B @ V - LG, axis=1)[-51 if not mpz else 68:].mean():.2f} mm', flush=True)
    f, bc, d = surf.proche(V); tri = surf.F[f]; C = (G[tri] * bc[..., None]).sum(1); h = ((V - C) * surf.fn[f]).sum(1)
    attache = (d < .006) & ~glob & ~poche; h = np.where(attache, np.where(np.abs(h) < .0015, 0., h), h)   # sur la surface : colle ; interieur des levres, bord du cou : garde son ecart
    reste = V - C - h[:, None] * surf.fn[f]
    oe = {}
    for c, i in globes.items():
        o = V0[i]; c0 = o.mean(0); m = min(('left_eye', 'right_eye'), key=lambda q: np.linalg.norm(s * (c0 - a[use].mean(0)) @ R + b[use].mean(0) - G[gr[q]].mean(0))); gi = np.where(gr[m] & gr['scleras'])[0]
        def sphere(P): q = np.linalg.lstsq(np.c_[2 * P, np.ones(len(P))], (P ** 2).sum(1), rcond=None)[0]; return q[:3], np.sqrt(q[3] + (q[:3] ** 2).sum())
        cg, rg = sphere(G[gi]); cf, rf = sphere(o); oe[c] = (i, np.where(gr[m])[0], cg + (o - cf) @ R * rg / rf); V[i] = oe[c][2]
        print(f'  globe {c} <- {m} : rayon FLAME {1000 * s * rf:.1f} mm, GNM {1000 * rg:.1f} mm')
    np.savez(sortie, tri=tri, bary=bc, h=h, reste=reste, attache=attache, neutre=V, gnm_neutre=G, **{f'{q}_{c}': oe[c][j] for c in oe for j, q in enumerate(('iF', 'iG', 'P'))})
    t = V[F]; t0 = base[F]; aire = lambda t: np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1); vis = np.zeros(n, bool); vis[idx('face')] = True; ff = vis[F].all(1)
    n1, n0 = (np.cross(t_[:, 1] - t_[:, 0], t_[:, 2] - t_[:, 0]) for t_ in (t, t0)); print('OK correspondance ; attaches', int(attache.sum()), '/', n, '; visage : ecart median %.2f mm, p95 %.2f mm' % tuple(1000 * np.percentile(d[vis], [50, 95])), '; triangles du visage retournes', int(((n1 * n0).sum(1) < 0)[ff].sum()))

_o = {}
def orient(surf, G):
    """+1 si les triangles GNM tournent vers l'exterieur, -1 sinon"""
    if 's' not in _o: _o['s'] = 1. if ((surf.V[surf.F].mean(1) - G.mean(0)) * surf.fn).sum(1).mean() > 0 else -1.
    return _o['s']

def rigide(A, B):
    a, b = A - A.mean(0), B - B.mean(0); U, D, Vt = np.linalg.svd(a.T @ b); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); return (D * np.diag(E)).sum() / (a ** 2).sum() * (U @ E @ Vt), A.mean(0), B.mean(0)

def convertir(X, C):
    """tete GNM X (17821,3) -> sommets FLAME (5023,3), meme repere"""
    t0, t = C['gnm_neutre'][C['tri']], X[C['tri']]
    def rep(t):
        z = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); z /= np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-12); x = t[:, 1] - t[:, 0]; x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        return np.stack([x, np.cross(z, x), z], 1)                   # lignes = axes
    r0, r1 = rep(t0), rep(t); loc = np.einsum('nij,nj->ni', r0, C['reste'])
    V = (t * C['bary'][..., None]).sum(1) + C['h'][:, None] * r1[:, 2] + np.einsum('nij,ni->nj', r1, loc)
    for c in ('left', 'right'):
        M, a, b = rigide(C['gnm_neutre'][C[f'iG_{c}']], X[C[f'iG_{c}']]); V[C[f'iF_{c}']] = (C[f'P_{c}'] - a) @ M + b
    return V

def axes_tete(V):
    """lignes : x (vers l'oeil gauche du modele), y (haut), z (avant)"""
    from flame_outils import idx
    u = lambda x: x / np.linalg.norm(x); g = lambda k: V[idx(k)].mean(0); m = (g('left_eyeball') + g('right_eyeball')) / 2
    x = u(g('left_eyeball') - g('right_eyeball')); y = m - g('lips'); y = u(y - x * (y @ x)); z = np.cross(x, y); return np.stack([x, y, z if (g('nose') - m) @ z > 0 else -z])

def corriger_nez(V, fichier, dose=1.):
    """biais commun a toutes les personnes (narines GNM trop etroites, arete trop haute), mesure sur des photos jamais utilisees pour construire
    les tetes. fichier : {"ids": reperes, "mm": deplacement de chaque repere dans les axes de la tete, "largeur_mm"}"""
    from flame_outils import reperes, idx
    q = json.load(open(fichier, encoding='utf-8')); ids = q['ids']; P = reperes(V, ids); W = np.exp(-((V[:, None] - P[None]) ** 2).sum(-1) / (2 * (q['largeur_mm'] / 1000) ** 2))
    W[np.concatenate([idx('left_eyeball'), idx('right_eyeball')])] = 0; W[idx('lips')] *= .3
    Wp = reperes(W, ids); d = np.array(q['mm']) / 1000 * dose; c = np.linalg.solve(Wp.T @ Wp + .05 * np.eye(len(ids)), Wp.T @ d); return V + W @ c @ axes_tete(V)

def regard(V, C, haut=.0005):
    """tete au repos : globes tournes pour que les deux yeux regardent droit devant (paralleles), l'iris a mi-hauteur des paupieres (un rien plus haut)"""
    from flame_outils import reperes
    V = V.copy(); A = axes_tete(V)
    for c, (h, b) in (('right', (159, 145)), ('left', (386, 374))):
        i = C[f'iF_{c}']; ce = V[i].mean(0); pole = np.argmax((C[f'P_{c}'] - C[f'P_{c}'].mean(0))[:, 2]); r = V[i[pole]] - ce; R_ = np.linalg.norm(r)
        y = np.clip((reperes(V, [h, b]).mean(0) + haut * A[1] - ce) @ A[1] / R_, -.35, .35); but = y * A[1] + np.sqrt(1 - y * y) * A[2]
        k = np.cross(r / R_, but); s = np.linalg.norm(k); co = r @ but / R_; k = k / max(s, 1e-9); X = V[i] - ce                 # Rodrigues
        V[i] = ce + X * co + np.cross(k, X) * s + np.outer(X @ k, k) * (1 - co)
    return V

if __name__ == '__main__':
    if sys.argv[1] == 'construire': construire(*sys.argv[2:4]); sys.exit()
    if sys.argv[1] == 'calibrer': calibrer(sys.argv[2], json.load(open(sys.argv[3], encoding='utf-8'))); sys.exit()
    if not CORR.exists(): construire()
    import os; C = dict(np.load(os.environ.get('GNM_CORR', CORR))); G = np.load(sys.argv[1]); cles = json.load(open(Path(sys.argv[1]).parent / 'job.json', encoding='utf-8'))['vues'] if len(sys.argv) < 4 else sys.argv[3].split(',')
    # GNM rend chaque photo dans son repere camera (y vers le bas) : meme convention que pixel3dmm apres calage (rotation propre, pas de miroir)
    NZ = T / 'gnm_nez.json'; conv = lambda v: corriger_nez(convertir(v.astype(np.float64), C), NZ) if NZ.exists() else convertir(v.astype(np.float64), C)
    np.savez(sys.argv[2], canonical=regard(conv(G['neutre']), C), frames=np.stack([conv(v) for v in G['vertices']]), cles=np.array(cles))
    print('GNM -> FLAME :', len(cles), 'photos ->', sys.argv[2])
