"""Finition Kandinsky de la texture couleur (apres cuisson). usage :
  kandinsky_finition.py <maps_dir> <kandinsky.png> <albedo courant> <dosage 0..1> <sortie.png>
kandinsky.png : la base 1024 agrandie x4 par Kandinsky ImageSR. On n'en garde que le detail plus fin qu'un texel 1024
(Kandinsky - Kandinsky flou), ajoute a l'albedo courant (meme taille que la sortie) avec le dosage, en lineaire.
Detail invente par le reseau : couche generee, jamais une observation. Calcul par bandes (jusqu'a 16384)."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
maps = Path(sys.argv[1]); K = np.asarray(Image.open(sys.argv[2]).convert('RGB')).astype(np.float32) / 255
cur = np.asarray(Image.open(maps / sys.argv[3]).convert('RGB')); dos = float(sys.argv[4]); sortie = sys.argv[5]
if not 0 <= dos <= 1: sys.exit('dosage entre 0 et 1')
N, k0 = cur.shape[0], K.shape[0]; K = K ** 2.2
sig = 1.5 * N / 1024; mg = int(4 * sig) + 2; BANDE = max(64, (1 << 22) // N)
xs = ((np.arange(N, dtype=np.float32) + .5) * k0 / N - .5)
out = np.empty_like(cur)
for r0 in range(0, N, BANDE):
    r1 = min(N, r0 + BANDE); a, b = max(0, r0 - mg), min(N, r1 + mg)
    mx, my = np.meshgrid(xs, ((np.arange(a, b, dtype=np.float32) + .5) * k0 / N - .5))
    kb = cv2.remap(K, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT)
    hf = (kb - cv2.GaussianBlur(kb, (0, 0), sig))[r0 - a:r0 - a + (r1 - r0)]
    c = (cur[r0:r1].astype(np.float32) / 255) ** 2.2
    vis = (cur[r0:r1].astype(np.int32).sum(2) > 30)[..., None]          # pas de detail sur le fond noir
    out[r0:r1] = (np.clip(c + dos * hf * vis, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)
Image.fromarray(out).save(maps / sortie, compress_level=1)
info = dict(taille=N, dosage=dos, source=Path(sys.argv[2]).name, provenance='detail genere (Kandinsky ImageSR), couleur de la base')
json.dump(info, open(maps / (Path(sortie).stem + '.json'), 'w'), indent=1); print(json.dumps(info))
