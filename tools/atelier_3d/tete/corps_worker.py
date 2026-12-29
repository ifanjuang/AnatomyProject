"""Venv SAM3D-Body : corps sur plusieurs photos (un seul chargement), morphologie commune robuste, corps au repos. usage : corps_worker.py <job.json>"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import json, os, sys, warnings
os.environ['HF_HUB_OFFLINE'] = '1'; os.environ['MOMENTUM_ENABLED'] = '1'; warnings.simplefilter('ignore')
import numpy as np, torch
from pathlib import Path
from PIL import Image
J = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8')); B = Path((moteur('SAM3D-Body'))); C = B / 'checkpoints/sam-3d-body-dinov3'; sys.path.insert(0, str(B / 'src'))
from sam_3d_body import load_sam_3d_body, SAM3DBodyEstimator
model, cfg = load_sam_3d_body(str(C / 'model.ckpt'), device=torch.device('cuda'), mhr_path=str(C / 'assets/mhr_model.pt'))
est = SAM3DBodyEstimator(sam_3d_body_model=model, model_cfg=cfg, human_detector=None, human_segmentor=None, fov_estimator=None); O = Path(J['sortie']); R = {}
for n, p in J['photos'].items():
    im = np.asarray(Image.open(p['rgb']).convert('RGB')); H, Wd = im.shape[:2]; k = None
    if p.get('focale'): k = torch.tensor([[[p['focale'], 0, (Wd - 1) / 2], [0, p['focale'], (H - 1) / 2], [0, 0, 1.]]], dtype=torch.float32)
    r = est.process_one_image(im, bboxes=np.asarray(p['bbox'], np.float32), cam_int=k)
    if not r: print('personne :', n); continue
    r = r[0]; g = lambda x: np.asarray(r[x]); K2 = g('pred_keypoints_2d').reshape(-1, 2)[:15]; ins = (K2[:, 0] > 0) & (K2[:, 0] < Wd) & (K2[:, 1] > 0) & (K2[:, 1] < H); vu = float(ins[5:15].mean())
    np.savez_compressed(O / f'{n}.npz', V=g('pred_vertices') + g('pred_cam_t'), focale=float(np.ravel(g('focal_length'))[0]), hw=[H, Wd], kp2d=g('pred_keypoints_2d'), kp3d=g('pred_keypoints_3d') + g('pred_cam_t'), forme=g('shape_params'), echelle=g('scale_params'), vu=vu)
    R[n] = (np.ravel(g('shape_params')), np.ravel(g('scale_params')), vu); print(n, 'corps dans le cadre', round(100 * vu), '%', flush=True)
noms = list(R); S, E, w = (np.stack([R[n][i] for n in noms]) for i in range(3)); w = np.maximum(w, .05) ** 2
def med(X):                                                            # mediane ponderee par la part du corps visible
    o = np.argsort(X, 0); c = np.cumsum(w[o], 0) / w.sum(); i = (c >= .5).argmax(0); return np.take_along_axis(X, o, 0)[i, np.arange(X.shape[1])]
t = lambda x: torch.tensor(np.atleast_2d(x), dtype=torch.float32, device='cuda'); hd = model.head_pose
def repos(s, e, pose=None):
    n = len(np.atleast_2d(s)); z = lambda d: torch.zeros(n, d, device='cuda'); P = z(133) if pose is None else t(pose).repeat(n, 1)
    with torch.no_grad(): v, k = hd.mhr_forward(z(3), z(3), P, z(2 * hd.num_hand_comps), t(e), t(s), z(hd.num_face_comps), return_keypoints=True)
    return v.cpu().numpy(), k.cpu().numpy()
sm, em = med(S), med(E); v, k = repos(sm, em); vi, ki = repos(S, E); v0, k0 = repos(sm * 0, em * 0)
np.savez_compressed(O / 'morpho.npz', V=v[0], kp=k[0], V_photos=vi, kp_photos=ki, V_moyen=v0[0], kp_moyen=k0[0], noms=np.array(noms), poids=w, forme=sm, echelle=em, faces=hd.faces.cpu().numpy())
print('OK morphologie sur', len(noms), 'photo(s)')
