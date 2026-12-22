"""SAFE-Hair en local avec nos reglages de couleur (venv de SAFE-Hair, lance depuis son dossier). Memes arguments que safe_hair.infer_wild.
Les racines foncees ou les pointes claires sont gardees (l'original les ramene vers une seule couleur) ; le masque des cheveux est ecrit a cote (<nom>_masque.png)."""
import sys, cv2, torch, numpy as np
sys.path.insert(0, '.')
import safe_hair.infer_wild as iw
der = {}; est0, exp0 = iw.estimate_hair_colors, iw.export_asset
def arriere(P, r):
    """meches jamais vues : couleur mediane des meches vues a la meme hauteur, plus une petite variation par meche ; fondu avec la part vue"""
    vu = r['visible']; C = r['colors']; s = vu > max(.02, float(vu.quantile(.85)) * .5)
    if int(s.sum()) < 200: return r
    y, c = P[s][..., 1].reshape(-1), C[s].reshape(-1, 3); q = torch.quantile(y[torch.randperm(len(y), device=y.device)[:200000]], torch.linspace(.01, .99, 25, device=y.device)); m = torch.stack([c[(y >= a) & (y <= b)].median(0).values for a, b in zip(q[:-1], q[1:])])
    for _ in range(3): m = torch.cat([m[:1], (m[:-2] + 2 * m[1:-1] + m[2:]) / 4, m[-1:]])
    h = (q[:-1] + q[1:]) / 2; Y = P[..., 1].contiguous(); i = torch.searchsorted(h, Y).clamp(1, len(h) - 1); t = ((Y - h[i - 1]) / (h[i] - h[i - 1]).clamp_min(1e-3)).clamp(0, 1)[..., None]; g = torch.Generator(device=P.device).manual_seed(0)
    prof = (m[i - 1] * (1 - t) + m[i] * t) * (.13 * torch.randn(len(P), 1, 1, device=P.device, generator=g)).exp(); w = (vu / .15).clamp(0, 1)[:, None, None]; r['colors'] = C * w + prof * (1 - w); return r
def est(*a, hair_mask=None, **k): der['m'] = hair_mask; return arriere(a[0], est0(*a, hair_mask=hair_mask, erode=4, chroma_tol=.95, lum_tol=2.2, variation=.95, smooth=9, **k))
def exp(prefix, *a, **k): cv2.imwrite(prefix + '_masque.png', der['m'].cpu().numpy().astype(np.uint8) * 255); return exp0(prefix, *a, **k)
iw.estimate_hair_colors, iw.export_asset = est, exp
iw.main()
