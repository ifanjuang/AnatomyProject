"""Juge de profondeur par les AUTRES photos : les splats (couleurs de la photo principale) sont rendus depuis la camera de chaque autre
photo et compares a cette photo. Si la profondeur est fausse, le nez, la machoire, les joues se decalent : la ressemblance baisse.
worker (SHARP_PY), -I -X utf8.   usage : juge_profondeur.py <dossier tete> <sortie.json> [planche.jpg] [ply=etiquette ...]
Passage camera principale -> camera de la photo n par le repere tete FLAME (calage_rayons.repere) de chaque photo.
Mesures sur la peau de la photo n (Sapiens2 3 + 24/25, la ou le rendu est opaque) :
  structure : correlation des formes (laplacien de gaussienne, sigma 5 px a 1024 px : yeux, nez, bouche, contours) rendu / photo ;
  reperes_pct_iod : reperes MediaPipe detectes sur le rendu (pose sur la photo) contre ceux de la photo, ecart median en % de
                l'ecart des iris, par groupe (contour, nez, yeux, sourcils ; bouche exclue) : insensible a la couleur, le signe le plus
                direct d'une forme ou d'une profondeur fausse (vert = photo, magenta = rendu sur la planche) ;
  psnr_couleur_ajustee : psnr apres un gain/offset de couleur par canal (les photos n'ont pas la meme balance).
L'expression differe d'une photo a l'autre : ces mesures servent a COMPARER des variantes (conformer, relief, focale), pas dans l'absolu."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, os, json, glob, numpy as np, cv2
from pathlib import Path
from PIL import Image, ImageOps
from scipy import ndimage as ndi
from scipy.spatial.transform import Rotation
sys.path.insert(0, str(Path(__file__).parent))
import gsplat_env  # noqa: F401
import torch
from plyfile import PlyData
from gsplat import rasterization
from calage_rayons import repere

R = Path(sys.argv[1]); out = Path(sys.argv[2]); planche = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3].endswith('.jpg') else None
args = sys.argv[4:] if planche else sys.argv[3:]
SP = R / 'splats'; J = json.load(open(SP / 'travail.json', encoding='utf-8')); rg = json.load(open(R / 'reglages.json', encoding='utf-8'))
LIST = [a.rsplit('=', 1) for a in args] or [[p, Path(p).stem] for p in ('tete_hybride.ply', 'tete_sapiens.ply', 'tete_sharp.ply') if (SP / p).exists()]
LIST = [[str(SP / p) if not os.path.isabs(p) else p, l] for p, l in LIST]
RAW = Path(J['cam']).parent.parent; maitre = Path(J['cam']).parent.name
o0, R0 = repere(np.load(J['cam'])['Xc'])
autres = [n for n in rg.get('vues', {}) if n != maitre and (RAW / n / 'cam_tete.npz').exists()]
if os.environ.get('JUGE_VUES'): autres = [n for n in autres if n in os.environ['JUGE_VUES'].split(',')]   # vues non utilisees par un affinage
N = 1024


def load(p):
    e = PlyData.read(p)['vertex']; g = lambda *k: np.stack([np.asarray(e[x], np.float64) for x in k], 1)
    return g('x', 'y', 'z'), g('rot_0', 'rot_1', 'rot_2', 'rot_3'), np.exp(g('scale_0', 'scale_1', 'scale_2')), 1 / (1 + np.exp(-g('opacity')[:, 0])), np.clip(g('f_dc_0', 'f_dc_1', 'f_dc_2') * .28209479177387814 + .5, 0, 1)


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
    A = R0 @ Rn.T                                       # p_n = (p_0 - o0) @ A + on
    L = (np.array(json.load(open(RAW / n / 'mp.json'))[n]['L']) - [cx - half, cy - half]) * sc
    return dict(nom=Path(rg['vues'][n]).name, A=A, on=on, K=Kc, L=L, photo=rec(img, cv2.INTER_AREA).astype(np.float32) / 255, seg=rec(seg, cv2.INTER_NEAREST))


def rend(s, v):
    P, q, sc_, o, c = s; Pn = (P - o0) @ v['A'] + v['on']
    qn = (Rotation.from_matrix(v['A'].T) * Rotation.from_quat(q[:, [1, 2, 3, 0]])).as_quat()[:, [3, 0, 1, 2]]
    t = lambda x: torch.tensor(x, dtype=torch.float32).cuda()
    with torch.no_grad():
        r, a, _ = rasterization(t(Pn), torch.nn.functional.normalize(t(qn), dim=1), t(sc_), t(o), t(c), torch.eye(4).cuda()[None], t(v['K'])[None], N, N)
    return r[0].clamp(0, 1).cpu().numpy(), a[0, ..., 0].cpu().numpy()


log = lambda x: ndi.gaussian_laplace(cv2.cvtColor((x * 255).astype(np.uint8), cv2.COLOR_RGB2GRAY).astype(np.float32), 5)


def mesures(r, a, v):
    m = np.isin(v['seg'], [3, 24, 25]) & (a > .9); m = ndi.binary_erosion(m, iterations=4)
    if m.sum() < 500: return None
    p = v['photo']; lr, lp = log(r), log(p)
    st = float(np.corrcoef(lr[m], lp[m])[0, 1])
    X = np.c_[r[m], np.ones(m.sum())]; rf = r.copy(); rf[m] = X @ np.linalg.lstsq(X, p[m], rcond=None)[0]
    ps = float(10 * np.log10(1 / max(np.mean((rf[m] - p[m]) ** 2), 1e-10)))
    return dict(structure=round(st, 4), psnr_couleur_ajustee=round(ps, 2), pixels=int(m.sum()))


# groupes de reperes MediaPipe (bouche exclue : l'expression change d'une photo a l'autre)
GR = dict(contour=[10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109],
          nez=[1, 2, 4, 5, 6, 19, 45, 48, 64, 94, 98, 115, 168, 195, 197, 220, 275, 278, 294, 327, 344, 440],
          yeux=[33, 7, 163, 144, 145, 153, 154, 155, 133, 263, 249, 390, 373, 374, 380, 381, 382, 362, 468, 473],
          sourcils=[70, 63, 105, 66, 107, 336, 296, 334, 293, 300])


def reperes_rendus(images):
    import subprocess, tempfile
    d = Path(tempfile.mkdtemp(dir=(RAC + '/tmp'))); job = {}
    for k, im in images.items():
        f = d / f'{k}.png'; Image.fromarray(im).save(f); job[k] = str(f)
    (d / 'job.json').write_text(json.dumps(job)); code = d / 'mp.py'
    code.write_text('''import sys, json, numpy as np, mediapipe as mp
from PIL import Image
from mediapipe.tasks import python as mpt
from mediapipe.tasks.python import vision
det = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=mpt.BaseOptions(model_asset_path=r"@RAC@/Face3D/mediapipe_models/face_landmarker.task"), num_faces=1))
out = {}
for k, f in json.load(open(sys.argv[1])).items():
    im = np.array(Image.open(f).convert("RGB")); r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(im)))
    out[k] = [[p.x * im.shape[1], p.y * im.shape[0]] for p in r.face_landmarks[0]] if r.face_landmarks else None
json.dump(out, open(sys.argv[2], "w"))
'''.replace('@RAC@', RAC))
    subprocess.run([(RAC + '/Face3D/venv-mp/Scripts/python.exe'), '-I', str(code), str(d / 'job.json'), str(d / 'out.json')], check=True, capture_output=True)
    out = json.load(open(d / 'out.json')); import shutil; shutil.rmtree(d, ignore_errors=True); return out


def ecarts(Lr, v):
    if Lr is None: return None
    Lr = np.asarray(Lr); Lp = v['L']; iod = np.linalg.norm(Lp[468] - Lp[473]); e = np.linalg.norm(Lr - Lp, axis=1) / iod * 100
    return {g: round(float(np.median(e[i])), 2) for g, i in GR.items()} | {'tous_sauf_bouche': round(float(np.median(e[sum(GR.values(), [])])), 2)}


V = {n: vue(n) for n in autres}; res, rows, ims = {}, [], {}
for i, (p, lab) in enumerate(LIST):
    s = load(p); res[lab] = {}
    for j, (n, v) in enumerate(V.items()):
        r, a = rend(s, v); res[lab][v['nom']] = mesures(r, a, v) or {}
        bg = (v['photo'] * (1 - a[..., None]) + r * a[..., None])          # rendu pose sur la photo (MediaPipe a besoin d'un contexte)
        ims[f'{i}_{j}'] = (bg * 255).astype(np.uint8)
Lr = reperes_rendus(ims)
for i, (p, lab) in enumerate(LIST):
    row = []
    for j, (n, v) in enumerate(V.items()):
        res[lab][v['nom']]['reperes_pct_iod'] = ecarts(Lr[f'{i}_{j}'], v)
        im = ims[f'{i}_{j}'].copy()
        if Lr[f'{i}_{j}']:
            for q_ in np.asarray(Lr[f'{i}_{j}'])[sum(GR.values(), [])].astype(int): cv2.circle(im, tuple(q_), 3, (255, 0, 255), -1)
            for q_ in v['L'][sum(GR.values(), [])].astype(int): cv2.circle(im, tuple(q_), 3, (0, 255, 0), -1)
        row.append(cv2.resize(im, (360, 360), interpolation=cv2.INTER_AREA))
    ok = [x for x in res[lab].values() if x.get('reperes_pct_iod')]
    res[lab]['moyenne'] = ({k: round(float(np.mean([x[k] for x in ok])), 4) for k in ('structure', 'psnr_couleur_ajustee')} |
                           {k: round(float(np.mean([x['reperes_pct_iod'][k] for x in ok])), 2) for k in list(GR) + ['tous_sauf_bouche']}) if ok else None
    print(lab, json.dumps(res[lab]['moyenne']), flush=True)
    if planche:
        im = np.hstack(row).copy(); t_ = f"{lab}  " + (f"ecart reperes {res[lab]['moyenne']['tous_sauf_bouche']:.1f} % iod (contour {res[lab]['moyenne']['contour']:.1f}, nez {res[lab]['moyenne']['nez']:.1f})" if ok else '')
        cv2.putText(im, t_, (8, 24), 0, .6, (255, 255, 255), 3); cv2.putText(im, t_, (8, 24), 0, .6, (0, 0, 0), 1); rows.append(im)
if planche and V:
    ph = np.hstack([cv2.resize((v['photo'] * 255).astype(np.uint8), (360, 360), interpolation=cv2.INTER_AREA) for v in V.values()]).copy()
    cv2.putText(ph, 'autres photos', (8, 24), 0, .6, (255, 255, 255), 3); cv2.putText(ph, 'autres photos', (8, 24), 0, .6, (0, 0, 0), 1)
    Image.fromarray(np.vstack([ph] + rows)).save(planche, quality=88)
json.dump(dict(tete=R.name, principale=Path(J['photo']).name, autres=[v['nom'] for v in V.values()], resultats=res), open(out, 'w', encoding='utf-8'), indent=1)
