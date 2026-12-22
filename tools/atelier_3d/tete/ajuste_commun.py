"""Ajustement commun : une forme et une couleur de peau partagees, une lumiere et une pose par photo, compares aux pixels de toutes les photos a la fois. venv-p3d (nvdiffrast).
usage : ajuste_commun.py <RAW> <reglages.json | dossier tete> <sortie.npz> [options json]     experimental : n'ecrit que <sortie.npz>
sortie : D (5023,3) deplacement en metres dans le repere de la tete (studio_serveur.repere), ref (tete de depart au repos), albedo lineaire (carre), lumieres, poids de chaque photo."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, time, numpy as np, cv2, torch
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
import nvdiffrast.torch as dr
from flame_outils import idx, proj, F, EFI, EBC, ROW, OVAL, ARETES
from studio_serveur import repere
OPT = dict(taille=512, tours=500, tex=512, lissage=60., force_reperes=.6, contour=1., photo=3., tenue=.01, symetrie=.03, yeux=20., pose=True, vues=None, lumiere_seule=False, graine=0, pli=.1, pas=3e-3)
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
A_ = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); UV, UVF = A_['uvs'].astype(np.float32), A_['uv_faces'].astype(np.int32)
dv = torch.device('cuda'); t32 = lambda x: torch.tensor(np.asarray(x), dtype=torch.float32, device=dv)


def sim(A, B):
    a, b = A - A.mean(0), B - B.mean(0); U, s, Vt = np.linalg.svd(a.T @ b); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); return (s * np.diag(E)).sum() / (a ** 2).sum() * (U @ E @ Vt)


def cadre(X, K, H, W):
    f = proj(X, K)[idx('face')]; n = max(np.ptp(f, 0)); cx, cy = f.mean(0); return [int(max(0, cx - n)), int(max(0, cy - n)), int(min(W, cx + n)), int(min(H, cy + n))]


def charger(raw, rg, n, taille, V0):
    """photo recadree sur le visage (taille x taille), camera au meme cadre, classes, reperes, matrice repere tete -> camera (avec echelle)"""
    q = raw / n; d = np.load(q / 'cam_tete.npz'); X, K = d['Xc'].astype(np.float64), d['K'].astype(np.float64); im = cv2.imdecode(np.fromfile(rg['vues'][n], np.uint8), 1)[..., ::-1]; H, W = im.shape[:2]
    a = q / 'cam_tete_avant_contour.npz'; bx = cadre(np.load(a if a.exists() else q / 'cam_tete.npz')['Xc'].astype(np.float64), K, H, W); cl = np.full((H, W), 5, np.uint8); m = cv2.imread(str(q / 'classes.png'), 0); cl[bx[1]:bx[3], bx[0]:bx[2]] = cv2.resize(m, (bx[2] - bx[0], bx[3] - bx[1]), interpolation=cv2.INTER_NEAREST)
    f = proj(X, K)[idx('face')]; lo, hi = f.min(0), f.max(0); c = (lo + hi) / 2; L = 1.25 * max(hi - lo); s = taille / L; M = np.array([[s, 0, taille / 2 - s * c[0]], [0, s, taille / 2 - s * c[1]]]); f_ = cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC
    g = cv2.GaussianBlur(im, (0, 0), .45 / s) if s < .7 else im; I = np.clip(cv2.warpAffine(g, M, (taille, taille), flags=cv2.INTER_LINEAR if s < 1 else f_), 0, 255) / 255.; C = cv2.warpAffine(cl, M, (taille, taille), flags=cv2.INTER_NEAREST, borderValue=5)
    K2 = np.array([[s, 0, M[0, 2]], [0, s, M[1, 2]], [0, 0, 1]]) @ K; lm = np.array(json.load(open(q / 'mp.json'))[n]['L'], float)[:, :2] * s + M[:, 2]; B = np.load(q / 'cam_tete_repos.npz')['Xc'].astype(np.float64); fa = idx('face')
    return dict(n=n, X=X, K=K2, I=lin(I), C=C, L=lm, A=sim(V0[fa], B[fa]), larg=np.linalg.norm(lm[234] - lm[454]))


def sh(n):
    x, y, z = n.unbind(-1); return torch.stack([torch.ones_like(x), y, z, x, x * y, y * z, 3 * z * z - 1, x * z, x * x - y * y], -1)


def pyramide(x, k): return torch.nn.functional.avg_pool2d(x, 2 ** k) if k else x


class Commun:
    def __init__(s, raw, rg, opt):
        s.o = {**OPT, **opt}; raw = Path(raw); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); vs = s.o['vues'] or fo['vues']; torch.manual_seed(s.o['graine'])
        X0 = np.load(raw / fo['principale'] / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X0); s.V0 = (X0 - o0) @ R0; s.vues = [charger(raw, rg, n, s.o['taille'], s.V0) for n in vs]; s.prepare()

    def prepare(s):
        o, n = s.o, 5023; s.F = torch.tensor(F.astype(np.int32), device=dv); s.uv, s.uvf = t32(np.c_[UV[:, 0], 1 - UV[:, 1]]), torch.tensor(UVF, device=dv); s.ctx = dr.RasterizeCudaContext(device=dv)
        # lissage : D = (1 + lissage * laplacien)^-1 u : un gradient par pixel devient un deplacement large et regulier
        e = ARETES; W = np.zeros((n, n), np.float32); W[e[:, 0], e[:, 1]] = 1; W[e[:, 1], e[:, 0]] = 1; Lp = np.diag(W.sum(1)) - W; s.L = t32(Lp); s.P = torch.linalg.inv(torch.eye(n, device=dv) + o['lissage'] * s.L)
        g = np.zeros(n, bool); g[idx('left_eyeball')] = g[idx('right_eyeball')] = True; h = g.copy(); h[idx('boundary')] = True; s.libre = t32(~h)[:, None]; pe = np.ones(n, np.float32); pe[idx('left_ear')] = pe[idx('right_ear')] = 0; pe[g] = 0; pe[idx('neck')] = 0; pe[idx('lips')] = .3; fr = np.zeros(n, bool); fr[idx('face')] = True; fr[idx('neck')] = False; pe[~fr] *= .3
        ey = np.zeros(n); ey[idx('eye_region')] = 1; s.ey = t32(ey)[:, None]; pe[idx('eye_region')] *= .4; s.pe = t32(pe)[:, None]; from scipy.spatial import cKDTree
        s.mir = torch.tensor(cKDTree(s.V0).query(s.V0 * [-1, 1, 1])[1], device=dv)
        ids = [i for i in ROW if i not in OVAL]; bouche = {61, 291, 0, 17, 13, 14, 37, 267, 84, 314, 40, 270, 91, 321, 78, 308, 82, 312, 87, 317, 146, 375, 185, 409, 39, 269, 181, 405, 191, 415, 95, 324, 88, 318, 80, 310, 178, 402, 81, 311}; r = [ROW[i] for i in ids]; s.lt, s.lb, s.lw = torch.tensor(F[EFI[r]].astype(np.int64), device=dv), t32(EBC[r]), t32([.3 if i in bouche else 1. for i in ids])
        for v in s.vues:
            C = v['C']; v['Xt'], v['At'], v['Kt'] = t32(v['X']), t32(v['A']), t32(v['K']); v['It'] = t32(v['I']).permute(2, 0, 1)[None]; peau = (C == 1).astype(np.uint8); v['peau'] = t32(cv2.erode(peau, np.ones((5, 5), np.uint8)))[None, None]; v['dans'] = t32(peau)[None, None]; v['hors'] = t32(cv2.erode((C == 0).astype(np.uint8), np.ones((3, 3), np.uint8)))[None, None]; v['Lt'] = t32(v['L'][ids])
        s.u = torch.zeros(n, 3, device=dv, requires_grad=True); m = np.median(np.concatenate([v['I'][v['C'] == 1][::7] for v in s.vues]), 0); s.ton = t32(np.log(np.maximum(m, .02))); s.a = [torch.zeros(1, 3, k, k, device=dv, requires_grad=True) for k in (o['tex'] // 64, o['tex'] // 16, o['tex'] // 4, o['tex'])]
        nb = len(s.vues); s.lum = torch.zeros(nb, 9, 3, device=dv); s.lum[:, 0] = torch.stack([torch.log(torch.clamp((v['It'] * v['peau']).sum((0, 2, 3)) / v['peau'].sum(), .01)) - s.ton for v in s.vues]); s.lum.requires_grad_(); s.po = torch.zeros(nb, 6, device=dv, requires_grad=True)

    def D(s): return (s.P @ s.u) * s.libre
    def albedo(s):
        k = s.o['tex']; return torch.exp(s.ton[None, :, None, None] + sum(torch.nn.functional.interpolate(x, (k, k), mode='bilinear', align_corners=False) for x in s.a))
    def sommets(s, i, D):
        v = s.vues[i]; X = v['Xt'] + D @ v['At']; r, t = s.po[i, :3], s.po[i, 3:]; c = X.mean(0).detach(); z = torch.zeros((), device=dv); S = torch.stack([torch.stack([z, -r[2], r[1]]), torch.stack([r[2], z, -r[0]]), torch.stack([-r[1], r[0], z])]); return (X - c) @ torch.linalg.matrix_exp(S).T + c + t
    def rendu(s, i, D, alb, taille):
        v = s.vues[i]; X = s.sommets(i, D); K = v['Kt'] * taille / s.o['taille']; z = X[:, 2]; x, y = K[0, 0] * X[:, 0] / z + K[0, 2], K[1, 1] * X[:, 1] / z + K[1, 2]; zn, zf = z.min().detach() * .8, z.max().detach() * 1.2
        P = torch.stack([(2 * x / taille - 1) * z, (2 * y / taille - 1) * z, ((zf + zn) * z - 2 * zf * zn) / (zf - zn), z], 1)[None]; ra, db = dr.rasterize(s.ctx, P, s.F, (taille, taille)); f = X[s.F.long()]; fn = torch.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0], dim=1); N = torch.zeros_like(X); N = N.index_add(0, s.F.long().reshape(-1), fn.repeat_interleave(3, 0)); N = torch.nn.functional.normalize(N, dim=1)
        if not hasattr(s, 'sens'): j = torch.tensor(idx('nose'), device=dv); s.sens = -1. if N[j, 2].mean() > 0 else 1.
        N = N * s.sens; at, _ = dr.interpolate(torch.cat([N, s.pe], 1)[None], ra, s.F); tc, _ = dr.interpolate(s.uv[None], ra, s.uvf); te = dr.texture(alb.permute(0, 2, 3, 1).contiguous(), tc, filter_mode='linear'); n = torch.nn.functional.normalize(at[..., :3], dim=-1); li = torch.exp(torch.clamp(sh(n) @ s.lum[i], -4, 3)); vis = (ra[..., 3:] > 0).float()
        al = dr.antialias(vis, ra, P, s.F); inc = torch.clamp((-n[..., 2:] - .15) / .35, 0, 1); return (te * li).permute(0, 3, 1, 2), al.permute(0, 3, 1, 2), (at[..., 3:] * vis * inc).permute(0, 3, 1, 2).detach(), X

    def pertes(s, i, D, alb, niv, sg):
        v = s.vues[i]; ta = s.o['taille'] >> niv; im, al, w, X = s.rendu(i, D, alb, ta); I, pe, da, ho = (pyramide(v[k], niv) for k in ('It', 'peau', 'dans', 'hors')); m = w * (pe > .95); g = lambda x: torch.log(x + .03); r = ((g(im) - g(I)) ** 2).mean(1, keepdim=True); rob = r / (r + sg ** 2) * sg ** 2; ph = (rob * m).sum() / (m.sum() + 1) * 40
        # contour : le maillage ne couvre pas le fond, et couvre la peau
        co = ((al * ho).sum() + ((1 - al) * da).sum()) / (da.sum() + 1) * 20; p = (X[s.lt] * s.lb[..., None]).sum(1) @ v['Kt'].T; p = p[:, :2] / p[:, 2:]; e = 100 * (p - v['Lt']).norm(dim=1) / v['larg']; re = (s.lw * (torch.sqrt(1 + e ** 2) - 1)).sum() / s.lw.sum(); return ph, co, re, (r * m).sum() / (m.sum() + 1), m

    def ajuste(s, bavard=False):
        o = s.o; nb = len(s.vues); op = torch.optim.Adam([dict(params=[s.u], lr=0. if o['lumiere_seule'] else 1.5e-3), dict(params=s.a, lr=.02), dict(params=[s.lum], lr=.02), dict(params=[s.po], lr=3e-4 if o['pose'] else 0.)]); w = torch.ones(nb, device=dv)
        for k in range(o['tours']):
            t = k / o['tours']; niv = 2 if t < .3 else 1 if t < .7 else 0; sg = .6 if t < .3 else .35 if t < .6 else .22; [x.__setitem__('lr', y) for x, y in zip(op.param_groups, (0. if o['lumiere_seule'] or t < .12 else o['pas'] * (1 - .8 * t), .02, .02 * (1 - .7 * t), (3e-4 if t > .12 else 0.) * (1 - .8 * t) if o['pose'] else 0.))]
            D, alb = s.D(), s.albedo(); L = 0; er = []
            for i in range(nb):
                ph, co, re, r, _m = s.pertes(i, D, alb, niv, sg); L = L + w[i] * (o['photo'] * ph + o['contour'] * co) + o['force_reperes'] * re; er.append(r.detach())
            er = torch.stack(er); w = torch.clamp(1.5 * er.median() / (er + 1e-6), max=1.) ; d = D * 1000; M = d[s.mir] * t32([-1, 1, 1]); L = L / nb + o['tenue'] * ((d ** 2).sum(1).mean() + o['yeux'] * ((d * s.ey) ** 2).sum(1).mean()) + o['symetrie'] * ((d - M) ** 2).sum(1).mean() + o['pli'] * ((s.L @ d) ** 2).sum(1).mean()
            L = L + sum(c * (x ** 2).mean() for c, x in zip((.02, .5, 3., 6.), s.a)) + .02 * (s.lum[:, 1:] ** 2).mean() * 9 + .3 * (s.lum[:, 0].median(0).values ** 2).sum()      # la teinte de reference est la mediane des photos (vote)
            op.zero_grad(); L.backward(); op.step()
            if bavard and k % 100 == 99: print(k + 1, 'perte %.3f' % L.item(), 'photo', np.round(er.cpu().numpy(), 3).tolist(), 'poids', np.round(w.cpu().numpy(), 2).tolist(), 'D max %.1f mm' % (1000 * D.detach().norm(dim=1).max().item()), flush=True)
        return s.D().detach().cpu().numpy(), w.cpu().numpy()


if __name__ == '__main__':
    raw, r_, so = sys.argv[1:4]; r_ = Path(r_); rg = json.load(open(r_ if r_.suffix == '.json' else r_ / 'reglages.json', encoding='utf-8')); t = time.time(); c = Commun(raw, rg, json.loads(sys.argv[4]) if len(sys.argv) > 4 else {}); D, w = c.ajuste(True)
    np.savez(so, D=D, ref=c.V0, albedo=c.albedo().detach()[0].permute(1, 2, 0).cpu().numpy().astype(np.float32), lumieres=c.lum.detach().cpu().numpy(), poses=c.po.detach().cpu().numpy(), poids=w, vues=[v['n'] for v in c.vues]); print('OK commun %.0f s, deplacement max %.1f mm, median visage %.2f mm' % (time.time() - t, 1000 * np.linalg.norm(D, axis=1).max(), 1000 * np.median(np.linalg.norm(D[idx('face')], axis=1))))
