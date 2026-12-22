"""Texture « photo » (couleur des photos, eclairage compris) pour le rendu unlit du studio.
usage : texture_photo.py <dossier bake uv> <albedo.png> <sortie.png> <vue principale> [autres vues ...]
La vue principale passe devant ; le reste vient de l'albedo, porte a la meme lumiere par un rapport de couleur
lisse mesure sur la zone vue et prolonge au dela du bord : pas de tache ni de trait au raccord."""
import sys
from pathlib import Path
import numpy as np, cv2
from PIL import Image
from scipy import ndimage as ndi

Image.MAX_IMAGE_PIXELS = None
raw, alb_f, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); vues = [v for v in sys.argv[4:] if v != '--toutes']
if '--toutes' not in sys.argv: vues = vues[:1]          # par defaut la photo principale seule : un seul eclairage, pas de taches
alb = np.asarray(Image.open(alb_f).convert('RGB'), np.float64)
N = max(1024, min(alb.shape[0], 4096))
if alb.shape[0] != N: alb = cv2.resize(alb, (N, N), interpolation=cv2.INTER_AREA)


def vue(v):
    a = raw / v / 'v5_atlas_H_auto.png'; b = raw / v / 'v5_bake_H_auto.npz'
    if not (a.exists() and b.exists()): return None
    im = np.asarray(Image.open(a).convert('RGB'), np.float64); ok = (np.load(b)['provenance'] == 1) & (im.sum(2) > 6)
    ok = ndi.binary_erosion(ok, iterations=1)
    if im.shape[0] != N:
        im = cv2.resize(im, (N, N), interpolation=cv2.INTER_LINEAR); ok = cv2.resize(ok.astype(np.uint8), (N, N), interpolation=cv2.INTER_NEAREST) > 0
    return im, ok


if (alb_f.parent.parent / 'textures/oeil_left.png').exists():          # yeux GNM deja poses dans l'albedo : la photo ne les recouvre pas
    sys.path.insert(0, str(Path(__file__).parent)); from gnm_yeux import masque_uv
    hors_, vue0 = ~masque_uv(N), vue
    def vue(v):
        r_ = vue0(v); return r_ and (r_[0], r_[1] & hors_)
couches = [x for x in (vue(v) for v in vues) if x is not None]
try:                                                    # cils, sourcil et meches retires de la photo projetee avant de mesurer la lumiere
    sys.path.insert(0, str(Path(__file__).parent)); import peau_yeux
    _Z = peau_yeux.Zone(raw, N, alb_f.parent.parent / 'cils'); couches = [(peau_yeux.nettoyer(im.astype(np.float32), ok, _Z)[0].astype(np.float64), ok) for im, ok in couches]
except Exception as e: print('peau des yeux non nettoyee :', e)
if not couches: sys.exit('aucune vue projetee')
k_ = N / 1024
LOIN = 90                                              # px a 1024 : la lumiere de la photo se prolonge sur cette distance, puis rejoint la moyenne


def propre(ok, bord):
    """bord de la projection (peau rasante, cheveux) et petits ilots retires"""
    ok = ndi.binary_opening(ndi.binary_fill_holes(ndi.binary_opening(ok, iterations=max(1, int(2 * k_)))) & ok, iterations=max(1, int(2 * k_)))
    lb, n = ndi.label(ok)
    if n: a = ndi.sum(ok, lb, range(1, n + 1)); ok = np.isin(lb, 1 + np.where(a > .1 * a.max())[0])
    return ndi.distance_transform_edt(ok) > bord * k_


def fond(im, ok, base):
    """base (albedo comble) portee a la lumiere de la photo : rapport de couleur lisse, prolonge au dela du bord, puis moyenne ; la photo par dessus, fondu large"""
    m = ok & (base.sum(2) > 30) & (im.sum(2) > 6)
    if m.sum() < 500: return base
    r = np.log((im + 6) / (base + 6)).clip(-1.2, 1.2); med = np.median(r[m], 0); q = 4; f = lambda x: cv2.resize(x.astype(np.float32), (N // q, N // q), interpolation=cv2.INTER_AREA)
    pm = f(m); num = np.dstack([f((r[..., c] - med[c]) * m) for c in range(3)]); g = np.zeros_like(num); reste = np.ones(pm.shape + (1,), np.float32)
    for sg in (9, 22, 50):                              # du plus fin au plus large : chaque echelle comble ce que la precedente ne voit pas
        w = ndi.gaussian_filter(pm, sg * k_ / q); v = np.dstack([ndi.gaussian_filter(num[..., c], sg * k_ / q) for c in range(3)]) / np.maximum(w, 1e-4)[..., None]; a = np.clip(w / .25, 0, 1)[..., None] * reste; g += v * a; reste = reste * (1 - np.clip(w / .25, 0, 1)[..., None])
    g = g / np.maximum(1 - reste, 1e-3); d = cv2.resize(ndi.distance_transform_edt(~m).astype(np.float32), (N // q, N // q), interpolation=cv2.INTER_AREA) / k_
    g = g * np.exp(-(d / LOIN) ** 2)[..., None]; g = np.dstack([ndi.gaussian_filter(g[..., c], 4 * k_ / q) for c in range(3)]); g = cv2.resize(g.astype(np.float32), (N, N), interpolation=cv2.INTER_CUBIC)
    b = ((base + 6) * np.exp(g + med) - 6).clip(0, 255); w = np.clip(ndi.distance_transform_edt(ok) / (28 * k_), 0, 1)[..., None]; w = w * w * (3 - 2 * w); return b * (1 - w) + im * w


acc, ref_ok = alb, np.zeros((N, N), bool)
for im, ok in reversed(couches): ok = propre(ok, 7); acc = fond(im, ok, acc); ref_ok |= ok
if 'masque_uv' in globals(): m_ = ~hors_; acc[m_] = alb[m_]        # les yeux gardent leur couleur, deja reglee sur la photo (blanc et iris)
acc = np.asarray(acc)
Image.fromarray(acc.round().clip(0, 255).astype(np.uint8)).save(out)
print(f'texture photo {N} px : {len(couches)} vues, couverture photo {ref_ok.mean() * 100:.0f} %')
