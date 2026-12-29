"""Avatar photo, etape 1 : FlexAvatar (leur reseau, leurs poids) sur nos photos. Son suivi est remplace par FLAME 2020 cale sur nos maillages.
usage : avatar_flex.py <dossier tete> <pas de reglage fin>   ecrit travail/avatar/vues.pt (worker)"""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, types, math, json, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import gsplat_env; sys.path.pop(0)
B0 = (moteur('Essais3D') + '/'); sys.path[:0] = [B0 + 'flexavatar/src', B0 + 'lflex']; os.environ.update(TORCH_HOME=(RAC + '/models/torch'), HF_HOME=(RAC + '/HuggingFace'))
from unittest.mock import MagicMock; from importlib.machinery import ModuleSpec
for n in ('diff_gaussian_rasterization', 'diff_gaussian_rasterization_features', 'diff_gaussian_rasterization_radegs', 'diff_gaussian_rasterization_distwar', 'diff_gaussian_rasterization_distwar_features', 'simple_knn', 'simple_knn._C'):
    m = MagicMock(); m.__spec__ = ModuleSpec(n, None); m.__name__ = n; sys.modules[n] = m
import numpy as np, torch, torch.nn.functional as F, cv2; from pathlib import Path; from PIL import Image
RT = Path(sys.argv[1]); PAS = int(sys.argv[2]); R = RT / 'travail' / f'9F-bake-uv-{RT.name}-multi-20261216'; O = RT / 'travail' / 'avatar'; O.mkdir(parents=True, exist_ok=True)
fo = json.loads((R / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; vues = [pr] + [k for k in fo['vues'] if k != pr and (R / k / 'sapiens_raw_0.npz').exists()]; vues = vues[:8]; NV = len(vues)
# --- FLAME 2020 cale sur nos maillages, repere de leur suivi (camera a z = 1, y vers le haut) ---
M = {k: torch.from_numpy(v.astype(np.float32)).cuda() for k, v in np.load(B0 + 'flame_np/flame2020.npz').items() if k not in ('kintree_table', 'f')}; bl = (RAC + '/Face3D/pixel3dmm/src/pixel3dmm/tracking/flame/blendshapes/'); EL = [torch.from_numpy(np.load(bl + f'{c}_eyelid.npy').astype(np.float32)).cuda() for c in 'lr']
def r6(x): a, b = x[..., :3], x[..., 3:]; a = F.normalize(a, dim=-1); b = F.normalize(b - (a * b).sum(-1, True) * a, dim=-1); return torch.stack([a, b, torch.cross(a, b, dim=-1)], -2)
def flame(sh, ex, nk, jw, ey, el):
    n = len(ex); v = M['v_template'] + (M['shapedirs'][..., :300] @ sh) + torch.einsum('vck,nk->nvc', M['shapedirs'][..., 300:400], ex); J = torch.einsum('jv,nvc->njc', M['J_regressor'], v)
    Q = torch.stack([torch.eye(3).cuda().expand(n, 3, 3), r6(nk), r6(jw), r6(ey[:, :6]), r6(ey[:, 6:])], 1); v = v + torch.einsum('vck,nk->nvc', M['posedirs'], (Q[:, 1:] - torch.eye(3).cuda()).reshape(n, -1)); par = [-1, 0, 1, 1, 1]; G = []
    for j in range(5):
        T = torch.zeros(n, 4, 4).cuda(); T[:, :3, :3] = Q[:, j]; T[:, 3, 3] = 1; T[:, :3, 3] = J[:, j] - (J[:, par[j]] if j else 0); G.append(T if j == 0 else G[par[j]] @ T)
    G = torch.stack(G, 1); A = G.clone(); A[..., :3, 3] = G[..., :3, 3] - (G[..., :3, :3] @ J[..., None])[..., 0]; W = torch.einsum('vj,njab->nvab', M['weights'], A); v = (W[..., :3, :3] @ v[..., None])[..., 0] + W[..., :3, 3]
    return v + EL[1] * el[:, 1:2, None] + EL[0] * el[:, 0:1, None], A
Zs = {k: np.load(R / k / 'cam_tete.npz') for k in vues}; X = torch.from_numpy(np.stack([Zs[k]['Xc'] * [1, -1, -1] + [0, 0, 1] for k in vues]).astype(np.float32)).cuda(); n = len(vues); I6 = torch.tensor([[1., 0, 0, 0, 1, 0]]).cuda()
from flexavatar.util.rotation import rotation_6d_to_matrix  # noqa
P = dict(sh=torch.zeros(300).cuda(), ex=torch.zeros(n, 100).cuda(), nk=I6.repeat(n, 1), jw=I6.repeat(n, 1), el=torch.zeros(n, 2).cuda(), R=I6.repeat(n, 1), t=X.mean(1) - M['v_template'].mean(0))
with torch.no_grad():
    a = M['v_template'] - M['v_template'].mean(0); U, S, Vt = torch.linalg.svd(torch.einsum('nvc,vd->ncd', X - X.mean(1, True), a)); D = torch.eye(3).cuda().repeat(n, 1, 1); D[:, 2, 2] = torch.det(U @ Vt); Q = U @ D @ Vt; P['R'] = Q[:, :2].reshape(n, 6); P['t'] = X.mean(1) - (Q @ M['v_template'].mean(0))
P = {k: v.clone().requires_grad_() for k, v in P.items()}; w = torch.ones(5023).cuda(); z = torch.nonzero(M['weights'][:, 3:].sum(1) > .5)[:, 0]; w[z] = .05; w[M['v_template'][:, 1] < M['v_template'][:, 1].min() + .05] = .1; ey = I6.repeat(n, 2)
o = torch.optim.Adam([dict(params=[P['sh'], P['ex'], P['el']], lr=2e-2), dict(params=[P['nk'], P['jw'], P['R']], lr=3e-3), dict(params=[P['t']], lr=1e-3)]); sc = torch.optim.lr_scheduler.CosineAnnealingLR(o, 3000, 1e-5)
for i in range(3000):
    v, A = flame(P['sh'], P['ex'], P['nk'], P['jw'], ey, P['el']); v = torch.einsum('nab,nvb->nva', r6(P['R']), v) + P['t'][:, None]; e = (v - X).norm(dim=-1); l = ((e * 100) ** 2 * w).mean() + 1e-5 * (P["sh"] ** 2).sum() + 3e-5 * (P["ex"] ** 2).sum() / n + .02 * ((P['nk'] - I6) ** 2).sum(); o.zero_grad(); l.backward(); o.step(); sc.step()
print('FLAME 2020 sur nos maillages : ecart median %.2f mm, p95 %.2f ; expression max %.1f, forme max %.1f' % (e.median() * 1000, e.quantile(.95) * 1000, P['ex'].abs().max(), P['sh'].abs().max()), flush=True); P = {k: v.detach() for k, v in P.items()}; A = A.detach()
import elias.config; elias.config.Config._backward_compatibility = classmethod(lambda c, d: None)      # leur lecture des types casse sous Python 3.13
from stylegan_generators.torch_utils.ops import upfirdn2d as _u, bias_act as _b; _u._init = _b._init = lambda *a, **k: False      # version de reference en PyTorch pur (leur extension CUDA ne compile pas ici)
import huggingface_hub; huggingface_hub.hf_hub_download = lambda repo_id=None, filename=None, **k: B0 + 'sam2/' + filename      # SAM 2.1 small deja telecharge
import dino_loss.dino_v2_loss as _d, diffusers; from transformers import Dinov2Model; diffusers.AutoModel = types.SimpleNamespace(from_pretrained=lambda *a, **k: Dinov2Model.from_pretrained(B0 + 'dino'))
from dreifus.matrix import Pose, Intrinsics; from dreifus.camera import PoseType; from dreifus.graphics import Dimensions
from flexavatar.config.dataset_config import FlexAvatarBatch; from flexavatar.data_adapter.pixel3dmm_data_adapter import _nearest_rotation; from flexavatar.model.flexavatar_preprocessor import FlexAvatarPreprocessor; from flexavatar.model_manager.flexavatar_model_manager import FlexAvatarModelManager; 
ims, poses, Ks, ex, Ws = [], [], [], [], []; gl2cv = np.diag([1., -1, -1, 1])
for i, k in enumerate(vues[:NV]):
    s = np.load(R / k / 'sapiens_raw_0.npz'); K = Zs[k]['K'].astype(np.float64).copy(); K[:2, 2] -= s['crop_xy']; im = s['rgb'].astype(np.float32) / 255; a = s['alpha'][..., None]; im = im * a + 1 - a; c = Zs[k]['Xc'].mean(0) if False else (X[i].cpu().numpy() - [0, 0, 1]) @ np.diag([1, -1, -1]); f_ = c[(M['v_template'][:, 1] > -.12).cpu().numpy()]; m = (f_.min(0) + f_.max(0)) / 2; u = K @ m; u = u[:2] / u[2]
    e_ = 512 / (K[0, 0] / m[2] / 3.17); W_ = np.array([[e_, 0, 256 - e_ * u[0]], [0, e_, 262 - e_ * u[1]]]); q = cv2.GaussianBlur(im, (0, 0), max(.01, (1 / e_ - 1) * .5)) if e_ < .9 else im; q = np.clip(cv2.warpAffine(q, W_, (512, 512), flags=cv2.INTER_CUBIC, borderValue=(1, 1, 1)), 0, 1); K[:2] *= e_; K[:2, 2] += W_[:, 2]; Ws.append(W_.copy()); ims.append(torch.from_numpy(q).permute(2, 0, 1))
    fw = np.eye(4); fw[:3, :3] = r6(P['R'])[i].cpu().numpy(); fw[:3, 3] = P['t'][i].cpu().numpy(); fw = fw @ A[i, 1].cpu().numpy(); fw[:3, :3] = _nearest_rotation(fw[:3, :3]); c2w = np.eye(4); c2w[2, 3] = 1; c2w = c2w @ gl2cv; p_ = np.linalg.inv(fw) @ c2w; p_[:3, :3] = _nearest_rotation(p_[:3, :3]); poses.append(Pose(p_.astype(np.float32), pose_type=PoseType.CAM_2_WORLD)); Ks.append(Intrinsics(K.astype(np.float32)).rescale(1 / 512, inplace=False)); ex.append(torch.cat([P['ex'][i], ey[i], P['el'][i], P['nk'][i], P['jw'][i], P['R'][i], P['t'][i]]))
b = FlexAvatarBatch(torch.stack(ims)[None].float().cuda(), None, [poses], [Ks], None, None, None, None, None, None, input_expression_codes=torch.stack(ex)[None].cuda(), dataset_ids=torch.ones((1, 1), dtype=torch.long).cuda()); mm = FlexAvatarModelManager('FLEX-1'); dc = mm.load_dataset_config(); b = FlexAvatarPreprocessor(dc).process(b); net = mm.load_checkpoint(900).cuda().eval(); net._config.use_gsplat = True; torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
from gaussian_splatting.scene.cameras import pose_to_rendercam; from gaussian_splatting.gaussian_renderer import render_gsplat_batched
t0 = time.time(); code = None
if PAS:
    # meme reglage fin que run_inversion, mais les decalages d'expression y sont vraiment appliques (chez eux ils sont additionnes une seule fois, avant la boucle)
    from gaussian_splatting.utils.loss_utils import l1_loss, ssim; from sam_loss import SAMLoss; from dino_loss import DinoV2Loss
    for p in net.parameters(): p.requires_grad = False
    sam, dino = SAMLoss(), DinoV2Loss(); ex0 = torch.stack(ex).cuda()
    mk = lambda e, c: net.create_gaussian_models(b.input_images[:, :1], b.features[:, :1], [b.input_cam2worlds[0][:1]], [b.input_intrinsics[0][:1]], expression_codes=e[None, None], dataset_ids=b.dataset_ids, cached_internal_representations=c)
    with torch.no_grad(): code = mk(ex0[0], None).internal_representations.clone()
    code = torch.nn.Parameter(code); off = torch.nn.Parameter(torch.zeros_like(ex0)); o_ = torch.optim.Adam([dict(params=[code], lr=1e-2), dict(params=[off], lr=3e-3)]); sc_ = torch.optim.lr_scheduler.CosineAnnealingLR(o_, PAS, 2e-4); per = []; rng = np.random.default_rng(0)
    for j in range(PAS):
        i = int(rng.integers(len(ex))); g = mk(ex0[i] + off[i], code).gaussian_models[0][0]; x = render_gsplat_batched([pose_to_rendercam(poses[i], Ks[i].rescale(512, inplace=False), 512, 512)], [g], torch.ones(1, 3).cuda())['render']; t_ = b.input_images[:, i]
        l = .8 * l1_loss(x, t_) + .2 * (1 - ssim(x, t_)) + sam(x, t_) + dino(x, t_); o_.zero_grad(); l.backward(); o_.step(); sc_.step(); per.append(l.item())
    code = code.detach(); ex = list((ex0 + off).detach()); del sam, dino; print('reglage fin %d pas : perte %.3f -> %.3f ' % (PAS, np.mean(per[:10]), np.mean(per[-10:])))
with torch.no_grad():
    def gm(e): 
        r = net.create_gaussian_models(b.input_images[:, :1], b.features[:, :1], [b.input_cam2worlds[0][:1]], [b.input_intrinsics[0][:1]], expression_codes=e[None, None], dataset_ids=b.dataset_ids, cached_internal_representations=code); return r.gaussian_models[0][0], r.internal_representations
    if code is None: _, code = gm(ex[0].cuda())
    print('calcul %.0f s, pic %.1f Go' % (time.time() - t0, torch.cuda.max_memory_allocated() / 2**30))
    HD = []
    for i, k in enumerate(vues[:NV]):
        g, _ = gm(ex[i].cuda()); x = render_gsplat_batched([pose_to_rendercam(poses[i], Ks[i].rescale(512, inplace=False), 512, 512)], [g], torch.ones(1, 3).cuda())['render'][0]; print(k, 'PSNR %.2f' % (-10 * math.log10(((x - b.input_images[0, i]) ** 2).mean()))); HD.append(dict(cle=k, P=g.get_xyz.cpu(), q=g.get_rotation.cpu(), s=g.get_scaling.cpu(), o=g.get_opacity.cpu(), f=g.get_features.cpu(), T=torch.from_numpy(np.linalg.inv(np.asarray(poses[i]))).float(), K=torch.from_numpy(np.asarray(Ks[i])).float(), W=torch.from_numpy(Ws[i])))
    torch.save(dict(raw=str(R), vues=HD), O / 'vues.pt')
print('fini')
