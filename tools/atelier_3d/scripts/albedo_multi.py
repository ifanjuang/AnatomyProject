"""Atlas multi-vues de-eclaire + calage basse frequence sur la vue la moins jaune. Deux modes compares :
 image : albedo estime depuis les photos seules (hypothese : peau de couleur constante pour ajuster l'eclairage SH ; aucun modele appris)
 flame : meme chose avec l'albedo PCA FLAME (AlbedoMM 2020) comme a priori pour ajuster l'eclairage
usage : albedo_multi.py <dossier> <nom=cam.npz,...> <sortie.jpg>. Sorties hors depot ; l'atlas brut n'est pas modifie."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__)) + '/../tete'); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, numpy as np, cv2
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
M = sys.argv[1].rstrip('/') + '/'; spec = [x.split('=') for x in sys.argv[2].split(',')]; names = [a for a, _ in spec]; cams = dict(spec); K_ = len(names)
FA = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); f = FA['faces'].astype(int); cuv = FA['uvs'][FA['uv_faces']].astype(np.float64)
T = np.load((RAC + '/FLAME/zips/albedoModel2020_FLAME_albedoPart.npz')); assert np.array_equal(T['ft'].astype(int), FA['uv_faces'])
NPC = 40; MU = T['MU'][..., ::-1].copy(); PC = T['PC'][..., :NPC][:, :, ::-1].copy(); S = 1024
MUf = cv2.resize(MU, (S, S)); PCf = np.stack([cv2.resize(PC[..., i].copy(), (S, S)) for i in range(NPC)], -1).astype(np.float32)
s2l = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4); l2s = lambda x: np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 0, None) ** (1 / 2.4) - .055)
to8 = lambda x: (np.clip(l2s(np.clip(x, 0, 1)), 0, 1) * 255).round().astype(np.uint8)
def sh(n):
    x, y, z = n.T; return np.stack([np.ones_like(x), x, y, z, x*y, x*z, y*z, x*x - y*y, 3*z*z - 1], 1)
V = []
for n in names:
    d = np.load(M + f'{n}/v5_bake_H_auto.npz'); obs = (d['provenance'] == 1) & (d['face'] >= 0); yy, xx = np.where(obs); fi = d['face'][yy, xx]
    c = cuv[fi] * [S, -S] + [-.5, S - .5]; a, ab, ac = c[:, 0], c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]; det = ab[:, 0]*ac[:, 1] - ab[:, 1]*ac[:, 0]
    dx, dy = xx - a[:, 0], yy - a[:, 1]; u = (dx*ac[:, 1] - dy*ac[:, 0]) / det; t = (ab[:, 0]*dy - ab[:, 1]*dx) / det; b = np.stack([1-u-t, u, t], 1)
    X = np.load(cams[n])['Xc'].astype(np.float64); tri = X[f]; fn = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]); VN = np.zeros_like(X)
    for k in range(3): np.add.at(VN, f[:, k], fn)
    VN /= np.linalg.norm(VN, axis=1, keepdims=True); N = (b[..., None] * VN[f[fi]]).sum(1); N /= np.linalg.norm(N, axis=1, keepdims=True)
    rgb8 = np.array(Image.open(M + f'{n}/v5_atlas_H_auto.png').convert('RGB'))
    V.append(dict(yy=yy, xx=xx, I=s2l(rgb8[yy, xx] / 255.), rgb=rgb8, B=sh(N), inc=d['incidence'][yy, xx], obs=obs, mu=MUf[yy, xx], pc=PCf[yy, xx]))
obsA = np.stack([v['obs'] for v in V]); cnt = obsA.sum(0); inc = np.full((K_, S, S), -1.)
for k, v in enumerate(V): inc[k, v['yy'], v['xx']] = v['inc']
best = inc.argmax(0); raw = np.stack([v['rgb'].astype(float) for v in V])
bstar = [float(cv2.cvtColor((raw[k] / 255).astype(np.float32), cv2.COLOR_RGB2LAB)[..., 2][obsA[k]].mean()) for k in range(K_)]; ref = int(np.argmin(bstar))
import os as _os
if _os.environ.get('REF'): ref = names.index(_os.environ['REF'])   # photo de reference imposee pour le calage des couleurs
pairs = [(a, b) for a in range(K_) for b in range(a + 1, K_)]
def dis(R): return {f'{names[a]}-{names[b]}': (float(np.abs(R[a][obsA[a] & obsA[b]] - R[b][obsA[a] & obsA[b]]).mean()) if (obsA[a] & obsA[b]).any() else None) for a, b in pairs}
def delight(flame):
    c = np.zeros(NPC); prior = (lambda v: np.clip(v['mu'] + v['pc'] @ c, .02, 1)) if flame else (lambda v: np.broadcast_to([.45, .30, .25], v['I'].shape))
    for v in V: v['w'] = np.ones(v['I'].shape, bool)
    for it in range(10):
        for v in V:
            A = prior(v); l = np.zeros((9, 3))
            for ch in range(3):
                m = v['w'][:, ch]; X_ = v['B'][m] * A[m, ch, None]; l[:, ch] = np.linalg.solve(X_.T @ X_ + 1e-5 * np.diag([0] + [1]*8) * m.sum(), X_.T @ v['I'][m, ch])
            s3 = v['B'] @ l; g3 = np.maximum(np.median(s3, 0), 1e-3); v['sh'] = np.clip((s3 / g3).mean(1), .3, 2.5)[:, None] * g3; r = v['I'] - A * v['sh']
            for ch in range(3):
                s = 1.4826 * np.median(np.abs(r[:, ch] - np.median(r[:, ch]))); v['w'][:, ch] = np.abs(r[:, ch]) < 2.5 * s
        if flame:
            H = np.eye(NPC) * 1e-6; g = np.zeros(NPC)
            for v in V:
                for ch in range(3):
                    m = v['w'][:, ch]; J = v['pc'][m][:, ch] * v['sh'][m, ch, None]; y = v['I'][m, ch] - v['mu'][m, ch] * v['sh'][m, ch]; H += J.T @ J; g += J.T @ y
            c = np.linalg.solve(H + np.eye(NPC) * np.trace(H) / NPC * .05, g)
    D = np.zeros((K_, S, S, 3))
    for k, v in enumerate(V): D[k, v['yy'], v['xx']] = to8(v['I'] / v['sh'])
    return D
def field(r, m, s):
    w = ndi.gaussian_filter(m.astype(float), s); return np.stack([ndi.gaussian_filter(np.where(m, r[..., c], 0.), s) / np.maximum(w, 1e-9) for c in range(3)], -1), w
def harmonize(R, SIG=20.):
    L = (np.clip(R, 0, 255) / 255.) ** 2.2; out = np.zeros_like(R)
    for k in range(K_):
        x = L[k]; m = obsA[ref] & obsA[k] & (L[ref].min(-1) > .01) & (L[k].min(-1) > .01)
        if k != ref and m.sum() > 500:
            r = np.log(np.maximum(L[ref], 1e-4)) - np.log(np.maximum(L[k], 1e-4))
            if _os.environ.get('TETE_HARMO', 'global') != 'local':   # balance des blancs = un gain par photo : teinte globale, seule la luminosite (eclairage) varie localement
                rl = r.mean(-1, keepdims=True); rc = np.array([np.median((r - rl)[..., c][m]) for c in range(3)]); r = np.repeat(rl, 3, -1) + rc
            F1, w1 = field(r, m, SIG); F2, w2 = field(r, m, 4*SIG); g = np.array([np.median(r[..., c][m]) for c in range(3)])
            F = np.where((w1 > .05)[..., None], F1, np.where((w2 > .02)[..., None], F2, g)); x = x * np.exp(ndi.gaussian_filter(F, (SIG/2, SIG/2, 0)))
        out[k] = 255 * np.clip(x, 0, 1) ** (1 / 2.2)
    out[~obsA] = 0; return out
def fuse(R):
    o = np.zeros((S, S, 3), np.uint8)
    for k in range(K_): m = (best == k) & (cnt > 0); o[m] = np.clip(R[k][m], 0, 255).astype(np.uint8)
    return o
outs = {'brute': raw, 'calage_seul': harmonize(raw), 'albedo_image': harmonize(delight(False)), 'albedo_flame': harmonize(delight(True))}
rep = dict(vues=names, reference=names[ref], b_etoile=dict(zip(names, bstar)), observes=[int(o.sum()) for o in obsA], union=int((cnt > 0).sum()), ecart_entre_vues={k: dis(v) for k, v in outs.items()},
           note='albedo approche (ombrage SH divise), aucune verite terrain ; ecart faible != albedo juste', drapeaux=dict(metric_validated=False, independent_view_validated=False, geometry_published=False, F_ready=False))
json.dump(rep, open(M + 'albedo_multi.json', 'w'), indent=1); print(json.dumps(rep, indent=1))
titles = {'brute': 'fusion brute', 'calage_seul': 'calage des couleurs seul', 'albedo_image': "albedo depuis l'image + calage", 'albedo_flame': 'albedo avec FLAME + calage'}
im = Image.new('RGB', (4*560, 580), (30, 30, 30))
for i, (k, R) in enumerate(outs.items()):
    a = fuse(R); Image.fromarray(a).save(M + f'atlas_{k}.png'); im.paste(Image.fromarray(a).crop((100, 60, 960, 960)).resize((560, 560)), (i*560, 20)); ImageDraw.Draw(im).text((i*560+6, 4), titles[k], fill=(255, 255, 255))
im.save(sys.argv[3], quality=85)
