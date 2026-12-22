"""Optimisation photometrique des splats de tete sur plusieurs photos (gsplat). worker (SHARP_PY), -I -X utf8.
usage : optim_splats.py <dossier tete> <entree.ply> <sortie.ply> [options json]
Chaque photo a sa camera (repere FLAME de la vue, comme le juge de profondeur). On ajuste :
  - par splat : couleur, opacite, taille, petit deplacement (rappel vers la position de depart) ;
  - par photo (sauf la principale) : petite correction de pose (6 ddl) et correction de couleur affine (eclairage, balance) ;
la photo principale garde sa pose et fixe l'espace couleur. Perte L1 + SSIM sur la tete vue (classes Sapiens2 de la tete,
bouche exclue des autres photos : l'expression change), la ou les splats couvrent deja la photo.
options : {"iters": 600, "tenir": [vues mises de cote], "N": 1024, "poids_maitre": 2, "rappel_mm": 0.5, "pose": true, "deplacement": true}
Ecrit la sortie et <sortie>.json (perte par vue avant/apres, corrections de pose)."""
import sys, os, json, time, math
from pathlib import Path
import numpy as np, cv2
from PIL import Image, ImageOps
from plyfile import PlyData, PlyElement
sys.path.insert(0, str(Path(__file__).parent))
import gsplat_env  # noqa: F401
import torch
import torch.nn.functional as Fn
from gsplat import rasterization
from calage_rayons import repere

t0 = time.time()
R = Path(sys.argv[1]); IN, OUT = Path(sys.argv[2]), Path(sys.argv[3])
OPT = {'iters': 600, 'tenir': [], 'N': 1024, 'poids_maitre': 2.0, 'rappel_mm': .5, 'pose': True, 'deplacement': True, **(json.loads(sys.argv[4]) if len(sys.argv) > 4 else {})}
SP = R / 'splats'; J = json.load(open(SP / 'travail.json', encoding='utf-8'))
rg = {'vues': OPT['photos']} if OPT.get('photos') else json.load(open(R / 'reglages.json', encoding='utf-8'))   # photos : {vue: chemin} (pipeline)
RAW = Path(J['cam']).parent.parent; maitre = Path(J['cam']).parent.name; N = int(OPT['N'])
o0, R0 = repere(np.load(J['cam'])['Xc'])
vues = [maitre] + [n for n in rg.get('vues', {}) if n != maitre and n not in OPT['tenir'] and (RAW / n / 'cam_tete.npz').exists()]
TETE = [3, 4, 24, 25]                                         # peau (visage, cou), cheveux, levres (classes Sapiens2 du pipeline)
BOUCHE = [24, 25]
dev = 'cuda'


def vue(n):
    C = np.load(RAW / n / 'cam_tete.npz'); on, Rn = repere(C['Xc']); K = C['K'].astype(np.float64)
    img = np.asarray(ImageOps.exif_transpose(Image.open(rg['vues'][n])).convert('RGB')); H, W = img.shape[:2]
    S = np.load(RAW / n / 'sapiens_raw_0.npz'); sg, (sx, sy) = S['seg'], S['crop_xy']; seg = np.zeros((H, W), np.uint8); h_, w_ = sg.shape
    seg[sy:sy + h_, sx:sx + w_] = sg[:H - sy, :W - sx]
    u = C['uv']; cx, cy = u.mean(0).astype(int); half = int(max(np.ptp(u[:, 0]), np.ptp(u[:, 1])) * .75); sc = N / (2 * half)
    Kc = np.array([[K[0, 0] * sc, 0, (K[0, 2] - cx + half) * sc], [0, K[1, 1] * sc, (K[1, 2] - cy + half) * sc], [0, 0, 1]])
    def rec(x, it):
        pad = [(half, half), (half, half)] + [(0, 0)] * (x.ndim - 2); xp = np.pad(x, pad)
        return cv2.resize(xp[cy:cy + 2 * half, cx:cx + 2 * half], (N, N), interpolation=it)
    A = R0 @ Rn.T                                        # p_n = (p_0 - o0) @ A + on  ->  p_n = A^T p_0 + (on - o0 @ A)
    vm = np.eye(4); vm[:3, :3] = A.T; vm[:3, 3] = on - o0 @ A
    sgc = rec(seg, cv2.INTER_NEAREST); m = np.isin(sgc, TETE) & ~(np.isin(sgc, BOUCHE) if n != maitre else False)
    m = cv2.erode(m.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    if n != maitre:                                      # autres photos : loin du bord de la silhouette (ciel, fond) -> pas de traînees
        b_ = int(OPT.get('bord_px', 15)); m &= cv2.erode((sgc > 0).astype(np.uint8), np.ones((2 * b_ + 1, 2 * b_ + 1), np.uint8)) > 0
    return dict(n=n, nom=Path(rg['vues'][n]).name, vm=torch.tensor(vm, dtype=torch.float32, device=dev), K=torch.tensor(Kc, dtype=torch.float32, device=dev),
                photo=torch.tensor(rec(img, cv2.INTER_AREA).astype(np.float32) / 255, device=dev), masque=torch.tensor(m, device=dev))


ply = PlyData.read(str(IN)); e = ply['vertex']; g = lambda *k: np.stack([np.asarray(e[x], np.float64) for x in k], 1)
P0 = torch.tensor(g('x', 'y', 'z'), dtype=torch.float32, device=dev); Q = Fn.normalize(torch.tensor(g('rot_0', 'rot_1', 'rot_2', 'rot_3'), dtype=torch.float32, device=dev), dim=1)
ls0 = torch.tensor(g('scale_0', 'scale_1', 'scale_2'), dtype=torch.float32, device=dev); op0 = torch.tensor(g('opacity')[:, 0], dtype=torch.float32, device=dev)
C0 = 0.28209479177387814; col0 = torch.tensor(np.clip(g('f_dc_0', 'f_dc_1', 'f_dc_2') * C0 + .5, .002, .998), dtype=torch.float32, device=dev)
V = [vue(n) for n in vues]; nv = len(V)

# normale de chaque splat (axe de plus petite taille), pour ne laisser une photo colorer que les splats qu'elle voit de face
Rq = torch.tensor(__import__('scipy.spatial.transform', fromlist=['Rotation']).Rotation.from_quat(g('rot_1', 'rot_2', 'rot_3', 'rot_0')).as_matrix(), dtype=torch.float32, device=dev)
NRM = Rq[torch.arange(len(P0), device=dev), :, ls0.argmin(1)]
for i, v in enumerate(V):
    vm_ = v['vm']; cc = -vm_[:3, :3].T @ vm_[:3, 3]; ray = Fn.normalize(cc[None] - P0, dim=1)
    v['vu_face'] = (NRM * ray).sum(1).abs() > float(OPT.get('cos_min', .4)) if i > 0 else torch.ones(len(P0), dtype=torch.bool, device=dev)
dP = torch.zeros_like(P0, requires_grad=True); ls = ls0.clone().requires_grad_(True); op = op0.clone().requires_grad_(True)
cl = torch.logit(col0).requires_grad_(True)
pose = torch.zeros(nv, 6, device=dev, requires_grad=True)                     # axe-angle (rad) + translation (m), vue 0 fixe
aff = torch.zeros(nv, 3, 4, device=dev); aff[:, :, :3] = torch.eye(3); aff.requires_grad_(True)


def so3(w):
    th = w.norm() + 1e-12; k = w / th; Kx = torch.zeros(3, 3, device=dev)
    Kx[0, 1], Kx[0, 2], Kx[1, 0], Kx[1, 2], Kx[2, 0], Kx[2, 1] = -k[2], k[1], k[2], -k[0], -k[1], k[0]
    return torch.eye(3, device=dev) + torch.sin(th) * Kx + (1 - torch.cos(th)) * Kx @ Kx


def rendu(i, P, ls_, op_, c_):
    v = V[i]; vm = v['vm']
    if i > 0 and OPT['pose']:
        D = torch.eye(4, device=dev); D = D.clone(); D[:3, :3] = so3(pose[i, :3]); D[:3, 3] = pose[i, 3:]; vm = D @ vm
    r, a, _ = rasterization(P, Q, torch.exp(ls_), torch.sigmoid(op_), c_, vm[None], v['K'][None], N, N)
    r = r[0]
    if i > 0: r = r @ aff[i, :, :3].T + aff[i, :, 3]
    return r, a[0, ..., 0]


def ssim(x, y):
    x, y = x.permute(2, 0, 1)[None], y.permute(2, 0, 1)[None]; k = torch.tensor(cv2.getGaussianKernel(11, 1.5) @ cv2.getGaussianKernel(11, 1.5).T, dtype=torch.float32, device=dev)[None, None].repeat(3, 1, 1, 1)
    f = lambda z: Fn.conv2d(z, k, padding=5, groups=3); mx, my = f(x), f(y); sx, sy, sxy = f(x * x) - mx ** 2, f(y * y) - my ** 2, f(x * y) - mx * my
    return ((2 * mx * my + 1e-4) * (2 * sxy + 9e-4) / ((mx ** 2 + my ** 2 + 1e-4) * (sx + sy + 9e-4)))[0].mean(0)


# masque d'apprentissage : tete vue sur la photo ET deja couverte par les splats (on n'apprend pas ce que les splats n'ont pas)
with torch.no_grad():
    for i, v in enumerate(V):
        _, a = rendu(i, P0, ls0, op0, col0); v['m'] = v['masque'] & (a > .7); v['px'] = int(v['m'].sum())


def pertes():
    out = []
    with torch.no_grad():
        for i, v in enumerate(V):
            r, _ = rendu(i, P0 + dP, ls, op, torch.sigmoid(cl)); m = v['m']
            out.append(round(float(10 * torch.log10(1 / ((r[m] - v['photo'][m]) ** 2).mean().clamp_min(1e-10))), 2))
    return out


avant = pertes()
grp = [{'params': [cl], 'lr': float(OPT.get('lr_couleur', .02))}, {'params': [aff], 'lr': .002}] + ([{'params': [op], 'lr': .02}, {'params': [ls], 'lr': .004}] if OPT.get('tailles', True) else [])
if OPT['deplacement']: grp.append({'params': [dP], 'lr': 2e-5})
if OPT['pose']: grp.append({'params': [pose], 'lr': 2e-4})
opt = torch.optim.Adam(grp)
rap = float(OPT['rappel_mm']) / 1000; it = int(OPT['iters'])
for k in range(it):
    i = 0 if k % 3 == 0 else 1 + (k // 3) % max(1, nv - 1) if nv > 1 else 0
    v = V[i]; cs = torch.sigmoid(cl); cs = torch.where(v['vu_face'][:, None], cs, cs.detach())   # splats vus de biais : cette photo ne les recolore pas
    r, _ = rendu(i, P0 + dP, ls, op, cs); m = v['m']
    l1 = (r - v['photo']).abs()[m].mean(); ls_ = (1 - ssim(r, v['photo']))[m].mean()
    loss = (.8 * l1 + .2 * ls_) * (float(OPT['poids_maitre']) if i == 0 else 1.)
    loss = loss + ((dP / rap) ** 2).sum(1).mean() * 1e-3 + ((ls - ls0).clamp_min(0) ** 2).mean() * .1
    opt.zero_grad(); loss.backward()
    if pose.grad is not None: pose.grad[0] = 0
    if aff.grad is not None: aff.grad[0] = 0
    opt.step()
    if k % 100 == 0: print(f'iter {k} vue {v["nom"]} perte {float(loss):.4f}', flush=True)
apres = pertes()

with torch.no_grad():
    P = (P0 + dP).cpu().numpy(); fdc = (torch.sigmoid(cl).cpu().numpy() - .5) / C0; sc = ls.cpu().numpy(); o = op.cpu().numpy()
d = np.array(e.data).copy()
for j, k in enumerate('xyz'): d[k] = P[:, j]
for j in range(3): d[f'f_dc_{j}'] = fdc[:, j]; d[f'scale_{j}'] = sc[:, j]
d['opacity'] = o
PlyData([PlyElement.describe(d, 'vertex')], text=False).write(str(OUT))
dep = np.linalg.norm(dP.detach().cpu().numpy(), axis=1) * 1000
rep = dict(vues=[v['nom'] for v in V], tenues=OPT['tenir'], psnr_avant=avant, psnr_apres=apres, pixels=[v['px'] for v in V],
           pose_deg=[round(float(pose[i, :3].norm()) * 180 / math.pi, 3) for i in range(nv)], pose_mm=[round(float(pose[i, 3:].norm()) * 1000, 2) for i in range(nv)],
           deplacement_mm=dict(median=round(float(np.median(dep)), 3), p99=round(float(np.percentile(dep, 99)), 3)), iters=it, secondes=round(time.time() - t0, 1))
json.dump(rep, open(str(OUT) + '.json', 'w', encoding='utf-8'), indent=1)
print('OK optim', json.dumps(rep))
