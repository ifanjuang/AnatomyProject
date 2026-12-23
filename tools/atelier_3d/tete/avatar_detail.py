"""Avatar photo, etape 2 : rend a l'avatar FlexAvatar (512 px) le detail des vraies photos. Chaque gaussienne du visage est decoupee en petites, puis la photo est
projetee dessus : la principale d'abord, recalee sur la forme ; les autres completent les cotes et n'apportent que du detail, sans leur teinte. Lumiere, cheveux et zones non vues restent ceux de FlexAvatar.
usage : avatar_detail.py <dossier tete> <cote max en px> [dossier des photos agrandies]   ecrit splats/avatar_photo.ply (repere camera de la photo principale) et travail/avatar/controle.json (worker)"""
import sys, math, time, json; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gsplat_env, gsplat; from calage_rayons import ecrire_ply
import numpy as np, torch, torch.nn.functional as F, cv2; from pathlib import Path; from PIL import Image; from gsplat import rasterization; from scipy.spatial.transform import Rotation
RT = Path(sys.argv[1]); O = RT / 'travail' / 'avatar'; NM = int(sys.argv[2]); SR = Path(sys.argv[3]) if len(sys.argv) > 3 else None; CR = {}; D = torch.load(O / 'vues.pt', weights_only=False); R = Path(D['raw']); V = D['vues']; t0 = time.time(); C0 = .28209479177387814
def rot(q): q = F.normalize(q, dim=-1); w, x, y, z = q.unbind(-1); return torch.stack([1-2*(y*y+z*z), 2*(x*y-w*z), 2*(x*z+w*y), 2*(x*y+w*z), 1-2*(x*x+z*z), 2*(y*z-w*x), 2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y)], -1).reshape(-1, 3, 3)
def flou(x, s):      # x : (C, H, W), flou gaussien calcule en petit
    k = max(1, int(s / 4)); y = F.avg_pool2d(x[None], k, ceil_mode=True, count_include_pad=False); s_ = s / k; r = int(3 * s_); g = torch.exp(-torch.arange(-r, r + 1).cuda() ** 2 / (2 * s_ ** 2)); g = (g / g.sum())[None, None]; c = y.shape[1]
    y = F.conv2d(F.pad(y, (r, r, 0, 0), 'replicate'), g[:, :, None].expand(c, 1, 1, -1), groups=c); y = F.conv2d(F.pad(y, (0, 0, r, r), 'replicate'), g[..., None].expand(c, 1, -1, 1), groups=c); return F.interpolate(y, x.shape[1:], mode='bilinear')[0]
for v in V:
    for k in 'PqsofTK': v[k] = v[k].float().cuda()
    v['R'] = rot(v['q']); v['c'] = v['f'][:, 0] * C0 + .5
    d = np.load(R / v['cle'] / 'sapiens_raw_0.npz'); im = d['rgb'].astype(np.float32) / 255; al = d['alpha'].astype(np.float32); pe = cv2.morphologyEx(np.isin(d['seg'], [2, 3, 24, 25, 26, 27, 28]).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)).astype(np.float32); W = np.asarray(v['W']).copy(); nat = 512 / W[0, 0]
    if SR and (SR / f"{v['cle']}.png").exists(): im = np.asarray(Image.open(SR / f"{v['cle']}.png").convert('RGB'), np.float32) / 255; z = im.shape[1] / al.shape[1]; al = cv2.resize(al, im.shape[1::-1], interpolation=cv2.INTER_CUBIC).clip(0, 1); pe = cv2.resize(pe, im.shape[1::-1]); W[0, 0] /= z; W[1, 1] /= z; nat *= z
    n = int(min(NM, max(512, nat)) // 16 * 16); W *= n / 512; e = W[0, 0]; im = im * al[..., None] + 1 - al[..., None]; g = lambda a, b: cv2.warpAffine(cv2.GaussianBlur(a, (0, 0), (1 / e - 1) * .5) if e < .9 else a, W, (n, n), flags=cv2.INTER_CUBIC, borderValue=b)
    v['n'] = n; v['im'] = torch.from_numpy(g(im, (1, 1, 1)).clip(0, 1)).permute(2, 0, 1).cuda(); v['al'] = torch.from_numpy(g(al, 0).clip(0, 1))[None].cuda(); p_ = torch.from_numpy(g(pe, 0).clip(0, 1))[None].cuda(); r__ = max(1, n // 200); v['pe'] = flou(-F.max_pool2d(-p_[None], 2 * r__ + 1, 1, r__)[0], n * 1.5 / 300).clamp(0, 1); v['Kn'] = v['K'].clone(); v['Kn'][:2] *= n; print(v['cle'], 'definition utile', round(nat), 'px, cible', n, flush=True)
blanc = torch.ones(1, 3).cuda()
def rendu(P, q, s, o, c, T, K, n, mode='RGB', bg=blanc): return rasterization(P, q, s, o, c, T[None], K[None], n, n, near_plane=.01, packed=False, render_mode=mode, backgrounds=bg if mode == 'RGB' else None, rasterize_mode='antialiased')
B = V[0]; G = len(B['P']); base = lambda v, T, K, n: rendu(v['P'], v['q'], v['s'], v['o'][:, 0], v['c'], T, K, n)[0][0].permute(2, 0, 1); ctr = B['P'].mean(0)
def score(v, P, q, s, o, c):      # de face, non cachee, dans la personne
    n = v['n']; nr = rot(q)[torch.arange(len(P)), :, s.argmin(1)]; nr = nr * torch.sign((nr * (P - ctr)).sum(1, True)); d = F.normalize(-v['T'][:3, :3].T @ v['T'][:3, 3] - P, dim=1); X = P @ v['T'][:3, :3].T + v['T'][:3, 3]
    z = rendu(P, q, s, o, c, v['T'], v['Kn'], n, 'ED')[0][0, ..., 0]; x = X @ v['Kn'].T; x = x[:, :2] / x[:, 2:]; g = (2 * x / n - 1)[None, None]; sm = lambda im: F.grid_sample(im[None], g, align_corners=False, padding_mode='border')[0, :, 0].T
    dd = X[:, 2] - sm(z[None])[:, 0]; vis = ((.012 - dd) / .006).clamp(0, 1) * (g.abs().amax(-1)[0, 0] < .99); al = -F.max_pool2d(-v['al'][None], 2 * max(1, n // 300) + 1, 1, max(1, n // 300))[0]; fc = (nr * d).sum(1).clamp(0); M = rendu(P, q, s, o, torch.stack([fc, fc * 0 + 1, fc * 0], 1), v['T'], v['Kn'], n, bg=torch.zeros(1, 3).cuda())[0][0].permute(2, 0, 1); fc = sm(flou(M[:1], n * 6 / 300) / flou(M[1:2], n * 6 / 300).clamp(min=.05))[:, 0]      # orientation lissee : celle d'une gaussienne seule est trop bruitee
    return fc * vis * ((sm(al)[:, 0] - .8) / .2).clamp(0, 1), sm
with torch.no_grad():
    s0 = [score(v, v['P'], v['q'], v['s'], v['o'][:, 0], v['c']) for v in V]; s0 = [a * b(v['pe'])[:, 0].sqrt() for (a, b), v in zip(s0, V)]; vu = torch.stack(s0).amax(0) > .1; s = torch.stack([v['s'] for v in V]).amax(0); h = 1.5 * min(300 / v['n'] for v in V) / 1000; mince = s.argmin(1)
    oc = torch.stack([v['o'][:, 0] for v in V]).amax(0); fin = torch.where(oc > .3, 1., 2.)[:, None]      # les gaussiennes presque transparentes n'ont pas besoin d'etre finement decoupees
    while True:
        nb = (3.6 * s / (h * fin)).ceil().clamp(1, 24); nb[torch.arange(G), mince] = 1; nb[~vu] = 1
        if nb.prod(1).sum() < 4e6: break
        h *= 1.06
    tot = nb.prod(1).long(); par = torch.repeat_interleave(torch.arange(G).cuda(), tot); deb = torch.cumsum(tot, 0) - tot; r_ = torch.arange(len(par)).cuda() - deb[par]; N3 = nb[par].long()
    idx = torch.stack([r_ % N3[:, 0], (r_ // N3[:, 0]) % N3[:, 1], r_ // (N3[:, 0] * N3[:, 1])], 1); pas_ = torch.where(N3 > 1, 3.6 / N3, 0.); u = torch.where(N3 > 1, (idx + .5) * pas_ - 1.8, 0.); ks = torch.where(N3 > 1, .62 * pas_, 1.); g_ = V[0]['o'][par, 0] * torch.exp(-(u ** 2).sum(1) / 2) > .03; par, u, ks, N3 = par[g_], u[g_], ks[g_], N3[g_]; env = torch.exp(-(u ** 2).sum(1) / 2); rec = torch.where(N3 > 1, .62 * math.sqrt(2 * math.pi), 1.).prod(1); print(f'{G} gaussiennes -> {len(par)}, ecart {h*1000:.2f} mm', flush=True)
    print('gardees', len(par)); dc = torch.zeros(len(par), 3).cuda(); pris = torch.zeros(len(par), 1).cuda()
def petites(v, dc): return v['P'][par] + (v['R'][par] @ (v['s'][par] * u)[..., None])[..., 0], v['q'][par], v['s'][par] * ks, 1 - (1 - (v['o'][par, 0] * env).clamp(0, .995)) ** (1 / rec), (v['c'][par] + dc).clamp(0, 1)      # bornee : les lecteurs de splats coupent ce qui depasse, le visage y prenait des taches roses et vertes
rr = lambda v, dc: rendu(*petites(v, dc), v['T'], v['Kn'], v['n'])[0][0].permute(2, 0, 1)
ordre = [0] + sorted(range(1, len(V)), key=lambda i: -float(s0[i].sum()))
with torch.no_grad():
    for t_, i in enumerate(ordre):
        v = V[i]; n = v['n']; x0 = rr(v, dc); a0 = v['al']; sg = n * (8 if t_ else 20) / 300; m = flou(a0, sg).clamp(min=.02); f = lambda y, s_=sg: flou(y * a0, s_) / flou(a0, s_).clamp(min=.02); gain = ((f(x0) + .02) / (f(v['im']) + .02)).clamp(.4, 2.5); c = (v['im'] * (1 - a0) + v['im'] * gain * a0).clamp(0, 1); v['x0'] = base(v, v['T'], v['Kn'], n)
        # photo recalee sur la forme de FlexAvatar (quelques pixels) : sans cela le bord du nez ou du sourcil tombe a cote et se dedouble des qu'on tourne
        gr = lambda y: (y.mean(0).clamp(0, 1).cpu().numpy() * 255).astype(np.uint8); dis = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); fl = cv2.GaussianBlur(dis.calc(gr(x0), gr(c), None), (0, 0), n / 60); gy, gx = np.mgrid[:n, :n].astype(np.float32); w_ = lambda y: torch.from_numpy(cv2.remap(y.permute(1, 2, 0).cpu().numpy(), gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_CUBIC)).cuda().reshape(n, n, -1).permute(2, 0, 1)
        c = w_(c).clamp(0, 1); pe = w_(v['pe']).clamp(0, 1); print('  decalage photo / forme : median %.1f mm' % (np.median(np.linalg.norm(fl, axis=2)[pe[0].cpu().numpy() > .5]) * 300 / n)); conf = torch.ones(1, n, n).cuda()
        if t_:      # autres photos : ecartees la ou elles montrent autre chose (coiffure, ombre, main)
            e = (f(c, n * 3 / 300) - f(x0, n * 3 / 300)).abs().amax(0, keepdim=True); conf = torch.exp(-(e / .07) ** 2) * torch.exp(-(torch.from_numpy(np.linalg.norm(fl, axis=2)).cuda()[None] / (n * 5 / 300)) ** 2); conf = flou(conf, n * 5 / 300); conf = ((conf - .3) / .5).clamp(0, 1)
        conf = conf * pe
        v['conf'] = conf; q = petites(v, dc); sc, sm = score(v, *q); w = (((sc - .25) / .25).clamp(0, 1) * sm(conf)[:, 0])[:, None] * (1 - pris) ** 2; 
        for _ in range(4):      # la projection est repetee : chaque passage rend le detail que le melange des gaussiennes a adouci
            e = (c - rr(v, dc)).clamp(-.5, .5); dc += w * sm(e.mean(0, keepdim=True).expand_as(e) if t_ else e) * (1. if _ == 0 else .7); dc = (B['c'][par] + dc).clamp(0, 1) - B['c'][par]
        pris = torch.maximum(pris, (pris + w * .999).clamp(0, 1)); 
        x = rr(v, dc); mk = (conf > .5) & (a0 > .95); ps = lambda a: -10 * math.log10((((a - c) ** 2).mean(0, keepdim=True)[mk]).mean()); print(v['cle'], 'part utile %.0f %%, PSNR sur la personne : avant %.2f, apres %.2f' % (100 * float((mk & (conf > .5)).sum() / (a0 > .95).sum()), ps(v['x0']), ps(x)), flush=True); CR[v['cle']] = dict(px=n, part=round(float(mk.sum() / (a0 > .95).sum()), 3), psnr=[round(ps(v['x0']), 2), round(ps(x), 2)])
with torch.no_grad():
    P, q, s_, a, c = petites(B, dc); k = a > .02; T = B['T']; X = P[k] @ T[:3, :3].T + T[:3, 3]; Q = torch.from_numpy(Rotation.from_matrix((T[:3, :3] @ rot(q[k])).double().cpu().numpy()).as_quat()[:, [3, 0, 1, 2]])
    (RT / 'splats').mkdir(exist_ok=True); ecrire_ply(RT / 'splats' / 'avatar_photo.ply', X.cpu().numpy(), c[k].cpu().numpy(), a[k].cpu().numpy(), s_[k].cpu().numpy(), Q.numpy())
    json.dump(dict(splats=int(k.sum()), agrandi=bool(SR), vues=CR), open(O / 'controle.json', 'w'), indent=1); print('splats', int(k.sum()), f'{time.time()-t0:.0f} s')
