"""Tete FLAME -> topologie MetaHuman avec TOPOS-VAE (local). venv TOPOS, -X utf8, ATTN_BACKEND=sdpa.
usage : topos_flame.py <cam_tete_repos.npz> <sortie dir>
1. FLAME (camera : y bas, z vers l'avant) -> repere TOPOS (y haut, z vers le visage), calage par similitude (ICP) du visage FLAME sur le gabarit MetaHuman ;
2. nuage de 32 768 points + normales : surface FLAME (sans globes) + gabarit la ou FLAME n'a rien (bas du cou, epaules du gabarit) ;
3. TOPOS-VAE -> maillage MetaHuman, ramene dans le repere de la tete FLAME (metres) ; ecart au visage FLAME en mm.
Sorties : <sortie>/metahuman.obj (repere FLAME camera), nuage.npz, rapport.json"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import os, sys, json, subprocess, numpy as np, trimesh
from pathlib import Path
from scipy.spatial import cKDTree
sys.path.insert(0, str(Path(__file__).parent))
import types; sys.modules.setdefault("cv2", types.ModuleType("cv2"))   # flame_outils n utilise cv2 que dans des fonctions dont on n a pas besoin
from flame_outils import F, idx
TOPOS = Path((moteur('TOPOS') + '/src')); X = np.load(sys.argv[1])['Xc'].astype(np.float64); O = Path(sys.argv[2]); O.mkdir(parents=True, exist_ok=True)
tv = np.load(TOPOS / 'data/template_vertices.npz')['vertices'].astype(np.float64); tf = np.load(TOPOS / 'data/faces.npy')
gab = trimesh.Trimesh(tv, tf, process=False)
def proche(m, n=300000):
    """plus proche point de surface (approche par un nuage dense : pas de rtree dans ce venv)"""
    p, _ = trimesh.sample.sample_surface_even(m, n, seed=2); a = cKDTree(p)
    def f(Q): d, i = a.query(Q); return p[i], d
    return f
pg_ = proche(gab)
Y = X * np.array([1, -1, -1])                                        # rotation de 180 deg autour de x : y haut, visage vers +z
ok = np.ones(5023, bool)
for k in ('left_eyeball', 'right_eyeball'): ok[idx(k)] = False
FT = F[ok[F].all(1)]; visage = np.unique(np.concatenate([idx(k) for k in ('face', 'nose', 'forehead', 'eye_region', 'lips')]))
# depart : pointes du nez et sommets du crane alignes
nf, ng = Y[visage][np.argmax(Y[visage][:, 2])], tv[np.argmax(tv[:, 2])]
s = (tv[:, 1].max() - ng[1]) / (Y[:, 1].max() - nf[1]); t = ng - s * nf; R = np.eye(3)
def icp(s, R, t, n=30):
    """ICP rigide a echelle fixee (une similitude libre retrecit la tete), visage FLAME -> gabarit"""
    for it in range(n):
        P = s * Y[visage] @ R.T + t; q, d = pg_(P); w = d < np.percentile(d, 90)
        a, b = s * Y[visage][w], q[w]; ma, mb = a.mean(0), b.mean(0); U, _, Vt = np.linalg.svd((b - mb).T @ (a - ma)); D = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
        R = U @ D @ Vt; t = mb - ma @ R.T
    P = s * Y[visage] @ R.T + t; _, d = pg_(P); return R, t, float(np.mean(d) / s)
from scipy.spatial import cKDTree as _K
tete = np.unique(FT)                                                  # sommets FLAME sans globes
def deux_sens(s, R, t):
    """ecart moyen dans les deux sens sur toute la tete (crane compris), ramene a la taille : fixe l'echelle"""
    Z = s * Y[tete] @ R.T + t; g = tv[tv[:, 1] > Z[:, 1].min() + .05 * s]
    return (_K(tv).query(Z)[0].mean() + _K(Z).query(g)[0].mean()) / s
s0 = s; best = None
for f_ in np.geomspace(.7, 1.5, 13):
    R_, t_, _ = icp(s0 * f_, np.eye(3), ng - s0 * f_ * nf); e = deux_sens(s0 * f_, R_, t_)
    if best is None or e < best[3]: best = (s0 * f_, R_, t_, e)
s, R, t, _ = best; R, t, _ = icp(s, R, t, 20)
Z = s * Y @ R.T + t; fl = trimesh.Trimesh(Z, FT, process=False)
pf, fi = trimesh.sample.sample_surface_even(fl, 40000, seed=0); nfl = fl.face_normals[fi]
pg, gi = trimesh.sample.sample_surface_even(gab, 40000, seed=1); _, dg = proche(fl)(pg)
seuil = .012 * s; loin = (dg > seuil) & (pg[:, 1] < (s * Y[tete] @ R.T + t)[:, 1].min() + .02 * s)   # seulement sous la coupe du cou FLAME                                       # gabarit gardé seulement loin de la tete FLAME (~1 cm a cette echelle)
pts = np.vstack([pf, pg[loin]]); nrm = np.vstack([nfl, gab.face_normals[gi][loin]])
sel = np.random.default_rng(0).choice(len(pts), 32768, replace=len(pts) < 32768); pts, nrm = pts[sel], nrm[sel]
c = .5 * (pts.max(0) + pts.min(0)); k = np.linalg.norm(pts - c, axis=1).max(); pn = (pts - c) / k
np.savez(O / 'nuage.npz', points=pn.astype(np.float32), normals=nrm.astype(np.float32))
env = {**os.environ, 'ATTN_BACKEND': 'sdpa', 'HF_HUB_OFFLINE': '1'}
r = subprocess.run([sys.executable, '-X', 'utf8', 'train_vae.py', '--config', 'configs/vae_test.yaml', 'DATA.test.test_pointcloud_path', str(O / 'nuage.npz'), 'SOLVER.logdir', str(O / 'logs')],
                   cwd=TOPOS, env=env, capture_output=True, text=True)
pred = O / 'logs/results/pred_mesh/nuage_pred.obj'
if not pred.exists(): sys.exit('TOPOS-VAE a echoue :\n' + r.stdout[-2000:] + r.stderr[-2000:])
m = trimesh.load(pred, process=False, force='mesh'); V = np.asarray(m.vertices) * k + c   # repere du gabarit cale
Vf = ((V - t) @ R / s) * np.array([1, -1, -1])                       # retour au repere FLAME camera (metres)
mh = trimesh.Trimesh(Vf, m.faces, process=False); mh.export(O / 'metahuman.obj')
# ecart : visage FLAME -> surface MetaHuman, et MetaHuman (zone du visage) -> surface FLAME
_, d1 = proche(mh)(X[visage]); flr = trimesh.Trimesh(X, FT, process=False)
pres = cKDTree(X[visage]).query(Vf)[0] < .01; _, d2 = proche(flr)(Vf[pres])
rap = {'echelle_calage': float(s), 'points_gabarit_ajoutes': int(loin.sum()), 'visage_flame_vers_mh_mm': {'median': float(1000 * np.median(d1)), 'p95': float(1000 * np.percentile(d1, 95)), 'max': float(1000 * d1.max())},
       'mh_vers_flame_mm': {'median': float(1000 * np.median(d2)), 'p95': float(1000 * np.percentile(d2, 95))}, 'sommets': int(len(Vf))}
json.dump(rap, open(O / 'rapport.json', 'w'), indent=1); print(json.dumps(rap))
