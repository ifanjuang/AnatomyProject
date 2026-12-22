"""Splats SHARP plus detailles grace a la photo principale pleine resolution. worker (SHARP_PY), -I.
usage : splats_detail.py <dossier splats> [kmax=4] [mode=detail|photo] [photo]
SHARP predit ses splats sur une image de 1536 px : sur une grande photo, un splat couvre plusieurs pixels. Le calage (calage_rayons.py)
ne bouge jamais un splat sur la photo : on sait donc exactement quels pixels il couvre. Chaque splat VISIBLE (devant, opacite > 0.3)
dont l'empreinte depasse ~1.5 pixel photo est remplace par k x k petits splats poses sur son propre plan (axes tangents = les deux
plus grands axes de la gaussienne), chacun colore par son pixel :
  detail (defaut) : couleur du parent + (pixel - moyenne des pixels du parent) : on ajoute le detail fin, la teinte SHARP reste ;
  photo           : couleur du pixel directement.
La profondeur, la forme et la projection ne changent pas. Les splats caches gardent leur couleur. Lit travail.json (photo, focale)
et tete_sharp.ply ; ecrit tete_sharp_detail.ply et ajoute 'detail' a controle_sharp.json. Projection : u = f X/Z + W/2 (comme SHARP)."""
import sys, json, numpy as np
from pathlib import Path
from PIL import Image, ImageOps
from plyfile import PlyData
from scipy.ndimage import map_coordinates
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).parent))
from calage_rayons import ecrire_ply

D = Path(sys.argv[1]); kmax = int(sys.argv[2]) if len(sys.argv) > 2 else 4; mode = sys.argv[3] if len(sys.argv) > 3 else 'detail'
J = json.load(open(D / 'travail.json', encoding='utf-8')); f = float(J['focale'])
photo = sys.argv[4] if len(sys.argv) > 4 else J['photo']
img = np.asarray(ImageOps.exif_transpose(Image.open(photo)).convert('RGB'), np.float32) / 255; H, W = img.shape[:2]
v = PlyData.read(str(D / 'tete_sharp.ply'))['vertex']
P = np.stack([v['x'], v['y'], v['z']], 1).astype(np.float64)
col = np.clip(np.stack([v['f_dc_0'], v['f_dc_1'], v['f_dc_2']], 1) * .28209479177387814 + .5, 0, 1)
op = 1 / (1 + np.exp(-np.asarray(v['opacity'], np.float64)))
S = np.exp(np.stack([v['scale_0'], v['scale_1'], v['scale_2']], 1).astype(np.float64))
q = np.stack([v['rot_0'], v['rot_1'], v['rot_2'], v['rot_3']], 1).astype(np.float64)        # wxyz
n = len(P); Rm = Rotation.from_quat(q[:, [1, 2, 3, 0]]).as_matrix()                          # colonnes = axes de la gaussienne
u = f * P[:, 0] / P[:, 2] + W / 2; w_ = f * P[:, 1] / P[:, 2] + H / 2
# visibilite : z-buffer sur une grille de 2 px ; un splat est visible s'il est a moins de 4 mm du plus proche de sa case
cell = 3.0; key = np.floor(u / cell).astype(np.int64) * 100000 + np.floor(w_ / cell).astype(np.int64)
ok = (op > .3) & (u >= 0) & (u < W) & (w_ >= 0) & (w_ < H)
zmin = {}
for i in np.argsort(P[:, 2]):
    if ok[i]: zmin.setdefault(key[i], P[i, 2])
vis = np.array([ok[i] and P[i, 2] - zmin[key[i]] < .008 for i in range(n)])
# empreinte : ecart-type (pixels) le long des deux axes tangents
o = np.argsort(S, 1); a1 = o[:, 2]; a2 = o[:, 1]; ix = np.arange(n)
s1, s2 = S[ix, a1], S[ix, a2]; e1, e2 = Rm[ix, :, a1], Rm[ix, :, a2]
px = f * np.maximum(s1, s2) / P[:, 2]
k = np.where(vis, np.clip(np.ceil(2 * px / 1.5), 1, kmax), 1).astype(int)
garde = k == 1
newP, newc, newo, news, newq = [P[garde]], [col[garde]], [op[garde]], [S[garde]], [q[garde]]
for kk in range(2, kmax + 1):
    sel = np.nonzero(k == kk)[0]
    if not len(sel): continue
    t = (np.arange(kk) + .5) / kk * 2 - 1                       # positions dans [-1, 1], k par axe : on couvre +- 1 sigma
    g1, g2 = [x.ravel() for x in np.meshgrid(t, t, indexing='ij')]; m = len(g1)
    Pc = P[sel, None] + (g1[None, :, None] * s1[sel, None, None] * e1[sel, None]) + (g2[None, :, None] * s2[sel, None, None] * e2[sel, None])
    uc = f * Pc[..., 0] / Pc[..., 2] + W / 2; vc = f * Pc[..., 1] / Pc[..., 2] + H / 2
    pix = np.stack([map_coordinates(img[..., c], [vc.ravel(), uc.ravel()], order=1, mode='nearest').reshape(uc.shape) for c in range(3)], -1)
    cc = pix if mode == 'photo' else np.clip(col[sel, None] + pix - pix.mean(1, keepdims=True), 0, 1)
    r = np.arange(len(sel)); Sc = S[sel].copy(); Sc[r, a1[sel]] /= kk * .6; Sc[r, a2[sel]] /= kk * .6   # enfants un peu plus larges que leur pas : recouvrement
    newP.append(Pc.reshape(-1, 3)); newc.append(cc.reshape(-1, 3)); newo.append(np.repeat(op[sel], m))
    news.append(np.repeat(Sc, m, 0)); newq.append(np.repeat(q[sel], m, 0))
cat = lambda L: np.concatenate(L, 0)
ecrire_ply(D / 'tete_sharp_detail.ply', cat(newP), cat(newc), cat(newo), cat(news), cat(newq))
st = dict(photo=Path(photo).name, mode=mode, kmax=kmax, splats_avant=n, splats_apres=int(sum(len(x) for x in newP)), visibles=int(vis.sum()),
          subdivises={int(kk): int((k == kk).sum()) for kk in range(2, kmax + 1)},
          empreinte_px_visibles=dict(mediane=round(float(np.median(px[vis])), 2), p90=round(float(np.percentile(px[vis], 90)), 2)))
cf = D / 'controle_sharp.json'
if cf.exists():
    c = json.load(open(cf, encoding='utf-8')); c['detail'] = st; json.dump(c, open(cf, 'w', encoding='utf-8'), indent=1)
print('OK splats detail', json.dumps(st))
