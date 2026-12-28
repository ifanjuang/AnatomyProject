"""Matiere du corps : rugosite, reflets (specular) et grain de peau en vraies dimensions ; tissu sur la sous-couche. worker.
usage : corps_peau.py grain <dossier scan 8K>  -> grain_peau.png (RVBA repetable, 1024 px = GRAIN_MM : pente x, pente y, creux, rugosite) ; une seule fois
        corps_peau.py zones <morpho.npz>       -> corps_zones.npz (zones seches et grasses par sommet MHR) ; une seule fois
        corps_peau.py <dossier corps> [8192]   -> corps_specular.png, corps_roughness.png, corps_normal_detail.png, et la rugosite dans corps.glb
Le grain est pose par projection sur trois axes, dans le repere du corps : meme echelle partout, aucune couture. teint.js fait pareil en direct. Peau seulement la ou elle est deja visible ; la sous-couche est un tissu opaque."""
import sys, json, struct, numpy as np, cv2
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from chemins import donnee
T = Path(__file__).parent; GRAIN_MM = 52.; TISSU_MM = 1.6
u8 = lambda x: (np.clip(x, 0, 1) * 255 + .5).astype(np.uint8); unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)
def repetable(a, b=160):                                               # bords fondus : le motif se repete sans ligne ; melange qui garde le contraste
    n = a.shape[0] - b; r = a[:n, :n].copy(); t = np.linspace(0, 1, b, dtype=np.float32); w = np.sqrt(t * t + (1 - t) ** 2); s = (n, 1) if a.ndim == 2 else (n, 1, 1)
    m = a.mean((0, 1)); a = a - m; h = a[:, :n].copy(); h[:, :b] = (a[:, :b] * t.reshape(1, b, *[1] * (a.ndim - 2)) + a[:, n:n + b] * (1 - t).reshape(1, b, *[1] * (a.ndim - 2))) / w.reshape(1, b, *[1] * (a.ndim - 2))
    v = h[:n].copy(); v[:b] = (h[:b] * t.reshape(b, 1, *[1] * (a.ndim - 2)) + h[n:n + b] * (1 - t).reshape(b, 1, *[1] * (a.ndim - 2))) / w.reshape(b, 1, *[1] * (a.ndim - 2)); return v + m
def grain(scan):
    R = Path(scan) / 'Textures/JPG/Face'; y, x, c = 6250, 1000, 1024 + 160; k = {n: cv2.imread(str(R / f'Face_{n}.jpg'))[y:y + c, x:x + c].astype(np.float32) / 255 for n in ('Normal', 'Roughness', 'Specular')}
    n = k['Normal'][..., ::-1] * 2 - 1; p = np.stack([n[..., 0], -n[..., 1]], -1) / np.maximum(n[..., 2:], .2); hp = lambda q, s: q - cv2.GaussianBlur(q, (0, 0), s); a = np.dstack([hp(p, 40), hp(k['Specular'].mean(-1), 40), hp(k['Roughness'].mean(-1), 40)]); a = repetable(a); e = a.std((0, 1)); a = np.clip(a / (e * 3.2), -1, 1) * .5 + .5
    im = u8(a); cv2.imwrite(str(donnee('grain_peau.png')), im[..., [2, 1, 0, 3]])
    c = 2048 + 320; al = cv2.imread(str(R / 'Face_Albedo.jpg'))[5350:5350 + c, 150:150 + c].astype(np.float32) / 255; al = np.log2(np.maximum(al, .02) ** 2.2); al = al - cv2.GaussianBlur(al, (0, 0), 170, borderType=cv2.BORDER_REFLECT); al = np.clip(repetable(al, 320), -.5, .5); cv2.imwrite(str(donnee('grain_couleur.png')), u8(al - al.mean((0, 1)) + .5))      # variations de couleur du scan : 104 mm par motif, 0,5 = rien, en log2
    print('OK grain', im.shape, 'pente type', e[:2].round(3))
def zones(morpho):
    M = np.load(morpho); V, K = M['V_moyen'], M['kp_moyen']; d = lambda i, r: np.exp(-(np.linalg.norm(V - K[i], axis=1) / r) ** 2); av = np.sign((K[0] - K[[3, 4]].mean(0))[2]) or 1; dv = lambda i: 1 / (1 + np.exp(-av * (V[:, 2] - K[i][2]) / .012))      # devant de l'articulation
    sec = np.zeros(len(V))
    for i in (7, 8): sec = np.maximum(sec, d(i, .055) * (1 - dv(i)))   # coudes : derriere
    for i in (11, 12): sec = np.maximum(sec, d(i, .075) * dv(i))       # genoux : devant
    for i in (13, 14, 17, 20): sec = np.maximum(sec, .9 * d(i, .06))   # chevilles, talons
    for i in (24, 28, 32, 36, 45, 49, 53, 57): sec = np.maximum(sec, .6 * d(i, .02))      # articulations des doigts
    gras = np.maximum(d(5, .13), d(6, .13)); 
    rose = sec.copy()
    for i in (21, 25, 29, 33, 37, 42, 46, 50, 54, 58): rose = np.maximum(rose, .9 * d(i, .018))      # bout des doigts
    for i in (15, 16, 18, 19): rose = np.maximum(rose, .8 * d(i, .035))      # orteils
    # poils : densite, longueur (mm), epaisseur (microns), groupe (1 bras, 2 jambes, 3 cou et epaules) et voisin dans le sens du poil
    seg = lambda a, b: (lambda u: (np.linalg.norm(V - K[a] - u[:, None] * (K[b] - K[a]), axis=1), u))(np.clip(((V - K[a]) @ (K[b] - K[a])) / ((K[b] - K[a]) @ (K[b] - K[a])), 0, 1)); L = [seg(*q) for q in ((5, 7), (6, 8), (7, 62), (8, 41), (9, 11), (10, 12), (11, 13), (12, 14))]; D = np.stack([q[0] for q in L]); q = D.argmin(0); pres = D.min(0) < .11; dens, lon, ep, gr, sens = [np.zeros(len(V)) for _ in range(4)] + [np.zeros_like(V)]
    for i, (a, b) in enumerate(((5, 7), (6, 8), (7, 62), (8, 41), (9, 11), (10, 12), (11, 13), (12, 14))):
        m = (q == i) & pres; dens[m], lon[m], ep[m], gr[m] = ((.45, 3.5, 24, 1), (1., 8., 36, 1), (.4, 5., 30, 2), (1., 9., 48, 2))[i // 2]; axe = unit(K[b] - K[a]); sens[m] = axe + .45 * np.cross(axe, unit(V[m] - K[a] - L[i][1][m][:, None] * (K[b] - K[a]))) * (1 if i % 2 else -1)
    for w, dg, s in ((62, (45, 49, 53, 57, 61), 1), (41, (24, 28, 32, 36, 40), -1)):      # dos de la main ; jamais la paume ni le bout des doigts
        c = K[list(dg)].mean(0); m = np.linalg.norm(V - (K[w] + c) / 2, axis=1) < .075; av = unit(c - K[w]); pl = np.cross(K[dg[1]] - K[w], K[dg[4]] - K[w]) * s; pl = unit(pl); e = (V - (K[w] + c) / 2) @ pl; dos = e * np.sign(np.median((K[[7 if s == 1 else 8]][0] - K[w]) @ pl) or 1); m2 = m & (np.linalg.norm(V - K[w], axis=1) > .025); dens[m2] = np.where(e[m2] > .006, .35, 0); lon[m2], ep[m2], gr[m2], sens[m2] = 4., 26, 1, av
    for i in (13, 14, 17, 20, 15, 16, 18, 19): dens *= 1 - np.clip(1.4 * d(i, .05), 0, 1)
    for i in (21, 25, 29, 33, 37, 42, 46, 50, 54, 58): dens *= 1 - np.clip(1.6 * d(i, .035), 0, 1)      # ni au bout des doigts
    m = (gr == 0) & (V[:, 1] > K[[5, 6], 1].mean() - .08) & (np.abs(V[:, 0]) < .2); dens[m], lon[m], ep[m], gr[m] = .35, 2., 20, 3; sens[m] = [0, -1, 0]; dens[gr == 0] = 0
    F = M['faces'].astype(int); E = np.unique(np.concatenate([F[:, [0, 1]], F[:, [1, 0]], F[:, [1, 2]], F[:, [2, 1]], F[:, [2, 0]], F[:, [0, 2]]]), axis=0); sc = (unit(V[E[:, 1]] - V[E[:, 0]]) * unit(sens[E[:, 0]])).sum(1); o = np.lexsort((sc, E[:, 0])); der = np.r_[E[o][1:, 0] != E[o][:-1, 0], True]; vo = np.arange(len(V)); vo[E[o][der, 0]] = E[o][der, 1]
    np.savez_compressed(T / 'corps_zones.npz', sec=sec.astype(np.float32), gras=gras.astype(np.float32), rose=rose.astype(np.float32), dens=dens.astype(np.float32), lon=lon.astype(np.float32), ep=ep.astype(np.float32), gr=gr.astype(np.uint8), voisin=vo.astype(np.int32)); print('OK zones', sec.max().round(2), gras.max().round(2))
def trois(tex, P, N, mm):                                              # lit une texture repetable sur trois axes ; rend la valeur moyenne et la pente dans le repere du corps
    w = np.abs(N) ** 4; w /= w.sum(1, keepdims=True); h, wd = tex.shape[:2]; val = 0; g = np.zeros_like(P)
    for a, (i, j) in enumerate(((2, 1), (0, 2), (0, 1))):
        u, v = P[:, i] * 1000 / mm * wd, P[:, j] * 1000 / mm * h; t = cv2.remap(tex, np.mod(u, wd - 1).astype(np.float32).reshape(-1, 8192), np.mod(v, h - 1).astype(np.float32).reshape(-1, 8192), cv2.INTER_LINEAR).reshape(-1, tex.shape[2]); val = val + t * w[:, a:a + 1]; g[:, i] += t[:, 0] * w[:, a]; g[:, j] += t[:, 1] * w[:, a]
    return val, g
def corps(O, S=8192):
    z = np.load(O / 'corps.npz'); V, F, uv = z['V'].astype(np.float32), z['f'], z['uv'].astype(np.float32); Z = np.load(T / 'corps_zones.npz'); t = V[F]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]); Nv = np.zeros_like(V); [np.add.at(Nv, F[:, k], fn) for k in range(3)]; Nv = unit(Nv); Nv *= np.sign((Nv * (V - V.mean(0))).sum(1).mean())
    at = np.concatenate([V, Nv, Z['sec'][:, None], Z['gras'][:, None], Z['rose'][:, None]], 1); A = np.zeros((S, S, 9), np.float32); vu = np.zeros((S, S), bool); q = np.stack([uv[..., 0] * S, uv[..., 1] * S], -1); dT = np.zeros((len(F), 2, 3), np.float32)
    cb = O / 'corps_couleur_base.png'; cb.exists() or cb.write_bytes((O / 'corps_couleur.png').read_bytes()); ref = cv2.imread(str(cb))[..., :3]; occ = ref.sum(-1) > 6
    k_ = occ.shape[0] / S; test = lambda q: occ[np.clip(q.mean(1)[:, 1] * k_, 0, occ.shape[0] - 1).astype(int), np.clip(q.mean(1)[:, 0] * k_, 0, occ.shape[0] - 1).astype(int)].mean()
    q2 = q.copy(); q2[..., 1] = S - q[..., 1]; q = q if test(q) >= test(q2) else q2      # sens vertical du depliage
    if S != ref.shape[0]: ref = cv2.resize(ref, (S, S), interpolation=cv2.INTER_LINEAR)
    TA = np.zeros((S, S), np.int32)
    for i in range(len(F)):
        p = q[i]; x0, y0 = np.maximum(np.floor(p.min(0)).astype(int) - 1, 0); x1, y1 = np.minimum(np.ceil(p.max(0)).astype(int) + 2, S)
        if x1 <= x0 or y1 <= y0: continue
        e1, e2 = p[1] - p[0], p[2] - p[0]; d = e1[0] * e2[1] - e1[1] * e2[0]
        if abs(d) < 1e-9: continue
        gx, gy = np.arange(x0, x1) + .5 - p[0, 0], (np.arange(y0, y1) + .5 - p[0, 1])[:, None]; a, b = (gx * e2[1] - gy * e2[0]) / d, (e1[0] * gy - e1[1] * gx) / d; m = (a > -.02) & (b > -.02) & (a + b < 1.02); s = A[y0:y1, x0:x1]; s[m] = (np.stack([1 - a - b, a, b], -1)[m]) @ at[F[i]]; vu[y0:y1, x0:x1][m] = True; TA[y0:y1, x0:x1][m] = i
        E1, E2 = t[i, 1] - t[i, 0], t[i, 2] - t[i, 0]; dT[i] = np.stack([E1 * e2[1] - E2 * e1[1], -E1 * e2[0] + E2 * e1[0]]) / d      # tangentes : +u vers la droite, +v vers le bas de l'image
    ii = np.nonzero(vu.ravel())[0]; n0 = len(ii); ii = np.concatenate([ii, ii[:(-n0) % 8192]]); X = A.reshape(-1, 9)[ii]; P, N, sec, gras, rose = X[:, :3], unit(X[:, 3:6]), X[:, 6], X[:, 7], X[:, 8]; mmpx = 1000 * np.median(np.linalg.norm(dT[TA.ravel()[ii]], axis=-1))
    c = ref.reshape(-1, 3)[ii].astype(np.float32); c = cv2.GaussianBlur(ref, (0, 0), 2).reshape(-1, 3)[ii].astype(np.float32) / 255; lin = c ** 2.2; peau = np.clip((lin[:, 2] / np.maximum(lin[:, 0], 1e-3) - 1.12) / .28, 0, 1)
    G = cv2.imread(str(donnee('grain_peau.png')), -1).astype(np.float32)[..., [2, 1, 0, 3]] / 127.5 - 1; vg, gg = trois(G, P, N, GRAIN_MM); rng = np.random.default_rng(0); B = cv2.resize(np.pad(rng.normal(0, 1, (24, 24)), 4, mode='wrap').astype(np.float32), (32 * 11, 32 * 11), interpolation=cv2.INTER_CUBIC)[44:44 + 265, 44:44 + 265, None];      # bruit qui se repete sans ligne
    B = np.concatenate([B * 0, B * 0, B], -1); vb = trois(B, P, N, 1300.)[0][:, 2]
    sp = .42 + .035 * vb + .14 * gras - .16 * sec + .10 * vg[:, 2]; ro = .50 - .02 * vb - .07 * gras + .17 * sec + .06 * vg[:, 3]; sp = sp * peau + .22 * (1 - peau); ro = ro * peau + .88 * (1 - peau)
    tis = P * 1000 / TISSU_MM * 2 * np.pi; cotes = np.stack([np.cos(tis[:, 0]) * .17, np.cos(tis[:, 1] * 1.3) * .10, np.zeros(len(P))], 1); g3 = gg * (.80 * (1 + .4 * sec))[:, None] * peau[:, None] + cotes * (1 - peau)[:, None]
    dt = dT[TA.ravel()[ii]]; tu, tv = unit(dt[:, 0]), unit(dt[:, 1]); gu, gv = (g3 * tu).sum(1), (g3 * tv).sum(1)
    def carte(v, vide): r = np.full((S * S, *v.shape[1:]), vide, np.float32); r[ii] = v; r = r.reshape(S, S, *v.shape[1:]); mk = cv2.dilate(vu.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0; b = cv2.blur(np.where(vu[..., None] if r.ndim == 3 else vu, r, 0), (9, 9)) / np.maximum(cv2.blur(vu.astype(np.float32), (9, 9)), 1e-4)[..., None][(...,) if r.ndim == 3 else (..., 0)]; return np.where((mk & ~vu)[..., None] if r.ndim == 3 else mk & ~vu, b, r)
    n0_ = cv2.resize(cv2.imread(str(O / 'corps_normal.png'))[..., ::-1], (S, S), interpolation=cv2.INTER_CUBIC).astype(np.float32) / 127.5 - 1; dn = carte(np.stack([gu, -gv], 1), 0); nn = unit(np.dstack([n0_[..., :2] + dn, np.maximum(n0_[..., 2:], .3)])); cv2.imwrite(str(O / 'corps_normal_detail.png'), u8(nn * .5 + .5)[..., ::-1])
    # couleur : rougeurs aux articulations, marbrures lentes (sang et melanine), puis variations du scan a leur vraie taille, deux echelles pour ne pas voir le motif
    sys.path.insert(0, str(T)); import teint; b1, b2, b3 = trois(B, P + .31, N, 420.)[0][:, 2], trois(B, P[:, [1, 2, 0]] + .7, N, 700.)[0][:, 2], trois(B, P + 1.3, N, 160.)[0][:, 2]; rg = carte((.55 * rose + .10 * b1 + .07 * b3) * peau, 0); bz = carte((.10 * b2 + .07 * b1 - .10 * rose + .10 * sec) * peau, 0); bz = bz[..., 0] if bz.ndim == 3 else bz; cc = teint.applique_carte(ref[..., ::-1].copy(), rg, bz)
    C = cv2.imread(str(donnee('grain_couleur.png')))[..., ::-1].astype(np.float32) / 255 - .5; vc = trois(C, P, N, 104.)[0] + .6 * trois(np.ascontiguousarray(C[:, ::-1]), P[:, [0, 2, 1]] * 1. + .05, N[:, [0, 2, 1]], 233.)[0]; k = carte(vc * peau[:, None], 0); cc = (np.clip(teint.srgb(teint.lin(cc / 255.) * 2. ** (1.1 * k)), 0, 1) * 255 + .5).astype(np.uint8)[..., ::-1]; cv2.imwrite(str(O / 'corps_couleur_8k.png'), cc); c4 = cv2.resize(cc, (4096, 4096), interpolation=cv2.INTER_AREA); cv2.imwrite(str(O / 'corps_couleur.png'), c4); images(O / 'corps.glb', {'couleur': (O / 'corps_couleur.png').read_bytes()})
    r_, s_ = u8(carte(ro, .6)), u8(carte(sp, .4)); m2 = lambda i: cv2.resize(i, (2048, 2048), interpolation=cv2.INTER_AREA); cv2.imwrite(str(O / 'corps_roughness.png'), r_); cv2.imwrite(str(O / 'corps_specular.png'), s_); cv2.imwrite(str(O / 'corps_specular_2k.png'), m2(s_)); mr = np.zeros((2048, 2048, 3), np.uint8); mr[..., 1] = m2(r_); images(O / 'corps.glb', {'rugosite': cv2.imencode('.png', mr)[1].tobytes()})
    print(f'OK matiere du corps : {mmpx:.2f} mm par pixel a {S}, peau visible {100 * peau.mean():.0f} %')
def images(p, neuf):                                                   # remplace la rugosite (ou la normale) dans un glb
    b = Path(p).read_bytes(); l = struct.unpack('<I', b[12:16])[0]; g = json.loads(b[20:20 + l]); d = b[28 + l:]; v = [d[x['byteOffset']:x['byteOffset'] + x['byteLength']] for x in g['bufferViews']]; m = g['materials'][0]; s = lambda i: g['images'][g['textures'][i]['source']]['bufferView']
    for k, i in (('couleur', m['pbrMetallicRoughness']['baseColorTexture']['index']), ('rugosite', m['pbrMetallicRoughness']['metallicRoughnessTexture']['index']), ('normale', m['normalTexture']['index'])):
        if k in neuf: v[s(i)] = neuf[k]
    o = 0; B = b''
    for x, y in zip(g['bufferViews'], v): x['byteOffset'], x['byteLength'] = len(B), len(y); B += y + b'\0' * (-len(y) % 4)
    g['buffers'][0]['byteLength'] = len(B); j = json.dumps(g).encode(); j += b' ' * (-len(j) % 4); Path(p).write_bytes(struct.pack('<III', 0x46546C67, 2, 28 + len(j) + len(B)) + struct.pack('<II', len(j), 0x4E4F534A) + j + struct.pack('<II', len(B), 0x004E4942) + B)
if __name__ == '__main__':
    if sys.argv[1] == 'grain': grain(sys.argv[2])
    elif sys.argv[1] == 'zones': zones(sys.argv[2])
    else: corps(Path(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 8192)
