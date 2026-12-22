"""Levres : roughness et speculaire realistes dans les maps (muqueuse seche au dehors, humide vers la ligne de contact). worker.
usage : levres.py <cam.npz> <dossier maps> <specular.png> [humidite 0-1]
Reperes : F0 0,028 (peau et levres), salive proche de l'eau ; roughness choisies a l'oeil, PAS mesurees. Relancable : les valeurs visees sont absolues."""
import sys, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx
from studio_serveur import repere
import chemins
X = np.load(sys.argv[1])['Xc'].astype(np.float64); M = Path(sys.argv[2]); hum = float(sys.argv[4]) if len(sys.argv) > 4 else 1.; o0, R0 = repere(X); V = (X - o0) @ R0
D = np.load(chemins.CH['FLAME_ASSETS']); F = D['faces'].astype(int); uv = D['uvs'][D['uv_faces']].astype(np.float64); lv = np.zeros(5023, bool); lv[idx('lips')] = True
P = V[lv]; x0, x1 = P[:, 0].min(), P[:, 0].max(); cadre = (x0, x1, P[:, 1].min(), P[:, 1].max()); from sourcils import front, PX
z, _ = front(V, F, uv, np.zeros((4, 4, 3)), cadre); z = np.where(z > -8, z, np.nan); z = ndi.gaussian_filter(np.where(np.isnan(z), np.nanmedian(z), z), (3, 4)); d2 = np.gradient(np.gradient(z, axis=0), axis=0); n_ = z.shape[0]; a_, b_ = int(.25 * n_), int(.75 * n_)     # creux entre les levres = ligne de contact
co = np.arange(int(.12 * z.shape[1]), int(.88 * z.shape[1])); k = a_ + d2[a_:b_, co].argmax(0); xs = x0 + (co + .5) * PX; ys = P[:, 1].min() + (k + .5) * PX; p = np.polyfit((xs - xs.mean()) * 100, ys, 4)
for _ in range(4): e = np.abs(np.polyval(p, (xs - xs.mean()) * 100) - ys); m = e < max(2.5 * np.median(e), 4e-4); p = np.polyfit((xs[m] - xs.mean()) * 100, ys[m], 4)
g = np.linspace(xs[0], xs[-1], 40); yc = np.polyval(p, (g - xs.mean()) * 100); x = np.array([x0, x1])
if len(sys.argv) > 5: im = np.repeat(((z - z.min()) / np.ptp(z) * 255).astype(np.uint8)[..., None], 3, 2).copy(); cv2.polylines(im, [np.stack([(g - x0) / PX, (yc - cadre[2]) / PX], 1).round().astype(np.int32)], False, (0, 0, 255), 1); cv2.imwrite(sys.argv[5], cv2.resize(im[::-1], None, fx=3, fy=3))
d = np.abs(V[:, 1] - np.interp(V[:, 0], g, yc)) * 1000
fr = V[idx('lips'), 2].max(); w = np.exp(-(d / 2.6) ** 2); w = np.where((V[:, 0] > x.min() - .001) & (V[:, 0] < x.max() + .001), w, 0)
S = 1024; K = 4; zo = np.zeros((S * K, S * K), np.float32); we = np.zeros_like(zo)
for k in np.where(lv[F].any(1))[0]:
    q = uv[k] * [S * K, -S * K] + [0, S * K]; a0, b0 = np.maximum(np.floor(q.min(0)).astype(int), 0); a1, b1 = np.ceil(q.max(0)).astype(int) + 1; gx, gy = np.meshgrid(np.arange(a0, a1) + .5 - q[0, 0], np.arange(b0, b1) + .5 - q[0, 1]); e1, e2 = q[1] - q[0], q[2] - q[0]; dt = e1[0] * e2[1] - e1[1] * e2[0]
    if abs(dt) < 1e-9: continue
    s, t = (gx * e2[1] - gy * e2[0]) / dt, (e1[0] * gy - e1[1] * gx) / dt; b = np.stack([1 - s - t, s, t], -1); m = (b >= -.02).all(-1); zo[b0:b1, a0:a1][m] = (b @ lv[F[k]].astype(float))[m]; we[b0:b1, a0:a1][m] = (b @ (w * lv)[F[k]])[m]
r_ = lambda a: ndi.gaussian_filter(cv2.resize(a, (S, S), interpolation=cv2.INTER_AREA), 1.6); zo, we = r_(zo), r_(we) * hum
L = lambda p: np.asarray(Image.open(p).convert('L'), np.float32) / 255; ro, sp = L(M / 'roughness.png'), L(M / sys.argv[3]); h = ro.shape[0]; zo, we = (cv2.resize(a, (h, h)) for a in (zo, we)); gr = ro - ndi.gaussian_filter(ro, 6)
ro2 = (.38 - .20 * we) + gr.clip(-.05, .05); ro = ro * (1 - zo) + ro2 * zo; z2 = cv2.resize(zo, sp.shape[::-1]); sp = sp * (1 - z2) + 1.0 * z2
for a, p in ((ro, M / 'roughness.png'), (sp, M / sys.argv[3])): Image.fromarray((a.clip(0, 1) * 255 + .5).astype(np.uint8)).save(p)
print(f'OK levres : roughness {.38:.2f} au dehors, {ro[(we > .8 * hum) & (zo > .8)].mean():.2f} sur la ligne humide')
