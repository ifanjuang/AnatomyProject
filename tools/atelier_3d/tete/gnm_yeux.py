"""Yeux GNM : texture de chaque oeil prise dans la photo a travers le globe GNM ajuste (position, taille et regard), pour les globes FLAME. worker.
usage : gnm_yeux.py <gnm.npz> <dossier RAW> <dossier sortie> [auto|brut|retouche]   -> oeil_left.png, oeil_right.png, yeux.json
Texture : vue de face du globe, centree sur l'iris ; coordonnees = ecart au pole / RG, de -1 a 1 (u vers la gauche de la personne, v vers le haut)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T))
RG = .0145; N = 512; POLES = {'left': 4051, 'right': 4597}               # rayon du globe GNM (m) ; pole = centre de l'iris sur les globes FLAME
CONT = {'right': [33,246,161,160,159,158,157,173,133,155,154,153,145,144,163,7], 'left': [362,398,384,385,386,387,388,466,263,249,390,373,374,380,381,382]}
IRIS = {'right': (468, [469,470,471,472]), 'left': (473, [474,475,476,477])}; BLANC = np.array([.43, .41, .395])
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)

def base(g, up):
    """axes u (gauche de la personne), v (haut) du plan tangent au pole g"""
    r = unit(np.cross(up, g)); return r, np.cross(g, r)

def uv_oeil(P, centre, pole, up):
    """points du globe FLAME -> coordonnees dans la texture (memes millimetres que GNM)"""
    g = unit(pole - centre); r, u = base(g, up); d = P - centre; return (d @ r) / RG, (d @ u) / RG, d @ g

def lire(tex, u, v):
    n = tex.shape[0]; return np.stack([ndi.map_coordinates(tex[..., k], [(1 - v) / 2 * n - .5, (1 + u) / 2 * n - .5], order=1, mode='nearest') for k in range(3)], -1)

def charger(d):
    d = Path(d); p = {s: d / f'oeil_{s}.png' for s in POLES}
    return {s: (np.asarray(Image.open(q).convert('RGB'), np.float64) / 255) ** 2.2 for s, q in p.items()} if all(q.exists() for q in p.values()) else None

def cuire(img, X, yeux):
    """pose les yeux dans une texture UV FLAME (uint8 ou float 0-255, sRGB) : X = tete au repos"""
    from gnm_flame import axes_tete
    from flame_outils import idx, raster
    A = np.load(__import__('chemins').CH['FLAME_ASSETS']); F, UF, UV = A['faces'].astype(int), A['uv_faces'].astype(int), A['uvs'].astype(np.float64); S = img.shape[0]; out = np.array(img, np.float64); up = axes_tete(X)[1]
    for s in POLES:
        b = np.zeros(len(X), bool); b[idx(f'{s}_eyeball')] = True; c = X[b].mean(0); g = unit(X[POLES[s]] - c); fs = np.where(b[F].all(1))[0]; fs = fs[((X[F[fs]].mean(1) - c) @ g) > 0]
        for f in fs:
            q = np.stack([UV[UF[f], 0] * S - .5, (1 - UV[UF[f], 1]) * S - .5], 1); lo = np.maximum(np.floor(q.min(0)).astype(int) - 1, 0); hi = np.minimum(np.ceil(q.max(0)).astype(int) + 2, S)
            gx, gy = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1])); e1, e2 = q[1] - q[0], q[2] - q[0]; dt = e1[0] * e2[1] - e1[1] * e2[0]
            if abs(dt) < 1e-9: continue
            x, y = gx - q[0, 0], gy - q[0, 1]; m1, m2 = (x * e2[1] - y * e2[0]) / dt, (e1[0] * y - e1[1] * x) / dt; m0 = 1 - m1 - m2; tol = -1.2 / max(np.sqrt(abs(dt)), 1.2); m = (m0 >= tol) & (m1 >= tol) & (m2 >= tol)
            if not m.any(): continue
            P = m0[m, None] * X[F[f, 0]] + m1[m, None] * X[F[f, 1]] + m2[m, None] * X[F[f, 2]]; u, v, _ = uv_oeil(P, c, X[POLES[s]], up); out[gy[m], gx[m]] = 255 * np.clip(lire(yeux[s], u, v), 0, 1) ** (1 / 2.2)
    return np.clip(out + (.5 if img.dtype == np.uint8 else 0), 0, 255).astype(img.dtype)

def angle():
    y, x = np.mgrid[:N, :N]; return (np.degrees(np.arctan2(N / 2 - .5 - y, x - N / 2 + .5)) % 360)

def heterogene(lin, ok, rr, ri):
    """0 : iris d'une seule teinte ; 1 : couleur nettement differente selon le cote (iris bicolore)"""
    m = ok & (rr < ri * .88) & (rr > ri * .45); q = (angle() // 30).astype(int); r = [np.median(lin[m & (q == k)], 0) for k in range(12) if (m & (q == k)).sum() > 150]
    if len(r) < 4: return 0.
    r = np.array(r); e = np.linalg.norm(r[:, None] - r[None], axis=-1).max() / BLANC.mean(); r = r / r.sum(1, keepdims=True); d = np.linalg.norm(r[:, None] - r[None], axis=-1).max()
    if __import__('os').environ.get('DIAG'): print('   secteurs', r.round(2).tolist()); print('   heterogene', round(float(d), 3), round(float(e), 3))
    return float(np.clip((d - .36) / .1, 0, 1) * np.clip((e - .15) / .1, 0, 1))          # e : ecart en clarte ; la teinte d'un iris tres sombre n'est que du bruit

def par_cote(lin, dans, rr, pas, nb, pr):
    """couleur des points manquants prise du meme cote de l'iris : moyenne par anneau et par angle, etalee surtout en angle ; loin de tout point vu, mediane de l'anneau"""
    na = 72; a = angle(); k = np.minimum((rr / pas).astype(int), nb - 1); j = (a / 360 * na).astype(int) % na; i = (k * na + j)[dans]; n = np.bincount(i, minlength=nb * na).reshape(nb, na).astype(float)
    S = np.stack([np.bincount(i, lin[..., c][dans], nb * na).reshape(nb, na) for c in range(3)], -1); w = np.minimum(n, 20) / np.maximum(n, 1); g = lambda x: ndi.gaussian_filter(x, (3, 5), mode=('nearest', 'wrap')); W = g(w * n); C = np.stack([g(S[..., c] * w) for c in range(3)], -1)
    P = (C + .05 * pr[:, None]) / (W + .05)[..., None]; return np.stack([ndi.map_coordinates(np.c_[P[..., c], P[:, :1, c]], [np.clip(rr / pas - .5, 0, nb - 1), a / 360 * na - .5], order=1, mode='nearest') for c in range(3)], -1)

def taches(refl, Y, seuil, aire):
    """un reflet est petit ou presque blanc : une grande zone claire mais coloree reste dans l'iris"""
    l, n = ndi.label(refl); a = np.bincount(l.ravel(), minlength=n + 1); return refl & ((a[l] < aire) | (Y > seuil))

def remplir(lin, ok, rr, ri, blanc=BLANC * .9):
    """points manquants : dans l'iris, couleur mediane au meme rayon (la pupille garde ses valeurs sombres) ; autour, blanc uniforme"""
    nb = 48; pas = ri * 1.06 / nb; k = np.minimum((rr / pas).astype(int), nb - 1); dans = ok & (rr < ri * 1.06); pr = np.full((nb, 3), np.nan)
    for b in range(nb):
        m = dans & (k == b)
        if m.sum() >= 8: pr[b] = np.quantile(lin[m], .3 if b < .25 * nb else .5, axis=0)
    b = np.arange(nb); v = ~np.isnan(pr[:, 0]); pr = np.stack([ndi.gaussian_filter1d(np.interp(b, b[v], pr[v, c]), 1.5, mode='nearest') for c in range(3)], -1)
    f = np.stack([np.interp(rr / pas - .5, b, pr[:, c]) for c in range(3)], -1); w = heterogene(lin, ok, rr, ri)
    if w > 0: f = f * (1 - w) + w * par_cote(lin, dans, rr, pas, nb, pr)
    t = np.clip((rr - ri * .97) / (ri * .12), 0, 1)[..., None]; t = t * t * (3 - 2 * t)
    f = f * (1 - t) + blanc * t; k = np.clip(ndi.distance_transform_edt(ok) / 14, 0, 1)[..., None]; return lin * k + f * (1 - k)

def principal(gz, raw, sortie, mode='auto'):
    """auto (par defaut) : brut, sauf si un oeil est a l'ombre sur la photo (il sortirait noir) -> retouche. brut : couleurs, reflets et ombres de la photo tels quels ; seul ce que les paupieres cachent est complete. retouche : blanc neutralise, reflets retires, oeil a l'ombre remplace"""
    from flame_outils import mp
    g = np.load((RAC + '/models/gnm/v4_0/gnm_head.npz')); gr = {str(n): w > .5 for n, w in zip(g['vertex_group_names'], g['vertex_groups'])}
    D = np.load(gz); vues = json.load(open(Path(gz).parent / 'job.json', encoding='utf-8'))['vues']; y, x = np.mgrid[:N, :N]; u = (x + .5) / N * 2 - 1; v = 1 - (y + .5) / N * 2; rr = np.hypot(u, v); z = np.sqrt(np.maximum(1 - rr ** 2, 0))
    cand = {'left': [], 'right': []}
    for k, n in enumerate(vues):
        X = D['vertices'][k].astype(np.float64); K = D['K'][k].astype(np.float64); L = mp(Path(raw) / n); im = (np.asarray(ImageOps.exif_transpose(Image.open(str(D['photos'][k]))).convert('RGB'), np.float32) / 255) ** 2.2
        if len(L) < 478: continue
        ce = {}
        for s in cand:
            S = X[gr[f'{s}_eye'] & gr['scleras']]; q = np.linalg.lstsq(np.c_[2 * S, np.ones(len(S))], (S ** 2).sum(1), rcond=None)[0]; ce[s] = (q[:3], np.sqrt(q[3] + (q[:3] ** 2).sum()))
        ex = unit(ce['left'][0] - ce['right'][0])
        for s in cand:
            C, R = ce[s]; gp = unit(X[gr[f'{s}_eye'] & gr['irises']].mean(0) - C); ci, an = IRIS[s]; rp = np.linalg.norm(L[an] - L[ci], axis=1).mean()
            ray = unit(np.linalg.inv(K) @ np.r_[L[ci], 1.]); b = ray @ C; disc = b * b - C @ C + R * R; p0 = K @ (C + R * gp); e0 = np.linalg.norm(p0[:2] / p0[2] - L[ci]) / rp
            if disc > 0 and e0 < .7: gp = unit(ray * (b - np.sqrt(disc)) - C)      # centre de l'iris detecte : recale le pole de quelques degres
            elif e0 >= .7: continue
            up = np.cross(gp, ex); up = unit(up if up @ (X[gr['forehead_region']].mean(0) - X[gr['chin_region']].mean(0)) > 0 else -up); r_, u_ = base(gp, up)
            if r_ @ ex < 0: r_ = -r_
            P = C + R * (u[..., None] * r_ + v[..., None] * u_ + z[..., None] * gp); p = P @ K.T; p = p[..., :2] / p[..., 2:]; face = -(unit(P - C) * unit(P)).sum(-1)
            c = L[CONT[s]]; m_ = c.mean(0); lg = np.linalg.norm(c[0] - c[8]); o = int(np.floor(c[:, 0].min() - lg)), int(np.floor(c[:, 1].min() - lg)); f_ = 800 / (3 * lg); t = int(3 * lg * f_) + 2
            mk = np.zeros((t, t), np.uint8); cv2.fillPoly(mk, [np.round((c - o) * f_).astype(np.int32)], 1); di = ndi.distance_transform_edt(mk) / f_ / lg
            pos = (p - o) * f_; bord = ndi.map_coordinates(di, [pos[..., 1], pos[..., 0]], order=1, mode='constant'); ok = (bord > .035) & (rr < .93) & (face > .25)
            lin = np.stack([cv2.remap(im[..., j], p[..., 0].astype(np.float32), p[..., 1].astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE) for j in range(3)], -1).clip(0, 1).astype(np.float64)
            ri = float(np.clip(rp * C[2] / K[0, 0] / R, .36, .46)); Y = lin.mean(-1); scl = ok & (rr > ri * 1.12); iris = ok & (rr < ri * .95)
            if scl.sum() < 400 or iris.sum() < 2000: continue
            med = np.median(Y[scl]); scl &= (Y > .5 * med) & (Y < 2.2 * med); haut = scl & (Y > np.quantile(Y[scl], .55)); blanc = np.median(lin[haut], 0); rb = lin[..., 0] / np.maximum(lin[..., 2], 1e-4); scl &= rb < 1.22 * blanc[0] / max(blanc[2], 1e-4)
            bruit = float(np.median(np.abs(Y - ndi.gaussian_filter(Y, N * ri / 2 / max(rp, 1) * 1.5))[iris]) / max(np.median(Y[iris]), 1e-4))
            vu = iris.sum() / (rr < ri * .95).sum(); note = min(rp, 40) * vu * min(blanc.mean() / .12, 1) ** .5 * max(gp @ -unit(C), .1) ** 2 / (1 + 12 * bruit) * (8 if k == 0 else 1)
            cand[s].append(dict(n=n, note=float(note), lin=lin, ok=ok, scl=scl, ri=ri, blanc=blanc, rp=float(rp), vu=float(vu), bruit=bruit, photo=Path(str(D['photos'][k])).name))
    if not all(cand.values()): sys.exit('yeux GNM : aucun oeil exploitable')
    out = Path(sortie); rap = {}
    # la meme photo pour les deux yeux si elle est presque aussi bonne : couleurs et regard coherents
    best = {s: max(c, key=lambda q: q['note']) for s, c in cand.items()}; com = [(a['note'] + b['note'], a, b) for a in cand['left'] for b in cand['right'] if a['n'] == b['n'] and a['note'] > .6 * best['left']['note'] and b['note'] > .6 * best['right']['note']]
    if com: _, best['left'], best['right'] = max(com, key=lambda q: q[0])
    clair = {s: float(q['blanc'].mean()) for s, q in best.items()}; print('   blanc des yeux :', {s: round(c, 3) for s, c in clair.items()})
    if mode == 'auto': mode = 'brut' if min(clair.values()) >= .12 else 'retouche'
    if mode == 'brut':
        for s, q in best.items():
            ok = q['ok'] & ((rr < q['ri'] * 1.12) | q['scl']); bl = np.median(q['lin'][ok & (rr > q['ri'] * 1.12)], 0)
            f = remplir(q['lin'], ndi.binary_erosion(ok, iterations=3), rr, q['ri'], bl)
            Image.fromarray((np.clip(f, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(out / f'oeil_{s}.png'); rap[s] = {k: q[k] for k in ('n', 'photo', 'note', 'ri', 'rp', 'vu')}
        (out / 'yeux.json').write_text(json.dumps(rap, indent=1), encoding='utf-8'); print('OK yeux GNM bruts :', ' ; '.join(f"{s} {q['photo']} (iris {2 * q['rp']:.0f} px, vu a {100 * q['vu']:.0f} %)" for s, q in best.items())); return
    a_, b_ = sorted(best, key=lambda s: -best[s]['note'])
    if best[b_]['note'] < .55 * best[a_]['note']:                           # oeil a l'ombre ou mal vu : on reprend l'autre, en miroir
        m_ = dict(best[a_]); m_.update(miroir=True, **{k_: m_[k_][:, ::-1] for k_ in ('lin', 'ok', 'scl')}); best[b_] = m_
    # teinte du blanc mesuree sur la photo (moyenne des deux yeux) : un blanc neutre parait bleu a cote d'une peau chaude
    tb = np.mean([q['blanc'] / q['blanc'].mean() for q in best.values()], 0); ton = np.clip((tb / (BLANC / BLANC.mean())) ** .8, .82, 1.18); ton = np.array([max(ton[0], 1.05), max(ton[1], .97), min(ton[2], .94)]); ton = ton / ton.mean()      # une ombre froide sur la photo ne doit pas rendre le blanc bleu ou lilas
    # un visage a cheval ombre / lumiere donnerait deux iris differents : sauf iris bicolore, les deux yeux partagent leur couleur
    def rel_(q): z = (rr < q['ri'] * .88) & (rr > q['ri'] * .5) & q['ok']; Y_ = q['lin'].mean(-1); z &= Y_ < np.quantile(Y_[z], .85); return np.median(q['lin'][z], 0) / np.maximum(q['blanc'], 1e-4)
    commun = {}
    if all(heterogene(q['lin'] * (BLANC.mean() / max(q['blanc'].mean(), 1e-4)), q['ok'], rr, q['ri']) == 0 for q in best.values()): rl_ = {s: np.log(np.maximum(rel_(q), 1e-4)) for s, q in best.items()}; mo_ = sum(rl_.values()) / 2; commun = {s: np.exp(.2 * v + .8 * mo_) for s, v in rl_.items()}
    from iris_detail import references, choisir
    ch = json.loads(Path(os.environ['YEUX_CHOIX']).read_text(encoding='utf-8')) if os.environ.get('YEUX_CHOIX') and Path(os.environ['YEUX_CHOIX']).exists() else {}; ref = None      # vrai iris servant de motif, le meme pour les deux yeux : choisi par l'utilisateur ou le plus proche
    if references() is not None:
        qr = min(best.values(), key=lambda q: heterogene(q['lin'] * (BLANC.mean() / max(q['blanc'].mean(), 1e-4)), q['ok'], rr, q['ri'])); k_r = ch.get('iris', 'auto'); ref = (choisir(rel_(qr) * BLANC, BLANC.mean()) if k_r == 'auto' else int(k_r), ch.get('couleur', 'photo')); print('   iris de reference', ref)
    for s, q in best.items():
        ri = q['ri']; Y = ndi.gaussian_filter(q['lin'].mean(-1), 4); z_ = q['ok'] & (rr < ri * .6); lo_, hi_ = np.quantile(Y[z_], [.05, .7]); n_ = z_ & (Y < lo_ + .3 * (hi_ - lo_))
        dec = -np.array([y[n_].mean() - N / 2, x[n_].mean() - N / 2]); dec *= min(1, .2 * ri * N / 2 / max(np.linalg.norm(dec), 1e-6)) * (hi_ > 1.6 * lo_)          # pupille visible : on la remet au centre
        q['lin'] = np.stack([ndi.shift(q['lin'][..., c], dec, order=1, mode='nearest') for c in range(3)], -1); q['ok'] = ndi.shift(q['ok'].astype(float), dec, order=1) > .99; q['scl'] = ndi.shift(q['scl'].astype(float), dec, order=1) > .99
        g_ = BLANC / np.maximum(q['blanc'], 1e-4); gm = g_.mean(); lin = q['lin'] * np.clip(gm * (g_ / gm) ** .5, .3, 8); Y = lin.mean(-1); ri = q['ri']; ok = q['ok'] & ((rr < ri * 1.12) | q['scl'])
        sg = N * ri / 2 / q['rp'] * min(8 * q['bruit'], 1.2); w_ = ndi.gaussian_filter(ok.astype(float), sg); fl = np.stack([ndi.gaussian_filter(lin[..., c] * ok, sg) for c in range(3)], -1) / np.maximum(w_, 1e-3)[..., None]
        lin = np.where(ok[..., None], fl, lin); Y = lin.mean(-1)                                                  # grain de la photo : lisse selon le bruit mesure
        zi = (rr < ri * .88) & (rr > ri * .5) & q['ok']; Yi = q['lin'].mean(-1); zi &= Yi < np.quantile(Yi[zi], .85); rel = np.median(q['lin'][zi], 0) / np.maximum(q['blanc'], 1e-4); rel = commun.get(s, rel); rel = rel * min(1, .62 / max(rel.mean(), 1e-4))      # iris / blanc de l'oeil, mesure sur la photo hors reflet
        an = (rr < ri * .95) & (rr > ri * .5) & ok; mi = np.median(Y[an]); k_ = min(1, .13 / max(mi, 1e-4)); lin = lin * np.where(rr < ri * 1.02, k_, 1)[..., None]; Y = lin.mean(-1); mi *= k_; refl = (rr < ri * 1.02) & (Y > np.maximum(2.1 * mi, mi + .03)) | (rr < ri * .42) & (Y > 1.3 * mi); ht = heterogene(lin, ok, rr, ri); refl = taches(refl, Y, .5 * BLANC.mean() * k_, .03 * (rr < ri).sum()) if ht > 0 else refl; refl = ndi.binary_dilation(refl, iterations=5); ok = ok & ~refl     # reflet fige de la photo
        f = remplir(lin, ndi.binary_erosion(ok, iterations=3), rr, ri); b = np.clip((rr - ri * 1.05) / .08, 0, 1)[..., None]; lum = np.maximum(f.mean(-1, keepdims=True), 1e-4)
        f = f + (lum - f) * (.35 if q['rp'] < 12 else 0)                        # iris de quelques pixels : teinte peu sure, un peu attenuee
        b = np.clip((rr - ri * .97) / .05, 0, 1)[..., None]; doux = (.25 * f / lum + .75 * BLANC / BLANC.mean()) * lum * (BLANC.mean() * .95 / lum) ** .55; f = f * (1 - b) + doux * b                             # ombres des paupieres dans le blanc : a moitie retirees
        pu = np.clip((ri * .40 - rr) / (ri * .12), 0, 1)[..., None]; f = f * (1 - .7 * pu * pu * (3 - 2 * pu))      # pupille eclaircie par le reflet et le lissage : renforcee
        zf = (rr < ri * .88) & (rr > ri * .5); zb = (rr > ri * 1.15) & (rr < ri * 2.); W_ = np.median(f[zb], 0) if zb.any() else BLANC; zf = zf & zi if ht > 0 else zf; ga = rel * W_ / np.maximum(np.median(f[zf], 0), 1e-4); ga = ga ** (1 - ht) * ga.mean() ** ht; ga = np.clip(ga, .4, 3.); ti = 1 - np.clip((rr - ri * .93) / (ri * .1), 0, 1)[..., None]; f = f * (1 + (ga - 1) * ti)      # clarte et teinte de l'iris : meme rapport au blanc que sur la photo
        f = arrondir(f, rr, ri, ht) * ton
        f, fd = detailler(f, ri, q['rp'], s, ref)                                     # fibres, collerette, cryptes : la photo est trop petite pour les montrer
        Image.fromarray((np.clip(f, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(out / f'oeil_{s}.png'); rap[s] = {'ton_blanc': ton.round(3).tolist(), 'detail': round(fd, 2), 'reference': ref and ref[0], 'bicolore': round(ht, 2), 'iris_sur_blanc': rel.round(3).tolist(), 'miroir': bool(q.get('miroir'))} | {k: q[k] for k in ('n', 'photo', 'note', 'ri', 'rp', 'vu')}
    (out / 'yeux.json').write_text(json.dumps(rap, indent=1), encoding='utf-8'); print('   notes :', {s: {q['photo']: (round(q['note'], 1), round(q['bruit'], 3)) for q in c} for s, c in cand.items()}); print('OK yeux GNM nettoyes (un oeil a l ombre sur la photo) :', ' ; '.join(f"{s} {q['photo']} (iris {2 * q['rp']:.0f} px, vu a {100 * q['vu']:.0f} %)" for s, q in best.items()))

def arrondir(f, rr, ri, ht, pup=.32):
    """pupille en cercle net et centre ; autour, la couleur de l'iris est reprise plus loin sur le meme rayon ; ombres isolees dans l'iris attenuees"""
    y, x = np.mgrid[:N, :N]; t = rr / ri; k = .60 / np.maximum(t, 1e-3); lis = np.stack([ndi.gaussian_filter(f[..., c], 5) for c in range(3)], -1)
    g = np.stack([ndi.map_coordinates(lis[..., c], [(y - N / 2 + .5) * k + N / 2 - .5, (x - N / 2 + .5) * k + N / 2 - .5], order=1, mode='nearest') for c in range(3)], -1); w = np.clip((.66 - t) / .12, 0, 1)[..., None]; f = f * (1 - w) + g * w
    Y = np.maximum(ndi.gaussian_filter(f.mean(-1), 3), 1e-5); z = t < .92; b = np.minimum((t * 16).astype(int), 15); me = np.array([np.median(Y[b == i]) for i in range(16)]); gain = np.clip(.85 * np.interp(t * 16 - .5, np.arange(16), me) / Y, 1, 3); f = f * (1 + (gain - 1) * z * (1 - ht) * np.clip((.92 - t) / .06, 0, 1))[..., None]
    p = np.clip((pup + .035 - t) / .07, 0, 1)[..., None]; p = p * p * (3 - 2 * p); return f * (1 - p) + np.array([.0035, .003, .003]) * p


def detailler(f, ri, rp, s, ref=None, M=1536):
    """image de l'oeil agrandie, detail d'iris calcule par-dessus ; une photo assez grande garde surtout ses propres fibres"""
    from iris_detail import appliquer, poser_reference
    g = np.clip(cv2.resize(f.astype(np.float32), (M, M), interpolation=cv2.INTER_CUBIC), 0, 1).astype(np.float64); y, x = np.mgrid[:M, :M]; u, v = ((x + .5) / M * 2 - 1) / ri, (1 - (y + .5) / M * 2) / ri; m = np.hypot(u, v) < 1.05
    if ref is not None: g[m] = poser_reference(g[m], u[m], v[m], s == 'right', float(BLANC.mean()), ref[0], float(np.interp(rp, [25, 90], [1., .6])), couleur=ref[1]); return g, 1.
    g[m], k = appliquer(g[m], u[m], v[m], 5 + (s == 'right'), float(BLANC.mean()), float(np.interp(rp, [25, 90], [1., .4]))); return g, k


def masque_uv(S):
    """zone des globes dans la texture UV FLAME"""
    from flame_outils import idx
    A = np.load(__import__('chemins').CH['FLAME_ASSETS']); F, UF, UV = A['faces'].astype(int), A['uv_faces'].astype(int), A['uvs']; b = np.zeros(5023, bool); b[np.r_[idx('left_eyeball'), idx('right_eyeball')]] = True
    m = np.zeros((S, S), np.uint8); q = UV[UF[b[F].all(1)]]; cv2.fillPoly(m, list(np.round(np.stack([q[..., 0] * S, (1 - q[..., 1]) * S], -1)).astype(np.int32)), 1); return cv2.dilate(m, np.ones((5, 5), np.uint8)) > 0

if __name__ == '__main__':
    if sys.argv[1] == 'cuire':                                            # cuire <texture.png> <dossier des yeux> <cam.npz> : pose les yeux dans la texture
        Image.MAX_IMAGE_PIXELS = None; y_ = charger(sys.argv[3]); im_ = np.asarray(Image.open(sys.argv[2]).convert('RGB'))
        Image.fromarray(cuire(im_, np.load(sys.argv[4])['Xc'].astype(np.float64), y_)).save(sys.argv[2]); print('OK yeux poses')
    else: principal(*sys.argv[1:5])
