"""Peau autour des yeux : retire de la texture ce qui n'est pas de la peau (cils peints, sourcil peint qui depasse des poils, meches de cheveux), et comble avec la peau voisine. worker.
usage : peau_yeux.py <RAW> <texture.png> <sortie.png> [<dossier cils>] [reglages json]
Sert aussi a texture_photo.py, sur la photo projetee, avant tout melange : un cil noir ne doit pas passer pour de l'ombre."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T))
REG = dict(pli=True, cils=True, sourcils=True, meches=True, sous_poils=.7)


class Zone:
    """position de chaque texel dans le repere de la tete (mm), oeil le plus proche, empreinte des bandes de sourcils"""
    def __init__(self, raw, S, dos_cils=None):
        from pli_paupiere import rasterise
        from gnm_yeux import masque_uv
        from studio_serveur import repere
        from flame_outils import idx
        raw = Path(raw); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; X = np.load(raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0 * 1000
        f, _, fid, bar = rasterise(1024); self.S = S; ok = fid >= 0; P = np.zeros((1024, 1024, 3), np.float32); P[ok] = (bar[ok][..., None] * V[f[fid[ok]]]).sum(1); r = lambda a, i=cv2.INTER_LINEAR: cv2.resize(a, (S, S), interpolation=i) if S != 1024 else a
        self.ok = r(ok.astype(np.uint8), cv2.INTER_NEAREST) > 0; self.P = r(P); self.oeil = masque_uv(S); g = self.P[..., 0] > 0; oe = {s: V[idx(f'{s}_eyeball')].mean(0) for s in ('left', 'right')}
        self.a = np.where(g, self.P[..., 0] - oe['left'][0], oe['right'][0] - self.P[..., 0]); self.b = np.where(g, self.P[..., 1] - oe['left'][1], self.P[..., 1] - oe['right'][1])      # a : vers l'exterieur, b : vers le haut
        e = np.linalg.norm(V[f[:, 1]] - V[f[:, 0]], axis=1); self.k = S / 1024; self.mm = max(1.5, 1.6 * self.k)      # texels par mm, ordre de grandeur sur la peau du visage
        from flame_outils import reperes; from pli_paupiere import HAUT
        bas = {'right': [33, 7, 163, 144, 145, 153, 154, 155, 133], 'left': [263, 249, 390, 373, 374, 380, 381, 382, 362]}; pol = np.zeros((900, 1800), np.uint8)      # ouverture de l'oeil, vue de face, 0,1 mm
        for s in ('left', 'right'): cv2.fillPoly(pol, [np.round((np.concatenate([reperes(V, HAUT[s]), reperes(V, bas[s])])[:, :2] - [0, oe[s][1]] + [90, 45]) * 10).astype(np.int32)], 1)
        yo = np.where(g, oe['left'][1], oe['right'][1]); dd = ndi.distance_transform_edt(pol == 0) / 10; self.d = ndi.map_coordinates(dd, [(self.P[..., 1] - yo + 45) * 10, (self.P[..., 0] + 90) * 10], order=1, mode='nearest'); h = ndi.gaussian_filter(self.d, 2 * self.k); gy, gx = np.gradient(h); n = np.hypot(gx, gy) + 1e-6; self.ray = np.stack([gx / n, gy / n], -1); self.poils = np.zeros((S, S), np.float32)
        q = Path(dos_cils) / 'sourcils.npz' if dos_cils else None
        if q and q.exists():
            z = np.load(q); nu, nv = 44, 9; Q, A = z['P'].reshape(-1, nu, nv, 3) * 1000, z['alpha']; UV = z['UV'].reshape(-1, nu, nv, 2); c = np.zeros((400, 900), np.float32)
            for q_, u_ in zip(Q, UV):
                g3 = cv2.resize(q_.astype(np.float32), (90, 700), interpolation=cv2.INTER_LINEAR); gu = cv2.resize(u_.astype(np.float32), (90, 700), interpolation=cv2.INTER_LINEAR); al = np.maximum(*(ndi.map_coordinates(ndi.uniform_filter(A, 5), [((1 - gu[..., 1]) if inv else gu[..., 1]) * A.shape[0], gu[..., 0] * A.shape[1]], order=1, mode='nearest') for inv in (True, True)))
                x, y = ((g3[..., 0] + 90) * 5).astype(int).clip(0, 899), ((g3[..., 1] - V[idx('left_eyeball')][:, 1].mean() + 20) * 5).astype(int).clip(0, 399); np.maximum.at(c, (y, x), al)
            c = ndi.gaussian_filter(ndi.grey_closing(c, 5), 2); y0 = V[idx('left_eyeball')][:, 1].mean() - 20; self.poils = ndi.map_coordinates(c, [(self.P[..., 1] - y0) * 5, (self.P[..., 0] + 90) * 5], order=1, mode='constant').astype(np.float32) * self.ok


def combler(im, m, bon, k):
    """remplace im sous m par la peau voisine : couleur lisse du plus fin au plus large, puis grain de la peau"""
    q = 2 if k <= 1.2 else 4; S = im.shape[0]; t = (S // q, S // q); f = lambda a: cv2.resize(a.astype(np.float32), t, interpolation=cv2.INTER_AREA); pb = f(bon); num = np.dstack([f(im[..., c] * bon) for c in range(3)]); g = np.zeros_like(num); reste = np.ones(pb.shape + (1,), np.float32)
    for sg in (3, 7, 16, 36, 80):
        w = ndi.gaussian_filter(pb, sg * k / q); v = np.dstack([ndi.gaussian_filter(num[..., c], sg * k / q) for c in range(3)]) / np.maximum(w, 1e-4)[..., None]; a = np.clip(w / .3, 0, 1)[..., None] ** 2 * reste; g += v * a; reste = reste - a
    g = g / np.maximum(1 - reste, 1e-3); g = np.dstack([ndi.gaussian_filter(g[..., c], 2 * k / q) for c in range(3)]); g = cv2.resize(g, (S, S), interpolation=cv2.INTER_CUBIC); hf = im.mean(-1) - ndi.gaussian_filter(im.mean(-1), 2 * k); e = float(np.median(np.abs(hf[bon]))) * 1.48 if bon.any() else 0
    br = ndi.gaussian_filter(np.random.default_rng(3).normal(size=(S, S)), .7 * k); br = br / br.std() * min(e, 5); w = ndi.gaussian_filter(ndi.binary_dilation(m, iterations=max(1, int(round(k)))).astype(np.float32), 1.2 * k)[..., None]; w = np.clip(w * 1.6, 0, 1); return im * (1 - w) + (g + br[..., None]) * w


def nettoyer(im, ok, Z, R=REG):
    """im : (S,S,3) 0-255 ; ok : texels valables. Retour : image, masques"""
    k, mm, vu = Z.k, Z.mm, ok; L = np.log(im + 8.); Y = L.mean(-1); ok = ok & Z.ok & ~ndi.binary_dilation(Z.oeil, iterations=int(2 * k)); zone = ok & (Z.a > -26) & (Z.a < 48) & (Z.b > -24) & (Z.b < 42); M = {}
    if zone.sum() < 500: return im, M
    q = 4 if k <= 1.2 else int(4 * k); sm = lambda a, i=cv2.INTER_AREA: cv2.resize(a.astype(np.float32), (Z.S // q, Z.S // q), interpolation=i); gr = lambda a: cv2.resize(a.astype(np.float32), (Z.S, Z.S), interpolation=cv2.INTER_LINEAR); okp = sm(ok) > .6
    def quant(a, p, t):
        """quantile local, sans les texels absents"""
        n = max(3, int(t * mm / q)) | 1; b = np.where(okp, sm(np.where(ok, a, 0)) / np.maximum(sm(ok), .05), np.nan); ix = ndi.distance_transform_edt(~okp, return_distances=False, return_indices=True); return gr(ndi.gaussian_filter(ndi.percentile_filter(b[tuple(ix)], p, size=n), n / 5))
    haut = quant(Y, 70, 22); sombre = haut - Y; Yp = np.where(ok, Y, haut)
    fin = ndi.grey_closing(Yp, size=max(3, int(3.2 * mm) | 1)) - Yp; gx, gy = ndi.gaussian_filter(Yp, 1.0 * k, order=(0, 1)), ndi.gaussian_filter(Yp, 1.0 * k, order=(1, 0)); s = 1.8 * k; Jx, Jy, Jm = ndi.gaussian_filter(gx * gx, s), ndi.gaussian_filter(gy * gy, s), ndi.gaussian_filter(gx * gy, s); rx, ry = Z.ray[..., 0], Z.ray[..., 1]
    le_long = (Jx * rx * rx + 2 * Jm * rx * ry + Jy * ry * ry) / (Jx + Jy + 1e-9)                     # 0 : trait qui part de l'oeil (cil), 1 : trait qui en fait le tour (pli)
    if R['cils']:
        pres = zone & (Z.d < 16) & (Z.d > .3) & (Z.b < 11); c = pres & (fin > .10) & (le_long < .5); coin = pres & (Z.a > 9) & (Z.d > 1.5) & (sombre > .2); M['cils'] = ndi.binary_dilation(ndi.binary_opening(c, iterations=1) | c & (fin > .16), iterations=max(1, int(1.5 * k))) | ndi.binary_dilation(coin, iterations=int(2 * k)); M['cils'] &= zone
    if R['sourcils'] and Z.poils.max() > .1:
        dp = ndi.distance_transform_edt(~(Z.poils > .12)) / mm; pres = zone & (dp < 14) & ((Z.b > 8) | (dp < 7) & (Z.b > 3) & (Z.d > 5.5)); M['sourcils'] = pres & ndi.binary_dilation(sombre > .08, iterations=int(4 * k))
    if R['meches']:
        C = np.stack([L[..., 0] - L[..., 1], L[..., 2] - L[..., 1]], -1); aut = zone.copy()
        for v in M.values(): aut &= ~v
        dc = np.hypot(*(C[..., i] - quant(C[..., i], 50, 34) for i in (0, 1))); dy = Y - quant(Y, 50, 34); m = aut & ((dc > .12) | (dy > .15)) & (Z.a > 2) & (Z.d > 2); m = ndi.binary_opening(m, iterations=int(2 * k)); M['meches'] = ndi.binary_dilation(m, iterations=int(5 * k)) & zone
    tout = np.zeros_like(ok)
    for v in M.values(): tout |= v
    if R['pli']:                                                          # le pli de la paupiere fait le tour de l'oeil, un cil en part : le premier reste
        s = 4 * k; g1, g2 = ndi.gaussian_filter(Yp, 1.8 * k, order=(0, 1)), ndi.gaussian_filter(Yp, 1.8 * k, order=(1, 0)); Jx, Jy, Jm = ndi.gaussian_filter(g1 * g1, s), ndi.gaussian_filter(g2 * g2, s), ndi.gaussian_filter(g1 * g2, s); tour = (Jx * rx * rx + 2 * Jm * rx * ry + Jy * ry * ry) / (Jx + Jy + 1e-9); lisse = ndi.gaussian_filter(Yp, 1.2 * k); creux = ndi.grey_closing(lisse, size=max(3, int(4.5 * mm) | 1)) - lisse
        aire = zone & (Z.d > np.where(Z.b > .5, 2, 3.2)) & (Z.d < 12) & (Z.b > -4); p = ndi.binary_propagation(aire & (creux > .10) & (tour > .7), mask=aire & (creux > .04) & (tour > .45)); lb, n = ndi.label(p, np.ones((3, 3)))
        if n:
            large = ndi.maximum(Z.a, lb, range(1, n + 1)) - ndi.minimum(Z.a, lb, range(1, n + 1)); p = np.isin(lb, 1 + np.where(large > 7)[0]); p = ndi.binary_dilation(p, iterations=max(1, int(3 * k))) & ~M.get('sourcils', np.zeros_like(p)); tout &= ~p; M['pli garde'] = p
    if R.get('diag'): Image.fromarray(np.clip(im * .6 + 100 * np.dstack([M.get('cils', tout), M.get('sourcils', tout), M.get('pli garde', M.get('meches', tout))]), 0, 255).astype(np.uint8)).save(R['diag'])
    out = combler(im, tout, ok & ~ndi.binary_dilation(tout, iterations=int(2 * k)), k)
    if 'sourcils' in M and M['sourcils'].sum() > 50:                      # voile regulier de la couleur du sourcil, a la forme exacte des poils : la peau n'y est jamais nue
        t = np.median(im[M['sourcils'] & (sombre > np.quantile(sombre[M['sourcils']], .75))], 0); w = (np.clip(ndi.gaussian_filter(Z.poils, 5 * k) / .62, 0, 1) * R['sous_poils'])[..., None]; out = out * (1 - w) + np.minimum(t * (.6 + .4 * out / np.maximum(ndi.gaussian_filter(out, (4 * k, 4 * k, 0)), 1)), out) * w
    h = ~Z.ok | Z.oeil | ~vu; out[h] = im[h]; return np.clip(out, 0, 255), M



def fondre_relief(n, large):
    """normal map (0-255) : le relief lu sur la photo s'arrete net la ou elle ne voit plus. Fondu progressif vers la peau simple (pores seuls)"""
    plat = np.array([128., 128., 255.]); k = n.shape[0] / 1024; D = n - plat; g = np.stack([ndi.gaussian_filter(D[..., c], 2 * k) for c in (0, 1)], -1); vu = ndi.binary_opening(ndi.binary_closing(np.abs(g).max(-1) > 4, iterations=int(4 * k)), iterations=int(2 * k))
    lb, m = ndi.label(~vu); vu |= np.isin(lb, 1 + np.where(ndi.sum(~vu, lb, range(1, m + 1)) < .004 * vu.size)[0]); d = ndi.gaussian_filter(ndi.distance_transform_edt(vu), 3 * k); w = np.clip((d - 5 * k) / large, 0, 1); w = w * w * (3 - 2 * w)
    dehors = np.exp(-(np.abs(g).max(-1) / 6) ** 2) * ~vu; r = plat + D * np.maximum(w, dehors)[..., None]; r = r / 127.5 - 1; r /= np.maximum(np.linalg.norm(r, axis=-1, keepdims=True), 1e-6); return (r + 1) * 127.5


if __name__ == '__main__':
    Image.MAX_IMAGE_PIXELS = None; im = np.asarray(Image.open(sys.argv[2]).convert('RGB'), np.float32); R = {**REG, **(json.loads(sys.argv[5]) if len(sys.argv) > 5 else {})}; Z = Zone(sys.argv[1], im.shape[0], sys.argv[4] if len(sys.argv) > 4 else None)
    o, M = nettoyer(im, im.sum(2) > 6, Z, R); Image.fromarray(o.round().astype(np.uint8)).save(sys.argv[3]); fait = []; tx = Path(sys.argv[3]).parent
    if tx.name == 'textures':                                             # les autres cartes de la tete, posees par tete.py juste avant
        lire = lambda f: np.asarray(Image.open(f).convert('RGB'), np.float32)
        if 'cils' in M:
            for f in ('specular.png', 'roughness.png'):
                if not (tx / f).exists(): continue
                a = lire(tx / f); m = (M['cils'] & ~M.get('pli garde', np.zeros_like(M['cils']))) | M.get('sourcils', False)
                if a.shape[0] != Z.S: m = cv2.resize(m.astype(np.uint8), (a.shape[0],) * 2, interpolation=cv2.INTER_NEAREST) > 0
                k = a.shape[0] / 1024; m = ndi.binary_dilation(m, iterations=int(2 * k)); Image.fromarray(np.clip(combler(a, m, ~ndi.binary_dilation(m, iterations=int(2 * k)), k), 0, 255).round().astype(np.uint8)).save(tx / f); fait.append(f[:-4])
        if (tx / 'normal.png').exists():
            b = lire(tx / 'normal.png'); Image.fromarray(fondre_relief(b, 34 * b.shape[0] / 1024).round().clip(0, 255).astype(np.uint8)).save(tx / 'normal.png'); fait.append('relief')
    print('OK peau des yeux :', ', '.join(f'{n} {100 * m.sum() / max(Z.ok.sum(), 1):.1f} %' for n, m in M.items()), '; ' + ', '.join(fait) if fait else '')
