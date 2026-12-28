"""Corps au repos raccorde a la tete FLAME, textures des photos completees par du generique, habits en couches separees. worker.
usage : corps_construit.py <dossier corps_photos> <cam tete repos .npz> <albedo tete .png> <sortie> [json : tenue ["p0",...], taille, ampleur]
tenue : photos qui montrent la tenue voulue (la premiere commande). Les bras, mains, cou prennent la peau vue sur toutes les photos.
Sous les habits : sous-couche unie et opaque (mannequin), jamais d'anatomie inventee. Dessin plausible, rien n'est mesure."""
import sys, json, struct, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi, sparse
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T)); from cils import unit, glb
from flame_outils import idx
from studio_serveur import repere
import chemins
D, O = Path(sys.argv[1]), Path(sys.argv[4]); O.mkdir(parents=True, exist_ok=True); R = {**dict(tenue=['p0'], taille=4096, ampleur=1.0, habits=False), **(json.loads(sys.argv[5]) if len(sys.argv) > 5 else {})}; S = int(R['taille'])
UV = np.load(chemins.donnee('mhr_lod1_uv.npz')); F = UV['faces'].astype(int); uvf = UV['texcoords'][UV['texcoord_faces']].astype(np.float64); M = np.load(D / 'morpho.npz'); B, K = M['V'].astype(np.float64), M['kp'].astype(np.float64); n = len(B)
PEAU, HAUT, BAS, CHAU = (3, 5, 6, 7, 8, 11, 12, 14, 15, 16, 17, 20, 21, 22), (23,), (13,), (9, 10, 18, 19)
def gb(x, _, s_):                                                       # flou gaussien ; grand rayon : calcule sur une image reduite (meme resultat a l'oeil, bien plus vite)
    x = np.asarray(x, np.float32); k_ = int(s_ // 5)
    if k_ < 2 or min(x.shape[:2]) < 1000: return cv2.GaussianBlur(x, (0, 0), s_, borderType=cv2.BORDER_REPLICATE)
    h_, w_ = x.shape[:2]; y_ = cv2.resize(x, (w_ // k_, h_ // k_), interpolation=cv2.INTER_AREA); return cv2.resize(cv2.GaussianBlur(y_, (0, 0), (s_ ** 2 - (k_ ** 2) / 6) ** .5 / k_, borderType=cv2.BORDER_REPLICATE), (w_, h_), interpolation=cv2.INTER_LINEAR)
def gf(x, s_): return gb(x, 0, s_[0] if isinstance(s_, tuple) else s_)
def normales(V, f=F):
    t = V[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); N = np.zeros_like(V); [np.add.at(N, f[:, k], fn) for k in range(3)]; return unit(N)
e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); A = sparse.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); L = sparse.diags(np.ravel(A.sum(1))) - A
def lisse(X, it=5):
    for _ in range(it): X = .5 * X + .5 * (A @ X) / np.maximum(np.ravel(A.sum(1)), 1).reshape(-1, *[1] * (X.ndim - 1))
    return X
# 1. tete : echelle et place (le corps reste droit, seul le haut du cou suit l'inclinaison de la tete)
X = np.load(sys.argv[2])['Xc'].astype(np.float64); o0, R0 = repere(X); H = (X - o0) @ R0; FD = np.load(chemins.CH['FLAME_ASSETS']); fF = FD['faces'].astype(int); 
t = H[fF]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); NH = np.zeros_like(H); [np.add.at(NH, fF[:, k], fn) for k in range(3)]; NH = unit(NH); NH *= np.sign((NH * (H - H.mean(0))).sum(1).mean())
oe = np.stack([H[idx('left_eyeball')].mean(0), H[idx('right_eyeball')].mean(0)]); kt = np.concatenate([oe, H[idx('left_ear')].mean(0)[None], H[idx('right_ear')].mean(0)[None]]); kb = K[[1, 2, 3, 4]]
def simil(P, Q):
    a, b = P.mean(0), Q.mean(0); u, s, v = np.linalg.svd((P - a).T @ (Q - b)); d = np.diag([1, 1, np.sign(np.linalg.det(u @ v))]); r = u @ d @ v; k = (s * np.diag(d)).sum() / ((P - a) ** 2).sum(); return k, r, b - k * a @ r
s, r, tr = simil(kb, kt); vis = np.where(B[:, 1] > K[[3, 4], 1].mean() - .06)[0]; vise = np.unique(np.concatenate([idx('face'), idx('left_ear'), idx('right_ear')])); tH = cKDTree(H[vise])
for _ in range(40): P = s * B[vis] @ r + tr; d, j = tH.query(P); g = d < np.quantile(d, .45); s, r, tr = simil(B[vis][g], H[vise][j[g]])
s_tete = s
if R.get('echelle'):                                                   # taille mesuree sur les photos (corps_echelle.py) : hauteur calee sur les yeux, profondeur sur le cou (la tete du modele de corps est plus grosse que la notre)
    cou0 = s * K[69] @ r + tr; s = float(R['echelle']); tr = kt[:2].mean(0) - s * K[[1, 2]].mean(0) @ r; tr = tr + np.array([0, 0, ((cou0 - (s * K[69] @ r + tr)) @ r.T)[2]]) @ r
if R.get('commun'):                                                    # calcul commun (corps_commun.py) : taille et accroche de la tete reglees ensemble sur les photos, tete rigide
    Zc = np.load(R['commun']); s = float(Zc['commun_taille']); assert np.abs(Zc['commun_points'] - X).max() < 1e-5, 'calcul commun fait avec une autre tete'; k_, r, tr = simil(Zc['commun_tete'].astype(float), H); assert abs(k_ - 1) < .01
    p_ = np.arctan2(r[1, 2], r[1, 1]); r = np.array([[1, 0, 0], [0, np.cos(p_), np.sin(p_)], [0, -np.sin(p_), np.cos(p_)]]); tr = H.mean(0) - Zc['commun_tete'].astype(float).mean(0) @ r; tr[0] = kt[:2, 0].mean() - s * K[[5, 6, 9, 10], 0].mean()      # corps droit : on ne garde que l'inclinaison avant-arriere
incl = float(np.degrees(np.arctan2(r[1, 2], r[1, 1]))); H = (H - tr) @ r.T; NH = NH @ r.T; V = s * B; K = s * K; B = V                      # on travaille corps debout : c'est le repere tete (yeux -> levres) qui penche, pas le cou
print(f'tete : echelle {s:.3f}, repere tete incline de {incl:.1f} deg, ecart median {1000 * np.median(d[g]):.1f} mm ; taille {100 * np.ptp(V[:, 1]):.0f} cm (relative a la tete)')
# raccord : jointure oblique sous la machoire (nuque plus haute que la gorge). Au-dessus la tete, dessous le corps ; les deux surfaces se croisent la, sans marche
kd = cKDTree(H); fb, cb = idx('face'), idx('neck'); NV0 = normales(V); NV0 *= np.sign((NV0 * (V - lisse(V, 40))).sum(1).mean()); bas = H[:, 1].min(); ymach = H[fb, 1].min()
g_ = cb[(np.abs(H[cb, 0]) < .015) & (np.abs(H[cb, 1] - (ymach - .012)) < .012)]; zg = H[g_, 2].max() if len(g_) else H[cb, 2].max(); pente = .5; coupe = lambda P: P[:, 1] - (ymach - .014 - pente * (P[:, 2] - zg))
def plan(P, kdt, Q, NQ, k=6):                                          # ecart signe a la surface voisine (moyenne de plans tangents) et sa normale
    d_, j_ = kdt.query(P, k=k); w_ = 1 / (d_ + .002) ** 2; w_ /= w_.sum(1, keepdims=True); nn = unit((NQ[j_] * w_[..., None]).sum(1)); return (((P[:, None] - Q[j_]) * NQ[j_]).sum(-1) * w_).sum(1), nn, d_[:, 0]
axe_ = np.hypot(V[:, 0], V[:, 2] - H[cb, 2].mean()); V0 = V.copy(); e_i = e[:, 0], e[:, 1]
for _ in range(6):
    cV = coupe(V); col = (axe_ < .13) & (cV > -.006) & (cV < .05); sd, nn, d = plan(V[col], kd, H, NH); bon = d < .04; i_ = np.where(col)[0][bon]; vis_ = -.005 * np.clip((cV[i_] - .001) / .009, 0, 1); dv = np.zeros_like(V); dv[i_] = V[i_] + nn[bon] * (vis_ - sd[bon])[:, None] - V0[i_]
    w_ = np.full(n, 1e-6); w_[i_] = 3.; w_[(cV < -.11) | ((cV < -.02) & (axe_ > .16))] = 3.; K_ = (sparse.diags(w_) + .02 * L @ L + .0005 * L).tocsc(); V = V0 + np.stack([spsolve(K_, w_ * dv[:, q_]) for q_ in range(3)], 1)      # deformation lisse, qui s'eteint vers les epaules
NVr = normales(V); NVr *= np.sign((NVr * (V - lisse(V, 40))).sum(1).mean()); cV = coupe(V); garde = ~((cV > .022) & (axe_ < .2) | (cV > .12)); fk = garde[F].all(1); menton = ymach
kv = cKDTree(V); cH_ = coupe(H); ic = np.where(cH_ < 0)[0]; Hn = H.copy()                                                     # col de la tete : range 4 mm sous la peau du corps
for _ in range(4): sd, nn, d = plan(Hn[ic], kv, V, NVr); Hn[ic] += nn * (-.004 * np.clip(-cH_[ic] / .010, 0, 1) - .014 * np.clip((-cH_[ic] - .015) / .03, 0, 1) - sd)[:, None]
np.savez(O / 'tete_col.npz', V=Hn @ r + tr, deplacement=np.linalg.norm(Hn - H, axis=1)); print('raccord : deplacement max du corps %.0f mm, du col de la tete %.0f mm' % (1000 * np.linalg.norm(V - V0, axis=1)[garde].max(), 1000 * np.linalg.norm(Hn - H, axis=1).max()))
for x_ in ('corps', 'haut', 'bas', 'chaussures'):
    for y_ in (*O.glob(f'{x_}.*'), *O.glob(f'{x_}_*.png')): y_.unlink()
# 2. texels
fi = np.full((S, S), -1, np.int32); ba = np.zeros((S, S, 3), np.float32)
def trame(q, shape, fn):
    h, wd = shape
    for k in range(len(q)):
        p = q[k]; x0, y0 = np.maximum(np.floor(p.min(0) - .6).astype(int), 0); x1, y1 = np.minimum(np.ceil(p.max(0) + .6).astype(int) + 1, [wd, h])
        if x1 <= x0 or y1 <= y0: continue
        a, b = p[1] - p[0], p[2] - p[0]; dt = a[0] * b[1] - a[1] * b[0]
        if abs(dt) < 1e-12: continue
        gx, gy = np.arange(x0, x1) + .5 - p[0, 0], (np.arange(y0, y1) + .5 - p[0, 1])[:, None]; u, v = (gx * b[1] - gy * b[0]) / dt, (a[0] * gy - a[1] * gx) / dt; fn(k, (slice(y0, y1), slice(x0, x1)), np.stack([1 - u - v, u, v], -1))
def pose(k, sl, b): m = (b > -.02).all(-1) & (fi[sl] < 0); fi[sl][m] = k; ba[sl][m] = b[m]
trame(uvf * S, (S, S), pose); m = fi >= 0; mi, mb = fi[m], ba[m].astype(np.float64); inter = lambda X_: np.einsum('ij,ij...->i...', mb, X_[F[mi]]); Pt = inter(V); Nt = None
lin = lambda a: (a.astype(np.float32) / 255) ** 2.2; nt = len(mi); ph = {}
for p in json.loads((D / 'photos.json').read_text(encoding='utf-8')):
    if not (D / f'{p}.npz').exists(): continue
    z = np.load(D / f'{p}.npz'); Vp = z['V'].astype(np.float64); h, wd = z['hw']; f_ = float(z['focale']); pj = lambda Y: Y[:, :2] / Y[:, 2:] * f_ + [(wd - 1) / 2, (h - 1) / 2]; im = lin(cv2.imread(str(D / f'{p}_rgb.png'))[..., ::-1]); sg = np.asarray(Image.open(D / f'{p}_seg.png')); q = pj(Vp); kz = min(1, 900 / h); zb = np.full((int(h * kz) + 1, int(wd * kz) + 1), np.inf)
    def prof(k, sl, b, Vp=Vp, zb=zb): mm = (b > -.02).all(-1); zb[sl][mm] = np.minimum(zb[sl][mm], (b @ Vp[F[k], 2])[mm])
    trame(q[F] * kz, zb.shape, prof); Nv = normales(Vp); Nv *= -np.sign(np.median((Nv * unit(Vp)).sum(1)[Vp[:, 2] < np.median(Vp[:, 2])])); Y = inter(Vp); fa = -(unit(inter(Nv)) * unit(Y)).sum(1); x = pj(Y); ok = (x[:, 0] > 1) & (x[:, 0] < wd - 2) & (x[:, 1] > 1) & (x[:, 1] < h - 2); xi = np.clip(np.round(x * kz).astype(int), 0, [zb.shape[1] - 1, zb.shape[0] - 1]); ok &= (Y[:, 2] < zb[xi[:, 1], xi[:, 0]] + .025) & (fa > .12)
    er = np.zeros_like(sg)
    for c in (PEAU, HAUT, BAS, CHAU): mc = ndi.binary_erosion(np.isin(sg, c), iterations=max(1, int(h / 700))); er[mc] = sg[mc]
    xr = np.clip(np.round(x).astype(int), 0, [wd - 1, h - 1]); cl = np.where(ok, er[xr[:, 1], xr[:, 0]], 0); co = cv2.remap(im, x[:, 0].astype(np.float32), x[:, 1].astype(np.float32), cv2.INTER_LINEAR)[:, 0] if False else np.stack([ndi.map_coordinates(im[..., c], [x[:, 1], x[:, 0]], order=1, mode='nearest') for c in range(3)], 1)
    vm = ndi.binary_erosion(sg == 3, iterations=max(1, int(h / 500))); ph[p] = dict(cl=cl, co=co, fa=fa, px=np.ptp(q[:, 1]), peau=np.median(im[vm], 0) if vm.sum() > 30 else np.full(3, np.nan), V=Vp, q=q, sg=sg, f=f_, N=Nv)
# 3. couleurs : toutes les photos ramenees a la peau de la tete
al = lin(np.asarray(Image.open(sys.argv[3]).convert('RGB'))); uvH = np.zeros((len(H), 2)); uvH[fF.ravel()] = FD['uvs'][FD['uv_faces']].reshape(-1, 2); Sa = al.shape[0]; lu = lambda g: al[((1 - uvH[g, 1]) * Sa).astype(int).clip(0, Sa - 1), (uvH[g, 0] * Sa).astype(int).clip(0, Sa - 1)]
# tete : zones non vues comblees, puis crane et nuque (cheveux projetes, coulees) ramenes a une peau unie ; visage et oreilles gardes
a8 = np.asarray(Image.open(sys.argv[3]).convert('RGB')).astype(np.float32); cv_ = a8.sum(2) > 8; _, (iy_, ix_) = ndi.distance_transform_edt(~cv_, return_indices=True); al = np.where(cv_[..., None], al, gb(al[iy_, ix_], 0, Sa / 128)); del iy_, ix_
eF = np.unique(np.sort(np.concatenate([fF[:, [0, 1]], fF[:, [1, 2]], fF[:, [2, 0]]]), 1), axis=0); AF = sparse.coo_matrix((np.ones(2 * len(eF)), (np.r_[eF[:, 0], eF[:, 1]], np.r_[eF[:, 1], eF[:, 0]])), shape=(len(H), len(H))).tocsr(); dF = np.maximum(np.ravel(AF.sum(1)), 1)
wv = np.ones(len(H)); wv[np.unique(np.concatenate([fb, idx('left_ear'), idx('right_ear'), idx('left_eyeball'), idx('right_eyeball')]))] = 0; gd = wv == 0; av_ = (np.abs(H[:, 0]) < .05) & (H[:, 2] > zg - .02) & (H[:, 1] < ymach + .02); wv[av_] = 0
for _ in range(6): wv = .4 * wv + .6 * (AF @ wv) / dF
wv = np.clip((wv - .12) / .55, 0, 1); Sw = 1024; wi_ = np.zeros((Sw, Sw), np.float32); pw = np.zeros((Sw, Sw), bool); uq = FD['uvs'][FD['uv_faces']].astype(np.float64).copy(); uq[..., 1] = 1 - uq[..., 1]
def pw_(k, sl, b): q_ = (b > -.02).all(-1); wi_[sl][q_] = (b @ wv[fF[k]])[q_]; pw[sl][q_] = True
trame(uq * Sw, (Sw, Sw), pw_); _, (iy_, ix_) = ndi.distance_transform_edt(~pw, return_indices=True); wi_ = cv2.resize(cv2.GaussianBlur(wi_[iy_, ix_], (0, 0), 3), (Sa, Sa), interpolation=cv2.INTER_LINEAR)[..., None]
f0 = lu(fb); r0 = np.median(f0[f0.sum(1) > .05], 0); gr_ = gb(np.random.default_rng(3).normal(0, 1, (Sa, Sa)), 0, Sa / 1400); gr_ /= gr_.std(); al = (al * (1 - wi_) + r0 * (1 + .03 * gr_[..., None]) * wi_).astype(np.float32); Image.fromarray((np.clip(al, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(O / 'tete_albedo.png')
face = lu(idx('face')); ref = np.median(face[face.sum(1) > .05], 0); ten = [p for p in R['tenue'] if p in ph]
# parties du corps : os le plus proche (rayon pris en compte)
bt = inter(B); os_ = [('tronc', (K[5] + K[6]) / 2 + [0, .03, 0], (K[9] + K[10]) / 2, .13)] + [x for a, b, c, d_, e_, f_, g_, h1 in ((5, 7, 62, 9, 11, 13, 15, 1), (6, 8, 41, 10, 12, 14, 18, 1)) for x in (('bras', K[a] + (K[b] - K[a]) * .12, K[b], .045), ('avant', K[b], K[c], .035), ('main', K[c] + (K[c] - K[b]) * .08, K[c] + (K[c] - K[b]) * .75, .035), ('cuisse', K[d_] - [0, .05, 0], K[e_], .085), ('jambe', K[e_], K[f_], .055), ('pied', K[f_] - [0, .035, 0], K[g_], .03))]
def seg(P, a, b): t_ = np.clip(((P - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1); return np.linalg.norm(P - a - t_[:, None] * (b - a), axis=1)
NO = ['tronc', 'bras', 'avant', 'main', 'cuisse', 'jambe', 'pied']; part = np.array([NO.index(o[0]) for o in os_])[np.stack([seg(bt, o[1], o[2]) / o[3] for o in os_]).argmin(0)]; est = lambda *x: np.isin(part, [NO.index(i) for i in x]); cote = np.where(bt[:, 0] > 0, 1., -1.)
for q in ph.values(): q['cl'] = np.where(est('main') & ~np.isin(q['cl'], (6, 15)) | est('bras', 'avant') & np.isin(q['cl'], BAS + CHAU) | est('jambe', 'pied') & np.isin(q['cl'], HAUT), 0, q['cl'])      # une main dans la poche n'est pas un pantalon
for q in ph.values(): q['peau'] = np.where(np.isfinite(q['peau']), q['peau'], ref)
for p, q in ph.items(): q['co'] = q['co'] * (np.clip(ref / np.maximum(q['peau'], 1e-3), .6, 1.7) ** .7)
ten = ten or list(ph)[:1]; mt = ph[ten[0]]; gmoy = []
for p in ten[1:]:                                                      # autres photos de la tenue : memes couleurs que la premiere, habit par habit
    q = ph[p]
    for c in (HAUT, BAS):
        a_, b_ = np.isin(mt['cl'], c) & np.isin(q['cl'], c), None
        if a_.sum() > 500: g_ = np.clip(np.median(mt['co'][a_], 0) / np.maximum(np.median(q['co'][a_], 0), 1e-3), .3, 3); gmoy.append(g_); b_ = np.isin(q['cl'], c); q['co'][b_] *= g_
    if gmoy: b_ = np.isin(q['cl'], CHAU); q['co'][b_] *= np.mean(gmoy, 0) ** .5
def fond(sel, classes, res_min=0):                                     # melange des photos : nettete, face, classe
    c, wt = np.zeros((nt, 3)), np.zeros(nt); fl = lambda x: gf(carte(x.astype(np.float32), 1)[..., 0], S / 250)[m] / np.maximum(gf(m.astype(np.float32), S / 250)[m], 1e-3)
    for r_, p in enumerate(sel): q = ph[p]; g = np.isin(q['cl'], classes); wi = g * np.clip((q['fa'] - .12) / .5, 0, 1) ** 1.5 * (q['px'] / 1000) ** 1.5; wi = g * fl(wi) * np.clip((fl(g) - .35) / .5, .001, 1) + 1e-9 * g; c += q['co'] * wi[:, None]; wt += wi
    return c / np.maximum(wt, 1e-12)[:, None], wt > 1e-10
def complete(co, vu, zone, jeu, dos=False):
    """Partie non vue d'un habit : on deroule chaque partie autour de son os et on replie en miroir ce qui est vu, a la meme hauteur."""
    if vu.sum() < 50: return np.where(zone[:, None], jeu, co)
    lum = co.mean(1); med = np.median(lum[vu]); src = vu & (lum > .4 * med) if dos else vu; src &= flo(src, 350) > .7; c = co.copy(); c[zone & ~vu] = jeu; HB, TB = 900, 720
    grp = np.where(part == 0, 0, np.where(est('bras', 'avant'), 1, np.where(est('main'), 2, np.where(est('cuisse', 'jambe'), 3, 4)))) * 2 + (cote > 0)
    grp[part == 0] = 0
    for g in np.unique(grp[zone]):
        i_ = np.where(zone & (grp == g))[0]; si = i_[src[i_]]
        if len(si) < 200:
            o_ = np.where(src & (grp == (g ^ 1)))[0] if g > 1 else []
            if len(o_) < 200: continue
            si = o_; mir = True
        else: mir = False
        P = bt[i_]; Q = bt[si] * ([-1, 1, 1] if mir else [1, 1, 1]); ax = P.mean(0); u_ = np.array([0, 1., 0]) if g in (0, 1, 6, 7, 8, 9) else unit((K[41] - K[6] if g % 2 == 0 else K[62] - K[5])[None])[0]
        def cyl(X):                                                    # hauteur le long de l'os, angle autour du centre de la section (0 = devant)
            t_ = (X - ax) @ u_; b_ = np.clip(((t_ - t0) / (t1 - t0) * 59), 0, 58.999); k_ = b_.astype(int); f_ = (b_ - k_)[:, None]; ce = cen[k_] * (1 - f_) + cen[k_ + 1] * f_; D_ = X - ce; D_ -= (D_ @ u_)[:, None] * u_; e2 = unit((np.array([0, 0, 1.]) - u_[2] * u_)[None])[0]; e1 = np.cross(u_, e2); return t_, np.arctan2(D_ @ e1, D_ @ e2)
        t_ = (P - ax) @ u_; t0, t1 = t_.min(), t_.max() + 1e-6; kb_ = ((t_ - t0) / (t1 - t0) * 59.999).astype(int); cen = np.stack([(np.bincount(kb_, P[:, q_], 60) / np.maximum(np.bincount(kb_, minlength=60), 1)) for q_ in range(3)], 1); vid = np.bincount(kb_, minlength=60) < 5; cen[vid] = ax + ((np.where(vid)[0] + .5) / 60 * (t1 - t0) + t0)[:, None] * u_; cen = ndi.gaussian_filter1d(cen, 2, axis=0, mode='nearest')
        tv, av = cyl(Q); hi = ((tv - t0) / (t1 - t0) * (HB - 1)).clip(0, HB - 1).astype(int); ai = ((av + np.pi) / (2 * np.pi) * (TB - 1)).astype(int); nb_ = np.zeros((HB, TB)); np.add.at(nb_, (hi, ai), 1); G = np.zeros((HB, TB, 3))
        for q_ in range(3): np.add.at(G[..., q_], (hi, ai), co[si, q_])
        ple = nb_ > 0; G[ple] /= nb_[ple][:, None]; fe = ndi.binary_closing(np.pad(ple, 8), iterations=6)[8:-8, 8:-8]; ii = ndi.distance_transform_edt(~ple, return_distances=False, return_indices=True); G = G[ii[0], ii[1]]; th = (np.arange(TB) + .5) / TB * 2 * np.pi - np.pi; out = np.full((HB, TB), -1.); bo = np.full((HB, 2, 2), np.nan)
        deux = (g == 0) and dos                                         # haut ouvert devant : un pan de chaque cote
        for h_ in range(HB):
            for k_, dm in enumerate((th < 0, th >= 0) if deux else (np.ones(TB, bool),)):
                w_ = th[fe[h_] & dm]
                if len(w_) > 12: bo[h_, k_] = np.quantile(w_, [.04, .96])
        for k_ in range(2 if deux else 1):
            for e_ in range(2):
                y0 = bo[:, k_, e_]; ok_ = np.isfinite(y0)
                if ok_.sum() < 5: continue
                bo[:, k_, e_] = ndi.gaussian_filter1d(ndi.median_filter(np.interp(np.arange(HB), np.where(ok_)[0], y0[ok_]), 61, mode='nearest'), 12, mode='nearest')
        if deux and np.isnan(bo[:, 0]).all(): bo[:, 0] = -bo[:, 1][:, ::-1]
        if deux and np.isnan(bo[:, 1]).all(): bo[:, 1] = -bo[:, 0][:, ::-1]
        a = i_[~src[i_]]; a = a[~vu[a] | (lum[a] <= .4 * med) & ~vu[a]]; ta, aa = cyl(bt[a]); hf = ((ta - t0) / (t1 - t0) * (HB - 1)).clip(0, HB - 1); B_ = bo[hf.astype(int), ((aa >= 0).astype(int) if deux else 0)]; la = np.maximum(B_[:, 1] - B_[:, 0], .15)
        if not deux: aa = np.where(aa - B_.mean(1) > np.pi, aa - 2 * np.pi, np.where(aa - B_.mean(1) < -np.pi, aa + 2 * np.pi, aa))
        z_ = np.mod(aa - B_[:, 0], 2 * la); z_ = np.where(z_ > la, 2 * la - z_, z_) + B_[:, 0]; x_ = ((z_ + np.pi) / (2 * np.pi) * (TB - 1)).clip(0, TB - 1); c[a] = np.stack([ndi.map_coordinates(G[..., q_], [hf, x_], order=1, mode='nearest') for q_ in range(3)], 1)
    w_ = np.clip(flo(vu, 450) * 2 - 1, 0, 1)[:, None] * vu[:, None]; return c * (1 - w_) + co * w_ if False else np.where(vu[:, None], co, c)
def carte(x, ch=3): q = np.zeros((S, S, ch), np.float32); q[m] = x.reshape(nt, ch); return q
d_, (iy, ix) = ndi.distance_transform_edt(~m, return_indices=True)
def bords_uv(q, it=12):                                                # marge autour des ilots UV
    return np.where(((d_ < it) & ~m)[..., None], q[iy, ix], q)
flo = lambda x, t_=600: gf(bords_uv(carte(x.astype(np.float32), 1), 24)[..., 0], S / t_)[m]
yt = bt[:, 1]; kl = np.zeros(nt, int)
if R['habits']:
    # classe de la tenue : vote des photos, complete a la meme hauteur ; le pantalon passe sous le haut, le dos est ferme
    Nn = normales(V); Nn *= np.sign((Nn * (V - lisse(V, 40))).sum(1).mean()); Nt = inter(Nn); vote = np.zeros((nt, 4), np.float32)
    for r_, p in enumerate(ten):
        q = ph[p]
        for k, c in enumerate((PEAU, HAUT, BAS, CHAU)): vote[:, k] += np.isin(q['cl'], c) * np.clip(q['fa'], 0, 1) * (1.5 if r_ == 0 else 1)
    su = vote.sum(1) > .12; kl = vote.argmax(1); vus = [su & (kl == k) for k in range(4)]; ech = np.random.default_rng(1).choice(np.where(su)[0], min(su.sum(), 80000), replace=False); a = np.where(~su)[0]; cle = lambda i: np.stack([np.abs(bt[i, 0]), 1.5 * bt[i, 1], .3 * bt[i, 2], .03 * cote[i], .3 * (part[i] > 0) + .3 * (part[i] > 3)], 1); _, j = cKDTree(cle(ech)).query(cle(a), k=25, workers=-1); kl[a] = np.stack([(kl[ech][j] == k).mean(1) for k in range(4)], 1).argmax(1)
    tr_ = part == 0; haut_ = (kl == 1) & ~est('main', 'jambe', 'pied'); yt = bt[:, 1]
    if (vus[1] & tr_).sum() > 500:                                         # dos du haut : de l'ourlet (vu sur les cotes) au col
        cot = vus[1] & (np.abs(bt[:, 0]) > .07) & est('tronc', 'cuisse'); yo_ = np.quantile(yt[cot if cot.sum() > 200 else vus[1] & tr_], .02); haut_ |= est('tronc', 'cuisse') & (Nt[:, 2] < .25) & (yt > yo_) & (yt < K[[5, 6], 1].mean() + .035); haut_ &= ~(est('tronc', 'cuisse') & (yt < yo_))
    bas_ = np.zeros(nt, bool); ch_ = est('pied', 'jambe') & (kl == 3)
    if vus[2].sum() > 500: yb, yh = np.quantile(yt[vus[2] & est('cuisse', 'jambe', 'pied')], .015), np.quantile(yt[vus[2] & (np.abs(bt[:, 0]) < .12)], .985); yb = max(yb, K[[13, 14], 1].mean() - .03); bas_ = est('tronc', 'cuisse', 'jambe', 'pied') & (yt < yh) & (yt > yb)
    haut_ = flo(flo(haut_, 130) > .5); bas_ = flo(bas_); ch_ = flo(flo(ch_, 200) > .5); alp = np.stack([1 - np.maximum(np.maximum(haut_, bas_), ch_), haut_, bas_, ch_], 1); kl = alp.argmax(1)
# 4. corps : peau vue, peau generique (bras, mains, jambes, cou), sous-couche unie ailleurs
bras = est('bras', 'avant', 'main'); peaugen = bras | est('jambe', 'pied') | (yt > K[[5, 6], 1].mean() - .03)
eg = lambda x, g: gb(carte(x * g[:, None]), (0, 0), S / 70)[m] / np.maximum(gb(g_ := carte(g.astype(np.float32), 1)[..., 0], (0, 0), S / 70)[m], 1e-3)[:, None]
tons = [np.median(q['co'][np.isin(q['cl'], (6, 7, 11, 15, 16, 20))], 0) for q in ph.values() if np.isin(q['cl'], (6, 7, 11, 15, 16, 20)).sum() > 3000]; tp = .35 * np.median(tons, 0) + .65 * ref if tons else ref
fe_ = np.clip((yt - (K[[5, 6], 1].mean() - .06)) / .14, 0, 1)[:, None]; tp_ = tp * (1 - fe_) + ref * fe_                  # teinte : celle du visage au cou, celle des bras plus bas
eg2 = lambda x, g: gb(carte(x * g[:, None]), 0, S / 150)[m] / np.maximum(gb(carte(g.astype(np.float32), 1)[..., 0], 0, S / 150)[m], 1e-3)[:, None]
for q in ph.values():                                                  # chaque photo : ombres larges retirees, teinte commune, defauts ecartes
    g = np.isin(q['cl'], PEAU)
    if g.sum() > 200: lo = eg2(q['co'], g); q['co'] = np.where(g[:, None], q['co'] * np.clip(tp_ / np.maximum(lo, 1e-3), .3, 4), q['co']); lr = np.log(np.maximum(q['co'].mean(1), 1e-4) / tp_.mean(1)); q['cl'] = np.where(g & (np.abs(lr) > np.where(part == 0, .22, .45)), 0, q['cl'])
for p in ten:
    q = ph[p]
    for c in (HAUT, BAS, CHAU):
        g = np.isin(q['cl'], c); lu_ = q['co'].mean(1)
        if g.sum() < 500: continue
        g &= lu_ > .4 * np.median(lu_[g]); md = np.median(mt['co'][np.isin(mt['cl'], c) & (mt['co'].mean(1) > .4 * np.median(mt['co'][np.isin(mt['cl'], c)].mean(1)))], 0) if np.isin(mt['cl'], c).sum() > 500 else np.median(q['co'][g], 0); lo = eg(q['co'], g); q['co'] = np.where(g[:, None], q['co'] * np.clip(md / np.maximum(lo, 1e-3), .3, 3.5) ** .85, q['co'])
cp, vp = fond(list(ph), PEAU); vp &= bras | (kl == 0); cp = np.clip(cp, .6 * tp_, 1.35 * tp_); br = gf(np.random.default_rng(0).normal(0, 1, (S, S)), S / 1400); br = (br / br.std())[m]; cp = .25 * cp + .75 * cp.mean(1, keepdims=True) * tp_ / tp_.mean(1, keepdims=True); gen = tp_ * (1 + .025 * br)[:, None]; f_ = np.clip(flo(vp, 250) * 1.6 - .6, 0, 1)[:, None] * vp[:, None]; cp = cp * f_ + gen * (1 - f_)
sous = np.array([.30, .30, .32]) * (1 + .03 * br)[:, None]; montre = np.clip((flo(peaugen, 500) - .35) / .3, 0, 1)[:, None]; corps = cp * montre + sous * (1 - montre)
# a la jointure : couleur de la tete au meme endroit, fondue sur 5 cm
cPt = coupe(Pt); bh = np.where((np.abs(cH_) < .02) & (np.hypot(H[:, 0], H[:, 2] - H[cb, 2].mean()) < .12))[0]; cb_ = lu(bh); ok_ = cb_.sum(1) > .05; cb_ = np.where(ok_[:, None], cb_, ref); pr_ = np.where((cPt > -.06) & (np.hypot(Pt[:, 0], Pt[:, 2] - H[cb, 2].mean()) < .16))[0]; d_j, j_ = cKDTree(H[bh]).query(Pt[pr_], k=24); w_ = 1 / (d_j + .012) ** 2; w_ /= w_.sum(1, keepdims=True); cj = (cb_[j_] * w_[..., None]).sum(1); fu = np.clip(1 + cPt[pr_] / .05, 0, 1); fu = (fu * fu * (3 - 2 * fu))[:, None]; lo_ = eg2(corps, np.ones(nt, bool))[pr_]; corps[pr_] = corps[pr_] * (1 - fu) + corps[pr_] * np.clip(cj / np.maximum(lo_, 1e-3), .4, 2) * fu
u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); g8 = lambda x: u8(np.clip(x, 0, 1) ** (1 / 2.2))
def mode_glb(p, decoupe):                                              # corps opaque, habits decoupes net (pas de transparence a trier)
    b = p.read_bytes(); n_ = struct.unpack('<I', b[12:16])[0]; g_ = json.loads(b[20:20 + n_]); mt_ = g_['materials'][0]; mt_['alphaMode'] = 'MASK' if decoupe else 'OPAQUE'
    if decoupe: mt_['alphaCutoff'] = .5
    mt_['doubleSided'] = decoupe; j_ = json.dumps(g_).encode(); j_ += b' ' * (-len(j_) % 4); r_ = b[20 + n_:]; p.write_bytes(struct.pack('<III', 0x46546C67, 2, 20 + len(j_) + len(r_)) + struct.pack('<II', len(j_), 0x4E4F534A) + j_ + r_)
def fond_normales(N_):                                                 # a la jointure : meme normale que la tete, pour que l'eclairage ne marque pas la ligne
    _, nn, _ = plan(V, kd, H, NH); w_ = np.clip(1 + cV / .035, 0, 1) * (axe_ < .14); return unit(N_ * (1 - w_[:, None]) + (nn @ r) * w_[:, None])
def sauve(nom, rgb, al_, ro, V_, f_):
    q = bords_uv(carte(rgb)); r_ = bords_uv(carte(ro, 1)); rg = g8(q); rg = np.dstack([rg, u8(al_)]) if al_ is not None else rg; Image.fromarray(rg).save(O / f'{nom}_couleur.png'); Image.fromarray(u8(r_[..., 0])).save(O / f'{nom}_roughness.png'); mr = np.zeros((S // 2, S // 2, 3), np.uint8); mr[..., 1] = cv2.resize(u8(r_[..., 0]), (S // 2, S // 2)); Image.fromarray(mr).save(O / '_mr.png')
    lu_ = gb(q.mean(-1), (0, 0), S / 2000); hp = np.clip((lu_ - gb(lu_, (0, 0), S / 120)) / (lu_ + .08), -.4, .4) * m; gx, gy = cv2.Sobel(hp, -1, 1, 0), cv2.Sobel(hp, -1, 0, 1); ex = .9 if al_ is not None else .25; nm = unit(np.dstack([-gx * ex, gy * ex, np.ones_like(gx)])); Image.fromarray(u8(nm * .5 + .5)).resize((min(S, 2048),) * 2, Image.LANCZOS).save(O / f'{nom}_normal.png')      # plis : relief tire de la photo (approche)
    c_ = f_.ravel(); key = np.stack([c_, UV['texcoord_faces'][FI[nom]].ravel()], 1); un, inv = np.unique(key, axis=0, return_inverse=True); uvv = UV['texcoords'][un[:, 1]].astype(np.float64); V_ = V_ @ r + tr; N_ = normales(V_, F if nom == 'corps' else F[:, ::1] if sgn > 0 else F[:, ::-1]); N_ = fond_normales(N_) if nom == 'corps' else N_; Pe = V_[un[:, 0]]; glb(O / f'{nom}.glb', Pe, N_[un[:, 0]], np.stack([uvv[:, 0], 1 - uvv[:, 1]], 1), inv.reshape(-1, 3), O / f'{nom}_couleur.png', O / f'{nom}_normal.png', O / '_mr.png', nom); (O / '_mr.png').unlink(); mode_glb(O / f'{nom}.glb', al_ is not None)
    np.savez_compressed(O / f'{nom}.npz', V=V_, f=f_, uv=uvf[FI[nom]])
NV = normales(V); sgn = np.sign((NV * (V - lisse(V, 40))).sum(1).mean()); FI = {'corps': np.where(fk)[0]}; print('normales', sgn)
sauve('corps', corps, None, .48 * montre[:, 0] + .85 * (1 - montre[:, 0]), V, F[fk] if sgn > 0 else F[fk][:, ::-1])
# 5. habits : coque deformee pour suivre la silhouette de la tenue sur les photos
bil = {}; NV = NV * sgn
for nom, k, cls, base in () if not R['habits'] else (('chaussures', 3, CHAU, .004), ('bas', 2, BAS, .006), ('haut', 1, HAUT, .011)):
    ft = np.bincount(mi, weights=alp[:, k], minlength=len(F)) / np.maximum(np.bincount(mi, minlength=len(F)), 1); fs = np.where((ft > .02) & fk)[0]
    if len(fs) < 60: continue
    dans = np.zeros(n, bool); dans[F[fs].ravel()] = True; som, nb = np.zeros(n), np.zeros(n)
    for p in ten:                                                      # sommets de contour : distance jusqu'au bord de l'habit dans l'image
        q = ph[p]; gs = np.isin(q['sg'], cls); pos = unit(q['V']); face = (q['N'] * pos).sum(1); c_ = np.where(dans & (np.abs(face) < .30))[0]; dir2 = q['N'][c_, :2]; ln = np.linalg.norm(dir2, axis=1); c_ = c_[ln > .8]; dir2 = unit(q['N'][c_, :2]); pxm = q['f'] / q['V'][c_, 2]; h, wd = gs.shape; pas = np.arange(-.01, .16, .003); xy = q['q'][c_][:, None] + dir2[:, None] * pas[None, :, None] * pxm[:, None, None]; xi = np.round(xy).astype(int); ins = (xi[..., 0] >= 0) & (xi[..., 0] < wd) & (xi[..., 1] >= 0) & (xi[..., 1] < h); va = np.where(ins, gs[xi[..., 1].clip(0, h - 1), xi[..., 0].clip(0, wd - 1)], False); deb = va[:, :7].any(1); fin = np.array([(lambda z_: pas[z_.max()] if len(z_) else 0)(np.where(np.cumsum(~va[i] & (pas > .01)) == 0)[0]) for i in range(len(c_))]); bon = deb & (fin < .15) & ins.all(1)
        som[c_[bon]] += fin[bon].clip(0, .12); nb[c_[bon]] += 1
    con = nb > 0; dsl = np.where(con, som / np.maximum(nb, 1), base); wc = np.where(con, 1., .015) * dans + 1e-4; off = spsolve((sparse.diags(wc) + 1.2 * L @ L * .08 + .6 * L).tocsc(), wc * np.where(dans, dsl, base)); off = np.maximum(off * R['ampleur'], base) if nom != 'chaussures' else np.clip(off, base, .02)
    pv = np.array([NO.index(o[0]) for o in os_])[np.stack([seg(V, o[1], o[2]) / o[3] for o in os_]).argmin(0)]; off = lisse(np.minimum(off, np.array([.07, .032, .03, .02, .07, .075, .06])[pv]), 8); N2 = unit(lisse(NV, 25)); V2 = V + N2 * off[:, None]; V2 = np.where(dans[:, None], .5 * V2 + .5 * lisse(V2, 4), V2); V2 = V2 + N2 * np.maximum(base * .7 - ((V2 - V) * N2).sum(1), 0)[:, None]
    co, vu = fond(ten, cls); co = complete(co, vu, alp[:, k] > .01, np.median(co[vu], 0) if vu.any() else sous[0], nom == 'haut'); co = co * min(1, .80 / np.quantile(co[alp[:, k] > .5].mean(1), .98)); a_ = np.clip((bords_uv(carte(alp[:, k], 1))[..., 0] - .5) * S / 400 + .5, 0, 1); FI[nom] = fs; sauve(nom, co, a_, np.full(nt, .82 if nom != 'chaussures' else .6), V2, F[fs] if sgn > 0 else F[fs][:, ::-1]); bil[nom] = dict(triangles=len(fs), vu_pct=round(100 * float(vu[alp[:, k] > .5].mean())), ampleur_max_mm=round(1000 * float(off[dans].max())))
print('peau vue sur les bras', round(100 * float(vp[bras].mean())), '%'); print('OK corps, habits :', bil); (O / 'corps.json').write_text(json.dumps(dict(reglages=R, habits=bil, echelle=float(s), inclinaison=incl, rotation=r.tolist(), centre=((V.max(0) + V.min(0)) / 2 @ r + tr).tolist(), hauteur=float(np.ptp(V[:, 1]))), indent=1))
