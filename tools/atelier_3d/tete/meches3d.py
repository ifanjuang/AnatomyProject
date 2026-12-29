"""Meches SAFE-Hair posees sur la tete : repere du studio, racines sur le crane, sorties studio (.glb) et Unreal (.abc). worker.
usage : meches3d.py <dossier tete> <meches.npz de SAFE-Hair> [reglages json]
1. la tete modele (mm) est amenee sur la tete FLAME par les reperes du visage (rotation, translation, echelle par axe) ;
2. chaque racine glisse sur notre crane, le deplacement s'eteint le long de la meche ; ce qui entre dans la tete est repousse dehors.
Ecrit <tete>/cheveux/meches.npz, meches.glb (lignes avec tangentes) et cheveux.abc (cm, Unreal : x cote gauche du sujet, y avant, z haut, comme l'import glTF)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC, moteur; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, json, struct, numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, F, reperes, ROW
from studio_serveur import repere, dossiers, chemin_photo
import coiffure
REG = dict(fondu_mm=60., racine_mm=15., marge_mm=1.2, enfonce_mm=.6, points=40, finesse_studio=1)
STABLE = {33, 133, 160, 159, 158, 144, 145, 153, 362, 263, 387, 386, 385, 373, 374, 380, 70, 63, 105, 66, 107, 336, 296, 334, 293, 300, 1, 2, 4, 5, 6, 168, 197, 195, 98, 327, 129, 358}      # yeux, sourcils, nez : la bouche bouge, le contour est mal vu sur la tete modele
LM = Path((moteur('SAFE-Hair') + '/code/SAFE-Hair/assets/usc_template_landmarks.npz'))


def adapter(A, B):
    """B ~ (A * s) R + t, echelle par axe bornee"""
    s = np.ones(3)
    for _ in range(40):
        a = A * s; k = np.sqrt(((B - B.mean(0)) ** 2).sum() / ((a - a.mean(0)) ** 2).sum()); s = s * k; a = A * s; U, _, Vt = np.linalg.svd((a - a.mean(0)).T @ (B - B.mean(0))); R = U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt
        q = (B - B.mean(0)) @ R.T; c = A - A.mean(0); s = (c * q).sum(0) / (c * c).sum(0); m = np.exp(np.log(s).mean()); s = np.clip(s, .97 * m, 1.03 * m)
    return s, R, B.mean(0) - (A * s).mean(0) @ R


def devant_visage(P, lm, npz):
    """meches gardees : on ecarte celles qui passent devant le front ou le visage la ou la photo montre de la peau (frange inventee)"""
    b = str(npz)[:-4]; mf = Path(b + '_masque.png')
    if not mf.exists(): return np.ones(len(P), bool)
    import cv2
    m = cv2.dilate(cv2.imread(str(mf), 0), np.ones((5, 5), np.uint8)) > 127; cam = json.load(open(b + '_camera.json')); q = P @ np.array(cam['R']).T + cam['t']; q = q @ np.array(cam['K']).T; k = m.shape[0] / cam['size']
    x = (q[..., 0] / q[..., 2] * k).astype(int); y = (q[..., 1] / q[..., 2] * k).astype(int); ok = (x >= 0) & (y >= 0) & (x < m.shape[1]) & (y < m.shape[0]); peau = np.zeros(ok.shape, bool); peau[ok] = ~m[y[ok], x[ok]]
    yeux = lm[[33, 263]].mean(0); zone = (P[..., 2] > yeux[2] - 12) & (abs(P[..., 0] - yeux[0]) < 62) & (P[..., 1] > lm[152][1]); return (peau & zone).sum(1) < 4


def contour(P, V, cam, photo, npz):
    """cale le contour des meches sur celui des cheveux de la photo : autour du crane, par direction, l'exterieur de la coiffure est ecarte ou resserre ; le pres du crane bouge peu.
    Le modele rend une coiffure sur SA tete ; sur la notre elle sort trop haute ou trop etroite. Rend P et l'ecart de contour avant (en % du rayon, haut et cotes)"""
    import cv2
    b = str(npz)[:-4]; mf = Path(b + '_masque.png')
    if not mf.exists(): return P, None
    a = cv2.imread(b + '_input.png', 0); im = cv2.imread(str(photo), 0); k = min(1., 1400 / max(im.shape)); im = cv2.resize(im, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); si = cv2.SIFT_create(4000); ka, da = si.detectAndCompute(a, None); kb, db = si.detectAndCompute(im, None)
    mm = [m for m, n in cv2.BFMatcher().knnMatch(da, db, k=2) if m.distance < .75 * n.distance]
    if len(mm) < 12: return P, None
    M, ins = cv2.estimateAffinePartial2D(np.float32([ka[m.queryIdx].pt for m in mm]), np.float32([kb[m.trainIdx].pt for m in mm]), ransacReprojThreshold=3)
    if M is None or ins.sum() < 10: return P, None
    m0 = cv2.imread(str(mf), 0); m0 = cv2.resize(m0, a.shape[::-1], interpolation=cv2.INTER_LINEAR); H, W = im.shape; pad = 40; M[:, 2] += pad; m = cv2.warpAffine(m0, M, (W + 2 * pad, H + 2 * pad)) > 127
    o0, R0, K = cam; proj = lambda Y: (lambda q: q[..., :2] / q[..., 2:] * k + pad)((Y @ R0.T + o0) @ K.T)
    c3 = np.r_[0, V[idx('scalp')][:, 1].max() * .45, V[idx('scalp')][:, 2].mean()]; c = proj(c3[None])[0]; up = proj((c3 + [0, .05, 0])[None])[0] - c; u0 = np.arctan2(up[0], -up[1]); u = proj(V[None])[0][idx('scalp')]
    bins = np.radians(np.arange(-116, 117, 8)); pas = np.radians(5)
    def rayons(q, pc):
        d = q - c; r = np.hypot(*d.T); t = np.angle(np.exp(1j * (np.arctan2(d[:, 0], -d[:, 1]) - u0))); return np.array([np.percentile(r[abs(t - x) < pas], pc) if (abs(t - x) < pas).sum() > 5 else np.nan for x in bins])
    q = proj(P); ys, xs = np.nonzero(m); rm = rayons(np.c_[xs, ys].astype(float), 99.5); rh = rayons(q.reshape(-1, 2), 98.5); rs = rayons(u, 100)
    e = c + rm[:, None] * np.c_[np.sin(bins + u0), -np.cos(bins + u0)]; bord = (e < pad + 6).any(1) | (e[:, 0] > W + pad - 6) | (e[:, 1] > H + pad - 6)      # la photo coupe les cheveux : pas de contour a suivre
    rho = np.maximum(rm, np.nan_to_num(rs) * 1.03) / rh; ok = np.isfinite(rho) & ~bord & (rm > np.nan_to_num(rs) * .9)
    if ok.sum() < 5: return P, None
    rho = np.exp(np.interp(bins, bins[ok], np.log(np.clip(rho[ok], .8, 1.35))))
    for _ in range(2): rho = np.convolve(np.pad(rho, 1, 'edge'), [.25, .5, .25], 'valid')
    d = q - c; r = np.hypot(d[..., 0], d[..., 1]); t = np.angle(np.exp(1j * (np.arctan2(d[..., 0], -d[..., 1]) - u0))); bi = np.r_[-np.pi, bins, np.pi]; f = np.interp(t, bi, np.r_[1, rho, 1]); rr = np.interp(t, bins, np.nan_to_num(rh, nan=np.nanmedian(rh))); w = np.clip((r / rr - .35) / .6, 0, 1); f = 1 + (f - 1) * w * w * (3 - 2 * w)
    Y = P @ R0.T + o0; z = Y[..., 2:]; Y = Y.copy(); Y[..., :2] += (d * (f - 1)[..., None]) * z / k / np.array([K[0, 0], K[1, 1]]); hz = abs(bins) < .4
    return (Y - o0) @ R0, dict(haut_pct=round(float(100 * (rh / rm - 1)[hz & ok].mean()), 1) if (hz & ok).any() else None, cotes_pct=round(float(100 * (rh / rm - 1)[~hz & ok].mean()), 1) if (~hz & ok).any() else None, directions=int(ok.sum()))


def replanter(P, S, enfonce, fondu):
    """racines ramenees sur la peau la plus proche, juste dessous ; le deplacement s'eteint le long de la meche, les pointes restent (m). A passer apres contour(), qui les decolle. Rend P et le deplacement"""
    q = P[:, 0]; k = min(3, len(S)); _d, j = cKDTree(S).query(q, k=k, workers=-1); p = S[j].reshape(len(q), k, 3).mean(1); c = S.mean(0); n = p - c; n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9; v = p - n * enfonce - q
    ab = np.c_[np.zeros(len(P)), np.linalg.norm(np.diff(P, axis=1), axis=-1).cumsum(1)]; return P + v[:, None] * np.exp(-(ab / fondu) ** 2)[..., None], np.linalg.norm(v, axis=1)


def teinte_photo(P, C, cam, photo, npz):
    """cale la couleur des meches sur les cheveux de la photo : le modele la rend trop claire ou trop rouge. Un gain par canal, le long de la hauteur dans l'image (racines et pointes gardent leur ecart).
    cible = mediane des pixels de cheveux (loin des bords) ; source = mediane des meches visibles au meme endroit, avec l'eclairement moyen du rendu. Rend C et les gains"""
    import cv2
    b = str(Path(npz).with_name('photo')); mf = Path(b + '_masque.png')
    if not mf.exists(): return C, None
    a = cv2.imread(b + '_input.png', 0); co = cv2.imread(str(photo)); k = min(1., 1400 / max(co.shape)); co = cv2.resize(co, None, fx=k, fy=k, interpolation=cv2.INTER_AREA); im = cv2.cvtColor(co, cv2.COLOR_BGR2GRAY); si = cv2.SIFT_create(4000); ka, da = si.detectAndCompute(a, None); kb, db = si.detectAndCompute(im, None)
    mm = [m for m, n in cv2.BFMatcher().knnMatch(da, db, k=2) if m.distance < .75 * n.distance]
    if len(mm) < 12: return C, None
    M, ins = cv2.estimateAffinePartial2D(np.float32([ka[m.queryIdx].pt for m in mm]), np.float32([kb[m.trainIdx].pt for m in mm]), ransacReprojThreshold=3)
    if M is None or ins.sum() < 10: return C, None
    H, W = im.shape; m = cv2.warpAffine(cv2.resize(cv2.imread(str(mf), 0), a.shape[::-1]), M, (W, H)); r = max(2, int(.004 * max(H, W))); m = cv2.erode(m, np.ones((2 * r + 1,) * 2, np.uint8)) > 200
    x = co[..., ::-1] / 255.; lin = np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
    o0, R0, K = cam; Y = P @ R0.T + o0; q = Y @ K.T; u = (q[..., 0] / q[..., 2] * k).astype(int).ravel(); v = (q[..., 1] / q[..., 2] * k).astype(int).ravel(); z = Y[..., 2].ravel(); ok = (u >= 0) & (v >= 0) & (u < W) & (v < H); i = np.nonzero(ok)[0]; i = i[m[v[i], u[i]]]
    g = max(4, W // 150); cle = (v[i] // g) * 10000 + u[i] // g; o = np.lexsort((z[i], cle)); i, cle = i[o], cle[o]; pr = np.r_[True, cle[1:] != cle[:-1]]; zm = z[i][pr][np.cumsum(pr) - 1]; i = i[z[i] < zm + .008]      # meches de devant seulement
    if len(i) < 500: return C, None
    F0 = C.reshape(-1, 3)[i]; h = v[i].astype(float); yy, _x = np.nonzero(m); T = lin[m]; bo = np.percentile(h, [0, 33, 66, 100]); ce, ga = [], []; ECL = 1.25      # eclairement moyen du rendu sur une meche (studio.html)
    for lo, hi in zip(bo[:-1], bo[1:]):
        f, t = (h >= lo) & (h <= hi), (yy >= lo) & (yy <= hi)
        if f.sum() > 150 and t.sum() > 150: ce.append((lo + hi) / 2); ga.append(np.log(np.clip((np.median(T[t], 0) + .001) / (ECL * np.median(F0[f], 0) + .001), .25, 2.5)))
    if not ce: return C, None
    hv = (q[..., 1] / q[..., 2] * k).ravel(); G = np.exp(np.stack([np.interp(hv, ce, np.array(ga)[:, c]) for c in range(3)], -1)); return np.clip(C.reshape(-1, 3) * G, 0, 1).reshape(C.shape).astype(np.float32), np.round(np.exp(ga), 2).tolist()


def surface(V):
    """echantillons denses de la tete (sans yeux, cou, oreilles) et leurs normales"""
    hors = np.zeros(len(V), bool)
    for k in ('left_eyeball', 'right_eyeball', 'neck', 'boundary', 'left_ear', 'right_ear'): hors[idx(k)] = True
    f = F[~hors[F].any(1)]; a, b, c = V[f[:, 0]], V[f[:, 1]], V[f[:, 2]]; ar = np.linalg.norm(np.cross(b - a, c - a), axis=1); g = np.random.default_rng(0); i = g.choice(len(f), 300000, p=ar / ar.sum()); u, v = g.random((2, len(i))); k = u + v > 1; u[k], v[k] = 1 - u[k], 1 - v[k]
    return a[i] + u[:, None] * (b - a)[i] + v[:, None] * (c - a)[i], f, i


def glb(chemin, P, C):
    n, t = P.shape[:2]; pos = P.reshape(-1, 3).astype('<f4'); tg = np.gradient(P, axis=1); tg = (tg / (np.linalg.norm(tg, axis=-1, keepdims=True) + 1e-9)).reshape(-1, 3).astype('<f4'); co = (np.clip(C, 0, 1).reshape(-1, 3) * 65535).round().astype('<u2'); co = np.c_[co, np.full(len(co), 65535, '<u2')].astype('<u2')
    k = np.arange(n * t).reshape(n, t); ix = np.stack([k[:, :-1], k[:, 1:]], -1).reshape(-1).astype('<u4'); bl = [pos.tobytes(), tg.tobytes(), co.tobytes(), ix.tobytes()]; of = np.cumsum([0] + [len(b) for b in bl])
    j = dict(asset=dict(version='2.0', generator='meches3d.py'), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, name='meches')], meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, NORMAL=1, COLOR_0=2), indices=3, mode=1, material=0)])], materials=[dict(name='cheveux', pbrMetallicRoughness=dict(metallicFactor=0, roughnessFactor=.5))],
             buffers=[dict(byteLength=int(of[-1]))], bufferViews=[dict(buffer=0, byteOffset=int(of[i]), byteLength=len(b)) for i, b in enumerate(bl)],
             accessors=[dict(bufferView=0, componentType=5126, count=len(pos), type='VEC3', min=pos.min(0).tolist(), max=pos.max(0).tolist()), dict(bufferView=1, componentType=5126, count=len(pos), type='VEC3'), dict(bufferView=2, componentType=5123, normalized=True, count=len(pos), type='VEC4'), dict(bufferView=3, componentType=5125, count=len(ix), type='SCALAR')])
    q = json.dumps(j).encode(); q += b' ' * (-len(q) % 4)
    with open(chemin, 'wb') as f: f.write(struct.pack('<III', 0x46546C67, 2, 28 + len(q) + int(of[-1]))); f.write(struct.pack('<II', len(q), 0x4E4F534A) + q + struct.pack('<II', int(of[-1]), 0x004E4942)); [f.write(b) for b in bl]


if __name__ == '__main__':
    R_, npz = Path(sys.argv[1]), Path(sys.argv[2]); REG.update(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}); O = R_ / 'cheveux'; O.mkdir(exist_ok=True)
    B = next(R_.glob('travail/9F-bake-uv-*')); pr = json.load(open(B / 'forme.json', encoding='utf-8'))['principale']; jv = npz.parent / 'photo.json'; pr = (json.loads(jv.read_text()) if jv.exists() else {}).get('vue', pr) if isinstance(json.loads(jv.read_text()) if jv.exists() else {}, dict) else pr; dc = np.load(B / pr / 'cam_tete_repos.npz'); X = dc['Xc'].astype(np.float64); Kc = dc['K'].astype(np.float64); o0, R0 = repere(X); V = (X - o0) @ R0
    L = np.load(LM); ids = [i for i in ROW if L['ok'][i] and i in STABLE]; s, Q, t = adapter(L['lm3d'][ids].astype(np.float64), reperes(V, ids)); A = L['lm3d'][ids] * s @ Q + t; ec = 1000 * np.linalg.norm(A - reperes(V, ids), axis=1)
    d = np.load(npz, allow_pickle=True); P = d['points'].astype(np.float64); C = d['colors'].astype(np.float32) if 'colors' in d.files else np.broadcast_to(np.float32([.05, .03, .02]), P.shape)
    ga = devant_visage(P, L['lm3d'], npz); vieux = np.cumsum(ga) - 1; G = d['guide_strand_index']; G = vieux[G[ga[G]]]; P, C = P[ga], C[ga]; P = P * s @ Q + t
    n, m = P.shape[0], int(REG['points']); u = np.linspace(0, P.shape[1] - 1, m); i0 = np.minimum(u.astype(int), P.shape[1] - 2); a = (u - i0)[None, :, None]; P = P[:, i0] * (1 - a) + P[:, i0 + 1] * a; C = C[:, i0] * (1 - a) + C[:, i0 + 1] * a
    S, f, tri = surface(V); c = np.r_[0, V[idx('scalp')].mean(0)[1:]] + [0, -.01, 0]; D = S - c; r = np.linalg.norm(D, axis=1); K = cKDTree(D / r[:, None])
    def rayon(p):
        """rayon de la tete dans la direction de p : le plus exterieur des voisins ; 0 si aucune surface dans cette direction (cou, oreilles)"""
        q = p - c; l = np.linalg.norm(q, axis=-1); dd, jj = K.query(q / l[..., None], k=4, workers=-1); return np.where(dd[..., 0] < .03, r[jj].max(-1), 0.), l, q / l[..., None], jj[..., 0]
    h, l, dr, jr = rayon(P[:, 0]); v = np.where(h > 0, h - REG['enfonce_mm'] / 1000 - l, 0.)[:, None] * dr; seg = np.linalg.norm(np.diff(P, axis=1), axis=-1); ab = np.c_[np.zeros(n), seg.cumsum(1)]; P = P + v[:, None] * np.exp(-(ab / (REG['fondu_mm'] / 1000)) ** 2)[..., None]
    photo = chemin_photo(dossiers(R_.name)[3], pr, R_.name); P, avant = contour(P, V, (o0, R0, Kc), photo, npz); P, rec = replanter(P, S, REG['enfonce_mm'] / 1000, REG['racine_mm'] / 1000); _r, apres = contour(P, V, (o0, R0, Kc), photo, npz)
    C, gains = teinte_photo(P, C, (o0, R0, Kc), photo, npz)
    for _ in range(2):
        h2, l2, d2, _j = rayon(P); mg = np.minimum(REG['marge_mm'] / 1000, ab * .3); dedans = (h2 > 0) & (l2 < h2 + mg) & (ab > .002); po = np.where(dedans, h2 + mg - l2, 0.)
        P = P + po[..., None] * d2
    A_ = np.load((RAC + '/Face3D/RealDenseFace/weights/flame/flame_assets.npz')); uvs = np.zeros((5023, 2)); uvs[A_['faces'].reshape(-1)] = A_['uvs'][A_['uv_faces']].reshape(-1, 2); ruv = uvs[cKDTree(V).query(P[:, 0])[1]]
    np.savez_compressed(O / 'meches.npz', points=P.astype(np.float32), couleurs=C.astype(np.float16), guides=G, uv=ruv.astype(np.float32)); glb(O / 'meches.glb', P, C); coiffure.exporte(R_)      # .abc avec les reglages de l'onglet Cheveux
    rp = dict(teinte=gains, contour_avant=avant, contour_apres=apres, meches=n, ecartees_devant_visage=int((~ga).sum()), points=m, guides=int(len(G)), calage_mm_median=round(float(np.median(ec)), 1), echelle=(s * 1000).round(3).tolist(), racines_deplacees_mm=[round(float(x), 1) for x in np.percentile(1000 * np.linalg.norm(v, axis=1), [50, 95])], racines_replantees_mm=[round(float(x), 1) for x in np.percentile(1000 * rec, [50, 95])], repousses_pct=round(float(100 * dedans.mean()), 1), couleur=np.median(C.reshape(-1, 3), 0).round(3).tolist(), longueur_cm=[round(float(x), 1) for x in np.percentile(100 * ab[:, -1], [10, 50, 90])])
    (O / 'meches.json').write_text(json.dumps(rp, indent=1)); print('OK meches', R_.name, json.dumps(rp))
