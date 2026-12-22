"""Juge des splats d'une tete : rendu gsplat depuis la camera de la photo principale et tete tournee. worker (SHARP_PY), -I -X utf8.
usage : juge_splats.py <dossier tete> <sortie.json> [planche.jpg] [nom.ply=etiquette ...]   (defaut : tous les .ply de splats/)
Mesures, par PLY :
  face   : rendu depuis la camera principale sur le recadrage de la tete (2048 px, JUGE_PX), compare a la photo :
           psnr_peau / psnr_cheveux (masques Sapiens2 : 3 visage-cou + 24/25 levres ; 4 cheveux), et detail_peau = energie des
           hautes frequences (laplacien) du rendu / celle de la photo sur la peau (1 = aussi fin que la photo, < 1 = plus flou,
           > 1 = bruit ou gravier) ;
  tourne : tete tournee de -45, -25, +25, +45 deg autour du centre FLAME : trous = part de la silhouette remplie ou l'opacite < 0.5 ;
  poids  : nombre de splats, taille du PLY.
Les couleurs des splats viennent de la photo : le psnr de face dit surtout si rien n'est perdu ou abime ; les trous disent si ca tient
quand on tourne. Controle, pas une mesure physique."""
import sys, os, json, glob, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).parent)); import gsplat_env  # noqa: F401  (compilateur et cache CUDA de gsplat, sur Q:)
import torch
from plyfile import PlyData
from gsplat import rasterization

R = Path(sys.argv[1]); out = Path(sys.argv[2]); planche = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3].endswith('.jpg') else None
args = sys.argv[4:] if planche else sys.argv[3:]
SP = R / 'splats'; J = json.load(open(SP / 'travail.json', encoding='utf-8')); f = float(J['focale'])
LIST = [a.rsplit('=', 1) for a in args] or [[p, Path(p).stem] for p in sorted(glob.glob(str(SP / '*.ply'))) if 'brut' not in p]
LIST = [[str(SP / p) if not os.path.isabs(p) else p, l] for p, l in LIST]
img = np.asarray(ImageOps.exif_transpose(Image.open(J['photo'])).convert('RGB')); H, W = img.shape[:2]
cam = np.load(J['cam']); Xc = cam['Xc']; CTR = torch.tensor(Xc.mean(0), dtype=torch.float32).cuda()
raw = Path(J['cam']).parent / 'sapiens_raw_0.npz'; S = np.load(raw); sg, (sx, sy) = S['seg'], S['crop_xy']
seg = np.zeros((H, W), np.uint8); h_, w_ = sg.shape; seg[sy:sy + h_, sx:sx + w_] = sg[:H - sy, :W - sx]
u = f * Xc[:, 0] / Xc[:, 2] + W / 2; v = f * Xc[:, 1] / Xc[:, 2] + H / 2
cx, cy = int(u.mean()), int(v.mean()); half = int(max(np.ptp(u), np.ptp(v)) * .8); N = int(os.environ.get("JUGE_PX", 2048)); sc = N / (2 * half)


def load(p):
    e = PlyData.read(p)['vertex']; g = lambda *k: torch.tensor(np.stack([np.asarray(e[x], np.float32) for x in k], 1)).cuda()
    return (g('x', 'y', 'z'), torch.nn.functional.normalize(g('rot_0', 'rot_1', 'rot_2', 'rot_3'), dim=1), torch.exp(g('scale_0', 'scale_1', 'scale_2')),
            torch.sigmoid(g('opacity')[:, 0]), (g('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5).clamp(0, 1))


def rend(s, yaw=0.):
    P, q, sc_, o, c = s
    if yaw:
        Rn = Rotation.from_euler('y', yaw, degrees=True); Rt = torch.tensor(Rn.as_matrix(), dtype=torch.float32).cuda()
        P = (P - CTR) @ Rt.T + CTR; q = torch.tensor((Rn * Rotation.from_quat(q.cpu().numpy()[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]], dtype=torch.float32).cuda()
    K = torch.tensor([[f * sc, 0, (W / 2 - cx + half) * sc], [0, f * sc, (H / 2 - cy + half) * sc], [0, 0, 1]], dtype=torch.float32).cuda()
    with torch.no_grad():
        r, a, _ = rasterization(P, q, sc_, o, c, torch.eye(4).cuda()[None], K[None], N, N)
    return r[0].clamp(0, 1).cpu().numpy(), a[0, ..., 0].cpu().numpy()


def recadre(x, interp):
    y0, x0 = cy - half, cx - half; pad = ((max(-y0, 0), max(y0 + 2 * half - x.shape[0], 0)), (max(-x0, 0), max(x0 + 2 * half - x.shape[1], 0))) + ((0, 0),) * (x.ndim - 2)
    xp = np.pad(x, pad); c = xp[y0 + pad[0][0]:y0 + pad[0][0] + 2 * half, x0 + pad[1][0]:x0 + pad[1][0] + 2 * half]
    return cv2.resize(c, (N, N), interpolation=interp)


ph = recadre(img, cv2.INTER_AREA).astype(np.float32) / 255; sgc = recadre(seg, cv2.INTER_NEAREST)
peau = np.isin(sgc, [3, 24, 25]); chev = sgc == 4
peau = ndi.binary_erosion(peau, iterations=3); chev = ndi.binary_erosion(chev, iterations=3)
_d = ndi.distance_transform_edt(np.isin(sgc, [3])); zy, zx = np.unravel_index(np.argmax(_d), _d.shape); zr = int(N * .065)
Z = (slice(max(zy - zr, 0), zy + zr), slice(max(zx - zr, 0), zx + zr))      # zoom : centre de la plus grande zone de peau
lap = lambda x: cv2.Laplacian(cv2.cvtColor((x * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32), cv2.CV_32F)
Lp = lap(ph)
psnr = lambda a, b, m: round(float(10 * np.log10(1 / max(np.mean((a[m] - b[m]) ** 2), 1e-10))), 2) if m.sum() > 100 else None
res, rows = {}, []
for p, lab in LIST:
    s = load(p); r0, a0 = rend(s); ok_p = peau & (a0 > .9); ok_c = chev & (a0 > .9)
    d = dict(splats=int(s[0].shape[0]), mo=round(os.path.getsize(p) / 2 ** 20, 1), psnr_peau=psnr(r0, ph, ok_p), psnr_cheveux=psnr(r0, ph, ok_c),
             couverture_peau=round(float((a0[peau] > .9).mean()), 3) if peau.any() else None,
             detail_peau=round(float(lap(r0)[ok_p].std() / max(Lp[ok_p].std(), 1e-6)), 3) if ok_p.sum() > 100 else None, trous={})
    vis = [r0]
    for yaw in (-45, -25, 25, 45):
        r, a = rend(s, yaw); sil = ndi.binary_fill_holes(ndi.binary_closing(a > .5, iterations=6)); tr = sil & (a < .5)
        d['trous'][str(yaw)] = round(float(tr.sum() / max(sil.sum(), 1)), 4)
        if yaw in (-45, 25): vis.append(r)
    d['trous_moyen'] = round(float(np.mean(list(d['trous'].values()))), 4); res[lab] = d
    print(lab, json.dumps(d), flush=True)
    if planche:
        t = [cv2.resize((x * 255).astype(np.uint8), (420, 420), interpolation=cv2.INTER_AREA) for x in vis]
        z = (r0[Z] * 255).astype(np.uint8)     # zoom sur la peau
        row = np.hstack(t + [cv2.resize(z, (420, 420), interpolation=cv2.INTER_NEAREST)]).copy()
        txt = f"{lab}  {d['splats'] // 1000} k  trous {d['trous_moyen'] * 100:.1f} %  detail {d['detail_peau']}"
        cv2.putText(row, txt, (8, 26), 0, .7, (255, 255, 255), 3); cv2.putText(row, txt, (8, 26), 0, .7, (0, 0, 0), 1); rows.append(row)
if planche:
    pz = (ph[Z] * 255).astype(np.uint8); t0 = cv2.resize((ph * 255).astype(np.uint8), (420, 420), interpolation=cv2.INTER_AREA)
    blanc = np.full((420, 420, 3), 255, np.uint8); row = np.hstack([t0, blanc, blanc, cv2.resize(pz, (420, 420), interpolation=cv2.INTER_NEAREST)]).copy()
    cv2.putText(row, 'photo (face / zoom)', (8, 26), 0, .7, (0, 0, 0), 2); rows.insert(0, row)
    Image.fromarray(np.vstack(rows)).save(planche, quality=88)
json.dump(dict(tete=R.name, photo=Path(J['photo']).name, resultats=res), open(out, 'w', encoding='utf-8'), indent=1)
