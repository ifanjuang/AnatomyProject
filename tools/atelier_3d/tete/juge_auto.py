"""Meilleur reglage de forme selon les juges : pour chaque zone, essaie chaque source (notre correction, GNM, Sapiens2, Pixel3DMM) a plusieurs dosages. worker.
usage : juge_auto.py <dossier tete> [deux | face-alignment | mediapipe]   (juge.py doit avoir tourne : ses points par photo sont repris) -> JSON sur la derniere ligne
Deux juges : face-alignment (68 points) et MediaPipe. Un reglage n'est retenu que si, choisi SANS une photo, il ameliore aussi cette photo cachee (au moins deux fois sur trois), et si aucun des juges suivis ne se degrade.
Notre forme a ete calee avec MediaPipe : face-alignment est le juge independant.
Zones jugees : yeux, nez, levres, menton. Front, crane, pommettes, joues et machoire n'ont pas de points fiables : elles ne sont pas touchees."""
import sys, json, numpy as np
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import proj, F, mp, EFI, EBC, ELI
from studio_serveur import dossiers, repere
from menton import LF, LB
import zones as Z, formes
FA = {'yeux': [*range(36, 48)], 'nez': [27, 28, 29, 31, 32, 33, 34, 35], 'levres': [*range(48, 68)], 'menton': [7, 8, 9]}; GAIN, PART, TOL, ANGLE = .15, .06, .1, 45.      # gain demande : 0,15 % de l'ecart entre les yeux et 6 % de l'erreur ; au dela de 45 degres les deux juges placent mal leurs points


def charge(R_):
    R, raw, fo, _ = dossiers(R_.name); P = json.loads((raw / 'juge_points.json').read_text(encoding='utf-8')); X0 = np.load(raw / fo['principale'] / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o, R0 = repere(X0); w = formes.poids_zones((X0 - o) @ R0); L = []
    pm = {z: np.where(np.einsum('nk,nk->n', EBC, w[z][F[EFI]]) > .5)[0] for z in FA}                       # reperes MediaPipe de chaque zone
    for v in fo['vues']:
        c = raw / v / 'cam_tete.npz'
        if not c.exists(): continue
        d = np.load(c); X, K = d['Xc'].astype(np.float64), d['K'].astype(np.float64); B = repere(X)[1]
        if np.degrees(np.arctan2(abs(B[0, 2]), -B[2, 2])) > ANGLE: continue
        q = mp(raw / v); iod = np.linalg.norm(q[33] - q[263]) * .7; f = np.array(P[v]) if v in P else None
        if f is not None and abs(f[30, 0] - (f[36:48, 0].mean())) / max(np.linalg.norm(f[36:42].mean(0) - f[42:48].mean(0)), 1) > .8: f = None      # trop tournee pour les 68 points
        N = np.cross(X[F[:, 1]] - X[F[:, 0]], X[F[:, 2]] - X[F[:, 0]]); N *= np.sign((N * (X[F].mean(1) - X.mean(0))).sum()); vu = (N * -X[F].mean(1)).sum(1) > 0
        L.append(dict(v=v, X=X, K=K, B=B, iod=iod, fa=f, mp=q, vufa=vu[LF], vump=vu[EFI]))
    return R, L, pm


def ecarts(L, pm, z, D):
    """[photo, juge] : ecart moyen des points de la zone, en % de l'ecart entre les yeux ; nan si la photo ne montre pas la zone"""
    E = np.full((len(L), 2), np.nan)
    for i, d in enumerate(L):
        u = proj(d['X'] + D @ d['B'].T, d['K'])
        if d['fa'] is not None:
            k = [j for j in FA[z] if d['vufa'][j] or z == 'menton']
            if len(k) >= 3: e = np.linalg.norm((LB[k][:, :, None] * u[F[LF[k]]]).sum(1) - d['fa'][k], axis=1); E[i, 0] = np.median(e) / d['iod'] * 100
        k = pm[z][d['vump'][pm[z]]]
        if len(k) >= 3: e = np.linalg.norm(np.einsum('nk,nkd->nd', EBC[k], u[F[EFI[k]]]) - d['mp'][ELI[k]], axis=1); E[i, 1] = np.median(e) / d['iod'] * 100
    return E


if __name__ == '__main__':
    R, L, pm = charge(Path(sys.argv[1]).resolve()); J = {'face-alignment': [0], 'mediapipe': [1]}.get(sys.argv[2] if len(sys.argv) > 2 else 'deux', [0, 1]); n = np.load(R / 'studio/expressions.npz'); noms = list(n['noms']); D = n['D'].astype(np.float64); d = lambda k: D[noms.index(k)]; bilan, regl = {}, {}; total = np.zeros((5023, 3))
    for z in FA:
        C = [('calculee', 1., np.zeros((5023, 3)))]
        if f'zone {z}' in noms: C += [('calculee' if a > -1 else 'brute', 1 + a, a * d(f'zone {z}')) for a in (-1., -.75, -.5, -.25, .25, .5) if not (z == 'yeux' and a < -.5)]
        for s in formes.SOURCES:
            if formes.nom(s, z) in noms: C += [(s, a, a * d(formes.nom(s, z))) for a in (.25, .5, .75, 1.)]
        E = np.stack([ecarts(L, pm, z, total + c[2]) for c in C]); ok = np.isfinite(E[0][:, J]).any(1); E = E[:, ok]; b = dict(avant=[None if not np.isfinite(E[0][:, j]).any() else round(float(np.nanmean(E[0][:, j])), 2) for j in (0, 1)], photos=int(ok.sum()), source='calculee', dose=1.)
        if not ok.any(): b['raison'] = 'zone non vue par les juges'; b['apres'] = b['avant']; bilan[z] = b; continue
        S = np.nanmean(E[:, :, J], 2); m = S.mean(1); i = int(m.argmin()); g = []                                      # S : [reglage, photo]
        for h in range(S.shape[1]):
            r = np.delete(np.arange(S.shape[1]), h)
            if len(r): g.append(S[0, h] - S[S[:, r].mean(1).argmin(), h])
        pire = max([float(np.nanmean(E[i][:, j]) - np.nanmean(E[0][:, j])) for j in J if np.isfinite(E[0][:, j]).any()], default=0.); g = np.array(g)
        if i == 0: b['raison'] = 'déjà le meilleur'
        elif m[0] - m[i] < max(GAIN, PART * m[0]): b['raison'] = 'gain trop faible'
        elif len(g) < 2: b['raison'] = 'une seule photo : impossible à vérifier'
        elif g.mean() <= 0 or (g > 0).mean() < .66: b['raison'] = 'ne tient pas sur une photo cachée'
        elif pire > TOL: b['raison'] = 'les deux juges se contredisent'
        else:
            s, a, x = C[i]; total = total + x; b |= dict(source=s, dose=round(a, 2), raison='amélioré', cache=round(float(g.mean()), 2)); regl[f'zone {z}' if s in ('calculee', 'brute') else formes.nom(s, z)] = round(a - 1 if s in ('calculee', 'brute') else a, 2)
        j = i if b['raison'] == 'amélioré' else 0; b['apres'] = [None if not np.isfinite(E[j][:, q]).any() else round(float(np.nanmean(E[j][:, q])), 2) for q in (0, 1)]; bilan[z] = b
    s = json.dumps({'zones': bilan, 'reglages': regl, 'selon': sys.argv[2] if len(sys.argv) > 2 else 'deux'}, ensure_ascii=False); (dossiers(R.name)[1] / 'juge_auto.json').write_text(s, encoding='utf-8'); print(s)
