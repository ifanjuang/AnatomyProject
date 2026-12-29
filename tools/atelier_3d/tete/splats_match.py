"""Splats MATCH (leur reseau et leurs poids, sans modification) sur nos photos ; leur maillage est remplace par le notre, passe dans leur topologie.
usage : splats_match.py <dossier tete> [miroir]   miroir : les autres photos servent aussi retournees   -> splats/tete_match.ply (worker)"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, time, faulthandler; faulthandler.dump_traceback_later(150, repeat=True); T_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, T_); import gsplat_env; from calage_rayons import ecrire_ply; sys.path.pop(0); RT = os.path.abspath(sys.argv[1])
B0 = (moteur('Essais3D') + '/'); sys.path[:0] = [B0 + 'match', B0 + 'libs']; os.chdir(B0 + 'match')
from unittest.mock import MagicMock; from importlib.machinery import ModuleSpec
for n in ('pyrender', 'rtree', 'tensorflow', 'pudb', 'omegaconf', 'skimage', 'dqtorch', 'plotly', 'plotly.graph_objects', 'plotly.express', 'plotly.io', 'pillow_avif', 'pandas', 'mediapy', 'gin'):
    m = MagicMock(); m.__spec__ = ModuleSpec(n, None); m.__name__ = n; m.__version__ = '0'; sys.modules[n] = m
sys.modules['gin'].configurable = lambda *a, **k: a[0] if a and callable(a[0]) else (lambda f: f)
import numpy as np, torch; from pathlib import Path; from PIL import Image, ImageOps; from scipy.interpolate import RBFInterpolator; from safetensors.torch import load_file
torch.compile = lambda m, *a, **k: m
from match.options import Options; from match.models.match_model import MatchModel
from match.utils import uv_util; del sys.modules['tensorflow']
uv_util.get_uvgrid_barycentric_coords = lambda t, r=1024, eps=0: (np.zeros((r, r, 2)), np.zeros((r, r, 3)), np.zeros((r, r, 1), np.int64), np.zeros((r, r, 1), bool), np.zeros((r, r, 3)), np.zeros((r, r, 3)))      # valeurs lues ensuite dans leurs poids
MIR = 'miroir' in sys.argv; RT = Path(RT); R = RT / 'travail' / f'9F-bake-uv-{RT.name}-multi-20261216'; fo = json.loads((R / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; O = RT / 'splats'; O.mkdir(exist_ok=True)
v, vt, F, FT = [], [], [], []
for l in open('assets/ava256/face_topology_cleaned.obj'):
    p = l.split()
    if p and p[0] == 'v': v.append([float(x) for x in p[1:4]])
    elif p and p[0] == 'vt': vt.append([float(x) for x in p[1:3]])
    elif p and p[0] == 'f': q = [x.split('/') for x in p[1:4]]; F.append([int(x[0]) - 1 for x in q]); FT.append([int(x[1]) - 1 for x in q])
v, vt, F, FT = np.array(v), np.array(vt), np.array(F), np.array(FT); mp = np.load('assets/flame/mapping_ava2flame.npz'); FA = (v[mp['vertex_indices']] * mp['barycentric_coordinates'][..., None]).sum(1); dist = mp['distances']; print('distances correspondance : mediane %.4f, p75 %.4f, max %.3f' % (np.median(dist), np.percentile(dist, 75), dist.max()))
def sim(A, B, ech=True):
    a, b = A.mean(0), B.mean(0); U, S, V = np.linalg.svd((B - b).T @ (A - a)); D = np.diag([1, 1, np.sign(np.linalg.det(U @ V))]); Q = U @ D @ V; s = (S * np.diag(D)).sum() / ((A - a) ** 2).sum() if ech else 1.; return s, Q, b - s * Q @ a
ok = np.where(dist <= np.percentile(dist, 60))[0]; ch = np.random.default_rng(0).permutation(ok)[:1500]
def vers_ava(X):
    s, Q, t = sim(FA[ok], X[ok]); A = s * FA @ Q.T + t; W = s * v @ Q.T + t; e = np.linalg.norm(A[ok] - X[ok], axis=1) * 1000
    r = RBFInterpolator(A[ch], (X - A)[ch], neighbors=80, smoothing=1e-7, kernel='thin_plate_spline'); print('  mesh -> topologie MATCH : ecart avant deformation %.1f mm, apres %.2f mm' % (np.median(e), np.median(np.linalg.norm(A[ok] + r(A[ok]) - X[ok], axis=1)) * 1000)); return W + r(W)
def uvmap(P, K, h, w):
    p = P @ K.T; z = p[:, 2]; p = p[:, :2] / z[:, None]; zb = np.full((h, w), 1e9); out = np.zeros((3, h, w), np.float32)
    for f, ft in zip(F, FT):
        t = p[f]; x0, y0 = np.maximum(np.floor(t.min(0)).astype(int), 0); x1, y1 = np.minimum(np.ceil(t.max(0)).astype(int) + 1, [w, h]); a, b, c = t[0], t[1] - t[0], t[2] - t[0]; d = b[0] * c[1] - b[1] * c[0]
        if x1 <= x0 or y1 <= y0 or abs(d) < 1e-9: continue
        gx, gy = np.meshgrid(np.arange(x0, x1) + .5 - a[0], np.arange(y0, y1) + .5 - a[1]); m1 = (gx * c[1] - gy * c[0]) / d; m2 = (b[0] * gy - b[1] * gx) / d; m0 = 1 - m1 - m2; zz = m0 * z[f[0]] + m1 * z[f[1]] + m2 * z[f[2]]; m = (m0 >= 0) & (m1 >= 0) & (m2 >= 0) & (zz < zb[y0:y1, x0:x1])
        zb[y0:y1, x0:x1][m] = zz[m]
        for k in range(2): out[k, y0:y1, x0:x1][m] = (m0 * vt[ft[0], k] + m1 * vt[ft[1], k] + m2 * vt[ft[2], k])[m]
        out[2, y0:y1, x0:x1][m] = 1
    return out
H, W = 640, 512; vues = [pr] + [k for k in fo['vues'] if k != pr and (R / k / 'sapiens_raw_0.npz').exists()]; D = []
VT_ = np.load(B0 + 'flame_gabarit.npy').astype(float)
from scipy.spatial import cKDTree; SY = cKDTree(VT_).query(VT_ * [-1, 1, 1])[1]; print('symetrie FLAME, ecart max mm', np.linalg.norm(VT_[SY] - VT_ * [-1, 1, 1], axis=1).max() * 1000)
for k, mi in [(k, 0) for k in vues] + [(k, 1) for k in vues[1:] if MIR]:
    z = np.load(R / k / 'cam_tete.npz'); s = np.load(R / k / 'sapiens_raw_0.npz'); X_ = z['Xc'].astype(np.float64); X_ = (X_ * [-1, 1, 1])[SY] if mi else X_; P = vers_ava(X_); K = z['K'].astype(np.float64).copy(); im = s['rgb'].astype(np.float32) / 255; a = s['alpha'].astype(np.float32); K[:2, 2] -= s['crop_xy']
    if mi: im = im[:, ::-1].copy(); a = a[:, ::-1].copy(); K[0, 2] = im.shape[1] - K[0, 2]
    c = P.mean(0); ech = 1420 * c[2] / K[0, 0]; u = K @ c; u = u[:2] / u[2]
    import cv2; M = np.array([[ech, 0, W / 2 - ech * u[0]], [0, ech, H * .55 - ech * u[1]]]); inter = cv2.INTER_AREA if ech < 1 else cv2.INTER_CUBIC; flou = max(.01, (1 / ech - 1) * .5); im2 = cv2.GaussianBlur(im, (0, 0), flou) if ech < .9 else im
    im2 = cv2.warpAffine(im2, M, (W, H), flags=cv2.INTER_CUBIC, borderValue=(1, 1, 1)); a2 = cv2.warpAffine(a, M, (W, H), flags=cv2.INTER_LINEAR, borderValue=0); K2 = K.copy(); K2[:2] *= ech; K2[:2, 2] += M[:, 2]; D.append(dict(k=k + ('_miroir' if mi else ''), P=P, K=K2, im=np.clip(im2, 0, 1), a=a2, uv=uvmap(P, K2, H, W))); print(k, 'echelle photo %.2f' % ech)
P0 = D[0]['P']; C = P0.mean(0); fr = np.array(json.load(open('assets/ava256/vertex_groups_with_neck_and_scalp.json'))['fitting_region_skin'])
for d in D:
    _, Q, t = sim(d['P'][fr], P0[fr], False); E = np.eye(4); E[:3, :3] = Q; E[:3, 3] = t - C; d['c2w'] = E; print(d['k'], 'ecart a la tete principale apres pose rigide : %.1f mm' % (np.median(np.linalg.norm(d['P'][fr] @ Q.T + t - P0[fr], axis=1)) * 1000))
vide = dict(k='vide', im=np.ones((H, W, 3), np.float32), a=np.zeros((H, W), np.float32), uv=np.zeros((3, H, W), np.float32), K=D[0]['K'], c2w=D[0]['c2w'])      # leur Sapiens lit les vues par paquets de 4 : vues blanches pour completer
VV = D + [vide] * (-len(D) % 4); print('vues', [d['k'] for d in VV])
b = lambda x: torch.from_numpy(np.asarray(x, np.float32))[None].cuda(); st = lambda f: b(np.stack([f(d) for d in VV]))
data = dict(image=st(lambda d: d['im'].transpose(2, 0, 1)), mask=st(lambda d: d['a'][None]), uv=st(lambda d: d['uv']), C2W=st(lambda d: d['c2w']), fxfycxcy=st(lambda d: [d['K'][0, 0] / W, d['K'][1, 1] / H, d['K'][0, 2] / W, d['K'][1, 2] / H]), verts=b(P0 - C), coarse_verts=b(P0 - C)); data['sg_parts'] = torch.zeros_like(data['mask'])
A = 'assets/'; opt = Options(uv_res=1024, uv_patch_size=16, num_blocks=6, n_neighbors=100, use_sapiens_features=True, skip_connection=True, input_res=H, output_res=H, num_input_views=len(VV), num_views=len(VV), num_render_views=len(VV), input_bg='white', output_bg='white', segmentation_labels_path=A + 'ava256/segmentation_labels.json', sapiens_ckpt_path=A + 'sapiens/sapiens_1b_epoch_173_torchscript.pt2', template_mesh_vertex_groups_path=A + 'ava256/vertex_groups_with_neck_and_scalp.json')
t0 = time.time(); net = MatchModel(opt); r = net.load_state_dict(load_file(A + 'pretrained_models/match/uv_res_1024/checkpoints/860000/model.safetensors'), strict=False); print('poids : manquants', r.missing_keys[:6], len(r.missing_keys), 'en trop', r.unexpected_keys[:6], '%.0f s' % (time.time() - t0), flush=True)
f2 = net.gs_renderer.rasterization_fn; net.gs_renderer.rasterization_fn = lambda **k: f2(**{**k, 'colors': k['colors'][None].expand(len(k['viewmats']), -1, -1), 'packed': False}); net.eval(); net.to(torch.device('cuda')); torch.cuda.reset_peak_memory_stats(); t0 = time.time()
with torch.no_grad(), torch.amp.autocast('cuda', torch.bfloat16): g = net.forward_gaussians(data); g = net.mask_gaussians(g)
g = {k: x.float() for k, x in g.items()}; print('calcul %.1f s, %.1f Go, %d gaussiennes' % (time.time() - t0, torch.cuda.max_memory_allocated() / 2**30, g['xyz'].shape[-2]))
q = lambda k: g[k][0, 0, ..., 0].T.cpu().numpy().astype(np.float64); sc_ = q('scale'); sc_ = np.c_[sc_[:, :2], np.full(len(sc_), 1e-4)]; op = q('opacity')[:, 0]; k = op > .02; ro = q('rotation'); ro /= np.linalg.norm(ro, axis=1, keepdims=True)      # leurs points sont des disques
ecrire_ply(O / 'tete_match.ply', q('xyz')[k] + C, q('rgb')[k].clip(0, 1), op[k], sc_[k], ro[k]); print('splats MATCH', int(k.sum()))
