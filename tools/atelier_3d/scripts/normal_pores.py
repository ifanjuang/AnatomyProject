"""Normale 2K = normale Sapiens + rides fines (tirees de l'albedo de la personne) + pores proceduraux par zone FLAME (inventes). -> <personne>/normal_pores.png"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, zipfile, pickle, numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); MK = Safe(io.BytesIO(z.read([n for n in z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
A = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = A['faces'].astype(int); uvf = A['uvs'][A['uv_faces']]; S = 2048
val = np.full(5023, .55)
for k, v in [('scalp', 0.), ('neck', .25), ('left_ear', .15), ('right_ear', .15), ('forehead', .6), ('eye_region', .15), ('nose', 1.), ('lips', 0.), ('left_eyeball', 0.), ('right_eyeball', 0.)]: val[np.asarray(MK[k]).astype(int)] = v
dens = np.zeros((S, S), np.float32)
for i in range(len(f)): cv2.fillConvexPoly(dens, (uvf[i] * [S, -S] + [0, S]).round().astype(np.int32), float(val[f[i]].mean()))
dens = ndi.gaussian_filter(dens, 14)
for who in sys.argv[1:]:
    d = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')) + f'9F-maps-20261216/{who}/'; rng = np.random.default_rng(7)
    pts = (rng.random((S, S)) < .030 * dens).astype(np.float32) * rng.uniform(.4, 1., (S, S)).astype(np.float32)
    pits = ndi.gaussian_filter(pts, 1.25) * (2 * np.pi * 1.25**2)
    micro = ndi.gaussian_filter(rng.standard_normal((S, S)).astype(np.float32), .9) * .35
    h = -.55 * pits + .22 * micro * np.clip(dens * 2, 0, 1)
    a = np.array(Image.open(d + 'albedo_details.png').convert('L')).astype(np.float32) / 255
    o = ndi.binary_erosion(np.array(Image.open(d + 'source_vue.png')) > 0, iterations=8).astype(np.float32)
    ly = np.log(np.maximum(a, .03)); band = ndi.gaussian_filter(ly, .7) - ndi.gaussian_filter(ly, 4.)
    wr = np.clip(band, -.18, .04) * ndi.gaussian_filter(o, 3) * o
    h += 7.0 * cv2.resize(wr, (S, S), interpolation=cv2.INTER_CUBIC)
    gy, gx = np.gradient(h); _F = float(__import__('os').environ.get('TETE_PORES', '.7')); dx, dy = -gx * _F, gy * _F                  # OpenGL : +Y = +v = vers le haut de l'image
    b = np.array(Image.open(d + 'normal.png').convert('RGB')).astype(np.float32) / 255 * 2 - 1; wb = np.clip(ndi.distance_transform_edt(o > 0) / 28., 0, 1)[..., None]; b = b * wb + np.array([0, 0, 1.], np.float32) * (1 - wb); b = cv2.resize(b.astype(np.float32), (S, S), interpolation=cv2.INTER_LINEAR)
    n = np.stack([b[..., 0] + dx, b[..., 1] + dy, b[..., 2]], -1); n /= np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-6)
    Image.fromarray(((n * .5 + .5) * 255).round().astype(np.uint8)).save(d + 'normal_pores.png'); print(who, 'pente rms', round(float(np.sqrt((dx**2 + dy**2)[dens > .4].mean())), 3))
