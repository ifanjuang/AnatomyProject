"""Peau commune : la peau du visage refaite d'apres toutes les photos a la fois, lumiere de chaque photo retiree (ajuste_commun.py). venv-p3d.
usage : peau_commune.py <RAW> <reglages.json | dossier tete> <albedo.png> <sortie.png> [options json]
Grandes couleurs = accord des photos ; grain = la photo la mieux placee en chaque point (pas de trait double). Ni yeux, ni cheveux, ni oreilles, ni cou : ils gardent l'ancienne texture, ramenee a la nouvelle teinte.
Sort sans rien ecrire (code 3) s'il y a moins de `photos_min` photos : avec 3 photos cette peau est moins bonne que l'ancienne."""
import sys, json, time, numpy as np, cv2, torch
from pathlib import Path
from scipy import ndimage as ndi
sys.path.insert(0, str(Path(__file__).parent)); import ajuste_commun as ac, nvdiffrast.torch as dr
from flame_outils import idx, F
OPT = dict(photos_min=4, forme=False, grain=9., bord=16., photo=2048, marge=.02, principale=3., yeux_seule=True)
t32, dv = ac.t32, ac.dv; ga = lambda x: np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 1e-9, None) ** (1 / 2.4) - .055)


def flou(a, w, s):
    """flou gaussien qui ignore les points sans donnee"""
    n = cv2.GaussianBlur(w.astype(np.float32), (0, 0), s); return cv2.GaussianBlur((a * w[..., None]).astype(np.float32), (0, 0), s) / np.maximum(n, 1e-6)[..., None], n


def etendre(a, w):
    """prolonge a (connu la ou w = 1) en douceur vers le reste"""
    if min(w.shape) <= 4: return np.broadcast_to((a * w[..., None]).sum((0, 1)) / max(w.sum(), 1e-6), a.shape).astype(np.float32)
    h, l = w.shape; w2 = cv2.resize(w, (l // 2, h // 2), interpolation=cv2.INTER_AREA); a2 = cv2.resize((a * w[..., None]).astype(np.float32), (l // 2, h // 2), interpolation=cv2.INTER_AREA) / np.maximum(w2, 1e-6)[..., None]
    b = cv2.resize(etendre(a2, np.minimum(1, w2 * 2)), (l, h), interpolation=cv2.INTER_LINEAR); return a * w[..., None] + b * (1 - w[..., None])


def fusion(raw, rg, S, o, c, D):
    """(peau log S x S x 3, confiance S x S)"""
    raw = Path(raw); k = S / 1024; tu = torch.cat([c.uv * 2 - 1, torch.zeros_like(c.uv[:, :1]), torch.ones_like(c.uv[:, :1])], 1)[None]; ru, _ = dr.rasterize(c.ctx, tu.contiguous(), c.uvf, (S, S)); plein = (ru[0, ..., 3] > 0).cpu().numpy(); R, P = [], []
    for i, v in enumerate(c.vues):
        with torch.no_grad():
            X = c.sommets(i, D); n = o['photo']; d = ac.charger(raw, rg, v['n'], n, c.V0); K = t32(d['K']); f = X[c.F.long()]; fn = torch.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0], dim=1); N = torch.nn.functional.normalize(torch.zeros_like(X).index_add(0, c.F.long().reshape(-1), fn.repeat_interleave(3, 0)), dim=1) * c.sens
            z = X[:, 2]; zn, zf = z.min() * .8, z.max() * 1.2; x, y = K[0, 0] * X[:, 0] / z + K[0, 2], K[1, 1] * X[:, 1] / z + K[1, 2]; pr = torch.stack([(2 * x / n - 1) * z, (2 * y / n - 1) * z, ((zf + zn) * z - 2 * zf * zn) / (zf - zn), z], 1)[None]; ra, _ = dr.rasterize(c.ctx, pr, c.F, (n, n)); zb, _ = dr.interpolate(z[:, None].contiguous()[None], ra, c.F); zb = torch.where(ra[..., 3:] > 0, zb, torch.full_like(zb, 1e3))
            q, _ = dr.interpolate(torch.cat([X, N, c.pe], 1)[None].contiguous(), ru, c.F); Xq, Nq = q[0, ..., :3], torch.nn.functional.normalize(q[0, ..., 3:6], dim=-1); zq = Xq[..., 2].clamp(min=1e-3); g = torch.stack([(K[0, 0] * Xq[..., 0] / zq + K[0, 2]) / n * 2 - 1, (K[1, 1] * Xq[..., 1] / zq + K[1, 2]) / n * 2 - 1], -1)[None]
            pris = lambda a: torch.nn.functional.grid_sample(a, g, mode='bilinear', align_corners=False)[0].permute(1, 2, 0)
            C = d['C']; e = max(3, int(o['marge'] * n)); ch = cv2.dilate(np.isin(C, (0, 2, 4, 5)).astype(np.uint8), np.ones((3, 3), np.uint8), iterations=1); dist = cv2.distanceTransform(((C == 1) & (ch == 0)).astype(np.uint8), cv2.DIST_L2, 5); m = np.clip((dist - e) / (1.5 * e), 0, 1)       # loin des cheveux, du fond et des bijoux
            I = pris(t32(d['I']).permute(2, 0, 1)[None]); m = pris(t32(m)[None, None])[..., 0]; vis = (zq < pris(zb.permute(0, 3, 1, 2))[..., 0] + .004).float(); inc = torch.clamp((-Nq[..., 2] - .25) / .45, 0, 1); li = torch.clamp(ac.sh(Nq) @ c.lum[i], -4, 3)
            r = torch.log(I + .004) - li; w = m * vis * inc ** 2 * torch.from_numpy(plein).to(dv)
        R.append(r.cpu().numpy()); P.append(w.cpu().numpy())
    R, P = np.stack(R), np.stack(P); P = np.stack([np.minimum(p, cv2.GaussianBlur(ndi.grey_erosion(p, size=int(5 * k) | 1), (0, 0), 3 * k) * 1.5) for p in P])
    pv = None
    if raw.joinpath('forme.json').exists(): pv = json.loads((raw / 'forme.json').read_text(encoding='utf-8')).get('principale'); P = np.stack([p * (o['principale'] if v['n'] == pv else 1.) for p, v in zip(P, c.vues)])
    if o['yeux_seule'] and pv in [v['n'] for v in c.vues]:          # autour des yeux, une seule photo : ailleurs les yeux et le maquillage ne tombent pas au meme endroit et bavent sur les paupieres
        ev = np.zeros((c.F.max().item() + 1, 1), np.float32); ev[[i for i in idx('eye_region') if i < len(ev)]] = 1; q, _ = dr.interpolate(torch.from_numpy(ev).to(c.uv.device)[None].contiguous(), ru, c.F); E = cv2.GaussianBlur(q[0, ..., 0].cpu().numpy(), (0, 0), 6 * k); E = np.clip(E * 1.4, 0, 1)
        ip = [v['n'] for v in c.vues].index(pv); P = np.stack([p if j == ip or P[ip].max() <= 0 else p * (1 - E) + 1e-4 * E * (P[ip] <= .02) for j, p in enumerate(P)])      # la photo principale pese plus : rougeurs, plis et grains de beaute viennent d'elle
    s = o['grain'] * k; B = np.stack([flou(r, (p > .02).astype(np.float32), s)[0] for r, p in zip(R, P)]); H = R - B
    m = P[..., None] / np.maximum(P.sum(0), 1e-6)[..., None]; me = (B * m).sum(0)                     # accord : moyenne ponderee, puis les photos qui s'en ecartent pesent moins
    for _ in range(4): e = np.abs(B - me).mean(-1); q = P / (1 + (e / .12) ** 2); q = np.stack([cv2.GaussianBlur(x, (0, 0), 4 * k) * (P[j] > 0) for j, x in enumerate(q)]); me = (B * q[..., None]).sum(0) / np.maximum(q.sum(0), 1e-6)[..., None]
    g = np.stack([cv2.GaussianBlur(x, (0, 0), 3 * k) * (P[j] > .02) for j, x in enumerate(q / np.maximum(q.max(0), 1e-6) * np.minimum(1, P * 4))]) ** 6; H = np.clip(H, -1.2, .5); de = (H * g[..., None]).sum(0) / np.maximum(g.sum(0), 1e-9)[..., None]
    return (me + de).astype(np.float32), np.clip(P.sum(0) / .25, 0, 1).astype(np.float32), plein, [float(x) for x in g.reshape(len(g), -1).sum(1) / max(g.sum(), 1e-9)]


def pose(im, new, conf, plein, S, o):
    """pose la peau dans l'ancienne texture : bord fondu, meme clarte et meme teinte moyennes (une photo chaude ne doit pas orangir la peau), le reste raccorde en douceur"""
    k = S / 1024; old = np.log(ac.lin(im / 255.) + .004).astype(np.float32); yy, xx = np.mgrid[:S, :S] / S; oe = yy < .15; oe &= (xx < .15) | (xx > .85)      # les deux ilots des yeux, en haut de la texture
    on = (conf > .55) & plein & ~oe & (im.sum(2) > 12); on = ndi.binary_opening(ndi.binary_fill_holes(on), iterations=int(4 * k)); lb, n = ndi.label(on); t = ndi.sum(on, lb, range(1, n + 1)); on = np.isin(lb, 1 + np.flatnonzero(t > .1 * t.max())); on &= (conf > .3) & ~oe
    M = np.clip(ndi.distance_transform_edt(np.pad(on | oe, 1))[1:-1, 1:-1] / (o['bord'] * k), 0, 1); M = (M * M * (3 - 2 * M) * (~oe)).astype(np.float32); d = new - old; v = M > .9; lum = np.median(d[v], 0); d = d - lum; w = (M > .5).astype(np.float32); bas, _ = flou(d, w, 20 * k); G = etendre(bas, w)
    G = cv2.GaussianBlur(G, (0, 0), 8 * k); r = old + G * (1 - M[..., None]) + d * M[..., None]; r = np.where((oe | ~plein | (im.sum(2) <= 12))[..., None], old, r); return ga(np.clip(np.exp(r) - .004, 0, 1)) * 255, float(M[plein].mean()), lum


if __name__ == '__main__':
    raw, r_, ent, sor = sys.argv[1:5]; o = {**OPT, **(json.loads(sys.argv[5]) if len(sys.argv) > 5 else {})}; r_ = Path(r_); rg = json.load(open(r_ if r_.suffix == '.json' else r_ / 'reglages.json', encoding='utf-8')); vs = json.loads((Path(raw) / 'forme.json').read_text(encoding='utf-8'))['vues']
    if len(vs) < o['photos_min']: print(f"peau commune : {len(vs)} photos, il en faut {o['photos_min']} ; texture gardee"); sys.exit(3)
    t = time.time(); im = cv2.imdecode(np.fromfile(ent, np.uint8), 1)[..., ::-1].astype(np.float32); S = im.shape[0]; c = ac.Commun(raw, rg, {} if o['forme'] else dict(tenue=1e3)); D, w = c.ajuste(); new, conf, plein, part = fusion(raw, rg, S, o, c, ac.t32(D)); out, a, lum = pose(im, new, conf, plein, S, o)
    ok, b = cv2.imencode('.png', out.round().clip(0, 255).astype(np.uint8)[..., ::-1]); b.tofile(sor); print(f'OK peau commune : {len(vs)} photos, {100 * a:.0f} % de la texture, ecart de teinte retire ' + ' '.join(f'{100 * x:+.0f}%' for x in lum) + f', grain ' + ' '.join(f'{100 * x:.0f}%' for x in part) + f', {time.time() - t:.0f} s')
