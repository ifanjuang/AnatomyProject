"""Iris depuis les photos (MediaPipe 468/473) : meilleure vue utilisable, paupiere completee par symetrie, reflets bouches. -> 9F-maps-20261216/<personne>/iris.png
usage : iris_extract.py <planche.jpg>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, cv2
from PIL import Image, ImageOps, ImageDraw
from scipy import ndimage as ndi
O = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')); I = (RAC + '/TESTS/Input/'); T = 256
P = {}                                                                   # TETE_IRIS : {personne: {vue: photo}}
import os
if os.environ.get('TETE_IRIS'): P = {w_: ('', v_) for w_, v_ in json.loads(os.environ['TETE_IRIS']).items()}; I = ''
sheet = Image.new('RGB', (3*(T*2+20), T+30), (30, 30, 30))
for pi, (who, (folder, views)) in enumerate(P.items()):
    best = None
    for n, fn in views.items():
        L = np.array(json.load(open(f'{O}9F-bake-uv-{who}-multi-20261216/{n}/mp.json'))[n]['L'])
        im = np.array(ImageOps.exif_transpose(Image.open((I + folder + '/' + fn if I else fn))).convert('RGB'))
        for c, ring, lids in ((468, [469, 470, 471, 472], [159, 145]), (473, [474, 475, 476, 477], [386, 374])):
            r = np.linalg.norm(L[ring] - L[c], axis=1).mean(); opening = abs(L[lids[0], 1] - L[lids[1], 1]) / (2 * r)
            g = im.mean(-1); y, x = int(L[c, 1]), int(L[c, 0]); k = int(r)
            sharp = cv2.Laplacian(g[y-k:y+k, x-k:x+k].astype(np.float32), cv2.CV_32F).std()
            sc = r * min(opening, .9) * np.sqrt(sharp)
            if best is None or sc > best[0]: best = (sc, n, im, L[c], r, opening)
    sc, n, im, c, r, opening = best
    s = 2.1 * r / T; gx, gy = np.meshgrid(np.arange(T) - T/2 + .5, np.arange(T) - T/2 + .5)
    patch = cv2.remap(im, (c[0] + gx * s).astype(np.float32), (c[1] + gy * s).astype(np.float32), cv2.INTER_CUBIC).astype(np.float32)
    raw_patch = patch.copy(); rr = np.hypot(gx, gy) / (T / 2.1); lin = (patch / 255) ** 2.2; Y = lin.mean(-1)
    disc = rr < 1.0; low = disc & (gy > 0); ring_ = low & (rr > .42) & (rr < .9)
    bad = Y > np.quantile(Y[ring_], .93)
    top = gy < -.25 * T / 2.1; lin[top] = lin[::-1][top]; bad[top] = bad[::-1][top]
    bad = ndi.binary_dilation(bad & disc & (rr > .0), iterations=4)
    u8 = (np.clip(lin, 0, 1) ** (1/2.2) * 255).astype(np.uint8); u8 = cv2.inpaint(u8, bad.astype(np.uint8), 7, cv2.INPAINT_TELEA)
    lin = (u8 / 255.) ** 2.2; med = np.median(lin[ring_ & ~bad].mean(-1)); lin *= .085 / max(med, 1e-3)      # luminance d'iris normalisee, teinte de la photo
    lin = lin * .7 + lin.mean(-1, keepdims=True) * .3
    pup = np.clip((rr - .26) / .08, 0, 1)[..., None]; lin = lin * pup + .006 * (1 - pup)
    out = (np.clip(lin, 0, 1) ** (1/2.2) * 255).astype(np.uint8); Image.fromarray(out).save(f'{O}9F-maps-20261216/{who}/iris.png')
    x0 = pi * (T*2+20); sheet.paste(Image.fromarray(raw_patch.clip(0, 255).astype(np.uint8)), (x0, 30)); vis = out.copy(); vis[rr > 1] = 30; sheet.paste(Image.fromarray(vis), (x0 + T, 30))
    ImageDraw.Draw(sheet).text((x0 + 6, 8), f'{folder} : photo ({int(2*r)} px) | iris extrait', fill=(255, 255, 255)); print(who, n, 'iris px', round(2*r, 1), 'ouverture', round(opening, 2))
sheet.save(sys.argv[1], quality=92)
