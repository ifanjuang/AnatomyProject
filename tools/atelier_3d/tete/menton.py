"""Hauteur du menton calee sur les photos par un juge independant (face-alignment, 68 points). worker.
usage : menton.py <RAW> <dossier tete> [reglages json]     A passer apres visage_contour.py. Originaux gardes en *_avant_menton.npz.
Pour chaque photo pas trop tournee : ecart vertical entre le menton de la photo (point 8) et celui de la 3D, en part de
l'ecart entre les yeux. Un seul deplacement vertical du bas du visage (repere tete), commun a toutes les photos.
La force est choisie en cachant une photo a la fois : si les autres photos n'ameliorent pas la photo cachee, rien ne bouge.
Il faut aussi que les photos soient d'accord entre elles sur le sens de l'ecart (consensus)."""
import os as _os, sys as _sys; _sys.path.append(_os.path.dirname(_os.path.abspath(__file__))); from chemins import RAC; _sys.path.pop()  # racine des outils : ATELIER_RACINE
import sys, os, json, shutil, subprocess, numpy as np
from pathlib import Path
T = Path(__file__).parent; sys.path.insert(0, str(T))
from flame_outils import idx, proj, F
from studio_serveur import repere, chemin_photo, dossiers
import chemins
REG = dict(max_mm=6.0, rot_max=.8, sigma_x_mm=30.0, cou_mm=25.0, accord=.67, min_ecart=1.5, force=1.0)
E68 = np.load(chemins.CH['FLAME_LMK68'], allow_pickle=True, encoding='latin1').item(); LF, LB = E68['full_lmk_faces_idx'][0].astype(int), E68['full_lmk_bary_coords'][0]
def l68(X): return (LB[:, :, None] * X[F[LF]]).sum(1)


def poids(V):
    """part de chaque sommet (repere tete) qui suit le menton : 1 au menton, 0 a la bouche et aux angles de la machoire"""
    y8 = l68(V)[8, 1]; yl = V[idx('lips'), 1].min(); t = np.clip((yl - V[:, 1]) / max(yl - y8, 1e-3), 0, 1); t = t * t * (3 - 2 * t)
    sous = np.clip(1 - (y8 - V[:, 1]) / (REG['cou_mm'] / 1000), 0, 1); w = t * np.where(V[:, 1] < y8, sous, 1) * np.exp(-V[:, 0] ** 2 / (2 * (REG['sigma_x_mm'] / 1000) ** 2))
    w[V[:, 2] < l68(V)[8, 2] - .045] = 0; w[idx("lips")] = 0
    for k in ('left_eyeball', 'right_eyeball', 'left_ear', 'right_ear', 'boundary'): w[idx(k)] = 0
    return w


def ecart(v, X):
    """menton photo - menton 3D, le long de l'axe yeux -> bouche de la photo, en % de l'ecart entre les yeux"""
    p = v['p']; m = l68(proj(X, v['K'])) if False else (LB[:, :, None] * proj(X, v['K'])[F[LF]]).sum(1); ey = (p[36:42].mean(0) + p[42:48].mean(0)) / 2; mo = p[48:68].mean(0)
    d = (mo - ey) / np.linalg.norm(mo - ey); iod = np.linalg.norm(p[36:42].mean(0) - p[42:48].mean(0)); return float((p[8] - m[8]) @ d / iod * 100)


def bouge(X, W, h):
    o, R = repere(X); return X + (W[:, None] * np.array([0, h / 1000, 0])) @ R.T


def choisir(vues, W):
    """h (mm, + = menton plus haut) qui minimise l'ecart median des photos donnees"""
    hs = np.arange(-REG['max_mm'], REG['max_mm'] + 1e-6, .25); c = [np.median([abs(ecart(v, bouge(v['X'], W, h))) for v in vues]) for h in hs]; return float(hs[int(np.argmin(c))])


if __name__ == '__main__':
    raw, R_ = Path(sys.argv[1]), Path(sys.argv[2]); REG.update(json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}); fo = json.loads((raw / 'forme.json').read_text(encoding='utf-8'))
    rg = json.load(open(R_ / 'reglages.json', encoding='utf-8')) if (R_ / 'reglages.json').exists() else dossiers(R_.name)[3]; vues = [v for v in fo['vues'] if (raw / v / 'cam_tete.npz').exists()]; av = lambda v, n: raw / v / f'{n}_avant_menton.npz'
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            if not av(v, n).exists() or 'menton' not in np.load(raw / v / f'{n}.npz').files: shutil.copy2(raw / v / f'{n}.npz', av(v, n))
    S, E = [], []
    for v in vues:
        d = np.load(av(v, 'cam_tete')); X = d['Xc'].astype(np.float64); K = d['K'].astype(np.float64); u = proj(X, K); m = l68(u)
        ph = chemin_photo(rg, v, R_.name)
        if ph is None: continue
        S.append(dict(v=v, X=X, K=K)); E.append([v, str(ph), *[float(x) for x in (*m.min(0), *m.max(0))]])
    ej, sj = raw / 'menton_entree.json', raw / 'menton_points.json'; ej.write_text(json.dumps(E), encoding='utf-8')
    r = subprocess.run([chemins.CH['FA_PYTHON'], '-X', 'utf8', str(T / 'fa_points.py'), str(ej), str(sj)], capture_output=True, text=True, env={**os.environ, 'PYTHONPATH': chemins.CH['FA_PKGS'], 'TEMP': (RAC + '\\tmp'), 'TMP': (RAC + '\\tmp')})
    if r.returncode: raise SystemExit('face-alignment : ' + r.stderr[-400:])
    P = json.loads(sj.read_text(encoding='utf-8')); lus = []
    for s in S:
        if s['v'] not in P: continue
        s['p'] = np.array(P[s['v']]); p = s['p']; iod = np.linalg.norm(p[36:42].mean(0) - p[42:48].mean(0)); rot = (p[30, 0] - (p[36:42].mean(0) + p[42:48].mean(0))[0] / 2) / iod
        if abs(rot) <= REG['rot_max']: lus.append(s)
    X0 = np.load(av(fo['principale'], 'cam_tete_repos'))['Xc'].astype(np.float64); o, R = repere(X0); W = poids((X0 - o) @ R)
    e0 = {s['v']: ecart(s, s['X']) for s in lus}; h, cache, raison = 0., {}, ''
    sg = np.sign(np.median(list(e0.values()))) if e0 else 0; accord = np.mean([np.sign(e) == sg for e in e0.values()]) if e0 else 0
    if len(lus) < 2: raison = 'moins de 2 photos lisibles'
    elif accord < REG['accord'] or abs(np.median(list(e0.values()))) < REG['min_ecart']: raison = f'photos pas d accord ou ecart faible (accord {accord:.2f}, median {np.median(list(e0.values())):+.1f} %)'
    else:
        for s in lus:
            hh = choisir([t for t in lus if t is not s], W); cache[s['v']] = dict(h=hh, avant=round(abs(e0[s['v']]), 2), apres=round(abs(ecart(s, bouge(s['X'], W, hh))), 2))
        gain = np.mean([c['apres'] - c['avant'] for c in cache.values()])
        if gain < -.3: h = choisir(lus, W) * REG['force']
        else: raison = f'photo cachee pas amelioree ({gain:+.2f} %)'
    propose = h
    if REG.get('mm') is not None: h = float(np.clip(float(REG['mm']), -REG['max_mm'], REG['max_mm'])); raison = f'choisi par l utilisateur (propose {propose:+.2f} mm)'
    for v in vues:
        for n in ('cam_tete', 'cam_tete_repos'):
            al = raw / v / f'{n}_avant_levres.npz'
            if al.exists() and 'menton' in np.load(al).files:              # levres calees apres le menton : on ajoute seulement la difference, aux deux copies
                X = np.load(av(v, n))['Xc'].astype(np.float64)
                for f in (al, raw / v / f'{n}.npz'):
                    c = dict(np.load(f)); c['Xc'] = (c['Xc'].astype(np.float64) + bouge(X, W, h) - bouge(X, W, float(c['menton']))).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['menton'] = np.float32(h); np.savez(f, **c)
                continue
            c = dict(np.load(av(v, n))); X = c['Xc'].astype(np.float64); c['Xc'] = bouge(X, W, h).astype(np.float32); c['uv'] = proj(c['Xc'].astype(np.float64), c['K'].astype(np.float64)).astype(np.float32); c['menton'] = np.float32(h); np.savez(raw / v / f'{n}.npz', **c)
    rp = dict(deplacement_mm=round(h, 2), propose_mm=round(propose, 2), raison=raison, accord=round(float(accord), 2), ecart_pct_avant={v: round(e, 2) for v, e in e0.items()}, ecart_pct_apres={s['v']: round(ecart(s, bouge(s['X'], W, h)), 2) for s in lus}, photo_cachee=cache)
    (raw / 'menton.json').write_text(json.dumps(rp, indent=1), encoding='utf-8')
    print(f"menton : {h:+.2f} mm" + (f" ({raison})" if raison else '') + f" ; ecart median {np.median([abs(x) for x in rp['ecart_pct_avant'].values()]) if e0 else 0:.1f} % -> {np.median([abs(x) for x in rp['ecart_pct_apres'].values()]) if e0 else 0:.1f} % de l'ecart entre les yeux")
