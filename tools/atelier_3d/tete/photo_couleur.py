"""Correction automatique de la couleur des photos d'entree, avant la projection sur le visage. worker, -I.
usage : photo_couleur.py <travail.json>
travail.json : {"mode": "peau" | "hvd" | "hvd+peau", "vues": [{"n", "photo", "seg": seg_<n>.npz, "sortie": png}], "hvd": {photo: {"M"}} (si hvd),
                "rapport": json}
  hvd  : balance des blancs HVDualformer+ (matrice 3x3 en RGB lineaire, calculee par hvdualformer_wb.py) ; corrige une dominante,
         y compris si toutes les photos ont la meme.
  peau : un gain par canal et par photo (RGB lineaire) pour que la peau (Sapiens classe 3 visage-cou, sans levres, pixels ni brules
         ni trop sombres) ait la meme couleur et la meme luminosite sur toutes les photos (moyenne geometrique des photos).
         Rend les photos coherentes entre elles ; ne corrige pas une dominante commune a toutes (c'est le role de hvd).
La geometrie ne change pas : seules les couleurs. Ecrit chaque photo corrigee (PNG sRGB 8 bits, orientation EXIF appliquee) et un rapport
avec, avant/apres, l'ecart de teinte de la peau entre photos (a*, b* Lab, ecart-type des medianes)."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps

J = json.load(open(sys.argv[1], encoding='utf-8')); mode = J['mode']
LUM = bool(J.get('luminosite', False))     # egaliser aussi la luminosite : non par defaut (brule les zones claires ; l'assemblage de la texture egalise deja la lumiere localement)
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
srgb = lambda x: np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 0, None) ** (1 / 2.4) - .055)


def peau(v, shape):
    s = np.load(v['seg']); sg = s['seg']; a, b = [int(x) for x in s['crop_xy']]
    m = np.zeros(shape, bool); h, w = sg.shape; y1, x1 = min(b + h, shape[0]), min(a + w, shape[1])
    m[b:y1, a:x1] = sg[:y1 - b, :x1 - a] == 3
    return cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0


def lab_med(L, m):
    x = srgb(L[m]).clip(0, 1).astype(np.float32)[None]; return np.median(cv2.cvtColor(x, cv2.COLOR_RGB2LAB)[0], 0)


im, mk = {}, {}
for v in J['vues']:
    L = lin(np.asarray(ImageOps.exif_transpose(Image.open(v['photo'])).convert('RGB')) / 255.)
    m = peau(v, L.shape[:2]); Y = L @ [.2126, .7152, .0722]
    if m.sum() > 200:
        lo, hi = np.percentile(Y[m], [5, 97]); m &= (Y > lo) & (Y < hi) & (L.max(2) < .98)
    im[v['n']], mk[v['n']] = L, m
avant = {n: lab_med(im[n], mk[n]).tolist() for n in im if mk[n].sum() > 200}
rap = dict(mode=mode, vues={})
if 'hvd' in mode:
    for v in J['vues']:
        M = np.asarray(J['hvd'][v['photo']]['M']); im[v['n']] = np.clip(im[v['n']] @ M.T, 0, 1)
        rap['vues'].setdefault(v['n'], {})['hvd_gains_diag'] = np.round(np.diag(M), 3).tolist()
if 'peau' in mode:
    ok = [n for n in im if mk[n].sum() > 200]
    if len(ok) >= 2:
        tot = {n: np.ones(3) for n in ok}
        for _ in range(4):                                  # point fixe (l'ecretage a 1 deplace un peu les medianes)
            med = {n: np.median(im[n][mk[n]], 0) for n in ok}
            cible = np.exp(np.mean([np.log(np.maximum(med[n], 1e-4)) for n in ok], 0))
            for n in ok:
                g = cible / np.maximum(med[n], 1e-4); y = float(np.exp(np.log(g).mean()))      # luminosite (commune) puis teinte (par canal)
                g = (np.clip(y, .4, 2.5) if LUM else 1.) * np.clip(g / y, .75, 1.33); im[n] = np.clip(im[n] * g, 0, 1); tot[n] *= g
        for n in ok: rap['vues'].setdefault(n, {})['gains_peau'] = np.round(tot[n], 3).tolist()
    else: rap['note'] = 'peau : il faut au moins 2 photos avec de la peau visible ; rien change'
apres = {n: lab_med(im[n], mk[n]).tolist() for n in im if mk[n].sum() > 200}
ec = lambda d: dict(a_std=round(float(np.std([x[1] for x in d.values()])), 2), b_std=round(float(np.std([x[2] for x in d.values()])), 2),
                    L_std=round(float(np.std([x[0] for x in d.values()])), 2))
rap.update(peau_avant=ec(avant), peau_apres=ec(apres), lab_peau_avant=avant, lab_peau_apres=apres)
for v in J['vues']:
    Image.fromarray((srgb(im[v['n']]).clip(0, 1) * 255 + .5).astype(np.uint8)).save(v['sortie'])
    rap['vues'].setdefault(v['n'], {})['pixels_peau'] = int(mk[v['n']].sum())
json.dump(rap, open(J['rapport'], 'w', encoding='utf-8'), indent=1)
print('OK couleur photos', mode, 'ecart de teinte de la peau entre photos : avant', ec(avant), 'apres', ec(apres))
