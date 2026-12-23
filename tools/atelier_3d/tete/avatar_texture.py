"""Variante de texture « avatar » : la peau de l'avatar photo, vue sous sept angles, reportee sur la texture de la tete (appele par textures_choix.py). worker.
Seul le detail plus petit que `large` mm vient de l'avatar ; yeux, sourcils, levres, bord du nez, cheveux et cou ne changent pas. Moins bon que la texture normale : l'avatar vient des memes photos, en plus flou."""
import sys, json, math; from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
import numpy as np, cv2
REG = dict(large=3.5, force=1., n=2048, cadre=.30, angles=[0, -25, 25, -50, 50, -72, 72])
def cuire(R, im, o):
    import gsplat_env, gsplat, torch, torch.nn.functional as F
    from plyfile import PlyData
    from scipy import ndimage as ndi
    from pli_paupiere import rasterise
    from peau_visage import zones
    from flame_outils import idx
    raw = next(R.glob('travail/9F-bake-uv-*')); pr = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))['principale']; X = np.load(raw / pr / 'cam_tete.npz')['Xc'].astype(np.float64); S = im.shape[0]
    e = PlyData.read(str(R / 'splats/avatar_photo.ply'))['vertex'].data; g = lambda *n: torch.from_numpy(np.stack([e[k] for k in n], 1).copy()).float().cuda()
    G = dict(P=g('x', 'y', 'z'), q=g('rot_0', 'rot_1', 'rot_2', 'rot_3'), s=g('scale_0', 'scale_1', 'scale_2').exp(), o=g('opacity').sigmoid()[:, 0], c=(g('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5).clamp(0, 1))
    # position et normale de chaque texel, dans la pose de la photo principale
    f, _, fid, bar = rasterise(1024); ok = fid >= 0; fn = np.cross(X[f[:, 1]] - X[f[:, 0]], X[f[:, 2]] - X[f[:, 0]]); N = np.zeros_like(X); [np.add.at(N, f[:, k], fn) for k in range(3)]; N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-12
    if N[idx('nose')].mean(0)[2] > 0: N = -N
    carte = lambda V: cv2.resize(ndi_bord(np.where(ok[..., None], (bar[..., None] * V[f[np.maximum(fid, 0)]]).sum(2), 0), ok), (S, S), interpolation=cv2.INTER_LINEAR); P, Nq = (torch.from_numpy(carte(V).astype(np.float32)).cuda() for V in (X, N)); plein = cv2.resize(ok.astype(np.uint8), (S, S), interpolation=cv2.INTER_NEAREST) > 0
    Z, lev = zones(raw, S); mm = S / 1024 * 2.2; ctr = X[idx('face')].mean(0) + [0, 0, .06]; n = o['n']; D, W = [], []
    old = np.log((im / 255.) ** 2.2 + .004).astype(np.float32); gris = lambda a, m: (lambda y: (np.clip((y - flou(y, m, 9 * mm)) / .5 + .5, 0, 1) * 255 * (m > 0)).astype(np.uint8))(a.mean(-1)); vu0 = plein & (im.sum(2) > 12)
    for y in o['angles']:
        q = math.radians(y); av = np.array([math.sin(q), 0, -math.cos(q)]); c = ctr + 1.2 * av; z = -av; x = np.cross([0, 1., 0], z); Rv = np.stack([x, np.cross(z, x), z]); V = np.eye(4); V[:3, :3] = Rv; V[:3, 3] = -Rv @ c; fo = n * 1.2 / o['cadre']; K = np.array([[fo, 0, n / 2], [0, fo, n / 2], [0, 0, 1]]); V, K = (torch.from_numpy(a.astype(np.float32)).cuda() for a in (V, K))
        r = gsplat.rasterization(G['P'], G['q'], G['s'], G['o'], G['c'], V[None], K[None], n, n, near_plane=.01, packed=False, render_mode='RGB+ED', rasterize_mode='antialiased'); a, al = r[0][0], r[1][0][..., 0]; Xc = P @ V[:3, :3].T + V[:3, 3]; g = torch.stack([(K[0, 0] * Xc[..., 0] / Xc[..., 2] + n / 2) / n * 2 - 1, (K[1, 1] * Xc[..., 1] / Xc[..., 2] + n / 2) / n * 2 - 1], -1)[None]
        t = lambda b: F.grid_sample(b.permute(2, 0, 1)[None], g, mode='bilinear', align_corners=False)[0].permute(1, 2, 0); col = t(a[..., :3] / al[..., None].clamp(min=.5)); zz = t(a[..., 3:])[..., 0]; d = F.normalize(torch.from_numpy(c.astype(np.float32)).cuda() - P, dim=-1); inc = (F.normalize(Nq, dim=-1) * d).sum(-1)
        w = ((inc - .35) / .4).clamp(0, 1) * (t(al[..., None])[..., 0] > .97) * ((.016 - (Xc[..., 2] - zz).abs()) / .006).clamp(0, 1); w = w.cpu().numpy() * vu0; l = torch.log(col.clamp(0, 1) ** 2.2 + .004).cpu().numpy()
        fl = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(gris(old, vu0.astype(np.float32)), gris(l, (w > .05).astype(np.float32)), None); mf = (w > .2).astype(np.float32); fl = np.dstack([flou(fl[..., k], mf, 6 * mm) for k in (0, 1)]); fl = fl.clip(-4 * mm, 4 * mm)      # meme point du visage dans les deux textures
        gy, gx = np.mgrid[:S, :S].astype(np.float32); l = cv2.remap(l, gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_CUBIC); w = cv2.remap(w.astype(np.float32), gx + fl[..., 0], gy + fl[..., 1], cv2.INTER_LINEAR); w = np.minimum(w, cv2.GaussianBlur(cv2.erode(w, np.ones((3, 3)), iterations=max(1, int(2 * mm))), (0, 0), 1.5 * mm) * 1.5)
        b = np.dstack([flou(l[..., k], (w > .02).astype(np.float32), o['large'] * mm) for k in range(3)]); D.append(l - b); W.append(w); print(f"  angle {y:+d} : {100 * (w > .3)[plein].mean():.0f} % de la texture, decalage median {np.median(np.linalg.norm(fl, axis=2)[w > .3]) / mm:.1f} mm", flush=True)
    W = np.stack(W); pr_ = W.copy(); pr_[0] *= 1.6; w = np.stack([cv2.GaussianBlur(x, (0, 0), 2 * mm) for x in (pr_ / np.maximum(pr_.max(0), 1e-6)) ** 8]) * (W > .02); w /= np.maximum(w.sum(0), 1e-6); H = (np.stack(D) * w[..., None]).sum(0); H = np.clip(H, -1., .5)
    # zone : peau vue, loin des yeux, sourcils, levres et ailes du nez
    nz = np.zeros(5023); nz[idx('nose')] = 1; aile = cv2.resize(ndi.gaussian_filter((np.abs((bar * nz[f[np.maximum(fid, 0)]]).sum(2) - .5) < .49).astype(np.float32) * ok, 3), (S, S)) * (np.abs(Z.P[..., 0]) > 8) * (Z.P[..., 1] < 0); so = (Z.b > 6) & (Z.b < 34) & (np.abs(Z.a) < 46) & (Z.d < 30)
    m = (W.max(0) > .35) & vu0 & (lev < .05) & (Z.d > 5) & ~so & (aile < .15) & ~Z.oeil; m = ndi.binary_opening(m, iterations=int(2 * mm)); bord = ndi.distance_transform_edt(m) / (5 * mm); M = np.clip(bord, 0, 1); M = (M * M * (3 - 2 * M) * o['force']).astype(np.float32)[..., None]
    base = np.dstack([flou(old[..., k], (vu0 & (lev < .05) & (Z.d > 4) & ~so).astype(np.float32), o['large'] * mm) for k in range(3)]); new = old * (1 - M) + (base + H) * M; r = np.clip(np.exp(new) - .004, 0, 1) ** (1 / 2.2) * 255; r[M[..., 0] == 0] = im[M[..., 0] == 0]; return r, float((M[..., 0] > .5)[plein].mean())


def flou(a, m, s):
    k = max(1, int(s / 4)); h, l = a.shape; p = (l // k, h // k); r = lambda b: cv2.GaussianBlur(cv2.resize(b.astype(np.float32), p, interpolation=cv2.INTER_AREA), (0, 0), s / k); return cv2.resize(r(a * m) / np.maximum(r(m), 1e-4), (l, h), interpolation=cv2.INTER_LINEAR)


def ndi_bord(a, ok):
    from scipy import ndimage as ndi
    i = ndi.distance_transform_edt(~ok, return_distances=False, return_indices=True); return a[tuple(i)].astype(np.float32)
