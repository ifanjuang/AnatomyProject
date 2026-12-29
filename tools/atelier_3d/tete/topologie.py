"""Tete en topologie MHR (Meta, LOD0) ou MetaHuman (gabarit FBX de l'utilisateur), avec ses textures dans l'UV de cette topologie. worker (gsplat) et venv de Pixel3DMM (Open3D). -I.
usage : topologie.py <dossier tete> <mhr|metahuman> <dossier sortie> [options json] [nuage.ply]
options : {"photos": true, "agrandir": true, "grain": 0.6, "relief": 0.5, "miroir": true, "front": true, "racines": true, "pores": true, "levres": true, "taches": true, "visage": true, "sss": true, "naturel": true, "traits": true, "ombres": true, "teintes": true, "paupieres": true, "larmes": true, "cils": true, "cou": true, "regard": true, "cote": true, "implantation": true, "proportions": true}
Sans nuage : le crane est la tete en mesh de la personne, deja sans cheveux.
Avec nuage : les cheveux sont reperes sur 28 vues (Sapiens2), separes, et le crane est la tete de la personne ajustee a la peau visible du nuage ; sous les cheveux il est devine.
1. crane ; 2. le MHR est cale par les reperes du visage et ses formes, puis colle a la surface sans casser son maillage ; le MetaHuman est pose par conversion_mhc ; 3. chaque point du nouvel UV retrouve son point sur le crane :
les textures du moteur (albedo, relief, rugosite, reflets) passent d'un UV a l'autre, les photos sont projetees ; 4. ce qu'aucune photo ne montre vient du miroir, puis d'une couleur etalee.
Sortie : <topologie>.glb et .obj, albedo.png, base.png (photos, avec leur lumiere), normal.png, displacement.png (16 bits, gris moyen = 0, +/- 0,5 mm), roughness.png, glossiness.png, specular.png, clearcoat.png, direction.png (sens des poils), maillage.npz, infos.json ; cheveux.glb avec un nuage ; meches.glb, meches.npz et cheveux.abc si la personne a des cheveux en meches (racines_cheveux.py).
MetaHuman : l'UV de la tete en entier. MHR : les images sont le quart « tete » de l'atlas : u_atlas = u_image * QUART, idem v (origine en haut)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins; from chemins import CH, RAC, moteur
import json, math, relief_peau, struct, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
T = Path(__file__).parent; QUART = .5625; COTE = 4608; TOPO = 'mhr'; NOMS = {'mhr': 'MHR', 'metahuman': 'MetaHuman'}; MHR = Path(RAC) / 'MHR/extract'
OPT = {'photos': True, 'agrandir': True, 'grain': .6, 'relief': .5, 'miroir': True, 'front': True, 'racines': True, 'pores': True, 'levres': True, 'taches': True, 'visage': True, 'sss': True, 'naturel': True, 'traits': True, 'ombres': True, 'teintes': True, 'paupieres': True, 'larmes': True, 'cils': True, 'cou': True, 'regard': True, 'cote': True, 'implantation': True, 'proportions': True}      # les onze derniers : correctifs, communs aux deux topologies
PEAU = [3, 24, 25, 26, 27, 28]                                             # classes Sapiens2 : visage et cou, levres, dents, langue


def options(o):
    o = o or {}; b = lambda k: bool(o.get(k, OPT[k])); f = lambda k, m: min(m, max(0., float(o.get(k, OPT[k]))))
    return {**{k: b(k) for k, x in OPT.items() if x is True}, 'grain': f('grain', 1.), 'relief': f('relief', 1.)}


def regle(t):
    global TOPO, QUART, COTE
    if t not in NOMS: raise ValueError('topologie inconnue')
    TOPO = t; QUART, COTE = (.5625, 4608) if t == 'mhr' else (1., 4096)


def manque(t='mhr'):
    if t == 'mhr': return [f'MHR ({p.name})' for p in (MHR / 'lod0/lod0.npz', MHR / 'common/rig.npz') if not p.is_file()]
    import conversion_mhc; return [] if conversion_mhc.fichiers() else [f'un FBX MetaHuman exporté d’Unreal, à déposer dans {conversion_mhc.dossier()}']


BORDS = ('coin', 'paupiere', 'larme', 'cornee', 'cils', 'sourcils')         # pieces posees autour des yeux, refaites sur la forme convertie
LARME_AVANT = {'bas_mm': .62, 'caroncule_mm': .5, 'coin_mm': 4., 'film_mm': .42}      # correctif « larmes » decoche
CILS_AVANT = {'haut_mm': 5.6, 'bas_mm': 3.4}                             # correctif « cils » decoche
CARTES = ('albedo', 'base', 'normal', 'displacement', 'roughness', 'glossiness', 'specular', 'clearcoat', 'direction', 'specular_2', 'sss_shallow', 'sss_mid', 'sss_deep', 'epaisseur', 'cavity', 'taches', 'visage_albedo', 'visage_taches', 'visage_normal', 'visage_displacement', 'visage_roughness', 'mh_normal', 'mh_cavity', 'mh_srmf', 'mh_scatter', 'mh_pores_normal', 'mh_pores_masque')


def fichiers(D, t):
    """fichiers d'un resultat, par role ; vide s'il n'est pas complet"""
    D = Path(D); F = {k: D / n for k, n in (('mesh', f'{t}.glb'), ('obj', f'{t}.obj'), ('infos', 'infos.json'), ('maillage', 'maillage.npz'), *((k, f'{k}.png') for k in CARTES), ('cheveux', 'cheveux.glb'), ('meches', 'meches.glb'), ('yeux', 'yeux.glb'), *((k, f'{k}.glb') for k in BORDS))}
    return {k: p for k, p in F.items() if p.is_file()} if F['mesh'].is_file() and F['infos'].is_file() else {}


LEVRES = {'haut': [61, 40, 39, 37, 0, 267, 269, 270, 291], 'bas': [61, 91, 181, 84, 17, 314, 405, 321, 291], 'dedans_haut': [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308], 'dedans_bas': [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308]}
PAUPIERES = ([33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7], [263, 466, 388, 387, 386, 385, 384, 398, 362, 382, 381, 380, 374, 373, 390, 249])


def pas_mm(V, F, u):
    """millimetres par pixel de texture, par sommet"""
    a = np.linalg.norm(np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]), axis=1) * 1e6; b, c = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]; b = np.abs(b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]); A, B = np.zeros(len(V)), np.zeros(len(V))
    for i in range(3): np.add.at(A, F[:, i], a); np.add.at(B, F[:, i], b)
    return np.sqrt(A / np.maximum(B, 1e-9)).clip(.01, 2)


def npz(p):
    with np.load(p) as z: return {k: z[k] for k in z.files}


def normales(V, F):
    f = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); n = np.zeros_like(V)
    for i in range(3): np.add.at(n, F[:, i], f)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def laplacien(n, F):
    from scipy import sparse
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); G = sparse.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); L = sparse.diags(np.asarray(G.sum(1)).ravel()) - G; return L.T @ L


# ---------- 1. crane, a partir d'un nuage
def surface_nuage(R, nuage, X, o0, R0, tmp):
    """surface du nuage dans le repere de la tete, chaque sommet classe : 0 cheveux, 1 peau, 2 vetement"""
    _os.environ.update(HF_HOME=RAC + '/HuggingFace', HF_HUB_CACHE=RAC + '/HuggingFace/hub', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    import gsplat_env, torch; from gsplat import rasterization; from PIL import Image
    from splats_fusion import lit; from splats_mesh import volume; from sapiens2_modeles import charge, liberer, zones
    N = lit(nuage); c = np.r_[0, X[:, 1].max() - .11, (X[:, 2].max() + X[:, 2].min()) / 2]; S = 1024; f = S * 1.9; E = []
    for el, n in ((0, 16), (35, 8), (70, 4)):
        for i in range(n):
            a, e = 2 * math.pi * i / n, math.radians(el); d = np.array([math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)]); z = -d; y = -(np.array([0, 1., 0]) - z * z[1]); y /= np.linalg.norm(y); x = np.cross(y, z); M = np.eye(4); M[:3, :3] = np.stack([x, y, z]); M[:3, 3] = -M[:3, :3] @ (c + d * .75); E.append(M)
    E = np.stack(E); K = np.array([[f, 0, S / 2], [0, f, S / 2], [0, 0, 1.]]); t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda(); G = [t(N[x]) for x in 'Pqsoc']; I, Z = [], []; D = [*G]; D[3] = 1 - (1 - G[3].clamp(0, .999)) ** 8      # profondeur : splats plus opaques, sinon elle traverse les cheveux mous
    with torch.no_grad():
        for e in E:
            W = e.copy(); W[:3, 3] = e[:3, 3] - e[:3, :3] @ R0.T @ o0; W[:3, :3] = e[:3, :3] @ R0.T
            x, a, _ = rasterization(*G, t(W)[None], t(K)[None], S, S, near_plane=.01, packed=False); I.append((x[0] + 1 - a[0]).clamp(0, 1).mul(255).byte().cpu().numpy())
            x, a, _ = rasterization(*D, t(W)[None], t(K)[None], S, S, near_plane=.01, packed=False, render_mode='RGB+ED'); Z.append((x[0, ..., 3] * (a[0, ..., 0] > .85)).cpu().numpy())
    del G, D; liberer(); m = charge('seg'); L = np.stack([zones(m, Image.fromarray(i)) for i in I]); del m; liberer()
    Z = np.stack(Z); d = np.abs(np.diff(Z, axis=1, prepend=Z[:, :1])) + np.abs(np.diff(Z, axis=2, prepend=Z[:, :, :1])); Z[d > .02] = 0; S_, vu, o, pas = volume(Z, E, K, c + [0, -.03, 0], .2, .0015)
    np.savez(tmp / 'vol.npz', S=S_.astype(np.float32), vu=vu, o=o, pas=pas, E=E, Z=Z, L=L, K=K, I=np.stack(I)); etape('surface', tmp / 'vol.npz', tmp / 'surf.npz'); return npz(tmp / 'surf.npz')


def surface(e, s):
    """venv Open3D"""
    import open3d as o3d; from scipy import sparse; from skimage.measure import marching_cubes
    C = np.load(e); v = float(C['pas']); P, F, _, _ = marching_cubes(C['S'], 0., mask=C['vu'], allow_degenerate=False); m = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector((P * v + C['o']).astype(float)), o3d.utility.Vector3iVector(F.astype(np.int32))); m.merge_close_vertices(v / 100); m.remove_degenerate_triangles()
    if not len(m.triangles): sys.exit('aucune surface trouvee dans le nuage')
    g, nb, _ = m.cluster_connected_triangles(); g, nb = np.asarray(g), np.asarray(nb); m.remove_triangles_by_mask(nb[g] != nb.max()); m.remove_unreferenced_vertices(); m = m.filter_smooth_taubin(8).simplify_quadric_decimation(400000); m.compute_vertex_normals(); V, N, F = (np.asarray(x).copy() for x in (m.vertices, m.vertex_normals, m.triangles))
    if (N * (V - V.mean(0))).sum(1).mean() < 0: N, F = -N, F[:, ::-1]
    cl = np.full(40, 3); cl[4] = 0; cl[PEAU] = 1; cl[[1, 22, 23]] = 2; B = np.zeros((len(V), 4)); Q = np.zeros((len(V), 3)); q_ = np.zeros(len(V)); S = C['Z'].shape[1]
    for e_, z, l, im in zip(C['E'], C['Z'], C['L'], C['I']):
        Y = V @ e_[:3, :3].T + e_[:3, 3]; q = Y @ C['K'].T; i = np.floor(q[:, :2] / q[:, 2:]).astype(int); ok = ((i >= 0) & (i < S)).all(1); i = np.clip(i, 0, S - 1); w = np.clip(-((N @ e_[:3, :3].T) * Y).sum(1) / np.linalg.norm(Y, axis=1), 0, 1) ** 2 * (ok & (np.abs(z[i[:, 1], i[:, 0]] - Y[:, 2]) < .005)); c = l[i[:, 1], i[:, 0]]; Q += im[i[:, 1], i[:, 0]] * (w * w)[:, None]; q_ += w * w; np.add.at(B, (np.arange(len(V)), cl[c]), w * (c > 0) * (c != 6))
    e_ = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); A = sparse.coo_matrix((np.ones(2 * len(e_)), (np.r_[e_[:, 0], e_[:, 1]], np.r_[e_[:, 1], e_[:, 0]])), shape=(len(V),) * 2).tocsr(); A.data[:] = 1; A = sparse.diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A; B = B / (B.sum(1, keepdims=True) + 1e-3)
    for _ in range(12): B = .5 * B + .5 * (A @ B)
    np.savez(s, V=V, N=N, F=F, L=B.argmax(1), C=(Q / np.maximum(q_, 1e-6)[:, None]).clip(0, 255).astype(np.uint8))


def garde_paupieres(X, Y, globes, pres=.019, loin=.032, ensemble=False):
    """autour de chaque globe, Y garde la forme de X, seulement deplacee avec la peau voisine : un nuage est flou sur les cils et le blanc de l'oeil, il tordait l'ouverture.
    ensemble : les deux yeux avancent et montent du meme pas, un nuage deforme d'un seul cote n'en recule plus un"""
    Y = Y.copy(); g = np.zeros(len(X), bool); g[np.concatenate(globes)] = True
    D_ = [np.linalg.norm(X - X[q].mean(0), axis=1) for q in globes]; A = [(d > pres) & (d < loin) & ~g for d in D_]; P = [np.median(Y[a] - X[a], 0) if a.any() else None for a in A]
    if ensemble and len(P) == 2 and all(t is not None for t in P): e = (P[0][0] - P[1][0]) / 2; m = (P[0] + P[1]) / 2; P = [np.r_[e, m[1:]], np.r_[-e, m[1:]]]
    for q, d, t in zip(globes, D_, P):
        if t is None: continue
        w = np.clip((loin - d) / (loin - pres), 0, 1); w = w * w * (3 - 2 * w); w[g] = 0; w[q] = 1; Y = Y * (1 - w[:, None]) + (X + t) * w[:, None]
    return Y


def regard_droit(X, repos, zones):
    """les deux globes prennent l'orientation du repos (paralleles, droit devant), a la hauteur moyenne de leur regard sur la photo : ajustes un par un, ils divergeaient de plusieurs degres. Les centres ne bougent pas"""
    X = X.copy(); G = [zones(k) for k in ('left_eyeball', 'right_eyeball')]; h = []
    for j in G:
        U, _, Vt = np.linalg.svd((repos[j] - repos[j].mean(0)).T @ (X[j] - X[j].mean(0))); M = (U @ np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]) @ Vt).T; h.append(math.asin(np.clip(M[1, 2], -1, 1)))
    a = float(np.clip(np.mean(h), -.2, .2)); c, s = math.cos(a), math.sin(a); M = np.array([[1, 0, 0], [0, c, s], [0, -s, c]])
    for j in G: X[j] = X[j].mean(0) + (repos[j] - repos[j].mean(0)) @ M.T
    return X


def crane(X, F, zones, s, paupieres=True, proportions=True):
    """la tete X (FLAME) suit la peau visible ; sous les cheveux elle reste lisse et garde des cheveux au-dessus d'elle.
    proportions : cette place est prise sur le cuir chevelu seul, 3 mm au plus depuis la tete des photos ; sinon un nuage aplati enfonce le crane tour apres tour, et le visage et les yeux glissent avec lui"""
    from scipy import sparse; from scipy.sparse.linalg import splu; from scipy.spatial import cKDTree
    V, N, L = s['V'], s['N'], s['L']; n = len(X); yeux = np.zeros(n, bool); yeux[np.r_[zones('left_eyeball'), zones('right_eyeball')]] = True; lev = np.zeros(n, bool); lev[zones('lips')] = True; Vp, Np, Vc, Nc = V[L == 1], N[L == 1], V[L == 0], N[L == 0]
    if len(Vp) < 2000: raise ValueError('trop peu de peau visible sur ce nuage')
    pe = cKDTree(Vp); ch = cKDTree(Vc) if len(Vc) > 500 else None; L2 = laplacien(n, F); Y = X.copy(); cuir = np.zeros(n, bool); cuir[zones('scalp')] = True; cuir[zones('face')] = False
    for it in range(14):
        n_ = normales(Y, F); dd, i = pe.query(Y); ok = (dd < (.012 if it < 5 else .007)) & ((n_ * Np[i]).sum(1) > .6) & ~yeux; w = np.where(ok, 1., 0); w[lev & ok] = .3
        if proportions: w = w * np.clip((n_[:, 2] - .15) / .35, 0, 1)      # tempes, oreilles et cotes, vus de biais : le bord du nuage y est flou et s'ecarte, la tete des photos est plus sure
        c1 = Y + ((Vp[i] - Y) * Np[i]).sum(1, keepdims=True) * Np[i]; w2, c2 = np.zeros(n), Y
        if ch is not None: h, j = ch.query(Y); p = ((Vc[j] - Y) * Nc[j]).sum(1); w2 = np.where((h < .05) & ~ok & ~yeux & ((n_ * Nc[j]).sum(1) > .3) & (p < .005) & (Y[:, 1] > -.02), .6, 0); c2 = Y - np.clip(.005 - p, 0, .01)[:, None] * Nc[j]
        if ch is not None and proportions: h, j = ch.query(X); p = ((Vc[j] - X) * n_).sum(1); w2 = np.where(cuir & ~ok, .3, 0); c2 = X - np.where(h < .05, np.clip(.005 - p, 0, .003), 0)[:, None] * n_
        a = (40, 30, 20, 12, 8, 6)[min(it // 2, 5)]; Y = splu((a * L2 + sparse.diags(w + w2 + .004)).tocsc()).solve(a * (L2 @ X) + w[:, None] * c1 + w2[:, None] * c2 + .004 * X)
    oe = zones('eye_region')
    for k in ('left_eyeball', 'right_eyeball'): q = zones(k); v = oe[~yeux[oe]]; v = v[np.linalg.norm(X[v] - X[q].mean(0), axis=1) < .022]; Y[q] = X[q] + np.median(Y[v] - X[v], 0)      # un globe reste rond
    if paupieres: Y = garde_paupieres(X, Y, [zones('left_eyeball'), zones('right_eyeball')], ensemble=proportions); Y = garde_paupieres(X, Y, [zones('lips')], .026, .042)      # les levres : meme raison
    dd, i = pe.query(Y); k = dd < .012; return Y, {'crane_mm': round(float(np.median(dd[k & ~yeux]) * 1000), 2), 'part_cheveux': round(float((L == 0).mean()), 2)}


# ---------- 2. pose du MHR
def semblable(a, b):
    ma, mb = a.mean(0), b.mean(0); U, s, Vt = np.linalg.svd((b - mb).T @ (a - ma)); D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); Q = U @ D @ Vt; k = (s * np.diag(D)).sum() / ((a - ma) ** 2).sum(); return k, Q, mb - k * Q @ ma


def pose(X, F, zones, reperes):
    """tete MHR collee sur X : positions, triangles, UV, et les controles"""
    from scipy import sparse; from scipy.sparse.linalg import splu; from scipy.spatial import cKDTree
    m = np.load(MHR / 'lod0/lod0.npz'); r = np.load(MHR / 'common/rig.npz'); B0 = m['base_shape'].astype(float) / 100; q = m['faces'].astype(int); J = list(map(str, r['joint_names'])); tj = [i for i, n in enumerate(J) if n.startswith(('c_neck', 'c_head', 'c_jaw', 'c_teeth', 'c_tongue', 'r_eye', 'l_eye'))]; W = (m['skin_weights'] * np.isin(m['skin_indices'], tj)).sum(1)
    v = np.nonzero((W > .02) | (B0[:, 1] > B0[:, 1].max() - .28) & (abs(B0[:, 0]) < .12))[0]; k = np.full(len(B0), -1); k[v] = np.arange(len(v)); f = k[q]; g = (f >= 0).all(1); f = f[g]; B, S, W, n = B0[v], m['shape_vectors'][:, v].astype(float) / 100, W[v], len(v)
    rp = json.loads((T / 'mhr_reperes.json').read_text()); ids = [int(i) for i in rp]; t3 = k[np.array([rp[str(i)][0] for i in ids])]; w3 = np.array([rp[str(i)][1] for i in ids]); at = lambda V: np.einsum('nk,nkd->nd', w3, V[t3]); cib = reperes(X, ids)
    yb = np.zeros(len(X), bool); yb[np.r_[zones('left_eyeball'), zones('right_eyeball')]] = True; Fs = F[~yb[F].any(1)]; Nx = normales(X, F); sc = zones('scalp'); Nx *= np.sign((Nx[sc] * (X[sc] - X[sc].mean(0))).sum(1).mean()); A = [np.array([i, j, 3 - i - j]) / 3 for i in range(4) for j in range(4 - i)]; fin = lambda Y: np.concatenate([np.einsum('k,nkd->nd', a, Y[Fs]) for a in A]); P, N = fin(X), fin(Nx); N /= np.linalg.norm(N, axis=1, keepdims=True); kd = cKDTree(P)
    sg = np.sign((normales(B, f) * (B - B.mean(0))).sum(1).mean()); V = B
    for it in range(12):                                                   # formes du MHR : au plus pres avant de coller
        s, Q, t = semblable(at(V), cib); A3 = lambda x: s * x @ Q.T; n_ = sg * normales(V, f) @ Q.T; dd, i = kd.query(A3(V) + t, distance_upper_bound=.03); ok = np.isfinite(dd); i = np.where(ok, i, 0); ok &= ((n_ * N[i]).sum(1) > .6) & (W > .9) & (dd < (.03 if it < 5 else .012)); o = np.nonzero(ok)[0][::3]; no = N[i[o]]; SQ = s * S @ Q.T
        H = np.concatenate([np.einsum('knd,nd->nk', SQ[:, o], no) * .35, np.stack([np.einsum('nk,nkd->nd', w3, x[t3]) for x in SQ], -1).reshape(-1, len(S)) * 3]); b = np.r_[((P[i[o]] - (A3(B[o]) + t)) * no).sum(1) * .35, (cib - (A3(at(B)) + t)).reshape(-1) * 3]; G = H.T @ H; V = B + np.einsum('k,knd->nd', np.linalg.solve(G + np.eye(len(S)) * np.trace(G) / len(S) * .02, H.T @ b), S)
    Y0 = s * V @ Q.T + t; L2 = laplacien(n, f); M = sparse.csr_matrix((w3.ravel(), (np.repeat(np.arange(len(ids)), 3), t3.ravel())), shape=(len(ids), n)); Y = Y0.copy()
    for it in range(14):
        n_ = sg * normales(Y, f); dd, i = kd.query(Y, k=6); c = np.einsum('nd,nkd->nk', n_, N[i]); j = np.argmin(dd + .01 * (1 - c), 1); z = np.arange(n); i, dd, c = i[z, j], dd[z, j], c[z, j]; h = ((P[i] - Y) * N[i]).sum(1); ok = (c > .6) & (dd < (.012 if it < 6 else .006)) & (W > .6); w = np.where(ok, 1., 0); a = (60, 40, 25, 14, 8, 5, 3)[it // 2]; la = 2.5 if it < 10 else 1.
        Y = splu((a * L2 + sparse.diags(w + .002) + la * M.T @ M).tocsc()).solve(a * (L2 @ Y0) + w[:, None] * (Y + h[:, None] * N[i]) + .002 * Y0 + la * M.T @ cib)
    e = abs(((P[i] - Y) * N[i]).sum(1))[ok] * 1000; st = {'echelle': round(float(s), 3), 'colle': round(float(ok[W > .9].mean()), 3), 'ecart_mm': round(float(np.median(e)), 2), 'reperes_mm': round(float(np.median(np.linalg.norm(at(Y) - cib, axis=1)) * 1000), 2)}
    if st['colle'] < .6: raise ValueError(f'le MHR ne se pose pas sur cette tete ({st["colle"]:.0%} de points colles)')
    return Y, f if sg > 0 else f[:, ::-1], (m['texcoords'][m['texcoord_faces']][g] if sg > 0 else m['texcoords'][m['texcoord_faces']][g][:, ::-1]).astype(np.float64), v, st


def onze_levres(X, V, F, reperes):
    """les onze reperes de conversion_mhc.levres(), lus sur les reperes du visage : marche aussi bouche entrouverte ou souriante"""
    from conversion_mhc import profil
    h, b = reperes(X, [78, 191, 80, 81, 82, 13, 312, 311, 310, 415, 308]), reperes(X, [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308]); H, B = reperes(X, [61, 40, 39, 37, 0, 267, 269, 270, 291]), reperes(X, [61, 91, 181, 84, 17, 314, 405, 321, 291]); x0 = h[5, 0]; demi = min(h[-1, 0] - x0, x0 - h[0, 0])
    en = lambda L, x: np.interp(x, *L[np.argsort(L[:, 0])][:, :2].T); R = []
    def point(x, y): y_, z = profil(V, F, x); k = np.abs(y_ - y) < .0025; return [x, y, np.nanmax(z[k])]
    for f in (-1, -.5, 0, .5, 1): x = x0 + f * demi * .97; R.append(point(x, (en(h, x) + en(b, x)) / 2))
    for I, E in ((h, H), (b, B)): R += [point(x, (en(I, x) + en(E, x)) / 2) for x in (x0 - .5 * demi, x0, x0 + .5 * demi)]
    return np.array(R)


def pose_metahuman(X, F, zones, reperes):
    """peau de la tete du gabarit MetaHuman posee sur X : memes sommets, meme ordre, memes UV"""
    import conversion_mhc as C, fbx_lire
    yb = [zones(k) for k in ('left_eyeball', 'right_eyeball')]; g_ = np.ones(len(X), bool); g_[np.concatenate(yb)] = False; k = np.cumsum(g_) - 1; Fs = k[F[g_[F].all(1)]]; yeux = sorted(((X[i].mean(0), float(np.median(np.linalg.norm(X[i] - X[i].mean(0), axis=1)))) for i in yb), key=lambda y: -y[0][0]); erreur = 'aucune tête dans le gabarit MetaHuman'
    for f in C.fichiers():
        try: g = fbx_lire.lire(f); P, gl = C.parties(g)
        except ValueError as e: erreur = str(e); continue
        if 'tete' not in P: continue
        q = np.zeros(len(g['V']), bool); q[np.concatenate([P['tete'], *gl])] = True; n = np.cumsum(q) - 1; b = q[g['F']].all(1)      # la tete et ses globes ; le corps ne tire pas dessus
        V, f_, uv, m = C.pose({'V': g['V'][q], 'F': n[g['F'][b]], 'UV': g['UV'][b], 'articulations': {}}, {'V': X[g_], 'F': Fs, 'yeux': yeux, 'articulations': {}, 'levres': onze_levres(X, X[g_], Fs, reperes)})['tete']; uv = np.asarray(uv, np.float64).copy(); uv[..., 1] = 1 - uv[..., 1]; return V, np.asarray(f_), uv, np.sort(P['tete']), {'gabarit': f.name, 'ecart_mm': m['ecart_median_mm'], 'ecart_95_mm': m['ecart_95_mm']}
    raise ValueError(erreur)


# ---------- 3. d'un UV a l'autre
def texels(j):
    """venv Open3D : pour chaque texel MHR, son point sur le crane ; cartes du moteur reprises, place dans chaque photo"""
    import cv2, open3d as o3d
    j = json.loads(Path(j).read_text(encoding='utf-8')); regle(j['topo']); D = Path(j['tmp']); z = np.load(D / 'geo.npz'); V, f, uv, X, F, fu, Fu = (z[k] for k in ('V', 'f', 'uv', 'X', 'F', 'fu', 'Fu')); t3 = lambda x: o3d.core.Tensor(np.ascontiguousarray(x, np.float32)); u3 = lambda x: o3d.core.Tensor(np.ascontiguousarray(x, np.uint32)); C = COTE; U = uv / QUART * C
    def scene(P, F): s = o3d.t.geometry.RaycastingScene(); s.add_triangles(t3(P), u3(F)); return s
    plan = scene(np.c_[U.reshape(-1, 2), np.zeros(3 * len(f))], np.arange(3 * len(f)).reshape(-1, 3)); sf = scene(X, F); bary = lambda u: np.stack([1 - u.sum(1), u[:, 0], u[:, 1]], 1); pr = lambda w, A: np.einsum('nk,nkd->nd', w, A)
    def tangentes(P, F, u):                                                # u par coin, v vers le haut
        a, b = P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]; c, d = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]; k = c[:, 0] * d[:, 1] - c[:, 1] * d[:, 0]; k = np.where(abs(k) < 1e-14, 1e-14, k)[:, None]; n1 = lambda x: x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12); return n1((a * d[:, 1:] - b * c[:, 1:]) / k), n1((b * c[:, :1] - a * d[:, :1]) / k)
    TF, BF = tangentes(X, F, fu); TM, BM = tangentes(V, f, np.stack([uv[..., 0], 1 - uv[..., 1]], -1)); im = {k: cv2.imread(p) for k, p in j['cartes'].items()}; out = {k: np.zeros((C, C, 3), np.uint8) for k in im}; bon = np.zeros((C, C), bool); plein = np.zeros((C, C), bool)
    vues = [(scene(np.load(p)['X'], F), np.load(p)['X'].astype(float), np.load(p)['K'].astype(float)) for p in j['vues']]; c2 = C // 2; q2 = np.zeros((len(vues), c2, c2, 2), np.float32); w2 = np.zeros((len(vues), c2, c2), np.float32); at = z['attr']; a2 = np.zeros((c2, c2, at.shape[1]), np.float32); d2 = np.full((c2, c2), 9., np.float32); sens = np.zeros((c2, c2, 3), np.float32); vu = z['cache']; ca = np.zeros((c2, c2, vu.shape[1]), np.float32)
    def lit(I, s):
        h, l = I.shape[:2]; s = np.stack([s[:, 0] * l, (1 - s[:, 1]) * h], 1).astype(np.float32) - .5; return np.concatenate([cv2.remap(I, s[a:a + 30000, None, 0], s[a:a + 30000, None, 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)[:, 0] for a in range(0, len(s), 30000)])
    def bande(y0, n, pas):
        Y, x = np.meshgrid((np.arange(y0, min(y0 + n, C // pas)) + .5) * pas, (np.arange(C // pas) + .5) * pas, indexing='ij'); r = plan.cast_rays(t3(np.stack([x, Y, x * 0 + 1, x * 0, x * 0, x * 0 - 1], -1).reshape(-1, 6))); ok = np.isfinite(r['t_hit'].numpy()); t = r['primitive_ids'].numpy()[ok]; w = bary(r['primitive_uvs'].numpy()[ok]); iy, ix = (Y.reshape(-1)[ok] / pas).astype(int), (x.reshape(-1)[ok] / pas).astype(int); p = pr(w, V[f[t]]); c = sf.compute_closest_points(t3(p)); return iy, ix, t, w, p, c['primitive_ids'].numpy(), bary(c['primitive_uvs'].numpy()), c['points'].numpy()
    for y0 in range(0, C if im else 0, 256):
        iy, ix, t, w, p, tf, wf, pf = bande(y0, 256, 1)
        if not len(t): continue
        s = pr(wf, fu[tf]); plein[iy, ix] = True; bon[iy, ix] = np.linalg.norm(pf - p, axis=1) < .004
        for k, I in im.items():
            c = lit(I, s)
            if k == 'normal':                                              # le relief change de repere avec l'UV
                n = c[:, ::-1] / 127.5 - 1; g = n[:, :1] * TF[tf] + n[:, 1:2] * BF[tf]; d = np.stack([(g * TM[t]).sum(1), (g * BM[t]).sum(1), n[:, 2].clip(.2)], 1); d /= np.linalg.norm(d, axis=1, keepdims=True); c = ((d * .5 + .5) * 255).round().clip(0, 255).astype(np.uint8)[:, ::-1]
            out[k][iy, ix] = c
    for y0 in range(0, c2, 256):
        iy, ix, t, w, p, tf, wf, pf = bande(y0, 256, 2)
        if not len(t): continue
        a2[iy, ix] = q_ = pr(wf, at[F[tf]]); s_ = np.stack([(q_[:, 10:13] * TM[t]).sum(1), (q_[:, 10:13] * BM[t]).sum(1)], 1); sens[iy, ix] = np.c_[s_ / np.maximum(np.linalg.norm(s_, axis=1, keepdims=True), 1e-6), q_[:, 13]]; d2[iy, ix] = np.linalg.norm(pf - p, axis=1); ca[iy, ix] = pr(w, vu[f[t]])
        for i, (sc, XV, K) in enumerate(vues):
            P = pr(wf, XV[F[tf]]); l = np.linalg.norm(P, axis=1); d = P / l[:, None]; h = sc.cast_rays(t3(np.c_[P * 0, d]))['t_hit'].numpy(); n = np.cross(XV[F[tf, 1]] - XV[F[tf, 0]], XV[F[tf, 2]] - XV[F[tf, 0]]); n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-12; g = P @ K.T; q2[i, iy, ix] = g[:, :2] / g[:, 2:]; w2[i, iy, ix] = abs((n * d).sum(1)) * (h > l - .004)
    for k, I in out.items(): cv2.imwrite(str(D / f'c_{k}.png'), I, [cv2.IMWRITE_PNG_COMPRESSION, 1])
    np.savez(D / 'texels.npz', bon=bon, plein=plein, q=q2, w=w2, attr=a2, dist=d2, cache=ca, sens=sens)


def cache(j):
    """venv Open3D : sommets qu'aucune vue du dehors ne montre (dedans de la bouche)"""
    import open3d as o3d
    z = np.load(j); V, f = z['V'].astype(np.float32), z['f']; s = o3d.t.geometry.RaycastingScene(); s.add_triangles(o3d.core.Tensor(V), o3d.core.Tensor(np.ascontiguousarray(f, np.uint32))); vu = np.zeros(len(V), bool); c = V.mean(0)
    for a in range(-80, 81, 20):
        for e in (-50, -25, 0, 25):
            a_, e_ = math.radians(a), math.radians(e); d = np.array([math.sin(a_) * math.cos(e_), math.sin(e_), math.cos(a_) * math.cos(e_)]); o = np.r_[0, -.03, -.03] + d * .6; r = V - o; l = np.linalg.norm(r, axis=1); h = s.cast_rays(o3d.core.Tensor(np.c_[np.broadcast_to(o, V.shape), r / l[:, None]].astype(np.float32)))['t_hit'].numpy(); vu |= h > l - .0004
    sys.path.insert(0, str(T)); import export_peau; e, c = export_peau.rayons(V, f); np.save(Path(j).with_name('cache.npy'), np.c_[~vu, e, c].astype(np.float32))


def etape(nom, *a):
    q = subprocess.run([CH['P3D_PYTHON'], '-I', '-X', 'utf8', '-W', 'ignore', __file__, '--' + nom, *map(str, a)], capture_output=True, text=True, encoding='utf-8', errors='replace')
    if q.returncode: raise ValueError(f'{nom} : ' + ' | '.join((q.stdout + q.stderr).strip().splitlines()[-3:])[-400:])


# ---------- 4. textures
def flou(I, s):
    """flou gaussien, sur le GPU s'il y en a un ; les grands se calculent sur une image reduite, sans difference visible"""
    import cv2
    k = int(s // 4)
    if k >= 2: J = cv2.resize(I, None, fx=1 / k, fy=1 / k, interpolation=cv2.INTER_AREA).reshape(round(I.shape[0] / k), round(I.shape[1] / k), *I.shape[2:]); return cv2.resize(flou(J, s / k), I.shape[1::-1], interpolation=cv2.INTER_LINEAR).reshape(I.shape)
    try:
        import gsplat_env, torch; import torch.nn.functional as N
        if I.size < 1e6 or not torch.cuda.is_available(): raise ImportError
        r = max(1, int(round(4 * s))); x = torch.arange(-r, r + 1, device='cuda', dtype=torch.float32); g = torch.exp(-x * x / (2 * s * s)); g /= g.sum(); t = torch.from_numpy(np.ascontiguousarray(I, np.float32)).cuda().reshape(*I.shape[:2], -1).permute(2, 0, 1)[:, None]
        with torch.no_grad(): t = N.conv2d(N.pad(t, (r, r, 0, 0), 'reflect'), g[None, None, None]); t = N.conv2d(N.pad(t, (0, 0, r, r), 'reflect'), g[None, None, :, None]); return t[:, 0].permute(1, 2, 0).reshape(I.shape).cpu().numpy()
    except (ImportError, RuntimeError): return cv2.GaussianBlur(I, (0, 0), s).reshape(I.shape)


def etend(I, m, sig, s=8):
    """moyenne douce des texels connus, de plus en plus large ; au loin, la moyenne generale"""
    import cv2
    a = cv2.resize(I * m[..., None], None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA); a = a.reshape(*a.shape[:2], -1); b = cv2.resize(m.astype(np.float32), None, fx=1 / s, fy=1 / s, interpolation=cv2.INTER_AREA); A, B = np.zeros_like(a), np.zeros_like(b)
    for n, k in enumerate((1, 3, 9, 27)): g = 10. ** (-2.5 * n); A += flou(a, sig * k / s) * g; B += flou(b, sig * k / s) * g
    moy = I[m > .5].mean(0) if (m > .5).any() else np.zeros(I.shape[-1]); return cv2.resize((A + 1e-9 * moy) / (B[..., None] + 1e-9), I.shape[1::-1], interpolation=cv2.INTER_CUBIC).reshape(I.shape).astype(np.float32)


def rentre(m, s):
    """bord adouci vers l'interieur du masque"""
    import cv2; return np.clip(flou(cv2.erode(m.astype(np.float32), np.ones((2 * s + 1,) * 2)), s / 2), 0, 1)


def miroir(I): d = int(round((.501954 if TOPO == 'mhr' else 1.) / QUART * COTE)); x = d - 1 - np.arange(COTE); k = (x >= 0) & (x < COTE); J = np.zeros_like(I); J[:, k] = I[:, x[k]]; return J      # l'UV est symetrique


def filaments(I, zone, large=9, seuil=9):
    """cheveux fins restes sur la peau : traits sombres et longs ; taches de rousseur et grains de beaute, ronds, ne comptent pas"""
    import cv2
    g = flou(I.mean(-1).astype(np.float32), 1.2); n = cv2.morphologyEx(g, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * large + 1,) * 2)) - g; m = ((n > seuil) & zone).astype(np.uint8); k, l, s, _ = cv2.connectedComponentsWithStats(m, connectivity=8); d = np.hypot(s[:, 2], s[:, 3]); long_ = (d > 45) & (s[:, 4] < .22 * d * d); long_[0] = False; return cv2.dilate(long_[l].astype(np.uint8), np.ones((5, 5))) > 0


def textures(tmp, D, o, noms, cam, photos):
    import cv2, export_peau as E, peau_calques as Q; from concurrent.futures import ThreadPoolExecutor; ecrit = ThreadPoolExecutor(5)      # les PNG s'ecrivent pendant que la suite se calcule
    from scipy.ndimage import distance_transform_edt; z = npz(tmp / 'texels.npz'); C = COTE; i, j = distance_transform_edt(z['dist'] > 8, return_distances=False, return_indices=True); z.update({k: z[k][i, j] for k in ('attr', 'cache')}); gr = lambda a, i=cv2.INTER_LINEAR: cv2.resize(a, (C, C), interpolation=i); at = {k: gr(z['attr'][..., i]) for i, k in enumerate(noms)}; dedans, pas = gr(z['cache'][..., 0]), np.maximum(gr(z['cache'][..., 1]), .02); proche = gr(z['dist']) < .005; st = {}; lit = lambda k: cv2.imread(str(tmp / f'c_{k}.png'))[..., ::-1].astype(np.float32)
    bouche = flou(cv2.morphologyEx((((dedans > .5) | (gr(z['dist']) > .0025)) & (at['bouche'] > .3)).astype(np.float32), cv2.MORPH_CLOSE, np.ones((25, 25))), 5)[..., None]
    base, S = None, None; mm = float(np.median(pas[at['visage'] > .5])) if (at['visage'] > .5).any() else .1      # millimetres par texel sur le visage
    zone = flou(np.clip(at['visage'], 0, 1), 24); zone = np.clip(zone * 2 - .6, 0, 1)      # les photos ne servent que sur le visage : le cou y est a l'ombre
    if photos:                                                             # photos : la principale donne la couleur, les autres s'y accordent
        L, W = [], []
        for i, (p, m, b, k) in enumerate(photos):
            q = gr(z['q'][i]); q = (q - b) * k - .5 + (k - 1) * 0; w = np.clip((gr(z['w'][i]) - .2) / .45, 0, 1) * proche; f = lambda I, j: cv2.remap(I, q[..., 0], q[..., 1], j, borderValue=0); w = w * f(cv2.erode(m.astype(np.uint8), np.ones((5, 5))).astype(np.float32), cv2.INTER_LINEAR); w = flou(cv2.erode(w, np.ones((17, 17))), 8); L.append(np.log(np.clip(f(p, cv2.INTER_CUBIC).astype(np.float32), 3, 255))); W.append(w * w * zone * (1.6 if not i else 1.))
        for i in range(1, len(L)):
            c = (W[0] > .15) & (W[i] > .15)
            if c.sum() > 20000: d = L[0] - L[i]; L[i] += np.clip(etend(d, c.astype(np.float32), 90), -.5, .5)
        if o['traits'] and len(L) > 1:
            vu = (gr(z['w'][0]) > .12) & proche & (at['yeux'] + at['sourcils'] < 1.2)
            for i in range(1, len(L)): n = Q.desaccord(L[0], L[i], vu & (W[i] > 0), mm); W[i] = W[i] * (1 - n); W[0] = np.maximum(W[0], .4 * n * np.clip(W[0] * 20 - .2, 0, 1))      # seulement la ou la principale voit la peau d'assez face
        W = np.stack(W); s = W.sum(0); S = np.clip(s * 2.5, 0, 1); bas = [flou(l, 14) for l in L]; w = (W / np.maximum(s, 1e-6))[..., None]; h = W ** 4; h = (h / np.maximum(h.sum(0), 1e-12))[..., None]; P = sum(a * b for a, b in zip(w, bas)) + sum(a * (l - b) for a, l, b in zip(h, L, bas)); del L, bas, W, w, h; st['photos_vues'] = round(float((S > .5)[z['plein'] if z['plein'].any() else proche].mean()), 3); base = np.exp(P); S0 = S
    visage = np.clip(at['visage'] * 1.0, 0, 1); poil = np.clip(at['yeux'] + at['levres'], 0, 1) > .15; peau = (visage > .5) & ~poil & proche
    def nettoie(I, m):
        if not o['front']: return I, m
        t = filaments(I, peau & (m > .3) & (at['sourcils'] < .1)); st['cheveux_effaces'] = st.get('cheveux_effaces', 0) + int(t.sum())
        if not t.any(): return I, m
        g = 1 - flou(t.astype(np.float32), 1.5) * 1.6; g = np.clip(g, 0, 1); grain = I - flou(I, 5); f = etend(I, (~cv2.dilate(t.astype(np.uint8), np.ones((3, 3))).astype(bool) & (m > .3)).astype(np.float32), 8, 2) + np.roll(grain, (0, 60), (0, 1)) * (~np.roll(t, 60, 1))[..., None]; return I * g[..., None] + f * (1 - g[..., None]), m
    def complete(I, m, rap=60):
        """m : poids 0 a 1 des texels connus ; ailleurs le miroir accorde, puis la couleur etalee"""
        f = etend(I, (m > .9).astype(np.float32), 40)
        if o['miroir']:
            J, n = miroir(I), miroir(m); c = ((m > .9) & (n > .9)).astype(np.float32)
            if c.sum() > 20000: r = np.clip(etend(np.log(np.maximum(I, 3) / np.maximum(J, 3)), c, rap * 2), -.4, .4); f = f * (1 - n[..., None]) + J * np.exp(r) * n[..., None]
        return I * m[..., None] + f * (1 - m[..., None])
    alb, det = None, None
    if (tmp / 'c_albedo.png').is_file(): a = lit('albedo'); a, m = nettoie(a, rentre(z['bon'] & (a.max(-1) > 25), 18)); alb = complete(a, m)
    if base is not None:
        base, S = nettoie(base, S); det = np.log(np.clip(base, 4, 255)).mean(-1); det = det - flou(det * S, 18) / np.maximum(flou(S, 18), 1e-3); bord = np.clip(S * 2 - 1, 0, 1) if not o['naturel'] else np.clip(flou(S, 3.5 / mm) * 3 - 2, 0, 1); det = np.clip(det, -.5, .2) * bord * flou(cv2.erode(visage, np.ones((61, 61))), 30) * (1 - np.clip(flou(at['sourcils'] + at['yeux'], 12) * 1.5, 0, 1))
        if o['miroir']: n = miroir(S); det = det + miroir(det) * np.clip(n - S, 0, 1)
        if alb is not None: alb = alb * np.exp(det * o['grain'])[..., None]; r = etend(np.log(np.maximum(base, 4) / np.maximum(alb, 4)), (S > .9).astype(np.float32), 28 if o['naturel'] else 90); n = 2 * int(2.5 / .09) + 1; k = (S > .6).astype(np.uint8); k = cv2.erode(cv2.morphologyEx(k, cv2.MORPH_CLOSE, np.ones((n, n))), np.ones((n, n))).astype(np.float32); k = np.minimum(S, flou(k, n / 4))[..., None]; m_ = np.clip(flou(S, 260 if o['naturel'] else 90) * 3, 0, 1)[..., None]; moy = np.median(np.log(np.maximum(base, 4) / np.maximum(alb, 4))[S > .9], 0); r = r * m_ + moy * (1 - m_); base = base * k + alb * np.exp(r) * (1 - k)
        else: base = complete(base, S)
    epais, ciel = flou(gr(z['cache'][..., 2]), .6 / mm), flou(gr(z['cache'][..., 3]), .3 / mm)
    if o['naturel'] or o['ombres']:                                        # bord des photos et lisiere des cheveux
        w = np.clip(flou((at['cuir'] > .5).astype(np.float32), 6 / mm) * 3, 0, 1)
        if S is not None: b = flou(S, 3.5 / mm); w = np.maximum(w, np.clip(7 * b * (1 - b), 0, 1))
        libre = np.clip(1 - 2.5 * flou(np.maximum.reduce([at['sourcils'], at['yeux'], at['bouche'], at['nez']]).astype(np.float32), 2 / mm), 0, 1); w = w * libre; large = np.clip(flou(np.maximum(w, (at['cuir'] > .5).astype(np.float32)), 7 / mm) * 2.5, 0, 1) * libre
        if o['ombres']: alb, base = (I if I is None else Q.ombres(I, large, mm) for I in (alb, base))
        if o['naturel']: alb, base = (I if I is None else Q.lisiere(I, w, mm) for I in (alb, base))
    if o['traits']: pp = np.clip(flou(((at['yeux'] > .5) & (at['sourcils'] < .1)).astype(np.float32), .6 / mm), 0, 1); alb, base = (I if I is None else Q.cils_effaces(I, pp, mm) for I in (alb, base))
    if o['teintes'] and alb is not None and base is not None: alb = Q.teintes(alb, base, S, at, mm, cam['rebord'], miroir if o['cote'] else None)
    # cuir chevelu : grain de peau, et l'ombre des racines
    rnd = np.random.RandomState(0); g = sum(flou(rnd.standard_normal((C, C)).astype(np.float32), s) * s * k for s, k in ((1.2, .016), (3.5, .02), (12, .02))); cuir = np.clip(at['cuir'], 0, 1) * (1 - (S if S is not None else 0)); vide = np.clip(1 - (S if S is not None else 0) - (rentre(z['bon'], 18) if alb is not None else 0) * (1 - cuir), 0, 1)
    photo = S if S is not None else np.zeros((C, C), np.float32); sens = gr(z['sens']); zt = peau & (at['sourcils'] < .1) & (flou(np.maximum(at['yeux'], at['levres']).astype(np.float32), 1.5 / mm) < .3) & (flou(((dedans > .3) | ~proche).astype(np.float32), 1.5 / mm) < .15) & (photo > .3); loin = flou(np.clip(1 - at['cuir'] - at['visage'] * 1.2, 0, 1) * (1 - np.clip(photo * 3, 0, 1)), 2 / mm); loin = np.clip(loin * 1.6 - .2, 0, 1) * np.clip(1 - 2 * flou(np.maximum.reduce([at['nez'], at['yeux'], at['bouche']]).astype(np.float32), 2 / mm), 0, 1); teint = photo * visage * ~poil * (at['sourcils'] < .1) * (at['bouche'] < .3); mt = None
    if alb is not None or base is not None: mt, st['taches'] = Q.trouve_taches(alb if alb is not None else base, zt, mm)
    haut, vernis = relief_peau.relief(at, pas, det, o, cam['bords'], cam['rebord'], np.random.RandomState(6), flou, bouche[..., 0]); fond = np.clip(haut / .1, -2.5, .5)[..., None] * np.array([.055, .085, .08], np.float32); taches = (flou(rnd.standard_normal((C, C)).astype(np.float32), 3) * 3 * .014 + flou(rnd.standard_normal((C, C)).astype(np.float32), 9) * 9 * .014)[..., None] * np.array([.6, 1, 1.1], np.float32)
    fini = {}
    for n_, I in (('albedo', alb), ('base', base)):
        if I is None: continue
        I = I * np.exp((fond + taches) * (1 - .6 * (S[..., None] if S is not None else 0) if n_ == 'albedo' else 1 - (S[..., None] if S is not None else 0)))      # creux plus sombres ; la ou la photo le montre deja, moins
        I = I * np.exp(g * vide)[..., None]
        I = Q.cou(I, loin, teint, mm, np.random.RandomState(4)); I = Q.oreilles(I, np.clip(at['oreilles'], 0, 1) * (1 - photo) * (np.clip((17 - epais) / 9, 0, 1) if o['naturel'] else 1), mm, np.random.RandomState(1)); I = Q.crane(I, cuir, cam.get('cheveux'), sens, mm, np.random.RandomState(2), o['racines'])
        I = I * (1 - bouche) + np.array([112, 48, 48.] if n_ == 'albedo' else [92, 36, 36.], np.float32) * bouche; nu = Q.sans_taches(I, mt)
        if n_ == 'albedo' or alb is None: fini = {'nu': nu, 'taches': I}; ecrit.submit(cv2.imwrite, str(D / 'taches.png'), np.dstack([np.clip(I, 0, 255).round().astype(np.uint8)[..., ::-1], (mt * 255).round().astype(np.uint8)]), [cv2.IMWRITE_PNG_COMPRESSION, 3])
        ecrit.submit(cv2.imwrite, str(D / f'{n_}.png'), np.clip(I if o['taches'] else nu, 0, 255).round().astype(np.uint8)[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 3])
    # relief : celui du moteur, plus le relief fin
    nor = lit('normal') / 127.5 - 1 if (tmp / 'c_normal.png').is_file() else np.dstack([np.zeros((C, C, 2), np.float32), np.ones((C, C), np.float32)]); k = rentre(proche & (dedans < .5), 6)[..., None]; nor = nor * k + np.array([0, 0, 1.], np.float32) * (1 - k); nor[..., 2] = np.maximum(nor[..., 2], .2)
    if o['paupieres']: w = np.clip(flou(((at['yeux'] > .3) & (at['sourcils'] < .1)).astype(np.float32), 3 / mm) * 1.3, 0, .9)[..., None]; nor = nor * (1 - w) + flou(nor, 3 / mm) * w      # bosses du moteur autour des yeux ; les plis fins sont ajoutes apres
    gros = relief_peau.volume_normales(nor, pas, flou, 4.) * k[..., 0] * (1 - np.clip(flou(np.maximum(at['yeux'], at['bouche'] * (dedans > .2)).astype(np.float32), 5 / mm) * 2.2, 0, 1))
    if o['naturel']: J = miroir(gros[..., None])[..., 0]; gros = gros * (.3 + .7 * np.clip(1 - np.abs(gros - J) / (np.abs(gros) + np.abs(J) + .02), 0, 1))      # un pli d'un seul cote est le plus souvent une trace du moteur
    gros = .25 * np.tanh(gros / .25); st['volume_mm'] = round(float(np.percentile(np.abs(gros[at['visage'] > .5]), 99)), 3) if (at['visage'] > .5).any() else 0; brut = nor.copy() if TOPO == 'metahuman' else None; gx, gy = relief_peau.pentes(haut, pas); nor[..., 0] -= gx * nor[..., 2]; nor[..., 1] += gy * nor[..., 2]; nor /= np.linalg.norm(nor, axis=-1, keepdims=True); ecrit.submit(cv2.imwrite, str(D / 'normal.png'), ((nor * .5 + .5) * 255).round().astype(np.uint8)[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 3])
    ecrit.submit(cv2.imwrite, str(D / 'displacement.png'), relief_peau.deplacement(haut + gros), [cv2.IMWRITE_PNG_COMPRESSION, 3]); ecrit.submit(cv2.imwrite, str(D / 'clearcoat.png'), (vernis * 255).round().astype(np.uint8)); st['deplacement_mm'] = relief_peau.AMPLITUDE
    marbre = flou(rnd.standard_normal((C, C)).astype(np.float32), 9) * 9 * 3.5
    for n_, d in (('roughness', 140), ('specular', 128)):
        if (tmp / f'c_{n_}.png').is_file(): I = lit(n_)[..., :1]; I = etend(I, rentre(z['bon'], 12), 40) * (1 - rentre(z['bon'], 12)[..., None]) + I * rentre(z['bon'], 12)[..., None]
        else: I = np.full((C, C, 1), d, np.float32)
        lv = np.clip(at['levres'] * 1.5, 0, 1)[..., None]; I = I * lv + (flou(I, 45) + .6 * (I - flou(I, 6))) * (1 - lv)      # zones du moteur sans bord anguleux
        if o['naturel']: I = Q.reflets(I[..., 0], n_, at, mm, epais)[..., None]
        I = I[..., 0] + (marbre * (.6 if o['naturel'] else 1) - np.clip(haut / .05, -2.5, 1.5) * 13 if n_ == 'roughness' else np.clip(haut / .05, -2.5, 0) * (9 if o['naturel'] else 16)); I = np.clip(I, 25, 245).round().astype(np.uint8); ecrit.submit(cv2.imwrite, str(D / f'{n_}.png'), I)      # un creux est mat et reflete moins
        if n_ == 'roughness': rough = I.astype(np.float32); ecrit.submit(cv2.imwrite, str(D / 'glossiness.png'), 255 - I)
    q = cv2.resize(z['sens'], (C, C), interpolation=cv2.INTER_LINEAR); q[..., :2] = q[..., :2] * .5 + .5; ecrit.submit(cv2.imwrite, str(D / 'direction.png'), np.clip(q * 255, 0, 255).round().astype(np.uint8)[..., ::-1])      # rouge : vers la droite, vert : vers le haut, bleu : quantite de poils
    if o['sss']: ecrit.submit(cv2.imwrite, str(D / 'specular_2.png'), np.clip(flou(I.astype(np.float32), .4 / mm) * .45, 0, 255).round().astype(np.uint8))      # second reflet, plus large et plus faible ; I : specular
    if o['sss'] and fini:
        y = at['yeux'] > .5; dy = at['py'] - np.median(at['py'][(at['yeux'] > .5) & proche]) if (y & proche).any() else np.full((C, C), 99., np.float32); minces = np.clip(flou(np.exp(-np.maximum(epais - 1, 0) / 5) + .3 * np.clip(at['levres'], 0, 1), 1.5 / mm), 0, 1); dessous = flou((y & (dy < -4) & (at['nez'] < .3) & (np.abs(at['px'] - np.median(at['px'][at['nez'] > .5]) if (at['nez'] > .5).any() else at['px']) > 13)).astype(np.float32), 4.5 / mm)
        for k, J in Q.sous_peau(fini['taches'] if o['taches'] else fini['nu'], at, minces, mm, dessous).items(): ecrit.submit(cv2.imwrite, str(D / f'sss_{k}.png'), np.clip(J, 0, 255).round().astype(np.uint8)[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 3])
    cav = E.cavite(haut, ciel, mm, flou) * (1 - .6 * bouche[..., 0]); ecrit.submit(cv2.imwrite, str(D / 'cavity.png'), (cav * 255).round().astype(np.uint8)); ecrit.submit(cv2.imwrite, str(D / 'epaisseur.png'), np.round(np.clip(epais / E.PLEIN, 0, 1) * 65535).astype(np.uint16)); st['epaisseur_mm'] = E.PLEIN
    if brut is not None:                                                   # MetaHuman ajoute ses pores par-dessus : la normal n'a ici que les plis et les volumes
        lisse = relief_peau.relief(at, pas, det, {**o, 'pores': False}, cam['bords'], cam['rebord'], np.random.RandomState(6), flou, bouche[..., 0])[0]; gx, gy = relief_peau.pentes(lisse, pas); brut[..., 0] -= gx * brut[..., 2]; brut[..., 1] += gy * brut[..., 2]; brut /= np.linalg.norm(brut, axis=-1, keepdims=True); E.ecrit_metahuman(D, brut, haut, cav, rough.astype(np.uint8), I, gr(z['sens'][..., 2]) * .25, E.diffusion(epais, {**at, 'levres': flou(at['levres'], 3 / mm)}), ecrit)
    r = Q.cadre(at) if o['visage'] and fini else None
    if r: st['visage'] = Q.gros_plan(D, r, 4096, mm, fini['nu'], fini['taches'], mt, haut + gros, nor, rough, (1 - bouche[..., 0]) * (1 - .8 * np.clip(at['yeux'], 0, 1)) * (1 - np.clip(at['levres'], 0, 1) * .5), np.random.RandomState(3), ecrit)
    ecrit.shutdown(); return st


def ecrit_glb(f, V, N, F, uv=None, images=None, couleurs=None, nom='mhr'):
    """images : {'baseColor', 'normal', 'orm'} en jpg ; couleurs : par sommet, 0 a 255"""
    P, A, acc = [], [], []; at = {}
    def ajoute(x, t, n, c=5126, **k): P.append(x.tobytes()); acc.append({'bufferView': len(P) - 1, 'componentType': c, 'count': n, 'type': t, **k}); return len(acc) - 1
    at['POSITION'] = ajoute(np.asarray(V, '<f4'), 'VEC3', len(V), min=np.min(V, 0).tolist(), max=np.max(V, 0).tolist()); at['NORMAL'] = ajoute(np.asarray(N, '<f4'), 'VEC3', len(V))
    if uv is not None: at['TEXCOORD_0'] = ajoute(np.asarray(uv, '<f4'), 'VEC2', len(V))
    if couleurs is not None: l = (couleurs / 255.) ** 2.2; at['COLOR_0'] = ajoute(np.asarray(np.c_[l, np.ones(len(l))], '<f4'), 'VEC4', len(V))
    ix = ajoute(np.asarray(F, '<u4'), 'SCALAR', 3 * len(F), 5125); im = []; m = {'pbrMetallicRoughness': {'metallicFactor': 0, 'roughnessFactor': .6}, 'doubleSided': couleurs is not None}
    for k, b in (images or {}).items(): P.append(b); im.append({'bufferView': len(P) - 1, 'mimeType': 'image/jpeg'}); r = {'index': len(im) - 1}; (m['pbrMetallicRoughness'].update({'baseColorTexture': r}) if k == 'baseColor' else m['pbrMetallicRoughness'].update({'metallicRoughnessTexture': r, 'roughnessFactor': 1}) if k == 'orm' else m.update({'normalTexture': r}) if k == 'normal' else m.update(extensions={'KHR_materials_clearcoat': {'clearcoatFactor': 1, 'clearcoatTexture': r, 'clearcoatRoughnessFactor': .25}}))
    P = [p + b'\0' * (-len(p) % 4) for p in P]; d = 0
    for p in P: A.append({'buffer': 0, 'byteOffset': d, 'byteLength': len(p)}); d += len(p)
    J = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': nom}], 'buffers': [{'byteLength': d}], 'bufferViews': A, 'accessors': acc, 'meshes': [{'primitives': [{'attributes': at, 'indices': ix, 'material': 0}]}], 'materials': [m]}
    if 'extensions' in m: J['extensionsUsed'] = ['KHR_materials_clearcoat']
    if im: J.update(images=im, textures=[{'source': i, 'sampler': 0} for i in range(len(im))], samplers=[{'magFilter': 9729, 'minFilter': 9987}])
    j = json.dumps(J, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4); Path(f).write_bytes(struct.pack('<4sII', b'glTF', 2, 28 + len(j) + d) + struct.pack('<I4s', len(j), b'JSON') + j + struct.pack('<I4s', d, b'BIN\0') + b''.join(P))


def dans_contour(p, L):
    """p dans le polygone ferme L, et distance a son bord"""
    a, b = L, np.roll(L, -1, 0); x, y = p[:, :1], p[:, 1:]; c = (a[:, 1] > y) != (b[:, 1] > y); w = np.where(abs(b[:, 1] - a[:, 1]) < 1e-12, 1e-12, b[:, 1] - a[:, 1]); dedans = (c & (x < (b[:, 0] - a[:, 0]) * (y - a[:, 1]) / w + a[:, 0])).sum(1) % 2 == 1
    d = b - a; t = np.clip(((p[:, None] - a) * d).sum(-1) / np.maximum((d * d).sum(-1), 1e-18), 0, 1); return dedans, np.linalg.norm(p[:, None] - (a + t[..., None] * d), axis=-1).min(1)


def grille(n=8):
    """un triangle coupe en n x n petits : poids des sommets, indices"""
    w = np.array([[a, b, n - a - b] for a in range(n + 1) for b in range(n + 1 - a)]) / n; k = {(int(a), int(b)): i for i, (a, b) in enumerate(np.rint(w[:, :2] * n))}
    return w, np.array([[k[a, b], k[a + 1, b], k[a, b + 1]] for a in range(n) for b in range(n - a)] + [[k[a + 1, b], k[a + 1, b + 1], k[a, b + 1]] for a in range(n) for b in range(n - 1 - a)])


def perce(V, N, F, u, T_, vide):
    """les triangles T_ perdent leurs petits morceaux (vide : n x 64) qui passent devant l'oeil ; le reste de la peau est garde. Pour le GLB"""
    if not T_.any(): return V, N, F, u
    w, g = grille(); q = F[T_]; A = [np.einsum('kv,nvd->nkd', w, x[q]).reshape(-1, x.shape[1]) for x in (V, N, u)]; G = (g[None] + np.arange(len(q))[:, None, None] * len(w) + len(V))[~vide[T_]]
    F = np.concatenate([F[~T_], G]); V, N, u = (np.concatenate(x) for x in ((V, A[0]), (N, A[1]), (u, A[2]))); k, i = np.unique(F, return_inverse=True); N = N[k]; return V[k], N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12), i.reshape(-1, 3), u[k]


def degage_yeux(V, f, globes, contours):
    """la poche des paupieres repasse derriere le globe : plaquee devant lui, elle cachait l'iris. Meme maillage, sommets deplaces. Rend aussi les triangles qui passent devant l'oeil ouvert, et leurs morceaux a ne pas montrer (voir perce)"""
    V = V.copy(); T_ = np.zeros(len(f), bool); vide = np.zeros((len(f), 64), bool); w, g = grille()
    for P in globes:
        c = P.mean(0); r = float(np.median(np.linalg.norm(P - c, axis=1))); L = min(contours, key=lambda l: np.linalg.norm(l.mean(0) - c)); z = np.array([0, 0, 1.]); B = np.eye(3)[:, :2];      # l'ouverture se juge de face
        d = V - c; n = np.linalg.norm(d, axis=1); k = np.nonzero((n < 1.35 * r) & (d @ z > 0))[0]
        if not len(k): continue
        l = (L - c) @ B; i, e = dans_contour(d[k] @ B, l); poche = k[i & (e > .0004) & (n[k] < 1.06 * r)]; V[poche] = c + d[poche] / n[poche, None] * r * .8
        q = k[(n[k] < 1.012 * r) & ~np.isin(k, poche)]; V[q] = c + d[q] / np.maximum(n[q, None], 1e-9) * r * 1.012
        j = np.setdiff1d(k[i & (e > .00015)], poche)                       # bord de paupiere qui avance dans l'ouverture : ramene sur le contour, a la meme profondeur
        if len(j):
            p = (V[j] - c) @ B; u = np.roll(l, -1, 0) - l; h = np.clip(((p[:, None] - l) * u).sum(-1) / np.maximum((u * u).sum(-1), 1e-18), 0, 1); q = l + h[..., None] * u; q = q[np.arange(len(j)), np.linalg.norm(q - p[:, None], axis=-1).argmin(1)]; V[j] += (q - p) @ B.T
        m = V[f].mean(1) - c; j = np.nonzero((np.linalg.norm(m, axis=1) < 1.35 * r) & (m @ z > 0) & ~np.isin(f, poche).all(1))[0]      # ce qui traverse encore l'ouverture devant le globe
        if len(j): p = np.einsum('kv,nvd->nkd', w, V[f[j]] - c); i, e = dans_contour((p @ B).reshape(-1, 2), l); s = (i & (e > .0001) & (np.linalg.norm(p, axis=-1).ravel() > .92 * r)).reshape(-1, len(w)); vide[j] |= s[:, g].any(-1); T_[j] |= s.any(1)
    return V, (T_, vide)


def coupe_ronde(V, N, F, u):
    """bas du cou coupe par une sphere : un bord net et arrondi a la place des triangles en dents de scie. Pour le GLB ; l'OBJ et maillage.npz gardent tous les sommets"""
    e = np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1); P = np.unique(np.round(V, 7), axis=0, return_inverse=True)[1].reshape(-1); q, n = np.unique(np.sort(P[e], 1), axis=0, return_counts=True); bas = np.unique(q[n == 1]); y = np.zeros(P.max() + 1); y[P] = V[:, 1]; c = np.r_[np.median(V[:, 0]), V[:, 1].max() - .12, np.median(V[:, 2])]; r = np.zeros(P.max() + 1); r[P] = np.linalg.norm(V - c, axis=1); bas = bas[y[bas] < V[:, 1].max() - .2]
    if len(bas) < 8: return V, N, F, u
    d = r[P] - r[bas].min() * .998; A = [np.c_[V, N, u]]; T_ = []; m = len(V); s = (d[F] <= 0).sum(1); T_.append(F[s == 3])
    for t in F[(s > 0) & (s < 3)]:
        L = []
        for i, j in zip(t, np.roll(t, -1)):
            if d[i] <= 0: L.append(i)
            if (d[i] <= 0) != (d[j] <= 0): k = d[i] / (d[i] - d[j]); A.append((A[0][i] * (1 - k) + A[0][j] * k)[None]); L.append(m); m += 1
        T_.append(np.array([[L[0], L[k], L[k + 1]] for k in range(1, len(L) - 1)]))
    F = np.concatenate(T_); A = np.concatenate(A); g, i = np.unique(F, return_inverse=True); A = A[g]; n = A[:, 3:6]; return A[:, :3], n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12), i.reshape(-1, 3), A[:, 6:8]


def ecrit_yeux(D, R, X, F, fu, Fu, idx):
    """globes de la personne, avec la couleur de ses yeux : aucune des deux topologies ne les porte"""
    import cv2
    p = R / 'textures/albedo.png'
    if not p.is_file(): return
    if (D / 'coin.glb').is_file():                                         # l'oeil visible est deja dans coin.glb : le globe se tient .2 mm derriere
        X = X.copy()
        for z in ('left_eyeball', 'right_eyeball'): j = idx(z); X[j] = X[j].mean(0) + (X[j] - X[j].mean(0)) * .985
    y = np.zeros(len(X), bool); y[np.r_[idx('left_eyeball'), idx('right_eyeball')]] = True; k = y[F].all(1); f, g = F[k], Fu[k]; q, i, r = np.unique(np.c_[f.reshape(-1), g.reshape(-1)], axis=0, return_index=True, return_inverse=True); n = normales(X, f); u = np.c_[fu[q[:, 1], 0], 1 - fu[q[:, 1], 1]]
    for z in ('left_eyeball', 'right_eyeball'): j = idx(z); n[j] *= np.sign((n[j] * (X[j] - X[j].mean(0))).sum(1).mean())
    t = r.reshape(-1, 3); a = np.cross(X[f[:, 1]] - X[f[:, 0]], X[f[:, 2]] - X[f[:, 0]]); t = np.where(((a * n[f[:, 0]]).sum(1) < 0)[:, None], t[:, ::-1], t); I = cv2.imread(str(p)); h, l = I.shape[:2]; a, b = np.maximum(u.min(0) * [l, h] - 4, 0).astype(int), np.minimum(u.max(0) * [l, h] + 4, [l, h]).astype(int); I = I[a[1]:b[1], a[0]:b[0]]
    ecrit_glb(D / 'yeux.glb', X[q[:, 0]], n[q[:, 0]], t, (u * [l, h] - a) / (b - a), {'baseColor': cv2.imencode('.jpg', I, [cv2.IMWRITE_JPEG_QUALITY, 95])[1].tobytes()}, nom='yeux')


def deplace_glb(p, o, R):
    """memes fichier et textures ; sommets et normales passes du repere local (o, R) au repere commun"""
    b = bytearray(Path(p).read_bytes()); n = struct.unpack_from('<I', b, 12)[0]; J = json.loads(b[20:20 + n]); d0 = 28 + n
    for a, m in {(q['attributes'][k], k) for x in J['meshes'] for q in x['primitives'] for k in ('POSITION', 'NORMAL') if k in q['attributes']}:
        A = J['accessors'][a]; w = J['bufferViews'][A['bufferView']]; assert A['componentType'] == 5126 and w.get('byteStride', 12) == 12; v = np.frombuffer(b, '<f4', A['count'] * 3, d0 + w.get('byteOffset', 0) + A.get('byteOffset', 0)).reshape(-1, 3); q = (v.astype(np.float64) @ R.T + (o if m == 'POSITION' else 0)).astype('<f4'); v[:] = q
        if m == 'POSITION': A['min'], A['max'] = q.min(0).tolist(), q.max(0).tolist()
    j = json.dumps(J, separators=(',', ':')).encode(); j += b' ' * (-len(j) % 4); c = bytes(b[20 + n:]); Path(p).write_bytes(struct.pack('<4sII', b'glTF', 2, 20 + len(j) + len(c)) + struct.pack('<I4s', len(j), b'JSON') + j + c)


def bords_yeux(R, raw, pr, X, o0, R0, o, nuage, tmp):
    """lance le calcul des pieces posees autour des yeux. Tete en mesh : bord des paupieres et larmes aux dimensions fines, quel que soit l'age de la tete. Nuage : sa forme n'est pas la tete au repos, toutes les pieces sont refaites sur elle"""
    d = tmp / 'bords'; a = R / 'textures/albedo.png'; J = {k: (R / 'cils' / f'{k}.glb').is_file() for k in ('cils', 'sourcils', 'larme', 'cornee')}
    if not a.is_file() or not (J['larme'] and o['larmes'] or J['cils'] and o['cils'] or nuage and any(J.values())): return None      # pas d'yeux finis sur cette tete, ou rien a refaire
    if not nuage: J = {k: J[k] and o[c] for k, c in (('larme', 'larmes'), ('cils', 'cils'))}
    for k, c, avant in (('larme', 'larmes', LARME_AVANT), ('cils', 'cils', CILS_AVANT)):
        if J[k] and not o[c]: J[k] = avant
    if nuage and J['larme'] and o['paupieres']: J['larme'] = {**(J['larme'] if isinstance(J['larme'], dict) else {}), 'fond': 1}
    z = dict(np.load(raw / pr / 'cam_tete.npz')); z['Xc'] = X @ R0.T + o0; np.savez(tmp / 'cam_bords.npz', **z); m = raw / pr / 'mp.json'; from studio_serveur import chemin_photo; q = Path(chemin_photo(json.loads((R / 'reglages.json').read_text(encoding='utf-8')), pr, R.name))
    return subprocess.Popen([sys.executable, '-I', '-W', 'ignore', '-X', 'utf8', str(T / 'details.py'), str(tmp / 'cam_bords.npz'), str(a), str(d), json.dumps(J), *([str(q), str(m)] if q.is_file() and m.is_file() else [])], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')


def range_bords(p, D, X, tmp):
    from studio_serveur import repere
    s = p.communicate()[0].strip().splitlines(); print('  yeux : ' + (s[-1] if s else '?')[-200:], flush=True); o, R = repere(X)      # ces scripts recalculent leur repere : on revient dans celui de la conversion
    for k in BORDS:
        if (f := tmp / 'bords' / f'{k}.glb').is_file(): deplace_glb(f, o, R); (D / f'{k}.glb').write_bytes(f.read_bytes())


def vues_photo(R, raw, principale, agrandir, tmp):
    """[(image, masque de peau, coin du recadrage, facteur)] et [camera], la photo principale d'abord ; couleur mediane des cheveux"""
    import cv2; from PIL import Image, ImageOps; from studio_serveur import chemin_photo
    from generations import empreinte; garde = R / 'topologie/photos'; garde.mkdir(parents=True, exist_ok=True)      # photos agrandies gardees : l'autre topologie les reprend
    rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); L, J, poil = [], [], []
    for v in [principale, *sorted(p.name for p in raw.iterdir() if p.is_dir() and p.name != principale)]:
        d = raw / v
        if not (d / 'cam_tete.npz').is_file() or not (d / f'seg_{v}.npz').is_file() or v not in rg['vues']: continue
        p = Path(chemin_photo(rg, v, R.name))
        if not p.is_file(): continue
        c = np.load(d / 'cam_tete.npz'); im = np.asarray(ImageOps.exif_transpose(Image.open(p)).convert('RGB')); h, w = im.shape[:2]; s = np.load(d / f'seg_{v}.npz'); x, y = (int(a) for a in s['crop_xy']); q = np.zeros((h, w), np.uint8); g = s['seg'][:h - y, :w - x]; q[y:y + g.shape[0], x:x + g.shape[1]] = g; u = c['uv']; m = .06 * np.ptp(u, 0); a = np.maximum(u.min(0) - m, 0).astype(int); b = np.minimum(u.max(0) + m, [w, h]).astype(int)
        if (q == 4).sum() > 500: poil.append(np.median(im[q == 4], 0))
        k = 2 * int(np.ptp(u[:, 0]) / 40) + 1; peau = np.isin(q, PEAU) & ~(cv2.dilate((q == 4).astype(np.uint8), np.ones((k, k))) > 0)      # la lisiere des cheveux n'est pas de la peau
        L.append([im[a[1]:b[1], a[0]:b[0]], peau[a[1]:b[1], a[0]:b[0]], a.astype(np.float32), 1.]); J.append({'photo': str(p), 'boite': [int(a[0]), int(a[1]), int(b[0]), int(b[1])], 'sortie': str(garde / (empreinte(p)['sha256'][:16] + '_' + '_'.join(map(str, [*a, *b])) + '.png'))}); np.savez(tmp / f'vue_{len(J) - 1}.npz', X=c['Xc'], K=c['K'])
    py = Path(moteur('DAT-SR')) / 'venv/Scripts/python.exe'; inf = False
    if agrandir and L and py.is_file() and (Path(moteur('DAT-SR')) / 'models/4xFaceUpDAT.pth').is_file():
        k = [i for i, l in enumerate(L) if max(l[0].shape[:2]) < 1800]; faire = [J[i] for i in k if not Path(J[i]['sortie']).is_file()]; (tmp / 'sr.json').write_text(json.dumps(faire), encoding='utf-8')
        if k:
            r = subprocess.CompletedProcess([], 0, '', '') if not faire else subprocess.run([str(py), '-I', '-X', 'utf8', '-W', 'ignore', str(T / 'sr_photo.py'), '4xFaceUpDAT', str(tmp / 'sr.json')], capture_output=True, text=True, encoding='utf-8', errors='replace')
            for i in k:
                I = cv2.imread(J[i]['sortie'])
                if r.returncode or I is None: print('agrandissement impossible, photo telle quelle : ' + (r.stderr or r.stdout)[-200:]); continue
                f = I.shape[1] / L[i][0].shape[1]; L[i] = [I[..., ::-1].copy(), cv2.resize(L[i][1].astype(np.uint8), I.shape[1::-1], interpolation=cv2.INTER_LINEAR), L[i][2], f]; inf = True
    return [(a, np.asarray(b, np.uint8), c, d) for a, b, c, d in L], inf, (np.median(poil, 0).tolist() if poil else None)


def implante(R, D, *tete):
    """meches de la personne, racines posees sur la tete convertie ; sans R, retire celles d'une conversion precedente"""
    [(D / k).unlink(missing_ok=True) for k in ('meches.glb', 'meches.npz', 'cheveux.abc')]
    if R is None or not (R / 'cheveux/meches.npz').is_file(): return {}
    import coiffure; from meches3d import glb; from racines_cheveux import recale; print('implantation des cheveux', flush=True); d = np.load(R / 'cheveux/meches.npz'); A, X, F, V, f, idx = tete; P, g, a = recale(d['points'], A, X, F, V, f, idx); C = d['couleurs'][g]
    n = np.cumsum(g) - 1; G = d['guides']; np.savez_compressed(D / 'meches.npz', points=P.astype(np.float32), couleurs=C, guides=n[G[g[G]]], uv=d['uv'][g]); glb(D / 'meches.glb', P, C.astype(np.float32)); coiffure.exporte(R, D); print('  ' + json.dumps(a), flush=True); return {'cheveux_implantes': a}


def principal(R, t, D, o, nuage=None):
    import cv2; from flame_outils import F, idx, reperes; from studio_serveur import repere
    regle(t)
    if m := manque(t): raise ValueError('pas installe : ' + ', '.join(m))
    o = options(o); raw = next(iter(sorted(R.glob('travail/9F-bake-uv-*'))), None)
    if raw is None or not (raw / 'forme.json').is_file(): raise ValueError('cette personne n’a pas encore de tete calculee')
    pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; c = raw / pr / 'cam_tete_repos.npz'; Xc = np.load(c if c.is_file() and not nuage else raw / pr / 'cam_tete.npz')['Xc'].astype(np.float64); ref = np.load(c)['Xc'].astype(np.float64) if c.is_file() else Xc; o0, R0 = repere(ref); X = (Xc - o0) @ R0; Xm = (ref - o0) @ R0; D.mkdir(parents=True, exist_ok=True); st = {'topologie': t, 'source': 'splats' if nuage else 'mesh', 'repere': 'tete_repos_studio_v1', 'unite': 'm'}
    with tempfile.TemporaryDirectory(dir=D) as tmp:
        tmp = Path(tmp)
        if nuage:
            if c.is_file():
                Xm = (ref - o0) @ R0      # même repère que le mesh et les mèches au repos
                if o['regard']: X = regard_droit(X, Xm, idx)
            print('cheveux et crane', flush=True); s = surface_nuage(R, nuage, X, o0, R0, tmp); X, a = crane(X, F, idx, s, o['paupieres'], o['proportions']); st.update(a); k = (s['L'][s['F']] == 0).sum(1) >= 2; f = s['F'][k]; u, i = np.unique(f, return_inverse=True)
            if len(u) > 500: ecrit_glb(D / 'cheveux.glb', s['V'][u], s['N'][u], i.reshape(-1, 3), couleurs=s['C'][u].astype(float), nom='cheveux')
        travail = bords_yeux(R, raw, pr, X, o0, R0, o, nuage, tmp)
        print(f'pose du {NOMS[t]}', flush=True); V, f, uv, ids, a = pose(X, F, idx, reperes) if t == 'mhr' else pose_metahuman(X, F, idx, reperes); st.update(a); V, tendus = degage_yeux(V, f, [X[idx(k)] for k in ('left_eyeball', 'right_eyeball')], [reperes(X, i) for i in PAUPIERES]) if o['paupieres'] else (V, (np.zeros(len(f), bool), None)); np.savez(tmp / 'c.npz', V=V, f=f); etape('cache', tmp / 'c.npz'); print('  ' + json.dumps(a), flush=True)
        A = np.load(CH['FLAME_ASSETS']); noms = ['cuir', 'visage', 'yeux', 'levres', 'sourcils', 'bouche', 'nez', 'px', 'py', 'pz', 'sx', 'sy', 'sz', 'poils', 'oreilles']; at = np.zeros((len(X), 15), np.float32); at[np.r_[idx('left_ear'), idx('right_ear')], 14] = 1; at[idx('nose'), 6] = 1; at[:, 7:10] = X * 1000; Nx = normales(X, F); at[:, 10:13], at[:, 13] = relief_peau.sens_poils(X, Nx * np.sign((Nx * (X - X.mean(0))).sum(1).mean()), idx, reperes)
        for i, k in enumerate((('scalp',), ('face',), ('eye_region',), ('lips',))):
            for z in k: at[idx(z), i] = 1
        L = reperes(X, [70, 63, 105, 66, 107, 336, 296, 334, 293, 300]); at[:, 4] = (np.min(np.linalg.norm(X[:, None] - L[None], axis=-1), 1) < .011); at[:, 5] = np.linalg.norm(X - reperes(X, [13, 14]).mean(0), axis=1) < .045; at[idx('forehead'), 1] = 1
        P, inf, poil = vues_photo(R, raw, pr, o['agrandir'], tmp) if o['photos'] else ([], False, None); st.update(photos=len(P), agrandi=inf)
        cartes = {k: str(R / 'textures' / f'{k}.png') for k in ('albedo', 'normal', 'roughness', 'specular') if (R / 'textures' / f'{k}.png').is_file()}
        if not P and 'albedo' not in cartes: raise ValueError('ni photo calee ni albedo pour cette personne')
        globe = np.zeros(len(X), bool); globe[np.r_[idx('left_eyeball'), idx('right_eyeball')]] = True; pe = ~globe[F].any(1) | (not o['paupieres'])      # la peau des paupieres ne prend pas sa couleur sur le globe, qui la touche
        np.savez(tmp / 'geo.npz', V=V, f=f, uv=uv, X=X, F=F[pe], fu=A['uvs'][A['uv_faces']][pe].astype(np.float64), Fu=A['uv_faces'][pe], attr=at, cache=(lambda c: np.c_[c[:, 0], pas_mm(V, f, uv / QUART * COTE), c[:, 1:]])(np.load(tmp / 'cache.npy'))); (tmp / 'j.json').write_text(json.dumps({'topo': TOPO, 'tmp': str(tmp), 'cartes': cartes, 'vues': [str(tmp / f'vue_{i}.npz') for i in range(len(P))]}), encoding='utf-8')
        print('passage des textures dans le nouvel UV', flush=True); etape('texels', tmp / 'j.json'); print('textures', flush=True); st.update(textures(tmp, D, o, noms, {'cheveux': poil, 'bords': {k: reperes(X, i)[:, :2] * 1000 for k, i in LEVRES.items()}, 'rebord': np.concatenate([np.linspace(a, b, 12) for i in PAUPIERES for a, b in zip(*(lambda q: (q, np.roll(q, -1, 0)))(reperes(X, i) * 1000))])}, P))
        if travail: range_bords(travail, D, X, tmp)
    n = normales(V, f); k = np.concatenate([f.reshape(-1, 1), np.rint(uv.reshape(-1, 2) * (1 << 20))], 1).astype(np.int64); _, i, r = np.unique(k, axis=0, return_index=True, return_inverse=True); s = f.reshape(-1)[i]; u = uv.reshape(-1, 2)[i] / QUART; F2 = r.reshape(-1, 3); jpg = lambda I, q=93: cv2.imencode('.jpg', I, [cv2.IMWRITE_JPEG_QUALITY, q])[1].tobytes(); g = cv2.imread(str(D / 'roughness.png'), 0); couleur = 'albedo' if 'albedo' in cartes else 'base'
    ecrit_yeux(D, R, X, F, A['uvs'][A['uv_faces']].astype(np.float64).reshape(-1, 2), np.arange(3 * len(F)).reshape(-1, 3), idx); ecrit_glb(D / f'{t}.glb', *(coupe_ronde if o['cou'] else lambda *a: a)(*perce(V[s], n[s], F2, u, *tendus)), {'baseColor': jpg(cv2.imread(str(D / f'{couleur}.png'))), 'normal': jpg(cv2.imread(str(D / 'normal.png')), 95), 'orm': jpg(cv2.merge([np.zeros_like(g), g, np.zeros_like(g)])), 'clearcoat': jpg(cv2.imread(str(D / 'clearcoat.png')))}, nom=t); from conversion_anny import obj; obj(D / f'{t}.obj', V, f, np.stack([uv[..., 0] / QUART, 1 - uv[..., 1] / QUART], -1)); np.savez_compressed(D / 'maillage.npz', V=V, f=f, uv=uv, sommets=ids)
    st.update(implante(R, D, Xm, X, F, V, f, idx) if o['implantation'] else implante(None, D)); st.update(sommets=len(V), triangles=len(f), texture=COTE, quart=QUART, couleur=couleur, options=o); (D / 'infos.json').write_text(json.dumps(st, ensure_ascii=False), encoding='utf-8'); print(f'OK {NOMS[t]} ' + json.dumps(st, ensure_ascii=False)); return st


if __name__ == '__main__':
    if sys.argv[1] == '--surface': surface(*sys.argv[2:4])
    elif sys.argv[1] == '--texels': texels(sys.argv[2])
    elif sys.argv[1] == '--cache': cache(sys.argv[2])
    else:
        try: principal(Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve(), json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}, sys.argv[5] if len(sys.argv) > 5 else None)
        except ValueError as e: sys.exit(f'Topologie : {e}')
