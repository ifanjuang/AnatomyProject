"""Albedo+grain, normale et specular en UV FLAME avec UN SEUL decoupage multi-vues : photo maitresse choisie automatiquement, completion par ordre de score, raccords multi-bandes.
Score par vue = couverture bien vue x (part visible du contour des yeux)^2 x exp(-etendue de l'ombrage). Heuristique reglee sur les sujets 1 et 2 seulement.
usage : atlas_final.py <personne> <nom=cam,...> <sortie.jpg>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys
out_jpg = sys.argv[3]; argv0 = list(sys.argv)
def load(path, start=None, end=None):
    s = open((_ch.CODE + '/scripts/') + path, encoding='utf-8').read(); a = s.index(start) if start else 0; return s[a:s.index(end) if end else len(s)]
exec(load('albedo_detail.py', end="res = {'photos calees"))
any_ = cnt > 0; V = with_detail(3., .75, 1.15)
gy, gx = np.mgrid[:S, :S]; eyes = (((gx - 392)**2 + (gy - 400)**2 < 85**2) | ((gx - 625)**2 + (gy - 400)**2 < 85**2)) & any_
scores = {}
for k, n in enumerate(names):
    m = obsA[k]; Yr = ((raw[k] / 255.) ** 2.2) @ np.array([.2126, .7152, .0722]); Ya = ((intr[k] / 255.) ** 2.2) @ np.array([.2126, .7152, .0722])
    sh_ = lowpass(np.log(np.maximum(Yr, 2e-3)) - np.log(np.maximum(Ya, 2e-3)), m, 6.)[m]
    c_ = float((m & (inc[k] > .35)).sum() / any_.sum()); e_ = float((m & eyes).sum() / eyes.sum()); o_ = float(np.subtract(*np.quantile(sh_, [.95, .05])))
    scores[n] = dict(couverture=round(c_, 3), yeux=round(e_, 3), ombrage=round(o_, 2), score=round(c_ * e_**2 * float(np.exp(-o_)), 4))
order = sorted(range(K_), key=lambda k: -scores[names[k]]['score']); order_names = [names[k] for k in order]
usable = [k for k in range(K_) if scores[names[k]]['score'] > 0] or list(range(K_)); D_ = dis(intr)
def _d(a, b): return D_.get(f'{names[min(a, b)]}-{names[max(a, b)]}') or 255.
ref = min(usable, key=lambda k: np.mean([_d(k, j) for j in usable if j != k] or [0.]))
import os as _o
if _o.environ.get('REF'): ref = names.index(_o.environ['REF'])
print(who, 'reference couleur', names[ref]); base = harmonize(intr); baseL = (base / 255.) ** 2.2; Yi = baseL @ np.array([.2126, .7152, .0722]); V = with_detail(3., .75, 1.15) if _o.environ.get('TETE_GRAIN', '1') == '1' else base.copy()   # couleur calee sur la vue utilisable dont l'albedo s'accorde le mieux avec les autres
exec(load('coherence_fix.py', start='def select(obs):', end='def align(R, obs):'))
exec(load('coherence_fix.py', start='def multiband(', end='def stats(img, sel):'))
exec(load('coherence_fix.py', start='def stats(img, sel):', end='outs = {}'))
sel = select(obsA)
# normale et specular par vue (meme calcul que maps_uv.py), puis meme decoupage
ms = load('maps_uv.py', end='o = best >= 0')
ms = ms.replace("NM = np.zeros((S, S, 3)); SP = np.zeros((S, S)); best = np.full((S, S), -1.)", "NMk = np.zeros((len(spec_), S, S, 3)); SPk = np.zeros((len(spec_), S, S))")
ms = ms.replace("for n, cam in spec_:", "for kk, (n, cam) in enumerate(spec_):")
ms = ms.replace("    inc = d['incidence'][yy, xx]; take = inc > best[yy, xx]; y_, x_ = yy[take], xx[take]; best[y_, x_] = inc[take]\n    SP[y_, x_] = sv[take]; NM[y_, x_] = np.where(vok[take, None], tn[take], [0, 0, 1])", "    SPk[kk, yy, xx] = sv; NMk[kk, yy, xx] = np.where(vok[:, None], tn, [0, 0, 1])")
ns = {'__file__': __file__}; sys.argv = argv0; exec(ms, ns); NMk, SPk = ns['NMk'], ns['SPk']
m0 = order[0]
for k in range(K_):                                   # niveau de specular cale sur la maitresse, gain global par vue
    ov = obsA[k] & obsA[m0]
    if k != m0 and ov.sum() > 2000: SPk[k] *= np.clip(np.median(SPk[m0][ov]) / max(np.median(SPk[k][ov]), 1.), .5, 2.)
o = sel >= 0
alb = multiband(V, obsA, sel); alb[~o] = 0
nrm_ = multiband((NMk * .5 + .5) * 255, obsA, sel) / 255 * 2 - 1; nrm_ /= np.maximum(np.linalg.norm(nrm_, axis=-1, keepdims=True), 1e-6); nimg = ((nrm_ * .5 + .5) * 255).round(); nimg[~o] = (128, 128, 255)
spe = multiband(np.repeat(SPk[..., None], 3, -1), obsA, sel)[..., 0]; spe[~o] = 0
dst = O + f'9F-maps-20261216/{who}/'; import os; os.makedirs(dst, exist_ok=True)
for t, a in (('albedo', alb), ('normal', nimg), ('specular', spe)): Image.fromarray(a.clip(0, 255).astype(np.uint8)).save(dst + t + '.png')
Image.fromarray((sel + 1).astype(np.uint8)).save(dst + 'source_vue.png')
s0 = np.where(any_, best, -1); OLD = O + '9F-intrinsic-20261216/'
old = {t: np.array(Image.open(OLD + f'{who}_{f_}.png').convert('RGB')).astype(float) for t, f_ in (('albedo', 'albedo_grain'), ('normal', 'normal'), ('specular', 'specular'))}
new = {'albedo': alb, 'normal': nimg, 'specular': np.repeat(spe[..., None], 3, -1)}
rep = dict(scores=scores, ordre=order_names, raccords={t: dict(avant=stats(old[t], s0), apres=stats(new[t], sel)) for t in new},
           drapeaux=dict(metric_validated=False, independent_view_validated=False, geometry_published=False, F_ready=False))
json.dump(rep, open(dst + 'rapport.json', 'w'), indent=1); print(who, json.dumps(rep))
im = Image.new('RGB', (3*520, 2*540), (30, 30, 30))
for r, (lab_, D) in enumerate((('avant', old), ('apres', new))):
    for i, t in enumerate(new):
        a = D[t].copy()
        if t == 'specular': a = a * (255 / max(np.quantile(a[..., 0][o], .995), 1))
        im.paste(Image.fromarray(a.clip(0, 255).astype(np.uint8)).crop((100, 60, 960, 960)).resize((520, 520)), (i*520, r*540 + 20)); ImageDraw.Draw(im).text((i*520+6, r*540+4), f'{who} - {t} - {lab_}', fill=(255, 255, 255))
im.save(out_jpg, quality=88)
