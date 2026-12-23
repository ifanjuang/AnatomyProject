"""Melange de formes par zone : chaque zone du visage peut venir d'un autre moteur, dosee, sans marche entre les zones. worker.
Base : notre forme (GNM corrige). Autres sources : Sapiens2 (relief lu sur chaque photo), Pixel3DMM (s'il a ete calcule : usage formes.py <dossier tete>).
Poids de zone : lisses, de somme 1 sur le visage, nuls au bord ; les globes ne bougent pas. Les champs deviennent des curseurs du studio (expressions.py), suivent l'export et le juge."""
import sys, json, os, subprocess, numpy as np
from pathlib import Path
from scipy.spatial import cKDTree
T = Path(__file__).parent; ZONES = ('crane', 'front', 'yeux', 'nez', 'pommettes', 'joues', 'levres', 'machoire', 'menton'); BAS = ZONES[4:6] + ZONES[7:]; SOURCES = {'sapiens': 'Sapiens2', 'p3d': 'Pixel3DMM'}; MIN_MM = .15; FONDU = 12.; MAX = .010
nom = lambda s, z: f'mix {s} {z}'


def fondu(R):
    """largeur du passage d'une zone a l'autre, en mm (reglable dans l'atelier)"""
    f = Path(R) / 'fondu.json'; return float(json.loads(f.read_text())['mm']) if f.exists() else FONDU


def poids_zones(V, mm=None, distances=False):
    """V : tete au repos, repere de la tete (m). Neuf zones fondues sur mm millimetres ; somme 1 sur le visage et le crane, 0 sur les oreilles, le cou et les globes"""
    from flame_outils import idx
    I = lambda *k: np.unique(np.concatenate([idx(x) for x in k])); yeux = I('left_eyeball', 'right_eyeball'); S = {'nez': idx('nose'), 'levres': idx('lips'), 'yeux': np.setdiff1d(I('left_eye_region', 'right_eye_region'), yeux), 'front': idx('forehead')}
    face = np.setdiff1d(idx('face'), yeux); S['crane'] = np.setdiff1d(idx('scalp'), np.r_[face, I('left_ear', 'right_ear', 'neck')]); pris = np.zeros(5023, bool); pris[np.concatenate(list(S.values()))] = True; r = face[~pris[face]]; x, y = np.abs(V[r, 0]), V[r, 1]
    oeil, nez, lev, bas = V[yeux, 1].mean(), V[idx('nose'), 1].min(), V[idx('lips')], V[face, 1].min(); lh, lb, lx = lev[:, 1].max(), lev[:, 1].min(), np.abs(lev[:, 0]).max(); lm = (lh + lb) / 2; bout = {}
    bout['front'] = y > oeil + .012; reste = ~bout['front']; bout['levres'] = reste & (x < .6 * lx) & (y > lb) & (y < nez + .004); reste &= ~bout['levres']; bout['menton'] = reste & (x < .85 * lx) & (y <= lb); reste &= ~bout['menton']
    bout['pommettes'] = reste & (y > nez + .3 * (oeil - nez)); reste &= ~bout['pommettes']; bout['machoire'] = reste & (y < lm + (x - lx) * .55); bout['joues'] = reste & ~bout['machoire']      # la machoire remonte vers l'oreille
    for k, m in bout.items(): S[k] = np.r_[S.get(k, np.zeros(0, int)), r[m]].astype(int)
    d = np.stack([cKDTree(V[S[z]]).query(V)[0] for z in ZONES])
    if distances:                                                       # distance signee au bord de chaque zone, en mm (negative dedans)
        q = np.concatenate([d, cKDTree(V[I('left_ear', 'right_ear', 'neck')]).query(V)[0][None]]); return {z: (q[i] - np.delete(q, i, 0).min(0)) * 500 for i, z in enumerate(ZONES)}
    w = np.exp(-(d / ((mm or FONDU) / 2000)) ** 2 / 2) + 1e-30; w /= w.sum(0); f = np.zeros(5023, bool); f[np.concatenate(list(S.values()))] = True; hors = ~f; hors[yeux] = False
    t = np.clip(cKDTree(V[hors & (V[:, 2] > V[idx('scalp'), 2].min() - .02) & (np.linalg.norm(V - V[idx('nose')].mean(0), axis=1) > .05)]).query(V)[0] / .012, 0, 1); w = w * (t * t * (3 - 2 * t)); w[:, yeux] = 0; w[:, hors] = 0; return dict(zip(ZONES, w))


def lisse(D):
    """retire les marches entre sommets voisins"""
    from flame_outils import F
    from scipy.sparse import csr_matrix, diags
    e = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]); A = csr_matrix((np.ones(2 * len(e)), (np.r_[e[:, 0], e[:, 1]], np.r_[e[:, 1], e[:, 0]])), (5023, 5023)); A = (A > 0).astype(float); M = diags(1 / np.maximum(np.asarray(A.sum(1)).ravel(), 1)) @ A
    for _ in range(3): D = .5 * D + .5 * (M @ D)
    return D


def fichier_p3d(R): return next(R.glob('travail/9F-maps-*')) / R.name / 'pixel3dmm.npz'


def champ_p3d(R, V):
    """tete Pixel3DMM au repos, posee sur la notre par le visage entier (deplacement, rotation, echelle)"""
    from flame_outils import FV
    f = fichier_p3d(R)
    if not f.exists(): return None
    P = np.load(f)['canonical'].astype(np.float64); u = FV.astype(float)
    for _ in range(12):
        a, b = (P * u[:, None]).sum(0) / u.sum(), (V * u[:, None]).sum(0) / u.sum(); U, S, Vt = np.linalg.svd(((P - a) * u[:, None]).T @ (V - b)); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))]); sc = (S * np.diag(E)).sum() / (u * ((P - a) ** 2).sum(1)).sum(); Q = (P - a) @ (U @ E @ Vt) * sc + b; r = np.linalg.norm(Q - V, axis=1); u = FV / (1 + (r / .004) ** 2)
    D = Q - V; n = np.linalg.norm(D, axis=1, keepdims=True); return lisse(D * np.minimum(1, MAX / np.maximum(n, 1e-9)))


def champs(R, V, sapiens=None):
    """{nom du curseur: (5023, 3) en m}"""
    w = poids_zones(V, fondu(R)); L = {'sapiens': sapiens, 'p3d': champ_p3d(R, V)}; S = {}
    for s, D in L.items():
        if D is None: continue
        for z in ZONES:
            if s == 'p3d' and z == 'yeux': continue                      # nos paupieres sont calees sur les globes GNM : celles d'un autre moteur s'en decolleraient
            d = D * w[z][:, None]
            if np.linalg.norm(d, axis=1).max() * 1000 >= MIN_MM: S[nom(s, z)] = d
    return S


if __name__ == '__main__':
    sys.path.insert(0, str(T)); from chemins import CH; from studio_serveur import chemin_photo
    R = Path(sys.argv[1]).resolve(); raw = next(R.glob('travail/9F-bake-uv-*')); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8')); rg = json.loads((R / 'reglages.json').read_text(encoding='utf-8')); o = [fo['principale']] + [v for v in fo['vues'] if v != fo['principale']]; f = fichier_p3d(R)
    J = R / 'travail/_tmp/pixel3dmm.json'; J.parent.mkdir(exist_ok=True); J.write_text(json.dumps({'tag': f'{R.name}_tete', 'vues': [[v, chemin_photo(rg, v, R.name).as_posix()] for v in o], 'size': 256, 'marge': True}), encoding='utf-8')
    r = subprocess.run([CH['P3D_PYTHON'], '-X', 'utf8', str(T / 'pixel3dmm.py'), str(J), str(f)], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'})
    if r.returncode or not f.exists(): f.unlink(missing_ok=True); sys.exit('Pixel3DMM : ' + ' | '.join((r.stdout + r.stderr).strip().splitlines()[-3:])[-400:])
    print('OK Pixel3DMM')
