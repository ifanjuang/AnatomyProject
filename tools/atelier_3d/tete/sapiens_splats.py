"""Splats Sapiens2 de la tete (un splat par point de la pointmap), cales sur la tete FLAME, + complement optionnel sur FLAME.
usage (worker, venv .sharp2-worker) : sapiens_splats.py <travail.json>
travail.json : {"sapiens": sapiens_raw_0.npz (points, alpha, seg, rgb, crop_xy de la photo principale), "cam": cam_tete.npz,
                "sortie": dossier, "conformer": 0..1, "max_points": 400000, "combler": false, "albedo": png (pour combler),
                "flame_uv": flame_assets.npz (faces, uv_faces, uvs)}
Sapiens2 donne un point 3D par pixel du recadrage ; on garde la personne (detourage > 0.5), on recale chaque point le long du
rayon de son pixel dans la camera FLAME (calage_rayons.py), puis un splat par point : plat et oriente selon la surface (normale et
distance aux voisins de la grille des pixels, "orientes": true, defaut) ou rond (taille = empreinte du pixel).
combler : points tires sur la surface FLAME la ou la photo ne voit rien (dos, cotes), colores par la texture cuite.
Ecrit tete_sapiens.ply, comble_flame.ply (si combler), controle_sapiens.json."""
import sys, json, time, math
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from calage_rayons import TeteFlame, caler, ecrire_ply, focale_points

J = json.load(open(sys.argv[1], encoding='utf-8')); O = Path(J['sortie']); O.mkdir(parents=True, exist_ok=True); t = time.time()
S = np.load(J['sapiens']); C = np.load(J['cam']); K = C['K'].astype(np.float64); f = float(K[0, 0])
tete = TeteFlame(C['Xc'], C['uv'], J.get('marge', .25))
P, A, RGB, (x0, y0) = S['points'], S['alpha'], S['rgb'], S['crop_xy']
rap_rideaux = {}; fp = focale_points(P, np.isin(S['seg'], [3, 22, 24, 25]) & (A > .9)); fp = fp and fp / f      # Sapiens2 a devine sa propre focale
if J.get('net', 0):
    # (1) la pointmap Sapiens2 est calculee en ~1024 px puis agrandie en bilineaire : a chaque bord (visage/cheveux, cheveux/fond)
    # l'agrandissement fabrique des profondeurs intermediaires = une rampe. On remet chaque pixel d'un bord sur le cote le plus proche
    # (min ou max de la fenetre), comme un agrandissement au plus proche.
    from scipy import ndimage as ndi
    kf = int(J['net']) if int(J['net']) > 1 else max(3, int(math.ceil(max(A.shape) / 1024)) * 2 + 1)
    Z0 = np.where(np.isfinite(P[..., 2]) & (A > .2), P[..., 2], np.nan).astype(np.float64)
    zmn = ndi.minimum_filter(np.nan_to_num(Z0, nan=1e9), kf); zmx = ndi.maximum_filter(np.nan_to_num(Z0, nan=-1e9), kf)
    zmed = np.nanmedian(Z0); sgi = S['seg'].astype(np.int16); chg = (ndi.maximum_filter(sgi, kf) != ndi.minimum_filter(sgi, kf)) | (ndi.minimum_filter((A > .5).astype(np.uint8), kf) == 0)
    bord = np.isfinite(Z0) & chg & (zmx - zmn > float(J.get('net_saut', .006)) * zmed / .5) & (zmn < 1e8) & (zmx > -1e8)   # vrais bords seulement : changement de classe ou bord du detourage
    Zn = np.where(np.abs(Z0 - zmn) < np.abs(zmx - Z0), zmn, zmx)
    P = P.copy(); P[..., 2] = np.where(bord, Zn, P[..., 2]); rap_rideaux['net_pixels'] = int(bord.sum()); rap_rideaux['net_fenetre'] = kf
h, w = A.shape; pas = int(J['pas']) if J.get('pas') else max(1, int(math.ceil(math.sqrt((A > .5).sum() / J.get('max_points', 400000)))))
yy, xx = np.mgrid[0:h:pas, 0:w:pas]; m = (A[yy, xx] > .5) & np.isfinite(P[yy, xx, 2]) & (P[yy, xx, 2] > 0)
yy, xx = yy[m], xx[m]; u = np.stack([xx + x0 + .5 * (pas - 1), yy + y0 + .5 * (pas - 1)], 1).astype(np.float64)
c = caler(tete, u, P[yy, xx, 2].astype(np.float64), float(J.get('conformer', 0.0)), focale=fp, peau=np.isin(S['seg'][yy, xx], [3, 22, 24, 25]))
if J.get('conformer_peau_seule') and float(J.get('conformer', 0)) > 0:
    # (3) le recalage sur FLAME ne tire que la peau : cheveux et bords gardent le relief Sapiens2 (echelle et relief seulement),
    # sinon la correction du contour du visage les tire le long d'une rampe. Fondu sur ~6 px autour de la peau.
    from scipy import ndimage as ndi
    c0 = caler(tete, u, P[yy, xx, 2].astype(np.float64), 0.0, focale=fp, peau=np.isin(S['seg'][yy, xx], [3, 22, 24, 25]))
    pe = np.isin(S['seg'], [3, 24, 25]) | ~np.isin(S['seg'], [0, 4]) & (S['seg'] >= 2)
    wpe = np.clip(ndi.distance_transform_edt(~pe) / 6., 0, 1)[yy, xx]     # 0 sur la peau, 1 a 6 px et plus
    c['z'] = c['z'] * (1 - wpe) + c0['z'] * wpe; rap_rideaux['conformer_retire'] = int((wpe > .5).sum())
keep = c['dedans'] & (np.abs(c['z'] - tete.zc) < .15); z = c['z'][keep]; uk = u[keep]
if J.get('lisse', 0):
    # lissage de la profondeur sur la grille, classe par classe (convolution normalisee) : la pointmap a des marches d'une ligne
    # de pixels a l'autre, qui donnent des « dents » quand on regarde la tete par dessous ou de biais
    from scipy import ndimage as ndi
    gh, gw = (h + pas - 1) // pas, (w + pas - 1) // pas; gi, gj = yy[keep] // pas, xx[keep] // pas; cls = S['seg'][yy, xx][keep]; zl = z.copy()
    for k in np.unique(cls):
        sel = cls == k; Zg = np.zeros((gh, gw)); Wg = np.zeros((gh, gw)); Zg[gi[sel], gj[sel]] = z[sel]; Wg[gi[sel], gj[sel]] = 1
        zs = ndi.gaussian_filter(Zg, float(J['lisse'])) / np.maximum(ndi.gaussian_filter(Wg, float(J['lisse'])), 1e-6)
        zl[sel] = zs[gi[sel], gj[sel]]
    z = np.where(np.abs(zl - z) < .01, zl, z)                         # pas de lissage a travers une vraie rupture (> 1 cm)
if J.get('rampe', 0):
    # (2) points sur une rampe : la profondeur change beaucoup plus vite que ne le permet une surface (pente > rampe fois
    # l'empreinte du pixel, mesuree sur la profondeur lissee pour ne pas tomber dans le bruit) : ce sont les rideaux. Retires.
    from scipy import ndimage as ndi
    gh, gw = (h + pas - 1) // pas, (w + pas - 1) // pas; gi, gj = yy[keep] // pas, xx[keep] // pas
    Zg = np.zeros((gh, gw)); Wg = np.zeros((gh, gw)); Zg[gi, gj] = z; Wg[gi, gj] = 1
    sg_ = float(J.get('rampe_lisse', 1.5)); zs_ = ndi.gaussian_filter(Zg, sg_) / np.maximum(ndi.gaussian_filter(Wg, sg_), 1e-6)
    gy_, gx_ = np.gradient(zs_); pente = np.hypot(gx_, gy_)[gi, gj] / (z / f * pas)
    peau_ = np.isin(S['seg'][yy, xx][keep], [3, 22, 24, 25])                 # la peau a de vraies pentes (dessous du menton) : non touchee
    ra = (pente > float(J['rampe'])) & ~peau_; idk = np.nonzero(keep)[0]; keep[idk[ra]] = False; z = z[~ra]; uk = uk[~ra]
    rap_rideaux['rampe_retires'] = int(ra.sum())
X = np.stack([(uk[:, 0] - K[0, 2]) * z / f, (uk[:, 1] - K[1, 2]) * z / f, z], 1)
r = np.repeat((z / f * pas * .6)[:, None], 3, 1); quats = None; n_or = 0
if J.get('orientes', True):
    # splats plats orientes : axes = tangentes de la surface recalee (voisins sur la grille des pixels), taille = demi-distance aux
    # voisins, epaisseur 15 % ; aux bords et aux sauts de profondeur (voisin absent, d'une autre classe Sapiens2 ou a plus de 4 mm) on garde le splat rond.
    gh, gw = (h + pas - 1) // pas, (w + pas - 1) // pas; G = np.full((gh, gw, 3), np.nan); gi, gj = yy[keep] // pas, xx[keep] // pas; G[gi, gj] = X
    CG = np.full((gh, gw), 255, np.uint8); CG[gi, gj] = S['seg'][yy, xx][keep]     # classe : pas de voisin pris dans une autre classe (joue / cheveux)
    sig_mm = float(J.get('normale_mm', 0))
    if sig_mm > 0:
        # la pointmap a ~0,4 mm de bruit d'un pixel a l'autre, autant que l'ecart entre voisins : des normales prises sur les voisins
        # immediats partent dans tous les sens (51 deg en moyenne de celles de FLAME sur le sujet 2) et les surfels vus de chant font des
        # « vers » sombres et des dents. L'orientation est donc prise sur la surface lissee (gaussienne de sig_mm, classe par classe,
        # sans traverser une rupture de plus de 1 cm) ; la position des splats ne change pas.
        from scipy import ndimage as ndi
        sg_c = sig_mm / 1000 / max(float(np.median(z / f * pas)), 1e-6); Gs = G.copy()
        for k in np.unique(CG[gi, gj]):
            Wk = (CG == k) & np.isfinite(G[..., 0]); den = ndi.gaussian_filter(Wk.astype(float), sg_c)
            for ax in range(3):
                Gs[..., ax] = np.where(Wk, ndi.gaussian_filter(np.where(Wk, G[..., ax], 0), sg_c) / np.maximum(den, 1e-6), Gs[..., ax])
        trop = np.linalg.norm(Gs - G, axis=2) > .01; Gs[trop] = G[trop]; G = Gs
    def d(ax, sgn):
        Gs = np.roll(G, -sgn, ax); Dl = (Gs - G) * sgn; Dl[np.roll(CG, -sgn, ax) != CG] = np.nan
        if ax == 0: Dl[-1 if sgn > 0 else 0] = np.nan
        else: Dl[:, -1 if sgn > 0 else 0] = np.nan
        return Dl[gi, gj]
    lim = np.maximum(z / f * pas * 15, .004)[:, None]                  # saut admis : pente de la peau vue de biais ; pas les ruptures cheveux/visage
    def tang(ax):
        a_, b_ = d(ax, 1), d(ax, -1); na, nb = np.linalg.norm(a_, axis=1, keepdims=True), np.linalg.norm(b_, axis=1, keepdims=True)
        a_ = np.where(na < lim, a_, np.nan); b_ = np.where(nb < lim, b_, np.nan)
        return np.where(np.isfinite(a_) & np.isfinite(b_), (a_ + b_) / 2, np.where(np.isfinite(a_), a_, b_))     # difference centree si possible
    tu, tv = tang(1), tang(0); ok = np.isfinite(tu).all(1) & np.isfinite(tv).all(1)
    su, sv_ = np.linalg.norm(tu, axis=1), np.linalg.norm(tv, axis=1); ok &= (su > 0) & (sv_ > 0)
    e1 = tu / np.maximum(su, 1e-12)[:, None]; nrm = np.cross(tu, tv); nrm /= np.maximum(np.linalg.norm(nrm, axis=1), 1e-12)[:, None]
    e2 = np.cross(nrm, e1); Rm = np.stack([e1, e2, nrm], 2)                          # colonnes = axes (repere direct)
    from scipy.spatial.transform import Rotation
    qq = np.tile([1., 0, 0, 0], (len(X), 1)); qq[ok] = Rotation.from_matrix(Rm[ok]).as_quat()[:, [3, 0, 1, 2]]
    sc = r.copy(); sc[ok, 0] = .6 * su[ok]; sc[ok, 1] = .6 * np.abs((tv[ok] * e2[ok]).sum(1)) + .1 * sv_[ok]; sc[ok, 2] = .15 * np.minimum(sc[ok, 0], sc[ok, 1])
    cap = float(J.get('etirement_max', 1e9)) * (z / f * pas)             # surfaces vues de biais (dessous de la machoire, cou, ailes du nez) :
    if cap.size: sc[:, :2] = np.minimum(sc[:, :2], cap[:, None])       # un splat etire sur plusieurs mm fait des « dents » vu d'ailleurs ; au-dela le complement FLAME prend le relais
    r, quats, n_or = sc, qq, int(ok.sum())
vol = np.zeros(len(X), bool)
if J.get('volants', 0):
    # points « volants » : au bord d'un objet, la pointmap interpole la profondeur entre le premier plan et le fond (joue -> cheveux
    # derriere) et cree des ailettes visibles de biais. Un point dont la profondeur s'ecarte de plus de `volants` (m) de ses deux
    # voisins d'un meme cote (gauche et droite, ou haut et bas) est retire.
    gh, gw = (h + pas - 1) // pas, (w + pas - 1) // pas; Z = np.full((gh, gw), np.nan); gi, gj = yy[keep] // pas, xx[keep] // pas; Z[gi, gj] = X[:, 2]
    def ec(ax, sgn):
        e = np.abs(np.roll(Z, -sgn, ax) - Z)
        if ax == 0: e[-1 if sgn > 0 else 0] = np.inf
        else: e[:, -1 if sgn > 0 else 0] = np.inf
        return np.nan_to_num(e, nan=np.inf)[gi, gj]
    seuil = float(J.get('volants', .005))
    vol = ((ec(1, 1) > seuil) & (ec(1, -1) > seuil)) | ((ec(0, 1) > seuil) & (ec(0, -1) > seuil))
    vol &= ~(((ec(1, 1) == np.inf) & (ec(1, -1) == np.inf)) | ((ec(0, 1) == np.inf) & (ec(0, -1) == np.inf)))   # points isoles : gardes
if quats is not None and J.get('rasant', 0):
    # « rideaux » : entre le bord du menton (ou du nez, des levres) et le cou derriere, la pointmap relie les deux plans par une rampe
    # presque parallele aux rayons de la camera ; vue de dessous elle fait des dents. Splat dont la normale est presque perpendiculaire
    # au rayon (|cos| < rasant) : retire.
    w_, x_, y_, z_ = quats.T; nn = np.stack([2 * (x_ * z_ + w_ * y_), 2 * (y_ * z_ - w_ * x_), 1 - 2 * (x_ * x_ + y_ * y_)], 1)
    cosr = np.abs((nn * X).sum(1)) / np.linalg.norm(X, axis=1); ras = (cosr < float(J['rasant'])) & ok
    vol |= ras
ok_v = ~vol
ecrire_ply(O / 'tete_sapiens.ply', X[ok_v], RGB[yy, xx][keep][ok_v] / 255., np.clip(A[yy, xx][keep][ok_v], 0, .99), r[ok_v], None if quats is None else quats[ok_v])
np.save(O / 'tete_sapiens_classe.npy', S['seg'][yy, xx][keep][ok_v].astype(np.uint8))      # classe Sapiens2 de chaque splat (3 visage-cou, 4 cheveux...)
rep = dict(points=int(ok_v.sum()), volants_retires=int(vol.sum()), orientes=n_or, pas_px=pas, echelle=c['echelle'], relief_sur_flame=c['relief'], conformer=float(J.get('conformer', 0)), rideaux=rap_rideaux, **c['stats'])
if J.get('combler'):
    FA = np.load(J['flame_uv']); fc, uvf, uvs = FA['faces'].astype(int), FA['uv_faces'].astype(int), FA['uvs'].astype(np.float64)
    V = tete.Xc; T = V[fc]; ar = np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1) / 2
    n = int(J.get('points_comble', 150000)); rng = np.random.default_rng(0); fi = rng.choice(len(fc), n, p=ar / ar.sum())
    a_, b_ = rng.random(n), rng.random(n); fl = a_ + b_ > 1; a_[fl], b_[fl] = 1 - a_[fl], 1 - b_[fl]; bc = np.stack([1 - a_ - b_, a_, b_], 1)
    Q = (T[fi] * bc[:, :, None]).sum(1); UV = (uvs[uvf[fi]] * bc[:, :, None]).sum(1)
    nr = np.cross(T[fi, 1] - T[fi, 0], T[fi, 2] - T[fi, 0]); nr /= np.linalg.norm(nr, axis=1, keepdims=True) + 1e-12
    if (nr * (Q - V.mean(0))).sum(1).mean() < 0: nr = -nr
    q2 = Q @ K.T; uq = q2[:, :2] / q2[:, 2:]
    face_cam = (nr * Q).sum(1) < 0                                   # face tournee vers la camera
    zf = tete.zF(uq); vu = face_cam & np.isfinite(zf) & (Q[:, 2] - np.nan_to_num(zf, nan=-1) < .006)
    ix = np.clip(np.round(uq - [x0, y0]).astype(int), 0, [w - 1, h - 1]); dans = (uq[:, 0] >= x0) & (uq[:, 0] < x0 + w) & (uq[:, 1] >= y0) & (uq[:, 1] < y0 + h)
    vu &= dans & (A[ix[:, 1], ix[:, 0]] > .5)
    al = np.asarray(Image.open(J['albedo']).convert('RGB'), np.float64) / 255.; Ha, Wa = al.shape[:2]
    from scipy import ndimage as ndi
    cv_ = al.sum(2) > .03; _, (iy, ix_) = ndi.distance_transform_edt(~cv_, return_indices=True)   # zones vides : couleur couverte la plus proche, floutee
    flou = ndi.gaussian_filter(al[iy, ix_], (Ha / 128, Wa / 128, 0)); al = np.where(cv_[..., None], al, flou)
    col = al[np.clip(((1 - UV[:, 1]) * Ha).astype(int), 0, Ha - 1), np.clip((UV[:, 0] * Wa).astype(int), 0, Wa - 1)]
    pas_m = math.sqrt(ar.sum() / n)
    # surfels plats poses sur FLAME (normale de la face), pour que le non vu reste ferme quand on tourne la tete
    t1 = np.cross(nr, [0, 1., 0]); bad = np.linalg.norm(t1, axis=1) < .1; t1[bad] = np.cross(nr[bad], [1., 0, 0]); t1 /= np.linalg.norm(t1, axis=1, keepdims=True)
    from scipy.spatial.transform import Rotation
    qf = Rotation.from_matrix(np.stack([t1, np.cross(nr, t1), nr], 2)).as_quat()[:, [3, 0, 1, 2]]
    scf = np.tile([pas_m * .7, pas_m * .7, pas_m * .1], (n, 1))
    ecrire_ply(O / 'comble_flame.ply', Q[~vu], col[~vu], np.full((~vu).sum(), .9), scf[~vu], qf[~vu])
    rep.update(comble_points=int((~vu).sum()), comble_espacement_mm=round(pas_m * 1000, 2))
rep['secondes'] = round(time.time() - t, 1)
json.dump(rep, open(O / 'controle_sapiens.json', 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
print('OK sapiens', json.dumps(rep, ensure_ascii=False))
