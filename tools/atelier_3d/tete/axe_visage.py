"""Axe du visage, pivot des deformations : vertical = menton -> front, horizontal = ligne des pupilles, centre = milieu des pupilles.
usage : axe_visage.py <nuage.splat>        splats : rendus de plusieurs cotes, reperes MediaPipe, points remis en 3D par la profondeur
        axe_visage.py <dossier de la tete>  maillage : points connus du modele, rien a detecter
Ecrit une ligne JSON, dans le repere du fichier affiche."""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
T = Path(__file__).parent; sys.path.insert(0, str(T))
GAUCHE, DROITE, FRONT, MENTON, NEZ = 473, 468, 10, 152, 1; N = 900                       # gauche, droite : celles de la personne


def cadre(g, d, front, menton):
    """axes directs : y suit menton -> front, x les pupilles, remis d'equerre sur y ; haut : du menton au front"""
    g, d, front, menton = (np.asarray(p, np.float64) for p in (g, d, front, menton)); u = lambda v: v / np.linalg.norm(v)
    y = u(front - menton); x = g - d; x = u(x - y * (x @ y)); c = (g + d) / 2
    return {'centre': c.tolist(), 'x': x.tolist(), 'y': y.tolist(), 'z': np.cross(x, y).tolist(), 'hauteur': float(np.linalg.norm(front - menton)), 'pupilles': [d.tolist(), g.tolist()], 'front': front.tolist(), 'menton': menton.tolist()}


def de_tete(R):
    """tete GNM ou Pixel3DMM : la forme calee est gardee avec les points FLAME"""
    import calage_rayons as cr; from fix_tete import brut, principale
    raw = brut(R); X = np.load(raw / principale(raw) / 'cam_tete_repos.npz')['Xc'].astype(np.float64); o, R0 = cr.repere(X); V = (X - o) @ R0; m = lambda k: np.asarray(cr._MK[k]).astype(int)
    oeil = lambda k: (lambda P: P[P[:, 2] >= np.quantile(P[:, 2], .97)].mean(0))(V[m(k)])
    def milieu(P, haut): P = P[np.abs(P[:, 0]) < .004]; return P[P[:, 1].argmax() if haut else P[:, 1].argmin()]
    return cadre(oeil('left_eyeball'), oeil('right_eyeball'), milieu(V[m('forehead')], True), milieu(V[np.setdiff1d(m('face'), m('neck'))], False))


def lit_splat(f):
    r = np.fromfile(f, [('p', '<f4', 3), ('s', '<f4', 3), ('c', 'u1', 4), ('q', 'u1', 4)]); q = (r['q'].astype(np.float64) - 128) / 128
    return {'P': r['p'].astype(np.float64), 's': r['s'], 'c': r['c'][:, :3] / 255., 'o': r['c'][:, 3] / 255., 'q': q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-9)}


def camera(C, L, tour):
    """camera a 5 fois la taille de l'objet, tournee autour de la verticale ; monde -> camera (x droite, y bas, z avant)"""
    a = np.radians(tour); e = C + 5 * L * np.array([np.sin(a), 0, np.cos(a)]); z = (C - e) / np.linalg.norm(C - e); x = np.cross(z, [0, 1, 0]); x /= np.linalg.norm(x); M = np.eye(4); M[:3, :3] = np.stack([x, np.cross(z, x), z]); M[:3, 3] = -M[:3, :3] @ e
    f = 5 * N / 1.1; return M, np.array([[f, 0, N / 2], [0, f, N / 2], [0, 0, 1]])


def releve(p, z, M, K):
    """point de l'image et sa profondeur -> point 3D du fichier"""
    return (np.array([(p[0] - K[0, 2]) / K[0, 0], (p[1] - K[1, 2]) / K[1, 1], 1.]) * z - M[:3, 3]) @ M[:3, :3]


def de_splats(f):
    import gsplat_env, torch
    from gsplat import rasterization
    from PIL import Image
    from chemins import RAC
    S = lit_splat(f); v = S['P'][S['o'] > .3] if (S['o'] > .3).sum() > 100 else S['P']; a, b = np.percentile(v, [1, 99], axis=0); C, L = (a + b) / 2, float((b - a).max())
    if not L > 0: sys.exit('nuage vide')
    t = lambda x: torch.from_numpy(np.asarray(x, np.float32)).cuda(); g = [t(S[k]) for k in ('P', 'q', 's', 'o', 'c')]; V = []
    with tempfile.TemporaryDirectory() as D:
        def detecte(vues, nom):
            d = Path(D) / nom; d.mkdir(); Z = []
            for i, (M, K) in enumerate(vues):
                with torch.no_grad(): x, _, _ = rasterization(*g, t(M)[None], t(K)[None], N, N, near_plane=L * .01, packed=False, render_mode='RGB+ED')
                x = x[0].cpu().numpy(); Z.append(x[..., 3]); Image.fromarray(np.uint8(x[..., :3].clip(0, 1) * 255)).save(d / f'{i:02d}.png')
            r = subprocess.run([RAC + '/Face3D/venv-mp/Scripts/python.exe', '-I', str(T / 'analyse_reperes.py'), str(d)], capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode: sys.exit('repères : ' + r.stderr[-300:])
            return json.loads((d / 'reperes.json').read_text(encoding='utf-8')), Z
        vues = [camera(C, L, a) for a in (0, -35, 35, -70, 70)]; J, Z = detecte(vues, 'tour')
        def biais(p):                                                                      # nez au milieu des deux yeux : vue de face
            g_, d_, n = (np.array(p[k][:2]) for k in (GAUCHE, DROITE, NEZ)); e = g_ - d_; return abs((n - (g_ + d_) / 2) @ e) / max(e @ e, 1e-6)
        F = [(biais(p), i, p) for i, w in enumerate(J) for p in w]
        if not F: h = (b - a)[1] * .3; return cadre(C + [L * .1, 0, 0], C - [L * .1, 0, 0], C + [0, h, 0], C - [0, h, 0]) | {'approche': True}      # visage non reconnu (profil, objet) : centre de l'objet, l'interface le dit
        _, i, p = min(F, key=lambda x: x[0]); M, K = vues[i]; p = np.array(p)               # second passage serre sur ce visage : les pupilles y sont assez grandes
        c = (p[:, :2].min(0) + p[:, :2].max(0)) / 2; k = N / (1.7 * np.ptp(p[:, :2], axis=0).max()); K2 = K.copy(); K2[:2] *= k; K2[:2, 2] = K[:2, 2] * k - c * k + N / 2; J2, Z2 = detecte([(M, K2)], 'serre')
        if J2[0]: p, K, z = np.array(J2[0][0]), K2, Z2[0]
        else: z = Z[i]
    def point(n):
        x, y = p[n, :2]; u, w = int(np.clip(round(x), 3, N - 4)), int(np.clip(round(y), 3, N - 4)); q = z[w - 3:w + 4, u - 3:u + 4]
        if n == MENTON: q = z[max(w - N // 25, 0):w - N // 60, u - 3:u + 4]                 # au bord du menton, la profondeur est deja celle du cou
        q = q[q > 0]
        if not q.size: sys.exit('visage incomplet dans ces splats')
        return releve((x, y), float(np.median(q)), M, K)
    return cadre(*(point(n) for n in (GAUCHE, DROITE, FRONT, MENTON)))


if __name__ == '__main__':
    f = Path(sys.argv[1]); print('AXE=' + json.dumps(de_tete(f) if f.is_dir() else de_splats(f)))
