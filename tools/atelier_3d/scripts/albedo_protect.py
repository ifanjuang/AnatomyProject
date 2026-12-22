"""Albedo final + sourcils (MediaPipe) et taches/grains de beaute (black top-hat) repris de la photo en rapport a la peau environnante. Meme decoupage que atlas_final.py.
usage : albedo_protect.py <personne> <nom=cam,...> <sortie.jpg>   -> 9F-maps-20261216/<personne>/albedo_details.png"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys
out_jpg = sys.argv[3]
s_ = open((_ch.CODE + '/scripts/atlas_final.py'), encoding='utf-8').read(); exec(s_[:s_.index('# normale et specular par vue')])
BROWS = [[70,63,105,66,107,55,65,52,53,46], [300,293,334,296,336,285,295,282,283,276]]
EYES = [[33,246,161,160,159,158,157,173,133,155,154,153,145,144,163,7], [362,398,384,385,386,387,388,466,263,249,390,373,374,380,381,382]]
LIPS = [[61,185,40,39,37,0,267,269,270,409,291,375,321,405,314,17,84,181,91,146]]
NOSE = [[98,97,2,326,327,294,278,344,440,275,4,45,220,115,48,64]]
def region(L, polys, grow, shape, px, yy, xx):
    m = np.zeros(shape, np.uint8)
    for p in polys: cv2.fillConvexPoly(m, cv2.convexHull(L[p].astype(np.int32)), 1)
    g = max(1, int(grow)); m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*g+1, 2*g+1)))
    out = np.zeros((S, S), bool); out[yy, xx] = ndi.map_coordinates(m, [px[:, 1], px[:, 0]], order=0) > 0; return out
Rl = (raw / 255.) ** 2.2; P = V.copy(); info = {}
for k, n in enumerate(names):
    M_ = json.load(open(RAW + f'{n}/mp.json'))[n]; L = np.array(M_['L']); iod = np.linalg.norm(L[468] - L[473])
    C = np.load(ns_cam := dict(x.split('=') for x in argv0[2].split(','))[n])['uv']; X0, Y0 = max(int(C[:, 0].min()) - 120, 0), max(int(C[:, 1].min()) - 120, 0)
    d = np.load(RAW + f'{n}/v5_bake_H_auto.npz'); ob_ = (d['provenance'] == 1) & (d['face'] >= 0); yy, xx = np.where(ob_); px = d['source_px'][yy, xx].astype(np.float64) + [X0, Y0]
    hw = tuple(M_['hw']); brow = region(L, BROWS, .035 * iod, hw, px, yy, xx) & ~region(L, EYES, .07 * iod, hw, px, yy, xx) & ndi.binary_erosion(obsA[k], iterations=4)
    excl = region(L, EYES, .16 * iod, hw, px, yy, xx) | region(L, LIPS, .10 * iod, hw, px, yy, xx) | region(L, NOSE, .06 * iod, hw, px, yy, xx)
    m = obsA[k]; ly = np.log(np.maximum(Y[k], 2e-3)); lf = np.where(m, ly, np.median(ly[m]))
    bth = ndi.grey_closing(lf, footprint=cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (11, 11)).astype(bool)) - lf
    cand = (bth > .22) & ndi.binary_erosion(m, iterations=7) & ~excl & ~brow
    lab, nl = ndi.label(cand); spots = np.zeros_like(cand); nsp = 0
    for i, sl in enumerate(ndi.find_objects(lab), 1):
        c_ = lab[sl] == i; hh, ww = c_.shape; a_ = c_.sum()
        if 4 <= a_ <= 260 and max(hh, ww) / min(hh, ww) < 2.6 and a_ / (hh * ww) > .42: spots[sl] |= c_; nsp += 1
    feat = brow | ndi.binary_dilation(spots, iterations=2)
    skin = m & ~ndi.binary_dilation(feat | excl, iterations=3)
    skR = np.stack([lowpass(Rl[k][..., c], skin, 12) for c in range(3)], -1); skA = np.stack([lowpass(baseL[k][..., c], skin, 12) for c in range(3)], -1)
    lw = np.array([.2126, .7152, .0722]); rY = (Rl[k] @ lw) / np.maximum(skR @ lw, 2e-3)
    rC = np.clip(Rl[k] / np.maximum(skR, 2e-3) / np.maximum(rY, 1e-3)[..., None], .7, 1.4) ** .25      # la teinte reste celle de l'albedo, a 25 % pres
    keep = 255 * np.clip(skA * (np.clip(rY, .22, 1.05)[..., None] * rC), 0, 1) ** (1 / 2.2)
    t_ = np.clip((-np.log(np.maximum(ndi.gaussian_filter(rY, 1.), 1e-3)) - .10) / .20, 0, 1)          # sourcil : seulement ce qui est plus sombre que la peau autour
    seen = ndi.gaussian_filter(skin.astype(float), 12) > .02
    wgt = np.maximum(ndi.gaussian_filter(brow * t_, 1.2) * seen, ndi.gaussian_filter(ndi.binary_dilation(spots, iterations=1).astype(float), 1.2)) * m
    P[k] = V[k] * (1 - wgt[..., None]) + keep * wgt[..., None]; info[n] = dict(texels_sourcils=int(brow.sum()), taches=nsp)
sel = select(obsA); o = sel >= 0
before = multiband(V, obsA, sel); after = multiband(P, obsA, sel); before[~o] = 0; after[~o] = 0
dst = O + f'9F-maps-20261216/{who}/'; Image.fromarray(after.clip(0, 255).astype(np.uint8)).save(dst + 'albedo_details.png')
json.dump(dict(ordre=order_names, vues=info), open(dst + 'details.json', 'w'), indent=1); print(who, order_names, info)
k0 = order[0]; photo = multiband(harmonize(raw), obsA, sel); photo[~o] = 0
cols_ = [('photo', photo), ('avant', before), ('avec protection', after)]
im = Image.new('RGB', (3*520, 540 + 300), (30, 30, 30))
for i, (t, a) in enumerate(cols_):
    A_ = Image.fromarray(a.clip(0, 255).astype(np.uint8))
    im.paste(A_.crop((100, 60, 960, 960)).resize((520, 520)), (i*520, 20)); im.paste(A_.crop((270, 270, 750, 547)).resize((520, 300), Image.BICUBIC), (i*520, 540))
    ImageDraw.Draw(im).text((i*520+6, 4), f'{who} - {t}', fill=(255, 255, 255))
im.save(out_jpg, quality=90)
