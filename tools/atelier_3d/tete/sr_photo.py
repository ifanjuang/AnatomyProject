"""Super-resolution x4 d'un recadrage de photo (venv DAT-SR). usage : sr_photo.py <modele> <travail.json>
travail.json : [{"photo": chemin, "boite": [x0, y0, x1, y1], "sortie": chemin.png}, ...]
Modeles : 4xFFHQDAT, 4xNomos8kHAT-L-otf, 4xFaceUpDAT (<racine>/DAT-SR/models). Par tuiles de 256 avec recouvrement 32.
Le resultat est une couche inferee (detail reconstruit par le reseau), jamais une observation."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, torch
from PIL import Image, ImageOps
from spandrel import ModelLoader, ImageModelDescriptor

Image.MAX_IMAGE_PIXELS = None
nom, jobs = sys.argv[1], json.load(open(sys.argv[2], encoding='utf-8'))
m = ModelLoader().load_from_file(rf'{RAC}\DAT-SR\models\{nom}.pth')
assert isinstance(m, ImageModelDescriptor) and m.scale == 4
m.cuda().eval(); T, R = 256, 32
for j in jobs:
    x0, y0, x1, y1 = j['boite']
    im = np.asarray(ImageOps.exif_transpose(Image.open(j['photo'])).convert('RGB'))[y0:y1, x0:x1].astype(np.float32) / 255
    h, w = im.shape[:2]; acc = np.zeros((h * 4, w * 4, 3), np.float32); pds = np.zeros((h * 4, w * 4, 1), np.float32)
    rampe = lambda n: np.minimum(np.minimum(np.arange(n) + 1, n - np.arange(n)) / (R * 4), 1).astype(np.float32)
    for ty in range(0, max(h - R, 1), T - R):
        for tx in range(0, max(w - R, 1), T - R):
            a, b = min(ty, max(h - T, 0)), min(tx, max(w - T, 0)); t = im[a:a + T, b:b + T]
            with torch.inference_mode():
                y = m(torch.from_numpy(t).permute(2, 0, 1)[None].cuda())[0].clamp(0, 1).permute(1, 2, 0).float().cpu().numpy()
            wy, wx = rampe(y.shape[0]), rampe(y.shape[1]); wt = (wy[:, None] * wx[None])[..., None]
            acc[a * 4:a * 4 + y.shape[0], b * 4:b * 4 + y.shape[1]] += y * wt; pds[a * 4:a * 4 + y.shape[0], b * 4:b * 4 + y.shape[1]] += wt
    Image.fromarray((acc / np.maximum(pds, 1e-6) * 255 + .5).clip(0, 255).astype(np.uint8)).save(j['sortie'])
    print('sr', nom, j['photo'], (w, h), '->', (w * 4, h * 4), flush=True)
