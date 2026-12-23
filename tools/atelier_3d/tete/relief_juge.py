"""relief_juge.py <dossier tete> <vue> <sortie.jpg> : la 3D sort (rouge) ou rentre (bleu) par rapport au relief Sapiens2 de la photo.
Sapiens est aligne sur la 3D par une echelle et un decalage (peau seulement) ; on montre ce qui reste, en mm, echelle +-4 mm."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, numpy as np, cv2
sys.path.insert(0, (_ch.SHARP2 + "")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mhr_evidence import raster_envelope
from studio_serveur import dossiers, chemin_photo
from PIL import Image, ImageOps
A = np.load((RAC + r"\Face3D\RealDenseFace\weights\flame\flame_assets.npz")); F = A["faces"].astype(np.int64)
R_, v, out = sys.argv[1:4]; import zones; R, raw, fo, rg = dossiers(os.path.basename(R_.rstrip('/\\')))
C = np.load(raw / v / 'cam_tete.npz'); X = zones.applique(C['Xc'].astype(float), zones.decalage(R, json.loads(sys.argv[4])) if len(sys.argv) > 4 else None); K = C['K'].astype(float)
S = np.load(raw / v / 'sapiens_raw_0.npz'); cx, cy = S['crop_xy']; Z = S['points'][..., 2]; ok = (S['alpha'] > .5) & np.isfinite(Z) & (Z > 0); skin = S['seg'] == 3
k = 2; Z, ok, skin = Z[::k, ::k], ok[::k, ::k], skin[::k, ::k]; h, w = Z.shape
while h * w > 1_000_000: k *= 2; Z, ok, skin = Z[::2, ::2], ok[::2, ::2], skin[::2, ::2]; h, w = Z.shape
Kc = K.copy(); Kc[0, 2] -= cx; Kc[1, 2] -= cy; Kc[:2] /= k; Kc[0, 2] -= .5 - .5 / k; Kc[1, 2] -= .5 - .5 / k
near, _ = raster_envelope(X, F, Kc, (h, w), max_work=400_000_000); m = np.isfinite(near) & (near > 0) & ok & skin
zs, zm = Z[m], near[m]; keep = np.ones(len(zs), bool)
for _ in range(6):
    a, b = np.linalg.lstsq(np.stack([zs[keep], np.ones(keep.sum())], 1), zm[keep], rcond=None)[0]; r = zm - (a * zs + b); keep = np.abs(r) < 3 * (1.4826 * np.median(np.abs(r[keep] - np.median(r[keep]))) + 1e-9)
D = np.where(m, (a * Z + b - near) * 1000, np.nan)          # + : Sapiens plus loin que la 3D => la 3D sort
im = np.array(ImageOps.exif_transpose(Image.open(chemin_photo(rg, v, R.name))).convert('RGB'))[:, :, ::-1]
crop = cv2.resize(im[cy:cy + S['points'].shape[0], cx:cx + S['points'].shape[1]], (w, h), interpolation=cv2.INTER_AREA).astype(float)
t = np.clip(np.nan_to_num(D) / 4, -1, 1); col = np.zeros_like(crop); col[..., 2] = 255 * (t > 0); col[..., 0] = 255 * (t < 0)
al = (np.abs(t) * .75 * m)[..., None]; res = (crop * (1 - al) + col * al).astype(np.uint8)
ys, xs = np.where(m); res = res[max(ys.min() - 20, 0):ys.max() + 20, max(xs.min() - 20, 0):xs.max() + 20]
res = cv2.resize(res, (int(res.shape[1] * 900 / res.shape[0]), 900)); cv2.imwrite(out, res, [cv2.IMWRITE_JPEG_QUALITY, 90])
print(json.dumps({'vue': v, 'ecart_median_mm': round(float(np.nanmedian(np.abs(D))), 2), 'residu_alignement_mm': round(float(np.median(np.abs(r[keep]))) * 1000, 2)}))
