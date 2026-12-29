"""Peau en surfels poses sur le maillage recale (FLAME + relief Sapiens2), colores par la photo. worker (SHARP_PY), -I -X utf8.
usage : surfels_maillage.py <dossier splats> [options json]
Pourquoi : les splats tires des pixels (tete_sapiens.ply) ont une orientation bruitee (la pointmap a ~0,4 mm de bruit, autant que l'ecart
entre voisins) et forment des « rideaux » la ou la photo voit la surface de chant (dessous du menton, cou, ailes du nez) : vers sombres
et dents quand on tourne la tete. Ici la surface est un maillage lisse : FLAME subdivise, deplace le long de sa normale vers la surface
Sapiens2 (decalage median local, lisse sur le maillage, borne), donc orientations propres et pas de rideau.
Couleur : pixel de la photo la ou la photo voit la surface de face (|cos| > 0,25, pas cachee), sinon la texture du maillage
(albedo du pipeline, FreeUV pour le non vu, trous combles) ajustee en gain sur la photo ; fondu entre les deux.
Lit travail.json (camera), travail_sapiens.json (pointmap, uv FLAME), tete_sapiens.ply + tete_sapiens_classe.npy (relief).
Ecrit tete_maillage.ply (surfels), et 'maillage' dans controle_sapiens.json.
options : {"points": 450000, "dense": 6, "taille": 1.2, "subdiv": 2, "voisinage_mm": 3, "borne_mm": 8, "lissage": 10, "texture": chemin}"""
import sys, json, time, math, numpy as np
from pathlib import Path
from plyfile import PlyData
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from calage_rayons import ecrire_ply
from chemins import donnee

t0 = time.time(); D = Path(sys.argv[1]); OPT = {'points': 450000, 'subdiv': 2, 'voisinage_mm': 3, 'borne_mm': 8, 'lissage': 10, **(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})}
J = json.load(open(D / 'travail_sapiens.json', encoding='utf-8')); C = np.load(J['cam']); K = C['K'].astype(np.float64); f = float(K[0, 0])
FA = np.load(J['flame_uv']); fc, uvf, uvs = FA['faces'].astype(np.int64), FA['uv_faces'].astype(np.int64), FA['uvs'].astype(np.float64)
V = C['Xc'].astype(np.float64)


def subdiv(Fc, X):
    """decoupe chaque triangle en 4 (milieux des aretes) ; meme ordre des faces quel que soit X (geometrie ou uv)"""
    E = np.sort(np.concatenate([Fc[:, [0, 1]], Fc[:, [1, 2]], Fc[:, [2, 0]]]), 1); Eu, inv = np.unique(E, axis=0, return_inverse=True)
    M = len(X) + np.arange(len(Eu)); X2 = np.concatenate([X, (X[Eu[:, 0]] + X[Eu[:, 1]]) / 2]); n = len(Fc)
    a, b, c = M[inv[:n]], M[inv[n:2 * n]], M[inv[2 * n:]]
    return np.concatenate([np.stack([Fc[:, 0], a, c], 1), np.stack([a, Fc[:, 1], b], 1), np.stack([c, b, Fc[:, 2]], 1), np.stack([a, b, c], 1)]), X2


REG = np.load(donnee('flame_regions.npz'))                 # regions FLAME (masques FLAME2020) : globes, cuir chevelu...
flab = np.arange(len(fc))                                                     # face FLAME d'origine de chaque face subdivisee
for _ in range(int(OPT['subdiv'])): fc, V = subdiv(fc, V); uvf, uvs = subdiv(uvf, uvs); flab = np.tile(flab, 4)
F0 = FA['faces'].astype(np.int64)
globe_f = np.isin(F0, np.concatenate([REG['left_eyeball'], REG['right_eyeball']])).all(1)[flab]
crane_f = np.isin(F0, REG['scalp']).any(1)[flab] & ~globe_f


def normales(Fc, X):
    fn = np.cross(X[Fc[:, 1]] - X[Fc[:, 0]], X[Fc[:, 2]] - X[Fc[:, 0]]); vn = np.zeros_like(X)
    for k in range(3): np.add.at(vn, Fc[:, k], fn)
    vn /= np.linalg.norm(vn, axis=1, keepdims=True) + 1e-12
    if (vn * (X - X.mean(0))).sum(1).mean() < 0: vn = -vn
    return vn


# --- relief : decalage le long de la normale vers la surface Sapiens2 (peau, levres, cou vus de face) ---
e = PlyData.read(str(D / 'tete_sapiens.ply'))['vertex']; Ps = np.stack([e['x'], e['y'], e['z']], 1).astype(np.float64)
cl = np.load(D / 'tete_sapiens_classe.npy'); Ps = Ps[np.isin(cl, [3, 24, 25])]
vn = normales(fc, V); vis = (vn * V).sum(1) < 0
r = OPT['voisinage_mm'] / 1000; tr = cKDTree(Ps); off = np.zeros(len(V)); poids = np.zeros(len(V))
lst = tr.query_ball_point(V[vis], r, workers=-1); iv = np.nonzero(vis)[0]
for j, L in zip(iv, lst):
    if len(L) >= 4:
        d = (Ps[L] - V[j]) @ vn[j]; off[j] = np.median(d); poids[j] = 1
if OPT.get('multi'):
    # relief par toutes les photos : chaque vue mesure le decalage le long de la normale (pointmap Sapiens2 de la vue, calee sur la tete
    # FLAME de la vue sans conformer), pondere par l'angle de vue ; mediane ponderee par sommet. Une vue de cote fixe la saillie du nez,
    # que la photo principale voit mal.
    from calage_rayons import TeteFlame, caler, focale_points
    from scipy import ndimage as ndi
    RAWm = Path(OPT['multi']['raw']); vues_m = OPT['multi']['vues']; pas_m = int(OPT['multi'].get('pas', 3))
    def mesure_vue(cam_f, sap_f, maitre):
        Cn = np.load(cam_f); Kn = Cn['K'].astype(np.float64); Xn = Cn['Xc'].astype(np.float64); fcn = FA['faces'].astype(np.int64)
        for _ in range(int(OPT['subdiv'])): fcn, Xn = subdiv(fcn, Xn)
        Sn = np.load(sap_f); Pn, An, sgn_, (xa, ya) = Sn['points'], Sn['alpha'], Sn['seg'], Sn['crop_xy']
        pe = ndi.binary_erosion(np.isin(sgn_, [3, 24, 25]) & (An > .6), iterations=3)
        yy, xx = np.mgrid[0:pe.shape[0]:pas_m, 0:pe.shape[1]:pas_m]; mm = pe[yy, xx] & np.isfinite(Pn[yy, xx, 2]) & (Pn[yy, xx, 2] > 0); yy, xx = yy[mm], xx[mm]
        u = np.stack([xx + xa, yy + ya], 1).astype(np.float64)
        tn = TeteFlame(Cn['Xc'], Cn['uv'], .25); c_ = caler(tn, u, Pn[yy, xx, 2].astype(np.float64), 0.0, focale=(focale_points(Pn, pe) or 0) / Kn[0, 0])
        ok = c_['dedans']; z = c_['z'][ok]; uk = u[ok]
        Pts = np.stack([(uk[:, 0] - Kn[0, 2]) * z / Kn[0, 0], (uk[:, 1] - Kn[1, 2]) * z / Kn[1, 1], z], 1)
        vnn = normales(fcn, Xn); cosn = -(vnn * Xn).sum(1) / np.linalg.norm(Xn, axis=1)
        o_ = np.full(len(Xn), np.nan); trn = cKDTree(Pts); vv = np.nonzero(cosn > .25)[0]
        for j, L in zip(vv, trn.query_ball_point(Xn[vv], r, workers=-1)):
            if len(L) >= 4: o_[j] = np.median((Pts[L] - Xn[j]) @ vnn[j])
        wv = np.clip((cosn - .25) / .4, 0, 1) * (1.5 if maitre else 1.)
        return o_, np.where(np.isfinite(o_), wv, 0)
    mes = [mesure_vue(J['cam'], J['sapiens'], True)] + [mesure_vue(RAWm / v / 'cam_tete.npz', RAWm / v / 'sapiens_raw_0.npz', False) for v in vues_m]
    O_ = np.stack([np.nan_to_num(m[0]) for m in mes], 1); W_ = np.stack([m[1] for m in mes], 1)
    W_[np.abs(O_) > OPT['borne_mm'] / 1000] = 0
    so_ = np.argsort(O_, 1); Os, Ws = np.take_along_axis(O_, so_, 1), np.take_along_axis(W_, so_, 1); cw = np.cumsum(Ws, 1)
    km = (cw >= cw[:, -1:] / 2).argmax(1); off = Os[np.arange(len(V)), km]; poids = (cw[:, -1] > .3).astype(float)
    MULTI = dict(vues=1 + len(vues_m), sommets_mesures_par_vue=[int((m[1] > 0).sum()) for m in mes], sommets_mesures=int(poids.sum()))
borne = OPT['borne_mm'] / 1000; poids[np.abs(off) > borne] = 0; off[poids == 0] = 0
E = np.unique(np.sort(np.concatenate([fc[:, [0, 1]], fc[:, [1, 2]], fc[:, [2, 0]]]), 1), axis=0)
deg = np.bincount(E.ravel(), minlength=len(V)).astype(float)
o, w = off * poids, poids.copy()
for _ in range(int(OPT['lissage'])):                     # lissage par voisinage du maillage ; s'eteint doucement hors des zones mesurees
    so = np.zeros(len(V)); sw = np.zeros(len(V)); np.add.at(so, E[:, 0], o[E[:, 1]]); np.add.at(so, E[:, 1], o[E[:, 0]]); np.add.at(sw, E[:, 0], w[E[:, 1]]); np.add.at(sw, E[:, 1], w[E[:, 0]])
    o = (o + so) / (1 + deg); w = (w + sw) / (1 + deg)
dep = np.where(w > 1e-3, o / np.maximum(w, 1e-9), 0) * np.clip(w * 4, 0, 1)
V2 = V + dep[:, None] * vn; vn2 = normales(fc, V2)

# --- echantillonnage des surfels ---
T = V2[fc]; ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2; n = int(OPT['points'])
S = np.load(J['sapiens']); RGB, A, sg, (x0, y0) = S['rgb'].astype(np.float64) / 255, S['alpha'], S['seg'], S['crop_xy']; h, w_ = A.shape
# densite : x `dense` sur les faces que la photo voit de face (peau), pour garder le grain des pixels ; le reste au pas courant
G_ = T.mean(1); g2 = G_ @ K.T; gu = g2[:, :2] / g2[:, 2:] - [x0, y0]; fn_ = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]); fn_ /= np.linalg.norm(fn_, axis=1, keepdims=True) + 1e-12
fn_ *= np.sign(((vn2[fc].mean(1)) * fn_).sum(1))[:, None]; gi_, gj_ = np.clip(gu[:, 1].astype(int), 0, h - 1), np.clip(gu[:, 0].astype(int), 0, w_ - 1)
devant = (-(fn_ * G_).sum(1) / np.linalg.norm(G_, axis=1) > .2) & (gu[:, 0] >= 0) & (gu[:, 0] < w_) & (gu[:, 1] >= 0) & (gu[:, 1] < h) & ~np.isin(sg[gi_, gj_], [0, 4])
wf = ar * np.where(devant, float(OPT.get('dense', 6)), 1.)
rng = np.random.default_rng(0); fi = rng.choice(len(fc), n, p=wf / wf.sum())
pas_s = np.sqrt(ar[fi] / (n * wf[fi] / wf.sum()))                    # espacement local attendu de chaque surfel
a_, b_ = rng.random(n), rng.random(n); fl = a_ + b_ > 1; a_[fl], b_[fl] = 1 - a_[fl], 1 - b_[fl]; bc = np.stack([1 - a_ - b_, a_, b_], 1)
Q = (T[fi] * bc[:, :, None]).sum(1); UV = (uvs[uvf[fi]] * bc[:, :, None]).sum(1)
nr = (vn2[fc[fi]] * bc[:, :, None]).sum(1); nr /= np.linalg.norm(nr, axis=1, keepdims=True)

# --- couleur : photo si vue de face et non cachee, sinon texture ajustee ---
q2 = Q @ K.T; uq = q2[:, :2] / q2[:, 2:]; px, py = uq[:, 0] - x0, uq[:, 1] - y0
dans = (px >= 0) & (px < w_ - 1) & (py >= 0) & (py < h - 1)
# profondeur vue : la surface du maillage depuis la camera (z minimal par case de 3 px)
cell = 3; ci, cj = np.clip((py // cell).astype(int), 0, h // cell), np.clip((px // cell).astype(int), 0, w_ // cell)
zmin = np.full((h // cell + 1, w_ // cell + 1), np.inf); np.minimum.at(zmin, (ci[dans], cj[dans]), Q[dans, 2])
cosv = -(nr * Q).sum(1) / np.linalg.norm(Q, axis=1)
ix, iy = np.clip(px.astype(int), 0, w_ - 1), np.clip(py.astype(int), 0, h - 1)
vu = dans & (Q[:, 2] < zmin[ci, cj] + float(OPT.get('cache_mm', 12)) / 1000) & (cosv > -.2) & (A[iy, ix] > .5) & ~np.isin(sg[iy, ix], [0, 1, 2, 4])   # tout le visible sauf fond, accessoires (1), lunettes (2), cheveux (4) (yeux, sourcils, bouche compris)
fx, fy = px - ix, py - iy; ix1, iy1 = np.minimum(ix + 1, w_ - 1), np.minimum(iy + 1, h - 1)
cph = (RGB[iy, ix] * ((1 - fx) * (1 - fy))[:, None] + RGB[iy, ix1] * (fx * (1 - fy))[:, None] + RGB[iy1, ix] * ((1 - fx) * fy)[:, None] + RGB[iy1, ix1] * (fx * fy)[:, None])
tx = OPT.get('texture') or J['albedo']; al = np.asarray(Image.open(tx).convert('RGB'), np.float64) / 255; Ha, Wa = al.shape[:2]
from scipy import ndimage as ndi
cv_ = al.sum(2) > .03; _, (iy_, ix_) = ndi.distance_transform_edt(~cv_, return_indices=True)       # zones vides : couleur couverte la plus proche, floutee
al = np.where(cv_[..., None], al, ndi.gaussian_filter(al[iy_, ix_], (Ha / 128, Wa / 128, 0)))
ctx = al[np.clip(((1 - UV[:, 1]) * Ha).astype(int), 0, Ha - 1), np.clip((UV[:, 0] * Wa).astype(int), 0, Wa - 1)]
sel = vu & (cosv > .5)
gain = np.median(cph[sel], 0) / np.maximum(np.median(ctx[sel], 0), 1e-3) if sel.sum() > 1000 else np.ones(3)
ctx = np.clip(ctx * gain, 0, 1)
# la ou la photo voit des cheveux devant, la peau du maillage passerait devant les meches : retiree
sous_cheveux = dans & (Q[:, 2] < zmin[ci, cj] + .003) & (cosv > .15) & (A[iy, ix] > .5) & (sg[iy, ix] == 4)
wph = vu.astype(float)
# nez : le nez FLAME depasse moins que le vrai ; son flanc eloigne, vu de biais, ramasse les pixels de l'oeil voisin.
# Dans le contour du nez vu sur la photo (MediaPipe), la photo ne colore que les faces bien tournees vers la camera.
nez_tex = np.zeros(len(Q), bool)
mpf = Path(J['cam']).parent / 'mp.json'
if mpf.exists() and OPT.get('nez', True):
    import cv2
    Lm = np.array(next(iter(json.load(open(mpf)).values()))['L'])[:, :2] - [x0, y0]
    cont = [168, 193, 245, 188, 174, 236, 198, 209, 129, 64, 240, 75, 60, 20, 242, 141, 94, 370, 462, 250, 290, 305, 460, 294, 358, 429, 420, 456, 399, 412, 465, 417]
    pts = Lm[cont]; c0 = pts.mean(0); m_ = np.zeros((h, w_), np.uint8)
    cv2.fillPoly(m_, [np.round(c0 + (pts - c0) * float(OPT.get('nez_marge', 1.15))).astype(np.int32)], 1)
    m_ = cv2.GaussianBlur(m_.astype(np.float32), (0, 0), 4)
    dans_nez = m_[iy, ix] * dans
    c0_, c1_ = float(OPT.get('nez_cos_min', .35)), float(OPT.get('nez_cos_plein', .65))
    w_nez = np.clip((cosv - c0_) / (c1_ - c0_), 0, 1)
    wph = wph * (1 - dans_nez * (1 - w_nez)); nez_tex = vu & (dans_nez > .5) & (w_nez < .5)
# yeux en maillage (option) : dans l'ouverture de l'oeil vue sur la photo, seuls les globes FLAME restent (colores par la photo) ;
# la paupiere FLAME, moins ouverte que la vraie, est retiree la ou elle passerait devant l'oeil
oeil_retire = np.zeros(len(Q), bool)
if OPT.get('yeux_maillage') and mpf.exists():
    import cv2
    Lm = np.array(next(iter(json.load(open(mpf)).values()))['L'])[:, :2] - [x0, y0]; ye = np.zeros((h, w_), np.uint8)
    for cont in ([33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246], [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466]):
        pts = Lm[cont]; c0 = pts.mean(0); cv2.fillPoly(ye, [np.round(c0 + (pts - c0) * float(OPT.get('yeux_marge', 1.0))).astype(np.int32)], 1)
    dans_oeil = dans & (ye[iy, ix] > 0); gl = globe_f[fi]
    oeil_retire = dans_oeil & ~gl & (cosv > 0)
    wph = np.where(dans_oeil & gl, 1., wph)
wph = wph[:, None]; col = wph * cph + (1 - wph) * ctx

# --- surfels plats orientes par la normale du maillage ---
pas_m = math.sqrt(ar.sum() / n)
t1 = np.cross(nr, [0, 1., 0]); bad = np.linalg.norm(t1, axis=1) < .1; t1[bad] = np.cross(nr[bad], [1., 0, 0]); t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
qf = Rotation.from_matrix(np.stack([t1, np.cross(nr, t1), nr], 2)).as_quat()[:, [3, 0, 1, 2]]
tl = float(OPT.get('taille', 1.2)); sc = np.stack([pas_s * tl, pas_s * tl, pas_s * .08], 1)   # tirage aleatoire : 1,2 x l'espacement pour ne pas laisser de trous
k_ = ~sous_cheveux & ~oeil_retire
Qo, colo, sco, qfo = Q[k_], col[k_], sc[k_], qf[k_]; n_coque = 0
if float(OPT.get('coque_mm', 0)) > 0:
    # coque de cheveux (option) : surfels sur le cuir chevelu FLAME, decales de coque_mm vers l'exterieur, colores par des pixels de
    # cheveux de la photo tires au hasard (grain) ; la ou la photo voit de la peau de face (front), pas de coque
    fcq = np.nonzero(crane_f)[0]; Tq = V2[fc[fcq]]; arq = np.linalg.norm(np.cross(Tq[:, 1] - Tq[:, 0], Tq[:, 2] - Tq[:, 0]), axis=1) / 2
    nq = int(OPT.get('coque_points', 200000)); rq = np.random.default_rng(1); fq = rq.choice(len(fcq), nq, p=arq / arq.sum())
    a2, b2 = rq.random(nq), rq.random(nq); fl2 = a2 + b2 > 1; a2[fl2], b2[fl2] = 1 - a2[fl2], 1 - b2[fl2]; bq = np.stack([1 - a2 - b2, a2, b2], 1)
    nrq = (vn2[fc[fcq[fq]]] * bq[:, :, None]).sum(1); nrq /= np.linalg.norm(nrq, axis=1, keepdims=True)
    Pq = (Tq[fq] * bq[:, :, None]).sum(1) + nrq * float(OPT['coque_mm']) / 1000
    q2_ = Pq @ K.T; uq_ = q2_[:, :2] / q2_[:, 2:] - [x0, y0]; inq = (uq_[:, 0] >= 0) & (uq_[:, 0] < w_) & (uq_[:, 1] >= 0) & (uq_[:, 1] < h)
    iq, jq = np.clip(uq_[:, 1].astype(int), 0, h - 1), np.clip(uq_[:, 0].astype(int), 0, w_ - 1)
    cq_ = -(nrq * Pq).sum(1) / np.linalg.norm(Pq, axis=1)
    peau_devant = inq & (cq_ > .2) & np.isin(sg[iq, jq], [3, 24, 25]) & (A[iq, jq] > .5)
    chev = RGB[(sg == 4) & (A > .5)]
    chev = chev if len(chev) > 500 else np.array([[.23, .16, .11]])
    cq = chev[rq.integers(0, len(chev), nq)]
    ok_q = ~peau_devant; pas_q = math.sqrt(arq.sum() / nq)
    t1q = np.cross(nrq, [0, 1., 0]); bdq = np.linalg.norm(t1q, axis=1) < .1; t1q[bdq] = np.cross(nrq[bdq], [1., 0, 0]); t1q /= np.linalg.norm(t1q, axis=1, keepdims=True)
    qq = Rotation.from_matrix(np.stack([t1q, np.cross(nrq, t1q), nrq], 2)).as_quat()[:, [3, 0, 1, 2]]
    Qo = np.concatenate([Qo, Pq[ok_q]]); colo = np.concatenate([colo, cq[ok_q]]); sco = np.concatenate([sco, np.tile([pas_q * 1.5, pas_q * 1.5, pas_q * .1], (ok_q.sum(), 1))]); qfo = np.concatenate([qfo, qq[ok_q]]); n_coque = int(ok_q.sum())
ecrire_ply(D / 'tete_maillage.ply', Qo, colo, np.full(len(Qo), .95), sco, qfo)
st = dict(points=int(len(Qo)), yeux_maillage=bool(OPT.get('yeux_maillage')), oeil_paupiere_retiree=int(oeil_retire.sum()), coque_cheveux=n_coque, retires_sous_cheveux=int(sous_cheveux.sum()), espacement_mm_vu=round(float(np.median(pas_s[vu])) * 1000, 3), espacement_mm_reste=round(float(np.median(pas_s[~vu])) * 1000, 3), sommets=len(V2), relief_mesure=int(poids.sum()), relief_median_mm=round(float(np.median(np.abs(off[poids > 0]))) * 1000, 2) if poids.any() else 0,
          **({'multi': MULTI} if OPT.get('multi') else {}), couleur_photo=int((wph[:, 0] > .5).sum()), nez_texture=int(nez_tex.sum()), gain_texture=[round(float(g), 3) for g in gain], secondes=round(time.time() - t0, 1))
cj = D / 'controle_sapiens.json'; c = json.load(open(cj, encoding='utf-8')) if cj.exists() else {}; c['maillage'] = st
json.dump(c, open(cj, 'w', encoding='utf-8'), indent=1, ensure_ascii=False); print('OK maillage', json.dumps(st))
