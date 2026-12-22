"""Retire d'un bake les texels dont le pixel source est sur ou pres des cheveux (segmentation Sapiens2). worker.
usage : meches.py <dossier vue> <cle> <cam.npz du bake> <marge en fraction de l'ecart des yeux> <dossiers de bake...>
Les dossiers de bake contiennent v5_bake_H_auto.npz et v5_atlas_H_auto.png (bake photo, bake albedo)."""
import sys, json, numpy as np, cv2
from pathlib import Path
from PIL import Image
from scipy import ndimage as ndi
d, n, camf, marge = Path(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4]); bakes = [Path(x) for x in sys.argv[5:]]
s = np.load(d / f'seg_{n}.npz'); sg = s['seg']; a, b = [int(x) for x in s['crop_xy']]
L = np.array(json.load(open(d / 'mp.json'))[n]['L']); iod = np.linalg.norm(L[468] - L[473])
top = L[10] - [a, b] + (L[10] - L[152]) * .22; y, x = int(np.clip(top[1], 5, sg.shape[0] - 6)), int(np.clip(top[0], 5, sg.shape[1] - 6))
band = sg[max(y - int(.25 * iod), 0):y + 3, max(x - int(.5 * iod), 0):x + int(.5 * iod)]; bv, bc = np.unique(band[~np.isin(band, [0, 3, 24, 25])], return_counts=True)
if not len(bv): print(n, 'pas de cheveux au-dessus du front, rien retire'); sys.exit(0)
cls = int(bv[bc.argmax()]); hair = (sg == cls).astype(np.uint8)
r = max(3, int(marge * iod)); hair = cv2.dilate(hair, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))
u = np.load(camf)['uv']; X0, Y0 = max(int(u[:, 0].min()) - 120, 0), max(int(u[:, 1].min()) - 120, 0)    # meme recadrage que bake_vue.py
q = dict(np.load(bakes[0] / 'v5_bake_H_auto.npz')); ob = q['provenance'] == 1; px = q['source_px'][ob].astype(np.float64) + [X0 - a, Y0 - b]
h = ndi.map_coordinates(hair, [px[:, 1], px[:, 0]], order=0) > 0; drop = np.zeros_like(ob); drop[ob] = h
for base in bakes:
    pp = base / 'v5_bake_H_auto.npz'; qq = dict(np.load(pp)); qq['provenance'] = qq['provenance'].copy(); qq['provenance'][drop] = 2; np.savez_compressed(pp, **qq)
    im = np.array(Image.open(base / 'v5_atlas_H_auto.png')); im[drop] = 0; Image.fromarray(im).save(base / 'v5_atlas_H_auto.png')
print(n, 'classe cheveux', cls, 'texels retires', int(drop.sum()), 'sur', int(ob.sum()))
