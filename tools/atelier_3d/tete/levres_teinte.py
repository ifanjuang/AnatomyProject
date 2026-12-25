"""Couleur des levres : le rapport levres / peau de la texture est ramene a celui des photos. worker.
usage : levres_teinte.py <dossier vues> <albedo entree> <albedo sortie>
Le rapport est lu sur chaque photo ou la bouche se voit de face ou de trois quarts (la lumiere de la photo s'annule dans le rapport), puis median. Rien n'est change si les photos ne sont pas d'accord entre elles."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
T = Path(__file__).parent; sys.path.insert(0, str(T)); import flame_outils as fo, chemins
from ressemblance import poly, LEV, DED
raw = Path(sys.argv[1]); lin = lambda a: (np.asarray(a, np.float64) / 255) ** 2.2; Q = []
for v in json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['vues']:
    try: n, f = v, json.loads((raw.parent.parent / 'reglages.json').read_text(encoding='utf-8'))['vues'][v]
    except Exception: f = json.loads((raw / 'levres_photos.json').read_text(encoding='utf-8'))[v]
    from PIL import ImageOps
    im = np.asarray(ImageOps.exif_transpose(Image.open(f)).convert('RGB')); L = np.array(next(iter(json.loads((raw / v / 'mp.json').read_text()).values()))['L']); lg = abs(L[454, 0] - L[234, 0]); tour = abs(L[1, 0] - (L[234, 0] + L[454, 0]) / 2) / max(lg, 1)
    if tour > .34: continue
    h = im.shape[:2]; m = poly(L, LEV, h) & ~poly(L, DED, h); io = np.linalg.norm(L[263] - L[33]); k = max(3, int(io * .02)) | 1; dedans = cv2.erode(m.astype(np.uint8), np.ones((k, k))) > 0; aut = (cv2.dilate(m.astype(np.uint8), np.ones((int(io * .16) | 1,) * 2)) > 0) & ~(cv2.dilate(poly(L, LEV, h).astype(np.uint8), np.ones((int(io * .06) | 1,) * 2)) > 0)
    if dedans.sum() > 80 and aut.sum() > 80: Q.append((np.median(lin(im[dedans]), 0) / np.maximum(np.median(lin(im[aut]), 0), 1e-3), v))
if not Q: sys.exit('levres : aucune photo de face')
r = np.array([q[0] for q in Q]); cible = np.median(r, 0); disp = float(np.abs(np.log(r / cible)).max()) if len(r) > 1 else 0.
Image.MAX_IMAGE_PIXELS = None; al = np.asarray(Image.open(sys.argv[2]).convert('RGB')); S = al.shape[0]; D = np.load(chemins.CH['FLAME_ASSETS']); uv = D['uvs'][D['uv_faces']]; n = 1024; lv = np.isin(fo.F, fo.idx('lips')).all(1); M = np.zeros((n, n), np.uint8)
for t in uv[lv]: cv2.fillConvexPoly(M, np.int32(np.round(np.stack([t[:, 0] * n, (1 - t[:, 1]) * n], 1))), 1)
a = lin(cv2.resize(al, (n, n), interpolation=cv2.INTER_AREA)); ok = a.sum(-1) > .02; din = (cv2.erode(M, np.ones((9, 9))) > 0) & ok; aut = (cv2.dilate(M, np.ones((61, 61))) > 0) & ~(cv2.dilate(M, np.ones((25, 25))) > 0) & ok; lu = a @ [.2126, .7152, .0722]
# rose seulement : la zone des levres du modele deborde sur la peau
rose = np.log(np.maximum(a[..., 0], 1e-3) / np.maximum(a[..., 1], 1e-3)); s0, s1 = np.median(rose[aut]), np.quantile(rose[din], .75); w = np.clip((rose - s0) / max(s1 - s0, 1e-3), 0, 1) * cv2.GaussianBlur(cv2.dilate(M, np.ones((9, 9))).astype(np.float32), (0, 0), 6); c = din & (w > .6); act = np.median(a[c], 0) / np.median(a[aut], 0); g = np.clip(cible / act, .5, 1.6)
if disp > .45: print(f'OK levres : photos en desaccord ({disp:.2f}), couleur gardee'); g = np.ones(3)
W_ = cv2.resize(cv2.GaussianBlur(w.astype(np.float32), (0, 0), 1.5), (S, S), interpolation=cv2.INTER_LINEAR)[..., None]; o = al.astype(np.float32) * np.exp(np.log(g) / 2.2 * W_).astype(np.float32); Image.fromarray(np.clip(o + .5, 0, 255).astype(np.uint8)).save(sys.argv[3]); print('OK teinte des levres : rapport a la peau', act.round(2), '->', cible.round(2), f'sur {len(Q)} photo(s)')
