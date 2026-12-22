"""Albedo haute definition, de 1024 a 16384. usage :
  texture_hd.py <maps_dir> <bake_dir> <photos.json> <taille|auto> [base=albedo_plis.png] [sortie=albedo_hd.png]
bake_dir : dossier des bakes par vue (v5_bake_H_auto.npz, cam_tete.npz), photos.json : {cle: chemin de la photo}.
La base (couleur harmonisee, 1024) est agrandie ; on y ajoute seulement le detail plus fin qu'elle, lu dans les photos
d'origine en pleine resolution : r = photo / photo floutee a l'echelle d'un texel de la base, aux memes coordonnees.
La correspondance texel -> pixel photo vient du bake (source_px), interpolee ; aucune nouvelle projection.
Fusion des vues ponderee par incidence^6, rien pres des bords des zones vues. Texels non vus : base seule.
Calcul par bandes : la memoire ne depend que de la largeur. 'auto' = plus petite puissance de 2 >= taille utile."""
import sys, json, math, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi

Image.MAX_IMAGE_PIXELS = None
maps, bake, photos = Path(sys.argv[1]), Path(sys.argv[2]), json.load(open(sys.argv[3], encoding='utf-8'))
DEM = sys.argv[4]; BASE = sys.argv[5] if len(sys.argv) > 5 else 'albedo_plis.png'; SORTIE = sys.argv[6] if len(sys.argv) > 6 else 'albedo_hd.png'
TAILLES = (1024, 2048, 4096, 8192, 16384)
base = np.asarray(Image.open(maps / BASE).convert('RGB')).astype(np.float32) / 255; b0 = base.shape[0]
baselin = base ** 2.2

vues, utile = [], 0.
for cle, ph in photos.items():
    d = bake / cle
    if not (d / 'v5_bake_H_auto.npz').exists(): continue
    z = np.load(d / 'v5_bake_H_auto.npz'); sp = z['source_px'].astype(np.float32); pr = z['provenance']
    if pr.shape[0] != b0: sys.exit(f'{cle} : bake {pr.shape[0]}, base {b0}')
    inc = np.nan_to_num(z['incidence'].astype(np.float32)).clip(0, 1)
    u = np.load(d / 'cam_tete.npz')['uv']
    # photo d'origine (chemin) ou recadrage agrandi : {"path", "decoupe": [x0, y0], "echelle": e} (pixel p -> (p - x0 + .5) * e - .5)
    ph, (dx, dy), e = (ph, (0, 0), 1.) if isinstance(ph, str) else (ph['path'], ph.get('decoupe', (0, 0)), float(ph.get('echelle', 1)))
    rgb = np.asarray(ImageOps.exif_transpose(Image.open(ph)).convert('RGB')); H, W = rgb.shape[:2]
    X0 = max(int(u[:, 0].min()) - 120, 0); Y0 = max(int(u[:, 1].min()) - 120, 0)
    ok = ndi.binary_erosion(pr == 1, iterations=2) & np.isfinite(sp).all(-1)
    taper = np.clip((ndi.distance_transform_edt(ok) - 2) / 4., 0, 1).astype(np.float32)   # bords des zones vues exclus
    sx = np.where(ok, (sp[..., 0] + X0 - dx + .5) * e - .5, 0).astype(np.float32); sy = np.where(ok, (sp[..., 1] + Y0 - dy + .5) * e - .5, 0).astype(np.float32)
    g = np.hypot(np.diff(sx, axis=1)[ok[:, 1:] & ok[:, :-1]], np.diff(sy, axis=1)[ok[:, 1:] & ok[:, :-1]])
    p = float(np.median(g)) if g.size else 0.          # pixels photo par texel de la base
    if p <= 0: continue
    utile = max(utile, b0 * p)
    x0, x1 = int(max(sx[ok].min() - 8, 0)), int(min(sx[ok].max() + 9, W)); y0, y1 = int(max(sy[ok].min() - 8, 0)), int(min(sy[ok].max() + 9, H))
    ph_lin = (rgb[y0:y1, x0:x1].astype(np.float32) / 255) ** 2.2
    flou = cv2.GaussianBlur(ph_lin, (0, 0), max(.5 * p, .3))      # meme contenu qu'un texel de la base
    vues.append(dict(cle=cle, sx=sx - x0, sy=sy - y0, w=inc ** 6 * taper, ph=ph_lin, flou=flou, p=p, sr=e > 1))
if not vues: sys.exit('aucune vue exploitable')
rec = next((t for t in TAILLES if t >= utile), TAILLES[-1])
N = rec if DEM == 'auto' else int(DEM)
if N not in TAILLES: sys.exit(f'taille {N} : choisir parmi {TAILLES} ou auto')
print(f'taille utile ~{int(utile)}' + (' avec photos agrandies, detail infere' if any(v['sr'] for v in vues) else '') + f' (photo la plus fine : {max(v["p"] for v in vues):.2f} px par texel 1024) -> conseil {rec}, demande {N}', flush=True)
if N > rec: print(f'  attention : au-dela de {rec}, les photos n\'apportent plus de detail (texture plus grande, pas plus nette)', flush=True)

out = np.zeros((N, N, 3), np.uint8); BANDE = max(1, (1 << 22) // N)     # ~4 M texels par bande
xs = ((np.arange(N, dtype=np.float32) + .5) * b0 / N - .5)
for r0 in range(0, N, BANDE):
    r1 = min(N, r0 + BANDE); ys = ((np.arange(r0, r1, dtype=np.float32) + .5) * b0 / N - .5)
    mx, my = np.meshgrid(xs, ys)
    bs = cv2.remap(baselin, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).clip(0, 1)
    num = np.zeros(bs.shape, np.float32); den = np.zeros(bs.shape[:2], np.float32)
    for v in vues:
        w = cv2.remap(v['w'], mx, my, cv2.INTER_LINEAR, borderValue=0)
        if not (w > 1e-4).any(): continue
        px = cv2.remap(v['sx'], mx, my, cv2.INTER_LINEAR); py = cv2.remap(v['sy'], mx, my, cv2.INTER_LINEAR)
        I = cv2.remap(v['ph'], px, py, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT); lo = cv2.remap(v['flou'], px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        r = np.clip(I / np.maximum(lo, 1e-4), .6, 1.6)
        num += r * w[..., None]; den += w
    r = np.where(den[..., None] > 0, num / np.maximum(den, 1e-12)[..., None], 1.)
    Wt = np.clip(den / .05, 0, 1)[..., None]
    out[r0:r1] = (np.clip(bs * (1 + (r - 1) * Wt), 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)
Image.fromarray(out).save(maps / SORTIE, compress_level=1)
info = dict(taille=N, taille_utile=int(utile), conseil=rec, px_par_texel_1024={v['cle']: round(v['p'], 3) for v in vues},
            provenance=('detail infere (super-resolution des photos), couleur de la base' if any(v['sr'] for v in vues)
                        else 'detail observe (photos), couleur de la base ; rien d invente'))
json.dump(info, open(maps / (Path(SORTIE).stem + '.json'), 'w'), indent=1); print(json.dumps(info))
