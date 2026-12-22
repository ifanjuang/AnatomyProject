"""Paupieres : ajuste le contour des yeux de la tete FLAME sur les reperes MediaPipe de toutes les photos a la fois. worker.
usage : paupieres.py <RAW> [reglages json : force, max_mm, rayon_mm, tenue]
Un seul deplacement, exprime dans le repere de la tete (donc commun au repos et aux expressions), lisse sur la peau autour de l'oeil ; les paupieres
glissent sur le globe (distance au centre gardee) ; le globe suit la hauteur moyenne de son contour et les sourcils suivent aussi. Une photo mal posee est
ecartee, et le dosage baisse si le recalage degraderait une des photos gardees. Reecrit RAW/<vue>/cam_tete.npz et cam_tete_repos.npz ; originaux gardes en *_avant_paupieres.npz."""
import sys, json, shutil, numpy as np
from pathlib import Path
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.spatial.transform import Rotation
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import F, idx, mp, proj, reperes, ROW, EFI, EBC
from studio_serveur import repere
OE = {'right': ([33, 246, 161, 160, 159, 158, 157, 173, 133], [7, 163, 144, 145, 153, 154, 155]), 'left': ([263, 466, 388, 387, 386, 385, 384, 398, 362], [249, 390, 373, 374, 380, 381, 382])}
SOU = [i for i in (70, 63, 105, 66, 107, 55, 65, 52, 53, 46, 300, 293, 334, 296, 336, 285, 295, 282, 283, 276) if i in ROW]; NEZ = [i for i in (1, 2, 4, 5, 6, 168, 195, 197, 98, 327) if i in ROW]
ANCRE = [i for i in (1, 2, 4, 5, 6, 168, 195, 197, 9, 8, 151, 10, 109, 338, 67, 297) if i in ROW]; FERME = .18                # ouverture / largeur : en dessous, oeil presque ferme
POLES = {'left': 4051, 'right': 4597}; IRIS = {'right': 468, 'left': 473}
REG = dict(regard=1.0, regard_max=30.0, vergence=4.0, globe_max=1.6, ouverture=1.0, force=1.0, max_mm=3.0, rayon_mm=38.0, tenue=8.0)


def aspect(L):
    """plus petite ouverture relative (hauteur / largeur) des deux yeux"""
    r = []
    for h, b in OE.values(): a, c = L[h[0]], L[h[-1]]; d = c - a; g = np.linalg.norm(d); n = np.array([-d[1], d[0]]) / g; r.append((np.ptp(np.r_[(L[h] - a) @ n, (L[b] - a) @ n])) / g)
    return float(min(r))


def residus(raw, vues, ids, suffixe=''):
    """par vue : ecart 2D (photo - tete avec l'expression), jacobienne du deplacement tete -> pixels, echelle"""
    S = []
    for v in vues:
        f = raw / v / f'cam_tete{suffixe}.npz'
        if not f.exists() or not (raw / v / 'mp.json').exists(): continue
        d = np.load(f); X, K = d['Xc'].astype(np.float64), d['K'].astype(np.float64); L = mp(raw / v); P3 = reperes(X, ids); q = proj(P3, K); D = np.linalg.norm(L[263] - L[33]); o0, R0 = repere(X)
        J = np.stack([[[K[0, 0] / p[2], 0, -K[0, 0] * p[0] / p[2] ** 2], [0, K[1, 1] / p[2], -K[1, 1] * p[1] / p[2] ** 2]] for p in P3]) @ R0      # deplacement dans le repere tete -> pixels
        S.append(dict(asp=aspect(L), v=v, e=L[ids] - q, J=J, D=D, face=max(0., -R0[2, 2]), nez=float(np.linalg.norm((L[NEZ] - proj(reperes(X, NEZ), K)).mean(0)) / D)))
    return S


def resoudre(raw, vues, principale, R):
    ids = [i for h, b in OE.values() for i in h + b] + SOU; suf = '_avant_paupieres' if (raw / principale / 'cam_tete_avant_paupieres.npz').exists() else ''; S = residus(raw, vues, ids, suf); d3 = np.zeros((len(ids), 3))
    ey = lambda e, s: float(np.linalg.norm(e[:32], axis=1).mean() / s['D']); med = np.median([ey(s['e'], s) for s in S])
    bon = [s for s in S if s['v'] == principale or (ey(s['e'], s) < 1.5 * med and s['nez'] < .06 and s['asp'] > FERME)]      # vue mal posee ou yeux presque fermes : ecartee ; la photo principale est toujours gardee
    for k in range(len(ids)):
        w = np.array([(2. if s['v'] == principale else 1.) * (.15 + s['face']) ** 2 for s in bon]); r = np.ones(len(bon)); x = np.zeros(3)
        for _ in range(12):                                        # moindres carres robustes, profondeur retenue
            A = np.diag([.5, .5, 60.]); b = np.zeros(3)
            for s, w_, r_ in zip(bon, w, r): J = s['J'][k] / s['D'] / .01; A += w_ * r_ * J.T @ J * 1e-4; b += w_ * r_ * J.T @ (s['e'][k] / s['D'] / .01) * 1e-4
            x = np.linalg.solve(A, b); e = np.array([np.linalg.norm(s['e'][k] - s['J'][k] @ x) / s['D'] for s in bon]); r = 1 / np.maximum(e / .008, 1)
        d3[k] = x
    n = np.linalg.norm(d3, axis=1, keepdims=True); d3 = d3 * R['force'] * np.minimum(1, R['max_mm'] / 1000 / np.maximum(n, 1e-9))
    # dosage : le plus fort qui ameliore l'ensemble sans degrader nettement une photo gardee
    note = lambda f: (lambda q: np.average(q, weights=[2. if s['v'] == principale else 1. for s in bon]) + 2 * max(0., max(b - a for a, b in zip([ey(s['e'], s) for s in bon], q)) - .002))([ey(s['e'] - np.einsum('kij,kj->ki', s['J'], d3 * f), s) for s in bon])
    f = min(np.linspace(0, 1, 11), key=note); return ids, d3 * f, [s['v'] for s in bon], S, float(f)


def globes(ids, d3):
    return {s: np.array([1., 1., 0.]) * np.mean([d3[ids.index(i)] for i in h + b], 0) for s, (h, b) in OE.items()}


def ouvrir(Xe, Xr, ids, d3):
    """cible au repos : les paupieres prennent la place qu'elles ont avec l'expression de la photo (deja recalee). Tetes alignees sur les globes, le nez et le front"""
    g = [idx(f'{s}_eyeball') for s in ('left', 'right')]; an = lambda X: np.concatenate([np.repeat([X[i].mean(0) for i in g], 6, 0), reperes(X, ANCRE)]); A, B = an(Xe), an(Xr); a, b = A.mean(0), B.mean(0)
    U, _, Vt = np.linalg.svd((A - a).T @ (B - b)); R = (U @ np.diag([1, 1, np.linalg.det(U @ Vt)]) @ Vt).T; o0, R0 = repere(Xr); d = d3.copy(); d[:32] = (((reperes(Xe, ids[:32]) - a) @ R.T + b) - reperes(Xr, ids[:32])) @ R0; return d


def viser(X, K, L, R):
    """rotation de chaque globe (repere tete) pour que le centre de l'iris tombe sur celui de la photo"""
    o0, R0 = repere(X); out = {}
    for s in POLES:
        c = X[idx(f'{s}_eyeball')].mean(0); p = X[POLES[s]] - c; rg = np.linalg.norm(p); ray = np.linalg.inv(K) @ np.r_[L[IRIS[s]], 1.]; ray /= np.linalg.norm(ray); b = ray @ c; disc = b * b - c @ c + rg * rg
        if disc <= 0: continue
        a, q = p / rg @ R0, (ray * (b - np.sqrt(disc)) - c) / rg @ R0; v = np.cross(a, q); an = np.arctan2(np.linalg.norm(v), a @ q); v = v / max(np.linalg.norm(v), 1e-9) * min(an, np.radians(R['regard_max'])) * R['regard']; out[s] = Rotation.from_rotvec(v)
    return out


def centrer(X, K, L, R):
    """les deux yeux regardent presque dans la meme direction : ce qui depasse vient d'un globe mal centre. Retour : petit deplacement de chaque globe (repere tete, m)"""
    o0, R0 = repere(X); rot = viser(X, K, L, {**R, 'regard_max': 60., 'regard': 1.}); out = {s: np.zeros(3) for s in POLES}
    if len(rot) < 2: return out
    d, rg = {}, {}
    for s, q in rot.items(): c = X[idx(f'{s}_eyeball')].mean(0); a = (X[POLES[s]] - c) @ R0; rg[s] = np.linalg.norm(a); d[s] = q.apply(a / rg[s])
    m = d['left'] + d['right']; m /= np.linalg.norm(m)
    for s in d:
        an = np.degrees(np.arccos(np.clip(d[s] @ m, -1, 1))); t = min(1, R['vergence'] / 2 / max(an, 1e-6)); v = m + t * (d[s] - m); v /= np.linalg.norm(v); e = rg[s] * (d[s] - v) * [1, 1, 0]; out[s] = e * min(1, R['globe_max'] / 1000 / max(np.linalg.norm(e), 1e-9))
    return out


def tourner(X, rot):
    o0, R0 = repere(X); X = X.astype(np.float64).copy()
    for s, q in rot.items(): g = idx(f'{s}_eyeball'); c = X[g].mean(0); X[g] = q.apply((X[g] - c) @ R0) @ R0.T + c
    return X.astype(np.float32)


def champ(V, ids, d3, R):
    """deplacement lisse de la peau (repere tete)"""
    n = len(V); glob = np.zeros(n, bool); c = {}
    for s in ('left', 'right'): glob[idx(f'{s}_eyeball')] = True; c[s] = V[idx(f'{s}_eyeball')].mean(0)
    dist = np.minimum(*[np.linalg.norm(V - c[s], axis=1) for s in c]); libre = (dist < R['rayon_mm'] / 1000) & ~glob; m = np.where(libre)[0]; pos = np.full(n, -1); pos[m] = np.arange(len(m))
    e = np.unique(np.sort(np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]), 1), axis=0); e = e[~glob[e].any(1)]; W = sparse.coo_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), shape=(n, n)).tocsr(); deg = np.asarray(W.sum(1)).ravel()
    L = (sparse.eye(n) - sparse.diags(1 / np.maximum(deg, 1)) @ W).tocsr(); L2 = L[:, m]; r = [ROW[i] for i in ids]; B = sparse.coo_matrix((EBC[r].ravel(), (np.repeat(np.arange(len(r)), 3), F[EFI[r]].ravel())), shape=(len(r), n)).tocsr()[:, m]
    A = (L2.T @ L2 + R["tenue"] * B.T @ B + 1e-6 * sparse.eye(len(m))).tocsc(); lu = splu(A); D = np.zeros((n, 3)); D[m] = np.stack([lu.solve(R["tenue"] * (B.T @ d3[:, j])) for j in range(3)], 1); return D, c, dist


def applique(X, D, R, dg):
    o0, R0 = repere(X); V = (X - o0) @ R0; N = V + D
    for s in ('left', 'right'):                                     # glisse sur le globe : meme distance au centre, pleinement pres de l'oeil, puis de moins en moins
        c = V[idx(f'{s}_eyeball')].mean(0); c2 = c + dg[s]; a, b = np.linalg.norm(V - c, axis=1), np.linalg.norm(N - c2, axis=1); t = np.clip((.020 - a) / .005, 0, 1)[:, None]; N = c2 + (N - c2) * (1 + t * (a / np.maximum(b, 1e-9) - 1)[:, None])
    for s in dg: g = idx(f'{s}_eyeball'); N[g] = V[g] + dg[s]
    return (N @ R0.T + o0).astype(np.float32)


if __name__ == '__main__':
    raw = Path(sys.argv[1]); R = {**REG, **(json.loads(sys.argv[2]) if len(sys.argv) > 2 else {})}; fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); vues, pr = fo['vues'], fo['principale']; vues = [v for v in vues if (raw / v / 'cam_tete.npz').exists()]
    ids, d3, bon, S, dosage = resoudre(raw, vues, pr, R); f0 = lambda v, n: raw / v / f'{n}_avant_paupieres.npz'; g = f0(pr, 'cam_tete_repos'); X = np.load(g if g.exists() else raw / pr / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o0, R0 = repere(X); D, c, dist = champ((X - o0) @ R0, ids, d3, R); gl = globes(ids, d3)
    asp = {s['v']: s['asp'] for s in S}; src = next((v for v in [pr] + [v for v in bon if v != pr] if asp.get(v, 0) > FERME), None) if R['ouverture'] > 0 else None; Dr, rot, gr, de = D, {}, gl, {}          # photo qui donne l'ouverture au repos ; aucune si les yeux sont fermes partout
    if src:
        g = f0(src, 'cam_tete'); Xe = applique(np.load(g if g.exists() else raw / src / 'cam_tete.npz')['Xc'].astype(np.float64), D, R, gl).astype(np.float64); d3r = d3 + R['ouverture'] * (ouvrir(Xe, X, ids, d3) - d3); Dr = champ((X - o0) @ R0, ids, d3r, R)[0]; q = f0(src, 'cam_tete_repos'); z = np.load(q if q.exists() else raw / src / 'cam_tete_repos.npz'); Xs, K = z['Xc'].astype(np.float64), z['K'].astype(np.float64); L = mp(raw / src); Rs = repere(Xs)[1]
        gr = gl; de = centrer(applique(Xs, Dr, R, gl).astype(np.float64), K, L, R) if len(L) >= 478 else {}; gr = {s: gl[s] + de.get(s, 0) for s in gl}
        for _ in range(4):                                          # le champ est lisse : reste a rattraper sur la photo elle-meme, dans le plan de l'image
            Xn = applique(Xs, Dr, R, gr).astype(np.float64); P3 = reperes(Xn, ids[:32]); e = (L[ids[:32]] - proj(P3, K)) * P3[:, 2:] / K[0, 0]; d3r[:32] += .7 * R['ouverture'] * np.c_[e, np.zeros(32)] @ Rs; Dr = champ((X - o0) @ R0, ids, d3r, R)[0]
        rot = viser(applique(Xs, Dr, R, gr).astype(np.float64), K, L, R) if len(L) >= 478 else {}
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            p, q = raw / v / f'{n}.npz', f0(v, n)
            if not q.exists(): shutil.copy2(p, q)
            z = dict(np.load(q)); z['Xc'] = applique(z['Xc'].astype(np.float64), *((Dr, R, gr) if n == 'cam_tete_repos' else (D, R, gl))); z['Xc'] = tourner(z['Xc'], rot) if n == 'cam_tete_repos' else z['Xc']; z['uv'] = proj(z['Xc'].astype(np.float64), z['K'].astype(np.float64)).astype(np.float32); np.savez(p, **z)
    ap = residus(raw, vues, ids); k = lambda s: round(float(100 * np.mean(np.linalg.norm(s['e'][:32], axis=1)) / s['D']), 2); rp = dict(ouverture_prise_sur=src, globe_repos_mm={s: (1000 * x).round(2).tolist() for s, x in de.items()}, regard_deg={s: round(float(np.degrees(q.magnitude())), 1) for s, q in rot.items()}, vues_utilisees=bon, dosage=dosage, globe_mm={s: (1000 * x).round(2).tolist() for s, x in globes(ids, d3).items()}, deplacement_mm_median=round(float(1000 * np.median(np.linalg.norm(d3, axis=1))), 2), deplacement_mm_max=round(float(1000 * np.linalg.norm(d3, axis=1).max()), 2), ecart_pct={s['v']: [k(s), k(t)] for s, t in zip(S, ap)})
    (raw / 'paupieres.json').write_text(json.dumps(rp, indent=1)); print('OK paupieres', json.dumps(rp))
