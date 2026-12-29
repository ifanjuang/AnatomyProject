"""Nuage Sapiens2 a partir de TOUTES les photos, chacune calee en bloc (une rotation, une echelle, un deplacement), jamais point par point. worker.
usage : sapiens_multi.py <dossier tete> [json des corrections, toutes actives sauf definition] [dossier de sortie]  -> splats/tete_sapiens.ply (repere camera de la photo principale), controle_sapiens.json
1. chaque photo : la pointmap Sapiens2 est calee en bloc sur les points visibles de la tete. 2. affinage en bloc, nuage contre nuage, sur les zones qui ne bougent pas (front, nez, orbites). 3. couleur : la peau de chaque photo est ramenee a celle de la principale. 4. la principale garde ce qu'elle voit bien, les autres completent."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, subprocess, numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T)); from flame_outils import idx, F as fo_F
from scipy import ndimage as ndi
R = Path(sys.argv[1]); raw = next(R.glob('travail/9F-bake-uv-*')); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); pr = fo['principale']; SP = Path(sys.argv[3]) if len(sys.argv) > 3 else R / 'splats'; SP.mkdir(parents=True, exist_ok=True); OPT = {**dict(affiner=True, image=False, miroir=True, contredit=True, couleur=True, normales=True, fentes=True, definition=False), **(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})}; C0 = .28209479177387814
def sim(A, B, w=None, echelle=True):                                   # B ~ s A r + t (lignes)
    w = np.ones(len(A)) if w is None else w; w = w / w.sum(); a, b = (A * w[:, None]).sum(0), (B * w[:, None]).sum(0); u, S, v = np.linalg.svd(((A - a) * w[:, None]).T @ (B - b)); D = np.diag([1, 1, np.sign(np.linalg.det(u @ v))]); r = u @ D @ v; s = (S * np.diag(D)).sum() / (w * ((A - a) ** 2).sum(1)).sum() if echelle else 1.; return s, r, b - s * a @ r
fixe = np.unique(np.concatenate([idx('forehead'), idx('nose'), idx('eye_region')])); fixe = np.setdiff1d(fixe, np.concatenate([idx('left_eyeball'), idx('right_eyeball')])); Xp = np.load(raw / pr / 'cam_tete.npz')['Xc'].astype(float); N, bil = [], {}
for v in [pr] + [x for x in fo['vues'] if x != pr]:
    if not (raw / v / 'sapiens_raw_0.npz').exists(): continue
    S = np.load(raw / v / 'sapiens_raw_0.npz'); G, al, x0, y0 = S['points'].astype(np.float64), S['alpha'], *S['crop_xy']; h, w = al.shape; C = np.load(raw / v / 'cam_tete.npz'); Xv, uv = C['Xc'].astype(float), C['uv'].astype(float); ok = (al > .5) & np.isfinite(G).all(-1) & (G[..., 2] > 0)
    # calage en bloc : sommets de la tete tournes vers la camera <-> point Sapiens2 du meme pixel
    F_ = fo_F; fn = np.cross(Xv[F_[:, 1]] - Xv[F_[:, 0]], Xv[F_[:, 2]] - Xv[F_[:, 0]]); nv = np.zeros_like(Xv); [np.add.at(nv, F_[:, k], fn) for k in range(3)]; nv /= np.linalg.norm(nv, axis=1, keepdims=True) + 1e-12; nv *= np.sign((nv * (Xv - Xv.mean(0))).sum(1).mean()); f_ = -(nv * Xv).sum(1) / np.linalg.norm(Xv, axis=1)
    k = np.unique(np.concatenate([fixe, idx('face')])); k = k[f_[k] > .35]; a = np.round(uv[k] - [x0, y0]).astype(int); m = (a[:, 0] >= 0) & (a[:, 0] < w) & (a[:, 1] >= 0) & (a[:, 1] < h); k, a = k[m], a[m]; m = ok[a[:, 1], a[:, 0]] & (S['seg'][a[:, 1], a[:, 0]] == 3); k, a = k[m], a[m]
    if len(k) < 60: print('photo', v, 'ignoree : trop peu de peau commune'); continue
    B = G[a[:, 1], a[:, 0]]; ww = np.where(np.isin(k, fixe), 2., 1.)
    for _ in range(12): s1, r1, t1 = sim(B, Xv[k], ww); e = np.linalg.norm(s1 * B @ r1 + t1 - Xv[k], axis=1); ww = np.where(np.isin(k, fixe), 2., 1.) / (1 + (e / max(np.median(e), .0008)) ** 2)
    G = s1 * G @ r1 + t1; oc1 = np.zeros(3); yy0, xx0 = np.mgrid[0:h, 0:w]; K_ = C['K'].astype(float); G = np.stack([(xx0 + x0 + .5 - K_[0, 2]) / K_[0, 0], (yy0 + y0 + .5 - K_[1, 2]) / K_[1, 1], np.ones((h, w))], -1) * G[..., 2:]      # chaque point sur le rayon de son pixel dans notre camera : la photo se retrouve au pixel pres, seule la profondeur vient du calage en bloc
    s, r_, t = sim(Xv[fixe], Xp[fixe]); G = s * G @ r_ + t; oc = s * oc1 @ r_ + t; bil[v] = dict(ecart_tete_mm=float(1000 * np.median(e)), echelle=float(s1), rotation_deg=float(np.degrees(np.arccos(np.clip((np.trace(r1) - 1) / 2, -1, 1)))))
    # un splat plat par pixel, oriente sur la surface lissee ; pas de voisin d'une autre classe ni a travers une rupture
    cl = S['seg']; Gs = G.copy(); esp = np.median(np.linalg.norm(np.diff(G, axis=1), axis=-1)[ok[:, 1:] & ok[:, :-1]]); sg = .0012 / esp
    for q_ in np.unique(cl[ok]):
        W = (cl == q_) & ok; den = ndi.gaussian_filter(W.astype(np.float32), sg)
        for c in range(3): Gs[..., c] = np.where(W, ndi.gaussian_filter(np.where(W, G[..., c], 0).astype(np.float32), sg) / np.maximum(den, 1e-5), Gs[..., c])
    tr = np.linalg.norm(Gs - G, axis=-1) > .006; Gs[tr] = G[tr]; tu, tv = np.gradient(Gs, axis=1), np.gradient(Gs, axis=0); nr = np.cross(tu, tv); nr /= np.linalg.norm(nr, axis=-1, keepdims=True) + 1e-15
    if OPT['normales'] and 'normales' in S.files: n5 = -np.nan_to_num(S['normales'].astype(np.float64)) @ r1 @ r_; n5 /= np.linalg.norm(n5, axis=-1, keepdims=True) + 1e-12; nr = np.where(((n5 * nr).sum(-1) > .82)[..., None], n5, nr)      # orientation : normales 5B, sauf desaccord de plus de 35 degres avec le relief
    su, sv = np.linalg.norm(tu, axis=-1), np.linalg.norm(tv, axis=-1); d_ = G - oc; cs = np.abs((nr * d_).sum(-1)) / (np.linalg.norm(nr, axis=-1) * np.linalg.norm(d_, axis=-1) + 1e-15)
    pp_ = (cl == 3) & (v == pr); L_ = np.where(pp_, 15, 6); bon = ok & (cs > np.where(pp_, .05, .16)) & (su < L_ * esp) & (sv < L_ * esp) & (ndi.minimum_filter((al > .9).astype(np.uint8), 2 * max(1, round(.0008 / esp)) + 1) > 0); q = np.where(bon); n = nr[q]; e1 = tu[q] - n * (tu[q] * n).sum(1, keepdims=True); e1 /= np.maximum(np.linalg.norm(e1, axis=1), 1e-12)[:, None]; M = np.stack([e1, np.cross(n, e1), n], 2)
    sg2 = np.sign((M[..., 1] * tv[q]).sum(1)); N.append(dict(v=v, px=np.stack([q[1], q[0]], 1), sg=sg2, raw=S['rgb'], S=s, R=r_, T=t, K=C['K'].astype(float), org=(x0, y0), mas=ok, cl=cl[q], P=oc + d_[q] * (1 - .85 * ~tr[q] * (1 - ((Gs[q] - oc) * d_[q]).sum(1) / (d_[q] ** 2).sum(1)))[:, None], M=M, n=n, oc=oc, al=np.clip(al[q], 0, .99), e=np.stack([.85 * np.minimum(su[q], 8 * esp), .85 * np.minimum(sv[q], 8 * esp), .15 * np.minimum(su[q], sv[q])], 1), rgb=S['rgb'][q] / 255.)); bil[v]['points'] = len(q[0])
A = N[0]; pl = lambda c: c['cl'] == 3                                   # classe 3 : visage et cou
zone = cKDTree(Xp[fixe])
def deplace(c, r_, t): c['P'] = c['P'] @ r_ + t; c['R'] = c['R'] @ r_; c['T'] = c['T'] @ r_ + t; c['oc'] = c['oc'] @ r_ + t; c['n'] = c['n'] @ r_; c['M'] = np.einsum('ij,njk->nik', r_.T, c['M'])
im_ = None
if OPT['affiner'] and OPT['image'] and len(N) > 1:                     # dernier calage, sur les traits du visage
    from calage_image import Image as Im_, cale as cale_
    for c in N: d = c['oc'] - c['P']; c['face'] = np.abs((c['n'] * d).sum(1)) / np.linalg.norm(d, axis=1)
    try: im_ = Im_(A, Xp[idx('nose')].mean(0))
    except ValueError as e: print('calage sur l image :', e)
for c in N[1:]:                                                        # affinage en bloc, sur la peau fixe commune
    a = A['P'][pl(A) & (zone.query(A['P'])[0] < .012)]; ta = cKDTree(a)
    for _ in range(25 if OPT['affiner'] else 0):
        m = np.where(pl(c) & (zone.query(c['P'])[0] < .014))[0]; m = m[::max(1, len(m) // 20000)]; e, j = ta.query(c['P'][m]); g = e < max(np.quantile(e, .5), .0015)
        if g.sum() < 300: break
        s, r_, t = sim(c['P'][m][g], a[j[g]], echelle=False); an = np.degrees(np.arccos(np.clip((np.trace(r_) - 1) / 2, -1, 1)))
        deplace(c, r_, t)
    if im_:
        r_, t, bil[c['v']]['image'] = cale_(im_, c, lambda P: zone.query(P)[0] < .013)
        if r_ is not None: deplace(c, r_, t)
    m = np.where(pl(c) & (zone.query(c['P'])[0] < .014))[0]; m = m[::max(1, len(m) // 20000)]; e, j = ta.query(c['P'][m]); bil[c['v']]['ecart_mm'] = float(1000 * np.median(e)); g = (e < .003) & OPT['couleur']                           # meme peau, meme endroit : rapport des couleurs
    if g.sum() > 200: ia = np.where(pl(A) & (zone.query(A['P'])[0] < .012))[0]; k = np.median((A['rgb'][ia[j[g]]].clip(.02) ** 2.2) / (c['rgb'][m][g].clip(.02) ** 2.2), 0).clip(.5, 2); c['rgb'] = (c['rgb'].clip(0) ** 2.2 * k) ** (1 / 2.2); bil[c['v']]['gain'] = k.round(2).tolist()
for c in N:
    d = c['oc'] - c['P']; d = d / np.linalg.norm(d, axis=1, keepdims=True); c['n'] = c['n'] * np.sign((c['n'] * d).sum(1, keepdims=True)); c['face'] = (c['n'] * d).sum(1)
# la photo principale garde tout ce qu'elle voit bien ; les suivantes (de la plus proche a la plus tournee) ne font que completer. Un point qui tombe devant ou sur une surface deja vue, ou dans le fond d'une photo prioritaire, la contredit : retire.
D8 = 4
def carte(c, Pw):                                                       # profondeur vue par cette photo, sur une grille reduite, dans sa camera
    X = (Pw - c['T']) @ c['R'].T / c['S']; h, w = c['mas'].shape; K = c['K']; u = np.stack([X[:, 0] / X[:, 2] * K[0, 0] + K[0, 2] - c['org'][0], X[:, 1] / X[:, 2] * K[1, 1] + K[1, 2] - c['org'][1]], 1) / D8; a = np.round(u).astype(int); H, L = h // D8 + 1, w // D8 + 1; g = (a[:, 0] >= 0) & (a[:, 0] < L) & (a[:, 1] >= 0) & (a[:, 1] < H); return X[:, 2], a, g, (H, L)
A['gc'] = A['face'] > .16; ordre = [A] + sorted(N[1:], key=lambda c: -float(c['oc'] @ A['oc'] / np.linalg.norm(c['oc']) / np.linalg.norm(A['oc'])) if np.linalg.norm(A['oc']) > 1e-6 else float(np.linalg.norm(c['oc'] - A['oc'])))
if OPT['miroir']:                                      # cote jamais photographie : l'autre cote, en miroir, seulement la ou aucune photo ne voit
    from studio_serveur import repere
    o_, B_ = repere(Xp); n_ = B_[:, 0]; Hm = np.eye(3) - 2 * np.outer(n_, n_); tm = 2 * (o_ @ n_) * n_
    for c in list(ordre[1:]): ordre.append({**c, 'v': c['v'] + '-miroir', 'P': c['P'] @ Hm + tm, 'n': c['n'] @ Hm, 'M': np.einsum('ij,njk->nik', Hm, c['M']), 'R': c['R'] @ Hm, 'T': c['T'] @ Hm + tm, 'oc': c['oc'] @ Hm + tm, 'rgb': c['rgb'].copy()}); bil[c['v'] + '-miroir'] = {}
    N = ordre
for i, c in enumerate(ordre):
    g = c['face'] > np.where((c['cl'] == 3) & (i == 0), .05, .16)
    if i: g &= np.isin(c['cl'], (2, 3, 4, 24, 25, 26, 27, 28))         # l'habit change de plis et le buste de pose d'une photo a l'autre : principale seulement
    for o in ordre[:i] if OPT['contredit'] else []:
        z_, a, d_, (H, L) = carte(o, o['P'][o['bien']]); Z = np.full((H, L), np.inf); np.minimum.at(Z, (a[d_, 1], a[d_, 0]), z_[d_]); Z = np.where(np.isfinite(Z), Z, ndi.minimum_filter(Z, 3)); zc, a, d_, _ = carte(o, c['P']); q = np.where(d_)[0]; zo = Z[a[q, 1], a[q, 0]]
        ry = max(1, int(.010 / np.median(z_) * o['K'][0, 0] / D8)); Zm = ndi.minimum_filter(Z, 2 * ry + 1)[a[q, 1], a[q, 0]]; g[q[np.isfinite(Zm) & (zc[q] < Zm - .006)]] = False      # flotte devant tout ce que la photo prioritaire voit autour
        ob = np.where(o['bien'])[0]; e, j = cKDTree(o['P'][ob]).query(c['P'], distance_upper_bound=.016); vu = np.isfinite(e); jj = ob[np.minimum(j, len(ob) - 1)]; dv = c['P'] - o['P'][jj]; pn = (dv * o['n'][jj]).sum(1); g &= ~(vu & (np.sqrt(np.maximum((dv ** 2).sum(1) - pn ** 2, 0)) < .0012))      # au-dessus ou au-dessous d'une surface deja bien vue, quelle que soit la matiere
        ms = o['mas'][::D8, ::D8]; ms = ndi.binary_dilation(ms, iterations=max(1, int(.006 / np.median(z_) * o['K'][0, 0] / D8))); y, x = np.minimum(a[q, 1], ms.shape[0] - 1), np.minimum(a[q, 0], ms.shape[1] - 1); g[q[~ms[y, x]]] = False      # fond sur la photo prioritaire
    # bien vu : assez de face, sans mouchetis (moyenne des voisins)
    t_ = cKDTree(c['P'][::5]); f5 = c['face'][::5]; c['bien'] = g & (f5[t_.query(c['P'], k=12)[1]].mean(1) > .34); c['g'] = g
for i, c in enumerate(ordre):                                          # les bords rasants cedent a la photo suivante qui couvre la meme zone
    for o in ordre[i + 1:]: e, j = cKDTree(o['P'][o['g']]).query(c['P'], distance_upper_bound=.012); jj = np.minimum(j, o['g'].sum() - 1); dv = c['P'] - o['P'][o['g']][jj]; pn = (dv * o['n'][o['g']][jj]).sum(1); c['g'] = c['g'] & ~(np.isfinite(e) & ~c['bien'] & (np.sqrt(np.maximum((dv ** 2).sum(1) - pn ** 2, 0)) < .0012))
for i, c in enumerate(ordre[1:] if OPT['couleur'] else [], 1):                                   # couleur : rapport par matiere (peau, cheveux, habit), lu a la jonction, fondu dans l'espace
    pr_ = np.concatenate([o['P'] for o in ordre[:i]]); pc = np.concatenate([o['rgb'] for o in ordre[:i]]); pk = np.concatenate([o['cl'] for o in ordre[:i]])
    for q_ in np.unique(c['cl']):
        m = np.where(c['cl'] == q_)[0]; k = np.where(pk == q_)[0]
        if len(m) < 300 or len(k) < 300: continue
        ms = m[::max(1, len(m) // 15000)]; tk = cKDTree(pr_[k]); e, j = tk.query(c['P'][ms], k=8, distance_upper_bound=.008); u = np.isfinite(e).all(1)
        if u.sum() < 150: continue
        tc = cKDTree(c['P'][m]); mi = c['rgb'][m][tc.query(c['P'][ms[u]], k=8)[1]].mean(1); ra = np.log(pc[k][j[u]].mean(1).clip(.02) / mi.clip(.02)).clip(-.7, .7); tu_ = cKDTree(c['P'][ms[u]]); n_ = min(200, u.sum()); b = c['P'][m]; gr = np.unique(np.round(b / .006).astype(int), axis=0, return_inverse=True); e2, j2 = tu_.query(gr[0] * .006, k=n_); w = 1 / (e2 + .006) ** 2; G_ = (ra[j2] * w[..., None]).sum(1) / w.sum(1, keepdims=True); tg = cKDTree(gr[0] * .006); e3, j3 = tg.query(b, k=min(8, len(G_))); w = 1 / (e3 + .001) ** 2; c['rgb'][m] = np.clip(c['rgb'][m] * np.exp((G_[j3] * w[..., None]).sum(1) / w.sum(1, keepdims=True)), 0, 1)
for c in N: bil[c['v']]['gardes'] = int(c['g'].sum())
from scipy.spatial.transform import Rotation as Ro
from calage_rayons import ecrire_ply
if OPT['definition']:                                                  # chaque splat de la tete devient 2 x 2, colores par la photo agrandie x4 (detail devine par HAT, jamais mesure)
    from PIL import Image
    J_ = []
    for c in ordre:
        f_ = SP / f"sr_{c['v']}.png"
        if 'miroir' not in c['v']: b_ = SP / f"brut_{c['v']}.png"; Image.fromarray(c['raw']).save(b_); J_.append(dict(photo=b_.as_posix(), boite=[0, 0, c['raw'].shape[1], c['raw'].shape[0]], sortie=f_.as_posix()))
    (SP / 'agrandir.json').write_text(json.dumps(J_)); r = subprocess.run([(moteur('DAT-SR') + '/venv/Scripts/python.exe'), '-I', str(T / 'sr_photo.py'), '4xNomos8kHAT-L-otf', str(SP / 'agrandir.json')], capture_output=True, text=True)
    if r.returncode: sys.exit('agrandissement : ' + r.stderr[-300:])
    for c in N:
        v_ = c['v'].replace('-miroir', ''); I = np.asarray(Image.open(SP / f'sr_{v_}.png').convert('RGB')); g = c['g']; te = g & np.isin(c['cl'], (2, 3, 4, 24, 25, 26, 27, 28)); a = np.where(te)[0]
        yy_, xx_ = 4 * c['px'][a, 1], 4 * c['px'][a, 0]; co = np.stack([sum(I[yy_ + 2 * j + m, xx_ + 2 * i + n].astype(np.float32) for m in (0, 1) for n in (0, 1)) / 1020. for j in (0, 1) for i in (0, 1)])
        ref = c['raw'][c['px'][a, 1], c['px'][a, 0]] / 255.; s1_, s2_ = c['e'][a, 0] / .85, c['e'][a, 1] / .85 * c['sg'][a]; L = {k: [c[k][g & ~te]] for k in ('P', 'M', 'rgb', 'al', 'e', 'cl')}
        for q_, (dy, dx) in enumerate(((-.25, -.25), (-.25, .25), (.25, -.25), (.25, .25))):
            L['P'].append(c['P'][a] + dx * s1_[:, None] * c['M'][a][..., 0] + dy * s2_[:, None] * c['M'][a][..., 1]); L['M'].append(c['M'][a]); L['rgb'].append(np.clip(c['rgb'][a] * (co[q_].clip(.004) / ref.clip(.004)).clip(.4, 2.5), 0, 1)); L['al'].append(c['al'][a]); L['e'].append(c['e'][a] * [.55, .55, .6]); L['cl'].append(c['cl'][a])
        c.update({k: np.concatenate(x) for k, x in L.items()}); c['g'] = np.ones(len(c['P']), bool)
    for x in [*SP.glob('sr_*.png'), *SP.glob('brut_*.png'), SP / 'agrandir.json']: x.unlink(missing_ok=True)
z = lambda k: np.concatenate([c[k][c['g']] for c in N]); M = z('M'); M[..., 1] *= np.sign(np.linalg.det(M))[:, None]; P, RG, AL, E, CL = z('P'), z('rgb'), z('al'), z('e'), z('cl'); Q_ = Ro.from_matrix(M).as_quat()[:, [3, 0, 1, 2]]
iso = cKDTree(P).query(P, k=25, workers=-1)[0][:, -1] < .0045; P, RG, AL, E, CL, Q_ = P[iso], RG[iso], AL[iso], E[iso], CL[iso], Q_[iso]      # points isoles au bord des cheveux
# fentes de peau entre deux photos : points pris sur la tete, poses au niveau des voisins, couleur des voisins
rg = np.random.default_rng(0); Tq = Xp[fo_F]; ar = np.linalg.norm(np.cross(Tq[:, 1] - Tq[:, 0], Tq[:, 2] - Tq[:, 0]), axis=1); fi = rg.choice(len(fo_F), 400000, p=ar / ar.sum()); u_, v_ = rg.random((2, 400000)); f_ = u_ + v_ > 1; u_[f_], v_[f_] = 1 - u_[f_], 1 - v_[f_]; B = Tq[fi, 0] + u_[:, None] * (Tq[fi, 1] - Tq[fi, 0]) + v_[:, None] * (Tq[fi, 2] - Tq[fi, 0]); nb = np.cross(Tq[fi, 1] - Tq[fi, 0], Tq[fi, 2] - Tq[fi, 0]); nb /= np.linalg.norm(nb, axis=1, keepdims=True) + 1e-12
B = B[(e_ := cKDTree(P).query(B)[0]) < .012]; nb = nb[e_ < .012]; pe_ = np.where(CL == 3)[0][::4]; tp = cKDTree(P[pe_]); e_, j_ = tp.query(B, k=40, distance_upper_bound=.012); ok_ = np.isfinite(e_).all(1); B, nb, e_, j_ = B[ok_], nb[ok_], e_[ok_], j_[ok_]
ev_ = cKDTree(Xp[np.concatenate([idx('lips'), idx('nose'), idx('left_eyeball'), idx('right_eyeball')])]).query(B)[0] > .008; B, nb, e_, j_ = B[ev_], nb[ev_], e_[ev_], j_[ev_]      # jamais sur la bouche, le nez ou les yeux
for _ in range(2): B = B + nb * (((P[pe_[j_]] - B[:, None]) * nb[:, None]).sum(-1) * (w_ := 1 / (e_ + .001)) ).sum(1, keepdims=True) / w_.sum(1, keepdims=True); e_, j_ = tp.query(B, k=40)
ce = P[pe_[j_]].mean(1) - B; ce -= nb * (ce * nb).sum(1, keepdims=True); m_ = (cKDTree(P).query(B)[0] > .0007) & (np.linalg.norm(ce, axis=1) < .75 * e_.mean(1)) & (e_[:, 0] < .007) & (((A['oc'] - B) * nb).sum(1) / np.linalg.norm(A['oc'] - B, axis=1) < .45); B, nb, e_, j_ = B[m_], nb[m_], e_[m_], j_[m_]
if len(B) and OPT['fentes']: w_ = 1 / (e_ + .0005) ** 2; co = (RG[pe_[j_]] * w_[..., None]).sum(1) / w_.sum(1, keepdims=True); t1 = np.cross(nb, [0., 1, 0]); t1 /= np.linalg.norm(t1, axis=1, keepdims=True) + 1e-9; P = np.concatenate([P, B]); RG = np.concatenate([RG, co]); AL = np.concatenate([AL, np.full(len(B), .97)]); E = np.concatenate([E, np.tile([.0007, .0007, .0001], (len(B), 1))]); CL = np.concatenate([CL, np.full(len(B), 3)]); Q_ = np.concatenate([Q_, Ro.from_matrix(np.stack([t1, np.cross(nb, t1), nb], 2)).as_quat()[:, [3, 0, 1, 2]]])
bil['fentes_bouchees'] = len(B) * OPT['fentes']; ecrire_ply(SP / 'tete_sapiens.ply', P, np.clip(RG, 0, 1), AL, E, Q_); np.save(SP / 'tete_sapiens_classe.npy', CL.astype(np.uint8))
(SP / 'controle_sapiens.json').write_text(json.dumps(dict(points=len(P), photos=bil, conformer=0, corrections=OPT), indent=1)); print('OK Sapiens2', len([c for c in N if 'miroir' not in c['v']]), 'photo(s),', len(P), 'points', json.dumps(bil))
