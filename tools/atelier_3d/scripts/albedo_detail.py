"""Albedo Intrinsic + calage, puis reinjection du detail de luminance des photos (rapport Y / Y lisse, par vue, memes texels). Couleur = Intrinsic.
usage : albedo_detail.py <personne> <nom=cam.npz,...> <sortie.jpg>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); import chemins as _ch; RAC = _ch.RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys
who = sys.argv[1]; O = __import__('os').environ.get('TETE_OUT', (RAC + '/TESTS/Outputs/')); RAW = O + f'9F-bake-uv-{who}-multi-20261216/'; INT = O + f'9F-intrinsic-20261216/{who}-bake/'
jpg = sys.argv[3]; sys.argv = [sys.argv[0], RAW, sys.argv[2], jpg]
src = open((_ch.CODE + '/scripts/albedo_multi.py'), encoding='utf-8').read(); exec(src[:src.index("outs = {'brute'")])
intr = np.stack([np.array(Image.open(INT + f'{n}/v5_atlas_H_auto.png').convert('RGB')).astype(float) for n in names])
for k, n in enumerate(names): assert np.array_equal(np.load(INT + f'{n}/v5_bake_H_auto.npz')['provenance'] == 1, obsA[k]), n
base = harmonize(intr); baseL = (base / 255.) ** 2.2
Y = ((raw / 255.) ** 2.2) @ np.array([.2126, .7152, .0722]); Yi = baseL @ np.array([.2126, .7152, .0722])
def lowpass(x, m, s): return ndi.gaussian_filter(np.where(m, x, 0.), s) / np.maximum(ndi.gaussian_filter(m.astype(float), s), 1e-6)
def with_detail(sig, lo, hi):
    out = np.zeros_like(base)
    for k in range(K_):
        m = obsA[k]; ly = np.log(np.maximum(Y[k], 2e-3)); li = np.log(np.maximum(Yi[k], 2e-3))
        dy = ly - lowpass(ly, m, sig); di = li - lowpass(li, m, sig)
        d = np.clip(dy, np.log(lo), np.log(hi)) - di          # remplace le detail d'Intrinsic par celui de la photo ; bornes = ni reflets ni ombres dures
        edge = np.clip(ndi.distance_transform_edt(m) / 6., 0, 1)   # pas de halo au bord de la zone observee
        out[k] = 255 * np.clip(baseL[k] * np.exp(d * edge)[..., None], 0, 1) ** (1 / 2.2)
    out[~obsA] = 0; return out
res = {'photos calees (avant Intrinsic)': harmonize(raw), 'Intrinsic seul': base, 'Intrinsic + grain': with_detail(3., .75, 1.15), 'Intrinsic + grain + sourcils': with_detail(12., .5, 1.15)}
keys = ['calage', 'intrinsic', 'grain', 'grain_sourcils']; dst = O + '9F-intrinsic-20261216/'
rep = dict(vues=names, reference=names[ref], ecart_entre_vues={t: dis(v) for t, v in res.items()}); json.dump(rep, open(dst + f'{who}_detail.json', 'w'), indent=1); print(json.dumps(rep, indent=1))
im = Image.new('RGB', (4*560, 580 + 420), (30, 30, 30))
for i, (t, v) in enumerate(res.items()):
    a = fuse(v); Image.fromarray(a).save(dst + f'{who}_albedo_{keys[i]}.png')
    im.paste(Image.fromarray(a).crop((100, 60, 960, 960)).resize((560, 560)), (i*560, 20)); ImageDraw.Draw(im).text((i*560+6, 4), f'{who} - {t}', fill=(255, 255, 255))
    obs_any = cnt > 0; ys, xs = np.where(obs_any[100:, 200:850]); cy, cx = int(100 + np.quantile(ys, .34)), int(200 + np.quantile(xs, .68))
    im.paste(Image.fromarray(a).crop((cx-150, cy-110, cx+130, cy+100)).resize((560, 420), Image.BICUBIC), (i*560, 580))
im.save(jpg, quality=88)
