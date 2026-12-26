"""Cils en bandes texturees (alpha, normale, glossiness/roughness) posees sur le bord des paupieres de la tete FLAME au repos. worker.
usage : cils.py <cam_tete_repos.npz> <albedo.png> <dossier sortie> [reglages json : haut_mm, bas_mm, densite, epaisseur, courbure, mascara]
Ecrit cils.npz (repere tete), cils.glb, cils_{couleur,alpha,normal,glossiness,roughness}.png, cils.json. Forme plausible, pas copiee cil par cil."""
import sys, json, struct, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T))
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
REG = dict(haut_mm=9.5, bas_mm=4.8, densite=1.0, densite_bas=1.0, epaisseur_bas=.85, irregulier=.5, epaisseur=1.0, courbure=1.0, mascara=False); LT, HR = 2048, 512      # atlas : 4 rangees (haut A, haut B, bas A, bas B)


def dessine(nb, haut, graine, ep, pxmm, pymm, ir=0.):
    """une rangee de l'atlas : alpha, normale (tangente), glossiness. v=0 racine. u : coin interieur -> exterieur"""
    r = np.random.default_rng(graine); al = np.zeros((HR, LT), np.float32); nx = np.zeros_like(al); gl = np.full_like(al, .35)
    u0 = np.sort((np.arange(nb) + r.uniform(-.38, .38, nb)) / nb).clip(.012, .985); tf = u0 * .97 + .015
    long = np.interp(tf, [0, .12, .45, .75, .92, 1], [.26, .40, .60, .86, 1., .80] if haut else [.62, .72, .88, 1., .92, .6]) * r.normal(.93 - .08 * ir, .09 + .11 * ir, nb).clip(.6 - .25 * ir, 1.04)
    ev = np.interp(tf, [0, .25, .6, 1], [-1.8, -.3, 2., 5.2] if haut else [-1., -.2, .9, 2.2]) + r.normal(0, .45 + .5 * ir, nb)             # eventail (mm au bout)
    g = np.cumsum(r.random(nb) < (.34 if haut else .33)); bout = u0 * LT + ev * pxmm
    for k in np.unique(g):
        m = g == k
        if m.sum() > 1: bout[m] += np.clip((bout[m].mean() - bout[m]) * r.uniform(.55, .95), *((-1.3 * pxmm, 1.3 * pxmm) if haut else (-.9 * pxmm, .9 * pxmm)))                                              # petites touffes : pointes qui se rejoignent
    xs = np.arange(LT) + .5; op = r.uniform(.6, 1., nb)
    for i in r.permutation(nb):
        h = min(long[i], .985) * HR; v = np.arange(int(h)) + .5; s = v / h; c = u0[i] * LT + (bout[i] - u0[i] * LT) * s ** 1.55 + r.normal(0, .18) * pxmm * np.sin(np.pi * s)
        hw = .5 * pxmm * .20 * ep * r.uniform(.8, 1.15) * np.clip(1.08 - s, 0, 1) ** .75 * (np.interp(s, [0, .10, .30, 1], [3.6, 3.0, 1.15, .85]) if haut else np.interp(s, [0, .06, 1], [.75, 1, 1])) + .25
        if haut: hw = hw * np.interp(tf[i], [0, .3, .6, 1], [.62, .85, 1., 1.05])                  # plus fins cote nez
        lo, hi = int(max(c.min() - hw.max() - 2, 0)), int(min(c.max() + hw.max() + 3, LT))
        d = xs[None, lo:hi] - c[:, None]; a = np.clip(hw[:, None] - np.abs(d) + .5, 0, 1) * np.clip(hw[:, None] * 2, 0, 1) * np.clip((1 - s[:, None]) * 14, 0, 1) * (1. if haut else (.78 - .42 * s[:, None]) * op[i]); rg = slice(0, len(v)); m = a > .02
        z = al[rg, lo:hi]; w = np.where(m, a, 0); nx[rg, lo:hi] = nx[rg, lo:hi] * (1 - w) + np.clip(d / hw[:, None], -1, 1) * .85 * w; gl[rg, lo:hi] = gl[rg, lo:hi] * (1 - w) + (.72 - .22 * np.abs(d / hw[:, None]).clip(0, 1)) * w; al[rg, lo:hi] = np.maximum(z, a)
    return al, nx, gl


def atlas(R, mm):
    ep = R['epaisseur'] * (1.45 if R['mascara'] else 1.); A, X, G = [], [], []
    for haut, nb, gr in ((1, 74, 3), (1, 66, 11), (0, 52, 23), (0, 42, 31)):
        a, x, g = dessine(int(nb * R['densite'] * (1. if haut else R['densite_bas'])), haut, gr, ep * (1. if haut else R['epaisseur_bas']), LT / mm, HR / (R['haut_mm'] if haut else R['bas_mm']), R['irregulier']); A.append(a); X.append(x); G.append(g)
    A, X, G = (np.concatenate(v, 0)[::-1] for v in (A, X, G))                     # image : v vers le haut
    return A, np.stack([X, np.zeros_like(X), np.sqrt(np.maximum(1 - X ** 2, .05))], -1), G


PAUP = {1: ([263, 466, 388, 387, 386, 385, 384, 398, 362], [249, 390, 373, 374, 380, 381, 382]), -1: ([33, 246, 161, 160, 159, 158, 157, 173, 133], [7, 163, 144, 145, 153, 154, 155])}     # contour MediaPipe : coin exterieur -> interieur, puis bas


def fond_lisse(zs, o, p, c, r):
    """relief zs (cartes de face, pas p) ramene sur le globe (c, r). La peau des paupieres le soulevait de plusieurs millimetres, si raide qu'on en voyait l'envers gris sous l'iris. Pour un maillage dont la peau est deja ouverte devant l'oeil ; vers les coins, hors du globe, le relief reste"""
    y, x = np.mgrid[:zs.shape[0], :zs.shape[1]]; d = np.hypot((x + .5) * p + o[0] - c[0], (y + .5) * p + o[1] - c[1]); a = .75 * r; k = np.sqrt(r * r - a * a); s = c[2] + np.where(d < a, np.sqrt(np.maximum(r * r - d * d, 0)), k - (d - a) * a / k)
    return s + ndi.gaussian_filter(np.clip(zs - s, .00005, .0009 + np.maximum(d - a, 0) * 1.6), .00045 / p)


def ouverture(V, F, globe):
    """cartes de face (50 microns) autour d'un oeil : globe visible, ouverture en amande jusqu'aux deux coins (contour des paupieres), relief a l'interieur.
    Le globe seul ne va pas jusqu'au coin interne : la peau FLAME y bouche l'oeil, sans cette union il parait rond et trop court."""
    from flame_outils import reperes
    c = V[globe].mean(0); p = 5e-5; n = int(.056 / p); o = c[:2] - .028; zo, zp = np.full((n, n), -9.), np.full((n, n), -9.); b = np.zeros(len(V), bool); b[globe] = True
    for tri in F:
        q = (V[tri, :2] - o) / p
        if (q.max(0) < 0).any() or (q.min(0) > n).any() or V[tri, 2].max() < c[2] - .004: continue
        x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, n)
        e1, e2 = q[1] - q[0], q[2] - q[0]; dt = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(dt) < 1e-9 or x1 <= x0 or y1 <= y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - q[0, 0], np.arange(y0, y1) + .5 - q[0, 1]); u = (gx * e2[1] - gy * e2[0]) / dt; v = (e1[0] * gy - e1[1] * gx) / dt; m = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
        zz = V[tri[0], 2] * (1 - u - v) + V[tri[1], 2] * u + V[tri[2], 2] * v; z = (zo if b[tri].all() else zp)[y0:y1, x0:x1]; z[m] = np.maximum(z[m], zz[m])
    vu = ndi.binary_opening((zo > zp) & (zo > -8), iterations=4); lb, k = ndi.label(vu)
    if not k: return None
    vu = ndi.binary_fill_holes(lb == 1 + np.argmax(ndi.sum(vu, lb, range(1, k + 1)))); sx = 1 if c[0] > 0 else -1; h, bas = PAUP[sx]; C = (reperes(V, list(h) + list(bas))[:, :2] - o) / p; H, B = C[:len(h)], C[[0, *range(len(h), len(C)), len(h) - 1]]
    from scipy.interpolate import PchipInterpolator
    x = np.arange(n) + .5; f = lambda Q: (lambda q: PchipInterpolator(q[:, 0] + np.arange(len(q)) * 1e-6, q[:, 1], extrapolate=False)(x))(Q[np.argsort(Q[:, 0])]); yh, yb = f(H), f(B); y = np.arange(n)[:, None] + .5
    am = np.nan_to_num((y <= np.maximum(yh, yb)[None]) & (y >= np.minimum(yh, yb)[None])).astype(bool); ouv = ndi.binary_opening(ndi.binary_fill_holes(vu | am), iterations=2) | am
    zs = np.where(vu, zo, np.maximum(zp, zo) + .0004); zs[~ndi.binary_dilation(ouv, iterations=16) | (zs < -8)] = np.nan; i = ndi.distance_transform_edt(np.isnan(zs), return_distances=False, return_indices=True); zs = ndi.gaussian_filter(ndi.maximum_filter(zs[tuple(i)], 13), 4)      # au-dessus de la peau partout : sinon elle perce par points
    return dict(o=o, p=p, n=n, zo=zo, zp=zp, vu=vu, ouv=ouv, zs=zs, sx=sx)


HAUT_PX = 9      # x 50 microns : le detecteur pose le bord du haut environ 0,3 mm trop bas (racine des cils sombre)


def effile(R, sx, dehors=(.9, .7), long=(2.2, 2.0)):
    """les deux paupieres se rejoignent en pointe : coin interieur un peu plus bas, coin exterieur ou la paupiere du haut finit sur celle du bas (mm)"""
    H, B = (P[np.argsort(sx * P[:, 0])].copy() for P in R); s = lambda q: np.clip(q, 0, 1) ** 2 * (3 - 2 * np.clip(q, 0, 1))
    for k, (ext, lo) in enumerate(zip(dehors, long)):
        i = 0 if k == 0 else -1; sg = (-1 if k == 0 else 1) * sx; h, b = H[i].copy(), B[i].copy(); a = .30 if k == 0 else .35; tip = a * h + (1 - a) * b; tip[0] += sg * ext / 1000
        N = []
        for P in (H, B):
            d = np.abs(P[:, 0] - P[i, 0]) * 1000; w = s(1 - d / lo)[:, None] ** 1.3; Q = P + w * (tip - P[i]) * [.55, 1, 1]; t = np.linspace(0, 1, 14)[1:, None]; e = Q[i] + (tip - Q[i]) * t; N.append(np.concatenate([e[::-1], Q]) if i == 0 else np.concatenate([Q, e]))
        H, B = N
    r = []
    for P, orig in ((H, R[0]), (B, R[1])): r.append(P if sx * (orig[-1, 0] - orig[0, 0]) > 0 else P[::-1])
    return r


def bords(V, F, globe, peau):
    """bord visible des paupieres d'un oeil, vu de face : racines haut et bas (coin interieur -> exterieur), mm reels"""
    E = ouverture(V, F, globe)
    if E is None: return None
    vu, zp, o, p, n = E['ouv'], E['zp'], E['o'], E['p'], E['n']; col = np.where(vu.any(0))[0]; yb = vu[:, col].argmax(0); yh = n - 1 - vu[::-1, col].argmax(0); R = []
    for y, s in ((yh, 1), (yb, -1)):
        e = np.stack([zp[np.clip(y + s * d, 0, n - 1), col] for d in (4, 6, 9, 12)]); z = np.where(e > -8, e, np.nan); z = np.nanmedian(z, 0); ok = np.isfinite(z); z = np.interp(col, col[ok], z[ok])
        P = np.stack([o[0] + (col + .5) * p, o[1] + (y + .5 + s * (HAUT_PX if s > 0 else 3)) * p, z], 1); P = np.stack([ndi.gaussian_filter1d(P[:, j], 14, mode='nearest') for j in range(3)], 1); R.append(P)
    return effile(R, 1 if R[0][:, 0].mean() > 0 else -1)


def courbe(P, t):
    l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]; return np.stack([np.interp(t * l[-1], l, P[:, j]) for j in range(3)], 1), l[-1]


def construire(V, F, masques, R):
    """bandes : 3 en haut, 2 en bas par oeil. Retour sommets, normales, uv, faces, numero de bande, courbes des paupieres"""
    Ps, Ns, Us, Fs, Bs, C = [], [], [], [], [], {}; nu, nv = 48, 9; tot = 0
    for s, sx in (('left', 1), ('right', -1)):
        b = bords(V, F, masques[s], None)
        if b is None: continue
        C[s] = b; E = ouverture(V, F, masques[s]); zp = np.where((E['zp'] > -8) & ~E['ouv'], E['zp'], np.nan); i_ = ndi.distance_transform_edt(np.isnan(zp), return_distances=False, return_indices=True); zp = ndi.gaussian_filter(zp[tuple(i_)], 2)
        peau = lambda A: ndi.map_coordinates(zp, [(A[..., 1] - E['o'][1]) / E['p'] - .5, (A[..., 0] - E['o'][0]) / E['p'] - .5], order=1, mode='nearest')
        for haut in (1, 0):
            P = b[0] if haut else b[1]; P = P if sx > 0 else P[::-1]                # x croissant = vers l'exterieur pour l'oeil gauche
            L0 = (R['haut_mm'] if haut else R['bas_mm']) / 1000
            for bande, (rang, a0, a1, rec, ech) in enumerate(((0, -2, 80, 0., 1.), (1, 8, 90, .0004, .95), (0, -8, 70, .0001, .85)) if haut else ((2, -30, -78, 0., 1.), (3, -36, -84, .0003, .9))):
                dt = .006 * bande; t = np.linspace(.17 + dt, .985 + dt * .5, nu).clip(0, 1) if haut else np.linspace(.20 + dt, .95, nu); rac, lg = courbe(P, t)
                tg = unit(np.gradient(rac, axis=0)); av = unit(np.array([0, 0, 1.]) * np.ones_like(tg) + np.array([sx * .30, 0, 0]) * np.clip((np.linspace(0, 1, nu)[:, None] - .45) * 2, -.5, 1)); av = unit(av - tg * (av * tg).sum(1, keepdims=True) * .6)
                vh = unit(np.cross(av, tg)); vh = vh * np.sign(vh[:, 1:2]); an = np.radians(a0 + (a1 - a0) * (np.linspace(0, 1, nv) ** .9) * R['courbure']); ds = L0 * ech / (nv - 1); Q = [rac + av * rec + vh * (.0003 if haut else .0002)]
                for k in range(1, nv): a = (an[k] + an[k - 1]) / 2; Q.append(Q[-1] + ds * (np.cos(a) * av + np.sin(a) * vh))
                Q = np.stack(Q, 1); Q[..., 2] = np.maximum(Q[..., 2], peau(Q) + np.linspace(.0002, .0008, nv)[None]); Q[..., 2] = ndi.gaussian_filter1d(Q[..., 2], 1, axis=0); du = np.gradient(Q, axis=0); dv = np.gradient(Q, axis=1); n = unit(np.cross(du, dv)); n *= np.sign(n[..., 2:].mean() or 1)
                uu = np.linspace(0, 1, nu); uu = uu if bande != 2 else np.clip(uu * .93 + .035, 0, 1); vv = (rang + np.linspace(.004, .985, nv)) / 4
                i = np.arange(nu * nv).reshape(nu, nv) + tot; tot += nu * nv; q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
                Ps.append(Q.reshape(-1, 3)); Ns.append(n.reshape(-1, 3)); Us.append(np.stack(np.broadcast_arrays(uu[:, None], vv[None]), -1).reshape(-1, 2)); Fs.append(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])); Bs.append(np.full(len(q) * 2, len(Bs)))
    return [np.concatenate(x) for x in (Ps, Ns, Us, Fs, Bs)] + [C]


def rasteriser(H, V, P2, zb, N, Ry, pxmm):
    """pour render_heads : compose les bandes de l'arriere vers l'avant. Retour m, a, n, g (glossiness)"""
    f = max(1, int(round(LT / H['mm'] / max(pxmm, 1) / 1.8))); red = lambda x: cv2.resize(x, (LT // f, max(8, HR * 4 // f)), interpolation=cv2.INTER_AREA)
    al, nm, gl = red(H['alpha']), red(H['normale']), red(H['gloss']); h, w = al.shape; A = np.zeros((N, N)); C = np.zeros((N, N, 3)); G = np.zeros((N, N)); vn = H['N'] @ Ry; K = np.zeros((N, N, 3)); rgb = red(H['rgb']) if 'rgb' in H else None
    B = H['bande']; ordre = sorted(np.unique(B), key=lambda b: V[H['F'][B == b]][..., 2].mean())
    for b in ordre:
        zl = np.full((N, N), -9.); uv = np.zeros((N, N, 2)); nr = np.zeros((N, N, 3)); tr = np.zeros((N, N, 3))
        for tri in H['F'][B == b]:
            q = P2[tri]; x0, y0 = np.maximum(np.floor(q.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, N); e1, e2 = q[1] - q[0], q[2] - q[0]; dt = e1[0] * e2[1] - e1[1] * e2[0]
            if abs(dt) < 1e-9 or x1 <= x0 or y1 <= y0: continue
            gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - q[0, 0], np.arange(y0, y1) + .5 - q[0, 1]); u = (gx * e2[1] - gy * e2[0]) / dt; v = (e1[0] * gy - e1[1] * gx) / dt; b3 = np.stack([1 - u - v, u, v], -1); zz = b3 @ V[tri, 2]
            m = (b3 >= -1e-6).all(-1) & (zz > zl[y0:y1, x0:x1]) & (zz > zb[y0:y1, x0:x1] - .0006); zl[y0:y1, x0:x1][m] = zz[m]; uv[y0:y1, x0:x1][m] = (b3 @ H['UV'][tri])[m]; nr[y0:y1, x0:x1][m] = (b3 @ vn[tri])[m]; tr[y0:y1, x0:x1][m] = unit(V[tri[1]] - V[tri[0]])
        m = zl > -8; xy = [(1 - uv[m][:, 1]) * h - .5, uv[m][:, 0] * w - .5]; s = lambda im: ndi.map_coordinates(im, xy, order=1, mode='nearest'); a = s(al); n = unit(nr[m]); n = np.where(n[:, 2:] < 0, -n, n)
        n = unit(n * s(nm[..., 2])[:, None] + tr[m] * s(nm[..., 0])[:, None] + np.cross(n, tr[m]) * s(nm[..., 1])[:, None]); A[m] = a + A[m] * (1 - a); C[m] = n * a[:, None] + C[m] * (1 - a[:, None]); G[m] = s(gl) * a + G[m] * (1 - a)
        if rgb is not None: K[m] = np.stack([s(rgb[..., j]) for j in range(3)], 1) * a[:, None] + K[m] * (1 - a[:, None])
    m = A > .004; return dict(m=m, a=A[m][:, None], n=unit(C[m]), g=G[m] / A[m], **({'coul': K[m] / A[m][:, None]} if rgb is not None else {}))


def charger(p):
    z = np.load(p); return {k: z[k] for k in z.files}


def glb(p, P, N, U, F, rgba, nrm, mr, nom='cils', alpha='BLEND'):
    F = np.asarray(F, int); f_ = (np.cross(P[F[:, 1]] - P[F[:, 0]], P[F[:, 2]] - P[F[:, 0]]) * N[F].mean(1)).sum(1) < 0; F = np.where(f_[:, None], F[:, ::-1], F)      # cote miroir : triangle vu de dos, le moteur retournerait sa normale (noir en eclaire)
    bl, bv, ac = [], [], []
    def aj(a, cible=None):
        b = a if isinstance(a, bytes) else a.tobytes(); bl.append(b + b'\0' * (-len(b) % 4)); bv.append({'buffer': 0, 'byteOffset': sum(map(len, bl[:-1])), 'byteLength': len(b), **({'target': cible} if cible else {})}); return len(bv) - 1
    for a, t, mm_ in ((P, 'VEC3', 1), (N, 'VEC3', 0), (np.stack([U[:, 0], 1 - U[:, 1]], 1), 'VEC2', 0)):
        a = a.astype(np.float32); ac.append({'bufferView': aj(a, 34962), 'componentType': 5126, 'count': len(a), 'type': t, **({'min': a.min(0).tolist(), 'max': a.max(0).tolist()} if mm_ else {})})
    i = F.astype(np.uint32).ravel(); ac.append({'bufferView': aj(i, 34963), 'componentType': 5125, 'count': len(i), 'type': 'SCALAR'}); im = [{'bufferView': aj(Path(q).read_bytes()), 'mimeType': 'image/png'} for q in (rgba, nrm, mr)]
    g = {'asset': {'version': '2.0', 'generator': 'cils.py'}, 'scene': 0, 'scenes': [{'nodes': [0]}], 'nodes': [{'mesh': 0, 'name': nom}], 'meshes': [{'name': nom, 'primitives': [{'attributes': {'POSITION': 0, 'NORMAL': 1, 'TEXCOORD_0': 2}, 'indices': 3, 'material': 0}]}],
         'materials': [{'name': nom, 'alphaMode': alpha, 'doubleSided': True, 'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicRoughnessTexture': {'index': 2}, 'metallicFactor': 0, 'roughnessFactor': 1}, 'normalTexture': {'index': 1}}],
         'textures': [{'source': k, 'sampler': 0} for k in range(3)], 'samplers': [{'magFilter': 9729, 'minFilter': 9987, 'wrapS': 33071, 'wrapT': 33071}], 'images': im, 'accessors': ac, 'bufferViews': bv, 'buffers': [{'byteLength': sum(map(len, bl))}]}
    j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4); b = b''.join(bl); Path(p).write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(b)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(b), 0x004E4942) + b)


if __name__ == '__main__':
    from flame_outils import idx
    from studio_serveur import repere
    import chemins
    R = {**REG, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}; O = Path(sys.argv[3]); O.mkdir(parents=True, exist_ok=True); X = np.load(sys.argv[1])['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0
    D = np.load(chemins.CH['FLAME_ASSETS']); F = D['faces'].astype(int); mq = {s: idx(f'{s}_eyeball') for s in ('left', 'right')}
    P, N, U, Fc, B, C = construire(V, F, mq, R)
    if not C: sys.exit('cils : paupieres introuvables')
    mm = 1000 * np.mean([courbe(c[0], np.array([0.]))[1] for c in C.values()]); A, nm, G = atlas(R, mm)
    al = np.asarray(Image.open(sys.argv[2]).convert('RGB').resize((1024, 1024)), np.float64) / 255; e = np.zeros(len(X), bool); e[idx('eye_region')] = True; e[np.r_[mq['left'], mq['right']]] = False                   # couleur : tons les plus sombres du tour des yeux (cils, sourcils)
    uv = D['uvs'][D['uv_faces'][e[F].all(1)]].reshape(-1, 3, 2).mean(1); c = al[((1 - uv[:, 1]) * 1023).astype(int), (uv[:, 0] * 1023).astype(int)] ** 2.2; c = c[c.sum(1) > .003]; c = np.median(c[c.mean(1) <= np.quantile(c.mean(1), .06)], 0); c = c / max(c.mean(), 1e-4) * np.clip(c.mean() * .08, .002, .006); c = c * .35 if R['mascara'] else c
    u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); rgb = np.broadcast_to(u8(c ** (1 / 2.2)), A.shape + (3,)); nrm = u8(nm * .5 + .5); sv = lambda a, n: Image.fromarray(a).save(O / f'cils_{n}.png')
    sv(np.dstack([rgb, u8(A)]), 'couleur'); sv(u8(A), 'alpha'); sv(nrm, 'normal'); sv(u8(G), 'glossiness'); sv(u8(1 - G), 'roughness'); mr = np.zeros(A.shape + (3,), np.uint8); mr[..., 1] = u8(1 - G); sv(mr, 'mr')
    np.savez_compressed(O / 'cils.npz', P=P, N=N, UV=U, F=Fc, bande=B, mm=mm, alpha=A.astype(np.float32), normale=nm.astype(np.float32), gloss=G.astype(np.float32), couleur=c, **{f'{s}_{k}': C[s][j] for s in C for j, k in enumerate(('haut', 'bas'))})
    glb(O / 'cils.glb', P, N, U, Fc, O / 'cils_couleur.png', O / 'cils_normal.png', O / 'cils_mr.png'); (O / 'cils_mr.png').unlink()
    (O / 'cils.json').write_text(json.dumps({**R, 'paupiere_mm': mm, 'triangles': len(Fc)}, indent=1)); print(f'OK cils : paupiere {mm:.1f} mm, {len(Fc)} triangles, ouverture', {s: round(1000 * float((c_[0][:, 1].max() - c_[1][:, 1].min())), 1) for s, c_ in C.items()})
