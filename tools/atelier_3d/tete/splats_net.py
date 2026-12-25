"""Nuage plus defini : vu sous plusieurs angles, chaque vue agrandie par ComfyUI (local), puis le nuage decoupe plus fin et recolore pour redonner ces vues. worker, -I.
usage : splats_net.py <entree.ply> <sortie.ply> [options json]      options : {"modele": "seedvr2", "cote": 1536, "pas": 500, "visage": true}
Le detail ajoute est devine. La forme ne bouge pas : seules les couleurs, l'opacite et un peu les tailles changent. Toutes les vues viennent du meme nuage : elles ne se contredisent presque pas."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)))
import json, math, sys, time
from pathlib import Path
import numpy as np
LARGE, LOIN = .44, 2.0                                                   # m : largeur vue, recul des cameras


def cameras(C, n):
    """12 vues autour de C (repere camera : y en bas, z vers l'avant de la photo) : matrices monde -> camera et K"""
    L = [(a, 0) for a in (0, 35, -35, 70, -70, 108, -108, 145, -145, 180)] + [(0, 45), (180, 45)]; E = []
    for a, b in L:
        r, t = math.radians(a), math.radians(b); Q = np.array([[1, 0, 0], [0, math.cos(t), -math.sin(t)], [0, math.sin(t), math.cos(t)]]) @ np.array([[math.cos(r), 0, math.sin(r)], [0, 1, 0], [-math.sin(r), 0, math.cos(r)]])
        M = np.eye(4); M[:3, :3] = Q; M[:3, 3] = np.array([0, 0, LOIN]) - Q @ C; E.append(M)
    f = n * LOIN / LARGE; return np.stack(E).astype(np.float32), np.array([[f, 0, n / 2], [0, f, n / 2], [0, 0, 1]], np.float32)


def decoupe(N, pas, kmax=3, total=3_000_000):
    """chaque gaussienne plus large que `pas` (m) devient k x k plus petites, dans son plan"""
    from scipy.spatial.transform import Rotation
    n = len(N['P']); o = np.argsort(N['s'], 1); i = np.arange(n); a, b = o[:, 2], o[:, 1]
    while True:
        ka, kb = (np.where(N['o'] > .03, np.clip(np.ceil(1.6 * N['s'][i, x] / pas), 1, kmax), 1).astype(int) for x in (a, b))
        if (ka * kb).sum() <= total: break
        pas *= 1.15
    m = ka * kb; p = np.repeat(i, m); r = np.arange(len(p)) - np.repeat(np.cumsum(m) - m, m); u, v = r % ka[p], r // ka[p]; R = Rotation.from_quat(N['q'][:, [1, 2, 3, 0]]).as_matrix(); S = N['s'][p].copy(); j = np.arange(len(p)); P = N['P'][p].copy()
    for x, k, w in ((a, ka, u), (b, kb, v)): t = np.where(k[p] > 1, ((w + .5) / k[p] * 2 - 1) * 1.5, 0); P += (t * N['s'][p, x[p]])[:, None] * R[p, :, x[p]]; S[j, x[p]] *= np.where(k[p] > 1, 1.9 / k[p], 1)
    return {'P': P, 's': S, 'c': N['c'][p], 'o': N['o'][p], 'q': N['q'][p]}


def principal(entree, sortie, o):
    o = {'modele': 'seedvr2', 'cote': 1536, 'pas': 500, **o}; t0 = time.time()
    from splats_fusion import lit; from calage_rayons import ecrire_ply; import comfy_local; from PIL import Image
    import gsplat_env, torch, torch.nn.functional as F
    from gsplat import rasterization
    N = lit(entree); k = (N['o'] > .3); C = (np.quantile(N['P'][k], .1, 0) + np.quantile(N['P'][k], .9, 0)) / 2; n = int(o['cote']); t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda()
    # la tete seulement : le milieu du haut du nuage, a la hauteur des yeux
    haut = np.quantile(N['P'][k, 1], .01); T_ = N['P'][k & (N['P'][:, 1] < haut + .22)]; C = np.array([np.median(T_[:, 0]), haut + .17, (np.quantile(T_[:, 2], .02) + np.quantile(T_[:, 2], .98)) / 2]); E, K = cameras(C, n); gris = torch.full((1, 3), .5).cuda()
    def vue(G, e, n_, K_): return rasterization(G['P'], G['q'], G['s'], G['o'], G['c'], t(e)[None], t(K_)[None], n_, n_, near_plane=.01, packed=False, backgrounds=gris, rasterize_mode='antialiased')[0][0]
    G = {x: t(N[x]) for x in 'Pqsoc'}; f = n / 768; K2 = K.copy(); K2[:2] /= f; V = []
    with torch.no_grad(): V = [Image.fromarray((vue(G, e, 768, K2).clamp(0, 1) * 255).byte().cpu().numpy()) for e in E]
    del G; torch.cuda.empty_cache(); print(f'{len(V)} vues de 768 px, agrandies à {n} px par ComfyUI ({comfy_local.MODELES[o["modele"]][0]})', flush=True); H = []
    with comfy_local.Comfy(o["modele"]) as c:
        for i, im in enumerate(V): H.append(c.agrandit(im, o['modele'], f, n)); print(f'  vue {i + 1}/{len(V)}, {time.time() - t0:.0f} s', flush=True)
    D = decoupe(N, LARGE / n * 1.2); print(f"{len(N['P'])} points -> {len(D['P'])}", flush=True); B = [torch.from_numpy(np.asarray(h)).cuda().float() / 255 for h in H]
    G = {x: t(D[x]) for x in 'Pqs'}; c0 = t(D['c']).clamp(.004, .996); lo = torch.logit(t(D['o']).clamp(1e-3, .995)).requires_grad_(); lc = torch.logit(c0).requires_grad_(); ls = torch.zeros(len(D['P']), 1).cuda().requires_grad_()
    op = torch.optim.Adam([{'params': [lc], 'lr': .03}, {'params': [lo], 'lr': .01}, {'params': [ls], 'lr': .003}]); g = np.random.default_rng(0); nb = int(o['pas']); d = lambda a: (a[1:] - a[:-1], a[:, 1:] - a[:, :-1]); P0 = []
    for i in range(nb):
        j = int(g.integers(len(E))); x = vue({**G, 's': G['s'] * torch.exp(ls.clamp(-.7, .4)), 'o': torch.sigmoid(lo), 'c': torch.sigmoid(lc)}, E[j], n, K); y = B[j]
        l = (x - y).abs().mean() + .5 * sum((a - b).abs().mean() for a, b in zip(d(x), d(y))) + .002 * (torch.sigmoid(lc) - c0).abs().mean(); op.zero_grad(); l.backward(); op.step(); P0.append(float((x - y).abs().mean()))
        for q in op.param_groups: q['lr'] *= .1 ** (1 / nb)
    with torch.no_grad(): r = {'c': torch.sigmoid(lc), 'o': torch.sigmoid(lo), 's': G['s'] * torch.exp(ls.clamp(-.7, .4))}; k = (r['o'] > .008).cpu().numpy(); r = {x: v.double().cpu().numpy()[k] for x, v in r.items()}
    ecrire_ply(sortie, D['P'][k], r['c'], r['o'], r['s'], D['q'][k]); print(f'OK nuage net : {int(k.sum())} points, écart aux vues {np.mean(P0[:12]) * 255:.1f} -> {np.mean(P0[-12:]) * 255:.1f} sur 255, {time.time() - t0:.0f} s')


if __name__ == '__main__':
    try: principal(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]) if len(sys.argv) > 3 else {})
    except ValueError as e: sys.exit(str(e))
