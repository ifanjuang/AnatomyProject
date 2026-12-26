"""Bord des paupieres : une seule surface arrondie, de la peau jusqu'au contact avec l'oeil (muqueuse rose en bas, ligne sombre a la racine des cils en haut) ; oeil vu dans l'ouverture (muqueuse rose humide + caroncule au coin de l'oeil) et fin film de larme pose dessus. worker.
usage : larme.py <cam.npz> <albedo.png> <dossier sortie> [reglages json : bas_mm, haut_mm, caroncule_mm, coin_mm, film_mm, force, fond : 1 si la peau est deja ouverte devant l'oeil]
Ecrit paupiere.{npz,glb} et larme.{npz,glb} + textures. Dessin plausible, teinte tiree des levres et de la peau de la personne."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T)); from cils import unit, glb, bords, courbe, fond_lisse, ouverture
REG = dict(trait=.92, repli_mm=1.6, bas_mm=.44, haut_mm=.3, epaisseur_mm=.28, peau_mm=.75, caroncule_mm=.2, coin_mm=2.6, film_mm=.15, vaisseaux=1.0, force=1.0, fond=0); TW, TH = 2048, 512
u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8)


def texture(graine, lg, large):
    """muqueuse, u : coin interieur -> exterieur, v : bord des cils -> oeil. Retour teinte relative, relief, glossiness, alpha"""
    r = np.random.default_rng(graine); u = ((np.arange(TW) + .5) / TW)[None]; v = ((np.arange(TH) + .5) / TH)[:, None]; br = lambda a, b: (lambda q: q / q.std())(ndi.gaussian_filter(r.normal(0, 1, (TH, TW)), (b, a)))
    ve = np.zeros((TH, TW), np.float32)
    for _ in range(46):                                                # petits vaisseaux, surtout en travers du bord
        x, y, a = r.random() * TW, r.uniform(.1, .9) * TH, r.uniform(-.6, .6) + r.choice([0, np.pi]); p = []
        for _ in range(int(r.uniform(15, 55))): p.append((x, y)); a += r.normal(0, .22); x += 7 * np.cos(a); y += 7 * np.sin(a) * 2.2
        cv2.polylines(ve, [np.array(p).round().astype(np.int32)], False, float(r.uniform(.25, .8)), int(r.integers(1, 4)), cv2.LINE_AA)
    ve = ndi.gaussian_filter(ve, 1.6); coin = np.exp(-(u * lg / 2.6) ** 2); po = np.zeros((TH, TW), np.float32)
    for x in np.arange(.14, .95, 1.05 / lg): cv2.ellipse(po, (int((x + r.normal(0, .004)) * TW), int((.2 + r.normal(0, .02)) * TH)), (int(.11 / lg * TW), int(.11 / large * TH * .7)), 0, 0, 360, 1., -1, cv2.LINE_AA)
    po = ndi.gaussian_filter(po, 4); t = np.ones((TH, TW, 3)) * (1 + .05 * br(40, 20))[..., None]
    t = t * (1 - ve[..., None] * np.array([.12, .45, .40])) * (1 - coin[..., None] * np.array([.04, .24, .20])) * (1 + po[..., None] * np.array([.05, .12, .10])) * (1 - .16 * np.clip((v - .72) / .28, 0, 1)[..., None])
    h = .5 * br(9, 9) + 1.2 * coin * br(16, 22) - 1.2 * po; gl = np.clip(.74 + .12 * v + .04 * br(12, 12) - .1 * po, 0, 1); s = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))
    return t, h, np.broadcast_to(gl, h.shape), s(v / .45) * s((1 - v) / .22) * s(u / .015) * s((1 - u) / .03) * .92


def vaisseaux(graine, larg, haut, px=40):
    """petits vaisseaux du blanc : partent des deux coins vers l'iris, se ramifient et s'amincissent. Carte 0-1 a px points par mm"""
    g = np.random.default_rng(graine); m = np.zeros((int(haut * px), int(larg * px)), np.float32)
    def trace(x, y, a, ep, lg, fo):
        p = [(x, y)]
        for _ in range(int(lg / .25)):
            a += g.normal(0, .16); x += .25 * np.cos(a); y += .25 * np.sin(a); p.append((x, y))
            if ep > .05 and g.random() < .05: trace(x, y, a + g.choice([-1, 1]) * g.uniform(.3, .7), ep * .6, lg * .45, fo * .75)
        q = np.array(p); c = np.zeros_like(m); n = len(q)
        for k in range(n - 1): cv2.line(c, tuple((q[k] * px).astype(int)), tuple((q[k + 1] * px).astype(int)), float(fo * (1 - .8 * k / n)), max(1, int(round(ep * px * (1 - .5 * k / n)))), cv2.LINE_AA)
        np.maximum(m, c, out=m)
    for cote in (0, 1):
        for _ in range(11 if cote == 0 else 9): trace(g.uniform(.5, 5) if cote == 0 else larg - g.uniform(.5, 4), g.uniform(.12, .88) * haut, (0 if cote == 0 else np.pi) + g.normal(0, .35), g.uniform(.03, .075), g.uniform(3, 8), g.uniform(.3, 1))
    return ndi.gaussian_filter(m, .7) + .5 * ndi.gaussian_filter(m, 5)


def coin(E, b, rose, R, oeil=None, graine=0, ton=1., nu=1536, nv=512):
    """oeil vu dans l'ouverture : meme image que le globe (iris compris, oeil(x, y) -> couleur, dedans, distance a l'iris), blanc au dela, repli et caroncule roses au coin,
    ombre de contact des paupieres et vaisseaux. Opaque : un seul fond, sans couture avec le globe. Retour sommets, normales, couleur lineaire, alpha"""
    from gnm_yeux import BLANC
    t = np.linspace(0, 1, nu); H, B = (np.stack([np.interp(t, np.linspace(0, 1, len(P)), P[:, k]) for k in range(3)], 1) for P in b); v = np.linspace(0, 1, nv)[None, :, None]; Q = B[:, None] * (1 - v) + H[:, None] * v
    px = [(Q[..., 1] - E['o'][1]) / E['p'] - .5, (Q[..., 0] - E['o'][0]) / E['p'] - .5]; lit = lambda m: ndi.map_coordinates(m.astype(np.float64), px, order=1, mode='nearest'); Q[..., 2] = lit(E['zs']) + .00006
    x = Q[..., 0]; xi, xe = (x.min(), x.max()) if E['sx'] > 0 else (x.max(), x.min()); d_int, d_ext = 1000 * np.abs(x - xi), 1000 * np.abs(x - xe); s = lambda q: np.clip(q, 0, 1) ** 2 * (3 - 2 * np.clip(q, 0, 1))
    blanc = np.asarray(BLANC, np.float64) * .92 * ton; pli = .55 * blanc + .45 * rose * 1.25; ca = rose * np.array([1.22, .91, .89]); d_c = d_int * 4 / R['coin_mm']; w1, w2, w3 = s((6.6 - d_c) / 2.4), s((4.0 - d_c) / 1.1), s((1.8 - d_ext) / 1.6) * .7; rep = np.exp(-((d_c - 4.3) / .35) ** 2)
    c = blanc * np.ones(Q.shape); hors = np.ones(x.shape)
    if oeil is not None: ce, dd, di = oeil(Q); c = c * (1 - dd[..., None]) + ce * dd[..., None]; hors = s((di - 1.04) / .16)                    # hors : blanc de l'oeil, 0 dans l'iris
    ros = hors * (.10 + .3 * s((10 - d_int) / 8) + .26 * s((8 - d_ext) / 7)); c = c * (1 - ros[..., None] * np.array([.05, .30, .34]))              # blanc plus rose vers les coins
    lg, ht = 1000 * np.ptp(x), 1000 * np.linalg.norm(H - B, axis=1).max() + 1; vx = vaisseaux(graine, lg, ht); y0 = Q[..., 1].min(); ve = ndi.map_coordinates(vx, [1000 * (Q[..., 1] - y0) * 40, (d_int if graine % 2 == 0 else d_int) * 40], order=1, mode='nearest')
    c = c * (1 - (R['vaisseaux'] * hors * ve)[..., None] * np.array([.12, .46, .44]))
    c = c * (1 - w1[..., None]) + pli * w1[..., None]; c = c * (1 - w2[..., None]) + ca * w2[..., None]; c = c * (1 - w3[..., None]) + pli * w3[..., None]; c = c * (1 - .20 * rep)[..., None]
    h = 1000 * np.linalg.norm(H - B, axis=1)[:, None]; dh = np.maximum((1 - v[..., 0]) * h - R['haut_mm'], 0); db = np.maximum(v[..., 0] * h - R['bas_mm'], 0)
    c = c * ((1 - .55 * np.exp(-(dh / 1.25))) * (1 - .34 * np.exp(-(db / .55))))[..., None]                                                    # ombre de contact : forte au ras des paupieres, effacee en 1 a 2 mm
    Q[..., 2] += .0002 * R['coin_mm'] * np.exp(-((d_c - 2.2) / 1.3) ** 2) * np.sin(np.pi * v[..., 0]) ** .8; n = np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1)); n = unit(n * np.sign(n[..., 2:].mean()))
    # eclairage : celui d'une sphere lisse. Le fond remonte pres des paupieres pour ne pas laisser de trou ; eclaire tel quel, il dessinerait un pli dans le blanc
    m = np.zeros(x.shape, bool); m[nu // 5:-nu // 5, nv // 4:-nv // 4] = True; g = Q[m]; q_ = np.linalg.lstsq(np.c_[2 * g, np.ones(len(g))], (g ** 2).sum(1), rcond=None)[0]; r_ = np.sqrt(max(q_[3] + (q_[:3] ** 2).sum(), 0))
    ce_ = q_[:3] if .009 < r_ < .017 and q_[2] < g[:, 2].min() else np.array([g[:, 0].mean(), g[:, 1].mean(), g[:, 2].max() - .0125]); sph = unit(Q - ce_)
    n = unit(sph * (1 - .8 * w2[..., None]) + n * .8 * w2[..., None]); n = unit(n + np.array([0, 0, .6])); return Q, n, c, np.ones(x.shape)


def ecrit_coin(L, O, fond=None):
    NU, NV = L[0][0].shape[:2]; iu, iv = np.linspace(0, NU - 1, 220).round().astype(int), np.linspace(0, NV - 1, 28).round().astype(int); nu, nv = len(iu), len(iv); q = np.arange(nu * nv).reshape(nu, nv); q = np.stack([q[:-1, :-1], q[1:, :-1], q[1:, 1:], q[:-1, 1:]], -1).reshape(-1, 4); f = np.concatenate([q[:, [0, 1, 2]], q[:, [0, 2, 3]]]); P, N, U, Fc, T_ = [], [], [], [], []
    for k, (Q, n, c, a) in enumerate(L):                               # atlas : un oeil par moitie
        u, v = np.linspace(.002, .998, NU)[iu], (np.linspace(.01, .99, NV)[iv] + k) / len(L); P.append(Q[iu][:, iv].reshape(-1, 3)); N.append(n[iu][:, iv].reshape(-1, 3)); U.append(np.stack(np.meshgrid(u, v, indexing='ij'), -1).reshape(-1, 2)); Fc.append(f + k * nu * nv)
        T_.append(cv2.resize(np.dstack([c, a]).transpose(1, 0, 2).astype(np.float32), (2048, 512), interpolation=cv2.INTER_LINEAR))
    im = np.concatenate(T_, 0)[::-1]; rgb, a = im[..., :3], im[..., 3]; Image.fromarray(np.dstack([u8(rgb ** (1 / 2.2)), u8(a)])).save(O / 'coin_couleur.png'); Image.fromarray(np.full((8, 8, 3), (128, 128, 255), np.uint8)).save(O / '_n.png'); Image.fromarray(np.full((8, 8, 3), (0, 60, 0), np.uint8)).save(O / '_m.png')
    if fond: q_ = np.concatenate([cv2.resize(z[2].transpose(1, 0, 2).astype(np.float32), (2048, 512), interpolation=cv2.INTER_LINEAR) for z in fond], 0)[::-1]; Image.fromarray(u8(q_ ** (1 / 2.2))).save(O / 'coin_fond.png')
    P, N, U, Fc = (np.concatenate(z) for z in (P, N, U, Fc)); f4 = lambda z: np.ascontiguousarray(z).astype(np.float32); nm = np.zeros(a.shape + (3,)); nm[..., 2] = 1
    np.savez_compressed(O / 'coin.npz', P=P, N=N, UV=U, F=Fc, bande=np.repeat(np.arange(len(L)), len(f)), mm=30., alpha=f4(a), normale=f4(nm), gloss=f4(np.full(a.shape, .76)), couleur=np.ones(3), rgb=f4(rgb)); glb(O / 'coin.glb', P, N, U, Fc, O / 'coin_couleur.png', O / '_n.png', O / '_m.png', 'coin'); [(O / z).unlink() for z in ('_n.png', '_m.png')]


if __name__ == '__main__':
    from flame_outils import idx
    from studio_serveur import repere
    import chemins
    R = {**REG, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}; O = Path(sys.argv[3]); O.mkdir(parents=True, exist_ok=True); X = np.load(sys.argv[1])['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0; D = np.load(chemins.CH['FLAME_ASSETS']); F = D['faces'].astype(int)
    al = (np.asarray(Image.open(sys.argv[2]).convert('RGB'), np.float64) / 255) ** 2.2; S = al.shape[0]; uv = np.zeros((5023, 2)); uv[F.ravel()] = D['uvs'][D['uv_faces']].reshape(-1, 2); teinte = lambda g: np.median((lambda c: c[c.sum(1) > .02])(al[((1 - uv[g, 1]) * S).astype(int).clip(0, S - 1), (uv[g, 0] * S).astype(int).clip(0, S - 1)]), 0)
    lv, pe = teinte(idx('lips')), teinte(idx('face')); rose = (.3 * lv + .7 * pe); rose = (.75 * rose + .25 * rose.mean()); rose = rose / rose.mean() * np.clip(.8 * rose.mean(), .17, .30) * np.array([1.04, .94, .95]); M, L_ = [[] for _ in range(5)], [[] for _ in range(5)]; nu, nv = 140, 21; mm = []
    def pose(B, Q, uu, vv):
        n = unit(np.cross(np.gradient(Q, axis=0), np.gradient(Q, axis=1))); n *= np.sign(n[..., 2:].mean()); n = unit(n + np.array([0, 0, 1.1])); a, b = Q.shape[:2]; i = np.arange(a * b).reshape(a, b) + sum(map(len, B[0])); k = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4)
        for l, x in zip(B, (Q.reshape(-1, 3), n.reshape(-1, 3), np.stack(np.broadcast_arrays(uu[:, None], vv[None]), -1).reshape(-1, 2), np.concatenate([k[:, [0, 1, 2]], k[:, [0, 2, 3]]]), np.full(2 * len(k), len(B[4])))): l.append(x)
    from gnm_yeux import charger, uv_oeil, lire, POLES
    from gnm_flame import axes_tete
    yx = charger(Path(sys.argv[2]).parent); fj = Path(sys.argv[2]).parent / 'yeux.json'; ri_ = {k: q['ri'] for k, q in json.loads(fj.read_text(encoding='utf-8')).items()} if fj.exists() else dict(left=.42, right=.42); coins = []; fonds, prof = [], {}; ton_ = np.array(next(iter(json.loads(fj.read_text(encoding='utf-8')).values())).get('ton_blanc', [1, 1, 1])) if fj.exists() else np.ones(3)
    def profondeur(s, C, r):                                             # iris en retrait derriere la cornee, pour le studio : repere de l'oeil et dome qui passe par le limbe (mm reels)
        from gnm_yeux import base, RG
        cg = X[idx(f'{s}_eyeball')].mean(0); g = unit(X[POLES[s]] - cg); a, b_ = base(g, axes_tete(X)[1]); rl = ri_[s] * RG; h = float(np.sqrt(max(r * r - rl * rl, 0))); rc = .0078; hc = h - float(np.sqrt(rc * rc - rl * rl)); plan = h - .0007
        x_ = np.linspace(.02, .97, 40) * rl; z_ = hc + np.sqrt(rc * rc - x_ * x_); th = np.arcsin(x_ / rc); de = th - np.arcsin(x_ / rc / 1.336); xt = x_ - (z_ - plan) * np.tan(de); co = np.polyfit((xt / rl) ** 2, x_ / xt, 3)[::-1]      # la photo montre deja l'iris a travers la cornee : on annule ce grossissement de face
        return dict(centre=C.tolist(), a=(a @ R0).tolist(), b=(b_ @ R0).tolist(), g=(g @ R0).tolist(), rayon=float(r), limbe=float(rl), ri=float(ri_[s]), hc=float(hc), rc=rc, plan=float(plan), corr=[float(q) for q in co])
    def image_oeil(s, C, r, E):                                           # couleur du globe vu de face, comme si la paupiere ne le cachait pas
        up = axes_tete(X)[1]; cg = X[idx(f'{s}_eyeball')].mean(0)
        cam = -o0 @ R0 - C; vue = cam[:2] / cam[2]
        def f(Q):
            pt = Q - C; di = unit(np.stack([-.85 * vue[0], -.85 * vue[1], -np.ones(1)[0]])); b_ = pt @ di; q_ = b_ ** 2 - (pt ** 2).sum(-1) + r ** 2; P_ = Q + (-b_ - np.sqrt(np.maximum(q_, 0)))[..., None] * di      # rayon de la photo principale jusqu'au globe lisse : l'iris reste rond, meme la ou le fond remonte vers la paupiere
            bord = 1 - np.sqrt(np.clip(q_, 0, None)) / r; P = P_ @ R0.T + o0; u, v, _ = uv_oeil(P, cg, X[POLES[s]], up); return lire(yx[s], u, v), np.clip((.6 - bord) / .1, 0, 1), np.hypot(u, v) / ri_[s]
        return f
    for s, sx in (('left', 1), ('right', -1)):
        g = idx(f'{s}_eyeball'); b = bords(V, F, g, None)
        if b is None: continue
        av = g[V[g, 2] > V[g, 2].mean()]; q = np.linalg.lstsq(np.c_[2 * V[av], np.ones(len(av))], (V[av] ** 2).sum(1), rcond=None)[0]; C, r = q[:3], np.sqrt(q[3] + (q[:3] ** 2).sum()); E = ouverture(V, F, g); E['zs'] = fond_lisse(E['zs'], E['o'], E['p'], C, r) if R['fond'] else E['zs']; oeil = lambda A: ndi.map_coordinates(E['zs'], [((A[..., 1] - E['o'][1]) / E['p'] - .5), ((A[..., 0] - E['o'][0]) / E['p'] - .5)], order=1, mode='nearest'); coins.append(coin(E, b, rose, R, image_oeil(s, C, r, E) if yx else None, 21 + (sx > 0), ton_))
        if yx: fonds.append(coin(E, b, rose, R, None, 21 + (sx > 0), ton_)); prof[s] = profondeur(s, C, r)
        ouv = [P[np.argsort(sx * P[:, 0])] for P in b]; t = np.linspace(.004, .99, nu); h_ = ouv[0]; dv = unit(h_[-1] - h_[-20]); dv = unit(dv * [1, .55, 1]); ouv[0] = np.concatenate([h_, h_[-1] + dv * np.linspace(0, R['repli_mm'] / 1000, 16)[1:, None]])
        zp_ = np.where((E['zp'] > -8) & ~E['ouv'], E['zp'], np.nan); i_ = ndi.distance_transform_edt(np.isnan(zp_), return_distances=False, return_indices=True); zp_ = ndi.gaussian_filter(zp_[tuple(i_)], 3); peau = lambda A: ndi.map_coordinates(zp_, [((A[..., 1] - E['o'][1]) / E['p'] - .5), ((A[..., 0] - E['o'][0]) / E['p'] - .5)], order=1, mode='nearest'); S_ = lambda q: np.clip(q, 0, 1) ** 2 * (3 - 2 * np.clip(q, 0, 1))
        for haut in (0, 1):                                            # coupe du bord : peau (v=0) -> arete arrondie (v=.45) -> contact avec l'oeil (v=1)
            P, lg = courbe(ouv[0] if haut else ouv[1], t); au, _ = courbe(ouv[1] if haut else ouv[0], t); sg = -1. if haut else 1.; mm.append(lg * 1000); d = t * lg * 1000; co = np.exp(-(d / 2.4) ** 2); bout = S_(t / .05) * S_((1 - t) / .06)
            jour = np.abs(au[:, 1] - P[:, 1]); la = (R['haut_mm'] if haut else R['bas_mm'] + R['caroncule_mm'] * co) / 1000 * (.35 + .65 * bout); la = np.minimum(la, jour * .42 + 5e-5); th = R['epaisseur_mm'] / 1000 * (.25 + .75 * bout) * np.minimum(1, jour / .0035); de = R['peau_mm'] / 1000 * (.5 + .5 * bout)
            v = np.linspace(0, 1, nv); a1, a2 = np.clip(1 - v / .45, 0, 1), np.clip((v - .45) / .55, 0, 1); Q = np.repeat(P[:, None], nv, 1); Q[..., 1] += sg * (la[:, None] * a2 - de[:, None] * a1); zo_, zi_ = peau(Q), oeil(Q); k_ = S_((v - .18) / .27)[None]; base = zo_ * (1 - k_) + np.maximum(zo_, zi_) * k_; ar = base[:, [int(round(.45 * (nv - 1)))]]
            Q[..., 2] = np.where(v[None] < .45, base + .00005 + .00013 * S_(v / .12) + th[:, None] * S_(v / .45), zi_ + .00005 + (np.maximum(ar - zi_, 0) + th[:, None]) * np.sqrt(np.maximum(1 - a2 ** 2, 0))); Q[..., 2] = np.maximum(ndi.gaussian_filter1d(Q[..., 2], 1.4, axis=0), zi_ + .00004)
            pose(M, Q, t, (haut + v.clip(.004, .996)) / 2)
            on_ = ndi.gaussian_filter1d(np.random.default_rng(31 + haut + 2 * (sx > 0)).normal(0, 1, nu), 5); on_ /= np.abs(on_).max(); e = Q[:, -2].copy(); e[:, 2] += .00012; w = R['film_mm'] / 1000 * (1 - .55 * haut) * (.8 + .4 * on_) * bout; a = np.linspace(0, np.pi / 2, 6); K = np.repeat(e[:, None], 6, 1); K[..., 1] += sg * w[:, None] * (1 - np.cos(a)) * 1.2; z1 = oeil(K[:, -1]) + .00007; K[..., 2] = np.maximum(e[:, 2:] + (z1 - e[:, 2])[:, None] * np.sin(a), oeil(K) + .00007); pose(L_, K, t, np.linspace(0, 1, 6))      # menisque : fin, irregulier, dans le creux
    if not mm: sys.exit('paupieres introuvables')
    ecrit_coin(coins, O, fonds)
    if prof:
        for s in prof: q = yx[s]; m = q.shape[0]; w = int(m * .5 * 1.12 * ri_[s]); d = q[m // 2 - w:m // 2 + w, m // 2 - w:m // 2 + w]; Image.fromarray(u8(cv2.resize(d.astype(np.float32), (1024, 1024), interpolation=cv2.INTER_CUBIC).clip(0, 1) ** (1 / 2.2))).save(O / f'coin_iris_{s}.png'); prof[s]['bord'] = 2 * w / m / ri_[s]
        (O / 'coin_iris.json').write_text(json.dumps(prof), encoding='utf-8')
    tx = [texture(8 + k, np.mean(mm), R['haut_mm'] if k else R['bas_mm']) for k in (0, 1)]; v_ = ((np.arange(TH) + .5) / TH)[:, None]; u_ = ((np.arange(TW) + .5) / TW)[None]; s_ = lambda q: np.clip(q, 0, 1) ** 2 * (3 - 2 * np.clip(q, 0, 1)); fin_ = s_(u_ / .03) * s_((1 - u_) / .05); peau_r = np.clip(pe / np.maximum(rose, 1e-3), .3, 3)
    m_ = s_((v_ - .12) / .38)[..., None]; bas = tx[0][0] * np.array([1.0, .86, .85]) * .95 * m_ + peau_r * .92 * (1 - m_); bas = bas * (1 - .5 * s_((v_ - .74) / .26))[..., None]; tx[0] = (bas, tx[0][1], tx[0][2], s_((v_ - .06) / .46) * s_((1 - v_) / .05) * fin_ * np.ones((1, TW)))      # peau -> muqueuse -> creux sombre au contact
    hau = np.ones((TH, TW, 3)) * (np.array([.13, .10, .09]) * (1 + .5 * s_((v_ - .4) / .4)))[:, None, :].reshape(TH, 1, 3); tx[1] = (hau, tx[1][1] * .4, tx[1][2] - .25, s_((v_ + .02) / .2) * s_((1 - v_) / .4) * R['trait'] * fin_ * np.ones((1, TW)))      # en haut : racine des cils, fondue dans l'ombre
    c, h, gl, a = (np.concatenate([q[k] for q in tx], 0)[::-1] for k in range(4)); rgb = np.clip(c * rose, 0, 1); gx, gy = np.gradient(h, axis=1), -np.gradient(h, axis=0); nm = unit(np.dstack([-gx * 1.4, -gy * 1.0, np.ones_like(h)]))
    sv = lambda x, n: Image.fromarray(x).save(O / n); sv(np.dstack([u8(rgb ** (1 / 2.2)), u8(a)]), 'paupiere_couleur.png'); sv(u8(a), 'paupiere_alpha.png'); sv(u8(nm * .5 + .5), 'paupiere_normal.png'); sv(u8(gl), 'paupiere_glossiness.png'); sv(u8(1 - gl), 'paupiere_roughness.png'); mr = np.zeros(a.shape + (3,), np.uint8); mr[..., 1] = u8(1 - gl); sv(mr, '_mr.png')
    P, N, U, Fc, Bd = [np.concatenate(x) for x in M]; f4 = lambda x: np.ascontiguousarray(x).astype(np.float32); np.savez_compressed(O / 'paupiere.npz', P=P, N=N, UV=U, F=Fc, bande=Bd, mm=np.mean(mm), alpha=f4(a), normale=f4(nm), gloss=f4(gl), couleur=rose, rgb=f4(rgb)); glb(O / 'paupiere.glb', P, N, U, Fc, O / 'paupiere_couleur.png', O / 'paupiere_normal.png', O / '_mr.png', 'paupiere')
    u = ((np.arange(1024) + .5) / 1024)[None]; v = (1 - (np.arange(128) + .5) / 128)[:, None]; on = ndi.gaussian_filter1d(np.random.default_rng(4).normal(0, 1, 1024), 30); on /= np.abs(on).max(); A = (np.sin(np.pi * np.clip(v * .9 + .1, 0, 1)) ** .6 * np.clip(u * 30, 0, 1) * np.clip((1 - u) * 30, 0, 1) * (1 + .25 * on[None])).clip(0, 1); n2 = np.zeros((128, 1024, 3)); n2[..., 2] = 1; g2 = np.full((128, 1024), .97)
    sv(np.dstack([np.full((128, 1024, 3), 200, np.uint8), u8(A * .16 * R['force'])]), 'larme_couleur.png'); sv(u8(A), 'larme_alpha.png'); sv(u8(n2 * .5 + .5), '_n.png'); mr = np.zeros((128, 1024, 3), np.uint8); mr[..., 1] = 8; sv(mr, '_mr.png')
    P, N, U, Fc, Bd = [np.concatenate(x) for x in L_]; np.savez_compressed(O / 'larme.npz', P=P, N=N, UV=U, F=Fc, bande=Bd, mm=np.mean(mm), alpha=f4(A), normale=f4(n2), gloss=f4(g2), couleur=np.ones(3), humide=.5 * R['force']); glb(O / 'larme.glb', P, N, U, Fc, O / 'larme_couleur.png', O / '_n.png', O / '_mr.png', 'larme'); [(O / x).unlink() for x in ('_n.png', '_mr.png')]; print('OK paupiere interieure + larme, teinte', rose.round(3))
