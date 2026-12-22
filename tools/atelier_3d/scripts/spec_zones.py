"""Specular et roughness par zones de peau (masques FLAME officiels), module par le grain de l'albedo. Valeurs par zone choisies a la main, PAS mesurees.
usage : spec_zones.py <sortie.jpg> <personne>..."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, io, json, zipfile, pickle, numpy as np, cv2
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
class Safe(pickle.Unpickler):
    def find_class(self, mod, name):
        if mod.split('.')[0] == 'numpy' or (mod, name) == ('_codecs', 'encode'): return super().find_class(mod, name)
        raise pickle.UnpicklingError(f'refuse : {mod}.{name}')
z = zipfile.ZipFile((RAC + '/FLAME/zips/FLAME_masks.zip')); masks = Safe(io.BytesIO(z.read([n for n in z.namelist() if n.endswith('.pkl')][0])), encoding='latin1').load()
A = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = A['faces'].astype(int); uvf = A['uvs'][A['uv_faces']]; S = 1024
zones = [('neck', .30), ('left_ear', .35), ('right_ear', .35), ('eye_region', .40), ('forehead', .65), ('nose', .75), ('lips', .85)]
_Z = json.loads(__import__('os').environ.get('TETE_ZONES', '{}')); zones = [(n_, _Z.get(n_, v_)) for n_, v_ in zones]
val = np.full(5023, float(_Z.get('peau', .45)))
for name, v in zones: val[np.asarray(masks[name]).astype(int)] = v
base = np.zeros((4*S, 4*S), np.float32); cov = np.zeros((4*S, 4*S), np.uint8)
for i in range(len(f)):
    p = (uvf[i] * [4*S, -4*S] + [0, 4*S]).round().astype(np.int32); cv2.fillConvexPoly(base, p, float(val[f[i]].mean())); cv2.fillConvexPoly(cov, p, 1)
base = cv2.resize(base, (S, S), interpolation=cv2.INTER_AREA); cov = cv2.resize(cov.astype(np.float32), (S, S), interpolation=cv2.INTER_AREA)
idx = ndi.distance_transform_edt(cov < .5, return_distances=False, return_indices=True); base = (base / np.maximum(cov, 1e-6))[idx[0], idx[1]]
base = ndi.gaussian_filter(base, 9)
who_ = sys.argv[2:]; im = Image.new('RGB', (3*520, len(who_)*540), (30, 30, 30))
for r, who in enumerate(who_):
    d = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')) + f'9F-maps-20261216/{who}/'
    a = np.array(Image.open(d + 'albedo.png').convert('L')).astype(np.float32) / 255; o = np.array(Image.open(d + 'source_vue.png')) > 0
    lp = ndi.gaussian_filter(a * o, 3) / np.maximum(ndi.gaussian_filter(o.astype(np.float32), 3), 1e-6)
    g = np.where(ndi.binary_erosion(o, iterations=5), np.clip((a - lp) / np.maximum(lp, .05), -.12, .12), 0.)
    sp = np.clip(base * (1 + 1.2 * g), 0, 1); ro = np.clip(.78 - .50 * base - .6 * g, .05, 1)
    Image.fromarray((sp * 255).round().astype(np.uint8)).save(d + 'specular_zones.png'); Image.fromarray((ro * 255).round().astype(np.uint8)).save(d + 'roughness.png')
    old = np.array(Image.open(d + 'specular.png')).astype(float); old *= 255 / max(np.quantile(old[o], .995), 1)
    for i, (t, x) in enumerate((('specular avant', old), ('specular par zones', sp * 255), ('roughness', ro * 255))):
        im.paste(Image.fromarray(x.clip(0, 255).astype(np.uint8)).convert('RGB').crop((100, 60, 960, 960)).resize((520, 520)), (i*520, r*540 + 20)); ImageDraw.Draw(im).text((i*520+6, r*540+4), f'{who} - {t}', fill=(255, 255, 255))
    print(who, 'specular min/max sur zone observee', round(float(sp[o].min()), 2), round(float(sp[o].max()), 2), '| part < 0.1 avant', round(float((old[o] < 25.5).mean()), 3), 'apres', round(float((sp[o] < .1).mean()), 3))
im.save(sys.argv[1], quality=88)
