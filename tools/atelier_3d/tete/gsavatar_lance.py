"""usage : gsavatar_lance.py <depot> <donnees> <sortie> [--genre neutral] [--epoques 200] [--lot 2] [--apparence] [--images 60]
GaussianAvatar (aipixel, corps entier depuis une video) : prepare les donnees, entraine, rend des poses et ecrit corps.ply, sans modifier leur depot.
Leur chaine demande Linux, une fenetre OpenGL, pytorch3d, chumpy et des chemins a corriger dans cinq scripts ; ici tout est enchaine, sous Windows aussi.
<donnees> : images/, masks/ (memes noms), cameras.npz (intrinsic 3x3, extrinsic 4x4) et poses_optimized.npz (SMPL : betas, global_orient, body_pose, transl), le format d'InstantAvatar.
Les poses sont dans le repere de la camera : une camera qui bouge convient si l'estimateur de pose donne ses resultats dans ce repere."""
import argparse, os, pickle, shutil, sys, types
from pathlib import Path
import numpy as np

FICHIERS = ('assets/template_mesh_smpl_uv.obj', 'assets/smpl_faces.npy', 'assets/lbs_map_smpl_512.npy', 'assets/uv_masks/uv_mask512_with_faceid_smpl.npy')      # assets.zip des auteurs
RES, ENTREE, SH0 = 512, 128, .28209479177387814


def modele(genre): return f'assets/smpl_files/smpl/SMPL_{genre.upper()}.pkl'


def source_smpl(depot, genre):
    """SMPL 1.1.0 existe en .npz (simples tableaux, prefere) et en .pkl"""
    p = Path(depot) / modele(genre); return p.with_suffix('.npz') if p.with_suffix('.npz').is_file() else p


def absents(depot, genre): return [f for f in FICHIERS if not (Path(depot) / f).is_file()] + ([] if source_smpl(depot, genre).is_file() else [modele(genre) + ' (ou .npz)'])


# ---- modele SMPL : les fichiers officiels contiennent des objets chumpy, qui ne s'installe plus
class _Chumpy:
    def __setstate__(self, e): self.__dict__.update(e if isinstance(e, dict) else {})


def en_tableau(x):
    if not isinstance(x, _Chumpy): return x
    if 'x' in x.__dict__: return np.asarray(en_tableau(x.x))
    if 'a' in x.__dict__ and 'idxs' in x.__dict__: a = en_tableau(x.a).ravel()[np.asarray(x.idxs)]; f = x.__dict__.get('preferred_shape'); return a.reshape(f) if f is not None else a
    raise SystemExit('modele SMPL : objet chumpy inconnu, prendre la version 1.1.0 du site officiel')


class _Lecteur(pickle.Unpickler):
    def find_class(self, module, nom):
        if module.split('.')[0] == 'chumpy': return _Chumpy
        if module.split('.')[0] not in ('numpy', 'scipy', 'copy_reg', 'copyreg', 'builtins', '__builtin__', '_codecs'): raise pickle.UnpicklingError(f'contenu inattendu dans le modele SMPL : {module}.{nom}')
        return super().find_class(module, nom)


def sans_chumpy(source, cible):
    if Path(source).suffix == '.npz':
        with np.load(source) as z: d = {k: z[k] for k in z.files}         # sans objets : rien a executer dans ce fichier
    else:
        with open(source, 'rb') as f: d = {k: en_tableau(v) for k, v in _Lecteur(f, encoding='latin1').load().items()}
    f = {'v_template': (6890, 3), 'weights': (6890, 24), 'J_regressor': (24, 6890)}; faux = [k for k, s in f.items() if k not in d or tuple(d[k].shape) != s]
    if faux: raise SystemExit(f'{Path(source).name} : ce n’est pas un modele SMPL (6890 points, 24 articulations) : ' + ', '.join(faux))
    Path(cible).parent.mkdir(parents=True, exist_ok=True)
    with open(cible, 'wb') as f: pickle.dump(d, f, 2)


# ---- donnees
def parts(n):
    """leur partage : une image sur cinq mise de cote, la moitie sert de controle"""
    pas = int(n / (n // 5)); v = list(range(n))[pas // 2::pas]; return sorted(set(range(n)) - set(v)), v[:max(1, len(v) // 2)]


def lit_donnees(D):
    D = Path(D); I = sorted((D / 'images').glob('*.*')) if (D / 'images').is_dir() else []; M = {p.stem: p for p in (D / 'masks').glob('*.*')} if (D / 'masks').is_dir() else {}
    if len(I) < 10: raise SystemExit(f'images/ : {len(I)} image(s), il en faut au moins 10')
    sans = [p.name for p in I if p.stem not in M]
    if sans: raise SystemExit(f'masks/ : {len(sans)} masque(s) manquant(s), par exemple pour {sans[0]}')
    pf = next((D / n for n in ('poses_optimized.npz', 'poses.npz') if (D / n).is_file()), None)
    if pf is None or not (D / 'cameras.npz').is_file(): raise SystemExit('il manque cameras.npz ou poses_optimized.npz (poses SMPL de la video, voir la fiche du moteur)')
    c = np.load(D / 'cameras.npz'); K, X = np.asarray(c['intrinsic'], float), np.asarray(c['extrinsic'], float)
    if K.shape != (3, 3) or X.shape != (4, 4): raise SystemExit(f'cameras.npz : une seule camera attendue (3x3 et 4x4), recu {K.shape} et {X.shape}. Camera qui bouge : donner les poses dans le repere de la camera')
    p = dict(np.load(pf))
    if 'thetas' in p: p['global_orient'], p['body_pose'] = p['thetas'][..., :3], p['thetas'][..., 3:]
    n = len(I)
    for k, d in (('global_orient', 3), ('body_pose', 69), ('transl', 3)):
        if k not in p or p[k].reshape(len(p[k]), -1).shape != (n, d): raise SystemExit(f'{pf.name} : « {k} » doit avoir {n} lignes de {d} valeurs (une par image)')
        if not np.isfinite(p[k]).all(): raise SystemExit(f'{pf.name} : « {k} » contient des valeurs invalides')
    b = np.median(np.asarray(p['betas'], float).reshape(-1, np.shape(p['betas'])[-1]), 0)[:10]
    if len(b) != 10: raise SystemExit(f'{pf.name} : « betas » doit avoir 10 valeurs')
    return I, [M[p_.stem] for p_ in I], K, X, b, np.concatenate([p['global_orient'].reshape(n, 3), p['body_pose'].reshape(n, 69)], 1), p['transl'].reshape(n, 3)


# ---- carte des positions : leur version ouvre une fenetre OpenGL
def lit_uv(p):
    vt, ft = [], []
    for l in Path(p).read_text().splitlines():
        t = l.split()
        if t[:1] == ['vt']: vt.append([float(x) for x in t[1:3]])
        elif t[:1] == ['f']: ft.append([int(x.split('/')[1]) - 1 for x in t[1:4]])
    return np.array(vt), np.array(ft)


def carte_uv(vt, ft, n):
    """face et poids barycentriques de chaque pixel, ligne 0 en haut (v = 1), comme leur rendu ; face -1 hors du depliage"""
    f, B = np.full((n, n), -1), np.zeros((n, n, 3)); T = vt[ft] * n; T[..., 1] = n - T[..., 1]
    a, b, c = T[:, 0], T[:, 1], T[:, 2]; S = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    lo, hi = np.ceil(T.min(1) - .5).astype(int).clip(0), np.floor(T.max(1) - .5).astype(int).clip(max=n - 1)
    for k in np.nonzero((np.abs(S) > 1e-12) & (hi >= lo).all(1))[0]:
        x, y = np.meshgrid(np.arange(lo[k, 0], hi[k, 0] + 1), np.arange(lo[k, 1], hi[k, 1] + 1)); u, v = x + .5, y + .5
        w1 = ((u - a[k, 0]) * (c[k, 1] - a[k, 1]) - (v - a[k, 1]) * (c[k, 0] - a[k, 0])) / S[k]; w2 = ((b[k, 0] - a[k, 0]) * (v - a[k, 1]) - (b[k, 1] - a[k, 1]) * (u - a[k, 0])) / S[k]
        m = (w1 >= -1e-9) & (w2 >= -1e-9) & (w1 + w2 <= 1 + 1e-9); f[y[m], x[m]] = k; B[y[m], x[m]] = np.stack([1 - w1 - w2, w1, w2], -1)[m]
    return f, B


def positions(V, F, carte, comble=False):
    f, B = carte; m = f >= 0; P = np.zeros((*f.shape, 3), np.float32); P[m] = (V[F[f[m]]] * B[m][..., None]).sum(1)
    if comble:                                                             # un pixel de bord connu d'eux seuls prend son voisin, jamais l'origine
        from scipy.ndimage import distance_transform_edt
        P = P[tuple(distance_transform_edt(~m, return_distances=False, return_indices=True))]
    return P


# ---- leur code : modules absents remplaces par le strict necessaire
def remplacants():
    import torch
    from scipy.spatial.transform import Rotation as R
    t = types.ModuleType('pytorch3d.transforms'); t.euler_angles_to_matrix = lambda a, c: torch.tensor(R.from_euler(c, a.reshape(-1, 3).numpy()).as_matrix().reshape(*a.shape[:-1], 3, 3))
    t.matrix_to_axis_angle = lambda M: torch.tensor(R.from_matrix(M.reshape(-1, 3, 3).numpy()).as_rotvec().reshape(*M.shape[:-2], 3))
    p = types.ModuleType('pytorch3d'); p.transforms = t; sys.modules.update({'pytorch3d': p, 'pytorch3d.transforms': t})
    o = types.ModuleType('open3d'); o.geometry = types.SimpleNamespace(PointCloud=types.SimpleNamespace); o.utility = types.SimpleNamespace(Vector3dVector=lambda x: x); o.io = types.SimpleNamespace(write_point_cloud=lambda *a: None); sys.modules['open3d'] = o      # ne sert qu'a leurs nuages de controle


def adapte():
    """lecteurs d'images gardes d'un tour a l'autre (Windows les relancait a chaque tour) ; masques en memoire centrale : les torch recents refusent qu'un masque sur la carte trie un tableau reste en memoire centrale, l'inverse marche partout"""
    import torch, model.avatar_model as AM
    AM.AvatarModel.getTrainDataloader = lambda m: torch.utils.data.DataLoader(m.train_dataset, batch_size=m.batch_size, shuffle=True, num_workers=4, worker_init_fn=AM.worker_init_fn, drop_last=True, persistent_workers=True)
    g = AM.load_masks
    def f(*a, **k): x, v, u = g(*a, **k); return x, v.cpu(), u
    AM.load_masks = f


def reglages(o):
    from arguments import ModelParams, NetworkParams, OptimizationParams
    p = argparse.ArgumentParser(); l, q, n = ModelParams(p), OptimizationParams(p), NetworkParams(p); a = p.parse_args([str(x) for x in o]); return tuple(types.SimpleNamespace(**vars(x.extract(a))) for x in (l, n, q))      # objets simples : relus par les lecteurs d'images sans leurs modules


def corps_smpl(smplx, dossier, genre, beta, pose, trans):
    import torch
    with torch.no_grad(): r = smplx.SMPL(model_path=str(dossier), gender=genre, batch_size=1)(betas=beta, global_orient=pose[:, :3], body_pose=pose[:, 3:], transl=trans)
    return r.vertices[0].numpy(), r.A


def cartes_de_poses(dossier, smplx, sm, genre, beta, poses, trans, F, carte):
    import torch
    (dossier / 'inp_map').mkdir(parents=True, exist_ok=True); M = smplx.SMPL(model_path=str(sm), gender=genre, batch_size=1)
    for i in range(len(poses)):
        with torch.no_grad(): V = M(betas=beta, global_orient=poses[i:i + 1, :3], body_pose=poses[i:i + 1, 3:], transl=trans[i:i + 1]).vertices[0].numpy()
        np.savez(dossier / 'inp_map' / f'inp_posemap_{ENTREE}_{i:08d}.npz', **{f'posmap{ENTREE}': positions(V, F, carte)})


def ecrit_ply(p, X, C, s):
    """gaussiennes rondes et opaques, comme les leurs, au format 3DGS habituel"""
    n = len(X); s = np.log(np.maximum(np.asarray(s).reshape(n, -1)[:, :1], 1e-6)).repeat(3, 1); N = ['x', 'y', 'z', 'f_dc_0', 'f_dc_1', 'f_dc_2', 'opacity', 'scale_0', 'scale_1', 'scale_2', 'rot_0', 'rot_1', 'rot_2', 'rot_3']
    A = np.concatenate([X, (C - .5) / SH0, np.full((n, 1), 6.), s, np.tile([1., 0, 0, 0], (n, 1))], 1).astype('<f4')
    with open(p, 'wb') as f: f.write(('ply\nformat binary_little_endian 1.0\nelement vertex %d\n%send_header\n' % (n, ''.join(f'property float {k}\n' for k in N))).encode()); f.write(A.tobytes())


def main(a):
    G, S = Path(a.depot).resolve(), Path(a.sortie).resolve(); manque = absents(G, a.genre)
    if manque: raise SystemExit('GaussianAvatar : fichiers a deposer dans ' + str(G) + ' :\n' + '\n'.join('  - ' + m for m in manque) + '\nassets/ : « assets.zip », lien Google Drive de leur page (https://github.com/aipixel/GaussianAvatar). SMPL : compte gratuit sur https://smpl.is.tue.mpg.de')
    I, M, K, X, beta, poses, trans = lit_donnees(a.donnees); print(len(I), 'images', flush=True)
    os.chdir(G); sys.path.insert(0, str(G)); remplacants()                  # leur code lit ses fichiers depuis le dossier courant
    import torch, arguments
    from submodules import smplx
    propre = G / 'assets/smpl_files/sans_chumpy'; sans_chumpy(source_smpl(G, a.genre), propre / f'SMPL_{a.genre.upper()}.pkl')
    D = S / 'donnees'; beta = torch.tensor(beta[None], dtype=torch.float32); poses, trans = (torch.tensor(np.asarray(x), dtype=torch.float32) for x in (poses, trans)); F = np.load(G / 'assets/smpl_faces.npy').astype(int)
    cano, A = corps_smpl(smplx, propre, a.genre, beta, arguments.smpl_cpose_param, torch.tensor([[0, .30, 0]])); vt, ft = lit_uv(G / FICHIERS[0])
    if ft.shape != F.shape: raise SystemExit('assets/ : le depliage et les faces ne vont pas ensemble')
    grande = carte_uv(vt, ft, RES); leur = np.load(G / FICHIERS[3]).reshape(RES, RES); accord = float((((leur != -1) == (grande[0] >= 0))).mean()); print(f'depliage : accord {accord:.3f} avec leur masque', flush=True)
    if accord < .97: raise SystemExit('assets/ : le depliage ne correspond pas a leur masque')
    for nom, L in zip(('train', 'test'), parts(len(I))):
        d = D / nom
        for k, Z in (('images', I), ('masks', M)):
            (d / k).mkdir(parents=True, exist_ok=True)
            for i in L: shutil.copyfile(Z[i], d / k / (I[i].stem + Z[i].suffix))
        np.savez(d / 'cam_parms.npz', intrinsic=K, extrinsic=X); torch.save({'beta': beta, 'body_pose': poses[L], 'trans': trans[L]}, d / 'smpl_parms.pth'); torch.save(A, d / 'smpl_cano_joint_mat.pth')
        np.savez(d / f'query_posemap_{RES}_cano_smpl.npz', **{f'posmap{RES}': positions(cano, F, grande, True)})
    base = ['--source_path', D, '--smpl_model_path', propre, '--smpl_gender', a.genre, '--batch_size', a.lot, '--epochs', a.epoques, '--save_epoch', a.epoques]
    E1, E2 = S / 'etape1', S / 'etape2'; fin = f'net/iteration_{a.epoques}'
    import train
    adapte()
    print('etape 1 : corps, couleurs et poses', flush=True); torch.manual_seed(0); train.train(*reglages([*base, '--model_path', E1, '--train_stage', 1, '--pose_op_start_iter', 10]), [0], []); torch.cuda.empty_cache()
    petite = carte_uv(vt, ft, ENTREE) if a.apparence else None
    if a.apparence:
        r = torch.load(E1 / fin / 'net.pth', map_location='cpu', weights_only=False); d = D / 'train'; p, t = r['pose']['weight'], r['transl']['weight']; torch.save({'beta': beta, 'body_pose': p, 'trans': t}, d / 'smpl_parms_pred.pth')
        cartes_de_poses(d, smplx, propre, a.genre, beta, p, t, F, petite)
        print('etape 2 : apparence selon la pose', flush=True); train.train(*reglages([*base, '--model_path', E2, '--train_stage', 2, '--stage1_out_path', E1 / fin]), [0], []); torch.cuda.empty_cache()
    rendus(a, S, G, base, E1, E2, smplx, propre, F, petite); print('termine', flush=True)


def rendus(a, S, G, base, E1, E2, smplx, propre, F, petite):
    import torch, torchvision
    from model.avatar_model import AvatarModel
    from utils.general_utils import to_cuda
    P = S / 'poses'; P.mkdir(exist_ok=True); z = torch.load(G / 'assets/test_pose/smpl_parms.pth', weights_only=False); k = np.linspace(0, len(z['body_pose']) - 1, min(a.images, len(z['body_pose']))).astype(int); z = {**z, 'body_pose': z['body_pose'][k], 'trans': z['trans'][k]}
    torch.save(z, P / 'smpl_parms.pth'); shutil.copyfile(G / 'assets/test_pose/cam_parms.npz', P / 'cam_parms.npz'); e = 2 if a.apparence else 1
    # la forme sort de l'etape 1 : l'etape 2 n'ajoute que des effets propres a chaque pose
    m = AvatarModel(*reglages([*base, '--model_path', E1, '--train_stage', 1, '--test_folder', P]), train=False); m.training_setup(); m.load(a.epoques)
    with torch.no_grad():
        r, s, c = (x.permute(0, 2, 1)[0, m.valid_idx].cpu().numpy() for x in m.net.forward(pose_featmap=None, geom_featmap=m.geo_feature, uv_loc=m.uv_coord_map.expand(1, -1, -1).contiguous()))
        ecrit_ply(S / 'corps.ply', m.query_points[0].cpu().numpy() + r * .02, c, s)
        if e == 2: cartes_de_poses(P, smplx, propre, a.genre, z['beta'], z['body_pose'], z['trans'], F, petite); m = AvatarModel(*reglages([*base, '--model_path', E2, '--train_stage', 2, '--test_folder', P]), train=False); m.stage2_load(a.epoques); m.pose, m.transl = (torch.nn.Embedding.from_pretrained(z[k_].float()).cuda() for k_ in ('body_pose', 'trans'))      # leur rendu d'etape 2 reprenait les poses de la video
        (S / 'images').mkdir(exist_ok=True); N = m.getNovelposeDataset()
        for i in range(len(N)):
            b = to_cuda(torch.utils.data.default_collate([N[i]]), device=torch.device('cuda:0')); torchvision.utils.save_image(getattr(m, f'render_free_stage{e}')(b, 59400)[0], S / 'images' / f'{i:05d}.png')


if __name__ == '__main__':
    p = argparse.ArgumentParser(); [p.add_argument(k) for k in ('depot', 'donnees', 'sortie')]; p.add_argument('--genre', default='neutral', choices=('neutral', 'male', 'female')); p.add_argument('--epoques', type=int, default=200)
    p.add_argument('--lot', type=int, default=2); p.add_argument('--apparence', action='store_true'); p.add_argument('--images', type=int, default=60); main(p.parse_args())
