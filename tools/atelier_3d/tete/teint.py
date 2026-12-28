"""Rougeur (sang) et bronzage (melanine) sur une couleur de peau, par une table de couleurs commune a tout le monde. worker.
La table vient de BioSkin (sang_melanine.py) : pour chaque couleur, de combien elle change si le sang ou la melanine est multiplie ou divise par 3. L'atelier (teint.js) lit la meme table.
usage : teint.py fabrique  -> teint_lut.bin (float16, 4 volumes 33^3 RGBA) et teint_yeux.png ; teint.py verifie <albedo.png>  -> ecart entre la table et le calcul exact
Reglages de -1 a 1 : multiplicateur = 3 ** reglage. Poils, yeux, sous-couche grise : pas touches."""
import sys, numpy as np, cv2
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from chemins import donnee
T = Path(__file__).parent; N = 33
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.clip(x, 1e-9, None) ** (1 / 2.4) - .055)
def est_peau(x): g = lambda v, a, b: np.clip((v - a) / (b - a), 0, 1); return g(x[..., 0] / np.maximum(x[..., 2], 1e-4), 1.12, 1.4) * g(x.max(-1), .05, .12)      # x : RVB lineaire
def fabrique():
    sys.path.insert(0, str(T)); import sang_melanine as S, flame_outils as fo, chemins; P = S.Peau(); a = np.linspace(0, 1, N); b, v, r = np.meshgrid(a, a, a, indexing='ij'); x = lin(np.stack([r, v, b], -1)); p = P.analyse(np.ascontiguousarray(x[..., ::-1])); k0 = np.maximum(P.rend(p), 1e-4); m = est_peau(x)[..., None]; L = []
    for q in (dict(sang=3.), dict(sang=1 / 3), dict(melanine=3.), dict(melanine=1 / 3)):
        d = np.log2(np.clip(np.maximum(P.rend(S.modifie(p, **q)), 1e-4) / k0, .1, 4)).reshape(N, N, N, 3)[..., ::-1] * m; L.append(np.concatenate([d, m], -1))
    (T / 'teint_lut.bin').write_bytes(np.stack(L).astype(np.float16).tobytes()); c = np.zeros((512, 512), np.uint8); D = np.load(chemins.CH['FLAME_ASSETS']); o = np.isin(fo.F, np.concatenate([fo.idx('left_eyeball'), fo.idx('right_eyeball')])).all(1)
    for t in D['uvs'][D['uv_faces'][o]]: cv2.fillConvexPoly(c, np.int32(np.round(np.stack([t[:, 0] * 512, (1 - t[:, 1]) * 512], 1))), 255)
    e = np.zeros((512, 512), np.uint8); q = np.isin(fo.F, np.concatenate([fo.idx('left_ear'), fo.idx('right_ear')])).all(1)
    for t in D['uvs'][D['uv_faces'][q]]: cv2.fillConvexPoly(e, np.int32(np.round(np.stack([t[:, 0] * 512, (1 - t[:, 1]) * 512], 1))), 255)
    c = cv2.dilate(c, np.ones((3, 3), np.uint8)); cv2.imwrite(str(donnee('teint_yeux.png')), np.dstack([c * 0, cv2.GaussianBlur(e, (0, 0), 3), c]))      # rouge : yeux, vert : oreilles (fines, la lumiere les traverse)
    print('OK table de teint')
def poids(t): return (0, (3. ** (t / 2) - 1) / (3 ** .5 - 1)) if t >= 0 else (1, (1 - 3. ** (t / 2)) / (1 - 3 ** -.5))      # l'assombrissement suit a peu pres la racine de la concentration
def applique(rgb, rougeur=0., bronzage=0., tete=False):                # rgb : uint8 (h, w, 3 ou 4)
    if not rougeur and not bronzage: return rgb
    from scipy.ndimage import map_coordinates
    L = np.frombuffer((T / 'teint_lut.bin').read_bytes(), np.float16).reshape(4, N, N, N, 4).astype(np.float32); s = rgb[..., :3].reshape(-1, 3).astype(np.float32) / 255; u, inv = np.unique(rgb[..., :3].reshape(-1, 3), axis=0, return_inverse=True); c = (u[:, ::-1] / 255. * (N - 1)).T; d = 0
    for t, dec in ((rougeur, 0), (bronzage, 2)):
        if t: i, w = poids(float(np.clip(t, -1, 1))); d = d + w * np.stack([map_coordinates(L[dec + i, ..., k], c, order=1) for k in range(3)], 1)
    d = d[inv.ravel()]
    if tete: y = cv2.resize(cv2.imread(str(donnee('teint_yeux.png')))[..., 2], (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_LINEAR); d = d * (1 - y.reshape(-1, 1) / 255.)
    r = rgb.copy(); r[..., :3] = (np.clip(srgb(lin(s) * 2. ** d), 0, 1) * 255 + .5).astype(np.uint8).reshape(*rgb.shape[:2], 3); return r
def applique_carte(rgb, rougeur, bronzage):                            # memes tables, mais un reglage par pixel (cartes h x w)
    from scipy.ndimage import map_coordinates
    L = np.frombuffer((T / 'teint_lut.bin').read_bytes(), np.float16).reshape(4, N, N, N, 4).astype(np.float32); r = rgb.copy()
    for y in range(0, len(rgb), 256):
        s = rgb[y:y + 256, :, :3].reshape(-1, 3); c = (s[:, ::-1] / 255. * (N - 1)).T.astype(np.float32); d = 0
        for t, dec in ((rougeur, 0), (bronzage, 2)):
            t = np.clip(t[y:y + 256].ravel(), -1, 1); a, b = [np.stack([map_coordinates(L[dec + i, ..., k], c, order=1) for k in range(3)], 1) for i in (0, 1)]; w = np.where(t >= 0, (3. ** (t / 2) - 1) / (3 ** .5 - 1), (1 - 3. ** (t / 2)) / (1 - 3 ** -.5))[:, None]; d = d + w * np.where(t[:, None] >= 0, a, b)
        r[y:y + 256, :, :3] = (np.clip(srgb(lin(s / 255.) * 2. ** d), 0, 1) * 255 + .5).astype(np.uint8).reshape(-1, rgb.shape[1], 3)
    return r
if __name__ == '__main__':
    if sys.argv[1] == 'fabrique': fabrique()
    else:
        sys.path.insert(0, str(T)); import sang_melanine as S; P = S.Peau(); im = cv2.imread(sys.argv[2]); im = im[::max(1, im.shape[0] // 1024), ::max(1, im.shape[1] // 1024)][..., :3][..., ::-1].copy(); x = lin(im / 255.); p = P.analyse(np.ascontiguousarray(x[..., ::-1])); r0 = np.maximum(P.rend(p), 1e-4); m = est_peau(x); v = (m > .9)
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (.5, .5), (-.4, .6), (1, 1)):
            e = np.clip(srgb(x * (np.maximum(P.rend(S.modifie(p, 3. ** a, 3. ** b)), 1e-4) / r0).reshape(x.shape)[..., ::-1]), 0, 1); d = 255 * np.abs(e - applique(im, a, b) / 255.).mean(-1)[v]; print('rougeur %+.1f bronzage %+.1f : ecart median %.2f, p95 %.2f sur 255 ; changement median %.1f' % (a, b, np.median(d), np.quantile(d, .95), np.median(255 * np.abs(e - im / 255.).mean(-1)[v])))
