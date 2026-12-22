"""Exporte une tete pour la visionneuse WebGL (visionneuse.html) : maillage FLAME avec UV, normales, tangentes, yeux, et textures. worker, -I.
usage : visionneuse_export.py <dossier sortie tete> <nom> <cam_tete_repos.npz>
Ecrit <dossier>/visionneuse/ : tete.bin + tete.json + textures + index.html."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, json, shutil, zipfile, pickle, numpy as np
from pathlib import Path
from PIL import Image
R, who, cam = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
MAPS = R / 'travail' / f'9F-maps-20261216/{who}'; O = R / 'visionneuse'; O.mkdir(exist_ok=True)
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); MK = Safe(io.BytesIO(z.read([n for n in z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
A = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = A['faces'].astype(int); uvf = A['uv_faces'].astype(int); uvs = A['uvs'].astype(np.float64)
unit = lambda x: x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
X = np.load(cam)['Xc'].astype(np.float64)
c = lambda k: X[np.asarray(MK[k]).astype(int)].mean(0)
le, re_, li = c('left_eyeball'), c('right_eyeball'), c('lips'); ex = unit(le - re_); up = (le + re_) / 2 - li; up = unit(up - ex * (up @ ex)); ez = np.cross(ex, up)
if (c('nose') - (le + re_) / 2) @ ez < 0: ex, ez = -ex, -ez
V = (X - ((le + re_) / 2 + li) / 2) @ np.stack([ex, up, ez], 1)          # meme repere que render_heads : x droite, y haut, z vers la camera
t = V[f]; fn = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
if (unit(fn) * unit(t.mean(1) - V.mean(0))).sum(1).mean() < 0: fn = -fn; f = f[:, ::-1]; uvf = uvf[:, ::-1]; t = V[f]
cuv = uvs[uvf]; e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]; d1, d2 = cuv[:, 1] - cuv[:, 0], cuv[:, 2] - cuv[:, 0]; det = d1[:, 0] * d2[:, 1] - d1[:, 1] * d2[:, 0]
det = np.where(np.abs(det) < 1e-12, 1e-12, det); Tf = unit((e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) / det[:, None]); Bf = unit((e2 * d1[:, :1] - e1 * d2[:, :1]) / det[:, None])
VN, VT, VB = (np.zeros_like(V) for _ in range(3))
for k in range(3): np.add.at(VN, f[:, k], fn); np.add.at(VT, f[:, k], Tf); np.add.at(VB, f[:, k], Bf)
VN = unit(VN); VT = unit(VT - VN * (VT * VN).sum(1, keepdims=True)); w = np.sign((np.cross(VN, VT) * VB).sum(1)); w[w == 0] = 1
eye = np.zeros(len(V)); eid = {}
for i, k in enumerate(('left_eyeball', 'right_eyeball')):
    vi = np.asarray(MK[k]).astype(int); eye[vi] = i + 1; eid[k] = {'centre': (V[vi].mean(0) + unit(V[{'left_eyeball': 4051, 'right_eyeball': 4597}[k]] - V[vi].mean(0)) * np.array([1., 1., 0.]) * np.ptp(V[vi][:, 0]) / 2).tolist(), 'rayon': float(np.ptp(V[vi][:, 0]) / 2)}
for i, k in enumerate(('left_eyeball', 'right_eyeball')):              # yeux GNM : centre du globe et direction de l'iris
    c_ = V[np.asarray(MK[k]).astype(int)].mean(0); eid[k]['globe'] = c_.tolist(); eid[k]['pole'] = unit(V[{'left_eyeball': 4051, 'right_eyeball': 4597}[k]] - c_).tolist()
yx = [MAPS / f'oeil_{s}.png' for s in ('left', 'right')]
if all(p.exists() for p in yx): Image.fromarray(np.concatenate([np.array(Image.open(p).convert('RGB')) for p in yx], 1)).save(MAPS / 'yeux_gnm.png'); eid['gnm'] = 1
# sommets dedoubles par couple (sommet, uv)
paires = np.stack([f.ravel(), uvf.ravel()], 1); uniq, inv = np.unique(paires, axis=0, return_inverse=True); vi, ui = uniq[:, 0], uniq[:, 1]
pos = V[vi]; nor = VN[vi]; tan = np.concatenate([VT[vi], w[vi, None]], 1); uv = uvs[ui]; ey = eye[vi]
idxs = inv.reshape(-1).astype(np.uint32)
blocs = [pos, nor, tan, uv, ey[:, None]]; off = 0; desc = {}
with open(O / 'tete.bin', 'wb') as fh:
    for nom, b in zip(('position', 'normale', 'tangente', 'uv', 'oeil'), blocs):
        a = np.ascontiguousarray(b, np.float32); fh.write(a.tobytes()); desc[nom] = {'offset': off, 'n': int(a.shape[1])}; off += a.nbytes
    fh.write(idxs.tobytes()); desc['indices'] = {'offset': off, 'count': int(len(idxs))}
import os, cv2
VMAX = int(os.environ.get('VIS_MAX', '4096'))   # limite WebGL (telephones : 4096)
tex = {'albedo_plis': os.environ.get('VIS_ALB', 'albedo_plis.png'), 'albedo_ancien': 'albedo_freeuv_apres.png', 'normal_plis': 'normal_plis_pores.png', 'normal_ancien': 'normal_pores.png',
       'specular': 'specular_zones.png', 'specular_plis': 'specular_plis.png', 'sss': 'sss.png', 'roughness': 'roughness.png', 'iris': 'yeux_gnm.png' if eid.get('gnm') else 'iris.png'}
from scipy import ndimage as ndi
cov = np.array(Image.open(MAPS / 'source_vue.png')) > 0
for k, src in tex.items():
    if not (MAPS / src).exists(): continue
    if k.startswith('albedo'):   # zones non couvertes : meme remplissage que render_heads (plus proche couvert, flou, fondu)
        Image.MAX_IMAGE_PIXELS = None; a = np.array(Image.open(MAPS / src).convert('RGB'))
        if a.shape[0] > VMAX: a = cv2.resize(a, (VMAX, VMAX), interpolation=cv2.INTER_AREA)
        a = a.astype(np.float64); q = a.shape[0] / 1024; cv_ = cov if q == 1 else cv2.resize(cov.astype(np.uint8), a.shape[:2][::-1], interpolation=cv2.INTER_NEAREST) > 0
        m = cv_ | (a.sum(2) > 30) if k == 'albedo_ancien' else cv_
        if k == 'albedo_ancien' and (MAPS / 'freeuv_apres_couverture.png').exists(): m = np.array(Image.open(MAPS / 'freeuv_apres_couverture.png')) > 0
        okm = ndi.binary_erosion(m & (a.sum(2) > 30), iterations=max(1, round(4 * q))); ix = ndi.distance_transform_edt(~okm, return_distances=False, return_indices=True)
        fl = np.stack([ndi.gaussian_filter(a[ix[0], ix[1], c], 14 * q) for c in range(3)], -1); w = np.clip(ndi.distance_transform_edt(okm) / (14. * q), 0, 1)[..., None]
        Image.fromarray((a * w + fl * (1 - w)).round().clip(0, 255).astype(np.uint8)).save(O / src)
    else: shutil.copy(MAPS / src, O / src)
json.dump({'sommets': int(len(pos)), 'attributs': desc, 'yeux': eid, 'textures': {k: v for k, v in tex.items() if (O / v).exists()},
           'hauteur': float(np.ptp(V[:, 1])), 'centre': V.mean(0).tolist()}, open(O / 'tete.json', 'w'), indent=1)
# paquet unique : maillage + textures (un seul telechargement)
J = json.load(open(O / 'tete.json')); pk = {}; off = 0
with open(O / 'paquet.bin', 'wb') as fh:
    for nom in ['tete.bin'] + list(J['textures'].values()):
        d = (O / nom).read_bytes(); fh.write(d); pk[nom] = [off, len(d)]; off += len(d)
J['paquet'] = pk; json.dump(J, open(O / 'tete.json', 'w'), indent=1)
shutil.copy(Path(__file__).parent / 'visionneuse.html', O / 'index.html')
print('visionneuse :', O, len(pos), 'sommets', len(idxs) // 3, 'triangles')
