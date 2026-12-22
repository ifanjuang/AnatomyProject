"""Assemblage multi-vues de l'albedo+grain : (1) actuel, (2) photo maitresse puis completion, (3) + recalage fin en UV, (4) + raccords fondus multi-bandes.
usage : coherence_fix.py <personne> <nom=cam,...> <sortie.jpg> <ordre,de,priorite>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys
out_jpg = sys.argv[3]; order_names = sys.argv[4].split(',')
src = open((_ch.CODE + '/scripts/albedo_detail.py'), encoding='utf-8').read(); exec(src[:src.index("res = {'photos calees")])
V = with_detail(3., .75, 1.15); order = [names.index(x) for x in order_names]; any_ = cnt > 0
def select(obs):
    sel = np.full((S, S), -1)
    for k in order:                                     # passe 1 : zones bien vues, par ordre de priorite
        good = ndi.binary_opening(obs[k] & (inc[k] > .35), iterations=2); lab, n = ndi.label(good & (sel < 0))
        if n: sz = np.bincount(lab.ravel()); good = (lab > 0) & (sz[lab] >= 400)
        sel[good] = k
    for k in order: sel[(sel < 0) & obs[k]] = k         # passe 2 : ce qui reste
    return sel
def assemble(R, sel):
    o = np.zeros((S, S, 3))
    for k in range(K_): o[sel == k] = R[k][sel == k]
    return o
def fill(img, m):
    idx = ndi.distance_transform_edt(~m, return_distances=False, return_indices=True); return img[idx[0], idx[1]]
def align(R, obs):
    Ra, ob = R.copy(), obs.copy(); m0 = order[0]; base = R[m0].copy(); have = obs[m0].copy(); info = {}
    dis_ = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)
    def hp(img, m):
        g = fill(img, m).mean(-1); h = g - ndi.gaussian_filter(g, 8); return np.clip(128 + 6 * h, 0, 255).astype(np.uint8)
    xx_, yy_ = np.meshgrid(np.arange(S, dtype=np.float32), np.arange(S, dtype=np.float32))
    for k in order[1:]:
        ov = have & obs[k]
        if ov.sum() < 2000: continue
        fl = dis_.calc(hp(base, have), hp(R[k], obs[k]), None); w = ndi.gaussian_filter(ov.astype(float), 25)
        fl = np.stack([ndi.gaussian_filter(np.where(ov, fl[..., c], 0.), 25) / np.maximum(w, 1e-6) for c in range(2)], -1) * np.clip(w / .1, 0, 1)[..., None]
        nrm = np.linalg.norm(fl, axis=-1, keepdims=True); fl *= np.minimum(1, 8 / np.maximum(nrm, 1e-6))
        mx, my = (xx_ + fl[..., 0]).astype(np.float32), (yy_ + fl[..., 1]).astype(np.float32)
        Ra[k] = cv2.remap(fill(R[k], obs[k]).astype(np.float32), mx, my, cv2.INTER_LINEAR); ob[k] = cv2.remap(obs[k].astype(np.float32), mx, my, cv2.INTER_LINEAR) > .99
        info[names[k]] = round(float(np.median(nrm[..., 0][ov])), 2)
        new = ob[k] & ~have; base[new] = Ra[k][new]; have |= ob[k]
    Ra[~ob] = 0; return Ra, ob, info
def multiband(R, obs, sel, L=5):
    acc = None; wac = None
    for k in range(K_):
        x = fill(R[k], obs[k]).astype(np.float32); g = [x]; mk = [(sel == k).astype(np.float32)]
        for i in range(L): g.append(cv2.pyrDown(g[-1])); mk.append(cv2.pyrDown(mk[-1]))
        lp = [g[i] - cv2.pyrUp(g[i+1]) for i in range(L)] + [g[L]]
        if acc is None: acc = [np.zeros_like(p) for p in lp]; wac = [np.zeros_like(p) for p in mk]
        for i in range(L + 1): acc[i] += lp[i] * mk[i][..., None]; wac[i] += mk[i]
    p = [a / np.maximum(w, 1e-6)[..., None] for a, w in zip(acc, wac)]
    for i in range(L, 0, -1):
        cov = wac[i] > 1e-4
        if not cov.all(): p[i] = fill(p[i], cov)
        p[i-1] = p[i-1] + cv2.pyrUp(p[i])
    return p[0].clip(0, 255)
def stats(img, sel):
    sm = ndi.gaussian_filter(img.mean(-1), 1.); j = []
    for ax in (0, 1):
        a, b = np.moveaxis(sel, ax, 0), np.moveaxis(sm, ax, 0); e = (a[1:] != a[:-1]) & (a[1:] >= 0) & (a[:-1] >= 0); j.append(np.abs(b[1:] - b[:-1])[e])
    j = np.concatenate(j); return dict(longueur_raccords=int(j.size), saut_moyen=round(float(j.mean()), 2), morceaux=int(sum(ndi.label(sel == k)[1] for k in range(K_))))
outs = {}
s0 = np.where(any_, best, -1); outs['1. actuel'] = (assemble(V, s0), s0)
s1 = select(obsA); outs['2. photo maitresse'] = (assemble(V, s1), s1)
Va, oa, info = align(V, obsA); s2 = select(oa); outs['3. + recalage'] = (assemble(Va, s2), s2)
mb = multiband(Va, oa, s2); mb[s2 < 0] = 0; outs['4. + raccords fondus'] = (mb, s2)
rep = dict(ordre=order_names, decalage_median_texels=info, variantes={t: stats(a, s) for t, (a, s) in outs.items()}); print(json.dumps(rep, indent=1))
dst = O + '9F-intrinsic-20261216/'; json.dump(rep, open(dst + f'{who}_coherence.json', 'w'), indent=1)
Image.fromarray(mb.astype(np.uint8)).save(dst + f'{who}_albedo_coherent.png')
im = Image.new('RGB', (4*560, 580), (30, 30, 30))
for i, (t, (a, s)) in enumerate(outs.items()):
    im.paste(Image.fromarray(a.astype(np.uint8)).crop((100, 60, 960, 960)).resize((560, 560)), (i*560, 20)); ImageDraw.Draw(im).text((i*560+6, 4), f'{who} - {t}', fill=(255, 255, 255))
im.save(out_jpg, quality=88)
