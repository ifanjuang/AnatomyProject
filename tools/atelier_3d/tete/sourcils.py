"""Sourcils en bandes texturees (alpha, normale, glossiness/roughness), forme reperee dans la texture de la tete. worker.
usage : sourcils.py <cam_tete_repos.npz> <albedo.png> <dossier sortie> [reglages json : densite, epaisseur, longueur_mm, relief_mm]"""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T)); from cils import unit, glb, LT, HR
REG = dict(reperes=None, photo=None, coul_rel=None, densite=1.0, epaisseur=1.0, longueur_mm=8.0, relief_mm=1.3); PX = 2e-4


def front(V, F, uvt, al, cadre):
    """vue de face : profondeur de la peau et couleur de la texture, 0,2 mm par pixel"""
    x0, x1, y0, y1 = cadre; w, h = int((x1 - x0) / PX), int((y1 - y0) / PX); z = np.full((h, w), -9.); uv = np.zeros((h, w, 2))
    for k, tri in enumerate(F):
        q = (V[tri, :2] - [x0, y0]) / PX
        if (q.max(0) < 0).any() or (q[:, 0].min() > w) or (q[:, 1].min() > h): continue
        a0, b0 = np.maximum(np.floor(q.min(0)).astype(int), 0); a1, b1 = np.minimum(np.ceil(q.max(0)).astype(int) + 1, [w, h]); e1, e2 = q[1] - q[0], q[2] - q[0]; dt = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(dt) < 1e-9 or a1 <= a0 or b1 <= b0: continue
        gx, gy = np.meshgrid(np.arange(a0, a1) + .5 - q[0, 0], np.arange(b0, b1) + .5 - q[0, 1]); u = (gx * e2[1] - gy * e2[0]) / dt; v = (e1[0] * gy - e1[1] * gx) / dt; b3 = np.stack([1 - u - v, u, v], -1); zz = b3 @ V[tri, 2]
        m = (b3 >= -1e-6).all(-1) & (zz > z[b0:b1, a0:a1]); z[b0:b1, a0:a1][m] = zz[m]; uv[b0:b1, a0:a1][m] = (b3 @ uvt[k])[m]
    S = al.shape[0]; c = np.stack([ndi.map_coordinates(al[..., j], [(1 - uv[..., 1]) * S - .5, uv[..., 0] * S - .5], order=1, mode='nearest') for j in range(3)], -1); return z, c


def sur_photo(mpj, V, F):
    """courbe de chaque sourcil lue sur la photo : reperes projetes sur la tete avec l'expression de la photo, puis reportes sur la tete au repos. {cote: (n,2) |x| croissant, y}"""
    from controle_yeux import SOUR
    d = Path(mpj).parent; L = np.array(next(iter(json.loads(Path(mpj).read_text()).values()))['L']); D = np.load(d / 'cam_tete.npz'); X, K = D['Xc'].astype(np.float64), D['K'].astype(np.float64); p = X @ K.T; p = p[:, :2] / p[:, 2:]; T0 = p[F]; e1, e2 = T0[:, 1] - T0[:, 0], T0[:, 2] - T0[:, 0]; dt = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]; dt = np.where(np.abs(dt) < 1e-9, 1e-9, dt); R = {}
    for nom, s in (('gauche', 'left'), ('droit', 'right')):
        q = []
        for x in L[SOUR[nom]]:
            g = x - T0[:, 0]; u, v = (g[:, 0] * e2[:, 1] - g[:, 1] * e2[:, 0]) / dt, (e1[:, 0] * g[:, 1] - e1[:, 1] * g[:, 0]) / dt; k = np.where((u >= 0) & (v >= 0) & (u + v <= 1))[0]
            if len(k): k = k[np.argmin(X[F[k], 2].mean(1))]; q.append((1 - u[k] - v[k]) * V[F[k, 0]] + u[k] * V[F[k, 1]] + v[k] * V[F[k, 2]])
        if len(q) >= 7: q = np.array(q); q = np.stack([np.abs(q[:, 0]), q[:, 1]], 1); R[s] = q[np.argsort(q[:, 0])]
    return R


def contour_photo(mpj, photo, V, F):
    """bord haut et bord bas de chaque sourcil lus sur la photo, colonne par colonne, reportes sur la tete au repos. {cote: (n,3) |x|, y bas, y haut}. Le sourcil est ce qui est nettement plus sombre que la peau dans la bande au-dessus de l'oeil"""
    from ressemblance import HAUT_S, BAS_S
    d = Path(mpj).parent; L = np.array(next(iter(json.loads(Path(mpj).read_text()).values()))['L']); D = np.load(d / 'cam_tete.npz'); X, K = D['Xc'].astype(np.float64), D['K'].astype(np.float64); p = X @ K.T; p = p[:, :2] / p[:, 2:]; T0 = p[F]; e1, e2 = T0[:, 1] - T0[:, 0], T0[:, 2] - T0[:, 0]; dt = e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]; dt = np.where(np.abs(dt) < 1e-9, 1e-9, dt); R = {}
    def sur(x):
        g = x - T0[:, 0]; u, v = (g[:, 0] * e2[:, 1] - g[:, 1] * e2[:, 0]) / dt, (e1[:, 0] * g[:, 1] - e1[:, 1] * g[:, 0]) / dt; k = np.where((u >= 0) & (v >= 0) & (u + v <= 1))[0]
        if not len(k): return None
        k = k[np.argmin(X[F[k], 2].mean(1))]; return (1 - u[k] - v[k]) * V[F[k, 0]] + u[k] * V[F[k, 1]] + v[k] * V[F[k, 2]]
    from PIL import ImageOps
    im = np.asarray(ImageOps.exif_transpose(Image.open(photo)).convert('RGB')); io = np.linalg.norm(L[263] - L[33]); u = (L[263] - L[33]) / io; n = np.array([u[1], -u[0]]); lu = cv2.cvtColor(cv2.GaussianBlur(im, (0, 0), max(.6, io / 180)), cv2.COLOR_RGB2LAB)[..., 0].astype(np.float32) / 2.55
    for s, c_ in (('gauche', 'g'), ('droit', 'd')):
        A = np.concatenate([L[HAUT_S[c_]], L[BAS_S[c_]]]); c = A.mean(0); x = (A - c) @ u; gx = np.linspace(x.min() - .02 * io, x.max() + .04 * io, 80); gy = np.linspace(-.24 * io, .24 * io, 160); P = c + gx[:, None, None] * u + gy[None, :, None] * n; v = cv2.remap(lu, P[..., 0].astype(np.float32), P[..., 1].astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); cen = np.interp(gx, *(lambda o: (x[o], ((A - c) @ n)[o]))(np.argsort(x)))
        oeil = ((L[[263, 386, 362]] if c_ == 'g' else L[[33, 159, 133]]).mean(0) - c) @ n; ok = (gy[None] > oeil + .085 * io) & (np.abs(gy[None] - ndi.gaussian_filter1d(cen, 6)[:, None]) < .13 * io); fond = np.quantile(np.where(ok, v, np.nan), .8, axis=1, keepdims=True) if ok.all() else np.nanquantile(np.where(ok, v, np.nan), .85, axis=1, keepdims=True); d_ = np.where(ok, np.clip(fond - v, 0, None), 0); m = d_ > max(.38 * np.quantile(d_[ok], .95), 5); m = ndi.binary_closing(ndi.binary_opening(m, iterations=1), iterations=3); lb, k = ndi.label(m)
        if not k: continue
        ai = ndi.sum(m, lb, range(1, k + 1)); m = np.isin(lb, 1 + np.where(ai > .2 * ai.max())[0]); q = []
        for i in range(len(gx)):
            j = np.where(m[i])[0]
            if len(j) < 3: continue
            a, b = sur(P[i, j[0]]), sur(P[i, j[-1]])
            if a is not None and b is not None: q.append((abs(a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))
        if len(q) > 30: q = np.array(q); R['left' if s == 'gauche' else 'right'] = q[np.argsort(q[:, 0])]
    return R


def depuis_contour(q):
    """contour lu -> axe, demi-epaisseur et longueur pour les bandes de poils"""
    lo, hi = np.quantile(q[:, 0], [.01, .99]); t = (q[:, 0] - lo) / (hi - lo); ce, he = (q[:, 1] + q[:, 2]) / 2, (q[:, 2] - q[:, 1]) / 2; p = np.polyfit(t, ce, 3)
    for _ in range(3): r = np.abs(np.polyval(p, t) - ce); p = np.polyfit(t, ce, 3, w=(r < max(2.5 * np.median(r), 4e-4)) + 1e-3)
    h = np.array([np.median(he[np.abs(t - a) < .1]) if (np.abs(t - a) < .1).any() else np.nan for a in np.linspace(0, 1, 11)]); g = np.linspace(0, 1, 11); return dict(lo=lo, hi=hi, p=p, h=np.interp(g, g[np.isfinite(h)], h[np.isfinite(h)]).clip(.0012, .0075))


def reperer(z, c, cadre, oeil, sx, guide=None):
    """axe, demi-epaisseur et couleur du sourcil : zone plus sombre que la peau voisine, au-dessus de l'oeil. abscisse = |x| croissant vers l'exterieur"""
    x0, _, y0, _ = cadre; L = ndi.gaussian_filter(c.mean(-1), 1.2); ok = z > -8; h, w = L.shape; X = np.abs(x0 + (np.arange(w) + .5) * PX); Y = y0 + (np.arange(h) + .5) * PX; XX, YY = np.meshgrid(X, Y)
    zone = ok & (XX > .006) & (XX < abs(oeil[0]) + .030) & (YY > oeil[1] + .0095 - .006 * np.clip((abs(oeil[0]) - .004 - XX) / .010, 0, 1)) & (YY < oeil[1] + .034); fond = ndi.percentile_filter(L[::4, ::4], 75, size=(24, 24)); fond = cv2.resize(ndi.gaussian_filter(fond, 5), (w, h)); d = np.where(zone, np.clip(fond - L, 0, None), 0)
    s = max(.35 * np.quantile(d[zone], .97), .02); m = ndi.binary_closing(ndi.binary_opening(d > s, iterations=2), iterations=6) & zone; lb, n = ndi.label(m)
    if guide is not None:                                          # la photo dit ou est le sourcil : la texture n'affine que sa forme, a 4 mm pres
        pg = np.polyfit(guide[:, 0], guide[:, 1], 2); xa, xb = guide[0, 0], guide[-1, 0]; m = m & (np.abs(YY - np.polyval(pg, XX)) < .004) & (XX > xa - .003) & (XX < xb + .004); lb, n = ndi.label(m); t = np.linspace(0, 1, 40); direct = dict(lo=xa, hi=xb, p=np.polyfit(t, np.polyval(pg, xa + t * (xb - xa)), 3), h=np.interp(np.linspace(0, 1, 11), [0, .25, .6, 1], [.0026, .0036, .003, .0014]), coul=np.quantile(c[zone], .1, axis=0))
        if m.sum() * PX ** 2 < 6e-5 or (m.any(0).sum() * PX) < .65 * (xb - xa): return direct
    if not n: return None
    cy, cx = np.array(ndi.center_of_mass(m, lb, range(1, n + 1))).T; aire = ndi.sum(m, lb, range(1, n + 1)); note = aire * np.exp(-((Y[0] + cy * PX - oeil[1] - .020) / .008) ** 2); k = 1 + np.argmax(note)
    gr = [i for i in range(1, n + 1) if i == k or (aire[i - 1] > .12 * aire[k - 1] and abs(cy[i - 1] - cy[k - 1]) * PX < .006)]; m = np.isin(lb, gr); D = np.where(m, d, 0); col = np.where(m.sum(0) * PX > .0012)[0]
    if len(col) * PX < .022: return None
    xs = X[col]; wy = D[:, col]; ma = wy.sum(0); ce = (wy * Y[:, None]).sum(0) / ma; he = 1.75 * np.sqrt((wy * (Y[:, None] - ce) ** 2).sum(0) / ma); lo, hi = np.quantile(xs, [.01, .99])
    if guide is not None:                                          # queue ou tete trop pale dans la texture : la photo donne la vraie longueur
        aj = np.r_[np.arange(xa + .0005, lo - .001, PX), np.arange(hi + .001, xb - .0005, PX)]
        if len(aj): xs, ce, he, ma = np.r_[xs, aj], np.r_[ce, np.polyval(pg, aj)], np.r_[he, np.where(aj > hi, .0013, np.median(he) * .8)], np.r_[ma, np.full(len(aj), np.median(ma) * .5)]; lo, hi = min(lo, aj.min()), max(hi, aj.max())
    t = (xs - lo) / (hi - lo); p = np.polyfit(t, ce, 3, w=np.sqrt(ma))
    for _ in range(3): r = np.abs(np.polyval(p, t) - ce); p = np.polyfit(t, ce, 3, w=np.sqrt(ma) * (r < max(2.5 * np.median(r), 5e-4)))
    hh = np.array([np.median(he[np.abs(t - a) < .12]) if (np.abs(t - a) < .12).any() else np.nan for a in np.linspace(0, 1, 11)]); hh = np.interp(np.linspace(0, 1, 11), np.linspace(0, 1, 11)[np.isfinite(hh)], hh[np.isfinite(hh)]).clip(.0012, .0065)
    so = m & (d > np.quantile(d[m], .6)); return dict(lo=lo, hi=hi, p=p, h=hh, coul=np.median(c[so], 0))


def egalise(B, B0, seuil=1.7):
    """un sourcil bien plus epais que l'autre au meme endroit (meche de cheveux, ombre) : on oublie son contour lu sur la photo, et il ne depasse plus l'epaisseur de l'autre"""
    if not all(B.get(s) for s in ('left', 'right')): return B
    g, p = sorted(('left', 'right'), key=lambda s: -np.mean(B[s]['h'])); r = float((B[g]['h'] / B[p]['h']).max())
    if r <= seuil: return B
    b = B0.get(g) or B[g]; print(f'sourcils : {g} {r:.1f} fois plus epais que l autre par endroits, ramene a l autre'); return {**B, g: {**b, 'h': np.minimum(b['h'], B[p]['h'])}}


def rangee(nb, B, lg, hb, graine, R):
    """une rangee de texture : poils couches, orientes comme un vrai sourcil. lg, hb : longueur et hauteur de la bande (mm)"""
    r = np.random.default_rng(graine); al = np.zeros((HR, LT), np.float32); nx = np.zeros((HR, LT, 2), np.float32); gl = np.full((HR, LT), .3, np.float32); ex, ey = LT / lg, HR / hb; pos = r.permutation(nb); garde = r.random(nb)
    for i in range(nb):
        t = (pos[i] + r.random()) / nb * .985 + .005
        if garde[i] > np.interp(t, [0, .04, .2, .8, 1], [.22, .38, 1, .95, .7]): continue                  # tete du sourcil clairsemee
        hd = 1000 * np.interp(t, np.linspace(0, 1, 11), B['h']) * np.interp(t, [0, .06, .75, 1], [.6, .95, .95, .55]); w = r.uniform(-1, .75)
        ang = np.interp(t, [0, .08, .25, .55, 1], [88, 72, 47, 27, 6]) + (-14 * w if w < 0 else -(12 + 42 * t) * w) + r.normal(0, 7); L = R['longueur_mm'] * np.interp(t, [0, .12, .5, .85, 1], [.62, .85, 1., .85, .6]) * r.normal(.95, .12)
        n = int(L * min(ex, ey) * .55); s = np.linspace(0, 1, n); a = np.radians(ang - (10 + 16 * t) * s ** 1.3); st = L / n; px = (3 + t * (lg - 6)) + np.r_[0, np.cumsum(np.cos(a))[:-1]] * st; py = hb / 2 + w * hd * .92 + np.r_[0, np.cumsum(np.sin(a))[:-1]] * st
        ep = .5 * .115 * R['epaisseur'] * r.uniform(.8, 1.25) * np.clip(1.06 - s, 0, 1) ** .6; op = r.uniform(.6, .95)
        for x, y, aa, e, q in zip(px * ex, py * ey, a, ep, s):
            k = 7; x0, y0 = int(x) - k, int(y) - k
            if x0 < 1 or y0 < 1 or x0 + 2 * k + 1 >= LT or y0 + 2 * k + 1 >= HR: continue
            gx, gy = (np.arange(x0, x0 + 2 * k + 1) + .5 - x) / ex, (np.arange(y0, y0 + 2 * k + 1) + .5 - y)[:, None] / ey; dd = -gx * np.sin(aa) + gy * np.cos(aa); l = gx * np.cos(aa) + gy * np.sin(aa); pm = 1 / min(ex, ey); v = np.clip((e + pm * .3 - np.abs(dd)) / pm + .5, 0, 1) * (np.abs(l) < st * .9 + pm) * op * min(1, (1 - q) * 9) * min(1, .35 + q * 9)
            sl = (slice(y0, y0 + 2 * k + 1), slice(x0, x0 + 2 * k + 1)); pl = v > .25; al[sl] = np.maximum(al[sl], v); f = np.clip(dd / max(e, 1e-3), -1, 1) * .8; nx[sl][pl] = np.stack([-f * np.sin(aa), f * np.cos(aa)], -1)[pl]; gl[sl][pl] = (.62 - .2 * np.abs(f))[pl]
    return al, nx, gl


if __name__ == '__main__':
    from flame_outils import idx
    from studio_serveur import repere
    import chemins
    R = {**REG, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}; O = Path(sys.argv[3]); O.mkdir(parents=True, exist_ok=True); X = np.load(sys.argv[1])['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0
    D = np.load(chemins.CH['FLAME_ASSETS']); F = D['faces'].astype(int); uvt = D['uvs'][D['uv_faces']].astype(np.float64); al = (np.asarray(Image.open(sys.argv[2]).convert('RGB'), np.float64) / 255) ** 2.2; oe = {s: V[idx(f'{s}_eyeball')].mean(0) for s in ('left', 'right')}; oe = {s: (o if abs(o[0]) else o) for s, o in oe.items()}
    B, Zs, PEAU, GU, CP, B0 = {}, {}, [], {}, {}, {}
    if R['reperes']:
        try: GU = sur_photo(R['reperes'], V, F)
        except Exception as e: print('sourcils : reperes de la photo illisibles :', e)
        try: CP = contour_photo(R['reperes'], R['photo'], V, F) if R.get('photo') else {}
        except Exception as e: print('sourcils : contour de la photo illisible :', e)
    for s, sx in (('left', 1), ('right', -1)):
        x = oe[s][0]; cadre = (min(x - sx * .034, x + sx * .036), max(x - sx * .034, x + sx * .036), oe[s][1] + .002, oe[s][1] + .042); z, c = front(V, F, uvt, al, cadre); q_ = c[z > -8]; PEAU.append(q_[q_.mean(1) > np.quantile(q_.mean(1), .5)]); Zs[s] = (z, cadre); B[s] = B0[s] = reperer(z, c, cadre, oe[s], sx, GU.get(s))
        if s in CP:                                                    # la photo donne la forme et l'epaisseur ; la texture seulement la couleur
            n_ = depuis_contour(CP[s]); y_ = np.polyval(n_['p'], np.linspace(0, 1, 9))
            if .024 < n_['hi'] - n_['lo'] < .066 and (y_ > oe[s][1] + .002).all() and y_.max() > oe[s][1] + .006 and (y_ < oe[s][1] + .040).all(): B[s] = {**(B[s] or dict(coul=np.quantile(c[z > -8], .1, axis=0))), **n_}
        if len(sys.argv) > 5:
            im = (np.clip(c[::-1], 0, 1) ** (1 / 2.2) * 255).astype(np.uint8).copy()
            if B[s]:
                b = B[s]; t = np.linspace(0, 1, 60); xx = ((sx * (b['lo'] + t * (b['hi'] - b['lo'])) - cadre[0]) / PX); h_ = np.interp(t, np.linspace(0, 1, 11), b['h'])
                for k, cl in ((0, (255, 0, 0)), (1, (0, 160, 255)), (-1, (0, 160, 255))): cv2.polylines(im, [np.stack([xx, im.shape[0] - (np.polyval(b['p'], t) + k * h_ - cadre[2]) / PX], 1).round().astype(np.int32)], False, cl, 1)
            Image.fromarray(im).save(O / f'sourcil_repere_{s}.png')
    B = egalise(B, B0)
    if not any(B.values()): sys.exit('sourcils : introuvables dans la texture')
    for a, b in (('left', 'right'), ('right', 'left')): B[a] = B[a] or B[b]                  # un sourcil non trouve : symetrique de l'autre
    Ps, Ns, Us, Fs, Bd, A, NX, G = [], [], [], [], [], [], [], []; tot = 0; nu, nv = 44, 9; mms = []
    for j, (s, sx) in enumerate((('left', 1), ('right', -1))):
        b = B[s]; t = np.linspace(0, 1, 200); lg0 = 1000 * np.linalg.norm(np.diff(np.stack([b['lo'] + t * (b['hi'] - b['lo']), np.polyval(b['p'], t)], 1), axis=0), axis=1).sum(); lg = lg0 + 6; hb = 2000 * b['h'].max() + 11; mms.append(lg); dt = 3 / lg0
        z, cadre = Zs[s]; z = np.where(z > -8, z, np.nan); ix = ndi.distance_transform_edt(np.isnan(z), return_distances=False, return_indices=True); z = ndi.gaussian_filter(z[tuple(ix)], 4)
        for k in range(2): a, n_, g = rangee(int(125 * R['densite'] * np.clip(np.median(b['h']) / .0026, 1, 2.4)), b, lg, hb, 5 + 7 * k + 31 * j, R); A.append(a); NX.append(n_); G.append(g)
        for bande, (rang, haut, dec) in enumerate(((0, .15, 0.), (1, .55, .0), (0, 1., .012))):
            tt = np.linspace(-dt, 1 + dt, nu) + dec; xa = b['lo'] + tt * (b['hi'] - b['lo']); tc = tt.clip(0, 1); pe = np.polyval(np.polyder(b['p']), tc) / (b['hi'] - b['lo']); ya = np.polyval(b['p'], tc) + (tt - tc) * (b['hi'] - b['lo']) * pe; no = unit(np.stack([-pe, np.ones(nu)], 1)); vv = np.linspace(0, 1, nv); of = (vv - .5) * hb / 1000
            x_, y_ = xa[:, None] + no[:, :1] * of, ya[:, None] + no[:, 1:] * of; Q = np.stack([sx * x_, y_, ndi.map_coordinates(z, [(y_ - cadre[2]) / PX - .5, (sx * x_ - cadre[0]) / PX - .5], order=1, mode='nearest')], -1); du, dv = np.gradient(Q, axis=0), np.gradient(Q, axis=1); n = unit(np.cross(du, dv)); n = n * np.sign(n[..., 2:]); Q = Q + n * (haut * R['relief_mm'] / 1000 * np.interp(tt, [0, 1], [1.1, .6]))[:, None, None]
            i = np.arange(nu * nv).reshape(nu, nv) + tot; tot += nu * nv; q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4); Ps.append(Q.reshape(-1, 3)); Ns.append(n.reshape(-1, 3)); Us.append(np.stack(np.broadcast_arrays(np.linspace(0, 1, nu)[:, None], ((2 * j + rang) + vv[None].clip(.004, .996)) / 4), -1).reshape(-1, 2)); Fs.append(np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])); Bd.append(np.full(2 * len(q), len(Bd)))
    P, N, U, Fc, Bd = [np.concatenate(v) for v in (Ps, Ns, Us, Fs, Bd)]; A, NX, G = (np.concatenate(v, 0)[::-1] for v in (A, NX, G)); nm = np.concatenate([NX, np.sqrt(np.maximum(1 - (NX ** 2).sum(-1, keepdims=True), .05))], -1); c = np.mean([b['coul'] for b in B.values()], 0); c = c * np.clip(.46 * c.mean(), .008, .06) / max(c.mean(), 1e-4)
    if R['coul_rel']: c = np.clip(np.median(np.concatenate(PEAU), 0) * np.array(R['coul_rel']) * .62, .0035, .4)      # teinte de la photo, rapportee a la peau de la texture
    u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); sv = lambda a, n: Image.fromarray(a).save(O / f'sourcils_{n}.png'); sv(np.dstack([np.broadcast_to(u8(c ** (1 / 2.2)), A.shape + (3,)), u8(A)]), 'couleur'); sv(u8(A), 'alpha'); sv(u8(nm * .5 + .5), 'normal'); sv(u8(G), 'glossiness'); sv(u8(1 - G), 'roughness'); mr = np.zeros(A.shape + (3,), np.uint8); mr[..., 1] = u8(1 - G); sv(mr, 'mr')
    np.savez_compressed(O / 'sourcils.npz', P=P, N=N, UV=U, F=Fc, bande=Bd, mm=np.mean(mms), alpha=A.astype(np.float32), normale=nm.astype(np.float32), gloss=G.astype(np.float32), couleur=c); glb(O / 'sourcils.glb', P, N, U, Fc, O / 'sourcils_couleur.png', O / 'sourcils_normal.png', O / 'sourcils_mr.png', 'sourcils'); (O / 'sourcils_mr.png').unlink()
    (O / 'sourcils.json').write_text(json.dumps(R, indent=1)); print('OK sourcils :', {s: f"{1000 * (b['hi'] - b['lo']):.0f} mm, epaisseur {2000 * b['h'].max():.1f} mm" for s, b in B.items()}, 'couleur', c.round(4))
