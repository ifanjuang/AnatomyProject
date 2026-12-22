"""Recadre la photo d'une tete pour SAFE-Hair : carre de K largeurs de visage, centre un peu sous les yeux.
usage : meches_photo.py <tete (dossier)> <sortie.png> [vue] [K=4]   (worker) ; ecrit aussi <sortie>.json (recadrage)"""
import sys, json, numpy as np
from pathlib import Path
from PIL import Image, ImageOps
R, O = Path(sys.argv[1]), Path(sys.argv[2]); K = float(sys.argv[4]) if len(sys.argv) > 4 else 4.
B = next(R.glob('travail/9F-bake-uv-*')); P = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != '-' else json.load(open(B / 'forme.json'))['principale']
f = json.load(open(R / 'reglages.json', encoding='utf-8'))['vues'][P]; L = np.array(json.load(open(B / P / 'mp.json'))[P]['L'])
im = ImageOps.exif_transpose(Image.open(f)).convert('RGB'); w = np.linalg.norm(L[234, :2] - L[454, :2]); w = max(w, .75 * np.linalg.norm(L[10, :2] - L[152, :2])); c = L[[234, 454, 10, 152], :2].mean(0) + [0, .25 * w]; h = K * w / 2
b = [max(0, c[0] - h), max(0, c[1] - h), min(im.width, c[0] + h), min(im.height, c[1] + h)]; b = [int(round(x)) for x in b]
O.parent.mkdir(parents=True, exist_ok=True); im.crop(b).save(O); json.dump(dict(vue=P, photo=f, boite=b), open(O.with_suffix('.json'), 'w')); print('OK', O.name, b, im.size)
