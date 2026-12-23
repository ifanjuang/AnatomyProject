"""Calcul commun tete + corps, tete verrouillee. Venv SAM3D-Body.
usage : corps_commun.py <dossier corps_photos> <sortie.npz> <json : tete (npz), focales, sures, echelle, groupes, controle>
Notre tete est rigide et accrochee a l'os de la tete du corps par un decalage et une rotation communs a toutes les photos. Inconnues communes : taille du corps, accroche ;
par photo : pose, camera, focale (presque fixe si elle vient de l'EXIF). La taille est balayee, la forme reste celle de corps_photos.py (la liberer ne gagne rien sur photo cachee). On regle ensemble les reperes du visage (notre tete projetee) et le contour du corps."""
import sys, os, json; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import corps_silhouette as C
from corps_silhouette import np, torch, t, dev, hd, A, G, S0, E0, SIG, associe, ecarts, SORTIE, M, F
Z = np.load(G['tete']); L = [n for n in A if f'{n}_L' in Z.files]; g0 = float(G['echelle']); SG = t(SIG); KC = [5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 41, 62, 69]
c0 = Z['yeux'].mean(0); hat = lambda x: t((x - c0) * SIG); TP = {n: hat(Z[f'{n}_P']) for n in L}; TL = {n: t(Z[f'{n}_L']) * A[n]['hw'][0] for n in L}; SU = {n: n in G['sures'] for n in L}
def rod(w):                                                            # vecteur -> rotation
    a = (w ** 2).sum(-1, keepdim=True).add(1e-12).sqrt(); k = w / a; z = torch.zeros_like(k[..., 0]); K = torch.stack([z, -k[..., 2], k[..., 1], k[..., 2], z, -k[..., 0], -k[..., 1], k[..., 0], z], -1).reshape(*w.shape[:-1], 3, 3); a = a[..., None]; return torch.eye(3, device=dev) + torch.sin(a) * K + (1 - torch.cos(a)) * K @ K
def avance(D_, s, e, X):
    z = len(D_); st = lambda k: torch.stack([A[n][k] for n in D_])
    return hd.mhr_forward(torch.zeros(z, 3, device=dev), st('rot') + X['rot'], torch.cat([st('pose')[:, :130] + X['pose'], torch.zeros(z, 3, device=dev)], 1), st('main'), e.expand(z, -1), s.expand(z, -1), st('exp'), return_keypoints=True, return_joint_coords=True, return_joint_rotations=True)
def neuf(D_): z = len(D_); return dict(rot=torch.zeros(z, 3, device=dev), pose=torch.zeros(z, 130, device=dev), cam=torch.zeros(z, 3, device=dev), foc=torch.zeros(z, device=dev))
with torch.no_grad():                                                  # os de la tete : celui auquel les yeux restent le mieux attaches d'une photo a l'autre
    _, k, j, r = avance(L, S0, E0, neuf(L)); ym = k[:, [1, 2]].mean(1); lo = torch.einsum('njba,njb->nja', r, ym[:, None] - j); et = lo.std(0).norm(dim=-1); et[(ym[:, None] - j).norm(dim=-1).mean(0) > .16] = 9; OS = int(et.argmin())
    kl = torch.einsum('nba,nkb->nka', r[:, OS], k[:, [1, 2, 3, 4]] - j[:, OS][:, None]).mean(0); a = hat(np.concatenate([Z['yeux'], Z['oreilles']])); u, _, v = torch.linalg.svd((a - a.mean(0)).T @ (kl - kl.mean(0))); q = u @ torch.diag(t([1, 1, torch.sign(torch.linalg.det(u @ v)).item()])) @ v; Q0 = q.T; d0 = kl[:2].mean(0) * (a - a.mean(0)).norm() / (kl - kl.mean(0)).norm()      # accroche de depart : la tete du modele ramenee a la taille de la notre
print('os de la tete', OS, 'jeu des yeux %.2f mm' % (1000 * et[OS]))
def scene(D_, Y, X):                                                   # corps et tete dans le repere de chaque camera, unite = celle de notre tete
    v, k, j, r = avance(D_, Y['s'], Y['e'], X); g = Y['g'].exp(); cam0 = torch.stack([A[n]['cam'] for n in D_]) * g;      # la camera recule avec la taille : le corps part au bon endroit pour toute taille
    c = torch.cat([cam0[:, :2], cam0[:, 2:] * X['foc'].exp()[:, None]], 1) + X['cam']; R_ = rod(Y['q']) @ Q0
    T_ = [((g * j[i, OS] + (Y['d'] + TP[n] @ R_.T) @ r[i, OS].T) * SG + c[i]) for i, n in enumerate(D_)]; return v * g * SG + c[:, None], k[:, :70] * g * SG + c[:, None], T_
def pj(x, n, fo): h, w = A[n]['hw']; return x[:, :2] / x[:, 2:].clamp(min=.1) * A[n]['f'] * fo.exp() + t([w / 2, h / 2])
def vis(T_, n, fo): return (pj(T_, n, fo) - TL[n]).norm(dim=1) * T_[:, 2] / (A[n]['f'] * fo.exp()) * 100      # cm
def ajuste(D_, Y0, libres, X=None, tours=16, pas=30):
    Y = {k: v.detach().clone().requires_grad_(k in libres) for k, v in Y0.items()}; X = {k: v.detach().clone().requires_grad_() for k, v in (X or neuf(D_)).items()}; lr = dict(s=.02, e=.02, g=.003, d=.0015, q=.004)
    op = torch.optim.Adam([dict(params=[X['rot']], lr=.002), dict(params=[X['pose']], lr=.002), dict(params=[X['cam']], lr=.004), dict(params=[X['foc']], lr=.004)] + [dict(params=[Y[k]], lr=lr[k]) for k in libres]); sf = t([.02 if SU[n] else .15 for n in D_])
    for T_ in range(tours):
        with torch.no_grad(): v, _, _ = scene(D_, Y, X); As = [associe(pj(v[i], n, X['foc'][i]).cpu().numpy(), A[n]) for i, n in enumerate(D_)]
        c = max(1.5, 6 - .45 * T_)
        for _ in range(pas):
            v, k, H = scene(D_, Y, X); l = 0
            for i, n in enumerate(D_):
                a = A[n]; f = a['f'] * X['foc'][i].exp(); dk = ((pj(k[i], n, X['foc'][i]) - a['kp2'])[KC] * k[i][KC, 2:] / f * 100).norm(dim=1); l = l + .15 * (torch.sqrt(1 + (dk / 2) ** 2) - 1).mul(a['ins'][KC]).mean() + 1.5 * (torch.sqrt(1 + (vis(H[i], n, X['foc'][i]) / .3) ** 2) - 1).mean() * .3
                if As[i]:
                    r = ecarts(v[i], pj(v[i], n, X['foc'][i]), dict(a, f=f), As[i]); w = torch.where(t(As[i][3].astype(np.float32)) > 0, torch.where(r > 0, .35, 1.), 1.); l = l + (w * r ** 2 / (r ** 2 + c ** 2)).mean()
            l = l / len(D_) + (X['pose'] ** 2).sum(1).mean() * 12 + (X['rot'] ** 2).sum(1).mean() * 2 + ((X['foc'] / sf) ** 2).mean() * .02 + ((Y['s'] - S0) ** 2).sum() * .004 + ((Y['e'] - E0) ** 2).sum() * .012 + (Y['q'] ** 2).sum() * .5 + ((Y['d'] - d0) ** 2).sum() * 20
            op.zero_grad(); l.backward(); op.step()
    ajuste.perte = float(l)
    return {k: v.detach() for k, v in Y.items()}, {k: v.detach() for k, v in X.items()}
def note(D_, Y, X):
    R = {}
    with torch.no_grad():
        v, k, H = scene(D_, Y, X)
        for i, n in enumerate(D_):
            fo = X['foc'][i]; f = A[n]['f'] * fo.exp(); v2 = pj(v[i], n, fo); m = associe(v2.cpu().numpy(), A[n]); r = ecarts(v[i], v2, dict(A[n], f=f), m).abs().cpu().numpy(); dk = ((pj(k[i], n, fo) - A[n]['kp2'])[KC] * k[i][KC, 2:] / f * 100).norm(dim=1)[A[n]['ins'][KC] > 0]
            R[n] = dict(contour=float(np.median(r)), articulations=float(dk.median()), visage=float(vis(H[i], n, fo).median()), focale_x=float(fo.exp()), **{nm: float(np.median(r[m[4] == z])) for z, nm in ((1, 'bras'), (2, 'buste'), (3, 'jambes')) if (m[4] == z).sum() > 20})
    return R
Y0 = dict(s=S0, e=E0, g=torch.zeros((), device=dev), d=d0, q=torch.zeros(3, device=dev)); TOUT = ('s', 'e', 'g', 'd', 'q'); bil = dict(focales={n: ('EXIF' if SU[n] else 'libre') for n in L})
def balaye(D_, xs):                                                     # erreur commune pour chaque taille imposee, puis creux de la parabole. Laisser la taille libre ne marche pas : elle reste pres de son depart
    R = {}
    def un(x): Y, X = ajuste(D_, dict(Y0, g=torch.log(t(x))), ('d', 'q'), tours=int(G.get('tours', 12))); R[x] = (ajuste.perte, Y, X)
    for x in xs: un(x)
    while min(R, key=lambda x: R[x][0]) in (min(R), max(R)) and .7 < min(R) and max(R) < 1.4: b = min(R, key=lambda x: R[x][0]); un(round(b - .06 if b == min(R) else b + .06, 3))
    k = sorted(R); b = k.index(min(R, key=lambda x: R[x][0])); b = min(max(b, 1), len(k) - 2); u = np.polyfit(k[b - 1:b + 2], [R[x][0] for x in k[b - 1:b + 2]], 2); return float(np.clip(-u[1] / 2 / u[0], k[b - 1], k[b + 1])), {x: round(R[x][0], 4) for x in k}
gt, pro = balaye(L, (.96, 1.02, 1.08)); bil['balayage'] = pro; print('balayage', pro, '-> %.3f' % gt, flush=True)
if G['controle']:
    bil['par_photo'] = {n: balaye([n], (.96, 1.02, 1.08))[0] for n in L}; v_ = list(bil['par_photo'].values()); print('taille par photo', {n: round(x, 3) for n, x in bil['par_photo'].items()}, 'ecart type %.1f %%' % (100 * np.std(v_)), flush=True)
Yb, Xb = ajuste(L, dict(Y0, g=torch.log(t(gt))), ('d', 'q')); bil['photos'] = note(L, Yb, Xb); ech = lambda Y: float(Y['g'].exp())
for n in L: print(n, ' '.join(f'{k} {v:.2f}' for k, v in bil['photos'][n].items()), flush=True)
z = lambda d: torch.zeros(1, d, device=dev)
def repos(Y):                                                          # corps au repos a sa taille, et place de notre tete dessus
    with torch.no_grad():
        v, k, j, r = hd.mhr_forward(z(3), z(3), z(133), z(2 * hd.num_hand_comps), Y['e'][None], Y['s'][None], z(hd.num_face_comps), return_keypoints=True, return_joint_coords=True, return_joint_rotations=True); g = ech(Y); T_ = g * j[0, OS] + (Y['d'] + hat(Z['points']) @ (rod(Y['q']) @ Q0).T) @ r[0, OS].T
    return v[0].cpu().numpy(), k[0].cpu().numpy(), T_.cpu().numpy(), g
v, k, T_, g = repos(Yb); np.savez_compressed(SORTIE, **{**{x: M[x] for x in M.files}, 'V': v, 'kp': k, 'forme': Yb['s'].cpu().numpy(), 'echelle': Yb['e'].cpu().numpy(), 'commun_taille': g, 'commun_tete': T_, 'commun_points': Z['points']})
with torch.no_grad():
    d = {}
    for nm, Y, X in (('apres', Yb, Xb),):
        V, _, H = scene(L, Y, X)
        for i, n in enumerate(L): d[f'{n}_{nm}'] = pj(V[i], n, X['foc'][i]).cpu().numpy(); d[f'{n}_{nm}_visage'] = pj(H[i], n, X['foc'][i]).cpu().numpy()
np.savez_compressed(SORTIE.with_name('commun_vues.npz'), faces=F, **d, **{f'{n}_hw': A[n]['hw'] for n in L}); SORTIE.with_suffix('.json').write_text(json.dumps(dict(taille=g, taille_avant=g0, **bil), indent=1), encoding='utf-8'); print('OK commun x %.3f' % g)
