"""Cale la morphologie commune du corps sur le contour des photos. Venv SAM3D-Body.
usage : corps_silhouette.py <dossier corps_photos> <sortie.npz> [json : focale defaut|exif, force 0..1, controle true|false, essai true|false]
Une seule forme pour toutes les photos ; chaque photo garde sa pose et sa camera, reajustees avec un fort rappel.
Contour utile : bras, buste, jambes. Ignores : tete, cheveux, mains, pieds, bords de l'image. Un habit ample est au-dela du noyau robuste : il ne tire pas.
Controle : chaque groupe de photos est cache a tour de role, et la forme trouvee sans lui y est jugee (meme liberte de pose avant / apres)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import json, os, sys, warnings
os.environ['HF_HUB_OFFLINE'] = '1'; os.environ['MOMENTUM_ENABLED'] = '1'; warnings.simplefilter('ignore')
import numpy as np, torch, cv2
from pathlib import Path
from PIL import Image
class Arbre:                                                           # plus proches voisins sur la carte (pas de scipy dans ce venv)
    def __init__(s, x): s.x = torch.as_tensor(np.asarray(x), dtype=torch.float32, device='cuda')
    def query(s, q, k=1):
        D_, I_ = zip(*[torch.cdist(b, s.x).topk(k, largest=False) for b in torch.as_tensor(np.asarray(q), dtype=torch.float32, device='cuda').split(1024)]); d, i = torch.cat(D_).cpu().numpy(), torch.cat(I_).cpu().numpy(); return (d[:, 0], i[:, 0]) if k == 1 else (d, i)
D = Path(sys.argv[1]); SORTIE = Path(sys.argv[2]); G = {**dict(focale='defaut', force=1.0, controle=True, groupes=None, souple=1.0, raide=1.0, depart='photos'), **(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {})}
B = Path((moteur('SAM3D-Body'))); C = B / 'checkpoints/sam-3d-body-dinov3'; sys.path.insert(0, str(B / 'src'))
from sam_3d_body import load_sam_3d_body, SAM3DBodyEstimator
dev = 'cuda'; model, cfg = load_sam_3d_body(str(C / 'model.ckpt'), device=torch.device(dev), mhr_path=str(C / 'assets/mhr_model.pt')); model.requires_grad_(False); hd = model.head_pose; F = hd.faces.cpu().numpy().astype(int)
est = SAM3DBodyEstimator(sam_3d_body_model=model, model_cfg=cfg, human_detector=None, human_segmentor=None, fov_estimator=None)
P = json.loads((D / 'photos.json').read_text(encoding='utf-8')); M = np.load(D / 'morpho.npz'); t = lambda x: torch.tensor(np.asarray(x), dtype=torch.float32, device=dev)
FOC = G.get('focales') or {}                                             # {p0: pixels dans l'image reduite}
BRAS, TRONC, JAMBE, HORS = 1, 2, 3, 0
CL = {BRAS: (3, 6, 7, 11, 15, 16, 20, 22, 23), TRONC: (3, 22, 23, 13), JAMBE: (5, 8, 12, 13, 14, 17, 21, 10, 19)}; HABIT = (13, 23)
KP = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 41, 62, 69]
# partie de chaque sommet : os le plus proche sur le corps au repos
V0, K0 = M['V'], M['kp']
def seg(Q, a, b): u = np.clip(((Q - a) @ (b - a)) / ((b - a) @ (b - a)), 0, 1); return np.linalg.norm(Q - a - u[:, None] * (b - a), axis=1)
os_ = [(HORS, K0[0] + [0, .06, -.08], K0[69] + [0, .03, 0], .09), (TRONC, (K0[5] + K0[6]) / 2, (K0[9] + K0[10]) / 2, .13)]
for a, b, c, d, e, f, g in ((5, 7, 62, 9, 11, 13, 15), (6, 8, 41, 10, 12, 14, 18)):
    os_ += [(BRAS, K0[a] + (K0[b] - K0[a]) * .15, K0[b], .045), (BRAS, K0[b], K0[c], .035), (HORS, K0[c] + (K0[c] - K0[b]) * .05, K0[c] + (K0[c] - K0[b]) * .75, .035), (JAMBE, K0[d] - [0, .05, 0], K0[e], .085), (JAMBE, K0[e], K0[f] + [0, .04, 0], .055), (HORS, K0[f] - [0, .02, 0], K0[g], .035)]
part = np.array([o[0] for o in os_])[np.stack([seg(V0, o[1], o[2]) / o[3] for o in os_]).argmin(0)]
def contour(m):                                                        # pixels du bord interieur et normale vers l'exterieur
    b = m & (cv2.erode(m.astype(np.uint8), np.ones((3, 3), np.uint8)) == 0); g = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 3); gx, gy = cv2.Sobel(g, 5, 1, 0), cv2.Sobel(g, 5, 0, 1); ys, xs = np.nonzero(b); n = -np.stack([gx[ys, xs], gy[ys, xs]], 1); return np.stack([xs, ys], 1).astype(np.float32), n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
A = {}
for n, p in P.items():
    im = np.asarray(Image.open(p['rgb']).convert('RGB')); H, W = im.shape[:2]; k = None
    if FOC.get(n): k = torch.tensor([[[FOC[n], 0, W / 2], [0, FOC[n], H / 2], [0, 0, 1.]]], dtype=torch.float32)
    r = est.process_one_image(im, bboxes=np.asarray(p['bbox'], np.float32), cam_int=k)
    if not r: continue
    r = r[0]; q = min(1., 1200 / H); S = np.asarray(Image.open(D / f'{n}_seg.png')); S = cv2.resize(S, None, fx=q, fy=q, interpolation=cv2.INTER_NEAREST); f = float(np.ravel(r['focal_length'])[0]) * q
    m = cv2.morphologyEx(cv2.morphologyEx((S > 0).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8)), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0; xy, no = contour(m); h, w = S.shape
    bord = (xy[:, 0] < 6) | (xy[:, 1] < 6) | (xy[:, 0] > w - 7) | (xy[:, 1] > h - 7); xy, no = xy[~bord], no[~bord]; cl = S[xy[:, 1].astype(int), xy[:, 0].astype(int)]
    kp = r['pred_keypoints_3d'][:70] + r['pred_cam_t']; kp2 = kp[:, :2] / kp[:, 2:] * f + [w / 2, h / 2]; ins = (kp2[:, 0] > 0) & (kp2[:, 0] < w) & (kp2[:, 1] > 0) & (kp2[:, 1] < h)
    A[n] = dict(f=f, hw=(h, w), xy=xy, no=no, cl=cl, arbre={z: (np.nonzero(np.isin(cl, c))[0], None) for z, c in CL.items()}, kp2=t(kp2), ins=t(ins.astype(np.float32)), rot=t(r['global_rot']), pose=t(r['body_pose_params']), main=t(r['hand_pose_params']), exp=t(r['expr_params']), cam=t(r['pred_cam_t']), forme=np.ravel(r['shape_params']), ech=np.ravel(r['scale_params']), seg=S)
    for z in CL:
        i = A[n]['arbre'][z][0]; A[n]['arbre'][z] = (i, Arbre(xy[i]) if len(i) else None)
S0, E0 = t(M['forme']), t(M['echelle']); 
if G['depart'] == 'moyen': S0, E0 = S0 * 0, E0 * 0
SIG = np.array([1., -1., -1.])
def corps(L, s, e, X):
    z = len(L); v, k = hd.mhr_forward(torch.zeros(z, 3, device=dev), torch.stack([A[n]['rot'] for n in L]) + X['rot'], torch.cat([torch.stack([A[n]['pose'] for n in L])[:, :130] + X['pose'], torch.zeros(z, 3, device=dev)], 1), torch.stack([A[n]['main'] for n in L]), e.expand(z, -1), s.expand(z, -1), torch.stack([A[n]['exp'] for n in L]), return_keypoints=True)
    c = torch.stack([A[n]['cam'] for n in L]) + X['cam']; g = t(SIG); return v * g + c[:, None], k[:, :70] * g + c[:, None]
def proj(v, a): h, w = a['hw']; return v[:, :2] / v[:, 2:].clamp(min=.1) * a['f'] + t([w / 2, h / 2])
def associe(v2, a):                                                    # contour du modele -> contour de la photo, meme partie et meme orientation
    h, w = a['hw']; m = np.zeros((h, w), np.uint8); q = np.round(v2[F] * 8).astype(np.int32)
    q = q[(np.abs(q).max((1, 2)) < 8 * 20000)]
    for T_ in q: cv2.fillConvexPoly(m, T_, 1, cv2.LINE_8, 3)
    xy, no = contour(m > 0); d, i = Arbre(v2).query(xy); ok = (d < 6) & (xy[:, 0] > 5) & (xy[:, 1] > 5) & (xy[:, 0] < w - 6) & (xy[:, 1] < h - 6); xy, no, i = xy[ok], no[ok], i[ok]; V, Cx, N, Hb, T_ = [], [], [], [], []
    for z in CL:
        g = np.nonzero(part[i] == z)[0]; ix, ar = a['arbre'][z]
        if not len(g) or ar is None: continue
        d, j = ar.query(xy[g], k=min(24, len(ix))); j = j.reshape(len(g), -1); d = d.reshape(len(g), -1); bon = (a['no'][ix[j]] * no[g][:, None]).sum(-1) > .75; d = np.where(bon, d, 1e9); b = d.argmin(1); g2 = d[np.arange(len(g)), b] < 1e8; jj = ix[j[np.arange(len(g)), b]][g2]
        V.append(i[g][g2]); Cx.append(a['xy'][jj]); N.append(a['no'][jj]); Hb.append(np.isin(a['cl'][jj], HABIT)); T_.append(np.full(len(jj), z))
    if not V: return None
    return [np.concatenate(x) for x in (V, Cx, N, Hb, T_)]
def ecarts(v, v2, a, m):                                               # cm, > 0 : la photo depasse le modele
    i = torch.as_tensor(m[0], device=dev); return ((t(m[1]) - v2[i]) * t(m[2])).sum(1) * v[i, 2] / a['f'] * 100
def ajuste(L, s0, e0, libre, X=None, tours=14, pas=25):
    z = len(L); s, e = s0.clone().requires_grad_(libre), e0.clone().requires_grad_(libre); X = X or dict(rot=torch.zeros(z, 3, device=dev), pose=torch.zeros(z, 130, device=dev), cam=torch.zeros(z, 3, device=dev)); X = {k: v.detach().clone().requires_grad_() for k, v in X.items()}
    gr = [dict(params=[X['rot']], lr=.002), dict(params=[X['pose']], lr=.002), dict(params=[X['cam']], lr=.004)] + ([dict(params=[s], lr=.02), dict(params=[e], lr=.02)] if libre else []); op = torch.optim.Adam(gr)
    for T_ in range(tours):
        with torch.no_grad(): v, _ = corps(L, s, e, X); As = [associe(proj(v[j], A[n]).cpu().numpy(), A[n]) for j, n in enumerate(L)]
        c = max(1.5, 4 - .35 * T_)                                     # noyau : 4 cm puis 1,5 cm
        for _ in range(pas):
            v, k = corps(L, s, e, X); l = 0
            for j, n in enumerate(L):
                a = A[n]; k2 = proj(k[j], a); dk = ((k2 - a['kp2'])[KP] * k[j][KP, 2:] / a['f'] * 100).norm(dim=1); l = l + .10 * (torch.sqrt(1 + (dk / 2) ** 2) - 1).mul(a['ins'][KP]).mean()
                if As[j]:
                    r = ecarts(v[j], proj(v[j], a), a, As[j]); w = torch.where(t(As[j][3].astype(np.float32)) > 0, torch.where(r > 0, .35, 1.), 1.); l = l + (w * r ** 2 / (r ** 2 + c ** 2)).mean()
            l = l / z + (X['pose'] ** 2).sum(1).mean() * 4 * G['raide'] + (X['rot'] ** 2).sum(1).mean() * 2 + (((s - S0) ** 2).sum() * .004 / G['souple'] + ((e - E0) ** 2).sum() * .012 / G['souple'] if libre else 0)
            op.zero_grad(); l.backward(); op.step()
    return s.detach(), e.detach(), {k: v.detach() for k, v in X.items()}
def note(L, s, e, X):                                                  # ecart absolu median et part du contour a moins de 1 cm, par photo
    R = {}
    with torch.no_grad():
        v, _ = corps(L, s, e, X)
        for j, n in enumerate(L):
            v2 = proj(v[j], A[n]); m = associe(v2.cpu().numpy(), A[n]); r = ecarts(v[j], v2, A[n], m).cpu().numpy(); R[n] = dict(median=float(np.median(np.abs(r))), sous1cm=float((np.abs(r) < 1).mean()), parties={nm: [float(np.median(np.abs(r[m[4] == z]))), float(np.median(r[m[4] == z]))] for z, nm in ((1, 'bras'), (2, 'buste'), (3, 'jambes')) if (m[4] == z).sum() > 20})
    return R
def images(L, s, e, X, suf):
    with torch.no_grad(): v, _ = corps(L, s, e, X); return {f'{n}_{suf}': proj(v[j], A[n]).cpu().numpy() for j, n in enumerate(L)}
def repos(s, e):
    z = lambda d: torch.zeros(1, d, device=dev)
    with torch.no_grad(): v, k = hd.mhr_forward(z(3), z(3), z(133), z(2 * hd.num_hand_comps), e[None], s[None], z(hd.num_face_comps), return_keypoints=True)
    return v[0].cpu().numpy(), k[0].cpu().numpy()
if __name__ == '__main__':
    L = list(A); bil = dict(reglages=G, photos={n: P[n]['photo'] for n in L}, focales={n: A[n]['f'] / A[n]['hw'][0] for n in L})
    _, _, Xa = ajuste(L, S0, E0, False); bil['avant'] = note(L, S0, E0, Xa);
    with torch.no_grad(): _, k_ = corps(L, S0, E0, Xa); bil['yeux'] = {n: dict(z=float(k_[j][[1, 2], 2].mean()), focale=A[n]['f'] / A[n]['hw'][0], z_cou=float(k_[j][69, 2])) for j, n in enumerate(L)}   # profondeur des yeux du corps commun : sert a l'echelle tete / corps
    if G.get('mode') == 'pose': SORTIE.with_suffix('.json').write_text(json.dumps(bil, indent=1, ensure_ascii=False), encoding='utf-8'); print('OK pose'); sys.exit()
    s1, e1, X1 = ajuste(L, S0, E0, True, Xa); bil['apres'] = note(L, s1, e1, X1)
    if G['controle'] and len(L) > 1:
        gr = G['groupes'] or [[n] for n in L]; bil['controle'] = {}; formes = []
        for g in gr:
            g = [n for n in g if n in L]; R = [n for n in L if n not in g]
            if not g or not R: continue
            pr = lambda D_: {k: v[[L.index(n) for n in D_]] for k, v in Xa.items()}
            sc, ec, _ = ajuste(R, S0, E0, True, pr(R)); _, _, xc = ajuste(g, sc, ec, False, pr(g)); av, ap = note(g, S0, E0, pr(g)), note(g, sc, ec, xc); formes.append(repos(sc, ec)[0])
            for n in g: bil['controle'][n] = dict(avant=av[n], apres=ap[n]); print('cache', n, 'avant %.2f cm -> apres %.2f cm' % (av[n]['median'], ap[n]['median']), {k: [round(av[n]['parties'][k][0], 2), round(v[0], 2)] for k, v in ap[n]['parties'].items() if k in av[n]['parties']}, flush=True)
    fo = float(G['force']); sf, ef = S0 + fo * (s1 - S0), E0 + fo * (e1 - E0); v, k = repos(sf, ef)
    for n in L: print(n, 'calcul : avant %.2f cm -> apres %.2f cm' % (bil['avant'][n]['median'], bil['apres'][n]['median']), flush=True)
    print('forme bougee', round(float((s1 - S0).norm()), 2), 'proportions', round(float((e1 - E0).norm()), 2), 'taille', round(100 * float(np.ptp(M['V'][:, 1])), 1), '->', round(100 * float(np.ptp(v[:, 1])), 1), 'cm')
    np.savez_compressed(SORTIE, **{**{x: M[x] for x in M.files}, 'V': v, 'kp': k, 'V_avant': M['V'], 'forme': sf.cpu().numpy(), 'echelle': ef.cpu().numpy(), 'part': part}); SORTIE.with_suffix('.json').write_text(json.dumps(bil, indent=1, ensure_ascii=False), encoding='utf-8')
    if G.get('essai'): np.savez_compressed(SORTIE.with_name(SORTIE.stem + '_vues.npz'), faces=F, **images(L, S0, E0, Xa, 'avant'), **images(L, s1, e1, X1, 'apres'), **{f'{n}_hw': A[n]['hw'] for n in L})
    print('OK silhouette')
